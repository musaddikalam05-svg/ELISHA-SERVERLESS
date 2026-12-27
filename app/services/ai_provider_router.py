"""ELISHA multi-provider router (v8): Smart Auto Failover (Groq -> Gemini -> Cloudflare) + Persistent Manual Switch."""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

DEFAULT_ORDER = ("groq", "gemini", "cloudflare")
CF_DEFAULT_MODEL = "@cf/meta/llama-3.1-8b-instruct-fast"
CF_FALLBACK_MODELS: tuple[str, ...] = (
    "@cf/meta/llama-3.1-8b-instruct-fast",
    "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
    "@cf/meta/llama-3.1-8b-instruct",
)
CF_TIMEOUT = float(os.getenv("ELISHA_CLOUDFLARE_TIMEOUT", "25"))
_USAGE_PATH = Path(os.getenv("ELISHA_AI_USAGE_FILE", "app/data/ai_provider_usage.json"))
_MODE_PATH = Path(os.getenv("ELISHA_AI_MODE_FILE", "app/data/ai_provider_mode.json"))
_USAGE_LOCK = threading.Lock()
_MODE_LOCK = threading.RLock()
_ROUTER_CTX = threading.local()

VALID_MODES: dict[str, dict[str, Any]] = {
    "auto": {
        "label": "⚡ Auto Smart (Groq → Gemini → CF)",
        "short": "⚡ Auto Smart",
        "base_order": ["groq", "gemini", "cloudflare"],
        "desc": "Groq runs by default; when all Groq keys are on cooldown, it switches immediately to Gemini → CF par switch ho jayega.",
    },
    "gemini": {
        "label": "🔵 Gemini First (Gemini → Groq → CF)",
        "short": "🔵 Gemini First",
        "base_order": ["gemini", "groq", "cloudflare"],
        "desc": "Manual switch: Gemini primary rahega (Q-Gen, Doubts, Chat); Gemini fail hone par Groq/CF backup.",
    },
    "groq": {
        "label": "🟠 Groq First (Groq → Gemini → CF)",
        "short": "🟠 Groq First",
        "base_order": ["groq", "gemini", "cloudflare"],
        "desc": "Groq primary rahega; Groq exhaust/error hone par Gemini → CF failover.",
    },
    "cloudflare": {
        "label": "☁️ Cloudflare First (CF → Gemini → Groq)",
        "short": "☁️ Cloudflare First",
        "base_order": ["cloudflare", "gemini", "groq"],
        "desc": "Manual switch: Cloudflare Workers AI primary rahega; backup Gemini → Groq.",
    },
}


class AIProvidersUnavailable(RuntimeError):
    """Raised when every configured provider fails or is unavailable."""


def is_in_router_groq() -> bool:
    return bool(getattr(_ROUTER_CTX, "in_router_groq", False))


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".aimode_", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def get_provider_mode() -> str:
    """Return persisted routing mode: 'auto' | 'gemini' | 'groq' | 'cloudflare'."""
    with _MODE_LOCK:
        try:
            if _MODE_PATH.exists():
                data = json.loads(_MODE_PATH.read_text(encoding="utf-8"))
                m = str((data or {}).get("mode") or "auto").strip().lower()
                if m in VALID_MODES:
                    return m
        except Exception:
            pass
    return "auto"


