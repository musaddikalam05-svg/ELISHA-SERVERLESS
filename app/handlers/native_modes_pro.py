# -*- coding: utf-8 -*-
"""app/handlers/native_modes_pro.py — ELISHA BotFather Native Modes & Threaded AI Pro (v64).

Complete implementation for ALL Telegram BotFather Threads & Mode Settings:
1. Threaded Mode + Sidebar Mode (`createForumTopic` in private DM + `/threads` + `/newthread` + thread-aware AI)
2. Live Streaming Responses (`sendMessageDraft` native Bot API HTTP + smooth progressive `editMessageText` fallback)
3. Inline Mode (`InlineQueryHandler` + `ChosenInlineResultHandler` for `@Elisha_m_bot` AI, MCQs, Planner, Series, Whispers)
4. Inline-Style Callbacks (`inline_message_id` universal callback editor for inaccessible/inline messages)
5. Guest Chat Mode (mentions of `@Elisha_m_bot` in external/uninvited chats with anti-spam rate limits)
6. Guard Mode (Mini App Join Gate `/guard` + `ChatJoinRequestHandler` + `/guardmode` admin panel)
7. Bot Management Mode (`/mybots` + `managed_bot` creation listener + `getManagedBotToken` / `replaceManagedBotToken`)
8. Secretary Mode Pro (`/secretary` + Business Connection tracker + Deleted Business Message forensic alerts + Away Mode)
9. Bot-to-Bot Anti-Loop & Rate-Limit Firewall (`/bot2bot` circuit breaker + whitelist)
10. Unified `/modes` Master Control Hub
"""
from __future__ import annotations

import asyncio
import contextlib
import html
import json
import logging
import os
import random
import re
import time
import urllib.error
import urllib.request
import uuid
from typing import Any

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultArticle,
    InputTextMessageContent,
    Update,
    WebAppInfo,
)
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest, Forbidden, TelegramError
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ChatJoinRequestHandler,
    ChosenInlineResultHandler,
    CommandHandler,
    ContextTypes,
    InlineQueryHandler,
    MessageHandler,
    TypeHandler,
    filters,
)

from app.services import native_modes_store as store

logger = logging.getLogger("elisha.native_modes_pro")
HTML = ParseMode.HTML

_BOT_USERNAME_CACHE: str = (os.getenv("BOT_USERNAME") or "Elisha_m_bot").strip().lstrip("@")
_GUEST_USER_COOLDOWN: dict[int, float] = {}
_GUEST_CHAT_COOLDOWN: dict[int, float] = {}
_SEEN_JOIN_REQS: dict[tuple[int, int], float] = {}
_OWNER_WIZ_INPUT: dict[int, dict[str, Any]] = {}


def _get_owner_ids() -> set[int]:
    try:
        from app.config.owners import get_owner_ids
        return {int(x) for x in get_owner_ids()}
    except Exception:
        return {int(os.getenv("OWNER_ID", "8949872235"))}


def _is_owner(uid: int | None) -> bool:
    return bool(uid and int(uid) in _get_owner_ids())


def _get_miniapp_base_url() -> str:
    g_url = (os.getenv("GUARD_MINIAPP_URL") or "").strip()
    if g_url:
        return (g_url if g_url.startswith("http") else f"https://{g_url}").rstrip("/")

    has_cf_tunnel = bool((os.getenv("CF_TUNNEL_CREDS_JSON") or "").strip())
    render_url = (os.getenv("RENDER_EXTERNAL_URL") or "").strip()
    if not has_cf_tunnel and render_url.startswith("http"):
        return render_url.rstrip("/")

    for k in ("MINIAPP_URL", "RENDER_EXTERNAL_URL", "CF_TUNNEL_HOSTNAME"):
        v = (os.getenv(k) or "").strip()
        if v:
            if not v.startswith("http"):
                v = f"https://{v}"
            return v.rstrip("/")
    try:
        from pathlib import Path
        url_file = Path(__file__).resolve().parents[2] / "data" / "miniapp_public_url.txt"
        if url_file.is_file():
            saved = url_file.read_text(encoding="utf-8", errors="ignore").strip()
            if saved.startswith("https://"):
                return saved.rstrip("/")
    except Exception:
        pass
    return "https://app.elishaacademy.dpdns.org"


async def _ensure_bot_username(bot: Any) -> str:
    global _BOT_USERNAME_CACHE
    if getattr(bot, "username", None):
        _BOT_USERNAME_CACHE = str(bot.username).lstrip("@")
        return _BOT_USERNAME_CACHE
    try:
        me = await bot.get_me()
        if me and getattr(me, "username", None):
            _BOT_USERNAME_CACHE = str(me.username).lstrip("@")
    except Exception:
        pass
    return _BOT_USERNAME_CACHE


# ==============================================================================
# UNIVERSAL INLINE-STYLE CALLBACK HELPER (HANDLES `inline_message_id` + `message`!)
# ==============================================================================
async def safe_edit_callback(
    query: Any,
    bot: Any,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    parse_mode: str = HTML,
) -> None:
    """Works seamlessly whether the button was clicked on a normal chat message OR an inline message (`inline_message_id`)!"""
    try:
        if getattr(query, "inline_message_id", None):
            await bot.edit_message_text(
                inline_message_id=query.inline_message_id,
                text=text,
                parse_mode=parse_mode,
                reply_markup=reply_markup,
                disable_web_page_preview=True,
            )
            return
        if getattr(query, "message", None):
            await query.edit_message_text(
                text=text,
                parse_mode=parse_mode,
                reply_markup=reply_markup,
                disable_web_page_preview=True,
            )
    except BadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            logger.debug("safe_edit_callback note: %s", exc)
    except Exception as exc:
        logger.debug("safe_edit_callback error: %s", exc)


# ==============================================================================
# 1. THREADED MODE + SIDEBAR MODE + LIVE STREAMING RESPONSE (`sendMessageDraft`)
# ==============================================================================
async def _send_message_draft_http(
    bot_token: str,
    chat_id: int,
    draft_id: int,
    text: str,
    thread_id: int | None = None,
) -> bool:
    """Call Telegram Bot API `sendMessageDraft` (Threaded Mode native live draft streaming)."""
    if not bot_token or not text:
        return False
    payload: dict[str, Any] = {
        "chat_id": int(chat_id),
        "draft_id": int(draft_id),
        "text": str(text)[:4096],
    }
    if thread_id is not None and int(thread_id) > 1:
        payload["message_thread_id"] = int(thread_id)

    def _post() -> bool:
        url = f"https://api.telegram.org/bot{bot_token}/sendMessageDraft"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=4.5) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                return bool(data.get("ok"))
        except Exception:
            return False

    return await asyncio.to_thread(_post)


async def send_live_streamed_reply(
    bot: Any,
    chat_id: int,
    full_text: str,
    *,
    thread_id: int | None = None,
    reply_to_message_id: int | None = None,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> Any:
    """Stream response progressively as it's generated:
    1) Uses native `sendMessageDraft` in Threaded Mode if supported by Telegram servers,
    2) Smooth progressive `editMessageText` streaming with live `▍` cursor otherwise,
    3) Sends final clean message.
    """
    clean_final = str(full_text or "").strip()
    if not clean_final:
        return None

    send_kw: dict[str, Any] = {
        "chat_id": int(chat_id),
        "text": clean_final[:4096],
        "disable_web_page_preview": True,
    }
    if thread_id is not None and int(thread_id) > 1:
        send_kw["message_thread_id"] = int(thread_id)
    if reply_to_message_id is not None:
        send_kw["reply_to_message_id"] = int(reply_to_message_id)
    if reply_markup is not None:
        send_kw["reply_markup"] = reply_markup

    # If very short or streaming disabled, send immediately
    if len(clean_final) < 75 or not store.get_mode_bool("threaded_streaming"):
        return await bot.send_message(**send_kw)

    words = clean_final.split(" ")
    step = max(6, len(words) // 4)
    chunks = [" ".join(words[:i]) for i in range(step, len(words), step)]

    bot_token = str(getattr(bot, "token", "") or os.getenv("BOT_TOKEN") or "")
    draft_id = random.randint(100_000, 999_999_999)

    # Attempt native sendMessageDraft first when in threaded mode
    if thread_id is not None and int(thread_id) > 1 and bot_token and chunks:
        draft_ok = await _send_message_draft_http(bot_token, chat_id, draft_id, chunks[0] + " ▍", thread_id=thread_id)
        if draft_ok:
            for ch in chunks[1:]:
                await asyncio.sleep(0.32)
                await _send_message_draft_http(bot_token, chat_id, draft_id, ch + " ▍", thread_id=thread_id)
            await asyncio.sleep(0.18)
            return await bot.send_message(**send_kw)

    # Progressive smooth message stream fallback (works in ALL private chats & threads!)
    first_chunk = (chunks[0] + " ▍") if chunks else (clean_final[:60] + " ▍")
    init_kw = dict(send_kw)
    init_kw["text"] = first_chunk
    init_kw.pop("reply_markup", None)

    try:
        sent_msg = await bot.send_message(**init_kw)
    except Exception:
        return await bot.send_message(**send_kw)

    for ch in chunks[1:]:
        await asyncio.sleep(0.45)
        with contextlib.suppress(Exception):
            await bot.edit_message_text(
                chat_id=int(chat_id),
                message_id=sent_msg.message_id,
                text=ch + " ▍",
                disable_web_page_preview=True,
            )

    await asyncio.sleep(0.2)
    with contextlib.suppress(Exception):
        await bot.edit_message_text(
            chat_id=int(chat_id),
            message_id=sent_msg.message_id,
            text=clean_final[:4096],
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
    return sent_msg


_DEFAULT_SIDEBAR_THREADS: list[tuple[str, str]] = [
    ("ai_study", "🧠 AI Study & Doubts"),
    ("daily_quiz", "📝 Daily Quiz Arena"),
    ("tracker_360", "🎯 Tracker 360 & Planner"),
    ("daily_series", "🎬 Daily Series & Updates"),
]


async def provision_sidebar_threads_for_user(bot: Any, user_id: int) -> list[dict[str, Any]]:
    """Create organized private threads in Sidebar Mode (works even when 'Disallow users to create new threads' is ON!)."""
    existing = await asyncio.to_thread(store.list_user_private_threads, int(user_id))
    by_key = {t["thread_key"]: t for t in existing}

    for tkey, title in _DEFAULT_SIDEBAR_THREADS:
        if tkey in by_key:
            continue
        try:
            if hasattr(bot, "create_forum_topic"):
                topic = await bot.create_forum_topic(chat_id=int(user_id), name=title)
                tid = int(getattr(topic, "message_thread_id", 0) or 0)
                if tid > 0:
                    await asyncio.to_thread(store.upsert_private_thread, int(user_id), tid, thread_key=tkey, title=title)
                    with contextlib.suppress(Exception):
                        await bot.send_message(
                            chat_id=int(user_id),
                            message_thread_id=tid,
                            text=f"✨ <b>{html.escape(title)}</b> thread ready!\nYahan directly apna message ya question bhejo — Elisha live stream reply degi.",
                            parse_mode=HTML,
                        )
        except Exception as exc:
            logger.debug("create_forum_topic in private DM skipped for %s (%s): %s", user_id, tkey, exc)
            break

    return await asyncio.to_thread(store.list_user_private_threads, int(user_id))


async def threads_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or chat.type != "private":
        return

    threads = await provision_sidebar_threads_for_user(context.bot, int(user.id))
    stream_on = store.get_mode_bool("threaded_streaming")
    lines = [
        "🧵 <b>ELISHA THREADED &amp; SIDEBAR MODE</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Live Streaming Responses:</b> {'🟢 ON (Draft + Live Stream)' if stream_on else '🔴 OFF'}",
        f"• <b>Active Sidebar Threads:</b> <code>{len(threads)}</code>",
        "",
    ]
    if threads:
        for t in threads[:10]:
            lines.append(f"• <b>{html.escape(t['title'] or t['thread_key'])}</b> (ID <code>{t['thread_id']}</code> · {t['msg_count']} msgs)")
    else:
        lines.append("<i>Telegram Sidebar threads will auto-sync as soon as you open a thread or tap below!</i>")

    lines.append("\n💡 <i>Tip:</i> <code>/newthread Physics Doubts</code> likh kar naya custom thread bana sakte ho.")
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("➕ Sync Sidebar Threads", callback_data="nmthr:sync"),
            InlineKeyboardButton(f"⚡ Stream: {'ON' if stream_on else 'OFF'}", callback_data="nmthr:stream"),
        ],
    ])
    await msg.reply_text("\n".join(lines), parse_mode=HTML, reply_markup=kb)


