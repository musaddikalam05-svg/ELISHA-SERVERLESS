"""ELISHA Study Tracker: per-user study logs, dashboards and reminders."""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import os
import asyncio
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, date, timedelta
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, InputFile, User
from telegram.ext import Application, CallbackQueryHandler, ContextTypes, MessageHandler, PollAnswerHandler, PollHandler, filters

from app.handlers.api_keys import OWNER_ID
IST = ZoneInfo("Asia/Kolkata")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
PRIVATE_START_REGISTRY = PROJECT_ROOT / "data" / "scholars_dm_recipients.json"
# Use the same SQLite file as the main ELISHA bot (app/db/session.py).
DB_PATH = Path("quiz_bot.db").resolve()
LEGACY_DB_PATH = PROJECT_ROOT / "data" / "study_tracker.sqlite3"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def _db():
    """Short-lived SQLite connection with explicit commit/rollback/close."""
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _save_poll_session(user_id: int, quiz: dict) -> None:
    """Persist the active native-poll practice so a process restart can recover it."""
    payload = json.dumps(quiz, ensure_ascii=False, separators=(",", ":"), default=str)
    with _db() as c:
        c.execute(
            "INSERT INTO tracker_active_poll_sessions(user_id,poll_id,poll_message_id,session_json,updated_at) "
            "VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
            "poll_id=excluded.poll_id,poll_message_id=excluded.poll_message_id,"
            "session_json=excluded.session_json,updated_at=excluded.updated_at",
            (int(user_id), str(quiz.get("poll_id") or ""), quiz.get("poll_message_id"), payload,
             _now().isoformat(timespec="seconds")),
        )


def _load_poll_session(user_id: int) -> dict | None:
    with _db() as c:
        row = c.execute(
            "SELECT session_json FROM tracker_active_poll_sessions WHERE user_id=?",
            (int(user_id),),
        ).fetchone()
    if not row:
        return None
    try:
        quiz = json.loads(row["session_json"])
        return quiz if isinstance(quiz, dict) and isinstance(quiz.get("questions"), list) else None
    except (TypeError, ValueError, json.JSONDecodeError):
        return None


def _delete_poll_session(user_id: int) -> None:
    with _db() as c:
        c.execute("DELETE FROM tracker_active_poll_sessions WHERE user_id=?", (int(user_id),))


def _restore_poll_session(user_id: int, context) -> dict | None:
    quiz = context.application.user_data.get(int(user_id), {}).get("study_poll_quiz")
    if not quiz:
        quiz = _load_poll_session(user_id)
        if quiz is not None:
            context.application.user_data[int(user_id)]["study_poll_quiz"] = quiz
    if quiz and quiz.get("poll_id"):
        context.application.bot_data.setdefault("study_poll_map", {})[str(quiz["poll_id"])] = int(user_id)
    return quiz


def _now():
    return datetime.now(IST)


def _fmt_time(value: str) -> str:
    try:
        return datetime.strptime(value, "%H:%M").strftime("%-I:%M %p")
    except Exception:
        return value


def calculate_quiz_score(correct: int, wrong: int, skipped: int) -> int:
    """NEET-style tracker scoring: +4 correct, -1 wrong, 0 skipped."""
    if min(correct, wrong, skipped) < 0:
        raise ValueError("Question counts cannot be negative")
    return correct * 4 - wrong


def _parse_time(value: str) -> str | None:
    raw = value.strip().upper().replace(" ", "")
    for fmt in ("%I:%M%p", "%I%p", "%H:%M"):
        try:
            return datetime.strptime(raw, fmt).strftime("%H:%M")
        except ValueError:
            continue
    return None


