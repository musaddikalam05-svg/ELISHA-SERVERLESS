"""app/services/quarantine_zero_error_gate.py — Turbo Zero-Error Self-Healing Quarantine Gate (v2.0).

Pipeline:
  1. Turbo Batch Pass 1 (Blind Independent Solver A — 5 Qs/call): solves from scratch without seeing stored key.
  2. Turbo Batch Pass 2 (Cross-Provider / Different-Model Verifier B — 5 Qs/call): independently verifies Pass 1 + 300+ char explanation.
  3. Stage 3 Auto-Editor -> Re-Double-Verify (Self-Healing):
     - Any flawed, incomplete, ambiguous, or Pass 1 != Pass 2 conflict question is NOT blindly thrown away!
     - Auto-Editor AI repairs the question/options/key/explanation cleanly (100% NCERT-accurate, self-contained, Unicode math).
     - The repaired question MUST pass BOTH Blind Pass 1 AND Cross-Provider Pass 2 (100% agreement + 300+ char Why Correct & Why Wrong)
       before promotion into live `question_bank`.
     - Only truly unfixable questions (failed even after Auto-Edit + Double-Verify) are archived into `invalid_question_archive`.
  4. Zero False Rejections on API 429/400: transient API/rate-limit errors NEVER reject a question; Groq 400 auto-retries without json_object.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import logging
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger("elisha.quarantine_gate")

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = ROOT_DIR / "quiz_bot.db"
MIN_EXPLANATION_CHARS = 300

_PROVIDER_COOLDOWN_UNTIL: dict[str, float] = {}
_COOLDOWN_LOCK = threading.Lock()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def compute_question_hash(
    question_text: str,
    option_a: str,
    option_b: str,
    option_c: str,
    option_d: str,
    correct_option: str,
) -> str:
    norm = lambda s: re.sub(r"\s+", " ", str(s or "").strip()).lower()
    payload = "|".join([
        norm(question_text),
        norm(option_a),
        norm(option_b),
        norm(option_c),
        norm(option_d),
        norm(correct_option).upper(),
    ])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def ensure_gate_tables(con: sqlite3.Connection) -> None:
    con.execute(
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
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_v27_quar_status ON quarantine_question_bank(status, subject)"
    )
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS invalid_question_archive (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quiz_run_id INTEGER,
            question_id INTEGER,
            bank_id INTEGER,
            subject TEXT,
            chapter TEXT,
            question_text TEXT NOT NULL,
            option_a TEXT,
            option_b TEXT,
            option_c TEXT,
            option_d TEXT,
            correct_option TEXT,
            explanation TEXT,
            reason TEXT,
            review_json TEXT,
            archived_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def migrate_all_question_bank_to_quarantine(db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, int]:
    """Atomically move ALL rows from `question_bank` into `quarantine_question_bank` (preserving full metadata)."""
    db_path = Path(db_path)
    con = sqlite3.connect(str(db_path), timeout=60.0)
    con.row_factory = sqlite3.Row
    try:
        ensure_gate_tables(con)
        qb_cols = [r[1] for r in con.execute("PRAGMA table_info(question_bank)").fetchall()]
        rows = con.execute("SELECT * FROM question_bank ORDER BY id ASC").fetchall()
        total_qb = len(rows)

        if total_qb == 0:
            q_cnt = int(con.execute("SELECT COUNT(*) FROM quarantine_question_bank WHERE status='quarantined'").fetchone()[0])
            return {"moved": 0, "skipped_dup": 0, "qb_remaining": 0, "quarantine_pending": q_cnt}

        existing_hashes: set[str] = set()
        for qr in con.execute("SELECT question_text, options_json FROM quarantine_question_bank").fetchall():
            try:
                opts = json.loads(qr["options_json"] or "[]")
                if len(opts) == 4:
                    sig = hashlib.sha256(
                        (re.sub(r"\s+", " ", str(qr["question_text"]).strip().lower())
                         + "|" + "|".join(re.sub(r"\s+", " ", str(o).strip().lower()) for o in opts)).encode("utf-8")
                    ).hexdigest()
                    existing_hashes.add(sig)
            except Exception:
                pass

        now_iso = utc_now_iso()
        moved = 0
        skipped_dup = 0

        with con:
            for row in rows:
                rd = {c: row[c] for c in qb_cols}
                qtext = str(rd.get("question_text") or "").strip()
                opts = [
                    str(rd.get("option_a") or "").strip(),
                    str(rd.get("option_b") or "").strip(),
                    str(rd.get("option_c") or "").strip(),
                    str(rd.get("option_d") or "").strip(),
                ]
                sig = hashlib.sha256(
                    (re.sub(r"\s+", " ", qtext.lower())
                     + "|" + "|".join(re.sub(r"\s+", " ", o.lower()) for o in opts)).encode("utf-8")
                ).hexdigest()
                if sig in existing_hashes:
                    skipped_dup += 1
                    continue
                existing_hashes.add(sig)

                con.execute(
                    """
                    INSERT INTO quarantine_question_bank (
                        orig_question_id, subject, chapter, question_text, options_json,
                        correct_option, explanation, raw_row_json, failure_reason, verifier_notes,
                        status, heal_attempts, promoted_question_id, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'quarantined', 0, 0, ?, ?)
                    """,
                    (
                        int(rd.get("id") or 0),
                        str(rd.get("subject") or "Mixed").strip() or "Mixed",
                        str(rd.get("chapter") or "General").strip() or "General",
                        qtext,
                        json.dumps(opts, ensure_ascii=False),
                        str(rd.get("correct_option") or "A").strip().upper()[:1] or "A",
                        str(rd.get("explanation") or "").strip(),
                        json.dumps(rd, ensure_ascii=False, default=str),
                        "full_bank_quarantine_reverify",
                        "",
                        now_iso,
                        now_iso,
                    ),
                )
                moved += 1

            con.execute("DELETE FROM question_bank")

        qb_rem = int(con.execute("SELECT COUNT(*) FROM question_bank").fetchone()[0])
        q_pend = int(con.execute("SELECT COUNT(*) FROM quarantine_question_bank WHERE status='quarantined'").fetchone()[0])
        return {
            "moved": moved,
            "skipped_dup": skipped_dup,
            "qb_remaining": qb_rem,
            "quarantine_pending": q_pend,
        }
    finally:
        con.close()


def rescue_rejected_to_quarantine(db_path: Path | str = DEFAULT_DB_PATH, *, include_all_rejected: bool = True) -> dict[str, int]:
    """Rescue false-rejected & repairable rejected_permanent rows back to `quarantined` so Auto-Edit + Double-Verify can heal & promote them!"""
    db_path = Path(db_path)
    con = sqlite3.connect(str(db_path), timeout=45.0)
    try:
        ensure_gate_tables(con)
        now_iso = utc_now_iso()
        with con:
            if include_all_rejected:
                cur = con.execute(
                    """
                    UPDATE quarantine_question_bank
                    SET status = 'quarantined',
                        heal_attempts = 0,
                        verifier_notes = 'rescued_for_v2_auto_edit_and_double_verify',
                        updated_at = ?
                    WHERE status = 'rejected_permanent'
                    """,
                    (now_iso,),
                )
                rescued = int(cur.rowcount or 0)
                # Clear invalid_question_archive entries that correspond to rescued bank_ids so no stale archive duplicates remain
                con.execute(
                    "DELETE FROM invalid_question_archive WHERE bank_id IN "
                    "(SELECT id FROM quarantine_question_bank WHERE status='quarantined')"
                )
            else:
                cur = con.execute(
                    """
                    UPDATE quarantine_question_bank
                    SET status = 'quarantined',
                        heal_attempts = 0,
                        verifier_notes = 'rescued_false_api_reject',
                        updated_at = ?
                    WHERE status = 'rejected_permanent'
                      AND COALESCE(failure_reason, '') = 'full_bank_quarantine_reverify'
                    """,
                    (now_iso,),
                )
                rescued = int(cur.rowcount or 0)

            # Pause conflicting v27 background loop if present in quiz_bot.db so it NEVER prematurely marks rejected_permanent!
            has_v27_cfg = con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='v27_guard_config'"
            ).fetchone()
            if has_v27_cfg:
                con.execute(
                    "INSERT OR REPLACE INTO v27_guard_config (cfg_key, cfg_value, updated_at) VALUES ('auto_loop_enabled', '0', ?)",
                    (now_iso,),
                )

        pending = int(con.execute("SELECT COUNT(*) FROM quarantine_question_bank WHERE status='quarantined'").fetchone()[0])
        rej_rem = int(con.execute("SELECT COUNT(*) FROM quarantine_question_bank WHERE status='rejected_permanent'").fetchone()[0])
        return {"rescued": rescued, "quarantine_pending": pending, "rejected_remaining": rej_rem}
    finally:
        con.close()


# ==============================================================================
# STRICT EXPLANATION VALIDATOR (300+ CHARS + WHY CORRECT + WHY OTHER 3 WRONG)
# ==============================================================================
def validate_explanation_strict(explanation: str, correct_opt: str) -> tuple[bool, str]:
    """Enforce: >= 300 chars, explains why correct option is right AND why all 3 wrong options are incorrect."""
    exp = re.sub(r"\s+", " ", str(explanation or "").strip())
    corr = str(correct_opt or "").strip().upper()
    if corr not in ("A", "B", "C", "D"):
        return False, "invalid_correct_option"
    if len(exp) < MIN_EXPLANATION_CHARS:
        return False, f"too_short({len(exp)}<{MIN_EXPLANATION_CHARS})"

    wrong_opts = [o for o in ("A", "B", "C", "D") if o != corr]
    missing_opts = []
    for wo in wrong_opts:
        pat = rf"(?i)(?:option\s*\(?{wo}\)?|\({wo}\)|\b{wo}\)\s|\b{wo}\s*[:\-–—])"
        if not re.search(pat, exp):
            missing_opts.append(wo)
    if missing_opts:
        return False, f"missing_wrong_option_reasons({','.join(missing_opts)})"

    low = exp.lower()
    has_correct_reason = any(k in low for k in ("correct", "right", "true", "because", "therefore", "hence", "gives"))
    has_wrong_reason = any(k in low for k in ("incorrect", "wrong", "false", "not ", "whereas", "instead", "fails", "does not", "cannot"))
    if not (has_correct_reason and has_wrong_reason):
        return False, "missing_correct_or_incorrect_contrast"

    return True, "ok"


def format_structured_explanation(
    correct_opt: str,
    why_correct: str,
    why_wrong_map: dict[str, str] | None,
    fallback_explanation: str = "",
) -> str:
    corr = str(correct_opt or "").strip().upper()
    wc = re.sub(r"\s+", " ", str(why_correct or "").strip())
    ww_map = why_wrong_map if isinstance(why_wrong_map, dict) else {}

    wrong_lines: list[str] = []
    for opt in ("A", "B", "C", "D"):
        if opt == corr:
            continue
        reason = ""
        for k in (opt, opt.lower(), f"option_{opt.lower()}", f"Option {opt}", f"({opt})"):
            if ww_map.get(k):
                reason = re.sub(r"\s+", " ", str(ww_map[k]).strip())
                break
        if reason:
            wrong_lines.append(f"• Option ({opt}): {reason}")

    if wc and len(wrong_lines) == 3:
        return (
            f"✅ Why Option ({corr}) is Correct:\n"
            f"{wc}\n\n"
            f"❌ Why Other Options are Incorrect:\n"
            + "\n".join(wrong_lines)
        ).strip()

    return str(fallback_explanation or wc or "").strip()


# ==============================================================================
# MULTI-PROVIDER AI CALLER (SMART COOLDOWNS + GROQ 400 AUTO-FALLBACK!)
# ==============================================================================
def _is_cooling(key: str) -> bool:
    with _COOLDOWN_LOCK:
        return time.monotonic() < _PROVIDER_COOLDOWN_UNTIL.get(key, 0.0)


def _mark_cooldown(key: str, seconds: float) -> None:
    with _COOLDOWN_LOCK:
        _PROVIDER_COOLDOWN_UNTIL[key] = max(_PROVIDER_COOLDOWN_UNTIL.get(key, 0.0), time.monotonic() + seconds)


def _call_groq_model(messages: list[dict[str, Any]], *, model: str, max_tokens: int = 2400) -> tuple[str, str]:
    from app.services.groq_ai import groq_chat_completion

    sig = inspect.signature(groq_chat_completion)
    params = set(sig.parameters.keys())
    has_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())

    def _invoke(use_json_mode: bool) -> Any:
        kw: dict[str, Any] = {
            "messages": messages,
            "model": model,
            "temperature": 0.0,
        }
        if "max_completion_tokens" in params or has_kw:
            kw["max_completion_tokens"] = int(max_tokens)
        elif "max_tokens" in params:
            kw["max_tokens"] = int(max_tokens)
        if use_json_mode and ("response_format" in params or has_kw):
            kw["response_format"] = {"type": "json_object"}
        try:
            return groq_chat_completion(**kw)
        except TypeError:
            kw.pop("response_format", None)
            if "max_completion_tokens" in kw and "max_tokens" in params:
                kw["max_tokens"] = kw.pop("max_completion_tokens")
            return groq_chat_completion(**kw)

    # First try with json_object; on HTTP 400 (json_validate_failed on gpt-oss), immediately retry cleanly without response_format!
    try:
        resp = _invoke(use_json_mode=True)
    except Exception as exc:
        low = str(exc).lower()
        if "400" in low or "json" in low or "badrequest" in type(exc).__name__.lower():
            resp = _invoke(use_json_mode=False)
        else:
            raise

    content = str(resp.choices[0].message.content or "").strip()
    used_model = str(getattr(resp, "model", None) or model)
    return content, used_model


def _call_router_provider(provider: str, messages: list[dict[str, Any]], *, max_tokens: int = 2400) -> tuple[str, str]:
    from app.services.ai_provider_router import chat_completion_compat

    try:
        resp = chat_completion_compat(
            messages,
            provider_order=[provider],
            max_completion_tokens=int(max_tokens),
            temperature=0.0,
            response_format={"type": "json_object"},
        )
    except Exception as exc:
        if "400" in str(exc) or "json" in str(exc).lower():
            resp = chat_completion_compat(
                messages,
                provider_order=[provider],
                max_completion_tokens=int(max_tokens),
                temperature=0.0,
            )
        else:
            raise
    content = str(resp.choices[0].message.content or "").strip()
    used_model = str(getattr(resp, "model", None) or provider)
    return content, used_model


def _extract_json_dict(raw: str) -> dict[str, Any] | None:
    if not raw:
        return None
    txt = str(raw).strip()
    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.I)
    s, e = txt.find("{"), txt.rfind("}")
    if s != -1 and e > s:
        txt = txt[s : e + 1]
    try:
        obj = json.loads(txt)
        return obj if isinstance(obj, dict) else None
    except Exception:
        # Soft trailing-comma repair
        try:
            fixed = re.sub(r",\s*([}\]])", r"\1", txt)
            obj = json.loads(fixed)
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None


def _get_groq_primary_backup() -> tuple[str, str]:
    try:
        from app.services import groq_ai as _gai
        p = str(getattr(_gai, "PRIMARY_MODEL", "openai/gpt-oss-120b") or "openai/gpt-oss-120b")
        b = str(getattr(_gai, "BACKUP_MODEL", "openai/gpt-oss-20b") or "openai/gpt-oss-20b")
        return p, b
    except Exception:
        return "openai/gpt-oss-120b", "openai/gpt-oss-20b"


def _legacy_run_json_pass(
    messages: list[dict[str, Any]],
    *,
    exclude_slot: str = "",
    prefer_different_provider: str = "",
    max_tokens: int = 2400,
) -> tuple[dict[str, Any] | None, str, str, str]:
    """Run one AI pass across healthy non-cooling slots with true Pass-1 vs Pass-2 independence."""
    primary_groq, backup_groq = _get_groq_primary_backup()
    all_slots: list[tuple[str, str, str]] = [
        ("groq_primary", "groq", primary_groq),
        ("groq_llama70b", "groq", "llama-3.3-70b-versatile"),
        ("cloudflare", "cloudflare", "cf-70b"),
        ("groq_backup", "groq", backup_groq),
        ("gemini", "gemini", "gemini-flash"),
    ]
    # Deduplicate same Groq model names if primary/backup == llama-3.3-70b-versatile
    seen_models: set[tuple[str, str]] = set()
    uniq_slots: list[tuple[str, str, str]] = []
    for s_id, prov, mdl in all_slots:
        if (prov, mdl) not in seen_models:
            seen_models.add((prov, mdl))
            uniq_slots.append((s_id, prov, mdl))

    candidates = [s for s in uniq_slots if s[0] != exclude_slot]
    if prefer_different_provider:
        diff_prov = [s for s in candidates if s[1] != prefer_different_provider]
        same_prov = [s for s in candidates if s[1] == prefer_different_provider]
        candidates = diff_prov + same_prov

    last_err = ""
    for slot_id, prov, mdl in candidates:
        if _is_cooling(slot_id):
            continue
        try:
            if prov == "groq":
                raw, used_mdl = _call_groq_model(messages, model=mdl, max_tokens=max_tokens)
            else:
                raw, used_mdl = _call_router_provider(prov, messages, max_tokens=max_tokens)
            parsed = _extract_json_dict(raw)
            if parsed is not None:
                return parsed, f"{prov}:{used_mdl}", slot_id, ""
            last_err = f"{slot_id}: non-JSON response"
        except Exception as exc:
            err_s = str(exc)
            last_err = f"{slot_id}: {type(exc).__name__}: {err_s[:120]}"
            low = err_s.lower()
            if "429" in low or "quota" in low or "rate" in low or "limit" in low:
                # Exhausted Gemini daily quota -> cool down 10 mins so it never stalls the pipeline!
                _mark_cooldown(slot_id, 600.0 if prov == "gemini" else 22.0)
            elif "404" in low or "401" in low or "403" in low or "decommissioned" in low:
                _mark_cooldown(slot_id, 900.0)
            else:
                _mark_cooldown(slot_id, 12.0)
            logger.debug("Gate slot %s failed: %s", slot_id, last_err)

    return None, "", "", last_err


# ==============================================================================
# PROMPTS: PASS 1 (BLIND), PASS 2 (VERIFIER), STAGE 3 (AUTO-EDITOR) + BATCH VERSIONS
# ==============================================================================
_PASS1_BLIND_SYSTEM = """You are a senior NEET-UG / JEE Academic Examiner (Pass 1 — Blind Independent Solver).
Solve the MCQ completely from scratch using strict NCERT Class 11 & 12 facts, exact Physics/Chemistry/Math formulas, units, and signs.

