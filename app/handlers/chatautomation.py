"""ELISHA — /chatautomation PRO v5 (Musaddik Male Persona, Gender-Aware, Tum Style, No Bot Symbols, Slow Reply & Per-Person DM Customization)."""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import html
import logging
import os
import random
import re
import time
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction, ChatMemberStatus
from telegram.error import TelegramError
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    TypeHandler,
    filters,
)

from app.services.chatautomation_ai import generate_owner_reply, infer_gender_hint
from app.services.chatautomation_store import (
    DELAY_MODES,
    PERSONALITY_PRESETS,
    REPLY_ENGINES,
    TURN_BROKER,
    make_thread_key,
    append_memory,
    bulk_set_chat_state,
    cache_message,
    clear_memory,
    delete_chat_entry,
    get_cached_message,
    get_chat_entry,
    get_delay_bounds,
    is_auto_reply_active,
    list_chats,
    load_config,
    mark_message_handled,
    pop_cached_messages,
    record_business_delivery,
    update_chat_entry,
    update_config,
    upsert_chat_entry,
)
from app.services.chatautomation_userbot import USERBOT_BRIDGE

logger = logging.getLogger(__name__)
OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
PREFIX = "ca:"
IST = ZoneInfo("Asia/Kolkata")


def _state_badge(st: str) -> str:
    return {"on": "🟢 ON", "paused": "⏸️ PAUSED", "off": "🔴 OFF"}.get(st, "⚪ OFF")


def _fmt_time(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts or time.time(), IST).strftime("%d %b, %I:%M %p")


def _safe_btn_title(title: str, cid: int, max_len: int = 20) -> str:
    cleaned = re.sub(r"\s+", " ", (title or "")).strip()
    if not cleaned or not any(ch.isalnum() for ch in cleaned):
        return f"Chat {abs(int(cid)) % 100000}"
    return cleaned[:max_len]


async def _safe_answer(q, text: str | None = None, show_alert: bool = False) -> None:
    try:
        await q.answer(text=text, show_alert=show_alert)
    except Exception:
        pass


async def _safe_edit(q, text: str, kb: InlineKeyboardMarkup) -> None:
    try:
        await q.edit_message_text(text, reply_markup=kb, parse_mode="HTML")
    except TelegramError as exc:
        if "message is not modified" in str(exc).lower():
            return
        if q.message:
            try:
                await q.message.reply_text(text, reply_markup=kb, parse_mode="HTML")
            except Exception as exc2:
                logger.warning("ChatAutomation reply fallback failed: %s", exc2)


# ==============================================================================
# DASHBOARD RENDERERS
# ==============================================================================
def _render_home() -> tuple[str, InlineKeyboardMarkup]:
    cfg = load_config()
    chats = cfg.get("chats", {})
    pending_n = priv_n = grp_n = 0
    for it in chats.values():
        if not isinstance(it, dict):
            continue
        appr = it.get("approval")
        if appr == "pending":
            pending_n += 1
        elif appr == "approved":
            if it.get("chat_type") == "private":
                priv_n += 1
            else:
                grp_n += 1

    preset_lbl = PERSONALITY_PRESETS.get(cfg.get("personality_preset", "friendship"), ("Custom", ""))[0]
    speed_lbl = DELAY_MODES.get(cfg.get("reply_delay_mode", "slow"), DELAY_MODES["slow"])[0]
    priv_mode_tag = " · Direct" if cfg["private_state"] == "on" else ""

    text = (
        "🤖 <b>ELISHA CHATAUTOMATION PRO</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Master:</b> {_state_badge(cfg['master_state'])}\n"
        f"• <b>All Private:</b> {_state_badge(cfg['private_state'])}{priv_mode_tag} (<code>{priv_n}</code>)\n"
        f"• <b>All Groups:</b> {_state_badge(cfg['group_state'])} (<code>{grp_n}</code>)\n"
        f"• <b>Pending:</b> <code>{pending_n}</code>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Identity:</b> <code>{html.escape(cfg['owner_name'])}</code> (Male · {preset_lbl})\n"
        f"• <b>Style:</b> <code>{cfg.get('address_style','tum').upper()}</code> · {speed_lbl}\n"
        f"• <b>Auto-Seen:</b> {'🟢 ON' if cfg.get('auto_read_seen', True) else '🔴 OFF'}  |  <b>1-Time:</b> {'🟢 ON' if cfg['save_view_once'] else '🔴 OFF'}\n"
        f"• <b>Userbot:</b> {USERBOT_BRIDGE.status_summary()}\n\n"
        "<i>In-chat silent commands:</i> <code>.on</code> · <code>.off</code> · <code>.copy</code> · <code>.restore</code> · <code>/delete all</code> · <code>/delete 1d/2d/3d</code>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"{'✅ ' if cfg['master_state']=='on' else ''}🟢 MASTER ON", callback_data=f"{PREFIX}master:on"),
            InlineKeyboardButton(f"{'✅ ' if cfg['master_state']=='paused' else ''}⏸️ PAUSE", callback_data=f"{PREFIX}master:paused"),
            InlineKeyboardButton(f"{'✅ ' if cfg['master_state']=='off' else ''}🔴 OFF", callback_data=f"{PREFIX}master:off"),
        ],
        [
            InlineKeyboardButton("👤 Private ON" if cfg["private_state"] != "on" else "✅ Private ON", callback_data=f"{PREFIX}bulk:private:on"),
            InlineKeyboardButton("⏸️ Pause", callback_data=f"{PREFIX}bulk:private:paused"),
            InlineKeyboardButton("🔴 OFF", callback_data=f"{PREFIX}bulk:private:off"),
        ],
        [
            InlineKeyboardButton("👥 Groups ON" if cfg["group_state"] != "on" else "✅ Groups ON", callback_data=f"{PREFIX}bulk:group:on"),
            InlineKeyboardButton("⏸️ Pause", callback_data=f"{PREFIX}bulk:group:paused"),
            InlineKeyboardButton("🔴 OFF", callback_data=f"{PREFIX}bulk:group:off"),
        ],
        [
            InlineKeyboardButton(f"⏳ Pending ({pending_n})", callback_data=f"{PREFIX}list:pending:0"),
            InlineKeyboardButton("➕ Add Group", callback_data=f"{PREFIX}add_group"),
        ],
        [
            InlineKeyboardButton(f"👤 Private Chats ({priv_n})", callback_data=f"{PREFIX}list:private:0"),
            InlineKeyboardButton(f"👥 Groups ({grp_n})", callback_data=f"{PREFIX}list:group:0"),
        ],
        [
            InlineKeyboardButton("🎭 Name & Personality", callback_data=f"{PREFIX}persona"),
            InlineKeyboardButton("🕵️ Anti-Delete & Seen", callback_data=f"{PREFIX}spy"),
        ],
        [
            InlineKeyboardButton(_cloner_home_btn_label(), callback_data=f"{PREFIX}cln_home"),
            InlineKeyboardButton(_purge_home_btn_label(), callback_data=f"{PREFIX}prg_home"),
        ],
        [
            InlineKeyboardButton("🔗 Userbot & Engine", callback_data=f"{PREFIX}bridge"),
        ],
    ])
    return text, kb


def _render_chat_list(kind: str, page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    per_page = 6
    if kind == "pending":
        items = list_chats(approval="pending")
        title = "⏳ <b>PENDING APPROVALS</b>\nTap Approve or Reject:"
    elif kind == "private":
        items = list_chats(chat_type="private", approval="approved")
        title = '👤 <b>INDIVIDUAL PRIVATE CHATS</b>\nTap any contact below to customize Personal Vibe, Gender, or ON/Pause/OFF status:'
    else:
        items = list_chats(chat_type="group", approval="approved")
        title = "👥 <b>INDIVIDUAL GROUPS</b>\nTap name for full settings or quick ON/Pause/OFF:"

    total_pages = max(1, (len(items) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    chunk = items[page * per_page : (page + 1) * per_page]

    rows: list[list[InlineKeyboardButton]] = []
    if kind == "private":
        rows.append([
            InlineKeyboardButton("🟢 All ON", callback_data=f"{PREFIX}bulklist:private:on"),
            InlineKeyboardButton("⏸️ All Pause", callback_data=f"{PREFIX}bulklist:private:paused"),
            InlineKeyboardButton("🔴 All OFF", callback_data=f"{PREFIX}bulklist:private:off"),
        ])
    elif kind == "group":
        rows.append([
            InlineKeyboardButton("➕ Add Group Manually", callback_data=f"{PREFIX}add_group"),
        ])

    for it in chunk:
        cid = int(it["chat_id"])
        icon = "⏳" if kind == "pending" else ("🟢" if it["state"] == "on" else ("⏸️" if it["state"] == "paused" else "🔴"))
        if float(it.get("paused_until", 0) or 0) > time.time() and it["state"] == "on":
            icon = "⏳"
        safe_name = _safe_btn_title(it.get("title", ""), cid, max_len=18)
        lbl = f"{icon} {safe_name}"
        if kind == "pending":
            rows.append([
                InlineKeyboardButton(lbl, callback_data=f"{PREFIX}chat:{cid}:{kind}:{page}"),
                InlineKeyboardButton("✅ Allow", callback_data=f"{PREFIX}appr:{cid}:on"),
                InlineKeyboardButton("❌ Deny", callback_data=f"{PREFIX}appr:{cid}:reject"),
            ])
        else:
            rows.append([
                InlineKeyboardButton(lbl, callback_data=f"{PREFIX}chat:{cid}:{kind}:{page}"),
                InlineKeyboardButton("🟢 ON", callback_data=f"{PREFIX}qstate:{cid}:on:{kind}:{page}"),
                InlineKeyboardButton("⏸️ Pause", callback_data=f"{PREFIX}qstate:{cid}:paused:{kind}:{page}"),
                InlineKeyboardButton("🔴 OFF", callback_data=f"{PREFIX}qstate:{cid}:off:{kind}:{page}"),
            ])

    if not chunk:
        title += "\n\n<i>No items right now.</i>"

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"{PREFIX}list:{kind}:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"{PREFIX}list:{kind}:{page + 1}"))
    if nav:
        rows.append(nav)

    rows.append([InlineKeyboardButton("⬅️ Back to Control Center", callback_data=f"{PREFIX}home")])
    return title, InlineKeyboardMarkup(rows)


def _render_single_chat(chat_id: int, back_kind: str = "private", back_page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    it = get_chat_entry(chat_id)
    if not it:
        return "⚠️ Chat not found.", InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data=f"{PREFIX}home")]])

    temp_left = int(max(0, float(it.get("paused_until", 0) or 0) - time.time()))
    temp_line = f"\n• <b>Auto-Paused:</b> <code>{temp_left // 60}m {temp_left % 60}s</code> left" if temp_left > 0 else ""
    note = html.escape(it.get("custom_note") or "None")
    cpers = (it.get("custom_personality") or "").strip()
    vibe_line = html.escape(cpers[:120]) if cpers else "Global Default"
    uname = f" (@{it['username']})" if it.get("username") else ""

    g_override = it.get("gender", "auto")
    g_detected = infer_gender_hint(it.get("title", ""), it.get("username", ""), override=g_override)
    g_text = f"{g_override.upper()}" + (f" → {g_detected.upper()}" if g_override == "auto" else "")

    text = (
        f"{'👤' if it['chat_type']=='private' else '👥'} <b>{html.escape(it['title'])}</b>{html.escape(uname)}\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Chat ID:</b> <code>{chat_id}</code>\n"
        f"• <b>Status:</b> {_state_badge(it['state'])}{' (Stopped via Chat Bar)' if it.get('stopped_by_bar') and it['state']=='off' else ''}{temp_line}\n"
        + (f"• <b>Gender:</b> <code>{g_text}</code>\n" if it["chat_type"] == "private" else "")
        + f"• <b>Personal Vibe:</b> <i>{vibe_line}</i>\n"
        f"• <b>Anti-Delete:</b> {'🟢 ON' if it.get('anti_delete') else '🔴 OFF'}\n"
        + (f"• <b>Group Trigger:</b> <code>{it.get('trigger','mention').upper()}</code>\n" if it["chat_type"] == "group" else "")
        + f"• <b>Custom Note:</b> <i>{note}</i>\n\n"
        "<i>In-chat silent:</i> <code>.on</code> · <code>.pause</code> · <code>.off</code> · <code>.male</code> · <code>.female</code> · <code>.vibe text</code>"
    )

    rows: list[list[InlineKeyboardButton]] = []
    if it["approval"] != "approved":
        rows.append([
            InlineKeyboardButton("✅ Approve & ON", callback_data=f"{PREFIX}appr:{chat_id}:on"),
            InlineKeyboardButton("⏸️ Approve Paused", callback_data=f"{PREFIX}appr:{chat_id}:pause"),
        ])
        rows.append([InlineKeyboardButton("❌ Reject", callback_data=f"{PREFIX}appr:{chat_id}:reject")])
    else:
        rows.append([
            InlineKeyboardButton("🟢 ON / Resume", callback_data=f"{PREFIX}cstate:{chat_id}:on:{back_kind}:{back_page}"),
            InlineKeyboardButton("⏸️ Pause", callback_data=f"{PREFIX}cstate:{chat_id}:paused:{back_kind}:{back_page}"),
            InlineKeyboardButton("🔴 OFF", callback_data=f"{PREFIX}cstate:{chat_id}:off:{back_kind}:{back_page}"),
        ])
        if it["chat_type"] == "private":
            rows.append([
                InlineKeyboardButton(f"⚧ Gender: {g_override.upper()}", callback_data=f"{PREFIX}ctog:{chat_id}:gender:{back_kind}:{back_page}"),
                InlineKeyboardButton("🎭 Personal Vibe", callback_data=f"{PREFIX}cvibe:{chat_id}:{back_kind}:{back_page}"),
            ])
        else:
            rows.append([
                InlineKeyboardButton(f"🎯 Trigger: {it.get('trigger','mention').upper()}", callback_data=f"{PREFIX}ctog:{chat_id}:trigger:{back_kind}:{back_page}"),
                InlineKeyboardButton("🎭 Group Vibe", callback_data=f"{PREFIX}cvibe:{chat_id}:{back_kind}:{back_page}"),
            ])
        rows.append([
            InlineKeyboardButton(
                f"🗑️ Anti-Delete: {'ON' if it.get('anti_delete') else 'OFF'}",
                callback_data=f"{PREFIX}ctog:{chat_id}:anti_delete:{back_kind}:{back_page}",
            ),
            InlineKeyboardButton("📝 Custom Note", callback_data=f"{PREFIX}cnote:{chat_id}:{back_kind}:{back_page}"),
        ])
        rows.append([
            InlineKeyboardButton("🧹 Clear Memory", callback_data=f"{PREFIX}cmem:{chat_id}:{back_kind}:{back_page}"),
            InlineKeyboardButton("🗑️ Remove Chat", callback_data=f"{PREFIX}cdel:{chat_id}:{back_kind}:{back_page}"),
        ])

    rows.append([InlineKeyboardButton("⬅️ Back", callback_data=f"{PREFIX}list:{back_kind}:{back_page}")])
    return text, InlineKeyboardMarkup(rows)


