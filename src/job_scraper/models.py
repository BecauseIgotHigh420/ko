"""Pydantic models for job postings."""

from datetime import datetime, date
from typing import Optional
from pydantic import BaseModel, field_validator
import hashlib


class JobPosting(BaseModel):
    organization: str
    organization_group: str
    job_title: str
    location: Optional[str] = None
    country: Optional[str] = None
    contract_type: Optional[str] = None
    grade_or_level: Optional[str] = None
    department: Optional[str] = None
    publication_date: Optional[date] = None
    deadline_date: Optional[date] = None
    job_url: str
    source_url: str
    remote_or_hybrid: Optional[str] = None
    raw_description_short: Optional[str] = None
    scraped_at: datetime
    status: str = "active"

    @field_validator("job_title", "organization", "organization_group", "job_url", "source_url", mode="before")
    @classmethod
    def strip_strings(cls, v: str) -> str:
        if isinstance(v, str):
            return v.strip()
        return v

    @property
    def dedup_key(self) -> str:
        org = self.organization.lower().strip()
        title = self.job_title.lower().strip()
        loc = (self.location or "").lower().strip()
        url = self.job_url.lower().strip()
        raw = f"{org}|{title}|{loc}|{url}"
        return hashlib.md5(raw.encode()).hexdigest()

    model_config = {"str_strip_whitespace": True}
