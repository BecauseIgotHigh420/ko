"""Tests for JobPosting model."""

from datetime import date, datetime

import pytest

from job_scraper.models import JobPosting


def make_job(**kwargs) -> JobPosting:
    """Helper to create a valid JobPosting with defaults."""
    defaults = dict(
        organization="Test Org",
        organization_group="Test Group",
        job_title="Test Job Title",
        job_url="https://example.com/job/123",
        source_url="https://example.com/jobs",
        scraped_at=datetime(2024, 1, 15, 10, 0, 0),
    )
    defaults.update(kwargs)
    return JobPosting(**defaults)


class TestJobPostingCreation:
    def test_minimal_valid_job(self):
        job = make_job()
        assert job.organization == "Test Org"
        assert job.job_title == "Test Job Title"
        assert job.status == "active"

    def test_full_valid_job(self):
        job = make_job(
            location="Geneva, Switzerland",
            country="Switzerland",
            contract_type="Fixed-term",
            grade_or_level="P-4",
            department="Operations",
            publication_date=date(2024, 1, 1),
            deadline_date=date(2024, 12, 31),
            remote_or_hybrid="Hybrid",
            raw_description_short="Short description.",
            status="active",
        )
        assert job.location == "Geneva, Switzerland"
        assert job.country == "Switzerland"
        assert job.contract_type == "Fixed-term"
        assert job.grade_or_level == "P-4"
        assert job.publication_date == date(2024, 1, 1)
        assert job.deadline_date == date(2024, 12, 31)

    def test_optional_fields_default_none(self):
        job = make_job()
        assert job.location is None
        assert job.country is None
        assert job.contract_type is None
        assert job.grade_or_level is None
        assert job.department is None
        assert job.publication_date is None
        assert job.deadline_date is None
        assert job.remote_or_hybrid is None
        assert job.raw_description_short is None

    def test_status_default_active(self):
        job = make_job()
        assert job.status == "active"

    def test_status_partial(self):
        job = make_job(status="partial")
        assert job.status == "partial"


class TestJobPostingValidation:
    def test_strips_whitespace_from_strings(self):
        job = make_job(
            organization="  United Nations  ",
            job_title="  Senior Officer  ",
        )
        assert job.organization == "United Nations"
        assert job.job_title == "Senior Officer"

    def test_missing_required_field_raises(self):
        with pytest.raises(Exception):
            JobPosting(
                organization="Test",
                # missing job_title
                job_url="https://example.com",
                source_url="https://example.com",
                scraped_at=datetime.utcnow(),
            )

    def test_missing_organization_raises(self):
        with pytest.raises(Exception):
            JobPosting(
                organization_group="Test",
                job_title="Test",
                job_url="https://example.com",
                source_url="https://example.com",
                scraped_at=datetime.utcnow(),
            )

    def test_date_field_accepts_date_object(self):
        job = make_job(publication_date=date(2024, 6, 15))
        assert job.publication_date == date(2024, 6, 15)

    def test_scraped_at_is_datetime(self):
        now = datetime(2024, 3, 10, 12, 0, 0)
        job = make_job(scraped_at=now)
        assert job.scraped_at == now


class TestDedupKey:
    def test_dedup_key_is_string(self):
        job = make_job()
        assert isinstance(job.dedup_key, str)
        assert len(job.dedup_key) == 32  # MD5 hex digest length

    def test_dedup_key_is_consistent(self):
        job = make_job()
        key1 = job.dedup_key
        key2 = job.dedup_key
        assert key1 == key2

    def test_identical_jobs_have_same_key(self):
        job1 = make_job(
            organization="UN",
            job_title="Officer",
            location="Geneva",
            job_url="https://un.org/job/1",
        )
        job2 = make_job(
            organization="UN",
            job_title="Officer",
            location="Geneva",
            job_url="https://un.org/job/1",
        )
        assert job1.dedup_key == job2.dedup_key

    def test_different_title_produces_different_key(self):
        job1 = make_job(job_title="Officer A")
        job2 = make_job(job_title="Officer B")
        assert job1.dedup_key != job2.dedup_key

    def test_different_url_produces_different_key(self):
        job1 = make_job(job_url="https://example.com/job/1")
        job2 = make_job(job_url="https://example.com/job/2")
        assert job1.dedup_key != job2.dedup_key

    def test_different_org_produces_different_key(self):
        job1 = make_job(organization="UNICEF")
        job2 = make_job(organization="WHO")
        assert job1.dedup_key != job2.dedup_key

    def test_key_ignores_case_differences(self):
        job1 = make_job(
            organization="unicef",
            job_title="senior officer",
            location="geneva",
            job_url="https://example.com/job/1",
        )
        job2 = make_job(
            organization="UNICEF",
            job_title="SENIOR OFFICER",
            location="GENEVA",
            job_url="https://example.com/job/1",
        )
        assert job1.dedup_key == job2.dedup_key

    def test_scraped_at_does_not_affect_key(self):
        job1 = make_job(scraped_at=datetime(2024, 1, 1, 0, 0, 0))
        job2 = make_job(scraped_at=datetime(2024, 6, 15, 12, 30, 0))
        assert job1.dedup_key == job2.dedup_key

    def test_status_does_not_affect_key(self):
        job1 = make_job(status="active")
        job2 = make_job(status="partial")
        assert job1.dedup_key == job2.dedup_key
