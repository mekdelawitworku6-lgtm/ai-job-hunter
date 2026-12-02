"""Service layer for Telegram linking, bot command handling, and alert delivery."""

import secrets
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import UserRole
from app.modules.cv_parser.models import CVProfile
from app.modules.job_parser.models import Job
from app.modules.job_sources.models import JobSource
from app.modules.job_sources.schemas import JobSourceCreate, JobSourceUpdate, SourceType
from app.modules.job_sources.service import (
    create_job_source,
    list_job_sources,
    normalize_source_identifier,
    update_job_source,
)
from app.modules.matching.models import JobMatch
from app.modules.notifications.models import Notification
from app.modules.notifications.schemas import NotificationRead, TelegramLinkCodeResponse
from app.modules.saved_jobs.service import list_saved_jobs_for_user, save_job_for_user
from app.modules.users.models import User
from app.modules.users.service import record_audit_log

AlertSender = Callable[[str, str, InlineKeyboardMarkup], Awaitable[str | None]]


async def create_telegram_link_code(
    db: AsyncSession, user: User
) -> TelegramLinkCodeResponse:
    """Create a 15-minute one-time code to link a user's Telegram chat ID."""
    code = secrets.token_hex(4).upper()
    expires_at = datetime.now(UTC) + timedelta(minutes=15)
    user.telegram_link_code = code
    user.telegram_link_expires_at = expires_at
    await db.commit()
    return TelegramLinkCodeResponse(code=code, expires_at=expires_at)


async def list_user_notifications(
    db: AsyncSession, user: User
) -> list[NotificationRead]:
    """List Telegram notifications sent to the calling user."""
    res = await db.execute(
        select(Notification, JobMatch, Job)
        .join(JobMatch, Notification.job_match_id == JobMatch.id)
        .join(Job, JobMatch.job_id == Job.id)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(100)
    )
    return [
        NotificationRead(
            id=notif.id,
            job_match_id=notif.job_match_id,
            channel=notif.channel,
            delivered=notif.delivered,
            telegram_message_id=notif.telegram_message_id,
            error_message=notif.error_message,
            sent_at=notif.sent_at,
            created_at=notif.created_at,
            job_title=job.title,
            score=match.score,
        )
        for notif, match, job in res.all()
    ]


async def get_linked_user(db: AsyncSession, chat_id: str) -> User | None:
    """Look up an active registered user by linked Telegram chat ID."""
    res = await db.execute(
        select(User).where(User.telegram_chat_id == str(chat_id), User.is_active.is_(True))
    )
    return res.scalar_one_or_none()


async def link_telegram_account(db: AsyncSession, chat_id: str, code: str) -> str:
    """Link a Telegram chat ID to a user using their one-time dashboard code."""
    cleaned = code.strip().upper()
    if not cleaned:
        return "Send /start <your-link-code> from the dashboard to link your account."

    res = await db.execute(select(User).where(User.telegram_link_code == cleaned))
    user = res.scalar_one_or_none()
    if user is None or not user.is_active:
        return "Invalid link code. Generate a fresh code in the dashboard."

    expires = user.telegram_link_expires_at
    if expires is not None:
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        if expires < datetime.now(UTC):
            return "That link code has expired. Generate a new one in the dashboard."

    user.telegram_chat_id = str(chat_id)
    user.telegram_link_code = None
    user.telegram_link_expires_at = None
    await record_audit_log(
        db,
        action="telegram_linked",
        actor_user_id=user.id,
        target_type="user",
        target_id=str(user.id),
    )
    await db.commit()
    return f"Linked successfully to {user.full_name} ({user.email}). You will receive job alerts here."


async def handle_addsource_command(db: AsyncSession, chat_id: str, target: str) -> str:
    """Admin-only /addsource @channel command."""
    user = await get_linked_user(db, chat_id)
    if user is None:
        return "Account not linked. Use /start <code> first."
    if user.role not in {UserRole.ADMIN.value, UserRole.SUPER_ADMIN.value}:
        return "Only admins can add system job sources."

    raw_target = target.strip()
    if not raw_target:
        return "Usage: /addsource @channelname"

    source_type = (
        SourceType.WEBSITE
        if raw_target.startswith(("http://", "https://"))
        else SourceType.TELEGRAM_CHANNEL
    )
    name = raw_target.lstrip("@")
    source = await create_job_source(
        db,
        user,
        JobSourceCreate(name=name, source_type=source_type, identifier=raw_target),
    )
    return f"Added source {source.name} ({source.identifier})."


