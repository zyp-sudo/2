import json
import math
import re
from collections import Counter

try:
    from .bilingual_matching import normalize_for_match, skill_hits
except ImportError:  # Direct execution from the scripts directory.
    from bilingual_matching import normalize_for_match, skill_hits


# ── Unified keyword matching ─────────────────────────────────────────────────
# Short English tokens that MUST use word-boundary matching to avoid
# false positives: "go" inside "good"/"goal"/"ongoing", "ai" inside "main",
# "ui" inside "equipment", "qa" inside "Iraq", "bi" inside "mobile", etc.
SHORT_ENGLISH_TOKENS = frozenset({
    "go", "ai", "ui", "ux", "qa", "bi", "rag", "c", "r", "cpp", "c++", "c#",
})


def _is_cjk(text: str) -> bool:
    """True if the text contains any CJK (Chinese/Japanese/Korean) character."""
    return any("一" <= ch <= "鿿" or "぀" <= ch <= "ヿ" or
               "가" <= ch <= "힯" for ch in text)


def keyword_match(keyword: str, text: str) -> bool:
    """Match a single keyword against text with appropriate boundary rules.

    - Chinese/CJK keywords: substring match (Chinese has natural word boundaries).
    - Pure Latin-script keywords: word-boundary match via
      ``(?<![a-z0-9])...(?![a-z0-9])`` so short tokens like ``go``, ``ai``,
      ``ui`` do not fire inside unrelated words.
    - Special tokens ``c++``, ``cpp``, ``c#`` get the same boundary treatment.

    Returns True if the keyword is found in *text*.
    """
    if not keyword or not keyword.strip():
        return False
    kw = keyword.lower().strip()
    text_lower = text.lower()

    if _is_cjk(kw):
        # Chinese or mixed keyword – substring match is safe
        return kw in text_lower

    # Pure Latin/numeric keyword – use word-boundary match
    return bool(re.search(
        rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])",
        text_lower,
    ))


def any_keyword_match(keywords, text: str) -> bool:
    """Return True if *any* keyword in *keywords* matches *text*."""
    return any(keyword_match(kw, text) for kw in keywords)


def keyword_match_with_source(keywords, text: str, source_label: str = ""):
    """Return ``(matched_keyword, source_label)`` or ``(None, "")``.

    The *source_label* identifies which field (title, category, responsibility,
    requirement) produced the match for auditability.
    """
    for kw in keywords:
        if keyword_match(kw, text):
            return (kw, source_label)
    return (None, "")


SKILL_ALIASES = {
    "Java": ["java", "jvm", "spring", "spring boot", "spring cloud"],
    "Python": ["python", "django", "flask", "fastapi"],
    "Go": ["go", "golang"],
    "C++": ["c++", "cpp"],
    "JavaScript": ["javascript", "typescript", "node.js", "nodejs"],
    "React": ["react", "next.js", "nextjs"],
    "Vue": ["vue", "vue.js"],
    "SQL": ["sql", "mysql", "postgresql", "oracle", "数据库"],
    "Redis": ["redis", "缓存"],
    "Kafka": ["kafka", "消息队列"],
    "Docker": ["docker", "容器"],
    "Kubernetes": ["kubernetes", "k8s", "云原生", "容器编排"],
    "Linux": ["linux"],
    "Microservices": ["microservice", "microservices", "微服务", "分布式"],
    "DevOps": ["devops", "ci/cd", "自动化部署", "工程效能"],
    "Big Data": ["大数据", "hadoop", "spark", "flink", "hive"],
    "Data Warehouse": ["数据仓库", "数仓", "etl"],
    "Machine Learning": ["机器学习", "machine learning", "tensorflow", "pytorch", "sklearn"],
    "Deep Learning": ["深度学习", "神经网络"],
    "NLP": ["nlp", "自然语言处理", "语义分析", "命名实体"],
    "LLM": ["llm", "大模型", "large language model", "aigc", "生成式ai"],
    "RAG": ["rag", "检索增强", "知识库问答"],
    "Vector Search": ["向量检索", "embedding", "向量数据库", "faiss"],
    "Testing": ["测试", "qa", "自动化测试", "性能测试"],
    "Security": ["安全", "风控", "攻防", "漏洞", "合规"],
    "Product": ["产品经理", "产品"],
    "Marketing": ["marketing", "增长", "运营", "seo", "商业化"],
    "Design": ["设计", "ui", "ux", "交互", "视觉"],
    "Excel": ["excel", "vlookup", "pivot"],
    "Unity": ["unity", "cocos", "游戏引擎"],
    "Android": ["android", "kotlin"],
    "iOS": ["ios", "swift", "objective-c"],
    "Prompt Engineering": ["prompt", "提示词", "prompt engineering"],
}


