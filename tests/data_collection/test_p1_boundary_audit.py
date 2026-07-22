"""DS-M01B P1 boundary verification tests — post-fix correct behavior.

These tests verify the CORRECT contract behavior after minimal P1 fixes.
All tests must PASS against the fixed implementation.
"""

import json
import math
import os
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from scripts.data_collection.contracts import (  # noqa: E402
    LEGACY_JOB_FIELDS,
    CollectedJob,
    RawDocument,
    EvidenceDocument,
    EvidenceKind,
    ContractValidationError,
)
from scripts.data_collection.registry import (  # noqa: E402
    SOURCE_REGISTRY_FIELDS,
    SourceDefinition,
    SourceStatus,
    load_registry,
    RegistryError,
)


# ============================================================================
# H1: LEGACY_JOB_FIELDS must be truly immutable (tuple)
# ============================================================================

def test_legacy_job_fields_is_tuple():
    """LEGACY_JOB_FIELDS must be a tuple — immutable sequence."""
    assert isinstance(LEGACY_JOB_FIELDS, tuple), (
        "LEGACY_JOB_FIELDS must be a tuple, not a mutable list"
    )


def test_legacy_job_fields_rejects_append():
    """LEGACY_JOB_FIELDS as tuple cannot be appended to."""
    with pytest.raises(AttributeError):
        LEGACY_JOB_FIELDS.append("injected")  # type: ignore


def test_legacy_job_fields_rejects_item_assignment():
    """LEGACY_JOB_FIELDS as tuple cannot have items reassigned."""
    with pytest.raises(TypeError):
        LEGACY_JOB_FIELDS[0] = "HACKED"  # type: ignore


def test_legacy_job_fields_length_is_18():
    """LEGACY_JOB_FIELDS must have exactly 18 fields."""
    assert len(LEGACY_JOB_FIELDS) == 18


# ============================================================================
# H2: EvidenceDocument must reject real UUID v4
# ============================================================================

def test_evidence_document_rejects_real_uuid_v4():
    """A real uuid.uuid4() must be rejected by EvidenceDocument."""
    real_uuid = str(uuid.uuid4())
    # Verify this is indeed a UUID v4
    assert re.match(
        r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
        real_uuid,
        re.IGNORECASE,
    ), f"{real_uuid} should match UUID v4 pattern"
    with pytest.raises(ContractValidationError, match="UUID"):
        EvidenceDocument(
            evidence_id=real_uuid,
            evidence_kind=EvidenceKind.POLICY,
            source_id="src1",
            source_name="Test",
            source_url="https://test.invalid/",
            title="Test",
            content="Content.",
            published_at="2026-01-01",
            collected_at="2026-07-20T10:00:00+08:00",
            content_sha256=RawDocument.compute_hash(b"test"),
            license_note="Public.",
        )


def test_evidence_document_accepts_non_uuid_id():
    """Deterministic, non-UUID evidence_ids must be accepted."""
    ev = EvidenceDocument(
        evidence_id="policy-china-2026-ai-talent",
        evidence_kind=EvidenceKind.POLICY,
        source_id="src1",
        source_name="Test",
        source_url="https://test.invalid/",
        title="Test",
        content="Content.",
        published_at="2026-01-01",
        collected_at="2026-07-20T10:00:00+08:00",
        content_sha256=RawDocument.compute_hash(b"test"),
        license_note="Public.",
    )
    assert ev.evidence_id == "policy-china-2026-ai-talent"


# ============================================================================
# H3: JSON serialization of metadata — must be validated at construction
# ============================================================================

def test_raw_document_rejects_non_json_serializable_metadata():
    """RawDocument must reject metadata with non-JSON-serializable values."""
    with pytest.raises(ContractValidationError, match="metadata"):
        RawDocument(
            source_id="src1",
            source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00",
            http_status=200,
            content_type="application/json",
            content_sha256=RawDocument.compute_hash(b"test"),
            metadata={"tags": {"a", "b", "c"}},  # set is NOT JSON-serializable
        )


