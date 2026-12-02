"""Service layer orchestrating 3-stage matching, AI daily quotas, and match queries."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.modules.cv_parser.models import CVProfile, ProfileSkill, Skill
from app.modules.job_parser.models import Job, JobSkill
from app.modules.job_parser.service import matches_source_keywords
from app.modules.job_sources.models import JobSource, UserSource
from app.modules.matching.ai_explainer import AIExplainer, ClaudeExplainer
from app.modules.matching.engine import evaluate_deterministic
from app.modules.matching.models import JobMatch
from app.modules.matching.schemas import JobMatchRead, MatchRunResponse
from app.modules.users.models import PlatformSetting, User


async def _get_user_daily_ai_limit(db: AsyncSession, user: User) -> int:
    if user.daily_ai_limit is not None:
        return user.daily_ai_limit
    setting = await db.get(PlatformSetting, "daily_ai_limit_per_user")
    if setting is not None and setting.value.isdigit():
        return int(setting.value)
    return settings.daily_ai_limit_per_user


async def _count_ai_calls_today(db: AsyncSession, user_id: uuid.UUID) -> int:
    today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    res = await db.execute(
        select(func.count(JobMatch.id)).where(
            JobMatch.user_id == user_id,
            JobMatch.ai_explanation.is_not(None),
            JobMatch.created_at >= today_start,
        )
    )
    return int(res.scalar_one() or 0)


async def _get_job_skills(db: AsyncSession, job_id: uuid.UUID) -> list[str]:
    res = await db.execute(
        select(Skill.display_name)
        .join(JobSkill, JobSkill.skill_id == Skill.id)
        .where(JobSkill.job_id == job_id)
    )
    return list(res.scalars().all())


async def _user_accepts_job(db: AsyncSession, user_id: uuid.UUID, job: Job) -> bool:
    """Check per-user source subscriptions if the user configured any."""
    prefs_res = await db.execute(select(UserSource).where(UserSource.user_id == user_id))
    prefs = list(prefs_res.scalars().all())
    if not prefs:
        return True

    matching_pref = next((p for p in prefs if p.source_id == job.source_id), None)
    if matching_pref is None or not matching_pref.enabled:
        return False
    return matches_source_keywords(job.raw_text, matching_pref.keyword_filters or [])


async def _evaluate_pair(
    db: AsyncSession,
    *,
    job: Job,
    job_skills: list[str],
    profile: CVProfile,
    user: User,
    explainer: AIExplainer,
) -> JobMatch | None:
    """Evaluate a single (job, profile) pair if not already stored."""
    existing = await db.execute(
        select(JobMatch).where(JobMatch.profile_id == profile.id, JobMatch.job_id == job.id)
    )
    if existing.scalar_one_or_none() is not None:
        return None

    profile_skills = [ps.skill.display_name for ps in profile.profile_skills if ps.skill]
    result = evaluate_deterministic(
        job=job,
        job_skills=job_skills,
        profile=profile,
        profile_skills=profile_skills,
    )

    ai_explanation: str | None = None
    recommendation: str | None = None

    if result.eligible and result.score >= profile.score_threshold:
        daily_limit = await _get_user_daily_ai_limit(db, user)
        used_today = await _count_ai_calls_today(db, user.id)
        if used_today < daily_limit:
            ai_res = await explainer.explain(
                profile_summary=profile.summary,
                profile_skills=profile_skills,
                job_title=job.title,
                company=job.company,
                job_text=job.raw_text,
                score=result.score,
                missing_skills=result.missing_skills,
            )
            if ai_res is not None:
                ai_explanation = ai_res.explanation
                recommendation = ai_res.recommendation

        if recommendation is None:
            recommendation = "apply" if result.score >= 80 else "consider"

    match = JobMatch(
        user_id=user.id,
        profile_id=profile.id,
        job_id=job.id,
        eligible=result.eligible,
        ineligible_reasons=result.ineligible_reasons,
        score=result.score,
        score_breakdown=result.score_breakdown,
        ai_explanation=ai_explanation,
        missing_skills=result.missing_skills,
        recommendation=recommendation,
    )
    db.add(match)
    await db.flush()
    return match


async def run_matching_for_jobs(
    db: AsyncSession,
    job_ids: list[uuid.UUID],
    ai_explainer: AIExplainer | None = None,
) -> list[JobMatch]:
    """Evaluate newly ingested jobs against every active user profile."""
    if not job_ids:
        return []

    explainer = ai_explainer or ClaudeExplainer()
    profiles_res = await db.execute(
        select(CVProfile, User)
        .join(User, CVProfile.user_id == User.id)
        .options(selectinload(CVProfile.profile_skills).selectinload(ProfileSkill.skill))
        .where(CVProfile.is_active.is_(True), User.is_active.is_(True))
    )
    active_profiles = list(profiles_res.all())
    if not active_profiles:
        return []

    created_matches: list[JobMatch] = []
    for job_id in job_ids:
        job = await db.get(Job, job_id)
        if job is None:
            continue
        job_skills = await _get_job_skills(db, job.id)
        for profile, user in active_profiles:
            if not await _user_accepts_job(db, user.id, job):
                continue
            match = await _evaluate_pair(
                db,
                job=job,
                job_skills=job_skills,
                profile=profile,
                user=user,
                explainer=explainer,
            )
            if match is not None:
                created_matches.append(match)

    await db.commit()
    return created_matches


async def run_matching_for_user(
    db: AsyncSession,
    user: User,
    ai_explainer: AIExplainer | None = None,
) -> MatchRunResponse:
    """Evaluate all existing jobs against the calling user's active profiles."""
    explainer = ai_explainer or ClaudeExplainer()
    profiles_res = await db.execute(
        select(CVProfile)
        .options(selectinload(CVProfile.profile_skills).selectinload(ProfileSkill.skill))
        .where(CVProfile.user_id == user.id, CVProfile.is_active.is_(True))
    )
    profiles = list(profiles_res.scalars().all())
    if not profiles:
        return MatchRunResponse(evaluated=0, eligible_count=0, above_threshold_count=0)

    jobs_res = await db.execute(select(Job).order_by(Job.created_at.desc()).limit(200))
    jobs = list(jobs_res.scalars().all())

    evaluated = 0
    eligible_count = 0
    above_threshold = 0

    for job in jobs:
        if not await _user_accepts_job(db, user.id, job):
            continue
        job_skills = await _get_job_skills(db, job.id)
        for profile in profiles:
            match = await _evaluate_pair(
                db,
                job=job,
                job_skills=job_skills,
                profile=profile,
                user=user,
                explainer=explainer,
            )
            if match is not None:
                evaluated += 1
                if match.eligible:
                    eligible_count += 1
                    if match.score >= profile.score_threshold:
                        above_threshold += 1

    await db.commit()
    return MatchRunResponse(
        evaluated=evaluated,
        eligible_count=eligible_count,
        above_threshold_count=above_threshold,
    )


