# -*- coding: utf-8 -*-
"""app/handlers/reaction_lock.py — ELISHA Reaction Lock Pro System (v112.1 Silent Instant).

Fixes in v112.1:
- ZERO Telegram Native Hard-Restriction by default (`whole_lock_native=False`) — never disables group reactions picker!
- ZERO Group Notification Spam by default (`group_notify=False`) — completely silent enforcement!
- ZERO Owner DM Spam by default (`owner_dm_alerts=False`) — zero DM flood!
- Instant Silent Enforcement (`enforcement_mode="silent_mute"`): immediately restricts offending member silently on reaction
  (also attempts `delete_message_reaction` if available on custom Bot API builds, without crashing).
- `/reactionlockall` (Owner-Only, silent to non-owners): locks regular members immediately, auto-cleans command + 2s toast.
- `/reactionunlock` (Owner-Only, silent to non-owners): unlocks group (and restores native reactions if v112.0 disabled them)
  or unlocks replied/specified user.
- Auto-migrates v112.0 configs (`version < 1121`) to silent, non-native defaults automatically.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from html import escape as html_escape
from pathlib import Path
from typing import Any

from sqlalchemy import text
from telegram import (
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.constants import ChatType, ParseMode
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
from app.db.session import SessionLocal
from app.handlers.api_keys import OWNER_ID
from app.services.telethon_resolver import (
    get_message_sender_id,
    resolve_telegram_username,
    set_chat_native_reactions_lock,
)

logger = logging.getLogger("elisha.reaction_lock_pro")

ROOT = Path(__file__).resolve().parents[2]
REACTION_LOCK_FILE = ROOT / "reaction_lock_users.json"
PRO_CONFIG_FILE = ROOT / "data" / "reaction_lock_pro.json"
DEFAULT_LOCKED_REACTION_USERS = {7815291508}

TOXIC_EMOJI_PRESETS: tuple[str, ...] = (
    "👎", "🤡", "💩", "🤮", "🖕", "🤬", "💔", "🥱", "😴",
)

_ENFORCEMENT_MODES: tuple[str, ...] = ("silent_mute", "instant", "grace", "warn_ladder", "silent_log")
_ENFORCEMENT_LABELS: dict[str, str] = {
    "silent_mute": "🔇 Silent Instant",
    "instant": "⚡ Instant + Card",
    "grace": "⏱️ Grace-Remove",
    "warn_ladder": "⚠️ Warn Ladder",
    "silent_log": "📋 Silent Log Only",
}
_PUNISHMENTS: tuple[str, ...] = ("mute", "kick", "ban")
_PUNISHMENT_LABELS: dict[str, str] = {
    "mute": "🔇 MUTE",
    "kick": "👢 KICK",
    "ban": "🔨 BAN",
}
_MUTE_DURATIONS: tuple[int, ...] = (10, 30, 60, 360, 1440)
_GRACE_SECONDS_LIST: tuple[int, ...] = (5, 10, 15, 30)
_WARN_LIMITS: tuple[int, ...] = (2, 3, 5)
_AUTOCLEAN_SECS: tuple[int, ...] = (0, 8, 12, 20)

_PRO_CACHE: dict[str, Any] | None = None
_GLOBAL_USERS_CACHE: set[int] | None = None
_ADMIN_CACHE: dict[tuple[int, int], tuple[float, bool]] = {}

_GRACE_TASKS: dict[tuple[int, int, int], dict[str, Any]] = {}
_REACTION_WARNS: dict[tuple[int, int], int] = defaultdict(int)
_FLOOD_TIMESTAMPS: dict[tuple[int, int], deque[float]] = defaultdict(lambda: deque(maxlen=12))
_ALERT_COOLDOWN: dict[tuple[int, int], float] = {}

_GROUPS_PER_PAGE = 8
_CURRENT_CFG_VERSION = 1121


def _default_group_cfg(title: str = "") -> dict[str, Any]:
    return {
        "title": str(title or ""),
        "whole_lock": False,
        "whole_lock_until": 0.0,
        "whole_lock_native": False,          # OFF by default — never touch Telegram group reaction settings!
        "whole_lock_include_admins": False,  # Members only by default
        "locked_users": {},
        "selected_enabled": False,
        "selected_emojis": [],
        "selected_include_admins": False,    # False = Except Admin, True = With Admin
        "enforcement_mode": "silent_mute",   # Instant silent action — ZERO group & DM spam!
        "group_notify": False,               # ZERO group notifications by default
        "owner_dm_alerts": False,            # ZERO Owner DM spam by default
        "grace_seconds": 10,
        "punishment": "mute",                # mute | kick | ban
        "mute_mins": 30,
        "warn_limit": 3,
        "anti_flood": False,
        "auto_clean_sec": 10,
        "saved_native_reactions": None,
        "stats": {"caught": 0, "grace_removed": 0, "punished": 0},
    }


def _load_pro_config() -> dict[str, Any]:
    global _PRO_CACHE
    if _PRO_CACHE is not None:
        return _PRO_CACHE
    data: dict[str, Any] = {"groups": {}, "version": _CURRENT_CFG_VERSION}
    needs_save = False
    try:
        if PRO_CONFIG_FILE.is_file():
            raw = json.loads(PRO_CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                old_ver = int(raw.get("version") or 0)
                if isinstance(raw.get("groups"), dict):
                    data["groups"] = raw["groups"]
                # One-time migration from noisy v112.0 -> silent v112.1 defaults
                if old_ver < _CURRENT_CFG_VERSION:
                    for g in data["groups"].values():
                        if isinstance(g, dict):
                            g["whole_lock_native"] = False
                            g["group_notify"] = False
                            g["owner_dm_alerts"] = False
                            if g.get("enforcement_mode") in (None, "", "grace"):
                                g["enforcement_mode"] = "silent_mute"
                    needs_save = True
    except Exception as exc:
        logger.warning("Could not read %s: %s", PRO_CONFIG_FILE, exc)
    _PRO_CACHE = data
    if needs_save:
        _save_pro_config()
    return _PRO_CACHE


def _save_pro_config() -> None:
    cfg = _load_pro_config()
    cfg["version"] = _CURRENT_CFG_VERSION
    try:
        PRO_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = PRO_CONFIG_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(PRO_CONFIG_FILE)
    except Exception as exc:
        logger.warning("Could not save %s: %s", PRO_CONFIG_FILE, exc)


def _get_group_cfg(chat_id: int, *, create: bool = False, title: str = "") -> dict[str, Any]:
    cfg = _load_pro_config()
    groups = cfg.setdefault("groups", {})
    key = str(int(chat_id))
    rec = groups.get(key)
    if rec is None:
        base = _default_group_cfg(title)
        if create:
            groups[key] = base
            return base
        return base
    defaults = _default_group_cfg(title)
    for k, v in defaults.items():
        if k not in rec:
            rec[k] = v
    if title and not rec.get("title"):
        rec["title"] = str(title)
    return rec


def get_locked_reaction_user_ids() -> set[int]:
    global _GLOBAL_USERS_CACHE
    try:
        if not REACTION_LOCK_FILE.exists():
            _GLOBAL_USERS_CACHE = set(DEFAULT_LOCKED_REACTION_USERS)
            return set(_GLOBAL_USERS_CACHE)
        data = json.loads(REACTION_LOCK_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            return set(DEFAULT_LOCKED_REACTION_USERS)
        out = {int(v) for v in data if str(v).isdigit() and int(v) > 0}
        _GLOBAL_USERS_CACHE = out
        return set(out)
    except Exception:
        if _GLOBAL_USERS_CACHE is not None:
            return set(_GLOBAL_USERS_CACHE)
        return set(DEFAULT_LOCKED_REACTION_USERS)


def save_locked_reaction_user_ids(user_ids: set[int]) -> None:
    global _GLOBAL_USERS_CACHE
    clean = {int(x) for x in user_ids if int(x) > 0}
    _GLOBAL_USERS_CACHE = set(clean)
    temp = REACTION_LOCK_FILE.with_suffix(".json.tmp")
    temp.write_text(json.dumps(sorted(clean), indent=2) + "\n", encoding="utf-8")
    temp.replace(REACTION_LOCK_FILE)


def _sbtn(label: str, callback_data: str, style: str | None = None, url: str | None = None) -> InlineKeyboardButton:
    kw: dict[str, Any] = {}
    if url:
        kw["url"] = url
    else:
        kw["callback_data"] = callback_data
    if style in ("primary", "success", "danger"):
        try:
            return InlineKeyboardButton(label, style=style, **kw)
        except TypeError:
            pass
    return InlineKeyboardButton(label, **kw)


def _fmt_mins(mins: int) -> str:
    m = int(mins or 0)
    if m <= 0:
        return "Manual"
    if m < 60:
        return f"{m}m"
    if m < 1440:
        h, r = divmod(m, 60)
        return f"{h}h" if r == 0 else f"{h}h {r}m"
    d, r = divmod(m, 1440)
    return f"{d}d" if r == 0 else f"{d}d {r // 60}h"


def _fmt_remaining(until_ts: float) -> str:
    rem = int(until_ts - time.time())
    if rem <= 0:
        return "Expired"
    mins = max(1, (rem + 59) // 60)
    return _fmt_mins(mins)


def _parse_duration_mins(token: str) -> int | None:
    m = re.fullmatch(r"(\d+)\s*([mhd])", (token or "").strip().lower())
    if not m:
        return None
    val = int(m.group(1))
    unit = m.group(2)
    if val <= 0:
        return None
    if unit == "m":
        return min(val, 10080)
    if unit == "h":
        return min(val * 60, 10080)
    if unit == "d":
        return min(val * 1440, 10080)
    return None


def _extract_emojis_from_text(raw: str) -> list[str]:
    s = (raw or "").strip()
    if not s:
        return []
    raw_parts = [p.strip() for p in re.split(r"[\s,;|]+", s) if p.strip()]
    out: list[str] = []
    seen: set[str] = set()
    for part in raw_parts:
        if part.startswith(("/", "@")) or part.isascii():
            continue
        i = 0
        n = len(part)
        while i < n:
            ch = part[i]
            if ch.isascii():
                i += 1
                continue
            cluster = ch
            i += 1
            while i < n:
                cp = ord(part[i])
                if cp in (0xFE0F, 0x20E3) or (0x1F3FB <= cp <= 0x1F3FF):
                    cluster += part[i]
                    i += 1
                elif cp == 0x200D and i + 1 < n:
                    cluster += part[i] + part[i + 1]
                    i += 2
                else:
                    break
            if cluster not in seen:
                seen.add(cluster)
                out.append(cluster)
    return out


def _reaction_key(reaction_obj: Any) -> str:
    if reaction_obj is None:
        return ""
    emoji_val = getattr(reaction_obj, "emoji", None)
    if emoji_val:
        return str(emoji_val)
    custom_id = getattr(reaction_obj, "custom_emoji_id", None)
    if custom_id:
        return f"custom:{custom_id}"
    return ""


def _emoji_matches(added: str, blocked_list: list[str]) -> bool:
    if not added or not blocked_list:
        return False
    norm_a = added.replace("\ufe0f", "")
    for b in blocked_list:
        if added == b or norm_a == b.replace("\ufe0f", ""):
            return True
    return False


def _message_link(chat: Any, message_id: int) -> str | None:
    username = getattr(chat, "username", None)
    if username:
        return f"https://t.me/{username}/{int(message_id)}"
    cid = str(getattr(chat, "id", ""))
    if cid.startswith("-100"):
        return f"https://t.me/c/{cid[4:]}/{int(message_id)}"
    return None


async def _is_group_admin_fast(bot: Any, chat_id: int, user_id: int) -> bool:
    if _elisha_is_owner(user_id):
        return True
    cid, uid = int(chat_id), int(user_id)
    try:
        from app.handlers.group_access import _ADMIN_CACHE_READY, _ADMIN_STATUS_CACHE
        if cid in _ADMIN_CACHE_READY:
            return _ADMIN_STATUS_CACHE.get((cid, uid)) in ("administrator", "creator")
    except Exception:
        pass
    now = time.monotonic()
    cached = _ADMIN_CACHE.get((cid, uid))
    if cached and (now - cached[0]) < 60.0:
        return cached[1]
    try:
        cm = await bot.get_chat_member(cid, uid)
        is_adm = cm.status in ("administrator", "creator")
        _ADMIN_CACHE[(cid, uid)] = (now, is_adm)
        return is_adm
    except Exception:
        return False


async def _list_all_groups() -> list[dict[str, Any]]:
    by_id: dict[int, dict[str, Any]] = {}
    try:
        async with SessionLocal() as session:
            res = await session.execute(
                text(
                    "SELECT id, title FROM groups "
                    "WHERE id < 0 ORDER BY is_approved DESC, title COLLATE NOCASE"
                )
            )
            for row in res.fetchall():
                gid = int(row[0])
                title = str(row[1] or f"Group {gid}").strip()
                by_id[gid] = {"id": gid, "title": title}
    except Exception as exc:
        logger.debug("ReactionLock SQLite group list fallback: %s", exc)

    cfg_groups = _load_pro_config().get("groups", {})
    for k, rec in cfg_groups.items():
        try:
            gid = int(k)
        except (TypeError, ValueError):
            continue
        if gid not in by_id:
            by_id[gid] = {"id": gid, "title": str(rec.get("title") or f"Group {gid}")}
        elif rec.get("title") and by_id[gid]["title"].startswith("Group "):
            by_id[gid]["title"] = str(rec["title"])

    def _sort_key(item: dict[str, Any]):
        gcfg = _get_group_cfg(item["id"])
        active = bool(
            gcfg.get("whole_lock")
            or (gcfg.get("selected_enabled") and gcfg.get("selected_emojis"))
            or gcfg.get("locked_users")
        )
        return (0 if active else 1, item["title"].casefold())

    return sorted(by_id.values(), key=_sort_key)


def _group_badge(chat_id: int) -> str:
    g = _get_group_cfg(chat_id)
    tags = []
    if g.get("whole_lock"):
        tags.append("🔒")
    if g.get("selected_enabled") and g.get("selected_emojis"):
        tags.append(f"🎭{len(g['selected_emojis'])}")
    u_cnt = len(g.get("locked_users") or {})
    if u_cnt:
        tags.append(f"👤{u_cnt}")
    return (" [" + " ".join(tags) + "]") if tags else ""


async def _auto_delete_later(bot: Any, chat_id: int, message_id: int, delay: float) -> None:
    if delay <= 0:
        return
    try:
        await asyncio.sleep(delay)
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except Exception:
        pass


def _build_mod_action_keyboard(chat_id: int, user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            _sbtn("👢 KICK", f"rlmod:kick:{chat_id}:{user_id}", "danger"),
            _sbtn("🔨 BAN", f"rlmod:ban:{chat_id}:{user_id}", "danger"),
        ],
        [
            _sbtn("🔊 UNMUTE", f"rlmod:unmute:{chat_id}:{user_id}", "success"),
        ],
    ])


async def _send_owner_dm_alert(bot: Any, html_text: str, reply_markup: InlineKeyboardMarkup | None = None) -> None:
    for oid in _elisha_get_owner_ids():
        try:
            await bot.send_message(
                chat_id=int(oid),
                text=html_text,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
                disable_web_page_preview=True,
            )
        except Exception:
            pass


async def _try_remove_user_reaction(bot: Any, chat_id: int, message_id: int, user_id: int) -> bool:
    """Attempt reaction removal if a custom Bot API method exists; never crash on standard Telegram Bot API."""
    fn = getattr(bot, "delete_message_reaction", None)
    if callable(fn):
        try:
            await fn(chat_id=chat_id, message_id=message_id, user_id=user_id)
            return True
        except Exception:
            pass
    return False


async def _apply_member_punishment(
    bot: Any,
    *,
    chat: Any,
    message_id: int,
    actor: Any,
    gcfg: dict[str, Any],
    reason_text: str,
    emojis_str: str,
    silent_override: bool = False,
) -> None:
    chat_id = int(chat.id)
    uid = int(actor.id)
    pun = str(gcfg.get("punishment") or "mute").lower()
    mute_mins = max(5, int(gcfg.get("mute_mins") or 30))

    # Try custom reaction delete if supported
    await _try_remove_user_reaction(bot, chat_id, message_id, uid)

    act_line = "⚠️ <b>Action:</b> Violation recorded."
    if pun == "mute":
        until_dt = datetime.now(timezone.utc) + timedelta(minutes=mute_mins)
        try:
            await bot.restrict_chat_member(
                chat_id=chat_id,
                user_id=uid,
                permissions=ChatPermissions(can_send_messages=False),
                until_date=until_dt,
            )
            act_line = f"🔇 <b>Action:</b> Member muted for <b>{_fmt_mins(mute_mins)}</b>."
        except Exception as exc:
            act_line = f"⚠️ <b>Action:</b> Mute failed ({html_escape(type(exc).__name__)})."
    elif pun == "kick":
        try:
            await bot.ban_chat_member(chat_id, uid)
            await bot.unban_chat_member(chat_id, uid, only_if_banned=True)
            act_line = "👢 <b>Action:</b> Member kicked from the group."
        except Exception as exc:
            act_line = f"⚠️ <b>Action:</b> Kick failed ({html_escape(type(exc).__name__)})."
    elif pun == "ban":
        try:
            await bot.ban_chat_member(chat_id, uid)
            act_line = "🔨 <b>Action:</b> Member permanently banned."
        except Exception as exc:
            act_line = f"⚠️ <b>Action:</b> Ban failed ({html_escape(type(exc).__name__)})."

    stats = gcfg.setdefault("stats", {"caught": 0, "grace_removed": 0, "punished": 0})
    stats["punished"] = int(stats.get("punished", 0)) + 1
    _save_pro_config()

    fname = html_escape((actor.first_name or actor.full_name or "Member")[:48])
    mention = f'<a href="tg://user?id={uid}">{fname}</a>'

    # Group notification ONLY when explicitly enabled (OFF by default -> 100% silent!)
    if not silent_override and bool(gcfg.get("group_notify", False)):
        card_html = (
            "🔒 <b>Reaction Lock Triggered</b>\n\n"
            f"👤 <b>Member:</b> {mention} (<code>{uid}</code>)\n"
            f"🎭 <b>Reaction:</b> {html_escape(emojis_str)}\n"
            f"{act_line}\n"
            f"📌 <b>Reason:</b> {html_escape(reason_text)}"
        )
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=card_html,
                parse_mode=ParseMode.HTML,
                reply_markup=_build_mod_action_keyboard(chat_id, uid),
            )
        except Exception:
            pass

    # Owner DM alert ONLY when explicitly enabled (OFF by default -> ZERO DM spam!)
    if bool(gcfg.get("owner_dm_alerts", False)):
        link = _message_link(chat, message_id)
        gtitle = html_escape(getattr(chat, "title", None) or str(chat_id))
        dm_html = (
            f"🔒 <b>Reaction Lock Alert · {gtitle}</b>\n"
            f"👤 <b>User:</b> {mention} (<code>{uid}</code>)\n"
            f"🎭 <b>Emoji:</b> {html_escape(emojis_str)}\n"
            f"📌 <b>Rule:</b> {html_escape(reason_text)}\n"
            f"{act_line}"
        )
        kb = InlineKeyboardMarkup([[_sbtn("🔗 Open Message", "", "primary", url=link)]]) if link else None
        await _send_owner_dm_alert(bot, dm_html, kb)


async def _grace_remove_worker(
    bot: Any,
    *,
    chat: Any,
    message_id: int,
    actor: Any,
    gcfg: dict[str, Any],
    reason_text: str,
    emojis_str: str,
    warn_msg_id: int | None,
    grace_sec: int,
) -> None:
    key = (int(chat.id), int(message_id), int(actor.id))
    try:
        await asyncio.sleep(max(3, int(grace_sec)))
        _GRACE_TASKS.pop(key, None)
        if warn_msg_id:
            try:
                await bot.delete_message(chat_id=int(chat.id), message_id=warn_msg_id)
            except Exception:
                pass
        await _apply_member_punishment(
            bot,
            chat=chat,
            message_id=message_id,
            actor=actor,
            gcfg=gcfg,
            reason_text=f"{reason_text} (not removed within {grace_sec}s)",
            emojis_str=emojis_str,
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        _GRACE_TASKS.pop(key, None)
        logger.debug("Grace worker error: %s", exc)


async def _handle_admin_violation(
    bot: Any,
    *,
    chat: Any,
    message_id: int,
    actor: Any,
    gcfg: dict[str, Any],
    reason_text: str,
    emojis_str: str,
) -> None:
    chat_id = int(chat.id)
    uid = int(actor.id)
    await _try_remove_user_reaction(bot, chat_id, message_id, uid)

    fname = html_escape((actor.full_name or actor.first_name or "Admin")[:48])
    mention = f'<a href="tg://user?id={uid}">{fname}</a>'
    gtitle = html_escape(getattr(chat, "title", None) or str(chat_id))
    link = _message_link(chat, message_id)

    # Silent in group unless group_notify is explicitly ON
    if bool(gcfg.get("group_notify", False)):
        clean_sec = int(gcfg.get("auto_clean_sec") or 10)
        try:
            sent = await bot.send_message(
                chat_id=chat_id,
                text=(
                    f"⚔️ <b>Reaction Lock (With Admin):</b> {mention}, "
                    f"reaction {html_escape(emojis_str)} is locked by the Owner."
                ),
                parse_mode=ParseMode.HTML,
            )
            if clean_sec > 0:
                asyncio.create_task(_auto_delete_later(bot, chat_id, sent.message_id, clean_sec))
        except Exception:
            pass

    # Owner DM alert ONLY if owner_dm_alerts is explicitly ON
    if bool(gcfg.get("owner_dm_alerts", False)):
        rows = []
        if link:
            rows.append([_sbtn("🔗 Open Message", "", "primary", url=link)])
        rows.append([
            _sbtn("⬇️ Demote Admin", f"rlmod:demote:{chat_id}:{uid}", "danger"),
            _sbtn("🔒 Lock Admin User", f"rl:ulockquick:{chat_id}:{uid}", "primary"),
        ])
        dm_html = (
            f"🚨 <b>ADMIN REACTION LOCK VIOLATION</b>\n\n"
            f"🏘️ <b>Group:</b> {gtitle} (<code>{chat_id}</code>)\n"
            f"👮 <b>Admin:</b> {mention} (<code>{uid}</code>)\n"
            f"🎭 <b>Blocked Reaction:</b> {html_escape(emojis_str)}\n"
            f"📌 <b>Rule:</b> {html_escape(reason_text)}"
        )
        await _send_owner_dm_alert(bot, dm_html, InlineKeyboardMarkup(rows))


async def lock_non_owner_reactions(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    event = update.message_reaction
    if event is None:
        return
    chat = event.chat
    if not chat or chat.type not in ("group", "supergroup"):
        return

    chat_id = int(chat.id)
    actor = event.user

    # 1. Preserve Owner Reaction Recovery in SCHOLAR'S KINGDOM (-1004424008724)
    if (
        actor is not None
        and _elisha_is_owner(actor.id)
        and chat_id == -1004424008724
        and event.old_reaction
        and not event.new_reaction
    ):
        try:
            await context.bot.set_message_reaction(
                chat_id=chat_id,
                message_id=event.message_id,
                reaction=[event.old_reaction[0]],
            )
        except Exception:
            pass
        return

    # 2. Bot Owner & Bots are ALWAYS exempt
    if actor is None or _elisha_is_owner(actor.id) or getattr(actor, "is_bot", False):
        return

    uid = int(actor.id)
    old_keys = {_reaction_key(r) for r in (event.old_reaction or ()) if _reaction_key(r)}
    new_keys = {_reaction_key(r) for r in (event.new_reaction or ()) if _reaction_key(r)}
    added_keys = [k for k in new_keys if k not in old_keys]
    removed_keys = [k for k in old_keys if k not in new_keys]

    gcfg = _get_group_cfg(chat_id, create=False)

    # 3. Forgive active Grace-Remove timer if user removed offending reaction
    gkey = (chat_id, int(event.message_id), uid)
    pending = _GRACE_TASKS.get(gkey)
    if pending and removed_keys:
        offending = pending.get("emojis", set())
        if not any(e in new_keys for e in offending):
            _GRACE_TASKS.pop(gkey, None)
            t = pending.get("task")
            if t and not t.done():
                t.cancel()
            gcfg_live = _get_group_cfg(chat_id, create=True, title=getattr(chat, "title", ""))
            st = gcfg_live.setdefault("stats", {"caught": 0, "grace_removed": 0, "punished": 0})
            st["grace_removed"] = int(st.get("grace_removed", 0)) + 1
            _save_pro_config()
            wmid = pending.get("warn_msg_id")
            if wmid:
                try:
                    await context.bot.delete_message(chat_id=chat_id, message_id=wmid)
                except Exception:
                    pass
            return

    if not added_keys:
        return

    # 4. Auto-unlock expired Whole Group timer
    if gcfg.get("whole_lock") and float(gcfg.get("whole_lock_until") or 0) > 0:
        if time.time() >= float(gcfg["whole_lock_until"]):
            gcfg_live = _get_group_cfg(chat_id, create=True, title=getattr(chat, "title", ""))
            gcfg_live["whole_lock"] = False
            gcfg_live["whole_lock_until"] = 0.0
            _save_pro_config()
            gcfg = gcfg_live

    # 5. Fast exit if nothing is active
    global_locked = uid in get_locked_reaction_user_ids()
    group_user_rec = (gcfg.get("locked_users") or {}).get(str(uid))
    has_any_rule = bool(
        global_locked
        or group_user_rec
        or gcfg.get("whole_lock")
        or (gcfg.get("selected_enabled") and gcfg.get("selected_emojis"))
        or gcfg.get("anti_flood")
    )
    if not has_any_rule:
        return

    is_admin = await _is_group_admin_fast(context.bot, chat_id, uid)

    # 6. Priority rule check
    triggered_reason: str | None = None
    offending_emojis: list[str] = list(added_keys)

    if group_user_rec or global_locked:
        scope = str((group_user_rec or {}).get("scope") or "all")
        allow_trigger = True
        if scope == "owner_only":
            sender_id = await get_message_sender_id(chat_id, event.message_id)
            if sender_id is None:
                allow_trigger = False
            else:
                allow_trigger = _elisha_is_owner(sender_id) or await _is_group_admin_fast(context.bot, chat_id, sender_id)
        if allow_trigger:
            triggered_reason = "User Reaction Lock (Group-Wise)" if group_user_rec else "Global User Reaction Lock"

    if triggered_reason is None and gcfg.get("whole_lock"):
        if (not is_admin) or bool(gcfg.get("whole_lock_include_admins", False)):
            triggered_reason = "Whole Group Reaction Lock"

    if triggered_reason is None and gcfg.get("selected_enabled") and gcfg.get("selected_emojis"):
        if (not is_admin) or bool(gcfg.get("selected_include_admins", False)):
            blocked = [k for k in added_keys if _emoji_matches(k, gcfg["selected_emojis"])]
            if blocked:
                offending_emojis = blocked
                scope_lbl = "With Admin" if gcfg.get("selected_include_admins") else "Except Admin"
                triggered_reason = f"Selected Reaction Blocked ({scope_lbl})"

    if triggered_reason is None and gcfg.get("anti_flood") and not is_admin:
        now_m = time.monotonic()
        dq = _FLOOD_TIMESTAMPS[(chat_id, uid)]
        dq.append(now_m)
        recent = [ts for ts in dq if now_m - ts <= 10.0]
        if len(recent) >= 5:
            dq.clear()
            triggered_reason = "Anti-Reaction-Flood (5+ reactions in 10s)"

    if not triggered_reason:
        return

    gcfg_live = _get_group_cfg(chat_id, create=True, title=getattr(chat, "title", ""))
    st = gcfg_live.setdefault("stats", {"caught": 0, "grace_removed": 0, "punished": 0})
    st["caught"] = int(st.get("caught", 0)) + 1
    _save_pro_config()

    now_m = time.monotonic()
    if now_m - _ALERT_COOLDOWN.get((chat_id, uid), 0.0) < 3.0:
        return
    _ALERT_COOLDOWN[(chat_id, uid)] = now_m

    emojis_disp = " ".join(e if not e.startswith("custom:") else "✨CustomEmoji" for e in offending_emojis)

    if is_admin:
        await _handle_admin_violation(
            context.bot,
            chat=chat,
            message_id=event.message_id,
            actor=actor,
            gcfg=gcfg_live,
            reason_text=triggered_reason,
            emojis_str=emojis_disp,
        )
        return

    mode = str(gcfg_live.get("enforcement_mode") or "silent_mute").lower()
    clean_sec = int(gcfg_live.get("auto_clean_sec") or 10)
    fname = html_escape((actor.first_name or actor.full_name or "Member")[:48])
    mention = f'<a href="tg://user?id={uid}">{fname}</a>'

    # DEFAULT: Instant Silent Action (ZERO group notification, ZERO DM spam!)
    if mode == "silent_mute":
        await _apply_member_punishment(
            context.bot,
            chat=chat,
            message_id=event.message_id,
            actor=actor,
            gcfg=gcfg_live,
            reason_text=triggered_reason,
            emojis_str=emojis_disp,
            silent_override=True,
        )
        return

    if mode == "silent_log":
        await _try_remove_user_reaction(context.bot, chat_id, event.message_id, uid)
        if bool(gcfg_live.get("owner_dm_alerts", False)):
            link = _message_link(chat, event.message_id)
            gtitle = html_escape(getattr(chat, "title", None) or str(chat_id))
            dm_html = (
                f"📋 <b>Reaction Lock Log · {gtitle}</b>\n"
                f"👤 <b>Member:</b> {mention} (<code>{uid}</code>)\n"
                f"🎭 <b>Emoji:</b> {html_escape(emojis_disp)}\n"
                f"📌 <b>Rule:</b> {html_escape(triggered_reason)}"
            )
            kb = InlineKeyboardMarkup([[_sbtn("🔗 Open Message", "", "primary", url=link)]]) if link else None
            await _send_owner_dm_alert(context.bot, dm_html, kb)
        return

    if mode == "instant":
        await _apply_member_punishment(
            context.bot,
            chat=chat,
            message_id=event.message_id,
            actor=actor,
            gcfg=gcfg_live,
            reason_text=triggered_reason,
            emojis_str=emojis_disp,
            silent_override=False,
        )
        return

    if mode == "warn_ladder":
        await _try_remove_user_reaction(context.bot, chat_id, event.message_id, uid)
        w_lim = max(1, int(gcfg_live.get("warn_limit") or 3))
        _REACTION_WARNS[(chat_id, uid)] += 1
        cur_w = _REACTION_WARNS[(chat_id, uid)]
        if cur_w < w_lim:
            if bool(gcfg_live.get("group_notify", False)):
                try:
                    wmsg = await context.bot.send_message(
                        chat_id=chat_id,
                        text=(
                            f"⚠️ <b>Reaction Warning ({cur_w}/{w_lim})</b> — {mention}, "
                            f"{html_escape(emojis_disp)} is locked."
                        ),
                        parse_mode=ParseMode.HTML,
                    )
                    if clean_sec > 0:
                        asyncio.create_task(_auto_delete_later(context.bot, chat_id, wmsg.message_id, clean_sec))
                except Exception:
                    pass
            return
        _REACTION_WARNS[(chat_id, uid)] = 0
        await _apply_member_punishment(
            context.bot,
            chat=chat,
            message_id=event.message_id,
            actor=actor,
            gcfg=gcfg_live,
            reason_text=f"{triggered_reason} (Warn {w_lim}/{w_lim})",
            emojis_str=emojis_disp,
        )
        return

    # Optional Grace-Remove Mode (only when explicitly selected by owner)
    grace_sec = max(5, int(gcfg_live.get("grace_seconds") or 10))
    pun_name = str(gcfg_live.get("punishment") or "mute").upper()
    if gkey in _GRACE_TASKS:
        _GRACE_TASKS[gkey]["emojis"].update(offending_emojis)
        return

    warn_msg_id = None
    if bool(gcfg_live.get("group_notify", False)):
        try:
            wmsg = await context.bot.send_message(
                chat_id=chat_id,
                text=(
                    f"🔒 {mention}, remove {html_escape(emojis_disp)} within <b>{grace_sec}s</b> "
                    f"or auto-<b>{pun_name}</b>."
                ),
                parse_mode=ParseMode.HTML,
            )
            warn_msg_id = wmsg.message_id
        except Exception:
            pass

    task = asyncio.create_task(
        _grace_remove_worker(
            context.bot,
            chat=chat,
            message_id=event.message_id,
            actor=actor,
            gcfg=gcfg_live,
            reason_text=triggered_reason,
            emojis_str=emojis_disp,
            warn_msg_id=warn_msg_id,
            grace_sec=grace_sec,
        )
    )
    _GRACE_TASKS[gkey] = {
        "task": task,
        "warn_msg_id": warn_msg_id,
        "emojis": set(offending_emojis),
    }


async def _render_home_view(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    groups = await _list_all_groups()
    total = len(groups)
    pages = max(1, (total + _GROUPS_PER_PAGE - 1) // _GROUPS_PER_PAGE)
    page = max(0, min(page, pages - 1))
    chunk = groups[page * _GROUPS_PER_PAGE : (page + 1) * _GROUPS_PER_PAGE]

    cfg_groups = _load_pro_config().get("groups", {})
    whole_on = sum(1 for g in cfg_groups.values() if g.get("whole_lock"))
    sel_on = sum(1 for g in cfg_groups.values() if g.get("selected_enabled") and g.get("selected_emojis"))
    usr_cnt = sum(len(g.get("locked_users") or {}) for g in cfg_groups.values())
    glob_cnt = len(get_locked_reaction_user_ids())
    caught_tot = sum(int((g.get("stats") or {}).get("caught", 0)) for g in cfg_groups.values())

    txt = (
        "🔒 <b>ELISHA · REACTION LOCK PRO (SILENT v112.1)</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "<blockquote>"
        f"🏘️ <b>Groups:</b> <code>{total}</code>  |  🔒 <b>Whole Locked:</b> <code>{whole_on}</code>\n"
        f"🎭 <b>Selected Locks:</b> <code>{sel_on}</code>  |  👤 <b>Group Users:</b> <code>{usr_cnt}</code>\n"
        f"🌐 <b>Global Users:</b> <code>{glob_cnt}</code>  |  🛡️ <b>Caught:</b> <code>{caught_tot}</code>"
        "</blockquote>\n"
        "<i>Zero Telegram Hard-Lock · Zero Group/DM Spam. Select a group below:</i>"
    )

    rows: list[list[InlineKeyboardButton]] = []
    for g in chunk:
        badge = _group_badge(g["id"])
        lbl = f"🏘️ {g['title'][:26]}{badge}"
        rows.append([_sbtn(lbl, f"rl:g:{g['id']}", "primary")])

    if not chunk:
        rows.append([_sbtn("➕ Add Group by ID", "rl:addgrp", "success")])

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(_sbtn("◀ Prev", f"rl:home:{page - 1}", "primary"))
    if page + 1 < pages:
        nav.append(_sbtn("Next ▶", f"rl:home:{page + 1}", "primary"))
    if nav:
        rows.append(nav)

    rows.append([
        _sbtn(f"🌐 Global Users ({glob_cnt})", "rl:glob:0", "primary"),
        _sbtn("➕ Add Group ID", "rl:addgrp", "success"),
    ])
    rows.append([
        _sbtn("🔄 Refresh", f"rl:home:{page}", "primary"),
        _sbtn("❌ Close", "rl:close", "danger"),
    ])
    return txt, InlineKeyboardMarkup(rows)


def _render_group_hub(chat_id: int, title: str = "") -> tuple[str, InlineKeyboardMarkup]:
    g = _get_group_cfg(chat_id, create=True, title=title)
    gtitle = html_escape(g.get("title") or f"Group {chat_id}")

    wl_on = bool(g.get("whole_lock"))
    wl_until = float(g.get("whole_lock_until") or 0)
    wl_timer = f" ({_fmt_remaining(wl_until)} left)" if (wl_on and wl_until > time.time()) else ""
    wl_scope = "With Admin" if g.get("whole_lock_include_admins") else "Members Only"

    sel_on = bool(g.get("selected_enabled"))
    sel_list = g.get("selected_emojis") or []
    sel_scope = "⚔️ With Admin" if g.get("selected_include_admins") else "🛡️ Except Admin"
    sel_disp = " ".join(sel_list[:12]) if sel_list else "<i>None</i>"

    u_cnt = len(g.get("locked_users") or {})
    mode_lbl = _ENFORCEMENT_LABELS.get(str(g.get("enforcement_mode", "silent_mute")), "🔇 Silent Instant")
    pun_lbl = _PUNISHMENT_LABELS.get(str(g.get("punishment", "mute")), "🔇 MUTE")
    grp_n = "ON" if g.get("group_notify") else "OFF"
    dm_n = "ON" if g.get("owner_dm_alerts") else "OFF"
    st = g.get("stats") or {}

    txt = (
        f"🔒 <b>REACTION LOCK · {gtitle}</b>\n"
        f"<code>{chat_id}</code>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "<blockquote>"
        f"🔐 <b>Whole Group Lock:</b> {'🟢 ON' if wl_on else '🔴 OFF'}{wl_timer} · <i>{wl_scope}</i>\n"
        f"🎭 <b>Selected Lock:</b> {'🟢 ON' if sel_on else '🔴 OFF'} · <i>{sel_scope}</i>\n"
        f"   └ <b>Blocked ({len(sel_list)}):</b> {sel_disp}\n"
        f"👤 <b>Group Locked Users:</b> <code>{u_cnt}</code>\n"
        f"⚖️ <b>Mode:</b> {mode_lbl} → {pun_lbl} ({_fmt_mins(g.get('mute_mins', 30))})\n"
        f"🔕 <b>Alerts:</b> Group <code>{grp_n}</code> · Owner DM <code>{dm_n}</code>\n"
        f"📊 <b>Stats:</b> Caught <code>{st.get('caught', 0)}</code> · Punished <code>{st.get('punished', 0)}</code>"
        "</blockquote>"
    )

    kb = InlineKeyboardMarkup([
        [
            _sbtn(
                f"🔐 Whole Lock: {'ON' if wl_on else 'OFF'}",
                f"rl:whole:{chat_id}",
                "danger" if wl_on else "success",
            ),
            _sbtn(f"🎭 Selected ({len(sel_list)})", f"rl:sel:{chat_id}", "primary"),
        ],
        [
            _sbtn(f"👤 User Lock ({u_cnt})", f"rl:users:{chat_id}:0", "primary"),
            _sbtn("⚖️ Enforcement", f"rl:enf:{chat_id}", "primary"),
        ],
        [_sbtn("⬅️ All Groups", "rl:home:0", "danger")],
    ])
    return txt, kb


def _render_whole_lock_view(chat_id: int, note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    g = _get_group_cfg(chat_id, create=True)
    gtitle = html_escape(g.get("title") or f"Group {chat_id}")
    wl_on = bool(g.get("whole_lock"))
    inc_adm = bool(g.get("whole_lock_include_admins", False))
    wl_until = float(g.get("whole_lock_until") or 0)
    timer_str = _fmt_remaining(wl_until) if (wl_on and wl_until > time.time()) else "Manual"

    note_block = f"\n<i>ℹ️ {html_escape(note)}</i>\n" if note else ""
    txt = (
        f"🔐 <b>WHOLE GROUP REACTION LOCK · {gtitle}</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "<blockquote>"
        f"• <b>Status:</b> {'🟢 LOCKED (Silent Bot Guard)' if wl_on else '🔴 UNLOCKED'}\n"
        f"• <b>Scope:</b> {'⚔️ With Admin (Owner Only Exempt)' if inc_adm else '🛡️ Members Only (Admins Exempt)'}\n"
        f"• <b>Auto-Unlock Timer:</b> <code>{timer_str}</code>\n"
        "• <b>Native Telegram Picker:</b> <code>Untouched (No Hard-Lock)</code>"
        "</blockquote>"
        f"{note_block}"
        "<i>Group Quick Commands (Owner Only):</i> <code>/reactionlockall</code> · <code>/reactionunlock</code>"
    )
    kb = InlineKeyboardMarkup([
        [
            _sbtn(
                "🔓 UNLOCK WHOLE GROUP" if wl_on else "🔒 LOCK WHOLE GROUP",
                f"rl:wtog:{chat_id}",
                "success" if wl_on else "danger",
            )
        ],
        [
            _sbtn(
                f"👮 {'With Admin' if inc_adm else 'Except Admin'}",
                f"rl:wadm:{chat_id}",
                "danger" if inc_adm else "primary",
            ),
            _sbtn("🔄 Restore Native Picker", f"rl:wrest:{chat_id}", "primary"),
        ],
        [
            _sbtn("⏱️ 15m", f"rl:wtim:{chat_id}:15", "primary"),
            _sbtn("⏱️ 1h", f"rl:wtim:{chat_id}:60", "primary"),
            _sbtn("⏱️ 6h", f"rl:wtim:{chat_id}:360", "primary"),
            _sbtn("♾️ Manual", f"rl:wtim:{chat_id}:0", "primary"),
        ],
        [_sbtn("⬅️ Back to Group", f"rl:g:{chat_id}", "danger")],
    ])
    return txt, kb


def _render_selected_view(chat_id: int, note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    g = _get_group_cfg(chat_id, create=True)
    gtitle = html_escape(g.get("title") or f"Group {chat_id}")
    sel_on = bool(g.get("selected_enabled"))
    inc_adm = bool(g.get("selected_include_admins", False))
    sel_list: list[str] = list(g.get("selected_emojis") or [])

    note_block = f"\n<i>ℹ️ {html_escape(note)}</i>\n" if note else ""
    txt = (
        f"🎭 <b>SELECTED REACTION LOCK · {gtitle}</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "<blockquote>"
        f"• <b>Status:</b> {'🟢 ON' if sel_on else '🔴 OFF'}\n"
        f"• <b>Scope:</b> {'⚔️ WITH ADMIN (Owner Only Exempt)' if inc_adm else '🛡️ EXCEPT ADMIN (Admins Allowed)'}\n"
        f"• <b>Locked Emojis ({len(sel_list)}):</b> {' '.join(sel_list) if sel_list else '<i>None selected</i>'}"
        "</blockquote>"
        f"{note_block}"
        "<i>Tap any preset emoji below to lock/unlock it, or add custom emojis:</i>"
    )

    rows: list[list[InlineKeyboardButton]] = [
        [
            _sbtn(
                f"🎭 Selected Lock: {'ON 🟢' if sel_on else 'OFF 🔴'}",
                f"rl:stog:{chat_id}",
                "success" if sel_on else "danger",
            ),
            _sbtn(
                "⚔️ With Admin" if inc_adm else "🛡️ Except Admin",
                f"rl:sadm:{chat_id}",
                "danger" if inc_adm else "primary",
            ),
        ]
    ]

    for i in range(0, len(TOXIC_EMOJI_PRESETS), 3):
        chunk = TOXIC_EMOJI_PRESETS[i : i + 3]
        row = []
        for idx_offset, em in enumerate(chunk):
            p_idx = i + idx_offset
            locked = _emoji_matches(em, sel_list)
            row.append(
                _sbtn(
                    f"{'🔒' if locked else '➕'} {em}",
                    f"rl:sp:{chat_id}:{p_idx}",
                    "danger" if locked else "primary",
                )
            )
        rows.append(row)

    rows.append([
        _sbtn("➕ Add Custom Emoji", f"rl:sadd:{chat_id}", "success"),
        _sbtn("🧹 Clear All", f"rl:sclr:{chat_id}", "danger"),
    ])
    rows.append([_sbtn("⬅️ Back to Group", f"rl:g:{chat_id}", "danger")])
    return txt, InlineKeyboardMarkup(rows)


def _render_users_view(chat_id: int, page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    g = _get_group_cfg(chat_id, create=True)
    gtitle = html_escape(g.get("title") or f"Group {chat_id}")
    locked_map: dict[str, dict[str, Any]] = g.get("locked_users") or {}
    items = sorted(locked_map.items(), key=lambda kv: float((kv[1] or {}).get("added_at", 0)), reverse=True)

    per = 6
    pages = max(1, (len(items) + per - 1) // per)
    page = max(0, min(page, pages - 1))
    chunk = items[page * per : (page + 1) * per]

    lines = [
        f"👤 <b>GROUP USER REACTION LOCK · {gtitle}</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"Total locked users in this group: <code>{len(items)}</code>",
        "<i>Tap a user to toggle Scope (All Msgs / Owner Shield) or Unlock:</i>",
    ]
    rows: list[list[InlineKeyboardButton]] = []
    for uid_s, meta in chunk:
        uname = str((meta or {}).get("name") or f"User {uid_s}")[:18]
        scope = str((meta or {}).get("scope") or "all")
        sc_icon = "🛡️Own" if scope == "owner_only" else "🌐All"
        rows.append([
            _sbtn(f"👤 {uname} ({uid_s})", f"rl:uscp:{chat_id}:{uid_s}:{page}", "primary"),
            _sbtn(sc_icon, f"rl:uscp:{chat_id}:{uid_s}:{page}", "primary"),
            _sbtn("🔓", f"rl:udel:{chat_id}:{uid_s}:{page}", "danger"),
        ])

    nav = []
    if page > 0:
        nav.append(_sbtn("◀ Prev", f"rl:users:{chat_id}:{page - 1}", "primary"))
    if page + 1 < pages:
        nav.append(_sbtn("Next ▶", f"rl:users:{chat_id}:{page + 1}", "primary"))
    if nav:
        rows.append(nav)

    rows.append([
        _sbtn("➕ Lock User (ID / @user)", f"rl:uadd:{chat_id}", "success"),
        _sbtn("🧹 Unlock All", f"rl:uclr:{chat_id}", "danger"),
    ])
    rows.append([_sbtn("⬅️ Back to Group", f"rl:g:{chat_id}", "danger")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _render_enforcement_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    g = _get_group_cfg(chat_id, create=True)
    gtitle = html_escape(g.get("title") or f"Group {chat_id}")
    mode = str(g.get("enforcement_mode") or "silent_mute")
    pun = str(g.get("punishment") or "mute")
    m_mins = int(g.get("mute_mins") or 30)
    g_sec = int(g.get("grace_seconds") or 10)
    w_lim = int(g.get("warn_limit") or 3)
    flood = bool(g.get("anti_flood"))
    grp_n = bool(g.get("group_notify", False))
    dm_al = bool(g.get("owner_dm_alerts", False))

    txt = (
        f"⚖️ <b>ENFORCEMENT &amp; ALERTS · {gtitle}</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "<blockquote>"
        f"• <b>Mode:</b> {_ENFORCEMENT_LABELS.get(mode, mode)}\n"
        f"• <b>Punishment:</b> {_PUNISHMENT_LABELS.get(pun, pun)} (Mute: {_fmt_mins(m_mins)})\n"
        f"• <b>Group Notifications:</b> {'🟢 ON' if grp_n else '🔴 OFF (Silent)'}\n"
        f"• <b>Owner DM Alerts:</b> {'🟢 ON' if dm_al else '🔴 OFF (No Spam)'}\n"
        f"• <b>Grace Timer / Warns:</b> <code>{g_sec}s</code> · <code>{w_lim} warns</code>\n"
        f"• <b>Anti-Reaction-Flood:</b> {'🟢 ON (5/10s)' if flood else '🔴 OFF'}"
        "</blockquote>"
    )
    kb = InlineKeyboardMarkup([
        [_sbtn(f"🎯 Mode: {_ENFORCEMENT_LABELS.get(mode, mode)}", f"rl:emode:{chat_id}", "primary")],
        [
            _sbtn(f"⚖️ Action: {_PUNISHMENT_LABELS.get(pun, pun)}", f"rl:epun:{chat_id}", "danger"),
            _sbtn(f"⏱️ Mute: {_fmt_mins(m_mins)}", f"rl:edur:{chat_id}", "primary"),
        ],
        [
            _sbtn(f"📢 Group Notify: {'ON' if grp_n else 'OFF'}", f"rl:egrp:{chat_id}", "success" if grp_n else "danger"),
            _sbtn(f"🔔 DM Alerts: {'ON' if dm_al else 'OFF'}", f"rl:edma:{chat_id}", "success" if dm_al else "danger"),
        ],
        [
            _sbtn(f"⏳ Grace: {g_sec}s", f"rl:egrc:{chat_id}", "primary"),
            _sbtn(f"⚠️ Warns: {w_lim}", f"rl:ewrn:{chat_id}", "primary"),
            _sbtn(f"🌊 Flood: {'ON' if flood else 'OFF'}", f"rl:efld:{chat_id}", "success" if flood else "primary"),
        ],
        [_sbtn("⬅️ Back to Group", f"rl:g:{chat_id}", "danger")],
    ])
    return txt, kb


def _render_global_users_view(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    users = sorted(get_locked_reaction_user_ids())
    per = 8
    pages = max(1, (len(users) + per - 1) // per)
    page = max(0, min(page, pages - 1))
    chunk = users[page * per : (page + 1) * per]

    txt = (
        "🌐 <b>GLOBAL REACTION-LOCKED USERS</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Applies across ALL groups where ELISHA is admin. Total: <code>{len(users)}</code>\n"
        "<i>Tap any ID to unlock globally:</i>"
    )
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(chunk), 2):
        pair = chunk[i : i + 2]
        rows.append([_sbtn(f"🔓 {uid}", f"rl:gdel:{uid}:{page}", "danger") for uid in pair])

    nav = []
    if page > 0:
        nav.append(_sbtn("◀ Prev", f"rl:glob:{page - 1}", "primary"))
    if page + 1 < pages:
        nav.append(_sbtn("Next ▶", f"rl:glob:{page + 1}", "primary"))
    if nav:
        rows.append(nav)

    rows.append([
        _sbtn("➕ Add Global User ID", "rl:gadd", "success"),
        _sbtn("⬅️ Back", "rl:home:0", "danger"),
    ])
    return txt, InlineKeyboardMarkup(rows)


def _owner_private_message(update: Update) -> bool:
    user = update.effective_user
    chat = update.effective_chat
    return bool(user and chat and _elisha_is_owner(user.id) and chat.type == "private")


async def reactionlock_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat:
        return
    if not _elisha_is_owner(user.id):
        raise ApplicationHandlerStop()

    if chat.type == ChatType.PRIVATE:
        context.user_data.pop("rl_pending_input", None)
        txt, kb = await _render_home_view(0)
        await msg.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()

    if chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
        gcfg = _get_group_cfg(chat.id, create=True, title=chat.title or "")
        raw_parts = (msg.text or "").split(maxsplit=1)
        arg = raw_parts[1].strip() if len(raw_parts) > 1 else ""

        rep = msg.reply_to_message
        if rep and rep.from_user and not arg:
            target = rep.from_user
            if not _elisha_is_owner(target.id):
                gcfg.setdefault("locked_users", {})[str(target.id)] = {
                    "name": target.full_name or target.first_name or str(target.id),
                    "scope": "all",
                    "added_at": time.time(),
                }
                _save_pro_config()
                try:
                    await msg.delete()
                except Exception:
                    pass
                sent = await context.bot.send_message(
                    chat_id=chat.id,
                    text=f"🔒 Locked reactions for <code>{target.id}</code> (silent).",
                    parse_mode=ParseMode.HTML,
                )
                asyncio.create_task(_auto_delete_later(context.bot, chat.id, sent.message_id, 3.0))
            raise ApplicationHandlerStop()

        if arg and (arg.isdigit() or arg.startswith("@")):
            tid: int | None = None
            tname = arg
            if arg.isdigit():
                tid = int(arg)
            else:
                ent = await resolve_telegram_username(arg)
                if ent is not None and getattr(ent, "id", None):
                    tid = int(ent.id)
                    tname = " ".join(x for x in (getattr(ent, "first_name", ""), getattr(ent, "last_name", "")) if x).strip() or arg
            if tid and tid > 0 and not _elisha_is_owner(tid):
                gcfg.setdefault("locked_users", {})[str(tid)] = {
                    "name": tname,
                    "scope": "all",
                    "added_at": time.time(),
                }
                _save_pro_config()
                try:
                    await msg.delete()
                except Exception:
                    pass
                sent = await context.bot.send_message(
                    chat_id=chat.id,
                    text=f"🔒 Locked reactions for <code>{tid}</code> (silent).",
                    parse_mode=ParseMode.HTML,
                )
                asyncio.create_task(_auto_delete_later(context.bot, chat.id, sent.message_id, 3.0))
                raise ApplicationHandlerStop()

        emojis = _extract_emojis_from_text(arg)
        if emojis:
            cur = list(gcfg.get("selected_emojis") or [])
            for em in emojis:
                if not _emoji_matches(em, cur):
                    cur.append(em)
            gcfg["selected_emojis"] = cur
            gcfg["selected_enabled"] = True
            _save_pro_config()
            try:
                await msg.delete()
            except Exception:
                pass
            sent = await context.bot.send_message(
                chat_id=chat.id,
                text=f"🎭 Locked selected reactions: {' '.join(cur)} (silent).",
                parse_mode=ParseMode.HTML,
            )
            asyncio.create_task(_auto_delete_later(context.bot, chat.id, sent.message_id, 3.0))
            raise ApplicationHandlerStop()

        txt, kb = _render_group_hub(chat.id, chat.title or "")
        await msg.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()


async def reactionlockall_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """`/reactionlockall` — Owner-Only silent whole-group member lock (ZERO Telegram hard-restriction, ZERO spam!)."""
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat:
        return
    if not _elisha_is_owner(user.id):
        raise ApplicationHandlerStop()

    if chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        await msg.reply_text("ℹ️ Use <code>/reactionlockall</code> inside a group, or <code>/reactionlock</code> in DM.", parse_mode=ParseMode.HTML)
        raise ApplicationHandlerStop()

    gcfg = _get_group_cfg(chat.id, create=True, title=chat.title or "")
    raw_tokens = (msg.text or "").split()[1:]
    timer_mins = 0
    for tok in raw_tokens:
        low = tok.lower()
        if low in ("withadmin", "admin", "all"):
            gcfg["whole_lock_include_admins"] = True
        elif low in ("exceptadmin", "noadmin"):
            gcfg["whole_lock_include_admins"] = False
        else:
            parsed_m = _parse_duration_mins(low)
            if parsed_m:
                timer_mins = parsed_m

    gcfg["whole_lock"] = True
    gcfg["whole_lock_native"] = False  # Never hard-lock Telegram's picker!
    gcfg["whole_lock_until"] = (time.time() + timer_mins * 60) if timer_mins > 0 else 0.0
    _save_pro_config()

    # Delete owner's command + show a 2.5s auto-deleting confirmation so zero group clutter remains!
    try:
        await msg.delete()
    except Exception:
        pass
    t_str = f" ({_fmt_mins(timer_mins)})" if timer_mins > 0 else ""
    try:
        sent = await context.bot.send_message(
            chat_id=chat.id,
            text=f"🔒 Reaction Lock ON (silent · members{t_str}).",
        )
        asyncio.create_task(_auto_delete_later(context.bot, chat.id, sent.message_id, 2.5))
    except Exception:
        pass
    raise ApplicationHandlerStop()


async def reactionunlock_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """`/reactionunlock` — Owner-Only silent unlock (also restores native reactions if v112.0 had disabled them)."""
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat:
        return
    if not _elisha_is_owner(user.id):
        raise ApplicationHandlerStop()

    if chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        await msg.reply_text("ℹ️ Use <code>/reactionunlock</code> inside a group, or <code>/reactionlock</code> in DM.", parse_mode=ParseMode.HTML)
        raise ApplicationHandlerStop()

    gcfg = _get_group_cfg(chat.id, create=True, title=chat.title or "")
    raw_parts = (msg.text or "").split(maxsplit=1)
    arg = raw_parts[1].strip() if len(raw_parts) > 1 else ""

    target_uid: int | None = None
    if msg.reply_to_message and msg.reply_to_message.from_user and not arg:
        target_uid = int(msg.reply_to_message.from_user.id)
    elif arg and (arg.isdigit() or arg.startswith("@")):
        if arg.isdigit():
            target_uid = int(arg)
        else:
            ent = await resolve_telegram_username(arg)
            if ent is not None and getattr(ent, "id", None):
                target_uid = int(ent.id)

    try:
        await msg.delete()
    except Exception:
        pass

    if target_uid is not None:
        removed_grp = (gcfg.get("locked_users") or {}).pop(str(target_uid), None)
        glob = get_locked_reaction_user_ids()
        if target_uid in glob:
            glob.remove(target_uid)
            save_locked_reaction_user_ids(glob)
        if removed_grp is not None:
            _save_pro_config()
        try:
            sent = await context.bot.send_message(
                chat_id=chat.id,
                text=f"🔓 Unlocked reactions for <code>{target_uid}</code>.",
                parse_mode=ParseMode.HTML,
            )
            asyncio.create_task(_auto_delete_later(context.bot, chat.id, sent.message_id, 2.5))
        except Exception:
            pass
        raise ApplicationHandlerStop()

    gcfg["whole_lock"] = False
    gcfg["whole_lock_until"] = 0.0
    saved_nat = gcfg.get("saved_native_reactions")
    gcfg["saved_native_reactions"] = None
    _save_pro_config()

    # If v112.0 previously disabled native reactions, restore them once cleanly!
    if saved_nat is not None:
        try:
            await set_chat_native_reactions_lock(chat.id, mode="restore", restore_saved=saved_nat)
        except Exception:
            pass

    try:
        sent = await context.bot.send_message(chat_id=chat.id, text="🔓 Reaction Lock OFF.")
        asyncio.create_task(_auto_delete_later(context.bot, chat.id, sent.message_id, 2.5))
    except Exception:
        pass
    raise ApplicationHandlerStop()


async def lock_reactions_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _owner_private_message(update):
        return
    message = update.effective_message
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].strip().isdigit():
        await message.reply_text(
            "Usage: /Lockreactions USER_ID\nExample: /Lockreactions 7815291508\n\n"
            "💡 Use /reactionlock for the full Group-Wise Dashboard!"
        )
        return
    user_id = int(parts[1].strip())
    if user_id <= 0:
        await message.reply_text("❌ Invalid user ID.")
        return
    locked = get_locked_reaction_user_ids()
    if user_id in locked:
        await message.reply_text(f"🔒 User ID {user_id} is already in the global reaction-lock list.")
        return
    locked.add(user_id)
    save_locked_reaction_user_ids(locked)
    await message.reply_text(f"🔒 Global reaction lock enabled for user ID {user_id}.\n📋 Locked users: {len(locked)}")


async def unlock_reactions_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _owner_private_message(update):
        return
    message = update.effective_message
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].strip().isdigit():
        await message.reply_text(
            "Usage: /Unlockreactions USER_ID\nExample: /Unlockreactions 7815291508\n\n"
            "💡 Use /reactionlock for the full Group-Wise Dashboard!"
        )
        return
    user_id = int(parts[1].strip())
    locked = get_locked_reaction_user_ids()
    if user_id not in locked:
        await message.reply_text(f"ℹ️ User ID {user_id} is not in the global reaction-lock list.")
        return
    locked.remove(user_id)
    save_locked_reaction_user_ids(locked)
    await message.reply_text(f"🔓 Global reaction lock disabled for user ID {user_id}.\n📋 Locked users: {len(locked)}")


async def reaction_lock_dashboard_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not (q.data or "").startswith("rl:"):
        return
    if not q.from_user or not _elisha_is_owner(q.from_user.id):
        await q.answer("⛔ Owner only.", show_alert=True)
        raise ApplicationHandlerStop()

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) >= 2 else ""

    async def _edit(text_html: str, kb: InlineKeyboardMarkup) -> None:
        try:
            await q.edit_message_text(text_html, parse_mode=ParseMode.HTML, reply_markup=kb)
        except Exception:
            pass

    if act == "close":
        context.user_data.pop("rl_pending_input", None)
        await q.answer("Closed.")
        try:
            if q.message:
                await q.message.delete()
        except Exception:
            pass
        raise ApplicationHandlerStop()

    if act == "home":
        context.user_data.pop("rl_pending_input", None)
        pg = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 0
        await q.answer()
        txt, kb = await _render_home_view(pg)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "g":
        context.user_data.pop("rl_pending_input", None)
        cid = int(parts[2])
        await q.answer()
        txt, kb = _render_group_hub(cid)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "whole":
        cid = int(parts[2])
        await q.answer()
        txt, kb = _render_whole_lock_view(cid)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "wtog":
        cid = int(parts[2])
        g = _get_group_cfg(cid, create=True)
        nxt = not bool(g.get("whole_lock"))
        g["whole_lock"] = nxt
        g["whole_lock_native"] = False
        if not nxt:
            g["whole_lock_until"] = 0.0
        _save_pro_config()
        await q.answer(f"🔐 Whole Group Lock: {'ON (Silent)' if nxt else 'OFF'}")
        txt, kb = _render_whole_lock_view(cid)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "wrest":
        cid = int(parts[2])
        g = _get_group_cfg(cid, create=True)
        saved = g.get("saved_native_reactions")
        g["saved_native_reactions"] = None
        _save_pro_config()
        _, note, _ = await set_chat_native_reactions_lock(cid, mode="restore", restore_saved=saved)
        await q.answer("🔄 Native Reactions Restored!", show_alert=False)
        txt, kb = _render_whole_lock_view(cid, note=note)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "qunlock":
        cid = int(parts[2])
        g = _get_group_cfg(cid, create=True)
        g["whole_lock"] = False
        g["whole_lock_until"] = 0.0
        _save_pro_config()
        await q.answer("🔓 Whole Group Reaction Lock OFF!", show_alert=True)
        try:
            await q.edit_message_text("🔓 <b>Whole Group Reaction Lock Disabled</b>", parse_mode=ParseMode.HTML)
        except Exception:
            pass
        raise ApplicationHandlerStop()

    if act == "wadm":
        cid = int(parts[2])
        g = _get_group_cfg(cid, create=True)
        g["whole_lock_include_admins"] = not bool(g.get("whole_lock_include_admins", False))
        _save_pro_config()
        await q.answer("Scope: With Admin" if g["whole_lock_include_admins"] else "Scope: Except Admin")
        txt, kb = _render_whole_lock_view(cid)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "wtim":
        cid = int(parts[2])
        mins = int(parts[3])
        g = _get_group_cfg(cid, create=True)
        g["whole_lock"] = True
        g["whole_lock_native"] = False
        g["whole_lock_until"] = (time.time() + mins * 60) if mins > 0 else 0.0
        _save_pro_config()
        await q.answer(f"⏱️ Whole Lock Timer: {_fmt_mins(mins)}")
        txt, kb = _render_whole_lock_view(cid)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "sel":
        cid = int(parts[2])
        await q.answer()
        txt, kb = _render_selected_view(cid)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "stog":
        cid = int(parts[2])
        g = _get_group_cfg(cid, create=True)
        g["selected_enabled"] = not bool(g.get("selected_enabled"))
        _save_pro_config()
        await q.answer(f"🎭 Selected Lock: {'ON' if g['selected_enabled'] else 'OFF'}")
        txt, kb = _render_selected_view(cid)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "sadm":
        cid = int(parts[2])
        g = _get_group_cfg(cid, create=True)
        g["selected_include_admins"] = not bool(g.get("selected_include_admins", False))
        _save_pro_config()
        await q.answer("⚔️ Scope: WITH ADMIN" if g["selected_include_admins"] else "🛡️ Scope: EXCEPT ADMIN")
        txt, kb = _render_selected_view(cid)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "sp":
        cid = int(parts[2])
        p_idx = int(parts[3])
        if 0 <= p_idx < len(TOXIC_EMOJI_PRESETS):
            em = TOXIC_EMOJI_PRESETS[p_idx]
            g = _get_group_cfg(cid, create=True)
            cur = list(g.get("selected_emojis") or [])
            if _emoji_matches(em, cur):
                cur = [x for x in cur if x.replace("\ufe0f", "") != em.replace("\ufe0f", "")]
                toast = f"Unlocked {em}"
            else:
                cur.append(em)
                g["selected_enabled"] = True
                toast = f"Locked {em}"
            g["selected_emojis"] = cur
            _save_pro_config()
            await q.answer(toast)
            txt, kb = _render_selected_view(cid)
            await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "sclr":
        cid = int(parts[2])
        g = _get_group_cfg(cid, create=True)
        g["selected_emojis"] = []
        g["selected_enabled"] = False
        _save_pro_config()
        await q.answer("🧹 Cleared all selected reactions.")
        txt, kb = _render_selected_view(cid)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "sadd":
        cid = int(parts[2])
        context.user_data["rl_pending_input"] = {"mode": "add_emoji", "chat_id": cid}
        await q.answer()
        await _edit(
            "➕ <b>ADD CUSTOM BLOCKED EMOJIS</b>\n\n"
            "Send one or more emojis in your next message (e.g. <code>👎 🤡 💩 🖕</code>).\n"
            "<i>Send <code>cancel</code> to go back.</i>",
            InlineKeyboardMarkup([[_sbtn("❌ Cancel", f"rl:sel:{cid}", "danger")]]),
        )
        raise ApplicationHandlerStop()

    if act == "users":
        cid = int(parts[2])
        pg = int(parts[3]) if len(parts) >= 4 and parts[3].isdigit() else 0
        await q.answer()
        txt, kb = _render_users_view(cid, pg)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "uadd":
        cid = int(parts[2])
        context.user_data["rl_pending_input"] = {"mode": "add_group_user", "chat_id": cid}
        await q.answer()
        await _edit(
            "➕ <b>LOCK USER IN THIS GROUP</b>\n\n"
            "Send a numeric <b>User ID</b> or <b>@username</b> (multiple allowed, separated by spaces/newlines).\n"
            "<i>Send <code>cancel</code> to abort.</i>",
            InlineKeyboardMarkup([[_sbtn("❌ Cancel", f"rl:users:{cid}:0", "danger")]]),
        )
        raise ApplicationHandlerStop()

    if act == "ulockquick":
        cid = int(parts[2])
        uid_s = parts[3]
        g = _get_group_cfg(cid, create=True)
        g.setdefault("locked_users", {})[uid_s] = {
            "name": f"User {uid_s}",
            "scope": "all",
            "added_at": time.time(),
        }
        _save_pro_config()
        await q.answer(f"🔒 Locked user {uid_s} in group!", show_alert=True)
        raise ApplicationHandlerStop()

    if act == "uscp":
        cid = int(parts[2])
        uid_s = parts[3]
        pg = int(parts[4]) if len(parts) >= 5 and parts[4].isdigit() else 0
        g = _get_group_cfg(cid, create=True)
        rec = (g.get("locked_users") or {}).get(uid_s)
        if rec is not None:
            cur_sc = str(rec.get("scope") or "all")
            rec["scope"] = "owner_only" if cur_sc == "all" else "all"
            _save_pro_config()
            await q.answer("Scope: Owner/Admin Msgs Only" if rec["scope"] == "owner_only" else "Scope: All Group Msgs")
        txt, kb = _render_users_view(cid, pg)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "udel":
        cid = int(parts[2])
        uid_s = parts[3]
        pg = int(parts[4]) if len(parts) >= 5 and parts[4].isdigit() else 0
        g = _get_group_cfg(cid, create=True)
        (g.get("locked_users") or {}).pop(uid_s, None)
        _save_pro_config()
        await q.answer(f"🔓 Unlocked user {uid_s}")
        txt, kb = _render_users_view(cid, pg)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "uclr":
        cid = int(parts[2])
        g = _get_group_cfg(cid, create=True)
        g["locked_users"] = {}
        _save_pro_config()
        await q.answer("🧹 All locked users cleared for this group.")
        txt, kb = _render_users_view(cid, 0)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "enf":
        cid = int(parts[2])
        await q.answer()
        txt, kb = _render_enforcement_view(cid)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act in ("emode", "epun", "edur", "egrc", "ewrn", "efld", "egrp", "edma"):
        cid = int(parts[2])
        g = _get_group_cfg(cid, create=True)
        if act == "emode":
            cur = str(g.get("enforcement_mode") or "silent_mute")
            g["enforcement_mode"] = _ENFORCEMENT_MODES[(_ENFORCEMENT_MODES.index(cur) + 1) % len(_ENFORCEMENT_MODES)] if cur in _ENFORCEMENT_MODES else "silent_mute"
            toast = f"Mode: {_ENFORCEMENT_LABELS.get(g['enforcement_mode'], g['enforcement_mode'])}"
        elif act == "epun":
            cur = str(g.get("punishment") or "mute")
            g["punishment"] = _PUNISHMENTS[(_PUNISHMENTS.index(cur) + 1) % len(_PUNISHMENTS)] if cur in _PUNISHMENTS else "mute"
            toast = f"Action: {g['punishment'].upper()}"
        elif act == "edur":
            cur = int(g.get("mute_mins") or 30)
            g["mute_mins"] = _MUTE_DURATIONS[(_MUTE_DURATIONS.index(cur) + 1) % len(_MUTE_DURATIONS)] if cur in _MUTE_DURATIONS else 30
            toast = f"Mute: {_fmt_mins(g['mute_mins'])}"
        elif act == "egrc":
            cur = int(g.get("grace_seconds") or 10)
            g["grace_seconds"] = _GRACE_SECONDS_LIST[(_GRACE_SECONDS_LIST.index(cur) + 1) % len(_GRACE_SECONDS_LIST)] if cur in _GRACE_SECONDS_LIST else 10
            toast = f"Grace Timer: {g['grace_seconds']}s"
        elif act == "ewrn":
            cur = int(g.get("warn_limit") or 3)
            g["warn_limit"] = _WARN_LIMITS[(_WARN_LIMITS.index(cur) + 1) % len(_WARN_LIMITS)] if cur in _WARN_LIMITS else 3
            toast = f"Warn Limit: {g['warn_limit']}"
        elif act == "efld":
            g["anti_flood"] = not bool(g.get("anti_flood"))
            toast = f"Anti-Flood: {'ON' if g['anti_flood'] else 'OFF'}"
        elif act == "egrp":
            g["group_notify"] = not bool(g.get("group_notify", False))
            toast = f"Group Notifications: {'ON' if g['group_notify'] else 'OFF (Silent)'}"
        else:
            g["owner_dm_alerts"] = not bool(g.get("owner_dm_alerts", False))
            toast = f"Owner DM Alerts: {'ON' if g['owner_dm_alerts'] else 'OFF (No Spam)'}"
        _save_pro_config()
        await q.answer(toast)
        txt, kb = _render_enforcement_view(cid)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "glob":
        pg = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 0
        await q.answer()
        txt, kb = _render_global_users_view(pg)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "gdel":
        uid = int(parts[2])
        pg = int(parts[3]) if len(parts) >= 4 and parts[3].isdigit() else 0
        glob = get_locked_reaction_user_ids()
        glob.discard(uid)
        save_locked_reaction_user_ids(glob)
        await q.answer(f"🔓 Globally unlocked {uid}")
        txt, kb = _render_global_users_view(pg)
        await _edit(txt, kb)
        raise ApplicationHandlerStop()

    if act == "gadd":
        context.user_data["rl_pending_input"] = {"mode": "add_global_user"}
        await q.answer()
        await _edit(
            "➕ <b>ADD GLOBAL REACTION-LOCKED USER</b>\n\n"
            "Send a numeric <b>User ID</b> or <b>@username</b>.\n"
            "<i>Send <code>cancel</code> to abort.</i>",
            InlineKeyboardMarkup([[_sbtn("❌ Cancel", "rl:glob:0", "danger")]]),
        )
        raise ApplicationHandlerStop()

    if act == "addgrp":
        context.user_data["rl_pending_input"] = {"mode": "add_group_id"}
        await q.answer()
        await _edit(
            "➕ <b>ADD GROUP BY NUMERIC ID</b>\n\n"
            "Send the group's numeric ID (e.g. <code>-1004424008724</code>).\n"
            "<i>Send <code>cancel</code> to abort.</i>",
            InlineKeyboardMarkup([[_sbtn("❌ Cancel", "rl:home:0", "danger")]]),
        )
        raise ApplicationHandlerStop()

    await q.answer()
    raise ApplicationHandlerStop()


async def reaction_lock_dm_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    pending = context.user_data.get("rl_pending_input")
    if not pending:
        return
    if not _owner_private_message(update):
        return
    msg = update.effective_message
    raw = (msg.text or "").strip() if msg else ""
    if not raw:
        return

    mode = str(pending.get("mode") or "")
    cid = int(pending.get("chat_id") or 0)
    context.user_data.pop("rl_pending_input", None)

    if raw.lower() == "cancel":
        if cid:
            txt, kb = _render_group_hub(cid)
        else:
            txt, kb = await _render_home_view(0)
        await msg.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()

    if mode == "add_group_id":
        m = re.search(r"-100\d{6,}|-\d{6,}", raw)
        if not m:
            await msg.reply_text("❌ Invalid group ID. Example: <code>-1004424008724</code>", parse_mode=ParseMode.HTML)
            raise ApplicationHandlerStop()
        gid = int(m.group(0))
        title = f"Group {gid}"
        try:
            ch = await context.bot.get_chat(gid)
            if ch and getattr(ch, "title", None):
                title = str(ch.title)
        except Exception:
            pass
        _get_group_cfg(gid, create=True, title=title)
        _save_pro_config()
        txt, kb = _render_group_hub(gid, title)
        await msg.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()

    if mode == "add_emoji":
        emojis = _extract_emojis_from_text(raw)
        if not emojis:
            await msg.reply_text("❌ No valid emojis found. Try sending emojis like <code>👎 🤡 💩</code>.", parse_mode=ParseMode.HTML)
            raise ApplicationHandlerStop()
        g = _get_group_cfg(cid, create=True)
        cur = list(g.get("selected_emojis") or [])
        added = 0
        for em in emojis:
            if not _emoji_matches(em, cur):
                cur.append(em)
                added += 1
        g["selected_emojis"] = cur
        g["selected_enabled"] = True
        _save_pro_config()
        txt, kb = _render_selected_view(cid, note=f"Added {added} emoji(s) to blocklist")
        await msg.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()

    if mode in ("add_group_user", "add_global_user"):
        tokens = [t.strip() for t in re.split(r"[\s,]+", raw) if t.strip()]
        added_ids: list[tuple[int, str]] = []
        for tok in tokens[:15]:
            if tok.isdigit() and int(tok) > 0:
                uid = int(tok)
                if not _elisha_is_owner(uid):
                    added_ids.append((uid, f"User {uid}"))
            elif tok.startswith("@"):
                ent = await resolve_telegram_username(tok)
                if ent is not None and getattr(ent, "id", None) and not _elisha_is_owner(int(ent.id)):
                    nm = " ".join(x for x in (getattr(ent, "first_name", ""), getattr(ent, "last_name", "")) if x).strip() or tok
                    added_ids.append((int(ent.id), nm))
        if not added_ids:
            await msg.reply_text("❌ Could not resolve any valid User ID / @username.")
            raise ApplicationHandlerStop()

        if mode == "add_group_user":
            g = _get_group_cfg(cid, create=True)
            lmap = g.setdefault("locked_users", {})
            for uid, nm in added_ids:
                lmap[str(uid)] = {"name": nm, "scope": "all", "added_at": time.time()}
            _save_pro_config()
            txt, kb = _render_users_view(cid, 0)
            await msg.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        else:
            glob = get_locked_reaction_user_ids()
            for uid, _ in added_ids:
                glob.add(uid)
            save_locked_reaction_user_ids(glob)
            txt, kb = _render_global_users_view(0)
            await msg.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()


async def reaction_lock_mod_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not (q.data or "").startswith("rlmod:"):
        return
    parts = (q.data or "").split(":")
    if len(parts) != 4:
        return
    _, act, chat_s, user_s = parts
    try:
        chat_id = int(chat_s)
        target_uid = int(user_s)
    except ValueError:
        await q.answer("Invalid action.", show_alert=True)
        raise ApplicationHandlerStop()

    clicker = q.from_user
    if act == "demote":
        if not clicker or not _elisha_is_owner(clicker.id):
            await q.answer("⛔ Only the bot owner can demote admins.", show_alert=True)
            raise ApplicationHandlerStop()
        try:
            await context.bot.promote_chat_member(
                chat_id=chat_id,
                user_id=target_uid,
                is_anonymous=False,
                can_manage_chat=False,
                can_delete_messages=False,
                can_manage_video_chats=False,
                can_restrict_members=False,
                can_promote_members=False,
                can_change_info=False,
                can_invite_users=False,
                can_post_stories=False,
                can_edit_stories=False,
                can_delete_stories=False,
                can_pin_messages=False,
                can_manage_topics=False,
            )
            await q.answer("⬇️ Admin demoted!", show_alert=True)
            if q.message:
                await q.edit_message_text(
                    f"{q.message.text_html}\n\n✅ <b>Demoted by Owner.</b>",
                    parse_mode=ParseMode.HTML,
                    reply_markup=None,
                )
        except Exception as exc:
            await q.answer(f"Demote failed: {str(exc)[:120]}", show_alert=True)
        raise ApplicationHandlerStop()

    if not clicker or not await _is_group_admin_fast(context.bot, chat_id, clicker.id):
        await q.answer("🔒 Only group admins or the bot owner can use these actions.", show_alert=True)
        raise ApplicationHandlerStop()

    base_txt = q.message.text_html if (q.message and q.message.text_html) else ""
    target_name = "Member"
    try:
        cm = await context.bot.get_chat_member(chat_id, target_uid)
        if cm and cm.user and cm.user.full_name:
            target_name = cm.user.full_name
    except Exception:
        pass
    tlink = f'<a href="tg://user?id={target_uid}">{html_escape(target_name)}</a>'

    try:
        if act == "unmute":
            try:
                await context.bot.unban_chat_member(chat_id, target_uid, only_if_banned=True)
            except Exception:
                pass
            try:
                await context.bot.restrict_chat_member(
                    chat_id=chat_id,
                    user_id=target_uid,
                    permissions=ChatPermissions(
                        can_send_messages=True, can_send_audios=True, can_send_documents=True,
                        can_send_photos=True, can_send_videos=True, can_send_video_notes=True,
                        can_send_voice_notes=True, can_send_polls=True, can_send_other_messages=True,
                        can_add_web_page_previews=True,
                    ),
                )
            except Exception:
                pass
            result_line = "🔊 Member unmuted; messaging permission restored."
            announce = f"🔊 {tlink} was unmuted by an admin."
            toast = "🔊 Member unmuted!"
            act_lbl = "🔓 Unmuted by an admin"
        elif act == "ban":
            await context.bot.ban_chat_member(chat_id, target_uid)
            result_line = "🔨 Member banned."
            announce = f"🚫 {tlink} was banned by an admin."
            toast = "🔨 Member banned!"
            act_lbl = "🚫 Banned by an admin"
        elif act == "kick":
            await context.bot.ban_chat_member(chat_id, target_uid)
            await context.bot.unban_chat_member(chat_id, target_uid, only_if_banned=True)
            result_line = "👢 Member kicked from the group."
            announce = f"👢 {tlink} was kicked by an admin."
            toast = "👢 Member kicked!"
            act_lbl = "👢 Kicked by an admin"
        else:
            raise ApplicationHandlerStop()

        await q.answer(toast, show_alert=True)
        if q.message:
            try:
                await q.message.edit_text(
                    f"{base_txt}\n\n<b>Action Result:</b> {html_escape(result_line)}",
                    parse_mode=ParseMode.HTML,
                    reply_markup=None,
                )
            except Exception:
                pass
        send_kw: dict[str, Any] = {
            "chat_id": chat_id,
            "text": announce,
            "parse_mode": ParseMode.HTML,
        }
        tid = getattr(q.message, "message_thread_id", None) if q.message else None
        if tid is not None:
            send_kw["message_thread_id"] = tid
        try:
            await context.bot.send_message(**send_kw)
        except Exception:
            send_kw.pop("message_thread_id", None)
            try:
                await context.bot.send_message(**send_kw)
            except Exception:
                pass
        try:
            from app.handlers.ban_words import _send_owner_mod_who_dm
            gtitle = str(getattr(getattr(q.message, "chat", None), "title", None) or chat_id)
            await _send_owner_mod_who_dm(
                context.bot,
                chat_id=chat_id,
                group_title=gtitle,
                action_label=act_lbl,
                target_id=target_uid,
                target_name=target_name,
                admin_id=clicker.id,
                source_label="Reaction Lock Pro",
                thread_id=tid,
            )
        except Exception:
            pass
    except Exception as exc:
        await q.answer(f"❌ Failed: {str(exc)[:120]}", show_alert=True)
    raise ApplicationHandlerStop()


def register_reaction_lock_pro(application: Any) -> None:
    """Register Reaction Lock Pro v112.1 (Silent Instant Mode)."""
    application.add_handler(
        MessageHandler(
            filters.Regex(r"(?i)^/reactionlock(?:@\w+)?(?:\s|$)"),
            reactionlock_command,
        ),
        group=-143,
    )
    application.add_handler(
        MessageHandler(
            filters.Regex(r"(?i)^/reactionlockall(?:@\w+)?(?:\s|$)"),
            reactionlockall_command,
        ),
        group=-143,
    )
    application.add_handler(
        MessageHandler(
            filters.Regex(r"(?i)^/reactionunlock(?:@\w+)?(?:\s|$)"),
            reactionunlock_command,
        ),
        group=-143,
    )
    application.add_handler(CallbackQueryHandler(reaction_lock_dashboard_callback, pattern=r"^rl:"), group=-143)
    application.add_handler(CallbackQueryHandler(reaction_lock_mod_callback, pattern=r"^rlmod:"), group=-143)
    application.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, reaction_lock_dm_input_handler),
        group=-108,
    )
    print(
        "✅ ELISHA Reaction Lock Pro v112.1 (Silent Instant · Zero Spam) registered",
        flush=True,
    )
