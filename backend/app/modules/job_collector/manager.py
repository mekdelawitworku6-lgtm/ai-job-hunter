"""Orchestration helpers connecting collectors, matching, and Telegram notifications."""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.job_collector.base import BaseCollector
from app.modules.job_collector.telegram import TelegramCollector
from app.modules.job_collector.website import WebsiteCollector
from app.modules.job_parser.service import ingest_raw_vacancies
from app.modules.job_sources.models import JobSource
from app.modules.matching.service import run_matching_for_jobs
from app.modules.notifications.service import AlertSender, dispatch_pending_notifications

logger = logging.getLogger(__name__)


async def process_new_jobs_pipeline(
    db: AsyncSession,
    job_ids: list[uuid.UUID],
    *,
    alert_sender: AlertSender | None = None,
) -> int:
    """Run matching and send Telegram alerts for newly ingested jobs."""
    if not job_ids:
        return 0
    await run_matching_for_jobs(db, job_ids)
    return await dispatch_pending_notifications(db, sender=alert_sender)


async def run_collection_for_source(
    db: AsyncSession,
    source: JobSource,
    collector: BaseCollector,
    *,
    alert_sender: AlertSender | None = None,
) -> int:
    """Fetch and ingest vacancies for one source, then match & notify."""
    try:
        raw_items = await collector.fetch(source)
        stats = await ingest_raw_vacancies(db, source, raw_items)
        logger.info(
            "Collected source=%s (%s): received=%d inserted=%d dups=%d filtered=%d",
            source.name,
            source.identifier,
            stats.received,
            stats.inserted,
            stats.duplicates_skipped,
            stats.filtered_out,
        )
        if stats.inserted_job_ids:
            await process_new_jobs_pipeline(
                db, stats.inserted_job_ids, alert_sender=alert_sender
            )
        return stats.inserted
    except Exception as exc:
        logger.exception("Collection failed for source=%s", source.identifier)
        source.last_checked_at = datetime.now(UTC)
        source.last_error = str(exc)[:1000]
        await db.commit()
        return 0


async def poll_website_sources(
    session_factory: async_sessionmaker[AsyncSession],
    collector: WebsiteCollector | None = None,
    alert_sender: AlertSender | None = None,
) -> int:
    """Poll all enabled website sources and return total inserted jobs."""
    website_collector = collector or WebsiteCollector()
    total_inserted = 0
    async with session_factory() as db:
        result = await db.execute(
            select(JobSource).where(
                JobSource.enabled.is_(True),
                JobSource.source_type == "website",
            )
        )
        sources = list(result.scalars().all())
        for source in sources:
            total_inserted += await run_collection_for_source(
                db, source, website_collector, alert_sender=alert_sender
            )
    return total_inserted


async def sync_telegram_catchup(
    session_factory: async_sessionmaker[AsyncSession],
    collector: TelegramCollector,
    alert_sender: AlertSender | None = None,
) -> int:
    """Catch up missed messages for enabled Telegram channels/groups."""
    if not collector.is_configured():
        return 0
    total_inserted = 0
    async with session_factory() as db:
        result = await db.execute(
            select(JobSource).where(
                JobSource.enabled.is_(True),
                JobSource.source_type.in_(["telegram_channel", "telegram_group"]),
            )
        )
        for source in result.scalars().all():
            total_inserted += await run_collection_for_source(
                db, source, collector, alert_sender=alert_sender
            )
    return total_inserted
