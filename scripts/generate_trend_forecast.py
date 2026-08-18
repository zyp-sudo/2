"""Generate an auditable JSON forecast from the canonical skill trend data."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.trend_forecasting import forecast_role_skills  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("role_id", help="Stable canonical role id")
    parser.add_argument("--horizon-months", type=int, choices=range(3, 7), default=3)
    parser.add_argument("--confidence-level", type=float, default=0.95)
    parser.add_argument("--drift-window-months", type=int, default=2)
    parser.add_argument("--skill")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    result = forecast_role_skills(
        args.role_id,
        horizon_months=args.horizon_months,
        confidence_level=args.confidence_level,
        drift_window_months=args.drift_window_months,
        skill=args.skill,
        limit=args.limit,
    )
    if result is None:
        parser.error(f"role id has no canonical trend data: {args.role_id}")

    payload = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        output = args.output if args.output.is_absolute() else ROOT / args.output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(payload, encoding="utf-8")
        print(output)
    else:
        print(payload, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
