"""Offline contract tests for composable per-source rate limiting."""

from __future__ import annotations

import math
import threading
from types import MappingProxyType

import pytest

from scripts.data_collection.adapters.base import AdapterRequest, TransportError
from scripts.data_collection.rate_limit import (
    MonotonicClockError,
    RateLimitConfigurationError,
    RateLimitedExecutor,
    RateLimiter,
    RateLimitPolicy,
)
from scripts.data_collection.transport import RetryPolicy, fetch_raw


class FakeClock:
    def __init__(self, now: float = 0.0) -> None:
        self.now = now
        self.sleep_calls: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleep_calls.append(seconds)
        self.now += seconds


def request(source_id: str = "tencent_careers") -> AdapterRequest:
    return AdapterRequest(source_id=source_id, stage="query", url="https://invalid.test")


def response(status: int = 200, headers: dict[str, str] | None = None):
    return status, headers or {"Content-Type": "application/json"}, b"{}", "https://invalid.test"


class SequenceExecutor:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[tuple[AdapterRequest, float]] = []

    def __call__(self, req: AdapterRequest, timeout: float):
        self.calls.append((req, timeout))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def test_policy_defaults_and_source_overrides() -> None:
    policy = RateLimitPolicy(
        default_interval=1.5,
        per_source={"tencent_careers": 2, "baidu_careers": 0.25},
    )
    assert policy.default_interval == 1.5
    assert policy.interval_for("tencent_careers") == 2.0
    assert policy.interval_for("baidu_careers") == 0.25
    assert policy.interval_for("unknown_source") == 1.5


@pytest.mark.parametrize("value", [-1, True, False, "1", math.nan, math.inf, -math.inf])
def test_policy_rejects_invalid_intervals(value: object) -> None:
    with pytest.raises(RateLimitConfigurationError):
        RateLimitPolicy(default_interval=value)  # type: ignore[arg-type]
    with pytest.raises(RateLimitConfigurationError):
        RateLimitPolicy(per_source={"source": value})  # type: ignore[dict-item]


@pytest.mark.parametrize("source_id", ["", " ", " source", "source ", 7, None])
def test_policy_rejects_invalid_source_ids(source_id: object) -> None:
    with pytest.raises(RateLimitConfigurationError):
        RateLimitPolicy(per_source={source_id: 1.0})  # type: ignore[dict-item]


def test_policy_defensively_copies_and_freezes_mapping() -> None:
    original = {"tencent_careers": 2.0}
    policy = RateLimitPolicy(per_source=original)
    original["tencent_careers"] = 99.0
    assert policy.interval_for("tencent_careers") == 2.0
    assert isinstance(policy.per_source, MappingProxyType)
    with pytest.raises(TypeError):
        policy.per_source["baidu_careers"] = 1.0  # type: ignore[index]


def test_same_source_waits_between_request_starts() -> None:
    clock = FakeClock()
    limiter = RateLimiter(RateLimitPolicy(default_interval=5), monotonic=clock.monotonic, sleep=clock.sleep)
    assert limiter.acquire("source") == 0
    assert limiter.acquire("source") == 5
    assert limiter.acquire("source") == 5
    assert clock.sleep_calls == [5, 5]
    assert clock.now == 10


def test_sources_have_independent_timing_state() -> None:
    clock = FakeClock()
    limiter = RateLimiter(RateLimitPolicy(default_interval=5), monotonic=clock.monotonic, sleep=clock.sleep)
    limiter.acquire("a")
    limiter.acquire("b")
    limiter.acquire("a")
    limiter.acquire("b")
    # A's wait advances the shared clock to t=5. B's own last start was t=0,
    # so B is independently eligible at t=5 and must not add another wait.
    assert clock.sleep_calls == [5]
    assert clock.now == 5


def test_default_and_override_intervals_both_apply() -> None:
    clock = FakeClock()
    limiter = RateLimiter(
        RateLimitPolicy(default_interval=2, per_source={"slow": 7}),
        monotonic=clock.monotonic,
        sleep=clock.sleep,
    )
    limiter.acquire("normal")
    limiter.acquire("normal")
    limiter.acquire("slow")
    limiter.acquire("slow")
    assert clock.sleep_calls == [2, 7]


def test_zero_interval_never_calls_sleep() -> None:
    clock = FakeClock()
    limiter = RateLimiter(RateLimitPolicy(), monotonic=clock.monotonic, sleep=clock.sleep)
    for _ in range(3):
        limiter.acquire("source")
    assert clock.sleep_calls == []


def test_short_sleep_is_retried_using_observed_clock() -> None:
    clock = FakeClock()
    advances = iter([2.0, 3.0])

    def short_sleep(requested: float) -> None:
        clock.sleep_calls.append(requested)
        clock.now += next(advances)

    limiter = RateLimiter(RateLimitPolicy(default_interval=5), monotonic=clock.monotonic, sleep=short_sleep)
    limiter.acquire("source")
    limiter.acquire("source")
    assert clock.sleep_calls == [5.0, 3.0]
    assert clock.now == 5.0