def _render_chat_vibe_menu(chat_id: int, back_kind: str, back_page: int) -> tuple[str, InlineKeyboardMarkup]:
    it = get_chat_entry(chat_id)
    title = html.escape(it["title"]) if it else str(chat_id)
    cur = (it.get("custom_personality") or "").strip() if it else ""
    text = (
        f"🎭 <b>PERSONAL VIBE — {title}</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        'Select a custom personality/tone for this contact or write your own custom prompt:\n\n'
        f"<b>Current:</b>\n<blockquote>{html.escape(cur[:400]) if cur else 'Using Global Default Personality'}</blockquote>"
    )
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton("✍️ Write Custom Vibe", callback_data=f"{PREFIX}cvibe_edit:{chat_id}:{back_kind}:{back_page}"),
            InlineKeyboardButton("🔄 Reset to Global", callback_data=f"{PREFIX}cvibe_set:{chat_id}:reset:{back_kind}:{back_page}"),
        ],
    ]
    preset_items = list(PERSONALITY_PRESETS.items())
    for i in range(0, len(preset_items), 2):
        rows.append([
            InlineKeyboardButton(v[0], callback_data=f"{PREFIX}cvibe_set:{chat_id}:{k}:{back_kind}:{back_page}")
            for k, v in preset_items[i : i + 2]
        ])
    rows.append([InlineKeyboardButton("⬅️ Back to Chat", callback_data=f"{PREFIX}chat:{chat_id}:{back_kind}:{back_page}")])
    return text, InlineKeyboardMarkup(rows)


def _render_persona() -> tuple[str, InlineKeyboardMarkup]:
    cfg = load_config()
    d_lbl = DELAY_MODES.get(cfg.get("reply_delay_mode", "slow"), DELAY_MODES["slow"])[0]
    addr = cfg.get("address_style", "tum").upper()
    no_sym = bool(cfg.get("no_bot_symbols", True))
    no_bhai = bool(cfg.get("avoid_bhai", True))

    text = (
        "🎭 <b>IDENTITY &amp; PERSONALITY STUDIO</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• <b>My Name:</b> <code>{html.escape(cfg['owner_name'])}</code> (Male)\n"
        f"• <b>Address Everyone:</b> <code>{addr}</code> (Never 'tu')\n"
        f"• <b>No Bot Symbols (, ! .):</b> {'🟢 ON (Human Text)' if no_sym else '🔴 OFF'}\n"
        f"• <b>No Random 'Bhai/Bro':</b> {'🟢 ON (Smart Gender)' if no_bhai else '🔴 OFF'}\n"
        f"• <b>Reply Speed:</b> {d_lbl}\n"
        f"• <b>Typing:</b> {'🟢 ON' if cfg['typing_action'] else '🔴 OFF'}  |  <b>Auto-Pause:</b> {'🟢 ON' if cfg['auto_pause_on_owner_reply'] else '🔴 OFF'}\n\n"
        f"<b>Active Personality:</b>\n<blockquote>{html.escape(cfg['personality'][:450])}</blockquote>"
    )
    rows = [
        [
            InlineKeyboardButton("✏️ Change Name", callback_data=f"{PREFIX}input:owner_name"),
            InlineKeyboardButton("✍️ Edit Personality", callback_data=f"{PREFIX}input:personality"),
        ],
        [
            InlineKeyboardButton(f"💬 Style: {addr}", callback_data=f"{PREFIX}cycle:address_style"),
            InlineKeyboardButton(f"⏱️ Speed: {d_lbl}", callback_data=f"{PREFIX}cycle:reply_delay_mode"),
        ],
        [
            InlineKeyboardButton(f"🚫 No Symbols (,!): {'ON' if no_sym else 'OFF'}", callback_data=f"{PREFIX}tog:no_bot_symbols"),
            InlineKeyboardButton(f"🙅 No Bhai: {'ON' if no_bhai else 'OFF'}", callback_data=f"{PREFIX}tog:avoid_bhai"),
        ],
        [
            InlineKeyboardButton(f"⌨️ Typing: {'ON' if cfg['typing_action'] else 'OFF'}", callback_data=f"{PREFIX}tog:typing_action"),
            InlineKeyboardButton(f"✋ Auto-Pause: {'ON' if cfg['auto_pause_on_owner_reply'] else 'OFF'}", callback_data=f"{PREFIX}tog:auto_pause_on_owner_reply"),
        ],
        [InlineKeyboardButton("🧪 Test Reply (Male & Female)", callback_data=f"{PREFIX}test_ai")],
    ]
    preset_items = list(PERSONALITY_PRESETS.items())
    for i in range(0, len(preset_items), 2):
        rows.append([
            InlineKeyboardButton(
                f"{'✅ ' if cfg.get('personality_preset')==k else ''}{v[0]}",
                callback_data=f"{PREFIX}preset:{k}",
            )
            for k, v in preset_items[i : i + 2]
        ])
    rows.append([InlineKeyboardButton("⬅️ Back to Control Center", callback_data=f"{PREFIX}home")])
    return text, InlineKeyboardMarkup(rows)


def _render_spy() -> tuple[str, InlineKeyboardMarkup]:
    cfg = load_config()
    text = (
        "🕵️ <b>SEEN, ANTI-DELETE, 1-TIME MEDIA &amp; APPROVALS</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Auto-Seen (Blue Tick):</b> {'🟢 ON' if cfg.get('auto_read_seen', True) else '🔴 OFF'}\n"
        f"• <b>Deleted Msg Alert (Private):</b> {'🟢 ON' if cfg['anti_delete_private'] else '🔴 OFF'}\n"
        f"• <b>Deleted Msg Alert (Groups):</b> {'🟢 ON' if cfg['anti_delete_group'] else '🔴 OFF'}\n"
        f"• <b>1-Time Photo/Video Saver:</b> {'🟢 ON' if cfg['save_view_once'] else '🔴 OFF'}\n"
        f"• <b>Edited Msg Logger (DM):</b> {'🟢 ON' if cfg['log_edited_private'] else '🔴 OFF'}\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• <b>New Private DMs:</b> {'⚡ DIRECT REPLY (No Approval)' if cfg.get('private_state') == 'on' else ('🟢 Approval Required' if cfg['require_approval_private'] else '🔴 AUTO-ON')}\n"
        f"• <b>Approval Needed (New Group):</b> {'🟢 YES' if cfg['require_approval_group'] else '🔴 AUTO-ON'}"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"👁️ Auto-Seen (Blue Tick): {'🟢 ON' if cfg.get('auto_read_seen', True) else '🔴 OFF'}", callback_data=f"{PREFIX}tog:auto_read_seen")],
        [InlineKeyboardButton(f"🗑️ Private Anti-Delete: {'🟢 ON' if cfg['anti_delete_private'] else '🔴 OFF'}", callback_data=f"{PREFIX}tog:anti_delete_private")],
        [InlineKeyboardButton(f"🗑️ Group Anti-Delete: {'🟢 ON' if cfg['anti_delete_group'] else '🔴 OFF'}", callback_data=f"{PREFIX}tog:anti_delete_group")],
        [InlineKeyboardButton(f"📸 1-Time Media Saver: {'🟢 ON' if cfg['save_view_once'] else '🔴 OFF'}", callback_data=f"{PREFIX}tog:save_view_once")],
        [InlineKeyboardButton(f"✏️ Edited Msg Logger: {'🟢 ON' if cfg['log_edited_private'] else '🔴 OFF'}", callback_data=f"{PREFIX}tog:log_edited_private")],
        [
            InlineKeyboardButton(f"🔔 DM Approval: {'ON' if cfg['require_approval_private'] else 'OFF'}", callback_data=f"{PREFIX}tog:require_approval_private"),
            InlineKeyboardButton(f"🔔 Group Approval: {'ON' if cfg['require_approval_group'] else 'OFF'}", callback_data=f"{PREFIX}tog:require_approval_group"),
        ],
        [InlineKeyboardButton("⬅️ Back to Control Center", callback_data=f"{PREFIX}home")],
    ])
    return text, kb