def test_raw_document_accepts_json_serializable_metadata():
    """RawDocument with JSON-serializable metadata must be accepted."""
    rd = RawDocument(
        source_id="src1",
        source_url="https://test.invalid/",
        fetched_at="2026-07-20T10:00:00+08:00",
        http_status=200,
        content_type="application/json",
        content_sha256=RawDocument.compute_hash(b"test"),
        metadata={"tags": ["a", "b", "c"]},  # list is JSON-serializable
    )
    result = json.dumps(rd.to_dict())
    assert "tags" in result


def test_evidence_document_rejects_non_json_serializable_metadata():
    """EvidenceDocument must reject metadata with non-JSON-serializable values."""
    class CustomObj:
        pass

    with pytest.raises(ContractValidationError, match="metadata"):
        EvidenceDocument(
            evidence_id="ev-test-001",
            evidence_kind=EvidenceKind.ACADEMIC,
            source_id="src1",
            source_name="Test",
            source_url="https://test.invalid/",
            title="Test",
            content="Content.",
            published_at="2026-01-01",
            collected_at="2026-07-20T10:00:00+08:00",
            content_sha256=RawDocument.compute_hash(b"test"),
            license_note="",
            metadata={"obj": CustomObj()},
        )


def test_evidence_document_accepts_json_serializable_metadata():
    """EvidenceDocument with JSON-serializable metadata must be accepted."""
    ev = EvidenceDocument(
        evidence_id="ev-test-002",
        evidence_kind=EvidenceKind.ACADEMIC,
        source_id="src1",
        source_name="Test",
        source_url="https://test.invalid/",
        title="Test",
        content="Content.",
        published_at="2026-01-01",
        collected_at="2026-07-20T10:00:00+08:00",
        content_sha256=RawDocument.compute_hash(b"test"),
        license_note="",
        metadata={"key": "value", "num": 42, "list": [1, 2, 3]},
    )
    result = json.dumps(ev.to_dict())
    assert "metadata" in result


def test_raw_document_none_metadata_accepted():
    """RawDocument with metadata=None must be accepted (optional field)."""
    rd = RawDocument(
        source_id="src1",
        source_url="https://test.invalid/",
        fetched_at="2026-07-20T10:00:00+08:00",
        http_status=200,
        content_type="application/json",
        content_sha256=RawDocument.compute_hash(b"test"),
        metadata=None,
    )
    result = json.dumps(rd.to_dict())
    assert "metadata" in result


# ============================================================================
# H4: Registry trustWeight validation — must reject invalid values
# ============================================================================

MINIMAL_SRC_ROW = {
    "sourceId": "test_src",
    "sourceName": "Test Source",
    "sourceType": "official_enterprise_api",
    "status": "active",
    "baseUrl": "https://test.invalid/api",
    "collectionMethod": "public_api",
    "updateFrequency": "daily",
    "trustWeight": "0.90",
    "licenseNote": "Test fixture.",
}


def test_trust_weight_nan_rejected():
    """NaN trustWeight must be rejected with RegistryError."""
    row = {**MINIMAL_SRC_ROW, "sourceId": "nan_test", "trustWeight": "NaN"}
    with pytest.raises(RegistryError, match="trustWeight"):
        SourceDefinition.from_row(row)


def test_trust_weight_inf_rejected():
    """+Inf trustWeight must be rejected with RegistryError."""
    row = {**MINIMAL_SRC_ROW, "sourceId": "inf_test", "trustWeight": "Infinity"}
    with pytest.raises(RegistryError, match="trustWeight"):
        SourceDefinition.from_row(row)


def test_trust_weight_neg_inf_rejected():
    """-Inf trustWeight must be rejected with RegistryError."""
    row = {**MINIMAL_SRC_ROW, "sourceId": "neginf_test", "trustWeight": "-Infinity"}
    with pytest.raises(RegistryError, match="trustWeight"):
        SourceDefinition.from_row(row)


def test_trust_weight_negative_rejected():
    """Negative trustWeight must be rejected with RegistryError."""
    row = {**MINIMAL_SRC_ROW, "sourceId": "neg_test", "trustWeight": "-0.01"}
    with pytest.raises(RegistryError, match="trustWeight"):
        SourceDefinition.from_row(row)


