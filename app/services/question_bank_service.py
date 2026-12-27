from hashlib import sha256

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS question_bank (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject VARCHAR(100) NOT NULL,
    chapter VARCHAR(255) NOT NULL,
    question_text TEXT NOT NULL,
    option_a TEXT NOT NULL,
    option_b TEXT NOT NULL,
    option_c TEXT NOT NULL,
    option_d TEXT NOT NULL,
    correct_option VARCHAR(1) NOT NULL,
    explanation TEXT,
    image_file_id TEXT,
    question_hash VARCHAR(64) NOT NULL,
    topic VARCHAR(255),
    difficulty VARCHAR(16) NOT NULL DEFAULT 'medium',
    exam_type VARCHAR(24) NOT NULL DEFAULT 'NEET',
    question_format VARCHAR(32) NOT NULL DEFAULT 'MCQ',
    source VARCHAR(24) NOT NULL DEFAULT 'legacy',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(subject, chapter, question_hash)
)
"""


def _question_hash(
    question_text: str,
    option_a: str = "",
    option_b: str = "",
    option_c: str = "",
    option_d: str = "",
    correct_option: str = "",
) -> str:
    parts = (
        question_text,
        option_a,
        option_b,
        option_c,
        option_d,
        correct_option,
    )

    normalized = "||".join(
        " ".join(str(part or "").strip().lower().split())
        for part in parts
    )

    return sha256(normalized.encode("utf-8")).hexdigest()


async def ensure_question_bank(session: AsyncSession) -> None:
    await session.execute(text(CREATE_TABLE_SQL))
    result = await session.execute(text("PRAGMA main.table_info(question_bank)"))
    columns = {str(row[1]) for row in result.fetchall()}
    migrations = {
        "topic": "ALTER TABLE question_bank ADD COLUMN topic VARCHAR(255)",
        "difficulty": "ALTER TABLE question_bank ADD COLUMN difficulty VARCHAR(16) NOT NULL DEFAULT 'medium'",
        "exam_type": "ALTER TABLE question_bank ADD COLUMN exam_type VARCHAR(24) NOT NULL DEFAULT 'NEET'",
        "question_format": "ALTER TABLE question_bank ADD COLUMN question_format VARCHAR(32) NOT NULL DEFAULT 'MCQ'",
        "source": "ALTER TABLE question_bank ADD COLUMN source VARCHAR(24) NOT NULL DEFAULT 'legacy'",
    }
    for column, sql in migrations.items():
        if column not in columns:
            await session.execute(text(sql))


async def save_question_to_bank(
    session: AsyncSession,
    *,
    subject: str | None,
    chapter: str | None,
    question_text: str,
    option_a: str,
    option_b: str,
    option_c: str,
    option_d: str,
    correct_option: str,
    explanation: str | None = None,
    image_file_id: str | None = None,
) -> None:
    # QUARANTINE_ZERO_ERROR_GATE_V1: Route all incoming bank inserts through quarantine_question_bank first!
    import json as _qjson
    from datetime import datetime as _qdt, timezone as _qtz

    subject = (subject or "Mixed").strip() or "Mixed"
    chapter = (chapter or "General").strip() or "General"
    qtext = str(question_text or "").strip()
    oa, ob, oc, od = str(option_a or "").strip(), str(option_b or "").strip(), str(option_c or "").strip(), str(option_d or "").strip()
    corr = str(correct_option or "A").strip().upper()[:1] or "A"
    exp = str(explanation or "").strip()

    await ensure_question_bank(session)
    await session.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS quarantine_question_bank (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                orig_question_id INTEGER DEFAULT 0,
                subject TEXT NOT NULL,
                chapter TEXT DEFAULT '',
                question_text TEXT NOT NULL,
                options_json TEXT NOT NULL,
                correct_option TEXT NOT NULL,
                explanation TEXT DEFAULT '',
                raw_row_json TEXT DEFAULT '{}',
                failure_reason TEXT DEFAULT '',
                verifier_notes TEXT DEFAULT '',
                edited_question_text TEXT DEFAULT '',
                edited_options_json TEXT DEFAULT '',
                edited_correct_option TEXT DEFAULT '',
                edited_explanation TEXT DEFAULT '',
                status TEXT DEFAULT 'quarantined',
                heal_attempts INTEGER DEFAULT 0,
                promoted_question_id INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
    )

    qhash = _question_hash(qtext, oa, ob, oc, od, corr)
    dup_live = await session.execute(
        text("SELECT 1 FROM question_bank WHERE question_hash = :qh OR LOWER(TRIM(question_text)) = LOWER(TRIM(:qt)) LIMIT 1"),
        {"qh": qhash, "qt": qtext},
    )
    if dup_live.first():
        return
    dup_quar = await session.execute(
        text("SELECT 1 FROM quarantine_question_bank WHERE LOWER(TRIM(question_text)) = LOWER(TRIM(:qt)) LIMIT 1"),
        {"qt": qtext},
    )
    if dup_quar.first():
        return

    now_iso = _qdt.now(_qtz.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    raw_meta = {
        "subject": subject,
        "chapter": chapter,
        "image_file_id": image_file_id,
        "source": "incoming_quarantine",
        "question_hash": qhash,
    }
    await session.execute(
        text(
            """
            INSERT INTO quarantine_question_bank (
                orig_question_id,
                subject,
                chapter,
                question_text,
                options_json,
                correct_option,
                explanation,
                raw_row_json,
                failure_reason,
                verifier_notes,
                status,
                heal_attempts,
                promoted_question_id,
                created_at,
                updated_at
            )
            VALUES (
                0, :subject, :chapter, :question_text, :options_json,
                :correct_option, :explanation, :raw_row_json,
                'awaiting_double_check', '', 'quarantined', 0, 0,
                :created_at, :updated_at
            )
            """
        ),
        {
            "subject": subject,
            "chapter": chapter,
            "question_text": qtext,
            "options_json": _qjson.dumps([oa, ob, oc, od], ensure_ascii=False),
            "correct_option": corr,
            "explanation": exp,
            "raw_row_json": _qjson.dumps(raw_meta, ensure_ascii=False),
            "created_at": now_iso,
            "updated_at": now_iso,
        },
    )
