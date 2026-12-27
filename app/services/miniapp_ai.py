# -*- coding: utf-8 -*-
"""ELISHA Academy Pro v9.0 — AI Deep Explainer & Advanced Multi-Parameter NEET Study Timetable Builder."""
from __future__ import annotations

import asyncio
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import re
from typing import Any
from urllib import request as urllib_request
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]


def _get_groq_keys() -> list[str]:
    keys: list[str] = []
    for kname in ("GROQ_API_KEY", "GROQ_API_KEYS", "GROQ_BACKUP_KEY"):
        val = (os.environ.get(kname) or "").strip()
        if val:
            for part in re.split(r"[,;\s]+", val):
                p = part.strip().strip('"').strip("'")
                if p and p not in keys:
                    keys.append(p)
    env_p = ROOT_DIR / ".env"
    if env_p.is_file():
        try:
            for line in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                if k.strip() in ("GROQ_API_KEY", "GROQ_API_KEYS", "GROQ_BACKUP_KEY"):
                    for part in re.split(r"[,;\s]+", v.strip().strip('"').strip("'")):
                        p = part.strip()
                        if p and p not in keys:
                            keys.append(p)
        except Exception:
            pass
    return keys


def _groq_json_sync(system_prompt: str, user_prompt: str, *, max_tokens: int = 900, timeout_s: float = 14.0) -> dict[str, Any] | None:
    keys = _get_groq_keys()
    if not keys:
        return None
    model = (os.environ.get("GROQ_MODEL") or "llama-3.3-70b-versatile").strip()
    payload = {
        "model": model,
        "temperature": 0.25,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    raw = json.dumps(payload).encode("utf-8")
    for key in keys[:3]:
        req = urllib_request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=raw,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "User-Agent": "ELISHA-Academy-Pro/9.0",
            },
            method="POST",
        )
        try:
            with urllib_request.urlopen(req, timeout=timeout_s) as resp:
                body = json.loads(resp.read().decode("utf-8", errors="replace"))
            txt = str(((body.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
            txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.I).strip()
            parsed = json.loads(txt)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            continue
    return None


def _get_cached_explanation(question_id: int) -> dict[str, Any] | None:
    con = db._connect_app()
    try:
        row = con.execute("SELECT explanation_json FROM ai_explanation_cache WHERE question_id=?", (int(question_id),)).fetchone()
        if row:
            return json.loads(row["explanation_json"])
    except Exception:
        pass
    finally:
        con.close()
    return None


def _save_cached_explanation(question_id: int, exp: dict[str, Any]) -> None:
    con = db._connect_app()
    try:
        con.execute(
            "INSERT INTO ai_explanation_cache (question_id, explanation_json, created_at) VALUES (?, ?, ?) "
            "ON CONFLICT(question_id) DO UPDATE SET explanation_json=excluded.explanation_json",
            (int(question_id), json.dumps(exp, ensure_ascii=False), datetime.now(IST).isoformat(timespec="seconds")),
        )
        con.commit()
    except Exception:
        pass
    finally:
        con.close()


async def explain_mcq_deep(question_id: int) -> dict[str, Any]:
    cached = _get_cached_explanation(question_id)
    if cached:
        return cached

    qcon = db._connect_quiz_ro()
    if qcon is None:
        raise ValueError("Question bank unavailable")
    try:
        row = qcon.execute(
            "SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation "
            "FROM question_bank WHERE id=?",
            (int(question_id),),
        ).fetchone()
        if not row:
            raise ValueError("Question not found")
        q = dict(row)
    finally:
        qcon.close()

    try:
        from app.services.miniapp_ai_guard import get_verified_answer_key
        cor_v, expl_v = get_verified_answer_key(int(question_id), str(q.get("correct_option") or "A"), str(q.get("explanation") or ""))
        q["correct_option"] = cor_v
        if expl_v:
            q["explanation"] = expl_v
    except Exception:
        pass

    sys_p = (
        "You are an expert NEET NCERT faculty. Explain the MCQ clearly and concisely in structured JSON ONLY:\n"
        '{"concept": "short NCERT concept name", '
        '"why_correct": "2-sentence clear explanation of why the correct option is right", '
        '"why_others_wrong": ["Option X: short reason", "Option Y: short reason", "Option Z: short reason"], '
        '"remember": "1 crisp high-yield memory tip / formula for NEET"}'
    )
    usr_p = (
        f"Subject: {q['subject']} | Chapter: {q['chapter']}\n"
        f"Question: {q['question_text']}\n"
        f"A) {q['option_a']}\nB) {q['option_b']}\nC) {q['option_c']}\nD) {q['option_d']}\n"
        f"Correct Option: {q['correct_option']}\n"
        f"Existing Hint: {q.get('explanation') or 'None'}"
    )
    ai = await asyncio.to_thread(_groq_json_sync, sys_p, usr_p, max_tokens=480, timeout_s=11.0)
    if isinstance(ai, dict) and ai.get("why_correct"):
        out = {
            "concept": str(ai.get("concept") or f"{q['subject']} · {q['chapter']}"),
            "why_correct": str(ai.get("why_correct") or q.get("explanation") or ""),
            "why_others_wrong": [str(x) for x in (ai.get("why_others_wrong") or [])][:3],
            "remember": str(ai.get("remember") or "Revise this NCERT line carefully before your next mock."),
            "ai_powered": True,
        }
        _save_cached_explanation(question_id, out)
        return out

    cor = str(q["correct_option"] or "A").strip().upper()
    cor_text = q.get(f"option_{cor.lower()}") or cor
    return {
        "concept": f"{q['subject']} — {q['chapter']}",
        "why_correct": q.get("explanation") or f"Option {cor} ({cor_text}) is the correct NCERT-aligned answer.",
        "why_others_wrong": [
            f"Option {opt}: Does not satisfy the exact NCERT principle tested in {q['chapter']}."
            for opt in ("A", "B", "C", "D")
            if opt != cor
        ],
        "remember": f"Bookmark and revise {q['chapter']} key points for rapid recall.",
        "ai_powered": False,
    }


def _parse_hhmm_to_min(hhmm: str, default_min: int) -> int:
    try:
        h, m = [int(x) for x in str(hhmm or "").strip().split(":", 1)]
        if 0 <= h <= 23 and 0 <= m <= 59:
            return h * 60 + m
    except Exception:
        pass
    return default_min


def _fmt_min_12h(total_min: int) -> str:
    total_min = total_min % (24 * 60)
    h, m = divmod(total_min, 60)
    ampm = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12}:{m:02d} {ampm}"


def _build_rich_fallback_timetable(
    *,
    target_exam: str,
    daily_hours: int,
    wake_time: str,
    sleep_time: str,
    coaching_slot: str,
    weak_subjects: list[str],
    backlogs: str,
    daily_mcq_target: int,
    focus_areas: list[dict[str, Any]],
) -> dict[str, Any]:
    wake_m = _parse_hhmm_to_min(wake_time, 6 * 60)
    sleep_m = _parse_hhmm_to_min(sleep_time, 23 * 60)
    if sleep_m <= wake_m:
        sleep_m = wake_m + 16 * 60

    weak_primary = weak_subjects[0] if weak_subjects else (focus_areas[0]["subject"] if focus_areas else "Physics")
    weak_secondary = weak_subjects[1] if len(weak_subjects) > 1 else "Organic Chemistry"
    weak_ch = focus_areas[0]["chapter"] if focus_areas else (backlogs.split(",")[0].strip() if backlogs else "High-Weightage NCERT Chapter")
    backlog_label = backlogs.strip()[:60] if backlogs.strip() else f"{weak_primary} priority revision"

    t0 = wake_m + 20
    q_bio = max(25, int(daily_mcq_target * 0.35))
    q_phy = max(20, int(daily_mcq_target * 0.30))
    q_chem = max(20, int(daily_mcq_target * 0.25))
    q_err = max(10, daily_mcq_target - q_bio - q_phy - q_chem)

    blocks = [
        {
            "id": "blk_1",
            "time": f"{_fmt_min_12h(t0)} – {_fmt_min_12h(t0 + 90)}",
            "duration_min": 90,
            "subject": "Botany / Zoology",
            "phase": "Morning NCERT Power Slot",
            "task": "Line-by-line NCERT reading + diagram recall + highlight exceptions (peak memory window).",
            "mcq_goal": q_bio,
            "priority": "HIGH",
        },
        {
            "id": "blk_2",
            "time": f"{_fmt_min_12h(t0 + 105)} – {_fmt_min_12h(t0 + 195)}",
            "duration_min": 90,
            "subject": weak_primary,
            "phase": "Concept & Numerical Mastery",
            "task": f"Solve graded examples & PYQs from {weak_ch}; maintain formula + shortcut sheet.",
            "mcq_goal": q_phy,
            "priority": "HIGH",
        },
    ]

    mid_start = t0 + 210
    if coaching_slot and coaching_slot.lower() not in ("none", "self study", ""):
        blocks.append({
            "id": "blk_3",
            "time": coaching_slot,
            "duration_min": 180,
            "subject": "Live Classes / Coaching",
            "phase": "Lectures & Active Notes",
            "task": "Attend batch lectures actively — star every trick/exception for same-day revision.",
            "mcq_goal": 0,
            "priority": "MEDIUM",
        })
        mid_start = max(mid_start + 180, 15 * 60)

    blocks.extend([
        {
            "id": "blk_4",
            "time": f"{_fmt_min_12h(mid_start)} – {_fmt_min_12h(mid_start + 90)}",
            "duration_min": 90,
            "subject": weak_secondary,
            "phase": "Chemistry Reactions & Mechanisms",
            "task": "Named reactions, NCERT trends, inorganic exceptions + timed MCQ drill.",
            "mcq_goal": q_chem,
            "priority": "HIGH",
        },
        {
            "id": "blk_5",
            "time": f"{_fmt_min_12h(mid_start + 105)} – {_fmt_min_12h(mid_start + 165)}",
            "duration_min": 60,
            "subject": "Backlog Attack",
            "phase": "Backlog Clearance",
            "task": f"Dedicated 60-min focused recovery on: {backlog_label}. Never skip this slot.",
            "mcq_goal": 15,
            "priority": "HIGH",
        },
        {
            "id": "blk_6",
            "time": f"{_fmt_min_12h(min(sleep_m - 135, mid_start + 195))} – {_fmt_min_12h(min(sleep_m - 75, mid_start + 255))}",
            "duration_min": 60,
            "subject": "ELISHA Daily Quiz & Mistakes",
            "phase": "Timed Test & Error Vault",
            "task": f"Attempt today's QOTD + Flash Quiz + clear {q_err} questions from your Mistakes Vault.",
            "mcq_goal": q_err,
            "priority": "HIGH",
        },
        {
            "id": "blk_7",
            "time": f"{_fmt_min_12h(sleep_m - 45)} – {_fmt_min_12h(sleep_m - 10)}",
            "duration_min": 35,
            "subject": "Active Recall",
            "phase": "Pre-Sleep Rapid Lock-In",
            "task": "Close books and recall today's formulas, NCERT tables & 5 toughest mistakes before sleep.",
            "mcq_goal": 0,
            "priority": "MEDIUM",
        },
    ])

    weekly_blueprint = [
        {"day": "Mon", "focus": f"{weak_primary} + Botany NCERT", "target": f"{daily_mcq_target} MCQs + 1 Backlog"},
        {"day": "Tue", "focus": f"{weak_secondary} + Zoology NCERT", "target": f"{daily_mcq_target} MCQs + Formula Sheet"},
        {"day": "Wed", "focus": "Physics Numericals + Physical Chem", "target": f"{daily_mcq_target} MCQs + 2 Flash Rounds"},
        {"day": "Thu", "focus": "Botany + Inorganic NCERT Exceptions", "target": f"{daily_mcq_target} MCQs + Mistakes Drill"},
        {"day": "Fri", "focus": "Organic Mechanisms + Zoology Diagrams", "target": f"{daily_mcq_target} MCQs + Weak Chapters"},
        {"day": "Sat", "focus": "Cumulative Week Revision + Backlog Clear", "target": "120 Mixed MCQs + Error Notebook"},
        {"day": "Sun", "focus": "Full 180-Q NTA Mock Test (3h)", "target": "720-Mark Paper + 90-Min Deep Analysis"},
    ]

    return {
        "headline": f"{daily_hours}h Precision {target_exam} Master Blueprint",
        "strategy_summary": (
            f"Built around your {wake_time}–{sleep_time} cycle with extra firepower on {weak_primary} & {weak_secondary}, "
            f"targeting {daily_mcq_target} verified MCQs/day plus daily Mistake Vault cleanup."
        ),
        "daily_mcq_target": daily_mcq_target,
        "daily_blocks": blocks,
        "weekly_blueprint": weekly_blueprint,
        "revision_rules": [
            "1-3-7-21 Spaced Repetition: Revise every new chapter on Day 1, Day 3, Day 7, and Day 21.",
            "Zero-Guess Discipline: In timed drills, skip 50/50 guesses to protect +4/-1 net score.",
            "Mistake Vault Rule: Every wrong MCQ goes into your Mistakes Vault — master it within 48 hours.",
            "Strict Focus Guard: Keep distracting apps closed during your 50-min Deep NEET blocks.",
        ],
        "weekly_targets": [
            f"Solve {daily_mcq_target * 6}+ verified NEET MCQs across 6 active days",
            f"Clear priority backlog: {backlog_label}",
            "Take 1 timed 180-Q NTA Mock Test every Sunday with full section review",
        ],
        "coach_tip": f"Protect your first 90-minute morning NCERT block and clear every wrong MCQ from {weak_primary} the same night.",
        "ai_powered": False,
    }


async def generate_ai_study_timetable(
    user_id: int,
    *,
    target_exam: str = "NEET 2027",
    daily_hours: int = 8,
    wake_time: str = "06:00",
    sleep_time: str = "23:00",
    coaching_slot: str = "None",
    weak_subjects: list[str] | None = None,
    backlogs: str = "",
    daily_mcq_target: int = 100,
    focus_areas: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    daily_hours = max(2, min(16, int(daily_hours or 8)))
    daily_mcq_target = max(20, min(400, int(daily_mcq_target or 100)))
    weak_subs = [str(x).strip() for x in (weak_subjects or []) if str(x).strip()]
    weak_str = ", ".join(f"{f['subject']}: {f['chapter']} ({f['accuracy']}%)" for f in (focus_areas or [])[:5]) or "None yet"

    sys_p = (
        "You are ELISHA AI — India's top NEET 700+ Rank Strategist. Build an ultra-detailed, realistic, hour-by-hour "
        "daily timetable + 7-day weekly rotation tailored strictly to the student's wake/sleep hours, coaching schedule, "
        "weak subjects, backlogs, and MCQ goal. Reply JSON ONLY with exact keys:\n"
        '{"headline": "crisp motivating plan title", '
        '"strategy_summary": "2 concise sentences explaining why this split maximizes NEET marks", '
        '"daily_mcq_target": 100, '
        '"daily_blocks": [{"id": "blk_1", "time": "6:30 AM - 8:00 AM", "duration_min": 90, "subject": "Botany", "phase": "Morning NCERT", "task": "specific actionable study task", "mcq_goal": 30, "priority": "HIGH"}], '
        '"weekly_blueprint": [{"day": "Mon", "focus": "subjects/chapters", "target": "MCQ + revision target"}], '
        '"revision_rules": ["rule 1", "rule 2", "rule 3", "rule 4"], '
        '"weekly_targets": ["target 1", "target 2", "target 3"], '
        '"coach_tip": "1 crisp actionable NEET rank-booster tip"}\n'
        "Generate 6 to 8 detailed daily_blocks and all 7 days (Mon..Sun) in weekly_blueprint."
    )
    usr_p = (
        f"Target Exam: {target_exam}\n"
        f"Study Hours/Day: {daily_hours}h | Wake: {wake_time} | Sleep: {sleep_time}\n"
        f"Coaching/School Slot: {coaching_slot or 'Self Study (Flexible)'}\n"
        f"Weak Subjects: {', '.join(weak_subs) or 'Balanced PCB'}\n"
        f"Backlog Chapters: {backlogs or 'No major backlog'}\n"
        f"Daily MCQ Target: {daily_mcq_target} MCQs/day\n"
        f"Auto-Detected Weak Focus Areas: {weak_str}"
    )

    ai = await asyncio.to_thread(_groq_json_sync, sys_p, usr_p, max_tokens=1150, timeout_s=14.0)
    fallback = _build_rich_fallback_timetable(
        target_exam=target_exam,
        daily_hours=daily_hours,
        wake_time=wake_time,
        sleep_time=sleep_time,
        coaching_slot=coaching_slot,
        weak_subjects=weak_subs,
        backlogs=backlogs,
        daily_mcq_target=daily_mcq_target,
        focus_areas=focus_areas or [],
    )

    if isinstance(ai, dict) and isinstance(ai.get("daily_blocks"), list) and len(ai["daily_blocks"]) >= 4:
        clean_blocks = []
        for idx, b in enumerate(ai["daily_blocks"][:9], 1):
            if not isinstance(b, dict):
                continue
            clean_blocks.append({
                "id": str(b.get("id") or f"blk_{idx}"),
                "time": str(b.get("time") or f"Slot {idx}"),
                "duration_min": max(15, min(240, int(b.get("duration_min") or 60))),
                "subject": str(b.get("subject") or "NEET"),
                "phase": str(b.get("phase") or "Study Block"),
                "task": str(b.get("task") or "Focused NCERT + MCQs"),
                "mcq_goal": max(0, int(b.get("mcq_goal") or 0)),
                "priority": str(b.get("priority") or "HIGH").upper(),
            })
        plan = {
            "headline": str(ai.get("headline") or fallback["headline"]),
            "strategy_summary": str(ai.get("strategy_summary") or fallback["strategy_summary"]),
            "daily_mcq_target": int(ai.get("daily_mcq_target") or daily_mcq_target),
            "daily_blocks": clean_blocks,
            "weekly_blueprint": ai.get("weekly_blueprint") if isinstance(ai.get("weekly_blueprint"), list) and len(ai["weekly_blueprint"]) == 7 else fallback["weekly_blueprint"],
            "revision_rules": [str(x) for x in (ai.get("revision_rules") or fallback["revision_rules"])][:5],
            "weekly_targets": [str(x) for x in (ai.get("weekly_targets") or fallback["weekly_targets"])][:5],
            "coach_tip": str(ai.get("coach_tip") or fallback["coach_tip"]),
            "meta": {
                "wake_time": wake_time,
                "sleep_time": sleep_time,
                "coaching_slot": coaching_slot,
                "weak_subjects": weak_subs,
                "daily_mcq_target": daily_mcq_target,
            },
            "ai_powered": True,
        }
    else:
        fallback["meta"] = {
            "wake_time": wake_time,
            "sleep_time": sleep_time,
            "coaching_slot": coaching_slot,
            "weak_subjects": weak_subs,
            "daily_mcq_target": daily_mcq_target,
        }
        plan = fallback

    return db.save_study_plan(user_id, target_exam, daily_hours, backlogs, plan)
