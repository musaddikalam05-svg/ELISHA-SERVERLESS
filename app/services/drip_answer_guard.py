"""app/services/drip_answer_guard.py — Self-Healing Multi-Layer NEET MCQ Answer Guard v2.

When a question fails verification in Drip Practice or All-Day Quiz:
  1. FIXABLE ANSWER-KEY MISMATCH (stem & 4 options are valid, only stored key is wrong):
     - Confirmed by blind Pass 1 + independent Pass 2.
     - Updates `correct_option` & `explanation` IN-PLACE in `question_bank` (ZERO duplicate!).
     - Removes any duplicate wrong copy of the same stem if present.
     - Updates the live in-memory question object so the corrected question is sent immediately.
     - Sends a clear Owner DM alert (Old Key -> Fixed Key).
  2. FIXABLE OPTION / STEM DEFECT (e.g., none/multiple options correct, duplicate option — NOT missing diagram):
     - AI generates a clean, NCERT-accurate repaired MCQ + explanation.
     - Repaired MCQ MUST pass Layer 1 Structural Guard + Blind Independent Verification!
     - Replaces the broken row IN-PLACE in `question_bank` (or deletes if a clean duplicate already exists -> ZERO duplicate!).
     - Updates the live in-memory question object & sends Owner DM alert.
  3. UNFIXABLE / MISSING-DIAGRAM QUESTION:
     - Archives the exact original row into `drip_invalid_question_archive` for safety.
     - Permanently DELETES the broken row from `question_bank` so it never appears again.
     - Sends Owner DM alert & auto-skips to the next valid question.
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import contextlib
import hashlib
import html
import json
import logging
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

logger = logging.getLogger("elisha.answer_guard")

OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
OWNER_IDS = _elisha_get_owner_ids()
BASE_DIR = Path(__file__).resolve().parents[2]
QUIZ_DB_PATH = str(BASE_DIR / "quiz_bot.db")
GUARD_DB_PATH = str(BASE_DIR / "data" / "answer_guard_cache.db")

_DB_INIT = False

_NEEDS_IMAGE_RE = re.compile(
    r"(?:\bin\s+the\s+(?:given|above|following|adjacent|adjoining)\s+(?:figure|diagram|graph|circuit|image|picture|chart|sketch)\b|"
    r"\b(?:figure|diagram|graph|circuit)\s+(?:shown|given)\s+(?:below|above|here|alongside)\b|"
    r"\bshown\s+in\s+the\s+(?:figure|diagram|graph|circuit|image|picture)\b|"
    r"\bfrom\s+the\s+(?:given|above)\s+(?:figure|diagram|graph|circuit)\b|"
    r"\bidentify\s+(?:the\s+)?(?:parts?|structures?|organs?)?\s*(?:labelled|labeled|marked)\s+(?:as\s+)?[A-D]\b|"
    r"\b(?:labelled|labeled|marked)\s+as\s+['\"]?[A-D]['\"]?\s*(?:,|and|&)\s*['\"]?[A-D]['\"]?\s+in\s+the\b|"
    r"\bobserve\s+the\s+(?:given\s+)?(?:figure|diagram|graph)\b|"
    r"\brefer\s+to\s+the\s+(?:given\s+)?(?:figure|diagram|graph)\b|"
    r"\[(?:image|figure|diagram)\])",
    re.I,
)

_PLACEHOLDER_OPT_RE = re.compile(
    r"^(?:option\s*[a-d1-4]|opt\s*[a-d1-4]|n/?a|null|none|-+|\.+|\?+)$",
    re.I,
)


# ==============================================================================
# CACHE DB (data/answer_guard_cache.db)
# ==============================================================================
@contextlib.contextmanager
def _guard_db():
    global _DB_INIT
    os.makedirs(os.path.dirname(GUARD_DB_PATH), exist_ok=True)
    con = sqlite3.connect(GUARD_DB_PATH, timeout=15, isolation_level=None)
    con.row_factory = sqlite3.Row
    try:
        if not _DB_INIT:
            con.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS question_guard_cache (
                    question_id INTEGER NOT NULL,
                    content_hash TEXT NOT NULL,
                    verdict TEXT NOT NULL,
                    derived_answer TEXT,
                    confidence REAL DEFAULT 0.0,
                    reason TEXT,
                    notified INTEGER NOT NULL DEFAULT 0,
                    checked_at REAL NOT NULL,
                    PRIMARY KEY (question_id, content_hash)
                );
                CREATE INDEX IF NOT EXISTS idx_qgc_verdict ON question_guard_cache(verdict);
            """)
            _DB_INIT = True
        yield con
    finally:
        con.close()


