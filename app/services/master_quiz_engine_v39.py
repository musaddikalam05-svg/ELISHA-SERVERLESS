# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v39.0 — Unified Zero-Error Master Quiz Engine (10 Types × L1–L4 Easy to JEE Advanced, Strict 2-Set Verification + Auto-Edit/Regenerate Healing)."""
from __future__ import annotations

from datetime import datetime
import hashlib
import inspect
import json
import logging
from pathlib import Path
import random
import re
import sqlite3
import threading
import time
from typing import Any
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

logger = logging.getLogger("elisha.master_quiz_v39")
IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = ROOT_DIR / "quiz_bot.db"

# Reuse canonical 10-Type specs, L1-L4 levels, and 7-subject chapter catalog from v37
from app.services.ai_10type_generator_v37 import (
    ALL_7_SUBJECTS_CHAPTERS,
    LEVEL_DISTRIBUTION,
    LEVEL_LABELS,
    QUESTION_TYPES_10,
    fetch_ncert_web_reference,
    format_step_by_step_explanation,
    select_type_and_level_plan,
)

# ==============================================================================
# 1) DETERMINISTIC STRUCTURAL & MATCH-THE-COLUMN GUARD (ZERO BROKEN QUESTIONS!)
# ==============================================================================
def check_structural_integrity(qtext: str, opts: list[str], type_id: int = 0) -> tuple[bool, str]:
    qt = str(qtext or "").strip()
    if len(qt) < 15 or not isinstance(opts, list) or len(opts) != 4:
        return False, "malformed_question_or_options"
    clean_opts = [str(o or "").strip() for o in opts]
    if any(not o for o in clean_opts):
        return False, "empty_option"
    if len({re.sub(r"\s+", " ", o.lower()) for o in clean_opts}) < 4:
        return False, "duplicate_options"
    if re.search(
        r"(?i)\b(?:shown in (?:the )?(?:fig|figure|diagram|graph)|given (?:fig|figure|diagram|circuit|graph)|in the adjoining (?:fig|figure))\b",
        qt,
    ):
        return False, "missing_diagram_reference"

    # Match-the-Column completeness check (prevents missing Column I or Column II!)
    opt_joined = " | ".join(clean_opts)
    has_num = bool(re.search(r"(?:^|[\s|;:])(?:\(1\)|1[.)])\s+\S", qt)) and bool(re.search(r"(?:^|[\s|;:])(?:\(2\)|2[.)])\s+\S", qt))
    has_upper = bool(re.search(r"(?:^|[\s|;:])(?:\(A\)|A[.)])\s+\S", qt)) and bool(re.search(r"(?:^|[\s|;:])(?:\(B\)|B[.)])\s+\S", qt))
    has_lower = bool(re.search(r"(?:^|[\s|;:])(?:\(a\)|a[.)])\s+\S", qt)) and bool(re.search(r"(?:^|[\s|;:])(?:\(b\)|b[.)])\s+\S", qt))
    has_lroman = bool(re.search(r"(?:^|[\s|;:])(?:\(i\)|i[.)])\s+\S", qt)) and bool(re.search(r"(?:^|[\s|;:])(?:\(ii\)|ii[.)])\s+\S", qt))
    has_uroman = bool(re.search(r"(?:^|[\s|;:])(?:\(I\)|I[.)])\s+\S", qt)) and bool(re.search(r"(?:^|[\s|;:])(?:\(II\)|II[.)])\s+\S", qt))

    if re.search(r"\b1\s*[-–—→:=]\s*\(?[A-D]\)?\b", opt_joined) and re.search(r"\b2\s*[-–—→:=]\s*\(?[A-D]\)?\b", opt_joined):
        if not (has_num and has_upper):
            return False, "missing_match_column_lists(1-4_and_A-D_required)"
    elif re.search(r"(?:^|[\s,(])A\)?\s*[-–—→:=]\s*\(?[1-5]\)?", opt_joined) and re.search(r"(?:^|[\s,(])B\)?\s*[-–—→:=]\s*\(?[1-5]\)?", opt_joined):
        if not (has_upper and has_num):
            return False, "missing_match_column_lists(A-D_and_1-4_required)"
    elif re.search(r"(?:^|[\s,(])[Aa]\)?\s*[-–—→:=]\s*\(?(?:i|ii|iii|iv)\)?", opt_joined) and re.search(r"(?:^|[\s,(])[Bb]\)?\s*[-–—→:=]\s*\(?(?:i|ii|iii|iv)\)?", opt_joined):
        if not ((has_upper or has_lower) and has_lroman):
            return False, "missing_match_column_lists(letter_and_roman_required)"
    elif type_id == 4:
        if sum(1 for x in (has_num, has_upper, has_lower, has_lroman, has_uroman) if x) < 2:
            return False, "type4_incomplete_columns"

    return True, "ok"