SKILL_DIMENSIONS = {
    "Java": "编程语言",
    "Python": "编程语言",
    "Go": "编程语言",
    "C++": "编程语言",
    "JavaScript": "编程语言",
    "React": "前端开发",
    "Vue": "前端开发",
    "Android": "移动客户端",
    "iOS": "移动客户端",
    "Unity": "游戏客户端",
    "SQL": "数据技术",
    "Redis": "数据存储",
    "Kafka": "中间件",
    "Docker": "云原生",
    "Kubernetes": "云原生",
    "Linux": "基础设施",
    "Microservices": "系统架构",
    "DevOps": "工程效能",
    "Big Data": "数据工程",
    "Data Warehouse": "数据工程",
    "Machine Learning": "人工智能",
    "Deep Learning": "人工智能",
    "NLP": "人工智能",
    "LLM": "人工智能",
    "RAG": "人工智能",
    "Vector Search": "人工智能",
    "Prompt Engineering": "人工智能",
    "Testing": "质量保障",
    "Security": "安全合规",
    "Product": "产品运营",
    "Marketing": "产品运营",
    "Design": "设计体验",
    "Excel": "办公分析",
}


CAPABILITY_GROUPS = {
    "编程语言": "工程基础能力",
    "前端开发": "工程研发能力",
    "移动客户端": "工程研发能力",
    "游戏客户端": "工程研发能力",
    "数据技术": "数据能力",
    "数据存储": "数据能力",
    "中间件": "工程基础能力",
    "云原生": "基础设施能力",
    "基础设施": "基础设施能力",
    "系统架构": "工程研发能力",
    "工程效能": "工程研发能力",
    "数据工程": "数据能力",
    "人工智能": "智能技术能力",
    "质量保障": "工程质量能力",
    "安全合规": "安全能力",
    "产品运营": "业务能力",
    "设计体验": "体验能力",
    "办公分析": "通用能力",
}


CATEGORY_RULES = [
    ("ai_algorithm", ["大模型", "aigc", "人工智能", "机器学习", "深度学习", "算法", "nlp", "llm", "rag", "模型",
                      "machine learning", "deep learning", "artificial intelligence",
                      "ai scientist", "ai researcher", "algorithm",
                      "research scientist", "机器学习工程师"]),
    ("data_engineering", ["大数据", "数据开发", "数据工程", "数据仓库", "数仓", "数据分析", "etl",
                          "hadoop", "spark", "flink", "hive", "bi engineer", "data engineer", "数据架构"]),
    ("frontend_client", ["前端", "frontend", "front end", "react", "vue", "android", "ios",
                          "客户端", "移动端", "小游戏", "unity", "web developer", "web 前端"]),
    ("cloud_infra", ["云原生", "云计算", "运维", "sre", "devops", "kubernetes", "k8s", "docker",
                      "linux", "基础架构", "platform engineer", "infrastructure"]),
    ("security", ["安全工程师", "security engineer", "风控", "攻防", "漏洞", "合规",
                  "渗透测试", "安全架构"]),
    ("testing_quality", ["测试工程师", "testing engineer", "qa engineer", "quality assurance",
                          "自动化测试", "性能测试", "质量保障"]),
    ("product_operation", ["产品经理", "product manager", "project manager", "项目经理",
                            "运营", "商业化", "用户增长", "marketing", "sales"]),
    ("design", ["设计师", "designer", "交互设计", "ui designer", "ux designer", "视觉设计", "用研"]),
    ("backend_engineering", ["后台", "后端", "backend", "server", "java", "golang",
                              "分布式", "微服务", "接口", "后端开发", "后台开发", "服务端"]),
]

