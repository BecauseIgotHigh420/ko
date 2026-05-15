"""Utility functions for the job scraper."""

import json
import logging
import re
import time
import hashlib
from datetime import date
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from dateutil import parser as dateutil_parser
from dateutil.parser import ParserError

logger = logging.getLogger(__name__)

# Country name normalization mapping
COUNTRY_ALIASES: dict[str, str] = {
    "usa": "United States",
    "u.s.a": "United States",
    "us": "United States",
    "u.s.": "United States",
    "united states of america": "United States",
    "united states": "United States",
    "uk": "United Kingdom",
    "u.k.": "United Kingdom",
    "great britain": "United Kingdom",
    "england": "United Kingdom",
    "switzerland": "Switzerland",
    "ch": "Switzerland",
    "germany": "Germany",
    "de": "Germany",
    "france": "France",
    "fr": "France",
    "italy": "Italy",
    "it": "Italy",
    "spain": "Spain",
    "es": "Spain",
    "netherlands": "Netherlands",
    "nl": "Netherlands",
    "holland": "Netherlands",
    "belgium": "Belgium",
    "be": "Belgium",
    "austria": "Austria",
    "at": "Austria",
    "sweden": "Sweden",
    "se": "Sweden",
    "norway": "Norway",
    "no": "Norway",
    "denmark": "Denmark",
    "dk": "Denmark",
    "finland": "Finland",
    "fi": "Finland",
    "kenya": "Kenya",
    "ke": "Kenya",
    "ethiopia": "Ethiopia",
    "et": "Ethiopia",
    "nigeria": "Nigeria",
    "ng": "Nigeria",
    "south africa": "South Africa",
    "za": "South Africa",
    "egypt": "Egypt",
    "eg": "Egypt",
    "ghana": "Ghana",
    "gh": "Ghana",
    "senegal": "Senegal",
    "sn": "Senegal",
    "india": "India",
    "in": "India",
    "china": "China",
    "cn": "China",
    "japan": "Japan",
    "jp": "Japan",
    "thailand": "Thailand",
    "th": "Thailand",
    "indonesia": "Indonesia",
    "id": "Indonesia",
    "philippines": "Philippines",
    "ph": "Philippines",
    "brazil": "Brazil",
    "br": "Brazil",
    "mexico": "Mexico",
    "mx": "Mexico",
    "colombia": "Colombia",
    "co": "Colombia",
    "argentina": "Argentina",
    "ar": "Argentina",
    "canada": "Canada",
    "ca": "Canada",
    "australia": "Australia",
    "au": "Australia",
    "new zealand": "New Zealand",
    "nz": "New Zealand",
    "jordan": "Jordan",
    "jo": "Jordan",
    "lebanon": "Lebanon",
    "lb": "Lebanon",
    "turkey": "Turkey",
    "tr": "Turkey",
    "iraq": "Iraq",
    "iq": "Iraq",
    "afghanistan": "Afghanistan",
    "af": "Afghanistan",
    "pakistan": "Pakistan",
    "pk": "Pakistan",
    "myanmar": "Myanmar",
    "mm": "Myanmar",
    "ukraine": "Ukraine",
    "ua": "Ukraine",
    "remote": "Remote",
    "home-based": "Remote",
    "home based": "Remote",
    "telework": "Remote",
    "multiple": "Multiple locations",
    "various": "Multiple locations",
    "worldwide": "Multiple locations",
    "global": "Multiple locations",
}

# Known city→country mapping for common international org locations
CITY_COUNTRY_MAP: dict[str, str] = {
    "new york": "United States",
    "new york city": "United States",
    "nyc": "United States",
    "washington": "United States",
    "washington dc": "United States",
    "washington d.c.": "United States",
    "geneva": "Switzerland",
    "genève": "Switzerland",
    "rome": "Italy",
    "paris": "France",
    "london": "United Kingdom",
    "vienna": "Austria",
    "nairobi": "Kenya",
    "addis ababa": "Ethiopia",
    "brussels": "Belgium",
    "the hague": "Netherlands",
    "den haag": "Netherlands",
    "amsterdam": "Netherlands",
    "strasbourg": "France",
    "luxembourg": "Luxembourg",
    "frankfurt": "Germany",
    "berlin": "Germany",
    "bonn": "Germany",
    "copenhagen": "Denmark",
    "stockholm": "Sweden",
    "oslo": "Norway",
    "helsinki": "Finland",
    "madrid": "Spain",
    "lisbon": "Portugal",
    "budapest": "Hungary",
    "warsaw": "Poland",
    "prague": "Czech Republic",
    "bangkok": "Thailand",
    "jakarta": "Indonesia",
    "manila": "Philippines",
    "tokyo": "Japan",
    "beijing": "China",
    "shanghai": "China",
    "new delhi": "India",
    "mumbai": "India",
    "cairo": "Egypt",
    "accra": "Ghana",
    "dakar": "Senegal",
    "abuja": "Nigeria",
    "johannesburg": "South Africa",
    "pretoria": "South Africa",
    "amman": "Jordan",
    "beirut": "Lebanon",
    "ankara": "Turkey",
    "islamabad": "Pakistan",
    "kabul": "Afghanistan",
    "bogota": "Colombia",
    "lima": "Peru",
    "santiago": "Chile",
    "buenos aires": "Argentina",
    "brasilia": "Brazil",
    "mexico city": "Mexico",
    "ottawa": "Canada",
    "toronto": "Canada",
    "sydney": "Australia",
    "canberra": "Australia",
}


