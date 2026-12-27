# -*- coding: utf-8 -*-
"""✨ELISHA v51 Pro — Telegram /font Interactive 100-Font & Symbol Studio (20 Per Page + 1-Tap Apply to Mini App Profile)."""
from __future__ import annotations

import asyncio
import html
import logging
import time
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.services import font_studio_v51 as fs

logger = logging.getLogger("elisha.font_studio_v51")

# Per-user live state: {uid: {"text": str, "page": int, "frame": str, "awaiting_text": bool, "ts": float}}
_USER_FONT_STATE: dict[int, dict[str, Any]] = {}
_STATE_TTL_SEC = 3600 * 6


def _get_state(user_id: int, default_name: str = "ELISHA") -> dict[str, Any]:
    now = time.time()
    # Prune old states periodically
    if len(_USER_FONT_STATE) > 400:
        for k, v in list(_USER_FONT_STATE.items()):
            if (now - float(v.get("ts") or 0)) > _STATE_TTL_SEC:
                _USER_FONT_STATE.pop(k, None)
    st = _USER_FONT_STATE.get(user_id)
    if st is None:
        st = {
            "text": fs.clean_input_text(default_name, "ELISHA"),
            "page": 1,
            "frame": "none",
            "awaiting_text": False,
            "ts": now,
        }
        _USER_FONT_STATE[user_id] = st
    else:
        st["ts"] = now
    return st


def _render_telegram_font_view(
    uid: int,
    text: str,
    page: int = 1,
    frame_id: str = "none",
    *,
    flash: str = "",
) -> tuple[str, InlineKeyboardMarkup]:
    data = fs.render_font_page(text, page=page, per_page=20, frame_id=frame_id)
    pg = int(data["page"])
    tot_p = int(data["total_pages"])
    start_n = (pg - 1) * 20 + 1
    end_n = min(data["total"], start_n + len(data["items"]) - 1)

    lines = [
        f"✨ <b>ELISHA 100-FONT &amp; SYMBOL STUDIO</b>",
        f"📝 <b>Text:</b> <code>{html.escape(data['text'])}</code>  ·  🎭 <b>Frame:</b> <b>{html.escape(data['frame_label'])}</b>",
        f"📄 <b>Page {pg}/{tot_p}</b> (Fonts <b>#{start_n}–#{end_n}</b> of <b>{data['total']}</b>) · <i>Tap any style to Copy!</i>",
        "━━━━━━━━━━━━━━━━━━",
    ]
    for it in data["items"]:
        lines.append(f"<b>{it['id']:02d}.</b> <code>{html.escape(it['styled'])}</code>")

    if flash:
        lines.extend(["", flash])

    # Direct page jump row [1] 2 3 4 5
    page_btns = [
        InlineKeyboardButton(
            f"• {p} •" if p == pg else str(p),
            callback_data=f"fnt51:pg:{uid}:{p}",
        )
        for p in range(1, tot_p + 1)
    ]
    prev_p = tot_p if pg <= 1 else pg - 1
    next_p = 1 if pg >= tot_p else pg + 1

    kb = InlineKeyboardMarkup(
        [
            page_btns,
            [
                InlineKeyboardButton("◀️ Prev 20", callback_data=f"fnt51:pg:{uid}:{prev_p}"),
                InlineKeyboardButton("🎲 Random", callback_data=f"fnt51:rand:{uid}"),
                InlineKeyboardButton("Next 20 ▶️", callback_data=f"fnt51:pg:{uid}:{next_p}"),
            ],
            [
                InlineKeyboardButton(f"🎭 Frame: {data['frame_label']}", callback_data=f"fnt51:frames:{uid}"),
                InlineKeyboardButton("✏️ Change Text", callback_data=f"fnt51:asktxt:{uid}"),
            ],
            [
                InlineKeyboardButton("👤 Apply Font to Mini App Profile", callback_data=f"fnt51:pick:{uid}:{pg}"),
            ],
        ]
    )
    return "\n".join(lines), kb


