"""Interactive one-time Telethon login script to create the local .session file."""

import asyncio
from pathlib import Path

from telethon import TelegramClient

from app.core.config import settings


async def main() -> None:
    """Authenticate the user's Telegram account once and save the session file."""
    if not settings.telegram_api_id.strip() or not settings.telegram_api_hash.strip():
        raise SystemExit(
            "Missing TELEGRAM_API_ID or TELEGRAM_API_HASH in backend/.env. Add them first."
        )

    session_dir = Path(settings.telegram_session_dir).resolve()
    session_dir.mkdir(parents=True, exist_ok=True)
    session_path = str(session_dir / settings.telegram_session_name)

    client = TelegramClient(
        session_path,
        int(settings.telegram_api_id),
        settings.telegram_api_hash,
    )
    await client.start()
    me = await client.get_me()
    username = getattr(me, "username", None) or getattr(me, "first_name", "user")
    print(f"Telethon authorized as {username}. Session saved to {session_path}.session")
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