def test_oversleep_uses_actual_time_as_next_start() -> None:
    clock = FakeClock()

    def oversleep(requested: float) -> None:
        clock.sleep_calls.append(requested)
        clock.now += requested + 2

    limiter = RateLimiter(RateLimitPolicy(default_interval=5), monotonic=clock.monotonic, sleep=oversleep)
    limiter.acquire("source")
    limiter.acquire("source")
    assert clock.now == 7
    clock.sleep = clock.sleep  # keep the normal helper available
    limiter.acquire("source")
    assert clock.now == 14


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, True, "0"])
def test_invalid_clock_values_fail_without_sleep(bad: object) -> None:
    sleeps: list[float] = []
    limiter = RateLimiter(RateLimitPolicy(), monotonic=lambda: bad, sleep=sleeps.append)  # type: ignore[arg-type]
    with pytest.raises(MonotonicClockError):
        limiter.acquire("source")
    assert sleeps == []


def test_clock_regression_is_rejected() -> None:
    values = iter([5.0, 4.0])
    sleeps: list[float] = []
    limiter = RateLimiter(RateLimitPolicy(), monotonic=lambda: next(values), sleep=sleeps.append)
    limiter.acquire("a")
    with pytest.raises(MonotonicClockError, match="backwards"):
        limiter.acquire("b")
    assert sleeps == []


def test_sleep_that_does_not_advance_clock_fails() -> None:
    clock = FakeClock()
    limiter = RateLimiter(RateLimitPolicy(default_interval=1), monotonic=clock.monotonic, sleep=lambda _: None)
    limiter.acquire("source")
    with pytest.raises(MonotonicClockError, match="without advancing"):
        limiter.acquire("source")


def test_multiple_limiters_have_isolated_state() -> None:
    clock = FakeClock()
    first = RateLimiter(RateLimitPolicy(default_interval=5), monotonic=clock.monotonic, sleep=clock.sleep)
    second = RateLimiter(RateLimitPolicy(default_interval=5), monotonic=clock.monotonic, sleep=clock.sleep)
    first.acquire("source")
    second.acquire("source")
    assert clock.sleep_calls == []


def test_one_source_sleep_does_not_block_another_source() -> None:
    clock = FakeClock()
    sleep_entered = threading.Event()
    release_sleep = threading.Event()
    a_finished = threading.Event()

    def blocking_sleep(seconds: float) -> None:
        sleep_entered.set()
        assert release_sleep.wait(timeout=2)
        clock.now += seconds

    limiter = RateLimiter(
        RateLimitPolicy(default_interval=5),
        monotonic=clock.monotonic,
        sleep=blocking_sleep,
    )
    limiter.acquire("a")

    def acquire_a_again() -> None:
        limiter.acquire("a")
        a_finished.set()

    thread = threading.Thread(target=acquire_a_again)
    thread.start()
    assert sleep_entered.wait(timeout=2)

    # Source B has its own lock and first request; it must complete while A is
    # still blocked inside its injected sleep.
    assert limiter.acquire("b") == 0
    assert not a_finished.is_set()

    release_sleep.set()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert a_finished.is_set()


def test_executor_preserves_request_timeout_and_result() -> None:
    clock = FakeClock()
    limiter = RateLimiter(RateLimitPolicy(), monotonic=clock.monotonic, sleep=clock.sleep)
    delegate = SequenceExecutor([response()])
    wrapped = RateLimitedExecutor(delegate, limiter)
    req = request()
    result = wrapped(req, 7.5)
    assert result == response()
    assert delegate.calls == [(req, 7.5)]


def test_delegate_error_is_transparent_and_consumes_slot() -> None:
    clock = FakeClock()
    limiter = RateLimiter(RateLimitPolicy(default_interval=4), monotonic=clock.monotonic, sleep=clock.sleep)
    error = RuntimeError("delegate failure")
    delegate = SequenceExecutor([error, response()])
    wrapped = RateLimitedExecutor(delegate, limiter)
    req = request()
    with pytest.raises(RuntimeError) as caught:
        wrapped(req, 3)
    assert caught.value is error
    wrapped(req, 3)
    assert clock.sleep_calls == [4]


def test_every_fetch_raw_retry_is_rate_limited() -> None:
    clock = FakeClock()
    limiter = RateLimiter(RateLimitPolicy(default_interval=6), monotonic=clock.monotonic, sleep=clock.sleep)
    delegate = SequenceExecutor([response(503), response(200)])
    wrapped = RateLimitedExecutor(delegate, limiter)
    result = fetch_raw(
        request(),
        executor=wrapped,
        policy=RetryPolicy(max_attempts=2, base_backoff=0, max_backoff=0),
        sleep=clock.sleep,
    )
    assert result.status == 200
    assert len(delegate.calls) == 2
    assert clock.sleep_calls == [6]


def test_retry_after_and_rate_limit_share_deterministic_clock() -> None:
    clock = FakeClock()
    limiter = RateLimiter(RateLimitPolicy(default_interval=5), monotonic=clock.monotonic, sleep=clock.sleep)
    delegate = SequenceExecutor([response(429, {"Retry-After": "3"}), response(200)])
    wrapped = RateLimitedExecutor(delegate, limiter)
    result = fetch_raw(
        request(),
        executor=wrapped,
        policy=RetryPolicy(max_attempts=2, base_backoff=0, max_backoff=10),
        sleep=clock.sleep,
        now=lambda: __import__("datetime").datetime.now(__import__("datetime").timezone.utc),
    )
    assert result.status == 200
    assert len(delegate.calls) == 2
    assert clock.sleep_calls == [3.0, 2.0]


def test_rate_limit_module_has_no_global_limiter() -> None:
    import scripts.data_collection.rate_limit as module

    assert not any(isinstance(value, RateLimiter) for value in vars(module).values())
