"""DS-M01A Contracts: immutable field constants, CollectedJob, RawDocument, EvidenceDocument.

All types are pure-data, no I/O, no network, no database.
Uses only Python stdlib (dataclasses, enum, hashlib, json, datetime, typing).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Mapping, Optional


# ── Immutable legacy field constant ───────────────────────────────────────
# MUST match crawl_jobs_100k.py::JOB_FIELDS exactly: same count, casing, order.

_LEGACY_JOB_FIELDS_LIST = [
    "source",
    "postId",
    "title",
    "company",
    "bg",
    "product",
    "category",
    "country",
    "province",
    "city",
    "jobType",
    "workYears",
    "lastUpdateTime",
    "responsibility",
    "requirement",
    "skills",
    "sourceUrl",
    "fetchedAt",
]

LEGACY_JOB_FIELDS: tuple = tuple(_LEGACY_JOB_FIELDS_LIST)
_LEGACY_FIELD_SET = frozenset(LEGACY_JOB_FIELDS)


# ── Exceptions ────────────────────────────────────────────────────────────


class ContractValidationError(Exception):
    """Raised when a data structure violates the contract (bad types, unknown fields, invalid hashes)."""

    def __init__(self, message: str, field: Optional[str] = None):
        self.field = field
        super().__init__(message)


# ── CollectedJob ──────────────────────────────────────────────────────────


@dataclass(slots=True)
class CollectedJob:
    """Pure-data contract for a collected job posting at the acquisition boundary.

    All fields are strings; boolean/numeric semantics belong to ETL, not here.
    This type MUST NOT generate a record_id — that belongs to etl_unify_jobs.py.
    """

    source: str = ""
    postId: str = ""
    title: str = ""
    company: str = ""
    bg: str = ""
    product: str = ""
    category: str = ""
    country: str = ""
    province: str = ""
    city: str = ""
    jobType: str = ""
    workYears: str = ""
    lastUpdateTime: str = ""
    responsibility: str = ""
    requirement: str = ""
    skills: str = ""
    sourceUrl: str = ""
    fetchedAt: str = ""

    # ── factory: from a legacy dict/row ───────────────────────────────────

    @classmethod
    def from_legacy_row(cls, row: Mapping[str, Any], *, allow_extra: bool = False) -> "CollectedJob":
        """Build a CollectedJob from a dict-like row (CSV row, adapter output, etc.).

        - Missing fields default to "".
        - None values normalize to "".
        - Unknown non-empty fields raise ContractValidationError unless allow_extra=True.
        - Empty string unknown fields are silently dropped (sparse data is valid).
        """
        unknown = []
        for key in row:
            if key not in _LEGACY_FIELD_SET:
                val = row.get(key)
                if val is not None and str(val).strip() != "":
                    unknown.append(key)

        if unknown and not allow_extra:
            raise ContractValidationError(
                f"Unknown non-empty fields: {', '.join(sorted(unknown))}",
                field=unknown[0],
            )

        kwargs: Dict[str, str] = {}
        for field_name in LEGACY_JOB_FIELDS:
            value = row.get(field_name)
            if value is None:
                value = ""
            kwargs[field_name] = str(value)

        return cls(**kwargs)

    # ── serialise back to legacy dict ─────────────────────────────────────

    def to_legacy_row(self) -> Dict[str, str]:
        """Return a dict with exactly the 18 LEGACY_JOB_FIELDS keys in correct order."""
        return {f: getattr(self, f) for f in LEGACY_JOB_FIELDS}

    # ── convenience ───────────────────────────────────────────────────────

    def to_dict(self) -> Dict[str, str]:
        """Alias for to_legacy_row()."""
        return self.to_legacy_row()


# ── RawDocument ───────────────────────────────────────────────────────────


@dataclass(slots=True)
class RawDocument:
    """Metadata contract for a raw HTTP response / fetched document.

    This is a PURE CONTRACT — no file I/O, no directory creation, no HTTP.
    Actual storage belongs to DS-M03A.
    """

    source_id: str
    source_url: str
    fetched_at: str
    http_status: int
    content_type: str
    content_sha256: str
    headers: Optional[Dict[str, str]] = None
    metadata: Optional[Dict[str, Any]] = None

    _SHA256_RE = re.compile(r"^[a-f0-9]{64}$")

    @staticmethod
    def _validate_dict_str_str(value: object, field_name: str) -> None:
        """Reject non-dict containers and non-string keys/values; raise ContractValidationError."""
        if value is None:
            return  # None is always valid for optional dict fields
        if not isinstance(value, dict):
            raise ContractValidationError(
                f"{field_name} must be None or dict, got {type(value).__name__}",
                field=field_name,
            )
        for k, v in value.items():
            if not isinstance(k, str):
                raise ContractValidationError(
                    f"{field_name} keys must be strings, got {type(k).__name__}",
                    field=field_name,
                )
            if not isinstance(v, str):
                raise ContractValidationError(
                    f"{field_name} values must be strings, got {type(v).__name__} for key {k!r}",
                    field=field_name,
                )

    @staticmethod
    def _validate_dict_strict_json(value: object, field_name: str) -> None:
        """Reject non-dict containers; require strict JSON (no NaN/Infinity)."""
        if value is None:
            return
        if not isinstance(value, dict):
            raise ContractValidationError(
                f"{field_name} must be None or dict, got {type(value).__name__}",
                field=field_name,
            )
        try:
            json.dumps(value, allow_nan=False)
        except (TypeError, ValueError) as e:
            raise ContractValidationError(
                f"{field_name} is not strict-JSON-serializable: {e}",
                field=field_name,
            )

    def __post_init__(self) -> None:
        # source_id must be non-empty
        if not self.source_id or not self.source_id.strip():
            raise ContractValidationError(
                "source_id must be non-empty",
                field="source_id",
            )
        if not self._SHA256_RE.match(self.content_sha256):
            raise ContractValidationError(
                f"content_sha256 must be 64 hex chars, got: {self.content_sha256!r}",
                field="content_sha256",
            )
        # Validate headers: None or dict[str,str], no credentials
        RawDocument._validate_dict_str_str(self.headers, "headers")
        if self.headers is not None:
            for forbidden in ("authorization", "cookie", "set-cookie", "x-api-key"):
                if forbidden in {k.lower() for k in self.headers}:
                    raise ContractValidationError(
                        f"RawDocument headers must not contain credentials (found '{forbidden}')",
                        field="headers",
                    )
        # Validate metadata: None or dict, strict JSON (no NaN/Infinity)
        RawDocument._validate_dict_strict_json(self.metadata, "metadata")

    @staticmethod
    def compute_hash(data: bytes) -> str:
        """Return SHA-256 hex digest of raw bytes. Pure function, no I/O."""
        return hashlib.sha256(data).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_id": self.source_id,
            "source_url": self.source_url,
            "fetched_at": self.fetched_at,
            "http_status": self.http_status,
            "content_type": self.content_type,
            "content_sha256": self.content_sha256,
            "headers": self.headers,
            "metadata": self.metadata,
        }


# ── EvidenceDocument ──────────────────────────────────────────────────────


class EvidenceKind(str, Enum):
    """Kinds of trend evidence — distinct from job postings."""
    POLICY = "policy"
    ACADEMIC = "academic"
    INDUSTRY_REPORT = "industry_report"


@dataclass(slots=True)
class EvidenceDocument:
    """Independent trend evidence — policy, academic, industry report.

    MUST NOT inherit from CollectedJob.
    MUST NOT provide to_legacy_row().
    MUST NOT be writable into the jobs/job_postings tables.
    """

    evidence_id: str
    evidence_kind: EvidenceKind
    source_id: str
    source_name: str
    source_url: str
    title: str
    content: str
    published_at: str
    collected_at: str
    content_sha256: str
    license_note: str = ""
    metadata: Optional[Dict[str, Any]] = None

    _SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
    _UUID_V4_RE = re.compile(
        r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
        re.IGNORECASE,
    )

    def __post_init__(self) -> None:
        if isinstance(self.evidence_kind, str):
            try:
                object.__setattr__(self, "evidence_kind", EvidenceKind(self.evidence_kind))
            except ValueError:
                raise ContractValidationError(
                    f"Invalid evidence_kind: {self.evidence_kind!r}. "
                    f"Must be one of: {[e.value for e in EvidenceKind]}",
                    field="evidence_kind",
                )
        if not self.evidence_id or not self.evidence_id.strip():
            raise ContractValidationError("evidence_id must be non-empty", field="evidence_id")
        if self._UUID_V4_RE.match(self.evidence_id):
            raise ContractValidationError(
                f"evidence_id must not be a UUID v4, got: {self.evidence_id!r}",
                field="evidence_id",
            )
        if not self._SHA256_RE.match(self.content_sha256):
            raise ContractValidationError(
                f"content_sha256 must be 64 hex chars, got: {self.content_sha256!r}",
                field="content_sha256",
            )
        if self.metadata is not None:
            if not isinstance(self.metadata, dict):
                raise ContractValidationError(
                    f"metadata must be None or dict, got {type(self.metadata).__name__}",
                    field="metadata",
                )
            try:
                json.dumps(self.metadata, allow_nan=False)
            except (TypeError, ValueError) as e:
                raise ContractValidationError(
                    f"metadata is not strict-JSON-serializable: {e}",
                    field="metadata",
                )

    # NO to_legacy_row() — EvidenceDocument is NOT a job posting.

    def to_dict(self) -> Dict[str, Any]:
        """Serialise to dict. Must NOT emit anything resembling a job posting."""
        result: Dict[str, Any] = {
            "evidence_id": self.evidence_id,
            "evidence_kind": self.evidence_kind.value,
            "source_id": self.source_id,
            "source_name": self.source_name,
            "source_url": self.source_url,
            "title": self.title,
            "content": self.content,
            "published_at": self.published_at,
            "collected_at": self.collected_at,
            "content_sha256": self.content_sha256,
            "license_note": self.license_note,
        }
        if self.metadata is not None:
            result["metadata"] = self.metadata
        return result
