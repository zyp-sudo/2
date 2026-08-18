"""Deterministic skill-demand forecasting and concept-drift detection.

The service reads the canonical ``data/kg/skill_trends.csv`` artifact.  It
uses an ordinary least-squares linear trend for short (3--6 month)
forecasts and reports analytical confidence and prediction intervals.  Concept drift is
measured as Jensen--Shannon divergence between baseline and recent skill
demand distributions for the same stable role id.  A separate industry-level
artifact supports gated linear transfer between industries; weak or sparse
relationships are refused instead of extrapolated.

The implementation deliberately returns ``insufficient_data`` instead of
extrapolating when a series has fewer than four monthly observations or fewer
than two non-zero observations.
"""

from __future__ import annotations

import csv
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import NormalDist
from typing import Any, Iterable


_PROJECT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"
_SKILL_TRENDS_PATH = _PROJECT_DATA_DIR / "kg" / "skill_trends.csv"
_INDUSTRY_SKILL_TRENDS_PATH = _PROJECT_DATA_DIR / "kg" / "industry_skill_trends.csv"

_MIN_OBSERVATIONS = 4
_MIN_NON_ZERO_OBSERVATIONS = 2
_MIN_TRANSFER_OVERLAP = 4
_MIN_TRANSFER_R_SQUARED = 0.25
_DRIFT_WATCH_THRESHOLD = 0.10
_DRIFT_ALERT_THRESHOLD = 0.25


def _read_rows(path: Path | None = None) -> list[dict[str, str]]:
    path = path or _SKILL_TRENDS_PATH
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _parse_period(period: str) -> tuple[int, int]:
    try:
        parsed = datetime.strptime(period, "%Y-%m")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid monthly period: {period!r}") from exc
    return parsed.year, parsed.month


def _period_index(period: str) -> int:
    year, month = _parse_period(period)
    return year * 12 + month - 1


def _period_from_index(index: int) -> str:
    year, month_zero = divmod(index, 12)
    return f"{year:04d}-{month_zero + 1:02d}"


def _month_range(first: str, last: str) -> list[str]:
    start = _period_index(first)
    end = _period_index(last)
    return [_period_from_index(index) for index in range(start, end + 1)]


def _safe_int(value: Any) -> int:
    try:
        return max(0, int(float(value or 0)))
    except (TypeError, ValueError):
        return 0


def _linear_forecast(
    values: list[int],
    *,
    horizon_months: int,
    confidence_level: float,
) -> tuple[list[dict[str, float]], float, float]:
    """Forecast monthly demand with OLS confidence and prediction intervals.

    Returns forecast values without periods, monthly slope and R-squared.
    The interval includes residual uncertainty and extrapolation uncertainty.
    """
    n = len(values)
    x_values = [float(index) for index in range(n)]
    y_values = [float(value) for value in values]
    x_mean = sum(x_values) / n
    y_mean = sum(y_values) / n
    sxx = sum((x - x_mean) ** 2 for x in x_values)
    slope = (
        sum((x - x_mean) * (y - y_mean) for x, y in zip(x_values, y_values)) / sxx
        if sxx > 0
        else 0.0
    )
    intercept = y_mean - slope * x_mean
    fitted = [intercept + slope * x for x in x_values]
    residual_sum_squares = sum((actual - expected) ** 2 for actual, expected in zip(y_values, fitted))
    total_sum_squares = sum((actual - y_mean) ** 2 for actual in y_values)
    r_squared = 1.0 - residual_sum_squares / total_sum_squares if total_sum_squares > 0 else 1.0
    residual_variance = residual_sum_squares / max(1, n - 2)
    z_score = NormalDist().inv_cdf(0.5 + confidence_level / 2.0)

    predictions: list[dict[str, float]] = []
    for offset in range(1, horizon_months + 1):
        x_future = float(n - 1 + offset)
        center = intercept + slope * x_future
        leverage = 1.0 / n + ((x_future - x_mean) ** 2 / sxx if sxx > 0 else 0.0)
        confidence_standard_error = math.sqrt(residual_variance * leverage)
        prediction_standard_error = math.sqrt(
            residual_variance
            * (1.0 + leverage)
        )
        confidence_lower = max(0.0, center - z_score * confidence_standard_error)
        confidence_upper = max(0.0, center + z_score * confidence_standard_error)
        lower = max(0.0, center - z_score * prediction_standard_error)
        upper = max(0.0, center + z_score * prediction_standard_error)
        predictions.append(
            {
                "demand": round(max(0.0, center), 2),
                "confidence_lower": round(confidence_lower, 2),
                "confidence_upper": round(confidence_upper, 2),
                "lower": round(lower, 2),
                "upper": round(upper, 2),
            }
        )
    return predictions, round(slope, 6), round(max(0.0, min(1.0, r_squared)), 4)


