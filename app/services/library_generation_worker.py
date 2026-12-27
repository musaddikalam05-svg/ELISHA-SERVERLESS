import asyncio
import json
import logging
import os
import random
import re
from pathlib import Path
from typing import Any

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.library_ai_provider import ask_question_ai
from app.services.groq_ai import GroqUnavailableError
from app.services.api_key_manager import get_api_keys
from app.services.provider_rotation import key_status
from app.services.question_bank_service import _question_hash
from app.services.library_generation_service import (
    ensure_library_generation_table,
    recover_interrupted_jobs,
    get_generation_job,
    mark_job_running,
    update_job_progress,
    mark_job_completed,
    mark_job_failed,
)

logger = logging.getLogger(__name__)

MAX_UNPRODUCTIVE_ATTEMPTS = 3


def _groq_keys_available() -> bool:
    entries = get_api_keys("groq")
    if not entries:
        fallback = os.getenv("GROQ_API_KEY", "").strip()
        if fallback:
            entries = [(1, fallback)]
    if not entries:
        return False
    try:
        return any(
            not item.get("cooling_down", False)
            for item in key_status("groq", entries)
        )
    except Exception:
        logger.exception("Could not inspect Groq cooldown status.")
        return True


async def _fail_library_job(job_id: int, error: str) -> None:
    async with SessionLocal() as session:
        await mark_job_failed(session, job_id=job_id, error=error)
        await session.commit()
    logger.error("Library generation job %s stopped: %s", job_id, error)

TARGET_DEFAULT = 200
# Larger batches reduce request overhead; response budgets scale with batch size.
BATCH_SIZE = 5
NCERT_REFERENCE_ROOT = Path(__file__).resolve().parents[2] / "ncert_reference"
# ELISHA_GROQ_429_TOKEN_SAVER_V1
MAX_REFERENCE_CHARS = 4500

# Prevent endless generation if the model repeatedly produces unusable data.
MAX_ATTEMPTS_MULTIPLIER = 8

_WORKER_TASK: asyncio.Task | None = None
_WORKER_STOP = False


def _clean(value: Any) -> str:
    return " ".join(str(value or "").strip().split())


def _same_exact(a: str, b: str) -> bool:
    return _clean(a).casefold() == _clean(b).casefold()


def _slug(value: str) -> str:
    value = _clean(value).casefold()
    value = re.sub(r"[^a-z0-9]+", "_", value).strip("_")
    return value or "unknown"


def _load_ncert_reference(subject: str, chapter: str) -> str:
    """Return compact NCERT chapter-scope metadata with exact subtopic boundaries."""
    from app.services.ai_question_optimizer_v2 import build_ncert_chapter_scope
    return build_ncert_chapter_scope(subject, chapter)



def _valid_question(item: Any, subject: str, chapter: str) -> bool:
    if not isinstance(item, dict):
        return False

    required = (
        "question_text",
        "option_a",
        "option_b",
        "option_c",
        "option_d",
        "correct_option",
        "explanation",
    )

    if any(not _clean(item.get(key)) for key in required):
        return False

    model_subject = _clean(item.get("subject"))
    model_chapter = _clean(item.get("chapter"))

    # Strict metadata gate: both labels are mandatory and must match.
    if not model_subject or not _same_exact(model_subject, subject):
        return False

    if not model_chapter or not _same_exact(model_chapter, chapter):
        return False

    correct = _clean(item.get("correct_option")).upper()
    if correct not in {"A", "B", "C", "D"}:
        return False

    options = [
        _clean(item.get("option_a")),
        _clean(item.get("option_b")),
        _clean(item.get("option_c")),
        _clean(item.get("option_d")),
    ]

    # Empty/identical options are never accepted.
    if len(set(x.casefold() for x in options)) != 4:
        return False

    question = _clean(item.get("question_text"))

    # Enforce Telegram quiz-poll limits before saving generated questions.
    if len(question) < 15 or len(question) > 280:
        return False

    if any(not option or len(option) > 100 for option in options):
        return False

    explanation = _clean(item.get("explanation"))

    # Deterministic Telegram/quality limits.
    if not explanation:
        return False

    # Reject explanations that are effectively empty after normalization.
    if len(explanation.split()) < 3:
        return False

    difficulty = _clean(item.get("difficulty", "medium")).lower()
    exam_type = _clean(item.get("exam_type", "NEET")).upper()
    question_format = _clean(item.get("question_format", "MCQ")).upper().replace("-", "_")
    topic = _clean(item.get("topic", ""))
    if difficulty not in {"easy", "medium", "hard"}:
        return False
    if exam_type not in {"NEET", "JEE_MAIN"}:
        return False
    if question_format not in {"MCQ", "ASSERTION_REASON", "STATEMENT", "CONCEPTUAL", "NUMERICAL", "MATCH"}:
        return False
    if not topic or len(topic) > 255:
        return False

    return True



