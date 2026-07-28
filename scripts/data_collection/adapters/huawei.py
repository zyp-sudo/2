"""DS-M02A HuaweiAdapter: GET career.huawei.com, result parsing, city extraction, pagination.

Matches crawl_jobs_100k.py::huawei_rows semantics exactly.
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
    extract_city_parts,
    _str_or_empty,
)
from scripts.data_collection.contracts import CollectedJob


class HuaweiAdapter(JobAdapter):
    """Adapter for Huawei Careers (huawei_careers)."""

    source_id: str = "huawei_careers"
    source_name: str = "Huawei Careers"

    _BASE: str = "https://career.huawei.com/reccampportal/services/portal/portalpub/getJob/newHr/page"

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
        max_pages = 100

        for page_no in range(1, max_pages + 1):
            if len(results) >= limit:
                break

            req = AdapterRequest(
                source_id=self.source_id,
                stage="page",
                method="GET",
                url=f"{self._BASE}/{page_size}/{page_no}",
                params={
                    "jobType": "1",
                    "orderBy": "P_COUNT_DESC",
                    "language": "zh_CN",
                    "reqTime": 1751467200000,
                },
                page=page_no,
            )

            try:
                payload = transport.fetch(req)
            except Exception as exc:
                raise _safe_transport_error(self.source_id, "page", page_no, exc) from exc

            if not isinstance(payload, dict):
                raise ParseError(
                    f"Huawei response must be dict, got {type(payload).__name__}",
                    source_id=self.source_id,
                    stage="page",
                )

            items = payload.get("result")
            if items is None:
                raise ParseError(
                    "Huawei response missing 'result' key",
                    source_id=self.source_id,
                    stage="page",
                )

            if not isinstance(items, list):
                raise ParseError(
                    f"Huawei 'result' must be list, got {type(items).__name__}",
                    source_id=self.source_id,
                    stage="page",
                )

            if len(items) == 0:
                break

            for idx, item in enumerate(items):
                if not isinstance(item, dict):
                    raise ParseError(
                        f"Non-dict item at result[{idx}] on page {page_no}: {type(item).__name__}",
                        source_id=self.source_id,
                        stage="page",
                    )

                job = self._row_to_job(item, fetched_at=fetched_at)
                results.append(job)
                if len(results) >= limit:
                    break

            # Pagination termination: validate totalPages metadata FIRST
            page_vo = payload.get("pageVO")
            if page_vo is not None:
                if not isinstance(page_vo, dict):
                    raise ParseError(
                        f"Huawei 'pageVO' must be dict or None, got {type(page_vo).__name__}",
                        source_id=self.source_id,
                        stage="page",
                    )
                total_pages = page_vo.get("totalPages")
                if total_pages is not None:
                    # Reject float (non-integer numeric)
                    if isinstance(total_pages, float):
                        raise ParseError(
                            f"Invalid totalPages (must be integer, got float): {total_pages!r}",
                            source_id=self.source_id,
                            stage="page",
                        )
                    try:
                        tp_int = int(total_pages)
                        if isinstance(total_pages, bool):
                            raise ValueError("totalPages must not be bool")
                        if tp_int <= 0:
                            raise ParseError(
                                f"Invalid totalPages (must be positive): {total_pages!r}",
                                source_id=self.source_id,
                                stage="page",
                            )
                        if tp_int > max_pages:
                            raise ParseError(
                                f"totalPages {tp_int} exceeds safety limit {max_pages}",
                                source_id=self.source_id,
                                stage="page",
                            )
                        if page_no >= tp_int:
                            break
                    except (ValueError, TypeError) as e:
                        raise ParseError(
                            f"Invalid totalPages metadata: {total_pages!r}",
                            source_id=self.source_id,
                            stage="page",
                        ) from e

            # Universal fallback: incomplete page → no more pages
            if len(items) < page_size:
                break

        return results

    def _row_to_job(self, item: Dict[str, Any], *, fetched_at: str = "") -> CollectedJob:
        """Map Huawei item → CollectedJob — matches huawei_rows exactly."""
        province, city = extract_city_parts(item.get("jobArea") or item.get("jobAddress", ""))
        title = _str_or_empty(
            item.get("jobname") or item.get("nameCn") or item.get("externalJobName") or ""
        )
        post_id = _str_or_empty(
            item.get("positionReqCode") or item.get("advertisementCode") or item.get("jobId") or ""
        )
        # Old huawei_rows always constructs sourceUrl with all parameters
        job_id = _str_or_empty(item.get("jobId", ""))
        data_source = _str_or_empty(item.get("dataSource", ""))
        source_url = (
            f"https://career.huawei.com/reccampportal/portal5/social-recruitment-detail.html?"
            f"jobId={job_id}&dataSource={data_source}"
        )

        return build_collected_job(
            source=self.source_name,
            post_id=post_id,
            title=title,
            company="Huawei",
            bg=_str_or_empty(item.get("deptName", "")),
            product="",
            category=_str_or_empty(item.get("jobFamilyName") or item.get("categoryName") or ""),
            country="China",
            province=province,
            city=city,
            job_type=_str_or_empty(item.get("jobType", "")),
            work_years=_str_or_empty(item.get("workYear", "")),
            updated_at=_str_or_empty(item.get("releaseDate") or item.get("creationDate") or ""),
            responsibility=_str_or_empty(item.get("mainBusiness", "")),
            requirement=_str_or_empty(item.get("jobRequire", "")),
            source_url=source_url,
            fetched_at=fetched_at,
            source_id=self.source_id,
        )
