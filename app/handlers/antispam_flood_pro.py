"""ELISHA — Ultra-Fast Anti-Spam & Flood Protection Pro Engine.

Fixes & Upgrades:
- Instant 0ms RAM lockout during active flood bursts (zero duplicate alerts!)
- Atomic alert deduplication (strictly 1 clean notice per user per 45s cooldown)
- Full Burst Sweep: deletes ALL messages from the flood burst in 1 batch API call
- 3-Layer Smart Detection:
  1. Crash/Lag Unicode bomb (e.g. 𒐫, ﷽, Zalgo) — instant catch on 1st message
  2. Rapid machine-gun burst (>= 4 msgs in 1.8s, or configured limit if lower)
  3. Configured sliding window (> fl_limit msgs in 8s) + Duplicate copy-paste spam (>= 4 identical msgs in 8s)
- Album / Media Group immunity (multi-photo albums count as 1 message, not flood)
- RAM-cached settings/admin/approved checks for near-zero latency
- Clean First-Name-Only formatter (strips laggy Unicode & caps length)
- Safe Forum Topic & General chat message routing
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
import unicodedata
from collections import defaultdict, deque
from html import escape as html_escape
from typing import Any

from telegram import InlineKeyboardMarkup
from telegram.error import BadRequest
from telegram.ext import ApplicationHandlerStop

logger = logging.getLogger("elisha.antispam_flood_pro")

# ==============================================================================
# IN-MEMORY FAST STATE & CACHES
# ==============================================================================
_BURST_EVENTS: dict[tuple[int, int], deque[tuple[float, int, str, str | None]]] = defaultdict(lambda: deque(maxlen=48))
_BURST_MSG_IDS: dict[tuple[int, int], deque[tuple[float, int]]] = defaultdict(lambda: deque(maxlen=64))
_SEEN_MEDIA_GROUPS: dict[tuple[int, int, str], float] = {}

_FLOOD_LOCK_UNTIL: dict[tuple[int, int], float] = {}
_FLOOD_ALERT_UNTIL: dict[tuple[int, int], float] = {}

_CHAT_CFG_CACHE: dict[int, tuple[float, dict[str, Any]]] = {}
_ADMIN_CACHE: dict[tuple[int, int], tuple[float, bool]] = {}
_APPROVED_CACHE: dict[tuple[int, int], tuple[float, bool]] = {}

_CFG_TTL_SEC = 25.0
_ADMIN_TTL_SEC = 90.0
_APPROVED_TTL_SEC = 60.0

_RAPID_BURST_WINDOW = 1.8
_RAPID_BURST_MIN = 4
_DUP_WINDOW = 8.0
_DUP_THRESHOLD = 4
_SILENT_LOCK_SEC = 20.0
_SILENT_LOCK_FAIL_SEC = 45.0
_ALERT_COOLDOWN_SEC = 45.0

# Laggy/crash Unicode symbols (Cuneiform U+12000-1254F incl. 𒐫, Arabic ligatures ﷽/ﷺ, bidi/invisible)
_CRASH_CHAR_RE = re.compile(r"[\U00012000-\U0001254F\uFDFD\uFDFA\u06DD\u070F\u202A-\u202E\u2066-\u2069]")
_INVISIBLE_NAME_RE = re.compile(r"[\u200B-\u200F\u202A-\u202E\u2060-\u206F\uFEFF\u034F\u115F\u1160\u3164\uFFA0]")


def invalidate_antispam_cache(chat_id: int | None = None) -> None:
    if chat_id is None:
        _CHAT_CFG_CACHE.clear()
    else:
        _CHAT_CFG_CACHE.pop(int(chat_id), None)


def clear_flood_state_for_user(chat_id: int, user_id: int) -> None:
    """Clear RAM lockout & burst history when an admin unmutes a user."""
    key = (int(chat_id), int(user_id))
    _FLOOD_LOCK_UNTIL.pop(key, None)
    _FLOOD_ALERT_UNTIL.pop(key, None)
    _BURST_EVENTS.pop(key, None)
    _BURST_MSG_IDS.pop(key, None)


# ==============================================================================
# CLEAN FIRST-NAME-ONLY FORMATTER (NO LAST NAME, NO LAGGY UNICODE SPAM)
# ==============================================================================
def clean_first_name(user: Any, max_len: int = 24) -> str:
    """Return a clean, safe HTML-escaped FIRST NAME only (never full_name/last_name)."""
    raw = str(getattr(user, "first_name", None) or "").strip()
    if raw:
        cleaned = _CRASH_CHAR_RE.sub("", raw)
        cleaned = _INVISIBLE_NAME_RE.sub("", cleaned)
        out_chars: list[str] = []
        combining_run = 0
        for ch in cleaned:
            cat = unicodedata.category(ch)
            if cat in ("Cc", "Cs", "Co"):
                continue
            if cat in ("Mn", "Me"):
                combining_run += 1
                if combining_run > 1:
                    continue
            else:
                combining_run = 0
            out_chars.append(ch)
        cleaned = " ".join("".join(out_chars).split()).strip()
    else:
        cleaned = ""

    if not cleaned:
        cleaned = "Member"
    elif len(cleaned) > max_len:
        cleaned = cleaned[: max(1, max_len - 1)].rstrip() + "…"
    return html_escape(cleaned)


def user_first_name_mention(user: Any, max_len: int = 24) -> str:
    uid = int(getattr(user, "id", 0) or 0)
    return f'<a href="tg://user?id={uid}">{clean_first_name(user, max_len=max_len)}</a>'


# ==============================================================================
# CRASH / LAG UNICODE & MESSAGE SIGNATURE DETECTION
# ==============================================================================
def is_crash_unicode_spam(text: str | None) -> bool:
    s = str(text or "")
    if not s:
        return False
    if len(_CRASH_CHAR_RE.findall(s)) >= 12:
        return True
    if len(s) >= 40:
        combining = sum(1 for ch in s if unicodedata.category(ch) in ("Mn", "Me"))
        if combining >= 45 and (combining / max(1, len(s))) >= 0.45:
            return True
    return False


def _message_signature(message: Any) -> str:
    txt = (getattr(message, "text", None) or getattr(message, "caption", None) or "").strip()
    if txt:
        norm = " ".join(txt.lower().split())
        return f"t:{norm[:120]}"
    st = getattr(message, "sticker", None)
    if st is not None:
        return f"s:{getattr(st, 'file_unique_id', '') or getattr(st, 'emoji', '')}"
    anim = getattr(message, "animation", None)
    if anim is not None:
        return f"g:{getattr(anim, 'file_unique_id', '')}"
    return ""


# ==============================================================================
# SAFE FORUM TOPIC / GENERAL NOTICE SENDER
# ==============================================================================
async def send_safe_topic_message(
    bot: Any,
    message: Any,
    text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    kw: dict[str, Any] = {
        "chat_id": message.chat_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if reply_markup is not None:
        kw["reply_markup"] = reply_markup

    is_topic = bool(getattr(message, "is_topic_message", False))
    tid = getattr(message, "message_thread_id", None) if is_topic else None
    if tid is not None and int(tid) > 1:
        kw["message_thread_id"] = int(tid)

    try:
        await bot.send_message(**kw)
    except BadRequest as exc:
        if "message thread not found" in str(exc).lower() and "message_thread_id" in kw:
            kw.pop("message_thread_id", None)
            try:
                await bot.send_message(**kw)
            except Exception:
                pass
    except Exception:
        pass


# ==============================================================================
# CACHED LOOKUPS (LOW-LATENCY RAID PROTECTION)
# ==============================================================================
async def get_cached_antispam_cfg(chat_id: int) -> dict[str, Any]:
    cid = int(chat_id)
    now = time.monotonic()
    cached = _CHAT_CFG_CACHE.get(cid)
    if cached is not None and now < cached[0]:
        return cached[1]

    from app.handlers import antispam_controls as ac

    flood_en = await ac.get_antispam_enabled(cid, "flood")
    links_en = await ac.get_antispam_enabled(cid, "links")
    qr_en = await ac.get_antispam_enabled(cid, "qr")
    fl_limit = await ac.get_flood_limit(cid) if flood_en else ac._FLOOD_LIMIT
    fl_pun = await ac.get_fl_link_punishment(cid, "flood") if flood_en else "mute"

    cfg = {
        "flood": bool(flood_en),
        "links": bool(links_en),
        "qr": bool(qr_en),
        "flood_limit": int(fl_limit),
        "flood_pun": str(fl_pun),
    }
    _CHAT_CFG_CACHE[cid] = (now + _CFG_TTL_SEC, cfg)
    return cfg


async def is_cached_privileged(bot: Any, chat_id: int, user_id: int) -> bool:
    """Fast RAM-cached check for approved members & Telegram admins."""
    cid, uid = int(chat_id), int(user_id)
    now = time.monotonic()
    key = (cid, uid)

    app_c = _APPROVED_CACHE.get(key)
    if app_c is not None and now < app_c[0]:
        if app_c[1]:
            return True
    else:
        is_app = False
        try:
            from app.services.approved_members import is_approved_member
            is_app = bool(await is_approved_member(cid, uid))
        except Exception:
            is_app = False
        _APPROVED_CACHE[key] = (now + _APPROVED_TTL_SEC, is_app)
        if is_app:
            return True

    adm_c = _ADMIN_CACHE.get(key)
    if adm_c is not None and now < adm_c[0]:
        return adm_c[1]

    is_adm = False
    try:
        from app.handlers import antispam_controls as ac
        is_adm = bool(await ac._is_group_admin(bot, cid, uid))
        _ADMIN_CACHE[key] = (now + _ADMIN_TTL_SEC, is_adm)
    except Exception:
        return False
    return is_adm


# ==============================================================================
# FAST PARALLEL BURST MESSAGE SWEEPER
# ==============================================================================
async def _sweep_delete_messages(bot: Any, chat_id: int, msg_ids: list[int]) -> int:
    unique_ids = sorted({int(mid) for mid in msg_ids if int(mid) > 0})
    if not unique_ids:
        return 0

    deleted = 0
    batch_fn = getattr(bot, "delete_messages", None)
    if callable(batch_fn) and len(unique_ids) > 1:
        all_ok = True
        for i in range(0, len(unique_ids), 100):
            chunk = unique_ids[i : i + 100]
            try:
                await batch_fn(chat_id=chat_id, message_ids=chunk)
                deleted += len(chunk)
            except Exception:
                all_ok = False
                break
        if all_ok:
            return deleted

    sem = asyncio.Semaphore(8)

    async def _del_one(mid: int) -> bool:
        async with sem:
            try:
                await bot.delete_message(chat_id=chat_id, message_id=mid)
                return True
            except Exception:
                return False

    results = await asyncio.gather(*(_del_one(mid) for mid in unique_ids), return_exceptions=True)
    return sum(1 for r in results if r is True)


async def _silent_delete_one(bot: Any, chat_id: int, message_id: int) -> None:
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except Exception:
        pass


def _prune_stale_maps(now: float) -> None:
    if len(_FLOOD_LOCK_UNTIL) > 512:
        for k in [k for k, v in list(_FLOOD_LOCK_UNTIL.items()) if now >= v]:
            _FLOOD_LOCK_UNTIL.pop(k, None)
    if len(_FLOOD_ALERT_UNTIL) > 512:
        for k in [k for k, v in list(_FLOOD_ALERT_UNTIL.items()) if now >= v]:
            _FLOOD_ALERT_UNTIL.pop(k, None)
    if len(_SEEN_MEDIA_GROUPS) > 256:
        for k in [k for k, v in list(_SEEN_MEDIA_GROUPS.items()) if now - v > 10.0]:
            _SEEN_MEDIA_GROUPS.pop(k, None)


# ==============================================================================
# MAIN ULTRA-FAST FLOOD ENGINE
# ==============================================================================
async def fast_flood_precheck(update: Any, context: Any) -> bool:
    """0ms RAM pre-gate: if user is ALREADY in an active flood lockout, delete immediately & stop."""
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or not user or chat.type not in ("group", "supergroup"):
        return False

    key = (int(chat.id), int(user.id))
    now = time.monotonic()
    lock_until = _FLOOD_LOCK_UNTIL.get(key, 0.0)
    if now < lock_until:
        try:
            context.application.create_task(
                _silent_delete_one(context.bot, int(chat.id), int(message.message_id)),
                name=f"flood-lock-del-{chat.id}-{message.message_id}",
            )
        except Exception:
            await _silent_delete_one(context.bot, int(chat.id), int(message.message_id))
        raise ApplicationHandlerStop
    return False


async def evaluate_and_enforce_flood(
    update: Any,
    context: Any,
    cfg: dict[str, Any],
) -> None:
    """Advanced multi-layer flood detection + atomic dedupe + full burst purge + 1st-name-only alert."""
    if not cfg.get("flood"):
        return

    from app.handlers import antispam_controls as ac

    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or not user:
        return

    cid = int(chat.id)
    uid = int(user.id)
    mid = int(message.message_id)
    key = (cid, uid)
    now = time.monotonic()
    _prune_stale_maps(now)

    if now < _FLOOD_LOCK_UNTIL.get(key, 0.0):
        await _silent_delete_one(context.bot, cid, mid)
        raise ApplicationHandlerStop

    fl_window = float(getattr(ac, "_FLOOD_WINDOW", 8.0) or 8.0)
    fl_limit = int(cfg.get("flood_limit") or getattr(ac, "_FLOOD_LIMIT", 5) or 5)
    pun = str(cfg.get("flood_pun") or "mute")

    mid_q = _BURST_MSG_IDS[key]
    while mid_q and now - mid_q[0][0] > (fl_window + 2.0):
        mid_q.popleft()
    mid_q.append((now, mid))

    mgid = getattr(message, "media_group_id", None)
    count_this_msg = True
    if mgid:
        mg_key = (cid, uid, str(mgid))
        prev_mg = _SEEN_MEDIA_GROUPS.get(mg_key)
        _SEEN_MEDIA_GROUPS[mg_key] = now
        if prev_mg is not None and (now - prev_mg) <= 5.0:
            count_this_msg = False

    text_value = (getattr(message, "text", None) or getattr(message, "caption", None) or "")
    sig = _message_signature(message)

    events = _BURST_EVENTS[key]
    while events and now - events[0][0] > fl_window:
        events.popleft()
    if count_this_msg:
        events.append((now, mid, sig, str(mgid) if mgid else None))

    # ── Multi-Layer Trigger Check ────────────────────────────────────────────
    trigger_reason: str | None = None

    # Layer 1: Crash / Lag Unicode bomb (instant catch on 1st message!)
    if is_crash_unicode_spam(text_value):
        trigger_reason = "Sending lag/crash Unicode spam characters is not allowed."

    # Layer 2: Configured sliding window flood (> fl_limit in 8s)
    if trigger_reason is None and len(events) > fl_limit:
        trigger_reason = (
            f"Sending more than {fl_limit} messages within {int(fl_window)} seconds (flooding) is not allowed."
        )

    # Layer 3: Rapid machine-gun burst (>= 4 msgs in 1.8s)
    if trigger_reason is None:
        rapid_cap = min(fl_limit, _RAPID_BURST_MIN) if fl_limit >= 2 else 2
        if rapid_cap >= 3:
            rapid_count = sum(1 for ts, _, _, _ in events if (now - ts) <= _RAPID_BURST_WINDOW)
            if rapid_count >= rapid_cap:
                trigger_reason = (
                    f"Rapid burst flooding ({rapid_count} messages in under {int(round(_RAPID_BURST_WINDOW))}s) is not allowed."
                )

    # Layer 4: Identical copy-paste / sticker spam (>= 4 identical in 8s)
    if trigger_reason is None and sig:
        dup_threshold = min(fl_limit, _DUP_THRESHOLD) if fl_limit >= 3 else 3
        dup_count = sum(1 for ts, _, s, _ in events if s == sig and (now - ts) <= _DUP_WINDOW)
        if dup_count >= dup_threshold:
            trigger_reason = "Repeated identical message spamming is not allowed."

    if trigger_reason is None:
        return

    # ── ATOMIC LOCK & BURST SNAPSHOT (SYNCHRONOUS — BEFORE ANY AWAIT!) ──────
    _FLOOD_LOCK_UNTIL[key] = now + _SILENT_LOCK_SEC
    burst_ids = [m for _, m in list(mid_q)]
    if mid not in burst_ids:
        burst_ids.append(mid)
    events.clear()
    mid_q.clear()

    should_send_alert = now >= _FLOOD_ALERT_UNTIL.get(key, 0.0)
    if should_send_alert:
        _FLOOD_ALERT_UNTIL[key] = now + _ALERT_COOLDOWN_SEC

    # 1) Apply punishment IMMEDIATELY (cuts off spammer on Telegram servers first)
    muted_or_ok, act_txt = await ac._apply_punishment(context.bot, cid, uid, pun)
    if pun == "mute" and not muted_or_ok:
        _FLOOD_LOCK_UNTIL[key] = time.monotonic() + _SILENT_LOCK_FAIL_SEC

    # 2) Purge ALL burst messages in parallel / batch
    purged_n = await _sweep_delete_messages(context.bot, cid, burst_ids)

    # 3) Send strictly ONE sleek alert with FIRST NAME ONLY
    if should_send_alert:
        mention = user_first_name_mention(user)
        purge_line = f"\n🧹 <b>Purged:</b> {purged_n} spam messages" if purged_n > 1 else ""
        notice_text = (
            "🛡️ <b>Flood Protection Triggered</b>\n\n"
            f"👤 <b>Member:</b> {mention} (<code>{uid}</code>)\n"
            f"{act_txt}{purge_line}\n"
            f"📌 <b>Reason:</b> {html_escape(trigger_reason)}"
        )
        await send_safe_topic_message(
            context.bot,
            message,
            notice_text,
            reply_markup=ac._mod_action_keyboard(cid, uid, "fldact"),
        )

    raise ApplicationHandlerStop
