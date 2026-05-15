"""Scraper registry mapping scraper_type to scraper class."""

from typing import Dict, Type

from .scrapers.base import BaseScraper
from .scrapers import un_careers, eu_careers, workday, generic_html, successfactors, undp

SCRAPER_REGISTRY: Dict[str, Type[BaseScraper]] = {
    "un_careers": un_careers.UNCareersScraper,
    "eu_careers": eu_careers.EUCareersScraper,
    "workday": workday.WorkdayScraper,
    "successfactors": successfactors.SuccessFactorsScraper,
    "generic_html": generic_html.GenericHTMLScraper,
    "undp": undp.UNDPScraper,
}


def get_scraper(scraper_type: str) -> Type[BaseScraper]:
    """Get scraper class for the given scraper_type string."""
    if scraper_type not in SCRAPER_REGISTRY:
        from .scrapers.generic_html import GenericHTMLScraper
        return GenericHTMLScraper
    return SCRAPER_REGISTRY[scraper_type]
