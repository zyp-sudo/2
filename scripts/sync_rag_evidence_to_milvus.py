"""Synchronize structured RAG evidence into the dedicated Milvus collection."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.core.config import get_settings
from app.services.milvus_talent import EvidenceVectorStore


ROOT = Path(__file__).resolve().parents[1]


def load_documents(path: Path) -> list[dict[str, object]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    documents = []
    for item in payload.get("competencies", []):
        aliases = "、".join(str(alias) for alias in item.get("aliases", []))
        documents.append(
            {
                "evidence_id": item["id"],
                "source_id": item["id"],
                "label": item.get("name", ""),
                "text": f"{item.get('name', '')}；别名：{aliases}",
                "provenance": item.get("source_files", []),
            }
        )
    return documents


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--evidence",
        default=str(ROOT / "data" / "competition" / "evidence_sources.json"),
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    documents = load_documents(Path(args.evidence).resolve())
    if args.dry_run:
        print(json.dumps({"status": "dry-run", "document_count": len(documents)}, ensure_ascii=False))
        return

    settings = get_settings()
    store = EvidenceVectorStore(
        settings.milvus_uri,
        settings.milvus_token,
        settings.milvus_evidence_collection,
        settings.talent_vector_dim,
    )
    print(json.dumps(store.upsert_documents(documents), ensure_ascii=False))


if __name__ == "__main__":
    main()
