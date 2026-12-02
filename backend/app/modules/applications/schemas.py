"""Pydantic schemas for tracking job applications."""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ApplicationStatus(StrEnum):
    """Allowed lifecycle states for a user's job application."""

    SAVED = "saved"
    APPLIED = "applied"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"


class ApplicationCreate(BaseModel):
    """Create or upsert an application record for a vacancy."""

    job_id: uuid.UUID
    status: ApplicationStatus = ApplicationStatus.APPLIED
    notes: str = ""
    applied_at: datetime | None = None


class ApplicationUpdate(BaseModel):
    """Update status or notes on a tracked application."""

    status: ApplicationStatus | None = None
    notes: str | None = None


class ApplicationRead(BaseModel):
    """Application tracking details returned to the owning user."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    status: str
    applied_at: datetime | None
    notes: str
    history: list[dict] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    job_title: str | None = None
    company: str | None = None
