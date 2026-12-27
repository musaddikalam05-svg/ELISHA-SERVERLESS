# -*- coding: utf-8 -*-
"""ELISHA Animated Big Reactions Pro (v101.0).

Triggers Telegram's full-burst animated reaction (`set_message_reaction(..., is_big=True)`)
across BOTH Private DMs and Groups whenever a user interacts with ELISHA:
- Private DM: commands (`/start`, `/help`, `/academy`, etc.) + occasional chat replies
- Groups/Supergroups: friendly bot commands, direct replies to ELISHA, or `@Elisha_m_bot` / "elisha" mentions

Smart Premium -> Normal Animated Engine:
- If Owner has configured Premium Custom Emoji packs (`/addemojipack`) and the chat allows
  custom emoji reactions, tries `ReactionTypeCustomEmoji(..., is_big=True)` FIRST.
- Otherwise (or if rejected by Telegram in that chat), automatically falls back to
  context-matched standard animated emojis (`❤️‍🔥`, `🎉`, `🔥`, `⚡`, `🤩`, `💯`, `🏆`, `🥰`, `🫡`, `👀`)
  with `is_big=True` so the full burst animation plays cleanly!

Tasteful Anti-Spam Pacing ("but jada nhi"):
- Enforces per-user AND per-chat/topic cooldowns + probability caps so chats never get spammed.
- Never reacts to destructive/moderation/secret commands (`/ban`, `/mute`, `/clear`, `/aikeyadd`, etc.).
- Zero DB migrations; persists atomically to `app/data/animated_reactions_config.json`.
"""
from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import random
import re
import time
from pathlib import Path
from typing import Any

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReactionTypeCustomEmoji,
    ReactionTypeEmoji,
    Update,
)
from telegram.error import BadRequest
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from app.config.owners import is_owner_user

logger = logging.getLogger("elisha.animated_reactions")

ROOT_DIR = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT_DIR / "app" / "data" / "animated_reactions_config.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "dm_enabled": True,
    "group_enabled": True,
    "prefer_premium": True,     # True = Premium Custom Emoji first -> Animated Standard fallback
    "intensity": "subtle",      # "ultra_rare" | "subtle" (default) | "lively"
    "total_bursts": 0,
    "premium_bursts": 0,
}

# Pacing profiles: (dm_cmd_cd, dm_chat_cd, dm_chat_prob, grp_chat_cd, grp_user_cd, grp_cmd_prob, grp_int_prob)
INTENSITY_PROFILES: dict[str, tuple[str, int, int, float, int, int, float, float]] = {
    "ultra_rare": ("🧊 Ultra Rare",    25, 120, 0.18, 75, 180, 0.40, 0.25),
    "subtle":     ("🌿 Subtle (Best)", 12,  65, 0.30, 35,  90, 0.65, 0.45),
    "lively":     ("⚡ Lively",         6,  30, 0.50, 18,  45, 0.85, 0.65),
}

# Commands that MUST NEVER get celebratory/animated reactions (moderation, cleanup, secrets, deletions)
EXCLUDED_COMMANDS: frozenset[str] = frozenset({
    "ban", "unban", "kick", "kickme", "mute", "unmute", "unmuteall", "chup", "unchup",
    "unblock", "warn", "unwarn", "warns", "clear", "delete", "deluser", "del_own_msgs",
    "delete_my_messages", "deleteown", "canceldeleteown", "topicdelete", "sblock",
    "sunblock", "sblocklist", "report", "approve", "unapprove", "leavegroup",
    "mutegroup", "unmutegroup", "restart", "aikeyadd", "aikeychange", "aikeydel",
    "vsimport", "cancel", "cancelreply", "addban", "delban", "cleanban", "setbanmute",
})

