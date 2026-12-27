# -*- coding: utf-8 -*-
"""app/handlers/permanent_blocklist.py — ELISHA Smart Silent Blocklist Pro (v83).

Fixes & Upgrades:
1. Unblocks previously hardcoded user `8426068937` immediately (starts with empty JSON store).
2. Zero Group Chat Spam:
   - Normal group messages from a silently blocked user are NEVER blocked and NEVER spam
     Owner DM with `🔒 SILENT BLOCK ALERT`!
   - Blocks ONLY direct interactions with ELISHA:
     * Any message/command/button in Bot Private DM
     * Inline queries (`@Elisha_m_bot ...`)
     * In groups: ONLY slash commands (`/cmd`), inline button taps, direct replies to ELISHA,
       or `@Elisha_m_bot` / `elisha ...` triggers!
3. Full Owner Controls (Persisted in `data/silent_blocklist.json` + Cloud Vault instant sync):
   - `/sblock <user_id | reply> [reason]` — Silently block a user (auto-deletes cmd in groups)
   - `/sunblock <user_id | reply>` — Instantly unblock a user
   - `/sblocklist` — View all silently blocked users with 1-tap `🔓 Unblock` & `🧹 Unblock All` buttons
   - 1-Tap `🔓 Unblock` button directly on every `🔒 SILENT BLOCK ALERT` DM card!
"""
from __future__ import annotations

import contextlib
import html
import json
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    filters,
)

logger = logging.getLogger(__name__)
HTML = ParseMode.HTML
IST = ZoneInfo("Asia/Kolkata")

OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
ROOT_DIR = Path(__file__).resolve().parents[2]
STORE_PATH = ROOT_DIR / "data" / "silent_blocklist.json"

# Runtime cache (always empty by default — 8426068937 is unblocked!)
BLOCKED_USER_IDS: set[int] = set()
_BLOCKED_META: dict[str, dict[str, Any]] = {}
_LOADED = False
_ALERT_COOLDOWN: dict[tuple[int, int], float] = {}
_ALERT_COOLDOWN_SEC = 20.0


def _get_owner_ids() -> set[int]:
    ids = {OWNER_ID}
    try:
        from app.config.owners import get_owner_ids
        ids.update(int(x) for x in get_owner_ids())
    except Exception:
        pass
    return ids


def _is_owner(uid: int | None) -> bool:
    return bool(uid and int(uid) in _get_owner_ids())


def _load_store() -> None:
    global _LOADED, BLOCKED_USER_IDS, _BLOCKED_META
    if _LOADED:
        return
    _LOADED = True
    try:
        if STORE_PATH.is_file():
            raw = json.loads(STORE_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                users = raw.get("users") or {}
                if isinstance(users, dict):
                    _BLOCKED_META = {str(k): v for k, v in users.items() if str(k).isdigit() and isinstance(v, dict)}
                    BLOCKED_USER_IDS = {int(k) for k in _BLOCKED_META.keys()}
                    return
    except Exception as exc:
        logger.warning("Could not load silent_blocklist.json: %s", exc)
    _BLOCKED_META = {}
    BLOCKED_USER_IDS = set()


def _save_store(reason: str = "silent_blocklist") -> None:
    try:
        STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 83,
            "updated_at": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"),
            "users": _BLOCKED_META,
        }
        tmp = STORE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, STORE_PATH)
        try:
            import sync_state as _ss
            _ss.request_instant_sync(reason)
        except Exception:
            pass
    except Exception as exc:
        logger.warning("Could not save silent_blocklist.json: %s", exc)


def add_silent_block(user_id: int, *, name: str = "", reason: str = "") -> bool:
    _load_store()
    uid = int(user_id)
    if _is_owner(uid):
        return False
    BLOCKED_USER_IDS.add(uid)
    _BLOCKED_META[str(uid)] = {
        "user_id": uid,
        "name": str(name or f"User {uid}")[:80],
        "reason": str(reason or "")[:160],
        "blocked_at": datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST"),
    }
    _save_store("sblock_add")
    return True


def remove_silent_block(user_id: int) -> bool:
    _load_store()
    uid = int(user_id)
    existed = (uid in BLOCKED_USER_IDS) or (str(uid) in _BLOCKED_META)
    BLOCKED_USER_IDS.discard(uid)
    _BLOCKED_META.pop(str(uid), None)
    if existed:
        _save_store("sblock_remove")
    return existed


