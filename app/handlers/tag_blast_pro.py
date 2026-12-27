"""app/handlers/tag_blast_pro.py — ELISHA Tag Blast Pro v81 (Stealth Group Tags + DM Controls + Multi-Tag Concurrent Engine).

Upgrades in v81:
- Instant Command Auto-Delete: `/tag 5 ...` command message is immediately deleted from the group.
- Pure Clean Group Tags: ZERO status card, Stop button, or Delete button clutter in the group!
- DM Control Center: Live progress, ⏸️ Pause / ▶️ Resume, ⚡ Speed, 🛑 Stop, 🧹 Delete Sent (N),
  and 🛑 Stop All buttons are sent directly to your DM!
- Multiple Concurrent Tag Runs: Run multiple `/tag` jobs simultaneously in the same group (up to 10 active
  concurrent jobs per chat) without cancelling previous runs!
- Multiple Targets Per Command: Supports `/tag 5 @user1 @user2 message`, multiple clickable text mentions,
  multiple user IDs, OR replying to any message.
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
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Message, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError, TimedOut
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logger = logging.getLogger("elisha.tag_blast_pro")
HTML = ParseMode.HTML

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
SETTINGS_FILE = DATA_DIR / "tag_mention_settings.json"

MAX_TAG_COUNT = 10_000
DEFAULT_ADMIN_CAP = 500
MAX_TRACKED_MSG_IDS = 3_000
MAX_CONCURRENT_JOBS_PER_CHAT = 10

SPEED_PROFILES: dict[str, dict[str, Any]] = {
    "turbo": {
        "label": "⚡ TURBO",
        "concurrency": 4,
        "base_delay": 0.04,
        "min_delay": 0.02,
        "max_delay": 3.5,
    },
    "fast": {
        "label": "🚀 FAST",
        "concurrency": 2,
        "base_delay": 0.35,
        "min_delay": 0.15,
        "max_delay": 4.0,
    },
    "safe": {
        "label": "🛡️ SAFE",
        "concurrency": 1,
        "base_delay": 2.8,
        "min_delay": 2.2,
        "max_delay": 5.0,
    },
}
SPEED_CYCLE = ("turbo", "fast", "safe")

_TAG_CMD_RE = re.compile(r"^/tag(\d+)?(?:@[A-Za-z0-9_]+)?(?:\s+(.*))?$", re.IGNORECASE | re.DOTALL)


def _get_owner_ids() -> set[int]:
    try:
        from app.config.owners import get_owner_ids
        return set(int(x) for x in get_owner_ids())
    except Exception:
        return {int(os.getenv("OWNER_ID", "8949872235"))}


def _load_settings() -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "enabled": True,
        "allow_admins": True,
        "admin_max_count": DEFAULT_ADMIN_CAP,
        "owner_max_count": MAX_TAG_COUNT,
        "default_speed": "turbo",
    }
    try:
        if SETTINGS_FILE.is_file():
            raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                merged = dict(defaults)
                merged.update(raw)
                return merged
    except Exception:
        pass
    return defaults


def _save_settings(cfg: dict[str, Any]) -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, SETTINGS_FILE)
        try:
            import sync_state as _ss
            _ss.request_instant_sync("tag_settings")
        except Exception:
            pass
    except Exception as exc:
        logger.warning("Could not persist tag_mention_settings.json: %s", exc)


@dataclass
class TagJob:
    job_id: str
    chat_id: int
    thread_id: int | None
    started_by: int
    target_html: str
    target_plain: str
    body_text: str
    total_count: int
    speed_mode: str = "turbo"
    show_counter: bool = False
    reply_to_id: int | None = None
    auto_delete_sec: int = 0
    control_chat_id: int = 0
    chat_title: str = ""

    sent: int = 0
    failed: int = 0
    flood_waits: int = 0
    last_flood_sec: float = 0.0
    next_index: int = 0
    started_mono: float = field(default_factory=time.monotonic)
    current_delay: float = 0.04
    flood_until_mono: float = 0.0
    status: str = "running"  # running | paused | stopping | done | stopped | failed
    error_note: str = ""

    status_msg_id: int | None = None
    sent_msg_ids: list[int] = field(default_factory=list)
    pause_event: asyncio.Event = field(default_factory=asyncio.Event)
    stop_event: asyncio.Event = field(default_factory=asyncio.Event)
    seq_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    task: asyncio.Task | None = None

    def __post_init__(self) -> None:
        self.pause_event.set()
        prof = SPEED_PROFILES.get(self.speed_mode, SPEED_PROFILES["turbo"])
        self.current_delay = float(prof["base_delay"])
        if not self.control_chat_id:
            self.control_chat_id = int(self.started_by)

    def record_sent_id(self, mid: int) -> None:
        if len(self.sent_msg_ids) >= MAX_TRACKED_MSG_IDS:
            del self.sent_msg_ids[:250]
        self.sent_msg_ids.append(mid)


_ACTIVE_JOBS: dict[str, TagJob] = {}
_CHAT_ACTIVE_JOBS: dict[int, set[str]] = {}


def _running_jobs_for_chat(chat_id: int) -> list[TagJob]:
    jids = list(_CHAT_ACTIVE_JOBS.get(int(chat_id), set()))
    out = []
    for jid in jids:
        job = _ACTIVE_JOBS.get(jid)
        if job and job.status in ("running", "paused"):
            out.append(job)
        else:
            _CHAT_ACTIVE_JOBS.get(int(chat_id), set()).discard(jid)
    return out


def _running_jobs_global() -> list[TagJob]:
    return [j for j in _ACTIVE_JOBS.values() if j.status in ("running", "paused")]


def _utf16_to_py_index(text: str, offset: int) -> int:
    used = 0
    for idx, ch in enumerate(text):
        if used >= offset:
            return idx
        used += len(ch.encode("utf-16-le")) // 2
    return len(text)


def parse_tag_invocation(
    raw_text: str,
    *,
    reply_msg: Any = None,
    entities: list[Any] | None = None,
    default_speed: str = "turbo",
    max_allowed: int = MAX_TAG_COUNT,
) -> dict[str, Any]:
    """Parse `/tag [count] [@user1 @user2 | uids] [flags] <message>` cleanly (supports multi-target!)."""
    raw_full = str(raw_text or "")
    stripped = raw_full.strip()
    m = _TAG_CMD_RE.match(stripped)
    if not m:
        raise ValueError("Invalid /tag command syntax.")

    cmd_num_str = m.group(1)
    rest = (m.group(2) or "").strip()

    count = int(cmd_num_str) if cmd_num_str else 50
    speed_mode = default_speed if default_speed in SPEED_PROFILES else "turbo"
    show_counter = False
    reply_mode = False
    auto_delete_sec = 0

    def _pop_flag(pat: str, text: str) -> tuple[bool, str]:
        if re.search(pat, text, re.I):
            return True, re.sub(pat, " ", text, flags=re.I).strip()
        return False, text

    hit, rest = _pop_flag(r"(?:^|\s)--turbo(?=\s|$)", rest)
    if hit:
        speed_mode = "turbo"
    hit, rest = _pop_flag(r"(?:^|\s)--fast(?=\s|$)", rest)
    if hit:
        speed_mode = "fast"
    hit, rest = _pop_flag(r"(?:^|\s)--safe(?=\s|$)", rest)
    if hit:
        speed_mode = "safe"
    hit, rest = _pop_flag(r"(?:^|\s)--num(?=\s|$)", rest)
    if hit:
        show_counter = True
    hit, rest = _pop_flag(r"(?:^|\s)--reply(?=\s|$)", rest)
    if hit:
        reply_mode = True

    m_del = re.search(r"(?:^|\s)--del(?:ete)?\s+(\d+)(?=\s|$)", rest, re.I)
    if m_del:
        auto_delete_sec = max(5, min(3600, int(m_del.group(1))))
        rest = (rest[: m_del.start()] + " " + rest[m_del.end() :]).strip()

    rest = re.sub(r"[ \t]{2,}", " ", rest).strip()

    tokens = rest.split(" ", 1) if rest else []
    if tokens and re.fullmatch(r"\d{1,5}", tokens[0]):
        num_val = int(tokens[0])
        if num_val >= 1:
            count = num_val
            rest = tokens[1].strip() if len(tokens) > 1 else ""

    targets_html: list[str] = []
    targets_plain: list[str] = []
    seen_targets: set[str] = set()
    reply_to_id = None

    def _add_target(t_html: str, t_plain: str, key: str) -> None:
        if key not in seen_targets:
            seen_targets.add(key)
            targets_html.append(t_html)
            targets_plain.append(t_plain)

    # 1) Extract ALL clickable TEXT_MENTION entities (supports multiple username-less targets!)
    if entities:
        t_ents = sorted(
            (
                e for e in entities
                if str(getattr(e, "type", "") or "").lower() == "text_mention"
                and getattr(e, "user", None) is not None
            ),
            key=lambda e: int(getattr(e, "offset", 0) or 0),
        )
        for ent in t_ents:
            u = ent.user
            u_name_plain = u.full_name or u.first_name or "User"
            _add_target(
                f'<a href="tg://user?id={int(u.id)}">{html.escape(u_name_plain)}</a>',
                u_name_plain,
                f"id:{int(u.id)}",
            )
            off = int(getattr(ent, "offset", 0) or 0)
            ln = int(getattr(ent, "length", 0) or 0)
            if ln > 0:
                p_start = _utf16_to_py_index(raw_full, off)
                p_end = _utf16_to_py_index(raw_full, off + ln)
                slice_txt = raw_full[p_start:p_end].strip()
                if slice_txt and slice_txt in rest:
                    rest = rest.replace(slice_txt, " ", 1).strip()
            elif u_name_plain in rest:
                rest = rest.replace(u_name_plain, " ", 1).strip()

    # 2) Extract ALL leading `@username` or numeric `user_id` (6-15 digits) tokens (supports multi-target!)
    while rest:
        t0, *t_rem = rest.split(" ", 1)
        clean_t0 = t0.rstrip(",;")
        if clean_t0.startswith("@") and re.fullmatch(r"@[A-Za-z0-9_]{3,32}", clean_t0):
            _add_target(html.escape(clean_t0), clean_t0, f"un:{clean_t0.lower()}")
            rest = t_rem[0].strip() if t_rem else ""
            continue
        if re.fullmatch(r"\d{6,15}", clean_t0):
            uid_int = int(clean_t0)
            _add_target(f'<a href="tg://user?id={uid_int}">User</a>', f"ID:{uid_int}", f"id:{uid_int}")
            rest = t_rem[0].strip() if t_rem else ""
            continue
        break

    # 3) Fallback to replied-to message user (ignore fake forum-topic-created service header!)
    real_reply = reply_msg
    if real_reply is not None and getattr(real_reply, "forum_topic_created", None) is not None:
        real_reply = None

    if not targets_html and real_reply is not None and getattr(real_reply, "from_user", None) is not None:
        ru = real_reply.from_user
        if getattr(ru, "username", None):
            tp = f"@{ru.username}"
            _add_target(html.escape(tp), tp, f"un:{tp.lower()}")
        else:
            dname = ru.full_name or ru.first_name or "User"
            _add_target(f'<a href="tg://user?id={int(ru.id)}">{html.escape(dname)}</a>', dname, f"id:{int(ru.id)}")
        if reply_mode:
            reply_to_id = getattr(real_reply, "message_id", None)

    if reply_mode and reply_to_id is None and real_reply is not None:
        reply_to_id = getattr(real_reply, "message_id", None)

    rest = re.sub(r"[ \t]{2,}", " ", rest).strip()
    body_text = rest if rest else "👀"
    if not targets_html:
        raise ValueError("Target user missing! Mention `@username` (or multiple `@u1 @u2`) or reply to a user's message.")

    count = max(1, min(int(max_allowed), int(count)))
    return {
        "count": count,
        "target_html": " ".join(targets_html),
        "target_plain": ", ".join(targets_plain),
        "body_text": body_text[:3500],
        "speed_mode": speed_mode,
        "show_counter": show_counter,
        "reply_to_id": reply_to_id,
        "auto_delete_sec": auto_delete_sec,
    }


def _progress_bar(done: int, total: int, width: int = 12) -> str:
    ratio = min(1.0, max(0.0, (done / total) if total > 0 else 0.0))
    filled = int(round(ratio * width))
    return "█" * filled + "░" * (width - filled)


def _format_eta(rem: int, speed_mps: float) -> str:
    if rem <= 0:
        return "0s"
    if speed_mps <= 0.01:
        return "calculating..."
    sec = int(round(rem / speed_mps))
    if sec < 60:
        return f"{sec}s"
    m, s = divmod(sec, 60)
    if m < 60:
        return f"{m}m {s}s"
    h, m = divmod(m, 60)
    return f"{h}h {m}m"


def _render_job_panel(job: TagJob) -> tuple[str, InlineKeyboardMarkup]:
    elapsed = max(0.1, time.monotonic() - job.started_mono)
    mps = job.sent / elapsed
    pct = int(round((job.sent / job.total_count) * 100)) if job.total_count > 0 else 100
    rem = max(0, job.total_count - job.sent)
    prof = SPEED_PROFILES.get(job.speed_mode, SPEED_PROFILES["turbo"])

    state_badge = {
        "running": "🟢 RUNNING",
        "paused": "⏸️ PAUSED",
        "stopping": "🛑 STOPPING",
        "done": "✅ COMPLETED",
        "stopped": "🛑 STOPPED",
        "failed": "❌ STOPPED (ERROR)",
    }.get(job.status, job.status.upper())

    flood_line = ""
    if job.flood_waits > 0:
        now_m = time.monotonic()
        if job.flood_until_mono > now_m and job.status == "running":
            wait_left = max(1, int(round(job.flood_until_mono - now_m)))
            flood_line = f"\n⏳ <b>FloodWait Cooling:</b> <code>{wait_left}s</code> (Auto-Resumes)"
        else:
            flood_line = f"\n🛡️ <b>FloodWaits Handled:</b> <code>{job.flood_waits}</code>"

    note_line = f"\nℹ️ <i>{html.escape(job.error_note[:160])}</i>" if job.error_note else ""
    grp_lbl = html.escape(job.chat_title or str(job.chat_id))
    topic_lbl = f" · Topic <code>#{job.thread_id}</code>" if (job.thread_id and job.thread_id > 1) else ""
    active_cnt = len(_running_jobs_for_chat(job.chat_id))
    preview_txt = html.escape(job.body_text[:60] + ("…" if len(job.body_text) > 60 else ""))

    text = (
        f"⚡ <b>ELISHA TAG BLAST · DM CONTROL</b>  ·  {state_badge}\n"
        f"<code>[{_progress_bar(job.sent, job.total_count)}]</code> <b>{pct}%</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📍 <b>Group:</b> {grp_lbl}{topic_lbl}\n"
        f"🎯 <b>Target:</b> {job.target_html}\n"
        f"💬 <b>Text:</b> <code>{preview_txt}</code>\n"
        f"📨 <b>Sent:</b> <code>{job.sent} / {job.total_count}</code>  |  ❌ Fail: <code>{job.failed}</code>\n"
        f"🚀 <b>Mode:</b> <b>{prof['label']}</b>  |  ⚡ <code>{mps:.2f} msg/s</code>\n"
        f"⏱️ <b>Elapsed:</b> <code>{int(elapsed)}s</code>  |  ⏳ <b>ETA:</b> <code>{_format_eta(rem, mps)}</code>\n"
        f"🆔 <b>Job:</b> <code>#{job.job_id}</code>  |  🔀 <b>Active in Group:</b> <code>{active_cnt}</code>"
        f"{flood_line}{note_line}"
    )

    rows: list[list[InlineKeyboardButton]] = []
    if job.status in ("running", "paused"):
        toggle_lbl = "▶️ Resume" if job.status == "paused" else "⏸️ Pause"
        rows.append([
            InlineKeyboardButton(toggle_lbl, callback_data=f"tbp:pause:{job.job_id}"),
            InlineKeyboardButton(f"⚡ {prof['label']}", callback_data=f"tbp:speed:{job.job_id}"),
            InlineKeyboardButton("🛑 Stop", callback_data=f"tbp:stop:{job.job_id}"),
        ])
    if job.sent_msg_ids:
        rows.append([
            InlineKeyboardButton(f"🧹 Delete Sent ({len(job.sent_msg_ids)})", callback_data=f"tbp:clean:{job.job_id}"),
        ])
    if active_cnt >= 2:
        rows.append([
            InlineKeyboardButton(f"🛑 Stop All Active ({active_cnt})", callback_data=f"tbp:stopall:{job.chat_id}"),
        ])
    return text, InlineKeyboardMarkup(rows)


async def _wait_if_flood_or_paused(job: TagJob) -> bool:
    while not job.stop_event.is_set():
        if not job.pause_event.is_set():
            try:
                await asyncio.wait_for(job.stop_event.wait(), timeout=0.4)
                return False
            except asyncio.TimeoutError:
                continue
        now_m = time.monotonic()
        if job.flood_until_mono > now_m:
            sleep_for = min(1.0, job.flood_until_mono - now_m)
            try:
                await asyncio.wait_for(job.stop_event.wait(), timeout=sleep_for)
                return False
            except asyncio.TimeoutError:
                continue
        return True
    return False


async def _send_one_tag(bot: Any, job: TagJob, seq_num: int) -> bool:
    escaped_body = html.escape(job.body_text)
    if job.show_counter:
        msg_html = f"{job.target_html} {escaped_body} <code>#{seq_num}</code>"
    else:
        msg_html = f"{job.target_html} {escaped_body}"

    send_kw: dict[str, Any] = {
        "chat_id": job.chat_id,
        "text": msg_html,
        "parse_mode": HTML,
        "disable_web_page_preview": True,
    }
    if job.thread_id is not None and job.thread_id > 1:
        send_kw["message_thread_id"] = job.thread_id
    if job.reply_to_id is not None:
        send_kw["reply_to_message_id"] = job.reply_to_id

    for attempt in range(4):
        if job.stop_event.is_set():
            return False
        if not await _wait_if_flood_or_paused(job):
            return False
        try:
            sent_m: Message = await bot.send_message(**send_kw)
            job.sent += 1
            job.record_sent_id(sent_m.message_id)
            prof = SPEED_PROFILES.get(job.speed_mode, SPEED_PROFILES["turbo"])
            job.current_delay = max(float(prof["min_delay"]), job.current_delay * 0.92)
            return True
        except RetryAfter as exc:
            wait_s = max(1.0, float(getattr(exc, "retry_after", 3) or 3)) + 0.6
            job.flood_waits += 1
            job.last_flood_sec = wait_s
            job.flood_until_mono = max(job.flood_until_mono, time.monotonic() + wait_s)
            prof = SPEED_PROFILES.get(job.speed_mode, SPEED_PROFILES["turbo"])
            job.current_delay = min(float(prof["max_delay"]), max(job.current_delay * 1.45, 0.35))
            continue
        except TimedOut:
            await asyncio.sleep(0.75 * (attempt + 1))
            continue
        except Forbidden as exc:
            job.error_note = f"Bot lacks permission in chat: {exc}"
            job.status = "failed"
            job.stop_event.set()
            return False
        except BadRequest as exc:
            err_l = str(exc).lower()
            if "message to reply not found" in err_l or "replied message not found" in err_l:
                send_kw.pop("reply_to_message_id", None)
                job.reply_to_id = None
                continue
            if "message thread not found" in err_l:
                send_kw.pop("message_thread_id", None)
                job.thread_id = None
                continue
            job.failed += 1
            job.error_note = str(exc)[:140]
            return False
        except TelegramError as exc:
            if attempt >= 2:
                job.failed += 1
                job.error_note = str(exc)[:140]
                return False
            await asyncio.sleep(0.8)
    job.failed += 1
    return False


async def _bulk_delete_messages(bot: Any, chat_id: int, msg_ids: list[int]) -> int:
    if not msg_ids:
        return 0
    unique_ids = list(dict.fromkeys(int(m) for m in msg_ids if m))
    deleted = 0
    for i in range(0, len(unique_ids), 100):
        chunk = unique_ids[i : i + 100]
        try:
            if hasattr(bot, "delete_messages"):
                await bot.delete_messages(chat_id=chat_id, message_ids=chunk)
                deleted += len(chunk)
                await asyncio.sleep(0.25)
                continue
        except RetryAfter as exc:
            await asyncio.sleep(float(getattr(exc, "retry_after", 2) or 2) + 0.5)
            with contextlib.suppress(Exception):
                await bot.delete_messages(chat_id=chat_id, message_ids=chunk)
                deleted += len(chunk)
                continue
        except Exception:
            pass
        for mid in chunk:
            with contextlib.suppress(Exception):
                await bot.delete_message(chat_id=chat_id, message_id=mid)
                deleted += 1
            await asyncio.sleep(0.05)
    return deleted


async def _edit_dm_status(bot: Any, job: TagJob) -> None:
    if not job.status_msg_id or not job.control_chat_id:
        return
    txt, kb = _render_job_panel(job)
    with contextlib.suppress(Exception):
        await bot.edit_message_text(
            chat_id=job.control_chat_id,
            message_id=job.status_msg_id,
            text=txt,
            parse_mode=HTML,
            reply_markup=kb,
        )


async def _run_tag_job(bot: Any, job: TagJob) -> None:
    status_stop = asyncio.Event()

    async def _status_loop() -> None:
        last_sig = ""
        while not status_stop.is_set():
            try:
                await asyncio.wait_for(status_stop.wait(), timeout=3.5)
                break
            except asyncio.TimeoutError:
                pass
            if not job.status_msg_id:
                continue
            sig = f"{job.status}:{job.sent}:{job.failed}:{job.speed_mode}:{job.flood_waits}:{len(job.sent_msg_ids)}"
            if sig == last_sig:
                continue
            last_sig = sig
            await _edit_dm_status(bot, job)

    async def _worker(worker_idx: int) -> None:
        while not job.stop_event.is_set():
            prof = SPEED_PROFILES.get(job.speed_mode, SPEED_PROFILES["turbo"])
            if worker_idx >= int(prof["concurrency"]):
                try:
                    await asyncio.wait_for(job.stop_event.wait(), timeout=0.6)
                    return
                except asyncio.TimeoutError:
                    continue

            if not await _wait_if_flood_or_paused(job):
                return

            async with job.seq_lock:
                if job.next_index >= job.total_count:
                    return
                job.next_index += 1
                seq_num = job.next_index

            await _send_one_tag(bot, job, seq_num)

            delay = max(float(prof["min_delay"]), float(job.current_delay))
            if delay > 0:
                try:
                    await asyncio.wait_for(job.stop_event.wait(), timeout=delay)
                    return
                except asyncio.TimeoutError:
                    pass

    s_task = asyncio.create_task(_status_loop())
    max_workers = max(int(p["concurrency"]) for p in SPEED_PROFILES.values())
    workers = [asyncio.create_task(_worker(i)) for i in range(max_workers)]

    try:
        await asyncio.gather(*workers, return_exceptions=True)
        if job.status not in ("failed",):
            job.status = "stopped" if job.stop_event.is_set() and job.sent < job.total_count else "done"
    finally:
        status_stop.set()
        s_task.cancel()
        with contextlib.suppress(BaseException):
            await s_task
        _CHAT_ACTIVE_JOBS.get(job.chat_id, set()).discard(job.job_id)

        await _edit_dm_status(bot, job)

        if job.auto_delete_sec > 0 and job.sent_msg_ids:
            async def _auto_clean(delay_s: int, cid: int, ids: list[int]) -> None:
                await asyncio.sleep(delay_s)
                await _bulk_delete_messages(bot, cid, ids)

            asyncio.create_task(_auto_clean(job.auto_delete_sec, job.chat_id, list(job.sent_msg_ids)))


async def _check_permission(update: Update, context: ContextTypes.DEFAULT_TYPE) -> tuple[bool, bool, str]:
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return False, False, "Unknown user/chat."
    owners = _get_owner_ids()
    if int(user.id) in owners:
        return True, True, ""

    cfg = _load_settings()
    if not cfg.get("enabled", True):
        return False, False, "Tag Blast abhi Owner ne OFF rakha hai."
    if not cfg.get("allow_admins", True):
        return False, False, "Sirf Owner ye command use kar sakte hain."
    if chat.type == "private":
        return False, False, "DM me sirf Owner use kar sakte hain."

    try:
        member = await context.bot.get_chat_member(chat.id, user.id)
        if member.status in ("administrator", "creator"):
            return True, False, ""
    except Exception:
        pass
    return False, False, "Sirf Group Admins ya Owner `/tag` use kar sakte hain."


async def on_tag_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat or not msg.text:
        return

    allowed, is_owner, deny_reason = await _check_permission(update, context)
    if not allowed:
        if chat.type == "private":
            await msg.reply_text(f"🔒 {deny_reason}")
        raise ApplicationHandlerStop

    is_group = chat.type in ("group", "supergroup")
    raw_text = str(msg.text or "")
    reply_msg = getattr(msg, "reply_to_message", None)
    entities = list(getattr(msg, "entities", None) or [])
    thread_id = getattr(msg, "message_thread_id", None) if getattr(msg, "is_topic_message", False) else None
    chat_title = str(getattr(chat, "title", None) or getattr(chat, "full_name", None) or chat.id)

    # INSTANTLY DELETE sender's `/tag ...` command message from the group!
    if is_group:
        with contextlib.suppress(Exception):
            await msg.delete()

    cfg = _load_settings()
    max_cap = int(cfg.get("owner_max_count", MAX_TAG_COUNT)) if is_owner else int(cfg.get("admin_max_count", DEFAULT_ADMIN_CAP))
    max_cap = max(1, min(MAX_TAG_COUNT, max_cap))

    try:
        parsed = parse_tag_invocation(
            raw_text,
            reply_msg=reply_msg,
            entities=entities,
            default_speed=str(cfg.get("default_speed") or "turbo"),
            max_allowed=max_cap,
        )
    except ValueError as exc:
        help_txt = (
            f"⚠️ <b>{html.escape(str(exc))}</b>\n\n"
            "⚡ <b>ELISHA Tag Blast Pro (Stealth Mode · DM Controls · Multi-Tag)</b>\n"
            "• <code>/tag 5 @user message</code> → 5 clean tags in group, Stop/Delete in DM\n"
            "• <code>/tag 5 @user1 @user2 message</code> → multi-target tagging\n"
            "• Reply to anyone: <code>/tag 5 uth ja!</code> (your command auto-deletes!)\n"
            "• Run multiple <code>/tag</code> jobs at the same time — each gets its own DM panel!\n\n"
            "<b>Flags:</b> <code>--turbo</code> | <code>--fast</code> | <code>--safe</code> | <code>--num</code> | <code>--reply</code> | <code>--del 60</code>"
        )
        if is_group:
            with contextlib.suppress(Exception):
                await context.bot.send_message(chat_id=int(user.id), text=help_txt, parse_mode=HTML)
        else:
            await msg.reply_text(help_txt, parse_mode=HTML)
        raise ApplicationHandlerStop

    running_here = _running_jobs_for_chat(chat.id)
    if len(running_here) >= MAX_CONCURRENT_JOBS_PER_CHAT:
        with contextlib.suppress(Exception):
            await context.bot.send_message(
                chat_id=int(user.id),
                text=f"⚠️ Already <b>{len(running_here)}</b> concurrent Tag jobs running in <b>{html.escape(chat_title)}</b>. Stop one first!",
                parse_mode=HTML,
            )
        raise ApplicationHandlerStop

    jid = uuid.uuid4().hex[:10]
    dm_target = int(user.id)
    job = TagJob(
        job_id=jid,
        chat_id=int(chat.id),
        thread_id=thread_id if (thread_id and thread_id > 1) else None,
        started_by=int(user.id),
        target_html=parsed["target_html"],
        target_plain=parsed["target_plain"],
        body_text=parsed["body_text"],
        total_count=parsed["count"],
        speed_mode=parsed["speed_mode"],
        show_counter=parsed["show_counter"],
        reply_to_id=parsed["reply_to_id"],
        auto_delete_sec=parsed["auto_delete_sec"],
        control_chat_id=dm_target,
        chat_title=chat_title,
    )
    _ACTIVE_JOBS[jid] = job
    _CHAT_ACTIVE_JOBS.setdefault(int(chat.id), set()).add(jid)

    if len(_ACTIVE_JOBS) > 40:
        finished = [k for k, v in _ACTIVE_JOBS.items() if v.status in ("done", "stopped", "failed") and k != jid]
        for k in finished[:-15]:
            _ACTIVE_JOBS.pop(k, None)

    # Send Live Control Card (Pause / Speed / Stop / Delete Sent / Stop All) ONLY to DM — NEVER to the group!
    txt, kb = _render_job_panel(job)
    try:
        status_m = await context.bot.send_message(
            chat_id=dm_target,
            text=txt,
            parse_mode=HTML,
            reply_markup=kb,
            disable_web_page_preview=True,
        )
        job.status_msg_id = status_m.message_id
    except Exception as dm_exc:
        logger.debug("Tag Blast DM control to %s failed (%s); trying Owner DM fallback.", dm_target, dm_exc)
        for oid in sorted(_get_owner_ids()):
            if oid == dm_target:
                continue
            try:
                status_m = await context.bot.send_message(
                    chat_id=oid,
                    text=txt,
                    parse_mode=HTML,
                    reply_markup=kb,
                    disable_web_page_preview=True,
                )
                job.control_chat_id = oid
                job.status_msg_id = status_m.message_id
                break
            except Exception:
                continue

    job.task = asyncio.create_task(_run_tag_job(context.bot, job))
    raise ApplicationHandlerStop


async def stoptag_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat:
        return
    allowed, is_owner, deny_reason = await _check_permission(update, context)
    if not allowed:
        if chat.type == "private":
            await msg.reply_text(f"🔒 {deny_reason}")
        return

    is_group = chat.type in ("group", "supergroup")
    if is_group:
        with contextlib.suppress(Exception):
            await msg.delete()

    args = [a.lower() for a in (context.args or [])]
    if ("all" in args or not is_group) and is_owner:
        stopped = 0
        for job in _running_jobs_global():
            job.status = "stopping"
            job.stop_event.set()
            job.pause_event.set()
            stopped += 1
        out_txt = f"🛑 Stopped <b>{stopped}</b> active Tag Blast job(s) globally."
    else:
        running_here = _running_jobs_for_chat(chat.id)
        for job in running_here:
            job.status = "stopping"
            job.stop_event.set()
            job.pause_event.set()
        out_txt = (
            f"🛑 Stopped <b>{len(running_here)}</b> active Tag Blast job(s) in <b>{html.escape(str(chat.title or chat.id))}</b>."
            if running_here
            else "ℹ️ Is group me abhi koi Tag Blast running nahi hai."
        )

    if is_group:
        with contextlib.suppress(Exception):
            await context.bot.send_message(chat_id=int(user.id), text=out_txt, parse_mode=HTML)
    else:
        await msg.reply_text(out_txt, parse_mode=HTML)


async def tagstatus_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat:
        return
    allowed, is_owner, _ = await _check_permission(update, context)
    if not allowed:
        return
    is_group = chat.type in ("group", "supergroup")
    if is_group:
        with contextlib.suppress(Exception):
            await msg.delete()

    running = _running_jobs_for_chat(chat.id) if is_group else _running_jobs_global()
    if not running:
        txt = "ℹ️ Koi active Tag Blast job nahi chal raha."
        if is_group:
            with contextlib.suppress(Exception):
                await context.bot.send_message(chat_id=int(user.id), text=txt)
        else:
            await msg.reply_text(txt)
        return

    lines = [f"⚡ <b>Active Tag Blast Jobs ({len(running)}):</b>"]
    kb_rows: list[list[InlineKeyboardButton]] = []
    for j in running[:10]:
        lines.append(
            f"• <code>#{j.job_id}</code> · <b>{html.escape(j.chat_title or str(j.chat_id))}</b> "
            f"→ {j.target_html} (<code>{j.sent}/{j.total_count}</code> · {j.speed_mode.upper()})"
        )
        kb_rows.append([
            InlineKeyboardButton(f"🛑 Stop #{j.job_id}", callback_data=f"tbp:stop:{j.job_id}"),
            InlineKeyboardButton(f"🧹 Clean ({len(j.sent_msg_ids)})", callback_data=f"tbp:clean:{j.job_id}"),
        ])
    kb = InlineKeyboardMarkup(kb_rows)
    if is_group:
        with contextlib.suppress(Exception):
            await context.bot.send_message(chat_id=int(user.id), text="\n".join(lines), parse_mode=HTML, reply_markup=kb)
    else:
        await msg.reply_text("\n".join(lines), parse_mode=HTML, reply_markup=kb)


def _render_settings_panel() -> tuple[str, InlineKeyboardMarkup]:
    cfg = _load_settings()
    en = bool(cfg.get("enabled", True))
    adm = bool(cfg.get("allow_admins", True))
    spd = str(cfg.get("default_speed") or "turbo")
    adm_cap = int(cfg.get("admin_max_count", DEFAULT_ADMIN_CAP))
    prof = SPEED_PROFILES.get(spd, SPEED_PROFILES["turbo"])
    text = (
        "⚙️ <b>ELISHA TAG BLAST PRO — SETTINGS</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Feature Status:</b> {'🟢 ENABLED' if en else '🔴 DISABLED'}\n"
        f"• <b>Group Admins Allowed:</b> {'✅ YES' if adm else '🔒 OWNER ONLY'}\n"
        f"• <b>Default Speed:</b> <b>{prof['label']}</b>\n"
        f"• <b>Admin Max Cap:</b> <code>{adm_cap:,}</code> msgs  |  <b>Owner Cap:</b> <code>{MAX_TAG_COUNT:,}</code> msgs\n"
        f"• <b>Stealth Mode:</b> <code>🟢 ON (Auto-delete cmd · Controls in DM · Multi-Tag)</code>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"{'🔴 Disable' if en else '🟢 Enable'}", callback_data="tbp:cfg:enabled"),
            InlineKeyboardButton(f"Admins: {'ON' if adm else 'OFF'}", callback_data="tbp:cfg:admins"),
        ],
        [
            InlineKeyboardButton(f"Default Speed: {prof['label']}", callback_data="tbp:cfg:speed"),
            InlineKeyboardButton(f"Admin Cap: {adm_cap}", callback_data="tbp:cfg:cap"),
        ],
    ])
    return text, kb


async def tagsettings_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or int(user.id) not in _get_owner_ids():
        return
    txt, kb = _render_settings_panel()
    await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb)


async def on_tbp_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user:
        return

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    owners = _get_owner_ids()
    is_owner = int(user.id) in owners

    if act == "cfg":
        if not is_owner:
            await q.answer("Owner only.", show_alert=True)
            return
        field_k = parts[2] if len(parts) > 2 else ""
        cfg = _load_settings()
        if field_k == "enabled":
            cfg["enabled"] = not bool(cfg.get("enabled", True))
        elif field_k == "admins":
            cfg["allow_admins"] = not bool(cfg.get("allow_admins", True))
        elif field_k == "speed":
            cur = str(cfg.get("default_speed") or "turbo")
            idx = SPEED_CYCLE.index(cur) if cur in SPEED_CYCLE else 0
            cfg["default_speed"] = SPEED_CYCLE[(idx + 1) % len(SPEED_CYCLE)]
        elif field_k == "cap":
            caps = (50, 200, 500, 1000, 5000, 10000)
            cur_c = int(cfg.get("admin_max_count", DEFAULT_ADMIN_CAP))
            nxt_c = caps[(caps.index(cur_c) + 1) % len(caps)] if cur_c in caps else 500
            cfg["admin_max_count"] = nxt_c
        _save_settings(cfg)
        await q.answer("✅ Saved!")
        txt, kb = _render_settings_panel()
        with contextlib.suppress(Exception):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "stopall" and len(parts) >= 3:
        try:
            target_cid = int(parts[2])
        except ValueError:
            await q.answer("Invalid chat.", show_alert=True)
            return
        jobs = _running_jobs_for_chat(target_cid)
        stopped = 0
        for jb in jobs:
            if is_owner or int(user.id) == jb.started_by:
                jb.status = "stopping"
                jb.stop_event.set()
                jb.pause_event.set()
                stopped += 1
        await q.answer(f"🛑 Stopped {stopped} active job(s)!", show_alert=True)
        return

    jid = parts[2] if len(parts) > 2 else ""
    job = _ACTIVE_JOBS.get(jid)
    if not job:
        await q.answer("Job expired or already finished.", show_alert=True)
        return

    if not is_owner and int(user.id) != job.started_by:
        await q.answer("Only the starter or Owner can control this job.", show_alert=True)
        return

    if act == "pause":
        if job.status == "running":
            job.status = "paused"
            job.pause_event.clear()
            await q.answer("⏸️ Paused")
        elif job.status == "paused":
            job.status = "running"
            job.pause_event.set()
            await q.answer("▶️ Resumed")
        else:
            await q.answer("Job is not active.")
            return
        await _edit_dm_status(context.bot, job)
        return

    if act == "speed":
        idx = SPEED_CYCLE.index(job.speed_mode) if job.speed_mode in SPEED_CYCLE else 0
        nxt = SPEED_CYCLE[(idx + 1) % len(SPEED_CYCLE)]
        job.speed_mode = nxt
        job.current_delay = float(SPEED_PROFILES[nxt]["base_delay"])
        await q.answer(f"Switched to {SPEED_PROFILES[nxt]['label']}")
        await _edit_dm_status(context.bot, job)
        return

    if act == "stop":
        job.status = "stopping"
        job.stop_event.set()
        job.pause_event.set()
        await q.answer("🛑 Stopping...")
        await _edit_dm_status(context.bot, job)
        return

    if act == "clean":
        ids_copy = list(job.sent_msg_ids)
        job.sent_msg_ids.clear()
        await q.answer(f"🧹 Deleting {len(ids_copy)} sent tags from group in background...")

        async def _do_clean() -> None:
            deleted = await _bulk_delete_messages(context.bot, job.chat_id, ids_copy)
            job.error_note = f"Cleaned up {deleted} sent tag message(s) from group."
            await _edit_dm_status(context.bot, job)

        asyncio.create_task(_do_clean())
        return

    await q.answer()


def _pick_free_group(app, preferred: int, step: int = -1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g += step
    return g


def install(app) -> None:
    cmd_grp = _pick_free_group(app, preferred=-30, step=-1)
    cb_grp = _pick_free_group(app, preferred=48, step=1)

    app.add_handler(
        MessageHandler(
            filters.TEXT & filters.Regex(r"(?is)^/tag(\d+)?(?:@[A-Za-z0-9_]+)?(?:\s+|$)"),
            on_tag_command,
        ),
        group=cmd_grp,
    )
    app.add_handler(CommandHandler("stoptag", stoptag_command), group=cb_grp)
    app.add_handler(CommandHandler("tagstatus", tagstatus_command), group=cb_grp)
    app.add_handler(CommandHandler("tagsettings", tagsettings_command), group=cb_grp)
    app.add_handler(CallbackQueryHandler(on_tbp_callback, pattern=r"^tbp:"), group=cb_grp)
    print(f"✅ ELISHA Tag Blast Pro v81 registered (Stealth Group Tags + DM Controls + Multi-Tag, cmd={cmd_grp}, cb={cb_grp})", flush=True)