def _fit_linear_transfer(source: list[float], target: list[float]) -> tuple[float, float, float, float]:
    """Fit ``target = intercept + slope * source`` for cross-industry transfer.

    The returned residual standard error is used to widen the source forecast
    interval.  Keeping the calibration parameters in the response makes the
    extrapolation reproducible and reviewable.
    """
    if len(source) != len(target) or len(source) < 2:
        raise ValueError("source and target require at least two paired observations")
    source_mean = sum(source) / len(source)
    target_mean = sum(target) / len(target)
    sxx = sum((value - source_mean) ** 2 for value in source)
    slope = (
        sum((x - source_mean) * (y - target_mean) for x, y in zip(source, target)) / sxx
        if sxx > 0
        else 0.0
    )
    intercept = target_mean - slope * source_mean
    fitted = [intercept + slope * value for value in source]
    residual_sum_squares = sum((actual - expected) ** 2 for actual, expected in zip(target, fitted))
    total_sum_squares = sum((actual - target_mean) ** 2 for actual in target)
    r_squared = 1.0 - residual_sum_squares / total_sum_squares if total_sum_squares > 0 else 1.0
    residual_standard_error = math.sqrt(residual_sum_squares / max(1, len(source) - 2))
    return intercept, slope, max(0.0, min(1.0, r_squared)), residual_standard_error


def _distribution(rows: Iterable[dict[str, Any]], periods: set[str]) -> dict[str, float]:
    counts: dict[str, int] = defaultdict(int)
    for row in rows:
        if row["period"] in periods:
            counts[row["skill"]] += row["demand"]
    total = sum(counts.values())
    if total <= 0:
        return {}
    return {skill: count / total for skill, count in counts.items()}


def _jensen_shannon(left: dict[str, float], right: dict[str, float]) -> float:
    """Return base-2 Jensen--Shannon divergence in the closed interval [0, 1]."""
    if not left or not right:
        return 0.0
    skills = set(left) | set(right)
    midpoint = {skill: (left.get(skill, 0.0) + right.get(skill, 0.0)) / 2.0 for skill in skills}

    def kl(source: dict[str, float]) -> float:
        return sum(
            probability * math.log2(probability / midpoint[skill])
            for skill, probability in source.items()
            if probability > 0 and midpoint[skill] > 0
        )

    return max(0.0, min(1.0, 0.5 * kl(left) + 0.5 * kl(right)))


