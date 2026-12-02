"""Service layer for job ingestion, deduplication, and job browsing."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.cv_parser.models import Skill
from app.modules.cv_parser.service import _upsert_skills
from app.modules.job_parser.models import Job, JobSkill
from app.modules.job_parser.normalizer import normalize_vacancy
from app.modules.job_parser.schemas import JobDetailRead, RawVacancy
from app.modules.job_sources.models import JobSource


@dataclass
class IngestStats:
    """Summary of a collector ingestion run for a source."""

    received: int = 0
    filtered_out: int = 0
    duplicates_skipped: int = 0
    inserted: int = 0
    inserted_job_ids: list[uuid.UUID] = field(default_factory=list)


def matches_source_keywords(raw_text: str, keywords: list[str]) -> bool:
    """Return True if no keywords are configured or at least one matches raw_text."""
    if not keywords:
        return True
    lower = raw_text.lower()
    return any(kw.strip().lower() in lower for kw in keywords if kw.strip())


async def ingest_raw_vacancies(
    db: AsyncSession,
    source: JobSource,
    items: list[RawVacancy],
) -> IngestStats:
    """Filter, normalize, deduplicate, and persist raw vacancies for a JobSource."""
    stats = IngestStats(received=len(items))
    highest_msg_id = source.last_message_id

    for raw in items:
        if raw.external_id and (
            highest_msg_id is None
            or (
                raw.external_id.isdigit()
                and highest_msg_id.isdigit()
                and int(raw.external_id) > int(highest_msg_id)
            )
        ):
            highest_msg_id = raw.external_id

        if not matches_source_keywords(raw.raw_text, source.keyword_filters or []):
            stats.filtered_out += 1
            continue

        normalized = normalize_vacancy(raw)

        dup_check = await db.execute(
            select(Job.id).where(Job.fingerprint == normalized.fingerprint)
        )
        if dup_check.scalar_one_or_none() is not None:
            stats.duplicates_skipped += 1
            continue

        job = Job(
            source_id=source.id,
            external_id=normalized.external_id,
            fingerprint=normalized.fingerprint,
            raw_text=normalized.raw_text,
            title=normalized.title,
            company=normalized.company,
            location=normalized.location,
            is_remote=normalized.is_remote,
            deadline=normalized.deadline,
            education_requirement=normalized.education_requirement,
            experience_years_min=normalized.experience_years_min,
            application_url=normalized.application_url,
            posted_at=normalized.posted_at,
        )
        db.add(job)
        await db.flush()

        skills = await _upsert_skills(db, normalized.skills)
        for skill in skills:
            db.add(JobSkill(job_id=job.id, skill_id=skill.id, is_required=True))

        stats.inserted += 1
        stats.inserted_job_ids.append(job.id)

    source.last_message_id = highest_msg_id
    source.last_checked_at = datetime.now(UTC)
    source.last_error = None
    await db.commit()
    return stats


async def list_jobs(
    db: AsyncSession,
    *,
    q: str | None = None,
    location: str | None = None,
    is_remote: bool | None = None,
    source_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Job]:
    """Query collected jobs with optional search and filtering."""
    stmt = select(Job).order_by(Job.created_at.desc())

    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Job.title.ilike(pattern), Job.company.ilike(pattern), Job.raw_text.ilike(pattern))
        )
    if location:
        stmt = stmt.where(Job.location.ilike(f"%{location.strip()}%"))
    if is_remote is not None:
        stmt = stmt.where(Job.is_remote == is_remote)
    if source_id is not None:
        stmt = stmt.where(Job.source_id == source_id)

    stmt = stmt.offset(max(0, offset)).limit(max(1, min(limit, 100)))
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_job_detail(db: AsyncSession, job_id: uuid.UUID) -> JobDetailRead:
    """Return full job details including original raw text and normalized skills."""
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    skills_res = await db.execute(
        select(Skill.display_name)
        .join(JobSkill, JobSkill.skill_id == Skill.id)
        .where(JobSkill.job_id == job.id)
        .order_by(Skill.display_name.asc())
    )
    skill_names = list(skills_res.scalars().all())

    return JobDetailRead(
        id=job.id,
        source_id=job.source_id,
        title=job.title,
        company=job.company,
        location=job.location,
        is_remote=job.is_remote,
        deadline=job.deadline,
        education_requirement=job.education_requirement,
        experience_years_min=job.experience_years_min,
        application_url=job.application_url,
        posted_at=job.posted_at,
        created_at=job.created_at,
        raw_text=job.raw_text,
        fingerprint=job.fingerprint,
        skills=skill_names,
    )
