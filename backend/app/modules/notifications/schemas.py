"""Pydantic schemas for Telegram linking and notification logs."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class TelegramLinkCodeResponse(BaseModel):
    """One-time code used with /start <code> in the Telegram bot."""

    code: str
    expires_at: datetime


class NotificationRead(BaseModel):
    """Telegram alert delivery log returned to the owning user."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_match_id: uuid.UUID
    channel: str
    delivered: bool
    telegram_message_id: str | None
    error_message: str | None
    sent_at: datetime | None
    created_at: datetime
    job_title: str | None = None
    score: float | None = None
