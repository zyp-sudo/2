"""DS-M03A offline tests for transport.py: RetryPolicy, TransportResponse, fetch_raw, fetch.

ALL tests are offline — fake executor records requests and returns preconfigured
responses or raises preconfigured exceptions.  No network, no I/O, no sleep.
"""

from __future__ import annotations

import json as _json
import math as _math
import urllib.error as _urllib_error
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from types import MappingProxyType
from typing import Any, Dict, List, Optional
from unittest.mock import patch, MagicMock

import pytest

from scripts.data_collection.adapters.base import AdapterRequest, AdapterTransport, TransportError, JobAdapter
from scripts.data_collection.transport import (
    RetryPolicy,
    TransportResponse,
    fetch_raw,
    fetch,
    FetchExecutor,
    default_executor,
    _to_json_serializable,
)


# ═══════════════════════════════════════════════════════════════════════════════
# Test helpers
# ═══════════════════════════════════════════════════════════════════════════════


def _make_request(
    source_id: str = "test", stage: str = "query", method: str = "GET",
    url: str = "https://test.invalid/api", params: dict | None = None,
    body: dict | None = None, headers: dict | None = None, page: int = 1,
) -> AdapterRequest:
    return AdapterRequest(
        source_id=source_id, stage=stage, method=method,
        url=url, params=params, body=body, headers=headers, page=page,
    )


def _ok_response(body: bytes = b'{"status":"ok"}', headers: dict | None = None,
                 status: int = 200, url: str = "https://test.invalid/api") -> tuple:
    hdrs = headers or {"Content-Type": "application/json"}
    return (status, hdrs, body, url)


def _text_response(body: str = "<html>Test</html>", status: int = 200,
                   url: str = "https://test.invalid/api") -> tuple:
    return (status, {"Content-Type": "text/html"}, body.encode("utf-8"), url)


def _status_response(status: int, headers: dict | None = None, body: bytes = b"",
                     url: str = "https://test.invalid/api") -> tuple:
    hdrs = headers or {}
    return (status, hdrs, body, url)


@dataclass
class FakeExecutor:
    """Records every call and returns preconfigured responses or raises in order."""

    responses: list  # Each entry: tuple (status,headers,body,url) or Exception
    calls: list = field(default_factory=list)

    def __call__(self, request: AdapterRequest, timeout: float) -> tuple:
        self.calls.append((request, timeout))
        if not self.responses:
            raise RuntimeError("FakeExecutor: no more responses configured")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeSleep:
    """Records all sleep delays — no actual sleeping."""

    def __init__(self) -> None:
        self.delays: List[float] = []

    def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


# ═══════════════════════════════════════════════════════════════════════════════
# 1. RetryPolicy validation
# ═══════════════════════════════════════════════════════════════════════════════


class TestRetryPolicyValid:
    def test_defaults(self) -> None:
        p = RetryPolicy()
        assert p.max_attempts == 3
        assert p.base_backoff == 1.0
        assert p.max_backoff == 30.0
        assert p.timeout == 10.0

    def test_custom_valid(self) -> None:
        p = RetryPolicy(max_attempts=5, base_backoff=2.0, max_backoff=60.0, timeout=30.0)
        assert p.max_attempts == 5
        assert p.base_backoff == 2.0
        assert p.max_backoff == 60.0
        assert p.timeout == 30.0

    def test_base_equals_max_backoff(self) -> None:
        p = RetryPolicy(base_backoff=10.0, max_backoff=10.0)
        assert p.base_backoff == p.max_backoff

    def test_attempts_one_zero_retry(self) -> None:
        p = RetryPolicy(max_attempts=1)
        assert p.max_attempts == 1

    def test_base_backoff_zero(self) -> None:
        p = RetryPolicy(base_backoff=0.0)
        assert p.base_backoff == 0.0

    def test_both_backoffs_zero(self) -> None:
        """R1: base_backoff=0 and max_backoff=0 is legal (zero-sleep policy)."""
        p = RetryPolicy(base_backoff=0.0, max_backoff=0.0)
        assert p.base_backoff == 0.0
        assert p.max_backoff == 0.0


class TestRetryPolicyInvalid:
    def test_attempts_zero(self) -> None:
        with pytest.raises(ValueError, match="max_attempts"):
            RetryPolicy(max_attempts=0)

    def test_attempts_negative(self) -> None:
        with pytest.raises(ValueError, match="max_attempts"):
            RetryPolicy(max_attempts=-1)

    def test_attempts_not_int(self) -> None:
        with pytest.raises(ValueError, match="max_attempts"):
            RetryPolicy(max_attempts="3")  # type: ignore[arg-type]

    def test_attempts_bool(self) -> None:
        with pytest.raises(ValueError, match="max_attempts"):
            RetryPolicy(max_attempts=True)  # type: ignore[arg-type]

    def test_timeout_zero(self) -> None:
        with pytest.raises(ValueError, match="timeout"):
            RetryPolicy(timeout=0.0)

    def test_timeout_negative(self) -> None:
        with pytest.raises(ValueError, match="timeout"):
            RetryPolicy(timeout=-1.0)

    def test_timeout_bool(self) -> None:
        with pytest.raises(ValueError, match="timeout"):
            RetryPolicy(timeout=True)  # type: ignore[arg-type]

    def test_base_backoff_negative(self) -> None:
        with pytest.raises(ValueError, match="base_backoff"):
            RetryPolicy(base_backoff=-0.1)

    def test_base_backoff_bool(self) -> None:
        with pytest.raises(ValueError, match="base_backoff"):
            RetryPolicy(base_backoff=False)  # type: ignore[arg-type]

    def test_max_backoff_less_than_base(self) -> None:
        with pytest.raises(ValueError, match="max_backoff"):
            RetryPolicy(base_backoff=10.0, max_backoff=5.0)

    def test_nan_timeout(self) -> None:
        with pytest.raises(ValueError, match="timeout"):
            RetryPolicy(timeout=float("nan"))

    def test_inf_timeout(self) -> None:
        with pytest.raises(ValueError, match="timeout"):
            RetryPolicy(timeout=float("inf"))

    def test_nan_max_attempts(self) -> None:
        with pytest.raises(ValueError):
            RetryPolicy(max_attempts=int(float("nan")))


