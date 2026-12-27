# -*- coding: utf-8 -*-
"""ELISHA AI-Powered Synced Quiz Alert Engine (v2.0 — Smart Adaptive Cadence).

Features:
  1. Smart Adaptive Cadence (shared across autoquiz_daily & quiz_run_scheduler):
       - > 60 min before quiz (after 07:00 IST): every 45 min
       - 30–60 min before quiz                 : every 15 min
       - 10–30 min before quiz                 : every 10 min
       - 4–10 min before quiz                  : every 5 min (Final Call)
       - 1–4 min before quiz                   : 2-min imminent countdown
  2. Unified persistent per-(chat_id, thread_id) state + asyncio.Lock + adaptive
     dedup guard so concurrent schedulers NEVER double-fire.
  3. Guaranteed auto-delete of previous alert message(s) before posting new one.
  4. Premium HTML layout:
       - Dedication in <blockquote>
       - Each Subject BOLD outside quotes; ONLY chapters inside <blockquote expandable>
       - Start time + live ETA inside <blockquote>
  5. Urgency-aware & subject-aware AI motivational line (Gemini/Groq with 4s timeout,
     smart phase cache, and curated NEET subject fallback pool).
"""
from __future__ import annotations

import asyncio
from datetime import datetime
import html
import json
import logging
import os
from pathlib import Path
import random
import re
import tempfile
import time
from typing import Any
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
STATE_PATH = PROJECT_ROOT / "data" / "quiz_alert_state.json"

_CHAT_LOCKS: dict[str, asyncio.Lock] = {}
_AI_LINE_CACHE: dict[str, tuple[float, str]] = {}
_AI_CACHE_TTL = 20 * 60

_SUBJECT_ICONS: tuple[tuple[str, str], ...] = (
    ("inorganic chemistry", "🔬"),
    ("physical chemistry", "⚗️"),
    ("organic chemistry", "🧪"),
    ("chemistry", "🧪"),
    ("physics", "⚛️"),
    ("botany", "🌿"),
    ("zoology", "🧬"),
    ("biology", "🌿"),
    ("mathematics", "📐"),
    ("maths", "📐"),
    ("mixed", "📚"),
)

_SUBJECT_FALLBACK_MOTIVATION: dict[str, list[str]] = {
    "botany": [
        "Lock in every plant tissue, root, and NCERT diagram — precision wins NEET!",
        "Every floral detail and physiological pathway counts — make NCERT Botany your edge!",
        "Stay sharp on plant kingdoms, anatomy, and morphology — full marks start right here!",
    ],
    "zoology": [
        "Master every human system, hormone, and NCERT line — accuracy brings top rank!",
        "Sharp recall of anatomy and physiology turns tough NEET Biology into easy marks!",
        "Focus on every mechanism and exception — conquer Zoology with calm confidence!",
    ],
    "biology": [
        "NCERT line-by-line mastery is your superpower — lock in 360/360 mindset today!",
        "Read every assertion, exception, and diagram cue carefully — Biology rewards clarity!",
        "Calm mind, sharp NCERT recall — let every Biology question boost your rank!",
    ],
    "physics": [
        "Visualize the concepts, check the units, and let crisp physics logic lead you to victory!",
        "Stay steady on formulas, graphs, and sign conventions — crack every numerical cleanly!",
        "Think clearly from first principles — speed and accuracy follow solid Physics concepts!",
    ],
    "chemistry": [
        "Watch every reaction trend, mechanism, and NCERT exception — Chemistry rewards precision!",
        "Balance speed with accuracy on formulas, trends, and conversions — own this quiz!",
        "Every named reaction and periodic trend counts — turn Chemistry into your highest scorer!",
    ],
    "maths": [
        "Stay sharp on identities, edge cases, and neat steps — solve smart and stay ahead!",
        "Clear logic and steady pacing turn tricky problems into guaranteed points!",
    ],
    "mixed": [
        "Switch gears smoothly across subjects — calm focus and smart elimination win the quiz!",
        "Treat every question like a real NEET seat-decider — read carefully and strike accurately!",
        "Consistency beats everything — bring your sharpest focus and top the leaderboard!",
    ],
}

_URGENT_FALLBACK_LINES: list[str] = [
    "Almost showtime — clear your mind, lock onto the screen, and strike fast!",
    "Final moments left — stay calm, read every option carefully, and top the board!",
    "Countdown is on — trust your revision and aim for 100% accuracy!",
]


def _slot_lock(chat_id: int, thread_id: int | None) -> asyncio.Lock:
    key = f"{int(chat_id)}:{int(thread_id) if thread_id is not None else 0}"
    lock = _CHAT_LOCKS.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _CHAT_LOCKS[key] = lock
    return lock


