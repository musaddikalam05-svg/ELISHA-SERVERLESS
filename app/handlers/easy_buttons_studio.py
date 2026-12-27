# -*- coding: utf-8 -*-
"""app/handlers/easy_buttons_studio.py — Complete Card & Easy Button DM Studio + Group Preview (v118.1).

100% English interface:
  - `/buttons` / `/easybuttons`: Master DM Hub (64 slots across 8 categories)
  - `ebtn:open:<slot>:<cid>`: Focused, isolated Complete Card Editor (Text + Quotes + Buttons + Preview)
    * Shows CURRENT existing text & buttons immediately (never blank!)
    * Launches isolated `/button-studio` WebApp (`scope=single` — zero 64-slot clutter!)
    * Lets admin edit Message Text directly in DM (preserving Telegram native Quotes, Expandable Quotes & Premium Emojis!)
    * Lets admin edit Buttons in DM with easy syntax (`Title - t.me/Link && Title 2 - popup: Text | red`)
    * Toggle Read-Only Group Preview button ON/OFF
  - Global `ebpop:` handler for all Popup & Alert inline buttons across every group & DM.
"""
from __future__ import annotations

import contextlib
import html
import logging
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, WebAppInfo
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.config.owners import is_owner_user as _elisha_is_owner
from app.services import easy_buttons_pro as ebp

HTML = ParseMode.HTML
_WIZ_KEY = "elisha_ebtn_wizard"
logger = logging.getLogger("elisha.easy_buttons_studio")


def _cache_bot_username_safe(bot) -> None:
    """Safely cache bot username without raising RuntimeError on uninitialized PTB v22 ExtBot."""
    try:
        if bot is None:
            return
        un = getattr(bot, "username", None)
        if un:
            ebp.set_cached_bot_username(un)
    except Exception:
        pass


def _extract_rich_html(msg) -> str:
    """Preserve native Telegram Quotes (<blockquote>), Expandable Quotes, Bold/Italic/Spoiler,
    Premium Custom Emojis (<tg-emoji>), AND raw HTML tags typed manually!"""
    raw_plain = (getattr(msg, "text", None) or getattr(msg, "caption", None) or "").strip()
    entities = getattr(msg, "entities", None) or getattr(msg, "caption_entities", None) or ()
    if not entities:
        return raw_plain
    html_out = (
        getattr(msg, "text_html", None)
        or getattr(msg, "caption_html", None)
        or raw_plain
    ).strip()
    safe_tag_re = re.compile(
        r"&lt;(/?(?:b|strong|i|em|u|ins|s|strike|del|code|pre|blockquote(?:\s+expandable)?|tg-spoiler|a(?:\s+href=[^&]+)?|tg-emoji(?:\s+emoji-id=[^&]+)?))&gt;",
        re.I,
    )
    return safe_tag_re.sub(lambda m: "<" + m.group(1).replace("&quot;", '"') + ">", html_out)


async def _can_edit_slot(bot, user_id: int, chat_id: int) -> bool:
    if _elisha_is_owner(user_id):
        return True
    if int(chat_id or 0) == 0:
        return False
    try:
        cm = await bot.get_chat_member(int(chat_id), int(user_id))
        return str(getattr(cm, "status", "") or "").lower() in ("creator", "administrator")
    except Exception:
        return False


async def _safe_edit(query, text: str, kb: InlineKeyboardMarkup) -> None:
    try:
        await query.edit_message_text(text, reply_markup=kb, parse_mode=HTML, disable_web_page_preview=True)
    except TelegramError as exc:
        if "message is not modified" not in str(exc).lower() and query.message:
            await query.message.reply_text(text, reply_markup=kb, parse_mode=HTML, disable_web_page_preview=True)


