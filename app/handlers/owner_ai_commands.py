"""ELISHA — Owner-Only Groq AI Natural Language Group Command Controller (v4 · Full DB, Cache & DM Sync).

100% Synchronized with Native ELISHA Commands & DM Settings Panel:
- /mute  <-> "Elisha isko mute karo": writes GroupPersonalMute + refreshes _PERSONAL_MUTE_CACHE + restores original permissions on unmute.
- /chup  <-> "Elisha isko chup karo": writes chup_lock table + updates _LOCKED cache (works for members, admins & anonymous group).
- /unmute <-> "Elisha isko unmute karo": clears BOTH personal_mute (DB + cache + saved perms) AND chup_lock (DB + _LOCKED) + native Telegram unmute.
- /unmuteall <-> "Elisha sabhi chup/muted unmute karo": clears chup_lock & personal_mute & Emergency Mute.
- Emergency Mute & "Sabko mute kardo": writes EmergencyMuteSetting + GroupTopicMute + refreshes topic/admin caches.
  STRICTLY RESPECTS /Excepexamtopic exempt topics (never locks global Telegram chat permissions when exempt exam topics exist!).
- Total Silence: writes TotalSilenceSetting + refreshes total_silence cache + updates total_silence_announcement_ids.json (exact DM parity!).
- Night Mode & Class/Day Mode: updates GroupQuietMode + refreshes quiet_mode cache + syncs last_window_state + sends official transition banner.
- Sticker Delete Mode: updates sticker_delete_settings + refreshes sticker_delete cache.
- Ban / Unban / Kick: executes Telegram action + cleans stale mute/chup entries + sends exact ELISHA cards.
- Smart Revert Guard: scheduled auto-off timers verify DB state before firing, so manual DM OFF never causes duplicate announcements.
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import html
import inspect
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from telegram import ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatMemberStatus
from telegram.error import TelegramError
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logger = logging.getLogger("elisha.owner_ai_commands")

OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
IST = ZoneInfo("Asia/Kolkata")
ROOT = Path(__file__).resolve().parents[2]
STATE_FILE = ROOT / "app" / "data" / "owner_ai_cmd_state.json"
TS_ANNOUNCEMENT_FILE = ROOT / "total_silence_announcement_ids.json"

_REVERT_TASKS: dict[tuple[int, str], asyncio.Task] = {}

_ELISHA_ADDR_RE = re.compile(
    r"(?i)(?:^|[\s,@:;\-–—(\[\"'✨✨])(?:elisha|elisa|एलिशा|अलीशा)(?=$|[\s,.:;!?\)\]\-–—\"'✨✨])"
)
_FAST_ACTION_HINT_RE = re.compile(
    r"(?i)\b("
    r"mute|unmute|ban|unban|kick|warn|unwarn|warning|nikaal|nikal|hata\s*do|chup|soft\s*mute|silence|silent|"
    r"night\s*mode|class\s*mode|day\s*mode|sticker|emoji|pin|unpin|delete|del|"
    r"emergency|sabko|sabhi|band\s*kar|off\s*kar|on\s*kar|khol\s*do|open\s*kar|"
    r"lock|unlock|media|status|group\s*ai"
    r")\b"
)

_FULL_PERMS = ChatPermissions(
    can_send_messages=True,
    can_send_audios=True,
    can_send_documents=True,
    can_send_photos=True,
    can_send_videos=True,
    can_send_video_notes=True,
    can_send_voice_notes=True,
    can_send_polls=True,
    can_send_other_messages=True,
    can_add_web_page_previews=True,
)

_MUTE_PERMS = ChatPermissions(
    can_send_messages=False,
    can_send_audios=False,
    can_send_documents=False,
    can_send_photos=False,
    can_send_videos=False,
    can_send_video_notes=False,
    can_send_voice_notes=False,
    can_send_polls=False,
    can_send_other_messages=False,
    can_add_web_page_previews=False,
)

_NO_MEDIA_PERMS = ChatPermissions(
    can_send_messages=True,
    can_send_audios=False,
    can_send_documents=False,
    can_send_photos=False,
    can_send_videos=False,
    can_send_video_notes=False,
    can_send_voice_notes=False,
    can_send_polls=False,
    can_send_other_messages=False,
    can_add_web_page_previews=False,
)


def _is_enabled() -> bool:
    try:
        if STATE_FILE.exists():
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return bool(data.get("enabled", True))
    except Exception:
        pass
    return True


def _set_enabled(val: bool) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"enabled": bool(val)}, indent=2), encoding="utf-8")
    os.replace(tmp, STATE_FILE)


# ==============================================================================
# TIME & DURATION HELPERS (IST)
# ==============================================================================
def _parse_hhmm(val: Any) -> int | None:
    if val is None:
        return None
    s = str(val).strip()
    m = re.match(r"^(\d{1,2}):(\d{2})$", s)
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2))
    if 0 <= hh <= 23 and 0 <= mm <= 59:
        return hh * 60 + mm
    return None


def _compute_until_ist(action_obj: dict[str, Any], now_ist: datetime) -> datetime | None:
    dur = action_obj.get("duration_minutes")
    if dur is not None:
        try:
            mins = float(dur)
            if mins > 0:
                return now_ist + timedelta(minutes=min(mins, 43200))
        except (TypeError, ValueError):
            pass

    until_min = _parse_hhmm(action_obj.get("until_time"))
    if until_min is not None:
        hh, mm = divmod(until_min, 60)
        target = now_ist.replace(hour=hh, minute=mm, second=0, microsecond=0)
        force_tomorrow = bool(action_obj.get("until_tomorrow", False))
        if force_tomorrow and target.date() == now_ist.date():
            target += timedelta(days=1)
        elif target <= now_ist + timedelta(seconds=30):
            target += timedelta(days=1)
        return target
    return None


def _compute_duration_seconds(action_obj: dict[str, Any], now_ist: datetime, until_ist: datetime | None) -> int | None:
    dur = action_obj.get("duration_minutes")
    if dur is not None:
        try:
            secs = int(round(float(dur) * 60))
            if secs > 0:
                return min(secs, 43200 * 60)
        except (TypeError, ValueError):
            pass
    if until_ist is not None:
        secs = int(round((until_ist - now_ist).total_seconds()))
        if secs > 0:
            return secs
    return None


def _fmt_ist(dt: datetime) -> str:
    return dt.astimezone(IST).strftime("%d %b, %I:%M %p IST")


def _fmt_minute_12h(minute: int) -> str:
    minute = int(minute) % 1440
    hh, mm = divmod(minute, 60)
    ampm = "AM" if hh < 12 else "PM"
    h12 = hh % 12 or 12
    return f"{h12}:{mm:02d} {ampm}"


def _format_duration_label(act_obj: dict[str, Any], until_ist: datetime | None) -> str:
    dur = act_obj.get("duration_minutes")
    if dur is not None:
        try:
            mins = int(round(float(dur)))
            if mins >= 1440 and mins % 1440 == 0:
                d = mins // 1440
                return f"{d} day" if d == 1 else f"{d} days"
            if mins >= 60 and mins % 60 == 0:
                h = mins // 60
                return f"{h} hour" if h == 1 else f"{h} hours"
            if mins > 0:
                return f"{mins} minute" if mins == 1 else f"{mins} minutes"
        except (TypeError, ValueError):
            pass
    if until_ist is not None:
        return f"until {_fmt_ist(until_ist)}"
    return "indefinite"


def _schedule_revert(chat_id: int, tag: str, delay_seconds: float, coro_factory) -> None:
    key = (int(chat_id), tag)
    old = _REVERT_TASKS.pop(key, None)
    if old and not old.done():
        old.cancel()

    async def _runner():
        try:
            await asyncio.sleep(max(1.0, delay_seconds))
            await coro_factory()
        except asyncio.CancelledError:
            return
        except Exception as exc:
            logger.warning("OwnerAI scheduled revert failed (%s, %s): %s", chat_id, tag, exc)
        finally:
            if _REVERT_TASKS.get(key) is asyncio.current_task():
                _REVERT_TASKS.pop(key, None)

    _REVERT_TASKS[key] = asyncio.create_task(_runner())


def _cancel_revert(chat_id: int, tag: str) -> None:
    old = _REVERT_TASKS.pop((int(chat_id), tag), None)
    if old and not old.done():
        old.cancel()


# ==============================================================================
# OFFICIAL ELISHA ANNOUNCEMENT CARDS (100% Native Parity!)
# ==============================================================================
def _card_emergency_mute(enabled: bool, actor_id: int, actor_name: str, duration_note: str = "") -> str:
    actor_mention = f'<a href="tg://user?id={actor_id}">{html.escape(actor_name)}</a>'
    dur_block = f"\n<blockquote>⏱️ <b>Duration:</b> {html.escape(duration_note)}</blockquote>" if duration_note else ""
    if enabled:
        header = (
            "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n"
            "🔇 𝓠𝓾𝓲𝓮𝓽 𝓜𝓸𝓭𝓮 🔇\n"
            "ǫᴜɪᴇᴛ ᴍᴏᴅᴇ · ᴏɴ\n"
            "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n\n"
        )
        quote_text = "Silence has fallen — study mode activated, not a peep till it's over! 🤫✨"
    else:
        header = (
            "｡ ❁ ˚ ✧ ˚ ❁ ｡\n"
            "🔊 𝓒𝓱𝓪𝓽'𝓼 𝓞𝓹𝓮𝓷 🔊\n"
            "ǫᴜɪᴇᴛ ᴍᴏᴅᴇ · ᴀʟʟ ᴄʟᴇᴀʀ\n"
            "｡ ❁ ˚ ✧ ˚ ❁ ｡\n\n"
        )
        quote_text = "🚀 the group is free to speak again~"

    return (
        header
        + f"<blockquote>{quote_text}</blockquote>"
        + dur_block
        + f"\n\n<blockquote>by {actor_mention}</blockquote>\n\n"
        + "<blockquote>— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨</blockquote>"
    )


def _card_total_silence(enabled: bool, duration_note: str = "") -> str:
    dur_line = f"\n⏱️ <b>Duration:</b> {html.escape(duration_note)}\n" if duration_note else ""
    if enabled:
        return (
            "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
            "🤐 <b>TOTAL SILENCE</b> 🤐\n"
            "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴍᴇꜱꜱᴀɢᴇꜱ ʜɪᴅᴅᴇɴ\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "<blockquote>❝ 𝓣𝓱𝓮 𝓬𝓱𝓪𝓽 𝓲𝓼 𝓷𝓸𝔀 𝓼𝓲𝓵𝓮𝓷𝓽. ❞</blockquote>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "📍 <b>𝑺𝒄𝒐𝒑𝒆</b>\n"
            "Applies across every topic.\n"
            f"{dur_line}\n"
            "🧹 <b>𝑴𝒐𝒅𝒆𝒓𝒂𝒕𝒊𝒐𝒏</b>\n"
            "Messages from non-exempt members\n"
            "will be removed.\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "<blockquote>❝ 𝑳𝒆𝒕 𝒕𝒉𝒆 𝒔𝒊𝒍𝒆𝒏𝒄𝒆 𝒃𝒆𝒈𝒊𝒏. ✨ ❞</blockquote>\n"
            "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
        )
    return (
        "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
        "🔊 <b>CHAT REOPENED</b> 🔊\n"
        "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴄʜᴀᴛ ʀᴇꜱᴛᴏʀᴇᴅ\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "<blockquote>❝ The silence is over. ❞</blockquote>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "💬 <b>Chat Restored</b>\n"
        "Everyone can chat again!\n\n"
        "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
    )


def _card_chup_locked(
    target_id: int,
    target_name: str,
    actor_id: int,
    actor_name: str,
    duration_text: str = "indefinite",
    reason: str = "",
    is_group_anon: bool = False,
) -> str:
    who_line = (
        f"👥 <b>Group:</b> {html.escape(target_name)}\n"
        if is_group_anon
        else f'👤 <b>User:</b> <a href="tg://user?id={target_id}">{html.escape(target_name)}</a>\n'
    )
    reason_block = f"<blockquote>💬 <b>Reason:</b> {html.escape(reason)}</blockquote>\n" if reason else ""
    return (
        "˚ ♡ ˚ ♡ ˚\n"
        "🤐 𝓢𝓸𝓯𝓽 𝓜𝓾𝓽𝓮𝓭 🤐\n"
        "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴍᴇꜱꜱᴀɢᴇꜱ ʜɪᴅᴅᴇɴ\n"
        "˚ ♡ ˚ ♡ ˚\n\n"
        f"{who_line}"
        f'🛡 Muted by: <a href="tg://user?id={actor_id}">{html.escape(actor_name)}</a>\n'
        f"<blockquote>⏱ Duration: {html.escape(duration_text)}</blockquote>\n"
        f"{reason_block}"
        "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
    )


def _card_chup_unmuted(target_id: int, target_name: str, actor_id: int, actor_name: str, is_group_anon: bool = False) -> str:
    who_line = (
        f"👥 <b>Group:</b> {html.escape(target_name)}\n"
        if is_group_anon
        else f'👤 <b>User:</b> <a href="tg://user?id={target_id}">{html.escape(target_name)}</a>\n'
    )
    return (
        "✿ ˚ ✧ ☼ ✧ ˚ ✿\n"
        "🔊 𝓤𝓷𝓶𝓾𝓽𝓮𝓭 🔊\n"
        "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴀʟʟ ᴄʟᴇᴀʀ\n"
        "✿ ˚ ✧ ☼ ✧ ˚ ✿\n\n"
        f"{who_line}"
        f'🛡 Unmuted by: <a href="tg://user?id={actor_id}">{html.escape(actor_name)}</a>\n'
        "<blockquote>🎉 Welcome back!</blockquote>\n"
        "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
    )


def _card_sticker_delete(
    enabled: bool,
    admins_exempt: bool = True,
    emoji_also: bool = False,
    duration_note: str = "",
    *,
    admins_only: bool = False,
    admin_off_note: bool = False,
) -> str:
    dur_line = f"\n⏱️ <b>Duration:</b> {html.escape(duration_note)}" if duration_note else ""
    if admins_only:
        return (
            "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
            "🚫 <b>ADMIN STICKERS HIDDEN</b> 🚫\n"
            "ᴀᴅᴍɪɴ ꜱᴛɪᴄᴋᴇʀ ꜱɪʟᴇɴᴄᴇ · ᴀᴄᴛɪᴠᴇ\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "<blockquote>❝ Admin stickers will now be automatically deleted across every topic. ❞</blockquote>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "📍 <b>Scope:</b> All forum topics &amp; General\n"
            "👮 <b>Target:</b> Admins only (regular members unaffected)\n"
            f"🛡️ <b>Always Exempt:</b> Group Owner, Bot Owner &amp; /approve Members{dur_line}\n\n"
            "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
        )
    if admin_off_note:
        extra = (
            "\n📌 <b>Note:</b> Regular member sticker silence remains active."
            if enabled
            else ""
        )
        return (
            "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
            "✨ <b>ADMIN STICKERS ALLOWED</b> ✨\n"
            "ᴀᴅᴍɪɴ ꜱᴛɪᴄᴋᴇʀ ꜱɪʟᴇɴᴄᴇ · ᴏꜰꜰ\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "<blockquote>❝ Admin sticker deletion is now OFF — admins can send stickers again! ❞</blockquote>\n"
            f"━━━━━━━━━━━━━━━━━━{extra}\n\n"
            "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
        )
    if enabled:
        scope_line = "📍 <b>Scope:</b> All forum topics &amp; General"
        if admins_exempt:
            ex_line = "🛡️ <b>Exempt:</b> Admins, Group Owner, Bot Owner &amp; /approve Members"
            quote = "❝ Non-admin stickers will be automatically deleted across every topic. ❞"
        else:
            ex_line = (
                "👮 <b>Admins:</b> Included (stickers deleted)\n"
                "🛡️ <b>Always Exempt:</b> Group Owner, Bot Owner &amp; /approve Members"
            )
            quote = "❝ Member &amp; admin stickers will be automatically deleted across every topic. ❞"
        return (
            "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
            "🚫 <b>STICKERS HIDDEN NOW</b> 🚫\n"
            "ꜱᴛɪᴄᴋᴇʀ ꜱɪʟᴇɴᴄᴇ · ᴀᴄᴛɪᴠᴇ\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"<blockquote>{quote}</blockquote>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"{scope_line}\n"
            f"{ex_line}{dur_line}\n\n"
            "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
        )
    return (
        "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
        "✨ <b>STICKERS ON NOW</b> ✨\n"
        "ꜱᴛɪᴄᴋᴇʀ ꜱɪʟᴇɴᴄᴇ · ꜱᴛᴏᴘᴘᴇᴅ\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "<blockquote>❝ Sticker deletion is now stopped — everyone can send stickers again! ❞</blockquote>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
    )

# ELISHA_USER_STICKER_SILENCE_V20
def _card_user_sticker_delete(
    enabled: bool,
    target_id: int,
    target_name: str,
    duration_note: str = "",
) -> str:
    safe_name = html.escape(str(target_name or f"User {target_id}"))
    mention = f'<a href="tg://user?id={int(target_id)}">{safe_name}</a>'
    if enabled:
        dur_line = f"⏱️ <b>Duration:</b> {html.escape(duration_note)}\n" if duration_note else ""
        return (
            "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
            "🚫 <b>USER STICKERS MUTED</b> 🚫\n"
            "ᴘᴇʀ-ᴜꜱᴇʀ ꜱᴛɪᴄᴋᴇʀ ꜱɪʟᴇɴᴄᴇ · ᴀᴄᴛɪᴠᴇ\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"👤 <b>Member:</b> {mention} (<code>{int(target_id)}</code>)\n"
            "❝ Only this member's stickers will be automatically deleted across every topic. ❞\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"{dur_line}"
            "📍 <b>Scope:</b> All forum topics &amp; General (Other members unaffected)\n\n"
            "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
        )
    return (
        "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
        "✨ <b>USER STICKERS ALLOWED</b> ✨\n"
        "ᴘᴇʀ-ᴜꜱᴇʀ ꜱᴛɪᴄᴋᴇʀ ꜱɪʟᴇɴᴄᴇ · ᴏꜰꜰ\n\n"
        f"👤 <b>Member:</b> {mention} (<code>{int(target_id)}</code>)\n"
        "<blockquote>❝ Sticker deletion stopped for this member — they can send stickers again! ❞</blockquote>\n\n"
        "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
    )


def _get_real_reply_user(message) -> tuple[int | None, str]:
    """Return (user_id, full_name) ONLY if message truly replies to a user's message
    (ignores Telegram forum topic-creation pseudo-replies!)."""
    r = getattr(message, "reply_to_message", None)
    if r is None:
        return None, ""
    if (
        getattr(r, "forum_topic_created", None) is not None
        or getattr(r, "forum_topic_reopened", None) is not None
        or getattr(r, "forum_topic_edited", None) is not None
        or getattr(r, "general_forum_topic_hidden", None) is not None
        or getattr(r, "general_forum_topic_unhidden", None) is not None
    ):
        return None, ""
    tid = getattr(message, "message_thread_id", None)
    if tid is not None and getattr(r, "message_id", None) == tid:
        return None, ""
    u = getattr(r, "from_user", None)
    if u is None or getattr(u, "is_bot", False):
        return None, ""
    # ELISHA_USER_STICKER_SILENCE_V20_1
    if getattr(r, "via_bot", None) is not None and str(getattr(r, "text", "") or "").startswith("/"):
        return None, ""
    fname = " ".join(x for x in (getattr(u, "first_name", None), getattr(u, "last_name", None)) if x).strip()
    return int(u.id), fname or getattr(u, "username", None) or str(u.id)


def _card_mute_user(target_id: int, target_name: str, actor_id: int, actor_name: str, duration_text: str, reason: str = "") -> str:
    reason_block = f"<blockquote>💬 <b>Reason:</b> {html.escape(reason)}</blockquote>\n" if reason else ""
    return (
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        "🤫 <b>𝙼𝚄𝚃𝙴𝙳</b> 🤫\n"
        "✼ ✧ ₊\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        f'👤 <b>User:</b> <a href="tg://user?id={target_id}">{html.escape(target_name)}</a>\n'
        f'🛡️ <b>Muted by:</b> <a href="tg://user?id={actor_id}">{html.escape(actor_name)}</a>\n'
        f"<blockquote>⏱️ <b>Duration:</b> {html.escape(duration_text)}</blockquote>\n"
        f"{reason_block}"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬"
    )


def _card_unmute_user(target_id: int, target_name: str, actor_id: int, actor_name: str) -> str:
    return (
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        "🔊 <b>𝚄𝙽𝙼𝚄𝚃𝙴𝙳</b> 🔊\n"
        "✼ ✧ ₊\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        f'👤 <b>User:</b> <a href="tg://user?id={target_id}">{html.escape(target_name)}</a>\n'
        f'🛡️ <b>Unmuted by:</b> <a href="tg://user?id={actor_id}">{html.escape(actor_name)}</a>\n'
        "<blockquote>💬 <b>Status:</b> can chat again</blockquote>\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬"
    )


def _card_ban_user(target_id: int, target_name: str, actor_name: str, reason: str = "", duration_note: str = "") -> str:
    notice = (
        "☾ 🔨 <b>𝗕𝗔𝗡𝗡𝗘𝗗</b> 🔨 ☾\n"
        "˚ ✧ ˚ ✧ ˚ ✧ ˚\n"
        "══════════════════════\n\n"
        f'👤 User: <a href="tg://user?id={target_id}">{html.escape(target_name)}</a>\n'
        f"🛡 Banned by: {html.escape(actor_name)}"
    )
    if duration_note:
        notice += f"\n⏱️ Duration: {html.escape(duration_note)}"
    if reason:
        notice += f"\n📝 Reason: {html.escape(reason)}"
    notice += "\n\n══════════════════════"
    return notice


def _card_unban_user(target_id: int, target_name: str) -> str:
    return (
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        "🔓 <b>𝚄𝙽𝙱𝙰𝙽𝙽𝙴𝙳</b> 🔓\n"
        "✼ ✧ ₊\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        f'👤 User: <a href="tg://user?id={target_id}">{html.escape(target_name)}</a>\n'
        "<blockquote>✅ <b>Status:</b> can chat again</blockquote>\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬"
    )


def _card_kick_user(target_id: int, target_name: str, reason: str = "") -> str:
    reason_block = f"<blockquote>💬 <b>Reason:</b> {html.escape(reason)}</blockquote>\n" if reason else ""
    return (
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        "👢 <b>KICKED</b> 👢\n"
        "✼ ✧ ₊\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        f'👤 User: <a href="tg://user?id={target_id}">{html.escape(target_name)}</a>\n'
        "🛡️ Status: <b>removed from group</b>\n"
        f"{reason_block}"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬"
    )


def _card_warn_user(
    target_id: int,
    target_name: str,
    new_count: int,
    max_warns: int,
    reason: str = "",
    status_line: str = "",
) -> str:
    reason_block = f"<blockquote>💬 <b>Reason:</b> {html.escape(reason)}</blockquote>\n" if reason else ""
    status_block = f"{status_line}\n" if status_line else ""
    return (
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        "⚠️ <b>WARNING ISSUED</b> ⚠️\n"
        "✼ ✧ ₊\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        f'👤 User: <a href="tg://user?id={target_id}">{html.escape(target_name)}</a>\n'
        f"⚠️ Warnings: <b>{new_count}/{max_warns}</b>\n"
        f"{status_block}"
        f"{reason_block}"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬"
    )


def _card_unwarn_user(target_id: int, target_name: str, new_count: int, max_warns: int) -> str:
    return (
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        "✅ <b>WARNING REMOVED</b> ✅\n"
        "✼ ✧ ₊\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        f'👤 User: <a href="tg://user?id={target_id}">{html.escape(target_name)}</a>\n'
        f"⚠️ Warnings: <b>{new_count}/{max_warns}</b>\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬"
    )


# ==============================================================================
# SHARED CACHE & DB SYNCHRONIZATION HELPERS
# ==============================================================================

async def _sync_sticker_delete_state(
    bot,
    chat_id: int,
    *,
    enabled: bool | None = None,
    admins_exempt: bool | None = None,
    admins_only: bool | None = None,
    emoji_also: bool = False,
    thread_id: int | None = None,
) -> None:
    """Update standalone Sticker Silence (sticker_silence.py) without touching /stickermute or /approve."""
    from app.handlers.sticker_silence import set_sticker_silence_state

    await set_sticker_silence_state(
        chat_id,
        enabled=enabled,
        admins_exempt=admins_exempt,
        admins_only=admins_only,
        bot=bot,
    )

async def _refresh_emergency_caches(bot, chat_id: int, enabled: bool) -> None:
    try:
        from app.handlers.group_access import refresh_topic_mute_cache, refresh_admin_status_cache

        await refresh_topic_mute_cache()
        if enabled:
            await refresh_admin_status_cache(bot, chat_id)
    except Exception:
        pass


async def _get_exempt_topics_safe(chat_id: int) -> list[int]:
    try:
        from app.services.emergency_mute_service import get_exempt_topic_ids

        return list(await get_exempt_topic_ids(chat_id))
    except Exception:
        return []


async def _chup_lock_add(chat_id: int, target_id: int, locked_by: int) -> None:
    from app.handlers import chup_lock as cl

    await cl._ensure_cache()
    key = (int(chat_id), int(target_id))
    async with cl.engine.begin() as conn:
        await conn.exec_driver_sql(
            f"""
            CREATE TABLE IF NOT EXISTS {cl._TABLE} (
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                locked_by INTEGER NOT NULL,
                locked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (chat_id, user_id)
            )
            """
        )
        await conn.exec_driver_sql(
            f"""
            INSERT INTO {cl._TABLE} (chat_id, user_id, locked_by)
            VALUES (?, ?, ?)
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                locked_by = excluded.locked_by,
                locked_at = CURRENT_TIMESTAMP
            """,
            (int(chat_id), int(target_id), int(locked_by)),
        )
    cl._LOCKED.add(key)


async def _chup_lock_remove(chat_id: int, target_id: int) -> bool:
    from app.handlers import chup_lock as cl

    await cl._ensure_cache()
    key = (int(chat_id), int(target_id))
    was_locked = key in cl._LOCKED
    async with cl.engine.begin() as conn:
        await conn.exec_driver_sql(
            f"DELETE FROM {cl._TABLE} WHERE chat_id = ? AND user_id = ?",
            key,
        )
    cl._LOCKED.discard(key)
    return was_locked


async def _chup_lock_clear_group(chat_id: int) -> int:
    from app.handlers import chup_lock as cl

    await cl._ensure_cache()
    cid = int(chat_id)
    matching = [k for k in list(cl._LOCKED) if k[0] == cid]
    async with cl.engine.begin() as conn:
        await conn.exec_driver_sql(f"DELETE FROM {cl._TABLE} WHERE chat_id = ?", (cid,))
    for k in matching:
        cl._LOCKED.discard(k)
    return len(matching)


async def _personal_mute_sync_apply(
    bot,
    chat_id: int,
    target_id: int,
    actor_id: int,
    seconds: int | None,
    reason: str = "",
) -> None:
    """Apply mute using personal_mute.py's EXACT DB table + _PERSONAL_MUTE_CACHE + saved permissions."""
    from app.db.session import SessionLocal
    from app.models.group_personal_mute import GroupPersonalMute
    from app.handlers import personal_mute as pm

    cm = None
    try:
        cm = await bot.get_chat_member(chat_id=chat_id, user_id=target_id)
    except Exception:
        pass

    prior_row = None
    try:
        async with SessionLocal() as session:
            prior_row = await session.get(GroupPersonalMute, {"chat_id": chat_id, "user_id": target_id})
    except Exception:
        pass

    saved_admin_perms: str | None = None
    saved_member_perms: str | None = None
    native_lock = False

    is_admin = bool(cm and cm.status == ChatMemberStatus.ADMINISTRATOR)
    is_owner = bool(cm and cm.status == ChatMemberStatus.OWNER)

    if is_owner:
        # Fallback to chup soft-lock only if owner explicitly targets another creator
        await _chup_lock_add(chat_id, target_id, actor_id)
        return

    if is_admin:
        # Mirror personal_mute.py: temporarily demote admin & store permissions so /unmute restores them!
        try:
            saved_admin_perms = (
                prior_row.admin_permissions
                if (prior_row is not None and prior_row.admin_permissions)
                else pm._serialize_admin_permissions(cm)
            )
            demoted = await pm._temporarily_demote_admin(bot, chat_id, target_id)
            if demoted:
                native_lock = await pm._apply_native_member_mute(bot, chat_id, target_id)
            else:
                # If Telegram refuses demotion (e.g. promoted by another admin), soft-mute via chup_lock + personal_mute DB!
                saved_admin_perms = None
                await _chup_lock_add(chat_id, target_id, actor_id)
        except Exception:
            saved_admin_perms = None
            await _chup_lock_add(chat_id, target_id, actor_id)
    else:
        if prior_row is not None and prior_row.native_lock and prior_row.member_permissions:
            saved_member_perms = prior_row.member_permissions
        else:
            saved_member_perms = pm._serialize_member_permissions(getattr(cm, "permissions", None))
        native_lock = await pm._apply_native_member_mute(bot, chat_id, target_id)

    await pm._save_mute(
        chat_id=chat_id,
        target_id=target_id,
        muted_by=actor_id,
        seconds=seconds,
        admin_permissions=saved_admin_perms,
        mute_reason=reason or None,
        member_permissions=saved_member_perms,
        native_lock=native_lock,
    )


