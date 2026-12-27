# -*- coding: utf-8 -*-
"""app/handlers/bio_link_detector.py — ELISHA Bio Link Detector Pro (v117.1).

Permanent Fixes in v117.1:
  1. ZERO ALERT SPAMMING:
     - Per-(chat_id, user_id) `asyncio.Lock` eliminates concurrent-update race duplicates when a user
       sends multiple messages rapidly before Telethon bio lookup / Telegram mute completes.
     - Ignores edited messages, service/status updates (`new_chat_members`, `pinned_message`, etc.),
       and anonymous channel/group posts (`sender_chat`).
     - Persistent + RAM anti-spam alert throttle (`ALERT_SPAM_COOLDOWN_SEC = 180s` per user/group)
       AND `alert_key in alerted` always respected even if Telegram mute lagged or failed.
     - 24h unmute/dismiss grace cooldown checked BEFORE Telethon lookup (zero wasted API calls).
  2. INSTANT UNMUTE + FULL PERMISSION RESTORATION:
     - Restores exact group default `chat.permissions` (or full permissions) so Telegram immediately
       removes the member from Restricted exceptions back to active Member status.
     - Also sweeps auxiliary mute stores (Ban-Words, Spam, Captcha, Smart AI, Personal Mute if non-owner).
     - Immediately answers callback & removes buttons from the clicked alert card FIRST (<0.3s);
       clears any older duplicate alert buttons asynchronously in background & prunes registry!
  3. EXACT TOPIC ROUTING (NEVER DUMPS TO GENERAL TOPIC):
     - Records the exact `source_thread_id` (Forum topic) for every alert in `BIO_ALERT_REGISTRY`.
     - When an admin clicks UNMUTE / KICK / BAN from a routed destination/log group, the source-group
       announcement is delivered to the EXACT original topic (`source_thread_id`) — never accidentally
       dumped into the General topic!
  4. BAN-SHIELD SAFE:
     - Never calls `restrict_chat_member()` on `kicked` / `banned` / `left` / `administrator` / `creator`
       members (prevents Telegram from unbanning banned users).
"""
import os
import asyncio
import contextlib
import hashlib
import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ChatPermissions,
)
from telegram.ext import ContextTypes
from telethon.tl.functions.users import GetFullUserRequest

from app.config.owners import is_owner_user as _elisha_is_owner
from app.services.telethon_resolver import _get_client
from app.handlers.smart_moderation import OWNER_IDS

logger = logging.getLogger(__name__)

BIO_CACHE_SECONDS = 300
BIO_CACHE = {}
BIO_CACHE_LOCK = asyncio.Lock()
ADMIN_CACHE_SECONDS = 30
ADMIN_CACHE = {}
ADMIN_CACHE_LOCKS = {}

# Per-(chat_id, user_id) locks & anti-spam alert cooldowns
_USER_CHECK_LOCKS: dict[tuple[int, int], asyncio.Lock] = {}
_RECENT_ALERT_TS: dict[tuple[int, int], float] = {}
ALERT_SPAM_COOLDOWN_SECONDS = 180.0

ALERTED_KEY = "bio_link_detector_alerted"

_FULL_UNMUTE_PERMS = ChatPermissions(
    can_send_messages=True,
    can_send_audios=True,
    can_send_documents=True,
    can_send_photos=True,
    can_send_videos=True,
    can_send_video_notes=True,
    can_send_voice_notes=True,
    can_send_polls=True,
    can_send_other_messages=True,
    can_add_web_page_previews=True,
)


def _get_user_lock(chat_id: int, user_id: int) -> asyncio.Lock:
    key = (int(chat_id), int(user_id))
    if len(_USER_CHECK_LOCKS) > 2000:
        for k in [kk for kk, lk in list(_USER_CHECK_LOCKS.items()) if not lk.locked()][:1000]:
            _USER_CHECK_LOCKS.pop(k, None)
    lock = _USER_CHECK_LOCKS.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _USER_CHECK_LOCKS[key] = lock
    return lock


def _extract_topic_thread_id(msg) -> int | None:
    """Return exact Telegram Forum topic thread ID, or None if General topic / non-forum."""
    if msg is None:
        return None
    if not getattr(msg, "is_topic_message", False):
        return None
    tid = getattr(msg, "message_thread_id", None)
    try:
        return int(tid) if tid is not None else None
    except (TypeError, ValueError):
        return None


def _is_service_message(msg) -> bool:
    for attr in (
        "new_chat_members",
        "left_chat_member",
        "new_chat_title",
        "new_chat_photo",
        "delete_chat_photo",
        "group_chat_created",
        "supergroup_chat_created",
        "migrate_to_chat_id",
        "migrate_from_chat_id",
        "pinned_message",
        "forum_topic_created",
        "forum_topic_closed",
        "forum_topic_reopened",
        "forum_topic_edited",
        "general_forum_topic_hidden",
        "general_forum_topic_unhidden",
        "video_chat_started",
        "video_chat_ended",
        "video_chat_scheduled",
        "video_chat_participants_invited",
        "message_auto_delete_timer_changed",
    ):
        if getattr(msg, attr, None):
            return True
    return False


# Persist related Bio Link Detector alert message IDs (+ original source_thread_id!)
# so action buttons can be removed cleanly AND announcements always land in the right topic.
BIO_ALERT_REGISTRY_FILE = Path(__file__).with_name(
    "bio_link_detector_alert_registry.json"
)


def _load_bio_alert_registry():
    try:
        data = json.loads(
            BIO_ALERT_REGISTRY_FILE.read_text(encoding="utf-8")
        )
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception:
        logger.exception("BIO_ALERT: registry load failed")
        return {}


