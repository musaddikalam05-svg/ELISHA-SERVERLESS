"""One-time restoration of Drip questions falsely archived for format-only reasons.

Run from the project root after applying the reviewer patch. Only restores IDs 35580
and 35590, and only when their archived row_json is present. Existing bank rows are
left untouched. Archive records are retained for audit.
"""
import json
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "quiz_bot.db"
QUESTION_IDS = (35580, 35590)

if not DB.exists():
    raise SystemExit(f"Database not found: {DB}")

conn = sqlite3.connect(str(DB))
conn.row_factory = sqlite3.Row
try:
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("BEGIN IMMEDIATE")
    restored = []
    for qid in QUESTION_IDS:
        row = conn.execute(
            "SELECT row_json FROM drip_invalid_question_archive "
            "WHERE question_id=? ORDER BY archive_id DESC LIMIT 1", (qid,)
        ).fetchone()
        if not row:
            print(f"SKIP {qid}: no archived record")
            continue
        record = json.loads(row["row_json"])
        record["id"] = qid
        columns = [c[1] for c in conn.execute("PRAGMA table_info(question_bank)")]
        payload = {k: v for k, v in record.items() if k in columns}
        if "id" not in payload:
            raise RuntimeError("question_bank schema has no id column")
        existing = conn.execute("SELECT 1 FROM question_bank WHERE id=?", (qid,)).fetchone()
        if existing:
            print(f"SKIP {qid}: already exists in question_bank")
            continue
        names = list(payload)
        sql = f"INSERT INTO question_bank ({','.join(chr(34)+n+chr(34) for n in names)}) VALUES ({','.join('?' for _ in names)})"
        conn.execute(sql, [payload[n] for n in names])
        review = json.dumps({"verdict":"valid", "reason":"Restored after format-only false positive; nested letter-code options are allowed."})
        conn.execute(
            "INSERT OR REPLACE INTO drip_ai_question_reviews "
            "(question_id, verdict, reason, review_json) VALUES (?, 'valid', ?, ?)",
            (qid, "Restored after false-positive format rejection; manual review cache", review),
        )
        restored.append(qid)
    conn.commit()
    print("Restored question IDs:", restored if restored else "none")
    print("Archive rows retained; AI review cache marks restored rows valid.")
except Exception:
    conn.rollback()
    raise
finally:
    conn.close()
