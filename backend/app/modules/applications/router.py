"""API routes for tracking job applications."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.database.session import get_db
from app.modules.applications.schemas import (
    ApplicationCreate,
    ApplicationRead,
    ApplicationUpdate,
)
from app.modules.applications.service import (
    create_or_update_application,
    list_applications_for_user,
    update_application_for_user,
)
from app.modules.users.models import User

applications_router = APIRouter(prefix="/applications", tags=["applications"])


@applications_router.post("", response_model=ApplicationRead, status_code=status.HTTP_201_CREATED)
async def track_application(
    payload: ApplicationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApplicationRead:
    """Create or update a tracked job application for the current user."""
    return await create_or_update_application(db, current_user, payload)


@applications_router.get("", response_model=list[ApplicationRead])
async def list_applications(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ApplicationRead]:
    """View the current user's tracked applications."""
    return await list_applications_for_user(db, current_user)


@applications_router.patch("/{application_id}", response_model=ApplicationRead)
async def patch_application(
    application_id: uuid.UUID,
    payload: ApplicationUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApplicationRead:
    """Update status or notes for one of the current user's applications."""
    return await update_application_for_user(db, current_user, application_id, payload)
