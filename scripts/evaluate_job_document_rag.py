"""Evaluate live job-document hybrid retrieval against frozen qrels."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from typing import Any

from app.schemas.competition_rag import KnowledgeRetrieveRequest
from scripts.manage_job_document_rag import build_service


def _dcg(grades: list[int]) -> float:
    return sum(grade / math.log2(rank + 2) for rank, grade in enumerate(grades))


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * percentile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def evaluate(service: Any, dataset_path: Path, output_path: Path, k: int = 10) -> dict[str, Any]:
    raw = dataset_path.read_bytes()
    payload = json.loads(raw.decode("utf-8"))
    metadata = payload.get("metadata") or {}
    cases = payload.get("cases") or []
    metrics: list[dict[str, float]] = []
    latencies: list[float] = []
    case_rows: list[dict[str, Any]] = []

    seen_case_ids: set[str] = set()
    for case in cases:
        case_id = str(case["case_id"])
        if case_id in seen_case_ids:
            raise ValueError(f"duplicate case_id: {case_id}")
        seen_case_ids.add(case_id)
        relevant_chunks = {str(value) for value in case.get("expected_chunk_ids", [])}
        relevant_documents = {str(value) for value in case.get("expected_document_ids", [])}

        started = time.perf_counter()
        response = service.retrieve(
            KnowledgeRetrieveRequest(
                query=str(case["query"]),
                role_id=str(case.get("role_id") or ""),
                limit=k,
            )
        )
        latency_ms = (time.perf_counter() - started) * 1000
        latencies.append(latency_ms)
        retrieved_chunks = [hit.chunk_id for hit in response.hits[:k]]
        retrieved_documents = [hit.document_id for hit in response.hits[:k]]
        relevant = relevant_chunks or relevant_documents
        retrieved = retrieved_chunks if relevant_chunks else retrieved_documents
        hits = [1 if value in relevant else 0 for value in retrieved]
        first = next((rank for rank, value in enumerate(retrieved, 1) if value in relevant), None)
        ideal = [1] * min(k, len(relevant))
        row = {
            f"recall@{k}": len(set(retrieved) & relevant) / len(relevant) if relevant else 1.0,
            f"precision@{k}": sum(hits) / k,
            f"mrr@{k}": 1.0 / first if first else 0.0,
            f"ndcg@{k}": _dcg(hits) / _dcg(ideal) if ideal else 1.0,
            f"hit_rate@{k}": 1.0 if first else 0.0,
        }
        metrics.append(row)
        case_rows.append(
            {
                "case_id": case_id,
                "query_hash": hashlib.sha256(str(case["query"]).encode("utf-8")).hexdigest()[:12],
                "retrieved_chunk_ids": retrieved_chunks,
                "retrieved_document_ids": retrieved_documents,
                "metrics": row,
                "latency_ms": round(latency_ms, 3),
                "stage_statuses": {trace.stage: trace.status for trace in response.stages},
            }
        )

    reviewers = int(metadata.get("independent_reviewers") or 0)
    formal_ready = bool(metadata.get("gold_standard")) and bool(metadata.get("adjudicated")) and reviewers >= 2 and len(cases) >= int(metadata.get("minimum_formal_cases") or 50)
    aggregate = {
        name: round(mean(row[name] for row in metrics), 6) if metrics else None
        for name in [f"recall@{k}", f"precision@{k}", f"mrr@{k}", f"ndcg@{k}", f"hit_rate@{k}"]
    }
    report = {
        "status": "formal_evaluation" if formal_ready else "diagnostic_only",
        "generated_at": datetime.now(UTC).isoformat(),
        "dataset_sha256": hashlib.sha256(raw).hexdigest(),
        "index_version": metadata.get("index_version"),
        "case_count": len(cases),
        "formal_readiness": {
            "ready": formal_ready,
            "gold_standard": bool(metadata.get("gold_standard")),
            "adjudicated": bool(metadata.get("adjudicated")),
            "independent_reviewers": reviewers,
        },
        "metrics": aggregate if formal_ready else None,
        "diagnostic_metrics": aggregate,
        "latency_ms": {
            "mean": round(mean(latencies), 3) if latencies else None,
            "p50": round(_percentile(latencies, 0.5), 3) if latencies else None,
            "p95": round(_percentile(latencies, 0.95), 3) if latencies else None,
        },
        "cases": case_rows,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--output", type=Path, default=Path("outputs/job_document_rag_evaluation.json"))
    parser.add_argument("--k", type=int, default=10)
    args = parser.parse_args()
    report = evaluate(build_service(), args.dataset.resolve(), args.output.resolve(), args.k)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
