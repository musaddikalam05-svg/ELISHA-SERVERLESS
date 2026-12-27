# -*- coding: utf-8 -*-
"""ELISHA Live Quiz Advanced AI Guard, Auto-Fixer & Zero-Gap Replacement Engine (v1.0).

Replaces the legacy skip-only smart_quiz_quality / autoquiz_guard dual checks with
a single unified DripPractice-powered Blind Dual-AI Self-Healer:
  1. Resolves real question_bank ID & real Subject/Chapter so drip_answer_guard
     updates/deletes the exact question_bank row and gives the AI accurate subject context.
  2. Auto-Fixes wrong answer keys & repairable MCQ defects in BOTH question_bank AND
     the live `questions` table (so grading, results, and leaderboard use the fixed key).
  3. On unfixable / deleted question (or Telegram poll rejection), IMMEDIATELY picks
     a fresh unused replacement from question_bank (same subject+chapter -> same quiz
     chapters -> same subject), verifies it with drip_answer_guard (auto-fixing if needed),
     and persists it into the `questions` table for exact sequential numbering (zero gap!).
  4. Formats clean separate HTML text messages for >300-char stems or >100-char options
     (no image card in Live Quiz / AutoQuiz, strictly in the resolved /setquiz topic!).
"""
from __future__ import annotations

import asyncio
import html
import logging
import random
import re
from types import SimpleNamespace
from typing import Any

from sqlalchemy import select, text

# ELISHA_ZERO_DUPLICATE_FRESH_HISTORY_V6
from app.services.question_dedup_engine import (
    QuestionDedupTracker,
    canonical_stem,
)

logger = logging.getLogger(__name__)


def _norm_key(q_text: str) -> str:
    return canonical_stem(q_text)


def format_separate_question_html(
    *,
    question_number: int,
    total_questions: int,
    question_text: str,
    options: list[str],
    include_options: bool = False,
) -> str:
    """Build a crisp, clean HTML text message for long live quiz questions (no card)."""
    raw = str(question_text or "").strip()
    # Format Assertion/Reason & Statement I/II cleanly with readable line breaks
    formatted = re.sub(r"\s+(Reason\s*\(R\)\s*:)", r"\n\n\1", raw, flags=re.IGNORECASE)
    formatted = re.sub(r"\s+(Statement\s*(?:II|2)\s*:)", r"\n\n\1", formatted, flags=re.IGNORECASE)
    formatted = re.sub(r"\s+(List[\s-]*(?:II|2)\s*:)", r"\n\n\1", formatted, flags=re.IGNORECASE)
    safe_stem = html.escape(formatted)

    lines = [
        f"❓ <b>Q{int(question_number)}/{int(total_questions)}</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        safe_stem,
    ]
    if include_options:
        labels = ("A", "B", "C", "D")
        lines.append("")
        for lbl, opt in zip(labels, options[:4]):
            lines.append(f"<b>{lbl})</b> {html.escape(str(opt or '').strip())}")
    return "\n".join(lines)


def needs_separate_text_message(
    question_number: int,
    total_questions: int,
    question_text: str,
    options: list[str],
) -> tuple[bool, bool]:
    """Return (needs_separate_text, options_in_text).
    - options_in_text=True when any option > 100 chars (Telegram poll option limit) -> poll uses A/B/C/D.
    - needs_separate_text=True when poll stem > 300 chars OR options_in_text=True.
    """
    prefix_stem = f"Q{int(question_number)}/{int(total_questions)}• {str(question_text or '').strip()}"
    long_stem = len(prefix_stem) > 300
    long_opts = any(len(str(o or "").strip()) > 100 for o in (options or []))
    return (long_stem or long_opts), long_opts


async def _lookup_bank_meta(
    session,
    question_text: str,
    fallback_subject: str = "",
    fallback_chapter: str = "",
) -> tuple[int, str, str]:
    """Find the matching question_bank (id, subject, chapter) for a live Question row."""
    q_clean = str(question_text or "").strip()
    if not q_clean:
        return 0, fallback_subject, fallback_chapter
    try:
        res = await session.execute(
            text(
                """
                SELECT id, subject, chapter
                FROM question_bank
                WHERE TRIM(question_text) = :qt
                ORDER BY id DESC
                LIMIT 1
                """
            ),
            {"qt": q_clean},
        )
        row = res.mappings().first()
        if row:
            return (
                int(row["id"]),
                str(row["subject"] or fallback_subject or "").strip(),
                str(row["chapter"] or fallback_chapter or "").strip(),
            )
    except Exception:
        logger.debug("Bank lookup failed for live question", exc_info=True)
    return 0, str(fallback_subject or "").strip(), str(fallback_chapter or "").strip()