def _obvious_chapter_mismatch(
    item: dict,
    subject: str,
    chapter: str,
) -> bool:
    """Reject unmistakable cross-chapter concept leaks across NEET chapters (0 tokens)."""
    from app.services.ai_question_optimizer_v2 import is_cross_chapter_mismatch
    return is_cross_chapter_mismatch(item, subject, chapter)



def _desired_correct_letter(job_id: int, question_index: int) -> str:
    """Choose a randomized correct-answer position, balanced in blocks of four."""
    letters = ["A", "B", "C", "D"]
    index = max(0, int(question_index))
    block_index, offset = divmod(index, 4)
    # Deterministic per job/block: restarts preserve the position sequence.
    rng = random.Random(f"elisha-answer-order:{job_id}:{block_index}")
    rng.shuffle(letters)
    return letters[offset]


def _shuffle_options_and_answer(item: dict, desired_letter: str) -> dict:
    """Move the original correct answer text and remap its option letter."""
    result = dict(item)
    letters = "ABCD"
    options = [_clean(item[f"option_{letter.lower()}"]) for letter in letters]
    original_letter = _clean(item["correct_option"]).upper()
    if original_letter not in letters or desired_letter not in letters:
        raise ValueError("Invalid correct-option letter")
    correct_text = options[letters.index(original_letter)]
    distractors = [value for i, value in enumerate(options) if i != letters.index(original_letter)]
    random.SystemRandom().shuffle(distractors)
    final_options = list(distractors)
    final_options.insert(letters.index(desired_letter), correct_text)
    for letter, value in zip(letters, final_options):
        result[f"option_{letter.lower()}"] = value
    result["correct_option"] = desired_letter
    return result


def _extract_json(raw: str) -> dict | None:
    if not raw:
        return None

    text_value = raw.strip()

    # Remove markdown code fences if the model adds them.
    if text_value.startswith("```"):
        lines = text_value.splitlines()

        if lines and lines[0].startswith("```"):
            lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        text_value = "\n".join(lines).strip()

    try:
        data = json.loads(text_value)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        pass

    # Fallback: extract the outermost JSON object.
    start = text_value.find("{")
    end = text_value.rfind("}")

    if start == -1 or end <= start:
        return None

    try:
        data = json.loads(text_value[start:end + 1])
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


def _build_prompt(
    subject: str,
    chapter: str,
    count: int,
    question_style: str = "normal",
    ncert_reference: str = "",
) -> str:
    from app.services.ai_question_optimizer_v2 import build_optimized_prompt
    return build_optimized_prompt(subject, chapter, count, question_style, ncert_reference)


async def _load_existing_sets(
    session,
    *,
    subject: str,
    chapter: str,
) -> tuple[set[str], set[str]]:
    result = await session.execute(
        text(
            """
            SELECT
                question_hash,
                question_text
            FROM question_bank
            WHERE subject = :subject
              AND chapter = :chapter
            """
        ),
        {
            "subject": subject,
            "chapter": chapter,
        },
    )

    hashes: set[str] = set()
    question_texts: set[str] = set()

    for row in result.fetchall():
        hashes.add(str(row[0]))

        normalized_question = _clean(row[1]).casefold()
        if normalized_question:
            question_texts.add(normalized_question)

    return hashes, question_texts


