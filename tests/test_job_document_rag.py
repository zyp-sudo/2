from __future__ import annotations

import json
from pathlib import Path

from app.schemas.competition_rag import (
    KnowledgeDocument,
    KnowledgeIndexRequest,
    KnowledgeRetrieveRequest,
)
from app.services.job_document_rag import JobDocumentRAGService, chunk_text, document_chunks


class _ES:
    def __init__(self):
        self.documents = {}
        self.deleted = []
        self.rebuilds = []

    def create_index(self, _name):
        return None

    def delete_evidence_document(self, document_id):
        self.deleted.append(document_id)
        before = len(self.documents)
        self.documents = {
            key: value
            for key, value in self.documents.items()
            if value["document_id"] != document_id
        }
        return before - len(self.documents)

    def bulk_index(self, _name, documents):
        rows = list(documents)
        self.documents.update({item["id"]: item for item in rows})
        return len(rows), []

    def refresh(self, _name):
        return None

    def rebuild_evidence_index(self, documents, *, index_version, alias):
        rows = list(documents)
        self.documents = {item["id"]: item for item in rows}
        self.rebuilds.append((index_version, alias))
        return {"indexed": len(rows)}

    def search_evidence(self, query, *, role_id=None, limit=20):
        rows = [
            value
            for value in self.documents.values()
            if query.split()[0].lower() in (value["title"] + value["text"]).lower()
            and (not role_id or not value["role_id"] or value["role_id"] == role_id)
        ]
        return [{**row, "score": 1.0} for row in rows[:limit]]


class _Milvus:
    def __init__(self):
        self.documents = {}
        self.deleted = []

    def delete_document(self, document_id):
        self.deleted.append(document_id)
        before = len(self.documents)
        self.documents = {
            key: value
            for key, value in self.documents.items()
            if value["document_id"] != document_id
        }
        return before - len(self.documents)

    def upsert_documents(self, documents):
        rows = list(documents)
        self.documents.update({item["evidence_id"]: item for item in rows})
        return {"count": len(rows)}

    def search(self, _query, limit=20):
        return [
            {
                **row,
                "id": row["evidence_id"],
                "score": 0.9,
            }
            for row in list(self.documents.values())[:limit]
        ]


class _Graph:
    def __init__(self):
        self.deleted = []

    def related_subgraph(self, _terms, limit=20):
        return {"nodes": [{"id": "skill_python", "label": "Python"}], "edges": []}

    def delete_document_links(self, document_id):
        self.deleted.append(document_id)
        return 2


def _document(document_id="job-1", text="Python 后端开发。负责 FastAPI 服务。"):
    return KnowledgeDocument(
        document_id=document_id,
        entity_id="role-backend",
        title="Python 后端工程师",
        text=text,
        source="official-job-site",
        source_uri=f"https://example.test/jobs/{document_id}",
        version="2026-08-14",
        role_id="backend-engineer",
        skill_ids=["skill_python", "skill_fastapi"],
    )


def test_chunking_is_deterministic_and_keeps_stable_ids():
    text = "第一段职责。第二段要求；第三段技能。" * 30
    first = chunk_text(text, chunk_size=200, overlap=30)
    second = chunk_text(text, chunk_size=200, overlap=30)
    assert first == second
    assert len(first) > 1
    rows = document_chunks(
        _document(text=text), index_version="v1", chunk_size=200, chunk_overlap=30
    )
    assert rows[0]["chunk_id"] == "job-1:0000"
    assert len(rows[0]["content_hash"]) == 64
    assert all(row["document_id"] == "job-1" for row in rows)


def test_incremental_index_and_delete_are_synchronized(tmp_path: Path):
    es, milvus, graph = _ES(), _Milvus(), _Graph()
    manifest = tmp_path / "manifest.json"
    service = JobDocumentRAGService(
        elasticsearch=es, milvus=milvus, neo4j_graph=graph, manifest_path=manifest
    )
    request = KnowledgeIndexRequest(documents=[_document()], index_version="v1")

    indexed = service.index(request)
    assert indexed.status == "indexed"
    assert indexed.backends == {"elasticsearch": "ok", "milvus": "ok"}
    assert set(es.documents) == set(milvus.documents)
    assert json.loads(manifest.read_text(encoding="utf-8"))["documents"]["job-1"]

    deleted = service.delete("job-1")
    assert deleted.status == "deleted"
    assert deleted.deleted["neo4j"] == 2
    assert not es.documents and not milvus.documents
    assert "job-1" not in json.loads(manifest.read_text(encoding="utf-8"))["documents"]


def test_rebuild_removes_documents_missing_from_new_snapshot(tmp_path: Path):
    es, milvus = _ES(), _Milvus()
    service = JobDocumentRAGService(
        elasticsearch=es, milvus=milvus, manifest_path=tmp_path / "manifest.json"
    )
    service.index(
        KnowledgeIndexRequest(documents=[_document("job-1"), _document("job-2")], index_version="v1")
    )
    result = service.rebuild(
        KnowledgeIndexRequest(documents=[_document("job-2")], index_version="v2")
    )
    assert result.status == "rebuilt"
    assert es.rebuilds[0][0] == "v2"
    assert {row["document_id"] for row in milvus.documents.values()} == {"job-2"}


def test_retrieve_fuses_es_milvus_and_reports_graph_trace(tmp_path: Path):
    es, milvus, graph = _ES(), _Milvus(), _Graph()
    service = JobDocumentRAGService(
        elasticsearch=es, milvus=milvus, neo4j_graph=graph, manifest_path=tmp_path / "m.json"
    )
    service.index(KnowledgeIndexRequest(documents=[_document()], index_version="v1"))
    result = service.retrieve(
        KnowledgeRetrieveRequest(query="Python", role_id="backend-engineer", limit=5)
    )
    assert result.hits[0].document_id == "job-1"
    assert set(result.hits[0].retrieval_stages) == {
        "elasticsearch_bm25",
        "milvus_vector",
    }
    assert {trace.stage for trace in result.stages} == {
        "neo4j_expand",
        "elasticsearch_bm25",
        "milvus_vector",
    }
