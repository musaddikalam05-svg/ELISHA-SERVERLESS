# -*- coding: utf-8 -*-
"""ELISHA Group-to-DM Anonymous Forwarder Pro (v104.1).

Lets members (or Owner/Admins per `/dmfwd` setting) reply to ANY group message and say naturally
in Hinglish OR English:
  • English : "Elisha forward this to my dm", "Elisha send this to my dm", "Elisha dm me this",
              "Elisha save this to my inbox", "Elisha copy this privately"
  • Hinglish: "Elisha isko mere dm me bhejo", "Elisha ye mere dm me forward karo",
              "Elisha mujhe dm me bhej do", "Elisha mere dm par send kar de",
              "Elisha isko personal me bhejo"
  • Commands: `/todm`, `/savetodm`, `/dmthis` (when replying to a message in a group)

Privacy & UX Highlights:
- 100% SENDER HIDDEN: Uses Telegram `copy_message` / `copy_messages` (NEVER `forward_message`),
  so the original sender's name, username, user ID, and "Forwarded from" header are completely hidden!
  Message arrives in the requester's DM directly from ELISHA.
- Full Media & Album Support: Text, Photos, Videos, PDFs/Documents, Voice, Audio, Stickers,
  GIFs, Video Notes, Multi-Photo Albums (via passive ring buffer), plus sender-free Poll fallback.
- Zero-Friction Deep-Link Delivery: If the user hasn't started ELISHA in DM yet, shows a 1-tap
  `📩 Start DM & Receive` button (`/start dmfwd_<token>`) that auto-delivers the exact hidden-sender
  message as soon as they tap Start!
- Clean Groups: Sends a brief confirmation (auto-deleted after 10s) and reacts with `🫡`.
- Owner Control Panel: `/dmfwd` (Owner-only via `app.config.owners.is_owner_user`).
"""
from __future__ import annotations

import asyncio
import contextlib
import html
import inspect
import json
import logging
import os
import re
import secrets
import time
from collections import deque
from pathlib import Path
from typing import Any

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReactionTypeEmoji,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, TelegramError
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.config.owners import is_owner_user

logger = logging.getLogger("elisha.dm_forward_pro")

ROOT_DIR = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT_DIR / "app" / "data" / "dm_forward_pro_config.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "access_mode": "everyone",     # "owner" | "admins_approved" | "everyone" | "approved_only"
    "auto_del_confirm": True,      # Auto-delete group confirmation msg after 10s
    "auto_del_trigger": False,     # Optional: also delete user's trigger message
    "show_group_header": False,    # Optional: show group title (NEVER sender ID/name!)
    "protect_content": False,      # Optional: disable forwarding/saving inside DM
    "total_forwarded": 0,
}

ACCESS_ORDER: tuple[str, ...] = ("owner", "admins_approved", "everyone", "approved_only")

ACCESS_LABELS: dict[str, str] = {
    "owner": "👑 Only Owner",
    "admins_approved": "🛡️ Admins + Approved",
    "everyone": "👥 All Members",
    "approved_only": "⭐ Only Approved Members",
}

ACCESS_SHORT_LABELS: dict[str, str] = {
    "owner": "Only Owner",
    "admins_approved": "Admins + Approved",
    "everyone": "All Members",
    "approved_only": "Only Approved",
}

_CFG_CACHE: dict[str, Any] | None = None
_BOT_USERNAME_CACHE: str = ""

# Rate-limit state: user_id -> deque[timestamps]
_USER_RATE: dict[int, deque[float]] = {}
_RATE_MIN_GAP_SEC = 2.5
_RATE_WINDOW_SEC = 3600.0
_RATE_MAX_PER_HOUR = 35

# Pending deep-link deliveries (when user hasn't started bot DM yet): token -> dict
_PENDING_DM: dict[str, dict[str, Any]] = {}
_PENDING_TTL_SEC = 900.0  # 15 minutes

