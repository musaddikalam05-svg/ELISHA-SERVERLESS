# -*- coding: utf-8 -*-
"""ELISHA Smart AutoQuiz Question Selector & Zero-Duplicate AI Self-Healer (v6.0)."""
from __future__ import annotations

import asyncio
from collections import defaultdict
import logging
import random
from types import SimpleNamespace
from typing import Any

from sqlalchemy import text

from app.services.question_dedup_engine import (
    QuestionDedupTracker,
    canonical_stem,
    load_recent_history_for_chat,
    record_used_questions_for_chat,
)

logger = logging.getLogger(__name__)

DIFF_WEIGHTS: dict[str, float] = {"easy": 0.30, "medium": 0.45, "hard": 0.25}
DIFF_ORDER: tuple[str, ...] = ("easy", "medium", "hard")


def _norm_diff(raw: Any) -> str:
    val = str(raw or "").strip().lower()
    if val in ("easy", "e", "basic", "1"):
        return "easy"
    if val in ("hard", "h", "tough", "difficult", "3"):
        return "hard"
    return "medium"


def _compute_diff_targets(total: int) -> dict[str, int]:
    total = max(1, int(total))
    t_easy = round(total * DIFF_WEIGHTS["easy"])
    t_hard = round(total * DIFF_WEIGHTS["hard"])
    if total >= 3:
        t_easy = max(1, t_easy)
        t_hard = max(1, t_hard)
    t_med = max(0, total - t_easy - t_hard)
    while t_easy + t_med + t_hard > total:
        if t_med > 0:
            t_med -= 1
        elif t_easy > t_hard:
            t_easy -= 1
        else:
            t_hard -= 1
    while t_easy + t_med + t_hard < total:
        t_med += 1
    return {"easy": t_easy, "medium": t_med, "hard": t_hard}


def _interleave_combinations_by_subject(combinations: list[tuple[str, str]]) -> list[tuple[str, str]]:
    by_subj: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for s, c in combinations:
        by_subj[s].append((s, c))
    subjs = list(by_subj.keys())
    random.shuffle(subjs)
    for s in subjs:
        random.shuffle(by_subj[s])
    out: list[tuple[str, str]] = []
    while any(by_subj[s] for s in subjs):
        for s in subjs:
            if by_subj[s]:
                out.append(by_subj[s].pop(0))
    return out


