# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v34.0 — Telegram Bot Passive Chat Logger + Owner-Only Chat History (/chathistory, Natural Trigger, PNG Card, Text View, Test Card & Delete)."""
from __future__ import annotations

import asyncio
import io
import logging
import os
from pathlib import Path
import re
from typing import Any

from app.services import chat_history_v34 as ch

logger = logging.getLogger(__name__)

_APP_HOOKED = False


def _load_owner_ids() -> set[int]:
    ids: set[int] = set()
    env_p = Path(__file__).resolve().parents[2] / ".env"
    merged: dict[str, str] = {}
    if env_p.is_file():
        try:
            for raw in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                merged[k.strip()] = v.strip().strip('"').strip("'")
        except Exception:
            pass
    for k in ("OWNER_ID", "ADMIN_ID", "OWNER_IDS", "ADMIN_IDS"):
        val = os.environ.get(k) or merged.get(k) or ""
        for part in re.split(r"[\s,;]+", str(val)):
            s = part.strip()
            if s.isdigit():
                ids.add(int(s))
    return ids


def _is_owner_uid(user_id: int | None) -> bool:
    if not user_id:
        return False
    owners = _load_owner_ids()
    return int(user_id) in owners


def _extract_media_and_text(msg: Any) -> tuple[str, str]:
    if not msg:
        return "", "text"
    txt = getattr(msg, "text", None) or getattr(msg, "caption", None) or ""
    if getattr(msg, "photo", None):
        return txt or "[Photo]", "photo"
    if getattr(msg, "video", None):
        return txt or "[Video]", "video"
    if getattr(msg, "voice", None):
        return txt or "[Voice Note]", "voice"
    if getattr(msg, "audio", None):
        return txt or "[Audio]", "audio"
    if getattr(msg, "document", None):
        doc = msg.document
        fn = getattr(doc, "file_name", "") or "Document"
        return txt or f"[Document: {fn}]", "document"
    if getattr(msg, "sticker", None):
        em = getattr(msg.sticker, "emoji", "") or ""
        return f"[Sticker {em}]".strip(), "sticker"
    if getattr(msg, "poll", None):
        pq = getattr(msg.poll, "question", "") or "Poll"
        return f"[Poll: {pq[:100]}]", "poll"
    return str(txt or "").strip(), "text"


def _parse_range_from_text(text: str) -> str:
    low = str(text or "").lower()
    if re.search(r"\b(30\s*d|30\s*days?|1\s*month|month)\b", low):
        return "30d"
    if re.search(r"\b(7\s*d|7\s*days?|week|hafta|7\s*din)\b", low):
        return "7d"
    if re.search(r"\b(all\s*time|all\s*chat|pura\s*chat|poora\s*chat|\ball\b)\b", low):
        return "all"
    if re.search(r"\b(24\s*h|24\s*hr|24\s*hours?|today|aaj|1\s*day)\b", low):
        return "24h"
    return "24h"


