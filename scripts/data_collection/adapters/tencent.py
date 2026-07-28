"""DS-M02A TencentAdapter: two-stage Query → ByPostId, field mapping from crawl_tencent_jobs.py.

No real HTTP, no threads, no file I/O — uses injected AdapterTransport exclusively.
Skills use old crawl_tencent_jobs substring algorithm (not taxonomy regex) for
byte-level backward compatibility with existing Tencent-collected data.

Pagination uses Data.Count from first query response (matching old collect_all_posts),
not just `len(posts) < PAGE_SIZE`.
"""

from __future__ import annotations

from typing import Any, Dict, List

from scripts.data_collection.adapters.base import (
    AdapterError,
    AdapterRequest,
    AdapterTransport,
    JobAdapter,
    ParseError,
    TransportError,
    _safe_transport_error,
    _str_or_empty,
)
from scripts.data_collection.contracts import CollectedJob, LEGACY_JOB_FIELDS

# ── Old Tencent skills alias map (from crawl_tencent_jobs.py, which uses taxonomy.SKILL_ALIASES) ──
from scripts.job_taxonomy import SKILL_ALIASES as _TENCENT_SKILL_ALIASES


def _tencent_clean(value):
    """Old crawl_tencent_jobs.py::clean — \r→\n then collapse whitespace."""
    return " ".join(str(value or "").replace("\r", "\n").split())


def _tencent_extract_skills(text):
    """Old crawl_tencent_jobs.py::extract_skills — simple substring matching."""
    found = []
    lowered = text.lower()
    for canonical, aliases in _TENCENT_SKILL_ALIASES.items():
        for alias in aliases:
            if alias.lower() in lowered:
                found.append(canonical)
                break
    return found


def _tencent_job_url(row):
    """Old crawl_tencent_jobs.py::tencent_job_url."""
    return row.get("PostURL") or f"http://careers.tencent.com/jobdesc.html?postId={row.get('PostId', '')}"


