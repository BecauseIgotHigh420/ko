"""SAP SuccessFactors scraper."""

import logging
import re
from typing import List

from ..models import JobPosting
from ..config import ScraperConfig, DEFAULT_CONFIG
from ..utils import normalize_date, normalize_country, normalize_text, make_absolute_url
from .base import BaseScraper

logger = logging.getLogger(__name__)


class SuccessFactorsScraper(BaseScraper):
    """
    Scraper for organizations using SAP SuccessFactors ATS.

    SuccessFactors API requires authentication for full access.
    This scraper uses HTML scraping of the public-facing career portal.
    """

    def __init__(self, config: ScraperConfig = DEFAULT_CONFIG):
        super().__init__(config)

    def scrape(self, source: dict) -> List[JobPosting]:
        """Scrape SuccessFactors job postings via HTML."""
        organization = source.get("organization", "Unknown")
        group = source.get("group", "Unknown")
        source_url = source.get("source_url", "")

        jobs: List[JobPosting] = []

        try:
            jobs = self._scrape_html(source_url, organization, group)
        except Exception as e:
            logger.warning(
                "SuccessFactors scraping failed for %s: %s. "
                "Note: SuccessFactors API requires authentication; HTML-only mode.",
                organization,
                e,
            )
            self._errors.append(
                f"SuccessFactors HTML error for {organization}: {e}. "
                "Full API access requires authentication which is not supported."
            )

        max_jobs = self.config.max_jobs_per_source
        if max_jobs:
            jobs = jobs[:max_jobs]

        logger.info("%s (SuccessFactors): found %d jobs", organization, len(jobs))
        return jobs

    def _scrape_html(self, source_url: str, organization: str, group: str) -> List[JobPosting]:
        """Scrape the public SuccessFactors career portal HTML."""
        jobs: List[JobPosting] = []

        try:
            resp = self._get(source_url)
            soup = self._parse_html(resp.text)
        except Exception as e:
            logger.error("Failed to fetch SuccessFactors page: %s", e)
            self._errors.append(str(e))
            return jobs

        # SuccessFactors job listing selectors
        selectors = [
            "tr.jobResultItem",
            "div.jobListing",
            ".sapCareerJobItem",
            "[class*='jobItem']",
            "[class*='job-item']",
            "table.jobTable tr",
            ".result-item",
            "li.job",
        ]

        items = []
        for sel in selectors:
            found = soup.select(sel)
            if len(found) > 1:  # Need at least 2 to be a real listing
                items = found
                logger.debug("SuccessFactors: using selector %r, found %d items", sel, len(found))
                break

        for item in items:
            job = self._parse_item(item, organization, group, source_url)
            if job:
                jobs.append(job)

        if not jobs:
            # Fallback: look for job links in the page
            jobs = self._extract_job_links(soup, organization, group, source_url)

        return jobs

    def _parse_item(self, item, organization: str, group: str, source_url: str):
        """Parse a single job item from SuccessFactors HTML."""
        link_el = item.select_one("a[href]")
        if not link_el:
            return None

        title = normalize_text(link_el.get_text())
        if not title or len(title) < 5:
            return None

        href = link_el.get("href", "")
        job_url = make_absolute_url(source_url, href)

        # Location
        loc_el = item.select_one(".jobLocation, .location, td.location, [class*='location']")
        location = normalize_text(loc_el.get_text()) if loc_el else None

        # Dates
        date_el = item.select_one(
            ".jobOpeningDate, .posting-date, .date, [class*='date'], [class*='deadline']"
        )
        pub_date = normalize_date(date_el.get_text()) if date_el else None

        # Category
        cat_el = item.select_one(".jobCategory, .category, [class*='category']")
        contract_type = normalize_text(cat_el.get_text()) if cat_el else None

        return self._make_job(
            organization=organization,
            organization_group=group,
            job_title=title,
            location=location,
            country=normalize_country(location) if location else None,
            contract_type=contract_type,
            publication_date=pub_date,
            job_url=job_url,
            source_url=source_url,
            status="partial",
        )

    def _extract_job_links(
        self, soup, organization: str, group: str, source_url: str
    ) -> List[JobPosting]:
        """Extract job links from page as fallback."""
        jobs: List[JobPosting] = []
        keywords = {
            "job", "vacancy", "career", "position", "opening", "post",
            "officer", "consultant", "analyst", "manager", "specialist",
        }
        seen = set()

        for a in soup.select("a[href]"):
            href = a.get("href", "")
            text = normalize_text(a.get_text())
            if not text or len(text) < 10 or len(text) > 300:
                continue
            text_lower = text.lower()
            href_lower = href.lower()
            if not any(kw in text_lower or kw in href_lower for kw in keywords):
                continue
            # Avoid navigation links
            if any(nav in text_lower for nav in ["home", "about", "contact", "login", "register"]):
                continue
            job_url = make_absolute_url(source_url, href)
            if job_url in seen:
                continue
            seen.add(job_url)

            job = self._make_job(
                organization=organization,
                organization_group=group,
                job_title=text[:200],
                job_url=job_url,
                source_url=source_url,
                status="partial",
            )
            if job:
                jobs.append(job)

        return jobs
