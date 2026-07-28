"""Regression tests for bootstrap-time warehouse schema migrations."""

from __future__ import annotations

from scripts.bootstrap_storage import ensure_skill_trend_fields


class FakeCursor:
    def __init__(self, columns: list[str]) -> None:
        self.columns = columns
        self.statements: list[str] = []

    def execute(self, statement: str) -> None:
        self.statements.append(statement)

    def fetchall(self) -> list[tuple[str]]:
        return [(column,) for column in self.columns]


def test_adds_missing_skill_trend_evidence_count() -> None:
    cursor = FakeCursor(["period", "role_id", "skill", "source_count"])

    ensure_skill_trend_fields(cursor)

    assert cursor.statements == [
        "SHOW COLUMNS FROM `skill_trends`",
        "ALTER TABLE `skill_trends` ADD COLUMN `evidence_count` INT AFTER `source_count`",
    ]


def test_keeps_existing_skill_trend_evidence_count() -> None:
    cursor = FakeCursor(
        ["period", "role_id", "skill", "source_count", "evidence_count"]
    )

    ensure_skill_trend_fields(cursor)

    assert cursor.statements == ["SHOW COLUMNS FROM `skill_trends`"]
