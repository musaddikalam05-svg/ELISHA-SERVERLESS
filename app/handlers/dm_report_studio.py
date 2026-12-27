"""app/handlers/dm_report_studio.py — Owner-Only /dmreport Forensic Intelligence Studio (v114.0).

Fixes & Upgrades in v114.0:
  1. FIXED 0-ELISHA-REPLIED BUG (PTB v22.8 `__slots__` fix):
     - Wraps outgoing methods on `type(bot)` (class level `ExtBot`/`Bot`) instead of slotted instance `setattr`,
       capturing EVERY single ELISHA private reply (`send_message`, `reply_text`, `send_sticker`, `send_photo`,
       `send_document`, `send_video`, `send_voice`, `send_audio`, `send_animation`, `send_video_note`,
       `send_poll`, `send_media_group`, `copy_message`, `forward_message`, `edit_message_text`, `edit_message_caption`).
     - Reads the actual returned Telegram `Message` object so exact rendered text (no raw HTML tags),
       exact server timestamp, sticker `file_id`/emoji/pack, photo `file_id`, and `reply_to` snippets are saved!
  2. Visual Sticker & Photo Prefetcher (`data/dm_media_cache/`, bounded 80 files / 12 MB):
     - Downloads static `.webp` stickers, animated/video sticker thumbnails & medium photo previews via Bot API
       and converts them to crisp PNGs via Pillow for direct embedding inside PDF chat bubbles!
  3. Upgraded `/dmreport` / `/DMREPORT` Dashboard:
     - Shows live Bidirectional Capture status (`User + ELISHA`), Full PDF, Last 100 PDF & Today Only PDF.
"""
from __future__ import annotations

from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import contextlib
from datetime import datetime
import functools
import hashlib
import html
import io
import logging
import os
from pathlib import Path
import time
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image as PILImage
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.services import dm_forensic_store as store
from app.services.dm_report_pdf import build_dm_forensic_pdf_bytes

logger = logging.getLogger("elisha.dm_report")

IST = ZoneInfo("Asia/Kolkata")
BASE_DIR = Path(__file__).resolve().parents[2]
MEDIA_CACHE_DIR = BASE_DIR / "data" / "dm_media_cache"
OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
OWNER_IDS = _elisha_get_owner_ids()
HTML = ParseMode.HTML

_SEARCH_WAIT: dict[int, float] = {}
_SEARCH_TTL = 10 * 60
_PAGE_SIZE = 8
_MAX_MEDIA_PER_PDF = 40
_MAX_CACHE_FILES = 80


# ==============================================================================
# 1. RICH MESSAGE EXTRACTION (WORKS FOR BOTH INCOMING & RETURNED OUTGOING MSGS)
# ==============================================================================
def _extract_reply_preview(msg) -> tuple[int | None, str, str]:
    rep = getattr(msg, "reply_to_message", None)
    if rep is None:
        return None, "", ""
    rep_id = getattr(rep, "message_id", None)
    rep_from = getattr(rep, "from_user", None)
    rep_sender = "ELISHA AI" if (rep_from is not None and getattr(rep_from, "is_bot", False)) else "User"
    txt = (getattr(rep, "text", None) or getattr(rep, "caption", None) or "").strip()
    if not txt:
        if getattr(rep, "sticker", None):
            em = getattr(rep.sticker, "emoji", "") or ""
            txt = f"[Sticker {em}]".strip()
        elif getattr(rep, "photo", None):
            txt = "[Photo]"
        elif getattr(rep, "video", None):
            txt = "[Video]"
        elif getattr(rep, "voice", None):
            txt = "[Voice Note]"
        elif getattr(rep, "document", None):
            txt = f"[Document: {getattr(rep.document, 'file_name', 'file')}]"
        elif getattr(rep, "animation", None):
            txt = "[GIF]"
    txt = " ".join(txt.split())[:110]
    return (int(rep_id) if rep_id is not None else None), rep_sender, txt


def _pick_medium_photo_file_id(photos) -> str:
    if not photos:
        return ""
    # Telegram orders PhotoSize from smallest to largest; pick ~320-640px for fast low-RAM preview
    try:
        for p in photos:
            w = int(getattr(p, "width", 0) or 0)
            if 220 <= w <= 640 and getattr(p, "file_id", None):
                return str(p.file_id)
        if len(photos) >= 2 and getattr(photos[-2], "file_id", None):
            return str(photos[-2].file_id)
        return str(getattr(photos[-1], "file_id", "") or "")
    except Exception:
        return ""