def test_trust_weight_above_one_rejected():
    """trustWeight > 1.0 must be rejected with RegistryError."""
    row = {**MINIMAL_SRC_ROW, "sourceId": "high_test", "trustWeight": "1.01"}
    with pytest.raises(RegistryError, match="trustWeight"):
        SourceDefinition.from_row(row)


def test_trust_weight_at_bounds_accepted():
    """trustWeight 0.0 and 1.0 must be accepted."""
    sd0 = SourceDefinition.from_row({**MINIMAL_SRC_ROW, "sourceId": "zero", "trustWeight": "0.0"})
    assert sd0.trustWeight == 0.0
    sd1 = SourceDefinition.from_row({**MINIMAL_SRC_ROW, "sourceId": "one", "trustWeight": "1.0"})
    assert sd1.trustWeight == 1.0


def test_trust_weight_non_numeric_rejected():
    """Non-numeric trustWeight must be rejected with RegistryError."""
    row = {**MINIMAL_SRC_ROW, "sourceId": "bad_test", "trustWeight": "not_a_number"}
    with pytest.raises(RegistryError, match="trustWeight"):
        SourceDefinition.from_row(row)


# ============================================================================
# H4b: Empty sourceId/sourceName in from_row() must be rejected
# ============================================================================

def test_from_row_rejects_empty_source_id():
    """SourceDefinition.from_row() must reject empty sourceId."""
    row = {**MINIMAL_SRC_ROW, "sourceId": "", "sourceName": "Has Name"}
    with pytest.raises(RegistryError, match="sourceId"):
        SourceDefinition.from_row(row)


def test_from_row_rejects_whitespace_source_id():
    """SourceDefinition.from_row() must reject whitespace-only sourceId."""
    row = {**MINIMAL_SRC_ROW, "sourceId": "   ", "sourceName": "Has Name"}
    with pytest.raises(RegistryError, match="sourceId"):
        SourceDefinition.from_row(row)


def test_from_row_rejects_empty_source_name():
    """SourceDefinition.from_row() must reject empty sourceName."""
    row = {**MINIMAL_SRC_ROW, "sourceId": "has_id", "sourceName": ""}
    with pytest.raises(RegistryError, match="sourceName"):
        SourceDefinition.from_row(row)


# ============================================================================
# H5: Empty / no-header CSV must raise RegistryError
# ============================================================================

def test_empty_csv_raises_registry_error():
    """Empty CSV must raise RegistryError, not return empty registry."""
    import tempfile
    tmp = Path(tempfile.mkdtemp()) / "empty.csv"
    tmp.write_text("", encoding="utf-8")
    try:
        with pytest.raises((RegistryError, FileNotFoundError)):
            load_registry(tmp)
    finally:
        tmp.unlink(missing_ok=True)


def test_no_header_csv_raises_registry_error():
    """CSV with wrong header must raise RegistryError."""
    import tempfile
    tmp = Path(tempfile.mkdtemp()) / "noheader.csv"
    tmp.write_text("wrongId,wrongName,wrongType\n", encoding="utf-8")
    try:
        with pytest.raises(RegistryError):
            load_registry(tmp)
    finally:
        tmp.unlink(missing_ok=True)


# ============================================================================
# H6: Import side-effects with actual socket blocking
# ============================================================================

def test_import_with_socket_blocked():
    """Imports must succeed when socket.create_connection is blocked."""
    script = rf"""
import sys
from pathlib import Path
ROOT = Path(r"{ROOT}")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import socket

def blocked_connect(*args, **kwargs):
    raise ConnectionError("NETWORK_ACCESS_BLOCKED: socket.create_connection called")

socket.create_connection = blocked_connect

from scripts.data_collection.contracts import CollectedJob, LEGACY_JOB_FIELDS
from scripts.data_collection.settings import CollectionSettings
from scripts.data_collection.registry import SourceDefinition, load_registry

print("OK: all imports succeeded with socket blocked")
"""
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert proc.returncode == 0, (
        f"Import with socket blocked failed: stderr={proc.stderr}"
    )
    assert "OK: all imports succeeded with socket blocked" in proc.stdout


