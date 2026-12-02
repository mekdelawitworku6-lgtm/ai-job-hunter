"""Background worker runner (Telethon listener, APScheduler pollers, matching, and bot)."""

import asyncio
import logging
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from app.core.config import settings
from app.core.logging import configure_logging
from app.database.session import AsyncSessionLocal
from app.modules.job_collector.manager import (
    poll_website_sources,
    process_new_jobs_pipeline,
    sync_telegram_catchup,
)
from app.modules.job_collector.telegram import TelegramCollector
from app.modules.job_parser.schemas import RawVacancy
from app.modules.job_parser.service import ingest_raw_vacancies
from app.modules.job_sources.models import JobSource
from app.modules.job_sources.service import seed_sources_from_yaml
from app.modules.notifications.bot import create_bot_and_dispatcher, make_bot_alert_sender
from app.modules.notifications.service import AlertSender

logger = logging.getLogger(__name__)


async def _handle_live_telegram_message(
    identifier: str, raw: RawVacancy, alert_sender: AlertSender | None
) -> None:
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(JobSource).where(
                JobSource.identifier == identifier.lower(),
                JobSource.enabled.is_(True),
            )
        )
        source = result.scalar_one_or_none()
        if source is None:
            return
        stats = await ingest_raw_vacancies(db, source, [raw])
        if stats.inserted_job_ids:
            await process_new_jobs_pipeline(db, stats.inserted_job_ids, alert_sender=alert_sender)


async def _run_bot_polling_resilient(bot_bundle: tuple) -> None:
    bot, dp = bot_bundle
    while True:
        try:
            logger.info("aiogram Telegram bot polling starting.")
            await dp.start_polling(bot, handle_signals=False)
            return
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception(
                "Telegram bot polling failed (check internet/VPN access to api.telegram.org). Retrying in 30s."
            )
            await asyncio.sleep(30)


async def _run_telethon_resilient(alert_sender: AlertSender | None) -> None:
    tg_collector = TelegramCollector()
    while True:
        try:
            await tg_collector.connect()
            if not await tg_collector._get_client().is_user_authorized():
                logger.info(
                    "Telethon waiting for one-time login (run python -m app.modules.job_collector.login_telegram). Checking again in 60s."
                )
                await asyncio.sleep(60)
                continue

            await sync_telegram_catchup(
                AsyncSessionLocal, tg_collector, alert_sender=alert_sender
            )
            async with AsyncSessionLocal() as db:
                res = await db.execute(
                    select(JobSource.identifier).where(
                        JobSource.enabled.is_(True),
                        JobSource.source_type.in_(["telegram_channel", "telegram_group"]),
                    )
                )
                identifiers = list(res.scalars().all())
            tg_collector.register_live_handler(
                identifiers,
                lambda ident, raw: _handle_live_telegram_message(ident, raw, alert_sender),
            )
            logger.info("Telethon live listener started for %d sources.", len(identifiers))
            await tg_collector.run_until_disconnected()
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Telethon listener error. Retrying in 30s.")
            await asyncio.sleep(30)


async def run_workers() -> None:
    """Seed initial sources, start bot polling, website poller, and live Telethon listener."""
    configure_logging(debug=settings.debug)

    seed_path = Path(__file__).resolve().parents[3] / "sources.yaml"
    async with AsyncSessionLocal() as db:
        added = await seed_sources_from_yaml(db, seed_path)
        if added:
            logger.info("Seeded %d initial job sources from %s", added, seed_path)

    bot_bundle = create_bot_and_dispatcher(AsyncSessionLocal)
    alert_sender = make_bot_alert_sender(bot_bundle[0]) if bot_bundle else None

    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        poll_website_sources,
        "interval",
        minutes=3,
        args=[AsyncSessionLocal, None, alert_sender],
        id="website_poller",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("APScheduler website poller started (every 3 minutes).")

    tasks: list[asyncio.Task[None]] = []
    if bot_bundle is not None:
        tasks.append(asyncio.create_task(_run_bot_polling_resilient(bot_bundle)))
    else:
        logger.info("TELEGRAM_BOT_TOKEN not configured; bot polling disabled.")

    if TelegramCollector.is_configured():
        tasks.append(asyncio.create_task(_run_telethon_resilient(alert_sender)))
    else:
        logger.info("Telegram API credentials not configured; Telethon listener disabled.")

    if tasks:
        await asyncio.gather(*tasks)
    else:
        while True:
            await asyncio.sleep(60)


if __name__ == "__main__":
    asyncio.run(run_workers())