def _drift_signal(
    role_rows: list[dict[str, Any]],
    periods: list[str],
    *,
    window_months: int,
) -> dict[str, Any]:
    required = window_months * 2
    if len(periods) < required:
        return {
            "status": "insufficient_data",
            "reason": f"at least {required} role-active monthly windows are required",
            "baseline_periods": [],
            "recent_periods": periods[-window_months:],
            "js_divergence": None,
            "watch_threshold": _DRIFT_WATCH_THRESHOLD,
            "alert_threshold": _DRIFT_ALERT_THRESHOLD,
            "rising_skills": [],
            "declining_skills": [],
        }

    baseline_periods = periods[-required:-window_months]
    recent_periods = periods[-window_months:]
    baseline = _distribution(role_rows, set(baseline_periods))
    recent = _distribution(role_rows, set(recent_periods))
    if not baseline or not recent:
        return {
            "status": "insufficient_data",
            "reason": "baseline or recent skill distribution is empty",
            "baseline_periods": baseline_periods,
            "recent_periods": recent_periods,
            "js_divergence": None,
            "watch_threshold": _DRIFT_WATCH_THRESHOLD,
            "alert_threshold": _DRIFT_ALERT_THRESHOLD,
            "rising_skills": [],
            "declining_skills": [],
        }

    divergence = _jensen_shannon(baseline, recent)
    if divergence >= _DRIFT_ALERT_THRESHOLD:
        status = "drift_detected"
    elif divergence >= _DRIFT_WATCH_THRESHOLD:
        status = "watch"
    else:
        status = "stable"

    deltas = [
        {
            "skill": skill,
            "baseline_share": round(baseline.get(skill, 0.0), 6),
            "recent_share": round(recent.get(skill, 0.0), 6),
            "share_change": round(recent.get(skill, 0.0) - baseline.get(skill, 0.0), 6),
        }
        for skill in set(baseline) | set(recent)
    ]
    rising = sorted((item for item in deltas if item["share_change"] > 0), key=lambda item: item["share_change"], reverse=True)[:10]
    declining = sorted((item for item in deltas if item["share_change"] < 0), key=lambda item: item["share_change"])[:10]
    return {
        "status": status,
        "reason": "skill demand distribution compared with Jensen-Shannon divergence",
        "baseline_periods": baseline_periods,
        "recent_periods": recent_periods,
        "js_divergence": round(divergence, 6),
        "watch_threshold": _DRIFT_WATCH_THRESHOLD,
        "alert_threshold": _DRIFT_ALERT_THRESHOLD,
        "rising_skills": rising,
        "declining_skills": declining,
    }


