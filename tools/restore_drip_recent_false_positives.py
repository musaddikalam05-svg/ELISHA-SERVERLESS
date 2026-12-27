#!/usr/bin/env python3
"""Restore selected Drip false-positive rows without making them deliverable.

The archived row is restored to question_bank, but its review-cache verdict is
set to needs_owner_review. Archive history is deliberately retained.
"""
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "quiz_bot.db"
QUESTION_IDS = (35955, 36003, 36014, 36020)


def main():
    if not DB.exists():
        raise SystemExit(f"Database not found: {DB}")

    backup = DB.with_name(
        f"{DB.stem}.before_drip_review_restore_{datetime.now():%Y%m%d_%H%M%S}{DB.suffix}"
    )
    shutil.copy2(DB, backup)
    print(f"Database backup: {backup.name}")

    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        qcols = {r["name"] for r in cur.execute('PRAGMA table_info("question_bank")')}
        for qid in QUESTION_IDS:
            existing = cur.execute(
                "SELECT id FROM question_bank WHERE id = ?", (qid,)
            ).fetchone()

            restored = False
            if not existing:
                archived = cur.execute(
                    """SELECT row_json FROM drip_invalid_question_archive
                       WHERE question_id = ?
                       ORDER BY archive_id DESC LIMIT 1""",
                    (qid,),
                ).fetchone()
                if not archived:
                    print(f"{qid}: no question-bank row or archive record; skipped")
                    continue

                row = json.loads(archived["row_json"])
                values = {k: v for k, v in row.items() if k in qcols}
                if "id" not in values:
                    print(f"{qid}: archive record has no id; skipped")
                    continue

                columns = list(values)
                quoted = ", ".join(f'"{c}"' for c in columns)
                placeholders = ", ".join("?" for _ in columns)
                cur.execute(
                    f'INSERT OR IGNORE INTO question_bank ({quoted}) VALUES ({placeholders})',
                    [values[c] for c in columns],
                )
                restored = cur.execute(
                    "SELECT id FROM question_bank WHERE id = ?", (qid,)
                ).fetchone() is not None

            if not (existing or restored):
                print(f"{qid}: restore failed; skipped")
                continue

            # A restored/flagged question must not be delivered until a human
            # has reviewed and explicitly cleared it.
            cur.execute(
                """INSERT OR REPLACE INTO drip_ai_question_reviews
                   (question_id, verdict, reason, review_json)
                   VALUES (?, 'needs_owner_review',
                           'Restored from archive for manual owner review; not eligible for Drip delivery.',
                           ?)""",
                (
                    qid,
                    json.dumps(
                        {
                            "final_verdict": "needs_owner_review",
                            "source": "archive_restore_script",
                            "auto_delete": False,
                        }
                    ),
                ),
            )
            print(f"{qid}: {'restored' if restored else 'already present'}; marked needs_owner_review")

        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    main()