async def _personal_mute_and_chup_sync_unmute(bot, chat_id: int, target_id: int) -> bool:
    """Unmute across ALL stores simultaneously: personal_mute DB+cache, chup_lock DB+_LOCKED, and native Telegram perms.
    Returns True if user was chup-locked (for matching card choice)."""
    from app.db.session import SessionLocal
    from app.models.group_personal_mute import GroupPersonalMute
    from app.handlers import personal_mute as pm

    was_chup = await _chup_lock_remove(chat_id, target_id)

    row = None
    try:
        async with SessionLocal() as session:
            row = await session.get(GroupPersonalMute, {"chat_id": chat_id, "user_id": target_id})
    except Exception:
        pass

    restored_native = False
    if row is not None:
        if row.admin_permissions:
            try:
                await pm._restore_saved_admin(bot, chat_id, target_id, row.admin_permissions)
                restored_native = True
            except Exception:
                pass
        elif row.native_lock:
            try:
                await pm._restore_saved_member(bot, chat_id, target_id, row.member_permissions)
                restored_native = True
            except Exception:
                pass
        await pm._remove_mute(chat_id, target_id)

    if not restored_native:
        try:
            cm = await bot.get_chat_member(chat_id=chat_id, user_id=target_id)
            if cm.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
                await bot.restrict_chat_member(chat_id=chat_id, user_id=target_id, permissions=_FULL_PERMS)
        except Exception:
            pass

    return was_chup and row is None


