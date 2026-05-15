"""Workday ATS scraper for organizations using Workday."""

import json
import logging
import re
from typing import List, Optional, Tuple
from urllib.parse import urlparse

from ..models import JobPosting
from ..config import ScraperConfig, DEFAULT_CONFIG
from ..utils import normalize_date, normalize_country, normalize_text, make_absolute_url
from .base import BaseScraper

logger = logging.getLogger(__name__)

WORKDAY_PAGE_SIZE = 20
WORKDAY_MAX_PAGES = 10  # up to 200 jobs


class WorkdayScraper(BaseScraper):
    """Scraper for organizations using Workday ATS."""

    def __init__(self, config: ScraperConfig = DEFAULT_CONFIG):
        super().__init__(config)

    def scrape(self, source: dict) -> List[JobPosting]:
        """Scrape Workday job postings."""
        organization = source.get("organization", "Unknown")
        group = source.get("group", "Unknown")
        source_url = source.get("source_url", "")

        jobs: List[JobPosting] = []

        # Try to detect Workday URL and extract tenant
        api_info = self._detect_workday(source_url)
        if api_info:
            base_url, tenant = api_info
            try:
                jobs = self._scrape_api(base_url, tenant, organization, group, source_url)
            except Exception as e:
                logger.warning("Workday API failed for %s: %s. Falling back to HTML.", organization, e)
                self._errors.append(f"Workday API error: {e}")
                try:
                    jobs = self._scrape_html(source_url, organization, group)
                except Exception as e2:
                    logger.error("Workday HTML fallback failed: %s", e2)
                    self._errors.append(f"Workday HTML error: {e2}")
        else:
            logger.warning("Could not detect Workday URL pattern for: %s", source_url)
            try:
                jobs = self._scrape_html(source_url, organization, group)
            except Exception as e:
                logger.error("Workday HTML scrape failed: %s", e)
                self._errors.append(f"Workday HTML error: {e}")

        max_jobs = self.config.max_jobs_per_source
        if max_jobs:
            jobs = jobs[:max_jobs]

        logger.info("%s (Workday): found %d jobs", organization, len(jobs))
        return jobs

    def _detect_workday(self, url: str) -> Optional[Tuple[str, str]]:
        """
        Detect if a URL is a Workday instance and extract base + tenant.
        Workday URLs: https://<company>.wd<N>.myworkdayjobs.com/en-US/<tenant>
        """
        parsed = urlparse(url)
        hostname = parsed.hostname or ""

        # Check for myworkdayjobs.com domain
        if "myworkdayjobs.com" in hostname:
            # Extract tenant from path: /en-US/<tenant>/...
            path_parts = [p for p in parsed.path.split("/") if p]
            # Skip locale part (e.g., "en-US")
            tenant = None
            for part in path_parts:
                if re.match(r"^[a-z]{2}-[A-Z]{2}$", part):
                    continue
                tenant = part
                break

            if tenant:
                base_url = f"{parsed.scheme}://{hostname}"
                return base_url, tenant

        return None

    def _scrape_api(
        self, base_url: str, tenant: str, organization: str, group: str, source_url: str
    ) -> List[JobPosting]:
        """Use Workday's public JSON API to fetch jobs."""
        jobs: List[JobPosting] = []
        api_endpoint = f"{base_url}/wday/cxs/{tenant}/jobs"

        for page in range(WORKDAY_MAX_PAGES):
            offset = page * WORKDAY_PAGE_SIZE
            payload = {
                "limit": WORKDAY_PAGE_SIZE,
                "offset": offset,
                "searchText": "",
                "locations": [],
            }

            logger.debug("Workday API %s offset=%d", api_endpoint, offset)

            try:
                resp = self._post(
                    api_endpoint,
                    json=payload,
                    headers={"Content-Type": "application/json", "Accept": "application/json"},
                )
                data = resp.json()
            except Exception as e:
                logger.warning("Workday API page offset=%d failed: %s", offset, e)
                break

            job_list = data.get("jobPostings", [])
            if not job_list:
                break

            for item in job_list:
                job = self._parse_api_job(item, base_url, tenant, organization, group, source_url)
                if job:
                    jobs.append(job)

            total = data.get("total", 0)
            if offset + WORKDAY_PAGE_SIZE >= total:
                break

        return jobs

    def _parse_api_job(
        self,
        item: dict,
        base_url: str,
        tenant: str,
        organization: str,
        group: str,
        source_url: str,
    ) -> Optional[JobPosting]:
        """Parse a single Workday API job response."""
        if not isinstance(item, dict):
            return None

        title = normalize_text(item.get("title") or item.get("jobTitle") or "")
        if not title:
            return None

        # Build job URL from externalPath
        ext_path = item.get("externalPath") or item.get("bulletFields", [None])[0] or ""
        if ext_path:
            job_url = make_absolute_url(base_url, ext_path)
        else:
            job_url = source_url

        location = normalize_text(
            item.get("locationsText") or item.get("location") or item.get("primaryLocation") or ""
        )

        pub_date = normalize_date(
            item.get("postedOnDate") or item.get("publishedDate") or item.get("startDate") or ""
        )
        deadline = normalize_date(
            item.get("closedDate") or item.get("endDate") or item.get("expiryDate") or ""
        )

        job_type = normalize_text(item.get("jobType") or item.get("employmentType") or "")
        job_family = normalize_text(item.get("jobFamily") or item.get("category") or "")

        return self._make_job(
            organization=organization,
            organization_group=group,
            job_title=title,
            location=location or None,
            country=normalize_country(location) if location else None,
            contract_type=job_type or None,
            department=job_family or None,
            publication_date=pub_date,
            deadline_date=deadline,
            job_url=job_url,
            source_url=source_url,
        )

    def _scrape_html(self, source_url: str, organization: str, group: str) -> List[JobPosting]:
        """HTML fallback for Workday pages."""
        jobs: List[JobPosting] = []

        try:
            resp = self._get(source_url)
            soup = self._parse_html(resp.text)
        except Exception as e:
            logger.error("Workday HTML fetch failed: %s", e)
            return jobs

        # Workday embeds job data in JSON within script tags
        for script in soup.find_all("script"):
            script_text = script.string or ""
            if "jobPostings" in script_text:
                try:
                    # Try to extract JSON from script
                    match = re.search(r'\{.*"jobPostings".*\}', script_text, re.DOTALL)
                    if match:
                        data = json.loads(match.group(0))
                        for item in data.get("jobPostings", []):
                            job = self._parse_api_job(
                                item, "", "", organization, group, source_url
                            )
                            if job:
                                jobs.append(job)
                        if jobs:
                            return jobs
                except Exception:
                    pass

        # Generic link extraction fallback
        selectors = [
            "li[class*='job']",
            "div[class*='job-posting']",
            "article",
            ".wd-item",
        ]
        for sel in selectors:
            items = soup.select(sel)
            if items:
                for item in items:
                    link = item.select_one("a[href]")
                    if not link:
                        continue
                    title = normalize_text(link.get_text())
                    if not title or len(title) < 5:
                        continue
                    href = link.get("href", "")
                    job_url = make_absolute_url(source_url, href)
                    job = self._make_job(
                        organization=organization,
                        organization_group=group,
                        job_title=title,
                        job_url=job_url,
                        source_url=source_url,
                        status="partial",
                    )
                    if job:
                        jobs.append(job)
                if jobs:
                    break

        return jobs
