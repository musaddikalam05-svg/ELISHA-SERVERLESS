from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import os
import asyncio
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from html import escape

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.ext import ContextTypes

from app.services.gemini_ai import ask_gemini

logger = logging.getLogger(__name__)

OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()
SMART_MUTE_SECONDS = 30 * 60
SMART_MUTE_KEY = "smart_ai_mutes"


_SMART_LINK_SKIP_RE = re.compile(
    r"(?:https?://\S+|www\.\S+|(?:t|telegram)\.(?:me|dog)/\S+|"
    r"\b[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\."
    r"(?:com|net|org|in|io|me|co|gg|xyz|site|online|live|app|dev|link|ly|to)(?:/\S*)?\b)",
    re.I,
)


_BW_LINK_SKIP_RE = re.compile(
    r"(?:https?://\S+|www\.\S+|(?:t|telegram)\.(?:me|dog)/\S+|"
    r"\b[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\."
    r"(?:com|net|org|in|io|me|co|gg|xyz|site|online|live|app|dev|link|ly|to)(?:/\S*)?\b)",
    re.I,
)


def _bw_has_link(msg) -> bool:
    if not msg:
        return False
    ents = list(getattr(msg, "entities", None) or []) + list(getattr(msg, "caption_entities", None) or [])
    if any(getattr(e, "type", None) in ("url", "text_link") for e in ents):
        return True
    t = getattr(msg, "text", None) or getattr(msg, "caption", None) or ""
    return bool(t and _BW_LINK_SKIP_RE.search(t))


def _smart_msg_has_link(message) -> bool:
    if not message:
        return False
    ents = list(getattr(message, "entities", None) or []) + list(getattr(message, "caption_entities", None) or [])
    if any(getattr(e, "type", None) in ("url", "text_link", "mention") for e in ents):
        return True
    txt = (getattr(message, "text", None) or getattr(message, "caption", None) or "")
    return bool(txt and _SMART_LINK_SKIP_RE.search(txt))


def _mutes(context):
    return context.application.bot_data.setdefault(
        SMART_MUTE_KEY,
        {},
    )


def _display_name(user):
    name = " ".join(
        part for part in [user.first_name, user.last_name] if part
    ).strip()

    return name or user.username or f"User {user.id}"


async def _is_admin(bot, chat_id, user_id):
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in ("administrator", "creator")
    except Exception:
        return False


def _message_text(message):
    return (
        message.text
        or message.caption
        or ""
    ).strip()


def _jump_link(message):
    chat = message.chat

    if chat.username:
        return (
            f"https://t.me/{chat.username}/"
            f"{message.message_id}"
        )

    chat_id = str(chat.id)

    if chat_id.startswith("-100"):
        internal_id = chat_id[4:]
        return (
            f"https://t.me/c/{internal_id}/"
            f"{message.message_id}"
        )

    return None


def _extract_json(raw):
    raw = (raw or "").strip()

    try:
        return json.loads(raw)
    except Exception:
        pass

    match = re.search(r"\{.*\}", raw, re.DOTALL)

    if not match:
        return None

    try:
        return json.loads(match.group(0))
    except Exception:
        return None