# Generic (ambiguous) keywords that appear commonly in non-tech contexts.
# For these, a match in title or category is required; matches found ONLY in
# responsibility/requirement text are not strong enough to classify the job.
AMBIGUOUS_CATEGORY_KEYWORDS = frozenset({
    "安全", "security", "测试", "testing", "质量", "设计", "design",
    "ui", "ux", "产品", "运营", "marketing", "sales",
})


ROLE_RULES = [
    # Most-specific rules first — order matters for first-match-wins
    ("java-backend-engineer", "Java 后端工程师", ["java", "spring", "jvm"]),
    ("ai-algorithm-engineer", "AI 算法工程师",
     ["算法", "机器学习", "深度学习", "nlp", "llm", "大模型", "aigc", "rag",
      "machine learning", "deep learning", "artificial intelligence",
      "algorithm", "ai scientist", "ai researcher",
      "research scientist", "data scientist", "计算机视觉"]),
    ("data-engineer", "数据工程师",
     ["数据开发", "数据工程", "大数据", "数仓", "etl", "hadoop", "spark", "flink",
      "data engineer", "bi engineer", "bi developer", "bi analyst", "bi"]),
    ("cloud-sre-engineer", "云原生/SRE 工程师",
     ["sre", "devops", "运维", "kubernetes", "k8s", "云原生"]),
    ("security-engineer", "安全工程师",
     ["安全工程师", "security engineer", "风控", "攻防", "漏洞", "渗透测试", "安全架构"]),
    ("testing-engineer", "测试工程师",
     ["测试工程师", "testing engineer", "qa engineer", "自动化测试", "性能测试",
      "quality assurance"]),
    ("frontend-engineer", "前端工程师",
     ["前端", "frontend", "front end", "react", "vue", "web developer", "web 前端"]),
    ("mobile-engineer", "移动端工程师",
     ["android", "ios", "客户端", "移动端", "sdk"]),
    ("game-client-engineer", "游戏客户端工程师",
     ["unity", "cocos", "游戏客户端", "小游戏", "渲染"]),
    ("backend-engineer", "后端工程师",
     ["backend", "server", "后端", "后台", "服务端", "微服务", "golang", "go"]),
    ("product-manager", "产品经理",
     ["产品经理", "product manager", "project manager", "项目经理"]),
    ("operations-specialist", "运营",
     ["运营", "增长", "商业化", "marketing", "sales"]),
    ("designer", "设计师",
     ["设计师", "designer", "交互设计", "ui designer", "ux designer", "视觉设计"]),
]

# Generic role keywords — these appear in non-tech job titles too.
# A match found ONLY in category/context (not title) is weak evidence.
AMBIGUOUS_ROLE_KEYWORDS = frozenset({
    "安全", "security", "测试", "testing", "qa", "设计", "design",
    "ui", "ux", "产品", "运营", "marketing", "sales", "backend", "server",
    "后端", "后台", "web", "数据",
})


EDUCATION_ORDER = {
    "": 0,
    "高中": 1,
    "大专": 2,
    "本科": 3,
    "硕士": 4,
    "博士": 5,
}


COMPILED_SKILL_CANDIDATES = {
    skill: [
        (candidate, normalize_for_match(candidate))
        for candidate in [skill] + aliases
        if normalize_for_match(candidate)
    ]
    for skill, aliases in SKILL_ALIASES.items()
}


def normalize_text(value):
    value = re.sub(r"<[^>]+>", " ", str(value or ""))
    return re.sub(r"\s+", " ", value).strip()


