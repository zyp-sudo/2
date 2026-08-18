"""AI-powered resume extraction and candidate-job evaluation.

Uses the AI Hub's unified chat proxy (``proxy_chat_completion``) so all
provider config, API keys, and model selection stay in the DB — no env
vars needed on the frontend side.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.schemas.ai import (
    ChatCompletionRequest,
    ChatMessage,
)

logger = logging.getLogger(__name__)

# ══════════════════════════════════════════════════════════════════════════
# Name validation — reject AI-hallucinated non-names
# ══════════════════════════════════════════════════════════════════════════

# Keywords that MUST NOT appear anywhere in a name
_NAME_BLACKLIST = [
    # Job titles
    "工程师", "经理", "专员", "总监", "主管", "助理", "实习生", "顾问",
    "架构师", "研究员", "分析师", "科学家", "开发者", "程序员",
    # Department/role descriptors
    "开发", "前端", "后端", "算法", "测试", "运维", "产品", "设计", "运营",
    "数据", "安全", "售前", "销售", "市场", "人力", "财务", "行政",
    # Tech skills (sometimes AI confuses them with names)
    "Java", "Python", "React", "Vue", "Spring", "Golang", "Node", "Angular",
    "Docker", "Kubernetes", "Android", "iOS", "Flutter", "Redis", "MySQL",
    "Linux", "Nginx", "Kafka", "Spark", "Hadoop", "TensorFlow", "PyTorch",
    # Template/boilerplate
    "简历", "个人", "联系", "电话", "手机", "邮箱", "地址", "专业", "学历",
    "学校", "大学", "公司", "有限", "集团", "岗位", "职位", "部门",
    "技术", "研发", "项目", "经验", "教育", "工作",
]

# Common Chinese surnames for positive validation
_COMMON_SURNAMES = set(
    "李王张刘陈杨赵黄周吴徐孙马胡朱郭何罗高林郑梁谢唐许冯宋韩邓彭曹曾田萧"
    "潘袁蔡蒋余于杜叶程魏苏吕丁任卢姚钟姜崔谭陆范汪廖石金韦贾夏付方白邹孟"
    "熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔"
    "沈姚卢冯董苏蒋蔡贾潘余于魏曾邱廖夏赖龚闫常傅康顾侯邵孟龙万段雷汤武"
    "乔贺赖文聂柳申向温樊安殷邢欧颜庄岳齐辛翟鲁覃褚阮童"
)

# Compound (two-character) Chinese surnames
_COMPOUND_SURNAMES = {
    "欧阳", "上官", "司马", "诸葛", "东方", "慕容", "令狐", "皇甫",
    "尉迟", "公羊", "澹台", "公冶", "太史", "申屠", "公孙", "轩辕",
    "独孤", "夏侯", "万俟", "闻人", "长孙", "鲜于", "司空", "宗政",
    "濮阳", "淳于", "单于", "闾丘",
}

def _validate_name(name: str) -> str:
    """Validate and sanitize an AI-extracted name.

    Returns the cleaned name, or empty string if it looks like a non-name.
    """
    if not name or not name.strip():
        return ""

    raw = name.strip()

    # Strip common delimiters and artifacts
    import re
    raw = re.sub(r"[|｜\d@#$%^&*()+=\[\]{}/<>~`：:，,。；;！!？?]", "", raw)

    # Collapse spaces between CJK characters (common OCR artifact: "张 三" → "张三")
    raw = re.sub(r"([一-鿿])\s+([一-鿿])", r"\1\2", raw)
    raw = raw.strip()

    # ── Check blacklist keywords (case-insensitive for English) ──
    raw_lower = raw.lower()
    for kw in _NAME_BLACKLIST:
        if kw.lower() in raw_lower:
            logger.info("Name rejected (contains blacklisted keyword '%s'): %r", kw, raw)
            return ""

    # ── Chinese name: should be 2-4 CJK chars ──
    is_cjk = bool(re.fullmatch(r"[一-鿿]{2,4}", raw))
    if is_cjk:
        # Check surname: single-char surname (most common) or compound surname
        has_valid_surname = False
        if raw[0] in _COMMON_SURNAMES:
            has_valid_surname = True
        elif len(raw) >= 3 and raw[:2] in _COMPOUND_SURNAMES:
            has_valid_surname = True
        # For 4-char names, also accept if first 2 chars are a compound surname
        elif len(raw) == 4 and raw[:2] in _COMPOUND_SURNAMES:
            has_valid_surname = True

        if not has_valid_surname:
            logger.info("Name rejected (CJK name '%s' has no known surname): %r", raw[:2], raw)
            return ""
        return raw

    # ── English name: 2-30 chars, alphabetic + spaces/dots/hyphens/apostrophes ──
    is_english = bool(re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ\s.\-']{1,29}", raw))
    if is_english:
        # Must have at least one space (first + last name) or be clearly a name
        parts = [p for p in raw.split() if p]
        if len(parts) >= 2:
            return raw
        # Single word: could be a first name or could be a skill keyword
        # Reject single-word names that look like common English words / tech terms
        if len(parts) == 1:
            common_words = {
                "java", "python", "react", "vue", "spring", "golang", "node", "angular",
                "docker", "kubernetes", "android", "ios", "flutter", "redis", "mysql",
                "linux", "nginx", "kafka", "spark", "hadoop", "git", "devops", "frontend",
                "backend", "fullstack", "developer", "engineer", "manager", "designer",
            }
            if raw_lower in common_words:
                logger.info("Name rejected (single English word matches tech term): %r", raw)
                return ""
            return raw
        return raw

    # ── Mixed or unrecognized format ──
    # If it contains any non-ASCII, non-Latin chars that aren't CJK, reject
    if re.search(r"[^一-鿿A-Za-zÀ-ÖØ-öø-ÿ\s.\-']", raw):
        logger.info("Name rejected (unrecognized characters): %r", raw)
        return ""

    # Allow short mixed names like "Alice王" or CJK+English known patterns
    if 2 <= len(raw) <= 30:
        # But still apply blacklist check (already done above)
        return raw

    logger.info("Name rejected (doesn't match CJK or English patterns): %r", raw)
    return ""

# ══════════════════════════════════════════════════════════════════════════
# System prompts
# ══════════════════════════════════════════════════════════════════════════

_EXTRACT_SYSTEM = """你是专业简历解析专家。从 OCR 扫描或原始简历文本中客观提取信息，只返回 JSON。

