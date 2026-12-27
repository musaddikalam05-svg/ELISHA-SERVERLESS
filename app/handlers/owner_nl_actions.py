"""Elisha Owner Natural-Language Moderation & Action Engine (v1).

Allows the Owner to instruct Elisha naturally in Hindi/Hinglish/English by mentioning "Elisha":
  - Surgical per-user media blocks (reply or @user): stickers, GIFs, photos, videos, voice, links, forwards, all
  - Current forum topic controls: close, reopen, rename, create, delete, unpin all, lock/unlock media
  - User moderation: mute/unmute (timed or perm), ban/unban, kick, warn/reset warns, promote/demote, admin title
  - Message controls: delete, pin/unpin/unpin all, purge last N messages, announce/say
  - Group controls: whole-group mute/unmute, group-wide locks, bot slowmode, title/description, invite link, status
  - Hybrid Brain: 0ms fast deterministic parser + AI multi-action intent planner (Groq -> Gemini -> CF)
  - Strictly Owner-only; normal chat/doubts pass cleanly through to group_ai!
"""
from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from telegram import ChatPermissions, Update
from telegram.ext import ApplicationHandlerStop, CommandHandler, ContextTypes, MessageHandler, filters

from app.services.owner_mod_store import (
    MEDIA_LABELS,
    VALID_MEDIA_TYPES,
    add_user_warn,
    check_slowmode_violation,
    check_topic_locked,
    check_user_message_blocked,
    clear_user_warns,
    get_chat_active_rules,
    init_store,
    lookup_user_by_username,
    normalize_media_types,
    remember_user,
    remove_topic_lock,
    remove_user_media_block,
    set_slowmode,
    set_topic_lock,
    set_user_media_block,
)

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

_EXACT_WHOLE_GROUP_MUTE_RE = re.compile(
    r"(?i)^\s*Elisha\s+(?:"
    r"unmute\s+whole\s+group"
    r"|mute\s+whole\s+group"
    r"(?:\s+till\s+\d{1,2}(?::\d{2})?\s*(?:AM|PM))?"
    r")\s*$"
)
_ELISHA_WORD_RE = re.compile(r"(?i)(?:^|[\s,@!?.:;\"'(\[])elisha(?:$|[\s,!?.:;\"')\]])")
_URL_RE = re.compile(r"(?i)(?:https?://|www\.|t\.me/|telegram\.me/|@[a-z0-9_]{4,})")

# Quick action-hint detector so casual owner chats ("Elisha kaise ho?") incur 0ms AI latency
_ACTION_HINT_RE = re.compile(
    r"(?i)\b("
    r"sticker|stiker|gif|animation|photo|pic|image|video|voice|audio|document|doc|file|pdf|poll|link|url|forward|fwd|media|"
    r"off|on|band|bnd|rok|block|unblock|allow|enable|disable|hat[ae]o|khol|chalu|shuru|wapas|"
    r"close|reopen|open|rename|naam|name|topic|thread|"
    r"mute|unmute|chup|bolne|ban|unban|kick|nikal|bhaga|warn|warning|cheta?vani|"
    r"pin|unpin|delete|del|uda|hata|clean|clear|purge|saaf|"
    r"slow\s*mode|slowmode|lock|unlock|promote|demote|admin|title|rank|"
    r"announce|announcement|bol\s*do|bata\s*do|invite|status|list|kiska|permission"
    r")\b"
)

_MEDIA_PATTERNS: tuple[tuple[str, re.Pattern], ...] = (
    ("sticker", re.compile(r"(?i)\b(?:stickers?|stikers?)\b")),
    ("gif", re.compile(r"(?i)\b(?:gifs?|animations?)\b")),
    ("photo", re.compile(r"(?i)\b(?:photos?|pics?|images?|pictures?)\b")),
    ("videonote", re.compile(r"(?i)\b(?:video\s*notes?|round\s*videos?|circle\s*videos?)\b")),
    ("video", re.compile(r"(?i)\b(?:videos?|vids?)\b")),
    ("voice", re.compile(r"(?i)\b(?:voice(?:\s*notes?)?|vns?)\b")),
    ("audio", re.compile(r"(?i)\b(?:audios?|music|songs?)\b")),
    ("document", re.compile(r"(?i)\b(?:documents?|docs?|files?|pdfs?)\b")),
    ("poll", re.compile(r"(?i)\b(?:polls?|quizzes?)\b")),
    ("link", re.compile(r"(?i)\b(?:links?|urls?|websites?|invites?)\b")),
    ("forward", re.compile(r"(?i)\b(?:forwards?|forwarded|fwd)\b")),
    ("media", re.compile(r"(?i)\b(?:all\s+media|media)\b")),
)


def _get_owner_ids() -> set[int]:
    ids: set[int] = set()
    try:
        from app.config.owners import get_owner_ids as _cfg_get_owner_ids
        ids.update(_cfg_get_owner_ids())
    except Exception:
        pass
    try:
        from app.handlers.api_keys import OWNER_ID, OWNER_IDS
        if OWNER_ID:
            ids.add(int(OWNER_ID))
        for x in (OWNER_IDS or ()):
            ids.add(int(x))
    except Exception:
        pass
    for env_k in ("OWNER_ID", "ELISHA_OWNER_ID", "OWNER_IDS"):
        for part in os.getenv(env_k, "").replace(" ", ",").split(","):
            part = part.strip()
            if part.isdigit():
                ids.add(int(part))
    if not ids:
        ids.update({8949872235, 8735384132})
    return ids


def _is_owner(user_id: int | None) -> bool:
    return bool(user_id and int(user_id) in _get_owner_ids())


def _get_real_reply(message):
    if message is None:
        return None
    rep = getattr(message, "reply_to_message", None)
    if rep is not None:
        if any(
            getattr(rep, attr, None) is not None
            for attr in (
                "forum_topic_created",
                "forum_topic_reopened",
                "forum_topic_edited",
                "general_forum_topic_hidden",
                "general_forum_topic_unhidden",
            )
        ):
            if getattr(rep, "from_user", None) is None or getattr(rep.from_user, "is_bot", False):
                return None
        return rep
    return getattr(message, "external_reply", None)


def _detect_message_types(message) -> set[str]:
    types_found: set[str] = set()
    if getattr(message, "sticker", None):
        types_found.add("sticker")
    if getattr(message, "animation", None):
        types_found.add("gif")
    if getattr(message, "photo", None):
        types_found.add("photo")
    if getattr(message, "video", None):
        types_found.add("video")
    if getattr(message, "video_note", None):
        types_found.add("videonote")
    if getattr(message, "voice", None):
        types_found.add("voice")
    if getattr(message, "audio", None):
        types_found.add("audio")
    if getattr(message, "document", None) and not getattr(message, "animation", None):
        types_found.add("document")
    if getattr(message, "poll", None):
        types_found.add("poll")
    if (
        getattr(message, "forward_origin", None) is not None
        or getattr(message, "forward_date", None) is not None
        or getattr(message, "forward_from", None) is not None
        or getattr(message, "forward_from_chat", None) is not None
    ):
        types_found.add("forward")

    # Link detection (entities + regex)
    text_blob = (getattr(message, "text", None) or getattr(message, "caption", None) or "")
    ents = list(getattr(message, "entities", None) or []) + list(getattr(message, "caption_entities", None) or [])
    for e in ents:
        if getattr(e, "type", "") in ("url", "text_link"):
            types_found.add("link")
            break
    if "link" not in types_found and text_blob and _URL_RE.search(text_blob):
        types_found.add("link")

    return types_found