BIO_ALERT_REGISTRY = _load_bio_alert_registry()


def _save_bio_alert_registry():
    temp_file = BIO_ALERT_REGISTRY_FILE.with_suffix(".json.tmp")
    try:
        temp_file.write_text(
            json.dumps(BIO_ALERT_REGISTRY, indent=2),
            encoding="utf-8",
        )
        temp_file.replace(BIO_ALERT_REGISTRY_FILE)
    except Exception:
        logger.exception("BIO_ALERT: registry save failed")
        try:
            temp_file.unlink(missing_ok=True)
        except Exception:
            pass


def _remember_bio_alert(
    source_chat_id,
    target_user_id,
    chat_id,
    message_id,
    *,
    source_thread_id=None,
    has_thread_info: bool = True,
):
    key = f"{int(source_chat_id)}:{int(target_user_id)}"
    refs = BIO_ALERT_REGISTRY.setdefault(key, [])
    ref = {
        "chat_id": int(chat_id),
        "message_id": int(message_id),
        "source_thread_id": int(source_thread_id) if source_thread_id is not None else None,
        "has_thread_info": bool(has_thread_info),
    }
    # Deduplicate by (chat_id, message_id)
    refs = [
        r for r in refs
        if not (isinstance(r, dict) and int(r.get("chat_id", 0)) == ref["chat_id"] and int(r.get("message_id", 0)) == ref["message_id"])
    ]
    refs.append(ref)
    # Keep only the latest 16 alert refs per user so cleanup is ALWAYS instant!
    BIO_ALERT_REGISTRY[key] = refs[-16:]
    _save_bio_alert_registry()


def _lookup_alert_source_thread(
    source_chat_id: int,
    target_user_id: int,
    clicked_chat_id: int,
    clicked_message_id: int,
) -> tuple[bool, int | None]:
    """Return `(has_thread_info, source_thread_id)` for a bio alert clicked in a routed destination group."""
    key = f"{int(source_chat_id)}:{int(target_user_id)}"
    refs = BIO_ALERT_REGISTRY.get(key) or []
    # 1. Exact clicked destination message match first
    for ref in reversed(refs):
        if (
            isinstance(ref, dict)
            and int(ref.get("chat_id", 0)) == int(clicked_chat_id)
            and int(ref.get("message_id", 0)) == int(clicked_message_id)
            and ref.get("has_thread_info")
        ):
            tid = ref.get("source_thread_id")
            return True, (int(tid) if tid is not None else None)
    # 2. Fallback to most recent ref for this (source_chat_id, target_user_id) that has thread info
    for ref in reversed(refs):
        if isinstance(ref, dict) and ref.get("has_thread_info"):
            tid = ref.get("source_thread_id")
            return True, (int(tid) if tid is not None else None)
    return False, None


async def _clear_related_bio_alert_buttons(
    bot,
    source_chat_id,
    target_user_id,
    exclude_chat_id=None,
    exclude_message_id=None,
):
    """Clear inline buttons from related alert cards in background & prune registry so dead IDs never pile up."""
    key = f"{int(source_chat_id)}:{int(target_user_id)}"
    refs = list(BIO_ALERT_REGISTRY.get(key, []))
    if not refs:
        return

    # Pop immediately so repeat clicks never re-process stale IDs
    BIO_ALERT_REGISTRY.pop(key, None)
    _save_bio_alert_registry()

    sem = asyncio.Semaphore(5)

    async def _clear_one(ref: dict) -> None:
        try:
            ref_chat_id = int(ref["chat_id"])
            ref_message_id = int(ref["message_id"])
            if (
                exclude_chat_id is not None
                and exclude_message_id is not None
                and ref_chat_id == int(exclude_chat_id)
                and ref_message_id == int(exclude_message_id)
            ):
                return
            async with sem:
                await bot.edit_message_reply_markup(
                    chat_id=ref_chat_id,
                    message_id=ref_message_id,
                    reply_markup=None,
                )
        except Exception:
            pass

    await asyncio.gather(*(_clear_one(r) for r in refs[-16:] if isinstance(r, dict)), return_exceptions=True)


DISMISS_COOLDOWN_SECONDS = 24 * 60 * 60
DISMISS_COOLDOWN_FILE = Path(__file__).with_name(
    "bio_link_detector_cooldowns.json"
)


def _load_dismiss_cooldowns():
    try:
        data = json.loads(
            DISMISS_COOLDOWN_FILE.read_text(encoding="utf-8")
        )
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception:
        logger.exception("BIO_DISMISS: cooldown file load failed")
        return {}


DISMISS_COOLDOWNS = _load_dismiss_cooldowns()


