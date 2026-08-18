from __future__ import annotations

import pytest

from app.schemas.ai import ChatCompletionRequest, ChatMessage
from app.services import ai_hub


def test_ark_agent_plan_base_keeps_its_v3_prefix() -> None:
    provider = {
        "provider_type": "custom",
        "base_url": "https://ark.cn-beijing.volces.com/api/plan/v3",
    }

    assert ai_hub._chat_completion_endpoint(provider) == (
        "https://ark.cn-beijing.volces.com/api/plan/v3/chat/completions"
    )


def test_versioned_compatible_base_does_not_gain_an_extra_v1() -> None:
    provider = {
        "provider_type": "openai",
        "base_url": "https://example.test/compatible/v3/",
    }

    assert ai_hub._chat_completion_endpoint(provider) == (
        "https://example.test/compatible/v3/chat/completions"
    )


def test_openai_hostname_base_still_uses_v1() -> None:
    provider = {"provider_type": "openai", "base_url": "https://api.openai.com"}

    assert ai_hub._chat_completion_endpoint(provider) == (
        "https://api.openai.com/v1/chat/completions"
    )


def test_chat_proxy_rejects_embedding_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        ai_hub,
        "get_model",
        lambda _model_id: {
            "id": 2,
            "provider_id": 2,
            "model_id": "doubao-embedding-vision",
            "model_type": "embedding",
            "is_active": True,
        },
    )
    monkeypatch.setattr(
        ai_hub,
        "get_provider",
        lambda _provider_id: {"id": 2, "name": "doubao", "is_active": True},
    )
    request = ChatCompletionRequest(
        model_id=2,
        messages=[ChatMessage(role="user", content="hello")],
    )

    with pytest.raises(ValueError, match="不能用于聊天任务"):
        ai_hub._resolve_target(request)


def test_task_config_rejects_embedding_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        ai_hub,
        "get_model",
        lambda _model_id: {
            "id": 2,
            "model_id": "doubao-embedding-vision",
            "model_type": "embedding",
            "is_active": True,
        },
    )

    with pytest.raises(ValueError, match="需要 LLM/对话模型"):
        ai_hub.update_task_config("resume_extract", {"model_id": 2})
