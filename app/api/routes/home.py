"""Public homepage endpoints — available without authentication.

The ``/api/home/demo-jobs`` endpoint returns exactly 10 curated job records
from MySQL. ``/api/home/showcase`` exposes aggregate-only platform statistics
for the unauthenticated homepage; it never returns candidate or account data.
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from app.api.deps import get_graph_repository
from app.db.session import engine
from app.services.storage_runtime import Neo4jGraphRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/home", tags=["home-public"])


@router.get("/showcase")
def showcase(
    graph_repository: Annotated[Neo4jGraphRepository, Depends(get_graph_repository)],
) -> dict:
    """Return privacy-safe aggregates that demonstrate the backend data asset."""
    try:
        with engine.connect() as conn:
            overview = conn.execute(
                text(
                    "SELECT COUNT(*) AS jobs, "
                    "COUNT(DISTINCT NULLIF(source_id, '')) AS sources, "
                    "COUNT(DISTINCT NULLIF(role_id, '')) AS roles, "
                    "COUNT(DISTINCT NULLIF(city, '')) AS locations, "
                    "ROUND(AVG(quality_score), 1) AS avg_quality, "
                    "ROUND(100 * SUM(CASE WHEN quality_level IN ('A','B') THEN 1 ELSE 0 END) / "
                    "NULLIF(COUNT(*), 0), 1) AS high_quality_rate, "
                    "MAX(collected_at) AS updated_at "
                    "FROM job_postings"
                )
            ).mappings().one()
            graph = conn.execute(
                text(
                    "SELECT "
                    "(SELECT COUNT(*) FROM kg_nodes) AS nodes, "
                    "(SELECT COUNT(*) FROM kg_edges) AS edges"
                )
            ).mappings().one()
            skills = conn.execute(
                text(
                    "SELECT skill AS name, SUM(evidence_count) AS count "
                    "FROM skill_trends WHERE skill <> '' "
                    "GROUP BY skill ORDER BY count DESC, skill ASC LIMIT 8"
                )
            ).mappings().all()
            sources = conn.execute(
                text(
                    "SELECT COALESCE(NULLIF(source_name, ''), source_id) AS name, COUNT(*) AS count "
                    "FROM job_postings "
                    "WHERE COALESCE(NULLIF(source_name, ''), source_id) IS NOT NULL "
                    "GROUP BY COALESCE(NULLIF(source_name, ''), source_id) "
                    "ORDER BY count DESC, name ASC LIMIT 6"
                )
            ).mappings().all()
    except Exception as exc:
        logger.exception("Failed to build public homepage showcase")
        raise HTTPException(
            status_code=503,
            detail=f"聚合数据暂不可用: {type(exc).__name__}",
        ) from exc

    try:
        graph_nodes = graph_repository.count_nodes()
        graph_edges = graph_repository.count_edges()
    except Exception:
        graph_nodes = int(graph["nodes"] or 0)
        graph_edges = int(graph["edges"] or 0)

    return {
        "overview": {
            "jobs": int(overview["jobs"] or 0),
            "sources": int(overview["sources"] or 0),
            "roles": int(overview["roles"] or 0),
            "locations": int(overview["locations"] or 0),
            "averageQuality": float(overview["avg_quality"] or 0),
            "highQualityRate": float(overview["high_quality_rate"] or 0),
            "graphNodes": graph_nodes,
            "graphEdges": graph_edges,
            "updatedAt": overview["updated_at"] or "",
        },
        "topSkills": [{"name": row["name"], "count": int(row["count"] or 0)} for row in skills],
        "sources": [{"name": row["name"], "count": int(row["count"] or 0)} for row in sources],
        "privacy": "aggregate-only",
    }


@router.get("/demo-jobs")
def demo_jobs() -> dict:
    """Return the 10 static demo job records — no auth required.

    This is the ONLY data endpoint available to unauthenticated users.
    It reads from the ``demo_homepage_jobs`` table and returns all fields.
    """
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT id, title, company, city, salary, skills, summary, "
                    "industry, sort_order "
                    "FROM demo_homepage_jobs "
                    "ORDER BY sort_order ASC, id ASC"
                )
            ).fetchall()
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"MySQL 数据源不可用: {type(exc).__name__}",
        ) from exc

    items = [
        {
            "id": row.id,
            "title": row.title,
            "company": row.company,
            "city": row.city,
            "salary": row.salary,
            "skills": [s.strip() for s in (row.skills or "").split(",") if s.strip()],
            "summary": row.summary,
            "industry": row.industry,
            "sort_order": row.sort_order,
        }
        for row in rows
    ]

    return {
        "total": len(items),
        "items": items,
        "is_demo": True,
    }