async def handle_sources_command(db: AsyncSession, chat_id: str) -> str:
    """List system sources with enabled/paused status."""
    if await get_linked_user(db, chat_id) is None:
        return "Account not linked. Use /start <code> first."

    sources = await list_job_sources(db)
    if not sources:
        return "No job sources configured yet."
    lines = [
        f"- {s.name} ({s.identifier}): {'active' if s.enabled else 'paused'}"
        for s in sources
    ]
    return "Sources:\n" + "\n".join(lines)


async def handle_toggle_source_command(
    db: AsyncSession, chat_id: str, target: str, *, enabled: bool
) -> str:
    """Admin-only /pause or /resume command."""
    user = await get_linked_user(db, chat_id)
    if user is None:
        return "Account not linked. Use /start <code> first."
    if user.role not in {UserRole.ADMIN.value, UserRole.SUPER_ADMIN.value}:
        return "Only admins can pause or resume system sources."

    cleaned = target.strip()
    if not cleaned:
        verb = "resume" if enabled else "pause"
        return f"Usage: /{verb} @channel_or_name"

    sources = await list_job_sources(db)
    norm_tg = normalize_source_identifier("telegram_channel", cleaned)
    matched = next(
        (
            s
            for s in sources
            if s.identifier.lower() in {cleaned.lower(), norm_tg}
            or s.name.lower() == cleaned.lower()
        ),
        None,
    )
    if matched is None:
        return f"Source '{cleaned}' not found."

    updated = await update_job_source(db, user, matched.id, JobSourceUpdate(enabled=enabled))
    state = "resumed" if updated.enabled else "paused"
    return f"Source {updated.name} ({updated.identifier}) {state}."


async def handle_latest_command(db: AsyncSession, chat_id: str) -> str:
    """Show the user's newest eligible matching jobs."""
    user = await get_linked_user(db, chat_id)
    if user is None:
        return "Account not linked. Use /start <code> first."

    res = await db.execute(
        select(JobMatch, Job)
        .join(Job, JobMatch.job_id == Job.id)
        .where(JobMatch.user_id == user.id, JobMatch.eligible.is_(True))
        .order_by(JobMatch.created_at.desc())
        .limit(5)
    )
    rows = res.all()
    if not rows:
        return "No matching jobs yet."
    lines = [
        f"- {job.title} ({job.company or 'Company N/A'}) — {match.score:.0f}/100"
        for match, job in rows
    ]
    return "Latest matches:\n" + "\n".join(lines)


async def handle_saved_command(db: AsyncSession, chat_id: str) -> str:
    """Show the user's bookmarked jobs."""
    user = await get_linked_user(db, chat_id)
    if user is None:
        return "Account not linked. Use /start <code> first."

    saved = await list_saved_jobs_for_user(db, user)
    if not saved:
        return "You have no saved jobs."
    lines = [
        f"- {item.job_title or 'Vacancy'} ({item.company or 'Company N/A'})"
        for item in saved[:10]
    ]
    return "Saved jobs:\n" + "\n".join(lines)


async def handle_threshold_command(db: AsyncSession, chat_id: str, value_str: str) -> str:
    """Update alert score threshold on the user's active profile."""
    user = await get_linked_user(db, chat_id)
    if user is None:
        return "Account not linked. Use /start <code> first."

    try:
        threshold = int(value_str.strip())
    except ValueError:
        return "Usage: /threshold <0-100>"

    if not 0 <= threshold <= 100:
        return "Threshold must be between 0 and 100."

    res = await db.execute(
        select(CVProfile)
        .where(CVProfile.user_id == user.id, CVProfile.is_active.is_(True))
        .order_by(CVProfile.created_at.asc())
        .limit(1)
    )
    profile = res.scalar_one_or_none()
    if profile is None:
        return "No active CV profile found. Upload a CV in the dashboard first."

    profile.score_threshold = threshold
    await db.commit()
    return f"Alert threshold updated to {threshold}/100 for '{profile.profile_name}'."