VALIDATION RULES:
1. Check if the question is self-contained, clear, unambiguous, and has EXACTLY ONE indisputably correct option among A, B, C, D.
   - If it references a missing diagram/figure/table/Column list, or 0/2+ options are correct, mark is_valid=false and explain the exact flaw in `invalid_reason`.
2. EXPLANATION REQUIREMENT (MANDATORY — >= 350 CHARACTERS TOTAL!):
   - `why_correct`: Detailed 2-3 sentence NCERT/formula/calculation proof explaining WHY the correct option is right.
   - `why_wrong`: Object containing ALL 3 remaining wrong option letters as keys, each with a specific 1-2 sentence reason WHY it is wrong.
   - Clean Unicode math (², ³, √, ×, ÷, →, θ, Δ, π, ±) — NO raw LaTeX backslashes, NO Markdown **.

Return STRICT JSON ONLY:
{
  "is_valid": true,
  "invalid_reason": "",
  "correct_option": "A|B|C|D",
  "why_correct": "Detailed proof (140+ chars)...",
  "why_wrong": {"B": "...", "C": "...", "D": "..."}
}"""

_PASS2_VERIFIER_SYSTEM = """You are an Independent Chief NEET-UG / JEE Quality Auditor (Pass 2 — Zero-Error Verification Gate).
Another solver (Pass 1) solved this question. Solve it INDEPENDENTLY from scratch and verify 100% accuracy.