def _state_key(chat_id: int, thread_id: int | None) -> str:
    return f"{int(chat_id)}:{int(thread_id) if thread_id is not None else 0}"


def _load_state() -> dict[str, Any]:
    try:
        if STATE_PATH.exists():
            data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {"alerts": {}}


def _save_state(data: dict[str, Any]) -> None:
    try:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".qalert_", suffix=".json", dir=str(STATE_PATH.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, STATE_PATH)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
    except Exception:
        logger.debug("Failed saving quiz_alert_state.json", exc_info=True)


def get_last_alert_info(chat_id: int, thread_id: int | None = None) -> dict[str, Any] | None:
    st = _load_state()
    rec = (st.get("alerts") or {}).get(_state_key(chat_id, thread_id))
    return dict(rec) if isinstance(rec, dict) else None


# ==============================================================================
# SMART ADAPTIVE ALERT CADENCE ENGINE (45m -> 15m -> 10m -> 5m -> 2m)
# ==============================================================================
def get_adaptive_cadence(remaining_seconds: float) -> tuple[int, str, str]:
    """Return (interval_seconds, alert_label, urgency_phase) based on time left.

    Cadence:
      - > 60 min : every 45 minutes ("Scheduled Reminder")
      - 30–60 min: every 15 minutes ("1-Hour Countdown" / "Upcoming Reminder")
      - 10–30 min: every 10 minutes ("20-Min Countdown" / "10-Min Countdown")
      - 4–10 min : every 5 minutes  ("Final Call")
      - 0–4 min  : every 2 minutes  ("Starting Soon")
    """
    rem_min = remaining_seconds / 60.0
    if rem_min > 60.0:
        return 45 * 60, "Scheduled Reminder", "far"
    if rem_min > 30.0:
        lbl = "1-Hour Countdown" if rem_min >= 52.0 else f"{int(round(rem_min))}-Min Reminder"
        return 15 * 60, lbl, "approaching"
    if rem_min > 10.0:
        lbl = f"{int(round(rem_min))}-Min Countdown"
        return 10 * 60, lbl, "soon"
    if rem_min > 4.0:
        lbl = f"{max(5, int(round(rem_min)))}-Min Final Call"
        return 5 * 60, lbl, "urgent"
    return 2 * 60, "Starting Very Soon", "imminent"


def get_adaptive_dedup_seconds(remaining_seconds: float) -> int:
    """Anti-duplicate guard window that tightens automatically near quiz start."""
    interval_sec, _, _ = get_adaptive_cadence(remaining_seconds)
    # 85% of current cadence interval (minimum 75 seconds) so dual schedulers
    # never double-fire, while scheduled cadence transitions are never blocked.
    return max(75, int(interval_sec * 0.85))


def should_send_adaptive_alert(
    now_ist: datetime,
    scheduled_ist: datetime,
    *,
    chat_id: int,
    thread_id: int | None = None,
    last_sent_dt: datetime | None = None,
) -> tuple[bool, str]:
    """Unified decision function for BOTH autoquiz_daily and quiz_run_scheduler (supports custom start time & cadence)."""
    # ELISHA_CUSTOM_ALERT_START_V2
    if now_ist.tzinfo is None:
        now_ist = now_ist.replace(tzinfo=IST)
    else:
        now_ist = now_ist.astimezone(IST)

    if scheduled_ist.tzinfo is None:
        scheduled_ist = scheduled_ist.replace(tzinfo=IST)
    else:
        scheduled_ist = scheduled_ist.astimezone(IST)

    compute_custom_cadence = None
    try:
        from app.services.autoquiz_alert_settings_ui import (
            compute_custom_cadence,
            get_chat_alert_prefs,
        )
        prefs = get_chat_alert_prefs(chat_id)
    except Exception:
        prefs = {
            "alert_start_time_ist": "08:00",
            "alert_cadence_mode": "smart",
            "alert_interval_minutes": 45,
            "alert_delete_on_start": True,
        }

    rem_sec = (scheduled_ist - now_ist).total_seconds()
    if rem_sec <= 45:
        return False, ""
    if now_ist.date() < scheduled_ist.date() and rem_sec > 2 * 3600:
        return False, ""

    # Respect customizable 1st Morning Alert Start Time (default 08:00 IST)
    start_hhmm = str(prefs.get("alert_start_time_ist") or "08:00")
    try:
        sh, sm = [int(x) for x in start_hhmm.split(":", 1)]
    except Exception:
        sh, sm = 8, 0
    if now_ist.date() == scheduled_ist.date():
        start_dt = now_ist.replace(hour=sh, minute=sm, second=0, microsecond=0)
        if scheduled_ist > start_dt and now_ist < start_dt:
            return False, ""

    if compute_custom_cadence is not None:
        interval_sec, label, _ = compute_custom_cadence(
            rem_sec,
            cadence_mode=str(prefs.get("alert_cadence_mode") or "smart"),
            custom_interval_minutes=int(prefs.get("alert_interval_minutes") or 45),
        )
    else:
        interval_sec, label, _ = get_adaptive_cadence(rem_sec)

    sched_slot = scheduled_ist.strftime("%Y-%m-%d %H:%M")

    last_ts = 0.0
    prev = get_last_alert_info(chat_id, thread_id)
    if prev and prev.get("scheduled_slot") == sched_slot and prev.get("sent_ts"):
        last_ts = max(last_ts, float(prev["sent_ts"]))

    if last_sent_dt is not None:
        dt_aware = last_sent_dt.replace(tzinfo=IST) if last_sent_dt.tzinfo is None else last_sent_dt.astimezone(IST)
        last_ts = max(last_ts, dt_aware.timestamp())

    if last_ts <= 0:
        return True, label

    elapsed = now_ist.timestamp() - last_ts
    if elapsed >= max(60, interval_sec - 20):
        return True, label
    return False, ""



