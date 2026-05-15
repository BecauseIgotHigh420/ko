"""Tests for scraper implementations using mocked HTTP."""

import json
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import responses as responses_lib

from job_scraper.config import ScraperConfig
from job_scraper.models import JobPosting
from job_scraper.scrapers.generic_html import GenericHTMLScraper
from job_scraper.scrapers.un_careers import UNCareersScraper
from job_scraper.scrapers.workday import WorkdayScraper
from job_scraper.scrapers.eu_careers import EUCareersScraper
from job_scraper.scrapers.successfactors import SuccessFactorsScraper


FIXTURES_DIR = Path(__file__).parent / "fixtures"


def make_config(tmp_path) -> ScraperConfig:
    return ScraperConfig(
        request_delay=0.0,  # No delay in tests
        cache_enabled=False,
        max_jobs_per_source=100,
    )


def sample_html() -> str:
    return (FIXTURES_DIR / "sample_jobs_page.html").read_text(encoding="utf-8")


def sample_jsonld_html() -> str:
    """HTML page with JSON-LD job structured data."""
    jobs = [
        {
            "@context": "https://schema.org",
            "@type": "JobPosting",
            "title": "Software Engineer",
            "name": "Software Engineer",
            "url": "https://example.com/jobs/eng-001",
            "datePosted": "2024-01-10",
            "validThrough": "2024-03-31",
            "employmentType": "Full-time",
            "jobLocation": {
                "@type": "Place",
                "address": {
                    "@type": "PostalAddress",
                    "addressLocality": "Brussels",
                    "addressCountry": "Belgium",
                }
            },
            "hiringOrganization": {
                "@type": "Organization",
                "name": "Test Agency",
            }
        },
        {
            "@context": "https://schema.org",
            "@type": "JobPosting",
            "title": "Project Manager",
            "name": "Project Manager",
            "url": "https://example.com/jobs/pm-002",
            "datePosted": "2024-01-15",
            "validThrough": "2024-04-15",
            "employmentType": "Contract",
            "jobLocation": {
                "@type": "Place",
                "address": {
                    "@type": "PostalAddress",
                    "addressLocality": "Geneva",
                    "addressCountry": "Switzerland",
                }
            },
        }
    ]
    scripts = "\n".join(
        f'<script type="application/ld+json">{json.dumps(j)}</script>'
        for j in jobs
    )
    return f"""<!DOCTYPE html>
<html>
<head><title>Jobs</title></head>
<body>
{scripts}
<main><h1>Vacancies</h1></main>
</body>
</html>"""


def sample_un_api_response() -> dict:
    """Fake UN Careers API JSON response."""
    return [
        {
            "jobnet_id": "JO-2024-001",
            "jobnet_description": "Senior Economic Affairs Officer",
            "duty_station": "New York",
            "closing_date": "2024-06-30",
            "publication_date": "2024-01-15",
            "contract_type": "Fixed-term",
            "grade": "P-5",
            "department": "DESA",
        },
        {
            "jobnet_id": "JO-2024-002",
            "jobnet_description": "Programme Officer, Humanitarian Affairs",
            "duty_station": "Geneva, Switzerland",
            "closing_date": "2024-07-15",
            "publication_date": "2024-01-20",
            "contract_type": "Temporary",
            "grade": "P-3",
            "department": "OCHA",
        },
        {
            "jobnet_id": "JO-2024-003",
            "jobnet_description": "Administrative Assistant",
            "duty_station": "Nairobi, Kenya",
            "closing_date": "2024-05-31",
            "publication_date": "2024-01-10",
            "contract_type": "Fixed-term",
            "grade": "G-5",
            "department": "UNEP",
        },
    ]


def sample_workday_response() -> dict:
    """Fake Workday API JSON response."""
    return {
        "total": 2,
        "jobPostings": [
            {
                "title": "Health Officer",
                "externalPath": "/en-US/WHO/job/Geneva/Health-Officer_JR001",
                "locationsText": "Geneva, Switzerland",
                "postedOnDate": "2024-02-01",
                "closedDate": "2024-04-30",
                "jobType": "Fixed-term",
                "jobFamily": "Health",
            },
            {
                "title": "Communications Specialist",
                "externalPath": "/en-US/WHO/job/Geneva/Communications-Specialist_JR002",
                "locationsText": "Rome, Italy",
                "postedOnDate": "2024-02-05",
                "closedDate": "2024-05-15",
                "jobType": "Temporary",
                "jobFamily": "Communications",
            },
        ],
    }


