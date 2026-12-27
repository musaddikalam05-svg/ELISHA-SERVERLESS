from __future__ import annotations

import asyncio
import html
import logging
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType, ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.config.owners import is_owner_user
from app.services.owner_mod_sync import (
    QUIZ_DB_PATH,
    get_duplicate_ai_cooldown,
    get_global_bool,
    get_group_notify_prefs,
    get_recent_audit_logs,
    init_sync_db,
    is_duplicate_ai_guard_enabled,
    set_global_flag,
    set_group_notify_pref,
    toggle_synced_guard,
)

logger = logging.getLogger("elisha.owner_phase_console")
IST = timezone(timedelta(hours=5, minutes=30))
PAGE_SIZE = 7

_OPH_INPUT_STATE: dict[int, dict[str, Any]] = {}


def _is_owner_private(update: Update) -> bool:
    u = update.effective_user
    c = update.effective_chat
    return bool(u and c and c.type == ChatType.PRIVATE and is_owner_user(u.id))


def _fmt_minute(m: int | None) -> str:
    val = int(m or 0) % 1440
    h, mn = divmod(val, 60)
    ap = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12}:{mn:02d} {ap}"


def _parse_hhmm(s: str) -> int | None:
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*(am|pm)?\s*$", s, flags=re.IGNORECASE)
    if not m:
        return None
    h = int(m.group(1))
    mn = int(m.group(2))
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