def _build_history_keyboard(
    uid: int,
    rk: str,
    pid: int,
    page: int,
    total_pages: int,
    top_partners: list[dict[str, Any]],
    is_sample: bool = False,
) -> Any:
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup  # type: ignore

    p_tag = str(pid or 0)
    rows = []

    if not is_sample:
        # Row 1: Timeframe switcher (24h | 7d | 30d | All)
        rows.append([
            InlineKeyboardButton(f"{'● ' if rk == '24h' else ''}24h", callback_data=f"v34ch:txt:{uid}:24h:{p_tag}:1"),
            InlineKeyboardButton(f"{'● ' if rk == '7d' else ''}7 Days", callback_data=f"v34ch:txt:{uid}:7d:{p_tag}:1"),
            InlineKeyboardButton(f"{'● ' if rk == '30d' else ''}30 Days", callback_data=f"v34ch:txt:{uid}:30d:{p_tag}:1"),
            InlineKeyboardButton(f"{'● ' if rk == 'all' else ''}All", callback_data=f"v34ch:txt:{uid}:all:{p_tag}:1"),
        ])

        # Row 2: PNG Card + Text View + Test Sample Card!
        rows.append([
            InlineKeyboardButton("🖼️ PNG Card", callback_data=f"v34ch:png:{uid}:{rk}:{p_tag}:{page}"),
            InlineKeyboardButton("📝 Text View", callback_data=f"v34ch:txt:{uid}:{rk}:{p_tag}:{page}"),
            InlineKeyboardButton("🧪 Test Card", callback_data="v34ch:test:0:24h:0:1"),
        ])

        # Row 3: 2-User Conversation Partner Quick Filters
        if top_partners:
            p_row = []
            if pid:
                p_row.append(InlineKeyboardButton("👥 All Chats", callback_data=f"v34ch:txt:{uid}:{rk}:0:1"))
            for p in top_partners[:2]:
                pname = str(p.get("full_name") or "User")[:13]
                mark = "● " if int(p["user_id"]) == int(pid or 0) else "💬 "
                p_row.append(InlineKeyboardButton(f"{mark}{pname} ({p['count']})", callback_data=f"v34ch:png:{uid}:{rk}:{p['user_id']}:1"))
            rows.append(p_row)

        # Row 4: Pagination
        if total_pages > 1:
            nav = []
            if page < total_pages:
                nav.append(InlineKeyboardButton("◀️ Older", callback_data=f"v34ch:txt:{uid}:{rk}:{p_tag}:{page + 1}"))
            nav.append(InlineKeyboardButton(f"📄 {page}/{total_pages}", callback_data="v34ch:noop:0:24h:0:1"))
            if page > 1:
                nav.append(InlineKeyboardButton("Newer ▶️", callback_data=f"v34ch:txt:{uid}:{rk}:{p_tag}:{page - 1}"))
            rows.append(nav)

        # Row 5: Delete Chat Controls (Protected by Confirm Dialog!)
        rows.append([
            InlineKeyboardButton(f"🗑️ Delete {rk.upper()}", callback_data=f"v34ch:askdel:{uid}:{rk}:{p_tag}:1"),
            InlineKeyboardButton("🗑️ Delete All Chat", callback_data=f"v34ch:askdel:{uid}:all:{p_tag}:1"),
        ])
    else:
        rows.append([
            InlineKeyboardButton("🖼️ Send Sample PNG", callback_data="v34ch:testpng:0:24h:0:1"),
            InlineKeyboardButton("📝 Sample Text", callback_data="v34ch:testtxt:0:24h:0:1"),
        ])

    return InlineKeyboardMarkup(rows)


async def _resolve_target_from_message(msg: Any, extra_args: list[str]) -> tuple[dict[str, Any] | None, str]:
    """Resolves target user from: Reply -> Text Mention -> @username -> Numeric User ID."""
    rk = _parse_range_from_text(" ".join(extra_args) + " " + str(getattr(msg, "text", "") or ""))

    # 1) Reply target
    rep = getattr(msg, "reply_to_message", None)
    if rep and getattr(rep, "from_user", None):
        ru = rep.from_user
        return {
            "user_id": int(ru.id),
            "username": str(getattr(ru, "username", "") or ""),
            "full_name": str(getattr(ru, "full_name", "") or getattr(ru, "first_name", "") or f"User {ru.id}"),
        }, rk

    # 2) Telegram TEXT_MENTION entity (users without @username)
    entities = getattr(msg, "entities", None) or []
    for ent in entities:
        if getattr(ent, "type", "") == "text_mention" and getattr(ent, "user", None):
            tu = ent.user
            return {
                "user_id": int(tu.id),
                "username": str(getattr(tu, "username", "") or ""),
                "full_name": str(getattr(tu, "full_name", "") or getattr(tu, "first_name", "") or f"User {tu.id}"),
            }, rk

    # 3) @username or numeric User ID in args/text
    full_txt = " ".join(extra_args) if extra_args else str(getattr(msg, "text", "") or "")
    m_un = re.search(r"@([A-Za-z0-9_]{3,})", full_txt)
    if m_un:
        found = await asyncio.to_thread(ch.resolve_user_target, "@" + m_un.group(1))
        if found:
            return found, rk
    m_id = re.search(r"\b(\d{6,15})\b", full_txt)
    if m_id:
        found = await asyncio.to_thread(ch.resolve_user_target, m_id.group(1))
        if found:
            return found, rk

    return None, rk