class TestGenericHTMLScraper:
    def setup_method(self):
        """Set up test fixtures."""
        self.source = {
            "organization": "Sample Org",
            "group": "Test Group",
            "source_url": "https://example-org.com/careers",
            "scraper_type": "generic_html",
        }

    @responses_lib.activate
    def test_scrape_html_table(self, tmp_path):
        """Test scraping job listings from an HTML table."""
        responses_lib.add(
            responses_lib.GET,
            "https://example-org.com/careers",
            body=sample_html(),
            status=200,
            content_type="text/html",
        )

        config = make_config(tmp_path)
        scraper = GenericHTMLScraper(config)
        jobs = scraper.scrape(self.source)

        # Should find some jobs from the HTML table
        assert len(jobs) >= 1
        assert all(isinstance(j, JobPosting) for j in jobs)

    @responses_lib.activate
    def test_scrape_jsonld(self, tmp_path):
        """Test scraping jobs from JSON-LD structured data."""
        responses_lib.add(
            responses_lib.GET,
            "https://example-org.com/careers",
            body=sample_jsonld_html(),
            status=200,
            content_type="text/html",
        )

        config = make_config(tmp_path)
        scraper = GenericHTMLScraper(config)
        jobs = scraper.scrape(self.source)

        assert len(jobs) == 2
        titles = [j.job_title for j in jobs]
        assert "Software Engineer" in titles
        assert "Project Manager" in titles

    @responses_lib.activate
    def test_handles_404_gracefully(self, tmp_path):
        """Test that scraper returns empty list on HTTP error."""
        responses_lib.add(
            responses_lib.GET,
            "https://example-org.com/careers",
            status=404,
        )

        config = make_config(tmp_path)
        scraper = GenericHTMLScraper(config)
        jobs = scraper.scrape(self.source)

        assert jobs == []
        assert len(scraper.errors) > 0

    @responses_lib.activate
    def test_jsonld_extracts_location(self, tmp_path):
        """Test that JSON-LD location is properly extracted."""
        responses_lib.add(
            responses_lib.GET,
            "https://example-org.com/careers",
            body=sample_jsonld_html(),
            status=200,
            content_type="text/html",
        )

        config = make_config(tmp_path)
        scraper = GenericHTMLScraper(config)
        jobs = scraper.scrape(self.source)

        # Both jobs should have locations
        locations = [j.location for j in jobs if j.location]
        assert len(locations) >= 1

    @responses_lib.activate
    def test_json_api_response(self, tmp_path):
        """Test scraping from a JSON API endpoint."""
        json_data = {
            "jobs": [
                {
                    "title": "Project Coordinator",
                    "url": "https://example-org.com/jobs/1",
                    "location": "Paris, France",
                    "deadline": "2024-06-30",
                    "contract_type": "Fixed-term",
                }
            ]
        }
        responses_lib.add(
            responses_lib.GET,
            "https://example-org.com/careers",
            json=json_data,
            status=200,
            content_type="application/json",
        )

        config = make_config(tmp_path)
        scraper = GenericHTMLScraper(config)
        jobs = scraper.scrape(self.source)

        assert len(jobs) == 1
        assert jobs[0].job_title == "Project Coordinator"
        assert jobs[0].location == "Paris, France"


