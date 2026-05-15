"""Dedicated UNDP scraper for jobs.undp.org."""

import logging
import re
from typing import List, Optional

from ..models import JobPosting
from ..config import ScraperConfig, DEFAULT_CONFIG
from ..utils import normalize_date, normalize_country, normalize_text, make_absolute_url
from .base import BaseScraper

logger = logging.getLogger(__name__)

SOURCE_URL = "https://jobs.undp.org/cj_view_jobs.cfm"
BASE_URL = "https://jobs.undp.org"

# Map UNDP country codes from class like country_USA, country_KEN
_COUNTRY_CODE_MAP = {
    "USA": "United States", "GBR": "United Kingdom", "FRA": "France",
    "DEU": "Germany", "ITA": "Italy", "CHE": "Switzerland", "BEL": "Belgium",
    "KEN": "Kenya", "ETH": "Ethiopia", "NGA": "Nigeria", "ZAF": "South Africa",
    "EGY": "Egypt", "TZA": "Tanzania", "UGA": "Uganda", "MOZ": "Mozambique",
    "IND": "India", "BGD": "Bangladesh", "PAK": "Pakistan", "NPL": "Nepal",
    "MMR": "Myanmar", "THA": "Thailand", "IDN": "Indonesia", "PHL": "Philippines",
    "VNM": "Vietnam", "CHN": "China", "JPN": "Japan", "KOR": "South Korea",
    "BRA": "Brazil", "COL": "Colombia", "MEX": "Mexico", "ARG": "Argentina",
    "PER": "Peru", "ECU": "Ecuador", "BOL": "Bolivia", "GTM": "Guatemala",
    "IRQ": "Iraq", "SYR": "Syria", "AFG": "Afghanistan", "SDN": "Sudan",
    "SOM": "Somalia", "YEM": "Yemen", "LBY": "Libya", "PSE": "Palestine",
    "UKR": "Ukraine", "GEO": "Georgia", "AZE": "Azerbaijan", "KAZ": "Kazakhstan",
    "UZB": "Uzbekistan", "TJK": "Tajikistan", "KGZ": "Kyrgyzstan", "MDA": "Moldova",
    "RWA": "Rwanda", "BDI": "Burundi", "COD": "DR Congo", "CMR": "Cameroon",
    "SEN": "Senegal", "MLI": "Mali", "NER": "Niger", "TCD": "Chad",
    "MDG": "Madagascar", "ZMB": "Zambia", "ZWE": "Zimbabwe", "MWI": "Malawi",
    "GHA": "Ghana", "CIV": "Côte d'Ivoire", "TUN": "Tunisia", "MAR": "Morocco",
    "DZA": "Algeria", "LBN": "Lebanon", "JOR": "Jordan", "IRN": "Iran",
    "TUR": "Turkey",
}


class UNDPScraper(BaseScraper):
    """Scraper for UNDP's jobs portal (jobs.undp.org)."""

    def __init__(self, config: ScraperConfig = DEFAULT_CONFIG):
        super().__init__(config)

    def scrape(self, source: dict) -> List[JobPosting]:
        organization = source.get("organization", "UNDP")
        group = source.get("group", "UN")
        source_url = source.get("source_url", SOURCE_URL)

        jobs: List[JobPosting] = []
        try:
            resp = self._get(source_url)
            soup = self._parse_html(resp.text)
            jobs = self._parse_jobs(soup, organization, group, source_url)
        except Exception as e:
            logger.error("UNDP scrape failed: %s", e)
            self._errors.append(str(e))

        max_jobs = self.config.max_jobs_per_source
        if max_jobs:
            jobs = jobs[:max_jobs]

        logger.info("UNDP: found %d jobs", len(jobs))
        return jobs

    def _parse_jobs(self, soup, organization: str, group: str, source_url: str) -> List[JobPosting]:
        jobs = []
        # Each job is an <a class="vacanciesTableLink ..."> element
        for link_el in soup.select("a.vacanciesTableLink"):
            job = self._parse_link(link_el, organization, group, source_url)
            if job:
                jobs.append(job)
        return jobs

    def _parse_link(self, el, organization: str, group: str, source_url: str) -> Optional[JobPosting]:
        # Build cell map: label → value
        cells: dict[str, str] = {}
        for cell in el.select("div.vacanciesTable__cell"):
            label_el = cell.select_one("div.vacanciesTable__cell__label")
            value_el = cell.select_one("span") or cell.select_one("div:not(.vacanciesTable__cell__label)")
            if label_el and value_el:
                label = normalize_text(label_el.get_text()).lower()
                value = normalize_text(value_el.get_text())
                if value:
                    cells[label] = value

        title = cells.get("job title") or cells.get("title") or ""
        if not title:
            return None

        grade = cells.get("post level") or cells.get("level") or cells.get("grade") or None
        deadline_raw = cells.get("apply by") or cells.get("deadline") or cells.get("closing date") or ""
        location = cells.get("location") or cells.get("duty station") or None
        agency = cells.get("agency") or organization

        # Extract country from class like "country_USA" or from location text
        country = None
        for cls in el.get("class", []):
            if cls.startswith("country_"):
                code = cls[8:].upper()
                country = _COUNTRY_CODE_MAP.get(code)
                break
        if not country and location:
            country = normalize_country(location)

        # Build job URL — use href if it's an absolute URL, otherwise try to make unique
        href = el.get("href", "")
        if href.startswith("http"):
            job_url = href
        elif href:
            job_url = make_absolute_url(BASE_URL, href)
        else:
            job_url = source_url

        return self._make_job(
            organization=agency or organization,
            organization_group=group,
            job_title=title,
            location=location,
            country=country,
            grade_or_level=grade,
            deadline_date=normalize_date(deadline_raw),
            job_url=job_url,
            source_url=source_url,
            status="active",
        )
