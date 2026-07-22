"""DS-M02A Base: AdapterRequest, AdapterTransport Protocol, JobAdapter Protocol,
AdapterError hierarchy, and shared row-assembly helpers.

No sys.path manipulation at import time. No HTTP, no I/O, no global state.
normalize_text is inlined to avoid depending on modules that require path hacks.
"""

from __future__ import annotations

import html as _html
import re as _re
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Protocol, runtime_checkable

from scripts.data_collection.contracts import CollectedJob, LEGACY_JOB_FIELDS, ContractValidationError

# ── Inlined normalize_text (matches etl_unify_jobs.py::normalize_text exactly) ──
# Inlined to avoid importing etl_unify_jobs, which uses absolute imports
# that require sys.path manipulation. The three-line implementation is stable.


def normalize_text(value: Any) -> str:
    """Match etl_unify_jobs.py::normalize_text precisely: html.unescape, strip tags, collapse whitespace."""
    value = _html.unescape(str(value or ""))
    value = _re.sub(r"<[^>]+>", " ", value)
    return _re.sub(r"\s+", " ", value).strip()


# ── extract_skills from taxonomy (stable package import, no path hack) ─────
from scripts.job_taxonomy import extract_skills  # noqa: E402


# ── Recursive deep-freeze ────────────────────────────────────────────────────


def _deep_freeze(obj: Any) -> Any:
    """Recursively freeze standard containers into read-only equivalents.

    - dict/OrderedDict → MappingProxyType with all values recursively frozen
    - list/tuple → tuple with all items recursively frozen
    - set/frozenset → frozenset (items must be hashable — scalars)
    - scalars (str, int, float, bool, None, bytes) → returned as-is
    """
    if obj is None:
        return None
    if isinstance(obj, (str, int, float, bool, bytes)):
        return obj
    if isinstance(obj, Mapping):
        return MappingProxyType({k: _deep_freeze(v) for k, v in obj.items()})
    if isinstance(obj, (list, tuple)):
        return tuple(_deep_freeze(v) for v in obj)
    if isinstance(obj, (set, frozenset)):
        return frozenset(_deep_freeze(v) for v in obj)
    # Fallback: unknown container → pass through (caller's responsibility)
    return obj


def _safe_defensive_copy(d: Optional[Dict[str, Any]]) -> Optional[Mapping[str, Any]]:
    """Defensive recursive freeze or return None."""
    if d is None:
        return None
    return _deep_freeze(dict(d))


# ── AdapterRequest (pure data, no I/O) ──────────────────────────────────────


@dataclass(frozen=True, slots=True)
class AdapterRequest:
    """Immutable request descriptor. Pure data — never executes network.

    params, body, headers are recursively defensively copied into read-only
    structures so that callers cannot mutate the request (or nested objects
    within it) after construction.
    """

    source_id: str
    stage: str  # e.g. "query", "detail", "page"
    method: str = "GET"  # GET | POST
    url: str = ""
    params: Optional[Mapping[str, Any]] = None
    body: Optional[Mapping[str, Any]] = None
    headers: Optional[Mapping[str, str]] = None
    page: int = 1

    def __post_init__(self):
        object.__setattr__(self, "params", _safe_defensive_copy(self.params))
        object.__setattr__(self, "body", _safe_defensive_copy(self.body))
        object.__setattr__(self, "headers", _safe_defensive_copy(self.headers))


# ── Transport Protocol ──────────────────────────────────────────────────────


@runtime_checkable
class AdapterTransport(Protocol):
    """Injection point for HTTP-like data retrieval.

    Production implementations belong in DS-M03A.
    Tests use in-memory fake returning synthetic fixtures.
    """

    def fetch(self, request: AdapterRequest) -> object:
        """Return a parsed JSON object (dict) or a str (HTML).

        MUST raise on any transport error — never return None or a sentinel.
        """
        ...


# ── AdapterError hierarchy ──────────────────────────────────────────────────


class AdapterError(Exception):
    """Base for all adapter-level errors. Carries source_id and stage."""

    def __init__(self, message: str, source_id: str = "", stage: str = ""):
        self.source_id = source_id
        self.stage = stage
        super().__init__(message)

    def __str__(self) -> str:
        base = super().__str__()
        parts = [f"[{self.source_id}]"] if self.source_id else []
        parts.append(f"[stage={self.stage}]" if self.stage else "")
        parts.append(base)
        return " ".join(parts)


class TransportError(AdapterError):
    """Wraps exceptions from AdapterTransport.fetch().

    __cause__ is the original exception for debugging.
    The public message contains only safe context (source_id, stage, page)
    — never the original exception text which may leak credentials.
    """

    def __init__(self, message: str, source_id: str = "", stage: str = "", exc: Optional[Exception] = None):
        super().__init__(message, source_id=source_id, stage=stage)
        if exc is not None:
            self.__cause__ = exc