def test_registry_import_does_not_auto_read_csv():
    """Importing registry must not auto-read CSV."""
    script = rf"""
import sys
from pathlib import Path
ROOT = Path(r"{ROOT}")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from scripts.data_collection.registry import SourceDefinition, SourceStatus, load_registry, SOURCE_REGISTRY_FIELDS

assert len(SOURCE_REGISTRY_FIELDS) == 9, "SOURCE_REGISTRY_FIELDS should have 9 fields"
assert SourceStatus.ACTIVE.value == "active"
print("OK: registry import does not auto-read CSV")
"""
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        cwd=str(ROOT),
    )
    assert proc.returncode == 0, (
        f"Registry import check failed: stderr={proc.stderr}"
    )
    assert "OK:" in proc.stdout


# ============================================================================
# H4c: credential header check — case-insensitive
# ============================================================================

def test_raw_document_rejects_cookie_case_insensitive():
    """Credential header rejection must be case-insensitive."""
    with pytest.raises(ContractValidationError, match="headers"):
        RawDocument(
            source_id="s1",
            source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00",
            http_status=200,
            content_type="text/html",
            content_sha256=RawDocument.compute_hash(b"test"),
            headers={"Cookie": "session=abc123"},
        )


def test_raw_document_rejects_authorization_uppercase():
    """AUTHORIZATION header (uppercase) must be rejected."""
    with pytest.raises(ContractValidationError, match="headers"):
        RawDocument(
            source_id="s1",
            source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00",
            http_status=200,
            content_type="text/html",
            content_sha256=RawDocument.compute_hash(b"test"),
            headers={"AUTHORIZATION": "Bearer token"},
        )


def test_raw_document_rejects_x_api_key_header():
    """x-api-key header must be rejected."""
    with pytest.raises(ContractValidationError, match="headers"):
        RawDocument(
            source_id="s1",
            source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00",
            http_status=200,
            content_type="text/html",
            content_sha256=RawDocument.compute_hash(b"test"),
            headers={"X-Api-Key": "sk-12345"},
        )


def test_raw_document_accepts_safe_headers():
    """Safe headers (content-type, accept) must be accepted."""
    rd = RawDocument(
        source_id="s1",
        source_url="https://test.invalid/",
        fetched_at="2026-07-20T10:00:00+08:00",
        http_status=200,
        content_type="text/html",
        content_sha256=RawDocument.compute_hash(b"test"),
        headers={"Content-Type": "text/html", "Accept": "application/json"},
    )
    assert rd.headers == {"Content-Type": "text/html", "Accept": "application/json"}


# ============================================================================
# SOURCE_REGISTRY_FIELDS immutability
# ============================================================================

def test_source_registry_fields_is_tuple():
    """SOURCE_REGISTRY_FIELDS must be a tuple, not a mutable list."""
    assert isinstance(SOURCE_REGISTRY_FIELDS, tuple), (
        "SOURCE_REGISTRY_FIELDS must be a tuple for immutability"
    )


def test_source_registry_fields_rejects_append():
    """SOURCE_REGISTRY_FIELDS as tuple cannot be appended to."""
    with pytest.raises(AttributeError):
        SOURCE_REGISTRY_FIELDS.append("extra_column")  # type: ignore


# ============================================================================
# Additional load_registry validation
# ============================================================================

def test_load_registry_rejects_unknown_status():
    """load_registry must reject unknown status values."""
    import tempfile
    bad_csv_content = (
        "sourceId,sourceName,sourceType,status,baseUrl,collectionMethod,updateFrequency,trustWeight,licenseNote\n"
        "bad_status_src,Bad Status Source,official_enterprise_api,invalid_status,https://test.invalid/,public_api,daily,0.9,test\n"
    )
    tmp = Path(tempfile.mkdtemp()) / "bad_status.csv"
    tmp.write_text(bad_csv_content, encoding="utf-8")
    try:
        with pytest.raises(RegistryError, match="status"):
            load_registry(tmp)
    finally:
        tmp.unlink(missing_ok=True)