async def _insert_if_unique(
    session,
    *,
    subject: str,
    chapter: str,
    item: dict,
) -> bool:
    # QUARANTINE_ZERO_ERROR_GATE_V1: Route ALL /aiquestions directly into quarantine_question_bank!
    import json as _qjson
    from datetime import datetime as _qdt, timezone as _qtz

    question_text = _clean(item["question_text"])
    option_a = _clean(item["option_a"])
    option_b = _clean(item["option_b"])
    option_c = _clean(item["option_c"])
    option_d = _clean(item["option_d"])
    correct_option = _clean(item["correct_option"]).upper()[:1] or "A"
    explanation = _clean(item.get("explanation"))

    if not question_text or not all((option_a, option_b, option_c, option_d)):
        return False

    question_hash = _question_hash(
        question_text,
        option_a,
        option_b,
        option_c,
        option_d,
        correct_option,
    )

    # Ensure quarantine table exists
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

    # Dedup against BOTH live question_bank AND quarantine_question_bank
    dup_live = await session.execute(
        text("SELECT 1 FROM question_bank WHERE question_hash = :qh OR LOWER(TRIM(question_text)) = LOWER(TRIM(:qt)) LIMIT 1"),
        {"qh": question_hash, "qt": question_text},
    )
    if dup_live.first():
        return False

    dup_quar = await session.execute(
        text("SELECT 1 FROM quarantine_question_bank WHERE LOWER(TRIM(question_text)) = LOWER(TRIM(:qt)) LIMIT 1"),
        {"qt": question_text},
    )
    if dup_quar.first():
        return False

    now_iso = _qdt.now(_qtz.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    opts_json = _qjson.dumps([option_a, option_b, option_c, option_d], ensure_ascii=False)
    raw_meta = {
        "subject": subject,
        "chapter": chapter,
        "topic": _clean(item.get("topic")) or chapter,
        "difficulty": (_clean(item.get("difficulty")) or "medium").lower(),
        "exam_type": (_clean(item.get("exam_type")) or "NEET").upper(),
        "question_format": _clean(item.get("question_format")) or "MCQ",
        "source": _clean(item.get("source")) or "aiquestions_quarantine",
        "question_hash": question_hash,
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
                0,
                :subject,
                :chapter,
                :question_text,
                :options_json,
                :correct_option,
                :explanation,
                :raw_row_json,
                'aiquestions_awaiting_double_check',
                '',
                'quarantined',
                0,
                0,
                :created_at,
                :updated_at
            )
            """
        ),
        {
            "subject": subject,
            "chapter": chapter,
            "question_text": question_text,
            "options_json": opts_json,
            "correct_option": correct_option,
            "explanation": explanation,
            "raw_row_json": _qjson.dumps(raw_meta, ensure_ascii=False),
            "created_at": now_iso,
            "updated_at": now_iso,
        },
    )
    return True


async def _generate_batch(
    *,
    subject: str,
    chapter: str,
    count: int,
    question_style: str = "normal",
    ncert_reference: str = "",
) -> str:
    from app.services.ai_question_optimizer_v2 import generate_batch_v2
    return await generate_batch_v2(
        subject=subject,
        chapter=chapter,
        count=count,
        question_style=question_style,
        ncert_reference=ncert_reference,
    )



async def _verify_candidates(
    subject: str,
    chapter: str,
    candidates: list,
    question_style: str = "normal",
    ncert_reference: str = "",
) -> list:
    """Two-stage hybrid verifier: zero-token structural/chapter gate + compact index-only LLM audit."""
    from app.services.ai_question_optimizer_v2 import verify_candidates_hybrid
    return await verify_candidates_hybrid(
        subject=subject,
        chapter=chapter,
        candidates=candidates,
        question_style=question_style,
        ncert_reference=ncert_reference,
    )



async def _process_job(job_id: int) -> None:
    # Mark running.
    async with SessionLocal() as session:
        await mark_job_running(session, job_id)
        await session.commit()

    attempts = 0
    target = TARGET_DEFAULT
    provider_unavailable_attempts = 0
    unproductive_attempts = 0
    temporary_error_attempts = 0
    ncert_reference = None

    while True:
        if unproductive_attempts >= MAX_UNPRODUCTIVE_ATTEMPTS:
            await _fail_library_job(
                job_id,
                "Stopped after 5 consecutive batches produced no new "
                "verified questions. Review generation logs and NCERT "
                "reference before retrying.",
            )
            return

        if not _groq_keys_available():
            await _fail_library_job(
                job_id,
                "No Groq API keys are currently available; all configured "
                "keys may be cooling down. Retry after cooldowns expire.",
            )
            return

        async with SessionLocal() as session:
            job = await get_generation_job(session, job_id)

            if not job:
                logger.warning("Library generation job %s disappeared", job_id)
                return

            subject = str(job["subject"]).strip()
            chapter = str(job["chapter"]).strip()
            question_style = str(job.get("question_style") or "normal")
            target = int(job["target_count"] or TARGET_DEFAULT)
            accepted = int(job["accepted_count"] or 0)

            if job["status"] in {"completed", "cancelled", "failed"}:
                return

            if ncert_reference is None:
                try:
                    ncert_reference = _load_ncert_reference(subject, chapter)
                except (FileNotFoundError, ValueError, UnicodeError) as exc:
                    await mark_job_failed(session, job_id=job_id, error=str(exc))
                    await session.commit()
                    logger.error("Library job %s blocked: %s", job_id, exc)
                    return

            if accepted >= target:
                await mark_job_completed(session, job_id, accepted)
                await session.commit()
                logger.info(
                    "Library generation job %s already complete: %s/%s",
                    job_id,
                    accepted,
                    target,
                )
                return

            existing_hashes, existing_question_texts = (
                await _load_existing_sets(
                    session,
                    subject=subject,
                    chapter=chapter,
                )
            )

        # Only new questions are counted.
        remaining = target - accepted
        request_count = min(BATCH_SIZE, remaining)

        attempts += 1

        if attempts > max(50, target * MAX_ATTEMPTS_MULTIPLIER):
            async with SessionLocal() as session:
                await mark_job_failed(
                    session,
                    job_id=job_id,
                    error=(
                        "Generation stopped after too many attempts. "
                        f"Accepted {accepted}/{target} unique questions."
                    ),
                )
                await session.commit()

            logger.error(
                "Library generation job %s exhausted attempts (%s/%s)",
                job_id,
                accepted,
                target,
            )
            return

        try:
            raw = await _generate_batch(
                subject=subject,
                chapter=chapter,
                count=request_count,
                question_style=question_style,
                ncert_reference=ncert_reference,
            )

            data = _extract_json(raw)

            if not data:
                raw_text = raw if isinstance(raw, str) else ""
                logger.warning(
                    "Job %s: AI returned invalid JSON on attempt %s "
                    "(response_chars=%s, starts_with_fence=%s, "
                    "has_open_brace=%s, has_close_brace=%s)",
                    job_id,
                    attempts,
                    len(raw_text),
                    raw_text.lstrip().startswith("```"),
                    "{" in raw_text,
                    "}" in raw_text,
                )
                unproductive_attempts += 1
                await asyncio.sleep(4.0)
                continue

            candidates = data.get("questions")

            if not isinstance(candidates, list):
                logger.warning(
                    "Job %s: JSON has no questions list on attempt %s",
                    job_id,
                    attempts,
                )
                unproductive_attempts += 1
                await asyncio.sleep(4.0)
                continue

            candidates = await _verify_candidates(
                subject,
                chapter,
                candidates,
                question_style=question_style,
                ncert_reference=ncert_reference,
            )
            async with SessionLocal() as status_session:
                current_job = await get_generation_job(status_session, job_id)
                if not current_job or current_job.get("status") == "cancelled":
                    logger.info("Library generation job %s cancelled before insert", job_id)
                    return
            # A completed generation + review cycle proves provider recovery.
            provider_unavailable_attempts = 0
            if not candidates:
                logger.warning(
                    "Job %s: all candidates rejected by independent review.",
                    job_id,
                )
                unproductive_attempts += 1
                await asyncio.sleep(4.0)
                continue

            batch_seen_hashes: set[str] = set()
            batch_seen_questions: set[str] = set()
            inserted = 0

            async with SessionLocal() as session:
                for item in candidates:
                    # Balance answer positions across groups of four accepted questions.
                    # Shuffle before hashing/inserting so the stored key matches the options.
                    desired_letter = _desired_correct_letter(job_id, accepted + inserted)
                    item = _shuffle_options_and_answer(item, desired_letter)

                    question_text = _clean(item["question_text"])
                    normalized_question = question_text.casefold()

                    question_hash = _question_hash(
                        question_text,
                        _clean(item["option_a"]),
                        _clean(item["option_b"]),
                        _clean(item["option_c"]),
                        _clean(item["option_d"]),
                        _clean(item["correct_option"]).upper(),
                    )

                    # Strong exact duplicate protection:
                    # full MCQ hash + normalized question text.
                    if question_hash in existing_hashes:
                        continue

                    if question_hash in batch_seen_hashes:
                        continue

                    if normalized_question in existing_question_texts:
                        continue

                    if normalized_question in batch_seen_questions:
                        continue

                    # Conservative near-duplicate guard: reject very similar
                    # stems within the current batch (no extra LLM call).
                    tokens = set(re.findall(r"[a-z0-9]+", normalized_question))
                    if tokens:
                        duplicate = False
                        for prior in existing_question_texts | batch_seen_questions:
                            prior_tokens = set(re.findall(r"[a-z0-9]+", prior))
                            if prior_tokens:
                                overlap = len(tokens & prior_tokens) / max(1, len(tokens | prior_tokens))
                                if overlap >= 0.88:
                                    duplicate = True
                                    break
                        if duplicate:
                            continue

                    inserted_ok = await _insert_if_unique(
                        session,
                        subject=subject,
                        chapter=chapter,
                        item=item,
                    )

                    if not inserted_ok:
                        continue

                    batch_seen_hashes.add(question_hash)
                    batch_seen_questions.add(normalized_question)
                    existing_hashes.add(question_hash)
                    existing_question_texts.add(normalized_question)

                    inserted += 1

                await session.commit()

                if inserted:
                    job = await get_generation_job(session, job_id)
                    current_accepted = (
                        int(job["accepted_count"] or 0)
                        if job
                        else accepted
                    )

                    new_total = current_accepted + inserted

                    if new_total >= target:
                        await update_job_progress(
                            session,
                            job_id=job_id,
                            accepted_count=target,
                        )
                        await mark_job_completed(session, job_id, target)
                    else:
                        await update_job_progress(
                            session,
                            job_id=job_id,
                            accepted_count=new_total,
                        )

                    await session.commit()

            logger.info(
                "Library generation job %s: +%s accepted, attempt=%s",
                job_id,
                inserted,
                attempts,
            )

            if inserted:
                unproductive_attempts = 0
            else:
                unproductive_attempts += 1

            # Give the event loop a tiny breathing window.
            await asyncio.sleep(0.2)

        except GroqUnavailableError as exc:
            if not _groq_keys_available():
                await _fail_library_job(
                    job_id,
                    "Groq provider unavailable and no configured keys are "
                    f"currently usable: {type(exc).__name__}: {exc}",
                )
                return

            provider_unavailable_attempts += 1
            max_provider_retries = 2
            if provider_unavailable_attempts <= max_provider_retries:
                delay = min(30, 3 * (2 ** (provider_unavailable_attempts - 1)))
                logger.warning(
                    "Library generation job %s: AI provider unavailable "
                    "(%s/%s); retrying in %ss: %s",
                    job_id,
                    provider_unavailable_attempts,
                    max_provider_retries,
                    delay,
                    exc,
                )
                await asyncio.sleep(delay)
                continue

            message = (
                "AI provider remained unavailable after "
                f"{max_provider_retries} retries: {type(exc).__name__}: {exc}"
            )
            async with SessionLocal() as session:
                await mark_job_failed(
                    session,
                    job_id=job_id,
                    error=message,
                )
                await session.commit()
            logger.error(
                "Library generation job %s stopped after provider retries: %s",
                job_id,
                message,
            )
            return
        except Exception as exc:
            temporary_error_attempts += 1
            logger.exception(
                "Library generation job %s failed temporarily "
                "(attempt %s/3): %s",
                job_id,
                temporary_error_attempts,
                exc,
            )

            if temporary_error_attempts > 2:
                await _fail_library_job(
                    job_id,
                    "Stopped after 2 retries for temporary errors: "
                    f"{type(exc).__name__}: {exc}",
                )
                return

            await asyncio.sleep(2 * temporary_error_attempts)


async def _worker_loop() -> None:
    global _WORKER_STOP

    _WORKER_STOP = False

    async with SessionLocal() as session:
        await ensure_library_generation_table(session)
        await recover_interrupted_jobs(session)
        await session.commit()

    logger.info("Library generation worker started")

    while not _WORKER_STOP:
        try:
            async with SessionLocal() as session:
                await ensure_library_generation_table(session)

                result = await session.execute(
                    text(
                        """
                        SELECT id
                        FROM library_generation_jobs
                        WHERE status = 'queued'
                        ORDER BY id ASC
                        LIMIT 1
                        """
                    )
                )

                row = result.first()

            if not row:
                await asyncio.sleep(2)
                continue

            job_id = int(row[0])

            logger.info(
                "Library generation worker picked job %s",
                job_id,
            )

            await _process_job(job_id)

        except asyncio.CancelledError:
            logger.info("Library generation worker cancelled")
            raise

        except Exception:
            logger.exception(
                "Library generation worker loop error"
            )
            await asyncio.sleep(3)

    logger.info("Library generation worker stopped")


def start_library_generation_worker() -> asyncio.Task:
    global _WORKER_TASK

    if (
        _WORKER_TASK is not None
        and not _WORKER_TASK.done()
    ):
        return _WORKER_TASK

    _WORKER_TASK = asyncio.create_task(
        _worker_loop(),
        name="library-generation-worker",
    )

    return _WORKER_TASK


async def stop_library_generation_worker() -> None:
    global _WORKER_STOP, _WORKER_TASK

    _WORKER_STOP = True

    if _WORKER_TASK is None:
        return

    _WORKER_TASK.cancel()

    try:
        await _WORKER_TASK
    except asyncio.CancelledError:
        pass

    _WORKER_TASK = None
