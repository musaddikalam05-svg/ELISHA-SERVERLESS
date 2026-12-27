"""All-Day Quiz: owner selects Question Library chapters in DM, then binds a Forum Topic with /setalldayquiz."""
from __future__ import annotations
import os
import asyncio, json, logging, random, tempfile
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from html import escape
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import TelegramError, Forbidden
from telegram.ext import ContextTypes
from sqlalchemy import text
from app.db.session import SessionLocal
from app.services.points_wallet import apply_wallet_delta
from app.services.gemini_ai import ask_gemini
from app.services.poll_option_photo_service import build_poll_options
from app.handlers.library_quiz import OWNER_IDS  # Reuse the bot's existing library-owner access rules.
from app.utils.question_type_detector import needs_question_message, POLL_HINT

log = logging.getLogger(__name__)
INTERVAL_SECONDS = 900
ALL_DAY_TIMEZONE = ZoneInfo("Asia/Kolkata")
DEADLINE_HOUR = 3
DEADLINE_MINUTE = 30

# One runner per config in this process. The database remains the source of truth
# across restarts; this set only prevents duplicate local tasks.
_RUNNING_CONFIGS: set[int] = set()
_RUNNING_TASKS: dict[int, asyncio.Task] = {}
_ALL_DAY_EXPLANATION_LOCKS: dict[int, asyncio.Lock] = {}
_DEADLINE_TASKS: dict[int, asyncio.Task] = {}

def _next_all_day_deadline(now=None):
    now = now or datetime.now(ALL_DAY_TIMEZONE)
    target = now.replace(hour=DEADLINE_HOUR, minute=DEADLINE_MINUTE, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target

def _deadline_reached(value):
    if not value:
        return False
    try:
        deadline = datetime.fromisoformat(str(value))
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=ALL_DAY_TIMEZONE)
        return datetime.now(ALL_DAY_TIMEZONE) >= deadline.astimezone(ALL_DAY_TIMEZONE)
    except (TypeError, ValueError):
        log.exception("Invalid All-Day Quiz deadline: %r", value)
        return False

async def _watch_deadline(bot, config_id):
    current = asyncio.current_task()
    try:
        while True:
            async with SessionLocal() as s:
                await ensure_schema(s)
                r = await s.execute(text("SELECT status,send_state,deadline_at FROM all_day_quiz_configs WHERE id=:i"), {"i": config_id})
                row = r.first()
            if not row or row[0] in ("finished", "uncertain"):
                return
            if _deadline_reached(row[2]):
                if row[1] == "sending":
                    await asyncio.sleep(2)
                    continue
                async with SessionLocal() as s:
                    await ensure_schema(s)
                    await s.execute(text("UPDATE all_day_quiz_configs SET active=1,status='finishing' WHERE id=:i AND status IN ('running','paused','finishing') AND send_state='ready'"), {"i": config_id})
                    await s.commit()
                task = _RUNNING_TASKS.get(config_id)
                if task is None or task.done():
                    asyncio.create_task(_run_config_guarded(bot, config_id), name=f"all-day-deadline-{config_id}")
                return
            deadline = datetime.fromisoformat(str(row[2])) if row[2] else _next_all_day_deadline()
            if deadline.tzinfo is None:
                deadline = deadline.replace(tzinfo=ALL_DAY_TIMEZONE)
            await asyncio.sleep(max(1, min(30, (deadline.astimezone(ALL_DAY_TIMEZONE)-datetime.now(ALL_DAY_TIMEZONE)).total_seconds())))
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception("All-Day Quiz deadline watcher failed for config %s", config_id)
    finally:
        if _DEADLINE_TASKS.get(config_id) is current:
            _DEADLINE_TASKS.pop(config_id, None)

def _start_deadline_watcher(application, config_id):
    old = _DEADLINE_TASKS.get(int(config_id))
    if old is None or old.done():
        _DEADLINE_TASKS[int(config_id)] = application.create_task(_watch_deadline(application.bot, int(config_id)), name=f"all-day-deadline-watch-{config_id}")


async def _run_config_guarded(bot, config_id: int):
    """Run one config with bounded-backoff retries and duplicate-send protection.

    A persisted ``send_state='sending'`` means the process may have died after
    Telegram accepted a poll but before SQLite committed its tracking row. In
    that ambiguous case we pause rather than blindly send the same question.
    """
    config_id = int(config_id)
    if config_id in _RUNNING_CONFIGS:
        log.warning("All-Day Quiz runner already active for config %s", config_id)
        return
    _RUNNING_CONFIGS.add(config_id)
    task = asyncio.current_task()
    if task is not None:
        _RUNNING_TASKS[config_id] = task
    attempt = 0
    try:
        while True:
            try:
                await _run_config(bot, config_id)
                return
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("All-Day Quiz runner attempt failed for config %s", config_id)
                state = None
                async with SessionLocal() as s:
                    await ensure_schema(s)
                    r = await s.execute(
                        text("SELECT active, status, send_state, owner_id, chat_id, thread_id FROM all_day_quiz_configs WHERE id=:i"),
                        {"i": config_id},
                    )
                    state = r.mappings().first()
                if not state or not int(state["active"]) or state["status"] not in ("running", "finishing"):
                    return
                if state["send_state"] == "sending":
                    await _pause_uncertain_send(bot, config_id, state)
                    return
                delay = min(30, 2 ** min(attempt, 5))
                attempt += 1
                log.warning("Retrying All-Day Quiz config %s in %s seconds (attempt %s)", config_id, delay, attempt + 1)
                await asyncio.sleep(delay)
    finally:
        _RUNNING_CONFIGS.discard(config_id)
        if _RUNNING_TASKS.get(config_id) is task:
            _RUNNING_TASKS.pop(config_id, None)

async def stop_group_all_day_quizzes(chat_id: int) -> None:
    """Pause only this group's active All-Day Quiz configurations."""
    chat_id = int(chat_id)
    tasks_to_cancel = []

    async with SessionLocal() as s:
        await ensure_schema(s)
        result = await s.execute(
            text(
                "SELECT id, send_state FROM all_day_quiz_configs "
                "WHERE chat_id=:chat_id AND active=1 "
                "AND status IN ('running','finishing')"
            ),
            {"chat_id": chat_id},
        )
        rows = result.mappings().all()

        for row in rows:
            config_id = int(row["id"])

            if row["send_state"] == "sending":
                await s.execute(
                    text(
                        "UPDATE all_day_quiz_configs "
                        "SET active=0, status='uncertain', "
                        "send_state='uncertain' "
                        "WHERE id=:id AND active=1"
                    ),
                    {"id": config_id},
                )
            else:
                await s.execute(
                    text(
                        "UPDATE all_day_quiz_configs "
                        "SET active=0, status='paused' "
                        "WHERE id=:id AND active=1"
                    ),
                    {"id": config_id},
                )

            task = _RUNNING_TASKS.get(config_id)
            if task is not None and not task.done():
                tasks_to_cancel.append(task)

        await s.commit()

    for task in tasks_to_cancel:
        task.cancel()


async def _pause_uncertain_send(bot, config_id: int, state) -> None:
    """Pause a config if a poll send may have succeeded but wasn't committed."""
    async with SessionLocal() as s:
        await ensure_schema(s)
        await s.execute(
            text("UPDATE all_day_quiz_configs SET active=0, status='uncertain', send_state='uncertain' WHERE id=:i AND send_state='sending'"),
            {"i": config_id},
        )
        await s.commit()
    warning = (
        "⚠️ <b>ALL-DAY QUIZ PAUSED FOR SAFETY</b>\n\n"
        "The bot restarted or hit an error while sending a poll. To avoid posting a possible duplicate, "
        "the quiz was paused. Please inspect the last messages in this topic before configuring a new run."
    )
    try:
        await bot.send_message(
            chat_id=int(state["chat_id"]),
            message_thread_id=(int(state["thread_id"]) or None),
            text=warning,
            parse_mode="HTML",
        )
    except TelegramError:
        log.exception("Could not post uncertain-send warning for All-Day Quiz config %s", config_id)

async def ensure_schema(session):
    await session.execute(text("""CREATE TABLE IF NOT EXISTS all_day_quiz_configs (
      id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL, chat_id INTEGER NOT NULL,
      thread_id INTEGER NOT NULL, title TEXT, subjects_json TEXT NOT NULL, chapter_pairs_json TEXT NOT NULL,
      question_ids_json TEXT NOT NULL, next_index INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1,
      current_poll_id TEXT, started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      finished_at TEXT, send_state TEXT NOT NULL DEFAULT 'ready', pending_question_id INTEGER, status TEXT NOT NULL DEFAULT 'registered', deadline_at TEXT)"""))
    await session.execute(text("""CREATE TABLE IF NOT EXISTS all_day_quiz_poll_tracking (
      poll_id TEXT PRIMARY KEY, config_id INTEGER NOT NULL, chat_id INTEGER NOT NULL, thread_id INTEGER NOT NULL,
      question_id INTEGER NOT NULL, question_text TEXT NOT NULL, correct_option TEXT NOT NULL,
      explanation TEXT, options_json TEXT, message_id INTEGER, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"""))
    await session.execute(text("""CREATE TABLE IF NOT EXISTS all_day_quiz_ai_explanations (
      question_id INTEGER PRIMARY KEY, explanation TEXT NOT NULL,
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"""))
    await session.execute(text("""CREATE TABLE IF NOT EXISTS all_day_quiz_answers (
      poll_id TEXT NOT NULL, user_id INTEGER NOT NULL, selected_option TEXT, is_correct INTEGER NOT NULL,
      points INTEGER NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY(poll_id,user_id))"""))
    await session.execute(text("""CREATE TABLE IF NOT EXISTS all_day_quiz_pending (
      owner_id INTEGER PRIMARY KEY, subjects_json TEXT NOT NULL, chapter_pairs_json TEXT NOT NULL,
      question_ids_json TEXT NOT NULL, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"""))
    await session.execute(text("""CREATE TABLE IF NOT EXISTS all_day_quiz_topics (owner_id INTEGER PRIMARY KEY, chat_id INTEGER NOT NULL, thread_id INTEGER NOT NULL, registered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"""))
    # Safe additive migration for databases created by an earlier staged build.
    config_columns = {row[1] for row in (await session.execute(text("PRAGMA table_info(all_day_quiz_configs)"))).all()}
    if "send_state" not in config_columns:
        await session.execute(text("ALTER TABLE all_day_quiz_configs ADD COLUMN send_state TEXT NOT NULL DEFAULT 'ready'"))
    if "pending_question_id" not in config_columns:
        await session.execute(text("ALTER TABLE all_day_quiz_configs ADD COLUMN pending_question_id INTEGER"))
    if "status" not in config_columns:
        await session.execute(text("ALTER TABLE all_day_quiz_configs ADD COLUMN status TEXT NOT NULL DEFAULT 'registered'"))
        await session.execute(text("UPDATE all_day_quiz_configs SET status=CASE WHEN active=1 THEN 'running' ELSE 'finished' END"))
    if "deadline_at" not in config_columns:
        await session.execute(text("ALTER TABLE all_day_quiz_configs ADD COLUMN deadline_at TEXT"))
    if "announcement_sent" not in config_columns:
        await session.execute(text("ALTER TABLE all_day_quiz_configs ADD COLUMN announcement_sent INTEGER NOT NULL DEFAULT 0"))
    legacy = await session.execute(text("SELECT id FROM all_day_quiz_configs WHERE deadline_at IS NULL AND status IN ('running','paused')"))
    for legacy_row in legacy.fetchall():
        await session.execute(text("UPDATE all_day_quiz_configs SET deadline_at=:d WHERE id=:i"), {"d": _next_all_day_deadline().isoformat(), "i": int(legacy_row[0])})

