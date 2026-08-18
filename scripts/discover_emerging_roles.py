"""Run temporal clustering, stability validation and optional LLM finalization."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.emerging_role_discovery import (
    DEFAULT_ALIAS_PATH,
    DEFAULT_INPUT_PATH,
    DEFAULT_REPORT_PATH,
    DiscoveryConfig,
    build_report,
    finalize_candidate_with_ai,
    write_report,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_PATH)
    parser.add_argument("--aliases", type=Path, default=DEFAULT_ALIAS_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--max-records", type=int)
    parser.add_argument("--min-samples", type=int, default=12)
    parser.add_argument("--min-sources", type=int, default=2)
    parser.add_argument("--min-windows", type=int, default=2)
    parser.add_argument("--min-stability", type=float, default=0.58)
    parser.add_argument("--similarity", type=float, default=0.46)
    parser.add_argument("--max-candidates", type=int, default=30)
    parser.add_argument("--bootstrap-rounds", type=int, default=12)
    parser.add_argument("--llm", action="store_true", help="Use the AI Hub task new_role_finalization")
    return parser


async def _finalize(report: dict) -> None:
    for candidate in report["candidates"]:
        candidate["definition"] = await finalize_candidate_with_ai(candidate)
    report["llm_finalization_requested"] = True
    report["llm_finalized_count"] = sum(
        bool(item.get("definition", {}).get("finalized")) for item in report["candidates"]
    )


def main() -> int:
    args = _parser().parse_args()
    config = DiscoveryConfig(
        similarity_threshold=args.similarity,
        min_samples=args.min_samples,
        min_sources=args.min_sources,
        min_time_windows=args.min_windows,
        min_stability=args.min_stability,
        bootstrap_rounds=args.bootstrap_rounds,
        max_candidates=args.max_candidates,
        max_records=args.max_records,
    )
    report, _ = build_report(args.input, config, alias_path=args.aliases)
    if args.llm:
        asyncio.run(_finalize(report))
    else:
        report["llm_finalization_requested"] = False
        report["llm_finalized_count"] = 0
    write_report(report, args.output)
    print(
        json.dumps(
            {
                "output": str(args.output),
                "accepted_records": report["ingestion"].get("accepted_records", 0),
                "cluster_count": report["cluster_count"],
                "candidate_count": report["candidate_count"],
                "llm_finalized_count": report["llm_finalized_count"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