def init_db():
    with _db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS tracker_users(
            user_id INTEGER PRIMARY KEY, name TEXT NOT NULL DEFAULT '', username TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL, last_seen TEXT NOT NULL, group_id INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS tracker_settings(
            user_id INTEGER PRIMARY KEY, reminders INTEGER NOT NULL DEFAULT 0,
            daily_target INTEGER NOT NULL DEFAULT 360, playback REAL NOT NULL DEFAULT 1.5,
            notes_minutes INTEGER NOT NULL DEFAULT 0, revision_minutes INTEGER NOT NULL DEFAULT 30,
            last_dm_sent TEXT NOT NULL DEFAULT '', batch_name TEXT NOT NULL DEFAULT 'Yakeen 2.0 2027',
            start_date TEXT NOT NULL DEFAULT '', target_date TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS tracker_subjects(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            name TEXT NOT NULL, teacher TEXT NOT NULL DEFAULT '', UNIQUE(user_id,name)
        );
        CREATE TABLE IF NOT EXISTS tracker_logs(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            subject TEXT NOT NULL, minutes INTEGER NOT NULL, log_date TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'study', units INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tracker_groups(
            chat_id INTEGER PRIMARY KEY, title TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 0,
            last_sent TEXT NOT NULL DEFAULT '', group_time TEXT NOT NULL DEFAULT '19:00', dm_time TEXT NOT NULL DEFAULT '20:00', message_html TEXT NOT NULL DEFAULT '', button_text TEXT NOT NULL DEFAULT '🎯 TRACK YOUR PREPARATION'
        );
        CREATE TABLE IF NOT EXISTS tracker_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tracker_onboarding(user_id INTEGER PRIMARY KEY, step TEXT NOT NULL DEFAULT 'welcome', completed INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tracker_chapters(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, subject TEXT NOT NULL, chapter TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'not_started', target_date TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, UNIQUE(user_id,subject,chapter));
        CREATE TABLE IF NOT EXISTS tracker_timetable(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, weekday INTEGER NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL, subject TEXT NOT NULL, activity TEXT NOT NULL DEFAULT 'Study');
        CREATE TABLE IF NOT EXISTS tracker_delivery_log(id INTEGER PRIMARY KEY AUTOINCREMENT, target_type TEXT NOT NULL, target_id INTEGER NOT NULL, scheduled_for TEXT NOT NULL, sent_at TEXT NOT NULL, status TEXT NOT NULL, error TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS tracker_quiz_sessions(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, created_at TEXT NOT NULL, question_count INTEGER NOT NULL DEFAULT 0, correct INTEGER NOT NULL DEFAULT 0, wrong INTEGER NOT NULL DEFAULT 0, skipped INTEGER NOT NULL DEFAULT 0, score INTEGER NOT NULL DEFAULT 0, accuracy REAL NOT NULL DEFAULT 0, duration_seconds INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS tracker_quiz_answers(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL, question_id INTEGER NOT NULL, subject TEXT NOT NULL DEFAULT '', chapter TEXT NOT NULL DEFAULT '', selected_option TEXT, correct_option TEXT, seconds_taken INTEGER NOT NULL DEFAULT 0, marked_review INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS tracker_active_poll_sessions(
            user_id INTEGER PRIMARY KEY, poll_id TEXT, poll_message_id INTEGER,
            session_json TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        """)
        user_cols = {r[1] for r in c.execute("PRAGMA table_info(tracker_users)").fetchall()}
        if "group_id" not in user_cols:
            c.execute("ALTER TABLE tracker_users ADD COLUMN group_id INTEGER NOT NULL DEFAULT 0")
        group_cols = {r[1] for r in c.execute("PRAGMA table_info(tracker_groups)").fetchall()}
        if "group_time" not in group_cols:
            c.execute("ALTER TABLE tracker_groups ADD COLUMN group_time TEXT NOT NULL DEFAULT '19:00'")
        if "dm_time" not in group_cols:
            c.execute("ALTER TABLE tracker_groups ADD COLUMN dm_time TEXT NOT NULL DEFAULT '20:00'")
        if "message_html" not in group_cols:
            c.execute("ALTER TABLE tracker_groups ADD COLUMN message_html TEXT NOT NULL DEFAULT ''")
        if "button_text" not in group_cols:
            c.execute("ALTER TABLE tracker_groups ADD COLUMN button_text TEXT NOT NULL DEFAULT '🎯 TRACK YOUR PREPARATION'")
        # Existing installations: switch all previously enabled groups OFF once by default.
        marker = c.execute("SELECT value FROM tracker_meta WHERE key='safe_default_off_v1'").fetchone()
        if marker is None:
            c.execute("UPDATE tracker_groups SET enabled=0")
            c.execute("INSERT INTO tracker_meta(key,value) VALUES('safe_default_off_v1','done')")
        cols = {r[1] for r in c.execute("PRAGMA table_info(tracker_settings)").fetchall()}
        dm_marker = c.execute("SELECT value FROM tracker_meta WHERE key='safe_dm_optin_v1'").fetchone()
        if dm_marker is None:
            c.execute("UPDATE tracker_settings SET reminders=0")
            c.execute("INSERT INTO tracker_meta(key,value) VALUES('safe_dm_optin_v1','done')")
        if "last_dm_sent" not in cols:
            c.execute("ALTER TABLE tracker_settings ADD COLUMN last_dm_sent TEXT NOT NULL DEFAULT ''")
        if "batch_name" not in cols:
            c.execute("ALTER TABLE tracker_settings ADD COLUMN batch_name TEXT NOT NULL DEFAULT 'Yakeen 2.0 2027'")
        if "start_date" not in cols: c.execute("ALTER TABLE tracker_settings ADD COLUMN start_date TEXT NOT NULL DEFAULT ''")
        if "target_date" not in cols: c.execute("ALTER TABLE tracker_settings ADD COLUMN target_date TEXT NOT NULL DEFAULT ''")
        log_cols = {r[1] for r in c.execute("PRAGMA table_info(tracker_logs)").fetchall()}
        if "units" not in log_cols:
            c.execute("ALTER TABLE tracker_logs ADD COLUMN units INTEGER NOT NULL DEFAULT 1")
        answer_cols = {r[1] for r in c.execute("PRAGMA table_info(tracker_quiz_answers)").fetchall()}
        for col, declaration in (("subject", "TEXT NOT NULL DEFAULT ''"), ("chapter", "TEXT NOT NULL DEFAULT ''"), ("seconds_taken", "INTEGER NOT NULL DEFAULT 0"), ("marked_review", "INTEGER NOT NULL DEFAULT 0")):
            if col not in answer_cols: c.execute(f"ALTER TABLE tracker_quiz_answers ADD COLUMN {col} {declaration}")
        subject_cols = {r[1] for r in c.execute("PRAGMA table_info(tracker_subjects)").fetchall()}
        if "teacher" not in subject_cols:
            c.execute("ALTER TABLE tracker_subjects ADD COLUMN teacher TEXT NOT NULL DEFAULT ''")
        # One-way, idempotent migration from the old standalone tracker DB.
        # The legacy file is retained as a rollback backup; no rows are deleted.
        legacy_migrated = c.execute("SELECT value FROM tracker_meta WHERE key='legacy_tracker_migrated_v1'").fetchone()
        if legacy_migrated is None and LEGACY_DB_PATH.exists() and LEGACY_DB_PATH.resolve() != DB_PATH.resolve():
            c.execute("SAVEPOINT legacy_tracker_migration")
            try:
                c.execute("ATTACH DATABASE ? AS legacy_tracker", (str(LEGACY_DB_PATH),))
                legacy_tables = {r[0] for r in c.execute("SELECT name FROM legacy_tracker.sqlite_master WHERE type='table'").fetchall()}
                copy_specs = {
                    "tracker_users": ["user_id", "name", "username", "created_at", "last_seen", "group_id"],
                    "tracker_settings": ["user_id", "reminders", "daily_target", "playback", "notes_minutes", "revision_minutes", "last_dm_sent", "batch_name", "start_date", "target_date"],
                    "tracker_subjects": ["id", "user_id", "name", "teacher"],
                    "tracker_logs": ["id", "user_id", "subject", "minutes", "log_date", "kind", "units", "created_at"],
                    "tracker_groups": ["chat_id", "title", "enabled", "last_sent", "group_time", "dm_time", "message_html", "button_text"],
                    "tracker_meta": ["key", "value"],
                }
                for table, wanted in copy_specs.items():
                    if table not in legacy_tables: continue
                    legacy_cols = {r[1] for r in c.execute(f"PRAGMA legacy_tracker.table_info({table})").fetchall()}
                    target_cols = {r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()}
                    cols = [col for col in wanted if col in legacy_cols and col in target_cols]
                    if not cols: continue
                    quoted = ",".join('"'+col+'"' for col in cols)
                    c.execute(f"INSERT OR IGNORE INTO main.{table} ({quoted}) SELECT {quoted} FROM legacy_tracker.{table}")
                # Imported personal and group reminders must require fresh opt-in.
                c.execute("UPDATE tracker_settings SET reminders=0")
                c.execute("UPDATE tracker_groups SET enabled=0")
                c.execute("INSERT OR REPLACE INTO tracker_meta(key,value) VALUES('legacy_tracker_migrated_v1',?)", (_now().isoformat(timespec="seconds"),))
                # The connection is closed by _db() after commit; SQLite then detaches it.
            except sqlite3.Error as migration_error:
                c.execute("ROLLBACK TO SAVEPOINT legacy_tracker_migration")
                c.execute("RELEASE SAVEPOINT legacy_tracker_migration")
                print(f"STUDY_TRACKER_LEGACY_MIGRATION_ERROR: {migration_error}", flush=True)
            else:
                c.execute("RELEASE SAVEPOINT legacy_tracker_migration")


def _ensure_user(user, group_id=0):
    now = _now().isoformat(timespec="seconds")
    with _db() as c:
        c.execute("INSERT OR IGNORE INTO tracker_users(user_id,name,username,created_at,last_seen,group_id) VALUES(?,?,?,?,?,?)",
                  (user.id, user.full_name or "Student", user.username or "", now, now, int(group_id or 0)))
        c.execute("UPDATE tracker_users SET name=?,username=?,last_seen=?,group_id=CASE WHEN ? != 0 THEN ? ELSE group_id END WHERE user_id=?",
                  (user.full_name or "Student", user.username or "", now, int(group_id or 0), int(group_id or 0), user.id))
        c.execute("INSERT OR IGNORE INTO tracker_settings(user_id) VALUES(?)", (user.id,))
        c.execute("INSERT OR IGNORE INTO tracker_onboarding(user_id,step,completed,updated_at) VALUES(?, 'welcome', 0, ?)", (user.id, now))
        default_subjects = ("Physics", "Physical Chemistry", "Organic Chemistry", "Inorganic Chemistry", "Botany", "Zoology", "Mathematics")
        for subject in default_subjects:
            c.execute("INSERT OR IGNORE INTO tracker_subjects(user_id,name,teacher) VALUES(?,?, '')", (user.id, subject))


def _member_menu(user_id: int | None = None):
    rows = [
        [InlineKeyboardButton("📊 MY PROGRESS", callback_data="study:progress", style="primary"), InlineKeyboardButton("⚡ DAILY UPDATE", callback_data="study:log", style="success")],
        [InlineKeyboardButton("🎯 MY TARGETS", callback_data="study:target", style="primary"), InlineKeyboardButton("🧠 REVISION", callback_data="study:revision")],
        [InlineKeyboardButton("📅 MY TIMETABLE", callback_data="study:subjects"), InlineKeyboardButton("🏆 MY STREAK", callback_data="study:streak", style="success")],
        [InlineKeyboardButton("📚 SUBJECTS & CHAPTERS", callback_data="study:subjects"), InlineKeyboardButton("📅 WEEKLY TIMETABLE", callback_data="study:timetable")],
        [InlineKeyboardButton("⚡ QUESTION PRACTICE", callback_data="study:practice", style="success")],
    ]
    if user_id is not None and _elisha_is_owner(user_id):
        rows.append([InlineKeyboardButton("🏆 QUIZ HISTORY & LEADERBOARD", callback_data="study:history")])
    rows.extend([
        [InlineKeyboardButton("⚙️ CUSTOMIZE TRACKER", callback_data="study:settings")],
        [InlineKeyboardButton("❓ HOW TO USE", callback_data="study:help")],
    ])
    return InlineKeyboardMarkup(rows)


def _dashboard(uid):
    today = _now().date().isoformat()
    week_start = (_now().date() - timedelta(days=_now().date().weekday())).isoformat()
    month_start = _now().date().replace(day=1).isoformat()
    with _db() as c:
        row = c.execute("SELECT daily_target,batch_name FROM tracker_settings WHERE user_id=?", (uid,)).fetchone()
        total = c.execute("SELECT COALESCE(SUM(minutes),0) n FROM tracker_logs WHERE user_id=? AND log_date=?", (uid,today)).fetchone()["n"]
        week = c.execute("SELECT COALESCE(SUM(minutes),0) n FROM tracker_logs WHERE user_id=? AND log_date>=?", (uid,week_start)).fetchone()["n"]
        month = c.execute("SELECT COALESCE(SUM(minutes),0) n FROM tracker_logs WHERE user_id=? AND log_date>=?", (uid,month_start)).fetchone()["n"]
        chapter_counts = c.execute("SELECT COUNT(*) total, SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) completed FROM tracker_chapters WHERE user_id=?", (uid,)).fetchone()
        counts = c.execute("SELECT kind,SUM(units) n FROM tracker_logs WHERE user_id=? AND log_date=? GROUP BY kind", (uid,today)).fetchall()
        subjects = c.execute("SELECT name FROM tracker_subjects WHERE user_id=? ORDER BY id", (uid,)).fetchall()
        overall = c.execute("SELECT COUNT(*) logs, COALESCE(SUM(minutes),0) mins, COUNT(DISTINCT log_date) days FROM tracker_logs WHERE user_id=?", (uid,)).fetchone()
        subject_rows = c.execute("SELECT subject,COALESCE(SUM(minutes),0) mins FROM tracker_logs WHERE user_id=? AND log_date=? GROUP BY subject ORDER BY mins DESC LIMIT 5", (uid,today)).fetchall()
    count_map = {r["kind"]: r["n"] for r in counts}
    target = int(row["daily_target"] if row else 360)
    pct = min(100, int(total * 100 / target)) if target else 0
    filled = pct // 10
    bar = "🟪" * filled + "⬜" * (10-filled)
    return ("✨ <b>ELISHA — MY STUDY TRACKER</b>\n"
            f"🎓 Batch: <b>{row['batch_name'] if row else 'Yakeen 2.0 2027'}</b>\n\n"
            f"🎯 Today's study: <b>{total//60}h {total%60:02d}m</b> / {target//60}h {target%60:02d}m\n"
            f"{bar} <b>{pct}%</b>\n"
            f"🎓 Lectures: <b>{count_map.get('lecture',0)}</b> · 📝 DPPs: <b>{count_map.get('dpp',0)}</b> · 🧠 Revision: <b>{count_map.get('revision',0)}</b>\n\n"
            f"📈 This week: <b>{week//60}h {week%60:02d}m</b> · This month: <b>{month//60}h {month%60:02d}m</b>\n"
            f"📚 Chapter progress: <b>{chapter_counts['completed'] or 0}/{chapter_counts['total'] or 0}</b> completed\n"
            f"🏅 Total study logged: <b>{int(overall['mins'])//60}h {int(overall['mins'])%60:02d}m</b>\n"
            f"🔥 Study days: <b>{overall['days']}</b> · 🧬 Subjects: <b>{len(subjects)}</b>\n\n"
            + ("📚 <b>TODAY BY SUBJECT</b>\n" + "\n".join(f"• {r['subject']}: {r['mins']//60}h {r['mins']%60:02d}m" for r in subject_rows) + "\n\n" if subject_rows else "")
            + "Choose what you want to update.")


def _teacher_setup_markup(user_id: int, onboarding: bool = True):
    with _db() as c:
        subs = c.execute(
            "SELECT id,name,teacher FROM tracker_subjects WHERE user_id=? ORDER BY id",
            (user_id,),
        ).fetchall()
    rows = [
        [InlineKeyboardButton(
            f"🧑‍🏫 {r['name'][:24]} · {(r['teacher'] or 'Set teacher')[:18]}",
            callback_data=f"study:teacher:{r['id']}",
        )]
        for r in subs
    ]
    if onboarding:
        rows.append([InlineKeyboardButton("✅ FINISH TEACHERS", callback_data="study:onboard:finish")])
        rows.append([InlineKeyboardButton("⏭ SKIP TEACHERS", callback_data="study:onboard:skip")])
        rows.append([InlineKeyboardButton("⬅️ BACK", callback_data="study:onboard:back")])
    else:
        rows.append([InlineKeyboardButton("➕ ADD SUBJECT", callback_data="study:addsubject")])
        rows.append([InlineKeyboardButton("📚 MANAGE CHAPTERS", callback_data="study:chapters")])
        rows.append([InlineKeyboardButton("⬅️ DASHBOARD", callback_data="study:home")])
    return InlineKeyboardMarkup(rows)


async def _show_teacher_setup(target, user_id: int, onboarding: bool = True):
    title = "STEP 2 OF 5 · SELECT YOUR TEACHERS" if onboarding else "YOUR SUBJECTS & TEACHERS"
    text = (
        "🧑‍🏫 <b>" + title + "</b>\n\n"
        "Select a subject to add or change its teacher. After saving, you will return here "
        "so you can select another subject."
    )
    await target.edit_message_text(text, reply_markup=_teacher_setup_markup(user_id, onboarding), parse_mode="HTML")


async def open_tracker_for_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message
    if not user or not message or update.effective_chat.type != "private":
        return
    group_id = 0
    args = getattr(context, "args", None) or []
    payload = str(args[0]).strip() if args else ""
    # Non-owners may enter the tracker only through its registration deep link
    # sent in a configured group notification (or member reminder).
    if (not _elisha_is_owner(user.id)) and payload not in {"study_tracker", "tracker"} and not payload.startswith("study_tracker_"):
        return
    if payload.startswith("study_tracker_"):
        try:
            group_id = int(payload[len("study_tracker_"):])
        except (TypeError, ValueError):
            return
        if group_id == 0:
            return
    _ensure_user(user, group_id)
    with _db() as c:
        onboarding = c.execute("SELECT step,completed FROM tracker_onboarding WHERE user_id=?", (user.id,)).fetchone()
    if onboarding and not onboarding["completed"]:
        if onboarding["step"] == "batch":
            context.user_data["study_wait"] = "batch"
            await message.reply_text(
                "<b>STEP 1 OF 5 · YOUR BATCH</b>\n\nSend your batch name.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK", callback_data="study:onboard:back"),
                                                    InlineKeyboardButton("❌ CANCEL", callback_data="study:cancel")]]),
                parse_mode="HTML",
            )
        elif onboarding["step"] == "start_date":
            context.user_data["study_wait"] = "start_date"
            await message.reply_text(
                "<b>STEP 3 OF 5 · PREPARATION START DATE</b>\n\nSend YYYY-MM-DD.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK TO TEACHERS", callback_data="study:onboard:teachers"),
                                                    InlineKeyboardButton("❌ CANCEL", callback_data="study:cancel")]]),
                parse_mode="HTML",
            )
        elif onboarding["step"] == "target_date":
            context.user_data["study_wait"] = "target_date"
            await message.reply_text(
                "<b>STEP 4 OF 5 · TARGET COMPLETION DATE</b>\n\nSend YYYY-MM-DD.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK", callback_data="study:onboard:back:start"),
                                                    InlineKeyboardButton("❌ CANCEL", callback_data="study:cancel")]]),
                parse_mode="HTML",
            )
        elif onboarding["step"] == "daily_target":
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("4 HOURS",callback_data="study:onboard:target:240"),InlineKeyboardButton("6 HOURS",callback_data="study:onboard:target:360")],[InlineKeyboardButton("8 HOURS",callback_data="study:onboard:target:480"),InlineKeyboardButton("10 HOURS",callback_data="study:onboard:target:600")],[InlineKeyboardButton("⬅️ BACK",callback_data="study:onboard:back:target")]])
            await message.reply_text("<b>STEP 5 OF 5 · DAILY STUDY TARGET</b>\n\nChoose your daily study target:",reply_markup=kb,parse_mode="HTML")
        elif onboarding["step"] == "teachers":
            await message.reply_text(
                "<b>STEP 2 OF 5 · SELECT YOUR TEACHERS</b>\n\nChoose each subject to set or edit its teacher.",
                reply_markup=_teacher_setup_markup(user.id, True), parse_mode="HTML"
            )
        else:
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("🚀 START SETUP", callback_data="study:onboard:start", style="success")], [InlineKeyboardButton("⏭ SKIP SETUP", callback_data="study:onboard:skip")]])
            await message.reply_text("✨ <b>WELCOME TO YOUR STUDY TRACKER</b>\n\nSet up your batch and teachers. You can edit settings anytime. Optional steps can be skipped.", reply_markup=kb, parse_mode="HTML")
    else:
        active_quiz = _restore_poll_session(user.id, context)
        if active_quiz:
            idx = int(active_quiz.get("index", 0)) + 1
            total = len(active_quiz.get("questions", []))
            await message.reply_text(
                _dashboard(user.id) +
                f"\n\n🔄 <b>ACTIVE PRACTICE FOUND</b>\nQuestion {idx}/{total}. Your previous poll/session can be resumed.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("▶️ RESUME PRACTICE", callback_data="study:poll:resume")],
                    [InlineKeyboardButton("❌ CANCEL PRACTICE", callback_data="study:poll:cancel")],
                    [InlineKeyboardButton("🏠 DASHBOARD", callback_data="study:home")],
                ]), parse_mode="HTML",
            )
        else:
            await message.reply_text(_dashboard(user.id), reply_markup=_member_menu(update.effective_user.id if update.effective_user else None), parse_mode="HTML")


async def tracker_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    user = update.effective_user
    if not q or not user:
        return
    data = q.data or ""
    if data.startswith("study:owner:"):
        if (not _elisha_is_owner(user.id)):
            await q.answer("Owner only", show_alert=True); return
        await _owner_callback(q, context, data)
        return
    if data == "study:history" and (not _elisha_is_owner(user.id)):
        await q.answer("Leaderboard is available to the bot owner only.", show_alert=True)
        return
    if q.message and q.message.chat.type != "private":
        await q.answer("Open your personal tracker in DM first.", show_alert=True); return
    if (not _elisha_is_owner(user.id)):
        with _db() as c:
            registered = c.execute("SELECT 1 FROM tracker_users WHERE user_id=?", (user.id,)).fetchone()
        if not registered:
            await q.answer("Register using the button in your study group notification first.", show_alert=True)
            return
    _ensure_user(user)
    await q.answer()
    if data == "study:onboard:start":
        with _db() as c: c.execute("UPDATE tracker_onboarding SET step='batch',updated_at=? WHERE user_id=?", (_now().isoformat(timespec="seconds"), user.id))
        context.user_data["study_wait"] = "batch"
        await q.edit_message_text("<b>STEP 1 OF 5 · YOUR BATCH</b>\n\nSend your batch name. Example: Yakeen 2.0 – NEET 2027\n\nUse /studycancel to stop this step.", parse_mode="HTML")
    elif data == "study:onboard:back":
        with _db() as c:
            c.execute("UPDATE tracker_onboarding SET step='welcome',updated_at=? WHERE user_id=?", (_now().isoformat(timespec="seconds"), user.id))
        context.user_data.pop("study_wait", None)
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🚀 CONTINUE SETUP", callback_data="study:onboard:start", style="success")],
            [InlineKeyboardButton("⏭ SKIP SETUP", callback_data="study:onboard:skip")],
        ])
        await q.edit_message_text("✨ <b>STUDY TRACKER SETUP</b>\n\nChoose whether to continue or skip the optional setup.", reply_markup=kb, parse_mode="HTML")
    elif data == "study:onboard:teachers":
        context.user_data.pop("study_wait", None)
        await _show_teacher_setup(q, user.id, True)
    elif data == "study:onboard:finish":
        with _db() as c:
            c.execute("UPDATE tracker_onboarding SET step='start_date',updated_at=? WHERE user_id=?", (_now().isoformat(timespec="seconds"), user.id))
        context.user_data["study_wait"] = "start_date"
        await q.edit_message_text(
            "<b>STEP 3 OF 5 · PREPARATION START DATE</b>\n\nSend your start date as YYYY-MM-DD.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK TO TEACHERS", callback_data="study:onboard:teachers"),
                                                InlineKeyboardButton("❌ CANCEL", callback_data="study:cancel")]]),
            parse_mode="HTML",
        )
    elif data == "study:onboard:back:start":
        with _db() as c:
            c.execute("UPDATE tracker_onboarding SET step='start_date',updated_at=? WHERE user_id=?", (_now().isoformat(timespec="seconds"), user.id))
        context.user_data["study_wait"] = "start_date"
        await q.edit_message_text(
            "<b>STEP 3 OF 5 · PREPARATION START DATE</b>\\n\\nSend YYYY-MM-DD.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK TO TEACHERS", callback_data="study:onboard:teachers"),
                                                InlineKeyboardButton("❌ CANCEL", callback_data="study:cancel")]]),
            parse_mode="HTML",
        )
    elif data == "study:onboard:back:target":
        with _db() as c:
            c.execute("UPDATE tracker_onboarding SET step='target_date',updated_at=? WHERE user_id=?", (_now().isoformat(timespec="seconds"), user.id))
            row = c.execute("SELECT target_date FROM tracker_settings WHERE user_id=?", (user.id,)).fetchone()
        context.user_data["study_wait"] = "target_date"
        await q.edit_message_text(
            "<b>STEP 4 OF 5 · TARGET COMPLETION DATE</b>\\n\\nSend YYYY-MM-DD.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK", callback_data="study:onboard:back:start"),
                                                InlineKeyboardButton("❌ CANCEL", callback_data="study:cancel")]]),
            parse_mode="HTML",
        )
    elif data.startswith("study:onboard:target:"):
        try: target = max(60, min(960, int(data.rsplit(":",1)[1])))
        except ValueError: await q.answer("Invalid target"); return
        with _db() as c:
            c.execute("UPDATE tracker_settings SET daily_target=? WHERE user_id=?", (target,user.id))
            c.execute("UPDATE tracker_onboarding SET completed=1,step='completed',updated_at=? WHERE user_id=?", (_now().isoformat(timespec="seconds"), user.id))
        await q.edit_message_text("✅ <b>SETUP COMPLETE</b>\n\nYour profile, batch, teachers, preparation dates and daily target have been saved. You can edit them anytime.", reply_markup=_member_menu(update.effective_user.id if update.effective_user else None), parse_mode="HTML")
    elif data == "study:onboard:skip":
        with _db() as c: c.execute("UPDATE tracker_onboarding SET completed=1,step='completed',updated_at=? WHERE user_id=?", (_now().isoformat(timespec="seconds"), user.id))
        await q.edit_message_text(_dashboard(user.id), reply_markup=_member_menu(update.effective_user.id if update.effective_user else None), parse_mode="HTML")
    elif data == "study:timetable":
        with _db() as c: rows = c.execute("SELECT id,weekday,start_time,end_time,subject,activity FROM tracker_timetable WHERE user_id=? ORDER BY weekday,start_time LIMIT 40", (user.id,)).fetchall()
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        buttons = [[InlineKeyboardButton(f"{days[r['weekday']][:3]} {r['start_time']}–{r['end_time']} · {r['subject'][:18]}", callback_data=f"study:timetable:delete:{r['id']}")] for r in rows]
        buttons.extend([[InlineKeyboardButton("➕ ADD TIMETABLE SLOT", callback_data="study:timetable:add")], [InlineKeyboardButton("⬅️ BACK", callback_data="study:home")]])
        body = "Tap a saved slot to remove it. Add a replacement slot to edit the timetable.\n\n" + (f"Saved slots: {len(rows)}" if rows else "No timetable entries yet.")
        await q.edit_message_text("📅 <b>WEEKLY TIMETABLE</b>\n\n"+body, reply_markup=InlineKeyboardMarkup(buttons), parse_mode="HTML")
    elif data.startswith("study:timetable:delete:"):
        try: slot_id = int(data.rsplit(":",1)[1])
        except ValueError: await q.answer("Invalid timetable slot"); return
        with _db() as c: c.execute("DELETE FROM tracker_timetable WHERE id=? AND user_id=?", (slot_id,user.id))
        await q.answer("Timetable slot removed")
        with _db() as c: rows = c.execute("SELECT id,weekday,start_time,end_time,subject,activity FROM tracker_timetable WHERE user_id=? ORDER BY weekday,start_time LIMIT 40", (user.id,)).fetchall()
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        buttons = [[InlineKeyboardButton(f"{days[r['weekday']][:3]} {r['start_time']}–{r['end_time']} · {r['subject'][:18]}", callback_data=f"study:timetable:delete:{r['id']}")] for r in rows]
        buttons.extend([[InlineKeyboardButton("➕ ADD TIMETABLE SLOT", callback_data="study:timetable:add")], [InlineKeyboardButton("⬅️ BACK", callback_data="study:home")]])
        await q.edit_message_text(f"📅 <b>WEEKLY TIMETABLE</b>\n\nSaved slots: {len(rows)}\nTap a slot to remove it.", reply_markup=InlineKeyboardMarkup(buttons), parse_mode="HTML")
    elif data == "study:timetable:add":
        context.user_data["study_wait"] = "timetable"
        await q.edit_message_text("Send one slot: <b>Monday | 07:00 | 08:00 | Physics | Lecture</b>\nUse 24-hour time. Use /studycancel to stop.", parse_mode="HTML")
    elif data == "study:practice":
        context.user_data.pop("study_wait", None)
        await q.edit_message_text(
            "⚡ <b>NEET QUESTION PRACTICE</b>\n\n"
            "Telegram native Quiz Polls · 4 options · +4/−1/0 scoring\n"
            "Answer explanation after every question. Choose a question count:",
            reply_markup=_practice_count_keyboard(), parse_mode="HTML",
        )
    elif data.startswith("study:practice:count:"):
        choice = data.rsplit(":", 1)[1]
        if choice == "menu":
            await q.edit_message_text("Choose the number of questions:", reply_markup=_practice_count_keyboard())
        elif choice == "custom":
            context.user_data["study_wait"] = "practice_count"
            await q.edit_message_text(
                "✍️ <b>CUSTOM QUESTION COUNT</b>\n\nSend a number from 1 to 200.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK", callback_data="study:practice")],
                                                   [InlineKeyboardButton("❌ CANCEL", callback_data="study:home")]]),
                parse_mode="HTML",
            )
        else:
            try: count = max(1, min(200, int(choice)))
            except ValueError: await q.answer("Invalid question count", show_alert=True); return
            context.user_data["study_practice_count"] = count
            context.user_data.pop("study_wait", None)
            await q.edit_message_text(
                f"🧮 Selected questions: <b>{count}</b>\n\nChoose a timer for each question:",
                reply_markup=_practice_timer_keyboard(), parse_mode="HTML",
            )
    elif data.startswith("study:practice:timer:"):
        choice = data.rsplit(":", 1)[1]
        if choice == "custom":
            context.user_data["study_wait"] = "practice_timer"
            await q.edit_message_text(
                "⏱ <b>CUSTOM QUESTION TIMER</b>\n\nSend 0 for no timer, or 5–600 seconds.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK", callback_data="study:practice:count:menu")],
                                                   [InlineKeyboardButton("❌ CANCEL", callback_data="study:home")]]),
                parse_mode="HTML",
            )
        else:
            try: timer = int(choice)
            except ValueError: await q.answer("Invalid timer", show_alert=True); return
            if timer != 0 and not 5 <= timer <= 600:
                await q.answer("Timer must be 5–600 seconds or 0 for no timer.", show_alert=True); return
            context.user_data["study_practice_timer"] = timer
            context.user_data.pop("study_wait", None)
            await q.edit_message_text(
                f"⏱ Timer: <b>{'No timer' if timer == 0 else str(timer)+' seconds'}</b>\n\nChoose question difficulty:",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(x, callback_data=f"study:practice:difficulty:{x.lower()}")]
                                                   for x in ("Easy", "Medium", "Hard", "Mixed")] +
                                                  [[InlineKeyboardButton("⬅️ BACK", callback_data="study:practice:count:menu")],
                                                   [InlineKeyboardButton("❌ CANCEL", callback_data="study:home")]]),
                parse_mode="HTML",
            )
    elif data == "study:history":
        with _db() as c:
            rows = c.execute(
                "SELECT id,created_at,question_count,correct,wrong,skipped,score,accuracy "
                "FROM tracker_quiz_sessions WHERE user_id=? ORDER BY id DESC LIMIT 8",
                (user.id,),
            ).fetchall()
            leaderboard = c.execute(
                "SELECT u.user_id,u.name,COUNT(s.id) sessions,COALESCE(SUM(s.score),0) score,"
                "COALESCE(AVG(s.accuracy),0) accuracy "
                "FROM tracker_users u JOIN tracker_quiz_sessions s ON s.user_id=u.user_id "
                "GROUP BY u.user_id,u.name ORDER BY score DESC,accuracy DESC,sessions DESC LIMIT 10"
            ).fetchall()
            rank = c.execute(
                "SELECT 1 + COUNT(*) rank FROM (SELECT user_id,SUM(score) total "
                "FROM tracker_quiz_sessions GROUP BY user_id HAVING total > "
                "(SELECT COALESCE(SUM(score),0) FROM tracker_quiz_sessions WHERE user_id=?))",
                (user.id,),
            ).fetchone()["rank"]
        body = "\n".join(
            f"• {r['created_at'][:16].replace('T',' ')} · <b>{r['score']} marks</b> · "
            f"{r['correct']}/{r['question_count']} correct · {r['accuracy']:.1f}%"
            for r in rows
        ) or "No completed practice sessions yet."
        leaders = "\n".join(
            f"{i}. {escape(r['name'] or 'Student')} — <b>{r['score']} pts</b> · "
            f"{r['accuracy']:.1f}% · {r['sessions']} sessions"
            for i, r in enumerate(leaderboard, 1)
        ) or "No leaderboard entries yet."
        await q.edit_message_text(
            f"🏆 <b>QUIZ HISTORY & LEADERBOARD</b>\n\n"
            f"<b>Your rank:</b> #{rank}\n\n"
            f"<b>RECENT PRACTICE</b>\n{body}\n\n"
            f"<b>TOP 10 LEADERBOARD</b>\n{leaders}\n\n"
            f"<i>Rankings use cumulative NEET-style score (+4/−1/0).</i>",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔄 REFRESH", callback_data="study:history")],
                [InlineKeyboardButton("⬅️ MAIN MENU", callback_data="study:home")],
            ]),
            parse_mode="HTML",
        )
    elif data == "study:help":
        await q.edit_message_text("❓ <b>HOW TO USE YOUR TRACKER</b>\n\n1. Use DAILY UPDATE to record lectures, DPPs and revision.\n2. Manage subjects and chapters.\n3. Set your daily study target.\n4. Add weekly timetable slots.\n5. Review your progress and streaks.\n6. Customize your batch and reminders.\n\nYour tracker records are private to your Telegram account.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ MAIN MENU", callback_data="study:home")]]), parse_mode="HTML")
    elif data == "study:chapters":
        with _db() as c: rows = c.execute("SELECT id,subject,chapter,status FROM tracker_chapters WHERE user_id=? ORDER BY subject,chapter LIMIT 40", (user.id,)).fetchall()
        buttons = [[InlineKeyboardButton(f"{'✅' if r['status']=='completed' else '◻️'} {r['subject'][:16]}: {r['chapter'][:30]}", callback_data=f"study:chapter:toggle:{r['id']}")] for r in rows]
        buttons.extend([[InlineKeyboardButton("➕ ADD CHAPTER", callback_data="study:chapter:add")],[InlineKeyboardButton("⬅️ BACK", callback_data="study:subjects")]])
        body = "Tap a chapter to toggle its completion status.\n\n" + (f"Total chapters: {len(rows)} · Completed: {sum(1 for r in rows if r['status']=='completed')}" if rows else "No chapters added yet.")
        await q.edit_message_text("📚 <b>CHAPTER MANAGER</b>\n\n"+body, reply_markup=InlineKeyboardMarkup(buttons), parse_mode="HTML")
    elif data.startswith("study:chapter:toggle:"):
        try: chapter_id = int(data.rsplit(":",1)[1])
        except ValueError: await q.answer("Invalid chapter"); return
        with _db() as c:
            row = c.execute("SELECT status FROM tracker_chapters WHERE id=? AND user_id=?", (chapter_id,user.id)).fetchone()
            if not row: await q.answer("Chapter not found", show_alert=True); return
            new_status = "not_started" if row["status"] == "completed" else "completed"
            c.execute("UPDATE tracker_chapters SET status=? WHERE id=? AND user_id=?", (new_status,chapter_id,user.id))
        await q.answer("Chapter marked "+new_status.replace("_"," "))
        with _db() as c: rows = c.execute("SELECT id,subject,chapter,status FROM tracker_chapters WHERE user_id=? ORDER BY subject,chapter LIMIT 40", (user.id,)).fetchall()
        buttons = [[InlineKeyboardButton(f"{'✅' if r['status']=='completed' else '◻️'} {r['subject'][:16]}: {r['chapter'][:30]}", callback_data=f"study:chapter:toggle:{r['id']}")] for r in rows]
        buttons.extend([[InlineKeyboardButton("➕ ADD CHAPTER", callback_data="study:chapter:add")],[InlineKeyboardButton("⬅️ BACK", callback_data="study:subjects")]])
        await q.edit_message_text(f"📚 <b>CHAPTER MANAGER</b>\n\nTotal chapters: {len(rows)} · Completed: {sum(1 for r in rows if r['status']=='completed')}", reply_markup=InlineKeyboardMarkup(buttons), parse_mode="HTML")
    elif data == "study:chapter:add":
        context.user_data["study_wait"] = "chapter"
        await q.edit_message_text("Send chapter as: <b>Physics | Motion in a Straight Line</b>\nUse /studycancel to stop.", parse_mode="HTML")
    elif data.startswith("study:practice:difficulty:"):
        difficulty = data.rsplit(":", 1)[1]
        if difficulty not in {"easy", "medium", "hard", "mixed"}:
            await q.answer("Invalid difficulty", show_alert=True); return
        context.user_data["study_practice"] = {
            "difficulty": difficulty, "subjects": [],
            "count": int(context.user_data.get("study_practice_count", 10)),
            "timer_seconds": int(context.user_data.get("study_practice_timer", 0)),
        }
        await q.edit_message_text(
            "📚 <b>SELECT SUBJECTS</b>\\n\\nChoose one or more subjects. Difficulty is saved as a preference; the current question library does not expose reliable difficulty metadata.",
            reply_markup=_practice_subject_markup(user.id, []), parse_mode="HTML",
        )
    elif data == "study:practice:subjects":
        state = context.user_data.get("study_practice") or {}
        await q.edit_message_text(
            "📚 <b>SELECT SUBJECTS</b>\\n\\nChoose one or more subjects.",
            reply_markup=_practice_subject_markup(user.id, state.get("subjects", [])), parse_mode="HTML",
        )
    elif data == "study:practice:back:timer":
        await q.edit_message_text("Choose a timer for each question:", reply_markup=_practice_timer_keyboard())
    elif data.startswith("study:practice:subject:"):
        try: sid = int(data.rsplit(":", 1)[1])
        except ValueError: await q.answer("Invalid subject"); return
        state = context.user_data.setdefault("study_practice", {"difficulty":"mixed", "subjects":[], "count":10})
        selected = state.setdefault("subjects", [])
        if sid in selected: selected.remove(sid)
        else: selected.append(sid)
        await q.edit_message_reply_markup(reply_markup=_practice_subject_markup(user.id, selected))
    elif data == "study:practice:chapters":
        state = context.user_data.get("study_practice") or {}; selected = state.get("subjects") or []
        if not selected: await q.answer("Select at least one subject.", show_alert=True); return
        with _db() as c: names = c.execute("SELECT name FROM tracker_subjects WHERE user_id=? AND id IN ("+",".join("?" for _ in selected)+")", (user.id, *selected)).fetchall()
        subject_names = [r["name"] for r in names]
        try:
            from sqlalchemy import text
            from app.db.session import SessionLocal
            binds = ",".join(f":s{i}" for i in range(len(subject_names))); params = {f"s{i}": n for i,n in enumerate(subject_names)}
            async with SessionLocal() as session:
                result = await session.execute(text(f"SELECT DISTINCT subject,chapter FROM question_bank WHERE subject IN ({binds}) ORDER BY subject,chapter LIMIT 100"), params)
                chapters = [dict(r._mapping) for r in result.fetchall()]
        except Exception as exc:
            await q.edit_message_text("The Question Library could not be reached. Please try again later."); print(f"STUDY_TRACKER_CHAPTER_LOOKUP: {type(exc).__name__}: {exc}", flush=True); return
        state["chapters"] = chapters; state["selected_chapters"] = list(range(len(chapters)))
        if not chapters:
            await q.edit_message_text("No chapters were found for those subjects.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK", callback_data="study:practice:subjects")]])); return
        rows = [[InlineKeyboardButton("☑ "+f"{ch['subject']}: {ch['chapter']}"[:58], callback_data=f"study:practice:chapter:{i}")] for i,ch in enumerate(chapters)]
        rows.append([InlineKeyboardButton("☑ SELECT ALL / CLEAR", callback_data="study:practice:chapters:all")])
        rows.append([InlineKeyboardButton("▶️ START PRACTICE", callback_data="study:practice:load")])
        rows.append([InlineKeyboardButton("⬅️ BACK", callback_data="study:practice:subjects")])
        await q.edit_message_text("Select one or more chapters. All are selected by default; tap to remove any chapter.", reply_markup=InlineKeyboardMarkup(rows))
    elif data.startswith("study:practice:chapter:"):
        state = context.user_data.get("study_practice") or {}; chapters = state.get("chapters") or []; selected = state.setdefault("selected_chapters", [])
        try: idx = int(data.rsplit(":",1)[1])
        except ValueError: await q.answer("Invalid chapter"); return
        if idx < 0 or idx >= len(chapters): await q.answer("Chapter not found"); return
        if idx in selected: selected.remove(idx)
        else: selected.append(idx)
        rows = [[InlineKeyboardButton(("☑ " if i in selected else "☐ ")+f"{ch['subject']}: {ch['chapter']}"[:55], callback_data=f"study:practice:chapter:{i}")] for i,ch in enumerate(chapters)]
        rows.append([InlineKeyboardButton("☑ SELECT ALL / CLEAR", callback_data="study:practice:chapters:all")])
        rows.append([InlineKeyboardButton(f"▶️ START PRACTICE ({len(selected)} selected)", callback_data="study:practice:load")])
        rows.append([InlineKeyboardButton("⬅️ BACK", callback_data="study:practice:subjects")])
        await q.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(rows))
    elif data == "study:practice:chapters:all":
        state = context.user_data.get("study_practice") or {}; chapters = state.get("chapters") or []; selected = state.setdefault("selected_chapters", [])
        selected[:] = [] if len(selected) == len(chapters) else list(range(len(chapters)))
        rows = [[InlineKeyboardButton(("☑ " if i in selected else "☐ ")+f"{ch['subject']}: {ch['chapter']}"[:55], callback_data=f"study:practice:chapter:{i}")] for i,ch in enumerate(chapters)]
        rows.append([InlineKeyboardButton("☑ SELECT ALL / CLEAR", callback_data="study:practice:chapters:all")])
        rows.append([InlineKeyboardButton(f"▶️ START PRACTICE ({len(selected)} selected)", callback_data="study:practice:load")])
        rows.append([InlineKeyboardButton("⬅️ BACK", callback_data="study:practice:subjects")])
        await q.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(rows))
    elif data == "study:practice:load":
        state = context.user_data.get("study_practice") or {}
        if state.get("chapters") and not state.get("selected_chapters"):
            await q.answer("Select at least one chapter.", show_alert=True); return
        selected = state.get("subjects") or []
        if not selected:
            await q.answer("Select at least one subject.", show_alert=True); return
        with _db() as c:
            names = c.execute("SELECT name FROM tracker_subjects WHERE user_id=? AND id IN ("+",".join("?" for _ in selected)+")", (user.id, *selected)).fetchall()
        subject_names = [r["name"] for r in names]
        try:
            from sqlalchemy import text
            from app.db.session import SessionLocal
            chapters = state.get("chapters") or []
            chosen = state.get("selected_chapters") or []
            if chapters and chosen:
                pairs = [chapters[i] for i in chosen if 0 <= i < len(chapters)]
                clauses = " OR ".join(f"(subject=:ps{i} AND chapter=:pc{i})" for i in range(len(pairs)))
                params = {key: value for i,pair in enumerate(pairs) for key,value in ((f"ps{i}",pair["subject"]),(f"pc{i}",pair["chapter"]))}
                where = "(" + clauses + ")"
            else:
                binds = ",".join(f":s{i}" for i in range(len(subject_names)))
                params = {f"s{i}": name for i, name in enumerate(subject_names)}
                where = f"subject IN ({binds})"
            params["limit"] = max(1, min(200, int(state.get("count", 10))))
            async with SessionLocal() as session:
                result = await session.execute(text(f"SELECT id,subject,chapter,question_text,option_a,option_b,option_c,option_d,correct_option,explanation,image_file_id FROM question_bank WHERE {where} ORDER BY RANDOM() LIMIT :limit"), params)
                questions = [dict(r._mapping) for r in result.fetchall()]
        except Exception as exc:
            await q.edit_message_text("Question Library could not be reached. Please try again later.")
            print(f"STUDY_TRACKER_LIBRARY_ERROR: {type(exc).__name__}: {exc}", flush=True); return
        if not questions:
            await q.edit_message_text("No questions were found for the selected subjects in the existing Question Library.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK", callback_data="study:practice:subjects")]])); return
        quiz = {
            "questions": questions, "index": 0, "answers": {}, "times": {},
            "started": _now().isoformat(timespec="seconds"), "count": len(questions),
            "timer_seconds": int(state.get("timer_seconds", 0)),
            "answered_current": False, "explanation_sent": False,
        }
        context.user_data["study_poll_quiz"] = quiz
        try:
            first_poll = await _send_native_poll_question(context, user.id, quiz)
            if first_poll is None:
                context.user_data.pop("study_poll_quiz", None)
                await q.edit_message_text("Selected questions do not have valid four-option answer data. Please choose another chapter or subject.")
                return
        except Exception as exc:
            context.user_data.pop("study_poll_quiz", None)
            await q.edit_message_text("Telegram could not start the native quiz poll. Please try again.")
            print(f"STUDY_NATIVE_POLL_START: {type(exc).__name__}: {exc}", flush=True)
            return
        await q.edit_message_text(
            f"🚀 <b>PRACTICE STARTED</b>\n\n"
            f"Student: {escape(user.full_name)}\n"
            f"Questions: {len(questions)} · Timer: {'Off' if not quiz['timer_seconds'] else str(quiz['timer_seconds'])+'s'}\n"
            f"Scoring: +4 / −1 / 0\n\nAnswer the Telegram Quiz Poll. After your answer or when time expires, the explanation appears, then the next question starts automatically.",
            parse_mode="HTML",
        )
        try:
            await context.bot.send_message(
                OWNER_ID,
                f"🔔 <b>STUDY PRACTICE STARTED</b>\nStudent: {escape(user.full_name)} "
                f"(@{escape(user.username or 'no_username')})\nQuestions: {len(questions)} · "
                f"Timer: {'Off' if not quiz['timer_seconds'] else str(quiz['timer_seconds'])+'s'}",
                parse_mode="HTML",
            )
        except Exception as exc:
            print(f"STUDY_OWNER_START_NOTIFY: {type(exc).__name__}: {exc}", flush=True)
    elif data.startswith("study:practice:answer:"):
        quiz = context.user_data.get("study_quiz")
        if not quiz: await q.answer("No active practice session.", show_alert=True); return
        option = data.rsplit(":", 1)[1].upper()
        if option not in {"A", "B", "C", "D"}: await q.answer("Invalid option"); return
        idx_key = str(quiz["index"])
        quiz["answers"][idx_key] = option
        shown = quiz.get("question_started_at")
        if shown:
            quiz.setdefault("times", {})[idx_key] = max(0, int((_now()-datetime.fromisoformat(shown)).total_seconds()))
        await q.answer("Answer saved")
        await _render_practice_question(q, context)
    elif data == "study:practice:next":
        quiz = context.user_data.get("study_quiz")
        if not quiz: await q.answer("No active practice session.", show_alert=True); return
        quiz["index"] = min(len(quiz["questions"])-1, quiz["index"]+1)
        await _render_practice_question(q, context)
    elif data == "study:practice:prev":
        quiz = context.user_data.get("study_quiz")
        if not quiz: await q.answer("No active practice session.", show_alert=True); return
        quiz["index"] = max(0, quiz["index"]-1)
        await _render_practice_question(q, context)
    elif data.startswith("study:practice:goto:"):
        quiz = context.user_data.get("study_quiz")
        if not quiz: await q.answer("No active practice session.", show_alert=True); return
        try: idx = int(data.rsplit(":",1)[1])
        except ValueError: await q.answer("Invalid question"); return
        if not 0 <= idx < len(quiz["questions"]): await q.answer("Question not found"); return
        quiz["index"] = idx
        await _render_practice_question(q, context)
    elif data == "study:practice:review":
        quiz = context.user_data.get("study_quiz")
        if not quiz: await q.answer("No active practice session.", show_alert=True); return
        i = quiz["index"]; review = quiz.setdefault("review", [])
        if i in review: review.remove(i)
        else: review.append(i)
        await q.answer("Review mark updated")
        await _render_practice_question(q, context)
    elif data == "study:practice:submit":
        quiz = context.user_data.get("study_quiz")
        if not quiz: await q.answer("No active practice session.", show_alert=True); return
        questions = quiz["questions"]; answers = quiz["answers"]
        correct = wrong = skipped = 0
        for i, item in enumerate(questions):
            picked = answers.get(str(i))
            if not picked: skipped += 1
            elif picked == str(item.get("correct_option", "")).upper(): correct += 1
            else: wrong += 1
        score = calculate_quiz_score(correct, wrong, skipped)
        accuracy = (correct / len(questions) * 100) if questions else 0
        started = datetime.fromisoformat(quiz["started"]); duration = max(0, int((_now()-started).total_seconds()))
        with _db() as c:
            cur = c.execute("INSERT INTO tracker_quiz_sessions(user_id,created_at,question_count,correct,wrong,skipped,score,accuracy,duration_seconds) VALUES(?,?,?,?,?,?,?,?,?)", (user.id, _now().isoformat(timespec="seconds"), len(questions), correct, wrong, skipped, score, accuracy, duration))
            session_id = cur.lastrowid
            for i, item in enumerate(questions):
                c.execute("INSERT INTO tracker_quiz_answers(session_id,question_id,subject,chapter,selected_option,correct_option,seconds_taken,marked_review) VALUES(?,?,?,?,?,?,?,?)", (session_id, item["id"], item.get("subject") or "", item.get("chapter") or "", answers.get(str(i)), item.get("correct_option"), int(quiz.get("times", {}).get(str(i), 0)), int(i in quiz.get("review", []))))
        context.user_data.pop("study_quiz", None)
        await q.edit_message_text(f"🏆 <b>PRACTICE SESSION COMPLETE</b>\n\nQuestions: <b>{len(questions)}</b>\n✅ Correct: <b>{correct}</b>\n❌ Wrong: <b>{wrong}</b>\n➖ Unattempted: <b>{skipped}</b>\n🎯 Score: <b>{score}</b>\n📊 Accuracy: <b>{accuracy:.1f}%</b>\n⏱ Time: <b>{duration//60}m {duration%60}s</b>\n\nScoring: +4 correct · −1 wrong · 0 unattempted", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 MAIN MENU", callback_data="study:home")]]), parse_mode="HTML")
        try:
            from io import BytesIO
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
            from reportlab.lib import colors
            from reportlab.lib.units import mm
            buf = BytesIO(); doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=18*mm, leftMargin=18*mm, topMargin=18*mm, bottomMargin=18*mm)
            styles = getSampleStyleSheet(); story = [Paragraph("ELISHA STUDY TRACKER — PRACTICE REPORT", styles["Title"]), Spacer(1, 8)]
            story.append(Paragraph(f"Date: {_now().strftime('%d %b %Y, %I:%M %p IST')}", styles["Normal"])); story.append(Spacer(1, 10))
            table = Table([["Metric", "Result"], ["Questions", str(len(questions))], ["Correct", str(correct)], ["Wrong", str(wrong)], ["Unattempted", str(skipped)], ["Score", str(score)], ["Accuracy", f"{accuracy:.1f}%"], ["Time taken", f"{duration//60}m {duration%60}s"], ["Scoring", "+4 / -1 / 0"]], colWidths=[70*mm, 80*mm])
            table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor('#26354A')),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),0.4,colors.grey),("PADDING",(0,0),(-1,-1),7)])); story.append(table)
            story.append(Spacer(1, 12)); story.append(Paragraph("SUBJECT-WISE PERFORMANCE", styles["Heading2"]))
            subject_perf = {}
            chapter_perf = {}
            for i, item in enumerate(questions):
                picked = answers.get(str(i)); key = str(item.get("subject") or "Other")
                cstat = subject_perf.setdefault(key, [0,0,0]); cstat[0] += 1
                if picked == str(item.get("correct_option", "")).upper(): cstat[1] += 1
                elif picked: cstat[2] += 1
                chkey = (key, str(item.get("chapter") or "General")); hstat = chapter_perf.setdefault(chkey, [0,0,0]); hstat[0] += 1
                if picked == str(item.get("correct_option", "")).upper(): hstat[1] += 1
                elif picked: hstat[2] += 1
            subject_rows = [["Subject", "Questions", "Correct", "Wrong"]] + [[k, str(v[0]), str(v[1]), str(v[2])] for k,v in sorted(subject_perf.items())]
            subject_table = Table(subject_rows, repeatRows=1, colWidths=[65*mm,25*mm,25*mm,25*mm]); subject_table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor('#26354A')),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),0.4,colors.grey),("PADDING",(0,0),(-1,-1),5)])); story.append(subject_table)
            story.append(Spacer(1, 10)); story.append(Paragraph("CHAPTER-WISE PERFORMANCE", styles["Heading2"]))
            chapter_rows = [["Chapter", "Questions", "Correct", "Wrong"]] + [[f"{k[0]} — {k[1]}", str(v[0]), str(v[1]), str(v[2])] for k,v in sorted(chapter_perf.items())]
            chapter_table = Table(chapter_rows, repeatRows=1, colWidths=[65*mm,25*mm,25*mm,25*mm]); chapter_table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor('#26354A')),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),0.4,colors.grey),("PADDING",(0,0),(-1,-1),5)])); story.append(chapter_table)
            story.append(Spacer(1, 12)); story.append(Paragraph("Question-by-question review and marked questions are stored in the bot's practice session history.", styles["BodyText"]))
            doc.build(story); buf.seek(0)
            await q.message.reply_document(document=InputFile(buf, filename=f"elisha_practice_report_{session_id}.pdf"), caption="Your practice session report.")
        except Exception as exc:
            print(f"STUDY_TRACKER_PDF_ERROR: {type(exc).__name__}: {exc}", flush=True)
    if data == "study:poll:resume":
        quiz = _restore_poll_session(user.id, context)
        if not quiz:
            await q.edit_message_text("No active practice session was found.", reply_markup=_member_menu(update.effective_user.id if update.effective_user else None), parse_mode="HTML")
            return
        idx0 = int(quiz.get("index", 0))
        idx = idx0 + 1
        total = len(quiz.get("questions", []))
        if quiz.get("answered_current") and not quiz.get("explanation_sent"):
            # Recover the small crash window between recording an answer and sending its explanation.
            await _send_poll_explanation(context, user.id, quiz, quiz.get("answers", {}).get(str(idx0)))
            await q.edit_message_text(
                f"🔄 <b>PRACTICE SESSION RESTORED</b>\nQuestion {idx}/{total}.\n\nYour saved answer explanation has been restored. The next question will appear automatically.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ CANCEL SESSION", callback_data="study:poll:cancel")]]),
                parse_mode="HTML",
            )
            return
        if not quiz.get("poll_id") and not quiz.get("explanation_sent"):
            sent = await _send_native_poll_question(context, user.id, quiz)
            if sent is None:
                await q.edit_message_text("This question is no longer available. You can finish or cancel the saved session.",
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏁 FINISH PRACTICE", callback_data="study:poll:finish")],
                                                       [InlineKeyboardButton("❌ CANCEL SESSION", callback_data="study:poll:cancel")]]))
                return
        status = ("An explanation is ready below." if quiz.get("explanation_sent")
                  else "The current Telegram poll is available above. Answer it if it is still open.")
        rows = [[InlineKeyboardButton("❌ CANCEL SESSION", callback_data="study:poll:cancel")]]
        if quiz.get("explanation_sent"):
            _schedule_native_poll_auto_advance(context, user.id, idx0)
        await q.edit_message_text(
            f"🔄 <b>PRACTICE SESSION RESTORED</b>\nQuestion {idx}/{total}.\n\n{status}",
            reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML",
        )
    elif data.startswith("study:poll:pdf:"):
        try:
            report_id = int(data.rsplit(":", 1)[1])
        except ValueError:
            await q.answer("Invalid report ID.", show_alert=True); return
        await _send_detailed_practice_pdf(q, context, report_id)
    elif data == "study:poll:next":
        await _poll_navigate(q, context, 1)
    elif data == "study:poll:prev":
        await _poll_navigate(q, context, -1)
    elif data == "study:poll:finish":
        await _finish_native_poll_quiz(q, context)
    elif data == "study:poll:cancel":
        quiz = context.user_data.pop("study_poll_quiz", None) or _load_poll_session(user.id)
        _delete_poll_session(user.id)
        if quiz and quiz.get("poll_id"):
            context.application.bot_data.setdefault("study_poll_map", {}).pop(str(quiz["poll_id"]), None)
            try:
                await context.bot.stop_poll(chat_id=user.id, message_id=quiz["poll_message_id"])
            except Exception:
                pass
            for message_id in (quiz.get("poll_message_id"), quiz.get("explanation_message_id")):
                if message_id:
                    try:
                        await context.bot.delete_message(chat_id=user.id, message_id=int(message_id))
                    except Exception:
                        pass
        await q.answer("Practice cancelled")
        await q.edit_message_text(
            "❌ Practice session cancelled. No result was added to your history.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 MAIN MENU", callback_data="study:home")]]),
        )
    elif data == "study:cancel":
        context.user_data.pop("study_wait", None)
        with _db() as c:
            state = c.execute("SELECT completed FROM tracker_onboarding WHERE user_id=?", (user.id,)).fetchone()
        if state and not state["completed"]:
            await _show_teacher_setup(q, user.id, True)
        else:
            await _show_teacher_setup(q, user.id, False)
    elif data == "study:home":
        with _db() as c:
            state = c.execute("SELECT completed,step FROM tracker_onboarding WHERE user_id=?", (user.id,)).fetchone()
        if state and not state["completed"]:
            await q.answer("Finish or skip setup to open the dashboard.", show_alert=True)
            return
        await q.edit_message_text(_dashboard(user.id), reply_markup=_member_menu(update.effective_user.id if update.effective_user else None), parse_mode="HTML")
    elif data == "study:progress" or data == "study:streak":
        with _db() as c:
            rows = c.execute("SELECT log_date,SUM(minutes) mins FROM tracker_logs WHERE user_id=? AND log_date>=? GROUP BY log_date ORDER BY log_date DESC LIMIT 7", (user.id, (_now().date()-timedelta(days=6)).isoformat())).fetchall()
            total = sum(int(r["mins"]) for r in rows)
        body = "\n".join(f"• {r['log_date']}: {int(r['mins'])//60}h {int(r['mins'])%60}m" for r in rows) or "No study updates yet."
        await q.edit_message_text(f"📊 <b>YOUR RECENT PROGRESS</b>\n\n{body}\n\nTotal: <b>{total//60}h {total%60}m</b>", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ DASHBOARD", callback_data="study:home")]]), parse_mode="HTML")
    elif data == "study:log":
        rows = [[InlineKeyboardButton("🎓 LECTURE", callback_data="study:kind:lecture"), InlineKeyboardButton("📝 DPP", callback_data="study:kind:dpp")], [InlineKeyboardButton("🧠 REVISION", callback_data="study:kind:revision")], [InlineKeyboardButton("⬅️ DASHBOARD", callback_data="study:home")]]
        await q.edit_message_text("⚡ <b>DAILY UPDATE</b>\nChoose what you completed today.", reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")
    elif data.startswith("study:kind:"):
        kind = data.split(":",2)[2]
        if kind not in {"lecture", "dpp", "revision"}:
            await q.answer("Invalid update type", show_alert=True); return
        context.user_data["study_kind"] = kind
        with _db() as c: subs = c.execute("SELECT name FROM tracker_subjects WHERE user_id=? ORDER BY id", (user.id,)).fetchall()
        rows = [[InlineKeyboardButton(s["name"][:35], callback_data=f"study:add:{kind}:{s['name'][:35]}")] for s in subs]
        rows.append([InlineKeyboardButton("⬅️ BACK", callback_data="study:log")])
        await q.edit_message_text(f"Select the subject for your {kind.upper()} update.", reply_markup=InlineKeyboardMarkup(rows))
    elif data.startswith("study:add:"):
        parts = data.split(":",3)
        if len(parts) != 4 or parts[2] not in {"lecture", "dpp", "revision"}:
            await q.answer("Invalid update", show_alert=True); return
        kind, subject = parts[2], parts[3]
        context.user_data["study_pending_log"] = {"kind": kind, "subject": subject}
        context.user_data["study_wait"] = "log_value"
        prompt = "How many questions did you complete? Send a number (0–500)." if kind == "dpp" else "How many minutes did you spend? Send a number (1–720)."
        await q.edit_message_text(f"📝 <b>RECORD {kind.upper()}</b>\n\nSubject: <b>{escape(subject)}</b>\n{prompt}\n\nUse /studycancel to stop.", parse_mode="HTML")
    elif data == "study:target":
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("4h",callback_data="study:settarget:240"),InlineKeyboardButton("6h",callback_data="study:settarget:360"),InlineKeyboardButton("8h",callback_data="study:settarget:480")],[InlineKeyboardButton("⬅️ DASHBOARD",callback_data="study:home")]])
        await q.edit_message_text("🎯 <b>SET YOUR DAILY TARGET</b>", reply_markup=kb, parse_mode="HTML")
    elif data.startswith("study:settarget:"):
        mins = max(30,min(960,int(data.rsplit(":",1)[1])))
        with _db() as c: c.execute("UPDATE tracker_settings SET daily_target=? WHERE user_id=?",(mins,user.id))
        await q.edit_message_text("🎯 Daily target updated.\n\n"+_dashboard(user.id),reply_markup=_member_menu(update.effective_user.id if update.effective_user else None),parse_mode="HTML")
    elif data == "study:revision":
        with _db() as c:
            rows = c.execute("SELECT subject,minutes,log_date FROM tracker_logs WHERE user_id=? AND kind='revision' ORDER BY id DESC LIMIT 10", (user.id,)).fetchall()
            total = c.execute("SELECT COALESCE(SUM(minutes),0) n FROM tracker_logs WHERE user_id=? AND kind='revision'", (user.id,)).fetchone()["n"]
        body = "\n".join(f"• {escape(r['subject'])} — {r['minutes']} min · {r['log_date']}" for r in rows) or "No revision sessions recorded yet."
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("➕ LOG REVISION", callback_data="study:kind:revision")],[InlineKeyboardButton("⬅️ MAIN MENU", callback_data="study:home")]])
        await q.edit_message_text(f"🧠 <b>REVISION PLANNER</b>\n\nTotal revision: <b>{total//60}h {total%60:02d}m</b>\n\n<b>Recent sessions</b>\n{body}", reply_markup=kb, parse_mode="HTML")
    elif data == "study:settings":
        with _db() as c: s = c.execute("SELECT reminders,revision_minutes FROM tracker_settings WHERE user_id=?",(user.id,)).fetchone()
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔔 DM reminder: "+("ON" if s['reminders'] else "OFF"),callback_data="study:remind")],[InlineKeyboardButton("🎓 CHANGE BATCH",callback_data="study:batch")],[InlineKeyboardButton("🧠 Revision: 30m",callback_data="study:revision30")],[InlineKeyboardButton("⬅️ DASHBOARD",callback_data="study:home")]])
        await q.edit_message_text("⚙️ <b>PERSONAL TRACKER SETTINGS</b>\n\nCustomize your reminders and revision preference.",reply_markup=kb,parse_mode="HTML")
    elif data == "study:remind":
        with _db() as c:
            s=c.execute("SELECT reminders FROM tracker_settings WHERE user_id=?",(user.id,)).fetchone(); val=0 if s["reminders"] else 1
            c.execute("UPDATE tracker_settings SET reminders=? WHERE user_id=?",(val,user.id))
        await q.edit_message_text("🔔 Personal DM reminders are now <b>"+("ON" if val else "OFF")+"</b>.",reply_markup=_member_menu(update.effective_user.id if update.effective_user else None),parse_mode="HTML")
    elif data == "study:revision30":
        with _db() as c: c.execute("UPDATE tracker_settings SET revision_minutes=30 WHERE user_id=?",(user.id,))
        await q.edit_message_text("🧠 Daily revision target saved: 30 minutes.",reply_markup=_member_menu(update.effective_user.id if update.effective_user else None))
    elif data == "study:batch":
        context.user_data["study_wait"]="batch"
        await q.edit_message_text("🎓 Send your batch name. Example: Yakeen 2.0 2027")
    elif data == "study:subjects":
        await _show_teacher_setup(q, user.id, False)
    elif data.startswith("study:teacher:"):
        subject_id = int(data.rsplit(":",1)[1])
        with _db() as c:
            subject = c.execute("SELECT name FROM tracker_subjects WHERE id=? AND user_id=?", (subject_id, user.id)).fetchone()
        if not subject:
            await q.answer("Subject not found.", show_alert=True); return
        context.user_data["study_wait"] = f"teacher:{subject_id}"
        onboarding = False
        with _db() as c:
            state = c.execute("SELECT completed FROM tracker_onboarding WHERE user_id=?", (user.id,)).fetchone()
            onboarding = bool(state and not state["completed"])
        back_data = "study:onboard:teachers" if onboarding else "study:subjects"
        await q.edit_message_text(
            f"🧑‍🏫 <b>SET TEACHER · {escape(subject['name'])}</b>\n\nSend the teacher's name.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK", callback_data=back_data), InlineKeyboardButton("❌ CANCEL", callback_data="study:cancel")]]),
            parse_mode="HTML",
        )
    elif data == "study:addsubject":
        context.user_data["study_wait"]="subject"
        await q.edit_message_text("Send the subject name in this chat. (Example: English)")



def _practice_subject_markup(user_id: int, selected: list[int]):
    with _db() as c:
        subjects = c.execute("SELECT id,name FROM tracker_subjects WHERE user_id=? ORDER BY id", (user_id,)).fetchall()
    rows = [
        [InlineKeyboardButton(("☑ " if r["id"] in selected else "☐ ") + r["name"][:30],
                              callback_data=f"study:practice:subject:{r['id']}")]
        for r in subjects
    ]
    rows.append([InlineKeyboardButton(f"▶️ SELECT CHAPTERS ({len(selected)} selected)", callback_data="study:practice:chapters")])
    rows.append([InlineKeyboardButton("▶️ PRACTICE WITHOUT CHAPTER FILTER", callback_data="study:practice:load")])
    rows.append([InlineKeyboardButton("⬅️ BACK", callback_data="study:practice:back:timer")])
    rows.append([InlineKeyboardButton("❌ CANCEL", callback_data="study:home")])
    return InlineKeyboardMarkup(rows)


def _practice_timer_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⏱ No timer", callback_data="study:practice:timer:0")],
        [InlineKeyboardButton("15 sec", callback_data="study:practice:timer:15"),
         InlineKeyboardButton("30 sec", callback_data="study:practice:timer:30")],
        [InlineKeyboardButton("60 sec", callback_data="study:practice:timer:60"),
         InlineKeyboardButton("90 sec", callback_data="study:practice:timer:90")],
        [InlineKeyboardButton("✍️ CUSTOM TIME", callback_data="study:practice:timer:custom")],
        [InlineKeyboardButton("⬅️ BACK", callback_data="study:practice:count:menu"),
         InlineKeyboardButton("❌ CANCEL", callback_data="study:home")],
    ])


def _practice_count_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("10", callback_data="study:practice:count:10"),
         InlineKeyboardButton("20", callback_data="study:practice:count:20"),
         InlineKeyboardButton("30", callback_data="study:practice:count:30")],
        [InlineKeyboardButton("50", callback_data="study:practice:count:50"),
         InlineKeyboardButton("100", callback_data="study:practice:count:100")],
        [InlineKeyboardButton("✍️ CUSTOM COUNT", callback_data="study:practice:count:custom")],
        [InlineKeyboardButton("⬅️ BACK", callback_data="study:home")],
    ])


async def _send_native_poll_question(context, user_id: int, quiz: dict):
    """Send one Telegram-native quiz poll for the active private practice session."""
    idx = int(quiz["index"])
    while 0 <= idx < len(quiz["questions"]):
        item = quiz["questions"][idx]
        options = [
            str(item.get("option_a") or "").strip(),
            str(item.get("option_b") or "").strip(),
            str(item.get("option_c") or "").strip(),
            str(item.get("option_d") or "").strip(),
        ]
        correct = str(item.get("correct_option") or "").strip().upper()
        if all(options) and correct in {"A", "B", "C", "D"}:
            break
        quiz.setdefault("invalid_questions", []).append(idx)
        idx += 1
        quiz["index"] = idx
    if idx < 0 or idx >= len(quiz["questions"]):
        return None
    item = quiz["questions"][idx]
    subject = str(item.get("subject") or "Practice").strip()
    question_text = str(item.get("question_text") or "Question").strip()
    title = f"Q{idx + 1}/{len(quiz['questions'])} • {subject}\n{question_text}"[:300]
    kwargs = {
        "chat_id": user_id,
        "question": title,
        "options": [x[:100] for x in options],
        "type": "quiz",
        "correct_option_id": "ABCD".index(correct),
        "is_anonymous": False,
    }
    timer = int(quiz.get("timer_seconds") or 0)
    if 5 <= timer <= 600:
        kwargs["open_period"] = timer
    message = await context.bot.send_poll(**kwargs)
    quiz["poll_id"] = message.poll.id
    quiz["poll_message_id"] = message.message_id
    quiz["answered_current"] = False
    quiz["sent_at"] = _now().isoformat(timespec="seconds")
    context.application.bot_data.setdefault("study_poll_map", {})[str(message.poll.id)] = user_id
    _save_poll_session(user_id, quiz)
    return message


async def _send_poll_explanation(context, user_id: int, quiz: dict, selected: str | None):
    if quiz.get("explanation_sent"):
        return
    quiz["explanation_sent"] = True
    idx = int(quiz["index"])
    item = quiz["questions"][idx]
    correct = str(item.get("correct_option") or "").upper()
    if selected:
        quiz.setdefault("answers", {})[str(idx)] = selected
        if selected == correct:
            result = "✅ <b>Correct answer!</b>"
        else:
            result = f"❌ <b>Not quite.</b> Correct answer: <b>{correct}</b>"
    else:
        result = f"⏱ <b>Time is up.</b> Correct answer: <b>{correct}</b>"
    correct_option_text = str(item.get({"A": "option_a", "B": "option_b", "C": "option_c", "D": "option_d"}.get(correct, "option_a")) or correct).strip()
    explanation = escape(str(item.get("explanation") or "No explanation is available for this question.").strip())
    rows = [[InlineKeyboardButton("❌ CANCEL SESSION", callback_data="study:poll:cancel")]]
    msg = await context.bot.send_message(
        chat_id=user_id,
        text=(
            f"📘 <b>EXPLANATION · Q{idx+1}/{len(quiz['questions'])}</b>\n\n"
            f"{result}\n\n"
            f"✅ <b>Answer:</b> {escape(correct_option_text)}\n\n"
            f"💡 <b>Explanation</b>\n\n{explanation}"
        ),
        reply_markup=InlineKeyboardMarkup(rows),
        parse_mode="HTML",
    )
    quiz["explanation_message_id"] = msg.message_id
    _save_poll_session(user_id, quiz)
    print(f"STUDY_AUTO_ADVANCE_SCHEDULED: user={user_id} index={idx}", flush=True)
    await _auto_advance_native_poll(context, int(user_id), idx)


def _schedule_native_poll_auto_advance(context, user_id: int, expected_index: int) -> None:
    """Advance after a short explanation-reading pause without deleting old messages."""
    context.application.create_task(
        _auto_advance_native_poll(context, int(user_id), int(expected_index)),
        update=None,
        name=f"study-poll-auto-advance-{user_id}-{expected_index}",
    )


async def _auto_advance_native_poll(context, user_id: int, expected_index: int) -> None:
    await asyncio.sleep(1)
    quiz = _restore_poll_session(user_id, context)
    if not quiz or int(quiz.get("index", -1)) != expected_index or not quiz.get("explanation_sent"):
        print(f"STUDY_AUTO_ADVANCE_ABORT: user={user_id} expected_index={expected_index} session={bool(quiz)} actual_index={quiz.get('index') if quiz else None} explanation_sent={quiz.get('explanation_sent') if quiz else None}", flush=True)
        return
    print(f"STUDY_AUTO_ADVANCE_START: user={user_id} index={expected_index}", flush=True)
    if expected_index >= len(quiz.get("questions", [])) - 1:
        student = User(id=int(user_id), first_name="Student", is_bot=False)
        await _finish_native_poll_quiz(None, context, user_override=student)
        return
    quiz["index"] = expected_index + 1
    quiz["poll_id"] = None
    quiz["poll_message_id"] = None
    quiz["explanation_message_id"] = None
    quiz["explanation_sent"] = False
    quiz["answered_current"] = False
    _save_poll_session(user_id, quiz)
    try:
        sent = await _send_native_poll_question(context, user_id, quiz)
        if sent is not None:
            print(f"STUDY_AUTO_ADVANCE_SENT: user={user_id} index={quiz['index']} poll={sent.poll.id}", flush=True)
        if sent is None:
            await context.bot.send_message(user_id, "The next question is unavailable. Your practice session has been stopped.")
            _delete_poll_session(user_id)
    except Exception as exc:
        print(f"STUDY_AUTO_ADVANCE: {type(exc).__name__}: {exc}", flush=True)
        await context.bot.send_message(user_id, "Could not load the next question. Your session is saved; use /studytracker to resume.")


async def _poll_answer_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle a student's selected answer immediately; timer expiry is only fallback."""
    answer = update.poll_answer
    if not answer:
        return
    poll_map = context.application.bot_data.setdefault("study_poll_map", {})
    poll_id = str(answer.poll_id)
    user_id = poll_map.get(poll_id)
    if user_id is None:
        with _db() as c:
            row = c.execute(
                "SELECT user_id FROM tracker_active_poll_sessions WHERE poll_id=?", (poll_id,)
            ).fetchone()
        user_id = int(row["user_id"]) if row else None
    if not user_id:
        print(f"STUDY_POLL_ANSWER_IGNORED: unknown_poll={poll_id}", flush=True)
        return
    if not answer.user or int(answer.user.id) != int(user_id):
        print(
            f"STUDY_POLL_ANSWER_IGNORED: poll={poll_id} expected_user={user_id} "
            f"actual_user={getattr(answer.user, 'id', None)}", flush=True
        )
        return
    quiz = _restore_poll_session(int(user_id), context)
    if not quiz or str(quiz.get("poll_id")) != poll_id:
        print(f"STUDY_POLL_ANSWER_IGNORED: session_mismatch poll={poll_id}", flush=True)
        return
    if quiz.get("answered_current"):
        return
    option_ids = list(answer.option_ids or [])
    if not option_ids:
        # Empty option_ids represents a withdrawn vote; keep the poll open for an answer.
        print(f"STUDY_POLL_ANSWER_WITHDRAWN: poll={poll_id}", flush=True)
        return
    selected = "ABCD"[option_ids[0]] if 0 <= option_ids[0] < 4 else None
    if not selected:
        print(f"STUDY_POLL_ANSWER_INVALID: poll={poll_id} option_ids={option_ids}", flush=True)
        return
    quiz["answered_current"] = True
    idx = int(quiz["index"])
    quiz.setdefault("answers", {})[str(idx)] = selected
    sent_at = quiz.get("sent_at")
    if sent_at:
        quiz.setdefault("times", {})[str(idx)] = max(
            0, int((_now() - datetime.fromisoformat(sent_at)).total_seconds())
        )
    _save_poll_session(int(user_id), quiz)
    print(f"STUDY_POLL_ANSWER_RECEIVED: user={user_id} poll={poll_id} option={selected}", flush=True)
    try:
        await context.bot.stop_poll(chat_id=int(user_id), message_id=int(quiz["poll_message_id"]))
    except Exception as exc:
        print(f"STUDY_POLL_STOP: {type(exc).__name__}: {exc}", flush=True)
    poll_map.pop(poll_id, None)
    await _send_poll_explanation(context, int(user_id), quiz, selected)


async def _poll_closed_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    poll = update.poll
    if not poll or not poll.is_closed:
        return
    poll_id = str(poll.id)
    user_id = context.application.bot_data.setdefault("study_poll_map", {}).get(poll_id)
    if user_id is None:
        with _db() as c:
            row = c.execute(
                "SELECT user_id FROM tracker_active_poll_sessions WHERE poll_id=?", (poll_id,)
            ).fetchone()
        user_id = int(row["user_id"]) if row else None
    if not user_id:
        return
    quiz = _restore_poll_session(int(user_id), context)
    if not quiz or str(quiz.get("poll_id")) != poll_id or quiz.get("answered_current"):
        return
    quiz["answered_current"] = True
    context.application.bot_data["study_poll_map"].pop(poll_id, None)
    sent_at = quiz.get("sent_at")
    if sent_at:
        quiz.setdefault("times", {})[str(quiz["index"])] = max(
            0, int((_now() - datetime.fromisoformat(sent_at)).total_seconds())
        )
    _save_poll_session(int(user_id), quiz)
    await _send_poll_explanation(context, int(user_id), quiz, None)



async def _send_detailed_practice_pdf(q, context, session_id: int):
    """Build a colour-coded review PDF with each answer, correct option and explanation."""
    from io import BytesIO
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
    from app.services.pdf_unicode_support import register_pdf_fallback_fonts, unicode_paragraph_markup
    from sqlalchemy import text
    from app.db.session import SessionLocal

    with _db() as c:
        session = c.execute(
            "SELECT * FROM tracker_quiz_sessions WHERE id=? AND user_id=?",
            (session_id, q.from_user.id),
        ).fetchone()
        answers = c.execute(
            "SELECT * FROM tracker_quiz_answers WHERE session_id=? ORDER BY id",
            (session_id,),
        ).fetchall()
    if not session:
        await q.answer("Report not found.", show_alert=True)
        return
    question_ids = [int(r["question_id"]) for r in answers]
    question_map = {}
    if question_ids:
        binds = ",".join(f":q{i}" for i in range(len(question_ids)))
        params = {f"q{i}": qid for i, qid in enumerate(question_ids)}
        async with SessionLocal() as db:
            result = await db.execute(
                text(
                    "SELECT id,subject,chapter,question_text,option_a,option_b,option_c,option_d,"
                    "correct_option,explanation FROM question_bank WHERE id IN (" + binds + ")"
                ),
                params,
            )
            question_map = {int(r["id"]): dict(r) for r in result.mappings().all()}

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, rightMargin=15*mm, leftMargin=15*mm,
        topMargin=15*mm, bottomMargin=16*mm,
        title=f"ELISHA Practice Report {session_id}",
        author="ELISHA Study Tracker",
    )
    styles = getSampleStyleSheet()
    # Register script-aware fonts from the project bundle and Android/Linux system.
    # Unavailable scripts fall back to the best available default font.
    font_map = register_pdf_fallback_fonts(PROJECT_ROOT)
    font_name = font_map.get("default", "Helvetica")
    styles.add(ParagraphStyle(
        name="ElishaTitle", parent=styles["Title"], fontName=font_name,
        fontSize=19, leading=24, textColor=colors.HexColor("#123B63"),
        alignment=TA_CENTER, spaceAfter=8,
    ))
    styles.add(ParagraphStyle(
        name="ElishaBody", parent=styles["BodyText"], fontName=font_name,
        fontSize=8.5, leading=12, textColor=colors.HexColor("#263445"),
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="ElishaQuestion", parent=styles["Heading3"], fontName=font_name,
        fontSize=10, leading=14, textColor=colors.HexColor("#123B63"),
        spaceBefore=8, spaceAfter=5,
    ))
    styles.add(ParagraphStyle(
        name="ElishaSmall", parent=styles["BodyText"], fontName=font_name,
        fontSize=8, leading=11, textColor=colors.HexColor("#344054"),
    ))
    story = [
        Paragraph("ELISHA · DETAILED PRACTICE REPORT", styles["ElishaTitle"]),
        Paragraph(
            f"Session #{session_id} · {escape(str(session['created_at']))} · "
            f"NEET scoring (+4 / −1 / 0)",
            styles["ElishaBody"],
        ),
        Spacer(1, 4),
    ]
    summary_rows = [
        ["QUESTIONS", "CORRECT", "WRONG", "SKIPPED", "SCORE", "ACCURACY"],
        [str(session["question_count"]), str(session["correct"]), str(session["wrong"]),
         str(session["skipped"]), str(session["score"]), f"{float(session['accuracy']):.1f}%"],
    ]
    summary = Table(summary_rows, colWidths=[27*mm, 27*mm, 25*mm, 25*mm, 25*mm, 31*mm])
    summary.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#173F67")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("BACKGROUND", (0,1), (-1,1), colors.HexColor("#EAF2F8")),
        ("TEXTCOLOR", (0,1), (-1,1), colors.HexColor("#123B63")),
        ("FONTNAME", (0,0), (-1,-1), font_name),
        ("FONTSIZE", (0,0), (-1,-1), 8),
        ("ALIGN", (0,0), (-1,-1), "CENTER"),
        ("GRID", (0,0), (-1,-1), .4, colors.HexColor("#B8C7D6")),
        ("PADDING", (0,0), (-1,-1), 6),
    ]))
    story.extend([summary, Spacer(1, 10), Paragraph("QUESTION-BY-QUESTION REVIEW", styles["Heading2"])])
    for index, row in enumerate(answers, 1):
        item = question_map.get(int(row["question_id"]), {})
        qtext = unicode_paragraph_markup(item.get("question_text") or "Question text is unavailable in the current question library.", font_map)
        correct = str(row["correct_option"] or "").upper()
        picked = str(row["selected_option"] or "").upper()
        if not picked:
            status = "SKIPPED"
            status_color = "#9A6700"
        elif picked == correct:
            status = "CORRECT"
            status_color = "#137547"
        else:
            status = "INCORRECT"
            status_color = "#B42318"
        section = [
            Paragraph(f"Q{index}. {qtext}", styles["ElishaQuestion"]),
            Paragraph(
                "Subject: " + unicode_paragraph_markup(row["subject"] or "—", font_map) + " · " +
                "Chapter: " + unicode_paragraph_markup(row["chapter"] or "—", font_map),
                styles["ElishaSmall"],
            ),
        ]
        options = []
        for letter, col in zip("ABCD", ("option_a","option_b","option_c","option_d")):
            value = item.get(col)
            if value:
                marker = "  [CORRECT]" if letter == correct else ("  [YOUR ANSWER]" if letter == picked else "")
                options.append(Paragraph(
                    f"<b>{letter}.</b> {unicode_paragraph_markup(value, font_map)}"
                    f"<font color='{status_color}'><b>{marker}</b></font>",
                    styles["ElishaSmall"],
                ))
        section.extend(options)
        section.append(Paragraph(
            f"<b>Your answer:</b> {escape(picked or 'Not attempted')} · "
            f"<font color='{status_color}'><b>{status}</b></font> · "
            f"<b>Correct:</b> {escape(correct or '—')} · "
            f"<b>Time:</b> {int(row['seconds_taken'] or 0)} sec",
            styles["ElishaSmall"],
        ))
        explanation = item.get("explanation") or "Explanation is not available in the question library."
        section.append(Paragraph(
            "<b>Explanation:</b> " + unicode_paragraph_markup(explanation, font_map),
            styles["ElishaSmall"],
        ))
        section.append(Spacer(1, 5))
        story.append(KeepTogether(section))
    doc.build(story)
    buf.seek(0)
    await q.message.reply_document(
        document=InputFile(buf, filename=f"elisha_detailed_practice_{session_id}.pdf"),
        caption="Your colour-coded practice review: answers, corrections and explanations.",
    )


async def _poll_navigate(q, context, direction: int):
    user_id = q.from_user.id
    quiz = _restore_poll_session(user_id, context)
    if not quiz:
        await q.answer("No active practice session.", show_alert=True)
        return
    old_poll_id = str(quiz.get("poll_id") or "")
    old_poll_message_id = quiz.get("poll_message_id")
    if old_poll_id:
        context.application.bot_data.setdefault("study_poll_map", {}).pop(old_poll_id, None)
    if old_poll_message_id:
        try:
            await context.bot.stop_poll(chat_id=user_id, message_id=old_poll_message_id)
        except Exception:
            pass
    quiz["index"] = max(0, min(len(quiz["questions"]) - 1, quiz["index"] + direction))
    quiz["poll_id"] = None
    quiz["poll_message_id"] = None
    quiz["explanation_message_id"] = None
    quiz["explanation_sent"] = False
    quiz["answered_current"] = False
    _save_poll_session(user_id, quiz)
    # Preserve prior question polls and explanations in chat history.
    try:
        await _send_native_poll_question(context, user_id, quiz)
    except Exception as exc:
        await context.bot.send_message(user_id, "Could not send the next quiz poll. Please try again.")
        print(f"STUDY_NATIVE_POLL_SEND: {type(exc).__name__}: {exc}", flush=True)


async def _finish_native_poll_quiz(q, context, user_override=None):
    user = user_override or q.from_user
    quiz = _restore_poll_session(user.id, context)
    if not quiz:
        if q is not None:
            await q.answer("No active practice session.", show_alert=True)
        return
    questions = quiz["questions"]
    answers = quiz.get("answers", {})
    active_poll_id = str(quiz.get("poll_id") or "")
    active_poll_message_id = quiz.get("poll_message_id")
    if active_poll_id:
        context.application.bot_data.setdefault("study_poll_map", {}).pop(active_poll_id, None)
    if active_poll_message_id:
        try:
            await context.bot.stop_poll(chat_id=user.id, message_id=active_poll_message_id)
        except Exception:
            pass
    correct = wrong = skipped = 0
    for i, item in enumerate(questions):
        picked = answers.get(str(i))
        if not picked:
            skipped += 1
        elif picked == str(item.get("correct_option") or "").upper():
            correct += 1
        else:
            wrong += 1
    score = calculate_quiz_score(correct, wrong, skipped)
    accuracy = (correct / len(questions) * 100) if questions else 0.0
    started = datetime.fromisoformat(quiz["started"])
    duration = max(0, int((_now() - started).total_seconds()))
    with _db() as c:
        cur = c.execute(
            "INSERT INTO tracker_quiz_sessions(user_id,created_at,question_count,correct,wrong,skipped,score,accuracy,duration_seconds) VALUES(?,?,?,?,?,?,?,?,?)",
            (user.id, _now().isoformat(timespec="seconds"), len(questions), correct, wrong, skipped, score, accuracy, duration),
        )
        session_id = cur.lastrowid
        for i, item in enumerate(questions):
            c.execute(
                "INSERT INTO tracker_quiz_answers(session_id,question_id,subject,chapter,selected_option,correct_option,seconds_taken,marked_review) VALUES(?,?,?,?,?,?,?,?)",
                (session_id, item["id"], item.get("subject") or "", item.get("chapter") or "",
                 answers.get(str(i)), item.get("correct_option"), int(quiz.get("times", {}).get(str(i), 0)), 0),
            )
    context.user_data.pop("study_poll_quiz", None)
    _delete_poll_session(user.id)
    poll_map = context.application.bot_data.setdefault("study_poll_map", {})
    for pid, uid in list(poll_map.items()):
        if uid == user.id:
            poll_map.pop(pid, None)
    result_text = (
        f"🏆 <b>PRACTICE SESSION COMPLETE</b>\n\n"
        f"Questions: <b>{len(questions)}</b>\n"
        f"✅ Correct: <b>{correct}</b> · ❌ Wrong: <b>{wrong}</b> · ➖ Skipped: <b>{skipped}</b>\n"
        f"🎯 Score: <b>{score}</b> / {len(questions)*4}\n"
        f"📊 Accuracy: <b>{accuracy:.1f}%</b>\n"
        f"⏱ Time: <b>{duration//60}m {duration%60}s</b>\n"
        f"Scoring: +4 correct · −1 wrong · 0 skipped"
    )
    result_rows = [[InlineKeyboardButton("📄 DETAILED PDF REPORT", callback_data=f"study:poll:pdf:{session_id}")]]
    if _elisha_is_owner(user.id):
        result_rows.append([InlineKeyboardButton("🏆 LEADERBOARD", callback_data="study:history")])
    result_rows.append([InlineKeyboardButton("🏠 MAIN MENU", callback_data="study:home")])
    result_markup = InlineKeyboardMarkup(result_rows)
    if q is not None:
        await q.edit_message_text(result_text, reply_markup=result_markup, parse_mode="HTML")
    else:
        await context.bot.send_message(user.id, result_text, reply_markup=result_markup, parse_mode="HTML")
    try:
        await context.bot.send_message(
            OWNER_ID,
            f"📣 <b>STUDY PRACTICE COMPLETED</b>\nStudent: {escape(user.full_name)} "
            f"(@{escape(user.username or 'no_username')})\nQuestions: {len(questions)} · "
            f"Correct: {correct} · Wrong: {wrong} · Skipped: {skipped}\nScore: {score} · "
            f"Accuracy: {accuracy:.1f}% · Session: #{session_id}",
            parse_mode="HTML",
        )
    except Exception as exc:
        print(f"STUDY_OWNER_RESULT_NOTIFY: {type(exc).__name__}: {exc}", flush=True)


async def _render_practice_question(query, context):
    quiz = context.user_data.get("study_quiz")
    if not quiz: return
    i = quiz["index"]; item = quiz["questions"][i]
    quiz["question_started_at"] = _now().isoformat(timespec="seconds")
    picked = quiz["answers"].get(str(i))
    options = [("A", item.get("option_a")), ("B", item.get("option_b")), ("C", item.get("option_c")), ("D", item.get("option_d"))]
    lines = [f"⚡ <b>QUESTION {i+1}/{len(quiz['questions'])}</b>", "", escape(str(item.get("question_text") or "")), ""]
    for key, value in options:
        mark = "🔘" if picked == key else "▫️"
        lines.append(f"{mark} <b>{key}.</b> {escape(str(value or ''))}")
    lines.append(f"\nAnswered: {len(quiz['answers'])} · Unanswered: {len(quiz['questions'])-len(quiz['answers'])}")
    rows = [[InlineKeyboardButton(f"{key} · {('SELECTED' if picked == key else 'ANSWER')}", callback_data=f"study:practice:answer:{key}")] for key, _ in options]
    nav = []
    if i > 0: nav.append(InlineKeyboardButton("⬅️ PREVIOUS", callback_data="study:practice:prev"))
    if i < len(quiz["questions"])-1: nav.append(InlineKeyboardButton("NEXT ➡️", callback_data="study:practice:next"))
    if nav: rows.append(nav)
    palette_start = max(0, i - 4); palette_end = min(len(quiz["questions"]), palette_start + 9)
    palette = []
    for j in range(palette_start, palette_end):
        status = "●" if str(j) in quiz["answers"] else "○"
        if j == i: status = "▶"
        palette.append(InlineKeyboardButton(f"{status}{j+1}", callback_data=f"study:practice:goto:{j}"))
    if palette: rows.append(palette)
    rows.append([InlineKeyboardButton(("⭐ REMOVE REVIEW MARK" if i in quiz.get("review", []) else "⭐ MARK FOR REVIEW"), callback_data="study:practice:review")])
    rows.append([InlineKeyboardButton("🏁 SUBMIT PRACTICE", callback_data="study:practice:submit")])
    await query.edit_message_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")


async def tracker_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != "private" or not update.effective_user or not update.effective_message:
        return
    if (not _elisha_is_owner(update.effective_user.id)):
        with _db() as c:
            registered = c.execute("SELECT 1 FROM tracker_users WHERE user_id=?", (update.effective_user.id,)).fetchone()
        if not registered:
            return
    owner_wait = context.user_data.get("study_owner_wait")
    if owner_wait and _elisha_is_owner(update.effective_user.id):
        raw=(update.effective_message.text or "").strip()
        gid, field = owner_wait
        if field == "message_html":
            # Telegram HTML serialization retains bold/italic/underline/quotes and custom-emoji IDs.
            raw = (getattr(update.effective_message, "text_html", None) or raw).strip()
        if field in {"group_time", "dm_time"}:
            parsed = _parse_time(raw)
            if not parsed:
                await update.effective_message.reply_text("Invalid time. Send a 12-hour time such as 7:00 PM or 8:30 AM.")
                return
            raw = parsed
        elif field not in {"message_html", "button_text"}:
            context.user_data.pop("study_owner_wait", None)
            return
        elif field == "button_text":
            raw = raw[:64]
        elif field == "message_html":
            raw = raw[:4000]
        context.user_data.pop("study_owner_wait", None)
        if field in {"message_html", "button_text"}:
            context.user_data["study_owner_draft"] = (gid, field, raw)
            with _db() as c: current = c.execute("SELECT message_html,button_text FROM tracker_groups WHERE chat_id=?", (gid,)).fetchone()
            preview_message = raw if field == "message_html" else (current["message_html"] or "✨ <b>ELISHA — DAILY STUDY CHECK-IN</b>\n\nTime to update your preparation.")
            preview_button = raw if field == "button_text" else (current["button_text"] or "🎯 TRACK YOUR PREPARATION")
            kb = InlineKeyboardMarkup([[InlineKeyboardButton(preview_button, callback_data="study:home", style="primary")],[InlineKeyboardButton("👁 PREVIEW", callback_data="study:owner:draft_preview"), InlineKeyboardButton("💾 SAVE", callback_data="study:owner:draft_save")],[InlineKeyboardButton("❌ DISCARD", callback_data="study:owner:draft_cancel")]])
            await update.effective_message.reply_text("<b>NOTIFICATION DRAFT — REVIEW BEFORE SAVING</b>\n\n"+preview_message, reply_markup=kb, parse_mode="HTML")
        else:
            with _db() as c: c.execute(f"UPDATE tracker_groups SET {field}=? WHERE chat_id=?", (raw, gid))
            await update.effective_message.reply_text(f"✅ {field.replace('_',' ').title()} updated to {_fmt_time(raw)} IST.")
        return
    wait = context.user_data.get("study_wait")
    if wait in {"start_date", "target_date"}:
        raw_date = (update.effective_message.text or "").strip()
        try:
            parsed_date = date.fromisoformat(raw_date)
            if parsed_date.isoformat() != raw_date: raise ValueError
        except ValueError:
            await update.effective_message.reply_text("Invalid date. Use YYYY-MM-DD, for example 2026-11-13."); return
        if wait == "target_date":
            with _db() as c:
                current = c.execute("SELECT start_date FROM tracker_settings WHERE user_id=?", (update.effective_user.id,)).fetchone()
                if current and current["start_date"] and parsed_date < date.fromisoformat(current["start_date"]):
                    await update.effective_message.reply_text("The target date cannot be earlier than the preparation start date."); return
                c.execute("UPDATE tracker_settings SET target_date=? WHERE user_id=?", (raw_date,update.effective_user.id))
                c.execute("UPDATE tracker_onboarding SET step='daily_target',updated_at=? WHERE user_id=?", (_now().isoformat(timespec="seconds"),update.effective_user.id))
            context.user_data.pop("study_wait",None)
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("4 HOURS",callback_data="study:onboard:target:240"),InlineKeyboardButton("6 HOURS",callback_data="study:onboard:target:360")],[InlineKeyboardButton("8 HOURS",callback_data="study:onboard:target:480"),InlineKeyboardButton("10 HOURS",callback_data="study:onboard:target:600")],[InlineKeyboardButton("⬅️ BACK",callback_data="study:onboard:back:target")]])
            await update.effective_message.reply_text("<b>STEP 5 OF 5 · DAILY STUDY TARGET</b>\n\nChoose your daily study target:",reply_markup=kb,parse_mode="HTML")
        else:
            with _db() as c: c.execute("UPDATE tracker_settings SET start_date=? WHERE user_id=?", (raw_date,update.effective_user.id)); c.execute("UPDATE tracker_onboarding SET step='target_date',updated_at=? WHERE user_id=?", (_now().isoformat(timespec="seconds"),update.effective_user.id))
            context.user_data["study_wait"] = "target_date"
            await update.effective_message.reply_text(
                "<b>STEP 4 OF 5 · TARGET COMPLETION DATE</b>\\n\\nSend YYYY-MM-DD.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK", callback_data="study:onboard:back:start"),
                                                    InlineKeyboardButton("❌ CANCEL", callback_data="study:cancel")]]),
                parse_mode="HTML",
            )
        return
    if wait == "log_value":
        pending = context.user_data.get("study_pending_log") or {}
        try: value = int((update.effective_message.text or "").strip())
        except ValueError: value = -1
        kind = pending.get("kind"); subject = pending.get("subject")
        upper = 500 if kind == "dpp" else 720
        lower = 0 if kind == "dpp" else 1
        if not subject or kind not in {"lecture", "dpp", "revision"} or not lower <= value <= upper:
            await update.effective_message.reply_text(f"Enter a whole number from {lower} to {upper}."); return
        minutes = 0 if kind == "dpp" else value
        with _db() as c:
            c.execute("INSERT INTO tracker_logs(user_id,subject,minutes,log_date,kind,units,created_at) VALUES(?,?,?,?,?,?,?)", (update.effective_user.id, subject, minutes, _now().date().isoformat(), kind, max(1,value) if kind == "dpp" else 1, _now().isoformat(timespec="seconds")))
        context.user_data.pop("study_pending_log", None); context.user_data.pop("study_wait", None)
        await update.effective_message.reply_text("✅ Your study update has been saved.\n\n"+_dashboard(update.effective_user.id), reply_markup=_member_menu(update.effective_user.id if update.effective_user else None), parse_mode="HTML")
        return
    if wait == "timetable":
        raw = (update.effective_message.text or "").strip(); parts = [x.strip() for x in raw.split("|")]
        days = {"monday":0,"tuesday":1,"wednesday":2,"thursday":3,"friday":4,"saturday":5,"sunday":6}
        if len(parts) != 5 or parts[0].lower() not in days:
            await update.effective_message.reply_text("Invalid format. Example: Monday | 07:00 | 08:00 | Physics | Lecture"); return
        try:
            start = datetime.strptime(parts[1], "%H:%M").strftime("%H:%M"); end = datetime.strptime(parts[2], "%H:%M").strftime("%H:%M")
            if end <= start: raise ValueError
        except ValueError:
            await update.effective_message.reply_text("Invalid time range. Use 24-hour HH:MM and ensure end is later than start."); return
        with _db() as c: c.execute("INSERT INTO tracker_timetable(user_id,weekday,start_time,end_time,subject,activity) VALUES(?,?,?,?,?,?)", (update.effective_user.id, days[parts[0].lower()], start, end, parts[3][:60], parts[4][:40]))
        context.user_data.pop("study_wait", None); await update.effective_message.reply_text("✅ Timetable slot saved.", reply_markup=_member_menu(update.effective_user.id if update.effective_user else None)); return
    if wait == "chapter":
        raw = (update.effective_message.text or "").strip(); parts = [x.strip() for x in raw.split("|", 1)]
        if len(parts) != 2 or not all(parts): await update.effective_message.reply_text("Invalid format. Send: Physics | Motion in a Straight Line"); return
        with _db() as c: c.execute("INSERT OR IGNORE INTO tracker_chapters(user_id,subject,chapter,status,created_at) VALUES(?,?,?,'not_started',?)", (update.effective_user.id, parts[0][:60], parts[1][:120], _now().isoformat(timespec="seconds")))
        context.user_data.pop("study_wait", None); await update.effective_message.reply_text("✅ Chapter saved.", reply_markup=_member_menu(update.effective_user.id if update.effective_user else None)); return
    if wait == "practice_count":
        try: count = int((update.effective_message.text or "").strip())
        except ValueError: count = 0
        if not 1 <= count <= 200:
            await update.effective_message.reply_text("Enter a whole number from 1 to 200."); return
        context.user_data["study_practice_count"] = count
        context.user_data.pop("study_wait", None)
        await update.effective_message.reply_text(
            f"🧮 Question count saved: {count}.\n\nChoose a timer per question:",
            reply_markup=_practice_timer_keyboard(),
        ); return
    if wait == "practice_timer":
        try: timer = int((update.effective_message.text or "").strip())
        except ValueError: timer = -1
        if timer != 0 and not 5 <= timer <= 600:
            await update.effective_message.reply_text("Send 0 (no timer) or a whole number from 5 to 600 seconds."); return
        context.user_data["study_practice_timer"] = timer
        context.user_data.pop("study_wait", None)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton(x, callback_data=f"study:practice:difficulty:{x.lower()}")] for x in ("Easy", "Medium", "Hard", "Mixed")] +
                                  [[InlineKeyboardButton("⬅️ BACK", callback_data="study:practice:count:menu")],
                                   [InlineKeyboardButton("❌ CANCEL", callback_data="study:home")]])
        await update.effective_message.reply_text("Choose question difficulty:", reply_markup=kb); return
    if wait not in {"subject", "batch"} and not str(wait).startswith("teacher:"):
        return
    name = (update.effective_message.text or "").strip()[:80]
    context.user_data.pop("study_wait",None)
    if not name:
        await update.effective_message.reply_text("Please send a valid value."); return
    _ensure_user(update.effective_user)
    label = "🎓 Batch updated: " if wait == "batch" else (
        "🧑‍🏫 Teacher updated: " if str(wait).startswith("teacher:") else "✅ Subject saved: "
    )
    with _db() as c:
        if wait == "batch":
            c.execute(
                "UPDATE tracker_settings SET batch_name=? WHERE user_id=?",
                (name, update.effective_user.id),
            )
            c.execute(
                "UPDATE tracker_onboarding SET step='teachers',updated_at=? WHERE user_id=?",
                (_now().isoformat(timespec="seconds"), update.effective_user.id),
            )
        elif str(wait).startswith("teacher:"):
            try:
                subject_id = int(str(wait).split(":", 1)[1])
            except ValueError:
                await update.effective_message.reply_text("Invalid subject selection. Please try again.")
                return
            c.execute(
                "UPDATE tracker_subjects SET teacher=? WHERE id=? AND user_id=?",
                (name, subject_id, update.effective_user.id),
            )
        else:
            c.execute(
                "INSERT OR IGNORE INTO tracker_subjects(user_id,name,teacher) VALUES(?,?,?)",
                (update.effective_user.id, name, "Custom"),
            )
    if wait == "batch":
        await update.effective_message.reply_text(
            label + escape(name) + "\n\n<b>STEP 2 OF 5 · SELECT YOUR TEACHERS</b>",
            reply_markup=_teacher_setup_markup(update.effective_user.id, True),
            parse_mode="HTML",
        )
    elif str(wait).startswith("teacher:"):
        with _db() as c:
            onboarding_row = c.execute(
                "SELECT completed FROM tracker_onboarding WHERE user_id=?",
                (update.effective_user.id,),
            ).fetchone()
        onboarding = bool(onboarding_row and not onboarding_row["completed"])
        await update.effective_message.reply_text(
            label + escape(name) + "\n\n" +
            ("Select another subject or finish setup." if onboarding
             else "Select another subject or return to the dashboard."),
            reply_markup=_teacher_setup_markup(update.effective_user.id, onboarding),
            parse_mode="HTML",
        )
    else:
        await update.effective_message.reply_text(
            label + escape(name),
            reply_markup=_member_menu(update.effective_user.id if update.effective_user else None),
            parse_mode="HTML",
        )


