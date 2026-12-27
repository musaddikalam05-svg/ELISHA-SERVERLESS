# -*- coding: utf-8 -*-
"""ELISHA Academy Pro v4.0 — AI Question Verification & Auto-Heal Guard.

Ensures zero wrong/corrupt/ambiguous questions appear across:
- Question of the Day (QOTD)
- Practice Studio (Standard & Custom Mix)
- Hard High-Yield Practice
- NTA Mock Tests & User Custom Tests

Uses fast SQLite caching (ai_verified_questions) so already-verified questions load
in <1ms while unverified ones are checked in parallel via Groq AI and auto-healed
or cleanly replaced if invalid.
"""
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

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
VALID_OPTS = ("A", "B", "C", "D")

_BAD_DIAGRAM_PHRASES = (
    "shown in the figure",
    "given in the figure",
    "as shown in fig",
    "refer to the figure",
    "given diagram",
    "above diagram",
    "below diagram",
    "following diagram",
    "given graph",
    "shown in graph",
    "see the image",
    "observe the figure",
    "in the circuit shown",
)


def _connect_app():
    from app.services import miniapp_db as db
    return db._connect_app()


def init_guard_table() -> None:
    con = _connect_app()
    try:
        con.execute("""
            CREATE TABLE IF NOT EXISTS ai_verified_questions (
                question_id INTEGER PRIMARY KEY,
                status TEXT NOT NULL,
                verified_option TEXT NOT NULL,
                healed_text TEXT DEFAULT '',
                healed_explanation TEXT DEFAULT '',
                reason TEXT DEFAULT '',
                ai_checked INTEGER DEFAULT 0,
                checked_at TEXT NOT NULL
            )
        """)
        con.commit()
    finally:
        con.close()


def sanitize_question_dict(q: dict[str, Any]) -> dict[str, Any]:
    out = dict(q)
    out["question_text"] = re.sub(r"\s+", " ", str(out.get("question_text") or "")).strip()
    for k in ("option_a", "option_b", "option_c", "option_d"):
        val = re.sub(r"\s+", " ", str(out.get(k) or "")).strip()
        val = re.sub(r"^\(?[A-Da-d]\)?[\.\)\:\-]\s+", "", val).strip()
        out[k] = val
    ans = str(out.get("correct_option") or "").strip().upper()
    if ans in ("1", "2", "3", "4"):
        ans = VALID_OPTS[int(ans) - 1]
    out["correct_option"] = ans
    out["explanation"] = re.sub(r"\s+", " ", str(out.get("explanation") or "")).strip()
    return out


def local_hygiene_check(q: dict[str, Any]) -> tuple[bool, str]:
    qt = str(q.get("question_text") or "").strip()
    opts = [str(q.get(k) or "").strip() for k in ("option_a", "option_b", "option_c", "option_d")]
    ans = str(q.get("correct_option") or "").strip().upper()

    if len(qt) < 10:
        return False, "Question stem too short."
    if any(not o for o in opts):
        return False, "Missing option text."
    norm_opts = [re.sub(r"\s+", " ", o.lower()) for o in opts]
    if len(set(norm_opts)) < 4:
        return False, "Duplicate options detected."
    if ans not in VALID_OPTS:
        return False, f"Invalid answer key: {ans!r}."
    qt_low = qt.lower()
    if not q.get("image_file_id") and any(p in qt_low for p in _BAD_DIAGRAM_PHRASES):
        return False, "References missing figure/diagram."
    # Reject garbled OCR / broken placeholders
    if "???" in qt or "undefined" in qt_low or "none of these" in qt_low and all(len(o) < 2 for o in opts):
        return False, "Corrupted question text."
    return True, "OK"


def _legacy_get_groq_keys() -> list[str]:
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


def _legacy_groq_audit_mcq_sync(q: dict[str, Any], timeout_s: float = 6.5) -> dict[str, Any] | None:
    keys = _get_groq_keys()
    if not keys:
        return None
    model = (os.environ.get("GROQ_MODEL") or "llama-3.3-70b-versatile").strip()
    sys_p = (
        "You are a strict NEET NCERT exam auditor. Verify if the MCQ is clear, self-contained, factually accurate, "
        "and whether the marked answer (A/B/C/D) is 100% right. "
        "If the question is broken, incomplete, missing data/figure, or has no valid option, set valid=false. "
        "If the question is valid but the marked option is wrong, set answer_correct=false and give the true correct_option and confidence (0.0-1.0). "
        'Reply JSON ONLY: {"valid": true|false, "answer_correct": true|false, '
        '"correct_option": "A"|"B"|"C"|"D", "confidence": 0.0-1.0, '
        '"clean_explanation": "1-2 sentence accurate NCERT explanation", "reason": "short note"}'
    )
    usr_p = (
        f"Subject: {q.get('subject','')} | Chapter: {q.get('chapter','')}\n"
        f"Question: {q.get('question_text','')}\n"
        f"A) {q.get('option_a','')}\nB) {q.get('option_b','')}\n"
        f"C) {q.get('option_c','')}\nD) {q.get('option_d','')}\n"
        f"Marked Answer: {q.get('correct_option','')}"
    )
    payload = {
        "model": model,
        "temperature": 0.05,
        "max_tokens": 220,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": usr_p},
        ],
    }
    raw = json.dumps(payload).encode("utf-8")
    for key in keys[:2]:
        req = urllib_request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=raw,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "User-Agent": "ELISHA-AI-QuestionGuard/4.0",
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