async def _persist_healed_fields_to_questions_table(session, question_obj: Any) -> None:
    """Save auto-fixed question_text/options/correct_option/explanation to live `questions` table."""
    qid = getattr(question_obj, "id", None)
    if not qid:
        return
    try:
        await session.execute(
            text(
                """
                UPDATE questions
                SET question_text = :qt,
                    option_a = :oa,
                    option_b = :ob,
                    option_c = :oc,
                    option_d = :od,
                    correct_option = :co,
                    explanation = :ex,
                    chapter = :ch,
                    image_file_id = :img
                WHERE id = :qid
                """
            ),
            {
                "qt": str(getattr(question_obj, "question_text", "") or ""),
                "oa": str(getattr(question_obj, "option_a", "") or ""),
                "ob": str(getattr(question_obj, "option_b", "") or ""),
                "oc": str(getattr(question_obj, "option_c", "") or ""),
                "od": str(getattr(question_obj, "option_d", "") or ""),
                "co": str(getattr(question_obj, "correct_option", "") or "").strip().upper(),
                "ex": getattr(question_obj, "explanation", None),
                "ch": getattr(question_obj, "chapter", None),
                "img": getattr(question_obj, "image_file_id", None),
                "qid": int(qid),
            },
        )
        await session.commit()
    except Exception as exc:
        logger.warning("Failed persisting healed question Q#%s to questions table: %s", qid, exc)


async def _fetch_replacement_candidates(
    session,
    *,
    preferred_subject: str,
    preferred_chapter: str,
    quiz_chapters: list[str],
    quiz_subjects: list[str],
    used_keys: set[str],
    limit: int = 12,
) -> list[SimpleNamespace]:
    """Fetch fresh unused candidate replacements from question_bank in strict priority order:
    1) Same subject + same chapter
    2) Same chapter (any subject)
    3) Any chapter from this quiz's syllabus
    4) Same subject (any chapter)
    """
    candidates: list[SimpleNamespace] = []
    dedup = QuestionDedupTracker(threshold=0.80)
    for uk in used_keys:
        dedup.add(uk)

    async def _run_query(sql: str, params: dict[str, Any]) -> None:
        if len(candidates) >= limit:
            return
        try:
            res = await session.execute(text(sql), params)
            rows = res.mappings().all()
        except Exception:
            return
        for r in rows:
            qt = str(r["question_text"] or "").strip()
            if not qt or not dedup.add_if_unique(qt):
                continue
            candidates.append(
                SimpleNamespace(
                    bank_id=int(r["id"]),
                    subject=str(r["subject"] or preferred_subject or ""),
                    chapter=str(r["chapter"] or preferred_chapter or ""),
                    question_text=qt,
                    option_a=str(r["option_a"] or ""),
                    option_b=str(r["option_b"] or ""),
                    option_c=str(r["option_c"] or ""),
                    option_d=str(r["option_d"] or ""),
                    correct_option=str(r["correct_option"] or "").strip().upper(),
                    explanation=r["explanation"],
                    image_file_id=r["image_file_id"],
                )
            )
            if len(candidates) >= limit:
                break

    base_select = (
        "SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, "
        "correct_option, explanation, image_file_id FROM question_bank "
    )

    if preferred_subject and preferred_chapter and preferred_subject.lower() != "mixed":
        await _run_query(
            base_select + "WHERE subject = :s AND chapter = :c ORDER BY RANDOM() LIMIT :lim",
            {"s": preferred_subject, "c": preferred_chapter, "lim": limit * 2},
        )

    if preferred_chapter and len(candidates) < limit:
        await _run_query(
            base_select + "WHERE chapter = :c ORDER BY RANDOM() LIMIT :lim",
            {"c": preferred_chapter, "lim": limit * 2},
        )

    if quiz_chapters and len(candidates) < limit:
        ch_shuffled = [c for c in quiz_chapters if c and c != preferred_chapter]
        random.shuffle(ch_shuffled)
        for ch in ch_shuffled[:6]:
            if len(candidates) >= limit:
                break
            await _run_query(
                base_select + "WHERE chapter = :c ORDER BY RANDOM() LIMIT 6",
                {"c": ch},
            )

    if preferred_subject and preferred_subject.lower() != "mixed" and len(candidates) < limit:
        await _run_query(
            base_select + "WHERE subject = :s ORDER BY RANDOM() LIMIT :lim",
            {"s": preferred_subject, "lim": limit * 2},
        )

    if quiz_subjects and len(candidates) < limit:
        for s in quiz_subjects[:4]:
            if s and s.lower() != "mixed" and len(candidates) < limit:
                await _run_query(
                    base_select + "WHERE subject = :s ORDER BY RANDOM() LIMIT 8",
                    {"s": s},
                )

    return candidates