async def newthread_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or chat.type != "private":
        return

    title = " ".join(context.args or []).strip()[:60]
    if not title:
        await msg.reply_text("✏️ Usage: <code>/newthread Organic Chemistry Doubts</code>", parse_mode=HTML)
        return

    try:
        topic = await context.bot.create_forum_topic(chat_id=int(user.id), name=title)
        tid = int(getattr(topic, "message_thread_id", 0) or 0)
        if tid > 0:
            await asyncio.to_thread(store.upsert_private_thread, int(user.id), tid, thread_key="custom", title=title)
            await context.bot.send_message(
                chat_id=int(user.id),
                message_thread_id=tid,
                text=f"🧵 <b>{html.escape(title)}</b> created!\nAsk anything inside this thread.",
                parse_mode=HTML,
            )
            await msg.reply_text(f"✅ Created private thread: <b>{html.escape(title)}</b>", parse_mode=HTML)
            return
    except Exception as exc:
        await msg.reply_text(
            f"ℹ️ Telegram Sidebar thread creation returned: <code>{html.escape(str(exc)[:140])}</code>\n"
            "<i>Make sure Threaded Mode is active in your Telegram client!</i>",
            parse_mode=HTML,
        )


async def on_threaded_private_dm_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles private DM messages sent inside a Thread (`message_thread_id`) with thread-aware context & live streaming!"""
    # ELISHA_BIZ_DM_ISOLATION_V88_1: Never intercept Owner's Telegram Business personal DMs
    if getattr(update, "business_message", None) is not None or getattr(update, "edited_business_message", None) is not None:
        return
    if getattr(getattr(update, "effective_message", None), "business_connection_id", None):
        return
    chat = update.effective_chat
    user = update.effective_user
    msg = update.effective_message
    if not chat or chat.type != "private" or not user or user.is_bot or not msg or not msg.text:
        return
    if msg.text.startswith("/"):
        return

    tid = getattr(msg, "message_thread_id", None)
    if tid is None or int(tid) <= 1:
        return  # Normal main DM -> let standard DM handler process

    uid = int(user.id)
    tid_int = int(tid)
    user_text = msg.text.strip()
    if not user_text:
        return

    # Record private thread activity
    t_topic_name = ""
    if getattr(msg, "reply_to_message", None) and getattr(msg.reply_to_message, "forum_topic_created", None):
        t_topic_name = str(msg.reply_to_message.forum_topic_created.name or "")
    await asyncio.to_thread(store.upsert_private_thread, uid, tid_int, title=t_topic_name, inc_msg=1)
    t_info = await asyncio.to_thread(store.get_private_thread_info, uid, tid_int)
    t_label = (t_info or {}).get("title") or "Private Thread"

    with contextlib.suppress(Exception):
        await context.bot.send_chat_action(chat_id=chat.id, action=ChatAction.TYPING, message_thread_id=tid_int)

    try:
        from app.features import dm_engagement as dme
        dme.record_dm_user_activity(user, preview=f"[{t_label}] {user_text}", is_message=True)
        dme.log_dm_message(uid, "user", f"[{t_label}] {user_text}")
        history = dme.get_recent_dm_history(uid, limit=8)
        sys_prompt = dme.DM_GROUPAI_SYSTEM_PROMPT + f"\n\nActive Private Sidebar Thread: '{t_label}'. Keep reply crisp, warm, and focused on this thread."
        raw_ans = await asyncio.to_thread(dme._call_ask_ai_sync, user_text, history, sys_prompt)
        answer = dme._clean_no_devanagari(raw_ans or "")
    except Exception:
        from app.services.ai_provider_router import ask_ai
        answer = await asyncio.to_thread(ask_ai, user_text)

    if not answer:
        return

    await send_live_streamed_reply(
        context.bot,
        int(chat.id),
        answer,
        thread_id=tid_int,
    )
    with contextlib.suppress(Exception):
        from app.features import dm_engagement as dme
        dme.increment_user_ai_reply(uid)
        dme.log_dm_message(uid, "assistant", answer)

    raise ApplicationHandlerStop


# ==============================================================================
# 2. INLINE MODE (`@Elisha_m_bot <query>`) + `inline_message_id` CALLBACKS
# ==============================================================================
def _build_inline_mcq_card(mcq: dict[str, Any], chosen_opt: str = "") -> tuple[str, InlineKeyboardMarkup]:
    qid = int(mcq["id"])
    subj = html.escape(str(mcq.get("subject") or "NEET"))
    chap = html.escape(str(mcq.get("chapter") or "Practice"))
    qtxt = html.escape(str(mcq.get("question_text") or ""))
    oa = html.escape(str(mcq.get("option_a") or ""))
    ob = html.escape(str(mcq.get("option_b") or ""))
    oc = html.escape(str(mcq.get("option_c") or ""))
    od = html.escape(str(mcq.get("option_d") or ""))
    corr = str(mcq.get("correct_option") or "A").strip().upper()[:1]

    lines = [
        f"🎯 <b>ELISHA INLINE MCQ</b> · <i>{subj} ({chap})</i>",
        "━━━━━━━━━━━━━━━━━━",
        f"<b>Q:</b> {qtxt}\n",
        f"<b>(A)</b> {oa}",
        f"<b>(B)</b> {ob}",
        f"<b>(C)</b> {oc}",
        f"<b>(D)</b> {od}",
    ]

    if chosen_opt:
        is_ok = (chosen_opt == corr)
        verdict = f"✅ <b>Correct! Option ({corr})</b>" if is_ok else f"❌ <b>Selected ({chosen_opt}) · Correct: ({corr})</b>"
        exp = html.escape(str(mcq.get("explanation") or "")[:450])
        lines.extend(["", verdict])
        if exp:
            lines.append(f"<blockquote expandable>{exp}</blockquote>")
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🎲 Next Random MCQ", callback_data=f"nminl:nextmcq:{qid}")]
        ])
    else:
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("A", callback_data=f"nminl:mcq:{qid}:A"),
                InlineKeyboardButton("B", callback_data=f"nminl:mcq:{qid}:B"),
                InlineKeyboardButton("C", callback_data=f"nminl:mcq:{qid}:C"),
                InlineKeyboardButton("D", callback_data=f"nminl:mcq:{qid}:D"),
            ]
        ])
    return "\n".join(lines), kb


async def on_inline_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    iq = update.inline_query
    if not iq or not store.get_mode_bool("inline_mode"):
        return
    # ELISHA_INLINE_PRO_V77: Unified Whisper (Burn/Anon/Secret) + Chat/Name History + Existing AI/MCQ/Planner/Series
    try:
        from app.services.inline_whisper_history_pro import handle_unified_inline_query
        await handle_unified_inline_query(
            update,
            context,
            ensure_bot_un_fn=_ensure_bot_username,
            build_mcq_card_fn=_build_inline_mcq_card,
        )
        return
    except Exception as _iq77_exc:
        logger.warning('Unified inline v77 fallback: %s', _iq77_exc)

    user = iq.from_user
    q_raw = (iq.query or "").strip()
    q_low = q_raw.lower()
    bot_un = await _ensure_bot_username(context.bot)
    results: list[InlineQueryResultArticle] = []

    # 1. Secret Whisper Inline (`@Elisha_m_bot whisper @username secret text`)
    m_wh = re.match(r"^whisper\s+@?([A-Za-z0-9_]{3,32})\s+(.+)$", q_raw, re.I | re.S)
    if m_wh:
        target_un = m_wh.group(1).lstrip("@")
        secret_msg = m_wh.group(2).strip()
        wid = await asyncio.to_thread(
            store.create_inline_whisper,
            int(user.id),
            user.first_name or "User",
            target_un,
            secret_msg,
        )
        wh_txt = (
            f"🤫 <b>Secret Whisper for @{html.escape(target_un)}</b>\n"
            f"<i>Sent via @{html.escape(bot_un)} Inline Mode · Only @{html.escape(target_un)} can open it!</i>"
        )
        wh_kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔒 Peek Secret Whisper", callback_data=f"nminl:wh:{wid}")]
        ])
        results.append(
            InlineQueryResultArticle(
                id=f"wh_{wid}",
                title=f"🤫 Send Secret Whisper to @{target_un}",
                description="Tap to send private inline whisper card into this chat",
                input_message_content=InputTextMessageContent(wh_txt, parse_mode=HTML),
                reply_markup=wh_kb,
            )
        )

    # 2. Ask Elisha AI Inline (`@Elisha_m_bot ask <question>` or any non-quiz query >= 3 chars)
    if q_raw and not q_low.startswith(("quiz", "mcq", "test", "series", "whisper")):
        ask_q = re.sub(r"^ask\s+", "", q_raw, flags=re.I).strip()
        if len(ask_q) >= 3:
            tok_id = uuid.uuid4().hex[:8]
            ai_placeholder = (
                f"🧠 <b>Question:</b> {html.escape(ask_q[:280])}\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "⏳ <i>Tap button below to generate instant Elisha AI answer!</i>"
            )
            # Store query in bot_data for 1-tap inline_message_id resolution
            context.bot_data.setdefault("_nminl_asks", {})[tok_id] = ask_q[:500]
            results.append(
                InlineQueryResultArticle(
                    id=f"ask_{tok_id}",
                    title=f"⚡ Ask Elisha AI: {ask_q[:48]}",
                    description="Send interactive AI answer card into this chat",
                    input_message_content=InputTextMessageContent(ai_placeholder, parse_mode=HTML),
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("⚡ Generate Answer Now", callback_data=f"nminl:ask:{tok_id}")]
                    ]),
                )
            )

    # 3. Upcoming Test Planner Card
    if not q_raw or any(k in q_low for k in ("test", "syllabus", "yakeen", "planner")):
        try:
            from app.handlers import yakeen as _yk
            y_msg, y_dt = _yk.get_upcoming_yakeen_message()
            if y_msg:
                results.append(
                    InlineQueryResultArticle(
                        id="yakeen_next",
                        title="📅 Upcoming Yakeen 2.0 Test & Syllabus",
                        description=f"Next scheduled test ({y_dt})",
                        input_message_content=InputTextMessageContent(y_msg[:3800], parse_mode=HTML),
                    )
                )
        except Exception:
            pass

    # 4. Today's Daily Series Episode
    if not q_raw or any(k in q_low for k in ("series", "udaan", "khamosh", "episode", "motivation")):
        try:
            from app.services import daily_vichaar_library as _dvl
            ep, _ = _dvl.build_hybrid_book_vichaar_sync(slot="subah", ask_ai_fn=None)
            ep_html = _dvl.render_vichaar_card_html(json.dumps(ep), slot="subah")
            results.append(
                InlineQueryResultArticle(
                    id=f"series_{ep.get('day_num', 1)}",
                    title=f"🎬 Today's Series · {ep.get('series_name')} (Day {ep.get('day_num')}/{ep.get('total_days')})",
                    description=ep.get("title", "Daily Episode"),
                    input_message_content=InputTextMessageContent(ep_html[:3800], parse_mode=HTML),
                )
            )
        except Exception:
            pass

    # 5. Verified NEET/JEE Interactive MCQs from question_bank
    topic_q = re.sub(r"^(?:quiz|mcq)\s*", "", q_raw, flags=re.I).strip() if q_low.startswith(("quiz", "mcq")) else (q_raw if len(q_raw) >= 3 else "")
    mcqs = await asyncio.to_thread(store.search_inline_mcqs, topic_q, 6)
    for m in mcqs:
        card_html, card_kb = _build_inline_mcq_card(m, chosen_opt="")
        results.append(
            InlineQueryResultArticle(
                id=f"mcq_{m['id']}",
                title=f"🎯 [{m.get('subject', 'NEET')}] {str(m.get('question_text') or '')[:55]}",
                description=f"Chapter: {m.get('chapter', 'Practice')} · Interactive 4-option MCQ",
                input_message_content=InputTextMessageContent(card_html, parse_mode=HTML),
                reply_markup=card_kb,
            )
        )

    await iq.answer(results[:15], cache_time=5, is_personal=True)


async def on_inline_mode_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles ALL `nminl:` callbacks — works on BOTH `inline_message_id` (inaccessible/inline) and normal messages!"""
    q = update.callback_query
    user = update.effective_user
    if not q or not user:
        return

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    # ELISHA_INLINE_CB_V77: Pro Burn/Anon Whisper + Interactive Name & Chat History callbacks
    if act in ("wh", "nh", "ch"):
        try:
            from app.services.inline_whisper_history_pro import handle_pro_inline_callback
            if await handle_pro_inline_callback(update, context, safe_edit_fn=safe_edit_callback):
                return
        except Exception as _icb77_exc:
            logger.warning('Inline pro cb v77 note: %s', _icb77_exc)

    if act == "mcq" and len(parts) >= 4:
        qid = int(parts[2])
        opt = parts[3].upper()
        mcq = await asyncio.to_thread(store.get_inline_mcq_by_id, qid)
        if not mcq:
            await q.answer("Question expired.", show_alert=True)
            return
        corr = str(mcq.get("correct_option") or "A").strip().upper()[:1]
        await q.answer("✅ Sahi jawab!" if opt == corr else f"❌ Galat! Sahi answer ({corr}) hai.", show_alert=True)
        txt, kb = _build_inline_mcq_card(mcq, chosen_opt=opt)
        await safe_edit_callback(q, context.bot, txt, reply_markup=kb)
        return

    if act == "nextmcq":
        mcqs = await asyncio.to_thread(store.search_inline_mcqs, "", 1)
        if not mcqs:
            await q.answer("No more questions right now.")
            return
        await q.answer("🎲 Loaded new MCQ!")
        txt, kb = _build_inline_mcq_card(mcqs[0], chosen_opt="")
        await safe_edit_callback(q, context.bot, txt, reply_markup=kb)
        return

    if act == "wh" and len(parts) >= 3:
        wid = parts[2]
        wh = await asyncio.to_thread(store.get_inline_whisper, wid)
        if not wh:
            await q.answer("Whisper expired or not found.", show_alert=True)
            return
        clicker_un = str(getattr(user, "username", "") or "").lstrip("@").lower()
        target_un = str(wh.get("target_username") or "").lstrip("@").lower()
        if int(user.id) != int(wh["sender_id"]) and clicker_un != target_un and not _is_owner(user.id):
            await q.answer(f"🔒 Ye secret whisper sirf @{wh['target_username']} ke liye hai!", show_alert=True)
            return
        await q.answer(f"🤫 {wh['secret_text'][:195]}", show_alert=True)
        return

    if act == "ask" and len(parts) >= 3:
        tok_id = parts[2]
        ask_q = (context.bot_data.get("_nminl_asks") or {}).get(tok_id)
        if not ask_q:
            await q.answer("Query expired. Type @Elisha_m_bot ask <question> again.", show_alert=True)
            return
        await q.answer("⚡ Generating answer...")
        try:
            from app.services.ai_provider_router import ask_ai
            ans = await asyncio.to_thread(
                ask_ai,
                ask_q,
                system_prompt="You are Elisha. Answer clearly and concisely in natural Roman Hinglish + English (max 600 chars, no Devanagari).",
            )
            ans_clean = html.escape(str(ans or "Could not generate right now.")[:1200])
        except Exception as exc:
            ans_clean = html.escape(f"Error: {exc}")

        out_txt = (
            f"🧠 <b>Question:</b> {html.escape(ask_q[:260])}\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"{ans_clean}\n\n"
            "— <i>Elisha AI</i> ✨"
        )
        await safe_edit_callback(q, context.bot, out_txt, reply_markup=None)
        return

    await q.answer()