STRICT AUDIT RULES:
1. Verify every calculation, formula, sign, SI unit, chemical mechanism, and NCERT Class 11/12 fact independently.
2. Confirm the question is valid, self-contained (no missing figure/column list), unambiguous, and has EXACTLY ONE correct option among A, B, C, D.
3. Verify whether Pass 1's answer is 100% indisputable. If Pass 1 is wrong, output YOUR verified `correct_option`.
4. EXPLANATION REQUIREMENT (MANDATORY — TOTAL >= 350 CHARACTERS!):
   - Provide a rich, accurate `why_correct` AND `why_wrong` with ALL 3 wrong option letters explicitly explained.
   - Clean Unicode math (², ³, √, ×, ÷, →, θ, Δ, π, ±) — NO raw LaTeX backslashes, NO Markdown **.

Return STRICT JSON ONLY:
{
  "is_valid": true,
  "invalid_reason": "",
  "correct_option": "A|B|C|D",
  "agrees_with_pass1": true,
  "why_correct": "Detailed verified explanation...",
  "why_wrong": {"A": "...", "C": "...", "D": "..."}
}"""

_AUTO_EDITOR_SYSTEM = """You are an Expert NEET-UG / JEE Question Auto-Editor (Stage 3 Self-Healer).
A question from our bank failed verification (e.g. missing Column I/II list, wrong option values, ambiguous wording, duplicate options, or dual-AI answer conflict).
Your job is to REPAIR and REWRITE it into a 100% self-contained, crystal-clear, NCERT-accurate, single-correct MCQ on the EXACT SAME Subject and Chapter!

STRICT REPAIR RULES:
1. Keep the exact same Subject and Chapter concept.
2. Fix EVERY flaw mentioned in `flaw_reason`:
   - If Column I / Column II items were missing, write out the COMPLETE Column I (A, B, C, D) and Column II (i, ii, iii, iv) clearly inside `question_text` and make all 4 options valid matching codes with ONE indisputable correct option!
   - If none of the options matched the calculation or 2 options were correct, adjust the question/options cleanly so EXACTLY ONE option is 100% mathematically/scientifically right.
   - If a diagram/graph was missing, rewrite the question as a self-contained text/numerical/conceptual MCQ testing the exact same concept (do NOT say "shown in figure").
3. Provide 4 distinct, non-empty options (`option_a`, `option_b`, `option_c`, `option_d`) and exact `correct_option` (A/B/C/D).
4. Provide a rich 350+ char `why_correct` + `why_wrong` (all 3 wrong options explained).
5. Use clean Unicode math (², ³, √, ×, ÷, →, θ, Δ, π, ±) — NO LaTeX backslashes, NO Markdown **.