# Passive album tracker: (chat_id, media_group_id) -> {"ids": [msg_id, ...], "ts": float}
_ALBUM_CACHE: dict[tuple[int, str], dict[str, Any]] = {}
_ALBUM_MAX_ENTRIES = 300

# Admin status short cache: (chat_id, user_id) -> (expiry, is_admin)
_ADMIN_CACHE: dict[tuple[int, int], tuple[float, bool]] = {}
_APPROVED_CACHE: dict[tuple[int, int], tuple[float, bool]] = {}


# ==============================================================================
# CONFIG PERSISTENCE (0ms RAM CACHE + ATOMIC JSON WRITE + CLOUD SYNC)
# ==============================================================================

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
    if cfg.get("access_mode") == "admins":
        cfg["access_mode"] = "admins_approved"
    if cfg.get("access_mode") not in ACCESS_LABELS:
        cfg["access_mode"] = "everyone"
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
            _ss.request_instant_sync("dm_forward_pro")
    except Exception:
        pass


def get_dmfwd_config() -> dict[str, Any]:
    return dict(_load_cfg())


def update_dmfwd_config(**kwargs: Any) -> dict[str, Any]:
    cfg = dict(_load_cfg())
    cfg.update(kwargs)
    _save_cfg(cfg)
    return cfg


# ==============================================================================
# NATURAL LANGUAGE TRIGGER MATCHER (HINGLISH + ENGLISH BOTH — ZERO FALSE POSITIVES!)
# ==============================================================================

_NAME_RE = re.compile(r"(?i)(?:^|[\s,.:;!?@])(?:elisha|elisa|elisha_m_bot)(?:$|[\s,.:;!?])")

# Destination cues: DM / inbox / private / personal
_DEST_DM_RE = re.compile(
    r"(?i)\b(?:"
    r"dm|d\.m\.|pm|inbox|private(?:ly)?|personal(?:ly)?|"
    r"mere\s+dm|my\s+dm|mujhe\s+dm|mujhko\s+dm|muze\s+dm|apne\s+dm|"
    r"mere\s+inbox|my\s+inbox|mere\s+personal|mere\s+private"
    r")\b"
)

# Action cues: English + Hinglish verbs for forwarding/sending/saving a message
_ACTION_FWD_RE = re.compile(
    r"(?i)\b(?:"
    # English actions
    r"forward|fwd|send|sent|save|copy|share|deliver|drop|pass|push|give|transfer|"
    r"dm\s+me|dm\s+this|dm\s+it|dm\s+kar|dm\s+kr|dm\s+krdo|dm\s+kardo|dm\s+karo|dm\s+de|"
    r"pm\s+me|pm\s+this|inbox\s+me|"
    # Hinglish actions
    r"bhej(?:o|na|de|do|dena|diyo|dijiye|dijie)?|"
    r"bhejde|bhejdo|bhejdena|bhejdo|bhj(?:o|de|do)?|"
    r"fwd\s*kar(?:o|do|de)?|send\s*kar(?:o|do|de)?|save\s*kar(?:o|do|de)?|"
    r"dal\s*do|daal\s*do|dalde|daalde|pohcha|pahucha"
    r")\b"
)

# Negative question/complaint filter (avoid firing on "Elisha tum dm me reply kyu nahi karti?")
_NEGATIVE_NOISE_RE = re.compile(
    r"(?i)\b(?:"
    r"kyu\s+nahi|kyun\s+nahi|why\s+(?:not|don't|aren't|didn't)|"
    r"reply\s+kyu|reply\s+kyun|check\s+kar(?:o)?\s+dm|dm\s+check|"
    r"mat\s+bhej|don't\s+send|dont\s+send|don't\s+forward|stop\s+dm"
    r")\b"
)