def _extract_message_payload(msg) -> tuple[str, str, dict[str, Any]]:
    """Return (msg_type, content_text, extra_meta_dict) for ANY incoming or outgoing Telegram Message."""
    text = (getattr(msg, "text", None) or "").strip()
    caption = (getattr(msg, "caption", None) or "").strip()
    meta: dict[str, Any] = {}

    _, rep_sender, rep_preview = _extract_reply_preview(msg)
    if rep_preview:
        meta["reply_sender"] = rep_sender
        meta["reply_preview"] = rep_preview

    if text:
        mtype = "command" if text.startswith("/") else "text"
        return mtype, text, meta

    if getattr(msg, "sticker", None):
        st = msg.sticker
        emo = str(getattr(st, "emoji", "") or "").strip()
        set_name = str(getattr(st, "set_name", "") or "").strip()
        fid = str(getattr(st, "file_id", "") or "").strip()
        fuid = str(getattr(st, "file_unique_id", "") or "").strip()
        is_anim = bool(getattr(st, "is_animated", False))
        is_vid = bool(getattr(st, "is_video", False))
        thumb = getattr(st, "thumbnail", None) or getattr(st, "thumb", None)
        thumb_fid = str(getattr(thumb, "file_id", "") or "").strip() if thumb else ""

        meta.update({
            "kind": "sticker",
            "file_id": fid,
            "thumb_file_id": thumb_fid,
            "file_unique_id": fuid,
            "emoji": emo,
            "set_name": set_name,
            "is_animated": is_anim,
            "is_video": is_vid,
        })
        body = f"[Sticker {emo}]".strip() if emo else "[Sticker]"
        if set_name:
            body += f" ({set_name})"
        return "sticker", body, meta

    if getattr(msg, "photo", None):
        fid = _pick_medium_photo_file_id(msg.photo)
        meta.update({"kind": "photo", "file_id": fid, "sizes": len(msg.photo)})
        body = f"[Photo] {caption}" if caption else "[Photo]"
        return "photo", body, meta

    if getattr(msg, "document", None):
        doc = msg.document
        fn = getattr(doc, "file_name", None) or "file"
        sz = getattr(doc, "file_size", None)
        sz_tag = f" ({sz // 1024} KB)" if isinstance(sz, int) and sz > 0 else ""
        thumb = getattr(doc, "thumbnail", None) or getattr(doc, "thumb", None)
        meta.update({
            "kind": "document",
            "file_name": str(fn)[:80],
            "mime": str(getattr(doc, "mime_type", "") or "")[:64],
            "thumb_file_id": str(getattr(thumb, "file_id", "") or "") if thumb else "",
        })
        body = f"[Document: {fn}{sz_tag}]" + (f" {caption}" if caption else "")
        return "document", body, meta

    if getattr(msg, "voice", None):
        dur = getattr(msg.voice, "duration", 0) or 0
        meta["duration"] = int(dur)
        return "voice", f"[Voice Note ({dur}s)]", meta

    if getattr(msg, "audio", None):
        title = getattr(msg.audio, "title", None) or getattr(msg.audio, "file_name", None) or "audio"
        body = f"[Audio: {title}]" + (f" {caption}" if caption else "")
        return "audio", body, meta

    if getattr(msg, "video", None):
        vid = msg.video
        dur = getattr(vid, "duration", 0) or 0
        thumb = getattr(vid, "thumbnail", None) or getattr(vid, "thumb", None)
        meta.update({
            "kind": "video",
            "duration": int(dur),
            "thumb_file_id": str(getattr(thumb, "file_id", "") or "") if thumb else "",
        })
        body = f"[Video ({dur}s)]" + (f" {caption}" if caption else "")
        return "video", body, meta

    if getattr(msg, "video_note", None):
        vn = msg.video_note
        dur = getattr(vn, "duration", 0) or 0
        thumb = getattr(vn, "thumbnail", None) or getattr(vn, "thumb", None)
        meta.update({
            "kind": "video_note",
            "duration": int(dur),
            "thumb_file_id": str(getattr(thumb, "file_id", "") or "") if thumb else "",
        })
        return "video_note", f"[Video Note ({dur}s)]", meta

    if getattr(msg, "animation", None):
        an = msg.animation
        thumb = getattr(an, "thumbnail", None) or getattr(an, "thumb", None)
        meta.update({
            "kind": "animation",
            "thumb_file_id": str(getattr(thumb, "file_id", "") or "") if thumb else "",
        })
        body = "[GIF / Animation]" + (f" {caption}" if caption else "")
        return "animation", body, meta

    if getattr(msg, "contact", None):
        c = msg.contact
        cname = f"{getattr(c, 'first_name', '')} {getattr(c, 'last_name', '')}".strip()
        return "contact", f"[Contact: {cname} ({getattr(c, 'phone_number', '')})]", meta

    if getattr(msg, "location", None):
        loc = msg.location
        return "location", f"[Location: {getattr(loc, 'latitude', 0):.5f}, {getattr(loc, 'longitude', 0):.5f}]", meta

    if getattr(msg, "poll", None):
        return "poll", f"[Poll: {getattr(msg.poll, 'question', '')}]", meta

    if caption:
        return "media", caption, meta

    return "other", "[Service / Unsupported Message]", meta


