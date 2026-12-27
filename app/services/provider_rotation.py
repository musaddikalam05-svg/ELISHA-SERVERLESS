"""Persistent, shared API-key rotation for Groq (dual-model buckets) and Gemini (v6).

Fixes in v6:
- Recognizes per-model Groq buckets (`groq:openai/gpt-oss-120b`, `groq:openai/gpt-oss-20b`).
- Eliminates DM cooldown alert floods:
  * Transient 20s network/server glitches and short TPM/RPM 429s rotate SILENTLY (zero DM spam).
  * Only real Auth failures (401/403 invalid key), genuine Daily Quota (TPD/RPD) exhaustion,
    Credit exhaustion, or Full-Pool outages trigger an owner DM — throttled per-key for 6 hours
    in a persistent `notify_history` table that `record_success()` NEVER wipes!
  * Stale queued alerts (>15 min old) or noisy categories are auto-purged before restart flush.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

_STATE_FILE = Path(__file__).resolve().parents[2] / "app" / "data" / "provider_rotation_state.json"
_LOCK = threading.RLock()
_STATE: dict = {"version": 2, "providers": {}, "notifications": [], "notify_history": {}}
_LOADED = False

QUOTA_COOLDOWN_SECONDS = 12 * 60 * 60
GROQ_DAILY_RECHECK_MAX_SECONDS = 15 * 60
GROQ_DAILY_DEFAULT_SECONDS = 10 * 60
CREDIT_COOLDOWN_SECONDS = 6 * 60 * 60
PROBE_MIN_INTERVAL_SECONDS = 15
DM_THROTTLE_SECONDS = 6 * 60 * 60
NOTIFICATION_MAX_AGE_SECONDS = 15 * 60

# Never spam Owner DM for transient network/server/TPM hiccups
_SILENT_CATEGORIES = frozenset({
    "temporary_rate_limit",
    "key_cooldown_network",
    "key_cooldown_server",
    "key_cooldown_rate_limit",
})


def _fingerprint(key: str) -> str:
    return hashlib.sha256(str(key).encode("utf-8")).hexdigest()


_GROQ_ORG_RE = re.compile(r"organization\s+[`'\"]?(org_[A-Za-z0-9]+)[`'\"]?", re.IGNORECASE)


def _base_provider(provider: str) -> str:
    return str(provider or "").lower().strip().split(":", 1)[0]


def _load() -> None:
    global _LOADED, _STATE
    with _LOCK:
        if _LOADED:
            return
        _LOADED = True
        try:
            data = json.loads(_STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("providers"), dict):
                data.setdefault("notifications", [])
                data.setdefault("notify_history", {})
                data["version"] = 2
                _STATE = data
        except FileNotFoundError:
            pass
        except Exception:
            try:
                damaged = _STATE_FILE.with_suffix(".corrupt")
                if _STATE_FILE.exists() and not damaged.exists():
                    _STATE_FILE.replace(damaged)
            except OSError:
                pass
            _STATE = {"version": 2, "providers": {}, "notifications": [], "notify_history": {}}


def _save_locked() -> None:
    _STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = _STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(_STATE, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, _STATE_FILE)


def _provider_state(provider: str) -> dict:
    providers = _STATE.setdefault("providers", {})
    return providers.setdefault(provider.lower(), {"cursor": 0, "keys": {}})


def _normalize(entries):
    out = []
    for item in entries or []:
        if isinstance(item, (tuple, list)) and len(item) >= 2:
            slot, key = item[0], item[1]
        else:
            slot, key = len(out) + 1, item
        try:
            slot = int(slot)
        except (TypeError, ValueError):
            slot = len(out) + 1
        key = str(key or "").strip()
        if key and all(existing[1] != key for existing in out):
            out.append((slot, key))
    return out


def ordered_keys(provider: str, entries, preferred_slot: int | None = None):
    """Return healthy keys in round-robin order with smart recovery probing."""
    _load()
    normalized = _normalize(entries)
    if not normalized:
        return []
    now = time.time()
    with _LOCK:
        ps = _provider_state(provider)
        key_states = ps.setdefault("keys", {})
        active = []
        cooling = []

        for slot, key in normalized:
            fp = _fingerprint(key)
            state = key_states.get(fp, {})
            until = float(state.get("cooldown_until", 0) or 0)
            if until <= now:
                active.append((slot, key))
            else:
                cooling.append((slot, key, state, until))

        if active:
            if preferred_slot is not None:
                active.sort(key=lambda pair: (pair[0] != preferred_slot, pair[0]))
            else:
                cursor = int(ps.get("cursor", 0)) % len(normalized)
                rotated = normalized[cursor:] + normalized[:cursor]
                active_hashes = {_fingerprint(k) for _, k in active}
                active = [pair for pair in rotated if _fingerprint(pair[1]) in active_hashes]
                ps["cursor"] = (cursor + 1) % len(normalized)
                try:
                    _save_locked()
                except OSError:
                    pass
            return active

        recoverable = [
            item for item in cooling
            if item[2].get("reason") not in ("auth", "credit")
        ]
        if not recoverable:
            return []

        reason_rank = {"server": 0, "network": 0, "rate_limit": 1, "daily_quota": 2}
        ready_to_probe = []
        recently_probed = []
        for item in recoverable:
            slot, key, state, until = item
            last_probe = float(state.get("last_probe_at", 0) or 0)
            rank = reason_rank.get(str(state.get("reason") or ""), 3)
            sort_key = (rank, until, last_probe, slot)
            if now - last_probe >= PROBE_MIN_INTERVAL_SECONDS:
                ready_to_probe.append((sort_key, (slot, key)))
            else:
                recently_probed.append((sort_key, (slot, key)))

        ready_to_probe.sort(key=lambda x: x[0])
        recently_probed.sort(key=lambda x: x[0])

        if ready_to_probe:
            candidates = [pair for _, pair in ready_to_probe]
        else:
            candidates = [pair for _, pair in recently_probed[:2]]

        if preferred_slot is not None:
            candidates.sort(key=lambda pair: (pair[0] != preferred_slot))
        return candidates


def _is_credit_exhausted(status: int | None, detail: str) -> bool:
    if status not in (402, 403, 429):
        return False
    t = str(detail or "").lower()
    credit_markers = (
        "insufficient balance", "insufficient credits", "credits exhausted",
        "credit exhausted", "billing required", "payment required",
        "free tier is not available",
    )
    return any(marker in t for marker in credit_markers)


def _daily_quota(provider: str, status: int | None, detail: str) -> bool:
    """Strictly distinguish genuine Daily (TPD/RPD) limits from short TPM/RPM limits."""
    t = str(detail or "").lower()
    if status not in (429, 403):
        return False
    # Never misclassify per-minute TPM/RPM limits as daily exhaustion
    if any(m in t for m in ("tokens per minute", "requests per minute", "(tpm)", "(rpm)", "otpm")):
        if not any(d in t for d in ("tokens per day", "requests per day", "(tpd)", "(rpd)")):
            return False
    daily_markers = (
        "daily limit", "per day", "perday", "requests per day",
        "tokens per day", "tokens_per_day", "(tpd)", "(rpd)",
    )
    if any(marker in t for marker in daily_markers):
        return True
    if _base_provider(provider) == "gemini" and "resource_exhausted" in t:
        return any(x in t for x in ("perday", "per day", "daily", "limit: 0"))
    return False


def _parse_duration_text(raw: str) -> float | None:
    s = str(raw or "").strip()
    if not s:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", s):
        return float(s)
    m = re.search(
        r"(?:(\d+(?:\.\d+)?)h)?\s*(?:(\d+(?:\.\d+)?)m(?!s))?\s*(?:(\d+(?:\.\d+)?)s)?\s*(?:(\d+(?:\.\d+)?)ms)?",
        s,
        re.I,
    )
    if m and any(m.groups()):
        total = (
            float(m.group(1) or 0) * 3600
            + float(m.group(2) or 0) * 60
            + float(m.group(3) or 0)
            + float(m.group(4) or 0) / 1000.0
        )
        if total > 0:
            return total
    return None


# ELISHA_GROQ_429_TOKEN_SAVER_V1
def _seconds_until_utc_midnight() -> float:
    import datetime as _dt
    now_utc = _dt.datetime.now(_dt.timezone.utc)
    nxt = (now_utc + _dt.timedelta(days=1)).replace(hour=0, minute=0, second=30, microsecond=0)
    return max(300.0, (nxt - now_utc).total_seconds())


def _retry_after(detail: str, headers=None, *, default: float = 45.0, is_daily: bool = False) -> float:
    m = re.search(
        r"try again in\s+([0-9hms.\s]+?)(?:\.|\s|$|,)",
        str(detail or ""),
        re.I,
    )
    if is_daily:
        if m:
            parsed = _parse_duration_text(m.group(1))
            if parsed is not None and parsed >= 120.0:
                return min(parsed + 15.0, 24 * 3600)
        if headers:
            lower_h = {str(k).lower(): str(v) for k, v in headers.items()}
            ra_v = lower_h.get("retry-after")
            if ra_v:
                parsed = _parse_duration_text(ra_v)
                if parsed is not None and parsed >= 120.0:
                    return min(parsed + 15.0, 24 * 3600)
        return min(max(_seconds_until_utc_midnight(), 1800.0), 24 * 3600)

    if headers:
        lower_h = {str(k).lower(): str(v) for k, v in headers.items()}
        for name in ("retry-after", "x-ratelimit-reset-tokens", "x-ratelimit-reset-requests"):
            value = lower_h.get(name)
            if value:
                parsed = _parse_duration_text(value)
                if parsed is not None:
                    return min(max(parsed + 2.0, 2.0), 24 * 3600)
    if m:
        parsed = _parse_duration_text(m.group(1))
        if parsed is not None:
            return min(max(parsed + 3.0, 2.0), 24 * 3600)
    return default


def record_soft_cooldown(provider: str, key: str, seconds: float, reason: str = "proactive_tpm") -> None:
    _load()
    secs = min(max(float(seconds or 15.0), 8.0), 60.0)
    now = time.time()
    until = now + secs
    fp = _fingerprint(key)
    with _LOCK:
        ps = _provider_state(provider)
        ks = ps.setdefault("keys", {})
        prev = ks.get(fp, {})
        if float(prev.get("cooldown_until", 0) or 0) < until:
            ks[fp] = {
                "slot": int(prev.get("slot") or 0),
                "cooldown_until": until,
                "reason": reason,
                "last_probe_at": now,
                "event_id": prev.get("event_id") or f"{fp[:16]}:{int(now)}",
                "org_id": prev.get("org_id") or "",
                "rl_hits": int(prev.get("rl_hits") or 0),
            }
        try:
            _save_locked()
        except Exception:
            pass


def advance_cursor(provider: str, entries, key: str) -> None:
    _load()
    normalized = _normalize(entries)
    if len(normalized) <= 1:
        return
    with _LOCK:
        ps = _provider_state(provider)
        try:
            idx = next(i for i, (_, k) in enumerate(normalized) if k == key)
            ps["cursor"] = (idx + 1) % len(normalized)
        except StopIteration:
            pass


def record_success(provider: str, key: str) -> None:
    """Clear cooldown immediately when a key succeeds — WITHOUT wiping DM throttle history."""
    _load()
    with _LOCK:
        ps = _provider_state(provider)
        ks = ps.setdefault("keys", {})
        fp = _fingerprint(key)
        if fp in ks:
            ks.pop(fp, None)
            try:
                _save_locked()
            except OSError:
                pass


def pending_notifications() -> list[dict]:
    """Return ONLY critical, fresh owner alerts; auto-drop noisy transient & stale alerts."""
    _load()
    now = time.time()
    with _LOCK:
        items = _STATE.setdefault("notifications", [])
        kept = []
        for item in items:
            if not isinstance(item, dict):
                continue
            cat = str(item.get("category") or "")
            if cat in _SILENT_CATEGORIES:
                continue
            created = float(item.get("created_at", 0) or 0)
            # Drop old/stale alerts so restarts NEVER dump historical alerts into DM
            if created <= 0 or (now - created) > NOTIFICATION_MAX_AGE_SECONDS:
                continue
            kept.append(item)

        if len(kept) != len(items):
            _STATE["notifications"] = kept
            try:
                _save_locked()
            except OSError:
                _STATE["notifications"] = items
                kept = items
        return [dict(item) for item in kept]


def acknowledge_notification(event_id: str) -> bool:
    if not event_id:
        return False
    _load()
    with _LOCK:
        items = _STATE.setdefault("notifications", [])
        kept = [
            item for item in items
            if not isinstance(item, dict) or item.get("event_id") != event_id
        ]
        if len(kept) == len(items):
            return False
        _STATE["notifications"] = kept
        try:
            _save_locked()
        except OSError:
            _STATE["notifications"] = items
            return False
        return True


def record_failure(
    provider: str,
    entries,
    slot: int,
    key: str,
    *,
    status: int | None,
    detail: str,
    headers=None,
) -> dict | None:
    """Persist cooldown with smart sliding recheck and ZERO spammy notifications."""
    _load()
    normalized = _normalize(entries)
    now = time.time()
    prov_base = _base_provider(provider)

    credit = _is_credit_exhausted(status, detail)
    daily = (not credit) and _daily_quota(provider, status, detail)

    if credit:
        seconds, reason = float(CREDIT_COOLDOWN_SECONDS), "credit"
    elif daily:
        if prov_base == "groq":
            hint = _retry_after(detail, headers, default=GROQ_DAILY_DEFAULT_SECONDS, is_daily=True)
            seconds = min(max(hint, 1800.0), 24 * 3600.0)
        else:
            seconds = float(QUOTA_COOLDOWN_SECONDS)
        reason = "daily_quota"
    elif status == 429:
        hint = _retry_after(detail, headers, default=30.0, is_daily=False)
        seconds = min(max(hint, 25.0), 180.0) if prov_base == "groq" else min(max(hint, 15.0), 300.0)
        reason = "rate_limit"
    elif status in (401, 403):
        seconds, reason = float(30 * 60), "auth"
    elif status is not None and status >= 500:
        seconds, reason = 20.0, "server"
    else:
        seconds, reason = 20.0, "network"

    fp = _fingerprint(key)
    event = None
    with _LOCK:
        ps = _provider_state(provider)
        ks = ps.setdefault("keys", {})
        previous = ks.get(fp, {})
        old_until = float(previous.get("cooldown_until", 0) or 0)
        was_cooling = old_until > now

        prev_hits = int(previous.get('rl_hits', 0) or 0) if (reason == 'rate_limit' and (now - float(previous.get('last_probe_at', 0) or 0)) < 180.0) else 0
        if reason == 'rate_limit' and prov_base == 'groq' and prev_hits > 0:
            seconds = min(max(seconds, 25.0 + 15.0 * prev_hits), 60.0)
        until = now + seconds
        org_m = _GROQ_ORG_RE.search(str(detail or ""))
        org_id = org_m.group(1) if org_m else str(previous.get("org_id") or "")
        if org_id:
            _STATE.setdefault("org_map", {})[fp] = org_id

        state = {
            "slot": int(slot),
            "cooldown_until": until,
            "reason": reason,
            "last_probe_at": now,
            "event_id": previous.get("event_id") or f"{fp[:16]}:{int(now)}",
            "org_id": org_id,
            "rl_hits": (prev_hits + 1) if reason == "rate_limit" else 0,
        }
        ks[fp] = state

        if org_id and prov_base == "groq" and reason == "rate_limit":
            org_map = _STATE.get("org_map") or {}
            for s_slot, s_key in normalized:
                s_fp = _fingerprint(s_key)
                if s_fp != fp and org_map.get(s_fp) == org_id:
                    s_prev = ks.get(s_fp, {})
                    if float(s_prev.get("cooldown_until", 0) or 0) < until:
                        ks[s_fp] = {
                            "slot": int(s_slot),
                            "cooldown_until": until,
                            "reason": "rate_limit",
                            "last_probe_at": now,
                            "event_id": s_prev.get("event_id") or f"{s_fp[:16]}:{int(now)}",
                            "org_id": org_id,
                        }

        if normalized:
            try:
                idx = next(i for i, (_, k) in enumerate(normalized) if k == key)
                ps["cursor"] = (idx + 1) % len(normalized)
            except StopIteration:
                pass

        category = (
            "daily_quota_exhausted" if (daily or credit)
            else "temporary_rate_limit" if reason == "rate_limit"
            else f"key_cooldown_{reason}"
        )

        # Persistent throttle history (survives record_success!)
        hist = _STATE.setdefault("notify_history", {})
        # Prune entries older than 48h
        if len(hist) > 200:
            cutoff = now - 48 * 3600
            for hk in [k for k, v in hist.items() if float(v or 0) < cutoff]:
                hist.pop(hk, None)

        hist_key = f"{provider.lower()}:{fp[:16]}:{category}"
        last_notified = float(hist.get(hist_key, 0) or 0)

        # ONLY notify Owner DM for real critical failures (auth / credit / real daily TPD-RPD exhaustion),
        # NEVER for 20s network/server blips or temporary TPM/RPM rate limits!
        is_critical = category not in _SILENT_CATEGORIES and reason in ("auth", "credit", "daily_quota")
        same_reason_cooling = was_cooling and (previous.get('reason') == reason)
        should_notify = is_critical and (not same_reason_cooling) and (now - last_notified >= DM_THROTTLE_SECONDS)

        if should_notify:
            state["event_id"] = f"{fp[:16]}:{int(now)}"
            hist[hist_key] = now

            next_slot = None
            if normalized:
                try:
                    idx = next(i for i, (_, k) in enumerate(normalized) if k == key)
                except StopIteration:
                    idx = -1
                for offset in range(1, len(normalized) + 1):
                    candidate_slot, candidate_key = normalized[(idx + offset) % len(normalized)]
                    cstate = ks.get(_fingerprint(candidate_key), {})
                    if float(cstate.get("cooldown_until", 0) or 0) <= now:
                        next_slot = candidate_slot
                        break

            event = {
                "provider": provider.upper(),
                "slot": int(slot),
                "next_slot": next_slot,
                "category": category,
                "reason": reason,
                "cooldown_seconds": int(seconds),
                "event_id": state["event_id"],
                "created_at": now,
            }
            safe_error = str(detail or event["category"]).replace(str(key), "[REDACTED]")
            safe_error = re.sub(r"gsk_[A-Za-z0-9_-]+", "gsk_[REDACTED]", safe_error)
            safe_error = re.sub(
                r"(?i)(api[_ -]?key|token|secret)\s*[:=]\s*\S+",
                r"\1=[REDACTED]",
                safe_error,
            )
            _STATE.setdefault("notifications", []).append({
                **event,
                "action": f"cooldown_{event['reason']}",
                "error": safe_error[:300],
                "status": status,
            })

        try:
            _save_locked()
        except OSError as exc:
            print(f"⚠️ Provider rotation state save failed: {type(exc).__name__}", flush=True)

    if event:
        try:
            from app.services.groq_telemetry import dispatch
            dispatch(
                provider=provider.upper(),
                slot=event["slot"],
                next_slot=event["next_slot"],
                category=event["category"],
                action=f"cooldown_{event['reason']}",
                error=detail or event["category"],
                status_code=status,
                cooldown_seconds=event["cooldown_seconds"],
                event_id=event["event_id"],
            )
        except Exception:
            pass
    return event


def key_status(provider: str, entries) -> list[dict]:
    _load()
    now = time.time()
    out = []
    with _LOCK:
        ks = _provider_state(provider).setdefault("keys", {})
        for slot, key in _normalize(entries):
            state = ks.get(_fingerprint(key), {})
            until = float(state.get("cooldown_until", 0) or 0)
            out.append({
                "slot": slot,
                "cooling_down": until > now,
                "seconds_remaining": max(0, int(until - now)),
                "reason": state.get("reason"),
            })
    return out
