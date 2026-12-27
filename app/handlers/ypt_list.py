from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import json
from html import escape
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import ContextTypes

from app.handlers.api_keys import OWNER_ID
YPT_REGISTRY = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "ypt_registrations.json"
)


def _format_registered_at(value: str) -> str:
    if not value:
        return "Unknown"
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.astimezone(ZoneInfo("Asia/Kolkata")).strftime(
            "%d-%m-%Y %I:%M:%S %p IST"
        )
    except (TypeError, ValueError, OverflowError):
        return str(value)


async def yptlist_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Show all YPT registrations to the bot owner only."""
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if message is None or user is None or chat is None:
        return

    if (not _elisha_is_owner(user.id)):
        await message.reply_text("⛔ This command is available to the bot owner only.")
        return

    if chat.type != "private":
        await message.reply_text("🔒 Please use /yptlist in the bot's private chat.")
        return

    try:
        raw = YPT_REGISTRY.read_text(encoding="utf-8")
        records = json.loads(raw)
        if not isinstance(records, dict):
            raise ValueError("Registration data is not a JSON object")
    except FileNotFoundError:
        await message.reply_text("📋 YPT registrations: 0\n\nNo registrations found.")
        return
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"YPT_LIST_READ_ERROR: {type(exc).__name__}: {exc}")
        await message.reply_text("⚠️ Could not read YPT registration data.")
        return

    entries = []
    for key, item in records.items():
        if not isinstance(item, dict):
            item = {}
        user_id = item.get("id", key)
        full_name = escape(str(item.get("full_name") or "Unknown"))
        username = item.get("username")
        username_text = f"@{escape(str(username))}" if username else "Not set"
        user_id = escape(str(user_id))
        registered = _format_registered_at(item.get("registered_at", ""))
        entries.append(
            (str(registered), str(full_name).casefold(), str(user_id),
             f"👤 Name: {full_name}\n"
             f"🆔 User ID: {user_id}\n"
             f"🔗 Username: {username_text}\n"
             f"🕒 Registered: {registered}")
        )

    # JSON preserves registration insertion order, so the list follows signup order.

    total = len(entries)
    if total == 0:
        await message.reply_text("📋 YPT registrations: 0\n\nNo registrations found.")
        return

    header = f"📋 <b>YPT REGISTRATION LIST</b>\n👥 <b>Total Members: {total}</b>\n\n"
    chunks = []
    current = header

    for index, entry in enumerate(entries, 1):
        block = f"<b>{index}. MEMBER</b>\n{entry[3]}\n\n"
        if len(current) + len(block) > 3800 and current.strip():
            chunks.append(current.rstrip())
            current = f"📋 <b>YPT REGISTRATION LIST — CONTINUED</b>\n👥 <b>Total Members: {total}</b>\n\n"
        current += block

    if current.strip():
        chunks.append(current.rstrip())

    for chunk in chunks:
        await message.reply_text(chunk, parse_mode="HTML")