# High-energy animated emoji pools mapped by command / context (all 100% Telegram-valid reactions)
_CMD_EMOJI_MAP: dict[str, tuple[str, ...]] = {
    "start":         ("❤️‍🔥", "🎉", "🥰", "🤩"),
    "join":          ("🎉", "❤️‍🔥", "🤩", "🔥"),
    "help":          ("🎉", "⚡", "👀", "🫡"),
    "menu":          ("⚡", "🎉", "🔥", "🤩"),
    "academy":       ("🔥", "⚡", "🤩", "💯"),
    "app":           ("🔥", "⚡", "🤩", "💯"),
    "miniapp":       ("🔥", "⚡", "🤩", "💯"),
    "books":         ("🔥", "💯", "⚡", "🤩"),
    "find":          ("👀", "⚡", "🔥", "💯"),
    "yakeen":        ("🔥", "🏆", "💯", "⚡"),
    "rts":           ("🔥", "🏆", "💯", "⚡"),
    "countdown":     ("🔥", "⚡", "🏆", "🫡"),
    "neetdays":      ("🔥", "⚡", "🏆", "🫡"),
    "profile":       ("🏆", "💯", "🔥", "👏"),
    "richest":       ("🏆", "🔥", "💯", "🎉"),
    "sticker":       ("🤩", "🎉", "🔥", "⚡"),
    "stickerstudio": ("🤩", "🎉", "🔥", "⚡"),
    "packstudio":    ("🤩", "🎉", "🔥", "⚡"),
    "font":          ("🤩", "⚡", "🔥", "🎉"),
    "fonts":         ("🤩", "⚡", "🔥", "🎉"),
    "wh":            ("👀", "🔥", "🫡", "⚡"),
    "burn":          ("🔥", "👀", "⚡", "🫡"),
    "sendwh":        ("👀", "🔥", "🫡", "⚡"),
    "whisper":       ("👀", "🔥", "🫡", "⚡"),
    "reactions":     ("🎉", "❤️‍🔥", "🔥", "🤩"),
    "settings":      ("⚡", "🫡", "🔥"),
    "dashboard":     ("⚡", "🏆", "🔥"),
}

_DEFAULT_ANIM_POOL: tuple[str, ...] = ("❤️‍🔥", "🎉", "🔥", "⚡", "🤩", "💯", "🥰", "🫡", "👏", "👀")

_CTX_RULES: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"(?i)\b(thank\w*|thnx|shukriya|dhanyawad|love\s*you|pyaar|best\s*bot|awesome|amazing|nice|cute|sweet)\b|❤️|💖|🙏"), ("❤️‍🔥", "🥰", "❤️", "🤗")),
    (re.compile(r"(?i)\b(congrat\w*|mubarak|topper|selected|700\+|650\+|jeet|won|party|birthday|bday)\b|🏆|🎉"), ("🎉", "🏆", "🔥", "👏")),
    (re.compile(r"(?i)\b(haha+|hehe+|lmao|rofl|funny|joke|roast|pagal|mast)\b|😂|🤣"), ("🤣", "😁", "🔥", "⚡")),
    (re.compile(r"(?i)\b(neet|jee|ncert|physics|chem|bio|doubt|question|quiz|mock|test|formula|notes|study)\b"), ("💯", "🔥", "⚡", "🫡")),
    (re.compile(r"(?i)\b(hi+|hello+|hey+|hlo+|gm|gn|good\s*morning|good\s*night|namaste|salam|assalam)\b"), ("🥰", "❤️‍🔥", "🫡", "🎉")),
)

# Bounded in-memory pacing & chat-capability caches (zero RAM bloat!)
_CFG_CACHE: dict[str, Any] | None = None
_DM_USER_TS: dict[int, float] = {}
_GRP_CHAT_TS: dict[tuple[int, int], float] = {}
_GRP_USER_TS: dict[tuple[int, int], float] = {}
# chat_id -> expiry_ts where custom emoji reactions are known unsupported (avoids wasted retries)
_CUSTOM_UNSUPPORTED_UNTIL: dict[int, float] = {}
_CUSTOM_RETRY_TTL_SEC = 900.0
_BOT_USERNAME_CACHE: str = ""
_BOT_ID_CACHE: int = 0


def _load_cfg() -> dict[str, Any]:
    global _CFG_CACHE
    if _CFG_CACHE is not None:
        return _CFG_CACHE
    cfg = dict(DEFAULT_CONFIG)
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            cfg.update(raw)
    except Exception:
        pass
    if cfg.get("intensity") not in INTENSITY_PROFILES:
        cfg["intensity"] = "subtle"
    _CFG_CACHE = cfg
    return cfg