def is_dm_forward_trigger(text: str, *, bot_username: str = "") -> bool:
    """Return True if `text` is a natural Hinglish/English request asking ELISHA to send/forward a msg to user's DM."""
    s = str(text or "").strip()
    if len(s) < 8 or len(s) > 220:
        return False

    # 1. Must explicitly address ELISHA (or @bot_username)
    addressed = bool(_NAME_RE.search(s))
    if not addressed and bot_username:
        bu = bot_username.strip().lstrip("@").lower()
        if bu and f"@{bu}" in s.lower():
            addressed = True
    if not addressed:
        return False

    # 2. Must not be a negative complaint / question about DM
    if _NEGATIVE_NOISE_RE.search(s):
        return False

    # 3. Must contain BOTH a DM/private destination cue AND a forward/send/save action cue
    return bool(_DEST_DM_RE.search(s) and _ACTION_FWD_RE.search(s))


# ==============================================================================
# ACCESS, RATE-LIMIT & ALBUM HELPERS
# ==============================================================================

async def _is_group_admin(bot: Any, chat_id: int, user_id: int) -> bool:
    now = time.monotonic()
    ck = (int(chat_id), int(user_id))
    cached = _ADMIN_CACHE.get(ck)
    if cached and now < cached[0]:
        return cached[1]
    ok = False
    try:
        m = await bot.get_chat_member(int(chat_id), int(user_id))
        ok = str(getattr(m, "status", "")).lower() in ("creator", "administrator")
    except Exception:
        ok = False
    _ADMIN_CACHE[ck] = (now + 60.0, ok)
    if len(_ADMIN_CACHE) > 2000:
        _ADMIN_CACHE.clear()
    return ok


async def _is_approved_member(chat_id: int, user_id: int) -> bool:
    """Check ELISHA `/approve` status via `app.services.approved_members` (supports async & sync, 30s cached)."""
    now = time.monotonic()
    ck = (int(chat_id), int(user_id))
    cached = _APPROVED_CACHE.get(ck)
    if cached and now < cached[0]:
        return cached[1]

    ok = False
    try:
        from app.services import approved_members as _am
        for fn_name in ("is_user_approved", "is_approved_member", "is_approved", "is_member_approved"):
            fn = getattr(_am, fn_name, None)
            if callable(fn):
                res = fn(int(chat_id), int(user_id))
                if inspect.isawaitable(res):
                    res = await res
                ok = bool(res)
                break
    except Exception as exc:
        logger.debug("approved_members lookup note chat=%s user=%s: %s", chat_id, user_id, exc)
        ok = False

    _APPROVED_CACHE[ck] = (now + 30.0, ok)
    if len(_APPROVED_CACHE) > 2000:
        _APPROVED_CACHE.clear()
    return ok


async def _can_use_dmfwd(bot: Any, chat_id: int, user_id: int) -> bool:
    """Enforce the 4 DM-controlled access modes:
    - owner           : Only Bot Owner
    - admins_approved : Group Admins + Approved Members (+ Owner)
    - everyone        : All Members
    - approved_only   : Only Approved Members (+ Owner)
    """
    if is_owner_user(user_id):
        return True
    mode = str(_load_cfg().get("access_mode", "everyone"))
    if mode == "everyone":
        return True
    if mode == "owner":
        return False
    if mode == "approved_only":
        return await _is_approved_member(chat_id, user_id)
    if mode == "admins_approved":
        if await _is_approved_member(chat_id, user_id):
            return True
        return await _is_group_admin(bot, chat_id, user_id)
    return False


def _check_rate_limit(user_id: int) -> tuple[bool, int]:
    """Return `(allowed, wait_seconds)`."""
    if is_owner_user(user_id):
        return True, 0
    now = time.monotonic()
    dq = _USER_RATE.setdefault(int(user_id), deque())
    while dq and (now - dq[0]) > _RATE_WINDOW_SEC:
        dq.popleft()
    if dq and (now - dq[-1]) < _RATE_MIN_GAP_SEC:
        return False, max(1, int(_RATE_MIN_GAP_SEC - (now - dq[-1]) + 1))
    if len(dq) >= _RATE_MAX_PER_HOUR:
        return False, max(5, int(_RATE_WINDOW_SEC - (now - dq[0])))
    dq.append(now)
    if len(_USER_RATE) > 4000:
        _USER_RATE.clear()
    return True, 0


