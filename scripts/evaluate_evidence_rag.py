"""Evaluate evidence retrieval and claim faithfulness with frozen cases.

This runner intentionally separates synthetic regression checks from formal,
independently reviewed evaluation.  It never upgrades diagnostic numbers into
production claims merely because the code executed successfully.
"""

from __future__ import annotations

import argparse
import json
import math
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from typing import Any

from app.schemas.competition_rag import EvidenceGenerateRequest
from app.services.competition_rag import CompetitionRAGService


ROOT = Path(__file__).resolve().parents[1]


def _dcg(grades: list[int]) -> float:
    return sum(grade / math.log2(rank + 2) for rank, grade in enumerate(grades))


def _rank_metrics(retrieved: list[str], relevant: set[str], k: int) -> dict[str, float]:
    top = retrieved[:k]
    hits = [1 if item in relevant else 0 for item in top]
    first = next((rank for rank, item in enumerate(top, 1) if item in relevant), None)
    ideal = [1] * min(k, len(relevant))
    return {
        f"recall@{k}": len(set(top) & relevant) / len(relevant) if relevant else 1.0,
        f"mrr@{k}": 1.0 / first if first else 0.0,
        f"ndcg@{k}": _dcg(hits) / _dcg(ideal) if ideal else 1.0,
    }


def evaluate(dataset_path: Path, output_path: Path, k: int = 5) -> dict[str, Any]:
    payload = json.loads(dataset_path.read_text(encoding="utf-8"))
    metadata = payload.get("metadata") or {}
    cases = payload.get("cases") or []
    service = CompetitionRAGService(
        audit_path=Path(tempfile.gettempdir()) / "talentmatch-rag-evaluation-audit.jsonl"
    )

    retrieval_rows: list[dict[str, float]] = []
    case_results: list[dict[str, Any]] = []
    published_claims = 0
    published_with_citations = 0
    correctly_grounded_publications = 0
    unsupported_publications = 0
    unsupported_cases = 0
    correct_abstentions = 0
    valid_citations = 0
    relevant_citations = 0
    citation_count = 0

    known_ids = set(service._comp_by_id)
    for case in cases:
        request = EvidenceGenerateRequest(
            role_id=str(case["role_id"]),
            question=str(case.get("question") or "证据评测"),
            candidate_claims=[str(case["claim"])],
        )
        result = service.generate(request)
        trace = result.retrieval_trace[0]
        retrieved = trace.selected_source_ids
        relevant = {str(item) for item in case.get("expected_source_ids", [])}
        expected_supported = bool(case.get("expected_supported", bool(relevant)))

        if relevant:
            metric_row = _rank_metrics(retrieved, relevant, k)
            retrieval_rows.append(metric_row)
        else:
            metric_row = {}

        if not expected_supported:
            unsupported_cases += 1
            if result.blocked_claims and not result.claims:
                correct_abstentions += 1

        for claim in result.claims:
            published_claims += 1
            citation_ids = {item.source_id.split("@", 1)[0] for item in claim.citations}
            if claim.citations:
                published_with_citations += 1
            citation_count += len(claim.citations)
            valid_citations += sum(
                citation.source_id.split("@", 1)[0] in known_ids
                or citation.source_type in {"elasticsearch", "milvus", "neo4j"}
                for citation in claim.citations
            )
            relevant_citations += sum(citation_id in relevant for citation_id in citation_ids)
            grounded = expected_supported and (not relevant or bool(citation_ids & relevant))
            if grounded:
                correctly_grounded_publications += 1
            else:
                unsupported_publications += 1

        case_results.append(
            {
                "case_id": case.get("case_id"),
                "expected_supported": expected_supported,
                "published": bool(result.claims),
                "blocked": bool(result.blocked_claims),
                "retrieved_source_ids": retrieved[:k],
                "expected_source_ids": sorted(relevant),
                "retrieval_metrics": metric_row,
                "confidence": result.confidence,
                "stage_statuses": {
                    stage.stage: stage.status for stage in trace.stages
                },
            }
        )

    reviewers = int(metadata.get("independent_reviewers") or 0)
    gold_standard = bool(metadata.get("gold_standard"))
    formal_ready = gold_standard and reviewers >= 2 and len(cases) >= int(
        metadata.get("minimum_formal_cases") or 50
    )
    retrieval_summary = {
        metric: round(mean(row[metric] for row in retrieval_rows), 6)
        if retrieval_rows
        else None
        for metric in [f"recall@{k}", f"mrr@{k}", f"ndcg@{k}"]
    }
    faithfulness = {
        "citation_coverage": round(published_with_citations / published_claims, 6)
        if published_claims
        else None,
        "citation_validity": round(valid_citations / citation_count, 6)
        if citation_count
        else None,
        "citation_relevance_precision": round(relevant_citations / citation_count, 6)
        if citation_count
        else None,
        "grounded_publication_rate": round(
            correctly_grounded_publications / published_claims, 6
        )
        if published_claims
        else None,
        "unsupported_publication_rate": round(
            unsupported_publications / published_claims, 6
        )
        if published_claims
        else 0.0,
        "correct_abstention_rate": round(correct_abstentions / unsupported_cases, 6)
        if unsupported_cases
        else None,
    }
    report = {
        "status": "正式评测（formal_evaluation）"
        if formal_ready
        else "仅合成回归（synthetic_regression_only）",
        "generated_at": datetime.now(UTC).isoformat(),
        "dataset": str(dataset_path.relative_to(ROOT)).replace("\\", "/"),
        "case_count": len(cases),
        "formal_readiness": {
            "ready": formal_ready,
            "gold_standard": gold_standard,
            "independent_reviewers": reviewers,
            "blockers": []
            if formal_ready
            else [
                "当前用例为开发者构造的回归集，不是独立双人标注金标准",
                "用例规模不足以外推生产准确率",
            ],
        },
        "diagnostic_metrics": {
            "retrieval": retrieval_summary,
            "faithfulness": faithfulness,
        },
        "formal_metrics": {
            "retrieval": retrieval_summary,
            "faithfulness": faithfulness,
        }
        if formal_ready
        else None,
        "cases": case_results,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset",
        default=str(ROOT / "data" / "benchmarks" / "rag_evaluation_v1.json"),
    )
    parser.add_argument(
        "--output",
        default=str(ROOT / "outputs" / "rag_evaluation_report.json"),
    )
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()
    report = evaluate(Path(args.dataset).resolve(), Path(args.output).resolve(), args.k)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
