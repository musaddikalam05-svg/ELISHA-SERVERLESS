"""Clear stale Drip AI review cache so two restored questions are re-audited.

This does not modify question_bank or delete archive records. The next Drip
library load will re-review these IDs using the explanation-independent audit.
"""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "quiz_bot.db"
QUESTION_IDS = (35662, 35688)

if not DB_PATH.exists():
    raise SystemExit(f"Database not found: {DB_PATH}")

with sqlite3.connect(str(DB_PATH), timeout=30) as db:
    columns = {row[1] for row in db.execute("PRAGMA table_info(drip_ai_question_reviews)")}
    if not columns:
        print("Review cache table is missing; nothing to clear.")
        raise SystemExit(0)
    for question_id in QUESTION_IDS:
        in_bank = db.execute(
            "SELECT 1 FROM question_bank WHERE id = ?", (question_id,)
        ).fetchone()
        if not in_bank:
            print(f"Question {question_id}: not in question_bank; left unchanged")
            continue
        cursor = db.execute(
            "DELETE FROM drip_ai_question_reviews WHERE question_id = ?",
            (question_id,),
        )
        print(f"Question {question_id}: cleared {cursor.rowcount} cached review(s); queued for fresh review")
    db.commit()
print("Archive records were not modified. Next Drip library load will re-review these questions.")