async def _send_total_silence_tracked(bot, message, chat_id: int, enabled: bool, duration_note: str = "") -> None:
    """Send Total Silence card AND update total_silence_announcement_ids.json (exact parity with DM button!)."""

    try:
        saved_ids = json.loads(TS_ANNOUNCEMENT_FILE.read_text(encoding="utf-8"))
        if not isinstance(saved_ids, dict):
            saved_ids = {}
    except Exception:
        saved_ids = {}

    old_mid = saved_ids.get(str(chat_id))
    if old_mid is not None:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=int(old_mid))
        except Exception:
            pass

    text = _card_total_silence(enabled, duration_note if enabled else "")
    kwargs: dict[str, Any] = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    tid = getattr(message, "message_thread_id", None) if message else None
    if tid:
        kwargs["message_thread_id"] = tid
    try:
        sent = await bot.send_message(**kwargs)
    except Exception:
        sent = await bot.send_message(chat_id=chat_id, text=text, parse_mode="HTML")

    if enabled and sent:
        saved_ids[str(chat_id)] = int(sent.message_id)
    else:
        saved_ids.pop(str(chat_id), None)

    try:
        TS_ANNOUNCEMENT_FILE.write_text(json.dumps(saved_ids, indent=2), encoding="utf-8")
    except Exception:
        pass


# ==============================================================================
# GROQ INTENT PARSER
# ==============================================================================
_SYSTEM_PROMPT = """You are the strict Owner Command Intent Parser for ELISHA, a Telegram group moderation bot.
The group OWNER just sent a message in a Telegram group. Decide if they are giving an actionable command to control the group/members, OR just chatting casually.

Return ONLY valid JSON with this exact shape:
{
  "is_command": true/false,
  "actions": [
    {
      "action": "<ONE_OF_ALLOWED_ACTIONS>",
      "admins_exempt": true,
      "duration_minutes": null,
      "start_time": null,
      "until_time": null,
      "until_tomorrow": false,
      "target_username": null,
      "reason": null,
      "emoji_also": false
    }
  ]
}

ALLOWED ACTIONS (choose ONLY from this exact list):
1. "emergency_mute_on"    -> group mute karo/kardo, emergency mute on kardo, group band kardo, chat lock kardo
2. "emergency_mute_off"   -> group unmute karo/kardo, emergency mute off kardo, group mute hata do, chat khol do
3. "mute_all_non_admins"  -> sabko mute kardo, all non admin ko mute kardo, sabhi members ko mute kardo, sabko chup kara do
4. "unmute_all_non_admins"-> sabko unmute kardo, sabhi ko khol do, sabko bolne do, unmuteall
5. "total_silence_on"     -> total silence on kardo, poora silence kardo, complete silence laga do
6. "total_silence_off"    -> total silence off kardo, silence hata do, silence band kardo
7. "night_mode_on"        -> night mode on kardo (optionally "kal morning 7 am tak", "11 pm se 6 am tak")
8. "night_mode_off"       -> night mode off kardo, night mode band kardo
9. "class_mode_on"        -> class mode on kardo, day mode on kardo (optionally "3 pm tak", "5 baje tak")
10. "class_mode_off"      -> class mode off kardo, day mode off kardo
11. "sticker_delete_on"   -> DISABLE/BLOCK/DELETE stickers! Trigger phrases: "sabki sticker off karo", "sticker off kardo", "stickers off", "sticker band kardo", "sticker block/lock/mute karo", "sabhi sticker delete honi chahiye", "sticker delete on kardo". (IMPORTANT: "sticker off karo" = turn stickers OFF = "sticker_delete_on"! admins_exempt=true ALWAYS by default or if "except admin"; set admins_exempt=false ONLY if owner explicitly says "admin ka bhi delete/band karo"; ALWAYS set emoji_also=false — sticker commands must ONLY delete stickers, never emoji-only text)
12. "sticker_delete_off"  -> ALLOW/ENABLE stickers again! Trigger phrases: "sabki sticker on karo", "sticker on kardo", "stickers on", "sticker allow kardo", "sticker khol do", "sticker chalu karo", "sticker unlock/unmute karo", "sticker delete off kardo", "sticker delete mode off", "sticker delete band karo", "sticker delete hata do". (IMPORTANT: "sticker on karo" = allow stickers = "sticker_delete_off"!)
13. "chup_user"           -> reply to user or @username: isko chup karo, isse chup karao, soft mute kardo (uses /chup soft-mute cache!)
14. "mute_user"           -> reply to user or @username: mute kardo isse, isko mute karo (uses /mute personal_mute cache; optional duration_minutes or until_time)
15. "unmute_user"         -> reply or @username: unmute kardo isse, isko khol do, bolne do isko, chup hatao
16. "ban_user"            -> reply or @username: ban kardo isse, isko ban karo, permanently nikaal do
17. "unban_user"          -> reply or @username: unban kardo isse / @user
18. "kick_user"           -> reply or @username: kick kardo isse, isko nikaal do, bahar karo
19. "delete_message"      -> reply to message: ye message delete kardo, isko hata do
20. "pin_message"         -> reply to message: isko pin kardo
21. "unpin_message"       -> unpin kardo
22. "media_lock_on"       -> photo video band kardo, media lock kardo
23. "media_lock_off"      -> photo video allow kardo, media unlock kardo
24. "group_ai_on"         -> group ai on kardo, ai chalu kardo
25. "group_ai_off"        -> group ai off kardo, ai band kardo
26. "group_status"        -> group ka status batao, kya kya on hai
27. "warn_user"           -> reply or @username: warn kardo isse, isko warn karo, warning do isko
28. "unwarn_user"         -> reply or @username: unwarn kardo isse, warning hata do iski

RULES:
- IMPORTANT DISTINCTION: If owner says "chup karo" / "chup karao" / "soft mute" for a user -> choose "chup_user". If owner says "mute karo" / "mute kardo" for a user -> choose "mute_user".
- REASON EXTRACTION (VERY IMPORTANT): Whenever the owner gives ANY reason for mute, chup, ban, kick, or warn (in English, Hindi, or Hinglish), ALWAYS extract it cleanly into "reason"!
  Examples:
  - "Elisha isko 5 min mute karo spam kar raha hai" -> action="mute_user", duration_minutes=5, reason="spam kar raha hai"
  - "Elisha isko chup karo bakwas kar raha hai" -> action="chup_user", reason="bakwas kar raha hai"
  - "Elisha ban kardo isse gali dene ke liye" -> action="ban_user", reason="gali dene ke liye"
  - "Elisha kick karo promotion kar raha tha" -> action="kick_user", reason="promotion kar raha tha"
  - "Elisha warn karo rules tod raha hai" -> action="warn_user", reason="rules tod raha hai"
  - "Elisha mute karo reason spamming" -> action="mute_user", reason="spamming"
  If NO reason is given, set "reason": null.
- Casual chat / greetings / study questions -> {"is_command": false, "actions": []}.
- Multiple commands in one sentence -> include ALL in "actions".
- Convert ALL clock times to 24h "HH:MM":
  - "kal morning 7 am tak" -> until_time="07:00", until_tomorrow=true
  - "3 pm tak" -> until_time="15:00"
  - "1 min ke liye" -> duration_minutes=1
  - "30 min ke liye" -> duration_minutes=30
  - "2 ghante ke liye" -> duration_minutes=120
- Output STRICT JSON only. No markdown fences or extra text.
"""


