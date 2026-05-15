"""Generic HTML scraper with heuristic job detection."""

import json
import logging
import re
from typing import List, Optional
from urllib.parse import urlparse

from ..models import JobPosting
from ..config import ScraperConfig, DEFAULT_CONFIG
from ..utils import normalize_date, normalize_country, normalize_text, make_absolute_url
from .base import BaseScraper

logger = logging.getLogger(__name__)

# CSS selectors to try for job listings (ordered by specificity)
JOB_SELECTORS = [
    # Specific job-related selectors
    ".job-listing",
    ".job-list-item",
    ".job-item",
    ".vacancy",
    ".vacancy-item",
    ".career-item",
    ".position-item",
    ".posting",
    ".post-item",
    # Data-attribute based
    "[data-job-id]",
    "[data-vacancy-id]",
    "[data-position-id]",
    # Class contains
    "[class*='job-row']",
    "[class*='vacancy-row']",
    "[class*='job-result']",
    # Table rows
    "table.jobs tbody tr",
    "table.vacancies tbody tr",
    "table.career tbody tr",
    # List items
    "ul.jobs li",
    "ul.vacancies li",
    "ul.careers li",
    # Article tags
    "article.job",
    "article.vacancy",
    # Generic article/li with links
    "article",
    "li",
]

# Keywords indicating job-related content
JOB_KEYWORDS = {
    "job", "vacancy", "career", "position", "post", "opening", "officer",
    "consultant", "analyst", "manager", "specialist", "director", "coordinator",
    "adviser", "expert", "associate", "intern", "fellowship", "secondment",
    "professional", "engineer", "scientist", "researcher",
}

# Keywords to exclude (navigation, headers, etc.)
EXCLUDE_KEYWORDS = {
    "home", "about", "contact", "login", "register", "subscribe", "newsletter",
    "privacy", "policy", "terms", "sitemap", "cookie", "faq", "help",
    "share", "print", "email", "tweet", "facebook", "twitter", "linkedin",
}