def _save_cfg(cfg: dict[str, Any]) -> None:
    global _CFG_CACHE
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, CONFIG_PATH)
    _CFG_CACHE = cfg
    try:
        import sync_state as _ss
        if hasattr(_ss, "request_instant_sync"):
            _ss.request_instant_sync("animated_reactions_config")
    except Exception:
        pass


def get_anim_config() -> dict[str, Any]:
    return dict(_load_cfg())


def update_anim_config(**kwargs: Any) -> dict[str, Any]:
    cfg = dict(_load_cfg())
    cfg.update(kwargs)
    _save_cfg(cfg)
    return cfg


def _pick_animated_emoji(cmd_name: str, text: str) -> list[str]:
    pool: list[str] = []
    if cmd_name and cmd_name in _CMD_EMOJI_MAP:
        opts = list(_CMD_EMOJI_MAP[cmd_name])
        random.shuffle(opts)
        pool.extend(opts)
    elif text:
        for pat, emojis in _CTX_RULES:
            if pat.search(text):
                opts = list(emojis)
                random.shuffle(opts)
                pool.extend(opts)
                break
    rest = list(_DEFAULT_ANIM_POOL)
    random.shuffle(rest)
    for e in rest:
        if e not in pool:
            pool.append(e)
    return pool[:6]


def _get_premium_custom_emoji_id() -> str | None:
    """Return a random Owner-imported Premium Custom Emoji ID if available & enabled."""
    try:
        from app.handlers.premium_pack_manager import random_custom_emoji_id
        ceid = random_custom_emoji_id()
        return str(ceid).strip() if ceid else None
    except Exception:
        return None


async def send_animated_reaction(
    bot: Any,
    chat_id: int,
    message_id: int,
    *,
    cmd_name: str = "",
    text: str = "",
    prefer_premium: bool = True,
    delay_sec: float = 0.0,
) -> tuple[bool, bool]:
    """Send a BIG animated reaction (`is_big=True`).

    Tries Premium Custom Emoji first (if Owner has added a pack & chat supports it),
    then seamlessly falls back to animated Standard Emoji (`is_big=True`).
    Returns `(ok, used_premium)`.
    """
    if delay_sec > 0:
        await asyncio.sleep(delay_sec)

    cid = int(chat_id)
    now = time.monotonic()

    # 1. Try Premium Custom Emoji first when configured & not cached-unsupported for this chat
    if prefer_premium and now >= _CUSTOM_UNSUPPORTED_UNTIL.get(cid, 0.0):
        ceid = _get_premium_custom_emoji_id()
        if ceid:
            try:
                await bot.set_message_reaction(
                    chat_id=cid,
                    message_id=int(message_id),
                    reaction=[ReactionTypeCustomEmoji(custom_emoji_id=ceid)],
                    is_big=True,
                )
                cfg = _load_cfg()
                cfg["total_bursts"] = int(cfg.get("total_bursts", 0)) + 1
                cfg["premium_bursts"] = int(cfg.get("premium_bursts", 0)) + 1
                _save_cfg(cfg)
                return True, True
            except Exception as exc:
                low = str(exc).lower()
                if any(k in low for k in ("message to react not found", "message_id_invalid", "chat not found")):
                    return False, False
                # Telegram blocks custom emoji reaction in non-premium/unboosted chat -> cache & fallback!
                _CUSTOM_UNSUPPORTED_UNTIL[cid] = now + _CUSTOM_RETRY_TTL_SEC
                logger.debug("Custom emoji big reaction fallback to standard in %s: %s", cid, exc)

    # 2. Animated Standard Emoji with `is_big=True` (guaranteed full burst animation!)
    bad_for_chat: set[str] = set()
    try:
        from app.services.smart_reactions_store import get_invalid_emojis_for_chat, mark_emoji_invalid_for_chat
        bad_for_chat = get_invalid_emojis_for_chat(cid)
    except Exception:
        mark_emoji_invalid_for_chat = None  # type: ignore[assignment]

    candidates = [e for e in _pick_animated_emoji(cmd_name, text) if e not in bad_for_chat]
    if not candidates:
        candidates = ["🔥", "🎉", "❤️", "👍"]

    for emoji in candidates[:5]:
        try:
            await bot.set_message_reaction(
                chat_id=cid,
                message_id=int(message_id),
                reaction=[ReactionTypeEmoji(emoji)],
                is_big=True,
            )
            cfg = _load_cfg()
            cfg["total_bursts"] = int(cfg.get("total_bursts", 0)) + 1
            _save_cfg(cfg)
            return True, False
        except Exception as exc:
            low = str(exc).lower()
            if "reaction_invalid" in low or "reactions_too_many" in low:
                if mark_emoji_invalid_for_chat is not None:
                    mark_emoji_invalid_for_chat(cid, emoji)
                continue
            if any(k in low for k in ("message to react not found", "message_id_invalid", "chat not found")):
                return False, False
            logger.debug("Animated reaction %s failed in %s: %s", emoji, cid, exc)
            return False, False
    return False, False


