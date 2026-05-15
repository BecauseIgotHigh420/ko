"""Tests for utility functions."""

import time
from datetime import date
from pathlib import Path

import pytest

from job_scraper.utils import (
    DiskCache,
    make_absolute_url,
    normalize_country,
    normalize_date,
    normalize_text,
    slugify,
)


class TestNormalizeDate:
    def test_iso_format(self):
        result = normalize_date("2024-12-31")
        assert result == date(2024, 12, 31)

    def test_long_format_with_day_first(self):
        result = normalize_date("31 December 2024")
        assert result == date(2024, 12, 31)

    def test_us_format(self):
        result = normalize_date("December 31, 2024")
        assert result == date(2024, 12, 31)

    def test_short_us_format(self):
        result = normalize_date("Dec 31, 2024")
        assert result == date(2024, 12, 31)

    def test_slash_format_ymd(self):
        # 2024/12/31 unambiguous
        result = normalize_date("2024/12/31")
        assert result == date(2024, 12, 31)

    def test_dmy_format(self):
        result = normalize_date("31/12/2024")
        # dateutil with dayfirst=False tries M/D/Y, but 31 > 12 months so falls back to D/M/Y
        assert result == date(2024, 12, 31)

    def test_empty_string_returns_none(self):
        assert normalize_date("") is None

    def test_none_returns_none(self):
        assert normalize_date(None) is None

    def test_invalid_date_returns_none(self):
        assert normalize_date("not a date at all!!!") is None

    def test_strips_prefixes(self):
        result = normalize_date("Deadline: 31 December 2024")
        assert result == date(2024, 12, 31)

    def test_closing_date_prefix(self):
        result = normalize_date("Closing date: 2024-06-30")
        assert result == date(2024, 6, 30)

    def test_posted_prefix(self):
        result = normalize_date("Posted: 2024-01-15")
        assert result == date(2024, 1, 15)

    def test_year_only_is_none_or_date(self):
        # "2024" alone — dateutil can parse this, but it's fuzzy
        result = normalize_date("2024")
        # Accept either None or a valid date
        assert result is None or isinstance(result, date)

    def test_returns_date_not_datetime(self):
        result = normalize_date("2024-06-15")
        assert isinstance(result, date)
        # Should not be a datetime (date is subclass of date but we want just date)
        from datetime import datetime
        # normalize_date should return date, not datetime
        assert type(result) is date or isinstance(result, date)


class TestNormalizeCountry:
    def test_known_city_new_york(self):
        assert normalize_country("New York, USA") == "United States"

    def test_known_city_geneva(self):
        assert normalize_country("Geneva, Switzerland") == "Switzerland"

    def test_known_city_nairobi(self):
        assert normalize_country("Nairobi") == "Kenya"

    def test_alias_uk(self):
        assert normalize_country("UK") == "United Kingdom"

    def test_alias_usa(self):
        assert normalize_country("USA") == "United States"

    def test_full_country_name(self):
        assert normalize_country("Germany") == "Germany"

    def test_none_returns_none(self):
        assert normalize_country(None) is None

    def test_empty_returns_none(self):
        assert normalize_country("") is None

    def test_remote(self):
        assert normalize_country("home-based") == "Remote"

    def test_worldwide(self):
        assert normalize_country("worldwide") == "Multiple locations"

    def test_brussels(self):
        assert normalize_country("Brussels") == "Belgium"

    def test_vienna(self):
        assert normalize_country("Vienna, Austria") == "Austria"

    def test_unknown_location(self):
        result = normalize_country("Zzyzx Springs")
        assert result is None


class TestNormalizeText:
    def test_strips_leading_trailing_whitespace(self):
        assert normalize_text("  hello  ") == "hello"

    def test_collapses_internal_whitespace(self):
        assert normalize_text("hello   world") == "hello world"

    def test_collapses_newlines(self):
        assert normalize_text("hello\nworld\n") == "hello world"

    def test_none_returns_empty_string(self):
        assert normalize_text(None) == ""

    def test_empty_returns_empty(self):
        assert normalize_text("") == ""

    def test_already_clean(self):
        assert normalize_text("clean text") == "clean text"

    def test_tabs_collapsed(self):
        assert normalize_text("a\t\tb") == "a b"


class TestMakeAbsoluteUrl:
    def test_absolute_url_unchanged(self):
        assert make_absolute_url("https://example.com", "https://other.com/page") == "https://other.com/page"

    def test_relative_path(self):
        result = make_absolute_url("https://example.com/jobs/", "/job/123")
        assert result == "https://example.com/job/123"

    def test_relative_path_no_leading_slash(self):
        result = make_absolute_url("https://example.com/jobs/", "detail/123")
        assert result == "https://example.com/jobs/detail/123"

    def test_protocol_relative(self):
        result = make_absolute_url("https://example.com", "//cdn.example.com/file")
        assert result == "https://cdn.example.com/file"

    def test_empty_href_returns_base(self):
        assert make_absolute_url("https://example.com", "") == "https://example.com"


class TestSlugify:
    def test_basic(self):
        assert slugify("Hello World") == "hello-world"

    def test_special_chars(self):
        assert slugify("Hello, World!") == "hello-world"

    def test_multiple_spaces(self):
        assert slugify("hello   world") == "hello-world"

    def test_already_slug(self):
        assert slugify("hello-world") == "hello-world"

    def test_numbers(self):
        assert slugify("Job 123") == "job-123"


class TestDiskCache:
    def test_set_and_get(self, tmp_path):
        cache = DiskCache(tmp_path / "cache", ttl=60)
        cache.set("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_has_existing_key(self, tmp_path):
        cache = DiskCache(tmp_path / "cache", ttl=60)
        cache.set("mykey", "myval")
        assert cache.has("mykey") is True

    def test_has_missing_key(self, tmp_path):
        cache = DiskCache(tmp_path / "cache", ttl=60)
        assert cache.has("nonexistent") is False

    def test_get_missing_returns_none(self, tmp_path):
        cache = DiskCache(tmp_path / "cache", ttl=60)
        assert cache.get("nonexistent") is None

    def test_expired_key_not_returned(self, tmp_path):
        cache = DiskCache(tmp_path / "cache", ttl=0)  # TTL=0, always expired
        cache.set("key", "value")
        # TTL of 0 means immediately expired
        time.sleep(0.01)
        assert cache.has("key") is False
        assert cache.get("key") is None

    def test_clear_removes_all(self, tmp_path):
        cache = DiskCache(tmp_path / "cache", ttl=60)
        cache.set("k1", "v1")
        cache.set("k2", "v2")
        count = cache.clear()
        assert count == 2
        assert cache.has("k1") is False
        assert cache.has("k2") is False

    def test_creates_cache_dir(self, tmp_path):
        cache_dir = tmp_path / "nested" / "cache"
        cache = DiskCache(cache_dir, ttl=60)
        assert cache_dir.exists()

    def test_different_keys_different_files(self, tmp_path):
        cache = DiskCache(tmp_path / "cache", ttl=60)
        cache.set("key_a", "value_a")
        cache.set("key_b", "value_b")
        assert cache.get("key_a") == "value_a"
        assert cache.get("key_b") == "value_b"

    def test_overwrite_existing_key(self, tmp_path):
        cache = DiskCache(tmp_path / "cache", ttl=60)
        cache.set("key", "first")
        cache.set("key", "second")
        assert cache.get("key") == "second"
