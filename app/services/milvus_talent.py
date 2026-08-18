import hashlib
import math
import re
import json
from datetime import UTC, datetime
from typing import Any

from pymilvus import DataType, MilvusClient


class TalentVectorStore:
    """Milvus-backed structured talent vectors for matching and RAG retrieval."""

    def __init__(self, uri: str, token: str, collection: str, dimension: int = 128):
        self.uri = uri
        self.token = token
        self.collection = collection
        self.dimension = dimension

    def _client(self) -> MilvusClient:
        kwargs: dict[str, Any] = {"uri": self.uri}
        if self.token:
            kwargs["token"] = self.token
        return MilvusClient(**kwargs)

    def _ensure_collection(self, client: MilvusClient) -> None:
        if client.has_collection(self.collection):
            return
        schema = MilvusClient.create_schema(auto_id=False, enable_dynamic_field=True)
        schema.add_field("candidate_id", DataType.VARCHAR, is_primary=True, max_length=128)
        schema.add_field("vector", DataType.FLOAT_VECTOR, dim=self.dimension)
        schema.add_field("name", DataType.VARCHAR, max_length=256)
        schema.add_field("profile_text", DataType.VARCHAR, max_length=8192)
        schema.add_field("updated_at", DataType.VARCHAR, max_length=64)
        indexes = client.prepare_index_params()
        indexes.add_index("vector", index_type="AUTOINDEX", metric_type="COSINE")
        client.create_collection(collection_name=self.collection, schema=schema, index_params=indexes)

    def _fallback_embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        tokens = re.findall(r"[A-Za-z][A-Za-z0-9+.#-]*|[\u4e00-\u9fff]{1,4}|\d+(?:\.\d+)?", text.lower())
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimension
            vector[index] += 1.0 if digest[4] % 2 == 0 else -1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]

    def embed_with_source(self, text: str) -> tuple[list[float], str]:
        """Prefer the AI Hub Embedding model, with a deterministic offline fallback."""
        try:
            from app.services.ai_hub import embed_text

            return embed_text(text, self.dimension)
        except Exception:
            return self._fallback_embed(text), "deterministic-fallback"

    def embed(self, text: str) -> list[float]:
        return self.embed_with_source(text)[0]

    def upsert(self, candidate: dict[str, Any]) -> dict[str, Any]:
        client = self._client()
        self._ensure_collection(client)
        skills = candidate.get("skills") or []
        profile_text = "；".join(
            [
                f"姓名 {candidate.get('name') or '匿名候选人'}",
                f"技能 {'、'.join(map(str, skills))}",
                f"经验 {candidate.get('experienceYears') or 0} 年",
                f"学历 {candidate.get('education') or '未填写'}",
                f"项目能力 {candidate.get('projectScore') or 0}",
                f"协作能力 {candidate.get('collaborationScore') or 0}",
                str(candidate.get("profileText") or candidate.get("resumeText") or ""),
            ]
        )[:8192]
        vector, embedding_source = self.embed_with_source(profile_text)
        row = {
            "candidate_id": str(candidate["id"]),
            "vector": vector,
            "name": str(candidate.get("name") or "匿名候选人")[:256],
            "profile_text": profile_text,
            "updated_at": str(candidate.get("updatedAt") or candidate.get("createdAt") or "")[:64],
        }
        client.upsert(collection_name=self.collection, data=[row])
        return {
            "status": "stored",
            "collection": self.collection,
            "candidateId": row["candidate_id"],
            "embeddingSource": embedding_source,
        }

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        client = self._client()
        self._ensure_collection(client)
        rows = client.search(
            collection_name=self.collection,
            data=[self.embed(query)],
            limit=limit,
            output_fields=["candidate_id", "name", "profile_text", "updated_at"],
            search_params={"metric_type": "COSINE"},
        )
        return rows[0] if rows else []

    def health(self) -> dict[str, Any]:
        client = self._client()
        collections = client.list_collections()
        return {"status": "connected", "uri": self.uri, "collection": self.collection, "collectionReady": self.collection in collections}

    def count(self) -> int:
        """Return the number of entities in the talent vector collection.

        Returns:
            0 if the collection does not exist or is empty.

        Raises:
            RuntimeError on connection failures, auth errors, or API
            incompatibilities — never silently returns 0 for errors.
        """
        client = self._client()
        if not client.has_collection(self.collection):
            return 0
        # get_collection_stats is the canonical MilvusClient API.
        # Raises pymilvus.exceptions.MilvusException on connection/auth/API errors.
        try:
            stats = client.get_collection_stats(self.collection)
            return int(stats.get("row_count", 0))
        except Exception:
            # Fallback: query with limit 0 to get row count
            try:
                result = client.query(
                    collection_name=self.collection,
                    filter="candidate_id != ''",
                    output_fields=["candidate_id"],
                    limit=1,
                )
                # If we got results, count via a full query
                all_rows = client.query(
                    collection_name=self.collection,
                    filter="candidate_id != ''",
                    output_fields=["candidate_id"],
                    limit=10000,
                )
                return len(all_rows)
            except Exception as exc:
                raise RuntimeError(
                    f"Milvus count failed for collection '{self.collection}': "
                    f"{type(exc).__name__}: {exc}"
                ) from exc