def normalize_subject_chapters(
    subject: str | None = None,
    chapter: str | None = None,
    subject_chapters: list[tuple[str, list[str]]] | None = None,
) -> list[tuple[str, list[str]]]:
    """Guarantee a clean, non-empty list of (Subject, [Chapters...]) pairs."""
    grouped: dict[str, list[str]] = {}

    # ELISHA_FINAL_LB_ALERT_STYLE_MERGED_CHEM_V7
    def _unify_chem(label: str) -> str:
        low = str(label or "").strip().lower()
        if "chem" in low:
            return "Chemistry"
        return str(label or "").strip()

    if subject_chapters:
        for raw_subj, raw_chaps in subject_chapters:
            s_name = str(raw_subj or "").strip() or "General"
            if s_name.lower() in {"none", "null", "subject not set"}:
                s_name = str(subject or "").strip() or "Mixed"
            s_name = _unify_chem(s_name) or "Mixed"
            ch_list = raw_chaps if isinstance(raw_chaps, (list, tuple)) else [str(raw_chaps)]
            for c in ch_list:
                c_clean = str(c or "").strip()
                if not c_clean or c_clean.lower() in {"none", "null"}:
                    continue
                grouped.setdefault(s_name, [])
                if c_clean not in grouped[s_name]:
                    grouped[s_name].append(c_clean)

    if not grouped:
        subj_clean = _unify_chem(str(subject or "").strip())
        if not subj_clean or subj_clean.lower() in {"none", "null", "subject not set"}:
            subj_clean = "Mixed NEET"

        chap_raw = str(chapter or "").strip()
        parsed_chaps: list[str] = []
        if chap_raw and chap_raw.lower() not in {"none", "null", "chapter not set", "mixed / multiple chapters"}:
            for part in re.split(r"\s*\+\s*|\s*\|\s*|\n+", chap_raw):
                p_clean = part.strip(" •-")
                if p_clean and p_clean not in parsed_chaps:
                    parsed_chaps.append(p_clean)
        if not parsed_chaps:
            parsed_chaps = ["Full Syllabus / Mixed Practice"]

        grouped[subj_clean] = parsed_chaps

    return list(grouped.items())


def _subject_icon(subject_name: str) -> str:
    low = str(subject_name or "").strip().lower()
    for k, icon in _SUBJECT_ICONS:
        if k in low:
            return icon
    return "📘"


def _pick_subject_bucket(pairs: list[tuple[str, list[str]]]) -> str:
    names = [str(s or "").strip().lower() for s, _ in pairs]
    if len(names) > 1:
        if all(any(b in n for b in ("botany", "zoology", "biology")) for n in names):
            return "biology"
        if all("chem" in n for n in names):
            return "chemistry"
        return "mixed"
    single = names[0] if names else "mixed"
    if "botany" in single:
        return "botany"
    if "zoology" in single:
        return "zoology"
    if "bio" in single:
        return "biology"
    if "phys" in single:
        return "physics"
    if "chem" in single:
        return "chemistry"
    if "math" in single:
        return "maths"
    return "mixed"


