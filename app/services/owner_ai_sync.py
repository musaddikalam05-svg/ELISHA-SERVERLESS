"""Unified Advanced Model, Moderation & Notification Sync Engine (v7) for ELISHA BOT.

Synchronizes BOTH phrase engines:
  1. app/handlers/owner_ai_commands.py (group=-97: Group Mute, Total Silence, Night/Class Mode, Sticker Silence, Chup/Mute/Ban)
  2. app/handlers/owner_nl_actions.py  (group=-99: Natural-language multi-action phrase engine)

With:
  - Advanced PRIMARY_MODEL (openai/gpt-oss-120b) + Live Bot Router (Groq <-> Gemini Flash <-> Cloudflare 70B)
  - Official Moderation DB + Runtime Caches + /Excepexamtopic Protection + Auto-Revert Timers
  - Official Custom Banners (Emergency Mute, Total Silence, Night/Class Mode PNG Banner)
  - Live Owner DM Moderation Sync Notifications (multi-owner aware)
"""
from __future__ import annotations

import asyncio
import html
import inspect
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

logger = logging.getLogger("elisha.owner_ai_sync")

IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
SYNC_CFG_PATH = ROOT_DIR / "data" / "owner_ai_sync.json"

ENGINE_MODES: list[tuple[str, str, str]] = [
    ("sync_router", "🔄 Sync Bot Router (Auto)", "Bot ke active router + Advanced 120B ke saath live sync"),
    ("advanced_120b", "🧠 Advanced 120B First", "Groq 120B → Gemini Flash → Cloudflare 70B → Groq 20B"),
    ("gemini_first", "🔵 Gemini Flash First", "Gemini Flash → Groq 120B → Cloudflare 70B"),
    ("cloudflare_first", "☁️ Cloudflare 70B First", "Cloudflare 70B → Gemini Flash → Groq 120B"),
    ("fast_20b", "⚡ Fast 20B First", "Groq 20B → Groq 120B → Gemini Flash → Cloudflare 70B"),
]

_VALID_MODES = {m[0] for m in ENGINE_MODES}
_CFG_CACHE: dict[str, Any] | None = None
_CFG_MTIME: float = -1.0

_TELEMETRY: dict[str, Any] = {
    "last_provider": "—",
    "last_model": "—",
    "last_latency_ms": 0,
    "calls_ok": 0,
    "calls_fail": 0,
    "last_error": "",
    "last_action": "—",
}


def _default_sync_cfg() -> dict[str, Any]:
    return {
        "engine_mode": "sync_router",
        "sync_nl_toggle": True,
        "mod_notif_sync": True,
    }