def _render_hub_home(user_id: int, chat_id: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    counts = ebp.get_all_configured_counts(chat_id)
    active_slots = len(counts)
    scope_lbl = f"Group <code>{chat_id}</code>" if chat_id else "Global Default (All Groups)"

    lines = [
        "⚡ <b>ELISHA COMPLETE CARD &amp; BUTTON STUDIO</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Scope:</b> {scope_lbl}",
        f"• <b>Customized Slots:</b> <code>{active_slots} / {len(ebp.SLOT_CATALOG)}</code>",
        "• <b>Full Control:</b> Message Text · Quotes &amp; Expandable Quotes · Colored Buttons · Group Preview",
        "• <b>☁️ Cloud Vault Sync:</b> <code>data/easy_buttons_vault.json ✅</code>",
        "",
        "<i>Choose a category below, or launch the Master Visual Studio:</i>",
    ]

    webapp_url = ebp.build_studio_webapp_url(
        user_id=user_id,
        slot_key="yakeen_announcement",
        chat_id=chat_id,
        allow_all_slots=True,
    )
    kb_rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton("⚡ Open Master Visual Studio (All 64 Slots)", web_app=WebAppInfo(url=webapp_url))],
    ]

    cat_row: list[InlineKeyboardButton] = []
    for cid_key, clabel, _ in ebp.CATEGORIES:
        cat_slots = [s for s in ebp.SLOT_CATALOG if s[2] == cid_key]
        done_c = sum(1 for s in cat_slots if counts.get(s[0]))
        badge = f" ({done_c}/{len(cat_slots)})" if done_c else f" ({len(cat_slots)})"
        cat_row.append(InlineKeyboardButton(f"{clabel}{badge}", callback_data=f"ebtn:cat:{cid_key}:{chat_id}:0"))
        if len(cat_row) == 2:
            kb_rows.append(cat_row)
            cat_row = []
    if cat_row:
        kb_rows.append(cat_row)

    if chat_id:
        kb_rows.append([
            InlineKeyboardButton("🌐 Switch to Global Scope", callback_data="ebtn:hub:0"),
            InlineKeyboardButton("⬅️ Group Settings", callback_data=f"settings_group:{chat_id}"),
        ])
    else:
        kb_rows.append([InlineKeyboardButton("🔄 Refresh Hub", callback_data="ebtn:hub:0")])

    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


