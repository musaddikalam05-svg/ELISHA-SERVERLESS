# -*- coding: utf-8 -*-
"""app/services/settings_rbac_pro.py — ELISHA Role-Based /Settings Access + 3-Tier Turn-ON Ownership Lock (v92.2).

Fix in v92.1:
- Fixed `ChatMemberStatus` Enum parsing bug (`_norm_status`): in Python 3.10+/3.11+ with PTB v20-v22,
  `str(ChatMemberStatus.ADMINISTRATOR)` returns `'ChatMemberStatus.ADMINISTRATOR'` instead of
  `'administrator'`, which caused `_is_bot_admin_in_group()` and `get_settings_actor_role()` to
  reject Group Owners and qualifying Admins. `_norm_status()` now unwraps `.value` & `.rsplit(".", 1)[-1]`
  so every Telegram status enum works 100% reliably across all Python/PTB versions.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import re
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
)

logger = logging.getLogger("elisha.settings_rbac_pro")
IST = ZoneInfo("Asia/Kolkata")
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "settings_rbac_locks.db"

_DB_LOCK = threading.RLock()
_SCHEMA_READY = False

# Short-lived Telegram role caches (45s TTL) for fast Settings button response
_ROLE_CACHE: dict[tuple[int, int], tuple[float, str | None]] = {}
_BOT_ADMIN_CACHE: dict[int, tuple[float, bool]] = {}
_ROLE_TTL = 45.0

ROLE_RANK: dict[str, int] = {
    "admin": 1,
    "group_owner": 2,
    "bot_owner": 3,
}

SETTINGS_MENU_CB_PREFIXES: tuple[str, ...] = (
    "menu_settings",
    "settings_group:",
    "settings_section:",
    "settings_quiz_polls:",
    "quizpoll_action:",
    "settings_engagement:",
    "engagement_action:",
    "settings_welcome:",
    "welcome_action:",
    "settings_chatty_ai:",
    "chatty_action:",
    "settings_leave:",
    "leave_action:",
    "settings_antispam:",
    "antispam_action:",
    "qr_settings:",
    "bw_settings:",
    "flood_settings:",
    "link_settings:",
    "sticker_delete:",
    "settings_utility:",
    "utility_action:",
    "settings_broadcast:",
    "broadcast_action:",
    "settings_moderation:",
    "moderation_action:",
    "settings_mute:",
    "mute_action:",
    "settings_ban:",
    "ban_action:",
    "settings_warnings:",
    "warnings_action:",
    "settings_emergency_mute:",
    "emergency_mute_action:",
    "total_silence_action:",
    "settings_daymode:",
    "daymode_detail:",
    "daymode_edit:",
    "daymode_admins:",
    "daymode_custom:",
    "daymode_action:",
    "daymode_btn:",
    "settings_nightmode:",
    "nightmode_detail:",
    "nightmode_edit:",
    "nightmode_admins:",
    "nightmode_custom:",
    "nightmode_action:",
    "nightmode_btn:",
    "menu_modes",
    "mode_group:",
    "mode_night_",
    "mode_class_",
)

# Reverse-polarity keys in `advanced_group_settings.py` where `False` = Restriction/Block ON, `True` = Allowed/OFF
ADV_REVERSE_POLARITY_PREFIXES = ("media_", "alpha_", "permission_")
ADV_REVERSE_POLARITY_EXACT = {"forwards_allowed"}

NO_ACCESS_ALERT = "✨ Only group admins with 'Change Group Info' permission can use Settings."
STICKER_BAN_OWNER_ALERT = "✨ Only the Bot Owner can manage Sticker Ban."


def _norm_status(member_or_status: Any) -> str:
    """Safely normalize PTB `ChatMember` / `ChatMemberStatus` Enum / string to lowercase status name."""
    raw = getattr(member_or_status, "status", member_or_status)
    val = getattr(raw, "value", raw)
    s = str(val or "").strip().lower()
    if "." in s:
        s = s.rsplit(".", 1)[-1]
    return s


def is_settings_callback(data: str | None) -> bool:
    s = str(data or "")
    if not s:
        return False
    if s in ("menu_settings", "menu_modes"):
        return True
    return s.startswith(SETTINGS_MENU_CB_PREFIXES)


def extract_settings_group_id(data: str | None) -> int | None:
    """Extract negative Telegram group/supergroup ID from any `/settings` callback_data."""
    s = str(data or "")
    if not s or s in ("menu_settings", "menu_modes"):
        return None
    for tok in s.split(":"):
        if tok.startswith("-") and tok[1:].isdigit():
            try:
                return int(tok)
            except ValueError:
                pass
    m = re.search(r"(?:^|:)(-\d{5,})(?:$|:)", s)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            pass
    return None


def _request_vault_sync(reason: str = "settings_rbac_locks") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(str(DB_PATH), timeout=10.0)
    con.row_factory = sqlite3.Row
    return con


def ensure_locks_schema() -> None:
    global _SCHEMA_READY
    if _SCHEMA_READY:
        return
    with _DB_LOCK:
        if _SCHEMA_READY:
            return
        con = _connect()
        try:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS settings_toggle_locks (
                    chat_id INTEGER NOT NULL,
                    setting_key TEXT NOT NULL,
                    setting_label TEXT NOT NULL DEFAULT '',
                    locked_by_id INTEGER NOT NULL,
                    locked_by_role TEXT NOT NULL,
                    locked_by_name TEXT NOT NULL DEFAULT '',
                    locked_at TEXT NOT NULL,
                    PRIMARY KEY (chat_id, setting_key)
                )
                """
            )
            con.commit()
            _SCHEMA_READY = True
        finally:
            con.close()


