"""Analytics overview endpoint for user dashboard metrics and source quality."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.database.session import get_db
from app.modules.applications.models import Application
from app.modules.job_parser.models import Job
from app.modules.job_sources.models import JobSource
from app.modules.matching.models import JobMatch
from app.modules.notifications.models import Notification
from app.modules.saved_jobs.models import SavedJob
from app.modules.users.models import User

analytics_router = APIRouter(prefix="/analytics", tags=["analytics"])


class SourceMatchMetric(BaseModel):
    """Per-source vacancy and high-match performance for Analytics view."""

    source_name: str
    total_jobs: int
    eligible_matches: int
    avg_score: float


class DashboardOverviewRead(BaseModel):
    """Summary counters and source analytics for the signed-in user."""

    collected_jobs: int
    eligible_matches: int
    saved_jobs: int
    applications: int
    delivered_notifications: int
    source_metrics: list[SourceMatchMetric]


@analytics_router.get("/overview", response_model=DashboardOverviewRead)
async def get_dashboard_overview(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DashboardOverviewRead:
    """Return Overview counts and per-source match analytics for the current user."""
    jobs_count = int((await db.execute(select(func.count(Job.id)))).scalar_one() or 0)
    matches_count = int(
        (
            await db.execute(
                select(func.count(JobMatch.id)).where(
                    JobMatch.user_id == current_user.id, JobMatch.eligible.is_(True)
                )
            )
        ).scalar_one()
        or 0
    )
    saved_count = int(
        (
            await db.execute(
                select(func.count(SavedJob.id)).where(SavedJob.user_id == current_user.id)
            )
        ).scalar_one()
        or 0
    )
    apps_count = int(
        (
            await db.execute(
                select(func.count(Application.id)).where(Application.user_id == current_user.id)
            )
        ).scalar_one()
        or 0
    )
    notifs_count = int(
        (
            await db.execute(
                select(func.count(Notification.id)).where(
                    Notification.user_id == current_user.id, Notification.delivered.is_(True)
                )
            )
        ).scalar_one()
        or 0
    )

    metrics_res = await db.execute(
        select(
            JobSource.name,
            func.count(func.distinct(Job.id)).label("total_jobs"),
            func.count(
                case(
                    (
                        (JobMatch.user_id == current_user.id) & (JobMatch.eligible.is_(True)),
                        JobMatch.id,
                    )
                )
            ).label("eligible_matches"),
            func.avg(
                case(
                    (
                        (JobMatch.user_id == current_user.id) & (JobMatch.eligible.is_(True)),
                        JobMatch.score,
                    )
                )
            ).label("avg_score"),
        )
        .outerjoin(Job, Job.source_id == JobSource.id)
        .outerjoin(JobMatch, JobMatch.job_id == Job.id)
        .group_by(JobSource.id, JobSource.name)
        .order_by(JobSource.name.asc())
    )
    source_metrics = [
        SourceMatchMetric(
            source_name=name,
            total_jobs=int(total or 0),
            eligible_matches=int(elig or 0),
            avg_score=round(float(avg or 0.0), 1),
        )
        for name, total, elig, avg in metrics_res.all()
    ]

    return DashboardOverviewRead(
        collected_jobs=jobs_count,
        eligible_matches=matches_count,
        saved_jobs=saved_count,
        applications=apps_count,
        delivered_notifications=notifs_count,
        source_metrics=source_metrics,
    )
