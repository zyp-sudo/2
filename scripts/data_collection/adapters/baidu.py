"""DS-M02A BaiduAdapter: HTML GET talent.baidu.com, extract_json_array_after, pagination.

Matches crawl_jobs_100k.py::baidu_rows semantics exactly:
- Primary marker "listDetailData" first; if empty [], falls through to "jobList"
- Three-state JSON extraction: marker missing→[], valid→list, malformed→ParseError
"""

from __future__ import annotations

import json
from typing import Any, Dict, List

from scripts.data_collection.adapters.base import (
    AdapterRequest,
    AdapterTransport,
    JobAdapter,
    ParseError,
    TransportError,
    _safe_transport_error,
    build_collected_job,
    _str_or_empty,
)
from scripts.data_collection.contracts import CollectedJob


def extract_json_array_after(text: str, marker: str) -> list:
    """Extract a JSON array that appears after a marker string in HTML.

    Three-state semantics:
    - Marker NOT found → returns [] (caller decides: legal empty or check secondary)
    - Marker found, valid JSON array → returns parsed list (possibly [])
    - Marker found, parse/structural failure → raises ParseError
    """
    idx = text.find(marker)
    if idx < 0:
        return []
    start = text.find("[", idx)
    if start < 0:
        raise ParseError(
            f"Marker {marker!r} found but no '[' follows — structural malformation",
            source_id="baidu_careers",
            stage="page",
        )
    depth = 0
    in_string = False
    escaped = False
    for pos in range(start, len(text)):
        char = text[pos]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                snippet = text[start : pos + 1]
                snippet = snippet.replace("undefined", "null")
                try:
                    return json.loads(snippet)
                except json.JSONDecodeError as e:
                    raise ParseError(
                        f"Marker {marker!r} found but JSON decode failed: {e}",
                        source_id="baidu_careers",
                        stage="page",
                    ) from e
    raise ParseError(
        f"Marker {marker!r} found but JSON array is unterminated (no closing ']')",
        source_id="baidu_careers",
        stage="page",
    )


class BaiduAdapter(JobAdapter):
    """Adapter for Baidu Careers (baidu_careers)."""

    source_id: str = "baidu_careers"
    source_name: str = "Baidu Careers"

    _BASE_URL: str = "https://talent.baidu.com/jobs/social-list"

    def collect(
        self,
        transport: AdapterTransport,
        *,
        limit: int = 0,
        fetched_at: str = "",
    ) -> List[CollectedJob]:
        if limit <= 0:
            return []

        results: List[CollectedJob] = []
        page_size = 10
        max_pages = 200

        for page_no in range(1, max_pages + 1):
            if len(results) >= limit:
                break

            req = AdapterRequest(
                source_id=self.source_id,
                stage="page",
                method="GET",
                url=f"{self._BASE_URL}?pageNum={page_no}&pageSize={page_size}",
                params={"pageNum": page_no, "pageSize": page_size},
                page=page_no,
            )

            try:
                text = transport.fetch(req)
            except Exception as exc:
                raise _safe_transport_error(self.source_id, "page", page_no, exc) from exc

            if not isinstance(text, str):
                raise ParseError(
                    f"Baidu response must be HTML string, got {type(text).__name__}",
                    source_id=self.source_id,
                    stage="page",
                )

            has_primary = '"listDetailData"' in text
            has_secondary = '"jobList"' in text

            if not has_primary and not has_secondary:
                raise ParseError(
                    "Baidu HTML missing both 'listDetailData' and 'jobList' markers — structural change",
                    source_id=self.source_id,
                    stage="page",
                )

            # Old semantics: primary or secondary (primary empty → fall through)
            items = None
            primary_empty = False
            if has_primary:
                items = extract_json_array_after(text, '"listDetailData"')
                if isinstance(items, list) and len(items) == 0:
                    primary_empty = True

            if (items is None or primary_empty) and has_secondary:
                secondary_items = extract_json_array_after(text, '"jobList"')
                if primary_empty:
                    # primary yielded empty list, use secondary
                    items = secondary_items
                elif items is None:
                    items = secondary_items
                # else: items already has primary non-empty result

            # At this point items must be a list (parsers either returned list or raised)
            if items is None:
                raise ParseError(
                    "Baidu array extraction returned None — internal error",
                    source_id=self.source_id,
                    stage="page",
                )

            if not isinstance(items, list):
                raise ParseError(
                    f"Baidu extracted items must be list, got {type(items).__name__}",
                    source_id=self.source_id,
                    stage="page",
                )

            if not items:
                # Valid empty array (both markers empty or single marker empty) → legal termination
                break

            seen_before = len(results)

            for idx, item in enumerate(items):
                if not isinstance(item, dict):
                    raise ParseError(
                        f"Non-dict item at items[{idx}] on page {page_no}: {type(item).__name__}",
                        source_id=self.source_id,
                        stage="page",
                    )

                job = self._row_to_job(item, fetched_at=fetched_at)
                results.append(job)
                if len(results) >= limit:
                    break

            if len(results) == seen_before or len(items) < page_size:
                break

        return results

    def _row_to_job(self, item: Dict[str, Any], *, fetched_at: str = "") -> CollectedJob:
        """Map Baidu item → CollectedJob — matches baidu_rows exactly."""
        post_id = _str_or_empty(item.get("postId") or item.get("jobId") or "")
        # Old baidu_rows always constructs sourceUrl, even with empty post_id
        source_url = f"https://talent.baidu.com/jobs/detail/{post_id}"

        return build_collected_job(
            source=self.source_name,
            post_id=post_id,
            title=_str_or_empty(item.get("name", "")),
            company="Baidu",
            bg=_str_or_empty(item.get("bgShortName", "")),
            product="",
            category=_str_or_empty(item.get("postType", "")),
            country="China",
            province="",
            city=_str_or_empty(item.get("workPlace", "")),
            job_type=_str_or_empty(item.get("projectType") or item.get("recruitType") or ""),
            work_years=_str_or_empty(item.get("workYears", "")),
            updated_at=_str_or_empty(item.get("updateDate") or item.get("publishDate") or ""),
            responsibility=_str_or_empty(item.get("workContent", "")),
            requirement=_str_or_empty(item.get("serviceCondition", "")),
            source_url=source_url,
            fetched_at=fetched_at,
            source_id=self.source_id,
        )