async def _ensure():
    async with SessionLocal() as s:
        await ensure_schema(s); await s.commit()

async def _subjects_chapters():
    # Use the existing Question Library table; never create/alter it here.
    async with SessionLocal() as s:
        r = await s.execute(text("SELECT subject, chapter, COUNT(*) n FROM question_bank GROUP BY subject,chapter ORDER BY subject COLLATE NOCASE, chapter COLLATE NOCASE"))
        return [(str(x[0]), str(x[1]), int(x[2])) for x in r.fetchall()]

async def _show_subject_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query
    if not q: return
    if q.from_user.id not in OWNER_IDS:
        await q.answer("Only the bot owner can configure All-Day Quiz.", show_alert=True); return
    await q.answer()
    rows=await _subjects_chapters()
    if not rows:
        await q.edit_message_text('No questions were found for the selected subject/chapter in the Question Library.'); return
    context.user_data["all_day_selection"]={"subjects":[],"pairs":[]}
    subjects=[]
    for sub,_,_ in rows:
        if sub not in subjects: subjects.append(sub)
    keyboard=[]
    for i,sub in enumerate(subjects):
        keyboard.append([InlineKeyboardButton(f"☑️ {sub}",callback_data=f"all_day_subject:{i}")])
    keyboard.append([InlineKeyboardButton("➡️ Select Chapters",callback_data="all_day_chapters")])
    # ELISHA_ADQ_BACK_BTNS_V79
    keyboard.append([InlineKeyboardButton("⬅️ Back to Panel",callback_data="all_day_refresh"), InlineKeyboardButton("🏠 Quiz Menu",callback_data="menu_quiz_generation")])
    context.user_data["all_day_subject_map"]=subjects
    await q.edit_message_text("🌞 <b>ALL-DAY QUIZ</b>\n\nChoose one or more subjects. Next, select chapters; then confirm the number of questions from the library.\n\n📚 Questions arrive every 15 minutes until 3:30 AM IST. Correct +4 · Wrong −1 · Unanswered 0.",parse_mode="HTML",reply_markup=InlineKeyboardMarkup(keyboard))

async def all_day_quiz_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ELISHA_ADQ_PANEL_V79: Unified Advanced All-Day Quiz DM Control Center."""
    q = update.callback_query
    if not q:
        return
    if q.from_user.id not in OWNER_IDS:
        await q.answer("Only the bot owner can control All-Day Quiz.", show_alert=True)
        return
    try:
        await q.answer()
    except Exception:
        pass
    context.application.bot_data.pop("adpro_topic_input_v79", None)
    from app.handlers.all_day_pro_controls import render_all_day_control_panel
    panel_txt, panel_kb = await render_all_day_control_panel(q.from_user.id)
    try:
        await q.edit_message_text(panel_txt, parse_mode="HTML", reply_markup=panel_kb)
    except TelegramError:
        pass

async def all_day_quiz_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query
    if not q:return
    if q.from_user.id not in OWNER_IDS and not (q.data or "").startswith("all_day_exp:"):
        await q.answer("Not available to this account.",show_alert=True);return
    data=q.data or ""
    if data in {"all_day_configure", "all_day_refresh", "all_day_start", "all_day_pause", "all_day_resume", "all_day_finish"}:
        if data == "all_day_configure":
            await _show_subject_selection(update, context)
            return
        if data == "all_day_refresh":
            await q.answer()
            await all_day_quiz_menu(update, context)
            return
        owner_id = q.from_user.id
        async with SessionLocal() as s:
            await ensure_schema(s)
            topic_r = await s.execute(text("SELECT chat_id, thread_id FROM all_day_quiz_topics WHERE owner_id=:o"), {"o": owner_id})
            topic = topic_r.first()
            cfg_r = await s.execute(text("SELECT * FROM all_day_quiz_configs WHERE owner_id=:o AND status IN ('running','paused') ORDER BY id DESC LIMIT 1"), {"o": owner_id})
            cfg = cfg_r.mappings().first()
            pending_r = await s.execute(text("SELECT subjects_json, chapter_pairs_json, question_ids_json FROM all_day_quiz_pending WHERE owner_id=:o"), {"o": owner_id})
            pending = pending_r.first()
            if data == "all_day_start":
                if not topic:
                    await q.answer("Register a Forum Topic first with /setalldayquiz.", show_alert=True); return
                if cfg and cfg["status"] == "running":
                    await q.answer("Quiz is already running.", show_alert=True); return
                if cfg and cfg["status"] == "paused":
                    await q.answer("Quiz is paused. Use Resume to continue.", show_alert=True); return
                if not pending:
                    await q.answer("Configure subjects, chapters and question count first.", show_alert=True); return
                ids = json.loads(pending[2] or "[]")
                if not ids:
                    await q.answer("No questions selected. Configure the quiz first.", show_alert=True); return
                await s.execute(text("INSERT INTO all_day_quiz_configs(owner_id,chat_id,thread_id,title,subjects_json,chapter_pairs_json,question_ids_json,next_index,active,status,send_state,deadline_at) VALUES(:o,:c,:t,'All-Day Quiz',:s,:p,:i,0,1,'running','ready',:d)"), {"o":owner_id,"c":int(topic[0]),"t":int(topic[1]),"s":pending[0],"p":pending[1],"i":pending[2],"d":_next_all_day_deadline().isoformat()})
                new_id_r = await s.execute(text("SELECT last_insert_rowid()")); new_id = int(new_id_r.scalar_one())
                await s.commit()
                context.application.create_task(_run_config_guarded(context.bot, new_id), name=f"all-day-quiz-{new_id}")
                _start_deadline_watcher(context.application, new_id)
                subject_names = []
                chapter_pairs = []
                try:
                    subject_names = [
                        str(x).strip()
                        for x in json.loads(pending[0] or "[]")
                        if str(x).strip()
                    ]
                    chapter_pairs = json.loads(pending[1] or "[]")
                except (TypeError, ValueError):
                    log.exception("Could not load All-Day Quiz subject/chapter selection")

                grouped = {}
                for item in chapter_pairs:
                    if isinstance(item, (list, tuple)) and len(item) >= 2:
                        subject, chapter = str(item[0]).strip(), str(item[1]).strip()
                    elif isinstance(item, dict):
                        subject = str(item.get("subject") or "").strip()
                        chapter = str(item.get("chapter") or "").strip()
                    elif isinstance(item, str) and "|" in item:
                        subject, chapter = (
                            part.strip() for part in item.split("|", 1)
                        )
                    else:
                        subject, chapter = "", str(item).strip()
                    if chapter:
                        grouped.setdefault(subject or "Selected Chapters", [])
                        if chapter not in grouped[subject or "Selected Chapters"]:
                            grouped[subject or "Selected Chapters"].append(chapter)

                for subject in grouped:
                    if subject != "Selected Chapters" and subject not in subject_names:
                        subject_names.append(subject)

                now = datetime.now(ALL_DAY_TIMEZONE)
                end_time = _next_all_day_deadline(now)
                date_label = now.strftime("%d %b")
                end_label = end_time.strftime("%I:%M %p · %d %b")

                all_chapters = [
                    chapter
                    for chapters in grouped.values()
                    for chapter in chapters
                ]
                if len(subject_names) == 1:
                    display_subject = subject_names[0]
                else:
                    display_subject = "Multi-Subject"

                if len(subject_names) == 1 and len(all_chapters) == 1:
                    display_title = (
                        f"{display_subject} — {all_chapters[0]} (All-Day)"
                    )
                else:
                    display_title = f"{display_subject} All-Day Quiz"

                lines = [
                    "🌙 <b>𝗔𝗟𝗟-𝗗𝗔𝗬 𝗤𝗨𝗜𝗭 𝗟𝗜𝗩𝗘</b> 🌙",
                    "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄",
                    "",
                    f"<b>{escape(display_title)} — {escape(date_label)}</b>",
                    "",
                    f"🔢 {len(ids)} question(s) today — one every "
                    f"{INTERVAL_SECONDS // 60} min, posting until {escape(end_label)} IST",
                    "",
                    "<b>📚 CHAPTERS BY SUBJECT</b>",
                ]

                quote_blocks = []
                for subject in subject_names:
                    chapters = grouped.get(subject, [])
                    if chapters:
                        chapter_lines = [
                            f"• {escape(chapter)}" for chapter in chapters
                        ]
                        quote_blocks.append(
                            f"<b>{escape(subject)}</b>\n"
                            "<blockquote expandable>"
                            + "\n".join(chapter_lines)
                            + "</blockquote>"
                        )

                if grouped.get("Selected Chapters"):
                    chapter_lines = [
                        f"• {escape(chapter)}"
                        for chapter in grouped["Selected Chapters"]
                    ]
                    quote_blocks.append(
                        "<b>📚 Selected Chapters</b>\n"
                        "<blockquote expandable>"
                        + "\n".join(chapter_lines)
                        + "</blockquote>"
                    )

                if not quote_blocks:
                    quote_blocks.append(
                        "<blockquote expandable>"
                        "Selected subjects and chapters"
                        "</blockquote>"
                    )

                lines.extend([
                    "\n\n".join(quote_blocks),
                    "",
                    "Let the questions roll—keep answering all day! 🚀🔥",
                ])

                await q.answer("All-Day Quiz started!")

                # The public announcement is sent first by the runner, immediately
                # before the first question poll.
                # ELISHA_ADQ_START_IV_V80: show actual live interval in DM start confirmation
                try:
                    from app.handlers.all_day_pro_controls import get_all_day_interval_seconds as _ad_iv_s, fmt_interval_label as _ad_iv_f
                    _start_iv_lbl = _ad_iv_f(_ad_iv_s(owner_id, INTERVAL_SECONDS))
                except Exception:
                    _start_iv_lbl = f"{INTERVAL_SECONDS // 60} min"
                await q.edit_message_text(
                    "✅ <b>ALL-DAY QUIZ STARTED</b>\n\n"
                    "The live announcement will be posted first, followed immediately by the first question poll. "
                    f"Questions will post one every <b>{escape(_start_iv_lbl)}</b> and stay open until <b>3:30 AM IST</b> (leaderboard + ELISHA PDF drop then).",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup([[
                        InlineKeyboardButton("⬅️ Back to Panel", callback_data="all_day_refresh")
                    ]]),
                )
                return
            if not cfg:
                await q.answer("There is no running or paused quiz.", show_alert=True); return
            cid = int(cfg["id"])
            if data == "all_day_pause":
                if cfg["status"] != "running":
                    await q.answer("Quiz is not running.", show_alert=True); return
                if cfg["send_state"] == "sending":
                    await q.answer("A poll is being delivered. Try Pause again in a moment.", show_alert=True); return
                await s.execute(text("UPDATE all_day_quiz_configs SET status='paused' WHERE id=:i AND status='running'"), {"i":cid}); await s.commit()
                await q.answer("Quiz paused. Progress saved.")
                await q.edit_message_text("⏸ <b>ALL-DAY QUIZ PAUSED</b>\n\nProgress and posted polls are preserved. Press Resume when ready.", parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("▶️ Resume", callback_data="all_day_resume"), InlineKeyboardButton("🔄 Refresh", callback_data="all_day_refresh")]])); return
            if data == "all_day_resume":
                if cfg["status"] != "paused":
                    await q.answer("Quiz is not paused.", show_alert=True); return
                await s.execute(text("UPDATE all_day_quiz_configs SET status='running', active=1 WHERE id=:i AND status='paused'"), {"i":cid}); await s.commit()
                context.application.create_task(_run_config_guarded(context.bot, cid), name=f"all-day-quiz-resume-{cid}")
                _start_deadline_watcher(context.application, cid)
                await q.answer("Quiz resumed.")
                await q.edit_message_text("▶️ <b>ALL-DAY QUIZ RESUMED</b>\n\nContinuing from the saved question index.", parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Panel", callback_data="all_day_refresh")]])); return
            if data == "all_day_finish":
                ids = json.loads(cfg["question_ids_json"] or "[]")
                posted = min(int(cfg["next_index"] or 0), len(ids))
                if cfg["send_state"] == "sending":
                    await q.answer("A poll is being delivered. Press Finish again in a moment.", show_alert=True)
                    return
                await s.execute(text("UPDATE all_day_quiz_configs SET status='finishing', active=1 WHERE id=:i AND status IN ('running','paused') AND send_state='ready'"), {"i":cid})
                await s.commit()
                if cid not in _RUNNING_CONFIGS:
                    context.application.create_task(_run_config_guarded(context.bot, cid), name=f"all-day-quiz-finish-{cid}")
                await q.answer("Finish requested.")
                await q.edit_message_text(
                    f"🏁 <b>FINISH REQUESTED</b>\n\nProgress: {posted}/{len(ids)} questions. "
                    "Final results and leaderboard will be posted in the registered topic.",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Panel", callback_data="all_day_refresh")]])
                )
                return
    if data.startswith("all_day_exp:"):
        poll_id = data.split(":", 1)[1]

        # Users must answer this poll before accessing the explanation.
        async with SessionLocal() as s:
            await ensure_schema(s)
            answer_result = await s.execute(
                text(
                    "SELECT 1 FROM all_day_quiz_answers "
                    "WHERE poll_id=:p AND user_id=:u"
                ),
                {"p": poll_id, "u": q.from_user.id},
            )
            answered = answer_result.first() is not None

        if not answered:
            await q.answer(
                "🔒 Answer this question first to unlock the detailed solution.",
                show_alert=True,
            )
            return

        try:
            async with SessionLocal() as s:
                await ensure_schema(s)
                result = await s.execute(
                    text("""
                        SELECT p.question_id, p.question_text, p.correct_option,
                               p.options_json, qb.subject, qb.chapter,
                               qb.option_a, qb.option_b, qb.option_c, qb.option_d,
                               qb.explanation
                        FROM all_day_quiz_poll_tracking p
                        LEFT JOIN question_bank qb ON qb.id=p.question_id
                        WHERE p.poll_id=:p
                    """),
                    {"p": poll_id},
                )
                row = result.mappings().first()

            if not row:
                await q.answer("Question details are no longer available.", show_alert=True)
                return

            question_id = int(row["question_id"])
            option_pairs = [
                ("A", row["option_a"]),
                ("B", row["option_b"]),
                ("C", row["option_c"]),
                ("D", row["option_d"]),
            ]
            correct = str(row["correct_option"] or "").strip().upper()
            correct_text = dict(option_pairs).get(correct, "")

            async with SessionLocal() as s:
                await ensure_schema(s)
                result = await s.execute(
                    text(
                        "SELECT explanation FROM all_day_quiz_ai_explanations "
                        "WHERE question_id=:q"
                    ),
                    {"q": question_id},
                )
                cached = result.scalar_one_or_none()

            explanation = (cached or "").strip()

            if not explanation:
                lock = _ALL_DAY_EXPLANATION_LOCKS.setdefault(
                    question_id, asyncio.Lock()
                )
                async with lock:
                    # Recheck after acquiring the lock: another tap may have
                    # completed generation while this request was waiting.
                    async with SessionLocal() as s:
                        await ensure_schema(s)
                        result = await s.execute(
                            text(
                                "SELECT explanation FROM all_day_quiz_ai_explanations "
                                "WHERE question_id=:q"
                            ),
                            {"q": question_id},
                        )
                        cached = result.scalar_one_or_none()

                    explanation = (cached or "").strip()

                    if not explanation:
                        options = [
                            ("A", row["option_a"]),
                            ("B", row["option_b"]),
                            ("C", row["option_c"]),
                            ("D", row["option_d"]),
                        ]
                        option_lines = "\n".join(
                            f"{letter}. {value or ''}"
                            for letter, value in options
                        )
                        correct = str(row["correct_option"] or "").strip().upper()
                        correct_text = dict(options).get(correct, "")
                        subject = row["subject"] or "Not specified"
                        chapter = row["chapter"] or "Not specified"

                        prompt = f"""