def test_load_registry_rejects_header_mismatch():
    """load_registry must reject CSV with wrong header."""
    import tempfile
    bad_csv_content = (
        "wrongId,wrongName,sourceType,status,baseUrl,collectionMethod,updateFrequency,trustWeight,licenseNote\n"
        "test_src,Test Source,official_enterprise_api,active,https://test.invalid/,public_api,daily,0.9,test\n"
    )
    tmp = Path(tempfile.mkdtemp()) / "bad_header.csv"
    tmp.write_text(bad_csv_content, encoding="utf-8")
    try:
        with pytest.raises(RegistryError, match="header"):
            load_registry(tmp)
    finally:
        tmp.unlink(missing_ok=True)


# ============================================================================
# Real CSV fact-checks: 9 columns, 17 data records, sourceId uniqueness
# ============================================================================

def test_real_registry_9_fields_17_records():
    """Real source_registry.csv must have 9 columns and 17 data records."""
    registry = load_registry()
    assert len(registry) == 17, f"Expected 17 records, got {len(registry)}"
    # All sourceIds are unique (guaranteed by dict keys)
    assert len(SOURCE_REGISTRY_FIELDS) == 9


def test_real_registry_status_distribution():
    """Status distribution must match known baseline."""
    registry = load_registry()
    status_counts = {}
    for sd in registry.values():
        status_counts[sd.status.value] = status_counts.get(sd.status.value, 0) + 1
    assert status_counts["active"] == 8, f"Expected 8 active, got {status_counts.get('active', 0)}"
    assert status_counts["disabled_foreign"] == 6, f"Expected 6 disabled_foreign, got {status_counts.get('disabled_foreign', 0)}"
    assert status_counts["supported"] == 1, f"Expected 1 supported, got {status_counts.get('supported', 0)}"
    assert status_counts["planned"] == 2, f"Expected 2 planned, got {status_counts.get('planned', 0)}"


# ============================================================================
# RawDocument headers type-safety — non-string keys, non-JSON-serializable values
# ============================================================================

def test_raw_document_rejects_non_string_header_keys():
    """RawDocument must reject headers with non-string keys."""
    with pytest.raises(ContractValidationError, match="headers"):
        RawDocument(
            source_id="s1",
            source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00",
            http_status=200,
            content_type="text/html",
            content_sha256=RawDocument.compute_hash(b"test"),
            headers={123: "value"},
        )


def test_raw_document_rejects_non_json_serializable_header_values():
    """RawDocument must reject headers with set/tuple values (not JSON-serializable)."""
    with pytest.raises(ContractValidationError, match="headers"):
        RawDocument(
            source_id="s1",
            source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00",
            http_status=200,
            content_type="text/html",
            content_sha256=RawDocument.compute_hash(b"test"),
            headers={"X-Tags": {1, 2, 3}},
        )


def test_raw_document_rejects_empty_source_id():
    """RawDocument must reject empty source_id at construction."""
    with pytest.raises(ContractValidationError, match="source_id"):
        RawDocument(
            source_id="",
            source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00",
            http_status=200,
            content_type="text/html",
            content_sha256=RawDocument.compute_hash(b"test"),
        )


def test_raw_document_rejects_whitespace_source_id():
    """RawDocument must reject whitespace-only source_id at construction."""
    with pytest.raises(ContractValidationError, match="source_id"):
        RawDocument(
            source_id="   ",
            source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00",
            http_status=200,
            content_type="text/html",
            content_sha256=RawDocument.compute_hash(b"test"),
        )


def test_raw_document_accepts_valid_headers_and_json_roundtrips():
    """RawDocument with valid str->str headers must survive json.dumps(to_dict(), allow_nan=False)."""
    rd = RawDocument(
        source_id="s1",
        source_url="https://test.invalid/",
        fetched_at="2026-07-20T10:00:00+08:00",
        http_status=200,
        content_type="text/html",
        content_sha256=RawDocument.compute_hash(b"test"),
        headers={"Content-Type": "text/html", "Accept": "application/json"},
    )
    result = json.dumps(rd.to_dict(), allow_nan=False)
    assert "Content-Type" in result


