from __future__ import annotations

import html
import logging
import re
from datetime import datetime, time as dtime, timedelta, timezone
from typing import Any

from telegram import Update
from telegram.constants import ChatMemberStatus, ChatType, ParseMode
from telegram.ext import Application, ApplicationHandlerStop, ContextTypes, MessageHandler, filters

from app.config.owners import is_owner_user
from app.services.owner_mod_sync import (
    get_global_bool,
    get_group_notify_prefs,
    init_sync_db,
    is_duplicate_ai_guard_enabled,
    set_group_notify_pref,
    set_synced_guard,
)

logger = logging.getLogger("elisha.owner_phrase_engine")
IST = timezone(timedelta(hours=5, minutes=30))

# Matches leading "elisha", "@elisha_m_ai", "elisha ji", "hey elisha", etc.
_WAKE_RE = re.compile(
    r"^\s*(?:(?:hey|oi|oye|sun|suno)\s+)?(?:@?elisha(?:_m_ai)?)(?:\s+(?:ji|beta|pls|please))?\s*[,:!-]*\s*(.+?)\s*$",
    re.IGNORECASE,
)

# Phrases that belong to moderation/owner controls — used by group_ai.py to NEVER double-reply
MOD_PHRASE_BLOCK_RE = re.compile(
    r"^\s*(?:(?:hey|oi|oye|sun|suno)\s+)?@?elisha(?:_m_ai)?(?:\s+ji)?\s*[,:!-]*\s*"
    r"(?:group\s+(?:ko\s+)?(?:mute|unmute|band|kholo|open|silence|status)|"
    r"(?:mute|unmute)\s+(?:whole\s+group|group|all)|"
    r"(?:whole\s+group|poora\s+group|pura\s+group|sab)\s+(?:mute|unmute|band|kholo|open)|"
    r"(?:ban|unban|kick|mute|unmute|warn|chup|bol)\b|"
    r"(?:day|class|night)\s*mode\b|"
    r"(?:total\s+silence|silence\s+mode|quiet\s+mode|emergency\s+mute)\b|"
    r"(?:notification|notifications|notify|announcement|announcements)\s+(?:on|off|band|chalu|start|stop)\b|"
    r"(?:group\s+)?ai\s+(?:on|off|band|chalu|start|stop)\b|"
    r"(?:mod\s+)?status\b)",
    re.IGNORECASE,
)


def is_elisha_moderation_or_owner_phrase(text: str) -> bool:
    return bool(MOD_PHRASE_BLOCK_RE.match((text or "").strip()))


def _parse_hhmm(s: str) -> int | None:
    m = re.match(r"^\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*$", s, flags=re.IGNORECASE)
    if not m:
        return None
    h = int(m.group(1))
    mn = int(m.group(2) or 0)
    ap = (m.group(3) or "").lower()
    if mn < 0 or mn > 59:
        return None
    if ap:
        if h < 1 or h > 12:
            return None
        if ap == "pm" and h != 12:
            h += 12
        elif ap == "am" and h == 12:
            h = 0
    else:
        if h < 0 or h > 23:
            return None
    return h * 60 + mn


def _fmt_minute(m: int | None) -> str:
    val = int(m or 0) % 1440
    h, mn = divmod(val, 60)
    ap = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12}:{mn:02d} {ap}"


def _parse_mute_until(body: str) -> datetime | None:
    # 1. "till 10:30 PM" / "tak 10 pm"
    m = re.search(r"\b(?:till|until|tak)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", body, flags=re.IGNORECASE)
    if m:
        h = int(m.group(1))
        mn = int(m.group(2) or 0)
        ap = m.group(3).upper()
        if 1 <= h <= 12 and 0 <= mn <= 59:
            if ap == "PM" and h != 12:
                h += 12
            elif ap == "AM" and h == 12:
                h = 0
            now = datetime.now(IST)
            target = datetime.combine(now.date(), dtime(h, mn), tzinfo=IST)
            if target <= now:
                target += timedelta(days=1)
            return target.astimezone(timezone.utc).replace(tzinfo=None)

    # 2. Duration: "30m" / "2h" / "15 min" / "1 hour"
    d = re.search(r"\b(\d{1,3})\s*(m|min|mins|minute|minutes|h|hr|hrs|hour|hours)\b", body, flags=re.IGNORECASE)
    if d:
        qty = int(d.group(1))
        unit = d.group(2).lower()
        delta = timedelta(hours=qty) if unit.startswith("h") else timedelta(minutes=qty)
        if 1 <= delta.total_seconds() <= 7 * 86400:
            return (datetime.now(timezone.utc) + delta).replace(tzinfo=None)

    return None