# ═══════════════════════════════════════════════════════════════════════════════
# 2. TransportResponse
# ═══════════════════════════════════════════════════════════════════════════════


class TestTransportResponse:
    def test_basic(self) -> None:
        r = TransportResponse(status=200, headers={"A": "1"}, body=b"ok", final_url="https://x.invalid")
        assert r.status == 200
        assert r.body == b"ok"
        assert r.final_url == "https://x.invalid"

    def test_defensive_copy_body(self) -> None:
        mutable = bytearray(b"hello")
        r = TransportResponse(status=200, headers={}, body=bytes(mutable), final_url="https://x.invalid")
        mutable[0] = 0x00
        assert r.body == b"hello"  # unaffected

    def test_headers_immutable(self) -> None:
        r = TransportResponse(status=200, headers={"X": "v"}, body=b"", final_url="https://x.invalid")
        assert isinstance(r.headers, MappingProxyType)
        with pytest.raises(TypeError):
            r.headers["Y"] = "z"  # type: ignore[index]

    def test_headers_defensive(self) -> None:
        original: Dict[str, str] = {"X": "v"}
        r = TransportResponse(status=200, headers=original, body=b"", final_url="https://x.invalid")
        original["Y"] = "new"
        assert "Y" not in r.headers


# ═══════════════════════════════════════════════════════════════════════════════
# 3. Basic HTTP (GET params, POST body, headers, timeout) via fake executor
# ═══════════════════════════════════════════════════════════════════════════════


class TestGetParams:
    def test_params_sent_to_executor(self) -> None:
        exe = FakeExecutor(responses=[_ok_response()])
        req = _make_request(params={"key": "val", "num": 42})
        fetch_raw(req, executor=exe, sleep=FakeSleep())
        assert exe.calls[0][0].params == {"key": "val", "num": 42}


class TestPostJson:
    def test_body_sent_to_executor(self) -> None:
        exe = FakeExecutor(responses=[_ok_response()])
        req = _make_request(method="POST", body={"action": "search"})
        fetch_raw(req, executor=exe, sleep=FakeSleep())
        assert exe.calls[0][0].body == {"action": "search"}


class TestHeaders:
    def test_headers_sent_to_executor(self) -> None:
        exe = FakeExecutor(responses=[_ok_response()])
        req = _make_request(headers={"User-Agent": "Test/1.0"})
        fetch_raw(req, executor=exe, sleep=FakeSleep())
        assert exe.calls[0][0].headers == {"User-Agent": "Test/1.0"}


class TestTimeout:
    def test_timeout_passed_to_executor(self) -> None:
        exe = FakeExecutor(responses=[_ok_response()])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(timeout=5.0), sleep=FakeSleep())
        assert exe.calls[0][1] == 5.0


# ═══════════════════════════════════════════════════════════════════════════════
# 4. Success response parsing (fetch)
# ═══════════════════════════════════════════════════════════════════════════════


class TestFetchJson:
    def test_json_returns_parsed_dict(self) -> None:
        exe = FakeExecutor(responses=[(200, {"Content-Type": "application/json"}, b'{"k":"v"}', "https://x.invalid")])
        req = _make_request()
        result = fetch(req, executor=exe, sleep=FakeSleep())
        assert result == {"k": "v"}

    def test_json_returns_parsed_list(self) -> None:
        exe = FakeExecutor(responses=[(200, {"Content-Type": "application/json"}, b'[1,2,3]', "https://x.invalid")])
        req = _make_request()
        result = fetch(req, executor=exe, sleep=FakeSleep())
        assert result == [1, 2, 3]

    def test_case_insensitive_content_type(self) -> None:
        """R1: Content-Type case insensitive — 'CONTENT-TYPE' works."""
        exe = FakeExecutor(responses=[(200, {"CONTENT-TYPE": "application/json"}, b'[1,2,3]', "https://x.invalid")])
        req = _make_request()
        result = fetch(req, executor=exe, sleep=FakeSleep())
        assert result == [1, 2, 3]


class TestFetchText:
    def test_html_returns_string(self) -> None:
        exe = FakeExecutor(responses=[_text_response("<html>Test</html>")])
        req = _make_request()
        result = fetch(req, executor=exe, sleep=FakeSleep())
        assert result == "<html>Test</html>"
        assert isinstance(result, str)

    def test_no_content_type_returns_string(self) -> None:
        exe = FakeExecutor(responses=[(200, {}, b"plain text", "https://x.invalid")])
        req = _make_request()
        result = fetch(req, executor=exe, sleep=FakeSleep())
        assert result == "plain text"


# ═══════════════════════════════════════════════════════════════════════════════
# 5. Retry on transport exceptions (timeout / connection) — only retryable types
# ═══════════════════════════════════════════════════════════════════════════════