def _render_category(user_id: int, cat_id: str, chat_id: int = 0, page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    cat_info = next((c for c in ebp.CATEGORIES if c[0] == cat_id), ("modes", "Slots", ""))
    slots = [s for s in ebp.SLOT_CATALOG if s[2] == cat_id]
    per_page = 8
    total_pages = max(1, (len(slots) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    chunk = slots[page * per_page : (page + 1) * per_page]

    counts = ebp.get_all_configured_counts(chat_id)
    lines = [
        f"<b>{html.escape(cat_info[1])}</b>  (Page {page + 1}/{total_pages})",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"<i>{html.escape(cat_info[2])}</i>\n",
        "Select any item to view its existing content and edit text, quotes &amp; buttons:",
    ]

    kb_rows: list[list[InlineKeyboardButton]] = []
    for sk, lbl, _, icon, per_g, _ in chunk:
        eff_cid = chat_id if per_g else 0
        tag = " ✅" if counts.get(sk) else ""
        kb_rows.append([InlineKeyboardButton(f"{icon} {lbl}{tag}", callback_data=f"ebtn:open:{sk}:{eff_cid}")])

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀️ Prev", callback_data=f"ebtn:cat:{cat_id}:{chat_id}:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ▶️", callback_data=f"ebtn:cat:{cat_id}:{chat_id}:{page + 1}"))
    if nav:
        kb_rows.append(nav)

    kb_rows.append([InlineKeyboardButton("⬅️ Back to Categories", callback_data=f"ebtn:hub:{chat_id}")])
    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


def _render_slot_editor(
    user_id: int,
    slot_key: str,
    chat_id: int = 0,
    note: str = "",
    *,
    input_mode: str = "buttons",
) -> tuple[str, InlineKeyboardMarkup]:
    """Focused, isolated Complete Card Editor (100% English) showing EXISTING text + buttons!"""
    meta = ebp.SLOT_MAP.get(slot_key) or {
        "key": slot_key,
        "label": slot_key,
        "icon": "✨",
        "category": "modes",
        "desc": "Complete message & button editor",
    }
    st = ebp.get_slot_full_state(slot_key, chat_id)
    rows = st["rows"]
    src = ebp.rows_to_dm_source(rows)
    scope_lbl = f"Group <code>{chat_id}</code>" if chat_id else "Global Default"
    src_badge = {"custom": "✨ Custom Saved", "native": "📌 Existing Config"}.get(st["source"], "📄 Built-in Default")
    gpb_on = bool(st["group_preview_btn"])

    text_preview = (st["text"] or "").strip()
    if len(text_preview) > 360:
        text_preview = text_preview[:360] + "…"
    safe_text_preview = html.escape(text_preview) if text_preview else "<i>(Uses default message)</i>"

    lines = [
        f"{meta['icon']} <b>{html.escape(meta['label'])}</b>",
        f"<i>Scope: {scope_lbl}  •  Status: {src_badge}</i>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"<b>📄 Current Message Preview:</b>\n<blockquote>{safe_text_preview}</blockquote>",
    ]
    if st.get("media_note"):
        lines.append(f"🖼️ <b>Media:</b> <code>{html.escape(st['media_note'])}</code>")

    if src:
        lines.append(f"<b>🔘 Current Buttons ({sum(len(r) for r in rows)}):</b>\n<pre>{html.escape(src[:500])}</pre>")
    elif st.get("fixed_rows"):
        lines.append("<b>🔘 Current Buttons:</b> <i>Built-in batch selector buttons active (add extra buttons below them!)</i>")
    else:
        lines.append("<b>🔘 Current Buttons:</b> <i>None added yet</i>")

    lines.append(f"👁 <b>Group Preview Button:</b> <code>{'ON' if gpb_on else 'OFF'}</code>")

    if input_mode == "text":
        lines += [
            "",
            "📝 <b>EDIT MESSAGE TEXT MODE (Active)</b>",
            "Send your new message right now in this chat. Formatting &amp; Quotes tips:",
            "<blockquote>• Normal Quote: <code>&lt;blockquote&gt;Your text&lt;/blockquote&gt;</code>\n"
            "• Expandable Quote: <code>&lt;blockquote expandable&gt;Long text...&lt;/blockquote&gt;</code>\n"
            "• Native Telegram Format: Select text → Format → <b>Quote / Bold / Spoiler</b> (preserved automatically!)\n"
            "• Variables: <code>{first_name}</code>, <code>{group_name}</code>, <code>{start}</code>, <code>{end}</code>, <code>{actor}</code></blockquote>",
        ]
    else:
        lines += [
            "",
            "🔘 <b>QUICK BUTTON SYNTAX (Or tap ⚡ Open Complete Visual Studio below):</b>",
            "<blockquote>• Single button: <code>Title - t.me/YourLink | red</code>\n"
            "• Same row: <code>Btn 1 - t.me/a &amp;&amp; Btn 2 - t.me/b</code>\n"
            "• Popup / Alert / Copy: <code>Title - popup: Hello</code> · <code>alert: Notice</code> · <code>copy: CODE</code></blockquote>",
        ]

    if note:
        lines.append(f"\n{note}")

    # Isolated WebApp URLs (both open inside Telegram Mini App, not the browser)
    webapp_url = ebp.build_studio_webapp_url(
        user_id=user_id,
        slot_key=slot_key,
        chat_id=chat_id,
        title=meta["label"],
        allow_all_slots=False,
        mode="edit",
    )
    preview_webapp_url = ebp.build_studio_webapp_url(
        user_id=user_id,
        slot_key=slot_key,
        chat_id=chat_id,
        title=meta["label"],
        allow_all_slots=False,
        mode="preview",
    )

    kb_rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton("⚡ Open Complete Visual Studio (Text + Quotes + Buttons)", web_app=WebAppInfo(url=webapp_url))],
        [
            InlineKeyboardButton("📝 Edit Message Text (DM)", callback_data=f"ebtn:edtxt:{slot_key}:{chat_id}"),
            InlineKeyboardButton("🔘 Edit Buttons (DM)", callback_data=f"ebtn:edbtn:{slot_key}:{chat_id}"),
        ],
        [
            InlineKeyboardButton("💬 Send DM Preview", callback_data=f"ebtn:prev:{slot_key}:{chat_id}"),
            InlineKeyboardButton("👀 Open Live Preview", web_app=WebAppInfo(url=preview_webapp_url)),
        ],
        [
            InlineKeyboardButton(
                f"👁 Group Preview Btn: {'ON' if gpb_on else 'OFF'}",
                callback_data=f"ebtn:toggp:{slot_key}:{chat_id}",
            ),
            InlineKeyboardButton("🚫 Remove Buttons", callback_data=f"ebtn:clear:{slot_key}:{chat_id}"),
        ],
        [
            InlineKeyboardButton("↺ Reset to Default", callback_data=f"ebtn:reset:{slot_key}:{chat_id}"),
            InlineKeyboardButton("🔄 Refresh", callback_data=f"ebtn:open:{slot_key}:{chat_id}"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"ebtn:cancel:{chat_id}"),
        ],
    ]
    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


async def buttons_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _cache_bot_username_safe(getattr(context, "bot", None))
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or not _elisha_is_owner(user.id):
        return
    if chat.type != "private":
        await msg.reply_text("⚡ Use <code>/buttons</code> in my private DM to open the Complete Card &amp; Button Studio.", parse_mode=HTML)
        return
    context.user_data.pop(_WIZ_KEY, None)
    txt, kb = _render_hub_home(user.id, chat_id=0)
    await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)


