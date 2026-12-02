"""API routes for Telegram account linking and notification history."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.database.session import get_db
from app.modules.notifications.schemas import NotificationRead, TelegramLinkCodeResponse
from app.modules.notifications.service import (
    create_telegram_link_code,
    list_user_notifications,
)
from app.modules.users.models import User

telegram_router = APIRouter(prefix="/telegram", tags=["notifications"])
notifications_router = APIRouter(prefix="/notifications", tags=["notifications"])


@telegram_router.post(
    "/link-code", response_model=TelegramLinkCodeResponse, status_code=status.HTTP_201_CREATED
)
async def generate_link_code(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TelegramLinkCodeResponse:
    """Create a one-time code to link the user's Telegram account via /start <code>."""
    return await create_telegram_link_code(db, current_user)


@notifications_router.get("", response_model=list[NotificationRead])
async def get_notifications(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationRead]:
    """View Telegram alerts delivered to the current user."""
    return await list_user_notifications(db, current_user)