class TencentAdapter(JobAdapter):
    """Adapter for Tencent Careers (tencent_careers)."""

    source_id: str = "tencent_careers"
    source_name: str = "Tencent Careers"

    _BASE: str = "https://careers.tencent.com/tencentcareer/api/post"

    def collect(
        self,
        transport: AdapterTransport,
        *,
        limit: int = 0,
        fetched_at: str = "",
    ) -> List[CollectedJob]:
        if limit <= 0:
            return []

        # ── Stage 1: Query — collect post IDs ───────────────────────────────
        post_ids: List[str] = []
        self._collect_post_ids(transport, limit, post_ids)

        if not post_ids:
            return []

        # ── Stage 2: Fetch details ──────────────────────────────────────────
        details: List[Dict[str, Any]] = []
        for pid in post_ids[:limit]:
            try:
                detail = self._fetch_detail(transport, pid)
                if detail:
                    details.append(detail)
            except AdapterError:
                raise
            except Exception as exc:
                raise _safe_transport_error(self.source_id, "detail", 0, exc) from exc

        # ── Build CollectedJobs ─────────────────────────────────────────────
        results: List[CollectedJob] = []
        for row in details[:limit]:
            job = self._row_to_job(row, fetched_at=fetched_at)
            results.append(job)
        return results

    # ── Internal: Query stage ──────────────────────────────────────────────

    def _collect_post_ids(
        self,
        transport: AdapterTransport,
        limit: int,
        post_ids: List[str],
    ) -> None:
        """Paginate Query endpoint, collect unique PostIds.

        Uses Data.Count from first response (matching old collect_all_posts)
        to determine total pages. Falls back to len(posts) < PAGE_SIZE termination
        when Count is missing.
        """
        seen: set = set(post_ids)
        page = 1
        total_count = None  # from first response Data.Count

        while len(seen) < limit:
            req = AdapterRequest(
                source_id=self.source_id,
                stage="query",
                method="GET",
                url=f"{self._BASE}/Query",
                params={
                    "timestamp": 1751467200000,
                    "pageIndex": page,
                    "pageSize": 20,
                    "language": "zh-cn",
                },
                page=page,
            )

            try:
                payload = transport.fetch(req)
            except Exception as exc:
                raise _safe_transport_error(self.source_id, "query", page, exc) from exc

            if not isinstance(payload, dict):
                raise ParseError(
                    f"Query response must be dict, got {type(payload).__name__}",
                    source_id=self.source_id,
                    stage="query",
                )

            data = payload.get("Data")
            if data is None:
                raise ParseError(
                    "Query response missing 'Data' key",
                    source_id=self.source_id,
                    stage="query",
                )

            if not isinstance(data, dict):
                raise ParseError(
                    f"'Data' must be dict, got {type(data).__name__}",
                    source_id=self.source_id,
                    stage="query",
                )

            # Old collect_all_posts: first page → extract Data.Count
            if page == 1:
                raw_count = data.get("Count")
                if raw_count is not None:
                    try:
                        cnt = int(raw_count)
                        if isinstance(raw_count, bool):
                            raise ValueError("Count must not be bool")
                        if cnt < 0:
                            raise ParseError(
                                f"Query Data.Count is negative: {cnt}",
                                source_id=self.source_id,
                                stage="query",
                            )
                        total_count = cnt
                    except ValueError as e:
                        raise ParseError(
                            f"Invalid Data.Count in query response: {raw_count!r}",
                            source_id=self.source_id,
                            stage="query",
                        ) from e

            posts = data.get("Posts")
            if posts is None:
                raise ParseError(
                    "Query response 'Data' missing 'Posts' key",
                    source_id=self.source_id,
                    stage="query",
                )

            if not isinstance(posts, list):
                raise ParseError(
                    f"'Posts' must be list, got {type(posts).__name__}",
                    source_id=self.source_id,
                    stage="query",
                )

            if len(posts) == 0:
                break

            for idx, post in enumerate(posts):
                if not isinstance(post, dict):
                    raise ParseError(
                        f"Non-dict item at Posts[{idx}] on page {page}: {type(post).__name__}",
                        source_id=self.source_id,
                        stage="query",
                    )
                pid = str(post.get("PostId") or "")
                if pid and pid not in seen:
                    seen.add(pid)
                    post_ids.append(pid)
                    if len(seen) >= limit:
                        break

            # Termination: use Count-based if available, else size-based
            if total_count is not None and len(post_ids) >= total_count:
                break

            if len(posts) < 20:
                break

            # Check Count-derived page limit
            if total_count is not None:
                current_page_size = len(posts)
                pages_fetched = page
                if pages_fetched * 20 >= total_count:
                    break

            page += 1

    # ── Internal: Detail stage ─────────────────────────────────────────────

    def _fetch_detail(self, transport: AdapterTransport, post_id: str) -> Dict[str, Any]:
        """Fetch single post detail via ByPostId."""
        req = AdapterRequest(
            source_id=self.source_id,
            stage="detail",
            method="GET",
            url=f"{self._BASE}/ByPostId",
            params={
                "timestamp": 1751467200000,
                "postId": post_id,
                "language": "zh-cn",
            },
        )

        try:
            payload = transport.fetch(req)
        except Exception as exc:
            raise _safe_transport_error(self.source_id, "detail", 0, exc) from exc

        if not isinstance(payload, dict):
            raise ParseError(
                f"Detail response must be dict, got {type(payload).__name__}",
                source_id=self.source_id,
                stage="detail",
            )

        data = payload.get("Data")
        if data is None:
            raise ParseError(
                "Detail response missing 'Data' key",
                source_id=self.source_id,
                stage="detail",
            )

        if not isinstance(data, dict):
            raise ParseError(
                f"Detail 'Data' must be dict, got {type(data).__name__}",
                source_id=self.source_id,
                stage="detail",
            )

        return data

    # ── Internal: row → CollectedJob ────────────────────────────────────────

    def _row_to_job(self, row: Dict[str, Any], *, fetched_at: str = "") -> CollectedJob:
        """Map a Tencent detail row to CollectedJob — matches write_outputs() exactly.

        Uses old crawl_tencent_jobs.py cleaning, skills, and URL semantics.
        """
        title_raw = row.get("RecruitPostName", "")
        responsibility_raw = row.get("Responsibility", "")
        requirement_raw = row.get("Requirement", "")

        # Skills: old text composition — \n-joined, old simple-substring extract
        skills_text = "\n".join([str(title_raw or ""), str(responsibility_raw or ""), str(requirement_raw or "")])
        skills = "|".join(_tencent_extract_skills(skills_text))

        # Fields with old clean() semantics
        post_id_clean = _tencent_clean(row.get("PostId", ""))
        title_clean = _tencent_clean(title_raw)
        company_clean = _tencent_clean(row.get("ComName", "")) or "Tencent"
        bg_clean = _tencent_clean(row.get("BGName", ""))
        product_clean = _tencent_clean(row.get("ProductName", ""))
        category_clean = _tencent_clean(row.get("CategoryName", ""))
        city_clean = _tencent_clean(row.get("LocationName", ""))
        work_years_clean = _tencent_clean(row.get("RequireWorkYearsName", ""))
        updated_clean = _tencent_clean(row.get("LastUpdateTime", ""))
        responsibility_clean = _tencent_clean(responsibility_raw)
        requirement_clean = _tencent_clean(requirement_raw)

        # URL: old tencent_job_url (always constructs, even with empty ID)
        source_url = _tencent_job_url(row)
        source_url_clean = _tencent_clean(source_url)

        row_dict = {
            "source": "Tencent Careers",
            "postId": post_id_clean,
            "title": title_clean,
            "company": company_clean,
            "bg": bg_clean,
            "product": product_clean,
            "category": category_clean,
            "country": "China",
            "province": "",
            "city": city_clean,
            "jobType": "full_time",
            "workYears": work_years_clean,
            "lastUpdateTime": updated_clean,
            "responsibility": responsibility_clean,
            "requirement": requirement_clean,
            "skills": skills,
            "sourceUrl": source_url_clean,
            "fetchedAt": str(fetched_at or ""),
        }
        from scripts.data_collection.contracts import ContractValidationError
        from scripts.data_collection.adapters.base import ContractError
        try:
            return CollectedJob.from_legacy_row(row_dict, allow_extra=False)
        except ContractValidationError as exc:
            raise ContractError(
                f"Row validation failed for source '{self.source_id}' postId={post_id_clean}: {exc}",
                source_id=self.source_id,
                stage="build",
            ) from exc