def _render_bridge() -> tuple[str, InlineKeyboardMarkup]:
    cfg = load_config()
    eng = cfg.get("reply_engine", "business_first")
    biz_count = sum(1 for v in (cfg.get("business_connections") or {}).values() if isinstance(v, dict) and v.get("is_enabled"))
    text = (
        "🔗 <b>USERBOT BRIDGE &amp; BUSINESS ENGINE</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Userbot Bridge:</b> {USERBOT_BRIDGE.status_summary()}\n"
        f"• <b>Telegram Business:</b> {'🟢 Connected (' + str(biz_count) + ')' if biz_count else '🔴 Not Connected'}\n"
        f"• <b>Reply Engine:</b> {REPLY_ENGINES.get(eng, REPLY_ENGINES['business_first'])}\n\n"
        "• <b>Business + Userbot:</b> Top Pause bar + 1-Time media &amp; Anti-Delete.\n"
        "• <b>Userbot Only:</b> Direct personal reply everywhere."
    )
    rows = [
        [InlineKeyboardButton(f"🔄 Engine: {REPLY_ENGINES.get(eng, eng)}", callback_data=f"{PREFIX}cycle:reply_engine")],
        [InlineKeyboardButton("🚀 Connect / Re-Login Userbot", callback_data=f"{PREFIX}ub_login")],
        [
            InlineKeyboardButton("▶️ Start Bridge", callback_data=f"{PREFIX}ub_start"),
            InlineKeyboardButton("⏹️ Stop Bridge", callback_data=f"{PREFIX}ub_stop"),
        ],
        [InlineKeyboardButton("🔌 Logout Session", callback_data=f"{PREFIX}ub_logout")],
        [InlineKeyboardButton("⬅️ Back to Control Center", callback_data=f"{PREFIX}home")],
    ]
    return text, InlineKeyboardMarkup(rows)


