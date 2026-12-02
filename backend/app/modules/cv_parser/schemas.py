"""Pydantic schemas for CV documents, editable profiles, and user settings."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.cv_parser.models import DEFAULT_SCORE_WEIGHTS

ALLOWED_WEIGHT_KEYS = set(DEFAULT_SCORE_WEIGHTS.keys())


class CVDocumentRead(BaseModel):
    """Metadata for an uploaded CV document (storage_path intentionally omitted)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str
    content_type: str
    file_size_bytes: int
    version: int
    created_at: datetime


class CVProfileRead(BaseModel):
    """Editable job profile returned to the owning user."""

    id: uuid.UUID
    cv_document_id: uuid.UUID | None
    profile_name: str
    target_role: str
    summary: str
    education_level: str
    experience_years: int
    preferred_locations: list[str]
    score_threshold: int
    score_weights: dict[str, int]
    skills: list[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CVProfileCreate(BaseModel):
    """Create an additional job profile (e.g., Developer vs Accounting)."""

    profile_name: str = Field(min_length=1, max_length=120)
    target_role: str = Field(default="", max_length=180)
    summary: str = ""
    education_level: str = Field(default="bachelor", max_length=64)
    experience_years: int = Field(default=0, ge=0, le=50)
    preferred_locations: list[str] = Field(default_factory=lambda: ["Addis Ababa", "Remote"])
    score_threshold: int = Field(default=70, ge=0, le=100)
    score_weights: dict[str, int] = Field(default_factory=lambda: dict(DEFAULT_SCORE_WEIGHTS))
    skills: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_weights(self) -> "CVProfileCreate":
        if set(self.score_weights.keys()) != ALLOWED_WEIGHT_KEYS:
            raise ValueError(f"score_weights must contain exactly {sorted(ALLOWED_WEIGHT_KEYS)}")
        if any(v < 0 for v in self.score_weights.values()):
            raise ValueError("score_weights values must be non-negative")
        if sum(self.score_weights.values()) != 100:
            raise ValueError("score_weights values must sum to 100")
        return self


class CVProfileUpdate(BaseModel):
    """Partial update to an editable job profile."""

    profile_name: str | None = Field(default=None, min_length=1, max_length=120)
    target_role: str | None = Field(default=None, max_length=180)
    summary: str | None = None
    education_level: str | None = Field(default=None, max_length=64)
    experience_years: int | None = Field(default=None, ge=0, le=50)
    preferred_locations: list[str] | None = None
    score_threshold: int | None = Field(default=None, ge=0, le=100)
    score_weights: dict[str, int] | None = None
    skills: list[str] | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_weights(self) -> "CVProfileUpdate":
        if self.score_weights is not None:
            if set(self.score_weights.keys()) != ALLOWED_WEIGHT_KEYS:
                raise ValueError(
                    f"score_weights must contain exactly {sorted(ALLOWED_WEIGHT_KEYS)}"
                )
            if any(v < 0 for v in self.score_weights.values()):
                raise ValueError("score_weights values must be non-negative")
            if sum(self.score_weights.values()) != 100:
                raise ValueError("score_weights values must sum to 100")
        return self


class CVUploadResponse(BaseModel):
    """Response returned after uploading and parsing a CV."""

    document: CVDocumentRead
    profile: CVProfileRead
    extracted_text_preview: str


class UserSettingsRead(BaseModel):
    """Matching preferences, score weights, and alert threshold for active profile."""

    profile_id: uuid.UUID
    preferred_locations: list[str]
    score_threshold: int
    score_weights: dict[str, int]


class UserSettingsUpdate(BaseModel):
    """Update preferences, weights, and threshold."""

    preferred_locations: list[str] | None = None
    score_threshold: int | None = Field(default=None, ge=0, le=100)
    score_weights: dict[str, int] | None = None

    @model_validator(mode="after")
    def validate_weights(self) -> "UserSettingsUpdate":
        if self.score_weights is not None:
            if set(self.score_weights.keys()) != ALLOWED_WEIGHT_KEYS:
                raise ValueError(
                    f"score_weights must contain exactly {sorted(ALLOWED_WEIGHT_KEYS)}"
                )
            if any(v < 0 for v in self.score_weights.values()):
                raise ValueError("score_weights values must be non-negative")
            if sum(self.score_weights.values()) != 100:
                raise ValueError("score_weights values must sum to 100")
        return self
