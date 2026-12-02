"""ORM model for per-profile job matching results."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.database.types import JSONBCompat, utcnow


class JobMatch(Base):
    """Eligibility, deterministic score, and AI explanation for a profile and job."""

    __tablename__ = "job_matches"
    __table_args__ = (UniqueConstraint("profile_id", "job_id", name="uq_profile_job_match"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("cv_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    eligible: Mapped[bool] = mapped_column(Boolean, nullable=False)
    ineligible_reasons: Mapped[list[str]] = mapped_column(JSONBCompat, default=list, nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    score_breakdown: Mapped[dict] = mapped_column(JSONBCompat, default=dict, nullable=False)
    ai_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    missing_skills: Mapped[list[str]] = mapped_column(JSONBCompat, default=list, nullable=False)
    recommendation: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