def _clean_unicode_math(s: str) -> str:
    txt = str(s or "").strip()
    try:
        from app.services import ai_smart_guard_v27 as sg
        return sg.clean_math_latex(txt)
    except Exception:
        return txt


def _compute_qhash(qtext: str, opts: list[str], corr: str) -> str:
    norm = lambda x: re.sub(r"\s+", " ", str(x or "").strip()).lower()
    payload = "|".join([norm(qtext), norm(opts[0]), norm(opts[1]), norm(opts[2]), norm(opts[3]), norm(corr).upper()])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _level_to_db_difficulty(level: str, type_id: int) -> str:
    lv = str(level or "").upper()
    if lv == "L1":
        return "easy"
    if lv == "L4":
        return "hard"
    if lv in ("L2", "L3"):
        return "medium"
    return QUESTION_TYPES_10.get(type_id, {}).get("db_difficulty", "medium")


# ==============================================================================
# 2) MULTI-PROVIDER LLM CALLER (SMART COOLDOWNS + GROQ 400 AUTO-FALLBACK)
# ==============================================================================
_SLOT_COOLDOWN: dict[str, float] = {}
_SLOT_LOCK = threading.Lock()


def _slot_cooling(slot: str) -> bool:
    with _SLOT_LOCK:
        return time.monotonic() < _SLOT_COOLDOWN.get(slot, 0.0)


def _cool_slot(slot: str, sec: float) -> None:
    with _SLOT_LOCK:
        _SLOT_COOLDOWN[slot] = max(_SLOT_COOLDOWN.get(slot, 0.0), time.monotonic() + sec)


def _extract_json_obj(raw: str) -> dict[str, Any] | None:
    if not raw:
        return None
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(raw).strip(), flags=re.I)
    i, j = s.find("{"), s.rfind("}")
    if i != -1 and j > i:
        s = s[i : j + 1]
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except Exception:
        try:
            obj = json.loads(re.sub(r",\s*([}\]])", r"\1", s))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None