# ==============================================================================
# 2. BIDIRECTIONAL CAPTURE: INCOMING OBSERVER + CLASS-LEVEL PTB v22 OUTGOING HOOK
# ==============================================================================
async def _observe_incoming_dm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Passively log every incoming private DM message without blocking downstream handlers."""
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat or chat.type != "private" or user.is_bot:
        return

    try:
        mtype, content, meta = _extract_message_payload(msg)
        rep_id, _, _ = _extract_reply_preview(msg)
        msg_dt = getattr(msg, "date", None)
        ts_val = msg_dt.timestamp() if msg_dt is not None else time.time()

        await asyncio.to_thread(
            store.log_incoming_dm_sync,
            user_id=int(user.id),
            username=str(getattr(user, "username", "") or ""),
            first_name=str(getattr(user, "first_name", "") or ""),
            last_name=str(getattr(user, "last_name", "") or ""),
            language_code=str(getattr(user, "language_code", "") or ""),
            is_premium=bool(getattr(user, "is_premium", False)),
            message_id=getattr(msg, "message_id", None),
            reply_to_message_id=rep_id,
            msg_type=mtype,
            content=content,
            extra_meta=meta,
            ts=ts_val,
        )
    except Exception as exc:
        logger.debug("_observe_incoming_dm skipped: %s", exc)


def _extract_positive_chat_id(args: tuple, kwargs: dict) -> int | None:
    raw_cid = kwargs.get("chat_id")
    if raw_cid is None and len(args) >= 2:
        # Class-level method wrapper: args[0] is `self` (bot), args[1] is `chat_id`
        raw_cid = args[1]
    try:
        cid = int(raw_cid)
        return cid if cid > 0 else None
    except Exception:
        return None


def _schedule_outgoing_log_from_result(
    res: Any,
    *,
    method_type: str,
    content_kw: str | None,
    args: tuple,
    kwargs: dict,
) -> None:
    """Extract private DM reply details from PTB Message (or tuple of Messages) and log async."""
    # Case 1: send_media_group returns tuple/list of Messages
    if isinstance(res, (list, tuple)) and res and hasattr(res[0], "chat"):
        for item in res:
            _schedule_outgoing_log_from_result(
                item, method_type=method_type, content_kw=content_kw, args=args, kwargs=kwargs
            )
        return

    # Case 2: Standard PTB Message object returned (send_message, send_sticker, send_photo, edit_message_text, etc.)
    if res is not None and hasattr(res, "chat") and getattr(res, "chat", None) is not None:
        chat = res.chat
        if str(getattr(chat, "type", "") or "").lower() != "private":
            return
        uid = int(getattr(chat, "id", 0) or 0)
        if uid <= 0:
            return
        mtype, content, meta = _extract_message_payload(res)
        if method_type in ("text_edit", "caption_edit"):
            mtype = method_type
        rep_id, _, _ = _extract_reply_preview(res)
        if rep_id is None:
            rep_id = kwargs.get("reply_to_message_id")
            if rep_id is None and kwargs.get("reply_parameters") is not None:
                rep_id = getattr(kwargs.get("reply_parameters"), "message_id", None)
        msg_dt = getattr(res, "date", None)
        ts_val = msg_dt.timestamp() if msg_dt is not None else time.time()

        asyncio.create_task(
            asyncio.to_thread(
                store.log_outgoing_dm_sync,
                user_id=uid,
                username=str(getattr(chat, "username", "") or ""),
                first_name=str(getattr(chat, "first_name", "") or ""),
                last_name=str(getattr(chat, "last_name", "") or ""),
                message_id=getattr(res, "message_id", None),
                reply_to_message_id=int(rep_id) if rep_id is not None else None,
                msg_type=mtype,
                content=content,
                extra_meta=meta,
                ts=ts_val,
            )
        )
        return

    # Case 3: Fallback (e.g., copy_message returning MessageId, or edit returning bool True)
    uid = _extract_positive_chat_id(args, kwargs)
    if uid is None:
        return
    raw_txt = ""
    if content_kw and kwargs.get(content_kw) is not None:
        raw_txt = str(kwargs.get(content_kw))
    elif content_kw in ("text", "question") and len(args) >= 3:
        raw_txt = str(args[2])
    if method_type not in ("text", "text_edit"):
        prefix = f"[{method_type.upper()}]"
        raw_txt = f"{prefix} {raw_txt}".strip() if raw_txt else prefix
    sent_mid = getattr(res, "message_id", None) or kwargs.get("message_id")
    rep_to = kwargs.get("reply_to_message_id")
    if rep_to is None and kwargs.get("reply_parameters") is not None:
        rep_to = getattr(kwargs.get("reply_parameters"), "message_id", None)

    asyncio.create_task(
        asyncio.to_thread(
            store.log_outgoing_dm_sync,
            user_id=uid,
            message_id=int(sent_mid) if sent_mid is not None else None,
            reply_to_message_id=int(rep_to) if rep_to is not None else None,
            msg_type=method_type,
            content=raw_txt or f"[{method_type}]",
        )
    )


def _wrap_bot_outgoing_methods(bot) -> None:
    """Wrap outgoing methods on `type(bot)` (class level — 100% compatible with PTB v22 `__slots__`!)."""
    if bot is None:
        store.set_outgoing_hook_status(armed=False, error="bot is None")
        return

    bot_cls = type(bot)
    cls_name = getattr(bot_cls, "__name__", str(bot_cls))
    if getattr(bot_cls, "_elisha_dm_forensic_cls_wrapped_v114", False):
        return

    method_specs: dict[str, tuple[str, str | None]] = {
        "send_message": ("text", "text"),
        "send_photo": ("photo", "caption"),
        "send_document": ("document", "caption"),
        "send_video": ("video", "caption"),
        "send_audio": ("audio", "caption"),
        "send_voice": ("voice", "caption"),
        "send_sticker": ("sticker", None),
        "send_animation": ("animation", "caption"),
        "send_video_note": ("video_note", None),
        "send_poll": ("poll", "question"),
        "send_media_group": ("media_group", None),
        "copy_message": ("copied_msg", "caption"),
        "forward_message": ("forwarded_msg", None),
        "edit_message_text": ("text_edit", "text"),
        "edit_message_caption": ("caption_edit", "caption"),
    }

    wrapped_count = 0
    for m_name, (m_type, content_kw) in method_specs.items():
        orig = getattr(bot_cls, m_name, None)
        if orig is None or not callable(orig):
            continue
        if getattr(orig, "_elisha_dm_forensic_wrapped_fn", False):
            wrapped_count += 1
            continue

        @functools.wraps(orig)
        async def _wrapped(self, *args, __orig=orig, __mtype=m_type, __ckw=content_kw, **kwargs):
            res = await __orig(self, *args, **kwargs)
            try:
                _schedule_outgoing_log_from_result(
                    res,
                    method_type=__mtype,
                    content_kw=__ckw,
                    args=(self, *args),
                    kwargs=kwargs,
                )
            except Exception as exc:
                logger.debug("DM outgoing capture hook error (%s): %s", __mtype, exc)
            return res

        _wrapped._elisha_dm_forensic_wrapped_fn = True  # type: ignore[attr-defined]
        try:
            setattr(bot_cls, m_name, _wrapped)
            wrapped_count += 1
        except Exception as exc:
            logger.warning("Could not wrap %s.%s: %s", cls_name, m_name, exc)

    if wrapped_count > 0:
        with contextlib.suppress(Exception):
            setattr(bot_cls, "_elisha_dm_forensic_cls_wrapped_v114", True)
        store.set_outgoing_hook_status(armed=True, cls_name=cls_name, methods_wrapped=wrapped_count)
        print(
            f"✅ ELISHA DM Forensic Outgoing Hook v114 ARMED on {cls_name} ({wrapped_count} methods — User + ELISHA)",
            flush=True,
        )
    else:
        store.set_outgoing_hook_status(armed=False, cls_name=cls_name, error="0 methods wrapped")
        print(f"⚠️ ELISHA DM Forensic Outgoing Hook FAILED on {cls_name}!", flush=True)


# ==============================================================================
# 3. STICKER & PHOTO PREVIEW PREFETCHER FOR PDF EMBEDDING (LOW-RAM CACHED)
# ==============================================================================
def _prune_media_cache() -> None:
    try:
        if not MEDIA_CACHE_DIR.is_dir():
            return
        files = sorted(MEDIA_CACHE_DIR.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[_MAX_CACHE_FILES:]:
            with contextlib.suppress(Exception):
                old.unlink(missing_ok=True)
    except Exception:
        pass


def _convert_bytes_to_preview_png(raw_bytes: bytes, out_path: Path, *, max_dim: int = 180) -> bool:
    try:
        with PILImage.open(io.BytesIO(raw_bytes)) as im:
            im = im.convert("RGBA")
            im.thumbnail((max_dim, max_dim))
            out_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = out_path.with_suffix(".tmp")
            im.save(tmp, format="PNG", optimize=True)
            os.replace(tmp, out_path)
        return out_path.is_file() and out_path.stat().st_size > 100
    except Exception:
        return False


async def _prefetch_media_assets(bot, messages: list[dict[str, Any]]) -> dict[str, str]:
    """Download & convert sticker/photo preview thumbnails into compact PNGs for PDF bubbles."""
    MEDIA_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    targets: list[tuple[str, int]] = []  # (file_id, max_dim)
    seen: set[str] = set()

    for m in messages:
        mtype = str(m.get("msg_type") or "").lower()
        meta = m.get("_meta") if isinstance(m.get("_meta"), dict) else store.parse_extra_meta(m.get("extra_meta"))
        fid = ""
        max_dim = 180
        if mtype == "sticker":
            if meta.get("is_animated") or meta.get("is_video"):
                fid = str(meta.get("thumb_file_id") or "").strip()
            else:
                fid = str(meta.get("file_id") or meta.get("thumb_file_id") or "").strip()
            max_dim = 168
        elif mtype == "photo":
            fid = str(meta.get("file_id") or "").strip()
            max_dim = 320
        elif mtype in ("video", "animation", "video_note", "document"):
            fid = str(meta.get("thumb_file_id") or "").strip()
            max_dim = 220

        if fid and fid not in seen:
            seen.add(fid)
            targets.append((fid, max_dim))
            if len(targets) >= _MAX_MEDIA_PER_PDF:
                break

    if not targets:
        return {}

    result_paths: dict[str, str] = {}
    sem = asyncio.Semaphore(4)

    async def _fetch_one(fid: str, max_dim: int) -> None:
        key = hashlib.sha1(fid.encode("utf-8")).hexdigest()[:20]
        dst = MEDIA_CACHE_DIR / f"{key}.png"
        if dst.is_file() and dst.stat().st_size > 100:
            result_paths[fid] = str(dst)
            return
        async with sem:
            try:
                tg_file = await asyncio.wait_for(bot.get_file(fid), timeout=5.0)
                fsize = int(getattr(tg_file, "file_size", 0) or 0)
                if fsize > 4 * 1024 * 1024:
                    return
                raw = await asyncio.wait_for(tg_file.download_as_bytearray(), timeout=6.0)
                if raw:
                    ok = await asyncio.to_thread(_convert_bytes_to_preview_png, bytes(raw), dst, max_dim=max_dim)
                    if ok:
                        result_paths[fid] = str(dst)
            except Exception:
                pass

    await asyncio.gather(*(_fetch_one(fid, md) for fid, md in targets), return_exceptions=True)
    await asyncio.to_thread(_prune_media_cache)
    return result_paths


# ==============================================================================
# 4. INTERACTIVE /dmreport UI (USER LIST + SEARCH + DOSSIER + FULL/TODAY PDF)
# ==============================================================================
def _fmt_ago(ts: float | None) -> str:
    if not ts:
        return "—"
    diff = max(0, int(time.time() - float(ts)))
    if diff < 60:
        return f"{diff}s ago"
    if diff < 3600:
        return f"{diff // 60}m ago"
    if diff < 86400:
        return f"{diff // 3600}h ago"
    return f"{diff // 86400}d ago"


def _fmt_ist(ts: float | None) -> str:
    if not ts:
        return "Unknown"
    try:
        return datetime.fromtimestamp(float(ts), tz=IST).strftime("%d %b %Y, %I:%M %p IST")
    except Exception:
        return "Unknown"


def _fmt_short_time(ts: float | None) -> str:
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(float(ts), tz=IST).strftime("%I:%M %p")
    except Exception:
        return ""


def _build_user_list_screen(
    *,
    query: str = "",
    page: int = 0,
    note: str = "",
) -> tuple[str, InlineKeyboardMarkup]:
    stats = store.get_dm_overview_stats_sync()
    users, total = store.list_dm_users_sync(query=query, page=page, page_size=_PAGE_SIZE, exclude_owner=True)
    total_pages = max(1, (total + _PAGE_SIZE - 1) // _PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    hook = store.get_outgoing_hook_status()
    hook_badge = f"🟢 ON ({hook['methods_wrapped']} hooks · User + ELISHA)" if hook.get("armed") else "🔴 OFF"

    lines = [
        "╭━━━━━━━━━━━━━━━━━━━━━━╮",
        "  🕵️ <b>ELISHA DM FORENSIC STUDIO v114.2</b>  ",
        "╰━━━━━━━━━━━━━━━━━━━━━━╯",
        "<blockquote>"
        f"👥 <b>DM Users:</b> <code>{stats['total_users']}</code>  |  🟢 <b>Active Today:</b> <code>{stats['active_today']}</code>\n"
        f"💬 <b>Total Msgs:</b> <code>{stats['total_messages']}</code>  (📥 <code>{stats['incoming_messages']}</code> user · 📤 <code>{stats['outgoing_messages']}</code> ELISHA)\n"
        f"📡 <b>Live Capture:</b> {hook_badge}"
        "</blockquote>",
    ]

    if query:
        lines.append(f"🔎 <b>Search Filter:</b> <code>{html.escape(query)}</code>  (Matches: <b>{total}</b>)")
    else:
        lines.append(f"📋 <b>DM Users Directory</b>  —  Page <b>{page + 1}/{total_pages}</b> ({total} users)")

    lines.append("")

    rows: list[list[InlineKeyboardButton]] = []
    if not users:
        if query:
            lines.append("<i>No users matched this search query. Try another Name, @username, or User ID.</i>")
        else:
            lines.append("<i>No DM user records found yet. Users will appear automatically when they message ELISHA.</i>")
    else:
        start_num = page * _PAGE_SIZE + 1
        for idx, u in enumerate(users):
            uid = int(u["user_id"])
            fn = str(u.get("first_name") or "").strip()
            ln = str(u.get("last_name") or "").strip()
            full_name = (" ".join(p for p in (fn, ln) if p)).strip() or f"User {uid}"
            uname = str(u.get("username") or "").strip().lstrip("@")
            uname_tag = f"@{uname}" if uname else "no-username"
            in_c = int(u.get("in_count") or 0)
            out_c = int(u.get("out_count") or 0)
            ago = _fmt_ago(u.get("last_seen_ts"))

            lines.append(
                f"<b>{start_num + idx}.</b> <a href=\"tg://user?id={uid}\">{html.escape(full_name)}</a> "
                f"(<code>{html.escape(uname_tag)}</code>)\n"
                f"    🆔 <code>{uid}</code>  •  💬 <b>{in_c + out_c}</b> (📥{in_c}/📤{out_c})  •  🕒 {ago}"
            )

            btn_lbl = f"👤 {full_name[:18]}" + (f" (@{uname[:11]})" if uname else f" [{uid}]")
            rows.append([InlineKeyboardButton(btn_lbl, callback_data=f"dmrep:u:{uid}:{page}")])

    nav_row: list[InlineKeyboardButton] = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"dmrep:p:{page - 1}"))
    if page + 1 < total_pages:
        nav_row.append(InlineKeyboardButton("Next ➡️", callback_data=f"dmrep:p:{page + 1}"))
    if nav_row:
        rows.append(nav_row)

    search_row = [InlineKeyboardButton("🔍 Search (Name / @User / ID)", callback_data="dmrep:search")]
    if query:
        search_row.append(InlineKeyboardButton("✖️ Clear Filter", callback_data="dmrep:clear"))
    rows.append(search_row)

    rows.append([
        InlineKeyboardButton("🔄 Refresh", callback_data=f"dmrep:p:{page}"),
        InlineKeyboardButton("🏠 Main Menu", callback_data="mpro:home"),
    ])

    if note:
        lines.append(f"\n{note}")

    return "\n".join(lines), InlineKeyboardMarkup(rows)



# ==============================================================================
# 4B. CLEAN TELEGRAM TEXT TRANSCRIPT ENGINE (v114.2 — User + ELISHA Exchanges)
# ==============================================================================
def _fmt_exchange_ts(ts: float | None) -> str:
    if not ts:
        return "Unknown"
    try:
        return datetime.fromtimestamp(float(ts), tz=IST).strftime("%d %b, %H:%M")
    except Exception:
        return "Unknown"


def _format_msg_for_text(m: dict[str, Any]) -> str:
    mtype = str(m.get("msg_type") or "text").lower()
    raw = str(m.get("content") or "").strip()
    meta = m.get("_meta") if isinstance(m.get("_meta"), dict) else store.parse_extra_meta(m.get("extra_meta"))

    if mtype == "sticker":
        emo = str(meta.get("emoji") or "").strip()
        return f"[sent a sticker {emo}]" if emo else "[sent a sticker]"
    if mtype == "photo" and raw.lower() in ("[photo]", "photo", ""):
        return "[sent a photo]"
    if mtype == "video" and raw.lower().startswith("[video") and "]" in raw and len(raw) <= 22:
        return f"[sent a video {raw[1:-1]}]" if "(" in raw else "[sent a video]"
    if mtype == "animation" and raw.lower() in ("[gif / animation]", "[gif]", ""):
        return "[sent a GIF]"
    return raw or f"[{mtype}]"


def _group_messages_into_exchanges(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group chronological messages into clean Telegram-style exchange blocks:
        🕐 20 Dec, 18:05
        👤 <user message>
        🤖 <ELISHA reply>
    """
    exchanges: list[dict[str, Any]] = []
    for m in messages:
        direction = "in" if str(m.get("direction") or "in").lower() == "in" else "out"
        ts_val = float(m.get("created_ts") or 0.0)
        body = _format_msg_for_text(m)

        if not exchanges:
            exchanges.append({"ts": ts_val, "items": [(direction, body)]})
            continue

        cur = exchanges[-1]
        has_out = any(d == "out" for d, _ in cur["items"])
        gap = abs(ts_val - float(cur["ts"] or ts_val))

        if direction == "in":
            if has_out or gap > 60.0:
                exchanges.append({"ts": ts_val, "items": [(direction, body)]})
            else:
                cur["items"].append((direction, body))
        else:
            if gap <= 600.0:
                cur["items"].append((direction, body))
            else:
                exchanges.append({"ts": ts_val, "items": [(direction, body)]})
    return exchanges