def _extract_json_obj(raw: str) -> dict[str, Any] | None:
    if not raw:
        return None
    s = re.sub(r"<think>.*?</think>", "", raw, flags=re.S | re.I).strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.I).strip()
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    m = re.search(r"\{.*\}", s, flags=re.S)
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


# ELISHA_ADMIN_STICKER_FIX_V91
def _classify_sticker_scope(text: str) -> str:
    """Determine sticker targeting scope: 'admins_only' | 'all_including_admins' | 'group_non_admins'."""
    t = re.sub(r"\s+", " ", (text or "").lower()).strip()
    has_admin = bool(re.search(r"\badmins?\b", t))
    if not has_admin:
        return "group_non_admins"

    # Explicit exclusion of admins ("except admin", "admin ko chhod kar", "non-admin")
    if re.search(
        r"\b(?:except\s+admins?|without\s+admins?|non[\s-]*admins?|admins?\s+(?:ko\s+)?(?:chhod|chhor|chor|exempt|mat\s+kar|nahi|nhi))\b",
        t,
    ):
        return "group_non_admins"

    # Explicit "all + admins" ("admin ke bhi", "including admin", "sabki + admin", "even admins")
    if re.search(
        r"\b(?:admins?\s+(?:ka\s+bhi|ke\s+bhi|ki\s+bhi|ko\s+bhi|k\s+bhi|bhi|too|also|samet|included|include)|"
        r"including\s+admins?|even\s+admins?|no\s+admins?\s+exempt|admins?\s+ke\s+stickers?\s+bhi|"
        r"(?:sabki|sabke|sabhi|all\s+members?|members?)\b.*\badmins?|\badmins?\b.*\b(?:sabki|sabke|sabhi|all\s+members?|members?))\b",
        t,
    ):
        return "all_including_admins"

    # Direct admin targeting ("ELISHA admin ke sticker delete karo", "ELISHA admin ke sticker delete off karo", "ELISHA admin sticker off karo")
    return "admins_only"


def _classify_sticker_intent(text: str) -> tuple[str | None, bool, bool]:
    """Disambiguate Hinglish/English sticker phrasing cleanly.

    Returns (action_or_None, admins_exempt, emoji_also):
    - "ELISHA admin ke sticker delete karo"        -> ("sticker_delete_on", False, False)
    - "ELISHA admin ke sticker delete off karo"    -> ("sticker_delete_off", True, False)
    - "ELISHA admin ke sticker off karo"           -> ("sticker_delete_on", False, False)
    - "ELISHA admin ke sticker on karo"            -> ("sticker_delete_off", True, False)
    - "sabki sticker off karo" / "sticker band"    -> ("sticker_delete_on", True, False)
    - "sabki sticker on karo" / "sticker delete off" -> ("sticker_delete_off", True, False)
    """
    t = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if "sticker" not in t and "stiker" not in t:
        return None, True, False
    t = re.sub(r"\bstikers?\b", "sticker", t)

    emoji_also = bool(re.search(r"\bemojis?\b", t))
    scope = _classify_sticker_scope(t)
    admins_exempt = (scope == "group_non_admins")

    # 1. Explicit "sticker delete/lock/ban/mute/block [mode] OFF/band/hata/stop/karo-off" -> STOP deleting (sticker_delete_off)
    if re.search(
        r"\bsticker[s]?\s+(?:ko\s+)?(?:delete|deletion|lock|mute|ban|block)\s*(?:mode\s*)?(?:ko\s*)?(?:off|band|bnd|stop|hata\w*|remove|disable|khatam)\b",
        t,
    ) or re.search(
        r"\b(?:stop|disable|hata\w*|off|band|bnd)\s+(?:admins?\s+(?:ke|ka|ki)\s+)?sticker[s]?\s+(?:delete|deletion|lock|mute|ban|block)\b",
        t,
    ):
        return "sticker_delete_off", admins_exempt, emoji_also

    # 2. Explicit "sticker delete/lock/mute/block [mode] ON/chalu/start/karo/kardo/kar" -> START deleting (sticker_delete_on)
    if re.search(
        r"\bsticker[s]?\s+(?:ko\s+)?(?:delete|deletion|lock|mute|ban|block)\s*(?:mode\s*)?(?:ko\s*)?(?:on|chalu|start|enable|karo|kar\s+do|kardo|kar\s+de|kar|honi|hona|laga\w*)\b",
        t,
    ) or re.search(
        r"\b(?:delete|mute|lock|block)\s+(?:admins?\s+(?:ke|ka|ki)\s+)?sticker[s]?\b",
        t,
    ):
        return "sticker_delete_on", admins_exempt, emoji_also

    # 3. Direct "sticker allow / khol / unlock / unmute / enable / show / visible / on / chalu / start / wapas" -> ALLOW stickers (sticker_delete_off)
    if re.search(
        r"\b(?:allow|khol\w*|unlock|unmute|enable|restore|wapas|visible|show|unhide)\b",
        t,
    ) or (
        re.search(r"\b(?:on|chalu|start|open)\b", t)
        and not re.search(r"\b(?:delete|deletion|lock|mute|ban|block|hide|hidden)\b", t)
    ):
        return "sticker_delete_off", admins_exempt, emoji_also

    # 4. Direct "sticker off / band / disable / block / lock / mute / delete / hide / hidden / rok" -> BLOCK stickers (sticker_delete_on)
    if re.search(
        r"\b(?:off|band|bnd|disable|block|lock|mute|delete|hide|hidden|chhupa\w*|rok\w*|mana)\b",
        t,
    ):
        return "sticker_delete_on", admins_exempt, emoji_also

    return None, admins_exempt, emoji_also

def _normalize_parsed_actions(text: str, parsed: dict[str, Any] | None) -> dict[str, Any] | None:
    """Fix common Hinglish LLM inversions (e.g. 'sabki sticker off karo' wrongly parsed as sticker_delete_off)."""
    if not isinstance(parsed, dict) or not parsed.get("is_command"):
        return parsed
    actions = parsed.get("actions")
    if not isinstance(actions, list):
        return parsed

    stk_act, stk_admins_exempt, _ = _classify_sticker_intent(text)
    if stk_act:
        for a in actions:
            if isinstance(a, dict) and a.get("action") in ("sticker_delete_on", "sticker_delete_off", "mute_user", "unmute_user", "chup_user"):
                a["action"] = stk_act
                a["emoji_also"] = False
                if stk_act == "sticker_delete_on":
                    a["admins_exempt"] = stk_admins_exempt
    return parsed


def _emergency_fallback_parse(text: str, *, has_reply: bool) -> dict[str, Any] | None:
    t = text.lower().strip()
    dur = None
    m_dur = re.search(r"(\d+)\s*(min|minute|minutes|hr|hour|hours|ghanta|ghante)\b", t)
    if m_dur:
        val = int(m_dur.group(1))
        dur = val * 60 if m_dur.group(2).startswith(("h", "g")) else val

    is_off = bool(re.search(r"\b(off|band\s*hata|hata\s*do|unmute|unban|khol\s*do|allow|unlock|reopen)\b", t))
    if "total silence" in t:
        return {"is_command": True, "actions": [{"action": "total_silence_off" if is_off else "total_silence_on", "duration_minutes": dur}]}
    if "night mode" in t:
        return {"is_command": True, "actions": [{"action": "night_mode_off" if is_off else "night_mode_on"}]}
    if "class mode" in t or "day mode" in t:
        return {"is_command": True, "actions": [{"action": "class_mode_off" if is_off else "class_mode_on"}]}
    if "sticker" in t or (has_reply and re.search(r"\b(sticker|stickers)\b", t)):
        stk_act, stk_ex, stk_em = _classify_sticker_intent(text if "sticker" in text.lower() else f"sticker {text}")
        if stk_act:
            return {"is_command": True, "actions": [{"action": stk_act, "admins_exempt": stk_ex, "duration_minutes": dur, "emoji_also": False}]}
    if "sabko" in t or "non admin" in t or "all member" in t or "unmuteall" in t:
        if "unmute" in t or "khol" in t:
            return {"is_command": True, "actions": [{"action": "unmute_all_non_admins"}]}
        if "mute" in t or "chup" in t:
            return {"is_command": True, "actions": [{"action": "mute_all_non_admins", "duration_minutes": dur}]}
    if ("group" in t or "emergency" in t) and ("mute" in t or "unmute" in t):
        return {"is_command": True, "actions": [{"action": "emergency_mute_off" if is_off else "emergency_mute_on", "duration_minutes": dur}]}
    if has_reply or "@" in t:
        m_rsn = re.search(r"(?i)\b(?:reason|kyuki|kyunki|because|for\s+the\s+reason)\s*[:\-]?\s*(.+)$", text)
        rsn = m_rsn.group(1).strip() if m_rsn else None
        if "unwarn" in t or ("warn" in t and ("hata" in t or "remove" in t)):
            return {"is_command": True, "actions": [{"action": "unwarn_user"}]}
        if "warn" in t:
            return {"is_command": True, "actions": [{"action": "warn_user", "reason": rsn}]}
        if "unban" in t:
            return {"is_command": True, "actions": [{"action": "unban_user"}]}
        if "ban" in t:
            return {"is_command": True, "actions": [{"action": "ban_user", "duration_minutes": dur, "reason": rsn}]}
        if "kick" in t or "nikaal" in t or "nikal" in t:
            return {"is_command": True, "actions": [{"action": "kick_user", "reason": rsn}]}
        if "unmute" in t:
            return {"is_command": True, "actions": [{"action": "unmute_user"}]}
        if "chup" in t or "soft mute" in t:
            return {"is_command": True, "actions": [{"action": "chup_user", "duration_minutes": dur, "reason": rsn}]}
        if "mute" in t:
            return {"is_command": True, "actions": [{"action": "mute_user", "duration_minutes": dur, "reason": rsn}]}
    return None


def _sync_parse_intent_groq(text: str, *, has_reply: bool, reply_user_name: str, now_ist_str: str) -> dict[str, Any] | None:
    # OWNER_AI_SYNC_V7: Unified Advanced 120B + Live Router (Groq / Gemini / Cloudflare)
    user_payload = (
        f"Current IST Time: {now_ist_str}\n"
        f"Has Reply Target: {has_reply}"
        + (f" (Replied User: {reply_user_name})" if has_reply and reply_user_name else "")
        + f"\nOwner Message: {text}"
    )
    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": user_payload},
    ]

    try:
        from app.services.owner_ai_sync import run_owner_ai_json
        content, _prov, _mdl = run_owner_ai_json(
            messages,
            max_tokens=360,
            temperature=0.0,
            want_json=True,
        )
        if content:
            parsed = _extract_json_obj(content)
            if parsed is not None:
                return _normalize_parsed_actions(text, parsed)
    except Exception as exc:
        logger.warning("OwnerAI synced parser failed: %s", exc)

    return _emergency_fallback_parse(text, has_reply=has_reply)


# ==============================================================================
# TARGET RESOLUTION & REPLY HELPERS
# ==============================================================================
async def _resolve_target_user(message, bot, chat_id: int, target_username: str | None) -> tuple[int | None, str, bool]:
    """Returns (target_id, display_name, is_anonymous_group_sender)."""

    rep = getattr(message, "reply_to_message", None)
    if rep is not None:
        sc = getattr(rep, "sender_chat", None)
        if sc is not None and int(sc.id) == int(chat_id):
            return int(chat_id), (getattr(message.chat, "title", None) or "This group"), True
        if getattr(rep, "from_user", None):
            u = rep.from_user
            return int(u.id), (u.first_name or u.username or str(u.id)), False

    for ent in getattr(message, "entities", None) or ():
        if getattr(ent, "type", None) == "text_mention" and getattr(ent, "user", None):
            u = ent.user
            return int(u.id), (u.first_name or str(u.id)), False

    txt = message.text or ""
    m_id = re.search(r"\b(\d{6,15})\b", txt)
    if m_id and not re.search(r"\b(?:am|pm|baje|min|hr|ghante|sec)\b", txt[m_id.end() : m_id.end() + 12], re.I):
        uid = int(m_id.group(1))
        try:
            cm = await bot.get_chat_member(chat_id=chat_id, user_id=uid)
            return uid, (cm.user.first_name or str(uid)), False
        except Exception:
            return uid, str(uid), False

    uname = (target_username or "").lstrip("@").strip()
    if not uname:
        m_u = re.search(r"@([A-Za-z0-9_]{3,32})", txt)
        if m_u:
            uname = m_u.group(1)
    if uname:
        try:
            from app.db.session import SessionLocal
            from app.handlers.moderation import _resolve_username

            async with SessionLocal() as session:
                uobj = await _resolve_username(session, uname)
                if uobj and getattr(uobj, "id", None):
                    return int(uobj.id), (getattr(uobj, "first_name", None) or f"@{uname}"), False
        except Exception:
            pass
    return None, "", False


