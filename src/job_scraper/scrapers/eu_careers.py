"""EU/EPSO Careers scraper."""

import logging
from typing import List
from urllib.parse import urljoin

from ..models import JobPosting
from ..config import ScraperConfig, DEFAULT_CONFIG
from ..utils import normalize_date, normalize_country, normalize_text, make_absolute_url
from .base import BaseScraper

logger = logging.getLogger(__name__)

EU_CAREERS_URL = "https://epso.europa.eu/en/job-opportunities"
EU_OPEN_COMPETITIONS_URL = "https://epso.europa.eu/en/job-opportunities/open-competitions"


class EUCareersScraper(BaseScraper):
    """Scraper for EU/EPSO Careers portal."""

    def __init__(self, config: ScraperConfig = DEFAULT_CONFIG):
        super().__init__(config)

    def scrape(self, source: dict) -> List[JobPosting]:
        """Scrape EU Careers job postings."""
        organization = source.get("organization", "EU Careers")
        group = source.get("group", "European Union")
        source_url = source.get("source_url", EU_OPEN_COMPETITIONS_URL)

        jobs: List[JobPosting] = []

        # Try the main listings page
        urls_to_try = [source_url, EU_CAREERS_URL, EU_OPEN_COMPETITIONS_URL]
        seen_urls = set()

        for url in urls_to_try:
            if url in seen_urls:
                continue
            seen_urls.add(url)

            try:
                page_jobs = self._scrape_page(url, organization, group, source_url)
                if page_jobs:
                    jobs.extend(page_jobs)
                    break
            except Exception as e:
                logger.warning("EU Careers failed to scrape %s: %s", url, e)
                self._errors.append(f"Scrape error {url}: {e}")

        max_jobs = self.config.max_jobs_per_source
        if max_jobs:
            jobs = jobs[:max_jobs]

        logger.info("EU Careers: found %d jobs", len(jobs))
        return jobs

    def _scrape_page(self, url: str, organization: str, group: str, source_url: str) -> List[JobPosting]:
        """Scrape a single EPSO page for job listings."""
        resp = self._get(url)
        soup = self._parse_html(resp.text)
        jobs: List[JobPosting] = []

        # Try multiple CSS selector patterns used by EPSO
        selectors = [
            ".job-item",
            ".competition-item",
            ".ecl-content-item",
            "article.ecl-card",
            ".ecl-listing-item",
            "[class*='competition']",
            "[class*='job-listing']",
            ".views-row",
            "li.ecl-list__item",
            ".field-content",
        ]

        items = []
        for sel in selectors:
            found = soup.select(sel)
            if found:
                items = found
                logger.debug("EU Careers: using selector %r, found %d items", sel, len(found))
                break

        if not items:
            # Fallback: look for links in main content area
            main = soup.select_one("main, #main-content, .main-content, article")
            if main:
                items = main.select("li, article, div.item")

        for item in items:
            job = self._parse_item(item, organization, group, source_url, url)
            if job:
                jobs.append(job)

        # If still no jobs, try extracting all job-like links
        if not jobs:
            jobs = self._extract_job_links(soup, organization, group, source_url, url)

        return jobs

    def _parse_item(self, item, organization: str, group: str, source_url: str, base_url: str):
        """Parse a single job item element."""
        # Get title from heading or link
        title_el = (
            item.select_one("h1, h2, h3, h4, .title, .job-title, .competition-title, [class*='title']")
        )
        link_el = item.select_one("a[href]")

        if not title_el and not link_el:
            return None

        title = normalize_text(
            (title_el or link_el).get_text() if (title_el or link_el) else ""
        )
        if not title or len(title) < 5:
            return None

        # Build URL
        href = link_el.get("href", "") if link_el else ""
        job_url = make_absolute_url(base_url, href) if href else source_url

        # Deadline / closing date
        deadline_el = item.select_one(
            ".deadline, .closing-date, [class*='deadline'], [class*='closing'], time"
        )
        deadline = None
        if deadline_el:
            dt_attr = deadline_el.get("datetime") or deadline_el.get_text()
            deadline = normalize_date(dt_attr)

        # Reference number / institution
        ref_el = item.select_one(".reference, .institution, [class*='ref'], [class*='institution']")
        department = normalize_text(ref_el.get_text()) if ref_el else None

        # Contract type / grade
        contract_el = item.select_one(".grade, .contract, [class*='grade'], [class*='contract']")
        contract_type = normalize_text(contract_el.get_text()) if contract_el else None

        return self._make_job(
            organization=organization,
            organization_group=group,
            job_title=title,
            location="Brussels, Belgium",
            country="Belgium",
            contract_type=contract_type,
            department=department,
            deadline_date=deadline,
            job_url=job_url,
            source_url=source_url,
            status="partial",
        )

    def _extract_job_links(
        self, soup, organization: str, group: str, source_url: str, base_url: str
    ) -> List[JobPosting]:
        """Fallback: extract job-related links from the page."""
        jobs: List[JobPosting] = []
        keywords = {"competition", "job", "vacancy", "post", "official", "assistant", "administrator"}

        seen = set()
        for a in soup.select("a[href]"):
            href = a.get("href", "")
            text = normalize_text(a.get_text())
            if not text or len(text) < 10:
                continue
            # Only follow links that look like job postings
            text_lower = text.lower()
            if not any(kw in text_lower for kw in keywords):
                continue
            job_url = make_absolute_url(base_url, href)
            if job_url in seen:
                continue
            seen.add(job_url)

            job = self._make_job(
                organization=organization,
                organization_group=group,
                job_title=text[:200],
                location="Brussels, Belgium",
                country="Belgium",
                job_url=job_url,
                source_url=source_url,
                status="partial",
            )
            if job:
                jobs.append(job)

        return jobs
