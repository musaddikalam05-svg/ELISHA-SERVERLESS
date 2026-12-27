# -*- coding: utf-8 -*-
"""app/services/chatautomation_purge_pro.py — ELISHA ChatAutomation Group Purge Pro (v123.0).

Runs directly on the Owner's Telethon Userbot (`chatautomation_userbot`) so:
  - `/delete all` (or `.delete all` / `/del all`)
  - `/delete 1d` / `/delete 2d` / `/delete 3d` (and any `m`/`h`/`d`/`w` duration!)
  - `/delete old 3d` (delete messages OLDER than 3 days)
  - `/delete 50` (delete last N messages)
  - `/delete stop` (stop an active purge immediately)
work silently in ANY group or forum topic — whether ELISHA Bot is in that group or NOT!

Zero bot name, zero group trace, 100-msg batch speed, FloodWait auto-retry, pinned message
protection, and full Owner DM control panel + live progress + history log.
"""
from __future__ import annotations

import asyncio
import contextlib
import html
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

logger = logging.getLogger("elisha.ca_purge")

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "app" / "data"
STATE_FILE = DATA_DIR / "chatautomation_purge.json"
IST = ZoneInfo("Asia/Kolkata")
OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
PREFIX = "ca:"

_STATE_CACHE: dict[str, Any] | None = None
# Active purge jobs keyed by chat_id -> job state dict
_ACTIVE_JOBS: dict[int, dict[str, Any]] = {}


def _fmt_ist(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts or time.time(), IST).strftime("%d %b %Y, %I:%M %p IST")


def _request_vault_sync(reason: str = "ca_purge") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def _default_state() -> dict[str, Any]:
    return {
        "version": 123,
        "enabled": True,
        "delete_cmd": True,
        "dm_notify": True,
        "protect_pinned": True,
        "exclude_bots": False,
        "topic_scoped": True,
        "total_runs": 0,
        "total_messages_deleted": 0,
        "history": [],
    }


def load_purge_state() -> dict[str, Any]:
    global _STATE_CACHE
    if _STATE_CACHE is not None:
        return _STATE_CACHE
    st = _default_state()
    try:
        if STATE_FILE.is_file():
            raw = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                st.update(raw)
    except Exception:
        pass
    if not isinstance(st.get("history"), list):
        st["history"] = []
    _STATE_CACHE = st
    return st


def save_purge_state(st: dict[str, Any], *, reason: str = "ca_purge") -> dict[str, Any]:
    global _STATE_CACHE
    st["version"] = 123
    st["history"] = list(st.get("history") or [])[:200]
    _STATE_CACHE = st
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, STATE_FILE)
        _request_vault_sync(reason)
    except Exception as exc:
        logger.warning("CAPurge save failed: %s", exc)
    return st


def update_purge_settings(**changes) -> dict[str, Any]:
    st = load_purge_state()
    for k, v in changes.items():
        if k in ("enabled", "delete_cmd", "dm_notify", "protect_pinned", "exclude_bots", "topic_scoped"):
            st[k] = bool(v)
    return save_purge_state(st, reason="ca_purge_cfg")


def clear_purge_history() -> int:
    st = load_purge_state()
    n = len(st.get("history") or [])
    st["history"] = []
    save_purge_state(st, reason="ca_purge_clear")
    return n


def get_active_jobs() -> dict[int, dict[str, Any]]:
    return dict(_ACTIVE_JOBS)


def stop_purge_job(chat_id: int) -> bool:
    job = _ACTIVE_JOBS.get(int(chat_id))
    if not isinstance(job, dict):
        return False
    job["cancelled"] = True
    t = job.get("task")
    if t is not None and not t.done():
        # Let loop break cleanly at next iteration; cancel only if sleeping
        pass
    return True


def stop_all_purge_jobs() -> int:
    cnt = 0
    for cid in list(_ACTIVE_JOBS.keys()):
        if stop_purge_job(cid):
            cnt += 1
    return cnt


