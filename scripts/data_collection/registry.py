"""DS-M01A Registry: source registry data model, load, and validation.

Pure read — no source selection, no network adapters, no country guessing.
Does NOT auto-read CSV at import time.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional


# ── Field constant ────────────────────────────────────────────────────────

SOURCE_REGISTRY_FIELDS: tuple = (
    "sourceId",
    "sourceName",
    "sourceType",
    "status",
    "baseUrl",
    "collectionMethod",
    "updateFrequency",
    "trustWeight",
    "licenseNote",
)


# ── Exception ─────────────────────────────────────────────────────────────


class RegistryError(Exception):
    """Raised for registry validation failures: duplicates, empty IDs, unknown statuses."""


# ── Status enum ───────────────────────────────────────────────────────────


class SourceStatus(str, Enum):
    ACTIVE = "active"
    SUPPORTED = "supported"
    PLANNED = "planned"
    DISABLED_FOREIGN = "disabled_foreign"


# ── SourceDefinition ──────────────────────────────────────────────────────


@dataclass(slots=True)
class SourceDefinition:
    """A single source registry entry — pure data, no I/O."""

    sourceId: str
    sourceName: str
    sourceType: str
    status: SourceStatus
    baseUrl: str
    collectionMethod: str
    updateFrequency: str
    trustWeight: float
    licenseNote: str

    @classmethod
    def from_row(cls, row: Mapping[str, str]) -> "SourceDefinition":
        """Build from a CSV row dict (keys = SOURCE_REGISTRY_FIELDS)."""
        status_raw = (row.get("status") or "").strip().lower()
        try:
            status = SourceStatus(status_raw)
        except ValueError:
            raise RegistryError(
                f"Unknown status '{row.get('status')}' for sourceId='{row.get('sourceId', '')}'. "
                f"Allowed: {[s.value for s in SourceStatus]}"
            )

        try:
            trust_raw = (row.get("trustWeight") or "0").strip()
            trust = float(trust_raw)
        except ValueError:
            raise RegistryError(
                f"Invalid trustWeight '{row.get('trustWeight')}' for sourceId='{row.get('sourceId', '')}'"
            )

        if not math.isfinite(trust):
            raise RegistryError(
                f"trustWeight must be a finite number, got {trust_raw!r} "
                f"for sourceId='{row.get('sourceId', '')}'"
            )
        if trust < 0.0 or trust > 1.0:
            raise RegistryError(
                f"trustWeight must be in [0, 1], got {trust} "
                f"for sourceId='{row.get('sourceId', '')}'"
            )

        source_id = (row.get("sourceId") or "").strip()
        source_name = (row.get("sourceName") or "").strip()
        if not source_id:
            raise RegistryError(
                f"sourceId must be non-empty in registry row (sourceName='{source_name}')"
            )
        if not source_name:
            raise RegistryError(
                f"sourceName must be non-empty for sourceId='{source_id}'"
            )

        return cls(
            sourceId=source_id,
            sourceName=source_name,
            sourceType=(row.get("sourceType") or "").strip(),
            status=status,
            baseUrl=(row.get("baseUrl") or "").strip(),
            collectionMethod=(row.get("collectionMethod") or "").strip(),
            updateFrequency=(row.get("updateFrequency") or "").strip(),
            trustWeight=trust,
            licenseNote=(row.get("licenseNote") or "").strip(),
        )

    def to_row(self) -> Dict[str, str]:
        """Serialise back to a dict matching SOURCE_REGISTRY_FIELDS, stable trustWeight format."""
        # Stable trustWeight: always 2 decimal places, no scientific notation
        tw_str = f"{self.trustWeight:.2f}"
        return {
            "sourceId": self.sourceId,
            "sourceName": self.sourceName,
            "sourceType": self.sourceType,
            "status": self.status.value,
            "baseUrl": self.baseUrl,
            "collectionMethod": self.collectionMethod,
            "updateFrequency": self.updateFrequency,
            "trustWeight": tw_str,
            "licenseNote": self.licenseNote,
        }


# ── load_registry ─────────────────────────────────────────────────────────


def load_registry(path: Optional[Path] = None) -> Dict[str, SourceDefinition]:
    """Read the source registry CSV and return {sourceId: SourceDefinition}.

    Args:
        path: Path to source_registry.csv. If None, defaults to
              <project_root>/data/source_registry.csv.

    Returns:
        Dict keyed by sourceId.

    Raises:
        RegistryError: on duplicate sourceId, empty sourceId/Name, or unknown status.
        FileNotFoundError: if the CSV doesn't exist.
    """
    if path is None:
        from pathlib import Path as _Path
        path = _Path(__file__).resolve().parents[2] / "data" / "source_registry.csv"

    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Registry file not found: {path}")

    registry: Dict[str, SourceDefinition] = {}

    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)

        # Verify header compatibility (strict but informative)
        if reader.fieldnames is None:
            raise RegistryError("Registry CSV is empty or has no header row")
        if reader.fieldnames:
            actual = [h.strip() for h in reader.fieldnames]
            if actual != list(SOURCE_REGISTRY_FIELDS):
                raise RegistryError(
                    f"Registry CSV header mismatch.\n"
                    f"  Expected: {SOURCE_REGISTRY_FIELDS}\n"
                    f"  Got:      {actual}"
                )

        for row in reader:
            sd = SourceDefinition.from_row(row)

            # Validate non-empty sourceId
            if not sd.sourceId:
                raise RegistryError(
                    f"Empty sourceId in registry row (sourceName='{sd.sourceName}')"
                )

            # Validate non-empty sourceName
            if not sd.sourceName:
                raise RegistryError(
                    f"Empty sourceName for sourceId='{sd.sourceId}'"
                )

            # Validate unique sourceId
            if sd.sourceId in registry:
                raise RegistryError(
                    f"Duplicate sourceId '{sd.sourceId}' in registry. "
                    f"First seen with sourceName='{registry[sd.sourceId].sourceName}', "
                    f"second with sourceName='{sd.sourceName}'."
                )

            registry[sd.sourceId] = sd

    return registry