async def owner_settings_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Tracker configuration is intentionally embedded in /settings -> selected group -> Study Tracker.
    if update.effective_message:
        await update.effective_message.reply_text("Open /settings, select one group, then choose 📈 Study Tracker.")


async def _owner_callback(q, context, data):
    parts = data.split(":")
    if len(parts) >= 3 and parts[2] == "draft_preview":
        draft = context.user_data.get("study_owner_draft")
        if not draft:
            await q.answer("No pending draft.", show_alert=True); return
        gid, field, value = draft
        with _db() as c: current = c.execute("SELECT message_html,button_text FROM tracker_groups WHERE chat_id=?", (gid,)).fetchone()
        message = value if field == "message_html" else (current["message_html"] or "✨ <b>ELISHA — DAILY STUDY CHECK-IN</b>\n\nTime to update your preparation.")
        button = value if field == "button_text" else (current["button_text"] or "🎯 TRACK YOUR PREPARATION")
        kb = InlineKeyboardMarkup([[InlineKeyboardButton(button, callback_data="study:home", style="primary")], [InlineKeyboardButton("💾 SAVE DRAFT", callback_data="study:owner:draft_save"), InlineKeyboardButton("❌ DISCARD", callback_data="study:owner:draft_cancel")]])
        await q.answer(); await q.edit_message_text(message, reply_markup=kb, parse_mode="HTML")
    elif len(parts) >= 3 and parts[2] == "draft_save":
        draft = context.user_data.pop("study_owner_draft", None)
        if not draft: await q.answer("No pending draft.", show_alert=True); return
        gid, field, value = draft
        with _db() as c: c.execute(f"UPDATE tracker_groups SET {field}=? WHERE chat_id=?", (value, gid))
        await q.answer("Saved"); await q.edit_message_text("✅ Notification draft saved.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK TO TRACKER SETTINGS", callback_data=f"study:owner:settings:{gid}")]]))
    elif len(parts) >= 3 and parts[2] == "draft_cancel":
        draft = context.user_data.pop("study_owner_draft", None)
        await q.answer("Draft discarded")
        gid = draft[0] if draft else 0
        await q.edit_message_text("❌ Draft discarded. Saved settings were not changed.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK", callback_data=f"study:owner:settings:{gid}")]]))
    elif len(parts) >= 4 and parts[2] == "settings":
        gid = int(parts[3])
        with _db() as c: row = c.execute("SELECT title,enabled,group_time,dm_time,message_html,button_text FROM tracker_groups WHERE chat_id=?", (gid,)).fetchone()
        if not row: await q.answer("Group settings not found", show_alert=True); return
        kb = InlineKeyboardMarkup([[InlineKeyboardButton(("🟢 Group reminder ON" if row['enabled'] else "🔴 Group reminder OFF"), callback_data=f"study:owner:toggle:{gid}")],[InlineKeyboardButton(f"🕖 Group time: {_fmt_time(row['group_time'])}", callback_data=f"study:owner:time:{gid}:group_time")],[InlineKeyboardButton(f"🔔 Member DM time: {_fmt_time(row['dm_time'])}", callback_data=f"study:owner:time:{gid}:dm_time")],[InlineKeyboardButton("✏️ EDIT MESSAGE", callback_data=f"study:owner:edit:{gid}:message_html")],[InlineKeyboardButton("🔘 EDIT BUTTON", callback_data=f"study:owner:edit:{gid}:button_text")],[InlineKeyboardButton("👁 PREVIEW", callback_data=f"study:owner:preview:{gid}")]])
        await q.answer(); await q.edit_message_text(f"✨ <b>STUDY TRACKER SETTINGS</b>\nGroup: {escape(row['title'] or str(gid))}\nNotifications: {'ON' if row['enabled'] else 'OFF'}\nGroup reminder: {_fmt_time(row['group_time'])} IST\nMember reminder: {_fmt_time(row['dm_time'])} IST", reply_markup=kb, parse_mode="HTML")
    if len(parts) >= 4 and parts[2] == "toggle":
        gid = int(parts[3])
        with _db() as c:
            row = c.execute("SELECT enabled FROM tracker_groups WHERE chat_id=?", (gid,)).fetchone()
            if row:
                val = 0 if row["enabled"] else 1
                c.execute("UPDATE tracker_groups SET enabled=? WHERE chat_id=?", (val, gid))
            else:
                val = 1
                c.execute("INSERT INTO tracker_groups(chat_id,enabled) VALUES(?,?)", (gid, val))
        await q.answer("Group reminder " + ("ON" if val else "OFF"))
        await q.edit_message_text("Group reminder is now <b>" + ("ON" if val else "OFF") + "</b>.", parse_mode="HTML")
    elif len(parts) >= 5 and parts[2] == "time":
        gid = int(parts[3]); field = parts[4]
        if field not in {"group_time", "dm_time"}: return
        context.user_data["study_owner_wait"] = (gid, field)
        await q.answer()
        await q.edit_message_text("Send the new time in 12-hour format, for example <b>7:00 PM</b> or <b>8:30 AM</b>.", parse_mode="HTML")
    elif len(parts) >= 5 and parts[2] == "edit":
        gid = int(parts[3]); field = parts[4]
        if field not in {"message_html", "button_text"}: return
        context.user_data["study_owner_wait"] = (gid, field)
        prompt = ("Send the complete group notification message. HTML formatting is supported: &lt;b&gt;, &lt;i&gt;, &lt;u&gt;, &lt;blockquote&gt;, &lt;code&gt;. Telegram custom emoji markup is supported: &lt;tg-emoji emoji-id=\"ID\">✨&lt;/tg-emoji&gt;." if field == "message_html" else "Send the exact button label, including emojis.")
        await q.answer()
        await q.edit_message_text("✏️ <b>EDIT GROUP NOTIFICATION</b>\n\n" + prompt, parse_mode="HTML")
    elif len(parts) >= 4 and parts[2] == "preview":
        gid = int(parts[3])
        with _db() as c: row = c.execute("SELECT title,message_html,button_text FROM tracker_groups WHERE chat_id=?", (gid,)).fetchone()
        msg = (row["message_html"] or "✨ <b>ELISHA — DAILY STUDY CHECK-IN</b>\n\nTime to review your preparation. Update your lectures, practice and revision progress in your personal tracker.")
        kb = InlineKeyboardMarkup([[InlineKeyboardButton(row["button_text"] or "🎯 TRACK YOUR PREPARATION", callback_data="study:home", style="primary")]])
        await q.answer()
        await q.edit_message_text(msg, reply_markup=kb, parse_mode="HTML")
    elif len(parts) >= 3 and parts[2] == "members":
        with _db() as c:
            rows = c.execute("SELECT user_id,name,username,last_seen FROM tracker_users ORDER BY last_seen DESC LIMIT 40").fetchall()
        buttons = [[InlineKeyboardButton(
            f"👤 {(r['name'] or 'Student')[:28]} · {r['user_id']}",
            callback_data=f"study:owner:member:{r['user_id']}"
        )] for r in rows]
        buttons.append([InlineKeyboardButton("⬅️ BACK", callback_data="study:owner:stats")])
        await q.answer()
        await q.edit_message_text(
            "👥 <b>REGISTERED TRACKER MEMBERS</b>\n\nSelect a member to inspect their private progress dashboard.",
            reply_markup=InlineKeyboardMarkup(buttons), parse_mode="HTML"
        )
    elif len(parts) >= 4 and parts[2] == "member":
        uid = int(parts[3])
        today = _now().date().isoformat()
        week_start = (_now().date() - timedelta(days=_now().date().weekday())).isoformat()
        with _db() as c:
            member = c.execute("SELECT * FROM tracker_users WHERE user_id=?", (uid,)).fetchone()
            settings = c.execute("SELECT daily_target,batch_name,reminders FROM tracker_settings WHERE user_id=?", (uid,)).fetchone()
            today_mins = c.execute("SELECT COALESCE(SUM(minutes),0) n FROM tracker_logs WHERE user_id=? AND log_date=?", (uid,today)).fetchone()["n"]
            week_mins = c.execute("SELECT COALESCE(SUM(minutes),0) n FROM tracker_logs WHERE user_id=? AND log_date>=?", (uid,week_start)).fetchone()["n"]
            total = c.execute("SELECT COALESCE(SUM(minutes),0) n FROM tracker_logs WHERE user_id=?", (uid,)).fetchone()["n"]
            kinds = c.execute("SELECT kind,COUNT(*) n FROM tracker_logs WHERE user_id=? GROUP BY kind", (uid,)).fetchall()
            subjects = c.execute("SELECT subject,COUNT(*) n,COALESCE(SUM(minutes),0) mins FROM tracker_logs WHERE user_id=? GROUP BY subject ORDER BY mins DESC LIMIT 10", (uid,)).fetchall()
        if not member:
            await q.answer("Member not found", show_alert=True); return
        kind_map = {r["kind"]: r["n"] for r in kinds}
        subject_lines = "\n".join(f"• {escape(r['subject'])}: {r['n']} updates · {r['mins']//60}h {r['mins']%60:02d}m" for r in subjects) or "No subject activity yet."
        target = int(settings["daily_target"] if settings else 360)
        pct = min(100, int(today_mins * 100 / target)) if target else 0
        safe_name = escape(member["name"] or "Student")
        await q.answer()
        await q.edit_message_text(
            f"👤 <b>MEMBER PERFORMANCE — {safe_name}</b>\n\n"
            f"🆔 <code>{uid}</code> · @{escape(member['username'] or 'not_set')}\n"
            f"📅 Registered: {escape(member['created_at'][:10])} · Last active: {escape(member['last_seen'][:16].replace('T',' '))}\n"
            f"🎓 Batch: <b>{escape(settings['batch_name'] if settings else 'Not set')}</b>\n"
            f"🔔 Personal reminders: <b>{'ON' if settings and settings['reminders'] else 'OFF'}</b>\n\n"
            f"📊 <b>TODAY</b> {today_mins//60}h {today_mins%60:02d}m / {target//60}h {target%60:02d}m · <b>{pct}%</b>\n"
            f"📈 This week: <b>{week_mins//60}h {week_mins%60:02d}m</b>\n"
            f"🏅 Total study: <b>{total//60}h {total%60:02d}m</b>\n"
            f"🎓 Lectures: <b>{kind_map.get('lecture',0)}</b> · 📝 DPPs: <b>{kind_map.get('dpp',0)}</b> · 🧠 Revision: <b>{kind_map.get('revision',0)}</b>\n\n"
            f"📚 <b>SUBJECT ACTIVITY</b>\n{subject_lines}",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ MEMBER LIST", callback_data="study:owner:members")]]),
            parse_mode="HTML", disable_web_page_preview=True
        )
    elif len(parts) >= 3 and parts[2] == "stats":
        with _db() as c:
            users = c.execute("SELECT COUNT(*) n FROM tracker_users").fetchone()["n"]
            active = c.execute("SELECT COUNT(*) n FROM tracker_users WHERE substr(last_seen,1,10)>=?", ((_now().date()-timedelta(days=6)).isoformat(),)).fetchone()["n"]
            today = _now().date().isoformat()
            hours = c.execute("SELECT COALESCE(SUM(minutes),0) n FROM tracker_logs WHERE log_date=?", (today,)).fetchone()["n"]
            lectures = c.execute("SELECT COUNT(*) n FROM tracker_logs WHERE log_date=? AND kind='lecture'", (today,)).fetchone()["n"]
            dpps = c.execute("SELECT COUNT(*) n FROM tracker_logs WHERE log_date=? AND kind='dpp'", (today,)).fetchone()["n"]
            groups = c.execute("SELECT COUNT(*) n FROM tracker_groups WHERE enabled=1").fetchone()["n"]
            inactive = max(0, users-active)
            month_start = _now().date().replace(day=1).isoformat()
            month_minutes = c.execute("SELECT COALESCE(SUM(minutes),0) n FROM tracker_logs WHERE log_date>=?", (month_start,)).fetchone()["n"]
            group_rows = c.execute("SELECT title,chat_id,enabled,last_sent,group_time,COUNT(DISTINCT u.user_id) members FROM tracker_groups g LEFT JOIN tracker_users u ON u.group_id=g.chat_id GROUP BY g.chat_id ORDER BY members DESC LIMIT 10").fetchall()
            delivery = c.execute("SELECT target_type,status,COUNT(*) n FROM tracker_delivery_log WHERE substr(scheduled_for,1,10)=? GROUP BY target_type,status", (today,)).fetchall()
            recent = c.execute("SELECT name,username,user_id,last_seen FROM tracker_users ORDER BY last_seen DESC LIMIT 12").fetchall()
        member_lines = "\n".join(f"• {escape(r['name'] or 'Student')} (@{escape(r['username'] or 'no_username')}) — <code>{r['user_id']}</code>" for r in recent) or "No members registered yet."
        group_lines = "\n".join(f"• {escape(r['title'] or str(r['chat_id']))}: {r['members']} members · {'ON' if r['enabled'] else 'OFF'} · Last sent: {r['last_sent'] or 'Never'}" for r in group_rows) or "No groups configured."
        delivery_lines = "\n".join(f"• {r['target_type'].title()} {r['status']}: {r['n']}" for r in delivery) or "No reminder attempts logged today."
        await q.answer()
        await q.edit_message_text(
            "👑 <b>ELISHA — OWNER STUDY OVERVIEW</b>\n\n"
            f"👥 Registered members: <b>{users}</b>\n⚡ Active in last 7 days: <b>{active}</b> · Inactive: <b>{inactive}</b>\n"
            f"📣 Groups with reminders ON: <b>{groups}</b>\n📆 Month-to-date study: <b>{month_minutes//60}h {month_minutes%60:02d}m</b>\n\n"
            f"📅 <b>TODAY'S ACTIVITY</b>\n⏱ Study time: <b>{hours//60}h {hours%60:02d}m</b>\n"
            f"🎓 Lectures logged: <b>{lectures}</b>\n📝 DPPs logged: <b>{dpps}</b>\n\n"
            f"🏘 <b>GROUP ACTIVITY</b>\n{group_lines}\n\n"
            f"🔔 <b>REMINDER DELIVERY TODAY</b>\n{delivery_lines}\n\n"
            f"👤 <b>RECENT MEMBERS</b>\n{member_lines}", parse_mode="HTML")