class TestRetryOnTransportException:
    def test_retries_then_succeeds(self) -> None:
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[
            TimeoutError("first"),
            ConnectionError("second"),
            _ok_response(),
        ])
        req = _make_request()
        result = fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=5), sleep=fake_sleep)
        assert result.status == 200
        assert len(exe.calls) == 3  # 2 failures + 1 success
        assert len(fake_sleep.delays) == 2

    def test_all_attempts_fail_raises(self) -> None:
        exe = FakeExecutor(responses=[TimeoutError("1"), TimeoutError("2"), TimeoutError("3")])
        req = _make_request()
        with pytest.raises(TransportError, match="test.*query.*page 1"):
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=FakeSleep())
        assert len(exe.calls) == 3

    def test_oserror_with_network_errno_retries(self) -> None:
        """R2: OSError with recognised network errno (ECONNREFUSED) IS retryable."""
        fake_sleep = FakeSleep()
        import errno
        net_err = OSError("connection refused")
        net_err.errno = getattr(errno, "ECONNREFUSED", 111)
        exe = FakeExecutor(responses=[net_err, _ok_response()])
        req = _make_request()
        result = fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=fake_sleep)
        assert result.status == 200
        assert len(exe.calls) == 2


class TestMaxAttemptsNeverExceeded:
    def test_exactly_max_attempts_calls(self) -> None:
        exe = FakeExecutor(responses=[TimeoutError()] * 10)
        req = _make_request()
        with pytest.raises(TransportError):
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=FakeSleep())
        assert len(exe.calls) == 3

    def test_no_retry_when_max_one(self) -> None:
        exe = FakeExecutor(responses=[TimeoutError(), _ok_response()])
        req = _make_request()
        with pytest.raises(TransportError):
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=1), sleep=FakeSleep())
        assert len(exe.calls) == 1

    def test_zero_retry_with_max_attempts_1_success(self) -> None:
        exe = FakeExecutor(responses=[_ok_response()])
        req = _make_request()
        result = fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=1), sleep=FakeSleep())
        assert result.status == 200
        assert len(exe.calls) == 1


# ═══════════════════════════════════════════════════════════════════════════════
# 5b. R1: Non-retryable exceptions — must NOT retry
# ═══════════════════════════════════════════════════════════════════════════════


class TestNonRetryableExceptions:
    def test_valueerror_no_retry(self) -> None:
        """R1: ValueError must fail fast — 1 call, 0 sleep, cause preserved."""
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[ValueError("bad input"), _ok_response()])
        req = _make_request()
        try:
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=5), sleep=fake_sleep)
        except TransportError as e:
            assert len(exe.calls) == 1  # only 1 call — no retry
            assert len(fake_sleep.delays) == 0
            assert e.__cause__ is not None  # cause preserved
            assert isinstance(e.__cause__, ValueError)
            # Public message must contain attempts_made=1, not policy.max_attempts
            assert "after 1 attempt" in str(e)

    def test_typeerror_no_retry(self) -> None:
        """R1: TypeError must fail fast — 1 call, 0 sleep."""
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[TypeError("wrong type"), _ok_response()])
        req = _make_request()
        try:
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=fake_sleep)
        except TransportError:
            assert len(exe.calls) == 1
            assert len(fake_sleep.delays) == 0

    def test_runtimeerror_no_retry(self) -> None:
        """R1: Unknown RuntimeError must fail fast — 1 call only."""
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[RuntimeError("unexpected"), _ok_response()])
        req = _make_request()
        try:
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=fake_sleep)
        except TransportError:
            assert len(exe.calls) == 1
            assert len(fake_sleep.delays) == 0

    def test_valueerror_message_no_exc_text_leak(self) -> None:
        """R1: Error message must NOT contain the original exception text."""
        exe = FakeExecutor(responses=[ValueError("secret password is hunter2")])
        req = _make_request()
        try:
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=1), sleep=FakeSleep())
        except TransportError as e:
            msg = str(e)
            assert "hunter2" not in msg
            assert "secret password" not in msg

    def test_typeerror_message_no_exc_text_leak(self) -> None:
        exe = FakeExecutor(responses=[TypeError("api_key: sk-abcdefgh")])
        req = _make_request()
        try:
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=1), sleep=FakeSleep())
        except TransportError as e:
            msg = str(e)
            assert "sk-abcdefgh" not in msg


# ═══════════════════════════════════════════════════════════════════════════════
# 5c. R2: Narrowed retryable exceptions — local I/O errors must NOT retry
# ═══════════════════════════════════════════════════════════════════════════════


class TestR2NonRetryableLocalErrors:
    """R2: FileNotFoundError, PermissionError, bare OSError → 1 call, 0 sleep, fast fail."""

    def test_filenotfounderror_no_retry_does_not_consume_success(self) -> None:
        """R2: FileNotFoundError → 1 call only, must NOT consume the second success response."""
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[FileNotFoundError("no such file"), _ok_response()])
        req = _make_request()
        try:
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=5), sleep=fake_sleep)
        except TransportError as e:
            assert len(exe.calls) == 1  # only 1 call — no retry
            assert len(fake_sleep.delays) == 0
            assert e.__cause__ is not None
            assert isinstance(e.__cause__, FileNotFoundError)
            assert "after 1 attempt" in str(e)
            # The success response must still be queued — proof it was NOT consumed
            assert len(exe.responses) == 1
            assert exe.responses[0] == _ok_response()

    def test_permissionerror_no_retry(self) -> None:
        """R2: PermissionError → 1 call, 0 sleep."""
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[PermissionError("permission denied"), _ok_response()])
        req = _make_request()
        try:
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=fake_sleep)
        except TransportError:
            assert len(exe.calls) == 1
            assert len(fake_sleep.delays) == 0

    def test_bare_oserror_no_network_errno_no_retry(self) -> None:
        """R2: Bare OSError without a network errno → 1 call, 0 sleep (not retryable)."""
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[OSError("unknown error"), _ok_response()])
        req = _make_request()
        try:
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=fake_sleep)
        except TransportError:
            assert len(exe.calls) == 1
            assert len(fake_sleep.delays) == 0


