"""Configuration for the job scraper."""

import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ScraperConfig:
    user_agent: str = "JobScraper/1.0 (research; contact@example.com)"
    request_delay: float = 2.0
    max_retries: int = 3
    timeout: int = 30
    respect_robots: bool = True
    cache_enabled: bool = True
    cache_dir: Path = field(default_factory=lambda: Path(".cache/scraper"))
    cache_ttl: int = 3600  # seconds
    headless: bool = True
    max_jobs_per_source: Optional[int] = None


DEFAULT_CONFIG = ScraperConfig()