def _prune_pending_and_albums(now: float) -> None:
    for k in [k for k, v in list(_PENDING_DM.items()) if (now - float(v.get("ts", 0))) > _PENDING_TTL_SEC]:
        _PENDING_DM.pop(k, None)
    if len(_PENDING_DM) > 1000:
        _PENDING_DM.clear()
    if len(_ALBUM_CACHE) > _ALBUM_MAX_ENTRIES:
        cutoff = now - 1800.0
        for k in [k for k, v in list(_ALBUM_CACHE.items()) if float(v.get("ts", 0)) < cutoff]:
            _ALBUM_CACHE.pop(k, None)


async def _auto_delete_later(bot: Any, chat_id: int, message_id: int, delay: float = 10.0) -> None:
    await asyncio.sleep(delay)
    with contextlib.suppress(Exception):
        await bot.delete_message(chat_id=chat_id, message_id=message_id)


# ==============================================================================
# CORE ANONYMOUS COPY ENGINE (100% SENDER ID & NAME HIDDEN!)
# ==============================================================================

async def _deliver_hidden_copy_to_dm(
    bot: Any,
    *,
    dest_user_id: int,
    from_chat_id: int,
    message_ids: list[int],
    source_msg: Any | None = None,
    group_title: str = "",
) -> bool:
    """Copy message(s) cleanly into `dest_user_id`'s DM with ZERO sender identity / forward tag.

    Raises `Forbidden` or `BadRequest` (chat not found / initiate) if user hasn't started DM yet!
    """
    cfg = _load_cfg()
    protect = bool(cfg.get("protect_content", False))

    if cfg.get("show_group_header", False) and group_title:
        await bot.send_message(
            chat_id=int(dest_user_id),
            text=f"📩 <b>Saved from {html.escape(group_title[:60])}</b> <i>(Sender hidden)</i>",
            parse_mode=ParseMode.HTML,
        )

    ids_sorted = sorted({int(x) for x in message_ids if int(x) > 0})[:10]
    if not ids_sorted:
        return False

    # Multi-photo Album copy (zero forward headers!)
    if len(ids_sorted) > 1 and hasattr(bot, "copy_messages"):
        try:
            await bot.copy_messages(
                chat_id=int(dest_user_id),
                from_chat_id=int(from_chat_id),
                message_ids=ids_sorted,
                protect_content=protect,
            )
            return True
        except Forbidden:
            raise
        except BadRequest as exc:
            low = str(exc).lower()
            if any(k in low for k in ("chat not found", "initiate conversation", "can't initiate", "bot was blocked", "user is deactivated")):
                raise
            # Fall through to single-message copy loop

    sent_any = False
    for mid in ids_sorted:
        try:
            await bot.copy_message(
                chat_id=int(dest_user_id),
                from_chat_id=int(from_chat_id),
                message_id=mid,
                protect_content=protect,
            )
            sent_any = True
        except Forbidden:
            raise
        except BadRequest as exc:
            low = str(exc).lower()
            if any(k in low for k in ("chat not found", "initiate conversation", "can't initiate", "bot was blocked", "user is deactivated")):
                raise
            # Special fallback for non-copyable messages (e.g. Polls or special service cards) — ZERO sender info!
            if source_msg is not None and int(getattr(source_msg, "message_id", 0) or 0) == mid:
                poll = getattr(source_msg, "poll", None)
                if poll is not None:
                    q_txt = html.escape(str(getattr(poll, "question", "") or "Poll"))
                    opts = getattr(poll, "options", None) or []
                    opt_lines = "\n".join(f"• {html.escape(str(getattr(o, 'text', o)))}" for o in opts)
                    await bot.send_message(
                        chat_id=int(dest_user_id),
                        text=f"📊 <b>{q_txt}</b>\n\n{opt_lines}",
                        parse_mode=ParseMode.HTML,
                        protect_content=protect,
                    )
                    sent_any = True
                    continue
                raw_t = getattr(source_msg, "text", None) or getattr(source_msg, "caption", None)
                if raw_t:
                    await bot.send_message(
                        chat_id=int(dest_user_id),
                        text=str(raw_t)[:4000],
                        protect_content=protect,
                    )
                    sent_any = True
                    continue
            logger.debug("copy_message skipped mid=%s from=%s: %s", mid, from_chat_id, exc)
    return sent_any


