from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.services.emerging_role_discovery import (
    DiscoveryConfig,
    JobRecord,
    _features,
    discover_candidates,
    finalize_candidate_with_ai,
    load_jobs,
)


def _job(index: int, *, source: str, week: int, title: str = "AI Agent开发工程师") -> JobRecord:
    skills = ("python", "llm", "rag")
    return JobRecord(
        record_id=f"job-{index}",
        title=title,
        normalized_title=title.lower(),
        source_id=source,
        published_at=datetime(2026, 1, 5, tzinfo=timezone.utc) + timedelta(days=7 * week),
        category="ai_algorithm",
        skills=skills,
        text=f"{title}\n负责智能体工作流、检索增强和接口集成",
        features=_features(title, skills, "ai_algorithm"),
    )


def test_load_jobs_deduplicates_and_accepts_nonstandard_date_separator(tmp_path: Path) -> None:
    path = tmp_path / "jobs.ndjson"
    rows = [
        {
            "record_id": "one",
            "title": "AI Agent工程师",
            "source_id": "a",
            "published_at": "2026年06月15日",
            "normalized_category": "ai_algorithm",
            "skills": ["LLM", "RAG"],
        },
        {
            "record_id": "one",
            "title": "重复记录",
            "source_id": "a",
            "published_at": "2026-06-15",
            "skills": ["LLM"],
        },
        {"record_id": "bad", "title": "无日期", "source_id": "a"},
    ]
    path.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows), encoding="utf-8")

    records, stats = load_jobs(path)

    assert len(records) == 1
    assert records[0].published_at.date().isoformat() == "2026-06-15"
    assert stats["duplicates_or_missing_id"] == 1
    assert stats["invalid_core_fields"] == 1


def test_stable_multi_source_cluster_becomes_candidate(tmp_path: Path) -> None:
    records = [_job(i, source="source-a" if i % 2 else "source-b", week=i % 5) for i in range(20)]
    config = DiscoveryConfig(
        min_samples=10,
        min_sources=2,
        min_time_windows=3,
        min_stability=0.55,
        bootstrap_rounds=5,
    )

    candidates, _ = discover_candidates(records, config, alias_path=tmp_path / "missing.csv")

    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate["sample_count"] == 20
    assert candidate["stability"]["passed"] is True
    assert candidate["stability_score"] >= 0.55
    assert set(candidate["evidence_record_ids"]) == {f"job-{i}" for i in range(20)}


def test_single_source_cluster_is_rejected(tmp_path: Path) -> None:
    records = [_job(i, source="only-source", week=i % 5) for i in range(20)]
    candidates, _ = discover_candidates(
        records,
        DiscoveryConfig(min_samples=10, min_sources=2, min_time_windows=3),
        alias_path=tmp_path / "missing.csv",
    )
    assert candidates == []


def test_llm_finalization_enforces_name_and_skill_evidence() -> None:
    candidate = {
        "candidate_id": "auto-1",
        "name": "AI Agent开发工程师",
        "sample_count": 20,
        "source_count": 2,
        "time_window_count": 5,
        "first_seen": "2026-01-01",
        "last_seen": "2026-02-01",
        "growth_rate_28d": 0.5,
        "stability": {"passed": True, "threshold": 0.58},
        "top_skills": [{"name": "python", "count": 20}, {"name": "rag", "count": 15}],
        "evidence_record_ids": ["job-1"],
        "definition": {"generated_by": "evidence_rules", "finalized": False},
    }

    captured: dict[str, str] = {}

    async def fake_completion(_system: str, _prompt: str):
        captured["prompt"] = _prompt
        return json.dumps(
            {
                "name": "模型凭空改名",
                "responsibilities": ["构建智能体工作流"],
                "required_skills": ["python", "不存在的技能"],
                "bonus_skills": ["rag"],
                "application_scenarios": ["企业知识助手"],
                "summary": "证据归纳",
            },
            ensure_ascii=False,
        ), "mock/model"

    result = asyncio.run(finalize_candidate_with_ai(candidate, completion=fake_completion))

    assert result["name"] == candidate["name"]
    assert result["required_skills"] == ["python"]
    assert result["bonus_skills"] == ["rag"]
    assert result["finalized"] is False
    assert len(result["validation_warnings"]) == 2
    assert "job-1" not in captured["prompt"]
    assert '"record_ids_included": false' in captured["prompt"]


def test_llm_finalization_marks_clean_evidence_output_final() -> None:
    candidate = {
        "candidate_id": "auto-2",
        "name": "LLMOps工程师",
        "sample_count": 30,
        "source_count": 3,
        "time_window_count": 6,
        "first_seen": "2026-01-01",
        "last_seen": "2026-03-01",
        "growth_rate_28d": 0.4,
        "stability": {"passed": True, "threshold": 0.58},
        "top_skills": [{"name": "llmops", "count": 25}],
        "evidence_record_ids": ["job-1"],
        "definition": {},
    }

    async def fake_completion(_system: str, _prompt: str):
        return json.dumps(
            {
                "name": "LLMOps工程师",
                "responsibilities": ["建设大模型运行监控与评测链路"],
                "required_skills": ["llmops"],
                "bonus_skills": [],
                "application_scenarios": ["大模型生产运维"],
                "summary": "稳定候选定稿",
            },
            ensure_ascii=False,
        )

    result = asyncio.run(finalize_candidate_with_ai(candidate, completion=fake_completion))
    assert result["finalized"] is True
    assert result["validation_warnings"] == []
