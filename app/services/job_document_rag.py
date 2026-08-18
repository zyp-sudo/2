"""Production-oriented lifecycle for versioned job-document RAG evidence.

Elasticsearch is the authoritative full-text index, Milvus supplies semantic
recall from a dedicated evidence collection, and Neo4j supplies query
expansion through stable role/skill entity IDs.  Every chunk keeps the same
``document_id``/``entity_id`` across stores so citations and deletion can be
audited and synchronized.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable

from app.schemas.competition_rag import (
    KnowledgeDeleteResponse,
    KnowledgeDocument,
    KnowledgeIndexRequest,
    KnowledgeIndexResponse,
    KnowledgeRetrievalHit,
    KnowledgeRetrieveRequest,
    KnowledgeRetrieveResponse,
    RetrievalStageTrace,
)
from app.services.es_mappings import RAG_EVIDENCE_INDEX

logger = logging.getLogger("xh.job_document_rag")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_MANIFEST = PROJECT_ROOT / "data" / "competition" / "rag_index_manifest.json"
_BOUNDARY = re.compile(r"[。！？!?；;\n]")


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _normalize_text(value: str) -> str:
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[\t\f\v ]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 120) -> list[str]:
    """Deterministically split text, preferring sentence/paragraph boundaries."""
    if chunk_size < 1:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("chunk_overlap must be non-negative and smaller than chunk_size")
    normalized = _normalize_text(text)
    if not normalized:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(normalized):
        hard_end = min(len(normalized), start + chunk_size)
        end = hard_end
        if hard_end < len(normalized):
            search_from = min(hard_end, start + max(1, chunk_size // 2))
            matches = list(_BOUNDARY.finditer(normalized, search_from, hard_end))
            if matches:
                end = matches[-1].end()
        piece = normalized[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(normalized):
            break
        next_start = end - overlap
        start = next_start if next_start > start else end
    return chunks


def document_chunks(
    document: KnowledgeDocument,
    *,
    index_version: str,
    chunk_size: int,
    chunk_overlap: int,
) -> list[dict[str, Any]]:
    """Create stable, citable chunk records for both ES and Milvus."""
    texts = chunk_text(document.text, chunk_size, chunk_overlap)
    now = datetime.now(UTC).isoformat()
    rows: list[dict[str, Any]] = []
    for index, text in enumerate(texts):
        # Stable across content versions; changed content overwrites the same
        # logical position while content_hash/version preserve provenance.
        chunk_id = f"{document.document_id}:{index:04d}"
        rows.append(
            {
                "id": chunk_id,
                "chunk_id": chunk_id,
                "evidence_id": chunk_id,
                "document_id": document.document_id,
                "entity_id": document.entity_id,
                "role_id": document.role_id,
                "skill_ids": list(dict.fromkeys(document.skill_ids)),
                "title": document.title,
                "label": document.title,
                "text": text,
                "source": document.source,
                "source_id": document.document_id,
                "source_uri": document.source_uri,
                "provenance": [item for item in [document.source, document.source_uri] if item],
                "document_version": document.version,
                "index_version": index_version,
                "chunk_index": index,
                "chunk_count": len(texts),
                "content_hash": _sha256(text),
                "metadata": document.metadata,
                "active": True,
                "updated_at": now,
            }
        )
    return rows


class JobDocumentRAGService:
    """Coordinates indexing, retrieval, rebuilds, and deletion synchronization."""

    def __init__(
        self,
        *,
        elasticsearch: Any | None = None,
        milvus: Any | None = None,
        neo4j_graph: Any | None = None,
        manifest_path: str | Path | None = None,
    ) -> None:
        self.elasticsearch = elasticsearch
        self.milvus = milvus
        self.neo4j_graph = neo4j_graph
        self.manifest_path = Path(manifest_path or DEFAULT_MANIFEST)

    def _load_manifest(self) -> dict[str, Any]:
        try:
            if self.manifest_path.exists():
                value = json.loads(self.manifest_path.read_text(encoding="utf-8"))
                return value if isinstance(value, dict) else {}
        except Exception:
            logger.warning("Ignoring invalid RAG index manifest", exc_info=True)
        return {}

    def _write_manifest(
        self,
        *,
        index_version: str,
        documents: Iterable[KnowledgeDocument],
        chunk_counts: dict[str, int],
        backends: dict[str, str],
        replace: bool,
    ) -> None:
        previous_documents = (
            {}
            if replace
            else dict((self._load_manifest().get("documents") or {}))
        )
        new_documents = {
            item.document_id: {
                "entity_id": item.entity_id,
                "version": item.version,
                "index_version": index_version,
                "content_hash": _sha256(_normalize_text(item.text)),
                "chunk_count": int(chunk_counts.get(item.document_id, 0)),
            }
            for item in documents
        }
        previous_documents.update(new_documents)
        payload = {
            "schema_version": 1,
            "index_version": index_version,
            "updated_at": datetime.now(UTC).isoformat(),
            "chunk_count": sum(
                int(item.get("chunk_count") or 0) for item in previous_documents.values()
            ),
            "backends": backends,
            "documents": previous_documents,
        }
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.manifest_path.with_suffix(self.manifest_path.suffix + ".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.manifest_path)

    @staticmethod
    def _validate_request(request: KnowledgeIndexRequest) -> None:
        ids = [item.document_id for item in request.documents]
        if len(ids) != len(set(ids)):
            raise ValueError("documents contains duplicate document_id values")
        if request.chunk_overlap >= request.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")

    def _chunks(self, request: KnowledgeIndexRequest) -> list[dict[str, Any]]:
        self._validate_request(request)
        return [
            chunk
            for document in request.documents
            for chunk in document_chunks(
                document,
                index_version=request.index_version,
                chunk_size=request.chunk_size,
                chunk_overlap=request.chunk_overlap,
            )
        ]

    def index(self, request: KnowledgeIndexRequest) -> KnowledgeIndexResponse:
        """Incrementally replace supplied documents in every configured store."""
        chunks = self._chunks(request)
        backends: dict[str, str] = {}
        errors: list[str] = []

        if self.elasticsearch is not None:
            try:
                self.elasticsearch.create_index(RAG_EVIDENCE_INDEX)
                for document in request.documents:
                    self.elasticsearch.delete_evidence_document(document.document_id)
                success, bulk_errors = self.elasticsearch.bulk_index(RAG_EVIDENCE_INDEX, chunks)
                if bulk_errors or success != len(chunks):
                    raise RuntimeError(
                        f"indexed {success}/{len(chunks)} chunks; errors={len(bulk_errors)}"
                    )
                self.elasticsearch.refresh(RAG_EVIDENCE_INDEX)
                backends["elasticsearch"] = "ok"
            except Exception as exc:
                logger.exception("Elasticsearch evidence indexing failed")
                backends["elasticsearch"] = "failed"
                errors.append(f"elasticsearch:{type(exc).__name__}")
        else:
            backends["elasticsearch"] = "skipped"

        if self.milvus is not None:
            try:
                for document in request.documents:
                    self.milvus.delete_document(document.document_id)
                self.milvus.upsert_documents(chunks)
                backends["milvus"] = "ok"
            except Exception as exc:
                logger.exception("Milvus evidence indexing failed")
                backends["milvus"] = "failed"
                errors.append(f"milvus:{type(exc).__name__}")
        else:
            backends["milvus"] = "skipped"

        status = "indexed" if not errors else "partial_failure"
        if not errors:
            chunk_counts = {
                document.document_id: sum(
                    1 for chunk in chunks if chunk["document_id"] == document.document_id
                )
                for document in request.documents
            }
            self._write_manifest(
                index_version=request.index_version,
                documents=request.documents,
                chunk_counts=chunk_counts,
                backends=backends,
                replace=False,
            )
        return KnowledgeIndexResponse(
            status=status,
            index_version=request.index_version,
            document_count=len(request.documents),
            chunk_count=len(chunks),
            backends=backends,
            errors=errors,
        )

    def rebuild(self, request: KnowledgeIndexRequest) -> KnowledgeIndexResponse:
        """Rebuild ES behind an alias and synchronize the Milvus document set."""
        chunks = self._chunks(request)
        previous = set((self._load_manifest().get("documents") or {}).keys())
        current = {item.document_id for item in request.documents}
        backends: dict[str, str] = {}
        errors: list[str] = []

        if self.elasticsearch is not None:
            try:
                self.elasticsearch.rebuild_evidence_index(
                    chunks,
                    index_version=request.index_version,
                    alias=RAG_EVIDENCE_INDEX,
                )
                backends["elasticsearch"] = "ok"
            except Exception as exc:
                logger.exception("Elasticsearch evidence rebuild failed")
                backends["elasticsearch"] = "failed"
                errors.append(f"elasticsearch:{type(exc).__name__}")
        else:
            backends["elasticsearch"] = "skipped"

        if self.milvus is not None:
            try:
                for document_id in sorted(previous | current):
                    self.milvus.delete_document(document_id)
                self.milvus.upsert_documents(chunks)
                backends["milvus"] = "ok"
            except Exception as exc:
                logger.exception("Milvus evidence rebuild failed")
                backends["milvus"] = "failed"
                errors.append(f"milvus:{type(exc).__name__}")
        else:
            backends["milvus"] = "skipped"

        status = "rebuilt" if not errors else "partial_failure"
        if not errors:
            chunk_counts = {
                document.document_id: sum(
                    1 for chunk in chunks if chunk["document_id"] == document.document_id
                )
                for document in request.documents
            }
            self._write_manifest(
                index_version=request.index_version,
                documents=request.documents,
                chunk_counts=chunk_counts,
                backends=backends,
                replace=True,
            )
        return KnowledgeIndexResponse(
            status=status,
            index_version=request.index_version,
            document_count=len(request.documents),
            chunk_count=len(chunks),
            backends=backends,
            errors=errors,
        )

    def delete(self, document_id: str) -> KnowledgeDeleteResponse:
        """Synchronously delete one document's chunks and graph provenance links."""
        deleted: dict[str, int] = {}
        errors: list[str] = []
        if self.elasticsearch is not None:
            try:
                deleted["elasticsearch"] = self.elasticsearch.delete_evidence_document(document_id)
            except Exception as exc:
                errors.append(f"elasticsearch:{type(exc).__name__}")
        if self.milvus is not None:
            try:
                deleted["milvus"] = self.milvus.delete_document(document_id)
            except Exception as exc:
                errors.append(f"milvus:{type(exc).__name__}")
        if self.neo4j_graph is not None and hasattr(self.neo4j_graph, "delete_document_links"):
            try:
                deleted["neo4j"] = int(self.neo4j_graph.delete_document_links(document_id))
            except Exception as exc:
                errors.append(f"neo4j:{type(exc).__name__}")

        if not errors:
            manifest = self._load_manifest()
            documents = manifest.get("documents") or {}
            if document_id in documents:
                removed_chunks = int((documents.get(document_id) or {}).get("chunk_count") or 0)
                documents.pop(document_id, None)
                manifest["documents"] = documents
                manifest["chunk_count"] = max(
                    0, int(manifest.get("chunk_count") or 0) - removed_chunks
                )
                manifest["updated_at"] = datetime.now(UTC).isoformat()
                self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
                temporary = self.manifest_path.with_suffix(self.manifest_path.suffix + ".tmp")
                temporary.write_text(
                    json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                temporary.replace(self.manifest_path)
        return KnowledgeDeleteResponse(
            status="deleted" if not errors else "partial_failure",
            document_id=document_id,
            deleted=deleted,
            errors=errors,
        )

    def retrieve(self, request: KnowledgeRetrieveRequest) -> KnowledgeRetrieveResponse:
        """Run graph expansion, ES BM25, and Milvus vector search with RRF."""
        traces: list[RetrievalStageTrace] = []
        expanded_terms: list[str] = []

        started = time.perf_counter()
        if self.neo4j_graph is None:
            traces.append(RetrievalStageTrace(stage="neo4j_expand", status="跳过（skipped）"))
        else:
            try:
                terms = re.findall(r"[A-Za-z][A-Za-z0-9+.#-]*|[一-鿿]{2,6}", request.query.lower())
                graph = self.neo4j_graph.related_subgraph(terms[:12], limit=20)
                expanded_terms = [
                    str(node.get("label") or "").strip()
                    for node in graph.get("nodes", [])
                    if str(node.get("label") or "").strip()
                ][:8]
                traces.append(
                    RetrievalStageTrace(
                        stage="neo4j_expand",
                        status="成功（ok）",
                        candidate_count=len(expanded_terms),
                        duration_ms=round((time.perf_counter() - started) * 1000, 3),
                    )
                )
            except Exception:
                logger.debug("Neo4j query expansion failed", exc_info=True)
                traces.append(
                    RetrievalStageTrace(
                        stage="neo4j_expand",
                        status="降级（degraded）",
                        duration_ms=round((time.perf_counter() - started) * 1000, 3),
                    )
                )

        expanded_query = " ".join(dict.fromkeys([request.query, *expanded_terms]))
        candidates: dict[str, dict[str, Any]] = {}

        def add(stage: str, rows: list[dict[str, Any]], weight: float) -> None:
            for rank, row in enumerate(rows, 1):
                chunk_id = str(row.get("chunk_id") or row.get("evidence_id") or row.get("id") or "")
                if not chunk_id:
                    continue
                entry = candidates.setdefault(
                    chunk_id,
                    {**row, "chunk_id": chunk_id, "_rrf": 0.0, "_stages": []},
                )
                entry["_rrf"] += weight / (60.0 + rank)
                if stage not in entry["_stages"]:
                    entry["_stages"].append(stage)

        started = time.perf_counter()
        if self.elasticsearch is None:
            traces.append(RetrievalStageTrace(stage="elasticsearch_bm25", status="跳过（skipped）"))
        else:
            try:
                rows = self.elasticsearch.search_evidence(
                    expanded_query, role_id=request.role_id or None, limit=max(20, request.limit * 3)
                )
                add("elasticsearch_bm25", rows, 1.2)
                traces.append(
                    RetrievalStageTrace(
                        stage="elasticsearch_bm25",
                        status="成功（ok）",
                        candidate_count=len(rows),
                        duration_ms=round((time.perf_counter() - started) * 1000, 3),
                    )
                )
            except Exception:
                logger.debug("Elasticsearch evidence retrieval failed", exc_info=True)
                traces.append(
                    RetrievalStageTrace(
                        stage="elasticsearch_bm25",
                        status="降级（degraded）",
                        duration_ms=round((time.perf_counter() - started) * 1000, 3),
                    )
                )

        started = time.perf_counter()
        if self.milvus is None:
            traces.append(RetrievalStageTrace(stage="milvus_vector", status="跳过（skipped）"))
        else:
            try:
                rows = self.milvus.search(request.query, limit=max(20, request.limit * 3))
                if request.role_id:
                    rows = [row for row in rows if not row.get("role_id") or row.get("role_id") == request.role_id]
                add("milvus_vector", rows, 1.0)
                traces.append(
                    RetrievalStageTrace(
                        stage="milvus_vector",
                        status="成功（ok）",
                        candidate_count=len(rows),
                        duration_ms=round((time.perf_counter() - started) * 1000, 3),
                    )
                )
            except Exception:
                logger.debug("Milvus evidence retrieval failed", exc_info=True)
                traces.append(
                    RetrievalStageTrace(
                        stage="milvus_vector",
                        status="降级（degraded）",
                        duration_ms=round((time.perf_counter() - started) * 1000, 3),
                    )
                )

        ranked = sorted(candidates.values(), key=lambda row: (-row["_rrf"], row["chunk_id"]))
        max_rrf = max((row["_rrf"] for row in ranked), default=1.0)
        hits: list[KnowledgeRetrievalHit] = []
        for row in ranked:
            document_id = str(row.get("document_id") or row.get("source_id") or "")
            text = str(row.get("text") or "")
            if not document_id or not text:
                continue
            hits.append(
                KnowledgeRetrievalHit(
                    chunk_id=str(row["chunk_id"]),
                    document_id=document_id,
                    entity_id=str(row.get("entity_id") or ""),
                    title=str(row.get("title") or row.get("label") or ""),
                    text=text,
                    source=str(row.get("source") or ""),
                    source_uri=str(row.get("source_uri") or ""),
                    document_version=str(row.get("document_version") or ""),
                    score=round(float(row["_rrf"]) / max_rrf, 6),
                    retrieval_stages=list(row["_stages"]),
                )
            )
            if len(hits) >= request.limit:
                break
        return KnowledgeRetrieveResponse(
            query_hash=_sha256(request.query)[:12], hits=hits, stages=traces
        )
