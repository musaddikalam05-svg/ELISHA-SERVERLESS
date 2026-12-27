# -*- coding: utf-8 -*-
"""ELISHA Channel Whisper Resolver & Ownership Verifier (v103.0).

Solves ALL Channel Whisper limitations cleanly across both Inline & Command engines:
1. Parses negative Channel IDs (`-100...`), Channel `@username`, and `t.me/<channel>` links.
2. Resolves live Channel info via `bot.get_chat` (with 120s RAM cache + SQLite `wh_channels` backup).
3. Verifies whether a clicking `user_id` is Creator/Admin of a target Channel:
   - Layer 1: Live Telegram `bot.get_chat_member(channel_id, user_id)` (`creator` / `administrator`)
     -> Auto-caches verified ownership in `wh_channel_links`!
   - Layer 2: Stored verified link in `wh_channel_links` (works EVEN when bot isn't admin in that channel!)
   - Layer 3: Linked discussion group fallback (if channel is linked to the current supergroup and user is group creator)
4. Zero-Admin 5-Second Channel Bio Verification (`/linkchannel` & `/start chlink_...`):
   - Lets ANY public channel owner verify their channel without needing to add ELISHA as channel admin!
"""
from __future__ import annotations

import asyncio
import html
import re
import time
from typing import Any

from app.services import whisper_store as wstore

CHANNEL_ID_RE = re.compile(r"^-100\d{5,15}$")
USER_ID_RE = re.compile(r"^\d{5,15}$")
ANY_ID_RE = re.compile(r"^(?:-100\d{5,15}|\d{5,15})$")
TG_LINK_RE = re.compile(r"(?i)^(?:https?://)?(?:www\.)?(?:t|telegram)\.(?:me|dog)/(?:c/(\d{5,15})(?:/\d+)?|([A-Za-z][A-Za-z0-9_]{3,31})(?:/\d+)?)$")

# (key_str) -> (expiry_monotonic, chat_info_dict_or_None)
_CHAT_CACHE: dict[str, tuple[float, dict[str, Any] | None]] = {}
# (channel_id, user_id) -> (expiry_monotonic, is_admin_bool)
_ADMIN_CACHE: dict[tuple[int, int], tuple[float, bool]] = {}


def is_channel_id(val: Any) -> bool:
    try:
        iv = int(val)
        return iv <= -1000000000
    except Exception:
        return False


def normalize_target_token(raw: str) -> str:
    """Normalize `https://t.me/c/1234567890/5` -> `-1001234567890`, `t.me/x_myra` -> `@x_myra`."""
    s = str(raw or "").strip()
    if not s:
        return ""
    m = TG_LINK_RE.match(s)
    if m:
        if m.group(1):
            return f"-100{m.group(1)}"
        if m.group(2):
            return f"@{m.group(2)}"
    return s


def format_channel_or_user_mention(
    target_id: int,
    label: str,
    username: str = "",
    *,
    is_channel: bool = False,
) -> str:
    """Safe HTML link for BOTH Users (`tg://user?id=`) AND Channels (`https://t.me/...`)."""
    uname = str(username or "").lstrip("@").strip()
    clean_lbl = html.escape(str(label or (f"@{uname}" if uname else f"ID {target_id}")).strip()[:52])
    ch_flag = is_channel or is_channel_id(target_id)

    if ch_flag:
        if uname:
            return f'<a href="https://t.me/{html.escape(uname)}">📢 {clean_lbl}</a>'
        if is_channel_id(target_id):
            internal = str(int(target_id))[4:]
            return f'<a href="https://t.me/c/{internal}/1">📢 {clean_lbl}</a>'
        return f"📢 <b>{clean_lbl}</b>"

    if target_id and int(target_id) > 0:
        return f'<a href="tg://user?id={int(target_id)}">{clean_lbl}</a>'
    if uname:
        return f"@{html.escape(uname)}"
    return clean_lbl


async def resolve_chat_live(bot: Any, ref: int | str) -> dict[str, Any] | None:
    """Resolve channel/group/user via `bot.get_chat` with 120s RAM cache & SQLite fallback."""
    key = str(ref).strip().lower()
    if not key:
        return None
    now = time.monotonic()
    cached = _CHAT_CACHE.get(key)
    if cached and now < cached[0]:
        return cached[1]

    # DB fast lookup first for known channels
    db_hit = None
    if CHANNEL_ID_RE.match(key):
        db_hit = await asyncio.to_thread(wstore.find_channel_by_id, int(key))
    elif key.startswith("@"):
        db_hit = await asyncio.to_thread(wstore.find_channel_by_username, key)

    info: dict[str, Any] | None = None
    if bot is not None:
        try:
            chat_arg: int | str = int(key) if ANY_ID_RE.match(key) else (key if key.startswith("@") else f"@{key}")
            ch = await bot.get_chat(chat_arg)
            if ch is not None:
                cid = int(getattr(ch, "id", 0) or 0)
                ctype = str(getattr(ch, "type", "") or "").lower()
                cuname = str(getattr(ch, "username", "") or "").lstrip("@")
                ctitle = str(getattr(ch, "title", "") or getattr(ch, "full_name", "") or getattr(ch, "first_name", "") or "").strip()
                cdesc = str(getattr(ch, "description", "") or getattr(ch, "bio", "") or "").strip()
                linked = int(getattr(ch, "linked_chat_id", 0) or 0)
                info = {
                    "id": cid,
                    "type": ctype,
                    "username": cuname,
                    "title": ctitle or (f"@{cuname}" if cuname else f"Chat {cid}"),
                    "description": cdesc,
                    "linked_chat_id": linked,
                    "is_channel": (ctype == "channel") or is_channel_id(cid),
                }
                if cid < 0 and ctype in ("channel", "supergroup", "group"):
                    await asyncio.to_thread(wstore.upsert_channel, cid, cuname or None, info["title"], ctype)
        except Exception:
            info = None

    if info is None and db_hit:
        info = {
            "id": int(db_hit["channel_id"]),
            "type": str(db_hit.get("chat_type") or "channel"),
            "username": str(db_hit.get("username") or ""),
            "title": str(db_hit.get("title") or f"Channel {db_hit['channel_id']}"),
            "description": "",
            "linked_chat_id": 0,
            "is_channel": True,
        }

    ttl = 120.0 if info else 25.0
    _CHAT_CACHE[key] = (now + ttl, info)
    if len(_CHAT_CACHE) > 2000:
        _CHAT_CACHE.clear()
    return info


