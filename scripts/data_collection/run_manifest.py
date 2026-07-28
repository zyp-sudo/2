"""Atomic collection-run publishing with immutable artifact manifests."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import secrets
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Any, Mapping


_RUN_ID_RE = re.compile(r"^run-[0-9]{8}T[0-9]{6}\.[0-9]{6}Z-[a-f0-9]{12}$")
_TOKEN_RE = re.compile(r"^[a-f0-9]{12}$")
_PATH_SEGMENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_SOURCE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SENSITIVE_KEYS = frozenset(
    {"authorization", "cookie", "password", "passwd", "secret", "token", "access_token", "api_key", "apikey", "x-api-key"}
)


class RunManifestError(RuntimeError):
    """Base exception for run publishing and verification."""


class RunManifestValidationError(RunManifestError):
    """Raised when caller-supplied run data is invalid."""


class RunManifestStateError(RunManifestError):
    """Raised when a writer operation is invalid for its state."""


class RunAlreadyExistsError(RunManifestError):
    """Raised instead of overwriting an existing immutable run."""


class RunManifestCorruptionError(RunManifestError):
    """Raised when a committed run or latest pointer fails verification."""


class LatestPointerUpdateError(RunManifestError):
    """A run committed successfully but latest.json could not be updated."""

    def __init__(self, run_id: str, cause: Exception):
        self.run_id = run_id
        super().__init__(f"run {run_id} committed but latest pointer update failed")
        self.__cause__ = cause


def _parse_timestamp(value: object, field_name: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise RunManifestValidationError(f"{field_name} must be a non-empty ISO-8601 string")
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise RunManifestValidationError(f"{field_name} must be valid ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise RunManifestValidationError(f"{field_name} must include a timezone")
    return parsed


def _validate_token(token: object) -> str:
    if not isinstance(token, str) or not _TOKEN_RE.fullmatch(token):
        raise RunManifestValidationError("run token must be 12 lowercase hex characters")
    return token


def new_collection_run_id(*, now: datetime | None = None, token: str | None = None) -> str:
    """Create a sortable, same-second-safe run id without UUID semantics."""

    instant = now if now is not None else datetime.now(timezone.utc)
    if not isinstance(instant, datetime) or instant.tzinfo is None or instant.utcoffset() is None:
        raise RunManifestValidationError("run-id time must be timezone-aware")
    suffix = _validate_token(token if token is not None else secrets.token_hex(6))
    utc = instant.astimezone(timezone.utc)
    return f"run-{utc.strftime('%Y%m%dT%H%M%S.%fZ')}-{suffix}"


def _validate_run_id(run_id: object) -> str:
    if not isinstance(run_id, str) or not _RUN_ID_RE.fullmatch(run_id):
        raise RunManifestValidationError("collection_run_id has invalid format")
    return run_id


def _safe_relative_path(value: object) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise RunManifestValidationError("artifact path must be a POSIX relative path")
    # Validate raw segments before PurePosixPath normalizes duplicate slashes
    # or dot components away.
    raw_parts = value.split("/")
    if any(part in {"", ".", ".."} for part in raw_parts):
        raise RunManifestValidationError("artifact path must not contain empty or dot segments")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise RunManifestValidationError("artifact path must not escape the run")
    if any(not _PATH_SEGMENT_RE.fullmatch(part) for part in path.parts):
        raise RunManifestValidationError("artifact path contains unsafe characters")
    if path.as_posix() == "manifest.json":
        raise RunManifestValidationError("manifest.json is reserved")
    return path.as_posix()


def _sanitize_json(value: Any, *, key: str | None = None) -> Any:
    if key is not None and key.lower() in _SENSITIVE_KEYS:
        return "[REDACTED]"
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise RunManifestValidationError("metadata must not contain NaN or Infinity")
        return value
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for raw_key, item in value.items():
            if not isinstance(raw_key, str):
                raise RunManifestValidationError("metadata keys must be strings")
            result[raw_key] = _sanitize_json(item, key=raw_key)
        return result
    if isinstance(value, (list, tuple)):
        return [_sanitize_json(item) for item in value]
    raise RunManifestValidationError(f"metadata contains unsupported type {type(value).__name__}")


def _validate_source_counts(value: Mapping[str, int] | None) -> Mapping[str, int]:
    if value is None:
        return MappingProxyType({})
    if not isinstance(value, Mapping):
        raise RunManifestValidationError("source_counts must be a mapping")
    copied: dict[str, int] = {}
    for source_id, count in value.items():
        if not isinstance(source_id, str) or not _SOURCE_ID_RE.fullmatch(source_id):
            raise RunManifestValidationError("source_counts contains an invalid source_id")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise RunManifestValidationError("source count must be a non-negative integer")
        copied[source_id] = count
    return MappingProxyType(copied)


def _canonical_json_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _strict_json_loads(data: bytes) -> Any:
    def reject_constant(value: str) -> None:
        raise ValueError(f"invalid JSON constant {value}")

    return json.loads(data.decode("utf-8"), parse_constant=reject_constant)


def _write_bytes_sync(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, raw_temp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temp = Path(raw_temp)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def _publish_directory(staging: Path, final: Path) -> None:
    os.replace(staging, final)


@dataclass(frozen=True)
class ArtifactRecord:
    path: str
    size: int
    sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "size": self.size, "sha256": self.sha256}


@dataclass(frozen=True)
class RunManifest:
    collection_run_id: str
    started_at: str
    completed_at: str
    artifacts: tuple[ArtifactRecord, ...]
    source_counts: Mapping[str, int]
    metadata: Mapping[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "collection_run_id": self.collection_run_id,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "status": "complete",
            "artifacts": [item.to_dict() for item in self.artifacts],
            "source_counts": dict(self.source_counts),
            "metadata": dict(self.metadata),
        }


class CollectionRunWriter:
    """Stage artifacts and atomically publish an immutable completed run."""

    def __init__(
        self,
        root: str | os.PathLike[str],
        collection_run_id: str,
        *,
        started_at: str,
        staging_token: str | None = None,
    ) -> None:
        if not isinstance(root, (str, os.PathLike)) or not os.fspath(root):
            raise RunManifestValidationError("root must be a non-empty path")
        self._root = Path(root).absolute()
        self._run_id = _validate_run_id(collection_run_id)
        self._started_at_text = started_at
        self._started_at = _parse_timestamp(started_at, "started_at")
        token = _validate_token(staging_token if staging_token is not None else secrets.token_hex(6))
        self._state = "open"
        self._written: set[str] = set()

        self._root.mkdir(parents=True, exist_ok=True)
        if self._root.is_symlink() or not self._root.is_dir():
            raise RunManifestValidationError("root must be a real directory")
        self._root = self._root.resolve()
        self._runs_dir = self._root / "runs"
        self._staging_root = self._root / ".staging"
        self._runs_dir.mkdir(exist_ok=True)
        self._staging_root.mkdir(exist_ok=True)
        for directory, label in (
            (self._runs_dir, "runs"),
            (self._staging_root, ".staging"),
        ):
            if directory.is_symlink() or not directory.is_dir():
                raise RunManifestValidationError(f"{label} must be a real directory")
            try:
                directory.resolve().relative_to(self._root)
            except ValueError as exc:
                raise RunManifestValidationError(f"{label} escapes the output root") from exc
        self._staging = self._staging_root / f".{self._run_id}.{token}.tmp"
        try:
            self._staging.mkdir()
        except FileExistsError as exc:
            raise RunManifestStateError("staging directory already exists") from exc

    @property
    def state(self) -> str:
        return self._state

    @property
    def collection_run_id(self) -> str:
        return self._run_id

    @property
    def staging_dir(self) -> Path:
        return self._staging

    def _require_open(self) -> None:
        if self._state != "open":
            raise RunManifestStateError(f"writer is {self._state}, expected open")

    def write_bytes(self, relative_path: str, data: bytes) -> Path:
        self._require_open()
        safe_path = _safe_relative_path(relative_path)
        if safe_path in self._written:
            raise RunManifestStateError(f"artifact already written: {safe_path}")
        if not isinstance(data, bytes):
            raise RunManifestValidationError("artifact data must be bytes")
        destination = self._staging.joinpath(*PurePosixPath(safe_path).parts)
        _write_bytes_sync(destination, data)
        self._written.add(safe_path)
        return destination

    def write_json(self, relative_path: str, value: Any) -> Path:
        sanitized = _sanitize_json(value)
        return self.write_bytes(relative_path, _canonical_json_bytes(sanitized))

    def _artifact_records(self) -> tuple[ArtifactRecord, ...]:
        records: list[ArtifactRecord] = []
        for relative in sorted(self._written):
            path = self._staging.joinpath(*PurePosixPath(relative).parts)
            if path.is_symlink() or not path.is_file():
                raise RunManifestStateError(f"artifact is missing or not a regular file: {relative}")
            data = path.read_bytes()
            records.append(ArtifactRecord(relative, len(data), _sha256(data)))
        if not records:
            raise RunManifestStateError("cannot commit a run without artifacts")
        return tuple(records)

    def commit(
        self,
        *,
        completed_at: str,
        source_counts: Mapping[str, int] | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> RunManifest:
        self._require_open()
        completed = _parse_timestamp(completed_at, "completed_at")
        if completed < self._started_at:
            raise RunManifestValidationError("completed_at must not precede started_at")
        counts = _validate_source_counts(source_counts)
        if metadata is not None and not isinstance(metadata, Mapping):
            raise RunManifestValidationError("metadata must be a mapping or None")
        safe_metadata = MappingProxyType(dict(_sanitize_json(dict(metadata or {}))))
        manifest = RunManifest(
            collection_run_id=self._run_id,
            started_at=self._started_at_text,
            completed_at=completed_at,
            artifacts=self._artifact_records(),
            source_counts=counts,
            metadata=safe_metadata,
        )
        manifest_bytes = _canonical_json_bytes(manifest.to_dict())
        _write_bytes_sync(self._staging / "manifest.json", manifest_bytes)

        final = self._runs_dir / self._run_id
        if final.exists():
            raise RunAlreadyExistsError(f"run already exists: {self._run_id}")
        try:
            _publish_directory(self._staging, final)
        except OSError as exc:
            if final.exists():
                raise RunAlreadyExistsError(f"run already exists: {self._run_id}") from exc
            raise
        self._state = "committed"
        self._staging = final

        latest = {
            "schema_version": 1,
            "collection_run_id": self._run_id,
            "manifest_sha256": _sha256(manifest_bytes),
        }
        try:
            _atomic_write_bytes(self._root / "latest.json", _canonical_json_bytes(latest))
        except Exception as exc:
            raise LatestPointerUpdateError(self._run_id, exc) from exc
        return manifest

    def abort(self) -> None:
        if self._state == "open":
            if self._staging.exists():
                shutil.rmtree(self._staging)
            self._state = "aborted"
        elif self._state != "aborted":
            raise RunManifestStateError("cannot abort a committed run")

    def __enter__(self) -> "CollectionRunWriter":
        self._require_open()
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        if self._state == "open":
            self.abort()


def _manifest_from_payload(payload: Any) -> RunManifest:
    if not isinstance(payload, dict) or payload.get("schema_version") != 1 or payload.get("status") != "complete":
        raise RunManifestCorruptionError("manifest schema or status is invalid")
    try:
        run_id = _validate_run_id(payload["collection_run_id"])
        started_at = payload["started_at"]
        completed_at = payload["completed_at"]
        started = _parse_timestamp(started_at, "started_at")
        completed = _parse_timestamp(completed_at, "completed_at")
        if completed < started:
            raise RunManifestValidationError("completed before started")
        raw_artifacts = payload["artifacts"]
        if not isinstance(raw_artifacts, list) or not raw_artifacts:
            raise RunManifestValidationError("artifacts must be non-empty")
        artifacts: list[ArtifactRecord] = []
        seen: set[str] = set()
        for item in raw_artifacts:
            if not isinstance(item, dict):
                raise RunManifestValidationError("artifact entry must be an object")
            path = _safe_relative_path(item.get("path"))
            size = item.get("size")
            digest = item.get("sha256")
            if path in seen or isinstance(size, bool) or not isinstance(size, int) or size < 0:
                raise RunManifestValidationError("artifact identity or size is invalid")
            if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
                raise RunManifestValidationError("artifact digest is invalid")
            seen.add(path)
            artifacts.append(ArtifactRecord(path, size, digest))
        counts = _validate_source_counts(payload.get("source_counts"))
        metadata = payload.get("metadata")
        if not isinstance(metadata, dict):
            raise RunManifestValidationError("metadata must be an object")
        safe_metadata = MappingProxyType(dict(_sanitize_json(metadata)))
        return RunManifest(run_id, started_at, completed_at, tuple(artifacts), counts, safe_metadata)
    except (KeyError, TypeError, RunManifestValidationError) as exc:
        raise RunManifestCorruptionError("manifest content is invalid") from exc


def load_manifest(root: str | os.PathLike[str], collection_run_id: str) -> RunManifest:
    run_id = _validate_run_id(collection_run_id)
    root_path = Path(root).absolute().resolve()
    run_dir = root_path / "runs" / run_id
    if run_dir.is_symlink() or not run_dir.is_dir():
        raise RunManifestCorruptionError("committed run directory is missing or unsafe")
    manifest_path = run_dir / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise RunManifestCorruptionError("manifest.json is missing or unsafe")
    try:
        payload = _strict_json_loads(manifest_path.read_bytes())
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise RunManifestCorruptionError("manifest.json cannot be decoded") from exc
    manifest = _manifest_from_payload(payload)
    if manifest.collection_run_id != run_id:
        raise RunManifestCorruptionError("manifest run id does not match directory")

    expected = {item.path: item for item in manifest.artifacts}
    actual: set[str] = set()
    for path in run_dir.rglob("*"):
        if path.is_dir():
            continue
        if path.is_symlink() or not path.is_file():
            raise RunManifestCorruptionError("run contains a non-regular artifact")
        relative = path.relative_to(run_dir).as_posix()
        if relative == "manifest.json":
            continue
        actual.add(relative)
        record = expected.get(relative)
        if record is None:
            raise RunManifestCorruptionError(f"unlisted artifact present: {relative}")
        data = path.read_bytes()
        if len(data) != record.size or _sha256(data) != record.sha256:
            raise RunManifestCorruptionError(f"artifact verification failed: {relative}")
    if actual != set(expected):
        raise RunManifestCorruptionError("one or more manifest artifacts are missing")
    return manifest


def load_latest(root: str | os.PathLike[str]) -> RunManifest:
    root_path = Path(root).absolute().resolve()
    latest_path = root_path / "latest.json"
    if latest_path.is_symlink() or not latest_path.is_file():
        raise RunManifestCorruptionError("latest.json is missing or unsafe")
    try:
        raw_latest = latest_path.read_bytes()
        payload = _strict_json_loads(raw_latest)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise RunManifestCorruptionError("latest.json cannot be decoded") from exc
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise RunManifestCorruptionError("latest pointer schema is invalid")
    run_id = payload.get("collection_run_id")
    expected_hash = payload.get("manifest_sha256")
    try:
        run_id = _validate_run_id(run_id)
    except RunManifestValidationError as exc:
        raise RunManifestCorruptionError("latest pointer run id is invalid") from exc
    manifest_path = root_path / "runs" / run_id / "manifest.json"
    try:
        manifest_bytes = manifest_path.read_bytes()
    except OSError as exc:
        raise RunManifestCorruptionError("latest target manifest is missing") from exc
    if not isinstance(expected_hash, str) or _sha256(manifest_bytes) != expected_hash:
        raise RunManifestCorruptionError("latest manifest hash mismatch")
    return load_manifest(root_path, run_id)
