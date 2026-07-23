from __future__ import annotations

import asyncio

from app.services import log_service


def test_stream_logs_delivers_lines_appended_after_connection(tmp_path, monkeypatch):
    log_path = tmp_path / "app.log"
    log_path.write_text("", encoding="utf-8")
    monkeypatch.setattr(log_service, "_LOG_FILE", str(log_path))

    async def scenario() -> str:
        stream = log_service.stream_logs()
        pending = asyncio.create_task(anext(stream))
        await asyncio.sleep(0.1)
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(
                "2026-07-23 16:00:00  INFO     app.core.middleware  "
                "GET 200 /api/health?stream_test=1\n"
            )
            handle.flush()
        try:
            return await asyncio.wait_for(pending, timeout=2)
        finally:
            await stream.aclose()

    event = asyncio.run(scenario())
    assert event.startswith("data: ")
    assert "stream_test=1" in event


def test_stream_logs_follows_replaced_log_file(tmp_path, monkeypatch):
    log_path = tmp_path / "app.log"
    rotated_path = tmp_path / "app.log.1"
    log_path.write_text("", encoding="utf-8")
    monkeypatch.setattr(log_service, "_LOG_FILE", str(log_path))

    async def scenario() -> str:
        stream = log_service.stream_logs()
        pending = asyncio.create_task(anext(stream))
        await asyncio.sleep(0.1)
        log_path.replace(rotated_path)
        log_path.write_text(
            "2026-07-23 16:00:01  INFO     app.core.middleware  "
            "GET 200 /api/health?rotation_test=1\n",
            encoding="utf-8",
        )
        try:
            return await asyncio.wait_for(pending, timeout=2)
        finally:
            await stream.aclose()

    event = asyncio.run(scenario())
    assert "rotation_test=1" in event