def _format_user_display(user: Any) -> str:
    if user is None:
        return "Admin"
    full = " ".join(
        p for p in (getattr(user, "first_name", None), getattr(user, "last_name", None)) if p
    ).strip()
    if not full:
        full = str(getattr(user, "full_name", None) or getattr(user, "username", None) or getattr(user, "id", "Admin"))
    return full[:32]


def _trim_cache(d: dict, max_size: int = 800) -> None:
    if len(d) > max_size:
        now = time.monotonic()
        stale = [k for k, v in list(d.items()) if (now - v[0]) > _ROLE_TTL]
        for k in stale:
            d.pop(k, None)
        if len(d) > max_size:
            for k in list(d.keys())[: max_size // 2]:
                d.pop(k, None)


def clear_role_cache(group_id: int | None = None, user_id: int | None = None) -> None:
    if group_id is None and user_id is None:
        _ROLE_CACHE.clear()
        _BOT_ADMIN_CACHE.clear()
        return
    if group_id is not None and user_id is not None:
        _ROLE_CACHE.pop((int(group_id), int(user_id)), None)
    elif group_id is not None:
        gid = int(group_id)
        _BOT_ADMIN_CACHE.pop(gid, None)
        for k in [k for k in list(_ROLE_CACHE) if k[0] == gid]:
            _ROLE_CACHE.pop(k, None)


async def _is_bot_admin_in_group(bot: Any, group_id: int, *, force: bool = False) -> bool:
    gid = int(group_id)
    now = time.monotonic()
    if not force:
        cached = _BOT_ADMIN_CACHE.get(gid)
        if cached and (now - cached[0]) < _ROLE_TTL:
            return cached[1]
    try:
        me_id = int(getattr(bot, "id", 0) or 0)
        if not me_id:
            me = await bot.get_me()
            me_id = int(me.id)
        # ELISHA_RBAC_TURBO_V95: strict 4s timeout so dead/slow groups never hang /settings
        cm = await asyncio.wait_for(bot.get_chat_member(chat_id=gid, user_id=me_id), timeout=4.0)
        st = _norm_status(cm)
        ok = st in ("administrator", "creator", "owner")
        _BOT_ADMIN_CACHE[gid] = (now, ok)
        _trim_cache(_BOT_ADMIN_CACHE)
        return ok
    except Exception:
        return False


async def get_settings_actor_role(
    bot: Any,
    group_id: int,
    user_id: int | None,
    *,
    force: bool = False,
) -> str | None:
    """Resolve actor's Settings role for `group_id`:
    - `'bot_owner'`   : Bot Owner (always allowed)
    - `'group_owner'` : Group Creator (requires ELISHA to be admin in `group_id`)
    - `'admin'`       : Group Admin with `can_change_info == True` (requires ELISHA to be admin in `group_id`)
    - `None`          : Regular member, admin WITHOUT `can_change_info`, anonymous bot, or ELISHA not admin
    """
    if not user_id:
        return None
    uid = int(user_id)
    if _elisha_is_owner(uid):
        return "bot_owner"
    if uid == 1087968824:
        return None

    gid = int(group_id)
    now = time.monotonic()
    key = (gid, uid)
    if not force:
        cached = _ROLE_CACHE.get(key)
        if cached and (now - cached[0]) < _ROLE_TTL:
            return cached[1]

    if not await _is_bot_admin_in_group(bot, gid, force=force):
        _ROLE_CACHE[key] = (now, None)
        _trim_cache(_ROLE_CACHE)
        return None

    role: str | None = None
    try:
        cm = await asyncio.wait_for(bot.get_chat_member(chat_id=gid, user_id=uid), timeout=4.0)
        st = _norm_status(cm)
        if st in ("creator", "owner"):
            role = "group_owner"
        elif st == "administrator" and bool(getattr(cm, "can_change_info", False)):
            role = "admin"
    except Exception:
        role = None

    _ROLE_CACHE[key] = (now, role)
    _trim_cache(_ROLE_CACHE)
    return role


async def can_manage_group_settings(
    bot: Any,
    group_id: int,
    user_id: int | None,
    *,
    force: bool = False,
) -> bool:
    return (await get_settings_actor_role(bot, group_id, user_id, force=force)) is not None


async def get_accessible_settings_groups(
    bot: Any,
    user_id: int,
    stored_groups: list[Any],
) -> list[Any]:
    """Return live groups accessible to `user_id` in `/settings`:
    - Bot Owner -> all live groups where ELISHA is still a member/admin.
    - Other users -> ONLY common groups where ELISHA is admin AND user is Creator or Admin with `can_change_info=True`.
    """
    uid = int(user_id)
    is_owner = _elisha_is_owner(uid)
    sem = asyncio.Semaphore(6)

    async def _check_one(grp: Any):
        gid = int(getattr(grp, "id", 0) or 0)
        if not gid:
            return None
        async with sem:
            if is_owner:
                try:
                    me_id = int(getattr(bot, "id", 0) or 0)
                    if not me_id:
                        me = await bot.get_me()
                        me_id = int(me.id)
                    m = await asyncio.wait_for(bot.get_chat_member(chat_id=gid, user_id=me_id), timeout=4.0)
                    st = _norm_status(m)
                    if st in ("creator", "owner", "administrator", "member"):
                        return grp
                    if st == "restricted" and getattr(m, "is_member", False):
                        return grp
                except Exception:
                    return None
                return None

            role = await get_settings_actor_role(bot, gid, uid)
            return grp if role is not None else None

    try:
        results = await asyncio.wait_for(
            asyncio.gather(*(_check_one(g) for g in stored_groups), return_exceptions=True),
            timeout=9.0,
        )
    except asyncio.TimeoutError:
        results = []
    results = [r for r in results if not isinstance(r, BaseException)]
    return sorted(
        (g for g in results if g is not None),
        key=lambda g: (getattr(g, "title", None) or getattr(g, "name", None) or "").casefold(),
    )


# ==============================================================================
# 3-TIER TURN-ON OWNERSHIP LOCK (SQLITE + CLOUD VAULT SYNC)
# ==============================================================================
def get_setting_lock(chat_id: int, setting_key: str) -> dict[str, Any] | None:
    ensure_locks_schema()
    with _DB_LOCK:
        con = _connect()
        try:
            row = con.execute(
                "SELECT chat_id, setting_key, setting_label, locked_by_id, locked_by_role, locked_by_name, locked_at "
                "FROM settings_toggle_locks WHERE chat_id=? AND setting_key=?",
                (int(chat_id), str(setting_key)),
            ).fetchone()
            return dict(row) if row else None
        finally:
            con.close()


def record_setting_enabled(
    chat_id: int,
    setting_key: str,
    setting_label: str,
    actor_id: int,
    actor_role: str,
    actor_name: str,
) -> None:
    """Record who turned ON `(chat_id, setting_key)`. Never lets a lower role downgrade a higher role's lock."""
    ensure_locks_schema()
    cid = int(chat_id)
    skey = str(setting_key)
    slabel = str(setting_label or skey)[:60]
    aid = int(actor_id)
    arole = str(actor_role or "admin")
    aname = str(actor_name or f"User {aid}")[:36]
    now_s = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")

    with _DB_LOCK:
        con = _connect()
        try:
            existing = con.execute(
                "SELECT locked_by_id, locked_by_role FROM settings_toggle_locks WHERE chat_id=? AND setting_key=?",
                (cid, skey),
            ).fetchone()
            if existing is not None:
                prev_role = str(existing["locked_by_role"] or "admin")
                if ROLE_RANK.get(arole, 0) < ROLE_RANK.get(prev_role, 0):
                    return
            con.execute(
                """
                INSERT INTO settings_toggle_locks
                    (chat_id, setting_key, setting_label, locked_by_id, locked_by_role, locked_by_name, locked_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(chat_id, setting_key) DO UPDATE SET
                    setting_label = excluded.setting_label,
                    locked_by_id = excluded.locked_by_id,
                    locked_by_role = excluded.locked_by_role,
                    locked_by_name = excluded.locked_by_name,
                    locked_at = excluded.locked_at
                """,
                (cid, skey, slabel, aid, arole, aname, now_s),
            )
            con.commit()
        finally:
            con.close()
    _request_vault_sync("settings_lock_on")


def clear_setting_lock(chat_id: int, setting_key: str) -> None:
    ensure_locks_schema()
    with _DB_LOCK:
        con = _connect()
        try:
            cur = con.execute(
                "DELETE FROM settings_toggle_locks WHERE chat_id=? AND setting_key=?",
                (int(chat_id), str(setting_key)),
            )
            con.commit()
            deleted = bool(cur.rowcount)
        finally:
            con.close()
    if deleted:
        _request_vault_sync("settings_lock_off")


def check_can_disable_setting(
    chat_id: int,
    setting_key: str,
    setting_label: str,
    actor_id: int,
    actor_role: str,
    *,
    action_verb: str = "turn it OFF",
) -> tuple[bool, str]:
    """Check 3-tier Turn-ON Ownership Lock. Returns `(allowed, alert_reason_with_sparkle_emoji)`."""
    if actor_role == "bot_owner":
        return True, ""

    lock = get_setting_lock(chat_id, setting_key)
    if not lock:
        return True, ""

    l_id = int(lock["locked_by_id"])
    l_role = str(lock["locked_by_role"] or "admin")
    l_name = str(lock["locked_by_name"] or "Admin").strip()
    label = str(setting_label or lock.get("setting_label") or "This setting").strip()

    if l_role == "bot_owner":
        return False, (
            f"✨ Locked!\n\n"
            f"{label} was turned ON by the Bot Owner ({l_name}).\n"
            f"Only the Bot Owner can {action_verb}."
        )[:198]

    if l_role == "group_owner":
        if actor_role == "group_owner":
            return True, ""
        return False, (
            f"✨ Locked!\n\n"
            f"{label} was turned ON by the Group Owner ({l_name}).\n"
            f"Only the Group Owner or Bot Owner can {action_verb}."
        )[:198]

    # Locked by an Admin -> ONLY that same Admin, Group Owner, or Bot Owner!
    if actor_role == "group_owner" or int(actor_id) == l_id:
        return True, ""

    return False, (
        f"✨ Locked!\n\n"
        f"{label} was turned ON by {l_name} (Admin).\n"
        f"Only {l_name}, the Group Owner, or Bot Owner can {action_verb}."
    )[:198]


async def enforce_toggle_lock(
    bot: Any,
    query: Any,
    chat_id: int,
    setting_key: str,
    setting_label: str,
    *,
    turning_on: bool,
) -> bool:
    """All-in-one RBAC + 3-Tier Turn-ON Ownership Lock gate for ANY ON/OFF toggle button inside `/Settings`."""
    user = getattr(query, "from_user", None)
    if not user:
        return False

    actor_role = await get_settings_actor_role(bot, int(chat_id), int(user.id))
    if actor_role is None:
        with contextlib.suppress(Exception):
            await query.answer(NO_ACCESS_ALERT, show_alert=True)
        return False

    if turning_on:
        await asyncio.to_thread(
            record_setting_enabled,
            int(chat_id),
            str(setting_key),
            str(setting_label),
            int(user.id),
            actor_role,
            _format_user_display(user),
        )
        return True

    allowed, reason = await asyncio.to_thread(
        check_can_disable_setting,
        int(chat_id),
        str(setting_key),
        str(setting_label),
        int(user.id),
        actor_role,
    )
    if not allowed:
        with contextlib.suppress(Exception):
            await query.answer(reason, show_alert=True)
        return False

    await asyncio.to_thread(clear_setting_lock, int(chat_id), str(setting_key))
    return True


async def enforce_parent_lock(
    bot: Any,
    query: Any,
    chat_id: int,
    parent_key: str,
    parent_label: str,
) -> bool:
    """Prevent unauthorized admins from weakening a sub-option while the parent setting is ON & locked."""
    user = getattr(query, "from_user", None)
    if not user:
        return False

    actor_role = await get_settings_actor_role(bot, int(chat_id), int(user.id))
    if actor_role is None:
        with contextlib.suppress(Exception):
            await query.answer(NO_ACCESS_ALERT, show_alert=True)
        return False

    allowed, reason = await asyncio.to_thread(
        check_can_disable_setting,
        int(chat_id),
        str(parent_key),
        str(parent_label),
        int(user.id),
        actor_role,
        action_verb="change this setting",
    )
    if not allowed:
        with contextlib.suppress(Exception):
            await query.answer(reason, show_alert=True)
        return False
    return True


def adv_toggle_is_turning_on(key: str, new_bool_value: bool) -> bool:
    """In `advanced_group_settings.py`, `media_*` / `alpha_*` / `permission_*` / `forwards_allowed`
    default to `True` (allowed) and turning the restriction ON sets them to `False`."""
    k = str(key or "")
    if k in ADV_REVERSE_POLARITY_EXACT or k.startswith(ADV_REVERSE_POLARITY_PREFIXES):
        return not bool(new_bool_value)
    return bool(new_bool_value)