def test_raw_document_rejects_non_string_header_values():
    """headers={"X-Retry": 3} must raise ContractValidationError(field='headers')."""
    with pytest.raises(ContractValidationError, match="headers"):
        RawDocument(
            source_id="s1", source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00", http_status=200,
            content_type="text/plain",
            content_sha256=RawDocument.compute_hash(b"test"),
            headers={"X-Retry": 3},
        )


def test_raw_document_rejects_list_headers():
    """headers=[] (non-dict) must raise ContractValidationError(field='headers')."""
    with pytest.raises(ContractValidationError, match="headers"):
        RawDocument(
            source_id="s1", source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00", http_status=200,
            content_type="text/plain",
            content_sha256=RawDocument.compute_hash(b"test"),
            headers=[],  # type: ignore
        )


def test_raw_document_rejects_tuple_headers():
    """headers=() (non-dict) must raise ContractValidationError(field='headers')."""
    with pytest.raises(ContractValidationError, match="headers"):
        RawDocument(
            source_id="s1", source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00", http_status=200,
            content_type="text/plain",
            content_sha256=RawDocument.compute_hash(b"test"),
            headers=(),  # type: ignore
        )


def test_raw_document_rejects_list_metadata():
    """RawDocument metadata=[] (non-dict) must raise ContractValidationError(field='metadata')."""
    with pytest.raises(ContractValidationError, match="metadata"):
        RawDocument(
            source_id="s1", source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00", http_status=200,
            content_type="text/plain",
            content_sha256=RawDocument.compute_hash(b"test"),
            metadata=[],  # type: ignore
        )


def test_evidence_document_rejects_list_metadata():
    """EvidenceDocument metadata=[] (non-dict) must raise ContractValidationError(field='metadata')."""
    with pytest.raises(ContractValidationError, match="metadata"):
        EvidenceDocument(
            evidence_id="ev-test", evidence_kind=EvidenceKind.POLICY,
            source_id="s1", source_name="Test",
            source_url="https://test.invalid/",
            title="Test", content="Content.",
            published_at="2026-01-01",
            collected_at="2026-07-20T10:00:00+08:00",
            content_sha256=RawDocument.compute_hash(b"test"),
            metadata=[],  # type: ignore
        )


def test_raw_document_rejects_nan_in_metadata():
    """Metadata containing NaN must be rejected (strict JSON, allow_nan=False)."""
    with pytest.raises(ContractValidationError, match="metadata"):
        RawDocument(
            source_id="s1", source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00", http_status=200,
            content_type="text/plain",
            content_sha256=RawDocument.compute_hash(b"test"),
            metadata={"score": float("nan")},
        )


def test_raw_document_rejects_infinity_in_metadata():
    """Metadata containing Infinity must be rejected (strict JSON, allow_nan=False)."""
    with pytest.raises(ContractValidationError, match="metadata"):
        RawDocument(
            source_id="s1", source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00", http_status=200,
            content_type="text/plain",
            content_sha256=RawDocument.compute_hash(b"test"),
            metadata={"limit": float("inf")},
        )


def test_raw_document_rejects_neg_infinity_in_metadata():
    """Metadata containing -Infinity must be rejected (strict JSON, allow_nan=False)."""
    with pytest.raises(ContractValidationError, match="metadata"):
        RawDocument(
            source_id="s1", source_url="https://test.invalid/",
            fetched_at="2026-07-20T10:00:00+08:00", http_status=200,
            content_type="text/plain",
            content_sha256=RawDocument.compute_hash(b"test"),
            metadata={"floor": float("-inf")},
        )


def test_evidence_document_rejects_nan_in_metadata():
    """EvidenceDocument metadata with NaN must be rejected (strict JSON)."""
    with pytest.raises(ContractValidationError, match="metadata"):
        EvidenceDocument(
            evidence_id="ev-nan", evidence_kind=EvidenceKind.POLICY,
            source_id="s1", source_name="Test",
            source_url="https://test.invalid/",
            title="Test", content="Content.",
            published_at="2026-01-01",
            collected_at="2026-07-20T10:00:00+08:00",
            content_sha256=RawDocument.compute_hash(b"test"),
            metadata={"val": float("nan")},
        )