# ==============================================================================
# 3. GUEST CHAT MODE (`@Elisha_m_bot` Mention Without Inviting to Chat)
# ==============================================================================
async def on_guest_chat_mention(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Responds when a user mentions `@Elisha_m_bot` in an external/uninvited group chat (Guest Chat Mode)."""
    if not store.get_mode_bool("guest_chat_mode"):
        return

    chat = update.effective_chat
    user = update.effective_user
    msg = update.effective_message
    if not chat or not user or user.is_bot or not msg:
        return
    if chat.type not in ("group", "supergroup"):
        return

    raw_text = (msg.text or msg.caption or "").strip()
    # ELISHA_GUEST_CMD_GUARD_V95_1: NEVER reply to /settings@Bot or ANY slash command in Guest Chat Mode!
    if not raw_text or raw_text.startswith("/"):
        return
    if any(str(getattr(ent, "type", "")).lower().endswith("bot_command") for ent in (list(msg.entities or []) + list(msg.caption_entities or []))):
        return

    bot_un = await _ensure_bot_username(context.bot)
    mention_pat = re.compile(rf"@{re.escape(bot_un)}\b", re.IGNORECASE)
    has_mention = bool(mention_pat.search(raw_text))
    if not has_mention:
        for ent in (list(msg.entities or []) + list(msg.caption_entities or [])):
            if str(getattr(ent, "type", "")).lower() == "mention":
                seg = raw_text[ent.offset : ent.offset + ent.length].lstrip("@").lower()
                if seg == bot_un.lower():
                    has_mention = True
                    break
    if not has_mention:
        return

    # Check if this group is already one of Elisha's managed/approved groups — if so, let normal Group AI handle it!
    is_managed_group = False
    try:
        from sqlalchemy import select
        from app.db.session import SessionLocal
        from app.models.group import Group

        async with SessionLocal() as s:
            g = (await s.execute(select(Group).where(Group.id == int(chat.id)))).scalar_one_or_none()
            if g is not None:
                is_managed_group = True
    except Exception:
        pass

    if is_managed_group:
        return

    # Guest Chat Mode active! Rate-limit per user (30s) & per chat (10s)
    uid = int(user.id)
    cid = int(chat.id)
    now = time.monotonic()
    if now - _GUEST_USER_COOLDOWN.get(uid, 0.0) < 30.0 or now - _GUEST_CHAT_COOLDOWN.get(cid, 0.0) < 10.0:
        return
    _GUEST_USER_COOLDOWN[uid] = now
    _GUEST_CHAT_COOLDOWN[cid] = now

    cleaned_prompt = mention_pat.sub("", raw_text).strip() or "Hi Elisha!"
    with contextlib.suppress(Exception):
        await context.bot.send_chat_action(chat_id=cid, action=ChatAction.TYPING)

    try:
        from app.services.ai_provider_router import ask_ai
        reply = await asyncio.to_thread(
            ask_ai,
            cleaned_prompt,
            system_prompt=(
                "You are Elisha, replying in Guest Chat Mode where someone mentioned @Elisha_m_bot in an external chat. "
                "Be warm, sharp, witty, and helpful in 2-4 crisp Roman Hinglish/English sentences (NO Devanagari script)."
            ),
        )
        reply_clean = re.sub(r"[\u0900-\u097F]+", "", str(reply or ""))
        reply_clean = re.sub(r"\*{1,3}([^*\n]+)\*{1,3}", r"\1", reply_clean).strip()
    except Exception:
        reply_clean = "Hey! Main Elisha hoon ✨ Mujhse poora study, quiz aur AI chat karne ke liye DM open karo!"

    if not reply_clean:
        return

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("💬 Open Elisha DM & Academy", url=f"https://t.me/{bot_un}?start=guest")]
    ])
    with contextlib.suppress(Exception):
        await msg.reply_text(reply_clean[:3500], reply_markup=kb)
    raise ApplicationHandlerStop


# ==============================================================================
# 4. GUARD MODE (STANDALONE MINI APP GATE + STRICT OWNER APPROVAL ONLY — NO AUTO-APPROVE!)
# ==============================================================================
async def notify_owner_verified_join_request(
    bot: Any,
    chat_id: int,
    user_id: int,
    *,
    via: str = "DM Button",
    notify_user_dm: bool = False,
) -> None:
    """ELISHA_GUARD_MULTI_APPROVER_V85: Send verified join Approve/Reject alert to Owner + ALL /autodmapprove users."""
    from app.services.guard_multi_approver import notify_all_approvers_verified_join_request
    await notify_all_approvers_verified_join_request(
        bot,
        int(chat_id),
        int(user_id),
        via=via,
        notify_user_dm=notify_user_dm,
    )


async def on_guard_mode_join_request(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Intercepts ChatJoinRequest when Guard Mode is enabled and sends standalone Mini App + DM check.
    STRICT RULE: NEVER auto-approves — sends Approve/Reject alert to Owner once user passes verification!
    """
    req = update.chat_join_request
    if not req or not req.chat or not req.from_user:
        return

    chat_id = int(req.chat.id)
    user = req.from_user
    user_id = int(user.id)

    dedup_key = (chat_id, user_id)
    now = time.monotonic()
    if now - _SEEN_JOIN_REQS.get(dedup_key, 0.0) < 20.0:
        return
    _SEEN_JOIN_REQS[dedup_key] = now

    chat_title = str(req.chat.title or "Group")
    gcfg = await asyncio.to_thread(store.get_guard_group_cfg, chat_id, chat_title)
    if not gcfg.get("enabled"):
        return

    q_item = await asyncio.to_thread(
        store.enqueue_guard_join_request,
        chat_id,
        chat_title,
        user_id,
        str(user.username or ""),
        user.full_name or user.first_name or "Member",
    )

    base_url = _get_miniapp_base_url()
    guard_url = f"{base_url}/guard-gate?chat_id={chat_id}&user_id={user_id}&sig={q_item['token']}"

    target_dm_id = int(getattr(req, "user_chat_id", None) or user_id)
    dm_text = (
        f"🛡️ <b>ELISHA GUARD MODE — VERIFICATION</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"Namaste <b>{html.escape(user.first_name or 'Member')}</b>! 👋\n"
        f"<b>{html.escape(chat_title)}</b> join karne ke liye neeche button par tap karke 5-second human check complete karo:\n\n"
        f"❓ <i>{html.escape(q_item['challenge_q'])}</i>"
    )
    opt_btns = [
        InlineKeyboardButton(str(opt), callback_data=f"nmgrd:ans:{chat_id}:{user_id}:{idx}")
        for idx, opt in enumerate(q_item.get("options") or [])
    ]
    dm_rows = [
        [InlineKeyboardButton("🛡️ Verify via Mini App Gate", web_app=WebAppInfo(url=guard_url))],
    ]
    if len(opt_btns) >= 4:
        dm_rows.append(opt_btns[:2])
        dm_rows.append(opt_btns[2:4])

    with contextlib.suppress(Exception):
        await context.bot.send_message(
            chat_id=target_dm_id,
            text=dm_text,
            parse_mode=HTML,
            reply_markup=InlineKeyboardMarkup(dm_rows),
        )


async def guardmode_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat:
        return
    if not _is_owner(user.id):
        return

    target_cid = int(chat.id) if chat.type in ("group", "supergroup") else 0
    if not target_cid and context.args and re.fullmatch(r"-?\d+", context.args[0]):
        target_cid = int(context.args[0])

    if not target_cid:
        st = await asyncio.to_thread(store.get_guard_stats, None)
        def_on = store.get_mode_bool("guard_mode_default")
        verified_list = await asyncio.to_thread(store.list_guard_queue, None, "verified", 8)
        pending_list = await asyncio.to_thread(store.list_guard_queue, None, "pending", 5)
        lines = [
            "🛡️ <b>ELISHA GUARD MODE (OWNER APPROVAL ONLY)</b>",
            "━━━━━━━━━━━━━━━━━━━━━━━━",
            f"• <b>Global Default:</b> {'🟢 ON' if def_on else '🔴 OFF'} · <b>Auto-Approve:</b> 🔒 OFF (Manual Owner Approval)",
            f"• <b>Queue:</b> 🟡 Verified (Awaiting You): <code>{st.get('verified', 0)}</code> · ⏳ Unverified: <code>{st['pending']}</code>",
            f"• <b>History:</b> ✅ Approved <code>{st['approved']}</code> · ❌ Rejected <code>{st['rejected']}</code>",
            "",
        ]
        if verified_list:
            lines.append("🟡 <b>Verified &amp; Awaiting Your Approval:</b>")
            for item in verified_list[:5]:
                lines.append(f"• {html.escape(item['full_name'])} (<code>{item['user_id']}</code>) → {html.escape(item['chat_title'])}")
        elif pending_list:
            lines.append("⏳ <b>Pending Human Check:</b>")
            for item in pending_list[:5]:
                lines.append(f"• {html.escape(item['full_name'])} (<code>{item['user_id']}</code>) → {html.escape(item['chat_title'])}")
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(f"Global Default: {'ON' if def_on else 'OFF'}", callback_data="nmgrd:glob"),
                InlineKeyboardButton("✅ Approve All Verified", callback_data="nmgrd:appall:0"),
            ],
            [InlineKeyboardButton("👥 Approvers (/autodmapprove)", callback_data="nmgrd:aplist")],
            [InlineKeyboardButton("⬅️ All Modes Hub", callback_data="nmmodes:home")],
        ])
        await msg.reply_text("\n".join(lines), parse_mode=HTML, reply_markup=kb)
        return

    gcfg = await asyncio.to_thread(store.get_guard_group_cfg, target_cid, str(chat.title or ""))
    st = await asyncio.to_thread(store.get_guard_stats, target_cid)
    lines = [
        f"🛡️ <b>Guard Mode · {html.escape(gcfg.get('chat_title') or str(target_cid))}</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Guard Gate:</b> {'🟢 ENABLED' if gcfg['enabled'] else '🔴 DISABLED'}",
        f"• <b>Approval Mode:</b> 🔒 <b>Owner Approval Required</b> (No Auto-Approve)",
        f"• <b>Queue:</b> 🟡 {st.get('verified', 0)} verified · ⏳ {st['pending']} pending · ✅ {st['approved']} approved · ❌ {st['rejected']} rejected",
    ]
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"Gate: {'ON' if gcfg['enabled'] else 'OFF'}", callback_data=f"nmgrd:tog:{target_cid}"),
            InlineKeyboardButton("✅ Approve Verified", callback_data=f"nmgrd:appall:{target_cid}"),
        ],
        [InlineKeyboardButton("⬅️ All Modes", callback_data="nmmodes:home")],
    ])
    await msg.reply_text("\n".join(lines), parse_mode=HTML, reply_markup=kb)