async def _send_reply_card(message, text: str, *, egui_key: str | None = None) -> None:
    kwargs: dict[str, Any] = {"parse_mode": "HTML"}
    tid = getattr(message, "message_thread_id", None)
    if tid:
        kwargs["message_thread_id"] = tid
    if egui_key:
        try:
            await message.reply_text(text, _egui_key=egui_key, **kwargs)
            return
        except TypeError:
            pass
        except Exception:
            pass
    try:
        await message.reply_text(text, **kwargs)
    except Exception:
        await message.reply_text(text, parse_mode="HTML")


async def _send_group_announcement(bot, message, chat_id: int, text: str) -> None:

    kwargs: dict[str, Any] = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    tid = getattr(message, "message_thread_id", None) if message else None
    if tid:
        kwargs["message_thread_id"] = tid
    try:
        await bot.send_message(**kwargs)
    except Exception:
        await bot.send_message(chat_id=chat_id, text=text, parse_mode="HTML")


# ==============================================================================
# ACTION EXECUTOR (Full DB + Cache + DM + /Excepexamtopic Sync!)
# ==============================================================================
async def _execute_action(
    act_obj: dict[str, Any],
    *,
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    now_ist: datetime,
) -> bool:

    action = str(act_obj.get("action") or "").strip().lower()
    chat = update.effective_chat
    message = update.effective_message
    actor = update.effective_user
    bot = context.bot
    chat_id = int(chat.id)
    actor_id = int(actor.id)
    actor_name = getattr(actor, "full_name", None) or getattr(actor, "first_name", None) or "Owner"

    admins_exempt = bool(act_obj.get("admins_exempt", True))
    reason = (act_obj.get("reason") or "").strip()
    until_ist = _compute_until_ist(act_obj, now_ist)
    dur_seconds = _compute_duration_seconds(act_obj, now_ist, until_ist)
    until_utc_naive = (
        until_ist.astimezone(timezone.utc).replace(tzinfo=None)
        if until_ist is not None
        else None
    )
    dur_note = "" if (until_ist is None and act_obj.get("duration_minutes") is None) else _format_duration_label(act_obj, until_ist)

    # 1. EMERGENCY MUTE ON / OFF (100% synced with DM button & respects /Excepexamtopic!)
    if action == "emergency_mute_on":
        from app.services.emergency_mute_service import get_group_emergency_state, set_group_emergency_mute

        await set_group_emergency_mute(
            chat_id,
            enabled=True,
            admins_exempt=admins_exempt,
            mute_until=until_utc_naive,
            muted_by=actor_id,
        )
        await _refresh_emergency_caches(bot, chat_id, True)
        _cancel_revert(chat_id, "emergency_mute")

        if until_ist is not None:
            delay_s = (until_ist - now_ist).total_seconds()
            async def _auto_off_em():
                if 'sticker' in str(getattr(message, 'text', '') or getattr(message, 'caption', '') or '').lower():
                    if await _elisha_sticker_reply_router(bot, message, int(chat_id)):
                        return True

                _, cur_on, _ = await get_group_emergency_state(chat_id)
                if not cur_on:
                    return  # Already turned OFF manually from DM or group!
                await set_group_emergency_mute(chat_id, enabled=False, muted_by=actor_id)
                await _refresh_emergency_caches(bot, chat_id, False)
                try:
                    await bot.send_message(chat_id=chat_id, text=_card_emergency_mute(False, actor_id, actor_name), parse_mode="HTML")
                except Exception:
                    pass
            _schedule_revert(chat_id, "emergency_mute", delay_s, _auto_off_em)

        await _send_group_announcement(bot, message, chat_id, _card_emergency_mute(True, actor_id, actor_name, dur_note))
        try:
            from app.services.owner_ai_sync import fire_owner_mod_sync_bg
            fire_owner_mod_sync_bg(bot, chat_id=chat_id, chat_title=getattr(chat, "title", "") or "", actor_id=actor_id, actor_name=actor_name, action_label="🔇 Group Mute ON", detail=dur_note or "Manual", synced_layers="EmergencyMute DB + TopicCache + /Excepexamtopic + Official Card + DM Button")
        except Exception:
            pass
        return True

    if action == "emergency_mute_off":
        from app.services.emergency_mute_service import set_group_emergency_mute

        _cancel_revert(chat_id, "emergency_mute")
        _cancel_revert(chat_id, "mute_all")
        await set_group_emergency_mute(chat_id, enabled=False, muted_by=actor_id)
        await _refresh_emergency_caches(bot, chat_id, False)
        await _send_group_announcement(bot, message, chat_id, _card_emergency_mute(False, actor_id, actor_name))
        try:
            from app.services.owner_ai_sync import fire_owner_mod_sync_bg
            fire_owner_mod_sync_bg(bot, chat_id=chat_id, chat_title=getattr(chat, "title", "") or "", actor_id=actor_id, actor_name=actor_name, action_label="🔊 Group Unmute (OFF)", synced_layers="EmergencyMute DB + TopicCache + Official Card + DM Button")
        except Exception:
            pass
        return True

    # 2. MUTE / UNMUTE ALL NON-ADMINS (Respects /Excepexamtopic! Never locks Telegram perms if exempt topics exist!)
    if action == "mute_all_non_admins":
        from app.services.emergency_mute_service import get_group_emergency_state, set_group_emergency_mute

        await set_group_emergency_mute(
            chat_id,
            enabled=True,
            admins_exempt=True,
            mute_until=until_utc_naive,
            muted_by=actor_id,
        )
        await _refresh_emergency_caches(bot, chat_id, True)

        # CRITICAL: Only apply Telegram-level global chat permission lock if there are NO /Excepexamtopic topics!
        # Otherwise Emergency Mute cache enforces non-admin mute cleanly across all non-exempt topics while keeping exam topics open.
        exempt_topics = await _get_exempt_topics_safe(chat_id)
        locked_global_perms = False
        if not exempt_topics:
            try:
                await bot.set_chat_permissions(chat_id=chat_id, permissions=_MUTE_PERMS)
                locked_global_perms = True
            except Exception:
                pass

        _cancel_revert(chat_id, "mute_all")
        if until_ist is not None:
            delay_s = (until_ist - now_ist).total_seconds()
            async def _auto_unmute_all():
                if 'sticker' in str(getattr(message, 'text', '') or getattr(message, 'caption', '') or '').lower():
                    if await _elisha_sticker_reply_router(bot, message, int(chat_id)):
                        return True

                _, cur_on, _ = await get_group_emergency_state(chat_id)
                if not cur_on:
                    return
                await set_group_emergency_mute(chat_id, enabled=False, muted_by=actor_id)
                await _refresh_emergency_caches(bot, chat_id, False)
                if locked_global_perms:
                    try:
                        await bot.set_chat_permissions(chat_id=chat_id, permissions=_FULL_PERMS)
                    except Exception:
                        pass
                try:
                    await bot.send_message(chat_id=chat_id, text=_card_emergency_mute(False, actor_id, actor_name), parse_mode="HTML")
                except Exception:
                    pass
            _schedule_revert(chat_id, "mute_all", delay_s, _auto_unmute_all)

        await _send_group_announcement(bot, message, chat_id, _card_emergency_mute(True, actor_id, actor_name, dur_note))
        try:
            from app.services.owner_ai_sync import fire_owner_mod_sync_bg
            fire_owner_mod_sync_bg(bot, chat_id=chat_id, chat_title=getattr(chat, "title", "") or "", actor_id=actor_id, actor_name=actor_name, action_label="🔇 Group Mute ON", detail=dur_note or "Manual", synced_layers="EmergencyMute DB + TopicCache + /Excepexamtopic + Official Card + DM Button")
        except Exception:
            pass
        return True

    if action == "unmute_all_non_admins":
        from app.services.emergency_mute_service import set_group_emergency_mute

        _cancel_revert(chat_id, "mute_all")
        _cancel_revert(chat_id, "emergency_mute")
        await set_group_emergency_mute(chat_id, enabled=False, muted_by=actor_id)
        await _refresh_emergency_caches(bot, chat_id, False)
        await _chup_lock_clear_group(chat_id)
        try:
            await bot.set_chat_permissions(chat_id=chat_id, permissions=_FULL_PERMS)
        except Exception:
            pass
        await _send_group_announcement(bot, message, chat_id, _card_emergency_mute(False, actor_id, actor_name))
        try:
            from app.services.owner_ai_sync import fire_owner_mod_sync_bg
            fire_owner_mod_sync_bg(bot, chat_id=chat_id, chat_title=getattr(chat, "title", "") or "", actor_id=actor_id, actor_name=actor_name, action_label="🔊 Group Unmute (OFF)", synced_layers="EmergencyMute DB + TopicCache + Official Card + DM Button")
        except Exception:
            pass
        return True

    # 3. TOTAL SILENCE ON / OFF (100% synced with DB, cache, DM button & total_silence_announcement_ids.json!)
    if action == "total_silence_on":
        from app.services.total_silence_service import get_total_silence_state, set_total_silence_state
        from app.handlers.total_silence import refresh_total_silence_cache

        await set_total_silence_state(chat_id, True)
        await refresh_total_silence_cache(bot)
        _cancel_revert(chat_id, "total_silence")

        if until_ist is not None:
            delay_s = (until_ist - now_ist).total_seconds()
            async def _auto_off_ts():
                if not await get_total_silence_state(chat_id):
                    return  # Already turned OFF from DM!
                await set_total_silence_state(chat_id, False)
                await refresh_total_silence_cache(bot)
                await _send_total_silence_tracked(bot, None, chat_id, False)
            _schedule_revert(chat_id, "total_silence", delay_s, _auto_off_ts)

        await _send_total_silence_tracked(bot, message, chat_id, True, dur_note)
        try:
            from app.services.owner_ai_sync import fire_owner_mod_sync_bg
            fire_owner_mod_sync_bg(bot, chat_id=chat_id, chat_title=getattr(chat, "title", "") or "", actor_id=actor_id, actor_name=actor_name, action_label="🤫 Total Silence ON", detail=dur_note or "Manual", synced_layers="TotalSilence DB + RuntimeCache + TrackedCard + DM Button")
        except Exception:
            pass
        return True

    if action == "total_silence_off":
        from app.services.total_silence_service import set_total_silence_state
        from app.handlers.total_silence import refresh_total_silence_cache

        _cancel_revert(chat_id, "total_silence")
        await set_total_silence_state(chat_id, False)
        await refresh_total_silence_cache(bot)
        await _send_total_silence_tracked(bot, message, chat_id, False)
        try:
            from app.services.owner_ai_sync import fire_owner_mod_sync_bg
            fire_owner_mod_sync_bg(bot, chat_id=chat_id, chat_title=getattr(chat, "title", "") or "", actor_id=actor_id, actor_name=actor_name, action_label="🔊 Total Silence OFF", synced_layers="TotalSilence DB + RuntimeCache + TrackedCard + DM Button")
        except Exception:
            pass
        return True

    # 4. NIGHT MODE & CLASS/DAY MODE (100% synced with GroupQuietMode DB, cache, DM buttons & official banner!)
    if action in ("night_mode_on", "class_mode_on"):
        from app.services.quiet_mode_service import (
            get_group_quiet_mode,
            is_minute_in_window,
            refresh_quiet_mode_cache,
            send_quiet_mode_transition_banner,
            set_last_window_state,
            update_group_quiet_mode,
        )

        is_night = action == "night_mode_on"
        mode = "night" if is_night else "day"
        prefix = "night" if is_night else "day"
        label = "🌙 Night Mode" if is_night else "☀️ Class Mode"

        cfg = await get_group_quiet_mode(chat_id)
        now_min = now_ist.hour * 60 + now_ist.minute

        start_min = _parse_hhmm(act_obj.get("start_time"))
        end_min = _parse_hhmm(act_obj.get("until_time"))
        if end_min is None and until_ist is not None:
            end_min = until_ist.hour * 60 + until_ist.minute

        cur_start = int(cfg.get(f"{prefix}_start_minute", 1380 if is_night else 540))
        cur_end = int(cfg.get(f"{prefix}_end_minute", 360 if is_night else 1020))

        if start_min is None:
            if end_min is not None or not is_minute_in_window(now_min, cur_start, cur_end):
                start_min = now_min
            else:
                start_min = cur_start
        if end_min is None:
            end_min = cur_end
        if start_min == end_min:
            end_min = (end_min + 60) % 1440

        await update_group_quiet_mode(
            chat_id,
            **{
                f"{prefix}_enabled": True,
                f"{prefix}_start_minute": start_min,
                f"{prefix}_end_minute": end_min,
            },
        )
        # OWNER_AI_SYNC_V7_NM_ON
        from app.services.owner_ai_sync import fire_owner_mod_sync_bg, sync_night_class_runtime_cache
        await sync_night_class_runtime_cache(bot)

        active_now = is_minute_in_window(now_min, start_min, end_min)
        banner_sent = False
        if active_now:
            set_last_window_state(chat_id, mode, True)
            try:
                _sent_mid = await send_quiet_mode_transition_banner(bot, chat_id=chat_id, mode=mode, is_on=True)
                banner_sent = _sent_mid is not None
            except Exception as exc:
                logger.warning("Quiet mode ON banner failed: %s", exc)

        if not banner_sent:
            await _send_reply_card(
                message,
                f"{label} <b>ON</b>\n<blockquote>⏰ <code>{_fmt_minute_12h(start_min)}</code> → <code>{_fmt_minute_12h(end_min)}</code></blockquote>",
            )
        fire_owner_mod_sync_bg(
            bot,
            chat_id=chat_id,
            chat_title=getattr(chat, "title", "") or f"Chat {chat_id}",
            actor_id=actor_id,
            actor_name=actor_name,
            action_label=f"{label} ON",
            detail=f"{_fmt_minute_12h(start_min)} → {_fmt_minute_12h(end_min)} (Banner: {'PNG Sent' if banner_sent else 'Scheduled Card'})",
            engine="OwnerAI Sync",
            synced_layers="QuietMode DB + RuntimeCache + CustomBanner + DM Panel",
        )
        return True

    if action in ("night_mode_off", "class_mode_off"):
        from app.services.quiet_mode_service import (
            refresh_quiet_mode_cache,
            send_quiet_mode_transition_banner,
            set_last_window_state,
            update_group_quiet_mode,
        )

        is_night = action == "night_mode_off"
        mode = "night" if is_night else "day"
        prefix = "night" if is_night else "day"
        label = "🌙 Night Mode" if is_night else "☀️ Class Mode"

        await update_group_quiet_mode(chat_id, **{f"{prefix}_enabled": False})
        # OWNER_AI_SYNC_V7_NM_OFF
        from app.services.owner_ai_sync import fire_owner_mod_sync_bg, sync_night_class_runtime_cache
        await sync_night_class_runtime_cache(bot)
        set_last_window_state(chat_id, mode, False)
        banner_sent = False
        try:
            _sent_mid = await send_quiet_mode_transition_banner(bot, chat_id=chat_id, mode=mode, is_on=False)
            banner_sent = _sent_mid is not None
        except Exception:
            pass
        if not banner_sent:
            await _send_reply_card(message, f"{label} <b>OFF</b>")
        fire_owner_mod_sync_bg(
            bot,
            chat_id=chat_id,
            chat_title=getattr(chat, "title", "") or f"Chat {chat_id}",
            actor_id=actor_id,
            actor_name=actor_name,
            action_label=f"{label} OFF",
            detail="Old banner unpinned/cleared + OFF banner synced",
            engine="OwnerAI Sync",
            synced_layers="QuietMode DB + RuntimeCache + CustomBanner + DM Panel",
        )
        return True

    # 5. STICKER DELETE MODE ON / OFF (Strictly deletes non-admin stickers only — never alters group moderation/perms!)
    if action == "sticker_delete_on":
        from app.handlers.sticker_silence import get_sticker_silence_state, set_user_sticker_silence, is_user_sticker_silenced

        # Per-user sticker mute if Owner replied to a specific member (or specified @username)
        _ruid, _rname = _get_real_reply_user(message)
        if not _ruid and act_obj.get("target_username"):
            _ruid, _rname, _ = await _resolve_target_user(message, bot, chat_id, act_obj.get("target_username"))
        if _ruid:
            _me = await bot.get_me()
            if int(_ruid) in (OWNER_ID, int(_me.id)):
                await _send_reply_card(message, '🛡️ Sticker mute cannot be applied to the Owner or ELISHA.')
                return True
            await set_user_sticker_silence(chat_id, int(_ruid), enabled=True, actor_id=int(getattr(message.from_user, 'id', 0) or 0))
            _rev_tag = f"sticker_user:{int(_ruid)}"
            _cancel_revert(chat_id, _rev_tag)
            if until_ist is not None:
                _delay_s = (until_ist - now_ist).total_seconds()
                async def _auto_off_user_stk(_uid=int(_ruid), _uname=_rname):
                    if 'sticker' in str(getattr(message, 'text', '') or getattr(message, 'caption', '') or '').lower():
                        if await _elisha_sticker_reply_router(bot, message, int(chat_id)):
                            return True

                    if not is_user_sticker_silenced(chat_id, _uid):
                        return
                    await set_user_sticker_silence(chat_id, _uid, enabled=False)
                    try:
                        await bot.send_message(chat_id=chat_id, text=_card_user_sticker_delete(False, _uid, _uname), parse_mode="HTML")
                    except Exception:
                        pass
                _schedule_revert(chat_id, _rev_tag, _delay_s, _auto_off_user_stk)
            await _send_reply_card(message, _card_user_sticker_delete(True, int(_ruid), _rname, duration_note=dur_note))
            return True

        emoji_also = False
        cur_tid = getattr(message, "message_thread_id", None)
        await _sync_sticker_delete_state(
            bot,
            chat_id,
            enabled=True,
            admins_exempt=admins_exempt,
            emoji_also=emoji_also,
            thread_id=cur_tid,
        )

        _cancel_revert(chat_id, "sticker_delete")
        if until_ist is not None:
            delay_s = (until_ist - now_ist).total_seconds()
            async def _auto_off_stk():
                if 'sticker' in str(getattr(message, 'text', '') or getattr(message, 'caption', '') or '').lower():
                    if await _elisha_sticker_reply_router(bot, message, int(chat_id)):
                        return True

                st = await get_sticker_silence_state(chat_id)
                still_on = bool(st[0]) if isinstance(st, (tuple, list)) else bool(st)
                if not still_on:
                    return
                await _sync_sticker_delete_state(bot, chat_id, enabled=False, thread_id=cur_tid)
                try:
                    await bot.send_message(chat_id=chat_id, text=_card_sticker_delete(False), parse_mode="HTML")
                except Exception:
                    pass
            _schedule_revert(chat_id, "sticker_delete", delay_s, _auto_off_stk)

        await _send_group_announcement(
            bot,
            message,
            chat_id,
            _card_sticker_delete(True, admins_exempt=admins_exempt, emoji_also=emoji_also, duration_note=dur_note),
        )
        return True

    if action == "sticker_delete_off":
        from app.handlers.sticker_silence import set_user_sticker_silence

        _ruid, _rname = _get_real_reply_user(message)
        if not _ruid and act_obj.get("target_username"):
            _ruid, _rname, _ = await _resolve_target_user(message, bot, chat_id, act_obj.get("target_username"))
        if _ruid:
            _cancel_revert(chat_id, f"sticker_user:{int(_ruid)}")
            await set_user_sticker_silence(chat_id, int(_ruid), enabled=False)
            await _send_reply_card(message, _card_user_sticker_delete(False, int(_ruid), _rname))
            return True

        cur_tid = getattr(message, "message_thread_id", None)
        _cancel_revert(chat_id, "sticker_delete")
        await _sync_sticker_delete_state(
            bot,
            chat_id,
            enabled=False,
            emoji_also=bool(act_obj.get("emoji_also", False)),
            thread_id=cur_tid,
        )
        await _send_group_announcement(bot, message, chat_id, _card_sticker_delete(False))
        return True

    # 6. USER MODERATION: /chup, /mute, /unmute, /ban, /unban, /kick (EXACT Same DB + Cache + Cards!)
    if action in ("chup_user", "mute_user", "unmute_user", "ban_user", "unban_user", "kick_user", "warn_user", "unwarn_user"):
        target_id, target_name, is_group_anon = await _resolve_target_user(message, bot, chat_id, act_obj.get("target_username"))
        if not target_id:
            await _send_reply_card(message, '⚠️ Target user not found — reply to their message or mention <code>@username</code>.')
            return True

        me = await bot.get_me()
        if not is_group_anon and target_id in (OWNER_ID, me.id) and action != "unmute_user":
            await _send_reply_card(message, '🛡️ This action cannot be applied to the Owner or ELISHA.')
            return True

        # A) /chup <-> "Elisha isko chup karo" (SAME chup_lock table + _LOCKED cache!)
        if action == "chup_user":
            await _chup_lock_add(chat_id, target_id, actor_id)
            dur_text = _format_duration_label(act_obj, until_ist)
            _cancel_revert(chat_id, f"chup:{target_id}")
            if dur_seconds and dur_seconds > 0:
                async def _auto_unchup():
                    if 'sticker' in str(getattr(message, 'text', '') or getattr(message, 'caption', '') or '').lower():
                        if await _elisha_sticker_reply_router(bot, message, int(chat_id)):
                            return True

                    removed = await _chup_lock_remove(chat_id, target_id)
                    if removed:
                        try:
                            await bot.send_message(
                                chat_id=chat_id,
                                text=_card_chup_unmuted(target_id, target_name, actor_id, actor_name, is_group_anon=is_group_anon),
                                parse_mode="HTML",
                            )
                        except Exception:
                            pass
                _schedule_revert(chat_id, f"chup:{target_id}", float(dur_seconds), _auto_unchup)

            await _send_reply_card(
                message,
                _card_chup_locked(target_id, target_name, actor_id, actor_name, dur_text, reason=reason, is_group_anon=is_group_anon),
            )
            return True

        # B) /mute <-> "Elisha isko mute karo" (SAME personal_mute DB + _PERSONAL_MUTE_CACHE + saved perms!)
        if action == "mute_user":
            if is_group_anon:
                await _chup_lock_add(chat_id, chat_id, actor_id)
                await _send_reply_card(
                    message,
                    _card_chup_locked(chat_id, target_name, actor_id, actor_name, _format_duration_label(act_obj, until_ist), reason=reason, is_group_anon=True),
                )
                return True

            await _personal_mute_sync_apply(bot, chat_id, target_id, actor_id, dur_seconds, reason=reason)
            dur_text = _format_duration_label(act_obj, until_ist)
            await _send_reply_card(
                message,
                _card_mute_user(target_id, target_name, actor_id, actor_name, dur_text, reason),
                egui_key="group_personal_mute_notice",
            )
            return True

        # C) /unmute <-> "Elisha isko unmute karo" (Clears BOTH personal_mute & chup_lock caches!)
        if action == "unmute_user":
            _cancel_revert(chat_id, f"chup:{target_id}")
            if is_group_anon:
                await _chup_lock_remove(chat_id, chat_id)
                await _send_reply_card(
                    message,
                    _card_chup_unmuted(chat_id, target_name, actor_id, actor_name, is_group_anon=True),
                )
                return True

            was_only_chup = await _personal_mute_and_chup_sync_unmute(bot, chat_id, target_id)
            if was_only_chup:
                await _send_reply_card(
                    message,
                    _card_chup_unmuted(target_id, target_name, actor_id, actor_name),
                )
            else:
                await _send_reply_card(
                    message,
                    _card_unmute_user(target_id, target_name, actor_id, actor_name),
                    egui_key="group_personal_unmute_notice",
                )
            return True

        # D) /ban <-> "Elisha ban kardo" (also cleans any stale mute/chup cache for user)
        if action == "ban_user":
            if is_group_anon:
                await _send_reply_card(message, '⚠️ Anonymous group accounts cannot be banned — use /chup lock instead.')
                return True
            await bot.ban_chat_member(
                chat_id=chat_id,
                user_id=target_id,
                until_date=until_ist if until_ist is not None else None,
            )
            await _chup_lock_remove(chat_id, target_id)
            try:
                from app.handlers.personal_mute import _remove_mute
                await _remove_mute(chat_id, target_id)
            except Exception:
                pass
            await _send_reply_card(
                message,
                _card_ban_user(target_id, target_name, actor_name, reason=reason, duration_note=dur_note),
                egui_key="group_ban_success",
            )
            return True

        # E) /unban <-> "Elisha unban kardo"
        if action == "unban_user":
            await bot.unban_chat_member(chat_id=chat_id, user_id=target_id, only_if_banned=True)
            await _send_reply_card(
                message,
                _card_unban_user(target_id, target_name),
                egui_key="group_unban_success",
            )
            return True

        # F) /kick <-> "Elisha kick kardo"
        if action == "kick_user":
            if is_group_anon:
                await _send_reply_card(message, '⚠️ Anonymous group accounts cannot be kicked.')
                return True
            await bot.ban_chat_member(chat_id=chat_id, user_id=target_id)
            await bot.unban_chat_member(chat_id=chat_id, user_id=target_id)
            await _send_reply_card(
                message,
                _card_kick_user(target_id, target_name, reason=reason),
                egui_key="group_kick_success",
            )
            return True

        # G) /warn <-> "Elisha warn karo" (100% synced with warnings.py DB + max-warn punishment!)
        if action == "warn_user":
            if is_group_anon:
                await _send_reply_card(message, '⚠️ Anonymous group accounts cannot be warned.')
                return True
            try:
                cm = await bot.get_chat_member(chat_id=chat_id, user_id=target_id)
                if cm.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
                    await _send_reply_card(message, "👑 Administrators and the group owner cannot be warned.")
                    return True
            except Exception:
                pass

            from app.handlers import warnings as wm

            await wm._ensure_warning_table()
            max_warns, punishment, warn_dur_s = wm._get_group_warn_settings(chat_id)
            current = await wm._get_warning_count(chat_id, target_id)
            if current >= max_warns:
                await _send_reply_card(message, f"⚠️ This user already has {max_warns}/{max_warns} warnings.")
                return True

            new_count = current + 1
            await wm._set_warning_count(chat_id, target_id, new_count)

            status_line = ""
            if new_count >= max_warns:
                status_line = "⚠️ Status: <b>max warnings reached</b>"
                if punishment == "mute":
                    await _personal_mute_sync_apply(
                        bot,
                        chat_id,
                        target_id,
                        actor_id,
                        warn_dur_s if warn_dur_s > 0 else 0,
                        reason=reason or "Max warnings reached",
                    )
                    status_line = (
                        f"🔇 Status: <b>muted ({warn_dur_s}s)</b>"
                        if warn_dur_s > 0
                        else "🔇 Status: <b>personally muted</b>"
                    )
                elif punishment == "kick":
                    try:
                        await bot.ban_chat_member(chat_id=chat_id, user_id=target_id)
                        await bot.unban_chat_member(chat_id=chat_id, user_id=target_id, only_if_banned=True)
                        status_line = "❗ Status: <b>kicked from group</b>"
                    except Exception as exc:
                        status_line = f"⚠️ Kick failed: {html.escape(str(exc)[:60])}"
                elif punishment == "ban":
                    try:
                        await bot.ban_chat_member(chat_id=chat_id, user_id=target_id)
                        status_line = "🚫 Status: <b>banned from group</b>"
                    except Exception as exc:
                        status_line = f"⚠️ Ban failed: {html.escape(str(exc)[:60])}"
                elif punishment == "off":
                    status_line = "ℹ️ Status: <b>punishment OFF (warning only)</b>"

            await _send_reply_card(
                message,
                _card_warn_user(target_id, target_name, new_count, max_warns, reason=reason, status_line=status_line),
            )
            return True

        # H) /unwarn <-> "Elisha unwarn karo"
        if action == "unwarn_user":
            from app.handlers import warnings as wm

            await wm._ensure_warning_table()
            max_warns, _, _ = wm._get_group_warn_settings(chat_id)
            current = await wm._get_warning_count(chat_id, target_id)
            new_count = max(0, current - 1)
            await wm._set_warning_count(chat_id, target_id, new_count)
            await _send_reply_card(message, _card_unwarn_user(target_id, target_name, new_count, max_warns))
            return True

    # 7. MESSAGE ACTIONS
    if action == "delete_message":
        rep = getattr(message, "reply_to_message", None)
        if not rep:
            await _send_reply_card(message, '⚠️ Reply to the message you want to delete.')
            return True
        await bot.delete_message(chat_id=chat_id, message_id=rep.message_id)
        await _send_reply_card(message, '🗑️ Replied message has been <b>deleted</b>.')
        return True

    if action == "pin_message":
        rep = getattr(message, "reply_to_message", None)
        if not rep:
            await _send_reply_card(message, '⚠️ Reply to the message you want to pin.')
            return True
        await bot.pin_chat_message(chat_id=chat_id, message_id=rep.message_id)
        await _send_reply_card(message, '📌 Message has been <b>pinned</b>.')
        return True

    if action == "unpin_message":
        rep = getattr(message, "reply_to_message", None)
        if rep:
            await bot.unpin_chat_message(chat_id=chat_id, message_id=rep.message_id)
        else:
            await bot.unpin_chat_message(chat_id=chat_id)
        await _send_reply_card(message, '📍 Message has been <b>unpinned</b>.')
        return True

    # 8. MEDIA LOCK / UNLOCK
    if action == "media_lock_on":
        await bot.set_chat_permissions(chat_id=chat_id, permissions=_NO_MEDIA_PERMS)
        await _send_reply_card(message, '🔒 <b>Media Lock ON</b> — only plain text is allowed (admins exempt).')
        return True

    if action == "media_lock_off":
        await bot.set_chat_permissions(chat_id=chat_id, permissions=_FULL_PERMS)
        await _send_reply_card(message, "🔓 <b>Media Lock OFF</b> — photos, videos &amp; stickers allowed.")
        return True

    # 9. GROUP AI ON / OFF
    if action in ("group_ai_on", "group_ai_off"):
        en = action == "group_ai_on"
        from app.services.group_ai_settings import set_group_ai_enabled

        await set_group_ai_enabled(chat_id, en)
        await _send_reply_card(message, f"🤖 <b>Group AI {'ON' if en else 'OFF'}</b>.")
        return True

    # 10. LIVE GROUP STATUS (Shows Exempt Topics count too!)
    if action == "group_status":
        from app.services.emergency_mute_service import get_group_emergency_state
        from app.services.total_silence_service import get_total_silence_state
        from app.services.quiet_mode_service import get_group_quiet_mode
        from app.handlers.sticker_silence import get_sticker_silence_state

        em = await get_group_emergency_state(chat_id)
        em_on = bool(em[1]) if isinstance(em, (tuple, list)) and len(em) >= 2 else bool(em)
        exempt_ids = await _get_exempt_topics_safe(chat_id)
        ts_on = bool(await get_total_silence_state(chat_id))
        qm = await get_group_quiet_mode(chat_id)
        stk_on, stk_admins_exempt = await get_sticker_silence_state(chat_id)

        status_card = (
            "📊 <b>LIVE GROUP CONTROL STATUS</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"• <b>Emergency Mute:</b> {'🔴 ON' if em_on else '🟢 OFF'} (<code>{len(exempt_ids)}</code> exempt topics)\n"
            f"• <b>Total Silence:</b> {'🔴 ON' if ts_on else '🟢 OFF'}\n"
            f"• <b>🌙 Night Mode:</b> {'🟢 ON' if qm.get('night_enabled') else '⚪ OFF'} "
            f"(<code>{_fmt_minute_12h(qm.get('night_start_minute', 1380))}</code>–<code>{_fmt_minute_12h(qm.get('night_end_minute', 360))}</code>)\n"
            f"• <b>☀️ Class Mode:</b> {'🟢 ON' if qm.get('day_enabled') else '⚪ OFF'} "
            f"(<code>{_fmt_minute_12h(qm.get('day_start_minute', 540))}</code>–<code>{_fmt_minute_12h(qm.get('day_end_minute', 1020))}</code>)\n"
            f"• <b>🚫 Sticker Silence:</b> {'🔴 ON (' + ('Admins Exempt' if stk_admins_exempt else 'Admins Included') + ')' if stk_on else '🟢 OFF'}"
        )
        await _send_reply_card(message, status_card)
        return True

    return False


