"""Registry tests for DS-M01A: verify CSV alignment, status semantics, uniqueness, and I/O isolation."""

import csv
import sys
import io
import pytest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from scripts.data_collection.registry import (  # noqa: E402
    SOURCE_REGISTRY_FIELDS,
    SourceDefinition,
    SourceStatus,
    load_registry,
    RegistryError,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
MINIMAL_CSV = FIXTURES / "minimal_registry.csv"


# ── Field alignment ──────────────────────────────────────────────────────

def test_source_registry_fields_match_csv_header():
    """SOURCE_REGISTRY_FIELDS must match data/source_registry.csv header."""
    expected = (
        "sourceId", "sourceName", "sourceType", "status",
        "baseUrl", "collectionMethod", "updateFrequency",
        "trustWeight", "licenseNote",
    )
    assert SOURCE_REGISTRY_FIELDS == expected, (
        f"SOURCE_REGISTRY_FIELDS mismatch. Got {SOURCE_REGISTRY_FIELDS}"
    )


def test_real_csv_header_compatibility():
    """Actual data/source_registry.csv header must be readable."""
    real_path = ROOT / "data" / "source_registry.csv"
    with open(real_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames
    assert headers == list(SOURCE_REGISTRY_FIELDS), (
        f"Real CSV header {headers} != SOURCE_REGISTRY_FIELDS {SOURCE_REGISTRY_FIELDS}"
    )


# ── SourceDefinition round-trip ─────────────────────────────────────────

MINIMAL_SOURCE_ROW = {
    "sourceId": "test_src",
    "sourceName": "Test Source",
    "sourceType": "official_enterprise_api",
    "status": "active",
    "baseUrl": "https://test.invalid/api",
    "collectionMethod": "public_api",
    "updateFrequency": "daily",
    "trustWeight": "0.90",
    "licenseNote": "Test fixture source.",
}


def test_source_definition_from_row_to_row_round_trip():
    """from_row() / to_row() round-trip preserves all fields."""
    sd = SourceDefinition.from_row(MINIMAL_SOURCE_ROW)
    out = sd.to_row()
    for key in SOURCE_REGISTRY_FIELDS:
        assert out[key] == MINIMAL_SOURCE_ROW[key], f"mismatch on '{key}'"


def test_source_definition_trust_weight_stable():
    """trustWeight round-trip is stable regardless of float precision."""
    row = {**MINIMAL_SOURCE_ROW, "trustWeight": "0.90"}
    sd = SourceDefinition.from_row(row)
    out1 = sd.to_row()
    out2 = sd.to_row()
    assert out1["trustWeight"] == out2["trustWeight"] == "0.90"


# ── Status semantics ─────────────────────────────────────────────────────

def test_source_status_enum_values():
    """SourceStatus must include active, supported, planned, disabled_foreign."""
    values = {s.value for s in SourceStatus}
    assert "active" in values
    assert "supported" in values
    assert "planned" in values
    assert "disabled_foreign" in values


def test_source_definition_status_is_enum():
    sd = SourceDefinition.from_row(MINIMAL_SOURCE_ROW)
    assert sd.status == SourceStatus.ACTIVE


def test_active_distinct_from_supported():
    a = SourceDefinition.from_row({**MINIMAL_SOURCE_ROW, "sourceId": "a", "status": "active"})
    b = SourceDefinition.from_row({**MINIMAL_SOURCE_ROW, "sourceId": "b", "status": "supported"})
    assert a.status == SourceStatus.ACTIVE
    assert b.status == SourceStatus.SUPPORTED
    assert a.status != b.status


def test_planned_not_treated_as_active():
    sd = SourceDefinition.from_row({**MINIMAL_SOURCE_ROW, "sourceId": "p", "status": "planned"})
    assert sd.status == SourceStatus.PLANNED
    assert sd.status != SourceStatus.ACTIVE


def test_disabled_foreign_not_confused():
    sd = SourceDefinition.from_row({**MINIMAL_SOURCE_ROW, "sourceId": "d", "status": "disabled_foreign"})
    assert sd.status == SourceStatus.DISABLED_FOREIGN
    assert sd.status != SourceStatus.ACTIVE


def test_unknown_status_raises():
    with pytest.raises(RegistryError, match="status"):
        SourceDefinition.from_row({**MINIMAL_SOURCE_ROW, "sourceId": "u", "status": "unknown_status"})


# ── load_registry ────────────────────────────────────────────────────────

def test_load_registry_minimal_csv():
    registry = load_registry(MINIMAL_CSV)
    assert len(registry) == 4
    assert "test_active" in registry
    assert registry["test_active"].sourceName == "Test Active Source"


def test_load_registry_returns_dict_of_source_definitions():
    registry = load_registry(MINIMAL_CSV)
    for sid, sd in registry.items():
        assert isinstance(sd, SourceDefinition)
        assert sd.sourceId == sid


def test_load_registry_source_id_non_empty():
    """sourceId must be non-empty."""
    # Create a CSV with empty sourceId
    bad_csv = io.StringIO(
        "sourceId,sourceName,sourceType,status,baseUrl,collectionMethod,updateFrequency,trustWeight,licenseNote\n"
        ",Empty ID Test,official_enterprise_api,active,https://test.invalid/,public_api,daily,0.9,test\n"
    )
    import tempfile, os as _os
    tmp = Path(tempfile.mkdtemp()) / "bad_registry.csv"
    tmp.write_text(bad_csv.getvalue(), encoding="utf-8")
    try:
        with pytest.raises(RegistryError, match="sourceId"):
            load_registry(tmp)
    finally:
        tmp.unlink(missing_ok=True)


def test_load_registry_duplicate_source_id_raises():
    """Duplicate sourceId must raise RegistryError."""
    dup_csv = io.StringIO(
        "sourceId,sourceName,sourceType,status,baseUrl,collectionMethod,updateFrequency,trustWeight,licenseNote\n"
        "dup_id,First Dup,official_enterprise_api,active,https://test.invalid/,public_api,daily,0.9,test\n"
        "dup_id,Second Dup,official_enterprise_site,supported,https://test2.invalid/,public_site,daily,0.8,test2\n"
    )
    import tempfile
    tmp = Path(tempfile.mkdtemp()) / "dup_registry.csv"
    tmp.write_text(dup_csv.getvalue(), encoding="utf-8")
    try:
        with pytest.raises(RegistryError, match="dup_id"):
            load_registry(tmp)
    finally:
        tmp.unlink(missing_ok=True)


def test_load_registry_empty_source_name_raises():
    """Empty sourceName must raise RegistryError."""
    bad_csv = io.StringIO(
        "sourceId,sourceName,sourceType,status,baseUrl,collectionMethod,updateFrequency,trustWeight,licenseNote\n"
        "no_name,,official_enterprise_api,active,https://test.invalid/,public_api,daily,0.9,test\n"
    )
    import tempfile
    tmp = Path(tempfile.mkdtemp()) / "noname_registry.csv"
    tmp.write_text(bad_csv.getvalue(), encoding="utf-8")
    try:
        with pytest.raises(RegistryError, match="sourceName"):
            load_registry(tmp)
    finally:
        tmp.unlink(missing_ok=True)


# ── RegistryError type ──────────────────────────────────────────────────

def test_registry_error_is_distinct():
    assert issubclass(RegistryError, Exception)
    assert not issubclass(RegistryError, ValueError)