def _parse_duration_seconds(text: str) -> int:
    """Parse durations like '10 min', '2 ghante', '30 sec', '1 day', '1h 30m', 'till 10 PM'."""
    s = str(text or "")
    # Check "till HH:MM AM/PM" or "HH baje tak"
    m_till = re.search(r"(?i)\b(?:till|until|tak)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", s)
    if not m_till:
        m_till = re.search(r"(?i)\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\s+tak\b", s)
    if m_till:
        hr = int(m_till.group(1))
        mn = int(m_till.group(2) or 0)
        ap = m_till.group(3).upper()
        if 1 <= hr <= 12 and 0 <= mn <= 59:
            if ap == "PM" and hr != 12:
                hr += 12
            elif ap == "AM" and hr == 12:
                hr = 0
            now = datetime.now(IST)
            tgt = now.replace(hour=hr, minute=mn, second=0, microsecond=0)
            if tgt <= now:
                tgt += timedelta(days=1)
            return max(30, int((tgt - now).total_seconds()))

    total = 0
    for m in re.finditer(
        r"(?i)\b(\d+)\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours|ghanta|ghante|ghanto|d|day|days|din|w|week|weeks|hafte|hafta)\b",
        s,
    ):
        val = int(m.group(1))
        unit = m.group(2).lower()
        if unit.startswith("s"):
            total += val
        elif unit.startswith("m"):
            total += val * 60
        elif unit.startswith(("h", "g")):
            total += val * 3600
        elif unit.startswith("d"):
            total += val * 86400
        elif unit.startswith(("w", "haf")):
            total += val * 604800
    return total


def _fmt_duration(seconds: int) -> str:
    if seconds <= 0:
        return "permanent"
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        h, rem = divmod(seconds, 3600)
        return f"{h}h {rem // 60}m" if rem >= 60 else f"{h}h"
    d, rem = divmod(seconds, 86400)
    return f"{d}d {rem // 3600}h" if rem >= 3600 else f"{d}d"


def _extract_media_types(text: str) -> list[str]:
    found: list[str] = []
    for key, pat in _MEDIA_PATTERNS:
        if pat.search(text):
            if key == "video" and "videonote" in found and not re.search(r"(?i)\bvideos?\b(?!\s*notes?)", text):
                continue
            if key not in found:
                found.append(key)
    return found


async def _resolve_target_user(
    message,
    chat_id: int,
    bot,
    *,
    ai_username: str | None = None,
    ai_user_id: int | None = None,
) -> tuple[int, str] | None:
    """Resolve target user from: 1) real reply, 2) text_mention, 3) @username, 4) numeric user_id."""
    rep = _get_real_reply(message)
    if rep and getattr(rep, "from_user", None):
        u = rep.from_user
        return int(u.id), (u.full_name or u.first_name or f"User {u.id}")

    for ent in (getattr(message, "entities", None) or []):
        if getattr(ent, "type", "") == "text_mention" and getattr(ent, "user", None):
            u = ent.user
            return int(u.id), (u.full_name or u.first_name or f"User {u.id}")

    # Collect candidate @usernames (excluding @elisha...)
    txt = message.text or ""
    bot_uname = (getattr(bot, "username", None) or "").lower()
    cand_unames: list[str] = []
    if ai_username:
        u_clean = str(ai_username).lstrip("@").strip().lower()
        if u_clean and "elisha" not in u_clean and u_clean != bot_uname:
            cand_unames.append(u_clean)
    for m in re.finditer(r"@([A-Za-z0-9_]{4,32})", txt):
        u_clean = m.group(1).lower()
        if "elisha" in u_clean or u_clean == bot_uname:
            continue
        if u_clean not in cand_unames:
            cand_unames.append(u_clean)

    for uname in cand_unames:
        hit = lookup_user_by_username(chat_id, uname)
        if hit:
            return hit

    # Numeric user ID (6+ digits)
    cand_ids: list[int] = []
    if ai_user_id and int(ai_user_id) > 100_000:
        cand_ids.append(int(ai_user_id))
    for m in re.finditer(r"\b(\d{6,15})\b", txt):
        cand_ids.append(int(m.group(1)))
    for uid in cand_ids:
        try:
            member = await bot.get_chat_member(chat_id, uid)
            u = member.user
            return int(u.id), (u.full_name or u.first_name or f"User {u.id}")
        except Exception:
            return uid, f"User {uid}"

    return None


def _user_mention_html(user_id: int, display_name: str) -> str:
    safe_name = html.escape(str(display_name or f"User {user_id}"))
    return f'<a href="tg://user?id={int(user_id)}">{safe_name}</a>'