def _save_dismiss_cooldowns():
    try:
        tmp = DISMISS_COOLDOWN_FILE.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(DISMISS_COOLDOWNS, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(DISMISS_COOLDOWN_FILE)
    except Exception:
        logger.exception("BIO_DISMISS: cooldown file save failed")


def _is_dismiss_cooldown_active(chat_id: int, user_id: int) -> bool:
    key = f"{int(chat_id)}:{int(user_id)}"
    expires_at = DISMISS_COOLDOWNS.get(key)
    if expires_at is None:
        return False
    try:
        if time.time() < float(expires_at):
            return True
    except (TypeError, ValueError):
        pass
    DISMISS_COOLDOWNS.pop(key, None)
    _save_dismiss_cooldowns()
    return False


def _set_dismiss_cooldown(chat_id: int, user_id: int) -> None:
    key = f"{int(chat_id)}:{int(user_id)}"
    DISMISS_COOLDOWNS[key] = time.time() + DISMISS_COOLDOWN_SECONDS
    _save_dismiss_cooldowns()


def clear_bio_mute_state(
    chat_id: int,
    user_id: int,
    *,
    bot_data: dict | None = None,
    grant_cooldown: bool = True,
) -> bool:
    """Clear Bio-Link Detector caches/tracking for (chat_id, user_id). Returns True if tracked/alerted."""
    cid, uid = int(chat_id), int(user_id)
    found = False
    if uid in BIO_CACHE:
        BIO_CACHE.pop(uid, None)
    if (cid, uid) in _RECENT_ALERT_TS:
        _RECENT_ALERT_TS.pop((cid, uid), None)
        found = True
    if isinstance(bot_data, dict):
        tracked = bot_data.get("bio_link_tracked_users")
        if isinstance(tracked, set) and (cid, uid) in tracked:
            tracked.discard((cid, uid))
            found = True
        alerted = bot_data.get(ALERTED_KEY)
        if isinstance(alerted, set):
            stale = [
                x for x in alerted
                if isinstance(x, tuple) and len(x) >= 2 and int(x[0]) == cid and int(x[1]) == uid
            ]
            if stale:
                found = True
                for x in stale:
                    alerted.discard(x)
    if grant_cooldown:
        _set_dismiss_cooldown(cid, uid)
    return found


async def _restore_member_permissions_cleanly(bot, chat_id: int, user_id: int) -> bool:
    """Unmute a member in Telegram using the group's own default permissions (so Telegram removes them
    completely from the Restricted list immediately), falling back to full permissions if needed."""
    cid, uid = int(chat_id), int(user_id)
    perms = _FULL_UNMUTE_PERMS
    try:
        chat_obj = await bot.get_chat(cid)
        gp = getattr(chat_obj, "permissions", None)
        if gp is not None and getattr(gp, "can_send_messages", None) is True:
            perms = gp
    except Exception:
        pass

    res = await bot.restrict_chat_member(
        chat_id=cid,
        user_id=uid,
        permissions=perms,
    )
    if res is False:
        return False

    # Verify live status: if still restricted with can_send_messages=False, retry once with explicit full perms
    with contextlib.suppress(Exception):
        chk = await bot.get_chat_member(cid, uid)
        if str(getattr(chk, "status", "") or "").lower() == "restricted" and getattr(chk, "can_send_messages", None) is False:
            await bot.restrict_chat_member(
                chat_id=cid,
                user_id=uid,
                permissions=_FULL_UNMUTE_PERMS,
                use_independent_chat_permissions=True,
            )
    return True


# Persistent Bio Link Detector settings.
BIO_DETECTOR_CONFIG_FILE = Path(__file__).with_name(
    "bio_link_detector_config.json"
)


def _load_bio_detector_config():
    default = {"enabled": False, "routes": {}, "groups": {}}
    try:
        data = json.loads(BIO_DETECTOR_CONFIG_FILE.read_text())
        if not isinstance(data, dict):
            return default
        routes = data.get("routes", {})
        if not isinstance(routes, dict):
            routes = {}
        clean_routes = {}
        for source, destination in routes.items():
            try:
                source_id = int(source)
                destination_id = int(destination)
                if source_id < 0 and destination_id < 0:
                    clean_routes[str(source_id)] = destination_id
            except (TypeError, ValueError):
                continue
        raw_groups = data.get("groups", {})
        clean_groups = {}
        if isinstance(raw_groups, dict):
            for gid, val in raw_groups.items():
                try:
                    clean_groups[str(int(gid))] = bool(val)
                except (TypeError, ValueError):
                    continue
        return {
            "enabled": bool(data.get("enabled", False)),
            "routes": clean_routes,
            "groups": clean_groups,
        }
    except (OSError, ValueError, TypeError):
        return default


BIO_DETECTOR_CONFIG = _load_bio_detector_config()


def _save_bio_detector_config():
    temp_file = BIO_DETECTOR_CONFIG_FILE.with_suffix(".json.tmp")
    temp_file.write_text(
        json.dumps(BIO_DETECTOR_CONFIG, indent=2),
        encoding="utf-8",
    )
    temp_file.replace(BIO_DETECTOR_CONFIG_FILE)


def _bio_detector_destination(source_chat_id):
    return int(
        BIO_DETECTOR_CONFIG.get("routes", {}).get(
            str(source_chat_id), source_chat_id
        )
    )


_BIO_GROUP_TABLE_READY = False
_BIO_GROUP_TABLE_LOCK = asyncio.Lock()


async def ensure_bio_group_table() -> None:
    global _BIO_GROUP_TABLE_READY
    if _BIO_GROUP_TABLE_READY:
        return
    async with _BIO_GROUP_TABLE_LOCK:
        if _BIO_GROUP_TABLE_READY:
            return
        from sqlalchemy import text
        from app.db.session import SessionLocal
        async with SessionLocal() as session:
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS bio_link_group_settings (
                    chat_id INTEGER PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))
            await session.commit()
        _BIO_GROUP_TABLE_READY = True


async def is_group_bio_detector_enabled(chat_id: int) -> bool:
    """Default is OFF (False) for every individual group unless explicitly enabled."""
    gid = int(chat_id)
    groups_map = BIO_DETECTOR_CONFIG.setdefault("groups", {})
    if str(gid) in groups_map:
        return bool(groups_map[str(gid)])
    try:
        await ensure_bio_group_table()
        from sqlalchemy import text
        from app.db.session import SessionLocal
        async with SessionLocal() as session:
            res = await session.execute(
                text("SELECT enabled FROM bio_link_group_settings WHERE chat_id=:chat_id"),
                {"chat_id": gid},
            )
            row = res.scalar_one_or_none()
        enabled = bool(row) if row is not None else False
        groups_map[str(gid)] = enabled
        return enabled
    except Exception:
        logger.debug("BIO_GROUP: DB read failed for chat=%s, defaulting to OFF", gid, exc_info=True)
    return False