# ==============================================================================
# HANDLERS
# ==============================================================================
async def handle_passive_chat_logger(update: Any, context: Any) -> None:
    """Group -10 non-blocking passive logger: records every chat message & reply context cleanly."""
    msg = getattr(update, "effective_message", None)
    user = getattr(update, "effective_user", None)
    chat = getattr(update, "effective_chat", None)
    if not msg or not user or not chat:
        return
    # Skip bot's own messages to keep user archive clean
    if getattr(user, "is_bot", False):
        return

    txt, mtype = _extract_media_and_text(msg)
    if not txt and mtype == "text":
        return

    rep = getattr(msg, "reply_to_message", None)
    rep_uid = 0
    rep_uname = ""
    rep_name = ""
    rep_txt = ""
    rep_mid = 0
    if rep:
        rep_mid = int(getattr(rep, "message_id", 0) or 0)
        ruser = getattr(rep, "from_user", None)
        if ruser:
            rep_uid = int(getattr(ruser, "id", 0) or 0)
            rep_uname = str(getattr(ruser, "username", "") or "")
            rep_name = str(getattr(ruser, "full_name", "") or getattr(ruser, "first_name", "") or "")
        rep_txt, _ = _extract_media_and_text(rep)

    chat_title = str(getattr(chat, "title", "") or getattr(chat, "username", "") or "Private DM")
    async def _bg_log_v34():
        try:
            await asyncio.to_thread(
                ch.log_chat_message,
                chat_id=int(chat.id),
                chat_title=chat_title,
                message_id=int(getattr(msg, "message_id", 0) or 0),
                user_id=int(user.id),
                username=str(getattr(user, "username", "") or ""),
                full_name=str(getattr(user, "full_name", "") or getattr(user, "first_name", "") or ""),
                text=txt,
                media_type=mtype,
                reply_to_msg_id=rep_mid,
                reply_to_user_id=rep_uid,
                reply_to_username=rep_uname,
                reply_to_name=rep_name,
                reply_to_text=rep_txt,
            )
        except Exception as exc:
            logger.debug("v34 passive logger note: %s", exc)

    asyncio.create_task(_bg_log_v34())


async def _send_history_response(msg: Any, uid: int, rk: str, pid: int = 0, send_png_first: bool = True) -> None:
    data = await asyncio.to_thread(ch.get_user_chat_history, uid, range_key=rk, partner_user_id=pid or None, page=1, per_page=14)
    kb = _build_history_keyboard(uid, data["range_key"], pid, data["page"], data["total_pages"], data["top_partners"])

    if send_png_first and data["messages"]:
        try:
            png_bytes = await asyncio.to_thread(ch.render_chat_card_png, data)
            bio = io.BytesIO(png_bytes)
            bio.name = f"ELISHA_Chat_{uid}_{rk}.png"
            t = data["target"]
            p = data.get("partner")
            pair_txt = f"{t['full_name']} ↔ {p['full_name']}" if p else f"{t['full_name']} (ID: {uid})"
            cap = (
                f"🖼️ <b>ELISHA Chat Card</b> · <i>{ch._esc_html(data['range_label'])}</i>\n"
                f"💬 <b>{ch._esc_html(pair_txt)}</b> · {data['total_messages']} msg(s)\n"
                f"👇 Switch <b>24h / 7d / 30d</b>, <b>📝 Text View</b>, <b>🧪 Test Card</b> or <b>🗑️ Delete</b>:"
            )
            await msg.reply_photo(photo=bio, caption=cap, parse_mode="HTML", reply_markup=kb)
            return
        except Exception as exc:
            logger.warning("PNG card render fallback to text: %s", exc)

    html = ch.format_chat_history_text_html(data)
    await msg.reply_text(html, parse_mode="HTML", reply_markup=kb)


