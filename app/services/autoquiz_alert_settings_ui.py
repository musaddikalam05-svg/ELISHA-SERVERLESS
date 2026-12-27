# -*- coding: utf-8 -*-
"""ELISHA Custom Quiz Alert Timing (Morning Start -> Quiz Start) & Auto-Delete on Launch."""
from __future__ import annotations

from datetime import datetime
import html
import json
import logging
from pathlib import Path
import re
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
PREFS_PATH = ROOT_DIR / "data" / "autoquiz_alert_prefs.json"

DEFAULT_ALERT_START_HHMM = "08:00"
DEFAULT_CADENCE_MODE = "smart"
DEFAULT_CUSTOM_INTERVAL_MIN = 45

CADENCE_MODES: dict[str, str] = {
    "smart": "Smart AI (45m → 15m → 10m → 5m → 2m)",
    "hourly": "Hourly (60m → 30m → 15m → 5m → 2m)",
    "fast": "Frequent (30m → 15m → 5m → 2m)",
    "minimal": "Minimal (120m → 30m → 5m)",
    "custom": "Custom Interval",
}


def format_hhmm_12h(hhmm: str) -> str:
    try:
        hh, mm = [int(x) for x in str(hhmm or DEFAULT_ALERT_START_HHMM).split(":", 1)]
        ampm = "AM" if hh < 12 else "PM"
        h12 = hh % 12 or 12
        return f"{h12}:{mm:02d} {ampm}"
    except Exception:
        return "8:00 AM"


def parse_hhmm_input(raw: str) -> str | None:
    s = re.sub(r"\s+", " ", str(raw or "").strip().upper())
    if not s:
        return None
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?$", s)
    if not m:
        return None
    hh = int(m.group(1))
    mm = int(m.group(2) or "0")
    ampm = m.group(3)
    if mm < 0 or mm > 59:
        return None
    if ampm:
        if hh < 1 or hh > 12:
            return None
        if ampm == "PM" and hh != 12:
            hh += 12
        elif ampm == "AM" and hh == 12:
            hh = 0
    else:
        if hh < 0 or hh > 23:
            return None
    return f"{hh:02d}:{mm:02d}"


