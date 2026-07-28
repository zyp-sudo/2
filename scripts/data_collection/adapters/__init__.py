"""DS-M02A Adapters: four source adapter classes and selection logic.

Exports:
- Four adapter classes: TencentAdapter, MeituanAdapter, HuaweiAdapter, BaiduAdapter
- Immutable SOURCE_ADAPTER_MAP: source_id → adapter class (MappingProxyType, no mutable backing alias exposed)
- select_adapters(): given settings + loaded registry → list of adapter instances

Selection is driven solely by the registry. There is no second source of truth.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Dict, List, Mapping, Optional

from scripts.data_collection.adapters.base import AdapterTransport, JobAdapter, SelectionError
from scripts.data_collection.adapters.tencent import TencentAdapter
from scripts.data_collection.adapters.meituan import MeituanAdapter
from scripts.data_collection.adapters.huawei import HuaweiAdapter
from scripts.data_collection.adapters.baidu import BaiduAdapter

# ── Immutable source_id → adapter class mapping ─────────────────────────────
# Constructed once and wrapped; no mutable backing alias is accessible
# from outside this module.

SOURCE_ADAPTER_MAP: Mapping[str, type] = MappingProxyType({
    "tencent_careers": TencentAdapter,
    "meituan_careers": MeituanAdapter,
    "huawei_careers": HuaweiAdapter,
    "baidu_careers": BaiduAdapter,
})

# Default china selection order (Tencent → Meituan → Huawei → Baidu).
# This is the P2 four-source subset of old china_company_rows.
_DEFAULT_CHINA_ORDER: tuple = (
    "tencent_careers",
    "meituan_careers",
    "huawei_careers",
    "baidu_careers",
)


def select_adapters(
    settings: object,
    registry: Dict[str, object],
    *,
    transport: Optional[AdapterTransport] = None,
) -> List[JobAdapter]:
    """Select and instantiate adapters based on CollectionSettings and loaded registry.

    The registry is the single source of truth for status (active/planned/supported/
    disabled_foreign). There is no separate hardcoded foreign-keys list.

    Args:
        settings: CollectionSettings instance (duck-typed: .sources, .allow_foreign_sources).
        registry: {sourceId: SourceDefinition} from load_registry().
        transport: Optional transport for dependency injection (unused in P2).

    Returns:
        List of instantiated JobAdapter instances in selection order.

    Raises:
        SelectionError: on missing registry entry, non-active explicit request,
                        disabled_foreign block, unknown source, or active-without-adapter.
    """
    sources: List[str] = getattr(settings, "sources", ["china"])
    allow_foreign: bool = getattr(settings, "allow_foreign_sources", False)

    requested = list(sources)
    if not requested:
        requested = ["china"]

    # ── Phase 1: build resolved_order (token → source_ids, with de-duplication) ──
    resolved_order: List[str] = []
    for token in requested:
        token_lower = token.strip().lower()

        if token_lower == "china":
            for sid in _DEFAULT_CHINA_ORDER:
                if sid not in resolved_order:
                    resolved_order.append(sid)
            continue

        if token_lower not in resolved_order:
            resolved_order.append(token_lower)

    # ── Phase 2: validate every resolved source against the registry ──
    # Every source in resolved_order must:
    #   a) exist in the registry
    #   b) have a valid SourceStatus
    #   c) if explicitly requested: must be active (or allowed foreign)
    #   d) if active, must have an adapter implementation

    adapters: List[JobAdapter] = []
    for sid in resolved_order:
        # a) Registry existence
        defn = registry.get(sid)
        if defn is None:
            raise SelectionError(
                f"Source '{sid}' not found in registry.",
                source_id=sid,
                stage="selection",
            )

        # b) Status
        status = getattr(defn, "status", None)
        if status is None:
            raise SelectionError(
                f"Source '{sid}' has no status field in registry.",
                source_id=sid,
                stage="selection",
            )
        status_val = getattr(status, "value", None)
        if status_val is None:
            raise SelectionError(
                f"Source '{sid}' has invalid status type: {type(status).__name__}",
                source_id=sid,
                stage="selection",
            )

        # c) Status-based dispatch
        if status_val == "disabled_foreign":
            if not allow_foreign:
                raise SelectionError(
                    f"Foreign source '{sid}' is disabled (ALLOW_FOREIGN_SOURCES=0).",
                    source_id=sid,
                    stage="selection",
                )
            # Even if allowed, we have no implementation → raise
            raise SelectionError(
                f"Foreign source '{sid}' has no adapter implementation.",
                source_id=sid,
                stage="selection",
            )

        if status_val != "active":
            # planned / supported — not selectable, whether explicit or default
            raise SelectionError(
                f"Source '{sid}' has status '{status_val}' — only 'active' sources can be collected.",
                source_id=sid,
                stage="selection",
            )

        # d) Must have an adapter
        adapter_cls = SOURCE_ADAPTER_MAP.get(sid)
        if adapter_cls is None:
            raise SelectionError(
                f"Source '{sid}' is active but has no adapter implementation.",
                source_id=sid,
                stage="selection",
            )

        adapters.append(adapter_cls())

    return adapters


__all__ = [
    "TencentAdapter",
    "MeituanAdapter",
    "HuaweiAdapter",
    "BaiduAdapter",
    "SOURCE_ADAPTER_MAP",
    "select_adapters",
    "SelectionError",
]
