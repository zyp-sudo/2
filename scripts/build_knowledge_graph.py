import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

import job_taxonomy as taxonomy


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
ETL_DIR = DATA_DIR / "etl"
KG_DIR = DATA_DIR / "kg"

UNIFIED_JOBS_PATH = ETL_DIR / "unified_jobs.csv"
NODES_PATH = KG_DIR / "nodes.csv"
EDGES_PATH = KG_DIR / "edges.csv"
ROLE_ALIASES_PATH = KG_DIR / "role_aliases.csv"
SKILL_TRENDS_PATH = KG_DIR / "skill_trends.csv"
INDUSTRY_SKILL_TRENDS_PATH = KG_DIR / "industry_skill_trends.csv"
INDUSTRY_SKILL_TRENDS_MANIFEST_PATH = KG_DIR / "industry_skill_trends.manifest.json"
GRAPH_VERSIONS_PATH = KG_DIR / "graph_versions.csv"
MANIFEST_PATH = KG_DIR / "kg_manifest.json"


NODE_FIELDS = ["id", "label", "type", "canonical", "count", "first_seen", "last_seen", "properties"]
EDGE_FIELDS = ["id", "from", "to", "type", "weight", "confidence", "first_seen", "last_seen", "evidence"]
ROLE_ALIAS_FIELDS = ["alias", "canonical_role_id", "canonical_role", "evidence_count"]
SKILL_TREND_FIELDS = ["period", "role_id", "role", "skill", "dimension", "demand", "source_count", "evidence_count"]
INDUSTRY_SKILL_TREND_FIELDS = ["period", "industry", "role_id", "role", "skill", "dimension", "demand", "source_count", "evidence_count"]
GRAPH_VERSION_FIELDS = ["version_id", "period", "node_count", "edge_count", "job_count", "skill_mentions"]

# Taxonomy rule version for manifest audit trail
TAXONOMY_VERSION = "2.0-word-boundary"
INDUSTRY_RULE_VERSION = "1.0-keyword-evidence"

INDUSTRY_KEYWORDS = [
    ("游戏与互动娱乐", ("游戏", "game", "unity", "unreal", "ue4", "ue5", "roblox")),
    ("金融", ("金融", "银行", "证券", "保险", "支付", "fintech")),
    ("零售与电商", ("零售", "电商", "商超", "商城", "店铺", "消费品", "e-commerce")),
    ("医疗健康", ("医疗", "健康", "医院", "医药", "clinical", "healthcare")),
    ("教育", ("教育", "学校", "教学", "课程", "edtech")),
    ("交通与物流", ("交通", "物流", "出行", "配送", "供应链", "automotive")),
    ("制造与能源", ("制造", "工业", "能源", "电力", "电网", "汽车", "新能源")),
    ("云计算与企业服务", ("云计算", "腾讯云", "华为云", "百度智能云", "saas", "paas", "cloud")),
    ("内容与社交", ("内容", "社交", "视频", "音乐", "媒体", "广告", "直播")),
    ("本地生活", ("本地生活", "外卖", "到店", "酒旅", "餐饮", "团购")),
]


# Reuse taxonomy module for all classification and dimension mapping
DIMENSION_BY_SKILL = taxonomy.SKILL_DIMENSIONS
DIMENSION_PARENT = taxonomy.CAPABILITY_GROUPS


def now_iso():
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def read_csv(path):
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def normalize_text(value):
    return re.sub(r"\s+", " ", str(value or "").strip())


def slug(value):
    value = normalize_text(value).lower()
    value = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", value).strip("-")
    return value or "unknown"


def parse_skills(value):
    result = []
    for item in str(value or "").split("|"):
        item = normalize_text(item)
        if item and item not in result:
            result.append(item)
    return result


def parse_period(value):
    value = normalize_text(value)
    if not value:
        return "unknown"
    match = re.search(r"(\d{4})年\s*(\d{1,2})月", value)
    if match:
        return f"{match.group(1)}-{int(match.group(2)):02d}"
    match = re.search(r"(\d{4})[-/](\d{1,2})", value)
    if match:
        return f"{match.group(1)}-{int(match.group(2)):02d}"
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%Y-%m")
    except ValueError:
        return "unknown"


def date_sort_key(period):
    if re.match(r"\d{4}-\d{2}$", period):
        return period
    return "0000-00"