def _read_all_prefs() -> dict[str, dict[str, Any]]:
    if not PREFS_PATH.exists():
        return {}
    try:
        raw = json.loads(PREFS_PATH.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def _write_all_prefs(data: dict[str, dict[str, Any]]) -> None:
    try:
        PREFS_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = PREFS_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(PREFS_PATH)
    except Exception as exc:
        logger.warning("Failed writing autoquiz_alert_prefs.json: %s", exc)


def get_chat_alert_prefs(chat_id: int | str | None) -> dict[str, Any]:
    """Fast lookup used by both quiz_alert_engine and autoquiz_daily."""
    base = {
        "alert_start_time_ist": DEFAULT_ALERT_START_HHMM,
        "alert_cadence_mode": DEFAULT_CADENCE_MODE,
        "alert_interval_minutes": DEFAULT_CUSTOM_INTERVAL_MIN,
        "alert_delete_on_start": True,
    }
    if chat_id is None:
        return base
    all_p = _read_all_prefs()
    rec = all_p.get(str(int(chat_id))) if str(chat_id).lstrip("-").isdigit() else all_p.get(str(chat_id))
    if isinstance(rec, dict):
        if rec.get("alert_start_time_ist"):
            base["alert_start_time_ist"] = str(rec["alert_start_time_ist"])
        mode = str(rec.get("alert_cadence_mode") or DEFAULT_CADENCE_MODE).lower()
        if mode in CADENCE_MODES:
            base["alert_cadence_mode"] = mode
        try:
            base["alert_interval_minutes"] = max(5, min(240, int(rec.get("alert_interval_minutes", DEFAULT_CUSTOM_INTERVAL_MIN))))
        except Exception:
            pass
        base["alert_delete_on_start"] = bool(rec.get("alert_delete_on_start", True))
    return base


def sync_chat_alert_prefs_from_gcfg(gcfg: dict[str, Any]) -> dict[str, Any]:
    """Mirror group's alert settings into shared prefs file so quiz_alert_engine always stays in sync."""
    cid = gcfg.get("chat_id")
    if cid is None:
        return get_chat_alert_prefs(None)
    all_p = _read_all_prefs()
    rec = {
        "alert_start_time_ist": str(gcfg.get("alert_start_time_ist") or DEFAULT_ALERT_START_HHMM),
        "alert_cadence_mode": str(gcfg.get("alert_cadence_mode") or DEFAULT_CADENCE_MODE).lower(),
        "alert_interval_minutes": max(5, min(240, int(gcfg.get("alert_interval_minutes") or DEFAULT_CUSTOM_INTERVAL_MIN))),
        "alert_delete_on_start": bool(gcfg.get("alert_delete_on_start", True)),
    }
    all_p[str(int(cid))] = rec
    _write_all_prefs(all_p)
    return rec


def describe_alert_schedule_short(gcfg: dict[str, Any]) -> str:
    start_s = format_hhmm_12h(str(gcfg.get("alert_start_time_ist") or DEFAULT_ALERT_START_HHMM))
    mode = str(gcfg.get("alert_cadence_mode") or DEFAULT_CADENCE_MODE).lower()
    interval_m = int(gcfg.get("alert_interval_minutes") or DEFAULT_CUSTOM_INTERVAL_MIN)
    if mode == "custom":
        cad_s = f"Every {interval_m}m → 5m → 2m"
    else:
        cad_s = CADENCE_MODES.get(mode, CADENCE_MODES["smart"])
    del_s = "Auto-Delete on Start" if gcfg.get("alert_delete_on_start", True) else "Keep Alerts"
    return f"From {start_s} · {cad_s} · {del_s}"


def compute_custom_cadence(
    remaining_seconds: float,
    cadence_mode: str = DEFAULT_CADENCE_MODE,
    custom_interval_minutes: int = DEFAULT_CUSTOM_INTERVAL_MIN,
) -> tuple[int, str, str]:
    """Return (interval_seconds, alert_label, urgency_phase) for the configured cadence mode."""
    rem_min = remaining_seconds / 60.0
    mode = str(cadence_mode or DEFAULT_CADENCE_MODE).lower()

    if mode == "custom":
        base_m = max(5, min(240, int(custom_interval_minutes or DEFAULT_CUSTOM_INTERVAL_MIN)))
        if rem_min > max(15.0, float(base_m)):
            return base_m * 60, "Scheduled Reminder", "far"
        if rem_min > 10.0:
            return min(base_m, 10) * 60, f"{int(round(rem_min))}-Min Countdown", "soon"
        if rem_min > 4.0:
            return 5 * 60, f"{max(5, int(round(rem_min)))}-Min Final Call", "urgent"
        return 2 * 60, "Starting Very Soon", "imminent"

    if mode == "hourly":
        if rem_min > 60.0:
            return 60 * 60, "Scheduled Reminder", "far"
        if rem_min > 30.0:
            return 30 * 60, "1-Hour Countdown" if rem_min >= 52.0 else f"{int(round(rem_min))}-Min Reminder", "approaching"
        if rem_min > 10.0:
            return 15 * 60, f"{int(round(rem_min))}-Min Countdown", "soon"
        if rem_min > 4.0:
            return 5 * 60, f"{max(5, int(round(rem_min)))}-Min Final Call", "urgent"
        return 2 * 60, "Starting Very Soon", "imminent"

    if mode == "fast":
        if rem_min > 45.0:
            return 30 * 60, "Scheduled Reminder", "far"
        if rem_min > 15.0:
            return 15 * 60, f"{int(round(rem_min))}-Min Countdown", "approaching"
        if rem_min > 4.0:
            return 5 * 60, f"{max(5, int(round(rem_min)))}-Min Final Call", "urgent"
        return 2 * 60, "Starting Very Soon", "imminent"

    if mode == "minimal":
        if rem_min > 60.0:
            return 120 * 60, "Scheduled Reminder", "far"
        if rem_min > 10.0:
            return 30 * 60, f"{int(round(rem_min))}-Min Countdown", "soon"
        if rem_min > 4.0:
            return 5 * 60, f"{max(5, int(round(rem_min)))}-Min Final Call", "urgent"
        return 2 * 60, "Starting Very Soon", "imminent"

    if rem_min > 60.0:
        return 45 * 60, "Scheduled Reminder", "far"
    if rem_min > 30.0:
        lbl = "1-Hour Countdown" if rem_min >= 52.0 else f"{int(round(rem_min))}-Min Reminder"
        return 15 * 60, lbl, "approaching"
    if rem_min > 10.0:
        return 10 * 60, f"{int(round(rem_min))}-Min Countdown", "soon"
    if rem_min > 4.0:
        return 5 * 60, f"{max(5, int(round(rem_min)))}-Min Final Call", "urgent"
    return 2 * 60, "Starting Very Soon", "imminent"


def _build_alert_timing_menu(gcfg: dict[str, Any], note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    title = html.escape(str(gcfg.get("group_title") or gcfg.get("chat_id")))
    start_hhmm = str(gcfg.get("alert_start_time_ist") or DEFAULT_ALERT_START_HHMM)
    start_12h = format_hhmm_12h(start_hhmm)
    mode = str(gcfg.get("alert_cadence_mode") or DEFAULT_CADENCE_MODE).lower()
    interval_m = int(gcfg.get("alert_interval_minutes") or DEFAULT_CUSTOM_INTERVAL_MIN)
    del_on_start = bool(gcfg.get("alert_delete_on_start", True))
    quiz_time_12h = format_hhmm_12h(str(gcfg.get("time_ist") or "20:00"))

    cad_label = (
        f"Custom (Every {interval_m} min → 5m → 2m)"
        if mode == "custom"
        else CADENCE_MODES.get(mode, CADENCE_MODES["smart"])
    )

    lines = [
        "⏰ <b>QUIZ ALERT TIMING &amp; AUTO-DELETE</b>",
        f"👥 <b>Group:</b> {title}",
        "━━━━━━━━━━━━━━━━━━━━",
        f"🌅 <b>1st Alert Start Time:</b> <b>{start_12h} IST</b>",
        f"🏁 <b>Alerts Run Until:</b> Quiz Start (<b>{quiz_time_12h} IST</b>)",
        f"🔁 <b>Reminder Cadence:</b> <b>{html.escape(cad_label)}</b>",
        f"🧹 <b>Delete ALL Alerts on Quiz Start:</b> {'🟢 ON' if del_on_start else '🔴 OFF'}",
        "",
        "<i>Pick a start time &amp; cadence preset below, or tap Custom to enter your own exact time/interval.</i>",
    ]
    if note:
        lines.append(f"\n✅ <i>{html.escape(note)}</i>")

    def _tbtn(hhmm: str, lbl: str) -> InlineKeyboardButton:
        mark = "✅ " if start_hhmm == hhmm else ""
        return InlineKeyboardButton(f"{mark}{lbl}", callback_data=f"aq:alstart:{hhmm}")

    def _cbtn(mkey: str, lbl: str) -> InlineKeyboardButton:
        mark = "✅ " if mode == mkey else ""
        return InlineKeyboardButton(f"{mark}{lbl}", callback_data=f"aq:alcad:{mkey}")

    rows = [
        [_tbtn("07:00", "7:00 AM"), _tbtn("08:00", "8:00 AM"), _tbtn("09:00", "9:00 AM")],
        [_tbtn("10:00", "10:00 AM"), _tbtn("12:00", "12:00 PM"), InlineKeyboardButton("⌨️ Custom Start Time", callback_data="aq:alstart_custom")],
        [_cbtn("smart", "Smart (45m→2m)"), _cbtn("hourly", "Hourly (60m→2m)")],
        [_cbtn("fast", "Fast (30m→2m)"), _cbtn("minimal", "Minimal (120m→5m)")],
        [InlineKeyboardButton(f"⌨️ Custom Interval ({interval_m}m)", callback_data="aq:alint_custom")],
        [InlineKeyboardButton(
            f"🧹 Delete All Alerts on Quiz Start: {'ON' if del_on_start else 'OFF'}",
            callback_data="aq:aldel_toggle",
        )],
        [InlineKeyboardButton("🔙 Back to Advanced Settings", callback_data="aq:adv")],
    ]
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def handle_alert_timing_callback(
    *,
    data: str,
    query,
    context,
    gkey: str,
    gcfg: dict[str, Any],
    safe_edit_fn,
    update_group_fn,
    get_config_fn,
    get_active_group_fn,
) -> bool:
    if data == "aq:alert_cfg":
        sync_chat_alert_prefs_from_gcfg(gcfg)
        txt, kb = _build_alert_timing_menu(gcfg)
        await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    if data.startswith("aq:alstart:"):
        hhmm = data.split(":", 2)[2]
        parsed = parse_hhmm_input(hhmm)
        if parsed:
            await update_group_fn(gkey, alert_start_time_ist=parsed)
            root = await get_config_fn()
            _, gcfg = get_active_group_fn(root)
            sync_chat_alert_prefs_from_gcfg(gcfg)
            txt, kb = _build_alert_timing_menu(gcfg, note=f"1st Morning Alert set to {format_hhmm_12h(parsed)} IST")
            await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    if data == "aq:alstart_custom":
        context.user_data["aq_awaiting_input"] = {"field": "alert_start_time", "gkey": gkey}
        await safe_edit_fn(
            query,
            "🌅 <b>SET CUSTOM 1ST ALERT START TIME</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Send the time (IST) when quiz alerts should begin each day.\n\n"
            "Examples: <code>8:00 AM</code>, <code>7:30 AM</code>, <code>09:15</code>, <code>1:00 PM</code>\n"
            "Send <code>cancel</code> to go back.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Cancel", callback_data="aq:alert_cfg")]]),
        )
        return True

    if data.startswith("aq:alcad:"):
        mode = data.split(":", 2)[2]
        if mode in CADENCE_MODES:
            await update_group_fn(gkey, alert_cadence_mode=mode)
            root = await get_config_fn()
            _, gcfg = get_active_group_fn(root)
            sync_chat_alert_prefs_from_gcfg(gcfg)
            txt, kb = _build_alert_timing_menu(gcfg, note=f"Cadence updated to {CADENCE_MODES[mode]}")
            await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    if data == "aq:alint_custom":
        context.user_data["aq_awaiting_input"] = {"field": "alert_interval", "gkey": gkey}
        await safe_edit_fn(
            query,
            "🔁 <b>SET CUSTOM ALERT REPEAT INTERVAL</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Enter how often alerts should repeat (in minutes, between <code>5</code> and <code>240</code>).\n\n"
            "Examples: <code>30</code>, <code>45</code>, <code>60</code>, <code>90</code>\n"
            "Send <code>cancel</code> to go back.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Cancel", callback_data="aq:alert_cfg")]]),
        )
        return True

    if data == "aq:aldel_toggle":
        new_val = not bool(gcfg.get("alert_delete_on_start", True))
        await update_group_fn(gkey, alert_delete_on_start=new_val)
        root = await get_config_fn()
        _, gcfg = get_active_group_fn(root)
        sync_chat_alert_prefs_from_gcfg(gcfg)
        txt, kb = _build_alert_timing_menu(
            gcfg,
            note=f"Delete all alerts on quiz start: {'ON' if new_val else 'OFF'}",
        )
        await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    return False