def _render_exchange_block_html(ex: dict[str, Any], *, max_msg_chars: int = 1200) -> str:
    t_str = _fmt_exchange_ts(ex.get("ts"))
    lines = [f"🕐 <b>{html.escape(t_str)}</b>"]
    for direction, body in ex.get("items") or []:
        icon = "👤" if direction == "in" else "🤖"
        txt = body if len(body) <= max_msg_chars else (body[: max_msg_chars - 1].rstrip() + "…")
        lines.append(f"{icon} {html.escape(txt)}")
    return "\n".join(lines)


def _render_exchange_block_plain(ex: dict[str, Any]) -> str:
    t_str = _fmt_exchange_ts(ex.get("ts"))
    lines = [f"🕐 {t_str}"]
    for direction, body in ex.get("items") or []:
        icon = "👤" if direction == "in" else "🤖"
        lines.append(f"{icon} {body}")
    return "\n".join(lines)


def _paginate_html_blocks(blocks: list[str], *, max_chars: int = 3400) -> list[list[str]]:
    if not blocks:
        return [[]]
    pages: list[list[str]] = []
    cur: list[str] = []
    cur_len = 0
    for blk in blocks:
        add_len = len(blk) + (2 if cur else 0)
        if cur and (cur_len + add_len) > max_chars:
            pages.append(cur)
            cur = [blk]
            cur_len = len(blk)
        else:
            cur.append(blk)
            cur_len += add_len
    if cur:
        pages.append(cur)
    return pages or [[]]