def test_raw_document_none_headers_accepted():
    """RawDocument headers=None must be accepted."""
    rd = RawDocument(
        source_id="s1", source_url="https://test.invalid/",
        fetched_at="2026-07-20T10:00:00+08:00", http_status=200,
        content_type="text/plain",
        content_sha256=RawDocument.compute_hash(b"test"),
        headers=None,
    )
    assert rd.headers is None


def test_raw_document_empty_dict_headers_accepted():
    """RawDocument headers={} (empty dict) must be accepted."""
    rd = RawDocument(
        source_id="s1", source_url="https://test.invalid/",
        fetched_at="2026-07-20T10:00:00+08:00", http_status=200,
        content_type="text/plain",
        content_sha256=RawDocument.compute_hash(b"test"),
        headers={},
    )
    assert rd.headers == {}


# ============================================================================
# Socket blocking: replace module-level socket.socket with GuardedSocket subclass
# to block connect() / connect_ex() AND socket.create_connection
# ============================================================================

def test_socket_guard_blocks_connect_create_connect_ex():
    """GuardedSocket subclass blocks connect, connect_ex; create_connection also blocked."""
    script = r"""
import sys, socket
from pathlib import Path
ROOT = Path(r"{{ROOT}}")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

# GuardedSocket — subclass, not instance patching
real_socket = socket.socket

class GuardedSocket(real_socket):
    def connect(self, *args, **kwargs):
        raise RuntimeError("DIRECT_CONNECT_BLOCKED")
    def connect_ex(self, *args, **kwargs):
        raise RuntimeError("DIRECT_CONNECT_EX_BLOCKED")

socket.socket = GuardedSocket
socket.create_connection = lambda *a, **kw: (_ for _ in ()).throw(
    ConnectionError("CREATE_CONNECTION_BLOCKED"))

# Verify all three guards fire
# 1. create_connection
try:
    socket.create_connection(("93.184.216.34", 80))
    print("FAIL_CC: create_connection succeeded")
except ConnectionError as e:
    assert "CREATE_CONNECTION_BLOCKED" in str(e)
    print("OK_CC: create_connection blocked")

# 2. socket().connect()
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("93.184.216.34", 80))
    print("FAIL_CONNECT: connect succeeded")
except RuntimeError as e:
    assert "DIRECT_CONNECT_BLOCKED" in str(e)
    print("OK_CONNECT: connect blocked")

# 3. socket().connect_ex()
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect_ex(("93.184.216.34", 80))
    print("FAIL_CONNECT_EX: connect_ex succeeded")
except RuntimeError as e:
    assert "DIRECT_CONNECT_EX_BLOCKED" in str(e)
    print("OK_CONNECT_EX: connect_ex blocked")

print("ALL_THREE_GUARDS_VERIFIED")
""".replace("{{ROOT}}", str(ROOT))
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script],
        capture_output=True, text=True, timeout=30,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        cwd=str(ROOT),
    )
    assert proc.returncode == 0, f"Socket guard verification failed: stderr={proc.stderr}"
    assert "OK_CC: create_connection blocked" in proc.stdout
    assert "OK_CONNECT: connect blocked" in proc.stdout
    assert "OK_CONNECT_EX: connect_ex blocked" in proc.stdout
    assert "ALL_THREE_GUARDS_VERIFIED" in proc.stdout


