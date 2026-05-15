"""Abstract base scraper class."""

import time
import logging
from abc import ABC, abstractmethod
from typing import List, Optional
from datetime import datetime

import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from bs4 import BeautifulSoup

from ..models import JobPosting
from ..config import ScraperConfig, DEFAULT_CONFIG
from ..utils import DiskCache

logger = logging.getLogger(__name__)


class BaseScraper(ABC):
    """Abstract base class for all job scrapers."""

    def __init__(self, config: ScraperConfig = DEFAULT_CONFIG):
        self.config = config
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": config.user_agent,
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        })
        self.cache = DiskCache(config.cache_dir, config.cache_ttl) if config.cache_enabled else None
        self._errors: List[str] = []

    @abstractmethod
    def scrape(self, source: dict) -> List[JobPosting]:
        """Scrape jobs from source config dict. Returns list of JobPosting."""
        ...

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type(requests.RequestException),
        reraise=True,
    )
    def _get(self, url: str, **kwargs) -> requests.Response:
        """Perform a GET request with retry and caching."""
        if self.cache and self.cache.has(url):
            cached_text = self.cache.get(url)

            class FakeResponse:
                text = cached_text
                content = cached_text.encode() if cached_text else b""
                status_code = 200

                def json(self):
                    import json
                    return json.loads(self.text)

                def raise_for_status(self):
                    pass

            return FakeResponse()

        time.sleep(self.config.request_delay)
        resp = self.session.get(url, timeout=self.config.timeout, **kwargs)
        resp.raise_for_status()

        if self.cache:
            self.cache.set(url, resp.text)
        return resp

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type(requests.RequestException),
        reraise=True,
    )
    def _post(self, url: str, **kwargs) -> requests.Response:
        """Perform a POST request with retry."""
        time.sleep(self.config.request_delay)
        resp = self.session.post(url, timeout=self.config.timeout, **kwargs)
        resp.raise_for_status()
        return resp

    def _parse_html(self, html: str) -> BeautifulSoup:
        return BeautifulSoup(html, "lxml")

    def _now(self) -> datetime:
        return datetime.utcnow()

    @property
    def errors(self) -> List[str]:
        return self._errors

    def _make_job(self, **kwargs) -> Optional[JobPosting]:
        try:
            kwargs["scraped_at"] = kwargs.get("scraped_at", self._now())
            return JobPosting(**kwargs)
        except Exception as e:
            self._errors.append(str(e))
            logger.debug("Failed to create job posting: %s", e)
            return None
