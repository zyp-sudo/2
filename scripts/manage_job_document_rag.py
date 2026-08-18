"""Manage the versioned job-document RAG index from JSON or JSONL sources."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from app.api.deps import get_graph_repository
from app.core.config import get_settings
from app.schemas.competition_rag import (
    KnowledgeDocument,
    KnowledgeIndexRequest,
    KnowledgeRetrieveRequest,
)
from app.services.es_client import get_es_client
from app.services.job_document_rag import JobDocumentRAGService, document_chunks
from app.services.milvus_talent import EvidenceVectorStore


def load_documents(path: Path) -> list[KnowledgeDocument]:
    if path.suffix.lower() == ".jsonl":
        values = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    else:
        payload = json.loads(path.read_text(encoding="utf-8"))
        values = payload.get("documents", []) if isinstance(payload, dict) else payload
    if not isinstance(values, list):
        raise ValueError("input must be a JSON list or an object containing documents")
    return [KnowledgeDocument.model_validate(value) for value in values]


def build_service() -> JobDocumentRAGService:
    settings = get_settings()
    vector_store = EvidenceVectorStore(
        settings.milvus_uri,
        settings.milvus_token,
        settings.milvus_evidence_collection,
        settings.talent_vector_dim,
    )
    return JobDocumentRAGService(
        elasticsearch=get_es_client(),
        milvus=vector_store,
        neo4j_graph=get_graph_repository(),
    )


def _print(value: Any) -> None:
    if hasattr(value, "model_dump"):
        value = value.model_dump()
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    for name in ("index", "rebuild"):
        command = subparsers.add_parser(name)
        command.add_argument("input", type=Path)
        command.add_argument("--index-version", required=True)
        command.add_argument("--chunk-size", type=int, default=800)
        command.add_argument("--chunk-overlap", type=int, default=120)
        command.add_argument("--dry-run", action="store_true")

    delete = subparsers.add_parser("delete")
    delete.add_argument("document_id")

    retrieve = subparsers.add_parser("retrieve")
    retrieve.add_argument("query")
    retrieve.add_argument("--role-id", default="")
    retrieve.add_argument("--limit", type=int, default=10)

    args = parser.parse_args()
    if args.command in {"index", "rebuild"}:
        documents = load_documents(args.input.resolve())
        request = KnowledgeIndexRequest(
            documents=documents,
            index_version=args.index_version,
            chunk_size=args.chunk_size,
            chunk_overlap=args.chunk_overlap,
        )
        if args.dry_run:
            chunks = [
                chunk
                for document in documents
                for chunk in document_chunks(
                    document,
                    index_version=request.index_version,
                    chunk_size=request.chunk_size,
                    chunk_overlap=request.chunk_overlap,
                )
            ]
            _print(
                {
                    "status": "dry_run",
                    "index_version": request.index_version,
                    "document_count": len(documents),
                    "chunk_count": len(chunks),
                }
            )
            return
        service = build_service()
        _print(service.index(request) if args.command == "index" else service.rebuild(request))
        return

    service = build_service()
    if args.command == "delete":
        _print(service.delete(args.document_id))
    else:
        _print(
            service.retrieve(
                KnowledgeRetrieveRequest(query=args.query, role_id=args.role_id, limit=args.limit)
            )
        )


if __name__ == "__main__":
    main()