async def on_guard_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user:
        return

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""

    # User answering quick DM challenge button -> NEVER auto-approve! Notify Owner with Approve/Reject!
    if act == "ans" and len(parts) >= 5:
        cid = int(parts[2])
        target_uid = int(parts[3])
        opt_idx = int(parts[4])
        if int(user.id) != target_uid and not _is_owner(user.id):
            await q.answer("Not your verification request.", show_alert=True)
            return
        item = await asyncio.to_thread(store.get_guard_queue_item, cid, target_uid)
        if not item:
            await q.answer("Request expired.", show_alert=True)
            return
        if item.get("status") == "approved":
            await q.answer("✅ Already approved!", show_alert=True)
            return
        if item.get("status") == "verified":
            await q.answer("⏳ Already verified! Waiting for Owner approval.", show_alert=True)
            return

        opts = item.get("options") or []
        chosen = opts[opt_idx] if 0 <= opt_idx < len(opts) else ""
        if chosen == item.get("challenge_ans"):
            # STRICT RULE: DO NOT AUTO-APPROVE! Mark verified & send Approve/Reject notification to Owner!
            await asyncio.to_thread(store.mark_guard_request_resolved, cid, target_uid, "verified", "dm_verified")
            await q.answer("✅ Verification complete! Sent to Owner for approval.", show_alert=True)
            await safe_edit_callback(
                q,
                context.bot,
                (
                    "✅ <b>Human Verification Complete!</b>\n"
                    f"Your request to join <b>{html.escape(item['chat_title'])}</b> has been sent for approval.\n"
                    "<i>You will be added automatically as soon as it is approved.</i>"
                ),
                reply_markup=None,
            )
            await notify_owner_verified_join_request(context.bot, cid, target_uid, via="DM Quick Button", notify_user_dm=False)
        else:
            await q.answer("❌ Wrong answer — try again!", show_alert=True)
        return

    # Multi-Approver Decision Handler (Owner + ALL /autodmapprove users, synced across every DM!)
    if act in ("app", "rej") and len(parts) >= 4:
        from app.services.guard_multi_approver import handle_multi_approver_decision
        await handle_multi_approver_decision(
            update,
            context,
            act=act,
            cid=int(parts[2]),
            target_uid=int(parts[3]),
        )
        return

    # Owner-only Approvers Panel callbacks (`aplist`, `rmap`, `clrap`)
    if act in ("aplist", "rmap", "clrap"):
        from app.services.guard_multi_approver import handle_approver_panel_callbacks
        if await handle_approver_panel_callbacks(update, context, act=act, parts=parts, safe_edit_fn=safe_edit_callback):
            return

    # Owner-only actions below
    if not _is_owner(user.id):
        await q.answer("Owner only.", show_alert=True)
        return

    if act == "glob":
        nxt = await asyncio.to_thread(store.toggle_mode_flag, "guard_mode_default")
        await q.answer(f"Global Guard Default: {'ON' if nxt else 'OFF'}")
        await safe_edit_callback(q, context.bot, f"🛡️ Global Guard Mode Default is now <b>{'🟢 ON' if nxt else '🔴 OFF'}</b>.", reply_markup=None)
        return

    if act == "tog" and len(parts) >= 3:
        cid = int(parts[2])
        cur = await asyncio.to_thread(store.get_guard_group_cfg, cid)
        upd = await asyncio.to_thread(store.update_guard_group_cfg, cid, enabled=0 if cur["enabled"] else 1)
        await q.answer(f"Guard Gate: {'ON' if upd['enabled'] else 'OFF'}")
        await safe_edit_callback(q, context.bot, f"🛡️ Guard Mode for <code>{cid}</code>: <b>{'🟢 ENABLED' if upd['enabled'] else '🔴 DISABLED'}</b>")
        return

    if act in ("app", "rej") and len(parts) >= 4:
        cid = int(parts[2])
        target_uid = int(parts[3])
        item = await asyncio.to_thread(store.get_guard_queue_item, cid, target_uid)
        gtitle = html.escape(str((item or {}).get("chat_title") or f"Group {cid}"))
        try:
            if act == "app":
                await context.bot.approve_chat_join_request(chat_id=cid, user_id=target_uid)
                await asyncio.to_thread(store.mark_guard_request_resolved, cid, target_uid, "approved", "owner")
                await q.answer("✅ Approved!")
                await safe_edit_callback(q, context.bot, f"✅ <b>Approved by Owner</b>\nUser <code>{target_uid}</code> approved into <b>{gtitle}</b>.", reply_markup=None)
                with contextlib.suppress(Exception):
                    await context.bot.send_message(
                        chat_id=target_uid,
                        text=f"🎉 <b>Approved!</b>\nOwner ne aapki <b>{gtitle}</b> join request approve kar di hai. Welcome!",
                        parse_mode=HTML,
                    )
            else:
                await context.bot.decline_chat_join_request(chat_id=cid, user_id=target_uid)
                await asyncio.to_thread(store.mark_guard_request_resolved, cid, target_uid, "rejected", "owner")
                await q.answer("❌ Rejected!")
                await safe_edit_callback(q, context.bot, f"❌ <b>Rejected by Owner</b>\nUser <code>{target_uid}</code> declined from <b>{gtitle}</b>.", reply_markup=None)
                with contextlib.suppress(Exception):
                    await context.bot.send_message(
                        chat_id=target_uid,
                        text=f"❌ Aapki <b>{gtitle}</b> join request Owner dwara decline kar di gayi hai.",
                        parse_mode=HTML,
                    )
        except Exception as exc:
            await q.answer(f"Error: {str(exc)[:110]}", show_alert=True)
        return

    if act == "appall" and len(parts) >= 3:
        cid = int(parts[2])
        verified_items = await asyncio.to_thread(store.list_guard_queue, cid if cid != 0 else None, "verified", 40)
        ok_n = 0
        for it in verified_items:
            try:
                await context.bot.approve_chat_join_request(chat_id=int(it["chat_id"]), user_id=int(it["user_id"]))
                await asyncio.to_thread(store.mark_guard_request_resolved, int(it["chat_id"]), int(it["user_id"]), "approved", f"{user.first_name or 'Owner'} (Bulk)")
                from app.services.guard_multi_approver import sync_decision_across_all_accounts
                await sync_decision_across_all_accounts(context.bot, chat_id=int(it["chat_id"]), target_uid=int(it["user_id"]), approved=True, actor=user, item=it, bulk=True)
                ok_n += 1
            except Exception:
                pass
        await q.answer(f"✅ Approved {ok_n} verified request(s)!")
        await safe_edit_callback(q, context.bot, f"✅ Approved <b>{ok_n}</b> verified join request(s).")
        return

    await q.answer()

