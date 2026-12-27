"""Centralized /yakeen owner DM alert service (replaces 75 copy-pasted copies)."""
from __future__ import annotations

import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from app.config.owners import get_owner_ids

_IST = ZoneInfo("Asia/Kolkata")
_YAKEEN_CMD_RE = re.compile(r"^/yakeen(?:@\w+)?(?:\s|$)", re.IGNORECASE)


def _owner_ids() -> set[int]:
    ids = set(int(x) for x in get_owner_ids())
    for k in ("OWNER_ID", "BOT_OWNER_ID"):
        v = os.getenv(k, "").strip()
        if v.isdigit():
            ids.add(int(v))
    return ids


async def send_yakeen_owner_alert(update, context, cmd_tag: str = "yakeen") -> None:
    try:
        cq = getattr(update, "callback_query", None) if update else None
        if cq is not None:
            return
        user = getattr(update, "effective_user", None) if update else None
        msg = getattr(update, "effective_message", None) if update else None
        chat = getattr(update, "effective_chat", None) if update else None
        if not user or not msg or not context or not getattr(context, "bot", None):
            return

        uid = int(user.id)
        owners = _owner_ids()
        if uid in owners:
            return

        msg_txt = str(getattr(msg, "text", None) or getattr(msg, "caption", None) or "").strip()
        if not _YAKEEN_CMD_RE.match(msg_txt):
            return

        name = (
            " ".join(x for x in (getattr(user, "first_name", ""), getattr(user, "last_name", "")) if x).strip()
            or getattr(user, "full_name", "")
            or f"User {uid}"
        )
        uname = f"@{user.username}" if getattr(user, "username", None) else "No username"
        where = (getattr(chat, "title", None) or "Private DM") if chat else "Unknown"
        now_str = datetime.now(_IST).strftime("%d %b %Y, %I:%M %p IST")

        prefix = "🔔 /yakeen Alert\n👤 User: "
        full_text = (
            f"{prefix}{name} ({uname})\n"
            f"🆔 ID: {uid}\n"
            f"💬 Chat: {where}\n"
            f"📝 Text: {msg_txt[:180]}\n"
            f"🕒 Time: {now_str}"
        )

        entities = None
        lpo = None
        try:
            from telegram import MessageEntity
            entities = [MessageEntity(type=MessageEntity.TEXT_MENTION, offset=len(prefix), length=len(name), user=user)]
        except Exception:
            pass
        try:
            from telegram import LinkPreviewOptions
            lpo = LinkPreviewOptions(is_disabled=True)
        except Exception:
            pass

        for oid in owners:
            try:
                kw = {"chat_id": int(oid), "text": full_text}
                if entities is not None:
                    kw["entities"] = entities
                if lpo is not None:
                    kw["link_preview_options"] = lpo
                await context.bot.send_message(**kw)
            except Exception:
                try:
                    await context.bot.send_message(chat_id=int(oid), text=full_text)
                except Exception:
                    pass
    except Exception:
        pass