def _extract_command_info(text: str, bot_username: str) -> tuple[str, bool]:
    """Return `(cmd_name_lower, targets_other_bot)`. Empty cmd_name if not a slash command."""
    s = str(text or "").strip()
    if not s.startswith("/"):
        return "", False
    m = re.match(r"^/([a-zA-Z0-9_]{1,32})(?:@([a-zA-Z0-9_]{3,64}))?(?:\s|$)", s)
    if not m:
        return "", False
    cmd = m.group(1).lower()
    mention = (m.group(2) or "").lower()
    if mention and bot_username and mention != bot_username.lower():
        return cmd, True
    return cmd, False


def _is_group_bot_interaction(
    message: Any,
    text: str,
    bot_id: int,
    bot_username: str,
) -> tuple[bool, str, str]:
    """Check if a group message actually interacts with ELISHA.

    Returns `(should_consider, kind, cmd_name)` where kind is `'cmd' | 'reply' | 'mention' | ''`.
    """
    cmd, other_bot = _extract_command_info(text, bot_username)
    if cmd:
        if other_bot or cmd in EXCLUDED_COMMANDS:
            return False, "", ""
        return True, "cmd", cmd

    # Direct reply to ELISHA's own message (ignoring forum topic creation root pseudo-reply!)
    rep = getattr(message, "reply_to_message", None)
    if rep is not None and getattr(rep, "forum_topic_created", None) is None:
        rep_from = getattr(rep, "from_user", None)
        if rep_from is not None and bot_id and int(getattr(rep_from, "id", 0) or 0) == bot_id:
            return True, "reply", ""

    # Explicit @bot_username mention or calling "elisha" directly
    low = text.lower()
    if bot_username and f"@{bot_username.lower()}" in low:
        return True, "mention", ""
    if re.search(r"(?i)\belisha\b", low):
        return True, "mention", ""

    return False, "", ""


def _trim_cache(d: dict, now: float, max_size: int = 4000, max_age: float = 3600.0) -> None:
    if len(d) > max_size:
        cutoff = now - max_age
        for k in [k for k, v in list(d.items()) if v < cutoff]:
            d.pop(k, None)


