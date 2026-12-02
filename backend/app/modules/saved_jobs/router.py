"""API routes for bookmarking and listing saved jobs."""

import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.database.session import get_db
from app.modules.saved_jobs.schemas import SavedJobRead, SaveJobRequest
from app.modules.saved_jobs.service import (
    list_saved_jobs_for_user,
    save_job_for_user,
    unsave_job_for_user,
)
from app.modules.users.models import User

saved_jobs_router = APIRouter(tags=["saved_jobs"])


@saved_jobs_router.post(
    "/jobs/{job_id}/save", response_model=SavedJobRead, status_code=status.HTTP_201_CREATED
)
async def save_job(
    job_id: uuid.UUID,
    payload: SaveJobRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SavedJobRead:
    """Save/bookmark a vacancy for the current user."""
    notes = payload.notes if payload else ""
    return await save_job_for_user(db, current_user, job_id, notes=notes)


@saved_jobs_router.get("/saved-jobs", response_model=list[SavedJobRead])
async def list_saved_jobs(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SavedJobRead]:
    """List the current user's bookmarked vacancies."""
    return await list_saved_jobs_for_user(db, current_user)


@saved_jobs_router.delete("/jobs/{job_id}/save", status_code=status.HTTP_204_NO_CONTENT)
async def delete_saved_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Remove a vacancy from the current user's saved list."""
    await unsave_job_for_user(db, current_user, job_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