async def cmd_chathistory(update: Any, context: Any) -> None:
    msg = getattr(update, "effective_message", None)
    user = getattr(update, "effective_user", None)
    if not msg or not user:
        return
    if not _is_owner_uid(user.id):
        await msg.reply_text("👑 Chat History Archive is Owner-only.")
        return

    args = list(getattr(context, "args", None) or [])
    if args and args[0].lower() in ("test", "demo", "sample"):
        await cmd_chathistory_test(update, context)
        return

    target, rk = await _resolve_target_from_message(msg, args)
    if not target:
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup  # type: ignore
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("🧪 Preview Sample 2-User PNG Card", callback_data="v34ch:testpng:0:24h:0:1")]])
        await msg.reply_text(
            "🕵️ <b>ELISHA Chat History Usage (Owner Only)</b>\n\n"
            "• Reply to any user's message with <code>/chathistory</code> or <code>ELISHA iska chat history do</code>\n"
            "• Or pass User ID / @username + range:\n"
            "  <code>/chathistory @username 24h</code>\n"
            "  <code>/chathistory 123456789 7d</code>\n"
            "  <code>/chathistory @username 30d</code>\n"
            "• Delete user chat: <code>/delchathistory @username 24h</code> (or <code>all</code>)\n"
            "• Test PNG Card: <code>/chathistory_test</code>",
            parse_mode="HTML",
            reply_markup=kb,
        )
        return

    await _send_history_response(msg, int(target["user_id"]), rk, pid=0, send_png_first=True)


async def cmd_chathistory_test(update: Any, context: Any) -> None:
    msg = getattr(update, "effective_message", None)
    user = getattr(update, "effective_user", None)
    if not msg or not user:
        return
    if not _is_owner_uid(user.id):
        await msg.reply_text("👑 Owner-only command.")
        return

    sample = ch.build_sample_test_history()
    kb = _build_history_keyboard(10001, "24h", 20002, 1, 1, sample["top_partners"], is_sample=True)
    try:
        png_bytes = await asyncio.to_thread(ch.render_chat_card_png, sample)
        bio = io.BytesIO(png_bytes)
        bio.name = "ELISHA_Sample_2User_Chat_Card.png"
        await msg.reply_photo(
            photo=bio,
            caption="🧪 <b>Sample 2-User Chat History PNG Card</b>\n💬 <b>Rahul Verma ↔ Priya Sharma</b> · Reply bubbles + exact IST timestamps!",
            parse_mode="HTML",
            reply_markup=kb,
        )
    except Exception as exc:
        await msg.reply_text(f"⚠️ PNG test error: {exc}\n\n" + ch.format_chat_history_text_html(sample), parse_mode="HTML", reply_markup=kb)


async def cmd_delchathistory(update: Any, context: Any) -> None:
    msg = getattr(update, "effective_message", None)
    user = getattr(update, "effective_user", None)
    if not msg or not user:
        return
    if not _is_owner_uid(user.id):
        await msg.reply_text("👑 Owner-only command.")
        return

    args = list(getattr(context, "args", None) or [])
    target, rk = await _resolve_target_from_message(msg, args)
    if not target:
        await msg.reply_text("🗑️ Reply to a user or write: <code>/delchathistory @username 24h</code> (or <code>7d</code> / <code>all</code>)", parse_mode="HTML")
        return

    from telegram import InlineKeyboardButton, InlineKeyboardMarkup  # type: ignore
    uid = int(target["user_id"])
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton(f"✅ Yes, Delete ({rk.upper()})", callback_data=f"v34ch:delok:{uid}:{rk}:0:1"),
        InlineKeyboardButton("❌ Cancel", callback_data=f"v34ch:txt:{uid}:{rk}:0:1"),
    ]])
    await msg.reply_text(
        f"⚠️ <b>Confirm Chat History Deletion</b>\n\n"
        f"👤 Target: <b>{ch._esc_html(target['full_name'])}</b> (<code>{uid}</code>)\n"
        f"⏱ Range: <b>{ch.RANGE_LABELS[rk]}</b>\n\n"
        f"Kya aap sure hain ki is user ka saved chat log delete karna hai?",
        parse_mode="HTML",
        reply_markup=kb,
    )