async def render_group_tracker_settings(query, group_id: int, telegram_chat_id: int, group_title: str):
    with _db() as c:
        c.execute("INSERT OR IGNORE INTO tracker_groups(chat_id,title,enabled) VALUES(?,?,0)",(telegram_chat_id,group_title))
        row=c.execute("SELECT enabled,group_time,dm_time,message_html,button_text FROM tracker_groups WHERE chat_id=?",(telegram_chat_id,)).fetchone()
    kb=InlineKeyboardMarkup([
        [InlineKeyboardButton(("🟢 Group reminder ON" if row['enabled'] else "🔴 Group reminder OFF"),callback_data=f"study:owner:toggle:{telegram_chat_id}")],
        [InlineKeyboardButton(f"🕖 Group notification: {_fmt_time(row['group_time'])}",callback_data=f"study:owner:time:{telegram_chat_id}:group_time")],
        [InlineKeyboardButton(f"🔔 Member DM reminder: {_fmt_time(row['dm_time'])}",callback_data=f"study:owner:time:{telegram_chat_id}:dm_time")],
        [InlineKeyboardButton("✏️ EDIT GROUP MESSAGE",callback_data=f"study:owner:edit:{telegram_chat_id}:message_html")],
        [InlineKeyboardButton("🔘 EDIT BUTTON TEXT",callback_data=f"study:owner:edit:{telegram_chat_id}:button_text")],
        [InlineKeyboardButton("👁 PREVIEW NOTIFICATION",callback_data=f"study:owner:preview:{telegram_chat_id}")],
        [InlineKeyboardButton("⏳ DAILY NEET COUNTDOWN STUDIO",callback_data=f"cdstudio:open:{telegram_chat_id}:{group_id}")],
        [InlineKeyboardButton("👑 OWNER DASHBOARD",callback_data="study:owner:stats")],
        [InlineKeyboardButton("👥 MEMBER DIRECTORY",callback_data="study:owner:members")],
        [InlineKeyboardButton("◀️ BACK TO GROUP SETTINGS",callback_data=f"settings_group:{group_id}")],
    ])
    await query.edit_message_text(f"✨ <b>STUDY TRACKER — {group_title}</b>\n\nOnly this selected group's reminder is configured here.\n\nGroup reminder: <b>{'ON' if row['enabled'] else 'OFF'}</b>\nGroup time: <b>{_fmt_time(row['group_time'])} IST</b>\nMember DM time: <b>{_fmt_time(row['dm_time'])} IST</b>\n\nTap any setting to customize it. All times use 12-hour IST.",reply_markup=kb,parse_mode="HTML")