# ==============================================================================
# LAYER 1: FAST 0ms DETERMINISTIC PARSER (COVERS COMMON HINGLISH/ENGLISH COMMANDS)
# ==============================================================================
def _parse_deterministic(text: str, has_reply: bool, has_mention: bool) -> list[dict[str, Any]] | None:
    s = str(text or "").strip()
    low = s.lower()
    dur = _parse_duration_seconds(s)
    media_found = _extract_media_types(s)

    is_off = bool(re.search(r"(?i)\b(off|band|bnd|block|rok|disable|mana|delete\s+kar|mat\s+bhej)\b", low))
    is_on = bool(re.search(r"(?i)\b(on|unblock|allow|enable|khol|chalu|wapas|hata|allow\s+kar)\b", low))
    is_topic_ref = bool(re.search(r"(?i)\b(topic|thread)\b", low))
    is_group_ref = bool(re.search(r"(?i)\b(pura\s+group|poora\s+group|whole\s+group|sabka|sab\s+ka|group\s+me|group\s+ka)\b", low))
    is_user_ref = has_reply or has_mention or bool(re.search(r"(?i)\b(iska|iske|iski|isko|is\s+bande|is\s+user|is\s+member)\b", low))

    # Detect multi-action / chained sentences (e.g. "sticker band kar aur 1 warning de de", "pin karke topic close kar")
    # and delegate them cleanly to the AI Multi-Action Planner!
    action_categories = sum(1 for pat in (
        r"(?i)\b(?:stickers?|stikers?|gifs?|animations?|photos?|pics?|images?|videos?|vids?|voices?|audios?|documents?|docs?|files?|pdfs?|polls?|links?|urls?|forwards?|forwarded|fwd|media)\b",
        r"(?i)\b(?:mute|unmute|chup|ban|unban|kick|nikal|bhaga)\b",
        r"(?i)\b(?:warns?|warnings?|chetavani)\b",
        r"(?i)\b(?:close|reopen|rename|topic\s+ka\s+naam)\b",
        r"(?i)\b(?:pin|unpin|purge|pichle\s+\d+)\b",
        r"(?i)\b(?:slow\s*mode|slowmode)\b",
        r"(?i)\b(?:promote|demote|title)\b",
        r"(?i)\b(?:announce|announcement)\b",
    ) if re.search(pat, low))
    if action_categories >= 2:
        return None
    if re.search(r"(?i)\b(?:karke|kar\s+ke|fir|phir|then|also)\b", low) and re.search(r"(?i)\b(?:aur|and|,)\b", low):
        return None

    # 1. Status / inspection check (MUST run before any mute/block logic!)
    if re.search(
        r"(?i)\b("
        r"status|active\s+locks?|active\s+blocks?|blocked\s+list|"
        r"(?:kiska|iska|iske|iski|inka|inke|kya)\s+(?:kya\s+)?(?:band|bnd|off|block\w*|lock\w*|mute\w*)|"
        r"(?:dekho|dekh|batao|bata|check\s+karo?|dikhao)\s+.*(?:band|bnd|off|block\w*|lock\w*|mute\w*)"
        r")\b",
        low,
    ) and not re.search(r"(?i)\b(?:kardo|kar\s+do|karo|laga\s*do|hata\s*do|wapas\s+on)\b", low):
        return [{"action": "status_check", "for_user": bool(is_user_ref and not is_group_ref)}]

    # 2. Topic Close / Reopen / Rename / Create / Delete / Unpin All
    if is_topic_ref:
        m_rename = re.search(
            r"(?i)(?:topic|thread)\s+(?:ka\s+)?(?:naam|name)\s+(.+?)(?:\s+(?:rakh|kar|set|change|badal)\w*(?:\s+do|\s+de|\s+dijiye)?)?\s*$",
            s,
        )
        if not m_rename:
            m_rename = re.search(r"(?i)rename\s+(?:this\s+|is\s+)?(?:topic|thread)\s+(?:to\s+)?(.+?)\s*$", s)
        if m_rename:
            new_name = m_rename.group(1).strip(" \"'“”‘’")
            if new_name:
                return [{"action": "topic_rename", "name": new_name[:120]}]

        m_create = re.search(
            r"(?i)(?:naya|new)\s+topic\s+(?:banao|create(?:\s+karo?)?|add(?:\s+karo?)?)\s+(.+?)\s*$",
            s,
        )
        if not m_create:
            m_create = re.search(r"(?i)create\s+(?:a\s+)?(?:new\s+)?topic\s+(?:named\s+)?(.+?)\s*$", s)
        if m_create:
            tname = m_create.group(1).strip(" \"'“”‘’")
            if tname:
                return [{"action": "topic_create", "name": tname[:120]}]

        if media_found and is_off and not is_user_ref:
            return [{"action": "topic_lock", "media_types": media_found, "duration_seconds": dur}]
        if media_found and is_on and not is_user_ref:
            return [{"action": "topic_unlock", "media_types": media_found}]

        if re.search(r"(?i)\b(unpin\s+all|saare?\s+pin\s+hata|sab\s+unpin)\b", low):
            return [{"action": "topic_unpin_all"}]
        if re.search(r"(?i)\b(reopen|open|khol|unlock|unmute|chalu)\b", low) and not is_user_ref:
            return [{"action": "topic_reopen"}]
        if re.search(r"(?i)\b(close|band|bnd|lock)\b", low) and not is_user_ref and not media_found:
            return [{"action": "topic_close"}]
        if re.search(r"(?i)\b(mute)\b", low) and not is_user_ref:
            return [{"action": "topic_lock", "media_types": ["all"], "duration_seconds": dur}]

    # 3. Surgical Per-User Media Block / Unblock (ONLY that user, NOT whole group!)
    if media_found and is_user_ref and not is_group_ref:
        topic_only = bool(re.search(r"(?i)\b(is\s+topic|yaha|yahan|here)\b", low))
        if is_on and not is_off:
            return [{"action": "user_media_unblock", "media_types": media_found, "topic_only": topic_only}]
        if is_off:
            return [{"action": "user_media_block", "media_types": media_found, "duration_seconds": dur, "topic_only": topic_only}]

    # 4. Group-wide Media Lock / Unlock
    if media_found and is_group_ref and not has_reply:
        if is_on and not is_off:
            return [{"action": "group_unlock", "media_types": media_found}]
        if is_off:
            return [{"action": "group_lock", "media_types": media_found, "duration_seconds": dur}]

    # 5. Slow mode
    if re.search(r"(?i)\b(slow\s*mode|slowmode)\b", low):
        if re.search(r"(?i)\b(off|band|hata|disable|0)\b", low):
            return [{"action": "group_slowmode", "seconds": 0, "topic_only": is_topic_ref}]
        sec = dur
        if sec <= 0:
            m_num = re.search(r"\b(\d{1,4})\b", low)
            sec = int(m_num.group(1)) if m_num else 15
        return [{"action": "group_slowmode", "seconds": sec, "topic_only": is_topic_ref}]

    # 6. User Mute / Unmute / Ban / Unban / Kick / Warn / Promote / Demote
    if is_user_ref and not is_group_ref:
        if re.search(r"(?i)\b(unmute|bolne\s+do|mute\s+hata|chup\s+hata)\b", low):
            return [{"action": "user_unmute"}]
        if re.search(r"(?i)\b(mute|chup\s+kar)\b", low):
            return [{"action": "user_mute", "duration_seconds": dur}]
        if re.search(r"(?i)\b(unban)\b", low):
            return [{"action": "user_unban"}]
        if re.search(r"(?i)\b(ban)\b", low) and not re.search(r"(?i)\bband\b", low):
            return [{"action": "user_ban", "duration_seconds": dur}]
        if re.search(r"(?i)\b(kick|nikal\s+do|bahar\s+nikal|bhaga)\b", low):
            return [{"action": "user_kick"}]
        if re.search(r"(?i)\b(reset\s+warn|warn\w*\s+(?:hata|clear|reset))\b", low):
            return [{"action": "user_reset_warns"}]
        if re.search(r"(?i)\b(warn|warning)\b", low):
            return [{"action": "user_warn", "reason": ""}]
        if re.search(r"(?i)\b(demote|admin\s+hata|remove\s+admin)\b", low):
            return [{"action": "user_demote"}]
        if re.search(r"(?i)\b(promote|admin\s+bana)\b", low):
            return [{"action": "user_promote"}]

    # 7. Group Mute / Unmute (casual Hinglish phrasing)
    if is_group_ref and re.search(r"(?i)\b(unmute|khol|open|unlock)\b", low):
        return [{"action": "group_unmute"}]
    if is_group_ref and re.search(r"(?i)\b(mute|band|lock)\b", low) and not media_found:
        return [{"action": "group_mute", "duration_seconds": dur}]

    # 8. Message Pin / Unpin / Delete / Purge
    if re.search(r"(?i)\b(unpin\s+all|saare?\s+pin\s+hata)\b", low):
        return [{"action": "msg_unpin_all"}]
    if re.search(r"(?i)\b(unpin)\b", low):
        return [{"action": "msg_unpin"}]
    if re.search(r"(?i)\b(pin)\b", low) and (has_reply or "ye message" in low or "is message" in low):
        silent = bool(re.search(r"(?i)\b(silent|chupchap|bina\s+notify)\b", low))
        return [{"action": "msg_pin", "silent": silent}]

    m_purge = re.search(r"(?i)\b(?:pichle|last|purge|clear|delete|uda\s*do|saaf)\D{0,15}(\d{1,3})\s*(?:msg|msgs|message|messages)?\b", low)
    if m_purge and re.search(r"(?i)\b(purge|clear|delete|uda|hata|saaf)\b", low):
        n = max(1, min(100, int(m_purge.group(1))))
        return [{"action": "msg_purge", "count": n}]

    if has_reply and re.search(r"(?i)\b(delete|del|uda\s*do|hata\s*do)\b", low) and not media_found:
        return [{"action": "msg_delete"}]

    if re.search(r"(?i)\b(invite\s*link|group\s*link)\b", low):
        return [{"action": "group_invite_link"}]

    return None


