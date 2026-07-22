"""DS-M02A: HuaweiAdapter tests with synthetic fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

import pytest

from scripts.data_collection.adapters.huawei import HuaweiAdapter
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


class HuaweiFixtureTransport:
    def __init__(self, page_fixtures: Dict[int, str]):
        self._pages = {p: _load_json(f) for p, f in page_fixtures.items()}
        self.calls: list = []

    def fetch(self, request: AdapterRequest) -> object:
        self.calls.append(request)
        page = request.page
        if page in self._pages:
            return self._pages[page]
        return {"result": [], "pageVO": {"totalPages": 0}}


class TestHuaweiAdapter:
    @pytest.fixture
    def adapter(self):
        return HuaweiAdapter()

    @pytest.fixture
    def transport(self):
        return HuaweiFixtureTransport({1: "huawei_page1.json"})

    def test_source_id_and_name(self, adapter):
        assert adapter.source_id == "huawei_careers"
        assert adapter.source_name == "Huawei Careers"

    def test_collect_two_jobs(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        assert len(jobs) == 2
        assert all(isinstance(j, CollectedJob) for j in jobs)

    def test_job1_fields(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        j = jobs[0]
        assert j.source == "Huawei Careers"
        assert j.postId == "fixture-hw-001"
        assert j.title == "5G Algorithm Engineer"
        assert j.company == "Huawei"
        assert j.category == "R&D"
        assert j.country == "China"
        assert j.city == "Pudong"
        assert j.province == "Shanghai"
        assert j.jobType == "full_time"
        assert j.bg == "Wireless Network"
        assert j.fetchedAt == FETCHED_AT

    def test_job2_fallbacks(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        j = jobs[1]
        assert j.postId == "fixture-hw-002"
        assert j.title == "Cloud Platform Architect"
        assert j.category == "Cloud"  # categoryName fallback
        # jobArea empty, jobAddress = "Shenzhen; Guangdong"
        # Legacy extract_city_parts splits by ";" and "," first
        # "Shenzhen; Guangdong" → "Shenzhen" → city="Shenzhen", province=""
        assert j.city == "Shenzhen"
        assert j.province == ""
        assert j.bg == ""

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
        t = HuaweiFixtureTransport({})
        jobs = adapter.collect(t, limit=0, fetched_at=FETCHED_AT)
        assert jobs == []
        assert len(t.calls) == 0

    def test_empty_result_legal(self, adapter):
        t = HuaweiFixtureTransport({1: "huawei_page_empty.json"})
        jobs = adapter.collect(t, limit=10, fetched_at=FETCHED_AT)
        assert jobs == []

    def test_missing_result_key_raises(self, adapter):
        t = HuaweiFixtureTransport({1: "huawei_malformed.json"})
        with pytest.raises(ParseError, match="missing.*result"):
            adapter.collect(t, limit=10, fetched_at=FETCHED_AT)

    def test_transport_failure_raises(self, adapter):
        class Fail:
            def fetch(self, req):
                raise ConnectionError("fail")
        with pytest.raises(TransportError, match="Request failed for source"):
            adapter.collect(Fail(), limit=10, fetched_at=FETCHED_AT)

    def test_get_request_structure(self, adapter, transport):
        adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        assert len(transport.calls) > 0
        req = transport.calls[0]
        assert req.method == "GET"
        assert "huawei" in req.url.lower()
        assert req.params.get("jobType") == "1"

    def test_source_url_format(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        j = jobs[0]
        assert "jobId=HW001" in j.sourceUrl

    def test_non_dict_item_raises_parse_error(self, adapter):
        """Non-dict item in result → ParseError, not silently skipped."""
        import json
        items = [
            {"jobId": "ok-1", "jobname": "valid", "positionReqCode": "R1"},
            "not-a-dict",
            {"jobId": "ok-2", "jobname": "also-valid", "positionReqCode": "R2"},
        ]
        payload = {"result": items, "pageVO": {"totalPages": 1}}
        raw = json.dumps(payload)

        class NonDictTransport:
            calls = []
            def fetch(self, req):
                self.calls.append(req)
                return json.loads(raw)

        with pytest.raises(ParseError, match="Non-dict item"):
            adapter.collect(NonDictTransport(), limit=10, fetched_at=FETCHED_AT)

    def test_invalid_total_pages_raises_parse_error(self, adapter):
        """Non-numeric totalPages → ParseError."""
        import json
        items = [{"jobId": "ok-1", "jobname": "Engineer", "positionReqCode": "R1"}]
        payload = {"result": items, "pageVO": {"totalPages": "invalid"}}
        raw = json.dumps(payload)

        class BadMetaTransport:
            calls = []
            def fetch(self, req):
                self.calls.append(req)
                return json.loads(raw)

        with pytest.raises(ParseError, match="Invalid totalPages"):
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

    def _make_hw_payload(self, items, page_vo=None):
        """Build a Huawei-style payload dict."""
        d = {"result": items}
        if page_vo is not None:
            d["pageVO"] = page_vo
        return d

    def _collect_hw(self, payload, limit=10):
        import json
        raw = json.dumps(payload)

        class T:
            calls = []
            def fetch(self, req):
                self.calls.append(req)
                return json.loads(raw)

        adapter = HuaweiAdapter()
        return adapter.collect(T(), limit=limit, fetched_at=FETCHED_AT), T.calls

    def _make_hw_item(self, uid="x"):
        return {"jobId": uid, "jobname": "Role", "positionReqCode": "R1",
                "mainBusiness": "mb", "jobRequire": "jr", "dataSource": "1"}

    def test_pagevo_missing_terminates_by_empty_list(self):
        """When 'pageVO' key absent, no metadata guard; termination by empty list."""
        items = [self._make_hw_item()]
        payload = self._make_hw_payload(items)  # no pageVO
        jobs, calls = self._collect_hw(payload, limit=2)
        assert len(jobs) == 1
        assert len(calls) == 1

    def test_pagevo_is_none_treated_as_absent(self):
        """When 'pageVO' is None, guard skips."""
        items = [self._make_hw_item()]
        payload = self._make_hw_payload(items, page_vo=None)
        jobs, calls = self._collect_hw(payload, limit=2)
        assert len(jobs) == 1

    def test_pagevo_empty_dict_totalpages_absent(self):
        """pageVO={} → totalPages absent, no tp check."""
        items = [self._make_hw_item()]
        payload = self._make_hw_payload(items, page_vo={})
        jobs, calls = self._collect_hw(payload, limit=2)
        assert len(jobs) == 1

    def test_pagevo_is_list_raises_parse_error(self):
        """pageVO is a list → ParseError."""
        items = [self._make_hw_item()]
        payload = self._make_hw_payload(items, page_vo=["not", "dict"])
        with pytest.raises(ParseError, match="pageVO.*must be dict"):
            self._collect_hw(payload)

    def test_pagevo_is_string_raises_parse_error(self):
        """pageVO is a string → ParseError."""
        items = [self._make_hw_item()]
        payload = self._make_hw_payload(items, page_vo="page-one")
        with pytest.raises(ParseError, match="pageVO.*must be dict"):
            self._collect_hw(payload)

    def test_totalpages_non_integer_float_raises_parse_error(self):
        """totalPages=3.5 → ParseError, no silent truncation."""
        items = [self._make_hw_item()]
        payload = self._make_hw_payload(items, page_vo={"totalPages": 3.5})
        with pytest.raises(ParseError, match="Invalid totalPages"):
            self._collect_hw(payload)

    def test_totalpages_bool_true_raises_parse_error(self):
        """totalPages=True → ParseError."""
        items = [self._make_hw_item()]
        payload = self._make_hw_payload(items, page_vo={"totalPages": True})
        with pytest.raises(ParseError, match="Invalid totalPages"):
            self._collect_hw(payload)

    def test_totalpages_bool_false_raises_parse_error(self):
        """totalPages=False → ParseError."""
        items = [self._make_hw_item()]
        payload = self._make_hw_payload(items, page_vo={"totalPages": False})
        with pytest.raises(ParseError, match="Invalid totalPages"):
            self._collect_hw(payload)

    def test_totalpages_negative_raises_parse_error(self):
        """totalPages=-5 → ParseError."""
        items = [self._make_hw_item()]
        payload = self._make_hw_payload(items, page_vo={"totalPages": -5})
        with pytest.raises(ParseError, match="must be positive"):
            self._collect_hw(payload)

    def test_totalpages_zero_raises_parse_error(self):
        """totalPages=0 → ParseError."""
        items = [self._make_hw_item()]
        payload = self._make_hw_payload(items, page_vo={"totalPages": 0})
        with pytest.raises(ParseError, match="must be positive"):
            self._collect_hw(payload)

    def test_totalpages_exceeds_max_raises_parse_error(self):
        """totalPages > 100 → ParseError, no long loop."""
        items = [self._make_hw_item()]
        payload = self._make_hw_payload(items, page_vo={"totalPages": 150})
        with pytest.raises(ParseError, match="exceeds safety limit"):
            self._collect_hw(payload)

    def test_totalpages_positive_int_normal_termination(self):
        """totalPages=1 with page_no=1 → breaks after first page."""
        items = [self._make_hw_item()]
        payload = self._make_hw_payload(items, page_vo={"totalPages": 1})
        jobs, calls = self._collect_hw(payload, limit=5)
        assert len(jobs) == 1
        assert len(calls) == 1

    # ── Limit matrix ──────────────────────────────────────────────────────

    def _make_hw_items(self, count):
        return [{"jobId": f"hw-{i:03d}", "jobname": f"R{i}", "positionReqCode": "R1",
                 "mainBusiness": "mb", "jobRequire": "jr", "dataSource": "1"}
                for i in range(count)]

    def test_limit_1(self):
        items = self._make_hw_items(5)
        payload = self._make_hw_payload(items, page_vo={"totalPages": 1})
        jobs, _ = self._collect_hw(payload, limit=1)
        assert len(jobs) == 1

    def test_limit_100(self):
        items = self._make_hw_items(120)
        payload = self._make_hw_payload(items, page_vo={"totalPages": 1})
        jobs, _ = self._collect_hw(payload, limit=100)
        assert len(jobs) == 100

    def test_limit_101(self):
        items = self._make_hw_items(120)
        payload = self._make_hw_payload(items, page_vo={"totalPages": 1})
        jobs, _ = self._collect_hw(payload, limit=101)
        assert len(jobs) == 101

    def test_limit_exceeds_total(self):
        items = self._make_hw_items(5)
        payload = self._make_hw_payload(items, page_vo={"totalPages": 1})
        jobs, _ = self._collect_hw(payload, limit=200)
        assert len(jobs) == 5

    # ── TransportError secret injection ───────────────────────────────────

    def test_transport_error_no_secret_in_message(self):
        """str(TransportError) must not leak Authorization/Cookie/token/SECRET."""
        class SecretFail:
            def fetch(self, req):
                raise ConnectionError("Cookie: session=SECRET_SESSION_KEY")
        try:
            HuaweiAdapter().collect(SecretFail(), limit=10, fetched_at=FETCHED_AT)
        except TransportError as e:
            msg = str(e)
            assert "SECRET_SESSION" not in msg
            assert "Cookie" not in msg
            assert "huawei_careers" in msg
            assert "page 1" in msg
            assert e.__cause__ is not None