async def animated_interaction_watcher(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Non-blocking watcher (group=-152): adds tasteful big animated reactions on DM & Group bot interactions."""
    global _BOT_USERNAME_CACHE, _BOT_ID_CACHE

    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user or user.is_bot:
        return

    cfg = _load_cfg()
    if not cfg.get("enabled", True):
        return

    ctype = str(getattr(chat, "type", "") or "").lower()
    is_private = ctype.endswith("private")
    is_group = ctype in ("group", "supergroup") or ctype.endswith(("group", "supergroup"))
    if not is_private and not is_group:
        return
    if is_private and not cfg.get("dm_enabled", True):
        return
    if is_group and not cfg.get("group_enabled", True):
        return

    if not _BOT_USERNAME_CACHE or not _BOT_ID_CACHE:
        _BOT_USERNAME_CACHE = str(getattr(context.bot, "username", "") or "").strip().lstrip("@")
        _BOT_ID_CACHE = int(getattr(context.bot, "id", 0) or 0)

    text = (msg.text or msg.caption or "").strip()
    now = time.monotonic()
    _, dm_cmd_cd, dm_chat_cd, dm_chat_prob, grp_chat_cd, grp_user_cd, grp_cmd_prob, grp_int_prob = (
        INTENSITY_PROFILES.get(cfg.get("intensity", "subtle"), INTENSITY_PROFILES["subtle"])
    )

    uid = int(user.id)
    cid = int(chat.id)
    cmd_name = ""

    if is_private:
        cmd, other_bot = _extract_command_info(text, _BOT_USERNAME_CACHE)
        if cmd:
            if other_bot or cmd in EXCLUDED_COMMANDS:
                return
            last_u = _DM_USER_TS.get(uid, 0.0)
            if (now - last_u) < dm_cmd_cd:
                return
            # `/start` & `/help` ALWAYS pop nicely like the demo video; other DM commands use 80% chance
            if cmd not in ("start", "help", "academy") and random.random() > 0.80:
                return
            cmd_name = cmd
        else:
            if len(text) < 2:
                return
            last_u = _DM_USER_TS.get(uid, 0.0)
            if (now - last_u) < dm_chat_cd:
                return
            if random.random() > dm_chat_prob:
                return
        _DM_USER_TS[uid] = now
        _trim_cache(_DM_USER_TS, now)
        delay = random.uniform(0.15, 0.55)
    else:
        # Group / Supergroup — react ONLY on actual bot interaction (command / reply to bot / mention)
        ok_int, kind, cmd_name = _is_group_bot_interaction(msg, text, _BOT_ID_CACHE, _BOT_USERNAME_CACHE)
        if not ok_int:
            return

        # Respect ignored forum topics configured in /reactions
        tid = int(getattr(msg, "message_thread_id", None) or 0) if getattr(chat, "is_forum", False) else 0
        try:
            from app.services.smart_reactions_store import get_group_config
            gcfg = get_group_config(cid)
            if tid and tid in (gcfg.get("ignored_topics") or []):
                return
        except Exception:
            pass

        # Respect Total Silence if active
        try:
            from app.handlers.total_silence import _TOTAL_SILENCE_CACHE
            if _TOTAL_SILENCE_CACHE.get(cid, False) and not is_owner_user(uid):
                return
        except Exception:
            pass

        chat_key = (cid, tid)
        user_key = (cid, uid)
        if (now - _GRP_CHAT_TS.get(chat_key, 0.0)) < grp_chat_cd:
            return
        if (now - _GRP_USER_TS.get(user_key, 0.0)) < grp_user_cd:
            return

        prob = grp_cmd_prob if kind == "cmd" else grp_int_prob
        if random.random() > prob:
            return

        _GRP_CHAT_TS[chat_key] = now
        _GRP_USER_TS[user_key] = now
        _trim_cache(_GRP_CHAT_TS, now)
        _trim_cache(_GRP_USER_TS, now)
        delay = random.uniform(0.35, 1.1)

    # Fire-and-forget background task (zero latency added to command execution!)
    try:
        context.application.create_task(
            send_animated_reaction(
                context.bot,
                cid,
                int(msg.message_id),
                cmd_name=cmd_name,
                text=text,
                prefer_premium=bool(cfg.get("prefer_premium", True)),
                delay_sec=delay,
            ),
            update=update,
            name=f"elisha-anim-rx-{cid}-{msg.message_id}",
        )
    except Exception:
        asyncio.create_task(
            send_animated_reaction(
                context.bot,
                cid,
                int(msg.message_id),
                cmd_name=cmd_name,
                text=text,
                prefer_premium=bool(cfg.get("prefer_premium", True)),
                delay_sec=delay,
            )
        )


# ==============================================================================
# OWNER CONTROL PANEL (`arx:` callbacks + `/animreact` command)
# ==============================================================================

def build_anim_reactions_panel() -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_anim_config()
    en = bool(cfg.get("enabled", True))
    dm_on = bool(cfg.get("dm_enabled", True))
    grp_on = bool(cfg.get("group_enabled", True))
    pref_p = bool(cfg.get("prefer_premium", True))
    inten = str(cfg.get("intensity", "subtle"))
    inten_lbl = INTENSITY_PROFILES.get(inten, INTENSITY_PROFILES["subtle"])[0]
    has_pack = bool(_get_premium_custom_emoji_id())

    text = (
        "✨ <b>ANIMATED BIG REACTIONS PRO (v101.0)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"⚡ <b>Master Status:</b> {'🟢 ON' if en else '🔴 OFF'}\n"
        f"💬 <b>Private DM Bursts:</b> {'🟢 ON' if dm_on else '🔴 OFF'}\n"
        f"👥 <b>Group Bot Interactions:</b> {'🟢 ON' if grp_on else '🔴 OFF'}\n"
        f"💎 <b>Emoji Mode:</b> {'Premium First → Animated Fallback' if pref_p else 'Standard Animated Only'}\n"
        f"📦 <b>Premium Pack Detected:</b> {'✅ Yes (/mypacks)' if has_pack else '⚪ None (Auto Animated Standard)'}\n"
        f"🎚️ <b>Pacing (Anti-Spam):</b> <b>{html.escape(inten_lbl)}</b>\n"
        f"📊 <b>Stats:</b> Total <b>{int(cfg.get('total_bursts', 0))}</b> · Premium <b>{int(cfg.get('premium_bursts', 0))}</b>\n\n"
        "<i>DM commands, Group commands, bot replies &amp; @Elisha mentions par tasteful big burst animation chalega (cooldown ke saath, spam nahi).</i>"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔴 Turn OFF" if en else "🟢 Turn ON", callback_data="arx:tog:enabled")],
        [
            InlineKeyboardButton(f"💬 DM: {'ON' if dm_on else 'OFF'}", callback_data="arx:tog:dm_enabled"),
            InlineKeyboardButton(f"👥 Groups: {'ON' if grp_on else 'OFF'}", callback_data="arx:tog:group_enabled"),
        ],
        [
            InlineKeyboardButton(
                f"💎 Mode: {'Auto Premium' if pref_p else 'Standard'}",
                callback_data="arx:tog:prefer_premium",
            ),
            InlineKeyboardButton(f"🎚️ {inten_lbl}", callback_data="arx:cycle:intensity"),
        ],
        [InlineKeyboardButton("⬅️ Back to /reactions Studio", callback_data="srx:home:0")],
    ])
    return text, kb


async def animreact_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    if not user or not msg or not is_owner_user(user.id):
        return
    txt, kb = build_anim_reactions_panel()
    await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb)


async def anim_reactions_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not q.data or not q.data.startswith("arx:"):
        return
    if not is_owner_user(user.id):
        await q.answer("🔒 Owner-only control.", show_alert=True)
        return

    parts = q.data.split(":")
    act = parts[1] if len(parts) > 1 else ""
    key = parts[2] if len(parts) > 2 else ""

    if act == "open":
        await q.answer()
    elif act == "tog" and key in ("enabled", "dm_enabled", "group_enabled", "prefer_premium"):
        cur = get_anim_config()
        nv = not bool(cur.get(key, True))
        update_anim_config(**{key: nv})
        if key == "prefer_premium" and nv:
            _CUSTOM_UNSUPPORTED_UNTIL.clear()
        await q.answer(f"Updated: {'🟢 ON' if nv else '🔴 OFF'}")
    elif act == "cycle" and key == "intensity":
        order = ("ultra_rare", "subtle", "lively")
        cur = str(get_anim_config().get("intensity", "subtle"))
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "subtle"
        update_anim_config(intensity=nxt)
        await q.answer(f"Pacing: {INTENSITY_PROFILES[nxt][0]}")
    else:
        await q.answer()
        return

    txt, kb = build_anim_reactions_panel()
    try:
        await q.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            raise


def register_animated_reactions_pro(application) -> None:
    _load_cfg()
    application.add_handler(
        CommandHandler("animreact", animreact_command, filters=filters.ChatType.PRIVATE),
        group=-152,
    )
    application.add_handler(
        CallbackQueryHandler(anim_reactions_callback, pattern=r"^arx:"),
        group=-152,
    )
    application.add_handler(
        MessageHandler(
            (filters.ChatType.PRIVATE | filters.ChatType.GROUPS) & ~filters.StatusUpdate.ALL,
            animated_interaction_watcher,
        ),
        group=-152,
    )
    logger.info("Registered ELISHA Animated Big Reactions Pro (v101.0 — DM + Group Interactions · Premium Auto-Fallback).")
