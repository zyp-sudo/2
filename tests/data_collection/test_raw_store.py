"""Offline tests for content-addressed raw HTTP response storage."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.data_collection.adapters.base import AdapterRequest
from scripts.data_collection.contracts import RawDocument
from scripts.data_collection.raw_store import (
    RawStore,
    RawStoreCorruptionError,
    RawStoreValidationError,
)
from scripts.data_collection.transport import TransportResponse


FETCHED_AT = "2026-07-22T16:00:00+08:00"


def request(**changes) -> AdapterRequest:
    values = {
        "source_id": "meituan_careers",
        "stage": "page",
        "method": "POST",
        "url": "https://jobs.invalid/api",
        "page": 2,
    }
    values.update(changes)
    return AdapterRequest(**values)


def response(body: bytes = b'{"ok":true}', **changes) -> TransportResponse:
    values = {
        "status": 200,
        "headers": {"Content-Type": "application/json", "ETag": "abc"},
        "body": body,
        "final_url": "https://jobs.invalid/api?page=2",
    }
    values.update(changes)
    return TransportResponse(**values)


def test_store_uses_source_date_and_content_hash_layout(tmp_path: Path) -> None:
    stored = RawStore(tmp_path).store(request(), response(), fetched_at=FETCHED_AT)
    digest = RawDocument.compute_hash(b'{"ok":true}')
    assert stored.record_dir == tmp_path / "meituan_careers" / "2026" / "07" / "22" / digest
    assert (stored.record_dir / "body.bin").read_bytes() == b'{"ok":true}'
    assert (stored.record_dir / "metadata.json").is_file()


def test_binary_body_round_trips_exactly(tmp_path: Path) -> None:
    body = b"\x00\xff\r\nraw\x80"
    store = RawStore(tmp_path)
    saved = store.store(request(), response(body), fetched_at=FETCHED_AT)
    loaded = store.load("meituan_careers", "2026-07-22", saved.document.content_sha256)
    assert loaded.body == body
    assert loaded.to_transport_response().body == body


def test_replay_preserves_status_safe_headers_and_final_url(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    saved = store.store(
        request(),
        response(status=206, headers={"content-type": "text/html", "X-Test": "yes"}),
        fetched_at=FETCHED_AT,
    )
    replay = saved.to_transport_response()
    assert replay.status == 206
    assert replay.headers == {"content-type": "text/html", "X-Test": "yes"}
    assert replay.final_url == "https://jobs.invalid/api?page=2"


def test_document_contains_request_and_extra_metadata(tmp_path: Path) -> None:
    saved = RawStore(tmp_path).store(
        request(), response(), fetched_at=FETCHED_AT, metadata={"attempt": 2}
    )
    assert saved.document.source_id == "meituan_careers"
    assert saved.document.source_url == "https://jobs.invalid/api"
    assert saved.document.fetched_at == FETCHED_AT
    assert saved.document.content_type == "application/json"
    assert saved.document.metadata == {
        "request_method": "POST",
        "request_stage": "page",
        "request_page": 2,
        "final_url": "https://jobs.invalid/api?page=2",
        "extra": {"attempt": 2},
    }


def test_repeated_identical_content_is_idempotent(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    first = store.store(request(), response(), fetched_at=FETCHED_AT)
    metadata_before = (first.record_dir / "metadata.json").read_bytes()
    second = store.store(request(), response(status=201), fetched_at=FETCHED_AT)
    assert second.record_dir == first.record_dir
    assert second.document.http_status == 200
    assert (first.record_dir / "metadata.json").read_bytes() == metadata_before


def test_empty_body_is_stored_and_hashed(tmp_path: Path) -> None:
    saved = RawStore(tmp_path).store(request(), response(b""), fetched_at=FETCHED_AT)
    assert saved.body == b""
    assert saved.document.content_sha256 == RawDocument.compute_hash(b"")


@pytest.mark.parametrize("source_id", ["../escape", "a/b", "a\\b", ".", "..", "", " space"])
def test_unsafe_source_ids_are_rejected(tmp_path: Path, source_id: str) -> None:
    with pytest.raises(RawStoreValidationError):
        RawStore(tmp_path).store(request(source_id=source_id), response(), fetched_at=FETCHED_AT)


@pytest.mark.parametrize(
    "fetched_at",
    ["", "not-a-date", "2026-07-22T16:00:00", "2026-99-22T16:00:00+08:00"],
)
def test_invalid_or_naive_fetched_at_is_rejected(tmp_path: Path, fetched_at: str) -> None:
    with pytest.raises(RawStoreValidationError):
        RawStore(tmp_path).store(request(), response(), fetched_at=fetched_at)


def test_z_timestamp_is_accepted(tmp_path: Path) -> None:
    saved = RawStore(tmp_path).store(request(), response(), fetched_at="2026-07-22T08:00:00Z")
    assert saved.record_dir.parts[-4:-1] == ("2026", "07", "22")


@pytest.mark.parametrize("status", [True, 99, 600, "200"])
def test_invalid_http_status_is_rejected(tmp_path: Path, status: object) -> None:
    with pytest.raises(RawStoreValidationError):
        RawStore(tmp_path).store(request(), response(status=status), fetched_at=FETCHED_AT)  # type: ignore[arg-type]


def test_credential_headers_are_not_persisted(tmp_path: Path) -> None:
    headers = {
        "Content-Type": "text/plain",
        "Authorization": "Bearer secret",
        "cookie": "session=secret",
        "Set-Cookie": "session=new-secret",
        "X-API-Key": "key-secret",
        "X-Safe": "yes",
    }
    saved = RawStore(tmp_path).store(request(), response(headers=headers), fetched_at=FETCHED_AT)
    persisted = (saved.record_dir / "metadata.json").read_text(encoding="utf-8")
    assert "secret" not in persisted
    assert saved.document.headers == {"Content-Type": "text/plain", "X-Safe": "yes"}


def test_sensitive_url_query_values_are_redacted_and_fragment_removed(tmp_path: Path) -> None:
    req = request(url="https://jobs.invalid/api?api_key=secret&lang=zh#frag")
    resp = response(final_url="https://jobs.invalid/api?token=secret&ok=1#frag")
    saved = RawStore(tmp_path).store(req, resp, fetched_at=FETCHED_AT)
    text = (saved.record_dir / "metadata.json").read_text(encoding="utf-8")
    assert "secret" not in text
    assert "%5BREDACTED%5D" in text
    assert "#frag" not in text


def test_sensitive_extra_metadata_is_redacted_recursively(tmp_path: Path) -> None:
    saved = RawStore(tmp_path).store(
        request(),
        response(),
        fetched_at=FETCHED_AT,
        metadata={"nested": {"token": "secret", "safe": "ok"}},
    )
    assert saved.document.metadata["extra"] == {
        "nested": {"token": "[REDACTED]", "safe": "ok"}
    }


@pytest.mark.parametrize("metadata", [{"bad": float("nan")}, {"bad": {1, 2}}, {1: "bad"}])
def test_non_strict_json_metadata_is_rejected(tmp_path: Path, metadata: object) -> None:
    with pytest.raises(RawStoreValidationError):
        RawStore(tmp_path).store(request(), response(), fetched_at=FETCHED_AT, metadata=metadata)  # type: ignore[arg-type]


def test_body_tampering_is_detected(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    saved = store.store(request(), response(), fetched_at=FETCHED_AT)
    (saved.record_dir / "body.bin").write_bytes(b"tampered")
    with pytest.raises(RawStoreCorruptionError, match="hash mismatch"):
        store.load("meituan_careers", "2026-07-22", saved.document.content_sha256)


def test_metadata_tampering_is_detected(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    saved = store.store(request(), response(), fetched_at=FETCHED_AT)
    (saved.record_dir / "metadata.json").write_text("{bad json", encoding="utf-8")
    with pytest.raises(RawStoreCorruptionError, match="cannot be decoded"):
        store.load("meituan_careers", "2026-07-22", saved.document.content_sha256)


def test_tampered_timestamp_is_reported_as_corruption(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    saved = store.store(request(), response(), fetched_at=FETCHED_AT)
    metadata_path = saved.record_dir / "metadata.json"
    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    payload["document"]["fetched_at"] = "not-a-timestamp"
    metadata_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(RawStoreCorruptionError, match="timestamp"):
        store.load("meituan_careers", "2026-07-22", saved.document.content_sha256)


def test_incomplete_record_is_detected_and_not_overwritten(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    digest = RawDocument.compute_hash(response().body)
    record = tmp_path / "meituan_careers" / "2026" / "07" / "22" / digest
    record.mkdir(parents=True)
    (record / "body.bin").write_bytes(response().body)
    with pytest.raises(RawStoreCorruptionError, match="incomplete"):
        store.store(request(), response(), fetched_at=FETCHED_AT)
    assert not (record / "metadata.json").exists()


def test_missing_record_is_reported_as_corruption(tmp_path: Path) -> None:
    with pytest.raises(RawStoreCorruptionError, match="does not exist"):
        RawStore(tmp_path).load("meituan_careers", "2026-07-22", "0" * 64)


def test_invalid_load_identity_is_rejected_before_path_access(tmp_path: Path) -> None:
    store = RawStore(tmp_path)
    with pytest.raises(RawStoreValidationError):
        store.load("../escape", "2026-07-22", "0" * 64)
    with pytest.raises(RawStoreValidationError):
        store.load("source", "22-07-2026", "0" * 64)
    with pytest.raises(RawStoreValidationError):
        store.load("source", "2026-07-22", "ABC")


def test_publish_failure_leaves_no_committed_or_temp_record(tmp_path: Path, monkeypatch) -> None:
    import scripts.data_collection.raw_store as module

    original = module._write_bytes_sync
    calls = 0

    def fail_metadata(path: Path, data: bytes) -> None:
        nonlocal calls
        calls += 1
        if path.name == "metadata.json":
            raise OSError("simulated disk failure")
        original(path, data)

    monkeypatch.setattr(module, "_write_bytes_sync", fail_metadata)
    with pytest.raises(OSError, match="simulated"):
        RawStore(tmp_path).store(request(), response(), fetched_at=FETCHED_AT)
    digest = RawDocument.compute_hash(response().body)
    parent = tmp_path / "meituan_careers" / "2026" / "07" / "22"
    assert not (parent / digest).exists()
    assert list(parent.glob(".*.tmp")) == []
    assert calls == 2


def test_metadata_json_is_deterministic_and_strict(tmp_path: Path) -> None:
    saved = RawStore(tmp_path).store(
        request(), response(), fetched_at=FETCHED_AT, metadata={"z": 1, "a": 2}
    )
    raw = (saved.record_dir / "metadata.json").read_bytes()
    assert raw.endswith(b"\n")
    parsed = json.loads(raw)
    assert parsed["schema_version"] == 1
    assert b'"a":2' in raw and raw.index(b'"a":2') < raw.index(b'"z":1')


def test_constructor_and_import_do_not_create_root(tmp_path: Path) -> None:
    root = tmp_path / "not-created"
    store = RawStore(root)
    assert store.root == root.absolute()
    assert not root.exists()
    import scripts.data_collection.raw_store as module

    assert not any(isinstance(value, RawStore) for value in vars(module).values())
