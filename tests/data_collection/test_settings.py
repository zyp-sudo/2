"""Settings tests for DS-M01A: verify defaults, env parsing, boolean semantics, and isolation."""

import os
import sys
import pytest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from scripts.data_collection.settings import CollectionSettings, SettingsError  # noqa: E402


# ── Defaults alignment ───────────────────────────────────────────────────

def test_defaults_match_legacy():
    """Without env input, defaults match crawl_jobs_100k.py module-level defaults."""
    s = CollectionSettings.from_env({})
    assert s.target == 100000
    assert s.request_sleep == 0.5
    assert s.retries == 3
    assert s.regions == ["china"]
    assert s.sources == ["china"]
    assert s.allow_foreign_sources is False
    assert s.balanced_sources is True
    assert s.reset_outputs is False
    assert s.use_raw_cache is False


def test_from_env_uses_passed_mapping_not_os_environ():
    """from_env() uses the mapping argument, not global os.environ."""
    s = CollectionSettings.from_env({
        "CHINA_JOB_TARGET": "5000",
        "CHINA_JOB_REQUEST_SLEEP": "1.5",
    })
    assert s.target == 5000
    assert s.request_sleep == 1.5
    # Other defaults unchanged
    assert s.retries == 3


def test_from_env_isolation_no_cross_contamination():
    """Subsequent from_env() calls are independent."""
    s1 = CollectionSettings.from_env({"CHINA_JOB_TARGET": "999"})
    s2 = CollectionSettings.from_env({"CHINA_JOB_TARGET": "555"})
    assert s1.target == 999
    assert s2.target == 555


# ── Boolean semantics ────────────────────────────────────────────────────

TRUE_VALUES = ["1", "true", "yes", "on", "TRUE", "YES", "ON", "True", "Yes"]
FALSE_VALUES = ["0", "false", "no", "off", "FALSE", "NO", "OFF", "False", "No"]


@pytest.mark.parametrize("val", TRUE_VALUES)
def test_bool_true_aliases(val):
    s = CollectionSettings.from_env({"ALLOW_FOREIGN_SOURCES": val})
    assert s.allow_foreign_sources is True


@pytest.mark.parametrize("val", FALSE_VALUES)
def test_bool_false_aliases(val):
    s = CollectionSettings.from_env({"ALLOW_FOREIGN_SOURCES": val})
    assert s.allow_foreign_sources is False


def test_bool_invalid_raises():
    """Unknown boolean value must raise SettingsError, not silently default."""
    with pytest.raises(SettingsError, match="ALLOW_FOREIGN_SOURCES"):
        CollectionSettings.from_env({"ALLOW_FOREIGN_SOURCES": "maybe"})


# ── Balanced sources (inverted boolean) ──────────────────────────────────

@pytest.mark.parametrize("val", FALSE_VALUES)
def test_balanced_sources_false_values(val):
    """BALANCED=0/false/no/off → balanced_sources=False."""
    s = CollectionSettings.from_env({"CHINA_JOB_BALANCED": val})
    assert s.balanced_sources is False


@pytest.mark.parametrize("val", TRUE_VALUES)
def test_balanced_sources_true_values(val):
    """BALANCED=1/true/yes/on → balanced_sources=True (default)."""
    s = CollectionSettings.from_env({"CHINA_JOB_BALANCED": val})
    assert s.balanced_sources is True


def test_balanced_sources_default_true():
    s = CollectionSettings.from_env({})
    assert s.balanced_sources is True


# ── Numeric validation ──────────────────────────────────────────────────

def test_target_must_be_positive():
    with pytest.raises(SettingsError, match="CHINA_JOB_TARGET"):
        CollectionSettings.from_env({"CHINA_JOB_TARGET": "0"})
    with pytest.raises(SettingsError, match="CHINA_JOB_TARGET"):
        CollectionSettings.from_env({"CHINA_JOB_TARGET": "-10"})


def test_request_sleep_must_be_non_negative():
    with pytest.raises(SettingsError, match="CHINA_JOB_REQUEST_SLEEP"):
        CollectionSettings.from_env({"CHINA_JOB_REQUEST_SLEEP": "-0.1"})
    # 0 is valid
    s = CollectionSettings.from_env({"CHINA_JOB_REQUEST_SLEEP": "0"})
    assert s.request_sleep == 0.0