def _smart_order_selected(questions: list[SimpleNamespace]) -> list[SimpleNamespace]:
    if len(questions) <= 2:
        return list(questions)
    buckets: dict[str, list[SimpleNamespace]] = {"easy": [], "medium": [], "hard": []}
    for q in questions:
        buckets[_norm_diff(getattr(q, "difficulty", "medium"))].append(q)
    for d in DIFF_ORDER:
        random.shuffle(buckets[d])

    staged: list[SimpleNamespace] = []
    warm_n = max(1, len(questions) // 5)
    for _ in range(warm_n):
        if buckets["easy"]:
            staged.append(buckets["easy"].pop())
        elif buckets["medium"]:
            staged.append(buckets["medium"].pop())
        elif buckets["hard"]:
            staged.append(buckets["hard"].pop())

    rem_pool: list[SimpleNamespace] = []
    while buckets["easy"] or buckets["medium"] or buckets["hard"]:
        for tier in ("medium", "hard", "medium", "easy"):
            if buckets[tier]:
                rem_pool.append(buckets[tier].pop())
    staged.extend(rem_pool)

    ordered: list[SimpleNamespace] = []
    pending = list(staged)
    last_ch = None
    while pending:
        pick_idx = 0
        if last_ch is not None:
            for idx, q in enumerate(pending):
                ch = str(getattr(q, "chapter", "") or "").casefold()
                if ch != last_ch:
                    pick_idx = idx
                    break
        chosen = pending.pop(pick_idx)
        ordered.append(chosen)
        last_ch = str(getattr(chosen, "chapter", "") or "").casefold()
    return ordered


async def _fetch_chapter_candidates(
    session_factory, subject: str, chapter: str, limit: int
) -> list[SimpleNamespace]:
    async with session_factory() as session:
        result = await session.execute(
            text(
                """
                SELECT id, subject, chapter, question_text,
                       option_a, option_b, option_c, option_d,
                       correct_option, explanation, image_file_id, difficulty
                FROM question_bank
                WHERE subject = :subject AND chapter = :chapter
                ORDER BY RANDOM()
                LIMIT :limit
                """
            ),
            {"subject": subject, "chapter": chapter, "limit": int(limit)},
        )
        rows = result.mappings().all()

    return [
        SimpleNamespace(
            id=int(r["id"]),
            subject=str(r["subject"] or subject),
            chapter=str(r["chapter"] or chapter),
            question_text=str(r["question_text"] or ""),
            option_a=str(r["option_a"] or ""),
            option_b=str(r["option_b"] or ""),
            option_c=str(r["option_c"] or ""),
            option_d=str(r["option_d"] or ""),
            correct_option=str(r["correct_option"] or "").strip().upper(),
            explanation=r["explanation"],
            image_file_id=r["image_file_id"],
            difficulty=_norm_diff(r["difficulty"]),
        )
        for r in rows
    ]


async def smart_pick_and_verify_questions(
    session_factory,
    items: list[dict],
    requested_count: int,
    *,
    bot: Any = None,
    chat_id: int | None = None,
    verify_with_ai: bool = False,
    concurrency: int = 4,
) -> tuple[list[SimpleNamespace], dict[str, Any]]:
    if not items:
        raise RuntimeError("No Subject + Chapter combination is configured.")

    count = max(1, int(requested_count))
    combinations: list[tuple[str, str]] = []
    seen_comb: set[tuple[str, str]] = set()
    for item in items:
        s = str(item.get("subject") or "").strip()
        c = str(item.get("chapter") or "").strip()
        key = (s.casefold(), c.casefold())
        if s and c and key not in seen_comb:
            seen_comb.add(key)
            combinations.append((s, c))

    if not combinations:
        raise RuntimeError("No valid Subject + Chapter combination is configured.")

    combinations = _interleave_combinations_by_subject(combinations)
    recent_history = await load_recent_history_for_chat(session_factory, chat_id)

    per_chap_limit = max(count * 4, 80)
    chapter_fresh: list[dict[str, list[SimpleNamespace]]] = []
    chapter_fallback: list[dict[str, list[SimpleNamespace]]] = []
    pool_dedup = QuestionDedupTracker(threshold=0.80)
    total_available = 0

    for subj, chap in combinations:
        raw_qs = await _fetch_chapter_candidates(session_factory, subj, chap, per_chap_limit)
        bf: dict[str, list[SimpleNamespace]] = {"easy": [], "medium": [], "hard": []}
        bo: dict[str, list[SimpleNamespace]] = {"easy": [], "medium": [], "hard": []}
        for q in raw_qs:
            if not q.question_text.strip():
                continue
            if not pool_dedup.add_if_unique(q.question_text):
                continue
            tier = _norm_diff(q.difficulty)
            if canonical_stem(q.question_text) in recent_history:
                bo[tier].append(q)
            else:
                bf[tier].append(q)
            total_available += 1

        if any(bf.values()) or any(bo.values()):
            for d in DIFF_ORDER:
                random.shuffle(bf[d])
                random.shuffle(bo[d])
            chapter_fresh.append(bf)
            chapter_fallback.append(bo)

    if total_available == 0:
        raise RuntimeError("No Library questions were found for the selected Subject + Chapter combinations.")

    num_active_chaps = len(chapter_fresh)
    diff_targets = _compute_diff_targets(count)
    diff_counts = {"easy": 0, "medium": 0, "hard": 0}
    chap_accepted_counts = [0] * num_active_chaps

    def _chapter_remaining(idx: int) -> int:
        return sum(len(chapter_fresh[idx][d]) + len(chapter_fallback[idx][d]) for d in DIFF_ORDER)

    def _pop_for_chapter(idx: int, preferred_diff: str | None = None) -> SimpleNamespace | None:
        ranked = sorted(
            DIFF_ORDER,
            key=lambda d: (
                1 if (preferred_diff and d == preferred_diff) else 0,
                diff_targets[d] - diff_counts[d],
                len(chapter_fresh[idx][d]),
            ),
            reverse=True,
        )
        for tier in ranked:
            if chapter_fresh[idx][tier]:
                return chapter_fresh[idx][tier].pop()
        for tier in ranked:
            if chapter_fallback[idx][tier]:
                return chapter_fallback[idx][tier].pop()
        return None

    def _pick_next_chapter_idx(preferred_idx: int | None = None) -> int | None:
        if preferred_idx is not None and _chapter_remaining(preferred_idx) > 0:
            return preferred_idx
        candidates = [i for i in range(num_active_chaps) if _chapter_remaining(i) > 0]
        if not candidates:
            return None
        min_acc = min(chap_accepted_counts[i] for i in candidates)
        least = [i for i in candidates if chap_accepted_counts[i] == min_acc]
        return least[0]

    initial_plan: list[int] = []
    if count >= num_active_chaps:
        base, extra = divmod(count, num_active_chaps)
        for i in range(num_active_chaps):
            initial_plan.extend([i] * (base + (1 if i < extra else 0)))
    else:
        initial_plan.extend(range(count))

    verify_fn = None
    if verify_with_ai and bot is not None:
        try:
            from app.services.drip_answer_guard import verify_question_before_send

            verify_fn = verify_question_before_send
        except Exception as exc:
            logger.warning("drip_answer_guard unavailable during AutoQuiz pick: %s", exc)
            verify_fn = None

    sem = asyncio.Semaphore(max(1, int(concurrency)))

    async def _audit_one(ch_idx: int, cand: SimpleNamespace) -> tuple[int, SimpleNamespace, bool, str]:
        if verify_fn is None:
            return ch_idx, cand, True, "skipped_ai"
        async with sem:
            try:
                ok, reason = await verify_fn(
                    bot,
                    question_id=int(cand.id),
                    stem=str(cand.question_text or ""),
                    options=[
                        str(cand.option_a or ""),
                        str(cand.option_b or ""),
                        str(cand.option_c or ""),
                        str(cand.option_d or ""),
                    ],
                    correct_option=str(cand.correct_option or ""),
                    subject=str(cand.subject or ""),
                    chapter=str(cand.chapter or ""),
                    has_image=bool(cand.image_file_id),
                    source="AutoQuiz Daily",
                    question_obj=cand,
                )
                return ch_idx, cand, bool(ok), str(reason or "")
            except Exception as exc:
                logger.warning("AutoQuiz AI guard exception for Q#%s: %s", getattr(cand, "id", 0), exc)
                return ch_idx, cand, True, f"guard_err:{exc}"

    accepted: list[SimpleNamespace] = []
    accepted_dedup = QuestionDedupTracker(threshold=0.80)
    stats: dict[str, Any] = {
        "requested": count,
        "selected": 0,
        "chapters_configured": len(combinations),
        "chapters_available": num_active_chaps,
        "chapters_covered": 0,
        "difficulty": {"easy": 0, "medium": 0, "hard": 0},
        "ai_checked": 0,
        "ai_fixed": 0,
        "ai_deleted_replaced": 0,
        "fresh_count": 0,
    }

    wave_requests: list[tuple[int, SimpleNamespace]] = []
    for ch_idx in initial_plan:
        target_idx = _pick_next_chapter_idx(ch_idx)
        if target_idx is None:
            break
        cand = _pop_for_chapter(target_idx)
        if cand is not None:
            diff_counts[_norm_diff(cand.difficulty)] += 1
            chap_accepted_counts[target_idx] += 1
            wave_requests.append((target_idx, cand))

    max_audit_attempts = max(count * 3, count + 25)
    total_attempts = 0

    while wave_requests and len(accepted) < count and total_attempts < max_audit_attempts:
        total_attempts += len(wave_requests)
        results = await asyncio.gather(*(_audit_one(ci, c) for ci, c in wave_requests))
        wave_requests = []

        replacements_needed: list[tuple[int, str]] = []
        for ch_idx, cand, ok, reason in results:
            d_tier = _norm_diff(cand.difficulty)
            if verify_fn is not None:
                stats["ai_checked"] += 1
            if ok and accepted_dedup.add_if_unique(cand.question_text):
                r_low = reason.lower()
                if "auto_fixed" in r_low or "auto_repaired" in r_low:
                    stats["ai_fixed"] += 1
                if canonical_stem(cand.question_text) not in recent_history:
                    stats["fresh_count"] += 1
                accepted.append(cand)
            else:
                stats["ai_deleted_replaced"] += 1
                diff_counts[d_tier] = max(0, diff_counts[d_tier] - 1)
                chap_accepted_counts[ch_idx] = max(0, chap_accepted_counts[ch_idx] - 1)
                replacements_needed.append((ch_idx, d_tier))

        for pref_ch, pref_diff in replacements_needed:
            if len(accepted) + len(wave_requests) >= count:
                break
            rep_ch = _pick_next_chapter_idx(pref_ch)
            if rep_ch is None:
                break
            rep_cand = _pop_for_chapter(rep_ch, preferred_diff=pref_diff)
            if rep_cand is not None:
                diff_counts[_norm_diff(rep_cand.difficulty)] += 1
                chap_accepted_counts[rep_ch] += 1
                wave_requests.append((rep_ch, rep_cand))

    final_questions = _smart_order_selected(accepted[:count])

    final_diff = {"easy": 0, "medium": 0, "hard": 0}
    covered_chaps: set[tuple[str, str]] = set()
    for q in final_questions:
        final_diff[_norm_diff(getattr(q, "difficulty", "medium"))] += 1
        covered_chaps.add((str(q.subject).casefold(), str(q.chapter).casefold()))

    stats["selected"] = len(final_questions)
    stats["chapters_covered"] = len(covered_chaps)
    stats["difficulty"] = final_diff

    if verify_with_ai and chat_id and final_questions:
        record_used_questions_for_chat(chat_id, [q.question_text for q in final_questions])

    return final_questions, stats
