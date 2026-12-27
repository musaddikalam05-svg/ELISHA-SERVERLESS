from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import json
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import text
from telegram import Bot
from telegram.error import TelegramError

from app.db.session import SessionLocal
from app.services.telegram_quiz_poll_service import TelegramQuizPollService
from app.utils.question_type_detector import needs_question_message, POLL_HINT


DB_PATH = Path(__file__).resolve().parents[2] / "quiz_bot.db"
ACTIVE_DRIP_TASKS: dict[int, asyncio.Task] = {}


@dataclass(slots=True)
class LibraryQuestion:
    """Question-bank row shaped for the existing Telegram poll service."""
    id: int
    question_text: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    correct_option: str
    explanation: str | None = None
    chapter: str | None = None
    image_file_id: str | None = None


async def _ensure_drip_tracking_tables() -> None:
    async with SessionLocal() as session:
        await session.execute(text("""
            CREATE TABLE IF NOT EXISTS drip_poll_tracking (
                poll_id TEXT PRIMARY KEY,
                chat_id INTEGER NOT NULL,
                message_thread_id INTEGER,
                question_text TEXT NOT NULL,
                correct_option TEXT NOT NULL,
                explanation TEXT,
                explanation_message_id INTEGER,
                options_json TEXT,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # Safe migrations for older Drip tracking tables.
        columns = await session.execute(text("PRAGMA table_info(drip_poll_tracking)"))
        column_names = {row[1] for row in columns.fetchall()}
        if "explanation" not in column_names:
            await session.execute(text(
                "ALTER TABLE drip_poll_tracking ADD COLUMN explanation TEXT"
            ))
        if "explanation_message_id" not in column_names:
            await session.execute(text(
                "ALTER TABLE drip_poll_tracking ADD COLUMN explanation_message_id INTEGER"
            ))
        if "options_json" not in column_names:
            await session.execute(text(
                "ALTER TABLE drip_poll_tracking ADD COLUMN options_json TEXT"
            ))
        await session.execute(text("""
            CREATE TABLE IF NOT EXISTS drip_poll_answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                poll_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                selected_option TEXT,
                is_correct INTEGER NOT NULL,
                points INTEGER NOT NULL,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(poll_id, user_id)
            )
        """))
        # A question can be served only once per group, for the lifetime of
        # the history table. Different groups keep independent histories.
        await session.execute(text("""
            CREATE TABLE IF NOT EXISTS drip_question_history (
                chat_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                served_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (chat_id, question_id)
            )
        """))
        await session.execute(text("""
            CREATE TABLE IF NOT EXISTS drip_sessions (
                chat_id INTEGER PRIMARY KEY,
                interval_seconds INTEGER NOT NULL DEFAULT 60,
                question_ids_json TEXT NOT NULL DEFAULT '[]',
                next_index INTEGER NOT NULL DEFAULT 0,
                current_message_id INTEGER,
                current_question_message_id INTEGER,
                current_poll_id TEXT,
                active INTEGER NOT NULL DEFAULT 0,
                shuffle_initialized INTEGER NOT NULL DEFAULT 0,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
        session_columns = await session.execute(text("PRAGMA table_info(drip_sessions)"))
        session_column_names = {row[1] for row in session_columns.fetchall()}
        if "current_question_message_id" not in session_column_names:
            await session.execute(text(
                "ALTER TABLE drip_sessions ADD COLUMN current_question_message_id INTEGER"
            ))
        for column, declaration in (("pending_question_id", "INTEGER"), ("next_delivery_at", "TEXT")):
            if column not in session_column_names:
                await session.execute(text(f"ALTER TABLE drip_sessions ADD COLUMN {column} {declaration}"))
        await session.execute(text("""
            CREATE TABLE IF NOT EXISTS drip_invalid_question_archive (
                archive_id INTEGER PRIMARY KEY AUTOINCREMENT, question_id INTEGER NOT NULL,
                row_json TEXT NOT NULL, reason TEXT NOT NULL, ai_review_json TEXT,
                archived_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
        await session.execute(text("""
            CREATE TABLE IF NOT EXISTS drip_ai_question_reviews (
                question_id INTEGER PRIMARY KEY, verdict TEXT NOT NULL, reason TEXT,
                review_json TEXT, reviewed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
        # Legacy "invalid" cache entries are not deletion permission.
        await session.execute(text("""
            UPDATE drip_ai_question_reviews
            SET verdict = 'needs_owner_review',
                reason = COALESCE(reason, 'Legacy AI rejection requires owner review.')
            WHERE verdict = 'invalid'
        """))
        await session.execute(text("""
            DELETE FROM drip_poll_tracking
            WHERE created_at < datetime('now', '-14 days')
        """))
        await session.commit()


def _db_connect():
    # Schema initialization/migrations are handled by _ensure_drip_tracking_tables().
    # Keep ordinary session reads/writes free of repeated DDL operations.
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.row_factory = sqlite3.Row
    return conn


def _get_session(chat_id: int):
    with closing(_db_connect()) as db:
        row = db.execute("SELECT * FROM drip_sessions WHERE chat_id = ?", (chat_id,)).fetchone()
        return dict(row) if row else None


def _save_session(chat_id: int, *, interval_seconds=None, question_ids=None,
                  next_index=None, current_message_id=None, current_poll_id=None,
                  current_question_message_id=None, pending_question_id=None,
                  next_delivery_at=None, active=None, clear_current=False):
    with closing(_db_connect()) as db:
        row = db.execute("SELECT * FROM drip_sessions WHERE chat_id = ?", (chat_id,)).fetchone()
        values = dict(row) if row else {
            "interval_seconds": 60, "question_ids_json": "[]", "next_index": 0,
            "current_message_id": None, "current_question_message_id": None,
            "current_poll_id": None, "pending_question_id": None,
            "next_delivery_at": None, "active": 0,
        }
        if interval_seconds is not None:
            values["interval_seconds"] = int(interval_seconds)
        if question_ids is not None:
            values["question_ids_json"] = json.dumps([int(x) for x in question_ids])
        if next_index is not None:
            values["next_index"] = int(next_index)
        if clear_current:
            values["current_message_id"] = None
            values["current_question_message_id"] = None
            values["current_poll_id"] = None
            values["pending_question_id"] = None
            values["next_delivery_at"] = None
        else:
            if current_message_id is not None:
                values["current_message_id"] = int(current_message_id)
            if current_poll_id is not None:
                values["current_poll_id"] = str(current_poll_id)
            if current_question_message_id is not None:
                values["current_question_message_id"] = int(current_question_message_id)
            if pending_question_id is not None:
                values["pending_question_id"] = int(pending_question_id)
            if next_delivery_at is not None:
                values["next_delivery_at"] = str(next_delivery_at)
        if active is not None:
            values["active"] = int(bool(active))
        db.execute("""
            INSERT INTO drip_sessions
                (chat_id, interval_seconds, question_ids_json, next_index,
                 current_message_id, current_question_message_id, current_poll_id,
                 pending_question_id, next_delivery_at, active, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(chat_id) DO UPDATE SET
                interval_seconds=excluded.interval_seconds,
                question_ids_json=excluded.question_ids_json,
                next_index=excluded.next_index,
                current_message_id=excluded.current_message_id,
                current_question_message_id=excluded.current_question_message_id,
                current_poll_id=excluded.current_poll_id,
                pending_question_id=excluded.pending_question_id,
                next_delivery_at=excluded.next_delivery_at,
                active=excluded.active,
                updated_at=CURRENT_TIMESTAMP
        """, (chat_id, values["interval_seconds"], values["question_ids_json"],
              values["next_index"], values["current_message_id"],
              values.get("current_question_message_id"),
              values["current_poll_id"], values.get("pending_question_id"),
              values.get("next_delivery_at"), values["active"]))
        db.commit()


def _get_destination(chat_id: int):
    connection = sqlite3.connect(DB_PATH, timeout=30)
    try:
        row = connection.execute(
            "SELECT drip_enabled, drip_mode, drip_thread_id, is_approved FROM groups WHERE id = ?",
            (chat_id,),
        ).fetchone()
        if not row:
            return False, None
        enabled, mode, thread_id, is_approved = row
        if not enabled or not is_approved:
            return False, None
        return True, thread_id if mode == "topic" else None
    finally:
        connection.close()


async def _review_and_archive_question(row) -> tuple[str, str, str | None]:
    """Audit only the MCQ itself; the library explanation is deliberately ignored."""
    # Keep the complete source row for archival/recovery, but NEVER send the
    # explanation field to either AI review pass or use it to decide validity.
    raw = {key: row[key] for key in row.keys()}
    audit = {
        "question_id": int(raw["id"]),
        "question": raw.get("question_text"),
        "options": {
            "A": raw.get("option_a"),
            "B": raw.get("option_b"),
            "C": raw.get("option_c"),
            "D": raw.get("option_d"),
        },
        "correct_option": str(raw.get("correct_option") or "").strip().upper(),
    }
    prompt = (
        "Audit this NEET MCQ using ONLY the question, four answer options, and stored correct answer. "
        "The database explanation is intentionally not supplied and MUST NOT be requested or inferred. "
        "Return JSON only: verdict valid, invalid, or uncertain; concise reason; derived_answer.\n\n"
        "RULES:\n"
        "1) Judge whether the question is clear and answerable, whether exactly one outer option is correct, "
        "and whether the stored correct_option matches the independently solved answer.\n"
        "2) INVALID only for an objectively demonstrable defect in the question/options/answer: missing "
        "essential data, no correct option, multiple correct options, or stored answer demonstrably wrong.\n"
        "3) Do not use, ask for, or consider any explanation text. Explanation quality, missing explanation, "
        "and any explanation-label mismatch are completely irrelevant to this audit.\n"
        "4) Nested matching is valid when the stem defines the inner labels and the outer options map them. "
        "Outer options may be single letters or short codes. Resolve the mapping before judging.\n"
        "5) Numerical questions: calculate independently with units and compare the result with all four options.\n"
        "6) Assertion-Reason: evaluate assertion and reason independently and then evaluate the relation.\n"
        "7) If scientific interpretation is debatable or evidence is insufficient, return uncertain, not invalid.\n"
        "8) Options must each contain 1-100 characters. Questions longer than 300 characters are allowed.\n"
        "Use valid when the stored answer is supported. Never reject solely for unusual formatting.\n\n"
        "MCQ TO AUDIT (contains no explanation field):\n"
        + json.dumps(audit, ensure_ascii=False, default=str)
    )
    try:
        from app.services.groq_ai import ask_groq
        response = await asyncio.to_thread(
            ask_groq, prompt,
            system_prompt=(
                "You are a conservative NEET MCQ auditor. Evaluate only question, options, and stored answer. "
                "Ignore explanations entirely. Return valid JSON only."
            ),
            raise_on_unavailable=True, response_format={"type": "json_object"},
            max_completion_tokens=350, max_prompt_chars=6500, temperature=0.0,
        )
        parsed = json.loads(response)
        verdict = str(parsed.get("verdict", "uncertain")).strip().lower()
        if verdict not in {"valid", "invalid", "uncertain"}:
            verdict = "uncertain"
        reason = str(parsed.get("reason", "No reason supplied")).strip()
        review_json = json.dumps(parsed, ensure_ascii=False)
    except Exception as exc:
        return "uncertain", f"AI review unavailable: {type(exc).__name__}: {exc}", None

    # A destructive action needs independent confirmation, based on the same
    # explanation-free MCQ record. No library explanation is used in either pass.
    if verdict == "invalid":
        verification_prompt = (
            "Independently solve this MCQ using ONLY the question, four outer options, and stored answer. "
            "Do not use or request an explanation. Determine whether the stored answer is objectively "
            "wrong or whether zero/multiple outer options are correct. For nested matching, resolve the "
            "inner mapping first. For numerical questions, calculate independently. For Assertion-Reason, "
            "evaluate A and R separately. If uncertain, return uncertain. Return JSON only with verdict "
            "valid/invalid/uncertain, reason, and independently_derived_answer (A/B/C/D/unknown). "
            "INVALID requires a definite defect in the MCQ itself, not an explanation mismatch.\n\n"
            "MCQ TO AUDIT (contains no explanation field):\n"
            + json.dumps(audit, ensure_ascii=False, default=str)
        )
        try:
            verification_response = await asyncio.to_thread(
                ask_groq, verification_prompt,
                system_prompt=(
                    "You are an independent NEET MCQ verifier. Ignore explanations completely. "
                    "Solve only from the question and options. Return valid JSON only."
                ),
                raise_on_unavailable=True, response_format={"type": "json_object"},
                max_completion_tokens=350, max_prompt_chars=6500, temperature=0.0,
            )
            verification = json.loads(verification_response)
            verification_verdict = str(verification.get("verdict", "uncertain")).strip().lower()
            if verification_verdict != "invalid":
                verdict = "uncertain"
                reason = (
                    "First review suspected an MCQ defect, but independent review did not confirm it; "
                    "question retained in the bank. "
                    + str(verification.get("reason", "No independent confirmation."))
                )
            else:
                reason = str(verification.get("reason", reason)).strip() or reason
            review_json = json.dumps(
                {"first_review": parsed, "independent_verification": verification,
                 "final_verdict": verdict}, ensure_ascii=False
            )
        except Exception as exc:
            verdict = "uncertain"
            reason = (
                "First review suspected an MCQ defect, but independent verification was unavailable "
                f"({type(exc).__name__}); question retained in the bank."
            )
            review_json = json.dumps(
                {"first_review": parsed, "verification_error": type(exc).__name__,
                 "final_verdict": "uncertain"}, ensure_ascii=False
            )

    # SAFETY POLICY: even two LLM passes can share the same misconception.
    # Never permanently delete a question based only on semantic AI judgement.
    # Keep the row in question_bank and require owner review.
    if verdict == "invalid":
        verdict = "needs_owner_review"
        reason = (
            "Two AI reviews flagged a possible MCQ defect. The question was NOT "
            "archived or deleted; owner review is required. " + reason
        )
        try:
            parsed_review = json.loads(review_json) if review_json else {}
        except Exception:
            parsed_review = {}
        parsed_review["final_verdict"] = "needs_owner_review"
        parsed_review["auto_delete"] = False
        review_json = json.dumps(parsed_review, ensure_ascii=False)

    return verdict, reason, review_json


async def _notify_drip_owner(bot: Bot, row: dict, reason: str):
    # Bot API cannot pin messages in a private DM; send the complete record.
    owner_ids = _elisha_get_owner_ids()
    body = (
        "⚠️ DRIP PRACTICE — QUESTION NEEDS OWNER REVIEW (NOT DELETED)\n\n"
        f"Question ID: {row.get('id')}\nReason: {reason}\n\n"
        f"Question: {row.get('question_text')}\n\n"
        + "\n".join(f"{letter}) {row.get('option_' + letter.lower())}" for letter in "ABCD")
        + f"\n\nCorrect option: {row.get('correct_option')}"
    )
    for owner_id in owner_ids:
        try:
            for pos in range(0, len(body), 3900):
                await bot.send_message(chat_id=owner_id, text=body[pos:pos+3900])
        except Exception as exc:
            print(f"Drip owner notification failed: {type(exc).__name__}: {exc}")


async def _load_library_questions(bot: Bot | None = None) -> list[LibraryQuestion]:
    """Load every structurally usable question; do not run AI verification.

    Drip Practice delivery is controlled by the question-bank data and the
    Telegram poll format. AI review/cache verdicts must never suppress delivery.
    """
    async with SessionLocal() as session:
        result = await session.execute(text("""
            SELECT * FROM question_bank
            WHERE question_text IS NOT NULL AND TRIM(question_text) != ''
            ORDER BY id
        """))
        rows = [dict(row) for row in result.mappings().all()]

    questions: list[LibraryQuestion] = []
    skipped = 0
    for row in rows:
        options = [row.get(f"option_{letter}") for letter in "abcd"]
        if any(not isinstance(value, str) or not 1 <= len(value.strip()) <= 100
               for value in options):
            skipped += 1
            continue
        correct_option = str(row.get("correct_option") or "").strip().upper()
        if correct_option not in {"A", "B", "C", "D"}:
            skipped += 1
            continue
        qtext = str(row.get("question_text") or "").strip()
        if not qtext:
            skipped += 1
            continue
        questions.append(LibraryQuestion(
            id=int(row["id"]), question_text=qtext,
            option_a=options[0].strip(), option_b=options[1].strip(),
            option_c=options[2].strip(), option_d=options[3].strip(),
            correct_option=correct_option,
            explanation=row.get("explanation"), chapter=row.get("chapter"),
            image_file_id=row.get("image_file_id"),
        ))
    print(
        f"[DRIP] AI verification bypassed; loaded {len(questions)} questions "
        f"from question_bank; skipped {skipped} structurally unusable rows."
    )
    return questions


def _pick_random_unseen_question(chat_id: int, question_ids: list[int]) -> int | None:
    """Choose unseen without reserving it until Telegram confirms delivery."""
    if not question_ids:
        return None
    ids = sorted({int(qid) for qid in question_ids})
    with closing(_db_connect()) as db:
        placeholders = ",".join("?" for _ in ids)
        rows = db.execute(
            f"SELECT question_id FROM drip_question_history WHERE chat_id = ? AND question_id IN ({placeholders})",
            (int(chat_id), *ids),
        ).fetchall()
    used = {int(row["question_id"]) for row in rows}
    unseen = [qid for qid in ids if qid not in used]
    return random.choice(unseen) if unseen else None


def _mark_question_served(chat_id: int, question_id: int) -> None:
    with closing(_db_connect()) as db:
        db.execute(
            "INSERT OR IGNORE INTO drip_question_history (chat_id, question_id) VALUES (?, ?)",
            (int(chat_id), int(question_id)),
        )
        db.commit()


async def _register_poll(poll_id: str, chat_id: int, thread_id: int | None,
                         question: LibraryQuestion) -> None:
    async with SessionLocal() as session:
        await session.execute(text("""
            INSERT OR REPLACE INTO drip_poll_tracking
                (poll_id, chat_id, message_thread_id, question_text, correct_option, explanation, options_json)
            VALUES (:poll_id, :chat_id, :thread_id, :question_text, :correct_option, :explanation, :options_json)
        """), {"poll_id": str(poll_id), "chat_id": chat_id, "thread_id": thread_id,
               "question_text": question.question_text, "correct_option": question.correct_option,
               "explanation": question.explanation,
               "options_json": json.dumps({"A": question.option_a, "B": question.option_b, "C": question.option_c, "D": question.option_d}, ensure_ascii=False)})
        await session.commit()


async def _save_explanation_message_id(poll_id: str, message_id: int) -> None:
    async with SessionLocal() as session:
        await session.execute(text("""
            UPDATE drip_poll_tracking
            SET explanation_message_id = :message_id
            WHERE poll_id = :poll_id
        """), {"poll_id": str(poll_id), "message_id": int(message_id)})
        await session.commit()


async def _delete_explanation_reply(bot: Bot, poll_id: str | None, chat_id: int):
    if not poll_id:
        return
    try:
        async with SessionLocal() as session:
            result = await session.execute(text("""
                SELECT explanation_message_id FROM drip_poll_tracking
                WHERE poll_id = :poll_id
            """), {"poll_id": str(poll_id)})
            row = result.first()
        if row and row[0]:
            await _delete_message(bot, chat_id, int(row[0]))
    except Exception as exc:
        print(f"⚠️ Could not locate Drip explanation reply for {poll_id}: {type(exc).__name__}: {exc}")


async def _unpin_message(bot: Bot, chat_id: int, message_id: int | None):
    """Unpin only the previous Drip poll; never clear other group pins."""
    if not message_id:
        return
    try:
        await bot.unpin_chat_message(chat_id=chat_id, message_id=message_id)
    except TelegramError as exc:
        # The message may already be unpinned/deleted, or bot pin permissions
        # may be missing. Keep Drip running even if pin management is unavailable.
        print(f"ℹ️ Could not unpin previous Drip poll {message_id} in {chat_id}: {exc}")


async def _pin_message(bot: Bot, chat_id: int, message_id: int | None):
    """Pin the current Drip poll quietly; failures must not stop question delivery."""
    if not message_id:
        return
    try:
        await bot.pin_chat_message(
            chat_id=chat_id,
            message_id=message_id,
            disable_notification=True,
        )
    except TelegramError as exc:
        print(f"⚠️ Could not pin current Drip poll {message_id} in {chat_id}: {exc}")


async def _delete_message(bot: Bot, chat_id: int, message_id: int | None):
    if not message_id:
        return
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except TelegramError:
        pass


async def _send_long_context(bot: Bot, chat_id: int, text_value: str,
                             thread_id: int | None):
    """Send a readable Drip stem with Q• prefix and bold Assertion/Reason."""
    import re
    from html import escape
    raw = str(text_value or "").strip()
    if not raw.startswith("Q•"):
        raw = "Q• " + raw
    raw = re.sub(r"^Q•\s*", "", raw, count=1)
    match = re.search(
        r"(?is)\bAssertion\s*\(\s*A\s*\)\s*:\s*(.*?)\s*\bReason\s*\(\s*R\s*\)\s*:\s*(.*)$",
        raw,
    )
    def readable(value):
        return escape(re.sub(
            r"(?<=[.!?])\s+(?=[A-Z0-9])",
            "\n\n",
            value.strip(),
        ))

    if match:
        before = raw[:match.start()].strip()
        assertion = match.group(1).strip()
        reason = match.group(2).strip()

        formatted = "<b>Q•</b>\n\n"
        if before:
            formatted += readable(before) + "\n\n"

        formatted += (
            "<b>Assertion (A):</b> "
            + escape(assertion)
            + "\n\n"
            + "<b>Reason (R):</b> "
            + escape(reason)
        )
    else:
        formatted = "<b>Q•</b>\n\n" + readable(raw)

    # Keep HTML entities/tags intact while splitting at paragraph/line boundaries.
    chunks = []
    while len(formatted) > 3900:
        cut = formatted.rfind("\n", 0, 3900)
        if cut < 1000:
            cut = 3900
        chunks.append(formatted[:cut])
        formatted = formatted[cut:].lstrip()
    chunks.append(formatted)
    first = None
    for chunk in chunks:
        message = await bot.send_message(
            chat_id=chat_id, text=chunk, parse_mode="HTML",
            **({"message_thread_id": thread_id} if thread_id is not None else {}),
        )
        if first is None:
            first = message
    return first


async def _drip_loop(bot: Bot, chat_id: int, interval_seconds: int):
    try:
        await _ensure_drip_tracking_tables()
        while True:
            enabled, thread_id = await asyncio.to_thread(_get_destination, chat_id)
            state = await asyncio.to_thread(_get_session, chat_id)
            if not enabled or not state or not state["active"]:
                break

            questions = await _load_library_questions(bot)
            if not questions:
                try:
                    await bot.send_message(chat_id=chat_id,
                        text='⚠️ <b>Drip Practice paused</b>\n\nNo valid MCQs found in the Quiz Library.',
                        parse_mode="HTML", **({"message_thread_id": thread_id} if thread_id is not None else {}))
                except TelegramError:
                    pass
                break

            by_id = {q.id: q for q in questions}

            # Draw independently from the complete Library on every delivery.
            # The per-group history is persistent and is never reset when the
            # Library deck is exhausted, so an old question cannot reappear.
            selected_id = state.get("pending_question_id")
            if selected_id is None:
                selected_id = await asyncio.to_thread(
                    _pick_random_unseen_question, chat_id, list(by_id)
                )
                if selected_id is not None:
                    await asyncio.to_thread(_save_session, chat_id,
                                            pending_question_id=int(selected_id))
            if selected_id is None:
                try:
                    await bot.send_message(
                        chat_id=chat_id,
                        text=(
                            "🏁 <b>Drip Practice completed</b>\\n\\n"
                            "All available Library questions for this group "
                            "have already been sent. Duplicate questions will not be sent."
                        ),
                        parse_mode="HTML",
                        **({"message_thread_id": thread_id} if thread_id is not None else {}),
                    )
                except TelegramError:
                    pass
                await asyncio.to_thread(_save_session, chat_id, active=False)
                break

            question = by_id.get(int(selected_id))
            if question is None:
                await asyncio.to_thread(_save_session, chat_id, clear_current=True)
                continue

            # ELISHA_DRIP_ANSWER_GUARD_V1: Blind Dual-Pass AI + Structural Answer Guard
            if not state.get("current_poll_id"):
                try:
                    from app.services.drip_answer_guard import verify_question_before_send
                    _g_ok, _g_reason = await verify_question_before_send(
                        bot,
                        question_id=int(question.id),
                        stem=str(getattr(question, "question_text", "") or ""),
                        options=[
                            str(getattr(question, "option_a", "") or ""),
                            str(getattr(question, "option_b", "") or ""),
                            str(getattr(question, "option_c", "") or ""),
                            str(getattr(question, "option_d", "") or ""),
                        ],
                        correct_option=str(getattr(question, "correct_option", "") or ""),
                        subject=str(getattr(question, "subject", "") or ""),
                        chapter=str(getattr(question, "chapter", "") or ""),
                        has_image=bool(getattr(question, "image_file_id", None)),
                        source="Drip Practice",
                        question_obj=question,
                    )
                    if not _g_ok:
                        print(f"🛡️ [DRIP GUARD] Skipped Q#{question.id} in {chat_id}: {_g_reason}", flush=True)
                        await asyncio.to_thread(_mark_question_served, chat_id, question.id)
                        await asyncio.to_thread(_save_session, chat_id, clear_current=True)
                        await asyncio.sleep(0.5)
                        continue
                except Exception as _guard_exc:
                    print(f"⚠️ [DRIP GUARD] Check error for Q#{question.id}: {_guard_exc}", flush=True)

            # If Telegram already created this poll, never resend it after restart.
            if state.get("current_poll_id") and state.get("next_delivery_at"):
                try:
                    due = datetime.fromisoformat(str(state["next_delivery_at"]))
                    remaining = max(0.0, (due - datetime.now(timezone.utc)).total_seconds())
                except Exception:
                    remaining = 0.0
                if remaining:
                    await asyncio.sleep(remaining)
                await asyncio.to_thread(
                    _save_session, chat_id, clear_current=True,
                    next_index=int(state.get("next_index") or 0) + 1
                )
                continue

            # On process restart or when advancing, unpin/delete only the previous
            # Drip poll, then send the SAME pending question if it was interrupted.
            previous_message_id = state.get("current_message_id")
            previous_question_message_id = state.get("current_question_message_id")
            previous_poll_id = state.get("current_poll_id")

            # OFF: preserve all previous Drip messages.
            # ON: perform the existing cleanup of poll, explanation and context.
            delete_previous_messages = await asyncio.to_thread(
                get_drip_question_text_delete_enabled
            )
            auto_pin_enabled = await asyncio.to_thread(
                get_drip_auto_pin_enabled
            )

            if delete_previous_messages:
                await _unpin_message(bot, chat_id, previous_message_id)
                await _delete_explanation_reply(
                    bot, previous_poll_id, chat_id
                )
                await _delete_message(
                    bot, chat_id, previous_message_id
                )
                await _delete_message(
                    bot, chat_id, previous_question_message_id
                )
            elif auto_pin_enabled:
                await _unpin_message(bot, chat_id, previous_message_id)

            await asyncio.to_thread(
                _save_session, chat_id, clear_current=True
            )

            service = TelegramQuizPollService(bot)
            # Statement-based and Assertion–Reason stems are shown in a regular
            # message first; the native quiz poll then points back to that stem.
            # ELISHA_SMART_AUTOCARD_DRIP_V1: Auto PNG Card ONLY when >300 chars or option >100 chars (zero text msg!)
            from app.services.neet_question_card import (
                render_neet_question_card_bytes,
                should_use_question_card,
            )
            _drip_opts = [
                getattr(question, "option_a", ""),
                getattr(question, "option_b", ""),
                getattr(question, "option_c", ""),
                getattr(question, "option_d", ""),
            ]
            _drip_use_card = should_use_question_card(str(question.question_text or ""), _drip_opts)
            question_message_id = None
            if _drip_use_card:
                try:
                    _card_buf = await asyncio.to_thread(
                        render_neet_question_card_bytes,
                        str(question.question_text or ""),
                        _drip_opts,
                        q_num=int(state.get("next_index") or 0) + 1,
                        total_q=0,
                        subject=str(getattr(question, "subject", "") or ""),
                        chapter=str(getattr(question, "chapter", "") or ""),
                    )
                    _card_kw = {"chat_id": chat_id, "photo": _card_buf}
                    if thread_id is not None:
                        _card_kw["message_thread_id"] = thread_id
                    question_message = await bot.send_photo(**_card_kw)
                    question_message_id = getattr(question_message, "message_id", None)
                    if question_message_id is not None:
                        await asyncio.to_thread(
                            _save_session, chat_id,
                            current_question_message_id=question_message_id,
                        )
                except Exception as _card_exc:
                    print(f"⚠️ [DRIP CARD] Card send failed for Q#{question.id}: {_card_exc}", flush=True)
                    _drip_use_card = False
            poll_message = await service.send_question_poll(
                chat_id=chat_id, question=question, question_number=0,
                total_questions=0, seconds_per_question=60,
                message_thread_id=thread_id, use_timer=False,
                use_saved_thread=False, show_question_number=False,
                drip_explanation_button=True,
                poll_prompt_override="📊 Pick your answer from the card above 👆" if _drip_use_card else None,
                option_photo_scope="drip_practice",
                options_override=["A", "B", "C", "D"] if _drip_use_card else None,
            )
            poll = getattr(poll_message, "poll", None)
            current_message_id = getattr(poll_message, "message_id", None)
            current_poll_id = str(poll.id) if poll and poll.id else None

            # Persist the active poll and its answer mapping immediately after
            # Telegram creates it. Do this BEFORE the pin API call: users can
            # answer a poll while pin_chat_message is still in flight.
            await asyncio.to_thread(_save_session, chat_id,
                current_message_id=current_message_id,
                current_poll_id=current_poll_id,
                next_delivery_at=(datetime.now(timezone.utc) + timedelta(seconds=interval_seconds)).isoformat())
            if current_poll_id:
                await asyncio.to_thread(_mark_question_served, chat_id, question.id)
                await _register_poll(current_poll_id, chat_id, thread_id, question)
                try:
                    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
                    callback_data = f"drip_exp:{current_poll_id}"
                    if len(callback_data.encode("utf-8")) > 64:
                        raise ValueError("Telegram callback_data exceeds 64 bytes")
                    explanation_reply = await bot.send_message(
                        chat_id=chat_id,
                        text="💡 <b>SHOW SOLUTION</b>\nTap the button below the poll to see the detailed solution.",
                        reply_to_message_id=current_message_id,
                        message_thread_id=thread_id,
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup([[
                            InlineKeyboardButton(
                                "💡 SHOW SOLUTION",
                                callback_data=callback_data,
                                style="success",
                            )
                        ]]),
                    )
                    await _save_explanation_message_id(
                        current_poll_id, explanation_reply.message_id
                    )
                except Exception as exc:
                    print(f"⚠️ Could not send Drip Explanation button for poll {current_poll_id}: {type(exc).__name__}: {exc}")

            # Pin only the active Drip question when owner Auto-Pin toggle is ON.
            # Unrelated announcement pins are left untouched. Pin errors must
            # never delay creation of the answer-tracking row.
            if await asyncio.to_thread(get_drip_auto_pin_enabled):
                await _pin_message(bot, chat_id, current_message_id)

            # Exactly one poll is active at a time. Advance only after its interval;
            # a restart before that point replays the same pending question.
            await asyncio.sleep(interval_seconds)
            await asyncio.to_thread(_save_session, chat_id,
                next_index=int(state.get("next_index") or 0) + 1,
                clear_current=True)

    except asyncio.CancelledError:
        raise
    except Exception as exc:
        print(f"⚠️ Drip loop failed for {chat_id}: {type(exc).__name__}: {exc}")
    finally:
        if ACTIVE_DRIP_TASKS.get(chat_id) is asyncio.current_task():
            ACTIVE_DRIP_TASKS.pop(chat_id, None)


def start_drip(bot: Bot, chat_id: int, interval_seconds: int = 60):
    if isinstance(interval_seconds, bool) or not isinstance(interval_seconds, int):
        raise ValueError("Interval must be integer seconds")
    if not 15 <= interval_seconds <= 86400:
        raise ValueError("Interval must be between 15 seconds and 24 hours")
    old_task = ACTIVE_DRIP_TASKS.get(chat_id)
    if old_task and not old_task.done():
        old_task.cancel()
    state = _get_session(chat_id)
    if state and state.get("active"):
        # Resume existing deck/cursor, updating only the selected interval.
        _save_session(chat_id, interval_seconds=interval_seconds, active=True)
    else:
        _save_session(chat_id, interval_seconds=interval_seconds, active=True, clear_current=True)
    task = asyncio.create_task(_drip_loop(bot, chat_id, interval_seconds))
    ACTIVE_DRIP_TASKS[chat_id] = task
    return task


def stop_drip_runtime(chat_id: int):
    """Stop only the in-memory worker; preserve saved session."""
    task = ACTIVE_DRIP_TASKS.pop(int(chat_id), None)
    if task and not task.done():
        task.cancel()


def cancel_drip(chat_id: int):
    _save_session(chat_id, active=False)
    stop_drip_runtime(chat_id)


async def restore_active_drips(bot: Bot):
    """Resume only sessions that were running before a process restart."""
    await _ensure_drip_tracking_tables()
    with closing(_db_connect()) as db:
        rows = db.execute("""
            SELECT s.chat_id, s.interval_seconds
            FROM drip_sessions s
            JOIN groups g ON g.id = s.chat_id
            WHERE s.active = 1 AND g.drip_enabled = 1 AND g.is_approved = 1
        """).fetchall()
    for row in rows:
        chat_id = int(row["chat_id"])
        if chat_id not in ACTIVE_DRIP_TASKS or ACTIVE_DRIP_TASKS[chat_id].done():
            start_drip(bot, chat_id, int(row["interval_seconds"]))


# Persistent owner-controlled setting for Drip question context messages.
def get_drip_question_text_delete_enabled() -> bool:
    with closing(_db_connect()) as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS drip_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL
            )
            """
        )
        row = db.execute(
            "SELECT setting_value FROM drip_settings WHERE setting_key = ?",
            ("delete_question_text",),
        ).fetchone()
        if row is None:
            db.execute(
                "INSERT INTO drip_settings (setting_key, setting_value) VALUES (?, ?)",
                ("delete_question_text", "1"),
            )
            db.commit()
            return True
        return str(row[0]) == "1"


def set_drip_question_text_delete_enabled(enabled: bool) -> None:
    value = "1" if enabled else "0"
    with closing(_db_connect()) as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS drip_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL
            )
            """
        )
        db.execute(
            """
            INSERT INTO drip_settings (setting_key, setting_value)
            VALUES (?, ?)
            ON CONFLICT(setting_key)
            DO UPDATE SET setting_value = excluded.setting_value
            """,
            ("delete_question_text", value),
        )
        db.commit()


# Persistent owner-controlled setting for auto-pinning Drip Practice questions.
# Default OFF ("0") so disabling pin-service deletion doesn't spam group pin alerts.
def get_drip_auto_pin_enabled() -> bool:
    with closing(_db_connect()) as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS drip_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL
            )
            """
        )
        row = db.execute(
            "SELECT setting_value FROM drip_settings WHERE setting_key = ?",
            ("auto_pin_question",),
        ).fetchone()
        if row is None:
            db.execute(
                "INSERT INTO drip_settings (setting_key, setting_value) VALUES (?, ?)",
                ("auto_pin_question", "0"),
            )
            db.commit()
            return False
        return str(row[0]) == "1"


def set_drip_auto_pin_enabled(enabled: bool) -> None:
    value = "1" if enabled else "0"
    with closing(_db_connect()) as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS drip_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL
            )
            """
        )
        db.execute(
            """
            INSERT INTO drip_settings (setting_key, setting_value)
            VALUES (?, ?)
            ON CONFLICT(setting_key)
            DO UPDATE SET setting_value = excluded.setting_value
            """,
            ("auto_pin_question", value),
        )
        db.commit()
