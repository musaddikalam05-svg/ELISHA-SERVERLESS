# -*- coding: utf-8 -*-
"""STICKER SILENCE v91: fast group-wide & admin-only sticker-only deletion (all forum topics + General).

Completely independent from /stickermute (sticker_delete_mode.py) and /approve (approved_members.py).
Mirrors TOTAL SILENCE's ultra-fast in-memory architecture:
- Handlers NEVER query SQLite on every sticker; they read in-memory dicts only.
- Applies across every forum topic, General topic, and regular supergroups/groups.
- Deletes ONLY stickers (never text, emojis, photos, or other media).
- ALWAYS exempts:
    1. Bot Owner (OWNER_ID / _OWNER_IDS)
    2. Group Owner / Creator
    3. Approved Members (`is_approved_member` — 100% untouched!)
    4. Anonymous group/admin channel posts (`sender_chat is not None`)
- Supported Group Modes:
    * `enabled=True, admins_exempt=True, admins_only=False`  -> Delete regular members' stickers (admins exempt)
    * `enabled=True, admins_exempt=False, admins_only=False` -> Delete BOTH members' & admins' stickers
    * `enabled=False, admins_only=True`                      -> Delete ONLY admins' stickers (members allowed)
    * `enabled=False, admins_only=False`                     -> Sticker Silence OFF
"""
from __future__ import annotations

from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import logging
import os
import time

from sqlalchemy import text
from telegram.error import BadRequest
from telegram.ext import ApplicationHandlerStop, MessageHandler, filters

from app.db.session import SessionLocal

logger = logging.getLogger("elisha.sticker_silence")

OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
_OWNER_IDS = _elisha_get_owner_ids()

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS sticker_silence_settings (
    chat_id BIGINT PRIMARY KEY,
    enabled BOOLEAN NOT NULL DEFAULT 0,
    admins_exempt BOOLEAN NOT NULL DEFAULT 1,
    admins_only BOOLEAN NOT NULL DEFAULT 0,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""

_table_ready = False
_table_lock = asyncio.Lock()

# ELISHA_USER_STICKER_SILENCE_V20
_CREATE_USER_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS sticker_silence_users (
    chat_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    muted_by BIGINT NOT NULL DEFAULT 0,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (chat_id, user_id)
)
"""

# In-memory fast-path caches:
# chat_id -> (enabled, admins_exempt, admins_only)
_STICKER_SILENCE_CACHE: dict[int, tuple[bool, bool, bool]] = {}
# chat_id -> set of individually sticker-muted user_ids
_STICKER_MUTED_USERS: dict[int, set[int]] = {}
# chat_id -> creator user_id (0 means scanned & no visible creator, e.g. anonymous/deleted creator)
_CREATOR_IDS: dict[int, int] = {}
# chat_id -> set of admin user_ids (includes creator & administrators, excludes bot owners)
_ADMIN_IDS: dict[int, set[int]] = {}
_ADMIN_SCAN_AT: dict[int, float] = {}

_REFRESH_INTERVAL = 15.0
_ADMIN_SCAN_INTERVAL = 300.0
_DELETE_SEMAPHORE = asyncio.Semaphore(20)


def _request_vault_sync(reason: str = "sticker_silence") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


async def ensure_sticker_silence_table() -> None:
    global _table_ready
    if _table_ready:
        return
    async with _table_lock:
        if _table_ready:
            return
        async with SessionLocal() as session:
            await session.execute(text(_CREATE_TABLE_SQL))
            await session.execute(text(_CREATE_USER_TABLE_SQL))
            # Safe additive migration for existing DBs lacking `admins_only`
            cols_res = await session.execute(text("PRAGMA table_info(sticker_silence_settings)"))
            cols = {str(r[1]).lower() for r in cols_res.fetchall()}
            if "admins_only" not in cols:
                await session.execute(
                    text("ALTER TABLE sticker_silence_settings ADD COLUMN admins_only BOOLEAN NOT NULL DEFAULT 0")
                )
            await session.commit()
        _table_ready = True


async def get_sticker_silence_full_state(chat_id: int) -> tuple[bool, bool, bool]:
    """Return `(enabled, admins_exempt, admins_only)` for a group."""
    await ensure_sticker_silence_table()
    async with SessionLocal() as session:
        res = await session.execute(
            text(
                "SELECT enabled, admins_exempt, admins_only FROM sticker_silence_settings "
                "WHERE chat_id = :chat_id"
            ),
            {"chat_id": int(chat_id)},
        )
        row = res.first()
    if row is None:
        return False, True, False
    return bool(row[0]), bool(row[1]), bool(row[2])


async def get_sticker_silence_state(chat_id: int) -> tuple[bool, bool]:
    """Backward-compatible helper returning `(enabled, admins_exempt)`."""
    en, ex, _ao = await get_sticker_silence_full_state(chat_id)
    return en, ex


async def set_sticker_silence_state(
    chat_id: int,
    *,
    enabled: bool | None = None,
    admins_exempt: bool | None = None,
    admins_only: bool | None = None,
    bot=None,
) -> tuple[bool, bool]:
    """Persist group-wide / admin-only Sticker Silence state and immediately update in-memory cache."""
    await ensure_sticker_silence_table()
    cid = int(chat_id)
    cur_en, cur_ex, cur_ao = await get_sticker_silence_full_state(cid)
    en = cur_en if enabled is None else bool(enabled)
    ex = cur_ex if admins_exempt is None else bool(admins_exempt)
    ao = cur_ao if admins_only is None else bool(admins_only)

    # Normalize contradictory states cleanly
    if en and ao:
        # Both group-wide & admin delete active -> represent as enabled=True, admins_exempt=False, admins_only=False
        ex = False
        ao = False
    if ao:
        ex = False

    async with SessionLocal() as session:
        await session.execute(
            text(
                "INSERT INTO sticker_silence_settings (chat_id, enabled, admins_exempt, admins_only, updated_at) "
                "VALUES (:chat_id, :enabled, :admins_exempt, :admins_only, CURRENT_TIMESTAMP) "
                "ON CONFLICT(chat_id) DO UPDATE SET "
                "enabled = excluded.enabled, "
                "admins_exempt = excluded.admins_exempt, "
                "admins_only = excluded.admins_only, "
                "updated_at = CURRENT_TIMESTAMP"
            ),
            {"chat_id": cid, "enabled": int(en), "admins_exempt": int(ex), "admins_only": int(ao)},
        )
        await session.commit()

    # Immediate 0ms in-memory update
    _STICKER_SILENCE_CACHE[cid] = (en, ex, ao)
    if (en or ao) and bot is not None:
        await _scan_chat_roles(bot, cid, force=True)
    elif not en and not ao:
        _ADMIN_IDS.pop(cid, None)
        _CREATOR_IDS.pop(cid, None)
        _ADMIN_SCAN_AT.pop(cid, None)

    _request_vault_sync("sticker_silence")
    return en, ex


# ELISHA_USER_STICKER_SILENCE_V20_1
async def set_user_sticker_silence(
    chat_id: int,
    user_id: int,
    *,
    enabled: bool,
    actor_id: int = 0,
) -> bool:
    """Persist per-user sticker mute/unmute and immediately update in-memory cache."""
    cid = int(chat_id)
    uid = int(user_id)
    en = bool(enabled)

    try:
        await ensure_sticker_silence_table()
        async with SessionLocal() as session:
            if en:
                await session.execute(
                    text(
                        "INSERT INTO sticker_silence_users (chat_id, user_id, muted_by, updated_at) "
                        "VALUES (:chat_id, :user_id, :muted_by, CURRENT_TIMESTAMP) "
                        "ON CONFLICT(chat_id, user_id) DO UPDATE SET "
                        "muted_by = excluded.muted_by, updated_at = CURRENT_TIMESTAMP"
                    ),
                    {"chat_id": cid, "user_id": uid, "muted_by": int(actor_id or 0)},
                )
            else:
                await session.execute(
                    text("DELETE FROM sticker_silence_users WHERE chat_id = :chat_id AND user_id = :user_id"),
                    {"chat_id": cid, "user_id": uid},
                )
            await session.commit()
    except Exception as exc:
        logger.warning("STICKER_SILENCE_USER_DB_SYNC_WARN chat=%s user=%s err=%r", cid, uid, exc)

    if en:
        _STICKER_MUTED_USERS.setdefault(cid, set()).add(uid)
    else:
        s = _STICKER_MUTED_USERS.get(cid)
        if s is not None:
            s.discard(uid)
            if not s:
                _STICKER_MUTED_USERS.pop(cid, None)
    _request_vault_sync("sticker_silence_user")
    return en


def is_user_sticker_silenced(chat_id: int, user_id: int) -> bool:
    return int(user_id) in _STICKER_MUTED_USERS.get(int(chat_id), ())


async def _scan_chat_roles(bot, chat_id: int, *, force: bool = False) -> bool:
    cid = int(chat_id)
    now = time.monotonic()
    if not force and cid in _ADMIN_IDS and (now - _ADMIN_SCAN_AT.get(cid, 0.0) < _ADMIN_SCAN_INTERVAL):
        return True
    try:
        admins = await bot.get_chat_administrators(cid)
        creator_id = next(
            (
                int(item.user.id)
                for item in admins
                if str(getattr(item, "status", "")).lower() in ("creator", "owner") and getattr(item, "user", None)
            ),
            0,
        )
        admin_ids = {
            int(item.user.id)
            for item in admins
            if str(getattr(item, "status", "")).lower() in ("administrator", "creator", "owner")
            and getattr(item, "user", None)
        }
        _CREATOR_IDS[cid] = creator_id
        _ADMIN_IDS[cid] = admin_ids
        _ADMIN_SCAN_AT[cid] = now
        return True
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.warning("STICKER_SILENCE_ADMIN_SCAN_FAILED chat=%s error=%r", cid, exc)
        return False


async def refresh_sticker_silence_cache(bot=None) -> None:
    await ensure_sticker_silence_table()
    async with SessionLocal() as session:
        res = await session.execute(
            text("SELECT chat_id, enabled, admins_exempt, admins_only FROM sticker_silence_settings")
        )
        rows = res.fetchall()

    new_cache = {
        int(chat_id): (bool(enabled), bool(admins_exempt), bool(admins_only))
        for chat_id, enabled, admins_exempt, admins_only in rows
    }
    _STICKER_SILENCE_CACHE.clear()
    _STICKER_SILENCE_CACHE.update(new_cache)

    try:
        async with SessionLocal() as session:
            ures = await session.execute(text("SELECT chat_id, user_id FROM sticker_silence_users"))
            urows = ures.fetchall()
    except Exception:
        urows = []
    new_users: dict[int, set[int]] = {}
    for u_cid, u_uid in urows:
        new_users.setdefault(int(u_cid), set()).add(int(u_uid))
    _STICKER_MUTED_USERS.clear()
    _STICKER_MUTED_USERS.update(new_users)

    if bot is None:
        return

    active_chats = {cid for cid, (en, _ex, ao) in new_cache.items() if en or ao}
    for cid in active_chats:
        await _scan_chat_roles(bot, cid, force=False)

    for cid in list(_ADMIN_IDS):
        if cid not in active_chats:
            _ADMIN_IDS.pop(cid, None)
            _CREATOR_IDS.pop(cid, None)
            _ADMIN_SCAN_AT.pop(cid, None)


async def _sticker_silence_worker(application) -> None:
    while True:
        await asyncio.sleep(_REFRESH_INTERVAL)
        try:
            await refresh_sticker_silence_cache(application.bot)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("STICKER_SILENCE_CACHE_REFRESH_FAILED error=%r", exc)


async def start_sticker_silence_worker(application) -> None:
    existing = application.bot_data.get("sticker_silence_worker")
    if existing is not None and not existing.done():
        return
    await refresh_sticker_silence_cache(application.bot)
    application.bot_data["sticker_silence_worker"] = asyncio.create_task(
        _sticker_silence_worker(application),
        name="sticker-silence-cache-worker",
    )


async def _delete_sticker_fast(bot, chat_id: int, message_id: int) -> None:
    async with _DELETE_SEMAPHORE:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
        except asyncio.CancelledError:
            raise
        except BadRequest as exc:
            if "message to delete not found" in str(exc).lower():
                return
            logger.warning("STICKER_SILENCE_DELETE_FAILED chat=%s msg=%s err=%s", chat_id, message_id, exc)
        except Exception as exc:
            logger.warning("STICKER_SILENCE_DELETE_FAILED chat=%s msg=%s err=%r", chat_id, message_id, exc)


async def handle_sticker_silence(update, context) -> None:
    """Fast group-wide & admin-only sticker delete across ALL forum topics + General (`/approve` always exempt!)."""
    message = update.effective_message
    chat = update.effective_chat
    if message is None or chat is None or chat.type not in ("group", "supergroup"):
        return
    if message.sticker is None:
        return

    chat_id = int(chat.id)
    # 0. Fast-path: Per-user sticker mute (works even when group-wide Sticker Silence is OFF)
    if getattr(message, "sender_chat", None) is None and message.from_user is not None and not message.from_user.is_bot:
        _uid = int(message.from_user.id)
        if not _elisha_is_owner(_uid) and _uid in _STICKER_MUTED_USERS.get(chat_id, ()):
            asyncio.create_task(_delete_sticker_fast(context.bot, chat_id, int(message.message_id)))
            raise ApplicationHandlerStop

    cfg = _STICKER_SILENCE_CACHE.get(chat_id)
    if not cfg:
        return
    if len(cfg) == 2:
        group_enabled, admins_exempt = cfg
        admins_only = False
    else:
        group_enabled, admins_exempt, admins_only = cfg

    if not group_enabled and not admins_only:
        return

    # Never delete anonymous group/channel posts
    if getattr(message, "sender_chat", None) is not None:
        return

    user = message.from_user
    if user is None or user.is_bot:
        return

    user_id = int(user.id)
    # 1. Bot Owner — ALWAYS exempt
    if _elisha_is_owner(user_id) or user_id in _OWNER_IDS:
        return

    # 2. /approve Approved Members — ALWAYS exempt (100% untouched!)
    try:
        from app.services.approved_members import is_approved_member

        if await is_approved_member(chat_id, user_id):
            return
    except Exception:
        pass

    # 3. Ensure Group Creator & Admin roles are cached
    if chat_id not in _ADMIN_IDS:
        ok_scan = await _scan_chat_roles(context.bot, chat_id, force=True)
        if not ok_scan:
            return

    creator_id = _CREATOR_IDS.get(chat_id, 0)
    # 4. Group Owner / Creator — ALWAYS exempt
    if creator_id and user_id == creator_id:
        return

    is_admin = user_id in _ADMIN_IDS.get(chat_id, set())

    # 5. Evaluate targeting mode cleanly:
    if admins_only and not group_enabled:
        # Admin-ONLY sticker delete mode -> ONLY delete admins' stickers; normal members are allowed!
        if not is_admin:
            return
    else:
        # Group-wide Sticker Silence (`group_enabled=True`) -> exempt admins only if `admins_exempt=True`
        if admins_exempt and is_admin:
            return

    # Delete sticker immediately in background task with shared semaphore
    try:
        context.application.create_task(
            _delete_sticker_fast(context.bot, chat_id, message.message_id),
            update=update,
            name=f"sticker-silence-del-{chat_id}-{message.message_id}",
        )
    except Exception as exc:
        logger.warning("STICKER_SILENCE_TASK_FAILED chat=%s msg=%s err=%r", chat_id, message.message_id, exc)
        return

    # Stop downstream handlers (Group AI, etc.) from replying to a deleted sticker
    raise ApplicationHandlerStop


def _pick_free_group(application, preferred: int = -108) -> int:
    existing = getattr(application, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g -= 1
    return g


def register_sticker_silence_handlers(application) -> None:
    grp = _pick_free_group(application, preferred=-108)
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & filters.Sticker.ALL,
            handle_sticker_silence,
        ),
        group=grp,
    )
    print(f"✅ Sticker Silence v91 (Group-Wide + Admin-Only Sticker Delete · /approve Exempt) registered in group={grp}", flush=True)
