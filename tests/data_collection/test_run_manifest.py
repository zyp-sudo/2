"""Offline failure-injection tests for atomic collection run publishing."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType

import pytest

from scripts.data_collection.run_manifest import (
    CollectionRunWriter,
    LatestPointerUpdateError,
    RunAlreadyExistsError,
    RunManifestCorruptionError,
    RunManifestStateError,
    RunManifestValidationError,
    load_latest,
    load_manifest,
    new_collection_run_id,
)


STARTED = "2026-07-22T16:00:00+08:00"
COMPLETED = "2026-07-22T16:01:00+08:00"
RUN_1 = "run-20260722T080000.000000Z-000000000001"
RUN_2 = "run-20260722T080000.000000Z-000000000002"


def writer(root: Path, run_id: str = RUN_1, token: str = "aaaaaaaaaaaa") -> CollectionRunWriter:
    return CollectionRunWriter(root, run_id, started_at=STARTED, staging_token=token)


def commit_one(root: Path, run_id: str = RUN_1, token: str = "aaaaaaaaaaaa"):
    instance = writer(root, run_id, token)
    instance.write_bytes("jobs/jobs.jsonl", b'{"id":1}\n')
    manifest = instance.commit(
        completed_at=COMPLETED,
        source_counts={"tencent_careers": 1},
        metadata={"mode": "offline-test"},
    )
    return instance, manifest


def test_run_ids_are_sortable_and_same_second_safe() -> None:
    now = datetime(2026, 7, 22, 8, 0, 0, 123456, tzinfo=timezone.utc)
    first = new_collection_run_id(now=now, token="000000000001")
    second = new_collection_run_id(now=now, token="000000000002")
    assert first != second
    assert first < second
    assert first == "run-20260722T080000.123456Z-000000000001"


@pytest.mark.parametrize("token", ["", "ABC", "0" * 11, "g" * 12])
def test_invalid_run_tokens_are_rejected(token: str) -> None:
    with pytest.raises(RunManifestValidationError):
        new_collection_run_id(now=datetime.now(timezone.utc), token=token)


@pytest.mark.parametrize("run_id", ["", "../run", "run-x", RUN_1 + "/x"])
def test_invalid_run_ids_are_rejected(tmp_path: Path, run_id: str) -> None:
    with pytest.raises(RunManifestValidationError):
        writer(tmp_path, run_id)


def test_constructor_creates_only_staging_not_visible_run(tmp_path: Path) -> None:
    instance = writer(tmp_path)
    assert instance.state == "open"
    assert instance.staging_dir.is_dir()
    assert not (tmp_path / "runs" / RUN_1).exists()
    assert not (tmp_path / "latest.json").exists()
    instance.abort()


def test_commit_atomically_publishes_artifacts_and_manifest(tmp_path: Path) -> None:
    instance, manifest = commit_one(tmp_path)
    final = tmp_path / "runs" / RUN_1
    assert instance.state == "committed"
    assert final.is_dir()
    assert (final / "jobs" / "jobs.jsonl").read_bytes() == b'{"id":1}\n'
    assert (final / "manifest.json").is_file()
    assert not any((tmp_path / ".staging").iterdir())
    assert manifest.collection_run_id == RUN_1


def test_manifest_records_hash_size_count_and_metadata(tmp_path: Path) -> None:
    _, manifest = commit_one(tmp_path)
    assert len(manifest.artifacts) == 1
    record = manifest.artifacts[0]
    assert record.path == "jobs/jobs.jsonl"
    assert record.size == len(b'{"id":1}\n')
    assert len(record.sha256) == 64
    assert manifest.source_counts == {"tencent_careers": 1}
    assert isinstance(manifest.source_counts, MappingProxyType)
    assert manifest.metadata == {"mode": "offline-test"}


def test_load_manifest_and_latest_verify_successfully(tmp_path: Path) -> None:
    _, expected = commit_one(tmp_path)
    loaded = load_manifest(tmp_path, RUN_1)
    latest = load_latest(tmp_path)
    assert loaded.to_dict() == expected.to_dict()
    assert latest.to_dict() == expected.to_dict()


def test_latest_pointer_contains_manifest_hash(tmp_path: Path) -> None:
    commit_one(tmp_path)
    latest = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert latest["collection_run_id"] == RUN_1
    assert len(latest["manifest_sha256"]) == 64


@pytest.mark.parametrize("path", ["../escape", "/absolute", "a\\b", "a//b", ".", "manifest.json", "bad name.json"])
def test_unsafe_artifact_paths_are_rejected(tmp_path: Path, path: str) -> None:
    instance = writer(tmp_path)
    with pytest.raises(RunManifestValidationError):
        instance.write_bytes(path, b"x")
    instance.abort()


def test_duplicate_artifact_is_rejected(tmp_path: Path) -> None:
    instance = writer(tmp_path)
    instance.write_bytes("a.bin", b"one")
    with pytest.raises(RunManifestStateError, match="already"):
        instance.write_bytes("a.bin", b"two")
    assert (instance.staging_dir / "a.bin").read_bytes() == b"one"
    instance.abort()


def test_empty_run_cannot_commit(tmp_path: Path) -> None:
    instance = writer(tmp_path)
    with pytest.raises(RunManifestStateError, match="without artifacts"):
        instance.commit(completed_at=COMPLETED)
    instance.abort()


def test_completed_at_cannot_precede_started_at(tmp_path: Path) -> None:
    instance = writer(tmp_path)
    instance.write_bytes("a.bin", b"x")
    with pytest.raises(RunManifestValidationError, match="precede"):
        instance.commit(completed_at="2026-07-22T15:59:00+08:00")
    instance.abort()


@pytest.mark.parametrize("counts", [{"source": -1}, {"source": True}, {"bad/source": 1}, {"source": 1.5}])
def test_invalid_source_counts_are_rejected(tmp_path: Path, counts: object) -> None:
    instance = writer(tmp_path)
    instance.write_bytes("a.bin", b"x")
    with pytest.raises(RunManifestValidationError):
        instance.commit(completed_at=COMPLETED, source_counts=counts)  # type: ignore[arg-type]
    instance.abort()


def test_manifest_metadata_redacts_secrets(tmp_path: Path) -> None:
    instance = writer(tmp_path)
    instance.write_bytes("a.bin", b"x")
    manifest = instance.commit(
        completed_at=COMPLETED,
        metadata={"nested": {"token": "secret", "safe": "yes"}},
    )
    assert manifest.metadata == {"nested": {"token": "[REDACTED]", "safe": "yes"}}
    assert "secret" not in (tmp_path / "runs" / RUN_1 / "manifest.json").read_text(encoding="utf-8")


def test_write_json_is_canonical_and_strict(tmp_path: Path) -> None:
    instance = writer(tmp_path)
    path = instance.write_json("payload.json", {"z": 1, "a": 2})
    assert path.read_bytes() == b'{"a":2,"z":1}\n'
    instance.abort()


def test_context_manager_aborts_on_failure(tmp_path: Path) -> None:
    staging = None
    with pytest.raises(RuntimeError):
        with writer(tmp_path) as instance:
            staging = instance.staging_dir
            instance.write_bytes("a.bin", b"partial")
            raise RuntimeError("half batch failed")
    assert staging is not None and not staging.exists()
    assert not (tmp_path / "runs" / RUN_1).exists()
    assert not (tmp_path / "latest.json").exists()


def test_old_run_and_legacy_file_survive_later_failed_run(tmp_path: Path) -> None:
    legacy = tmp_path / "legacy.csv"
    legacy.write_bytes(b"old-valid-output")
    commit_one(tmp_path, RUN_1, "aaaaaaaaaaaa")
    latest_before = (tmp_path / "latest.json").read_bytes()
    run_before = (tmp_path / "runs" / RUN_1 / "jobs" / "jobs.jsonl").read_bytes()
    with pytest.raises(RuntimeError):
        with writer(tmp_path, RUN_2, "bbbbbbbbbbbb") as instance:
            instance.write_bytes("jobs/jobs.jsonl", b"new-partial")
            raise RuntimeError("source failed")
    assert legacy.read_bytes() == b"old-valid-output"
    assert (tmp_path / "latest.json").read_bytes() == latest_before
    assert (tmp_path / "runs" / RUN_1 / "jobs" / "jobs.jsonl").read_bytes() == run_before
    assert not (tmp_path / "runs" / RUN_2).exists()


def test_existing_run_is_never_overwritten(tmp_path: Path) -> None:
    commit_one(tmp_path, RUN_1, "aaaaaaaaaaaa")
    original = (tmp_path / "runs" / RUN_1 / "jobs" / "jobs.jsonl").read_bytes()
    second = writer(tmp_path, RUN_1, "bbbbbbbbbbbb")
    second.write_bytes("jobs/jobs.jsonl", b"replacement")
    with pytest.raises(RunAlreadyExistsError):
        second.commit(completed_at=COMPLETED)
    second.abort()
    assert (tmp_path / "runs" / RUN_1 / "jobs" / "jobs.jsonl").read_bytes() == original


def test_latest_update_failure_keeps_old_latest_and_new_run_is_recoverable(tmp_path: Path, monkeypatch) -> None:
    import scripts.data_collection.run_manifest as module

    commit_one(tmp_path, RUN_1, "aaaaaaaaaaaa")
    latest_before = (tmp_path / "latest.json").read_bytes()
    original_atomic = module._atomic_write_bytes

    def fail_latest(path: Path, data: bytes) -> None:
        if path.name == "latest.json":
            raise OSError("simulated pointer failure")
        original_atomic(path, data)

    monkeypatch.setattr(module, "_atomic_write_bytes", fail_latest)
    second = writer(tmp_path, RUN_2, "bbbbbbbbbbbb")
    second.write_bytes("jobs/jobs.jsonl", b"new-valid")
    with pytest.raises(LatestPointerUpdateError) as caught:
        second.commit(completed_at=COMPLETED)
    assert caught.value.run_id == RUN_2
    assert second.state == "committed"
    assert (tmp_path / "latest.json").read_bytes() == latest_before
    assert load_manifest(tmp_path, RUN_2).collection_run_id == RUN_2
    assert load_latest(tmp_path).collection_run_id == RUN_1


def test_directory_publish_failure_exposes_no_partial_run(tmp_path: Path, monkeypatch) -> None:
    import scripts.data_collection.run_manifest as module

    instance = writer(tmp_path)
    instance.write_bytes("a.bin", b"partial")
    monkeypatch.setattr(module, "_publish_directory", lambda staging, final: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(OSError, match="disk"):
        instance.commit(completed_at=COMPLETED)
    assert not (tmp_path / "runs" / RUN_1).exists()
    instance.abort()


def test_artifact_tampering_is_detected(tmp_path: Path) -> None:
    commit_one(tmp_path)
    (tmp_path / "runs" / RUN_1 / "jobs" / "jobs.jsonl").write_bytes(b"tampered")
    with pytest.raises(RunManifestCorruptionError, match="verification"):
        load_manifest(tmp_path, RUN_1)


def test_missing_and_unlisted_artifacts_are_detected(tmp_path: Path) -> None:
    commit_one(tmp_path)
    artifact = tmp_path / "runs" / RUN_1 / "jobs" / "jobs.jsonl"
    artifact.unlink()
    with pytest.raises(RunManifestCorruptionError, match="missing"):
        load_manifest(tmp_path, RUN_1)

    # Restore a valid run in a new root for the unlisted-file case.
    other = tmp_path / "other"
    commit_one(other)
    (other / "runs" / RUN_1 / "extra.bin").write_bytes(b"extra")
    with pytest.raises(RunManifestCorruptionError, match="unlisted"):
        load_manifest(other, RUN_1)


def test_manifest_and_latest_tampering_are_detected(tmp_path: Path) -> None:
    commit_one(tmp_path)
    manifest_path = tmp_path / "runs" / RUN_1 / "manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload["collection_run_id"] = RUN_2
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(RunManifestCorruptionError):
        load_manifest(tmp_path, RUN_1)
    with pytest.raises(RunManifestCorruptionError, match="hash mismatch"):
        load_latest(tmp_path)


def test_latest_pointer_to_missing_manifest_is_reported_as_corruption(tmp_path: Path) -> None:
    commit_one(tmp_path)
    (tmp_path / "runs" / RUN_1 / "manifest.json").unlink()
    with pytest.raises(RunManifestCorruptionError, match="missing"):
        load_latest(tmp_path)


def test_committed_writer_rejects_more_writes_or_abort(tmp_path: Path) -> None:
    instance, _ = commit_one(tmp_path)
    with pytest.raises(RunManifestStateError):
        instance.write_bytes("later.bin", b"x")
    with pytest.raises(RunManifestStateError):
        instance.abort()


def test_import_has_no_global_writer_or_filesystem_side_effect(tmp_path: Path) -> None:
    import scripts.data_collection.run_manifest as module

    assert not any(isinstance(value, CollectionRunWriter) for value in vars(module).values())
    assert list(tmp_path.iterdir()) == []