async def study_notification_loop(application: Application):
    """Send per-group announcements and private member reminders using IST."""
    while True:
        now = _now()
        today = now.date().isoformat()
        clock = now.strftime("%H:%M")
        try:
            with _db() as c:
                groups = c.execute(
                    "SELECT chat_id,title,last_sent,group_time,message_html,button_text,dm_time "
                    "FROM tracker_groups WHERE enabled=1"
                ).fetchall()
            for g in groups:
                if g["group_time"] != clock or g["last_sent"] == today:
                    continue
                try:
                    me = await application.bot.get_me()
                    link = f"https://t.me/{me.username}?start=study_tracker_{g['chat_id']}"
                    button = g["button_text"] or "📝 REGISTER / OPEN STUDY TRACKER"
                    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(button, url=link, style="primary")]])
                    body = g["message_html"] or (
                        "✨ <b>ELISHA — DAILY STUDY CHECK-IN</b>\n\n"
                        "Time to review your NEET preparation. Update your lectures, practice and revision progress in your personal tracker."
                    )
                    try:
                        from app.services.easy_buttons_pro import merge_easy_buttons
                        keyboard = merge_easy_buttons("study_tracker_group", chat_id=int(g["chat_id"]), base_markup=keyboard, is_group=True) or keyboard
                    except Exception:
                        pass
                    _st_sent = await application.bot.send_message(
                        chat_id=g["chat_id"], text=body, parse_mode="HTML", reply_markup=keyboard
                    )
                    try:
                        from app.services.easy_buttons_pro import capture_live_group_card
                        capture_live_group_card("study_tracker_group", chat_id=int(g["chat_id"]), text=body, sent_message=_st_sent, reply_markup=keyboard)
                    except Exception:
                        pass
                    with _db() as c:
                        c.execute("UPDATE tracker_groups SET last_sent=? WHERE chat_id=?", (today, g["chat_id"]))
                        c.execute("INSERT INTO tracker_delivery_log(target_type,target_id,scheduled_for,sent_at,status,error) VALUES('group',?,?,?,?, '')", (g["chat_id"], f"{today} {clock}", _now().isoformat(timespec="seconds"), "sent"))
                except Exception as exc:
                    with _db() as c: c.execute("INSERT INTO tracker_delivery_log(target_type,target_id,scheduled_for,sent_at,status,error) VALUES('group',?,?,?,?,?)", (g["chat_id"], f"{today} {clock}", _now().isoformat(timespec="seconds"), "failed", str(exc)[:500]))
                    print(f"STUDY_TRACKER_GROUP_NOTIFY {g['chat_id']}: {exc}", flush=True)

            try:
                registry = json.loads(PRIVATE_START_REGISTRY.read_text(encoding="utf-8"))
                started_ids = {int(uid) for uid in registry if str(uid).isdigit()} if isinstance(registry, dict) else set()
            except (OSError, ValueError, TypeError):
                started_ids = set()

            with _db() as c:
                users = c.execute(
                    "SELECT u.user_id,u.group_id,s.last_dm_sent FROM tracker_users u "
                    "JOIN tracker_settings s ON s.user_id=u.user_id "
                    "LEFT JOIN tracker_groups g ON g.chat_id=u.group_id "
                    "WHERE s.reminders=1 AND COALESCE(g.dm_time,'20:00')=?",
                    (clock,),
                ).fetchall()
            if users:
                me = await application.bot.get_me()
                for row in users:
                    if int(row["user_id"]) not in started_ids:
                        continue
                    if row["last_dm_sent"] == today:
                        continue
                    try:
                        payload = f"study_tracker_{row['group_id']}" if row["group_id"] else "study_tracker"
                        dm_link = f"https://t.me/{me.username}?start={payload}"
                        dm_keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(
                            "📝 REGISTER / OPEN STUDY TRACKER", url=dm_link, style="primary"
                        )]])
                        await application.bot.send_message(
                            chat_id=row["user_id"],
                            text="✨ <b>YOUR DAILY STUDY CHECK-IN</b>\n\nYour preparation update is ready. Record today's progress and review your personal target.",
                            parse_mode="HTML", reply_markup=dm_keyboard,
                        )
                        with _db() as c:
                            c.execute("UPDATE tracker_settings SET last_dm_sent=? WHERE user_id=?", (today, row["user_id"]))
                            c.execute("INSERT INTO tracker_delivery_log(target_type,target_id,scheduled_for,sent_at,status,error) VALUES('member',?,?,?,?, '')", (row["user_id"], f"{today} {clock}", _now().isoformat(timespec="seconds"), "sent"))
                    except Exception as exc:
                        with _db() as c: c.execute("INSERT INTO tracker_delivery_log(target_type,target_id,scheduled_for,sent_at,status,error) VALUES('member',?,?,?,?,?)", (row["user_id"], f"{today} {clock}", _now().isoformat(timespec="seconds"), "failed", str(exc)[:500]))
                        print(f"STUDY_TRACKER_DM_NOTIFY {row['user_id']}: {exc}", flush=True)
        except Exception as exc:
            print(f"STUDY_TRACKER_SCHEDULER_ERROR: {exc}", flush=True)
        await asyncio.sleep(30)


