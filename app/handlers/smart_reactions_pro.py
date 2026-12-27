"""Elisha Smart AI Reactions Pro v2 — Advanced DM Control Studio + Occasional Context-Aware Group Reactions.

Features:
- Natural Occasional Pacing: NEVER reacts to every message; uses message-gap pacing, group cooldown,
  per-user cooldown, noise filtering, and an Interestingness Score so reactions feel human & organic.
- 3 Reaction Engines:
    * Hybrid AI (Best): Instant context scoring + Groq/Gemini AI emoji choice on rich/interesting messages
    * Pure Smart AI: Uses AI for every selected message (with safe fallback)
    * Fast Heuristic: 0ms offline Hinglish/English/NEET sentiment & topic matcher
- 100% Telegram-Valid Standard Reactions (+ optional Premium Custom Emoji Pack)
- Advanced Owner DM Control Studio (`/reactions`):
    * Multi-group dashboard with live ON/OFF, today/total stats, global toggle
    * Per-group Engine, Frequency %, Min Message Gap, Group/User Cooldowns, Vibe Presets,
      Target Audience, Owner Reaction Toggle, Delay Style, Custom Emoji Grid Editor, Topic Mute Manager
- Group Commands:
    * `/reactions` — Quick live status card + Owner quick toggle & DM Studio button
    * `/reactionon` / `/reactionoff` — Instant group toggle
    * `/reactiontopic off|on` — Mute/unmute reactions inside current forum topic
"""
from __future__ import annotations

import asyncio
import html
import logging
import os
import random
import re
import time
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReactionTypeCustomEmoji,
    ReactionTypeEmoji,
    Update,
)
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.services.smart_reactions_store import (
    TELEGRAM_VALID_REACTIONS,
    VIBE_PRESETS,
    get_group_config,
    get_invalid_emojis_for_chat,
    init_store,
    list_all_groups,
    list_group_topics,
    mark_emoji_invalid_for_chat,
    record_reaction_sent,
    register_group_seen,
    reset_group_stats,
    set_all_groups_enabled,
    toggle_ignored_topic,
    update_group_config,
)

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

# In-memory pacing state (reset cleanly on restart)
# (chat_id, thread_id) -> {"msgs_since": int, "last_ts": float}
_PACE_STATE: dict[tuple[int, int], dict[str, Any]] = {}
# (chat_id, user_id) -> float last_reacted_ts
_USER_LAST_TS: dict[tuple[int, int], float] = {}
# (chat_id, user_id) -> (status_str, cached_ts)
_ROLE_CACHE: dict[tuple[int, int], tuple[str, float]] = {}

_NOISE_TEXT_RE = re.compile(
    r"(?i)^(?:"
    r"ok+|okay+|kk+|hm+|hmm+|hmmm+|ha+|haa+|haan+|hn+|ji+|yes+|no+|na+|nahi+|yep|nope|yup|"
    r"acha+|achha+|accha+|thik|theek|thk|sahi|nice|good|fine|bye+|gn|gm|hi+|hey+|hello+|"
    r"hlo+|helo+|yo+|bro|bhai|yaar|lol|lmao|\.+|\?+|!+"
    r")$"
)

# Context cues -> (interest_boost, preferred_emojis_in_priority_order)
_CONTEXT_RULES: tuple[tuple[re.Pattern, float, tuple[str, ...]], ...] = (
    (re.compile(r"(?i)\b(congrat\w*|mubarak|shabash|selected|rank\s*\d+|topper|700\+|650\+|680\+|mock\s+me\s+\d{3}|full\s+marks|nailed\s+it|jeet\s+gaye|finally\s+done)\b"), 0.55, ("🏆", "🎉", "💯", "🔥", "👏")),
    (re.compile(r"(?i)\b(haha+|hehe+|hihi+|rofl|lmao|funny|joke|comedy|has\s+has|pagal\s+ho\s+gaya|bawal|bezzati|roast)\b|😂|🤣"), 0.40, ("🤣", "😁", "🗿", "🌚", "👀")),
    (re.compile(r"(?i)\b(shock|wtf|what\s+the|kya\s+baat|seriously|no\s+way|unbelievable|mind\s*blown|crazy|insane|khatarnak|bhai\s+sahab)\b|😱|🤯"), 0.42, ("🤯", "😱", "👀", "⚡", "🔥")),
    (re.compile(r"(?i)\b(sad|depress\w*|cry\w*|rona|dukhi|stress\w*|tired|exhausted|demotivat\w*|give\s+up|haar\s+maan|low\s+feel|tension|dar\s+lag|burnout)\b|😢|😭|😔|💔"), 0.48, ("🤗", "❤️", "🙏", "😢", "🤝")),
    (re.compile(r"(?i)\b(thank\s*you|thanks|thnx|shukriya|dhanyawad|love\s+you|best\s+group|appreciate|grateful|helpful|amazing|awesome|masterpiece)\b|❤️|💖|🙏"), 0.38, ("❤️", "🥰", "🙏", "❤️‍🔥", "👏")),
    (re.compile(r"(?i)\b(neet|ncert|pyq|physics|chemistry|botany|zoology|organic|inorganic|electrostatics|genetics|mole\s+concept|revision|backlog|test\s+series|formula|mnemonic)\b"), 0.30, ("💯", "🔥", "✍️", "🤓", "⚡", "🫡")),
    (re.compile(r"(?i)\b(doubt|samajh\s+nahi|explain|kaise\s+solve|kyu|kyun|why\s+does|how\s+to|answer\s+kya|solution\s+batao)\b|\?"), 0.25, ("🤔", "👀", "✍️", "🤓")),
    (re.compile(r"(?i)\b(savage|sigma|legend|op\b|fire|lit|chad|king|queen|boss\s+move|mass|epic|killer)\b|🔥|🗿|😎"), 0.38, ("🔥", "🗿", "😎", "🫡", "⚡")),
    (re.compile(r"(?i)\b(good\s+morning|good\s+night|subah|raat\s+ko|so\s+jao|neend|sleepy)\b|😴|🥱"), 0.15, ("🫡", "😴", "🥱", "🤗", "❤️")),
    (re.compile(r"(?i)\b(elisha)\b"), 0.55, ("👀", "❤️", "🥰", "🫡", "🤩")),
)

