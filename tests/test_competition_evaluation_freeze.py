from pathlib import Path

from scripts.run_competition_evaluation import (
    BM25,
    audit_qrels,
    load_graph,
    load_jobs,
    metrics,
    rank_query,
    stable_hash_vector,
)


ROOT = Path(__file__).resolve().parents[1]


def test_frozen_snapshot_has_546_unique_jobs():
    jobs = load_jobs(ROOT / "data/etl/unified_jobs.csv")
    assert len(jobs) == 546
    assert len({job.record_id for job in jobs}) == 546


def test_old_qrels_are_expired_and_excluded():
    import json

    jobs = load_jobs(ROOT / "data/etl/unified_jobs.csv")
    qrels = json.loads((ROOT / "data/benchmarks/retrieval_qrels_v1.json").read_text(encoding="utf-8"))
    audit, valid = audit_qrels(qrels, {job.record_id for job in jobs})
    assert sum(row["exists_in_frozen_snapshot"] for row in audit) == 3
    assert sum(not row["exists_in_frozen_snapshot"] for row in audit) == 37
    assert sum(len(grades) for grades in valid.values()) == 3


def test_all_methods_use_same_candidate_count_and_are_deterministic():
    jobs = load_jobs(ROOT / "data/etl/unified_jobs.csv")
    bm25 = BM25([job.full_text for job in jobs])
    vectors = [stable_hash_vector(job.full_text) for job in jobs]
    graph = load_graph(ROOT / "data/kg/edges.csv")
    first = rank_query("游戏引擎", jobs, bm25, vectors, graph)
    second = rank_query("游戏引擎", jobs, bm25, vectors, graph)
    assert all(len(rows) == 546 for rows in first.values())
    assert [row["job"].record_id for row in first["current_hybrid"]] == [row["job"].record_id for row in second["current_hybrid"]]


def test_metric_definitions_have_expected_values():
    result = metrics(["a", "x", "b"], {"a": 3, "b": 1}, 3)
    assert result is not None
    assert result["precision@3"] == 0.666667
    assert result["recall@3"] == 1.0
    assert result["mrr@3"] == 1.0
