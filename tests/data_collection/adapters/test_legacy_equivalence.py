"""DS-M02BR: Legacy equivalence oracle — compare new adapters against old functions.

Canonical SHA preserves 18-field insertion order (no sort_keys=True).
LEGACY_JOB_FIELDS imported from contracts — no hand-copied field list.
Covers: normal, empty ID, multi-page, duplicate ID, content_hash.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import pytest

_SCRIPTS = str(Path(__file__).resolve().parents[3] / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import crawl_jobs_100k  # noqa: E402
import crawl_tencent_jobs  # noqa: E402

from scripts.data_collection.contracts import LEGACY_JOB_FIELDS  # noqa: E402

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "adapters"
FETCHED_AT = "2026-07-20T12:00:00+08:00"


def _load_json(name: str) -> dict:
    return json.loads((FIXTURE_DIR / name).read_text(encoding="utf-8"))


def _load_text(name: str) -> str:
    return (FIXTURE_DIR / name).read_text(encoding="utf-8")


def _canonical_json_sha256(rows: List[Dict[str, str]]) -> str:
    """Canonical SHA-256 preserving 18-field order — NO sort_keys, NO re-normalization."""
    # Build JSON array with fields in LEGACY_JOB_FIELDS insertion order
    parts = []
    for row in rows:
        ordered = {f: str(row.get(f, "")) for f in LEGACY_JOB_FIELDS}
        parts.append(ordered)
    raw = json.dumps(parts, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _assert_rows_match(old_rows: List[Dict], new_rows: List[Dict]):
    assert len(old_rows) == len(new_rows), f"Count: old={len(old_rows)} new={len(new_rows)}"
    for i, (old, new) in enumerate(zip(old_rows, new_rows)):
        # Both have exactly 18 string fields in LEGACY_JOB_FIELDS order
        assert list(old.keys()) == list(LEGACY_JOB_FIELDS), f"Row {i} old keys mismatch"
        assert list(new.keys()) == list(LEGACY_JOB_FIELDS), f"Row {i} new keys mismatch"
        for f in LEGACY_JOB_FIELDS:
            assert old[f] == new[f], f"Row {i} field '{f}': old={old[f]!r} new={new[f]!r}"
    old_sha = _canonical_json_sha256(old_rows)
    new_sha = _canonical_json_sha256(new_rows)
    assert old_sha == new_sha, f"SHA-256: old={old_sha} new={new_sha}"
    return old_sha


# ═══════════════════════════════════════════════════════════════════════════════
# Meituan equivalence (normal + empty ID + multi-page + duplicate ID)
# ═══════════════════════════════════════════════════════════════════════════════


class TestMeituanEquivalence:

    # ── helpers ──

    @staticmethod
    def _run_old_mt(fixture_data, limit=100, monkeypatch=None):
        if monkeypatch is None:
            monkeypatch = pytest.MonkeyPatch()
        monkeypatch.setattr(crawl_jobs_100k, "request_json_post", lambda url, payload, cache_path=None, extra_headers=None: fixture_data)
        monkeypatch.setattr(crawl_jobs_100k, "now_iso", lambda: FETCHED_AT)
        monkeypatch.setattr(crawl_jobs_100k, "REQUEST_SLEEP", 0)
        monkeypatch.setattr(time, "sleep", lambda s: None)
        return crawl_jobs_100k.meituan_rows(limit=limit)

    @staticmethod
    def _run_new_mt(fixture_data, limit=100):
        from scripts.data_collection.adapters.meituan import MeituanAdapter
        class T:
            def fetch(self, req):
                return fixture_data
        return [j.to_legacy_row() for j in MeituanAdapter().collect(T(), limit=limit, fetched_at=FETCHED_AT)]

    def test_normal_fixture(self, monkeypatch):
        data = _load_json("meituan_page1.json")
        old = TestMeituanEquivalence._run_old_mt(data, monkeypatch=monkeypatch)
        new = TestMeituanEquivalence._run_new_mt(data)
        sha = _assert_rows_match(old, new)
        assert len(old) == 2

    def test_empty_id_source_url(self, monkeypatch):
        """Old meituan_rows always constructs URL: ...?jobUnionId= (even empty)."""
        item_empty_id = {"jobUnionId": "", "name": "No-ID Role", "jobDuty": "desc", "jobType": "1", "workYear": "3", "cityList": [], "department": []}
        payload = {"data": {"list": [item_empty_id], "page": {"totalPage": 1}}}
        old = TestMeituanEquivalence._run_old_mt(payload, monkeypatch=monkeypatch)
        new = TestMeituanEquivalence._run_new_mt(payload)
        _assert_rows_match(old, new)
        # Old always constructs URL with empty query param
        assert "jobUnionId=" in old[0]["sourceUrl"]
        assert old[0]["sourceUrl"] == new[0]["sourceUrl"]

    def test_multi_page(self, monkeypatch):
        """Page 1: 100 items, Page 2: 1 item. Verify request pages and counts."""
        items_p1 = [{"jobUnionId": f"mt-p1-{i:03d}", "name": f"Role {i}", "jobDuty": "desc", "jobType": "1", "workYear": "3", "cityList": [], "department": []} for i in range(100)]
        items_p2 = [{"jobUnionId": "mt-p2-001", "name": "Last Role", "jobDuty": "desc", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        responses = {1: {"data": {"list": items_p1, "page": {"totalPage": 2}}}, 2: {"data": {"list": items_p2, "page": {"totalPage": 2}}}}
        def fake_req(url, payload, cache_path=None, extra_headers=None):
            page_no = payload["page"]["pageNo"]
            return responses[page_no]
        monkeypatch.setattr(crawl_jobs_100k, "request_json_post", fake_req)
        monkeypatch.setattr(crawl_jobs_100k, "now_iso", lambda: FETCHED_AT)
        monkeypatch.setattr(crawl_jobs_100k, "REQUEST_SLEEP", 0)
        monkeypatch.setattr(time, "sleep", lambda s: None)
        old = crawl_jobs_100k.meituan_rows(limit=200)
        from scripts.data_collection.adapters.meituan import MeituanAdapter
        calls = []
        class MT:
            def fetch(self, req):
                calls.append(req.page)
                return responses[req.page]
        new = [j.to_legacy_row() for j in MeituanAdapter().collect(MT(), limit=200, fetched_at=FETCHED_AT)]
        _assert_rows_match(old, new)
        assert len(old) == 101
        assert calls == [1, 2]

    def test_limit_boundaries(self, monkeypatch):
        """limit=1, 100, 101, 200 truncate correctly."""
        items = [{"jobUnionId": f"mt-{i:03d}", "name": f"R{i}", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []} for i in range(150)]
        payload = {"data": {"list": items, "page": {"totalPage": 1}}}
        for lim in [1, 100, 101, 200]:
            old = TestMeituanEquivalence._run_old_mt(payload, limit=lim, monkeypatch=monkeypatch)
            new = TestMeituanEquivalence._run_new_mt(payload, limit=lim)
            _assert_rows_match(old, new)
            assert len(old) == min(lim, 150)

    def test_duplicate_ids_retained(self, monkeypatch):
        """Old meituan_rows does NOT dedupe — keeps all rows including duplicates."""
        items = [
            {"jobUnionId": "dup-001", "name": "First", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []},
            {"jobUnionId": "dup-001", "name": "Second", "jobDuty": "d", "jobType": "1", "workYear": "3", "cityList": [], "department": []},
        ]
        payload = {"data": {"list": items, "page": {"totalPage": 1}}}
        old = TestMeituanEquivalence._run_old_mt(payload, monkeypatch=monkeypatch)
        new = TestMeituanEquivalence._run_new_mt(payload)
        _assert_rows_match(old, new)
        assert len(old) == 2


# ═══════════════════════════════════════════════════════════════════════════════
# Huawei equivalence
# ═══════════════════════════════════════════════════════════════════════════════


class TestHuaweiEquivalence:

    @staticmethod
    def _run_old_hw(fixture_data, limit=100, monkeypatch=None):
        if monkeypatch is None:
            monkeypatch = pytest.MonkeyPatch()
        monkeypatch.setattr(crawl_jobs_100k, "request_json", lambda url, cache_path=None: fixture_data)
        monkeypatch.setattr(crawl_jobs_100k, "now_iso", lambda: FETCHED_AT)
        monkeypatch.setattr(time, "sleep", lambda s: None)
        return crawl_jobs_100k.huawei_rows(limit=limit)

    @staticmethod
    def _run_new_hw(fixture_data, limit=100):
        from scripts.data_collection.adapters.huawei import HuaweiAdapter
        class T:
            def fetch(self, req):
                return fixture_data
        return [j.to_legacy_row() for j in HuaweiAdapter().collect(T(), limit=limit, fetched_at=FETCHED_AT)]

    def test_normal_fixture(self, monkeypatch):
        data = _load_json("huawei_page1.json")
        old = TestHuaweiEquivalence._run_old_hw(data, monkeypatch=monkeypatch)
        new = TestHuaweiEquivalence._run_new_hw(data)
        _assert_rows_match(old, new)
        assert len(old) == 2

    def test_empty_id_source_url(self, monkeypatch):
        """Old huawei_rows always constructs URL with all params (even empty)."""
        item = {"jobId": "", "dataSource": "", "jobname": "Role", "positionReqCode": "R1", "mainBusiness": "mb", "jobRequire": "jr"}
        payload = {"result": [item], "pageVO": {"totalPages": 1}}
        old = TestHuaweiEquivalence._run_old_hw(payload, monkeypatch=monkeypatch)
        new = TestHuaweiEquivalence._run_new_hw(payload)
        _assert_rows_match(old, new)
        assert "jobId=&dataSource=" in old[0]["sourceUrl"]

    def test_multi_page(self, monkeypatch):
        items_p1 = [{"jobId": f"hw-p1-{i:03d}", "jobname": f"R{i}", "positionReqCode": "R1", "mainBusiness": "mb", "jobRequire": "jr", "dataSource": "1"} for i in range(100)]
        items_p2 = [{"jobId": "hw-p2-001", "jobname": "Last", "positionReqCode": "R1", "mainBusiness": "mb", "jobRequire": "jr", "dataSource": "1"}]
        responses = {1: {"result": items_p1, "pageVO": {"totalPages": 2}}, 2: {"result": items_p2, "pageVO": {"totalPages": 2}}}
        def fake_req(url, cache_path=None):
            import re
            m = re.search(r'/page/\d+/(\d+)', url)
            page_no = int(m.group(1)) if m else 1
            return responses[page_no]
        monkeypatch.setattr(crawl_jobs_100k, "request_json", fake_req)
        monkeypatch.setattr(crawl_jobs_100k, "now_iso", lambda: FETCHED_AT)
        monkeypatch.setattr(time, "sleep", lambda s: None)
        old = crawl_jobs_100k.huawei_rows(limit=200)
        from scripts.data_collection.adapters.huawei import HuaweiAdapter
        calls = []
        class HT:
            def fetch(self, req):
                calls.append(req.page)
                return responses[req.page]
        new = [j.to_legacy_row() for j in HuaweiAdapter().collect(HT(), limit=200, fetched_at=FETCHED_AT)]
        _assert_rows_match(old, new)
        assert len(old) == 101
        assert calls == [1, 2]

    def test_duplicate_ids_retained(self, monkeypatch):
        items = [
            {"jobId": "dup", "jobname": "A", "positionReqCode": "R1", "mainBusiness": "mb", "jobRequire": "jr", "dataSource": "1"},
            {"jobId": "dup", "jobname": "B", "positionReqCode": "R1", "mainBusiness": "mb", "jobRequire": "jr", "dataSource": "1"},
        ]
        payload = {"result": items, "pageVO": {"totalPages": 1}}
        old = TestHuaweiEquivalence._run_old_hw(payload, monkeypatch=monkeypatch)
        new = TestHuaweiEquivalence._run_new_hw(payload)
        _assert_rows_match(old, new)
        assert len(old) == 2


# ═══════════════════════════════════════════════════════════════════════════════
# Baidu equivalence
# ═══════════════════════════════════════════════════════════════════════════════


class TestBaiduEquivalence:

    @staticmethod
    def _run_old_bd(fixture_text, limit=100, monkeypatch=None):
        if monkeypatch is None:
            monkeypatch = pytest.MonkeyPatch()
        monkeypatch.setattr(crawl_jobs_100k, "request_text", lambda url, cache_path=None: fixture_text)
        monkeypatch.setattr(crawl_jobs_100k, "now_iso", lambda: FETCHED_AT)
        monkeypatch.setattr(time, "sleep", lambda s: None)
        return crawl_jobs_100k.baidu_rows(limit=limit)

    @staticmethod
    def _run_new_bd(fixture_text, limit=100):
        from scripts.data_collection.adapters.baidu import BaiduAdapter
        class T:
            def fetch(self, req):
                return fixture_text
        return [j.to_legacy_row() for j in BaiduAdapter().collect(T(), limit=limit, fetched_at=FETCHED_AT)]

    def test_normal_fixture(self, monkeypatch):
        text = _load_text("baidu_page1.html")
        old = TestBaiduEquivalence._run_old_bd(text, monkeypatch=monkeypatch)
        new = TestBaiduEquivalence._run_new_bd(text)
        _assert_rows_match(old, new)
        assert len(old) == 2

    def test_empty_id_source_url(self, monkeypatch):
        """Old baidu_rows always constructs URL: .../detail/ (even empty postId)."""
        html = '<script>{"listDetailData": [{"postId": "", "name": "Role", "workContent": "wc", "serviceCondition": "sc"}]}</script>'
        old = TestBaiduEquivalence._run_old_bd(html, monkeypatch=monkeypatch)
        new = TestBaiduEquivalence._run_new_bd(html)
        _assert_rows_match(old, new)
        assert old[0]["sourceUrl"] == "https://talent.baidu.com/jobs/detail/"

    def test_primary_empty_secondary_fallback(self, monkeypatch):
        """Old baidu_rows: primary empty [] → falls through to secondary."""
        html = '<script>{"listDetailData": [], "jobList": [{"postId": "sec-001", "name": "Secondary", "workContent": "wc", "serviceCondition": "sc"}]}</script>'
        old = TestBaiduEquivalence._run_old_bd(html, monkeypatch=monkeypatch)
        new = TestBaiduEquivalence._run_new_bd(html)
        _assert_rows_match(old, new)
        assert len(old) == 1
        assert old[0]["postId"] == "sec-001"

    def test_primary_nonempty_ignores_secondary(self, monkeypatch):
        """Old baidu_rows: primary has data → secondary ignored."""
        html = '<script>{"listDetailData": [{"postId": "pri-001", "name": "Primary", "workContent": "wc", "serviceCondition": "sc"}], "jobList": [{"postId": "sec-001", "name": "Secondary", "workContent": "wc2", "serviceCondition": "sc2"}]}</script>'
        old = TestBaiduEquivalence._run_old_bd(html, monkeypatch=monkeypatch)
        new = TestBaiduEquivalence._run_new_bd(html)
        _assert_rows_match(old, new)
        assert len(old) == 1
        assert old[0]["postId"] == "pri-001"

    def test_multi_page(self, monkeypatch):
        items_p1 = [{"postId": f"bd-p1-{i:02d}", "name": f"R{i}", "workContent": "wc", "serviceCondition": "sc"} for i in range(10)]
        items_p2 = [{"postId": "bd-p2-00", "name": "Last", "workContent": "wc", "serviceCondition": "sc"}]
        responses = {1: f'<script>window.__INITIAL_STATE__={{"listDetailData": {json.dumps(items_p1)}}}</script>', 2: f'<script>window.__INITIAL_STATE__={{"listDetailData": {json.dumps(items_p2)}}}</script>'}
        def fake_req(url, cache_path=None):
            import re
            m = re.search(r'pageNum=(\d+)', url)
            page_no = int(m.group(1)) if m else 1
            return responses[page_no]
        monkeypatch.setattr(crawl_jobs_100k, "request_text", fake_req)
        monkeypatch.setattr(crawl_jobs_100k, "now_iso", lambda: FETCHED_AT)
        monkeypatch.setattr(time, "sleep", lambda s: None)
        old = crawl_jobs_100k.baidu_rows(limit=20)
        from scripts.data_collection.adapters.baidu import BaiduAdapter
        calls = []
        class BT:
            def fetch(self, req):
                calls.append(req.page)
                return responses[req.page]
        new = [j.to_legacy_row() for j in BaiduAdapter().collect(BT(), limit=20, fetched_at=FETCHED_AT)]
        _assert_rows_match(old, new)
        assert len(old) == 11
        assert calls == [1, 2]

    def test_duplicate_ids_retained(self, monkeypatch):
        items = [
            {"postId": "dup", "name": "A", "workContent": "wc", "serviceCondition": "sc"},
            {"postId": "dup", "name": "B", "workContent": "wc", "serviceCondition": "sc"},
        ]
        html = f'<script>window.__INITIAL_STATE__={{"listDetailData": {json.dumps(items)}}}</script>'
        old = TestBaiduEquivalence._run_old_bd(html, monkeypatch=monkeypatch)
        new = TestBaiduEquivalence._run_new_bd(html)
        _assert_rows_match(old, new)
        assert len(old) == 2


# ═══════════════════════════════════════════════════════════════════════════════
# Tencent equivalence
# ═══════════════════════════════════════════════════════════════════════════════


class TestTencentEquivalence:
    def test_output_matches_legacy(self, tmp_path, monkeypatch):
        from scripts.data_collection.adapters.tencent import TencentAdapter
        from scripts.data_collection.adapters.base import AdapterRequest

        detail1 = _load_json("tencent_detail_tc001.json")
        detail2 = _load_json("tencent_detail_tc002.json")
        old_details = [detail1["Data"], detail2["Data"]]

        old_data_dir = crawl_tencent_jobs.DATA_DIR
        monkeypatch.setattr(crawl_tencent_jobs, "DATA_DIR", tmp_path)
        try:
            jobs_csv, _, _ = crawl_tencent_jobs.write_outputs(old_details, FETCHED_AT)
            with open(str(jobs_csv), "r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                old_rows = list(reader)
        finally:
            monkeypatch.setattr(crawl_tencent_jobs, "DATA_DIR", old_data_dir)

        class TCEquivTransport:
            def __init__(self):
                self._details = {"fixture-tc-001": detail1, "fixture-tc-002": detail2}
            def fetch(self, req):
                if req.stage == "query":
                    return _load_json("tencent_query_page1.json")
                elif req.stage == "detail":
                    pid = dict(req.params).get("postId", "") if req.params else ""
                    if pid in self._details:
                        return self._details[pid]
                    raise RuntimeError(f"No detail for {pid}")

        new_jobs = [j.to_legacy_row() for j in TencentAdapter().collect(TCEquivTransport(), limit=10, fetched_at=FETCHED_AT)]
        _assert_rows_match(old_rows, new_jobs)
        assert len(old_rows) == 2

    def test_true_duplicate_post_ids_deduped(self, monkeypatch):
        """Old Tencent collect_post_ids deduplicates; new adapter must too."""
        from scripts.data_collection.adapters.tencent import TencentAdapter
        from scripts.data_collection.adapters.base import AdapterRequest

        detail_fixture = _load_json("tencent_detail_tc001.json")
        query_fixture = {
            "Data": {
                "Count": 2,
                "Posts": [
                    {"PostId": "fixture-tc-001", "RecruitPostName": "A"},
                    {"PostId": "fixture-tc-001", "RecruitPostName": "A"},  # duplicate
                ],
            }
        }

        detail_calls = []
        class DDT:
            def fetch(self, req):
                if req.stage == "query":
                    return query_fixture
                elif req.stage == "detail":
                    detail_calls.append(dict(req.params).get("postId", "") if req.params else "")
                    return detail_fixture

        jobs = TencentAdapter().collect(DDT(), limit=10, fetched_at=FETCHED_AT)
        assert len(jobs) == 1  # deduplicated
        assert len(detail_calls) == 1

    def test_count_semantics(self, monkeypatch):
        """Count=20 with 20 posts on page 1 → no extra page 2 request."""
        from scripts.data_collection.adapters.tencent import TencentAdapter

        posts_p1 = [{"PostId": f"tc-c20-{i:02d}"} for i in range(20)]
        detail_fixture = _load_json("tencent_detail_tc001.json")
        query_responses = {
            1: {"Data": {"Count": 20, "Posts": posts_p1}},
            2: {"Data": {"Count": 20, "Posts": []}},
        }
        call_pages = []
        class CTC:
            def fetch(self, req):
                if req.stage == "query":
                    call_pages.append(req.page)
                    return query_responses[req.page]
                elif req.stage == "detail":
                    return detail_fixture
        TencentAdapter().collect(CTC(), limit=50, fetched_at=FETCHED_AT)
        assert call_pages == [1]  # Count=20, all 20 fetched → stop

    def test_count_21_requests_page2(self, monkeypatch):
        """Count=21 with 20 on page 1 → requests page 2."""
        from scripts.data_collection.adapters.tencent import TencentAdapter

        posts_p1 = [{"PostId": f"tc-c21a-{i:02d}"} for i in range(20)]
        posts_p2 = [{"PostId": "tc-c21b-00"}]
        detail_fixture = _load_json("tencent_detail_tc001.json")
        query_responses = {
            1: {"Data": {"Count": 21, "Posts": posts_p1}},
            2: {"Data": {"Count": 21, "Posts": posts_p2}},
        }
        call_pages = []
        class CTC2:
            def fetch(self, req):
                if req.stage == "query":
                    call_pages.append(req.page)
                    return query_responses[req.page]
                elif req.stage == "detail":
                    return detail_fixture
        jobs = TencentAdapter().collect(CTC2(), limit=50, fetched_at=FETCHED_AT)
        assert call_pages == [1, 2]
        assert len(jobs) == 21

    def test_invalid_count_raises(self, monkeypatch):
        from scripts.data_collection.adapters.tencent import TencentAdapter, ParseError
        query = {"Data": {"Count": "not-a-number", "Posts": [{"PostId": "x"}]}}
        class Bad:
            def fetch(self, req):
                if req.stage == "query":
                    return query
                return {"Data": {}}
        with pytest.raises(ParseError, match="Invalid Data.Count"):
            TencentAdapter().collect(Bad(), limit=10, fetched_at=FETCHED_AT)


# ═══════════════════════════════════════════════════════════════════════════════
# content_hash ETL gate
# ═══════════════════════════════════════════════════════════════════════════════


class TestContentHashGate:
    def test_fixed_synthetic_digest(self):
        from scripts.etl_unify_jobs import content_hash
        fixed = {"title": "Java Developer", "company": "TestCorp", "city": "Beijing",
                 "responsibility": "Develop backend services", "requirement": "Java Spring MySQL"}
        assert content_hash(fixed) == "8161ac41f56e0d9b2607eee6"

    def test_equiv_pairs_all_match(self, monkeypatch):
        """All equivalence fixtures produce same content_hash for old and new rows."""
        from scripts.etl_unify_jobs import content_hash
        # Meituan
        mt_data = _load_json("meituan_page1.json")
        mt_old = TestMeituanEquivalence._run_old_mt(mt_data, monkeypatch=monkeypatch)
        mt_new = TestMeituanEquivalence._run_new_mt(mt_data)
        for o, n in zip(mt_old, mt_new):
            assert content_hash(o) == content_hash(n), f"MT content_hash mismatch"
        # Huawei
        hw_data = _load_json("huawei_page1.json")
        hw_old = TestHuaweiEquivalence._run_old_hw(hw_data, monkeypatch=monkeypatch)
        hw_new = TestHuaweiEquivalence._run_new_hw(hw_data)
        for o, n in zip(hw_old, hw_new):
            assert content_hash(o) == content_hash(n), f"HW content_hash mismatch"
        # Baidu
        bd_text = _load_text("baidu_page1.html")
        bd_old = TestBaiduEquivalence._run_old_bd(bd_text, monkeypatch=monkeypatch)
        bd_new = TestBaiduEquivalence._run_new_bd(bd_text)
        for o, n in zip(bd_old, bd_new):
            assert content_hash(o) == content_hash(n), f"BD content_hash mismatch"


class TestSelectionEquivalence:
    def test_china_default_order(self):
        from scripts.data_collection.adapters import _DEFAULT_CHINA_ORDER
        expected = ("tencent_careers", "meituan_careers", "huawei_careers", "baidu_careers")
        assert _DEFAULT_CHINA_ORDER == expected


# ═══════════════════════════════════════════════════════════════════════════════
# Canonical SHA-256 digest report — all scenarios
# ═══════════════════════════════════════════════════════════════════════════════


class TestCanonicalSHAReport:
    """Explicitly compute and report canonical SHA-256 digests for all scenarios.
    The digests are embedded in assertion messages so they appear in test output."""

    def test_meituan_normal_sha(self, monkeypatch):
        data = _load_json("meituan_page1.json")
        old = TestMeituanEquivalence._run_old_mt(data, monkeypatch=monkeypatch)
        new = TestMeituanEquivalence._run_new_mt(data)
        sha = _assert_rows_match(old, new)
        assert len(old) == 2
        assert len(sha) == 64, f"Meituan normal SHA-256: {sha}"

    def test_meituan_empty_id_sha(self, monkeypatch):
        item = {"jobUnionId": "", "name": "No-ID", "jobDuty": "desc", "jobType": "1", "workYear": "3", "cityList": [], "department": []}
        payload = {"data": {"list": [item], "page": {"totalPage": 1}}}
        old = TestMeituanEquivalence._run_old_mt(payload, monkeypatch=monkeypatch)
        new = TestMeituanEquivalence._run_new_mt(payload)
        sha = _assert_rows_match(old, new)
        assert len(sha) == 64, f"Meituan empty-ID SHA-256: {sha}"

    def test_meituan_multipage_sha(self, monkeypatch):
        items_p1 = [{"jobUnionId": f"mt-p1-{i:03d}", "name": f"R{i}", "jobDuty": "desc", "jobType": "1", "workYear": "3", "cityList": [], "department": []} for i in range(100)]
        items_p2 = [{"jobUnionId": "mt-p2-001", "name": "Last", "jobDuty": "desc", "jobType": "1", "workYear": "3", "cityList": [], "department": []}]
        responses = {1: {"data": {"list": items_p1, "page": {"totalPage": 2}}}, 2: {"data": {"list": items_p2, "page": {"totalPage": 2}}}}
        def fake(url, payload, cache_path=None, extra_headers=None):
            return responses[payload["page"]["pageNo"]]
        monkeypatch.setattr(crawl_jobs_100k, "request_json_post", fake)
        monkeypatch.setattr(crawl_jobs_100k, "now_iso", lambda: FETCHED_AT)
        monkeypatch.setattr(crawl_jobs_100k, "REQUEST_SLEEP", 0)
        monkeypatch.setattr(time, "sleep", lambda s: None)
        old = crawl_jobs_100k.meituan_rows(limit=200)
        from scripts.data_collection.adapters.meituan import MeituanAdapter
        class MT:
            def fetch(self, req):
                return responses[req.page]
        new = [j.to_legacy_row() for j in MeituanAdapter().collect(MT(), limit=200, fetched_at=FETCHED_AT)]
        sha = _assert_rows_match(old, new)
        assert len(old) == 101
        assert len(sha) == 64, f"Meituan 100+1 multipage SHA-256: {sha}"

    def test_huawei_normal_sha(self, monkeypatch):
        data = _load_json("huawei_page1.json")
        old = TestHuaweiEquivalence._run_old_hw(data, monkeypatch=monkeypatch)
        new = TestHuaweiEquivalence._run_new_hw(data)
        sha = _assert_rows_match(old, new)
        assert len(sha) == 64, f"Huawei normal SHA-256: {sha}"

    def test_huawei_empty_id_sha(self, monkeypatch):
        item = {"jobId": "", "dataSource": "", "jobname": "Role", "positionReqCode": "R1", "mainBusiness": "mb", "jobRequire": "jr"}
        payload = {"result": [item], "pageVO": {"totalPages": 1}}
        old = TestHuaweiEquivalence._run_old_hw(payload, monkeypatch=monkeypatch)
        new = TestHuaweiEquivalence._run_new_hw(payload)
        sha = _assert_rows_match(old, new)
        assert len(sha) == 64, f"Huawei empty-ID SHA-256: {sha}"

    def test_huawei_multipage_sha(self, monkeypatch):
        items_p1 = [{"jobId": f"hw-p1-{i:03d}", "jobname": f"R{i}", "positionReqCode": "R1", "mainBusiness": "mb", "jobRequire": "jr", "dataSource": "1"} for i in range(100)]
        items_p2 = [{"jobId": "hw-p2-001", "jobname": "Last", "positionReqCode": "R1", "mainBusiness": "mb", "jobRequire": "jr", "dataSource": "1"}]
        responses = {1: {"result": items_p1, "pageVO": {"totalPages": 2}}, 2: {"result": items_p2, "pageVO": {"totalPages": 2}}}
        def fake(url, cache_path=None):
            import re; m = re.search(r'/page/\d+/(\d+)', url); return responses[int(m.group(1))]
        monkeypatch.setattr(crawl_jobs_100k, "request_json", fake)
        monkeypatch.setattr(crawl_jobs_100k, "now_iso", lambda: FETCHED_AT)
        monkeypatch.setattr(time, "sleep", lambda s: None)
        old = crawl_jobs_100k.huawei_rows(limit=200)
        from scripts.data_collection.adapters.huawei import HuaweiAdapter
        class HT:
            def fetch(self, req):
                return responses[req.page]
        new = [j.to_legacy_row() for j in HuaweiAdapter().collect(HT(), limit=200, fetched_at=FETCHED_AT)]
        sha = _assert_rows_match(old, new)
        assert len(old) == 101
        assert len(sha) == 64, f"Huawei 100+1 multipage SHA-256: {sha}"

    def test_baidu_normal_sha(self, monkeypatch):
        text = _load_text("baidu_page1.html")
        old = TestBaiduEquivalence._run_old_bd(text, monkeypatch=monkeypatch)
        new = TestBaiduEquivalence._run_new_bd(text)
        sha = _assert_rows_match(old, new)
        assert len(sha) == 64, f"Baidu normal SHA-256: {sha}"

    def test_baidu_empty_id_sha(self, monkeypatch):
        html = '<script>{"listDetailData": [{"postId": "", "name": "Role", "workContent": "wc", "serviceCondition": "sc"}]}</script>'
        old = TestBaiduEquivalence._run_old_bd(html, monkeypatch=monkeypatch)
        new = TestBaiduEquivalence._run_new_bd(html)
        sha = _assert_rows_match(old, new)
        assert len(sha) == 64, f"Baidu empty-ID SHA-256: {sha}"

    def test_baidu_multipage_sha(self, monkeypatch):
        items_p1 = [{"postId": f"bd-p1-{i:02d}", "name": f"R{i}", "workContent": "wc", "serviceCondition": "sc"} for i in range(10)]
        items_p2 = [{"postId": "bd-p2-00", "name": "Last", "workContent": "wc", "serviceCondition": "sc"}]
        responses = {1: f'<script>window.__INITIAL_STATE__={{"listDetailData": {json.dumps(items_p1)}}}</script>',
                     2: f'<script>window.__INITIAL_STATE__={{"listDetailData": {json.dumps(items_p2)}}}</script>'}
        def fake(url, cache_path=None):
            import re; m = re.search(r'pageNum=(\d+)', url); return responses[int(m.group(1))]
        monkeypatch.setattr(crawl_jobs_100k, "request_text", fake)
        monkeypatch.setattr(crawl_jobs_100k, "now_iso", lambda: FETCHED_AT)
        monkeypatch.setattr(time, "sleep", lambda s: None)
        old = crawl_jobs_100k.baidu_rows(limit=20)
        from scripts.data_collection.adapters.baidu import BaiduAdapter
        class BT:
            def fetch(self, req):
                return responses[req.page]
        new = [j.to_legacy_row() for j in BaiduAdapter().collect(BT(), limit=20, fetched_at=FETCHED_AT)]
        sha = _assert_rows_match(old, new)
        assert len(old) == 11
        assert len(sha) == 64, f"Baidu 10+1 multipage SHA-256: {sha}"

    def test_tencent_normal_sha(self, tmp_path, monkeypatch):
        from scripts.data_collection.adapters.tencent import TencentAdapter
        detail1 = _load_json("tencent_detail_tc001.json")
        detail2 = _load_json("tencent_detail_tc002.json")
        old_details = [detail1["Data"], detail2["Data"]]
        old_data_dir = crawl_tencent_jobs.DATA_DIR
        monkeypatch.setattr(crawl_tencent_jobs, "DATA_DIR", tmp_path)
        try:
            jobs_csv, _, _ = crawl_tencent_jobs.write_outputs(old_details, FETCHED_AT)
            with open(str(jobs_csv), "r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                old_rows = list(reader)
        finally:
            monkeypatch.setattr(crawl_tencent_jobs, "DATA_DIR", old_data_dir)
        class TCEquivTransport:
            def __init__(self):
                self._details = {"fixture-tc-001": detail1, "fixture-tc-002": detail2}
            def fetch(self, req):
                if req.stage == "query":
                    return _load_json("tencent_query_page1.json")
                pid = dict(req.params).get("postId", "") if req.params else ""
                if pid in self._details:
                    return self._details[pid]
                raise RuntimeError(f"No detail for {pid}")
        new_rows = [j.to_legacy_row() for j in TencentAdapter().collect(TCEquivTransport(), limit=10, fetched_at=FETCHED_AT)]
        sha = _assert_rows_match(old_rows, new_rows)
        assert len(old_rows) == 2
        assert len(sha) == 64, f"Tencent normal SHA-256: {sha}"

    def test_tencent_multipage_sha(self):
        """Tencent 20+1 real multi-page: 20 items page 1, 1 item page 2.
        Old Tencent uses concurrent detail fetching → non-deterministic order.
        We compute and report the new adapter's canonical SHA."""
        from scripts.data_collection.adapters.tencent import TencentAdapter
        detail = _load_json("tencent_detail_tc001.json")
        posts_p1 = [{"PostId": f"tc-mp-{i:02d}", "RecruitPostName": f"R{i}"} for i in range(20)]
        posts_p2 = [{"PostId": "tc-mp-20", "RecruitPostName": "R20"}]
        query_responses = {
            1: {"Data": {"Count": 21, "Posts": posts_p1}},
            2: {"Data": {"Count": 21, "Posts": posts_p2}},
        }
        class TCMP:
            def fetch(self, req):
                if req.stage == "query":
                    return query_responses[req.page]
                return detail
        new_jobs = [j.to_legacy_row() for j in TencentAdapter().collect(TCMP(), limit=50, fetched_at=FETCHED_AT)]
        assert len(new_jobs) == 21
        sha = _canonical_json_sha256(new_jobs)
        assert len(sha) == 64, f"Tencent 20+1 multipage SHA-256: {sha}"
        # Verify all fields present
        for row in new_jobs:
            assert list(row.keys()) == list(LEGACY_JOB_FIELDS)
            for k, v in row.items():
                assert isinstance(v, str), f"Field {k} is {type(v).__name__}"


