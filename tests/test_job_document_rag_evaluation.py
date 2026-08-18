from __future__ import annotations

import json
from pathlib import Path

from app.schemas.competition_rag import (
    KnowledgeRetrievalHit,
    KnowledgeRetrieveResponse,
    RetrievalStageTrace,
)
from scripts.evaluate_job_document_rag import evaluate


class _Service:
    def retrieve(self, request):
        return KnowledgeRetrieveResponse(
            query_hash="abc",
            hits=[
                KnowledgeRetrievalHit(
                    chunk_id="job-1:0000",
                    document_id="job-1",
                    entity_id="role-1",
                    text="Python",
                    score=1.0,
                    retrieval_stages=["elasticsearch_bm25"],
                )
            ],
            stages=[
                RetrievalStageTrace(
                    stage="elasticsearch_bm25",
                    status="成功（ok）",
                    candidate_count=1,
                )
            ],
        )


def test_live_evaluation_keeps_unreviewed_qrels_diagnostic(tmp_path: Path):
    dataset = tmp_path / "qrels.json"
    dataset.write_text(
        json.dumps(
            {
                "metadata": {
                    "index_version": "v1",
                    "gold_standard": False,
                    "adjudicated": False,
                    "independent_reviewers": 0,
                },
                "cases": [
                    {
                        "case_id": "case-1",
                        "query": "Python",
                        "expected_chunk_ids": ["job-1:0000"],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    output = tmp_path / "report.json"
    report = evaluate(_Service(), dataset, output, k=5)
    assert report["status"] == "diagnostic_only"
    assert report["metrics"] is None
    assert report["diagnostic_metrics"]["recall@5"] == 1.0
    assert len(report["dataset_sha256"]) == 64
    assert output.exists()