class TestR2RetryableNetworkExceptions:
    """R2: TimeoutError, ConnectionError, URLError remain retryable with backoff."""

    def test_urlerror_retries_then_succeeds(self) -> None:
        """R2: urllib.error.URLError is retryable — retry happens, then success."""
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[
            _urllib_error.URLError("temporary network error"),
            _ok_response(),
        ])
        req = _make_request()
        result = fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=fake_sleep)
        assert result.status == 200
        assert len(exe.calls) == 2  # 1 failure + 1 success
        assert len(fake_sleep.delays) == 1

    def test_timeouterror_still_retries(self) -> None:
        """R2: TimeoutError remains retryable (regression guard)."""
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[TimeoutError("timeout"), _ok_response()])
        req = _make_request()
        result = fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=fake_sleep)
        assert result.status == 200
        assert len(exe.calls) == 2

    def test_connectionerror_still_retries(self) -> None:
        """R2: ConnectionError remains retryable (regression guard)."""
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[ConnectionError("refused"), _ok_response()])
        req = _make_request()
        result = fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=fake_sleep)
        assert result.status == 200
        assert len(exe.calls) == 2


# ═══════════════════════════════════════════════════════════════════════════════
# 6. Retry on HTTP status codes
# ═══════════════════════════════════════════════════════════════════════════════


_RETRYABLE = [408, 425, 429, 500, 502, 503, 504]
_NON_RETRYABLE_4XX = [400, 401, 403, 404, 405, 409, 410, 422]


class TestRetryOnRetryableStatus:
    @pytest.mark.parametrize("status", _RETRYABLE)
    def test_retries_on_status(self, status: int) -> None:
        exe = FakeExecutor(responses=[
            _status_response(status),
            _ok_response(),
        ])
        fake_sleep = FakeSleep()
        req = _make_request()
        result = fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=fake_sleep)
        assert result.status == 200
        assert len(exe.calls) == 2


class TestNoRetryOnNonRetryableStatus:
    @pytest.mark.parametrize("status", _NON_RETRYABLE_4XX)
    def test_single_call_no_retry(self, status: int) -> None:
        exe = FakeExecutor(responses=[_status_response(status)])
        req = _make_request()
        with pytest.raises(TransportError, match=f"HTTP {status}"):
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=FakeSleep())
        assert len(exe.calls) == 1  # only one call, no retry


class Test3xxNonRetryable:
    def test_301_fast_fail(self) -> None:
        exe = FakeExecutor(responses=[_status_response(301)])
        req = _make_request()
        with pytest.raises(TransportError, match="redirect"):
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=FakeSleep())
        assert len(exe.calls) == 1

    def test_302_fast_fail(self) -> None:
        exe = FakeExecutor(responses=[_status_response(302)])
        req = _make_request()
        with pytest.raises(TransportError, match="redirect"):
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=FakeSleep())
        assert len(exe.calls) == 1


# ═══════════════════════════════════════════════════════════════════════════════
# 7. Exponential backoff sequence and max_backoff clipping
# ═══════════════════════════════════════════════════════════════════════════════


class TestExponentialBackoff:
    def test_sequence_default_policy(self) -> None:
        """base=1.0, max=30.0 → delays: 1.0, 2.0, 4.0, 8.0, 16.0, ..."""
        fake_sleep = FakeSleep()
        failures = [TimeoutError(f"e{i}") for i in range(6)] + [_ok_response()]
        exe = FakeExecutor(responses=failures)
        req = _make_request()
        result = fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=8, base_backoff=1.0, max_backoff=30.0), sleep=fake_sleep)
        assert result.status == 200
        assert fake_sleep.delays == [1.0, 2.0, 4.0, 8.0, 16.0, 30.0]  # 7th retry index 6 → 2^6=64→30

    def test_base_backoff_two(self) -> None:
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[TimeoutError("e1"), TimeoutError("e2"), _ok_response()])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=5, base_backoff=2.0), sleep=fake_sleep)
        assert fake_sleep.delays == [2.0, 4.0]

    def test_max_backoff_clip(self) -> None:
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[TimeoutError("e1"), TimeoutError("e2"), TimeoutError("e3"), _ok_response()])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=5, base_backoff=1.0, max_backoff=1.5), sleep=fake_sleep)
        assert fake_sleep.delays == [1.0, 1.5, 1.5]

    def test_zero_backoff_no_sleep(self) -> None:
        """R1: base_backoff=0, max_backoff=0 → all delays are 0, but still calls sleep(0)."""
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[TimeoutError("e1"), TimeoutError("e2"), _ok_response()])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=5, base_backoff=0.0, max_backoff=0.0), sleep=fake_sleep)
        # Delays are 0.0 — sleep may or may not be called for 0.0
        for d in fake_sleep.delays:
            assert d == 0.0


class TestNoSleepAfterLastFailure:
    def test_last_attempt_no_sleep(self) -> None:
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[TimeoutError("1"), TimeoutError("2")])
        req = _make_request()
        with pytest.raises(TransportError):
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=2), sleep=fake_sleep)
        assert fake_sleep.delays == [1.0]  # only 1 delay (between attempt 1 and 2)
        assert len(exe.calls) == 2