async def on_ebtn_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user:
        return
    data = q.data or ""
    if not data.startswith("ebtn:"):
        return
    _cache_bot_username_safe(getattr(context, "bot", None))

    parts = data.split(":")
    act = parts[1] if len(parts) > 1 else "hub"

    def _parse_slot_cid():
        if len(parts) >= 4 and parts[-1].lstrip("-").isdigit():
            return ":".join(parts[2:-1]), int(parts[-1])
        return (parts[2] if len(parts) > 2 else "yakeen_announcement"), 0

    if act == "hub":
        cid = int(parts[2]) if len(parts) > 2 and parts[2].lstrip("-").isdigit() else 0
        if not await _can_edit_slot(context.bot, user.id, cid):
            await q.answer("🔒 Admin / Owner only.", show_alert=True)
            raise ApplicationHandlerStop
        context.user_data.pop(_WIZ_KEY, None)
        await q.answer()
        txt, kb = _render_hub_home(user.id, chat_id=cid)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cat" and len(parts) >= 3:
        cat_id = parts[2]
        cid = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else 0
        pg = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else 0
        if not await _can_edit_slot(context.bot, user.id, cid):
            await q.answer("🔒 Admin / Owner only.", show_alert=True)
            raise ApplicationHandlerStop
        context.user_data.pop(_WIZ_KEY, None)
        await q.answer()
        txt, kb = _render_category(user.id, cat_id, chat_id=cid, page=pg)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act in ("open", "edbtn", "edtxt") and len(parts) >= 3:
        slot_key, cid = _parse_slot_cid()
        if not await _can_edit_slot(context.bot, user.id, cid):
            await q.answer("🔒 Admin / Owner only.", show_alert=True)
            raise ApplicationHandlerStop
        mode = "text" if act == "edtxt" else "buttons"
        context.user_data[_WIZ_KEY] = {"slot": slot_key, "cid": cid, "mode": mode}
        await q.answer("Send new message text in chat (Quotes & HTML supported)" if mode == "text" else "")
        txt, kb = _render_slot_editor(user.id, slot_key, chat_id=cid, input_mode=mode)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "toggp" and len(parts) >= 3:
        slot_key, cid = _parse_slot_cid()
        if not await _can_edit_slot(context.bot, user.id, cid):
            await q.answer("🔒 Admin / Owner only.", show_alert=True)
            raise ApplicationHandlerStop
        cur = ebp.is_group_preview_enabled(slot_key, cid)
        ebp.save_slot_card(slot_key, chat_id=cid, group_preview_btn=(not cur))
        await q.answer(f"Group Preview Button: {'ON' if not cur else 'OFF'}")
        txt, kb = _render_slot_editor(user.id, slot_key, chat_id=cid)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "clear" and len(parts) >= 3:
        slot_key, cid = _parse_slot_cid()
        if not await _can_edit_slot(context.bot, user.id, cid):
            await q.answer("🔒 Admin / Owner only.", show_alert=True)
            raise ApplicationHandlerStop
        ebp.clear_slot_rows(slot_key, chat_id=cid)
        await q.answer("🚫 Custom buttons removed!")
        txt, kb = _render_slot_editor(user.id, slot_key, chat_id=cid, note="✅ <b>Custom buttons removed &amp; synced to Vault.</b>")
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "reset" and len(parts) >= 3:
        slot_key, cid = _parse_slot_cid()
        if not await _can_edit_slot(context.bot, user.id, cid):
            await q.answer("🔒 Admin / Owner only.", show_alert=True)
            raise ApplicationHandlerStop
        ebp.reset_slot_all(slot_key, chat_id=cid)
        await q.answer("↺ Reset to built-in default!")
        txt, kb = _render_slot_editor(user.id, slot_key, chat_id=cid, note="✅ <b>Message text &amp; buttons reset to default.</b>")
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "prev" and len(parts) >= 3:
        slot_key, cid = _parse_slot_cid()
        if not await _can_edit_slot(context.bot, user.id, cid):
            await q.answer("🔒 Admin / Owner only.", show_alert=True)
            raise ApplicationHandlerStop
        await q.answer("Sending full live preview…")
        st = ebp.get_slot_full_state(slot_key, cid)
        preview_body = st["text"] or f"✨ <b>{html.escape(slot_key)}</b>"
        kb_prev = ebp.build_easy_buttons_markup(
            slot_key, cid, is_group=False, fallback_global=True, include_group_preview=False
        )
        if slot_key in ("yakeen_announcement", "yakeen_nrts", "yakeen_2", "yakeen_3", "yakeen_4", "yakeen_abhiyaan"):
            with contextlib.suppress(Exception):
                from app.services import yakeen_announcement_scheduler as _yas_p
                bkey = ebp._YAKEEN_BATCH_SLOT_TO_KEY.get(slot_key, "yakeen")
                bps = ebp.get_yakeen_batch_previews(cid)
                if bkey in bps and bps[bkey].get("html"):
                    preview_body = bps[bkey]["html"]
                kb_prev = _yas_p.build_test_announcement_keyboard(chat_id=cid, batch_key=bkey, is_group=False)
        try:
            await context.bot.send_message(
                chat_id=user.id,
                text=preview_body,
                parse_mode=HTML,
                reply_markup=kb_prev,
                disable_web_page_preview=True,
            )
        except Exception:
            await context.bot.send_message(
                chat_id=user.id,
                text=html.escape(preview_body),
                parse_mode=HTML,
                reply_markup=kb_prev,
                disable_web_page_preview=True,
            )
        raise ApplicationHandlerStop

    if act == "cancel":
        cid = int(parts[2]) if len(parts) > 2 and parts[2].lstrip("-").isdigit() else 0
        context.user_data.pop(_WIZ_KEY, None)
        await q.answer("Cancelled")
        txt, kb = _render_hub_home(user.id, chat_id=cid)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop


async def on_ebtn_dm_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or chat.type != "private":
        return
    wiz = context.user_data.get(_WIZ_KEY)
    if not isinstance(wiz, dict) or not wiz.get("slot"):
        return

    raw = (msg.text or "").strip()
    if not raw:
        return
    slot_key = str(wiz["slot"])
    cid = int(wiz.get("cid") or 0)
    mode = str(wiz.get("mode") or "buttons")

    if raw.lower() in ("cancel", "/cancel"):
        context.user_data.pop(_WIZ_KEY, None)
        txt, kb = _render_slot_editor(user.id, slot_key, chat_id=cid, note="❌ Editing cancelled.")
        await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
        raise ApplicationHandlerStop

    if mode == "text":
        rich_text = _extract_rich_html(msg)
        ebp.save_slot_card(slot_key, chat_id=cid, text=rich_text)
        context.user_data.pop(_WIZ_KEY, None)
        txt, kb = _render_slot_editor(
            user.id,
            slot_key,
            chat_id=cid,
            note="✅ <b>Complete message text (including Quotes &amp; formatting) saved &amp; synced to Vault!</b>",
        )
        await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
        raise ApplicationHandlerStop

    # Buttons input mode
    if raw.lower() in ("none", "clear", "remove"):
        ebp.clear_slot_rows(slot_key, chat_id=cid)
        context.user_data.pop(_WIZ_KEY, None)
        txt, kb = _render_slot_editor(user.id, slot_key, chat_id=cid, note="✅ <b>Custom buttons removed!</b>")
        await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
        raise ApplicationHandlerStop

    rows, errs = ebp.parse_easy_buttons_text(raw, entities=getattr(msg, "entities", None))
    if not rows:
        err_line = html.escape("; ".join(errs[:2])) if errs else "Please check the format."
        await msg.reply_text(
            f"⚠️ <b>Could not parse buttons:</b> {err_line}\n\n"
            "Example:\n<code>STUDY MATERIALS - t.me/YourGroup | red</code>\n"
            "<i>Or tap ⚡ Open Complete Visual Studio to build visually!</i>",
            parse_mode=HTML,
        )
        raise ApplicationHandlerStop

    saved = ebp.save_slot_rows(slot_key, rows, chat_id=cid)
    context.user_data.pop(_WIZ_KEY, None)
    cnt = sum(len(r) for r in saved)
    warn_note = f"\n⚠️ <i>Skipped {len(errs)} invalid item(s).</i>" if errs else ""
    txt, kb = _render_slot_editor(
        user.id,
        slot_key,
        chat_id=cid,
        note=f"✅ <b>Saved {cnt} button(s) &amp; synced to Vault!</b>{warn_note}",
    )
    await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
    raise ApplicationHandlerStop


