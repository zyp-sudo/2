from __future__ import annotations

import csv
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.security import get_current_user
from app.services import trend_forecasting


FIELDS = [
    "period",
    "role_id",
    "role",
    "skill",
    "dimension",
    "demand",
    "source_count",
    "evidence_count",
]

INDUSTRY_FIELDS = ["period", "industry", *FIELDS[1:]]


@pytest.fixture()
def trend_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "skill_trends.csv"
    rows = []
    python_demand = [2, 3, 4, 8, 10, 12]
    sql_demand = [4, 4, 4, 2, 1, 1]
    for month, (python_count, sql_count) in enumerate(zip(python_demand, sql_demand), start=1):
        period = f"2026-{month:02d}"
        rows.extend(
            [
                {
                    "period": period,
                    "role_id": "backend-engineer",
                    "role": "Backend Engineer",
                    "skill": "Python",
                    "dimension": "Programming",
                    "demand": python_count,
                    "source_count": 2,
                    "evidence_count": python_count,
                },
                {
                    "period": period,
                    "role_id": "backend-engineer",
                    "role": "Backend Engineer",
                    "skill": "SQL",
                    "dimension": "Data",
                    "demand": sql_count,
                    "source_count": 2,
                    "evidence_count": sql_count,
                },
            ]
        )
    for month in range(1, 4):
        rows.append(
            {
                "period": f"2026-{month:02d}",
                "role_id": "sparse-role",
                "role": "Sparse Role",
                "skill": "Go",
                "dimension": "Programming",
                "demand": month,
                "source_count": 1,
                "evidence_count": month,
            }
        )
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    monkeypatch.setattr(trend_forecasting, "_SKILL_TRENDS_PATH", path)
    return path


@pytest.fixture()
def industry_trend_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "industry_skill_trends.csv"
    rows = []
    for month, (source, target) in enumerate(zip([2, 3, 4, 5, 6, 7], [3, 5, 7, 9, 11, 13]), start=1):
        for industry, demand in (("游戏", source), ("金融", target)):
            rows.append(
                {
                    "period": f"2026-{month:02d}",
                    "industry": industry,
                    "role_id": "backend-engineer",
                    "role": "Backend Engineer",
                    "skill": "Python",
                    "dimension": "Programming",
                    "demand": demand,
                    "source_count": 2,
                    "evidence_count": demand,
                }
            )
    weak_target = [1, 8, 2, 9, 1, 7]
    for month, (source, target) in enumerate(zip([1, 2, 3, 4, 5, 6], weak_target), start=1):
        for industry, demand in (("游戏", source), ("金融", target)):
            rows.append(
                {
                    "period": f"2026-{month:02d}",
                    "industry": industry,
                    "role_id": "backend-engineer",
                    "role": "Backend Engineer",
                    "skill": "Rust",
                    "dimension": "Programming",
                    "demand": demand,
                    "source_count": 1,
                    "evidence_count": demand,
                }
            )
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=INDUSTRY_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    monkeypatch.setattr(trend_forecasting, "_INDUSTRY_SKILL_TRENDS_PATH", path)
    return path


def test_forecasts_three_months_with_prediction_intervals(trend_file: Path) -> None:
    result = trend_forecasting.forecast_role_skills(
        "backend-engineer",
        horizon_months=3,
        confidence_level=0.95,
        skill="Python",
    )
    assert result is not None
    assert result["model"]["name"] == "linear_ols"
    assert result["data_until"] == "2026-06"
    forecast = result["forecasts"][0]
    assert forecast["status"] == "ok"
    assert [point["period"] for point in forecast["forecast"]] == ["2026-07", "2026-08", "2026-09"]
    for point in forecast["forecast"]:
        assert 0 <= point["confidence_lower"] <= point["demand"] <= point["confidence_upper"]
        assert 0 <= point["lower"] <= point["demand"] <= point["upper"]
        assert point["lower"] <= point["confidence_lower"]
        assert point["confidence_upper"] <= point["upper"]


def test_supports_six_month_horizon(trend_file: Path) -> None:
    result = trend_forecasting.forecast_role_skills("backend-engineer", horizon_months=6, limit=2)
    assert result is not None
    assert len(result["forecasts"]) == 2
    assert all(len(item["forecast"]) == 6 for item in result["forecasts"])