def _build_text_transcript_page(
    user_id: int,
    *,
    scope: str = "all",
    page_spec: str = "last",
    back_page: int = 0,
) -> tuple[str, InlineKeyboardMarkup] | None:
    since_ts = (
        datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        if scope == "today"
        else None
    )
    dossier = store.get_user_forensic_dossier_sync(user_id, max_messages=None, since_ts=since_ts)
    if not dossier:
        return None

    u = dossier["user"]
    messages = dossier["messages"]
    uid = int(u["user_id"])
    full_name = (" ".join(p for p in (u.get("first_name"), u.get("last_name")) if p)).strip() or f"User {uid}"

    exchanges = _group_messages_into_exchanges(messages)
    n_ex = len(exchanges)
    ex_lbl = f"{n_ex} exchange{'s' if n_ex != 1 else ''}"
    scope_tag = " · Today" if scope == "today" else ""

    html_blocks = [_render_exchange_block_html(ex) for ex in exchanges]
    pages = _paginate_html_blocks(html_blocks, max_chars=3350)
    total_pages = len(pages)

    if page_spec == "last":
        page = total_pages - 1
    elif str(page_spec).isdigit():
        page = max(0, min(int(page_spec), total_pages - 1))
    else:
        page = 0

    header = f"✨ <b>{html.escape(full_name)}</b> (<code>{uid}</code>) · <b>{ex_lbl}</b>{scope_tag}"
    if total_pages > 1:
        header += f"  <i>(Page {page + 1}/{total_pages})</i>"

    body_blocks = pages[page]
    if body_blocks:
        text = header + "\n\n" + "\n\n".join(body_blocks)
    else:
        text = header + "\n\n<i>No messages recorded in this timeframe yet.</i>"

    rows: list[list[InlineKeyboardButton]] = []
    if total_pages > 1:
        nav: list[InlineKeyboardButton] = []
        if page > 0:
            nav.append(InlineKeyboardButton("⬅️ Older", callback_data=f"dmrep:txt:{uid}:{scope}:{page - 1}:{back_page}"))
        nav.append(InlineKeyboardButton(f"📄 {page + 1}/{total_pages}", callback_data="dmrep:noop"))
        if page + 1 < total_pages:
            nav.append(InlineKeyboardButton("Newer ➡️", callback_data=f"dmrep:txt:{uid}:{scope}:{page + 1}:{back_page}"))
        rows.append(nav)

    rows.append([
        InlineKeyboardButton(
            "• 📜 All" if scope == "all" else "📜 All",
            callback_data=f"dmrep:txt:{uid}:all:last:{back_page}",
        ),
        InlineKeyboardButton(
            "• 📅 Today" if scope == "today" else "📅 Today",
            callback_data=f"dmrep:txt:{uid}:today:last:{back_page}",
        ),
        InlineKeyboardButton("🔄 Refresh", callback_data=f"dmrep:txt:{uid}:{scope}:{page}:{back_page}"),
    ])
    rows.append([
        InlineKeyboardButton("📨 Send Full Chat in Text", callback_data=f"dmrep:txtsend:{uid}:{scope}"),
        InlineKeyboardButton("📝 Download .TXT", callback_data=f"dmrep:txtfile:{uid}:{scope}"),
    ])
    rows.append([
        InlineKeyboardButton("📄 PDF Report", callback_data=f"dmrep:pdf:{uid}:{scope}"),
        InlineKeyboardButton("⬅️ Back to Dossier", callback_data=f"dmrep:u:{uid}:{back_page}"),
    ])
    return text, InlineKeyboardMarkup(rows)


