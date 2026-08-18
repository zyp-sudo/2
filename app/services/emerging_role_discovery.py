"""Large-scale temporal clustering and evidence-grounded role discovery.

The module deliberately has no numerical-ML dependency.  It uses a sparse
inverted index to find candidate cluster leaders, so the common path is close
to O(n * k) rather than an all-pairs O(n^2) comparison.  Every final role card
keeps its supporting record ids and stability diagnostics.
"""

from __future__ import annotations

import asyncio
import csv
import hashlib
import json
import math
import random
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

logger_name = __name__

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT_PATH = _PROJECT_ROOT / "data" / "warehouse" / "elasticsearch_jobs.ndjson"
DEFAULT_ALIAS_PATH = _PROJECT_ROOT / "data" / "kg" / "role_aliases.csv"
DEFAULT_REPORT_PATH = _PROJECT_ROOT / "data" / "competition" / "auto_discovery_report.json"

_DATE_RE = re.compile(r"(?P<year>20\d{2})\D?(?P<month>0[1-9]|1[0-2])\D?(?P<day>0[1-9]|[12]\d|3[01])?")
_EN_RE = re.compile(r"[a-z][a-z0-9+#.\-]{1,30}")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_NOISE_RE = re.compile(
    r"(?:高级|资深|初级|中级|专家|实习生?|校招|社招|急聘|招聘|方向|岗位|职位|"
    r"工程师|开发|研发|经理|主管|专员|顾问|架构师|研究员|分析师|科学家|"
    r"北京|上海|深圳|广州|杭州|成都|武汉|南京|西安|天津|重庆)"
)
_EN_STOP = {
    "senior", "junior", "lead", "manager", "expert", "engineer", "developer",
    "intern", "staff", "principal", "job", "role", "and", "the", "for", "with",
}
_SKILL_NOISE = {"c++", "design", "marketing", "product"}
_CONCEPT_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"(?:ai\s*)?agent(?:ic)?|智能体", "ai_agent"),
    (r"large\s+language\s+model|\bllm\b|大语言模型|大模型", "llm"),
    (r"retrieval.augmented|\brag\b|检索增强", "rag"),
    (r"prompt\s*engineering|提示词", "prompt_engineering"),
    (r"llmops|大模型运维", "llmops"),
    (r"mlops|机器学习运维", "mlops"),
    (r"aigc|生成式\s*ai", "aigc"),
    (r"多模态|multimodal", "multimodal"),
    (r"具身智能|embodied", "embodied_ai"),
    (r"向量数据库|vector\s*database", "vector_database"),
    (r"数据治理|data\s*governance", "data_governance"),
    (r"云原生|cloud.native", "cloud_native"),
    (r"devops", "devops"),
    (r"零信任|zero.trust", "zero_trust"),
)


@dataclass(frozen=True)
class DiscoveryConfig:
    similarity_threshold: float = 0.46
    min_samples: int = 12
    min_sources: int = 2
    min_time_windows: int = 2
    min_stability: float = 0.58
    bootstrap_rounds: int = 12
    bootstrap_fraction: float = 0.80
    max_candidates: int = 30
    max_records: int | None = None
    evidence_limit: int = 30
    include_taxonomy_gaps: bool = False


@dataclass
class JobRecord:
    record_id: str
    title: str
    normalized_title: str
    source_id: str
    published_at: datetime
    category: str
    skills: tuple[str, ...]
    text: str
    features: frozenset[str]


@dataclass
class _Group:
    key: tuple[str, tuple[str, ...], str]
    title: str
    features: frozenset[str]
    records: list[JobRecord] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.records)


