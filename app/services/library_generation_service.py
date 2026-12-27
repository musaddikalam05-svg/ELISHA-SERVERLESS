from __future__ import annotations

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS library_generation_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    subject VARCHAR(100) NOT NULL,
    chapter VARCHAR(255) NOT NULL,
    question_style VARCHAR(32) NOT NULL DEFAULT 'normal',
    auto_daily INTEGER NOT NULL DEFAULT 0,

    target_count INTEGER NOT NULL DEFAULT 200,
    accepted_count INTEGER NOT NULL DEFAULT 0,

    status VARCHAR(32) NOT NULL DEFAULT 'queued',

    requested_by BIGINT,
    error TEXT,

    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at DATETIME,
    completed_at DATETIME
)
"""

CREATE_ACTIVE_INDEX_SQL = """
CREATE UNIQUE INDEX IF NOT EXISTS
idx_library_generation_active
ON library_generation_jobs(subject, chapter)
WHERE status IN ('queued', 'running')
"""


async def ensure_library_generation_table(
    session: AsyncSession,
) -> None:
    await session.execute(text(CREATE_TABLE_SQL))
    columns_result = await session.execute(
        text('PRAGMA table_info(library_generation_jobs)')
    )
    columns = {str(row[1]) for row in columns_result.fetchall()}
    if 'question_style' not in columns:
        await session.execute(text(
            "ALTER TABLE library_generation_jobs "
            "ADD COLUMN question_style VARCHAR(32) "
            "NOT NULL DEFAULT 'normal'"
        ))
    if 'auto_daily' not in columns:
        await session.execute(text(
            "ALTER TABLE library_generation_jobs "
            "ADD COLUMN auto_daily INTEGER NOT NULL DEFAULT 0"
        ))
    await session.execute(text(CREATE_ACTIVE_INDEX_SQL))


async def create_generation_job(
    session: AsyncSession,
    *,
    subject: str,
    chapter: str,
    target_count: int = 200,
    requested_by: int | None = None,
    question_style: str = 'normal',
    auto_daily: bool = False,
):
    subject = (subject or "").strip()
    chapter = (chapter or "").strip()

    if not subject:
        raise ValueError("Subject is required")

    if not chapter:
        raise ValueError("Chapter is required")

    if target_count <= 0:
        raise ValueError("Target count must be greater than zero")
    question_style = (question_style or 'normal').strip().lower()
    if question_style not in {
        'normal', 'statement', 'assertion_reason', 'mixed'
    }:
        raise ValueError('Invalid question style')

    await ensure_library_generation_table(session)

    existing = await session.execute(
        text(
            """
            SELECT id, status, target_count, accepted_count, question_style
            FROM library_generation_jobs
            WHERE subject = :subject
              AND chapter = :chapter
              AND status IN ('queued', 'running')
            LIMIT 1
            """
        ),
        {
            "subject": subject,
            "chapter": chapter,
        },
    )

    row = existing.first()

    if row:
        return {
            "created": False,
            "id": int(row[0]),
            "status": row[1],
            "target_count": int(row[2]),
            "accepted_count": int(row[3]),
            "question_style": str(row[4] or "normal"),
        }

    result = await session.execute(
        text(
            """
            INSERT INTO library_generation_jobs
            (
                subject,
                chapter,
                target_count,
                accepted_count,
                status,
                requested_by,
                question_style,
                auto_daily
            )
            VALUES
            (
                :subject,
                :chapter,
                :target_count,
                0,
                'queued',
                :requested_by,
                :question_style,
                :auto_daily
            )
            """
        ),
        {
            "subject": subject,
            "chapter": chapter,
            "target_count": target_count,
            "requested_by": requested_by,
            "question_style": question_style,
            "auto_daily": 1 if auto_daily else 0,
        },
    )

    await session.flush()

    return {
        "created": True,
        "id": int(result.lastrowid),
        "status": "queued",
        "target_count": target_count,
        "accepted_count": 0,
        "question_style": question_style,
    }


async def get_generation_job(
    session: AsyncSession,
    job_id: int,
):
    result = await session.execute(
        text(
            """
            SELECT
                id,
                subject,
                chapter,
                target_count,
                accepted_count,
                status,
                requested_by,
                error,
                created_at,
                updated_at,
                started_at,
                completed_at,
                question_style
            FROM library_generation_jobs
            WHERE id = :job_id
            """
        ),
        {"job_id": job_id},
    )

    row = result.first()

    if not row:
        return None

    return {
        "id": int(row[0]),
        "subject": row[1],
        "chapter": row[2],
        "target_count": int(row[3]),
        "accepted_count": int(row[4]),
        "status": row[5],
        "requested_by": row[6],
        "error": row[7],
        "created_at": row[8],
        "updated_at": row[9],
        "started_at": row[10],
        "completed_at": row[11],
        "question_style": str(row[12] or "normal"),
    }


async def mark_job_running(
    session: AsyncSession,
    job_id: int,
) -> None:
    await session.execute(
        text(
            """
            UPDATE library_generation_jobs
            SET
                status = 'running',
                started_at = COALESCE(started_at, CURRENT_TIMESTAMP),
                updated_at = CURRENT_TIMESTAMP,
                error = NULL
            WHERE id = :job_id
              AND status IN ('queued', 'running')
            """
        ),
        {"job_id": job_id},
    )


async def update_job_progress(
    session: AsyncSession,
    *,
    job_id: int,
    accepted_count: int,
) -> None:
    await session.execute(
        text(
            """
            UPDATE library_generation_jobs
            SET
                accepted_count = :accepted_count,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = :job_id
            """
        ),
        {
            "job_id": job_id,
            "accepted_count": accepted_count,
        },
    )


async def mark_job_completed(
    session: AsyncSession,
    job_id: int,
    accepted_count: int,
) -> None:
    await session.execute(
        text(
            """
            UPDATE library_generation_jobs
            SET
                accepted_count = :accepted_count,
                status = 'completed',
                updated_at = CURRENT_TIMESTAMP,
                completed_at = CURRENT_TIMESTAMP,
                error = NULL
            WHERE id = :job_id
            """
        ),
        {
            "job_id": job_id,
            "accepted_count": accepted_count,
        },
    )


async def mark_job_failed(
    session: AsyncSession,
    *,
    job_id: int,
    error: str,
) -> None:
    await session.execute(
        text(
            """
            UPDATE library_generation_jobs
            SET
                status = 'failed',
                error = :error,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = :job_id
            """
        ),
        {
            "job_id": job_id,
            "error": str(error)[:4000],
        },
    )


async def recover_interrupted_jobs(
    session: AsyncSession,
) -> int:
    """
    Bot restart ke baad running jobs ko queued bana deta hai.
    Worker unhe dobara pick kar sakta hai.
    """
    result = await session.execute(
        text(
            """
            UPDATE library_generation_jobs
            SET
                status = 'queued',
                updated_at = CURRENT_TIMESTAMP,
                error = 'Recovered after bot restart'
            WHERE status = 'running'
            """
        )
    )

    return int(result.rowcount or 0)