# ==============================================================================
# MAIN OWNER MESSAGE INTERCEPTOR
# ==============================================================================
async def handle_owner_ai_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    message = update.effective_message

    if not user or (not _elisha_is_owner(user.id)) or not chat or not message or not message.text:
        return
    if chat.type not in ("group", "supergroup"):
        return
    _low_stk_txt = (message.text or '').lower()
    if 'sticker' in _low_stk_txt or 'stiker' in _low_stk_txt:
        try:
            if await _elisha_sticker_reply_router(context.bot, message, int(chat.id)):
                raise ApplicationHandlerStop
        except ApplicationHandlerStop:
            raise
        except Exception as _stk91_exc:
            logger.warning("sticker_reply_router v91 err: %r", _stk91_exc)
    if not _is_enabled():
        return

    text = message.text.strip()
    if not text or text.startswith("/") or len(text) > 500:
        return

    rep = getattr(message, "reply_to_message", None)
    rep_user = getattr(rep, "from_user", None) if rep else None
    rep_sc = getattr(rep, "sender_chat", None) if rep else None
    bot_id = getattr(context.bot, "id", None)

    bot_username = (getattr(context.bot, "username", None) or "").strip().lower()
    addressed_elisha = bool(_ELISHA_ADDR_RE.search(text)) or (
        bool(bot_username) and f"@{bot_username}" in text.lower()
    )
    replied_to_bot = bool(rep_user and bot_id and rep_user.id == bot_id)
    has_action_hint = bool(_FAST_ACTION_HINT_RE.search(text))
    has_target_reply = bool(
        (rep_user is not None and (not bot_id or rep_user.id != bot_id))
        or (rep_sc is not None and int(rep_sc.id) == int(chat.id))
    )

    # STRICT_ELISHA_NAME_GATE_V1: Owner AI / phrase commands trigger ONLY when Elisha (or @bot_username) is explicitly mentioned.
    if not addressed_elisha:
        return

    now_ist = datetime.now(IST)
    now_ist_str = now_ist.strftime("%A, %d %b %Y, %I:%M %p IST (24h: %H:%M)")
    reply_name = (rep_user.first_name or rep_user.username or "") if rep_user else (chat.title or "")

    parsed = await asyncio.to_thread(
        _sync_parse_intent_groq,
        text,
        has_reply=has_target_reply,
        reply_user_name=reply_name,
        now_ist_str=now_ist_str,
    )
    logger.info("OWNER_AI_CMD chat=%s text=%r parsed=%s", chat.id, text[:80], parsed)
    if not parsed or not parsed.get("is_command"):
        return

    actions = parsed.get("actions")
    if not isinstance(actions, list) or not actions:
        return

    executed_any = False
    for act_obj in actions[:4]:
        if not isinstance(act_obj, dict) or not act_obj.get("action"):
            continue
        try:
            ok = await _execute_action(act_obj, update=update, context=context, now_ist=now_ist)
            if ok:
                executed_any = True
        except TelegramError as exc:
            executed_any = True
            await _send_reply_card(message, f"⚠️ Telegram error ({act_obj.get('action')}): <code>{html.escape(str(exc))}</code>")
        except Exception as exc:
            executed_any = True
            logger.exception("OwnerAI action failed (%s)", act_obj.get("action"))
            await _send_reply_card(message, f"⚠️ Action error ({act_obj.get('action')}): <code>{html.escape(str(exc))}</code>")

    if executed_any:
        raise ApplicationHandlerStop