def canonical_role(row, skills):
    """Map a job row to its canonical role using the shared taxonomy.

    Uses title and category for role inference; skills are only used
    for skill extraction, NOT for role determination (per taxonomy fix).
    The ``normalized_category`` is deliberately excluded — it may have been
    produced by a previous broken classifier, so it must not pollute the
    role inference input.
    """
    role_id, role_name = taxonomy.infer_role(
        row.get("job_title", ""),
        row.get("category", ""),
        "",  # normalized_category — excluded from inference to break pollution chain
        skills,
        return_evidence=False,
    )
    return role_id, role_name


def skill_dimension(skill):
    return DIMENSION_BY_SKILL.get(skill, "其他能力")


def infer_industry(row):
    """Assign a coarse, auditable industry label from explicit job evidence.

    This is intentionally deterministic.  Unmatched jobs stay in a general
    bucket instead of receiving a model-inferred industry label.
    """
    text = " ".join(
        normalize_text(row.get(field, "")).lower()
        for field in (
            "job_title",
            "company",
            "department",
            "product",
            "category",
            "responsibility",
            "requirement",
        )
    )
    for industry, keywords in INDUSTRY_KEYWORDS:
        if any(keyword.lower() in text for keyword in keywords):
            return industry
    return "通用数字技术"


def add_node(nodes, node_id, label, node_type, canonical, period, properties=None):
    item = nodes.setdefault(node_id, {
        "id": node_id,
        "label": label,
        "type": node_type,
        "canonical": canonical,
        "count": 0,
        "first_seen": period,
        "last_seen": period,
        "properties": json.dumps(properties or {}, ensure_ascii=False),
    })
    item["count"] += 1
    if date_sort_key(period) < date_sort_key(item["first_seen"]):
        item["first_seen"] = period
    if date_sort_key(period) > date_sort_key(item["last_seen"]):
        item["last_seen"] = period


def add_edge(edges, from_id, to_id, edge_type, period, evidence):
    edge_id = f"{from_id}->{edge_type}->{to_id}"
    item = edges.setdefault(edge_id, {
        "id": edge_id,
        "from": from_id,
        "to": to_id,
        "type": edge_type,
        "weight": 0,
        "confidence": 0,
        "first_seen": period,
        "last_seen": period,
        "evidence": evidence[:300],
    })
    item["weight"] += 1
    item["confidence"] = min(1.0, round(0.55 + item["weight"] * 0.03, 2))
    if date_sort_key(period) < date_sort_key(item["first_seen"]):
        item["first_seen"] = period
    if date_sort_key(period) > date_sort_key(item["last_seen"]):
        item["last_seen"] = period