def slug(value):
    value = normalize_text(value).lower()
    value = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", value).strip("-")
    return value or "unknown"


def extract_skill_evidence(text):
    normalized = normalize_text(text)
    normalized_for_match = normalize_for_match(normalized)
    found = []
    for skill, candidates in COMPILED_SKILL_CANDIDATES.items():
        for candidate, candidate_key in candidates:
            candidate_lower = candidate.lower().strip()
            if candidate_lower in {"c++", "cpp"}:
                matched = bool(re.search(r"(?<![a-z0-9])(c\+\+|cpp)(?![a-z0-9])", normalized.lower()))
            elif re.fullmatch(r"[a-z0-9 ]+", candidate_key):
                matched = bool(
                    re.search(
                        rf"(?<![a-z0-9]){re.escape(candidate_key)}(?![a-z0-9])",
                        normalized_for_match,
                    )
                )
            else:
                matched = candidate_key in normalized_for_match
            if matched:
                found.append({
                    "skill": skill,
                    "matched": candidate,
                    "dimension": SKILL_DIMENSIONS.get(skill, "其他能力"),
                })
                break
    return found


def extract_skills(text):
    return [item["skill"] for item in extract_skill_evidence(text)]


def classify_job(title, category, responsibility, requirement, skills, *,
                  return_evidence=False):
    """Classify a job into a high-level category using word-boundary matching.

    Matching priority (strongest first):
    1. Keyword found in job *title*
    2. Keyword found in *category* field
    3. Keyword found in *requirement* or *responsibility* (only for
       non-ambiguous / specific technical keywords)

    Ambiguous (generic) keywords like "安全", "测试", "设计", "产品" that
    appear only in responsibility text are skipped — they are too common in
    non-technical job descriptions to be reliable classifiers.

    Returns ``category_id`` (str) by default.
    When *return_evidence* is True, returns ``(category_id, match_source)``.
    """
    title_text = normalize_text(title).lower()
    cat_text = normalize_text(category).lower()
    req_text = normalize_text(requirement).lower()
    resp_text = normalize_text(responsibility).lower()

    # ── Stage 1: title match ──
    for rule_idx, (category_id, keywords) in enumerate(CATEGORY_RULES):
        for kw in keywords:
            if keyword_match(kw, title_text):
                if return_evidence:
                    return (category_id, {
                        "rule_index": rule_idx, "matched_keyword": kw,
                        "source_field": "title", "confidence": "high",
                    })
                return category_id

    # ── Stage 2: category field match ──
    for rule_idx, (category_id, keywords) in enumerate(CATEGORY_RULES):
        for kw in keywords:
            if keyword_match(kw, cat_text):
                if return_evidence:
                    return (category_id, {
                        "rule_index": rule_idx, "matched_keyword": kw,
                        "source_field": "category", "confidence": "high",
                    })
                return category_id

    # ── Stage 3: requirement / responsibility (specific keywords only) ──
    for rule_idx, (category_id, keywords) in enumerate(CATEGORY_RULES):
        for kw in keywords:
            kw_norm = kw.lower().strip()
            # Skip ambiguous keywords that appear only in desc text
            if kw_norm in AMBIGUOUS_CATEGORY_KEYWORDS:
                continue
            if keyword_match(kw, req_text):
                if return_evidence:
                    return (category_id, {
                        "rule_index": rule_idx, "matched_keyword": kw,
                        "source_field": "requirement", "confidence": "medium",
                    })
                return category_id
            if keyword_match(kw, resp_text):
                if return_evidence:
                    return (category_id, {
                        "rule_index": rule_idx, "matched_keyword": kw,
                        "source_field": "responsibility", "confidence": "low",
                    })
                return category_id

    if return_evidence:
        return ("other", {"rule_index": -1, "matched_keyword": "",
                          "source_field": "", "confidence": "none"})
    return "other"


