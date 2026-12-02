"""Telethon live listener and catch-up collector for Telegram channels and groups."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from telethon import TelegramClient, events

from app.core.config import settings
from app.modules.job_collector.base import BaseCollector
from app.modules.job_parser.schemas import RawVacancy
from app.modules.job_sources.models import JobSource

logger = logging.getLogger(__name__)


class TelegramCollector(BaseCollector):
    """Reads joined Telegram channels/groups as the user's account with gentle rate limits."""

    def __init__(self, rate_limit_delay_seconds: float = 1.5) -> None:
        self._delay = rate_limit_delay_seconds
        self._client: TelegramClient | None = None

    @staticmethod
    def is_configured() -> bool:
        """Return True when TELEGRAM_API_ID and TELEGRAM_API_HASH are provided."""
        return bool(settings.telegram_api_id.strip() and settings.telegram_api_hash.strip())

    def _get_client(self) -> TelegramClient:
        if self._client is not None:
            return self._client
        session_dir = Path(settings.telegram_session_dir).resolve()
        session_dir.mkdir(parents=True, exist_ok=True)
        session_path = str(session_dir / settings.telegram_session_name)
        self._client = TelegramClient(
            session_path,
            int(settings.telegram_api_id),
            settings.telegram_api_hash,
        )
        return self._client

    async def connect(self) -> None:
        """Connect Telethon using an existing authorized session."""
        client = self._get_client()
        await client.connect()
        if not await client.is_user_authorized():
            logger.warning(
                "Telegram session is not authorized yet; run interactive Telethon login first."
            )
            await client.disconnect()

    async def disconnect(self) -> None:
        """Close the Telethon client gracefully."""
        if self._client is not None:
            await self._client.disconnect()

    async def fetch(self, source: JobSource) -> list[RawVacancy]:
        """Catch up on messages newer than source.last_message_id."""
        if not self.is_configured():
            return []

        client = self._get_client()
        if not client.is_connected():
            await self.connect()
        if not await client.is_user_authorized():
            return []

        min_id = int(source.last_message_id) if (source.last_message_id or "").isdigit() else 0
        vacancies: list[RawVacancy] = []

        await asyncio.sleep(self._delay)
        async for message in client.iter_messages(source.identifier, min_id=min_id, limit=50):
            text = (message.message or "").strip()
            if not text:
                continue
            vacancies.append(
                RawVacancy(
                    external_id=str(message.id),
                    raw_text=text,
                    posted_at=message.date,
                )
            )
        vacancies.reverse()
        return vacancies

    def register_live_handler(
        self,
        identifiers: list[str],
        callback: Callable[[str, RawVacancy], Awaitable[None]],
    ) -> None:
        """Attach a NewMessage listener for joined channels/groups."""
        if not identifiers or not self.is_configured():
            return
        client = self._get_client()

        @client.on(events.NewMessage(chats=identifiers))
        async def _on_message(event: events.NewMessage.Event) -> None:
            text = (event.raw_text or "").strip()
            if not text:
                return
            chat = await event.get_chat()
            username = getattr(chat, "username", None)
            chat_key = f"@{username.lower()}" if username else str(event.chat_id)
            raw = RawVacancy(
                external_id=str(event.message.id),
                raw_text=text,
                posted_at=event.message.date,
            )
            await callback(chat_key, raw)

    async def run_until_disconnected(self) -> None:
        """Block while Telethon listens for live messages."""
        client = self._get_client()
        if client.is_connected() and await client.is_user_authorized():
            await client.run_until_disconnected()
