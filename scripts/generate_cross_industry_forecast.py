"""Generate an auditable cross-industry skill-demand forecast JSON file."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.trend_forecasting import (  # noqa: E402
    forecast_cross_industry_skills,
    list_cross_industry_options,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("role_id", nargs="?", help="Stable canonical role id")
    parser.add_argument("source_industry", nargs="?")
    parser.add_argument("target_industry", nargs="?")
    parser.add_argument("--horizon-months", type=int, choices=range(3, 7), default=3)
    parser.add_argument("--confidence-level", type=float, default=0.95)
    parser.add_argument("--skill")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--list-options", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    if args.list_options:
        result = list_cross_industry_options(role_id=args.role_id)
    else:
        if not args.role_id or not args.source_industry or not args.target_industry:
            parser.error("role_id, source_industry and target_industry are required")
        result = forecast_cross_industry_skills(
            args.role_id,
            args.source_industry,
            args.target_industry,
            horizon_months=args.horizon_months,
            confidence_level=args.confidence_level,
            skill=args.skill,
            limit=args.limit,
        )
        if result is None:
            parser.error("role id or industry pair has no canonical trend data")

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