字段：
- name: 候选人真实姓名。**极其重要**——只提取真实的人名！
  * 中文名：2-4个汉字，由百家姓开头（如"张三"、"王建国"、"欧阳娜娜"），OCR可能有空格（"张 三"→"张三"）
  * 英文名：如"John Smith"、"Alice Wang"
  * **绝对不要返回以下内容作为名字**：
    - 职位头衔：工程师、经理、专员、开发、前端、后端、算法、测试、产品、设计、运营、总监、主管、助理、实习生
    - 技术词汇：Java、Python、React、Vue、Spring、Golang、Android、iOS、Docker、Kubernetes
    - 公司/学校名：阿里巴巴、腾讯、百度、清华、北大
    - 部门名称：技术部、研发中心、数据组
    - 简历模板词：简历、个人简历、联系方式
  * 简历开头常见模式：「姓名：张三」或单独一行放名字。如果你不确定那是名字还是职位，留空 ""
- skills: 技术/职业技能列表（最多8项），只提取客观出现在文本中的技能
- years: 工作年限整数，找不到则为0
- education: "博士"|"硕士"|"本科"|"专科"|"高中及以下"
- experience: 最近或核心工作经历摘要（200字内，中文，找不到则为""）

不要编造，不要输出JSON以外的内容。"""

_EVALUATE_SYSTEM = """你是资深招聘评估专家。根据岗位要求和候选人简历，客观量化评估人岗匹配度。