# ==============================================================================
# COMMAND PARSER: `/delete all`, `/delete 1d`, `/delete 2d`, `/delete 3d`, etc.
# ==============================================================================
_CMD_RE = re.compile(
    r"^(?:[/.]\s*(?:delete|del))(?:@\w+)?(?:\s+(.*))?$",
    re.IGNORECASE,
)
_DUR_RE = re.compile(r"^(\d+)\s*(m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days|w|wk|wks|week|weeks)$", re.IGNORECASE)


def parse_purge_command(raw_text: str) -> dict[str, Any] | None:
    """Parse outgoing group purge commands:
      - `/delete all` / `.delete all` / `/del all` (+ optional `group` to force whole group from inside a topic)
      - `/delete 1d` / `/delete 2d` / `/delete 3d` / `/delete 6h` / `/delete 30m` / `/delete 7d`
      - `/delete old 3d` / `/delete >3d` (delete messages OLDER than 3d)
      - `/delete 50` (delete last 50 messages)
      - `/delete stop` / `/delete cancel` (stop running purge)
      - `/delete` (when replying to a message -> delete from that message up to now)
    Returns parsed dict or None if not a purge command.
    """
    txt = str(raw_text or "").strip()
    m = _CMD_RE.match(txt)
    if not m:
        return None
    arg_str = (m.group(1) or "").strip()
    if not arg_str:
        return {"kind": "reply_from", "label": "From Replied Msg", "force_whole_group": False}

    tokens = arg_str.split()
    force_whole_group = False
    clean_tokens: list[str] = []
    for tok in tokens:
        if tok.lower() in ("group", "whole", "fullgroup"):
            force_whole_group = True
        else:
            clean_tokens.append(tok)

    if not clean_tokens:
        return {"kind": "reply_from", "label": "From Replied Msg", "force_whole_group": force_whole_group}

    first = clean_tokens[0].lower()
    if first in ("stop", "cancel", "abort"):
        return {"kind": "stop", "label": "STOP", "force_whole_group": False}

    if first == "all":
        return {"kind": "all", "label": "ALL", "force_whole_group": force_whole_group}

    # Older-than mode: `/delete old 3d` or `/delete >3d`
    older_mode = False
    dur_candidate = ""
    if first in ("old", "older", "before") and len(clean_tokens) >= 2:
        older_mode = True
        dur_candidate = "".join(clean_tokens[1:])
    elif first.startswith(">"):
        older_mode = True
        dur_candidate = "".join(clean_tokens)[1:]
    else:
        dur_candidate = "".join(clean_tokens)

    # Numeric count: `/delete 50`
    if not older_mode and dur_candidate.isdigit():
        cnt = max(1, min(50000, int(dur_candidate)))
        return {"kind": "count", "count": cnt, "label": f"Last {cnt} Msgs", "force_whole_group": force_whole_group}

    md = _DUR_RE.match(dur_candidate)
    if md:
        val = max(1, int(md.group(1)))
        unit = md.group(2).lower()
        if unit.startswith("m"):
            secs = val * 60
            ulbl = f"{val}m"
        elif unit.startswith("h"):
            secs = val * 3600
            ulbl = f"{val}h"
        elif unit.startswith("w"):
            secs = val * 7 * 86400
            ulbl = f"{val}w"
        else:
            secs = val * 86400
            ulbl = f"{val}d"
        return {
            "kind": "older_than" if older_mode else "recent",
            "seconds": secs,
            "label": f"Older than {ulbl.upper()}" if older_mode else f"Last {ulbl.upper()}",
            "spec": f"old_{ulbl}" if older_mode else ulbl,
            "force_whole_group": force_whole_group,
        }

    return None


def _extract_topic_id(message: Any) -> int | None:
    """Detect forum topic thread ID on a Telethon Message (returns None for General/normal groups)."""
    rep = getattr(message, "reply_to", None)
    if rep is None:
        return None
    if getattr(rep, "forum_topic", False):
        tid = getattr(rep, "reply_to_top_id", None) or getattr(rep, "reply_to_msg_id", None)
        if tid and int(tid) > 1:
            return int(tid)
    return None


