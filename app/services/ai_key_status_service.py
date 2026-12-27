"""app/services/ai_key_status_service.py — Live Dual-Model 4,00,000 TPD Telemetry & Key Manager (v5)."""
from __future__ import annotations

import concurrent.futures
import hashlib
import html
import inspect
import json
import logging
import os
import re
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
PACIFIC_TZ = ZoneInfo("America/Los_Angeles")

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "app" / "data"
TELEMETRY_FILE = DATA_DIR / "ai_key_telemetry.json"
ROTATION_FILE = DATA_DIR / "provider_rotation_state.json"
USAGE_FILE = DATA_DIR / "ai_provider_usage.json"
DAILY_KEY_FILE = DATA_DIR / "ai_question_daily_key.json"

GROQ_MODEL_120B = "openai/gpt-oss-120b"
GROQ_MODEL_20B = "openai/gpt-oss-20b"
GROQ_DUAL_MODELS: tuple[str, str] = (GROQ_MODEL_120B, GROQ_MODEL_20B)

GROQ_MODEL_TPD_DEFAULTS: dict[str, int] = {
    GROQ_MODEL_120B: 200_000,
    GROQ_MODEL_20B: 200_000,
}
GROQ_MODEL_RPD_DEFAULTS: dict[str, int] = {
    GROQ_MODEL_120B: 1_000,
    GROQ_MODEL_20B: 1_000,
}
# ELISHA_GEMINI_RPD_TPM_DASH_V1
GEMINI_DEFAULT_TPD_PER_KEY = 250_000
GEMINI_DEFAULT_TPM_PER_KEY = 250_000
GEMINI_DEFAULT_RPD_PER_KEY = 1_000


def _gemini_pt_day() -> str:
    try:
        from zoneinfo import ZoneInfo
        from datetime import datetime
        return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")
    except Exception:
        return _ist_day()


def _short_gemini_model(name: str) -> str:
    m = str(name or "").strip()
    if m.startswith("models/"):
        m = m[7:]
    if m.startswith("gemini-"):
        return m[7:]
    return m or "flash-lite"

CF_DAILY_NEURONS_LIMIT = 10_000
CF_NEURONS_PER_CALL_EST = 15

_TPD_ERR_RE = re.compile(
    r"tokens per day\s*\(TPD\).*?Limit\s+(\d+).*?Used\s+(\d+)",
    re.IGNORECASE | re.DOTALL,
)
_ORG_ERR_RE = re.compile(r"organization\s+[`'\"]?(org_[A-Za-z0-9]+)[`'\"]?", re.IGNORECASE)

_LOCK = threading.RLock()


def _fp(api_key: str) -> str:
    return hashlib.sha256(str(api_key or "").strip().encode("utf-8")).hexdigest()


def _utc_day() -> str:
    """UTC date string — aligns cleanly with Groq's 05:30 AM IST (00:00 UTC) daily quota reset."""
    return datetime.now(timezone.utc).date().isoformat()


def _ist_day() -> str:
    return datetime.now(IST).date().isoformat()


def mask_key(api_key: str | None) -> str:
    s = str(api_key or "").strip()
    if not s:
        return "Not set"
    if len(s) <= 8:
        return "••••"
    return f"{s[:4]}•••{s[-4:]}"


def _short_model(model: str | None) -> str:
    s = str(model or "").strip()
    if not s:
        return ""
    if "/" in s:
        s = s.rsplit("/", 1)[-1]
    return s.replace("gpt-oss-", "").replace("gemini-", "g-")[:16]


def fmt_tokens_compact(tokens: int | float) -> str:
    """Format tokens concisely: 400K, 198K, 12.4K, 850."""
    n = max(0, int(round(float(tokens or 0))))
    if n >= 100_000:
        if n % 1000 == 0:
            return f"{n // 1000}K"
        return f"{n / 1000:.0f}K"
    if n >= 10_000:
        return f"{n / 1000:.1f}K"
    if n >= 1_000:
        return f"{n / 1000:.1f}K"
    return str(n)


def fmt_tokens_indian(tokens: int | float) -> str:
    """Format large pool totals in Indian Lakhs (e.g. 40.0L, 19.8L) or K for smaller numbers."""
    n = max(0, int(round(float(tokens or 0))))
    if n >= 100_000:
        val = n / 100_000.0
        return f"{val:.1f}L" if val < 100 else f"{val:.0f}L"
    if n >= 1_000:
        return f"{n / 1000.0:.1f}K"
    return str(n)


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, type(default)):
                return data
    except Exception:
        pass
    return default


def _write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".aikey_tmp_", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def parse_duration_seconds(raw: str | None) -> float | None:
    if not raw:
        return None
    s = str(raw).strip().lower()
    if not s:
        return None
    try:
        return max(0.0, float(s))
    except ValueError:
        pass
    total = 0.0
    matched = False
    for val, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(d|h|m|ms|s)", s):
        matched = True
        v = float(val)
        if unit == "d":
            total += v * 86400.0
        elif unit == "h":
            total += v * 3600.0
        elif unit == "m":
            total += v * 60.0
        elif unit == "s":
            total += v
        elif unit == "ms":
            total += v / 1000.0
    return total if matched else None


