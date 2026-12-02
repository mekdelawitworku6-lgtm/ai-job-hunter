"""Pydantic schemas for saved jobs."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SaveJobRequest(BaseModel):
    """Optional note when bookmarking a vacancy."""

    notes: str = ""


class SavedJobRead(BaseModel):
    """Bookmarked vacancy returned to the owning user."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    notes: str
    created_at: datetime
    job_title: str | None = None
    company: str | None = None
    location: str | None = None
    application_url: str | None = None
