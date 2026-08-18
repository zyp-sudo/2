from __future__ import annotations

import csv
from pathlib import Path

import app.services.competition_core as svc


def _write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_load_kg_panorama_maps_canonical_artifacts(tmp_path, monkeypatch):
    nodes_path = tmp_path / "nodes.csv"
    edges_path = tmp_path / "edges.csv"
    _write_csv(
        nodes_path,
        ["id", "label", "type", "canonical", "count", "first_seen", "last_seen", "properties"],
        [
            {
                "id": "role:backend-engineer",
                "label": "Backend Engineer",
                "type": "job",
                "canonical": "backend-engineer",
                "count": "2",
                "first_seen": "2026-06",
                "last_seen": "2026-07",
                "properties": '{"category":"backend_engineering"}',
            },
            {
                "id": "skill:python",
                "label": "Python",
                "type": "skill",
                "canonical": "Python",
                "count": "2",
                "first_seen": "2026-06",
                "last_seen": "2026-07",
                "properties": "{}",
            },
            {
                "id": "cap:programming",
                "label": "Programming",
                "type": "capability",
                "canonical": "Programming",
                "count": "2",
                "first_seen": "2026-06",
                "last_seen": "2026-07",
                "properties": "{}",
            },
        ],
    )
    _write_csv(
        edges_path,
        ["id", "from", "to", "type", "weight", "confidence", "first_seen", "last_seen", "evidence"],
        [
            {
                "id": "role:backend-engineer->requires->skill:python",
                "from": "role:backend-engineer",
                "to": "skill:python",
                "type": "requires",
                "weight": "2",
                "confidence": "0.61",
                "first_seen": "2026-06",
                "last_seen": "2026-07",
                "evidence": "source-job-1",
            },
            {
                "id": "skill:python->belongs_to->cap:programming",
                "from": "skill:python",
                "to": "cap:programming",
                "type": "belongs_to",
                "weight": "2",
                "confidence": "0.61",
                "first_seen": "2026-06",
                "last_seen": "2026-07",
                "evidence": "Python",
            },
        ],
    )
    monkeypatch.setattr(svc, "_KG_NODES_PATH", nodes_path)
    monkeypatch.setattr(svc, "_KG_EDGES_PATH", edges_path)
    monkeypatch.setattr(svc, "_KG_MANIFEST_PATH", tmp_path / "missing-manifest.json")

    result = svc._load_kg_panorama()

    assert result is not None
    assert result["meta"]["node_count"] == 3
    assert result["meta"]["edge_count"] == 2
    assert [node["type"] for node in result["nodes"]] == ["role", "skill", "capability"]
    assert [edge["relation"] for edge in result["edges"]] == ["requires", "related_to"]
    assert result["nodes"][0]["stack"] == "backend"
    assert all(node["source_ids"] for node in result["nodes"])


def test_panorama_filter_does_not_reintroduce_unmatched_roles():
    nodes = [
        {"id": "role:a", "type": "role", "stack": "ai"},
        {"id": "role:b", "type": "role", "stack": "backend"},
        {"id": "skill:shared", "type": "skill", "stack": None},
        {"id": "cap:engineering", "type": "capability", "stack": None},
    ]
    edges = [
        {"source": "role:a", "target": "skill:shared", "relation": "requires"},
        {"source": "role:b", "target": "skill:shared", "relation": "requires"},
        {"source": "skill:shared", "target": "cap:engineering", "relation": "related_to"},
    ]

    filtered_nodes, filtered_edges = svc._filter_panorama(
        nodes,
        edges,
        stack="ai",
        level=None,
        version=None,
    )

    assert {node["id"] for node in filtered_nodes} == {
        "role:a",
        "skill:shared",
        "cap:engineering",
    }
    assert {edge["source"] for edge in filtered_edges} == {"role:a", "skill:shared"}