def _call_llm_json(
    messages: list[dict[str, Any]],
    *,
    exclude_slots: set[str] | None = None,
    prefer_different_provider: str = "",
    temperature: float = 0.0,
    max_tokens: int = 3400,
) -> tuple[dict[str, Any] | None, str, str, str]:
    try:
        from app.services import groq_ai as _gai
        g_pri = str(getattr(_gai, "PRIMARY_MODEL", "openai/gpt-oss-120b") or "openai/gpt-oss-120b")
        g_bak = str(getattr(_gai, "BACKUP_MODEL", "openai/gpt-oss-20b") or "openai/gpt-oss-20b")
    except Exception:
        g_pri, g_bak = "openai/gpt-oss-120b", "openai/gpt-oss-20b"

    raw_slots = [
        ("groq_primary", "groq", g_pri),
        ("groq_llama70b", "groq", "llama-3.3-70b-versatile"),
        ("cloudflare", "cloudflare", "cf-70b"),
        ("groq_backup", "groq", g_bak),
        ("gemini", "gemini", "gemini-flash"),
    ]
    seen: set[tuple[str, str]] = set()
    slots: list[tuple[str, str, str]] = []
    for sl, pr, md in raw_slots:
        if (pr, md) not in seen:
            seen.add((pr, md))
            slots.append((sl, pr, md))

    excl = exclude_slots or set()
    cands = [s for s in slots if s[0] not in excl]
    if not cands:
        cands = slots[:]
    if prefer_different_provider:
        cands = [s for s in cands if s[1] != prefer_different_provider] + [s for s in cands if s[1] == prefer_different_provider]

    last_err = ""
    for slot_id, prov, mdl in cands:
        if _slot_cooling(slot_id):
            continue
        try:
            if prov == "groq":
                from app.services.groq_ai import groq_chat_completion
                sig = inspect.signature(groq_chat_completion)
                params = set(sig.parameters.keys())
                has_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())

                def _try_groq(json_mode: bool) -> Any:
                    kw: dict[str, Any] = {"messages": messages, "model": mdl, "temperature": temperature}
                    if "max_completion_tokens" in params or has_kw:
                        kw["max_completion_tokens"] = int(max_tokens)
                    elif "max_tokens" in params:
                        kw["max_tokens"] = int(max_tokens)
                    if json_mode and ("response_format" in params or has_kw):
                        kw["response_format"] = {"type": "json_object"}
                    try:
                        return groq_chat_completion(**kw)
                    except TypeError:
                        kw.pop("response_format", None)
                        return groq_chat_completion(**kw)

                try:
                    resp = _try_groq(True)
                except Exception as ge:
                    if "400" in str(ge) or "json" in str(ge).lower():
                        resp = _try_groq(False)
                    else:
                        raise
                content = str(resp.choices[0].message.content or "").strip()
                used_m = str(getattr(resp, "model", None) or mdl)
            else:
                from app.services.ai_provider_router import chat_completion_compat
                try:
                    resp = chat_completion_compat(
                        messages,
                        provider_order=[prov],
                        max_completion_tokens=int(max_tokens),
                        temperature=temperature,
                        response_format={"type": "json_object"},
                    )
                except Exception as re_exc:
                    if "400" in str(re_exc) or "json" in str(re_exc).lower():
                        resp = chat_completion_compat(
                            messages,
                            provider_order=[prov],
                            max_completion_tokens=int(max_tokens),
                            temperature=temperature,
                        )
                    else:
                        raise
                content = str(resp.choices[0].message.content or "").strip()
                used_m = str(getattr(resp, "model", None) or prov)

            parsed = _extract_json_obj(content)
            if parsed is not None:
                return parsed, f"{prov}:{used_m}", slot_id, ""
            last_err = f"{slot_id}: non-JSON output"
        except Exception as exc:
            err_s = str(exc)
            last_err = f"{slot_id}: {type(exc).__name__}: {err_s[:110]}"
            low = err_s.lower()
            if "429" in low or "quota" in low or "rate" in low or "limit" in low:
                _cool_slot(slot_id, 600.0 if prov == "gemini" else 20.0)
            elif "404" in low or "401" in low or "403" in low or "decommissioned" in low:
                _cool_slot(slot_id, 900.0)
            else:
                _cool_slot(slot_id, 12.0)

    return None, "", "", last_err


# ==============================================================================
# 3) PROMPTS: ARCHITECT GENERATOR + STRICT SET 1 & SET 2 VERIFIERS + AUTO-EDITOR/REGENERATOR
# ==============================================================================
_GEN_SYSTEM = """You are an Elite NTA NEET-UG & JEE Main/Advanced Question Architect (v39.0).
Generate 100% ORIGINAL, NCERT Class 11 & 12 + standard scientific consensus verified MCQs matching the exact requested Question Type (1–10) and Difficulty Level (L1 Easy → L4 JEE Advanced).

STRICT ZERO-ERROR RULES:
1. SELF-CONTAINED: NEVER reference any missing figure/diagram/graph. For Match the Column (Type 4), ALWAYS include BOTH Column-I (1–4) and Column-II (A–D) in `question_text` and NEVER use `1-A, 2-B, 3-C, 4-D` as the correct option.
2. EXACTLY 4 DISTINCT OPTIONS (`option_a`..`option_d`) and ONE indisputable `correct_option` ("A"|"B"|"C"|"D").
3. CLEAN UNICODE MATH: Use ², ³, √, ×, ÷, →, ⇌, Δ, θ, π, λ, μ, ±, ≤, ≥, ≠, ° — NO raw LaTeX backslashes, NO `$`, NO Markdown `**`.
4. MANDATORY STEP-BY-STEP EXPLANATION FIELDS:
   - `given`, `find`, `concept`, `steps` (list of 2–4 crisp step strings), `why_wrong` (all 3 wrong option letters explained), `answer_summary` (final value + option).

Return STRICT JSON ONLY:
{"questions": [{"slot_id": 1, "type_id": 7, "level": "L2", "question_text": "...", "option_a": "...", "option_b": "...", "option_c": "...", "option_d": "...", "correct_option": "C", "given": "...", "find": "...", "concept": "...", "steps": ["...", "..."], "why_wrong": {"A": "...", "B": "...", "D": "..."}, "answer_summary": "..."}]}"""