async def generate_ai_motivation_line(
    pairs: list[tuple[str, list[str]]],
    *,
    total_questions: int = 20,
    urgency_phase: str = "far",
    use_ai: bool = True,
) -> str:
    """Generate a crisp, subject + urgency-matched 1-line motivational boost via AI."""
    bucket = _pick_subject_bucket(pairs)
    subj_summary = ", ".join(s for s, _ in pairs[:3])
    chap_summary = ", ".join(c for _, cs in pairs for c in cs[:2])[:140]
    cache_key = f"{bucket}|{urgency_phase}|{subj_summary.lower()}|{chap_summary.lower()}"

    now_ts = time.time()
    cached = _AI_LINE_CACHE.get(cache_key)
    if cached and (now_ts - cached[0]) < _AI_CACHE_TTL:
        return cached[1]

    phase_hint = {
        "far": "Students have over an hour left — give a sharp chapter revision focus line.",
        "approaching": "Quiz starts within an hour — motivate quick formula/NCERT revision.",
        "soon": "Quiz starts in 10–30 minutes — build calm pre-exam focus and energy.",
        "urgent": "Only 5–10 minutes left — high-energy final call to lock in!",
        "imminent": "Quiz is starting in ~2 minutes — electrifying 1-line start hype!",
    }.get(urgency_phase, "Motivate NEET/JEE students cleanly.")

    ai_line = ""
    if use_ai:
        prompt = (
            "Write ONE short, energetic, original 1-sentence motivational line (10 to 17 words max) "
            "for Indian NEET/JEE students about to take a live Telegram quiz.\n"
            f"Subject(s): {subj_summary}\n"
            f"Chapters: {chap_summary}\n"
            f"Questions: {total_questions}\n"
            f"Timing Context: {phase_hint}\n"
            "Rules:\n"
            "- Must accurately match the exact subject (NEVER mention physics formulas for Botany/Biology).\n"
            "- Pure crisp English, inspiring, zero hashtags, zero quotes, zero markdown, max 1 emoji.\n"
            "- Output ONLY the single sentence."
        )
        try:
            from app.services.gemini_ai import ask_gemini as _ask_gem_sync

            raw = await asyncio.wait_for(asyncio.to_thread(_ask_gem_sync, prompt), timeout=4.0)
            ai_line = str(raw or "").strip()
        except Exception:
            try:
                gkey = os.getenv("GROQ_API_KEY", "").strip()
                if gkey:
                    import httpx

                    async def _groq_one_liner() -> str:
                        async with httpx.AsyncClient(timeout=4.0) as client:
                            r = await client.post(
                                "https://api.groq.com/openai/v1/chat/completions",
                                headers={"Authorization": f"Bearer {gkey}"},
                                json={
                                    "model": "llama-3.1-8b-instant",
                                    "messages": [{"role": "user", "content": prompt}],
                                    "max_tokens": 55,
                                    "temperature": 0.75,
                                },
                            )
                            if r.status_code == 200:
                                return str(r.json()["choices"][0]["message"]["content"] or "").strip()
                        return ""

                    ai_line = await asyncio.wait_for(_groq_one_liner(), timeout=4.2)
            except Exception:
                ai_line = ""

    if ai_line:
        ai_line = ai_line.splitlines()[0].strip().strip('"\'`* ')
        ai_line = re.sub(r"\s{2,}", " ", ai_line)
        if len(ai_line) < 18 or len(ai_line) > 135:
            ai_line = ""
        if bucket in {"botany", "zoology", "biology"} and any(
            w in ai_line.lower() for w in ("force", "formula", "kinematics", "equation", "circuit")
        ):
            ai_line = ""

    if not ai_line:
        if urgency_phase in {"urgent", "imminent"}:
            ai_line = random.choice(_URGENT_FALLBACK_LINES)
        else:
            pool = _SUBJECT_FALLBACK_MOTIVATION.get(bucket) or _SUBJECT_FALLBACK_MOTIVATION["mixed"]
            ai_line = random.choice(pool)

    _AI_LINE_CACHE[cache_key] = (now_ts, ai_line)
    return ai_line


def _format_starts_in_badge(scheduled_ist: datetime, now_ist: datetime) -> str:
    rem = int((scheduled_ist - now_ist).total_seconds())
    if rem <= 60:
        return "STARTING NOW"
    mins = rem // 60
    hrs, m = divmod(mins, 60)
    if hrs > 0 and m > 0:
        return f"IN {hrs}H {m}M"
    if hrs > 0:
        return f"IN {hrs}H"
    return f"IN {m} MIN"