async def handle_natural_elisha_chathistory(update: Any, context: Any) -> None:
    """Owner natural language trigger: 'ELISHA iska chat history do 7 days' / 'ELISHA @user chat history 24h' / 'ELISHA iska chat delete karo'."""
    msg = getattr(update, "effective_message", None)
    user = getattr(update, "effective_user", None)
    if not msg or not user or not getattr(msg, "text", None):
        return
    txt = str(msg.text).strip()
    low = txt.lower()
    if "elisha" not in low:
        return

    is_del = bool(re.search(r"\b(delete|hatao|clear|saaf)\b", low) and re.search(r"\b(chat|history|messages?)\b", low))
    is_hist = bool(re.search(r"\b(chat\s*history|chats?\s*dikhao|chat\s*do|chat\s*record|history\s*do)\b", low))
    if not (is_del or is_hist):
        return

    if not _is_owner_uid(user.id):
        await msg.reply_text("👑 Chat History sirf Owner access kar sakte hain.")
        return

    if is_del:
        await cmd_delchathistory(update, context)
        return

    target, rk = await _resolve_target_from_message(msg, txt.split())
    if not target:
        await msg.reply_text("🕵️ Kisi user ke message par reply karke ya `@username` / `User ID` mention karke likhein:\n`ELISHA iska chat history do 24h`", parse_mode="Markdown")
        return
    await _send_history_response(msg, int(target["user_id"]), rk, pid=0, send_png_first=True)


async def handle_v34_callback(update: Any, context: Any) -> None:
    cq = getattr(update, "callback_query", None)
    user = getattr(update, "effective_user", None)
    if not cq or not user:
        return
    if not _is_owner_uid(user.id):
        await cq.answer("👑 Owner only!", show_alert=True)
        return

    parts = str(cq.data or "").split(":")
    if len(parts) < 6 or parts[0] != "v34ch":
        await cq.answer()
        return

    action = parts[1]
    uid = int(parts[2]) if parts[2].isdigit() else 0
    rk = ch.normalize_range_key(parts[3])
    pid = int(parts[4]) if parts[4].isdigit() else 0
    page = int(parts[5]) if parts[5].isdigit() else 1

    if action == "noop":
        await cq.answer()
        return

    msg = cq.message
    if action in ("test", "testpng"):
        await cq.answer("🧪 Generating 2-User Sample PNG Card...")
        sample = ch.build_sample_test_history()
        kb = _build_history_keyboard(10001, "24h", 20002, 1, 1, sample["top_partners"], is_sample=True)
        png_bytes = await asyncio.to_thread(ch.render_chat_card_png, sample)
        bio = io.BytesIO(png_bytes)
        bio.name = "ELISHA_Sample_2User_Chat_Card.png"
        await msg.reply_photo(
            photo=bio,
            caption="🧪 <b>Sample 2-User PNG Chat Card</b>\n💬 <b>Rahul Verma ↔ Priya Sharma</b>",
            parse_mode="HTML",
            reply_markup=kb,
        )
        return

    if action == "testtxt":
        await cq.answer("📝 Showing Sample Text View")
        sample = ch.build_sample_test_history()
        kb = _build_history_keyboard(10001, "24h", 20002, 1, 1, sample["top_partners"], is_sample=True)
        await msg.reply_text(ch.format_chat_history_text_html(sample), parse_mode="HTML", reply_markup=kb)
        return

    if action == "askdel":
        await cq.answer()
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup  # type: ignore
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton(f"✅ Yes, Delete ({rk.upper()})", callback_data=f"v34ch:delok:{uid}:{rk}:{pid}:1"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"v34ch:txt:{uid}:{rk}:{pid}:{page}"),
        ]])
        scope_txt = f"2-User Chat ({uid} ↔ {pid})" if pid else f"User {uid}"
        await msg.reply_text(
            f"⚠️ <b>Confirm Delete Chat History?</b>\n"
            f"Target: <b>{scope_txt}</b> · Range: <b>{ch.RANGE_LABELS[rk]}</b>",
            parse_mode="HTML",
            reply_markup=kb,
        )
        return

    if action == "delok":
        res = await asyncio.to_thread(ch.delete_user_chat_history, uid, range_key=rk, partner_user_id=pid or None)
        await cq.answer(f"🗑️ Deleted {res['deleted_count']} messages!", show_alert=True)
        try:
            await msg.edit_text(
                f"✅ <b>Chat History Deleted!</b>\n"
                f"🗑️ Removed: <b>{res['deleted_count']}</b> message(s)\n"
                f"📍 Scope: <code>{ch._esc_html(res['scope'])}</code>",
                parse_mode="HTML",
            )
        except Exception:
            await msg.reply_text(f"✅ Deleted {res['deleted_count']} messages ({res['scope']}).")
        return

    data = await asyncio.to_thread(ch.get_user_chat_history, uid, range_key=rk, partner_user_id=pid or None, page=page, per_page=14)
    kb = _build_history_keyboard(uid, data["range_key"], pid, data["page"], data["total_pages"], data["top_partners"])

    if action == "png":
        await cq.answer("🖼️ Rendering PNG Chat Card...")
        png_bytes = await asyncio.to_thread(ch.render_chat_card_png, data)
        bio = io.BytesIO(png_bytes)
        bio.name = f"ELISHA_Chat_{uid}_{rk}.png"
        t = data["target"]
        p = data.get("partner")
        pair_txt = f"{t['full_name']} ↔ {p['full_name']}" if p else f"{t['full_name']} (ID: {uid})"
        await msg.reply_photo(
            photo=bio,
            caption=f"🖼️ <b>{ch._esc_html(pair_txt)}</b> · <i>{ch._esc_html(data['range_label'])}</i> · {data['total_messages']} msg(s)",
            parse_mode="HTML",
            reply_markup=kb,
        )
        return

    # Default: txt view
    await cq.answer("📝 Loading Text View...")
    html = ch.format_chat_history_text_html(data)
    if getattr(msg, "text", None):
        try:
            await msg.edit_text(html, parse_mode="HTML", reply_markup=kb)
            return
        except Exception:
            pass
    await msg.reply_text(html, parse_mode="HTML", reply_markup=kb)