## 评分规则（0-100）
- 90-100: 卓越匹配 — 技能、经验几乎全覆盖岗位要求
- 75-89: 优秀匹配 — 核心技能高度吻合
- 60-74: 良好匹配 — 基础匹配，1-2项关键技能需补强
- 40-59: 待观察 — 部分相关但不直接对口
- 20-39: 差距较大 — 关联度低
- 0-19: 严重不匹配

## 输出格式
只返回 JSON：
{
  "score": 整数 0-100,
  "matchLevel": "卓越匹配"|"优秀匹配"|"良好匹配"|"待观察"|"差距较大",
  "radar": { "technical": 0-100, "experience": 0-100, "collaboration": 0-100, "education": 0-100, "softSkills": 0-100 },
  "experienceMatch": { "relevance": 0-100, "alignment": 0-100 },
  "skillGaps": ["缺失技能1","缺失技能2"],
  "highlights": ["匹配点1","匹配点2","匹配点3"],
  "recommendation": "综合推荐评语（中文，50-100字）"
}

## 原则
1. 基于简历事实，不要编造
2. 有证据给高分，无证据给中等分(50)
3. score 是综合加权结果
4. skillGaps 列出简历中确实缺少的关键技能
5. highlights 总结2-3条核心匹配点
6. 所有文本使用简体中文"""


# ══════════════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════════════

def _build_extract_prompt(resume_text: str) -> str:
    return f"OCR简历文本：\n{resume_text[:3000]}"


def _build_evaluate_prompt(
    job_title: str,
    job_description: str,
    job_requirements: str,
    resume_text: str,
) -> str:
    return (
        f"岗位名称：{job_title}\n"
        f"岗位描述：{job_description}\n"
        f"岗位要求：{job_requirements}\n\n"
        f"候选人简历：\n{resume_text[:3000]}"
    )


def _parse_json_response(text: str) -> dict[str, Any]:
    """Extract JSON from model response — handles markdown fences and trailing text."""
    text = (text or "").strip()
    # Remove markdown code fences
    if text.startswith("```"):
        lines = text.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try to find a JSON object in the text
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                pass
        raise ValueError(f"无法解析 AI 返回的 JSON。原始响应: {text[:200]}")


async def _call_ai(
    system_prompt: str,
    user_message: str,
    task_type: str = "chat",
    model_id: int | None = None,
    model_name: str | None = None,
    provider_id: int | None = None,
) -> dict[str, Any]:
    """Call the AI Hub's unified chat proxy. Returns the parsed JSON response.

    Resolution priority:
    1. Explicit ``model_id`` (direct DB id)
    2. Explicit ``model_name`` + ``provider_id``
    3. Task-type config in ``ai_task_config`` table
    4. Auto-select: first active provider with a valid key
    On upstream billing/HTTP errors, remaining active chat models are tried.
    """
    from app.services.ai_hub import (
        _is_chat_model,
        get_models,
        get_providers,
        proxy_chat_completion,
        resolve_model_for_task,
    )

    targets: list[tuple[dict, dict]] = []
    seen: set[int] = set()

    result = resolve_model_for_task(task_type) if model_id is None else None
    if model_id is None and model_name is not None and provider_id is not None:
        result = None
    if result is not None:
        targets.append(result)
        seen.add(int(result[1]["id"]))
    elif model_id is not None or (model_name is not None and provider_id is not None):
        from app.services.ai_hub import get_model, get_provider
        model = get_model(int(model_id)) if model_id is not None else None
        provider = get_provider(int(model["provider_id"])) if model else (
            get_provider(int(provider_id)) if provider_id is not None else None
        )
        if provider and model:
            targets.append((provider, model))
            seen.add(int(model["id"]))

    providers = get_providers(is_active=True, page_size=20)
    keyed = sorted(
        [p for p in providers["items"] if p.get("api_key_configured")],
        key=lambda p: p.get("sort_order", 99),
    )
    for provider in keyed:
        models = get_models(provider_id=provider["id"], is_active=True, page_size=20)
        for model in models["items"]:
            mid = int(model["id"])
            if mid in seen or not _is_chat_model(model):
                continue
            seen.add(mid)
            targets.append((provider, model))

    if not targets:
        raise ValueError(
            "未找到可用的 AI 模型。请确认：\n"
            "1. Admin Panel → AI Hub 中至少有一个供应商配置了有效的 API Key\n"
            "2. 该供应商下有活跃的 LLM 模型\n"
            f"3. 或为任务「{task_type}」指定首选模型"
        )

    last_error: Exception | None = None
    for provider, model in targets:
        req = ChatCompletionRequest(
            model_id=model["id"],
            model_name=model["model_id"],
            provider_id=provider["id"],
            messages=[
                ChatMessage(role="system", content=system_prompt),
                ChatMessage(role="user", content=user_message),
            ],
            temperature=0.3,
            max_tokens=2048,
        )
        try:
            response = await proxy_chat_completion(req)
            content = response.choices[0].message.content if response.choices else ""
            # #region agent log
            try:
                import json as _json
                from pathlib import Path as _Path
                _line = _json.dumps({
                    "sessionId": "ac4de3",
                    "runId": "eval-debug",
                    "hypothesisId": "O2",
                    "location": "ai_resume.py:_call_ai",
                    "message": "ai call succeeded",
                    "data": {
                        "taskType": task_type,
                        "provider": provider.get("name"),
                        "model": model.get("model_id"),
                    },
                    "timestamp": int(__import__("time").time() * 1000),
                }, ensure_ascii=False) + "\n"
                _root = _Path(__file__).resolve().parents[2]
                for _target in (_root / "debug-ac4de3.log", _root / ".cursor" / "debug-ac4de3.log"):
                    with _target.open("a", encoding="utf-8") as _fh:
                        _fh.write(_line)
            except Exception:
                pass
            # #endregion
            return _parse_json_response(content)
        except ValueError as exc:
            last_error = exc
            # #region agent log
            try:
                import json as _json
                from pathlib import Path as _Path
                _line = _json.dumps({
                    "sessionId": "ac4de3",
                    "runId": "eval-debug",
                    "hypothesisId": "O2",
                    "location": "ai_resume.py:_call_ai",
                    "message": "ai call failed, trying next",
                    "data": {
                        "taskType": task_type,
                        "provider": provider.get("name"),
                        "model": model.get("model_id"),
                        "error": str(exc)[:240],
                    },
                    "timestamp": int(__import__("time").time() * 1000),
                }, ensure_ascii=False) + "\n"
                _root = _Path(__file__).resolve().parents[2]
                for _target in (_root / "debug-ac4de3.log", _root / ".cursor" / "debug-ac4de3.log"):
                    with _target.open("a", encoding="utf-8") as _fh:
                        _fh.write(_line)
            except Exception:
                pass
            # #endregion
            continue

    raise last_error or ValueError("AI 调用失败")


# ══════════════════════════════════════════════════════════════════════════
# Public API
# ══════════════════════════════════════════════════════════════════════════


async def extract_resume_fields_ai(
    resume_text: str,
    model_id: int | None = None,
    model_name: str | None = None,
    provider_id: int | None = None,
) -> dict[str, Any]:
    """Use AI to extract structured fields from resume text."""
    user_msg = _build_extract_prompt(resume_text)
    raw = await _call_ai(
        _EXTRACT_SYSTEM,
        user_msg,
        task_type="resume_extract",
        model_id=model_id,
        model_name=model_name,
        provider_id=provider_id,
    )
    # Validate AI-returned name; clear it if it looks like a job title / skill keyword
    raw["name"] = _validate_name(str(raw.get("name") or ""))
    return raw


async def evaluate_candidate_ai(
    resume_text: str,
    job_title: str,
    job_description: str = "",
    job_requirements: str = "",
    model_id: int | None = None,
    model_name: str | None = None,
    provider_id: int | None = None,
) -> dict[str, Any]:
    """Use AI to score candidate-job match."""
    user_msg = _build_evaluate_prompt(
        job_title, job_description, job_requirements, resume_text,
    )
    return await _call_ai(
        _EVALUATE_SYSTEM,
        user_msg,
        task_type="resume_evaluate",
        model_id=model_id,
        model_name=model_name,
        provider_id=provider_id,
    )


# ══════════════════════════════════════════════════════════════════════════
# Candidate comparison
# ══════════════════════════════════════════════════════════════════════════

_COMPARE_SYSTEM = """你是资深招聘评估专家。请客观对比两位候选人，帮助 HR 做出明智的录用决策。

