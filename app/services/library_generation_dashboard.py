import asyncio
import html
import json
import logging
import os
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.db.session import SessionLocal

logger = logging.getLogger(__name__)

REFRESH_SECONDS = 10
IST = ZoneInfo("Asia/Kolkata")


async def _scalar(session, query, default=0):
    try:
        result = await session.execute(text(query))
        return result.scalar() or default
    except Exception:
        return default


def _independent_worker_running() -> bool:
    """Accurately detect running `app.services.ai_generation_runner` on Linux/Termux."""
    pid_file = Path(__file__).resolve().parents[2] / "ai_generation_worker.pid"
    try:
        if pid_file.exists():
            pid = int(pid_file.read_text(encoding="utf-8").strip())
            os.kill(pid, 0)
            cmdline = Path(f"/proc/{pid}/cmdline").read_bytes()
            if b"ai_generation_runner" in cmdline:
                return True
    except (OSError, ValueError):
        pass

    my_pid = str(os.getpid())
    try:
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit() or entry.name == my_pid:
                continue
            try:
                cmd = (entry / "cmdline").read_bytes()
                if b"ai_generation_runner" in cmd and b"python" in cmd.lower():
                    return True
            except OSError:
                continue
    except OSError:
        pass

    try:
        out = subprocess.check_output(
            ["ps", "-ef"], text=True, timeout=2, stderr=subprocess.DEVNULL
        )
        for line in out.splitlines():
            if "ai_generation_runner" in line and "grep" not in line:
                return True
    except Exception:
        pass

    return False


def _groq_keys_ok() -> bool:
    try:
        from app.services.library_generation_worker import _groq_keys_available
        if _groq_keys_available():
            return True
    except Exception:
        pass
    try:
        from app.services.api_key_manager import get_api_keys
        if any(k for _, k in get_api_keys("groq")):
            return True
    except Exception:
        pass
    return bool(os.getenv("GROQ_API_KEY", "").strip() or os.getenv("GROQ_API_KEYS", "").strip())


def _active_model_label() -> str:
    try:
        from app.services.ai_question_optimizer_v2 import GEN_MODEL_CHAIN
        if GEN_MODEL_CHAIN:
            return str(GEN_MODEL_CHAIN[0])
    except Exception:
        pass
    try:
        from app.services.library_ai_provider import DEFAULT_QUESTION_MODEL
        return str(DEFAULT_QUESTION_MODEL)
    except Exception:
        return "openai/gpt-oss-20b"