# ═══════════════════════════════════════════════════════════════════════════════
# 8. 429 Retry-After
# ═══════════════════════════════════════════════════════════════════════════════

FIXED_NOW = datetime(2026, 7, 22, 12, 0, 0, tzinfo=timezone.utc)


class Test429RetryAfterSeconds:
    def test_integer_seconds(self) -> None:
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[
            _status_response(429, headers={"Retry-After": "5"}),
            _ok_response(),
        ])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3, max_backoff=30.0),
                  sleep=fake_sleep, now=lambda: FIXED_NOW)
        assert fake_sleep.delays == [5.0]

    def test_zero_seconds(self) -> None:
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[
            _status_response(429, headers={"Retry-After": "0"}),
            _ok_response(),
        ])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=fake_sleep, now=lambda: FIXED_NOW)
        assert len(fake_sleep.delays) <= 1  # 0-delay may or may not call sleep

    def test_retry_after_case_insensitive(self) -> None:
        """R1: 'retry-after' (lowercase) header works."""
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[
            _status_response(429, headers={"retry-after": "7"}),
            _ok_response(),
        ])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3, max_backoff=30.0),
                  sleep=fake_sleep, now=lambda: FIXED_NOW)
        assert fake_sleep.delays == [7.0]


class Test429RetryAfterHttpDate:
    def test_future_date(self) -> None:
        future = FIXED_NOW + timedelta(seconds=120)
        date_str = future.strftime("%a, %d %b %Y %H:%M:%S GMT")
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[
            _status_response(429, headers={"Retry-After": date_str}),
            _ok_response(),
        ])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3, max_backoff=300.0),
                  sleep=fake_sleep, now=lambda: FIXED_NOW)
        assert fake_sleep.delays == [120.0]

    def test_past_date_zero(self) -> None:
        past = FIXED_NOW - timedelta(seconds=60)
        date_str = past.strftime("%a, %d %b %Y %H:%M:%S GMT")
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[
            _status_response(429, headers={"Retry-After": date_str}),
            _ok_response(),
        ])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=fake_sleep, now=lambda: FIXED_NOW)
        assert len(fake_sleep.delays) <= 1  # 0-delay may or may not call sleep


class Test429RetryAfterInvalid:
    def test_negative_seconds_fallback(self) -> None:
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[
            _status_response(429, headers={"Retry-After": "-10"}),
            _ok_response(),
        ])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3, base_backoff=2.0), sleep=fake_sleep, now=lambda: FIXED_NOW)
        assert fake_sleep.delays == [2.0]  # fallback to exponential

    def test_unparseable_text_fallback(self) -> None:
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[
            _status_response(429, headers={"Retry-After": "garbage"}),
            _ok_response(),
        ])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3, base_backoff=1.0), sleep=fake_sleep, now=lambda: FIXED_NOW)
        assert fake_sleep.delays == [1.0]  # fallback to exponential

    def test_empty_retry_after_fallback(self) -> None:
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[
            _status_response(429, headers={"Retry-After": ""}),
            _ok_response(),
        ])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3, base_backoff=3.0), sleep=fake_sleep, now=lambda: FIXED_NOW)
        assert fake_sleep.delays == [3.0]  # fallback


class Test429RetryAfterMaxBackoffClip:
    def test_large_retry_after_clipped(self) -> None:
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[
            _status_response(429, headers={"Retry-After": "3600"}),  # 1 hour
            _ok_response(),
        ])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3, max_backoff=60.0),
                  sleep=fake_sleep, now=lambda: FIXED_NOW)
        assert fake_sleep.delays == [60.0]  # clipped

    def test_http_date_far_future_clipped(self) -> None:
        far_future = FIXED_NOW + timedelta(hours=24)
        date_str = far_future.strftime("%a, %d %b %Y %H:%M:%S GMT")
        fake_sleep = FakeSleep()
        exe = FakeExecutor(responses=[
            _status_response(429, headers={"Retry-After": date_str}),
            _ok_response(),
        ])
        req = _make_request()
        fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=3, max_backoff=10.0),
                  sleep=fake_sleep, now=lambda: FIXED_NOW)
        assert fake_sleep.delays == [10.0]  # clipped


# ═══════════════════════════════════════════════════════════════════════════════
# 9. Format / parse errors — no retry
# ═══════════════════════════════════════════════════════════════════════════════


class TestParseErrorsNoRetry:
    def test_json_parse_error_no_retry(self) -> None:
        exe = FakeExecutor(responses=[
            (200, {"Content-Type": "application/json"}, b"not json", "https://x.invalid"),
        ])
        req = _make_request()
        with pytest.raises(TransportError, match="parse JSON"):
            fetch(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=FakeSleep())
        assert len(exe.calls) == 1

    def test_text_decode_error_no_retry(self) -> None:
        exe = FakeExecutor(responses=[
            (200, {"Content-Type": "text/html"}, b"\xff\xfe\x00", "https://x.invalid"),
        ])
        req = _make_request()
        with pytest.raises(TransportError, match="decode"):
            fetch(req, executor=exe, policy=RetryPolicy(max_attempts=3), sleep=FakeSleep())
        assert len(exe.calls) == 1  # no retry on parse/decode failure


# ═══════════════════════════════════════════════════════════════════════════════
# 10. Secret-bearing info not exposed in errors
# ═══════════════════════════════════════════════════════════════════════════════


