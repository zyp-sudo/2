"""Competition Core API Routes — 赛题核心接口。

提供五组 REST 端点：
1. GET  /api/competition/discoveries            — 新岗位发现列表
2. POST /api/competition/discoveries/{id}/review — 人工审核
3. GET  /api/competition/roles/{id}/versions     — 岗位历史版本
4. GET  /api/competition/roles/{id}/diff         — 版本差异对比
5. GET  /api/competition/panorama                 — 岗位能力全景图谱

注意：此路由模块不在 ``app/api/router.py`` 中注册，
留给最终整合者按需引入。
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_user
from app.schemas.competition import (
    CrossIndustryForecastResponse,
    CreateDiscoveryRequest,
    DiffSkillItem,
    DiscoveryItem,
    DiscoveryListResponse,
    PanoramaEdge,
    PanoramaNode,
    PanoramaResponse,
    ReviewEditPayload,
    ReviewRecord,
    ReviewRequest,
    RoleDiffResponse,
    RoleVersionItem,
    RoleVersionsResponse,
    TrendForecastResponse,
)
from app.services import competition_core as svc
from app.services import emerging_role_discovery
from app.services import trend_forecasting

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/competition", tags=["competition-core"])


@router.get(
    "/trends/forecast",
    response_model=TrendForecastResponse,
    summary="Forecast role skill demand and detect concept drift",
)
def forecast_role_skill_demand(
    role_id: str = Query(..., min_length=1, description="Stable canonical role id"),
    horizon_months: int = Query(3, ge=3, le=6, description="Forecast horizon in months"),
    confidence_level: float = Query(0.95, ge=0.80, le=0.99),
    drift_window_months: int = Query(2, ge=2, le=6),
    skill: str | None = Query(None, min_length=1, description="Optional exact skill name"),
    limit: int = Query(10, ge=1, le=50, description="Maximum skills when skill is omitted"),
    user: dict = Depends(get_current_user),
) -> dict:
    """Return 3--6 month forecasts, prediction intervals and drift evidence.

    Forecasts use the canonical monthly ``skill_trends`` artifact.  Sparse
    series are marked ``insufficient_data`` rather than extrapolated.
    """
    try:
        result = trend_forecasting.forecast_role_skills(
            role_id,
            horizon_months=horizon_months,
            confidence_level=confidence_level,
            drift_window_months=drift_window_months,
            skill=skill,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Skill-demand forecast failed for role %s", role_id)
        raise HTTPException(status_code=500, detail=f"趋势预测失败: {exc}") from exc
    if result is None:
        raise HTTPException(status_code=404, detail=f"岗位族不存在或无趋势数据: {role_id}")
    if skill is not None and not result["forecasts"]:
        raise HTTPException(status_code=404, detail=f"岗位族 {role_id} 中不存在技能: {skill}")
    return result


@router.get(
    "/trends/cross-industry/options",
    response_model=dict,
    summary="List evidence-backed cross-industry forecast options",
)
def cross_industry_forecast_options(
    role_id: str | None = Query(None, min_length=1),
    user: dict = Depends(get_current_user),
) -> dict:
    return trend_forecasting.list_cross_industry_options(role_id=role_id)


@router.get(
    "/trends/cross-industry",
    response_model=CrossIndustryForecastResponse,
    summary="Transfer a skill-demand trend between industries",
)
def forecast_cross_industry_skill_demand(
    role_id: str = Query(..., min_length=1, description="Stable canonical role id"),
    source_industry: str = Query(..., min_length=1),
    target_industry: str = Query(..., min_length=1),
    horizon_months: int = Query(3, ge=3, le=6),
    confidence_level: float = Query(0.95, ge=0.80, le=0.99),
    skill: str | None = Query(None, min_length=1),
    limit: int = Query(10, ge=1, le=50),
    user: dict = Depends(get_current_user),
) -> dict:
    """Return a gated, auditable cross-industry transfer baseline.

    The endpoint refuses extrapolation when paired history, non-zero support,
    or historical transfer fit is inadequate.
    """
    try:
        result = trend_forecasting.forecast_cross_industry_skills(
            role_id,
            source_industry,
            target_industry,
            horizon_months=horizon_months,
            confidence_level=confidence_level,
            skill=skill,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception(
            "Cross-industry forecast failed for role %s (%s -> %s)",
            role_id,
            source_industry,
            target_industry,
        )
        raise HTTPException(status_code=500, detail=f"跨行业趋势外推失败: {exc}") from exc
    if result is None:
        raise HTTPException(status_code=404, detail="岗位族或行业组合不存在趋势数据")
    if skill is not None and not result["forecasts"]:
        raise HTTPException(status_code=404, detail=f"两个行业没有共同技能: {skill}")
    return result

# =============================================================================
# 1) 新岗位发现
# =============================================================================


@router.get("/discoveries/auto-discovery/report", response_model=dict)
def get_auto_discovery_report(
    user: dict = Depends(get_current_user),
) -> dict:
    """Return the latest reproducible temporal-clustering report."""
    report = emerging_role_discovery.read_latest_report()
    if report is None:
        raise HTTPException(status_code=404, detail="尚未生成自动发现报告")
    return report


@router.post("/discoveries/auto-discovery/run", response_model=dict)
async def run_auto_discovery(
    max_records: int | None = Query(None, ge=100, le=200000),
    min_samples: int = Query(12, ge=3, le=1000),
    min_sources: int = Query(2, ge=1, le=20),
    min_time_windows: int = Query(2, ge=1, le=52),
    min_stability: float = Query(0.58, ge=0.0, le=1.0),
    max_candidates: int = Query(30, ge=1, le=100),
    auto_finalize: bool = Query(False, description="通过 AI Hub 对稳定候选做证据约束定稿"),
    user: dict = Depends(get_current_user),
) -> dict:
    """Run scalable clustering, stability validation and optional LLM finalization."""
    config = emerging_role_discovery.DiscoveryConfig(
        max_records=max_records,
        min_samples=min_samples,
        min_sources=min_sources,
        min_time_windows=min_time_windows,
        min_stability=min_stability,
        max_candidates=max_candidates,
    )
    try:
        report, _ = await asyncio.to_thread(emerging_role_discovery.build_report, config=config)
        if auto_finalize:
            for candidate in report["candidates"]:
                candidate["definition"] = await emerging_role_discovery.finalize_candidate_with_ai(candidate)
        report["llm_finalization_requested"] = auto_finalize
        report["llm_finalized_count"] = sum(
            bool(item.get("definition", {}).get("finalized")) for item in report["candidates"]
        )
        await asyncio.to_thread(emerging_role_discovery.write_report, report)
    except Exception as exc:
        logger.exception("自动发现运行失败")
        raise HTTPException(status_code=500, detail=f"自动发现运行失败: {exc}") from exc
    return report


@router.get("/discoveries", response_model=DiscoveryListResponse)
def list_discoveries(
    user: dict = Depends(get_current_user),
    status: str | None = Query(None, pattern=r"^(pending|approved|rejected)$"),
) -> dict:
    """返回新岗位候选列表，可按审核状态过滤。"""
    try:
        items = svc.list_discoveries()
    except Exception as exc:
        logger.exception("读取发现列表失败")
        raise HTTPException(status_code=500, detail=f"数据读取失败: {exc}") from exc

    if status:
        items = [it for it in items if it.get("review_status") == status]

    # 按置信度降序排列
    items.sort(key=lambda x: x.get("confidence", 0), reverse=True)

    return {"total": len(items), "items": items}


@router.post(
    "/discoveries",
    response_model=DiscoveryItem,
    status_code=201,
)
def create_discovery(
    body: CreateDiscoveryRequest,
    user: dict = Depends(get_current_user),
) -> dict:
    """手动创建新岗位发现记录。

    Pydantic field_validator 确保 name 非空非空白、responsibilities 至少一条。
    重复岗位名称返回 409。
    创建成功后默认状态为 pending，来源标记为人工录入。
    """
    result = svc.create_discovery(
        name=body.name,
        responsibilities=body.responsibilities,
        required_skills=body.required_skills,
        bonus_skills=body.bonus_skills,
        application_scenarios=body.application_scenarios,
        source_note=body.source_note,
        confidence=body.confidence,
        growth_rate=body.growth_rate,
    )

    if result is None:
        raise HTTPException(
            status_code=409,
            detail=f"岗位「{body.name}」已存在，请勿重复添加",
        )

    return result


# =============================================================================
# 2) 人工审核
# =============================================================================


@router.post(
    "/discoveries/{discovery_id}/review",
    response_model=ReviewRecord,
    status_code=201,
)
def review_discovery(
    discovery_id: str,
    body: ReviewRequest,
    user: dict = Depends(get_current_user),
) -> dict:
    """人工审核新岗位发现。

    支持 approved / rejected / pending 三种状态。
    可附带编辑内容（edits）修改岗位定义。
    审核记录持久化写入并同步更新发现状态。
    """
    # 校验发现记录存在
    discovery = svc.get_discovery(discovery_id)
    if discovery is None:
        raise HTTPException(status_code=404, detail=f"发现记录不存在: {discovery_id}")

    try:
        review = svc.create_review(
            discovery_id=discovery_id,
            status=body.status,
            editor=body.editor,
            edits=body.edits.model_dump(exclude_none=True) if body.edits else None,
            comment=body.comment,
        )
    except Exception as exc:
        logger.exception("创建审核记录失败")
        raise HTTPException(status_code=500, detail=f"审核记录保存失败: {exc}") from exc

    return review


@router.get(
    "/discoveries/{discovery_id}/reviews",
    response_model=list[ReviewRecord],
)
def list_discovery_reviews(
    discovery_id: str,
    user: dict = Depends(get_current_user),
) -> list[dict]:
    """查询某条发现记录的全部审核历史。"""
    if svc.get_discovery(discovery_id) is None:
        raise HTTPException(status_code=404, detail=f"发现记录不存在: {discovery_id}")
    return svc.list_reviews(discovery_id=discovery_id)


# =============================================================================
# 3) 岗位历史版本
# =============================================================================


@router.get("/roles/{role_id}/versions", response_model=RoleVersionsResponse)
def get_role_versions(
    role_id: str,
    user: dict = Depends(get_current_user),
) -> dict:
    """返回岗位的全部历史版本、时间、来源和技能集合。"""
    result = svc.get_role_versions(role_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"岗位不存在: {role_id}")
    return result


# =============================================================================
# 4) 版本差异对比
# =============================================================================


@router.get("/roles/{role_id}/diff", response_model=RoleDiffResponse)
def diff_role_versions(
    role_id: str,
    user: dict = Depends(get_current_user),
    from_version: str = Query(..., min_length=1, description="基准版本标识"),
    to_version: str = Query(..., min_length=1, description="对比版本标识"),
) -> dict:
    """对比岗位两个版本之间的能力差异。

    返回 added / removed / modified 三类能力项，
    每项包含来源证据（source_ids）和修改原因（reason）。
    """
    if from_version == to_version:
        raise HTTPException(status_code=400, detail="两个版本不能相同")

    result = svc.diff_role_versions(role_id, from_version, to_version)
    if result is None:
        # 尝试区分：岗位不存在还是版本不存在
        role = svc.get_role(role_id)
        if role is None:
            raise HTTPException(status_code=404, detail=f"岗位不存在: {role_id}")
        existing = {v["version_id"] for v in role.get("versions", [])}
        missing = []
        if from_version not in existing:
            missing.append(from_version)
        if to_version not in existing:
            missing.append(to_version)
        if missing:
            raise HTTPException(
                status_code=404,
                detail=f"版本不存在: {', '.join(missing)}。可用版本: {', '.join(sorted(existing))}",
            )
    return result


# =============================================================================
# 5) 岗位能力全景图谱
# =============================================================================


@router.get("/panorama", response_model=PanoramaResponse)
def get_panorama(
    user: dict = Depends(get_current_user),
    stack: str | None = Query(
        None,
        description="技术栈过滤 (backend / frontend / data / ai)",
    ),
    level: str | None = Query(
        None,
        pattern=r"^(junior|mid|senior|staff)$",
        description="级别过滤",
    ),
    version: str | None = Query(
        None,
        min_length=1,
        description="版本过滤 (v1 / v2)",
    ),
) -> dict:
    """返回岗位能力全景图谱数据。

    包含岗位（role）、技能（skill）、能力维度（capability）三类节点
    以及它们之间的 requires / demonstrates / related_to 关系边。
    支持按技术栈、级别和版本过滤。
    """
    try:
        result = svc.get_panorama(stack=stack, level=level, version=version)
    except Exception as exc:
        logger.exception("读取全景图谱失败")
        raise HTTPException(status_code=500, detail=f"图谱数据读取失败: {exc}") from exc

    return result
