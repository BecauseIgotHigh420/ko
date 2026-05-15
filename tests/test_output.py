"""Tests for output functions."""

import csv
import json
from datetime import date, datetime
from pathlib import Path

import pytest

from job_scraper.models import JobPosting
from job_scraper.output import deduplicate, save_csv, save_json, save_html, to_dict


def make_job(
    org: str = "Test Org",
    title: str = "Test Job",
    url: str = "https://example.com/job/1",
    location: str = None,
    country: str = None,
    status: str = "active",
) -> JobPosting:
    return JobPosting(
        organization=org,
        organization_group="Test Group",
        job_title=title,
        job_url=url,
        source_url="https://example.com/jobs",
        scraped_at=datetime(2024, 6, 15, 10, 0, 0),
        location=location,
        country=country,
        status=status,
    )


class TestDeduplicate:
    def test_removes_exact_duplicate(self):
        job1 = make_job(org="UN", title="Officer", url="https://un.org/job/1", location="Geneva")
        job2 = make_job(org="UN", title="Officer", url="https://un.org/job/1", location="Geneva")
        result = deduplicate([job1, job2])
        assert len(result) == 1

    def test_keeps_different_jobs(self):
        job1 = make_job(org="UN", title="Officer A", url="https://un.org/job/1")
        job2 = make_job(org="UN", title="Officer B", url="https://un.org/job/2")
        result = deduplicate([job1, job2])
        assert len(result) == 2

    def test_keeps_same_title_different_org(self):
        job1 = make_job(org="UNICEF", title="Analyst", url="https://unicef.org/job/1")
        job2 = make_job(org="WHO", title="Analyst", url="https://who.org/job/1")
        result = deduplicate([job1, job2])
        assert len(result) == 2

    def test_empty_list(self):
        assert deduplicate([]) == []

    def test_single_job(self):
        job = make_job()
        result = deduplicate([job])
        assert len(result) == 1

    def test_preserves_first_occurrence(self):
        job1 = make_job(title="Job A", url="https://example.com/job/1", status="active")
        job2 = make_job(title="Job A", url="https://example.com/job/1", status="partial")
        result = deduplicate([job1, job2])
        assert len(result) == 1
        assert result[0].status == "active"  # First occurrence kept

    def test_dedup_is_case_insensitive(self):
        job1 = make_job(org="unicef", title="analyst", url="https://example.com/job/1")
        job2 = make_job(org="UNICEF", title="ANALYST", url="https://example.com/job/1")
        result = deduplicate([job1, job2])
        assert len(result) == 1

    def test_many_jobs_with_duplicates(self):
        jobs = [make_job(title=f"Job {i % 5}", url=f"https://example.com/job/{i % 5}") for i in range(20)]
        result = deduplicate(jobs)
        assert len(result) == 5


class TestToDict:
    def test_returns_dict(self):
        job = make_job()
        d = to_dict(job)
        assert isinstance(d, dict)

    def test_contains_all_fields(self):
        job = make_job()
        d = to_dict(job)
        assert "organization" in d
        assert "job_title" in d
        assert "job_url" in d
        assert "scraped_at" in d

    def test_date_fields_are_strings(self):
        job = make_job()
        job = JobPosting(
            **{**job.model_dump(), "publication_date": date(2024, 1, 1), "deadline_date": date(2024, 12, 31)}
        )
        d = to_dict(job)
        assert isinstance(d["publication_date"], str)
        assert isinstance(d["deadline_date"], str)
        assert d["publication_date"] == "2024-01-01"
        assert d["deadline_date"] == "2024-12-31"

    def test_scraped_at_is_string(self):
        job = make_job()
        d = to_dict(job)
        assert isinstance(d["scraped_at"], str)


