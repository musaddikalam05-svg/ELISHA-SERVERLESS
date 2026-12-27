from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import sqlite3
from pathlib import Path

from telegram import Update
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.services.group_service import GroupService

OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()
DB_PATH = Path(__file__).resolve().parents[2] / "quiz_bot.db"


def _ensure_column():
    with sqlite3.connect(DB_PATH, timeout=30) as db:
        columns = {
            row[1]
            for row in db.execute("PRAGMA table_info(groups)").fetchall()
        }

        if "poll_announcement_thread_id" not in columns:
            db.execute(
                "ALTER TABLE groups ADD COLUMN "
                "poll_announcement_thread_id INTEGER"
            )

        db.commit()


async def pollannouncement_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if not message or not user or not chat:
        return

    if (not _elisha_is_owner(user.id)):
        return

    if chat.type not in {"group", "supergroup"}:
        await message.reply_text(
            "🙂‍↔️ Use /pollannouncement inside a Forum Topic."
        )
        return

    thread_id = message.message_thread_id

    if thread_id is None:
        await message.reply_text(
            "🙂‍↔️ Please run /pollannouncement inside a Forum Topic."
        )
        return

    _ensure_column()

    async with SessionLocal() as session:
        service = GroupService(session)

        await service.register_group(
            group_id=chat.id,
            title=chat.title or "Telegram Group",
            chat_type=chat.type,
        )

        await session.commit()

    with sqlite3.connect(DB_PATH, timeout=30) as db:
        db.execute(
            """
            UPDATE groups
            SET poll_announcement_thread_id = ?
            WHERE id = ?
            """,
            (thread_id, chat.id),
        )
        db.commit()

    await message.reply_text(
        "✅ <b>Poll Announcement Topic Saved</b>\n\n"
        f"👥 Group: {chat.title}\n"
        f"🧵 Topic ID: {thread_id}\n\n"
        "📊 New DM polls will be sent to this topic.",
        parse_mode="HTML",
    )
