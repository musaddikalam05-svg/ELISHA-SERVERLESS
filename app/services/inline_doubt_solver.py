# -*- coding: utf-8 -*-
"""ELISHA Inline Doubt Solver Pro (v108.0) — NEET · JEE Main · JEE Advanced.

Works in ANY Telegram group/chat (with or without Reply!) via the sender's own ID:
1) Type `@Elisha_m_bot <question>` (optionally while Replying to any message)
2) Tap English / Hinglish / Quick Answer -> sends `⏳ Solving.....` via sender's ID
3) `ChosenInlineResult` runs the 2-Pass Blind-Verified JEE/NEET/Adv Solver and
   replaces `⏳ Solving.....` in-place via `edit_message_text(inline_message_id=...)`!
4) Bonus DM Photo Bridge: reply `/inlinesolve` to any photo in Bot DM -> get a 1-tap
   button (`img:<code>`) to solve that photo via your own ID in ANY group!
5) Whisper-safe: ignores `@username` whisper inline queries cleanly.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import html
import json
import logging
import os
import re
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultArticle,
    InputTextMessageContent,
    Update,
)
from telegram.constants import ParseMode
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ChosenInlineResultHandler,
    CommandHandler,
    ContextTypes,
    InlineQueryHandler,
)

logger = logging.getLogger("elisha.inline_doubt_solver")

_ROOT = Path(__file__).resolve().parents[2]
_CFG_FILE = _ROOT / "data" / "inline_doubt_config.json"

_INLINE_CACHE: OrderedDict[str, dict[str, Any]] = OrderedDict()
_PHOTO_BRIDGE: OrderedDict[str, dict[str, Any]] = OrderedDict()
_USER_COOLDOWN: dict[int, float] = {}
_CACHE_MAX = 150
_PHOTO_TTL = 1800.0
_PUBLIC_COOLDOWN_SEC = 10.0

_WHISPER_RE = re.compile(r"(?:^|\s)@[A-Za-z0-9_]{4,}(?:\s|$)")


def _get_owner_ids(context: ContextTypes.DEFAULT_TYPE | None = None) -> set[int]:
    out = {int(os.getenv("OWNER_ID", "8949872235"))}
    try:
        from app.config.owners import get_owner_ids
        out.update(int(x) for x in get_owner_ids())
    except Exception:
        pass
    if context is not None:
        for v in context.application.bot_data.get("owner_ids", []):
            try:
                out.add(int(v))
            except Exception:
                pass
    return out


def _load_cfg() -> dict[str, Any]:
    default = {"enabled": True, "mode": "public", "solved_count": 0}
    try:
        if _CFG_FILE.is_file():
            raw = json.loads(_CFG_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                default.update(raw)
    except Exception:
        pass
    return default


def _save_cfg(cfg: dict[str, Any]) -> None:
    try:
        _CFG_FILE.parent.mkdir(parents=True, exist_ok=True)
        _CFG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except Exception:
        pass


def _is_allowed_user(user_id: int, context: ContextTypes.DEFAULT_TYPE | None = None) -> bool:
    cfg = _load_cfg()
    if not cfg.get("enabled", True):
        return False
    if int(user_id) in _get_owner_ids(context):
        return True
    return str(cfg.get("mode", "public")).lower() == "public"


def _put_cache(key: str, data: dict[str, Any]) -> None:
    _INLINE_CACHE[key] = data
    _INLINE_CACHE.move_to_end(key)
    while len(_INLINE_CACHE) > _CACHE_MAX:
        _INLINE_CACHE.popitem(last=False)


def _prune_photos() -> None:
    now = time.time()
    dead = [k for k, v in _PHOTO_BRIDGE.items() if now - float(v.get("ts", 0)) > _PHOTO_TTL]
    for k in dead:
        _PHOTO_BRIDGE.pop(k, None)


def _looks_like_whisper(query: str) -> bool:
    q = (query or "").strip()
    if not q:
        return False
    low = q.lower()
    if low.startswith(("solve ", "q ", "doubt ", "neet ", "jee ", "img:")):
        return False
    return bool(_WHISPER_RE.search(q))


def _strip_prefix(query: str) -> str:
    return re.sub(r"^(?:solve|doubt|q)\s*[:\-]?\s+", "", (query or "").strip(), flags=re.I).strip()


def _format_structured_to_tg_html(raw: str, *, lang: str = "english", compact: bool = False) -> str:
    from app.services.doubt_solver_v2_engine import latex_to_unicode

    cleaned = latex_to_unicode(raw or "")
    sections: list[dict[str, Any]] = []
    cur: dict[str, Any] = {
        "title": "",
        "given": "",
        "to_find": "",
        "concept": "",
        "steps": [],
        "high_yield": "",
        "box": "",
        "conclusion": "",
    }

    def _push() -> None:
        if any((cur["title"], cur["steps"], cur["box"], cur["conclusion"])):
            sections.append(dict(cur))

    for ln in cleaned.splitlines():
        s = ln.strip()
        if not s:
            continue
        if re.fullmatch(r"[-_=*—–]{3,}", s):
            _push()
            cur = {
                "title": "",
                "given": "",
                "to_find": "",
                "concept": "",
                "steps": [],
                "high_yield": "",
                "box": "",
                "conclusion": "",
            }
            continue
        m = re.match(
            r"^(TITLE|GIVEN|TO_FIND|CONCEPT|HIGH_YIELD|BOX_ANSWER|CONCLUSION|STEP\s*\d+)\s*:\s*(.*)$",
            s,
            flags=re.I,
        )
        if m:
            tag = m.group(1).upper().replace(" ", "")
            val = m.group(2).strip()
            if tag == "TITLE":
                cur["title"] = val
            elif tag == "GIVEN":
                cur["given"] = val
            elif tag == "TO_FIND":
                cur["to_find"] = val
            elif tag == "CONCEPT":
                cur["concept"] = val
            elif tag == "HIGH_YIELD":
                cur["high_yield"] = val
            elif tag == "BOX_ANSWER":
                cur["box"] = val
            elif tag == "CONCLUSION":
                cur["conclusion"] = val
            elif tag.startswith("STEP"):
                cur["steps"].append((tag.replace("STEP", "Step "), val))
        else:
            if cur["steps"]:
                lbl, prev = cur["steps"][-1]
                cur["steps"][-1] = (lbl, f"{prev} {s}".strip())
            elif cur["concept"]:
                cur["concept"] = f"{cur['concept']} {s}".strip()
            else:
                cur["steps"].append(("•", s))
    _push()

    if not sections:
        safe = html.escape(cleaned[:3600])
        return f"✦ <b>ELISHA · VERIFIED SOLUTION</b>\n\n<blockquote>{safe}</blockquote>"

    badge = "🇮🇳 Hinglish" if lang == "hinglish" else "⚡ Verified · NEET / JEE / Adv"
    blocks: list[str] = []
    for idx, sec in enumerate(sections, 1):
        lines: list[str] = []
        title = sec["title"] or (f"Question {idx}" if len(sections) > 1 else "Doubt Solution")
        lines.append(f"✦ <b>{html.escape(title)}</b>  <i>({badge})</i>")
        if sec["box"]:
            lines.append(f"\n✅ <b>Verified Answer:</b> <code>{html.escape(sec['box'])}</code>")
        if compact:
            if sec["concept"]:
                lines.append(f"\n<b>Concept:</b> {html.escape(sec['concept'])}")
            if sec["steps"]:
                last_steps = sec["steps"][:2]
                lines.append(
                    "<blockquote>"
                    + "\n".join(f"<b>{html.escape(k)}:</b> {html.escape(v)}" for k, v in last_steps)
                    + "</blockquote>"
                )
        else:
            meta = []
            if sec["given"]:
                meta.append(f"<b>Given:</b> {html.escape(sec['given'])}")
            if sec["to_find"]:
                meta.append(f"<b>To Find:</b> {html.escape(sec['to_find'])}")
            if sec["concept"]:
                meta.append(f"<b>Concept:</b> {html.escape(sec['concept'])}")
            if meta:
                lines.append("\n" + "\n".join(meta))
            if sec["steps"]:
                step_txt = "\n".join(f"<b>{html.escape(k)}:</b> {html.escape(v)}" for k, v in sec["steps"])
                lines.append(f"\n<blockquote>{step_txt}</blockquote>")
        if sec["high_yield"]:
            lines.append(f"\n🔥 <b>High-Yield Tip:</b> <i>{html.escape(sec['high_yield'])}</i>")
        if sec["conclusion"]:
            lines.append(f"∴ <b>{html.escape(sec['conclusion'])}</b>")
        blocks.append("\n".join(lines))

    out = "\n\n───────────────\n\n".join(blocks)
    if len(out) > 3950:
        out = out[:3900] + "\n<i>…(trimmed for Telegram limit)</i>"
    return out


def _result_keyboard(key: str, *, lang: str = "english") -> InlineKeyboardMarkup:
    alt_btn = (
        InlineKeyboardButton("🇬🇧 English", callback_data=f"dsinl:en:{key}")
        if lang == "hinglish"
        else InlineKeyboardButton("🇮🇳 Hinglish", callback_data=f"dsinl:hi:{key}")
    )
    return InlineKeyboardMarkup([
        [
            alt_btn,
            InlineKeyboardButton("⚡ Shortcut", callback_data=f"dsinl:tr:{key}"),
            InlineKeyboardButton("🔄 Re-Verify", callback_data=f"dsinl:rv:{key}"),
        ]
    ])


async def handle_inline_doubt_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    iq = update.inline_query
    if iq is None or iq.from_user is None:
        return
    raw_q = (iq.query or "").strip()

    if _looks_like_whisper(raw_q):
        return

    if not _is_allowed_user(iq.from_user.id, context):
        return

    bot_u = getattr(context.bot, "username", None) or "Elisha_m_bot"

    if len(raw_q) < 3:
        helper = [
            InlineQueryResultArticle(
                id="ds:help:0",
                title="⚡ ELISHA NEET · JEE · Advanced Inline Solver",
                description="Type your doubt after @" + bot_u + " (works with Reply in ANY group!)",
                input_message_content=InputTextMessageContent(
                    f"✦ <b>ELISHA Inline Doubt Solver (NEET · JEE · Adv)</b>\n"
                    f"Use in any group (with or without Reply):\n"
                    f"<code>@{html.escape(bot_u)} Find equivalent resistance of 2, 12, 4, 6, 2 ohm in parallel</code>\n"
                    f"<i>Photo doubt? Reply /inlinesolve to a photo in DM for a 1-tap inline code!</i>",
                    parse_mode=ParseMode.HTML,
                ),
            )
        ]
        await iq.answer(helper, cache_time=5, is_personal=True)
        raise ApplicationHandlerStop()

    clean_q = _strip_prefix(raw_q)
    is_img_code = bool(re.fullmatch(r"img:[a-z0-9]{4,12}", clean_q.lower()))
    preview = "📷 Cached Photo Doubt (" + clean_q + ")" if is_img_code else (clean_q[:72] + ("…" if len(clean_q) > 72 else ""))
    q_hash = hashlib.md5(f"{iq.from_user.id}:{clean_q}:{int(time.time() // 60)}".encode("utf-8")).hexdigest()[:10]

    solving_kb = InlineKeyboardMarkup([[InlineKeyboardButton("⏳ Solving JEE/NEET/Adv...", callback_data="dsinl:wait")]])
    solving_content = InputTextMessageContent("⏳ <b>Solving.....</b>", parse_mode=ParseMode.HTML)

    results = [
        InlineQueryResultArticle(
            id=f"ds:en:{q_hash}",
            title="⚡ Solve (Verified English · NEET / JEE / Adv)",
            description=preview,
            input_message_content=solving_content,
            reply_markup=solving_kb,
        ),
        InlineQueryResultArticle(
            id=f"ds:hi:{q_hash}",
            title="🇮🇳 Solve (Verified Hinglish · NEET / JEE / Adv)",
            description=preview,
            input_message_content=solving_content,
            reply_markup=solving_kb,
        ),
        InlineQueryResultArticle(
            id=f"ds:qk:{q_hash}",
            title="🚀 Quick Answer + Formula (NEET / JEE / Adv)",
            description=preview,
            input_message_content=solving_content,
            reply_markup=solving_kb,
        ),
    ]
    await iq.answer(results, cache_time=1, is_personal=True)
    raise ApplicationHandlerStop()


async def _solve_and_edit_inline(
    bot: Any,
    *,
    inline_message_id: str,
    sender_id: int,
    mode_tag: str,
    raw_query: str,
) -> None:
    from app.services.doubt_notebook_engine import ask_doubt_detailed_notebook

    clean_q = _strip_prefix(raw_query)
    lang = "hinglish" if mode_tag == "hi" else "english"
    compact = (mode_tag == "qk")

    image_url: str | None = None
    q_text = clean_q
    m_img = re.fullmatch(r"img:([a-z0-9]{4,12})", clean_q.lower())
    if m_img:
        _prune_photos()
        entry = _PHOTO_BRIDGE.get(m_img.group(1))
        if not entry:
            await bot.edit_message_text(
                inline_message_id=inline_message_id,
                text="⚠️ <b>Photo code expired.</b> Bot DM mein photo par dobara <code>/inlinesolve</code> reply karo.",
                parse_mode=ParseMode.HTML,
            )
            return
        image_url = entry.get("image_url")
        q_text = entry.get("caption") or ""

    try:
        answer, extracted_q = await asyncio.to_thread(
            ask_doubt_detailed_notebook,
            q_text,
            image_data_url=image_url,
            lang=lang,
        )
    except Exception as exc:
        logger.exception("Inline doubt solve failed: %s", exc)
        answer, extracted_q = None, ""

    if not answer:
        try:
            await bot.edit_message_text(
                inline_message_id=inline_message_id,
                text="⚠️ <b>AI thoda busy hai — 10 second baad dobara try karo.</b>",
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            pass
        return

    cache_key = hashlib.md5(f"{inline_message_id}:{time.time()}".encode("utf-8")).hexdigest()[:10]
    _put_cache(
        cache_key,
        {
            "sender_id": int(sender_id),
            "question_text": q_text,
            "extracted_q": extracted_q,
            "image_url": image_url,
            "english_answer": answer if lang == "english" else "",
            "hinglish_answer": answer if lang == "hinglish" else "",
            "compact": compact,
        },
    )

    cfg = _load_cfg()
    cfg["solved_count"] = int(cfg.get("solved_count", 0)) + 1
    _save_cfg(cfg)

    formatted = _format_structured_to_tg_html(answer, lang=lang, compact=compact)
    try:
        await bot.edit_message_text(
            inline_message_id=inline_message_id,
            text=formatted,
            parse_mode=ParseMode.HTML,
            reply_markup=_result_keyboard(cache_key, lang=lang),
            disable_web_page_preview=True,
        )
    except Exception as exc:
        logger.warning("Inline edit_message_text failed: %s", exc)


async def handle_inline_doubt_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chosen = update.chosen_inline_result
    if chosen is None or not chosen.result_id.startswith("ds:"):
        return
    if chosen.result_id.startswith("ds:help:"):
        raise ApplicationHandlerStop()

    imid = chosen.inline_message_id
    if not imid:
        logger.warning("ChosenInlineResult missing inline_message_id (check BotFather Inline Feedback = 100%)")
        raise ApplicationHandlerStop()

    uid = int(chosen.from_user.id)
    owners = _get_owner_ids(context)
    if uid not in owners:
        now = time.time()
        last = _USER_COOLDOWN.get(uid, 0.0)
        if now - last < _PUBLIC_COOLDOWN_SEC:
            wait_s = int(_PUBLIC_COOLDOWN_SEC - (now - last)) + 1
            try:
                await context.bot.edit_message_text(
                    inline_message_id=imid,
                    text=f"⏳ Cooldown active — {wait_s}s baad dobara solve karo.",
                )
            except Exception:
                pass
            raise ApplicationHandlerStop()
        _USER_COOLDOWN[uid] = now

    parts = chosen.result_id.split(":")
    mode_tag = parts[1] if len(parts) >= 2 else "en"
    context.application.create_task(
        _solve_and_edit_inline(
            context.bot,
            inline_message_id=imid,
            sender_id=uid,
            mode_tag=mode_tag,
            raw_query=chosen.query or "",
        ),
        update=update,
        name=f"inline-doubt-{uid}",
    )
    raise ApplicationHandlerStop()


async def handle_inline_doubt_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if q is None or not (q.data or "").startswith("dsinl:"):
        return
    parts = q.data.split(":")
    action = parts[1] if len(parts) >= 2 else ""

    if action == "wait":
        await q.answer("⏳ 2-Pass JEE/NEET/Adv verification chal rahi hai...", show_alert=False)
        raise ApplicationHandlerStop()

    key = parts[2] if len(parts) >= 3 else ""
    entry = _INLINE_CACHE.get(key)
    imid = q.inline_message_id
    if not entry or not imid:
        await q.answer("Session expire ho gaya — dobara @Elisha_m_bot se solve karo.", show_alert=True)
        raise ApplicationHandlerStop()

    uid = int(q.from_user.id)
    if uid != int(entry["sender_id"]) and uid not in _get_owner_ids(context):
        await q.answer("Sirf sender ya owner is solution ko switch kar sakta hai.", show_alert=True)
        raise ApplicationHandlerStop()

    from app.services.doubt_notebook_engine import ask_doubt_detailed_notebook
    from app.services.doubt_solver_v2_engine import ask_doubt_model_v2, safe_telegram_html

    if action in ("hi", "en"):
        target_lang = "hinglish" if action == "hi" else "english"
        await q.answer(f"⏳ {'Hinglish' if target_lang == 'hinglish' else 'English'} mein switch ho raha hai...")
        cached_ans = entry.get(f"{target_lang}_answer") or ""
        if not cached_ans:
            cached_ans, _ = await asyncio.to_thread(
                ask_doubt_detailed_notebook,
                entry["question_text"],
                image_data_url=entry["image_url"],
                lang=target_lang,
                pre_extracted_text=entry["extracted_q"],
                reference_english=entry.get("english_answer", "") if target_lang == "hinglish" else "",
            )
            if cached_ans:
                entry[f"{target_lang}_answer"] = cached_ans
        if not cached_ans:
            await q.answer("AI busy hai, 5s baad try karo.", show_alert=True)
            raise ApplicationHandlerStop()
        formatted = _format_structured_to_tg_html(cached_ans, lang=target_lang, compact=False)
        await context.bot.edit_message_text(
            inline_message_id=imid,
            text=formatted,
            parse_mode=ParseMode.HTML,
            reply_markup=_result_keyboard(key, lang=target_lang),
            disable_web_page_preview=True,
        )
        raise ApplicationHandlerStop()

    if action == "tr":
        await q.answer("⚡ NEET/JEE/Adv shortcut & trap load ho raha hai...")
        base_q = f"Question: {entry['question_text'] or entry['extracted_q']}\nVerified Solution: {entry.get('english_answer') or entry.get('hinglish_answer')}"
        trick = await asyncio.to_thread(ask_doubt_model_v2, base_q, mode="trick")
        if not trick:
            await q.answer("Shortcut generate nahi hua, dobara try karo.", show_alert=True)
            raise ApplicationHandlerStop()
        txt = f"⚡ <b>ELISHA · EXAM SHORTCUT & TRAP</b>\n\n<blockquote>{safe_telegram_html(trick[:3500])}</blockquote>"
        await context.bot.edit_message_text(
            inline_message_id=imid,
            text=txt,
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🇬🇧 Full English", callback_data=f"dsinl:en:{key}"),
                InlineKeyboardButton("🇮🇳 Full Hinglish", callback_data=f"dsinl:hi:{key}"),
            ]]),
            disable_web_page_preview=True,
        )
        raise ApplicationHandlerStop()

    if action == "rv":
        await q.answer("🔄 Independent re-verification chal rahi hai...")
        fresh, _ = await asyncio.to_thread(
            ask_doubt_detailed_notebook,
            entry["question_text"],
            image_data_url=entry["image_url"],
            lang="english",
            pre_extracted_text=entry["extracted_q"],
        )
        if not fresh:
            await q.answer("Re-verify fail hua, thodi der baad try karo.", show_alert=True)
            raise ApplicationHandlerStop()
        entry["english_answer"] = fresh
        entry["hinglish_answer"] = ""
        formatted = _format_structured_to_tg_html(fresh, lang="english", compact=False)
        await context.bot.edit_message_text(
            inline_message_id=imid,
            text=formatted,
            parse_mode=ParseMode.HTML,
            reply_markup=_result_keyboard(key, lang="english"),
            disable_web_page_preview=True,
        )
        raise ApplicationHandlerStop()


async def cmd_inlinesolve(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """DM Photo -> Inline Bridge: reply `/inlinesolve` to a photo in DM to solve it in ANY group via your ID!"""
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat or chat.type != "private":
        return
    if not _is_allowed_user(user.id, context):
        await msg.reply_text("⛔ Inline Doubt Solver abhi Owner-Only mode mein hai.")
        raise ApplicationHandlerStop()

    target = msg.reply_to_message if (msg.reply_to_message and (msg.reply_to_message.photo or msg.reply_to_message.document)) else msg
    file_id = None
    mime = "image/jpeg"
    if target.photo:
        file_id = target.photo[-1].file_id
    elif target.document and str(target.document.mime_type or "").startswith("image/"):
        file_id = target.document.file_id
        mime = str(target.document.mime_type)

    if not file_id:
        await msg.reply_text(
            "📷 <b>Photo Doubt Inline Bridge</b>\n"
            "Kisi bhi question photo ko yahan DM mein bhej kar us par <code>/inlinesolve</code> reply karo — "
            "main 1-tap button dunga jisse aap kisi bhi group mein apni ID + Reply ke saath solve bhej sakte ho!",
            parse_mode=ParseMode.HTML,
        )
        raise ApplicationHandlerStop()

    tg_file = await context.bot.get_file(file_id)
    raw_bytes = bytes(await tg_file.download_as_bytearray())
    data_url = f"data:{mime};base64,{base64.b64encode(raw_bytes).decode('ascii')}"
    cap = " ".join(context.args).strip() if context.args else (target.caption or "").strip()

    _prune_photos()
    code = hashlib.md5(f"{user.id}:{file_id}:{time.time()}".encode("utf-8")).hexdigest()[:6]
    _PHOTO_BRIDGE[code] = {"image_url": data_url, "caption": cap, "user_id": int(user.id), "ts": time.time()}
    while len(_PHOTO_BRIDGE) > 40:
        _PHOTO_BRIDGE.popitem(last=False)

    bot_u = getattr(context.bot, "username", None) or "Elisha_m_bot"
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("📤 Solve in Any Group (via Your ID)", switch_inline_query=f"img:{code}"),
    ]])
    await msg.reply_text(
        f"✅ <b>Photo Ready for Inline Solve!</b>\n"
        f"Code: <code>img:{code}</code> (30 min valid)\n"
        "Neeche button tap karo → apna group choose karo (ya kisi message par Reply karke "
        f"<code>@{html.escape(bot_u)} img:{code}</code> type karo)!",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )
    raise ApplicationHandlerStop()


async def cmd_inlinedoubt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Owner control: /inlinedoubt [on|off|owner|public]"""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or int(user.id) not in _get_owner_ids(context):
        return
    cfg = _load_cfg()
    arg = (context.args[0].strip().lower() if context.args else "")
    if arg == "on":
        cfg["enabled"] = True
        _save_cfg(cfg)
    elif arg == "off":
        cfg["enabled"] = False
        _save_cfg(cfg)
    elif arg in ("owner", "private"):
        cfg["mode"] = "owner"
        _save_cfg(cfg)
    elif arg in ("public", "all"):
        cfg["mode"] = "public"
        _save_cfg(cfg)

    bot_u = getattr(context.bot, "username", None) or "Elisha_m_bot"
    await msg.reply_text(
        "✦ <b>ELISHA INLINE DOUBT SOLVER (v108.0)</b>\n\n"
        "<blockquote>"
        f"<b>Status:</b> <code>{'ON' if cfg.get('enabled', True) else 'OFF'}</code>\n"
        f"<b>Access Mode:</b> <code>{html.escape(str(cfg.get('mode', 'public')).upper())}</code>\n"
        f"<b>Exam Engine:</b> <code>NEET · JEE Main · JEE Adv (2-Pass Blind Audit)</code>\n"
        f"<b>Inline Solved:</b> <code>{int(cfg.get('solved_count', 0)):,}</code>"
        "</blockquote>\n"
        f"<b>Usage:</b> <code>@{html.escape(bot_u)} &lt;doubt&gt;</code> (kisi bhi group mein + Reply support)\n"
        "<b>Controls:</b> <code>/inlinedoubt on|off|owner|public</code>\n"
        "<b>Photo Bridge:</b> DM photo par <code>/inlinesolve</code> reply karo",
        parse_mode=ParseMode.HTML,
    )
    raise ApplicationHandlerStop()


def register_inline_doubt_solver(application: Any) -> None:
    application.add_handler(InlineQueryHandler(handle_inline_doubt_query), group=-180)
    application.add_handler(ChosenInlineResultHandler(handle_inline_doubt_chosen), group=-180)
    application.add_handler(CallbackQueryHandler(handle_inline_doubt_callback, pattern=r"^dsinl:"), group=-180)
    application.add_handler(CommandHandler(["inlinedoubt", "dsinline"], cmd_inlinedoubt), group=-996)
    application.add_handler(CommandHandler("inlinesolve", cmd_inlinesolve), group=-995)
    print("✅ ELISHA Inline Doubt Solver Pro v108.0 registered (@inline, /inlinedoubt, /inlinesolve)", flush=True)
