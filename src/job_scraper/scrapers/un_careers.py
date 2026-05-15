"""UN Careers scraper using their public REST API."""

import logging
from typing import List
from urllib.parse import urljoin

from ..models import JobPosting
from ..config import ScraperConfig, DEFAULT_CONFIG
from ..utils import normalize_date, normalize_country, normalize_text, make_absolute_url
from .base import BaseScraper

logger = logging.getLogger(__name__)

UN_API_BASE = "https://careers.un.org/api/jobs"
UN_JOB_BASE = "https://careers.un.org/jobSearchDescription"
UN_PAGE_SIZE = 50
UN_MAX_PAGES = 4  # up to 200 jobs


class UNCareersScraper(BaseScraper):
    """Scraper for UN Careers portal using their public JSON API."""

    def __init__(self, config: ScraperConfig = DEFAULT_CONFIG):
        super().__init__(config)

    def scrape(self, source: dict) -> List[JobPosting]:
        """Scrape UN Careers job postings."""
        organization = source.get("organization", "United Nations")
        group = source.get("group", "UN")
        source_url = source.get("source_url", "https://careers.un.org/jobSearchDescription/search")

        jobs: List[JobPosting] = []

        try:
            jobs = self._scrape_api(organization, group, source_url)
        except Exception as e:
            logger.warning("UN Careers API failed: %s. Falling back to HTML.", e)
            self._errors.append(f"API error: {e}")
            try:
                jobs = self._scrape_html(source_url, organization, group)
            except Exception as e2:
                logger.error("UN Careers HTML fallback also failed: %s", e2)
                self._errors.append(f"HTML fallback error: {e2}")

        max_jobs = self.config.max_jobs_per_source
        if max_jobs:
            jobs = jobs[:max_jobs]

        logger.info("UN Careers: found %d jobs", len(jobs))
        return jobs

    def _scrape_api(self, organization: str, group: str, source_url: str) -> List[JobPosting]:
        """Use the UN Careers JSON API to fetch jobs with pagination."""
        jobs: List[JobPosting] = []

        for page_num in range(1, UN_MAX_PAGES + 1):
            url = (
                f"{UN_API_BASE}?language=en-US"
                f"&pageSize={UN_PAGE_SIZE}"
                f"&pageNum={page_num}"
            )
            logger.debug("Fetching UN API page %d: %s", page_num, url)

            try:
                resp = self._get(url)
                data = resp.json()
            except Exception as e:
                logger.warning("UN API page %d fetch failed: %s", page_num, e)
                break

            # Handle various response structures
            job_list = []
            if isinstance(data, list):
                job_list = data
            elif isinstance(data, dict):
                job_list = (
                    data.get("jobs")
                    or data.get("jobList")
                    or data.get("data")
                    or data.get("results")
                    or []
                )

            if not job_list:
                logger.debug("No more jobs at page %d", page_num)
                break

            for item in job_list:
                job = self._parse_api_job(item, organization, group, source_url)
                if job:
                    jobs.append(job)

            if len(job_list) < UN_PAGE_SIZE:
                # Last page
                break

        return jobs

    def _parse_api_job(self, item: dict, organization: str, group: str, source_url: str):
        """Parse a single job from the UN API response."""
        if not isinstance(item, dict):
            return None

        # Extract title - various field names used by UN API
        title = (
            item.get("jobnet_description")
            or item.get("title")
            or item.get("job_title")
            or item.get("jobTitle")
            or item.get("position_title")
            or ""
        )
        title = normalize_text(title)
        if not title:
            return None

        # Extract job ID / URL
        job_id = (
            item.get("jobnet_id")
            or item.get("id")
            or item.get("job_id")
            or item.get("jobId")
            or ""
        )
        if job_id:
            job_url = f"https://careers.un.org/jobSearchDescription/{job_id}/en"
        else:
            ext_path = item.get("url") or item.get("externalPath") or ""
            if ext_path:
                job_url = make_absolute_url("https://careers.un.org", ext_path)
            else:
                job_url = source_url

        # Location / duty station
        location = normalize_text(
            item.get("duty_station")
            or item.get("dutyStation")
            or item.get("location")
            or item.get("locationText")
            or ""
        )

        # Dates
        pub_date = normalize_date(
            item.get("publication_date")
            or item.get("publicationDate")
            or item.get("posted_date")
            or item.get("postedDate")
            or ""
        )
        deadline = normalize_date(
            item.get("closing_date")
            or item.get("closingDate")
            or item.get("deadline")
            or item.get("applicationDeadlineDate")
            or ""
        )

        # Contract type / category
        contract_type = normalize_text(
            item.get("contract_type")
            or item.get("contractType")
            or item.get("appointment_type")
            or item.get("job_category")
            or item.get("jobCategory")
            or ""
        )

        # Grade/level
        grade = normalize_text(
            item.get("grade")
            or item.get("level")
            or item.get("job_level")
            or item.get("jobLevel")
            or ""
        )

        # Department
        department = normalize_text(
            item.get("department")
            or item.get("org_unit")
            or item.get("orgUnit")
            or item.get("department_name")
            or ""
        )

        return self._make_job(
            organization=organization,
            organization_group=group,
            job_title=title,
            location=location or None,
            country=normalize_country(location) if location else None,
            contract_type=contract_type or None,
            grade_or_level=grade or None,
            department=department or None,
            publication_date=pub_date,
            deadline_date=deadline,
            job_url=job_url,
            source_url=source_url,
        )

    def _scrape_html(self, source_url: str, organization: str, group: str) -> List[JobPosting]:
        """Fallback HTML scraping of the UN Careers search page."""
        jobs: List[JobPosting] = []

        try:
            resp = self._get(source_url)
            soup = self._parse_html(resp.text)
        except Exception as e:
            logger.error("Failed to fetch UN Careers HTML: %s", e)
            return jobs

        # Try to find job rows in tables or list items
        rows = (
            soup.select("tr.job-row")
            or soup.select("tr[data-jobid]")
            or soup.select(".job-listing-item")
            or soup.select(".vacancy-item")
        )

        for row in rows:
            # Extract title and link
            link_el = row.select_one("a[href]")
            if not link_el:
                continue
            title = normalize_text(link_el.get_text())
            href = link_el.get("href", "")
            job_url = make_absolute_url("https://careers.un.org", href)

            # Location
            loc_el = row.select_one(".duty-station, .location, td:nth-child(3)")
            location = normalize_text(loc_el.get_text()) if loc_el else None

            # Deadline
            dl_el = row.select_one(".closing-date, .deadline, td:nth-child(4)")
            deadline = normalize_date(dl_el.get_text()) if dl_el else None

            job = self._make_job(
                organization=organization,
                organization_group=group,
                job_title=title,
                location=location,
                country=normalize_country(location) if location else None,
                deadline_date=deadline,
                job_url=job_url,
                source_url=source_url,
                status="partial",
            )
            if job:
                jobs.append(job)

        return jobs