def _build_full_text_chunks_and_file(user_id: int, *, scope: str = "all") -> dict[str, Any] | None:
    """Return copyable Telegram HTML chunks + full UTF-8 .txt BytesIO in exact exchange format."""
    since_ts = (
        datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        if scope == "today"
        else None
    )
    dossier = store.get_user_forensic_dossier_sync(user_id, max_messages=None, since_ts=since_ts)
    if not dossier:
        return None

    u = dossier["user"]
    messages = dossier["messages"]
    uid = int(u["user_id"])
    full_name = (" ".join(p for p in (u.get("first_name"), u.get("last_name")) if p)).strip() or f"User {uid}"

    exchanges = _group_messages_into_exchanges(messages)
    n_ex = len(exchanges)
    ex_lbl = f"{n_ex} exchange{'s' if n_ex != 1 else ''}"
    scope_tag = " · Today" if scope == "today" else ""

    html_blocks = [_render_exchange_block_html(ex, max_msg_chars=1800) for ex in exchanges]
    pages = _paginate_html_blocks(html_blocks, max_chars=3600)
    html_chunks: list[str] = []
    for idx, blk_list in enumerate(pages):
        hdr = f"✨ <b>{html.escape(full_name)}</b> (<code>{uid}</code>) · <b>{ex_lbl}</b>{scope_tag}"
        if len(pages) > 1:
            hdr += f"  <i>({idx + 1}/{len(pages)})</i>"
        if blk_list:
            html_chunks.append(hdr + "\n\n" + "\n\n".join(blk_list))
        else:
            html_chunks.append(hdr + "\n\n<i>No messages recorded yet.</i>")

    plain_header = f"✨ {full_name} ({uid}) · {ex_lbl}{scope_tag}"
    plain_blocks = [_render_exchange_block_plain(ex) for ex in exchanges]
    plain_full = plain_header + "\n\n\n" + "\n\n".join(plain_blocks) + "\n"
    txt_buf = io.BytesIO(plain_full.encode("utf-8"))
    safe_slug = "".join(ch if (ch.isalnum() or ch in "_-") else "_" for ch in full_name).strip("_")[:24] or str(uid)
    txt_buf.name = f"ELISHA_DM_Chat_{safe_slug}_{uid}.txt"

    return {
        "full_name": full_name,
        "user_id": uid,
        "exchanges": n_ex,
        "stats": dossier["stats"],
        "html_chunks": html_chunks,
        "txt_buf": txt_buf,
    }


def _build_user_dossier_screen(user_id: int, back_page: int = 0) -> tuple[str, InlineKeyboardMarkup] | None:
    dossier = store.get_user_forensic_dossier_sync(user_id, max_messages=8)
    if not dossier:
        return None

    u = dossier["user"]
    st = dossier["stats"]
    recent = dossier["messages"]

    uid = int(u["user_id"])
    fn = str(u.get("first_name") or "").strip()
    ln = str(u.get("last_name") or "").strip()
    full_name = (" ".join(p for p in (fn, ln) if p)).strip() or f"User {uid}"
    uname = str(u.get("username") or "").strip().lstrip("@")
    uname_disp = f"@{uname}" if uname else "Not set"
    avg_lat = st.get("avg_latency_ms")
    lat_disp = f"{avg_lat}ms" if (avg_lat is not None and avg_lat < 1000) else (f"{avg_lat / 1000:.1f}s" if avg_lat is not None else "N/A")

    lines = [
        "╭━━━━━━━━━━━━━━━━━━━━━━╮",
        "  📁 <b>DM FORENSIC USER DOSSIER</b>  ",
        "╰━━━━━━━━━━━━━━━━━━━━━━╯",
        f"👤 <b>Name:</b> <a href=\"tg://user?id={uid}\">{html.escape(full_name)}</a>",
        f"🔗 <b>Username:</b> <code>{html.escape(uname_disp)}</code>  |  🆔 <b>ID:</b> <code>{uid}</code>",
        f"📅 <b>First DM:</b> <code>{html.escape(_fmt_ist(u.get('first_seen_ts')))}</code>",
        f"🕒 <b>Last Seen:</b> <code>{html.escape(_fmt_ist(u.get('last_seen_ts')))}</code>",
        "",
        "<blockquote>"
        f"💬 <b>Total Messages:</b> <code>{st['total_all']}</code>\n"
        f"📥 <b>User Sent:</b> <code>{st['in_count']}</code>  |  📤 <b>ELISHA Replied:</b> <code>{st['out_count']}</code>\n"
        f"⌨️ <b>Commands:</b> <code>{st['cmd_count']}</code>  |  🖼️ <b>Media/Stickers:</b> <code>{st['media_count']}</code> (🎯 {st.get('sticker_count', 0)})\n"
        f"⚡ <b>Avg Reply Speed:</b> <code>{lat_disp}</code>"
        "</blockquote>",
    ]

    if recent:
        lines.append("📝 <b>Latest Conversation (User + ELISHA):</b>")
        for m in recent[-6:]:
            who = "👤" if m.get("direction") == "in" else "✨"
            t_lbl = _fmt_short_time(m.get("created_ts"))
            snippet = " ".join(str(m.get("content") or "").split())
            if len(snippet) > 78:
                snippet = snippet[:77].rstrip() + "…"
            lines.append(f"{who} <code>{t_lbl}</code> {html.escape(snippet)}")

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("💬 View Chat in Text", callback_data=f"dmrep:txt:{uid}:all:last:{back_page}"),
            InlineKeyboardButton("📨 Send Full Text", callback_data=f"dmrep:txtsend:{uid}:all"),
        ],
        [InlineKeyboardButton("📄 Full Forensic PDF (Telegram Left/Right)", callback_data=f"dmrep:pdf:{uid}:all")],
        [
            InlineKeyboardButton("⚡ Last 100 PDF", callback_data=f"dmrep:pdf:{uid}:100"),
            InlineKeyboardButton("📅 Today PDF", callback_data=f"dmrep:pdf:{uid}:today"),
            InlineKeyboardButton("📝 .TXT File", callback_data=f"dmrep:txtfile:{uid}:all"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh Dossier", callback_data=f"dmrep:u:{uid}:{back_page}"),
            InlineKeyboardButton("⬅️ Back to User List", callback_data=f"dmrep:p:{back_page}"),
        ],
    ])
    return "\n".join(lines), kb