_ENGINE_LABELS = {
    "hybrid": "🤖 Hybrid AI (Smart + AI)",
    "smart_ai": "🧠 Pure AI Context",
    "heuristic": "⚡ Fast Smart (0ms)",
}
_AUDIENCE_LABELS = {
    "all": "👥 Everyone",
    "members": "👤 Members Only",
    "admins": "🛡️ Admins Only",
}
_DELAY_LABELS = {
    "natural": "🌿 Natural (2–6s)",
    "instant": "⚡ Instant (0–1s)",
    "slow": "🐢 Subtle Slow (5–12s)",
}


def _get_owner_ids() -> set[int]:
    ids: set[int] = set()
    try:
        from app.handlers.api_keys import OWNER_ID, OWNER_IDS
        if OWNER_ID:
            ids.add(int(OWNER_ID))
        for x in (OWNER_IDS or ()):
            ids.add(int(x))
    except Exception:
        pass
    for env_k in ("OWNER_ID", "ELISHA_OWNER_ID"):
        val = os.getenv(env_k, "").strip()
        if val.isdigit():
            ids.add(int(val))
    if not ids:
        ids.add(8949872235)
    return ids


def _is_owner(user_id: int | None) -> bool:
    return bool(user_id and int(user_id) in _get_owner_ids())


async def _get_member_category(bot, chat_id: int, user_id: int) -> str | None:
    now = time.time()
    ckey = (int(chat_id), int(user_id))
    cached = _ROLE_CACHE.get(ckey)
    if cached and (now - cached[1]) < 300:
        return cached[0]
    try:
        member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        if member.status in ("creator", "administrator"):
            cat = "admins"
        elif member.status == "member" or (member.status == "restricted" and getattr(member, "is_member", False)):
            cat = "members"
        else:
            return None
        _ROLE_CACHE[ckey] = (cat, now)
        if len(_ROLE_CACHE) > 4000:
            cutoff = now - 600
            for k in [k for k, v in list(_ROLE_CACHE.items()) if v[1] < cutoff]:
                _ROLE_CACHE.pop(k, None)
        return cat
    except Exception:
        return None


# ==============================================================================
# INTERESTINGNESS & SMART CONTEXT ENGINE
# ==============================================================================
def _analyze_message_context(message, cfg: dict[str, Any]) -> tuple[float, list[str], str]:
    """
    Returns (interestingness_score [0.0..1.0], candidate_emojis, text_summary).
    Boring 1-word replies get low score; rich/funny/study/emotional messages get high score.
    """
    text = (getattr(message, "text", None) or getattr(message, "caption", None) or "").strip()
    allowed = list(cfg.get("allowed_emojis") or VIBE_PRESETS["balanced"]["emojis"])
    allowed_set = set(allowed)
    vibe_pool = list(VIBE_PRESETS.get(cfg.get("vibe", "balanced"), VIBE_PRESETS["balanced"])["emojis"])

    score = 0.25
    picks: list[str] = []

    has_photo = bool(getattr(message, "photo", None))
    has_video = bool(getattr(message, "video", None) or getattr(message, "animation", None))
    has_sticker = bool(getattr(message, "sticker", None))
    has_voice = bool(getattr(message, "voice", None) or getattr(message, "video_note", None))
    has_poll = bool(getattr(message, "poll", None))
    has_doc = bool(getattr(message, "document", None) and not getattr(message, "animation", None))

    if has_photo:
        score += 0.25
        picks.extend(["🔥", "🤩", "👀", "👏", "❤️"])
    elif has_video:
        score += 0.25
        picks.extend(["🔥", "🤣", "🤯", "👀"])
    elif has_poll:
        score += 0.35
        picks.extend(["🤔", "🔥", "💯", "👀"])
    elif has_doc:
        score += 0.28
        picks.extend(["👏", "🙏", "💯", "✍️"])
    elif has_voice:
        score += 0.20
        picks.extend(["👀", "🫡", "🤗", "🔥"])
    elif has_sticker:
        score += 0.12
        st_emoji = getattr(message.sticker, "emoji", "") or ""
        if st_emoji in TELEGRAM_VALID_REACTIONS:
            picks.append(st_emoji)
        picks.extend(["🤣", "👀", "🗿", "🌚"])

    if text:
        if _NOISE_TEXT_RE.match(text):
            score = min(score, 0.08)
        else:
            if len(text) >= 40:
                score += 0.18
            if len(text) >= 110:
                score += 0.14
            if len(text) <= 4 and not (has_photo or has_video or has_sticker):
                score = min(score, 0.10)

            # Check direct valid reaction emoji present in text
            for ch in TELEGRAM_VALID_REACTIONS:
                if ch in text and ch in allowed_set and ch not in picks:
                    picks.append(ch)
                    score += 0.10
                    break

            for pat, boost, ems in _CONTEXT_RULES:
                if pat.search(text):
                    score += boost
                    for e in ems:
                        if e not in picks:
                            picks.append(e)

    # Filter picks through allowed pool first, then add remaining allowed vibe emojis
    final_picks = [e for e in picks if e in allowed_set]
    for e in vibe_pool:
        if e in allowed_set and e not in final_picks:
            final_picks.append(e)
    for e in allowed:
        if e not in final_picks:
            final_picks.append(e)
    if not final_picks:
        final_picks = ["👀", "🔥", "💯", "👍"]

    summary = text[:260] if text else (
        "[Photo]" if has_photo else
        "[Video/GIF]" if has_video else
        f"[Sticker {getattr(getattr(message, 'sticker', None), 'emoji', '')}]" if has_sticker else
        "[Poll]" if has_poll else
        "[Document/Notes]" if has_doc else
        "[Voice Note]" if has_voice else ""
    )
    return max(0.0, min(1.0, score)), final_picks, summary


def _pick_emoji_with_ai_sync(summary: str, allowed_emojis: list[str], vibe: str) -> str | None:
    """Ask fast AI (Groq 20b -> auto-failover) for ONE context-perfect emoji from allowed_emojis."""
    if not summary or len(summary) < 6:
        return None
    pool = [e for e in allowed_emojis if e in TELEGRAM_VALID_REACTIONS][:20]
    if not pool:
        return None
    vibe_info = VIBE_PRESETS.get(vibe, VIBE_PRESETS["balanced"])
    prompt = (
        f"You are Elisha, a warm human-like companion in a NEET study Telegram group.\n"
        f"Vibe: {vibe_info['label']} ({vibe_info['desc']}).\n"
        f"Choose ONLY ONE reaction emoji from this exact allowed list that best fits the message emotion/context:\n"
        f"{' '.join(pool)}\n"
        f"Reply with ONLY that single emoji character. No text, no explanation."
    )
    try:
        from app.services.groq_ai import groq_chat_completion
        resp = groq_chat_completion(
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": summary},
            ],
            model="openai/gpt-oss-20b",
            temperature=0.4,
            max_completion_tokens=16,
        )
        raw = str(resp.choices[0].message.content or "").strip()
        for e in pool:
            if e in raw:
                return e
    except Exception as exc:
        logger.debug("Smart AI reaction pick skipped (using heuristic): %s", exc)
    return None


