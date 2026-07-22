"""Content-addressed storage for complete, replayable HTTP responses.

Records are immutable and published atomically at::

    <root>/<source_id>/<YYYY>/<MM>/<DD>/<sha256>/
        body.bin
        metadata.json

The response body is stored byte-for-byte. Credential-bearing response
headers and sensitive URL query values are removed from persisted metadata.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from scripts.data_collection.adapters.base import AdapterRequest
from scripts.data_collection.contracts import RawDocument
from scripts.data_collection.transport import TransportResponse


_SOURCE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
_FORBIDDEN_HEADERS = frozenset(
    {"authorization", "cookie", "set-cookie", "x-api-key", "proxy-authorization"}
)
_SENSITIVE_KEYS = frozenset(
    {
        "authorization",
        "cookie",
        "password",
        "passwd",
        "secret",
        "token",
        "access_token",
        "api_key",
        "apikey",
        "x-api-key",
        "signature",
        "sig",
    }
)


class RawStoreError(RuntimeError):
    """Base class for raw-store failures."""


class RawStoreValidationError(RawStoreError):
    """Raised for invalid source ids, timestamps, roots, or values."""


class RawStoreCorruptionError(RawStoreError):
    """Raised when a committed record is incomplete or fails its hash."""


def _validate_source_id(source_id: object) -> str:
    if not isinstance(source_id, str) or not _SOURCE_ID_RE.fullmatch(source_id):
        raise RawStoreValidationError("source_id contains unsafe path characters")
    if source_id in {".", ".."}:
        raise RawStoreValidationError("source_id must not be a path segment")
    return source_id


def _parse_fetched_at(value: object) -> datetime:
    if not isinstance(value, str) or not value:
        raise RawStoreValidationError("fetched_at must be a non-empty ISO-8601 string")
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise RawStoreValidationError("fetched_at must be valid ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise RawStoreValidationError("fetched_at must include a timezone offset")
    return parsed


def _header_get(headers: Mapping[str, str], name: str) -> str:
    lowered = name.lower()
    for key, value in headers.items():
        if str(key).lower() == lowered:
            return str(value)
    return ""


def _safe_headers(headers: Mapping[str, str]) -> dict[str, str]:
    return {
        str(key): str(value)
        for key, value in headers.items()
        if str(key).lower() not in _FORBIDDEN_HEADERS
    }


def _sanitize_url(url: str) -> str:
    try:
        parts = urlsplit(str(url))
    except ValueError:
        return ""
    safe_query = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        safe_query.append((key, "[REDACTED]" if key.lower() in _SENSITIVE_KEYS else value))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(safe_query), ""))


def _sanitize_json(value: Any, *, key: str | None = None) -> Any:
    if key is not None and key.lower() in _SENSITIVE_KEYS:
        return "[REDACTED]"
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise RawStoreValidationError("metadata must not contain NaN or Infinity")
        return value
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for raw_key, item in value.items():
            if not isinstance(raw_key, str):
                raise RawStoreValidationError("metadata keys must be strings")
            result[raw_key] = _sanitize_json(item, key=raw_key)
        return result
    if isinstance(value, (list, tuple)):
        return [_sanitize_json(item) for item in value]
    raise RawStoreValidationError(
        f"metadata contains unsupported type {type(value).__name__}"
    )


def _strict_json_loads(data: bytes) -> Any:
    def reject_constant(value: str) -> None:
        raise ValueError(f"invalid JSON constant {value}")

    return json.loads(data.decode("utf-8"), parse_constant=reject_constant)


def _write_bytes_sync(path: Path, data: bytes) -> None:
    with path.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


@dataclass(frozen=True)
class StoredRawResponse:
    """A verified persisted response and its replay conversion."""

    document: RawDocument
    body: bytes
    final_url: str
    record_dir: Path

    def __post_init__(self) -> None:
        object.__setattr__(self, "body", bytes(self.body))

    def to_transport_response(self) -> TransportResponse:
        return TransportResponse(
            status=self.document.http_status,
            headers=dict(self.document.headers or {}),
            body=self.body,
            final_url=self.final_url,
        )


class RawStore:
    """Store and verify immutable, content-addressed raw HTTP responses."""

    def __init__(self, root: str | os.PathLike[str]) -> None:
        if not isinstance(root, (str, os.PathLike)) or not os.fspath(root):
            raise RawStoreValidationError("root must be a non-empty path")
        raw_root = Path(root)
        self._root = raw_root.absolute()

    @property
    def root(self) -> Path:
        return self._root

    def _ensure_root(self) -> Path:
        self._root.mkdir(parents=True, exist_ok=True)
        if self._root.is_symlink() or not self._root.is_dir():
            raise RawStoreValidationError("raw-store root must be a real directory")
        return self._root.resolve()

    def _record_dir(self, source_id: str, fetched_at: datetime, digest: str) -> Path:
        safe_source = _validate_source_id(source_id)
        if not _SHA256_RE.fullmatch(digest):
            raise RawStoreValidationError("content_sha256 must be lowercase SHA-256")
        root = self._ensure_root()
        parent = root / safe_source / f"{fetched_at.year:04d}" / f"{fetched_at.month:02d}" / f"{fetched_at.day:02d}"
        parent.mkdir(parents=True, exist_ok=True)
        resolved_parent = parent.resolve()
        try:
            resolved_parent.relative_to(root)
        except ValueError as exc:
            raise RawStoreValidationError("raw-store path escapes root") from exc
        return resolved_parent / digest

    def store(
        self,
        request: AdapterRequest,
        response: TransportResponse,
        *,
        fetched_at: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> StoredRawResponse:
        if not isinstance(request, AdapterRequest):
            raise RawStoreValidationError("request must be an AdapterRequest")
        if not isinstance(response, TransportResponse):
            raise RawStoreValidationError("response must be a TransportResponse")
        parsed_at = _parse_fetched_at(fetched_at)
        source_id = _validate_source_id(request.source_id)
        if isinstance(response.status, bool) or not isinstance(response.status, int):
            raise RawStoreValidationError("response status must be an integer")
        if response.status < 100 or response.status > 599:
            raise RawStoreValidationError("response status must be between 100 and 599")

        body = bytes(response.body)
        digest = RawDocument.compute_hash(body)
        record_dir = self._record_dir(source_id, parsed_at, digest)
        if record_dir.exists():
            return self._load_record(record_dir, source_id, parsed_at.date().isoformat(), digest)

        safe_headers = _safe_headers(response.headers)
        if metadata is not None and not isinstance(metadata, Mapping):
            raise RawStoreValidationError("metadata must be a mapping or None")
        safe_extra = _sanitize_json(dict(metadata or {}))
        document_metadata = {
            "request_method": request.method,
            "request_stage": request.stage,
            "request_page": request.page,
            "final_url": _sanitize_url(response.final_url),
            "extra": safe_extra,
        }
        document = RawDocument(
            source_id=source_id,
            source_url=_sanitize_url(request.url),
            fetched_at=fetched_at,
            http_status=response.status,
            content_type=_header_get(safe_headers, "content-type"),
            content_sha256=digest,
            headers=safe_headers,
            metadata=document_metadata,
        )
        payload = {
            "schema_version": 1,
            "document": document.to_dict(),
            "final_url": _sanitize_url(response.final_url),
            "body_file": "body.bin",
        }
        metadata_bytes = (
            json.dumps(payload, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
            + "\n"
        ).encode("utf-8")

        parent = record_dir.parent
        staging = Path(tempfile.mkdtemp(prefix=f".{digest}.", suffix=".tmp", dir=parent))
        try:
            _write_bytes_sync(staging / "body.bin", body)
            _write_bytes_sync(staging / "metadata.json", metadata_bytes)
            try:
                os.replace(staging, record_dir)
            except OSError:
                if not record_dir.exists():
                    raise
                # A concurrent identical writer won. Validate its committed record.
            return self._load_record(record_dir, source_id, parsed_at.date().isoformat(), digest)
        finally:
            if staging.exists():
                shutil.rmtree(staging)

    def load(self, source_id: str, fetched_date: str, content_sha256: str) -> StoredRawResponse:
        safe_source = _validate_source_id(source_id)
        if not _SHA256_RE.fullmatch(content_sha256):
            raise RawStoreValidationError("content_sha256 must be lowercase SHA-256")
        try:
            parsed_date = datetime.strptime(fetched_date, "%Y-%m-%d").date()
        except (TypeError, ValueError) as exc:
            raise RawStoreValidationError("fetched_date must be YYYY-MM-DD") from exc
        if parsed_date.isoformat() != fetched_date:
            raise RawStoreValidationError("fetched_date must be zero-padded YYYY-MM-DD")
        root = self._ensure_root()
        record_dir = root / safe_source / f"{parsed_date.year:04d}" / f"{parsed_date.month:02d}" / f"{parsed_date.day:02d}" / content_sha256
        return self._load_record(record_dir, safe_source, parsed_date.isoformat(), content_sha256)

    def _load_record(
        self, record_dir: Path, source_id: str, fetched_date: str, digest: str
    ) -> StoredRawResponse:
        root = self._ensure_root()
        if record_dir.is_symlink():
            raise RawStoreCorruptionError("raw response record must not be a symlink")
        try:
            resolved = record_dir.resolve(strict=True)
            resolved.relative_to(root)
        except (FileNotFoundError, ValueError) as exc:
            raise RawStoreCorruptionError("raw response record does not exist or escapes root") from exc
        if resolved.is_symlink() or not resolved.is_dir():
            raise RawStoreCorruptionError("raw response record must be a real directory")

        body_path = resolved / "body.bin"
        metadata_path = resolved / "metadata.json"
        if (
            not body_path.is_file()
            or body_path.is_symlink()
            or not metadata_path.is_file()
            or metadata_path.is_symlink()
        ):
            raise RawStoreCorruptionError("raw response record is incomplete")
        try:
            body = body_path.read_bytes()
            payload = _strict_json_loads(metadata_path.read_bytes())
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            raise RawStoreCorruptionError("raw response record cannot be decoded") from exc
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise RawStoreCorruptionError("unsupported raw response metadata schema")
        if payload.get("body_file") != "body.bin" or not isinstance(payload.get("document"), dict):
            raise RawStoreCorruptionError("raw response metadata is invalid")

        actual_digest = RawDocument.compute_hash(body)
        if actual_digest != digest:
            raise RawStoreCorruptionError("raw response body hash mismatch")
        try:
            document = RawDocument(**payload["document"])
        except Exception as exc:
            raise RawStoreCorruptionError("raw response document contract is invalid") from exc
        if document.source_id != source_id or document.content_sha256 != digest:
            raise RawStoreCorruptionError("raw response identity mismatch")
        try:
            document_date = _parse_fetched_at(document.fetched_at).date().isoformat()
        except RawStoreValidationError as exc:
            raise RawStoreCorruptionError("raw response timestamp is invalid") from exc
        if document_date != fetched_date:
            raise RawStoreCorruptionError("raw response date mismatch")
        final_url = payload.get("final_url")
        if not isinstance(final_url, str):
            raise RawStoreCorruptionError("raw response final_url is invalid")
        return StoredRawResponse(document, body, final_url, resolved)