# ==============================================================================
# 5. BOT MANAGEMENT MODE (`/mybots` + `managed_bot` UPDATE CAPTURE)
# ==============================================================================
async def _render_mybots_panel(bot: Any) -> tuple[str, InlineKeyboardMarkup]:
    bot_un = await _ensure_bot_username(bot)
    bots = await asyncio.to_thread(store.list_managed_bots)
    sug_slug = f"elisha_helper_{random.randint(100, 999)}_bot"
    create_url = f"https://t.me/newbot/{bot_un}/{sug_slug}?name=Elisha%20Helper"

    lines = [
        "🤖 <b>ELISHA BOT MANAGEMENT MODE (/mybots)</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Parent Manager Bot:</b> @{html.escape(bot_un)}",
        f"• <b>Managed Sub-Bots:</b> <code>{len(bots)}</code>",
        "",
    ]
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton("➕ Create New Managed Sub-Bot", url=create_url)],
    ]
    if bots:
        for b in bots[:8]:
            bid = int(b["bot_id"])
            bun = b.get("bot_username") or str(bid)
            lines.append(f"• <b>{html.escape(b.get('bot_name') or bun)}</b> (@{html.escape(bun)} · <code>{bid}</code>)")
            rows.append([
                InlineKeyboardButton(f"🔑 Token @{bun[:14]}", callback_data=f"nmbm:tok:{bid}"),
                InlineKeyboardButton("🔄 Rotate", callback_data=f"nmbm:rot:{bid}"),
                InlineKeyboardButton("🗑️", callback_data=f"nmbm:del:{bid}"),
            ])
    else:
        lines.append("<i>Tap 'Create New Managed Sub-Bot' above — jaise hi aap Telegram me confirm karoge, ELISHA automatically token capture karke yahan save kar legi!</i>")

    rows.append([InlineKeyboardButton("⬅️ All Modes Hub", callback_data="nmmodes:home")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def mybots_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or not _is_owner(user.id):
        return
    txt, kb = await _render_mybots_panel(context.bot)
    await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb)


async def on_mybots_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not _is_owner(user.id):
        if q:
            await q.answer("Owner only.", show_alert=True)
        return

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    bid = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0

    if act == "tok" and bid:
        bots = {int(b["bot_id"]): b for b in await asyncio.to_thread(store.list_managed_bots)}
        b = bots.get(bid)
        tok = (b or {}).get("bot_token") or ""
        if not tok:
            parent_tok = str(getattr(context.bot, "token", "") or os.getenv("BOT_TOKEN") or "")
            res = await asyncio.to_thread(store.call_bot_api_method_sync, parent_tok, "getManagedBotToken", {"user_id": bid})
            if res.get("ok") and res.get("result"):
                tok = str(res["result"])
                await asyncio.to_thread(store.save_managed_bot, bid, (b or {}).get("bot_username", ""), (b or {}).get("bot_name", ""), int(user.id), tok)
        await q.answer("🔑 Token fetched!")
        if tok:
            await context.bot.send_message(
                chat_id=int(user.id),
                text=f"🔑 <b>Managed Bot Token (<code>{bid}</code>):</b>\n<code>{html.escape(tok)}</code>",
                parse_mode=HTML,
            )
        else:
            await context.bot.send_message(chat_id=int(user.id), text="⚠️ Token not available yet from Telegram Bot API.")
        return

    if act == "rot" and bid:
        parent_tok = str(getattr(context.bot, "token", "") or os.getenv("BOT_TOKEN") or "")
        res = await asyncio.to_thread(store.call_bot_api_method_sync, parent_tok, "replaceManagedBotToken", {"user_id": bid})
        if res.get("ok") and res.get("result"):
            new_tok = str(res["result"])
            await asyncio.to_thread(store.save_managed_bot, bid, "", "", int(user.id), new_tok)
            await q.answer("🔄 Token rotated!")
            await context.bot.send_message(
                chat_id=int(user.id),
                text=f"🔄 <b>New Rotated Token (<code>{bid}</code>):</b>\n<code>{html.escape(new_tok)}</code>",
                parse_mode=HTML,
            )
        else:
            await q.answer(f"Failed: {str(res.get('description', 'error'))[:100]}", show_alert=True)
        return

    if act == "del" and bid:
        await asyncio.to_thread(store.delete_managed_bot_record, bid)
        await q.answer("🗑️ Removed from list")
        txt, kb = await _render_mybots_panel(context.bot)
        await safe_edit_callback(q, context.bot, txt, reply_markup=kb)
        return

    await q.answer()


# ==============================================================================
# 6. SECRETARY MODE PRO (`/secretary`) + BUSINESS CONNECTIONS & DELETED ALERTS
# ==============================================================================
async def _render_secretary_panel() -> tuple[str, InlineKeyboardMarkup]:
    conns = await asyncio.to_thread(store.list_secretary_connections)
    del_logs = await asyncio.to_thread(store.list_secretary_deleted_logs, 5)
    away_on = store.get_mode_bool("secretary_away_mode")
    del_alert = store.get_mode_bool("secretary_del_alert")
    away_txt = store.get_mode_flag("secretary_away_text")

    lines = [
        "💼 <b>ELISHA SECRETARY MODE PRO (/secretary)</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Connected Business Accounts:</b> <code>{len(conns)}</code>",
        f"• <b>Away Auto-Reply:</b> {'🟢 ON' if away_on else '⚪ OFF'}",
        f"• <b>Deleted DM Forensic Alerts:</b> {'🟢 ON' if del_alert else '🔴 OFF'}",
        f"• <b>Away Message:</b> <i>{html.escape(away_txt[:90])}</i>",
        "",
    ]
    if conns:
        for c in conns[:5]:
            lines.append(f"• 👤 <b>{html.escape(c['user_name'] or str(c['user_id']))}</b> · {'🟢 Active' if c['is_enabled'] else '⏸️ Paused'}")
    if del_logs:
        lines.append("\n🗑️ <b>Recent Deleted Business DMs:</b>")
        for d in del_logs[:3]:
            lines.append(f"• <b>{html.escape(d['sender_name'] or 'User')}:</b> <i>{html.escape(d['deleted_text'][:70])}</i>")

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"🌙 Away Reply: {'ON' if away_on else 'OFF'}", callback_data="nmsec:away"),
            InlineKeyboardButton(f"🗑️ Del Alerts: {'ON' if del_alert else 'OFF'}", callback_data="nmsec:delalert"),
        ],
        [
            InlineKeyboardButton("✏️ Edit Away Text", callback_data="nmsec:editaway"),
            InlineKeyboardButton("⬅️ All Modes Hub", callback_data="nmmodes:home"),
        ],
    ])
    return "\n".join(lines), kb