Return STRICT JSON ONLY:
{
  "repaired": true,
  "question_text": "...",
  "option_a": "...",
  "option_b": "...",
  "option_c": "...",
  "option_d": "...",
  "correct_option": "A|B|C|D",
  "why_correct": "...",
  "why_wrong": {"B": "...", "C": "...", "D": "..."}
}"""

_BATCH_PASS1_SYSTEM = """You are a senior NEET-UG / JEE Academic Examiner (Batch Pass 1 — Blind Independent Solver).
You are given a JSON list of MCQs (each with an integer `id`). Solve EVERY MCQ independently from scratch using strict NCERT Class 11 & 12 facts and exact formulas.
For EVERY item, return:
- `id`: exact integer id from input
- `is_valid`: true ONLY if self-contained, clear, unambiguous, and has EXACTLY ONE correct option (else false + `invalid_reason`)
- `correct_option`: "A"|"B"|"C"|"D"
- `why_correct`: 2-3 sentence proof (140+ chars)
- `why_wrong`: object explaining ALL 3 remaining wrong option letters (each 1 sentence, total explanation >= 350 chars)
Use clean Unicode math (², ³, √, ×, ÷, →, θ, Δ, π, ±), NO raw LaTeX backslashes, NO Markdown **.

Return STRICT JSON ONLY:
{"results": [{"id": 123, "is_valid": true, "invalid_reason": "", "correct_option": "B", "why_correct": "...", "why_wrong": {"A": "...", "C": "...", "D": "..."}}]}"""

_BATCH_PASS2_SYSTEM = """You are an Independent Chief NEET-UG / JEE Quality Auditor (Batch Pass 2 — Zero-Error Verification Gate).
You are given a JSON list of MCQs along with Pass 1's proposed answers. Solve EVERY MCQ independently from scratch to audit 100% accuracy.
For EVERY item, return:
- `id`: exact integer id from input
- `is_valid`: true ONLY if self-contained, unambiguous, NCERT/formula-accurate, and single-correct (else false + `invalid_reason`)
- `correct_option`: YOUR independently verified "A"|"B"|"C"|"D"
- `why_correct`: rich verified proof (140+ chars)
- `why_wrong`: object explaining ALL 3 wrong option letters (total explanation >= 350 chars)
Use clean Unicode math, NO raw LaTeX backslashes, NO Markdown **.