def fmt_countdown(seconds: float | int | None) -> str:
    if seconds is None:
        return "—"
    sec = max(0, int(round(float(seconds))))
    if sec == 0:
        return "Now"
    d, rem = divmod(sec, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    if d > 0:
        return f"{d}d {h}h {m}m"
    if h > 0:
        return f"{h}h {m}m"
    if m > 0:
        return f"{m}m {s}s"
    return f"{s}s"


def fmt_ist(ts: float | None) -> str:
    if not ts or ts <= 0:
        return "—"
    dt = datetime.fromtimestamp(float(ts), tz=IST)
    now = datetime.now(IST)
    if dt.date() == now.date():
        return dt.strftime("%I:%M %p IST")
    return dt.strftime("%d %b, %I:%M %p IST")


def make_bar(remaining: float, total: float, width: int = 10) -> tuple[str, int]:
    if total <= 0:
        return ("░" * width), 0
    ratio = max(0.0, min(1.0, float(remaining) / float(total)))
    filled = int(round(ratio * width))
    pct = int(round(ratio * 100))
    return ("█" * filled) + ("░" * (width - filled)), pct


def next_utc_midnight_ist() -> tuple[float, str, str]:
    now_utc = datetime.now(timezone.utc)
    nxt = (now_utc + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    ts = nxt.timestamp()
    return ts, fmt_ist(ts), fmt_countdown(ts - time.time())


def next_gemini_daily_reset_ist() -> tuple[float, str, str]:
    now_pt = datetime.now(PACIFIC_TZ)
    nxt = (now_pt + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    ts = nxt.timestamp()
    return ts, fmt_ist(ts), fmt_countdown(ts - time.time())


# ==============================================================================
# REAL-TIME TELEMETRY RECORDER (PER-CALL HEADERS + LIVE TPD TOKENS PER MODEL)
# ==============================================================================
def record_key_telemetry(
    provider: str,
    slot: int,
    api_key: str,
    *,
    model: str | None = None,
    ok: bool = True,
    status_code: int | None = None,
    error: str | None = None,
    headers: dict[str, str] | None = None,
    tokens_used: int | None = None,
    models_count: int | None = None,
    models_sample: list[str] | None = None,
    source: str = "call",
) -> None:
    prov = provider.lower().strip()
    fp = _fp(api_key)
    now = time.time()
    today_ist = _ist_day()
    today_utc = _utc_day()

    with _LOCK:
        data = _read_json(TELEMETRY_FILE, {"version": 3, "providers": {}})
        data["version"] = 3
        provs = data.setdefault("providers", {})
        ps = provs.setdefault(prov, {
            "keys": {},
            "models_count": 0,
            "models_sample": [],
            "day_ist": today_ist,
            "day_utc": today_utc,
            "calls_today": 0,
            "ok_today": 0,
            "fail_today": 0,
            "tokens_today": 0,
        })

        if ps.get("day_utc") != today_utc:
            ps["day_utc"] = today_utc
            ps["tokens_today"] = 0
        if ps.get("day_ist") != today_ist:
            ps["day_ist"] = today_ist
            ps["calls_today"] = 0
            ps["ok_today"] = 0
            ps["fail_today"] = 0

        keys_map = ps.setdefault("keys", {})
        rec = keys_map.setdefault(fp, {
            "slot": int(slot),
            "day_ist": today_ist,
            "day_utc": today_utc,
            "calls_today": 0,
            "ok_today": 0,
            "fail_today": 0,
            "tokens_today": 0,
            "models_quota": {},
        })

        if rec.get("day_utc") != today_utc:
            rec["day_utc"] = today_utc
            rec["tokens_today"] = 0
        if rec.get("day_ist") != today_ist:
            rec["day_ist"] = today_ist
            rec["calls_today"] = 0
            rec["ok_today"] = 0
            rec["fail_today"] = 0

        rec["slot"] = int(slot)
        rec["last_seen"] = now
        rec["last_source"] = source
        if model:
            rec["last_model"] = str(model)

        if source == "call":
            ps["calls_today"] = int(ps.get("calls_today", 0)) + 1
            rec["calls_today"] = int(rec.get("calls_today", 0)) + 1
            if ok:
                ps["ok_today"] = int(ps.get("ok_today", 0)) + 1
                rec["ok_today"] = int(rec.get("ok_today", 0)) + 1
            else:
                ps["fail_today"] = int(ps.get("fail_today", 0)) + 1
                rec["fail_today"] = int(rec.get("fail_today", 0)) + 1

        rec["last_ok"] = bool(ok)
        if status_code is not None:
            rec["last_status"] = int(status_code)
        if ok:
            rec["last_error"] = ""
            ps["active_slot"] = int(slot)
            ps["active_fp"] = fp
            if model:
                ps["active_model"] = str(model)
            ps["active_at"] = now
        elif error:
            rec["last_error"] = str(error)[:180]
            # Extract org_id if Groq returned one
            mo = _ORG_ERR_RE.search(str(error))
            if mo:
                rec["org_id"] = mo.group(1)

        if models_count is not None:
            ps["models_count"] = int(models_count)
        if models_sample:
            ps["models_sample"] = list(models_sample)[:15]

        # Ensure per-model quota sub-record exists and rolls over on UTC midnight (05:30 AM IST)
        mq = rec.setdefault("models_quota", {})
        mkey = str(model).strip() if model else ""
        mrec: dict[str, Any] | None = None
        if mkey:
            mrec = mq.setdefault(mkey, {
                "day_utc": today_utc,
                "tpd_limit": GROQ_MODEL_TPD_DEFAULTS.get(mkey, 200_000),
                "tpd_used": 0,
                "calls_today": 0,
            })
            if mrec.get("day_utc") != today_utc:
                mrec["day_utc"] = today_utc
                mrec["tpd_used"] = 0
                mrec["calls_today"] = 0
                # Stale RPD from yesterday resets on UTC midnight too
                mrec.pop("rpd_remaining", None)
            mrec.setdefault("tpd_limit", GROQ_MODEL_TPD_DEFAULTS.get(mkey, 200_000))
            mrec.setdefault("tpd_used", 0)
            mrec["last_ok"] = bool(ok)
            if status_code is not None:
                mrec["last_status"] = int(status_code)
            if source == "call":
                mrec["calls_today"] = int(mrec.get("calls_today", 0)) + 1

            # Accumulate real token usage from response.usage.total_tokens!
            tok_n = int(tokens_used or 0)
            if tok_n > 0:
                mrec["tpd_used"] = int(mrec.get("tpd_used", 0)) + tok_n
                rec["tokens_today"] = int(rec.get("tokens_today", 0)) + tok_n
                ps["tokens_today"] = int(ps.get("tokens_today", 0)) + tok_n
                mrec["updated_at"] = now

            # Sync exact TPD Limit & Used if Groq returned a 429 TPD error message!
            if error:
                mtpd = _TPD_ERR_RE.search(str(error))
                if mtpd:
                    lim_tpd = int(mtpd.group(1))
                    used_tpd = int(mtpd.group(2))
                    mrec["tpd_limit"] = lim_tpd
                    mrec["tpd_used"] = max(int(mrec.get("tpd_used", 0)), used_tpd)
                    mrec["updated_at"] = now

        # Parse real HTTP x-ratelimit-* headers (captured on BOTH live calls AND probes!)
        if headers:
            h = {str(k).lower(): str(v) for k, v in headers.items()}

            def _int_h(k: str) -> int | None:
                v = h.get(k)
                if v is None:
                    return None
                try:
                    return int(float(v))
                except ValueError:
                    return None

            lim_req = _int_h("x-ratelimit-limit-requests")
            rem_req = _int_h("x-ratelimit-remaining-requests")
            lim_tok = _int_h("x-ratelimit-limit-tokens")
            rem_tok = _int_h("x-ratelimit-remaining-tokens")
            rst_req = parse_duration_seconds(h.get("x-ratelimit-reset-requests"))
            rst_tok = parse_duration_seconds(h.get("x-ratelimit-reset-tokens"))
            retry_after = parse_duration_seconds(h.get("retry-after"))

            has_rl = any(x is not None for x in (lim_req, rem_req, lim_tok, rem_tok))
            if has_rl:
                if lim_req is not None:
                    rec["rpd_limit"] = lim_req
                if rem_req is not None:
                    rec["rpd_remaining"] = rem_req
                if lim_tok is not None:
                    rec["tpm_limit"] = lim_tok
                if rem_tok is not None:
                    rec["tpm_remaining"] = rem_tok
                if rst_req is not None:
                    rec["rpd_reset_at"] = now + rst_req
                    rec["rpd_reset_raw"] = h.get("x-ratelimit-reset-requests", "")
                if rst_tok is not None:
                    rec["tpm_reset_at"] = now + rst_tok
                if retry_after is not None:
                    rec["retry_after_at"] = now + retry_after
                if mrec is not None:
                    rec["rpd_model"] = mkey
                    if lim_req is not None:
                        mrec["rpd_limit"] = lim_req
                    if rem_req is not None:
                        mrec["rpd_remaining"] = rem_req
                    if lim_tok is not None:
                        mrec["tpm_limit"] = lim_tok
                    if rem_tok is not None:
                        mrec["tpm_remaining"] = rem_tok
                    if rst_req is not None:
                        mrec["rpd_reset_at"] = now + rst_req
                    mrec["updated_at"] = now
                    mrec["source"] = source
                rec["probed_at"] = now

        if prov == "gemini" and source == "call":
            _pt_day = _gemini_pt_day()
            if ps.get("day_pt") != _pt_day:
                ps["day_pt"] = _pt_day
                ps["calls_pt"] = 0
                ps["ok_pt"] = 0
                ps["fail_pt"] = 0
                ps["tokens_pt"] = 0
                ps["gemini_models"] = {}
            if rec.get("day_pt") != _pt_day:
                rec["day_pt"] = _pt_day
                rec["calls_pt"] = 0
                rec["ok_pt"] = 0
                rec["fail_pt"] = 0
                rec["tokens_pt"] = 0
                rec["gemini_models"] = {}

            _tok_val = int(tokens_used or 0)
            if _tok_val <= 0 and ok:
                _tok_val = 800

            ps["calls_pt"] = int(ps.get("calls_pt", 0) or 0) + 1
            rec["calls_pt"] = int(rec.get("calls_pt", 0) or 0) + 1
            if ok:
                ps["ok_pt"] = int(ps.get("ok_pt", 0) or 0) + 1
                rec["ok_pt"] = int(rec.get("ok_pt", 0) or 0) + 1
                ps["tokens_pt"] = int(ps.get("tokens_pt", 0) or 0) + _tok_val
                rec["tokens_pt"] = int(rec.get("tokens_pt", 0) or 0) + _tok_val
                rec["tokens_exact"] = bool(tokens_used and int(tokens_used) > 0) or bool(rec.get("tokens_exact"))
            else:
                ps["fail_pt"] = int(ps.get("fail_pt", 0) or 0) + 1
                rec["fail_pt"] = int(rec.get("fail_pt", 0) or 0) + 1

            # Rolling 60-second TPM / RPM window per key
            _win = [
                x for x in (rec.get("tpm_window") or [])
                if isinstance(x, list) and len(x) >= 2 and (now - float(x[0])) <= 60.0
            ]
            if ok:
                _win.append([round(now, 2), _tok_val])
            rec["tpm_window"] = _win[-80:]

            # Per-model tracking (both per-key and pool-wide)
            _gm_name = str(model or rec.get("last_model") or "gemini-3.5-flash-lite").strip()
            for _container in (rec, ps):
                _gm_map = _container.setdefault("gemini_models", {})
                _gm_rec = _gm_map.setdefault(_gm_name, {
                    "calls": 0,
                    "ok": 0,
                    "fail": 0,
                    "tokens": 0,
                    "last_ok": True,
                    "last_status": 200,
                    "last_seen": now,
                    "last_429_at": 0.0,
                    "last_ok_at": 0.0,
                    "last_error": "",
                })
                _gm_rec["calls"] = int(_gm_rec.get("calls", 0) or 0) + 1
                _gm_rec["last_seen"] = now
                _gm_rec["last_ok"] = bool(ok)
                if status_code is not None:
                    _gm_rec["last_status"] = int(status_code)
                if ok:
                    _gm_rec["ok"] = int(_gm_rec.get("ok", 0) or 0) + 1
                    _gm_rec["tokens"] = int(_gm_rec.get("tokens", 0) or 0) + _tok_val
                    _gm_rec["last_error"] = ""
                    _gm_rec["last_429_at"] = 0.0
                    _gm_rec["last_ok_at"] = now
                else:
                    _gm_rec["fail"] = int(_gm_rec.get("fail", 0) or 0) + 1
                    if error:
                        _gm_rec["last_error"] = str(error)[:120]
                    if status_code == 429:
                        _gm_rec["last_429_at"] = now

        try:
            _write_json_atomic(TELEMETRY_FILE, data)
        except Exception:
            logger.debug("Failed writing ai_key_telemetry.json", exc_info=True)


# ==============================================================================
# KEY STORE ACCESSORS (GROQ + GEMINI + CLOUDFLARE — ZERO GHOST KEYS)
# ==============================================================================
def list_groq_keys() -> list[tuple[int, str]]:
    from app.services.api_key_manager import get_api_keys
    entries = list(get_api_keys("groq"))
    if not entries:
        env_k = os.getenv("GROQ_API_KEY", "").strip()
        if env_k:
            entries = [(1, env_k)]
    return entries


def _ensure_rebrand_db():
    try:
        from app.rebrand import db as rebrand_db
        if hasattr(rebrand_db, "init_db"):
            rebrand_db.init_db()
        return rebrand_db
    except Exception:
        return None


def list_gemini_keys() -> list[tuple[int, str, Any]]:
    out: list[tuple[int, str, Any]] = []
    seen: set[str] = set()

    try:
        from app.services.api_key_manager import get_api_keys
        for slot, k in get_api_keys("gemini"):
            if k and k not in seen:
                seen.add(k)
                out.append((len(out) + 1, k, f"json:{slot}"))
    except Exception:
        pass

    rdb = _ensure_rebrand_db()
    if rdb is not None and hasattr(rdb, "get_gemini_keys"):
        try:
            rows = rdb.get_gemini_keys() or []
            for idx, row in enumerate(rows, start=1):
                if isinstance(row, dict):
                    k = str(row.get("api_key") or "").strip()
                    rid = row.get("id", idx)
                else:
                    try:
                        k = str(row["api_key"] or "").strip()
                        rid = row["id"] if "id" in row.keys() else idx
                    except Exception:
                        k = str(row).strip()
                        rid = idx
                if k and k not in seen:
                    seen.add(k)
                    out.append((len(out) + 1, k, f"rdb:{rid}"))
        except Exception:
            logger.debug("rebrand db get_gemini_keys failed", exc_info=True)

    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "VERTEX_API_KEY"):
        env_k = os.getenv(env_name, "").strip()
        if env_k and env_k not in seen:
            seen.add(env_k)
            out.append((len(out) + 1, env_k, f"env:{env_name}"))
    multi = os.getenv("GEMINI_API_KEYS", "").strip()
    if multi:
        for i, part in enumerate(multi.split(","), start=1):
            pk = part.strip()
            if pk and pk not in seen:
                seen.add(pk)
                out.append((len(out) + 1, pk, f"env:GEMINI_API_KEYS_{i}"))

    return out


def add_gemini_key(api_key: str, added_by: int = 8949872235) -> tuple[bool, str]:
    api_key = api_key.strip()
    if not api_key:
        return False, "Empty API key."
    if any(k == api_key for _, k, _ in list_gemini_keys()):
        return False, "Ye Gemini key already added hai."

    try:
        from app.services.api_key_manager import get_api_keys, set_api_key
        json_existing = get_api_keys("gemini")
        used = {s for s, _ in json_existing}
        slot = next((s for s in range(1, 21) if s not in used), len(json_existing) + 1)
        set_api_key("gemini", api_key, slot)
    except Exception as exc:
        return False, f"Save error: {exc}"

    rdb = _ensure_rebrand_db()
    if rdb is not None:
        for fn_name in ("add_gemini_key", "save_gemini_key", "insert_gemini_key"):
            fn = getattr(rdb, fn_name, None)
            if callable(fn):
                try:
                    sig = inspect.signature(fn)
                    if len(sig.parameters) == 1:
                        fn(api_key)
                    else:
                        fn(api_key, added_by)
                    break
                except Exception:
                    pass

    return True, f"Gemini Key #{slot} saved & active across all modules!"


def _purge_key_state(provider: str, api_key: str) -> None:
    if not api_key:
        return
    prov = provider.lower().strip()
    fp = _fp(api_key)
    with _LOCK:
        try:
            data = _read_json(TELEMETRY_FILE, {"version": 3, "providers": {}})
            p_keys = data.get("providers", {}).get(prov, {}).get("keys")
            if isinstance(p_keys, dict) and fp in p_keys:
                del p_keys[fp]
                _write_json_atomic(TELEMETRY_FILE, data)
        except Exception:
            pass
    try:
        from app.services import provider_rotation as pr
        pr._load()
        with pr._LOCK:
            changed = False
            for pname, pdata in pr._STATE.get("providers", {}).items():
                if pname == prov or pname.startswith(f"{prov}:"):
                    p_keys = pdata.get("keys")
                    if isinstance(p_keys, dict) and fp in p_keys:
                        del p_keys[fp]
                        changed = True
            if changed:
                pr._save_locked()
    except Exception:
        pass


def _delete_from_rebrand_db_by_value(key_val: str) -> bool:
    removed = False
    rdb = _ensure_rebrand_db()
    if rdb is None:
        return False

    matched_ids: list[Any] = []
    if hasattr(rdb, "get_gemini_keys"):
        try:
            for row in (rdb.get_gemini_keys() or []):
                if isinstance(row, dict):
                    rk = str(row.get("api_key") or "").strip()
                    rid = row.get("id")
                else:
                    try:
                        rk = str(row["api_key"] or "").strip()
                        rid = row["id"] if "id" in row.keys() else None
                    except Exception:
                        rk = str(row).strip()
                        rid = None
                if rk == key_val and rid is not None:
                    matched_ids.append(rid)
        except Exception:
            pass

    for fn_name in ("delete_gemini_key", "remove_gemini_key", "del_gemini_key", "delete_key", "remove_key"):
        fn = getattr(rdb, fn_name, None)
        if not callable(fn):
            continue
        for rid in matched_ids:
            try:
                fn(rid)
                removed = True
            except Exception:
                pass
        try:
            fn(key_val)
            removed = True
        except Exception:
            pass

    try:
        import sqlite3
        db_candidates: list[Path] = []
        for attr in ("DB_PATH", "DATABASE_PATH", "REBRAND_DB", "DB_FILE"):
            val = getattr(rdb, attr, None)
            if val:
                db_candidates.append(Path(str(val)))
        for fallback_name in ("rebrand.db", "app/rebrand/rebrand.db", "app/data/rebrand.db"):
            db_candidates.append(BASE_DIR / fallback_name)

        seen_paths: set[str] = set()
        for dbp in db_candidates:
            sp = str(dbp.resolve()) if dbp.exists() else ""
            if not sp or sp in seen_paths:
                continue
            seen_paths.add(sp)
            with sqlite3.connect(sp, timeout=10) as conn:
                tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
                for tbl in tables:
                    cols = [c[1] for c in conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
                    if "api_key" in cols:
                        cur = conn.execute(f'DELETE FROM "{tbl}" WHERE TRIM(api_key) = ?', (key_val,))
                        if cur.rowcount and cur.rowcount > 0:
                            removed = True
                conn.commit()
    except Exception:
        logger.debug("Direct SQLite rebrand cleanup skipped", exc_info=True)

    return removed


def delete_groq_key(slot: int) -> bool:
    from app.services import api_key_manager as akm
    slot_str = str(int(slot))
    old_val = ""
    with akm._lock:
        data = akm._normalise_groq(akm._load_keys())
        groq_map = data.get("groq")
        if not isinstance(groq_map, dict) or slot_str not in groq_map:
            return False
        old_val = str(groq_map[slot_str] or "").strip()
        del groq_map[slot_str]
        akm._save_keys(data)
    if old_val:
        _purge_key_state("groq", old_val)
    return True


def replace_groq_key(slot: int, new_key: str) -> tuple[bool, str]:
    from app.services import api_key_manager as akm
    new_key = str(new_key or "").strip()
    slot_int = int(slot)
    if not new_key:
        return False, "Empty Groq API key."
    old_val = ""
    with akm._lock:
        data = akm._normalise_groq(akm._load_keys())
        groq_map = data.setdefault("groq", {})
        old_val = str(groq_map.get(str(slot_int), "") or "").strip()
        groq_map[str(slot_int)] = new_key
        akm._save_keys(data)
    if old_val and old_val != new_key:
        _purge_key_state("groq", old_val)
    _purge_key_state("groq", new_key)
    return True, f"Groq Slot #{slot_int} replaced ✅"


def delete_gemini_key(display_slot: int) -> tuple[bool, str]:
    items = list_gemini_keys()
    match = next((it for it in items if it[0] == int(display_slot)), None)
    if not match:
        return False, f"Gemini slot #{display_slot} not found."
    _, key_val, rid = match

    if isinstance(rid, str) and rid.startswith("env:"):
        return False, f"{rid} .env is loaded from .env — it must be removed by editing .env."

    removed_any = False
    try:
        from app.services import api_key_manager as akm
        with akm._lock:
            data = akm._load_keys()
            gm = data.get("gemini")
            if isinstance(gm, dict):
                to_del = [k for k, v in gm.items() if str(v).strip() == key_val]
                for dk in to_del:
                    del gm[dk]
                    removed_any = True
                if to_del:
                    akm._save_keys(data)
    except Exception:
        pass

    if _delete_from_rebrand_db_by_value(key_val):
        removed_any = True

    _purge_key_state("gemini", key_val)

    still_present = any(k == key_val for _, k, _ in list_gemini_keys())
    if still_present:
        return False, f"Gemini Key #{display_slot} is still present in .env or an external store."
    return (True, f"Gemini Key #{display_slot} deleted ✅") if removed_any else (False, f"Could not delete Gemini Key #{display_slot}")


def replace_gemini_key(display_slot: int, new_key: str, added_by: int = 8949872235) -> tuple[bool, str]:
    new_key = str(new_key or "").strip()
    if not new_key:
        return False, "Empty Gemini API key."

    items = list_gemini_keys()
    match = next((it for it in items if it[0] == int(display_slot)), None)
    if not match:
        return False, f"Gemini slot #{display_slot} not found."
    _, old_key, rid = match

    if isinstance(rid, str) and rid.startswith("env:"):
        return False, f"{rid} .env is loaded from .env — update it in .env or add a new key via ➕ Add Key."

    if old_key != new_key and any(k == new_key for _, k, _ in items):
        return False, "This Gemini key is already added in another slot."

    try:
        from app.services import api_key_manager as akm
        with akm._lock:
            data = akm._load_keys()
            gm = data.get("gemini")
            if not isinstance(gm, dict):
                gm = {}
                data["gemini"] = gm
            target_json_slot = None
            for k_slot, v_key in gm.items():
                if str(v_key).strip() == old_key:
                    target_json_slot = k_slot
                    break
            if target_json_slot is None and isinstance(rid, str) and rid.startswith("json:"):
                target_json_slot = rid.split(":", 1)[1]
            if target_json_slot is None:
                used = {int(s) for s in gm.keys() if str(s).isdigit()}
                target_json_slot = str(next((s for s in range(1, 21) if s not in used), len(gm) + 1))
            gm[str(target_json_slot)] = new_key
            akm._save_keys(data)
    except Exception as exc:
        return False, f"Save error: {exc}"

    _delete_from_rebrand_db_by_value(old_key)
    rdb = _ensure_rebrand_db()
    if rdb is not None:
        for fn_name in ("add_gemini_key", "save_gemini_key", "insert_gemini_key"):
            fn = getattr(rdb, fn_name, None)
            if callable(fn):
                try:
                    sig = inspect.signature(fn)
                    if len(sig.parameters) == 1:
                        fn(new_key)
                    else:
                        fn(new_key, added_by)
                    break
                except Exception:
                    pass

    _purge_key_state("gemini", old_key)
    _purge_key_state("gemini", new_key)
    return True, f"Gemini Slot #{display_slot} replaced ✅"


def clear_all_cooldowns() -> int:
    try:
        from app.services import provider_rotation as pr
        pr._load()
        cleared = 0
        with pr._LOCK:
            for prov_state in pr._STATE.get("providers", {}).values():
                for kstate in prov_state.get("keys", {}).values():
                    if float(kstate.get("cooldown_until", 0) or 0) > time.time():
                        kstate["cooldown_until"] = 0
                        kstate["consecutive_failures"] = 0
                        kstate["reason"] = "cleared_by_owner"
                        cleared += 1
            pr._save_locked()
        return cleared
    except Exception:
        logger.debug("clear_all_cooldowns failed", exc_info=True)
        return 0


# ==============================================================================
# LIVE VALIDATORS & PARALLEL DUAL-MODEL PROBE (120b + 20b + GEMINI 3.8 + CF)
# ==============================================================================
def validate_groq_key(api_key: str) -> tuple[bool, str, int]:
    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.get(
                "https://api.groq.com/openai/v1/models",
                headers={"Authorization": f"Bearer {api_key.strip()}"},
            )
            if r.status_code == 200:
                models = [m.get("id", "") for m in (r.json().get("data") or []) if m.get("id")]
                return True, f"Valid ({len(models)} models)", len(models)
            return False, f"HTTP {r.status_code}", 0
    except Exception as exc:
        return False, type(exc).__name__, 0


def validate_gemini_key(api_key: str) -> tuple[bool, str, int]:
    key = api_key.strip()
    if len(key) < 12:
        return False, "Key bahut short hai", 0
    try:
        from app.services.gemini_ai import DEFAULT_GEMINI_MODEL_CHAIN, classify_gemini_error, discover_live_gemini_models
        with httpx.Client(timeout=12.0) as client:
            r = client.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                params={"key": key},
            )
            if r.status_code == 200:
                raw = r.json().get("models") or []
                gen_models = [
                    str(m.get("name", "")).replace("models/", "")
                    for m in raw
                    if "generateContent" in (m.get("supportedGenerationMethods") or [])
                    and "gemini" in str(m.get("name", "")).lower()
                ]
                live_chain = discover_live_gemini_models(key, force=True) or list(DEFAULT_GEMINI_MODEL_CHAIN)
                ping = client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{live_chain[0]}:generateContent",
                    headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                    json={"contents": [{"parts": [{"text": "ok"}]}], "generationConfig": {"maxOutputTokens": 4}},
                )
                if ping.status_code == 403:
                    try:
                        detail = str((ping.json().get("error") or {}).get("message") or "")
                    except Exception:
                        detail = ping.text
                    _, short = classify_gemini_error(403, detail)
                    return False, short, 0
                return True, f"Valid ({len(gen_models)} models • {live_chain[0]})", len(gen_models)
            try:
                detail = str((r.json().get("error") or {}).get("message") or f"HTTP {r.status_code}")
            except Exception:
                detail = f"HTTP {r.status_code}"
            _, short = classify_gemini_error(r.status_code, detail)
            return False, short, 0
    except Exception as exc:
        return False, type(exc).__name__, 0


def _probe_single_groq_key(slot: int, api_key: str, *, fetch_models: bool = False) -> bool:
    """Probe BOTH openai/gpt-oss-120b and openai/gpt-oss-20b on a single Groq key."""
    m_count = None
    m_sample = None
    any_ok = False
    with httpx.Client(timeout=12.0) as client:
        if fetch_models:
            try:
                mr = client.get(
                    "https://api.groq.com/openai/v1/models",
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                if mr.status_code == 200:
                    mids = sorted(m.get("id", "") for m in (mr.json().get("data") or []) if m.get("id"))
                    m_count = len(mids)
                    m_sample = mids[:12]
            except Exception:
                pass

        for idx, gmodel in enumerate(GROQ_DUAL_MODELS):
            try:
                r = client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={
                        "model": gmodel,
                        "messages": [{"role": "user", "content": "ok"}],
                        "max_tokens": 1,
                        "temperature": 0,
                    },
                )
                ok = r.status_code == 200
                tok_used = 0
                if ok:
                    try:
                        u = (r.json().get("usage") or {})
                        tok_used = int(u.get("total_tokens", 0) or 0)
                    except Exception:
                        tok_used = 0
                    any_ok = True
                    try:
                        from app.services.provider_rotation import record_success
                        record_success(f"groq:{gmodel}", api_key)
                        record_success("groq", api_key)
                    except Exception:
                        pass
                err_txt = "" if ok else f"HTTP {r.status_code}: {r.text[:180]}"
                record_key_telemetry(
                    "groq", slot, api_key,
                    model=gmodel, ok=ok, status_code=r.status_code, error=err_txt,
                    headers=dict(r.headers), tokens_used=tok_used,
                    models_count=(m_count if idx == 0 else None),
                    models_sample=(m_sample if idx == 0 else None),
                    source="probe",
                )
                # If key is 401 invalid, don't waste a second request
                if r.status_code == 401:
                    break
            except Exception as exc:
                record_key_telemetry(
                    "groq", slot, api_key, model=gmodel, ok=False, error=type(exc).__name__, source="probe"
                )
    return any_ok


def _probe_single_gemini_key(client: httpx.Client, slot: int, api_key: str) -> tuple[bool, str]:
    from app.services.gemini_ai import (
        DEFAULT_GEMINI_MODEL_CHAIN,
        classify_gemini_error,
        discover_live_gemini_models,
    )

    m_count = 0
    m_sample: list[str] = []
    try:
        mr = client.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            params={"key": api_key},
        )
        if mr.status_code in (401, 403):
            try:
                det = str((mr.json().get("error") or {}).get("message") or "")
            except Exception:
                det = mr.text
            _, short = classify_gemini_error(mr.status_code, det)
            record_key_telemetry("gemini", slot, api_key, ok=False, status_code=mr.status_code, error=short, source="probe")
            return False, short
        if mr.status_code == 200:
            raw = mr.json().get("models") or []
            mids = [
                str(m.get("name", "")).replace("models/", "")
                for m in raw
                if "generateContent" in (m.get("supportedGenerationMethods") or [])
                and "gemini" in str(m.get("name", "")).lower()
            ]
            m_count = len(mids)
            m_sample = [m for m in mids if "flash" in m.lower()][:10] or mids[:10]
    except Exception as exc:
        record_key_telemetry("gemini", slot, api_key, ok=False, error=type(exc).__name__, source="probe")
        return False, type(exc).__name__

    discovered = discover_live_gemini_models(api_key, force=True)
    chain: list[str] = []
    for m in (*DEFAULT_GEMINI_MODEL_CHAIN[:3], *discovered, *DEFAULT_GEMINI_MODEL_CHAIN[3:]):
        if m and m not in chain and "pro" not in m.lower():
            chain.append(m)

    last_code = None
    last_short = "No model responded"
    for cand_model in chain[:5]:
        try:
            r = client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{cand_model}:generateContent",
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json={"contents": [{"parts": [{"text": "ok"}]}], "generationConfig": {"maxOutputTokens": 4}},
            )
            last_code = r.status_code
            if r.status_code == 200:
                record_key_telemetry(
                    "gemini", slot, api_key,
                    model=cand_model, ok=True, status_code=200,
                    models_count=m_count or len(chain),
                    models_sample=m_sample or chain[:6],
                    source="probe",
                )
                try:
                    from app.services.provider_rotation import record_success
                    record_success("gemini", api_key)
                except Exception:
                    pass
                return True, cand_model

            try:
                det = str((r.json().get("error") or {}).get("message") or f"HTTP {r.status_code}")
            except Exception:
                det = r.text[:160]
            tag, short = classify_gemini_error(r.status_code, det)
            last_short = short
            if tag in ("no_free_tier", "auth"):
                break
        except Exception as exc:
            last_short = type(exc).__name__

    record_key_telemetry(
        "gemini", slot, api_key,
        model=chain[0] if chain else "gemini-3.8-flash",
        ok=False, status_code=last_code, error=last_short,
        models_count=m_count, models_sample=m_sample, source="probe",
    )
    return False, last_short