async def secretary_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or not _is_owner(user.id):
        return
    txt, kb = await _render_secretary_panel()
    await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb)


async def on_secretary_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not _is_owner(user.id):
        if q:
            await q.answer("Owner only.", show_alert=True)
        return

    act = (q.data or "").split(":")[1] if ":" in (q.data or "") else ""
    if act == "away":
        nxt = await asyncio.to_thread(store.toggle_mode_flag, "secretary_away_mode")
        await q.answer(f"Away Mode: {'ON' if nxt else 'OFF'}")
        txt, kb = await _render_secretary_panel()
        await safe_edit_callback(q, context.bot, txt, reply_markup=kb)
        return
    if act == "delalert":
        nxt = await asyncio.to_thread(store.toggle_mode_flag, "secretary_del_alert")
        await q.answer(f"Deleted DM Alerts: {'ON' if nxt else 'OFF'}")
        txt, kb = await _render_secretary_panel()
        await safe_edit_callback(q, context.bot, txt, reply_markup=kb)
        return
    if act == "editaway":
        _OWNER_WIZ_INPUT[int(user.id)] = {"mode": "away_text", "expires": time.monotonic() + 180.0}
        await q.answer("✏️ Type new Away reply text in DM")
        await context.bot.send_message(
            chat_id=int(user.id),
            text="✏️ <b>Send new Secretary Away Auto-Reply text:</b>\n<i>(Type /cancel to abort)</i>",
            parse_mode=HTML,
        )
        return
    await q.answer()


# ==============================================================================
# 7. BOT-TO-BOT ANTI-LOOP & RATE-LIMIT FIREWALL (`/bot2bot`)
# ==============================================================================
async def _render_bot2bot_panel() -> tuple[str, InlineKeyboardMarkup]:
    on = store.get_mode_bool("bot2bot_shield")
    max_t = store.get_mode_flag("bot2bot_max_turns") or "2"
    wl = await asyncio.to_thread(store.list_bot2bot_whitelist)
    blocked_n = store.get_bot2bot_blocked_count()

    lines = [
        "🤖🤝🤖 <b>BOT-TO-BOT ANTI-LOOP FIREWALL (/bot2bot)</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Shield Status:</b> {'🟢 ACTIVE (Loop-Protected)' if on else '🔴 OFF'}",
        f"• <b>Max Consecutive Bot Turns:</b> <code>{html.escape(max_t)}</code> (then 60s circuit-breaker)",
        f"• <b>Infinite Loops Blocked:</b> <code>{blocked_n}</code>",
        f"• <b>Trusted Whitelisted Bots:</b> <code>{len(wl)}</code>",
        "",
    ]
    if wl:
        for w in wl[:8]:
            lines.append(f"• ✅ <code>{html.escape(w['bot_identifier'])}</code>")
    else:
        lines.append("<i>Whitelist khali hai — add a trusted bot username/ID below so Elisha can safely talk to it without infinite loops!</i>")

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"Shield: {'ON' if on else 'OFF'}", callback_data="nmb2b:tog"),
            InlineKeyboardButton(f"Max Turns: {max_t}", callback_data="nmb2b:turns"),
        ],
        [
            InlineKeyboardButton("➕ Add Trusted Bot", callback_data="nmb2b:add"),
            InlineKeyboardButton("⬅️ All Modes Hub", callback_data="nmmodes:home"),
        ],
    ])
    return "\n".join(lines), kb


async def bot2bot_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or not _is_owner(user.id):
        return
    if context.args:
        sub = context.args[0].lower()
        if sub == "add" and len(context.args) > 1:
            added = await asyncio.to_thread(store.add_bot2bot_whitelist, context.args[1])
            await msg.reply_text(f"✅ Added <code>{html.escape(added)}</code> to Bot-to-Bot whitelist.", parse_mode=HTML)
            return
        if sub in ("del", "rm", "remove") and len(context.args) > 1:
            await asyncio.to_thread(store.remove_bot2bot_whitelist, context.args[1])
            await msg.reply_text("🗑️ Removed from Bot-to-Bot whitelist.", parse_mode=HTML)
            return
    txt, kb = await _render_bot2bot_panel()
    await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb)


async def on_bot2bot_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not _is_owner(user.id):
        if q:
            await q.answer("Owner only.", show_alert=True)
        return

    act = (q.data or "").split(":")[1] if ":" in (q.data or "") else ""
    if act == "tog":
        nxt = await asyncio.to_thread(store.toggle_mode_flag, "bot2bot_shield")
        await q.answer(f"Bot2Bot Shield: {'ON' if nxt else 'OFF'}")
        txt, kb = await _render_bot2bot_panel()
        await safe_edit_callback(q, context.bot, txt, reply_markup=kb)
        return
    if act == "turns":
        cur = int(store.get_mode_flag("bot2bot_max_turns") or 2)
        nxt = 1 if cur >= 3 else (cur + 1)
        await asyncio.to_thread(store.set_mode_flag, "bot2bot_max_turns", str(nxt))
        await q.answer(f"Max Turns: {nxt}")
        txt, kb = await _render_bot2bot_panel()
        await safe_edit_callback(q, context.bot, txt, reply_markup=kb)
        return
    if act == "add":
        _OWNER_WIZ_INPUT[int(user.id)] = {"mode": "b2b_add", "expires": time.monotonic() + 180.0}
        await q.answer("✏️ Send bot @username or ID")
        await context.bot.send_message(
            chat_id=int(user.id),
            text="🤖 <b>Send trusted Bot @username or numeric Bot ID to whitelist:</b>\n<i>(Type /cancel to abort)</i>",
            parse_mode=HTML,
        )
        return
    await q.answer()


async def on_bot2bot_traffic_guard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """High-priority gate: resets turn counter when human speaks, and blocks infinite loops when bots talk."""
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user or chat.type not in ("group", "supergroup"):
        return

    tid = int(getattr(msg, "message_thread_id", None) or 0)
    if not user.is_bot:
        store.reset_bot2bot_turns(int(chat.id), tid)
        return

    # Incoming message from another bot!
    bot_un = await _ensure_bot_username(context.bot)
    text_val = (msg.text or msg.caption or "").strip()
    if f"@{bot_un.lower()}" not in text_val.lower():
        return  # Ignore unrelated bot messages

    allowed, reason = await asyncio.to_thread(
        store.evaluate_bot2bot_message,
        int(chat.id),
        tid,
        int(user.id),
        str(user.username or ""),
        text_val,
    )
    if not allowed:
        logger.debug("Bot2Bot firewall blocked loop in chat=%s from=%s: %s", chat.id, user.id, reason)
        raise ApplicationHandlerStop

    # Allowed whitelisted bot mention -> generate 1 crisp reply!
    clean_q = re.sub(rf"@{re.escape(bot_un)}\b", "", text_val, flags=re.I).strip()
    if not clean_q:
        raise ApplicationHandlerStop

    try:
        from app.services.ai_provider_router import ask_ai
        ans = await asyncio.to_thread(
            ask_ai,
            clean_q,
            system_prompt="You are Elisha. Reply concisely in 1-2 sentences in Roman Hinglish/English. Never trigger loops.",
        )
        ans_clean = re.sub(r"[\u0900-\u097F]+", "", str(ans or "")).strip()
        if ans_clean:
            await msg.reply_text(ans_clean[:1200])
    except Exception:
        pass
    raise ApplicationHandlerStop