Return STRICT JSON ONLY:
{"results": [{"id": 123, "is_valid": true, "invalid_reason": "", "correct_option": "B", "why_correct": "...", "why_wrong": {"A": "...", "C": "...", "D": "..."}}]}"""


def _question_prompt_text(row: dict[str, Any], opts: list[str]) -> str:
    return (
        f"Subject: {row.get('subject') or 'NEET'}\n"
        f"Chapter: {row.get('chapter') or 'General'}\n"
        f"Question: {row.get('question_text')}\n"
        f"Option (A): {opts[0]}\n"
        f"Option (B): {opts[1]}\n"
        f"Option (C): {opts[2]}\n"
        f"Option (D): {opts[3]}"
    )


def _extract_opts(row: dict[str, Any]) -> list[str]:
    try:
        opts = json.loads(row.get("options_json") or "[]")
    except Exception:
        opts = []
    if not isinstance(opts, list):
        opts = []
    return [str(o or "").strip() for o in opts[:4]]


def check_match_question_complete(qtext: str, opts: list[str]) -> tuple[bool, str]:
    """Deterministically verify Match-the-Column questions contain BOTH lists inside question_text."""
    qt = str(qtext or "").strip()
    opt_joined = " | ".join(str(o or "") for o in opts)

    has_num = bool(re.search(r"(?:^|[\s|;:])(?:\(1\)|1[.)])\s+\S", qt)) and bool(re.search(r"(?:^|[\s|;:])(?:\(2\)|2[.)])\s+\S", qt))
    has_upper = bool(re.search(r"(?:^|[\s|;:])(?:\(A\)|A[.)])\s+\S", qt)) and bool(re.search(r"(?:^|[\s|;:])(?:\(B\)|B[.)])\s+\S", qt))
    has_lower = bool(re.search(r"(?:^|[\s|;:])(?:\(a\)|a[.)])\s+\S", qt)) and bool(re.search(r"(?:^|[\s|;:])(?:\(b\)|b[.)])\s+\S", qt))
    has_lroman = bool(re.search(r"(?:^|[\s|;:])(?:\(i\)|i[.)])\s+\S", qt)) and bool(re.search(r"(?:^|[\s|;:])(?:\(ii\)|ii[.)])\s+\S", qt))
    has_uroman = bool(re.search(r"(?:^|[\s|;:])(?:\(I\)|I[.)])\s+\S", qt)) and bool(re.search(r"(?:^|[\s|;:])(?:\(II\)|II[.)])\s+\S", qt))
    has_pqrs = bool(re.search(r"(?:^|[\s|;:])(?:\(P\)|P[.)])\s+\S", qt)) and bool(re.search(r"(?:^|[\s|;:])(?:\(Q\)|Q[.)])\s+\S", qt))

    if re.search(r"\b1\s*[-–—→:=]\s*\(?[A-D]\)?\b", opt_joined) and re.search(r"\b2\s*[-–—→:=]\s*\(?[A-D]\)?\b", opt_joined):
        if not has_num:
            return False, "missing_match_column_i(numbered_1_to_4_missing)"
        if not has_upper:
            return False, "missing_match_column_ii(lettered_A_to_D_missing)"
    elif re.search(r"(?:^|[\s,(])A\)?\s*[-–—→:=]\s*\(?[1-5]\)?", opt_joined) and re.search(r"(?:^|[\s,(])B\)?\s*[-–—→:=]\s*\(?[1-5]\)?", opt_joined):
        if not has_upper:
            return False, "missing_match_column_i(lettered_A_to_D_missing)"
        if not has_num:
            return False, "missing_match_column_ii(numbered_1_to_4_missing)"
    elif re.search(r"(?:^|[\s,(])[Aa]\)?\s*[-–—→:=]\s*\(?(?:i|ii|iii|iv)\)?", opt_joined) and re.search(r"(?:^|[\s,(])[Bb]\)?\s*[-–—→:=]\s*\(?(?:i|ii|iii|iv)\)?", opt_joined):
        if not (has_upper or has_lower):
            return False, "missing_match_column_i(lettered_missing)"
        if not has_lroman:
            return False, "missing_match_column_ii(roman_i_to_iv_missing)"
    elif re.search(r"\bI\s*[-–—→:=]\s*\(?[A-D1-4]\)?", opt_joined) and re.search(r"\bII\s*[-–—→:=]\s*\(?[A-D1-4]\)?", opt_joined):
        if not has_uroman:
            return False, "missing_match_column_i(roman_I_to_IV_missing)"
        if not (has_upper or has_num or has_lroman):
            return False, "missing_match_column_ii(second_column_missing)"
    elif re.search(r"\b1\s*[-–—→:=]\s*\(?[a-d]\)?\b", opt_joined) and re.search(r"\b2\s*[-–—→:=]\s*\(?[a-d]\)?\b", opt_joined):
        if not has_num:
            return False, "missing_match_column_i(numbered_missing)"
        if not has_lower:
            return False, "missing_match_column_ii(lettered_a_to_d_missing)"
    elif re.search(r"\b(?:1|A)\s*[-–—→:=]\s*\(?[P-S]\)?", opt_joined) and re.search(r"\b(?:2|B)\s*[-–—→:=]\s*\(?[P-S]\)?", opt_joined):
        if not has_pqrs:
            return False, "missing_match_column_ii(PQRS_missing)"
    elif re.search(r"\b(?:column|list)\s*[-\s]*(?:i|1)\b", qt, re.I) and re.search(r"\b(?:column|list)\s*[-\s]*(?:ii|2)\b", qt, re.I):
        series_count = sum(1 for x in (has_num, has_upper, has_lower, has_lroman, has_uroman, has_pqrs) if x)
        if series_count < 2 and "|" not in qt:
            return False, "missing_match_column_lists"

    return True, "ok"


def audit_and_quarantine_broken_live_bank(db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, int]:
    """Scan live question_bank for broken Match-the-Column / malformed rows and move them to quarantine for Auto-Edit + Double-Verify."""
    db_path = Path(db_path)
    if not db_path.is_file():
        return {"scanned": 0, "pulled_to_quarantine": 0}
    con = sqlite3.connect(str(db_path), timeout=45.0)
    con.row_factory = sqlite3.Row
    try:
        ensure_gate_tables(con)
        cols = [r[1] for r in con.execute("PRAGMA table_info(question_bank)").fetchall()]
        rows = con.execute("SELECT * FROM question_bank ORDER BY id ASC").fetchall()
        pulled = 0
        now_iso = utc_now_iso()
        with con:
            for r in rows:
                rd = {c: r[c] for c in cols}
                qtext = str(rd.get("question_text") or "").strip()
                opts = [
                    str(rd.get("option_a") or "").strip(),
                    str(rd.get("option_b") or "").strip(),
                    str(rd.get("option_c") or "").strip(),
                    str(rd.get("option_d") or "").strip(),
                ]
                fake_row = {
                    "question_text": qtext,
                    "options_json": json.dumps(opts, ensure_ascii=False),
                    "raw_row_json": json.dumps(rd, ensure_ascii=False, default=str),
                }
                ok_st, st_reason = _structural_precheck(fake_row, opts)
                if not ok_st:
                    con.execute(
                        """
                        INSERT INTO quarantine_question_bank (
                            orig_question_id, subject, chapter, question_text, options_json,
                            correct_option, explanation, raw_row_json, failure_reason,
                            verifier_notes, status, heal_attempts, promoted_question_id, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'quarantined', 0, 0, ?, ?)
                        """,
                        (
                            int(rd.get("id") or 0),
                            str(rd.get("subject") or "Mixed"),
                            str(rd.get("chapter") or "General"),
                            qtext,
                            json.dumps(opts, ensure_ascii=False),
                            str(rd.get("correct_option") or "A").strip().upper()[:1] or "A",
                            str(rd.get("explanation") or ""),
                            json.dumps(rd, ensure_ascii=False, default=str),
                            st_reason,
                            "Pulled from live question_bank by v36.1 deterministic Match-Column guard for Auto-Edit",
                            now_iso,
                            now_iso,
                        ),
                    )
                    con.execute("DELETE FROM question_bank WHERE id=?", (int(rd["id"]),))
                    pulled += 1
        return {"scanned": len(rows), "pulled_to_quarantine": pulled}
    finally:
        con.close()


def _structural_precheck(row: dict[str, Any], opts: list[str]) -> tuple[bool, str]:
    qtext = str(row.get("question_text") or "").strip()
    if not qtext or len(qtext) < 12 or len(opts) != 4:
        return False, "malformed_question_or_options"
    if any(not o for o in opts):
        return False, "empty_option"
    if len({re.sub(r"\s+", " ", o.lower()) for o in opts}) < 4:
        return False, "duplicate_options"
    raw_meta = {}
    try:
        raw_meta = json.loads(row.get("raw_row_json") or "{}")
    except Exception:
        raw_meta = {}
    has_img = bool(raw_meta.get("image_file_id"))
    if not has_img and re.search(r"(?i)\b(?:shown in (?:the )?(?:fig|figure|diagram|graph)|given (?:fig|figure|diagram|circuit|graph)|in the adjoining (?:fig|figure))\b", qtext):
        return False, "missing_diagram_reference"
    ok_m, m_reason = check_match_question_complete(qtext, opts)
    if not ok_m:
        return False, m_reason
    return True, "ok"


def _enrich_explanation_if_short(row: dict[str, Any], opts: list[str], ans: str, p1_exp: str, p2_exp: str) -> str:
    ok2, _ = validate_explanation_strict(p2_exp, ans)
    if ok2:
        return p2_exp
    ok1, _ = validate_explanation_strict(p1_exp, ans)
    if ok1:
        return p1_exp

    q_block = _question_prompt_text(row, opts)
    wrong_lets = ", ".join(o for o in "ABCD" if o != ans)
    en_data, _ep, _es, _ee = _run_json_pass(
        [
            {"role": "system", "content": "You are a NEET/JEE faculty writing clear, accurate 380+ char MCQ explanations with why_correct and why_wrong for all 3 wrong options. Return strict JSON only."},
            {
                "role": "user",
                "content": (
                    f"The verified correct answer for this MCQ is Option ({ans}).\n{q_block}\n\n"
                    f"Return strict JSON with >= 380 chars total:\n"
                    f'{{"why_correct": "Detailed 2-3 sentence proof...", "why_wrong": {{all 3 of {wrong_lets}}}}}'
                ),
            },
        ],
        max_tokens=1100,
    )
    if en_data:
        cand = format_structured_explanation(ans, str(en_data.get("why_correct") or ""), en_data.get("why_wrong"), "")
        ok_en, _ = validate_explanation_strict(cand, ans)
        if ok_en:
            return cand
    return ""


# ==============================================================================
# STAGE 3: AUTO-EDITOR -> FULL DOUBLE-VERIFY (PASS 1 BLIND == PASS 2 CROSS-PROVIDER)
# ==============================================================================
def _auto_edit_and_double_verify(row: dict[str, Any], flaw_reason: str) -> dict[str, Any]:
    """Repair a flawed/conflicting question with Auto-Editor AI, then strictly double-verify (Pass 1 == Pass 2) before promoting!"""
    orig_opts = _extract_opts(row)
    while len(orig_opts) < 4:
        orig_opts.append("")

    ed_user = (
        f"Subject: {row.get('subject') or 'NEET'}\n"
        f"Chapter: {row.get('chapter') or 'General'}\n"
        f"Flaw Detected: {flaw_reason}\n\n"
        f"Broken Question: {row.get('question_text')}\n"
        f"Option (A): {orig_opts[0]}\n"
        f"Option (B): {orig_opts[1]}\n"
        f"Option (C): {orig_opts[2]}\n"
        f"Option (D): {orig_opts[3]}\n"
        f"Stored Key: {row.get('correct_option')}\n\n"
        "Repair this MCQ completely so it is 100% self-contained, accurate, unambiguous, single-correct, and has a 350+ char explanation."
    )
    ed_data, ed_prov, ed_slot, ed_err = _run_json_pass(
        [
            {"role": "system", "content": _AUTO_EDITOR_SYSTEM},
            {"role": "user", "content": ed_user},
        ],
        max_tokens=1500,
    )
    if ed_data is None:
        return {"verdict": "retry", "reason": f"auto_edit_api_error: {ed_err}", "notes": ed_err}

    if not bool(ed_data.get("repaired", True)):
        return {
            "verdict": "reject",
            "reason": f"unrepairable({flaw_reason[:120]})",
            "notes": f"Auto-Editor({ed_prov}) could not repair: {flaw_reason}",
        }

    new_q = str(ed_data.get("question_text") or "").strip()
    new_opts = [
        str(ed_data.get("option_a") or "").strip(),
        str(ed_data.get("option_b") or "").strip(),
        str(ed_data.get("option_c") or "").strip(),
        str(ed_data.get("option_d") or "").strip(),
    ]
    new_ans = str(ed_data.get("correct_option") or "").strip().upper()[:1]

    edited_row = dict(row)
    edited_row["question_text"] = new_q
    edited_row["options_json"] = json.dumps(new_opts, ensure_ascii=False)
    edited_row["correct_option"] = new_ans
    ok_st, st_reason = _structural_precheck(edited_row, new_opts)
    if not ok_st or new_ans not in ("A", "B", "C", "D"):
        return {
            "verdict": "reject",
            "reason": f"auto_edit_malformed({st_reason})",
            "notes": f"Auto-Edit output failed structural check: {st_reason}",
        }

    # STRICT DOUBLE-VERIFY ON THE EDITED QUESTION (Pass 1 Blind == Pass 2 Cross-Provider!)
    recheck = verify_single_quarantine_row(edited_row, allow_auto_edit=False)
    if recheck.get("verdict") == "promote":
        recheck["was_auto_edited"] = True
        recheck["edited_question_text"] = new_q
        recheck["edited_options"] = new_opts
        recheck["notes"] = f"AUTO-EDITED({ed_prov}) & DOUBLE-VERIFIED | {recheck.get('notes', '')}"
        return recheck

    if recheck.get("verdict") == "retry":
        return recheck

    return {
        "verdict": "reject",
        "reason": f"post_edit_reject({flaw_reason[:80]} -> {recheck.get('reason', '')[:90]})",
        "notes": f"Failed even after Auto-Edit({ed_prov}): {recheck.get('notes', '')}",
        "review_obj": {"original_flaw": flaw_reason, "auto_edit": ed_data, "recheck": recheck.get("review_obj")},
    }


def verify_single_quarantine_row(row: dict[str, Any], *, allow_auto_edit: bool = True) -> dict[str, Any]:
    """Run strict 2-Stage Verification on one row, with Stage 3 Auto-Edit -> Double-Verify rescue if flawed!"""
    opts = _extract_opts(row)
    ok_st, st_reason = _structural_precheck(row, opts)
    if not ok_st:
        if allow_auto_edit:
            return _auto_edit_and_double_verify(row, st_reason)
        return {"verdict": "reject", "reason": st_reason, "notes": f"Structural failure: {st_reason}"}

    q_block = _question_prompt_text(row, opts)

    # PASS 1: BLIND INDEPENDENT SOLVER
    p1_data, p1_prov, p1_slot, p1_err = _run_json_pass(
        [
            {"role": "system", "content": _PASS1_BLIND_SYSTEM},
            {"role": "user", "content": f"Solve this MCQ independently from scratch:\n\n{q_block}"},
        ],
        max_tokens=1300,
    )
    if p1_data is None:
        return {"verdict": "retry", "reason": f"pass1_api_error: {p1_err}", "notes": p1_err}

    p1_valid = bool(p1_data.get("is_valid", True))
    p1_ans = str(p1_data.get("correct_option") or "").strip().upper()[:1]
    if not p1_valid or p1_ans not in ("A", "B", "C", "D"):
        reason = str(p1_data.get("invalid_reason") or "pass1_marked_invalid").strip()
        if allow_auto_edit:
            return _auto_edit_and_double_verify(row, f"pass1_invalid: {reason[:140]}")
        return {
            "verdict": "reject",
            "reason": f"pass1_invalid: {reason[:160]}",
            "notes": f"Pass1({p1_prov}) rejected: {reason}",
            "review_obj": {"pass1": p1_data, "p1_provider": p1_prov},
        }

    p1_exp = format_structured_explanation(
        p1_ans,
        str(p1_data.get("why_correct") or ""),
        p1_data.get("why_wrong"),
        str(p1_data.get("explanation") or ""),
    )

    # PASS 2: CROSS-PROVIDER / DIFFERENT-MODEL INDEPENDENT VERIFIER
    p1_prov_family = p1_prov.split(":", 1)[0]
    p2_user = (
        f"{q_block}\n\n"
        f"Pass 1 Proposed Answer: Option ({p1_ans})\n"
        f"Original Stored Answer: Option ({str(row.get('correct_option') or '?').strip().upper()})\n"
        f"Pass 1 Draft Explanation:\n{p1_exp}\n\n"
        "Solve independently from scratch and return strict JSON verification + complete 350+ char why_correct & why_wrong."
    )
    p2_data, p2_prov, _p2_slot, p2_err = _run_json_pass(
        [
            {"role": "system", "content": _PASS2_VERIFIER_SYSTEM},
            {"role": "user", "content": p2_user},
        ],
        exclude_slot=p1_slot,
        prefer_different_provider=p1_prov_family,
        max_tokens=1400,
    )
    if p2_data is None:
        return {"verdict": "retry", "reason": f"pass2_api_error: {p2_err}", "notes": p2_err}

    p2_valid = bool(p2_data.get("is_valid", True))
    p2_ans = str(p2_data.get("correct_option") or "").strip().upper()[:1]
    if not p2_valid or p2_ans not in ("A", "B", "C", "D"):
        reason = str(p2_data.get("invalid_reason") or "pass2_marked_invalid").strip()
        if allow_auto_edit:
            return _auto_edit_and_double_verify(row, f"pass2_invalid: {reason[:140]}")
        return {
            "verdict": "reject",
            "reason": f"pass2_invalid: {reason[:160]}",
            "notes": f"Pass1({p1_prov})={p1_ans}, Pass2({p2_prov}) rejected: {reason}",
            "review_obj": {"pass1": p1_data, "pass2": p2_data, "p1_provider": p1_prov, "p2_provider": p2_prov},
        }

    if p1_ans != p2_ans:
        if allow_auto_edit:
            return _auto_edit_and_double_verify(row, f"dual_ai_conflict(pass1={p1_ans}, pass2={p2_ans})")
        return {
            "verdict": "reject",
            "reason": f"dual_ai_conflict(pass1={p1_ans},pass2={p2_ans})",
            "notes": f"Conflict: Pass1({p1_prov})={p1_ans} vs Pass2({p2_prov})={p2_ans}",
            "review_obj": {"pass1": p1_data, "pass2": p2_data, "p1_provider": p1_prov, "p2_provider": p2_prov},
        }

    p2_exp = format_structured_explanation(
        p2_ans,
        str(p2_data.get("why_correct") or ""),
        p2_data.get("why_wrong"),
        str(p2_data.get("explanation") or ""),
    )
    final_exp = _enrich_explanation_if_short(row, opts, p2_ans, p1_exp, p2_exp)
    if not final_exp:
        return {
            "verdict": "retry",
            "reason": "explanation_validation_failed",
            "notes": f"Answers matched ({p2_ans}) but explanation failed 300+ char check; will retry",
        }

    return {
        "verdict": "promote",
        "correct_option": p2_ans,
        "explanation": final_exp,
        "notes": f"100% Confirmed: Pass1({p1_prov})={p1_ans} == Pass2({p2_prov})={p2_ans} | exp={len(final_exp)} chars",
        "p1_provider": p1_prov,
        "p2_provider": p2_prov,
    }


# ==============================================================================
# TURBO BATCH VERIFIER (5 QUESTIONS PER API CALL -> 5x-10x FASTER!)
# ==============================================================================
def verify_quarantine_batch(rows: list[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Verify a chunk of 3-5 quarantine rows in just 2 batch API calls (Pass 1 + Pass 2),
    falling back to Stage 3 Auto-Edit -> Double-Verify ONLY for flagged/conflicting rows!"""
    if len(rows) <= 1:
        return [(r, verify_single_quarantine_row(r)) for r in rows]

    results_by_id: dict[int, dict[str, Any]] = {}
    valid_for_p1: list[tuple[dict[str, Any], list[str]]] = []

    for r in rows:
        qid = int(r["id"])
        opts = _extract_opts(r)
        ok_st, st_reason = _structural_precheck(r, opts)
        if not ok_st:
            # Send straight to Auto-Edit -> Double-Verify!
            results_by_id[qid] = _auto_edit_and_double_verify(r, st_reason)
        else:
            valid_for_p1.append((r, opts))

    if not valid_for_p1:
        return [(r, results_by_id[int(r["id"])]) for r in rows]

    # ---------- BATCH PASS 1 (BLIND INDEPENDENT SOLVER) ----------
    p1_payload = [
        {
            "id": int(r["id"]),
            "subject": str(r.get("subject") or "NEET"),
            "chapter": str(r.get("chapter") or "General"),
            "question": str(r.get("question_text") or ""),
            "A": opts[0], "B": opts[1], "C": opts[2], "D": opts[3],
        }
        for r, opts in valid_for_p1
    ]
    p1_json, p1_prov, p1_slot, p1_err = _run_json_pass(
        [
            {"role": "system", "content": _BATCH_PASS1_SYSTEM},
            {"role": "user", "content": json.dumps(p1_payload, ensure_ascii=False)},
        ],
        max_tokens=min(4096, 950 * len(valid_for_p1)),
    )

    p1_map: dict[int, dict[str, Any]] = {}
    if p1_json and isinstance(p1_json.get("results"), list):
        for item in p1_json["results"]:
            if isinstance(item, dict) and str(item.get("id", "")).isdigit():
                p1_map[int(item["id"])] = item

    # If batch JSON completely failed due to API/rate-limit, return retry cleanly (or single fallback if partial)
    if not p1_map:
        if p1_json is None:
            for r, _ in valid_for_p1:
                results_by_id[int(r["id"])] = {"verdict": "retry", "reason": f"batch_p1_api_error: {p1_err}", "notes": p1_err}
            return [(r, results_by_id[int(r["id"])]) for r in rows]
        for r, _ in valid_for_p1:
            results_by_id[int(r["id"])] = verify_single_quarantine_row(r)
        return [(r, results_by_id[int(r["id"])]) for r in rows]

    # Separate Pass-1 valid rows (send to Batch Pass 2) vs Pass-1 invalid rows (send to Stage 3 Auto-Edit!)
    for_p2: list[tuple[dict[str, Any], list[str], str, str]] = []
    for r, opts in valid_for_p1:
        qid = int(r["id"])
        p1_item = p1_map.get(qid)
        if not p1_item:
            results_by_id[qid] = verify_single_quarantine_row(r)
            continue
        p1_valid = bool(p1_item.get("is_valid", True))
        p1_ans = str(p1_item.get("correct_option") or "").strip().upper()[:1]
        if not p1_valid or p1_ans not in ("A", "B", "C", "D"):
            flaw = str(p1_item.get("invalid_reason") or "pass1_marked_invalid").strip()
            results_by_id[qid] = _auto_edit_and_double_verify(r, f"pass1_invalid: {flaw[:140]}")
            continue
        p1_exp = format_structured_explanation(p1_ans, str(p1_item.get("why_correct") or ""), p1_item.get("why_wrong"), "")
        for_p2.append((r, opts, p1_ans, p1_exp))

    # ---------- BATCH PASS 2 (CROSS-PROVIDER / DIFFERENT-MODEL VERIFIER) ----------
    if for_p2:
        p1_family = p1_prov.split(":", 1)[0]
        p2_payload = [
            {
                "id": int(r["id"]),
                "subject": str(r.get("subject") or "NEET"),
                "chapter": str(r.get("chapter") or "General"),
                "question": str(r.get("question_text") or ""),
                "A": opts[0], "B": opts[1], "C": opts[2], "D": opts[3],
                "pass1_answer": p1_ans,
            }
            for r, opts, p1_ans, _ in for_p2
        ]
        p2_json, p2_prov, _p2_slot, p2_err = _run_json_pass(
            [
                {"role": "system", "content": _BATCH_PASS2_SYSTEM},
                {"role": "user", "content": json.dumps(p2_payload, ensure_ascii=False)},
            ],
            exclude_slot=p1_slot,
            prefer_different_provider=p1_family,
            max_tokens=min(4096, 950 * len(for_p2)),
        )
        p2_map: dict[int, dict[str, Any]] = {}
        if p2_json and isinstance(p2_json.get("results"), list):
            for item in p2_json["results"]:
                if isinstance(item, dict) and str(item.get("id", "")).isdigit():
                    p2_map[int(item["id"])] = item

        for r, opts, p1_ans, p1_exp in for_p2:
            qid = int(r["id"])
            p2_item = p2_map.get(qid)
            if not p2_item:
                if p2_json is None:
                    results_by_id[qid] = {"verdict": "retry", "reason": f"batch_p2_api_error: {p2_err}", "notes": p2_err}
                else:
                    results_by_id[qid] = verify_single_quarantine_row(r)
                continue

            p2_valid = bool(p2_item.get("is_valid", True))
            p2_ans = str(p2_item.get("correct_option") or "").strip().upper()[:1]
            if not p2_valid or p2_ans not in ("A", "B", "C", "D"):
                flaw = str(p2_item.get("invalid_reason") or "pass2_marked_invalid").strip()
                results_by_id[qid] = _auto_edit_and_double_verify(r, f"pass2_invalid: {flaw[:140]}")
                continue

            if p1_ans != p2_ans:
                results_by_id[qid] = _auto_edit_and_double_verify(r, f"dual_ai_conflict(pass1={p1_ans}, pass2={p2_ans})")
                continue

            p2_exp = format_structured_explanation(p2_ans, str(p2_item.get("why_correct") or ""), p2_item.get("why_wrong"), "")
            final_exp = _enrich_explanation_if_short(r, opts, p2_ans, p1_exp, p2_exp)
            if not final_exp:
                results_by_id[qid] = {"verdict": "retry", "reason": "explanation_validation_failed", "notes": "Explanation <300 chars; will retry"}
                continue

            results_by_id[qid] = {
                "verdict": "promote",
                "correct_option": p2_ans,
                "explanation": final_exp,
                "notes": f"BATCH-CONFIRMED: P1({p1_prov})={p1_ans} == P2({p2_prov})={p2_ans} | exp={len(final_exp)} chars",
                "p1_provider": p1_prov,
                "p2_provider": p2_prov,
            }

    return [(r, results_by_id.get(int(r["id"]), {"verdict": "retry", "reason": "missing_result", "notes": "retry"})) for r in rows]


