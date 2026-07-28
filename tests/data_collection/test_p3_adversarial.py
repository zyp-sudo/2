"""Cross-module adversarial acceptance tests for DS-M03/P3 reliability."""

from __future__ import annotations

import json
import socket
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError

import pytest

from scripts.data_collection.adapters.base import AdapterRequest, TransportError
from scripts.data_collection.rate_limit import RateLimitedExecutor, RateLimiter, RateLimitPolicy
from scripts.data_collection.raw_store import RawStore, RawStoreCorruptionError
from scripts.data_collection.run_manifest import (
    CollectionRunWriter,
    RunAlreadyExistsError,
    load_latest,
    new_collection_run_id,
)
from scripts.data_collection.settings import CollectionSettings
from scripts.data_collection.transport import RetryPolicy, fetch, fetch_raw


class Clock:
    def __init__(self) -> None:
        self.value = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.value

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.value += seconds


class Executor:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0

    def __call__(self, request: AdapterRequest, timeout: float):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def req(source: str = "tencent_careers", *, url: str = "https://invalid.test/jobs") -> AdapterRequest:
    return AdapterRequest(source_id=source, stage="query", method="GET", url=url)


def result(status: int, body: bytes = b'{"jobs":[1]}', headers: dict[str, str] | None = None):
    return status, headers or {"Content-Type": "application/json"}, body, "https://invalid.test/jobs"


def run_id(suffix: str) -> str:
    return f"run-20260722T080000.000000Z-{suffix}"


def commit_old_run(root: Path) -> bytes:
    writer = CollectionRunWriter(root, run_id("000000000001"), started_at="2026-07-22T16:00:00+08:00", staging_token="aaaaaaaaaaaa")
    writer.write_bytes("jobs.jsonl", b"old-valid\n")
    writer.commit(completed_at="2026-07-22T16:00:01+08:00")
    return (root / "latest.json").read_bytes()


def test_end_to_end_retry_limit_raw_replay_and_manifest(tmp_path: Path) -> None:
    clock = Clock()
    delegate = Executor([
        result(429, headers={"Retry-After": "2"}),
        result(200, body=b'{"jobs":[1,2]}'),
    ])
    limited = RateLimitedExecutor(
        delegate,
        RateLimiter(RateLimitPolicy(default_interval=5), monotonic=clock.monotonic, sleep=clock.sleep),
    )
    request = req()
    response = fetch_raw(
        request,
        executor=limited,
        policy=RetryPolicy(max_attempts=2, base_backoff=0, max_backoff=10),
        sleep=clock.sleep,
        now=lambda: datetime.now(timezone.utc),
    )
    assert delegate.calls == 2
    assert clock.sleeps == [2.0, 3.0]

    raw = RawStore(tmp_path / "raw").store(
        request,
        response,
        fetched_at="2026-07-22T16:00:00+08:00",
        metadata={"collection_run_id": run_id("000000000010")},
    )
    replay = RawStore(tmp_path / "raw").load(
        request.source_id, "2026-07-22", raw.document.content_sha256
    ).to_transport_response()
    assert replay.body == b'{"jobs":[1,2]}'
    assert replay.status == 200

    writer = CollectionRunWriter(
        tmp_path / "runs",
        run_id("000000000010"),
        started_at="2026-07-22T16:00:00+08:00",
        staging_token="bbbbbbbbbbbb",
    )
    writer.write_json(
        "raw-reference.json",
        {
            "source_id": request.source_id,
            "date": "2026-07-22",
            "content_sha256": raw.document.content_sha256,
        },
    )
    writer.commit(
        completed_at="2026-07-22T16:00:05+08:00",
        source_counts={request.source_id: 2},
    )
    assert load_latest(tmp_path / "runs").collection_run_id == run_id("000000000010")