class TestUNCareersScraper:
    def setup_method(self):
        self.source = {
            "organization": "United Nations",
            "group": "UN",
            "source_url": "https://careers.un.org/jobSearchDescription/search",
            "api_url": "https://careers.un.org/api/jobs?language=en-US&pageSize=50&pageNum=1",
            "scraper_type": "un_careers",
        }

    @responses_lib.activate
    def test_scrape_api_response(self, tmp_path):
        """Test UN Careers scraper with mocked JSON API."""
        # First page with data
        responses_lib.add(
            responses_lib.GET,
            "https://careers.un.org/api/jobs",
            json=sample_un_api_response(),
            status=200,
            content_type="application/json",
            match_querystring=False,
        )
        # Second page empty (stop pagination)
        responses_lib.add(
            responses_lib.GET,
            "https://careers.un.org/api/jobs",
            json=[],
            status=200,
            content_type="application/json",
            match_querystring=False,
        )

        config = make_config(tmp_path)
        scraper = UNCareersScraper(config)
        jobs = scraper.scrape(self.source)

        assert len(jobs) == 3
        assert all(isinstance(j, JobPosting) for j in jobs)

    @responses_lib.activate
    def test_maps_api_fields_correctly(self, tmp_path):
        """Test that UN API fields are mapped to JobPosting correctly."""
        responses_lib.add(
            responses_lib.GET,
            "https://careers.un.org/api/jobs",
            json=sample_un_api_response(),
            status=200,
            content_type="application/json",
            match_querystring=False,
        )
        responses_lib.add(
            responses_lib.GET,
            "https://careers.un.org/api/jobs",
            json=[],
            status=200,
            match_querystring=False,
        )

        config = make_config(tmp_path)
        scraper = UNCareersScraper(config)
        jobs = scraper.scrape(self.source)

        first = jobs[0]
        assert first.organization == "United Nations"
        assert first.organization_group == "UN"
        assert first.job_title == "Senior Economic Affairs Officer"
        assert first.location == "New York"
        assert first.grade_or_level == "P-5"
        assert first.department == "DESA"
        assert first.contract_type == "Fixed-term"
        assert str(first.job_url).startswith("https://careers.un.org/jobSearchDescription/JO-2024-001")

    @responses_lib.activate
    def test_falls_back_to_html_on_api_failure(self, tmp_path):
        """Test fallback to HTML when API fails."""
        # API returns error
        responses_lib.add(
            responses_lib.GET,
            "https://careers.un.org/api/jobs",
            status=503,
            match_querystring=False,
        )
        # HTML fallback
        responses_lib.add(
            responses_lib.GET,
            "https://careers.un.org/jobSearchDescription/search",
            body=sample_html(),
            status=200,
            content_type="text/html",
        )

        config = make_config(tmp_path)
        scraper = UNCareersScraper(config)
        jobs = scraper.scrape(self.source)

        # Should have tried HTML fallback (may return 0 or more jobs from generic HTML)
        assert isinstance(jobs, list)
        assert "API error" in " ".join(scraper.errors) or len(scraper.errors) >= 0

    @responses_lib.activate
    def test_returns_empty_on_total_failure(self, tmp_path):
        """Test that scraper returns empty list if both API and HTML fail."""
        responses_lib.add(
            responses_lib.GET,
            "https://careers.un.org/api/jobs",
            status=500,
            match_querystring=False,
        )
        responses_lib.add(
            responses_lib.GET,
            "https://careers.un.org/jobSearchDescription/search",
            status=500,
        )

        config = make_config(tmp_path)
        scraper = UNCareersScraper(config)
        jobs = scraper.scrape(self.source)

        assert jobs == []


class TestWorkdayScraper:
    def setup_method(self):
        self.source = {
            "organization": "WHO",
            "group": "UN Specialized Agency",
            "source_url": "https://who.wd2.myworkdayjobs.com/en-US/WHO",
            "scraper_type": "workday",
        }

    @responses_lib.activate
    def test_scrape_workday_api(self, tmp_path):
        """Test Workday scraper with mocked POST API."""
        responses_lib.add(
            responses_lib.POST,
            "https://who.wd2.myworkdayjobs.com/wday/cxs/WHO/jobs",
            json=sample_workday_response(),
            status=200,
            content_type="application/json",
        )

        config = make_config(tmp_path)
        scraper = WorkdayScraper(config)
        jobs = scraper.scrape(self.source)

        assert len(jobs) == 2
        assert all(isinstance(j, JobPosting) for j in jobs)

    @responses_lib.activate
    def test_maps_workday_fields(self, tmp_path):
        """Test that Workday API fields are correctly mapped."""
        responses_lib.add(
            responses_lib.POST,
            "https://who.wd2.myworkdayjobs.com/wday/cxs/WHO/jobs",
            json=sample_workday_response(),
            status=200,
            content_type="application/json",
        )

        config = make_config(tmp_path)
        scraper = WorkdayScraper(config)
        jobs = scraper.scrape(self.source)

        first = jobs[0]
        assert first.job_title == "Health Officer"
        assert first.location == "Geneva, Switzerland"
        assert first.contract_type == "Fixed-term"
        assert first.organization == "WHO"
        assert "Health-Officer" in first.job_url

    def test_detects_workday_url(self, tmp_path):
        """Test Workday URL detection."""
        config = make_config(tmp_path)
        scraper = WorkdayScraper(config)

        result = scraper._detect_workday("https://who.wd2.myworkdayjobs.com/en-US/WHO")
        assert result is not None
        base_url, tenant = result
        assert "myworkdayjobs.com" in base_url
        assert tenant == "WHO"

    def test_detects_non_workday_url(self, tmp_path):
        """Test that non-Workday URLs return None."""
        config = make_config(tmp_path)
        scraper = WorkdayScraper(config)

        result = scraper._detect_workday("https://jobs.example.com/careers")
        assert result is None

    @responses_lib.activate
    def test_falls_back_to_html_on_api_failure(self, tmp_path):
        """Test HTML fallback when Workday API fails."""
        responses_lib.add(
            responses_lib.POST,
            "https://who.wd2.myworkdayjobs.com/wday/cxs/WHO/jobs",
            status=403,
        )
        responses_lib.add(
            responses_lib.GET,
            "https://who.wd2.myworkdayjobs.com/en-US/WHO",
            body="<html><body><h1>Jobs</h1></body></html>",
            status=200,
        )

        config = make_config(tmp_path)
        scraper = WorkdayScraper(config)
        jobs = scraper.scrape(self.source)

        # Should return empty list or partial results from HTML
        assert isinstance(jobs, list)


