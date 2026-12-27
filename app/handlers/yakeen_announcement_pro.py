"""app/handlers/yakeen_announcement_pro.py — Ultra-Pro DM Control Center for /yakeenannouncement.

Accessible from:
  1. Owner DM -> /menu -> 📢 Yakeen Announcer
  2. Owner DM -> /yakeenannouncement

Uses dedicated callback prefix `ykpro:` and dynamically picks free PTB handler groups
(zero overlap with existing handlers).
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import contextlib
import html
import os
import re
import time
from typing import Any

from sqlalchemy import select
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.db.session import SessionLocal
from app.models.group import Group
from app.services import yakeen_announcement_scheduler as yas

OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
OWNER_IDS = _elisha_get_owner_ids()
HTML = ParseMode.HTML

_WIZ: dict[int, dict[str, Any]] = {}
_WIZ_TTL = 15 * 60

_TIME_PRESETS = ["07:00", "08:00", "09:00", "12:00", "17:00", "20:00", "21:00", "22:00"]
_BATCH_KEYS = ["auto", "yakeen", "nrts", "yakeen3", "yakeen4", "abhiyaan700"]


async def _fetch_registered_groups() -> list[dict[str, Any]]:
    try:
        async with SessionLocal() as s:
            res = await s.execute(
                select(
                    Group.id,
                    Group.title,
                    Group.yakeen_announcement_thread_id,
                    Group.yakeen_announcement_enabled,
                )
                .where(Group.yakeen_announcement_thread_id.is_not(None))
                .order_by(Group.title.asc())
            )
            return [dict(r._mapping) for r in res.all()]
    except Exception:
        return []


async def _build_home_screen(note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    cfg = yas.load_yakeen_config()
    groups = await _fetch_registered_groups()
    active_groups = [g for g in groups if g.get("yakeen_announcement_enabled")]

    times_disp = ", ".join(yas.fmt_12h(t) for t in cfg.get("times", []))
    nxt = yas.get_next_scheduled_slot(cfg)
    nxt_disp = nxt.strftime("%d %b, %I:%M %p IST") if nxt else "Paused"

    def_batch = cfg.get("default_batch", "auto")
    def_lbl = yas.BATCH_META.get(def_batch, ("Auto", None))[0]
    theme_lbl = "👑 Royal Pro" if cfg.get("ui_theme") == "royal" else "📄 Classic"
    exp_lbl = "ON" if cfg.get("expandable_syllabus", True) else "OFF"
    pin_lbl = "ON" if cfg.get("auto_pin", False) else "OFF"
    st_badge = "🟢 ACTIVE" if cfg.get("enabled", True) else "🔴 PAUSED"

    last_at = cfg.get("last_sent_at") or "Never"
    last_b = cfg.get("last_sent_batch") or "—"
    last_c = cfg.get("last_sent_count") or 0

    lines = [
        "╭━━━━━━━━━━━━━━━━━━━━━━╮",
        "  📢 <b>YAKEEN ANNOUNCER PRO</b>  ",
        "╰━━━━━━━━━━━━━━━━━━━━━━╯",
        f"⚡ <b>Scheduler:</b> {st_badge}  |  🎨 <b>UI:</b> {theme_lbl}",
        "",
        "<blockquote>"
        f"⏰ <b>Daily Slots (IST):</b> <code>{html.escape(times_disp)}</code>\n"
        f"🔔 <b>Next Auto-Send:</b> <code>{html.escape(nxt_disp)}</code>\n"
        f"🎯 <b>Default Batch:</b> <code>{html.escape(def_lbl)}</code>\n"
        f"🏘️ <b>Active Topics:</b> <code>{len(active_groups)}/{len(groups)}</code>  |  📌 <b>Auto-Pin:</b> <code>{pin_lbl}</code>\n"
        f"📦 <b>Last Broadcast:</b> <code>{html.escape(str(last_at))}</code> ({html.escape(str(last_b))}, {last_c} grp)"
        "</blockquote>",
    ]
    if cfg.get("custom_footer"):
        lines.append(f"✍️ <b>Custom Footer:</b> <i>{html.escape(cfg['custom_footer'][:60])}</i>")
    if note:
        lines.append(f"\n{note}")

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🚀 Send Now (All)", callback_data="ykpro:send_now"),
            InlineKeyboardButton("🎯 Send Specific Batch", callback_data="ykpro:batch_pick"),
        ],
        [
            InlineKeyboardButton("⏰ Schedule Times", callback_data="ykpro:times"),
            InlineKeyboardButton(f"🏘️ Groups ({len(active_groups)}/{len(groups)})", callback_data="ykpro:groups"),
        ],
        [
            InlineKeyboardButton("👀 Live Preview (DM)", callback_data="ykpro:preview"),
            InlineKeyboardButton(f"🎯 Default: {def_lbl[:14]}", callback_data="ykpro:def_batch"),
        ],
        [
            InlineKeyboardButton(f"⚡ Auto: {'ON' if cfg['enabled'] else 'OFF'}", callback_data="ykpro:tog_en"),
            InlineKeyboardButton(f"📌 Auto-Pin: {pin_lbl}", callback_data="ykpro:tog_pin"),
        ],
        [
            InlineKeyboardButton(f"🎨 UI: {theme_lbl}", callback_data="ykpro:tog_ui"),
            InlineKeyboardButton(f"📂 Compact: {exp_lbl}", callback_data="ykpro:tog_exp"),
        ],
        [
            InlineKeyboardButton("⚡ Easy Buttons (Below Card)", callback_data="ebtn:open:yakeen_announcement:0"),
            InlineKeyboardButton("🎯 All Batch Buttons", callback_data="ebtn:cat:yakeen:0:0"),
        ],
        [
            InlineKeyboardButton("📄 Upload Syllabus PDF", callback_data="ykpdf:hub"),
            InlineKeyboardButton("✍️ Custom Footer", callback_data="ykpro:footer"),
            InlineKeyboardButton("🔄 Refresh", callback_data="ykpro:home"),
        ],
        [InlineKeyboardButton("🏠 Back to Main Menu", callback_data="mpro:home")],
    ])
    return "\n".join(lines), kb


def _build_times_screen() -> tuple[str, InlineKeyboardMarkup]:
    cfg = yas.load_yakeen_config()
    active_times = set(cfg.get("times", []))
    times_disp = ", ".join(yas.fmt_12h(t) for t in cfg.get("times", []))
    lines = [
        "⏰ <b>YAKEEN SCHEDULE TIMES (IST)</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"<b>Active Slots:</b> <code>{html.escape(times_disp)}</code>",
        "",
        "<i>Tap any preset time below to toggle ON/OFF, or tap Custom Time to enter exact IST slots:</i>",
    ]
    rows = []
    row = []
    for t in _TIME_PRESETS:
        mark = "✅ " if t in active_times else "▫️ "
        row.append(InlineKeyboardButton(f"{mark}{yas.fmt_12h(t)}", callback_data=f"ykpro:ttog:{t.replace(':', '_')}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton("⌨️ Enter Custom IST Times", callback_data="ykpro:tcustom")])
    rows.append([InlineKeyboardButton("⬅️ Back to Yakeen Pro", callback_data="ykpro:home")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def _build_groups_screen() -> tuple[str, InlineKeyboardMarkup]:
    groups = await _fetch_registered_groups()
    lines = [
        f"🏘️ <b>REGISTERED YAKEEN TOPICS ({len(groups)})</b>",
        "━━━━━━━━━━━━━━━━━━",
    ]
    rows = []
    if not groups:
        lines.append("<i>No Forum Topic registered yet. Send /yakeenannouncement inside any Forum Topic to register it!</i>")
    else:
        lines.append("<i>Tap a group to toggle ON/OFF, or tap 🚀 to send immediately to that group only:</i>")
        for g in groups[:16]:
            en = bool(g.get("yakeen_announcement_enabled"))
            badge = "🟢" if en else "🔴"
            title = str(g.get("title") or g["id"])[:24]
            tid = g.get("yakeen_announcement_thread_id")
            rows.append([
                InlineKeyboardButton(f"{badge} {title} (#{tid})", callback_data=f"ykpro:gtog:{g['id']}"),
                InlineKeyboardButton("🚀 Send", callback_data=f"ykpro:gsend:{g['id']}"),
            ])
    rows.append([InlineKeyboardButton("⬅️ Back to Yakeen Pro", callback_data="ykpro:home")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _build_batch_pick_screen() -> tuple[str, InlineKeyboardMarkup]:
    lines = [
        "🎯 <b>SEND SPECIFIC BATCH ANNOUNCEMENT NOW</b>",
        "━━━━━━━━━━━━━━━━━━",
        "<i>Pick any batch below to broadcast immediately to all active Yakeen topics:</i>",
    ]
    rows = [
        [
            InlineKeyboardButton("🚀 NRTS", callback_data="ykpro:sendb:nrts"),
            InlineKeyboardButton("🚀 YAKEEN 2.0", callback_data="ykpro:sendb:yakeen"),
        ],
        [
            InlineKeyboardButton("🚀 YAKEEN 3.0", callback_data="ykpro:sendb:yakeen3"),
            InlineKeyboardButton("🚀 YAKEEN 4.0", callback_data="ykpro:sendb:yakeen4"),
        ],
        [InlineKeyboardButton("🚀 ABHIYAAN 700+", callback_data="ykpro:sendb:abhiyaan700")],
        [InlineKeyboardButton("⬅️ Back to Yakeen Pro", callback_data="ykpro:home")],
    ]
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def open_yakeen_pro_panel_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Open Yakeen Announcer Pro Panel as a fresh reply in Owner DM (called from /yakeenannouncement in DM)."""
    msg = update.effective_message
    if not msg:
        return
    t, kb = await _build_home_screen()
    await msg.reply_text(t, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)