class TestSaveCsv:
    def test_creates_file(self, tmp_path):
        jobs = [make_job()]
        path = tmp_path / "output" / "jobs.csv"
        save_csv(jobs, path)
        assert path.exists()

    def test_creates_parent_dir(self, tmp_path):
        jobs = [make_job()]
        path = tmp_path / "nested" / "dir" / "jobs.csv"
        save_csv(jobs, path)
        assert path.exists()

    def test_valid_csv_content(self, tmp_path):
        jobs = [
            make_job(org="UNICEF", title="Job A", url="https://example.com/1"),
            make_job(org="WHO", title="Job B", url="https://example.com/2"),
        ]
        path = tmp_path / "jobs.csv"
        save_csv(jobs, path)

        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert len(rows) == 2
        assert rows[0]["organization"] == "UNICEF"
        assert rows[0]["job_title"] == "Job A"
        assert rows[1]["organization"] == "WHO"

    def test_empty_list_does_not_create_file(self, tmp_path):
        path = tmp_path / "empty.csv"
        save_csv([], path)
        # Empty list should not write anything
        assert not path.exists()

    def test_csv_has_header_row(self, tmp_path):
        jobs = [make_job()]
        path = tmp_path / "jobs.csv"
        save_csv(jobs, path)

        lines = path.read_text(encoding="utf-8").splitlines()
        assert "organization" in lines[0]
        assert "job_title" in lines[0]


class TestSaveJson:
    def test_creates_file(self, tmp_path):
        jobs = [make_job()]
        path = tmp_path / "jobs.json"
        save_json(jobs, path)
        assert path.exists()

    def test_valid_json(self, tmp_path):
        jobs = [make_job(org="UNICEF", title="Test")]
        path = tmp_path / "jobs.json"
        save_json(jobs, path)

        with open(path, encoding="utf-8") as f:
            data = json.load(f)

        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["organization"] == "UNICEF"
        assert data[0]["job_title"] == "Test"

    def test_empty_list_creates_empty_array(self, tmp_path):
        path = tmp_path / "empty.json"
        save_json([], path)
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        assert data == []

    def test_dates_serialized_as_strings(self, tmp_path):
        job = JobPosting(
            organization="Test",
            organization_group="Group",
            job_title="Test Job",
            job_url="https://example.com/job",
            source_url="https://example.com",
            scraped_at=datetime(2024, 1, 15),
            publication_date=date(2024, 1, 1),
            deadline_date=date(2024, 12, 31),
        )
        path = tmp_path / "jobs.json"
        save_json([job], path)

        with open(path, encoding="utf-8") as f:
            data = json.load(f)

        assert data[0]["publication_date"] == "2024-01-01"
        assert data[0]["deadline_date"] == "2024-12-31"

    def test_creates_parent_dir(self, tmp_path):
        jobs = [make_job()]
        path = tmp_path / "nested" / "output" / "jobs.json"
        save_json(jobs, path)
        assert path.exists()

    def test_multiple_jobs(self, tmp_path):
        jobs = [make_job(title=f"Job {i}", url=f"https://example.com/job/{i}") for i in range(10)]
        path = tmp_path / "jobs.json"
        save_json(jobs, path)

        with open(path, encoding="utf-8") as f:
            data = json.load(f)

        assert len(data) == 10


class TestSaveHtml:
    def test_creates_file(self, tmp_path):
        jobs = [make_job()]
        path = tmp_path / "jobs.html"
        save_html(jobs, path)
        assert path.exists()

    def test_html_content(self, tmp_path):
        jobs = [make_job(org="UNICEF", title="Test Job")]
        path = tmp_path / "jobs.html"
        save_html(jobs, path)

        content = path.read_text(encoding="utf-8")
        assert "<!DOCTYPE html>" in content
        assert "UNICEF" in content

    def test_has_filter_elements(self, tmp_path):
        jobs = [make_job()]
        path = tmp_path / "jobs.html"
        save_html(jobs, path)

        content = path.read_text(encoding="utf-8")
        assert "searchInput" in content
        assert "groupFilter" in content
        assert "orgFilter" in content

    def test_contains_jobs_data(self, tmp_path):
        jobs = [make_job(title="Unique Job XYZ")]
        path = tmp_path / "jobs.html"
        save_html(jobs, path)

        content = path.read_text(encoding="utf-8")
        assert "Unique Job XYZ" in content

    def test_empty_jobs(self, tmp_path):
        path = tmp_path / "empty.html"
        save_html([], path)
        content = path.read_text(encoding="utf-8")
        assert "<!DOCTYPE html>" in content