def normalize_date(text: Optional[str]) -> Optional[date]:
    """Parse a date string in many formats and return a date object."""
    if not text:
        return None
    text = normalize_text(text)
    if not text:
        return None
    # Remove common prefixes
    for prefix in ["closing date:", "deadline:", "posted:", "publication date:", "date:"]:
        if text.lower().startswith(prefix):
            text = text[len(prefix):].strip()
    # Remove trailing period
    text = text.rstrip(".")
    try:
        dt = dateutil_parser.parse(text, dayfirst=False, fuzzy=True)
        return dt.date()
    except (ParserError, ValueError, OverflowError):
        logger.debug("Could not parse date: %r", text)
        return None


def normalize_country(location_text: Optional[str]) -> Optional[str]:
    """Extract and normalize country from a location string."""
    if not location_text:
        return None
    text = normalize_text(location_text).lower()
    if not text:
        return None

    # Check direct alias mapping (exact match first)
    if text in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[text]

    # Check city→country first (cities are multi-char, safer match)
    for city, country in CITY_COUNTRY_MAP.items():
        # Use word-boundary style matching: city must appear as whole word
        pattern = r'\b' + re.escape(city) + r'\b'
        if re.search(pattern, text):
            return country

    # Check alias mapping with word-boundary matching
    # Sort by length descending to prefer longer (more specific) matches
    for alias, canonical in sorted(COUNTRY_ALIASES.items(), key=lambda x: -len(x[0])):
        if len(alias) <= 2:
            # Short 2-letter codes: only match as whole word or token
            pattern = r'(?<![a-z])' + re.escape(alias) + r'(?![a-z])'
        else:
            pattern = r'\b' + re.escape(alias) + r'\b'
        if re.search(pattern, text):
            return canonical

    # Try extracting last comma-separated token (often country)
    if "," in location_text:
        parts = [p.strip() for p in location_text.split(",")]
        last = parts[-1].lower().strip()
        if last in COUNTRY_ALIASES:
            return COUNTRY_ALIASES[last]
        for city, country in CITY_COUNTRY_MAP.items():
            if re.search(r'\b' + re.escape(city) + r'\b', last):
                return country
        for alias, canonical in sorted(COUNTRY_ALIASES.items(), key=lambda x: -len(x[0])):
            if len(alias) <= 2:
                pattern = r'(?<![a-z])' + re.escape(alias) + r'(?![a-z])'
            else:
                pattern = r'\b' + re.escape(alias) + r'\b'
            if re.search(pattern, last):
                return canonical

    return None


def normalize_text(text: Optional[str]) -> str:
    """Strip and collapse internal whitespace."""
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.strip())


def make_absolute_url(base: str, href: str) -> str:
    """Resolve a potentially relative URL against a base URL."""
    if not href:
        return base
    if href.startswith(("http://", "https://", "//")):
        if href.startswith("//"):
            parsed = urlparse(base)
            return f"{parsed.scheme}:{href}"
        return href
    return urljoin(base, href)


def get_robots_parser(url: str) -> RobotFileParser:
    """Return a RobotFileParser for the given URL's domain."""
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = RobotFileParser()
    rp.set_url(robots_url)
    try:
        rp.read()
    except Exception:
        # If robots.txt can't be fetched, allow everything
        rp.allow_all = True
    return rp


def can_fetch(url: str, user_agent: str = "*") -> bool:
    """Check if a URL can be fetched according to robots.txt."""
    try:
        rp = get_robots_parser(url)
        return rp.can_fetch(user_agent, url)
    except Exception:
        return True


def slugify(text: str) -> str:
    """Convert text to a URL-safe slug."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    text = re.sub(r"^-+|-+$", "", text)
    return text


class DiskCache:
    """Simple disk-based cache using JSON files."""

    def __init__(self, cache_dir: Path, ttl: int = 3600):
        self.cache_dir = Path(cache_dir)
        self.ttl = ttl
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _key_path(self, key: str) -> Path:
        hashed = hashlib.md5(key.encode()).hexdigest()
        return self.cache_dir / f"{hashed}.json"

    def has(self, key: str) -> bool:
        """Check if a cache entry exists and is still valid."""
        path = self._key_path(key)
        if not path.exists():
            return False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if time.time() - data.get("timestamp", 0) > self.ttl:
                path.unlink(missing_ok=True)
                return False
            return True
        except Exception:
            return False

    def get(self, key: str) -> Optional[str]:
        """Retrieve a cached value."""
        path = self._key_path(key)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if time.time() - data.get("timestamp", 0) > self.ttl:
                path.unlink(missing_ok=True)
                return None
            return data.get("value")
        except Exception:
            return None

    def set(self, key: str, value: str) -> None:
        """Store a value in the cache."""
        path = self._key_path(key)
        try:
            payload = {"timestamp": time.time(), "value": value}
            path.write_text(json.dumps(payload), encoding="utf-8")
        except Exception as e:
            logger.debug("Cache write failed for %r: %s", key, e)

    def clear(self) -> int:
        """Remove all cache files. Returns count removed."""
        count = 0
        for f in self.cache_dir.glob("*.json"):
            try:
                f.unlink()
                count += 1
            except Exception:
                pass
        return count
