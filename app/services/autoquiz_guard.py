"""AutoQuiz Guard: AI/local question & answer check, replacement, and owner DM alert."""
from __future__ import annotations

import asyncio
import json
import os
import re
from types import SimpleNamespace
from urllib import request as urllib_request
from urllib.error import URLError, HTTPError

from sqlalchemy import text
from app.db.session import SessionLocal
from app.handlers.api_keys import OWNER_ID

VALID_OPTIONS = ("A", "B", "C", "D")


def _legacy_get_groq_api_key() -> str | None:
    key = (os.environ.get("GROQ_API_KEY") or "").strip()
    if key:
        return key
    env_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        ".env",
    )
    if os.path.isfile(env_path):
        try:
            with open(env_path, "r", encoding="utf-8", errors="ignore") as f:
                for raw in f:
                    line = raw.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    if k.strip() == "GROQ_API_KEY":
                        val = v.strip().strip('"').strip("'")
                        if val:
                            return val
        except Exception:
            pass
    return None


def _basic_question_check(question) -> tuple[bool, str]:
    # ELISHA_ADVANCED_AI_GUARD_V2
    from app.services.autoquiz_ai_syllabus_guard import (
        sanitize_question_for_telegram,
        strict_local_question_guard,
    )
    sanitize_question_for_telegram(question)
    return strict_local_question_guard(question)



def _legacy_call_groq_sync(api_key: str, prompt: str, timeout_s: float = 7.0) -> str | None:
    model = (os.environ.get("GROQ_MODEL") or "llama-3.3-70b-versatile").strip()
    payload = {
        "model": model,
        "temperature": 0.1,
        "max_tokens": 220,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "Check if this MCQ is clear and marked_answer (A/B/C/D) is correct. "
                    'Reply JSON only: {"answer_correct": true|false, '
                    '"suggested_option": "A"|"B"|"C"|"D"|null, "reason": "short reason"}'
                ),
            },
            {"role": "user", "content": prompt},
        ],
    }
    req = urllib_request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "ELISHA-AutoQuiz-Guard/1.0",
        },
        method="POST",
    )
    try:
        with urllib_request.urlopen(req, timeout=timeout_s) as resp:
            body = resp.read().decode("utf-8", errors="replace")
        parsed = json.loads(body)
        choices = parsed.get("choices") or []
        if not choices:
            return None
        return str((choices[0].get("message") or {}).get("content") or "").strip()
    except (URLError, HTTPError, TimeoutError, ValueError, KeyError):
        return None


async def _legacy_verify_question_and_answer_with_ai(question) -> tuple[bool, str, dict]:
    from app.services.autoquiz_ai_syllabus_guard import ai_verify_and_heal_question
    ok, reason, healed = await ai_verify_and_heal_question(question, auto_heal=True, strict_ai=True)
    return ok, reason, {"source": "ai_syllabus_guard_v2", "healed": healed}



async def notify_owner_skipped_question(
    bot,
    *,
    quiz_run_id: int,
    question_number: int,
    question,
    reason: str,
    replaced: bool,
) -> None:
    if bot is None or not OWNER_ID:
        return
    q_prev = str(getattr(question, "question_text", "") or "").strip()
    if len(q_prev) > 250:
        q_prev = q_prev[:247] + "..."
    marked = str(getattr(question, "correct_option", "") or "?").strip().upper()
    act = (
        "🔄 Skipped bad question and picked a replacement question."
        if replaced
        else "⏭️ Skipped bad question and moved to next question."
    )
    msg = (
        "⚠️ AUTOQUIZ QUESTION SKIPPED\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🚀 Run: #{quiz_run_id} | Q{question_number}\n"
        f"📌 Marked: {marked}\n"
        f"🧠 Reason: {reason}\n"
        f"{act}\n\n"
        f"📝 {q_prev}"
    )
    try:
        await asyncio.wait_for(bot.send_message(chat_id=int(OWNER_ID), text=msg[:4000]), timeout=5.0)
    except Exception as exc:
        print(f"⚠️ Owner DM alert failed: {exc}", flush=True)


