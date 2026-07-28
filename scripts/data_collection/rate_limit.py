"""Composable per-source rate limiting for data-collection HTTP attempts.

The limiter is deliberately independent from environment configuration and
HTTP implementation details.  It can wrap any ``FetchExecutor``-compatible
callable, so every physical retry performed by ``transport.fetch_raw`` passes
through the limiter.

Importing this module has no I/O, network, sleep, or environment side effects.
"""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Callable, Mapping, Protocol, TypeVar

from scripts.data_collection.adapters.base import AdapterRequest


class RateLimitConfigurationError(ValueError):
    """Raised when a rate-limit policy or source id is invalid."""


class MonotonicClockError(RuntimeError):
    """Raised when an injected monotonic clock is invalid or moves backwards."""


def _validate_interval(value: object, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RateLimitConfigurationError(f"{field_name} must be a number")
    normalized = float(value)
    if not math.isfinite(normalized):
        raise RateLimitConfigurationError(f"{field_name} must be finite")
    if normalized < 0:
        raise RateLimitConfigurationError(f"{field_name} must be >= 0")
    return normalized


def _validate_source_id(source_id: object) -> str:
    if not isinstance(source_id, str):
        raise RateLimitConfigurationError("source_id must be a string")
    if not source_id or not source_id.strip():
        raise RateLimitConfigurationError("source_id must be non-empty")
    if source_id != source_id.strip():
        raise RateLimitConfigurationError("source_id must not contain surrounding whitespace")
    return source_id


@dataclass(frozen=True)
class RateLimitPolicy:
    """Immutable default and per-source minimum request-start intervals."""

    default_interval: float = 0.0
    per_source: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        default = _validate_interval(self.default_interval, "default_interval")
        if not isinstance(self.per_source, Mapping):
            raise RateLimitConfigurationError("per_source must be a mapping")

        copied: dict[str, float] = {}
        for raw_source_id, raw_interval in self.per_source.items():
            source_id = _validate_source_id(raw_source_id)
            copied[source_id] = _validate_interval(
                raw_interval, f"per_source[{source_id!r}]"
            )

        object.__setattr__(self, "default_interval", default)
        object.__setattr__(self, "per_source", MappingProxyType(copied))

    def interval_for(self, source_id: str) -> float:
        normalized = _validate_source_id(source_id)
        return self.per_source.get(normalized, self.default_interval)


class RateLimiter:
    """Thread-safe limiter with independent state and locks per source.

    Calls for one source serialize with each other.  A wait for source A does
    not hold the lock for source B.  Clock validation uses a very short global
    lock but never sleeps while holding it.
    """

    def __init__(
        self,
        policy: RateLimitPolicy,
        *,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not isinstance(policy, RateLimitPolicy):
            raise RateLimitConfigurationError("policy must be a RateLimitPolicy")
        if not callable(monotonic) or not callable(sleep):
            raise RateLimitConfigurationError("monotonic and sleep must be callable")

        self._policy = policy
        self._monotonic = monotonic
        self._sleep = sleep
        self._last_started: dict[str, float] = {}
        self._source_locks: dict[str, threading.Lock] = {}
        self._source_locks_guard = threading.Lock()
        self._clock_guard = threading.Lock()
        self._last_clock_value: float | None = None

    @property
    def policy(self) -> RateLimitPolicy:
        return self._policy

    def _lock_for(self, source_id: str) -> threading.Lock:
        with self._source_locks_guard:
            lock = self._source_locks.get(source_id)
            if lock is None:
                lock = threading.Lock()
                self._source_locks[source_id] = lock
            return lock

    def _read_clock(self) -> float:
        with self._clock_guard:
            # Read and compare atomically. Reading outside this lock can report
            # a false regression if two threads are descheduled between the
            # clock call and the comparison.
            raw = self._monotonic()
            if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                raise MonotonicClockError("monotonic clock must return a number")
            value = float(raw)
            if not math.isfinite(value):
                raise MonotonicClockError("monotonic clock must return a finite value")
            previous = self._last_clock_value
            if previous is not None and value < previous:
                raise MonotonicClockError("monotonic clock moved backwards")
            self._last_clock_value = value
        return value

    def acquire(self, source_id: str) -> float:
        """Wait until ``source_id`` may start and return requested sleep total."""

        normalized = _validate_source_id(source_id)
        interval = self._policy.interval_for(normalized)
        source_lock = self._lock_for(normalized)

        with source_lock:
            now = self._read_clock()
            last_started = self._last_started.get(normalized)
            total_requested = 0.0

            if last_started is not None and interval > 0:
                ready_at = last_started + interval
                while now < ready_at:
                    delay = ready_at - now
                    if not math.isfinite(delay) or delay <= 0:
                        raise MonotonicClockError("computed wait must be finite and positive")
                    self._sleep(delay)
                    total_requested += delay
                    observed = self._read_clock()
                    if observed <= now:
                        raise MonotonicClockError(
                            "sleep returned without advancing the monotonic clock"
                        )
                    now = observed

            # The actual post-wait clock value is the physical request start.
            self._last_started[normalized] = now
            return total_requested


ResponseT = TypeVar("ResponseT")


class Executor(Protocol[ResponseT]):
    def __call__(self, request: AdapterRequest, timeout: float) -> ResponseT:
        ...


class RateLimitedExecutor:
    """Apply a ``RateLimiter`` before every delegate executor invocation."""

    def __init__(self, delegate: Executor[ResponseT], limiter: RateLimiter) -> None:
        if not callable(delegate):
            raise RateLimitConfigurationError("delegate must be callable")
        if not isinstance(limiter, RateLimiter):
            raise RateLimitConfigurationError("limiter must be a RateLimiter")
        self._delegate = delegate
        self._limiter = limiter

    @property
    def limiter(self) -> RateLimiter:
        return self._limiter

    def __call__(self, request: AdapterRequest, timeout: float) -> ResponseT:
        self._limiter.acquire(request.source_id)
        return self._delegate(request, timeout)
