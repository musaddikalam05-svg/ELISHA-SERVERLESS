"""ELISHA — Custom ON Notification Manager for Night Mode & Class/Day Mode."""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import html
import json
import os
from pathlib import Path
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

ROOT = Path(__file__).resolve().parents[2]
STORE_FILE = ROOT / "app" / "data" / "quiet_notif_custom.json"
OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
PREFIX = "qnotif:"

DEFAULT_ON_CAPTION = (
    "✨────────────────────────✨\n"
    "✦ ⋆ ✧\n"
    "❓ <b>{ DOUBTS DISCUSSION }</b> is open! ✨\n"
    "<i>Got a question? Ask it there any time — that's what it's for!</i> ✨\n"
    "✨────────────────────────✨"
)


def _load_store() -> dict[str, Any]:
    try:
        if STORE_FILE.exists():
            data = json.loads(STORE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _save_store(data: dict[str, Any]) -> None:
    STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, STORE_FILE)


def get_quiet_notif_cfg(chat_id: int, mode: str) -> dict[str, Any]:
    mode_key = "day" if str(mode).lower() == "day" else "night"
    raw = _load_store()
    g = raw.get(str(int(chat_id)), {})
    m = g.get(mode_key, {}) if isinstance(g, dict) else {}
    return {
        "custom_msg": m.get("custom_msg") if isinstance(m.get("custom_msg"), str) and m.get("custom_msg").strip() else None,
        "with_card": bool(m.get("with_card", True)),
    }


def update_quiet_notif_cfg(chat_id: int, mode: str, **changes) -> dict[str, Any]:
    mode_key = "day" if str(mode).lower() == "day" else "night"
    raw = _load_store()
    cid_str = str(int(chat_id))
    g = raw.get(cid_str)
    if not isinstance(g, dict):
        g = {}
    cur = get_quiet_notif_cfg(chat_id, mode_key)
    cur.update(changes)
    g[mode_key] = {
        "custom_msg": cur["custom_msg"],
        "with_card": bool(cur["with_card"]),
    }
    raw[cid_str] = g
    _save_store(raw)
    return g[mode_key]


def render_effective_on_text(chat_id: int, mode: str, start_text: str = "", end_text: str = "") -> str:
    cfg = get_quiet_notif_cfg(chat_id, mode)
    custom = cfg.get("custom_msg")
    if not custom:
        return DEFAULT_ON_CAPTION
    mode_label = "Class Mode" if str(mode).lower() == "day" else "Night Mode"
    return (
        custom.replace("{start}", start_text)
        .replace("{end}", end_text)
        .replace("{mode}", mode_label)
    )


def _render_menu(chat_id: int, mode: str) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_quiet_notif_cfg(chat_id, mode)
    title = "☀️ Class Mode" if mode == "day" else "🌙 Night Mode"
    msg_status = "✅ Custom Message Active" if cfg["custom_msg"] else "📄 Default Message"
    card_on = cfg["with_card"]
    back_cb = f"settings_daymode:{chat_id}" if mode == "day" else f"settings_nightmode:{chat_id}"

    preview_snip = html.escape((cfg["custom_msg"] or "Default Doubts Discussion banner text")[:180])
    text = (
        f"📝 <b>{title} — ON Notification Settings</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Message:</b> {msg_status}\n"
        f"• <b>With Card (PNG Banner):</b> {'🟢 ON' if card_on else '🔴 OFF (Text Only)'}\n\n"
        f"<b>Current Text:</b>\n<blockquote>{preview_snip}</blockquote>\n"
        "<i>Placeholders supported:</i> <code>{start}</code>, <code>{end}</code>, <code>{mode}</code>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✏️ Edit Message", callback_data=f"{PREFIX}{chat_id}:{mode}:edit"),
            InlineKeyboardButton("👁️ Preview", callback_data=f"{PREFIX}{chat_id}:{mode}:preview"),
        ],
        [
            InlineKeyboardButton(
                f"🖼️ With Card: {'🟢 ON' if card_on else '🔴 OFF'}",
                callback_data=f"{PREFIX}{chat_id}:{mode}:card",
            ),
        ],
        [
            InlineKeyboardButton("🔄 Off / Reset to Default", callback_data=f"{PREFIX}{chat_id}:{mode}:default"),
        ],
        [
            InlineKeyboardButton("⬅️ Back", callback_data=back_cb),
            InlineKeyboardButton("🏠 Dashboard", callback_data=f"settings_group:{chat_id}"),
        ],
    ])
    return text, kb


async def _safe_edit(q, text: str, kb: InlineKeyboardMarkup) -> None:
    try:
        await q.edit_message_text(text, reply_markup=kb, parse_mode="HTML")
    except TelegramError as exc:
        if "message is not modified" not in str(exc).lower() and q.message:
            await q.message.reply_text(text, reply_markup=kb, parse_mode="HTML")