async def handle_status_command(db: AsyncSession, chat_id: str) -> str:
    """Show last check time and any source errors."""
    if await get_linked_user(db, chat_id) is None:
        return "Account not linked. Use /start <code> first."

    sources = await list_job_sources(db)
    if not sources:
        return "No sources configured."
    lines: list[str] = []
    for s in sources:
        checked = s.last_checked_at.isoformat() if s.last_checked_at else "never"
        err = f" | error: {s.last_error[:80]}" if s.last_error else ""
        lines.append(f"- {s.name}: checked={checked}{err}")
    return "Source status:\n" + "\n".join(lines)


async def handle_save_callback(db: AsyncSession, chat_id: str, job_id_str: str) -> str:
    """Handle inline 'Save' button press for a linked user."""
    user = await get_linked_user(db, chat_id)
    if user is None:
        return "Account not linked."
    try:
        job_id = uuid.UUID(job_id_str)
    except ValueError:
        return "Invalid job reference."
    await save_job_for_user(db, user, job_id)
    return "Job saved to your bookmarks."


def format_match_alert(job: Job, match: JobMatch, source_name: str) -> str:
    """Format a concise Telegram vacancy alert."""
    company = job.company or "Company not specified"
    deadline_str = job.deadline.date().isoformat() if job.deadline else "Not specified"
    why = match.ai_explanation or (
        f"Rule match ({match.recommendation or 'consider'}) across skills, location, and role."
    )
    missing = ", ".join(match.missing_skills) if match.missing_skills else "None"

    return (
        f"{job.title} — {company}\n"
        f"Score: {match.score:.0f}/100\n"
        f"Why it matches: {why}\n"
        f"Missing: {missing}\n"
        f"Deadline: {deadline_str} | Source: {source_name}"
    )


def build_alert_keyboard(job: Job) -> InlineKeyboardMarkup:
    """Build Save / Apply Link / Ignore inline buttons (never auto-applies)."""
    row: list[InlineKeyboardButton] = [
        InlineKeyboardButton(text="Save", callback_data=f"save:{job.id}"),
        InlineKeyboardButton(text="Ignore", callback_data=f"ignore:{job.id}"),
    ]
    if job.application_url and job.application_url.startswith(("http://", "https://")):
        row.insert(1, InlineKeyboardButton(text="Apply Link", url=job.application_url))
    return InlineKeyboardMarkup(inline_keyboard=[row])


async def dispatch_pending_notifications(
    db: AsyncSession,
    *,
    sender: AlertSender | None = None,
) -> int:
    """Send Telegram alerts for eligible high-scoring matches not yet notified."""
    if sender is None:
        return 0

    notified_subq = select(Notification.job_match_id)
    res = await db.execute(
        select(JobMatch, Job, JobSource, CVProfile, User)
        .join(Job, JobMatch.job_id == Job.id)
        .join(JobSource, Job.source_id == JobSource.id)
        .join(CVProfile, JobMatch.profile_id == CVProfile.id)
        .join(User, JobMatch.user_id == User.id)
        .where(
            JobMatch.eligible.is_(True),
            JobMatch.score >= CVProfile.score_threshold,
            User.is_active.is_(True),
            User.telegram_chat_id.is_not(None),
            ~JobMatch.id.in_(notified_subq),
        )
        .order_by(JobMatch.created_at.asc())
    )
    rows = res.all()
    sent_count = 0

    for match, job, source, _profile, user in rows:
        assert user.telegram_chat_id is not None
        text = format_match_alert(job, match, source.name)
        keyboard = build_alert_keyboard(job)
        now = datetime.now(UTC)
        try:
            msg_id = await sender(user.telegram_chat_id, text, keyboard)
            db.add(
                Notification(
                    user_id=user.id,
                    job_match_id=match.id,
                    channel="telegram",
                    delivered=True,
                    telegram_message_id=msg_id,
                    sent_at=now,
                )
            )
            sent_count += 1
        except (TelegramAPIError, OSError, RuntimeError, ValueError) as exc:
            db.add(
                Notification(
                    user_id=user.id,
                    job_match_id=match.id,
                    channel="telegram",
                    delivered=False,
                    error_message=str(exc)[:500],
                    sent_at=now,
                )
            )

    if rows:
        await db.commit()
    return sent_count