async def _get_pinned_msg_ids(client, entity: Any) -> set[int]:
    pinned: set[int] = set()
    try:
        from telethon.tl.types import InputMessagesFilterPinned

        async for pm in client.iter_messages(entity, filter=InputMessagesFilterPinned(), limit=50):
            if getattr(pm, "id", None):
                pinned.add(int(pm.id))
    except Exception:
        pass
    return pinned


async def _can_delete_others(client, entity: Any) -> bool:
    """Check if the Owner's Telethon account has admin delete_messages permission in this group."""
    try:
        perms = await client.get_permissions(entity, "me")
        if getattr(perms, "is_creator", False) or getattr(perms, "delete_messages", False):
            return True
    except Exception:
        # Fallback: assume true if permissions check is unsupported by stub/chat type
        return True
    return False


async def _delete_chunk_safe(client, entity: Any, msg_ids: list[int], job: dict[str, Any]) -> int:
    if not msg_ids:
        return 0
    for attempt in range(3):
        if job.get("cancelled"):
            return 0
        try:
            await client.delete_messages(entity, msg_ids, revoke=True)
            return len(msg_ids)
        except Exception as exc:
            ename = type(exc).__name__
            wait_s = getattr(exc, "seconds", None)
            if "FloodWait" in ename or wait_s is not None:
                sleep_for = min(60.0, max(1.0, float(wait_s or 3.0) + 0.5))
                job["flood_waits"] = int(job.get("flood_waits", 0)) + 1
                await asyncio.sleep(sleep_for)
                continue
            # Fallback: try smaller sub-chunks if 100-batch partially rejected
            if len(msg_ids) > 20 and attempt == 0:
                sub_del = 0
                for idx in range(0, len(msg_ids), 20):
                    if job.get("cancelled"):
                        break
                    with contextlib.suppress(Exception):
                        await client.delete_messages(entity, msg_ids[idx : idx + 20], revoke=True)
                        sub_del += len(msg_ids[idx : idx + 20])
                return sub_del
            return 0
    return 0


async def _send_or_edit_dm(bot, msg_id: int | None, text: str, kb: InlineKeyboardMarkup | None = None) -> int | None:
    if bot is None:
        return msg_id
    try:
        if msg_id is not None:
            await bot.edit_message_text(
                chat_id=OWNER_ID,
                message_id=int(msg_id),
                text=text,
                parse_mode="HTML",
                reply_markup=kb,
                disable_web_page_preview=True,
            )
            return msg_id
    except Exception:
        pass
    try:
        sent = await bot.send_message(
            chat_id=OWNER_ID,
            text=text,
            parse_mode="HTML",
            reply_markup=kb,
            disable_web_page_preview=True,
        )
        return int(sent.message_id) if getattr(sent, "message_id", None) else msg_id
    except Exception:
        return msg_id