def infer_role(title, category, normalized_category, skills, *,
                return_evidence=False):
    """Infer the canonical role from job title and category.

    Title is the strongest signal; category and normalized_category provide
    weak supporting evidence.  Skills are deliberately excluded from the
    role-inference text to prevent a single generic skill (e.g. "SQL") from
    pulling a non-technical job into a technical role.

    Returns ``(role_id, role_name)`` by default.
    When *return_evidence* is True, returns ``(role_id, role_name, evidence)``.
    """
    # ── Stage 1: title-only match (strongest signal) ──
    title_text = normalize_text(title).lower()
    for rule_idx, (role_id, role_name, keywords) in enumerate(ROLE_RULES):
        matched_kw, _ = keyword_match_with_source(keywords, title_text, "title")
        if matched_kw:
            if return_evidence:
                return (role_id, role_name, {
                    "rule_index": rule_idx,
                    "matched_keyword": matched_kw,
                    "source_field": "title",
                    "confidence": "high",
                })
            return (role_id, role_name)

    # ── Stage 2: title + category (weaker signal for ambiguous titles) ──
    context_text = " ".join([
        title_text,
        normalize_text(category).lower(),
        normalize_text(normalized_category).lower(),
    ])
    for rule_idx, (role_id, role_name, keywords) in enumerate(ROLE_RULES):
        matched_kw, _ = keyword_match_with_source(keywords, context_text, "context")
        if matched_kw:
            if return_evidence:
                return (role_id, role_name, {
                    "rule_index": rule_idx,
                    "matched_keyword": matched_kw,
                    "source_field": "title+category",
                    "confidence": "medium",
                })
            return (role_id, role_name)

    # ── Stage 3: fallback – clean title as role name ──
    cleaned = re.sub(r"[（(].*?[）)]", "", normalize_text(title))
    cleaned = re.sub(
        r"(高级|资深|专家|实习|校招|社招|初级|中级|senior|staff|principal)",
        "", cleaned, flags=re.I,
    )
    cleaned = normalize_text(cleaned) or normalized_category or "其他岗位"
    if return_evidence:
        return (f"role-{slug(cleaned)}", cleaned, {
            "rule_index": -1,
            "matched_keyword": "",
            "source_field": "fallback",
            "confidence": "low",
        })
    return (f"role-{slug(cleaned)}", cleaned)


def capability_dimensions(skills):
    result = []
    for skill in skills:
        dimension = SKILL_DIMENSIONS.get(skill, "其他能力")
        group = CAPABILITY_GROUPS.get(dimension, "其他能力")
        if group not in result:
            result.append(group)
    return result


def capability_scores(skills):
    counts = Counter(capability_dimensions(skills))
    total = max(1, sum(counts.values()))
    return {
        dimension: round(count / total * 100, 2)
        for dimension, count in sorted(counts.items())
    }


def skill_evidence_json(text):
    return json.dumps(extract_skill_evidence(text), ensure_ascii=False, separators=(",", ":"))


def capability_scores_json(skills):
    return json.dumps(capability_scores(skills), ensure_ascii=False, separators=(",", ":"))


def extract_required_years(text):
    text = normalize_text(text)
    values = []
    for match in re.finditer(r"(\d{1,2})\s*(?:年|years?)", text, flags=re.I):
        value = int(match.group(1))
        if 0 <= value < 40:
            values.append(value)
    for chinese, value in {"一年": 1, "两年": 2, "二年": 2, "三年": 3, "四年": 4, "五年": 5, "八年": 8, "十年": 10}.items():
        if chinese in text:
            values.append(value)
    if "不限" in text:
        values.append(0)
    return min(values) if values else 0


def extract_education_level(text):
    text = normalize_text(text).lower()
    for label in ["博士", "硕士", "本科", "大专", "高中"]:
        if label in text:
            return label
    if any(term in text for term in ["master", "mba", "msc"]):
        return "硕士"
    if any(term in text for term in ["bachelor", "undergraduate"]):
        return "本科"
    return ""


def parse_resume_text(text):
    text = normalize_text(text)
    years = extract_required_years(text)
    education = extract_education_level(text)
    skills = extract_skills(text)
    dimensions = capability_dimensions(skills)
    return {
        "skills": skills,
        "years": years,
        "education": education,
        "dimensions": dimensions,
    }


