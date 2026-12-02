"""Pydantic schemas for job matching results."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class JobMatchRead(BaseModel):
    """Ranked match result with deterministic breakdown and optional AI explanation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    profile_id: uuid.UUID
    job_id: uuid.UUID
    eligible: bool
    ineligible_reasons: list[str] = Field(default_factory=list)
    score: float
    score_breakdown: dict[str, float] = Field(default_factory=dict)
    ai_explanation: str | None = None
    missing_skills: list[str] = Field(default_factory=list)
    recommendation: str | None = None
    created_at: datetime

    # Joined vacancy context
    job_title: str | None = None
    company: str | None = None
    location: str | None = None
    is_remote: bool | None = None
    deadline: datetime | None = None
    application_url: str | None = None
    source_name: str | None = None


class MatchRunResponse(BaseModel):
    """Summary returned when triggering matching on demand."""

    evaluated: int
    eligible_count: int
    above_threshold_count: int