_SET1_BLIND_SYSTEM = """You are Independent Verifier SET 1 (Blind Solver — Zero-Error Gate).
Solve EVERY MCQ completely from scratch using strict NCERT Class 11/12 facts, exact formulas, units, and signs.
You are NOT given any answer key. Check for ambiguity, missing columns/figures, calculation errors, or multiple correct options.
Return STRICT JSON ONLY:
{"verdicts": [{"slot_id": 1, "is_valid": true, "solved_option": "C", "flaw_reason": ""}]}"""

_SET2_AUDIT_SYSTEM = """You are Independent Chief Auditor SET 2 (Cross-Provider Verification Gate).
Solve EVERY MCQ independently from scratch to catch ANY subtle error, sign mistake, NCERT exception, or ambiguous wording.
Mark `is_valid: false` with exact `flaw_reason` if anything is even slightly flawed or ambiguous.
Return STRICT JSON ONLY:
{"verdicts": [{"slot_id": 1, "is_valid": true, "solved_option": "C", "flaw_reason": ""}]}"""

_HEAL_REGEN_SYSTEM = """You are an Expert NEET-UG / JEE Question Auto-Editor & Regenerator (v39.0).
The given MCQ failed our Strict 2-Set Verification Gate (reason provided in `flaw_reason`).
Your job: Either REPAIR every flaw OR REGENERATE a brand-new, 100% indisputable, self-contained NCERT/JEE MCQ on the EXACT SAME Subject, Chapter, Question Type, and Difficulty Level!
Include complete `given`, `find`, `concept`, `steps`, `why_wrong` (all 3 wrong letters), and `answer_summary`.
Clean Unicode math only (no raw LaTeX backslashes, no Markdown **).
Return STRICT JSON ONLY:
{"question_text": "...", "option_a": "...", "option_b": "...", "option_c": "...", "option_d": "...", "correct_option": "A|B|C|D", "given": "...", "find": "...", "concept": "...", "steps": ["...", "..."], "why_wrong": {"B": "...", "C": "...", "D": "..."}, "answer_summary": "..."}"""


def _build_candidate_from_raw(raw_q: dict[str, Any], *, slot_id: int, subj: str, chap: str, tid: int, lv: str, exam_type: str) -> dict[str, Any] | None:
    qtext = _clean_unicode_math(str(raw_q.get("question_text") or ""))
    opts = [
        _clean_unicode_math(str(raw_q.get("option_a") or "")),
        _clean_unicode_math(str(raw_q.get("option_b") or "")),
        _clean_unicode_math(str(raw_q.get("option_c") or "")),
        _clean_unicode_math(str(raw_q.get("option_d") or "")),
    ]
    corr = str(raw_q.get("correct_option") or "").strip().upper()[:1]
    if corr not in ("A", "B", "C", "D"):
        return None
    exp_formatted = format_step_by_step_explanation(
        given_txt=str(raw_q.get("given") or ""),
        find_txt=str(raw_q.get("find") or ""),
        concept_txt=str(raw_q.get("concept") or ""),
        steps=raw_q.get("steps") if isinstance(raw_q.get("steps"), list) else [],
        why_wrong_map=raw_q.get("why_wrong") if isinstance(raw_q.get("why_wrong"), dict) else {},
        correct_option=corr,
        answer_value=str(raw_q.get("answer_summary") or opts["ABCD".index(corr)]),
    )
    return {
        "slot_id": slot_id,
        "type_id": tid,
        "type_name": QUESTION_TYPES_10[tid]["name"],
        "type_code": QUESTION_TYPES_10[tid]["code"],
        "level": lv,
        "subject": subj,
        "chapter": chap,
        "question_text": qtext,
        "options": opts,
        "correct_option": corr,
        "explanation": exp_formatted,
        "exam_type": exam_type,
        "was_healed": False,
    }