async def set_group_bio_detector_enabled(chat_id: int, enabled: bool) -> bool:
    gid = int(chat_id)
    val = bool(enabled)
    groups_map = BIO_DETECTOR_CONFIG.setdefault("groups", {})
    groups_map[str(gid)] = val
    try:
        _save_bio_detector_config()
    except Exception:
        logger.debug("BIO_GROUP: config save failed", exc_info=True)
    try:
        await ensure_bio_group_table()
        from sqlalchemy import text
        from app.db.session import SessionLocal
        async with SessionLocal() as session:
            await session.execute(text("""
                INSERT INTO bio_link_group_settings (chat_id, enabled, updated_at)
                VALUES (:chat_id, :enabled, CURRENT_TIMESTAMP)
                ON CONFLICT(chat_id) DO UPDATE SET
                    enabled=excluded.enabled,
                    updated_at=CURRENT_TIMESTAMP
            """), {"chat_id": gid, "enabled": int(val)})
            await session.commit()
    except Exception:
        logger.exception("BIO_GROUP: DB write failed for chat=%s", gid)
    return val


async def toggle_group_bio_detector(chat_id: int) -> bool:
    current = await is_group_bio_detector_enabled(int(chat_id))
    return await set_group_bio_detector_enabled(int(chat_id), not current)


def _bio_detector_separate_destination(source_chat_id):
    destination = BIO_DETECTOR_CONFIG.get("routes", {}).get(
        str(source_chat_id)
    )
    return int(destination) if destination is not None else None


def _classify_bio_link_type(bio_text: str) -> str:
    """Return a safe human-readable link category without exposing any raw URL."""
    text = str(bio_text or "")
    if re.search(r"(?i)\b(?:https?://|www\.)?(?:[a-z0-9-]+\.)*(?:youtube\.com|youtu\.be)\b", text):
        return "YouTube link"
    tg_matches = re.findall(r"(?i)(?:https?://|www\.)?(?:t\.me|telegram\.me)/([^\s/?#&]+)(?:\?([^\s#]*))?", text)
    if tg_matches:
        for slug, query in tg_matches:
            slug_clean = (slug or "").strip().lower()
            query_clean = (query or "").strip().lower()
            if slug_clean.startswith("+") or slug_clean == "joinchat":
                return "Telegram group link"
            if slug_clean.endswith("bot") or "start=" in query_clean:
                return "Telegram bot link"
        return "Telegram group link"
    if BIO_LINK_RE.search(text):
        return "Website link"
    return "Link"


BIO_LINK_RE = re.compile(
    r"(?i)(?:https?://|www\.|t\.me/|telegram\.me/|"
    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"(?:com|net|org|io|me|co|in|gg|app|dev|site|online|"
    r"xyz|info|biz|edu|gov|ai|live|pro|link|store|tech|"
    r"top|cloud|blog|club|fun|work|world|website|tv|cc|"
    r"ly|to|social|media|news|shop|today|life|chat|"
    r"academy|school|digital|agency|support|services|"
    r"team|zone|network|company|group|business|finance|"
    r"market|crypto|wiki|icu|pw|tk|ml|ga|cf|gq)\b)"
)


async def _is_group_admin(bot, chat_id, user_id):
    chat_id = int(chat_id)
    user_id = int(user_id)
    if _elisha_is_owner(user_id):
        return True
    try:
        from app.handlers.group_access import _ADMIN_CACHE_READY, _ADMIN_STATUS_CACHE
        if chat_id in _ADMIN_CACHE_READY:
            return _ADMIN_STATUS_CACHE.get((chat_id, user_id)) in ("creator", "administrator")
    except Exception:
        pass
    cached = ADMIN_CACHE.get(chat_id)
    now = time.monotonic()
    if cached and now - cached[0] < ADMIN_CACHE_SECONDS:
        return user_id in cached[1]

    lock = ADMIN_CACHE_LOCKS.setdefault(chat_id, asyncio.Lock())
    async with lock:
        cached = ADMIN_CACHE.get(chat_id)
        now = time.monotonic()
        if cached and now - cached[0] < ADMIN_CACHE_SECONDS:
            return user_id in cached[1]
        try:
            members = await bot.get_chat_administrators(chat_id)
            admin_ids = {
                int(item.user.id) for item in members
                if getattr(item, "status", None) in ("administrator", "creator")
            }
            ADMIN_CACHE[chat_id] = (time.monotonic(), admin_ids)
            return user_id in admin_ids
        except Exception as exc:
            logger.warning("Bio detector admin refresh failed chat=%s (%s)", chat_id, type(exc).__name__)
            return None


async def _get_user_bio(user_id, username=None):
    now = time.monotonic()
    cached = BIO_CACHE.get(user_id)

    if cached and now - cached[0] < BIO_CACHE_SECONDS:
        return cached[1]

    async with BIO_CACHE_LOCK:
        now = time.monotonic()
        cached = BIO_CACHE.get(user_id)

        if cached and now - cached[0] < BIO_CACHE_SECONDS:
            return cached[1]

        bio = ""

        try:
            client = _get_client()

            if client is None:
                return ""

            if not client.is_connected():
                await client.connect()

            if not await client.is_user_authorized():
                logger.warning("Bio detector: Telethon session is not authorized.")
                return ""

            entity = None

            if username:
                try:
                    entity = await client.get_entity(username)
                except Exception as exc:
                    logger.warning(
                        "Bio detector: username lookup failed for user %s (%s)",
                        user_id,
                        type(exc).__name__,
                    )

            if entity is None:
                try:
                    entity = await client.get_entity(user_id)
                except Exception as exc:
                    logger.warning(
                        "Bio detector: ID lookup failed for user %s (%s)",
                        user_id,
                        type(exc).__name__,
                    )

            if entity is not None:
                result = await client(GetFullUserRequest(entity))
                bio = (
                    getattr(result.full_user, "about", "") or ""
                ).strip()

        except Exception as exc:
            logger.warning(
                "Bio detector: could not retrieve bio for user %s (%s)",
                user_id,
                type(exc).__name__,
            )
            return ""

        BIO_CACHE[user_id] = (time.monotonic(), bio)

        if len(BIO_CACHE) > 5000:
            BIO_CACHE.clear()

        return bio