@dataclass
class _Cluster:
    cluster_id: int
    groups: list[_Group] = field(default_factory=list)
    feature_counts: Counter[str] = field(default_factory=Counter)
    title_counts: Counter[str] = field(default_factory=Counter)
    skill_counts: Counter[str] = field(default_factory=Counter)
    source_counts: Counter[str] = field(default_factory=Counter)
    window_counts: Counter[str] = field(default_factory=Counter)
    records_count: int = 0
    record_ids: list[str] = field(default_factory=list)
    text_samples: list[str] = field(default_factory=list)
    _signature_cache: frozenset[str] = field(default_factory=frozenset)

    def add(self, group: _Group, evidence_limit: int) -> None:
        self.groups.append(group)
        weight = group.count
        self.records_count += weight
        self.title_counts[group.title] += weight
        self.feature_counts.update({token: weight for token in group.features})
        for record in group.records:
            self.source_counts[record.source_id] += 1
            self.window_counts[_week_key(record.published_at)] += 1
            self.skill_counts.update(skill for skill in record.skills if skill not in _SKILL_NOISE)
            if len(self.record_ids) < evidence_limit:
                self.record_ids.append(record.record_id)
            if record.text and len(self.text_samples) < 8:
                self.text_samples.append(record.text[:600])
        threshold = max(1, math.ceil(self.records_count * 0.20))
        common = {token for token, count in self.feature_counts.items() if count >= threshold}
        if len(common) < 3:
            common.update(token for token, _ in self.feature_counts.most_common(6))
        self._signature_cache = frozenset(common)

    def signature(self) -> frozenset[str]:
        return self._signature_cache


def _normal_text(value: Any) -> str:
    return unicodedata.normalize("NFKC", str(value or "")).strip()


def _parse_date(value: Any) -> datetime | None:
    raw = _normal_text(value)
    if not raw:
        return None
    match = _DATE_RE.search(raw)
    if not match:
        return None
    try:
        return datetime(
            int(match.group("year")),
            int(match.group("month")),
            int(match.group("day") or "1"),
            tzinfo=timezone.utc,
        )
    except ValueError:
        return None


def _week_key(value: datetime) -> str:
    iso = value.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def _canonical_skill(value: str) -> str:
    text = _normal_text(value).lower()
    for pattern, canonical in _CONCEPT_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return canonical
    return re.sub(r"\s+", "_", text)


