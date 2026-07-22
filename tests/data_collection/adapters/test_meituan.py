"""DS-M02A: MeituanAdapter tests with synthetic fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

import pytest

from scripts.data_collection.adapters.meituan import MeituanAdapter
from scripts.data_collection.adapters.base import (
    AdapterRequest,
    ParseError,
    TransportError,
)
from scripts.data_collection.contracts import CollectedJob, LEGACY_JOB_FIELDS

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "adapters"
FETCHED_AT = "2026-07-20T12:00:00+08:00"


def _load_json(name: str) -> dict:
    return json.loads((FIXTURE_DIR / name).read_text(encoding="utf-8"))


class MeituanFixtureTransport:
    def __init__(self, page_fixtures: Dict[int, str]):
        self._pages = {p: _load_json(f) for p, f in page_fixtures.items()}
        self.calls: list = []

    def fetch(self, request: AdapterRequest) -> object:
        self.calls.append(request)
        page = request.page
        if page in self._pages:
            return self._pages[page]
        raise TransportError(f"No fixture for page {page}", source_id=request.source_id, stage=request.stage)


class TestMeituanAdapter:
    @pytest.fixture
    def adapter(self):
        return MeituanAdapter()

    @pytest.fixture
    def transport(self):
        return MeituanFixtureTransport({1: "meituan_page1.json"})

    def test_source_id_and_name(self, adapter):
        assert adapter.source_id == "meituan_careers"
        assert adapter.source_name == "Meituan Careers"

    def test_collect_two_jobs(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        assert len(jobs) == 2
        assert all(isinstance(j, CollectedJob) for j in jobs)

    def test_job1_fields(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        j = jobs[0]
        assert j.source == "Meituan Careers"
        assert j.postId == "fixture-mt-001"
        assert j.title == "Java Backend Developer"
        assert j.company == "Meituan"
        assert j.category == "Engineering"
        assert "Beijing" in j.city
        assert "Shanghai" in j.city
        assert "Delivery Platform" in j.bg
        assert j.country == "China"
        assert j.jobType == "full_time"
        assert j.workYears == "5-10"
        assert j.fetchedAt == FETCHED_AT

    def test_job2_fallbacks(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        j = jobs[1]
        assert j.postId == "fixture-mt-002"
        assert j.title == "Data Engineer"
        assert j.category == "Data"  # jobFamily, no jobFamilyGroup
        # cityList empty → city empty
        assert j.city == ""
        assert j.bg == ""  # department empty

    def test_legacy_row_keys(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        for j in jobs:
            row = j.to_legacy_row()
            assert list(row.keys()) == list(LEGACY_JOB_FIELDS)

    def test_all_strings(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        for j in jobs:
            row = j.to_legacy_row()
            for k, v in row.items():
                assert isinstance(v, str), f"Field {k} is {type(v).__name__}"

    def test_limit_respected(self, adapter, transport):
        jobs = adapter.collect(transport, limit=1, fetched_at=FETCHED_AT)
        assert len(jobs) == 1

    def test_limit_zero_no_transport(self, adapter):
        t = MeituanFixtureTransport({})
        jobs = adapter.collect(t, limit=0, fetched_at=FETCHED_AT)
        assert jobs == []
        assert len(t.calls) == 0

    def test_empty_list_is_legal_empty(self, adapter):
        t = MeituanFixtureTransport({1: "meituan_page_empty.json"})
        jobs = adapter.collect(t, limit=10, fetched_at=FETCHED_AT)
        assert jobs == []

    def test_missing_data_key_raises(self, adapter):
        t = MeituanFixtureTransport({1: "meituan_malformed.json"})
        with pytest.raises(ParseError, match="missing.*data"):
            adapter.collect(t, limit=10, fetched_at=FETCHED_AT)

    def test_transport_failure_raises(self, adapter):
        class Fail:
            def fetch(self, req):
                raise ConnectionError("fail")
        with pytest.raises(TransportError, match="Request failed for source"):
            adapter.collect(Fail(), limit=10, fetched_at=FETCHED_AT)

    def test_post_request_structure(self, adapter, transport):
        adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        assert len(transport.calls) > 0
        req = transport.calls[0]
        assert req.method == "POST"
        assert "meituan" in req.url.lower()
        assert req.body is not None
        assert "page" in req.body

    def test_source_url_format(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        j = jobs[0]
        assert "jobUnionId=fixture-mt-001" in j.sourceUrl

    def test_non_dict_item_raises_parse_error(self, adapter):
        """Non-dict item in data.list → ParseError, not silently skipped."""
        import json
        items = [
            {"jobUnionId": "ok-1", "name": "valid"},
            "not-a-dict",
            {"jobUnionId": "ok-2", "name": "also-valid"},
        ]
        payload = {"data": {"list": items, "page": {"totalPage": 1}}}
        raw = json.dumps(payload)

        class NonDictTransport:
            calls = []
            def fetch(self, req):
                self.calls.append(req)
                return json.loads(raw)

        with pytest.raises(ParseError, match="Non-dict item"):
            adapter.collect(NonDictTransport(), limit=10, fetched_at=FETCHED_AT)

    def test_invalid_total_page_raises_parse_error(self, adapter):
        """Non-numeric totalPage → ParseError with cause."""
        import json
        items = [{"jobUnionId": "ok-1", "name": "Engineer"}]
        payload = {"data": {"list": items, "page": {"totalPage": "not-a-number"}}}
        raw = json.dumps(payload)

        class BadMetaTransport:
            calls = []
            def fetch(self, req):
                self.calls.append(req)
                return json.loads(raw)

        with pytest.raises(ParseError, match="Invalid totalPage"):
            adapter.collect(BadMetaTransport(), limit=10, fetched_at=FETCHED_AT)

    def test_transport_error_preserves_cause(self, adapter):
        class Fail:
            def fetch(self, req):
                raise ConnectionError("simulated connection refused")
        try:
            adapter.collect(Fail(), limit=10, fetched_at=FETCHED_AT)
        except TransportError as e:
            assert e.__cause__ is not None
            assert isinstance(e.__cause__, ConnectionError)
            assert "page 1" in str(e)

    # ── Pagination boundary tests ──────────────────────────────────────────

    def _make_payload(self, items, page_meta=None):
        """Build a Meituan-style payload dict."""
        data = {"list": items}
        if page_meta is not None:
            data["page"] = page_meta
        return {"data": data}

    def _collect_with_payload(self, payload, limit=10):
        import json
        raw = json.dumps(payload)

        class T:
            calls = []
            def fetch(self, req):
                self.calls.append(req)
                return json.loads(raw)

        adapter = MeituanAdapter()
        return adapter.collect(T(), limit=limit, fetched_at=FETCHED_AT), T.calls

    def test_page_key_missing_terminates_by_empty_list(self):
        """When 'page' key is absent, no metadata guard; termination by empty list only."""
        items = [{"jobUnionId": "x", "name": "R", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        payload = self._make_payload(items)  # no "page" key
        jobs, calls = self._collect_with_payload(payload, limit=2)
        assert len(jobs) == 1
        assert len(calls) == 1

    def test_page_is_none_treated_as_absent(self):
        """When 'page' is None, guard skips (same as absent)."""
        items = [{"jobUnionId": "x", "name": "R", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        payload = self._make_payload(items, page_meta=None)
        jobs, calls = self._collect_with_payload(payload, limit=2)
        assert len(jobs) == 1

    def test_page_empty_dict_totalpage_absent(self):
        """When 'page' is {} (empty dict), totalPage absent → no tp check."""
        items = [{"jobUnionId": "x", "name": "R", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        payload = self._make_payload(items, page_meta={})
        jobs, calls = self._collect_with_payload(payload, limit=2)
        assert len(jobs) == 1

    def test_page_is_list_raises_parse_error(self):
        """page is a list → ParseError, not silently ignored."""
        items = [{"jobUnionId": "x", "name": "R", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        payload = self._make_payload(items, page_meta=["not", "a", "dict"])
        with pytest.raises(ParseError, match="data.page.*must be dict"):
            self._collect_with_payload(payload)

    def test_page_is_string_raises_parse_error(self):
        """page is a string → ParseError."""
        items = [{"jobUnionId": "x", "name": "R", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        payload = self._make_payload(items, page_meta="page-one")
        with pytest.raises(ParseError, match="data.page.*must be dict"):
            self._collect_with_payload(payload)

    def test_totalpage_non_integer_float_raises_parse_error(self):
        """totalPage=3.5 (non-integer float) → ParseError, no silent truncation."""
        items = [{"jobUnionId": "x", "name": "R", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        payload = self._make_payload(items, page_meta={"totalPage": 3.5})
        with pytest.raises(ParseError, match="Invalid totalPage"):
            self._collect_with_payload(payload)

    def test_totalpage_bool_true_raises_parse_error(self):
        """totalPage=True (bool) → ParseError."""
        items = [{"jobUnionId": "x", "name": "R", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        payload = self._make_payload(items, page_meta={"totalPage": True})
        with pytest.raises(ParseError, match="Invalid totalPage"):
            self._collect_with_payload(payload)

    def test_totalpage_bool_false_raises_parse_error(self):
        """totalPage=False → ParseError (bool is int subclass, but rejected)."""
        items = [{"jobUnionId": "x", "name": "R", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        payload = self._make_payload(items, page_meta={"totalPage": False})
        with pytest.raises(ParseError, match="Invalid totalPage"):
            self._collect_with_payload(payload)

    def test_totalpage_negative_raises_parse_error(self):
        """totalPage=-1 → ParseError."""
        items = [{"jobUnionId": "x", "name": "R", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        payload = self._make_payload(items, page_meta={"totalPage": -1})
        with pytest.raises(ParseError, match="must be positive"):
            self._collect_with_payload(payload)

    def test_totalpage_zero_raises_parse_error(self):
        """totalPage=0 → ParseError."""
        items = [{"jobUnionId": "x", "name": "R", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        payload = self._make_payload(items, page_meta={"totalPage": 0})
        with pytest.raises(ParseError, match="must be positive"):
            self._collect_with_payload(payload)

    def test_totalpage_exceeds_max_raises_parse_error(self):
        """totalPage > 200 → ParseError, no long loop."""
        items = [{"jobUnionId": "x", "name": "R", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        payload = self._make_payload(items, page_meta={"totalPage": 250})
        with pytest.raises(ParseError, match="exceeds safety limit"):
            self._collect_with_payload(payload)

    def test_totalpage_positive_int_normal_termination(self):
        """totalPage=1 with page_no=1 → breaks after first page (normal)."""
        items = [{"jobUnionId": "x", "name": "R", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        payload = self._make_payload(items, page_meta={"totalPage": 1})
        jobs, calls = self._collect_with_payload(payload, limit=5)
        assert len(jobs) == 1
        assert len(calls) == 1

    # ── Limit matrix ──────────────────────────────────────────────────────

    def _make_items(self, count):
        return [{"jobUnionId": f"mt-{i:03d}", "name": f"R{i}", "jobDuty": "d",
                 "jobType": "1", "workYear": "3", "cityList": [], "department": []}
                for i in range(count)]

    def test_limit_1(self):
        items = self._make_items(5)
        payload = self._make_payload(items, page_meta={"totalPage": 1})
        jobs, _ = self._collect_with_payload(payload, limit=1)
        assert len(jobs) == 1

    def test_limit_100(self):
        items = self._make_items(120)
        payload = self._make_payload(items, page_meta={"totalPage": 1})
        jobs, _ = self._collect_with_payload(payload, limit=100)
        assert len(jobs) == 100

    def test_limit_101(self):
        items = self._make_items(120)
        payload = self._make_payload(items, page_meta={"totalPage": 1})
        jobs, _ = self._collect_with_payload(payload, limit=101)
        assert len(jobs) == 101

    def test_limit_exceeds_total(self):
        items = self._make_items(5)
        payload = self._make_payload(items, page_meta={"totalPage": 1})
        jobs, _ = self._collect_with_payload(payload, limit=200)
        assert len(jobs) == 5

    # ── TransportError secret injection ───────────────────────────────────

    def test_transport_error_no_secret_in_message(self):
        """str(TransportError) must not contain Authorization/Cookie/token/SECRET."""
        class SecretFail:
            def fetch(self, req):
                raise ConnectionError("Authorization: Bearer SECRET_TOKEN_ABC123")
        try:
            MeituanAdapter().collect(SecretFail(), limit=10, fetched_at=FETCHED_AT)
        except TransportError as e:
            msg = str(e)
            assert "SECRET_TOKEN" not in msg
            assert "Bearer" not in msg
            assert "Authorization" not in msg
            assert "meituan_careers" in msg
            assert "page 1" in msg
            assert e.__cause__ is not None
