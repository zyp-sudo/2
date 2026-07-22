"""Contract tests for DS-M01A: verify field alignment, round-trip, and boundary semantics."""

import pytest
import sys
import hashlib
from pathlib import Path

# Ensure scripts/ is importable
ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

# Import from crawl_jobs_100k.py for cross-validation
sys.path.insert(0, str(ROOT))
import scripts.crawl_jobs_100k as crawl_mod  # noqa: E402

from scripts.data_collection.contracts import (  # noqa: E402
    LEGACY_JOB_FIELDS,
    CollectedJob,
    RawDocument,
    EvidenceDocument,
    EvidenceKind,
    ContractValidationError,
)


# ── LEGACY_JOB_FIELDS alignment ──────────────────────────────────────────

def test_legacy_job_fields_count_and_order():
    """LEGACY_JOB_FIELDS must match crawl_jobs_100k.py::JOB_FIELDS exactly."""
    assert len(LEGACY_JOB_FIELDS) == 18, f"expected 18 fields, got {len(LEGACY_JOB_FIELDS)}"
    for i, (legacy, expected) in enumerate(zip(LEGACY_JOB_FIELDS, crawl_mod.JOB_FIELDS)):
        assert legacy == expected, (
            f"field[{i}] mismatch: LEGACY_JOB_FIELDS has '{legacy}', "
            f"expected '{expected}' from crawl_jobs_100k.py::JOB_FIELDS"
        )


# ── CollectedJob round-trip ──────────────────────────────────────────────

FULL_ROW = {
    "source": "TestSource",
    "postId": "POST-001",
    "title": "Software Engineer",
    "company": "TestCorp",
    "bg": "Engineering",
    "product": "TestProduct",
    "category": "Development",
    "country": "China",
    "province": "Guangdong",
    "city": "Shenzhen",
    "jobType": "full_time",
    "workYears": "3-5 years",
    "lastUpdateTime": "2026-07-15",
    "responsibility": "Develop and maintain systems.",
    "requirement": "3+ years Python experience.",
    "skills": "Python|SQL|Docker",
    "sourceUrl": "https://test.invalid/jobs/001",
    "fetchedAt": "2026-07-20T10:00:00+08:00",
}


def test_collected_job_full_round_trip():
    """Full 18-field round-trip preserves keys, order, and values."""
    job = CollectedJob.from_legacy_row(FULL_ROW)
    out = job.to_legacy_row()
    assert list(out.keys()) == list(crawl_mod.JOB_FIELDS), "key order must match JOB_FIELDS"
    for key in crawl_mod.JOB_FIELDS:
        assert out[key] == FULL_ROW[key], f"value mismatch for field '{key}'"


def test_collected_job_from_legacy_preserves_skills_pipe():
    """skills field with | separator must not be altered."""
    row = {**FULL_ROW, "skills": "Java|Spring|MySQL"}
    job = CollectedJob.from_legacy_row(row)
    assert job.skills == "Java|Spring|MySQL"
    assert job.to_legacy_row()["skills"] == "Java|Spring|MySQL"


def test_collected_job_missing_fields_default_to_empty_string():
    """Missing fields (and None) normalize to '' without exception."""
    minimal = {"source": "S", "postId": "P"}
    job = CollectedJob.from_legacy_row(minimal)
    out = job.to_legacy_row()
    assert out["source"] == "S"
    assert out["postId"] == "P"
    assert out["title"] == ""
    assert out["company"] == ""
    for key in crawl_mod.JOB_FIELDS:
        if key not in minimal:
            assert out[key] == "", f"field '{key}' should default to ''"


def test_collected_job_none_normalizes_to_empty():
    """None values normalize to ''."""
    row = {k: v for k, v in FULL_ROW.items()}
    row["title"] = None
    row["requirement"] = None
    job = CollectedJob.from_legacy_row(row)
    out = job.to_legacy_row()
    assert out["title"] == ""
    assert out["requirement"] == ""


def test_collected_job_unknown_fields_default_raises():
    """Non-empty unknown fields raise ContractValidationError by default."""
    row = {**FULL_ROW, "extra_field": "unexpected_value"}
    with pytest.raises(ContractValidationError, match="extra_field"):
        CollectedJob.from_legacy_row(row)


def test_collected_job_unknown_fields_allow_extra():
    """allow_extra=True silences unknown fields."""
    row = {**FULL_ROW, "extra_field": "unexpected_value"}
    job = CollectedJob.from_legacy_row(row, allow_extra=True)
    out = job.to_legacy_row()
    # Unknown field is not in output
    assert "extra_field" not in out
    # But known fields are intact
    assert out["source"] == FULL_ROW["source"]


def test_collected_job_empty_unknown_field_no_error():
    """Empty unknown fields are not treated as structural errors."""
    row = {**FULL_ROW, "extra_field": ""}
    job = CollectedJob.from_legacy_row(row)  # should not raise
    assert job.to_legacy_row()["source"] == FULL_ROW["source"]


def test_collected_job_no_record_id_generation():
    """CollectedJob must not generate record_id (that belongs to ETL)."""
    job = CollectedJob.from_legacy_row(FULL_ROW)
    assert not hasattr(job, "record_id")
    out = job.to_legacy_row()
    assert "record_id" not in out


def test_collected_job_idempotent_round_trip():
    """Repeated round-trips produce stable output."""
    job1 = CollectedJob.from_legacy_row(FULL_ROW)
    job2 = CollectedJob.from_legacy_row(job1.to_legacy_row())
    assert job1.to_legacy_row() == job2.to_legacy_row()


