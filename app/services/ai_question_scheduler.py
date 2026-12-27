from __future__ import annotations

import asyncio
import json
import logging
import os
import tempfile
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.db.session import SessionLocal
from app.neet_chapters import NEET_CHAPTERS_BY_SUBJECT
from app.services.question_bank_service import ensure_question_bank
from app.services.library_generation_service import (
    ensure_library_generation_table,
    create_generation_job,
)
from app.services.api_key_manager import get_api_keys

logger = logging.getLogger(__name__)
_TASK: asyncio.Task | None = None
_ENQUEUE_LOCK: asyncio.Lock | None = None
_STOP = False
_LAST_FAIL_BACKOFF_UNTIL = 0.0

TZ = ZoneInfo("Asia/Kolkata")
BATCH_TARGET = 50
TICK_SECONDS = 12
OWNER_ID = 8949872235
KEY_FILE = Path("app/data/ai_question_daily_key.json")


def _get_lock() -> asyncio.Lock:
    global _ENQUEUE_LOCK
    if _ENQUEUE_LOCK is None:
        _ENQUEUE_LOCK = asyncio.Lock()
    return _ENQUEUE_LOCK


async def _settings(session):
    await session.execute(text("""
        CREATE TABLE IF NOT EXISTS ai_question_control (
            id INTEGER PRIMARY KEY CHECK(id=1),
            enabled INTEGER NOT NULL DEFAULT 0,
            daily_target INTEGER NOT NULL DEFAULT 500,
            selected_subjects_json TEXT NOT NULL DEFAULT '[]',
            selected_chapters_json TEXT NOT NULL DEFAULT '{}',
            last_run_date TEXT,
            last_enqueued_count INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """))
    try:
        cols = {r[1] for r in (await session.execute(text("PRAGMA table_info(ai_question_control)"))).all()}
        if "selected_chapters_json" not in cols:
            await session.execute(text(
                "ALTER TABLE ai_question_control ADD COLUMN selected_chapters_json TEXT NOT NULL DEFAULT '{}'"
            ))
    except Exception:
        pass
    return (await session.execute(text("""
        SELECT enabled, daily_target, selected_subjects_json, selected_chapters_json
        FROM ai_question_control WHERE id=1
    """))).first()


async def _tables(session):
    await session.execute(text("""
        CREATE TABLE IF NOT EXISTS ai_question_hourly_runs (
            run_date TEXT NOT NULL,
            slot_hour INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            key_slot INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            enqueued_at TEXT,
            completed_at TEXT,
            PRIMARY KEY(run_date, slot_hour)
        )
    """))
    await session.execute(text("""
        CREATE TABLE IF NOT EXISTS ai_question_hourly_run_jobs (
            run_date TEXT NOT NULL,
            slot_hour INTEGER NOT NULL,
            job_id INTEGER NOT NULL,
            PRIMARY KEY(run_date, slot_hour, job_id)
        )
    """))


def _daily_key(today: str):
    entries = get_api_keys("groq")
    if not entries:
        env_key = os.getenv("GROQ_API_KEY", "").strip()
        if env_key:
            entries = [(1, env_key)]
    slots = sorted({int(s) for s, k in entries if k})
    if not slots:
        return None

    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        old = json.loads(KEY_FILE.read_text(encoding="utf-8"))
    except Exception:
        old = {}

    if old.get("date") == today:
        try:
            saved = int(old["slot"])
            if saved in slots:
                return saved
        except (ValueError, TypeError, KeyError):
            pass

    try:
        previous = int(old.get("slot"))
    except (ValueError, TypeError):
        previous = None

    later = [s for s in slots if previous is not None and s > previous]
    chosen = later[0] if later else slots[0]
    fd, temp = tempfile.mkstemp(dir=str(KEY_FILE.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"date": today, "slot": chosen}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, KEY_FILE)
        try:
            os.chmod(KEY_FILE, 0o600)
        except OSError:
            pass
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return chosen


def _subjects(raw) -> list[str]:
    try:
        data = json.loads(raw or "[]")
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    return list(dict.fromkeys(
        s for s in data
        if isinstance(s, str) and s in NEET_CHAPTERS_BY_SUBJECT
    ))


async def _recent_all_failed(session) -> bool:
    """Prevent tight failure loops if Groq is temporarily down/rate-limited."""
    try:
        rows = (await session.execute(text("""
            SELECT status, accepted_count,
                   (julianday('now') - julianday(updated_at)) * 86400.0 AS age_sec
            FROM library_generation_jobs
            WHERE auto_daily = 1
            ORDER BY id DESC
            LIMIT 5
        """))).all()
        if len(rows) >= 5 and all(
            r[0] == "failed" and int(r[1] or 0) == 0 and float(r[2] or 999) < 90.0
            for r in rows
        ):
            return True
    except Exception:
        pass
    return False


