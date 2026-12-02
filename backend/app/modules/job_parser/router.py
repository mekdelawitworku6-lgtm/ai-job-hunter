"""API routes for browsing collected jobs and viewing full vacancy text."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.database.session import get_db
from app.modules.job_parser.schemas import JobDetailRead, JobSummaryRead
from app.modules.job_parser.service import get_job_detail, list_jobs
from app.modules.users.models import User

jobs_router = APIRouter(prefix="/jobs", tags=["jobs"])


@jobs_router.get("", response_model=list[JobSummaryRead])
async def browse_jobs(
    q: str | None = Query(default=None),
    location: str | None = Query(default=None),
    is_remote: bool | None = Query(default=None),
    source_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[JobSummaryRead]:
    """Browse and filter collected job vacancies."""
    jobs = await list_jobs(
        db,
        q=q,
        location=location,
        is_remote=is_remote,
        source_id=source_id,
        limit=limit,
        offset=offset,
    )
    return [JobSummaryRead.model_validate(job) for job in jobs]


@jobs_router.get("/{job_id}", response_model=JobDetailRead)
async def read_job(
    job_id: uuid.UUID,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobDetailRead:
    """View job details including original raw text and extracted skills."""
    return await get_job_detail(db, job_id)