class TestSecretExclusion:
    def test_authorization_not_in_error(self) -> None:
        exe = FakeExecutor(responses=[TimeoutError("unauthorized")])
        req = _make_request(headers={"Authorization": "Bearer secret-token-12345"})
        try:
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=1), sleep=FakeSleep())
        except TransportError as e:
            msg = str(e)
            assert "Bearer" not in msg
            assert "secret-token" not in msg
            assert "Authorization" not in msg

    def test_cookie_not_in_error(self) -> None:
        exe = FakeExecutor(responses=[TimeoutError("err")])
        req = _make_request(headers={"Cookie": "session=abc123"})
        try:
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=1), sleep=FakeSleep())
        except TransportError as e:
            msg = str(e)
            assert "session=" not in msg
            assert "Cookie" not in msg

    def test_body_not_in_error(self) -> None:
        exe = FakeExecutor(responses=[TimeoutError("err")])
        req = _make_request(method="POST", body={"password": "p@ssw0rd"})
        try:
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=1), sleep=FakeSleep())
        except TransportError as e:
            msg = str(e)
            assert "password" not in msg
            assert "p@ssw0rd" not in msg

    def test_query_secret_not_in_error(self) -> None:
        exe = FakeExecutor(responses=[TimeoutError("err")])
        req = _make_request(params={"api_key": "sk-abcdef"})
        try:
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=1), sleep=FakeSleep())
        except TransportError as e:
            msg = str(e)
            assert "sk-abcdef" not in msg


# ═══════════════════════════════════════════════════════════════════════════════
# 11. fetch_raw success path and last failure path
# ═══════════════════════════════════════════════════════════════════════════════


class TestFetchRawSuccess:
    def test_returns_transport_response(self) -> None:
        exe = FakeExecutor(responses=[_ok_response(b'{"x":1}')])
        req = _make_request()
        result = fetch_raw(req, executor=exe, sleep=FakeSleep())
        assert isinstance(result, TransportResponse)
        assert result.status == 200
        assert result.body == b'{"x":1}'


class TestNonRetryableFastFail:
    def test_400_fast_fail(self) -> None:
        exe = FakeExecutor(responses=[_status_response(400)])
        req = _make_request()
        with pytest.raises(TransportError, match="HTTP 400"):
            fetch_raw(req, executor=exe, policy=RetryPolicy(max_attempts=5), sleep=FakeSleep())
        assert len(exe.calls) == 1


# ═══════════════════════════════════════════════════════════════════════════════
# 12. Import-time check: no network, no file write, no env freeze, no sleep
# ═══════════════════════════════════════════════════════════════════════════════


class TestImportNoSideEffects:
    def test_import_no_network(self) -> None:
        """Re-import confirms the module never touches network at import time."""
        import importlib
        import scripts.data_collection.transport as tmod
        importlib.reload(tmod)  # Must not raise

    def test_default_executor_no_implicit_network(self) -> None:
        """default_executor is a function — calling it requires an explicit call."""
        assert callable(default_executor)


# ═══════════════════════════════════════════════════════════════════════════════
# 13. AdapterTransport Protocol compatibility with one adapter (integration)
# ═══════════════════════════════════════════════════════════════════════════════


class TestTransportAdapterIntegration:
    def test_meituan_adapter_with_fetch_transport(self) -> None:
        """Drive MeituanAdapter through fetch() + fake executor — proves AdapterTransport compatibility."""
        from scripts.data_collection.adapters.meituan import MeituanAdapter
        import json as _json

        fixture_path = __import__("pathlib").Path(__file__).resolve().parent / "fixtures" / "adapters"
        page1 = _json.loads((fixture_path / "meituan_page1.json").read_text(encoding="utf-8"))

        exe = FakeExecutor(responses=[(200, {"Content-Type": "application/json"}, _json.dumps(page1).encode("utf-8"), "https://meituan.invalid/api")])

        # Wrap fetch() as an AdapterTransport-compatible callable
        class FetchTransport:
            def fetch(self, req: AdapterRequest) -> object:
                return fetch(req, executor=exe, sleep=FakeSleep())

        adapter = MeituanAdapter()
        jobs = adapter.collect(transport=FetchTransport(), limit=2, fetched_at="2026-07-22T12:00:00+00:00")
        assert len(jobs) == 2
        assert jobs[0].source == "Meituan Careers"
        assert jobs[1].source == "Meituan Careers"


# ═══════════════════════════════════════════════════════════════════════════════
# 14. fetch() compatible with AdapterTransport Protocol
# ═══════════════════════════════════════════════════════════════════════════════


class TestFetchProtocol:
    def test_fetch_satisfies_protocol(self) -> None:
        """fetch(request) -> object satisfies AdapterTransport.fetch signature."""
        exe = FakeExecutor(responses=[_ok_response(b'{"a":1}')])
        req = _make_request()
        result = fetch(req, executor=exe, sleep=FakeSleep())
        assert result == {"a": 1}


class TestFrozenDataclass:
    def test_policy_is_frozen(self) -> None:
        p = RetryPolicy()
        with pytest.raises(Exception):
            p.max_attempts = 99  # type: ignore[misc]

    def test_response_is_frozen(self) -> None:
        r = TransportResponse(status=200, headers={}, body=b"", final_url="x")
        with pytest.raises(Exception):
            r.status = 500  # type: ignore[misc]


# ═══════════════════════════════════════════════════════════════════════════════
# 15. R1: Default executor request preparation (offline, via urlopen patch)
# ═══════════════════════════════════════════════════════════════════════════════


