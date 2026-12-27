# -*- coding: utf-8 -*-
"""app/services/moderation_shield.py — ELISHA v117.0 Global Ban-Shield & Unified All-System Unmute Engine.

Prevents TWO major moderation bugs across the ENTIRE codebase:
  1. BAN -> AUTO-UNBAN BUG:
     In Telegram Bot API, calling `restrict_chat_member()` on a `kicked` (banned) user UNBANS them
     and turns them into a `restricted` member (`+ Read messages`).
     `install_moderation_shield(bot)` wraps `type(bot)` (PTB v22 `__slots__`-safe) so:
       - Any `ban_chat_member()` immediately registers `(chat_id, user_id)` in a fast RAM Ban-Shield
         AND purges stale mute records (personal mute, spam mute, bio-link tracking, ban-word mute,
         join-captcha pending, /chup lock) in the background.
       - Any `unban_chat_member()` clears the RAM Ban-Shield for `(chat_id, user_id)` (keeps kicks/unbans working).
       - Any `restrict_chat_member()` anywhere in ELISHA is blocked if the target was just banned OR
         currently has Telegram status `kicked` / `banned` / `left`.
  2. UNIFIED `/unmute` ACROSS ALL MUTE CACHES & TELEGRAM RESTRICTIONS:
     `unmute_user_across_all_systems()` clears Bio-Link mute (+24h dismiss cooldown), Ban-Word mute,
     Group Spam mute, Join-Captcha pending mute, Smart AI mute, Owner NL media blocks, AND restores
     live Telegram `restricted` permissions!
"""
from __future__ import annotations

import asyncio
import contextlib
import functools
import logging
import time
from typing import Any

from telegram import ChatPermissions

logger = logging.getLogger("elisha.moderation_shield")

_RECENTLY_BANNED: dict[tuple[int, int], float] = {}  # (chat_id, user_id) -> monotonic ts
_BAN_SHIELD_TTL_SEC = 180.0

_CORE_SEND_FIELDS = (
    "can_send_messages",
    "can_send_audios",
    "can_send_documents",
    "can_send_photos",
    "can_send_videos",
    "can_send_video_notes",
    "can_send_voice_notes",
    "can_send_polls",
    "can_send_other_messages",
)

