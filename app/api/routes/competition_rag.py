"""Competition evidence-based generation endpoint.

POST  /api/competition/evidence/generate

The router is registered in ``app/api/router.py`` and protected by the normal
authentication dependency.

Design:
- Every claim is verified against local evidence sources.
- Claims without ``source_ids`` are moved to ``blocked_claims``.
- Low-confidence results are flagged ``needs_review``.
- All runs produce an immutable audit record in ``data/competition/rag_audit.jsonl``.
- Milvus / Neo4j are optional and gated behind connectivity; the default path
  is deterministic offline matching — no external network calls.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.security import get_current_admin, get_current_user
from app.schemas.competition_rag import (
    EvidenceGenerateRequest,
    EvidenceGenerateResponse,
    KnowledgeDeleteResponse,
    KnowledgeIndexRequest,
    KnowledgeIndexResponse,
    KnowledgeRetrieveRequest,
    KnowledgeRetrieveResponse,
)
from app.services.competition_rag import CompetitionRAGService, get_competition_rag_service
from app.services.job_document_rag import JobDocumentRAGService

router = APIRouter(prefix="/api/competition/rag", tags=["competition-rag"])


# ---------------------------------------------------------------------------
# Dependency — allows test override via dependency_overrides
# ---------------------------------------------------------------------------


def _get_service(
    settings: Settings = Depends(get_settings),
) -> CompetitionRAGService:
    """Build service, optionally wiring Milvus / Neo4j when available."""
    service = get_competition_rag_service()

    if service._elasticsearch.client is None:
        try:
            from app.services.es_client import get_es_client

            service._elasticsearch.client = get_es_client()
        except Exception:
            pass

    # Wire optional Milvus — lazy, only if the URI looks real
    if settings.milvus_uri and "mock" not in settings.milvus_uri:
        try:
            from app.services.milvus_talent import EvidenceVectorStore

            store = EvidenceVectorStore(
                settings.milvus_uri,
                settings.milvus_token,
                settings.milvus_evidence_collection,
                settings.talent_vector_dim,
            )
            service._milvus.store = store
        except Exception:
            pass

    # Wire optional Neo4j — lazy
    if settings.neo4j_uri and "mock" not in settings.neo4j_uri:
        try:
            from app.api.deps import get_graph_repository

            service._neo4j.graph = get_graph_repository()
        except Exception:
            pass

    return service


def _get_index_service(settings: Settings = Depends(get_settings)) -> JobDocumentRAGService:
    """Build the knowledge-index coordinator with lazy storage clients."""
    elasticsearch = None
    milvus = None
    neo4j_graph = None
    try:
        from app.services.es_client import get_es_client

        elasticsearch = get_es_client()
    except Exception:
        pass
    if settings.milvus_uri and "mock" not in settings.milvus_uri:
        try:
            from app.services.milvus_talent import EvidenceVectorStore

            milvus = EvidenceVectorStore(
                settings.milvus_uri,
                settings.milvus_token,
                settings.milvus_evidence_collection,
                settings.talent_vector_dim,
            )
        except Exception:
            pass
    if settings.neo4j_uri and "mock" not in settings.neo4j_uri:
        try:
            from app.api.deps import get_graph_repository

            neo4j_graph = get_graph_repository()
        except Exception:
            pass
    return JobDocumentRAGService(
        elasticsearch=elasticsearch,
        milvus=milvus,
        neo4j_graph=neo4j_graph,
    )


# ---------------------------------------------------------------------------
# Route
# ---------------------------------------------------------------------------


@router.post("/generate", response_model=EvidenceGenerateResponse)
def evidence_generate(
    body: EvidenceGenerateRequest,
    user: dict = Depends(get_current_user),
    service: CompetitionRAGService = Depends(_get_service),
) -> EvidenceGenerateResponse:
    """Generate evidence‑backed answer with hallucination prevention.

    Every claim in ``candidate_claims`` is verified against structured evidence:
    - supported claims include ``source_ids`` ← evidence found
    - unsupported claims go to ``blocked_claims`` ← no evidence → cannot publish
    - low-confidence results are flagged ``needs_review``

    An audit record is written to ``data/competition/rag_audit.jsonl``.
    """
    try:
        return service.generate(body)
    except ValidationError:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"证据生成服务不可用: {type(exc).__name__}",
        ) from exc


@router.post("/documents/index", response_model=KnowledgeIndexResponse)
def index_knowledge_documents(
    body: KnowledgeIndexRequest,
    user: dict = Depends(get_current_admin),
    service: JobDocumentRAGService = Depends(_get_index_service),
) -> KnowledgeIndexResponse:
    """Incrementally replace versioned job/evidence documents across stores."""
    try:
        return service.index(body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/documents/rebuild", response_model=KnowledgeIndexResponse)
def rebuild_knowledge_documents(
    body: KnowledgeIndexRequest,
    user: dict = Depends(get_current_admin),
    service: JobDocumentRAGService = Depends(_get_index_service),
) -> KnowledgeIndexResponse:
    """Build a new ES physical index and synchronize the vector collection."""
    try:
        return service.rebuild(body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/documents/{document_id}", response_model=KnowledgeDeleteResponse)
def delete_knowledge_document(
    document_id: str,
    user: dict = Depends(get_current_admin),
    service: JobDocumentRAGService = Depends(_get_index_service),
) -> KnowledgeDeleteResponse:
    """Synchronize a document deletion to ES, Milvus, and graph provenance."""
    if not document_id.strip() or len(document_id) > 256:
        raise HTTPException(status_code=422, detail="invalid document_id")
    return service.delete(document_id)


@router.post("/retrieve", response_model=KnowledgeRetrieveResponse)
def retrieve_knowledge(
    body: KnowledgeRetrieveRequest,
    user: dict = Depends(get_current_user),
    service: JobDocumentRAGService = Depends(_get_index_service),
) -> KnowledgeRetrieveResponse:
    """Run graph-expanded BM25/vector hybrid retrieval with RRF fusion."""
    return service.retrieve(body)


# ---------------------------------------------------------------------------
# Health probe (informational — not required by spec but useful for ops)
# ---------------------------------------------------------------------------


@router.get("/health")
def evidence_health(
    user: dict = Depends(get_current_user),
    service: CompetitionRAGService = Depends(_get_service),
) -> dict[str, Any]:
    """Return evidence-source health summary.

    File paths are reduced to safe filenames so that no absolute path,
    username, or temporary directory leaks to the client.
    """
    def _safe_name(raw: str) -> str:
        """Return bare filename regardless of platform path conventions.

        Backslashes are normalised to forward slashes first so that Windows
        paths (``C:\\Users\\name\\file.json``), Unix paths
        (``/tmp/file.json``), and relative paths (``data/etl/file.json``)
        all reduce to ``file.json``.  Non‑path identifiers like ``built‑in``
        are returned unchanged.
        """
        stripped = raw.strip()
        normalised = stripped.replace("\\", "/")
        if "/" in normalised:
            return normalised.rsplit("/", 1)[-1]
        return stripped

    return {
        "status": "ok",
        "sources_loaded": [_safe_name(s) for s in service._sources_used],
        "competencies_indexed": len(service._comp_by_id),
        "roles_indexed": len(service._role_index),
        "alias_entries": len(service._alias_index),
        "elasticsearch_wired": service._elasticsearch.client is not None,
        "milvus_wired": service._milvus.store is not None,
        "neo4j_wired": service._neo4j.graph is not None,
        "audit_path": service.audit_path.name,
    }


# ---------------------------------------------------------------------------
# Audit trail retrieval
# ---------------------------------------------------------------------------


@router.get("/audit")
def get_audit_trail(
    limit: int = Query(50, ge=1, le=500, description="返回最近 N 条审计记录"),
    user: dict = Depends(get_current_user),
    service: CompetitionRAGService = Depends(_get_service),
) -> dict[str, Any]:
    """Return recent audit trail entries from rag_audit.jsonl.

    Each entry records a generate request with its evidence sources,
    blocked claims, and confidence scores.
    """
    import json

    entries: list[dict[str, Any]] = []
    audit_path = service.audit_path
    if audit_path.exists():
        with open(audit_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue

    # Return most recent first
    entries.reverse()
    return {
        "total": len(entries),
        "items": entries[:limit],
    }