async def on_ebpop_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not (q.data or "").startswith("ebpop:"):
        return
    parts = (q.data or "").split(":")
    try:
        if len(parts) == 4 and parts[1].startswith("#"):
            slot_ref, cid, r_idx, c_idx = parts[1], 0, int(parts[2]), int(parts[3])
        elif len(parts) >= 5:
            c_idx = int(parts[-1])
            r_idx = int(parts[-2])
            cid = int(parts[-3])
            slot_ref = ":".join(parts[1:-3])
        else:
            await q.answer("ℹ️ Button expired.", show_alert=False)
            raise ApplicationHandlerStop
    except (ValueError, IndexError):
        await q.answer("ℹ️ Invalid button.", show_alert=False)
        raise ApplicationHandlerStop

    btn = ebp.lookup_popup_button(slot_ref, cid, r_idx, c_idx)
    if not btn:
        await q.answer("ℹ️ This button was updated or removed.", show_alert=False)
        raise ApplicationHandlerStop

    btype = btn.get("type", "popup")
    val = str(btn.get("value") or "").strip()[:195] or "✨ ELISHA"
    show_alert = btype in ("alert", "copy")
    if btype == "copy":
        val = f"📋 Copy:\n{val}"[:195]
    await q.answer(val, show_alert=show_alert)
    raise ApplicationHandlerStop