def _render_frame_picker(uid: int, cur_frame: str, cur_page: int) -> tuple[str, InlineKeyboardMarkup]:
    txt = (
        "🎭 <b>PICK SYMBOL FRAME / DECORATOR (24 Styles)</b>\n"
        "Koi bhi frame choose karo — woh aage saare 100 fonts ke upar live apply ho jayega!"
    )
    rows: list[list[InlineKeyboardButton]] = []
    buf: list[InlineKeyboardButton] = []
    for fr in fs.SYMBOL_FRAMES:
        mark = "✅ " if fr["id"] == cur_frame else ""
        buf.append(
            InlineKeyboardButton(
                f"{mark}{fr['label']}",
                callback_data=f"fnt51:setfr:{uid}:{fr['id']}",
            )
        )
        if len(buf) == 3:
            rows.append(buf)
            buf = []
    if buf:
        rows.append(buf)
    rows.append([InlineKeyboardButton("⬅️ Back to Fonts", callback_data=f"fnt51:pg:{uid}:{cur_page}")])
    return txt, InlineKeyboardMarkup(rows)


def _render_apply_picker(uid: int, text: str, page: int, frame_id: str) -> tuple[str, InlineKeyboardMarkup]:
    data = fs.render_font_page(text, page=page, per_page=20, frame_id=frame_id)
    pg = int(data["page"])
    start_n = (pg - 1) * 20 + 1
    end_n = min(data["total"], start_n + len(data["items"]) - 1)

    lines = [
        f"👤 <b>APPLY TO MINI APP PROFILE (Page {pg}/5 · #{start_n}–#{end_n})</b>",
        "Niche font number tap karo — seedha aapke <b>✨ELISHA ACADEMY Profile Name</b> me save ho jayega!\n",
    ]
    for it in data["items"]:
        lines.append(f"<b>{it['id']:02d}.</b> {html.escape(it['styled'])}")

    rows: list[list[InlineKeyboardButton]] = []
    buf: list[InlineKeyboardButton] = []
    for it in data["items"]:
        buf.append(InlineKeyboardButton(f"#{it['id']:02d}", callback_data=f"fnt51:apply:{uid}:{it['id']}"))
        if len(buf) == 5:
            rows.append(buf)
            buf = []
    if buf:
        rows.append(buf)
    rows.append([InlineKeyboardButton("⬅️ Back to Page", callback_data=f"fnt51:pg:{uid}:{pg}")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def cmd_font_studio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """100+ Stylish Unicode Fonts & Symbol Studio (20 per page + Mini App Profile Apply)."""
    user = update.effective_user
    msg = update.effective_message
    if not user or not msg:
        return

    uid = int(user.id)
    default_nm = (user.first_name or user.username or "ELISHA").strip()
    st = _get_state(uid, default_nm)

    args = list(context.args or [])
    page = 1
    if args:
        # Support optional trailing page number like `/font Musaddik 3`
        if len(args) >= 2 and args[-1].isdigit() and 1 <= int(args[-1]) <= 5:
            page = int(args.pop())
        st["text"] = fs.clean_input_text(" ".join(args), default_nm)
    elif not st.get("text"):
        st["text"] = fs.clean_input_text(default_nm, "ELISHA")

    st["page"] = page
    st["awaiting_text"] = False

    body, kb = _render_telegram_font_view(uid, st["text"], page=st["page"], frame_id=st["frame"])
    await msg.reply_text(body, parse_mode=ParseMode.HTML, reply_markup=kb)


async def on_font_studio_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cq = update.callback_query
    user = update.effective_user
    if not cq or not user or not cq.data:
        return

    parts = cq.data.split(":")
    if len(parts) < 3 or parts[0] != "fnt51":
        return

    act = parts[1]
    try:
        owner_uid = int(parts[2])
    except ValueError:
        await cq.answer("Invalid button.", show_alert=True)
        return

    if int(user.id) != owner_uid:
        await cq.answer("Apna /font open karo — yeh dusre user ka studio hai!", show_alert=True)
        return

    st = _get_state(owner_uid, user.first_name or "ELISHA")

    async def _edit(t: str, kb: InlineKeyboardMarkup) -> None:
        try:
            await cq.edit_message_text(t, parse_mode=ParseMode.HTML, reply_markup=kb)
        except BadRequest as exc:
            if "not modified" not in str(exc).lower():
                raise

    if act == "pg" and len(parts) >= 4:
        await cq.answer()
        st["page"] = max(1, min(5, int(parts[3])))
        st["awaiting_text"] = False
        body, kb = _render_telegram_font_view(owner_uid, st["text"], page=st["page"], frame_id=st["frame"])
        await _edit(body, kb)
        return

    if act == "frames":
        await cq.answer()
        body, kb = _render_frame_picker(owner_uid, st["frame"], st["page"])
        await _edit(body, kb)
        return

    if act == "setfr" and len(parts) >= 4:
        fr_id = parts[3]
        if fr_id in fs.FRAME_BY_ID:
            st["frame"] = fr_id
        await cq.answer(f"Frame: {fs.FRAME_BY_ID[st['frame']]['label']}")
        body, kb = _render_telegram_font_view(owner_uid, st["text"], page=st["page"], frame_id=st["frame"])
        await _edit(body, kb)
        return

    if act == "rand":
        combo = fs.render_random_combo(st["text"])
        await cq.answer(f"🎲 #{combo['id']} {combo['name']}")
        flash = (
            f"🎲 <b>Random Pick (#{combo['id']} {html.escape(combo['name'])} + {html.escape(combo['frame_label'])}):</b>\n"
            f"<code>{html.escape(combo['styled'])}</code>"
        )
        body, kb = _render_telegram_font_view(owner_uid, st["text"], page=st["page"], frame_id=st["frame"], flash=flash)
        await _edit(body, kb)
        return

    if act == "asktxt":
        await cq.answer()
        is_dm = bool(cq.message and cq.message.chat and cq.message.chat.type == "private")
        if is_dm:
            st["awaiting_text"] = True
            await _edit(
                "✏️ <b>Send Your Custom Text / Name</b>\n\n"
                "Abhi koi bhi naam ya text bhejo (max 40 chars) — main turant uske <b>100 stylish fonts</b> dikha dunga!\n"
                "<i>Cancel karne ke liye <code>cancel</code> likho.</i>",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"fnt51:pg:{owner_uid}:{st['page']}")]]),
            )
        else:
            await cq.answer("Group me aise bhejo: /font Your Name", show_alert=True)
        return

    if act == "pick" and len(parts) >= 4:
        await cq.answer()
        pg = max(1, min(5, int(parts[3])))
        st["page"] = pg
        body, kb = _render_apply_picker(owner_uid, st["text"], pg, st["frame"])
        await _edit(body, kb)
        return

    if act == "apply" and len(parts) >= 4:
        font_id = max(1, min(100, int(parts[3])))
        rendered = fs.render_single_font(st["text"], font_id, st["frame"])
        styled_name = str(rendered["styled"])[:48]
        try:
            from app.services import miniapp_profile_gmail_v49 as pg49
            await asyncio.to_thread(pg49.update_user_profile, owner_uid, display_name=styled_name)
            await cq.answer("✅ Mini App Profile Name Updated!", show_alert=False)
            flash = (
                f"✅ <b>Applied to your ✨ELISHA ACADEMY Profile!</b>\n"
                f"👤 New Name: <code>{html.escape(styled_name)}</code>"
            )
        except Exception as exc:
            await cq.answer("⚠️ Could not save to profile", show_alert=True)
            flash = f"⚠️ <b>Profile save failed:</b> <code>{html.escape(str(exc)[:140])}</code>"
        body, kb = _render_telegram_font_view(owner_uid, st["text"], page=st["page"], frame_id=st["frame"], flash=flash)
        await _edit(body, kb)
        return