def probe_all_keys_sync() -> dict[str, Any]:
    """Fast parallel live probe across Groq (BOTH 120b & 20b), Gemini (3.8/3.5 Flash), and Cloudflare."""
    stats: dict[str, Any] = {
        "groq_ok": 0, "groq_fail": 0,
        "gemini_ok": 0, "gemini_fail": 0,
        "cf_ok": None,
    }

    groq_entries = list_groq_keys()
    if groq_entries:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(5, len(groq_entries))) as ex:
            futs = [
                ex.submit(_probe_single_groq_key, slot, key, fetch_models=(idx == 0))
                for idx, (slot, key) in enumerate(groq_entries)
            ]
            for fut in concurrent.futures.as_completed(futs):
                try:
                    if fut.result():
                        stats["groq_ok"] += 1
                    else:
                        stats["groq_fail"] += 1
                except Exception:
                    stats["groq_fail"] += 1

    with httpx.Client(timeout=12.0) as client:
        for slot, api_key, _ in list_gemini_keys():
            ok, _ = _probe_single_gemini_key(client, slot, api_key)
            if ok:
                stats["gemini_ok"] += 1
            else:
                stats["gemini_fail"] += 1

        cf_acc = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
        cf_tok = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
        cf_model = os.getenv("ELISHA_CLOUDFLARE_MODEL", "@cf/meta/llama-3.1-8b-instruct-fast").strip()
        if cf_acc and cf_tok:
            try:
                r = client.post(
                    f"https://api.cloudflare.com/client/v4/accounts/{cf_acc}/ai/run/{cf_model}",
                    headers={"Authorization": f"Bearer {cf_tok}", "Content-Type": "application/json"},
                    json={"messages": [{"role": "user", "content": "ok"}], "max_tokens": 4},
                )
                ok = r.status_code == 200
                stats["cf_ok"] = ok
                record_key_telemetry(
                    "cloudflare", 1, cf_tok,
                    model=cf_model, ok=ok, status_code=r.status_code,
                    error="" if ok else f"HTTP {r.status_code}",
                    source="probe",
                )
            except Exception as exc:
                stats["cf_ok"] = False
                record_key_telemetry("cloudflare", 1, cf_tok, model=cf_model, ok=False, error=type(exc).__name__, source="probe")

    return stats