async def _ai_check(message_text):
    prompt = f"""
You are a multilingual Telegram group safety moderator.

Analyze the following message in any language or script.
Detect inappropriate behaviour such as:
- Serious harassment or bullying
- Hate speech or hateful targeting
- Threats
- Severe personal abuse
- Sexual or otherwise inappropriate content
- Repeated targeted humiliation

IMPORTANT DECISION RULES:
- Default to flag=false when the meaning is ambiguous or unclear.
- Do not flag casual banter, light roasting, memes, sarcasm, or friendly teasing.
- Do not flag isolated mild slang or non-targeted informal language.
- Do not flag disagreement, criticism, frustration, or ordinary debate unless it becomes severe personal abuse, threats, hate speech, or targeted harassment.
- Flag only clear and meaningful violations supported by the actual message.
- Sexual content means explicit sexual or vulgar content, not innocent educational discussion.
- Consider context and intent; do not judge a message only because it contains a slang word.
- Never punish a user for a harmless message merely because it could be interpreted negatively.

Do not flag normal jokes, friendly teasing, academic discussion,
ordinary disagreement, or harmless slang.

Return ONLY valid JSON in this exact format:
{{
  "flag": true or false,
  "review": "short neutral review in English, maximum 180 characters"
}}

Do not repeat offensive words, slurs, sexual details, or the original
message in the review. If uncertain, return flag false.

MESSAGE:
{message_text[:2500]}
"""

    try:
        raw = await asyncio.to_thread(ask_gemini, prompt)
        result = _extract_json(raw)

        if not isinstance(result, dict):
            return False, "AI response could not be reviewed."

        flag = result.get("flag") is True
        review = str(result.get("review") or "").strip()

        review = re.sub(r"\s+", " ", review)
        review = review[:180]

        if not review:
            review = "Potentially inappropriate behaviour detected."

        return flag, review

    except Exception as exc:
        logger.warning("Smart AI detection failed: %s", exc)
        return False, "AI review unavailable."


async def smart_auto_delete_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if _bw_has_link(getattr(update, "effective_message", None)):
        return
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if not message or not chat or not user:
        return

    if chat.type not in ("group", "supergroup"):
        return

    if user.is_bot:
        return

    key = (chat.id, user.id)
    expires_at = _mutes(context).get(key)

    if expires_at is None:
        return

    now = datetime.now(timezone.utc)

    if now >= expires_at:
        _mutes(context).pop(key, None)
        return

    try:
        await message.delete()
    except Exception as exc:
        logger.warning(
            "Smart auto-delete failed for %s/%s: %s",
            chat.id,
            message.message_id,
            exc,
        )


async def smart_ai_detection(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if _bw_has_link(getattr(update, "effective_message", None)):
        return
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if not message or not chat or not user:
        return

    if chat.type not in ("group", "supergroup"):
        return

    if user.is_bot or user.id in OWNER_IDS:
        return

    text = _message_text(message)

    if not text or len(text.strip()) < 2:
        return

    if text.startswith("/"):
        return

    if await _is_admin(context.bot, chat.id, user.id):
        return

    key = (chat.id, user.id)
    existing_expiry = _mutes(context).get(key)

    if existing_expiry:
        # The auto-delete handler handles already flagged users.
        return

    flagged, review = await _ai_check(text)

    if not flagged:
        return

    expires_at = (
        datetime.now(timezone.utc)
        + timedelta(seconds=SMART_MUTE_SECONDS)
    )

    _mutes(context)[key] = expires_at

    name = escape(_display_name(user))
    profile_name = (
        f'<a href="tg://user?id={user.id}">{name}</a>'
    )
    group_name = escape(chat.title or "Group")
    safe_review = escape(review)

    lines = [
        "🟡 <b>Content Review Required</b>",
        "",
        f"👤 <b>User:</b> {profile_name}",
        f"📍 <b>Group:</b> {group_name}",
        "",
        "💬 <b>Reason:</b>",
        safe_review,
        "",
        "🔇 <b>Temporary Mute:</b> 30 minutes",
    ]

    keyboard_rows = []

    jump_url = _jump_link(message)

    if jump_url:
        keyboard_rows.append(
            [
                InlineKeyboardButton(
                    "🔗 Jump to message",
                    url=jump_url,
                )
            ]
        )

    keyboard_rows.append(
        [
            InlineKeyboardButton(
                "🔓 Unmute",
                callback_data=f"sm:unmute:{chat.id}:{user.id}",
            ),
            InlineKeyboardButton(
                "🚫 Ban",
                callback_data=f"sm:ban:{chat.id}:{user.id}",
            ),
            InlineKeyboardButton(
                "👢 Kick",
                callback_data=f"sm:kick:{chat.id}:{user.id}",
            ),
        ]
    )

    try:
        await context.bot.send_message(
            chat_id=chat.id,
            text="\n".join(lines),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard_rows),
        )
    except Exception as exc:
        logger.warning(
            "Smart moderation alert failed: %s",
            exc,
        )