Create a detailed, accurate NEET-UG explanation independently from the question, options, subject and chapter. Do not use or request any question-bank solution or stored explanation.

Subject: {subject}
Chapter: {chapter}
Question: {row["question_text"]}
Options:
{option_lines}

Correct option: {correct}
Correct option text: {correct_text}
Use this exact section order and readable plain text:
💡 ALL-DAY QUIZ — DETAILED EXPLANATION
🟢 CORRECT ANSWER
🔵 NCERT CONCEPT
🟣 GIVEN INFORMATION
🟠 FORMULA USED
🟡 STEP-BY-STEP SOLUTION
✅ FINAL ANSWER
🩷 QUICK REVISION

Requirements:
- Write for Telegram mobile DM: clean, compact, easy to scan, with short paragraphs.
- Do NOT repeat the title "ALL-DAY QUIZ — DETAILED EXPLANATION"; the bot adds the title.
- Use these sections in this order:
  🟢 CORRECT ANSWER
  🔵 NCERT CONCEPT
  🟣 GIVEN INFORMATION
  🟠 FORMULA USED
  🟡 STEP-BY-STEP SOLUTION
  ✅ FINAL ANSWER
  🩷 QUICK REVISION
- Use ordinary Unicode text only. NO Markdown bold/italic, NO LaTeX delimiters, NO dollar-delimited math, or Markdown tables.
- Write formulas in plain text, for example: Ea = R × ln(8) / (1/300 − 1/350).
- Use numbered steps with short lines. Keep units readable, e.g. kJ mol⁻¹.
- For conceptual questions, write "None (conceptual question)." for formula and "No numerical values given." for given information.
- Independently verify the supplied correct option against the question and calculate numerical answers carefully.
- Never force a calculation to match the supplied answer key. If the computed answer conflicts with the supplied option, state the calculated result and clearly flag the answer-key mismatch.
- Stay NCERT-focused; do not invent facts, values, or unsupported claims.
- Return only the explanation, without an introduction or duplicate title. Aim for under 2500 characters.
"""
                        generated = await asyncio.to_thread(
                            ask_gemini,
                            prompt,
                            system_prompt=(
                                "You are a precise NEET-UG educator. "
                                "Follow the supplied answer key and produce a clear "
                                "NCERT-aligned explanation. Never guess if information "
                                "is insufficient; state the limitation honestly."
                            ),
                            max_completion_tokens=1100,
                        )
                        generated = (generated or "").strip()
                        if not generated:
                            raise RuntimeError("AI returned an empty explanation")

                        # Persist once per question. Existing cached content wins
                        # if another process inserted it first.
                        async with SessionLocal() as s:
                            await ensure_schema(s)
                            await s.execute(
                                text("""
                                    INSERT OR IGNORE INTO all_day_quiz_ai_explanations
                                        (question_id, explanation)
                                    VALUES (:q, :e)
                                """),
                                {"q": question_id, "e": generated},
                            )
                            result = await s.execute(
                                text(
                                    "SELECT explanation FROM all_day_quiz_ai_explanations "
                                    "WHERE question_id=:q"
                                ),
                                {"q": question_id},
                            )
                            explanation = (result.scalar_one_or_none() or generated).strip()
                            await s.execute(
                                text(
                                    "UPDATE all_day_quiz_poll_tracking "
                                    "SET explanation=:e WHERE poll_id=:p"
                                ),
                                {"e": explanation, "p": poll_id},
                            )
                            await s.commit()

            await context.bot.send_message(
                chat_id=q.from_user.id,
                text=(
                    f"💡 <b>ALL-DAY QUIZ — DETAILED EXPLANATION</b>\n\n"
                    f"<b>Question</b>\n{escape(str(row['question_text']))}\n\n"
                    f"<b>Correct option:</b> {escape(str(row['correct_option']))}"
                    f" — {escape(str(correct_text if 'correct_text' in locals() else ''))}"
                    f"\n\n{escape(explanation)}"
                ),
                parse_mode="HTML",
            )

        except Forbidden:
            await q.answer(
                "Open the bot DM and press /start first, then try again.",
                show_alert=True,
            )
            return
        except Exception:
            log.exception("All-Day Quiz explanation failed for poll %s", poll_id)
            await q.answer(
                "Could not prepare the explanation right now. Please try again.",
                show_alert=True,
            )
            return

        await q.answer("📩 Detailed explanation sent to your DM.", show_alert=True)
        return
    if data.startswith("all_day_subject:"):
        idx=int(data.split(":",1)[1]); subs=context.user_data.get("all_day_subject_map",[])
        if idx>=len(subs): await q.answer("Selection expired",show_alert=True);return
        # ELISHA_ALLDAY_CHAPTER_GUARD_V94: Prune stale chapters whenever a subject is deselected
        state=context.user_data.setdefault("all_day_selection",{"subjects":[],"pairs":[]}); sub=subs[idx]
        if sub in state["subjects"]:
            state["subjects"].remove(sub)
            state["pairs"] = [p for p in state.get("pairs", []) if p.split("|", 1)[0] != sub]
        else:
            state["subjects"].append(sub)
        await q.answer(("Selected " if sub in state["subjects"] else "Removed ")+sub)
        # Re-render subject buttons with selection markers.
        keyboard=[[InlineKeyboardButton(("✅ " if x in state["subjects"] else "▫️ ")+x,callback_data=f"all_day_subject:{i}")] for i,x in enumerate(subs)]
        keyboard += [[InlineKeyboardButton("➡️ Select Chapters",callback_data="all_day_chapters")],[InlineKeyboardButton("⬅️ Back to Panel",callback_data="all_day_refresh"), InlineKeyboardButton("🏠 Quiz Menu",callback_data="menu_quiz_generation")]]
        await q.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(keyboard));return
    if data=="all_day_chapters":
        state=context.user_data.setdefault("all_day_selection",{"subjects":[],"pairs":[]})
        if not state["subjects"]: await q.answer("Select at least one subject first.",show_alert=True);return
        rows=await _subjects_chapters(); pairs=[(s,c,n) for s,c,n in rows if s in state["subjects"]]
        context.user_data["all_day_pair_map"]=[f"{s}|{c}" for s,c,_ in pairs]
        keyboard=[]
        for i,(s,c,n) in enumerate(pairs):
            chosen=f"{s}|{c}" in state["pairs"]
            keyboard.append([InlineKeyboardButton(("✅ " if chosen else "▫️ ")+f"{s} — {c} ({n})",callback_data=f"all_day_pair:{i}")])
        keyboard += [[InlineKeyboardButton("✅ Confirm Selection",callback_data="all_day_confirm")],[InlineKeyboardButton("⬅️ Subjects",callback_data="all_day_back_subjects"), InlineKeyboardButton("🏠 Panel",callback_data="all_day_refresh")]]
        await q.answer(); await q.edit_message_text('📚 <b>Syllabus Selection</b>\n\nSelect or deselect chapters below.\n\n'+"\n".join(f"<b>{escape(s)}</b>\n<blockquote>• {escape(c)}</blockquote>" for s,c,_ in pairs),parse_mode="HTML",reply_markup=InlineKeyboardMarkup(keyboard));return
    if data=="all_day_back_subjects":
        subs=context.user_data.get("all_day_subject_map",[]); state=context.user_data.get("all_day_selection",{"subjects":[]})
        keyboard=[[InlineKeyboardButton(("✅ " if x in state["subjects"] else "▫️ ")+x,callback_data=f"all_day_subject:{i}")] for i,x in enumerate(subs)]
        keyboard += [[InlineKeyboardButton("➡️ Select Chapters",callback_data="all_day_chapters")],[InlineKeyboardButton("⬅️ Back to Panel",callback_data="all_day_refresh")]]
        await q.answer();await q.edit_message_text("🌞 <b>ALL-DAY QUIZ</b>\n\nChoose subjects.",parse_mode="HTML",reply_markup=InlineKeyboardMarkup(keyboard));return
    if data.startswith("all_day_pair:"):
        idx=int(data.split(":",1)[1]); pairmap=context.user_data.get("all_day_pair_map",[])
        if idx>=len(pairmap): await q.answer("Selection expired",show_alert=True);return
        state=context.user_data.setdefault("all_day_selection",{"subjects":[],"pairs":[]}); pair=pairmap[idx]
        if pair in state["pairs"]: state["pairs"].remove(pair)
        else: state["pairs"].append(pair)
        await q.answer("Chapter selection updated")
        rows=await _subjects_chapters(); keyboard=[]
        for i,p in enumerate(pairmap):
            s,c=p.split("|",1); count=next((n for ss,cc,n in rows if ss==s and cc==c),0)
            keyboard.append([InlineKeyboardButton(("✅ " if p in state["pairs"] else "▫️ ")+f"{s} — {c} ({count})",callback_data=f"all_day_pair:{i}")])
        keyboard += [[InlineKeyboardButton("✅ Confirm Selection",callback_data="all_day_confirm")],[InlineKeyboardButton("⬅️ Subjects",callback_data="all_day_back_subjects"), InlineKeyboardButton("🏠 Panel",callback_data="all_day_refresh")]]
        await q.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(keyboard));return
    if data=="all_day_confirm":
        state=context.user_data.get("all_day_selection",{})
        active_subs = set(state.get("subjects") or [])
        pairs=[p for p in (state.get("pairs") or []) if (not active_subs or p.split("|", 1)[0] in active_subs)]
        state["pairs"] = pairs
        if not pairs: await q.answer("Select at least one chapter.",show_alert=True);return
        from app.services.ai_question_optimizer_v2 import is_cross_chapter_mismatch as _adq_is_mismatch
        buckets: dict[str, list[int]] = {p: [] for p in pairs}
        dropped_off_ch = 0
        async with SessionLocal() as s:
            await ensure_schema(s)
            clauses=[]; params={}
            for i,pair in enumerate(pairs):
                sub,ch=pair.split("|",1); clauses.append(f"(subject=:s{i} AND chapter=:c{i})");params[f"s{i}"]=sub;params[f"c{i}"]=ch
            r=await s.execute(text("SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, explanation, topic FROM question_bank WHERE "+" OR ".join(clauses)+" ORDER BY id"),params)
            for row in r.mappings().all():
                row_d = dict(row)
                pkey = f"{row_d['subject']}|{row_d['chapter']}"
                if pkey not in buckets:
                    continue
                if _adq_is_mismatch(row_d, str(row_d.get("subject") or ""), str(row_d.get("chapter") or "")):
                    dropped_off_ch += 1
                    continue
                buckets[pkey].append(int(row_d["id"]))
        ids = [qid for p in pairs for qid in buckets.get(p, [])]
        if not ids: await q.answer("No valid chapter-matched questions found in selected chapters.",show_alert=True);return
        used_subs = []
        for p in pairs:
            sn = p.split("|", 1)[0]
            if sn not in used_subs:
                used_subs.append(sn)
        context.user_data["all_day_pending_ids"]=ids
        context.user_data["all_day_pending_buckets"]=buckets
        context.user_data["all_day_pending_pairs"]=pairs
        context.user_data["all_day_pending_subjects"]=used_subs
        keyboard=[[InlineKeyboardButton(str(n),callback_data=f"all_day_count:{n}") for n in (10,20,30)], [InlineKeyboardButton("50",callback_data="all_day_count:50"),InlineKeyboardButton("All questions",callback_data="all_day_count:all")], [InlineKeyboardButton("⬅️ Chapters",callback_data="all_day_chapters"), InlineKeyboardButton("🏠 Panel",callback_data="all_day_refresh")]]
        await q.answer()
        _clean_note = f"\n🛡️ Filtered out <b>{dropped_off_ch}</b> off-chapter mis-tagged question(s)." if dropped_off_ch else ""
        await q.edit_message_text(f"🔢 <b>How many questions?</b>\n\n📚 Clean verified questions from selected chapters: <b>{len(ids)}</b>{_clean_note}\nChoose the number to include in this All-Day Quiz.",parse_mode="HTML",reply_markup=InlineKeyboardMarkup(keyboard));return
    if data.startswith("all_day_count:"):
        ids=context.user_data.get("all_day_pending_ids",[]); pairs=context.user_data.get("all_day_pending_pairs",[]); subjects=context.user_data.get("all_day_pending_subjects",[])
        buckets=context.user_data.get("all_day_pending_buckets") or {}
        if not ids or not pairs: await q.answer("Selection expired. Start again.",show_alert=True);return
        raw=data.split(":",1)[1]
        if raw!="all":
            try: count=max(1,int(raw))
            except ValueError: await q.answer("Invalid count",show_alert=True);return
            # Fair balanced round-robin sampling across every selected chapter!
            if buckets:
                pool_lists = []
                for p in pairs:
                    lst = list(buckets.get(p) or [])
                    random.shuffle(lst)
                    if lst:
                        pool_lists.append(lst)
                random.shuffle(pool_lists)
                picked = []
                while len(picked) < count and pool_lists:
                    next_pools = []
                    for lst in pool_lists:
                        if len(picked) >= count:
                            break
                        picked.append(lst.pop())
                        if lst:
                            next_pools.append(lst)
                    pool_lists = next_pools
                ids = picked
            else:
                ids=random.sample(ids,min(count,len(ids)))
        else: ids=list(ids)
        random.shuffle(ids)
        async with SessionLocal() as s:
            await ensure_schema(s)
            await s.execute(text("INSERT INTO all_day_quiz_pending(owner_id,subjects_json,chapter_pairs_json,question_ids_json,updated_at) VALUES(:o,:s,:c,:i,CURRENT_TIMESTAMP) ON CONFLICT(owner_id) DO UPDATE SET subjects_json=excluded.subjects_json,chapter_pairs_json=excluded.chapter_pairs_json,question_ids_json=excluded.question_ids_json,updated_at=CURRENT_TIMESTAMP"),{"o":q.from_user.id,"s":json.dumps(subjects),"c":json.dumps(pairs),"i":json.dumps(ids)});await s.commit()
        await q.answer("Quiz selection saved")
        _saved_kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("▶️ Start Quiz Now", callback_data="all_day_start", style="success")],
            [InlineKeyboardButton("⚙️ Change Chapters", callback_data="all_day_configure"), InlineKeyboardButton("⬅️ Back to Panel", callback_data="all_day_refresh")],
        ])
        await q.edit_message_text(f"✅ <b>All-Day Quiz Selection Saved!</b>\n\n📚 Subjects: <b>{len(subjects)}</b>\n📖 Chapters: <b>{len(pairs)}</b>\n❓ Questions Ready: <b>{len(ids)}</b>\n\nTap <b>▶️ Start Quiz Now</b> or return to the Control Panel to pick Group/Topic/Interval.",parse_mode="HTML",reply_markup=_saved_kb);return

async def setalldayquiz_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Register the current Forum Topic only; never start a quiz here."""
    msg=update.effective_message; chat=update.effective_chat; user=update.effective_user
    if not msg or not chat or not user: return
    if user.id not in OWNER_IDS:
        await msg.reply_text("Only the bot owner can register the All-Day Quiz topic."); return
    if chat.type not in ("group", "supergroup"):
        await msg.reply_text("Run /setalldayquiz inside the target group or Forum Topic (not DM)."); return
    # General has no message_thread_id; store 0 as its database sentinel.
    thread_id = int(msg.message_thread_id or 0)
    async with SessionLocal() as s:
        await ensure_schema(s)
        await s.execute(text("INSERT INTO all_day_quiz_topics(owner_id,chat_id,thread_id,registered_at) VALUES(:o,:c,:t,CURRENT_TIMESTAMP) ON CONFLICT(owner_id) DO UPDATE SET chat_id=excluded.chat_id,thread_id=excluded.thread_id,registered_at=CURRENT_TIMESTAMP"), {"o":user.id,"c":chat.id,"t":thread_id})
        await s.commit()
    await msg.reply_text("📌 All-Day Quiz topic registered!\n\nThis command only registers the topic; it does not start a quiz. Open the bot DM → All-Day Quiz → Configure if needed, then press ▶️ Start.")

