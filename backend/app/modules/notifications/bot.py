"""aiogram v3 bot handlers for alerts, commands, and account linking."""

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.modules.notifications.service import (
import utils.transport
import utils.session
    AlertSender,
    handle_addsource_command,
    handle_latest_command,
    handle_save_callback,
    handle_saved_command,
    handle_sources_command,
    handle_status_command,
    handle_threshold_command,
    handle_toggle_source_command,
    link_telegram_account,
)


def _command_arg(message: Message) -> str:
    text = (message.text or "").strip()
    parts = text.split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


def build_bot_router(session_factory: async_sessionmaker[AsyncSession]) -> Router:
    """Create the aiogram Router wired to database services."""
    router = Router()

    @router.message(Command("start"))
    async def cmd_start(message: Message) -> None:
        async with session_factory() as db:
            reply = await link_telegram_account(db, str(message.chat.id), _command_arg(message))
        await message.answer(reply)

    @router.message(Command("addsource"))
    async def cmd_addsource(message: Message) -> None:
        async with session_factory() as db:
            reply = await handle_addsource_command(db, str(message.chat.id), _command_arg(message))
        await message.answer(reply)

    @router.message(Command("sources"))
    async def cmd_sources(message: Message) -> None:
        async with session_factory() as db:
            reply = await handle_sources_command(db, str(message.chat.id))
        await message.answer(reply)

    @router.message(Command("pause"))
    async def cmd_pause(message: Message) -> None:
        async with session_factory() as db:
            reply = await handle_toggle_source_command(
                db, str(message.chat.id), _command_arg(message), enabled=False
            )
        await message.answer(reply)

    @router.message(Command("resume"))
    async def cmd_resume(message: Message) -> None:
        async with session_factory() as db:
            reply = await handle_toggle_source_command(
                db, str(message.chat.id), _command_arg(message), enabled=True
            )
        await message.answer(reply)

    @router.message(Command("latest"))
    async def cmd_latest(message: Message) -> None:
        async with session_factory() as db:
            reply = await handle_latest_command(db, str(message.chat.id))
        await message.answer(reply)

    @router.message(Command("saved"))
    async def cmd_saved(message: Message) -> None:
        async with session_factory() as db:
            reply = await handle_saved_command(db, str(message.chat.id))
        await message.answer(reply)

    @router.message(Command("threshold"))
    async def cmd_threshold(message: Message) -> None:
        async with session_factory() as db:
            reply = await handle_threshold_command(db, str(message.chat.id), _command_arg(message))
        await message.answer(reply)

    @router.message(Command("status"))
    async def cmd_status(message: Message) -> None:
        async with session_factory() as db:
            reply = await handle_status_command(db, str(message.chat.id))
        await message.answer(reply)

    @router.callback_query(F.data.startswith("save:"))
    async def cb_save(callback: CallbackQuery) -> None:
        job_id_str = (callback.data or "").split(":", maxsplit=1)[1]
        chat_id = str(callback.message.chat.id) if callback.message else str(callback.from_user.id)
        async with session_factory() as db:
            msg = await handle_save_callback(db, chat_id, job_id_str)
        await callback.answer(msg)

    @router.callback_query(F.data.startswith("ignore:"))
    async def cb_ignore(callback: CallbackQuery) -> None:
        await callback.answer("Ignored.")

    return router


def create_bot_and_dispatcher(
    session_factory: async_sessionmaker[AsyncSession],
) -> tuple[Bot, Dispatcher] | None:
    """Instantiate aiogram Bot and Dispatcher when TELEGRAM_BOT_TOKEN is configured."""
    token = settings.telegram_bot_token.strip()
    if not token:
        return None
    bot = Bot(token=token)
    dp = Dispatcher()
    dp.include_router(build_bot_router(session_factory))
    return bot, dp


def make_bot_alert_sender(bot: Bot | None) -> AlertSender | None:
    """Wrap an aiogram Bot into an AlertSender callback."""
    if bot is None:
        return None

    async def _send(chat_id: str, text: str, reply_markup: InlineKeyboardMarkup) -> str | None:
        sent = await bot.send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)
        return str(sent.message_id)

    return _send