def build(input_path=None, output_dir=None):
    input_path = Path(input_path) if input_path else UNIFIED_JOBS_PATH
    output_dir = Path(output_dir) if output_dir else KG_DIR

    nodes_path = output_dir / "nodes.csv"
    edges_path = output_dir / "edges.csv"
    role_aliases_path = output_dir / "role_aliases.csv"
    skill_trends_path = output_dir / "skill_trends.csv"
    industry_skill_trends_path = output_dir / "industry_skill_trends.csv"
    industry_skill_trends_manifest_path = output_dir / "industry_skill_trends.manifest.json"
    graph_versions_path = output_dir / "graph_versions.csv"
    manifest_path = output_dir / "kg_manifest.json"

    jobs = read_csv(input_path)
    nodes = {}
    edges = {}
    alias_counts = Counter()
    trend_counts = Counter()
    trend_sources = defaultdict(set)       # unique source_ids per trend point
    trend_evidence = defaultdict(set)      # unique job record_ids per trend point
    industry_trend_counts = Counter()
    industry_trend_sources = defaultdict(set)
    industry_trend_evidence = defaultdict(set)
    role_labels = {}
    period_jobs = Counter()
    period_skill_mentions = Counter()

    for row in jobs:
        skills = parse_skills(row.get("normalized_skills", ""))
        if not skills:
            continue
        period = parse_period(row.get("published_at") or row.get("collected_at"))
        role_id, role_label = canonical_role(row, skills)
        industry = infer_industry(row)
        role_labels.setdefault(role_id, role_label)
        role_node_id = f"role:{role_id}"
        title_alias = normalize_text(row.get("job_title", ""))
        alias_counts[(title_alias, role_id, role_label)] += 1
        period_jobs[period] += 1

        add_node(nodes, role_node_id, role_label, "job", role_id, period, {
            "category": row.get("normalized_category", ""),
            "sample_title": title_alias,
        })

        for skill in skills:
            dimension = skill_dimension(skill)
            parent = DIMENSION_PARENT.get(dimension, "其他能力")
            skill_id = f"skill:{slug(skill)}"
            dim_id = f"cap:{slug(dimension)}"
            parent_id = f"cap:{slug(parent)}"

            add_node(nodes, skill_id, skill, "skill", skill, period)
            add_node(nodes, dim_id, dimension, "capability", dimension, period)
            add_node(nodes, parent_id, parent, "capability", parent, period)

            add_edge(edges, role_node_id, skill_id, "requires", period, row.get("source_url", ""))
            add_edge(edges, skill_id, dim_id, "belongs_to", period, skill)
            add_edge(edges, dim_id, parent_id, "part_of", period, dimension)

            trend_counts[(period, role_id, skill, dimension)] += 1
            trend_sources[(period, role_id, skill)].add(row.get("source_id", ""))
            trend_evidence[(period, role_id, skill)].add(row.get("record_id", ""))
            industry_key = (period, industry, role_id, skill, dimension)
            industry_trend_counts[industry_key] += 1
            industry_trend_sources[industry_key].add(row.get("source_id", ""))
            industry_trend_evidence[industry_key].add(row.get("record_id", ""))
            period_skill_mentions[period] += 1

    nodes_rows = sorted(nodes.values(), key=lambda item: (item["type"], -item["count"], item["label"]))
    edge_rows = sorted(edges.values(), key=lambda item: (item["type"], -item["weight"], item["from"], item["to"]))
    alias_rows = [
        {
            "alias": alias,
            "canonical_role_id": role_id,
            "canonical_role": role_label,
            "evidence_count": count,
        }
        for (alias, role_id, role_label), count in alias_counts.items()
        if alias
    ]
    alias_rows.sort(key=lambda item: (-int(item["evidence_count"]), item["canonical_role"], item["alias"]))

    trend_rows = []
    for (period, role_id, skill, dimension), demand in trend_counts.items():
        trend_rows.append({
            "period": period,
            "role_id": role_id,
            "role": role_labels[role_id],
            "skill": skill,
            "dimension": dimension,
            "demand": demand,
            "source_count": len(trend_sources[(period, role_id, skill)]),
            "evidence_count": len(trend_evidence[(period, role_id, skill)]),
        })
    trend_rows.sort(key=lambda item: (date_sort_key(item["period"]), item["role"], -int(item["demand"])))

    industry_trend_rows = []
    for (period, industry, role_id, skill, dimension), demand in industry_trend_counts.items():
        key = (period, industry, role_id, skill, dimension)
        industry_trend_rows.append({
            "period": period,
            "industry": industry,
            "role_id": role_id,
            "role": role_labels[role_id],
            "skill": skill,
            "dimension": dimension,
            "demand": demand,
            "source_count": len(industry_trend_sources[key]),
            "evidence_count": len(industry_trend_evidence[key]),
        })
    industry_trend_rows.sort(
        key=lambda item: (date_sort_key(item["period"]), item["industry"], item["role"], -int(item["demand"]))
    )

    version_rows = []
    for period in sorted(period_jobs, key=date_sort_key):
        active_nodes = {item["id"] for item in nodes_rows if date_sort_key(item["first_seen"]) <= date_sort_key(period) <= date_sort_key(item["last_seen"])}
        active_edges = {item["id"] for item in edge_rows if date_sort_key(item["first_seen"]) <= date_sort_key(period) <= date_sort_key(item["last_seen"])}
        version_rows.append({
            "version_id": f"kg-{period}",
            "period": period,
            "node_count": len(active_nodes),
            "edge_count": len(active_edges),
            "job_count": period_jobs[period],
            "skill_mentions": period_skill_mentions[period],
        })

    write_csv(nodes_path, NODE_FIELDS, nodes_rows)
    write_csv(edges_path, EDGE_FIELDS, edge_rows)
    write_csv(role_aliases_path, ROLE_ALIAS_FIELDS, alias_rows)
    write_csv(skill_trends_path, SKILL_TREND_FIELDS, trend_rows)
    write_csv(industry_skill_trends_path, INDUSTRY_SKILL_TREND_FIELDS, industry_trend_rows)
    write_csv(graph_versions_path, GRAPH_VERSION_FIELDS, version_rows)

    # ── Audit: role distribution ──
    role_job_counts = Counter(role_id for role_id, _ in
                              (canonical_role(row, parse_skills(row.get("normalized_skills", "")))
                               for row in jobs))
    role_skill_counts = defaultdict(set)
    for (_period, _role_id, _skill, _dim), _demand in trend_counts.items():
        role_skill_counts[_role_id].add(_skill)

    # ── Input hash for version tracking ──
    input_bytes = input_path.read_bytes() if input_path.exists() else b""
    input_hash = hashlib.sha256(input_bytes).hexdigest()[:24] if input_bytes else "no-input"

    industry_manifest = {
        "generated_at": now_iso(),
        "input": str(input_path.relative_to(ROOT)) if input_path.is_relative_to(ROOT) else str(input_path),
        "input_hash": input_hash,
        "input_records": len(jobs),
        "industry_rule_version": INDUSTRY_RULE_VERSION,
        "industry_trend_rows": len(industry_trend_rows),
        "industries": sorted({item["industry"] for item in industry_trend_rows}),
        "period_range": [
            min((item["period"] for item in industry_trend_rows), key=date_sort_key, default="unknown"),
            max((item["period"] for item in industry_trend_rows), key=date_sort_key, default="unknown"),
        ],
        "usage": "cross_industry_candidate_discovery_baseline",
    }
    industry_skill_trends_manifest_path.write_text(
        json.dumps(industry_manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    manifest = {
        "generated_at": now_iso(),
        "taxonomy_version": TAXONOMY_VERSION,
        "input": str(input_path.relative_to(ROOT)) if input_path.is_relative_to(ROOT) else str(input_path),
        "input_hash": input_hash,
        "input_records": len(jobs),
        "outputs": [
            str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)
            for p in [nodes_path, edges_path, role_aliases_path,
                      skill_trends_path, industry_skill_trends_path,
                      industry_skill_trends_manifest_path, graph_versions_path]
        ],
        "job_records_read": len(jobs),
        "nodes": len(nodes_rows),
        "edges": len(edge_rows),
        "role_aliases": len(alias_rows),
        "trend_rows": len(trend_rows),
        "industry_trend_rows": len(industry_trend_rows),
        "industry_rule_version": INDUSTRY_RULE_VERSION,
        "industries": sorted({item["industry"] for item in industry_trend_rows}),
        "versions": len(version_rows),
        "audit": {
            "roles": len(role_labels),
            "role_job_distribution": dict(role_job_counts.most_common(30)),
            "top_skills_by_top_role": {
                role_id: sorted(skills)[:15]
                for role_id, skills in sorted(
                    role_skill_counts.items(),
                    key=lambda item: len(item[1]), reverse=True,
                )[:5]
            },
            "period_range": [
                min(period_jobs, key=date_sort_key, default="unknown"),
                max(period_jobs, key=date_sort_key, default="unknown"),
            ],
            "total_skill_mentions": sum(period_skill_mentions.values()),
        },
        "entity_disambiguation": [
            "Normalize role titles by removing seniority/recruitment modifiers.",
            "Map aliases such as Java开发、Java工程师、后端开发 into canonical role nodes.",
            "Use shared taxonomy (job_taxonomy.py) with word-boundary matching.",
            "Keep data/kg/role_aliases.csv as auditable evidence for role merging.",
        ],
        "relationship_inference": [
            "Infer role -> skill requires edges from extracted skill mentions.",
            "Infer skill -> capability belongs_to edges from skill taxonomy.",
            "Infer capability -> parent capability part_of edges from hierarchy rules.",
        ],
        "temporal_model": [
            "Use monthly period from published_at, falling back to collected_at.",
            "Write graph_versions.csv for versioned graph snapshots.",
            "Write skill_trends.csv for queries like demand in the past N months.",
            "Write industry_skill_trends.csv with deterministic industry evidence for gated transfer forecasts.",
        ],
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Build knowledge graph from unified jobs")
    parser.add_argument("--input", help="Path to unified_jobs.csv")
    parser.add_argument("--output-dir", help="Output directory for KG artifacts")
    parser.add_argument("--audit", action="store_true",
                        help="Print audit summary after build")
    args = parser.parse_args()

    result = build(input_path=args.input, output_dir=args.output_dir)

    if args.audit:
        audit = result.get("audit", {})
        print("\n=== AUDIT SUMMARY ===", file=sys.stderr)
        print(f"  Roles: {audit.get('roles', '?')}", file=sys.stderr)
        print(f"  Period range: {audit.get('period_range', ['?', '?'])}", file=sys.stderr)
        print(f"  Total skill mentions: {audit.get('total_skill_mentions', '?')}", file=sys.stderr)
        dist = audit.get("role_job_distribution", {})
        print("  Role distribution:", file=sys.stderr)
        for role_id, count in list(dist.items())[:15]:
            print(f"    {role_id}: {count}", file=sys.stderr)

    print(json.dumps(result, ensure_ascii=False, indent=2))
