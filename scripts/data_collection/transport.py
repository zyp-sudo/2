"""DS-M03A Production HTTP transport with bounded retry, exponential backoff, and 429 Retry-After.

Pure stdlib — no third-party HTTP libraries.  Provides:

- RetryPolicy: immutable retry/timeout configuration with strict input validation
- TransportResponse: immutable response envelope with defensive copy
- fetch_raw(): HTTP request with timeout, finite retry, and safe error handling
- fetch(): JSON/HTML-aware wrapper compatible with AdapterTransport Protocol

Importing this module does NOT read the environment, open sockets, sleep,
create files, or mutate global state.  Only explicit calls to fetch / fetch_raw
initiate network activity.
"""

from __future__ import annotations

import email.utils as _email_utils
import json as _json
import math as _math
import urllib.error as _urllib_error
import urllib.parse as _url_parse
import urllib.request as _urllib_request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Mapping, Optional, Protocol, Union

from scripts.data_collection.adapters.base import (
    AdapterRequest,
    AdapterTransport,
    TransportError,
    _safe_transport_error,
)

# ── Retry policy ─────────────────────────────────────────────────────────────

_RETRYABLE_STATUSES: frozenset = frozenset({408, 425, 429, 500, 502, 503, 504})


@dataclass(frozen=True)
class RetryPolicy:
    """Immutable retry/timeout configuration.  All values are finite numbers."""

    max_attempts: int = 3
    base_backoff: float = 1.0
    max_backoff: float = 30.0
    timeout: float = 10.0

    def __post_init__(self) -> None:
        _validate_finite_positive_int(self.max_attempts, "max_attempts", at_least=1)
        _validate_finite_non_negative(self.base_backoff, "base_backoff")
        _validate_finite_positive(self.max_backoff, "max_backoff")
        _validate_finite_positive(self.timeout, "timeout")
        if self.max_backoff < self.base_backoff:
            raise ValueError(
                f"max_backoff ({self.max_backoff}) must be >= base_backoff ({self.base_backoff})"
            )


# ── Response envelope ────────────────────────────────────────────────────────


@dataclass(frozen=True)
class TransportResponse:
    """Immutable, defensively-copied HTTP response envelope."""

    status: int
    headers: Mapping[str, str]
    body: bytes
    final_url: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "headers", _deep_freeze_headers(self.headers))
        object.__setattr__(self, "body", bytes(self.body))


# ── Executor protocol ────────────────────────────────────────────────────────


class FetchExecutor(Protocol):
    """Pluggable HTTP executor — real or fake — consumed by fetch_raw."""

    def __call__(
        self, request: AdapterRequest, timeout: float
    ) -> tuple[int, Mapping[str, str], bytes, str]:
        """Execute one HTTP call; return (status, headers, body, final_url).

        Must raise OSError / TimeoutError or other exceptions on transport
        failure — never return a sentinel.
        """
        ...


# ── Default urllib executor ──────────────────────────────────────────────────
# No global state, no import-time network.


def default_executor(request: AdapterRequest, timeout: float) -> tuple[int, Mapping[str, str], bytes, str]:
    """Real HTTP call via urllib.request.  Only called explicitly by fetch_raw."""
    url = request.url
    headers: Dict[str, str] = dict(request.headers or {})

    if request.method == "GET":
        if request.params:
            encoded = _url_parse.urlencode(
                [(k, str(v)) for k, v in (request.params or {}).items()],
                doseq=True,
            )
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}{encoded}"
        data_bytes = None
    elif request.method == "POST":
        if request.body:
            data_bytes = _json.dumps(dict(request.body)).encode("utf-8")
            if "content-type" not in {k.lower() for k in headers}:
                headers["Content-Type"] = "application/json; charset=utf-8"
        else:
            data_bytes = None
    else:
        data_bytes = None  # Unsupported methods → raw url

    req = _urllib_request.Request(
        url,
        data=data_bytes,
        headers=headers,
        method=request.method,
    )

    try:
        with _urllib_request.urlopen(req, timeout=timeout) as resp:
            final_url: str = resp.geturl() or url
            status: int = resp.getcode()
            resp_headers: Dict[str, str] = dict(resp.headers.items())
            body: bytes = resp.read()
            return status, resp_headers, body, final_url
    except _urllib_error.HTTPError as exc:
        final_url = exc.geturl() or url
        status = exc.getcode()
        resp_headers = dict(exc.headers.items()) if exc.headers else {}
        body = exc.read() if exc.fp else b""
        return status, resp_headers, body, final_url

    # All other exceptions pass through to caller (no silent swallowing)