# ==============================================================================
# ATOMIC DB PERSISTENCE (SUPPORTS ORIGINAL + AUTO-EDITED PROMOTIONS!)
# ==============================================================================
def _legacy_apply_verification_result(
    con: sqlite3.Connection,
    row: dict[str, Any],
    result: dict[str, Any],
) -> str:
    """Persist promote / reject / retry outcome atomically to SQLite."""
    qid = int(row["id"])
    now_iso = utc_now_iso()
    verdict = result.get("verdict")

    if verdict == "retry":
        # NEVER reject permanently on transient API 429/400 errors!
        con.execute(
            """
            UPDATE quarantine_question_bank
            SET heal_attempts = heal_attempts + 1,
                verifier_notes = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (str(result.get("notes") or "")[:400], now_iso, qid),
        )
        con.commit()
        return "retry"

    was_edited = bool(result.get("was_auto_edited"))
    if was_edited and result.get("edited_options") and len(result["edited_options"]) == 4:
        opts = [str(o or "").strip() for o in result["edited_options"]]
        qtext = str(result.get("edited_question_text") or row["question_text"]).strip()
    else:
        opts = _extract_opts(row)
        while len(opts) < 4:
            opts.append("")
        qtext = str(row["question_text"]).strip()

    raw_meta: dict[str, Any] = {}
    try:
        raw_meta = json.loads(row.get("raw_row_json") or "{}")
    except Exception:
        raw_meta = {}

    if verdict == "promote":
        corr = str(result["correct_option"]).upper()
        exp = str(result["explanation"]).strip()
        subj = str(row.get("subject") or "Mixed").strip() or "Mixed"
        chap = str(row.get("chapter") or "General").strip() or "General"
        qhash = compute_question_hash(qtext, opts[0], opts[1], opts[2], opts[3], corr)
        src_tag = "verified_gate_v2_healed" if was_edited else "verified_gate_v2"

        with con:
            cur = con.execute(
                """
                INSERT OR IGNORE INTO question_bank (
                    subject, chapter, question_text,
                    option_a, option_b, option_c, option_d,
                    correct_option, explanation, image_file_id,
                    question_hash, topic, difficulty, exam_type,
                    question_format, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    subj, chap, qtext,
                    opts[0], opts[1], opts[2], opts[3],
                    corr, exp, raw_meta.get("image_file_id") if not was_edited else None,
                    qhash, raw_meta.get("topic"),
                    str(raw_meta.get("difficulty") or "medium"),
                    str(raw_meta.get("exam_type") or ("JEE" if "math" in subj.lower() else "NEET")),
                    str(raw_meta.get("question_format") or "MCQ"),
                    src_tag,
                ),
            )
            promoted_id = int(cur.lastrowid or 0)
            if promoted_id == 0:
                existing = con.execute("SELECT id FROM question_bank WHERE question_hash = ? LIMIT 1", (qhash,)).fetchone()
                promoted_id = int(existing[0]) if existing else 0

            con.execute(
                """
                UPDATE quarantine_question_bank
                SET status = 'promoted',
                    promoted_question_id = ?,
                    edited_question_text = ?,
                    edited_options_json = ?,
                    edited_correct_option = ?,
                    edited_explanation = ?,
                    verifier_notes = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    promoted_id,
                    qtext if was_edited else "",
                    json.dumps(opts, ensure_ascii=False) if was_edited else "",
                    corr,
                    exp,
                    str(result.get("notes") or "")[:500],
                    now_iso,
                    qid,
                ),
            )
        return "healed_promoted" if was_edited else "promoted"

    # REJECT (Only reached if question was unfixable EVEN AFTER Auto-Edit + Double-Verify!)
    reason = str(result.get("reason") or "rejected_by_gate")[:300]
    review_json = json.dumps(result.get("review_obj") or {"notes": result.get("notes", "")}, ensure_ascii=False, default=str)[:4000]
    with con:
        con.execute(
            """
            INSERT INTO invalid_question_archive (
                quiz_run_id, question_id, bank_id, subject, chapter,
                question_text, option_a, option_b, option_c, option_d,
                correct_option, explanation, reason, review_json
            ) VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(row.get("orig_question_id") or 0), qid,
                str(row.get("subject") or "Mixed"), str(row.get("chapter") or "General"),
                str(row.get("question_text") or ""),
                opts[0], opts[1], opts[2], opts[3],
                str(row.get("correct_option") or ""), str(row.get("explanation") or ""),
                reason, review_json,
            ),
        )
        con.execute(
            """
            UPDATE quarantine_question_bank
            SET status = 'rejected_permanent',
                failure_reason = ?,
                verifier_notes = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (reason, str(result.get("notes") or "")[:500], now_iso, qid),
        )
    return "rejected"


def get_gate_stats(db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any]:
    con = sqlite3.connect(str(Path(db_path).resolve()), timeout=15.0)
    try:
        ensure_gate_tables(con)
        qb_live = int(con.execute("SELECT COUNT(*) FROM question_bank").fetchone()[0])
        q_pending = int(con.execute("SELECT COUNT(*) FROM quarantine_question_bank WHERE status='quarantined'").fetchone()[0])
        q_promoted = int(con.execute("SELECT COUNT(*) FROM quarantine_question_bank WHERE status='promoted'").fetchone()[0])
        q_rejected = int(con.execute("SELECT COUNT(*) FROM quarantine_question_bank WHERE status='rejected_permanent'").fetchone()[0])
        inv_cnt = int(con.execute("SELECT COUNT(*) FROM invalid_question_archive").fetchone()[0])
        subjects = con.execute(
            "SELECT subject, COUNT(*) FROM question_bank GROUP BY subject ORDER BY COUNT(*) DESC"
        ).fetchall()
        return {
            "qb_live": qb_live,
            "quarantine_pending": q_pending,
            "quarantine_promoted": q_promoted,
            "quarantine_rejected": q_rejected,
            "invalid_archive": inv_cnt,
            "live_by_subject": [(str(s or "Unknown"), int(c)) for s, c in subjects],
        }
    finally:
        con.close()


# ELISHA_UNIFIED_QGATE_V1
def _run_json_pass(
    messages: list[dict[str, Any]],
    *args: Any,
    max_tokens: int = 2400,
    **kwargs: Any,
):
    try:
        from app.services.unified_ai_guard_core import run_quarantine_unified_json_pass
        return run_quarantine_unified_json_pass(messages, max_tokens=max_tokens, **kwargs)
    except Exception:
        return _legacy_run_json_pass(messages, *args, max_tokens=max_tokens, **kwargs)


def apply_verification_result(con: sqlite3.Connection, row: dict[str, Any], res: dict[str, Any]):
    outcome = _legacy_apply_verification_result(con, row, res)
    try:
        from app.services.unified_ai_guard_core import compute_content_hash, shared_cache_put

        verdict = str((res or {}).get("verdict") or "").strip().lower()
        if verdict in ("promote", "approve", "healed", "ok", "reject"):
            q_text = str((res or {}).get("question_text") or row.get("question_text") or "")
            opts = [
                str((res or {}).get("option_a") or row.get("option_a") or ""),
                str((res or {}).get("option_b") or row.get("option_b") or ""),
                str((res or {}).get("option_c") or row.get("option_c") or ""),
                str((res or {}).get("option_d") or row.get("option_d") or ""),
            ]
            ans = str((res or {}).get("correct_option") or row.get("correct_option") or "").strip().upper()[:1]
            has_img = bool(row.get("image_file_id"))
            chash = compute_content_hash(q_text, opts, ans, has_image=has_img)

            live_qid = int(row.get("promoted_question_id") or 0)
            if not live_qid:
                try:
                    r2 = con.execute(
                        "SELECT promoted_question_id FROM quarantine_question_bank WHERE id=?",
                        (int(row["id"]),),
                    ).fetchone()
                    if r2 and r2[0]:
                        live_qid = int(r2[0])
                except Exception:
                    pass

            cache_verdict = "rejected" if verdict == "reject" else "ok"
            note = str((res or {}).get("notes") or (res or {}).get("reason") or outcome or "")
            shared_cache_put(
                live_qid or int(row.get("id") or 0),
                chash,
                cache_verdict,
                derived_answer=ans if cache_verdict == "ok" else None,
                confidence=0.98 if cache_verdict == "ok" else 0.92,
                reason=note,
                source="qgate",
            )
    except Exception:
        pass
    return outcome