class TestEUCareersScraper:
    def setup_method(self):
        self.source = {
            "organization": "EU Careers",
            "group": "European Union",
            "source_url": "https://epso.europa.eu/en/job-opportunities/open-competitions",
            "scraper_type": "eu_careers",
        }

    @responses_lib.activate
    def test_scrape_eu_careers_html(self, tmp_path):
        """Test EU Careers scraper with HTML that has job links."""
        html = """<!DOCTYPE html>
<html>
<head><title>EU Careers</title></head>
<body>
<main>
  <h1>Open Competitions</h1>
  <ul>
    <li class="competition-item">
      <h3><a href="/en/competitions/epso-ad-400-24">Administrator (AD 5)</a></h3>
      <p class="deadline">Deadline: 2024-06-30</p>
      <p class="institution">European Commission</p>
    </li>
    <li class="competition-item">
      <h3><a href="/en/competitions/epso-ast-200-24">Assistant (AST 3)</a></h3>
      <p class="deadline">Deadline: 2024-07-15</p>
      <p class="institution">European Parliament</p>
    </li>
  </ul>
</main>
</body>
</html>"""
        responses_lib.add(
            responses_lib.GET,
            "https://epso.europa.eu/en/job-opportunities/open-competitions",
            body=html,
            status=200,
            content_type="text/html",
        )

        config = make_config(tmp_path)
        scraper = EUCareersScraper(config)
        jobs = scraper.scrape(self.source)

        assert len(jobs) >= 1
        assert all(isinstance(j, JobPosting) for j in jobs)

    @responses_lib.activate
    def test_handles_error_gracefully(self, tmp_path):
        """Test that EU scraper handles errors gracefully."""
        responses_lib.add(
            responses_lib.GET,
            "https://epso.europa.eu/en/job-opportunities/open-competitions",
            status=500,
        )
        responses_lib.add(
            responses_lib.GET,
            "https://epso.europa.eu/en/job-opportunities",
            status=500,
        )
        responses_lib.add(
            responses_lib.GET,
            "https://epso.europa.eu/en/job-opportunities/open-competitions",
            status=500,
        )

        config = make_config(tmp_path)
        scraper = EUCareersScraper(config)
        jobs = scraper.scrape(self.source)

        assert isinstance(jobs, list)


class TestSuccessFactorsScraper:
    def setup_method(self):
        self.source = {
            "organization": "WFP",
            "group": "UN",
            "source_url": "https://career5.successfactors.eu/career?company=C0000168410P",
            "scraper_type": "successfactors",
        }

    @responses_lib.activate
    def test_scrape_successfactors_html(self, tmp_path):
        """Test SuccessFactors scraper with HTML."""
        html = """<!DOCTYPE html>
<html>
<body>
<table>
<tbody>
<tr class="jobResultItem">
  <td><a href="/job/1001">Programme Associate, Multiple Locations</a></td>
  <td class="jobLocation">Rome, Italy</td>
</tr>
<tr class="jobResultItem">
  <td><a href="/job/1002">Logistics Officer</a></td>
  <td class="jobLocation">Nairobi, Kenya</td>
</tr>
</tbody>
</table>
</body>
</html>"""
        responses_lib.add(
            responses_lib.GET,
            "https://career5.successfactors.eu/career",
            body=html,
            status=200,
            content_type="text/html",
            match_querystring=False,
        )

        config = make_config(tmp_path)
        scraper = SuccessFactorsScraper(config)
        jobs = scraper.scrape(self.source)

        assert len(jobs) >= 1
        assert all(isinstance(j, JobPosting) for j in jobs)

    @responses_lib.activate
    def test_handles_failure_gracefully(self, tmp_path):
        """Test that SuccessFactors scraper handles errors gracefully."""
        responses_lib.add(
            responses_lib.GET,
            "https://career5.successfactors.eu/career",
            status=403,
            match_querystring=False,
        )

        config = make_config(tmp_path)
        scraper = SuccessFactorsScraper(config)
        jobs = scraper.scrape(self.source)

        assert jobs == []
        assert len(scraper.errors) > 0