def _format_est_duration(total_questions: int, seconds_per_question: int) -> str:
    total_sec = max(0, int(total_questions) * int(seconds_per_question))
    mins = max(1, round(total_sec / 60))
    return f"~{mins} min"


def _format_group_header(group_title: str) -> str:
    raw = str(group_title or "THE SCHOLAR'S KINGDOM").strip()
    safe = html.escape(raw)
    if raw.startswith(("✨", "🏆", "👑", "🌟", "💎", "🔥")):
        return f"<b>{safe}</b>"
    return f"✨ <b>{safe}</b>"


def build_quiz_alert_html(
    *,
    group_title: str,
    title: str,
    subject: str | None,
    total_questions: int,
    seconds_per_question: int,
    scheduled_ist: datetime,
    chapter: str | None = None,
    subject_chapters: list[tuple[str, list[str]]] | None = None,
    motivation_line: str = "",
    alert_kind: str = "",
    now_ist: datetime | None = None,
) -> str:
    """Build clean, spacious HTML alert with bold subjects, expandable chapters, and quotes."""
    now_ref = now_ist or datetime.now(IST)
    pairs = normalize_subject_chapters(subject=subject, chapter=chapter, subject_chapters=subject_chapters)

    scheduled_time = (
        scheduled_ist.strftime("%-I:%M %p")
        if os.name != "nt"
        else scheduled_ist.strftime("%I:%M %p").lstrip("0")
    )
    eta_badge = _format_starts_in_badge(scheduled_ist, now_ref)
    est_dur = _format_est_duration(total_questions, seconds_per_question)

    subject_sections: list[str] = []
    for subj_name, chap_list in pairs:
        icon = _subject_icon(subj_name)
        subj_header = f"{icon} <b>{html.escape(subj_name.upper())}</b>"
        chap_inner = "\n".join(f"{i}. {html.escape(ch)}" for i, ch in enumerate(chap_list, start=1))
        subject_sections.append(f"{subj_header}\n<blockquote expandable>{chap_inner}</blockquote>")

    syllabus_rendered = "\n\n".join(subject_sections)
    subject_count = len(pairs)
    chap_count = sum(len(cs) for _, cs in pairs)
    syllabus_label = (
        f"📚 <b>SUBJECTS &amp; CHAPTERS</b>  <i>({subject_count} "
        f"{'Subject' if subject_count == 1 else 'Subjects'} • {chap_count} "
        f"{'Chapter' if chap_count == 1 else 'Chapters'})</i>"
    )

    group_line = _format_group_header(group_title)
    safe_title = html.escape(str(title or "Scheduled Quiz").strip())
    safe_mot = html.escape(
        motivation_line
        or (_SUBJECT_FALLBACK_MOTIVATION.get(_pick_subject_bucket(pairs), _SUBJECT_FALLBACK_MOTIVATION["mixed"])[0])
    )
    kind_badge = f"  •  <i>{html.escape(alert_kind.strip())}</i>" if alert_kind and alert_kind.strip() else ""

    lines = [
        f"🔔 <b>Q U I Z   A L E R T</b> 🔔{kind_badge}",
        group_line,
        "━━━━━━━━━━━━━━━━━━━━",
        "",
        "<blockquote>⚜️ <i>Crafted with dedication, shared for a greater purpose.</i>\n"
        "— <b>𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪</b></blockquote>",
        "",
        f"📖 <b>{safe_title}</b>",
        "",
        syllabus_label,
        "",
        syllabus_rendered,
        "",
        f"📝 <b>{int(total_questions)} Questions</b>   •   ⏱️ <b>{int(seconds_per_question)}s / Q</b>   •   ⌛ <b>{est_dur}</b>",
        "",
        f"<blockquote>🕐 <b>STARTS AT {html.escape(scheduled_time)} IST SHARP</b>  ({html.escape(eta_badge)})</blockquote>",
        "",
        f"✨ <i>{safe_mot}</i>",
        "🚀 <b>Read carefully and give every question your best shot!</b>",
    ]
    return "\n".join(lines)


async def delete_previous_quiz_alerts(
    bot,
    chat_id: int,
    thread_id: int | None = None,
    extra_message_ids: list[int] | None = None,
) -> int:
    """Delete ALL tracked previous alert message(s) for (chat_id, thread_id)."""
    # ELISHA_DELETE_ALL_ALERTS_V2
    st = _load_state()
    alerts = st.setdefault("alerts", {})
    key = _state_key(chat_id, thread_id)
    rec = alerts.get(key) or {}

    ids_to_delete: list[int] = []
    for raw_mid in ([rec.get("message_id")] + list(rec.get("message_ids") or []) + list(extra_message_ids or [])):
        if raw_mid is None:
            continue
        try:
            im = int(raw_mid)
            if im > 0 and im not in ids_to_delete:
                ids_to_delete.append(im)
        except Exception:
            pass

    deleted = 0
    for mid in ids_to_delete:
        try:
            await bot.delete_message(chat_id=int(chat_id), message_id=mid)
            deleted += 1
        except Exception:
            pass

    if key in alerts:
        alerts[key]["message_id"] = None
        alerts[key]["message_ids"] = []
        _save_state(st)
    return deleted