def get_sync_cfg() -> dict[str, Any]:
    global _CFG_CACHE, _CFG_MTIME
    try:
        mtime = SYNC_CFG_PATH.stat().st_mtime if SYNC_CFG_PATH.exists() else 0.0
    except Exception:
        mtime = 0.0

    if _CFG_CACHE is not None and mtime == _CFG_MTIME:
        return dict(_CFG_CACHE)

    cfg = _default_sync_cfg()
    if SYNC_CFG_PATH.exists():
        try:
            raw = json.loads(SYNC_CFG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
        except Exception:
            pass

    if cfg.get("engine_mode") not in _VALID_MODES:
        cfg["engine_mode"] = "sync_router"
    cfg["sync_nl_toggle"] = bool(cfg.get("sync_nl_toggle", True))
    cfg["mod_notif_sync"] = bool(cfg.get("mod_notif_sync", True))

    _CFG_CACHE = dict(cfg)
    _CFG_MTIME = mtime
    return cfg


def update_sync_cfg(**changes: Any) -> dict[str, Any]:
    global _CFG_CACHE, _CFG_MTIME
    cfg = get_sync_cfg()
    cfg.update(changes)
    if cfg.get("engine_mode") not in _VALID_MODES:
        cfg["engine_mode"] = "sync_router"
    SYNC_CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = SYNC_CFG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(SYNC_CFG_PATH)
    _CFG_CACHE = dict(cfg)
    try:
        _CFG_MTIME = SYNC_CFG_PATH.stat().st_mtime
    except Exception:
        _CFG_MTIME = 0.0
    return cfg


def get_engine_mode() -> str:
    return str(get_sync_cfg().get("engine_mode") or "sync_router")


def is_mod_notif_sync_enabled() -> bool:
    return bool(get_sync_cfg().get("mod_notif_sync", True))


def toggle_mod_notif_sync() -> bool:
    nxt = not is_mod_notif_sync_enabled()
    update_sync_cfg(mod_notif_sync=nxt)
    return nxt


def cycle_engine_mode() -> str:
    cur = get_engine_mode()
    keys = [m[0] for m in ENGINE_MODES]
    nxt = keys[(keys.index(cur) + 1) % len(keys)] if cur in keys else "sync_router"
    update_sync_cfg(engine_mode=nxt)
    return nxt


def get_engine_mode_meta(mode: str | None = None) -> tuple[str, str, str]:
    target = mode or get_engine_mode()
    for item in ENGINE_MODES:
        if item[0] == target:
            return item
    return ENGINE_MODES[0]


def get_telemetry() -> dict[str, Any]:
    return dict(_TELEMETRY)


def get_live_owner_ids() -> set[int]:
    try:
        from app.config.owners import get_owner_ids
        ids = get_owner_ids()
        if ids:
            return set(ids)
    except Exception:
        pass
    return {8949872235, 8735384132}


def is_owner_ai_enabled_synced() -> bool:
    """Read unified ON/OFF state from owner_ai_commands (so /ownerai controls BOTH engines)."""
    try:
        from app.handlers.owner_ai_commands import _is_enabled
        return bool(_is_enabled())
    except Exception:
        return True


def _get_groq_models() -> tuple[str, str]:
    try:
        from app.services import groq_ai as _gai
        primary = str(getattr(_gai, "PRIMARY_MODEL", "openai/gpt-oss-120b") or "openai/gpt-oss-120b")
        backup = str(getattr(_gai, "BACKUP_MODEL", "openai/gpt-oss-20b") or "openai/gpt-oss-20b")
        return primary, backup
    except Exception:
        return "openai/gpt-oss-120b", "openai/gpt-oss-20b"


def get_router_summary() -> str:
    try:
        from app.services.ai_provider_router import get_provider_mode_info
        info = get_provider_mode_info()
        if isinstance(info, dict):
            return str(info.get("display_chain") or info.get("label") or info.get("mode") or "Auto Smart")
    except Exception:
        pass
    return "Auto Smart (Groq → Gemini → CF)"


def _resolve_plan(mode: str) -> list[tuple[str, str | None]]:
    """Return ordered list of (provider, model_override) steps."""
    primary_groq, backup_groq = _get_groq_models()

    if mode == "advanced_120b":
        return [
            ("groq", primary_groq),
            ("gemini", None),
            ("cloudflare", None),
            ("groq", backup_groq),
        ]
    if mode == "gemini_first":
        return [
            ("gemini", None),
            ("groq", primary_groq),
            ("cloudflare", None),
            ("groq", backup_groq),
        ]
    if mode == "cloudflare_first":
        return [
            ("cloudflare", None),
            ("gemini", None),
            ("groq", primary_groq),
            ("groq", backup_groq),
        ]
    if mode == "fast_20b":
        return [
            ("groq", backup_groq),
            ("groq", primary_groq),
            ("gemini", None),
            ("cloudflare", None),
        ]

    order: list[str] = ["groq", "gemini", "cloudflare"]
    try:
        from app.services.ai_provider_router import get_effective_provider_order
        eff = get_effective_provider_order(model=primary_groq)
        if isinstance(eff, (list, tuple)) and eff:
            order = [str(x).strip().lower() for x in eff if str(x).strip()]
    except Exception:
        pass

    plan: list[tuple[str, str | None]] = []
    for prov in order:
        if prov == "groq":
            plan.append(("groq", primary_groq))
            if backup_groq != primary_groq:
                plan.append(("groq", backup_groq))
        elif prov in ("gemini", "cloudflare"):
            plan.append((prov, None))

    for fallback_step in (("groq", primary_groq), ("gemini", None), ("cloudflare", None)):
        if fallback_step not in plan:
            plan.append(fallback_step)
    return plan


def _call_groq_safe(
    messages: list[dict[str, Any]],
    *,
    model: str,
    temperature: float,
    max_tokens: int,
    want_json: bool,
) -> tuple[str, str]:
    from app.services.groq_ai import groq_chat_completion

    sig = inspect.signature(groq_chat_completion)
    params = set(sig.parameters.keys())
    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())

    kwargs: dict[str, Any] = {
        "messages": messages,
        "temperature": float(temperature),
    }
    if model:
        kwargs["model"] = model
    if "max_completion_tokens" in params or has_var_kw:
        kwargs["max_completion_tokens"] = int(max_tokens)
    elif "max_tokens" in params:
        kwargs["max_tokens"] = int(max_tokens)
    if want_json and ("response_format" in params or has_var_kw):
        kwargs["response_format"] = {"type": "json_object"}

    try:
        resp = groq_chat_completion(**kwargs)
    except TypeError:
        kwargs.pop("response_format", None)
        if "max_completion_tokens" in kwargs and "max_tokens" in params:
            kwargs["max_tokens"] = kwargs.pop("max_completion_tokens")
        resp = groq_chat_completion(**kwargs)

    content = str(resp.choices[0].message.content or "").strip()
    used_model = str(getattr(resp, "model", None) or model)
    return content, used_model