def clear_all_silent_blocks() -> int:
    _load_store()
    cnt = len(BLOCKED_USER_IDS)
    BLOCKED_USER_IDS.clear()
    _BLOCKED_META.clear()
    if cnt > 0:
        _save_store("sblock_clearall")
    return cnt


def _is_direct_bot_interaction(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Return True ONLY when the update is directed at ELISHA (never on ordinary group chatter!)."""
    chat = update.effective_chat
    if chat is not None and chat.type == "private":
        return True
    if update.inline_query is not None or update.chosen_inline_result is not None:
        return True
    if update.callback_query is not None:
        return True

    # Group / supergroup message: ONLY intercept commands, direct replies to bot, or @bot/elisha mentions!
    msg = update.effective_message
    if msg is None:
        return False

    txt = (msg.text or msg.caption or "").strip()
    if txt.startswith("/"):
        return True

    bot_obj = getattr(context, "bot", None)
    bot_id = getattr(bot_obj, "id", None)
    bot_un = str(getattr(bot_obj, "username", "") or "").strip().lstrip("@").lower()

    rep = getattr(msg, "reply_to_message", None)
    if rep is not None and getattr(rep, "forum_topic_created", None) is None:
        rep_from = getattr(rep, "from_user", None)
        if rep_from is not None and bot_id and int(rep_from.id) == int(bot_id):
            return True

    low = txt.lower()
    if bot_un and f"@{bot_un}" in low:
        return True
    if re.match(r"^(?:elisha|elisa)\b", low):
        return True

    return False


async def permanent_blocklist_gate(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    _load_store()
    if not BLOCKED_USER_IDS:
        return

    user = update.effective_user
    if user is None or int(user.id) not in BLOCKED_USER_IDS:
        return
    if _is_owner(user.id):
        return

    # CRITICAL FIX (v83): Never block or alert on normal group messages!
    if not _is_direct_bot_interaction(update, context):
        return

    chat = update.effective_chat
    query = update.callback_query

    # Silently clear button spinner with zero alert to the blocked user.
    if query is not None:
        with contextlib.suppress(Exception):
            await query.answer()

    # Throttled Owner DM alert with 1-tap `🔓 Unblock` button!
    chat_key = int(chat.id) if chat is not None else 0
    now = time.monotonic()
    last_ts = _ALERT_COOLDOWN.get((int(user.id), chat_key), 0.0)
    if (now - last_ts) >= _ALERT_COOLDOWN_SEC:
        _ALERT_COOLDOWN[(int(user.id), chat_key)] = now
        if len(_ALERT_COOLDOWN) > 300:
            for k in [kk for kk, ts in _ALERT_COOLDOWN.items() if (now - ts) > 120.0]:
                _ALERT_COOLDOWN.pop(k, None)
        try:
            where = (
                "Private Bot DM"
                if (chat is not None and chat.type == "private")
                else (f"{chat.title or chat.id}" if chat is not None else "Inline / Unknown")
            )
            message = update.effective_message
            if query is not None:
                action = f"Button tap: {(query.data or '')[:80]}"
            elif update.inline_query is not None:
                action = f"Inline query: {(update.inline_query.query or '')[:100]}"
            elif message is not None:
                action = (message.text or message.caption or "Non-text interaction")[:150]
            else:
                action = "Bot interaction"

            u_name = html.escape(user.full_name or user.first_name or f"User {user.id}")
            kb = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(f"🔓 Unblock {user.first_name or user.id}", callback_data=f"sblk:unblock:{int(user.id)}"),
                    InlineKeyboardButton("📋 Blocklist", callback_data="sblk:list"),
                ]
            ])
            await context.bot.send_message(
                chat_id=OWNER_ID,
                text=(
                    "🔒 <b>SILENT BLOCK ALERT</b>\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    f"• <b>User:</b> <a href=\"tg://user?id={int(user.id)}\">{u_name}</a>\n"
                    f"• <b>User ID:</b> <code>{int(user.id)}</code>\n"
                    f"• <b>Chat:</b> {html.escape(str(where))}\n"
                    f"• <b>Attempt:</b> <code>{html.escape(action)}</code>"
                ),
                parse_mode=HTML,
                reply_markup=kb,
                disable_web_page_preview=True,
            )
        except Exception:
            logger.exception("Failed to send silent-block alert to owner")

    # Stop downstream ELISHA handlers so bot stays completely silent to blocked user.
    raise ApplicationHandlerStop


# ==============================================================================
# OWNER MANAGEMENT COMMANDS & 1-TAP UNBLOCK CALLBACKS (`/sblock`, `/sunblock`, `/sblocklist`)
# ==============================================================================
def _render_blocklist_panel() -> tuple[str, InlineKeyboardMarkup | None]:
    _load_store()
    if not BLOCKED_USER_IDS:
        return (
            "🔓 <b>ELISHA SILENT BLOCKLIST</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "<i>Blocklist is empty — nobody is silently blocked right now.</i>\n\n"
            "• Block: <code>/sblock USER_ID [reason]</code> (or reply in group)\n"
            "• Unblock: <code>/sunblock USER_ID</code> (or reply in group)",
            None,
        )

    lines = [
        f"🔒 <b>ELISHA SILENT BLOCKLIST ({len(BLOCKED_USER_IDS)})</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "<i>Blocked users are silently ignored in DM &amp; on bot commands (normal group chat is never interrupted).</i>",
        "",
    ]
    rows: list[list[InlineKeyboardButton]] = []
    for idx, uid in enumerate(sorted(BLOCKED_USER_IDS), 1):
        meta = _BLOCKED_META.get(str(uid), {})
        nm = str(meta.get("name") or f"User {uid}")
        rsn = str(meta.get("reason") or "").strip()
        rsn_s = f" · <i>{html.escape(rsn)}</i>" if rsn else ""
        lines.append(f"{idx}. <a href=\"tg://user?id={uid}\">{html.escape(nm)}</a> (<code>{uid}</code>){rsn_s}")
        if idx <= 15:
            rows.append([
                InlineKeyboardButton(f"🔓 Unblock {nm[:18]} ({uid})", callback_data=f"sblk:unblock:{uid}")
            ])

    rows.append([
        InlineKeyboardButton("🧹 Unblock All", callback_data="sblk:clearall"),
        InlineKeyboardButton("🔄 Refresh", callback_data="sblk:list"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _extract_target_uid_and_reason(msg: Any, args: list[str]) -> tuple[int, str, str]:
    """Return `(user_id, display_name, reason)` from reply or numeric arg."""
    rep = getattr(msg, "reply_to_message", None)
    if rep is not None and getattr(rep, "forum_topic_created", None) is not None:
        rep = None

    if rep is not None and getattr(rep, "from_user", None) is not None:
        ru = rep.from_user
        return int(ru.id), str(ru.full_name or ru.first_name or f"User {ru.id}"), " ".join(args).strip()

    if args and re.fullmatch(r"\d{5,15}", args[0].strip()):
        uid = int(args[0].strip())
        return uid, f"User {uid}", " ".join(args[1:]).strip()

    return 0, "", ""


async def sblock_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or not _is_owner(user.id):
        return

    is_group = chat.type in ("group", "supergroup")
    uid, name, reason = _extract_target_uid_and_reason(msg, list(context.args or []))
    if is_group:
        with contextlib.suppress(Exception):
            await msg.delete()

    if not uid:
        help_txt = "🔒 <b>Usage:</b> <code>/sblock USER_ID [reason]</code> (or reply to a user with <code>/sblock</code>)"
        if is_group:
            with contextlib.suppress(Exception):
                await context.bot.send_message(chat_id=int(user.id), text=help_txt, parse_mode=HTML)
        else:
            await msg.reply_text(help_txt, parse_mode=HTML)
        return

    if _is_owner(uid):
        err_txt = "🛡️ Bot Owner cannot be added to Silent Blocklist."
        if is_group:
            with contextlib.suppress(Exception):
                await context.bot.send_message(chat_id=int(user.id), text=err_txt)
        else:
            await msg.reply_text(err_txt)
        return

    add_silent_block(uid, name=name, reason=reason)
    out = (
        f"🔒 <b>Silently Blocked:</b> <a href=\"tg://user?id={uid}\">{html.escape(name)}</a> (<code>{uid}</code>)\n"
        "<i>Bot will ignore their DM &amp; commands silently. Normal group messages will NOT spam alerts.</i>"
    )
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔓 Unblock Now", callback_data=f"sblk:unblock:{uid}")]])
    if is_group:
        with contextlib.suppress(Exception):
            await context.bot.send_message(chat_id=int(user.id), text=out, parse_mode=HTML, reply_markup=kb)
    else:
        await msg.reply_text(out, parse_mode=HTML, reply_markup=kb)


async def sunblock_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or not _is_owner(user.id):
        return

    is_group = chat.type in ("group", "supergroup")
    uid, name, _ = _extract_target_uid_and_reason(msg, list(context.args or []))
    if is_group:
        with contextlib.suppress(Exception):
            await msg.delete()

    if not uid:
        help_txt = "🔓 <b>Usage:</b> <code>/sunblock USER_ID</code> (or reply to a user with <code>/sunblock</code>, or open <code>/sblocklist</code>)"
        if is_group:
            with contextlib.suppress(Exception):
                await context.bot.send_message(chat_id=int(user.id), text=help_txt, parse_mode=HTML)
        else:
            await msg.reply_text(help_txt, parse_mode=HTML)
        return

    removed = remove_silent_block(uid)
    out = (
        f"🔓 <b>Unblocked:</b> <a href=\"tg://user?id={uid}\">{html.escape(name)}</a> (<code>{uid}</code>) removed from Silent Blocklist!"
        if removed
        else f"ℹ️ User <code>{uid}</code> was not in the Silent Blocklist."
    )
    if is_group:
        with contextlib.suppress(Exception):
            await context.bot.send_message(chat_id=int(user.id), text=out, parse_mode=HTML)
    else:
        await msg.reply_text(out, parse_mode=HTML)


async def sblocklist_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or not _is_owner(user.id):
        return
    if chat.type != "private":
        with contextlib.suppress(Exception):
            await msg.delete()
        txt, kb = _render_blocklist_panel()
        with contextlib.suppress(Exception):
            await context.bot.send_message(chat_id=int(user.id), text=txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
        return
    txt, kb = _render_blocklist_panel()
    await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)


async def sblock_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not _is_owner(user.id):
        if q:
            await q.answer("⛔ Owner only.", show_alert=True)
        return

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""

    if act == "unblock" and len(parts) >= 3 and parts[2].isdigit():
        uid = int(parts[2])
        removed = remove_silent_block(uid)
        await q.answer(f"🔓 Unblocked {uid}!" if removed else f"ℹ️ {uid} already unblocked.", show_alert=True)
        with contextlib.suppress(Exception):
            await q.edit_message_text(
                f"🔓 <b>User <code>{uid}</code> has been UNBLOCKED from Silent Blocklist!</b>",
                parse_mode=HTML,
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("📋 View Blocklist", callback_data="sblk:list")]]),
            )
        return

    if act == "clearall":
        cnt = clear_all_silent_blocks()
        await q.answer(f"🧹 Unblocked {cnt} user(s)!", show_alert=True)
        txt, kb = _render_blocklist_panel()
        with contextlib.suppress(Exception):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
        return

    if act == "list":
        await q.answer()
        txt, kb = _render_blocklist_panel()
        with contextlib.suppress(Exception):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
        return

    await q.answer()


def register_permanent_blocklist_handlers(app: Any) -> None:
    """Register `/sblock`, `/sunblock`, `/sblocklist` + Private `/unblock` + `sblk:` callbacks on FREE group=-22."""
    _load_store()
    app.add_handler(CommandHandler("sblock", sblock_command), group=-22)
    app.add_handler(CommandHandler("sunblock", sunblock_command), group=-22)
    app.add_handler(CommandHandler("sblocklist", sblocklist_command), group=-22)
    # Private-only `/unblock USER_ID` convenience alias (never clashes with group `/unblock` in owner_nl_actions!)
    app.add_handler(CommandHandler("unblock", sunblock_command, filters=filters.ChatType.PRIVATE), group=-22)
    app.add_handler(CallbackQueryHandler(sblock_callback, pattern=r"^sblk:"), group=-22)
    print(f"✅ ELISHA Smart Silent Blocklist Pro v83 registered (blocked={len(BLOCKED_USER_IDS)}, group=-22)", flush=True)