async def _run_config(bot, config_id:int):
    try:
        await _ensure()
        # On process restart, wait out the remainder of the 15-minute interval
        # after the most recently tracked poll instead of posting immediately.
        last_waited_poll_id = None
        while True:
            async with SessionLocal() as s:
                await ensure_schema(s)
                r=await s.execute(text("SELECT * FROM all_day_quiz_configs WHERE id=:i AND active=1 AND status IN ('running','finishing')"),{"i":config_id}); cfg=r.mappings().first()
                if not cfg:return
                if cfg["status"] == "finishing" and cfg["send_state"] == "ready":
                    await s.execute(text("UPDATE all_day_quiz_configs SET active=0, status='finished', finished_at=CURRENT_TIMESTAMP WHERE id=:i"), {"i":config_id})
                    await s.commit()
                    fresh = await s.execute(text("SELECT * FROM all_day_quiz_configs WHERE id=:i"), {"i":config_id})
                    finished = dict(fresh.mappings().first())
                    break
                if cfg["send_state"] == "sending":
                    uncertain = dict(cfg)
                    await s.execute(
                        text("UPDATE all_day_quiz_configs SET active=0, status='uncertain', send_state='uncertain' WHERE id=:i AND active=1"),
                        {"i": config_id},
                    )
                    await s.commit()
                    try:
                        await bot.send_message(
                            chat_id=int(uncertain["chat_id"]),
                            message_thread_id=(int(uncertain["thread_id"]) or None),
                            text=("⚠️ <b>ALL-DAY QUIZ PAUSED FOR SAFETY</b>\n\n"
                                  "The previous process stopped during poll delivery. The bot paused this quiz rather than risk a duplicate. "
                                  "Please inspect the last topic messages before starting a new run."),
                            parse_mode="HTML",
                        )
                    except TelegramError:
                        log.exception("Could not notify topic about interrupted poll send for config %s", config_id)
                    return
                if _deadline_reached(cfg.get("deadline_at")):
                    await s.execute(text("UPDATE all_day_quiz_configs SET active=0,status='finished',finished_at=CURRENT_TIMESTAMP WHERE id=:i"), {"i": config_id})
                    await s.commit()
                    fresh = await s.execute(text("SELECT * FROM all_day_quiz_configs WHERE id=:i"), {"i": config_id})
                    finished = dict(fresh.mappings().first())
                    break
                ids=json.loads(cfg["question_ids_json"] or "[]"); idx=int(cfg["next_index"])
                current_poll_id = str(cfg["current_poll_id"] or "")
                if current_poll_id and current_poll_id != last_waited_poll_id:
                    # ELISHA_ADQ_LOOP1_FIX_V79_1: dynamic interval + instant Post-Next-Now wake-up + telemetry!
                    from app.services.all_day_report_pro import consume_skip_wait as _ad_cskip, set_runner_phase as _ad_phase, wait_or_skip_all_day as _ad_wait1
                    try:
                        from app.handlers.all_day_pro_controls import get_all_day_interval_seconds as _ad_get_iv1
                        _iv1 = _ad_get_iv1(int(cfg.get("owner_id") or 0), INTERVAL_SECONDS)
                    except Exception:
                        _iv1 = INTERVAL_SECONDS
                    if not _ad_cskip(config_id):
                        pr = await s.execute(text("SELECT created_at FROM all_day_quiz_poll_tracking WHERE poll_id=:p"), {"p": current_poll_id})
                        previous_poll = pr.first()
                        if previous_poll and previous_poll[0]:
                            age_result = await s.execute(text("SELECT MAX(0, strftime('%s','now') - strftime('%s', :created))"), {"created": previous_poll[0]})
                            elapsed_prev = float(age_result.scalar_one() or 0)
                            await s.commit()
                            wait_start_mono = asyncio.get_running_loop().time() - elapsed_prev
                            while True:
                                try:
                                    from app.handlers.all_day_pro_controls import get_all_day_interval_seconds as _ad_get_iv1b
                                    _iv1 = _ad_get_iv1b(int(cfg.get("owner_id") or 0), INTERVAL_SECONDS)
                                except Exception:
                                    _iv1 = INTERVAL_SECONDS
                                left = (wait_start_mono + _iv1) - asyncio.get_running_loop().time()
                                if left <= 0:
                                    break
                                import time as _t_ad1
                                _ad_phase(config_id, "waiting", next_at=_t_ad1.monotonic() + left)
                                async with SessionLocal() as check_s:
                                    await ensure_schema(check_s)
                                    state_r = await check_s.execute(text("SELECT status, active FROM all_day_quiz_configs WHERE id=:i"), {"i": config_id})
                                    state = state_r.first()
                                if not state or not int(state[1]):
                                    return
                                if state[0] == "finishing":
                                    break
                                if state[0] != "running":
                                    return
                                if await _ad_wait1(config_id, min(3.0, left)):
                                    break
                    last_waited_poll_id = current_poll_id

                # Finish may be requested while the runner waits between polls.
                # Recheck immediately before selecting/sending the next question.
                latest_r = await s.execute(
                    text("SELECT status, send_state FROM all_day_quiz_configs WHERE id=:i"),
                    {"i": config_id},
                )
                latest = latest_r.first()
                if latest and latest[0] == "finishing" and latest[1] == "ready":
                    await s.execute(
                        text("UPDATE all_day_quiz_configs SET active=0, status='finished', finished_at=CURRENT_TIMESTAMP WHERE id=:i"),
                        {"i": config_id},
                    )
                    await s.commit()
                    fresh = await s.execute(
                        text("SELECT * FROM all_day_quiz_configs WHERE id=:i"),
                        {"i": config_id},
                    )
                    finished = dict(fresh.mappings().first())
                    break

                if idx>=len(ids):
                    end_at = datetime.fromisoformat(str(cfg.get("deadline_at") or _next_all_day_deadline().isoformat()))
                    if end_at.tzinfo is None:
                        end_at = end_at.replace(tzinfo=ALL_DAY_TIMEZONE)
                    remaining = (end_at.astimezone(ALL_DAY_TIMEZONE)-datetime.now(ALL_DAY_TIMEZONE)).total_seconds()
                    await s.commit()
                    if remaining > 0:
                        await asyncio.sleep(min(2.0, remaining))
                    continue
                qid=ids[idx]
                qr=await s.execute(text("SELECT id,subject,chapter,question_text,option_a,option_b,option_c,option_d,correct_option,explanation,image_file_id,topic FROM question_bank WHERE id=:q"),{"q":qid}); question=qr.mappings().first()
                if not question:
                    await s.execute(text("UPDATE all_day_quiz_configs SET next_index=next_index+1 WHERE id=:i"),{"i":config_id});await s.commit();continue
                # Strict pre-send chapter membership + cross-chapter leak guard (v94)
                _allowed_pairs_raw = json.loads(cfg.get("chapter_pairs_json") or "[]")
                _allowed_norm = set()
                for _ap in _allowed_pairs_raw:
                    if isinstance(_ap, str) and "|" in _ap:
                        _as, _ac = _ap.split("|", 1)
                        _allowed_norm.add((_as.strip().casefold(), _ac.strip().casefold()))
                _q_pair = (str(question["subject"] or "").strip().casefold(), str(question["chapter"] or "").strip().casefold())
                _ch_bad = False
                if _allowed_norm and _q_pair not in _allowed_norm:
                    _ch_bad = True
                    log.warning("All-Day Quiz config %s skipped Q#%s (%s | %s): not in selected chapter_pairs", config_id, qid, question["subject"], question["chapter"])
                else:
                    try:
                        from app.services.ai_question_optimizer_v2 import is_cross_chapter_mismatch as _rt_mismatch
                        if _rt_mismatch(dict(question), str(question["subject"] or ""), str(question["chapter"] or "")):
                            _ch_bad = True
                            log.warning("All-Day Quiz config %s skipped mis-tagged off-chapter Q#%s in %s | %s", config_id, qid, question["subject"], question["chapter"])
                    except Exception:
                        pass
                if _ch_bad:
                    await s.execute(text("UPDATE all_day_quiz_configs SET next_index=next_index+1 WHERE id=:i"),{"i":config_id});await s.commit();continue
                await s.commit()
            # Apply the same Smart Quiz AI protection used by AutoQuiz/Live Quiz.
            # All-Day uses a negative config ID as a separate review namespace and
            # never archives/deletes question-bank rows. The reviewer receives only
            # question text, four options and the stored answer; no solution field.
            from types import SimpleNamespace
            from app.services.smart_quiz_quality import review_question_for_live_quiz
            review_question = SimpleNamespace(
                question_text=question["question_text"],
                option_a=question["option_a"],
                option_b=question["option_b"],
                option_c=question["option_c"],
                option_d=question["option_d"],
                correct_option=question["correct_option"],
                subject=question["subject"],
                chapter=question["chapter"],
                explanation=None,
            )
            # ELISHA_ADQ_AI_TIMEOUT_V79_1: bounded 25s timeout so AI hiccups never stall All-Day Quiz!
            try:
                from app.services.all_day_report_pro import set_runner_phase as _ad_phase_chk
                _ad_phase_chk(config_id, "checking", detail=f"Reviewing Q#{idx+1} (ID {qid})")
            except Exception:
                pass
            try:
                is_valid, review_reason, review_data = await asyncio.wait_for(
                    review_question_for_live_quiz(
                        bot=bot,
                        quiz_run_id=-int(config_id),
                        question_id=int(qid),
                        question=review_question,
                        archive_invalid=False,
                    ),
                    timeout=25.0,
                )
            except asyncio.TimeoutError:
                log.warning("All-Day Quiz Q#%s review_question_for_live_quiz timed out (25s) — proceeding cleanly.", qid)
                is_valid, review_reason, review_data = True, "timeout_bypass", {}
            # ELISHA_ALLDAY_ANSWER_GUARD_V2: Self-Healing Blind Dual-Pass AI + Missing-Diagram Answer Guard
            if is_valid:
                try:
                    question = dict(question)
                    from app.services.drip_answer_guard import verify_question_before_send
                    _ad_ok, _ad_rsn = await asyncio.wait_for(
                        verify_question_before_send(
                            bot,
                            question_id=int(qid),
                            stem=str(question["question_text"] or ""),
                            options=[str(question[x] or "") for x in ("option_a", "option_b", "option_c", "option_d")],
                            correct_option=str(question["correct_option"] or ""),
                            subject=str(question["subject"] or ""),
                            chapter=str(question["chapter"] or ""),
                            has_image=bool(question["image_file_id"]),
                            source="All-Day Quiz",
                            question_obj=question,
                        ),
                        timeout=25.0,
                    )
                    if not _ad_ok:
                        is_valid = False
                        review_reason = _ad_rsn
                except Exception as _ad_g_exc:
                    log.warning("All-Day Answer Guard check error for Q#%s: %s", qid, _ad_g_exc)

            if not is_valid:
                log.warning(
                    "All-Day Quiz config %s skipped question %s after AI/local review: %s",
                    config_id, qid, review_reason,
                )
                async with SessionLocal() as review_s:
                    await ensure_schema(review_s)
                    await review_s.execute(
                        text("UPDATE all_day_quiz_configs SET next_index=next_index+1 WHERE id=:i AND next_index=:idx AND send_state='ready'"),
                        {"i": config_id, "idx": idx},
                    )
                    await review_s.commit()
                continue

            poll_number = idx + 1
            poll_total = len(ids)
            poll_text = str(question["question_text"] or "").strip()
            question_label = f"{poll_number}/{poll_total}• "
            numbered_question = question_label + poll_text
            # Telegram quiz-poll question limit is 300 characters. Keep short
            # stems inside the poll; publish long stems as a separate message.
            # ELISHA_SMART_AUTOCARD_ALLDAY_V1: Auto NEET Card PNG when >300 chars or option >100 chars!
            from app.services.neet_question_card import (
                render_neet_question_card_bytes,
                should_use_question_card,
            )
            option_texts = [str(question[x] or "") for x in ("option_a","option_b","option_c","option_d")]
            long_question = should_use_question_card(numbered_question, option_texts)
            poll_question = (
                f"{poll_number}/{poll_total}• Pick your answer from the card above 👆"
                if long_question else numbered_question
            )
            poll_options = await build_poll_options(
                "all_day_quiz",
                ["A", "B", "C", "D"] if long_question else option_texts,
            )
            kwargs={"chat_id":int(cfg["chat_id"]),"question":poll_question,"options":poll_options,"type":"quiz","correct_option_id":ord(str(question["correct_option"]).upper())-ord("A"),"is_anonymous":False,"allows_multiple_answers":False,"message_thread_id":(int(cfg["thread_id"]) or None)}
            if question["image_file_id"]:
                try: await bot.send_photo(chat_id=cfg["chat_id"],photo=question["image_file_id"],caption=f"📚 {question['subject']} · {question['chapter']}",message_thread_id=(int(cfg["thread_id"]) or None))
                except TelegramError: pass
            # Persist intent before the network call. If the process dies in the
            # send/commit window, recovery pauses for manual inspection instead of
            # blindly posting a potentially duplicated question.
            async with SessionLocal() as s:
                await ensure_schema(s)
                sent_state = await s.execute(
                    text("UPDATE all_day_quiz_configs SET send_state='sending', pending_question_id=:q WHERE id=:i AND active=1 AND status='running' AND send_state='ready'"),
                    {"q": qid, "i": config_id},
                )
                await s.commit()
                if sent_state.rowcount != 1:
                    return
            # Publish the live announcement BEFORE the first question poll.
            if not int(cfg.get("announcement_sent") or 0):
                async with SessionLocal() as announce_s:
                    await ensure_schema(announce_s)
                    marker = await announce_s.execute(text("SELECT announcement_sent FROM all_day_quiz_configs WHERE id=:i"), {"i": config_id})
                    already_sent = bool((marker.first() or [0])[0])
                if not already_sent:
                    subjects_for_announcement = json.loads(cfg.get("subjects_json") or "[]")
                    pairs_for_announcement = json.loads(cfg.get("chapter_pairs_json") or "[]")
                    grouped_announcement = {}
                    for pair in pairs_for_announcement:
                        if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                            sub, chapter = str(pair[0]).strip(), str(pair[1]).strip()
                        elif isinstance(pair, dict):
                            sub, chapter = str(pair.get("subject") or "").strip(), str(pair.get("chapter") or "").strip()
                        else:
                            raw_pair = str(pair).strip()
                            sub, chapter = raw_pair.split("|", 1) if "|" in raw_pair else ("Selected Chapters", raw_pair)
                        if chapter:
                            grouped_announcement.setdefault(sub or "Selected Chapters", [])
                            if chapter not in grouped_announcement[sub or "Selected Chapters"]:
                                grouped_announcement[sub or "Selected Chapters"].append(chapter)
                    # ELISHA_ADQ_ANNOUNCE_V80: live configured interval + dynamic posting-till time + 3:30 AM drop note
                    _now_ist_ann = datetime.now(ALL_DAY_TIMEZONE)
                    today_label = _now_ist_ann.strftime("%d %b")
                    _dl_ann = _next_all_day_deadline(_now_ist_ann)
                    try:
                        from app.handlers.all_day_pro_controls import get_all_day_interval_seconds as _ad_ann_iv, fmt_interval_label as _ad_ann_fmt
                        _ann_iv_sec = _ad_ann_iv(int(cfg.get("owner_id") or 0), INTERVAL_SECONDS)
                        _ann_iv_lbl = _ad_ann_fmt(_ann_iv_sec)
                    except Exception:
                        _ann_iv_sec = INTERVAL_SECONDS
                        _ann_iv_lbl = f"{INTERVAL_SECONDS // 60} min"
                    _est_end_ist = min(_dl_ann, _now_ist_ann + timedelta(seconds=max(0, len(ids) - 1) * _ann_iv_sec))
                    _post_till_lbl = _est_end_ist.strftime("%I:%M %p")
                    _sub_clean = [str(x).strip() for x in subjects_for_announcement if str(x).strip()]
                    if not _sub_clean:
                        _sub_clean = [s for s in grouped_announcement.keys() if s and s != "Selected Chapters"]
                    all_chapters_announcement = [c for values in grouped_announcement.values() for c in values]
                    if len(_sub_clean) == 1 and len(all_chapters_announcement) == 1:
                        announcement_title = f"{_sub_clean[0]} — {all_chapters_announcement[0]} (All-Day)"
                    elif len(_sub_clean) == 1:
                        announcement_title = f"{_sub_clean[0]} (All-Day)"
                    elif len(_sub_clean) >= 2:
                        announcement_title = f"Daily Mix: {' + '.join(_sub_clean[:4])} (All-Day)"
                    else:
                        announcement_title = "Daily Mix (All-Day)"
                    announcement_lines = [
                        "🌙 <b>𝗔𝗟𝗟-𝗗𝗔𝗬 𝗤𝗨𝗜𝗭 𝗟𝗜𝗩𝗘</b> 🌙",
                        "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄", "",
                        f"<b>{escape(announcement_title)} — {escape(today_label)}</b>", "",
                        f"🔢 <b>{len(ids)} questions</b>  ·  ⏱ one every <b>{escape(_ann_iv_lbl)}</b>  ·  📮 posting till <b>{escape(_post_till_lbl)}</b>",
                        "🌅 Every question stays open till <b>3:30 AM</b> — leaderboard + PDF drop then", "",
                        "<b>📚 CHAPTERS BY SUBJECT</b>"]
                    for sub, chapters in grouped_announcement.items():
                        announcement_lines.extend([f"<b>{escape(sub)}</b>", "<blockquote expandable>" + "\n".join("• " + escape(c) for c in chapters) + "</blockquote>"])
                    announcement_lines.extend(["", "Let the questions roll—keep answering all day! 🚀🔥"])
                    try:
                        from app.handlers.group_ui_studio import _ACTIVE_KEY
                        ui_token = _ACTIVE_KEY.set("group_all_day_quiz_alert_v1")
                        try:
                            await bot.send_message(chat_id=int(cfg["chat_id"]), message_thread_id=(int(cfg["thread_id"]) or None), text="\n".join(announcement_lines), parse_mode="HTML")
                        finally:
                            _ACTIVE_KEY.reset(ui_token)
                        async with SessionLocal() as announce_s:
                            await ensure_schema(announce_s)
                            await announce_s.execute(text("UPDATE all_day_quiz_configs SET announcement_sent=1 WHERE id=:i"), {"i": config_id})
                            await announce_s.commit()
                    except TelegramError:
                        log.exception("Could not post pre-question All-Day announcement for config %s", config_id)
                        # Do not let a poll appear before its required announcement.
                        raise

            # Send full stems before the native poll for statement/A-R formats.
            # The existing send_state guard keeps recovery from duplicating a
            # partially delivered question if Telegram/network fails here.
            if long_question:
                _ad_card = await asyncio.to_thread(
                    render_neet_question_card_bytes,
                    poll_text,
                    option_texts,
                    q_num=poll_number,
                    total_q=poll_total,
                    subject=str(question.get("subject") or ""),
                    chapter=str(question.get("chapter") or ""),
                )
                await bot.send_photo(
                    chat_id=int(cfg["chat_id"]),
                    photo=_ad_card,
                    message_thread_id=(int(cfg["thread_id"]) or None),
                )
            poll=await bot.send_poll(**kwargs)
            options=json.dumps([question[x] for x in ("option_a","option_b","option_c","option_d")],ensure_ascii=False)
            async with SessionLocal() as s:
                await ensure_schema(s)
                await s.execute(text("INSERT OR REPLACE INTO all_day_quiz_poll_tracking(poll_id,config_id,chat_id,thread_id,question_id,question_text,correct_option,explanation,options_json,message_id) VALUES(:p,:c,:chat,:t,:q,:text,:a,:e,:o,:m)"),{"p":poll.poll.id,"c":config_id,"chat":cfg["chat_id"],"t":cfg["thread_id"],"q":qid,"text":question["question_text"],"a":question["correct_option"],"e":question["explanation"],"o":options,"m":poll.message_id})
                await s.execute(text("UPDATE all_day_quiz_configs SET next_index=next_index+1,current_poll_id=:p,send_state='ready',pending_question_id=NULL WHERE id=:i"),{"p":poll.poll.id,"i":config_id});await s.commit()
            # Separate reply message with callback; callback checks each user's answer.
            # ELISHA_ADQ_REPORT_BTN_V79: Detailed Solution + Red Report (answer-first locked)
            try:
                from app.handlers.all_day_pro_controls import get_report_button_enabled as _ad_rep_on
                from app.services.all_day_report_pro import build_poll_action_keyboard as _ad_poll_kb
                _poll_act_kb = _ad_poll_kb(str(poll.poll.id), include_report=_ad_rep_on(int(cfg.get("owner_id") or 0)))
            except Exception:
                _poll_act_kb = InlineKeyboardMarkup([[InlineKeyboardButton("📝 Detailed Solution", callback_data=f"all_day_exp:{poll.poll.id}", style="success")]])
            # ELISHA_ADQ_SAFE_REPLY_V79_1: guaranteed delivery with unstyled fallback so runner never crashes!
            _rep_txt = f"📝 <b>{escape(str(question['subject']))}</b> · <b>{escape(str(question['chapter']))}</b>\nAnswer the poll first, then tap below for solution or report."
            try:
                await bot.send_message(chat_id=cfg["chat_id"], text=_rep_txt, parse_mode="HTML", reply_to_message_id=poll.message_id, message_thread_id=(int(cfg["thread_id"]) or None), reply_markup=_poll_act_kb)
            except Exception as _rep_exc:
                log.warning("All-Day reply card styled send failed (%s) — retrying with plain buttons.", _rep_exc)
                try:
                    from app.services.all_day_report_pro import build_poll_action_keyboard as _ad_poll_kb_p
                    from app.handlers.all_day_pro_controls import get_report_button_enabled as _ad_rep_on_p
                    _plain_kb = _ad_poll_kb_p(str(poll.poll.id), include_report=_ad_rep_on_p(int(cfg.get("owner_id") or 0)), use_style=False)
                    await bot.send_message(chat_id=cfg["chat_id"], text=_rep_txt, parse_mode="HTML", reply_to_message_id=poll.message_id, message_thread_id=(int(cfg["thread_id"]) or None), reply_markup=_plain_kb)
                except Exception as _rep_exc2:
                    log.warning("All-Day reply card fallback skipped: %s", _rep_exc2)

            last_waited_poll_id = str(poll.poll.id)
            # ELISHA_ADQ_LOOP2_DYN_V79_1: dynamic interval re-check + instant Post-Next-Now + live countdown
            from app.services.all_day_report_pro import set_runner_phase as _ad_phase2, wait_or_skip_all_day as _ad_wait_skip
            _post_mono = asyncio.get_running_loop().time()
            while True:
                try:
                    from app.handlers.all_day_pro_controls import get_all_day_interval_seconds as _ad_get_iv2
                    _ad_iv = _ad_get_iv2(int(cfg.get("owner_id") or 0), INTERVAL_SECONDS)
                except Exception:
                    _ad_iv = INTERVAL_SECONDS
                left = (_post_mono + _ad_iv) - asyncio.get_running_loop().time()
                if left <= 0:
                    break
                import time as _t_ad2
                _ad_phase2(config_id, "waiting", next_at=_t_ad2.monotonic() + left)
                async with SessionLocal() as check_s:
                    await ensure_schema(check_s)
                    state_r = await check_s.execute(text("SELECT status, active FROM all_day_quiz_configs WHERE id=:i"), {"i": config_id})
                    state = state_r.first()
                if not state or not int(state[1]):
                    return
                if state[0] == "finishing":
                    break
                if state[0] != "running":
                    return
                if await _ad_wait_skip(config_id, min(3.0, left)):
                    break
        # Close all tracked Telegram polls at the deadline/finalization.
        async with SessionLocal() as close_s:
            await ensure_schema(close_s)
            poll_rows = await close_s.execute(text("SELECT message_id FROM all_day_quiz_poll_tracking WHERE config_id=:i"), {"i": config_id})
            poll_message_ids = [int(x[0]) for x in poll_rows.fetchall() if x[0]]
        for poll_message_id in poll_message_ids:
            try:
                await bot.stop_poll(chat_id=int(finished["chat_id"]), message_id=poll_message_id)
            except TelegramError:
                log.exception("Could not close All-Day Quiz poll message %s", poll_message_id)

        # ELISHA_ADQ_RESULT_PDF_V80: 3:30 AM Leaderboard + Full ELISHA Branded Practice Paper PDF
        async with SessionLocal() as s:
            r = await s.execute(
                text(
                    "SELECT a.user_id AS user_id, "
                    "CASE WHEN COUNT(e.id) > 0 THEN COALESCE(SUM(e.applied_delta), 0) ELSE COALESCE(SUM(a.points), 0) END AS points, "
                    "SUM(a.is_correct) AS correct, COUNT(*) AS attempted "
                    "FROM all_day_quiz_answers a "
                    "JOIN all_day_quiz_poll_tracking p ON p.poll_id=a.poll_id "
                    "LEFT JOIN points_wallet_events e ON e.chat_id=p.chat_id AND e.user_id=a.user_id "
                    "AND e.source_type='all_day_quiz' AND e.source_id=CAST(a.poll_id AS TEXT) "
                    "WHERE p.config_id=:i "
                    "GROUP BY a.user_id ORDER BY points DESC, correct DESC, attempted DESC"
                ),
                {"i": config_id},
            )
            rows = r.mappings().all()
        subjects = json.loads(finished.get("subjects_json") or "[]")
        chapter_pairs = json.loads(finished.get("chapter_pairs_json") or "[]")
        grouped = {}
        for item in chapter_pairs:
            subject = ""
            chapter = ""
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                subject, chapter = str(item[0]).strip(), str(item[1]).strip()
            elif isinstance(item, dict):
                subject = str(item.get("subject") or "").strip()
                chapter = str(item.get("chapter") or "").strip()
            else:
                value = str(item).strip()
                if "|" in value:
                    subject, chapter = (part.strip() for part in value.split("|", 1))
                elif value:
                    chapter = value
            if chapter:
                key = subject or "Other"
                grouped.setdefault(key, [])
                if chapter not in grouped[key]:
                    grouped[key].append(chapter)

        ids = json.loads(finished.get("question_ids_json") or "[]")
        total_questions = len(ids)
        async with SessionLocal() as count_s:
            await ensure_schema(count_s)
            count_r = await count_s.execute(
                text("SELECT COUNT(*) FROM all_day_quiz_poll_tracking WHERE config_id=:i"),
                {"i": int(finished["id"])},
            )
            posted_questions = min(int(count_r.scalar_one() or 0), total_questions)

        started_date = str(finished.get("started_at") or "")[:10] or datetime.now(ALL_DAY_TIMEZONE).strftime("%Y-%m-%d")
        finished_date = str(finished.get("finished_at") or "")[:10] or started_date
        try:
            _s_dt = datetime.strptime(started_date, "%Y-%m-%d")
            _short_date = _s_dt.strftime("%d %b")
            _full_date = _s_dt.strftime("%d %b %Y")
        except Exception:
            _now_d = datetime.now(ALL_DAY_TIMEZONE)
            _short_date = _now_d.strftime("%d %b")
            _full_date = _now_d.strftime("%d %b %Y")

        _clean_subs = [str(x).strip() for x in subjects if str(x).strip()] or list(grouped.keys())
        _all_chaps_res = [c for chs in grouped.values() for c in chs]
        if len(_clean_subs) == 1 and len(_all_chaps_res) == 1:
            _pretty_title = f"{_clean_subs[0]} — {_all_chaps_res[0]} (All-Day) — {_short_date}"
        elif len(_clean_subs) == 1:
            _pretty_title = f"{_clean_subs[0]} (All-Day) — {_short_date}"
        elif len(_clean_subs) >= 2:
            _pretty_title = f"Daily Mix: {' + '.join(_clean_subs[:4])} (All-Day) — {_short_date}"
        else:
            _pretty_title = f"Daily Mix (All-Day) — {_short_date}"

        _closed_line = (
            "🌅 Answering closed at 3:30 AM — here's how everyone did!"
            if _deadline_reached(finished.get("deadline_at"))
            else "🏁 Answering closed — here's how everyone did!"
        )
        lines = [
            "✨ <b>ELISHA QUIZZES LEADERBOARD</b>",
            f"<b>{escape(_pretty_title)} — {escape(_full_date)}</b>",
            f"{posted_questions} question(s) posted.",
            _closed_line,
            "",
            "🏆 <b>Leaderboard:</b>",
        ]
        if not rows:
            lines.append("No answers were submitted.")
        else:
            medals = ["🥇", "🥈", "🥉"]
            for rank, row in enumerate(rows[:25], 1):
                try:
                    chat_member = await bot.get_chat_member(finished["chat_id"], int(row["user_id"]))
                    user = chat_member.user
                    name = " ".join(x for x in [user.first_name, user.last_name] if x) or user.username or f"User {row['user_id']}"
                except TelegramError:
                    name = f"User {row['user_id']}"

                attempted = int(row["attempted"] or 0)
                correct = int(row["correct"] or 0)
                accuracy = round(correct / attempted * 100) if attempted else 0
                filled = round(accuracy / 100 * 10)
                bar = "▬" * filled + "▭" * (10 - filled)
                label = medals[rank - 1] if rank <= 3 else f"{rank}."
                lines.append(f"{label} <b>{escape(name)}</b> — {int(row['points'] or 0)} pts")
                lines.append(f"   {bar} {correct}/{attempted} ({accuracy}%)")

        await bot.send_message(
            chat_id=finished["chat_id"],
            text="\n".join(lines)[:4050],
            parse_mode="HTML",
            message_thread_id=(int(finished["thread_id"]) or None),
        )

        from app.services.all_day_quiz_pdf import build_answer_key_pdf
        async with SessionLocal() as pdf_s:
            await ensure_schema(pdf_s)
            qrows = await pdf_s.execute(
                text(
                    "SELECT p.question_id, p.question_text, p.options_json, p.correct_option, "
                    "COALESCE(NULLIF(TRIM(ae.explanation), ''), NULLIF(TRIM(p.explanation), ''), NULLIF(TRIM(qb.explanation), '')) AS best_explanation "
                    "FROM all_day_quiz_poll_tracking p "
                    "LEFT JOIN all_day_quiz_ai_explanations ae ON ae.question_id=p.question_id "
                    "LEFT JOIN question_bank qb ON qb.id=p.question_id "
                    "WHERE p.config_id=:i ORDER BY p.created_at, p.poll_id"
                ),
                {"i": config_id},
            )
            answer_items = []
            for qrow in qrows.mappings().all():
                try:
                    opts = json.loads(qrow["options_json"] or "[]")
                except (TypeError, ValueError):
                    opts = []
                answer_items.append({
                    "question_id": qrow["question_id"],
                    "question": qrow["question_text"],
                    "options": opts,
                    "correct_option": qrow["correct_option"],
                    "explanation": qrow["best_explanation"] or "Verify the core NCERT concept and eliminate the incorrect options.",
                })

        import re as _re_pdf
        _clean_fn = _re_pdf.sub(r"[^A-Za-z0-9_+\- ]+", "", _pretty_title).strip()
        _clean_fn = _re_pdf.sub(r"\s+", " ", _clean_fn)[:72] or "ELISHA All-Day Practice Paper"
        _pdf_filename = f"ELISHA {_clean_fn}.pdf"

        def _sub_icon(sname: str) -> str:
            sl = sname.lower()
            if "phys" in sl: return "🧪"
            if "bot" in sl: return "🌿"
            if "zoo" in sl or "bio" in sl: return "🧬"
            if "chem" in sl: return "⚗️"
            if "math" in sl: return "📐"
            return "📖"

        _cap_lines = [
            "✨ <b>ELISHA QUIZZES</b>",
            f"📘 <b>{escape(_pretty_title)}</b>",
            "<i>Results &amp; Solutions</i>",
            "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄",
            f"🏷 Practice Set  ·  🗓 {escape(_full_date)}",
            f"📝 {posted_questions} question(s)  ·  🎯 {posted_questions * 4} marks  ·  ⏱ ~{max(5, posted_questions)} min",
            "",
            "📚 <b>Syllabus</b>",
        ]
        for _sub_k, _ch_list in list(grouped.items())[:5]:
            _cap_lines.append(f"{_sub_icon(_sub_k)} <b>{escape(_sub_k)}</b>")
            _ch_str = "\n".join(f"• {escape(c)}" for c in _ch_list[:5])
            if len(_ch_list) > 5:
                _ch_str += f"\n• +{len(_ch_list) - 5} more"
            _cap_lines.append(f"<blockquote expandable>{_ch_str}</blockquote>")
        _cap_lines.extend([
            "",
            "📘 <b>Inside this paper</b>",
            "<blockquote>Question paper · Scorecard · OMR key\nDetailed solutions · Weak-spot finder</blockquote>",
            "<i>Attempt first, peek later. Notes padhna aadha kaam hai!</i>",
        ])
        _pdf_caption = "\n".join(_cap_lines)
        if len(_pdf_caption) > 1000:
            _pdf_caption = (
                "✨ <b>ELISHA QUIZZES</b>\n"
                f"📘 <b>{escape(_pretty_title)}</b>\n"
                "<i>Results &amp; Solutions</i>\n"
                "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄\n"
                f"🏷 Practice Set  ·  🗓 {escape(_full_date)}\n"
                f"📝 {posted_questions} question(s)  ·  🎯 {posted_questions * 4} marks  ·  ⏱ ~{max(5, posted_questions)} min\n\n"
                "📘 <b>Inside this paper</b>\n"
                "<blockquote>Question paper · Scorecard · OMR key\nDetailed solutions · Weak-spot finder</blockquote>\n"
                "<i>Attempt first, peek later. Notes padhna aadha kaam hai!</i>"
            )

        with tempfile.TemporaryDirectory(prefix="elisha_allday_") as tmpdir:
            qa_path = await asyncio.to_thread(
                build_answer_key_pdf,
                tmpdir,
                _pretty_title,
                answer_items,
                started_date,
                finished_date,
                subjects=_clean_subs,
                chapter_groups=grouped,
                total_selected=total_questions,
                posted_count=posted_questions,
                display_date=_full_date,
                output_filename=_pdf_filename,
            )
            thread_id = int(finished["thread_id"]) or None
            with open(qa_path, "rb") as pdf_file:
                await bot.send_document(
                    chat_id=finished["chat_id"],
                    document=pdf_file,
                    filename=_pdf_filename,
                    caption=_pdf_caption,
                    parse_mode="HTML",
                    message_thread_id=thread_id,
                )
    except asyncio.CancelledError:
        raise
    except Exception:
        # Let the guarded runner apply retry/backoff and inspect send_state.
        log.exception("All-Day Quiz runner failed for config %s", config_id)
        raise