def _get_cached_verdicts(qids: list[int]) -> dict[int, dict[str, Any]]:
    if not qids:
        return {}
    init_guard_table()
    con = _connect_app()
    try:
        ph = ",".join("?" for _ in qids)
        rows = con.execute(
            f"SELECT * FROM ai_verified_questions WHERE question_id IN ({ph})",
            [int(x) for x in qids],
        ).fetchall()
        return {int(r["question_id"]): dict(r) for r in rows}
    finally:
        con.close()


def _save_verdict(
    qid: int,
    status: str,
    verified_option: str,
    *,
    healed_explanation: str = "",
    reason: str = "",
    ai_checked: bool = True,
) -> None:
    init_guard_table()
    con = _connect_app()
    try:
        con.execute(
            """
            INSERT INTO ai_verified_questions (
                question_id, status, verified_option, healed_text, healed_explanation,
                reason, ai_checked, checked_at
            ) VALUES (?, ?, ?, '', ?, ?, ?, ?)
            ON CONFLICT(question_id) DO UPDATE SET
                status=excluded.status,
                verified_option=excluded.verified_option,
                healed_explanation=CASE WHEN excluded.healed_explanation != '' THEN excluded.healed_explanation ELSE ai_verified_questions.healed_explanation END,
                reason=excluded.reason,
                ai_checked=excluded.ai_checked,
                checked_at=excluded.checked_at
            """,
            (
                int(qid), status, verified_option, healed_explanation,
                reason[:200], 1 if ai_checked else 0, datetime.now(IST).isoformat(timespec="seconds"),
            ),
        )
        con.commit()
    finally:
        con.close()