_V34_REGISTERED_APPS: set[int] = set()


def register_v34_handlers_on_app(application: Any) -> None:
    app_id = id(application)
    if app_id in _V34_REGISTERED_APPS or getattr(application, "_v34_chathistory_registered", False):
        return
    try:
        from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters  # type: ignore

        # 1) Passive non-blocking logger on group -10 (captures every message without blocking commands!)
        application.add_handler(MessageHandler(filters.ALL & ~filters.StatusUpdate.ALL, handle_passive_chat_logger), group=61)
        # 2) Owner commands
        application.add_handler(CommandHandler("chathistory", cmd_chathistory), group=1)
        application.add_handler(CommandHandler("delchathistory", cmd_delchathistory), group=1)
        application.add_handler(CommandHandler("chathistory_test", cmd_chathistory_test), group=1)
        # 3) Natural language trigger ("ELISHA iska chat history do ...")
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_natural_elisha_chathistory), group=2)
        # 4) Inline keyboard callbacks
        application.add_handler(CallbackQueryHandler(handle_v34_callback, pattern=r"^v34ch:"), group=1)

        _V34_REGISTERED_APPS.add(app_id)
        try:
            setattr(application, "_v34_chathistory_registered", True)
        except Exception:
            pass
        logger.info("✨ ELISHA v34.0 Chat History Logger + PNG Card + Delete handlers registered cleanly!")
    except Exception as exc:
        logger.warning("Could not register v34 handlers: %s", exc)


def install_v34_ptb_autohook() -> bool:
    """Safely wraps telegram.ext.ApplicationBuilder.build once so ANY bot Application gets v34 handlers automatically."""
    global _APP_HOOKED
    if _APP_HOOKED:
        return True
    try:
        from telegram.ext import ApplicationBuilder  # type: ignore
        orig_build = ApplicationBuilder.build

        def _v34_build(self: Any) -> Any:
            app = orig_build(self)
            register_v34_handlers_on_app(app)
            return app

        ApplicationBuilder.build = _v34_build  # type: ignore[method-assign]
        _APP_HOOKED = True
        return True
    except Exception as exc:
        logger.debug("ApplicationBuilder autohook deferred: %s", exc)
        return False
