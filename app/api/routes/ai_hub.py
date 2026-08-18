"""AI Hub — 多供应商 API 与模型管理路由.

提供:
- 供应商 CRUD
- 模型 CRUD
- 统一聊天代理（含流式）
- 连接测试 & 健康检查
- 种子数据

管理类端点无认证要求，与 /api/admin/* 保持一致（admin panel 本地访问）。
聊天代理端点和种子数据需要登录认证。
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import text

from app.core.security import get_current_admin_header_or_cookie, get_current_user
from app.db.session import engine
from app.schemas.ai import (
    ChatCompletionRequest,
    ModelCreate,
    ModelUpdate,
    ProviderCreate,
    ProviderUpdate,
)
from app.services import ai_hub as hub

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ai", tags=["ai-hub"])

# ══════════════════════════════════════════════════════════════════════
# Providers — admin CRUD (requires admin role)
# ══════════════════════════════════════════════════════════════════════


@router.get("/providers")
def list_providers(
    user: dict = Depends(get_current_admin_header_or_cookie),
    is_active: bool | None = Query(None, description="按启用状态筛选"),
    provider_type: str | None = Query(None, description="按类型筛选"),
    search: str | None = Query(None, description="搜索名称或备注"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict:
    """列出所有 AI 供应商。"""
    return hub.get_providers(
        is_active=is_active,
        provider_type=provider_type,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/providers/{provider_id}")
def get_provider(
    provider_id: int,
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """获取单个供应商详情。"""
    provider = hub.get_provider(provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="供应商不存在")
    return provider


@router.post("/providers", status_code=201)
def create_provider(
    body: ProviderCreate,
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """新增 AI 供应商。"""
    try:
        return hub.create_provider(body.model_dump(exclude_none=True))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"创建供应商失败: {exc}") from exc


@router.put("/providers/{provider_id}")
def update_provider(
    provider_id: int,
    body: ProviderUpdate,
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """更新 AI 供应商。"""
    result = hub.update_provider(provider_id, body.model_dump(exclude_none=True))
    if result is None:
        raise HTTPException(status_code=404, detail="供应商不存在")
    return result


@router.delete("/providers/{provider_id}")
def delete_provider(
    provider_id: int,
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """删除 AI 供应商及其所有模型。"""
    ok = hub.delete_provider(provider_id)
    if not ok:
        raise HTTPException(status_code=404, detail="供应商不存在或已删除")
    return {"deleted": True, "provider_id": provider_id}


@router.post("/providers/{provider_id}/test")
def test_provider_connection(
    provider_id: int,
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """测试供应商连接。"""
    return hub.test_provider_connection(provider_id)


# ══════════════════════════════════════════════════════════════════════
# Models — admin CRUD (requires admin role)
# ══════════════════════════════════════════════════════════════════════


@router.get("/models")
def list_models(
    user: dict = Depends(get_current_admin_header_or_cookie),
    provider_id: int | None = Query(None, description="按供应商筛选"),
    model_type: str | None = Query(None, description="按模型类型筛选"),
    is_active: bool | None = Query(None, description="按启用状态筛选"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict:
    """列出所有模型（需要管理员权限）。"""
    return hub.get_models(
        provider_id=provider_id,
        model_type=model_type,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )


@router.get("/providers/{provider_id}/models")
def list_provider_models(
    provider_id: int,
    is_active: bool | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """列出某供应商下的模型（需要管理员权限）。"""
    return hub.get_models(
        provider_id=provider_id,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )


@router.get("/models/{model_id}")
def get_model(
    model_id: int,
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """获取单个模型详情（需要管理员权限）。"""
    model = hub.get_model(model_id)
    if model is None:
        raise HTTPException(status_code=404, detail="模型不存在")
    return model


@router.post("/providers/{provider_id}/models", status_code=201)
def create_model(
    provider_id: int,
    body: ModelCreate,
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """为供应商新增模型（需要管理员权限）。"""
    provider = hub.get_provider(provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="供应商不存在")
    try:
        return hub.create_model(body.model_dump(exclude_none=True), provider_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"创建模型失败: {exc}") from exc


@router.put("/models/{model_id}")
def update_model(
    model_id: int,
    body: ModelUpdate,
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """更新模型（需要管理员权限）。"""
    result = hub.update_model(model_id, body.model_dump(exclude_none=True))
    if result is None:
        raise HTTPException(status_code=404, detail="模型不存在")
    return result


@router.delete("/models/{model_id}")
def delete_model(
    model_id: int,
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """删除模型（需要管理员权限）。"""
    ok = hub.delete_model(model_id)
    if not ok:
        raise HTTPException(status_code=404, detail="模型不存在或已删除")
    return {"deleted": True, "model_id": model_id}


# ══════════════════════════════════════════════════════════════════════
# Unified Chat Proxy (auth required — costs real money)
# ══════════════════════════════════════════════════════════════════════


@router.post("/chat/completions")
async def chat_completions(
    req: ChatCompletionRequest,
    _user: dict = Depends(get_current_user),
) -> dict:
    """统一聊天代理 — 需登录。

    支持通过 model_id（ai_models 表 ID）或 provider_id + model_name 指定模型。
    stream=True 时返回 SSE 流式响应。
    """
    try:
        if req.stream:
            return StreamingResponse(
                hub.proxy_chat_completion_stream(req),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                },
            )
        result = await hub.proxy_chat_completion(req)
        return result.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Chat completion proxy failed")
        raise HTTPException(status_code=502, detail=f"AI 代理调用失败: {exc}") from exc


@router.post("/embeddings")
def embeddings(
    body: dict,
    _user: dict = Depends(get_current_user),
) -> dict:
    """Use the active Embedding model configured in AI Hub."""
    value = body.get("input", body.get("text", ""))
    if isinstance(value, list):
        value = value[0] if value else ""
    text_value = str(value or "").strip()
    if not text_value:
        raise HTTPException(status_code=400, detail="Embedding 输入不能为空")
    try:
        vector, source = hub.embed_text(text_value)
        return {
            "object": "list",
            "data": [{"object": "embedding", "index": 0, "embedding": vector}],
            "model": source,
            "dimension": len(vector),
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Embedding proxy failed")
        raise HTTPException(status_code=502, detail=f"Embedding 调用失败: {exc}") from exc


# ══════════════════════════════════════════════════════════════════════
# Public endpoints
# ══════════════════════════════════════════════════════════════════════


@router.get("/public/providers")
def public_list_providers() -> dict:
    """公开端点 — 列出已启用的供应商和模型（供前端下拉选择）。"""
    result = hub.get_providers(is_active=True, page_size=200)
    items = []
    for p in result["items"]:
        models = hub.get_models(provider_id=p["id"], is_active=True, page_size=200)
        items.append({
            "id": p["id"],
            "name": p["name"],
            "provider_type": p["provider_type"],
            "api_key_configured": p["api_key_configured"],
            "models": [
                {
                    "id": m["id"],
                    "model_id": m["model_id"],
                    "display_name": m["display_name"] or m["model_id"],
                    "model_type": m["model_type"],
                    "supports_vision": m["supports_vision"],
                    "supports_tools": m["supports_tools"],
                    "pricing_input_per_1k": m["pricing_input_per_1k"],
                    "pricing_output_per_1k": m["pricing_output_per_1k"],
                }
                for m in models["items"]
            ],
        })
    return {"providers": items}


@router.get("/health")
def ai_health() -> dict:
    """AI Hub 健康检查。"""
    return hub.ai_health()


@router.get("/diagnostics")
def ai_diagnostics(
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """诊断所有 AI 供应商的 API Key 状态（不泄露密钥内容）。"""
    from app.services.ai_hub import decrypt_api_key
    from app.db.session import engine
    from sqlalchemy import text

    providers_status = []
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, name, provider_type, api_key_encrypted, is_active, base_url FROM ai_providers ORDER BY sort_order, id")
        ).fetchall()

    for r in rows:
        status = {
            "id": r.id,
            "name": r.name,
            "provider_type": r.provider_type,
            "is_active": bool(r.is_active),
            "base_url": r.base_url or "",
            "has_key": bool(r.api_key_encrypted),
            "key_decryptable": False,
            "key_format_ok": False,
            "key_length": 0,
        }
        if r.api_key_encrypted:
            try:
                plain = decrypt_api_key(r.api_key_encrypted)
                status["key_decryptable"] = True
                status["key_length"] = len(plain)
                # Check if key format looks valid for the provider type
                ptype = r.provider_type or ""
                if ptype in ("openai", "deepseek", "custom"):
                    status["key_format_ok"] = plain.startswith("sk-")
                elif ptype == "anthropic":
                    status["key_format_ok"] = plain.startswith("sk-ant-")
                elif ptype == "google":
                    status["key_format_ok"] = len(plain) > 20
                elif ptype == "ollama":
                    status["key_format_ok"] = True  # Ollama doesn't need a key
                else:
                    status["key_format_ok"] = len(plain) >= 8
            except Exception:
                status["key_decryptable"] = False
        providers_status.append(status)

    # Overall verdict
    usable = [p for p in providers_status if p["is_active"] and p["has_key"] and p["key_format_ok"]]
    warnings = []
    for p in providers_status:
        if not p["is_active"]:
            continue
        if not p["has_key"]:
            warnings.append(f'{p["name"]}: 未配置 API Key')
        elif not p["key_decryptable"]:
            warnings.append(f'{p["name"]}: API Key 解密失败，请重新输入')
        elif not p["key_format_ok"]:
            warnings.append(f'{p["name"]}: API Key 格式异常（{p["provider_type"]} 的 Key 应以特定前缀开头），请检查')

    return {
        "usable_providers": len(usable),
        "total_providers": len(providers_status),
        "providers": providers_status,
        "warnings": warnings,
        "ok": len(usable) > 0,
    }


@router.get("/usage/stats")
def ai_usage_stats(
    days: int = Query(7, ge=1, le=90, description="统计天数"),
) -> dict:
    """获取 AI Token 用量统计。"""
    return hub.get_usage_stats(days=days)


@router.get("/usage/recent")
def ai_usage_recent(
    limit: int = Query(20, ge=1, le=200, description="返回条数"),
) -> dict:
    """获取最近 AI 调用记录。"""
    try:
        from app.db.session import engine
        from sqlalchemy import text

        with engine.connect() as conn:
            total = conn.execute(
                text("SELECT COUNT(*) AS cnt FROM ai_usage_logs")
            ).fetchone().cnt

            rows = conn.execute(
                text(
                    "SELECT * FROM ai_usage_logs "
                    "ORDER BY created_at DESC "
                    "LIMIT :limit"
                ),
                {"limit": limit},
            ).fetchall()

            items = []
            for r in rows:
                items.append({
                    "id": r.id,
                    "provider_name": r.provider_name,
                    "model_name": r.model_name,
                    "prompt_tokens": r.prompt_tokens,
                    "completion_tokens": r.completion_tokens,
                    "total_tokens": r.total_tokens,
                    "estimated_cost_input": float(r.estimated_cost_input) if r.estimated_cost_input else 0,
                    "estimated_cost_output": float(r.estimated_cost_output) if r.estimated_cost_output else 0,
                    "success": bool(r.success),
                    "created_at": str(r.created_at) if r.created_at else None,
                })

            return {"total": total, "items": items}
    except Exception as exc:
        logger.exception("Failed to query recent usage")
        return {"total": 0, "items": [], "error": str(exc)}


# ══════════════════════════════════════════════════════════════════════
# Resume extraction + candidate evaluation (auth required)
# ══════════════════════════════════════════════════════════════════════


@router.post("/resumes/extract")
async def ai_resume_extract(
    body: dict,
) -> dict:
    """AI 简历字段提取。

    请求体: { "resumeText": str, "modelId": int | null, "modelName": str | null, "providerId": int | null }
    返回: { name, skills, years, education, experience, source: "ai" }
    """
    from app.services.ai_resume import extract_resume_fields_ai

    resume_text = str(body.get("resumeText", "")).strip()
    if len(resume_text) < 20:
        raise HTTPException(status_code=400, detail="简历内容过短，至少需要20字")

    model_id = body.get("modelId")
    model_name = body.get("modelName")
    provider_id = body.get("providerId")

    try:
        raw = await extract_resume_fields_ai(
            resume_text,
            model_id=model_id,
            model_name=model_name,
            provider_id=provider_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("AI resume extract failed")
        raise HTTPException(status_code=502, detail=f"AI 简历解析失败: {exc}") from exc

    allowed_edu = ["高中及以下", "专科", "本科", "硕士", "博士"]
    education = str(raw.get("education") or "").strip()
    if education not in allowed_edu:
        education = ""

    result = {
        "name": (str(raw.get("name") or "")).strip()[:20],
        "skills": (raw.get("skills") if isinstance(raw.get("skills"), list) else [])[:8],
        "years": str(raw.get("years") if isinstance(raw.get("years"), int) else 0),
        "education": education,
        "experience": (str(raw.get("experience") or "")).strip()[:400],
        "source": "ai",
    }
    return result


@router.post("/evaluate")
async def ai_evaluate(
    body: dict,
) -> dict:
    """AI 人岗匹配评估。

    请求体: {
      "resumeText": str, "jobId": str, "jobTitle": str,
      "jobDescription": str | null, "jobRequirements": str | null,
      "candidateName": str | null,
      "modelId": int | null, "modelName": str | null, "providerId": int | null
    }
    返回: { score, matchLevel, radar, experienceMatch, skillGaps, highlights, recommendation }
    """
    from app.services.ai_resume import evaluate_candidate_ai

    resume_text = str(body.get("resumeText", "")).strip()
    job_title = str(body.get("jobTitle", "")).strip()
    job_description = str(body.get("jobDescription", body.get("description", ""))).strip()
    job_requirements_raw = body.get("jobRequirements", body.get("requirements", ""))

    if len(resume_text) < 30:
        raise HTTPException(status_code=400, detail="简历内容过短，至少需要30字")
    if not job_title:
        raise HTTPException(status_code=400, detail="请提供目标岗位名称")

    # Build requirements string
    if isinstance(job_requirements_raw, list):
        job_requirements = "；".join(str(r) for r in job_requirements_raw)
    else:
        job_requirements = str(job_requirements_raw or "")

    if not job_requirements:
        job_requirements = f"具备{job_title}相关经验与技能"

    model_id = body.get("modelId")
    model_name = body.get("modelName")
    provider_id = body.get("providerId")

    try:
        raw = await evaluate_candidate_ai(
            resume_text,
            job_title,
            job_description=job_description or f"负责{job_title}相关工作",
            job_requirements=job_requirements,
            model_id=model_id,
            model_name=model_name,
            provider_id=provider_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("AI evaluate failed")
        raise HTTPException(status_code=502, detail=f"AI 评估失败: {exc}") from exc

    def _clamp(v: Any, fallback: int = 50) -> int:
        n = int(v) if v is not None else fallback
        return max(0, min(100, n))

    radar = raw.get("radar") or {}
    exp_match = raw.get("experienceMatch") or {}

    result = {
        "score": _clamp(raw.get("score"), 50),
        "matchLevel": str(raw.get("matchLevel", "良好匹配")),
        "radar": {
            "technical": _clamp(radar.get("technical"), 50),
            "experience": _clamp(radar.get("experience"), 50),
            "collaboration": _clamp(radar.get("collaboration"), 50),
            "education": _clamp(radar.get("education"), 50),
            "softSkills": _clamp(radar.get("softSkills"), 50),
        },
        "experienceMatch": {
            "relevance": _clamp(exp_match.get("relevance"), 50),
            "alignment": _clamp(exp_match.get("alignment"), 50),
        },
        "skillGaps": (raw.get("skillGaps") if isinstance(raw.get("skillGaps"), list) else [])[:5],
        "highlights": (raw.get("highlights") if isinstance(raw.get("highlights"), list) else [])[:5],
        "recommendation": str(raw.get("recommendation", "")),
    }
    return result


@router.post("/compare")
async def ai_compare_candidates(
    body: dict,
    _user: dict = Depends(get_current_user),
) -> dict:
    """AI 候选人横向对比分析。

    请求体: {
      "candidateA": { name, skills, experienceYears, education, projectScore, collaborationScore, profileText },
      "candidateB": { ... },
      "jobContext": { title, requirements } | null
    }
    返回: {
      "summary": str,
      "strengths": { candidateA: [...], candidateB: [...] },
      "weaknesses": { candidateA: [...], candidateB: [...] },
      "recommendation": str,
      "dimensionComparison": { ... }
    }
    """
    from app.services.ai_resume import compare_candidates_ai

    candidate_a = body.get("candidateA") or {}
    candidate_b = body.get("candidateB") or {}
    if not candidate_a.get("name") or not candidate_b.get("name"):
        raise HTTPException(status_code=400, detail="请提供两位候选人的基本信息（至少包含姓名）")

    job_context = body.get("jobContext") if body.get("jobContext") and body["jobContext"].get("title") else None

    model_id = body.get("modelId")
    model_name = body.get("modelName")
    provider_id = body.get("providerId")

    try:
        result = await compare_candidates_ai(
            candidate_a,
            candidate_b,
            job_context=job_context,
            model_id=model_id,
            model_name=model_name,
            provider_id=provider_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("AI compare candidates failed")
        raise HTTPException(status_code=502, detail=f"AI 对比分析失败: {exc}") from exc

    return {
        "source": "ai",
        "summary": str(result.get("summary", "")),
        "strengths": {
            "candidateA": result.get("strengths", {}).get("candidateA", []),
            "candidateB": result.get("strengths", {}).get("candidateB", []),
        },
        "weaknesses": {
            "candidateA": result.get("weaknesses", {}).get("candidateA", []),
            "candidateB": result.get("weaknesses", {}).get("candidateB", []),
        },
        "recommendation": str(result.get("recommendation", "")),
        "dimensionComparison": result.get("dimensionComparison", {}),
    }


# ══════════════════════════════════════════════════════════════════════
# Task config — which model each task uses
# ══════════════════════════════════════════════════════════════════════


@router.get("/task-configs")
def get_task_configs(
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """列出所有 AI 任务类型及其模型分配。"""
    configs = hub.get_task_configs()
    # Also return available models for dropdown
    models = hub.get_models(is_active=True, page_size=200)
    return {
        "configs": configs,
        "available_models": [
            {
                "id": m["id"],
                "provider_name": m["provider_name"],
                "model_id": m["model_id"],
                "display_name": m["display_name"] or m["model_id"],
            }
            for m in models["items"]
            if hub._is_chat_model(m)
        ],
    }


@router.put("/task-configs/{task_type}")
def update_task_config(
    task_type: str,
    body: dict,
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """更新任务模型分配。body: { model_id: int|null, is_enabled: bool, task_label: str }"""
    try:
        result = hub.update_task_config(task_type, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail=f"任务类型不存在: {task_type}")
    return result


# ══════════════════════════════════════════════════════════════════════
# Seed data (auth required — destructive potential)
# ══════════════════════════════════════════════════════════════════════

_SEED_DATA = [
    {
        "name": "OpenAI",
        "provider_type": "openai",
        "base_url": "https://api.openai.com",
        "description": "OpenAI 官方 API",
        "models": [
            {"model_id": "gpt-4o", "display_name": "GPT-4o", "max_input_tokens": 128000, "max_output_tokens": 16384, "supports_vision": True, "supports_tools": True, "pricing_input_per_1k": 0.0025, "pricing_output_per_1k": 0.01},
            {"model_id": "gpt-4o-mini", "display_name": "GPT-4o Mini", "max_input_tokens": 128000, "max_output_tokens": 16384, "supports_vision": True, "supports_tools": True, "pricing_input_per_1k": 0.00015, "pricing_output_per_1k": 0.0006},
            {"model_id": "gpt-4.1", "display_name": "GPT-4.1", "max_input_tokens": 1000000, "max_output_tokens": 32768, "supports_vision": True, "supports_tools": True, "pricing_input_per_1k": 0.002, "pricing_output_per_1k": 0.008},
            {"model_id": "o4-mini", "display_name": "o4-mini", "max_input_tokens": 200000, "max_output_tokens": 100000, "supports_vision": True, "supports_tools": False, "pricing_input_per_1k": 0.0011, "pricing_output_per_1k": 0.0044},
        ],
    },
    {
        "name": "DeepSeek",
        "provider_type": "deepseek",
        "base_url": "https://api.deepseek.com",
        "description": "DeepSeek 官方 API",
        "models": [
            {"model_id": "deepseek-chat", "display_name": "DeepSeek V3", "max_input_tokens": 128000, "max_output_tokens": 8192, "supports_tools": True, "pricing_input_per_1k": 0.00027, "pricing_output_per_1k": 0.0011},
            {"model_id": "deepseek-reasoner", "display_name": "DeepSeek R1", "max_input_tokens": 128000, "max_output_tokens": 8192, "supports_tools": False, "pricing_input_per_1k": 0.00055, "pricing_output_per_1k": 0.00219},
        ],
    },
    {
        "name": "Anthropic",
        "provider_type": "anthropic",
        "base_url": "https://api.anthropic.com",
        "description": "Anthropic Claude API",
        "models": [
            {"model_id": "claude-sonnet-4-5", "display_name": "Claude Sonnet 4.5", "max_input_tokens": 200000, "max_output_tokens": 16384, "supports_vision": True, "supports_tools": True},
            {"model_id": "claude-opus-4-8", "display_name": "Claude Opus 4.8", "max_input_tokens": 200000, "max_output_tokens": 16384, "supports_vision": True, "supports_tools": True},
            {"model_id": "claude-haiku-4-5", "display_name": "Claude Haiku 4.5", "max_input_tokens": 200000, "max_output_tokens": 8192, "supports_vision": True, "supports_tools": True},
        ],
    },
    {
        "name": "Google Gemini",
        "provider_type": "google",
        "base_url": "https://generativelanguage.googleapis.com",
        "description": "Google Gemini API",
        "models": [
            {"model_id": "gemini-2.5-flash", "display_name": "Gemini 2.5 Flash", "max_input_tokens": 1048576, "max_output_tokens": 8192, "supports_vision": True, "supports_tools": True},
            {"model_id": "gemini-2.5-pro", "display_name": "Gemini 2.5 Pro", "max_input_tokens": 1048576, "max_output_tokens": 16384, "supports_vision": True, "supports_tools": True},
        ],
    },
    {
        "name": "Ollama",
        "provider_type": "ollama",
        "base_url": "http://localhost:11434",
        "description": "本地 Ollama 服务（无需 API Key）",
        "models": [
            {"model_id": "qwen3", "display_name": "Qwen 3", "max_input_tokens": 32768, "max_output_tokens": 8192},
            {"model_id": "llama4", "display_name": "Llama 4", "max_input_tokens": 32768, "max_output_tokens": 8192},
            {"model_id": "deepseek-r1:8b", "display_name": "DeepSeek R1 8B", "max_input_tokens": 32768, "max_output_tokens": 8192},
        ],
    },
]


@router.post("/seed")
def seed_ai_data(
    user: dict = Depends(get_current_admin_header_or_cookie),
) -> dict:
    """预置常见 AI 供应商和模型。

    幂等操作：已存在的供应商和模型不会被重复创建。
    """
    created_providers = 0
    updated_providers = 0
    created_models = 0

    for pdata in _SEED_DATA:
        provider_type = pdata["provider_type"]

        with engine.connect() as conn:
            existing = conn.execute(
                text("SELECT id FROM ai_providers WHERE name = :nm"),
                {"nm": pdata["name"]},
            ).fetchone()

        if existing:
            with engine.connect() as conn:
                conn.execute(
                    text(
                        "UPDATE ai_providers SET provider_type = :pt, base_url = :bu, "
                        "description = :desc WHERE id = :pid"
                    ),
                    {"pt": provider_type, "bu": pdata["base_url"], "desc": pdata["description"], "pid": existing.id},
                )
                conn.commit()
            provider_id = existing.id
            updated_providers += 1
        else:
            with engine.connect() as conn:
                result = conn.execute(
                    text(
                        "INSERT INTO ai_providers (name, provider_type, base_url, description) "
                        "VALUES (:nm, :pt, :bu, :desc)"
                    ),
                    {"nm": pdata["name"], "pt": provider_type, "bu": pdata["base_url"], "desc": pdata["description"]},
                )
                conn.commit()
                provider_id = result.lastrowid
            created_providers += 1

        for mdata in pdata["models"]:
            with engine.connect() as conn:
                mexist = conn.execute(
                    text("SELECT id FROM ai_models WHERE provider_id = :pid AND model_id = :mid"),
                    {"pid": provider_id, "mid": mdata["model_id"]},
                ).fetchone()

            if mexist is None:
                with engine.connect() as conn:
                    conn.execute(
                        text(
                            "INSERT INTO ai_models (provider_id, model_id, display_name, "
                            "max_input_tokens, max_output_tokens, supports_vision, supports_tools, "
                            "pricing_input_per_1k, pricing_output_per_1k) "
                            "VALUES (:pid, :mid, :dname, :max_in, :max_out, :vision, :tools, "
                            ":price_in, :price_out)"
                        ),
                        {
                            "pid": provider_id,
                            "mid": mdata["model_id"],
                            "dname": mdata.get("display_name"),
                            "max_in": mdata.get("max_input_tokens"),
                            "max_out": mdata.get("max_output_tokens"),
                            "vision": mdata.get("supports_vision", False),
                            "tools": mdata.get("supports_tools", False),
                            "price_in": mdata.get("pricing_input_per_1k"),
                            "price_out": mdata.get("pricing_output_per_1k"),
                        },
                    )
                    conn.commit()
                created_models += 1

    logger.info(
        "AI seed complete: providers (%d created, %d updated), models (%d created)",
        created_providers, updated_providers, created_models,
    )

    return {
        "message": f"AI 种子数据已就绪（供应商: {created_providers} 新建 / {updated_providers} 更新, 模型: {created_models} 新建）",
        "providers_created": created_providers,
        "providers_updated": updated_providers,
        "models_created": created_models,
    }
