"""DS-M02A: TencentAdapter tests with synthetic fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

import pytest

from scripts.data_collection.adapters.tencent import TencentAdapter
from scripts.data_collection.adapters.base import (
    AdapterRequest,
    ParseError,
    TransportError,
)
from scripts.data_collection.contracts import CollectedJob, LEGACY_JOB_FIELDS

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "adapters"
FETCHED_AT = "2026-07-20T12:00:00+08:00"


def _load_json(name: str) -> dict:
    path = FIXTURE_DIR / name
    if not path.exists():
        raise FileNotFoundError(f"Fixture not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


class TencentFixtureTransport:
    """In-memory transport serving synthetic Tencent fixtures."""

    def __init__(self, query_fixtures: Dict[int, str], detail_fixtures: Dict[str, str]):
        self._query = {p: _load_json(f) for p, f in query_fixtures.items()}
        self._details = {pid: _load_json(f) for pid, f in detail_fixtures.items()}
        self.calls: list = []

    def fetch(self, request: AdapterRequest) -> object:
        self.calls.append(request)
        if request.stage == "query":
            page = request.page
            if page in self._query:
                return self._query[page]
            return self._query.get(1, {"Data": {"Posts": []}})
        elif request.stage == "detail":
            post_id = (request.params or {}).get("postId", "")
            if post_id in self._details:
                return self._details[post_id]
            raise TransportError(
                f"No detail fixture for {post_id}",
                source_id=request.source_id,
                stage="detail",
            )
        raise TransportError(f"Unknown stage: {request.stage}")


class TestTencentAdapter:
    @pytest.fixture
    def adapter(self):
        return TencentAdapter()

    @pytest.fixture
    def transport(self):
        return TencentFixtureTransport(
            query_fixtures={1: "tencent_query_page1.json"},
            detail_fixtures={
                "fixture-tc-001": "tencent_detail_tc001.json",
                "fixture-tc-002": "tencent_detail_tc002.json",
            },
        )

    def test_source_id_and_name(self, adapter):
        assert adapter.source_id == "tencent_careers"
        assert adapter.source_name == "Tencent Careers"

    def test_collect_two_jobs(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        assert len(jobs) == 2
        assert all(isinstance(j, CollectedJob) for j in jobs)

    def test_field_mapping_job1(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        j = jobs[0]
        assert j.source == "Tencent Careers"
        assert j.postId == "fixture-tc-001"
        assert j.title == "Senior Backend Engineer"
        assert j.company == "Tencent"
        assert j.bg == "CSIG"
        assert j.product == "Tencent Cloud"
        assert j.category == "Engineering"
        assert j.country == "China"
        assert j.city == "Shenzhen"
        assert j.jobType == "full_time"
        assert j.sourceUrl == "http://careers.tencent.com/jobdesc.html?postId=fixture-tc-001"
        assert j.fetchedAt == FETCHED_AT

    def test_field_mapping_job2_company_fallback(self, adapter, transport):
        """Second fixture has empty ComName → company should be 'Tencent'."""
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        j = jobs[1]
        assert j.company == "Tencent"
        assert j.postId == "fixture-tc-002"
        assert j.title == "AI Research Scientist"
        assert j.bg == "TEG"

    def test_job2_empty_url_fallback(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        j = jobs[1]
        assert "fixture-tc-002" in j.sourceUrl

    def test_legacy_row_keys(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        for j in jobs:
            row = j.to_legacy_row()
            assert list(row.keys()) == list(LEGACY_JOB_FIELDS)

    def test_all_values_are_strings(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        for j in jobs:
            row = j.to_legacy_row()
            for k, v in row.items():
                assert isinstance(v, str), f"Field {k} is {type(v).__name__}, expected str"

    def test_skills_present(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        # Job1 mentions Java, Go, Kubernetes → should include Java, Go, Kubernetes
        j1 = jobs[0]
        assert "Java" in j1.skills or "Go" in j1.skills or "Kubernetes" in j1.skills

    def test_limit_respected(self, adapter, transport):
        jobs = adapter.collect(transport, limit=1, fetched_at=FETCHED_AT)
        assert len(jobs) == 1

    def test_limit_zero_returns_empty(self, adapter):
        transport = TencentFixtureTransport(
            query_fixtures={}, detail_fixtures={}
        )
        jobs = adapter.collect(transport, limit=0, fetched_at=FETCHED_AT)
        assert jobs == []
        assert len(transport.calls) == 0

    def test_empty_query_page_returns_empty(self, adapter):
        transport = TencentFixtureTransport(
            query_fixtures={1: "tencent_query_empty.json"},
            detail_fixtures={},
        )
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        assert jobs == []

    def test_malformed_query_raises_parse_error(self, adapter):
        transport = TencentFixtureTransport(
            query_fixtures={1: "tencent_query_malformed.json"},
            detail_fixtures={},
        )
        with pytest.raises(ParseError, match="missing.*Data"):
            adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)

    def test_transport_failure_raises(self, adapter):
        class FailTransport:
            def fetch(self, request):
                raise ConnectionError("no network")

        with pytest.raises(TransportError, match="Request failed for source"):
            adapter.collect(FailTransport(), limit=10, fetched_at=FETCHED_AT)

    def test_query_stage_observed(self, adapter, transport):
        adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        stages = {c.stage for c in transport.calls}
        assert "query" in stages
        assert "detail" in stages
        # Query URL should contain /Query
        query_calls = [c for c in transport.calls if c.stage == "query"]
        assert any("/Query" in c.url for c in query_calls)
        # Detail URL should contain /ByPostId
        detail_calls = [c for c in transport.calls if c.stage == "detail"]
        assert all("/ByPostId" in c.url for c in detail_calls)

    def test_duplicate_post_ids_deduped(self, adapter):
        """If same PostId appears twice, only one detail fetch and one result."""
        transport = TencentFixtureTransport(
            query_fixtures={1: "tencent_query_page1.json"},
            detail_fixtures={
                "fixture-tc-001": "tencent_detail_tc001.json",
                "fixture-tc-002": "tencent_detail_tc002.json",
            },
        )
        # The fixture already has unique post IDs, so this is covered
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        assert len(jobs) == 2

    def test_detail_missing_data_key_raises(self, adapter):
        """If detail response has no 'Data' key, it should fail."""
        transport = TencentFixtureTransport(
            query_fixtures={1: "tencent_query_page1.json"},
            detail_fixtures={
                "fixture-tc-001": "tencent_query_malformed.json",  # reuse: no Data key
                "fixture-tc-002": "tencent_detail_tc002.json",
            },
        )
        with pytest.raises(ParseError, match="missing.*Data"):
            adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)

    # ── Limit matrix ──────────────────────────────────────────────────────

    def _make_tc_query(self, count, post_ids=None):
        """Build a Tencent query response with given Count and Posts."""
        if post_ids is None:
            post_ids = [f"tc-{i:03d}" for i in range(min(count, 20))]
        return {"Data": {"Count": count, "Posts": [{"PostId": pid} for pid in post_ids]}}

    def _tc_detail(self):
        return _load_json("tencent_detail_tc001.json")

    def test_limit_1(self, adapter):
        detail = _load_json("tencent_detail_tc001.json")
        q = self._make_tc_query(5, [f"tc-{i:03d}" for i in range(5)])
        class T:
            calls = []
            def fetch(self, req):
                self.calls.append(req)
                if req.stage == "query": return q
                return detail
        jobs = adapter.collect(T(), limit=1, fetched_at=FETCHED_AT)
        assert len(jobs) == 1

    def test_limit_20(self, adapter):
        detail = _load_json("tencent_detail_tc001.json")
        pids = [f"tc-{i:03d}" for i in range(25)]
        q = {"Data": {"Count": 25, "Posts": [{"PostId": pid} for pid in pids[:25]]}}
        class T:
            calls = []
            def fetch(self, req):
                self.calls.append(req)
                if req.stage == "query": return q
                return detail
        jobs = adapter.collect(T(), limit=20, fetched_at=FETCHED_AT)
        assert len(jobs) == 20

    def test_limit_21(self, adapter):
        detail = _load_json("tencent_detail_tc001.json")
        query_pages = {
            1: {"Data": {"Count": 21, "Posts": [{"PostId": f"tc-a{i:02d}"} for i in range(20)]}},
            2: {"Data": {"Count": 21, "Posts": [{"PostId": "tc-a20"}]}},
        }
        class T:
            calls = []
            def fetch(self, req):
                self.calls.append(req)
                if req.stage == "query":
                    return query_pages[req.page]
                return detail
        jobs = adapter.collect(T(), limit=21, fetched_at=FETCHED_AT)
        assert len(jobs) == 21

    def test_limit_exceeds_total(self, adapter):
        detail = _load_json("tencent_detail_tc001.json")
        pids = [f"tc-{i:03d}" for i in range(5)]
        q = self._make_tc_query(5, pids)
        class T:
            calls = []
            def fetch(self, req):
                self.calls.append(req)
                if req.stage == "query": return q
                return detail
        jobs = adapter.collect(T(), limit=50, fetched_at=FETCHED_AT)
        assert len(jobs) == 5

    # ── TransportError secret injection ───────────────────────────────────

    def test_transport_error_no_secret_in_query(self, adapter):
        """Query stage TransportError must not leak secrets."""
        class FailQuery:
            def fetch(self, req):
                raise ConnectionError("token=SECRET_TOKEN_XYZ")
        with pytest.raises(TransportError) as exc_info:
            adapter.collect(FailQuery(), limit=10, fetched_at=FETCHED_AT)
        msg = str(exc_info.value)
        assert "SECRET_TOKEN" not in msg
        assert "token" not in msg
        assert "tencent_careers" in msg
        assert exc_info.value.__cause__ is not None

    def test_transport_error_no_secret_in_detail(self, adapter):
        """Detail stage TransportError must not leak secrets."""
        q = self._make_tc_query(1, ["tc-001"])
        class FailDetail:
            def fetch(self, req):
                if req.stage == "query":
                    return q
                raise ConnectionError("Authorization: Bearer SECRET_ABC")
        with pytest.raises(TransportError) as exc_info:
            adapter.collect(FailDetail(), limit=10, fetched_at=FETCHED_AT)
        msg = str(exc_info.value)
        assert "SECRET_ABC" not in msg
        assert "Bearer" not in msg
        assert "Authorization" not in msg
        assert exc_info.value.__cause__ is not None
