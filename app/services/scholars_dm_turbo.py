# -*- coding: utf-8 -*-
"""app/services/scholars_dm_turbo.py — ELISHA Scholars DM Super-Turbo Broadcast Engine (v66).

Solves every bottleneck that caused 1.0 msg/s & 0/100 deliveries on 14,684-member broadcasts:
1. Pre-Warms Telegram `file_id` ONCE upfront (eliminates 1.7 MB photo re-uploads & saves 99% Render bandwidth).
2. Smart Dead-Peer Auto-Suppression + Active-DM-First Priority Queue:
   - Reads genuinely confirmed active DM users (`forensic_dm`/`live_dm`/`miniapp`, `total_user_msgs > 0`,
     `total_broadcasts > 0`, `countdown_dm_deliveries delivered`, `dm_forensic_archive.db`, `first_started_at`)
     FIRST so real deliveries hit in the very first 2 seconds!
   - Instant 0ms Smart-Skip of known dead/blocked/never-started IDs from `countdown_dm_reports.db` (9,500+)
     + persistent `data/scholars_dm_dead_cache.json` (auto-revives whenever a user DMs/starts the bot!).
3. Fail-Fast Single-Shot Bot API + Adaptive 27 req/s Token-Bucket Pacer (28x Concurrent):
   - Zero wasted `get_chat()`, `get_chat_member()`, or `photo_raw` fallback loops on permanent dead peers!
   - Global FloodWait barrier: if Telegram returns `RetryAfter`, all 28 workers pause cleanly together
     and auto-tune speed without cascading FloodWaits.
   - Any transient `NETWORK`/`RATE_LIMITED` retry pass runs CONCURRENTLY (never sequential!).
4. Safe Telethon Extra-Force cap (prevents multi-hour hangs & Telegram PeerFlood bans).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import sqlite3
import time
from datetime import datetime
from html import escape as html_escape
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter, TelegramError, TimedOut

logger = logging.getLogger("elisha.scholars_dm_turbo")
IST = ZoneInfo("Asia/Kolkata")

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
DEAD_CACHE_PATH = DATA_DIR / "scholars_dm_dead_cache.json"
COUNTDOWN_DB_PATH = DATA_DIR / "countdown_dm_reports.db"
DM_ENGAGEMENT_DB_PATH = DATA_DIR / "dm_engagement.db"
DM_FORENSIC_DB_PATH = DATA_DIR / "dm_forensic_archive.db"

TURBO_BATCH_SIZE = 250
TURBO_CONCURRENCY = 28
TURBO_TARGET_RPS = 27.0
TURBO_WAVE_COOLDOWN = 0.25
MAX_TELETHON_FORCE_PER_RUN = 30

HARD_PERMANENT_CATS = frozenset({
    "BLOCKED",
    "DEACTIVATED",
    "BOT_ACCOUNT",
    "NEVER_STARTED",
    "CHAT_NOT_FOUND",
})


def load_dead_cache() -> dict[str, dict[str, Any]]:
    try:
        if DEAD_CACHE_PATH.is_file():
            raw = json.loads(DEAD_CACHE_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
    except Exception:
        pass
    return {}


def save_dead_cache(cache: dict[str, dict[str, Any]]) -> None:
    try:
        DEAD_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = DEAD_CACHE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, DEAD_CACHE_PATH)
        try:
            import sync_state as _ss67
            _ss67.request_instant_sync("scholars_dead_cache")
        except Exception:
            pass
    except Exception as exc:
        logger.debug("Failed saving scholars_dm_dead_cache: %s", exc)


def revive_user_in_dead_cache(user_id: int) -> bool:
    """Auto-revive a user the moment they DM or /start the bot."""
    uid_s = str(int(user_id))
    cache = load_dead_cache()
    if uid_s in cache:
        cache.pop(uid_s, None)
        save_dead_cache(cache)
        return True
    return False


def clear_dead_cache() -> int:
    cache = load_dead_cache()
    cnt = len(cache)
    try:
        if DEAD_CACHE_PATH.is_file():
            DEAD_CACHE_PATH.unlink()
    except Exception:
        pass
    return cnt


def load_known_active_and_suppressed_sets() -> tuple[set[int], dict[int, str]]:
    """Fast local SQLite/JSON scan returning:
    - `active_dm_ids`: genuinely confirmed DM users (NOT raw quiz_db imports!) -> PRIORITY TIER 1
    - `suppressed_map`: {user_id: category} of confirmed blocked/deactivated/never-started/chat-not-found users
    """
    active_ids: set[int] = set()
    suppressed: dict[int, str] = {}

    # 1. Persistent Scholars dead cache
    for k, v in load_dead_cache().items():
        try:
            uid = int(k)
            cat = str((v or {}).get("cat") or "CHAT_NOT_FOUND")
            suppressed[uid] = cat
        except (TypeError, ValueError):
            continue

    # 2. countdown_dm_reports.db -> countdown_dm_suppressed_users (knows 9,500+ dead peers!)
    if COUNTDOWN_DB_PATH.is_file():
        con = None
        try:
            con = sqlite3.connect(f"file:{COUNTDOWN_DB_PATH}?mode=ro", uri=True, timeout=3.0)
            for uid, reason in con.execute("SELECT user_id, reason FROM countdown_dm_suppressed_users").fetchall():
                try:
                    u = int(uid)
                except (TypeError, ValueError):
                    continue
                rl = str(reason or "").lower()
                if "block" in rl:
                    cat = "BLOCKED"
                elif "deactiv" in rl or "delet" in rl:
                    cat = "DEACTIVATED"
                elif "initiat" in rl or "never" in rl:
                    cat = "NEVER_STARTED"
                else:
                    cat = "CHAT_NOT_FOUND"
                suppressed.setdefault(u, cat)
            for (uid,) in con.execute("SELECT DISTINCT user_id FROM countdown_dm_deliveries WHERE status='delivered'").fetchall():
                try:
                    active_ids.add(int(uid))
                except (TypeError, ValueError):
                    pass
        except Exception:
            pass
        finally:
            if con is not None:
                con.close()

    # 3. dm_engagement.db -> ONLY genuinely confirmed DM contacts (ignore unprobed quiz_db imports!)
    if DM_ENGAGEMENT_DB_PATH.is_file():
        con = None
        try:
            con = sqlite3.connect(f"file:{DM_ENGAGEMENT_DB_PATH}?mode=ro", uri=True, timeout=3.0)
            for uid, status, src, umsgs, bcs in con.execute(
                "SELECT user_id, status, source, COALESCE(total_user_msgs,0), COALESCE(total_broadcasts,0) FROM dm_contacts"
            ).fetchall():
                try:
                    u = int(uid)
                except (TypeError, ValueError):
                    continue
                st = str(status or "").lower()
                src_l = str(src or "").lower()
                if st in ("blocked", "deactivated", "never_started"):
                    suppressed.setdefault(u, st.upper())
                elif st == "active" and (src_l in ("live_dm", "forensic_dm", "miniapp", "start") or int(umsgs) > 0 or int(bcs) > 0):
                    active_ids.add(u)
                    if u in suppressed and suppressed[u] not in ("BLOCKED", "DEACTIVATED"):
                        suppressed.pop(u, None)
        except Exception:
            pass
        finally:
            if con is not None:
                con.close()

    # 4. dm_forensic_archive.db -> dm_users (users who genuinely interacted with bot in DM!)
    if DM_FORENSIC_DB_PATH.is_file():
        con = None
        try:
            con = sqlite3.connect(f"file:{DM_FORENSIC_DB_PATH}?mode=ro", uri=True, timeout=3.0)
            for (uid,) in con.execute("SELECT user_id FROM dm_users WHERE COALESCE(in_count, 0) > 0").fetchall():
                try:
                    u = int(uid)
                    active_ids.add(u)
                    if u in suppressed and suppressed[u] not in ("BLOCKED", "DEACTIVATED"):
                        suppressed.pop(u, None)
                except (TypeError, ValueError):
                    pass
        except Exception:
            pass
        finally:
            if con is not None:
                con.close()

    return active_ids, suppressed


def get_turbo_audience_summary(recipients: list[dict[str, Any]]) -> dict[str, int]:
    active_ids, suppressed = load_known_active_and_suppressed_sets()
    total = len(recipients)
    confirmed_active = 0
    smart_skip = 0
    unprobed = 0
    for r in recipients:
        uid = int(r["id"])
        has_start = bool(r.get("first_started_at") or r.get("last_started_at"))
        is_confirmed = (uid in active_ids) or has_start
        if uid in suppressed:
            if (not is_confirmed) or (suppressed[uid] in ("BLOCKED", "DEACTIVATED")):
                smart_skip += 1
                continue
        if is_confirmed:
            confirmed_active += 1
        else:
            unprobed += 1
    return {
        "total": total,
        "confirmed_active": confirmed_active,
        "unprobed": unprobed,
        "live_targets": confirmed_active + unprobed,
        "smart_skip": smart_skip,
        "dead_cache_size": len(load_dead_cache()),
    }


def partition_and_prioritize_recipients(
    recipients: list[dict[str, Any]],
    *,
    smart_skip_dead: bool = True,
) -> tuple[list[dict[str, Any]], list[tuple[dict[str, Any], str]], int]:
    """Split recipients into:
    - `live_queue`: Tier-1 Confirmed Active DM users FIRST, followed by Tier-2 Unprobed users
    - `skipped_list`: [(recipient, reason_cat), ...] skipped in 0ms
    - `tier1_count`: number of confirmed active DM users at the very front of the queue!
    """
    active_ids, suppressed = load_known_active_and_suppressed_sets()
    tier1: list[dict[str, Any]] = []
    tier2: list[dict[str, Any]] = []
    skipped: list[tuple[dict[str, Any], str]] = []

    for rec in recipients:
        uid = int(rec["id"])
        has_start = bool(rec.get("first_started_at") or rec.get("last_started_at"))
        is_confirmed = (uid in active_ids) or has_start

        if smart_skip_dead and uid in suppressed:
            cat = suppressed[uid]
            if (not is_confirmed) or (cat in ("BLOCKED", "DEACTIVATED")):
                skipped.append((rec, cat))
                continue

        if is_confirmed:
            tier1.append(rec)
        else:
            tier2.append(rec)

    return tier1 + tier2, skipped, len(tier1)


class AdaptiveTokenBucket:
    """Lightweight async token-bucket pacer with global FloodWait barrier."""

    def __init__(self, target_rps: float = TURBO_TARGET_RPS) -> None:
        self.base_rps = max(5.0, float(target_rps))
        self.cur_rps = self.base_rps
        self._lock = asyncio.Lock()
        self._next_slot = 0.0
        self._pause_until = 0.0
        self._flood_hits = 0

    async def acquire(self) -> None:
        while True:
            async with self._lock:
                now = time.monotonic()
                if now < self._pause_until:
                    wait_pause = self._pause_until - now
                    wait_slot = 0.0
                else:
                    wait_pause = 0.0
                    interval = 1.0 / self.cur_rps
                    if now >= self._next_slot:
                        self._next_slot = now + interval
                        return
                    wait_slot = self._next_slot - now
                    self._next_slot += interval
                    if self.cur_rps < self.base_rps:
                        self.cur_rps = min(self.base_rps, self.cur_rps + 0.04)
            if wait_pause > 0:
                await asyncio.sleep(wait_pause)
                continue
            if wait_slot > 0:
                await asyncio.sleep(wait_slot)
            return

    async def notify_flood_wait(self, retry_after: float) -> None:
        wait_s = max(1.0, min(float(retry_after) + 0.5, 35.0))
        async with self._lock:
            now = time.monotonic()
            self._flood_hits += 1
            self._pause_until = max(self._pause_until, now + wait_s)
            self._next_slot = max(self._next_slot, self._pause_until)
            self.cur_rps = max(12.0, self.cur_rps * 0.85)


async def prewarm_photo_file_id(
    bot: Any,
    photo_bytes: bytes | None,
    owner_ids: list[int] | set[int],
) -> str | None:
    """Upload photo ONCE silently to Owner DM to grab reusable Telegram `file_id` (60 bytes vs 1.7 MB!)."""
    if photo_bytes is None:
        return None

    try:
        from app.handlers import scholars_studio as _ss
        cfg = _ss.load_studio_config()
        if cfg.get("media_mode") == "custom_photo":
            fid = str(cfg.get("custom_photo_file_id") or "").strip()
            if fid:
                return fid
    except Exception:
        pass

    for oid in list(owner_ids)[:2]:
        try:
            m = await bot.send_photo(
                chat_id=int(oid),
                photo=photo_bytes,
                caption="⚡ Warming broadcast media cache...",
                disable_notification=True,
            )
            fid = m.photo[-1].file_id if getattr(m, "photo", None) else None
            with contextlib.suppress(Exception):
                await bot.delete_message(chat_id=int(oid), message_id=m.message_id)
            if fid:
                return fid
        except Exception:
            continue
    return None


async def turbo_send_single(
    bot: Any,
    user_id: int,
    *,
    caption: str,
    parse_mode: str | None,
    reply_markup: Any,
    photo_ref: dict[str, Any],
    photo_bytes: bytes | None,
    pacer: AdaptiveTokenBucket,
    clean_error_fn: Any,
) -> tuple[bool, str, str, str, int, int]:
    """Fail-fast single-shot Bot API sender (1 API call per user, zero wasted get_chat/photo re-upload loops)."""
    t0 = time.monotonic()
    attempts = 0
    last_cat = "OTHER_ERROR"
    last_reason = "Unknown error"
    pm = parse_mode

    for try_idx in range(2):
        await pacer.acquire()
        attempts += 1
        try:
            media = photo_ref.get("file_id") or photo_bytes
            if media is not None:
                sent_msg = await bot.send_photo(
                    chat_id=user_id,
                    photo=media,
                    caption=caption,
                    reply_markup=reply_markup,
                    parse_mode=pm,
                )
                if not photo_ref.get("file_id") and getattr(sent_msg, "photo", None):
                    photo_ref["file_id"] = sent_msg.photo[-1].file_id
            else:
                await bot.send_message(
                    chat_id=user_id,
                    text=caption,
                    reply_markup=reply_markup,
                    parse_mode=pm,
                )
            lat = int((time.monotonic() - t0) * 1000)
            st = "SENT" if attempts == 1 else "RECOVERED"
            ch = "Bot Turbo" if attempts == 1 else "Bot Retry"
            return True, st, ch, "Accepted by Telegram", attempts, lat

        except RetryAfter as ra:
            wait_s = float(getattr(ra, "retry_after", 2) or 2)
            await pacer.notify_flood_wait(wait_s)
            last_cat, last_reason = "RATE_LIMITED", f"FloodWait {int(wait_s)}s"
            continue

        except (TimedOut, NetworkError) as exc:
            last_cat, last_reason, _ = clean_error_fn(exc)
            if try_idx == 0:
                await asyncio.sleep(0.4)
                continue
            return False, last_cat, "Bot Turbo", last_reason, attempts, int((time.monotonic() - t0) * 1000)

        except BadRequest as exc:
            msg_low = str(exc).lower()
            if pm and ("can't parse entities" in msg_low or "unsupported start tag" in msg_low):
                pm = None
                continue
            last_cat, last_reason, _ = clean_error_fn(exc)
            return False, last_cat, "Bot Turbo", last_reason, attempts, int((time.monotonic() - t0) * 1000)

        except (Forbidden, TelegramError, Exception) as exc:
            last_cat, last_reason, _ = clean_error_fn(exc)
            return False, last_cat, "Bot Turbo", last_reason, attempts, int((time.monotonic() - t0) * 1000)

    return False, last_cat, "Bot Turbo", last_reason, attempts, int((time.monotonic() - t0) * 1000)


def format_turbo_progress(
    *,
    total: int,
    processed: int,
    sent: int,
    recovered: int,
    blocked: int,
    failed: int,
    skipped: int,
    wave_idx: int,
    total_waves: int,
    stage_note: str,
    elapsed: float,
    progress_bar_fn: Any,
    done: bool = False,
) -> str:
    rem = max(0, total - processed)
    pct = (processed / total * 100.0) if total else 0.0
    live_done = max(0, processed - skipped)
    live_spd = (live_done / elapsed) if elapsed > 0.35 else 0.0
    eta_s = (rem / live_spd) if (live_spd > 0.5 and rem > 0) else 0.0
    eta_txt = f"  |  ⏳ ETA ~{int(eta_s)}s" if eta_s > 0 and not done else ""
    other_fail = max(0, failed - blocked)
    title = "✅ <b>Scholars DM Turbo Completed</b>" if done else "⚡ <b>Scholars DM TURBO in Progress</b>"
    return (
        f"{title}\n"
        f"<code>[{progress_bar_fn(processed, total)}] {pct:.0f}%</code>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👥 <b>Total:</b> {total}  <i>(⏭️ Smart-Skipped: {skipped})</i>\n"
        f"✅ <b>Delivered:</b> {sent}  <i>(⚡ Retried: {recovered})</i>\n"
        f"🚫 <b>Blocked:</b> {blocked}  |  ❌ <b>Other Fail:</b> {other_fail}\n"
        f"⏳ <b>Remaining:</b> {rem}{eta_txt}\n"
        f"📊 <b>Processed:</b> {processed}/{total}  (Wave {wave_idx}/{total_waves})\n"
        f"🚀 <b>Live Speed:</b> {live_spd:.1f} msg/s  |  ⏱️ {elapsed:.1f}s\n"
        f"<blockquote>{html_escape(stage_note)}</blockquote>"
    )


async def run_turbo_broadcast(
    sp_mod: Any,
    message: Any,
    context: Any,
    recipients: list[dict[str, Any]],
    *,
    use_telethon_force: bool = True,
    batch_label: str = "",
    advance_cursor_to: int | None = None,
    total_registry_count: int | None = None,
    active_only: bool = False,
) -> None:
    if sp_mod._ACTIVE_BROADCAST_LOCK.locked():
        await message.reply_text("⚠️ A Scholars DM broadcast is already running — please wait for it to finish or stop it first.")
        return

    async with sp_mod._ACTIVE_BROADCAST_LOCK:
        sp_mod._STOP_REQUESTED = False
        t_start = time.monotonic()
        total = len(recipients)
        state = sp_mod._load_batch_state()
        camp_num = int(state.get("last_campaign_id") or 0) + 1
        state["last_campaign_id"] = camp_num
        sp_mod._save_batch_state(state)
        campaign_id = f"SK-{datetime.now(IST).strftime('%y%m%d')}-{camp_num:03d}"

        live_queue, skipped_items, tier1_cnt = await asyncio.to_thread(
            partition_and_prioritize_recipients, recipients, smart_skip_dead=True
        )
        if active_only and tier1_cnt > 0:
            # Instant Active-DM-Only Fast Mode: send ONLY to confirmed active DM users (~12-18s!)
            skipped_unprobed = [(r, "UNPROBED_SKIPPED") for r in live_queue[tier1_cnt:]]
            skipped_items = skipped_items + skipped_unprobed
            live_queue = live_queue[:tier1_cnt]
        skipped_count = len(skipped_items)
        total_waves = max(1, (len(live_queue) + TURBO_BATCH_SIZE - 1) // TURBO_BATCH_SIZE)

        photo_bytes = sp_mod.IMAGE_PATH.read_bytes() if sp_mod.IMAGE_PATH.exists() else None
        photo_ref: dict[str, Any] = {"file_id": None}
        if photo_bytes is not None:
            warmed_fid = await prewarm_photo_file_id(context.bot, photo_bytes, sp_mod.OWNER_IDS)
            if warmed_fid:
                photo_ref["file_id"] = warmed_fid

        caption = str(sp_mod.PROMO_CAPTION or "")
        parse_mode = sp_mod._promo_parse_mode(caption)
        reply_markup = sp_mod.PROMO_KEYBOARD

        profile_cache = sp_mod._load_profile_cache()
        results_by_id: dict[int, dict[str, Any]] = {}
        processed = 0
        sent_count = 0
        recovered_count = 0
        blocked_count = 0
        failed_count = 0

        now_init = datetime.now(IST).strftime("%I:%M:%S %p")
        for rec, skip_cat in skipped_items:
            uid = int(rec["id"])
            if skip_cat in ("BLOCKED", "DEACTIVATED", "BOT_ACCOUNT"):
                blocked_count += 1
            failed_count += 1
            processed += 1
            results_by_id[uid] = {
                "id": uid,
                "name": sp_mod._display_name(rec),
                "username": rec.get("username"),
                "phone": "Private",
                "is_premium": False,
                "last_seen": "",
                "language_code": "",
                "first_started_at": rec.get("first_started_at", ""),
                "status": "FAILED",
                "category": skip_cat,
                "channel": "Smart-Skip",
                "attempts": 0,
                "latency_ms": 0,
                "time_ist": now_init,
                "reason": f"Smart-Skipped cached {skip_cat}",
                "wave": 0,
            }

        stop_kb = InlineKeyboardMarkup([[InlineKeyboardButton("🛑 Stop Broadcast", callback_data="scholars_dm:stop")]])
        init_note = (
            f"🔥 Turbo v66 | Active DM First: {tier1_cnt} | Live Queue: {len(live_queue)} | "
            f"Media: {'Cached file_id ⚡' if photo_ref.get('file_id') else ('Raw' if photo_bytes else 'Text')}"
        )
        progress_msg = await message.reply_text(
            format_turbo_progress(
                total=total,
                processed=processed,
                sent=sent_count,
                recovered=recovered_count,
                blocked=blocked_count,
                failed=failed_count,
                skipped=skipped_count,
                wave_idx=1,
                total_waves=total_waves,
                stage_note=init_note,
                elapsed=0.0,
                progress_bar_fn=sp_mod._progress_bar,
            ),
            reply_markup=stop_kb,
            parse_mode="HTML",
        )

        last_edit_ts = time.monotonic()

        async def _maybe_update_progress(wave_idx: int, note: str, *, force: bool = False) -> None:
            nonlocal last_edit_ts
            now = time.monotonic()
            if not force and (now - last_edit_ts) < 2.5:
                return
            last_edit_ts = now
            with contextlib.suppress(Exception):
                await progress_msg.edit_text(
                    format_turbo_progress(
                        total=total,
                        processed=processed,
                        sent=sent_count,
                        recovered=recovered_count,
                        blocked=blocked_count,
                        failed=failed_count,
                        skipped=skipped_count,
                        wave_idx=wave_idx,
                        total_waves=total_waves,
                        stage_note=note,
                        elapsed=now - t_start,
                        progress_bar_fn=sp_mod._progress_bar,
                    ),
                    reply_markup=stop_kb,
                    parse_mode="HTML",
                )

        dead_cache = await asyncio.to_thread(load_dead_cache)
        dead_cache_dirty = False
        pacer = AdaptiveTokenBucket(target_rps=TURBO_TARGET_RPS)
        sem = asyncio.Semaphore(TURBO_CONCURRENCY)
        transient_retries: list[dict[str, Any]] = []

        for w_idx in range(total_waves):
            if sp_mod._STOP_REQUESTED:
                break
            wave_num = w_idx + 1
            wave_slice = live_queue[w_idx * TURBO_BATCH_SIZE : (w_idx + 1) * TURBO_BATCH_SIZE]
            if not wave_slice:
                continue

            await _maybe_update_progress(
                wave_num,
                f"🚀 Turbo Wave {wave_num}/{total_waves} ({len(wave_slice)} targets @ ~{pacer.cur_rps:.0f} msg/s)...",
                force=(wave_num == 1),
            )

            async def _worker(rec: dict[str, Any], wave_n: int) -> None:
                nonlocal processed, sent_count, recovered_count, blocked_count, failed_count, dead_cache_dirty
                if sp_mod._STOP_REQUESTED:
                    return
                uid = int(rec["id"])
                async with sem:
                    if sp_mod._STOP_REQUESTED:
                        return
                    ok, st_code, ch, rsn, tries, lat_ms = await turbo_send_single(
                        context.bot,
                        uid,
                        caption=caption,
                        parse_mode=parse_mode,
                        reply_markup=reply_markup,
                        photo_ref=photo_ref,
                        photo_bytes=photo_bytes,
                        pacer=pacer,
                        clean_error_fn=sp_mod._clean_error_text,
                    )

                pinfo = profile_cache.get(str(uid), {})
                merged_name = " ".join(filter(None, [
                    pinfo.get("first_name") or rec.get("first_name"),
                    pinfo.get("last_name") or rec.get("last_name"),
                ])).strip() or sp_mod._display_name(rec)
                merged_uname = pinfo.get("username") or rec.get("username")
                phone_fmt = sp_mod._format_phone(pinfo.get("phone") or rec.get("phone") or rec.get("phone_number"))
                now_str = datetime.now(IST).strftime("%I:%M:%S %p")

                if ok:
                    sent_count += 1
                    if st_code == "RECOVERED":
                        recovered_count += 1
                    row_status, row_cat = st_code, "OK"
                    if str(uid) in dead_cache:
                        dead_cache.pop(str(uid), None)
                        dead_cache_dirty = True
                else:
                    failed_count += 1
                    row_status, row_cat = "FAILED", st_code
                    if st_code in ("BLOCKED", "DEACTIVATED", "BOT_ACCOUNT"):
                        blocked_count += 1
                    if st_code in HARD_PERMANENT_CATS:
                        dead_cache[str(uid)] = {"cat": st_code, "ts": int(time.time())}
                        dead_cache_dirty = True
                    elif st_code in ("RATE_LIMITED", "NETWORK"):
                        transient_retries.append(rec)

                results_by_id[uid] = {
                    "id": uid,
                    "name": merged_name,
                    "username": merged_uname,
                    "phone": phone_fmt,
                    "is_premium": bool(pinfo.get("is_premium", False)),
                    "last_seen": pinfo.get("last_seen", ""),
                    "language_code": pinfo.get("language_code", ""),
                    "first_started_at": rec.get("first_started_at", ""),
                    "status": row_status,
                    "category": row_cat,
                    "channel": ch,
                    "attempts": tries,
                    "latency_ms": lat_ms,
                    "time_ist": now_str,
                    "reason": rsn,
                    "wave": wave_n,
                }
                processed += 1
                extra_err = f" · Last: {rsn[:42]}" if (not ok and sent_count == 0) else ""
                await _maybe_update_progress(
                    wave_n,
                    f"🚀 Wave {wave_n}/{total_waves} active ({processed}/{total} · ~{pacer.cur_rps:.0f} req/s){extra_err}",
                )

            await asyncio.gather(*(_worker(r, wave_num) for r in wave_slice))

            if dead_cache_dirty and (wave_num % 4 == 0 or wave_num == total_waves):
                await asyncio.to_thread(save_dead_cache, dict(dead_cache))
                dead_cache_dirty = False

            if wave_num < total_waves and not sp_mod._STOP_REQUESTED:
                await asyncio.sleep(TURBO_WAVE_COOLDOWN)

        if transient_retries and not sp_mod._STOP_REQUESTED:
            await _maybe_update_progress(
                total_waves,
                f"⚡ Concurrent Retry Pass on {len(transient_retries)} transient network/rate failures...",
                force=True,
            )
            await asyncio.sleep(1.0)

            async def _retry_one(rec: dict[str, Any]) -> None:
                nonlocal sent_count, recovered_count, failed_count
                if sp_mod._STOP_REQUESTED:
                    return
                uid = int(rec["id"])
                async with sem:
                    ok, _, _, rsn, tries2, lat2 = await turbo_send_single(
                        context.bot,
                        uid,
                        caption=caption,
                        parse_mode=parse_mode,
                        reply_markup=reply_markup,
                        photo_ref=photo_ref,
                        photo_bytes=photo_bytes,
                        pacer=pacer,
                        clean_error_fn=sp_mod._clean_error_text,
                    )
                row = results_by_id.get(uid)
                if row:
                    row["attempts"] = int(row.get("attempts") or 1) + tries2
                    if ok:
                        sent_count += 1
                        recovered_count += 1
                        failed_count = max(0, failed_count - 1)
                        row["status"] = "RECOVERED"
                        row["category"] = "OK"
                        row["channel"] = "Turbo Retry"
                        row["reason"] = "Delivered on Turbo Retry Pass"
                        row["time_ist"] = datetime.now(IST).strftime("%I:%M:%S %p")
                        row["latency_ms"] = lat2

            await asyncio.gather(*(_retry_one(r) for r in transient_retries[:300]))

        telethon_live = sp_mod._get_live_telethon_client() is not None
        if use_telethon_force and telethon_live and not sp_mod._STOP_REQUESTED:
            tf_targets = [
                r for r in live_queue
                if int(r["id"]) in results_by_id
                and results_by_id[int(r["id"])]["status"] == "FAILED"
                and results_by_id[int(r["id"])]["category"] in ("CHAT_NOT_FOUND", "NEVER_STARTED")
            ][:MAX_TELETHON_FORCE_PER_RUN]
            if tf_targets:
                await _maybe_update_progress(
                    total_waves,
                    f"⚡ Safe Telethon Extra-Force on top {len(tf_targets)} targets...",
                    force=True,
                )
                for rec in tf_targets:
                    if sp_mod._STOP_REQUESTED:
                        break
                    uid = int(rec["id"])
                    t_f0 = time.monotonic()
                    ok, cat_t, detail_t = await sp_mod._telethon_force_deliver(rec, profile_cache, group_ids=[])
                    row = results_by_id[uid]
                    row["attempts"] = int(row.get("attempts") or 1) + 1
                    if ok:
                        sent_count += 1
                        recovered_count += 1
                        failed_count = max(0, failed_count - 1)
                        row["status"] = "RECOVERED"
                        row["category"] = "OK"
                        row["channel"] = "Telethon Force"
                        row["reason"] = detail_t
                        row["latency_ms"] = int((time.monotonic() - t_f0) * 1000)
                        dead_cache.pop(str(uid), None)
                        dead_cache_dirty = True
                    await asyncio.sleep(1.2)

        if dead_cache_dirty:
            await asyncio.to_thread(save_dead_cache, dict(dead_cache))

        # Auto-sync every successfully delivered user directly into /dmsent (dm_engagement.db) as Active DM!
        try:
            delivered_recs = [
                r for r in live_queue
                if int(r["id"]) in results_by_id and results_by_id[int(r["id"])]["status"] in ("SENT", "RECOVERED")
            ]
            if delivered_recs:
                from app.services import dm_pool_sync_v67 as _dps67
                await asyncio.to_thread(
                    _dps67.batch_mark_delivered_in_dm_pool,
                    delivered_recs,
                    owner_ids=set(int(x) for x in sp_mod.OWNER_IDS),
                )
        except Exception:
            pass

        if advance_cursor_to is not None and not sp_mod._STOP_REQUESTED:
            st_cur = sp_mod._load_batch_state()
            st_cur["cursor"] = advance_cursor_to
            sp_mod._save_batch_state(st_cur)

        ordered_results = [results_by_id[int(r["id"])] for r in recipients if int(r["id"]) in results_by_id]
        elapsed_total = time.monotonic() - t_start

        sp_mod.REPORT_DIR.mkdir(parents=True, exist_ok=True)
        pdf_name = f"Scholars_DM_Analytics_{campaign_id}_{datetime.now(IST).strftime('%H%M%S')}.pdf"
        pdf_path = sp_mod.REPORT_DIR / pdf_name
        await asyncio.to_thread(
            sp_mod._build_pdf_report,
            pdf_path,
            ordered_results,
            len(ordered_results),
            sent_count,
            failed_count,
            meta={
                "campaign_label": campaign_id,
                "batch_label": batch_label or f"1-{len(ordered_results)} (Turbo {TURBO_BATCH_SIZE}/wave)",
                "elapsed_sec": elapsed_total,
                "force_mode": "ELISHA Turbo v66 (28x Concurrent + Smart-Skip)",
            },
        )

        next_kb_rows = []
        if advance_cursor_to is not None and total_registry_count and advance_cursor_to < total_registry_count:
            next_end = min(total_registry_count, advance_cursor_to + TURBO_BATCH_SIZE)
            next_kb_rows.append([
                InlineKeyboardButton(
                    f"➡️ Send Next {TURBO_BATCH_SIZE} ({advance_cursor_to + 1}–{next_end})",
                    callback_data="scholars_dm:run_batch",
                )
            ])
        final_markup = InlineKeyboardMarkup(next_kb_rows) if next_kb_rows else None

        done_note = (
            "Broadcast stopped by Owner — partial PDF report attached below."
            if sp_mod._STOP_REQUESTED
            else f"Complete in {elapsed_total:.1f}s! Dead peers auto-cached for instant future runs."
        )
        with contextlib.suppress(Exception):
            await progress_msg.edit_text(
                format_turbo_progress(
                    total=total,
                    processed=len(ordered_results),
                    sent=sent_count,
                    recovered=recovered_count,
                    blocked=blocked_count,
                    failed=failed_count,
                    skipped=skipped_count,
                    wave_idx=total_waves,
                    total_waves=total_waves,
                    stage_note=done_note,
                    elapsed=elapsed_total,
                    progress_bar_fn=sp_mod._progress_bar,
                    done=True,
                ),
                reply_markup=final_markup,
                parse_mode="HTML",
            )

        try:
            rate = (sent_count / max(1, len(live_queue)) * 100.0) if live_queue else 0.0
            with pdf_path.open("rb") as fh:
                await message.reply_document(
                    document=fh,
                    filename=pdf_name,
                    caption=(
                        f"📊 <b>SCHOLARS DM TURBO REPORT (v66)</b>\n"
                        f"━━━━━━━━━━━━━━━━━━\n"
                        f"• <b>Campaign:</b> <code>{campaign_id}</code>\n"
                        f"• <b>Delivered:</b> <b>{sent_count}</b> / {len(live_queue)} live ({rate:.1f}%)\n"
                        f"• <b>⏭️ Smart-Skipped Dead:</b> <code>{skipped_count}</code>\n"
                        f"• <b>🚫 Blocked:</b> {blocked_count}  |  <b>❌ Other:</b> {max(0, failed_count - blocked_count)}\n"
                        f"• <b>⚡ Runtime:</b> <b>{elapsed_total:.1f}s</b>"
                    ),
                    parse_mode="HTML",
                )
        except Exception as exc:
            await message.reply_text(f"⚠️ Broadcast finished in {elapsed_total:.1f}s, PDF upload failed: {type(exc).__name__}: {exc}")
