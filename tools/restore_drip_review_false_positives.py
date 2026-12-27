"""Restore review cases where the stored answer may be right but explanation labels conflict.

Restores only IDs 35662 and 35688 from the archive. Rows are marked UNCERTAIN, not VALID,
so Drip Practice retains them without serving them until their explanations are corrected.
Archive records are retained for audit.
Run from the project root: python tools/restore_drip_review_false_positives.py
"""
import json
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "quiz_bot.db"
QUESTION_IDS = (35662, 35688)

if not DB.exists():
    raise SystemExit(f"Database not found: {DB}")

conn = sqlite3.connect(str(DB))
conn.row_factory = sqlite3.Row
try:
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("BEGIN IMMEDIATE")
    restored = []
    for qid in QUESTION_IDS:
        archived = conn.execute(
            "SELECT row_json FROM drip_invalid_question_archive "
            "WHERE question_id=? ORDER BY archive_id DESC LIMIT 1", (qid,)
        ).fetchone()
        if not archived:
            print(f"SKIP {qid}: no archived record")
            continue
        if conn.execute("SELECT 1 FROM question_bank WHERE id=?", (qid,)).fetchone():
            print(f"SKIP {qid}: already present in question_bank")
            continue
        record = json.loads(archived["row_json"])
        record["id"] = qid
        columns = {r[1] for r in conn.execute("PRAGMA table_info(question_bank)")}
        payload = {k: v for k, v in record.items() if k in columns}
        names = list(payload)
        sql = (f"INSERT INTO question_bank ({','.join(chr(34)+n+chr(34) for n in names)}) "
               f"VALUES ({','.join('?' for _ in names)})")
        conn.execute(sql, [payload[n] for n in names])
        review = json.dumps({
            "verdict": "uncertain",
            "reason": "Restored for manual explanation correction; stored answer may be supported, but explanation label conflicts.",
        }, ensure_ascii=False)
        conn.execute(
            "INSERT OR REPLACE INTO drip_ai_question_reviews "
            "(question_id, verdict, reason, review_json) VALUES (?, 'uncertain', ?, ?)",
            (qid, "Restored for manual review; not eligible for Drip delivery until verified.", review),
        )
        restored.append(qid)
    conn.commit()
    print("Restored as UNCERTAIN:", restored if restored else "none")
    print("Archive records retained. These questions will remain out of Drip delivery until corrected/reviewed.")
except Exception:
    conn.rollback()
    raise
finally:
    conn.close()
