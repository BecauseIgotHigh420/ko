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

# CSS selectors tried in order; first one that yields ≥2 items wins
JOB_SELECTORS = [
    # Drupal Views tables (EUDA, Eurojust, EEA, ECDC, …)
    "table.views-table tbody tr",
    # Generic job-specific classes
    ".job-listing",
    ".job-list-item",
    ".job-item",
    ".vacancy",
    ".vacancy-item",
    ".career-item",
    ".position-item",
    ".posting",
    # Data-attribute based
    "[data-job-id]",
    "[data-vacancy-id]",
    # Table rows
    "table.jobs tbody tr",
    "table.vacancies tbody tr",
    # List items
    "ul.jobs li",
    "ul.vacancies li",
    "ul.careers li",
    # Article/section job containers
    "article.job",
    "article.vacancy",
]

# URL path fragments that strongly indicate a job posting page (not navigation)
JOB_URL_PATTERNS = re.compile(
    r"/(job|vacancy|vacancies|career|position|opening|post|posting|requisition|"
    r"jobs|offer|offre|emploi|poste|posto|stelle|puesto|vacante)s?/"
    r"|[?&](jobid|job_id|vacancyid|positionid|reqid|req_id|offerId|jobCode)=",
    re.IGNORECASE,
)

# Text keywords strongly indicating a real job posting title
JOB_TEXT_KEYWORDS = {
    "officer", "consultant", "analyst", "manager", "specialist", "director",
    "coordinator", "adviser", "advisor", "expert", "associate", "intern",
    "fellowship", "secondment", "professional", "engineer", "scientist",
    "researcher", "administrator", "assistant", "technician", "auditor",
    "economist", "statistician", "lawyer", "counsel", "head of", "chief",
    "senior", "junior", "lead", "principal", "deputy",
}

# Navigation / boilerplate patterns — never treat these as job titles
NAV_PATTERNS = re.compile(
    r"^(home|about|contact|login|register|subscribe|newsletter|privacy|policy|"
    r"terms|sitemap|cookie|faq|help|search|menu|navigation|skip|back|next|prev|"
    r"print|share|email|tweet|download|read more|see all|view all|apply now|"
    r"more info|languages?|français|deutsch|español|العربية|中文|русский|"
    r"working at|meet the team|our mission|featured topics?|news|press|media|"
    r"procurement|tenders?|calls? for proposals?)$",
    re.IGNORECASE,
)