## 对比维度
从以下 5 个维度逐项分析：
1. 技能覆盖 — 技术栈的广度、深度与岗位相关度
2. 经验匹配 — 项目经验、行业背景与年限
3. 学历背景 — 学历层次与专业对口程度
4. 项目经历 — 项目复杂度、角色与成果
5. 协作能力 — 团队协作、沟通与领导力证据

## 输出格式（只返回 JSON，中文）
{
  "summary": "50-100字的综合对比结论",
  "strengths": {
    "candidateA": ["候选人 A 的优势项1", "优势项2"],
    "candidateB": ["候选人 B 的优势项1", "优势项2"]
  },
  "weaknesses": {
    "candidateA": ["候选人 A 的短板1"],
    "candidateB": ["候选人 B 的短板1"]
  },
  "recommendation": "明确的录用建议（50-80字），说明优先推荐哪位及其核心理由",
  "dimensionComparison": {
    "技能覆盖": {"candidateA": 85, "candidateB": 72, "comment": "简要评语"},
    "经验匹配": {"candidateA": 80, "candidateB": 88, "comment": "简要评语"},
    "学历背景": {"candidateA": 75, "candidateB": 80, "comment": "简要评语"},
    "项目经历": {"candidateA": 82, "candidateB": 70, "comment": "简要评语"},
    "协作能力": {"candidateA": 78, "candidateB": 85, "comment": "简要评语"}
  }
}

