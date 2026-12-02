"""API routes for ranked job matches and on-demand matching."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.database.session import get_db
from app.modules.matching.schemas import JobMatchRead, MatchRunResponse
from app.modules.matching.service import list_matches_for_user, run_matching_for_user
from app.modules.users.models import User

matches_router = APIRouter(prefix="/matches", tags=["matches"])


@matches_router.get("", response_model=list[JobMatchRead])
async def get_matches(
    min_score: float | None = Query(default=None, ge=0, le=100),
    eligible_only: bool = Query(default=True),
    profile_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[JobMatchRead]:
    """List ranked job matches with deterministic breakdown and AI explanation."""
    return await list_matches_for_user(
        db,
        current_user,
        min_score=min_score,
        eligible_only=eligible_only,
        profile_id=profile_id,
        limit=limit,
        offset=offset,
    )


@matches_router.post("/run", response_model=MatchRunResponse)
async def trigger_matching(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MatchRunResponse:
    """Evaluate existing collected jobs against the current user's active profiles."""
    return await run_matching_for_user(db, current_user)
