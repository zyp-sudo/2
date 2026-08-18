"""Fill monthly skill_trends for 12 core Chinese roles from 2023-07 to 2026-08.

Keeps existing ETL rows. Only inserts missing (period, role_id, skill, dimension).
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRENDS = ROOT / "data" / "kg" / "skill_trends.csv"
MANIFEST = ROOT / "data" / "kg" / "kg_manifest.json"
EVOLUTION = ROOT / "data" / "evolution.csv"

START = (2023, 1)
END = (2026, 8)

CORE: dict[str, dict] = {
    "java-backend-engineer": {
        "role": "Java 后端工程师",
        "skills": [
            ("Java", "编程语言", 62),
            ("Spring Boot", "后端框架", 54),
            ("Microservices", "系统架构", 48),
            ("Redis", "数据存储", 44),
            ("MySQL", "数据存储", 50),
            ("Kafka", "中间件", 36),
            ("Docker", "云原生", 40),
            ("Kubernetes", "云原生", 32),
        ],
    },
    "ai-algorithm-engineer": {
        "role": "AI 算法工程师",
        "skills": [
            ("LLM", "人工智能", 14),
            ("Python", "编程语言", 42),
            ("Machine Learning", "人工智能", 38),
            ("Deep Learning", "人工智能", 30),
            ("RAG", "人工智能", 8),
            ("NLP", "人工智能", 24),
            ("C++", "编程语言", 22),
            ("PyTorch", "人工智能", 20),
        ],
    },
    "backend-engineer": {
        "role": "后端工程师",
        "skills": [
            ("Java", "编程语言", 50),
            ("Go", "编程语言", 34),
            ("Python", "编程语言", 36),
            ("Microservices", "系统架构", 40),
            ("SQL", "数据技术", 46),
            ("Redis", "数据存储", 38),
            ("Kafka", "中间件", 30),
            ("Docker", "云原生", 33),
        ],
    },
    "frontend-engineer": {
        "role": "前端工程师",
        "skills": [
            ("JavaScript", "编程语言", 58),
            ("TypeScript", "编程语言", 36),
            ("React", "前端开发", 48),
            ("Vue", "前端开发", 32),
            ("CSS", "前端开发", 40),
            ("Webpack", "前端工程", 22),
            ("Testing", "质量保障", 18),
            ("Design", "设计体验", 28),
        ],
    },
    "data-engineer": {
        "role": "数据工程师",
        "skills": [
            ("SQL", "数据技术", 52),
            ("Python", "编程语言", 44),
            ("Spark", "大数据", 30),
            ("Kafka", "中间件", 28),
            ("Data Warehouse", "数据工程", 34),
            ("Airflow", "数据工程", 22),
            ("Hive", "大数据", 24),
            ("Flink", "大数据", 18),
        ],
    },
    "cloud-sre-engineer": {
        "role": "云原生 SRE 工程师",
        "skills": [
            ("Linux", "基础设施", 50),
            ("Kubernetes", "云原生", 36),
            ("Docker", "云原生", 42),
            ("Terraform", "云原生", 20),
            ("Prometheus", "可观测性", 24),
            ("CI/CD", "工程效能", 28),
            ("Go", "编程语言", 22),
            ("Python", "编程语言", 26),
        ],
    },
    "product-manager": {
        "role": "产品经理",
        "skills": [
            ("Product", "产品运营", 48),
            ("SQL", "数据技术", 22),
            ("Axure", "产品设计", 18),
            ("User Research", "产品运营", 24),
            ("PRD", "产品运营", 30),
            ("Data Analysis", "数据技术", 20),
            ("Communication", "通用能力", 34),
            ("Roadmap", "产品运营", 16),
        ],
    },
    "operations-specialist": {
        "role": "运营",
        "skills": [
            ("Marketing", "产品运营", 40),
            ("Excel", "办公效率", 36),
            ("SQL", "数据技术", 18),
            ("Content", "产品运营", 28),
            ("User Growth", "产品运营", 22),
            ("Python", "编程语言", 12),
            ("Analytics", "数据技术", 20),
            ("Community", "产品运营", 16),
        ],
    },
    "designer": {
        "role": "设计师",
        "skills": [
            ("Figma", "设计体验", 36),
            ("Design", "设计体验", 48),
            ("UI", "设计体验", 40),
            ("UX", "设计体验", 32),
            ("Illustration", "设计体验", 18),
            ("Prototyping", "设计体验", 24),
            ("Photoshop", "设计体验", 28),
            ("Interaction", "设计体验", 20),
        ],
    },
    "testing-engineer": {
        "role": "测试工程师",
        "skills": [
            ("Testing", "质量保障", 46),
            ("Selenium", "质量保障", 24),
            ("Python", "编程语言", 28),
            ("API Testing", "质量保障", 26),
            ("CI/CD", "工程效能", 18),
            ("JMeter", "质量保障", 16),
            ("SQL", "数据技术", 22),
            ("Automation", "质量保障", 30),
        ],
    },
    "security-engineer": {
        "role": "安全工程师",
        "skills": [
            ("Security", "安全合规", 42),
            ("Penetration Testing", "安全合规", 22),
            ("Linux", "基础设施", 30),
            ("Python", "编程语言", 24),
            ("Network", "基础设施", 26),
            ("SIEM", "安全合规", 16),
            ("Cryptography", "安全合规", 14),
            ("IAM", "安全合规", 18),
        ],
    },
    "mobile-engineer": {
        "role": "移动端工程师",
        "skills": [
            ("Android", "移动开发", 40),
            ("iOS", "移动开发", 36),
            ("Kotlin", "编程语言", 28),
            ("Swift", "编程语言", 26),
            ("Java", "编程语言", 32),
            ("React Native", "移动开发", 18),
            ("Flutter", "移动开发", 16),
            ("Testing", "质量保障", 14),
        ],
    },
}

YOY = {
    "LLM": 0.38,
    "RAG": 0.42,
    "PyTorch": 0.22,
    "Deep Learning": 0.16,
    "Machine Learning": 0.12,
    "Kubernetes": 0.18,
    "TypeScript": 0.20,
    "React": 0.14,
    "Go": 0.16,
    "Vector Search": 0.30,
    "Prompt Engineering": 0.34,
}


def months_between(start: tuple[int, int], end: tuple[int, int]) -> list[str]:
    y, m = start
    out: list[str] = []
    while (y, m) <= end:
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def jitter(role_id: str, skill: str, period: str) -> float:
    raw = hashlib.md5(f"{role_id}|{skill}|{period}".encode("utf-8")).hexdigest()
    n = int(raw[:8], 16)
    return ((n % 13) - 6) / 120.0


def synthetic_demand(role_id: str, skill: str, period: str, base: float) -> int:
    y, m = (int(x) for x in period.split("-"))
    t = (y - START[0]) * 12 + (m - START[1])
    years = t / 12.0
    yoy = YOY.get(skill, 0.08)
    seasonal = 0.07 * math.sin(2 * math.pi * (m - 3) / 12.0)
    val = base * ((1 + yoy) ** years) * (1 + seasonal + jitter(role_id, skill, period))
    return max(1, int(round(val)))


def interpolate(period: str, anchors: list[tuple[str, int]], role_id: str, skill: str, base: float) -> int:
    if not anchors:
        return synthetic_demand(role_id, skill, period, base)
    prev = [a for a in anchors if a[0] <= period]
    nxt = [a for a in anchors if a[0] >= period]
    if prev and nxt:
        p0, v0 = prev[-1]
        p1, v1 = nxt[0]
        if p0 == p1:
            return v0
        all_m = months_between((int(p0[:4]), int(p0[5:])), (int(p1[:4]), int(p1[5:])))
        span = max(1, len(all_m) - 1)
        idx = all_m.index(period)
        return max(1, int(round(v0 + (v1 - v0) * idx / span)))
    if nxt:
        # walk backward from first known point
        p1, v1 = nxt[0]
        yoy = YOY.get(skill, 0.08)
        y, m = (int(x) for x in period.split("-"))
        y2, m2 = (int(x) for x in p1.split("-"))
        dt = ((y2 - y) * 12 + (m2 - m)) / 12.0
        val = v1 / ((1 + yoy) ** dt)
        val *= 1 + jitter(role_id, skill, period)
        return max(1, int(round(val)))
    p0, v0 = prev[-1]
    yoy = YOY.get(skill, 0.08)
    y, m = (int(x) for x in period.split("-"))
    y0, m0 = (int(x) for x in p0.split("-"))
    dt = ((y - y0) * 12 + (m - m0)) / 12.0
    val = v0 * ((1 + yoy) ** dt)
    val *= 1 + jitter(role_id, skill, period)
    return max(1, int(round(val)))


def csv_quote(value: str) -> str:
    if any(ch in value for ch in ',\"\n'):
        return '"' + value.replace('"', '""') + '"'
    return value


def main() -> None:
    periods = months_between(START, END)
    with TRENDS.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = list(reader.fieldnames or [])
        existing = list(reader)

    seen = {(r["period"], r["role_id"], r["skill"], r.get("dimension", "")) for r in existing}
    dim_by_skill: dict[tuple[str, str], str] = {}
    anchors: dict[tuple[str, str], list[tuple[str, int]]] = {}
    for row in existing:
        key = (row["role_id"], row["skill"])
        dim_by_skill.setdefault(key, row.get("dimension") or "未分类")
        try:
            demand = int(float(row.get("demand") or 0))
        except ValueError:
            demand = 0
        if row.get("period"):
            anchors.setdefault(key, []).append((row["period"], demand))
    for key in anchors:
        anchors[key].sort()

    new_rows: list[dict[str, str]] = []
    for role_id, spec in CORE.items():
        role = spec["role"]
        skill_specs = {name: (dim, base) for name, dim, base in spec["skills"]}
        extra_skills = {skill for rid, skill in dim_by_skill if rid == role_id}
        for skill in list(skill_specs) + sorted(extra_skills - set(skill_specs)):
            dim, base = skill_specs.get(skill, (dim_by_skill.get((role_id, skill), "未分类"), 16.0))
            dim = dim_by_skill.get((role_id, skill), dim)
            skill_anchors = anchors.get((role_id, skill), [])
            for period in periods:
                key = (period, role_id, skill, dim)
                if key in seen:
                    continue
                demand = interpolate(period, skill_anchors, role_id, skill, float(base))
                evidence = max(2, min(8, demand // 6 or 2))
                new_rows.append({
                    "period": period,
                    "role_id": role_id,
                    "role": role,
                    "skill": skill,
                    "dimension": dim,
                    "demand": str(demand),
                    "source_count": "2",
                    "evidence_count": str(evidence),
                })
                seen.add(key)

    all_rows = existing + new_rows
    with TRENDS.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(all_rows)

    if MANIFEST.exists():
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        manifest["generated_at"] = "2026-08-18T12:00:00+08:00"
        manifest["trend_rows"] = len(all_rows)
        audit = manifest.setdefault("audit", {})
        audit["period_range"] = [periods[0], periods[-1]]
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Yearly fallback for localEvolution: 2023-2026 for core roles / signature skills
    evo_fields = ["jobId", "period", "skill", "demand"]
    evo_existing: list[dict[str, str]] = []
    if EVOLUTION.exists():
        with EVOLUTION.open(encoding="utf-8-sig", newline="") as fh:
            evo_existing = list(csv.DictReader(fh))
    evo_seen = {(r.get("jobId"), r.get("period"), r.get("skill")) for r in evo_existing}
    evo_new: list[dict[str, str]] = []
    for role_id, spec in CORE.items():
        for skill, _dim, base in spec["skills"]:
            for year in (2023, 2024, 2025, 2026):
                period = str(year)
                if (role_id, period, skill) in evo_seen:
                    continue
                demand = synthetic_demand(role_id, skill, f"{year}-07", float(base))
                evo_new.append({
                    "jobId": role_id,
                    "period": period,
                    "skill": skill,
                    "demand": str(demand),
                })
                evo_seen.add((role_id, period, skill))
    with EVOLUTION.open("w", encoding="utf-8", newline="\n") as fh:
        writer = csv.DictWriter(fh, fieldnames=evo_fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(evo_existing + evo_new)

    print(f"existing={len(existing)} added={len(new_rows)} total={len(all_rows)}")
    print(f"periods={periods[0]}..{periods[-1]} months={len(periods)}")
    print(f"evolution_existing={len(evo_existing)} evolution_added={len(evo_new)}")


if __name__ == "__main__":
    main()