async def is_all_day_poll(poll_id: str) -> bool:
    """Return whether a Telegram poll belongs to All-Day Quiz.

    Telegram can deliver an answer immediately after send_poll(), before the
    tracking row commits. Retry briefly so that answer is not misrouted to the
    normal quiz scorer.
    """
    for attempt in range(26):
        async with SessionLocal() as s:
            result = await s.execute(
                text("SELECT 1 FROM all_day_quiz_poll_tracking WHERE poll_id=:p"),
                {"p": str(poll_id)},
            )
            if result.first() is not None:
                return True
        if attempt < 25:
            await asyncio.sleep(0.2)

    # Unknown poll plus an in-flight All-Day send is ambiguous.
    # Return None so callers do not misroute it to normal quiz scoring.
    async with SessionLocal() as s:
        pending = await s.execute(text(
            "SELECT 1 FROM all_day_quiz_configs "
            "WHERE active=1 AND send_state='sending' LIMIT 1"
        ))
        if pending.first() is not None:
            return None
    return False


async def handle_all_day_poll_answer(poll_answer, context) -> bool:
    poll_id=str(poll_answer.poll_id or "")
    if not poll_id:return False
    selected=chr(ord('A')+poll_answer.option_ids[0]) if poll_answer.option_ids else None
    async with SessionLocal() as s:
        await ensure_schema(s)
        r=await s.execute(text("SELECT config_id,chat_id,correct_option FROM all_day_quiz_poll_tracking WHERE poll_id=:p"),{"p":poll_id}); row=r.first()
        if not row:return False

        # Ignore answers on historical polls once their All-Day Quiz has ended.
        state_r = await s.execute(
            text("SELECT status, active FROM all_day_quiz_configs WHERE id=:i"),
            {"i": int(row[0])},
        )
        state = state_r.first()
        if not state or not int(state[1]) or state[0] != "running":
            return True

        if selected is None:return True
        correct=selected==str(row[2]).upper(); points=4 if correct else -1
        r=await s.execute(text("INSERT OR IGNORE INTO all_day_quiz_answers(poll_id,user_id,selected_option,is_correct,points) VALUES(:p,:u,:s,:c,:n)"),{"p":poll_id,"u":poll_answer.user.id,"s":selected,"c":int(correct),"n":points})
        inserted=r.rowcount==1
        if inserted: await apply_wallet_delta(s,int(row[1]),poll_answer.user.id,"all_day_quiz",poll_id,points)
        await s.commit()
        if not inserted:return True
        t=await s.execute(text("SELECT COALESCE(SUM(a.points),0) FROM all_day_quiz_answers a JOIN all_day_quiz_poll_tracking p ON p.poll_id=a.poll_id WHERE p.chat_id=:c AND a.user_id=:u AND date(a.created_at,'localtime')=date('now','localtime')"),{"c":row[1],"u":poll_answer.user.id}); daily=int(t.scalar_one() or 0)
        c=await s.execute(text("SELECT COALESCE(SUM(points),0) FROM all_day_quiz_answers a JOIN all_day_quiz_poll_tracking p ON p.poll_id=a.poll_id WHERE p.config_id=:i AND a.user_id=:u"),{"i":row[0],"u":poll_answer.user.id}); total=int(c.scalar_one() or 0)
    user=poll_answer.user; name=" ".join(x for x in [user.first_name,user.last_name] if x) or user.username or f"User {user.id}"
    try:
        sent = await context.bot.send_message(
            chat_id=row[1],
            message_thread_id=await _thread_for_poll(poll_id),
            text=(
                f"👤 <a href=\"tg://user?id={user.id}\">{escape(name)}</a>\n"
                + (" ✅ Correct" if correct else "❌ Incorrect")
                + " · " + ("+4" if correct else "-1") + " points\n"
                + f"🏆 Quiz total: {total} · Today's total: {daily}"
            ),
            parse_mode="HTML",
        )
        context.application.create_task(
            _delete_all_day_result_after(context.bot, sent.chat_id, sent.message_id),
            name=f"all-day-result-delete-{sent.message_id}",
        )
    except TelegramError as exc:
        log.warning("Could not send All-Day result message: %s", exc)
    return True

async def _delete_all_day_result_after(bot, chat_id, message_id):
    await asyncio.sleep(5)
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except TelegramError as exc:
        log.warning("All-Day result deletion failed: %s", exc)


async def _thread_for_poll(poll_id):
    async with SessionLocal() as s:
        r=await s.execute(text("SELECT thread_id FROM all_day_quiz_poll_tracking WHERE poll_id=:p"),{"p":poll_id}); x=r.first(); return int(x[0]) if x else None

async def recover_all_day_quizzes(application):
    """Resume only explicitly running quizzes; never start registered configs."""
    await _ensure()
    async with SessionLocal() as session:
        result = await session.execute(text(
            "SELECT id,status FROM all_day_quiz_configs "
            "WHERE active=1 AND status IN ('running','paused') ORDER BY id"
        ))
        recovered = [(int(row[0]), str(row[1])) for row in result.fetchall()]

    for config_id, status in recovered:
        _start_deadline_watcher(application, config_id)
        if status == "running":
            application.create_task(_run_config_guarded(application.bot, config_id), name=f"all-day-quiz-recovery-{config_id}")