async def dmreport_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Owner-only `/dmreport` (or `/DMREPORT`) or `/dmreport <name|@username|user_id>`."""
    user = update.effective_user
    msg = update.effective_message
    chat = update.effective_chat
    if not user or not msg or not chat or user.id not in OWNER_IDS:
        return
    if chat.type != "private":
        await msg.reply_text("🕵️ Use <code>/dmreport</code> in my private DM.", parse_mode=HTML)
        return

    _SEARCH_WAIT.pop(user.id, None)
    raw_text = (msg.text or "").strip()
    parts = raw_text.split(maxsplit=1)
    query = parts[1].strip() if len(parts) > 1 else ""
    context.user_data["dmrep_query"] = query

    q_toks = query.split()
    if len(q_toks) == 2 and ("text" in (q_toks[0].lower(), q_toks[1].lower()) or "txt" in (q_toks[0].lower(), q_toks[1].lower())):
        uid_tok = q_toks[1] if q_toks[0].lower() in ("text", "txt") else q_toks[0]
        if uid_tok.isdigit():
            res_t = await asyncio.to_thread(_build_text_transcript_page, int(uid_tok), scope="all", page_spec="last", back_page=0)
            if res_t is not None:
                await msg.reply_text(res_t[0], parse_mode=HTML, reply_markup=res_t[1], disable_web_page_preview=True)
                return

    if query.isdigit():
        res = await asyncio.to_thread(_build_user_dossier_screen, int(query), 0)
        if res is not None:
            await msg.reply_text(res[0], parse_mode=HTML, reply_markup=res[1], disable_web_page_preview=True)
            return

    text, kb = await asyncio.to_thread(_build_user_list_screen, query=query, page=0)
    await msg.reply_text(text, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)


async def _safe_edit(q, text: str, kb: InlineKeyboardMarkup | None):
    try:
        await q.edit_message_text(text, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            with contextlib.suppress(Exception):
                await q.message.reply_text(text, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)


async def on_dmrep_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or user.id not in OWNER_IDS:
        if q:
            await q.answer("Owner only.", show_alert=True)
        return

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    uid = user.id

    if act == "scancel":
        _SEARCH_WAIT.pop(uid, None)
        await q.answer("Search cancelled")
        with contextlib.suppress(Exception):
            await q.message.delete()
        return

    if act == "clear":
        _SEARCH_WAIT.pop(uid, None)
        context.user_data["dmrep_query"] = ""
        await q.answer("Filter cleared")
        text, kb = await asyncio.to_thread(_build_user_list_screen, query="", page=0)
        await _safe_edit(q, text, kb)
        return

    if act == "p":
        page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        cur_q = str(context.user_data.get("dmrep_query") or "")
        await q.answer()
        text, kb = await asyncio.to_thread(_build_user_list_screen, query=cur_q, page=page)
        await _safe_edit(q, text, kb)
        return

    if act == "search":
        await q.answer()
        _SEARCH_WAIT[uid] = time.time()
        await context.bot.send_message(
            chat_id=uid,
            text=(
                "🔍 <b>SEARCH DM USER</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "Send the user's <b>Name</b>, <b>@username</b>, <b>Numeric User ID</b>, or any chat keyword:\n\n"
                "<i>Examples:</i> <code>Aryan</code> · <code>@aryan_neet</code> · <code>9018787174</code>"
            ),
            parse_mode=HTML,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✖️ Cancel Search", callback_data="dmrep:scancel")]]),
        )
        return

    if act == "u":
        try:
            target_uid = int(parts[2])
        except (IndexError, ValueError):
            await q.answer("Invalid user.", show_alert=True)
            return
        back_page = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
        await q.answer()
        res = await asyncio.to_thread(_build_user_dossier_screen, target_uid, back_page)
        if res is None:
            await q.answer("User record not found.", show_alert=True)
            return
        await _safe_edit(q, res[0], res[1])
        return

    if act == "noop":
        await q.answer()
        return

    if act == "txt":
        try:
            target_uid = int(parts[2])
        except (IndexError, ValueError):
            await q.answer("Invalid user.", show_alert=True)
            return
        scope = parts[3] if len(parts) > 3 and parts[3] in ("all", "today") else "all"
        page_spec = parts[4] if len(parts) > 4 else "last"
        back_page = int(parts[5]) if len(parts) > 5 and parts[5].isdigit() else 0
        await q.answer()
        res_t = await asyncio.to_thread(
            _build_text_transcript_page, target_uid, scope=scope, page_spec=page_spec, back_page=back_page
        )
        if res_t is None:
            await q.answer("No DM records found.", show_alert=True)
            return
        await _safe_edit(q, res_t[0], res_t[1])
        return

    if act == "txtsend":
        try:
            target_uid = int(parts[2])
        except (IndexError, ValueError):
            await q.answer("Invalid user.", show_alert=True)
            return
        scope = parts[3] if len(parts) > 3 and parts[3] in ("all", "today") else "all"
        await q.answer("Sending full chat in text… 💬")
        pack = await asyncio.to_thread(_build_full_text_chunks_and_file, target_uid, scope=scope)
        if pack is None:
            await context.bot.send_message(chat_id=uid, text="⚠️ No DM records found for this user.")
            return
        chunks = pack["html_chunks"]
        for ch in chunks[:12]:
            await context.bot.send_message(
                chat_id=uid,
                text=ch,
                parse_mode=HTML,
                disable_web_page_preview=True,
            )
            if len(chunks) > 1:
                await asyncio.sleep(0.25)
        if len(chunks) > 12:
            await context.bot.send_document(
                chat_id=uid,
                document=pack["txt_buf"],
                filename=pack["txt_buf"].name,
                caption=(
                    f"📝 <b>Full Chat Archive ({pack['exchanges']} exchanges)</b>\n"
                    f"<i>Chat was {len(chunks)} pages long — full transcript attached as .TXT above!</i>"
                ),
                parse_mode=HTML,
            )
        return

    if act == "txtfile":
        try:
            target_uid = int(parts[2])
        except (IndexError, ValueError):
            await q.answer("Invalid user.", show_alert=True)
            return
        scope = parts[3] if len(parts) > 3 and parts[3] in ("all", "today") else "all"
        await q.answer("Exporting .TXT transcript… 📝")
        pack = await asyncio.to_thread(_build_full_text_chunks_and_file, target_uid, scope=scope)
        if pack is None:
            await context.bot.send_message(chat_id=uid, text="⚠️ No DM records found for this user.")
            return
        st = pack["stats"]
        await context.bot.send_document(
            chat_id=uid,
            document=pack["txt_buf"],
            filename=pack["txt_buf"].name,
            caption=(
                f"📝 <b>ELISHA DM TEXT TRANSCRIPT (.TXT)</b>\n"
                f"👤 <b>{html.escape(pack['full_name'])}</b> (<code>{target_uid}</code>) · <b>{pack['exchanges']} exchanges</b>\n"
                f"💬 📥 {st['in_count']} user · 📤 {st['out_count']} ELISHA"
            ),
            parse_mode=HTML,
        )
        return

    if act == "pdf":
        try:
            target_uid = int(parts[2])
        except (IndexError, ValueError):
            await q.answer("Invalid user.", show_alert=True)
            return
        mode = parts[3] if len(parts) > 3 else "all"
        max_msgs = 100 if mode == "100" else None
        since_ts = (
            datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
            if mode == "today"
            else None
        )

        await q.answer("Building rich PDF with emojis & stickers… 📄")
        with contextlib.suppress(Exception):
            await context.bot.send_chat_action(chat_id=uid, action=ChatAction.UPLOAD_DOCUMENT)

        status_m = await context.bot.send_message(
            chat_id=uid,
            text=(
                "🎨 <b>Generating Advanced Forensic PDF Transcript…</b>\n"
                "<i>Compiling User + ELISHA conversation, color emojis, stickers &amp; timestamps…</i>"
            ),
            parse_mode=HTML,
        )

        try:
            dossier = await asyncio.to_thread(
                store.get_user_forensic_dossier_sync,
                target_uid,
                max_msgs,
                since_ts,
            )
            if not dossier:
                await status_m.edit_text("⚠️ No DM records found for this user.")
                return

            # Prefetch sticker & photo preview PNGs cleanly before building PDF
            media_paths = await _prefetch_media_assets(context.bot, dossier.get("messages") or [])
            pdf_buf = await asyncio.to_thread(build_dm_forensic_pdf_bytes, dossier, media_paths=media_paths)

            u = dossier["user"]
            st = dossier["stats"]
            full_name = (" ".join(p for p in (u.get("first_name"), u.get("last_name")) if p)).strip() or f"User {target_uid}"
            uname = str(u.get("username") or "").strip().lstrip("@")
            uname_tag = f"@{uname}" if uname else "Not set"
            scope_lbl = "Today Only" if mode == "today" else ("Last 100" if mode == "100" else "Full History")

            caption = (
                "🕵️ <b>ELISHA DM FORENSIC REPORT (PDF v114.2)</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"👤 <b>User:</b> <a href=\"tg://user?id={target_uid}\">{html.escape(full_name)}</a> (<code>{html.escape(uname_tag)}</code>)\n"
                f"🆔 <b>User ID:</b> <code>{target_uid}</code>  ·  📂 <b>Scope:</b> {scope_lbl}\n"
                f"💬 <b>Included Messages:</b> <code>{st['shown_count']}</code> / <code>{st['total_all']}</code> "
                f"(📥 {st['in_count']} user · 📤 {st['out_count']} ELISHA)\n"
                f"🎨 <b>Embedded Stickers/Media:</b> <code>{len(media_paths)}</code>\n"
                f"📅 <b>Generated:</b> <code>{datetime.now(IST).strftime('%d %b %Y, %I:%M %p IST')}</code>"
            )

            await context.bot.send_document(
                chat_id=uid,
                document=pdf_buf,
                filename=pdf_buf.name,
                caption=caption,
                parse_mode=HTML,
            )
            with contextlib.suppress(Exception):
                await status_m.delete()
        except Exception as exc:
            logger.exception("DM report PDF generation failed for user=%s", target_uid)
            with contextlib.suppress(Exception):
                await status_m.edit_text(
                    f"⚠️ <b>PDF Generation Error:</b> <code>{html.escape(str(exc)[:220])}</code>",
                    parse_mode=HTML,
                )
        return

    await q.answer()


async def on_dmrep_search_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or chat.type != "private" or user.id not in OWNER_IDS:
        return
    ts = _SEARCH_WAIT.get(user.id)
    if ts is None:
        return
    if time.time() - ts > _SEARCH_TTL:
        _SEARCH_WAIT.pop(user.id, None)
        return

    raw = (msg.text or "").strip()
    if not raw:
        return
    if raw.startswith("/"):
        _SEARCH_WAIT.pop(user.id, None)
        if raw.split()[0].lower().startswith("/cancel"):
            await msg.reply_text("❌ Search cancelled.")
            raise ApplicationHandlerStop
        return

    _SEARCH_WAIT.pop(user.id, None)
    context.user_data["dmrep_query"] = raw
    text, kb = await asyncio.to_thread(_build_user_list_screen, query=raw, page=0)
    await msg.reply_text(text, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
    raise ApplicationHandlerStop


def _pick_free_group(app, preferred: int, step: int = 1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g += step
    return g


def _hook_dm_engagement_logger() -> None:
    """Also mirror dm_engagement.log_dm_message('assistant'|'admin'|'subah'|'sawaal') in real time."""
    try:
        from app.features import dm_engagement as _dme
        orig_fn = getattr(_dme, "log_dm_message", None)
        if orig_fn is None or getattr(orig_fn, "_elisha_forensic_mirrored", False):
            return

        @functools.wraps(orig_fn)
        def _mirrored_log_dm_message(user_id: int, role: str, text: str) -> None:
            orig_fn(user_id, role, text)
            try:
                r = str(role or "").strip().lower()
                if r in ("assistant", "admin", "subah", "sawaal"):
                    mtype = "voice" if str(text or "").startswith(("[🎙️ Voice]", "[Voice]")) else "text"
                    store.sync_from_dm_engagement_db_sync(target_user_id=int(user_id), force=True)
            except Exception:
                pass

        _mirrored_log_dm_message._elisha_forensic_mirrored = True  # type: ignore[attr-defined]
        _dme.log_dm_message = _mirrored_log_dm_message
    except Exception:
        pass


def install(app) -> None:
    """Install bidirectional DM capture (User + ELISHA) + Owner `/dmreport` studio into PTB Application."""
    _wrap_bot_outgoing_methods(getattr(app, "bot", None))
    _hook_dm_engagement_logger()

    obs_grp = _pick_free_group(app, preferred=-165, step=-1)
    srch_grp = _pick_free_group(app, preferred=-26, step=-1)
    cb_grp = _pick_free_group(app, preferred=42, step=1)

    # Passive observer for ALL private messages (runs early, never stops propagation)
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE, _observe_incoming_dm), group=obs_grp)
    # Search input handler when Owner clicked 🔍 Search
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT, on_dmrep_search_input), group=srch_grp)
    # Case-insensitive /dmreport / /DMREPORT command + callbacks
    app.add_handler(
        MessageHandler(filters.Regex(r"(?i)^/dmreport(?:@\w+)?(?:\s|$)"), dmreport_command),
        group=cb_grp,
    )
    app.add_handler(CallbackQueryHandler(on_dmrep_callback, pattern=r"^dmrep:"), group=cb_grp)

    with contextlib.suppress(Exception):
        asyncio.get_running_loop().create_task(asyncio.to_thread(store.backfill_from_legacy_sources_sync))

    print(
        f"✅ ELISHA DM Forensic Studio v114 (/dmreport) installed (obs={obs_grp}, srch={srch_grp}, cb={cb_grp})",
        flush=True,
    )