async def verify_user_owns_channel(
    bot: Any,
    user_id: int,
    *,
    channel_id: int = 0,
    channel_username: str = "",
    current_chat_id: int = 0,
) -> tuple[bool, bool, str]:
    """Check if `user_id` is authorized to open a whisper targeted at a channel.

    Returns: `(authorized, is_confirmed_channel, resolved_channel_ref)`.
    - `authorized=True`  -> user is verified Creator/Admin of that channel!
    - `is_confirmed_channel=True` & `authorized=False` -> target IS a channel, user isn't verified yet
      (caller can show the 1-tap `/linkchannel` verification prompt!).
    """
    uid = int(user_id or 0)
    cid = int(channel_id or 0)
    uname = str(channel_username or "").lstrip("@").lower()
    if uid <= 0:
        return False, False, ""

    # 1. Fast SQLite verified link check (works even if bot is NOT admin in the channel!)
    if await asyncio.to_thread(wstore.is_verified_channel_owner, uid, channel_id=cid, channel_username=uname):
        ref = str(cid) if cid < 0 else f"@{uname}"
        return True, True, ref

    # 2. Resolve live channel metadata if we only have @username or -100id
    lookup_ref: int | str = cid if cid < 0 else (f"@{uname}" if uname else "")
    if not lookup_ref:
        return False, False, ""

    info = await resolve_chat_live(bot, lookup_ref)
    is_ch = is_channel_id(cid) or bool(info and info.get("type") in ("channel", "supergroup", "group"))
    real_cid = int(info["id"]) if (info and int(info.get("id") or 0) < 0) else cid
    real_un = str((info or {}).get("username") or uname).lstrip("@").lower()
    real_title = str((info or {}).get("title") or (f"@{real_un}" if real_un else f"Channel {real_cid}"))
    ref_str = str(real_cid) if real_cid < 0 else (f"@{real_un}" if real_un else str(lookup_ref))

    if not is_ch:
        return False, False, ""

    # Re-check DB now that we resolved `real_cid` from `@username`!
    if real_cid < 0 and await asyncio.to_thread(wstore.is_verified_channel_owner, uid, channel_id=real_cid, channel_username=real_un):
        return True, True, ref_str

    # 3. Live Telegram API `get_chat_member` check (cached 90s)
    if bot is not None and real_cid < 0:
        now = time.monotonic()
        ck = (real_cid, uid)
        cached = _ADMIN_CACHE.get(ck)
        if cached and now < cached[0]:
            return cached[1], True, ref_str

        is_ok = False
        role = ""
        try:
            member = await bot.get_chat_member(real_cid, uid)
            st = str(getattr(member, "status", "") or "").lower()
            if st in ("creator", "administrator"):
                is_ok = True
                role = st
        except Exception:
            # Fallback: if this channel is the linked channel of `current_chat_id`, check if user is creator there
            linked_id = int((info or {}).get("linked_chat_id") or 0)
            if current_chat_id and linked_id and int(current_chat_id) == linked_id:
                try:
                    m2 = await bot.get_chat_member(int(current_chat_id), uid)
                    if str(getattr(m2, "status", "") or "").lower() == "creator":
                        is_ok = True
                        role = "linked_creator"
                except Exception:
                    pass

        _ADMIN_CACHE[ck] = (now + (90.0 if is_ok else 20.0), is_ok)
        if len(_ADMIN_CACHE) > 4000:
            _ADMIN_CACHE.clear()

        if is_ok:
            await asyncio.to_thread(
                wstore.link_channel_owner,
                real_cid,
                uid,
                channel_username=real_un,
                channel_title=real_title,
                role=role or "administrator",
                verified_via="telegram_api",
            )
            return True, True, ref_str

    return False, True, ref_str


def invalidate_channel_auth_cache(channel_id: int = 0, user_id: int = 0) -> None:
    if channel_id and user_id:
        _ADMIN_CACHE.pop((int(channel_id), int(user_id)), None)
    elif channel_id:
        for k in [k for k in list(_ADMIN_CACHE) if k[0] == int(channel_id)]:
            _ADMIN_CACHE.pop(k, None)
    else:
        _ADMIN_CACHE.clear()
        _CHAT_CACHE.clear()