async def _dashboard_data() -> dict:
    """Single Unified Source of Truth for BOTH /livequestions and /aiquestions (Per-Subject Daily Target)."""
    async with SessionLocal() as session:
        ai_generated = await _scalar(
            session,
            "SELECT COUNT(*) FROM main.question_bank WHERE source='ai_generated'",
        )
        legacy = await _scalar(
            session,
            "SELECT COUNT(*) FROM main.question_bank "
            "WHERE source IS NULL OR source!='ai_generated'",
        )
        shared = await _scalar(
            session, "SELECT COUNT(*) FROM shared_library.question_bank"
        )

        jobs: dict[str, dict[str, int]] = {}
        try:
            result = await session.execute(text("""
                SELECT status, COUNT(*), COALESCE(SUM(accepted_count), 0)
                FROM library_generation_jobs
                GROUP BY status
            """))
            for row in result:
                jobs[row[0]] = {
                    "count": int(row[1] or 0),
                    "accepted": int(row[2] or 0),
                }
        except Exception:
            logger.exception("Failed to read library_generation_jobs summary")

        current = None
        try:
            result = await session.execute(text("""
                SELECT id, subject, chapter, target_count, accepted_count
                FROM library_generation_jobs
                WHERE status = 'running'
                ORDER BY started_at DESC, id DESC
                LIMIT 1
            """))
            row = result.first()
            if row:
                current = tuple(row)
        except Exception:
            pass

        daily_jobs, daily_queued_target, daily_accepted_all, in_flight = 0, 0, 0, 0
        subject_today: dict[str, dict[str, int]] = {}
        try:
            srows = (await session.execute(text("""
                SELECT subject,
                       COUNT(*),
                       COALESCE(SUM(target_count), 0),
                       COALESCE(SUM(accepted_count), 0),
                       COALESCE(SUM(CASE WHEN status IN ('queued','running')
                           THEN MAX(0, target_count - accepted_count) ELSE 0 END), 0),
                       COALESCE(SUM(CASE WHEN status IN ('queued','running') THEN 1 ELSE 0 END), 0)
                FROM library_generation_jobs
                WHERE auto_daily = 1
                  AND date(created_at, '+5 hours', '+30 minutes') = date('now', '+5 hours', '+30 minutes')
                GROUP BY subject
            """))).all()
            for s_name, jcnt, qtgt, acc, inf, act in srows:
                sname = str(s_name or "").strip()
                if not sname:
                    continue
                subject_today[sname] = {
                    "jobs": int(jcnt or 0),
                    "queued_target": int(qtgt or 0),
                    "accepted": int(acc or 0),
                    "in_flight": int(inf or 0),
                    "active_jobs": int(act or 0),
                }
                daily_jobs += int(jcnt or 0)
                daily_queued_target += int(qtgt or 0)
                daily_accepted_all += int(acc or 0)
                in_flight += int(inf or 0)
        except Exception:
            logger.exception("Failed to read per-subject daily breakdown")

        control = None
        try:
            settings = await session.execute(text("""
                SELECT enabled, daily_target, selected_subjects_json
                FROM ai_question_control
                WHERE id = 1
            """))
            control = settings.first()
        except Exception:
            pass

        enabled = bool(control[0]) if control else False
        per_subject_target = max(1, int(control[1] or 500)) if control else 500
        raw_subjects = control[2] if control else "[]"
        try:
            selected_subjects = json.loads(raw_subjects) if isinstance(raw_subjects, str) else list(raw_subjects or [])
            if not isinstance(selected_subjects, list):
                selected_subjects = []
        except Exception:
            selected_subjects = []
        selected_subjects = [str(s) for s in selected_subjects if str(s).strip()]

        # Build unified per-subject progress rows:
        # 1) All currently selected subjects (even if 0 done so far)
        # 2) Any other subject that already generated questions today (e.g. completed Zoology!)
        seen_subs: set[str] = set()
        subject_progress: list[dict] = []
        for s in selected_subjects:
            if s in seen_subs:
                continue
            seen_subs.add(s)
            acc = int(subject_today.get(s, {}).get("accepted", 0))
            rem = max(0, per_subject_target - acc)
            subject_progress.append({
                "subject": s,
                "selected": True,
                "accepted": acc,
                "target": per_subject_target,
                "remaining": rem,
                "completed": rem == 0,
                "active_jobs": int(subject_today.get(s, {}).get("active_jobs", 0)),
            })

        for s, info in sorted(subject_today.items()):
            if s in seen_subs or int(info.get("accepted", 0)) <= 0:
                continue
            seen_subs.add(s)
            acc = int(info.get("accepted", 0))
            rem = max(0, per_subject_target - acc)
            subject_progress.append({
                "subject": s,
                "selected": False,
                "accepted": acc,
                "target": per_subject_target,
                "remaining": rem,
                "completed": rem == 0,
                "active_jobs": int(info.get("active_jobs", 0)),
            })

        if selected_subjects:
            selected_target_total = per_subject_target * len(selected_subjects)
            selected_accepted_actual = sum(
                int(subject_today.get(s, {}).get("accepted", 0)) for s in selected_subjects
            )
            selected_accepted_capped = sum(
                min(per_subject_target, int(subject_today.get(s, {}).get("accepted", 0)))
                for s in selected_subjects
            )
            remaining_target = sum(
                max(0, per_subject_target - int(subject_today.get(s, {}).get("accepted", 0)))
                for s in selected_subjects
            )
        else:
            selected_target_total = per_subject_target
            selected_accepted_actual = daily_accepted_all
            selected_accepted_capped = min(per_subject_target, daily_accepted_all)
            remaining_target = max(0, per_subject_target - daily_accepted_all)

        return {
            "ai_generated": int(ai_generated),
            "legacy": int(legacy),
            "shared": int(shared),
            "jobs": jobs,
            "current": current,
            "enabled": enabled,
            "selected_subjects": selected_subjects,
            "daily_jobs": int(daily_jobs),
            "daily_queued_target": int(daily_queued_target),
            # Per-subject target + active selected totals
            "per_subject_target": per_subject_target,
            "daily_target": selected_target_total,
            "daily_accepted": selected_accepted_actual,
            "daily_bar_done": selected_accepted_capped,
            "daily_accepted_all": int(daily_accepted_all),
            "daily_remaining": remaining_target,
            "subject_progress": subject_progress,
            "in_flight": int(in_flight),
            "control": tuple(control) if control else None,
        }