class GenericHTMLScraper(BaseScraper):
    """
    Heuristic HTML scraper.  Strategy order:
    1. JSON-LD structured data (JobPosting schema)
    2. Common CSS selectors (including Drupal Views tables)
    3. Keyword-based link extraction (strict: URL pattern + text keyword required)
    """

    def __init__(self, config: ScraperConfig = DEFAULT_CONFIG):
        super().__init__(config)

    def scrape(self, source: dict) -> List[JobPosting]:
        organization = source.get("organization", "Unknown")
        group = source.get("group", "Unknown")
        source_url = source.get("source_url", "")
        api_url = source.get("api_url")

        jobs: List[JobPosting] = []
        urls_to_try = ([api_url] if api_url else []) + [source_url]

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

        if self.config.max_jobs_per_source:
            jobs = jobs[: self.config.max_jobs_per_source]

        logger.info("%s (generic): found %d jobs", organization, len(jobs))
        return jobs

    # ------------------------------------------------------------------
    def _scrape_url(self, url: str, organization: str, group: str, source_url: str) -> List[JobPosting]:
        # 0. Try JSON API first
        jobs = self._try_json_api(url, organization, group, source_url)
        if jobs:
            return jobs

        resp = self._get(url)
        soup = self._parse_html(resp.text)

        # 1. JSON-LD
        jobs = self._extract_jsonld(soup, organization, group, source_url, url)
        if jobs:
            logger.debug("Found %d jobs via JSON-LD for %s", len(jobs), organization)
            return jobs

        # 2. CSS selectors
        jobs = self._extract_css(soup, organization, group, source_url, url)
        if jobs:
            logger.debug("Found %d jobs via CSS for %s", len(jobs), organization)
            return jobs

        # 3. Strict link extraction (only if we find clearly job-like links)
        jobs = self._extract_links(soup, organization, group, source_url, url)
        if jobs:
            logger.debug("Found %d jobs via links for %s", len(jobs), organization)

        return jobs

    # ------------------------------------------------------------------
    def _try_json_api(self, url: str, organization: str, group: str, source_url: str) -> List[JobPosting]:
        try:
            resp = self._get(url, headers={"Accept": "application/json"})
            content_type = getattr(resp, "headers", {}).get("Content-Type", "") if hasattr(resp, "headers") else ""
            if "application/json" in content_type or url.endswith(".json"):
                data = resp.json()
                return self._parse_json_response(data, organization, group, source_url)
        except Exception:
            pass
        return []

    def _parse_json_response(self, data, organization: str, group: str, source_url: str) -> List[JobPosting]:
        jobs: List[JobPosting] = []
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            items = (
                data.get("jobs") or data.get("jobList") or data.get("vacancies")
                or data.get("results") or data.get("data") or data.get("items") or []
            )
        else:
            return jobs

        for item in items:
            if not isinstance(item, dict):
                continue
            title = normalize_text(item.get("title") or item.get("job_title") or item.get("name") or "")
            if not title:
                continue
            job_url = item.get("url") or item.get("link") or item.get("href") or item.get("job_url") or source_url
            if not str(job_url).startswith("http"):
                job_url = make_absolute_url(source_url, job_url)
            location = normalize_text(item.get("location") or item.get("duty_station") or item.get("city") or "")
            job = self._make_job(
                organization=organization,
                organization_group=group,
                job_title=title,
                location=location or None,
                country=normalize_country(location) if location else None,
                contract_type=normalize_text(item.get("contract_type") or item.get("type") or "") or None,
                publication_date=normalize_date(item.get("published") or item.get("posted_date") or ""),
                deadline_date=normalize_date(item.get("deadline") or item.get("closing_date") or ""),
                job_url=job_url,
                source_url=source_url,
                status="active",
            )
            if job:
                jobs.append(job)
        return jobs

    # ------------------------------------------------------------------
    def _extract_jsonld(self, soup, organization: str, group: str, source_url: str, base_url: str) -> List[JobPosting]:
        jobs: List[JobPosting] = []
        for script in soup.find_all("script", type="application/ld+json"):
            if not script.string:
                continue
            try:
                data = json.loads(script.string)
            except json.JSONDecodeError:
                continue
            items = data if isinstance(data, list) else [data]
            for item in items:
                if not isinstance(item, dict):
                    continue
                item_type = item.get("@type", "")
                if isinstance(item_type, list):
                    item_type = " ".join(item_type)
                if "JobPosting" in item_type:
                    job = self._parse_jsonld_job(item, organization, group, source_url, base_url)
                    if job:
                        jobs.append(job)
                elif "ItemList" in item_type:
                    for el in item.get("itemListElement", []):
                        if isinstance(el, dict) and "JobPosting" in el.get("@type", ""):
                            job = self._parse_jsonld_job(el, organization, group, source_url, base_url)
                            if job:
                                jobs.append(job)
        return jobs

    def _parse_jsonld_job(self, item: dict, organization: str, group: str, source_url: str, base_url: str) -> Optional[JobPosting]:
        title = normalize_text(item.get("title") or item.get("name") or "")
        if not title:
            return None
        job_url = item.get("url") or item.get("sameAs") or source_url
        if not str(job_url).startswith("http"):
            job_url = make_absolute_url(base_url, job_url)

        location_obj = item.get("jobLocation")
        location = country = None
        if isinstance(location_obj, dict):
            addr = location_obj.get("address", {})
            if isinstance(addr, dict):
                city = addr.get("addressLocality", "")
                ctry = addr.get("addressCountry", "")
                location = normalize_text(", ".join(filter(None, [city, ctry])))
                country = normalize_text(ctry) if ctry else normalize_country(location)
            elif isinstance(addr, str):
                location = normalize_text(addr)
                country = normalize_country(location)
        elif isinstance(location_obj, str):
            location = normalize_text(location_obj)
            country = normalize_country(location)

        description = item.get("description") or ""
        description = normalize_text(description[:300]) if description else None

        return self._make_job(
            organization=(item.get("hiringOrganization") or {}).get("name", organization) if isinstance(item.get("hiringOrganization"), dict) else organization,
            organization_group=group,
            job_title=title,
            location=location,
            country=country,
            contract_type=normalize_text(item.get("employmentType") or "") or None,
            deadline_date=normalize_date(item.get("validThrough") or item.get("applicationDeadline") or ""),
            publication_date=normalize_date(item.get("datePosted") or ""),
            job_url=job_url,
            source_url=source_url,
            raw_description_short=description,
            status="active",
        )

    # ------------------------------------------------------------------
    def _extract_css(self, soup, organization: str, group: str, source_url: str, base_url: str) -> List[JobPosting]:
        for selector in JOB_SELECTORS:
            try:
                items = soup.select(selector)
            except Exception:
                continue
            if not items:
                continue

            # Filter: must have a link, must have enough text
            valid = [i for i in items if i.select_one("a[href]") and len(normalize_text(i.get_text())) >= 10]
            if len(valid) < 2:
                continue

            # For Drupal Views tables, use dedicated parser
            if "views-table" in selector:
                jobs = self._parse_drupal_table(valid, organization, group, source_url, base_url)
            else:
                jobs = [j for j in (self._parse_css_item(i, organization, group, source_url, base_url) for i in valid) if j]

            if jobs:
                return jobs
        return []

    def _parse_drupal_table(self, rows, organization: str, group: str, source_url: str, base_url: str) -> List[JobPosting]:
        """Parse a Drupal Views table (used by EUDA, ECDC, Eurojust, EEA, …)."""
        jobs = []
        for row in rows:
            cells = row.find_all("td")
            if not cells:
                continue

            # Find title cell — the one with an <a> tag, ignoring status cells
            title = job_url = None
            contract_type = grade = deadline_raw = status_text = None

            for cell in cells:
                link = cell.select_one("a[href]")
                if link and not title:
                    title = normalize_text(link.get_text())
                    href = link.get("href", "")
                    job_url = make_absolute_url(base_url, href) if href else source_url

            if not title or len(title) < 5:
                continue

            # Try to extract structured columns by position or class
            cell_texts = [normalize_text(c.get_text()) for c in cells]

            # Heuristic: look for date patterns (deadline), grade, contract type
            for text in cell_texts:
                # Deadline — looks like a date
                if not deadline_raw and re.search(r"\d{1,2}[./]\d{2}[./]\d{4}", text):
                    deadline_raw = text
                # Grade — short uppercase codes like "AD5", "AST3", "FGIII", "SNE"
                elif not grade and re.match(r"^(AD|AST|FG|CA|TA|SNE|STE)\s*[IVX\d]*$", text, re.IGNORECASE):
                    grade = text
                # Contract type — medium-length descriptive text
                elif not contract_type and 5 < len(text) < 60 and text not in (title or ""):
                    if any(k in text.lower() for k in ["agent", "expert", "temporary", "contract", "seconded", "official", "staff"]):
                        contract_type = text

            jobs.append(self._make_job(
                organization=organization,
                organization_group=group,
                job_title=title,
                contract_type=contract_type,
                grade_or_level=grade,
                deadline_date=normalize_date(deadline_raw or ""),
                job_url=job_url or source_url,
                source_url=source_url,
                status="active",
            ))
        return [j for j in jobs if j]

    def _parse_css_item(self, item, organization: str, group: str, source_url: str, base_url: str) -> Optional[JobPosting]:
        title_el = item.select_one(
            "h1, h2, h3, h4, h5, .title, .job-title, .vacancy-title, "
            "[class*='title'], [class*='heading']"
        )
        link_el = item.select_one("a[href]")
        if not title_el and not link_el:
            return None

        title = normalize_text((title_el or link_el).get_text())
        if not title or len(title) < 5:
            return None

        title_lower = title.lower()
        if NAV_PATTERNS.match(title_lower):
            return None

        href = link_el.get("href", "") if link_el else ""
        job_url = make_absolute_url(base_url, href) if href else source_url

        loc_el = item.select_one(".location, .duty-station, [class*='location'], [class*='duty']")
        location = normalize_text(loc_el.get_text()) if loc_el else None

        dl_el = item.select_one(".deadline, .closing-date, time, [class*='deadline'], [class*='closing'], [class*='date']")
        deadline = None
        if dl_el:
            deadline = normalize_date(dl_el.get("datetime") or dl_el.get_text())

        ct_el = item.select_one(".contract-type, .employment-type, [class*='contract'], [class*='type']")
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

    # ------------------------------------------------------------------
    def _extract_links(self, soup, organization: str, group: str, source_url: str, base_url: str) -> List[JobPosting]:
        """
        Strict link extraction: only return results when links clearly look like
        individual job postings (URL pattern match AND text keyword match).
        Returns empty list rather than garbage navigation links.
        """
        candidates = []
        seen: set[str] = set()

        main = soup.select_one(
            "main, #main-content, #content, .main-content, .content, "
            "article, #jobs, .jobs, #vacancies, .vacancies"
        )
        scope = main if main else soup

        for a in scope.select("a[href]"):
            href = a.get("href", "")
            text = normalize_text(a.get_text())

            if not text or len(text) < 15 or len(text) > 200:
                continue

            if NAV_PATTERNS.match(text.lower()):
                continue

            job_url = make_absolute_url(base_url, href)
            if job_url in seen or job_url == source_url:
                continue
            seen.add(job_url)

            url_is_job = bool(JOB_URL_PATTERNS.search(job_url))
            text_is_job = any(kw in text.lower() for kw in JOB_TEXT_KEYWORDS)

            # Require BOTH URL pattern and text keyword for high confidence
            if url_is_job and text_is_job:
                candidates.append((job_url, text, "active"))
            # Accept URL-only match if URL is very specific (has numeric ID)
            elif url_is_job and re.search(r"/\d{4,}", job_url):
                candidates.append((job_url, text, "partial"))

        # Only return results if we found at least 3 confident matches
        # (avoids returning 1-2 stray "Careers" nav links as fake jobs)
        if len(candidates) < 2:
            return []

        jobs = []
        for job_url, title, status in candidates:
            job = self._make_job(
                organization=organization,
                organization_group=group,
                job_title=title,
                job_url=job_url,
                source_url=source_url,
                status=status,
            )
            if job:
                jobs.append(job)
        return jobs