async def _execute_group_to_dm_forward(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    global _BOT_USERNAME_CACHE
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user or user.is_bot:
        return
    if str(getattr(chat, "type", "")).lower() not in ("group", "supergroup"):
        return

    cfg = _load_cfg()
    if not cfg.get("enabled", True):
        return

    if not await _can_use_dmfwd(context.bot, int(chat.id), int(user.id)):
        return

    # Resolve replied target message (ignoring forum topic creation root pseudo-reply!)
    target = getattr(msg, "reply_to_message", None)
    if target is not None and getattr(target, "forum_topic_created", None) is not None:
        target = None

    if target is None:
        hint = await msg.reply_text(
            "👆 Jis message ko DM me chahiye, uspe <b>Reply</b> karke likho:\n"
            "<code>Elisha isko mere DM me bhejo</code> ya <code>/todm</code>",
            parse_mode=ParseMode.HTML,
        )
        if cfg.get("auto_del_confirm", True):
            asyncio.create_task(_auto_delete_later(context.bot, chat.id, hint.message_id, 9.0))
        return

    ok_rate, wait_s = _check_rate_limit(int(user.id))
    if not ok_rate:
        warn_m = await msg.reply_text(f"⏳ Thoda ruk jao ({wait_s}s) phir try karo.")
        asyncio.create_task(_auto_delete_later(context.bot, chat.id, warn_m.message_id, 5.0))
        return

    if not _BOT_USERNAME_CACHE:
        _BOT_USERNAME_CACHE = str(getattr(context.bot, "username", "") or "Elisha_m_bot").strip().lstrip("@")

    # Gather single message or full album IDs if tracked
    mgid = getattr(target, "media_group_id", None)
    if mgid and (int(chat.id), str(mgid)) in _ALBUM_CACHE:
        msg_ids = list(_ALBUM_CACHE[(int(chat.id), str(mgid))]["ids"])
        if int(target.message_id) not in msg_ids:
            msg_ids.append(int(target.message_id))
    else:
        msg_ids = [int(target.message_id)]

    g_title = str(getattr(chat, "title", "") or "Group")

    try:
        ok = await _deliver_hidden_copy_to_dm(
            context.bot,
            dest_user_id=int(user.id),
            from_chat_id=int(chat.id),
            message_ids=msg_ids,
            source_msg=target,
            group_title=g_title,
        )
    except (Forbidden, BadRequest) as exc:
        low = str(exc).lower()
        needs_dm_start = isinstance(exc, Forbidden) or any(
            k in low for k in ("chat not found", "initiate conversation", "can't initiate", "bot was blocked")
        )
        if not needs_dm_start:
            err_m = await msg.reply_text("⚠️ Ye message DM me copy nahi ho paya (restricted ya unsupported content).")
            if cfg.get("auto_del_confirm", True):
                asyncio.create_task(_auto_delete_later(context.bot, chat.id, err_m.message_id, 8.0))
            return

        # Zero-Friction Deep-Link Auto-Delivery!
        now = time.monotonic()
        _prune_pending_and_albums(now)
        tok = secrets.token_urlsafe(7)
        _PENDING_DM[tok] = {
            "from_chat_id": int(chat.id),
            "msg_ids": msg_ids,
            "user_id": int(user.id),
            "group_title": g_title,
            "ts": now,
        }
        deep_url = f"https://t.me/{_BOT_USERNAME_CACHE}?start=dmfwd_{tok}"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("📩 Start DM & Receive", url=deep_url)]])
        prompt_m = await msg.reply_text(
            "📩 <b>Pehle ELISHA ko DM me Start karo!</b>\n"
            "Niche button dabate hi ye message <b>bina sender ID/name</b> ke aapke DM me aa jayega.",
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
        )
        if cfg.get("auto_del_confirm", True):
            asyncio.create_task(_auto_delete_later(context.bot, chat.id, prompt_m.message_id, 25.0))
        return
    except Exception as exc:
        logger.warning("DM forward error in chat=%s user=%s: %s", chat.id, user.id, exc)
        return

    if not ok:
        fail_m = await msg.reply_text("⚠️ Ye message DM me copy nahi ho paya.")
        if cfg.get("auto_del_confirm", True):
            asyncio.create_task(_auto_delete_later(context.bot, chat.id, fail_m.message_id, 8.0))
        return

    # Increment stat
    cfg["total_forwarded"] = int(cfg.get("total_forwarded", 0)) + 1
    _save_cfg(cfg)

    # Subtle reaction on trigger message + auto-cleaning group confirmation
    with contextlib.suppress(Exception):
        await context.bot.set_message_reaction(
            chat_id=chat.id,
            message_id=msg.message_id,
            reaction=[ReactionTypeEmoji("🫡")],
        )

    dm_url = f"https://t.me/{_BOT_USERNAME_CACHE}"
    cnt_txt = f" ({len(msg_ids)} items)" if len(msg_ids) > 1 else ""
    conf = await msg.reply_text(
        f"📩 <b>Sent to your DM{cnt_txt}!</b> <i>(Sender hidden)</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("💬 Open DM", url=dm_url)]]),
    )
    if cfg.get("auto_del_confirm", True):
        asyncio.create_task(_auto_delete_later(context.bot, chat.id, conf.message_id, 10.0))
    if cfg.get("auto_del_trigger", False):
        asyncio.create_task(_auto_delete_later(context.bot, chat.id, msg.message_id, 2.0))