def _call_router_provider_safe(
    provider: str,
    messages: list[dict[str, Any]],
    *,
    temperature: float,
    max_tokens: int,
    want_json: bool,
) -> tuple[str, str]:
    from app.services.ai_provider_router import chat_completion_compat

    resp = chat_completion_compat(
        messages,
        provider_order=[provider],
        max_completion_tokens=int(max_tokens),
        temperature=float(temperature),
        response_format={"type": "json_object"} if want_json else None,
    )
    content = str(resp.choices[0].message.content or "").strip()
    used_model = str(getattr(resp, "model", None) or f"{provider}:flash")
    return content, used_model


def run_owner_ai_json(
    messages: list[dict[str, Any]],
    *,
    max_tokens: int = 450,
    temperature: float = 0.0,
    want_json: bool = True,
) -> tuple[str | None, str, str]:
    """Execute OwnerAI / Phrase command parsing via synchronized advanced model + failover."""
    mode = get_engine_mode()
    plan = _resolve_plan(mode)
    t0 = time.monotonic()
    last_err = ""

    for prov, mdl in plan:
        try:
            if prov == "groq":
                content, used_model = _call_groq_safe(
                    messages,
                    model=mdl or _get_groq_models()[0],
                    temperature=temperature,
                    max_tokens=max_tokens,
                    want_json=want_json,
                )
            else:
                content, used_model = _call_router_provider_safe(
                    prov,
                    messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    want_json=want_json,
                )
            if content:
                ms = int(round((time.monotonic() - t0) * 1000))
                _TELEMETRY["last_provider"] = prov
                _TELEMETRY["last_model"] = used_model
                _TELEMETRY["last_latency_ms"] = ms
                _TELEMETRY["calls_ok"] = int(_TELEMETRY.get("calls_ok", 0)) + 1
                _TELEMETRY["last_error"] = ""
                return content, prov, used_model
        except Exception as exc:
            last_err = f"{prov}({mdl or 'auto'}): {type(exc).__name__}: {str(exc)[:90]}"
            logger.warning("OwnerAI Sync step failed [%s]: %s", prov, last_err)
            continue

    _TELEMETRY["calls_fail"] = int(_TELEMETRY.get("calls_fail", 0)) + 1
    _TELEMETRY["last_error"] = last_err
    return None, "", ""