def _render_scanned_groups(groups: list[dict[str, Any]], page: int) -> tuple[str, InlineKeyboardMarkup]:
    per = 7
    total_pages = max(1, (len(groups) + per - 1) // per)
    page = max(0, min(page, total_pages - 1))
    chunk = groups[page * per : (page + 1) * per]
    rows: list[list[InlineKeyboardButton]] = []
    for idx, g in enumerate(chunk, start=page * per):
        existing = get_chat_entry(g["chat_id"])
        mark = "✅ " if (existing and existing.get("approval") == "approved") else "➕ "
        safe_name = _safe_btn_title(g.get("title", ""), g["chat_id"], max_len=28)
        rows.append([InlineKeyboardButton(f"{mark}{safe_name}", callback_data=f"{PREFIX}pick_grp:{idx}")])
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"{PREFIX}scan_groups:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"{PREFIX}scan_groups:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([
        InlineKeyboardButton("🔄 Refresh List", callback_data=f"{PREFIX}scan_groups_refresh"),
        InlineKeyboardButton("⬅️ Back", callback_data=f"{PREFIX}add_group"),
    ])
    return f"📋 <b>SELECT GROUP TO ADD &amp; APPROVE</b> ({len(groups)} found)", InlineKeyboardMarkup(rows)


# ==============================================================================
# COMMAND & CALLBACK HANDLERS
# ==============================================================================
def _purge_home_btn_label() -> str:
    try:
        from app.services.chatautomation_purge_pro import get_active_jobs, load_purge_state
        active_n = len(get_active_jobs())
        if active_n:
            return f"🧹 Group Purge · RUNNING ({active_n})"
        st = load_purge_state()
        return f"🧹 Group Purge · {'ON 🟢' if st.get('enabled', True) else 'OFF ⚪'}"
    except Exception:
        return "🧹 Group Purge (/delete)"


def _render_purge_home(note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    from app.services.chatautomation_purge_pro import get_active_jobs, load_purge_state

    st = load_purge_state()
    en = bool(st.get("enabled", True))
    active = get_active_jobs()
    hist = st.get("history") or []

    def _b(k: str) -> str:
        return "🟢 ON" if st.get(k, True) else "🔴 OFF"

    lines = [
        "🧹 <b>CHATAUTOMATION GROUP PURGE PRO</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"• <b>Feature Status:</b> {'🟢 ON' if en else '🔴 OFF'}",
        f"• <b>Userbot:</b> {USERBOT_BRIDGE.status_summary()}",
        f"• <b>Active Jobs Now:</b> <code>{len(active)}</code>",
        f"• <b>Lifetime Purges:</b> <code>{st.get('total_runs', 0)}</code>  |  <b>Total Deleted:</b> <code>{st.get('total_messages_deleted', 0)}</code> msgs",
        "━━━━━━━━━━━━━━━━━━",
        f"• <b>Protect Pinned:</b> {_b('protect_pinned')}  |  <b>Topic-Scoped:</b> {_b('topic_scoped')}",
        f"• <b>Stealth Delete Cmd:</b> {_b('delete_cmd')}  |  <b>DM Progress:</b> {_b('dm_notify')}",
        f"• <b>Exclude Bot Msgs:</b> {'🟢 ON' if st.get('exclude_bots', False) else '🔴 OFF'}",
        "━━━━━━━━━━━━━━━━━━",
        "<b>In-Group Commands (Works in ANY Group — Bot Not Needed):</b>",
        "• <code>/delete all</code> (or <code>.delete all</code>) — Delete all messages",
        "• <code>/delete 1d</code> · <code>/delete 2d</code> · <code>/delete 3d</code> — Last 1/2/3 days",
        "• <code>/delete 6h</code> · <code>/delete 30m</code> · <code>/delete 7d</code> — Any custom time",
        "• <code>/delete old 3d</code> — Delete messages OLDER than 3 days",
        "• <code>/delete 50</code> — Delete last 50 msgs · <code>/delete stop</code> — Stop",
    ]
    if note:
        lines.append(f"\n{note}")

    kb_rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton("🔴 Turn OFF" if en else "🟢 Turn ON", callback_data=f"{PREFIX}prg_tog"),
            InlineKeyboardButton("🚀 Purge Group from DM", callback_data=f"{PREFIX}prg_groups:0"),
        ],
        [
            InlineKeyboardButton(f"📌 Protect Pinned: {_b('protect_pinned')}", callback_data=f"{PREFIX}prg_opt:protect_pinned"),
            InlineKeyboardButton(f"🗂 Topic Scope: {_b('topic_scoped')}", callback_data=f"{PREFIX}prg_opt:topic_scoped"),
        ],
        [
            InlineKeyboardButton(f"🥷 Stealth Cmd: {_b('delete_cmd')}", callback_data=f"{PREFIX}prg_opt:delete_cmd"),
            InlineKeyboardButton(f"🤖 Skip Bots: {'🟢 ON' if st.get('exclude_bots', False) else '🔴 OFF'}", callback_data=f"{PREFIX}prg_opt:exclude_bots"),
        ],
        [
            InlineKeyboardButton(f"📋 Purge History ({len(hist)})", callback_data=f"{PREFIX}prg_list:0"),
            InlineKeyboardButton("🛑 Stop All Jobs", callback_data=f"{PREFIX}prg_stopall"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh", callback_data=f"{PREFIX}prg_home"),
            InlineKeyboardButton("⬅️ ChatAutomation", callback_data=f"{PREFIX}home"),
        ],
    ]
    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


def _render_purge_history(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    from app.services.chatautomation_purge_pro import load_purge_state

    st = load_purge_state()
    hist = list(st.get("history") or [])
    per_page = 6
    total_pages = max(1, (len(hist) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    chunk = hist[page * per_page : (page + 1) * per_page]

    lines = [
        f"📋 <b>GROUP PURGE HISTORY</b>  (Page {page + 1}/{total_pages})",
        "━━━━━━━━━━━━━━━━━━",
        f"• <b>Total Runs:</b> <code>{st.get('total_runs', 0)}</code>  |  <b>Total Deleted:</b> <code>{st.get('total_messages_deleted', 0)}</code> msgs",
        "",
    ]
    if not chunk:
        lines.append("<i>No purges executed yet. Type <code>/delete 1d</code> or <code>/delete all</code> in any group!</i>")
    else:
        for idx, rec in enumerate(chunk, start=page * per_page + 1):
            gt = html.escape(str(rec.get("chat_title") or rec.get("chat_id")))
            lbl = html.escape(str(rec.get("label") or "ALL"))
            dc = int(rec.get("deleted", 0))
            el = rec.get("elapsed_sec", 0)
            st_tag = "🛑 Stopped" if rec.get("stopped") else "✅ Done"
            when = _fmt_time(rec.get("finished_at"))
            lines.append(
                f"<b>{idx}. {gt}</b>\n"
                f"   🧹 <code>{lbl}</code> · Deleted: <b>{dc}</b> · {el}s · {st_tag}\n"
                f"   🕒 {when}"
            )

    kb_rows: list[list[InlineKeyboardButton]] = []
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀️ Prev", callback_data=f"{PREFIX}prg_list:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ▶️", callback_data=f"{PREFIX}prg_list:{page + 1}"))
    if nav:
        kb_rows.append(nav)
    if hist:
        kb_rows.append([InlineKeyboardButton("🗑️ Clear History", callback_data=f"{PREFIX}prg_clrhist")])
    kb_rows.append([InlineKeyboardButton("⬅️ Back to Purge Panel", callback_data=f"{PREFIX}prg_home")])
    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


def _render_purge_group_picker(groups: list[dict[str, Any]], page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    per_page = 8
    total_pages = max(1, (len(groups) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    chunk = groups[page * per_page : (page + 1) * per_page]

    lines = [
        f"🚀 <b>PURGE ANY JOINED GROUP FROM DM</b>  (Page {page + 1}/{total_pages})",
        "━━━━━━━━━━━━━━━━━━",
        "Select a group below to run <code>/delete 1d</code>, <code>2d</code>, <code>3d</code>, or <code>ALL</code> remotely:",
    ]
    kb_rows: list[list[InlineKeyboardButton]] = []
    for g in chunk:
        gid = g["chat_id"]
        gtitle = str(g.get("title") or f"Group {gid}")[:28]
        kb_rows.append([InlineKeyboardButton(f"👥 {gtitle}", callback_data=f"{PREFIX}prg_gpick:{gid}")])
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀️ Prev", callback_data=f"{PREFIX}prg_groups:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ▶️", callback_data=f"{PREFIX}prg_groups:{page + 1}"))
    if nav:
        kb_rows.append(nav)
    kb_rows.append([InlineKeyboardButton("⬅️ Back to Purge Panel", callback_data=f"{PREFIX}prg_home")])
    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


def _render_purge_group_actions(chat_id: int, title: str) -> tuple[str, InlineKeyboardMarkup]:
    text = (
        f"🧹 <b>REMOTE PURGE — {html.escape(title)}</b>\n"
        f"<i>Chat ID: <code>{chat_id}</code></i>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Choose what to delete via your Telethon Userbot (zero bot name in group):"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🕒 Delete 1D", callback_data=f"{PREFIX}prg_run:{chat_id}:1d"),
            InlineKeyboardButton("🕒 Delete 2D", callback_data=f"{PREFIX}prg_run:{chat_id}:2d"),
            InlineKeyboardButton("🕒 Delete 3D", callback_data=f"{PREFIX}prg_run:{chat_id}:3d"),
        ],
        [
            InlineKeyboardButton("📅 Delete 7D", callback_data=f"{PREFIX}prg_run:{chat_id}:7d"),
            InlineKeyboardButton("⏳ Older than 3D", callback_data=f"{PREFIX}prg_run:{chat_id}:old_3d"),
        ],
        [
            InlineKeyboardButton("💥 DELETE ALL MESSAGES", callback_data=f"{PREFIX}prg_askall:{chat_id}"),
        ],
        [
            InlineKeyboardButton("🛑 Stop Running Purge", callback_data=f"{PREFIX}prg_stop:{chat_id}"),
        ],
        [InlineKeyboardButton("⬅️ Pick Another Group", callback_data=f"{PREFIX}prg_groups:0")],
    ])
    return text, kb


async def capurge_panel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    chat = update.effective_chat
    if not user or not msg or not chat or (not _elisha_is_owner(user.id)):
        return
    if chat.type != "private":
        return
    txt, kb = _render_purge_home()
    await msg.reply_text(txt, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)


def _cloner_home_btn_label() -> str:
    try:
        from app.services.profile_clone_pro import load_clone_state
        st = load_clone_state()
        if st.get("is_cloned"):
            return "🎭 Profile Cloner · CLONED 🔴"
        return f"🎭 Profile Cloner · {'ON 🟢' if st.get('enabled', True) else 'OFF ⚪'}"
    except Exception:
        return "🎭 Profile Cloner (.copy)"


def _render_cloner_home(note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    from app.services.profile_clone_pro import load_clone_state

    st = load_clone_state()
    en = bool(st.get("enabled", True))
    is_cloned = bool(st.get("is_cloned", False))
    active = st.get("active_clone") if isinstance(st.get("active_clone"), dict) else None
    orig = st.get("original_backup") if isinstance(st.get("original_backup"), dict) else None
    hist = st.get("history") or []
    total_n = int(st.get("total_clones", 0) or 0)

    if is_cloned and active:
        un_a = f" (@{html.escape(active['username'])})" if active.get("username") else ""
        active_line = (
            f"🎭 <b>CLONED AS:</b> <a href=\"tg://user?id={active['user_id']}\">{html.escape(active.get('full_name') or 'User')}</a>{un_a}\n"
            f"   └ From: <i>{html.escape(active.get('chat_title') or 'Chat')}</i> · {_fmt_time(active.get('cloned_at'))}"
        )
    else:
        active_line = "✅ <b>Original Profile Active</b>"

    if orig:
        oname = " ".join(x for x in (orig.get("first_name", ""), orig.get("last_name", "")) if x).strip() or "—"
        obio = (orig.get("bio") or "—")[:80]
        bk_line = f"💾 <b>Original Backup:</b> <code>{html.escape(oname)}</code> · Photo: {'✅' if orig.get('has_photo') else '❌'}\n   └ Bio: <code>{html.escape(obio)}</code>"
    else:
        bk_line = "💾 <b>Original Backup:</b> <i>Auto-saved automatically on first .copy (or tap Save Backup below)</i>"

    lines = [
        "🎭 <b>CHATAUTOMATION PROFILE CLONER PRO</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"• <b>Feature Status:</b> {'🟢 ON' if en else '🔴 OFF'}",
        f"• <b>Userbot:</b> {USERBOT_BRIDGE.status_summary()}",
        f"• <b>Current Profile:</b> {active_line}",
        f"• {bk_line}",
        f"• <b>Total Cloned (Lifetime):</b> <code>{total_n}</code>  |  <b>Saved History:</b> <code>{len(hist)}</code>",
        "━━━━━━━━━━━━━━━━━━",
        "<b>How to Use (Works in ANY Group — Bot Not Needed):</b>",
        "• Reply to anyone &amp; type <code>.copy</code> → Copies Name, Bio &amp; Profile Photo silently",
        "• Type <code>.restore</code> (or <code>. restore</code>) → Restores your exact original ID",
        "• Zero bot name or reply appears in the group!",
    ]
    if note:
        lines.append(f"\n{note}")

    kb_rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(f"{'🔴 Turn OFF' if en else '🟢 Turn ON'}", callback_data=f"{PREFIX}cln_tog"),
            InlineKeyboardButton("♻️ Restore Original (DM)", callback_data=f"{PREFIX}cln_restore"),
        ],
        [
            InlineKeyboardButton(f"📋 Total Cloned List ({len(hist)})", callback_data=f"{PREFIX}cln_list:0"),
            InlineKeyboardButton("⚙️ Clone Options", callback_data=f"{PREFIX}cln_opts"),
        ],
        [
            InlineKeyboardButton("💾 Save / Refresh Original Backup", callback_data=f"{PREFIX}cln_snap"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh", callback_data=f"{PREFIX}cln_home"),
            InlineKeyboardButton("⬅️ ChatAutomation", callback_data=f"{PREFIX}home"),
        ],
    ]
    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


def _render_cloner_options() -> tuple[str, InlineKeyboardMarkup]:
    from app.services.profile_clone_pro import load_clone_state

    st = load_clone_state()
    def _ic(k: str) -> str:
        return "🟢 ON" if st.get(k, True) else "🔴 OFF"

    text = (
        "⚙️ <b>PROFILE CLONER OPTIONS</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Stealth Delete (.copy/.restore):</b> {_ic('delete_cmd')}\n"
        f"• <b>Private DM Confirmation:</b> {_ic('dm_notify')}\n"
        f"• <b>Copy Name (First + Last):</b> {_ic('copy_name')}\n"
        f"• <b>Copy Bio / About:</b> {_ic('copy_bio')}\n"
        f"• <b>Copy Profile Photo / Video:</b> {_ic('copy_photo')}\n"
        f"• <b>Copy Premium Emoji Status:</b> {_ic('copy_emoji_status')}\n\n"
        "<i>Tap any option to toggle live:</i>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"🥷 Stealth Delete: {_ic('delete_cmd')}", callback_data=f"{PREFIX}cln_opt:delete_cmd"),
            InlineKeyboardButton(f"📩 DM Alerts: {_ic('dm_notify')}", callback_data=f"{PREFIX}cln_opt:dm_notify"),
        ],
        [
            InlineKeyboardButton(f"👤 Name: {_ic('copy_name')}", callback_data=f"{PREFIX}cln_opt:copy_name"),
            InlineKeyboardButton(f"📝 Bio: {_ic('copy_bio')}", callback_data=f"{PREFIX}cln_opt:copy_bio"),
        ],
        [
            InlineKeyboardButton(f"🖼️ Photo: {_ic('copy_photo')}", callback_data=f"{PREFIX}cln_opt:copy_photo"),
            InlineKeyboardButton(f"✨ Emoji Status: {_ic('copy_emoji_status')}", callback_data=f"{PREFIX}cln_opt:copy_emoji_status"),
        ],
        [InlineKeyboardButton("⬅️ Back to Cloner Panel", callback_data=f"{PREFIX}cln_home")],
    ])
    return text, kb


def _render_cloner_history(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    from app.services.profile_clone_pro import load_clone_state

    st = load_clone_state()
    hist = list(st.get("history") or [])
    total_lifetime = int(st.get("total_clones", 0) or 0)
    per_page = 6
    total_pages = max(1, (len(hist) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    chunk = hist[page * per_page : (page + 1) * per_page]

    lines = [
        f"📋 <b>TOTAL CLONED PROFILES LIST</b>  (Page {page + 1}/{total_pages})",
        "━━━━━━━━━━━━━━━━━━",
        f"• <b>Lifetime Total Clones:</b> <code>{total_lifetime}</code>  |  <b>Logged:</b> <code>{len(hist)}</code>",
        f"• <b>Active Status:</b> {'🎭 Currently Cloned' if st.get('is_cloned') else '✅ Original Profile'}",
        "",
    ]

    kb_rows: list[list[InlineKeyboardButton]] = []
    if not chunk:
        lines.append("<i>No profiles have been cloned yet. Reply to any message with <code>.copy</code>!</i>")
    else:
        for idx, rec in enumerate(chunk, start=page * per_page + 1):
            uid = rec.get("user_id", 0)
            nm = html.escape(str(rec.get("full_name") or f"User {uid}"))
            un = f" (@{html.escape(str(rec['username']))})" if rec.get("username") else ""
            ct = html.escape(str(rec.get("chat_title") or "Chat"))
            when = _fmt_time(rec.get("cloned_at"))
            rest_tag = "♻️ Restored" if rec.get("restored_at") else ("🎭 Active" if st.get("is_cloned") and idx == 1 else "—")
            lines.append(
                f"<b>{idx}.</b> <a href=\"tg://user?id={uid}\">{nm}</a>{un}\n"
                f"   🆔 <code>{uid}</code> · 📍 {ct}\n"
                f"   🕒 {when} · {rest_tag}"
            )
            kb_rows.append([
                InlineKeyboardButton(
                    f"🎭 Re-Copy #{idx}: {str(rec.get('full_name') or uid)[:20]}",
                    callback_data=f"{PREFIX}cln_recopy:{uid}",
                )
            ])

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀️ Prev", callback_data=f"{PREFIX}cln_list:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ▶️", callback_data=f"{PREFIX}cln_list:{page + 1}"))
    if nav:
        kb_rows.append(nav)

    ctrl_row = [InlineKeyboardButton("♻️ Restore Original", callback_data=f"{PREFIX}cln_restore")]
    if hist:
        ctrl_row.append(InlineKeyboardButton("🗑️ Clear History", callback_data=f"{PREFIX}cln_clrhist"))
    kb_rows.append(ctrl_row)
    kb_rows.append([InlineKeyboardButton("⬅️ Back to Cloner Panel", callback_data=f"{PREFIX}cln_home")])
    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


async def clone_panel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    chat = update.effective_chat
    if not user or not msg or not chat or (not _elisha_is_owner(user.id)):
        return
    if chat.type != "private":
        return
    txt, kb = _render_cloner_home()
    await msg.reply_text(txt, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)


async def chatautomation_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    chat = update.effective_chat
    if not user or not msg or not chat or (not _elisha_is_owner(user.id)):
        return
    if chat.type != "private":
        me = await context.bot.get_me()
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("🤖 Open ChatAutomation in DM", url=f"https://t.me/{me.username}?start=chatautomation")]])
        await msg.reply_text('🤖 ChatAutomation Control Center can only be opened in Owner DM.', reply_markup=kb)
        return
    context.user_data.pop("ca_input", None)
    txt, kb = _render_home()
    await msg.reply_text(txt, reply_markup=kb, parse_mode="HTML")


async def _ca_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or (not _elisha_is_owner(user.id)):
        return
    data = q.data or ""
    if not data.startswith(PREFIX):
        return

    parts = data[len(PREFIX) :].split(":")
    act = parts[0]

    if act == "home":
        context.user_data.pop("ca_input", None)
        await _safe_answer(q)
        txt, kb = _render_home()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "master" and len(parts) == 2:
        update_config(master_state=parts[1])
        await _safe_answer(q, f"Master: {parts[1].upper()}")
        txt, kb = _render_home()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act in ("bulk", "bulklist") and len(parts) == 3:
        ctype, st = parts[1], parts[2]
        n = bulk_set_chat_state(ctype, st, include_pending=(st == "on" and ctype == "private"))
        await _safe_answer(q, f"All {ctype} -> {st.upper()} ({n})")
        txt, kb = _render_chat_list(ctype, 0) if act == "bulklist" else _render_home()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "add_group":
        await _safe_answer(q)
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("📋 Pick from My Joined Groups", callback_data=f"{PREFIX}scan_groups:0")],
            [InlineKeyboardButton("⌨️ Enter Group ID / @username", callback_data=f"{PREFIX}input:add_group_manual")],
            [InlineKeyboardButton("⬅️ Back to Control Center", callback_data=f"{PREFIX}home")],
        ])
        await _safe_edit(
            q,
            '➕ <b>ADD GROUP MANUALLY</b>\n━━━━━━━━━━━━━━━━━━\nSelect a group from your joined list below, or send a Group ID / @username:',
            kb,
        )
        raise ApplicationHandlerStop

    if act in ("scan_groups", "scan_groups_refresh"):
        force = act == "scan_groups_refresh"
        page = int(parts[1]) if (act == "scan_groups" and len(parts) == 2) else 0
        await _safe_answer(q, "Loading groups..." if force else None)
        groups = await USERBOT_BRIDGE.fetch_joined_groups(limit=50, force_refresh=force)
        context.user_data["ca_scanned_groups"] = groups
        if not groups:
            await _safe_edit(
                q,
                '⚠️ No groups were scanned (please verify Userbot connection), or enter a Group ID / @username manually.',
                InlineKeyboardMarkup([
                    [InlineKeyboardButton("⌨️ Enter Group ID / @username", callback_data=f"{PREFIX}input:add_group_manual")],
                    [InlineKeyboardButton("⬅️ Back", callback_data=f"{PREFIX}add_group")],
                ]),
            )
            raise ApplicationHandlerStop
        txt, kb = _render_scanned_groups(groups, page)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "pick_grp" and len(parts) == 2:
        idx = int(parts[1])
        groups = context.user_data.get("ca_scanned_groups") or []
        if 0 <= idx < len(groups):
            g = groups[idx]
            upsert_chat_entry(g["chat_id"], chat_type="group", title=g["title"], username=g.get("username", ""), source="manual", auto_approve=True)
            update_config(group_state="on")
            await _safe_answer(q, f"Added: {g['title'][:25]}")
            txt, kb = _render_single_chat(g["chat_id"], "group", 0)
            await _safe_edit(q, txt, kb)
        else:
            await _safe_answer(q, "List expired, tap Refresh.", show_alert=True)
        raise ApplicationHandlerStop

    if act == "test_ai":
        await _safe_answer(q, "Testing Male & Female replies...")
        t0 = time.monotonic()
        r_f, prov = await generate_owner_reply(
            chat_id=-99901, chat_type="private", sender_name="Priya", incoming_text="Hii kya kar rahe ho?", return_provider=True,
        )
        r_m = await generate_owner_reply(
            chat_id=-99902, chat_type="private", sender_name="Rahul", incoming_text="1 se 10 tak count karke batao",
        )
        dt = time.monotonic() - t0
        if r_f or r_m:
            res_msg = (
                f"✅ <b>Persona Test Ready</b> (<code>{html.escape(prov)}</code> · {dt:.1f}s)\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"👩 <b>Priya (Friendly):</b>\n<blockquote>{html.escape(r_f or '-')}</blockquote>\n"
                f"🧪 <b>Rahul (Order Test — 1 to 10):</b>\n<blockquote>{html.escape(r_m or '-')}</blockquote>"
            )
        else:
            res_msg = "❌ <b>AI Reply Failed</b> — check ELISHA AI keys."
        await context.bot.send_message(chat_id=OWNER_ID, text=res_msg, parse_mode="HTML")
        raise ApplicationHandlerStop

    if act == "cycle" and len(parts) == 2:
        key = parts[1]
        cfg = load_config()
        if key == "reply_delay_mode":
            order = ["slow", "very_slow", "normal", "instant"]
            cur = cfg.get(key, "slow")
            nv = order[(order.index(cur) + 1) % len(order)] if cur in order else "slow"
            update_config(reply_delay_mode=nv)
            await _safe_answer(q, DELAY_MODES[nv][0])
            txt, kb = _render_persona()
            await _safe_edit(q, txt, kb)
        elif key == "address_style":
            nv = "aap" if cfg.get("address_style", "tum") == "tum" else "tum"
            update_config(address_style=nv)
            await _safe_answer(q, f"Address Style: {nv.upper()}")
            txt, kb = _render_persona()
            await _safe_edit(q, txt, kb)
        elif key == "reply_engine":
            order = ["business_first", "userbot", "business"]
            cur = cfg.get(key, "business_first")
            nv = order[(order.index(cur) + 1) % len(order)] if cur in order else "business_first"
            update_config(reply_engine=nv)
            await _safe_answer(q, f"Engine: {nv}")
            txt, kb = _render_bridge()
            await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "tog" and len(parts) == 2:
        key = parts[1]
        cfg = load_config()
        nv = not bool(cfg.get(key, False))
        update_config(**{key: nv})
        await _safe_answer(q, "ON" if nv else "OFF")
        persona_keys = ("typing_action", "auto_pause_on_owner_reply", "no_bot_symbols", "avoid_bhai")
        txt, kb = _render_persona() if key in persona_keys else _render_spy()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "preset" and len(parts) == 2 and parts[1] in PERSONALITY_PRESETS:
        pk = parts[1]
        update_config(personality_preset=pk, personality=PERSONALITY_PRESETS[pk][1])
        await _safe_answer(q, PERSONALITY_PRESETS[pk][0])
        txt, kb = _render_persona()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "persona":
        context.user_data.pop("ca_input", None)
        await _safe_answer(q)
        txt, kb = _render_persona()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "spy":
        context.user_data.pop("ca_input", None)
        await _safe_answer(q)
        txt, kb = _render_spy()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "bridge":
        context.user_data.pop("ca_input", None)
        await _safe_answer(q)
        txt, kb = _render_bridge()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "list" and len(parts) >= 3:
        await _safe_answer(q)
        txt, kb = _render_chat_list(parts[1], int(parts[2]))
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "chat" and len(parts) >= 4:
        context.user_data.pop("ca_input", None)
        await _safe_answer(q)
        txt, kb = _render_single_chat(int(parts[1]), parts[2], int(parts[3]))
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cvibe" and len(parts) >= 4:
        await _safe_answer(q)
        txt, kb = _render_chat_vibe_menu(int(parts[1]), parts[2], int(parts[3]))
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cvibe_set" and len(parts) >= 5:
        cid, pk, bk, bp = int(parts[1]), parts[2], parts[3], int(parts[4])
        if pk == "reset":
            update_chat_entry(cid, custom_personality="")
            await _safe_answer(q, "Reset to Global Personality")
        elif pk in PERSONALITY_PRESETS:
            update_chat_entry(cid, custom_personality=PERSONALITY_PRESETS[pk][1])
            await _safe_answer(q, f"Set: {PERSONALITY_PRESETS[pk][0]}")
        txt, kb = _render_single_chat(cid, bk, bp)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cvibe_edit" and len(parts) >= 4:
        cid, bk, bp = int(parts[1]), parts[2], int(parts[3])
        context.user_data["ca_input"] = {"kind": "custom_personality", "cid": cid, "bk": bk, "bp": bp}
        await _safe_answer(q)
        await _safe_edit(
            q,
            "✍️ <b>CUSTOM PERSONALITY FOR THIS PERSON</b>\n\n"
            'Describe how to converse with this contact (example: <code>meri close friend hai thoda funny aur caring baat karo</code> ya <code>clear</code>).\n'
            "Send <code>/cancel</code> to abort.",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"{PREFIX}cvibe:{cid}:{bk}:{bp}")]]),
        )
        raise ApplicationHandlerStop

    if act == "appr" and len(parts) == 3:
        cid = int(parts[1])
        decision = parts[2]
        if decision == "on":
            update_chat_entry(cid, approval="approved", state="on", paused_until=0.0)
            await _safe_answer(q, "Approved & ON!")
        elif decision == "pause":
            update_chat_entry(cid, approval="approved", state="paused", paused_until=0.0)
            await _safe_answer(q, "Approved (Paused)")
        else:
            update_chat_entry(cid, approval="rejected", state="off")
            await _safe_answer(q, "Rejected")
        entry = get_chat_entry(cid)
        bkind = "private" if (entry and entry.get("chat_type") == "private") else "group"
        txt, kb = _render_single_chat(cid, bkind, 0)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "qstate" and len(parts) >= 5:
        cid, st, bk, bp = int(parts[1]), parts[2], parts[3], int(parts[4])
        ent = update_chat_entry(cid, state=st, paused_until=0.0, stopped_by_bar=False)
        if ent and ent.get("chat_type") == "private":
            asyncio.create_task(USERBOT_BRIDGE.sync_top_bar(cid, paused=(st != "on")))
        await _safe_answer(q, f"Status: {st.upper()}")
        txt, kb = _render_chat_list(bk, bp)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cstate" and len(parts) >= 5:
        cid, st, bk, bp = int(parts[1]), parts[2], parts[3], int(parts[4])
        ent = update_chat_entry(cid, state=st, paused_until=0.0, stopped_by_bar=False)
        if ent and ent.get("chat_type") == "private":
            asyncio.create_task(USERBOT_BRIDGE.sync_top_bar(cid, paused=(st != "on")))
        await _safe_answer(q, f"Status: {st.upper()}")
        txt, kb = _render_single_chat(cid, bk, bp)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "ctog" and len(parts) >= 5:
        cid, key, bk, bp = int(parts[1]), parts[2], parts[3], int(parts[4])
        it = get_chat_entry(cid)
        if it:
            if key == "anti_delete":
                update_chat_entry(cid, anti_delete=not bool(it.get("anti_delete")))
                await _safe_answer(q, "Anti-Delete updated")
            elif key == "trigger":
                nt = "all" if it.get("trigger", "mention") == "mention" else "mention"
                update_chat_entry(cid, trigger=nt)
                await _safe_answer(q, f"Trigger: {nt.upper()}")
            elif key == "gender":
                order = ["auto", "female", "male"]
                cur = it.get("gender", "auto")
                ng = order[(order.index(cur) + 1) % len(order)] if cur in order else "auto"
                update_chat_entry(cid, gender=ng)
                await _safe_answer(q, f"Gender: {ng.upper()}")
        txt, kb = _render_single_chat(cid, bk, bp)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cmem" and len(parts) >= 4:
        cid, bk, bp = int(parts[1]), parts[2], int(parts[3])
        clear_memory(cid)
        await _safe_answer(q, "Memory cleared!")
        txt, kb = _render_single_chat(cid, bk, bp)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cdel" and len(parts) >= 4:
        cid, bk, bp = int(parts[1]), parts[2], int(parts[3])
        delete_chat_entry(cid)
        await _safe_answer(q, "Removed!")
        txt, kb = _render_chat_list(bk, bp)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cnote" and len(parts) >= 4:
        cid, bk, bp = int(parts[1]), parts[2], int(parts[3])
        context.user_data["ca_input"] = {"kind": "custom_note", "cid": cid, "bk": bk, "bp": bp}
        await _safe_answer(q)
        await _safe_edit(
            q,
            '📝 <b>SET CUSTOM NOTE</b>\n\nSend a special instruction (or <code>clear</code> / <code>/cancel</code>):',
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"{PREFIX}chat:{cid}:{bk}:{bp}")]]),
        )
        raise ApplicationHandlerStop

    if act == "input" and len(parts) == 2:
        kind = parts[1]
        context.user_data["ca_input"] = {"kind": kind}
        await _safe_answer(q)
        prompts = {
            "owner_name": '✏️ <b>SET YOUR NAME</b>\n\nSend your display name (or <code>/cancel</code>):',
            "personality": '✍️ <b>SET GLOBAL PERSONALITY</b>\n\nDescribe your global persona (or <code>/cancel</code>):',
            "add_group_manual": '➕ <b>ADD GROUP MANUALLY</b>\n\nGroup ID (<code>-100...</code>), <code>@username</code>, or invite link (or <code>/cancel</code>):',
        }
        back_cb = f"{PREFIX}add_group" if kind == "add_group_manual" else f"{PREFIX}persona"
        await _safe_edit(q, prompts.get(kind, "Send value:"), InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=back_cb)]]))
        raise ApplicationHandlerStop

    if act == "ub_start":
        await _safe_answer(q, "Starting bridge...")
        update_config(userbot_enabled=True)
        ok = await USERBOT_BRIDGE.start_if_configured(context.bot)
        txt, kb = _render_bridge()
        note = "✅ Bridge started!\n\n" if ok else '⚠️ Session missing — please connect first.\n\n'
        await _safe_edit(q, note + txt, kb)
        raise ApplicationHandlerStop

    if act == "ub_stop":
        await USERBOT_BRIDGE.stop()
        update_config(userbot_enabled=False)
        await _safe_answer(q, "Bridge stopped")
        txt, kb = _render_bridge()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "ub_logout":
        await USERBOT_BRIDGE.disconnect_and_clear()
        await _safe_answer(q, "Session cleared")
        txt, kb = _render_bridge()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "ub_login":
        await _safe_answer(q)
        cfg = load_config()
        env_id = str(cfg.get("userbot_api_id") or os.getenv("TELEGRAM_API_ID") or os.getenv("API_ID") or "").strip()
        env_hash = str(cfg.get("userbot_api_hash") or os.getenv("TELEGRAM_API_HASH") or os.getenv("API_HASH") or "").strip()
        if env_id.isdigit() and env_hash:
            context.user_data["ca_input"] = {"kind": "ub_phone", "api_id": int(env_id), "api_hash": env_hash}
            await _safe_edit(
                q,
                '📱 <b>USERBOT LOGIN</b>\n\nSend your <b>Phone Number</b> with country code (e.g., <code>+919876543210</code>):',
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"{PREFIX}bridge")]]),
            )
        else:
            context.user_data["ca_input"] = {"kind": "ub_api_id"}
            await _safe_edit(
                q,
                '🔑 <b>USERBOT LOGIN (Step 1/3)</b>\n\nSend your <b>API_ID</b> from <code>my.telegram.org</code>:',
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"{PREFIX}bridge")]]),
            )
        raise ApplicationHandlerStop

    # ── ELISHA_PROFILE_CLONER_V122 DM CONTROLS ──
    if act == "cln_home":
        await _safe_answer(q)
        txt, kb = _render_cloner_home()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cln_tog":
        from app.services.profile_clone_pro import load_clone_state, update_clone_settings
        cur = bool(load_clone_state().get("enabled", True))
        update_clone_settings(enabled=(not cur))
        await _safe_answer(q, f"Profile Cloner: {'ON 🟢' if not cur else 'OFF 🔴'}")
        txt, kb = _render_cloner_home()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cln_opts":
        await _safe_answer(q)
        txt, kb = _render_cloner_options()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cln_opt" and len(parts) == 2:
        from app.services.profile_clone_pro import load_clone_state, update_clone_settings
        opt_k = parts[1]
        cur_v = bool(load_clone_state().get(opt_k, True))
        update_clone_settings(**{opt_k: (not cur_v)})
        await _safe_answer(q, f"{opt_k}: {'ON' if not cur_v else 'OFF'}")
        txt, kb = _render_cloner_options()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cln_list":
        pg = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        await _safe_answer(q)
        txt, kb = _render_cloner_history(pg)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cln_clrhist":
        from app.services.profile_clone_pro import clear_clone_history
        n_del = clear_clone_history()
        await _safe_answer(q, f"Cleared {n_del} history record(s).", show_alert=True)
        txt, kb = _render_cloner_history(0)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cln_snap":
        if not USERBOT_BRIDGE.running or not USERBOT_BRIDGE.client:
            await _safe_answer(q, "⚠️ Userbot is not connected. Connect it in Userbot & Engine first.", show_alert=True)
            raise ApplicationHandlerStop
        from app.services.profile_clone_pro import capture_original_backup
        ok_b, msg_b = await capture_original_backup(USERBOT_BRIDGE.client, force=True)
        await _safe_answer(q, ("✅ " if ok_b else "⚠️ ") + msg_b, show_alert=True)
        txt, kb = _render_cloner_home(note=("✅ <b>Original backup updated!</b>" if ok_b else f"⚠️ <i>{html.escape(msg_b)}</i>"))
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cln_restore":
        if not USERBOT_BRIDGE.running or not USERBOT_BRIDGE.client:
            await _safe_answer(q, "⚠️ Userbot is not connected.", show_alert=True)
            raise ApplicationHandlerStop
        from app.services.profile_clone_pro import restore_original_profile
        await _safe_answer(q, "♻️ Restoring your original profile…")
        ok_r, msg_r, _ = await restore_original_profile(USERBOT_BRIDGE.client)
        txt, kb = _render_cloner_home(
            note=(f"✅ <b>{html.escape(msg_r)}</b>" if ok_r else f"⚠️ <b>{html.escape(msg_r)}</b>")
        )
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cln_recopy" and len(parts) == 2 and parts[1].lstrip("-").isdigit():
        if not USERBOT_BRIDGE.running or not USERBOT_BRIDGE.client:
            await _safe_answer(q, "⚠️ Userbot is not connected.", show_alert=True)
            raise ApplicationHandlerStop
        from app.services.profile_clone_pro import clone_target_profile
        uid_t = int(parts[1])
        await _safe_answer(q, "🎭 Re-copying profile via Userbot…")
        ok_rc, msg_rc, _ = await clone_target_profile(
            USERBOT_BRIDGE.client,
            uid_t,
            chat_id=0,
            chat_title="DM History Re-Copy",
            source="dm_recopy",
        )
        txt, kb = _render_cloner_home(
            note=(f"✅ <b>{html.escape(msg_rc)}</b>" if ok_rc else f"⚠️ <b>{html.escape(msg_rc)}</b>")
        )
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    # ── ELISHA_CA_GROUP_PURGE_V123 DM CONTROLS ──
    if act == "prg_home":
        await _safe_answer(q)
        txt, kb = _render_purge_home()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "prg_tog":
        from app.services.chatautomation_purge_pro import load_purge_state, update_purge_settings
        cur = bool(load_purge_state().get("enabled", True))
        update_purge_settings(enabled=(not cur))
        await _safe_answer(q, f"Group Purge: {'ON 🟢' if not cur else 'OFF 🔴'}")
        txt, kb = _render_purge_home()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "prg_opt" and len(parts) == 2:
        from app.services.chatautomation_purge_pro import load_purge_state, update_purge_settings
        ok_k = parts[1]
        cur_v = bool(load_purge_state().get(ok_k, True))
        update_purge_settings(**{ok_k: (not cur_v)})
        await _safe_answer(q, f"{ok_k}: {'ON' if not cur_v else 'OFF'}")
        txt, kb = _render_purge_home()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "prg_list":
        pg = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        await _safe_answer(q)
        txt, kb = _render_purge_history(pg)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "prg_clrhist":
        from app.services.chatautomation_purge_pro import clear_purge_history
        n_d = clear_purge_history()
        await _safe_answer(q, f"Cleared {n_d} purge log(s).", show_alert=True)
        txt, kb = _render_purge_history(0)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "prg_stopall":
        from app.services.chatautomation_purge_pro import stop_all_purge_jobs
        n_s = stop_all_purge_jobs()
        await _safe_answer(q, f"Stopped {n_s} active purge job(s)." if n_s else "No active purge jobs.", show_alert=True)
        txt, kb = _render_purge_home()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "prg_stop" and len(parts) == 2 and parts[1].lstrip("-").isdigit():
        from app.services.chatautomation_purge_pro import stop_purge_job
        stopped = stop_purge_job(int(parts[1]))
        await _safe_answer(q, "🛑 Stopping purge…" if stopped else "ℹ️ Already finished.", show_alert=True)
        raise ApplicationHandlerStop

    if act == "prg_groups":
        if not USERBOT_BRIDGE.running or not USERBOT_BRIDGE.client:
            await _safe_answer(q, "⚠️ Userbot is not connected. Connect it in Userbot & Engine first.", show_alert=True)
            raise ApplicationHandlerStop
        pg = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        await _safe_answer(q, "Loading joined groups…")
        groups = await USERBOT_BRIDGE.fetch_joined_groups(limit=60, force_refresh=(pg == 0))
        context.user_data["ca_prg_groups"] = groups
        if not groups:
            await _safe_edit(q, "⚠️ No joined groups found on your Userbot account.", InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data=f"{PREFIX}prg_home")]]))
            raise ApplicationHandlerStop
        txt, kb = _render_purge_group_picker(groups, pg)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "prg_gpick" and len(parts) == 2 and parts[1].lstrip("-").isdigit():
        gid = int(parts[1])
        groups = context.user_data.get("ca_prg_groups") or []
        gtitle = next((str(g.get("title") or f"Group {gid}") for g in groups if int(g.get("chat_id", 0)) == gid), f"Group {gid}")
        await _safe_answer(q)
        txt, kb = _render_purge_group_actions(gid, gtitle)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "prg_askall" and len(parts) == 2 and parts[1].lstrip("-").isdigit():
        gid = int(parts[1])
        groups = context.user_data.get("ca_prg_groups") or []
        gtitle = next((str(g.get("title") or f"Group {gid}") for g in groups if int(g.get("chat_id", 0)) == gid), f"Group {gid}")
        await _safe_answer(q)
        kb_cfm = InlineKeyboardMarkup([
            [InlineKeyboardButton("💥 YES, DELETE ALL MESSAGES", callback_data=f"{PREFIX}prg_run:{gid}:all")],
            [InlineKeyboardButton("❌ Cancel", callback_data=f"{PREFIX}prg_gpick:{gid}")],
        ])
        await _safe_edit(
            q,
            f"⚠️ <b>CONFIRM FULL GROUP PURGE</b>\n━━━━━━━━━━━━━━━━━━\n"
            f"Are you sure you want to delete <b>ALL messages</b> in <b>{html.escape(gtitle)}</b>?\n"
            "<i>(Pinned messages remain protected if Protect Pinned is ON.)</i>",
            kb_cfm,
        )
        raise ApplicationHandlerStop

    if act == "prg_run" and len(parts) == 3 and parts[1].lstrip("-").isdigit():
        if not USERBOT_BRIDGE.running or not USERBOT_BRIDGE.client:
            await _safe_answer(q, "⚠️ Userbot is not connected.", show_alert=True)
            raise ApplicationHandlerStop
        from app.services.chatautomation_purge_pro import parse_purge_command, run_group_purge
        gid = int(parts[1])
        spec = parts[2].lower()
        cmd_str = "/delete all" if spec == "all" else (f"/delete old {spec[4:]}" if spec.startswith("old_") else f"/delete {spec}")
        plan = parse_purge_command(cmd_str)
        if not plan:
            await _safe_answer(q, "Invalid purge mode.", show_alert=True)
            raise ApplicationHandlerStop
        plan["force_whole_group"] = True
        groups = context.user_data.get("ca_prg_groups") or []
        gtitle = next((str(g.get("title") or f"Group {gid}") for g in groups if int(g.get("chat_id", 0)) == gid), f"Group {gid}")
        await _safe_answer(q, f"🧹 Starting {plan['label']} purge…")
        asyncio.create_task(
            run_group_purge(
                USERBOT_BRIDGE.client,
                context.bot,
                chat_id=gid,
                chat_title=gtitle,
                plan=plan,
            ),
            name=f"ca-dm-purge-{gid}",
        )
        txt, kb = _render_purge_home(note=f"🚀 <b>Started {html.escape(plan['label'])} purge</b> in <b>{html.escape(gtitle)}</b> — check live progress DM!")
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop


async def _ca_cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    if not user or (not _elisha_is_owner(user.id)) or not msg:
        return
    if not context.user_data.pop("ca_input", None):
        return
    txt, kb = _render_home()
    await msg.reply_text("❌ <b>Cancelled — no changes made.</b>\n\n" + txt, reply_markup=kb, parse_mode="HTML")
    raise ApplicationHandlerStop


async def _ca_owner_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    if not user or (not _elisha_is_owner(user.id)) or not msg or not msg.text:
        return
    state = context.user_data.get("ca_input")
    if not isinstance(state, dict):
        return
    raw = msg.text.strip()
    kind = state.get("kind")

    if kind == "add_group_manual":
        wait = await msg.reply_text("⏳ Resolving group...")
        resolved = await USERBOT_BRIDGE.resolve_group(raw)
        if not resolved:
            try:
                target: Any = int(raw) if raw.lstrip("-").isdigit() else raw
                ch = await context.bot.get_chat(target)
                resolved = (int(ch.id), ch.title or f"Group {ch.id}", ch.username or "")
            except Exception:
                resolved = None
        if not resolved:
            if raw.lstrip("-").isdigit() and raw.startswith("-"):
                resolved = (int(raw), f"Group {raw}", "")
            else:
                await wait.edit_text('❌ Please send a valid <code>-100...</code> Group ID or <code>@username</code> (ya /cancel).', parse_mode="HTML")
                raise ApplicationHandlerStop
        cid, title, uname = resolved
        upsert_chat_entry(cid, chat_type="group", title=title, username=uname, source="manual", auto_approve=True)
        update_config(group_state="on")
        context.user_data.pop("ca_input", None)
        txt, kb = _render_single_chat(cid, "group", 0)
        await wait.edit_text("✅ <b>Group Added &amp; ON!</b>\n\n" + txt, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "owner_name":
        update_config(owner_name=raw[:40])
        context.user_data.pop("ca_input", None)
        txt, kb = _render_persona()
        await msg.reply_text("✅ <b>Name updated!</b>\n\n" + txt, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "personality":
        update_config(personality=raw[:1200], personality_preset="custom")
        context.user_data.pop("ca_input", None)
        txt, kb = _render_persona()
        await msg.reply_text("✅ <b>Global Personality updated!</b>\n\n" + txt, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "custom_personality":
        cid, bk, bp = int(state["cid"]), state["bk"], int(state["bp"])
        val = "" if raw.lower() in ("clear", "none", "off", "reset", "-") else raw[:700]
        update_chat_entry(cid, custom_personality=val)
        context.user_data.pop("ca_input", None)
        txt, kb = _render_single_chat(cid, bk, bp)
        await msg.reply_text("✅ <b>Personal Vibe saved!</b>\n\n" + txt, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "custom_note":
        cid, bk, bp = int(state["cid"]), state["bk"], int(state["bp"])
        val = "" if raw.lower() in ("clear", "none", "off", "-") else raw[:300]
        update_chat_entry(cid, custom_note=val)
        context.user_data.pop("ca_input", None)
        txt, kb = _render_single_chat(cid, bk, bp)
        await msg.reply_text("✅ <b>Note updated!</b>\n\n" + txt, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "ub_api_id":
        if not raw.isdigit():
            await msg.reply_text('❌ Please send a valid numeric <b>API_ID</b> (ya /cancel).', parse_mode="HTML")
            raise ApplicationHandlerStop
        state["api_id"] = int(raw)
        state["kind"] = "ub_api_hash"
        await msg.reply_text('🔑 <b>Step 2/3:</b> Now send your <b>API_HASH</b>:', parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "ub_api_hash":
        state["api_hash"] = raw
        state["kind"] = "ub_phone"
        await msg.reply_text('📱 <b>Step 3/3:</b> Now send your <b>Phone Number</b> (e.g. <code>+919876543210</code>):', parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "ub_phone":
        wait = await msg.reply_text("⏳ Sending OTP...")
        ok, res = await USERBOT_BRIDGE.begin_login(int(state["api_id"]), state["api_hash"], raw)
        if not ok:
            context.user_data.pop("ca_input", None)
            await wait.edit_text(res, parse_mode="HTML")
            raise ApplicationHandlerStop
        state["kind"] = "ub_code"
        await wait.edit_text(res, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "ub_code":
        wait = await msg.reply_text("⏳ Verifying OTP...")
        ok, res, need_2fa = await USERBOT_BRIDGE.submit_code(raw, context.bot)
        if need_2fa:
            state["kind"] = "ub_2fa"
            await wait.edit_text(res, parse_mode="HTML")
            raise ApplicationHandlerStop
        context.user_data.pop("ca_input", None)
        txt, kb = _render_bridge()
        await wait.edit_text(res + "\n\n" + txt, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "ub_2fa":
        wait = await msg.reply_text("⏳ Verifying 2FA...")
        ok, res = await USERBOT_BRIDGE.submit_2fa(raw, context.bot)
        context.user_data.pop("ca_input", None)
        txt, kb = _render_bridge()
        await wait.edit_text(res + "\n\n" + txt, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop


# ==============================================================================
# INSTANT DM APPROVAL + GROUP AUTO-REPLY (BOT MODE)
# ==============================================================================
async def _send_bot_approval_card(bot, entry: dict[str, Any], source_label: str) -> None:
    cid = entry["chat_id"]
    badge = "👤 Private Business Chat" if entry["chat_type"] == "private" else "👥 Group"
    uname = f" (@{entry['username']})" if entry.get("username") else ""
    text = (
        "🔔 <b>CHATAUTOMATION APPROVAL REQUEST</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Type:</b> {badge}\n"
        f"• <b>Name:</b> <b>{html.escape(entry['title'])}</b>{html.escape(uname)}\n"
        f"• <b>Chat ID:</b> <code>{cid}</code>\n"
        f"• <b>Source:</b> {html.escape(source_label)}\n\n"
        'Approve ChatAutomation for this chat?'
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Approve & ON", callback_data=f"{PREFIX}appr:{cid}:on"),
            InlineKeyboardButton("⏸️ Approve Paused", callback_data=f"{PREFIX}appr:{cid}:pause"),
        ],
        [InlineKeyboardButton("❌ Reject / Ignore", callback_data=f"{PREFIX}appr:{cid}:reject")],
    ])
    try:
        await bot.send_message(chat_id=OWNER_ID, text=text, reply_markup=kb, parse_mode="HTML")
    except Exception:
        pass


async def _on_bot_added_to_group(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    mcm = update.my_chat_member
    chat = update.effective_chat
    if not mcm or not chat or chat.type not in ("group", "supergroup"):
        return
    old_st = getattr(mcm.old_chat_member, "status", None)
    new_st = getattr(mcm.new_chat_member, "status", None)
    was_out = old_st in (ChatMemberStatus.LEFT, ChatMemberStatus.BANNED, None)
    now_in = new_st in (ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR)
    if not (was_out and now_in):
        return
    entry, is_new = upsert_chat_entry(chat.id, chat_type="group", title=chat.title or f"Group {chat.id}", username=chat.username or "", source="bot")
    if is_new or entry.get("approval") == "pending":
        await _send_bot_approval_card(context.bot, entry, "Bot Added to Group")


async def _on_group_message_bot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if USERBOT_BRIDGE.running:
        return
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user or user.is_bot or not msg.text or chat.type not in ("group", "supergroup"):
        return
    entry = get_chat_entry(chat.id)
    if not entry:
        return
    active, _ = is_auto_reply_active(chat.id, "group")
    if not active:
        return
    cfg = load_config()
    text_in = msg.text.strip()
    if entry.get("trigger", "mention") == "mention":
        me = await context.bot.get_me()
        replied_to_bot = bool(msg.reply_to_message and msg.reply_to_message.from_user and msg.reply_to_message.from_user.id == me.id)
        mentioned = bool(me.username and f"@{me.username.lower()}" in text_in.lower())
        owner_nm = (cfg.get("owner_name") or "").strip().lower()
        named = bool(owner_nm and len(owner_nm) >= 3 and owner_nm in text_in.lower())
        if not (replied_to_bot or mentioned or named):
            return

    sender_name = user.first_name or "Member"
    tkey = make_thread_key(chat.id, "group", user.id)
    dmin, _ = get_delay_bounds(cfg.get("reply_delay_mode", "slow"))
    debounce = 0.25 if dmin < 1.0 else (1.5 if dmin < 5.0 else 2.5)

    async def _run_group_batch(batch: list[dict[str, Any]]) -> None:
        latest = batch[-1]
        combined = "\n".join(x["text"] for x in batch if x["text"]).strip()
        if not combined:
            return
        live_cfg = load_config()
        live_entry = get_chat_entry(chat.id) or entry
        still_active, _ = is_auto_reply_active(chat.id, "group")
        if not still_active:
            return
        ldmin, ldmax = get_delay_bounds(live_cfg.get("reply_delay_mode", "slow"))
        target_delay = max(0.0, random.uniform(ldmin, ldmax) - debounce)
        t0 = time.monotonic()
        if live_cfg.get("typing_action", True):
            try:
                await context.bot.send_chat_action(chat_id=chat.id, action=ChatAction.TYPING)
            except Exception:
                pass
        reply_text = await generate_owner_reply(
            chat_id=chat.id,
            chat_type="group",
            sender_id=int(latest["sender_id"]),
            sender_name=latest["sender_name"],
            sender_username=latest["sender_uname"],
            incoming_text=combined,
            chat_title=chat.title or "Group",
            custom_note=live_entry.get("custom_note", ""),
            custom_personality=live_entry.get("custom_personality", ""),
            gender_override="auto",
            thread_key=tkey,
        )
        if not reply_text:
            return
        rem = target_delay - (time.monotonic() - t0)
        if rem > 0.1:
            await asyncio.sleep(rem)
        still_active, _ = is_auto_reply_active(chat.id, "group")
        if not still_active:
            return
        await latest["msg"].reply_text(reply_text)
        append_memory(chat.id, "user", combined, sender_name=latest["sender_name"], thread_key=tkey)
        append_memory(chat.id, "assistant", reply_text, thread_key=tkey)

    TURN_BROKER.enqueue(
        tkey,
        {
            "text": text_in,
            "sender_id": user.id,
            "sender_name": sender_name,
            "sender_uname": user.username or "",
            "msg": msg,
        },
        _run_group_batch,
        debounce_sec=debounce,
    )


# ==============================================================================
# TELEGRAM BUSINESS API ROUTER (Natural Slow Read->Type->Reply)
# ==============================================================================
async def _business_update_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if (
        update.business_connection is None
        and update.business_message is None
        and update.edited_business_message is None
        and update.deleted_business_messages is None
    ):
        return

    me_id = getattr(context.bot, "id", None)

    if update.business_connection is not None:
        bc = update.business_connection
        cfg = load_config()
        conns = dict(cfg.get("business_connections") or {})
        conns[bc.id] = {"user_id": bc.user.id, "is_enabled": bool(bc.is_enabled), "can_reply": bool(getattr(bc, "can_reply", True))}
        update_config(business_connections=conns)
        status = "🟢 Connected" if bc.is_enabled else "🔴 Disconnected"
        try:
            await context.bot.send_message(
                chat_id=OWNER_ID,
                text=f"💼 <b>Telegram Business Chatbot {status}</b>\nAccount: {html.escape(bc.user.first_name or 'Owner')}",
                parse_mode="HTML",
            )
        except Exception:
            pass
        return

    if update.deleted_business_messages is not None:
        dbm = update.deleted_business_messages
        if me_id and dbm.chat.id == me_id:
            return
        cfg = load_config()
        if not cfg.get("anti_delete_private", True) or USERBOT_BRIDGE.running:
            return
        rows = pop_cached_messages("business", list(dbm.message_ids), chat_id=dbm.chat.id)
        for row in rows:
            entry = get_chat_entry(int(row["chat_id"]))
            if entry and not entry.get("anti_delete", True):
                continue
            txt = (row.get("text") or "").strip() or "(No text)"
            alert = (
                "🗑️ <b>DELETED BUSINESS DM CAUGHT!</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"• <b>From:</b> {html.escape(row.get('sender_name') or 'User')}\n"
                f"• <b>Sent At:</b> {_fmt_time(row.get('created_at'))}\n\n"
                f"💬 <b>Deleted Message:</b>\n<blockquote>{html.escape(txt[:3200])}</blockquote>"
            )
            try:
                await context.bot.send_message(chat_id=OWNER_ID, text=alert, parse_mode="HTML")
            except Exception:
                pass
        return

    if update.edited_business_message is not None:
        bm = update.edited_business_message
        if not bm.from_user or bm.from_user.is_bot or _elisha_is_owner(bm.from_user.id):
            return
        if me_id and (bm.from_user.id == me_id or bm.chat.id == me_id):
            return
        cfg = load_config()
        if not cfg.get("log_edited_private", False) or USERBOT_BRIDGE.running:
            return
        old = get_cached_message("business", bm.chat.id, bm.message_id)
        new_txt = (bm.text or bm.caption or "").strip()
        if old and (old.get("text") or "").strip() != new_txt:
            cache_message(
                source="business",
                chat_id=bm.chat.id,
                msg_id=bm.message_id,
                sender_id=bm.from_user.id,
                sender_name=bm.from_user.first_name or "User",
                chat_title=bm.chat.first_name or "Private",
                chat_type="private",
                text=new_txt,
            )
            try:
                await context.bot.send_message(
                    chat_id=OWNER_ID,
                    text=(
                        f"✏️ <b>EDITED BUSINESS DM</b> ({html.escape(bm.from_user.first_name or 'User')})\n"
                        f"<b>Before:</b> <blockquote>{html.escape((old.get('text') or '')[:1400])}</blockquote>\n"
                        f"<b>After:</b> <blockquote>{html.escape(new_txt[:1400])}</blockquote>"
                    ),
                    parse_mode="HTML",
                )
            except Exception:
                pass
        raise ApplicationHandlerStop

    bm = update.business_message
    if bm is None or bm.from_user is None:
        return
    if bm.from_user.is_bot or (me_id and (bm.from_user.id == me_id or bm.chat.id == me_id)):
        raise ApplicationHandlerStop

    chat_id = bm.chat.id
    bc_id = bm.business_connection_id
    cfg = load_config()

    if _elisha_is_owner(bm.from_user.id):
        if cfg.get("auto_pause_on_owner_reply", True):
            mins = max(1, int(cfg.get("auto_pause_minutes", 15)))
            update_chat_entry(chat_id, paused_until=time.time() + mins * 60)
        if bm.text:
            append_memory(chat_id, "assistant", bm.text.strip(), thread_key=make_thread_key(chat_id, "private"))
        raise ApplicationHandlerStop

    sender_name = bm.from_user.first_name or "User"
    sender_uname = bm.from_user.username or ""
    txt_in = (bm.text or bm.caption or "").strip()

    cache_message(
        source="business",
        chat_id=chat_id,
        msg_id=bm.message_id,
        sender_id=bm.from_user.id,
        sender_name=sender_name,
        chat_title=sender_name,
        chat_type="private",
        text=txt_in,
    )

    # Record that Telegram Business delivered this message (proves top bar is ACTIVE, not Stopped)
    record_business_delivery(chat_id, bm.message_id)

    entry, is_new = upsert_chat_entry(
        chat_id,
        chat_type="private",
        title=sender_name,
        username=sender_uname,
        source="business",
        business_connection_id=bc_id,
    )
    # If this chat was previously auto-stopped via top Stop bar and Business is delivering again -> user resumed it!
    if entry.get("stopped_by_bar") and entry.get("state") == "off":
        entry = update_chat_entry(chat_id, state="on", paused_until=0.0, stopped_by_bar=False) or entry
    if is_new and entry.get("approval") == "pending":
        if cfg.get("private_state") != "on":
            await _send_bot_approval_card(context.bot, entry, "Telegram Business DM")
            return

    if not txt_in:
        raise ApplicationHandlerStop

    engine = cfg.get("reply_engine", "business_first")
    if engine == "userbot" and USERBOT_BRIDGE.running:
        raise ApplicationHandlerStop

    active, _ = is_auto_reply_active(chat_id, "private")
    if not active:
        raise ApplicationHandlerStop

    if not mark_message_handled(chat_id, bm.message_id):
        return

    # Strict sequential private DM queue (coalesces rapid bursts like "Hii" + "Kaise ho" into 1 clean reply!)
    tkey = make_thread_key(chat_id, "private")
    dmin, _ = get_delay_bounds(cfg.get("reply_delay_mode", "slow"))
    debounce = 0.25 if dmin < 1.0 else (1.5 if dmin < 5.0 else 2.6)

    async def _run_biz_batch(batch: list[dict[str, Any]]) -> None:
        latest = batch[-1]
        combined = "\n".join(x["text"] for x in batch if x["text"]).strip()
        if not combined:
            return
        live_cfg = load_config()
        live_entry = get_chat_entry(chat_id) or entry
        still_active, _ = is_auto_reply_active(chat_id, "private")
        if not still_active:
            return

        ldmin, ldmax = get_delay_bounds(live_cfg.get("reply_delay_mode", "slow"))
        total_delay = max(0.0, random.uniform(ldmin, ldmax) - debounce)
        pre_seen_wait = min(2.5, total_delay * 0.3) if total_delay >= 2.0 else 0.0
        t0 = time.monotonic()

        if pre_seen_wait > 0.15:
            await asyncio.sleep(pre_seen_wait)

        still_active, _ = is_auto_reply_active(chat_id, "private")
        if not still_active:
            return

        if live_cfg.get("auto_read_seen", True):
            async def _do_seen(mid: int, b_id: str | None):
                ok = False
                try:
                    if hasattr(context.bot, "read_business_message"):
                        await context.bot.read_business_message(business_connection_id=b_id, chat_id=chat_id, message_id=mid)
                        ok = True
                except Exception:
                    pass
                if not ok:
                    await USERBOT_BRIDGE.mark_seen(chat_id, mid)
            asyncio.create_task(_do_seen(int(latest["msg_id"]), latest["bc_id"]))

        if live_cfg.get("typing_action", True):
            try:
                await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING, business_connection_id=latest["bc_id"])
            except Exception:
                pass

        reply_text = await generate_owner_reply(
            chat_id=chat_id,
            chat_type="private",
            sender_id=int(latest["sender_id"]),
            sender_name=latest["sender_name"],
            sender_username=latest["sender_uname"],
            incoming_text=combined,
            custom_note=live_entry.get("custom_note", ""),
            custom_personality=live_entry.get("custom_personality", ""),
            gender_override=live_entry.get("gender", "auto"),
            thread_key=tkey,
        )
        if not reply_text:
            return

        rem = total_delay - (time.monotonic() - t0)
        if rem > 0.1:
            await asyncio.sleep(rem)

        still_active, _ = is_auto_reply_active(chat_id, "private")
        if not still_active:
            return

        await context.bot.send_message(chat_id=chat_id, text=reply_text, business_connection_id=latest["bc_id"])
        append_memory(chat_id, "user", combined, sender_name=latest["sender_name"], thread_key=tkey)
        append_memory(chat_id, "assistant", reply_text, thread_key=tkey)

    TURN_BROKER.enqueue(
        tkey,
        {
            "text": txt_in,
            "msg_id": bm.message_id,
            "bc_id": bc_id,
            "sender_id": bm.from_user.id,
            "sender_name": sender_name,
            "sender_uname": sender_uname,
        },
        _run_biz_batch,
        debounce_sec=debounce,
    )
    # ELISHA_BIZ_STOP_PROPAGATION_V88_1: Prevent ANY downstream Bot-DM handler from double-replying on personal Business DMs!
    raise ApplicationHandlerStop


def register_chatautomation_handlers(application) -> None:
    application.add_handler(CommandHandler("chatautomation", chatautomation_command), group=-58)
    application.add_handler(CommandHandler(["clone", "profileclone"], clone_panel_command), group=-58)
    application.add_handler(CommandHandler(["capurge", "delpanel"], capurge_panel_command), group=-58)
    application.add_handler(CallbackQueryHandler(_ca_callback, pattern=r"^ca:"), group=-58)
    application.add_handler(
        CommandHandler("cancel", _ca_cancel_cmd, filters=filters.ChatType.PRIVATE & filters.User(_elisha_get_owner_ids())),
        group=-58,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND & filters.User(_elisha_get_owner_ids()),
            _ca_owner_text_input,
        ),
        group=-58,
    )
    application.add_handler(
        ChatMemberHandler(_on_bot_added_to_group, ChatMemberHandler.MY_CHAT_MEMBER),
        group=-55,
    )
    application.add_handler(TypeHandler(Update, _business_update_router), group=-55)
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & filters.TEXT & ~filters.COMMAND,
            _on_group_message_bot,
        ),
        group=42,
    )