def forecast_role_skills(
    role_id: str,
    *,
    horizon_months: int = 3,
    confidence_level: float = 0.95,
    drift_window_months: int = 2,
    skill: str | None = None,
    limit: int = 10,
    rows: list[dict[str, str]] | None = None,
) -> dict[str, Any] | None:
    """Forecast skill demand and detect distribution drift for one role id."""
    if not 3 <= horizon_months <= 6:
        raise ValueError("horizon_months must be between 3 and 6")
    if not 0.80 <= confidence_level <= 0.99:
        raise ValueError("confidence_level must be between 0.80 and 0.99")
    if not 2 <= drift_window_months <= 6:
        raise ValueError("drift_window_months must be between 2 and 6")
    if not 1 <= limit <= 50:
        raise ValueError("limit must be between 1 and 50")

    raw_rows = rows if rows is not None else _read_rows()
    role_rows: list[dict[str, Any]] = []
    role_name = ""
    for row in raw_rows:
        if str(row.get("role_id") or "").strip() != role_id:
            continue
        period = str(row.get("period") or "").strip()
        skill_name = str(row.get("skill") or "").strip()
        if not period or not skill_name:
            continue
        try:
            _parse_period(period)
        except ValueError:
            continue
        role_name = role_name or str(row.get("role") or role_id).strip()
        role_rows.append(
            {
                "period": period,
                "skill": skill_name,
                "dimension": str(row.get("dimension") or "").strip(),
                "demand": _safe_int(row.get("demand")),
                "source_count": _safe_int(row.get("source_count")),
                "evidence_count": _safe_int(row.get("evidence_count")),
            }
        )
    if not role_rows:
        return None

    active_periods = sorted({row["period"] for row in role_rows}, key=_period_index)
    all_periods = _month_range(active_periods[0], active_periods[-1])
    by_skill_period: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in role_rows:
        by_skill_period[row["skill"]][row["period"]] = row

    if skill is not None:
        requested = [name for name in by_skill_period if name.casefold() == skill.strip().casefold()]
        skill_names = requested
    else:
        skill_names = sorted(
            by_skill_period,
            key=lambda name: (-sum(item["demand"] for item in by_skill_period[name].values()), name.casefold()),
        )[:limit]

    future_periods = [
        _period_from_index(_period_index(all_periods[-1]) + offset)
        for offset in range(1, horizon_months + 1)
    ]
    forecasts: list[dict[str, Any]] = []
    for skill_name in skill_names:
        observations = [by_skill_period[skill_name].get(period, {}).get("demand", 0) for period in all_periods]
        non_zero = sum(value > 0 for value in observations)
        history = [
            {
                "period": period,
                "demand": int(by_skill_period[skill_name].get(period, {}).get("demand", 0)),
                "source_count": int(by_skill_period[skill_name].get(period, {}).get("source_count", 0)),
                "evidence_count": int(by_skill_period[skill_name].get(period, {}).get("evidence_count", 0)),
            }
            for period in all_periods
        ]
        base = {
            "skill": skill_name,
            "dimension": next((row["dimension"] for row in role_rows if row["skill"] == skill_name), ""),
            "history": history,
            "observation_count": len(observations),
            "non_zero_observation_count": non_zero,
        }
        if len(observations) < _MIN_OBSERVATIONS or non_zero < _MIN_NON_ZERO_OBSERVATIONS:
            forecasts.append(
                {
                    **base,
                    "status": "insufficient_data",
                    "reason": (
                        f"requires at least {_MIN_OBSERVATIONS} monthly observations and "
                        f"{_MIN_NON_ZERO_OBSERVATIONS} non-zero observations"
                    ),
                    "monthly_slope": None,
                    "r_squared": None,
                    "forecast": [],
                }
            )
            continue
        values, slope, r_squared = _linear_forecast(
            observations,
            horizon_months=horizon_months,
            confidence_level=confidence_level,
        )
        forecasts.append(
            {
                **base,
                "status": "ok",
                "reason": None,
                "monthly_slope": slope,
                "r_squared": r_squared,
                "forecast": [
                    {"period": period, **value}
                    for period, value in zip(future_periods, values)
                ],
            }
        )

    return {
        "role_id": role_id,
        "role": role_name or role_id,
        "data_from": all_periods[0],
        "data_until": all_periods[-1],
        "horizon_months": horizon_months,
        "confidence_level": confidence_level,
        "model": {
            "name": "linear_ols",
            "target": "monthly_skill_demand",
            "interval": "analytical_mean_confidence_and_prediction_intervals_normal_approximation",
            "minimum_observations": _MIN_OBSERVATIONS,
            "minimum_non_zero_observations": _MIN_NON_ZERO_OBSERVATIONS,
        },
        "forecasts": forecasts,
        "drift": _drift_signal(role_rows, all_periods, window_months=drift_window_months),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def list_cross_industry_options(
    *,
    role_id: str | None = None,
    rows: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Return evidence-backed industries, roles and skills available for transfer."""
    raw_rows = rows if rows is not None else _read_rows(_INDUSTRY_SKILL_TRENDS_PATH)
    usable = [
        row
        for row in raw_rows
        if str(row.get("industry") or "").strip()
        and str(row.get("role_id") or "").strip()
        and (role_id is None or str(row.get("role_id") or "").strip() == role_id)
    ]
    industries = sorted({str(row["industry"]).strip() for row in usable})
    roles: dict[str, str] = {}
    for row in usable:
        stable_id = str(row.get("role_id") or "").strip()
        roles.setdefault(stable_id, str(row.get("role") or stable_id).strip())
    return {
        "industries": industries,
        "roles": [{"role_id": stable_id, "role": roles[stable_id]} for stable_id in sorted(roles)],
        "skills": sorted({str(row.get("skill") or "").strip() for row in usable if str(row.get("skill") or "").strip()}),
        "row_count": len(usable),
    }


def forecast_cross_industry_skills(
    role_id: str,
    source_industry: str,
    target_industry: str,
    *,
    horizon_months: int = 3,
    confidence_level: float = 0.95,
    skill: str | None = None,
    limit: int = 10,
    rows: list[dict[str, str]] | None = None,
) -> dict[str, Any] | None:
    """Transfer a source-industry skill trend to a target industry.

    A per-skill OLS calibration is fitted on months observed in both domains.
    Transfer is blocked unless there are enough paired months, enough non-zero
    observations, and at least modest in-sample explanatory power.  This is an
    auditable candidate-discovery baseline, not evidence of causal portability.
    """
    if not 3 <= horizon_months <= 6:
        raise ValueError("horizon_months must be between 3 and 6")
    if not 0.80 <= confidence_level <= 0.99:
        raise ValueError("confidence_level must be between 0.80 and 0.99")
    if not 1 <= limit <= 50:
        raise ValueError("limit must be between 1 and 50")
    source_industry = source_industry.strip()
    target_industry = target_industry.strip()
    if not source_industry or not target_industry:
        raise ValueError("source_industry and target_industry are required")
    if source_industry.casefold() == target_industry.casefold():
        raise ValueError("source_industry and target_industry must be different")

    raw_rows = rows if rows is not None else _read_rows(_INDUSTRY_SKILL_TRENDS_PATH)
    selected: list[dict[str, Any]] = []
    role_name = ""
    for row in raw_rows:
        if str(row.get("role_id") or "").strip() != role_id:
            continue
        industry = str(row.get("industry") or "").strip()
        if industry.casefold() not in {source_industry.casefold(), target_industry.casefold()}:
            continue
        period = str(row.get("period") or "").strip()
        skill_name = str(row.get("skill") or "").strip()
        if not period or not skill_name:
            continue
        try:
            _parse_period(period)
        except ValueError:
            continue
        role_name = role_name or str(row.get("role") or role_id).strip()
        selected.append(
            {
                "period": period,
                "industry": industry,
                "skill": skill_name,
                "dimension": str(row.get("dimension") or "").strip(),
                "demand": _safe_int(row.get("demand")),
                "source_count": _safe_int(row.get("source_count")),
                "evidence_count": _safe_int(row.get("evidence_count")),
            }
        )
    if not selected:
        return None

    canonical_industry = {
        row["industry"].casefold(): row["industry"]
        for row in selected
    }
    source_label = canonical_industry.get(source_industry.casefold(), source_industry)
    target_label = canonical_industry.get(target_industry.casefold(), target_industry)
    source_rows = [row for row in selected if row["industry"].casefold() == source_industry.casefold()]
    target_rows = [row for row in selected if row["industry"].casefold() == target_industry.casefold()]
    if not source_rows or not target_rows:
        return None

    by_domain_skill: dict[tuple[str, str], dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in selected:
        by_domain_skill[(row["industry"].casefold(), row["skill"])][row["period"]] = row
    common_skills = sorted(
        {row["skill"] for row in source_rows} & {row["skill"] for row in target_rows},
        key=str.casefold,
    )
    if skill is not None:
        common_skills = [name for name in common_skills if name.casefold() == skill.strip().casefold()]
    else:
        common_skills.sort(
            key=lambda name: (
                -sum(row["demand"] for row in target_rows if row["skill"] == name),
                name.casefold(),
            )
        )
        common_skills = common_skills[:limit]

    z_score = NormalDist().inv_cdf(0.5 + confidence_level / 2.0)
    results: list[dict[str, Any]] = []
    for skill_name in common_skills:
        source_by_period = by_domain_skill[(source_industry.casefold(), skill_name)]
        target_by_period = by_domain_skill[(target_industry.casefold(), skill_name)]
        source_periods = sorted(source_by_period, key=_period_index)
        target_periods = sorted(target_by_period, key=_period_index)
        overlap_start = max(_period_index(source_periods[0]), _period_index(target_periods[0]))
        overlap_end = min(_period_index(source_periods[-1]), _period_index(target_periods[-1]))
        overlap_periods = (
            [_period_from_index(index) for index in range(overlap_start, overlap_end + 1)]
            if overlap_start <= overlap_end
            else []
        )
        source_values = [float(source_by_period.get(period, {}).get("demand", 0)) for period in overlap_periods]
        target_values = [float(target_by_period.get(period, {}).get("demand", 0)) for period in overlap_periods]
        source_non_zero = sum(value > 0 for value in source_values)
        target_non_zero = sum(value > 0 for value in target_values)
        base = {
            "skill": skill_name,
            "dimension": next((row["dimension"] for row in selected if row["skill"] == skill_name), ""),
            "overlap_periods": overlap_periods,
            "overlap_count": len(overlap_periods),
            "source_non_zero_observation_count": source_non_zero,
            "target_non_zero_observation_count": target_non_zero,
        }
        if (
            len(overlap_periods) < _MIN_TRANSFER_OVERLAP
            or source_non_zero < _MIN_NON_ZERO_OBSERVATIONS
            or target_non_zero < _MIN_NON_ZERO_OBSERVATIONS
        ):
            results.append(
                {
                    **base,
                    "status": "insufficient_data",
                    "reason": (
                        f"requires at least {_MIN_TRANSFER_OVERLAP} overlapping months and "
                        f"{_MIN_NON_ZERO_OBSERVATIONS} non-zero observations in each industry"
                    ),
                    "transfer": None,
                    "forecast": [],
                }
            )
            continue

        intercept, transfer_slope, transfer_r_squared, transfer_error = _fit_linear_transfer(
            source_values,
            target_values,
        )
        if transfer_r_squared < _MIN_TRANSFER_R_SQUARED:
            results.append(
                {
                    **base,
                    "status": "insufficient_data",
                    "reason": (
                        f"historical transfer r_squared {transfer_r_squared:.4f} is below "
                        f"the {_MIN_TRANSFER_R_SQUARED:.2f} gate"
                    ),
                    "transfer": {
                        "intercept": round(intercept, 6),
                        "slope": round(transfer_slope, 6),
                        "r_squared": round(transfer_r_squared, 4),
                        "residual_standard_error": round(transfer_error, 6),
                    },
                    "forecast": [],
                }
            )
            continue

        full_source_periods = _month_range(source_periods[0], source_periods[-1])
        full_source_values = [int(source_by_period.get(period, {}).get("demand", 0)) for period in full_source_periods]
        source_forecast, source_monthly_slope, source_r_squared = _linear_forecast(
            full_source_values,
            horizon_months=horizon_months,
            confidence_level=confidence_level,
        )
        future_periods = [
            _period_from_index(_period_index(full_source_periods[-1]) + offset)
            for offset in range(1, horizon_months + 1)
        ]
        transferred = []
        source_mean = sum(source_values) / len(source_values)
        source_sxx = sum((value - source_mean) ** 2 for value in source_values)
        for period, point in zip(future_periods, source_forecast):
            mapped_bounds = [
                intercept + transfer_slope * point["lower"],
                intercept + transfer_slope * point["upper"],
            ]
            center = max(0.0, intercept + transfer_slope * point["demand"])
            transfer_leverage = (
                1.0 / len(source_values)
                + (((point["demand"] - source_mean) ** 2) / source_sxx if source_sxx > 0 else 0.0)
            )
            transfer_prediction_margin = z_score * transfer_error * math.sqrt(1.0 + transfer_leverage)
            lower = max(0.0, min(mapped_bounds) - transfer_prediction_margin)
            upper = max(0.0, max(mapped_bounds) + transfer_prediction_margin)
            mapped_confidence_bounds = [
                intercept + transfer_slope * point["confidence_lower"],
                intercept + transfer_slope * point["confidence_upper"],
            ]
            transfer_mean_error = transfer_error * math.sqrt(transfer_leverage)
            confidence_margin = z_score * transfer_mean_error
            confidence_lower = max(0.0, min(mapped_confidence_bounds) - confidence_margin)
            confidence_upper = max(0.0, max(mapped_confidence_bounds) + confidence_margin)
            transferred.append(
                {
                    "period": period,
                    "demand": round(center, 2),
                    "confidence_lower": round(min(confidence_lower, center), 2),
                    "confidence_upper": round(max(confidence_upper, center), 2),
                    "lower": round(min(lower, center), 2),
                    "upper": round(max(upper, center), 2),
                }
            )
        results.append(
            {
                **base,
                "status": "ok",
                "reason": None,
                "transfer": {
                    "intercept": round(intercept, 6),
                    "slope": round(transfer_slope, 6),
                    "r_squared": round(transfer_r_squared, 4),
                    "residual_standard_error": round(transfer_error, 6),
                    "source_monthly_slope": source_monthly_slope,
                    "source_forecast_r_squared": source_r_squared,
                },
                "forecast": transferred,
            }
        )

    return {
        "role_id": role_id,
        "role": role_name or role_id,
        "source_industry": source_label,
        "target_industry": target_label,
        "horizon_months": horizon_months,
        "confidence_level": confidence_level,
        "model": {
            "name": "gated_linear_cross_industry_transfer",
            "source_forecast": "linear_ols",
            "transfer": "target_demand ~ source_demand",
            "minimum_overlap_months": _MIN_TRANSFER_OVERLAP,
            "minimum_non_zero_observations": _MIN_NON_ZERO_OBSERVATIONS,
            "minimum_transfer_r_squared": _MIN_TRANSFER_R_SQUARED,
            "interval": "mean_confidence_and_prediction_intervals_with_transfer_uncertainty",
            "usage": "candidate_discovery_only",
        },
        "forecasts": results,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