def score_application(job, applicant, outcome_label=""):
    required_skills = [item for item in str(job.get("normalized_skills", "")).split("|") if item]
    applicant_skills = set(applicant.get("skills") or [])
    matched = [skill for skill in required_skills if skill in applicant_skills]
    missing = [skill for skill in required_skills if skill not in applicant_skills]

    skill_match = len(matched) / len(required_skills) if required_skills else 0.45
    job_dimensions = set(capability_dimensions(required_skills))
    applicant_dimensions = set(applicant.get("dimensions") or [])
    dimension_match = len(job_dimensions & applicant_dimensions) / len(job_dimensions) if job_dimensions else 0.45

    required_years = extract_required_years(" ".join([
        job.get("work_years", ""),
        job.get("requirement", ""),
    ]))
    applicant_years = int(applicant.get("years") or 0)
    if required_years <= 0:
        experience_score = 0.75 if applicant_years else 0.55
    else:
        experience_score = min(1.0, applicant_years / required_years)

    required_education = extract_education_level(job.get("requirement", ""))
    applicant_education = applicant.get("education", "")
    required_rank = EDUCATION_ORDER.get(required_education, 0)
    applicant_rank = EDUCATION_ORDER.get(applicant_education, 0)
    education_score = 1.0 if required_rank == 0 or applicant_rank >= required_rank else max(0.35, applicant_rank / required_rank)

    quality_factor = float(job.get("quality_score") or 0) / 100
    relative_score = (
        skill_match * 0.45
        + dimension_match * 0.2
        + experience_score * 0.2
        + education_score * 0.1
        + quality_factor * 0.05
    )

    if str(outcome_label).strip() in {"1", "true", "success", "hired", "offer", "录用", "成功"}:
        relative_score = min(1.0, relative_score + 0.08)
    elif str(outcome_label).strip() in {"0", "false", "reject", "rejected", "失败"}:
        relative_score = max(0.0, relative_score - 0.08)

    # A calibrated heuristic until real application outcome history is available.
    probability = 1 / (1 + math.exp(-5.2 * (relative_score - 0.58)))
    return {
        "matched_skills": matched,
        "missing_skills": missing,
        "skill_match_rate": round(skill_match, 4),
        "dimension_match_rate": round(dimension_match, 4),
        "experience_match_score": round(experience_score, 4),
        "education_match_score": round(education_score, 4),
        "relative_ability_score": round(relative_score * 100, 2),
        "success_probability": round(probability, 4),
        "scoring_basis": "rule_based_skill_dimension_experience_education_quality",
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Regression tests
# ═══════════════════════════════════════════════════════════════════════════════

TECH_CATEGORIES = frozenset({
    "ai_algorithm", "data_engineering", "frontend_client",
    "cloud_infra", "security", "testing_quality", "backend_engineering",
})

TECH_ROLE_IDS = frozenset({
    "java-backend-engineer", "backend-engineer", "frontend-engineer",
    "mobile-engineer", "game-client-engineer", "ai-algorithm-engineer",
    "data-engineer", "cloud-sre-engineer", "security-engineer",
    "testing-engineer",
})

STRONG_NEGATIVES = [
    # (title, category, responsibility, requirement, description)
    ("口腔医生", "医疗健康", "负责口腔诊疗", "持有口腔执业医师资格证",
     "口腔医生不得归入技术岗位"),
    ("护士", "医疗护理", "负责病房护理工作", "持有护士执业证书",
     "护士不得归入技术岗位"),
    ("小学教师", "教育培训", "负责小学数学教学", "持有教师资格证",
     "小学教师不得归入技术岗位"),
    ("普工", "生产制造", "负责生产线操作", "初中学历以上",
     "普工不得归入技术岗位"),
    ("电工", "建筑维修", "负责电气设备维护", "持有电工证",
     "电工不得归入技术岗位"),
    ("厨师", "餐饮服务", "负责中餐烹饪", "持有厨师证",
     "厨师不得归入技术岗位"),
    ("会计", "财务会计", "负责公司账务处理", "持有会计从业资格证",
     "会计不得归入技术岗位"),
    ("销售代表", "销售", "负责区域客户开发与维护", "大专以上学历",
     "销售代表不得归入技术岗位"),
    ("客服专员", "客户服务", "负责客户咨询与投诉处理", "普通话标准",
     "客服不得归入技术岗位"),
    ("保安", "安保服务", "负责园区安全巡逻", "身体健康",
     "保安不得归入技术岗位"),
]

# English sentences containing short tokens that must NOT trigger tech roles
SHORT_TOKEN_NEGATIVES = [
    ("Good communication and goal-oriented dentist", "",
     "包含 'good' 和 'goal' 的英文句子不得触发 Go/后端"),
    ("Sales representative responsible for ongoing growth", "",
     "包含 'ongoing' 和 'growth' 的英文句子不得触发 Go/后端"),
    ("The main objective is to maintain equipment reliability", "",
     "包含 'main' 和 'equipment' 的句子不得触发 AI/UI"),
    ("We need someone with ambition to drive business growth", "",
     "包含 'ambition' 的句子不得仅因 'bi' 触发 BI"),
]

STRONG_POSITIVES = [
    # (title, category, expected_category, expected_role_id, description)
    ("Go 后端工程师", "技术研发", "backend_engineering",
     "backend-engineer", "Go 后端工程师应归入后端"),
    ("Golang Developer", "Engineering", "backend_engineering",
     "backend-engineer", "Golang Developer 应归入后端"),
    ("Java 后端工程师", "技术研发", "backend_engineering",
     "java-backend-engineer", "Java 后端工程师应归入 Java 后端"),
    ("前端 React 工程师", "技术研发", "frontend_client",
     "frontend-engineer", "前端 React 工程师应归入前端"),
    ("算法工程师", "技术研发", "ai_algorithm",
     "ai-algorithm-engineer", "算法工程师应归入 AI 算法"),
    ("数据工程师", "技术研发", "data_engineering",
     "data-engineer", "数据工程师应归入数据工程"),
    ("AI Research Scientist", "Engineering", "ai_algorithm",
     "ai-algorithm-engineer", "AI 科学家应归入 AI 算法"),
    ("Senior QA Engineer", "Engineering", "testing_quality",
     "testing-engineer", "QA 工程师应归入测试"),
    ("BI 数据分析师", "数据", "data_engineering",
     "data-engineer", "BI 分析师应归入数据工程"),
    ("RAG 应用开发工程师", "技术研发", "ai_algorithm",
     "ai-algorithm-engineer", "RAG 工程师应归入 AI 算法"),
]


def run_tests():
    """Run all taxonomy regression tests.

    Returns ``(passed, failed, details)``.
    """
    passed = 0
    failed = 0
    details = []

    def check(condition, label):
        nonlocal passed, failed
        if condition:
            passed += 1
        else:
            failed += 1
            details.append(f"  FAIL: {label}")

    # ── Keyword-level: short tokens do NOT match inside words ──
    check(not keyword_match("go", "good communication"),
          "keyword_match('go', 'good communication') → False")
    check(not keyword_match("go", "ongoing growth"),
          "keyword_match('go', 'ongoing growth') → False")
    check(not keyword_match("go", "goal oriented"),
          "keyword_match('go', 'goal oriented') → False")
    check(keyword_match("go", "go backend developer"),
          "keyword_match('go', 'go backend developer') → True")
    check(keyword_match("go", "精通Go语言开发"),
          "keyword_match('go', '精通Go语言开发') → True")
    check(not keyword_match("ai", "the main issue"),
          "keyword_match('ai', 'the main issue') → False")
    check(not keyword_match("ai", "email notification"),
          "keyword_match('ai', 'email notification') → False")
    check(keyword_match("ai", "ai algorithm engineer"),
          "keyword_match('ai', 'ai algorithm engineer') → True")
    check(not keyword_match("ui", "equipment maintenance"),
          "keyword_match('ui', 'equipment maintenance') → False")
    check(keyword_match("ui", "ui designer"),
          "keyword_match('ui', 'ui designer') → True")
    check(not keyword_match("qa", "Iraq withdrawal"),
          "keyword_match('qa', 'Iraq withdrawal') → False")
    check(keyword_match("qa", "qa engineer"),
          "keyword_match('qa', 'qa engineer') → True")
    check(not keyword_match("bi", "mobile application"),
          "keyword_match('bi', 'mobile application') → False")
    check(keyword_match("bi", "bi analyst"),
          "keyword_match('bi', 'bi analyst') → True")
    check(not keyword_match("rag", "courageous decision"),
          "keyword_match('rag', 'courageous decision') → False")
    check(keyword_match("rag", "rag pipeline"),
          "keyword_match('rag', 'rag pipeline') → True")

    # ── classify_job: strong negatives ──
    for title, cat, resp, req, desc in STRONG_NEGATIVES:
        result, evidence = classify_job(title, cat, resp, req, [], return_evidence=True)
        check(result not in TECH_CATEGORIES,
              f"classify_job('{title}')={result} ∉ TECH (matched: {evidence.get('matched_keyword','')} in {evidence.get('source_field','')}) – {desc}")

    # ── classify_job: short-token English negatives ──
    for text, _, desc in SHORT_TOKEN_NEGATIVES:
        result, evidence = classify_job(text, "", text, "", [], return_evidence=True)
        check(result not in TECH_CATEGORIES,
              f"classify_job('{text[:40]}...')={result} ∉ TECH – {desc}")

    # ── classify_job: strong positives ──
    for title, cat, expected_cat, _, desc in STRONG_POSITIVES:
        result, _ = classify_job(title, cat, "", "", [], return_evidence=True)
        check(result == expected_cat,
              f"classify_job('{title}')={result} == {expected_cat} – {desc}")

    # ── infer_role: strong negatives ──
    for title, cat, resp, req, desc in STRONG_NEGATIVES:
        role_id, role_name, evidence = infer_role(
            title, cat, "", [], return_evidence=True)
        check(role_id not in TECH_ROLE_IDS,
              f"infer_role('{title}')={role_id} ∉ TECH_ROLES – {desc}")

    # ── infer_role: short-token English negatives ──
    for text, _, desc in SHORT_TOKEN_NEGATIVES:
        role_id, role_name, evidence = infer_role(
            text, "", "", [], return_evidence=True)
        check(role_id not in TECH_ROLE_IDS,
              f"infer_role('{text[:40]}...')={role_id} ∉ TECH_ROLES – {desc}")

    # ── infer_role: strong positives ──
    for title, cat, _, expected_role, desc in STRONG_POSITIVES:
        role_id, role_name, _ = infer_role(
            title, cat, "", [], return_evidence=True)
        check(role_id == expected_role,
              f"infer_role('{title}')={role_id} == {expected_role} – {desc}")

    return passed, failed, details


if __name__ == "__main__":
    import sys
    if "--test" in sys.argv:
        p, f, d = run_tests()
        print(f"\n{'='*60}")
        print(f"Taxonomy Tests: {p} passed, {f} failed")
        if d:
            for line in d:
                print(line.replace("∉", "NOT IN"))
        print(f"{'='*60}\n")
        sys.exit(0 if f == 0 else 1)
    else:
        # Quick smoke check on import
        print("job_taxonomy.py loaded successfully")
        print(f"  classify_job('Go 后端工程师', ...) = {classify_job('Go 后端工程师', '技术', '', '', [])}")
        print(f"  classify_job('口腔医生', ...) = {classify_job('口腔医生', '医疗', '', '', [])}")
        print(f"  classify_job('Good communication', ...) = {classify_job('Good communication', '', 'Good communication', '', [])}")
        print("  Run with --test for full regression suite.")
