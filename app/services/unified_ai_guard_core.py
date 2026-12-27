from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

logger = logging.getLogger("elisha.unified_ai_guard")

BASE_DIR = Path(__file__).resolve().parents[2]
GUARD_DB_PATH = str(BASE_DIR / "data" / "answer_guard_cache.db")

DEEP_PRIMARY_MODELS: tuple[str, ...] = (
    "openai/gpt-oss-120b",
    "llama-3.3-70b-versatile",
    "openai/gpt-oss-20b",
)
DEEP_CROSSCHECK_MODELS: tuple[str, ...] = (
    "groq/compound",
    "qwen/qwen3-32b",
    "llama-3.3-70b-versatile",
    "openai/gpt-oss-120b",
)
DEEP_REPAIR_MODELS: tuple[str, ...] = (
    "openai/gpt-oss-120b",
    "groq/compound",
    "qwen/qwen3-32b",
    "llama-3.3-70b-versatile",
)
DEFAULT_CF_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"

_DB_INIT = False
_DB_LOCK = threading.Lock()
_COOLDOWN_LOCK = threading.Lock()
_SLOT_COOLDOWNS: dict[str, float] = {}


def _is_cooling(slot: str) -> bool:
    with _COOLDOWN_LOCK:
        until = _SLOT_COOLDOWNS.get(slot, 0.0)
    return time.monotonic() < until


def _mark_cooldown(slot: str, seconds: float) -> None:
    with _COOLDOWN_LOCK:
        _SLOT_COOLDOWNS[slot] = max(
            _SLOT_COOLDOWNS.get(slot, 0.0),
            time.monotonic() + max(1.0, float(seconds)),
        )


def _read_env_file_vars() -> dict[str, str]:
    out: dict[str, str] = {}
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return out
    try:
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    except Exception:
        pass
    return out


def get_unified_groq_keys() -> list[str]:
    """Unified Groq key pool: API Key Manager first, then env & .env (deduplicated)."""
    keys: list[str] = []

    def _add(raw: str | None) -> None:
        if not raw:
            return
        for part in re.split(r"[\s,;]+", str(raw).strip()):
            p = part.strip().strip('"').strip("'")
            if p and len(p) >= 16 and p not in keys:
                keys.append(p)

    try:
        from app.services.drip_answer_guard import _load_groq_keys as _drip_keys
        for _k in (_drip_keys() or []):
            _add(_k)
    except Exception:
        pass

    try:
        from app.services.api_key_manager import get_api_keys
        for entry in (get_api_keys("groq") or []):
            if isinstance(entry, dict):
                _add(entry.get("key") or entry.get("api_key"))
            elif isinstance(entry, str):
                _add(entry)
    except Exception:
        pass

    for kname in ("GROQ_API_KEYS", "GROQ_API_KEY", "GROQ_KEY", "GROQ_BACKUP_KEY"):
        _add(os.environ.get(kname))

    env_map = _read_env_file_vars()
    for kname in ("GROQ_API_KEYS", "GROQ_API_KEY", "GROQ_KEY", "GROQ_BACKUP_KEY"):
        _add(env_map.get(kname))

    return keys


def get_cloudflare_creds() -> tuple[str, str]:
    env_map = _read_env_file_vars()
    acc = (
        os.environ.get("CLOUDFLARE_ACCOUNT_ID")
        or os.environ.get("CF_ACCOUNT_ID")
        or env_map.get("CLOUDFLARE_ACCOUNT_ID")
        or env_map.get("CF_ACCOUNT_ID")
        or ""
    ).strip()
    tok = (
        os.environ.get("CLOUDFLARE_API_TOKEN")
        or os.environ.get("CF_API_TOKEN")
        or env_map.get("CLOUDFLARE_API_TOKEN")
        or env_map.get("CF_API_TOKEN")
        or ""
    ).strip()
    return acc, tok


def has_gemini_keys() -> bool:
    try:
        from app.services.gemini_ai import get_all_gemini_key_entries
        return bool(get_all_gemini_key_entries())
    except Exception:
        return False


