"""Pydantic schemas for raw collected vacancies, normalized jobs, and jobs API."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class RawVacancy(BaseModel):
    """Raw post returned by any collector's fetch() method."""

    external_id: str | None = None
    raw_text: str = Field(min_length=1)
    title: str | None = None
    company: str | None = None
    location: str | None = None
    is_remote: bool | None = None
    deadline: datetime | None = None
    application_url: str | None = None
    posted_at: datetime | None = None


class NormalizedJobData(BaseModel):
    """Standardized vacancy payload ready for persistence and matching."""

    external_id: str | None = None
    fingerprint: str
    raw_text: str
    title: str
    company: str
    location: str
    is_remote: bool
    deadline: datetime | None = None
    education_requirement: str | None = None
    experience_years_min: int | None = None
    application_url: str | None = None
    posted_at: datetime | None = None
    skills: list[tuple[str, str, str]] = Field(default_factory=list)


class JobSummaryRead(BaseModel):
    """Job listing summary returned by GET /api/v1/jobs."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_id: uuid.UUID
    title: str
    company: str
    location: str
    is_remote: bool
    deadline: datetime | None
    education_requirement: str | None
    experience_years_min: int | None
    application_url: str | None
    posted_at: datetime | None
    created_at: datetime


class JobDetailRead(JobSummaryRead):
    """Full job details including original raw text and required skills."""

    raw_text: str
    fingerprint: str
    skills: list[str] = Field(default_factory=list)