# ── Validation helpers (no import-time side effects) ─────────────────────────


def _validate_finite_positive_int(value: int, name: str, *, at_least: int = 1) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not _math.isfinite(float(value)):
        raise ValueError(f"{name} must be finite, got {value}")
    if value < at_least:
        raise ValueError(f"{name} must be >= {at_least}, got {value}")


def _validate_finite_non_negative(value: float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number, got {value!r}")
    if not _math.isfinite(value):
        raise ValueError(f"{name} must be finite, got {value}")
    if value < 0:
        raise ValueError(f"{name} must be >= 0, got {value}")


def _validate_finite_positive(value: float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number, got {value!r}")
    if not _math.isfinite(value):
        raise ValueError(f"{name} must be finite, got {value}")
    if value <= 0:
        raise ValueError(f"{name} must be > 0, got {value}")


# ── Retry-After parsing ──────────────────────────────────────────────────────


def _parse_retry_after(value: Optional[str], now_dt: datetime) -> Optional[float]:
    """Parse Retry-After header.  Returns seconds (float) or None.

    - Non-negative integer seconds → int
    - RFC 7231 HTTP-date → (target - now).total_seconds(), clamped to ≥ 0
    - Past date → 0.0
    - Invalid / negative / unparseable → None (fallback to exponential)
    """
    if not value or not value.strip():
        return None
    value = value.strip()
    # Try integer seconds first
    try:
        seconds = int(value)
        if seconds >= 0:
            return float(seconds)
        return None  # negative → fallback
    except (ValueError, TypeError):
        pass
    # Try HTTP-date
    try:
        parsed = _email_utils.parsedate_to_datetime(value)
        if parsed is None:
            return None
        delta = (parsed - now_dt).total_seconds()
        return max(0.0, delta)
    except (ValueError, TypeError, OverflowError):
        return None


# ── Deep freeze for headers ──────────────────────────────────────────────────


def _deep_freeze_headers(headers: Mapping[str, str]) -> Mapping[str, str]:
    """Defensive copy into an immutable dict-like for TransportResponse."""
    from types import MappingProxyType
    return MappingProxyType({str(k): str(v) for k, v in dict(headers).items()})


# ── Core: bounded retry fetch_raw ────────────────────────────────────────────


def fetch_raw(
    request: AdapterRequest,
    *,
    policy: Optional[RetryPolicy] = None,
    executor: Optional[FetchExecutor] = None,
    sleep: Callable[[float], None] | None = None,
    now: Callable[[], datetime] | None = None,
) -> TransportResponse:
    """Execute an HTTP request with finite retry and exponential backoff.

    - Never exceeds policy.max_attempts total calls.
    - Retries only on: timeout/transport exceptions, and HTTP 408/425/429/500/502/503/504.
    - HTTP 429: prioritises Retry-After (seconds or HTTP-date), fallback to exponential.
    - Retry-After is clamped by max_backoff; past dates → 0s.
    - 4xx non-retryable → single attempt, no retry.
    - Last failure → raises TransportError (never returns a nil sentinel).

    sleep and now are injectable for deterministic testing. Default executor
    makes real HTTP calls via urllib.

    Raises TransportError on terminal failure (max attempts exhausted or
    non-retryable error).
    """
    if policy is None:
        policy = RetryPolicy()
    if executor is None:
        executor = default_executor
    if sleep is None:
        import time as _time
        sleep = _time.sleep
    if now is None:
        now = lambda: datetime.now(timezone.utc)

    source_id: str = request.source_id
    stage: str = request.stage
    page: int = request.page

    last_exception: Optional[Exception] = None
    last_status: Optional[int] = None
    attempts_made: int = 0

    for attempt in range(1, policy.max_attempts + 1):
        attempts_made = attempt
        try:
            status, resp_headers, body, final_url = executor(request, policy.timeout)
        except Exception as exc:
            last_exception = exc
            last_status = None
            # Transport exceptions (timeout, connection error) are retryable
            if attempt < policy.max_attempts:
                delay = _compute_backoff_seconds(attempt - 1, policy, None, None)
                if delay > 0:
                    sleep(delay)
                continue
            # Last attempt exhausted
            raise _build_terminal_error(source_id, stage, page, policy, exc, None)

        # Executor returned successfully — check HTTP status
        last_exception = None
        last_status = status

        if status < 400:
            # Success → return immediately
            return TransportResponse(
                status=status,
                headers=resp_headers,
                body=body,
                final_url=final_url,
            )

        if status not in _RETRYABLE_STATUSES:
            # Non-retryable 4xx → fail immediately
            raise TransportError(
                f"HTTP {status} for source '{source_id}' at stage '{stage}' (page {page})",
                source_id=source_id,
                stage=stage,
                exc=None,
            )

        # Retryable status
        if attempt >= policy.max_attempts:
            # Last attempt exhausted
            raise _build_terminal_error(source_id, stage, page, policy, None, status)

        # Compute delay: 429 with Retry-After takes priority
        retry_after: Optional[str] = None
        current_now: Optional[datetime] = None
        if status == 429:
            try:
                retry_after = resp_headers.get("Retry-After", resp_headers.get("retry-after"))
            except Exception:
                retry_after = None
            if retry_after is not None:
                current_now = now()

        delay = _compute_backoff_seconds(attempt - 1, policy, retry_after, current_now)
        if delay > 0:
            sleep(delay)

    # Unreachable — all paths above either return, continue to retry, or raise
    raise _build_terminal_error(source_id, stage, page, policy, last_exception, last_status)


# ── Backoff computation ──────────────────────────────────────────────────────


def _compute_backoff_seconds(
    retry_index: int,
    policy: RetryPolicy,
    retry_after_value: Optional[str],
    now_dt: Optional[datetime],
) -> float:
    """Determine delay before next retry.

    Priority: Retry-After (parsed + clamped) → exponential backoff (clamped).

    retry_index is 0-based (0 = after 1st failure, 1 = after 2nd, ...).
    delay is clamped to [0, max_backoff].
    """
    # Try Retry-After first
    if retry_after_value is not None and now_dt is not None:
        parsed = _parse_retry_after(retry_after_value, now_dt)
        if parsed is not None:
            return min(parsed, policy.max_backoff)

    # Exponential backoff: base * 2^retry_index
    raw: float = policy.base_backoff
    for _ in range(retry_index):
        raw *= 2.0
    return min(raw, policy.max_backoff)


# ── Terminal error construction ──────────────────────────────────────────────


def _build_terminal_error(
    source_id: str,
    stage: str,
    page: int,
    policy: RetryPolicy,
    exc: Optional[Exception],
    last_status: Optional[int],
) -> TransportError:
    """Build a safe TransportError — never includes secrets/body/query in message."""
    status_info = f", last_status={last_status}" if last_status is not None else ""
    transport_err = TransportError(
        f"Request failed for source '{source_id}' at stage '{stage}' (page {page}) "
        f"after {policy.max_attempts} attempt(s){status_info}: {type(exc).__name__}",
        source_id=source_id,
        stage=stage,
        exc=exc,
    )
    return transport_err


# ── Convenience: fetch (JSON/HTML aware, AdapterTransport-compatible) ─────────


def fetch(
    request: AdapterRequest,
    *,
    policy: Optional[RetryPolicy] = None,
    executor: Optional[FetchExecutor] = None,
    sleep: Callable[[float], None] | None = None,
    now: Callable[[], datetime] | None = None,
) -> object:
    """Fetch and return a parsed JSON object (dict/list) or HTML string.

    - JSON responses (Content-Type containing 'json') → parsed dict/list.
    - HTML/text responses → str decoded as UTF-8.
    - Format errors → raised immediately; no retry.
    - Compatible with AdapterTransport.fetch() Protocol signature.

    Raises TransportError on failure (parsing, connectivity, retries exhausted).
    """
    response = fetch_raw(request, policy=policy, executor=executor, sleep=sleep, now=now)
    content_type: str = str(response.headers.get("Content-Type", response.headers.get("content-type", "")))

    if "json" in content_type.lower():
        try:
            return _json.loads(response.body.decode("utf-8"))
        except (_json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise TransportError(
                f"Failed to parse JSON response for source '{request.source_id}' at stage '{request.stage}'",
                source_id=request.source_id,
                stage=request.stage,
                exc=exc,
            ) from exc
    else:
        try:
            return response.body.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise TransportError(
                f"Failed to decode text response for source '{request.source_id}' at stage '{request.stage}'",
                source_id=request.source_id,
                stage=request.stage,
                exc=exc,
            ) from exc