def _normalize_title(value: str) -> str:
    text = _normal_text(value).lower()
    text = re.sub(r"[（(【\[].*?[）)】\]]", " ", text)
    text = re.sub(r"\b(?:p|t|m)?\d{1,2}\b|j\d{4,}", " ", text)
    text = re.sub(r"[/|｜_,，:：;；·—–-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _features(title: str, skills: Iterable[str], category: str) -> frozenset[str]:
    normalized = _normalize_title(title)
    result: set[str] = set()
    for pattern, canonical in _CONCEPT_PATTERNS:
        if re.search(pattern, normalized, flags=re.IGNORECASE):
            result.add(f"concept:{canonical}")
    for token in _EN_RE.findall(normalized):
        if token not in _EN_STOP and len(token) > 1:
            result.add(f"title:{token}")
    cjk = _NOISE_RE.sub("", "".join(_CJK_RE.findall(normalized)))
    if len(cjk) >= 2:
        result.update(f"cjk:{cjk[i:i + 2]}" for i in range(len(cjk) - 1))
    for skill in skills:
        canonical = _canonical_skill(skill)
        if canonical and canonical not in _SKILL_NOISE:
            result.add(f"skill:{canonical}")
    if category:
        result.add(f"category:{category.lower()}")
    return frozenset(result)


def load_jobs(path: Path = DEFAULT_INPUT_PATH, *, max_records: int | None = None) -> tuple[list[JobRecord], dict[str, int]]:
    """Load, validate and deduplicate NDJSON records."""
    records: list[JobRecord] = []
    seen: set[str] = set()
    stats: Counter[str] = Counter()
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            stats["input_rows"] += 1
            try:
                raw = json.loads(line)
            except json.JSONDecodeError:
                stats["invalid_json"] += 1
                continue
            record_id = _normal_text(raw.get("record_id"))
            title = _normal_text(raw.get("title"))
            published_at = _parse_date(raw.get("published_at"))
            source_id = _normal_text(raw.get("source_id"))
            if not record_id or record_id in seen:
                stats["duplicates_or_missing_id"] += 1
                continue
            if not title or "�" in title or published_at is None or not source_id:
                stats["invalid_core_fields"] += 1
                continue
            seen.add(record_id)
            skills = tuple(
                dict.fromkeys(
                    _canonical_skill(str(item))
                    for item in (raw.get("skills") or [])
                    if _normal_text(item)
                )
            )
            category = _normal_text(raw.get("normalized_category"))
            features = _features(title, skills, category)
            if len(features) < 2:
                stats["insufficient_features"] += 1
                continue
            records.append(
                JobRecord(
                    record_id=record_id,
                    title=title,
                    normalized_title=_normalize_title(title),
                    source_id=source_id,
                    published_at=published_at,
                    category=category,
                    skills=skills,
                    text=_normal_text(raw.get("text")),
                    features=features,
                )
            )
            if max_records is not None and len(records) >= max_records:
                break
    stats["accepted_records"] = len(records)
    return records, dict(stats)


def _token_weight(token: str) -> float:
    if token.startswith("concept:"):
        return 2.4
    if token.startswith("title:") or token.startswith("cjk:"):
        return 1.5
    if token.startswith("skill:"):
        return 1.0
    return 0.25


def _weighted_jaccard(left: Iterable[str], right: Iterable[str]) -> float:
    a, b = set(left), set(right)
    union = a | b
    if not union:
        return 0.0
    return sum(_token_weight(t) for t in a & b) / sum(_token_weight(t) for t in union)


def cluster_jobs(records: list[JobRecord], config: DiscoveryConfig) -> list[_Cluster]:
    """Cluster jobs with a sparse candidate index and deterministic leaders."""
    grouped: dict[tuple[str, tuple[str, ...], str], _Group] = {}
    doc_frequency: Counter[str] = Counter()
    for record in records:
        key = (record.normalized_title, record.skills, record.category)
        if key not in grouped:
            grouped[key] = _Group(key=key, title=record.title, features=record.features)
            doc_frequency.update(record.features)
        grouped[key].records.append(record)

    clusters: list[_Cluster] = []
    inverted: dict[str, set[int]] = defaultdict(set)
    ordered = sorted(grouped.values(), key=lambda g: (-g.count, g.key))
    common_token_limit = max(50, math.ceil(len(ordered) * 0.08))
    for group in ordered:
        eligible_tokens = [token for token in group.features if doc_frequency[token] <= common_token_limit]
        rare_tokens = sorted(
            eligible_tokens or list(group.features),
            key=lambda token: (doc_frequency[token], -_token_weight(token), token),
        )[:6]
        candidate_ids: set[int] = set()
        for token in rare_tokens:
            matches = inverted.get(token, ())
            if len(matches) <= 500:
                candidate_ids.update(matches)
            if len(candidate_ids) > 750:
                candidate_ids = set(sorted(candidate_ids)[:750])
                break
        best_id: int | None = None
        best_score = -1.0
        for cluster_id in sorted(candidate_ids):
            score = _weighted_jaccard(group.features, clusters[cluster_id].signature())
            if score > best_score:
                best_score, best_id = score, cluster_id
        if best_id is None or best_score < config.similarity_threshold:
            best_id = len(clusters)
            clusters.append(_Cluster(cluster_id=best_id))
        cluster = clusters[best_id]
        cluster.add(group, config.evidence_limit)
        for token in group.features:
            inverted[token].add(best_id)
    return clusters


def _entropy_score(counts: Counter[str]) -> float:
    total = sum(counts.values())
    if total <= 0 or len(counts) <= 1:
        return 0.0
    entropy = -sum((n / total) * math.log(n / total) for n in counts.values())
    return min(1.0, entropy / math.log(len(counts)))


def _core_features(groups: list[_Group]) -> set[str]:
    counts: Counter[str] = Counter()
    total = sum(group.count for group in groups)
    for group in groups:
        counts.update({token: group.count for token in group.features})
    threshold = max(1, math.ceil(total * 0.25))
    result = {token for token, count in counts.items() if count >= threshold}
    return result or {token for token, _ in counts.most_common(8)}


def _bootstrap_stability(cluster: _Cluster, config: DiscoveryConfig) -> float:
    if len(cluster.groups) <= 1:
        return 1.0 if cluster.records_count >= config.min_samples else 0.0
    baseline = _core_features(cluster.groups)
    scores: list[float] = []
    seed = int(hashlib.sha256("|".join(sorted(cluster.title_counts)).encode()).hexdigest()[:16], 16)
    rng = random.Random(seed)
    sample_size = max(1, math.ceil(len(cluster.groups) * config.bootstrap_fraction))
    for _ in range(config.bootstrap_rounds):
        selected = rng.sample(cluster.groups, min(sample_size, len(cluster.groups)))
        sampled = _core_features(selected)
        scores.append(len(baseline & sampled) / max(1, len(baseline | sampled)))
    return sum(scores) / len(scores)


def _temporal_profile_stability(cluster: _Cluster) -> float:
    windows = sorted(cluster.window_counts)
    if len(windows) < 2:
        return 0.0
    midpoint = max(1, len(windows) // 2)
    early_windows, late_windows = set(windows[:midpoint]), set(windows[midpoint:])
    early: Counter[str] = Counter()
    late: Counter[str] = Counter()
    for group in cluster.groups:
        for record in group.records:
            target = early if _week_key(record.published_at) in early_windows else late
            target.update(record.features)
    early_core = {token for token, _ in early.most_common(10)}
    late_core = {token for token, _ in late.most_common(10)}
    return len(early_core & late_core) / max(1, len(early_core | late_core))


def _growth_rate(cluster: _Cluster, maximum_date: datetime) -> tuple[float, int, int]:
    cutoff = maximum_date - timedelta(days=28)
    previous = cutoff - timedelta(days=28)
    recent_count = 0
    previous_count = 0
    for group in cluster.groups:
        for record in group.records:
            if cutoff < record.published_at <= maximum_date:
                recent_count += 1
            elif previous < record.published_at <= cutoff:
                previous_count += 1
    rate = (recent_count + 1) / (previous_count + 1) - 1
    return rate, recent_count, previous_count


def _load_known_aliases(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    result: dict[str, str] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            result[_normalize_title(row.get("alias", ""))] = row.get("canonical_role_id", "")
    return result


def _evidence_responsibilities(cluster: _Cluster, label: str) -> list[str]:
    candidates: Counter[str] = Counter()
    for text in cluster.text_samples:
        for line in re.split(r"[\r\n。；]", text):
            line = line.strip()
            if (
                12 <= len(line) <= 120
                and line != label
                and "|" not in line
                and "_" not in line
                and not re.fullmatch(r"[a-z_]+", line, flags=re.IGNORECASE)
            ):
                candidates[line] += 1
    result = [text for text, _ in candidates.most_common(5)]
    if result:
        return result
    return [f"围绕“{label}”开展相关工程与业务工作（需结合来源 JD 人工复核职责表述）"]


def _rule_definition(candidate: dict[str, Any], cluster: _Cluster) -> dict[str, Any]:
    sample_count = max(1, cluster.records_count)
    required = [skill for skill, count in cluster.skill_counts.most_common() if count / sample_count >= 0.50][:10]
    bonus = [skill for skill, count in cluster.skill_counts.most_common() if 0.25 <= count / sample_count < 0.50][:10]
    return {
        "name": candidate["name"],
        "responsibilities": _evidence_responsibilities(cluster, candidate["name"]),
        "required_skills": required,
        "bonus_skills": bonus,
        "application_scenarios": [],
        "summary": (
            f"由 {candidate['sample_count']} 条去重岗位、{candidate['source_count']} 个来源和 "
            f"{candidate['time_window_count']} 个周窗口自动归纳；稳定性 {candidate['stability_score']:.3f}。"
        ),
        "generated_by": "evidence_rules",
        "finalized": False,
        "validation_warnings": ["未调用大模型，当前为证据约束规则草案"],
    }


def discover_candidates(
    records: list[JobRecord],
    config: DiscoveryConfig = DiscoveryConfig(),
    *,
    alias_path: Path = DEFAULT_ALIAS_PATH,
    preclustered: list[_Cluster] | None = None,
) -> tuple[list[dict[str, Any]], list[_Cluster]]:
    if not records:
        return [], []
    clusters = preclustered if preclustered is not None else cluster_jobs(records, config)
    maximum_date = max(record.published_at for record in records)
    aliases = _load_known_aliases(alias_path)
    candidates: list[dict[str, Any]] = []
    candidate_clusters: list[_Cluster] = []
    for cluster in clusters:
        if cluster.records_count < config.min_samples:
            continue
        label = cluster.title_counts.most_common(1)[0][0]
        source_count = len(cluster.source_counts)
        window_count = len(cluster.window_counts)
        bootstrap = _bootstrap_stability(cluster, config)
        temporal = _temporal_profile_stability(cluster)
        source_diversity = _entropy_score(cluster.source_counts)
        stability = 0.50 * bootstrap + 0.30 * temporal + 0.20 * source_diversity
        if source_count < config.min_sources or window_count < config.min_time_windows or stability < config.min_stability:
            continue
        growth, recent_count, prior_count = _growth_rate(cluster, maximum_date)
        canonical_id = aliases.get(_normalize_title(label), "")
        concept_signal = any(token.startswith("concept:") for token in cluster.signature())
        # A title absent from the small local taxonomy is not automatically a
        # new occupation.  Default runs therefore require an explicit emerging
        # technology concept; callers may opt into broader taxonomy-gap review.
        if not concept_signal and not config.include_taxonomy_gaps:
            continue
        support = min(1.0, math.log1p(cluster.records_count) / math.log(101))
        growth_signal = 1 / (1 + math.exp(-max(-6.0, min(6.0, growth))))
        confidence = 0.42 * stability + 0.22 * source_diversity + 0.20 * support + 0.16 * growth_signal
        digest = hashlib.sha1("|".join(sorted(cluster.signature())).encode()).hexdigest()[:12]
        candidate = {
            "candidate_id": f"auto-{digest}",
            "name": label,
            "confidence": round(confidence, 4),
            "sample_count": cluster.records_count,
            "source_count": source_count,
            "source_distribution": dict(cluster.source_counts.most_common()),
            "time_window_count": window_count,
            "first_seen": min(r.published_at for g in cluster.groups for r in g.records).date().isoformat(),
            "last_seen": max(r.published_at for g in cluster.groups for r in g.records).date().isoformat(),
            "growth_rate_28d": round(growth, 4),
            "recent_28d_count": recent_count,
            "previous_28d_count": prior_count,
            "stability_score": round(stability, 4),
            "stability": {
                "bootstrap_profile": round(bootstrap, 4),
                "temporal_profile": round(temporal, 4),
                "source_diversity": round(source_diversity, 4),
                "passed": True,
                "threshold": config.min_stability,
            },
            "top_skills": [
                {"name": skill, "count": count, "share": round(count / cluster.records_count, 4)}
                for skill, count in cluster.skill_counts.most_common(15)
            ],
            "evidence_record_ids": cluster.record_ids,
            "known_role_id": canonical_id or None,
            "candidate_type": "emerging_concept" if concept_signal else "taxonomy_gap",
            "review_status": "pending",
        }
        candidate["definition"] = _rule_definition(candidate, cluster)
        candidates.append(candidate)
        candidate_clusters.append(cluster)
    paired = sorted(zip(candidates, candidate_clusters), key=lambda item: (-item[0]["confidence"], -item[0]["sample_count"], item[0]["candidate_id"]))
    paired = paired[: config.max_candidates]
    return [item[0] for item in paired], [item[1] for item in paired]


def _extract_json_object(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE)
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("大模型未返回 JSON 对象")
    value = json.loads(raw[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("大模型 JSON 顶层必须是对象")
    return value


def _validate_llm_definition(candidate: dict[str, Any], raw: dict[str, Any], model_label: str) -> dict[str, Any]:
    allowed_skills = {item["name"] for item in candidate.get("top_skills", [])}
    warnings: list[str] = []

    def clean_list(key: str, *, evidence_skills: bool = False, limit: int = 10) -> list[str]:
        value = raw.get(key)
        if not isinstance(value, list):
            warnings.append(f"{key} 不是列表，已置空")
            return []
        result = [str(item).strip() for item in value if str(item).strip()]
        if evidence_skills:
            rejected = [item for item in result if item not in allowed_skills]
            if rejected:
                warnings.append(f"移除 {len(rejected)} 个无聚类证据的技能")
            result = [item for item in result if item in allowed_skills]
        return list(dict.fromkeys(result))[:limit]

    name = str(raw.get("name") or candidate["name"]).strip()
    if _normalize_title(name) != _normalize_title(candidate["name"]):
        warnings.append("模型修改了候选岗位名，已恢复聚类标签")
        name = candidate["name"]
    responsibilities = clean_list("responsibilities", limit=8)
    if not responsibilities:
        warnings.append("模型未给出有效职责，需人工复核")
    return {
        "name": name,
        "responsibilities": responsibilities,
        "required_skills": clean_list("required_skills", evidence_skills=True),
        "bonus_skills": clean_list("bonus_skills", evidence_skills=True),
        "application_scenarios": clean_list("application_scenarios", limit=8),
        "summary": str(raw.get("summary") or "").strip()[:500],
        "generated_by": model_label,
        "finalized": not warnings and bool(responsibilities),
        "validation_warnings": warnings,
    }


async def finalize_candidate_with_ai(
    candidate: dict[str, Any],
    *,
    completion: Callable[[str, str], Any] | None = None,
) -> dict[str, Any]:
    """Finalize a stable candidate with an LLM and enforce evidence fields.

    ``completion`` is an injectable async callable used by tests and offline
    adapters.  Without it, the configured AI Hub task ``new_role_finalization``
    is resolved.  Any provider failure returns the existing rule draft.
    """
    if not candidate.get("stability", {}).get("passed"):
        result = dict(candidate.get("definition") or {})
        result["validation_warnings"] = ["稳定性门槛未通过，禁止自动定稿"]
        result["finalized"] = False
        return result
    # External models receive only de-identified aggregate evidence.  Record
    # ids and per-source distributions remain in the local audit report and
    # are intentionally excluded from the outbound payload.
    evidence = {
        key: candidate[key]
        for key in (
            "name", "sample_count", "source_count", "time_window_count",
            "first_seen", "last_seen", "growth_rate_28d", "stability", "top_skills",
        )
        if key in candidate
    }
    evidence["privacy"] = {"deidentified": True, "record_ids_included": False}
    system = (
        "你是岗位标准专家。只能依据给定聚类证据定稿，不得补写证据外技能、数字、企业或来源。"
        "只返回JSON对象，字段为name、responsibilities、required_skills、bonus_skills、"
        "application_scenarios、summary。技能名必须逐字取自top_skills。"
    )
    prompt = "请定稿以下稳定候选岗位：\n" + json.dumps(evidence, ensure_ascii=False)
    try:
        if completion is not None:
            response = await completion(system, prompt)
            if isinstance(response, tuple):
                text, model_label = response
            else:
                text, model_label = response, "injected_llm"
        else:
            from app.schemas.ai import ChatCompletionRequest, ChatMessage
            from app.services import ai_hub

            resolved = await asyncio.to_thread(ai_hub.resolve_model_for_task, "new_role_finalization")
            if resolved is None:
                raise ValueError("AI Hub 未配置 new_role_finalization 模型")
            provider, model = resolved
            response = await ai_hub.proxy_chat_completion(
                ChatCompletionRequest(
                    model_id=model["id"],
                    messages=[ChatMessage(role="system", content=system), ChatMessage(role="user", content=prompt)],
                    temperature=0,
                    max_tokens=1200,
                    stream=False,
                )
            )
            if not response.choices:
                raise ValueError("大模型返回空 choices")
            text = response.choices[0].message.content
            model_label = f"{provider['name']}/{model['model_id']}"
        return _validate_llm_definition(candidate, _extract_json_object(str(text)), str(model_label))
    except Exception as exc:  # provider/network failures must not destroy evidence output
        result = dict(candidate.get("definition") or {})
        result["finalized"] = False
        result["validation_warnings"] = [f"大模型定稿失败，保留规则草案: {exc}"]
        return result


def build_report(
    input_path: Path = DEFAULT_INPUT_PATH,
    config: DiscoveryConfig = DiscoveryConfig(),
    *,
    alias_path: Path = DEFAULT_ALIAS_PATH,
) -> tuple[dict[str, Any], list[_Cluster]]:
    records, ingestion = load_jobs(input_path, max_records=config.max_records)
    all_clusters = cluster_jobs(records, config)
    candidates, clusters = discover_candidates(
        records,
        config,
        alias_path=alias_path,
        preclustered=all_clusters,
    )
    report = {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "input_path": str(input_path),
        "algorithm": {
            "name": "sparse-inverted-leader-temporal-clustering",
            "similarity": "weighted_jaccard",
            "similarity_threshold": config.similarity_threshold,
            "bootstrap_rounds": config.bootstrap_rounds,
            "stability_threshold": config.min_stability,
        },
        "ingestion": ingestion,
        "cluster_count": len(all_clusters),
        "candidate_count": len(candidates),
        "candidates": candidates,
    }
    return report, clusters


def write_report(report: dict[str, Any], path: Path = DEFAULT_REPORT_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    temporary.replace(path)


def read_latest_report(path: Path = DEFAULT_REPORT_PATH) -> dict[str, Any] | None:
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    return value if isinstance(value, dict) else None
