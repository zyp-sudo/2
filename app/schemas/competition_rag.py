"""Pydantic schemas for competition evidence-based generation and hallucination prevention."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Request
# ---------------------------------------------------------------------------

class CandidateClaim(BaseModel):
    """A single claim that needs evidence verification."""

    text: str = Field(..., min_length=1, max_length=2000, description="候选能力声明文本")
    source_ids: list[str] = Field(default_factory=list, description="已有的来源 ID")


class EvidenceGenerateRequest(BaseModel):
    """Request body for evidence-based generation."""

    role_id: str = Field(..., min_length=1, max_length=128, description="岗位角色 ID")
    question: str = Field(..., min_length=1, max_length=5000, description="评估问题")
    candidate_claims: list[str] = Field(
        ..., min_length=1, max_length=50, description="待验证的能力声明列表"
    )


# ---------------------------------------------------------------------------
# Response
# ---------------------------------------------------------------------------

class EvidenceClaim(BaseModel):
    """A verified or blocked claim with evidence metadata."""

    text: str = Field(..., description="原始声明文本")
    source_ids: list[str] = Field(default_factory=list, description="证据来源 ID 列表")
    supported: bool = Field(default=False, description="是否有证据支持")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="证据匹配置信度")
    needs_review: bool = Field(default=False, description="是否需要人工复核")
    citations: list["EvidenceCitation"] = Field(
        default_factory=list, description="可回查的结构化引用"
    )


class KnowledgeDocument(BaseModel):
    """Versioned source document accepted by the job-document RAG index."""

    document_id: str = Field(..., min_length=1, max_length=256, description="稳定文档 ID")
    entity_id: str = Field(..., min_length=1, max_length=256, description="岗位或证据实体 ID")
    title: str = Field(..., min_length=1, max_length=1000)
    text: str = Field(..., min_length=1, max_length=1_000_000)
    source: str = Field(..., min_length=1, max_length=256)
    source_uri: str = Field(default="", max_length=4000)
    version: str = Field(default="1", min_length=1, max_length=128)
    role_id: str = Field(default="", max_length=256)
    skill_ids: list[str] = Field(default_factory=list, max_length=200)
    metadata: dict[str, Any] = Field(default_factory=dict)


class KnowledgeIndexRequest(BaseModel):
    documents: list[KnowledgeDocument] = Field(..., min_length=1, max_length=1000)
    index_version: str = Field(default="default", min_length=1, max_length=128)
    chunk_size: int = Field(default=800, ge=200, le=4000)
    chunk_overlap: int = Field(default=120, ge=0, le=1000)


class KnowledgeIndexResponse(BaseModel):
    status: str
    index_version: str
    document_count: int = 0
    chunk_count: int = 0
    backends: dict[str, str] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)


class KnowledgeDeleteResponse(BaseModel):
    status: str
    document_id: str
    deleted: dict[str, int] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)


class KnowledgeRetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=5000)
    role_id: str = Field(default="", max_length=256)
    limit: int = Field(default=10, ge=1, le=50)


class KnowledgeRetrievalHit(BaseModel):
    chunk_id: str
    document_id: str
    entity_id: str
    title: str = ""
    text: str = ""
    source: str = ""
    source_uri: str = ""
    document_version: str = ""
    score: float = Field(default=0.0, ge=0.0, le=1.0)
    retrieval_stages: list[str] = Field(default_factory=list)


class EvidenceCitation(BaseModel):
    """A normalized evidence reference produced by multi-stage retrieval."""

    source_id: str = Field(..., description="稳定证据 ID")
    label: str = Field(default="", description="证据标题或实体名称")
    source_type: str = Field(
        default="structured",
        description="structured | elasticsearch | milvus | neo4j",
    )
    retrieval_stages: list[str] = Field(default_factory=list, description="命中的检索阶段")
    score: float = Field(default=0.0, ge=0.0, le=1.0, description="融合后的归一化分数")
    provenance: list[str] = Field(default_factory=list, description="原始来源文件或数据源")


class RetrievalStageTrace(BaseModel):
    """Per-stage observability without exposing raw candidate content."""

    stage: str
    status: str = Field(description="成功（ok）| 降级（degraded）| 跳过（skipped）")
    candidate_count: int = Field(default=0, ge=0)
    duration_ms: float = Field(default=0.0, ge=0.0)


class KnowledgeRetrieveResponse(BaseModel):
    query_hash: str
    hits: list[KnowledgeRetrievalHit] = Field(default_factory=list)
    stages: list[RetrievalStageTrace] = Field(default_factory=list)


class ClaimRetrievalTrace(BaseModel):
    """Retrieval trace for one claim, keyed by a non-reversible short hash."""

    claim_hash: str
    fusion_method: str = "rrf"
    stages: list[RetrievalStageTrace] = Field(default_factory=list)
    fused_candidate_count: int = Field(default=0, ge=0)
    selected_source_ids: list[str] = Field(default_factory=list)


class EvidenceGenerateResponse(BaseModel):
    """Response from evidence-based generation."""

    answer: str = Field(..., description="基于证据生成的回答文本")
    claims: list[EvidenceClaim] = Field(default_factory=list, description="已证实的声明")
    blocked_claims: list[EvidenceClaim] = Field(
        default_factory=list, description="因无证据而被阻断的声明"
    )
    confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="整体置信度")
    audit_id: str = Field(..., description="审计记录 ID")
    mode: str = Field(default="offline", description="运行模式：offline | milvus | neo4j | hybrid")
    retrieval_trace: list[ClaimRetrievalTrace] = Field(
        default_factory=list, description="多阶段检索与融合摘要"
    )


# ---------------------------------------------------------------------------
# Audit record (written to JSONL, not returned directly)
# ---------------------------------------------------------------------------

class AuditRecord(BaseModel):
    """Immutable audit trail entry written to rag_audit.jsonl."""

    audit_id: str
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    mode: str = "offline"
    request_summary: dict[str, Any] = Field(default_factory=dict)
    sources_used: list[str] = Field(default_factory=list)
    results: dict[str, Any] = Field(default_factory=dict)
    review_status: str = Field(default="auto", description="auto | needs_review | reviewed")
