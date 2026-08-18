"""Validate two independent TalentMatch annotations and compute agreement.

The script does not infer missing labels.  It validates that every annotated
job belongs to the frozen snapshot, then reports exact agreement, Cohen's kappa
and quadratic weighted kappa.  Disagreements are exported for arbitration.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LABELS = ["0", "1", "2", "3"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def job_ids(path: Path) -> set[str]:
    return {row["record_id"] for row in read_csv(path)}


def kappa(left: list[str], right: list[str]) -> float | None:
    if not left:
        return None
    observed = sum(a == b for a, b in zip(left, right)) / len(left)
    counts_left, counts_right = Counter(left), Counter(right)
    expected = sum((counts_left[label] / len(left)) * (counts_right[label] / len(right)) for label in LABELS)
    return (observed - expected) / (1 - expected) if expected < 1 else 1.0


def weighted_kappa(left: list[str], right: list[str]) -> float | None:
    if not left:
        return None
    size = len(LABELS)
    observed = [[0.0] * size for _ in range(size)]
    for a, b in zip(left, right):
        observed[int(a)][int(b)] += 1 / len(left)
    counts_left, counts_right = Counter(left), Counter(right)
    expected = [
        [(counts_left[str(i)] / len(left)) * (counts_right[str(j)] / len(right)) for j in range(size)]
        for i in range(size)
    ]
    weights = [[((i - j) / (size - 1)) ** 2 for j in range(size)] for i in range(size)]
    numerator = sum(weights[i][j] * observed[i][j] for i in range(size) for j in range(size))
    denominator = sum(weights[i][j] * expected[i][j] for i in range(size) for j in range(size))
    return 1 - numerator / denominator if denominator else 1.0


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else ["annotation_id"]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotator-a", required=True)
    parser.add_argument("--annotator-b", required=True)
    parser.add_argument("--jobs", default=str(ROOT / "data/etl/unified_jobs.csv"))
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    rows_a = read_csv(Path(args.annotator_a))
    rows_b = read_csv(Path(args.annotator_b))
    valid_jobs = job_ids(Path(args.jobs))
    by_a = {row.get("annotation_id", ""): row for row in rows_a}
    by_b = {row.get("annotation_id", ""): row for row in rows_b}
    shared = sorted(set(by_a) & set(by_b) - {""})
    invalid_job_rows: list[dict[str, str]] = []
    complete: list[tuple[dict[str, str], dict[str, str]]] = []
    disagreements: list[dict[str, Any]] = []
    for annotation_id in shared:
        left, right = by_a[annotation_id], by_b[annotation_id]
        for annotator, row in [("A", left), ("B", right)]:
            if row.get("job_record_id") not in valid_jobs:
                invalid_job_rows.append({"annotation_id": annotation_id, "annotator": annotator, "job_record_id": row.get("job_record_id", "")})
        grade_a, grade_b = left.get("relevance_grade", "").strip(), right.get("relevance_grade", "").strip()
        if grade_a in LABELS and grade_b in LABELS and left.get("job_record_id") in valid_jobs and right.get("job_record_id") in valid_jobs:
            complete.append((left, right))
            if grade_a != grade_b:
                disagreements.append(
                    {
                        "annotation_id": annotation_id,
                        "query_id": left.get("query_id", ""),
                        "query": left.get("query", ""),
                        "job_record_id": left.get("job_record_id", ""),
                        "job_title": left.get("job_title", ""),
                        "annotator_A_grade": grade_a,
                        "annotator_B_grade": grade_b,
                        "annotator_A_rationale": left.get("rationale", ""),
                        "annotator_B_rationale": right.get("rationale", ""),
                        "arbitrated_grade": "",
                        "arbitrator_id": "",
                        "arbitration_rationale": "",
                        "arbitration_date": "",
                    }
                )

    left_labels = [left["relevance_grade"].strip() for left, _ in complete]
    right_labels = [right["relevance_grade"].strip() for _, right in complete]
    exact = sum(a == b for a, b in zip(left_labels, right_labels)) / len(complete) if complete else None
    report = {
        "status": "complete" if len(complete) == len(shared) and not invalid_job_rows else "incomplete",
        "annotator_a_rows": len(rows_a),
        "annotator_b_rows": len(rows_b),
        "shared_annotation_ids": len(shared),
        "complete_valid_pairs": len(complete),
        "invalid_job_rows": len(invalid_job_rows),
        "disagreements": len(disagreements),
        "exact_agreement": round(exact, 6) if exact is not None else None,
        "cohen_kappa": round(kappa(left_labels, right_labels), 6) if complete else None,
        "quadratic_weighted_kappa": round(weighted_kappa(left_labels, right_labels), 6) if complete else None,
        "label_scale": {"0": "不相关", "1": "部分相关", "2": "相关", "3": "精确匹配意图"},
        "formal_use_allowed": len(complete) == len(shared) and not invalid_job_rows and len(shared) > 0,
    }
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    (output / "agreement_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(output / "disagreements_for_arbitration.csv", disagreements)
    write_csv(output / "invalid_job_ids.csv", invalid_job_rows)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