async def cleanup_all_quiz_alerts_on_start(
    bot,
    chat_id: int,
    thread_id: int | None = None,
    extra_message_ids: list[int] | None = None,
) -> int:
    """Immediately delete ALL quiz alert messages for this chat when the quiz starts."""
    if bot is None or not chat_id:
        return 0
    try:
        from app.services.autoquiz_alert_settings_ui import get_chat_alert_prefs
        if not get_chat_alert_prefs(chat_id).get("alert_delete_on_start", True):
            return 0
    except Exception:
        pass

    st = _load_state()
    alerts = st.setdefault("alerts", {})
    prefix = f"{int(chat_id)}:"
    ids_to_delete: list[int] = []

    for k, rec in list(alerts.items()):
        if not isinstance(rec, dict):
            continue
        if k == _state_key(chat_id, thread_id) or str(k).startswith(prefix):
            for raw_mid in ([rec.get("message_id")] + list(rec.get("message_ids") or [])):
                if raw_mid is None:
                    continue
                try:
                    im = int(raw_mid)
                    if im > 0 and im not in ids_to_delete:
                        ids_to_delete.append(im)
                except Exception:
                    pass

    try:
        from app.services import autoquiz_daily as _aqd
        root = await _aqd.get_config()
        gcfg = (root.get("groups") or {}).get(str(int(chat_id)))
        if isinstance(gcfg, dict):
            for raw_mid in ([gcfg.get("last_alert_message_id")] + list(gcfg.get("alert_message_ids") or [])):
                if raw_mid is None:
                    continue
                try:
                    im = int(raw_mid)
                    if im > 0 and im not in ids_to_delete:
                        ids_to_delete.append(im)
                except Exception:
                    pass
    except Exception:
        pass

    for raw_mid in (extra_message_ids or []):
        try:
            im = int(raw_mid)
            if im > 0 and im not in ids_to_delete:
                ids_to_delete.append(im)
        except Exception:
            pass

    deleted = 0
    for mid in ids_to_delete:
        try:
            await bot.delete_message(chat_id=int(chat_id), message_id=mid)
            deleted += 1
        except Exception:
            pass

    changed = False
    for k, rec in list(alerts.items()):
        if isinstance(rec, dict) and (k == _state_key(chat_id, thread_id) or str(k).startswith(prefix)):
            rec["message_id"] = None
            rec["message_ids"] = []
            changed = True
    if changed:
        _save_state(st)

    try:
        from app.services import autoquiz_daily as _aqd
        await _aqd.update_group_config(
            str(int(chat_id)),
            last_alert_message_id=None,
            alert_message_ids=[],
        )
    except Exception:
        pass

    return deleted