def _safe_transport_error(source_id: str, stage: str, page: int, exc: Exception) -> TransportError:
    """Build a TransportError with safe message — no secret leakage from exc text."""
    return TransportError(
        f"Request failed for source '{source_id}' at stage '{stage}' (page {page}): {type(exc).__name__}",
        source_id=source_id,
        stage=stage,
        exc=exc,
    )


class ParseError(AdapterError):
    """Response exists but structure/types are wrong or malformed."""


class SelectionError(AdapterError):
    """Adapter selection/dispatch failure (unknown source, disabled, etc.)."""


class ContractError(AdapterError):
    """CollectedJob construction failed contract validation — wraps ContractValidationError."""


# ── JobAdapter Protocol ─────────────────────────────────────────────────────


@runtime_checkable
class JobAdapter(Protocol):
    """Protocol every source adapter must satisfy."""

    source_id: str
    source_name: str

    def collect(
        self,
        transport: AdapterTransport,
        *,
        limit: int = 0,
        fetched_at: str = "",
    ) -> List[CollectedJob]:
        """Collect jobs via the given transport. Must be offline-testable."""
        ...


# ── Shared helper: millis_to_iso (matches legacy exactly) ───────────────────


def millis_to_iso(value: Any) -> str:
    """Convert epoch millis (int) or seconds to ISO 8601 +08:00.

    Matches crawl_jobs_100k.py::millis_to_iso precisely.
    """
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return normalize_text(str(value or ""))
    if number <= 0:
        return ""
    if number > 10_000_000_000:
        number = number / 1000
    return datetime.fromtimestamp(number, timezone(timedelta(hours=8))).isoformat(timespec="seconds")


# ── Shared helper: extract_city_parts (matches legacy exactly) ─────────────


def extract_city_parts(location: Any) -> tuple:
    """Return (province, city) from a location string.

    Matches crawl_jobs_100k.py::extract_city_parts precisely.
    """
    text = normalize_text(str(location or ""))
    if not text:
        return "", ""
    text = text.replace("China\\", "").replace("中国/", "").replace("中国\\", "")
    text = text.split(";")[0].split(",")[0]
    text = text.replace("-", "/")
    parts = [part for part in _re.split(r"[/\s]+", text) if part]
    if len(parts) >= 2:
        return parts[-2], parts[-1]
    return "", parts[0] if parts else ""


# ── Shared: build a CollectedJob from source fields ────────────────────────


def build_collected_job(
    *,
    source: str = "",
    post_id: str = "",
    title: str = "",
    company: str = "",
    bg: str = "",
    product: str = "",
    category: str = "",
    country: str = "China",
    province: str = "",
    city: str = "",
    job_type: str = "",
    work_years: str = "",
    updated_at: str = "",
    responsibility: str = "",
    requirement: str = "",
    source_url: str = "",
    fetched_at: str = "",
    skill_text_extra: str = "",
    source_id: str = "",
) -> CollectedJob:
    """Assemble a CollectedJob from source-parsed fields.

    Uses inlined normalize_text and taxonomy extract_skills.
    Wraps ContractValidationError into ContractError with source context.
    """
    text_for_skills = normalize_text(
        " ".join(
            str(p or "") for p in [title, company, category, bg, product, responsibility, requirement, skill_text_extra]
        )
    )
    skills = "|".join(extract_skills(text_for_skills))

    row: Dict[str, str] = {
        "source": normalize_text(source),
        "postId": normalize_text(post_id),
        "title": normalize_text(title),
        "company": normalize_text(company),
        "bg": normalize_text(bg),
        "product": normalize_text(product),
        "category": normalize_text(category),
        "country": normalize_text(country),
        "province": normalize_text(province),
        "city": normalize_text(city),
        "jobType": normalize_text(job_type),
        "workYears": normalize_text(work_years),
        "lastUpdateTime": normalize_text(updated_at),
        "responsibility": normalize_text(responsibility),
        "requirement": normalize_text(requirement),
        "skills": skills,
        "sourceUrl": normalize_text(source_url),
        "fetchedAt": str(fetched_at or ""),
    }
    try:
        return CollectedJob.from_legacy_row(row, allow_extra=False)
    except ContractValidationError as exc:
        raise ContractError(
            f"Row validation failed for source '{source_id or source}': {exc}",
            source_id=source_id or source,
            stage="build",
        ) from exc


# ── Shared: safe access helpers ─────────────────────────────────────────────


def _require_key(data: object, key: str, *, source_id: str, stage: str) -> Any:
    """Get key from dict or raise ParseError."""
    if not isinstance(data, dict):
        raise ParseError(
            f"Expected dict for key '{key}', got {type(data).__name__}",
            source_id=source_id,
            stage=stage,
        )
    if key not in data:
        raise ParseError(
            f"Missing required key '{key}' in response",
            source_id=source_id,
            stage=stage,
        )
    return data[key]


def _str_or_empty(value: Any) -> str:
    """Return str(value) or '' for None. Matches legacy clean/normalize_text."""
    if value is None:
        return ""
    return normalize_text(str(value))
