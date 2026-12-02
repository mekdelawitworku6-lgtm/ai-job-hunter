"""Service layer for user-scoped job application tracking."""

import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.applications.models import Application
from app.modules.applications.schemas import (
    ApplicationCreate,
    ApplicationRead,
    ApplicationStatus,
    ApplicationUpdate,
)
from app.modules.job_parser.models import Job
from app.modules.users.models import User


async def create_or_update_application(
    db: AsyncSession, user: User, payload: ApplicationCreate
) -> ApplicationRead:
    """Track a job application for the calling user."""
    job = await db.get(Job, payload.job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    now = datetime.now(UTC)
    res = await db.execute(
        select(Application).where(
            Application.user_id == user.id, Application.job_id == payload.job_id
        )
    )
    app_row = res.scalar_one_or_none()
    applied_at = payload.applied_at or (
        now if payload.status == ApplicationStatus.APPLIED else None
    )

    if app_row is None:
        app_row = Application(
            user_id=user.id,
            job_id=payload.job_id,
            status=payload.status.value,
            applied_at=applied_at,
            notes=payload.notes.strip(),
            history=[{"status": payload.status.value, "at": now.isoformat(), "notes": payload.notes.strip()}],
        )
        db.add(app_row)
    else:
        history = list(app_row.history or [])
        history.append(
            {"status": payload.status.value, "at": now.isoformat(), "notes": payload.notes.strip()}
        )
        app_row.status = payload.status.value
        if applied_at and app_row.applied_at is None:
            app_row.applied_at = applied_at
        if payload.notes.strip():
            app_row.notes = payload.notes.strip()
        app_row.history = history

    await db.commit()
    await db.refresh(app_row)
    return ApplicationRead(
        id=app_row.id,
        job_id=app_row.job_id,
        status=app_row.status,
        applied_at=app_row.applied_at,
        notes=app_row.notes,
        history=list(app_row.history or []),
        created_at=app_row.created_at,
        updated_at=app_row.updated_at,
        job_title=job.title,
        company=job.company,
    )


async def list_applications_for_user(db: AsyncSession, user: User) -> list[ApplicationRead]:
    """List applications strictly owned by the calling user."""
    res = await db.execute(
        select(Application, Job)
        .join(Job, Application.job_id == Job.id)
        .where(Application.user_id == user.id)
        .order_by(Application.updated_at.desc())
    )
    return [
        ApplicationRead(
            id=app_row.id,
            job_id=app_row.job_id,
            status=app_row.status,
            applied_at=app_row.applied_at,
            notes=app_row.notes,
            history=list(app_row.history or []),
            created_at=app_row.created_at,
            updated_at=app_row.updated_at,
            job_title=job.title,
            company=job.company,
        )
        for app_row, job in res.all()
    ]


async def update_application_for_user(
    db: AsyncSession,
    user: User,
    application_id: uuid.UUID,
    payload: ApplicationUpdate,
) -> ApplicationRead:
    """Update status/notes on an application strictly owned by the calling user."""
    res = await db.execute(
        select(Application).where(
            Application.id == application_id, Application.user_id == user.id
        )
    )
    app_row = res.scalar_one_or_none()
    if app_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found."
        )

    now = datetime.now(UTC)
    history = list(app_row.history or [])
    if payload.status is not None:
        app_row.status = payload.status.value
        if payload.status == ApplicationStatus.APPLIED and app_row.applied_at is None:
            app_row.applied_at = now
    if payload.notes is not None:
        app_row.notes = payload.notes.strip()

    history.append(
        {"status": app_row.status, "at": now.isoformat(), "notes": app_row.notes}
    )
    app_row.history = history

    await db.commit()
    await db.refresh(app_row)
    job = await db.get(Job, app_row.job_id)
    return ApplicationRead(
        id=app_row.id,
        job_id=app_row.job_id,
        status=app_row.status,
        applied_at=app_row.applied_at,
        notes=app_row.notes,
        history=list(app_row.history or []),
        created_at=app_row.created_at,
        updated_at=app_row.updated_at,
        job_title=job.title if job else None,
        company=job.company if job else None,
    )