# ==============================================================================
# SNAPSHOT BUILDER & DUAL-MODEL 4,00,000 TPD RENDERERS
# ==============================================================================
_DEFAULT_AVG_TOK_PER_CALL: dict[str, int] = {
    GROQ_MODEL_120B: 950,
    GROQ_MODEL_20B: 1050,
}


def _build_model_quota_view(
    model_name: str,
    tstate: dict[str, Any],
    rot_providers: dict[str, Any],
    fp: str,
    now: float,
    today_utc: str,
) -> dict[str, Any]:
    mq = tstate.get("models_quota", {})
    mrec = mq.get(model_name, {}) if isinstance(mq, dict) else {}
    same_utc = mrec.get("day_utc") == today_utc

    tpd_limit = int(mrec.get("tpd_limit") or GROQ_MODEL_TPD_DEFAULTS.get(model_name, 200_000))
    tpd_measured = int(mrec.get("tpd_used", 0) or 0) if same_utc else 0
    measured_calls = int(mrec.get("calls_today", 0) or 0) if same_utc else 0

    rpd_limit = mrec.get("rpd_limit")
    rpd_rem = mrec.get("rpd_remaining") if (same_utc or mrec.get("day_utc") is None) else None
    if rpd_limit is None and tstate.get("rpd_model") == model_name:
        rpd_limit = tstate.get("rpd_limit")
        rpd_rem = tstate.get("rpd_remaining")

    rpd_limit_int = int(rpd_limit) if rpd_limit is not None else GROQ_MODEL_RPD_DEFAULTS.get(model_name, 1_000)
    rpd_rem_int = int(rpd_rem) if rpd_rem is not None else None
    rpd_used_real = max(0, rpd_limit_int - rpd_rem_int) if rpd_rem_int is not None else 0

    # Honest TPD calibration: if Groq server RPD shows requests already used earlier today
    # (before tracker started or from another org key), estimate untracked token consumption
    # so we NEVER show a fake 100% / 400K when hundreds of requests were already used!
    untracked_calls = max(0, rpd_used_real - measured_calls - 2)  # allow 2 probe pings
    tpd_estimated = False
    if untracked_calls > 0 and tpd_measured < tpd_limit:
        if measured_calls >= 3 and tpd_measured > 0:
            avg_tok = max(300, min(3500, int(tpd_measured / measured_calls)))
        else:
            avg_tok = _DEFAULT_AVG_TOK_PER_CALL.get(model_name, 950)
        tpd_used = min(tpd_limit, tpd_measured + untracked_calls * avg_tok)
        tpd_estimated = True
    else:
        tpd_used = min(tpd_limit, tpd_measured)

    tpd_rem = max(0, tpd_limit - tpd_used)

    tpm_limit = mrec.get("tpm_limit")
    tpm_rem = mrec.get("tpm_remaining")
    rpd_rst = float(mrec.get("rpd_reset_at", 0) or 0)

    # Check per-model cooldown bucket `groq:<model>`
    m_rot = rot_providers.get(f"groq:{model_name}", {}).get("keys", {}).get(fp, {})
    m_cd = float(m_rot.get("cooldown_until", 0) or 0)
    is_cooling = m_cd > now or (rpd_rem_int is not None and rpd_rem_int == 0 and rpd_rst > now) or (tpd_measured >= tpd_limit)

    return {
        "model": model_name,
        "tpd_limit": tpd_limit,
        "tpd_used": tpd_used,
        "tpd_measured": tpd_measured,
        "tpd_estimated": tpd_estimated,
        "tpd_remaining": tpd_rem,
        "rpd_limit": rpd_limit_int,
        "rpd_remaining": rpd_rem_int,
        "rpd_used_real": rpd_used_real,
        "rpd_probed": rpd_rem_int is not None,
        "tpm_limit": int(tpm_limit) if tpm_limit is not None else None,
        "tpm_remaining": int(tpm_rem) if tpm_rem is not None else None,
        "rpd_reset_at": rpd_rst,
        "cooldown_until": m_cd if m_cd > now else 0.0,
        "cooling": is_cooling,
        "calls_today": measured_calls,
    }


