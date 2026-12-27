"""Gemini API client (v4) with Gemini 3.8/3.5 Flash chain, AQ + AIza support, rotation & live telemetry.

Prioritizes generativelanguage.googleapis.com for both AQ... and AIza... keys,
automatically handles deprecated 2.x 404s, free-tier 403s, and 429/503 multi-model fallbacks.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()

from app.services.provider_rotation import ordered_keys, record_failure, record_success

logger = logging.getLogger(__name__)

# Active current Gemini Flash fallback chain (latest stable Flash & Flash-Lite first)
DEFAULT_GEMINI_MODEL_CHAIN: tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.8-flash",
)

_KNOWN_BROKEN_MODELS = {"gemini-1.0-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite"}


def _initial_default_model() -> str:
    env_m = os.getenv("ELISHA_GEMINI_MODEL", "").strip()
    if env_m and env_m not in _KNOWN_BROKEN_MODELS:
        return env_m
    return DEFAULT_GEMINI_MODEL_CHAIN[0]


GEMINI_MODEL = _initial_default_model()
GEMINI_TIMEOUT_SECONDS = float(os.getenv("ELISHA_GEMINI_TIMEOUT", "25"))
MAX_GEMINI_ATTEMPTS = int(os.getenv("ELISHA_GEMINI_MAX_ATTEMPTS", "20"))
_request_slots = threading.BoundedSemaphore(max(1, int(os.getenv("ELISHA_GEMINI_MAX_CONCURRENT", "3"))))
_db_init_lock = threading.Lock()
_db_initialized = False

_DISCOVERED_MODELS: list[str] = []
_DISCOVERED_AT: float = 0.0
_LAST_WORKING_MODEL: str = GEMINI_MODEL


class GeminiUnavailableError(RuntimeError):
    """Raised when no Gemini key or model can serve the request."""


def is_aq_key(api_key: str | None) -> bool:
    return str(api_key or "").strip().startswith("AQ.")


def _ensure_db() -> None:
    global _db_initialized
    if not _db_initialized:
        with _db_init_lock:
            if not _db_initialized:
                try:
                    from app.rebrand import db as rebrand_db
                    if hasattr(rebrand_db, "init_db"):
                        rebrand_db.init_db()
                except Exception:
                    pass
                _db_initialized = True


def get_all_gemini_key_entries() -> list[tuple[int, str]]:
    """Unified Gemini key pool: api_keys.json + rebrand DB + .env (deduplicated)."""
    _ensure_db()
    entries: list[tuple[int, str]] = []
    seen: set[str] = set()

    def _add(k: str) -> None:
        s = str(k or "").strip()
        if s and s not in seen:
            seen.add(s)
            entries.append((len(entries) + 1, s))

    try:
        from app.services.api_key_manager import get_api_keys
        for _, k in get_api_keys("gemini"):
            _add(k)
    except Exception:
        pass

    try:
        from app.rebrand.handlers.gemini_keys import get_combined_keys
        for k in get_combined_keys():
            _add(k)
    except Exception:
        try:
            from app.rebrand import db as rebrand_db
            for row in (rebrand_db.get_gemini_keys() or []):
                k = row.get("api_key") if isinstance(row, dict) else row["api_key"]
                _add(k)
        except Exception:
            pass

    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "VERTEX_API_KEY"):
        _add(os.getenv(env_name, ""))
    multi_env = os.getenv("GEMINI_API_KEYS", "").strip()
    if multi_env:
        for part in multi_env.split(","):
            _add(part)

    return entries


def _candidate_endpoints(key: str, model_name: str) -> list[tuple[str, dict[str, str], dict[str, Any]]]:
    """Always try Gemini Developer API (generativelanguage) first for BOTH AQ... and AIza... keys."""
    k = key.strip()
    v1beta_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    v1_url = f"https://generativelanguage.googleapis.com/v1/models/{model_name}:generateContent"
    vertex_url = f"https://aiplatform.googleapis.com/v1/publishers/google/models/{model_name}:generateContent"

    return [
        (v1beta_url, {"x-goog-api-key": k, "Content-Type": "application/json"}, {}),
        (v1_url, {"x-goog-api-key": k, "Content-Type": "application/json"}, {}),
        (vertex_url, {"Content-Type": "application/json"}, {"key": k}),
    ]


def _rank_gemini_model(m: str) -> tuple[int, int, str]:
    """Prefer current Flash & Flash-Lite models; keep Pro/experimental models at the bottom."""
    lm = m.lower()
    is_preview = 1 if ("exp" in lm or "preview" in lm) else 0
    if "3.8-flash-lite" in lm:
        tier = 1
    elif "3.8-flash" in lm:
        tier = 0
    elif "3.5-flash-lite" in lm:
        tier = 2
    elif "3.5-flash" in lm:
        tier = 3
    elif "flash-lite" in lm and "3." in lm:
        tier = 4
    elif "flash" in lm and "3." in lm:
        tier = 5
    elif "2.5-flash-lite" in lm:
        tier = 6
    elif "2.5-flash" in lm:
        tier = 7
    elif "flash" in lm:
        tier = 8
    else:
        tier = 20  # Pro / other models last to avoid free-tier 429s
    return (tier, is_preview, m)


def discover_live_gemini_models(api_key: str, *, force: bool = False) -> list[str]:
    """Query generativelanguage /v1beta/models to discover active generateContent Flash models."""
    global _DISCOVERED_MODELS, _DISCOVERED_AT
    now = time.time()
    if not force and _DISCOVERED_MODELS and (now - _DISCOVERED_AT) < 1800:
        return list(_DISCOVERED_MODELS)

    k = api_key.strip()
    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                params={"key": k},
            )
            if r.status_code != 200:
                return list(_DISCOVERED_MODELS)
            raw = r.json().get("models") or []
            candidates: list[str] = []
            for item in raw:
                name = str(item.get("name") or "").replace("models/", "").rsplit("/", 1)[-1].strip()
                methods = item.get("supportedGenerationMethods") or []
                if methods and "generateContent" not in methods:
                    continue
                low = name.lower()
                if not low.startswith("gemini-"):
                    continue
                if any(
                    skip in low
                    for skip in (
                        "embedding", "imagen", "veo", "tts", "audio",
                        "live", "robotics", "computer-use", "thinking-exp",
                    )
                ):
                    continue
                candidates.append(name)

            candidates.sort(key=_rank_gemini_model)
            # Prefer Flash models over Pro models for free-tier stability
            flash_only = [m for m in candidates if "flash" in m.lower()]
            chosen = flash_only[:8] if flash_only else candidates[:6]
            if chosen:
                _DISCOVERED_MODELS = chosen
                _DISCOVERED_AT = now
    except Exception:
        logger.debug("Gemini model discovery failed", exc_info=True)
    return list(_DISCOVERED_MODELS)


def get_gemini_model_chain(requested_model: str | None = None) -> list[str]:
    chain: list[str] = []

    def _push(m: str | None) -> None:
        s = str(m or "").strip()
        if s and s not in _KNOWN_BROKEN_MODELS and s not in chain:
            chain.append(s)

    _push(requested_model)
    _push(os.getenv("ELISHA_GEMINI_MODEL", ""))
    _push(_LAST_WORKING_MODEL)
    for m in DEFAULT_GEMINI_MODEL_CHAIN:
        _push(m)
    for dm in _DISCOVERED_MODELS:
        _push(dm)
    return chain or list(DEFAULT_GEMINI_MODEL_CHAIN)


def get_active_gemini_model() -> str:
    return _LAST_WORKING_MODEL or GEMINI_MODEL


def classify_gemini_error(status_code: int | None, detail: str) -> tuple[str, str]:
    """Return (short_tag, concise_human_label) for telemetry & /aikeystatus."""
    low = str(detail or "").lower()
    if status_code == 403 and ("free tier is not available" in low or "billing" in low):
        return "no_free_tier", "No Free Tier (Billing Req)"
    if status_code in (401, 403) and ("api key not valid" in low or "permission" in low or "disabled" in low):
        return "auth", f"Auth/API Disabled ({status_code})"
    if status_code == 429:
        if "limit: 0" in low:
            return "quota_zero", "Model Quota 0 (Free Tier)"
        return "rate_limit", "Quota Exceeded (429)"
    if status_code == 404:
        return "model_404", "Model Deprecated (404)"
    if status_code and status_code >= 500:
        return "server", f"Google Server {status_code}"
    return "error", str(detail or f"HTTP {status_code}")[:60]


def _extract_text(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates") or []
    if not candidates:
        feedback = payload.get("promptFeedback") or {}
        reason = feedback.get("blockReason") or "no candidates"
        raise RuntimeError(f"Gemini returned no candidates ({reason}).")
    content = candidates[0].get("content") or {}
    parts = content.get("parts") or []
    result = "\n".join(
        str(part.get("text") or "")
        for part in parts
        if isinstance(part, dict)
    ).strip()
    if not result:
        finish = candidates[0].get("finishReason") or "unknown"
        raise RuntimeError(f"Gemini returned an empty response (finishReason={finish}).")
    return result


# ELISHA_GEMINI_RPD_TPM_DASH_V1
def _record_telemetry_safe(
    slot: int,
    key: str,
    model: str,
    ok: bool,
    status_code: int | None = None,
    error: str = "",
    tokens_used: int | None = None,
) -> None:
    try:
        from app.services.ai_key_status_service import record_key_telemetry
        record_key_telemetry(
            "gemini",
            slot,
            key,
            model=model,
            ok=ok,
            status_code=status_code,
            error=error,
            tokens_used=tokens_used,
            source="call",
        )
    except Exception:
        pass


def ask_gemini_contents(
    contents: list[dict[str, Any]],
    *,
    system_prompt: str | None = None,
    max_completion_tokens: int = 700,
    model: str | None = None,
    temperature: float = 0.35,
    response_mime_type: str | None = None,
) -> str:
    """Send contents through Gemini Developer API with automatic 3.8/3.5 Flash & key rotation."""
    global _LAST_WORKING_MODEL

    entries = get_all_gemini_key_entries()
    if not entries:
        raise GeminiUnavailableError("No Gemini API keys configured. Add one via /aikeystatus.")

    body: dict[str, Any] = {
        "contents": contents,
        "generationConfig": {
            "maxOutputTokens": max(64, int(max_completion_tokens)),
            "temperature": float(temperature),
        },
    }
    if response_mime_type:
        body["generationConfig"]["responseMimeType"] = response_mime_type
    if system_prompt and system_prompt.strip():
        body["systemInstruction"] = {"parts": [{"text": system_prompt.strip()[:8000]}]}

    ordered = ordered_keys("gemini", entries)
    if not ordered:
        raise GeminiUnavailableError("All Gemini keys are currently cooling down.")

    model_chain = get_gemini_model_chain(model)
    last_error: Exception | None = None
    discovered_once = False

    with _request_slots:
        with httpx.Client(timeout=GEMINI_TIMEOUT_SECONDS) as client:
            for slot, key in ordered[:max(1, MAX_GEMINI_ATTEMPTS)]:
                key_blocked = False
                idx = 0
                while idx < len(model_chain):
                    req_model = model_chain[idx]
                    idx += 1
                    # Try v1beta first; only try v1 on 404/5xx
                    endpoints = _candidate_endpoints(key, req_model)[:2]
                    model_status: int | None = None
                    model_detail = ""

                    for url, headers, params in endpoints:
                        try:
                            response = client.post(url, headers=headers, params=params, json=body)
                            model_status = response.status_code

                            if response.status_code == 200:
                                _resp_json = response.json()
                                result = _extract_text(_resp_json)
                                _um = (_resp_json.get("usageMetadata") or {}) if isinstance(_resp_json, dict) else {}
                                _tok_used = int(_um.get("totalTokenCount") or 0)
                                if _tok_used <= 0:
                                    _tok_used = int(_um.get("promptTokenCount") or 0) + int(_um.get("candidatesTokenCount") or 0)
                                _LAST_WORKING_MODEL = req_model
                                record_success("gemini", key)
                                try:
                                    from app.services.provider_rotation import advance_cursor as _adv_cur
                                    _adv_cur("gemini", entries, key)
                                except Exception:
                                    pass
                                _record_telemetry_safe(
                                    slot,
                                    key,
                                    req_model,
                                    ok=True,
                                    status_code=200,
                                    tokens_used=_tok_used if _tok_used > 0 else None,
                                )
                                logger.info("Gemini succeeded (model=%s, slot=%s, tokens=%s)", req_model, slot, _tok_used)
                                return result

                            try:
                                payload = response.json()
                                model_detail = str((payload.get("error") or {}).get("message") or response.text)[:240]
                            except Exception:
                                model_detail = response.text[:240]
                            last_error = RuntimeError(f"Gemini HTTP {response.status_code} ({req_model}): {model_detail}")

                            # No-free-tier / auth errors won't succeed on v1 either -> stop this key immediately
                            if response.status_code in (401, 403):
                                break
                            # 429 on this model -> no need to retry v1 on same model; move to next model
                            if response.status_code == 429:
                                break
                            # 404 -> if Google explicitly says deprecated/not available, skip v1 and try next model
                            if response.status_code == 404 and "no longer available" in model_detail.lower():
                                break
                        except (httpx.TimeoutException, httpx.NetworkError) as exc:
                            last_error = exc
                            model_detail = type(exc).__name__
                            continue

                    tag, short_err = classify_gemini_error(model_status, model_detail)

                    if model_status in (401, 403):
                        _record_telemetry_safe(slot, key, req_model, ok=False, status_code=model_status, error=short_err)
                        record_failure("gemini", entries, slot, key, status=model_status, detail=short_err)
                        key_blocked = True
                        break

                    if model_status == 404:
                        logger.warning("Gemini model=%s 404 (%s); trying next model.", req_model, short_err)
                        if not discovered_once:
                            discovered_once = True
                            for lm in discover_live_gemini_models(key, force=True):
                                if lm not in model_chain:
                                    model_chain.append(lm)
                        continue

                    if model_status == 429:
                        _raw_429 = str(model_detail or "")
                        _raw_low = _raw_429.lower()
                        if any(k in _raw_low for k in ("perday", "per day", "daily", "rpd", "limit: 0")):
                            _err_tag = "Daily RPD Limit (429)"
                        elif any(k in _raw_low for k in ("perminute", "per minute", "tpm", "rpm")):
                            _err_tag = "TPM/RPM Limit (429)"
                        else:
                            _err_tag = short_err
                        _record_telemetry_safe(slot, key, req_model, ok=False, status_code=429, error=_err_tag)
                        # Try remaining models in chain (each Gemini model has its own RPD/TPM bucket!)
                        if idx < len(model_chain):
                            continue
                        _full_429_detail = f"{_err_tag} | {_raw_429[:220]}" if _raw_429 else _err_tag
                        record_failure("gemini", entries, slot, key, status=429, detail=_full_429_detail)
                        key_blocked = True
                        break

                    if model_status in (408, 500, 502, 503, 504):
                        _record_telemetry_safe(slot, key, req_model, ok=False, status_code=model_status, error=short_err)
                        continue

                if not key_blocked and last_error is not None:
                    record_failure("gemini", entries, slot, key, status=503, detail=str(last_error)[:160])

    if last_error:
        raise GeminiUnavailableError(
            f"Gemini failed across keys/models: {str(last_error)[:200]}"
        ) from last_error
    raise GeminiUnavailableError("No healthy Gemini API key is available.")


def _contents(prompt: str, conversation_history=None) -> list[dict[str, Any]]:
    contents: list[dict[str, Any]] = []
    for item in (conversation_history or [])[-6:]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "user").lower()
        role = "model" if role in ("assistant", "model") else "user"
        value = item.get("content", item.get("text", ""))
        if isinstance(value, str) and value.strip():
            contents.append({"role": role, "parts": [{"text": value[-4000:]}]})
    contents.append({"role": "user", "parts": [{"text": prompt[-12000:]}]})
    return contents


def ask_gemini(
    prompt: str,
    conversation_history=None,
    *,
    system_prompt: str | None = None,
    max_completion_tokens: int = 700,
    raise_on_unavailable: bool = False,
    model: str | None = None,
    temperature: float = 0.35,
) -> str:
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Prompt is empty")
    try:
        return ask_gemini_contents(
            _contents(prompt.strip(), conversation_history),
            system_prompt=system_prompt,
            max_completion_tokens=max_completion_tokens,
            model=model,
            temperature=temperature,
        )
    except GeminiUnavailableError:
        if raise_on_unavailable:
            raise
        logger.warning("Gemini unavailable after multi-model/key fallback.")
        return ""
