"""Pydantic schemas for system job sources and per-user source subscriptions."""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class SourceType(StrEnum):
    """Supported job source types."""

    TELEGRAM_CHANNEL = "telegram_channel"
    TELEGRAM_GROUP = "telegram_group"
    WEBSITE = "website"
    EMAIL = "email"


class JobSourceCreate(BaseModel):
    """Create a new system-wide job source (admin only)."""

    name: str = Field(min_length=1, max_length=120)
    source_type: SourceType
    identifier: str = Field(min_length=2, max_length=255)
    enabled: bool = True
    keyword_filters: list[str] = Field(default_factory=list)


class JobSourceUpdate(BaseModel):
    """Pause, resume, or update filters on a system-wide job source."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    enabled: bool | None = None
    keyword_filters: list[str] | None = None


class JobSourceRead(BaseModel):
    """System-wide job source representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    source_type: str
    identifier: str
    enabled: bool
    keyword_filters: list[str]
    last_message_id: str | None
    last_checked_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class UserSourcePreferenceItem(BaseModel):
    """Per-user source subscription toggle and custom keyword filter."""

    source_id: uuid.UUID
    enabled: bool = True
    keyword_filters: list[str] = Field(default_factory=list)


class UserSourceRead(BaseModel):
    """Combined system source info with the calling user's subscription settings."""

    source_id: uuid.UUID
    name: str
    source_type: str
    identifier: str
    system_enabled: bool
    subscribed: bool
    keyword_filters: list[str]


class UserSourcesUpdateRequest(BaseModel):
    """Bulk replace/update user source subscriptions."""

    sources: list[UserSourcePreferenceItem]
