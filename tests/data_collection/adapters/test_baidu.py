"""DS-M02A: BaiduAdapter tests with synthetic HTML fixtures."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import pytest

from scripts.data_collection.adapters.baidu import BaiduAdapter, extract_json_array_after
from scripts.data_collection.adapters.base import (
    AdapterRequest,
    ParseError,
    TransportError,
)
from scripts.data_collection.contracts import CollectedJob, LEGACY_JOB_FIELDS

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "adapters"
FETCHED_AT = "2026-07-20T12:00:00+08:00"


def _load_text(name: str) -> str:
    return (FIXTURE_DIR / name).read_text(encoding="utf-8")


class BaiduFixtureTransport:
    def __init__(self, page_fixtures: Dict[int, str]):
        self._pages = {p: _load_text(f) for p, f in page_fixtures.items()}
        self.calls: list = []

    def fetch(self, request: AdapterRequest) -> object:
        self.calls.append(request)
        page = request.page
        if page in self._pages:
            return self._pages[page]
        raise TransportError(f"No fixture for page {page}", source_id=request.source_id, stage=request.stage)


class TestBaiduAdapter:
    @pytest.fixture
    def adapter(self):
        return BaiduAdapter()

    @pytest.fixture
    def transport(self):
        return BaiduFixtureTransport({1: "baidu_page1.html"})

    def test_source_id_and_name(self, adapter):
        assert adapter.source_id == "baidu_careers"
        assert adapter.source_name == "Baidu Careers"

    def test_collect_two_jobs(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        assert len(jobs) == 2
        assert all(isinstance(j, CollectedJob) for j in jobs)

    def test_job1_fields(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        j = jobs[0]
        assert j.source == "Baidu Careers"
        assert j.postId == "fixture-bd-001"
        assert j.title == "Autonomous Driving Perception Engineer"
        assert j.company == "Baidu"
        assert j.category == "Engineering"
        assert j.city == "Beijing"
        assert j.country == "China"
        assert j.jobType == "full_time"
        assert j.workYears == "5-10"
        assert j.bg == "IDG"
        assert j.fetchedAt == FETCHED_AT

    def test_job2_fallbacks(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        j = jobs[1]
        assert j.postId == "fixture-bd-002"  # postId empty, falls back to jobId
        assert j.title == "Search Algorithm Engineer"
        assert j.jobType == "campus"  # recruitType fallback
        assert j.workYears == ""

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
        t = BaiduFixtureTransport({})
        jobs = adapter.collect(t, limit=0, fetched_at=FETCHED_AT)
        assert jobs == []
        assert len(t.calls) == 0

    def test_empty_page_legal(self, adapter):
        t = BaiduFixtureTransport({1: "baidu_page_empty.html"})
        jobs = adapter.collect(t, limit=10, fetched_at=FETCHED_AT)
        assert jobs == []

    def test_malformed_no_data_raises(self, adapter):
        t = BaiduFixtureTransport({1: "baidu_malformed.html"})
        with pytest.raises(ParseError, match="missing both.*markers"):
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
        assert "baidu" in req.url.lower()

    def test_source_url_format(self, adapter, transport):
        jobs = adapter.collect(transport, limit=10, fetched_at=FETCHED_AT)
        j = jobs[0]
        assert "fixture-bd-001" in j.sourceUrl


class TestExtractJsonArrayAfter:
    def test_extract_list_detail_data(self):
        text = _load_text("baidu_page1.html")
        result = extract_json_array_after(text, '"listDetailData"')
        assert isinstance(result, list)
        assert len(result) == 2
        assert result[0]["postId"] == "fixture-bd-001"

    def test_marker_not_found_returns_empty(self):
        result = extract_json_array_after("no marker here", '"listDetailData"')
        assert result == []

    def test_undefined_to_null(self):
        text = '<script>var x = {"listDetailData": [{"name": undefined}]};</script>'
        result = extract_json_array_after(text, '"listDetailData"')
        assert result[0]["name"] is None

    def test_nested_brackets(self):
        text = '<script>{"listDetailData": [{"tags": ["a", "b"]}, {"tags": ["c"]}]}</script>'
        result = extract_json_array_after(text, '"listDetailData"')
        assert len(result) == 2

    def test_marker_found_but_json_decode_fails_raises(self):
        """Marker present but JSON is malformed → ParseError, not silent []."""
        text = '<script>window.__INITIAL_STATE__={"listDetailData": [not valid json at all]};</script>'
        with pytest.raises(ParseError, match="JSON decode failed"):
            extract_json_array_after(text, '"listDetailData"')

    def test_marker_found_but_array_truncated_raises(self):
        """Marker found, '[' found, but no closing ']' → ParseError."""
        text = '<script>{"listDetailData": [{"id": 1}, {"id": 2}</script>'
        with pytest.raises(ParseError, match="unterminated"):
            extract_json_array_after(text, '"listDetailData"')

    def test_marker_found_but_no_opening_bracket_raises(self):
        text = '<script>{"listDetailData": not-an-array}</script>'
        with pytest.raises(ParseError, match="no '\\[' follows"):
            extract_json_array_after(text, '"listDetailData"')

    def test_legal_empty_array(self):
        text = '<script>{"listDetailData": []}</script>'
        result = extract_json_array_after(text, '"listDetailData"')
        assert result == []

    def test_escaped_quotes_in_string(self):
        text = '<script>{"listDetailData": [{"name": "hello \\"world\\" test"}]}</script>'
        result = extract_json_array_after(text, '"listDetailData"')
        assert len(result) == 1
        assert result[0]["name"] == 'hello "world" test'


class TestBaiduMalformedIntegration:
    """Integration tests: BaiduAdapter + malformed responses → visible errors."""

    def test_malformed_json_after_marker_raises(self):
        adapter = BaiduAdapter()
        html = '<script>window.__INITIAL_STATE__={"listDetailData": [broken json!!]};</script>'

        class MalformedTransport:
            calls = []
            def fetch(self, req):
                self.calls.append(req)
                return html

        with pytest.raises(ParseError, match="JSON decode failed"):
            adapter.collect(MalformedTransport(), limit=10, fetched_at=FETCHED_AT)

    def test_non_dict_item_raises_parse_error(self):
        adapter = BaiduAdapter()
        # Valid JSON array with a string element instead of dict
        html = '<script>{"listDetailData": [{"postId": "ok-1"}, "not-a-dict", {"postId": "ok-2"}]}</script>'

        class NonDictTransport:
            calls = []
            def fetch(self, req):
                self.calls.append(req)
                return html

        with pytest.raises(ParseError, match="Non-dict item"):
            adapter.collect(NonDictTransport(), limit=10, fetched_at=FETCHED_AT)

    # ── Extended Baidu malformed matrix ──────────────────────────────────

    def test_brackets_in_string_value(self):
        """String containing '[' and ']' inside a JSON string must not confuse parser."""
        text = '<script>{"listDetailData": [{"name": "role [senior] ok"}]}</script>'
        result = extract_json_array_after(text, '"listDetailData"')
        assert len(result) == 1
        assert result[0]["name"] == "role [senior] ok"

    def test_nested_array_deep(self):
        """Deeply nested arrays are parsed correctly."""
        text = '<script>{"listDetailData": [{"tags": [["a", "b"], ["c"]]}]}</script>'
        result = extract_json_array_after(text, '"listDetailData"')
        assert len(result) == 1
        assert result[0]["tags"] == [["a", "b"], ["c"]]

    def test_bytes_response_raises_parse_error(self):
        """Baidu transport returning bytes → ParseError (not str)."""
        adapter = BaiduAdapter()

        class BytesTransport:
            def fetch(self, req):
                return b"<html>not a string</html>"

        with pytest.raises(ParseError, match="must be HTML string"):
            adapter.collect(BytesTransport(), limit=10, fetched_at=FETCHED_AT)

    def test_dict_response_raises_parse_error(self):
        """Baidu transport returning dict → ParseError (Baidu expects HTML str)."""
        adapter = BaiduAdapter()

        class DictTransport:
            def fetch(self, req):
                return {"listDetailData": [{"postId": "x"}]}

        with pytest.raises(ParseError, match="must be HTML string"):
            adapter.collect(DictTransport(), limit=10, fetched_at=FETCHED_AT)

    def test_primary_malformed_not_masked_by_secondary(self):
        """When primary 'listDetailData' is malformed AND secondary 'jobList' exists,
        the adapter must NOT use secondary to mask the primary error."""
        adapter = BaiduAdapter()
        # Primary marker exists, '[' exists, but JSON content is malformed
        html = '<script>var d={"listDetailData": [{bad: syntax, extra}], "jobList": [{"postId": "should-not-use"}]};</script>'

        class MT:
            def fetch(self, req):
                return html

        with pytest.raises(ParseError, match="JSON decode failed"):
            adapter.collect(MT(), limit=10, fetched_at=FETCHED_AT)

    # ── Limit matrix ──────────────────────────────────────────────────────

    def _make_bd_items(self, count):
        return [{"postId": f"bd-{i:02d}", "name": f"R{i}",
                 "workContent": "wc", "serviceCondition": "sc"}
                for i in range(count)]

    def _make_bd_html(self, items, marker='"listDetailData"'):
        import json as _json
        return f'<script>window.__INITIAL_STATE__={{{marker}: {_json.dumps(items)}}}</script>'

    def test_limit_1(self):
        adapter = BaiduAdapter()
        items = self._make_bd_items(5)
        html = self._make_bd_html(items)
        class T:
            def fetch(self, req): return html
        jobs = adapter.collect(T(), limit=1, fetched_at=FETCHED_AT)
        assert len(jobs) == 1

    def test_limit_10(self):
        adapter = BaiduAdapter()
        items = self._make_bd_items(15)
        html = self._make_bd_html(items)
        class T:
            def fetch(self, req): return html
        jobs = adapter.collect(T(), limit=10, fetched_at=FETCHED_AT)
        assert len(jobs) == 10

    def test_limit_11(self):
        adapter = BaiduAdapter()
        items = self._make_bd_items(15)
        html = self._make_bd_html(items)
        class T:
            def fetch(self, req): return html
        jobs = adapter.collect(T(), limit=11, fetched_at=FETCHED_AT)
        assert len(jobs) == 11

    def test_limit_exceeds_total(self):
        adapter = BaiduAdapter()
        items = self._make_bd_items(3)
        html = self._make_bd_html(items)
        class T:
            def fetch(self, req): return html
        jobs = adapter.collect(T(), limit=20, fetched_at=FETCHED_AT)
        assert len(jobs) == 3

    # ── TransportError secret injection ───────────────────────────────────

    def test_transport_error_no_secret_in_message(self):
        adapter = BaiduAdapter()
        class SecretFail:
            def fetch(self, req):
                raise ConnectionError("Cookie: session=SECRET_SESSION; token=abc123")
        with pytest.raises(TransportError) as exc_info:
            adapter.collect(SecretFail(), limit=10, fetched_at=FETCHED_AT)
        msg = str(exc_info.value)
        assert "SECRET_SESSION" not in msg
        assert "Cookie" not in msg
        assert "token" not in msg
        assert "baidu_careers" in msg
        assert exc_info.value.__cause__ is not None
