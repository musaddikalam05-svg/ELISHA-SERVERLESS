# -*- coding: utf-8 -*-
"""ELISHA Global Book & PDF Hunter (/find) & Luxury Editorial PNG Library (/books) — v5.0.

Key Rules & Features (100% Pure English):
  - /books (Group Library Vault ONLY — Luxury Editorial PNG Card UI):
      * Renders a 2x supersampled ELISHA Luxury Editorial PNG card (5 clean rows per page,
        zero tofu boxes, auto-adapting across 5 dark themes by subject filter).
      * Advanced Colored Telegram Native Buttons (Bot API 9.4+ `style` support):
          - Row 1 (Primary Blue): Quick Number Open buttons [ 1 ] [ 2 ] [ 3 ] [ 4 ] [ 5 ] (ALL members)
          - Row 2 (Success Green): Quick DM PDF buttons [ 📥 1 ] ... (Admins & Bot Owner ONLY)
          - Rows 3-4: Subject Filter chips (Active chip highlighted Primary Blue)
          - Row 5: Smart Pagination controls (smooth in-place PNG update via edit_message_media)
      * Regular members clicking any DM button get a clear English popup alert.
      * Real-time new upload auto-indexing + live deleted-PDF pruning.
      * Strictly Group Library ONLY — zero /find buttons inside /books.
  - /find (Global Web + Public Telegram + Vision AI):
      * Strictly Bot Owner and Group Admins / Group Owner ONLY (Group & DM).
      * Silent ignore (no response) for regular members.
      * In-chat delivery (Group -> Group, DM -> DM) + requester button lock.
"""
from __future__ import annotations

import asyncio
from datetime import timezone
import html
import io
import logging
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import time
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, Update
from telegram.error import BadRequest, Forbidden
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.services.book_hunter_ai import (
    TARGET_CHAT_ID,
    BookQueryAnalysis,
    BookResult,
    analyze_book_query,
    delete_group_pdf,
    download_telegram_pdf,
    download_web_pdf,
    get_group_library_stats,
    hunt_books_global,
    identify_book_from_image,
    search_group_library_ai,
    upsert_group_pdf,
    verify_and_prune_deleted_pdfs,
)
from app.services.books_card_renderer import (
    render_books_hub_png,
    render_books_shelf_png,
    render_find_hunter_png,
    sanitize_display_text,
)

logger = logging.getLogger(__name__)

FIND_PAGE_SIZE = 5
BOOKS_PAGE_SIZE = 5
AWAITING_TTL_SECONDS = 180

_SOURCE_BADGES = {
    "vault": "📚 Vault",
    "telegram": "✈️ Telegram",
    "archive": "🏛️ Archive",
    "web": "🌐 Web PDF",
}

_ADMIN_STATUSES = {"administrator", "creator", "owner"}

_ALERT_FIND_DENIED = "Access denied. Only the Bot Owner and Group Admins can use /find."
_ALERT_FIND_NOT_OWNER = "Only the user who started this /find search can use these buttons."
_ALERT_BOOKS_DM_DENIED = (
    "Access denied. Only the Bot Owner and Group Admins can send PDFs to DM. "
    "Tap a number button above to open the PDF in the group."
)


def _btn(
    text: str,
    *,
    url: str | None = None,
    callback_data: str | None = None,
    style: str | None = None,
) -> InlineKeyboardButton:
    """Create an InlineKeyboardButton with native color style ('primary'|'success'|'danger') safely."""
    kw: dict[str, Any] = {}
    if url is not None:
        kw["url"] = url
    if callback_data is not None:
        kw["callback_data"] = callback_data
    if style in ("primary", "success", "danger"):
        kw["style"] = style
    try:
        return InlineKeyboardButton(text, **kw)
    except TypeError:
        kw.pop("style", None)
        return InlineKeyboardButton(text, **kw)


def _get_bot_owner_ids() -> set[int]:
    ids: set[int] = set()
    for mod_name in ("app.handlers.api_keys", "app.config.settings"):
        try:
            m = __import__(mod_name, fromlist=["OWNER_ID", "OWNER_IDS"])
            oid = getattr(m, "OWNER_ID", None)
            if oid:
                ids.add(int(oid))
            for x in (getattr(m, "OWNER_IDS", ()) or ()):
                ids.add(int(x))
        except Exception:
            pass
    for ek in ("OWNER_ID", "ELISHA_OWNER_ID"):
        ev = os.getenv(ek, "").strip()
        if ev.isdigit():
            ids.add(int(ev))
    if not ids:
        ids.add(8949872235)
    return ids