def _pick_free_group(app, preferred: int, step: int = -1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = int(preferred)
    while g in existing:
        g += step
    return g


async def on_cprev_start_deeplink(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle `/start cprev_...` from group preview buttons -> open native Mini App inside DM."""
    msg = update.effective_message
    if not msg:
        return
    args = getattr(context, "args", None) or []
    raw_arg = str(args[0]).strip() if args else ""
    if not raw_arg:
        raw_txt = (msg.text or "").strip()
        parts = raw_txt.split(maxsplit=1)
        if len(parts) == 2 and parts[0].lower().startswith("/start"):
            raw_arg = parts[1].strip()
    if not raw_arg.startswith("cprev_"):
        return

    _cache_bot_username_safe(getattr(context, "bot", None))

    decoded = ebp.decode_preview_start_arg(raw_arg)
    if decoded is None:
        await msg.reply_text("⚠️ This card preview link has expired.")
        raise ApplicationHandlerStop

    slot_key, cid = decoded
    meta = ebp.SLOT_MAP.get(slot_key) or {"icon": "✨", "label": slot_key}
    preview_url = ebp.build_readonly_preview_url(slot_key, cid)
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"{meta['icon']} Open Live Preview", web_app=WebAppInfo(url=preview_url))]
    ])
    try:
        await msg.reply_text(
            f"{meta['icon']} <b>{html.escape(meta['label'])}</b>\n"
            "Tap below to open the live interactive card preview inside Telegram:",
            parse_mode=HTML,
            reply_markup=kb,
            disable_web_page_preview=True,
        )
    except Exception as exc:
        logger.warning("cprev deeplink reply failed slot=%s cid=%s: %s", slot_key, cid, exc)
        fallback_kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("Open Live Preview", web_app=WebAppInfo(url=preview_url))]
        ])
        await msg.reply_text(
            f"<b>{html.escape(meta['label'])}</b>\nTap below to open the live preview:",
            parse_mode=HTML,
            reply_markup=fallback_kb,
            disable_web_page_preview=True,
        )
    raise ApplicationHandlerStop



# ==============================================================================
# ELISHA_EBTN_ANTI_HIJACK_V123_1: Auto-clear wizard on other commands/buttons + 5m TTL
# ==============================================================================
import time as _ebtn_time

_EBTN_WIZ_TTL_SEC = 300.0
_ebtn_orig_cb = on_ebtn_callback
_ebtn_orig_dm_input = on_ebtn_dm_text_input


async def on_ebtn_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        await _ebtn_orig_cb(update, context)
    finally:
        wiz = context.user_data.get(_WIZ_KEY)
        if isinstance(wiz, dict):
            wiz["_ebtn_ts"] = _ebtn_time.time()


async def on_ebtn_dm_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    wiz = context.user_data.get(_WIZ_KEY)
    if not wiz:
        return
    if isinstance(wiz, dict):
        ts = float(wiz.get("_ebtn_ts") or 0.0)
        if ts > 0.0 and (_ebtn_time.time() - ts) > _EBTN_WIZ_TTL_SEC:
            context.user_data.pop(_WIZ_KEY, None)
            return
    await _ebtn_orig_dm_input(update, context)


async def _ebtn_clear_on_other_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = getattr(update, "effective_message", None)
    txt = (getattr(msg, "text", None) or "").strip().lower()
    if txt.startswith("/buttons"):
        return
    if context.user_data.get(_WIZ_KEY) is not None:
        context.user_data.pop(_WIZ_KEY, None)


async def _ebtn_clear_on_other_cb(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = getattr(update, "callback_query", None)
    data = (getattr(q, "data", None) or "")
    if data.startswith("ebtn:"):
        return
    if context.user_data.get(_WIZ_KEY) is not None:
        context.user_data.pop(_WIZ_KEY, None)


def install(app) -> None:
    # CRITICAL PTB v22 FIX: Never access bot username before initialize() runs
    # (ExtBot raises RuntimeError if queried during startup registration).
    cprev_grp = _pick_free_group(app, preferred=-250, step=-1)
    ui_grp = _pick_free_group(app, preferred=-58, step=-1)
    pop_grp = _pick_free_group(app, preferred=-140, step=-1)

    app.add_handler(CommandHandler("start", on_cprev_start_deeplink, filters=filters.ChatType.PRIVATE), group=cprev_grp)
    app.add_handler(CommandHandler(["buttons", "easybuttons", "buttonstudio"], buttons_command), group=ui_grp)
    app.add_handler(CallbackQueryHandler(on_ebtn_callback, pattern=r"^ebtn:"), group=ui_grp)
    app.add_handler(CallbackQueryHandler(on_ebpop_callback, pattern=r"^ebpop:"), group=pop_grp)
    app.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
            on_ebtn_dm_text_input,
        ),
        group=ui_grp,
    )
    print(
        f"⚡ ELISHA Complete Card & Easy Button Studio v118.3 installed "
        f"(/buttons · cprev={cprev_grp}, ui={ui_grp}, pop={pop_grp})",
        flush=True,
    )


_ebtn_orig_install = install


def install(app) -> None:
    _ebtn_orig_install(app)
    existing = getattr(app, "handlers", {}) or {}
    c_grp = -95
    while c_grp in existing:
        c_grp -= 1
    app.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.COMMAND, _ebtn_clear_on_other_cmd),
        group=c_grp,
    )
    app.add_handler(
        CallbackQueryHandler(_ebtn_clear_on_other_cb),
        group=c_grp,
    )
    print(f"🛡️ Easy Buttons anti-hijack guard active (group={c_grp})", flush=True)