def collect_status_snapshot() -> dict[str, Any]:
    load_dotenv()
    now = time.time()
    today_ist = _ist_day()
    today_utc = _utc_day()
    rot = _read_json(ROTATION_FILE, {"providers": {}})
    tel = _read_json(TELEMETRY_FILE, {"providers": {}})
    usage = _read_json(USAGE_FILE, {"providers": {}})
    daily_key = _read_json(DAILY_KEY_FILE, {})

    raw_order = os.getenv("ELISHA_AI_PROVIDER_ORDER", "groq,gemini,cloudflare")
    prov_order = [p.strip().lower() for p in raw_order.split(",") if p.strip()] or ["groq", "gemini", "cloudflare"]

    try:
        from app.services.groq_ai import PRIMARY_MODEL as groq_chat_model
    except Exception:
        groq_chat_model = GROQ_MODEL_120B
    try:
        from app.services.ai_question_optimizer_v2 import GEN_MODEL_CHAIN
        qgen_model = str(GEN_MODEL_CHAIN[0]) if GEN_MODEL_CHAIN else GROQ_MODEL_20B
    except Exception:
        qgen_model = GROQ_MODEL_20B
    try:
        from app.services.doubt_solver_v2_engine import TEXT_MODEL_CHAIN, VISION_MODEL_CHAIN
        doubt_text_model = str(TEXT_MODEL_CHAIN[0])
        doubt_vis_model = str(VISION_MODEL_CHAIN[0])
    except Exception:
        doubt_text_model = GROQ_MODEL_120B
        doubt_vis_model = "qwen/qwen3.8-27b"
    try:
        from app.services.gemini_ai import get_active_gemini_model, get_gemini_model_chain
        gemini_model = get_active_gemini_model()
        gemini_chain = get_gemini_model_chain()
    except Exception:
        gemini_model = "gemini-3.8-flash"
        gemini_chain = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.5-flash"]
    cf_model = os.getenv("ELISHA_CLOUDFLARE_MODEL", "@cf/meta/llama-3.1-8b-instruct-fast").strip()

    def _merge_usage(prov_name: str, prov_tel: dict[str, Any]) -> dict[str, int]:
        u = usage.get("providers", {}).get(prov_name, {})
        u_req, u_ok, u_fail = int(u.get("requests", 0) or 0), int(u.get("success", 0) or 0), int(u.get("failures", 0) or 0)
        if prov_tel.get("day_ist") == today_ist:
            t_req = int(prov_tel.get("calls_today", 0) or 0)
            t_ok = int(prov_tel.get("ok_today", 0) or 0)
            t_fail = int(prov_tel.get("fail_today", 0) or 0)
        else:
            t_req = t_ok = t_fail = 0
        k_req = sum(int(r.get("calls_today", 0) or 0) for r in prov_tel.get("keys", {}).values() if r.get("day_ist") == today_ist)
        k_ok = sum(int(r.get("ok_today", 0) or 0) for r in prov_tel.get("keys", {}).values() if r.get("day_ist") == today_ist)
        k_fail = sum(int(r.get("fail_today", 0) or 0) for r in prov_tel.get("keys", {}).values() if r.get("day_ist") == today_ist)
        return {
            "requests": max(u_req, t_req, k_req),
            "success": max(u_ok, t_ok, k_ok),
            "failures": max(u_fail, t_fail, k_fail),
        }

    rot_providers = rot.get("providers", {})
    groq_rot = rot_providers.get("groq", {})
    groq_rot_keys = groq_rot.get("keys", {})
    groq_tel = tel.get("providers", {}).get("groq", {})
    groq_tel_keys = groq_tel.get("keys", {})
    groq_entries = list_groq_keys()
    cursor = int(groq_rot.get("cursor", 0)) if groq_entries else 0
    next_rr_slot = groq_entries[cursor % len(groq_entries)][0] if groq_entries else None
    active_groq_slot = groq_tel.get("active_slot") or next_rr_slot

    utc_rst_ts, utc_rst_ist, utc_rst_cd = next_utc_midnight_ist()

    groq_cards = []
    for slot, key in groq_entries:
        fp = _fp(key)
        rstate = groq_rot_keys.get(fp, {})
        tstate = groq_tel_keys.get(fp, {})
        global_cd = float(rstate.get("cooldown_until", 0) or 0)
        reason = str(rstate.get("reason") or "")
        last_st = tstate.get("last_status")

        m120 = _build_model_quota_view(GROQ_MODEL_120B, tstate, rot_providers, fp, now, today_utc)
        m20 = _build_model_quota_view(GROQ_MODEL_20B, tstate, rot_providers, fp, now, today_utc)

        dual_tpd_limit = m120["tpd_limit"] + m20["tpd_limit"]
        dual_tpd_used = m120["tpd_used"] + m20["tpd_used"]
        dual_tpd_rem = max(0, dual_tpd_limit - dual_tpd_used)

        dual_rpd_limit = m120["rpd_limit"] + m20["rpd_limit"]
        dual_rpd_rem = (
            (m120["rpd_remaining"] if m120["rpd_remaining"] is not None else m120["rpd_limit"])
            + (m20["rpd_remaining"] if m20["rpd_remaining"] is not None else m20["rpd_limit"])
        )

        # Key is dead ONLY on auth/401; ready if EITHER 120b or 20b is available!
        if reason == "auth" or last_st == 401:
            state_tag = "dead"
        elif m120["cooling"] and m20["cooling"]:
            state_tag = "cooling"
        elif global_cd > now and reason == "auth":
            state_tag = "dead"
        else:
            state_tag = "ready"

        cd_candidates = [x for x in (m120["cooldown_until"], m20["cooldown_until"]) if x > now]
        restore_ts = min(cd_candidates) if (state_tag == "cooling" and cd_candidates) else 0.0
        full_restore_ts = max(
            utc_rst_ts,
            m120["rpd_reset_at"] if m120["rpd_reset_at"] > now else 0.0,
            m20["rpd_reset_at"] if m20["rpd_reset_at"] > now else 0.0,
        )
        calls_today = int(tstate.get("calls_today", 0) or 0) if tstate.get("day_ist") == today_ist else 0

        groq_cards.append({
            "slot": slot,
            "masked": mask_key(key),
            "state": state_tag,
            "is_active": slot == active_groq_slot,
            "is_next": slot == next_rr_slot,
            "reason": reason,
            "last_error": str(tstate.get("last_error") or rstate.get("error") or ""),
            "m120": m120,
            "m20": m20,
            "dual_tpd_limit": dual_tpd_limit,
            "dual_tpd_used": dual_tpd_used,
            "dual_tpd_measured": m120["tpd_measured"] + m20["tpd_measured"],
            "dual_tpd_estimated": bool(m120["tpd_estimated"] or m20["tpd_estimated"]),
            "dual_tpd_remaining": dual_tpd_rem,
            "dual_rpd_limit": dual_rpd_limit,
            "dual_rpd_remaining": dual_rpd_rem,
            "rpd_limit": tstate.get("rpd_limit"),
            "rpd_remaining": tstate.get("rpd_remaining"),
            "rpd_used": (
                (int(tstate["rpd_limit"]) - int(tstate["rpd_remaining"]))
                if (tstate.get("rpd_limit") is not None and tstate.get("rpd_remaining") is not None)
                else None
            ),
            "rpd_model": str(tstate.get("rpd_model") or tstate.get("last_model") or ""),
            "tpm_limit": tstate.get("tpm_limit"),
            "tpm_remaining": tstate.get("tpm_remaining"),
            "calls_today": calls_today,
            "restore_ts": restore_ts,
            "full_restore_ts": full_restore_ts,
            "last_model": str(tstate.get("last_model") or ""),
            "org_id": str(tstate.get("org_id") or ""),
            "probed_at": float(tstate.get("probed_at", 0) or 0),
        })

    # Gemini cards
    gem_rot = rot_providers.get("gemini", {})
    gem_rot_keys = gem_rot.get("keys", {})
    gem_tel = tel.get("providers", {}).get("gemini", {})
    gem_tel_keys = gem_tel.get("keys", {})
    gem_entries = list_gemini_keys()
    gem_active_slot = gem_tel.get("active_slot") or (gem_entries[0][0] if gem_entries else None)
    gem_full_ts, gem_full_ist, gem_full_cd = next_gemini_daily_reset_ist()

    _pt_day_now = _gemini_pt_day()
    gem_cards = []
    for slot, key, rid in gem_entries:
        fp = _fp(key)
        rstate = gem_rot_keys.get(fp, {})
        tstate = gem_tel_keys.get(fp, {})
        cd_until = float(rstate.get("cooldown_until", 0) or 0)
        is_cooling = cd_until > now
        reason = str(rstate.get("reason") or "")
        last_st = tstate.get("last_status")
        last_ok = tstate.get("last_ok")
        last_seen = float(tstate.get("last_seen", 0) or 0)
        recent_429 = (last_st == 429) and (cd_until <= 0) and ((now - last_seen) < 90.0)

        is_transient_5xx = (last_st is not None and int(last_st) >= 500) or reason in ("server", "network")
        if reason == "auth" or last_st in (401, 403):
            state_tag = "dead"
        elif is_cooling:
            state_tag = "cooling"
        elif recent_429:
            state_tag = "cooling"
        else:
            # Once cooldown expires, never stay stuck on stale last_status == 429!
            state_tag = "ready"

        if tstate.get("day_pt") == _pt_day_now:
            calls_today = int(tstate.get("calls_pt", 0) or 0)
            ok_today_k = int(tstate.get("ok_pt", 0) or 0)
            tok_today = int(tstate.get("tokens_pt", 0) or 0)
            gm_models_k = dict(tstate.get("gemini_models") or {})
        else:
            calls_today = int(tstate.get("calls_today", 0) or 0) if tstate.get("day_ist") == today_ist else 0
            ok_today_k = int(tstate.get("ok_today", 0) or 0) if tstate.get("day_ist") == today_ist else 0
            tok_today = int(tstate.get("tokens_today", 0) or 0) if tstate.get("day_utc") == today_utc else 0
            gm_models_k = {}

        if tok_today == 0 and ok_today_k > 0:
            tok_today = ok_today_k * 800

        # Rolling 60s live TPM & RPM
        _win_k = [
            x for x in (tstate.get("tpm_window") or [])
            if isinstance(x, list) and len(x) >= 2 and (now - float(x[0])) <= 60.0
        ]
        tpm_live = sum(int(x[1] or 0) for x in _win_k)
        rpm_live = len(_win_k)

        gem_tpd_lim = GEMINI_DEFAULT_TPD_PER_KEY
        gem_tpd_rem = max(0, gem_tpd_lim - tok_today)
        gem_rpd_lim = GEMINI_DEFAULT_RPD_PER_KEY
        gem_rpd_rem = max(0, gem_rpd_lim - calls_today)

        _raw_err = str(tstate.get("last_error") or rstate.get("error") or "")
        _err_low = _raw_err.lower()
        if reason == "daily_quota" or any(k in _err_low for k in ("daily", "perday", "per day", "rpd")):
            cool_kind = "RPD"
        else:
            cool_kind = "TPM"

        gem_cards.append({
            "slot": slot,
            "rid": rid,
            "masked": mask_key(key),
            "state": state_tag,
            "is_active": slot == gem_active_slot,
            "reason": reason,
            "cool_kind": cool_kind,
            "last_error": "" if state_tag == "ready" else _raw_err,
            "last_model": str(tstate.get("last_model") or gemini_model),
            "calls_today": calls_today,
            "ok_today": ok_today_k,
            "tpd_limit": gem_tpd_lim,
            "tpd_used": tok_today,
            "tpd_remaining": gem_tpd_rem,
            "tpm_limit": GEMINI_DEFAULT_TPM_PER_KEY,
            "tpm_live": tpm_live,
            "rpm_live": rpm_live,
            "rpd_limit": gem_rpd_lim,
            "rpd_used": calls_today,
            "rpd_remaining": gem_rpd_rem,
            "models_today": gm_models_k,
            "restore_ts": cd_until if is_cooling else 0.0,
            "full_restore_ts": gem_full_ts,
            "probed_at": float(tstate.get("probed_at", 0) or 0),
        })

    # Cloudflare status
    cf_acc = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    cf_tok = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    cf_configured = bool(cf_acc and cf_tok)
    cf_tel = tel.get("providers", {}).get("cloudflare", {})
    cf_tel_keys = cf_tel.get("keys", {})
    cf_rec = cf_tel_keys.get(_fp(cf_tok), {}) if cf_tok else {}

    try:
        from app.services.ai_provider_router import get_provider_mode_info
        route_info = get_provider_mode_info()
    except Exception:
        route_info = {
            "mode": "auto",
            "display_chain": "⚡ Auto Smart (Groq → Gemini → CF)",
            "effective_order": ["groq", "gemini", "cloudflare"],
            "auto_failover_active": False,
        }

    return {
        "now": now,
        "now_ist": datetime.now(IST).strftime("%I:%M:%S %p IST"),
        "provider_order": route_info.get("effective_order") or prov_order,
        "route_info": route_info,
        "daily_scheduler_slot": daily_key.get("slot"),
        "usage": {
            "groq": _merge_usage("groq", groq_tel),
            "gemini": _merge_usage("gemini", gem_tel),
            "cloudflare": _merge_usage("cloudflare", cf_tel),
        },
        "models": {
            "groq_chat": groq_chat_model,
            "qgen": qgen_model,
            "doubt_text": doubt_text_model,
            "doubt_vision": doubt_vis_model,
            "gemini": str(gem_tel.get("active_model") or gemini_model),
            "gemini_chain": gemini_chain[:4],
            "cloudflare": cf_model,
            "groq_live_count": int(groq_tel.get("models_count", 0) or 0),
            "groq_sample": list(groq_tel.get("models_sample") or []),
            "gemini_live_count": int(gem_tel.get("models_count", 0) or 0),
            "gemini_sample": list(gem_tel.get("models_sample") or []),
        },
        "groq": {
            "cards": groq_cards,
            "active_slot": active_groq_slot,
            "active_model": str(groq_tel.get("active_model") or groq_chat_model),
            "next_slot": next_rr_slot,
            "utc_reset_ist": utc_rst_ist,
            "utc_reset_cd": utc_rst_cd,
        },
        "gemini": {
            "cards": gem_cards,
            "active_slot": gem_active_slot,
            "active_model": str(gem_tel.get("active_model") or gemini_model),
            "daily_reset_ist": gem_full_ist,
            "daily_reset_cd": gem_full_cd,
        },
        "cloudflare": {
            "configured": cf_configured,
            "masked": mask_key(cf_tok) if cf_configured else "Not set",
            "last_ok": cf_rec.get("last_ok"),
            "last_error": str(cf_rec.get("last_error") or ""),
            "model": cf_model,
            "daily_reset_ist": utc_rst_ist,
            "daily_reset_cd": utc_rst_cd,
        },
    }