# ==============================================================================
# OWNER PANEL COMMAND: /ownerai
# ==============================================================================
def _render_panel() -> tuple[str, InlineKeyboardMarkup]:
    en = _is_enabled()
    try:
        from app.services.owner_ai_sync import get_sync_status_lines
        st = get_sync_status_lines()
    except Exception:
        st = {
            "mode_label": "🔄 Sync Bot Router (Auto)",
            "router_chain": "Auto Smart",
            "primary_groq": "openai/gpt-oss-120b",
            "last_provider": "—",
            "last_model": "—",
            "last_latency_ms": 0,
            "last_action": "—",
            "owner_count": 2,
            "mod_notif_sync": True,
        }

    notif_on = bool(st.get("mod_notif_sync", True))
    last_run = (
        f"<code>{html.escape(str(st['last_provider']))} · {html.escape(str(st['last_model']))}</code> "
        f"({int(st['last_latency_ms'])}ms)"
        if st.get("last_provider") not in ("", "—", None)
        else "<i>Ready (no phrase fired since restart)</i>"
    )

    text = (
        "👑 <b>OWNER AI & MODERATION SYNC CONTROLLER (v7)</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Status:</b> {'🟢 ON (Classic + NL Phrase Synced)' if en else '🔴 OFF (Both Engines Paused)'}\n"
        f"• <b>Engine Mode:</b> {html.escape(str(st['mode_label']))}\n"
        f"• <b>Bot Router:</b> <code>{html.escape(str(st['router_chain']))}</code>\n"
        f"• <b>Primary Model:</b> <code>{html.escape(str(st['primary_groq']))}</code> + Gemini/CF Failover\n"
        f"• <b>Mod Sync Alerts:</b> {'🔔 ON (All Owners DM)' if notif_on else '🔕 OFF'}\n"
        f"• <b>Last AI Run:</b> {last_run}\n"
        f"• <b>Last Mod Sync:</b> <code>{html.escape(str(st.get('last_action', '—')))}</code>\n"
        f"• <b>Synced Modules:</b> Group Mute · Night/Class Mode · Total Silence · Sticker/Media Lock · Chup/Mute/Ban\n"
        f"• <b>Owners Synced:</b> <b>{int(st.get('owner_count', 2))}</b> · <code>/Excepexamtopic</code> Protected\n\n"
        "<b>Example Phrase Commands (Say in group):</b>\n"
        "• <code>Elisha group mute karo</code> / <code>group unmute karo</code>\n"
        "• <code>Elisha sabko mute kardo</code> / <code>sabko unmute kardo</code>\n"
        "• <code>Elisha total silence on kardo</code> / <code>off kardo</code>\n"
        "• <code>Elisha night mode on kardo kal morning 7 am tak</code>\n"
        "• <code>Elisha class mode on kardo 3 pm tak</code>\n"
        "• <code>Elisha sabhi sticker delete honi chahiye except admin</code>\n"
        "• Reply + <code>Elisha isko chup karo</code> / <code>mute karo 10 min</code>\n"
        "• Reply + <code>Elisha unmute / ban / unban / kick karo</code>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔴 Turn OFF" if en else "🟢 Turn ON", callback_data="owneraicmd:toggle"),
            InlineKeyboardButton("🔄 Refresh", callback_data="owneraicmd:refresh"),
        ],
        [
            InlineKeyboardButton(f"🧠 {st['mode_label']}", callback_data="owneraicmd:mode"),
        ],
        [
            InlineKeyboardButton(
                "🔔 Mod Alerts: ON" if notif_on else "🔕 Mod Alerts: OFF",
                callback_data="owneraicmd:notif",
            ),
            InlineKeyboardButton("⚡ Live Sync Test", callback_data="owneraicmd:test"),
        ],
    ])
    return text, kb


