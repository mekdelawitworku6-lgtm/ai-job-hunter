"""API routes for admin job source management and user source subscriptions."""

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, require_roles
from app.core.security import UserRole
from app.database.session import get_db
from app.modules.job_sources.schemas import (
    JobSourceCreate,
    JobSourceRead,
    JobSourceUpdate,
    UserSourceRead,
    UserSourcesUpdateRequest,
)
from app.modules.job_sources.service import (
    create_job_source,
    get_user_sources,
    list_job_sources,
    update_job_source,
    update_user_sources,
)
from app.modules.users.models import User

sources_router = APIRouter(prefix="/sources", tags=["sources"])
me_sources_router = APIRouter(prefix="/me/sources", tags=["sources"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@sources_router.get("", response_model=list[JobSourceRead])
async def list_sources(
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[JobSourceRead]:
    """List all system-wide job sources (admin and super admin)."""
    sources = await list_job_sources(db)
    return [JobSourceRead.model_validate(s) for s in sources]


@sources_router.post("", response_model=JobSourceRead, status_code=status.HTTP_201_CREATED)
async def add_source(
    payload: JobSourceCreate,
    request: Request,
    actor: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> JobSourceRead:
    """Add a new system-wide job source (admin and super admin)."""
    source = await create_job_source(db, actor, payload, ip_address=_client_ip(request))
    return JobSourceRead.model_validate(source)


@sources_router.patch("/{source_id}", response_model=JobSourceRead)
async def patch_source(
    source_id: uuid.UUID,
    payload: JobSourceUpdate,
    request: Request,
    actor: User = Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> JobSourceRead:
    """Pause, resume, or update filters on a system-wide job source."""
    source = await update_job_source(db, actor, source_id, payload, ip_address=_client_ip(request))
    return JobSourceRead.model_validate(source)


@me_sources_router.get("", response_model=list[UserSourceRead])
async def read_my_sources(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[UserSourceRead]:
    """List available sources and the current user's subscriptions/filters."""
    return await get_user_sources(db, current_user)


@me_sources_router.put("", response_model=list[UserSourceRead])
async def write_my_sources(
    payload: UserSourcesUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[UserSourceRead]:
    """Update the current user's selected sources and keyword filters."""
    return await update_user_sources(db, current_user, payload.sources)
