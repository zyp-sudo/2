"""Evaluate score calibration, hiring-outcome linkage, and group fairness.

The input must contain de-identified assessment rows. Protected-group columns are
used only for offline aggregate auditing and are never model features.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


POSITIVE_OUTCOMES = {"1", "true", "hired", "hire", "offered", "offer", "录用", "发放offer"}
NEGATIVE_OUTCOMES = {"0", "false", "rejected", "reject", "未录用", "淘汰"}


def _number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _binary_outcome(value: Any) -> int | None:
    normalized = str(value if value is not None else "").strip().lower()
    if normalized in POSITIVE_OUTCOMES:
        return 1
    if normalized in NEGATIVE_OUTCOMES:
        return 0
    return None


def load_records(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return [dict(row) for row in csv.DictReader(handle)]
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return [dict(row) for row in payload if isinstance(row, dict)]
    records = payload.get("records", payload.get("items", [])) if isinstance(payload, dict) else []
    return [dict(row) for row in records if isinstance(row, dict)]


def _ece(probabilities: list[float], outcomes: list[int], bins: int = 10) -> tuple[float, list[dict[str, Any]]]:
    curve: list[dict[str, Any]] = []
    total = len(probabilities)
    error = 0.0
    for index in range(bins):
        low, high = index / bins, (index + 1) / bins
        selected = [i for i, value in enumerate(probabilities) if low <= value < high or (index == bins - 1 and value == 1)]
        if not selected:
            continue
        mean_prediction = sum(probabilities[i] for i in selected) / len(selected)
        observed_rate = sum(outcomes[i] for i in selected) / len(selected)
        error += len(selected) / total * abs(mean_prediction - observed_rate)
        curve.append({
            "lower": round(low, 4),
            "upper": round(high, 4),
            "count": len(selected),
            "meanPrediction": round(mean_prediction, 4),
            "observedOutcomeRate": round(observed_rate, 4),
        })
    return round(error, 4), curve


def _brier(probabilities: list[float], outcomes: list[int]) -> float:
    return round(sum((prediction - outcome) ** 2 for prediction, outcome in zip(probabilities, outcomes)) / len(outcomes), 4)


def _auc(scores: list[float], outcomes: list[int]) -> float | None:
    positives = [score for score, outcome in zip(scores, outcomes) if outcome == 1]
    negatives = [score for score, outcome in zip(scores, outcomes) if outcome == 0]
    if not positives or not negatives:
        return None
    wins = sum(1 if positive > negative else 0.5 if positive == negative else 0 for positive in positives for negative in negatives)
    return round(wins / (len(positives) * len(negatives)), 4)


def fit_isotonic(scores: list[float], outcomes: list[int]) -> list[dict[str, float]]:
    grouped: list[dict[str, float]] = []
    for score in sorted(set(scores)):
        values = [outcome for current, outcome in zip(scores, outcomes) if current == score]
        grouped.append({"lower": score, "upper": score, "sum": float(sum(values)), "count": float(len(values))})
    blocks: list[dict[str, float]] = []
    for block in grouped:
        blocks.append(block)
        while len(blocks) >= 2:
            previous, current = blocks[-2], blocks[-1]
            previous_mean = previous["sum"] / previous["count"]
            current_mean = current["sum"] / current["count"]
            if previous_mean <= current_mean:
                break
            blocks[-2:] = [{
                "lower": previous["lower"],
                "upper": current["upper"],
                "sum": previous["sum"] + current["sum"],
                "count": previous["count"] + current["count"],
            }]
    return [{
        "lowerScore": round(block["lower"], 4),
        "upperScore": round(block["upper"], 4),
        "probability": round(block["sum"] / block["count"], 6),
        "samples": int(block["count"]),
    } for block in blocks]


def apply_isotonic(score: float, mapping: list[dict[str, float]]) -> float:
    if not mapping:
        return score / 100
    for block in mapping:
        if score <= block["upperScore"]:
            return block["probability"]
    return mapping[-1]["probability"]


def _holdout(candidate_id: str, assessment_id: str) -> bool:
    key = candidate_id or assessment_id
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return int.from_bytes(digest[:2], "big") % 5 == 0


def _wilson(successes: int, total: int) -> list[float] | None:
    if total <= 0:
        return None
    z = 1.96
    rate = successes / total
    denominator = 1 + z * z / total
    center = (rate + z * z / (2 * total)) / denominator
    margin = z * math.sqrt(rate * (1 - rate) / total + z * z / (4 * total * total)) / denominator
    return [round(max(0, center - margin), 4), round(min(1, center + margin), 4)]


def _fairness(records: list[dict[str, Any]], protected_columns: Iterable[str], threshold: float, min_group: int) -> dict[str, Any]:
    audits: dict[str, Any] = {}
    for column in protected_columns:
        values = sorted({str(row.get(column, "")).strip() for row in records if str(row.get(column, "")).strip()})
        groups: list[dict[str, Any]] = []
        for value in values:
            members = [row for row in records if str(row.get(column, "")).strip() == value]
            selected = sum(1 for row in members if row["score"] >= threshold)
            labelled = [row for row in members if row["outcome"] is not None]
            positives = [row for row in labelled if row["outcome"] == 1]
            negatives = [row for row in labelled if row["outcome"] == 0]
            true_positives = sum(1 for row in positives if row["score"] >= threshold)
            false_positives = sum(1 for row in negatives if row["score"] >= threshold)
            groups.append({
                "group": value,
                "count": len(members),
                "eligibleForComparison": len(members) >= min_group,
                "meanScore": round(sum(row["score"] for row in members) / len(members), 2),
                "selectionRate": round(selected / len(members), 4),
                "selectionRate95CI": _wilson(selected, len(members)),
                "linkedOutcomeCount": len(labelled),
                "observedPositiveRate": round(sum(row["outcome"] for row in labelled) / len(labelled), 4) if labelled else None,
                "truePositiveRate": round(true_positives / len(positives), 4) if positives else None,
                "falsePositiveRate": round(false_positives / len(negatives), 4) if negatives else None,
            })
        eligible = [group for group in groups if group["eligibleForComparison"]]
        if len(eligible) < 2:
            audits[column] = {"status": "insufficient_group_samples", "minimumPerGroup": min_group, "groups": groups}
            continue
        highest_selection = max(group["selectionRate"] for group in eligible)
        for group in groups:
            group["disparateImpactRatio"] = round(group["selectionRate"] / highest_selection, 4) if highest_selection else None
        selection_gap = max(group["selectionRate"] for group in eligible) - min(group["selectionRate"] for group in eligible)
        tprs = [group["truePositiveRate"] for group in eligible if group["truePositiveRate"] is not None]
        opportunity_gap = max(tprs) - min(tprs) if len(tprs) >= 2 else None
        threshold_breach = any(group.get("disparateImpactRatio") is not None and group["disparateImpactRatio"] < 0.8 for group in eligible)
        threshold_breach = threshold_breach or (opportunity_gap is not None and opportunity_gap > 0.1)
        audits[column] = {
            "status": "review_required" if threshold_breach else "no_threshold_breach_observed",
            "minimumPerGroup": min_group,
            "selectionRateDifference": round(selection_gap, 4),
            "equalOpportunityDifference": round(opportunity_gap, 4) if opportunity_gap is not None else None,
            "diagnosticThresholds": {"disparateImpactRatio": 0.8, "equalOpportunityDifference": 0.1},
            "groups": groups,
        }
    if not audits:
        return {"status": "not_evaluated_no_group_data", "attributes": {}}
    statuses = {item["status"] for item in audits.values()}
    overall = "review_required" if "review_required" in statuses else (
        "insufficient_group_samples" if "insufficient_group_samples" in statuses else "no_threshold_breach_observed"
    )
    return {"status": overall, "attributes": audits}


def analyze_records(
    source_records: list[dict[str, Any]],
    protected_columns: list[str] | None = None,
    threshold: float = 60,
    min_total: int = 100,
    min_class: int = 20,
    min_group: int = 30,
    score_version: str | None = None,
) -> dict[str, Any]:
    protected = protected_columns or sorted({key for row in source_records for key in row if key.startswith("group_")})
    records: list[dict[str, Any]] = []
    invalid_scores = 0
    for index, row in enumerate(source_records):
        score = _number(row.get("score"))
        if score is None or score < 0 or score > 100:
            invalid_scores += 1
            continue
        normalized = dict(row)
        normalized.update({
            "assessment_id": str(row.get("assessment_id", row.get("assessmentId", f"row-{index}"))),
            "candidate_id": str(row.get("candidate_id", row.get("candidateId", ""))),
            "score": score,
            "score_version": str(row.get("score_version", row.get("scoreVersion", "unspecified"))).strip() or "unspecified",
            "outcome": _binary_outcome(row.get("outcome", row.get("decision"))),
        })
        records.append(normalized)

    if score_version:
        records = [row for row in records if row["score_version"] == score_version]

    labelled = [row for row in records if row["outcome"] is not None]
    positive_count = sum(row["outcome"] for row in labelled)
    negative_count = len(labelled) - positive_count
    reasons = []
    if len(labelled) < min_total:
        reasons.append(f"linked outcomes {len(labelled)} < required {min_total}")
    if positive_count < min_class:
        reasons.append(f"positive outcomes {positive_count} < required {min_class}")
    if negative_count < min_class:
        reasons.append(f"negative outcomes {negative_count} < required {min_class}")

    source_counts = Counter(str(row.get("outcome_source", row.get("outcomeSource", "unspecified"))) for row in labelled)
    version_counts = Counter(row["score_version"] for row in labelled)
    mixed_score_versions = len(version_counts) > 1
    if mixed_score_versions:
        reasons.append("multiple score versions are mixed; rerun with --score-version")
    base_status = "ready" if not reasons else ("no_records" if not records else "insufficient_outcomes")
    if mixed_score_versions:
        base_status = "mixed_score_versions"
    report: dict[str, Any] = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "status": base_status,
        "dataGovernance": {
            "protectedAttributesUsedForScoring": False,
            "protectedAttributesPurpose": "offline aggregate audit only",
            "attributeCollectionRule": "use only explicitly supplied, authorized and de-identified group labels; never infer protected attributes",
            "automatedHiringDecision": False,
        },
        "outcomeLinkage": {
            "assessmentCount": len(records),
            "linkedOutcomeCount": len(labelled),
            "coverage": round(len(labelled) / len(records), 4) if records else 0,
            "positiveCount": positive_count,
            "negativeCount": negative_count,
            "sourceCounts": dict(source_counts),
            "scoreVersionCounts": dict(version_counts),
            "selectedScoreVersion": score_version,
            "invalidScoreRows": invalid_scores,
        },
        "calibration": {
            "status": "ready" if not reasons else ("mixed_score_versions" if mixed_score_versions else "insufficient_outcomes"),
            "minimumRequirements": {"total": min_total, "positive": min_class, "negative": min_class},
            "reasons": reasons,
            "interpretation": "Calibration estimates an outcome association for a frozen score version; it does not turn the score into an automatic hiring decision.",
        },
    }

    if not reasons:
        train = [row for row in labelled if not _holdout(row["candidate_id"], row["assessment_id"])]
        test = [row for row in labelled if _holdout(row["candidate_id"], row["assessment_id"])]
        train_outcomes = [row["outcome"] for row in train]
        test_outcomes = [row["outcome"] for row in test]
        if len(test) < max(20, min_total // 5) or len(set(test_outcomes)) < 2 or len(set(train_outcomes)) < 2:
            report["calibration"].update({
                "status": "insufficient_holdout",
                "reasons": ["deterministic candidate-level holdout lacks enough rows or both outcome classes"],
                "trainCount": len(train),
                "holdoutCount": len(test),
            })
            report["status"] = "insufficient_holdout"
        else:
            mapping = fit_isotonic([row["score"] for row in train], train_outcomes)
            raw_probabilities = [row["score"] / 100 for row in test]
            calibrated_probabilities = [apply_isotonic(row["score"], mapping) for row in test]
            raw_ece, raw_curve = _ece(raw_probabilities, test_outcomes)
            calibrated_ece, calibrated_curve = _ece(calibrated_probabilities, test_outcomes)
            report["calibration"].update({
                "trainCount": len(train),
                "holdoutCount": len(test),
                "split": "sha256(candidate_id) deterministic 80/20 holdout",
                "associationAUC": _auc([row["score"] for row in test], test_outcomes),
                "raw": {"brierScore": _brier(raw_probabilities, test_outcomes), "expectedCalibrationError": raw_ece, "curve": raw_curve},
                "isotonic": {"brierScore": _brier(calibrated_probabilities, test_outcomes), "expectedCalibrationError": calibrated_ece, "curve": calibrated_curve, "mapping": mapping},
            })

    report["fairness"] = _fairness(records, protected, threshold, min_group)
    report["fairness"].update({
        "selectionThreshold": threshold,
        "protectedColumns": protected,
        "interpretation": "Group metrics are diagnostic review signals, not proof of fairness or discrimination; small groups remain unevaluated.",
    })
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--protected", default="", help="comma-separated de-identified group columns; defaults to group_* columns")
    parser.add_argument("--threshold", type=float, default=60)
    parser.add_argument("--min-total", type=int, default=100)
    parser.add_argument("--min-class", type=int, default=20)
    parser.add_argument("--min-group", type=int, default=30)
    parser.add_argument("--score-version", default="", help="evaluate one frozen score version; required when the input mixes versions")
    args = parser.parse_args()
    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()
    protected = [item.strip() for item in args.protected.split(",") if item.strip()] or None
    report = analyze_records(
        load_records(input_path),
        protected,
        args.threshold,
        args.min_total,
        args.min_class,
        args.min_group,
        args.score_version.strip() or None,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
