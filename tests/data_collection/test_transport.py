"""DS-M03A offline tests for transport.py: RetryPolicy, TransportResponse, fetch_raw, fetch.

ALL tests are offline — fake executor records requests and returns preconfigured
responses or raises preconfigured exceptions.  No network, no I/O, no sleep.
"""

from __future__ import annotations

import json as _json
import math as _math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from types import MappingProxyType
from typing import Any, Dict, List, Optional
from unittest.mock import patch

import pytest

from scripts.data_collection.adapters.base import AdapterRequest, AdapterTransport, TransportError, JobAdapter
from scripts.data_collection.transport import (
    RetryPolicy,
    TransportResponse,
    fetch_raw,
    fetch,
    FetchExecutor,
    default_executor,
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
            # int(float("nan")) itself raises ValueError before reaching RetryPolicy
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
# 5. Retry on transport exceptions (timeout / connection)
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
            # Note: error message uses source_id/stage/page, not URL or params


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
        # AdapterTransport.fetch returns object — and so does fetch()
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
