"""DS-M01A Settings: runtime configuration parsing, no I/O, no global env freeze.

Resolves collection parameters at call time via from_env(mapping).
Matches the existing crawl_jobs_100k.py environment variable semantics exactly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional


# ── Exception ─────────────────────────────────────────────────────────────


class SettingsError(Exception):
    """Raised when configuration values fail validation (bad bool, invalid number, etc.)."""


# ── Boolean helpers (matching legacy semantics) ───────────────────────────

_TRUE_SET = frozenset({"1", "true", "yes", "on"})
_FALSE_SET = frozenset({"0", "false", "no", "off"})
_VALID_BOOL_SET = _TRUE_SET | _FALSE_SET


def _parse_bool(environ: Mapping[str, str], key: str) -> bool:
    raw = environ.get(key, "").strip().lower()
    if not raw:
        return False
    if raw in _TRUE_SET:
        return True
    if raw in _FALSE_SET:
        return False
    raise SettingsError(
        f"{key}: invalid boolean value '{raw}'. "
        f"Allowed: {sorted(_TRUE_SET | _FALSE_SET)}"
    )


def _parse_bool_inverted(environ: Mapping[str, str], key: str) -> bool:
    """Boolean with default True (unset → True). Same value mapping as _parse_bool."""
    raw = environ.get(key, "").strip().lower()
    if not raw:
        return True  # default is enabled
    if raw in _TRUE_SET:
        return True
    if raw in _FALSE_SET:
        return False
    raise SettingsError(
        f"{key}: invalid boolean value '{raw}'. "
        f"Allowed: {sorted(_TRUE_SET | _FALSE_SET)}"
    )


def _parse_int_positive(environ: Mapping[str, str], key: str, default: int) -> int:
    raw = environ.get(key, "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
    except ValueError:
        raise SettingsError(f"{key}: expected integer, got '{raw}'")
    if val <= 0:
        raise SettingsError(f"{key}: must be > 0, got {val}")
    return val


def _parse_float_non_negative(environ: Mapping[str, str], key: str, default: float) -> float:
    raw = environ.get(key, "").strip()
    if not raw:
        return default
    try:
        val = float(raw)
    except ValueError:
        raise SettingsError(f"{key}: expected number, got '{raw}'")
    if val < 0:
        raise SettingsError(f"{key}: must be >= 0, got {val}")
    return val


def _parse_int_at_least_one(environ: Mapping[str, str], key: str, default: int) -> int:
    raw = environ.get(key, "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
    except ValueError:
        raise SettingsError(f"{key}: expected integer, got '{raw}'")
    if val < 1:
        raise SettingsError(f"{key}: must be >= 1, got {val}")
    return val


def _parse_list(environ: Mapping[str, str], key: str, default: str) -> List[str]:
    raw = environ.get(key, "").strip()
    if not raw:
        raw = default
    items = [item.strip() for item in raw.split(",") if item.strip()]
    return items or [default]


# ── Project root ──────────────────────────────────────────────────────────

def _resolve_project_root() -> Path:
    """Resolve the project root from this file's location (not cwd)."""
    return Path(__file__).resolve().parents[2]


# ── CollectionSettings ────────────────────────────────────────────────────


@dataclass(slots=True)
class CollectionSettings:
    """Runtime collection configuration.

    Build with CollectionSettings.from_env(environ_mapping).
    Does NOT read os.environ at import time.
    Does NOT mutate global state.
    """

    target: int = 100000
    request_sleep: float = 0.5
    retries: int = 3
    regions: List[str] = field(default_factory=lambda: ["china"])
    sources: List[str] = field(default_factory=lambda: ["china"])
    allow_foreign_sources: bool = False
    balanced_sources: bool = True
    reset_outputs: bool = False
    use_raw_cache: bool = False
    project_root: Path = field(default_factory=_resolve_project_root)

    # ── factory ───────────────────────────────────────────────────────────

    @classmethod
    def from_env(cls, environ: Optional[Mapping[str, str]] = None) -> "CollectionSettings":
        """Build settings from a mapping (dict, os.environ, etc.).

        If environ is None, defaults to an empty mapping (all defaults).
        Does NOT read os.environ unless explicitly passed.
        """
        env: Mapping[str, str] = environ if environ is not None else {}

        return cls(
            target=_parse_int_positive(env, "CHINA_JOB_TARGET", 100000),
            request_sleep=_parse_float_non_negative(env, "CHINA_JOB_REQUEST_SLEEP", 0.5),
            retries=_parse_int_at_least_one(env, "CHINA_JOB_RETRIES", 3),
            regions=_parse_list(env, "JOB_REGIONS", "china"),
            sources=_parse_list(env, "CHINA_JOB_SOURCES", "china"),
            allow_foreign_sources=_parse_bool(env, "ALLOW_FOREIGN_SOURCES"),
            balanced_sources=_parse_bool_inverted(env, "CHINA_JOB_BALANCED"),
            reset_outputs=_parse_bool(env, "CRAWL_RESET"),
            use_raw_cache=_parse_bool(env, "USE_RAW_CACHE"),
            project_root=_resolve_project_root(),
        )

    # ── legacy env compatibility (read-only) ──────────────────────────────

    def to_legacy_env(self) -> Dict[str, str]:
        """Return a dict compatible with legacy env var expectations.

        Does NOT write to os.environ. Returns a plain dict.
        """
        def _bool_str(val: bool) -> str:
            return "1" if val else "0"

        return {
            "CHINA_JOB_TARGET": str(self.target),
            "CHINA_JOB_REQUEST_SLEEP": str(self.request_sleep),
            "CHINA_JOB_RETRIES": str(self.retries),
            "JOB_REGIONS": ",".join(self.regions),
            "CHINA_JOB_SOURCES": ",".join(self.sources),
            "ALLOW_FOREIGN_SOURCES": _bool_str(self.allow_foreign_sources),
            "CHINA_JOB_BALANCED": _bool_str(self.balanced_sources),
            "CRAWL_RESET": _bool_str(self.reset_outputs),
            "USE_RAW_CACHE": _bool_str(self.use_raw_cache),
        }
