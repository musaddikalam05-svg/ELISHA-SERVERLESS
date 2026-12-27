# -*- coding: utf-8 -*-
"""app/handlers/dm_start_rescuer_cmd.py — Owner-Only `/recoverstarts` Bot-DM Scanner Handler (v68)."""
from __future__ import annotations

import asyncio
import contextlib
import html
import logging
import os
import re
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ApplicationHandlerStop, CallbackQueryHandler, CommandHandler, ContextTypes

from app.services import dm_start_rescuer as rescuer

logger = logging.getLogger("elisha.dm_start_rescuer_cmd")
HTML = ParseMode.HTML
_RESCUE_LOCK = asyncio.Lock()


def _is_owner(uid: int | None) -> bool:
    if not uid:
        return False
    try:
        from app.config.owners import get_owner_ids
        if int(uid) in {int(x) for x in get_owner_ids()}:
            return True
    except Exception:
        pass
    return int(uid) == int(os.getenv("OWNER_ID", "8949872235"))


def _format_rescue_report(res: dict[str, Any]) -> str:
    vault_line = (
        "☁️ <b>Cloud Vault Backup:</b> ✅ <b>Synced Live!</b> <i>(Safe across future Render deploys)</i>"
        if res.get("vault_pushed")
        else "☁️ <b>Cloud Vault Backup:</b> <i>Tap '☁️ Backup Now' in /vault to lock permanently.</i>"
    )
    return (
        "✅ <b>BOT DM /START RESCUE COMPLETE!</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🕒 <b>Scanned Since:</b> <code>{html.escape(str(res['since_label']))}</code>\n"
        f"📨 <b>Bot DM Messages Checked:</b> <code>{res['messages_scanned']}</code>\n"
        f"🔔 <b>Start Notifications Matched:</b> <code>{res['matched_notifications']}</code>\n"
        f"👥 <b>Unique Users Recovered:</b> <b>{res['unique_users_found']}</b>\n\n"
        "<blockquote>"
        f"• <b>/dmsent Pool Added:</b> <code>+{res['dm_eng_added']}</code>  |  <b>Upgraded:</b> <code>+{res['dm_eng_upgraded']}</code>\n"
        f"• <b>Forensic DM Archive Added:</b> <code>+{res['forensic_added']}</code>\n"
        f"• <b>Scholars DM Started Updated:</b> <code>+{res['scholars_added_or_updated']}</code>\n"
        f"• <b>Revived from Dead Cache:</b> <code>{res['dead_cache_revived'] + res['countdown_revived']}</code>\n"
        f"• ✅ <b>New Active Reachable DM Pool:</b> <b>{res['total_reachable_dm']}</b>"
        "</blockquote>\n"
        f"{vault_line}"
    )


async def _run_rescue_flow(target_msg: Any, bot: Any, since_raw: str) -> None:
    if _RESCUE_LOCK.locked():
        await target_msg.reply_text("⏳ A DM scan rescue is already running — please wait.")
        return

    async with _RESCUE_LOCK:
        me = await bot.get_me()
        bot_un = str(getattr(me, "username", "") or "Elisha_m_bot").lstrip("@")
        bot_id = int(getattr(me, "id", 0) or 0)

        status_m = await target_msg.reply_text(
            f"🔍 <b>Scanning Owner ↔ @{html.escape(bot_un)} DM history</b> since <code>{html.escape(since_raw)}</code>…\n"
            "<i>Parsing all 🔔 NEW USER STARTED ELISHA notifications via Telethon...</i>",
            parse_mode=HTML,
        )

        async def _prog(scanned: int, found: int) -> None:
            with contextlib.suppress(Exception):
                await status_m.edit_text(
                    f"🔍 <b>Scanning Bot DM History...</b>\n"
                    f"• Messages inspected: <code>{scanned}</code>\n"
                    f"• Unique /start users found: <b>{found}</b>",
                    parse_mode=HTML,
                )

        try:
            res = await rescuer.scan_owner_bot_dm_and_rescue(
                since_raw=since_raw,
                bot_username=bot_un,
                bot_id=bot_id,
                progress_cb=_prog,
            )
            kb = InlineKeyboardMarkup([
                [InlineKeyboardButton("🔄 Scan Last 24h", callback_data="dmres:24h")],
                [InlineKeyboardButton("♾️ Scan Full DM History", callback_data="dmres:all")],
            ])
            await status_m.edit_text(_format_rescue_report(res), parse_mode=HTML, reply_markup=kb)
        except Exception as exc:
            await status_m.edit_text(
                f"❌ <b>DM Scan Failed:</b> <code>{html.escape(str(exc)[:260])}</code>",
                parse_mode=HTML,
            )


async def recoverstarts_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or not _is_owner(user.id):
        return

    arg = " ".join(context.args or []).strip()
    if arg:
        await _run_rescue_flow(msg, context.bot, arg)
        raise ApplicationHandlerStop

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🕒 Since 7:38 PM Today", callback_data="dmres:7:38pm"),
            InlineKeyboardButton("🕒 Last 6 Hours", callback_data="dmres:6h"),
        ],
        [
            InlineKeyboardButton("📅 Last 24 Hours", callback_data="dmres:24h"),
            InlineKeyboardButton("♾️ Full DM History", callback_data="dmres:all"),
        ],
    ])
    await msg.reply_text(
        "🔍 <b>ELISHA BOT DM /START RESCUER (v68)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "Owner ↔ Bot DM mein aaye saare <code>🔔 NEW USER STARTED ELISHA</code> notifications scan karke "
        "seedha <code>/dmsent</code>, <code>Forensic DM</code> aur <code>Scholars DM</code> mein restore karega + Cloud Vault mein backup karega.\n\n"
        "• <i>Direct command:</i> <code>/recoverstarts 7:38pm</code>\n"
        "• <i>Zero DB risk:</i> <code>quiz_bot.db</code> (4,003+ questions) untouched rahega.\n\n"
        "👇 Neeche range choose karo:",
        parse_mode=HTML,
        reply_markup=kb,
    )
    raise ApplicationHandlerStop


async def on_recoverstarts_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not _is_owner(user.id):
        return
    since_raw = (q.data or "").split(":", 1)[1] if ":" in (q.data or "") else "7:38pm"
    await q.answer(f"🔍 Scanning DM since {since_raw}...")
    if q.message:
        asyncio.create_task(_run_rescue_flow(q.message, context.bot, since_raw))


def _pick_free_group(app, preferred: int, step: int = 1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g += step
    return g


def install(app) -> None:
    grp = _pick_free_group(app, preferred=57, step=1)
    app.add_handler(CommandHandler(["recoverstarts", "scandmstarts"], recoverstarts_command), group=grp)
    app.add_handler(CallbackQueryHandler(on_recoverstarts_callback, pattern=r"^dmres:"), group=grp)
    print(f"✅ ELISHA DM /start Rescuer v68 registered (/recoverstarts, /scandmstarts, grp={grp})", flush=True)