def render_overview_html(snap: dict[str, Any]) -> str:
    now = snap["now"]
    g_cards = snap["groq"]["cards"]
    gem_cards = snap["gemini"]["cards"]
    cf = snap["cloudflare"]
    usage = snap["usage"]
    models = snap["models"]

    g_total = len(g_cards)
    g_ready = sum(1 for c in g_cards if c["state"] == "ready")
    g_cool = sum(1 for c in g_cards if c["state"] == "cooling")
    g_dead = sum(1 for c in g_cards if c["state"] == "dead")

    # Aggregate Dual-Model 4,00,000 TPD per key (2L on 120b + 2L on 20b)
    tot_tpd_lim = sum(c["dual_tpd_limit"] for c in g_cards)
    tot_tpd_rem = sum(c["dual_tpd_remaining"] for c in g_cards)
    tot_tpd_used = sum(c["dual_tpd_used"] for c in g_cards)
    tpd_bar, tpd_pct = make_bar(tot_tpd_rem, max(1, tot_tpd_lim), 12)

    t120_lim = sum(c["m120"]["tpd_limit"] for c in g_cards)
    t120_rem = sum(c["m120"]["tpd_remaining"] for c in g_cards)
    r120_lim = sum(c["m120"]["rpd_limit"] for c in g_cards)
    r120_rem = sum(
        (c["m120"]["rpd_remaining"] if c["m120"]["rpd_remaining"] is not None else c["m120"]["rpd_limit"])
        for c in g_cards
    )

    t20_lim = sum(c["m20"]["tpd_limit"] for c in g_cards)
    t20_rem = sum(c["m20"]["tpd_remaining"] for c in g_cards)
    r20_lim = sum(c["m20"]["rpd_limit"] for c in g_cards)
    r20_rem = sum(
        (c["m20"]["rpd_remaining"] if c["m20"]["rpd_remaining"] is not None else c["m20"]["rpd_limit"])
        for c in g_cards
    )

    cooling_ts = [c["restore_ts"] for c in g_cards if c["restore_ts"] > now]
    g_next_rst = f"{fmt_countdown(min(cooling_ts) - now)} ({fmt_ist(min(cooling_ts))})" if cooling_ts else "All ready now ✅"
    g_full_rst = f"{snap['groq']['utc_reset_cd']} ({snap['groq']['utc_reset_ist']})"

    gem_total = len(gem_cards)
    gem_ready = sum(1 for c in gem_cards if c["state"] == "ready")
    gem_cool = sum(1 for c in gem_cards if c["state"] == "cooling")
    gem_dead = sum(1 for c in gem_cards if c["state"] == "dead")
    gem_bar, gem_pct = make_bar(gem_ready, max(1, gem_total), 10)
    gem_cool_ts = [c["restore_ts"] for c in gem_cards if c["restore_ts"] > now]

    if gem_total == 0:
        gem_status_str = "No keys (Tap ➕ Add Key)"
    elif gem_ready > 0:
        gem_status_str = f"Ready ✅ ({gem_ready}/{gem_total} live)"
    elif gem_cool_ts:
        gem_status_str = f"Wait {fmt_countdown(min(gem_cool_ts) - now)} ({fmt_ist(min(gem_cool_ts))})"
    elif gem_cool > 0:
        gem_status_str = "Quota/Cooling — Tap 🧪 Probe"
    else:
        gem_status_str = "Auth/Billing Error (Tap 📊 Details)"

    gu = usage.get("groq", {})
    gmu = usage.get("gemini", {})
    cfu = usage.get("cloudflare", {})

    cf_ready_int = 1 if (cf["configured"] and cf["last_ok"] is not False) else 0
    total_keys_all = g_total + gem_total + (1 if cf["configured"] else 0)
    total_ready_all = g_ready + gem_ready + cf_ready_int
    tot_bar, tot_pct = make_bar(total_ready_all, max(1, total_keys_all), 12)

    any_est = any(c.get("dual_tpd_estimated") for c in g_cards)
    tilde = "~" if any_est else ""
    tot_measured = sum(c.get("dual_tpd_measured", 0) for c in g_cards)

    # ELISHA_CF_JSON_DASHBOARD_FIX_V1
    _ri = snap.get("route_info") or {}
    _eff_order = [str(x).lower() for x in (_ri.get("effective_order") or ["groq", "gemini", "cloudflare"])]
    _prim_prov = _eff_order[0] if _eff_order else "groq"
    _gem_info = snap.get("gemini") or {}
    _cf_info = snap.get("cloudflare") or {}
    if _prim_prov == "cloudflare" and (_cf_info.get("ready") or _cf_info.get("configured", True)):
        _cf_mod = str(_cf_info.get("active_model") or _cf_info.get("model") or "@cf/meta/llama-3.3-70b-instruct-fp8-fast")
        _active_now_line = f"⚡ <b>Active Now:</b> Cloudflare <b>#1</b> • <code>{html.escape(_cf_mod)}</code>"
        _qgen_slot_line = "📅 <b>24×7 Q-Gen Route:</b> <b>Cloudflare</b> → <code>Gemini → Groq</code>"
    elif _prim_prov == "gemini":
        _g_slot = _gem_info.get("active_slot") or "Auto"
        _g_mod = str(_gem_info.get("model") or _gem_info.get("active_model") or "gemini-3.5-flash-lite")
        _active_now_line = f"⚡ <b>Active Now:</b> Gemini <b>G#{_g_slot}</b> • <code>{html.escape(_g_mod)}</code>"
        _qgen_slot_line = f"📅 <b>24×7 Q-Gen Route:</b> <b>Gemini (G#{_g_slot})</b> • <code>{html.escape(_g_mod)}</code>"
    else:
        _active_now_line = f"⚡ <b>Active Now:</b> Groq <b>#{snap['groq']['active_slot'] or '—'}</b> • <code>{html.escape(snap['groq']['active_model'])}</code>"
        _qgen_slot_line = f"📅 <b>24×7 Q-Gen Slot:</b> <b>#{snap['daily_scheduler_slot'] or 'Auto'}</b> • <code>20b → 120b</code>"

    lines = [
        "🔐 <b>ELISHA • LIVE AI KEY MISSION CONTROL</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"🌐 <b>Total Pool:</b> <code>[{tot_bar}]</code> <b>{total_ready_all}/{total_keys_all} Ready ({tot_pct}%)</b>",
        f"🔀 <b>Route Mode:</b> <b>{html.escape(str(_ri.get('display_chain') or '⚡ Auto Smart (Groq → Gemini → CF)'))}</b>",
        _active_now_line,
        _qgen_slot_line,
        "",
        f"🟠 <b>GROQ DUAL POOL ({g_total} Keys • 4L TPD/Key)</b> — 🟢 {g_ready} • ⏳ {g_cool} • 🔴 {g_dead}",
        f"🔥 <b>TPD:</b> <code>[{tpd_bar}]</code> <b>{tilde}{tpd_pct}%</b> ({tilde}{fmt_tokens_indian(tot_tpd_rem)}/{fmt_tokens_indian(tot_tpd_lim)} • Live: {fmt_tokens_compact(tot_measured)})",
        f"   ├─ <b>120b</b> (Doubts/Chat): <b>{fmt_tokens_indian(t120_rem)}/{fmt_tokens_indian(t120_lim)} TPD</b> • {r120_rem:,}/{r120_lim:,} RPD",
        f"   └─ <b>20b</b>  (Q-Gen/Bulk):  <b>{fmt_tokens_indian(t20_rem)}/{fmt_tokens_indian(t20_lim)} TPD</b> • {r20_rem:,}/{r20_lim:,} RPD",
        f"📈 Today Live Calls: <b>{gu.get('requests', 0)}</b> (✅ {gu.get('success', 0)} • ❌ {gu.get('failures', 0)})",
        f"⏱ Next Restore: <b>{g_next_rst}</b> • 🔁 Reset: <b>{g_full_rst}</b>",
    ]

    for c in g_cards[:10]:
        icon = "🟢" if c["state"] == "ready" else ("⏳" if c["state"] == "cooling" else "🔴")
        ptr = "▶" if c["is_active"] else " "
        if c["state"] == "dead":
            kb, kp = "░░░░░░", 0
            detail = "Invalid/401"
        else:
            kb, kp = make_bar(c["dual_tpd_remaining"], c["dual_tpd_limit"], 6)
            kt = "~" if c.get("dual_tpd_estimated") else ""
            t_rem = fmt_tokens_compact(c["dual_tpd_remaining"])
            t_lim = fmt_tokens_compact(c["dual_tpd_limit"])
            if c["state"] == "cooling" and c["restore_ts"] > now:
                wait_s = fmt_countdown(c["restore_ts"] - now)
                detail = f"{kt}{t_rem}/{t_lim} • TPM {wait_s}"
            else:
                r1 = c["m120"]["rpd_remaining"]
                r2 = c["m20"]["rpd_remaining"]
                if r1 is not None or r2 is not None:
                    r1s = str(r1) if r1 is not None else "1k"
                    r2s = str(r2) if r2 is not None else "1k"
                    detail = f"{kt}{t_rem}/{t_lim} • {r1s}|{r2s} RPD"
                else:
                    detail = f"{kt}{t_rem}/{t_lim} TPD"
        lines.append(f"<code>{ptr}#{c['slot']:02d} [{kb}] {kp:3d}%</code> {icon} {html.escape(detail)}")
    if len(g_cards) > 10:
        lines.append(f"<i>… +{len(g_cards) - 10} more keys (tap 📊 Key Details)</i>")

    # Aggregate real Gemini RPD, Live 60s TPM/RPM, and Per-Model Breakdown
    gem_rpd_lim = sum(int(c.get("rpd_limit", GEMINI_DEFAULT_RPD_PER_KEY) or 0) for c in gem_cards)
    gem_rpd_used = sum(int(c.get("rpd_used", c.get("calls_today", 0)) or 0) for c in gem_cards)
    gem_rpd_rem = max(0, gem_rpd_lim - gem_rpd_used)
    gem_rpd_bar, gem_rpd_pct = make_bar(gem_rpd_rem, max(1, gem_rpd_lim), 10)
    gem_tpm_live = sum(int(c.get("tpm_live", 0) or 0) for c in gem_cards)
    gem_tpm_lim = sum(int(c.get("tpm_limit", GEMINI_DEFAULT_TPM_PER_KEY) or 0) for c in gem_cards)
    gem_rpm_live = sum(int(c.get("rpm_live", 0) or 0) for c in gem_cards)
    gem_tok_today = sum(int(c.get("tpd_used", 0) or 0) for c in gem_cards)

    # Merge per-model stats across all Gemini keys
    _gm_agg: dict[str, dict] = {}
    for c in gem_cards:
        for _mn, _mv in (c.get("models_today") or {}).items():
            _a = _gm_agg.setdefault(_mn, {"calls": 0, "ok": 0, "fail": 0, "tokens": 0, "last_429_at": 0.0, "last_ok_at": 0.0})
            _a["calls"] += int(_mv.get("calls", 0) or 0)
            _a["ok"] += int(_mv.get("ok", 0) or 0)
            _a["fail"] += int(_mv.get("fail", 0) or 0)
            _a["tokens"] += int(_mv.get("tokens", 0) or 0)
            _a["last_429_at"] = max(_a["last_429_at"], float(_mv.get("last_429_at", 0) or 0))
            _a["last_ok_at"] = max(_a["last_ok_at"], float(_mv.get("last_ok_at", 0) or 0))

    lines += [
        "",
        f"🔵 <b>GEMINI POOL ({gem_total} Keys • RPD + 250K TPM/Key)</b> — 🟢 {gem_ready} • ⏳ {gem_cool} • 🔴 {gem_dead}",
        f"📊 <b>RPD:</b> <code>[{gem_rpd_bar}]</code> <b>{gem_rpd_pct}%</b> ({gem_rpd_rem:,}/{gem_rpd_lim:,} left • Calls: <b>{max(gem_rpd_used, int(gmu.get('requests', 0) or 0))}</b>)",
        f"⚡ <b>Live TPM:</b> <b>{fmt_tokens_compact(gem_tpm_live)}</b>/{fmt_tokens_indian(gem_tpm_lim)} • <b>{gem_rpm_live} RPM</b> • Today: {fmt_tokens_compact(gem_tok_today)}",
    ]

    if _gm_agg:
        _top_gm = sorted(_gm_agg.items(), key=lambda kv: kv[1]["calls"], reverse=True)[:4]
        for _i, (_mn, _mv) in enumerate(_top_gm):
            _br = "└─" if _i == len(_top_gm) - 1 else "├─"
            _m_cool = (_mv["last_429_at"] > _mv["last_ok_at"]) and ((now - _mv["last_429_at"]) < 90.0)
            _m_ic = "⏳" if _m_cool else "🟢"
            _m_short = _short_gemini_model(_mn)
            lines.append(
                f"   {_br} {_m_ic} <code>{html.escape(_m_short)}</code>: <b>{_mv['calls']}</b> calls • {fmt_tokens_compact(_mv['tokens'])} tok"
            )
    else:
        lines.append(f"   └─ Model: <code>{html.escape(models['gemini'])}</code> (tracking live per-model RPD/TPM)")

    lines.append(f"🔁 Reset (PT Midnight): <b>{snap['gemini']['daily_reset_ist']}</b> ({snap['gemini']['daily_reset_cd']})")

    for c in gem_cards[:10]:
        icon = "🟢" if c["state"] == "ready" else ("⏳" if c["state"] == "cooling" else "🔴")
        ptr = "▶" if c["is_active"] else " "
        _r_rem = int(c.get("rpd_remaining", 0) or 0)
        _r_lim = int(c.get("rpd_limit", GEMINI_DEFAULT_RPD_PER_KEY) or GEMINI_DEFAULT_RPD_PER_KEY)
        _tpm_k = int(c.get("tpm_live", 0) or 0)
        if c["state"] == "dead":
            kb, kp = "░░░░░░", 0
            det = "Invalid/401"
        elif c["state"] == "cooling":
            kb, kp = make_bar(_r_rem, max(1, _r_lim), 6)
            _ck = c.get("cool_kind") or "TPM"
            if c.get("restore_ts", 0) > now:
                _ws = fmt_countdown(c["restore_ts"] - now)
                det = f"{_ck} {_ws} • {_r_rem}/{fmt_tokens_compact(_r_lim)} RPD"
            else:
                det = f"{_ck} 429 • {_r_rem}/{fmt_tokens_compact(_r_lim)} RPD"
        else:
            kb, kp = make_bar(_r_rem, max(1, _r_lim), 6)
            _tpm_s = f"{fmt_tokens_compact(_tpm_k)} TPM" if _tpm_k > 0 else "0 TPM"
            det = f"{_r_rem}/{fmt_tokens_compact(_r_lim)} RPD • {_tpm_s}"
        lines.append(f"<code>{ptr}G#{c['slot']:02d} [{kb}] {kp:3d}%</code> {icon} {html.escape(det)}")
    if len(gem_cards) > 10:
        lines.append(f"<i>… +{len(gem_cards) - 10} more Gemini keys</i>")

    cf_calls = int(cfu.get("requests", 0) or 0)
    cf_used_n = min(CF_DAILY_NEURONS_LIMIT, cf_calls * CF_NEURONS_PER_CALL_EST)
    cf_rem_n = max(0, CF_DAILY_NEURONS_LIMIT - cf_used_n)
    cf_bar, cf_pct = make_bar(cf_rem_n if cf["configured"] and cf["last_ok"] is not False else 0, CF_DAILY_NEURONS_LIMIT, 10)
    if cf["configured"]:
        cf_badge = "🟢 Ready" if cf["last_ok"] is not False else ("🔴 " + cf["last_error"][:22])
    else:
        cf_badge = "⚪ Not Set"

    lines += [
        "",
        f"☁️ <b>CLOUDFLARE AI (#3)</b> — {cf_badge} • <code>{html.escape(cf['masked'])}</code>",
        f"⚡ <b>Quota:</b> <code>[{cf_bar}]</code> <b>{cf_pct}%</b> ({fmt_tokens_compact(cf_rem_n)}/{fmt_tokens_compact(CF_DAILY_NEURONS_LIMIT)} Neurons • Calls: <b>{cf_calls}</b>)",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"<i>Updated: {snap['now_ist']} • RPD = exact server • {'~TPD = RPD-calibrated (100% exact after 05:30 AM reset)' if any_est else 'TPD = exact live tokens'}</i>",
    ]
    return "\n".join(lines)[:4050]