async def pick_replacement_question(question, used_texts: set[str]) -> SimpleNamespace | None:
    subject = str(getattr(question, "subject", "") or "").strip()
    chapter = str(getattr(question, "chapter", "") or "").strip()
    try:
        async with SessionLocal() as session:
            if subject and chapter:
                res = await session.execute(
                    text("""
                        SELECT question_text, option_a, option_b, option_c, option_d,
                               correct_option, explanation, subject, chapter, image_file_id
                        FROM question_bank
                        WHERE subject = :subject AND chapter = :chapter
                        ORDER BY RANDOM() LIMIT 15
                    """),
                    {"subject": subject, "chapter": chapter},
                )
            else:
                res = await session.execute(
                    text("""
                        SELECT question_text, option_a, option_b, option_c, option_d,
                               correct_option, explanation, subject, chapter, image_file_id
                        FROM question_bank
                        ORDER BY RANDOM() LIMIT 15
                    """)
                )
            rows = res.mappings().all()
    except Exception:
        return None

    for r in rows:
        q_txt = str(r.get("question_text") or "").strip()
        ans = str(r.get("correct_option") or "").strip().upper()
        opts = [
            str(r.get("option_a") or "").strip(),
            str(r.get("option_b") or "").strip(),
            str(r.get("option_c") or "").strip(),
            str(r.get("option_d") or "").strip(),
        ]
        key = q_txt.casefold()
        if not q_txt or key in used_texts:
            continue
        if ans not in VALID_OPTIONS or any(not o or len(o) > 100 for o in opts):
            continue
        cand = SimpleNamespace(
            id=getattr(question, "id", 0),
            question_text=q_txt,
            option_a=opts[0],
            option_b=opts[1],
            option_c=opts[2],
            option_d=opts[3],
            correct_option=ans,
            explanation=r.get("explanation"),
            subject=r.get("subject") or subject,
            chapter=r.get("chapter") or chapter,
            image_file_id=r.get("image_file_id"),
        )
        ok, _ = _basic_question_check(cand)
        if ok:
            used_texts.add(key)
            return cand
    return None


# ELISHA_UNIFIED_AUTOQUIZ_GUARD_V1
def _get_groq_api_key() -> str | None:
    try:
        from app.services.unified_ai_guard_core import get_unified_groq_keys
        keys = get_unified_groq_keys()
        if keys:
            return keys[0]
    except Exception:
        pass
    return _legacy_get_groq_api_key()


def _call_groq_sync(api_key: str, prompt: str, timeout_s: float = 7.0) -> str | None:
    try:
        import json as _json
        from app.services.unified_ai_guard_core import call_unified_guard_json, DEEP_PRIMARY_MODELS
        sys_p = (
            "You are a strict NEET MCQ auditor. Check if the MCQ is clear and marked_answer (A/B/C/D) is correct. "
            'Reply JSON only: {"valid": true|false, "answer_correct": true|false, "correct_option": "A"|"B"|"C"|"D", "reason": "short"}'
        )
        res, _prov = call_unified_guard_json(sys_p, prompt, model_chain=DEEP_PRIMARY_MODELS, max_tokens=900)
        if res:
            return _json.dumps(res, ensure_ascii=False)
    except Exception:
        pass
    return _legacy_call_groq_sync(api_key, prompt, timeout_s=timeout_s)


async def verify_question_and_answer_with_ai(question):
    try:
        from app.services.unified_ai_guard_core import compute_content_hash, shared_cache_get
        qid = int(getattr(question, "id", 0) or 0)
        opts = [
            str(getattr(question, "option_a", "") or ""),
            str(getattr(question, "option_b", "") or ""),
            str(getattr(question, "option_c", "") or ""),
            str(getattr(question, "option_d", "") or ""),
        ]
        marked = str(getattr(question, "correct_option", "") or "").strip().upper()[:1]
        chash = compute_content_hash(
            str(getattr(question, "question_text", "") or ""),
            opts,
            marked,
            has_image=bool(getattr(question, "image_file_id", None)),
        )
        hit = shared_cache_get(qid, chash)
        if hit:
            v = str(hit.get("verdict") or "").lower()
            da = str(hit.get("derived_answer") or marked).strip().upper()[:1]
            if v in ("rejected", "deleted", "bad"):
                return False, str(hit.get("reason") or "shared_cache_rejected"), hit
            if v in ("ok", "fixed", "healed"):
                if da in ("A", "B", "C", "D") and da != marked:
                    try:
                        setattr(question, "correct_option", da)
                    except Exception:
                        pass
                return True, str(hit.get("reason") or "shared_cache_ok"), hit
    except Exception:
        pass
    return await _legacy_verify_question_and_answer_with_ai(question)
