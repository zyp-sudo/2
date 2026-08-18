from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOCAL_SITE = ROOT / ".venv" / "Lib" / "site-packages"
sys.path.insert(0, str(LOCAL_SITE))
sys.path.insert(0, str(ROOT))

from pytest import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