async def run_group_purge(
    client,
    bot,
    *,
    chat_id: int,
    chat_title: str,
    plan: dict[str, Any],
    topic_id: int | None = None,
    reply_from_msg_id: int | None = None,
    cmd_msg_id: int | None = None,
) -> dict[str, Any]:
    """Execute ultra-fast 100-msg batch Telethon purge in ANY group/topic with zero group trace!"""
    cid = int(chat_id)
    st = load_purge_state()

    if cid in _ACTIVE_JOBS:
        return {"ok": False, "error": "A purge is already running in this group. Use /delete stop first.", "deleted": 0}

    kind = str(plan.get("kind") or "all")
    label = str(plan.get("label") or kind.upper())
    eff_topic_id = None if plan.get("force_whole_group") else (topic_id if st.get("topic_scoped", True) else None)

    started_at = time.time()
    job: dict[str, Any] = {
        "chat_id": cid,
        "chat_title": str(chat_title or f"Group {cid}")[:80],
        "label": label,
        "kind": kind,
        "topic_id": eff_topic_id,
        "started_at": started_at,
        "deleted": 0,
        "scanned": 0,
        "skipped_pinned": 0,
        "flood_waits": 0,
        "cancelled": False,
        "task": asyncio.current_task(),
    }
    _ACTIVE_JOBS[cid] = job

    dm_notify = bool(st.get("dm_notify", True))
    dm_mid: int | None = None
    stop_kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("🛑 Stop Purge Now", callback_data=f"{PREFIX}prg_stop:{cid}"),
    ]])

    try:
        entity = await client.get_input_entity(cid)
    except Exception:
        try:
            entity = await client.get_entity(cid)
        except Exception as exc:
            _ACTIVE_JOBS.pop(cid, None)
            err = f"Cannot access group {cid}: {type(exc).__name__}: {exc}"
            if dm_notify and bot:
                await _send_or_edit_dm(bot, None, f"⚠️ <b>Group Purge Failed:</b> <code>{html.escape(err)}</code>")
            return {"ok": False, "error": err, "deleted": 0}

    can_del_all = await _can_delete_others(client, entity)
    own_only = not can_del_all
    scope_desc = f"Topic <code>#{eff_topic_id}</code>" if eff_topic_id else "Whole Group"
    who_desc = "Own Messages Only (non-admin)" if own_only else "All Messages (Admin)"

    if dm_notify and bot:
        dm_mid = await _send_or_edit_dm(
            bot,
            None,
            (
                "🧹 <b>CHATAUTOMATION PURGE STARTED</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"• <b>Group:</b> {html.escape(job['chat_title'])}\n"
                f"• <b>Mode:</b> <code>{html.escape(label)}</code>\n"
                f"• <b>Scope:</b> {scope_desc} · {who_desc}\n"
                "• <b>Progress:</b> Scanning &amp; deleting in 100-msg batches…"
            ),
            kb=stop_kb,
        )

    pinned_ids: set[int] = set()
    if st.get("protect_pinned", True):
        pinned_ids = await _get_pinned_msg_ids(client, entity)

    exclude_bots = bool(st.get("exclude_bots", False))
    now_utc = datetime.now(timezone.utc)
    cutoff_utc: datetime | None = None
    if kind in ("recent", "older_than"):
        cutoff_utc = now_utc - timedelta(seconds=int(plan.get("seconds") or 86400))

    iter_kw: dict[str, Any] = {}
    if eff_topic_id:
        iter_kw["reply_to"] = int(eff_topic_id)
    if own_only:
        iter_kw["from_user"] = "me"
    if kind == "older_than" and cutoff_utc is not None:
        # Telethon `offset_date` fetches messages strictly OLDER than cutoff immediately!
        iter_kw["offset_date"] = cutoff_utc
    elif kind == "reply_from" and reply_from_msg_id:
        iter_kw["min_id"] = max(0, int(reply_from_msg_id) - 1)

    batch: list[int] = []
    last_dm_update = time.monotonic()
    target_count = int(plan.get("count") or 0) if kind == "count" else 0

    try:
        async for msg in client.iter_messages(entity, **iter_kw):
            if job.get("cancelled"):
                break
            mid = int(getattr(msg, "id", 0) or 0)
            if mid <= 0:
                continue
            if cmd_msg_id and mid == int(cmd_msg_id):
                continue

            job["scanned"] += 1

            # Check date cutoff for `recent` (e.g. `/delete 1d` / `2d` / `3d`):
            # Since Telethon iterates newest -> oldest, break immediately once msg.date < cutoff!
            if kind == "recent" and cutoff_utc is not None:
                mdate = getattr(msg, "date", None)
                if mdate is not None:
                    if mdate.tzinfo is None:
                        mdate = mdate.replace(tzinfo=timezone.utc)
                    if mdate < cutoff_utc:
                        break

            # Protect pinned messages (and topic starter message inside forum topics!)
            if mid in pinned_ids or (eff_topic_id and mid == int(eff_topic_id)):
                job["skipped_pinned"] += 1
                continue

            if exclude_bots:
                sender = getattr(msg, "sender", None)
                if getattr(sender, "bot", False):
                    continue

            batch.append(mid)
            if target_count and (job["deleted"] + len(batch)) >= target_count:
                deleted_now = await _delete_chunk_safe(client, entity, batch, job)
                job["deleted"] += deleted_now
                batch.clear()
                break

            if len(batch) >= 100:
                deleted_now = await _delete_chunk_safe(client, entity, batch, job)
                job["deleted"] += deleted_now
                batch.clear()

                now_m = time.monotonic()
                if dm_notify and bot and (now_m - last_dm_update) >= 3.0:
                    last_dm_update = now_m
                    dm_mid = await _send_or_edit_dm(
                        bot,
                        dm_mid,
                        (
                            "🧹 <b>CHATAUTOMATION PURGE RUNNING…</b>\n"
                            "━━━━━━━━━━━━━━━━━━\n"
                            f"• <b>Group:</b> {html.escape(job['chat_title'])}\n"
                            f"• <b>Mode:</b> <code>{html.escape(label)}</code> ({scope_desc})\n"
                            f"• <b>Deleted So Far:</b> <code>{job['deleted']}</code> msgs\n"
                            f"• <b>Elapsed:</b> <code>{int(time.time() - started_at)}s</code>"
                        ),
                        kb=stop_kb,
                    )
                await asyncio.sleep(0.08)

        # Flush remaining partial batch
        if batch and not job.get("cancelled"):
            deleted_now = await _delete_chunk_safe(client, entity, batch, job)
            job["deleted"] += deleted_now
            batch.clear()

    except Exception as exc:
        logger.warning("CAPurge loop error chat=%s: %s", cid, exc)
    finally:
        _ACTIVE_JOBS.pop(cid, None)

    elapsed = round(max(0.1, time.time() - started_at), 1)
    was_stopped = bool(job.get("cancelled"))
    status_word = "🛑 Stopped Early" if was_stopped else "✅ Completed"

    # Save to persistent purge history!
    st = load_purge_state()
    rec = {
        "chat_id": cid,
        "chat_title": job["chat_title"],
        "label": label,
        "topic_id": eff_topic_id,
        "deleted": int(job["deleted"]),
        "skipped_pinned": int(job["skipped_pinned"]),
        "own_only": own_only,
        "stopped": was_stopped,
        "elapsed_sec": elapsed,
        "finished_at": time.time(),
    }
    st["total_runs"] = int(st.get("total_runs", 0)) + 1
    st["total_messages_deleted"] = int(st.get("total_messages_deleted", 0)) + int(job["deleted"])
    hist = list(st.get("history") or [])
    hist.insert(0, rec)
    st["history"] = hist[:200]
    save_purge_state(st, reason="ca_purge_done")

    if dm_notify and bot:
        done_kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("🧹 Purge Panel", callback_data=f"{PREFIX}prg_home"),
            InlineKeyboardButton("📋 Purge History", callback_data=f"{PREFIX}prg_list:0"),
        ]])
        await _send_or_edit_dm(
            bot,
            dm_mid,
            (
                f"🧹 <b>CHATAUTOMATION PURGE — {status_word}</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"• <b>Group:</b> {html.escape(job['chat_title'])}\n"
                f"• <b>Mode:</b> <code>{html.escape(label)}</code> ({scope_desc})\n"
                f"• <b>Deleted:</b> <code>{job['deleted']}</code> message(s)\n"
                f"• <b>Pinned Protected:</b> <code>{job['skipped_pinned']}</code>\n"
                f"• <b>Access:</b> {who_desc}\n"
                f"• <b>Time Taken:</b> <code>{elapsed}s</code>\n"
                f"• <b>Finished:</b> {_fmt_ist()}"
            ),
            kb=done_kb,
        )

    return {"ok": True, **rec}