def parse_owner_phrase(text: str, *, is_reply: bool = False) -> dict[str, Any] | None:
    """
    Parse natural English & Hinglish Owner Phrase Commands.
    Returns dict(action=..., state=..., ...) or None if normal chat / personal reply moderation.
    """
    m = _WAKE_RE.match((text or "").strip())
    if not m:
        return None

    raw_body = m.group(1).strip()
    # Normalize trailing filler & punctuation
    clean = re.sub(r"[.!?,~]+$", "", raw_body).strip()
    low = re.sub(r"\s+", " ", clean.lower())

    on_words = r"(?:on|karo|kar\s+do|kardo|chalu|chalu\s+karo|start|enable|laga\s+do|lagao|laga)"
    off_words = r"(?:off|band|band\s+karo|band\s+kardo|stop|disable|hatao|hata\s+do|khatam\s+karo)"

    # 1. DAY / CLASS MODE TIME WINDOW
    tm = re.match(
        r"^(?:day\s*mode|class\s*mode|daymode|classmode)\s+(?:time|timing|window)\s+(.+?)\s*(?:-|–|to|se)\s*(.+)$",
        low,
    )
    if tm:
        s_min = _parse_hhmm(tm.group(1))
        e_min = _parse_hhmm(tm.group(2))
        if s_min is not None and e_min is not None:
            return {"action": "day_time", "start": s_min, "end": e_min}

    # 2. NIGHT MODE TIME WINDOW
    nm = re.match(
        r"^(?:night\s*mode|nightmode)\s+(?:time|timing|window)\s+(.+?)\s*(?:-|–|to|se)\s*(.+)$",
        low,
    )
    if nm:
        s_min = _parse_hhmm(nm.group(1))
        e_min = _parse_hhmm(nm.group(2))
        if s_min is not None and e_min is not None:
            return {"action": "night_time", "start": s_min, "end": e_min}

    # 3. DAY / CLASS MODE ON / OFF
    if re.match(rf"^(?:day\s*mode|class\s*mode|daymode|classmode)\s+{on_words}(?:\s+(?:karo|kar\s+do|kardo|please|pls|abhi|now))?$", low):
        return {"action": "guard", "kind": "cm", "state": True}
    if re.match(rf"^(?:day\s*mode|class\s*mode|daymode|classmode)\s+{off_words}(?:\s+(?:karo|kar\s+do|kardo|please|pls|abhi|now))?$", low):
        return {"action": "guard", "kind": "cm", "state": False}

    # 4. NIGHT MODE ON / OFF
    if re.match(rf"^(?:night\s*mode|nightmode)\s+{on_words}(?:\s+(?:karo|kar\s+do|kardo|please|pls|abhi|now))?$", low):
        return {"action": "guard", "kind": "nm", "state": True}
    if re.match(rf"^(?:night\s*mode|nightmode)\s+{off_words}(?:\s+(?:karo|kar\s+do|kardo|please|pls|abhi|now))?$", low):
        return {"action": "guard", "kind": "nm", "state": False}

    # 5. TOTAL SILENCE ON / OFF
    if re.match(
        rf"^(?:mute\s+all|total\s+silence(?:\s+{on_words})?|silence\s+mode\s+{on_words}|sab\s+band\s*(?:karo|kar\s+do|kardo)?|full\s+silence(?:\s+{on_words})?)(?:\s+(?:karo|kar\s+do|kardo|please|pls|abhi|now))?$",
        low,
    ):
        return {"action": "guard", "kind": "ts", "state": True}
    if re.match(
        rf"^(?:unmute\s+all|total\s+silence\s+{off_words}|silence\s+mode\s+{off_words}|full\s+silence\s+{off_words}|silence\s+{off_words})(?:\s+(?:karo|kar\s+do|kardo|please|pls|abhi|now))?$",
        low,
    ):
        return {"action": "guard", "kind": "ts", "state": False}

    # 6. NOTIFICATION MESSAGES ON / OFF (Group-level synced with DM console)
    if re.match(
        rf"^(?:group\s+)?(?:notification|notifications|notify|notify\s+message|notification\s+message|announcement|announcements)\s+{on_words}(?:\s+(?:karo|kar\s+do|kardo|please|pls))?$",
        low,
    ):
        return {"action": "notify", "state": True}
    if re.match(
        rf"^(?:group\s+)?(?:notification|notifications|notify|notify\s+message|notification\s+message|announcement|announcements)\s+{off_words}(?:\s+(?:karo|kar\s+do|kardo|please|pls))?$",
        low,
    ):
        return {"action": "notify", "state": False}

    # 7. GROUP AI ON / OFF
    if re.match(rf"^(?:group\s+)?ai\s+{on_words}(?:\s+(?:karo|kar\s+do|kardo|please|pls))?$", low):
        return {"action": "group_ai", "state": True}
    if re.match(rf"^(?:group\s+)?ai\s+{off_words}(?:\s+(?:karo|kar\s+do|kardo|please|pls))?$", low):
        return {"action": "group_ai", "state": False}

    # 8. GROUP STATUS
    if re.match(r"^(?:group\s+|mod\s+|sync\s+)?status(?:\s+batao|\s+dikhao|\s+check)?$", low):
        return {"action": "status"}

    # 9. WHOLE-GROUP MUTE / UNMUTE (Natural Hinglish + English)
    # Note: If replying to someone with just "mute"/"unmute" without "group", leave for personal_mute.py!
    group_unmute_patterns = (
        r"^unmute\s+(?:whole\s+)?group\b",
        r"^(?:whole\s+|poora\s+|pura\s+)?group\s+(?:ko\s+)?(?:unmute|kholo|khol\s+do|open)\b",
        r"^(?:quiet\s+mode|emergency\s+mute)\s+(?:off|band|stop|disable|hatao|khatam)\b",
    )
    for pat in group_unmute_patterns:
        if re.match(pat, low):
            return {"action": "guard", "kind": "em", "state": False}

    group_mute_patterns = (
        r"^mute\s+(?:whole\s+)?group\b",
        r"^(?:whole\s+|poora\s+|pura\s+)?group\s+(?:ko\s+)?(?:mute|band|lock)\b",
        r"^(?:quiet\s+mode|emergency\s+mute)\s+(?:on|karo|chalu|start|enable|laga)\b",
    )
    for pat in group_mute_patterns:
        if re.match(pat, low):
            return {"action": "guard", "kind": "em", "state": True, "mute_until": _parse_mute_until(low)}

    # Non-reply shorthand: "Elisha mute karo" / "Elisha unmute karo" (only when NOT replying to a user)
    if not is_reply:
        if re.match(r"^mute\s+(?:karo|kar\s+do|kardo)(?:\s+(?:till|until|tak|\d+).*)?$", low):
            return {"action": "guard", "kind": "em", "state": True, "mute_until": _parse_mute_until(low)}
        if re.match(r"^unmute\s+(?:karo|kar\s+do|kardo)$", low):
            return {"action": "guard", "kind": "em", "state": False}

    return None