# ELISHA_BIO_WEBSITE_ALLOWLIST_V10
_BLOCKED_BIO_DOMAINS = (
    "t.me", "telegram.me", "telegram.dog", "tx.me",
    "discord.gg", "discord.com",
    "instagram.com", "instagr.am",
    "youtube.com", "youtu.be",
    "wa.me", "whatsapp.com", "chat.whatsapp.com",
    "twitter.com", "x.com",
    "facebook.com", "fb.com", "fb.watch",
    "snapchat.com", "tiktok.com", "threads.net",
    "linkedin.com", "pinterest.com", "reddit.com", "t.co",
    "bit.ly", "tinyurl.com", "goo.gl", "ow.ly", "rb.gy", "cutt.ly", "is.gd", "t.ly",
    "onlyfans.com", "fansly.com", "pornhub.com", "xvideos.com",
)

_URL_EXTRACT_RE = re.compile(
    r"(?:https?://|www\.)?[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+(?:/[^\s]*)?",
    re.IGNORECASE,
)


def _extract_bio_host(raw_url: str) -> str:
    s = str(raw_url or "").strip().lower()
    s = re.sub(r"^[a-z0-9+.-]+://", "", s)
    s = s.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    if "@" in s:
        s = s.split("@", 1)[-1]
    if ":" in s:
        s = s.split(":", 1)[0]
    if s.startswith("www."):
        s = s[4:]
    return s.strip(".")


def _is_allowed_website_url(raw_url: str) -> bool:
    host = _extract_bio_host(raw_url)
    if not host or "." not in host:
        return False
    if str(raw_url or "").strip().startswith("@"):
        return False
    for bad in _BLOCKED_BIO_DOMAINS:
        if host == bad or host.endswith("." + bad):
            return False
    tld = host.rsplit(".", 1)[-1]
    if not re.fullmatch(r"[a-z]{2,12}", tld):
        return False
    return True


def _bio_has_disallowed_link(bio_text: str) -> bool:
    txt = str(bio_text or "").strip()
    if not txt:
        return False
    found_any = False
    for m in _URL_EXTRACT_RE.finditer(txt):
        found_any = True
        token = m.group(0).rstrip(".,);!?]}>'\"")
        if not _is_allowed_website_url(token):
            return True
    if re.search(r"(?:t\.me/|telegram\.me/|joinchat/|\+)[a-zA-Z0-9_-]{3,}", txt, re.IGNORECASE):
        return True
    if not found_any and BIO_LINK_RE.search(txt):
        return True
    return False