async def smart_moderation_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if not query:
        return

    parts = (query.data or "").split(":")

    if len(parts) != 4 or parts[0] != "sm":
        return

    action = parts[1]

    try:
        chat_id = int(parts[2])
        target_id = int(parts[3])
    except ValueError:
        await query.answer(
            "🙂‍↔️ Invalid action.",
            show_alert=True,
        )
        return

    admin_id = query.from_user.id
    admin_name = escape(
        query.from_user.full_name or "Admin"
    )

    if not await _is_admin(
        context.bot,
        chat_id,
        admin_id,
    ):
        await query.answer(
            "🚫 Only group admins can use this.",
            show_alert=True,
        )
        return

    if _elisha_is_owner(target_id):
        await query.answer(
            "🛡️ This user is protected.",
            show_alert=True,
        )
        return

    try:
        target = await context.bot.get_chat_member(
            chat_id,
            target_id,
        )

        if target.status == "creator":
            await query.answer(
                "👑 Group owner cannot be moderated.",
                show_alert=True,
            )
            return

        if (
            target.status == "administrator"
            and target_id != admin_id
        ):
            await query.answer(
                "🛡️ Another administrator cannot be moderated.",
                show_alert=True,
            )
            return

    except Exception:
        pass

    key = (chat_id, target_id)

    try:
        if action == "unmute":
            _mutes(context).pop(key, None)
            result = "🔓 Auto-delete stopped."

        elif action == "ban":
            await context.bot.ban_chat_member(
                chat_id,
                target_id,
            )
            _mutes(context).pop(key, None)
            result = "🚫 User banned."

        elif action == "kick":
            await context.bot.ban_chat_member(
                chat_id,
                target_id,
            )
            await context.bot.unban_chat_member(
                chat_id,
                target_id,
                only_if_banned=True,
            )
            _mutes(context).pop(key, None)
            result = "👢 User kicked."

        else:
            result = "🙂‍↔️ Unknown action."

        # ELISHA_SM_DM_WHO_V81: Clean group resolution (no buttons) + Owner DM Who alert!
        alert_message = query.message
        _sm_grp_lbl = (
            "✅ Unmuted by an admin."
            if action == "unmute"
            else ("🚫 Banned by an admin." if action == "ban" else "👢 Kicked by an admin.")
        )

        if alert_message:
            resolved_line = "\n\n" + _sm_grp_lbl
            if alert_message.text is not None:
                await alert_message.edit_text(
                    text=alert_message.text + resolved_line,
                    reply_markup=None,
                )
            elif alert_message.caption is not None:
                await alert_message.edit_caption(
                    caption=alert_message.caption + resolved_line,
                    reply_markup=None,
                )

        try:
            from app.handlers.ban_words import _send_owner_mod_who_dm
            _sm_gtitle = str(getattr(getattr(alert_message, "chat", None), "title", None) or chat_id)
            _sm_tname = "User"
            try:
                _sm_tm = await context.bot.get_chat_member(chat_id, target_id)
                _sm_tname = _sm_tm.user.full_name or _sm_tname
            except Exception:
                pass
            await _send_owner_mod_who_dm(
                context.bot,
                chat_id=chat_id,
                group_title=_sm_gtitle,
                action_label=_sm_grp_lbl.rstrip("."),
                target_id=target_id,
                target_name=_sm_tname,
                admin_id=admin_id,
                source_label="Smart Moderation alert",
                thread_id=(getattr(alert_message, "message_thread_id", None) if alert_message else None),
            )
        except Exception:
            pass

        await query.answer(
            result,
            show_alert=True,
        )

    except Exception as exc:
        logger.warning(
            "Smart moderation action failed: %s",
            exc,
        )
        await query.answer(
            "🙂‍↔️ Action failed. Check bot permissions.",
            show_alert=True,
        )