def _should_react_now(chat_id: int, thread_id: int, user_id: int, cfg: dict[str, Any], interest: float) -> bool:
    """
    Core occasional-reaction gate:
      1. Enforces min_gap_msgs (never consecutive spam!)
      2. Enforces per-chat/topic cooldown_sec
      3. Enforces per-user user_cooldown_sec
      4. Rolls weighted probability = base chance_pct * interestingness multiplier
    """
    now = time.time()
    pkey = (int(chat_id), int(thread_id or 0))
    st = _PACE_STATE.setdefault(pkey, {"msgs_since": 99, "last_ts": 0.0})
    st["msgs_since"] = int(st["msgs_since"]) + 1

    # Always allow if chance_pct == 100 and cooldown is tiny, otherwise enforce smart pacing
    chance = int(cfg.get("chance_pct", 22))
    min_gap = int(cfg.get("min_gap_msgs", 4))
    cd_sec = int(cfg.get("cooldown_sec", 45))
    u_cd_sec = int(cfg.get("user_cooldown_sec", 180))

    if chance < 100:
        if st["msgs_since"] < min_gap:
            return False
        if (now - float(st["last_ts"])) < cd_sec:
            return False
        last_u = _USER_LAST_TS.get((int(chat_id), int(user_id)), 0.0)
        if (now - last_u) < u_cd_sec:
            return False
        # Skip low-value noise ("ok", "hmm", "hi") almost always
        if interest < 0.12:
            return False

    # Effective probability scales smoothly with interestingness
    # interest=0.25 -> 0.7x base; interest=0.60 -> 1.15x base; interest=0.90 -> 1.6x base
    mult = 0.45 + (interest * 1.25)
    eff_prob = min(0.92, (chance / 100.0) * mult) if chance < 100 else 1.0
    if random.random() > eff_prob:
        return False

    # Reserve slot immediately so concurrent messages don't double-react
    st["msgs_since"] = 0
    st["last_ts"] = now
    _USER_LAST_TS[(int(chat_id), int(user_id))] = now

    # Bound RAM usage
    if len(_USER_LAST_TS) > 5000:
        cutoff = now - 3600
        for k in [k for k, v in list(_USER_LAST_TS.items()) if v < cutoff]:
            _USER_LAST_TS.pop(k, None)
    return True


async def _apply_reaction_background(
    bot,
    chat_id: int,
    message_id: int,
    cfg: dict[str, Any],
    candidates: list[str],
    summary: str,
    interest: float,
) -> None:
    try:
        # Natural human-like delay
        dmode = cfg.get("delay_mode", "natural")
        if dmode == "instant":
            delay = random.uniform(0.3, 1.0)
        elif dmode == "slow":
            delay = random.uniform(5.0, 12.0)
        else:
            delay = random.uniform(2.0, 6.0)
        await asyncio.sleep(delay)

        # Optional Premium Custom Emoji Pack (used occasionally ~30% when enabled so standard AI reactions shine too)
        if cfg.get("use_custom_pack") and random.random() < 0.35:
            try:
                from app.handlers.premium_pack_manager import random_custom_emoji_id
                ceid = random_custom_emoji_id()
                if ceid:
                    await bot.set_message_reaction(
                        chat_id=chat_id,
                        message_id=message_id,
                        reaction=[ReactionTypeCustomEmoji(custom_emoji_id=str(ceid))],
                        is_big=True,
                    )
                    record_reaction_sent(chat_id, used_ai=False)
                    return
            except Exception:
                pass

        # AI Pick when ai_mode is "smart_ai", or "hybrid" on meaningful text messages
        ai_mode = cfg.get("ai_mode", "hybrid")
        used_ai = False
        ai_emoji: str | None = None
        if summary and not summary.startswith("[") and (
            ai_mode == "smart_ai"
            or (ai_mode == "hybrid" and (len(summary) >= 18 or interest >= 0.45))
        ):
            ai_emoji = await asyncio.to_thread(
                _pick_emoji_with_ai_sync, summary, candidates, cfg.get("vibe", "balanced")
            )
            if ai_emoji:
                used_ai = True

        bad_for_chat = get_invalid_emojis_for_chat(chat_id)
        ordered = []
        for e in ([ai_emoji] if ai_emoji else []) + candidates + ["👀", "🔥", "👍", "❤️"]:
            if e and e in TELEGRAM_VALID_REACTIONS and e not in bad_for_chat and e not in ordered:
                ordered.append(e)

        for emoji in ordered[:5]:
            try:
                await bot.set_message_reaction(
                    chat_id=chat_id,
                    message_id=message_id,
                    reaction=[ReactionTypeEmoji(emoji)],
                    is_big=(interest >= 0.40 or random.random() < 0.35),
                )
                record_reaction_sent(chat_id, used_ai=used_ai and (emoji == ai_emoji))
                return
            except Exception as exc:
                low = str(exc).lower()
                if "reaction_invalid" in low or "reactions_too_many" in low:
                    mark_emoji_invalid_for_chat(chat_id, emoji)
                    continue
                if "message to react not found" in low or "message_id_invalid" in low or "chat not found" in low:
                    return
                logger.debug("Reaction %s skipped in %s: %s", emoji, chat_id, exc)
                return
    except Exception:
        logger.debug("Background reaction task failed in %s", chat_id, exc_info=True)