async def bio_link_detector(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    # Skip edited messages, service/status updates, and anonymous channel/group posts
    if getattr(update, "edited_message", None) is not None:
        return

    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if not message or not chat or not user:
        return
    if chat.type not in ("group", "supergroup"):
        return
    if getattr(message, "sender_chat", None) is not None:
        return
    if _is_service_message(message):
        return

    cid = int(chat.id)
    uid = int(user.id)

    if not await is_group_bio_detector_enabled(cid):
        return

    if user.is_bot or _elisha_is_owner(uid):
        return

    admin_status = await _is_group_admin(context.bot, cid, uid)
    if admin_status is not False:
        return

    # Fast pre-lock checks: recently banned or 24h admin-unmute/dismiss grace cooldown!
    try:
        from app.services.moderation_shield import is_recently_banned as _is_rec_banned
        if _is_rec_banned(cid, uid):
            return
    except Exception:
        pass

    if _is_dismiss_cooldown_active(cid, uid):
        return

    # Serialize per-(chat_id, user_id) so burst messages NEVER send duplicate spam alerts!
    user_lock = _get_user_lock(cid, uid)
    if user_lock.locked():
        # Another message from this exact user is already being checked right now -> skip!
        return

    async with user_lock:
        # Re-check cooldowns inside lock (in case previous task just muted/alerted)
        if _is_dismiss_cooldown_active(cid, uid):
            return
        try:
            from app.services.moderation_shield import is_recently_banned as _is_rec_banned2
            if _is_rec_banned2(cid, uid):
                return
        except Exception:
            pass

        now_mono = time.monotonic()
        last_alert_mono = _RECENT_ALERT_TS.get((cid, uid), 0.0)

        alerted = context.application.bot_data.setdefault(ALERTED_KEY, set())
        tracked_key = (cid, uid)
        tracked_users = context.application.bot_data.setdefault(
            "bio_link_tracked_users", set()
        )
        was_tracked = (
            tracked_key in tracked_users
            or any(
                isinstance(item, tuple)
                and len(item) >= 2
                and int(item[0]) == cid
                and int(item[1]) == uid
                for item in alerted
            )
        )

        # If we already sent an alert very recently AND user isn't tracked for link-removal unmute, stop immediately!
        if (not was_tracked) and last_alert_mono > 0 and (now_mono - last_alert_mono) < ALERT_SPAM_COOLDOWN_SECONDS:
            return

        if was_tracked:
            BIO_CACHE.pop(uid, None)

        bio = await _get_user_bio(
            uid,
            getattr(user, "username", None),
        )

        # ELISHA_LINK_TYPES_V100_1
        from app.services.link_type_rules import check_links_allowed as _bio_check_ltr_v100
        has_link, _bio_cat_key, _bio_cat_label, _bio_is_scam = _bio_check_ltr_v100(
            cid,
            bio,
            scope="bio",
            chat_username=getattr(chat, "username", None),
            chat_invite_link=getattr(chat, "invite_link", None),
            bot_username=getattr(context.bot, "username", None),
        )

        source_thread_id = _extract_topic_thread_id(message)

        if not has_link:
            for stale in [
                x for x in alerted
                if isinstance(x, tuple)
                and len(x) >= 2
                and int(x[0]) == cid
                and int(x[1]) == uid
            ]:
                alerted.discard(stale)
            tracked_users.discard(tracked_key)
            _RECENT_ALERT_TS.pop((cid, uid), None)

            if was_tracked:
                try:
                    member_now = await context.bot.get_chat_member(cid, uid)
                    if str(getattr(member_now, "status", "") or "").lower() == "restricted":
                        safe_member_name = escape(user.first_name or "Unknown")
                        await _restore_member_permissions_cleanly(context.bot, cid, uid)
                        unmute_kwargs = {
                            "chat_id": cid,
                            "text": (
                                f"🔊 <b>Automatically Unmuted</b>\n\n"
                                f"👤 <b>Member:</b> <a href=\"tg://user?id={uid}\">{safe_member_name}</a>\n"
                                f"🆔 <b>User ID:</b> <code>{uid}</code>\n"
                                f"✅ <b>Reason:</b> Link removed from profile bio. Messaging permission has been restored."
                            ),
                            "parse_mode": "HTML",
                        }
                        if source_thread_id is not None:
                            unmute_kwargs["message_thread_id"] = source_thread_id
                        await context.bot.send_message(**unmute_kwargs)
                except Exception as exc:
                    logger.warning(
                        "Bio Link Detector: auto-unmute check failed user=%s chat=%s (%s)",
                        uid,
                        cid,
                        type(exc).__name__,
                    )
            return

        # Anti-spam check: never re-alert within cooldown window even if mute lagged or failed!
        if last_alert_mono > 0 and (time.monotonic() - last_alert_mono) < ALERT_SPAM_COOLDOWN_SECONDS:
            return

        detected_link_type = _bio_cat_label or _classify_bio_link_type(bio)

        currently_muted = False
        try:
            member_now = await context.bot.get_chat_member(cid, uid)
            m_status = str(getattr(member_now, "status", "") or "").lower()
            # CRITICAL BAN-SHIELD: NEVER call restrict_chat_member on banned (kicked), left, or admin users!
            if m_status in ("kicked", "banned", "left", "administrator", "creator"):
                tracked_users.discard(tracked_key)
                return
            if (
                m_status == "restricted"
                and getattr(member_now, "can_send_messages", None) is False
            ):
                currently_muted = True
        except Exception:
            currently_muted = False

        fingerprint = hashlib.sha256(bio.encode("utf-8")).hexdigest()[:16]
        alert_key = (cid, uid, fingerprint)

        # Already alerted for this exact bio link -> NEVER spam again!
        if alert_key in alerted:
            if not currently_muted:
                # Quietly re-apply mute without sending duplicate alert cards!
                with contextlib.suppress(Exception):
                    await context.bot.restrict_chat_member(
                        chat_id=cid,
                        user_id=uid,
                        permissions=ChatPermissions(can_send_messages=False),
                    )
            _RECENT_ALERT_TS[(cid, uid)] = time.monotonic()
            return

        # Mark alerted & cooldown BEFORE network send so concurrent tasks can never duplicate!
        _RECENT_ALERT_TS[(cid, uid)] = time.monotonic()
        if len(_RECENT_ALERT_TS) > 3000:
            cutoff = time.monotonic() - ALERT_SPAM_COOLDOWN_SECONDS
            for k in [kk for kk, v in _RECENT_ALERT_TS.items() if v < cutoff]:
                _RECENT_ALERT_TS.pop(k, None)

        mute_succeeded = False
        try:
            m_res = await context.bot.restrict_chat_member(
                chat_id=cid,
                user_id=uid,
                permissions=ChatPermissions(can_send_messages=False),
            )
            if m_res is False:
                # Blocked by Global Ban-Shield (user was just banned by another guard!) -> stay silent!
                tracked_users.discard(tracked_key)
                return
            mute_succeeded = True
            auto_mute_result = (
                f"🔇 <b>Automatic Mute:</b> Muted indefinitely until the link is removed from bio.\n"
                f"🔗 <b>Detected Type:</b> {escape(detected_link_type)}\n"
                f"📌 <b>Reason:</b> A {escape(detected_link_type)} was found in your profile bio."
            )
            logger.warning(
                "Bio Link Detector: auto-muted user=%s chat=%s until bio link is removed (type=%s)",
                uid,
                cid,
                detected_link_type,
            )
        except Exception as exc:
            auto_mute_result = (
                "⚠️ <b>Automatic Mute Failed:</b> "
                f"{escape(type(exc).__name__)}. Please check bot permissions."
            )
            logger.exception(
                "Bio Link Detector: automatic mute failed for user=%s chat=%s",
                uid,
                cid,
            )

        for stale in [
            x for x in alerted
            if isinstance(x, tuple)
            and len(x) >= 2
            and int(x[0]) == cid
            and int(x[1]) == uid
        ]:
            alerted.discard(stale)
        alerted.add(alert_key)
        if mute_succeeded:
            tracked_users.add(tracked_key)
        if len(alerted) > 5000:
            alerted.clear()
            alerted.add(alert_key)

        name = escape(user.first_name or "Unknown")
        profile = f'<a href="tg://user?id={uid}">{name}</a>'
        group_name = escape(chat.title or "Unknown Group")

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "👢 KICK",
                    callback_data=f"bio:kick:{cid}:{uid}",
                    style="danger",
                ),
                InlineKeyboardButton(
                    "🔨 BAN",
                    callback_data=f"bio:ban:{cid}:{uid}",
                    style="danger",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🔊 UNMUTE",
                    callback_data=f"bio:unmute:{cid}:{uid}",
                    style="success",
                ),
            ],
        ])

        try:
            source_warning = (
                f"⚠️ <b>Bio Link Detected</b>\n\n"
                f"👤 <b>Member:</b> {profile}\n"
                f"🆔 <b>User ID:</b> <code>{uid}</code>\n"
                f"{auto_mute_result}\n\n"
                f"📌 <b>Reason:</b> Your profile bio contains a {escape(detected_link_type)}. "
                f"Please remove the link from your bio to restore messaging access."
            )
            source_send_kwargs = {
                "chat_id": cid,
                "text": source_warning,
                "parse_mode": "HTML",
                "reply_markup": keyboard,
            }
            if source_thread_id is not None:
                source_send_kwargs["message_thread_id"] = source_thread_id
            source_alert_message = await context.bot.send_message(**source_send_kwargs)
            _remember_bio_alert(
                cid,
                uid,
                source_alert_message.chat_id,
                source_alert_message.message_id,
                source_thread_id=source_thread_id,
                has_thread_info=True,
            )

            destination_chat_id = _bio_detector_separate_destination(cid)
            if destination_chat_id is not None and destination_chat_id != cid:
                destination_text = (
                    f"⚠️ <b>BIO LINK DETECTED</b>\n\n"
                    f"👥 <b>Source Group:</b> {group_name}\n"
                    f"👤 <b>Member:</b> {profile}\n"
                    f"🆔 <b>User ID:</b> <code>{uid}</code>\n\n"
                    f"{auto_mute_result}\n"
                    f"🔗 <b>Detected Type:</b> {escape(detected_link_type)}\n"
                    f"⏱️ <b>Mute Duration:</b> Until bio link is removed\n"
                    f"Reason: A {escape(detected_link_type)} was found in the member's profile bio."
                )
                destination_alert_message = await context.bot.send_message(
                    chat_id=destination_chat_id,
                    text=destination_text,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
                _remember_bio_alert(
                    cid,
                    uid,
                    destination_alert_message.chat_id,
                    destination_alert_message.message_id,
                    source_thread_id=source_thread_id,
                    has_thread_info=True,
                )
        except Exception:
            logger.exception(
                "Bio Link Detector could not send alert in source chat %s",
                cid,
            )


async def bio_link_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if not query or not query.message:
        return

    parts = (query.data or "").split(":")

    if len(parts) != 4 or parts[0] != "bio":
        return

    action = parts[1]

    try:
        chat_id = int(parts[2])
        target_id = int(parts[3])
    except ValueError:
        await query.answer("Invalid action.", show_alert=True)
        return

    # Alert may be displayed in a configured destination group.
    # Actions still apply to the originating/source group.
    allowed_alert_chats = {
        chat_id,
        _bio_detector_destination(chat_id),
    }
    clicked_chat_id = int(query.message.chat.id)
    clicked_msg_id = int(query.message.message_id)

    if clicked_chat_id not in allowed_alert_chats:
        await query.answer("Invalid alert.", show_alert=True)
        return

    if not await _is_group_admin(context.bot, chat_id, query.from_user.id):
        await query.answer(
            "🚫 Only group admins can use this.",
            show_alert=True,
        )
        return

    if action == "dismiss":
        try:
            clear_bio_mute_state(chat_id, target_id, bot_data=context.application.bot_data, grant_cooldown=True)
            await query.answer("✅ Alerts for this member are paused for 24 hours.")
            await asyncio.sleep(2)
            with contextlib.suppress(Exception):
                await query.message.delete()
        except Exception:
            logger.exception("BIO_DISMISS: deletion failed")
        return

    if action not in ("mute", "unmute", "ban", "kick"):
        await query.answer("Invalid action.", show_alert=True)
        return

    # Protect the bot owners.
    if target_id in OWNER_IDS or _elisha_is_owner(target_id):
        await query.answer("🛡️ This user is protected.", show_alert=True)
        return

    # Resolve EXACT original source topic BEFORE pruning the alert registry!
    if clicked_chat_id == chat_id:
        has_thread_info = True
        announce_thread_id = _extract_topic_thread_id(query.message)
    else:
        has_thread_info, announce_thread_id = _lookup_alert_source_thread(
            chat_id, target_id, clicked_chat_id, clicked_msg_id
        )

    try:
        target = await context.bot.get_chat_member(chat_id, target_id)
        t_status = str(getattr(target, "status", "") or "").lower()

        if t_status in ("administrator", "creator"):
            await query.answer("🛡️ Administrators and the group owner are protected.", show_alert=True)
            return

        if t_status in ("left", "kicked", "banned"):
            await query.answer("This member is no longer in the group.", show_alert=True)
            # Also clear buttons on this stale alert card right away!
            with contextlib.suppress(Exception):
                await query.edit_message_reply_markup(reply_markup=None)
            return

        if action == "mute":
            await context.bot.restrict_chat_member(
                chat_id=chat_id,
                user_id=target_id,
                permissions=ChatPermissions(can_send_messages=False),
            )
            result = "🔇 Member muted until the link is removed from their bio."

        elif action == "unmute":
            # 1. Restore full group permissions IMMEDIATELY!
            ok_unmute = await _restore_member_permissions_cleanly(context.bot, chat_id, target_id)
            if not ok_unmute:
                await query.answer("⚠️ Could not unmute this member (may already be banned/left).", show_alert=True)
                return

            # 2. Clear Bio-Link caches + set 24h grace cooldown immediately
            clear_bio_mute_state(chat_id, target_id, bot_data=context.application.bot_data, grant_cooldown=True)

            # 3. Also sweep any auxiliary mute records (ban-words, spam, captcha, smart-AI, non-owner personal mute)
            with contextlib.suppress(Exception):
                from app.services.moderation_shield import unmute_user_across_all_systems
                await unmute_user_across_all_systems(
                    context.bot,
                    chat_id,
                    target_id,
                    bot_data=context.application.bot_data,
                    target_member=None,
                )
            with contextlib.suppress(Exception):
                from app.db.session import SessionLocal
                from app.models.group_personal_mute import GroupPersonalMute
                from app.handlers.personal_mute import _remove_mute as _pm_rm
                async with SessionLocal() as _pms:
                    _pm_row = await _pms.get(GroupPersonalMute, {"chat_id": int(chat_id), "user_id": int(target_id)})
                if _pm_row is not None and (not _elisha_is_owner(_pm_row.muted_by or 0) or _elisha_is_owner(query.from_user.id)):
                    await _pm_rm(chat_id, target_id)

            result = "🔊 Member unmuted & 24h bio-link grace cooldown applied."

        elif action == "kick":
            await context.bot.ban_chat_member(chat_id=chat_id, user_id=target_id)
            await context.bot.unban_chat_member(chat_id=chat_id, user_id=target_id, only_if_banned=True)
            clear_bio_mute_state(chat_id, target_id, bot_data=context.application.bot_data, grant_cooldown=False)
            result = "👢 Member kicked from the group."

        else:  # ban
            await context.bot.ban_chat_member(chat_id=chat_id, user_id=target_id)
            clear_bio_mute_state(chat_id, target_id, bot_data=context.application.bot_data, grant_cooldown=False)
            result = "🔨 Member banned."

        # ── STEP A: Instant popup + Instant edit of the clicked alert card (removes buttons right away!) ──
        with contextlib.suppress(Exception):
            await query.answer(result, show_alert=True)

        try:
            original_html = query.message.text_html
            if not original_html:
                original_html = escape(query.message.text or "")
            updated_text = f"{original_html}\n\n<b>Action Result:</b> {escape(result)}"
            await query.edit_message_text(
                text=updated_text,
                parse_mode="HTML",
                reply_markup=None,
            )
        except Exception:
            with contextlib.suppress(Exception):
                await query.edit_message_reply_markup(reply_markup=None)

        # ── STEP B: Clear any other older duplicate alert buttons in BACKGROUND (never blocks UI!) ──
        asyncio.create_task(
            _clear_related_bio_alert_buttons(
                context.bot,
                chat_id,
                target_id,
                exclude_chat_id=clicked_chat_id,
                exclude_message_id=clicked_msg_id,
            )
        )

        # ── STEP C: Send clean announcement to the EXACT original topic (NEVER dump into General!) ──
        try:
            display_name = target.user.full_name or "Member"
            linked_name = f'<a href="tg://user?id={target_id}">{escape(display_name)}</a>'

            if action == "unmute":
                announcement = f"🔊 {linked_name} was unmuted by an admin."
            elif action == "kick":
                announcement = f"👢 {linked_name} was kicked by an admin."
            elif action == "ban":
                announcement = f"🚫 {linked_name} was banned by an admin."
            else:
                announcement = None

            if announcement:
                should_post_in_source = True
                # If clicked from a routed destination group & we do NOT know the original topic (legacy pre-v117.1 alert),
                # check if the source group is a Forum — if so, NEVER dump blindly into its General topic!
                if clicked_chat_id != chat_id and not has_thread_info:
                    try:
                        src_chat_info = await context.bot.get_chat(chat_id)
                        if bool(getattr(src_chat_info, "is_forum", False)):
                            should_post_in_source = False
                    except Exception:
                        pass

                if should_post_in_source:
                    send_kwargs = {
                        "chat_id": chat_id,
                        "text": announcement,
                        "parse_mode": "HTML",
                    }
                    if announce_thread_id is not None:
                        send_kwargs["message_thread_id"] = announce_thread_id
                    await context.bot.send_message(**send_kwargs)

                # Route "Who" attribution privately to Owner DM in background
                async def _send_who_bg():
                    try:
                        from app.handlers.ban_words import _send_owner_mod_who_dm
                        _bio_gtitle = str(getattr(getattr(query.message, "chat", None), "title", None) or chat_id)
                        _bio_act_lbl = (
                            "🔓 Unmuted by an admin"
                            if action == "unmute"
                            else ("🚫 Banned by an admin" if action == "ban" else "👢 Kicked by an admin")
                        )
                        await _send_owner_mod_who_dm(
                            context.bot,
                            chat_id=chat_id,
                            group_title=_bio_gtitle,
                            action_label=_bio_act_lbl,
                            target_id=target_id,
                            target_name=display_name,
                            admin_id=query.from_user.id,
                            source_label="Bio Link Detector",
                            thread_id=announce_thread_id,
                        )
                    except Exception:
                        pass

                asyncio.create_task(_send_who_bg())
        except Exception:
            logger.exception("Bio Link Detector: post-action announcement failed")

    except Exception:
        logger.exception(
            "Bio Link Detector action failed: %s for %s in %s",
            action,
            target_id,
            chat_id,
        )
        with contextlib.suppress(Exception):
            await query.answer(
                "Action failed. Check the bot's admin permissions.",
                show_alert=True,
            )