async def owner_settings_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q:
        await q.answer()
    await owner_settings_entry(update, context)


async def study_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    wait = context.user_data.get("study_wait")
    quiz = context.user_data.pop("study_poll_quiz", None) or _load_poll_session(update.effective_user.id)
    _delete_poll_session(update.effective_user.id)
    if quiz and quiz.get("poll_id"):
        context.application.bot_data.setdefault("study_poll_map", {}).pop(str(quiz["poll_id"]), None)
        try:
            await context.bot.stop_poll(chat_id=update.effective_user.id, message_id=quiz["poll_message_id"])
        except Exception:
            pass
        for message_id in (quiz.get("poll_message_id"), quiz.get("explanation_message_id")):
            if message_id:
                try:
                    await context.bot.delete_message(chat_id=update.effective_user.id, message_id=int(message_id))
                except Exception:
                    pass
    for key in ("study_wait", "study_owner_wait", "study_kind", "study_practice_count",
                "study_pending_log", "study_practice", "study_quiz", "study_practice_timer"):
        context.user_data.pop(key, None)
    if update.effective_message:
        user = update.effective_user
        with _db() as c:
            state = c.execute("SELECT completed,step FROM tracker_onboarding WHERE user_id=?", (user.id,)).fetchone() if user else None
        onboarding = bool(state and not state["completed"])
        if onboarding and wait == "batch":
            kb = InlineKeyboardMarkup([
                [InlineKeyboardButton("🚀 CONTINUE SETUP", callback_data="study:onboard:start")],
                [InlineKeyboardButton("⏭ SKIP SETUP", callback_data="study:onboard:skip")],
            ])
            await update.effective_message.reply_text("Input cancelled. Your setup is still saved.", reply_markup=kb)
        elif onboarding:
            await update.effective_message.reply_text(
                "❌ Current input cancelled. Your saved progress is unchanged.",
                reply_markup=_teacher_setup_markup(user.id, True),
            )
        else:
            await update.effective_message.reply_text(
                "❌ Current input cancelled. Your saved progress is unchanged.",
                reply_markup=_member_menu(update.effective_user.id if update.effective_user else None),
            )



def register_study_tracker(application: Application):
    init_db()
    from telegram.ext import CommandHandler
    application.add_handler(CommandHandler(["studytracker", "tracker", "neettracker"], open_tracker_for_user, filters=filters.ChatType.PRIVATE))
    application.add_handler(CommandHandler("studycancel", study_cancel, filters=filters.ChatType.PRIVATE), group=4)
    application.add_handler(CallbackQueryHandler(tracker_callback, pattern=r"^study:"), group=1)
    # Dedicated update groups prevent unrelated group handlers from shadowing poll events.
    application.add_handler(PollAnswerHandler(_poll_answer_update), group=10)
    application.add_handler(PollHandler(_poll_closed_update), group=10)
    application.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, tracker_text_input), group=4)