def test_imports_succeed_with_all_socket_guards_active():
    """After GuardedSocket+create_connection guard, all three modules import cleanly."""
    script = rf"""
import sys, socket
from pathlib import Path
ROOT = Path(r"{ROOT}")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

real_socket = socket.socket

class GuardedSocket(real_socket):
    def connect(self, *args, **kwargs):
        raise RuntimeError("DIRECT_CONNECT_BLOCKED")
    def connect_ex(self, *args, **kwargs):
        raise RuntimeError("DIRECT_CONNECT_EX_BLOCKED")

socket.socket = GuardedSocket
socket.create_connection = lambda *a, **kw: (_ for _ in ()).throw(
    ConnectionError("CREATE_CONNECTION_BLOCKED"))

from scripts.data_collection.contracts import CollectedJob, LEGACY_JOB_FIELDS
from scripts.data_collection.settings import CollectionSettings
from scripts.data_collection.registry import SourceDefinition, load_registry

print("OK: all imports succeeded with GuardedSocket + create_connection blocked")
"""
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script],
        capture_output=True, text=True, timeout=30,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        cwd=str(ROOT),
    )
    assert proc.returncode == 0, (
        f"Import with all socket guards failed: stderr={proc.stderr}"
    )
    assert "OK: all imports succeeded with GuardedSocket" in proc.stdout


# ============================================================================
# Registry import: builtins.open guard — block registry CSV reads only
# ============================================================================

def test_registry_import_never_calls_open_on_registry_csv():
    """Importing registry must NOT open source_registry.csv (load_registry not auto-invoked)."""
    script = f"""
import sys, builtins
from pathlib import Path
ROOT = Path(r"{ROOT}")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

_real_open = builtins.open
_registry_opens = [0]

def guarded_open(file, *args, **kwargs):
    fname = str(file) if file is not None else ""
    if "source_registry.csv" in fname:
        _registry_opens[0] += 1
        raise PermissionError("REGISTRY_CSV_OPEN_BLOCKED: " + fname)
    return _real_open(file, *args, **kwargs)

builtins.open = guarded_open

from scripts.data_collection.registry import SourceDefinition, SourceStatus, load_registry, SOURCE_REGISTRY_FIELDS

assert _registry_opens[0] == 0, f"source_registry.csv was opened {{_registry_opens[0]}} times during import"
assert len(SOURCE_REGISTRY_FIELDS) == 9
# rc=0 is the pass signal — all assertions above passed
"""
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script],
        capture_output=True, text=True, timeout=30,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        cwd=str(ROOT),
    )
    # subprocess rc=0 means all internal assertions passed; any failure
    # would raise AssertionError inside the subprocess, giving rc=1
    assert proc.returncode == 0, (
        f"Registry import guard: subprocess assertions FAILED.\n"
        f"stdout={proc.stdout}\nstderr={proc.stderr}"
    )


# ============================================================================
# Import side-effect: compare file sets before/after in temp working directory
# ============================================================================

def test_import_in_temp_dir_no_files_created():
    """Import in a temp directory must not create files or mutate env beyond imports."""
    script = r"""
import os, sys, tempfile, json
from pathlib import Path

ROOT = Path(r"{{ROOT}}")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

# Switch to temp directory and record before/after file set
tmpdir = Path(tempfile.mkdtemp())
os.chdir(str(tmpdir))
before_env = dict(os.environ)
before_files = set(str(p) for p in tmpdir.rglob("*"))

from scripts.data_collection.contracts import CollectedJob, RawDocument, EvidenceDocument, LEGACY_JOB_FIELDS
from scripts.data_collection.settings import CollectionSettings
from scripts.data_collection.registry import SourceDefinition, SourceStatus, load_registry

after_files = set(str(p) for p in tmpdir.rglob("*"))
new_files = after_files - before_files
if new_files:
    print(f"SIDE_EFFECT_FILES: {{sorted(new_files)}}")
else:
    print("OK: no new files created in temp dir")

# Env must not gain unexpected keys from imports
after_env = dict(os.environ)
new_keys = set(after_env.keys()) - set(before_env.keys())
if new_keys:
    print(f"SIDE_EFFECT_ENV_KEYS: {{sorted(new_keys)}}")
else:
    print("OK: no env keys added")
""".replace("{{ROOT}}", str(ROOT))
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script],
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert proc.returncode == 0, f"Temp-dir import check failed: stderr={proc.stderr}"
    assert "SIDE_EFFECT_FILES" not in proc.stdout, f"Files created: {proc.stdout}"
    assert "SIDE_EFFECT_ENV_KEYS" not in proc.stdout, f"Env mutated: {proc.stdout}"
    assert "OK: no new files created" in proc.stdout
    assert "OK: no env keys added" in proc.stdout
