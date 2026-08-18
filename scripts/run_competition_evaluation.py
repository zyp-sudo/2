"""Reproducible TalentMatch retrieval evaluation on the frozen 546-job snapshot.

The runner intentionally has no online service dependency.  All methods use the
same query list, the same 546 candidates and deterministic tie-breaking.  Formal
metrics are emitted only when every qrel points to the frozen snapshot and the
qrels metadata declares at least two independent reviewers.  Otherwise the same
run is retained as a clearly labelled diagnostic result.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import random
import re
import subprocess
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.job_taxonomy import CATEGORY_RULES, SKILL_ALIASES, keyword_match

SEED = 20260812
VECTOR_DIM = 128
DEFAULT_K = 10


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def tokens(text: str) -> list[str]:
    """Deterministic bilingual tokens with Chinese character bigrams."""
    value = str(text or "").lower()
    latin = re.findall(r"[a-z][a-z0-9+.#-]*|\d+(?:\.\d+)?", value)
    runs = re.findall(r"[\u4e00-\u9fff]+", value)
    cjk: list[str] = []
    for run in runs:
        if len(run) == 1:
            cjk.append(run)
        else:
            cjk.extend(run[index : index + 2] for index in range(len(run) - 1))
    return latin + cjk


def stable_hash_vector(text: str, dim: int = VECTOR_DIM) -> list[float]:
    vector = [0.0] * dim
    for token in tokens(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % dim
        vector[index] += 1.0 if digest[4] % 2 == 0 else -1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right))


def minmax(values: list[float]) -> list[float]:
    if not values:
        return []
    lo, hi = min(values), max(values)
    if math.isclose(lo, hi):
        return [0.0 for _ in values]
    return [(value - lo) / (hi - lo) for value in values]


def split_pipe(value: str) -> set[str]:
    return {item.strip() for item in str(value or "").split("|") if item.strip()}


def query_skills(query: str) -> set[str]:
    found: set[str] = set()
    for canonical, aliases in SKILL_ALIASES.items():
        if any(keyword_match(candidate, query) for candidate in [canonical, *aliases]):
            found.add(canonical)
    return found


def query_categories(query: str) -> set[str]:
    return {
        category
        for category, keywords in CATEGORY_RULES
        if any(keyword_match(keyword, query) for keyword in keywords)
    }


@dataclass(frozen=True)
class Job:
    record_id: str
    title: str
    responsibility: str
    requirement: str
    raw_text: str
    role_id: str
    category: str
    skills: set[str]
    quality_score: float
    skill_evidence: list[dict[str, Any]]
    source_url: str

    @property
    def full_text(self) -> str:
        return " ".join([self.title, self.responsibility, self.requirement, self.raw_text])


class BM25:
    def __init__(self, documents: list[str], k1: float = 1.5, b: float = 0.75):
        self.documents = [tokens(document) for document in documents]
        self.term_frequencies = [Counter(document) for document in self.documents]
        self.lengths = [len(document) for document in self.documents]
        self.avg_length = mean(self.lengths) if self.lengths else 1.0
        self.k1 = k1
        self.b = b
        document_frequency: Counter[str] = Counter()
        for document in self.documents:
            document_frequency.update(set(document))
        count = len(self.documents)
        self.idf = {
            term: math.log(1 + (count - freq + 0.5) / (freq + 0.5))
            for term, freq in document_frequency.items()
        }

    def score(self, query: str, index: int) -> float:
        score = 0.0
        frequencies = self.term_frequencies[index]
        length = self.lengths[index]
        for term in tokens(query):
            frequency = frequencies.get(term, 0)
            if not frequency:
                continue
            numerator = frequency * (self.k1 + 1)
            denominator = frequency + self.k1 * (1 - self.b + self.b * length / self.avg_length)
            score += self.idf.get(term, 0.0) * numerator / denominator
        return score


def load_jobs(path: Path) -> list[Job]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    jobs: list[Job] = []
    for row in rows:
        try:
            evidence = json.loads(row.get("skill_evidence") or "[]")
        except json.JSONDecodeError:
            evidence = []
        jobs.append(
            Job(
                record_id=str(row.get("record_id") or "").strip(),
                title=str(row.get("job_title") or "").strip(),
                responsibility=str(row.get("responsibility") or "").strip(),
                requirement=str(row.get("requirement") or "").strip(),
                raw_text=str(row.get("raw_text") or "").strip(),
                role_id=str(row.get("role_id") or "").strip(),
                category=str(row.get("normalized_category") or "").strip(),
                skills=split_pipe(row.get("normalized_skills") or ""),
                quality_score=float(row.get("quality_score") or 0.0) / 100.0,
                skill_evidence=evidence if isinstance(evidence, list) else [],
                source_url=str(row.get("source_url") or "").strip(),
            )
        )
    if not jobs or any(not job.record_id for job in jobs):
        raise ValueError(f"Invalid or empty job snapshot: {path}")
    if len({job.record_id for job in jobs}) != len(jobs):
        raise ValueError("Frozen snapshot contains duplicate record_id values")
    return jobs


def load_graph(path: Path) -> dict[str, set[str]]:
    role_skills: dict[str, set[str]] = defaultdict(set)
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            source = str(row.get("from") or "")
            target = str(row.get("to") or "")
            if row.get("type") != "requires" or not source.startswith("role:") or not target.startswith("skill:"):
                continue
            role_skills[source.removeprefix("role:")].add(target.removeprefix("skill:").replace("-", " ").lower())
    return role_skills


def keyword_score(query: str, job: Job) -> float:
    phrase = query.lower().strip()
    query_terms = sorted(set(tokens(query)))
    score = 0.0
    if phrase and phrase in job.title.lower():
        score += 8.0
    elif phrase and phrase in job.full_text.lower():
        score += 4.0
    for term in query_terms:
        if term in tokens(job.title):
            score += 2.0
        elif term in tokens(job.responsibility + " " + job.requirement):
            score += 1.0
    return score


def evidence_signal(query: str, job: Job) -> tuple[float, list[str]]:
    skills = query_skills(query)
    evidence_skills = {
        str(item.get("skill") or "").strip()
        for item in job.skill_evidence
        if isinstance(item, dict) and item.get("matched")
    }
    if skills:
        matched = sorted(skills & evidence_skills)
        return len(matched) / len(skills), matched
    phrase = query.strip().lower()
    if phrase and phrase in (job.responsibility + " " + job.requirement).lower():
        return 1.0, [phrase]
    term_hits = [term for term in set(tokens(query)) if term in set(tokens(job.responsibility + " " + job.requirement))]
    return (min(1.0, len(term_hits) / max(1, len(set(tokens(query))))), sorted(term_hits))


def graph_signal(query: str, job: Job, role_skills: dict[str, set[str]]) -> tuple[float, list[str]]:
    wanted = {skill.lower().replace("-", " ") for skill in query_skills(query)}
    related = role_skills.get(job.role_id, set())
    matched = sorted(wanted & related)
    if wanted:
        return len(matched) / len(wanted), matched
    categories = query_categories(query)
    return (1.0 if job.category in categories else 0.0), []


def rule_signal(query: str, job: Job) -> tuple[float, list[str]]:
    reasons: list[str] = []
    score = 0.15 * job.quality_score
    categories = query_categories(query)
    if job.category and job.category in categories:
        score += 0.45
        reasons.append(f"category:{job.category}")
    if query.lower() in job.title.lower():
        score += 0.40
        reasons.append("exact_title_phrase")
    elif any(term in tokens(job.title) for term in set(tokens(query))):
        score += 0.20
        reasons.append("title_token")
    return min(1.0, score), reasons


METHODS = ["keyword", "fulltext_bm25", "vector_hash_128", "graph_enhanced", "current_hybrid"]
ABLATIONS = ["without_graph", "without_evidence", "without_rules", "full_system"]


def rank_query(query: str, jobs: list[Job], bm25: BM25, vectors: list[list[float]], role_skills: dict[str, set[str]]) -> dict[str, list[dict[str, Any]]]:
    query_vector = stable_hash_vector(query)
    raw: list[dict[str, Any]] = []
    for index, job in enumerate(jobs):
        evidence, evidence_terms = evidence_signal(query, job)
        graph, graph_terms = graph_signal(query, job, role_skills)
        rule, rule_reasons = rule_signal(query, job)
        raw.append(
            {
                "job": job,
                "keyword": keyword_score(query, job),
                "bm25": bm25.score(query, index),
                "vector": cosine(query_vector, vectors[index]),
                "graph": graph,
                "evidence": evidence,
                "rule": rule,
                "evidence_terms": evidence_terms,
                "graph_terms": graph_terms,
                "rule_reasons": rule_reasons,
            }
        )
    for field in ["keyword", "bm25", "vector", "graph", "evidence", "rule"]:
        normalized = minmax([item[field] for item in raw])
        for item, value in zip(raw, normalized):
            item[f"{field}_norm"] = value

    configurations = {
        "keyword": {"keyword": 1.0},
        "fulltext_bm25": {"bm25": 1.0},
        "vector_hash_128": {"vector": 1.0},
        "graph_enhanced": {"bm25": 0.65, "graph": 0.35},
        "current_hybrid": {"bm25": 0.30, "vector": 0.22, "graph": 0.22, "evidence": 0.16, "rule": 0.10},
        "without_graph": {"bm25": 0.39, "vector": 0.29, "evidence": 0.20, "rule": 0.12},
        "without_evidence": {"bm25": 0.36, "vector": 0.26, "graph": 0.26, "rule": 0.12},
        "without_rules": {"bm25": 0.33, "vector": 0.24, "graph": 0.25, "evidence": 0.18},
        "full_system": {"bm25": 0.30, "vector": 0.22, "graph": 0.22, "evidence": 0.16, "rule": 0.10},
    }
    results: dict[str, list[dict[str, Any]]] = {}
    for name, weights in configurations.items():
        ranked: list[dict[str, Any]] = []
        for item in raw:
            score = sum(weight * item[f"{signal}_norm"] for signal, weight in weights.items())
            if name in {"current_hybrid", "full_system", "without_graph", "without_rules"}:
                score *= 0.75 + 0.25 * item["evidence_norm"]
            ranked.append({**item, "score": score})
        ranked.sort(key=lambda item: (-item["score"], item["job"].record_id))
        results[name] = ranked
    return results


def dcg(grades: list[int]) -> float:
    return sum((2**grade - 1) / math.log2(rank + 2) for rank, grade in enumerate(grades))


def metrics(ids: list[str], grades: dict[str, int], k: int) -> dict[str, Any] | None:
    relevant = {record_id for record_id, grade in grades.items() if int(grade) > 0}
    if not relevant:
        return None
    top = ids[:k]
    true_positive = sum(record_id in relevant for record_id in top)
    precision = true_positive / k
    recall = true_positive / len(relevant)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    observed = [int(grades.get(record_id, 0)) for record_id in top]
    ideal = sorted((int(value) for value in grades.values()), reverse=True)[:k]
    first = next((rank for rank, record_id in enumerate(top, 1) if record_id in relevant), None)
    return {
        f"precision@{k}": round(precision, 6),
        f"recall@{k}": round(recall, 6),
        f"f1@{k}": round(f1, 6),
        f"mrr@{k}": round(1 / first if first else 0.0, 6),
        f"ndcg@{k}": round(dcg(observed) / dcg(ideal) if dcg(ideal) else 0.0, 6),
        "valid_relevant_count": len(relevant),
    }


def audit_qrels(qrels: dict[str, Any], job_ids: set[str]) -> tuple[list[dict[str, Any]], dict[str, dict[str, int]]]:
    audit: list[dict[str, Any]] = []
    valid: dict[str, dict[str, int]] = {}
    for item in qrels.get("queries", []):
        query = str(item.get("query") or "")
        valid[query] = {}
        for record_id, grade in (item.get("grades") or {}).items():
            exists = record_id in job_ids
            audit.append({"query": query, "job_record_id": record_id, "grade": int(grade), "exists_in_frozen_snapshot": exists})
            if exists:
                valid[query][record_id] = int(grade)
    return audit, valid


def failure_category(query: str, relevant_job: Job, rank_row: dict[str, Any] | None, k: int) -> tuple[str, str]:
    if len(relevant_job.responsibility + relevant_job.requirement) < 120:
        return "岗位文本过短", "职责与要求合计少于120字符"
    if rank_row is None or not relevant_job.skill_evidence:
        return "证据缺失", "岗位没有可用技能证据或未进入结果"
    if query.lower() not in relevant_job.full_text.lower() and rank_row.get("graph_norm", 0) > rank_row.get("bm25_norm", 0):
        return "同义表达", "查询原词未出现，主要依赖图谱/别名信号"
    if relevant_job.role_id.startswith("role-") or (query_categories(query) and relevant_job.category not in query_categories(query)):
        return "错误归一化", f"role_id={relevant_job.role_id}, category={relevant_job.category}"
    if int(rank_row.get("rank", k + 1)) > k:
        return "排序错误", f"相关岗位位于第{rank_row.get('rank')}名，未进入top-{k}"
    return "排序错误", "相关岗位虽命中但排序仍有改进空间"


def git_output(args: list[str]) -> str:
    try:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True, encoding="utf-8", errors="replace").strip()
    except (OSError, subprocess.CalledProcessError):
        return "unavailable"


def build_manifest(input_paths: list[Path], jobs: list[Job], qrel_audit: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "freeze_name": "TalentMatch-546-competition-evaluation",
        "created_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "random_seed": SEED,
        "git": {
            "commit": git_output(["rev-parse", "HEAD"]),
            "branch": git_output(["branch", "--show-current"]),
            "status_short": git_output(["status", "--short"]).splitlines(),
        },
        "runtime": {"python": sys.version, "platform": platform.platform()},
        "snapshot": {
            "job_count": len(jobs),
            "unique_job_ids": len({job.record_id for job in jobs}),
            "qrel_rows": len(qrel_audit),
            "valid_qrel_rows": sum(row["exists_in_frozen_snapshot"] for row in qrel_audit),
            "expired_qrel_rows": sum(not row["exists_in_frozen_snapshot"] for row in qrel_audit),
        },
        "files": [
            {"path": str(path.relative_to(ROOT)).replace("\\", "/"), "bytes": path.stat().st_size, "sha256": sha256_file(path)}
            for path in input_paths
            if path.exists()
        ],
        "dependencies": {
            "runner": "Python standard library + scripts.job_taxonomy",
            "fulltext": "offline BM25 implemented in runner",
            "vector": "deterministic 128-dimensional SHA-256 feature hashing; no pretrained semantic model",
            "graph": "data/kg/edges.csv role-requires-skill relations",
            "online_services": "none",
        },
    }


def read_queries(path: Path) -> list[str]:
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if "queries" in payload and payload["queries"] and isinstance(payload["queries"][0], dict):
        return [str(item["query"]) for item in payload["queries"]]
    return [str(item) for item in payload.get("queries", [])]


def annotation_pool(query_catalog: Path, jobs: list[Job], all_rankings: dict[str, dict[str, list[dict[str, Any]]]], pool_depth: int) -> list[dict[str, Any]]:
    queries = read_queries(query_catalog)
    by_id = {job.record_id: job for job in jobs}
    rows: list[dict[str, Any]] = []
    for query_index, query in enumerate(queries, 1):
        pooled: set[str] = set()
        rankings = all_rankings[query]
        for method in METHODS:
            pooled.update(item["job"].record_id for item in rankings[method][:pool_depth])
        rng = random.Random(SEED + query_index)
        ids = sorted(pooled)
        rng.shuffle(ids)
        for candidate_index, record_id in enumerate(ids, 1):
            job = by_id[record_id]
            rows.append(
                {
                    "annotation_id": f"q{query_index:02d}-c{candidate_index:03d}",
                    "query_id": f"q{query_index:02d}",
                    "query": query,
                    "job_record_id": record_id,
                    "job_title": job.title,
                    "responsibility": job.responsibility,
                    "requirement": job.requirement,
                    "relevance_grade": "",
                    "evidence_sufficiency": "",
                    "failure_category": "",
                    "rationale": "",
                    "annotator_id": "",
                    "annotation_date": "",
                }
            )
    return rows


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run(args: argparse.Namespace) -> dict[str, Any]:
    jobs_path = Path(args.jobs).resolve()
    qrels_path = Path(args.qrels).resolve()
    graph_path = Path(args.graph_edges).resolve()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    jobs = load_jobs(jobs_path)
    if args.expected_jobs and len(jobs) != args.expected_jobs:
        raise ValueError(f"Expected {args.expected_jobs} jobs, found {len(jobs)}")
    qrels = json.loads(qrels_path.read_text(encoding="utf-8-sig"))
    qrel_audit, valid_qrels = audit_qrels(qrels, {job.record_id for job in jobs})
    role_skills = load_graph(graph_path)
    bm25 = BM25([job.full_text for job in jobs])
    vectors = [stable_hash_vector(job.full_text) for job in jobs]
    queries = [str(item.get("query") or "") for item in qrels.get("queries", [])]

    catalog_path = Path(args.query_catalog).resolve() if args.query_catalog else None
    catalog_queries = read_queries(catalog_path) if catalog_path else []
    all_queries = list(dict.fromkeys([*queries, *catalog_queries]))
    all_rankings = {query: rank_query(query, jobs, bm25, vectors, role_skills) for query in all_queries}

    case_rows: list[dict[str, Any]] = []
    result_by_method: dict[str, list[dict[str, Any]]] = {name: [] for name in [*METHODS, *ABLATIONS]}
    for query in queries:
        grades = valid_qrels.get(query, {})
        for method in [*METHODS, *ABLATIONS]:
            ranked = all_rankings[query][method]
            ids = [item["job"].record_id for item in ranked]
            query_metrics = metrics(ids, grades, args.k)
            result_by_method[method].append({"query": query, "metrics": query_metrics, "valid_qrels": len(grades)})
            for rank, item in enumerate(ranked, 1):
                job = item["job"]
                case_rows.append(
                    {
                        "query": query,
                        "method": method,
                        "rank": rank,
                        "job_record_id": job.record_id,
                        "job_title": job.title,
                        "score": round(item["score"], 8),
                        "grade": grades.get(job.record_id),
                        "keyword_signal": round(item["keyword_norm"], 6),
                        "bm25_signal": round(item["bm25_norm"], 6),
                        "vector_signal": round(item["vector_norm"], 6),
                        "graph_signal": round(item["graph_norm"], 6),
                        "evidence_signal": round(item["evidence_norm"], 6),
                        "rule_signal": round(item["rule_norm"], 6),
                        "evidence_terms": item["evidence_terms"],
                        "graph_terms": item["graph_terms"],
                        "rule_reasons": item["rule_reasons"],
                        "source_url": job.source_url,
                    }
                )

    reviewers = int((qrels.get("metadata") or {}).get("reviewers") or 0)
    expired = sum(not row["exists_in_frozen_snapshot"] for row in qrel_audit)
    zero_label_queries = [query for query in queries if not valid_qrels.get(query)]
    formal_ready = reviewers >= 2 and expired == 0 and not zero_label_queries
    summaries: dict[str, Any] = {}
    metric_names = [f"precision@{args.k}", f"recall@{args.k}", f"f1@{args.k}", f"mrr@{args.k}", f"ndcg@{args.k}"]
    for method, results in result_by_method.items():
        evaluable = [item["metrics"] for item in results if item["metrics"] is not None]
        summaries[method] = {
            "evaluable_query_count": len(evaluable),
            **{name: round(mean(item[name] for item in evaluable), 6) if evaluable else None for name in metric_names},
        }

    row_lookup = {(row["query"], row["method"], row["job_record_id"]): row for row in case_rows}
    job_lookup = {job.record_id: job for job in jobs}
    failures: list[dict[str, Any]] = []
    for query, grades in valid_qrels.items():
        for record_id, grade in grades.items():
            if grade <= 0:
                continue
            for method in METHODS:
                row = row_lookup.get((query, method, record_id))
                if row and row["rank"] <= args.k:
                    continue
                category, reason = failure_category(query, job_lookup[record_id], row, args.k)
                failures.append({"query": query, "method": method, "job_record_id": record_id, "job_title": job_lookup[record_id].title, "rank": row["rank"] if row else None, "category": category, "reason": reason})

    input_paths = [jobs_path, qrels_path, graph_path, ROOT / "data/kg/nodes.csv", ROOT / "data/kg/role_aliases.csv", ROOT / "data/etl/etl_manifest.json", ROOT / "data/kg/kg_manifest.json", ROOT / "scripts/job_taxonomy.py", Path(__file__).resolve(), ROOT / "requirements.txt", ROOT / "requirements-dev.txt", ROOT / "pyproject.toml"]
    if catalog_path:
        input_paths.append(catalog_path)
    manifest = build_manifest(input_paths, jobs, qrel_audit)
    report = {
        "status": "formal_evaluation" if formal_ready else "diagnostic_only_blocked_formal_metrics",
        "formal_metrics": summaries if formal_ready else None,
        "diagnostic_metrics": summaries,
        "metric_scope": "all queries" if formal_ready else "surviving judged IDs only; unjudged candidates treated as non-relevant; not suitable for competition claims",
        "k": args.k,
        "methods": METHODS,
        "ablations": ABLATIONS,
        "formal_readiness": {
            "ready": formal_ready,
            "reviewers_declared": reviewers,
            "expired_qrel_rows": expired,
            "queries_without_valid_labels": zero_label_queries,
            "blockers": [
                message
                for condition, message in [
                    (reviewers < 2, "qrels have fewer than two independent reviewers"),
                    (expired > 0, f"{expired} qrel rows reference jobs outside the 546-job snapshot"),
                    (bool(zero_label_queries), f"{len(zero_label_queries)} queries have no surviving labels"),
                ]
                if condition
            ],
        },
        "per_query": result_by_method,
    }

    write_json(output_dir / "freeze_manifest.json", manifest)
    write_json(output_dir / "evaluation_report.json", report)
    write_jsonl(output_dir / "per_case_results.jsonl", case_rows)
    write_csv(output_dir / "qrel_id_audit.csv", qrel_audit)
    write_csv(output_dir / "failure_cases.csv", failures or [{"query": "", "method": "", "job_record_id": "", "job_title": "", "rank": "", "category": "无可分类失败", "reason": "残存相关岗位均进入top-k或标签不足"}])
    summary_rows = [
        {
            "status": "formal" if formal_ready else "diagnostic_only",
            "method": method,
            **summaries[method],
        }
        for method in METHODS
    ]
    ablation_rows = [
        {
            "status": "formal" if formal_ready else "diagnostic_only",
            "configuration": method,
            **summaries[method],
        }
        for method in ABLATIONS
    ]
    write_csv(output_dir / "summary_metrics.csv", summary_rows)
    write_csv(output_dir / "ablation_metrics.csv", ablation_rows)
    failure_counts = Counter(item["category"] for item in failures)
    write_csv(
        output_dir / "failure_category_summary.csv",
        [
            {"category": category, "confirmed_count": failure_counts.get(category, 0), "scope": "surviving labels only"}
            for category in ["同义表达", "证据缺失", "岗位文本过短", "错误归一化", "排序错误"]
        ],
    )
    if catalog_path:
        pool_rows = annotation_pool(catalog_path, jobs, all_rankings, args.pool_depth)
        write_csv(output_dir / "annotation" / "annotation_pool_master.csv", pool_rows)
        for annotator_index, annotator in enumerate(["A", "B"], 1):
            shuffled = list(pool_rows)
            random.Random(SEED + annotator_index * 1000).shuffle(shuffled)
            write_csv(output_dir / "annotation" / f"annotator_{annotator}_randomized.csv", shuffled)
        arbitration = [
            {"annotation_id": row["annotation_id"], "query_id": row["query_id"], "query": row["query"], "job_record_id": row["job_record_id"], "job_title": row["job_title"], "annotator_A_grade": "", "annotator_B_grade": "", "disagreement": "", "arbitrated_grade": "", "arbitrator_id": "", "arbitration_rationale": "", "arbitration_date": ""}
            for row in pool_rows
        ]
        write_csv(output_dir / "annotation" / "arbitration_template.csv", arbitration)

    output_hashes = []
    for path in sorted(output_dir.rglob("*")):
        if path.is_file() and path.name != "output_hashes.json":
            output_hashes.append({"path": str(path.relative_to(output_dir)).replace("\\", "/"), "bytes": path.stat().st_size, "sha256": sha256_file(path)})
    write_json(output_dir / "output_hashes.json", output_hashes)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", default=str(ROOT / "data/etl/unified_jobs.csv"))
    parser.add_argument("--qrels", default=str(ROOT / "data/benchmarks/retrieval_qrels_v1.json"))
    parser.add_argument("--graph-edges", default=str(ROOT / "data/kg/edges.csv"))
    parser.add_argument("--query-catalog", default=str(ROOT / "data/benchmarks/competition_v2/query_catalog.json"))
    parser.add_argument("--output-dir", default=str(ROOT / "outputs/competition_evidence_546"))
    parser.add_argument("--expected-jobs", type=int, default=546)
    parser.add_argument("--k", type=int, default=DEFAULT_K)
    parser.add_argument("--pool-depth", type=int, default=10)
    args = parser.parse_args()
    report = run(args)
    print(json.dumps({"status": report["status"], "formal_readiness": report["formal_readiness"], "diagnostic_metrics": report["diagnostic_metrics"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