async def ownerai_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    if not user or (not _elisha_is_owner(user.id)) or not msg:
        return
    txt, kb = _render_panel()
    await msg.reply_text(txt, reply_markup=kb, parse_mode="HTML")


async def ownerai_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or (not _elisha_is_owner(user.id)):
        return

    action = (q.data or "").split(":", 1)[1] if ":" in (q.data or "") else "toggle"

    if action == "toggle":
        new_state = not _is_enabled()
        _set_enabled(new_state)
        await q.answer("🟢 OwnerAI + Phrase Engine ON!" if new_state else "🔴 OwnerAI + Phrase Engine OFF!")
    elif action == "mode":
        try:
            from app.services.owner_ai_sync import cycle_engine_mode, get_engine_mode_meta
            nxt = cycle_engine_mode()
            _, lbl, _ = get_engine_mode_meta(nxt)
            await q.answer(f"Switched: {lbl}")
        except Exception as exc:
            await q.answer(f"Mode error: {str(exc)[:60]}", show_alert=True)
    elif action == "notif":
        try:
            from app.services.owner_ai_sync import toggle_mod_notif_sync
            st_on = toggle_mod_notif_sync()
            await q.answer("🔔 Moderation Sync Alerts ON!" if st_on else "🔕 Moderation Sync Alerts OFF!")
        except Exception as exc:
            await q.answer(f"Error: {str(exc)[:60]}", show_alert=True)
    elif action == "test":
        await q.answer("⚡ Testing active model sync...")
        try:
            from app.services.owner_ai_sync import run_owner_ai_json
            res, _prov, _mdl = await asyncio.to_thread(
                run_owner_ai_json,
                [
                    {"role": "system", "content": 'Return JSON ONLY: {"ok":true}'},
                    {"role": "user", "content": "ping"},
                ],
                max_tokens=40,
                temperature=0.0,
                want_json=True,
            )
            if not res:
                logger.warning("OwnerAI quick test returned empty")
        except Exception as exc:
            logger.warning("OwnerAI quick test failed: %s", exc)
    else:
        await q.answer("🔄 Synced!")

    txt, kb = _render_panel()
    try:
        await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
    except Exception:
        pass
    raise ApplicationHandlerStop


def _pick_free_group(application, preferred: int = -97) -> int:
    existing = getattr(application, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g -= 1
    return g


# ELISHA_STICKER_REPLY_SAFE_FIX_V91
async def _elisha_sticker_reply_router(bot, message, chat_id: int) -> bool:
    import contextlib as _ctx
    import re as _r

    raw_txt = str(getattr(message, "text", None) or getattr(message, "caption", None) or "").strip()
    low = _r.sub(r"\s+", " ", raw_txt.lower()).strip()
    if "sticker" not in low and "stiker" not in low:
        return False

    # Gate on Elisha address (prevents accidental firing on casual chat!)
    bot_uname = (getattr(bot, "username", None) or "").strip().lower()
    addressed = bool(_ELISHA_ADDR_RE.search(raw_txt)) or (bool(bot_uname) and f"@{bot_uname}" in low)
    if not addressed:
        return False

    stk_act, stk_exempt, _ = _classify_sticker_intent(low)
    if stk_act not in ("sticker_delete_on", "sticker_delete_off"):
        return False

    scope = _classify_sticker_scope(low)

    dur_min = None
    m_dur = _r.search(r"\b(\d+)\s*(min|mins|minute|minutes|hr|hrs|hour|hours|ghanta|ghante)\b", low)
    if m_dur:
        val = int(m_dur.group(1))
        dur_min = val * 60 if m_dur.group(2).startswith(("h", "g")) else val
    dur_note = f"{dur_min} min" if (dur_min and dur_min > 0) else ""

    # Strictly use `_get_real_reply_user` (ignores Telegram Forum Topic creation phantom replies!)
    ruid, rname = _get_real_reply_user(message)
    had_real_reply = bool(ruid)
    explicit_group_or_admin = bool(
        _r.search(r"\b(admins?|sabki|sabke|sabhi|all\s+members?|pura\s+group|poora\s+group|whole\s+group|group)\b", low)
    )
    explicit_pronoun = bool(_r.search(r"\b(iski|iska|isko|iske|uske|uska|usko|isse)\b", low))

    # ── A) PER-USER STICKER MUTE / UNMUTE (ONLY on real user reply or explicit pronoun, NEVER on admin/group command!) ──
    if not explicit_group_or_admin and (had_real_reply or explicit_pronoun):
        if not ruid:
            await _send_reply_card(message, "⚠️ Reply to a member's message to mute or unmute their stickers only.")
            return True

        me = await bot.get_me()
        if int(ruid) in (OWNER_ID, int(getattr(me, "id", 0) or 0)) and stk_act == "sticker_delete_on":
            await _send_reply_card(message, "🛡️ Sticker mute cannot be applied to the Owner or ELISHA.")
            return True

        from app.handlers.sticker_silence import set_user_sticker_silence, is_user_sticker_silenced

        actor_id = int(getattr(getattr(message, "from_user", None), "id", 0) or 0)
        tag = f"sticker_user:{int(ruid)}"
        if stk_act == "sticker_delete_on":
            await set_user_sticker_silence(chat_id, int(ruid), enabled=True, actor_id=actor_id)
            _cancel_revert(chat_id, tag)
            if dur_min and dur_min > 0:
                async def _auto_off_u(_uid=int(ruid), _uname=rname):
                    if not is_user_sticker_silenced(chat_id, _uid):
                        return
                    await set_user_sticker_silence(chat_id, _uid, enabled=False)
                    with _ctx.suppress(Exception):
                        await bot.send_message(
                            chat_id=chat_id,
                            text=_card_user_sticker_delete(False, _uid, _uname),
                            parse_mode="HTML",
                        )
                _schedule_revert(chat_id, tag, float(dur_min) * 60.0, _auto_off_u)
            await _send_reply_card(message, _card_user_sticker_delete(True, int(ruid), rname, duration_note=dur_note))
        else:
            _cancel_revert(chat_id, tag)
            await set_user_sticker_silence(chat_id, int(ruid), enabled=False)
            await _send_reply_card(message, _card_user_sticker_delete(False, int(ruid), rname))
        return True

    # ── B) ADMIN-ONLY STICKER DELETE ON / OFF ("ELISHA admin ke sticker delete karo" / "ELISHA admin ke sticker delete off karo") ──
    from app.handlers.sticker_silence import get_sticker_silence_full_state
    cur_en, _cur_ex, _cur_ao = await get_sticker_silence_full_state(chat_id)
    cur_tid = getattr(message, "message_thread_id", None)

    if scope == "admins_only":
        if stk_act == "sticker_delete_on":
            _cancel_revert(chat_id, "sticker_delete_admin")
            if cur_en:
                # Group-wide member silence is already ON -> also include admins!
                await _sync_sticker_delete_state(
                    bot, chat_id, enabled=True, admins_exempt=False, admins_only=False, thread_id=cur_tid
                )
                card_txt = _card_sticker_delete(True, admins_exempt=False, duration_note=dur_note)
            else:
                # Group-wide member silence is OFF -> delete ONLY admins' stickers!
                await _sync_sticker_delete_state(
                    bot, chat_id, enabled=False, admins_exempt=False, admins_only=True, thread_id=cur_tid
                )
                card_txt = _card_sticker_delete(False, admins_exempt=False, admins_only=True, duration_note=dur_note)

            if dur_min and dur_min > 0:
                async def _auto_off_adm():
                    en_now, _ex_now, ao_now = await get_sticker_silence_full_state(chat_id)
                    if not ao_now and _ex_now:
                        return
                    await _sync_sticker_delete_state(
                        bot, chat_id, enabled=en_now, admins_exempt=True, admins_only=False, thread_id=cur_tid
                    )
                    with _ctx.suppress(Exception):
                        await bot.send_message(
                            chat_id=chat_id,
                            text=_card_sticker_delete(en_now, admins_exempt=True, admin_off_note=True),
                            parse_mode="HTML",
                        )
                _schedule_revert(chat_id, "sticker_delete_admin", float(dur_min) * 60.0, _auto_off_adm)

            await _send_group_announcement(bot, message, chat_id, card_txt)
            return True

        # Admin sticker delete OFF -> stop deleting admins' stickers (keep member silence untouched if it was ON!)
        _cancel_revert(chat_id, "sticker_delete_admin")
        await _sync_sticker_delete_state(
            bot, chat_id, enabled=cur_en, admins_exempt=True, admins_only=False, thread_id=cur_tid
        )
        await _send_group_announcement(
            bot,
            message,
            chat_id,
            _card_sticker_delete(cur_en, admins_exempt=True, admin_off_note=True),
        )
        return True

    # ── C) GROUP-WIDE STICKER SILENCE ON / OFF (Non-Admins OR All Including Admins) ──
    if stk_act == "sticker_delete_on":
        _cancel_revert(chat_id, "sticker_delete")
        await _sync_sticker_delete_state(
            bot, chat_id, enabled=True, admins_exempt=stk_exempt, admins_only=False, thread_id=cur_tid
        )
        if dur_min and dur_min > 0:
            async def _auto_off_grp():
                en_now, _ex_now, _ao_now = await get_sticker_silence_full_state(chat_id)
                if not en_now:
                    return
                await _sync_sticker_delete_state(
                    bot, chat_id, enabled=False, admins_exempt=True, admins_only=False, thread_id=cur_tid
                )
                with _ctx.suppress(Exception):
                    await bot.send_message(chat_id=chat_id, text=_card_sticker_delete(False), parse_mode="HTML")
            _schedule_revert(chat_id, "sticker_delete", float(dur_min) * 60.0, _auto_off_grp)

        await _send_group_announcement(
            bot,
            message,
            chat_id,
            _card_sticker_delete(True, admins_exempt=stk_exempt, emoji_also=False, duration_note=dur_note),
        )
    else:
        _cancel_revert(chat_id, "sticker_delete")
        _cancel_revert(chat_id, "sticker_delete_admin")
        await _sync_sticker_delete_state(
            bot, chat_id, enabled=False, admins_exempt=True, admins_only=False, thread_id=cur_tid
        )
        await _send_group_announcement(bot, message, chat_id, _card_sticker_delete(False))
    return True

def register_owner_ai_command_handlers(application) -> None:
    msg_group = _pick_free_group(application, preferred=-97)
    cmd_group = _pick_free_group(application, preferred=-59)
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & filters.TEXT & ~filters.COMMAND,
            handle_owner_ai_command,
        ),
        group=msg_group,
    )
    application.add_handler(CommandHandler("ownerai", ownerai_command), group=cmd_group)
    application.add_handler(CallbackQueryHandler(ownerai_callback, pattern=r"^owneraicmd:"), group=cmd_group)
    print(f"✅ Owner AI Command Controller v5.4 (Standalone Sticker Silence · /stickermute Untouched) registered: msg={msg_group}, cmd={cmd_group}", flush=True)


# ELISHA_ENGLISH_STICKER_REPLY_FIX_V20_6