async def list_matches_for_user(
    db: AsyncSession,
    user: User,
    *,
    min_score: float | None = None,
    eligible_only: bool = True,
    profile_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[JobMatchRead]:
    """List ranked matches strictly scoped to the calling user."""
    stmt = (
        select(JobMatch, Job, JobSource)
        .join(Job, JobMatch.job_id == Job.id)
        .join(JobSource, Job.source_id == JobSource.id)
        .where(JobMatch.user_id == user.id)
    )
    if eligible_only:
        stmt = stmt.where(JobMatch.eligible.is_(True))
    if min_score is not None:
        stmt = stmt.where(JobMatch.score >= min_score)
    if profile_id is not None:
        stmt = stmt.where(JobMatch.profile_id == profile_id)

    stmt = (
        stmt.order_by(JobMatch.score.desc(), JobMatch.created_at.desc())
        .offset(max(0, offset))
        .limit(max(1, min(limit, 100)))
    )
    res = await db.execute(stmt)
    return [
        JobMatchRead(
            id=match.id,
            profile_id=match.profile_id,
            job_id=match.job_id,
            eligible=match.eligible,
            ineligible_reasons=list(match.ineligible_reasons or []),
            score=match.score,
            score_breakdown=dict(match.score_breakdown or {}),
            ai_explanation=match.ai_explanation,
            missing_skills=list(match.missing_skills or []),
            recommendation=match.recommendation,
            created_at=match.created_at,
            job_title=job.title,
            company=job.company,
            location=job.location,
            is_remote=job.is_remote,
            deadline=job.deadline,
            application_url=job.application_url,
            source_name=source.name,
        )
        for match, job, source in res.all()
    ]