class GenericHTMLScraper(BaseScraper):
    """
    Heuristic HTML scraper that tries multiple strategies to find job listings.

    Strategy order:
    1. JSON-LD structured data (JobPosting schema)
    2. Common CSS selectors
    3. Keyword-based link extraction
    """

    def __init__(self, config: ScraperConfig = DEFAULT_CONFIG):
        super().__init__(config)

    def scrape(self, source: dict) -> List[JobPosting]:
        """Scrape job postings from a generic HTML page."""
        organization = source.get("organization", "Unknown")
        group = source.get("group", "Unknown")
        source_url = source.get("source_url", "")
        api_url = source.get("api_url")

        jobs: List[JobPosting] = []

        # Try API URL first if provided
        urls_to_try = []
        if api_url:
            urls_to_try.append(api_url)
        urls_to_try.append(source_url)

        for url in urls_to_try:
            if not url:
                continue
            try:
                page_jobs = self._scrape_url(url, organization, group, source_url)
                if page_jobs:
                    jobs.extend(page_jobs)
                    break
            except Exception as e:
                logger.warning("GenericHTML failed for %s (%s): %s", organization, url, e)
                self._errors.append(f"Error scraping {url}: {e}")

        max_jobs = self.config.max_jobs_per_source
        if max_jobs:
            jobs = jobs[:max_jobs]

        logger.info("%s (generic): found %d jobs", organization, len(jobs))
        return jobs

    def _scrape_url(self, url: str, organization: str, group: str, source_url: str) -> List[JobPosting]:
        """Attempt to scrape jobs from a URL using multiple strategies."""
        # First try if it's a JSON API
        jobs = self._try_json_api(url, organization, group, source_url)
        if jobs:
            return jobs

        # Fetch HTML
        resp = self._get(url)
        html = resp.text
        soup = self._parse_html(html)

        # Strategy 1: JSON-LD structured data
        jobs = self._extract_jsonld(soup, organization, group, source_url, url)
        if jobs:
            logger.debug("Found %d jobs via JSON-LD for %s", len(jobs), organization)
            return jobs

        # Strategy 2: CSS selectors
        jobs = self._extract_css(soup, organization, group, source_url, url)
        if jobs:
            logger.debug("Found %d jobs via CSS selectors for %s", len(jobs), organization)
            return jobs

        # Strategy 3: Keyword link extraction
        jobs = self._extract_links(soup, organization, group, source_url, url)
        if jobs:
            logger.debug("Found %d jobs via link extraction for %s", len(jobs), organization)

        return jobs

    def _try_json_api(self, url: str, organization: str, group: str, source_url: str) -> List[JobPosting]:
        """Try to fetch URL as a JSON API endpoint."""
        try:
            resp = self._get(url, headers={"Accept": "application/json"})
            content_type = ""
            if hasattr(resp, "headers"):
                content_type = resp.headers.get("Content-Type", "")

            if "application/json" in content_type or url.endswith(".json"):
                data = resp.json()
                return self._parse_json_response(data, organization, group, source_url)
        except Exception:
            pass
        return []

    def _parse_json_response(self, data, organization: str, group: str, source_url: str) -> List[JobPosting]:
        """Parse a generic JSON response looking for job data."""
        jobs: List[JobPosting] = []

        # Handle list directly
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            # Try common keys
            items = (
                data.get("jobs")
                or data.get("jobList")
                or data.get("vacancies")
                or data.get("results")
                or data.get("data")
                or data.get("items")
                or []
            )
        else:
            return jobs

        for item in items:
            if not isinstance(item, dict):
                continue
            title = normalize_text(
                item.get("title") or item.get("job_title") or item.get("name") or ""
            )
            if not title:
                continue

            job_url = (
                item.get("url") or item.get("link") or item.get("href")
                or item.get("job_url") or source_url
            )
            if not job_url.startswith("http"):
                job_url = make_absolute_url(source_url, job_url)

            location = normalize_text(
                item.get("location") or item.get("duty_station") or item.get("city") or ""
            )
            deadline = normalize_date(
                item.get("deadline") or item.get("closing_date") or item.get("expire_date") or ""
            )
            pub_date = normalize_date(
                item.get("published") or item.get("posted_date") or item.get("date") or ""
            )
            contract = normalize_text(
                item.get("contract_type") or item.get("type") or item.get("employment_type") or ""
            )

            job = self._make_job(
                organization=organization,
                organization_group=group,
                job_title=title,
                location=location or None,
                country=normalize_country(location) if location else None,
                contract_type=contract or None,
                publication_date=pub_date,
                deadline_date=deadline,
                job_url=job_url,
                source_url=source_url,
                status="partial",
            )
            if job:
                jobs.append(job)

        return jobs

    def _extract_jsonld(self, soup, organization: str, group: str, source_url: str, base_url: str) -> List[JobPosting]:
        """Extract jobs from JSON-LD structured data."""
        jobs: List[JobPosting] = []

        for script in soup.find_all("script", type="application/ld+json"):
            if not script.string:
                continue
            try:
                data = json.loads(script.string)
            except json.JSONDecodeError:
                continue

            # Handle array or single object
            if isinstance(data, list):
                items = data
            else:
                items = [data]

            for item in items:
                if not isinstance(item, dict):
                    continue

                # Check @type
                item_type = item.get("@type", "")
                if isinstance(item_type, list):
                    item_type = " ".join(item_type)

                if "JobPosting" in item_type:
                    job = self._parse_jsonld_job(item, organization, group, source_url, base_url)
                    if job:
                        jobs.append(job)
                elif "ItemList" in item_type:
                    # ItemList containing job postings
                    for el in item.get("itemListElement", []):
                        if isinstance(el, dict) and "JobPosting" in el.get("@type", ""):
                            job = self._parse_jsonld_job(el, organization, group, source_url, base_url)
                            if job:
                                jobs.append(job)

        return jobs

    def _parse_jsonld_job(self, item: dict, organization: str, group: str, source_url: str, base_url: str) -> Optional[JobPosting]:
        """Parse a single JSON-LD JobPosting item."""
        title = normalize_text(item.get("title") or item.get("name") or "")
        if not title:
            return None

        job_url = item.get("url") or item.get("sameAs") or source_url
        if not job_url.startswith("http"):
            job_url = make_absolute_url(base_url, job_url)

        # Location
        location_obj = item.get("jobLocation")
        location = None
        country = None
        if isinstance(location_obj, dict):
            addr = location_obj.get("address", {})
            if isinstance(addr, dict):
                city = addr.get("addressLocality", "")
                region = addr.get("addressRegion", "")
                ctry = addr.get("addressCountry", "")
                location = normalize_text(", ".join(filter(None, [city, region, ctry])))
                country = normalize_text(ctry) if ctry else normalize_country(location)
            elif isinstance(addr, str):
                location = normalize_text(addr)
                country = normalize_country(location)
        elif isinstance(location_obj, str):
            location = normalize_text(location_obj)
            country = normalize_country(location)

        deadline = normalize_date(
            item.get("validThrough") or item.get("applicationDeadline") or ""
        )
        pub_date = normalize_date(item.get("datePosted") or "")

        contract = normalize_text(item.get("employmentType") or "")

        description = item.get("description") or ""
        if isinstance(description, str):
            description = normalize_text(description[:300]) if description else None

        hiring_org = item.get("hiringOrganization")
        if isinstance(hiring_org, dict):
            org_name = hiring_org.get("name", organization)
        else:
            org_name = organization

        return self._make_job(
            organization=org_name,
            organization_group=group,
            job_title=title,
            location=location,
            country=country,
            contract_type=contract or None,
            deadline_date=deadline,
            publication_date=pub_date,
            job_url=job_url,
            source_url=source_url,
            raw_description_short=description,
        )

    def _extract_css(self, soup, organization: str, group: str, source_url: str, base_url: str) -> List[JobPosting]:
        """Try common CSS selectors to find job listings."""
        for selector in JOB_SELECTORS:
            try:
                items = soup.select(selector)
            except Exception:
                continue

            if not items:
                continue

            # Filter out items that are too short or lack links
            valid_items = []
            for item in items:
                link = item.select_one("a[href]")
                text = normalize_text(item.get_text())
                if link and text and len(text) >= 10:
                    valid_items.append(item)

            if len(valid_items) >= 2:  # Need at least 2 matching items to be a listing
                jobs = []
                for item in valid_items:
                    job = self._parse_css_item(item, organization, group, source_url, base_url)
                    if job:
                        jobs.append(job)
                if jobs:
                    return jobs

        return []

    def _parse_css_item(self, item, organization: str, group: str, source_url: str, base_url: str) -> Optional[JobPosting]:
        """Parse a job from a CSS-selected element."""
        # Find the best title element
        title_el = item.select_one(
            "h1, h2, h3, h4, h5, "
            ".title, .job-title, .vacancy-title, .position-title, "
            "[class*='title'], [class*='heading']"
        )
        link_el = item.select_one("a[href]")

        if not title_el and not link_el:
            return None

        title_source = title_el or link_el
        title = normalize_text(title_source.get_text())
        if not title or len(title) < 5:
            return None

        # Ensure title looks like a job (not navigation)
        title_lower = title.lower()
        if any(kw in title_lower for kw in EXCLUDE_KEYWORDS) and not any(kw in title_lower for kw in JOB_KEYWORDS):
            return None

        href = link_el.get("href", "") if link_el else ""
        job_url = make_absolute_url(base_url, href) if href else source_url

        # Location
        loc_el = item.select_one(
            ".location, .duty-station, .city, .country, "
            "[class*='location'], [class*='duty'], [class*='country']"
        )
        location = normalize_text(loc_el.get_text()) if loc_el else None

        # Deadline
        dl_el = item.select_one(
            ".deadline, .closing-date, .expiry, time, "
            "[class*='deadline'], [class*='closing'], [class*='date']"
        )
        deadline = None
        if dl_el:
            dt_str = dl_el.get("datetime") or dl_el.get_text()
            deadline = normalize_date(dt_str)

        # Contract type
        ct_el = item.select_one(
            ".contract-type, .employment-type, .type, "
            "[class*='contract'], [class*='type']"
        )
        contract_type = normalize_text(ct_el.get_text()) if ct_el else None

        return self._make_job(
            organization=organization,
            organization_group=group,
            job_title=title,
            location=location,
            country=normalize_country(location) if location else None,
            contract_type=contract_type,
            deadline_date=deadline,
            job_url=job_url,
            source_url=source_url,
            status="partial",
        )

    def _extract_links(self, soup, organization: str, group: str, source_url: str, base_url: str) -> List[JobPosting]:
        """Extract job-like links from the page as a last resort."""
        jobs: List[JobPosting] = []
        seen = set()

        # Look in the main content area first
        main = soup.select_one(
            "main, #main-content, #content, .main-content, "
            ".content, article, #jobs, .jobs, #vacancies, .vacancies"
        )
        search_scope = main if main else soup

        for a in search_scope.select("a[href]"):
            href = a.get("href", "")
            text = normalize_text(a.get_text())

            if not text or len(text) < 10 or len(text) > 250:
                continue

            text_lower = text.lower()
            href_lower = href.lower()

            # Must contain job keyword (in text or URL)
            has_job_kw = any(kw in text_lower for kw in JOB_KEYWORDS)
            has_url_kw = any(kw in href_lower for kw in {"job", "vacancy", "career", "position", "post"})

            if not (has_job_kw or has_url_kw):
                continue

            # Must not be a navigation link
            if any(kw in text_lower for kw in EXCLUDE_KEYWORDS) and not has_job_kw:
                continue

            job_url = make_absolute_url(base_url, href)
            if job_url in seen:
                continue
            seen.add(job_url)

            # Don't include the source URL itself
            if job_url == source_url:
                continue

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