def _chapters_for_subject(subject: str, raw_chapters_json) -> list[str]:
    all_ch = list(NEET_CHAPTERS_BY_SUBJECT.get(subject, ()))
    if not raw_chapters_json:
        return all_ch
    try:
        data = json.loads(raw_chapters_json) if isinstance(raw_chapters_json, str) else raw_chapters_json
    except Exception:
        return all_ch
    if not isinstance(data, dict):
        return all_ch
    custom = data.get(subject)
    if isinstance(custom, list) and custom:
        valid = set(all_ch)
        filtered = [c for c in dict.fromkeys(custom) if isinstance(c, str) and c in valid]
        if filtered:
            return filtered
    return all_ch


async def enqueue_daily_batch() -> int:
    """24x7 Per-Subject + Per-Chapter Auto-Generator."""
    global _LAST_FAIL_BACKOFF_UNTIL
    today = datetime.now(TZ).date().isoformat()
    async with _get_lock():
        async with SessionLocal() as session:
            await ensure_library_generation_table(session)
            await ensure_question_bank(session)
            await _tables(session)

            row = await _settings(session)
            if not row or not bool(row[0]):
                await session.commit()
                return 0

            daily_target = max(1, int(row[1] or 500))
            selected = _subjects(row[2])
            raw_ch_json = row[3] if len(row) > 3 else "{}"
            if not selected:
                await session.commit()
                return 0

            allowed_by_subj: dict[str, list[str]] = {
                s: _chapters_for_subject(s, raw_ch_json) for s in selected
            }
            allowed_pairs_set = {
                (s, c) for s, chs in allowed_by_subj.items() for c in chs
            }

            # Cancel stale queued auto jobs whose subject OR chapter is no longer selected
            try:
                qrows = (await session.execute(text("""
                    SELECT id, subject, chapter FROM library_generation_jobs
                    WHERE auto_daily=1 AND status='queued'
                """))).all()
                stale_ids = [
                    int(jid) for jid, subj, chap in qrows
                    if (str(subj), str(chap)) not in allowed_pairs_set
                ]
                for jid in stale_ids:
                    await session.execute(text("""
                        UPDATE library_generation_jobs
                        SET status='cancelled', updated_at=CURRENT_TIMESTAMP,
                            error='Cancelled automatically: subject/chapter deselected by owner'
                        WHERE id=:jid
                    """), {"jid": jid})
            except Exception:
                logger.exception("Failed cancelling deselected auto jobs")

            # Per-subject IST daily progress
            subj_accepted: dict[str, int] = {}
            subj_in_flight: dict[str, int] = {}
            active_today = 0
            try:
                srows = (await session.execute(text("""
                    SELECT
                        subject,
                        COALESCE(SUM(accepted_count), 0) AS accepted_today,
                        COALESCE(SUM(CASE WHEN status IN ('queued','running') THEN 1 ELSE 0 END), 0) AS active_jobs,
                        COALESCE(SUM(CASE WHEN status IN ('queued','running')
                            THEN MAX(0, target_count - accepted_count) ELSE 0 END), 0) AS in_flight
                    FROM library_generation_jobs
                    WHERE auto_daily = 1
                      AND date(created_at, '+5 hours', '+30 minutes') = date('now', '+5 hours', '+30 minutes')
                    GROUP BY subject
                """))).all()
                for s_name, acc, act, inf in srows:
                    key_s = str(s_name or "").strip()
                    if not key_s:
                        continue
                    subj_accepted[key_s] = int(acc or 0)
                    subj_in_flight[key_s] = int(inf or 0)
                    active_today += int(act or 0)
            except Exception:
                logger.exception("Failed querying per-subject daily stats")

            any_active = int((await session.execute(text("""
                SELECT COUNT(*) FROM library_generation_jobs
                WHERE auto_daily = 1 AND status IN ('queued', 'running')
            """))).scalar() or 0)

            subj_remaining: dict[str, int] = {}
            for s in selected:
                rem_s = max(0, daily_target - subj_accepted.get(s, 0) - subj_in_flight.get(s, 0))
                if rem_s > 0:
                    subj_remaining[s] = rem_s

            total_remaining = sum(subj_remaining.values())
            if total_remaining <= 0 or any_active > 0 or active_today > 0:
                await session.commit()
                return 0

            if time.monotonic() < _LAST_FAIL_BACKOFF_UNTIL:
                await session.commit()
                return 0
            if await _recent_all_failed(session):
                _LAST_FAIL_BACKOFF_UNTIL = time.monotonic() + 60.0
                logger.warning("AI 24x7 scheduler pausing 60s after 5 consecutive recent job failures.")
                await session.commit()
                return 0

            key_slot = _daily_key(today)

            active_subjects = [s for s in selected if subj_remaining.get(s, 0) > 0]
            pairs = [(s, c) for s in active_subjects for c in allowed_by_subj.get(s, ())]
            if not pairs:
                await session.commit()
                return 0

            counts_map: dict[tuple[str, str], int] = {}
            try:
                crows = (await session.execute(text("""
                    SELECT subject, chapter, COALESCE(SUM(accepted_count), 0)
                    FROM library_generation_jobs
                    WHERE auto_daily = 1
                      AND date(created_at, '+5 hours', '+30 minutes') = date('now', '+5 hours', '+30 minutes')
                    GROUP BY subject, chapter
                """))).all()
                for s_name, c_name, cnt in crows:
                    counts_map[(str(s_name), str(c_name))] = int(cnt or 0)
            except Exception:
                pass

            eligible: list[tuple[str, str]] = []
            for s, c in sorted(pairs, key=lambda sc: (counts_map.get(sc, 0), subj_accepted.get(sc[0], 0))):
                active_ch = (await session.execute(text("""
                    SELECT id FROM library_generation_jobs
                    WHERE subject=:s AND chapter=:c
                      AND status IN ('queued','running') LIMIT 1
                """), {"s": s, "c": c})).first()
                if not active_ch:
                    eligible.append((s, c))

            if not eligible:
                await session.commit()
                return 0

            batch_size = min(BATCH_TARGET, total_remaining)
            max_chapters = max(1, min(len(eligible), max(1, batch_size // 3)))
            chosen_pairs = eligible[:max_chapters]

            base, rem = divmod(batch_size, len(chosen_pairs))
            queued_total = 0
            queued_jobs = 0
            per_subj_left = dict(subj_remaining)
            for idx, (subject, chapter) in enumerate(chosen_pairs):
                s_left = per_subj_left.get(subject, 0)
                if s_left <= 0:
                    continue
                quota = min(s_left, base + (1 if idx < rem else 0))
                if quota <= 0:
                    continue
                res = await create_generation_job(
                    session,
                    subject=subject,
                    chapter=chapter,
                    target_count=quota,
                    requested_by=OWNER_ID,
                    question_style="mixed",
                    auto_daily=True,
                )
                if res.get("created"):
                    queued_total += quota
                    queued_jobs += 1
                    per_subj_left[subject] = max(0, s_left - quota)

            if queued_total > 0:
                total_accepted_all = sum(subj_accepted.values())
                await session.execute(text("""
                    UPDATE ai_question_control
                    SET last_run_date = :d,
                        last_enqueued_count = :cnt,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = 1
                """), {"d": today, "cnt": total_accepted_all + queued_total})
                logger.info(
                    "AI 24x7 batch queued: batch=%d, jobs=%d, subjects=%s, chapters=%d, slot=%s",
                    queued_total, queued_jobs, active_subjects, len(chosen_pairs), key_slot,
                )

            await session.commit()
            return queued_total


def trigger_immediate_enqueue() -> None:
    """Fire-and-forget immediate batch check (called when owner toggles ON or updates target/subjects)."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(enqueue_daily_batch(), name="ai-question-immediate-enqueue")
    except RuntimeError:
        pass


async def cancel_pending_auto_jobs():
    async with SessionLocal() as session:
        await ensure_library_generation_table(session)
        await session.execute(text("""
            UPDATE library_generation_jobs
            SET status='cancelled', updated_at=CURRENT_TIMESTAMP,
                error='Cancelled by owner: AI question auto-generation OFF'
            WHERE auto_daily=1 AND status IN ('queued','running')
        """))
        await session.commit()


async def _loop():
    global _STOP
    _STOP = False
    logger.info("AI Question Scheduler started: 24x7 Instant Rolling-Batch Mode (no time window)")
    while not _STOP:
        try:
            await enqueue_daily_batch()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("AI 24x7 scheduler tick failed")
        await asyncio.sleep(TICK_SECONDS)


def start_ai_question_scheduler():
    global _TASK
    if _TASK is not None and not _TASK.done():
        return _TASK
    _TASK = asyncio.create_task(_loop(), name="ai-question-24x7-scheduler")
    return _TASK


async def stop_ai_question_scheduler():
    global _STOP, _TASK
    _STOP = True
    if _TASK is not None:
        _TASK.cancel()
        try:
            await _TASK
        except asyncio.CancelledError:
            pass
        _TASK = None