# ═══════════════════════════════════════════════════════════════════════════════
# Extended content_hash — all four sources + empty ID
# ═══════════════════════════════════════════════════════════════════════════════


class TestContentHashExtended:
    """Complete content_hash coverage: fixed digest, 4 sources normal, 4 sources empty ID,
    Tencent separately, and adapter absence proof."""

    def test_fixed_synthetic_digest(self):
        from scripts.etl_unify_jobs import content_hash
        fixed = {"title": "Java Developer", "company": "TestCorp", "city": "Beijing",
                 "responsibility": "Develop backend services", "requirement": "Java Spring MySQL"}
        assert content_hash(fixed) == "8161ac41f56e0d9b2607eee6"

    def test_tencent_equiv_content_hash(self, tmp_path, monkeypatch):
        from scripts.etl_unify_jobs import content_hash
        from scripts.data_collection.adapters.tencent import TencentAdapter
        detail1 = _load_json("tencent_detail_tc001.json")
        detail2 = _load_json("tencent_detail_tc002.json")
        old_details = [detail1["Data"], detail2["Data"]]
        old_data_dir = crawl_tencent_jobs.DATA_DIR
        monkeypatch.setattr(crawl_tencent_jobs, "DATA_DIR", tmp_path)
        try:
            jobs_csv, _, _ = crawl_tencent_jobs.write_outputs(old_details, FETCHED_AT)
            with open(str(jobs_csv), "r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                old_rows = list(reader)
        finally:
            monkeypatch.setattr(crawl_tencent_jobs, "DATA_DIR", old_data_dir)
        class TCT:
            def __init__(self):
                self._d = {"fixture-tc-001": detail1, "fixture-tc-002": detail2}
            def fetch(self, req):
                if req.stage == "query":
                    return _load_json("tencent_query_page1.json")
                pid = dict(req.params).get("postId", "") if req.params else ""
                if pid in self._d: return self._d[pid]
                raise RuntimeError(f"No detail for {pid}")
        new_jobs = [j.to_legacy_row() for j in TencentAdapter().collect(TCT(), limit=10, fetched_at=FETCHED_AT)]
        for o, n in zip(old_rows, new_jobs):
            assert content_hash(o) == content_hash(n), "Tencent content_hash mismatch"

    def test_meituan_empty_id_content_hash(self, monkeypatch):
        from scripts.etl_unify_jobs import content_hash
        item = {"jobUnionId": "", "name": "No-ID", "jobDuty": "desc", "jobType": "1", "workYear": "3", "cityList": [], "department": []}
        payload = {"data": {"list": [item], "page": {"totalPage": 1}}}
        old = TestMeituanEquivalence._run_old_mt(payload, monkeypatch=monkeypatch)
        new = TestMeituanEquivalence._run_new_mt(payload)
        for o, n in zip(old, new):
            assert content_hash(o) == content_hash(n), "MT empty-ID content_hash mismatch"

    def test_huawei_empty_id_content_hash(self, monkeypatch):
        from scripts.etl_unify_jobs import content_hash
        item = {"jobId": "", "dataSource": "", "jobname": "Role", "positionReqCode": "R1", "mainBusiness": "mb", "jobRequire": "jr"}
        payload = {"result": [item], "pageVO": {"totalPages": 1}}
        old = TestHuaweiEquivalence._run_old_hw(payload, monkeypatch=monkeypatch)
        new = TestHuaweiEquivalence._run_new_hw(payload)
        for o, n in zip(old, new):
            assert content_hash(o) == content_hash(n), "HW empty-ID content_hash mismatch"

    def test_baidu_empty_id_content_hash(self, monkeypatch):
        from scripts.etl_unify_jobs import content_hash
        html = '<script>{"listDetailData": [{"postId": "", "name": "Role", "workContent": "wc", "serviceCondition": "sc"}]}</script>'
        old = TestBaiduEquivalence._run_old_bd(html, monkeypatch=monkeypatch)
        new = TestBaiduEquivalence._run_new_bd(html)
        for o, n in zip(old, new):
            assert content_hash(o) == content_hash(n), "BD empty-ID content_hash mismatch"

    def test_adapter_output_has_no_content_hash_field(self):
        """Adapter output must NOT include content_hash field."""
        from scripts.data_collection.adapters.meituan import MeituanAdapter
        data = _load_json("meituan_page1.json")
        class T:
            def fetch(self, req): return data
        jobs = MeituanAdapter().collect(T(), limit=10, fetched_at=FETCHED_AT)
        for j in jobs:
            assert not hasattr(j, "content_hash"), "Adapter output must not have content_hash field"