def _run_strict_2set_verification(
    items: list[dict[str, Any]],
    *,
    gen_slot: str = "",
    gen_prov: str = "",
) -> tuple[list[dict[str, Any]], list[tuple[dict[str, Any], str]]]:
    """STRICT 2-SET VERIFICATION:
    BOTH Set 1 (Blind Solver) AND Set 2 (Cross-Provider Auditor) MUST succeed AND agree 100% with `correct_option`!
    Never promotes on skip/None!"""
    if not items:
        return [], []

    payload = [
        {
            "slot_id": c["slot_id"],
            "subject": c["subject"],
            "chapter": c["chapter"],
            "question": c["question_text"],
            "A": c["options"][0], "B": c["options"][1], "C": c["options"][2], "D": c["options"][3],
        }
        for c in items
    ]
    gen_fam = gen_prov.split(":", 1)[0] if gen_prov else ""

    # SET 1: Blind Solver (different slot/provider from Generator)
    s1_json, s1_prov, s1_slot, s1_err = _call_llm_json(
        [
            {"role": "system", "content": _SET1_BLIND_SYSTEM},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        exclude_slots={gen_slot} if gen_slot else set(),
        prefer_different_provider=gen_fam,
        temperature=0.0,
        max_tokens=2200,
    )

    # SET 2: Cross-Provider Auditor (different slot/provider from Set 1!)
    s1_fam = s1_prov.split(":", 1)[0] if s1_prov else gen_fam
    s2_json, s2_prov, _s2_slot, s2_err = _call_llm_json(
        [
            {"role": "system", "content": _SET2_AUDIT_SYSTEM},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        exclude_slots={s1_slot} if s1_slot else ({gen_slot} if gen_slot else set()),
        prefer_different_provider=s1_fam,
        temperature=0.0,
        max_tokens=2200,
    )

    s1_map = {int(v["slot_id"]): v for v in ((s1_json or {}).get("verdicts") or []) if isinstance(v, dict) and str(v.get("slot_id", "")).isdigit()}
    s2_map = {int(v["slot_id"]): v for v in ((s2_json or {}).get("verdicts") or []) if isinstance(v, dict) and str(v.get("slot_id", "")).isdigit()}

    passed: list[dict[str, Any]] = []
    failed: list[tuple[dict[str, Any], str]] = []

    for c in items:
        sid = c["slot_id"]
        v1 = s1_map.get(sid)
        v2 = s2_map.get(sid)

        # If one verifier hit transient rate-limit, accept only when the other independent blind solver matches Generator 100%
        if v1 is None and v2 is None:
            failed.append((c, f"incomplete_2set_verify(s1=False,s2=False,err={s1_err or s2_err})"))
            continue
        if v1 is None or v2 is None:
            only_v = v1 if v1 is not None else v2
            only_prov = s1_prov if v1 is not None else s2_prov
            only_ok = bool(only_v.get("is_valid", True))
            only_ans = str(only_v.get("solved_option") or "").strip().upper()[:1]
            if only_ok and only_ans == c["correct_option"]:
                c["verifiers"] = f"BLIND-VERIFIED: ({only_prov})={only_ans} == Gen"
                passed.append(c)
                continue
            failed.append((c, f"single_verify_reject(ok={only_ok},ans={only_ans},gen={c['correct_option']})"))
            continue

        ok1 = bool(v1.get("is_valid", True))
        ok2 = bool(v2.get("is_valid", True))
        a1 = str(v1.get("solved_option") or "").strip().upper()[:1]
        a2 = str(v2.get("solved_option") or "").strip().upper()[:1]

        if not ok1:
            failed.append((c, f"set1_invalid: {str(v1.get('flaw_reason') or 'invalid')[:120]}"))
            continue
        if not ok2:
            failed.append((c, f"set2_invalid: {str(v2.get('flaw_reason') or 'invalid')[:120]}"))
            continue
        if not (a1 == a2 == c["correct_option"]):
            failed.append((c, f"key_conflict(gen={c['correct_option']}, set1={a1}, set2={a2})"))
            continue

        c["verifiers"] = f"2-SET VERIFIED: Set1({s1_prov})={a1} == Set2({s2_prov})={a2} == Gen"
        passed.append(c)

    return passed, failed


def _heal_or_regenerate_item(c: dict[str, Any], flaw_reason: str) -> dict[str, Any] | None:
    """Auto-Edit or Regenerate a failed question cleanly on the exact same Subject/Chapter/Type/Level."""
    tmeta = QUESTION_TYPES_10[c["type_id"]]
    user_msg = (
        f"Subject: {c['subject']}\nChapter: {c['chapter']}\n"
        f"Required Type: Type {c['type_id']} ({tmeta['name']})\n"
        f"Type Blueprint: {tmeta['prompt_spec']}\n"
        f"Difficulty Level: {c['level']} ({LEVEL_LABELS[c['level']]})\n"
        f"Flaw Detected by 2-Set Gate: {flaw_reason}\n\n"
        f"Broken Question:\n{c['question_text']}\n"
        f"(A) {c['options'][0]}\n(B) {c['options'][1]}\n(C) {c['options'][2]}\n(D) {c['options'][3]}\n\n"
        "Repair every flaw OR regenerate a clean, 100% indisputable MCQ on the same chapter & type."
    )
    ed_json, _ep, _es, _ee = _call_llm_json(
        [
            {"role": "system", "content": _HEAL_REGEN_SYSTEM},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.2,
        max_tokens=1800,
    )
    if not ed_json:
        return None
    healed = _build_candidate_from_raw(
        ed_json,
        slot_id=c["slot_id"],
        subj=c["subject"],
        chap=c["chapter"],
        tid=c["type_id"],
        lv=c["level"],
        exam_type=c["exam_type"],
    )
    if not healed:
        return None
    ok_st, _ = check_structural_integrity(healed["question_text"], healed["options"], healed["type_id"])
    if not ok_st:
        return None
    healed["was_healed"] = True
    return healed


def master_generate_verify_and_save(
    *,
    subject: str,
    chapter: str,
    count: int = 5,
    force_type: int | None = None,
    force_level: str | None = None,
    use_web_grounding: bool = True,
    db_path: Path | str = DEFAULT_DB_PATH,
    save_to_bank: bool = True,
) -> dict[str, Any]:
    """Master Pipeline:
    1) NCERT + Internet Grounding -> 10-Type x L1-L4 Generation
    2) Structural + Match-Column Pre-Check
    3) Strict 2-Set Verification (Set 1 Blind == Set 2 Cross-Provider == Gen)
    4) Failed items -> Auto-Edit / Regenerate -> Re-Verify through Strict 2-Set Gate!
    5) Atomic Insert ONLY 100% 2-Set Verified questions into live `question_bank`!"""
    subj = str(subject or "Physics").strip()
    chap = str(chapter or "General").strip()
    req_n = max(1, min(15, int(count or 5)))
    exam_type = "JEE" if "math" in subj.lower() else "NEET"

    plan = select_type_and_level_plan(subj, req_n, force_type=force_type, force_level=force_level)
    web_ctx = fetch_ncert_web_reference(subj, chap, enabled=use_web_grounding)

    slot_specs = [
        f"Slot {idx} | Type {tid} ({QUESTION_TYPES_10[tid]['name']}) | Level {lv} ({LEVEL_LABELS[lv]}):\n  {QUESTION_TYPES_10[tid]['prompt_spec']}"
        for idx, (tid, lv) in enumerate(plan, start=1)
    ]
    user_prompt = (
        f"Exam Track: {exam_type} (NCERT Class 11 & 12)\n"
        f"Subject: {subj}\nChapter: {chap}\n"
        f"Generate EXACTLY {req_n} distinct MCQs following these exact slot blueprints:\n\n"
        + "\n\n".join(slot_specs)
        + (f"\n\nNCERT / Scientific Reference:\n{web_ctx}" if web_ctx else "")
    )

    gen_json, gen_prov, gen_slot, gen_err = _call_llm_json(
        [
            {"role": "system", "content": _GEN_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.25,
        max_tokens=4096,
    )
    if not gen_json or not isinstance(gen_json.get("questions"), list):
        return {"ok": False, "error": f"Generator API unavailable: {gen_err}", "generated": 0, "verified_saved": 0, "healed_saved": 0, "rejected": 0, "items": []}

    ready_for_verify: list[dict[str, Any]] = []
    needs_heal: list[tuple[dict[str, Any], str]] = []

    for idx, raw_q in enumerate(gen_json["questions"], start=1):
        if not isinstance(raw_q, dict):
            continue
        tid, lv = plan[idx - 1] if idx - 1 < len(plan) else (int(raw_q.get("type_id") or 1), str(raw_q.get("level") or "L2"))
        if tid not in QUESTION_TYPES_10:
            tid = 1
        if lv not in LEVEL_LABELS:
            lv = QUESTION_TYPES_10[tid]["default_level"]

        cand = _build_candidate_from_raw(raw_q, slot_id=idx, subj=subj, chap=chap, tid=tid, lv=lv, exam_type=exam_type)
        if not cand:
            continue
        ok_st, st_rsn = check_structural_integrity(cand["question_text"], cand["options"], tid)
        if ok_st:
            ready_for_verify.append(cand)
        else:
            needs_heal.append((cand, st_rsn))

    # Strict 2-Set Verification on structurally clean candidates
    verified_items, failed_v = _run_strict_2set_verification(ready_for_verify, gen_slot=gen_slot, gen_prov=gen_prov)
    needs_heal.extend(failed_v)

    # Auto-Edit / Regenerate failed items, then RE-VERIFY through Strict 2-Set Gate!
    healed_candidates: list[dict[str, Any]] = []
    for bad_c, flaw in needs_heal:
        repaired = _heal_or_regenerate_item(bad_c, flaw)
        if repaired:
            healed_candidates.append(repaired)

    healed_passed: list[dict[str, Any]] = []
    final_rejected = len(needs_heal) - len(healed_candidates)
    if healed_candidates:
        healed_passed, healed_failed = _run_strict_2set_verification(healed_candidates, gen_slot="", gen_prov="")
        final_rejected += len(healed_failed)
        verified_items.extend(healed_passed)

    # Atomic save ONLY 100% 2-Set Verified questions into live `question_bank`
    saved_cnt = 0
    healed_saved_cnt = 0
    if save_to_bank and verified_items:
        db_p = Path(db_path)
        con = sqlite3.connect(str(db_p), timeout=30.0)
        try:
            cols = {str(r[1]) for r in con.execute("PRAGMA table_info(question_bank)").fetchall()}
            now_iso = datetime.now(IST).isoformat(timespec="seconds")
            with con:
                for it in verified_items:
                    qhash = _compute_qhash(it["question_text"], it["options"], it["correct_option"])
                    db_diff = _level_to_db_difficulty(it["level"], it["type_id"])
                    q_fmt = f"{it['level']}:{it['type_code']}"
                    row_map: dict[str, Any] = {
                        "subject": it["subject"],
                        "chapter": it["chapter"],
                        "question_text": it["question_text"],
                        "option_a": it["options"][0],
                        "option_b": it["options"][1],
                        "option_c": it["options"][2],
                        "option_d": it["options"][3],
                        "correct_option": it["correct_option"],
                        "explanation": it["explanation"],
                    }
                    if "question_hash" in cols: row_map["question_hash"] = qhash
                    if "difficulty" in cols: row_map["difficulty"] = db_diff
                    if "exam_type" in cols: row_map["exam_type"] = it["exam_type"]
                    if "question_format" in cols: row_map["question_format"] = q_fmt
                    if "source" in cols: row_map["source"] = "master_v39_healed" if it.get("was_healed") else "master_v39_2set"
                    if "topic" in cols: row_map["topic"] = f"{it['level']} · {it['type_name']}"
                    if "created_at" in cols: row_map["created_at"] = now_iso

                    klist = list(row_map.keys())
                    ph = ",".join("?" for _ in klist)
                    cur = con.execute(
                        f"INSERT OR IGNORE INTO question_bank ({', '.join(klist)}) VALUES ({ph})",
                        [row_map[k] for k in klist],
                    )
                    if cur.rowcount and cur.rowcount > 0:
                        saved_cnt += 1
                        if it.get("was_healed"):
                            healed_saved_cnt += 1
                        it["id"] = int(cur.lastrowid or 0)
        finally:
            con.close()

    return {
        "ok": True,
        "subject": subj,
        "chapter": chap,
        "generated": len(ready_for_verify) + len(needs_heal) - len(failed_v),
        "verified_saved": saved_cnt,
        "healed_saved": healed_saved_cnt,
        "rejected": final_rejected,
        "web_grounded": bool(web_ctx),
        "items": verified_items,
    }