def set_provider_mode(mode: str) -> dict[str, Any]:
    """Persist routing mode across restarts."""
    m = str(mode or "auto").strip().lower()
    if m not in VALID_MODES:
        raise ValueError(f"Unsupported provider mode: {mode!r}")
    payload = {
        "mode": m,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    with _MODE_LOCK:
        _atomic_write_json(_MODE_PATH, payload)
    return get_provider_mode_info()


def are_all_groq_keys_cooling(model: str | None = None) -> bool:
    """Return True if no Groq key is currently ready (non-cooling) on the active dual-model pair."""
    try:
        from app.services.api_key_manager import get_api_keys
        from app.services.provider_rotation import key_status
    except Exception:
        return False

    try:
        entries = list(get_api_keys("groq") or [])
        if not entries:
            env_k = os.getenv("GROQ_API_KEY", "").strip()
            if env_k:
                entries = [(1, env_k)]
        if not entries:
            return True

        dual_models = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
        if model and str(model).strip() not in dual_models:
            check_models = [str(model).strip(), *dual_models]
        else:
            check_models = dual_models

        global_st = {x["slot"]: x for x in key_status("groq", entries)}
        for m in check_models:
            m_st = {x["slot"]: x for x in key_status(f"groq:{m}", entries)}
            for slot, _ in entries:
                g = global_st.get(slot, {})
                ms = m_st.get(slot, {})
                g_cool = bool(g.get("cooling_down")) and int(g.get("seconds_remaining", 0) or 0) > 2
                m_cool = bool(ms.get("cooling_down")) and int(ms.get("seconds_remaining", 0) or 0) > 2
                if not g_cool and not m_cool:
                    return False
        return True
    except Exception:
        return False


def get_effective_provider_order(model: str | None = None) -> list[str]:
    """Resolve active provider priority order, auto-jumping to Gemini when Groq keys are cooling in Auto mode."""
    mode = get_provider_mode()
    if mode == "auto":
        if are_all_groq_keys_cooling(model=model):
            return ["gemini", "cloudflare", "groq"]
        return ["groq", "gemini", "cloudflare"]
    return list(VALID_MODES[mode]["base_order"])


def get_provider_mode_info(model: str | None = None) -> dict[str, Any]:
    mode = get_provider_mode()
    meta = VALID_MODES[mode]
    groq_cooling = are_all_groq_keys_cooling(model=model)
    eff_order = get_effective_provider_order(model=model)
    auto_failover = (mode == "auto" and groq_cooling)
    if auto_failover:
        display_chain = "⚡ Auto → 🔵 GEMINI ACTIVE (Groq cooling)"
    elif mode == "auto":
        display_chain = "⚡ Auto Smart (Groq → Gemini → CF)"
    else:
        display_chain = f"{meta['label']} [Manual]"
    return {
        "mode": mode,
        "label": meta["label"],
        "short": meta["short"],
        "desc": meta["desc"],
        "groq_all_cooling": groq_cooling,
        "auto_failover_active": auto_failover,
        "effective_order": eff_order,
        "display_chain": display_chain,
    }


def _provider_order() -> list[str]:
    mode = get_provider_mode()
    if mode != "auto":
        return get_effective_provider_order()
    raw = os.getenv("ELISHA_AI_PROVIDER_ORDER", "").strip()
    if raw:
        allowed = {"groq", "gemini", "cloudflare"}
        order: list[str] = []
        for item in raw.split(","):
            name = item.strip().lower()
            if name in allowed and name not in order:
                order.append(name)
        if order:
            if order[0] == "groq" and are_all_groq_keys_cooling():
                return ["gemini", "cloudflare", "groq"]
            return order
    return get_effective_provider_order()


def _record_usage(provider: str, ok: bool) -> None:
    now = datetime.now(timezone.utc)
    day = now.strftime("%Y-%m-%d")
    with _USAGE_LOCK:
        try:
            data = json.loads(_USAGE_PATH.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        if data.get("utc_date") != day:
            data = {"utc_date": day, "providers": {}}
        providers = data.setdefault("providers", {})
        item = providers.setdefault(provider, {"requests": 0, "success": 0, "failures": 0})
        item["requests"] = int(item.get("requests", 0)) + 1
        key = "success" if ok else "failures"
        item[key] = int(item.get(key, 0)) + 1
        try:
            _USAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
            temp = _USAGE_PATH.with_suffix(".tmp")
            temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            os.replace(temp, _USAGE_PATH)
        except OSError:
            logger.warning("Could not persist AI provider usage counters.")


def get_provider_usage() -> dict[str, Any]:
    try:
        data = json.loads(_USAGE_PATH.read_text(encoding="utf-8"))
        if data.get("utc_date") == datetime.now(timezone.utc).strftime("%Y-%m-%d"):
            return data
    except (OSError, ValueError, AttributeError):
        pass
    return {"utc_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "providers": {}}


def _cloudflare_configured() -> bool:
    return bool(
        os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
        and os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    )


def ask_cloudflare(
    prompt: str,
    conversation_history=None,
    *,
    system_prompt: str | None = None,
    max_completion_tokens: int = 700,
    model: str | None = None,
    temperature: float = 0.3,
) -> str:
    """Call Workers AI through Cloudflare's account REST API with multi-model fallback."""
    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    token = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not account_id or not token:
        raise RuntimeError("Cloudflare Workers AI is not configured.")
    if not prompt or not prompt.strip():
        raise ValueError("Prompt is empty")

    models_to_try: list[str] = []
    # ELISHA_CF_JSON_DASHBOARD_FIX_V1
    for candidate in (
        model if (model and str(model).strip().startswith("@cf/")) else None,
        os.getenv("ELISHA_CLOUDFLARE_MODEL", "").strip(),
        "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
        *CF_FALLBACK_MODELS,
    ):
        if candidate and candidate.startswith("@cf/") and candidate not in models_to_try:
            models_to_try.append(candidate)

    messages: list[dict[str, str]] = []
    if system_prompt and system_prompt.strip():
        messages.append({"role": "system", "content": system_prompt.strip()[:8000]})
    for item in (conversation_history or [])[-6:]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "user").lower()
        role = "assistant" if role in ("assistant", "model") else "user"
        content = item.get("content", item.get("text", ""))
        if isinstance(content, str) and content.strip():
            messages.append({"role": role, "content": content[-4000:]})
    messages.append({"role": "user", "content": prompt.strip()[:12000]})

    payload = {
        "messages": messages,
        "max_tokens": max(64, min(int(max_completion_tokens), 4096)),
        "temperature": float(temperature),
    }

    last_err: Exception | None = None
    with httpx.Client(timeout=CF_TIMEOUT) as client:
        for model_id in models_to_try:
            url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model_id}"
            try:
                response = client.post(
                    url,
                    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                    json=payload,
                )
                if response.status_code != 200:
                    last_err = RuntimeError(f"Cloudflare Workers AI HTTP {response.status_code} ({model_id})")
                    continue
                body = response.json()
                result = body.get("result")
                if isinstance(result, str):
                    answer = result
                elif isinstance(result, dict):
                    answer = result.get("response")
                    if answer is None or answer == "":
                        answer = result.get("output_text")
                    if (answer is None or answer == "") and isinstance(result.get("choices"), list) and result["choices"]:
                        answer = ((result["choices"][0].get("message") or {}).get("content"))
                else:
                    answer = None
                if isinstance(answer, (dict, list)):
                    answer = json.dumps(answer, ensure_ascii=False)
                elif isinstance(answer, (int, float, bool)):
                    answer = str(answer)
                if isinstance(answer, str) and answer.strip():
                    try:
                        from app.services.ai_key_status_service import record_key_telemetry
                        est_tok = max(32, (len(prompt) + len(answer)) // 4)
                        record_key_telemetry(
                            "cloudflare", 1, token, model=model_id,
                            ok=True, status_code=200, tokens_used=est_tok, source="call",
                        )
                    except Exception:
                        pass
                    return answer.strip()
                last_err = RuntimeError(f"Cloudflare returned empty response ({model_id})")
            except Exception as exc:
                last_err = exc
                continue
    raise last_err or RuntimeError("Cloudflare Workers AI failed.")


class _CompatMessage:
    def __init__(self, content: str):
        self.role = "assistant"
        self.content = content


class _CompatChoice:
    def __init__(self, content: str):
        self.index = 0
        self.message = _CompatMessage(content)
        self.finish_reason = "stop"


class _CompatUsage:
    def __init__(self, prompt_tokens: int, completion_tokens: int):
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        self.total_tokens = prompt_tokens + completion_tokens


class _CompatCompletion:
    def __init__(self, content: str, model: str, provider: str, prompt_chars: int):
        self.id = f"compat-{provider}"
        self.object = "chat.completion"
        self.model = model
        self.provider = provider
        self.choices = [_CompatChoice(content)]
        pt = max(1, prompt_chars // 4)
        ct = max(1, len(content) // 4)
        self.usage = _CompatUsage(pt, ct)


def _strip_json_fences(raw: str) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return ""
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\s*```$", "", txt).strip()

    try:
        json.loads(txt)
        return txt
    except Exception:
        pass

    first_obj = txt.find("{")
    last_obj = txt.rfind("}")
    cand = txt[first_obj : last_obj + 1].strip() if (first_obj != -1 and last_obj > first_obj) else txt

    # Escape common LaTeX commands starting with f/b/t/r/n AND any invalid JSON backslash escapes
    latex_bs = re.sub(
        r'(?<!\\)\\(?=(?:frac|beta|theta|rho|nu|tau|times|text|rightarrow|nabla|begin|bar|bold|neq|notin))',
        r'\\\\',
        cand,
    )
    repaired_bs = re.sub(r'(?<!\\)\\(?!["\\/bfnrtu])', r'\\\\', latex_bs)
    repaired_comma = re.sub(r",\s*([}\]])", r"\1", repaired_bs)

    for attempt_str in (cand, repaired_bs, repaired_comma):
        try:
            json.loads(attempt_str)
            return attempt_str
        except Exception:
            continue
    return cand



def is_text_only_messages(messages) -> bool:
    if not isinstance(messages, (list, tuple)) or not messages:
        return False
    for m in messages:
        if not isinstance(m, dict):
            return False
        content = m.get("content")
        if content is not None and not isinstance(content, str):
            return False
    return True


def chat_completion_compat(
    messages: list[dict[str, Any]],
    *,
    provider_order: list[str] | tuple[str, ...] = ("gemini", "cloudflare"),
    max_completion_tokens: int = 1200,
    temperature: float = 0.3,
    response_format: Any = None,
) -> _CompatCompletion:
    """Execute OpenAI-style messages via Gemini / Cloudflare and return a Groq-compatible response object."""
    sys_parts: list[str] = []
    convo: list[dict[str, str]] = []
    for m in messages:
        role = str(m.get("role") or "user").lower()
        content = str(m.get("content") or "").strip()
        if not content:
            continue
        if role == "system":
            sys_parts.append(content)
        else:
            convo.append({"role": role, "content": content})

    want_json = False
    if isinstance(response_format, dict) and "json" in str(response_format.get("type") or "").lower():
        want_json = True
    elif isinstance(response_format, str) and "json" in response_format.lower():
        want_json = True

    if want_json:
        sys_parts.append("IMPORTANT: Return ONLY valid JSON. Do not wrap output in markdown fences or extra prose.")

    system_prompt = "\n\n".join(sys_parts) if sys_parts else None
    if convo:
        prompt = convo[-1]["content"]
        history = convo[:-1]
    else:
        prompt = system_prompt or "Hello"
        history = []
        system_prompt = None

    prompt_chars = len(prompt) + len(system_prompt or "") + sum(len(x["content"]) for x in history)
    errors: list[str] = []

    for prov in provider_order:
        p = str(prov).strip().lower()
        if p == "groq":
            continue
        try:
            if p == "gemini":
                from app.services.gemini_ai import ask_gemini
                ans = ask_gemini(
                    prompt,
                    history or None,
                    system_prompt=system_prompt,
                    max_completion_tokens=max_completion_tokens,
                    temperature=temperature,
                    raise_on_unavailable=True,
                )
                if isinstance(ans, str) and ans.strip():
                    out = _strip_json_fences(ans) if want_json else ans.strip()
                    _record_usage("gemini", True)
                    return _CompatCompletion(out, model="gemini:auto-failover", provider="gemini", prompt_chars=prompt_chars)
                _record_usage("gemini", False)
                errors.append("gemini: empty")
            elif p == "cloudflare":
                if not _cloudflare_configured():
                    errors.append("cloudflare: not configured")
                    continue
                ans = ask_cloudflare(
                    prompt,
                    history or None,
                    system_prompt=system_prompt,
                    max_completion_tokens=max_completion_tokens,
                    temperature=temperature,
                )
                if isinstance(ans, str) and ans.strip():
                    out = _strip_json_fences(ans) if want_json else ans.strip()
                    _record_usage("cloudflare", True)
                    return _CompatCompletion(out, model=CF_DEFAULT_MODEL, provider="cloudflare", prompt_chars=prompt_chars)
                _record_usage("cloudflare", False)
                errors.append("cloudflare: empty")
        except Exception as exc:
            _record_usage(p, False)
            errors.append(f"{p}: {type(exc).__name__}({str(exc)[:90]})")
            logger.warning("Compat failover provider=%s failed: %s", p, exc)

    raise AIProvidersUnavailable("Fallback providers failed: " + " | ".join(errors))


def ask_ai(
    prompt: str,
    conversation_history=None,
    *,
    system_prompt: str | None = None,
    max_completion_tokens: int = 700,
    raise_on_unavailable: bool = False,
    provider_order: list[str] | tuple[str, ...] | None = None,
    model: str | None = None,
    temperature: float = 0.3,
    max_prompt_chars: int = 4500,
) -> str:
    """Try configured providers in smart order (supports Auto Groq-cooldown failover & Manual Switch)."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Prompt is empty")

    from app.services.groq_ai import ask_groq
    from app.services.gemini_ai import ask_gemini

    order = list(provider_order) if provider_order else _provider_order()
    errors: list[str] = []
    for provider in order:
        provider = str(provider).strip().lower()
        try:
            if provider == "groq":
                prev_flag = getattr(_ROUTER_CTX, "in_router_groq", False)
                _ROUTER_CTX.in_router_groq = True
                try:
                    answer = ask_groq(
                        prompt, conversation_history,
                        system_prompt=system_prompt,
                        max_completion_tokens=max_completion_tokens,
                        max_prompt_chars=max_prompt_chars,
                        temperature=temperature,
                        raise_on_unavailable=True,
                    )
                finally:
                    _ROUTER_CTX.in_router_groq = prev_flag
            elif provider == "gemini":
                gem_model = model if (model and "gemini" in str(model).lower()) else None
                answer = ask_gemini(
                    prompt, conversation_history,
                    system_prompt=system_prompt,
                    max_completion_tokens=max_completion_tokens,
                    model=gem_model,
                    temperature=temperature,
                    raise_on_unavailable=True,
                )
            elif provider == "cloudflare":
                cf_model = model if (model and str(model).strip().startswith("@cf/")) else None
                answer = ask_cloudflare(
                    prompt, conversation_history,
                    system_prompt=system_prompt,
                    max_completion_tokens=max_completion_tokens,
                    model=cf_model,
                    temperature=temperature,
                )
            else:
                continue

            if isinstance(answer, str) and answer.strip():
                _record_usage(provider, True)
                return answer.strip()
            _record_usage(provider, False)
            errors.append(f"{provider}: empty")
        except Exception as exc:
            _record_usage(provider, False)
            errors.append(f"{provider}: {type(exc).__name__}({str(exc)[:80]})")
            logger.warning("AI router provider=%s failed; falling back to next provider. err=%s", provider, exc)

    if raise_on_unavailable:
        raise AIProvidersUnavailable("All AI providers failed: " + " | ".join(errors))
    logger.error("All AI providers failed: %s", " | ".join(errors))
    return ""