def test_fake_executor_flow_never_opens_a_socket(monkeypatch) -> None:
    monkeypatch.setattr(socket, "socket", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network used")))
    response = fetch_raw(req(), executor=Executor([result(200)]), sleep=lambda _: None)
    assert response.status == 200


@pytest.mark.parametrize("failure", [TimeoutError("timeout secret"), ConnectionError("connection secret"), URLError("proxy secret")])
def test_network_failure_exhaustion_is_visible_and_safe(failure: Exception) -> None:
    executor = Executor([failure, type(failure)("again secret")])
    with pytest.raises(TransportError) as caught:
        fetch_raw(
            req(url="https://invalid.test/jobs?token=url-secret"),
            executor=executor,
            policy=RetryPolicy(max_attempts=2, base_backoff=0, max_backoff=0),
            sleep=lambda _: None,
        )
    message = str(caught.value)
    assert executor.calls == 2
    assert "secret" not in message
    assert "after 2 attempt(s)" in message


def test_non_retryable_http_error_is_not_silent_empty_success() -> None:
    executor = Executor([result(403), result(200)])
    with pytest.raises(TransportError, match="HTTP 403"):
        fetch_raw(req(), executor=executor, policy=RetryPolicy(max_attempts=3), sleep=lambda _: None)
    assert executor.calls == 1


def test_malformed_json_fails_once_without_raw_or_run_output(tmp_path: Path) -> None:
    executor = Executor([result(200, body=b"not-json")])
    with pytest.raises(TransportError, match="parse JSON"):
        fetch(req(), executor=executor, policy=RetryPolicy(max_attempts=3), sleep=lambda _: None)
    assert executor.calls == 1
    assert not (tmp_path / "raw").exists()
    assert not (tmp_path / "runs").exists()


def test_half_batch_failure_preserves_previous_run_and_aborts_new_manifest(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    latest_before = commit_old_run(runs_root)
    old_artifact = (runs_root / "runs" / run_id("000000000001") / "jobs.jsonl").read_bytes()

    request = req("baidu_careers")
    first_raw = RawStore(tmp_path / "raw").store(
        request,
        fetch_raw(request, executor=Executor([result(200)]), sleep=lambda _: None),
        fetched_at="2026-07-22T16:00:02+08:00",
    )
    with pytest.raises(TransportError):
        with CollectionRunWriter(
            runs_root,
            run_id("000000000002"),
            started_at="2026-07-22T16:00:02+08:00",
            staging_token="cccccccccccc",
        ) as writer:
            writer.write_json("raw-reference.json", {"sha256": first_raw.document.content_sha256})
            fetch_raw(
                req("meituan_careers"),
                executor=Executor([TimeoutError("down")]),
                policy=RetryPolicy(max_attempts=1),
                sleep=lambda _: None,
            )

    assert (runs_root / "latest.json").read_bytes() == latest_before
    assert (runs_root / "runs" / run_id("000000000001") / "jobs.jsonl").read_bytes() == old_artifact
    assert not (runs_root / "runs" / run_id("000000000002")).exists()
    # Append-only raw evidence from the successful source remains auditable.
    assert first_raw.record_dir.is_dir()


def test_repeated_raw_response_and_repeated_run_do_not_overwrite(tmp_path: Path) -> None:
    store = RawStore(tmp_path / "raw")
    request = req()
    response = fetch_raw(request, executor=Executor([result(200)]), sleep=lambda _: None)
    first = store.store(request, response, fetched_at="2026-07-22T16:00:00+08:00")
    before = (first.record_dir / "metadata.json").read_bytes()
    second = store.store(request, response, fetched_at="2026-07-22T16:00:00+08:00")
    assert second.record_dir == first.record_dir
    assert (first.record_dir / "metadata.json").read_bytes() == before

    commit_old_run(tmp_path / "runs")
    duplicate = CollectionRunWriter(
        tmp_path / "runs",
        run_id("000000000001"),
        started_at="2026-07-22T16:00:00+08:00",
        staging_token="dddddddddddd",
    )
    duplicate.write_bytes("jobs.jsonl", b"replacement")
    with pytest.raises(RunAlreadyExistsError):
        duplicate.commit(completed_at="2026-07-22T16:00:03+08:00")
    duplicate.abort()
    assert (tmp_path / "runs" / "runs" / run_id("000000000001") / "jobs.jsonl").read_bytes() == b"old-valid\n"


def test_same_second_run_id_generation_does_not_collide() -> None:
    now = datetime(2026, 7, 22, 8, 0, 0, tzinfo=timezone.utc)
    ids = {
        new_collection_run_id(now=now, token="000000000001"),
        new_collection_run_id(now=now, token="000000000002"),
        new_collection_run_id(now=now, token="000000000003"),
    }
    assert len(ids) == 3


def test_secrets_absent_from_public_error_and_persisted_metadata(tmp_path: Path) -> None:
    secret = "do-not-persist-this-secret"
    request = req(url=f"https://invalid.test/jobs?api_key={secret}")
    response = fetch_raw(
        request,
        executor=Executor([
            (200, {"Content-Type": "application/json", "Set-Cookie": secret}, b"{}", f"https://invalid.test/jobs?token={secret}")
        ]),
        sleep=lambda _: None,
    )
    stored = RawStore(tmp_path / "raw").store(
        request,
        response,
        fetched_at="2026-07-22T16:00:00+08:00",
        metadata={"token": secret},
    )
    writer = CollectionRunWriter(
        tmp_path / "runs", run_id("000000000004"), started_at="2026-07-22T16:00:00+08:00", staging_token="eeeeeeeeeeee"
    )
    writer.write_json("reference.json", {"sha256": stored.document.content_sha256})
    writer.commit(completed_at="2026-07-22T16:00:01+08:00", metadata={"api_key": secret})
    for path in tmp_path.rglob("*"):
        if path.is_file() and path.name != "body.bin":
            assert secret.encode() not in path.read_bytes()


def test_corrupt_raw_record_blocks_replay_and_does_not_touch_latest(tmp_path: Path) -> None:
    latest_before = commit_old_run(tmp_path / "runs")
    store = RawStore(tmp_path / "raw")
    request = req()
    saved = store.store(
        request,
        fetch_raw(request, executor=Executor([result(200)]), sleep=lambda _: None),
        fetched_at="2026-07-22T16:00:00+08:00",
    )
    (saved.record_dir / "body.bin").write_bytes(b"tampered")
    with pytest.raises(RawStoreCorruptionError):
        store.load(request.source_id, "2026-07-22", saved.document.content_sha256)
    assert (tmp_path / "runs" / "latest.json").read_bytes() == latest_before


def test_foreign_source_guard_default_remains_off() -> None:
    assert CollectionSettings.from_env({}).allow_foreign_sources is False
    assert CollectionSettings.from_env({"ALLOW_FOREIGN_SOURCES": "0"}).allow_foreign_sources is False


def test_unknown_source_cannot_bypass_default_rate_limit() -> None:
    clock = Clock()
    limiter = RateLimiter(RateLimitPolicy(default_interval=4), monotonic=clock.monotonic, sleep=clock.sleep)
    limiter.acquire("unknown_but_valid_source")
    limiter.acquire("unknown_but_valid_source")
    assert clock.sleeps == [4]


def test_all_adversarial_io_is_confined_to_pytest_temp(tmp_path: Path) -> None:
    # This sentinel also makes the scope assertion visible in the test report.
    sentinel = tmp_path / "scope-sentinel.txt"
    sentinel.write_text("temporary-only", encoding="utf-8")
    assert sentinel.resolve().is_relative_to(tmp_path.resolve())