## 原则
1. 基于给定数据客观分析，不编造信息
2. 明确指出各自优势和短板
3. 分数采用百分制
4. 所有文本使用简体中文"""


def _build_compare_prompt(
    candidate_a: dict[str, Any],
    candidate_b: dict[str, Any],
    job_context: dict[str, Any] | None = None,
) -> str:
    """Build the user prompt for candidate comparison."""
    def fmt(c: dict[str, Any]) -> str:
        skills = "、".join(c.get("skills", []) or []) or "未提供"
        return (
            f"姓名: {c.get('name', '匿名')}\n"
            f"技能: {skills}\n"
            f"工作年限: {c.get('experienceYears', '未提供')} 年\n"
            f"学历: {c.get('education', '未提供')}\n"
            f"项目协作评分: {c.get('projectScore', '未提供')}\n"
            f"协作能力评分: {c.get('collaborationScore', '未提供')}\n"
            f"简历摘要: {c.get('profileText', '未提供')[:300]}"
        )

    prompt = (
        f"候选人 A:\n{fmt(candidate_a)}\n\n"
        f"候选人 B:\n{fmt(candidate_b)}"
    )

    if job_context and job_context.get("title"):
        prompt += (
            f"\n\n目标岗位: {job_context.get('title', '')}\n"
            f"岗位要求: {job_context.get('requirements', '')}"
        )

    return prompt


async def compare_candidates_ai(
    candidate_a: dict[str, Any],
    candidate_b: dict[str, Any],
    job_context: dict[str, Any] | None = None,
    model_id: int | None = None,
    model_name: str | None = None,
    provider_id: int | None = None,
) -> dict[str, Any]:
    """Use AI to compare two candidates and generate analysis."""
    user_msg = _build_compare_prompt(candidate_a, candidate_b, job_context)
    return await _call_ai(
        _COMPARE_SYSTEM,
        user_msg,
        task_type="candidate_compare",
        model_id=model_id,
        model_name=model_name,
        provider_id=provider_id,
    )