# ==============================================================================
# HANDLERS (PASSIVE ALBUM TRACKER, NATURAL GROUP WATCHER, COMMANDS, DEEPLINK, PANEL)
# ==============================================================================

async def _passive_album_tracker(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    chat = update.effective_chat
    if not msg or not chat:
        return
    mgid = getattr(msg, "media_group_id", None)
    if not mgid:
        return
    now = time.monotonic()
    _prune_pending_and_albums(now)
    key = (int(chat.id), str(mgid))
    entry = _ALBUM_CACHE.setdefault(key, {"ids": [], "ts": now})
    entry["ts"] = now
    mid = int(msg.message_id)
    if mid not in entry["ids"] and len(entry["ids"]) < 10:
        entry["ids"].append(mid)


async def _group_natural_dmfwd_watcher(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    global _BOT_USERNAME_CACHE
    msg = update.effective_message
    if not msg or not msg.text:
        return
    if not _BOT_USERNAME_CACHE:
        _BOT_USERNAME_CACHE = str(getattr(context.bot, "username", "") or "Elisha_m_bot").strip().lstrip("@")
    if not is_dm_forward_trigger(msg.text, bot_username=_BOT_USERNAME_CACHE):
        return
    await _execute_group_to_dm_forward(update, context)
    raise ApplicationHandlerStop


async def cmd_todm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _execute_group_to_dm_forward(update, context)
    raise ApplicationHandlerStop


async def _start_dmfwd_deeplink(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Delivers queued hidden-sender message when user clicks `📩 Start DM & Receive`."""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not context.matches:
        return
    tok = context.matches[0].group(1)
    now = time.monotonic()
    _prune_pending_and_albums(now)
    item = _PENDING_DM.get(tok)
    if not item:
        await msg.reply_text("⏳ Ye link expire ho chuka hai. Group me dobara reply karke <code>Elisha isko mere DM me bhejo</code> likho.", parse_mode=ParseMode.HTML)
        raise ApplicationHandlerStop
    if int(item["user_id"]) != int(user.id) and not is_owner_user(user.id):
        await msg.reply_text("🔒 Ye delivery link sirf us member ke liye hai jisne request ki thi.")
        raise ApplicationHandlerStop

    _PENDING_DM.pop(tok, None)
    try:
        ok = await _deliver_hidden_copy_to_dm(
            context.bot,
            dest_user_id=int(user.id),
            from_chat_id=int(item["from_chat_id"]),
            message_ids=list(item["msg_ids"]),
            group_title=str(item.get("group_title") or ""),
        )
        if ok:
            cfg = _load_cfg()
            cfg["total_forwarded"] = int(cfg.get("total_forwarded", 0)) + 1
            _save_cfg(cfg)
        else:
            await msg.reply_text("⚠️ Original message delete ho chuka hai ya copy nahi ho paya.")
    except Exception:
        await msg.reply_text("⚠️ Message deliver nahi ho paya — shayad group se delete ho gaya ho.")
    raise ApplicationHandlerStop


# ==============================================================================
# OWNER DM CONTROL PANEL (`/todm` or `/dmfwd` in Bot DM, `dmfwd:` CALLBACKS)
# ==============================================================================

def build_dmfwd_panel() -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_dmfwd_config()
    en = bool(cfg.get("enabled", True))
    am = str(cfg.get("access_mode", "everyone"))
    dc = bool(cfg.get("auto_del_confirm", True))
    dt = bool(cfg.get("auto_del_trigger", False))
    gh = bool(cfg.get("show_group_header", False))
    pc = bool(cfg.get("protect_content", False))
    tot = int(cfg.get("total_forwarded", 0))

    def _m_btn(mode_key: str, icon: str) -> InlineKeyboardButton:
        active = (am == mode_key)
        lbl = f"✅ {ACCESS_SHORT_LABELS[mode_key]}" if active else f"{icon} {ACCESS_SHORT_LABELS[mode_key]}"
        return InlineKeyboardButton(lbl, callback_data=f"dmfwd:set:{mode_key}")

    text = (
        "📩 <b>ELISHA /todm CONTROL STUDIO (v104.1)</b>\n"
        "<i>Group → DM Anonymous Forwarder · 100% Sender ID Hidden</i>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"⚡ <b>Status:</b> {'🟢 ON' if en else '🔴 OFF'}\n"
        f"🎯 <b>Active Access Mode:</b> <b>{ACCESS_LABELS.get(am, am)}</b>\n"
        f"🧹 <b>Auto-Delete Group Confirm (10s):</b> {'🟢 ON' if dc else '🔴 OFF'}\n"
        f"🗑️ <b>Auto-Delete Trigger Message:</b> {'🟢 ON' if dt else '🔴 OFF'}\n"
        f"🏷️ <b>Show Group Name Header (No Sender!):</b> {'🟢 ON' if gh else '🔴 OFF'}\n"
        f"🔒 <b>Protect Content in DM:</b> {'🟢 ON' if pc else '🔴 OFF'}\n"
        f"📊 <b>Total Forwarded (Hidden Sender):</b> <b>{tot}</b>\n\n"
        "<b>Tap below to choose who can use Group → DM Forward:</b>\n"
        "• <code>Only Owner</code> · <code>Admins + Approved</code> · <code>All Members</code> · <code>Only Approved</code>"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔴 Turn OFF" if en else "🟢 Turn ON", callback_data="dmfwd:tog:enabled")],
        [_m_btn("owner", "👑"), _m_btn("admins_approved", "🛡️")],
        [_m_btn("everyone", "👥"), _m_btn("approved_only", "⭐")],
        [
            InlineKeyboardButton(f"🧹 Del Confirm: {'ON' if dc else 'OFF'}", callback_data="dmfwd:tog:auto_del_confirm"),
            InlineKeyboardButton(f"🗑️ Del Trigger: {'ON' if dt else 'OFF'}", callback_data="dmfwd:tog:auto_del_trigger"),
        ],
        [
            InlineKeyboardButton(f"🏷️ Group Header: {'ON' if gh else 'OFF'}", callback_data="dmfwd:tog:show_group_header"),
            InlineKeyboardButton(f"🔒 Protect DM: {'ON' if pc else 'OFF'}", callback_data="dmfwd:tog:protect_content"),
        ],
    ])
    return text, kb


async def cmd_dmfwd_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    if not user or not msg or not is_owner_user(user.id):
        return
    txt, kb = build_dmfwd_panel()
    await msg.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
    raise ApplicationHandlerStop


async def dmfwd_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not q.data or not q.data.startswith("dmfwd:"):
        return
    if not is_owner_user(user.id):
        await q.answer("🔒 Owner-only control.", show_alert=True)
        return

    parts = q.data.split(":")
    act = parts[1] if len(parts) > 1 else ""
    key = parts[2] if len(parts) > 2 else ""

    if act == "tog" and key in ("enabled", "auto_del_confirm", "auto_del_trigger", "show_group_header", "protect_content"):
        nv = not bool(get_dmfwd_config().get(key, False))
        update_dmfwd_config(**{key: nv})
        await q.answer(f"{'🟢 ON' if nv else '🔴 OFF'}")
    elif act == "set" and key in ACCESS_LABELS:
        update_dmfwd_config(access_mode=key)
        _ADMIN_CACHE.clear()
        _APPROVED_CACHE.clear()
        await q.answer(f"Mode set: {ACCESS_LABELS[key]}")
    elif act == "cycle" and key == "access_mode":
        cur = str(get_dmfwd_config().get("access_mode", "everyone"))
        nxt = ACCESS_ORDER[(ACCESS_ORDER.index(cur) + 1) % len(ACCESS_ORDER)] if cur in ACCESS_ORDER else "everyone"
        update_dmfwd_config(access_mode=nxt)
        _ADMIN_CACHE.clear()
        _APPROVED_CACHE.clear()
        await q.answer(f"Mode set: {ACCESS_LABELS[nxt]}")
    else:
        await q.answer()
        return

    txt, kb = build_dmfwd_panel()
    try:
        await q.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            raise


def register_dm_forward_pro(application) -> None:
    _load_cfg()
    # 1. Deep-link auto-delivery (`/start dmfwd_<token>`) in Private DM (before normal /start!)
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.Regex(r"^/start(?:@\w+)?\s+dmfwd_([A-Za-z0-9_-]+)$"),
            _start_dmfwd_deeplink,
        ),
        group=-259,
    )
    # 2. Owner DM Control Studio: `/todm` (and `/dmfwd`) in Private DM ONLY!
    application.add_handler(
        CommandHandler(["todm", "dmfwd"], cmd_dmfwd_panel, filters=filters.ChatType.PRIVATE),
        group=-154,
    )
    application.add_handler(
        CallbackQueryHandler(dmfwd_callback, pattern=r"^dmfwd:"),
        group=-154,
    )
    # 3. Group quick forward commands: `/todm`, `/savetodm`, `/dmthis` (in Groups ONLY!)
    application.add_handler(
        CommandHandler(["todm", "savetodm", "dmthis"], cmd_todm, filters=filters.ChatType.GROUPS),
        group=-154,
    )
    # 3. Natural Language Hinglish + English Group Watcher (runs BEFORE Chatty AI -> zero duplicate reply!)
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & filters.TEXT & ~filters.COMMAND,
            _group_natural_dmfwd_watcher,
        ),
        group=-154,
    )
    # 4. Passive album tracker (never blocks propagation!)
    application.add_handler(
        MessageHandler(filters.ChatType.GROUPS & ~filters.COMMAND, _passive_album_tracker),
        group=-251,
    )
    logger.info("Registered ELISHA Group-to-DM Anonymous Forwarder Pro (v104.1 — Hinglish+English · Sender Hidden).")