async def get_unified_ai_status() -> dict:
    """Return full live metrics + runtime flags for both /livequestions and /aiquestions."""
    data = await _dashboard_data()
    data["worker_running"] = _independent_worker_running()
    data["groq_available"] = _groq_keys_ok()
    data["model_label"] = _active_model_label()
    data["now_ist"] = datetime.now(IST).strftime("%I:%M:%S %p IST")
    return data


def _make_bar(done: int, total: int, width: int = 12) -> str:
    if total <= 0:
        return "░" * width + " 0%"
    ratio = max(0.0, min(1.0, done / total))
    filled = int(round(ratio * width))
    pct = int(round(ratio * 100))
    return ("█" * filled) + ("░" * (width - filled)) + f" {pct}%"


def _format_dashboard(data, worker_running, groq_available):
    jobs = data["jobs"]
    auto_on = bool(data.get("enabled"))
    subs_list = data.get("selected_subjects") or []
    subj_label = ", ".join(str(s) for s in subs_list) if subs_list else "None"

    total_stored = int(data["ai_generated"]) + int(data["legacy"]) + int(data["shared"])
    queued = int(jobs.get("queued", {}).get("count", 0))
    running = int(jobs.get("running", {}).get("count", 0))
    done_jobs = int(jobs.get("completed", {}).get("count", 0))
    fail_jobs = int(jobs.get("failed", {}).get("count", 0))

    per_subj_target = max(1, int(data.get("per_subject_target") or data.get("daily_target") or 500))
    daily_target = max(1, int(data.get("daily_target") or per_subj_target))
    daily_accepted = int(data.get("daily_accepted") or 0)
    daily_bar_done = int(data.get("daily_bar_done", daily_accepted))
    daily_accepted_all = int(data.get("daily_accepted_all", daily_accepted))
    daily_rem = max(0, int(data.get("daily_remaining", max(0, daily_target - daily_accepted))))
    day_bar = _make_bar(daily_bar_done, daily_target)

    # Per-subject Today Progress block (shows BOTH completed subjects & newly selected subjects!)
    subj_rows = data.get("subject_progress") or []
    subj_lines: list[str] = []
    cur = data.get("current")
    cur_subj = str(cur[1]) if cur else ""
    for sp in subj_rows:
        s_name = html.escape(str(sp["subject"]))
        acc = int(sp["accepted"])
        tgt = int(sp["target"])
        rem_s = int(sp["remaining"])
        is_sel = bool(sp["selected"])
        if rem_s == 0:
            icon = "✅"
            tag = "Done" if is_sel else "Done • History"
        elif s_name == html.escape(cur_subj):
            icon = "▶️"
            tag = f"Left: {rem_s}"
        elif is_sel:
            icon = "⏳"
            tag = f"Left: {rem_s}"
        else:
            icon = "⏸"
            tag = "Paused"
        subj_lines.append(f"   {icon} <b>{s_name}:</b> {acc:,}/{tgt:,} <i>({tag})</i>")

    subj_block = ""
    if subj_lines:
        subj_block = "\n📋 <b>Today by Subject</b> <i>(" + f"{per_subj_target:,}/subject)</i>:\n" + "\n".join(subj_lines)
        if daily_accepted_all > daily_accepted:
            subj_block += f"\n   ∑ <i>All Subjects Today: <b>{daily_accepted_all:,}</b> Qs</i>"

    if cur:
        job_id, subject, chapter, job_target, accepted = cur
        job_target = int(job_target or 0)
        accepted = int(accepted or 0)
        job_bar = _make_bar(accepted, max(job_target, 1))
        now_block = (
            f"⚡ <b>Active:</b> #{job_id} • <b>{html.escape(str(subject))}</b>\n"
            f"📖 <i>{html.escape(str(chapter))}</i>\n"
            f"<code>[{job_bar}]</code> ({accepted}/{job_target})"
        )
    elif auto_on and not subs_list:
        now_block = "⚡ <b>Active:</b> ⚠️ Select at least 1 subject in /aiquestions"
    elif auto_on and daily_rem == 0:
        now_block = "⚡ <b>Active:</b> ✅ Selected subject(s) target completed! (Select new subject in /aiquestions to continue)"
    elif auto_on and queued > 0:
        now_block = f"⚡ <b>Active:</b> ⏳ Picking next queued job ({queued} waiting)..."
    elif auto_on and daily_rem > 0:
        now_block = "⚡ <b>Active:</b> 🔄 Auto-queueing next batch (24×7 mode)..."
    else:
        now_block = "⚡ <b>Active:</b> Idle (Auto-Gen OFF)"

    w_badge = "🟢 Active" if worker_running else "🔴 Off"
    g_badge = "🟢 Ready" if groq_available else "🔴 No Key"
    a_badge = "🟢 ON (24×7)" if auto_on else "🔴 OFF"
    model_lbl = html.escape(str(data.get("model_label") or _active_model_label()))
    now_ist = str(data.get("now_ist") or datetime.now(IST).strftime("%I:%M:%S %p IST"))

    return (
        "✨ <b>ELISHA • LIVE QUESTIONS</b> ✨\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        f"⚙️ <b>Worker:</b> {w_badge}  |  <b>Groq:</b> {g_badge}\n"
        f"🔁 <b>Auto-Gen:</b> {a_badge}  |  <b>Model:</b> <code>{model_lbl}</code>\n"
        f"🎯 <b>Selected:</b> {html.escape(subj_label)}\n\n"
        f"📚 <b>Total Bank:</b> <b>{total_stored:,}</b> "
        f"(AI: {int(data['ai_generated']):,} • Old: {int(data['legacy']):,})\n"
        f"📊 <b>Active Target:</b> <code>[{day_bar}]</code> <b>{daily_accepted}/{daily_target}</b> (Left: {daily_rem})"
        f"{subj_block}\n\n"
        f"{now_block}\n"
        f"📌 <b>Jobs:</b> ▶️ {running} • ⏳ {queued} • ✅ {done_jobs} • ❌ {fail_jobs}\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        f"<i>Updated: {now_ist} • /livequestions</i>"
    )


async def build_livequestions_view():
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup

    status = await get_unified_ai_status()
    # If Auto-Gen is ON and target remains with 0 active jobs, nudge 24x7 scheduler immediately
    running = int(status["jobs"].get("running", {}).get("count", 0))
    queued = int(status["jobs"].get("queued", {}).get("count", 0))
    if status["enabled"] and status["daily_remaining"] > 0 and running == 0 and queued == 0 and status["selected_subjects"]:
        try:
            from app.services.ai_question_scheduler import enqueue_daily_batch
            queued_now = await enqueue_daily_batch()
            if queued_now > 0:
                status = await get_unified_ai_status()
        except Exception:
            pass

    text_out = _format_dashboard(status, status["worker_running"], status["groq_available"])
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔄 Refresh Status", callback_data="livequestions:refresh")]
    ])
    return text_out, kb


async def library_generation_dashboard_loop(application, owner_id):
    return None


def start_library_generation_dashboard(application, owner_id):
    return None


async def stop_library_generation_dashboard(application):
    task = application.bot_data.pop("library_generation_dashboard_task", None)
    if task is not None and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