def test_collected_job_all_string_semantics():
    """All output values are strings (no int/float/none)."""
    job = CollectedJob.from_legacy_row(FULL_ROW)
    for key, value in job.to_legacy_row().items():
        assert isinstance(value, str), f"field '{key}' is {type(value).__name__}, expected str"


# ── RawDocument SHA-256 semantics ────────────────────────────────────────

def test_raw_document_sha256_hex_format():
    """SHA-256 must be stable 64-char hex string."""
    rd = RawDocument(
        source_id="src1",
        source_url="https://test.invalid/doc",
        fetched_at="2026-07-20T10:00:00+08:00",
        http_status=200,
        content_type="application/json",
        content_sha256="a" * 64,  # 64 hex chars
    )
    assert len(rd.content_sha256) == 64
    assert all(c in "0123456789abcdef" for c in rd.content_sha256)


def test_raw_document_sha256_rejects_invalid():
    """Non-hex or wrong-length SHA-256 rejects in validation."""
    with pytest.raises(ContractValidationError):
        RawDocument(
            source_id="s1",
            source_url="https://test.invalid/doc",
            fetched_at="2026-07-20T10:00:00+08:00",
            http_status=200,
            content_type="application/json",
            content_sha256="zzz",  # invalid
        )


def test_raw_document_compute_sha256_from_bytes():
    """compute_hash(bytes) returns correct SHA-256 hex digest."""
    data = b"hello world"
    expected = hashlib.sha256(data).hexdigest()
    result = RawDocument.compute_hash(data)
    assert result == expected
    assert len(result) == 64


def test_raw_document_no_file_write():
    """RawDocument has no write/store/save methods."""
    rd = RawDocument(
        source_id="s1",
        source_url="https://test.invalid/doc",
        fetched_at="2026-07-20T10:00:00+08:00",
        http_status=200,
        content_type="application/json",
        content_sha256=RawDocument.compute_hash(b"test"),
    )
    for forbidden in ("write", "save", "store", "persist"):
        assert not hasattr(rd, forbidden), f"RawDocument must not have '{forbidden}' method"


# ── EvidenceDocument boundary ────────────────────────────────────────────

def test_evidence_document_no_inheritance_from_collected_job():
    """EvidenceDocument must NOT inherit from CollectedJob."""
    assert not issubclass(EvidenceDocument, CollectedJob)


def test_evidence_document_no_to_legacy_row():
    """EvidenceDocument must not have to_legacy_row()."""
    ev = EvidenceDocument(
        evidence_id="ev-001",
        evidence_kind=EvidenceKind.POLICY,
        source_id="src1",
        source_name="Test Source",
        source_url="https://test.invalid/policy/1",
        title="Test Policy",
        content="Policy content here.",
        published_at="2026-01-01",
        collected_at="2026-07-20T10:00:00+08:00",
        content_sha256=RawDocument.compute_hash(b"test content"),
        license_note="Public domain.",
    )
    assert not hasattr(ev, "to_legacy_row")


def test_evidence_serialization_not_job_fields():
    """Evidence serialization must NOT produce complete job field set."""
    ev = EvidenceDocument(
        evidence_id="ev-001",
        evidence_kind=EvidenceKind.ACADEMIC,
        source_id="src1",
        source_name="Test Source",
        source_url="https://test.invalid/academic/1",
        title="AI Research Paper",
        content="Research content.",
        published_at="2026-01-01",
        collected_at="2026-07-20T10:00:00+08:00",
        content_sha256=RawDocument.compute_hash(b"research"),
        license_note="CC BY 4.0",
    )
    serialized = ev.to_dict()
    # Must NOT contain all 18 job fields
    job_field_set = set(crawl_mod.JOB_FIELDS)
    ev_field_set = set(serialized.keys())
    assert not job_field_set.issubset(ev_field_set), (
        "EvidenceDocument serialization must not contain complete job field set"
    )
    # Must have evidence-specific fields
    assert "evidence_id" in ev_field_set
    assert "evidence_kind" in ev_field_set


def test_evidence_document_id_not_uuid():
    """evidence_id must be stable, not UUID v4."""
    ev = EvidenceDocument(
        evidence_id="policy-china-2026-ai-talent",
        evidence_kind=EvidenceKind.POLICY,
        source_id="src1",
        source_name="Test Source",
        source_url="https://test.invalid/policy/1",
        title="AI Talent Policy 2026",
        content="Content.",
        published_at="2026-01-01",
        collected_at="2026-07-20T10:00:00+08:00",
        content_sha256=RawDocument.compute_hash(b"content"),
        license_note="Public.",
    )
    # Should not look like a UUID
    import re
    uuid_pattern = r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
    assert not re.match(uuid_pattern, ev.evidence_id), "evidence_id looks like UUID v4"


def test_evidence_kind_enum_values():
    """EvidenceKind must support at least policy, academic, industry_report."""
    kinds = {e.value for e in EvidenceKind}
    assert "policy" in kinds
    assert "academic" in kinds
    assert "industry_report" in kinds


# ── ContractValidationError ──────────────────────────────────────────────

def test_contract_validation_error_includes_field_and_reason():
    """Error message must identify the problematic field and reason."""
    with pytest.raises(ContractValidationError) as exc_info:
        CollectedJob.from_legacy_row({"source": "S", "postId": "P", "bad_field": "X"})
    msg = str(exc_info.value)
    assert "bad_field" in msg


def test_contract_validation_error_distinct_from_value_error():
    """ContractValidationError is a distinct type, not ValueError."""
    assert issubclass(ContractValidationError, Exception)
    assert not issubclass(ContractValidationError, ValueError)