async def _is_chat_admin_or_owner(bot, chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        raw_status = getattr(member, "status", "")
        status_val = getattr(raw_status, "value", raw_status)
        return str(status_val or "").strip().lower() in _ADMIN_STATUSES
    except Exception:
        return False


async def is_admin_or_bot_owner(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Return True ONLY for Bot Owner or Group Admins/Owner (works in BOTH Group & DM)."""
    user = update.effective_user
    chat = update.effective_chat
    msg = update.effective_message

    if chat and getattr(chat, "type", "") in ("group", "supergroup"):
        sender_chat = getattr(msg, "sender_chat", None) if msg else None
        if sender_chat and getattr(sender_chat, "id", None) == chat.id:
            return True

    if not user:
        return False

    uid = int(user.id)
    if uid == 1087968824:
        return True

    if uid in _get_bot_owner_ids():
        return True

    if chat and getattr(chat, "type", "") in ("group", "supergroup"):
        if await _is_chat_admin_or_owner(context.bot, chat.id, uid):
            return True

    return await _is_chat_admin_or_owner(context.bot, TARGET_CHAT_ID, uid)


is_find_authorized = is_admin_or_bot_owner


def _store_bounded(container: dict[str, Any], key: str, value: Any, max_items: int = 120) -> None:
    while len(container) >= max_items:
        container.pop(next(iter(container)))
    container[key] = value


def _cleanup_temp_file(path: Path | None) -> None:
    if not path:
        return
    try:
        if path.exists():
            path.unlink()
        parent = path.parent
        if parent.exists() and parent.name.startswith(("elisha_tgpdf_", "elisha_webpdf_")):
            shutil.rmtree(parent, ignore_errors=True)
    except Exception:
        pass


async def _get_bot_username(context: ContextTypes.DEFAULT_TYPE) -> str:
    uname = getattr(context.bot, "username", None)
    if uname:
        return uname
    try:
        me = await context.bot.get_me()
        return getattr(me, "username", "") or "Musaddik_ELSH_BOT"
    except Exception:
        return "Musaddik_ELSH_BOT"


# ==============================================================================
# REAL-TIME GROUP PDF UPLOAD AUTO-INDEXER
# ==============================================================================
async def auto_index_new_group_pdf(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    if not msg or msg.chat_id != TARGET_CHAT_ID:
        return
    doc = getattr(msg, "document", None)
    if not doc:
        return

    mime = str(getattr(doc, "mime_type", "") or "").lower()
    fname = str(getattr(doc, "file_name", "") or "").strip()
    is_pdf = ("pdf" in mime) or fname.lower().endswith(".pdf")
    if not is_pdf:
        return

    if not fname:
        cap = str(getattr(msg, "caption", "") or "").strip()
        first_ln = (cap.splitlines()[0] if cap else f"Document_{msg.message_id}")[:75]
        fname = first_ln if first_ln.lower().endswith(".pdf") else f"{first_ln}.pdf"

    mdate = None
    if getattr(msg, "date", None):
        try:
            mdate = msg.date.astimezone(timezone.utc).isoformat()
        except Exception:
            mdate = str(msg.date)

    thread_id = getattr(msg, "message_thread_id", None)
    ok = upsert_group_pdf(
        TARGET_CHAT_ID,
        msg.message_id,
        fname,
        thread_id=thread_id,
        message_date=mdate,
    )
    if ok:
        logger.info("Real-time indexed new group PDF: msg_id=%s filename=%s", msg.message_id, fname)


# ==============================================================================
# PART A: /find — GLOBAL AI BOOK & PDF HUNTER (ADMINS/OWNER ONLY • IN-CHAT)
# ==============================================================================
def _filter_find_results(results: list[BookResult], src_filter: str) -> list[BookResult]:
    if src_filter == "all":
        return results
    return [r for r in results if r.source == src_filter]


# ELISHA_FIND_LUXURY_PNG_V1
def _render_find_visual_payload(
    analysis: BookQueryAnalysis,
    results: list[BookResult],
    token: str,
    page: int = 0,
    src_filter: str = "all",
) -> tuple[bytes, str, InlineKeyboardMarkup]:
    filtered = _filter_find_results(results, src_filter)
    total = len(filtered)
    pages = max(1, math.ceil(total / FIND_PAGE_SIZE))
    page = max(0, min(page, pages - 1))
    start = page * FIND_PAGE_SIZE
    chunk = filtered[start : start + FIND_PAGE_SIZE]

    cnt_tg = sum(1 for r in results if r.source == "telegram")
    cnt_web = sum(1 for r in results if r.source == "web")
    cnt_arc = sum(1 for r in results if r.source == "archive")
    cnt_vlt = sum(1 for r in results if r.source == "vault")

    chunk_dicts = [
        {
            "title": r.title,
            "source": r.source,
            "source_label": r.source_label,
            "size_mb": r.size_mb,
            "can_send_pdf": r.can_send_pdf,
        }
        for r in chunk
    ]
    png_bytes = render_find_hunter_png(
        analysis.title or analysis.raw_query or "Search Results",
        chunk_dicts,
        total_found=total,
        page=page,
        pages=pages,
        src_filter=src_filter,
        author=analysis.author or "",
        from_image=bool(analysis.from_image),
        ai_used=bool(analysis.ai_used),
    )

    clean_book = sanitize_display_text(analysis.title or analysis.raw_query or "Book")
    mode_tag = "Vision AI" if analysis.from_image else ("AI Hunter" if analysis.ai_used else "Smart Search")
    page_txt = f" · Page {page + 1}/{pages}" if pages > 1 else ""
    caption = (
        f"🔎 <b>{html.escape(clean_book[:85])}</b> · <b>{total}</b> found{page_txt} • <i>{mode_tag}</i>\n"
        "Green = Send PDF in chat  ·  Blue = Open source"
    )

    kb: list[list[InlineKeyboardButton]] = []
    for local_i, r in enumerate(chunk):
        global_i = start + local_i
        num = local_i + 1
        row_btns: list[InlineKeyboardButton] = []
        if r.can_send_pdf:
            row_btns.append(
                _btn(
                    f"📥 PDF #{num}",
                    callback_data=f"bhdwn:{token}:{global_i}:{src_filter}",
                    style="success",
                )
            )
        if r.url:
            row_btns.append(
                _btn(
                    f"🔗 #{num}",
                    url=r.url,
                    style="primary",
                )
            )
        if row_btns:
            kb.append(row_btns)

    def _ft(lbl: str, code: str, cnt: int) -> InlineKeyboardButton:
        active = src_filter == code
        return _btn(
            f"{lbl} ({cnt})",
            callback_data=f"bhflt:{token}:{code}",
            style="primary" if active else None,
        )

    kb.append([_ft("All", "all", len(results)), _ft("Telegram", "telegram", cnt_tg)])
    kb.append([_ft("Web", "web", cnt_web), _ft("Archive", "archive", cnt_arc)])

    nav: list[InlineKeyboardButton] = []
    if cnt_vlt > 0:
        nav.append(_ft("Vault", "vault", cnt_vlt))
    if page > 0:
        nav.append(_btn("◀ Prev", callback_data=f"bhfind:{token}:{page - 1}:{src_filter}"))
    if pages > 1:
        nav.append(_btn(f"{page + 1} / {pages}", callback_data=f"bhfind:{token}:{page}:{src_filter}"))
    if page + 1 < pages:
        nav.append(_btn("Next ▶", callback_data=f"bhfind:{token}:{page + 1}:{src_filter}"))
    if nav:
        kb.append(nav)

    return png_bytes, caption, InlineKeyboardMarkup(kb)

def _fmt_live_bar(title: str, pct: int, stage: str, detail: str = "") -> str:
    pct = max(0, min(100, int(pct)))
    filled = round(pct / 10)
    bar = "▓" * filled + "░" * (10 - filled)
    short_title = html.escape((title or "Document")[:55])
    out = (
        f"⚡ <b>ELISHA Smart PDF Delivery</b>\n"
        f"📄 <i>{short_title}</i>\n\n"
        f"<code>[{bar}] {pct}%</code>\n"
        f"{stage}"
    )
    if detail:
        out += f"\n<i>{html.escape(detail)}</i>"
    return out


async def _telethon_relay_catcher(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not msg.document:
        return
    from app.services.book_hunter_ai import consume_relay_document
    if consume_relay_document(user.id, msg.document.file_id, int(msg.document.file_size or 0)):
        try:
            await msg.delete()
        except Exception:
            pass
        raise ApplicationHandlerStop


async def _deliver_pdf_to_chat(
    context: ContextTypes.DEFAULT_TYPE,
    target_chat_id: int,
    item: BookResult,
    *,
    reply_to_message_id: int | None = None,
    status_cb=None,
) -> tuple[bool, str]:
    caption = (
        f"📄 <b>{html.escape(item.title[:160])}</b>\n"
        f"🔎 Source: <i>{html.escape(item.source_label)}</i>"
        + (f"\n🔗 {item.url}" if item.url else "")
    )
    reply_kw = {"reply_to_message_id": reply_to_message_id} if reply_to_message_id else {}

    if item.source == "vault" and item.tg_chat_id and item.tg_message_id:
        try:
            await context.bot.copy_message(
                chat_id=target_chat_id,
                from_chat_id=item.tg_chat_id,
                message_id=item.tg_message_id,
                **reply_kw,
            )
            return True, "PDF sent successfully."
        except Forbidden:
            return False, "dm_blocked"
        except BadRequest as exc:
            err_low = str(exc).lower()
            if any(w in err_low for w in ("not found", "message to copy", "deleted", "invalid message")):
                delete_group_pdf(item.tg_chat_id, item.tg_message_id)
                return False, "deleted_from_group"
            logger.warning("Vault copy_message BadRequest: %s", exc)
        except Exception as exc:
            logger.warning("Vault copy_message failed: %s", exc)

    async def _bar(pct: int, stage: str, detail: str = "") -> None:
        if status_cb:
            await status_cb(_fmt_live_bar(item.title, pct, stage, detail))

    async def _get_bot_uname() -> str:
        u = getattr(context.bot, "username", None)
        if u:
            return u
        try:
            return (await context.bot.get_me()).username or ""
        except Exception:
            return ""

    if item.tg_chat_id and item.tg_message_id:
        # Tier 1: Direct Bot API copy_message (instant if bot is in source channel)
        await _bar(15, "⚡ Checking instant copy...")
        try:
            await context.bot.copy_message(
                chat_id=target_chat_id,
                from_chat_id=item.tg_chat_id,
                message_id=item.tg_message_id,
                caption=caption[:1020],
                parse_mode="HTML",
                **reply_kw,
            )
            return True, "Telegram PDF delivered instantly."
        except Forbidden as exc:
            if "blocked by the user" in str(exc).lower():
                return False, "dm_blocked"
        except Exception:
            pass

        # Tier 2: Telethon Zero-Download Instant Forward Relay (ANY size up to 2 GB / 4 GB)
        await _bar(45, "🚀 Forwarding via Telethon (0 KB download)...")
        from app.services.book_hunter_ai import (
            relay_telegram_pdf_to_bot,
            upload_file_via_telethon_relay,
        )
        bot_uname = await _get_bot_uname()
        relay_fid, relay_err = await relay_telegram_pdf_to_bot(
            item.tg_chat_id,
            item.tg_message_id,
            bot_uname,
            source_url=item.url or "",
        )
        if relay_fid:
            await _bar(90, "⚡ Telethon forward done! Sending file...")
            try:
                await context.bot.send_document(
                    chat_id=target_chat_id,
                    document=relay_fid,
                    caption=caption[:1020],
                    parse_mode="HTML",
                    **reply_kw,
                )
                return True, "Delivered instantly via Telethon forward."
            except Forbidden:
                return False, "dm_blocked"
            except Exception as exc:
                logger.warning("Telethon relay send_document failed: %s", exc)

        # Tier 3: Bot API forward_message fallback
        try:
            await context.bot.forward_message(
                chat_id=target_chat_id,
                from_chat_id=item.tg_chat_id,
                message_id=item.tg_message_id,
            )
            return True, "Telegram PDF forwarded instantly."
        except Forbidden as exc:
            if "blocked by the user" in str(exc).lower():
                return False, "dm_blocked"
        except Exception:
            pass

        # Tier 4: Forwarding locked -> Telethon Download + Smart Upload (supports >50 MB via Telethon Relay)
        dl_label = (
            "🔒 Forwarding locked — downloading via Telethon..."
            if relay_err == "noforwards"
            else "📥 Downloading via Telethon..."
        )
        await _bar(10, dl_label)

        async def _dl_prog(rec: int, tot: int) -> None:
            if tot > 0:
                pct = int(10 + (rec / tot) * 50)
                await _bar(pct, dl_label, f"{rec / (1024 * 1024):.1f} / {tot / (1024 * 1024):.1f} MB")

        tmp_path, err = await download_telegram_pdf(
            item.tg_chat_id,
            item.tg_message_id,
            fallback_name=item.title,
            progress_cb=_dl_prog,
            source_url=item.url or "",
        )
        if tmp_path:
            try:
                fsize = tmp_path.stat().st_size
                fsize_mb = fsize / (1024 * 1024)
                if fsize > 45 * 1024 * 1024:
                    async def _up_prog(sent: int, tot: int) -> None:
                        if tot > 0:
                            pct = int(60 + (sent / tot) * 35)
                            await _bar(
                                pct,
                                "📤 Uploading large file via Telethon...",
                                f"{sent / (1024 * 1024):.1f} / {tot / (1024 * 1024):.1f} MB",
                            )

                    await _bar(62, "📤 Uploading large file via Telethon...", f"{fsize_mb:.1f} MB")
                    up_fid, up_err = await upload_file_via_telethon_relay(
                        tmp_path,
                        bot_uname,
                        progress_cb=_up_prog,
                    )
                    if not up_fid:
                        return False, up_err or "Large file upload failed."
                    await _bar(98, "⚡ Sending to chat...")
                    await context.bot.send_document(
                        chat_id=target_chat_id,
                        document=up_fid,
                        caption=caption[:1020],
                        parse_mode="HTML",
                        **reply_kw,
                    )
                    return True, f"Large PDF ({fsize_mb:.1f} MB) delivered via Telethon."

                await _bar(85, "📤 Uploading PDF to chat...", f"{fsize_mb:.1f} MB")
                with tmp_path.open("rb") as fh:
                    await context.bot.send_document(
                        chat_id=target_chat_id,
                        document=fh,
                        filename=tmp_path.name,
                        caption=caption[:1020],
                        parse_mode="HTML",
                        **reply_kw,
                    )
                return True, "Telegram PDF sent successfully."
            except Forbidden:
                return False, "dm_blocked"
            except Exception as exc:
                return False, f"Upload failed: {str(exc)[:90]}"
            finally:
                _cleanup_temp_file(tmp_path)
        return False, err or "Unable to download the PDF from Telegram."

    if item.pdf_url:
        await _bar(20, "🌐 Downloading PDF from web source...")
        tmp_path, err = await download_web_pdf(item.pdf_url, fallback_name=item.title)
        if tmp_path:
            try:
                fsize = tmp_path.stat().st_size
                fsize_mb = fsize / (1024 * 1024)
                if fsize > 45 * 1024 * 1024:
                    from app.services.book_hunter_ai import upload_file_via_telethon_relay
                    bot_uname = await _get_bot_uname()
                    await _bar(65, "📤 Uploading large web PDF via Telethon...", f"{fsize_mb:.1f} MB")
                    up_fid, up_err = await upload_file_via_telethon_relay(tmp_path, bot_uname)
                    if not up_fid:
                        return False, up_err or "Large web PDF upload failed."
                    await context.bot.send_document(
                        chat_id=target_chat_id,
                        document=up_fid,
                        caption=caption[:1020],
                        parse_mode="HTML",
                        **reply_kw,
                    )
                    return True, f"Large PDF ({fsize_mb:.1f} MB) sent successfully."

                await _bar(85, "📤 Uploading PDF to chat...", f"{fsize_mb:.1f} MB")
                with tmp_path.open("rb") as fh:
                    await context.bot.send_document(
                        chat_id=target_chat_id,
                        document=fh,
                        filename=tmp_path.name,
                        caption=caption[:1020],
                        parse_mode="HTML",
                        **reply_kw,
                    )
                return True, "Direct PDF sent successfully."
            except Forbidden:
                return False, "dm_blocked"
            except Exception as exc:
                return False, f"Upload failed: {str(exc)[:90]}"
            finally:
                _cleanup_temp_file(tmp_path)
        try:
            await context.bot.send_message(
                chat_id=target_chat_id,
                text=(
                    f"📎 <b>{html.escape(item.title[:140])}</b>\n"
                    f"⚠️ <i>{html.escape(err or 'Direct upload could not be completed.')}</i>\n"
                    f"🔗 Direct Link: {item.pdf_url or item.url}"
                ),
                parse_mode="HTML",
                disable_web_page_preview=False,
                **reply_kw,
            )
            return True, "Direct link sent."
        except Forbidden:
            return False, "dm_blocked"

    return False, "No direct PDF file is available for this item. Please use the Source button."


async def _execute_find_pipeline(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    query_text: str = "",
    photo_file_id: str = "",
) -> None:
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not chat:
        return

    stage_msg = await msg.reply_text(
        "🧠 <b>ELISHA AI Book Hunter</b>\n"
        + (
            "📷 Scanning book cover/page image..."
            if photo_file_id
            else f"🔎 Searching Web, Public Telegram, and Archive for <code>{html.escape(query_text[:70])}</code>..."
        ),
        parse_mode="HTML",
    )

    try:
        if photo_file_id:
            tg_file = await context.bot.get_file(photo_file_id)
            img_bytes = bytes(await tg_file.download_as_bytearray())
            analysis = await identify_book_from_image(img_bytes, hint=query_text)
            try:
                await stage_msg.edit_text(
                    f"🧠 <b>Book Identified:</b> <code>{html.escape(analysis.title[:80])}</code>\n"
                    "✈️ Searching Public Telegram, 🌐 Web PDFs, and 🏛️ Archive...",
                    parse_mode="HTML",
                )
            except Exception:
                pass
        else:
            analysis = await analyze_book_query(query_text, use_ai=True)

        results = await hunt_books_global(analysis, include_vault=True)

        token = secrets.token_hex(4)
        sessions = context.bot_data.setdefault("bh_find_sessions", {})
        _store_bounded(sessions, token, {
            "analysis": analysis,
            "results": results,
            "user_id": int(user.id) if user else 0,
            "chat_id": chat.id,
            "created_at": time.time(),
        })

        png_bytes, card_caption, card_markup = await asyncio.to_thread(
            _render_find_visual_payload, analysis, results, token, 0, "all"
        )
        buf = io.BytesIO(png_bytes)
        buf.name = "elisha_find_hunter.png"
        try:
            await stage_msg.delete()
        except Exception:
            pass
        await msg.reply_photo(
            photo=buf,
            caption=card_caption,
            parse_mode="HTML",
            reply_markup=card_markup,
        )
    except Exception as exc:
        logger.exception("Global /find failed")
        try:
            await stage_msg.edit_text(
                f"❌ Temporary error during search: <code>{html.escape(str(exc)[:120])}</code>\n"
                "Please try again.",
                parse_mode="HTML",
            )
        except Exception:
            pass


async def find_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not chat:
        return

    if not await is_admin_or_bot_owner(update, context):
        raise ApplicationHandlerStop

    query_text = " ".join(context.args or []).strip()
    photo_file_id = ""

    reply = msg.reply_to_message
    if reply:
        if reply.photo:
            photo_file_id = reply.photo[-1].file_id
            if not query_text and reply.caption:
                query_text = reply.caption.strip()
        elif not query_text and reply.text:
            query_text = reply.text.strip()

    if not query_text and not photo_file_id:
        if user:
            awaiting = context.bot_data.setdefault("bh_find_awaiting", {})
            awaiting[(chat.id, user.id)] = time.time() + AWAITING_TTL_SECONDS
        await msg.reply_text(
            "🔎 <b>ELISHA AI BOOK &amp; PDF HUNTER</b> <i>(Admin / Owner Mode)</i>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "Send a <b>book title</b> or a <b>book cover / page photo</b> now to start searching.\n\n"
            "✨ <b>Capabilities:</b>\n"
            "• 📷 Vision AI identifies book title, author, and class from images\n"
            "• ✈️ Searches Public Telegram, 🌐 Web PDFs, and 🏛️ Internet Archive\n"
            "• 📥 Delivers PDFs and verified links directly in this chat\n\n"
            "<i>Example:</i> <code>/find HC Verma Concepts of Physics Vol 1</code>",
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop

    await _execute_find_pipeline(update, context, query_text=query_text, photo_file_id=photo_file_id)
    raise ApplicationHandlerStop


async def find_photo_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    if not msg or not msg.photo:
        return

    if not await is_admin_or_bot_owner(update, context):
        raise ApplicationHandlerStop

    cap = (msg.caption or "").strip()
    cleaned_hint = re.sub(r"(?i)^\s*/find(?:@\w+)?\s*", "", cap).strip()
    await _execute_find_pipeline(
        update,
        context,
        query_text=cleaned_hint,
        photo_file_id=msg.photo[-1].file_id,
    )
    raise ApplicationHandlerStop


async def find_awaiting_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat:
        return

    awaiting = context.bot_data.get("bh_find_awaiting")
    if not awaiting:
        return

    key = (chat.id, user.id)
    exp = awaiting.get(key)
    if not exp:
        return
    if time.time() > exp:
        awaiting.pop(key, None)
        return

    if not await is_admin_or_bot_owner(update, context):
        awaiting.pop(key, None)
        raise ApplicationHandlerStop

    photo_file_id = msg.photo[-1].file_id if msg.photo else ""
    query_text = (msg.caption if msg.photo else msg.text) or ""
    query_text = query_text.strip()
    if not photo_file_id and not query_text:
        return

    awaiting.pop(key, None)
    await _execute_find_pipeline(update, context, query_text=query_text, photo_file_id=photo_file_id)
    raise ApplicationHandlerStop


async def find_start_deeplink(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    if not msg or not msg.text:
        return
    m = re.match(r"^/start\s+find_([A-Za-z0-9]+)", msg.text.strip())
    if not m:
        return

    if not await is_admin_or_bot_owner(update, context):
        raise ApplicationHandlerStop

    token = m.group(1)
    sess = (context.bot_data.get("bh_find_sessions") or {}).get(token)
    if not sess:
        await msg.reply_text(
            "⏱️ This search session has expired.\n"
            "Start a new search with <code>/find &lt;book name&gt;</code> or send a photo.",
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop

    png_bytes, card_caption, card_markup = await asyncio.to_thread(
        _render_find_visual_payload, sess["analysis"], sess["results"], token, 0, "all"
    )
    buf = io.BytesIO(png_bytes)
    buf.name = "elisha_find_hunter.png"
    await msg.reply_photo(photo=buf, caption=card_caption, parse_mode="HTML", reply_markup=card_markup)
    raise ApplicationHandlerStop


# ==============================================================================
# PART B: /books — LUXURY EDITORIAL PNG CARD + ADVANCED COLORED BUTTONS
# ==============================================================================
# ELISHA_BOOKS_BUTTONS_V51
def _build_books_visual_payload(
    query: str,
    rows: list[dict[str, Any]],
    suggestions: list[str],
    token: str,
    page: int = 0,
    subj_filter: str = "all",
    analysis: BookQueryAnalysis | None = None,
    show_filters: bool = False,
) -> tuple[bytes, str, InlineKeyboardMarkup]:
    total = len(rows)
    pages = max(1, math.ceil(total / BOOKS_PAGE_SIZE))
    page = max(0, min(page, pages - 1))
    start = page * BOOKS_PAGE_SIZE
    chunk = rows[start : start + BOOKS_PAGE_SIZE]

    ai_title = analysis.title if (analysis and analysis.ai_used) else ""
    png_bytes = render_books_shelf_png(
        query,
        chunk,
        total_matches=total,
        page=page,
        pages=pages,
        subj_filter=subj_filter,
        ai_matched_title=ai_title,
        suggestions=suggestions,
    )

    is_browse = not query or query.strip() in ("all", "*")
    disp_q = (
        f"{subj_filter.title()} Vault"
        if (is_browse and subj_filter != "all")
        else ("Library Vault" if is_browse else sanitize_display_text(query))
    )
    book_word = "book" if total == 1 else "books"

    if total == 0:
        cap_lines = [f"🔎 <b>{html.escape(disp_q)}</b> · <b>0 books</b>"]
        if suggestions:
            sug_s = ", ".join(f"<code>{html.escape(s)}</code>" for s in suggestions[:3])
            cap_lines.append(f"💡 Try: {sug_s}")
        else:
            cap_lines.append("Try a shorter book title or tap Filters below.")
    else:
        page_note = f" · Page {page + 1}/{pages}" if pages > 1 else ""
        cap_lines = [
            f"🔎 <b>{html.escape(disp_q)}</b> · <b>{total:,} {book_word}</b>{page_note}",
            "Tap a green number to open ↓  ·  📥 = Admin DM",
        ]
    caption = "\n".join(cap_lines)

    kb: list[list[InlineKeyboardButton]] = []

    if chunk:
        # ROW 1 (Bright Emerald Green): Instant Open-in-Group Number Buttons (ALL MEMBERS)
        open_row: list[InlineKeyboardButton] = []
        # ROW 2 (Vivid Blue): Instant DM Delivery Buttons (ADMINS & BOT OWNER ONLY)
        dm_row: list[InlineKeyboardButton] = []
        for local_i, r in enumerate(chunk):
            global_i = start + local_i
            num = local_i + 1
            open_row.append(_btn(f"{num}", url=r["message_link"], style="success"))
            dm_row.append(_btn(f"📥 {num}", callback_data=f"bbdm:{token}:{global_i}", style="primary"))
        kb.append(open_row)
        kb.append(dm_row)

    # ROW 3: Compact Pagination + Collapsible Filter Toggle (keeps card ultra-clean!)
    nav: list[InlineKeyboardButton] = []
    if pages > 1:
        if page > 0:
            nav.append(_btn("◀ Prev", callback_data=f"bbooks:{token}:{page - 1}"))
        nav.append(_btn(f"{page + 1} / {pages}", callback_data=f"bbooks:{token}:{page}"))
        if page + 1 < pages:
            nav.append(_btn("Next ▶", callback_data=f"bbooks:{token}:{page + 1}"))

    if show_filters or total == 0 or total > 3 or subj_filter != "all":
        flt_lbl = "✕ Close Filters" if show_filters else (f"🎛 {subj_filter.title()}" if subj_filter != "all" else "🎛 Filters")
        nav.append(_btn(flt_lbl, callback_data=f"bbtog:{token}:{page}:{0 if show_filters else 1}", style="danger" if show_filters else None))
    if nav:
        kb.append(nav)

    # Expandable Subject Filter Drawer (ONLY shown when user taps 🎛 Filters!)
    if show_filters:
        def _sf(lbl: str, code: str) -> InlineKeyboardButton:
            active = subj_filter == code
            return _btn(
                lbl,
                callback_data=f"bbflt:{token}:{code}",
                style="success" if active else None,
            )
        kb.append([_sf("All", "all"), _sf("Physics", "physics"), _sf("Chemistry", "chemistry")])
        kb.append([_sf("Biology", "biology"), _sf("NCERT", "ncert"), _sf("PYQ / Mod", "pyq")])

    return png_bytes, caption, InlineKeyboardMarkup(kb)

async def show_books_hub(message, context: ContextTypes.DEFAULT_TYPE, *, user_id: int | None = None) -> None:
    stats = get_group_library_stats()
    token = secrets.token_hex(4)
    sessions = context.bot_data.setdefault("bh_books_sessions", {})
    rows, _ = search_group_library_ai("*", subject_filter="all")
    rows = await verify_and_prune_deleted_pdfs(rows, max_check=BOOKS_PAGE_SIZE)
    _store_bounded(sessions, token, {
        "query": "*",
        "rows": rows,
        "suggestions": [],
        "subj_filter": "all",
        "analysis": None,
    })

    hub_png = await asyncio.to_thread(render_books_hub_png, stats)
    caption = (
        f"📚 <b>ELISHA Library Vault</b> · <b>{stats['total']:,} books</b>\n"
        "Search with <code>/books &lt;title&gt;</code> or tap a subject below ↓"
    )
    kb = InlineKeyboardMarkup([
        [
            _btn("Physics", callback_data=f"bbflt:{token}:physics", style="primary"),
            _btn("Chemistry", callback_data=f"bbflt:{token}:chemistry", style="success"),
            _btn("Biology", callback_data=f"bbflt:{token}:biology", style="danger"),
        ],
        [
            _btn("NCERT", callback_data=f"bbflt:{token}:ncert", style="primary"),
            _btn("PYQ / Mod", callback_data=f"bbflt:{token}:pyq"),
            _btn("Browse All", callback_data=f"bbflt:{token}:all", style="success"),
        ],
    ])
    buf = io.BytesIO(hub_png)
    buf.name = "elisha_library_vault.png"
    await message.reply_photo(photo=buf, caption=caption, parse_mode="HTML", reply_markup=kb)


async def run_books_ai_search(
    message,
    context: ContextTypes.DEFAULT_TYPE,
    query: str,
    *,
    subj_filter: str = "all",
    token: str | None = None,
    edit: bool = False,
    user_id: int | None = None,
) -> None:
    rows, suggestions = search_group_library_ai(query, subject_filter=subj_filter)
    analysis: BookQueryAnalysis | None = None
    if len(rows) < 2 and query.strip() not in ("", "*", "all"):
        analysis = await analyze_book_query(query, use_ai=True)
        rows, suggestions = search_group_library_ai(query, analysis=analysis, subject_filter=subj_filter)

    rows = await verify_and_prune_deleted_pdfs(rows, max_check=BOOKS_PAGE_SIZE * 2)

    sessions = context.bot_data.setdefault("bh_books_sessions", {})
    if token is None:
        token = secrets.token_hex(4)

    _store_bounded(sessions, token, {
        "query": query,
        "rows": rows,
        "suggestions": suggestions,
        "subj_filter": subj_filter,
        "analysis": analysis,
    })

    png_bytes, caption, markup = await asyncio.to_thread(
        _build_books_visual_payload,
        query,
        rows,
        suggestions,
        token,
        0,
        subj_filter,
        analysis,
    )
    buf = io.BytesIO(png_bytes)
    buf.name = "elisha_books_shelf.png"

    if edit:
        media = InputMediaPhoto(media=buf, caption=caption, parse_mode="HTML")
        try:
            await message.edit_media(media=media, reply_markup=markup)
        except BadRequest as exc:
            if "there is no media" in str(exc).lower() or "message can't be edited" in str(exc).lower():
                await message.reply_photo(photo=buf, caption=caption, parse_mode="HTML", reply_markup=markup)
            elif "message is not modified" not in str(exc).lower():
                raise
    else:
        await message.reply_photo(photo=buf, caption=caption, parse_mode="HTML", reply_markup=markup)


async def books_dm_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/books in DM — open to ALL members (Luxury Editorial PNG Card • Group Library only)."""
    msg = update.effective_message
    user = update.effective_user
    if not msg:
        return
    uid = int(user.id) if user else 0
    query = " ".join(context.args or []).strip()
    if not query:
        await show_books_hub(msg, context, user_id=uid)
    else:
        await run_books_ai_search(msg, context, query, user_id=uid)
    raise ApplicationHandlerStop


# ==============================================================================
# PART C: UNIFIED CALLBACK ROUTER
# ==============================================================================
async def book_hunter_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cq = update.callback_query
    user = update.effective_user
    if not cq or not user or not cq.data:
        return

    parts = cq.data.split(":")
    action = parts[0]

    # /find callbacks -> Bot Owner & Group Admins ONLY + Requester Lock
    if action in ("bhfind", "bhflt", "bhdwn"):
        if not await is_admin_or_bot_owner(update, context):
            await cq.answer(_ALERT_FIND_DENIED, show_alert=True)
            raise ApplicationHandlerStop

        token = parts[1] if len(parts) >= 2 else ""
        sess = (context.bot_data.get("bh_find_sessions") or {}).get(token)
        if not sess:
            await cq.answer("This search session has expired. Please run /find again.", show_alert=True)
            raise ApplicationHandlerStop

        owner_uid = int(sess.get("user_id", 0) or 0)
        if owner_uid and int(user.id) != owner_uid:
            await cq.answer(_ALERT_FIND_NOT_OWNER, show_alert=True)
            raise ApplicationHandlerStop

        if action == "bhfind" and len(parts) >= 4:
            await cq.answer()
            page_s, src_f = parts[2], parts[3]
            png_b, cap_t, markup = await asyncio.to_thread(
                _render_find_visual_payload, sess["analysis"], sess["results"], token, int(page_s), src_f
            )
            buf = io.BytesIO(png_b)
            buf.name = "elisha_find_hunter.png"
            try:
                await cq.message.edit_media(media=InputMediaPhoto(media=buf, caption=cap_t, parse_mode="HTML"), reply_markup=markup)
            except BadRequest:
                pass
            raise ApplicationHandlerStop

        if action == "bhflt" and len(parts) >= 3:
            await cq.answer()
            src_f = parts[2]
            png_b, cap_t, markup = await asyncio.to_thread(
                _render_find_visual_payload, sess["analysis"], sess["results"], token, 0, src_f
            )
            buf = io.BytesIO(png_b)
            buf.name = "elisha_find_hunter.png"
            try:
                await cq.message.edit_media(media=InputMediaPhoto(media=buf, caption=cap_t, parse_mode="HTML"), reply_markup=markup)
            except BadRequest:
                pass
            raise ApplicationHandlerStop

        if action == "bhdwn" and len(parts) >= 4:
            idx_s, src_f = parts[2], parts[3]
            filtered = _filter_find_results(sess["results"], src_f)
            idx = int(idx_s)
            if idx < 0 or idx >= len(filtered):
                await cq.answer("Requested item was not found.", show_alert=True)
                raise ApplicationHandlerStop
            item = filtered[idx]

            target_chat_id = cq.message.chat_id if cq.message else user.id
            is_grp = bool(cq.message and getattr(cq.message.chat, "type", "") in ("group", "supergroup"))
            reply_mid = cq.message.message_id if (is_grp and cq.message) else None

            await cq.answer("Fetching PDF for this chat...", show_alert=False)

            progress_msg = None
            async def _status_notify(txt: str):
                nonlocal progress_msg
                try:
                    if progress_msg is None:
                        kw = {"reply_to_message_id": reply_mid} if reply_mid else {}
                        progress_msg = await context.bot.send_message(chat_id=target_chat_id, text=txt, parse_mode="HTML", **kw)
                    else:
                        await progress_msg.edit_text(txt, parse_mode="HTML")
                except Exception:
                    pass

            ok, note = await _deliver_pdf_to_chat(
                context,
                target_chat_id,
                item,
                reply_to_message_id=reply_mid,
                status_cb=_status_notify,
            )
            if progress_msg:
                try:
                    await progress_msg.delete()
                except Exception:
                    pass
            if not ok:
                try:
                    kw = {"reply_to_message_id": reply_mid} if reply_mid else {}
                    err_txt = (
                        "This PDF was deleted from the group and has been removed from the library."
                        if note == "deleted_from_group"
                        else note
                    )
                    await context.bot.send_message(
                        chat_id=target_chat_id,
                        text=(
                            f"⚠️ <b>{html.escape(item.title[:120])}</b>\n"
                            f"{html.escape(err_txt)}\n"
                            + (f"🔗 Source Link: {item.url or item.pdf_url}" if (item.url or item.pdf_url) else "")
                        ),
                        parse_mode="HTML",
                        **kw,
                    )
                except Exception:
                    pass
            raise ApplicationHandlerStop

    if action == "bhgrp2find":
        await cq.answer("Global search is disabled inside /books.", show_alert=True)
        raise ApplicationHandlerStop

    # /books callbacks:
    #   - Pagination & Filters (`bbooks`, `bbflt`) -> OPEN TO ALL MEMBERS!
    #   - DM Delivery (`bbdm`) -> STRICTLY BOT OWNER & GROUP ADMINS ONLY!
    if action in ("bbooks", "bbflt", "bbdm", "bbtog"):
        token = parts[1] if len(parts) >= 2 else ""
        sess = (context.bot_data.get("bh_books_sessions") or {}).get(token)
        if not sess:
            await cq.answer("This search session has expired. Please run /books again.", show_alert=True)
            raise ApplicationHandlerStop

        if action == "bbtog" and len(parts) >= 4:
            await cq.answer()
            page = int(parts[2])
            show_f = parts[3] == "1"
            png_bytes, caption, markup = await asyncio.to_thread(
                _build_books_visual_payload,
                sess["query"],
                sess["rows"],
                sess.get("suggestions") or [],
                token,
                page,
                sess.get("subj_filter", "all"),
                sess.get("analysis"),
                show_f,
            )
            buf = io.BytesIO(png_bytes)
            buf.name = "elisha_books_shelf.png"
            try:
                await cq.message.edit_media(
                    media=InputMediaPhoto(media=buf, caption=caption, parse_mode="HTML"),
                    reply_markup=markup,
                )
            except BadRequest:
                pass
            raise ApplicationHandlerStop

        if action == "bbooks" and len(parts) >= 3:
            await cq.answer()
            page = int(parts[2])
            rows = sess["rows"]
            start = max(0, page * BOOKS_PAGE_SIZE)
            page_slice = rows[start : start + BOOKS_PAGE_SIZE]
            if page_slice:
                verified = await verify_and_prune_deleted_pdfs(page_slice, max_check=BOOKS_PAGE_SIZE)
                if len(verified) < len(page_slice):
                    alive_ids = {int(r["message_id"]) for r in verified}
                    dead_ids = {int(r["message_id"]) for r in page_slice} - alive_ids
                    rows = [r for r in rows if int(r["message_id"]) not in dead_ids]
                    sess["rows"] = rows

            png_bytes, caption, markup = await asyncio.to_thread(
                _build_books_visual_payload,
                sess["query"],
                rows,
                sess.get("suggestions") or [],
                token,
                page,
                sess.get("subj_filter", "all"),
                sess.get("analysis"),
            )
            buf = io.BytesIO(png_bytes)
            buf.name = "elisha_books_shelf.png"
            try:
                await cq.message.edit_media(
                    media=InputMediaPhoto(media=buf, caption=caption, parse_mode="HTML"),
                    reply_markup=markup,
                )
            except BadRequest:
                pass
            raise ApplicationHandlerStop

        if action == "bbflt" and len(parts) >= 3:
            await cq.answer()
            subj_f = parts[2]
            await run_books_ai_search(
                cq.message,
                context,
                sess["query"],
                subj_filter=subj_f,
                token=token,
                edit=True,
            )
            raise ApplicationHandlerStop

        if action == "bbdm" and len(parts) >= 3:
            if not await is_admin_or_bot_owner(update, context):
                await cq.answer(_ALERT_BOOKS_DM_DENIED, show_alert=True)
                raise ApplicationHandlerStop

            idx_s = parts[2]
            rows = sess["rows"]
            idx = int(idx_s)
            if idx < 0 or idx >= len(rows):
                await cq.answer("PDF item was not found.", show_alert=True)
                raise ApplicationHandlerStop
            row = rows[idx]
            item = BookResult(
                title=row["filename"],
                source="vault",
                source_label="Group Library Vault",
                url=row["message_link"],
                tg_chat_id=row["chat_id"],
                tg_message_id=row["message_id"],
            )
            ok, note = await _deliver_pdf_to_chat(context, user.id, item)
            if ok:
                await cq.answer("PDF sent to your DM.", show_alert=False)
            elif note == "deleted_from_group":
                sess["rows"] = [r for r in rows if int(r["message_id"]) != int(row["message_id"])]
                await cq.answer(
                    "This PDF was deleted from the group and has been removed from the library.",
                    show_alert=True,
                )
                try:
                    png_bytes, caption, markup = await asyncio.to_thread(
                        _build_books_visual_payload,
                        sess["query"],
                        sess["rows"],
                        sess.get("suggestions") or [],
                        token,
                        0,
                        sess.get("subj_filter", "all"),
                        sess.get("analysis"),
                    )
                    buf = io.BytesIO(png_bytes)
                    buf.name = "elisha_books_shelf.png"
                    await cq.message.edit_media(
                        media=InputMediaPhoto(media=buf, caption=caption, parse_mode="HTML"),
                        reply_markup=markup,
                    )
                except Exception:
                    pass
            elif note == "dm_blocked":
                bot_uname = await _get_bot_username(context)
                await cq.answer("Please start the bot in DM first to receive PDFs.", show_alert=True)
                try:
                    await cq.message.reply_text(
                        "📩 Please start the bot in DM to receive Group Library PDFs:",
                        reply_markup=InlineKeyboardMarkup([[
                            _btn("📩 Open Bot DM", url=f"https://t.me/{bot_uname}", style="primary")
                        ]]),
                    )
                except Exception:
                    pass
            else:
                await cq.answer(note[:180], show_alert=True)
            raise ApplicationHandlerStop


def register_book_hunter_handlers(application) -> None:
    from telegram.ext import MessageHandler as _RelayMH, filters as _RelayF
    application.add_handler(
        _RelayMH(_RelayF.ChatType.PRIVATE & _RelayF.Document.ALL, _telethon_relay_catcher),
        group=-50,
    )
    application.add_handler(
        MessageHandler(
            filters.Chat(chat_id=TARGET_CHAT_ID) & filters.Document.ALL,
            auto_index_new_group_pdf,
        ),
        group=-7,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.Regex(r"^/start\s+find_[A-Za-z0-9]+"),
            find_start_deeplink,
        ),
        group=-6,
    )
    application.add_handler(
        CommandHandler("find", find_command),
        group=-6,
    )
    application.add_handler(
        MessageHandler(
            filters.PHOTO & filters.CaptionRegex(r"(?i)^\s*/find(?:@\w+)?(?:\s|$)"),
            find_photo_command,
        ),
        group=-6,
    )
    application.add_handler(
        MessageHandler(
            (filters.TEXT | filters.PHOTO) & ~filters.COMMAND,
            find_awaiting_input,
        ),
        group=-6,
    )
    application.add_handler(
        CommandHandler("books", books_dm_command, filters=filters.ChatType.PRIVATE),
        group=-5,
    )
    application.add_handler(
        CallbackQueryHandler(
            book_hunter_callback,
            pattern=r"^(?:bhfind|bhdwn|bhflt|bhgrp2find|bbooks|bbdm|bbflt|bbtog):",
        ),
        group=-6,
    )
    logger.info(
        "✅ Registered ELISHA v5.0: Luxury Editorial PNG /books UI + Auto-Theme + Colored Buttons + Real-Time Indexer + Admin /find."
    )