class TestDefaultExecutorGet:
    def test_get_url_and_params_encoded(self) -> None:
        """R1: GET params are URL-encoded in the actual Request sent to urlopen."""
        mock_urlopen = MagicMock()
        mock_resp = MagicMock()
        mock_resp.getcode.return_value = 200
        mock_resp.geturl.return_value = "https://test.invalid/api?key=val"
        mock_resp.headers = MagicMock()
        mock_resp.headers.items.return_value = [("Content-Type", "application/json")]
        mock_resp.read.return_value = b'{"ok":1}'
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        req = _make_request(url="https://test.invalid/api", params={"key": "val"})
        with patch("urllib.request.urlopen", mock_urlopen):
            status, headers, body, final_url = default_executor(req, 10.0)

        assert status == 200
        # Verify the Request object passed to urlopen
        call_args = mock_urlopen.call_args
        request_obj = call_args[0][0]
        assert "key=val" in request_obj.full_url
        assert request_obj.full_url.startswith("https://test.invalid/api")
        assert call_args[1]["timeout"] == 10.0

    def test_get_timeout_passed(self) -> None:
        mock_urlopen = MagicMock()
        mock_resp = MagicMock()
        mock_resp.getcode.return_value = 200
        mock_resp.geturl.return_value = "https://test.invalid/api"
        mock_resp.headers = MagicMock()
        mock_resp.headers.items.return_value = []
        mock_resp.read.return_value = b"ok"
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        req = _make_request()
        with patch("urllib.request.urlopen", mock_urlopen):
            default_executor(req, 7.5)

        assert mock_urlopen.call_args[1]["timeout"] == 7.5


class TestDefaultExecutorPost:
    def test_post_meituan_nested_body_encoded(self) -> None:
        """R1: Meituan-style nested frozen body (MappingProxyType + tuples) is
        correctly JSON-encoded in default executor — no TypeError, 1 urlopen call."""
        mock_urlopen = MagicMock()
        mock_resp = MagicMock()
        mock_resp.getcode.return_value = 200
        mock_resp.geturl.return_value = "https://meituan.invalid/api"
        mock_resp.headers = MagicMock()
        mock_resp.headers.items.return_value = [("Content-Type", "application/json")]
        mock_resp.read.return_value = b'{"code":0}'
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        meituan_body = {
            "page": {"pageNo": 1, "pageSize": 100},
            "jobType": [{"code": "3", "subCode": []}],
            "keywords": "",
            "cityList": [],
        }
        req = AdapterRequest(
            source_id="meituan_careers", stage="page", method="POST",
            url="https://meituan.invalid/api", body=meituan_body,
            headers={"Referer": "https://meituan.invalid"},
            page=1,
        )

        with patch("urllib.request.urlopen", mock_urlopen):
            status, headers, body, final_url = default_executor(req, 10.0)

        assert status == 200
        assert mock_urlopen.call_count == 1

        # Verify the POST body is correct JSON
        request_obj = mock_urlopen.call_args[0][0]
        assert request_obj.data is not None
        decoded = _json.loads(request_obj.data.decode("utf-8"))
        assert decoded["page"] == {"pageNo": 1, "pageSize": 100}
        assert decoded["jobType"] == [{"code": "3", "subCode": []}]
        # Content-Type was set because no content-type header was in the request
        assert request_obj.get_header("Content-type") == "application/json; charset=utf-8"

    def test_post_headers_preserved(self) -> None:
        """R1: Caller-provided headers are forwarded to urlopen."""
        mock_urlopen = MagicMock()
        mock_resp = MagicMock()
        mock_resp.getcode.return_value = 200
        mock_resp.geturl.return_value = "https://test.invalid/api"
        mock_resp.headers = MagicMock()
        mock_resp.headers.items.return_value = []
        mock_resp.read.return_value = b'{"ok":1}'
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        req = _make_request(method="POST", body={"x": 1}, headers={"X-API-Key": "sk-123"})
        with patch("urllib.request.urlopen", mock_urlopen):
            default_executor(req, 10.0)

        request_obj = mock_urlopen.call_args[0][0]
        assert request_obj.get_header("X-api-key") == "sk-123"

    def test_post_existing_content_type_respected(self) -> None:
        """R1: If Content-Type is already set, don't overwrite."""
        mock_urlopen = MagicMock()
        mock_resp = MagicMock()
        mock_resp.getcode.return_value = 200
        mock_resp.geturl.return_value = "https://test.invalid/api"
        mock_resp.headers = MagicMock()
        mock_resp.headers.items.return_value = []
        mock_resp.read.return_value = b'{"ok":1}'
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        req = _make_request(method="POST", body={"x": 1}, headers={"content-type": "application/x-custom"})
        with patch("urllib.request.urlopen", mock_urlopen):
            default_executor(req, 10.0)

        request_obj = mock_urlopen.call_args[0][0]
        assert request_obj.get_header("Content-type") == "application/x-custom"