def test_detects_distribution_drift_and_reports_drivers(trend_file: Path) -> None:
    result = trend_forecasting.forecast_role_skills(
        "backend-engineer",
        horizon_months=3,
        drift_window_months=2,
    )
    assert result is not None
    drift = result["drift"]
    assert drift["status"] in {"stable", "watch", "drift_detected"}
    assert 0 <= drift["js_divergence"] <= 1
    assert drift["baseline_periods"] == ["2026-03", "2026-04"]
    assert drift["recent_periods"] == ["2026-05", "2026-06"]
    assert drift["rising_skills"][0]["skill"] == "Python"
    assert drift["declining_skills"][0]["skill"] == "SQL"


def test_sparse_series_is_not_extrapolated(trend_file: Path) -> None:
    result = trend_forecasting.forecast_role_skills("sparse-role", horizon_months=3)
    assert result is not None
    assert result["forecasts"][0]["status"] == "insufficient_data"
    assert result["forecasts"][0]["forecast"] == []
    assert result["drift"]["status"] == "insufficient_data"


def test_cross_industry_transfer_has_interval_and_audit_metrics(industry_trend_file: Path) -> None:
    result = trend_forecasting.forecast_cross_industry_skills(
        "backend-engineer",
        "游戏",
        "金融",
        horizon_months=3,
        skill="Python",
    )
    assert result is not None
    assert result["model"]["usage"] == "candidate_discovery_only"
    item = result["forecasts"][0]
    assert item["status"] == "ok"
    assert item["overlap_count"] == 6
    assert item["transfer"]["r_squared"] == 1.0
    assert [point["period"] for point in item["forecast"]] == ["2026-07", "2026-08", "2026-09"]
    assert all(
        point["lower"] <= point["confidence_lower"] <= point["demand"]
        <= point["confidence_upper"] <= point["upper"]
        for point in item["forecast"]
    )


def test_cross_industry_transfer_blocks_weak_relationship(industry_trend_file: Path) -> None:
    result = trend_forecasting.forecast_cross_industry_skills(
        "backend-engineer",
        "游戏",
        "金融",
        skill="Rust",
    )
    assert result is not None
    item = result["forecasts"][0]
    assert item["status"] == "insufficient_data"
    assert item["forecast"] == []
    assert "r_squared" in item["reason"]


def test_cross_industry_options_are_evidence_backed(industry_trend_file: Path) -> None:
    options = trend_forecasting.list_cross_industry_options(role_id="backend-engineer")
    assert options["industries"] == ["游戏", "金融"]
    assert options["skills"] == ["Python", "Rust"]


@pytest.fixture()
def client(trend_file: Path, industry_trend_file: Path) -> TestClient:
    from app.api.routes.competition_core import router

    app = FastAPI()
    app.dependency_overrides[get_current_user] = lambda: {"user_id": 1, "role": "user"}
    app.include_router(router)
    return TestClient(app)


def test_forecast_endpoint(client: TestClient) -> None:
    response = client.get(
        "/api/competition/trends/forecast",
        params={"role_id": "backend-engineer", "horizon_months": 3, "skill": "Python"},
    )
    assert response.status_code == 200
    assert response.json()["forecasts"][0]["skill"] == "Python"


def test_forecast_endpoint_validates_and_returns_not_found(client: TestClient) -> None:
    assert client.get(
        "/api/competition/trends/forecast",
        params={"role_id": "backend-engineer", "horizon_months": 2},
    ).status_code == 422
    assert client.get(
        "/api/competition/trends/forecast",
        params={"role_id": "missing-role"},
    ).status_code == 404
    assert client.get(
        "/api/competition/trends/forecast",
        params={"role_id": "backend-engineer", "skill": "Rust"},
    ).status_code == 404


def test_cross_industry_endpoint(client: TestClient) -> None:
    response = client.get(
        "/api/competition/trends/cross-industry",
        params={
            "role_id": "backend-engineer",
            "source_industry": "游戏",
            "target_industry": "金融",
            "skill": "Python",
        },
    )
    assert response.status_code == 200
    assert response.json()["forecasts"][0]["status"] == "ok"
    assert client.get(
        "/api/competition/trends/cross-industry",
        params={
            "role_id": "backend-engineer",
            "source_industry": "游戏",
            "target_industry": "游戏",
        },
    ).status_code == 422