async def _safe_edit(q, text: str, kb: InlineKeyboardMarkup | None):
    try:
        await q.edit_message_text(text, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            with contextlib.suppress(Exception):
                await q.message.reply_text(text, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)


async def on_ykpro_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or user.id not in OWNER_IDS:
        if q:
            await q.answer("Owner only.", show_alert=True)
        return

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    uid = user.id

    if act == "wcancel":
        _WIZ.pop(uid, None)
        await q.answer("Cancelled")
        with contextlib.suppress(Exception):
            await q.message.delete()
        return

    if act == "home":
        _WIZ.pop(uid, None)
        await q.answer()
        t, kb = await _build_home_screen()
        await _safe_edit(q, t, kb)
        return

    if act == "times":
        await q.answer()
        t, kb = _build_times_screen()
        await _safe_edit(q, t, kb)
        return

    if act == "ttog":
        raw_t = (parts[2] if len(parts) > 2 else "").replace("_", ":")
        cfg = yas.load_yakeen_config()
        cur = list(cfg.get("times", []))
        if raw_t in cur:
            if len(cur) <= 1:
                await q.answer("Keep at least 1 schedule slot!", show_alert=True)
                return
            cur.remove(raw_t)
        else:
            cur.append(raw_t)
        yas.save_yakeen_config({"times": cur})
        await q.answer("Schedule updated ⏰")
        t, kb = _build_times_screen()
        await _safe_edit(q, t, kb)
        return

    if act == "tcustom":
        await q.answer()
        _WIZ[uid] = {"step": "custom_times", "ts": time.time()}
        await context.bot.send_message(
            chat_id=uid,
            text=(
                "⏰ <b>Enter Custom IST Schedule Time(s):</b>\n"
                "<i>Comma-separated, 12h or 24h format.</i>\n\n"
                "<b>Examples:</b>\n"
                "• <code>08:00, 17:00</code>\n"
                "• <code>7:30 AM, 2:00 PM, 9:00 PM</code>"
            ),
            parse_mode=HTML,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✖️ Cancel", callback_data="ykpro:wcancel")]]),
        )
        return

    if act == "footer":
        await q.answer()
        _WIZ[uid] = {"step": "custom_footer", "ts": time.time()}
        await context.bot.send_message(
            chat_id=uid,
            text=(
                "✍️ <b>Enter Custom Footer Note</b> for every Yakeen announcement:\n"
                "<i>Send <code>clear</code> to reset to default.</i>"
            ),
            parse_mode=HTML,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✖️ Cancel", callback_data="ykpro:wcancel")]]),
        )
        return

    if act == "groups":
        await q.answer()
        t, kb = await _build_groups_screen()
        await _safe_edit(q, t, kb)
        return

    if act == "gtog":
        try:
            gid = int(parts[2])
        except (IndexError, ValueError):
            await q.answer("Invalid group.", show_alert=True)
            return
        async with SessionLocal() as s:
            res = await s.execute(select(Group).where(Group.id == gid))
            g = res.scalar_one_or_none()
            if g is not None:
                g.yakeen_announcement_enabled = not bool(g.yakeen_announcement_enabled)
                await s.commit()
                await q.answer("Enabled 🟢" if g.yakeen_announcement_enabled else "Disabled 🔴")
            else:
                await q.answer("Group not found.", show_alert=True)
        t, kb = await _build_groups_screen()
        await _safe_edit(q, t, kb)
        return

    if act == "gsend":
        try:
            gid = int(parts[2])
        except (IndexError, ValueError):
            await q.answer("Invalid group.", show_alert=True)
            return
        await q.answer("Sending to group… 🚀")
        res = await yas.send_yakeen_announcements(context.application, only_chat_id=gid)
        t, kb = await _build_home_screen(
            f"✅ <b>Single-Group Send Complete:</b> <code>{res['sent']}/{res['total']}</code> ({html.escape(res['batch'])})"
        )
        await _safe_edit(q, t, kb)
        return

    if act == "batch_pick":
        await q.answer()
        t, kb = _build_batch_pick_screen()
        await _safe_edit(q, t, kb)
        return

    if act == "send_now":
        await q.answer("Broadcasting now… 🚀")
        res = await yas.send_yakeen_announcements(context.application)
        t, kb = await _build_home_screen(
            f"✅ <b>Instant Broadcast Complete:</b> <code>{res['sent']}/{res['total']}</code> groups "
            f"(Failed: <code>{res['failed']}</code> · Batch: <b>{html.escape(res['batch'])}</b>)"
        )
        await _safe_edit(q, t, kb)
        return

    if act == "sendb":
        bkey = parts[2] if len(parts) > 2 else "auto"
        await q.answer(f"Sending {bkey.upper()}… 🚀")
        res = await yas.send_yakeen_announcements(context.application, batch_key=bkey)
        t, kb = await _build_home_screen(
            f"✅ <b>Batch Broadcast Complete:</b> <b>{html.escape(res['batch'])}</b> → "
            f"<code>{res['sent']}/{res['total']}</code> groups"
        )
        await _safe_edit(q, t, kb)
        return

    if act == "preview":
        await q.answer("Generating live preview… 👀")
        raw_msg, b_lbl = yas.resolve_announcement_payload()
        if not raw_msg:
            await context.bot.send_message(uid, "⚠️ No upcoming test found to preview.")
            return
        await context.bot.send_message(
            chat_id=uid,
            text=yas.format_test_announcement_html(raw_msg, batch_label=b_lbl),
            parse_mode=HTML,
            reply_markup=yas.build_test_announcement_keyboard(chat_id=0, is_group=False),
        )
        return

    if act == "def_batch":
        cfg = yas.load_yakeen_config()
        cur = cfg.get("default_batch", "auto")
        nxt_k = _BATCH_KEYS[(_BATCH_KEYS.index(cur) + 1) % len(_BATCH_KEYS)] if cur in _BATCH_KEYS else "auto"
        yas.save_yakeen_config({"default_batch": nxt_k})
        await q.answer(f"Default: {yas.BATCH_META[nxt_k][0]}")
        t, kb = await _build_home_screen()
        await _safe_edit(q, t, kb)
        return

    if act == "tog_en":
        cfg = yas.load_yakeen_config()
        new_v = not bool(cfg.get("enabled", True))
        yas.save_yakeen_config({"enabled": new_v})
        await q.answer("Scheduler ON 🟢" if new_v else "Scheduler PAUSED 🔴")
        t, kb = await _build_home_screen()
        await _safe_edit(q, t, kb)
        return

    if act == "tog_pin":
        cfg = yas.load_yakeen_config()
        new_v = not bool(cfg.get("auto_pin", False))
        yas.save_yakeen_config({"auto_pin": new_v})
        await q.answer("Auto-Pin ON 📌" if new_v else "Auto-Pin OFF")
        t, kb = await _build_home_screen()
        await _safe_edit(q, t, kb)
        return

    if act == "tog_ui":
        cfg = yas.load_yakeen_config()
        new_v = "classic" if cfg.get("ui_theme") == "royal" else "royal"
        yas.save_yakeen_config({"ui_theme": new_v})
        await q.answer("UI: Royal Pro 👑" if new_v == "royal" else "UI: Classic 📄")
        t, kb = await _build_home_screen()
        await _safe_edit(q, t, kb)
        return

    if act == "tog_exp":
        cfg = yas.load_yakeen_config()
        new_v = not bool(cfg.get("expandable_syllabus", True))
        yas.save_yakeen_config({"expandable_syllabus": new_v})
        await q.answer("Compact Expandable Syllabus: " + ("ON" if new_v else "OFF"))
        t, kb = await _build_home_screen()
        await _safe_edit(q, t, kb)
        return

    await q.answer()


async def on_ykpro_wizard_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or chat.type != "private" or user.id not in OWNER_IDS:
        return
    w = _WIZ.get(user.id)
    if not w:
        return
    if time.time() - w["ts"] > _WIZ_TTL:
        _WIZ.pop(user.id, None)
        return

    text = (msg.text or "").strip()
    if text.startswith("/"):
        _WIZ.pop(user.id, None)
        if text.split()[0].lower().startswith("/cancel"):
            await msg.reply_text("❌ Cancelled.")
            raise ApplicationHandlerStop
        return

    step = w["step"]
    if step == "custom_times":
        tokens = [x.strip() for x in re.split(r"[,;\n]+", text) if x.strip()]
        valid_times = []
        for tok in tokens:
            p = yas.parse_hhmm(tok)
            if p:
                s = f"{p[0]:02d}:{p[1]:02d}"
                if s not in valid_times:
                    valid_times.append(s)
        if not valid_times:
            await msg.reply_text("⚠️ Invalid time format. Example: <code>08:00, 17:00</code> or <code>9:00 AM, 6:30 PM</code>", parse_mode=HTML)
            raise ApplicationHandlerStop
        yas.save_yakeen_config({"times": sorted(valid_times)})
        _WIZ.pop(user.id, None)
        t, kb = await _build_home_screen(
            "✅ <b>Schedule updated:</b> " + ", ".join(yas.fmt_12h(x) for x in sorted(valid_times))
        )
        await msg.reply_text(t, parse_mode=HTML, reply_markup=kb)
        raise ApplicationHandlerStop

    if step == "custom_footer":
        _WIZ.pop(user.id, None)
        val = "" if text.lower() in ("clear", "reset", "none", "-") else text[:140]
        yas.save_yakeen_config({"custom_footer": val})
        t, kb = await _build_home_screen("✅ <b>Custom footer saved!</b>" if val else "✅ <b>Footer reset to default.</b>")
        await msg.reply_text(t, parse_mode=HTML, reply_markup=kb)
        raise ApplicationHandlerStop


def _pick_free_group(app, preferred: int, step: int = 1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g += step
    return g


def install(app) -> None:
    wiz_grp = _pick_free_group(app, preferred=-24, step=-1)
    cb_grp = _pick_free_group(app, preferred=39, step=1)
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT, on_ykpro_wizard_message), group=wiz_grp)
    app.add_handler(CallbackQueryHandler(on_ykpro_callback, pattern=r"^ykpro:"), group=cb_grp)
    print(f"✅ ELISHA Yakeen Announcer Pro registered (wiz={wiz_grp}, cb={cb_grp})", flush=True)