# ==============================================================================
# 8. RAW UPDATE ROUTER FOR `managed_bot`, `business_connection`, `deleted_business_messages`
# ==============================================================================
async def on_native_special_updates(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Captures Bot API 2025/2026 updates (`managed_bot`, `business_connection`, `deleted_business_messages`, `business_message`)."""
    raw_dict: dict[str, Any] = {}
    try:
        raw_dict = update.to_dict() if hasattr(update, "to_dict") else {}
    except Exception:
        raw_dict = {}

    # 1. Bot Management Mode (`managed_bot` update when user creates/connects a sub-bot)
    mb = getattr(update, "managed_bot", None) or raw_dict.get("managed_bot")
    if mb:
        mb_d = mb.to_dict() if hasattr(mb, "to_dict") else (mb if isinstance(mb, dict) else {})
        user_d = mb_d.get("user") or {}
        bot_d = mb_d.get("bot") or {}
        owner_uid = int(user_d.get("id") or 0)
        sub_bot_id = int(bot_d.get("id") or 0)
        sub_bot_un = str(bot_d.get("username") or "").lstrip("@")
        sub_bot_name = str(bot_d.get("first_name") or sub_bot_un)
        if sub_bot_id:
            parent_tok = str(getattr(context.bot, "token", "") or os.getenv("BOT_TOKEN") or "")
            tok_res = await asyncio.to_thread(store.call_bot_api_method_sync, parent_tok, "getManagedBotToken", {"user_id": sub_bot_id})
            sub_tok = str(tok_res.get("result") or "") if tok_res.get("ok") else ""
            await asyncio.to_thread(store.save_managed_bot, sub_bot_id, sub_bot_un, sub_bot_name, owner_uid, sub_tok)
            if owner_uid and _is_owner(owner_uid):
                with contextlib.suppress(Exception):
                    await context.bot.send_message(
                        chat_id=owner_uid,
                        text=(
                            f"🤖 <b>New Managed Sub-Bot Linked!</b>\n"
                            f"• <b>Bot:</b> {html.escape(sub_bot_name)} (@{html.escape(sub_bot_un)})\n"
                            f"• <b>ID:</b> <code>{sub_bot_id}</code>\n"
                            f"• <b>Token:</b> {'✅ Auto-Captured' if sub_tok else '⏳ Pending'}\n"
                            "Open <code>/mybots</code> to manage or rotate token."
                        ),
                        parse_mode=HTML,
                    )
        return

    # 2. Secretary Mode: `business_connection`
    bc = getattr(update, "business_connection", None) or raw_dict.get("business_connection")
    if bc:
        bc_d = bc.to_dict() if hasattr(bc, "to_dict") else (bc if isinstance(bc, dict) else {})
        bc_id = str(bc_d.get("id") or "")
        u_d = bc_d.get("user") or {}
        uid = int(u_d.get("id") or 0)
        uname = str(u_d.get("first_name") or u_d.get("username") or uid)
        rights = bc_d.get("rights") or {}
        can_rep = bool(bc_d.get("can_reply") or rights.get("can_reply"))
        is_en = bool(bc_d.get("is_enabled", True))
        if bc_id:
            await asyncio.to_thread(store.upsert_secretary_connection, bc_id, uid, uname, can_rep, is_en)
        return

    # 3. Secretary Mode: `deleted_business_messages` forensic alert to Owner
    dbm = getattr(update, "deleted_business_messages", None) or raw_dict.get("deleted_business_messages")
    if dbm and store.get_mode_bool("secretary_del_alert"):
        dbm_d = dbm.to_dict() if hasattr(dbm, "to_dict") else (dbm if isinstance(dbm, dict) else {})
        bc_id = str(dbm_d.get("business_connection_id") or "")
        chat_d = dbm_d.get("chat") or {}
        cid = int(chat_d.get("id") or 0)
        sender_lbl = str(chat_d.get("first_name") or chat_d.get("title") or cid)
        mids = [int(x) for x in (dbm_d.get("message_ids") or []) if str(x).isdigit()]
        recovered: list[str] = []
        try:
            from app.services.chatautomation_store import get_cached_message
            for mid in mids[:5]:
                cm = get_cached_message(cid, mid, source="business")
                if cm and cm.get("text"):
                    recovered.append(str(cm["text"]))
        except Exception:
            pass
        del_summary = " | ".join(recovered) if recovered else f"(Message IDs: {mids})"
        await asyncio.to_thread(store.log_secretary_deleted_msg, bc_id, cid, mids[0] if mids else 0, sender_lbl, del_summary)
        for oid in list(_get_owner_ids())[:1]:
            with contextlib.suppress(Exception):
                await context.bot.send_message(
                    chat_id=oid,
                    text=(
                        f"🗑️ <b>Secretary Alert · Deleted Business DM</b>\n"
                        f"• <b>From:</b> {html.escape(sender_lbl)} (<code>{cid}</code>)\n"
                        f"• <b>Deleted Text:</b> <blockquote>{html.escape(del_summary[:600])}</blockquote>"
                    ),
                    parse_mode=HTML,
                )
        return

    # 4. Secretary Mode: Away Auto-Responder when `secretary_away_mode` is ON
    bm = getattr(update, "business_message", None)
    if bm is not None and store.get_mode_bool("secretary_mode") and store.get_mode_bool("secretary_away_mode"):
        bc_id = str(getattr(bm, "business_connection_id", "") or "")
        if bc_id and getattr(bm, "from_user", None) and not bm.from_user.is_bot:
            if int(bm.from_user.id) != int(bm.chat.id):
                return  # Ignore outgoing messages sent by the Business Owner themselves
            away_msg = store.get_mode_flag("secretary_away_text")
            if away_msg:
                with contextlib.suppress(Exception):
                    await context.bot.send_message(
                        chat_id=int(bm.chat.id),
                        text=away_msg,
                        business_connection_id=bc_id,
                    )


# ==============================================================================
# 9. UNIFIED `/modes` MASTER CONTROL HUB + OWNER TEXT INPUT
# ==============================================================================
async def _render_modes_hub() -> tuple[str, InlineKeyboardMarkup]:
    thr_on = store.get_mode_bool("threaded_streaming")
    inl_on = store.get_mode_bool("inline_mode")
    gst_on = store.get_mode_bool("guest_chat_mode")
    grd_on = store.get_mode_bool("guard_mode_default")
    sec_on = store.get_mode_bool("secretary_mode")
    b2b_on = store.get_mode_bool("bot2bot_shield")
    mbots = await asyncio.to_thread(store.list_managed_bots)

    text = (
        "⚡ <b>ELISHA NATIVE MODES &amp; THREADS HUB (/modes)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"1️⃣ <b>Threaded + Live Stream:</b> {'🟢 ON' if thr_on else '🔴 OFF'} (<code>/threads</code>)\n"
        f"2️⃣ <b>Inline Mode (@Elisha_m_bot):</b> {'🟢 ON' if inl_on else '🔴 OFF'}\n"
        f"3️⃣ <b>Inline-Style Callbacks:</b> 🟢 ACTIVE (<code>inline_message_id</code>)\n"
        f"4️⃣ <b>Bot Management Mode:</b> 🟢 ACTIVE ({len(mbots)} sub-bots · <code>/mybots</code>)\n"
        f"5️⃣ <b>Guest Chat Mode:</b> {'🟢 ON' if gst_on else '🔴 OFF'}\n"
        f"6️⃣ <b>Guard Mode (Mini App Gate):</b> {'🟢 ON' if grd_on else '🔴 OFF'} (<code>/guardmode</code>)\n"
        f"7️⃣ <b>Secretary Mode Pro:</b> {'🟢 ON' if sec_on else '🔴 OFF'} (<code>/secretary</code>)\n"
        f"8️⃣ <b>Bot-to-Bot Loop Shield:</b> {'🟢 ON' if b2b_on else '🔴 OFF'} (<code>/bot2bot</code>)\n"
    )
    # ELISHA_MODES_HUB_V77: Append Whisper & History live status without removing any existing mode!
    try:
        from app.services.inline_whisper_history_pro import get_extra_bool as _gxb77
        _wh77 = _gxb77("inline_whisper_pro")
        _ch77 = _gxb77("inline_chat_history")
        _nh77 = _gxb77("inline_name_history")
        text += (
            f"9️⃣ <b>Inline &amp; Reply Whispers:</b> {'🟢 ON' if _wh77 else '🔴 OFF'} (Burn · Anon · Secret)\n"
            f"🔟 <b>Chat &amp; Name History:</b> {'🟢 ON' if (_ch77 or _nh77) else '🔴 OFF'} (Inline &amp; Reply)\n"
        )
    except Exception:
        pass
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"🧵 Stream: {'ON' if thr_on else 'OFF'}", callback_data="nmmodes:tog:threaded_streaming"),
            InlineKeyboardButton(f"🔍 Inline: {'ON' if inl_on else 'OFF'}", callback_data="nmmodes:tog:inline_mode"),
        ],
        [
            InlineKeyboardButton(f"💬 Guest Chat: {'ON' if gst_on else 'OFF'}", callback_data="nmmodes:tog:guest_chat_mode"),
            InlineKeyboardButton(f"🛡️ Guard Mode: {'ON' if grd_on else 'OFF'}", callback_data="nmmodes:tog:guard_mode_default"),
        ],
        [
            InlineKeyboardButton(f"💼 Secretary: {'ON' if sec_on else 'OFF'}", callback_data="nmmodes:tog:secretary_mode"),
            InlineKeyboardButton(f"🤖 Bot2Bot: {'ON' if b2b_on else 'OFF'}", callback_data="nmmodes:tog:bot2bot_shield"),
        ],
        [
            InlineKeyboardButton("🤖 /mybots", callback_data="nmmodes:open:mybots"),
            InlineKeyboardButton("🛡️ /guardmode", callback_data="nmmodes:open:guard"),
            InlineKeyboardButton("💼 /secretary", callback_data="nmmodes:open:sec"),
        ],
        [
            InlineKeyboardButton("🤫 Inline · Whisper · History Studio", callback_data="nmmodes:open:inlhub"),
        ],
    ])
    return text, kb


async def modes_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or not _is_owner(user.id):
        return
    txt, kb = await _render_modes_hub()
    await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb)


async def on_modes_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user:
        return

    parts = (q.data or "").split(":")
    prefix = parts[0]
    act = parts[1] if len(parts) > 1 else ""

    if prefix == "nmthr":
        if act == "sync":
            await q.answer("🧵 Syncing Sidebar Threads...")
            threads = await provision_sidebar_threads_for_user(context.bot, int(user.id))
            await safe_edit_callback(q, context.bot, f"✅ Synced <b>{len(threads)}</b> Sidebar thread(s)! Check your left sidebar in Telegram.")
            return
        if act == "stream":
            nxt = await asyncio.to_thread(store.toggle_mode_flag, "threaded_streaming")
            await q.answer(f"Live Streaming: {'ON' if nxt else 'OFF'}")
            await safe_edit_callback(q, context.bot, f"⚡ Live Streaming Responses: <b>{'🟢 ON' if nxt else '🔴 OFF'}</b>")
            return

    if not _is_owner(user.id):
        await q.answer("Owner only.", show_alert=True)
        return

    if act == "home":
        await q.answer()
        txt, kb = await _render_modes_hub()
        await safe_edit_callback(q, context.bot, txt, reply_markup=kb)
        return

    if act == "tog" and len(parts) >= 3:
        fkey = parts[2]
        nxt = await asyncio.to_thread(store.toggle_mode_flag, fkey)
        await q.answer(f"{fkey}: {'ON' if nxt else 'OFF'}")
        txt, kb = await _render_modes_hub()
        await safe_edit_callback(q, context.bot, txt, reply_markup=kb)
        return

    # ELISHA_MODES_CB_V77: Inline · Whisper · History sub-panel toggle & open
    if act == "inltog" and len(parts) >= 3:
        from app.services.inline_whisper_history_pro import toggle_extra_bool, render_inline_whisper_modes_panel
        nxt = await asyncio.to_thread(toggle_extra_bool, parts[2])
        await q.answer(f"Updated: {'ON' if nxt else 'OFF'}")
        txt, kb = await asyncio.to_thread(render_inline_whisper_modes_panel)
        await safe_edit_callback(q, context.bot, txt, reply_markup=kb)
        return

    if act == "open" and len(parts) >= 3:
        target = parts[2]
        await q.answer()
        if target == "mybots":
            txt, kb = await _render_mybots_panel(context.bot)
            await safe_edit_callback(q, context.bot, txt, reply_markup=kb)
        elif target == "sec":
            txt, kb = await _render_secretary_panel()
            await safe_edit_callback(q, context.bot, txt, reply_markup=kb)
        elif target == "inlhub":
            from app.services.inline_whisper_history_pro import render_inline_whisper_modes_panel
            txt, kb = await asyncio.to_thread(render_inline_whisper_modes_panel)
            await safe_edit_callback(q, context.bot, txt, reply_markup=kb)
        elif target == "guard":
            st = await asyncio.to_thread(store.get_guard_stats, None)
            await safe_edit_callback(
                q,
                context.bot,
                f"🛡️ <b>Guard Mode Stats:</b> Pending={st['pending']} · Approved={st['approved']} · Rejected={st['rejected']}\nUse <code>/guardmode</code> inside any group to manage.",
            )
        return

    await q.answer()


async def on_owner_wiz_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or not msg.text or not _is_owner(user.id):
        return
    uid = int(user.id)
    st = _OWNER_WIZ_INPUT.get(uid)
    if not st:
        return
    if time.monotonic() > st["expires"]:
        _OWNER_WIZ_INPUT.pop(uid, None)
        return
    txt = msg.text.strip()
    if txt.lower() in ("/cancel", "cancel"):
        _OWNER_WIZ_INPUT.pop(uid, None)
        await msg.reply_text("✖️ Cancelled.")
        raise ApplicationHandlerStop

    _OWNER_WIZ_INPUT.pop(uid, None)
    if st["mode"] == "away_text":
        await asyncio.to_thread(store.set_mode_flag, "secretary_away_text", txt[:600])
        await msg.reply_text("✅ Updated Secretary Away Auto-Reply message!", parse_mode=HTML)
    elif st["mode"] == "b2b_add":
        added = await asyncio.to_thread(store.add_bot2bot_whitelist, txt)
        await msg.reply_text(f"✅ Added <code>{html.escape(added)}</code> to Bot-to-Bot whitelist!", parse_mode=HTML)
    raise ApplicationHandlerStop


def _pick_free_group(app, preferred: int, step: int = -1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g += step
    return g


def install(app) -> None:
    g_b2b = _pick_free_group(app, preferred=-162, step=-1)
    g_jreq = _pick_free_group(app, preferred=-28, step=-1)
    g_thr = _pick_free_group(app, preferred=-12, step=-1)
    g_cmd = _pick_free_group(app, preferred=54, step=1)
    g_guest = _pick_free_group(app, preferred=68, step=1)

    # 1. Bot-to-Bot Anti-Loop Firewall (must run early before Group AI!)
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & (filters.TEXT | filters.CAPTION), on_bot2bot_traffic_guard), group=g_b2b)

    # 2. Guard Mode Mini App Join Gate
    app.add_handler(ChatJoinRequestHandler(on_guard_mode_join_request), group=g_jreq)

    # 3. Threaded Mode private DM live streaming router + Owner wizard input
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, on_owner_wiz_text_input), group=g_thr - 1)
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, on_threaded_private_dm_handler), group=g_thr)

    # 4. Inline Mode (`@Elisha_m_bot`) + `inline_message_id` callbacks
    app.add_handler(InlineQueryHandler(on_inline_query), group=g_cmd)
    app.add_handler(CallbackQueryHandler(on_inline_mode_callback, pattern=r"^nminl:"), group=g_cmd)
    # ELISHA_INSTALL_PRO_V77: Register Reply Whisper (/whisper, /bwh, /anon) & Reply History (/nh, /unh, /ch, group /namehistory)
    try:
        from app.services.inline_whisper_history_pro import register_reply_whisper_and_history_handlers
        register_reply_whisper_and_history_handlers(app, g_cmd)
    except Exception as _iwh77_exc:
        logger.warning('inline_whisper_history_pro register note: %s', _iwh77_exc)

    # 5. Commands & Control Panels
    app.add_handler(CommandHandler("modes", modes_command), group=g_cmd)
    app.add_handler(CommandHandler("threads", threads_command), group=g_cmd)
    app.add_handler(CommandHandler("newthread", newthread_command), group=g_cmd)
    app.add_handler(CommandHandler("guardmode", guardmode_command), group=g_cmd)
    try:
        from app.services.guard_multi_approver import register_guard_multi_approver_commands
        register_guard_multi_approver_commands(app, g_cmd)
    except Exception as _gma85_exc:
        logger.warning('guard_multi_approver register skipped: %s', _gma85_exc)
    app.add_handler(CommandHandler("mybots", mybots_command), group=g_cmd)
    app.add_handler(CommandHandler("secretary", secretary_command), group=g_cmd)
    app.add_handler(CommandHandler("bot2bot", bot2bot_command), group=g_cmd)

    app.add_handler(CallbackQueryHandler(on_modes_callback, pattern=r"^nm(?:modes|thr):"), group=g_cmd)
    app.add_handler(CallbackQueryHandler(on_guard_callback, pattern=r"^nmgrd:"), group=g_cmd)
    app.add_handler(CallbackQueryHandler(on_mybots_callback, pattern=r"^nmbm:"), group=g_cmd)
    app.add_handler(CallbackQueryHandler(on_secretary_callback, pattern=r"^nmsec:"), group=g_cmd)
    app.add_handler(CallbackQueryHandler(on_bot2bot_callback, pattern=r"^nmb2b:"), group=g_cmd)

    # 6. Guest Chat Mode (mentions of @Elisha_m_bot in uninvited/external chats)
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & (filters.TEXT | filters.CAPTION) & ~filters.COMMAND, on_guest_chat_mention), group=g_guest)

    # 7. Special Bot API 2025/2026 Updates (`managed_bot`, `business_connection`, `deleted_business_messages`)
    app.add_handler(TypeHandler(Update, on_native_special_updates), group=g_cmd + 1)

    # Launch 100% Standalone Guard Gate Mini App Server on 127.0.0.1:8089 (zero changes to existing miniapp_server.py!)
    async def _boot_standalone_guard(app_or_ctx: Any = None) -> None:
        try:
            from app.services.guard_gate_server import start_standalone_guard_server
            bot_app = getattr(app_or_ctx, "application", app_or_ctx) or app
            await start_standalone_guard_server(bot_app)
        except Exception as _ge:
            logger.warning("Standalone guard gate boot skipped: %s", _ge)

    jq = getattr(app, "job_queue", None)
    if jq is not None:
        try:
            jq.run_once(_boot_standalone_guard, when=1, name="elisha_guard_gate_standalone_boot", job_kwargs={"misfire_grace_time": 300})
        except Exception:
            pass
    else:
        orig_pi = getattr(app, "post_init", None)

        async def _guard_pi(a: Any) -> None:
            if callable(orig_pi):
                res = orig_pi(a)
                if asyncio.iscoroutine(res):
                    await res
            await _boot_standalone_guard(a)

        with contextlib.suppress(Exception):
            app.post_init = _guard_pi

    print(
        "✅ ELISHA Native Modes Pro v64.2 registered "
        "(Owner-Approval-Only Guard + Standalone Guard Mini App :8089 + All BotFather Modes)",
        flush=True,
    )