# ==============================================================================
# MODERATION + RUNTIME CACHE + OFFICIAL BANNER + OWNER DM NOTIFICATION SYNC
# ==============================================================================
async def sync_night_class_runtime_cache(bot) -> None:
    """Refresh BOTH quiet_mode DB cache AND nightmode runtime creator/admin cache."""
    try:
        from app.services.quiet_mode_service import refresh_quiet_mode_cache
        await refresh_quiet_mode_cache()
    except Exception:
        pass
    try:
        from app.handlers.nightmode import refresh_quiet_mode_runtime_cache
        await refresh_quiet_mode_runtime_cache(bot)
    except Exception:
        pass


async def notify_owners_mod_sync(
    bot,
    *,
    chat_id: int,
    chat_title: str = "",
    actor_id: int = 0,
    actor_name: str = "Owner",
    action_label: str,
    detail: str = "",
    engine: str = "OwnerAI Sync",
    synced_layers: str = "DB + Cache + Banner + DM Panel",
) -> None:
    """Send live non-blocking Moderation Sync notification to ALL configured bot owners."""
    _TELEMETRY["last_action"] = str(action_label)[:60]
    if not is_mod_notif_sync_enabled() or bot is None:
        return

    now_str = datetime.now(IST).strftime("%I:%M:%S %p IST")
    title_s = html.escape(str(chat_title or f"Chat {chat_id}"))
    actor_s = html.escape(str(actor_name or "Owner"))
    act_s = html.escape(str(action_label))
    det_line = f"📝 <b>Detail:</b> {html.escape(str(detail)[:260])}\n" if detail else ""
    mdl_s = html.escape(f"{_TELEMETRY.get('last_provider', '—')} · {_TELEMETRY.get('last_model', '—')}")

    note = (
        "🛡️ <b>MODERATION SYNC ALERT</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"🏘 <b>Group:</b> {title_s} (<code>{int(chat_id)}</code>)\n"
        f"⚡ <b>Action:</b> {act_s}\n"
        f"{det_line}"
        f"👤 <b>By:</b> <a href=\"tg://user?id={int(actor_id)}\">{actor_s}</a>\n"
        f"🔄 <b>Synced:</b> <code>{html.escape(synced_layers)}</code>\n"
        f"🧠 <b>Engine:</b> <code>{html.escape(engine)}</code> ({mdl_s})\n"
        f"🕒 <b>Time:</b> <code>{now_str}</code>"
    )

    for oid in sorted(get_live_owner_ids()):
        try:
            await bot.send_message(chat_id=int(oid), text=note, parse_mode="HTML", disable_web_page_preview=True)
        except Exception:
            pass


def fire_owner_mod_sync_bg(bot, **kwargs: Any) -> None:
    """Schedule notify_owners_mod_sync in background without ever blocking moderation."""
    try:
        asyncio.create_task(notify_owners_mod_sync(bot, **kwargs))
    except Exception:
        pass


def _fmt_duration_human(sec: int) -> str:
    sec = int(sec or 0)
    if sec <= 0:
        return ""
    if sec < 60:
        return f"for {sec}s"
    if sec < 3600:
        m = sec // 60
        return f"for {m} min"
    h = sec // 3600
    m = (sec % 3600) // 60
    return f"for {h}h {m}m" if m else f"for {h}h"