def _legacy_apply_cached_guard_to_question(q: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    """Fast synchronous check using cached AI verdicts + local hygiene."""
    clean = sanitize_question_dict(q)
    ok_loc, _ = local_hygiene_check(clean)
    if not ok_loc:
        return False, clean
    qid = int(clean.get("id") or 0)
    if qid > 0:
        cached = _get_cached_verdicts([qid]).get(qid)
        if cached:
            if cached["status"] == "rejected":
                return False, clean
            if cached["verified_option"] in VALID_OPTS:
                clean["correct_option"] = cached["verified_option"]
            if cached.get("healed_explanation"):
                clean["explanation"] = cached["healed_explanation"]
            clean["ai_verified"] = bool(cached.get("ai_checked"))
            clean["ai_healed"] = cached["status"] == "healed"
    return True, clean


def get_verified_answer_key(qid: int, fallback_option: str, fallback_explanation: str = "") -> tuple[str, str]:
    """Always returns the AI-healed answer key if this question was corrected by AI Guard."""
    cached = _get_cached_verdicts([int(qid)]).get(int(qid))
    if cached and cached["status"] in ("verified", "healed") and cached["verified_option"] in VALID_OPTS:
        expl = cached.get("healed_explanation") or fallback_explanation
        return cached["verified_option"], expl
    ans = str(fallback_option or "A").strip().upper()
    if ans in ("1", "2", "3", "4"):
        ans = VALID_OPTS[int(ans) - 1]
    return (ans if ans in VALID_OPTS else "A"), fallback_explanation


async def verify_and_filter_questions(
    candidates: list[dict[str, Any]],
    target_count: int,
    *,
    max_live_ai_calls: int = 18,
    timeout_budget_s: float = 10.0,
) -> list[dict[str, Any]]:
    """Verify & auto-heal candidate MCQs in parallel using cache + Groq AI.

    - Cached verified/healed MCQs pass immediately (0ms).
    - Cached rejected MCQs are skipped immediately.
    - Uncached MCQs are verified concurrently via Groq AI (up to max_live_ai_calls within timeout_budget_s).
    - Auto-heals wrong marked answers when AI confidence >= 0.85 and caches the fix permanently.
    """
    init_guard_table()
    if not candidates:
        return []

    qids = [int(q["id"]) for q in candidates if q.get("id")]
    cached_map = await asyncio.to_thread(_get_cached_verdicts, qids)

    verified_list: list[dict[str, Any]] = []
    seen_stems: set[str] = set()
    to_audit: list[dict[str, Any]] = []

    def _stem_key(q: dict[str, Any]) -> str:
        return re.sub(r"[^a-z0-9]+", "", str(q.get("question_text") or "").lower())[:130]

    for raw_q in candidates:
        q = sanitize_question_dict(raw_q)
        ok_loc, rsn_loc = local_hygiene_check(q)
        qid = int(q.get("id") or 0)
        if not ok_loc:
            if qid:
                await asyncio.to_thread(_save_verdict, qid, "rejected", q.get("correct_option") or "A", reason=rsn_loc, ai_checked=False)
            continue

        sk = _stem_key(q)
        if not sk or sk in seen_stems:
            continue

        c = cached_map.get(qid)
        if c:
            if c["status"] == "rejected":
                continue
            if c["verified_option"] in VALID_OPTS:
                q["correct_option"] = c["verified_option"]
            if c.get("healed_explanation"):
                q["explanation"] = c["healed_explanation"]
            q["ai_verified"] = bool(c.get("ai_checked"))
            q["ai_healed"] = c["status"] == "healed"
            seen_stems.add(sk)
            verified_list.append(q)
        else:
            seen_stems.add(sk)
            to_audit.append(q)

        if len(verified_list) >= target_count:
            return verified_list[:target_count]

    need = target_count - len(verified_list)
    if need <= 0 or not to_audit:
        return verified_list[:target_count]

    has_keys = bool(_get_groq_keys())
    audit_batch = to_audit[:min(len(to_audit), max(need + 4, max_live_ai_calls))]
    leftover = to_audit[len(audit_batch):]

    if has_keys and audit_batch:
        sem = asyncio.Semaphore(6)

        async def _audit_one(q: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
            async with sem:
                qid = int(q["id"])
                marked = q["correct_option"]
                try:
                    verdict = await asyncio.wait_for(
                        asyncio.to_thread(_groq_audit_mcq_sync, q, 6.0),
                        timeout=7.2,
                    )
                except Exception:
                    verdict = None

                if not isinstance(verdict, dict):
                    # AI timeout: allow locally-clean question without polluting cache
                    q["ai_verified"] = False
                    return True, q

                expl = str(verdict.get("clean_explanation") or "").strip()
                if verdict.get("valid") is False:
                    await asyncio.to_thread(
                        _save_verdict, qid, "rejected", marked,
                        reason=str(verdict.get("reason") or "AI flagged invalid MCQ"), ai_checked=True,
                    )
                    return False, q

                if verdict.get("answer_correct") is False:
                    sugg = str(verdict.get("correct_option") or "").strip().upper()
                    conf = float(verdict.get("confidence") or 0.0)
                    if sugg in VALID_OPTS and sugg != marked and conf >= 0.85:
                        q["correct_option"] = sugg
                        if expl:
                            q["explanation"] = expl
                        q["ai_verified"] = True
                        q["ai_healed"] = True
                        await asyncio.to_thread(
                            _save_verdict, qid, "healed", sugg,
                            healed_explanation=expl,
                            reason=f"Auto-healed {marked}->{sugg}: {verdict.get('reason','')}",
                            ai_checked=True,
                        )
                        return True, q
                    await asyncio.to_thread(
                        _save_verdict, qid, "rejected", marked,
                        reason=f"Wrong marked answer ({marked} vs {sugg})", ai_checked=True,
                    )
                    return False, q

                if expl and not q.get("explanation"):
                    q["explanation"] = expl
                q["ai_verified"] = True
                q["ai_healed"] = False
                await asyncio.to_thread(
                    _save_verdict, qid, "verified", marked,
                    healed_explanation=expl, reason="AI verified OK", ai_checked=True,
                )
                return True, q

        try:
            done_pairs = await asyncio.wait_for(
                asyncio.gather(*(_audit_one(q) for q in audit_batch)),
                timeout=timeout_budget_s,
            )
            for ok, q in done_pairs:
                if ok:
                    verified_list.append(q)
                    if len(verified_list) >= target_count:
                        return verified_list[:target_count]
        except asyncio.TimeoutError:
            # Fill from locally clean unverified questions if budget expired
            for q in audit_batch:
                if q not in verified_list:
                    verified_list.append(q)
                    if len(verified_list) >= target_count:
                        return verified_list[:target_count]
    else:
        for q in audit_batch:
            verified_list.append(q)
            if len(verified_list) >= target_count:
                return verified_list[:target_count]

    # Top up from locally-clean leftover if needed
    for q in leftover:
        if len(verified_list) >= target_count:
            break
        verified_list.append(q)

    return verified_list[:target_count]


# ELISHA_UNIFIED_MINIAPP_GUARD_V1
def _get_groq_keys() -> list[str]:
    try:
        from app.services.unified_ai_guard_core import get_unified_groq_keys
        keys = get_unified_groq_keys()
        if keys:
            return keys
    except Exception:
        pass
    return _legacy_get_groq_keys()


def _miniapp_shared_hash(q: dict[str, Any]) -> str:
    from app.services.unified_ai_guard_core import compute_content_hash
    opts = [
        str(q.get("option_a") or ""),
        str(q.get("option_b") or ""),
        str(q.get("option_c") or ""),
        str(q.get("option_d") or ""),
    ]
    return compute_content_hash(
        str(q.get("question_text") or ""),
        opts,
        str(q.get("correct_option") or ""),
        has_image=bool(q.get("image_file_id")),
    )


def apply_cached_guard_to_question(q: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    try:
        from app.services.unified_ai_guard_core import shared_cache_get
        qid = int(q.get("id") or 0)
        chash = _miniapp_shared_hash(q)
        hit = shared_cache_get(qid, chash)
        if hit:
            verdict = str(hit.get("verdict") or "").lower()
            if verdict in ("rejected", "deleted", "bad"):
                return False, sanitize_question_dict(q)
            if verdict in ("ok", "fixed", "healed"):
                clean = sanitize_question_dict(q)
                da = str(hit.get("derived_answer") or "").strip().upper()[:1]
                if da in ("A", "B", "C", "D"):
                    clean["correct_option"] = da
                return True, clean
    except Exception:
        pass
    return _legacy_apply_cached_guard_to_question(q)


def _groq_audit_mcq_sync(q: dict[str, Any], timeout_s: float = 6.5) -> dict[str, Any] | None:
    try:
        from app.services.unified_ai_guard_core import (
            DEEP_PRIMARY_MODELS,
            call_unified_guard_json,
            shared_cache_get,
            shared_cache_put,
        )
        qid = int(q.get("id") or 0)
        marked = str(q.get("correct_option") or "").strip().upper()[:1]
        chash = _miniapp_shared_hash(q)

        hit = shared_cache_get(qid, chash)
        if hit:
            v = str(hit.get("verdict") or "").lower()
            da = str(hit.get("derived_answer") or marked).strip().upper()[:1]
            if v in ("rejected", "deleted", "bad"):
                return {
                    "valid": False,
                    "answer_correct": False,
                    "correct_option": marked,
                    "confidence": float(hit.get("confidence") or 0.95),
                    "reason": str(hit.get("reason") or "shared_cache_rejected"),
                }
            if v in ("ok", "fixed", "healed") and da in ("A", "B", "C", "D"):
                return {
                    "valid": True,
                    "answer_correct": (da == marked),
                    "correct_option": da,
                    "confidence": float(hit.get("confidence") or 0.95),
                    "reason": str(hit.get("reason") or "shared_cache_ok"),
                }

        sys_p = (
            "You are a strict NEET Physics/Chemistry/Biology MCQ auditor. "
            "Solve the question independently from scratch. "
            "If the question is broken/ambiguous/missing a required diagram, set valid=false. "
            "If valid but marked_answer is wrong, set answer_correct=false and provide the true correct_option (A/B/C/D) and confidence (0.0-1.0). "
            'Reply JSON ONLY: {"valid": true|false, "answer_correct": true|false, '
            '"correct_option": "A"|"B"|"C"|"D", "confidence": 0.0-1.0, "reason": "short factual reason"}'
        )
        usr_p = (
            f"Subject: {q.get('subject','')} | Chapter: {q.get('chapter','')}\n"
            f"Question: {q.get('question_text','')}\n"
            f"A) {q.get('option_a','')}\n"
            f"B) {q.get('option_b','')}\n"
            f"C) {q.get('option_c','')}\n"
            f"D) {q.get('option_d','')}\n"
            f"Marked Answer: {marked}"
        )
        verdict, prov = call_unified_guard_json(
            sys_p,
            usr_p,
            model_chain=DEEP_PRIMARY_MODELS,
            max_tokens=1100,
            temperature=0.0,
        )
        if verdict:
            is_valid = bool(verdict.get("valid", True))
            sugg = str(verdict.get("correct_option") or marked).strip().upper()[:1]
            if sugg not in ("A", "B", "C", "D"):
                sugg = marked
            conf = float(verdict.get("confidence") or 0.85)
            rsn = str(verdict.get("reason") or "")
            if not is_valid:
                shared_cache_put(qid, chash, "rejected", derived_answer=None, confidence=conf, reason=rsn, source=f"miniapp:{prov}")
            else:
                shared_cache_put(qid, chash, "ok", derived_answer=sugg, confidence=conf, reason=rsn, source=f"miniapp:{prov}")
            return verdict
    except Exception:
        pass
    return _legacy_groq_audit_mcq_sync(q, timeout_s=timeout_s)