@contextlib.contextmanager
def _guard_db():
    global _DB_INIT
    os.makedirs(os.path.dirname(GUARD_DB_PATH), exist_ok=True)
    con = sqlite3.connect(GUARD_DB_PATH, timeout=20.0, isolation_level=None)
    con.row_factory = sqlite3.Row
    try:
        if not _DB_INIT:
            with _DB_LOCK:
                if not _DB_INIT:
                    con.executescript(
                        """
                        PRAGMA journal_mode=WAL;
                        PRAGMA synchronous=NORMAL;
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
                        CREATE INDEX IF NOT EXISTS idx_qgc_hash ON question_guard_cache(content_hash);
                        """
                    )
                    _DB_INIT = True
        yield con
    finally:
        con.close()


def compute_content_hash(
    stem: str,
    options: list[str] | tuple[str, ...],
    correct_option: str,
    has_image: bool = False,
) -> str:
    """Exact same hash formula as drip_answer_guard._content_hash for 100% cache hit parity."""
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


def shared_cache_get(question_id: int, chash: str) -> dict[str, Any] | None:
    """Lookup by exact (question_id, content_hash) first, then by content_hash across systems."""
    if not chash:
        return None
    try:
        with _guard_db() as con:
            if question_id and int(question_id) > 0:
                row = con.execute(
                    "SELECT * FROM question_guard_cache WHERE question_id=? AND content_hash=?",
                    (int(question_id), chash),
                ).fetchone()
                if row:
                    return dict(row)
            row2 = con.execute(
                "SELECT * FROM question_guard_cache WHERE content_hash=? ORDER BY checked_at DESC LIMIT 1",
                (chash,),
            ).fetchone()
            return dict(row2) if row2 else None
    except Exception:
        return None


def shared_cache_put(
    question_id: int,
    chash: str,
    verdict: str,
    *,
    derived_answer: str | None = None,
    confidence: float = 0.95,
    reason: str = "",
    notified: int = 0,
    source: str = "",
) -> None:
    if not chash:
        return
    clean_verdict = str(verdict or "ok").strip().lower()
    ans = (derived_answer or "").strip().upper()[:1] or None
    rsn = str(reason or "").strip()
    if source and f"[{source}]" not in rsn:
        rsn = f"[{source}] {rsn}".strip()
    try:
        with _guard_db() as con:
            con.execute(
                """
                INSERT INTO question_guard_cache
                    (question_id, content_hash, verdict, derived_answer, confidence, reason, notified, checked_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(question_id, content_hash) DO UPDATE SET
                    verdict=excluded.verdict,
                    derived_answer=COALESCE(excluded.derived_answer, question_guard_cache.derived_answer),
                    confidence=excluded.confidence,
                    reason=excluded.reason,
                    checked_at=excluded.checked_at
                """,
                (
                    int(question_id or 0),
                    chash,
                    clean_verdict,
                    ans,
                    float(confidence or 0.0),
                    rsn[:500],
                    int(notified or 0),
                    time.time(),
                ),
            )
    except Exception:
        logger.debug("shared_cache_put failed for qid=%s", question_id, exc_info=True)


def get_unified_guard_stats() -> dict[str, Any]:
    by_verdict: dict[str, int] = {}
    total = 0
    try:
        with _guard_db() as con:
            rows = con.execute(
                "SELECT verdict, COUNT(*) AS c FROM question_guard_cache GROUP BY verdict"
            ).fetchall()
            for r in rows:
                by_verdict[str(r["verdict"])] = int(r["c"])
                total += int(r["c"])
    except Exception:
        pass
    acc, tok = get_cloudflare_creds()
    return {
        "cache_db": GUARD_DB_PATH,
        "total_cached": total,
        "by_verdict": by_verdict,
        "groq_keys": len(get_unified_groq_keys()),
        "gemini_ready": has_gemini_keys(),
        "cloudflare_ready": bool(acc and tok),
    }


def extract_json_object_safe(raw_text: str) -> dict[str, Any] | None:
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