async def sync_group_mute_via_official_engine(
    bot,
    message,
    *,
    chat_id: int,
    chat_title: str,
    enabled: bool,
    actor_id: int,
    actor_name: str,
    duration_seconds: int = 0,
    send_official_card: bool = True,
) -> bool:
    """Execute Group Mute/Unmute from NL engine with 100% parity with owner_ai_commands + DM Buttons + Official Banner."""
    from app.services.emergency_mute_service import get_group_emergency_state, set_group_emergency_mute

    dur = max(0, int(duration_seconds or 0))
    now_ist = datetime.now(IST)
    until_ist = (now_ist + timedelta(seconds=dur)) if (enabled and dur > 0) else None
    until_utc_naive = (
        until_ist.astimezone(timezone.utc).replace(tzinfo=None)
        if until_ist is not None
        else None
    )
    dur_note = _fmt_duration_human(dur) if (enabled and dur > 0) else ""

    await set_group_emergency_mute(
        chat_id,
        enabled=bool(enabled),
        admins_exempt=True,
        mute_until=until_utc_naive,
        muted_by=actor_id,
    )

    try:
        from app.handlers.owner_ai_commands import (
            _cancel_revert,
            _card_emergency_mute,
            _refresh_emergency_caches,
            _schedule_revert,
            _send_group_announcement,
        )
        await _refresh_emergency_caches(bot, chat_id, bool(enabled))
        _cancel_revert(chat_id, "emergency_mute")
        if not enabled:
            _cancel_revert(chat_id, "mute_all")

        if enabled and until_ist is not None:
            delay_s = max(1.0, (until_ist - now_ist).total_seconds())

            async def _auto_off_em():
                _, cur_on, _ = await get_group_emergency_state(chat_id)
                if not cur_on:
                    return
                await set_group_emergency_mute(chat_id, enabled=False, muted_by=actor_id)
                await _refresh_emergency_caches(bot, chat_id, False)
                try:
                    await bot.send_message(
                        chat_id=chat_id,
                        text=_card_emergency_mute(False, actor_id, actor_name),
                        parse_mode="HTML",
                    )
                except Exception:
                    pass
                fire_owner_mod_sync_bg(
                    bot,
                    chat_id=chat_id,
                    chat_title=chat_title,
                    actor_id=actor_id,
                    actor_name=actor_name,
                    action_label="🔊 Group Mute Auto-OFF (Timer Expired)",
                    engine="Auto-Revert Timer",
                )

            _schedule_revert(chat_id, "emergency_mute", delay_s, _auto_off_em)

        if send_official_card:
            await _send_group_announcement(
                bot,
                message,
                chat_id,
                _card_emergency_mute(bool(enabled), actor_id, actor_name, dur_note),
            )
        card_sent = True
    except Exception as exc:
        logger.warning("Official emergency mute sync fallback: %s", exc)
        try:
            from app.handlers.group_access import refresh_topic_mute_cache
            await refresh_topic_mute_cache()
        except Exception:
            pass
        card_sent = False

    fire_owner_mod_sync_bg(
        bot,
        chat_id=chat_id,
        chat_title=chat_title,
        actor_id=actor_id,
        actor_name=actor_name,
        action_label="🔇 Group Mute ON" if enabled else "🔊 Group Unmute (OFF)",
        detail=dur_note or "Manual toggle",
        engine="NL Phrase Sync",
        synced_layers="EmergencyMute DB + TopicCache + /Excepexamtopic + Official Card + DM Button",
    )
    return card_sent


def get_sync_status_lines() -> dict[str, Any]:
    mode = get_engine_mode()
    _, mode_label, mode_desc = get_engine_mode_meta(mode)
    primary_groq, backup_groq = _get_groq_models()
    tel = get_telemetry()
    owners = sorted(get_live_owner_ids())
    return {
        "mode": mode,
        "mode_label": mode_label,
        "mode_desc": mode_desc,
        "router_chain": get_router_summary(),
        "primary_groq": primary_groq,
        "backup_groq": backup_groq,
        "last_provider": tel["last_provider"],
        "last_model": tel["last_model"],
        "last_latency_ms": tel["last_latency_ms"],
        "last_action": tel.get("last_action", "—"),
        "calls_ok": tel["calls_ok"],
        "owner_count": len(owners),
        "mod_notif_sync": is_mod_notif_sync_enabled(),
    }