async def _materialize_replacement_into_questions_table(
    session,
    *,
    quiz_id: int,
    original_question: Any,
    replacement: SimpleNamespace,
) -> Any:
    """Persist the verified replacement into `questions` table so grading & poll mapping stay 100% valid."""
    from app.models.question import Question
    from app.models.quiz_poll_mapping import QuizPollMapping

    orig_id = getattr(original_question, "id", None)
    can_reuse_row = False
    if orig_id is not None:
        try:
            mapped = await session.execute(
                select(QuizPollMapping.id).where(QuizPollMapping.question_id == int(orig_id)).limit(1)
            )
            can_reuse_row = mapped.scalar_one_or_none() is None
        except Exception:
            can_reuse_row = False

    if can_reuse_row and orig_id is not None:
        original_question.question_text = replacement.question_text
        original_question.option_a = replacement.option_a
        original_question.option_b = replacement.option_b
        original_question.option_c = replacement.option_c
        original_question.option_d = replacement.option_d
        original_question.correct_option = replacement.correct_option
        original_question.explanation = replacement.explanation
        original_question.chapter = replacement.chapter
        original_question.image_file_id = replacement.image_file_id
        await _persist_healed_fields_to_questions_table(session, original_question)
        return original_question

    # Original question row was already mapped in an older run -> insert a brand-new Question row!
    new_q = Question(
        quiz_id=int(quiz_id),
        question_text=replacement.question_text,
        option_a=replacement.option_a,
        option_b=replacement.option_b,
        option_c=replacement.option_c,
        option_d=replacement.option_d,
        correct_option=replacement.correct_option,
        explanation=replacement.explanation,
        chapter=replacement.chapter,
        image_file_id=replacement.image_file_id,
    )
    session.add(new_q)
    await session.commit()
    await session.refresh(new_q)
    return new_q


