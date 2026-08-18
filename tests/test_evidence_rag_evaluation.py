from __future__ import annotations

import json
from pathlib import Path

from scripts.evaluate_evidence_rag import evaluate


def test_evaluation_report_separates_synthetic_from_formal(tmp_path: Path):
    root = Path(__file__).resolve().parents[1]
    output = tmp_path / "report.json"
    report = evaluate(root / "data/benchmarks/rag_evaluation_v1.json", output, 5)

    assert report["status"] == "仅合成回归（synthetic_regression_only）"
    assert report["formal_metrics"] is None
    assert report["formal_readiness"]["ready"] is False
    assert report["diagnostic_metrics"]["retrieval"]["recall@5"] is not None
    assert output.exists()
    assert json.loads(output.read_text(encoding="utf-8"))["case_count"] == 5
