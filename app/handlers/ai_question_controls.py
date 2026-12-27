from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import os
import json
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes, CommandHandler, CallbackQueryHandler
from sqlalchemy import text

from app.db.session import SessionLocal
from app.handlers.api_keys import OWNER_ID
from app.neet_chapters import NEET_CHAPTERS_BY_SUBJECT

logger = logging.getLogger(__name__)

CREATE_SETTINGS_SQL = """
CREATE TABLE IF NOT EXISTS ai_question_control (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    enabled INTEGER NOT NULL DEFAULT 0,
    daily_target INTEGER NOT NULL DEFAULT 500,
    selected_subjects_json TEXT NOT NULL DEFAULT '[]',
    last_run_date TEXT,
    last_enqueued_count INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""


def _all_subjects() -> list[str]:
    return list(NEET_CHAPTERS_BY_SUBJECT.keys())


def _parse_selected_chapters(raw) -> dict[str, list[str]]:
    try:
        data = json.loads(raw or "{}")
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    out: dict[str, list[str]] = {}
    for subj, chs in data.items():
        if subj not in NEET_CHAPTERS_BY_SUBJECT or not isinstance(chs, list):
            continue
        valid_set = set(NEET_CHAPTERS_BY_SUBJECT[subj])
        cleaned = [c for c in dict.fromkeys(chs) if isinstance(c, str) and c in valid_set]
        if cleaned and len(cleaned) < len(NEET_CHAPTERS_BY_SUBJECT[subj]):
            out[subj] = cleaned
    return out


def _effective_chapters(settings: dict, subject: str) -> list[str]:
    all_ch = list(NEET_CHAPTERS_BY_SUBJECT.get(subject, ()))
    if subject not in set(settings.get("selected_subjects") or ()):
        return []
    ch_map = settings.get("selected_chapters") or {}
    custom = ch_map.get(subject)
    if custom:
        valid = set(all_ch)
        res = [c for c in custom if c in valid]
        return res if res else all_ch
    return all_ch


async def _ensure(session):
    await session.execute(text(CREATE_SETTINGS_SQL))
    try:
        cols = {r[1] for r in (await session.execute(text("PRAGMA table_info(ai_question_control)"))).all()}
        if "selected_chapters_json" not in cols:
            await session.execute(text(
                "ALTER TABLE ai_question_control ADD COLUMN selected_chapters_json TEXT NOT NULL DEFAULT '{}'"
            ))
    except Exception:
        pass
    row = (await session.execute(text(
        "SELECT id FROM ai_question_control WHERE id=1"
    ))).first()
    if not row:
        await session.execute(text("""
            INSERT INTO ai_question_control
                (id, enabled, daily_target, selected_subjects_json, selected_chapters_json)
            VALUES (1, 0, 500, :subjects, '{}')
        """), {"subjects": json.dumps(_all_subjects())})


async def _get_settings():
    async with SessionLocal() as session:
        await _ensure(session)
        row = (await session.execute(text("""
            SELECT enabled, daily_target, selected_subjects_json,
                   last_run_date, last_enqueued_count, selected_chapters_json
            FROM ai_question_control WHERE id=1
        """))).first()
        await session.commit()
    selected = []
    try:
        selected = json.loads(row[2] or "[]")
    except Exception:
        selected = []
    selected = [s for s in selected if s in NEET_CHAPTERS_BY_SUBJECT]
    selected_chapters = _parse_selected_chapters(row[5] if len(row) > 5 else "{}")
    return {
        "enabled": bool(row[0]),
        "daily_target": int(row[1] or 500),
        "selected_subjects": selected,
        "selected_chapters": selected_chapters,
        "last_run_date": row[3],
        "last_enqueued_count": int(row[4] or 0),
    }


async def _save_settings(**values):
    async with SessionLocal() as session:
        await _ensure(session)
        sets = []
        params = {}
        for key, value in values.items():
            if key == "selected_subjects":
                key = "selected_subjects_json"
                value = json.dumps(value, ensure_ascii=False)
            elif key == "selected_chapters":
                key = "selected_chapters_json"
                value = json.dumps(value, ensure_ascii=False)
            if key not in {
                "enabled", "daily_target", "selected_subjects_json",
                "selected_chapters_json", "last_run_date", "last_enqueued_count",
            }:
                continue
            sets.append(f"{key} = :{key}")
            params[key] = value
        if sets:
            sets.append("updated_at = CURRENT_TIMESTAMP")
            await session.execute(text(
                "UPDATE ai_question_control SET " + ", ".join(sets) + " WHERE id=1"
            ), params)
        await session.commit()


def _keyboard(settings):
    selected = set(settings["selected_subjects"])
    all_subs = _all_subjects()
    rows = [
        [InlineKeyboardButton(
            "🟢 AUTO GENERATION: ON" if settings["enabled"] else "🔴 AUTO GENERATION: OFF",
            callback_data="aiq:toggle",
        )],
        [InlineKeyboardButton(f"🎯 Daily target: {settings['daily_target']}/subject", callback_data="aiq:noop")],
        [
            InlineKeyboardButton("100", callback_data="aiq:count:100"),
            InlineKeyboardButton("250", callback_data="aiq:count:250"),
            InlineKeyboardButton("500", callback_data="aiq:count:500"),
            InlineKeyboardButton("1000", callback_data="aiq:count:1000"),
        ],
        [
            InlineKeyboardButton("✅ Select all", callback_data="aiq:all"),
            InlineKeyboardButton("🧹 Clear selection", callback_data="aiq:clear"),
        ],
    ]
    for idx, subject in enumerate(all_subs):
        total_ch = len(NEET_CHAPTERS_BY_SUBJECT[subject])
        eff_ch = len(_effective_chapters(settings, subject))
        mark = "✅" if subject in selected else "▫️"
        ch_badge = f"{eff_ch}/{total_ch}" if subject in selected else f"0/{total_ch}"
        rows.append([
            InlineKeyboardButton(f"{mark} {subject} ({ch_badge})", callback_data=f"aiq:subject:{idx}"),
            InlineKeyboardButton("📖 Chapters", callback_data=f"aiq:chmenu:{idx}:0"),
        ])
    rows.append([InlineKeyboardButton("🔄 Refresh", callback_data="aiq:refresh")])
    return InlineKeyboardMarkup(rows)


def _chapter_picker_view(settings: dict, subj_idx: int, page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    import html as _html
    all_subs = _all_subjects()
    subject = all_subs[subj_idx]
    all_ch = list(NEET_CHAPTERS_BY_SUBJECT[subject])
    eff_set = set(_effective_chapters(settings, subject))

    per_page = 8
    total_pages = max(1, (len(all_ch) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    start = page * per_page
    chunk = all_ch[start : start + per_page]

    status_lbl = "All Chapters ✅" if len(eff_set) == len(all_ch) else f"{len(eff_set)}/{len(all_ch)} Selected"
    text_out = (
        f"📖 <b>CHAPTER SELECTOR • {_html.escape(subject)}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 Active: <b>{status_lbl}</b> (Page {page + 1}/{total_pages})\n"
        "<i>Tap chapters to toggle (Select multiple or all):</i>"
    )

    rows = [
        [
            InlineKeyboardButton("✅ All Chapters", callback_data=f"aiq:chall:{subj_idx}:{page}"),
            InlineKeyboardButton("🧹 Clear", callback_data=f"aiq:chclr:{subj_idx}:{page}"),
        ]
    ]
    for offset, ch_name in enumerate(chunk):
        c_idx = start + offset
        mark = "✅" if ch_name in eff_set else "▫️"
        lbl = ch_name if len(ch_name) <= 38 else (ch_name[:36] + "…")
        rows.append([InlineKeyboardButton(f"{mark} {lbl}", callback_data=f"aiq:chtog:{subj_idx}:{c_idx}:{page}")])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"aiq:chmenu:{subj_idx}:{page - 1}"))
    nav.append(InlineKeyboardButton(f"📄 {page + 1}/{total_pages}", callback_data="aiq:noop"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"aiq:chmenu:{subj_idx}:{page + 1}"))
    rows.append(nav)
    rows.append([InlineKeyboardButton("⬅️ Back to /aiquestions", callback_data="aiq:refresh")])
    return text_out, InlineKeyboardMarkup(rows)


def _summary(settings):
    chapters = sum(len(_effective_chapters(settings, s)) for s in settings["selected_subjects"])
    return (
        "<b>ELISHA — AI QUESTION ENGINE</b>\n\n"
        f"Status: <b>{'ON' if settings['enabled'] else 'OFF'}</b>\n"
        f"Daily target: <b>{settings['daily_target']} questions/subject</b>\n"
        f"Selected subjects: <b>{len(settings['selected_subjects'])}/{len(_all_subjects())}</b>\n"
        f"Selected chapters: <b>{chapters}</b>\n"
        "Question mix: NEET + JEE Main style\n"
        "Difficulty: Easy + Medium + Hard\n"
        "Formats: MCQ, Assertion–Reason, Statement, Conceptual, Numerical, Match\n\n"
        "Questions are independently reviewed and duplicates are rejected. "
        "AI verification reduces errors but cannot guarantee 100% accuracy."
    )


async def _safe_edit_aiq(query, text_out: str, reply_markup: InlineKeyboardMarkup) -> None:
    try:
        await query.edit_message_text(text_out, parse_mode="HTML", reply_markup=reply_markup)
    except Exception as exc:
        if "message is not modified" not in str(exc).lower():
            raise




async def ai_questions_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user, chat = update.effective_user, update.effective_chat
    if not query:
        return
    if not user or (not _elisha_is_owner(user.id)) or not chat or chat.type != "private":
        await query.answer("Owner DM only.", show_alert=True)
        return
    await query.answer()
    data = query.data or ""
    settings = await _get_settings()
    all_subs = _all_subjects()

    # Stop background 10s live loop while user is inside chapter picker
    def _pause_live_loop():
        try:
            key = (query.message.chat_id, query.message.message_id)
            t = _AIQ_LIVE_TASKS.pop(key, None)
            if t and not t.done():
                t.cancel()
        except Exception:
            pass

    if data == "aiq:noop":
        return

    # --- CHAPTER PICKER FLOW (MULTIPLE / ALL / CLEAR) ---
    if data.startswith("aiq:chmenu:"):
        parts = data.split(":")
        try:
            s_idx = int(parts[2])
            page = int(parts[3]) if len(parts) > 3 else 0
            _ = all_subs[s_idx]
        except (ValueError, IndexError):
            return
        _pause_live_loop()
        txt, kb = _chapter_picker_view(settings, s_idx, page)
        await _safe_edit_aiq(query, txt, kb)
        return

    if data.startswith("aiq:chall:"):
        parts = data.split(":")
        try:
            s_idx = int(parts[2])
            page = int(parts[3]) if len(parts) > 3 else 0
            subject = all_subs[s_idx]
        except (ValueError, IndexError):
            return
        _pause_live_loop()
        selected = list(settings["selected_subjects"])
        if subject not in selected:
            selected.append(subject)
        ch_map = dict(settings.get("selected_chapters") or {})
        ch_map.pop(subject, None)  # absent = ALL chapters
        await _save_settings(selected_subjects=selected, selected_chapters=ch_map)
        if settings.get("enabled"):
            try:
                from app.services.ai_question_scheduler import trigger_immediate_enqueue
                trigger_immediate_enqueue()
            except Exception:
                pass
        settings = await _get_settings()
        txt, kb = _chapter_picker_view(settings, s_idx, page)
        await _safe_edit_aiq(query, txt, kb)
        return

    if data.startswith("aiq:chclr:"):
        parts = data.split(":")
        try:
            s_idx = int(parts[2])
            page = int(parts[3]) if len(parts) > 3 else 0
            subject = all_subs[s_idx]
        except (ValueError, IndexError):
            return
        _pause_live_loop()
        selected = [s for s in settings["selected_subjects"] if s != subject]
        ch_map = dict(settings.get("selected_chapters") or {})
        ch_map.pop(subject, None)
        await _save_settings(selected_subjects=selected, selected_chapters=ch_map)
        if not selected:
            await _save_settings(enabled=0)
            from app.services.ai_question_scheduler import cancel_pending_auto_jobs
            await cancel_pending_auto_jobs()
        settings = await _get_settings()
        txt, kb = _chapter_picker_view(settings, s_idx, page)
        await _safe_edit_aiq(query, txt, kb)
        return

    if data.startswith("aiq:chtog:"):
        parts = data.split(":")
        try:
            s_idx = int(parts[2])
            c_idx = int(parts[3])
            page = int(parts[4]) if len(parts) > 4 else 0
            subject = all_subs[s_idx]
            all_ch = list(NEET_CHAPTERS_BY_SUBJECT[subject])
            chapter = all_ch[c_idx]
        except (ValueError, IndexError):
            return
        _pause_live_loop()
        selected = list(settings["selected_subjects"])
        ch_map = dict(settings.get("selected_chapters") or {})
        eff = list(_effective_chapters(settings, subject))

        if chapter in eff:
            eff.remove(chapter)
        else:
            eff.append(chapter)

        if not eff:
            if subject in selected:
                selected.remove(subject)
            ch_map.pop(subject, None)
        else:
            if subject not in selected:
                selected.append(subject)
            if len(eff) >= len(all_ch):
                ch_map.pop(subject, None)  # canonical All
            else:
                # Preserve syllabus order
                eff_set = set(eff)
                ch_map[subject] = [c for c in all_ch if c in eff_set]

        await _save_settings(selected_subjects=selected, selected_chapters=ch_map)
        if not selected:
            await _save_settings(enabled=0)
            from app.services.ai_question_scheduler import cancel_pending_auto_jobs
            await cancel_pending_auto_jobs()
        elif settings.get("enabled"):
            try:
                from app.services.ai_question_scheduler import trigger_immediate_enqueue
                trigger_immediate_enqueue()
            except Exception:
                pass
        settings = await _get_settings()
        txt, kb = _chapter_picker_view(settings, s_idx, page)
        await _safe_edit_aiq(query, txt, kb)
        return

    # --- MAIN PANEL ACTIONS ---
    if data == "aiq:toggle":
        new_value = not settings["enabled"]
        if new_value and not settings["selected_subjects"]:
            await _safe_edit_aiq(query, "Select at least one subject first.", _keyboard(settings))
            return
        await _save_settings(enabled=int(new_value))
        if not new_value:
            from app.services.ai_question_scheduler import cancel_pending_auto_jobs
            await cancel_pending_auto_jobs()
        else:
            try:
                from app.services.ai_question_scheduler import trigger_immediate_enqueue
                trigger_immediate_enqueue()
            except Exception:
                pass
    elif data.startswith("aiq:count:"):
        try:
            count = int(data.rsplit(":", 1)[1])
        except ValueError:
            return
        if count not in {100, 250, 500, 1000}:
            return
        await _save_settings(daily_target=count)
    elif data == "aiq:all":
        await _save_settings(selected_subjects=_all_subjects(), selected_chapters={})
    elif data == "aiq:clear":
        await _save_settings(selected_subjects=[], selected_chapters={}, enabled=0)
        from app.services.ai_question_scheduler import cancel_pending_auto_jobs
        await cancel_pending_auto_jobs()
    elif data.startswith("aiq:subject:"):
        try:
            index = int(data.rsplit(":", 1)[1])
            subject = all_subs[index]
        except (ValueError, IndexError):
            return
        selected = list(settings["selected_subjects"])
        ch_map = dict(settings.get("selected_chapters") or {})
        if subject in selected:
            selected.remove(subject)
            ch_map.pop(subject, None)
        else:
            selected.append(subject)
        await _save_settings(selected_subjects=selected, selected_chapters=ch_map)
        if not selected:
            await _save_settings(enabled=0)
            from app.services.ai_question_scheduler import cancel_pending_auto_jobs
            await cancel_pending_auto_jobs()
        elif settings.get("enabled"):
            try:
                from app.services.ai_question_scheduler import trigger_immediate_enqueue
                trigger_immediate_enqueue()
            except Exception:
                pass
    elif data not in {"aiq:refresh", "aiq:subjects"}:
        return

    settings = await _get_settings()
    header = await _aiq_top_live_header(settings)
    await _safe_edit_aiq(query, header + _summary(settings), _keyboard(settings))
    try:
        _aiq_schedule_live(context.bot, query.message, settings)
    except Exception:
        pass
















def register_ai_question_controls(application):
    application.add_handler(CommandHandler("aiquestions", ai_questions_command))
    application.add_handler(CallbackQueryHandler(ai_questions_callback, pattern=r"^aiq:"), group=-5)


# AIQ_TOP_LIVE_BAR_V1
_AIQ_LIVE_TASKS = {}

def _aiq_bar(cur: int, tot: int, width: int = 10) -> str:
    tot = max(1, int(tot or 0))
    cur = max(0, min(tot, int(cur or 0)))
    done = int(round((cur / tot) * width))
    return "█" * done + "░" * (width - done)

def _aiq_groq_status() -> str:
    import importlib, os
    found = False
    for mod_name in ("app.handlers.api_keys", "app.services.ai_question_engine", "app.services.ai_generation_runner"):
        try:
            m = importlib.import_module(mod_name)
        except Exception:
            continue
        for fn_name in ("has_groq_key", "get_groq_keys", "available_groq_keys"):
            fn = getattr(m, fn_name, None)
            if callable(fn):
                try:
                    r = fn()
                    if bool(r):
                        found = True
                except Exception:
                    pass
        for attr in ("GROQ_API_KEY", "GROQ_KEYS", "API_KEYS"):
            v = getattr(m, attr, None)
            if isinstance(v, str) and v.strip():
                found = True
            elif isinstance(v, (list, tuple, set)) and len(v) > 0:
                found = True
    if not found:
        for env_k in ("GROQ_API_KEY", "GROQ_API_KEYS"):
            if os.environ.get(env_k, "").strip():
                found = True
                break
    return "🟢 AVAILABLE" if found else "🔴 MISSING"

async def _aiq_generated_today(settings: dict) -> int:
    try:
        from app.services.library_generation_dashboard import get_unified_ai_status
        st = await get_unified_ai_status()
        return max(0, int(st.get("daily_accepted") or 0))
    except Exception:
        return 0


async def _aiq_top_live_header(settings: dict) -> str:
    import html as _html
    try:
        from app.services.library_generation_dashboard import get_unified_ai_status
        st = await get_unified_ai_status()
        is_on = bool(settings.get("enabled"))
        per_subj = max(1, int(settings.get("daily_target") or st.get("per_subject_target") or 500))
        target = max(1, int(st.get("daily_target") or per_subj))
        done = max(0, int(st.get("daily_accepted") or 0))
        bar_done = max(0, int(st.get("daily_bar_done", done)))
        done_all = max(0, int(st.get("daily_accepted_all", done)))
        rem = max(0, int(st.get("daily_remaining", max(0, target - done))))
        bar = _aiq_bar(bar_done, target, 10)
        pct = min(100, int(round((bar_done / target) * 100)))
        st_txt = "🟢 ON (24×7)" if is_on else "🔴 OFF"
        w_txt = "🟢 Active" if st.get("worker_running") else "🔴 Off"
        g_txt = "🟢 Ready" if st.get("groq_available") else "🔴 Missing"
        running = int(st.get("jobs", {}).get("running", {}).get("count", 0))
        queued = int(st.get("jobs", {}).get("queued", {}).get("count", 0))

        # Instant nudge: if owner just selected a new subject with remaining quota, start immediately!
        if is_on and rem > 0 and running == 0 and queued == 0 and st.get("selected_subjects"):
            try:
                from app.services.ai_question_scheduler import trigger_immediate_enqueue
                trigger_immediate_enqueue()
            except Exception:
                pass

        cur = st.get("current")
        if cur:
            jid, subj, chap, jtgt, jacc = cur
            active_line = f"⚡ Active: <b>#{jid}</b> {_html.escape(str(subj))} ({int(jacc or 0)}/{int(jtgt or 0)})\n"
        elif is_on and not st.get("selected_subjects"):
            active_line = "⚡ Active: <b>⚠️ Select at least 1 subject below</b>\n"
        elif is_on and rem == 0:
            active_line = "⚡ Active: <b>✅ Selected subject(s) target done! Select new subject to continue.</b>\n"
        elif is_on and queued > 0:
            active_line = f"⚡ Active: ⏳ Starting queued batch ({queued} jobs)...\n"
        elif is_on:
            active_line = "⚡ Active: 🔄 Auto-queueing next batch...\n"
        else:
            active_line = "⚡ Active: Idle (OFF)\n"

        # Compact per-subject today summary (keeps completed subjects visible!)
        sp_lines = []
        for sp in (st.get("subject_progress") or []):
            s_lbl = _html.escape(str(sp["subject"]))
            icon = "✅" if sp["remaining"] == 0 else ("▶️" if sp["selected"] else "⏸")
            sp_lines.append(f"  {icon} {s_lbl}: <b>{int(sp['accepted'])}/{int(sp['target'])}</b>")
        sp_block = ("📋 Today (per subject):\n" + "\n".join(sp_lines) + "\n") if sp_lines else ""
        if done_all > done:
            sp_block += f"  ∑ All Subjects Today: <b>{done_all}</b>\n"

        now_ist = str(st.get("now_ist") or "")
        live_line = f"🔄 Live: <b>10s</b> • <i>{now_ist}</i>\n" if is_on else f"🕒 <i>{now_ist}</i>\n"
        return (
            f"📡 <b>LIVE: {st_txt}</b>\n"
            f"⚙️ Worker: {w_txt} • Groq: {g_txt}\n"
            f"📊 Active: <b>{done}</b> / Target: <b>{target}</b> <i>({per_subj}/subj • Left: {rem})</i>\n"
            f"<code>[{bar}]</code> <b>{pct}%</b>  |  ▶️ {running} • ⏳ {queued}\n"
            f"{sp_block}"
            f"{active_line}"
            f"{live_line}"
            "━━━━━━━━━━━━━━━━━━━━\n"
        )
    except Exception:
        is_on = bool(settings.get("enabled"))
        target = max(1, int(settings.get("daily_target") or 500))
        done = await _aiq_generated_today(settings)
        rem = max(0, target - done)
        bar = _aiq_bar(done, target, 10)
        st_txt = "🟢 ON" if is_on else "🔴 OFF"
        groq_txt = _aiq_groq_status()
        live_line = "🔄 Live: <b>10s</b>\n" if is_on else ""
        return (
            f"📡 <b>LIVE: {st_txt}</b> • Groq: {groq_txt}\n"
            f"Generated: <b>{done}</b> / Target: <b>{target}</b> (Left: <b>{rem}</b>)\n"
            f"[{bar}] <b>{min(100, int((done / target) * 100))}%</b>\n"
            f"{live_line}"
            "━━━━━━━━━━━━━━━━━━━━\n"
        )


async def _aiq_live_loop(bot, chat_id: int, message_id: int, key: tuple):
    import asyncio
    try:
        for _ in range(180):
            await asyncio.sleep(10)
            st = await _get_settings()
            if not st.get("enabled"):
                break
            header = await _aiq_top_live_header(st)
            full_text = header + _summary(st)
            try:
                await bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=message_id,
                    text=full_text,
                    parse_mode="HTML",
                    reply_markup=_keyboard(st),
                )
            except Exception as exc:
                err_low = str(exc).lower()
                if "message is not modified" in err_low:
                    continue
                if "message to edit not found" in err_low or "chat not found" in err_low:
                    break
                continue
    except asyncio.CancelledError:
        return
    finally:
        _AIQ_LIVE_TASKS.pop(key, None)


def _aiq_schedule_live(bot, sent_msg, settings: dict):
    import asyncio
    if bool(settings.get("enabled")):
        try:
            from app.services.ai_question_scheduler import trigger_immediate_enqueue
            trigger_immediate_enqueue()
        except Exception:
            pass
    if not sent_msg:
        return
    key = (sent_msg.chat_id, sent_msg.message_id)
    old = _AIQ_LIVE_TASKS.pop(key, None)
    if old and not old.done():
        old.cancel()
    if bool(settings.get("enabled")):
        _AIQ_LIVE_TASKS[key] = asyncio.create_task(
            _aiq_live_loop(bot, sent_msg.chat_id, sent_msg.message_id, key)
        )



# AIQ_TOP_LIVE_HOOK_V1

async def ai_questions_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user, chat = update.effective_user, update.effective_chat
    if not user or (not _elisha_is_owner(user.id)) or not chat or chat.type != "private":
        return
    settings = await _get_settings()
    header = await _aiq_top_live_header(settings)
    sent = await update.effective_message.reply_text(
        header + _summary(settings),
        parse_mode="HTML",
        reply_markup=_keyboard(settings),
    )
    _aiq_schedule_live(context.bot, sent, settings)


# QB_AUDIT_LIVE_PANEL_V1
import asyncio as _qba_asyncio
import html as _qba_html
import signal as _qba_signal
import sqlite3 as _qba_sqlite3
import subprocess as _qba_subprocess
import sys as _qba_sys
from datetime import datetime as _qba_dt, timezone as _qba_tz
from pathlib import Path as _qba_Path

_QBA_ROOT = _qba_Path(__file__).resolve().parents[2]
_QBA_DB = _QBA_ROOT / "quiz_bot.db"
_QBA_SCRIPT = _QBA_ROOT / "qb_auto_audit.py"
_QBA_LOG = _QBA_ROOT / "qb_audit.log"
_QBA_FIX_LOG = _QBA_ROOT / "qb_audit_batches" / "autofix_log.jsonl"
_QBA_CFG = _QBA_ROOT / "qb_audit_batches" / "audit_config.json"
_QBA_LIVE_TASKS: dict[tuple[int, int], _qba_asyncio.Task] = {}

_QBA_MODES = [
    ("cf_gemini", "☁️ CF → 🔵 Gemini"),
    ("gemini_cf", "🔵 Gemini → ☁️ CF"),
    ("gemini_only", "🔵 Gemini Only"),
    ("cf_only", "☁️ CF Only"),
]


def _qba_get_mode() -> str:
    try:
        if _QBA_CFG.exists():
            data = json.loads(_QBA_CFG.read_text(encoding="utf-8"))
            m = str(data.get("mode") or "").strip().lower()
            if any(m == k for k, _ in _QBA_MODES):
                return m
    except Exception:
        pass
    return "cf_gemini"


def _qba_cycle_mode() -> str:
    cur = _qba_get_mode()
    keys = [k for k, _ in _QBA_MODES]
    nxt = keys[(keys.index(cur) + 1) % len(keys)] if cur in keys else "cf_gemini"
    _QBA_CFG.parent.mkdir(parents=True, exist_ok=True)
    _QBA_CFG.write_text(json.dumps({"mode": nxt}), encoding="utf-8")
    return nxt


def _qba_mode_label(mode: str) -> str:
    for k, lbl in _QBA_MODES:
        if k == mode:
            return lbl
    return "☁️ CF → 🔵 Gemini"


def _qba_is_owner(user_id: int | None) -> bool:
    if user_id is None:
        return False
    try:
        if isinstance(OWNER_ID, (list, tuple, set)):
            return int(user_id) in {int(x) for x in OWNER_ID}
        return _elisha_is_owner(user_id)
    except Exception:
        return _elisha_is_owner(user_id)


def _qba_get_pids() -> list[int]:
    # QGATE_LIVE_DM_V2: Detect running qb_quarantine_gate.py worker PIDs
    from pathlib import Path as _P
    pids: set[int] = set()
    my_pid = os.getpid()
    proc_dir = _P("/proc")
    if proc_dir.exists():
        for entry in proc_dir.iterdir():
            if not entry.name.isdigit():
                continue
            pid = int(entry.name)
            if pid == my_pid:
                continue
            try:
                cmd = (entry / "cmdline").read_bytes().decode("utf-8", "ignore")
                if "qb_quarantine_gate.py" in cmd:
                    pids.add(pid)
            except Exception:
                pass
    pid_file = _P(__file__).resolve().parents[2] / "data" / "qgate.pid"
    if pid_file.exists():
        try:
            raw_pid = pid_file.read_text(encoding="utf-8").strip()
            if raw_pid.isdigit():
                pid = int(raw_pid)
                os.kill(pid, 0)
                pids.add(pid)
        except Exception:
            pass
    return sorted(pids)


def _qba_make_bar(done: int, total: int, width: int = 14) -> str:
    total = max(1, int(total))
    done = max(0, min(total, int(done)))
    filled = int(round((done / total) * width))
    return "█" * filled + "░" * (width - filled)


def _qba_gemini_info() -> tuple[int, str]:
    try:
        from app.services import gemini_ai as _gai
        cnt = len(_gai.get_all_gemini_key_entries())
        mdl = getattr(_gai, "_LAST_WORKING_MODEL", None) or getattr(_gai, "GEMINI_MODEL", "gemini-3.5-flash-lite")
        return cnt, str(mdl)
    except Exception:
        return 0, "unavailable"


def _qba_collect_stats() -> dict:
    # QGATE_LIVE_DM_V2: Collect live Zero-Error Quarantine Gate telemetry
    import sqlite3 as _sq
    from datetime import datetime as _dt, timezone as _tz
    from pathlib import Path as _P

    root_dir = _P(__file__).resolve().parents[2]
    db_path = root_dir / "quiz_bot.db"
    log_path = root_dir / "qb_quarantine_gate.log"

    pids = _qba_get_pids()
    promoted = rejected = pending = bank_total = inv_total = 0
    speed_qpm = 0.0
    subjects: list[tuple[str, int]] = []

    if db_path.exists():
        conn = _sq.connect(f"file:{db_path.resolve()}?mode=ro", uri=True, timeout=5.0)
        try:
            cur = conn.cursor()
            bank_total = int(cur.execute("SELECT COUNT(*) FROM question_bank").fetchone()[0])
            has_q = cur.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='quarantine_question_bank'"
            ).fetchone()
            if has_q:
                for st, cnt in cur.execute(
                    "SELECT status, COUNT(*) FROM quarantine_question_bank GROUP BY status"
                ).fetchall():
                    if st == "promoted":
                        promoted = int(cnt)
                    elif st == "rejected_permanent":
                        rejected = int(cnt)
                    elif st == "quarantined":
                        pending = int(cnt)

                recent_ts = [
                    r[0]
                    for r in cur.execute(
                        "SELECT updated_at FROM quarantine_question_bank "
                        "WHERE status IN ('promoted', 'rejected_permanent') "
                        "ORDER BY updated_at DESC LIMIT 80"
                    ).fetchall()
                    if r and r[0]
                ]
                now_utc = _dt.now(_tz.utc)
                window_hits = []
                for ts in recent_ts:
                    try:
                        dt = _dt.fromisoformat(str(ts).replace("Z", "+00:00"))
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=_tz.utc)
                        age = (now_utc - dt).total_seconds()
                        if 0 <= age <= 600:
                            window_hits.append(dt)
                    except Exception:
                        pass
                if len(window_hits) >= 2:
                    span_min = max((max(window_hits) - min(window_hits)).total_seconds() / 60.0, 0.25)
                    speed_qpm = len(window_hits) / span_min
                elif len(window_hits) == 1:
                    speed_qpm = 2.0

            has_inv = cur.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='invalid_question_archive'"
            ).fetchone()
            if has_inv:
                inv_total = int(cur.execute("SELECT COUNT(*) FROM invalid_question_archive").fetchone()[0])

            subjects = [
                (str(s or "Unknown"), int(c))
                for s, c in cur.execute(
                    "SELECT subject, COUNT(*) FROM question_bank GROUP BY subject ORDER BY COUNT(*) DESC"
                ).fetchall()
            ]
        finally:
            conn.close()

    last_log = ""
    if log_path.exists():
        try:
            lines = [ln.strip() for ln in log_path.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
            if lines:
                last_log = lines[-1][:130]
        except Exception:
            pass

    done_total = promoted + rejected
    scope_total = done_total + pending
    pct = (done_total / scope_total * 100.0) if scope_total > 0 else 100.0
    eta_text = "—"
    if pids and pending > 0 and speed_qpm > 0.1:
        mins = int(round(pending / speed_qpm))
        if mins >= 1440:
            eta_text = f"~{mins // 1440}d {(mins % 1440) // 60}h"
        elif mins >= 60:
            eta_text = f"~{mins // 60}h {mins % 60}m"
        else:
            eta_text = f"~{max(1, mins)}m"

    return {
        "pids": pids,
        "running": bool(pids),
        "kept": promoted,
        "fixed": 0,
        "dropped": rejected,
        "promoted": promoted,
        "rejected": rejected,
        "pending": pending,
        "bank_total": bank_total,
        "inv_total": inv_total,
        "done_total": done_total,
        "scope_total": scope_total,
        "pct": pct,
        "speed_qpm": speed_qpm,
        "eta": eta_text,
        "last_log": last_log,
        "subjects": subjects,
    }


def _qba_render_panel(stats: dict, live_on: bool) -> tuple[str, InlineKeyboardMarkup]:
    import html as _h
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo as _ZI

    bar = _qba_make_bar(stats["done_total"], stats["scope_total"], width=16)
    if stats["running"]:
        pid_str = ", ".join(str(x) for x in stats["pids"])
        status_line = f"🟢 <b>Running</b> (PID <code>{pid_str}</code>)"
    elif stats["pending"] == 0 and stats["done_total"] > 0:
        status_line = "🏁 <b>All Verified! (Watching Mode OFF)</b>"
    else:
        status_line = "🔴 <b>Stopped</b>"

    speed_line = (
        f"⚡ Speed: <b>{stats['speed_qpm']:.1f} Q/min</b> | ETA: <b>{stats['eta']}</b>"
        if stats["running"] and stats["speed_qpm"] > 0
        else ("⚡ Speed: <b>Warming up...</b>" if stats["running"] else "⚡ Speed: <b>—</b>")
    )
    live_badge = "🟢 ON (8s)" if live_on else "⚪ OFF"
    now_ist = _dt.now(_ZI("Asia/Kolkata")).strftime("%I:%M:%S %p IST")

    text_lines = [
        "🛡️ <b>ZERO-ERROR QUARANTINE GATE (LIVE)</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"{status_line}",
        f"<code>[{bar}] {stats['pct']:.2f}%</code>",
        f"📊 Checked: <b>{stats['done_total']:,} / {stats['scope_total']:,}</b>",
        "",
        f"✅ <b>Live Verified Bank:</b> <b>{stats['bank_total']:,}</b> (Promoted: {stats['promoted']:,})",
        f"⏳ <b>Quarantine Pending:</b> <b>{stats['pending']:,}</b>",
        f"🗑️ <b>Rejected (Archived):</b> <b>{stats['rejected']:,}</b> (Total Archive: {stats.get('inv_total', 0):,})",
        "",
        "🔒 <i>Gate Rule: Pass 1 (Blind) == Pass 2 (Cross-Provider) + 300+ char Why Correct &amp; Why Wrong</i>",
        speed_line,
        f"📡 Live Auto-Refresh: <b>{live_badge}</b> | <code>{now_ist}</code>",
    ]
    if stats.get("last_log"):
        text_lines.append(f"\n📝 <code>{_h.escape(str(stats['last_log']))}</code>")

    row1 = [
        InlineKeyboardButton("🔄 Refresh", callback_data="qbaudit:refresh"),
        InlineKeyboardButton(
            "⏸️ Live OFF" if live_on else "⚡ Live ON",
            callback_data="qbaudit:live_off" if live_on else "qbaudit:live_on",
        ),
    ]
    row2 = [
        InlineKeyboardButton(
            "⏹️ Stop Gate" if stats["running"] else "▶️ Start Gate",
            callback_data="qbaudit:stop" if stats["running"] else "qbaudit:start",
        ),
        InlineKeyboardButton("📚 Subjects", callback_data="qbaudit:subjects"),
    ]
    row3 = [
        InlineKeyboardButton("📄 Recent Activity", callback_data="qbaudit:recent"),
        InlineKeyboardButton("✖️ Close", callback_data="qbaudit:close"),
    ]
    return "\n".join(text_lines), InlineKeyboardMarkup([row1, row2, row3])


def _qba_stop_live_task(chat_id: int, message_id: int) -> None:
    task = _QBA_LIVE_TASKS.pop((chat_id, message_id), None)
    if task and not task.done():
        task.cancel()


def _qba_start_live_task(bot, chat_id: int, message_id: int) -> None:
    _qba_stop_live_task(chat_id, message_id)

    async def _runner():
        last_text = ""
        try:
            for _ in range(75):
                await _qba_asyncio.sleep(8)
                stats = await _qba_asyncio.to_thread(_qba_collect_stats)
                is_done = (not stats["running"]) and stats["pending"] == 0
                txt, kb = _qba_render_panel(stats, live_on=not is_done)
                if txt != last_text:
                    try:
                        await bot.edit_message_text(
                            chat_id=chat_id,
                            message_id=message_id,
                            text=txt,
                            reply_markup=kb,
                            parse_mode="HTML",
                        )
                        last_text = txt
                    except Exception as exc:
                        if "not modified" not in str(exc).lower():
                            break
                if is_done:
                    break
        except _qba_asyncio.CancelledError:
            pass
        finally:
            _QBA_LIVE_TASKS.pop((chat_id, message_id), None)

    _QBA_LIVE_TASKS[(chat_id, message_id)] = _qba_asyncio.create_task(_runner())


def _qba_start_process() -> str:
    import subprocess as _sp
    import sys as _sys
    from pathlib import Path as _P

    if _qba_get_pids():
        return "🟢 Gate already running!"
    root_dir = _P(__file__).resolve().parents[2]
    script = root_dir / "qb_quarantine_gate.py"
    if not script.exists():
        return "❌ qb_quarantine_gate.py not found."
    log_path = root_dir / "qb_quarantine_gate.log"
    pid_file = root_dir / "data" / "qgate.pid"
    pid_file.parent.mkdir(parents=True, exist_ok=True)
    is_render = os.environ.get("ELISHA_RENDER_MANAGED") == "1" or bool(os.environ.get("RENDER"))
    w_cnt = "2" if is_render else "4"
    b_cnt = "10" if is_render else "20"
    with open(str(log_path), "a", encoding="utf-8") as log_f:
        proc = _sp.Popen(
            [_sys.executable, "-O", str(script), "run", "--workers", w_cnt, "--batch", b_cnt, "--chunk", "5", "--watch"],
            cwd=str(root_dir),
            stdout=log_f,
            stderr=_sp.STDOUT,
            start_new_session=True,
        )
    try:
        pid_file.write_text(str(proc.pid), encoding="utf-8")
    except Exception:
        pass
    return f"🚀 Started Quarantine Gate (PID {proc.pid})" 


def _qba_stop_process() -> str:
    import signal as _sig
    from pathlib import Path as _P

    pids = _qba_get_pids()
    pid_file = _P(__file__).resolve().parents[2] / "data" / "qgate.pid"
    if not pids:
        try:
            pid_file.unlink(missing_ok=True)
        except Exception:
            pass
        return "ℹ️ Already stopped."
    for pid in pids:
        try:
            os.kill(pid, _sig.SIGTERM)
        except Exception:
            pass
    try:
        pid_file.unlink(missing_ok=True)
    except Exception:
        pass
    return f"🛑 Stopped PID(s): {', '.join(str(p) for p in pids)}" 


def _qba_recent_fixes_text() -> str:
    import html as _h
    import sqlite3 as _sq
    from pathlib import Path as _P

    db_path = _P(__file__).resolve().parents[2] / "quiz_bot.db"
    if not db_path.exists():
        return "DB nahi mila."
    conn = _sq.connect(f"file:{db_path.resolve()}?mode=ro", uri=True, timeout=5.0)
    try:
        rows = conn.execute(
            "SELECT id, subject, status, correct_option, edited_correct_option, "
            "LENGTH(COALESCE(edited_explanation, '')), failure_reason, verifier_notes "
            "FROM quarantine_question_bank "
            "WHERE status IN ('promoted', 'rejected_permanent') "
            "ORDER BY updated_at DESC LIMIT 7"
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return "⏳ Abhi tak koi question promote ya reject nahi hua — thodi der mein Refresh dabao!"

    out = ["📄 <b>Last 7 Quarantine Gate Decisions</b>", "━━━━━━━━━━━━━━━━━━━━"]
    for qid, subj, st, old_a, new_a, exp_len, fail_r, notes in rows:
        s_esc = _h.escape(str(subj or "NEET"))
        if st == "promoted":
            arrow = f"{old_a}→<b>{new_a}</b>" if (old_a and new_a and old_a != new_a) else f"<b>{new_a or old_a}</b>"
            out.append(f"✅ <b>#{qid}</b> [{s_esc}] Ans: {arrow} · Exp: <code>{int(exp_len or 0)} chars</code>")
        else:
            rsn = _h.escape(str(fail_r or notes or "rejected")[:95])
            out.append(f"🗑️ <b>#{qid}</b> [{s_esc}] <i>{rsn}</i>")
    return "\n".join(out)


async def qb_audit_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat
    uid = user.id if user else None
    allowed = _qba_is_owner(uid)
    if not allowed and uid is not None:
        try:
            from app.config.owners import is_owner as _cfg_is_owner
            allowed = bool(_cfg_is_owner(uid))
        except Exception:
            pass
    if not allowed:
        return
    if chat and chat.type != "private":
        await update.effective_message.reply_text("🔒 DM mein /qbaudit bhejo live Quarantine Gate dashboard dekhne ke liye.")
        return

    stats = await _qba_asyncio.to_thread(_qba_collect_stats)
    live_on = stats["running"]
    txt, kb = _qba_render_panel(stats, live_on=live_on)
    msg = await update.effective_message.reply_text(txt, reply_markup=kb, parse_mode="HTML")
    if live_on:
        _qba_start_live_task(context.bot, msg.chat_id, msg.message_id)


async def qb_audit_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    uid = q.from_user.id if (q and q.from_user) else None
    allowed = _qba_is_owner(uid)
    if not allowed and uid is not None:
        try:
            from app.config.owners import is_owner as _cfg_is_owner
            allowed = bool(_cfg_is_owner(uid))
        except Exception:
            pass
    if not q or not allowed:
        if q:
            await q.answer("Owner only.", show_alert=True)
        return

    action = (q.data or "").split(":", 1)[1] if ":" in (q.data or "") else "refresh"
    chat_id = q.message.chat_id
    msg_id = q.message.message_id

    if action == "close":
        _qba_stop_live_task(chat_id, msg_id)
        await q.answer("Closed")
        try:
            await q.message.delete()
        except Exception:
            pass
        return

    if action == "recent":
        await q.answer()
        txt = await _qba_asyncio.to_thread(_qba_recent_fixes_text)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Live Bar", callback_data="qbaudit:refresh")]])
        _qba_stop_live_task(chat_id, msg_id)
        try:
            await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        except Exception:
            pass
        return

    if action in ("subjects", "mode"):
        import html as _h
        await q.answer()
        stats = await _qba_asyncio.to_thread(_qba_collect_stats)
        lines = [
            "📚 <b>Live Verified question_bank by Subject</b>",
            "━━━━━━━━━━━━━━━━━━━━",
        ]
        if stats.get("subjects"):
            for s, c in stats["subjects"]:
                lines.append(f"• <b>{_h.escape(s)}:</b> {c:,}")
            lines.append(f"\n🏦 <b>Total Live Verified:</b> <b>{stats['bank_total']:,}</b>")
        else:
            lines.append("⏳ Abhi pehle verified questions promote ho rahe hain — kuch seconds baad check karo!")
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Live Bar", callback_data="qbaudit:refresh")]])
        _qba_stop_live_task(chat_id, msg_id)
        try:
            await q.edit_message_text("\n".join(lines), reply_markup=kb, parse_mode="HTML")
        except Exception:
            pass
        return

    if action == "start":
        msg = await _qba_asyncio.to_thread(_qba_start_process)
        await q.answer(msg)
        await _qba_asyncio.sleep(1.0)
        stats = await _qba_asyncio.to_thread(_qba_collect_stats)
        txt, kb = _qba_render_panel(stats, live_on=True)
        try:
            await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        except Exception:
            pass
        _qba_start_live_task(context.bot, chat_id, msg_id)
        return

    if action == "stop":
        msg = await _qba_asyncio.to_thread(_qba_stop_process)
        _qba_stop_live_task(chat_id, msg_id)
        await q.answer(msg)
        await _qba_asyncio.sleep(0.8)
        stats = await _qba_asyncio.to_thread(_qba_collect_stats)
        txt, kb = _qba_render_panel(stats, live_on=False)
        try:
            await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        except Exception:
            pass
        return

    if action == "live_on":
        await q.answer("⚡ Live bar ON (8s)")
        stats = await _qba_asyncio.to_thread(_qba_collect_stats)
        txt, kb = _qba_render_panel(stats, live_on=True)
        try:
            await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        except Exception:
            pass
        _qba_start_live_task(context.bot, chat_id, msg_id)
        return

    if action == "live_off":
        _qba_stop_live_task(chat_id, msg_id)
        await q.answer("⏸️ Live bar OFF")
        stats = await _qba_asyncio.to_thread(_qba_collect_stats)
        txt, kb = _qba_render_panel(stats, live_on=False)
        try:
            await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        except Exception:
            pass
        return

    await q.answer("🔄 Refreshed")
    live_on = (chat_id, msg_id) in _QBA_LIVE_TASKS
    stats = await _qba_asyncio.to_thread(_qba_collect_stats)
    txt, kb = _qba_render_panel(stats, live_on=live_on)
    try:
        await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
    except Exception:
        pass


_ORIG_REGISTER_AI_QUESTION_CONTROLS_QBA = register_ai_question_controls


def register_ai_question_controls(application):
    _ORIG_REGISTER_AI_QUESTION_CONTROLS_QBA(application)
    application.add_handler(CommandHandler("qbaudit", qb_audit_command))
    application.add_handler(CommandHandler("qgate", qb_audit_command))
    application.add_handler(CallbackQueryHandler(qb_audit_callback, pattern=r"^qbaudit:"), group=-5)
