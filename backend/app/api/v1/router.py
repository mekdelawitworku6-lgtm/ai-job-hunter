"""API v1 router aggregating module endpoints."""

from fastapi import APIRouter

from app.modules.applications.router import applications_router
from app.modules.cv_parser.router import cv_router, settings_router
from app.modules.job_parser.router import jobs_router
from app.modules.job_sources.router import me_sources_router, sources_router
from app.modules.matching.analytics_router import analytics_router
from app.modules.matching.router import matches_router
from app.modules.notifications.router import notifications_router, telegram_router
from app.modules.saved_jobs.router import saved_jobs_router
from app.modules.users.router import admin_router, auth_router, superadmin_router

api_router = APIRouter()


@api_router.get("/health", tags=["health"])
async def api_health() -> dict[str, str]:
    """Verify API v1 routing is active."""
    return {"status": "ok", "version": "v1"}


api_router.include_router(auth_router)
api_router.include_router(admin_router)
api_router.include_router(superadmin_router)
api_router.include_router(cv_router)
api_router.include_router(settings_router)
api_router.include_router(sources_router)
api_router.include_router(me_sources_router)
api_router.include_router(jobs_router)
api_router.include_router(matches_router)
api_router.include_router(analytics_router)
api_router.include_router(saved_jobs_router)
api_router.include_router(applications_router)
api_router.include_router(telegram_router)
api_router.include_router(notifications_router)