async def _qnotif_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or (not _elisha_is_owner(user.id)):
        return
    data = q.data or ""
    if not data.startswith(PREFIX):
        return

    parts = data.split(":")
    if len(parts) < 4:
        return
    chat_id = int(parts[1])
    mode = "day" if parts[2] == "day" else "night"
    act = parts[3]

    if act == "open":
        context.user_data.pop("qnotif_edit", None)
        await q.answer()
        txt, kb = _render_menu(chat_id, mode)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "card":
        cfg = get_quiet_notif_cfg(chat_id, mode)
        nv = not cfg["with_card"]
        update_quiet_notif_cfg(chat_id, mode, with_card=nv)
        await q.answer(f"With Card {'ON' if nv else 'OFF'}")
        txt, kb = _render_menu(chat_id, mode)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "default":
        update_quiet_notif_cfg(chat_id, mode, custom_msg=None)
        await q.answer("Reset to Default notification message!")
        txt, kb = _render_menu(chat_id, mode)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "edit":
        await q.answer()
        context.user_data["qnotif_edit"] = {"chat_id": chat_id, "mode": mode}
        title = "☀️ Class Mode" if mode == "day" else "🌙 Night Mode"
        await _safe_edit(
            q,
            f"✏️ <b>Edit {title} ON Notification Message</b>\n\n"
            'Send your new notification message (HTML formatting supported: <code>&lt;b&gt;</code>, <code>&lt;i&gt;</code>, <code>&lt;code&gt;</code>).\n'
            "• Placeholders: <code>{start}</code>, <code>{end}</code>, <code>{mode}</code>\n"
            "• Send <code>/cancel</code> to return without changes.",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"{PREFIX}{chat_id}:{mode}:open")]]),
        )
        raise ApplicationHandlerStop

    if act == "preview":
        await q.answer("Sending live preview...")
        from app.services.quiet_mode_service import (
            _build_notification_button,
            format_minute,
            get_group_quiet_mode,
        )
        from app.services.mode_banner_card import build_mode_banner_async

        qcfg = await get_group_quiet_mode(chat_id)
        if mode == "day":
            start_text = format_minute(qcfg["day_start_minute"])
            end_text = format_minute(qcfg["day_end_minute"])
            admins_exempt = bool(qcfg["day_admins_exempt"])
        else:
            start_text = format_minute(qcfg["night_start_minute"])
            end_text = format_minute(qcfg["night_end_minute"])
            admins_exempt = bool(qcfg["night_admins_exempt"])

        ncfg = get_quiet_notif_cfg(chat_id, mode)
        caption = render_effective_on_text(chat_id, mode, start_text, end_text)
        reply_markup = await _build_notification_button(context.bot, chat_id, mode, qcfg)

        try:
            if ncfg["with_card"]:
                banner = await build_mode_banner_async(
                    context.bot,
                    mode=mode,
                    is_on=True,
                    start_text=start_text,
                    end_text=end_text,
                    admins_exempt=admins_exempt,
                )
                await context.bot.send_photo(
                    chat_id=user.id,
                    photo=banner,
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=reply_markup,
                )
            else:
                await context.bot.send_message(
                    chat_id=user.id,
                    text=caption,
                    parse_mode="HTML",
                    reply_markup=reply_markup,
                )
        except TelegramError as exc:
            await context.bot.send_message(chat_id=user.id, text=f"⚠️ Preview failed (check HTML tags): {exc}")
        raise ApplicationHandlerStop


async def _qnotif_cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    if not user or (not _elisha_is_owner(user.id)) or not msg:
        return
    pending = context.user_data.pop("qnotif_edit", None)
    if not isinstance(pending, dict):
        return
    chat_id = int(pending["chat_id"])
    mode = pending["mode"]
    txt, kb = _render_menu(chat_id, mode)
    await msg.reply_text("❌ <b>Cancelled — no changes made.</b>\n\n" + txt, reply_markup=kb, parse_mode="HTML")
    raise ApplicationHandlerStop


async def _qnotif_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    if not user or (not _elisha_is_owner(user.id)) or not msg or not msg.text:
        return
    pending = context.user_data.get("qnotif_edit")
    if not isinstance(pending, dict):
        return

    raw_text = msg.text.strip()
    if raw_text.lower() == "/cancel":
        await _qnotif_cancel_cmd(update, context)
        return

    chat_id = int(pending["chat_id"])
    mode = pending["mode"]
    update_quiet_notif_cfg(chat_id, mode, custom_msg=raw_text[:1000])
    context.user_data.pop("qnotif_edit", None)
    txt, kb = _render_menu(chat_id, mode)
    await msg.reply_text("✅ <b>Custom ON Notification saved!</b>\n\n" + txt, reply_markup=kb, parse_mode="HTML")
    raise ApplicationHandlerStop


def register_quiet_notif_custom_handlers(application) -> None:
    application.add_handler(CallbackQueryHandler(_qnotif_callback, pattern=r"^qnotif:-?\d+:(?:day|night):"), group=-61)
    application.add_handler(
        CommandHandler("cancel", _qnotif_cancel_cmd, filters=filters.ChatType.PRIVATE & filters.User(_elisha_get_owner_ids())),
        group=-61,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND & filters.User(_elisha_get_owner_ids()),
            _qnotif_text_input,
        ),
        group=-61,
    )