def _list_groups_sync(page: int = 0) -> tuple[list[dict[str, Any]], int]:
    if not QUIZ_DB_PATH.exists():
        return [], 0
    with sqlite3.connect(str(QUIZ_DB_PATH), timeout=8.0) as con:
        con.row_factory = sqlite3.Row
        total = con.execute("SELECT COUNT(*) FROM groups").fetchone()[0]
        rows = con.execute(
            """
            SELECT id, title, is_approved, is_bot_admin, is_muted
            FROM groups
            ORDER BY is_approved DESC, is_bot_admin DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            (PAGE_SIZE, max(0, page) * PAGE_SIZE),
        ).fetchall()
    return [dict(r) for r in rows], int(total or 0)


async def _fetch_group_full_state(chat_id: int) -> dict[str, Any]:
    title = f"Group {chat_id}"
    is_muted = False
    is_approved = False
    if QUIZ_DB_PATH.exists():
        try:
            with sqlite3.connect(str(QUIZ_DB_PATH), timeout=5.0) as con:
                row = con.execute(
                    "SELECT title, is_muted, is_approved FROM groups WHERE id=?",
                    (int(chat_id),),
                ).fetchone()
                if row:
                    title = str(row[0] or title)
                    is_muted = bool(row[1])
                    is_approved = bool(row[2])
        except Exception:
            pass

    ts_on = False
    try:
        from app.services.total_silence_service import get_total_silence_state
        ts_on = bool(await get_total_silence_state(chat_id))
    except Exception:
        pass

    em_on, em_adm = False, True
    try:
        from app.services.emergency_mute_service import get_group_emergency_state
        _h, em_on, em_adm = await get_group_emergency_state(chat_id)
    except Exception:
        pass

    qcfg: dict[str, Any] = {
        "day_enabled": False,
        "day_start_minute": 540,
        "day_end_minute": 1020,
        "day_admins_exempt": True,
        "night_enabled": False,
        "night_start_minute": 1380,
        "night_end_minute": 360,
        "night_admins_exempt": True,
    }
    try:
        from app.services.quiet_mode_service import get_group_quiet_mode
        qcfg = await get_group_quiet_mode(chat_id)
    except Exception:
        pass

    ai_modes: dict[str, Any] = {}
    try:
        from app.services.group_ai_settings import get_group_ai_modes
        ai_modes = get_group_ai_modes(chat_id)
    except Exception:
        pass

    prefs = get_group_notify_prefs(chat_id)
    return {
        "chat_id": chat_id,
        "title": title,
        "is_muted": is_muted,
        "is_approved": is_approved,
        "total_silence": ts_on,
        "emergency_mute": bool(em_on),
        "emergency_admins_exempt": bool(em_adm),
        "day_enabled": bool(qcfg.get("day_enabled")),
        "day_start": int(qcfg.get("day_start_minute", 540)),
        "day_end": int(qcfg.get("day_end_minute", 1020)),
        "day_admins_exempt": bool(qcfg.get("day_admins_exempt", True)),
        "night_enabled": bool(qcfg.get("night_enabled")),
        "night_start": int(qcfg.get("night_start_minute", 1380)),
        "night_end": int(qcfg.get("night_end_minute", 360)),
        "night_admins_exempt": bool(qcfg.get("night_admins_exempt", True)),
        "ai_modes": ai_modes,
        "notify": prefs,
    }


async def _render_home(notice: str = "") -> tuple[str, InlineKeyboardMarkup]:
    init_sync_db()
    _, total_g = await asyncio.to_thread(_list_groups_sync, 0)
    g_notif = get_global_bool("global_notify_enabled")
    dup_guard = is_duplicate_ai_guard_enabled()
    sync_wm = get_global_bool("sync_whole_mute_with_emergency")
    auto_del = get_global_bool("auto_delete_prev_quiet_banner")
    now_s = datetime.now(IST).strftime("%d %b · %I:%M %p IST")

    note_block = f"\n✅ <i>{html.escape(notice)}</i>\n" if notice else ""
    text = (
        f"👑 <b>ELISHA OWNER PHRASE &amp; DM SYNC V3</b>\n"
        f"🕒 <code>{now_s}</code> · Groups: <b>{total_g}</b>\n"
        f"{note_block}"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🔔 <b>Group Notification Msgs:</b> {'🟢 ON' if g_notif else '🔴 OFF (Silent Mode)'}\n"
        f"🛡 <b>Duplicate AI Reply Shield:</b> {'🟢 ON (Blocked)' if dup_guard else '🔴 OFF'}\n"
        f"🔗 <b>Whole-Mute ↔ Emergency Sync:</b> {'🟢 ON' if sync_wm else '⚪ OFF'}\n"
        f"🧹 <b>Auto-Clean Old Quiet Banner:</b> {'🟢 ON' if auto_del else '⚪ OFF'}\n\n"
        f"<i>Group me bolo:</i> <code>Elisha group mute karo</code>, <code>Elisha day mode on karo</code>, "
        f"<code>Elisha night mode off</code>, <code>Elisha notification off</code> — sab DM se 100% synced hai!"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("👥 Select Group", callback_data="oph:groups:0"),
                InlineKeyboardButton("🔔 Global Switches", callback_data="oph:global"),
            ],
            [
                InlineKeyboardButton("🗣️ Phrase Cheat Sheet", callback_data="oph:phrases"),
                InlineKeyboardButton("📜 Audit Log", callback_data="oph:audit"),
            ],
            [
                InlineKeyboardButton("🔄 Sync All Caches", callback_data="oph:refresh_caches"),
                InlineKeyboardButton("✉️ Open /Dmsent", callback_data="oph:open_dmsent"),
            ],
            [
                InlineKeyboardButton("📊 Open /dashboard", callback_data="oph:open_dash"),
                InlineKeyboardButton("🔁 Refresh", callback_data="oph:home"),
            ],
        ]
    )
    return text, kb


def _render_phrases_help() -> tuple[str, InlineKeyboardMarkup]:
    text = (
        "🗣️ <b>ELISHA OWNER PHRASE COMMANDS (GROUP)</b>\n"
        "<i>Zero Duplicate AI Reply · Exact Moderation Messages · Synced with DM</i>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🔇 <b>Group Mute / Unmute:</b>\n"
        "• <code>Elisha group mute karo</code> (ya <code>till 10:30 PM</code> / <code>30m</code>)\n"
        "• <code>Elisha group unmute karo</code> / <code>Elisha group kholo</code>\n\n"
        "🤐 <b>Total Silence:</b>\n"
        "• <code>Elisha total silence on karo</code> / <code>Elisha mute all</code>\n"
        "• <code>Elisha total silence off karo</code> / <code>Elisha unmute all</code>\n\n"
        "☀️ <b>Day (Class) Mode:</b>\n"
        "• <code>Elisha day mode on karo</code> / <code>Elisha day mode off karo</code>\n"
        "• <code>Elisha day mode time 9:00 AM - 5:00 PM</code>\n\n"
        "🌙 <b>Night Mode:</b>\n"
        "• <code>Elisha night mode on karo</code> / <code>Elisha night mode off karo</code>\n"
        "• <code>Elisha night mode time 11:00 PM - 6:00 AM</code>\n\n"
        "🔔 <b>Notification &amp; AI:</b>\n"
        "• <code>Elisha notification on</code> / <code>Elisha notification off</code>\n"
        "• <code>Elisha group ai on</code> / <code>Elisha group ai off</code>\n"
        "• <code>Elisha status</code>"
    )
    return text, InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Home", callback_data="oph:home")]])


async def _render_global_panel(notice: str = "") -> tuple[str, InlineKeyboardMarkup]:
    g_notif = get_global_bool("global_notify_enabled")
    dup_guard = is_duplicate_ai_guard_enabled()
    cd = int(get_duplicate_ai_cooldown())
    sync_wm = get_global_bool("sync_whole_mute_with_emergency")
    auto_del = get_global_bool("auto_delete_prev_quiet_banner")

    note_block = f"\n✅ <i>{html.escape(notice)}</i>\n" if notice else ""
    text = (
        f"⚙️ <b>GLOBAL MASTER SWITCHES</b>\n"
        f"{note_block}"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• 🔔 <b>Master Group Notifications:</b> {'🟢 ON' if g_notif else '🔴 OFF (All Actions Silent)'}\n"
        f"• 🛡 <b>Duplicate AI Reply Shield:</b> {'🟢 ON' if dup_guard else '🔴 OFF'} (Cooldown: <code>{cd}s</code>)\n"
        f"• 🔗 <b>Whole-Mute ↔ Emergency Sync:</b> {'🟢 ON' if sync_wm else '🔴 OFF'}\n"
        f"• 🧹 <b>Auto-Delete Old Day/Night Banner:</b> {'🟢 ON' if auto_del else '🔴 OFF'}"
    )
    kb = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(f"🔔 Master Notifications: {'🟢 ON' if g_notif else '🔴 OFF'}", callback_data="oph:gtog:global_notify_enabled")],
            [InlineKeyboardButton(f"🛡 Duplicate AI Shield: {'🟢 ON' if dup_guard else '🔴 OFF'}", callback_data="oph:gtog:duplicate_ai_guard")],
            [InlineKeyboardButton(f"🔗 Whole-Mute Sync: {'🟢 ON' if sync_wm else '🔴 OFF'}", callback_data="oph:gtog:sync_whole_mute_with_emergency")],
            [InlineKeyboardButton(f"🧹 Clean Old Banner: {'🟢 ON' if auto_del else '🔴 OFF'}", callback_data="oph:gtog:auto_delete_prev_quiet_banner")],
            [InlineKeyboardButton("⬅️ Back to Home", callback_data="oph:home")],
        ]
    )
    return text, kb


async def _render_groups_list(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    groups, total = await asyncio.to_thread(_list_groups_sync, page)
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    text = (
        f"👥 <b>SELECT GROUP</b> (Page {page + 1}/{total_pages})\n"
        f"Total registered groups: <b>{total}</b>"
    )
    rows: list[list[InlineKeyboardButton]] = []
    for g in groups:
        gid = int(g["id"])
        title = (g.get("title") or f"Group {gid}").strip()[:36]
        badge = "🔇" if g.get("is_muted") else ("✅" if g.get("is_approved") else "⚪")
        rows.append([InlineKeyboardButton(f"{badge} {title}", callback_data=f"oph:grp:{gid}:{page}")])

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀️ Prev", callback_data=f"oph:groups:{page - 1}"))
    if (page + 1) < total_pages:
        nav.append(InlineKeyboardButton("Next ▶️", callback_data=f"oph:groups:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton("🏠 Home", callback_data="oph:home")])
    return text, InlineKeyboardMarkup(rows)


async def _render_group_cockpit(chat_id: int, page: int = 0, notice: str = "") -> tuple[str, InlineKeyboardMarkup]:
    st = await _fetch_group_full_state(chat_id)
    title = html.escape(st["title"])
    np = st["notify"]
    g_notif = get_global_bool("global_notify_enabled")
    eff_notif = g_notif and np["master_notify"]
    ai_on = bool(st["ai_modes"].get("text"))

    note_block = f"\n✅ <i>{html.escape(notice)}</i>\n" if notice else ""
    text = (
        f"🎛 <b>GROUP SYNC CONTROL</b>\n"
        f"👥 <b>{title}</b> (<code>{chat_id}</code>)\n"
        f"{note_block}"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• 🔔 <b>Group Notifications:</b> {'🟢 ON' if eff_notif else '🔕 OFF (Silent)'}\n"
        f"• 🤐 <b>Total Silence:</b> {'🔴 ON' if st['total_silence'] else '⚪ OFF'}\n"
        f"• 🚨 <b>Group / Emergency Mute:</b> {'🔴 ON' if st['emergency_mute'] else '⚪ OFF'} "
        f"(Admins Exempt: {'✅' if st['emergency_admins_exempt'] else '❌'})\n"
        f"• ☀️ <b>Day (Class) Mode:</b> {'🟢 ON' if st['day_enabled'] else '⚪ OFF'} · "
        f"<code>{_fmt_minute(st['day_start'])} – {_fmt_minute(st['day_end'])}</code>\n"
        f"• 🌙 <b>Night Mode:</b> {'🟢 ON' if st['night_enabled'] else '⚪ OFF'} · "
        f"<code>{_fmt_minute(st['night_start'])} – {_fmt_minute(st['night_end'])}</code>\n"
        f"• 🧠 <b>Group Text AI:</b> {'🟢 ON' if ai_on else '🔴 OFF'}"
    )

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"☀️ Day Mode: {'🟢 ON' if st['day_enabled'] else '⚪ OFF'}", callback_data=f"oph:act:cm:{chat_id}:{page}"),
                InlineKeyboardButton(f"🌙 Night Mode: {'🟢 ON' if st['night_enabled'] else '⚪ OFF'}", callback_data=f"oph:act:nm:{chat_id}:{page}"),
            ],
            [
                InlineKeyboardButton(f"🤐 Total Silence: {'🔴 ON' if st['total_silence'] else '⚪ OFF'}", callback_data=f"oph:act:ts:{chat_id}:{page}"),
                InlineKeyboardButton(f"🔇 Group Mute: {'🔴 ON' if st['emergency_mute'] else '⚪ OFF'}", callback_data=f"oph:act:em:{chat_id}:{page}"),
            ],
            [
                InlineKeyboardButton(f"🔔 Notify Msgs: {'🟢 ON' if np['master_notify'] else '🔕 OFF'}", callback_data=f"oph:n_tog:master_notify:{chat_id}:{page}"),
                InlineKeyboardButton("🔔 Granular Notify", callback_data=f"oph:notify:{chat_id}:{page}"),
            ],
            [
                InlineKeyboardButton("⏰ Day/Night Times", callback_data=f"oph:quiet:{chat_id}:{page}"),
                InlineKeyboardButton("🧠 Group AI", callback_data=f"oph:ai:{chat_id}:{page}"),
            ],
            [
                InlineKeyboardButton("🔁 Refresh", callback_data=f"oph:grp:{chat_id}:{page}"),
                InlineKeyboardButton("◀️ Groups", callback_data=f"oph:groups:{page}"),
            ],
        ]
    )
    return text, kb


async def _render_group_notify_panel(chat_id: int, page: int) -> tuple[str, InlineKeyboardMarkup]:
    st = await _fetch_group_full_state(chat_id)
    np = st["notify"]
    g_notif = get_global_bool("global_notify_enabled")
    title = html.escape(st["title"])

    warn = "\n⚠️ <i>Global Master Notifications is OFF — turn it ON in Global Switches first.</i>\n" if not g_notif else ""
    text = (
        f"🔔 <b>NOTIFICATION MESSAGES CONTROL</b>\n"
        f"👥 <b>{title}</b> (<code>{chat_id}</code>)\n"
        f"{warn}"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• Master (This Group): {'🟢 ON' if np['master_notify'] else '🔕 OFF'}\n"
        f"• ☀️ Day Mode Notice: {'🟢 ON' if np['notify_day_mode'] else '🔕 OFF'}\n"
        f"• 🌙 Night Mode Notice: {'🟢 ON' if np['notify_night_mode'] else '🔕 OFF'}\n"
        f"• 🤐 Total Silence Notice: {'🟢 ON' if np['notify_total_silence'] else '🔕 OFF'}\n"
        f"• 🔇 Group/Emergency Mute Notice: {'🟢 ON' if np['notify_emergency'] else '🔕 OFF'}"
    )
    kb = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(f"🔔 Group Master: {'🟢 ON' if np['master_notify'] else '🔕 OFF'}", callback_data=f"oph:n_sub:master_notify:{chat_id}:{page}")],
            [
                InlineKeyboardButton(f"☀️ Day Notice: {'ON' if np['notify_day_mode'] else 'OFF'}", callback_data=f"oph:n_sub:notify_day_mode:{chat_id}:{page}"),
                InlineKeyboardButton(f"🌙 Night Notice: {'ON' if np['notify_night_mode'] else 'OFF'}", callback_data=f"oph:n_sub:notify_night_mode:{chat_id}:{page}"),
            ],
            [
                InlineKeyboardButton(f"🤐 Silence Notice: {'ON' if np['notify_total_silence'] else 'OFF'}", callback_data=f"oph:n_sub:notify_total_silence:{chat_id}:{page}"),
                InlineKeyboardButton(f"🔇 Mute Notice: {'ON' if np['notify_emergency'] else 'OFF'}", callback_data=f"oph:n_sub:notify_emergency:{chat_id}:{page}"),
            ],
            [InlineKeyboardButton("⬅️ Back to Group", callback_data=f"oph:grp:{chat_id}:{page}")],
        ]
    )
    return text, kb


async def _render_group_quiet_panel(chat_id: int, page: int, notice: str = "") -> tuple[str, InlineKeyboardMarkup]:
    st = await _fetch_group_full_state(chat_id)
    title = html.escape(st["title"])
    note_block = f"\n✅ <i>{html.escape(notice)}</i>\n" if notice else ""
    text = (
        f"⏰ <b>DAY MODE &amp; NIGHT MODE SYNC</b>\n"
        f"👥 <b>{title}</b> (<code>{chat_id}</code>)\n"
        f"{note_block}"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"☀️ <b>Day (Class) Mode:</b> {'🟢 ON' if st['day_enabled'] else '⚪ OFF'} · "
        f"<code>{_fmt_minute(st['day_start'])} – {_fmt_minute(st['day_end'])} IST</code>\n"
        f"   Admins Exempt: {'✅ YES' if st['day_admins_exempt'] else '❌ NO'}\n\n"
        f"🌙 <b>Night Mode:</b> {'🟢 ON' if st['night_enabled'] else '⚪ OFF'} · "
        f"<code>{_fmt_minute(st['night_start'])} – {_fmt_minute(st['night_end'])} IST</code>\n"
        f"   Admins Exempt: {'✅ YES' if st['night_admins_exempt'] else '❌ NO'}"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"☀️ Day: {'ON' if st['day_enabled'] else 'OFF'}", callback_data=f"oph:qact:cm:{chat_id}:{page}"),
                InlineKeyboardButton("⌨️ Set Day Time", callback_data=f"oph:settime:day:{chat_id}:{page}"),
            ],
            [
                InlineKeyboardButton(f"🌙 Night: {'ON' if st['night_enabled'] else 'OFF'}", callback_data=f"oph:qact:nm:{chat_id}:{page}"),
                InlineKeyboardButton("⌨️ Set Night Time", callback_data=f"oph:settime:night:{chat_id}:{page}"),
            ],
            [
                InlineKeyboardButton(f"👮 Day Adm Exempt: {'ON' if st['day_admins_exempt'] else 'OFF'}", callback_data=f"oph:qact:cm_adm:{chat_id}:{page}"),
                InlineKeyboardButton(f"👮 Night Adm Exempt: {'ON' if st['night_admins_exempt'] else 'OFF'}", callback_data=f"oph:qact:nm_adm:{chat_id}:{page}"),
            ],
            [InlineKeyboardButton(f"👮 Emergency Adm Exempt: {'ON' if st['emergency_admins_exempt'] else 'OFF'}", callback_data=f"oph:qact:em_adm:{chat_id}:{page}")],
            [InlineKeyboardButton("⬅️ Back to Group", callback_data=f"oph:grp:{chat_id}:{page}")],
        ]
    )
    return text, kb


async def _render_group_ai_panel(chat_id: int, page: int) -> tuple[str, InlineKeyboardMarkup]:
    st = await _fetch_group_full_state(chat_id)
    modes = st["ai_modes"]
    title = html.escape(st["title"])
    text = (
        f"🧠 <b>GROUP AI &amp; ANTI-DUPLICATE</b>\n"
        f"👥 <b>{title}</b> (<code>{chat_id}</code>)\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• 🛡 <b>Duplicate AI Shield:</b> {'🟢 ON' if is_duplicate_ai_guard_enabled() else '🔴 OFF'}\n"
        f"• 💬 <b>Text AI:</b> {'🟢 ON' if modes.get('text') else '🔴 OFF'}\n"
        f"• 🗣 <b>Chatty:</b> {'ON' if modes.get('groupchatty') else 'OFF'} | 🔥 <b>Roast:</b> {'ON' if modes.get('roastmode') else 'OFF'}\n"
        f"• 😘 <b>Flirt:</b> {'ON' if modes.get('flirtmode') else 'OFF'} | ⚡ <b>JumpIn:</b> {'ON' if modes.get('jumpin') else 'OFF'}"
    )
    kb = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(f"💬 Text AI: {'🟢 ON' if modes.get('text') else '🔴 OFF'}", callback_data=f"oph:aitog:text:{chat_id}:{page}")],
            [
                InlineKeyboardButton(f"🗣 Chatty: {'ON' if modes.get('groupchatty') else 'OFF'}", callback_data=f"oph:aitog:groupchatty:{chat_id}:{page}"),
                InlineKeyboardButton(f"🔥 Roast: {'ON' if modes.get('roastmode') else 'OFF'}", callback_data=f"oph:aitog:roastmode:{chat_id}:{page}"),
            ],
            [
                InlineKeyboardButton(f"😘 Flirt: {'ON' if modes.get('flirtmode') else 'OFF'}", callback_data=f"oph:aitog:flirtmode:{chat_id}:{page}"),
                InlineKeyboardButton(f"⚡ JumpIn: {'ON' if modes.get('jumpin') else 'OFF'}", callback_data=f"oph:aitog:jumpin:{chat_id}:{page}"),
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"oph:grp:{chat_id}:{page}")],
        ]
    )
    return text, kb


async def _render_audit_panel() -> tuple[str, InlineKeyboardMarkup]:
    logs = get_recent_audit_logs(12)
    lines = ["📜 <b>OWNER SYNC AUDIT LOG</b>\n"]
    if not logs:
        lines.append("<i>Abhi tak koi action record nahi hua hai.</i>")
    else:
        for r in logs:
            icon = "📢" if r["notified"] else "🔕"
            lines.append(
                f"• <code>{html.escape(r['ist_time'])}</code> {icon} "
                f"<b>{html.escape(r['detail'] or r['action'])}</b> "
                f"(<code>{r['chat_id']}</code>)"
            )
    return "\n".join(lines), InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔁 Refresh", callback_data="oph:audit"), InlineKeyboardButton("🏠 Home", callback_data="oph:home")]]
    )


async def owner_phase_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_owner_private(update):
        return
    _OPH_INPUT_STATE.pop(update.effective_user.id, None)
    text, kb = await _render_home()
    await update.effective_message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)
    raise ApplicationHandlerStop()


async def owner_phase_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cq = update.callback_query
    user = update.effective_user
    if not cq or not user or not is_owner_user(user.id):
        if cq:
            await cq.answer("Owner only.", show_alert=True)
        return

    data = cq.data or ""
    await cq.answer()

    async def _edit(t: str, kb: InlineKeyboardMarkup) -> None:
        try:
            await cq.edit_message_text(t, parse_mode=ParseMode.HTML, reply_markup=kb)
        except BadRequest as e:
            if "not modified" not in str(e).lower():
                raise

    if data == "oph:home":
        _OPH_INPUT_STATE.pop(user.id, None)
        t, kb = await _render_home()
        await _edit(t, kb)
    elif data == "oph:phrases":
        t, kb = _render_phrases_help()
        await _edit(t, kb)
    elif data == "oph:global":
        t, kb = await _render_global_panel()
        await _edit(t, kb)
    elif data.startswith("oph:gtog:"):
        key = data.split(":", 2)[2]
        nxt = not get_global_bool(key)
        set_global_flag(key, "1" if nxt else "0")
        t, kb = await _render_global_panel(f"{key} -> {'ON' if nxt else 'OFF'}")
        await _edit(t, kb)
    elif data == "oph:refresh_caches":
        done = []
        try:
            from app.handlers.group_access import refresh_topic_mute_cache
            await refresh_topic_mute_cache()
            done.append("Mute/Emergency")
        except Exception:
            pass
        try:
            from app.services.quiet_mode_service import refresh_quiet_mode_cache
            await refresh_quiet_mode_cache()
            from app.handlers.nightmode import refresh_quiet_mode_runtime_cache
            await refresh_quiet_mode_runtime_cache(context.bot)
            done.append("Day/Night")
        except Exception:
            pass
        try:
            from app.handlers.total_silence import refresh_total_silence_cache
            await refresh_total_silence_cache(context.bot)
            done.append("TotalSilence")
        except Exception:
            pass
        t, kb = await _render_home("Synced caches: " + (", ".join(done) or "done"))
        await _edit(t, kb)
    elif data == "oph:audit":
        t, kb = await _render_audit_panel()
        await _edit(t, kb)
    elif data == "oph:open_dmsent":
        try:
            from app.features.dm_engagement import _render_home as dms_home
            t, kb = dms_home()
            await _edit(t, kb)
        except Exception as exc:
            await _edit(f"⚠️ /Dmsent error: {html.escape(str(exc))}", InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Home", callback_data="oph:home")]]))
    elif data == "oph:open_dash":
        try:
            from app.owner_dashboard import _render_home as dash_home
            t, kb = await dash_home()
            await _edit(t, kb)
        except Exception as exc:
            await _edit(f"⚠️ /dashboard error: {html.escape(str(exc))}", InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Home", callback_data="oph:home")]]))
    elif data.startswith("oph:groups:"):
        t, kb = await _render_groups_list(int(data.split(":")[2]))
        await _edit(t, kb)
    elif data.startswith("oph:grp:"):
        _, _, gid_s, pg_s = data.split(":")
        t, kb = await _render_group_cockpit(int(gid_s), int(pg_s))
        await _edit(t, kb)
    elif data.startswith("oph:act:"):
        _, _, kind, gid_s, pg_s = data.split(":")
        gid, pg = int(gid_s), int(pg_s)
        res = await toggle_synced_guard(kind, gid, context.bot, owner_id=user.id, actor_user=user)
        t, kb = await _render_group_cockpit(gid, pg, notice=res.get("summary", "Updated"))
        await _edit(t, kb)
    elif data.startswith("oph:qact:"):
        _, _, kind, gid_s, pg_s = data.split(":")
        gid, pg = int(gid_s), int(pg_s)
        res = await toggle_synced_guard(kind, gid, context.bot, owner_id=user.id, actor_user=user)
        t, kb = await _render_group_quiet_panel(gid, pg, notice=res.get("summary", "Updated"))
        await _edit(t, kb)
    elif data.startswith("oph:notify:"):
        _, _, gid_s, pg_s = data.split(":")
        t, kb = await _render_group_notify_panel(int(gid_s), int(pg_s))
        await _edit(t, kb)
    elif data.startswith("oph:n_tog:"):
        _, _, field, gid_s, pg_s = data.split(":")
        gid, pg = int(gid_s), int(pg_s)
        cur = get_group_notify_prefs(gid).get(field, True)
        set_group_notify_pref(gid, field, not cur)
        t, kb = await _render_group_cockpit(gid, pg, notice=f"Notifications -> {'ON' if not cur else 'OFF'}")
        await _edit(t, kb)
    elif data.startswith("oph:n_sub:"):
        _, _, field, gid_s, pg_s = data.split(":")
        gid, pg = int(gid_s), int(pg_s)
        cur = get_group_notify_prefs(gid).get(field, True)
        set_group_notify_pref(gid, field, not cur)
        t, kb = await _render_group_notify_panel(gid, pg)
        await _edit(t, kb)
    elif data.startswith("oph:quiet:"):
        _, _, gid_s, pg_s = data.split(":")
        t, kb = await _render_group_quiet_panel(int(gid_s), int(pg_s))
        await _edit(t, kb)
    elif data.startswith("oph:settime:"):
        _, _, mode, gid_s, pg_s = data.split(":")
        gid, pg = int(gid_s), int(pg_s)
        _OPH_INPUT_STATE[user.id] = {"mode": mode, "chat_id": gid, "page": pg, "ts": time.time()}
        label = "🌙 Night Mode" if mode == "night" else "☀️ Day (Class) Mode"
        await _edit(
            f"⌨️ <b>Set {label} IST Window</b>\n\n"
            f"Format: <code>09:00 - 17:00</code> ya <code>11:00 PM - 6:00 AM</code>\n"
            f"Type <code>cancel</code> to abort.",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"oph:quiet:{gid}:{pg}")]]),
        )
    elif data.startswith("oph:ai:"):
        _, _, gid_s, pg_s = data.split(":")
        t, kb = await _render_group_ai_panel(int(gid_s), int(pg_s))
        await _edit(t, kb)
    elif data.startswith("oph:aitog:"):
        _, _, mode, gid_s, pg_s = data.split(":")
        gid, pg = int(gid_s), int(pg_s)
        from app.services.group_ai_settings import get_group_ai_modes, set_group_ai_enabled, toggle_group_ai_mode
        if mode == "text":
            set_group_ai_enabled(gid, not bool(get_group_ai_modes(gid).get("text")))
        else:
            toggle_group_ai_mode(gid, mode)
        t, kb = await _render_group_ai_panel(gid, pg)
        await _edit(t, kb)


async def owner_phase_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_owner_private(update):
        return
    user = update.effective_user
    msg = update.effective_message
    if not msg or not msg.text:
        return
    st = _OPH_INPUT_STATE.get(user.id)
    if not st or (time.time() - float(st.get("ts", 0))) > 600:
        _OPH_INPUT_STATE.pop(user.id, None)
        return

    raw = msg.text.strip()
    if raw.lower() == "cancel":
        _OPH_INPUT_STATE.pop(user.id, None)
        await msg.reply_text("❌ Cancelled.")
        raise ApplicationHandlerStop()

    parts = re.split(r"\s*(?:-|–|to)\s*", raw, maxsplit=1, flags=re.IGNORECASE)
    if len(parts) != 2:
        await msg.reply_text("⚠️ Send like <code>09:00 - 17:00</code> or <code>11:00 PM - 6:00 AM</code>.", parse_mode=ParseMode.HTML)
        raise ApplicationHandlerStop()

    s_min = _parse_hhmm(parts[0])
    e_min = _parse_hhmm(parts[1])
    if s_min is None or e_min is None:
        await msg.reply_text("⚠️ Invalid time. Example: <code>23:00 - 06:00</code>", parse_mode=ParseMode.HTML)
        raise ApplicationHandlerStop()

    _OPH_INPUT_STATE.pop(user.id, None)
    gid, pg, mode = int(st["chat_id"]), int(st["page"]), st["mode"]

    from app.services.quiet_mode_service import update_group_quiet_mode, refresh_quiet_mode_cache
    if mode == "night":
        await update_group_quiet_mode(gid, night_start_minute=s_min, night_end_minute=e_min)
    else:
        await update_group_quiet_mode(gid, day_start_minute=s_min, day_end_minute=e_min)
    await refresh_quiet_mode_cache()
    try:
        from app.handlers.nightmode import refresh_quiet_mode_runtime_cache
        await refresh_quiet_mode_runtime_cache(context.bot)
    except Exception:
        pass

    t, kb = await _render_group_quiet_panel(gid, pg, notice=f"Updated {mode}: {_fmt_minute(s_min)} – {_fmt_minute(e_min)} IST")
    await msg.reply_text(t, parse_mode=ParseMode.HTML, reply_markup=kb)
    raise ApplicationHandlerStop()


def register_owner_phase_console(application: Application) -> None:
    init_sync_db()
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.Regex(r"(?i)^/(?:owner|phase|ownerphase|mod)(?:@\w+)?(?:\s|$)"),
            owner_phase_command,
        ),
        group=-6,
    )
    application.add_handler(CallbackQueryHandler(owner_phase_callback, pattern=r"^oph:"), group=-6)
    application.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, owner_phase_text_input),
        group=-4,
    )
    logger.info("ELISHA Synchronised Owner DM Console (/owner, /mod, /phase) registered.")
