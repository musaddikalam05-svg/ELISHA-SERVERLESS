#!/usr/bin/env python3
"""qb_quarantine_gate.py — Turbo Self-Healing Zero-Error Quarantine Gate Daemon (v2.0) for ELISHA BOT.

Usage:
  python3 qb_quarantine_gate.py status
  python3 qb_quarantine_gate.py migrate
  python3 qb_quarantine_gate.py rescue
  python3 qb_quarantine_gate.py run [--workers 4] [--batch 20] [--chunk 5] [--watch]
"""
from __future__ import annotations

import argparse
import concurrent.futures
import logging
import signal
import sqlite3
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except Exception:
    pass

from app.services.quarantine_zero_error_gate import (
    DEFAULT_DB_PATH,
    apply_verification_result,
    ensure_gate_tables,
    get_gate_stats,
    migrate_all_question_bank_to_quarantine,
    rescue_rejected_to_quarantine,
    verify_quarantine_batch,
    verify_single_quarantine_row,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [QGATE] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("qgate_worker")

_STOP_EVENT = threading.Event()
_DB_WRITE_LOCK = threading.Lock()


def _handle_sig(signum, _frame):
    logger.info("Received signal %s — stopping gracefully after active chunks...", signum)
    _STOP_EVENT.set()


def _fetch_pending_batch(db_path: Path, limit: int, exclude_ids: set[int]) -> list[dict]:
    con = sqlite3.connect(str(db_path), timeout=30.0)
    con.row_factory = sqlite3.Row
    try:
        ensure_gate_tables(con)
        rows = con.execute(
            """
            SELECT * FROM quarantine_question_bank
            WHERE status = 'quarantined'
            ORDER BY heal_attempts ASC, id ASC
            LIMIT ?
            """,
            (limit + len(exclude_ids),),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            if int(d["id"]) not in exclude_ids:
                out.append(d)
                if len(out) >= limit:
                    break
        return out
    finally:
        con.close()


def _process_chunk(db_path: Path, chunk: list[dict]) -> list[tuple[int, str, str]]:
    pairs = verify_quarantine_batch(chunk) if len(chunk) > 1 else [(chunk[0], verify_single_quarantine_row(chunk[0]))]
    outcomes: list[tuple[int, str, str]] = []
    with _DB_WRITE_LOCK:
        con = sqlite3.connect(str(db_path), timeout=45.0)
        try:
            for row, res in pairs:
                qid = int(row["id"])
                outcome = apply_verification_result(con, row, res)
                note = str(res.get("notes") or res.get("reason") or "")[:135]
                outcomes.append((qid, outcome, note))
        finally:
            con.close()
    return outcomes


def cmd_status(db_path: Path) -> None:
    st = get_gate_stats(db_path)
    done = st["quarantine_promoted"] + st["quarantine_rejected"]
    total = done + st["quarantine_pending"]
    pct = (done / total * 100.0) if total > 0 else 100.0
    filled = int(round((pct / 100.0) * 18))
    bar = "█" * filled + "░" * (18 - filled)
    print("🛡️ ELISHA ZERO-ERROR QUARANTINE GATE STATUS (v2.0 TURBO SELF-HEALING)")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f"Progress: [{bar}] {pct:.1f}% ({done:,}/{total:,})")
    print(f"• ⏳ Quarantine Pending : {st['quarantine_pending']:,}")
    print(f"• ✅ Live Verified Bank : {st['qb_live']:,} (Promoted: {st['quarantine_promoted']:,})")
    print(f"• 🗑️ Rejected / Archive : {st['quarantine_rejected']:,} (Archive total: {st['invalid_archive']:,})")
    if st["live_by_subject"]:
        print("\n📚 Live Verified question_bank by Subject:")
        for s, c in st["live_by_subject"]:
            print(f"   • {s}: {c:,}")


def cmd_run(db_path: Path, workers: int, watch: bool, batch_size: int, chunk_size: int) -> None:
    signal.signal(signal.SIGINT, _handle_sig)
    signal.signal(signal.SIGTERM, _handle_sig)

    workers = max(1, min(8, int(workers or 4)))
    chunk_size = max(1, min(6, int(chunk_size or 5)))
    batch_size = max(chunk_size, int(batch_size or (workers * chunk_size)))

    logger.info(
        "🚀 Starting Turbo Self-Healing Quarantine Gate v2.0 (workers=%d, batch=%d, chunk=%d, watch=%s)",
        workers, batch_size, chunk_size, watch,
    )
    promoted_run = 0
    healed_run = 0
    rejected_run = 0
    retry_streak = 0
    t_start = time.monotonic()

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        while not _STOP_EVENT.is_set():
            batch = _fetch_pending_batch(db_path, limit=batch_size, exclude_ids=set())
            if not batch:
                if not watch:
                    logger.info(
                        "🏁 All quarantine items processed! Promoted=%d (Auto-Edited=%d), Rejected=%d",
                        promoted_run, healed_run, rejected_run,
                    )
                    break
                time.sleep(15)
                continue

            chunks = [batch[i : i + chunk_size] for i in range(0, len(batch), chunk_size)]
            futures = [pool.submit(_process_chunk, db_path, ch) for ch in chunks]
            batch_retries = 0
            batch_total = 0

            for fut in concurrent.futures.as_completed(futures):
                if _STOP_EVENT.is_set():
                    break
                try:
                    for qid, outcome, note in fut.result():
                        batch_total += 1
                        if outcome == "healed_promoted":
                            promoted_run += 1
                            healed_run += 1
                            retry_streak = 0
                            logger.info("🔧✅ AUTO-EDITED & PROMOTED q#%d -> question_bank | %s", qid, note)
                        elif outcome == "promoted":
                            promoted_run += 1
                            retry_streak = 0
                            logger.info("✅ PROMOTED q#%d -> question_bank | %s", qid, note)
                        elif outcome == "rejected":
                            rejected_run += 1
                            retry_streak = 0
                            logger.info("🗑️ REJECTED q#%d -> invalid_archive | %s", qid, note)
                        else:
                            batch_retries += 1
                            retry_streak += 1
                            logger.warning("⏳ RETRY q#%d | %s", qid, note)
                except Exception as exc:
                    batch_retries += 1
                    retry_streak += 1
                    logger.warning("⚠️ Chunk worker exception: %s", exc)

            elapsed_min = max((time.monotonic() - t_start) / 60.0, 0.05)
            rate = (promoted_run + rejected_run) / elapsed_min
            st = get_gate_stats(db_path)
            if promoted_run > 0:
                try:
                    import sync_state as _ss_qg
                    _ss_qg.request_instant_sync(f"qgate:+{promoted_run}")
                except Exception:
                    pass
            logger.info(
                "📊 Live: Verified=%d | Pending=%d | Rejected=%d | Healed=%d | Speed=%.1f Q/min",
                st["qb_live"], st["quarantine_pending"], st["quarantine_rejected"], healed_run, rate,
            )

            if batch_total > 0 and batch_retries >= batch_total and retry_streak >= 6:
                logger.warning("⏸️ All providers briefly rate-limited — cooling down 18s...")
                for _ in range(18):
                    if _STOP_EVENT.is_set():
                        break
                    time.sleep(1)
                retry_streak = 0
            else:
                time.sleep(0.2)

    logger.info(
        "🛑 Quarantine Gate stopped cleanly (Session: Promoted=%d, Auto-Edited=%d, Rejected=%d)",
        promoted_run, healed_run, rejected_run,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="ELISHA Turbo Self-Healing Quarantine Gate v2.0")
    parser.add_argument("command", choices=["status", "migrate", "rescue", "run"], default="status", nargs="?")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--batch", type=int, default=20)
    parser.add_argument("--chunk", type=int, default=5)
    parser.add_argument("--watch", action="store_true", help="Stay alive & auto-verify new /aiquestions continuously")
    args = parser.parse_args()

    db_path = Path(args.db).resolve()
    if args.command == "status":
        cmd_status(db_path)
    elif args.command == "migrate":
        res = migrate_all_question_bank_to_quarantine(db_path)
        print(f"✅ Migration complete: moved={res['moved']:,}, skipped_dup={res['skipped_dup']:,}, live_qb={res['qb_remaining']:,}, quarantine_pending={res['quarantine_pending']:,}")
    elif args.command == "rescue":
        res = rescue_rejected_to_quarantine(db_path, include_all_rejected=True)
        print(f"🚑 Rescue complete: rescued={res['rescued']:,} -> quarantine_pending={res['quarantine_pending']:,} (rejected_remaining={res['rejected_remaining']:,})")
    elif args.command == "run":
        cmd_run(db_path, workers=args.workers, watch=args.watch, batch_size=args.batch, chunk_size=args.chunk)


if __name__ == "__main__":
    main()