def _content_hash(stem: str, options: list[str], correct_option: str, has_image: bool) -> str:
    payload = json.dumps(
        {
            "q": " ".join((stem or "").split()).strip(),
            "o": [" ".join((x or "").split()).strip() for x in options],
            "a": (correct_option or "").strip().upper(),
            "img": bool(has_image),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def _bank_question_hash(stem: str) -> str:
    norm = re.sub(r"\s+", " ", (stem or "").strip().lower())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def _cache_get(question_id: int, chash: str) -> dict[str, Any] | None:
    # ELISHA_UNIFIED_GUARD_V1
    try:
        from app.services.unified_ai_guard_core import shared_cache_get
        return shared_cache_get(question_id, chash)
    except Exception:
        pass
    try:
        with _guard_db() as con:
            row = con.execute(
                "SELECT * FROM question_guard_cache WHERE question_id=? AND content_hash=?",
                (int(question_id), chash),
            ).fetchone()
            return dict(row) if row else None
    except Exception:
        return None


def _cache_put(
    question_id: int,
    chash: str,
    verdict: str,
    derived_answer: str,
    confidence: float,
    reason: str,
    notified: int = 0,
) -> None:
    try:
        with _guard_db() as con:
            con.execute(
                "INSERT INTO question_guard_cache "
                "(question_id, content_hash, verdict, derived_answer, confidence, reason, notified, checked_at) "
                "VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT(question_id, content_hash) DO UPDATE SET "
                "verdict=excluded.verdict, derived_answer=excluded.derived_answer, "
                "confidence=excluded.confidence, reason=excluded.reason, "
                "notified=MAX(question_guard_cache.notified, excluded.notified), "
                "checked_at=excluded.checked_at",
                (int(question_id), chash, verdict, derived_answer, float(confidence), reason[:500], int(notified), time.time()),
            )
    except Exception:
        pass


# ==============================================================================
# QUESTION BANK DB MUTATIONS (IN-PLACE UPDATE OR ARCHIVE + DELETE, ZERO DUPLICATES)
# ==============================================================================
def _quiz_db_connect() -> sqlite3.Connection:
    con = sqlite3.connect(QUIZ_DB_PATH, timeout=30)
    con.execute("PRAGMA busy_timeout = 30000")
    con.row_factory = sqlite3.Row
    return con


def _heal_answer_key_in_bank_sync(
    question_id: int,
    new_correct_option: str,
    new_explanation: str | None = None,
) -> tuple[bool, int]:
    """Update correct_option (and explanation) IN-PLACE in question_bank + delete any exact duplicate wrong copies.
    Returns (updated: bool, duplicates_deleted: int).
    """
    if not os.path.isfile(QUIZ_DB_PATH):
        return False, 0
    ans = (new_correct_option or "").strip().upper()
    if ans not in {"A", "B", "C", "D"}:
        return False, 0

    con = _quiz_db_connect()
    try:
        row = con.execute("SELECT * FROM question_bank WHERE id = ?", (int(question_id),)).fetchone()
        if not row:
            return False, 0
        row_d = dict(row)
        exp_to_save = (new_explanation or "").strip() or row_d.get("explanation") or ""

        # Update this exact row in-place (zero duplicate!)
        con.execute(
            "UPDATE question_bank SET correct_option = ?, explanation = ? WHERE id = ?",
            (ans, exp_to_save, int(question_id)),
        )

        # Clean up any duplicate rows in question_bank with identical normalized question_text
        norm_stem = " ".join(str(row_d.get("question_text") or "").split()).strip().lower()
        dups_deleted = 0
        if norm_stem:
            others = con.execute(
                "SELECT id, question_text FROM question_bank WHERE id != ? AND subject = ?",
                (int(question_id), row_d.get("subject") or ""),
            ).fetchall()
            dup_ids = [
                int(o["id"])
                for o in others
                if " ".join(str(o["question_text"] or "").split()).strip().lower() == norm_stem
            ]
            for did in dup_ids:
                con.execute("DELETE FROM question_bank WHERE id = ?", (did,))
                dups_deleted += 1

        con.commit()
        return True, dups_deleted
    except Exception as exc:
        logger.warning("Failed to heal answer key for Q#%s: %s", question_id, exc)
        return False, 0
    finally:
        con.close()


def _heal_full_question_in_bank_sync(
    question_id: int,
    *,
    new_stem: str,
    new_options: list[str],
    new_correct_option: str,
    new_explanation: str,
) -> str:
    """Replace a defective row IN-PLACE in question_bank with a verified repaired MCQ.
    If an identical question already exists in the same (subject, chapter), deletes the broken row
    instead to guarantee ZERO duplicates.
    Returns 'updated' | 'deleted_as_dup' | 'failed'.
    """
    if not os.path.isfile(QUIZ_DB_PATH) or len(new_options) != 4:
        return "failed"
    ans = (new_correct_option or "").strip().upper()
    if ans not in {"A", "B", "C", "D"}:
        return "failed"

    con = _quiz_db_connect()
    try:
        row = con.execute("SELECT * FROM question_bank WHERE id = ?", (int(question_id),)).fetchone()
        if not row:
            return "failed"
        row_d = dict(row)
        new_hash = _bank_question_hash(new_stem)

        # Check UNIQUE(subject, chapter, question_hash) collision before updating
        clash = con.execute(
            "SELECT id FROM question_bank WHERE subject = ? AND chapter = ? AND question_hash = ? AND id != ?",
            (row_d["subject"], row_d["chapter"], new_hash, int(question_id)),
        ).fetchone()
        if clash:
            # A clean copy already exists -> delete the broken duplicate row!
            con.execute("DELETE FROM question_bank WHERE id = ?", (int(question_id),))
            con.commit()
            return "deleted_as_dup"

        con.execute(
            "UPDATE question_bank "
            "SET question_text = ?, option_a = ?, option_b = ?, option_c = ?, option_d = ?, "
            "    correct_option = ?, explanation = ?, question_hash = ? "
            "WHERE id = ?",
            (
                new_stem.strip(),
                new_options[0].strip(),
                new_options[1].strip(),
                new_options[2].strip(),
                new_options[3].strip(),
                ans,
                (new_explanation or "").strip(),
                new_hash,
                int(question_id),
            ),
        )
        con.commit()
        return "updated"
    except Exception as exc:
        logger.warning("Failed to replace Q#%s in question_bank: %s", question_id, exc)
        return "failed"
    finally:
        con.close()


def _archive_and_delete_from_bank_sync(question_id: int, reason: str, ai_review_json: str = "") -> bool:
    """Archive the row into drip_invalid_question_archive and DELETE it permanently from question_bank."""
    if not os.path.isfile(QUIZ_DB_PATH):
        return False
    con = _quiz_db_connect()
    try:
        row = con.execute("SELECT * FROM question_bank WHERE id = ?", (int(question_id),)).fetchone()
        if not row:
            return False
        row_json = json.dumps(dict(row), ensure_ascii=False, default=str)
        # Ensure archive table exists (matches existing ELISHA schema)
        con.execute("""
            CREATE TABLE IF NOT EXISTS drip_invalid_question_archive (
                archive_id INTEGER PRIMARY KEY AUTOINCREMENT,
                question_id INTEGER NOT NULL,
                row_json TEXT NOT NULL,
                reason TEXT NOT NULL,
                ai_review_json TEXT,
                archived_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        con.execute(
            "INSERT INTO drip_invalid_question_archive (question_id, row_json, reason, ai_review_json) "
            "VALUES (?, ?, ?, ?)",
            (int(question_id), row_json, reason[:500], ai_review_json[:2000] if ai_review_json else None),
        )
        con.execute("DELETE FROM question_bank WHERE id = ?", (int(question_id),))
        con.commit()
        return True
    except Exception as exc:
        logger.warning("Failed to archive/delete Q#%s from question_bank: %s", question_id, exc)
        return False
    finally:
        con.close()


def _apply_fix_to_live_object(
    question_obj: Any,
    *,
    stem: str | None = None,
    options: list[str] | None = None,
    correct_option: str | None = None,
    explanation: str | None = None,
) -> None:
    """Update the in-memory question object/dict so the caller immediately sends the FIXED version."""
    if question_obj is None:
        return
    if isinstance(question_obj, dict):
        if stem is not None:
            question_obj["question_text"] = stem
        if options and len(options) == 4:
            question_obj["option_a"] = options[0]
            question_obj["option_b"] = options[1]
            question_obj["option_c"] = options[2]
            question_obj["option_d"] = options[3]
        if correct_option is not None:
            question_obj["correct_option"] = correct_option
        if explanation is not None:
            question_obj["explanation"] = explanation
        return

    with contextlib.suppress(Exception):
        if stem is not None:
            setattr(question_obj, "question_text", stem)
        if options and len(options) == 4:
            setattr(question_obj, "option_a", options[0])
            setattr(question_obj, "option_b", options[1])
            setattr(question_obj, "option_c", options[2])
            setattr(question_obj, "option_d", options[3])
        if correct_option is not None:
            setattr(question_obj, "correct_option", correct_option)
        if explanation is not None:
            setattr(question_obj, "explanation", explanation)


# ==============================================================================
# LAYER 1: INSTANT STRUCTURAL & MISSING-DIAGRAM GUARD
# ==============================================================================
def run_structural_guard(
    stem: str,
    options: list[str],
    correct_option: str,
    has_image: bool = False,
) -> tuple[bool, str, bool]:
    """Returns (is_ok, reason, is_missing_diagram)."""
    q = " ".join((stem or "").split()).strip()
    if len(q) < 12:
        return False, "Question stem is too short or empty.", False

    if not has_image and _NEEDS_IMAGE_RE.search(q):
        return False, "Question references a figure/diagram/graph, but no image is attached.", True

    ans = (correct_option or "").strip().upper()
    if ans not in {"A", "B", "C", "D"}:
        return False, f"Invalid stored correct_option: {correct_option!r}.", False

    if len(options) != 4:
        return False, f"Expected 4 options, got {len(options)}.", False

    norm_opts: list[str] = []
    for idx, raw_o in enumerate(options):
        o = " ".join(str(raw_o or "").split()).strip()
        if not o:
            return False, f"Option {chr(65 + idx)} is empty.", False
        if _PLACEHOLDER_OPT_RE.match(o):
            return False, f"Option {chr(65 + idx)} looks like placeholder text ({o!r}).", False
        norm_opts.append(o.lower())

    if len(set(norm_opts)) < 4:
        return False, "Duplicate answer options detected.", False

    return True, "ok", False


# ==============================================================================
# LAYER 3: BLIND DUAL-PASS AI SOLVER + SELF-HEALING MCQ REPAIR
# ==============================================================================
# ELISHA_DEEP_AUTOGUARD_KEYPOOL_EXPFIX_V12
def _load_groq_keys() -> list[str]:
    keys: list[str] = []

    def _add_key(raw_val: Any) -> None:
        if not raw_val:
            return
        k = str(raw_val).strip().strip('"').strip("'")
        if k and k not in keys:
            keys.append(k)

    # 1. Primary source: ELISHA's API Key Manager pool (get_api_keys("groq"))
    try:
        from app.services.api_key_manager import get_api_keys
        entries = get_api_keys("groq") or []
        for entry in entries:
            if isinstance(entry, str):
                _add_key(entry)
            elif isinstance(entry, dict):
                if entry.get("enabled", True) is False or entry.get("active", True) is False:
                    continue
                _add_key(entry.get("api_key") or entry.get("key") or entry.get("token") or entry.get("value"))
            elif isinstance(entry, (tuple, list)):
                for part in entry:
                    if isinstance(part, str) and (part.startswith("gsk_") or len(part) >= 24):
                        _add_key(part)
            else:
                _add_key(getattr(entry, "api_key", None) or getattr(entry, "key", None))
    except Exception:
        pass

    # 2. Fallback: environment variables
    for env_name in ("GROQ_API_KEYS", "GROQ_API_KEY", "GROQ_KEY"):
        raw = os.getenv(env_name, "").strip()
        if raw:
            for k in re.split(r"[\s,;]+", raw):
                _add_key(k)

    # 3. Fallback: .env file
    env_file = BASE_DIR / ".env"
    if env_file.exists():
        try:
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                kn, kv = line.split("=", 1)
                if kn.strip() in ("GROQ_API_KEY", "GROQ_API_KEYS", "GROQ_KEY"):
                    for k in re.split(r"[\s,;]+", kv.strip()):
                        _add_key(k)
        except Exception:
            pass

    return keys


def _heal_explanation_only_in_bank_sync(question_id: int, new_explanation: str) -> bool:
    exp = str(new_explanation or "").strip()
    if not question_id or not exp:
        return False
    con = _quiz_db_connect()
    try:
        con.execute(
            "UPDATE question_bank SET explanation = ? WHERE id = ?",
            (exp[:1400], int(question_id)),
        )
        con.commit()
        return True
    except Exception:
        return False
    finally:
        con.close()


_DEEP_PRIMARY_MODELS = (
    "openai/gpt-oss-120b",
    "llama-3.3-70b-versatile",
    "openai/gpt-oss-20b",
)
_DEEP_CROSSCHECK_MODELS = (
    "groq/compound",
    "qwen/qwen3-32b",
    "llama-3.3-70b-versatile",
    "openai/gpt-oss-120b",
)
_DEEP_REPAIR_MODELS = (
    "openai/gpt-oss-120b",
    "groq/compound",
    "qwen/qwen3-32b",
    "llama-3.3-70b-versatile",
)


def _extract_json_object_safe(raw_text: str) -> dict[str, Any] | None:
    """Strip <think>...</think> reasoning traces and parse the cleanest JSON object."""
    if not raw_text:
        return None
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", str(raw_text), flags=re.IGNORECASE).strip()
    m_fence = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", cleaned, flags=re.IGNORECASE)
    if m_fence:
        try:
            obj = json.loads(m_fence.group(1))
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    if cleaned.startswith("{") and cleaned.endswith("}"):
        try:
            obj = json.loads(cleaned)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    starts = [i for i, ch in enumerate(cleaned) if ch == "{"]
    for st in reversed(starts):
        depth = 0
        in_str = False
        esc = False
        for en in range(st, len(cleaned)):
            c = cleaned[en]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
                continue
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    cand = cleaned[st : en + 1]
                    try:
                        obj = json.loads(cand)
                        if isinstance(obj, dict):
                            return obj
                    except Exception:
                        break
    return None


def _call_groq_json_sync(
    system_prompt: str,
    user_prompt: str,
    *,
    prefer_model: str | None = None,
    model_chain: tuple[str, ...] | None = None,
    max_tokens: int = 1500,
) -> dict[str, Any] | None:
    models: list[str] = []
    if prefer_model:
        models.append(prefer_model)
    for m in (model_chain or _DEEP_PRIMARY_MODELS):
        if m and m not in models:
            models.append(m)

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    # 1. Primary path: ELISHA's groq_chat_completion (uses api_key_manager pool + rotation + raw JSON!)
    try:
        from app.services.groq_ai import groq_chat_completion
    except Exception:
        groq_chat_completion = None

    if groq_chat_completion is not None:
        for model in models:
            m_low = model.lower()
            is_compound = "compound" in m_low
            is_reasoning = any(k in m_low for k in ("gpt-oss", "qwen3", "deepseek-r1"))
            for use_rf in ([True, False] if not is_compound else [False]):
                kw: dict[str, Any] = {
                    "temperature": 0.0,
                    "max_completion_tokens": max(1400, int(max_tokens)) if is_reasoning else int(max_tokens),
                }
                if is_reasoning:
                    kw["reasoning_effort"] = "medium" if "120b" in m_low else "low"
                if use_rf:
                    kw["response_format"] = {"type": "json_object"}
                try:
                    resp = groq_chat_completion(messages=messages, model=model, **kw)
                    txt = str(((resp.choices[0].message.content) if getattr(resp, "choices", None) else "") or "").strip()
                    parsed = _extract_json_object_safe(txt)
                    if parsed:
                        return parsed
                    break
                except Exception as exc:
                    err_s = str(exc).lower()
                    if use_rf and ("response_format" in err_s or "json" in err_s or "400" in err_s):
                        continue
                    if "reasoning_effort" in err_s and "reasoning_effort" in kw:
                        kw.pop("reasoning_effort", None)
                        try:
                            resp2 = groq_chat_completion(messages=messages, model=model, **kw)
                            txt2 = str(((resp2.choices[0].message.content) if getattr(resp2, "choices", None) else "") or "").strip()
                            parsed2 = _extract_json_object_safe(txt2)
                            if parsed2:
                                return parsed2
                        except Exception:
                            pass
                    break

    # 2. Fallback direct HTTPS using full _load_groq_keys() pool (includes api_key_manager keys!)
    keys = _load_groq_keys()
    if not keys:
        return None

    for model in models:
        m_low = model.lower()
        is_compound = "compound" in m_low
        is_reasoning = any(k in m_low for k in ("gpt-oss", "qwen3", "deepseek-r1"))
        for key in keys[:6]:
            body_dict: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "temperature": 0.0,
            }
            if is_reasoning:
                body_dict["max_completion_tokens"] = max(1400, int(max_tokens))
            else:
                body_dict["max_tokens"] = int(max_tokens)
            if not is_compound:
                body_dict["response_format"] = {"type": "json_object"}

            for use_rf in ([True, False] if not is_compound else [False]):
                if not use_rf:
                    body_dict.pop("response_format", None)
                payload = json.dumps(body_dict).encode("utf-8")
                req = urllib.request.Request(
                    "https://api.groq.com/openai/v1/chat/completions",
                    data=payload,
                    headers={
                        "Authorization": f"Bearer {key}",
                        "Content-Type": "application/json",
                        "User-Agent": "ElishaDeepAutoGuard/3.2",
                    },
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(req, timeout=34) as resp:
                        body = json.loads(resp.read().decode("utf-8", errors="replace"))
                        txt = ((body.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                        parsed = _extract_json_object_safe(txt)
                        if parsed:
                            return parsed
                        break
                except urllib.error.HTTPError as he:
                    if he.code == 400 and use_rf:
                        continue
                    break
                except Exception:
                    break
    # ELISHA_UNIFIED_GUARD_V1_FALLBACK
    try:
        from app.services.unified_ai_guard_core import call_fallback_gemini_or_cf_json
        fb_res = call_fallback_gemini_or_cf_json(system_prompt, user_prompt, max_tokens=max_tokens)
        if fb_res:
            return fb_res
    except Exception:
        pass
    return None


def _check_explanation_consistency_sync(
    stem: str,
    options: list[str],
    verified_answer: str,
    stored_explanation: str,
    subject: str = "",
    chapter: str = "",
) -> dict[str, Any] | None:
    """Verify whether stored_explanation accurately supports verified_answer (catches e.g. Q#44045!)."""
    exp = str(stored_explanation or "").strip()
    idx = {"A": 0, "B": 1, "C": 2, "D": 3}.get(verified_answer.upper(), -1)
    if idx < 0 or idx >= len(options):
        return None
    right_opt_text = options[idx]

    sys_e = (
        "You are a strict NEET-UG NCERT editor auditing a question's stored explanation. "
        "Check if the stored explanation is factually accurate AND clearly matches the verified correct option. "
        "If it is empty, contradicts the correct option, names the wrong molecule/concept, or has wrong math, "
        "mark needs_fix=true and write a crisp, 100% accurate 1-2 sentence NCERT explanation. Return pure JSON only."
    )
    usr_e = (
        f"Subject: {subject or 'NEET'} | Chapter: {chapter or 'General'}\n"
        f"Question: {stem}\n"
        f"A) {options[0]}\nB) {options[1]}\nC) {options[2]}\nD) {options[3]}\n"
        f"Verified Correct Option: {verified_answer}) {right_opt_text}\n"
        f"Stored Explanation: {exp or '(EMPTY)'}\n\n"
        "Return JSON ONLY with exact keys:\n"
        '  "needs_fix": true or false,\n'
        '  "issue": brief reason if needs_fix is true (else empty string),\n'
        '  "fixed_explanation": accurate 1-2 sentence NCERT explanation matching option ' + verified_answer + "."
    )
    return _call_groq_json_sync(sys_e, usr_e, model_chain=_DEEP_PRIMARY_MODELS, max_tokens=900)


def _blind_solve_once_sync(
    stem: str,
    options: list[str],
    subject: str = "",
    chapter: str = "",
    *,
    model_chain: tuple[str, ...] | None = None,
) -> dict[str, Any] | None:
    mcq_text = (
        f"Subject: {subject or 'NEET'} | Chapter: {chapter or 'General'}\n"
        f"Question: {stem}\n"
        f"A) {options[0]}\n"
        f"B) {options[1]}\n"
        f"C) {options[2]}\n"
        f"D) {options[3]}"
    )
    sys1 = (
        "You are a strict, expert NEET-UG Physics, Chemistry & Biology examiner. "
        "Solve the MCQ carefully step-by-step using NCERT facts, exact formulas, units, and sign conventions. "
        "Return pure JSON only."
    )
    usr1 = (
        "Independently solve this NEET MCQ. Evaluate every statement, assertion, reason, or calculation carefully.\n"
        "Return JSON ONLY with exact keys:\n"
        '  "solved_option": "A" | "B" | "C" | "D" | "NONE" | "MULTIPLE",\n'
        '  "confidence": float between 0.0 and 1.0,\n'
        '  "is_well_formed": true or false (false if essential data/diagram is missing or question is ambiguous/corrupt),\n'
        '  "reason": concise 1-2 sentence NCERT explanation.\n\n'
        + mcq_text
    )
    return _call_groq_json_sync(sys1, usr1, model_chain=model_chain or _DEEP_PRIMARY_MODELS)


def _attempt_full_mcq_repair_sync(
    stem: str,
    options: list[str],
    defect_reason: str,
    subject: str = "",
    chapter: str = "",
) -> dict[str, Any] | None:
    """Deep-Reasoning AI Editor: actively repairs flawed/ambiguous/incomplete MCQs and cross-verifies blindly."""
    sys_r = (
        "You are a senior NEET-UG Chief Editor repairing a flawed MCQ from an exam question bank. "
        "Your TOP PRIORITY is to SAVE & FIX the question instead of deleting it whenever scientifically possible! "
        "Examples of what YOU MUST REPAIR:\n"
        "- Ambiguous/missing standard setup (e.g., Wheatstone bridge missing arm positions -> specify adjacent/opposite arms cleanly so the balance formula gives a unique option).\n"
        "- Calculation/sign/unit mismatch or wrong options -> adjust the flawed option(s) or numbers cleanly so EXACTLY ONE option is unambiguously NCERT-correct.\n"
        "- Duplicate options, typo, truncated wording, or Assertion-Reason phrasing bug -> polish cleanly.\n"
        "Rules: Keep the same NEET subject/chapter/concept, each option <= 95 chars, clear stem <= 450 chars, NO diagram required. "
        "ONLY return repairable=false if the question strictly depends on a missing image/graph/figure that cannot be expressed in text. "
        "Return pure JSON only."
    )
    usr_r = (
        f"Subject: {subject or 'NEET'} | Chapter: {chapter or 'General'}\n"
        f"Detected Defect: {defect_reason}\n\n"
        f"Original Question: {stem}\n"
        f"A) {options[0]}\nB) {options[1]}\nC) {options[2]}\nD) {options[3]}\n\n"
        "Return JSON ONLY with exact keys:\n"
        '  "repairable": true or false,\n'
        '  "question_text": repaired clean question string,\n'
        '  "option_a": string, "option_b": string, "option_c": string, "option_d": string,\n'
        '  "correct_option": "A" | "B" | "C" | "D",\n'
        '  "explanation": concise 1-2 sentence NCERT explanation proving why the repaired answer is uniquely right.'
    )
    rep = _call_groq_json_sync(sys_r, usr_r, model_chain=_DEEP_REPAIR_MODELS, max_tokens=1800)
    if not rep or not rep.get("repairable"):
        return None

    new_stem = str(rep.get("question_text") or "").strip()
    new_opts = [
        str(rep.get("option_a") or "").strip(),
        str(rep.get("option_b") or "").strip(),
        str(rep.get("option_c") or "").strip(),
        str(rep.get("option_d") or "").strip(),
    ]
    new_ans = str(rep.get("correct_option") or "").strip().upper()
    new_exp = str(rep.get("explanation") or "").strip()

    ok_s, _, _ = run_structural_guard(new_stem, new_opts, new_ans, has_image=False)
    if not ok_s:
        return None

    check = _blind_solve_once_sync(new_stem, new_opts, subject, chapter, model_chain=_DEEP_CROSSCHECK_MODELS)
    if not check:
        return None
    chk_ans = str(check.get("solved_option") or "").strip().upper()
    try:
        chk_conf = float(check.get("confidence", 0.0) or 0.0)
    except Exception:
        chk_conf = 0.0
    if not bool(check.get("is_well_formed", True)) or chk_ans != new_ans or chk_conf < 0.80:
        return None

    return {
        "question_text": new_stem,
        "options": new_opts,
        "correct_option": new_ans,
        "explanation": new_exp or str(check.get("reason") or ""),
        "confidence": chk_conf,
    }


def _run_blind_dual_ai_audit_sync(
    stem: str,
    options: list[str],
    stored_answer: str,
    subject: str = "",
    chapter: str = "",
) -> dict[str, Any]:
    """Deep Dual-Model Blind Audit (Pass 1: gpt-oss-120b -> Pass 2: groq/compound / qwen3 / llama-70b)."""
    stored = (stored_answer or "").strip().upper()
    p1 = _blind_solve_once_sync(stem, options, subject, chapter, model_chain=_DEEP_PRIMARY_MODELS)
    if not p1:
        return {"status": "api_unavailable", "derived_answer": "", "confidence": 0.0, "reason": "Groq API unavailable"}

    ans1 = str(p1.get("solved_option", "")).strip().upper()
    try:
        conf1 = float(p1.get("confidence", 0.0) or 0.0)
    except Exception:
        conf1 = 0.0
    well1 = bool(p1.get("is_well_formed", True))
    rsn1 = str(p1.get("reason", "")).strip()

    if well1 and ans1 == stored and conf1 >= 0.78:
        return {"status": "valid", "derived_answer": ans1, "confidence": conf1, "reason": f"Deep AI confirmed {stored} ({conf1:.0%}). {rsn1}"}

    mcq_text = (
        f"Subject: {subject or 'NEET'} | Chapter: {chapter or 'General'}\n"
        f"Question: {stem}\n"
        f"A) {options[0]}\nB) {options[1]}\nC) {options[2]}\nD) {options[3]}"
    )
    sys2 = (
        "You are a senior NEET-UG quality auditor using deep factual & mathematical verification. "
        "Re-solve step-by-step from NCERT/physics/chemistry principles and verify whether the stored answer key is right or wrong. "
        "Return pure JSON only."
    )
    usr2 = (
        f"A question bank claims the correct answer is '{stored}', while blind solver Pass 1 derived '{ans1}' ({rsn1}).\n"
        "Re-solve this MCQ completely from scratch. Be strict about NCERT facts, signs, units, and Assertion-Reason logic.\n"
        "Return JSON ONLY with exact keys:\n"
        '  "final_answer": "A" | "B" | "C" | "D" | "NONE" | "MULTIPLE",\n'
        '  "stored_answer_is_correct": true or false,\n'
        '  "is_question_well_formed": true or false,\n'
        '  "confidence": float between 0.0 and 1.0,\n'
        '  "reason": concise 1-2 sentence NCERT explanation of the right answer or defect.\n\n'
        + mcq_text
    )
    p2 = _call_groq_json_sync(sys2, usr2, model_chain=_DEEP_CROSSCHECK_MODELS, max_tokens=1600)
    if not p2:
        if well1 and ans1 in {"A", "B", "C", "D"} and ans1 != stored and conf1 >= 0.88:
            return {"status": "fix_key", "derived_answer": ans1, "confidence": conf1, "reason": rsn1}
        if not well1 or ans1 in {"NONE", "MULTIPLE"}:
            return {"status": "defective", "derived_answer": ans1 or "DEFECTIVE", "confidence": conf1, "reason": rsn1}
        return {"status": "api_unavailable", "derived_answer": ans1, "confidence": conf1, "reason": "Second verification pass unavailable"}

    ans2 = str(p2.get("final_answer", "")).strip().upper()
    stored_ok2 = bool(p2.get("stored_answer_is_correct", False))
    well2 = bool(p2.get("is_question_well_formed", True))
    try:
        conf2 = float(p2.get("confidence", 0.0) or 0.0)
    except Exception:
        conf2 = 0.0
    rsn2 = str(p2.get("reason", "")).strip() or rsn1

    if stored_ok2 and ans2 == stored and well2 and conf2 >= 0.80:
        return {"status": "valid", "derived_answer": stored, "confidence": conf2, "reason": f"Cross-verified {stored} ({conf2:.0%}). {rsn2}"}

    if well2 and ans2 in {"A", "B", "C", "D"} and ans2 != stored and (ans1 == ans2 or conf2 >= 0.85):
        return {
            "status": "fix_key",
            "derived_answer": ans2,
            "confidence": max(conf1, conf2),
            "reason": rsn2,
        }

    derived = ans2 if ans2 in {"A", "B", "C", "D", "NONE", "MULTIPLE"} else (ans1 or "DEFECTIVE")
    return {
        "status": "defective",
        "derived_answer": derived,
        "confidence": max(conf1, conf2),
        "reason": rsn2,
    }


# ==============================================================================
# OWNER DM ALERTS (AUTO-FIXED / AUTO-MODIFIED / DELETED)
# ==============================================================================
async def _send_owner_dm(bot, text_html: str) -> None:
    if bot is None:
        return
    for oid in OWNER_IDS:
        with contextlib.suppress(Exception):
            await bot.send_message(chat_id=oid, text=text_html, parse_mode="HTML")


async def _alert_key_fixed(
    bot, *, source: str, question_id: int, stem: str, options: list[str],
    old_key: str, new_key: str, reason: str, dups_deleted: int = 0,
) -> None:
    opt_lines = "\n".join(
        f"{'✅' if chr(65 + i) == new_key else ('❌' if chr(65 + i) == old_key else '▫️')} "
        f"<b>{chr(65 + i)})</b> {html.escape(str(options[i])[:110])}"
        for i in range(min(4, len(options)))
    )
    dup_note = f"  |  🧹 <b>Dups Removed:</b> <code>{dups_deleted}</code>" if dups_deleted else ""
    msg = (
        f"🛠️ <b>ANSWER GUARD AUTO-FIXED ({html.escape(source)})</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"🆔 <b>Question ID:</b> <code>{question_id}</code>{dup_note}\n"
        f"❌ <b>Old Key:</b> <code>{html.escape(old_key)}</code>  →  ✅ <b>Saved New Key:</b> <code>{html.escape(new_key)}</code>\n"
        f"💬 <b>Reason:</b> {html.escape(reason[:320])}\n\n"
        f"<b>Question:</b>\n<blockquote>{html.escape(stem[:480])}</blockquote>\n"
        f"{opt_lines}\n\n"
        "💾 <i>Updated directly in question_bank (zero duplicate) &amp; sent with the right answer!</i>"
    )
    await _send_owner_dm(bot, msg)


async def _alert_question_modified(
    bot, *, source: str, question_id: int, old_stem: str, new_stem: str,
    new_options: list[str], new_key: str, reason: str,
) -> None:
    opt_lines = "\n".join(
        f"{'✅' if chr(65 + i) == new_key else '▫️'} <b>{chr(65 + i)})</b> {html.escape(str(new_options[i])[:110])}"
        for i in range(min(4, len(new_options)))
    )
    msg = (
        f"✨ <b>ANSWER GUARD REPAIRED &amp; SAVED ({html.escape(source)})</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"🆔 <b>Question ID:</b> <code>{question_id}</code>  |  ✅ <b>Verified Key:</b> <code>{html.escape(new_key)}</code>\n"
        f"🔧 <b>Fixed Defect:</b> {html.escape(reason[:280])}\n\n"
        f"<b>Modified Question:</b>\n<blockquote>{html.escape(new_stem[:480])}</blockquote>\n"
        f"{opt_lines}\n\n"
        "💾 <i>Replaced broken row in question_bank (zero duplicate) &amp; verified by blind AI!</i>"
    )
    await _send_owner_dm(bot, msg)


async def _alert_deleted(
    bot, *, source: str, question_id: int, stem: str, options: list[str],
    stored_key: str, reason: str,
) -> None:
    opt_lines = "\n".join(
        f"<b>{chr(65 + i)})</b> {html.escape(str(options[i])[:110])}"
        for i in range(min(4, len(options)))
    )
    msg = (
        f"🗑️ <b>ANSWER GUARD DELETED DEFECTIVE Q ({html.escape(source)})</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"🆔 <b>Question ID:</b> <code>{question_id}</code>  |  ❌ <b>Stored Key:</b> <code>{html.escape(stored_key)}</code>\n"
        f"💬 <b>Reason:</b> {html.escape(reason[:320])}\n\n"
        f"<b>Deleted Question:</b>\n<blockquote>{html.escape(stem[:480])}</blockquote>\n"
        f"{opt_lines}\n\n"
        "🧹 <i>Permanently removed from question_bank (backup saved in drip_invalid_question_archive) &amp; skipped!</i>"
    )
    await _send_owner_dm(bot, msg)


# ==============================================================================
# PUBLIC ENTRY POINT FOR DRIP PRACTICE & ALL-DAY QUIZ
# ==============================================================================
async def verify_question_before_send(
    bot,
    *,
    question_id: int,
    stem: str,
    options: list[str],
    correct_option: str,
    subject: str = "",
    chapter: str = "",
    has_image: bool = False,
    source: str = "Drip Practice",
    question_obj: Any = None,
) -> tuple[bool, str]:
    """Verify and SELF-HEAL a question before posting to any group.
    - Fixable wrong answer key -> updates question_bank in-place, updates question_obj, DMs owner, returns (True, ...).
    - Fixable MCQ defect -> repairs, blind-verifies, updates question_bank in-place, updates question_obj, DMs owner, returns (True, ...).
    - Unfixable / missing diagram -> archives & deletes from question_bank, DMs owner, returns (False, ...).
    """
    qid = int(question_id or 0)
    opts = [str(o or "") for o in (options or [])]
    stored = (correct_option or "").strip().upper()
    chash = _content_hash(stem, opts, stored, has_image)

    # ── LAYER 1: STRUCTURAL & MISSING-DIAGRAM CHECK ───────────────────────────
    ok_struct, rsn_struct, is_missing_img = run_structural_guard(stem, opts, stored, has_image=has_image)
    if not ok_struct:
        # Missing diagram cannot be repaired without the image -> delete immediately!
        if is_missing_img or len(opts) != 4 or len((stem or "").strip()) < 12:
            deleted = await asyncio.to_thread(_archive_and_delete_from_bank_sync, qid, rsn_struct)
            await asyncio.to_thread(_cache_put, qid, chash, "deleted", "STRUCTURAL", 1.0, rsn_struct, 1)
            await _alert_deleted(
                bot, source=source, question_id=qid, stem=stem, options=opts,
                stored_key=stored, reason=rsn_struct + (" (removed from DB)" if deleted else ""),
            )
            return False, rsn_struct

        # Minor structural defect (e.g. duplicate option / bad stored key) -> try full AI repair!
        repaired = await asyncio.to_thread(_attempt_full_mcq_repair_sync, stem, opts, rsn_struct, subject, chapter)
        if repaired:
            rep_status = await asyncio.to_thread(
                _heal_full_question_in_bank_sync,
                qid,
                new_stem=repaired["question_text"],
                new_options=repaired["options"],
                new_correct_option=repaired["correct_option"],
                new_explanation=repaired["explanation"],
            )
            if rep_status == "updated":
                _apply_fix_to_live_object(
                    question_obj,
                    stem=repaired["question_text"],
                    options=repaired["options"],
                    correct_option=repaired["correct_option"],
                    explanation=repaired["explanation"],
                )
                new_h = _content_hash(repaired["question_text"], repaired["options"], repaired["correct_option"], has_image)
                await asyncio.to_thread(_cache_put, qid, new_h, "valid", repaired["correct_option"], repaired["confidence"], "Auto-repaired & verified", 1)
                await _alert_question_modified(
                    bot, source=source, question_id=qid, old_stem=stem,
                    new_stem=repaired["question_text"], new_options=repaired["options"],
                    new_key=repaired["correct_option"], reason=rsn_struct,
                )
                return True, f"auto_repaired:{repaired['correct_option']}"
            if rep_status == "deleted_as_dup":
                await asyncio.to_thread(_cache_put, qid, chash, "deleted", "DUP", 1.0, "Duplicate broken copy deleted", 1)
                await _alert_deleted(bot, source=source, question_id=qid, stem=stem, options=opts, stored_key=stored, reason="Duplicate broken row deleted (clean copy already in bank).")
                return False, "deleted_duplicate"

        # Repair failed -> archive & delete broken row permanently
        await asyncio.to_thread(_archive_and_delete_from_bank_sync, qid, rsn_struct)
        await asyncio.to_thread(_cache_put, qid, chash, "deleted", "STRUCTURAL", 1.0, rsn_struct, 1)
        await _alert_deleted(bot, source=source, question_id=qid, stem=stem, options=opts, stored_key=stored, reason=rsn_struct)
        return False, rsn_struct

    # ── LAYER 2: PERSISTENT CACHE LOOKUP ──────────────────────────────────────
    cached = await asyncio.to_thread(_cache_get, qid, chash)
    if cached:
        v = str(cached.get("verdict") or "")
        if v == "valid":
            return True, str(cached.get("reason") or "cached valid")
        if v == "deleted":
            return False, str(cached.get("reason") or "cached deleted")
        # Legacy v1 'blocked' entry -> auto-heal or delete it now instead of leaving wrong data in DB!
        if v == "blocked":
            c_ans = str(cached.get("derived_answer") or "").strip().upper()
            c_conf = float(cached.get("confidence") or 0.0)
            c_rsn = str(cached.get("reason") or "Previously flagged wrong answer")
            if c_ans in {"A", "B", "C", "D"} and c_ans != stored and c_conf >= 0.82:
                ok_h, dups_n = await asyncio.to_thread(_heal_answer_key_in_bank_sync, qid, c_ans, c_rsn)
                if ok_h:
                    _apply_fix_to_live_object(question_obj, correct_option=c_ans, explanation=c_rsn)
                    new_h = _content_hash(stem, opts, c_ans, has_image)
                    await asyncio.to_thread(_cache_put, qid, new_h, "valid", c_ans, c_conf, f"Auto-fixed {stored}->{c_ans}", 1)
                    await _alert_key_fixed(
                        bot, source=source, question_id=qid, stem=stem, options=opts,
                        old_key=stored, new_key=c_ans, reason=c_rsn, dups_deleted=dups_n,
                    )
                    return True, f"auto_fixed:{stored}->{c_ans}"

    # ── LAYER 3: BLIND DUAL-PASS AI SOLVER & SELF-HEALER ──────────────────────
    audit = await asyncio.to_thread(_run_blind_dual_ai_audit_sync, stem, opts, stored, subject, chapter)
    status = audit["status"]
    derived = audit["derived_answer"]
    conf = audit["confidence"]
    reason = audit["reason"]

    if status == "valid":
        await asyncio.to_thread(_cache_put, qid, chash, "valid", derived, conf, reason, 0)
        return True, reason

    if status == "fix_key" and derived in {"A", "B", "C", "D"} and derived != stored:
        ok_h, dups_n = await asyncio.to_thread(_heal_answer_key_in_bank_sync, qid, derived, reason)
        if ok_h:
            _apply_fix_to_live_object(question_obj, correct_option=derived, explanation=reason)
            new_h = _content_hash(stem, opts, derived, has_image)
            await asyncio.to_thread(_cache_put, qid, new_h, "valid", derived, conf, f"Auto-fixed {stored}->{derived}: {reason}", 1)
            await _alert_key_fixed(
                bot, source=source, question_id=qid, stem=stem, options=opts,
                old_key=stored, new_key=derived, reason=reason, dups_deleted=dups_n,
            )
            return True, f"auto_fixed:{stored}->{derived}"

    if status in ("defective", "fix_key"):
        # Try full AI repair (rewrite broken options/stem cleanly + blind re-verify)
        repaired = await asyncio.to_thread(_attempt_full_mcq_repair_sync, stem, opts, reason, subject, chapter)
        if repaired:
            rep_status = await asyncio.to_thread(
                _heal_full_question_in_bank_sync,
                qid,
                new_stem=repaired["question_text"],
                new_options=repaired["options"],
                new_correct_option=repaired["correct_option"],
                new_explanation=repaired["explanation"],
            )
            if rep_status == "updated":
                _apply_fix_to_live_object(
                    question_obj,
                    stem=repaired["question_text"],
                    options=repaired["options"],
                    correct_option=repaired["correct_option"],
                    explanation=repaired["explanation"],
                )
                new_h = _content_hash(repaired["question_text"], repaired["options"], repaired["correct_option"], has_image)
                await asyncio.to_thread(_cache_put, qid, new_h, "valid", repaired["correct_option"], repaired["confidence"], "Auto-repaired & verified", 1)
                await _alert_question_modified(
                    bot, source=source, question_id=qid, old_stem=stem,
                    new_stem=repaired["question_text"], new_options=repaired["options"],
                    new_key=repaired["correct_option"], reason=reason,
                )
                return True, f"auto_repaired:{repaired['correct_option']}"
            if rep_status == "deleted_as_dup":
                await asyncio.to_thread(_cache_put, qid, chash, "deleted", "DUP", 1.0, "Duplicate broken row deleted", 1)
                await _alert_deleted(bot, source=source, question_id=qid, stem=stem, options=opts, stored_key=stored, reason="Duplicate broken row removed (clean version already exists).")
                return False, "deleted_duplicate"

        # Unfixable -> archive safely & permanently DELETE wrong row from question_bank!
        await asyncio.to_thread(_archive_and_delete_from_bank_sync, qid, reason, json.dumps(audit, ensure_ascii=False))
        await asyncio.to_thread(_cache_put, qid, chash, "deleted", derived, conf, reason, 1)
        await _alert_deleted(bot, source=source, question_id=qid, stem=stem, options=opts, stored_key=stored, reason=reason)
        return False, reason

    # API unavailable -> fail-open after Layer 1 structural pass so quiz loops never stall
    logger.warning("Answer Guard API unavailable for Q#%s (%s) — allowing after structural check.", qid, reason)
    return True, "api_unavailable_passthrough"

# ==============================================================================
# MANUAL LIBRARY SCANNER & SINGLE-QUESTION DEEP AI AUTO-GUARD HELPER (v12.0)
# ==============================================================================
async def audit_and_heal_question_in_bank(
    bot,
    *,
    question_id: int,
    stem: str,
    options: list[str],
    correct_option: str,
    explanation: str = "",
    subject: str = "",
    chapter: str = "",
    has_image: bool = False,
    source: str = "Manual Library Scan",
    force_fresh: bool = False,
    notify_owner_dm: bool = False,
) -> dict[str, Any]:
    """Deep-verify a question_bank row:
      - Auto-fixes wrong answer keys
      - Auto-edits flawed/ambiguous MCQs (repair-first!)
      - Auto-fixes wrong/contradictory/missing explanations (e.g. Q#44045!)
      - Archives & deletes ONLY genuinely unfixable questions.
    """
    qid = int(question_id or 0)
    stored = str(correct_option or "").strip().upper()
    stored_exp = str(explanation or "").strip()
    opts = [str(o or "").strip() for o in (options or ["", "", "", ""])[:4]]
    while len(opts) < 4:
        opts.append("")

    chash = _content_hash(stem, opts, stored, has_image)
    if not force_fresh and qid > 0:
        cached = await asyncio.to_thread(_cache_get, qid, chash)
        if cached and cached.get("status") == "valid":
            return {
                "status": "cached_valid",
                "old_key": stored,
                "new_key": stored,
                "reason": str(cached.get("reason") or "Already verified in cache."),
            }

    ok_struct, s_reason, can_repair_struct = run_structural_guard(stem, opts, stored, has_image=has_image)
    if not ok_struct:
        if can_repair_struct:
            repaired = await asyncio.to_thread(_attempt_full_mcq_repair_sync, stem, opts, s_reason, subject, chapter)
            if repaired:
                new_stem = repaired["question_text"]
                new_opts = repaired["options"]
                new_ans = repaired["correct_option"]
                new_exp = repaired["explanation"]
                if qid > 0:
                    await asyncio.to_thread(_heal_full_question_in_bank_sync, qid, new_stem, new_opts, new_ans, new_exp)
                    new_hash = _content_hash(new_stem, new_opts, new_ans, has_image)
                    await asyncio.to_thread(
                        _cache_put, qid, new_hash, "valid", stored, new_ans,
                        float(repaired.get("confidence", 0.90)), f"Auto-repaired structural defect: {s_reason}",
                    )
                if notify_owner_dm and bot is not None:
                    await _alert_question_modified(
                        bot, question_id=qid, old_stem=stem, new_stem=new_stem, new_opts=new_opts,
                        old_key=stored, new_key=new_ans, reason=s_reason, source=source,
                    )
                return {
                    "status": "auto_repaired_mcq",
                    "old_key": stored,
                    "new_key": new_ans,
                    "reason": f"Structural defect repaired: {s_reason}",
                }

        if qid > 0:
            await asyncio.to_thread(_archive_and_delete_from_bank_sync, qid, s_reason, json.dumps({"structural": s_reason}))
        if notify_owner_dm and bot is not None:
            await _alert_deleted(bot, question_id=qid, stem=stem, options=opts, stored_key=stored, reason=s_reason, source=source)
        return {"status": "deleted", "old_key": stored, "new_key": "", "reason": s_reason}

    audit = await asyncio.to_thread(_run_blind_dual_ai_audit_sync, stem, opts, stored, subject, chapter)
    astatus = str(audit.get("status") or "api_unavailable")
    derived = str(audit.get("derived_answer") or "").strip().upper()
    conf = float(audit.get("confidence", 0.0) or 0.0)
    reason = str(audit.get("reason") or "").strip()

    if astatus == "valid":
        exp_check = await asyncio.to_thread(
            _check_explanation_consistency_sync, stem, opts, stored, stored_exp, subject, chapter
        )
        if exp_check and bool(exp_check.get("needs_fix")) and str(exp_check.get("fixed_explanation") or "").strip():
            fixed_exp = str(exp_check.get("fixed_explanation") or "").strip()
            exp_issue = str(exp_check.get("issue") or "Contradictory/inaccurate explanation").strip()
            if qid > 0:
                await asyncio.to_thread(_heal_explanation_only_in_bank_sync, qid, fixed_exp)
                await asyncio.to_thread(_cache_put, qid, chash, "valid", stored, stored, conf, f"Explanation fixed: {exp_issue}")
            return {
                "status": "auto_fixed_explanation",
                "old_key": stored,
                "new_key": stored,
                "reason": f"{exp_issue} → Updated with accurate NCERT explanation.",
            }

        if qid > 0:
            await asyncio.to_thread(_cache_put, qid, chash, "valid", stored, stored, conf, reason)
        return {"status": "valid", "old_key": stored, "new_key": stored, "reason": reason}

    if astatus == "fix_key" and derived in {"A", "B", "C", "D"} and derived != stored:
        if qid > 0:
            await asyncio.to_thread(_heal_answer_key_in_bank_sync, qid, derived, reason)
            new_hash = _content_hash(stem, opts, derived, has_image)
            await asyncio.to_thread(_cache_put, qid, new_hash, "valid", stored, derived, conf, f"Auto-fixed key {stored}->{derived}: {reason}")
        if notify_owner_dm and bot is not None:
            await _alert_key_fixed(bot, question_id=qid, stem=stem, options=opts, old_key=stored, new_key=derived, reason=reason, source=source)
        return {"status": "auto_fixed_key", "old_key": stored, "new_key": derived, "reason": reason}

    if astatus == "defective":
        repaired = await asyncio.to_thread(_attempt_full_mcq_repair_sync, stem, opts, reason or "Defective/ambiguous MCQ", subject, chapter)
        if repaired:
            new_stem = repaired["question_text"]
            new_opts = repaired["options"]
            new_ans = repaired["correct_option"]
            new_exp = repaired["explanation"]
            if qid > 0:
                await asyncio.to_thread(_heal_full_question_in_bank_sync, qid, new_stem, new_opts, new_ans, new_exp)
                new_hash = _content_hash(new_stem, new_opts, new_ans, has_image)
                await asyncio.to_thread(
                    _cache_put, qid, new_hash, "valid", stored, new_ans,
                    float(repaired.get("confidence", 0.90)), f"Auto-edited & repaired: {reason}",
                )
            if notify_owner_dm and bot is not None:
                await _alert_question_modified(
                    bot, question_id=qid, old_stem=stem, new_stem=new_stem, new_opts=new_opts,
                    old_key=stored, new_key=new_ans, reason=reason, source=source,
                )
            return {
                "status": "auto_repaired_mcq",
                "old_key": stored,
                "new_key": new_ans,
                "reason": reason or "Auto-edited & repaired by Deep AI",
            }

        if qid > 0:
            await asyncio.to_thread(_archive_and_delete_from_bank_sync, qid, reason or "Defective MCQ", json.dumps(audit))
        if notify_owner_dm and bot is not None:
            await _alert_deleted(bot, question_id=qid, stem=stem, options=opts, stored_key=stored, reason=reason or "Defective MCQ", source=source)
        return {"status": "deleted", "old_key": stored, "new_key": "", "reason": reason or "Unfixable defective question"}

    return {"status": "error", "old_key": stored, "new_key": stored, "reason": reason or "AI API temporarily unavailable"}

