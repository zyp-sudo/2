"""DS-M02A MeituanAdapter: POST zhaopin.meituan.com, data.list parsing, pagination.

Matches crawl_jobs_100k.py::meituan_rows semantics exactly.
"""

from __future__ import annotations

from typing import Any, Dict, List

from scripts.data_collection.adapters.base import (
    AdapterRequest,
    AdapterTransport,
    JobAdapter,
    ParseError,
    TransportError,
    _safe_transport_error,
    build_collected_job,
    millis_to_iso,
    _str_or_empty,
)
from scripts.data_collection.contracts import CollectedJob


class MeituanAdapter(JobAdapter):
    """Adapter for Meituan Careers (meituan_careers)."""

    source_id: str = "meituan_careers"
    source_name: str = "Meituan Careers"

    _URL: str = "https://zhaopin.meituan.com/api/official/job/getJobList"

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
        page_size = 100
        max_pages = 200

        for page_no in range(1, max_pages + 1):
            if len(results) >= limit:
                break

            body = {
                "page": {"pageNo": page_no, "pageSize": page_size},
                "jobShareType": "1",
                "keywords": "",
                "cityList": [],
                "department": [],
                "jfJgList": [],
                "jobType": [{"code": "3", "subCode": []}],
                "typeCode": [],
                "specialCode": [],
            }

            req = AdapterRequest(
                source_id=self.source_id,
                stage="page",
                method="POST",
                url=self._URL,
                body=body,
                headers={
                    "Referer": "https://zhaopin.meituan.com/web/social",
                    "Origin": "https://zhaopin.meituan.com",
                },
                page=page_no,
            )

            try:
                payload = transport.fetch(req)
            except Exception as exc:
                raise _safe_transport_error(self.source_id, "page", page_no, exc) from exc

            if not isinstance(payload, dict):
                raise ParseError(
                    f"Meituan response must be dict, got {type(payload).__name__}",
                    source_id=self.source_id,
                    stage="page",
                )

            data = payload.get("data")
            if data is None:
                raise ParseError(
                    "Meituan response missing 'data' key",
                    source_id=self.source_id,
                    stage="page",
                )

            if not isinstance(data, dict):
                raise ParseError(
                    f"Meituan 'data' must be dict, got {type(data).__name__}",
                    source_id=self.source_id,
                    stage="page",
                )

            items = data.get("list")
            if items is None:
                raise ParseError(
                    "Meituan response 'data' missing 'list' key",
                    source_id=self.source_id,
                    stage="page",
                )

            if not isinstance(items, list):
                raise ParseError(
                    f"Meituan 'data.list' must be list, got {type(items).__name__}",
                    source_id=self.source_id,
                    stage="page",
                )

            if len(items) == 0:
                break

            for idx, item in enumerate(items):
                if not isinstance(item, dict):
                    raise ParseError(
                        f"Non-dict item at data.list[{idx}] on page {page_no}: {type(item).__name__}",
                        source_id=self.source_id,
                        stage="page",
                    )

                job = self._row_to_job(item, fetched_at=fetched_at)
                results.append(job)
                if len(results) >= limit:
                    break

            # Pagination termination: validate totalPage metadata FIRST
            page_info = data.get("page")
            if page_info is not None:
                if not isinstance(page_info, dict):
                    raise ParseError(
                        f"Meituan 'data.page' must be dict or None, got {type(page_info).__name__}",
                        source_id=self.source_id,
                        stage="page",
                    )
                total_page = page_info.get("totalPage")
                if total_page is not None:
                    # Reject float (non-integer numeric)
                    if isinstance(total_page, float):
                        raise ParseError(
                            f"Invalid totalPage (must be integer, got float): {total_page!r}",
                            source_id=self.source_id,
                            stage="page",
                        )
                    try:
                        tp_int = int(total_page)
                        # Reject bool (bool is subclass of int in Python)
                        if isinstance(total_page, bool):
                            raise ValueError("totalPage must not be bool")
                        if tp_int <= 0:
                            raise ParseError(
                                f"Invalid totalPage (must be positive): {total_page!r}",
                                source_id=self.source_id,
                                stage="page",
                            )
                        if tp_int > max_pages:
                            raise ParseError(
                                f"totalPage {tp_int} exceeds safety limit {max_pages}",
                                source_id=self.source_id,
                                stage="page",
                            )
                        if page_no >= tp_int:
                            break
                    except (ValueError, TypeError) as e:
                        raise ParseError(
                            f"Invalid totalPage metadata: {total_page!r}",
                            source_id=self.source_id,
                            stage="page",
                        ) from e

            # Universal fallback: incomplete page → no more pages
            if len(items) < page_size:
                break

        return results

    def _row_to_job(self, item: Dict[str, Any], *, fetched_at: str = "") -> CollectedJob:
        """Map Meituan item → CollectedJob — matches meituan_rows exactly."""
        city_names = [
            _str_or_empty(entry.get("name", ""))
            for entry in (item.get("cityList") or [])
            if isinstance(entry, dict)
        ]
        dept_names = [
            _str_or_empty(entry.get("name", ""))
            for entry in (item.get("department") or [])
            if isinstance(entry, dict)
        ]

        city = "|".join(city_names)
        category = _str_or_empty(item.get("jobFamily") or item.get("jobFamilyGroup") or "")
        responsibility = _str_or_empty(
            item.get("jobDuty") or item.get("desc") or ""
        )
        requirement = _str_or_empty(
            item.get("jobRequirement") or item.get("highLight") or item.get("otherInfo") or ""
        )
        updated_at = millis_to_iso(item.get("firstPostTime") or item.get("refreshTime"))
        job_union_id = _str_or_empty(item.get("jobUnionId", ""))
        # Old meituan_rows always constructs sourceUrl, even with empty jobUnionId
        source_url = f"https://zhaopin.meituan.com/web/position/detail?jobUnionId={job_union_id}"

        return build_collected_job(
            source=self.source_name,
            post_id=job_union_id,
            title=_str_or_empty(item.get("name", "")),
            company="Meituan",
            bg="|".join(dept_names),
            product="",
            category=category,
            country="China",
            province="",
            city=city,
            job_type=_str_or_empty(item.get("jobType", "")),
            work_years=_str_or_empty(item.get("workYear", "")),
            updated_at=updated_at,
            responsibility=responsibility,
            requirement=requirement,
            source_url=source_url,
            fetched_at=fetched_at,
            source_id=self.source_id,
        )