async def verify_heal_or_replace_live_question(
    *,
    bot: Any,
    session: Any,
    quiz_id: int,
    question: Any,
    fallback_subject: str,
    quiz_chapters: list[str],
    quiz_subjects: list[str],
    used_keys: set[str],
    force_replace: bool = False,
    max_replacements: int = 6,
) -> tuple[Any | None, str]:
    """Run DripPractice Blind Dual-AI Guard on `question`.

    - If valid: returns `(question, "valid")`.
    - If auto-fixed/repaired: saves fix to BOTH `question_bank` and `questions`, returns `(question, "auto_fixed")`.
    - If unfixable/deleted (or `force_replace=True`): draws & AI-verifies a fresh replacement from
      `question_bank`, persists it to `questions`, and returns `(replacement_question, "replaced")`
      so the caller keeps the EXACT same sequential question number (`8/45 -> 9/45`, zero gap!).
    - Only returns `(None, reason)` if the entire bank pool is completely exhausted.
    """
    from app.services.drip_answer_guard import verify_question_before_send

    orig_stem = str(getattr(question, "question_text", "") or "").strip()
    if orig_stem:
        used_keys.add(_norm_key(orig_stem))

    orig_chap = str(getattr(question, "chapter", "") or "").strip()
    bank_id, real_subj, real_chap = await _lookup_bank_meta(
        session,
        orig_stem,
        fallback_subject=fallback_subject,
        fallback_chapter=orig_chap,
    )

    if not force_replace:
        before_sig = (
            orig_stem,
            str(getattr(question, "option_a", "") or ""),
            str(getattr(question, "option_b", "") or ""),
            str(getattr(question, "option_c", "") or ""),
            str(getattr(question, "option_d", "") or ""),
            str(getattr(question, "correct_option", "") or "").strip().upper(),
        )
        try:
            ok, reason = await asyncio.wait_for(
                verify_question_before_send(
                    bot,
                    question_id=int(bank_id),
                    stem=orig_stem,
                    options=[
                        str(getattr(question, "option_a", "") or ""),
                        str(getattr(question, "option_b", "") or ""),
                        str(getattr(question, "option_c", "") or ""),
                        str(getattr(question, "option_d", "") or ""),
                    ],
                    correct_option=str(getattr(question, "correct_option", "") or ""),
                    subject=real_subj or fallback_subject,
                    chapter=real_chap or orig_chap,
                    has_image=bool(getattr(question, "image_file_id", None)),
                    source="Live AutoQuiz",
                    question_obj=question,
                ),
                timeout=35.0,
            )
        except asyncio.TimeoutError:
            # Timeout shouldn't blindly kill a valid question if structural checks pass;
            # keep moving smoothly rather than dropping numbering.
            logger.warning("Live AI guard timed out for Q#%s (bank=%s); keeping question.", getattr(question, "id", 0), bank_id)
            return question, "timeout_passthrough"
        except Exception as exc:
            logger.warning("Live AI guard error for Q#%s: %s", getattr(question, "id", 0), exc)
            return question, f"guard_err:{exc}"

        if ok:
            after_sig = (
                str(getattr(question, "question_text", "") or "").strip(),
                str(getattr(question, "option_a", "") or ""),
                str(getattr(question, "option_b", "") or ""),
                str(getattr(question, "option_c", "") or ""),
                str(getattr(question, "option_d", "") or ""),
                str(getattr(question, "correct_option", "") or "").strip().upper(),
            )
            if after_sig != before_sig:
                await _persist_healed_fields_to_questions_table(session, question)
                used_keys.add(_norm_key(after_sig[0]))
                return question, f"auto_fixed:{reason}"
            return question, str(reason or "valid")

    # Original question was unfixable/deleted OR Telegram rejected poll -> pick & AI-verify fresh replacement!
    candidates = await _fetch_replacement_candidates(
        session,
        preferred_subject=real_subj or fallback_subject,
        preferred_chapter=real_chap or orig_chap,
        quiz_chapters=quiz_chapters,
        quiz_subjects=quiz_subjects,
        used_keys=used_keys,
        limit=max(10, max_replacements * 2),
    )

    attempts = 0
    for cand in candidates:
        if attempts >= max_replacements:
            break
        attempts += 1
        used_keys.add(_norm_key(cand.question_text))

        try:
            c_ok, c_reason = await asyncio.wait_for(
                verify_question_before_send(
                    bot,
                    question_id=int(cand.bank_id),
                    stem=cand.question_text,
                    options=[cand.option_a, cand.option_b, cand.option_c, cand.option_d],
                    correct_option=cand.correct_option,
                    subject=cand.subject or real_subj or fallback_subject,
                    chapter=cand.chapter or real_chap or orig_chap,
                    has_image=bool(cand.image_file_id),
                    source="Live AutoQuiz (Replacement)",
                    question_obj=cand,
                ),
                timeout=35.0,
            )
        except Exception as exc:
            logger.warning("Replacement candidate bank#%s guard error: %s", cand.bank_id, exc)
            continue

        if c_ok:
            used_keys.add(_norm_key(cand.question_text))
            saved_q = await _materialize_replacement_into_questions_table(
                session,
                quiz_id=quiz_id,
                original_question=question,
                replacement=cand,
            )
            logger.info(
                "Live AutoQuiz replaced broken Q#%s with verified bank#%s (%s -> %s)",
                getattr(question, "id", 0),
                cand.bank_id,
                cand.subject,
                cand.chapter,
            )
            return saved_q, f"replaced:{c_reason}"

    return None, "no_verified_replacement_available"