# ==============================================================================
# GROUP MESSAGE WATCHER (group=-5, non-blocking!)
# ==============================================================================
async def smart_group_reaction_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    if not message or not chat or chat.type not in ("group", "supergroup"):
        return

    is_forum = bool(getattr(chat, "is_forum", False))
    tid = getattr(message, "message_thread_id", None) if is_forum else None
    effective_tid = int(tid) if (tid is not None and int(tid) > 1) else 0

    # Capture topic name if forum_topic_created is present on reply_to_message
    tname = None
    rep = getattr(message, "reply_to_message", None)
    if rep and getattr(rep, "forum_topic_created", None):
        tname = getattr(rep.forum_topic_created, "name", None)
    register_group_seen(chat.id, chat.title, effective_tid if effective_tid else None, tname)

    user = message.from_user
    if user is None or user.is_bot:
        return

    cfg = get_group_config(chat.id)
    if not cfg.get("enabled"):
        return

    # Skip ignored forum topics
    if effective_tid and effective_tid in cfg.get("ignored_topics", []):
        return

    # Owner exclusion unless explicitly enabled by owner
    if _is_owner(user.id) and not cfg.get("react_to_owner"):
        return

    # Audience filter
    audience = cfg.get("audience", "all")
    if audience != "all" and not _is_owner(user.id):
        cat = await _get_member_category(context.bot, chat.id, user.id)
        if not cat or cat != audience:
            return

    # Analyze context & check occasional pacing gate
    interest, candidates, summary = _analyze_message_context(message, cfg)
    if not _should_react_now(chat.id, effective_tid, user.id, cfg, interest):
        return

    # Spawn non-blocking background reaction task
    asyncio.create_task(
        _apply_reaction_background(
            context.bot,
            chat.id,
            message.message_id,
            cfg,
            candidates,
            summary,
            interest,
        )
    )


