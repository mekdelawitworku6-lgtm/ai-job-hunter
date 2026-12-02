"""Service layer for user-scoped bookmarked vacancies."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.job_parser.models import Job
from app.modules.saved_jobs.models import SavedJob
from app.modules.saved_jobs.schemas import SavedJobRead
from app.modules.users.models import User


async def save_job_for_user(
    db: AsyncSession,
    user: User,
    job_id: uuid.UUID,
    notes: str = "",
) -> SavedJobRead:
    """Bookmark a job for the current user (idempotent)."""
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    res = await db.execute(
        select(SavedJob).where(SavedJob.user_id == user.id, SavedJob.job_id == job_id)
    )
    saved = res.scalar_one_or_none()
    if saved is None:
        saved = SavedJob(user_id=user.id, job_id=job_id, notes=notes.strip())
        db.add(saved)
    elif notes.strip():
        saved.notes = notes.strip()

    await db.commit()
    await db.refresh(saved)
    return SavedJobRead(
        id=saved.id,
        job_id=saved.job_id,
        notes=saved.notes,
        created_at=saved.created_at,
        job_title=job.title,
        company=job.company,
        location=job.location,
        application_url=job.application_url,
    )


async def list_saved_jobs_for_user(db: AsyncSession, user: User) -> list[SavedJobRead]:
    """List all bookmarked jobs owned strictly by the calling user."""
    res = await db.execute(
        select(SavedJob, Job)
        .join(Job, SavedJob.job_id == Job.id)
        .where(SavedJob.user_id == user.id)
        .order_by(SavedJob.created_at.desc())
    )
    return [
        SavedJobRead(
            id=saved.id,
            job_id=saved.job_id,
            notes=saved.notes,
            created_at=saved.created_at,
            job_title=job.title,
            company=job.company,
            location=job.location,
            application_url=job.application_url,
        )
        for saved, job in res.all()
    ]


async def unsave_job_for_user(db: AsyncSession, user: User, job_id: uuid.UUID) -> None:
    """Remove a bookmarked job owned by the calling user."""
    res = await db.execute(
        select(SavedJob).where(SavedJob.user_id == user.id, SavedJob.job_id == job_id)
    )
    saved = res.scalar_one_or_none()
    if saved is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved job not found.")
    await db.delete(saved)
    await db.commit()