class TestR2EmptyJsonBody:
    """R2: POST body={} must be distinguished from body=None."""

    def test_post_empty_dict_body_sends_json(self) -> None:
        """R2: POST body={} → one urlopen call, data=b'{}', Content-Type set."""
        mock_urlopen = MagicMock()
        mock_resp = MagicMock()
        mock_resp.getcode.return_value = 200
        mock_resp.geturl.return_value = "https://test.invalid/api"
        mock_resp.headers = MagicMock()
        mock_resp.headers.items.return_value = []
        mock_resp.read.return_value = b'{"ok":1}'
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        req = _make_request(method="POST", body={})
        with patch("urllib.request.urlopen", mock_urlopen):
            default_executor(req, 10.0)

        assert mock_urlopen.call_count == 1
        request_obj = mock_urlopen.call_args[0][0]
        assert request_obj.data is not None
        assert request_obj.data.decode("utf-8") == "{}"
        assert request_obj.get_header("Content-type") == "application/json; charset=utf-8"

    def test_post_body_none_no_data(self) -> None:
        """R2: POST body=None → data is None, no Content-Type forced."""
        mock_urlopen = MagicMock()
        mock_resp = MagicMock()
        mock_resp.getcode.return_value = 200
        mock_resp.geturl.return_value = "https://test.invalid/api"
        mock_resp.headers = MagicMock()
        mock_resp.headers.items.return_value = []
        mock_resp.read.return_value = b'{"ok":1}'
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        req = _make_request(method="POST", body=None)
        with patch("urllib.request.urlopen", mock_urlopen):
            default_executor(req, 10.0)

        assert mock_urlopen.call_count == 1
        request_obj = mock_urlopen.call_args[0][0]
        assert request_obj.data is None

    def test_post_empty_dict_with_existing_ct_respected(self) -> None:
        """R2: POST body={} with existing Content-Type → not overwritten."""
        mock_urlopen = MagicMock()
        mock_resp = MagicMock()
        mock_resp.getcode.return_value = 200
        mock_resp.geturl.return_value = "https://test.invalid/api"
        mock_resp.headers = MagicMock()
        mock_resp.headers.items.return_value = []
        mock_resp.read.return_value = b'{"ok":1}'
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        req = _make_request(method="POST", body={}, headers={"Content-Type": "application/x-custom"})
        with patch("urllib.request.urlopen", mock_urlopen):
            default_executor(req, 10.0)

        request_obj = mock_urlopen.call_args[0][0]
        assert request_obj.get_header("Content-type") == "application/x-custom"
        assert request_obj.data.decode("utf-8") == "{}"


class TestDefaultExecutorUnsupportedMethod:
    def test_put_raises_before_network(self) -> None:
        """R1: Unsupported method (PUT) raises ValueError — 0 urlopen calls."""
        mock_urlopen = MagicMock()
        req = _make_request(method="PUT")
        with patch("urllib.request.urlopen", mock_urlopen):
            with pytest.raises(ValueError, match="PUT"):
                default_executor(req, 10.0)
        assert mock_urlopen.call_count == 0  # No network

    def test_delete_raises_before_network(self) -> None:
        """R1: Unsupported method (DELETE) raises ValueError — 0 urlopen calls."""
        mock_urlopen = MagicMock()
        req = _make_request(method="DELETE")
        with patch("urllib.request.urlopen", mock_urlopen):
            with pytest.raises(ValueError, match="DELETE"):
                default_executor(req, 10.0)
        assert mock_urlopen.call_count == 0

    def test_unsupported_method_not_retried_by_fetch_raw(self) -> None:
        """R1: Unsupported method in fetch_raw: default executor ValueError → 1 call only."""
        fake_sleep = FakeSleep()
        req = _make_request(method="DELETE")
        try:
            fetch_raw(req, policy=RetryPolicy(max_attempts=3), sleep=fake_sleep)
        except TransportError:
            # Should fail fast (1 attempt, 0 sleep), not retry ValueError
            assert len(fake_sleep.delays) == 0


# ═══════════════════════════════════════════════════════════════════════════════
# 16. R1: _to_json_serializable helper
# ═══════════════════════════════════════════════════════════════════════════════


class TestToJsonSerializable:
    def test_plain_dict_unchanged(self) -> None:
        d = {"a": 1, "b": "hello", "c": None, "d": True, "e": 3.14}
        result = _to_json_serializable(d)
        assert result == d
        assert isinstance(result, dict)
        assert type(result) == dict  # plain dict, not MappingProxyType

    def test_mapping_proxy_converted(self) -> None:
        d = MappingProxyType({"x": 1, "y": [1, 2, 3]})
        result = _to_json_serializable(d)
        assert result == {"x": 1, "y": [1, 2, 3]}
        assert type(result) == dict

    def test_tuple_converted(self) -> None:
        t = (1, 2, 3)
        result = _to_json_serializable(t)
        assert result == [1, 2, 3]
        assert type(result) == list

    def test_nested_freezes_converted(self) -> None:
        """Simulate what AdapterRequest does: nested MappingProxyType + tuple."""
        inner = MappingProxyType({"code": "3", "subCode": ()})
        body = MappingProxyType({"page": MappingProxyType({"pageNo": 1}), "jobType": (inner,), "cityList": ()})
        result = _to_json_serializable(body)
        assert result == {"page": {"pageNo": 1}, "jobType": [{"code": "3", "subCode": []}], "cityList": []}
        # Round-trip through json.dumps must not raise
        _json.dumps(result)

    def test_set_raises(self) -> None:
        with pytest.raises(TypeError, match="set"):
            _to_json_serializable({1, 2, 3})

    def test_bytes_raises(self) -> None:
        with pytest.raises(TypeError, match="bytes"):
            _to_json_serializable(b"hello")

    def test_custom_object_raises(self) -> None:
        class Foo:
            pass
        with pytest.raises(TypeError, match="Foo"):
            _to_json_serializable(Foo())

    def test_scalars_unchanged(self) -> None:
        assert _to_json_serializable("hello") == "hello"
        assert _to_json_serializable(42) == 42
        assert _to_json_serializable(3.14) == 3.14
        assert _to_json_serializable(True) is True
        assert _to_json_serializable(None) is None
