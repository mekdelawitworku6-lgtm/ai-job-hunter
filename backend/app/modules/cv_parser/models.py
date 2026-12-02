"""ORM models for uploaded CV documents, editable profiles, and normalized skills."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.database.types import JSONBCompat, utcnow

DEFAULT_SCORE_WEIGHTS: dict[str, int] = {
    "skills": 40,
    "experience": 20,
    "education": 15,
    "location": 15,
    "role": 10,
}


class Skill(Base):
    """Normalized technical and professional skill dictionary."""

    __tablename__ = "skills"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="general", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class CVDocument(Base):
    """Uploaded CV file stored privately per user with version history."""

    __tablename__ = "cv_documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    user = relationship("User", back_populates="cv_documents")


class ProfileSkill(Base):
    """Association between a CVProfile and a normalized Skill."""

    __tablename__ = "profile_skills"
    __table_args__ = (UniqueConstraint("profile_id", "skill_id", name="uq_profile_skill"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("cv_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    skill_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("skills.id", ondelete="CASCADE"), index=True, nullable=False
    )

    profile = relationship("CVProfile", back_populates="profile_skills")
    skill = relationship("Skill")


class CVProfile(Base):
    """Editable job profile derived from a CV (users can have multiple profiles)."""

    __tablename__ = "cv_profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    cv_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("cv_documents.id", ondelete="SET NULL"), nullable=True
    )
    profile_name: Mapped[str] = mapped_column(String(120), default="Primary Profile", nullable=False)
    target_role: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    education_level: Mapped[str] = mapped_column(String(64), default="bachelor", nullable=False)
    experience_years: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    preferred_locations: Mapped[list[str]] = mapped_column(
        JSONBCompat, default=lambda: ["Addis Ababa", "Remote"], nullable=False
    )
    score_threshold: Mapped[int] = mapped_column(Integer, default=70, nullable=False)
    score_weights: Mapped[dict[str, int]] = mapped_column(
        JSONBCompat, default=lambda: dict(DEFAULT_SCORE_WEIGHTS), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    user = relationship("User", back_populates="cv_profiles")
    cv_document = relationship("CVDocument")
    profile_skills = relationship(
        "ProfileSkill", back_populates="profile", cascade="all, delete-orphan"
    )