# ==============================================================================
# ADVANCED OWNER DM CONTROL STUDIO UI (`/reactions`)
# ==============================================================================
def _build_home_view(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    groups = list_all_groups()
    total_g = len(groups)
    active_g = sum(1 for _, c in groups if c.get("enabled"))
    today_total = sum(c.get("today_count", 0) for _, c in groups if c.get("today_date") == datetime.now(IST).strftime("%Y-%m-%d"))

    lines = [
        "✨ <b>ELISHA • SMART AI REACTIONS STUDIO</b>",
        "━━━━━━━━━━━━━━━━━━━━━━",
        f"🌐 <b>Groups Tracked:</b> {total_g}  •  🟢 <b>Active:</b> {active_g}",
        f"📊 <b>Reactions Today:</b> {today_total}",
        "",
        "<i>Smart occasional pacing active — har message par spam nahi, sirf deserving moments par context-aware AI reactions!</i>",
        "",
    ]

    per_page = 6
    pages = max(1, (total_g + per_page - 1) // per_page)
    page = max(0, min(page, pages - 1))
    chunk = groups[page * per_page : (page + 1) * per_page]

    rows: list[list[InlineKeyboardButton]] = []
    if not chunk:
        lines.append("⚠️ Abhi koi group tracked nahi hai. Kisi bhi group me <code>/reactionon</code> ya ek message aane do, yahan auto-appear ho jayega.")
    else:
        lines.append("👇 <b>Configure karne ke liye group select karo:</b>")
        for cid, cfg in chunk:
            st_ico = "🟢" if cfg["enabled"] else "🔴"
            title = (cfg.get("chat_title") or f"Group {cid}")[:26]
            eng_short = "🤖" if cfg["ai_mode"] == "hybrid" else ("🧠" if cfg["ai_mode"] == "smart_ai" else "⚡")
            btn_lbl = f"{st_ico} {title} · {eng_short} {cfg['chance_pct']}%"
            rows.append([InlineKeyboardButton(btn_lbl, callback_data=f"srx:grp:{cid}")])

    if pages > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"srx:home:{page - 1}"))
        nav.append(InlineKeyboardButton(f"{page + 1}/{pages}", callback_data="srx:noop"))
        if page < pages - 1:
            nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"srx:home:{page + 1}"))
        rows.append(nav)

    try:
        from app.services.animated_reactions_pro import get_anim_config as _get_arx_v101
        _arx_on = bool(_get_arx_v101().get("enabled", True))
    except Exception:
        _arx_on = True
    rows.append([
        InlineKeyboardButton(
            f"✨ Animated Burst FX (DM + Groups): {'🟢 ON' if _arx_on else '🔴 OFF'}",
            callback_data="arx:open",
        ),
    ])
    rows.append([
        InlineKeyboardButton("👑 Premium Look Studio (Quotes & 4-Color)", callback_data="pui:open"),
    ])
    rows.append([
        InlineKeyboardButton("🟢 Enable All", callback_data="srx:all:1"),
        InlineKeyboardButton("🔴 Disable All", callback_data="srx:all:0"),
        InlineKeyboardButton("🔄 Refresh", callback_data=f"srx:home:{page}"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _build_group_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_group_config(chat_id)
    title = html.escape(cfg.get("chat_title") or f"Group {chat_id}")
    st_badge = "🟢 ON (Active)" if cfg["enabled"] else "🔴 OFF (Paused)"
    vibe_lbl = VIBE_PRESETS.get(cfg["vibe"], VIBE_PRESETS["balanced"])["label"]
    today_cnt = cfg["today_count"] if cfg.get("today_date") == datetime.now(IST).strftime("%Y-%m-%d") else 0
    ignored_cnt = len(cfg.get("ignored_topics") or [])
    emoji_preview = " ".join((cfg.get("allowed_emojis") or [])[:12])

    text = (
        f"✨ <b>SMART AI REACTIONS • {title}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"⚡ <b>Status:</b> {st_badge}\n"
        f"🧠 <b>Engine:</b> {_ENGINE_LABELS.get(cfg['ai_mode'], cfg['ai_mode'])}\n"
        f"🎭 <b>Vibe:</b> {html.escape(vibe_lbl)}\n"
        f"🎯 <b>Frequency:</b> <b>{cfg['chance_pct']}%</b> (Occasional Smart)\n"
        f"⏳ <b>Pacing:</b> Min <b>{cfg['min_gap_msgs']} msgs</b> • Group CD <b>{cfg['cooldown_sec']}s</b> • User CD <b>{cfg['user_cooldown_sec']}s</b>\n"
        f"👥 <b>Audience:</b> {_AUDIENCE_LABELS.get(cfg['audience'], 'Everyone')} • 👑 <b>Owner:</b> {'ON' if cfg['react_to_owner'] else 'OFF'}\n"
        f"⏱️ <b>Delay:</b> {_DELAY_LABELS.get(cfg['delay_mode'], 'Natural')} • 💎 <b>Custom Pack:</b> {'ON' if cfg['use_custom_pack'] else 'OFF'}\n"
        f"📌 <b>Muted Topics:</b> {ignored_cnt}\n"
        f"😀 <b>Palette ({len(cfg['allowed_emojis'])}):</b> {emoji_preview}\n"
        f"📊 <b>Stats:</b> Today <b>{today_cnt}</b> • Total <b>{cfg['total_reactions']}</b> (AI: {cfg['ai_reactions']})"
    )

    toggle_lbl = "🔴 Turn OFF" if cfg["enabled"] else "🟢 Turn ON"
    rows = [
        [
            InlineKeyboardButton(toggle_lbl, callback_data=f"srx:tog:{chat_id}"),
            InlineKeyboardButton(f"🧠 Engine: {cfg['ai_mode'].upper()}", callback_data=f"srx:eng:{chat_id}"),
        ],
        [
            InlineKeyboardButton(f"🎯 Chance: {cfg['chance_pct']}%", callback_data=f"srx:freqmenu:{chat_id}"),
            InlineKeyboardButton(f"⏳ Pacing & Cooldowns", callback_data=f"srx:pacemenu:{chat_id}"),
        ],
        [
            InlineKeyboardButton(f"🎭 Vibe Preset", callback_data=f"srx:vibemenu:{chat_id}"),
            InlineKeyboardButton(f"😀 Emoji Palette ({len(cfg['allowed_emojis'])})", callback_data=f"srx:emojimenu:{chat_id}:0"),
        ],
        [
            InlineKeyboardButton(f"👥 Audience: {cfg['audience'].title()}", callback_data=f"srx:aud:{chat_id}"),
            InlineKeyboardButton(f"👑 Owner: {'ON' if cfg['react_to_owner'] else 'OFF'}", callback_data=f"srx:own:{chat_id}"),
        ],
        [
            InlineKeyboardButton(f"⏱️ Delay: {cfg['delay_mode'].title()}", callback_data=f"srx:dly:{chat_id}"),
            InlineKeyboardButton(f"💎 Custom Pack: {'ON' if cfg['use_custom_pack'] else 'OFF'}", callback_data=f"srx:pack:{chat_id}"),
        ],
        [
            InlineKeyboardButton(f"📌 Topics ({ignored_cnt} muted)", callback_data=f"srx:topics:{chat_id}"),
            InlineKeyboardButton("🧹 Reset Stats", callback_data=f"srx:rststat:{chat_id}"),
        ],
        [InlineKeyboardButton("⬅️ All Groups", callback_data="srx:home:0")],
    ]
    return text, InlineKeyboardMarkup(rows)


def _build_freq_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_group_config(chat_id)
    cur = cfg["chance_pct"]
    text = (
        f"🎯 <b>REACTION FREQUENCY — {html.escape(cfg.get('chat_title') or str(chat_id))}</b>\n\n"
        f"Current: <b>{cur}%</b>\n"
        "<i>Kam % = bahut selective & classy (har message par nahi, sirf khaas moments par).</i>"
    )
    opts = [(10, "10% Ultra Rare"), (15, "15% Subtle"), (22, "22% Sweet Spot ⭐"), (35, "35% Active"), (50, "50% Lively"), (75, "75% Frequent")]
    rows = []
    for i in range(0, len(opts), 2):
        row = []
        for val, lbl in opts[i : i + 2]:
            mark = "✅ " if cur == val else ""
            row.append(InlineKeyboardButton(f"{mark}{lbl}", callback_data=f"srx:setfreq:{chat_id}:{val}"))
        rows.append(row)
    rows.append([InlineKeyboardButton("⬅️ Back to Group", callback_data=f"srx:grp:{chat_id}")])
    return text, InlineKeyboardMarkup(rows)


def _build_pacing_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_group_config(chat_id)
    text = (
        f"⏳ <b>ANTI-SPAM PACING & COOLDOWNS</b>\n"
        f"Group: <b>{html.escape(cfg.get('chat_title') or str(chat_id))}</b>\n\n"
        f"• <b>Min Message Gap:</b> {cfg['min_gap_msgs']} messages\n"
        f"• <b>Group Cooldown:</b> {cfg['cooldown_sec']}s\n"
        f"• <b>Same-User Cooldown:</b> {cfg['user_cooldown_sec']}s\n\n"
        "<i>In limits ki wajah se Elisha kabhi lagatar react karke spam nahi karegi.</i>"
    )
    rows = [
        [InlineKeyboardButton(f"{'✅ ' if cfg['min_gap_msgs']==v else ''}Gap {v}m", callback_data=f"srx:setgap:{chat_id}:{v}") for v in (2, 4, 6, 10)],
        [InlineKeyboardButton(f"{'✅ ' if cfg['cooldown_sec']==v else ''}CD {v}s", callback_data=f"srx:setcd:{chat_id}:{v}") for v in (15, 45, 90, 180)],
        [InlineKeyboardButton(f"{'✅ ' if cfg['user_cooldown_sec']==v else ''}User {v//60}m", callback_data=f"srx:setucd:{chat_id}:{v}") for v in (60, 180, 300, 600)],
        [InlineKeyboardButton("⬅️ Back to Group", callback_data=f"srx:grp:{chat_id}")],
    ]
    return text, InlineKeyboardMarkup(rows)


def _build_vibe_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_group_config(chat_id)
    cur = cfg["vibe"]
    text = (
        f"🎭 <b>REACTION VIBE PRESETS</b>\n"
        f"Group: <b>{html.escape(cfg.get('chat_title') or str(chat_id))}</b>\n\n"
        "Vibe choose karne par AI tone aur emoji palette dono update ho jate hain:"
    )
    rows = []
    for k, meta in VIBE_PRESETS.items():
        mark = "✅ " if cur == k else ""
        rows.append([InlineKeyboardButton(f"{mark}{meta['label']}", callback_data=f"srx:setvibe:{chat_id}:{k}")])
    rows.append([InlineKeyboardButton("⬅️ Back to Group", callback_data=f"srx:grp:{chat_id}")])
    return text, InlineKeyboardMarkup(rows)


def _build_emoji_view(chat_id: int, page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_group_config(chat_id)
    active = set(cfg["allowed_emojis"])
    per_page = 24
    pages = max(1, (len(TELEGRAM_VALID_REACTIONS) + per_page - 1) // per_page)
    page = max(0, min(page, pages - 1))
    chunk = TELEGRAM_VALID_REACTIONS[page * per_page : (page + 1) * per_page]

    text = (
        f"😀 <b>CUSTOM EMOJI PALETTE ({len(active)} selected)</b>\n"
        f"Group: <b>{html.escape(cfg.get('chat_title') or str(chat_id))}</b>\n\n"
        "Sirf 100% Telegram-verified emojis dikhaye gaye hain. Tap karke ON/OFF karo:"
    )
    rows = []
    for i in range(0, len(chunk), 6):
        row = []
        for idx_offset, em in enumerate(chunk[i : i + 6]):
            global_idx = page * per_page + i + idx_offset
            mark = "✅" if em in active else "·"
            row.append(InlineKeyboardButton(f"{mark}{em}", callback_data=f"srx:em:{chat_id}:{global_idx}:{page}"))
        rows.append(row)

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"srx:emojimenu:{chat_id}:{page - 1}"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"srx:emojimenu:{chat_id}:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([
        InlineKeyboardButton("🔄 Reset to Vibe", callback_data=f"srx:emrst:{chat_id}:{page}"),
        InlineKeyboardButton("⬅️ Back", callback_data=f"srx:grp:{chat_id}"),
    ])
    return text, InlineKeyboardMarkup(rows)


def _build_topics_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_group_config(chat_id)
    ignored = set(cfg["ignored_topics"])
    topics = list_group_topics(chat_id)
    text = (
        f"📌 <b>FORUM TOPIC REACTION CONTROLS</b>\n"
        f"Group: <b>{html.escape(cfg.get('chat_title') or str(chat_id))}</b>\n\n"
        "Tap karke kisi bhi specific topic me reactions Mute/Unmute karo (ya group ke andar <code>/reactiontopic off</code> / <code>on</code> use karo):"
    )
    rows = []
    if not topics:
        text += "\n\nℹ️ Abhi koi forum topic record nahi hua hai. Jaise hi topics me messages aayenge, yahan auto-list ho jayenge."
    else:
        for tid, tname in topics[:16]:
            ico = "🔇" if tid in ignored else "🔊"
            rows.append([InlineKeyboardButton(f"{ico} {tname[:28]} (#{tid})", callback_data=f"srx:toptog:{chat_id}:{tid}")])
    rows.append([InlineKeyboardButton("⬅️ Back to Group", callback_data=f"srx:grp:{chat_id}")])
    return text, InlineKeyboardMarkup(rows)


# ==============================================================================
# COMMAND & CALLBACK HANDLERS
# ==============================================================================
async def reactions_studio_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or not user:
        return

    # 1. Private DM: Full Owner Control Studio
    if chat.type == "private":
        if not _is_owner(user.id):
            await message.reply_text("🔒 Yeh Smart AI Reactions Studio sirf Owner ke liye hai.")
            return
        text, kb = _build_home_view(0)
        await message.reply_text(text, parse_mode="HTML", reply_markup=kb)
        return

    # 2. Group: Smart Status Card + Quick Admin/Owner Controls (ELISHA_REACTIONS_ADMIN_V98)
    if chat.type in ("group", "supergroup"):
        register_group_seen(chat.id, chat.title)
        if not _is_owner(user.id):
            try:
                _cm98 = await context.bot.get_chat_member(chat.id, user.id)
                _st98 = str(getattr(getattr(_cm98, "status", ""), "value", getattr(_cm98, "status", ""))).lower().rsplit(".", 1)[-1]
                if _st98 not in ("creator", "owner", "administrator"):
                    return
            except Exception:
                return
        cfg = get_group_config(chat.id)
        bot_uname = getattr(context.bot, "username", None) or ""
        today_cnt = cfg["today_count"] if cfg.get("today_date") == datetime.now(IST).strftime("%Y-%m-%d") else 0
        vibe_lbl = VIBE_PRESETS.get(cfg["vibe"], VIBE_PRESETS["balanced"])["label"]
        text = (
            f"✨ <b>SMART AI REACTIONS • GROUP STATUS</b>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"⚡ <b>Status:</b> {'🟢 ON' if cfg['enabled'] else '🔴 OFF'}\n"
            f"🧠 <b>Engine:</b> {_ENGINE_LABELS.get(cfg['ai_mode'])}\n"
            f"🎯 <b>Occasional Rate:</b> {cfg['chance_pct']}% (Gap {cfg['min_gap_msgs']} msgs • CD {cfg['cooldown_sec']}s)\n"
            f"🎭 <b>Vibe:</b> {html.escape(vibe_lbl)}\n"
            f"📊 <b>Today:</b> {today_cnt} • <b>Total:</b> {cfg['total_reactions']}\n\n"
            "💡 <i>Full studio controls (frequency, vibe, palette, topics) DM me <code>/reactions</code> se manage karo!</i>"
        )
        rows = [[
            InlineKeyboardButton("🔴 Turn OFF" if cfg["enabled"] else "🟢 Turn ON", callback_data=f"srx:gtog:{chat.id}"),
            InlineKeyboardButton(f"🎯 {cfg['chance_pct']}% ↻", callback_data=f"srx:gfreq:{chat.id}"),
        ]]
        if bot_uname:
            rows.append([InlineKeyboardButton("⚙️ Open Full DM Studio", url=f"https://t.me/{bot_uname}?start=reactions")])
        await message.reply_text(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))


async def reaction_on_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or chat.type not in ("group", "supergroup") or not user:
        return
    if not _is_owner(user.id):
        return
    register_group_seen(chat.id, chat.title)
    cfg = update_group_config(chat.id, enabled=True, chat_title=chat.title or "")
    await message.reply_text(
        f"✨ <b>Smart AI Reactions ON!</b>\n"
        f"🧠 Engine: {_ENGINE_LABELS.get(cfg['ai_mode'])} • 🎯 Rate: <b>{cfg['chance_pct']}%</b> (Occasional, no spam)\n"
        f"⚙️ Customize karne ke liye DM me <code>/reactions</code> bhejo.",
        parse_mode="HTML",
    )


async def reaction_off_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or chat.type not in ("group", "supergroup") or not user:
        return
    if not _is_owner(user.id):
        return
    register_group_seen(chat.id, chat.title)
    update_group_config(chat.id, enabled=False, chat_title=chat.title or "")
    await message.reply_text("🔇 <b>Smart AI Reactions OFF</b> kar diye gaye hain is group ke liye.", parse_mode="HTML")


async def reaction_topic_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or chat.type not in ("group", "supergroup") or not user:
        return
    if not _is_owner(user.id):
        return
    if not getattr(chat, "is_forum", False) or not message.message_thread_id or int(message.message_thread_id) <= 1:
        await message.reply_text("ℹ️ Yeh command kisi specific forum topic ke andar chalao (`off` / `on`).")
        return
    tid = int(message.message_thread_id)
    register_group_seen(chat.id, chat.title, tid)
    arg = (context.args[0].lower() if context.args else "").strip()
    force = True if arg in ("off", "mute", "disable", "band") else (False if arg in ("on", "unmute", "enable", "chalu") else None)
    is_muted, _ = toggle_ignored_topic(chat.id, tid, force_ignore=force)
    if is_muted:
        await message.reply_text(f"🔇 Is forum topic (#{tid}) me Smart Reactions <b>OFF</b> kar diye.", parse_mode="HTML")
    else:
        await message.reply_text(f"🔊 Is forum topic (#{tid}) me Smart Reactions <b>ON</b> kar diye!", parse_mode="HTML")


async def reactions_studio_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    user = update.effective_user
    if not query or not user:
        return
    _data98 = query.data or ''
    if not _is_owner(user.id):
        _allowed98 = False
        if _data98.startswith(('srx:gtog:', 'srx:gfreq:')):
            try:
                _gcid98 = int(_data98.split(':')[2])
                _cm98 = await context.bot.get_chat_member(_gcid98, user.id)
                _st98 = str(getattr(getattr(_cm98, "status", ""), "value", getattr(_cm98, "status", ""))).lower().rsplit(".", 1)[-1]
                _allowed98 = _st98 in ("creator", "owner", "administrator")
            except Exception:
                _allowed98 = False
        if not _allowed98:
            await query.answer("🔒 Admin / Owner only.", show_alert=True)
            return

    data = query.data or ""
    parts = data.split(":")
    if len(parts) < 2 or parts[0] != "srx":
        return
    cmd = parts[1]

    if cmd == "noop":
        await query.answer()
        return

    try:
        if cmd == "home":
            page = int(parts[2]) if len(parts) > 2 else 0
            text, kb = _build_home_view(page)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer()
            return

        if cmd == "all":
            en = parts[2] == "1"
            n = set_all_groups_enabled(en)
            text, kb = _build_home_view(0)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer(f"{'🟢 Enabled' if en else '🔴 Disabled'} in {n} group(s)!")
            return

        cid = int(parts[2])

        if cmd == "grp":
            text, kb = _build_group_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer()
            return

        if cmd == "tog":
            cur = get_group_config(cid)
            update_group_config(cid, enabled=not cur["enabled"])
            text, kb = _build_group_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer("Status updated!")
            return

        if cmd == "gtog":
            cur = get_group_config(cid)
            new_cfg = update_group_config(cid, enabled=not cur["enabled"])
            vibe_lbl = VIBE_PRESETS.get(new_cfg["vibe"], VIBE_PRESETS["balanced"])["label"]
            today_cnt = new_cfg["today_count"] if new_cfg.get("today_date") == datetime.now(IST).strftime("%Y-%m-%d") else 0
            txt = (
                f"✨ <b>SMART AI REACTIONS • GROUP STATUS</b>\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"⚡ <b>Status:</b> {'🟢 ON' if new_cfg['enabled'] else '🔴 OFF'}\n"
                f"🧠 <b>Engine:</b> {_ENGINE_LABELS.get(new_cfg['ai_mode'])}\n"
                f"🎯 <b>Occasional Rate:</b> {new_cfg['chance_pct']}% (Gap {new_cfg['min_gap_msgs']} msgs • CD {new_cfg['cooldown_sec']}s)\n"
                f"🎭 <b>Vibe:</b> {html.escape(vibe_lbl)}\n"
                f"📊 <b>Today:</b> {today_cnt} • <b>Total:</b> {new_cfg['total_reactions']}"
            )
            kb = InlineKeyboardMarkup([[
                InlineKeyboardButton("🔴 Turn OFF" if new_cfg["enabled"] else "🟢 Turn ON", callback_data=f"srx:gtog:{cid}"),
                InlineKeyboardButton(f"🎯 {new_cfg['chance_pct']}% ↻", callback_data=f"srx:gfreq:{cid}"),
            ]])
            await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
            await query.answer("Updated!")
            return

        if cmd == "gfreq":
            cur = get_group_config(cid)
            steps = [10, 15, 22, 35, 50]
            nxt = steps[(steps.index(cur["chance_pct"]) + 1) % len(steps)] if cur["chance_pct"] in steps else 22
            new_cfg = update_group_config(cid, chance_pct=nxt)
            vibe_lbl = VIBE_PRESETS.get(new_cfg["vibe"], VIBE_PRESETS["balanced"])["label"]
            today_cnt = new_cfg["today_count"] if new_cfg.get("today_date") == datetime.now(IST).strftime("%Y-%m-%d") else 0
            txt = (
                f"✨ <b>SMART AI REACTIONS • GROUP STATUS</b>\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"⚡ <b>Status:</b> {'🟢 ON' if new_cfg['enabled'] else '🔴 OFF'}\n"
                f"🧠 <b>Engine:</b> {_ENGINE_LABELS.get(new_cfg['ai_mode'])}\n"
                f"🎯 <b>Occasional Rate:</b> {new_cfg['chance_pct']}% (Gap {new_cfg['min_gap_msgs']} msgs • CD {new_cfg['cooldown_sec']}s)\n"
                f"🎭 <b>Vibe:</b> {html.escape(vibe_lbl)}\n"
                f"📊 <b>Today:</b> {today_cnt} • <b>Total:</b> {new_cfg['total_reactions']}"
            )
            kb = InlineKeyboardMarkup([[
                InlineKeyboardButton("🔴 Turn OFF" if new_cfg["enabled"] else "🟢 Turn ON", callback_data=f"srx:gtog:{cid}"),
                InlineKeyboardButton(f"🎯 {new_cfg['chance_pct']}% ↻", callback_data=f"srx:gfreq:{cid}"),
            ]])
            await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
            await query.answer(f"Frequency set to {nxt}%!")
            return

        if cmd == "eng":
            cur = get_group_config(cid)
            order = ["hybrid", "smart_ai", "heuristic"]
            nxt = order[(order.index(cur["ai_mode"]) + 1) % len(order)] if cur["ai_mode"] in order else "hybrid"
            update_group_config(cid, ai_mode=nxt)
            text, kb = _build_group_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer(f"Engine: {_ENGINE_LABELS[nxt]}")
            return

        if cmd == "aud":
            cur = get_group_config(cid)
            order = ["all", "members", "admins"]
            nxt = order[(order.index(cur["audience"]) + 1) % len(order)] if cur["audience"] in order else "all"
            update_group_config(cid, audience=nxt)
            text, kb = _build_group_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer(f"Audience: {_AUDIENCE_LABELS[nxt]}")
            return

        if cmd == "own":
            cur = get_group_config(cid)
            update_group_config(cid, react_to_owner=not cur["react_to_owner"])
            text, kb = _build_group_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer("Owner reaction preference updated!")
            return

        if cmd == "dly":
            cur = get_group_config(cid)
            order = ["natural", "instant", "slow"]
            nxt = order[(order.index(cur["delay_mode"]) + 1) % len(order)] if cur["delay_mode"] in order else "natural"
            update_group_config(cid, delay_mode=nxt)
            text, kb = _build_group_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer(f"Delay: {_DELAY_LABELS[nxt]}")
            return

        if cmd == "pack":
            cur = get_group_config(cid)
            update_group_config(cid, use_custom_pack=not cur["use_custom_pack"])
            text, kb = _build_group_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer("Custom Emoji Pack toggled!")
            return

        if cmd == "freqmenu":
            text, kb = _build_freq_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer()
            return

        if cmd == "setfreq":
            val = int(parts[3])
            update_group_config(cid, chance_pct=val)
            text, kb = _build_freq_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer(f"Frequency set to {val}%!")
            return

        if cmd == "pacemenu":
            text, kb = _build_pacing_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer()
            return

        if cmd == "setgap":
            update_group_config(cid, min_gap_msgs=int(parts[3]))
            text, kb = _build_pacing_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer("Min message gap updated!")
            return

        if cmd == "setcd":
            update_group_config(cid, cooldown_sec=int(parts[3]))
            text, kb = _build_pacing_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer("Group cooldown updated!")
            return

        if cmd == "setucd":
            update_group_config(cid, user_cooldown_sec=int(parts[3]))
            text, kb = _build_pacing_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer("Per-user cooldown updated!")
            return

        if cmd == "vibemenu":
            text, kb = _build_vibe_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer()
            return

        if cmd == "setvibe":
            vk = parts[3]
            if vk in VIBE_PRESETS:
                update_group_config(cid, vibe=vk, allowed_emojis=list(VIBE_PRESETS[vk]["emojis"]))
            text, kb = _build_vibe_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer("Vibe preset applied!")
            return

        if cmd == "emojimenu":
            pg = int(parts[3]) if len(parts) > 3 else 0
            text, kb = _build_emoji_view(cid, pg)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer()
            return

        if cmd == "em":
            idx = int(parts[3])
            pg = int(parts[4]) if len(parts) > 4 else 0
            if 0 <= idx < len(TELEGRAM_VALID_REACTIONS):
                em = TELEGRAM_VALID_REACTIONS[idx]
                cur = get_group_config(cid)
                pool = list(cur["allowed_emojis"])
                if em in pool:
                    if len(pool) > 1:
                        pool.remove(em)
                else:
                    pool.append(em)
                update_group_config(cid, allowed_emojis=pool)
            text, kb = _build_emoji_view(cid, pg)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer()
            return

        if cmd == "emrst":
            pg = int(parts[3]) if len(parts) > 3 else 0
            cur = get_group_config(cid)
            update_group_config(cid, allowed_emojis=list(VIBE_PRESETS.get(cur["vibe"], VIBE_PRESETS["balanced"])["emojis"]))
            text, kb = _build_emoji_view(cid, pg)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer("Palette reset to vibe defaults!")
            return

        if cmd == "topics":
            text, kb = _build_topics_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer()
            return

        if cmd == "toptog":
            tid = int(parts[3])
            is_muted, _ = toggle_ignored_topic(cid, tid)
            text, kb = _build_topics_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer("🔇 Topic muted!" if is_muted else "🔊 Topic unmuted!")
            return

        if cmd == "rststat":
            reset_group_stats(cid)
            text, kb = _build_group_view(cid)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
            await query.answer("Stats reset!")
            return

    except Exception as exc:
        if "message is not modified" in str(exc).lower():
            await query.answer()
            return
        logger.exception("Smart reactions callback error")
        await query.answer("⚠️ Error updating setting.", show_alert=True)


def register_smart_reactions_pro(application) -> None:
    init_store()
    # /reactions in BOTH Private DM (Full Studio) and Groups (Quick Status Card)
    application.add_handler(
        CommandHandler(
            "reactions",
            reactions_studio_command,
            filters=filters.ChatType.PRIVATE | filters.ChatType.GROUPS,
        ),
        group=-4,
    )
    application.add_handler(
        CallbackQueryHandler(reactions_studio_callback, pattern=r"^srx:"),
        group=-4,
    )
    application.add_handler(
        CommandHandler("reactionon", reaction_on_command, filters=filters.ChatType.GROUPS),
        group=-4,
    )
    application.add_handler(
        CommandHandler("reactionoff", reaction_off_command, filters=filters.ChatType.GROUPS),
        group=-4,
    )
    application.add_handler(
        CommandHandler("reactiontopic", reaction_topic_command, filters=filters.ChatType.GROUPS),
        group=-4,
    )
    # Smart Occasional AI Reactions Watcher (replaces legacy group_eyes_reaction_handler cleanly!)
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & ~filters.COMMAND & ~filters.StatusUpdate.ALL,
            smart_group_reaction_handler,
        ),
        group=-5,
    )
    # ELISHA_ANIMATED_REACTIONS_V101: Register DM + Group Bot-Interaction Big Animated Reactions
    from app.services.animated_reactions_pro import register_animated_reactions_pro
    register_animated_reactions_pro(application)
    # ELISHA_PREMIUM_UI_V102: Global Premium Quotes, Emojis & 4-Color Smart Buttons
    from app.services.premium_ui_engine_v102 import register_premium_ui_v102
    register_premium_ui_v102(application)
    # ELISHA_DM_FORWARD_PRO_V104: Hinglish+English Group->DM Anonymous Copy Forwarder
    from app.services.dm_forward_pro import register_dm_forward_pro
    register_dm_forward_pro(application)
    # ELISHA_JOINREQ_INTEL_PRO_V106: Advanced Join Request Intel, Link Total Tracker & /linkstats
    from app.services.joinreq_intel_pro import register_joinreq_intel_pro
    register_joinreq_intel_pro(application)
    logger.info("Registered Elisha Smart AI Reactions Pro v2 + Animated Big Reactions v101.0.")