# ==============================================================================
# LAYER 2: AI MULTI-ACTION INTENT PLANNER (UNDERSTANDS ANY HINGLISH/HINDI/ENGLISH ORDER!)
# ==============================================================================
_AI_PLANNER_SYSTEM = """You are Elisha's Owner Action Planner for a Telegram NEET study supergroup.
The group OWNER spoke to Elisha. Decide if the owner is giving an actionable moderation/admin/group/topic/message command, OR just chatting / asking a study question.

If it is normal chat, greeting, praise, or an academic/study doubt, return EXACTLY:
{"is_command": false, "actions": []}

If it IS an owner command, return JSON with `"is_command": true` and a list of 1 to 4 actions from ONLY these supported actions:
1. {"action": "user_media_block", "media_types": ["sticker","gif","photo","video","videonote","voice","audio","document","poll","link","forward","media","all"], "duration_seconds": 0, "topic_only": false, "username": null}
   -> Blocks ONLY the target user (reply or @user) from sending those types (auto-deletes immediately). NEVER affects whole group.
2. {"action": "user_media_unblock", "media_types": ["sticker"... or "all"], "topic_only": false, "username": null}
3. {"action": "user_mute", "duration_seconds": 0, "username": null}  (0 = permanent)
4. {"action": "user_unmute", "username": null}
5. {"action": "user_ban", "duration_seconds": 0, "username": null}
6. {"action": "user_unban", "username": null}
7. {"action": "user_kick", "username": null}
8. {"action": "user_warn", "reason": "", "username": null}
9. {"action": "user_reset_warns", "username": null}
10. {"action": "user_promote", "title": "", "username": null}
11. {"action": "user_demote", "username": null}
12. {"action": "user_set_title", "title": "Custom Title", "username": null}
13. {"action": "topic_close"}  -> Closes the current forum topic where owner spoke.
14. {"action": "topic_reopen"} -> Reopens the current forum topic.
15. {"action": "topic_rename", "name": "New Topic Name"}
16. {"action": "topic_create", "name": "New Topic Name"}
17. {"action": "topic_delete"} -> Deletes current forum topic.
18. {"action": "topic_unpin_all"}
19. {"action": "topic_lock", "media_types": ["sticker"... or "all"], "duration_seconds": 0}
20. {"action": "topic_unlock", "media_types": ["all"]}
21. {"action": "group_mute", "duration_seconds": 0}
22. {"action": "group_unmute"}
23. {"action": "group_lock", "media_types": ["sticker"... or "media"], "duration_seconds": 0}
24. {"action": "group_unlock", "media_types": ["all"]}
25. {"action": "group_slowmode", "seconds": 15, "topic_only": false}  (0 = off)
26. {"action": "group_set_title", "title": "..."}
27. {"action": "group_set_description", "description": "..."}
28. {"action": "group_invite_link"}
29. {"action": "msg_delete"}  -> Deletes the replied message.
30. {"action": "msg_pin", "silent": false}
31. {"action": "msg_unpin"}
32. {"action": "msg_unpin_all"}
33. {"action": "msg_purge", "count": 5}  (1-100)
34. {"action": "msg_announce", "text": "...", "pin": false}
35. {"action": "status_check"}

RULES:
- If the owner is ASKING / CHECKING what is blocked or muted (e.g. "dekho iska kya band hai", "batao kya off hai", "status dikhao"), ALWAYS return [{"action": "status_check", "for_user": true/false}]. NEVER return user_media_block for a question!
- NEVER output media_types: ["all"] unless the owner explicitly says "sab messages band/block karo" or "all messages off".
- Carefully distinguish per-user ("iska sticker off kardo", "@rahul ka link band karo") vs topic-level ("is topic me sticker off kardo") vs group-wide ("pure group me sticker off kardo").
- If owner replies to someone and says "iska / isko / is bande ka ...", use `user_*` actions (NOT group_*).
- Convert Hindi/Hinglish durations accurately into `duration_seconds` (e.g., 10 min = 600, 2 ghante = 7200, 1 din = 86400).
- Return ONLY valid JSON object. No markdown fences.
"""


def _plan_actions_with_ai_sync(text: str, has_reply: bool, reply_user_name: str, is_forum: bool, thread_id: int | None) -> list[dict[str, Any]]:
    # OWNER_AI_SYNC_V7: Unified Advanced 120B + Live Router (Groq / Gemini / Cloudflare)
    ctx_note = (
        f"Context: is_reply={has_reply}, replied_user={reply_user_name!r}, "
        f"is_forum={is_forum}, in_topic={thread_id is not None}\n"
        f"Owner message: {text}"
    )
    try:
        from app.services.owner_ai_sync import run_owner_ai_json
        raw, _prov, _mdl = run_owner_ai_json(
            messages=[
                {"role": "system", "content": _AI_PLANNER_SYSTEM},
                {"role": "user", "content": ctx_note},
            ],
            max_tokens=450,
            temperature=0.0,
            want_json=True,
        )
        if not raw:
            return []
        raw = str(raw).strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
        s, e = raw.find("{"), raw.rfind("}")
        if s != -1 and e > s:
            raw = raw[s : e + 1]
        data = json.loads(raw)
        if not isinstance(data, dict) or not data.get("is_command"):
            return []
        acts = data.get("actions")
        if isinstance(acts, list):
            return [a for a in acts if isinstance(a, dict) and a.get("action")][:4]
    except Exception as exc:
        logger.warning("Owner NL AI planner failed: %s", exc)
    return []