def render_keys_detail_html(snap: dict[str, Any], page: int = 0) -> tuple[str, int]:
    now = snap["now"]
    all_rows: list[str] = []

    for c in snap["groq"]["cards"]:
        icon = "🟢 READY" if c["state"] == "ready" else ("⏳ COOLING" if c["state"] == "cooling" else "🔴 INVALID")
        act = " ⚡ACTIVE" if c["is_active"] else ""
        b, pct = make_bar(c["dual_tpd_remaining"], c["dual_tpd_limit"], 10)
        m120, m20 = c["m120"], c["m20"]

        r120_s = f"{m120['rpd_remaining']}/{m120['rpd_limit']}" if m120["rpd_remaining"] is not None else f"—/{m120['rpd_limit']}"
        r20_s = f"{m20['rpd_remaining']}/{m20['rpd_limit']}" if m20["rpd_remaining"] is not None else f"—/{m20['rpd_limit']}"
        s120 = "⏳" if m120["cooling"] else "🟢"
        s20 = "⏳" if m20["cooling"] else "🟢"
        err_part = f"\n   ⚠️ <i>{html.escape(c['last_error'][:65])}</i>" if c["last_error"] else ""

        all_rows.append(
            f"🟠 <b>Groq #{c['slot']}</b> (<code>{html.escape(c['masked'])}</code>) • {icon}{act}\n"
            f"   🔥 <code>[{b}] {pct}%</code> TPD Left: <b>{c['dual_tpd_remaining']:,}</b> / {c['dual_tpd_limit']:,} (Used: {c['dual_tpd_used']:,})\n"
            f"   {s120} <b>120b:</b> {fmt_tokens_compact(m120['tpd_remaining'])}/{fmt_tokens_compact(m120['tpd_limit'])} TPD • {r120_s} RPD • {m120['calls_today']} calls\n"
            f"   {s20} <b>20b:</b>  {fmt_tokens_compact(m20['tpd_remaining'])}/{fmt_tokens_compact(m20['tpd_limit'])} TPD • {r20_s} RPD • {m20['calls_today']} calls\n"
            f"   🔁 Reset: <b>{fmt_ist(c['full_restore_ts'])}</b> ({fmt_countdown(c['full_restore_ts'] - now)}){err_part}"
        )

    for c in snap["gemini"]["cards"]:
        icon = "🟢 READY" if c["state"] == "ready" else ("⏳ COOLING" if c["state"] == "cooling" else "🔴 ERROR")
        act = " ⚡ACTIVE" if c["is_active"] else ""
        b, pct = make_bar(1 if c["state"] == "ready" else 0, 1, 10)
        rst_part = f"\n   ⏱ Cooldown ends: <b>{fmt_ist(c['restore_ts'])}</b> ({fmt_countdown(c['restore_ts'] - now)})" if c["restore_ts"] > now else ""
        err_part = f"\n   ⚠️ <i>{html.escape(c['last_error'][:65])}</i>" if c["last_error"] else ""
        all_rows.append(
            f"🔵 <b>Gemini #{c['slot']}</b> (<code>{html.escape(c['masked'])}</code>) • {icon}{act}\n"
            f"   <code>[{b}] {pct}%</code> • Model: <code>{html.escape(c['last_model'])}</code> • Calls: <b>{c['calls_today']}</b>\n"
            f"   🔁 Full Reset: <b>{fmt_ist(c['full_restore_ts'])}</b> ({fmt_countdown(c['full_restore_ts'] - now)}){rst_part}{err_part}"
        )

    if not all_rows:
        return "📊 <b>DETAILED KEY STATUS</b>\n\nNo API keys configured yet. Tap ➕ Add Key.", 1

    per_page = 5
    total_pages = max(1, (len(all_rows) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    chunk = all_rows[page * per_page : (page + 1) * per_page]

    header = (
        f"📊 <b>DETAILED DUAL-MODEL TPD &amp; RPD</b> (Page {page + 1}/{total_pages})\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
    )
    footer = f"\n━━━━━━━━━━━━━━━━━━━━━━━━\n<i>Updated: {snap['now_ist']} • 2L (120b) + 2L (20b) = 4L TPD/key</i>"
    return (header + "\n\n".join(chunk) + footer)[:4050], total_pages


def render_routing_html(snap: dict[str, Any]) -> str:
    m = snap["models"]
    g_sample = ", ".join(m["groq_sample"][:6]) if m["groq_sample"] else "Tap 🧪 Live Probe"
    gem_sample = ", ".join(m["gemini_sample"][:5]) if m["gemini_sample"] else "Tap 🧪 Live Probe"
    chain_str = " → ".join(m["gemini_chain"])

    return (
        "🧭 <b>SMART DUAL-MODEL 4,00,000 TPD ROUTING</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "<b>Per-Key Free Quota Strategy:</b>\n"
        "   • <code>openai/gpt-oss-120b</code>: <b>2,00,000 TPD</b> + 1,000 RPD\n"
        "   • <code>openai/gpt-oss-20b</code>:  <b>2,00,000 TPD</b> + 1,000 RPD\n"
        "   • <b>Total per Key:</b> <b>4,00,000 TPD</b> + 2,000 RPD (separate cooldowns!)\n\n"
        "<b>1) Group AI Chat &amp; NEET Doubts (Top Accuracy):</b>\n"
        f"   • 1st: 🟠 <code>openai/gpt-oss-120b</code> → Backup: <code>openai/gpt-oss-20b</code>\n"
        f"   • 2nd: 🔵 Gemini (<code>{html.escape(chain_str)}</code>)\n"
        f"   • 3rd: ☁️ Cloudflare (<code>{html.escape(m['cloudflare'])}</code>)\n\n"
        "<b>2) 24×7 Q-Gen, Bulk MCQs &amp; Fast Replies (2× Speed):</b>\n"
        f"   • 1st: 🟠 <code>openai/gpt-oss-20b</code> → Backup: <code>openai/gpt-oss-120b</code>\n"
        f"   • Preferred Slot: <b>#{snap['daily_scheduler_slot'] or 'Auto'}</b>\n\n"
        "<b>3) Doubt Solver Vision OCR:</b>\n"
        f"   • Vision: 🟠 <code>{html.escape(m['doubt_vision'])}</code>\n\n"
        "<b>4) Live Models Count:</b>\n"
        f"   • 🟠 Groq: <b>{m['groq_live_count'] or '—'}</b> (<i>{html.escape(g_sample)}</i>)\n"
        f"   • 🔵 Gemini: <b>{m['gemini_live_count'] or '—'}</b> (<i>{html.escape(gem_sample)}</i>)\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>Updated: {snap['now_ist']}</i>"
    )[:4050]