def call_single_groq_model_raw(
    messages: list[dict[str, Any]],
    *,
    model: str,
    max_tokens: int = 1600,
    temperature: float = 0.0,
    expect_json: bool = True,
    timeout_s: float = 34.0,
) -> tuple[str, str]:
    """Calls a specific Groq model via API Key Manager pool first, then direct HTTPS key pool."""
    m_low = model.lower()
    is_compound = "compound" in m_low
    is_reasoning = any(k in m_low for k in ("gpt-oss", "qwen3", "deepseek-r1"))

    try:
        from app.services.groq_ai import groq_chat_completion
    except Exception:
        groq_chat_completion = None

    last_err: Exception | None = None

    if groq_chat_completion is not None:
        rf_modes = ([True, False] if (expect_json and not is_compound) else [False])
        for use_rf in rf_modes:
            kw: dict[str, Any] = {
                "temperature": temperature,
                "max_completion_tokens": max(1400, int(max_tokens)) if is_reasoning else int(max_tokens),
            }
            if is_reasoning:
                kw["reasoning_effort"] = "medium" if "120b" in m_low else "low"
            if use_rf:
                kw["response_format"] = {"type": "json_object"}
            try:
                resp = groq_chat_completion(messages=messages, model=model, **kw)
                txt = str(
                    ((resp.choices[0].message.content) if getattr(resp, "choices", None) else "") or ""
                ).strip()
                if txt:
                    return txt, str(getattr(resp, "model", None) or model)
            except Exception as exc:
                last_err = exc
                err_s = str(exc).lower()
                if use_rf and ("response_format" in err_s or "json" in err_s or "400" in err_s):
                    continue
                if "reasoning_effort" in err_s and "reasoning_effort" in kw:
                    kw.pop("reasoning_effort", None)
                    try:
                        resp2 = groq_chat_completion(messages=messages, model=model, **kw)
                        txt2 = str(
                            ((resp2.choices[0].message.content) if getattr(resp2, "choices", None) else "") or ""
                        ).strip()
                        if txt2:
                            return txt2, str(getattr(resp2, "model", None) or model)
                    except Exception as exc2:
                        last_err = exc2
                break

    keys = get_unified_groq_keys()
    for key in keys[:6]:
        body_dict: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if is_reasoning:
            body_dict["max_completion_tokens"] = max(1400, int(max_tokens))
        else:
            body_dict["max_tokens"] = int(max_tokens)
        if expect_json and not is_compound:
            body_dict["response_format"] = {"type": "json_object"}

        for use_rf in ([True, False] if (expect_json and not is_compound) else [False]):
            if not use_rf:
                body_dict.pop("response_format", None)
            req = urllib.request.Request(
                "https://api.groq.com/openai/v1/chat/completions",
                data=json.dumps(body_dict).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                    "User-Agent": "ElishaUnifiedAIGuard/1.0",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                    body = json.loads(resp.read().decode("utf-8", errors="replace"))
                    txt = str(((body.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                    if txt:
                        return txt, str(body.get("model") or model)
                break
            except urllib.error.HTTPError as he:
                last_err = he
                if he.code == 400 and use_rf:
                    continue
                if he.code in (429, 401, 403):
                    break
                break
            except Exception as exc:
                last_err = exc
                break

    raise RuntimeError(f"Groq({model}) failed: {last_err}")


def call_gemini_raw_sync(
    messages: list[dict[str, Any]],
    *,
    max_tokens: int = 2000,
    temperature: float = 0.05,
) -> tuple[str, str]:
    from app.services.gemini_ai import ask_gemini_contents, get_all_gemini_key_entries

    if not get_all_gemini_key_entries():
        raise RuntimeError("No Gemini API keys configured")

    sys_parts = [str(m.get("content") or "") for m in messages if m.get("role") == "system"]
    usr_parts = [str(m.get("content") or "") for m in messages if m.get("role") != "system"]
    combined = ""
    if sys_parts:
        combined += "SYSTEM INSTRUCTIONS:\n" + "\n\n".join(sys_parts).strip() + "\n\n"
    combined += "\n\n".join(usr_parts).strip()

    try:
        txt = ask_gemini_contents(
            combined,
            temperature=temperature,
            max_output_tokens=max_tokens,
        )
    except TypeError:
        txt = ask_gemini_contents(combined, temperature=temperature)

    txt = str(txt or "").strip()
    if not txt:
        raise RuntimeError("Gemini returned empty response")
    return txt, "gemini-flash"


def call_cloudflare_raw_sync(
    messages: list[dict[str, Any]],
    *,
    model: str = DEFAULT_CF_MODEL,
    max_tokens: int = 2000,
    temperature: float = 0.1,
    timeout_s: float = 65.0,
) -> tuple[str, str]:
    acc, tok = get_cloudflare_creds()
    if not acc or not tok:
        raise RuntimeError("Cloudflare credentials not configured")

    url = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/{model}"
    payload = {
        "messages": messages,
        "temperature": temperature,
        "max_tokens": int(max_tokens),
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {tok}",
            "Content-Type": "application/json",
            "User-Agent": "ElishaUnifiedAIGuard/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    res = data.get("result")
    txt = ""
    if isinstance(res, dict):
        txt = str(
            res.get("response")
            or ((res.get("choices") or [{}])[0].get("message") or {}).get("content")
            or ""
        ).strip()
    elif isinstance(res, str):
        txt = res.strip()
    if not txt:
        raise RuntimeError("Cloudflare returned empty response")
    return txt, model


def call_unified_guard_json(
    system_prompt: str,
    user_prompt: str,
    *,
    model_chain: tuple[str, ...] | None = None,
    max_tokens: int = 1600,
    temperature: float = 0.0,
    allow_gemini: bool = True,
    allow_cloudflare: bool = True,
) -> tuple[dict[str, Any] | None, str]:
    """Deep Groq Multi-Model Stack -> Gemini Fallback -> Cloudflare Backup."""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    for mdl in (DEEP_PRIMARY_MODELS if model_chain is None else model_chain):
        slot = f"groq:{mdl}"
        if _is_cooling(slot):
            continue
        try:
            raw, used = call_single_groq_model_raw(
                messages,
                model=mdl,
                max_tokens=max_tokens,
                temperature=temperature,
                expect_json=True,
            )
            parsed = extract_json_object_safe(raw)
            if parsed is not None:
                return parsed, f"groq:{used}"
        except Exception as exc:
            err_s = str(exc).lower()
            if "429" in err_s or "rate" in err_s or "limit" in err_s:
                _mark_cooldown(slot, 20.0)
            continue

    if allow_gemini and not _is_cooling("gemini:flash") and has_gemini_keys():
        try:
            raw, used = call_gemini_raw_sync(
                messages,
                max_tokens=max(1600, max_tokens),
                temperature=max(0.05, temperature),
            )
            parsed = extract_json_object_safe(raw)
            if parsed is not None:
                return parsed, f"gemini:{used}"
        except Exception as exc:
            err_s = str(exc).lower()
            if "429" in err_s or "quota" in err_s or "exhaust" in err_s:
                _mark_cooldown("gemini:flash", 120.0)

    if allow_cloudflare and not _is_cooling("cloudflare:cf70b"):
        acc, tok = get_cloudflare_creds()
        if acc and tok:
            try:
                raw, used = call_cloudflare_raw_sync(
                    messages,
                    max_tokens=max(1600, max_tokens),
                    temperature=max(0.05, temperature),
                )
                parsed = extract_json_object_safe(raw)
                if parsed is not None:
                    return parsed, f"cloudflare:{used}"
            except Exception as exc:
                err_s = str(exc).lower()
                if "429" in err_s or "limit" in err_s:
                    _mark_cooldown("cloudflare:cf70b", 120.0)

    return None, "none"


def call_fallback_gemini_or_cf_json(
    system_prompt: str,
    user_prompt: str,
    *,
    max_tokens: int = 1600,
) -> dict[str, Any] | None:
    """Used by drip_answer_guard._call_groq_json_sync when all Groq models fail."""
    parsed, _prov = call_unified_guard_json(
        system_prompt,
        user_prompt,
        model_chain=(),
        max_tokens=max_tokens,
        temperature=0.05,
        allow_gemini=True,
        allow_cloudflare=True,
    )
    return parsed


def run_quarantine_unified_json_pass(
    messages: list[dict[str, Any]],
    *,
    max_tokens: int = 2400,
    exclude_slot: str | None = None,
    exclude_provider: str | None = None,
    prefer_different_from: str | None = None,
    **kwargs: Any,
) -> tuple[dict[str, Any] | None, str, str, str]:
    """Drop-in upgrade for quarantine_zero_error_gate._run_json_pass."""
    candidates: list[tuple[str, str, str]] = [
        ("groq_oss120b", "groq", "openai/gpt-oss-120b"),
        ("groq_llama70b", "groq", "llama-3.3-70b-versatile"),
        ("cloudflare", "cloudflare", DEFAULT_CF_MODEL),
        ("groq_oss20b", "groq", "openai/gpt-oss-20b"),
        ("gemini", "gemini", "gemini-flash"),
    ]

    skip_slot = exclude_slot or kwargs.get("skip_slot")
    skip_prov = exclude_provider or kwargs.get("skip_provider")
    diff_from = prefer_different_from or kwargs.get("prefer_different_provider") or ""

    ordered: list[tuple[str, str, str]] = []
    deferred: list[tuple[str, str, str]] = []
    for item in candidates:
        slot_id, prov, mdl = item
        if skip_slot and slot_id == skip_slot:
            continue
        if skip_prov and prov == skip_prov:
            deferred.append(item)
            continue
        if slot_id == "gemini":
            deferred.append(item)
            continue
        if diff_from and (diff_from == slot_id or (diff_from == prov and prov != "groq")):
            deferred.append(item)
            continue
        ordered.append(item)
    ordered.extend(deferred)

    errors: list[str] = []
    for slot_id, prov, mdl in ordered:
        if _is_cooling(slot_id):
            errors.append(f"{slot_id}:cooling")
            continue
        try:
            if prov == "groq":
                raw, used_mdl = call_single_groq_model_raw(
                    messages,
                    model=mdl,
                    max_tokens=max_tokens,
                    temperature=0.0,
                    expect_json=True,
                )
            elif prov == "gemini":
                if not has_gemini_keys():
                    continue
                raw, used_mdl = call_gemini_raw_sync(
                    messages,
                    max_tokens=max_tokens,
                    temperature=0.05,
                )
            else:
                acc, tok = get_cloudflare_creds()
                if not (acc and tok):
                    continue
                raw, used_mdl = call_cloudflare_raw_sync(
                    messages,
                    model=mdl,
                    max_tokens=max_tokens,
                    temperature=0.08,
                )

            parsed = extract_json_object_safe(raw)
            if parsed is not None:
                return parsed, f"{prov}:{used_mdl}", slot_id, ""
            errors.append(f"{slot_id}:bad_json")
        except Exception as exc:
            err_s = str(exc).lower()
            errors.append(f"{slot_id}:{str(exc)[:60]}")
            if any(k in err_s for k in ("429", "rate", "quota", "limit", "exhaust")):
                _mark_cooldown(slot_id, 180.0 if prov == "gemini" else 22.0)

    return None, "", "", "; ".join(errors[-4:]) or "all_providers_failed"


def call_batch_groq_deep_raw(prompt: str, *, max_tokens: int = 3600) -> tuple[str, str]:
    """Deep Groq Multi-Model batch auditor used by qb_auto_audit.py."""
    messages = [
        {
            "role": "system",
            "content": (
                "You are an expert NEET Physics, Chemistry, and Biology MCQ auditor. "
                "Verify every question carefully and return strictly valid JSON only."
            ),
        },
        {"role": "user", "content": prompt},
    ]
    last_err: Exception | None = None
    for mdl in ("openai/gpt-oss-120b", "qwen/qwen3-32b", "llama-3.3-70b-versatile", "groq/compound"):
        slot = f"qba_groq:{mdl}"
        if _is_cooling(slot):
            continue
        try:
            return call_single_groq_model_raw(
                messages,
                model=mdl,
                max_tokens=max_tokens,
                temperature=0.05,
                expect_json=True,
                timeout_s=55.0,
            )
        except Exception as exc:
            last_err = exc
            err_s = str(exc).lower()
            if "429" in err_s or "rate" in err_s or "limit" in err_s:
                _mark_cooldown(slot, 25.0)
    raise RuntimeError(f"Groq deep batch failed: {last_err}")


if __name__ == "__main__":
    st = get_unified_guard_stats()
    print("🛡️ ELISHA UNIFIED AI GUARD STATUS")
    print(f"• Shared Cache DB : {st['cache_db']}")
    print(f"• Cached Verdicts : {st['total_cached']} ({st['by_verdict']})")
    print(f"• Groq Key Pool   : {st['groq_keys']} key(s)")
    print(f"• Gemini Fallback : {'READY' if st['gemini_ready'] else 'OFF'}")
    print(f"• CF Backup       : {'READY' if st['cloudflare_ready'] else 'OFF'}")