_FULL_CHAT_PERMS = ChatPermissions(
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


def _prune_ban_shield(now: float) -> None:
    if len(_RECENTLY_BANNED) > 600:
        cutoff = now - _BAN_SHIELD_TTL_SEC
        for k in [kk for kk, ts in _RECENTLY_BANNED.items() if ts < cutoff]:
            _RECENTLY_BANNED.pop(k, None)


def mark_recently_banned(chat_id: int, user_id: int) -> None:
    now = time.monotonic()
    _RECENTLY_BANNED[(int(chat_id), int(user_id))] = now
    _prune_ban_shield(now)


def clear_recently_banned(chat_id: int, user_id: int) -> None:
    _RECENTLY_BANNED.pop((int(chat_id), int(user_id)), None)


def is_recently_banned(chat_id: int, user_id: int) -> bool:
    ts = _RECENTLY_BANNED.get((int(chat_id), int(user_id)))
    if ts is None:
        return False
    if (time.monotonic() - ts) <= _BAN_SHIELD_TTL_SEC:
        return True
    _RECENTLY_BANNED.pop((int(chat_id), int(user_id)), None)
    return False


def _status_is_absent_or_banned(status: Any) -> bool:
    st = str(status or "").strip().lower()
    return st in ("kicked", "banned", "left") or "kicked" in st or "banned" in st


def _extract_chat_user_ids(args: tuple, kwargs: dict) -> tuple[int | None, int | None]:
    raw_cid = kwargs.get("chat_id")
    raw_uid = kwargs.get("user_id")
    if raw_cid is None and len(args) >= 2:
        raw_cid = args[1]
    if raw_uid is None and len(args) >= 3:
        raw_uid = args[2]
    try:
        cid = int(raw_cid) if raw_cid is not None else None
    except Exception:
        cid = None
    try:
        uid = int(raw_uid) if raw_uid is not None else None
    except Exception:
        uid = None
    return cid, uid


async def purge_user_mutes_on_ban(chat_id: int, user_id: int, bot_data: dict[str, Any] | None = None) -> None:
    """Silently remove stale mute/tracking rows when a user is banned so expiry workers never unban them."""
    cid, uid = int(chat_id), int(user_id)
    if cid >= 0 or uid <= 0:
        return

    with contextlib.suppress(Exception):
        from app.handlers.personal_mute import _remove_mute
        await _remove_mute(cid, uid)

    with contextlib.suppress(Exception):
        from app.handlers import chup_lock as _cl
        if (cid, uid) in getattr(_cl, "_LOCKED", set()):
            await _cl._clear_chup_lock(cid, uid)

    with contextlib.suppress(Exception):
        from app.handlers.ban_words import _clear_active_mute
        await _clear_active_mute(cid, uid)

    with contextlib.suppress(Exception):
        from app.handlers.bio_link_detector import clear_bio_mute_state
        clear_bio_mute_state(cid, uid, bot_data=bot_data, grant_cooldown=False)

    with contextlib.suppress(Exception):
        from sqlalchemy import text as _sqlt
        from app.db.session import SessionLocal
        async with SessionLocal() as session:
            with contextlib.suppress(Exception):
                await session.execute(
                    _sqlt("DELETE FROM group_spam_restrictions WHERE chat_id = :c AND user_id = :u"),
                    {"c": cid, "u": uid},
                )
            with contextlib.suppress(Exception):
                await session.execute(
                    _sqlt("DELETE FROM join_captcha_pending WHERE chat_id = :c AND user_id = :u"),
                    {"c": cid, "u": uid},
                )
            await session.commit()

    if isinstance(bot_data, dict):
        with contextlib.suppress(Exception):
            sm = bot_data.get("smart_ai_mutes")
            if isinstance(sm, dict):
                sm.pop((cid, uid), None)


def install_moderation_shield(bot) -> bool:
    """Install class-level Global Ban-Shield on PTB v22 ExtBot (idempotent, __slots__-safe)."""
    if bot is None:
        return False
    bot_cls = type(bot)
    if getattr(bot_cls, "_elisha_ban_shield_v117", False):
        return True

    orig_ban = getattr(bot_cls, "ban_chat_member", None)
    orig_unban = getattr(bot_cls, "unban_chat_member", None)
    orig_restrict = getattr(bot_cls, "restrict_chat_member", None)
    if not (callable(orig_ban) and callable(orig_unban) and callable(orig_restrict)):
        return False

    @functools.wraps(orig_ban)
    async def _shield_ban(self, *args, **kwargs):
        cid, uid = _extract_chat_user_ids(args, kwargs)
        if cid is not None and uid is not None and cid < 0 and uid > 0:
            mark_recently_banned(cid, uid)
        try:
            res = await orig_ban(self, *args, **kwargs)
        except Exception:
            if cid is not None and uid is not None:
                clear_recently_banned(cid, uid)
            raise
        if cid is not None and uid is not None and cid < 0 and uid > 0:
            with contextlib.suppress(Exception):
                asyncio.create_task(purge_user_mutes_on_ban(cid, uid))
        return res

    @functools.wraps(orig_unban)
    async def _shield_unban(self, *args, **kwargs):
        cid, uid = _extract_chat_user_ids(args, kwargs)
        if cid is not None and uid is not None:
            clear_recently_banned(cid, uid)
        return await orig_unban(self, *args, **kwargs)

    @functools.wraps(orig_restrict)
    async def _shield_restrict(self, *args, **kwargs):
        cid, uid = _extract_chat_user_ids(args, kwargs)
        if cid is not None and uid is not None and cid < 0 and uid > 0:
            if is_recently_banned(cid, uid):
                logger.warning(
                    "BAN_SHIELD_BLOCKED_RESTRICT (recent ban) chat=%s user=%s",
                    cid,
                    uid,
                )
                return False
            try:
                cm = await self.get_chat_member(chat_id=cid, user_id=uid)
                if _status_is_absent_or_banned(getattr(cm, "status", None)):
                    logger.warning(
                        "BAN_SHIELD_BLOCKED_RESTRICT (live status=%s) chat=%s user=%s",
                        getattr(cm, "status", None),
                        cid,
                        uid,
                    )
                    return False
            except Exception:
                pass
        return await orig_restrict(self, *args, **kwargs)

    setattr(bot_cls, "ban_chat_member", _shield_ban)
    setattr(bot_cls, "unban_chat_member", _shield_unban)
    setattr(bot_cls, "restrict_chat_member", _shield_restrict)
    setattr(bot_cls, "_elisha_ban_shield_v117", True)
    print(f"🛡️ ELISHA Global Ban-Shield v117 ARMED on {bot_cls.__name__} (zero ban->auto-unban)", flush=True)
    return True


def _is_member_telegram_restricted(member: Any) -> bool:
    if member is None:
        return False
    status = str(getattr(member, "status", "") or "").strip().lower()
    if status != "restricted":
        return False
    if getattr(member, "can_send_messages", None) is False:
        return True
    for fld in _CORE_SEND_FIELDS:
        if getattr(member, fld, None) is False:
            return True
    return False


async def _get_restore_permissions_for_chat(bot, chat_id: int) -> ChatPermissions:
    try:
        chat_obj = await bot.get_chat(int(chat_id))
        gp = getattr(chat_obj, "permissions", None)
        if gp is not None and getattr(gp, "can_send_messages", None) is True:
            return gp
    except Exception:
        pass
    return _FULL_CHAT_PERMS


async def unmute_user_across_all_systems(
    bot,
    chat_id: int,
    target_id: int,
    *,
    bot_data: dict[str, Any] | None = None,
    target_member: Any = None,
) -> tuple[bool, list[str]]:
    """Sweep & clear EVERY auxiliary mute source (Bio-Link, Ban-Words, Spam, Captcha, Smart AI,
    Owner NL media block, and live Telegram `restricted` permissions).

    Returns `(unmuted_anything: bool, cleared_sources: list[str])`.
    Never touches banned (`kicked`) or `left` users.
    """
    cid, uid = int(chat_id), int(target_id)
    cleared: list[str] = []

    if target_member is None:
        with contextlib.suppress(Exception):
            target_member = await bot.get_chat_member(chat_id=cid, user_id=uid)

    if target_member is not None and _status_is_absent_or_banned(getattr(target_member, "status", None)):
        return False, []

    # 1. Bio-Link Detector state + 24h dismiss cooldown
    with contextlib.suppress(Exception):
        from app.handlers.bio_link_detector import clear_bio_mute_state
        if clear_bio_mute_state(cid, uid, bot_data=bot_data, grant_cooldown=True):
            cleared.append("bio_link")

    # 2. Ban-Words active mute DB + cache
    with contextlib.suppress(Exception):
        from sqlalchemy import text as _sqlt
        from app.db.session import SessionLocal
        from app.handlers import ban_words as _bw
        had_bw_cache = (cid, uid) in getattr(_bw, "_ACTIVE_MUTE_CACHE", {})
        had_bw_db = False
        async with SessionLocal() as session:
            with contextlib.suppress(Exception):
                res = await session.execute(
                    _sqlt("DELETE FROM ban_word_mutes WHERE chat_id = :c AND user_id = :u"),
                    {"c": cid, "u": uid},
                )
                had_bw_db = bool(getattr(res, "rowcount", 0))
                await session.commit()
        if hasattr(_bw, "_ACTIVE_MUTE_CACHE"):
            _bw._ACTIVE_MUTE_CACHE.pop((cid, uid), None)
        if had_bw_cache or had_bw_db:
            cleared.append("ban_words")

    # 3. Group Spam Restriction & Join Captcha pending rows
    with contextlib.suppress(Exception):
        from sqlalchemy import text as _sqlt
        from app.db.session import SessionLocal
        async with SessionLocal() as session:
            with contextlib.suppress(Exception):
                r_sp = await session.execute(
                    _sqlt("DELETE FROM group_spam_restrictions WHERE chat_id = :c AND user_id = :u"),
                    {"c": cid, "u": uid},
                )
                if getattr(r_sp, "rowcount", 0):
                    cleared.append("group_spam")
            with contextlib.suppress(Exception):
                r_jc = await session.execute(
                    _sqlt("DELETE FROM join_captcha_pending WHERE chat_id = :c AND user_id = :u"),
                    {"c": cid, "u": uid},
                )
                if getattr(r_jc, "rowcount", 0):
                    cleared.append("join_captcha")
            await session.commit()

    # 4. Smart AI auto-delete mute cache
    if isinstance(bot_data, dict):
        with contextlib.suppress(Exception):
            sm = bot_data.get("smart_ai_mutes")
            if isinstance(sm, dict) and (cid, uid) in sm:
                sm.pop((cid, uid), None)
                cleared.append("smart_ai")

    # 5. Owner NL per-user media blocks
    with contextlib.suppress(Exception):
        from app.services.owner_mod_store import get_user_media_blocks, remove_user_media_block
        if get_user_media_blocks(cid, uid):
            remove_user_media_block(cid, uid, ["all"])
            cleared.append("media_block")

    # 6. Live Telegram native `restricted` status
    if _is_member_telegram_restricted(target_member):
        try:
            perms = await _get_restore_permissions_for_chat(bot, cid)
            ok = await bot.restrict_chat_member(
                chat_id=cid,
                user_id=uid,
                permissions=perms,
            )
            if ok is not False:
                cleared.append("telegram_restricted")
                with contextlib.suppress(Exception):
                    from app.handlers.bio_link_detector import _set_dismiss_cooldown
                    _set_dismiss_cooldown(cid, uid)
        except Exception as exc:
            logger.warning("UNIFIED_UNMUTE_RESTRICT_RESTORE_FAILED chat=%s user=%s err=%s", cid, uid, exc)

    return bool(cleared), cleared
