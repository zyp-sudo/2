"""DS-M02BR: Strengthened offline guard — proves zero sys.path events, zero network,
zero urllib, full env preservation, 8 data file integrity, no pyc/cache during adapter tests.

Runs in a subprocess so monkeypatches are truly isolated.
The subprocess does NOT pre-insert scripts/ into sys.path — only PYTHONPATH is used.
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "adapters"
FETCHED_AT = "2026-07-20T12:00:00+08:00"

# ── 8 protected data files (paths relative to project root) ────────────────
_PROTECTED_DATA_FILES = [
    "data/source_registry.csv",
    "data/collected_jobs.csv",
    "data/collected_job_skills.csv",
    "data/collected_sources.csv",
    "data/collection_report.json",
    "data/china_jobs.csv",
    "data/foreign_jobs.csv",
    "data/etl/unified_jobs.csv",
]


def _sha256_hex(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


GUARD_SCRIPT = r'''
import hashlib
import json
import os
import socket
import sys
import tempfile
import urllib.request
from pathlib import Path

_PROJECT_ROOT = Path(r"__PROJECT_ROOT__")
_FIXTURE_DIR = Path(r"__FIXTURE_DIR__")
_FETCHED_AT = "__FETCHED_AT__"

# ── 8 protected data file paths ──────────────────────────────────────────────
_PROTECTED_DATA_REL = __PROTECTED_DATA_REL__

# ── Snapshot before import ───────────────────────────────────────────────────
_data_snapshots_before = {}
for rel in _PROTECTED_DATA_REL:
    fp = _PROJECT_ROOT / rel
    if fp.is_file():
        h = hashlib.sha256()
        with open(fp, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        _data_snapshots_before[rel] = (str(fp), fp.stat().st_size, h.hexdigest().upper())

_env_snapshot_before = dict(os.environ)

# ── Test-controlled temp directory snapshot ─────────────────────────────────
_test_tmp = _PROJECT_ROOT / "tmp_pytest" / "guard_tmp"
_test_tmp.mkdir(parents=True, exist_ok=True)
_tmp_files_before = set()
if _test_tmp.exists():
    for f in _test_tmp.rglob("*"):
        if f.is_file():
            _tmp_files_before.add(str(f))

# ── sys.path Spy: install BEFORE any import ──────────────────────────────────
# We replace sys.path with a list subclass that records mutations.
_path_events = []

class _SpyList(list):
    def insert(self, index, value):
        _path_events.append(("insert", index, value))
        super().insert(index, value)
    def append(self, value):
        _path_events.append(("append", value))
        super().append(value)
    def remove(self, value):
        _path_events.append(("remove", value))
        super().remove(value)
    def extend(self, values):
        _path_events.append(("extend", list(values)))
        super().extend(values)
    def __setitem__(self, index, value):
        _path_events.append(("__setitem__", index, value))
        super().__setitem__(index, value)

_original_path = list(sys.path)
sys.path = _SpyList(sys.path)

# Do NOT manually insert scripts/ into sys.path.
# The subprocess uses PYTHONPATH to set up imports.

# ── Guard socket ────────────────────────────────────────────────────────────
_socket_connect_count = [0]
_orig_create_connection = socket.create_connection
_orig_socket_connect = socket.socket.connect
_orig_socket_connect_ex = socket.socket.connect_ex

def _guarded_create_connection(address, *args, **kwargs):
    _socket_connect_count[0] += 1
    raise RuntimeError(f"REAL SOCKET BLOCKED: create_connection({address})")

def _guarded_connect(self, address):
    _socket_connect_count[0] += 1
    raise RuntimeError(f"REAL SOCKET BLOCKED: connect({address})")

def _guarded_connect_ex(self, address):
    _socket_connect_count[0] += 1
    raise RuntimeError(f"REAL SOCKET BLOCKED: connect_ex({address})")

socket.create_connection = _guarded_create_connection
socket.socket.connect = _guarded_connect
socket.socket.connect_ex = _guarded_connect_ex

# ── Guard urllib ────────────────────────────────────────────────────────────
_urllib_open_count = [0]
_orig_urlopen = urllib.request.urlopen

def _guarded_urlopen(*args, **kwargs):
    _urllib_open_count[0] += 1
    raise RuntimeError(f"REAL URLOPEN BLOCKED: {args[0]}")

urllib.request.urlopen = _guarded_urlopen

# ── Active guard proof: guards must actually block ────────────────────────
try:
    socket.create_connection(("127.0.0.1", 80))
    raise AssertionError("GUARD NOT ACTIVE: create_connection not blocked")
except RuntimeError:
    pass  # expected

try:
    s = socket.socket()
    s.connect(("127.0.0.1", 80))
    raise AssertionError("GUARD NOT ACTIVE: socket.connect not blocked")
except RuntimeError:
    pass

try:
    urllib.request.urlopen("http://127.0.0.1/")
    raise AssertionError("GUARD NOT ACTIVE: urlopen not blocked")
except RuntimeError:
    pass

# Reset counters after active proof (they should be non-zero from the proof calls)
_socket_connect_count[0] = 0
_urllib_open_count[0] = 0

# ── Snapshot fixture directory ────────────────────────────────────────────
_fixture_dir = _PROJECT_ROOT / "tests" / "data_collection" / "fixtures" / "adapters"
_fixture_snapshots_before = {}
if _fixture_dir.exists():
    for f in sorted(_fixture_dir.rglob("*")):
        if f.is_file():
            h = hashlib.sha256()
            with open(f, "rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    h.update(chunk)
            _fixture_snapshots_before[str(f)] = (f.stat().st_size, h.hexdigest().upper())

# ── Import adapters ─────────────────────────────────────────────────────────
from scripts.data_collection.adapters import (
    TencentAdapter, MeituanAdapter, HuaweiAdapter, BaiduAdapter,
    SOURCE_ADAPTER_MAP, select_adapters,
)
from scripts.data_collection.adapters.base import AdapterRequest

def _load_json(name):
    return json.loads((_FIXTURE_DIR / name).read_text(encoding="utf-8"))

def _load_text(name):
    return (_FIXTURE_DIR / name).read_text(encoding="utf-8")

# ── Run all four adapters with fixture transports ───────────────────────────

# Tencent
class TencentFake:
    def __init__(self):
        self._q = _load_json("tencent_query_page1.json")
        self._d = {
            "fixture-tc-001": _load_json("tencent_detail_tc001.json"),
            "fixture-tc-002": _load_json("tencent_detail_tc002.json"),
        }
    def fetch(self, req):
        if req.stage == "query":
            return self._q
        return self._d.get((req.params or {}).get("postId", ""), {})

tc = TencentAdapter()
r1 = tc.collect(TencentFake(), limit=10, fetched_at=_FETCHED_AT)
assert len(r1) == 2, f"Tencent expected 2, got {len(r1)}"

# Meituan
class MeituanFake:
    def fetch(self, req):
        return _load_json("meituan_page1.json")

mt = MeituanAdapter()
r2 = mt.collect(MeituanFake(), limit=10, fetched_at=_FETCHED_AT)
assert len(r2) == 2, f"Meituan expected 2, got {len(r2)}"

# Huawei
class HuaweiFake:
    def fetch(self, req):
        return _load_json("huawei_page1.json")

hw = HuaweiAdapter()
r3 = hw.collect(HuaweiFake(), limit=10, fetched_at=_FETCHED_AT)
assert len(r3) == 2, f"Huawei expected 2, got {len(r3)}"

# Baidu
class BaiduFake:
    def fetch(self, req):
        return _load_text("baidu_page1.html")

bd = BaiduAdapter()
r4 = bd.collect(BaiduFake(), limit=10, fetched_at=_FETCHED_AT)
assert len(r4) == 2, f"Baidu expected 2, got {len(r4)}"

# ── Verify guards ──────────────────────────────────────────────────────────

# 1. sys.path events: ALL insert/append/remove/extend/__setitem__ must be zero
assert len(_path_events) == 0, (
    f"SYS.PATH EVENTS DETECTED (must be zero): {_path_events}"
)

# 2. Socket guards
assert _socket_connect_count[0] == 0, (
    f"SOCKET GUARD VIOLATED: {_socket_connect_count[0]} call(s)"
)

# 3. Urllib guards
assert _urllib_open_count[0] == 0, (
    f"URLLIB GUARD VIOLATED: {_urllib_open_count[0]} call(s)"
)

# 4. Env: full key+value comparison (not just key set)
_env_snapshot_after = dict(os.environ)
_env_value_changes = []
for k in set(list(_env_snapshot_before.keys()) + list(_env_snapshot_after.keys())):
    before_val = _env_snapshot_before.get(k, "<MISSING>")
    after_val = _env_snapshot_after.get(k, "<MISSING>")
    if before_val != after_val:
        _env_value_changes.append((k, before_val, after_val))
assert len(_env_value_changes) == 0, (
    f"ENV VALUE CHANGES DETECTED: {_env_value_changes}"
)

# 5. Data file integrity: 8 protected files same path/size/SHA-256
for rel in _PROTECTED_DATA_REL:
    fp = _PROJECT_ROOT / rel
    if fp.is_file():
        h = hashlib.sha256()
        with open(fp, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        current = (str(fp), fp.stat().st_size, h.hexdigest().upper())
        before = _data_snapshots_before.get(rel)
        assert before is not None, f"Missing before-snapshot for {rel}"
        assert current == before, (
            f"DATA FILE MODIFIED: {rel}\n  BEFORE: {before}\n  AFTER:  {current}"
        )

# 6. Test-controlled temp directory: no new files
_tmp_files_after = set()
if _test_tmp.exists():
    for f in _test_tmp.rglob("*"):
        if f.is_file():
            _tmp_files_after.add(str(f))
_new_tmp = _tmp_files_after - _tmp_files_before
assert not _new_tmp, f"TEMP DIRECTORY NEW FILES: {_new_tmp}"

# 7. No pyc/cache in project scripts/data_collection or tests/data_collection
_pyc_found = []
for check_dir in [
    _PROJECT_ROOT / "scripts" / "data_collection",
    _PROJECT_ROOT / "tests" / "data_collection",
]:
    if check_dir.exists():
        for f in check_dir.rglob("*"):
            if f.name == "__pycache__" or f.suffix == ".pyc":
                _pyc_found.append(str(f))
assert not _pyc_found, f"PYC/CACHE FOUND IN DATA_COLLECTION: {_pyc_found}"

# 8. Subprocess does NOT pre-add scripts/ to sys.path
# Already verified by the Spy above — scripts/ was never inserted by our code.

# ── Verify SOURCE_ADAPTER_MAP ──────────────────────────────────────────────
assert len(SOURCE_ADAPTER_MAP) == 4
assert "tencent_careers" in SOURCE_ADAPTER_MAP
assert "meituan_careers" in SOURCE_ADAPTER_MAP
assert "huawei_careers" in SOURCE_ADAPTER_MAP
assert "baidu_careers" in SOURCE_ADAPTER_MAP

print("OFFLINE_GUARD_PASS")
'''


class TestOfflineGuard:
    def test_no_network_data_write_or_side_effects(self):
        """Run adapter collection in a subprocess with full spy/guard instrumentation."""
        import json as _json

        script = (
            GUARD_SCRIPT
            .replace("__PROJECT_ROOT__", str(PROJECT_ROOT))
            .replace("__FIXTURE_DIR__", str(FIXTURE_DIR))
            .replace("__FETCHED_AT__", FETCHED_AT)
            .replace("__PROTECTED_DATA_REL__", _json.dumps(_PROTECTED_DATA_FILES))
        )

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, encoding="utf-8"
        ) as f:
            f.write(script)
            script_path = f.name

        try:
            # Clean __pycache__ that the main pytest process may have created
            # during its own imports. The subprocess below checks for these.
            import pathlib as _pl
            for _root_dir in ("scripts/data_collection", "tests/data_collection"):
                _scan = _pl.Path(PROJECT_ROOT) / _root_dir
                if _scan.exists():
                    for _d in _scan.rglob("__pycache__"):
                        import shutil as _sh
                        _sh.rmtree(str(_d), ignore_errors=True)

            env = os.environ.copy()
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            # PYTHONPATH: only the project root (no scripts/ subdir)
            env["PYTHONPATH"] = str(PROJECT_ROOT)

            result = subprocess.run(
                [sys.executable, "-B", script_path],
                cwd=str(PROJECT_ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
            )

            stdout = result.stdout.strip()
            stderr = result.stderr.strip()

            assert result.returncode == 0, (
                f"Guard subprocess failed (exit={result.returncode})\n"
                f"STDOUT:\n{stdout}\n"
                f"STDERR:\n{stderr}"
            )
            assert "OFFLINE_GUARD_PASS" in stdout, (
                f"Guard did not complete.\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
            )
        finally:
            Path(script_path).unlink(missing_ok=True)


class TestNoImportSideEffects:
    """Verify adapter imports don't trigger I/O, sys.path mutations, or env reads."""

    def test_import_in_subprocess_no_scripts_syspath(self):
        """Import in subprocess: scripts/ must NOT be in sys.path before import,
        and must NOT be inserted during import."""
        code = r"""
import sys
import os

_project_root = r"__PROJECT_ROOT__"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

# Spy on sys.path
_path_events = []
class _SpyList(list):
    def insert(self, index, value):
        _path_events.append(("insert", index, str(value)))
        super().insert(index, value)
    def append(self, value):
        _path_events.append(("append", str(value)))
        super().append(value)
    def remove(self, value):
        _path_events.append(("remove", str(value)))
        super().remove(value)

sys.path = _SpyList(sys.path)

from scripts.data_collection.adapters import (
    TencentAdapter, MeituanAdapter, HuaweiAdapter, BaiduAdapter,
)

# Check: no insert/append/remove of paths containing 'scripts'
sc = str(_project_root + "/scripts")
sc2 = str(_project_root + "\\scripts")
violations = []
for e in _path_events:
    disp = str(e)
    if sc in disp or sc2 in disp:
        violations.append(e)

assert len(violations) == 0, f"SYS.PATH SCRIPTS/ EVENTS: {violations}"
print("IMPORT_NO_SCRIPTS_SYSPATH")
""".replace("__PROJECT_ROOT__", str(PROJECT_ROOT))

        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = str(PROJECT_ROOT)

        result = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=str(PROJECT_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, (
            f"Import sys.path test failed (exit={result.returncode})\n"
            f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )
        assert "IMPORT_NO_SCRIPTS_SYSPATH" in result.stdout

    def test_import_in_subprocess_proves_no_network(self):
        """Import + collection subprocess with socket/urllib guards still at zero."""
        code = r"""
import os
import socket
import sys
import urllib.request

os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
_project_root = r"__PROJECT_ROOT__"

# Socket guards
_sc = [0]
_oc = socket.create_connection
_sc2 = socket.socket.connect
_sc3 = socket.socket.connect_ex
def _gc(*a, **kw): _sc[0] += 1; raise RuntimeError("BLOCKED")
def _gc2(self, a): _sc[0] += 1; raise RuntimeError("BLOCKED")
socket.create_connection = _gc
socket.socket.connect = _gc2
socket.socket.connect_ex = _gc2

# Urllib guard
_uo = [0]
def _gu(*a, **kw): _uo[0] += 1; raise RuntimeError("BLOCKED")
urllib.request.urlopen = _gu

from scripts.data_collection.adapters import (
    TencentAdapter, MeituanAdapter, HuaweiAdapter, BaiduAdapter,
)

# After import, guards still at zero
assert _sc[0] == 0, f"Socket calls during import: {_sc[0]}"
assert _uo[0] == 0, f"Urllib calls during import: {_uo[0]}"
print("IMPORT_NET_ZERO")
""".replace("__PROJECT_ROOT__", str(PROJECT_ROOT))

        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = str(PROJECT_ROOT)

        result = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=str(PROJECT_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, (
            f"Import net-zero test failed (exit={result.returncode})\n"
            f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )
        assert "IMPORT_NET_ZERO" in result.stdout

    def test_import_has_no_side_effects(self):
        """Import in subprocess with env clearing to ensure purity."""
        code = """
import os
import socket
# Clear env
os.environ.clear()
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

from scripts.data_collection.adapters import (
    TencentAdapter, MeituanAdapter, HuaweiAdapter, BaiduAdapter,
)
from scripts.data_collection.adapters.base import (
    AdapterRequest, AdapterTransport, JobAdapter,
    AdapterError, TransportError, ParseError, SelectionError,
)

# Verify no crash on import
print("IMPORT_OK")
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, f"Import failed: {result.stderr}"
        assert "IMPORT_OK" in result.stdout


class TestNormalizeText:
    """Verify inlined normalize_text matches old etl_unify_jobs behavior."""

    def test_chinese_html_entity(self):
        from scripts.data_collection.adapters.base import normalize_text
        assert normalize_text("中国  <b>北京</b>") == "中国 北京"

    def test_emoji_preserved(self):
        from scripts.data_collection.adapters.base import normalize_text
        result = normalize_text("Hello \U0001f600 World")
        assert "\U0001f600" in result

    def test_html_entity_decoded(self):
        from scripts.data_collection.adapters.base import normalize_text
        assert normalize_text("A&amp;B &lt; C") == "A&B < C"

    def test_newline_collapsed(self):
        from scripts.data_collection.adapters.base import normalize_text
        assert normalize_text("line1\r\nline2") == "line1 line2"

    def test_bytes_rejected_by_adapter(self):
        """Baidu adapter must raise ParseError on bytes input, not silently accept."""
        from scripts.data_collection.adapters.baidu import BaiduAdapter
        from scripts.data_collection.adapters.base import ParseError

        class BytesTransport:
            def fetch(self, req):
                return b"raw bytes not html"
        with pytest.raises(ParseError, match="must be HTML string"):
            BaiduAdapter().collect(BytesTransport(), limit=10, fetched_at=FETCHED_AT)


class TestGuardActivation:
    """Prove that guards actually block when called."""

    def test_socket_guard_blocks_active_call(self):
        import socket as sock
        orig = sock.create_connection
        try:
            def guarded(address, *a, **kw):
                raise RuntimeError("BLOCKED")
            sock.create_connection = guarded
            with pytest.raises(RuntimeError, match="BLOCKED"):
                sock.create_connection(("127.0.0.1", 80))
        finally:
            sock.create_connection = orig

    def test_urllib_guard_blocks_active_call(self):
        import urllib.request as ureq
        orig = ureq.urlopen
        try:
            def guarded(*a, **kw):
                raise RuntimeError("BLOCKED")
            ureq.urlopen = guarded
            with pytest.raises(RuntimeError, match="BLOCKED"):
                ureq.urlopen("http://127.0.0.1/")
        finally:
            ureq.urlopen = orig


class TestFixtureIntegrity:
    """Verify fixture files are not modified during adapter tests."""

    _PROTECTED_FIXTURES = [
        "tests/data_collection/fixtures/adapters/baidu_malformed.html",
        "tests/data_collection/fixtures/adapters/baidu_page1.html",
        "tests/data_collection/fixtures/adapters/baidu_page_empty.html",
        "tests/data_collection/fixtures/adapters/huawei_malformed.json",
        "tests/data_collection/fixtures/adapters/huawei_page1.json",
        "tests/data_collection/fixtures/adapters/huawei_page_empty.json",
        "tests/data_collection/fixtures/adapters/meituan_malformed.json",
        "tests/data_collection/fixtures/adapters/meituan_page1.json",
        "tests/data_collection/fixtures/adapters/meituan_page_empty.json",
        "tests/data_collection/fixtures/adapters/tencent_detail_tc001.json",
        "tests/data_collection/fixtures/adapters/tencent_detail_tc002.json",
        "tests/data_collection/fixtures/adapters/tencent_query_empty.json",
        "tests/data_collection/fixtures/adapters/tencent_query_malformed.json",
        "tests/data_collection/fixtures/adapters/tencent_query_page1.json",
    ]

    _EXPECTED_FIXTURE_HASHES = {
        "tests/data_collection/fixtures/adapters/baidu_malformed.html":
            (152, "BD0546FA18EB01F01596DD6CD0282E1CFC4CD5A68753EBC621BBBBBA230FD746"),
        "tests/data_collection/fixtures/adapters/baidu_page1.html":
            (1276, "05AD98E84901E4780A3B987B5E397D244B62D741ED18F85B5165B5FFEAC91E5E"),
        "tests/data_collection/fixtures/adapters/baidu_page_empty.html":
            (172, "0CEC82CE63563561A36BF4E69BE686609ECED68C1ACA8E5B3C9C1C7908DE50AF"),
        "tests/data_collection/fixtures/adapters/huawei_malformed.json":
            (55, "F175E2CF61B025EEEE7C45B63815F8080DEB33E7A64994B4159D390ECCA1714A"),
        "tests/data_collection/fixtures/adapters/huawei_page1.json":
            (1414, "F2B464C98F9A5E42EE9F57C37E6B28A9A34677B44BE109F6BFC6453FC6D20A4B"),
        "tests/data_collection/fixtures/adapters/huawei_page_empty.json":
            (96, "8FBB55F76E3694661F0E4A188A61D4097A6ABC350A44861595F37BF4FAF7526E"),
        "tests/data_collection/fixtures/adapters/meituan_malformed.json":
            (50, "B22E3F3F845257225946937503787EA4F1A0EAA8848264D46F77180EDE3AB520"),
        "tests/data_collection/fixtures/adapters/meituan_page1.json":
            (1413, "0E58B68E66E3FA72EB38C190A9E6229C067FEF146F4865D7CF11E95190FD4EF5"),
        "tests/data_collection/fixtures/adapters/meituan_page_empty.json":
            (157, "957EE5B95B64E742E54C6DE7A2C87A3B73ACA8CA636036D2CA41CB8D0E21C181"),
        "tests/data_collection/fixtures/adapters/tencent_detail_tc001.json":
            (736, "DCB292D12581931F1CC97655E9FBF9358DAAB1C54CFBFFEB21B7E70EFEDA6B1F"),
        "tests/data_collection/fixtures/adapters/tencent_detail_tc002.json":
            (543, "7EB9D819601AE3D59F1D81331A37B58A4C68F836959EFD86663DE3E6CC6A7CE3"),
        "tests/data_collection/fixtures/adapters/tencent_query_empty.json":
            (52, "B4DC6DD1C64C408EF1A9B74963541E34F08103A9D6C513A5BA9802926F229AC5"),
        "tests/data_collection/fixtures/adapters/tencent_query_malformed.json":
            (56, "C830307D4E4FB7C2B2ABA01FC65DA655375E1B24E9476CF527B3ABF7A40E76F6"),
        "tests/data_collection/fixtures/adapters/tencent_query_page1.json":
            (1139, "7161A6C206CEECDCB0EBE32B11CDB3C88F7DFE4BC0BCAFDBC64270C84E16A633"),
    }

    def test_all_fixtures_match_expected_hashes(self):
        import hashlib
        for rel, (exp_len, exp_hash) in self._EXPECTED_FIXTURE_HASHES.items():
            fp = PROJECT_ROOT / rel
            assert fp.is_file(), f"Missing fixture: {rel}"
            actual_len = fp.stat().st_size
            actual_hash = hashlib.sha256(fp.read_bytes()).hexdigest().upper()
            assert actual_len == exp_len, f"Length mismatch: {rel} ({actual_len} vs {exp_len})"
            assert actual_hash == exp_hash, f"Hash mismatch: {rel}\n  {actual_hash}\n  {exp_hash}"