async def on_font_dm_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Capture user's custom text in DM right after tapping '✏️ Change Text'."""
    user = update.effective_user
    msg = update.effective_message
    if not user or not msg or not msg.text:
        return
    uid = int(user.id)
    st = _USER_FONT_STATE.get(uid)
    if not st or not st.get("awaiting_text"):
        return

    raw = msg.text.strip()
    st["awaiting_text"] = False
    if raw.lower() == "cancel":
        body, kb = _render_telegram_font_view(uid, st["text"], page=st["page"], frame_id=st["frame"])
        await msg.reply_text(body, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()

    st["text"] = fs.clean_input_text(raw, user.first_name or "ELISHA")
    st["page"] = 1
    body, kb = _render_telegram_font_view(uid, st["text"], page=1, frame_id=st["frame"])
    await msg.reply_text(body, parse_mode=ParseMode.HTML, reply_markup=kb)
    raise ApplicationHandlerStop()


def register_font_studio_v51(application: Application) -> None:
    application.add_handler(CommandHandler(["font", "fonts"], cmd_font_studio), group=-5)
    application.add_handler(CallbackQueryHandler(on_font_studio_callback, pattern=r"^fnt51:"), group=-5)
    application.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, on_font_dm_text_input),
        group=-4,
    )
    logger.info("✨ ELISHA v51 100-Font & Symbol Studio (/font) registered cleanly.")