async def send_synced_quiz_alert(
    context,
    *,
    chat_id: int,
    group_title: str,
    title: str,
    subject: str | None,
    total_questions: int,
    seconds_per_question: int,
    scheduled_at: datetime,
    message_thread_id: int | None = None,
    chapter: str | None = None,
    subject_chapters: list[tuple[str, list[str]]] | None = None,
    alert_kind: str = "",
    force: bool = False,
    extra_delete_ids: list[int] | None = None,
    dedup_window_seconds: int | None = None,
    use_ai: bool = True,
):
    """Unified, lock-protected, adaptive-dedup, auto-deleting quiz alert sender."""
    bot = getattr(context, "bot", None)
    if bot is None:
        raise RuntimeError("send_synced_quiz_alert: missing context.bot")

    resolved_thread = message_thread_id
    if resolved_thread is None:
        if int(chat_id) == -1003960855529:
            resolved_thread = 24104
        elif int(chat_id) == -1004424008724:
            resolved_thread = 19

    if scheduled_at.tzinfo is None:
        scheduled_ist = scheduled_at.replace(tzinfo=IST)
    else:
        scheduled_ist = scheduled_at.astimezone(IST)

    now_ist = datetime.now(IST)
    rem_sec = max(0.0, (scheduled_ist - now_ist).total_seconds())
    _, auto_label, urgency_phase = get_adaptive_cadence(rem_sec)
    eff_kind = alert_kind.strip() if alert_kind and alert_kind.strip() else auto_label
    eff_dedup = (
        int(dedup_window_seconds)
        if dedup_window_seconds is not None
        else get_adaptive_dedup_seconds(rem_sec)
    )

    clean_title = str(title or "").strip()
    if "AutoQuiz" in clean_title and "sources" in clean_title and clean_title.startswith("🤖 "):
        clean_title = f"{scheduled_ist.strftime('%A')} QUIZ • {scheduled_ist.strftime('%d %b')}"

    sched_slot = scheduled_ist.strftime("%Y-%m-%d %H:%M")

    lock = _slot_lock(int(chat_id), resolved_thread)
    async with lock:
        st = _load_state()
        alerts = st.setdefault("alerts", {})
        key = _state_key(int(chat_id), resolved_thread)
        prev = alerts.get(key) or {}
        now_ts = time.time()

        if not force and prev.get("message_id") and prev.get("scheduled_slot") == sched_slot:
            age = now_ts - float(prev.get("sent_ts", 0) or 0)
            if 0 <= age < eff_dedup:
                logger.info(
                    "Quiz alert deduped for chat=%s thread=%s slot=%s (age=%.0fs < %ds)",
                    chat_id,
                    resolved_thread,
                    sched_slot,
                    age,
                    eff_dedup,
                )
                return None

        await delete_previous_quiz_alerts(
            bot,
            int(chat_id),
            resolved_thread,
            extra_message_ids=extra_delete_ids,
        )

        pairs = normalize_subject_chapters(
            subject=subject,
            chapter=chapter,
            subject_chapters=subject_chapters,
        )
        mot_line = await generate_ai_motivation_line(
            pairs,
            total_questions=int(total_questions),
            urgency_phase=urgency_phase,
            use_ai=use_ai,
        )

        html_text = build_quiz_alert_html(
            group_title=group_title,
            title=clean_title,
            subject=subject,
            total_questions=int(total_questions),
            seconds_per_question=int(seconds_per_question),
            scheduled_ist=scheduled_ist,
            chapter=chapter,
            subject_chapters=pairs,
            motivation_line=mot_line,
            alert_kind=eff_kind,
            now_ist=now_ist,
        )

        kwargs: dict[str, Any] = {
            "chat_id": int(chat_id),
            "text": html_text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if resolved_thread is not None:
            kwargs["message_thread_id"] = int(resolved_thread)
        try:
            from app.services.easy_buttons_pro import build_easy_buttons_markup
            _qa_kb = build_easy_buttons_markup("quiz_alert_card", chat_id=int(chat_id), is_group=True)
            if _qa_kb is not None:
                kwargs["reply_markup"] = _qa_kb
        except Exception:
            pass

        skip_var = None
        skip_token = None
        try:
            from app.handlers.group_ui_studio import _SKIP_RUNTIME_OVERRIDE  # type: ignore

            skip_var = _SKIP_RUNTIME_OVERRIDE
            skip_token = skip_var.set(True)
        except Exception:
            pass

        try:
            sent_message = await bot.send_message(**kwargs)
        finally:
            if skip_var is not None and skip_token is not None:
                try:
                    skip_var.reset(skip_token)
                except Exception:
                    pass

        if sent_message is not None and getattr(sent_message, "message_id", None) is not None:
            try:
                from app.services.easy_buttons_pro import capture_live_group_card
                capture_live_group_card("quiz_alert_card", chat_id=int(chat_id), text=html_text, sent_message=sent_message, reply_markup=kwargs.get("reply_markup"))
            except Exception:
                pass
            st = _load_state()
            _cur_alerts = st.setdefault("alerts", {})
            _cur_alerts[key] = {
                "chat_id": int(chat_id),
                "thread_id": int(resolved_thread) if resolved_thread is not None else None,
                "message_id": int(sent_message.message_id),
                "message_ids": list(dict.fromkeys([int(x) for x in ((_cur_alerts.get(key) or {}).get("message_ids") or []) if x] + [int(sent_message.message_id)])),
                "scheduled_slot": sched_slot,
                "alert_kind": eff_kind,
                "sent_ts": time.time(),
                "sent_at_ist": datetime.now(IST).strftime("%d %b %I:%M %p IST"),
            }
            _save_state(st)

        return sent_message


# ELISHA_LIVE_ALERT_EDIT_V4
async def live_update_existing_quiz_alert(
    context,
    *,
    chat_id: int,
    group_title: str,
    title: str,
    subject: str | None,
    total_questions: int,
    seconds_per_question: int,
    scheduled_at: datetime,
    message_thread_id: int | None = None,
    chapter: str | None = None,
    subject_chapters: list[tuple[str, list[str]]] | None = None,
    known_message_id: int | None = None,
    alert_kind: str = "Live Updated",
    send_if_missing: bool = False,
    use_ai: bool = False,
):
    """Edit the currently active group Quiz Alert IN-PLACE when subjects, chapters,
    time, timer, or question count change — zero group spam, instant live sync!

    If no active alert message exists (or it was deleted) and `send_if_missing=True`,
    posts a fresh synced alert instead.
    """
    bot = getattr(context, "bot", None)
    if bot is None:
        return None

    resolved_thread = message_thread_id
    if resolved_thread is None:
        if int(chat_id) == -1003960855529:
            resolved_thread = 24104
        elif int(chat_id) == -1004424008724:
            resolved_thread = 19

    if scheduled_at.tzinfo is None:
        scheduled_ist = scheduled_at.replace(tzinfo=IST)
    else:
        scheduled_ist = scheduled_at.astimezone(IST)

    clean_title = str(title or "").strip()
    if "AutoQuiz" in clean_title and "sources" in clean_title and clean_title.startswith("🤖 "):
        clean_title = f"{scheduled_ist.strftime('%A')} QUIZ • {scheduled_ist.strftime('%d %b')}"

    sched_slot = scheduled_ist.strftime("%Y-%m-%d %H:%M")

    lock = _slot_lock(int(chat_id), resolved_thread)
    async with lock:
        st = _load_state()
        alerts = st.setdefault("alerts", {})
        key = _state_key(int(chat_id), resolved_thread)
        rec = alerts.get(key) or {}

        msg_id = rec.get("message_id") or known_message_id
        if msg_id:
            try:
                msg_id = int(msg_id)
            except Exception:
                msg_id = None

        if msg_id:
            pairs = normalize_subject_chapters(
                subject=subject,
                chapter=chapter,
                subject_chapters=subject_chapters,
            )
            now_ist = datetime.now(IST)
            rem_sec = max(0.0, (scheduled_ist - now_ist).total_seconds())
            _, _, urgency_phase = get_adaptive_cadence(rem_sec)
            mot_line = await generate_ai_motivation_line(
                pairs,
                total_questions=int(total_questions),
                urgency_phase=urgency_phase,
                use_ai=use_ai,
            )
            html_text = build_quiz_alert_html(
                group_title=group_title,
                title=clean_title,
                subject=subject,
                total_questions=int(total_questions),
                seconds_per_question=int(seconds_per_question),
                scheduled_ist=scheduled_ist,
                chapter=chapter,
                subject_chapters=pairs,
                motivation_line=mot_line,
                alert_kind=alert_kind,
                now_ist=now_ist,
            )

            skip_var = None
            skip_token = None
            try:
                from app.handlers.group_ui_studio import _SKIP_RUNTIME_OVERRIDE  # type: ignore

                skip_var = _SKIP_RUNTIME_OVERRIDE
                skip_token = skip_var.set(True)
            except Exception:
                pass

            try:
                edited = await bot.edit_message_text(
                    chat_id=int(chat_id),
                    message_id=msg_id,
                    text=html_text,
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                )
                alerts[key] = {
                    "chat_id": int(chat_id),
                    "thread_id": int(resolved_thread) if resolved_thread is not None else None,
                    "message_id": msg_id,
                    "scheduled_slot": sched_slot,
                    "alert_kind": alert_kind,
                    "sent_ts": float(rec.get("sent_ts") or time.time()),
                    "sent_at_ist": datetime.now(IST).strftime("%d %b %I:%M %p IST"),
                }
                _save_state(st)
                return edited
            except Exception as exc:
                err_low = str(exc).lower()
                if "message is not modified" in err_low:
                    return True
                logger.info("Live alert edit fallback (chat=%s msg=%s): %s", chat_id, msg_id, exc)
            finally:
                if skip_var is not None and skip_token is not None:
                    try:
                        skip_var.reset(skip_token)
                    except Exception:
                        pass

    if send_if_missing:
        return await send_synced_quiz_alert(
            context,
            chat_id=chat_id,
            group_title=group_title,
            title=clean_title,
            subject=subject,
            total_questions=total_questions,
            seconds_per_question=seconds_per_question,
            scheduled_at=scheduled_at,
            message_thread_id=resolved_thread,
            chapter=chapter,
            subject_chapters=subject_chapters,
            alert_kind=alert_kind,
            force=True,
            use_ai=use_ai,
        )
    return None
