"""Pydantic schemas for authentication, users, invitations, and administration."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.security import UserRole


class UserRead(BaseModel):
    """Public user representation (never exposes password_hash or totp_secret)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    totp_enabled: bool
    telegram_chat_id: str | None
    daily_ai_limit: int | None
    created_at: datetime


class BootstrapRequest(BaseModel):
    """Initial super admin creation payload when database has zero users."""

    email: str = Field(min_length=5, max_length=255)
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """Email + password (+ optional 2FA TOTP code) login payload."""

    email: str
    password: str
    totp_code: str | None = None


class TokenResponse(BaseModel):
    """JWT access token response."""

    access_token: str
    token_type: str = "bearer"
    user: UserRead


class InviteCreateRequest(BaseModel):
    """Payload to generate an invite link/code for a new user."""

    email: str | None = Field(default=None, max_length=255)
    role: UserRole = UserRole.USER
    expires_in_hours: int = Field(default=72, ge=1, le=720)


class InviteRead(BaseModel):
    """Created invitation details."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    email: str | None
    role: str
    expires_at: datetime
    used_at: datetime | None
    created_at: datetime


class AcceptInviteRequest(BaseModel):
    """Invited user onboarding payload."""

    code: str = Field(min_length=8, max_length=64)
    email: str = Field(min_length=5, max_length=255)
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class UserStatusUpdate(BaseModel):
    """Enable or disable a user account."""

    is_active: bool


class AdminCreateRequest(BaseModel):
    """Create a new admin user directly (super admin only)."""

    email: str = Field(min_length=5, max_length=255)
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class GlobalSettingsRead(BaseModel):
    """Global platform settings controlled by super admin."""

    daily_ai_limit_per_user: int = 20
    open_registration: bool = False


class GlobalSettingsUpdate(BaseModel):
    """Update global platform settings."""

    daily_ai_limit_per_user: int | None = Field(default=None, ge=0, le=1000)
    open_registration: bool | None = None


class AuditLogRead(BaseModel):
    """Audit log entry returned to super admin."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    action: str
    target_type: str | None
    target_id: str | None
    details: dict
    ip_address: str | None
    created_at: datetime


class TwoFASetupResponse(BaseModel):
    """TOTP 2FA secret and provisioning URI."""

    secret: str
    provisioning_uri: str


class TwoFAVerifyRequest(BaseModel):
    """TOTP verification code to enable 2FA."""

    code: str = Field(min_length=6, max_length=8)