def test_retries_must_be_at_least_one():
    with pytest.raises(SettingsError, match="CHINA_JOB_RETRIES"):
        CollectionSettings.from_env({"CHINA_JOB_RETRIES": "0"})
    with pytest.raises(SettingsError, match="CHINA_JOB_RETRIES"):
        CollectionSettings.from_env({"CHINA_JOB_RETRIES": "-1"})


def test_target_not_int_raises():
    with pytest.raises(SettingsError):
        CollectionSettings.from_env({"CHINA_JOB_TARGET": "abc"})


# ── Region/source list parsing ──────────────────────────────────────────

def test_regions_trims_and_preserves_order():
    s = CollectionSettings.from_env({"JOB_REGIONS": " china , beijing , shanghai "})
    assert s.regions == ["china", "beijing", "shanghai"]


def test_sources_trims_and_preserves_order():
    s = CollectionSettings.from_env({"CHINA_JOB_SOURCES": " tencent , meituan "})
    assert s.sources == ["tencent", "meituan"]


def test_empty_regions_defaults():
    s = CollectionSettings.from_env({"JOB_REGIONS": ""})
    assert s.regions == ["china"]


# ── Foreign default off ──────────────────────────────────────────────────

def test_foreign_sources_default_off():
    s = CollectionSettings.from_env({})
    assert s.allow_foreign_sources is False


def test_foreign_sources_can_enable():
    s = CollectionSettings.from_env({"ALLOW_FOREIGN_SOURCES": "1"})
    assert s.allow_foreign_sources is True


# ── Project root deterministic ──────────────────────────────────────────

def test_project_root_absolute():
    s = CollectionSettings.from_env({})
    root = s.project_root
    assert isinstance(root, Path)
    assert root.is_absolute()


def test_project_root_independent_of_cwd():
    """Project root is based on __file__, not os.getcwd()."""
    s = CollectionSettings.from_env({})
    root_from_file = s.project_root
    # Root should point to the project (grandparent of scripts/data_collection/settings.py)
    assert (root_from_file / "scripts" / "data_collection" / "settings.py").exists() or \
           (root_from_file / "scripts").exists()


def test_project_root_has_expected_structure():
    s = CollectionSettings.from_env({})
    root = s.project_root
    assert (root / "scripts").is_dir()
    assert (root / "data").is_dir()


# ── Does not modify os.environ ──────────────────────────────────────────

def test_from_env_does_not_modify_os_environ():
    before = dict(os.environ)
    CollectionSettings.from_env({"CHINA_JOB_TARGET": "777"})
    after = dict(os.environ)
    # os.environ should be unchanged
    assert "CHINA_JOB_TARGET" not in after or after["CHINA_JOB_TARGET"] == before.get("CHINA_JOB_TARGET")


# ── to_legacy_env compatibility ─────────────────────────────────────────

def test_to_legacy_env_round_trip():
    """to_legacy_env() output should be parseable back to same settings."""
    s = CollectionSettings.from_env({})
    env = s.to_legacy_env()
    s2 = CollectionSettings.from_env(env)
    assert s2.target == s.target
    assert s2.request_sleep == s.request_sleep
    assert s2.retries == s.retries
    assert s2.allow_foreign_sources == s.allow_foreign_sources
    assert s2.balanced_sources == s.balanced_sources
    assert s2.regions == s.regions
    assert s2.sources == s.sources


def test_to_legacy_env_does_not_write_os_environ():
    """to_legacy_env() returns a dict without modifying os.environ."""
    before = dict(os.environ)
    s = CollectionSettings.from_env({})
    env = s.to_legacy_env()
    assert isinstance(env, dict)
    assert env["CHINA_JOB_TARGET"] == "100000"
    # os.environ unchanged
    assert "CHINA_JOB_TARGET" not in os.environ or os.environ["CHINA_JOB_TARGET"] == before.get("CHINA_JOB_TARGET")


# ── SettingsError type ──────────────────────────────────────────────────

def test_settings_error_is_distinct():
    assert issubclass(SettingsError, Exception)
    assert not issubclass(SettingsError, ValueError)