async def _is_authorized_for_phrase(bot: Any, chat_id: int, user: Any, sender_chat: Any, action_kind: str) -> bool:
    if user is not None and is_owner_user(user.id):
        return True
    # Anonymous group admin posting as the group itself
    if sender_chat is not None and int(sender_chat.id) == int(chat_id):
        return action_kind != "ts"
    if user is None:
        return False
    try:
        member = await bot.get_chat_member(chat_id=chat_id, user_id=user.id)
        if action_kind == "ts":
            return member.status == ChatMemberStatus.CREATOR
        return member.status in (ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR)
    except Exception:
        return False


async def _react_ok_quietly(bot: Any, chat_id: int, message_id: int) -> None:
    try:
        await bot.set_message_reaction(chat_id=chat_id, message_id=message_id, reaction="✅")
    except Exception:
        pass


async def handle_owner_phrase_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not msg.text or msg.text.startswith("/"):
        return

    parsed = parse_owner_phrase(msg.text, is_reply=bool(msg.reply_to_message))
    if not parsed:
        return

    action = parsed["action"]
    kind = parsed.get("kind", "")

    # Authorization check
    if not await _is_authorized_for_phrase(context.bot, chat.id, user, msg.sender_chat, kind):
        # Stop propagation so Group AI does not reply sarcastically to unauthorized phrase attempts
        raise ApplicationHandlerStop()

    owner_uid = int(user.id) if user else 0
    thread_id = getattr(msg, "message_thread_id", None) if getattr(msg, "is_topic_message", False) else None

    try:
        if action == "guard":
            desired = bool(parsed["state"])
            res = await set_synced_guard(
                kind,
                chat.id,
                context.bot,
                desired_state=desired,
                owner_id=owner_uid,
                actor_user=user,
                thread_id=thread_id,
                mute_until=parsed.get("mute_until"),
            )
            if res.get("already") and kind == "em" and not desired:
                await msg.reply_text(
                    "☆ ✻ ⋆⁺\n"
                    "🔊🌸 the group is already open~ 🌸🔊\n\n"
                    "💌 Emergency Mute is already OFF right now, hehe!\n\n"
                    "☆ ✻ ⋆⁺"
                )
            elif not res.get("notified"):
                # Notification is OFF (or already in state): subtle checkmark, zero group spam
                await _react_ok_quietly(context.bot, chat.id, msg.message_id)

        elif action == "notify":
            desired = bool(parsed["state"])
            set_group_notify_pref(chat.id, "master_notify", desired)
            await msg.reply_text(
                f"🔔 <b>Group Moderation Notifications:</b> {'🟢 ON' if desired else '🔕 OFF (Silent Mode)'}",
                parse_mode=ParseMode.HTML,
            )

        elif action == "group_ai":
            desired = bool(parsed["state"])
            from app.services.group_ai_settings import set_group_ai_enabled
            set_group_ai_enabled(chat.id, desired)
            await msg.reply_text(
                f"🧠 <b>Group AI:</b> {'🟢 ON' if desired else '🔴 OFF'}",
                parse_mode=ParseMode.HTML,
            )

        elif action in ("day_time", "night_time"):
            s_min, e_min = int(parsed["start"]), int(parsed["end"])
            from app.services.quiet_mode_service import update_group_quiet_mode, refresh_quiet_mode_cache
            if action == "night_time":
                await update_group_quiet_mode(chat.id, night_start_minute=s_min, night_end_minute=e_min)
                label = "🌙 Night Mode"
            else:
                await update_group_quiet_mode(chat.id, day_start_minute=s_min, day_end_minute=e_min)
                label = "☀️ Class/Day Mode"
            await refresh_quiet_mode_cache()
            try:
                from app.handlers.nightmode import refresh_quiet_mode_runtime_cache
                await refresh_quiet_mode_runtime_cache(context.bot)
            except Exception:
                pass
            await msg.reply_text(
                f"⏰ <b>{label} Window Updated:</b> <code>{_fmt_minute(s_min)} – {_fmt_minute(e_min)} IST</code>",
                parse_mode=ParseMode.HTML,
            )

        elif action == "status":
            from app.services.total_silence_service import get_total_silence_state
            from app.services.emergency_mute_service import get_group_emergency_state
            from app.services.quiet_mode_service import get_group_quiet_mode
            from app.services.group_ai_settings import get_group_ai_modes

            ts_on = bool(await get_total_silence_state(chat.id))
            _h, em_on, em_adm = await get_group_emergency_state(chat.id)
            qcfg = await get_group_quiet_mode(chat.id)
            ai_on = bool(get_group_ai_modes(chat.id).get("text"))
            np = get_group_notify_prefs(chat.id)
            eff_n = get_global_bool("global_notify_enabled") and np["master_notify"]

            status_txt = (
                f"📊 <b>ELISHA SYNCED GROUP STATUS</b>\n"
                f"👥 {html.escape(chat.title or str(chat.id))}\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"• 🚨 <b>Group / Emergency Mute:</b> {'🔴 ON' if em_on else '⚪ OFF'}\n"
                f"• 🤐 <b>Total Silence:</b> {'🔴 ON' if ts_on else '⚪ OFF'}\n"
                f"• ☀️ <b>Day (Class) Mode:</b> {'🟢 ON' if qcfg.get('day_enabled') else '⚪ OFF'} "
                f"(<code>{_fmt_minute(qcfg.get('day_start_minute'))} – {_fmt_minute(qcfg.get('day_end_minute'))}</code>)\n"
                f"• 🌙 <b>Night Mode:</b> {'🟢 ON' if qcfg.get('night_enabled') else '⚪ OFF'} "
                f"(<code>{_fmt_minute(qcfg.get('night_start_minute'))} – {_fmt_minute(qcfg.get('night_end_minute'))}</code>)\n"
                f"• 🔔 <b>Notification Msgs:</b> {'🟢 ON' if eff_n else '🔕 OFF (Silent)'}\n"
                f"• 🧠 <b>Group AI:</b> {'🟢 ON' if ai_on else '🔴 OFF'} · "
                f"<b>Dup-Shield:</b> {'🟢 ON' if is_duplicate_ai_guard_enabled() else '🔴 OFF'}"
            )
            await msg.reply_text(status_txt, parse_mode=ParseMode.HTML)

    except Exception:
        logger.exception("Owner Phrase execution failed chat=%s action=%s", chat.id, action)

    # CRITICAL: Stop propagation so group_ai_message (-93) & legacy group=0 handler NEVER double-reply!
    raise ApplicationHandlerStop()


def register_owner_phrase_engine(application: Application) -> None:
    init_sync_db()
    # Runs at group=-96 -> strictly BEFORE group_ai_message (-93) and legacy group_access (0)
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & filters.TEXT & ~filters.COMMAND,
            handle_owner_phrase_command,
        ),
        group=-96,
    )
    logger.info("ELISHA Owner Phrase Engine (group=-96, zero-duplicate) registered.")
