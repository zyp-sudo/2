"""AI Hub — service layer: encryption, CRUD, and unified chat proxy."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import time
import uuid
from typing import AsyncIterator

import httpx
from cryptography.fernet import Fernet
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import engine
from app.schemas.ai import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatCompletionChoice,
    ChatCompletionUsage,
    ChatMessage,
)

logger = logging.getLogger(__name__)

_CHAT_MODEL_TYPES = {"chat", "completion", "llm", "vision", ""}


def _is_chat_model(model: dict) -> bool:
    """Return whether *model* can be used by the chat-completions proxy."""
    return str(model.get("model_type") or "").lower() in _CHAT_MODEL_TYPES

# ======================================================================
# Encryption helpers
# ======================================================================

_fernet: Fernet | None = None


def _get_fernet() -> Fernet:
    """Lazy-init a Fernet instance from a derived key.

    Key derivation priority:
    1. ``AI_ENCRYPTION_KEY`` env var (raw Fernet key, base64-encoded 32 bytes)
    2. Derived from ``JWT_SECRET`` via SHA-256 → base64
    """
    global _fernet
    if _fernet is not None:
        return _fernet

    settings = get_settings()
    raw = os.getenv("AI_ENCRYPTION_KEY", "")
    if raw and len(raw) >= 44:
        try:
            _fernet = Fernet(raw.encode() if len(raw) == 44 else base64.urlsafe_b64encode(raw.encode()[:32]))
            return _fernet
        except Exception:
            pass

    # Fallback: derive from JWT_SECRET
    secret = os.getenv("JWT_SECRET", "xh202621-dev-secret-change-in-production")
    key_bytes = hashlib.sha256(secret.encode()).digest()
    key_b64 = base64.urlsafe_b64encode(key_bytes)
    _fernet = Fernet(key_b64)
    return _fernet


def encrypt_api_key(plain: str) -> str:
    """Encrypt an API key string. Returns base64-encoded ciphertext."""
    return _get_fernet().encrypt(plain.encode()).decode()


def decrypt_api_key(encrypted: str) -> str:
    """Decrypt an API key string. Returns the original plaintext."""
    return _get_fernet().decrypt(encrypted.encode()).decode()


def mask_api_key(plain: str) -> str:
    """Return a masked preview of the key, e.g. ``sk-***abcd``."""
    if len(plain) <= 8:
        return plain[:2] + "***"
    return plain[:4] + "***" + plain[-4:]


# ======================================================================
# Usage logging
# ======================================================================


def log_usage(
    provider_id: int,
    provider_name: str,
    model_db_id: int,
    model_name: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    pricing_input: float | None = None,
    pricing_output: float | None = None,
    success: bool = True,
    error_message: str | None = None,
    request_type: str = "chat",
) -> None:
    """Log a single API call to the usage tables."""
    try:
        cost_in = None
        cost_out = None
        if pricing_input is not None and prompt_tokens > 0:
            cost_in = round(pricing_input * prompt_tokens / 1000, 8)
        if pricing_output is not None and completion_tokens > 0:
            cost_out = round(pricing_output * completion_tokens / 1000, 8)

        from datetime import datetime, timezone

        hour_bucket = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)

        with engine.connect() as conn:
            # Insert detail log
            conn.execute(
                text(
                    "INSERT INTO ai_usage_logs "
                    "(provider_id, provider_name, model_id, model_name, request_type, "
                    "prompt_tokens, completion_tokens, total_tokens, "
                    "estimated_cost_input, estimated_cost_output, success, error_message) "
                    "VALUES (:pid, :pn, :mid, :mn, :rt, :pt, :ct, :tt, :ci, :co, :ok, :err)"
                ),
                {
                    "pid": provider_id, "pn": provider_name,
                    "mid": model_db_id, "mn": model_name,
                    "rt": request_type,
                    "pt": prompt_tokens, "ct": completion_tokens, "tt": total_tokens,
                    "ci": cost_in, "co": cost_out,
                    "ok": success, "err": error_message[:500] if error_message else None,
                },
            )

            # Upsert hourly aggregate
            conn.execute(
                text(
                    "INSERT INTO ai_usage_hourly "
                    "(provider_id, provider_name, model_id, model_name, hour_bucket, "
                    "call_count, total_prompt_tokens, total_completion_tokens, total_tokens, "
                    "total_cost_input, total_cost_output, error_count) "
                    "VALUES (:pid, :pn, :mid, :mn, :hb, 1, :pt, :ct, :tt, :ci, :co, :ec) "
                    "ON DUPLICATE KEY UPDATE "
                    "call_count = call_count + 1, "
                    "total_prompt_tokens = total_prompt_tokens + :pt2, "
                    "total_completion_tokens = total_completion_tokens + :ct2, "
                    "total_tokens = total_tokens + :tt2, "
                    "total_cost_input = COALESCE(total_cost_input, 0) + COALESCE(:ci2, 0), "
                    "total_cost_output = COALESCE(total_cost_output, 0) + COALESCE(:co2, 0), "
                    "error_count = error_count + :ec2"
                ),
                {
                    "pid": provider_id, "pn": provider_name,
                    "mid": model_db_id, "mn": model_name,
                    "hb": hour_bucket,
                    "pt": prompt_tokens, "ct": completion_tokens, "tt": total_tokens,
                    "ci": cost_in, "co": cost_out,
                    "ec": 0 if success else 1,
                    "pt2": prompt_tokens, "ct2": completion_tokens, "tt2": total_tokens,
                    "ci2": cost_in, "co2": cost_out,
                    "ec2": 0 if success else 1,
                },
            )

            conn.commit()
    except Exception:
        logger.exception("Failed to log AI usage — non-fatal")


def get_task_configs() -> list[dict]:
    """Return all task-type configs with resolved model/provider info."""
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT t.*, m.model_id AS m_model_id, m.display_name AS m_display_name, "
                    "m.provider_id AS m_provider_id, p.name AS m_provider_name "
                    "FROM ai_task_config t "
                    "LEFT JOIN ai_models m ON m.id = t.model_id AND m.is_active = 1 "
                    "LEFT JOIN ai_providers p ON p.id = m.provider_id AND p.is_active = 1 "
                    "ORDER BY t.id"
                )
            ).fetchall()

        return [
            {
                "id": r.id,
                "task_type": r.task_type,
                "task_label": r.task_label or r.task_type,
                "model_id": r.model_id,
                "model_name": r.m_model_id,
                "model_display": r.m_display_name,
                "provider_name": r.m_provider_name,
                "fallback_provider_id": r.fallback_provider_id,
                "is_enabled": bool(r.is_enabled),
                "extra_config": r.extra_config,
            }
            for r in rows
        ]
    except Exception:
        logger.exception("Failed to load task configs")
        return []


def resolve_model_for_task(task_type: str) -> tuple[dict, dict] | None:
    """Resolve the preferred (provider_dict, model_dict) for a given task type.

    Falls back to auto-selecting the first active model with a configured key
    if no task-specific config exists.
    """
    # 1 — Try task-specific config
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT t.model_id, t.is_enabled "
                    "FROM ai_task_config t "
                    "WHERE t.task_type = :tt"
                ),
                {"tt": task_type},
            ).fetchone()

        if row and row.is_enabled and row.model_id:
            model = get_model(row.model_id)
            if model and model.get("is_active") and _is_chat_model(model):
                provider = get_provider(model["provider_id"])
                if provider and provider.get("is_active") and provider.get("api_key_configured"):
                    logger.info(
                        "Task '%s' → configured model %s/%s (id=%s)",
                        task_type, provider["name"], model["model_id"], model["id"],
                    )
                    return provider, model
                else:
                    logger.warning(
                        "Task '%s': configured model found but provider inactive or key missing — falling back",
                        task_type,
                    )
            elif model and not _is_chat_model(model):
                logger.warning(
                    "Task '%s': configured model %s has incompatible type %s — falling back",
                    task_type, model.get("model_id"), model.get("model_type"),
                )
    except Exception:
        logger.exception("Error resolving task model for '%s' — falling back", task_type)

    # 2 — Auto-select: first active provider with a valid key, first active chat model
    providers = get_providers(is_active=True, page_size=20)
    items: list[dict] = sorted(
        [p for p in providers["items"] if p.get("api_key_configured")],
        key=lambda p: p.get("sort_order", 99),
    )
    for p in items:
        models = get_models(provider_id=p["id"], is_active=True, page_size=20)
        for m in models["items"]:
            if _is_chat_model(m):
                logger.info(
                    "Task '%s' auto-selected: %s/%s (id=%s)",
                    task_type, p["name"], m["model_id"], m["id"],
                )
                return p, m

    return None


def update_task_config(task_type: str, data: dict) -> dict | None:
    """Update a task config."""
    selected_model_id = data.get("model_id")
    if selected_model_id is not None:
        selected_model = get_model(int(selected_model_id))
        if selected_model is None:
            raise ValueError(f"模型记录不存在: id={selected_model_id}")
        if not selected_model.get("is_active"):
            raise ValueError(f"模型「{selected_model.get('model_id')}」已被禁用")
        if not _is_chat_model(selected_model):
            raise ValueError(
                f"任务「{task_type}」需要 LLM/对话模型，"
                f"不能使用 {selected_model.get('model_type')} 模型「{selected_model.get('model_id')}」"
            )

    set_clauses = []
    params: dict = {"tt": task_type}
    field_map = {
        "model_id": "model_id",
        "fallback_provider_id": "fallback_provider_id",
        "is_enabled": "is_enabled",
        "task_label": "task_label",
    }
    for key, param in field_map.items():
        if key in data and data[key] is not None:
            set_clauses.append(f"{key} = :{param}")
            params[param] = data[key]
    if "extra_config" in data:
        set_clauses.append("extra_config = :extra")
        import json as _json
        params["extra"] = _json.dumps(data["extra_config"], ensure_ascii=False) if data["extra_config"] else None

    if not set_clauses:
        return None

    with engine.connect() as conn:
        conn.execute(
            text(f"UPDATE ai_task_config SET {', '.join(set_clauses)} WHERE task_type = :tt"),
            params,
        )
        conn.commit()

    # Return updated
    for c in get_task_configs():
        if c["task_type"] == task_type:
            return c
    return None


def get_usage_stats(days: int = 7) -> dict:
    """Return aggregated usage stats for the last N days."""
    try:
        with engine.connect() as conn:
            # Per-model summary
            models = conn.execute(
                text(
                    "SELECT "
                    "  COALESCE(provider_name, 'Unknown') AS provider, "
                    "  COALESCE(model_name, 'Unknown') AS model, "
                    "  SUM(total_prompt_tokens) AS prompt, "
                    "  SUM(total_completion_tokens) AS completion, "
                    "  SUM(total_tokens) AS total_tokens, "
                    "  SUM(call_count) AS calls, "
                    "  COALESCE(SUM(total_cost_input), 0) AS cost_in, "
                    "  COALESCE(SUM(total_cost_output), 0) AS cost_out, "
                    "  SUM(error_count) AS errors "
                    "FROM ai_usage_hourly "
                    "WHERE hour_bucket >= DATE_SUB(NOW(), INTERVAL :days DAY) "
                    "GROUP BY provider_name, model_name "
                    "ORDER BY total_tokens DESC"
                ),
                {"days": days},
            ).fetchall()

            # Daily totals
            daily = conn.execute(
                text(
                    "SELECT "
                    "  DATE(hour_bucket) AS dt, "
                    "  SUM(total_tokens) AS tokens, "
                    "  SUM(call_count) AS calls, "
                    "  COALESCE(SUM(total_cost_input + total_cost_output), 0) AS cost "
                    "FROM ai_usage_hourly "
                    "WHERE hour_bucket >= DATE_SUB(NOW(), INTERVAL :days DAY) "
                    "GROUP BY DATE(hour_bucket) "
                    "ORDER BY dt DESC"
                ),
                {"days": days},
            ).fetchall()

            # Overall totals
            overall = conn.execute(
                text(
                    "SELECT "
                    "  COALESCE(SUM(total_tokens), 0) AS total_tokens, "
                    "  COALESCE(SUM(call_count), 0) AS total_calls, "
                    "  COALESCE(SUM(total_cost_input + total_cost_output), 0) AS total_cost "
                    "FROM ai_usage_hourly "
                    "WHERE hour_bucket >= DATE_SUB(NOW(), INTERVAL :days DAY)"
                ),
                {"days": days},
            ).fetchone()

            return {
                "period_days": days,
                "total_tokens": int(overall.total_tokens) if overall else 0,
                "total_calls": int(overall.total_calls) if overall else 0,
                "total_cost": float(overall.total_cost) if overall else 0.0,
                "models": [
                    {
                        "provider": r.provider,
                        "model": r.model,
                        "prompt_tokens": int(r.prompt),
                        "completion_tokens": int(r.completion),
                        "total_tokens": int(r.total_tokens),
                        "calls": int(r.calls),
                        "cost_input": float(r.cost_in),
                        "cost_output": float(r.cost_out),
                        "errors": int(r.errors),
                    }
                    for r in models
                ],
                "daily": [
                    {
                        "date": str(r.dt),
                        "tokens": int(r.tokens),
                        "calls": int(r.calls),
                        "cost": float(r.cost),
                    }
                    for r in daily
                ],
            }
    except Exception:
        logger.exception("Failed to query AI usage stats")
        return {"error": "查询用量统计失败", "period_days": days, "total_tokens": 0, "total_calls": 0, "total_cost": 0, "models": [], "daily": []}


# ======================================================================
# Provider CRUD
# ======================================================================


def _provider_row_to_dict(row) -> dict:
    """Convert a DB row proxy to a dict for JSON serialization."""
    return {
        "id": row.id,
        "name": row.name,
        "provider_type": row.provider_type,
        "base_url": row.base_url,
        "api_key_encrypted": row.api_key_encrypted,
        "extra_config": row.extra_config,
        "is_active": bool(row.is_active),
        "description": row.description,
        "sort_order": row.sort_order,
        "created_at": str(row.created_at) if row.created_at else None,
        "updated_at": str(row.updated_at) if row.updated_at else None,
    }


def get_providers(
    *,
    is_active: bool | None = None,
    provider_type: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict:
    """Paginated list of providers."""
    conditions = []
    params: dict = {}

    if is_active is not None:
        conditions.append("p.is_active = :is_active")
        params["is_active"] = is_active
    if provider_type:
        conditions.append("p.provider_type = :ptype")
        params["ptype"] = provider_type
    if search:
        conditions.append("(p.name LIKE :search OR p.description LIKE :search)")
        params["search"] = f"%{search}%"

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    with engine.connect() as conn:
        total = conn.execute(
            text(f"SELECT COUNT(*) AS cnt FROM ai_providers p {where}"), params
        ).fetchone().cnt

        offset = (page - 1) * page_size
        rows = conn.execute(
            text(
                f"SELECT p.*, "
                f"(SELECT COUNT(*) FROM ai_models m WHERE m.provider_id = p.id) AS model_count "
                f"FROM ai_providers p {where} "
                f"ORDER BY p.sort_order, p.id "
                f"LIMIT :limit OFFSET :offset"
            ),
            {**params, "limit": page_size, "offset": offset},
        ).fetchall()

    items = []
    for r in rows:
        d = _provider_row_to_dict(r)
        d["model_count"] = r.model_count
        # Replace encrypted key with preview
        encrypted = d.pop("api_key_encrypted", None)
        d["api_key_configured"] = bool(encrypted)
        d["api_key_preview"] = ""
        if encrypted:
            try:
                plain = decrypt_api_key(encrypted)
                d["api_key_preview"] = mask_api_key(plain)
            except Exception:
                d["api_key_preview"] = "***（解密失败）"
        items.append(d)

    return {"total": total, "items": items}


def get_provider(provider_id: int) -> dict | None:
    """Get a single provider by id."""
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT p.*, (SELECT COUNT(*) FROM ai_models m WHERE m.provider_id = p.id) AS model_count "
                "FROM ai_providers p WHERE p.id = :pid"
            ),
            {"pid": provider_id},
        ).fetchone()

    if row is None:
        return None

    d = _provider_row_to_dict(row)
    d["model_count"] = row.model_count
    encrypted = d.pop("api_key_encrypted", None)
    d["api_key_configured"] = bool(encrypted)
    d["api_key_preview"] = ""
    if encrypted:
        try:
            plain = decrypt_api_key(encrypted)
            d["api_key_preview"] = mask_api_key(plain)
        except Exception:
            d["api_key_preview"] = "***（解密失败）"
    return d


def create_provider(data: dict) -> dict:
    """Insert a new provider. *data* must include an optional ``api_key`` plaintext."""
    api_key = data.pop("api_key", None)
    encrypted = encrypt_api_key(api_key) if api_key else None
    extra = data.get("extra_config")
    extra_json = json.dumps(extra, ensure_ascii=False) if extra else None

    with engine.connect() as conn:
        result = conn.execute(
            text(
                "INSERT INTO ai_providers (name, provider_type, base_url, api_key_encrypted, "
                "extra_config, description, sort_order) "
                "VALUES (:name, :ptype, :base_url, :enc, :extra, :desc, :sort)"
            ),
            {
                "name": data["name"],
                "ptype": data["provider_type"],
                "base_url": data.get("base_url"),
                "enc": encrypted,
                "extra": extra_json,
                "desc": data.get("description"),
                "sort": data.get("sort_order", 0),
            },
        )
        conn.commit()
        new_id = result.lastrowid

    return get_provider(new_id)


def update_provider(provider_id: int, data: dict) -> dict | None:
    """Update an existing provider. Only fields present in *data* are updated."""
    existing = get_provider(provider_id)
    if existing is None:
        return None

    set_clauses = []
    params: dict = {"pid": provider_id}

    field_map = {
        "name": "name",
        "provider_type": "ptype",
        "base_url": "base_url",
        "description": "desc",
        "sort_order": "sort",
        "is_active": "is_active",
    }

    for key, param in field_map.items():
        if key in data and data[key] is not None:
            set_clauses.append(f"{key} = :{param}")
            params[param] = data[key]

    if "api_key" in data and data["api_key"] is not None:
        if data["api_key"] == "":
            set_clauses.append("api_key_encrypted = NULL")
        else:
            set_clauses.append("api_key_encrypted = :enc")
            params["enc"] = encrypt_api_key(data["api_key"])

    if "extra_config" in data:
        extra = data["extra_config"]
        set_clauses.append("extra_config = :extra")
        params["extra"] = json.dumps(extra, ensure_ascii=False) if extra else None

    if not set_clauses:
        return existing

    with engine.connect() as conn:
        conn.execute(
            text(f"UPDATE ai_providers SET {', '.join(set_clauses)} WHERE id = :pid"),
            params,
        )
        conn.commit()

    return get_provider(provider_id)


def delete_provider(provider_id: int) -> bool:
    """Delete a provider and its models (CASCADE)."""
    with engine.connect() as conn:
        result = conn.execute(
            text("DELETE FROM ai_providers WHERE id = :pid"),
            {"pid": provider_id},
        )
        conn.commit()
        return result.rowcount > 0


def test_provider_connection(provider_id: int) -> dict:
    """Test connectivity to the provider's API.

    Sends a minimal models list request to verify the API key and base URL.
    """
    provider = get_provider(provider_id)
    if provider is None:
        return {"ok": False, "error": "供应商不存在"}

    if not provider["api_key_configured"]:
        return {"ok": False, "error": "未配置 API Key"}

    # Get the plaintext key
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT api_key_encrypted FROM ai_providers WHERE id = :pid"),
            {"pid": provider_id},
        ).fetchone()

    if not row or not row.api_key_encrypted:
        return {"ok": False, "error": "无法读取 API Key"}

    try:
        api_key = decrypt_api_key(row.api_key_encrypted)
    except Exception as exc:
        return {"ok": False, "error": f"API Key 解密失败: {exc}"}

    base_url = _openai_compatible_base(provider)

    settings = get_settings()
    timeout = settings.ai_proxy_timeout

    configured_models = get_models(provider_id=provider_id, is_active=True, page_size=200)["items"]
    chat_model = next((model for model in configured_models if _is_chat_model(model)), None)
    embedding_model = next(
        (model for model in configured_models if model.get("model_type") == "embedding"),
        None,
    )

    # Managed plans such as Volcengine Ark Agent Plan may not expose a useful
    # OpenAI-style model list. Test the configured chat model itself, which
    # verifies the base URL, key and model identifier in one small request.
    if chat_model:
        endpoint = _chat_completion_endpoint(provider)
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(
                    endpoint,
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={
                        "model": chat_model["model_id"],
                        "messages": [{"role": "user", "content": "只回复 OK"}],
                        "max_tokens": 8,
                        "stream": False,
                    },
                )
            if resp.status_code == 200:
                payload = resp.json()
                return {
                    "ok": True,
                    "status_code": 200,
                    "message": "连接成功，模型调用正常",
                    "model": payload.get("model") or chat_model["model_id"],
                }
            error_detail = resp.text[:500]
            return {
                "ok": False,
                "status_code": resp.status_code,
                "message": f"模型调用返回 HTTP {resp.status_code}: {error_detail}",
                "model": chat_model["model_id"],
            }
        except httpx.ConnectError:
            return {"ok": False, "error": f"无法连接到 {base_url}，请检查 base_url 和网络"}
        except httpx.TimeoutException:
            return {"ok": False, "error": f"连接 {base_url} 超时（{timeout}s）"}
        except Exception as exc:
            return {"ok": False, "error": f"模型连接测试异常: {exc}"}

    # Embedding-only plans often do not expose GET /models.  Test the actual
    # operation the user configured instead of reporting a misleading 404.
    if embedding_model:
        try:
            endpoint = base_url if base_url.endswith("/embeddings") else f"{base_url}/embeddings"
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(
                    endpoint,
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={
                        "model": embedding_model["model_id"],
                        "input": ["TalentMatch 连接测试"],
                        "encoding_format": "float",
                    },
                )
            if resp.status_code == 200:
                payload = resp.json()
                data = payload.get("data") or []
                vector = data[0].get("embedding") if data and isinstance(data[0], dict) else None
                if vector and isinstance(vector[0], list):
                    vector = vector[0]
                return {
                    "ok": bool(vector),
                    "status_code": 200,
                    "message": "Embedding 连接成功，已返回有效向量" if vector else "端点可达，但未返回有效向量",
                    "model": embedding_model["model_id"],
                    "dimension": len(vector) if isinstance(vector, list) else 0,
                }
            return {
                "ok": False,
                "status_code": resp.status_code,
                "message": f"Embedding 端点返回 HTTP {resp.status_code}",
            }
        except httpx.TimeoutException:
            return {"ok": False, "error": f"连接 {base_url} 超时（{timeout}s）"}
        except Exception as exc:
            return {"ok": False, "error": f"Embedding 连接测试异常: {exc}"}

    # Chat providers: try the standard models listing endpoint.
    try:
        with httpx.Client(timeout=timeout) as client:
            # Custom providers may use different path prefix
            test_url = (
                base_url.rstrip("/") + "/models"
                if provider.get("provider_type") == "custom"
                else f"{base_url.rstrip('/')}/v1/models"
            )
            resp = client.get(
                test_url,
                headers={"Authorization": f"Bearer {api_key}"},
            )
            if resp.status_code in (200, 401, 403):
                # 200 = auth ok; 401/403 = auth failed but endpoint exists
                ok = resp.status_code == 200
                return {
                    "ok": ok,
                    "status_code": resp.status_code,
                    "message": "连接成功，认证通过" if ok else f"端点可达但认证失败（HTTP {resp.status_code}）",
                    "models_available": resp.json().get("data", [])[:5] if ok else [],
                }
            return {
                "ok": False,
                "status_code": resp.status_code,
                "message": f"端点返回异常状态码 HTTP {resp.status_code}",
            }
    except httpx.ConnectError:
        return {"ok": False, "error": f"无法连接到 {base_url}，请检查 base_url 和网络"}
    except httpx.TimeoutException:
        return {"ok": False, "error": f"连接 {base_url} 超时（{timeout}s）"}
    except Exception as exc:
        return {"ok": False, "error": f"连接测试异常: {exc}"}


# ======================================================================
# Model CRUD
# ======================================================================


def _model_row_to_dict(row, provider_name: str = "", provider_type: str = "") -> dict:
    return {
        "id": row.id,
        "provider_id": row.provider_id,
        "provider_name": provider_name,
        "provider_type": provider_type,
        "model_id": row.model_id,
        "display_name": row.display_name,
        "model_type": row.model_type,
        "max_input_tokens": row.max_input_tokens,
        "max_output_tokens": row.max_output_tokens,
        "supports_vision": bool(row.supports_vision),
        "supports_tools": bool(row.supports_tools),
        "supports_streaming": bool(row.supports_streaming),
        "pricing_input_per_1k": row.pricing_input_per_1k,
        "pricing_output_per_1k": row.pricing_output_per_1k,
        "extra_params": row.extra_params,
        "is_active": bool(row.is_active),
        "sort_order": row.sort_order,
        "created_at": str(row.created_at) if row.created_at else None,
        "updated_at": str(row.updated_at) if row.updated_at else None,
    }


def get_models(
    *,
    provider_id: int | None = None,
    model_type: str | None = None,
    is_active: bool | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict:
    """Paginated list of models, optionally filtered."""
    conditions = []
    params: dict = {}

    if provider_id is not None:
        conditions.append("m.provider_id = :pid")
        params["pid"] = provider_id
    if model_type:
        conditions.append("m.model_type = :mtype")
        params["mtype"] = model_type
    if is_active is not None:
        conditions.append("m.is_active = :is_active")
        params["is_active"] = is_active

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    with engine.connect() as conn:
        total = conn.execute(
            text(f"SELECT COUNT(*) AS cnt FROM ai_models m {where}"), params
        ).fetchone().cnt

        offset = (page - 1) * page_size
        rows = conn.execute(
            text(
                f"SELECT m.*, p.name AS provider_name, p.provider_type "
                f"FROM ai_models m "
                f"LEFT JOIN ai_providers p ON p.id = m.provider_id "
                f"{where} "
                f"ORDER BY m.sort_order, m.id "
                f"LIMIT :limit OFFSET :offset"
            ),
            {**params, "limit": page_size, "offset": offset},
        ).fetchall()

    items = [
        _model_row_to_dict(r, provider_name=r.provider_name or "", provider_type=r.provider_type or "")
        for r in rows
    ]
    return {"total": total, "items": items}


def get_model(model_id: int) -> dict | None:
    """Get a single model by its DB id."""
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT m.*, p.name AS provider_name, p.provider_type "
                "FROM ai_models m "
                "LEFT JOIN ai_providers p ON p.id = m.provider_id "
                "WHERE m.id = :mid"
            ),
            {"mid": model_id},
        ).fetchone()

    if row is None:
        return None

    return _model_row_to_dict(row, provider_name=row.provider_name or "", provider_type=row.provider_type or "")


def create_model(data: dict, provider_id: int) -> dict:
    """Insert a new model under the given provider."""
    extra = data.get("extra_params")
    extra_json = json.dumps(extra, ensure_ascii=False) if extra else None

    with engine.connect() as conn:
        result = conn.execute(
            text(
                "INSERT INTO ai_models (provider_id, model_id, display_name, model_type, "
                "max_input_tokens, max_output_tokens, supports_vision, supports_tools, "
                "supports_streaming, pricing_input_per_1k, pricing_output_per_1k, "
                "extra_params, sort_order) "
                "VALUES (:pid, :mid, :dname, :mtype, :max_in, :max_out, :vision, "
                ":tools, :stream, :price_in, :price_out, :extra, :sort)"
            ),
            {
                "pid": provider_id,
                "mid": data["model_id"],
                "dname": data.get("display_name"),
                "mtype": data.get("model_type", "llm"),
                "max_in": data.get("max_input_tokens"),
                "max_out": data.get("max_output_tokens"),
                "vision": data.get("supports_vision", False),
                "tools": data.get("supports_tools", False),
                "stream": data.get("supports_streaming", True),
                "price_in": data.get("pricing_input_per_1k"),
                "price_out": data.get("pricing_output_per_1k"),
                "extra": extra_json,
                "sort": data.get("sort_order", 0),
            },
        )
        conn.commit()
        new_id = result.lastrowid

    return get_model(new_id)


def update_model(model_db_id: int, data: dict) -> dict | None:
    """Update an existing model."""
    existing = get_model(model_db_id)
    if existing is None:
        return None

    set_clauses = []
    params: dict = {"mid": model_db_id}

    field_map = {
        "model_id": "model_id",
        "display_name": "dname",
        "model_type": "mtype",
        "max_input_tokens": "max_in",
        "max_output_tokens": "max_out",
        "supports_vision": "vision",
        "supports_tools": "tools",
        "supports_streaming": "stream",
        "pricing_input_per_1k": "price_in",
        "pricing_output_per_1k": "price_out",
        "sort_order": "sort",
        "is_active": "is_active",
    }

    for key, param in field_map.items():
        if key in data and data[key] is not None:
            set_clauses.append(f"{key} = :{param}")
            params[param] = data[key]

    if "extra_params" in data:
        extra = data["extra_params"]
        set_clauses.append("extra_params = :extra")
        params["extra"] = json.dumps(extra, ensure_ascii=False) if extra else None

    if not set_clauses:
        return existing

    with engine.connect() as conn:
        conn.execute(
            text(f"UPDATE ai_models SET {', '.join(set_clauses)} WHERE id = :mid"),
            params,
        )
        conn.commit()

    return get_model(model_db_id)


def delete_model(model_db_id: int) -> bool:
    """Delete a model."""
    with engine.connect() as conn:
        result = conn.execute(
            text("DELETE FROM ai_models WHERE id = :mid"),
            {"mid": model_db_id},
        )
        conn.commit()
        return result.rowcount > 0


# ======================================================================
# Unified Chat Completion Proxy
# ======================================================================


def _resolve_target(req: ChatCompletionRequest) -> tuple[dict, dict]:
    """Resolve provider + model from the request.

    Returns ``(provider_dict, model_dict)``.
    Raises ``ValueError`` when resolution fails.
    """
    provider_dict: dict | None = None
    model_dict: dict | None = None

    # Priority: model_id (DB id) > model_name + provider_id
    if req.model_id:
        model_dict = get_model(req.model_id)
        if model_dict is None:
            raise ValueError(f"模型记录不存在: id={req.model_id}")
        provider_dict = get_provider(model_dict["provider_id"])
    elif req.model_name and req.provider_id:
        provider_dict = get_provider(req.provider_id)
        if provider_dict is None:
            raise ValueError(f"供应商不存在: id={req.provider_id}")
        # Look up model by name under this provider
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT m.*, p.name AS provider_name, p.provider_type "
                    "FROM ai_models m "
                    "LEFT JOIN ai_providers p ON p.id = m.provider_id "
                    "WHERE m.provider_id = :pid AND m.model_id = :mid AND m.is_active = 1"
                ),
                {"pid": req.provider_id, "mid": req.model_name},
            ).fetchone()
        if row is None:
            raise ValueError(f"供应商 {provider_dict['name']} 下未找到模型: {req.model_name}")
        model_dict = _model_row_to_dict(
            row, provider_name=row.provider_name or "", provider_type=row.provider_type or ""
        )
    else:
        raise ValueError("请指定 model_id（模型记录 ID）或 provider_id + model_name")

    if provider_dict is None:
        raise ValueError("无法解析供应商信息")

    if not provider_dict.get("is_active"):
        raise ValueError(f"供应商「{provider_dict['name']}」已被禁用")

    if not model_dict.get("is_active"):
        raise ValueError(f"模型「{model_dict.get('model_id')}」已被禁用")

    if not _is_chat_model(model_dict):
        raise ValueError(
            f"模型「{model_dict.get('model_id')}」类型为 {model_dict.get('model_type')}，"
            "不能用于聊天任务；请选择 LLM/对话模型"
        )

    return provider_dict, model_dict


def _get_api_key(provider_id: int) -> str:
    """Fetch and decrypt the API key for a provider."""
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT api_key_encrypted FROM ai_providers WHERE id = :pid"),
            {"pid": provider_id},
        ).fetchone()

    if not row or not row.api_key_encrypted:
        raise ValueError("供应商未配置 API Key")

    return decrypt_api_key(row.api_key_encrypted)


def _openai_compatible_base(provider: dict) -> str:
    """Return the OpenAI-compatible base URL for a configured provider.

    DeepSeek exposes both OpenAI and Anthropic protocol roots.  The AI Hub
    speaks OpenAI format, so an accidentally selected ``/anthropic`` root
    must be normalized instead of having ``/v1/chat/completions`` appended.
    """
    base_url = (provider.get("base_url") or "").rstrip("/")
    if not base_url:
        defaults = {
            "openai": "https://api.openai.com",
            "deepseek": "https://api.deepseek.com",
            "anthropic": "https://api.anthropic.com",
            "google": "https://generativelanguage.googleapis.com",
            "ollama": "http://localhost:11434",
        }
        base_url = defaults.get(provider.get("provider_type", ""), "")
    if provider.get("provider_type") == "deepseek" and base_url.endswith("/anthropic"):
        base_url = base_url[: -len("/anthropic")]
    return base_url


def _chat_completion_endpoint(provider: dict) -> str:
    """Build a chat-completions URL without duplicating a version segment.

    OpenAI's hostname-only base needs ``/v1``.  Compatible services commonly
    provide a versioned base already, for example Ark Agent Plan's
    ``.../api/plan/v3``; those receive only ``/chat/completions``.
    """
    base_url = _openai_compatible_base(provider).rstrip("/")
    if not base_url:
        return ""
    if base_url.endswith("/chat/completions"):
        return base_url
    if provider.get("provider_type") == "custom" or re.search(r"/v\d+$", base_url):
        return f"{base_url}/chat/completions"
    return f"{base_url}/v1/chat/completions"


def _embedding_target() -> tuple[dict, dict] | None:
    """Resolve the first active, keyed embedding model."""
    providers = get_providers(is_active=True, page_size=200)
    for provider in sorted(providers["items"], key=lambda item: (item.get("sort_order", 0), item["id"])):
        if not provider.get("api_key_configured"):
            continue
        models = get_models(
            provider_id=provider["id"],
            model_type="embedding",
            is_active=True,
            page_size=200,
        )
        if models["items"]:
            return provider, models["items"][0]
    return None


def _normalize_embedding_dimension(vector: list[float], target_dimension: int | None) -> list[float]:
    if not target_dimension or len(vector) == target_dimension:
        return vector
    projected = [0.0] * target_dimension
    for index, value in enumerate(vector):
        projected[index % target_dimension] += float(value)
    norm = sum(value * value for value in projected) ** 0.5 or 1.0
    return [value / norm for value in projected]


def embed_text(text_value: str, target_dimension: int | None = None) -> tuple[list[float], str]:
    """Generate an embedding using the configured embedding model.

    The response is projected deterministically when the existing Milvus
    collection uses a smaller fixed dimension, preserving collection
    compatibility while replacing feature hashing with semantic vectors.
    """
    target = _embedding_target()
    if target is None:
        raise ValueError("未配置可用的 Embedding 模型")
    provider, model = target
    base_url = _openai_compatible_base(provider)
    if not base_url:
        raise ValueError(f"供应商 {provider['name']} 未配置 base_url")
    endpoint = base_url if base_url.endswith("/embeddings") else f"{base_url}/embeddings"
    api_key = _get_api_key(provider["id"])
    body = {
        "model": model["model_id"],
        "input": [text_value],
        "encoding_format": "float",
    }
    timeout = httpx.Timeout(get_settings().ai_proxy_timeout, connect=10.0)
    with httpx.Client(timeout=timeout) as client:
        response = client.post(
            endpoint,
            json=body,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        )
    if response.status_code != 200:
        raise ValueError(f"Embedding 上游返回 HTTP {response.status_code}: {response.text[:240]}")
    payload = response.json()
    data = payload.get("data") or []
    vector = data[0].get("embedding") if data and isinstance(data[0], dict) else None
    if vector and isinstance(vector[0], list):
        vector = vector[0]
    if not isinstance(vector, list) or not vector:
        raise ValueError("Embedding 上游未返回有效向量")
    normalized = _normalize_embedding_dimension([float(value) for value in vector], target_dimension)
    return normalized, f"{provider['name']}/{model['model_id']}"


async def proxy_chat_completion(req: ChatCompletionRequest) -> ChatCompletionResponse:
    """Send a chat completion request to the resolved provider and return the response.

    Supports streaming via the returned response object — callers should
    use ``proxy_chat_completion_stream`` for SSE streaming.
    """
    provider, model = _resolve_target(req)
    api_key = _get_api_key(provider["id"])
    base_url = _openai_compatible_base(provider)

    if not base_url:
        raise ValueError(f"供应商 {provider['name']} 未配置 base_url，且无默认地址")

    model_name = model["model_id"]

    # Build request body (OpenAI-compatible)
    body: dict = {
        "model": model_name,
        "messages": [{"role": m.role, "content": m.content} for m in req.messages],
    }
    if req.temperature is not None:
        body["temperature"] = req.temperature
    if req.max_tokens is not None:
        body["max_tokens"] = req.max_tokens
    if req.top_p is not None:
        body["top_p"] = req.top_p
    if req.stream:
        body["stream"] = True

    # Merge extra params from model config
    if model.get("extra_params"):
        for k, v in model["extra_params"].items():
            if k not in body:
                body[k] = v

    # Merge extra_body from request
    if req.extra_body:
        body.update(req.extra_body)

    settings = get_settings()
    timeout = httpx.Timeout(settings.ai_proxy_timeout, connect=10.0)

    endpoint = _chat_completion_endpoint(provider)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    logger.info(
        "AI proxy: %s/%s → %s (stream=%s)",
        provider["name"], model_name, endpoint, req.stream,
    )

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(endpoint, json=body, headers=headers)

        if resp.status_code != 200:
            error_detail = resp.text[:500]
            logger.error("AI proxy error %s: %s", resp.status_code, error_detail)
            # Log failed call
            log_usage(
                provider_id=provider["id"], provider_name=provider["name"],
                model_db_id=model["id"], model_name=model_name,
                prompt_tokens=0, completion_tokens=0, total_tokens=0,
                success=False, error_message=error_detail,
            )
            raise ValueError(f"上游 API 返回错误 HTTP {resp.status_code}: {error_detail}")

        data = resp.json()

    choices = []
    for c in data.get("choices", []):
        msg = c.get("message", {})
        choices.append(
            ChatCompletionChoice(
                index=c.get("index", 0),
                message=ChatMessage(
                    role=msg.get("role", "assistant"),
                    content=msg.get("content", ""),
                ),
                finish_reason=c.get("finish_reason"),
            )
        )

    usage_raw = data.get("usage", {}) or {}
    prompt_tokens = usage_raw.get("prompt_tokens") or 0
    completion_tokens = usage_raw.get("completion_tokens") or 0
    total_tokens = usage_raw.get("total_tokens") or 0
    usage = ChatCompletionUsage(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
    )

    # Log successful usage
    log_usage(
        provider_id=provider["id"], provider_name=provider["name"],
        model_db_id=model["id"], model_name=model_name,
        prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        pricing_input=model.get("pricing_input_per_1k"),
        pricing_output=model.get("pricing_output_per_1k"),
        success=True,
    )

    return ChatCompletionResponse(
        id=data.get("id", f"chatcmpl-{uuid.uuid4().hex[:12]}"),
        created=data.get("created", int(time.time())),
        model=data.get("model", model_name),
        provider=provider["name"],
        choices=choices,
        usage=usage,
    )


async def proxy_chat_completion_stream(req: ChatCompletionRequest) -> AsyncIterator[str]:
    """Stream SSE chunks from the upstream provider.

    Yields raw SSE lines that can be wrapped in a ``StreamingResponse``.
    """
    provider, model = _resolve_target(req)
    api_key = _get_api_key(provider["id"])
    base_url = _openai_compatible_base(provider)

    model_name = model["model_id"]

    body: dict = {
        "model": model_name,
        "messages": [{"role": m.role, "content": m.content} for m in req.messages],
        "stream": True,
    }
    if req.temperature is not None:
        body["temperature"] = req.temperature
    if req.max_tokens is not None:
        body["max_tokens"] = req.max_tokens
    if req.top_p is not None:
        body["top_p"] = req.top_p
    if model.get("extra_params"):
        for k, v in model["extra_params"].items():
            if k not in body:
                body[k] = v
    if req.extra_body:
        body.update(req.extra_body)

    settings = get_settings()
    timeout = httpx.Timeout(settings.ai_proxy_timeout, connect=10.0)
    endpoint = _chat_completion_endpoint(provider)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    logger.info(
        "AI proxy stream: %s/%s → %s",
        provider["name"], model_name, endpoint,
    )

    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream("POST", endpoint, json=body, headers=headers) as resp:
            if resp.status_code != 200:
                error_body = await resp.aread()
                error_detail = error_body.decode()[:500]
                logger.error("AI proxy stream error %s: %s", resp.status_code, error_detail)
                yield f"data: {{\"error\": \"上游 API 返回错误 HTTP {resp.status_code}\"}}\n\n"
                yield "data: [DONE]\n\n"
                return

            async for line in resp.aiter_lines():
                yield line + "\n"


# ======================================================================
# Health
# ======================================================================


def ai_health() -> dict:
    """Return AI Hub health summary."""
    with engine.connect() as conn:
        tp = conn.execute(text("SELECT COUNT(*) AS cnt FROM ai_providers")).fetchone().cnt
        ta = conn.execute(text("SELECT COUNT(*) AS cnt FROM ai_providers WHERE is_active = 1")).fetchone().cnt
        tm = conn.execute(text("SELECT COUNT(*) AS cnt FROM ai_models")).fetchone().cnt
        ma = conn.execute(text("SELECT COUNT(*) AS cnt FROM ai_models WHERE is_active = 1")).fetchone().cnt

    return {
        "status": "ok",
        "total_providers": tp,
        "active_providers": ta,
        "total_models": tm,
        "active_models": ma,
    }