class EvidenceVectorStore(TalentVectorStore):
    """Milvus collection dedicated to citable evidence documents.

    Talent profiles and evidence have different trust semantics.  Keeping them
    in separate collections prevents a similar, unrelated person's profile
    from being used as proof for a candidate claim.
    """

    def _ensure_collection(self, client: MilvusClient) -> None:
        if client.has_collection(self.collection):
            return
        schema = MilvusClient.create_schema(auto_id=False, enable_dynamic_field=True)
        schema.add_field("evidence_id", DataType.VARCHAR, is_primary=True, max_length=256)
        schema.add_field("vector", DataType.FLOAT_VECTOR, dim=self.dimension)
        schema.add_field("label", DataType.VARCHAR, max_length=512)
        schema.add_field("text", DataType.VARCHAR, max_length=8192)
        schema.add_field("source_id", DataType.VARCHAR, max_length=512)
        schema.add_field("document_id", DataType.VARCHAR, max_length=256)
        schema.add_field("entity_id", DataType.VARCHAR, max_length=256)
        schema.add_field("role_id", DataType.VARCHAR, max_length=256)
        schema.add_field("document_version", DataType.VARCHAR, max_length=128)
        schema.add_field("index_version", DataType.VARCHAR, max_length=128)
        schema.add_field("content_hash", DataType.VARCHAR, max_length=64)
        schema.add_field("provenance_json", DataType.VARCHAR, max_length=4096)
        schema.add_field("updated_at", DataType.VARCHAR, max_length=64)
        indexes = client.prepare_index_params()
        indexes.add_index("vector", index_type="AUTOINDEX", metric_type="COSINE")
        client.create_collection(
            collection_name=self.collection,
            schema=schema,
            index_params=indexes,
        )

    def upsert_documents(self, documents: list[dict[str, Any]]) -> dict[str, Any]:
        """Upsert normalized evidence documents and retain their provenance."""
        client = self._client()
        self._ensure_collection(client)
        rows: list[dict[str, Any]] = []
        embedding_sources: set[str] = set()
        now = datetime.now(UTC).isoformat()
        for document in documents:
            evidence_id = str(document.get("evidence_id") or document.get("id") or "").strip()
            if not evidence_id:
                raise ValueError("evidence_id is required")
            label = str(document.get("label") or document.get("name") or "")[:512]
            body = str(document.get("text") or label)[:8192]
            vector, embedding_source = self.embed_with_source(f"{label}\n{body}")
            embedding_sources.add(embedding_source)
            provenance = document.get("provenance") or document.get("source_files") or []
            rows.append(
                {
                    "evidence_id": evidence_id[:256],
                    "vector": vector,
                    "label": label,
                    "text": body,
                    "source_id": str(document.get("source_id") or evidence_id)[:512],
                    "document_id": str(document.get("document_id") or evidence_id)[:256],
                    "entity_id": str(document.get("entity_id") or "")[:256],
                    "role_id": str(document.get("role_id") or "")[:256],
                    "document_version": str(document.get("document_version") or "1")[:128],
                    "index_version": str(document.get("index_version") or "default")[:128],
                    "content_hash": str(document.get("content_hash") or "")[:64],
                    "provenance_json": json.dumps(provenance, ensure_ascii=False)[:4096],
                    "updated_at": str(document.get("updated_at") or now)[:64],
                }
            )
        if rows:
            client.upsert(collection_name=self.collection, data=rows)
        return {
            "status": "stored",
            "collection": self.collection,
            "count": len(rows),
            "embeddingSources": sorted(embedding_sources),
        }

    @staticmethod
    def _normalize_hit(hit: dict[str, Any]) -> dict[str, Any]:
        entity = hit.get("entity") if isinstance(hit.get("entity"), dict) else hit
        raw_provenance = entity.get("provenance_json") or "[]"
        try:
            provenance = json.loads(raw_provenance) if isinstance(raw_provenance, str) else raw_provenance
        except json.JSONDecodeError:
            provenance = []
        score = hit.get("distance", hit.get("score", 0.0))
        return {
            "evidence_id": entity.get("evidence_id") or hit.get("id"),
            "id": entity.get("evidence_id") or hit.get("id"),
            "label": entity.get("label", ""),
            "name": entity.get("label", ""),
            "text": entity.get("text", ""),
            "source_id": entity.get("source_id", ""),
            "document_id": entity.get("document_id", ""),
            "entity_id": entity.get("entity_id", ""),
            "role_id": entity.get("role_id", ""),
            "document_version": entity.get("document_version", ""),
            "index_version": entity.get("index_version", ""),
            "content_hash": entity.get("content_hash", ""),
            "provenance": provenance if isinstance(provenance, list) else [],
            "score": max(0.0, min(1.0, float(score or 0.0))),
        }

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        client = self._client()
        self._ensure_collection(client)
        rows = client.search(
            collection_name=self.collection,
            data=[self.embed(query)],
            limit=limit,
            output_fields=[
                "evidence_id",
                "label",
                "text",
                "source_id",
                "document_id",
                "entity_id",
                "role_id",
                "document_version",
                "index_version",
                "content_hash",
                "provenance_json",
                "updated_at",
            ],
            search_params={"metric_type": "COSINE"},
        )
        return [self._normalize_hit(hit) for hit in (rows[0] if rows else [])]

    def delete_document(self, document_id: str) -> int:
        """Delete all chunks belonging to a stable document ID."""
        client = self._client()
        if not client.has_collection(self.collection):
            return 0
        result = client.delete(
            collection_name=self.collection,
            filter=f"document_id == {json.dumps(str(document_id), ensure_ascii=False)}",
        )
        if isinstance(result, dict):
            return int(result.get("delete_count") or result.get("deleted_count") or 0)
        return 0

    def count(self) -> int:
        client = self._client()
        if not client.has_collection(self.collection):
            return 0
        try:
            stats = client.get_collection_stats(self.collection)
            return int(stats.get("row_count", 0))
        except Exception as exc:
            try:
                rows = client.query(
                    collection_name=self.collection,
                    filter="evidence_id != ''",
                    output_fields=["evidence_id"],
                    limit=10000,
                )
                return len(rows)
            except Exception as nested:
                raise RuntimeError(
                    f"Milvus count failed for evidence collection '{self.collection}': "
                    f"{type(nested).__name__}: {nested}"
                ) from exc