# ==============================================================================
# ACTION EXECUTOR
# ==============================================================================
async def _execute_single_action(
    act: dict[str, Any],
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> str:
    bot = context.bot
    chat = update.effective_chat
    message = update.effective_message
    action = str(act.get("action") or "").strip().lower()
    is_forum = bool(getattr(chat, "is_forum", False))
    thread_id = getattr(message, "message_thread_id", None) if is_forum else None
    effective_tid = int(thread_id) if (thread_id is not None and int(thread_id) != 1) else 0
    rep = _get_real_reply(message)

    async def _need_target() -> tuple[int, str] | None:
        return await _resolve_target_user(
            message, chat.id, bot,
            ai_username=act.get("username"),
            ai_user_id=act.get("user_id"),
        )

    def _is_protected(uid: int) -> bool:
        bot_id = getattr(bot, "id", None)
        return _is_owner(uid) or (bot_id is not None and int(uid) == int(bot_id))

    # --- 1. SURGICAL PER-USER MEDIA BLOCK / UNBLOCK ---
    if action == "user_media_block":
        tgt = await _need_target()
        if not tgt:
            return "⚠️ Reply to a user's message or mention `@username`."
        uid, uname = tgt
        if _is_protected(uid):
            return "🛡️ Cannot block stickers or media for the Owner or ELISHA."
        mtypes = normalize_media_types(act.get("media_types") or ["sticker"])
        if not mtypes:
            mtypes = ["sticker"]
        dur = int(act.get("duration_seconds") or 0)
        scope_tid = effective_tid if act.get("topic_only") else 0
        applied = set_user_media_block(
            chat.id, uid, mtypes, topic_id=scope_tid, duration_seconds=dur, display_name=uname,
        )
        # If owner replied directly to a message of the blocked type, delete that message right away too
        if rep and getattr(rep, "from_user", None) and int(rep.from_user.id) == uid:
            rep_types = _detect_message_types(rep)
            if "all" in applied or (set(applied) & rep_types):
                try:
                    await rep.delete()
                except Exception:
                    pass
        lbls = ", ".join(MEDIA_LABELS.get(m, m) for m in applied)
        scope_txt = "in this topic" if scope_tid else "in this group (this user only)"
        dur_txt = f" ({_fmt_duration(dur)} ke liye)" if dur > 0 else ""
        return f"🚫 {_user_mention_html(uid, uname)} for <b>{html.escape(lbls)}</b> {scope_txt} disabled{dur_txt} — incoming ones will be auto-deleted."

    if action == "user_media_unblock":
        tgt = await _need_target()
        if not tgt:
            return "⚠️ Reply to a user's message or mention `@username`."
        uid, uname = tgt
        mtypes = normalize_media_types(act.get("media_types") or ["all"])
        scope_tid = effective_tid if act.get("topic_only") else None
        removed = remove_user_media_block(chat.id, uid, mtypes, topic_id=scope_tid)
        if not removed:
            return f"ℹ️ {_user_mention_html(uid, uname)} par aisa koi media block active nahi tha."
        lbls = ", ".join(MEDIA_LABELS.get(m, m) for m in removed)
        return f"✅ {_user_mention_html(uid, uname)} for <b>{html.escape(lbls)}</b> wapas ON kar diye!"

    # --- 2. USER MUTE / UNMUTE / BAN / UNBAN / KICK / WARN / PROMOTE / DEMOTE / TITLE ---
    if action == "user_mute":
        tgt = await _need_target()
        if not tgt:
            return "⚠️ Mute karne ke liye user ke message par reply ya `@username` do."
        uid, uname = tgt
        if _is_protected(uid):
            return "🛡️ Cannot mute the Owner or ELISHA."
        dur = int(act.get("duration_seconds") or 0)
        until_dt = (datetime.now(timezone.utc) + timedelta(seconds=max(35, dur))) if dur > 0 else None
        await bot.restrict_chat_member(
            chat_id=chat.id,
            user_id=uid,
            permissions=ChatPermissions(can_send_messages=False),
            until_date=until_dt,
        )
        return f"🔇 {_user_mention_html(uid, uname)} ko mute kar diya ({_fmt_duration(dur)})."

    if action == "user_unmute":
        tgt = await _need_target()
        if not tgt:
            return "⚠️ Unmute karne ke liye user ke message par reply ya `@username` do."
        uid, uname = tgt
        await bot.restrict_chat_member(
            chat_id=chat.id,
            user_id=uid,
            permissions=ChatPermissions(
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
                can_invite_users=True,
            ),
        )
        remove_user_media_block(chat.id, uid, ["all"])
        return f"🔊 {_user_mention_html(uid, uname)} ko unmute kar diya (sab restrictions hat gayi)."

    if action == "user_ban":
        tgt = await _need_target()
        if not tgt:
            return "⚠️ Ban karne ke liye user par reply ya `@username` do."
        uid, uname = tgt
        if _is_protected(uid):
            return "🛡️ Cannot ban the Owner or ELISHA."
        dur = int(act.get("duration_seconds") or 0)
        until_dt = (datetime.now(timezone.utc) + timedelta(seconds=max(35, dur))) if dur > 0 else None
        await bot.ban_chat_member(chat_id=chat.id, user_id=uid, until_date=until_dt)
        return f"🔨 {_user_mention_html(uid, uname)} ko ban kar diya ({_fmt_duration(dur)})."

    if action == "user_unban":
        tgt = await _need_target()
        if not tgt:
            return "⚠️ Unban karne ke liye `@username` ya user ID do."
        uid, uname = tgt
        await bot.unban_chat_member(chat_id=chat.id, user_id=uid, only_if_banned=True)
        return f"✅ {_user_mention_html(uid, uname)} ko unban kar diya."

    if action == "user_kick":
        tgt = await _need_target()
        if not tgt:
            return "⚠️ Kick karne ke liye user par reply ya `@username` do."
        uid, uname = tgt
        if _is_protected(uid):
            return "🛡️ Cannot kick the Owner or ELISHA."
        await bot.ban_chat_member(chat_id=chat.id, user_id=uid)
        await bot.unban_chat_member(chat_id=chat.id, user_id=uid)
        return f"👢 {_user_mention_html(uid, uname)} ko group se kick kar diya."

    if action == "user_warn":
        tgt = await _need_target()
        if not tgt:
            return "⚠️ Warn karne ke liye user par reply ya `@username` do."
        uid, uname = tgt
        if _is_protected(uid):
            return "🛡️ Cannot warn the Owner or ELISHA."
        reason = str(act.get("reason") or "").strip()
        cnt = add_user_warn(chat.id, uid, reason)
        r_txt = f" — <i>{html.escape(reason)}</i>" if reason else ""
        return f"⚠️ {_user_mention_html(uid, uname)} ko warning de di (Total: <b>{cnt}</b>){r_txt}."

    if action == "user_reset_warns":
        tgt = await _need_target()
        if not tgt:
            return "⚠️ Warns reset karne ke liye user par reply ya `@username` do."
        uid, uname = tgt
        cleared = clear_user_warns(chat.id, uid)
        return f"🧹 {_user_mention_html(uid, uname)} ki <b>{cleared}</b> warning(s) clear kar di."

    if action == "user_promote":
        tgt = await _need_target()
        if not tgt:
            return "⚠️ Promote karne ke liye user par reply ya `@username` do."
        uid, uname = tgt
        await bot.promote_chat_member(
            chat_id=chat.id,
            user_id=uid,
            can_manage_chat=True,
            can_delete_messages=True,
            can_restrict_members=True,
            can_pin_messages=True,
            can_invite_users=True,
            can_manage_topics=is_forum,
        )
        title = str(act.get("title") or "").strip()[:16]
        if title:
            try:
                await bot.set_chat_administrator_custom_title(chat_id=chat.id, user_id=uid, custom_title=title)
            except Exception:
                pass
        return f"⭐ {_user_mention_html(uid, uname)} ko admin promote kar diya" + (f" (Title: <b>{html.escape(title)}</b>)." if title else ".")

    if action == "user_demote":
        tgt = await _need_target()
        if not tgt:
            return "⚠️ Demote karne ke liye user par reply ya `@username` do."
        uid, uname = tgt
        if _is_protected(uid):
            return "🛡️ Cannot demote the Owner or ELISHA."
        await bot.promote_chat_member(
            chat_id=chat.id,
            user_id=uid,
            can_manage_chat=False,
            can_delete_messages=False,
            can_restrict_members=False,
            can_pin_messages=False,
            can_invite_users=False,
            can_manage_topics=False,
            can_change_info=False,
            can_manage_video_chats=False,
            can_promote_members=False,
        )
        return f"📉 {_user_mention_html(uid, uname)} ko admin se demote kar diya."

    if action == "user_set_title":
        tgt = await _need_target()
        if not tgt:
            return "⚠️ Title set karne ke liye admin user par reply ya `@username` do."
        uid, uname = tgt
        title = str(act.get("title") or "").strip()[:16]
        if not title:
            return "⚠️ Custom title empty hai."
        await bot.set_chat_administrator_custom_title(chat_id=chat.id, user_id=uid, custom_title=title)
        return f"🏷️ {_user_mention_html(uid, uname)} ka admin title <b>{html.escape(title)}</b> set kar diya."

    # --- 3. CURRENT FORUM TOPIC CONTROLS ---
    if action == "topic_close":
        if not is_forum:
            return "⚠️ This group does not have forum topics enabled."
        if effective_tid:
            await bot.close_forum_topic(chat_id=chat.id, message_thread_id=effective_tid)
        else:
            await bot.close_general_forum_topic(chat_id=chat.id)
        return "🔒 Is forum topic ko <b>close</b> kar diya!"

    if action == "topic_reopen":
        if not is_forum:
            return "⚠️ This group does not have forum topics enabled."
        if effective_tid:
            await bot.reopen_forum_topic(chat_id=chat.id, message_thread_id=effective_tid)
        else:
            await bot.reopen_general_forum_topic(chat_id=chat.id)
        return "🔓 Is forum topic ko <b>reopen</b> kar diya!"

    if action == "topic_rename":
        if not is_forum:
            return "⚠️ This group does not have forum topics enabled."
        new_name = str(act.get("name") or "").strip()[:128]
        if not new_name:
            return "⚠️ Please specify a new topic name."
        if effective_tid:
            await bot.edit_forum_topic(chat_id=chat.id, message_thread_id=effective_tid, name=new_name)
        else:
            await bot.edit_general_forum_topic(chat_id=chat.id, name=new_name)
        return f"✏️ Is topic ka naam <b>{html.escape(new_name)}</b> kar diya!"

    if action == "topic_create":
        if not is_forum:
            return "⚠️ This group does not have forum topics enabled."
        tname = str(act.get("name") or "").strip()[:128]
        if not tname:
            return "⚠️ Please enter the new topic name."
        created = await bot.create_forum_topic(chat_id=chat.id, name=tname)
        return f"🆕 Naya forum topic <b>{html.escape(tname)}</b> bana diya (ID: <code>{created.message_thread_id}</code>)!"

    if action == "topic_delete":
        if not is_forum or not effective_tid:
            return "⚠️ The General topic cannot be deleted; run this inside a specific forum topic."
        await bot.delete_forum_topic(chat_id=chat.id, message_thread_id=effective_tid)
        return "🗑️ Forum topic delete kar diya."

    if action == "topic_unpin_all":
        if is_forum and effective_tid:
            await bot.unpin_all_forum_topic_messages(chat_id=chat.id, message_thread_id=effective_tid)
        elif is_forum:
            await bot.unpin_all_general_forum_topic_messages(chat_id=chat.id)
        else:
            await bot.unpin_all_chat_messages(chat_id=chat.id)
        return "📌 Is topic ke saare pinned messages unpin kar diye!"

    if action == "topic_lock":
        mtypes = normalize_media_types(act.get("media_types") or ["all"])
        dur = int(act.get("duration_seconds") or 0)
        applied = set_topic_lock(chat.id, effective_tid, mtypes, duration_seconds=dur)
        lbls = ", ".join(MEDIA_LABELS.get(m, m) for m in applied)
        scope = "in this topic" if is_forum else "is group me"
        dur_txt = f" ({_fmt_duration(dur)})" if dur > 0 else ""
        return f"🔒 {scope.capitalize()} <b>{html.escape(lbls)}</b> lock/band kar diye{dur_txt}."

    if action == "topic_unlock":
        mtypes = normalize_media_types(act.get("media_types") or ["all"])
        removed = remove_topic_lock(chat.id, effective_tid, mtypes)
        if not removed:
            return "ℹ️ Is topic me no such lock was active."
        lbls = ", ".join(MEDIA_LABELS.get(m, m) for m in removed)
        return f"🔓 Is topic me <b>{html.escape(lbls)}</b> unlock/ON kar diye!"

    # --- 4. GROUP-WIDE CONTROLS ---
    if action == "group_mute":
        # OWNER_AI_SYNC_V7_GM
        dur = int(act.get("duration_seconds") or 0)
        _actor = update.effective_user
        _aid = int(getattr(_actor, "id", 0) or 0)
        _aname = str(getattr(_actor, "full_name", None) or getattr(_actor, "first_name", None) or "Owner")
        try:
            from app.services.owner_ai_sync import sync_group_mute_via_official_engine
            sent_card = await sync_group_mute_via_official_engine(
                bot,
                message,
                chat_id=chat.id,
                chat_title=getattr(chat, "title", "") or f"Chat {chat.id}",
                enabled=True,
                actor_id=_aid,
                actor_name=_aname,
                duration_seconds=dur,
                send_official_card=True,
            )
            if sent_card:
                return "__OFFICIAL_CARD_SENT__"
        except Exception as _gm_exc:
            logger.warning("Official NL group_mute sync failed, using fallback: %s", _gm_exc)
            mute_until = (datetime.now(timezone.utc) + timedelta(seconds=dur)).replace(tzinfo=None) if dur > 0 else None
            try:
                from app.services.emergency_mute_service import set_group_emergency_mute
                from app.handlers.group_access import refresh_topic_mute_cache
                await set_group_emergency_mute(chat.id, enabled=True, mute_until=mute_until)
                await refresh_topic_mute_cache()
            except Exception:
                await bot.set_chat_permissions(chat_id=chat.id, permissions=ChatPermissions(can_send_messages=False))
        return f"🔇 Poora group mute kar diya ({_fmt_duration(dur)})."

    if action == "group_unmute":
        _actor = update.effective_user
        _aid = int(getattr(_actor, "id", 0) or 0)
        _aname = str(getattr(_actor, "full_name", None) or getattr(_actor, "first_name", None) or "Owner")
        remove_topic_lock(chat.id, 0, ["all"])
        try:
            from app.services.owner_ai_sync import sync_group_mute_via_official_engine
            sent_card = await sync_group_mute_via_official_engine(
                bot,
                message,
                chat_id=chat.id,
                chat_title=getattr(chat, "title", "") or f"Chat {chat.id}",
                enabled=False,
                actor_id=_aid,
                actor_name=_aname,
                duration_seconds=0,
                send_official_card=True,
            )
            if sent_card:
                return "__OFFICIAL_CARD_SENT__"
        except Exception as _gu_exc:
            logger.warning("Official NL group_unmute sync failed, using fallback: %s", _gu_exc)
            try:
                from app.services.emergency_mute_service import set_group_emergency_mute
                from app.handlers.group_access import refresh_topic_mute_cache
                await set_group_emergency_mute(chat.id, enabled=False)
                await refresh_topic_mute_cache()
            except Exception:
                pass
        return "🔊 Poora group unmute / open kar diya!"

    if action == "group_lock":
        mtypes = normalize_media_types(act.get("media_types") or ["media"])
        dur = int(act.get("duration_seconds") or 0)
        applied = set_topic_lock(chat.id, 0, mtypes, duration_seconds=dur)
        lbls = ", ".join(MEDIA_LABELS.get(m, m) for m in applied)
        dur_txt = f" ({_fmt_duration(dur)})" if dur > 0 else ""
        return f"🔒 Poore group me <b>{html.escape(lbls)}</b> band kar diye{dur_txt}."

    if action == "group_unlock":
        mtypes = normalize_media_types(act.get("media_types") or ["all"])
        removed = remove_topic_lock(chat.id, 0, mtypes)
        if not removed:
            return "ℹ️ Poore group me no such lock was active."
        lbls = ", ".join(MEDIA_LABELS.get(m, m) for m in removed)
        return f"🔓 Poore group me <b>{html.escape(lbls)}</b> wapas ON kar diye!"

    if action == "group_slowmode":
        sec = int(act.get("seconds") or 0)
        scope_tid = effective_tid if (act.get("topic_only") and is_forum) else 0
        applied = set_slowmode(chat.id, scope_tid, sec)
        scope_lbl = "in this topic" if scope_tid else "is group me"
        if applied <= 0:
            return f"⚡ Slow mode {scope_lbl} OFF kar diya!"
        return f"🐢 Slow mode {scope_lbl} <b>{applied}s</b> set kar diya (non-admins {applied}s me 1 message bhej sakenge)."

    if action == "group_set_title":
        title = str(act.get("title") or "").strip()[:128]
        if not title:
            return "⚠️ Please enter the new group title."
        await bot.set_chat_title(chat_id=chat.id, title=title)
        return f"✏️ Group ka naam <b>{html.escape(title)}</b> kar diya!"

    if action == "group_set_description":
        desc = str(act.get("description") or "").strip()[:255]
        await bot.set_chat_description(chat_id=chat.id, description=desc)
        return "📝 Group description update kar di!"

    if action == "group_invite_link":
        link_obj = await bot.create_chat_invite_link(chat_id=chat.id)
        return f"🔗 Group invite link:\n<code>{html.escape(link_obj.invite_link)}</code>"

    # --- 5. MESSAGE CONTROLS ---
    if action == "msg_delete":
        if not rep:
            return "⚠️ Reply to the message you want to delete."
        await rep.delete()
        return "🗑️ Message delete kar diya."

    if action == "msg_pin":
        if not rep:
            return "⚠️ Reply to the message you want to pin."
        silent = bool(act.get("silent", False))
        await bot.pin_chat_message(chat_id=chat.id, message_id=rep.message_id, disable_notification=silent)
        return "📌 Message pin kar diya" + (" (silently)." if silent else "!")

    if action == "msg_unpin":
        if rep:
            await bot.unpin_chat_message(chat_id=chat.id, message_id=rep.message_id)
        else:
            await bot.unpin_chat_message(chat_id=chat.id)
        return "📌 Message unpin kar diya."

    if action == "msg_unpin_all":
        if is_forum and effective_tid:
            await bot.unpin_all_forum_topic_messages(chat_id=chat.id, message_thread_id=effective_tid)
        else:
            await bot.unpin_all_chat_messages(chat_id=chat.id)
        return "📌 Saare pinned messages unpin kar diye!"

    if action == "msg_purge":
        cnt = max(1, min(100, int(act.get("count") or 5)))
        deleted = 0
        start_id = rep.message_id if rep else max(1, message.message_id - cnt)
        end_id = message.message_id
        # Cap range to 100 message IDs so we never hang
        ids = list(range(max(start_id, end_id - 100), end_id))[-cnt:]
        for mid in reversed(ids):
            try:
                await bot.delete_message(chat_id=chat.id, message_id=mid)
                deleted += 1
            except Exception:
                continue
        return f"🧹 <b>{deleted}</b> message(s) delete kar diye!"

    if action == "msg_announce":
        body = str(act.get("text") or "").strip()
        if not body:
            return "⚠️ Announcement  empty hai."
        kw: dict[str, Any] = {"chat_id": chat.id, "text": f"📢 <b>ANNOUNCEMENT</b>\n\n{html.escape(body)}", "parse_mode": "HTML"}
        if thread_id:
            kw["message_thread_id"] = thread_id
        sent = await bot.send_message(**kw)
        if act.get("pin"):
            try:
                await bot.pin_chat_message(chat_id=chat.id, message_id=sent.message_id, disable_notification=False)
            except Exception:
                pass
        return "✅ Posted the announcement" + (" and pinned it!" if act.get("pin") else "!")

    if action == "status_check":
        info = get_chat_active_rules(chat.id)
        if act.get("for_user"):
            tgt = await _need_target()
            if tgt:
                uid, uname = tgt
                matched_u = next((u for u in info["users"] if int(u["user_id"]) == int(uid)), None)
                if not matched_u or not matched_u.get("rules"):
                    return f"✅ {_user_mention_html(uid, uname)} par abhi koi media block active nahi hai."
                parts_u = []
                for r in matched_u["rules"]:
                    lbl = MEDIA_LABELS.get(r["media_type"], r["media_type"])
                    tid_val = int(r.get("topic_id") or 0)
                    scope = f"Topic #{tid_val}" if tid_val else "Full Group"
                    exp = float(r.get("expires_at") or 0)
                    rem = f" ({_fmt_duration(max(1, int(exp - time.time())))} left)" if exp > time.time() else ""
                    parts_u.append(f"• <b>{html.escape(lbl)}</b> — {scope}{rem}")
                return f"🛡️ {_user_mention_html(uid, uname)} ke active blocks:\n" + "\n".join(parts_u)
        lines = ["🛡️ <b>ELISHA • ACTIVE SURGICAL MODERATION</b>"]
        if info["users"]:
            lines.append("\n👤 <b>User-Specific Blocks:</b>")
            for uentry in info["users"][:15]:
                uid = uentry["user_id"]
                dname = next((r["display_name"] for r in uentry["rules"] if r.get("display_name")), f"User {uid}")
                mlist = ", ".join(sorted({MEDIA_LABELS.get(r["media_type"], r["media_type"]) for r in uentry["rules"]}))
                lines.append(f"  • {_user_mention_html(uid, dname)}: <b>{html.escape(mlist)}</b>")
        if info["topics"]:
            lines.append("\n🔒 <b>Topic / Group Locks:</b>")
            for tid_k, mlist in info["topics"].items():
                scope = "Whole Group" if tid_k == 0 else f"Topic #{tid_k}"
                lines.append(f"  • {scope}: <b>{html.escape(', '.join(MEDIA_LABELS.get(m, m) for m in mlist))}</b>")
        if info["slowmodes"]:
            lines.append("\n🐢 <b>Slow Mode:</b>")
            for tid_k, sec in info["slowmodes"].items():
                scope = "Whole Group" if tid_k == 0 else f"Topic #{tid_k}"
                lines.append(f"  • {scope}: <b>{sec}s</b>")
        if len(lines) == 1:
            lines.append("\n✨ No user media block, topic lock, or slow mode is active right now.")
        return "\n".join(lines)

    return ""


# ==============================================================================
# HOT-PATH ENFORCER (group=-98): O(1) SURGICAL USER MEDIA + TOPIC LOCK + SLOWMODE
# ==============================================================================
async def enforce_owner_guards(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or chat.type not in ("group", "supergroup") or not user:
        return

    # Passively index username -> user_id for fast @mention lookup
    if getattr(user, "username", None):
        remember_user(chat.id, user.id, user.username, user.full_name)

    # Never restrict the Owner or Elisha herself
    bot_id = getattr(context.bot, "id", None)
    if _is_owner(user.id) or (bot_id is not None and int(user.id) == int(bot_id)):
        return

    is_forum = bool(getattr(chat, "is_forum", False))
    tid = getattr(message, "message_thread_id", None) if is_forum else None
    effective_tid = int(tid) if (tid is not None and int(tid) != 1) else 0
    msg_types = _detect_message_types(message)

    # 1. Surgical Per-User Media Block (applies ONLY to that exact user!)
    blocked_mt = check_user_message_blocked(chat.id, user.id, effective_tid, msg_types)
    if blocked_mt is not None:
        try:
            await message.delete()
        except Exception:
            pass
        raise ApplicationHandlerStop

    # 2. Topic / Group Lock (check admin exemption lazily ONLY if a lock is actually triggered!)
    locked_mt = check_topic_locked(chat.id, effective_tid, msg_types)
    if locked_mt is not None:
        try:
            member = await context.bot.get_chat_member(chat.id, user.id)
            if member.status in ("administrator", "creator"):
                return
        except Exception:
            pass
        try:
            await message.delete()
        except Exception:
            pass
        raise ApplicationHandlerStop

    # 3. Bot-Enforced Slowmode
    wait_sec = check_slowmode_violation(chat.id, effective_tid, user.id)
    if wait_sec > 0:
        try:
            member = await context.bot.get_chat_member(chat.id, user.id)
            if member.status in ("administrator", "creator"):
                return
        except Exception:
            pass
        try:
            await message.delete()
        except Exception:
            pass
        raise ApplicationHandlerStop


# ==============================================================================
# OWNER NATURAL-LANGUAGE COMMAND HANDLER (group=-25)
# ==============================================================================
_HANDLED_OWNER_MSGS: dict[tuple[int, int], float] = {}
_LEGACY_MODE_RE = re.compile(r"(?i)\b(?:night\s*mode|class\s*mode|day\s*mode|quiet\s*mode|total\s*silence)\b")


async def handle_owner_nl_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or chat.type not in ("group", "supergroup") or not user:
        return
    if not _is_owner(user.id):
        return
    try:
        from app.services.owner_ai_sync import is_owner_ai_enabled_synced
        if not is_owner_ai_enabled_synced():
            return
    except Exception:
        pass

    # Prevent duplicate replies on the same message_id (e.g. edits/retries)
    _mkey = (int(chat.id), int(message.message_id))
    _now_ts = time.time()
    if _mkey in _HANDLED_OWNER_MSGS and (_now_ts - _HANDLED_OWNER_MSGS[_mkey]) < 60:
        return
    _HANDLED_OWNER_MSGS[_mkey] = _now_ts
    if len(_HANDLED_OWNER_MSGS) > 500:
        for _k in [k for k, v in list(_HANDLED_OWNER_MSGS.items()) if (_now_ts - v) > 120]:
            _HANDLED_OWNER_MSGS.pop(_k, None)

    raw_text = (message.text or "").strip()
    if not raw_text or not _ELISHA_WORD_RE.search(raw_text):
        return

    # Let existing exact "Elisha mute/unmute whole group [till ...]" run untouched with its aesthetic banner!
    if _EXACT_WHOLE_GROUP_MUTE_RE.match(raw_text):
        return

    # Let owner_ai_commands (-97) handle Night/Class/Day/Quiet modes with its custom cards
    if _LEGACY_MODE_RE.search(raw_text):
        return

    # ELISHA_ADMIN_STICKER_YIELD_V91: Yield group/admin sticker silence commands to owner_ai_commands
    if re.search(r"(?i)\b(?:stickers?|stikers?)\b", raw_text) and re.search(r"(?i)\b(?:admins?|sabki|sabke|sabhi)\b", raw_text):
        return

    # Quick skip for casual chat / academic doubts with zero moderation/admin hints
    if not _ACTION_HINT_RE.search(raw_text):
        return

    rep = _get_real_reply(message)
    has_reply = rep is not None
    bot_uname = (getattr(context.bot, "username", None) or "").lower()
    has_mention = any(
        m.group(1).lower() != bot_uname and "elisha" not in m.group(1).lower()
        for m in re.finditer(r"@([A-Za-z0-9_]{4,32})", raw_text)
    ) or any(getattr(e, "type", "") == "text_mention" for e in (getattr(message, "entities", None) or []))

    # Layer 1: Instant 0ms deterministic parser
    actions = _parse_deterministic(raw_text, has_reply=has_reply, has_mention=has_mention)

    # Safety guard: pure questions ("dekho ...", "kya ... hai", "?") without an explicit action verb
    # must NEVER trigger destructive blocks/mutes via AI hallucination!
    _looks_like_question = (
        raw_text.endswith("?")
        or bool(re.search(r"(?i)\b(kya\s+.*\bhain?|dekho|batao|check\s+kar|dikhao|kaun|kiska)\b", raw_text))
    )
    _has_imperative = bool(re.search(
        r"(?i)\b(kardo|kar\s+do|karo|kar\s+de|kar\s+dena|laga\s*do|hata\s*do|uda\s*do|de\s+do|nikal\s*do|bana\s*do|rakh\s*do|set\s+kar|block\s+kar|unblock\s+kar|mute\s+kar|unmute\s+kar|ban\s+kar|kick\s+kar|close\s+kar|reopen\s+kar|open\s+kar|pin\s+kar|unpin\s+kar|delete\s+kar)\b",
        raw_text,
    ))
    if actions is None and _looks_like_question and not _has_imperative:
        if re.search(r"(?i)\b(band|bnd|off|block|lock|mute|status|active|warn)\b", raw_text):
            actions = [{"action": "status_check", "for_user": bool(has_reply or has_mention)}]
        else:
            return

    # Layer 2: AI Multi-Action Intent Planner (handles ANY free-form Hinglish/Hindi/English order!)
    if actions is None:
        rep_name = (rep.from_user.full_name if (rep and rep.from_user) else "")
        is_forum = bool(getattr(chat, "is_forum", False))
        tid = getattr(message, "message_thread_id", None) if is_forum else None
        actions = await asyncio.to_thread(
            _plan_actions_with_ai_sync, raw_text, has_reply, rep_name, is_forum, tid
        )

    if not actions:
        # Not an actionable command -> let normal group_ai respond naturally!
        return

    results: list[str] = []
    for act in actions:
        try:
            res_line = await _execute_single_action(act, update, context)
            if res_line:
                results.append(res_line)
        except Exception as exc:
            err_s = str(exc)
            if "not enough rights" in err_s.lower() or "need to be inviter" in err_s.lower() or "can't" in err_s.lower():
                results.append(f"⚠️ Telegram permission missing ({html.escape(err_s[:110])}). Bot ko required admin right do.")
            else:
                logger.exception("Owner NL action %s failed", act)
                results.append(f"⚠️ Action failed ({html.escape(type(exc).__name__)}: {html.escape(err_s[:110])})")

    if results:
        # OWNER_AI_SYNC_V7_RES
        visible_results = [r for r in results if r and r != "__OFFICIAL_CARD_SENT__"]
        if not visible_results:
            raise ApplicationHandlerStop
        try:
            from app.services.owner_ai_sync import fire_owner_mod_sync_bg
            _act_names = ", ".join(str(a.get("action") or "") for a in actions if isinstance(a, dict))
            _plain_det = re.sub(r"<[^>]+>", "", " | ".join(visible_results))[:240]
            fire_owner_mod_sync_bg(
                context.bot,
                chat_id=chat.id,
                chat_title=getattr(chat, "title", "") or f"Chat {chat.id}",
                actor_id=int(getattr(user, "id", 0) or 0),
                actor_name=str(getattr(user, "full_name", None) or getattr(user, "first_name", None) or "Owner"),
                action_label=f"NL Mod: {_act_names or 'Action'}",
                detail=_plain_det,
                engine="NL Phrase Sync",
                synced_layers="Moderation DB + Guard Cache + Group Card",
            )
        except Exception:
            pass
        reply_html = "\n".join(visible_results)
        try:
            await message.reply_text(reply_html, parse_mode="HTML", disable_web_page_preview=True)
        except Exception:
            kw: dict[str, Any] = {
                "chat_id": chat.id,
                "text": reply_html,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }
            if getattr(chat, "is_forum", False) and message.message_thread_id:
                kw["message_thread_id"] = message.message_thread_id
            try:
                await context.bot.send_message(**kw)
            except Exception:
                pass
        raise ApplicationHandlerStop


async def _sync_standard_unmute_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Passive sync: when owner runs /unmute or /unchup, also clear any surgical owner_nl_mod blocks."""
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or chat.type not in ("group", "supergroup") or not user:
        return
    if not _is_owner(user.id):
        return
    tgt = await _resolve_target_user(message, chat.id, context.bot)
    if tgt:
        uid, _uname = tgt
        remove_user_media_block(chat.id, uid, ["all"])


def register_owner_nl_actions(application) -> None:
    init_store()
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & ~filters.StatusUpdate.ALL,
            enforce_owner_guards,
        ),
        group=-98,
    )
    application.add_handler(
        CommandHandler(
            ["unmute", "unchup", "unblock"],
            _sync_standard_unmute_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-95,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & filters.TEXT & ~filters.COMMAND,
            handle_owner_nl_command,
        ),
        group=-99,
    )
    logger.info("Registered Elisha Owner Natural-Language Action Engine (groups -99, -98).")

# ELISHA_ENGLISH_STICKER_REPLY_FIX_V20_6
