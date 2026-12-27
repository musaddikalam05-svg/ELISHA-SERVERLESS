"""app/handlers/all_day_pro_controls.py — Advanced All-Day Quiz DM Control Center, Reports Inbox & Live Controls (v79).

Upgrades in v79:
- Red `🚩 Report` button below `📝 Detailed Solution` (strict answer-first popup lock + loud DM pin + Question ID + Member Mention)
- Unified Advanced `/alldayquiz` DM Control Center:
  * 🏘️ Select Group + 📍 Set Forum Topic ID directly from DM (link or numeric ID)
  * ⏱️ Interval Picker + ⚡ Post Next Now (skip wait timer instantly)
  * 📊 Live Quiz Stats & Top 5 Leaderboard preview in DM
  * 🚩 Reported Questions Inbox (view, fix A/B/C/D answer, delete bad Q, resolve & unpin)
  * ⚙️ Report Settings (toggle Report button, toggle Loud DM Pin, clear saved selection)
  * Complete ⬅️ Back buttons on every screen (zero dead ends!)
"""
from __future__ import annotations

import contextlib
import html
import json
import logging
import math
import re
import time
from pathlib import Path

from sqlalchemy import text
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.config.owners import get_owner_ids
from app.db.session import SessionLocal

logger = logging.getLogger("elisha.all_day_pro_controls")
OWNER_IDS = get_owner_ids()
BASE_DIR = Path(__file__).resolve().parents[2]
SETTINGS_PATH = BASE_DIR / "data" / "all_day_pro_settings.json"
_TOPIC_INPUT_KEY = "adpro_topic_input_v79"

INTERVAL_PRESETS = [
    ("1 min", 60),
    ("2 min", 120),
    ("5 min", 300),
    ("10 min", 600),
    ("15 min", 900),
    ("30 min", 1800),
    ("45 min", 2700),
    ("60 min", 3600),
]


def _load_settings() -> dict:
    try:
        if SETTINGS_PATH.is_file():
            d = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
    except Exception:
        pass
    return {"intervals": {}, "report_enabled": True, "loud_pin_reports": True}


def _save_settings(data: dict) -> None:
    try:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(SETTINGS_PATH)
        try:
            import sync_state as _ss
            _ss.request_instant_sync("all_day_pro_settings")
        except Exception:
            pass
    except Exception as exc:
        logger.warning("all_day_pro_settings save failed: %s", exc)


def get_all_day_interval_seconds(owner_id: int | None = None, default: int = 900) -> int:
    d = _load_settings()
    iv_map = d.get("intervals") or {}
    if owner_id is not None and str(owner_id) in iv_map:
        try:
            return max(30, min(7200, int(iv_map[str(owner_id)])))
        except Exception:
            pass
    if "default" in iv_map:
        try:
            return max(30, min(7200, int(iv_map["default"])))
        except Exception:
            pass
    return int(default)


def set_all_day_interval_seconds(owner_id: int, seconds: int) -> int:
    sec = max(30, min(7200, int(seconds)))
    d = _load_settings()
    iv_map = d.setdefault("intervals", {})
    iv_map[str(owner_id)] = sec
    iv_map["default"] = sec
    _save_settings(d)
    return sec


def get_report_button_enabled(owner_id: int | None = None) -> bool:
    d = _load_settings()
    return bool(d.get("report_enabled", True))


def toggle_report_button_enabled() -> bool:
    d = _load_settings()
    nxt = not bool(d.get("report_enabled", True))
    d["report_enabled"] = nxt
    _save_settings(d)
    return nxt


def get_loud_pin_enabled(owner_id: int | None = None) -> bool:
    d = _load_settings()
    return bool(d.get("loud_pin_reports", True))


def toggle_loud_pin_enabled() -> bool:
    d = _load_settings()
    nxt = not bool(d.get("loud_pin_reports", True))
    d["loud_pin_reports"] = nxt
    _save_settings(d)
    return nxt


def fmt_interval_label(seconds: int) -> str:
    s = int(seconds)
    if s < 60:
        return f"{s}s"
    if s % 3600 == 0:
        hrs = s // 3600
        return f"{hrs} hr" if hrs == 1 else f"{hrs} hrs"
    return f"{s // 60} min"


async def _approved_groups() -> list[tuple[int, str]]:
    try:
        async with SessionLocal() as s:
            r = await s.execute(
                text("SELECT id, title FROM groups WHERE chat_type IN ('group','supergroup') ORDER BY title ASC")
            )
            return [(int(x[0]), str(x[1] or x[0])) for x in r.fetchall()]
    except Exception:
        return []


async def render_all_day_control_panel(owner_id: int) -> tuple[str, InlineKeyboardMarkup]:
    """Unified Advanced All-Day Quiz DM Control Center (used by `/alldayquiz`, `all_day_quiz_menu`, `all_day_refresh`)."""
    from app.handlers import all_day_quiz as adq
    from app.services.all_day_report_pro import ensure_report_schema, get_open_reports_count

    async with SessionLocal() as s:
        await adq.ensure_schema(s)
        await ensure_report_schema(s)
        topic_r = await s.execute(
            text("SELECT chat_id, thread_id, registered_at FROM all_day_quiz_topics WHERE owner_id=:o"),
            {"o": int(owner_id)},
        )
        topic = topic_r.first()
        cfg_r = await s.execute(
            text("SELECT id, status, next_index, question_ids_json, send_state FROM all_day_quiz_configs WHERE owner_id=:o ORDER BY id DESC LIMIT 1"),
            {"o": int(owner_id)},
        )
        cfg = cfg_r.mappings().first()
        pending_r = await s.execute(
            text("SELECT question_ids_json FROM all_day_quiz_pending WHERE owner_id=:o"),
            {"o": int(owner_id)},
        )
        pending = pending_r.first()

    open_reports = await get_open_reports_count()
    iv_sec = get_all_day_interval_seconds(owner_id)
    iv_lbl = fmt_interval_label(iv_sec)
    rep_on = get_report_button_enabled(owner_id)
    pin_on = get_loud_pin_enabled(owner_id)

    groups_map = dict(await _approved_groups())
    if topic:
        g_name = groups_map.get(int(topic[0]), str(topic[0]))
        th_val = int(topic[1] or 0)
        th_part = f" · Topic <code>#{th_val}</code>" if th_val > 1 else " · <code>General / Whole Group</code>"
        topic_text = f"✅ <b>Target:</b> {html.escape(g_name)} (<code>{topic[0]}</code>{th_part})"
    else:
        topic_text = "⚠️ <b>No target group set.</b> Tap <b>🏘️ Select Group</b> below (or use <code>/setalldayquiz</code>)."

    is_running = False
    status = "📭 <b>Status:</b> No quiz configured yet. Tap <b>⚙️ Chapters &amp; Qty</b> to set up."
    if cfg:
        ids = json.loads(cfg["question_ids_json"] or "[]")
        st_str = str(cfg["status"] or "unknown").upper()
        is_running = (st_str == "RUNNING")
        st_ico = "🟢" if st_str == "RUNNING" else ("⏸" if st_str == "PAUSED" else "🏁")
        status = f"{st_ico} <b>Latest Quiz:</b> <b>{html.escape(st_str)}</b> · Progress <code>{min(int(cfg['next_index'] or 0), len(ids))}/{len(ids)}</code>"
        if pending and st_str not in ("RUNNING", "PAUSED"):
            pids = json.loads(pending[0] or "[]")
            status += f"\n📦 <b>Saved Queue:</b> <code>{len(pids)}</code> questions ready — tap <b>▶️ Start</b>!"
    elif pending:
        ids = json.loads(pending[0] or "[]")
        status = f"📦 <b>Selection Saved:</b> <code>{len(ids)}</code> questions ready — tap <b>▶️ Start</b>!"

    runner_line = ""
    if cfg and str(cfg["status"] or "").lower() == "running":
        cid_live = int(cfg["id"])
        from app.services.all_day_report_pro import get_runner_phase
        task_obj = adq._RUNNING_TASKS.get(cid_live)
        alive = (cid_live in adq._RUNNING_CONFIGS) and (task_obj is not None) and (not task_obj.done())
        if alive:
            ph = get_runner_phase(cid_live)
            p_name = str(ph.get("phase") or "active")
            next_at = float(ph.get("next_at") or 0.0)
            if p_name == "waiting" and next_at > 0:
                rem = max(0, int(round(next_at - time.monotonic())))
                mins, secs = divmod(rem, 60)
                runner_line = f"⚡ <b>Runner:</b> <code>LIVE · Next Q in {mins}m {secs:02d}s</code>\n"
            else:
                det = html.escape(str(ph.get("detail") or p_name))
                runner_line = f"⚡ <b>Runner:</b> <code>LIVE · {det}</code>\n"
        else:
            runner_line = "⚠️ <b>Runner:</b> <code>STOPPED / STALLED — Tap ⚡ Post Next Now to auto-restart!</code>\n"

    rep_badge = f"🚩 Reports ({open_reports})" if open_reports > 0 else "🚩 Reports (0)"
    panel_txt = (
        "🌞 <b>ALL-DAY QUIZ PRO CONTROL CENTER</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{topic_text}\n"
        f"⏱️ <b>Interval:</b> <code>{iv_lbl}</code>  |  <b>Closes:</b> <code>3:30 AM IST</code>\n"
        f"{status}\n"
        f"{runner_line}"
        f"🚩 <b>Report Button:</b> {'🟢 ON' if rep_on else '🔴 OFF'}  |  <b>Loud DM Pin:</b> {'🔔 ON' if pin_on else '🔕 OFF'}\n"
        f"📊 <b>Scoring:</b> <code>+4 Correct · −1 Wrong · 0 Unanswered</code>\n\n"
        "<blockquote>🖼️ <b>Smart Auto-Card + Answer-Locked Report Active:</b> Members must answer the poll before unlocking Detailed Solution or tapping 🚩 Report.</blockquote>"
    )

    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton("🏘️ Select Group", callback_data="adpro:groups"),
            InlineKeyboardButton(f"⏱️ Interval: {iv_lbl}", callback_data="adpro:timer"),
        ],
        [
            InlineKeyboardButton("📍 Set Topic ID", callback_data="adpro:topic"),
            InlineKeyboardButton("⚙️ Chapters & Qty", callback_data="all_day_configure"),
        ],
        [
            InlineKeyboardButton("▶️ Start", callback_data="all_day_start"),
            InlineKeyboardButton("⏸ Pause", callback_data="all_day_pause"),
            InlineKeyboardButton("▶️ Resume", callback_data="all_day_resume"),
        ],
        [
            InlineKeyboardButton("⚡ Post Next Now" if is_running else "⚡ Skip Wait", callback_data="adpro:skipwait"),
            InlineKeyboardButton("🏁 Finish Quiz", callback_data="all_day_finish"),
        ],
        [
            InlineKeyboardButton("📊 Live Stats", callback_data="adpro:stats"),
            InlineKeyboardButton(rep_badge, callback_data="adpro:reports:0"),
        ],
        [
            InlineKeyboardButton("⚙️ Report Settings", callback_data="adpro:settings"),
            InlineKeyboardButton("🔄 Refresh", callback_data="all_day_refresh"),
        ],
        [
            InlineKeyboardButton("⬅️ Quiz Menu", callback_data="menu_quiz_generation"),
            InlineKeyboardButton("❌ Close", callback_data="adpro:close"),
        ],
    ]
    return panel_txt, InlineKeyboardMarkup(rows)


async def alldayquiz_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Direct owner DM command /alldayquiz -> opens the upgraded All-Day Quiz Control Center."""
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or user.id not in OWNER_IDS:
        return
    if update.effective_chat and update.effective_chat.type != "private":
        await msg.reply_text("🌞 Please open /alldayquiz in my DM.")
        return

    context.application.bot_data.pop(_TOPIC_INPUT_KEY, None)
    txt, kb = await render_all_day_control_panel(user.id)
    await msg.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)


async def drippractice_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Direct owner DM command /drippractice -> opens Drip Practice Control Panel."""
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or user.id not in OWNER_IDS:
        return
    if update.effective_chat and update.effective_chat.type != "private":
        await msg.reply_text("💧 Please open /drippractice in my DM.")
        return

    from app.handlers.drip_practice import _main_keyboard
    from app.services.drip_engine import (
        get_drip_auto_pin_enabled,
        get_drip_question_text_delete_enabled,
    )

    cleanup = get_drip_question_text_delete_enabled()
    auto_pin = get_drip_auto_pin_enabled()
    await msg.reply_text(
        "💧 <b>DRIP PRACTICE PRO CONTROL PANEL</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"📌 <b>Auto-Pin Questions:</b> {'ON ✅' if auto_pin else 'OFF 🛑'}  ·  "
        f"🧹 <b>Cleanup:</b> {'ON ✅' if cleanup else 'OFF 🛑'}\n"
        "<blockquote>🖼️ <b>Smart Auto-Card Active:</b> Long questions (&gt;300 chars or long options) automatically send as a crisp Studio NEET Card PNG + A/B/C/D Poll. Short questions go directly as native polls!</blockquote>\n\n"
        "Choose a group or configure Drip Practice below:",
        parse_mode=ParseMode.HTML,
        reply_markup=_main_keyboard(cleanup, auto_pin),
    )


async def _render_live_stats(owner_id: int) -> tuple[str, InlineKeyboardMarkup]:
    from app.handlers import all_day_quiz as adq
    from app.services.all_day_report_pro import ensure_report_schema

    async with SessionLocal() as s:
        await adq.ensure_schema(s)
        await ensure_report_schema(s)
        cfg_r = await s.execute(
            text("SELECT id, status, next_index, question_ids_json, chat_id, thread_id FROM all_day_quiz_configs WHERE owner_id=:o ORDER BY id DESC LIMIT 1"),
            {"o": int(owner_id)},
        )
        cfg = cfg_r.mappings().first()
        if not cfg:
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Panel", callback_data="all_day_refresh")]])
            return "📊 <b>LIVE ALL-DAY QUIZ STATS</b>\n\n<i>No All-Day Quiz session found yet.</i>", kb

        cid = int(cfg["id"])
        ids = json.loads(cfg["question_ids_json"] or "[]")
        posted = min(int(cfg["next_index"] or 0), len(ids))

        agg_r = await s.execute(
            text(
                """
                SELECT COUNT(DISTINCT a.user_id), COUNT(*), COALESCE(SUM(a.is_correct), 0)
                FROM all_day_quiz_answers a
                JOIN all_day_quiz_poll_tracking p ON p.poll_id = a.poll_id
                WHERE p.config_id = :c
                """
            ),
            {"c": cid},
        )
        agg = agg_r.first() or (0, 0, 0)
        uniq_users, total_ans, total_corr = int(agg[0] or 0), int(agg[1] or 0), int(agg[2] or 0)
        acc = (total_corr * 100.0 / total_ans) if total_ans else 0.0

        top_r = await s.execute(
            text(
                """
                SELECT a.user_id, SUM(a.points) AS pts, SUM(a.is_correct) AS corr, COUNT(*) AS att
                FROM all_day_quiz_answers a
                JOIN all_day_quiz_poll_tracking p ON p.poll_id = a.poll_id
                WHERE p.config_id = :c
                GROUP BY a.user_id
                ORDER BY pts DESC, corr DESC
                LIMIT 5
                """
            ),
            {"c": cid},
        )
        top_rows = top_r.fetchall()

        rep_r = await s.execute(
            text("SELECT COUNT(*) FROM all_day_quiz_reports WHERE config_id=:c AND status='open'"),
            {"c": cid},
        )
        open_rep = int(rep_r.scalar() or 0)

    medals = ("🥇", "🥈", "🥉", "4️⃣", "5️⃣")
    lb_lines = []
    for idx, tr in enumerate(top_rows):
        uid, pts, corr, att = int(tr[0]), int(tr[1] or 0), int(tr[2] or 0), int(tr[3] or 0)
        lb_lines.append(f"{medals[idx]} <a href=\"tg://user?id={uid}\">User {uid}</a> — <b>{pts} pts</b> ({corr}/{att})")

    lb_block = "\n".join(lb_lines) if lb_lines else "<i>No answers submitted yet.</i>"
    txt = (
        "📊 <b>ALL-DAY QUIZ — LIVE TELEMETRY</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Session ID:</b> <code>#{cid}</code>  |  <b>Status:</b> <b>{html.escape(str(cfg['status']).upper())}</b>\n"
        f"• <b>Progress:</b> <code>{posted}/{len(ids)}</code> questions posted\n"
        f"• <b>Participants:</b> <code>{uniq_users}</code>  |  <b>Answers:</b> <code>{total_ans}</code>\n"
        f"• <b>Group Accuracy:</b> <code>{acc:.1f}%</code> ({total_corr}/{total_ans})\n"
        f"• <b>Open Reports (This Quiz):</b> <code>{open_rep}</code>\n\n"
        f"<b>🏆 Top 5 Live Scorers:</b>\n<blockquote>{lb_block}</blockquote>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔄 Refresh Stats", callback_data="adpro:stats"),
            InlineKeyboardButton(f"🚩 Reports ({open_rep})", callback_data="adpro:reports:0"),
        ],
        [InlineKeyboardButton("⬅️ Back to Panel", callback_data="all_day_refresh")],
    ])
    return txt, kb


async def _render_reports_inbox(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    from app.services.all_day_report_pro import ensure_report_schema

    per_page = 6
    async with SessionLocal() as s:
        await ensure_report_schema(s)
        cnt_r = await s.execute(text("SELECT COUNT(*) FROM all_day_quiz_reports"))
        total = int(cnt_r.scalar() or 0)
        open_r = await s.execute(text("SELECT COUNT(*) FROM all_day_quiz_reports WHERE status='open'"))
        open_cnt = int(open_r.scalar() or 0)

        total_pages = max(1, math.ceil(total / per_page))
        page = max(0, min(int(page), total_pages - 1))
        rows_r = await s.execute(
            text(
                """
                SELECT id, question_id, reporter_name, reporter_id, subject, status, created_at
                FROM all_day_quiz_reports
                ORDER BY CASE WHEN status='open' THEN 0 ELSE 1 END, id DESC
                LIMIT :lim OFFSET :off
                """
            ),
            {"lim": per_page, "off": page * per_page},
        )
        rows = rows_r.mappings().all()

    lines = [
        "🚩 <b>ALL-DAY QUIZ — REPORTED QUESTIONS INBOX</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Open Reports:</b> <code>{open_cnt}</code>  |  <b>Total Logged:</b> <code>{total}</code>",
        f"• <b>Page:</b> <code>{page + 1}/{total_pages}</code>",
        "",
    ]
    kb_rows: list[list[InlineKeyboardButton]] = []
    if not rows:
        lines.append("<i>🎉 No reported questions yet! Everything looks clean.</i>")
    else:
        lines.append("<i>Tap any report below to inspect Question ID, Member Mention &amp; 1-Tap Fix/Delete:</i>")
        for r in rows:
            rid = int(r["id"])
            qid = int(r["question_id"])
            st = str(r["status"] or "open").lower()
            ico = "🔴" if st == "open" else ("✅" if st in ("fixed", "dismissed") else "🗑️")
            rname = str(r["reporter_name"] or r["reporter_id"])[:16]
            sub = str(r["subject"] or "Q")[:10]
            kb_rows.append([
                InlineKeyboardButton(
                    f"{ico} Q#{qid} · {sub} · by {rname}",
                    callback_data=f"adpro:repview:{rid}",
                )
            ])

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀ Prev", callback_data=f"adpro:reports:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ▶", callback_data=f"adpro:reports:{page + 1}"))
    if nav:
        kb_rows.append(nav)

    kb_rows.append([
        InlineKeyboardButton("🔄 Refresh", callback_data=f"adpro:reports:{page}"),
        InlineKeyboardButton("⬅️ Back to Panel", callback_data="all_day_refresh"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


async def _render_report_settings(owner_id: int) -> tuple[str, InlineKeyboardMarkup]:
    rep_on = get_report_button_enabled(owner_id)
    pin_on = get_loud_pin_enabled(owner_id)
    txt = (
        "⚙️ <b>ALL-DAY QUIZ — REPORT &amp; SAFETY SETTINGS</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"• 🚩 <b>Report Button on Polls:</b> {'🟢 ENABLED' if rep_on else '🔴 DISABLED'}\n"
        f"• 🔔 <b>Loud DM Pin on Report:</b> {'🟢 ENABLED (Loud Alert + Pin)' if pin_on else '🔴 DISABLED (DM Only)'}\n"
        "• 🔒 <b>Answer-First Lock:</b> 🟢 ALWAYS ENFORCED (members cannot report before answering)\n"
        "• 🛡️ <b>Duplicate Spam Guard:</b> 🟢 ALWAYS ENFORCED (1 report per member per poll)"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"🚩 Report Btn: {'ON' if rep_on else 'OFF'}", callback_data="adpro:togrep"),
            InlineKeyboardButton(f"🔔 Loud Pin: {'ON' if pin_on else 'OFF'}", callback_data="adpro:togpin"),
        ],
        [InlineKeyboardButton("🧹 Clear Saved Chapter Selection", callback_data="adpro:clearpending")],
        [InlineKeyboardButton("⬅️ Back to Panel", callback_data="all_day_refresh")],
    ])
    return txt, kb


async def on_adpro_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or user.id not in OWNER_IDS:
        if q:
            await q.answer("⛔ Owner only.", show_alert=True)
        return

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""

    if act == "close":
        context.application.bot_data.pop(_TOPIC_INPUT_KEY, None)
        await q.answer("Closed")
        with contextlib.suppress(Exception):
            await q.message.delete()
        return

    if act == "groups":
        context.application.bot_data.pop(_TOPIC_INPUT_KEY, None)
        await q.answer()
        groups = await _approved_groups()
        rows = [
            [InlineKeyboardButton(f"🏘️ {title[:34]}", callback_data=f"adpro:setgrp:{gid}")]
            for gid, title in groups[:20]
        ]
        rows.append([InlineKeyboardButton("⬅️ Back to Panel", callback_data="all_day_refresh")])
        txt = (
            "🏘️ <b>SELECT TARGET GROUP FOR ALL-DAY QUIZ</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "<i>Tap any approved ELISHA group below. After choosing a group, you can also set a specific Forum Topic ID via <b>📍 Set Topic ID</b>!</i>"
        )
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(rows))
        return

    if act == "setgrp":
        try:
            gid = int(parts[2])
        except (IndexError, ValueError):
            await q.answer("Invalid group.", show_alert=True)
            return
        from app.handlers import all_day_quiz as adq
        async with SessionLocal() as s:
            await adq.ensure_schema(s)
            await s.execute(
                text(
                    "INSERT INTO all_day_quiz_topics(owner_id, chat_id, thread_id, registered_at) "
                    "VALUES(:o, :c, 0, datetime('now')) "
                    "ON CONFLICT(owner_id) DO UPDATE SET chat_id=:c, thread_id=0, registered_at=datetime('now')"
                ),
                {"o": user.id, "c": gid},
            )
            await s.commit()
        await q.answer("✅ Target group saved!")
        await adq.all_day_quiz_menu(update, context)
        return

    if act == "topic":
        context.application.bot_data[_TOPIC_INPUT_KEY] = {"owner_id": user.id, "ts": time.time()}
        await q.answer()
        txt = (
            "📍 <b>SET FORUM TOPIC ID FROM DM</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "Send any of these right now in this DM:\n"
            "• <b>Topic Link:</b> <code>https://t.me/c/1234567890/260</code>\n"
            "• <b>Topic ID only:</b> <code>260</code> (uses your currently selected group)\n"
            "• <b>General / Whole Group:</b> <code>0</code>\n\n"
            "<i>Or tap Back below to cancel.</i>"
        )
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Panel", callback_data="all_day_refresh")]])
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        return

    if act == "timer":
        await q.answer()
        cur = get_all_day_interval_seconds(user.id)
        rows = []
        row = []
        for lbl, sec in INTERVAL_PRESETS:
            mark = "✅ " if cur == sec else ""
            row.append(InlineKeyboardButton(f"{mark}{lbl}", callback_data=f"adpro:settmr:{sec}"))
            if len(row) == 3:
                rows.append(row)
                row = []
        if row:
            rows.append(row)
        rows.append([InlineKeyboardButton("⬅️ Back to Panel", callback_data="all_day_refresh")])
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(
                "⏱️ <b>ALL-DAY QUIZ QUESTION INTERVAL</b>\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"Current gap between questions: <b>{fmt_interval_label(cur)}</b>\n\n"
                "<i>Choose how often each question should post:</i>",
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup(rows),
            )
        return

    if act == "settmr":
        try:
            sec = int(parts[2])
        except (IndexError, ValueError):
            await q.answer("Invalid interval.", show_alert=True)
            return
        set_all_day_interval_seconds(user.id, sec)
        await q.answer(f"✅ Interval set to {fmt_interval_label(sec)}!")
        from app.handlers import all_day_quiz as adq
        await adq.all_day_quiz_menu(update, context)
        return

    if act == "skipwait":
        from app.handlers import all_day_quiz as adq
        from app.services.all_day_report_pro import get_runner_phase, set_runner_phase, trigger_skip_wait
        async with SessionLocal() as s:
            await adq.ensure_schema(s)
            cfg_r = await s.execute(
                text("SELECT id, status, send_state FROM all_day_quiz_configs WHERE owner_id=:o AND status='running' ORDER BY id DESC LIMIT 1"),
                {"o": user.id},
            )
            cfg = cfg_r.first()
        if not cfg:
            await q.answer("⚠️ No running All-Day Quiz right now.", show_alert=True)
            return

        cid = int(cfg[0])
        send_st = str(cfg[2] or "ready")
        task_obj = adq._RUNNING_TASKS.get(cid)
        is_alive = (cid in adq._RUNNING_CONFIGS) and (task_obj is not None) and (not task_obj.done())
        ph = get_runner_phase(cid)
        age_sec = (time.monotonic() - float(ph.get("updated_at") or 0.0)) if ph else 999.0
        stalled_in_check = is_alive and str(ph.get("phase") or "") != "waiting" and age_sec > 45.0

        if not is_alive or stalled_in_check:
            # Self-heal dead or hung runner immediately!
            if task_obj is not None and not task_obj.done():
                task_obj.cancel()
            adq._RUNNING_CONFIGS.discard(cid)
            adq._RUNNING_TASKS.pop(cid, None)
            if send_st != "ready":
                async with SessionLocal() as s:
                    await s.execute(
                        text("UPDATE all_day_quiz_configs SET send_state='ready', pending_question_id=NULL WHERE id=:i AND status='running'"),
                        {"i": cid},
                    )
                    await s.commit()
            set_runner_phase(cid, "starting", detail="Restarting & posting next Q...")
            trigger_skip_wait(cid)
            context.application.create_task(adq._run_config_guarded(context.bot, cid), name=f"all-day-quiz-rescue-{cid}")
            adq._start_deadline_watcher(context.application, cid)
            await q.answer("⚡ Runner revived & posting next question NOW!", show_alert=True)
        else:
            trigger_skip_wait(cid)
            await q.answer("⚡ Skipping wait — posting next question NOW!", show_alert=True)

        # Refresh panel live so Owner immediately sees the updated Runner phase!
        with contextlib.suppress(Exception):
            txt, kb = await render_all_day_control_panel(user.id)
            await q.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        return

    if act == "stats":
        await q.answer()
        txt, kb = await _render_live_stats(user.id)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb, disable_web_page_preview=True)
        return

    if act == "reports":
        pg = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        await q.answer()
        txt, kb = await _render_reports_inbox(page=pg)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb, disable_web_page_preview=True)
        return

    if act == "repview" and len(parts) >= 3:
        from app.services.all_day_report_pro import _fmt_report_dm_card, _load_report_with_options
        try:
            rid = int(parts[2])
        except ValueError:
            await q.answer("Invalid report ID.", show_alert=True)
            return
        rep, opts, g_title = await _load_report_with_options(rid)
        if not rep:
            await q.answer("Report not found.", show_alert=True)
            return
        await q.answer()
        txt, kb = _fmt_report_dm_card(rep, options=opts, group_title=g_title)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb, disable_web_page_preview=True)
        return

    if act == "settings":
        await q.answer()
        txt, kb = await _render_report_settings(user.id)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        return

    if act == "togrep":
        nxt = toggle_report_button_enabled()
        await q.answer(f"🚩 Report Button: {'ON' if nxt else 'OFF'}")
        txt, kb = await _render_report_settings(user.id)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        return

    if act == "togpin":
        nxt = toggle_loud_pin_enabled()
        await q.answer(f"🔔 Loud DM Pin: {'ON' if nxt else 'OFF'}")
        txt, kb = await _render_report_settings(user.id)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        return

    if act == "clearpending":
        from app.handlers import all_day_quiz as adq
        async with SessionLocal() as s:
            await adq.ensure_schema(s)
            await s.execute(text("DELETE FROM all_day_quiz_pending WHERE owner_id=:o"), {"o": user.id})
            await s.commit()
        await q.answer("🧹 Saved chapter selection cleared!", show_alert=True)
        await adq.all_day_quiz_menu(update, context)
        return

    await q.answer()


async def on_adpro_topic_dm_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Capture Owner DM Forum Topic link or numeric ID ONLY when `📍 Set Topic ID` prompt is active."""
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat or chat.type != "private" or user.id not in OWNER_IDS:
        return

    st = context.application.bot_data.get(_TOPIC_INPUT_KEY)
    if not isinstance(st, dict) or int(st.get("owner_id", 0)) != int(user.id):
        return
    if (time.time() - float(st.get("ts", 0))) > 300.0:
        context.application.bot_data.pop(_TOPIC_INPUT_KEY, None)
        return

    raw = str(msg.text or "").strip()
    if not raw:
        return

    gid_parsed = None
    tid_parsed = None
    m_link = re.search(r"(?:t\.me|telegram\.me)/c/(\d+)/(\d+)", raw, re.I)
    if m_link:
        gid_parsed = int(f"-100{m_link.group(1)}")
        tid_parsed = int(m_link.group(2))
    elif re.fullmatch(r"#?\d{1,10}", raw):
        tid_parsed = int(raw.lstrip("#"))
    else:
        await msg.reply_text(
            "⚠️ Send a valid Topic Link (<code>https://t.me/c/.../260</code>), numeric Topic ID (<code>260</code>), or <code>0</code> for General.",
            parse_mode=ParseMode.HTML,
        )
        raise ApplicationHandlerStop

    from app.handlers import all_day_quiz as adq
    async with SessionLocal() as s:
        await adq.ensure_schema(s)
        if gid_parsed is None:
            r = await s.execute(text("SELECT chat_id FROM all_day_quiz_topics WHERE owner_id=:o"), {"o": user.id})
            row = r.first()
            if not row:
                context.application.bot_data.pop(_TOPIC_INPUT_KEY, None)
                await msg.reply_text("⚠️ Please select a Target Group first via /alldayquiz -> Select Group.")
                raise ApplicationHandlerStop
            gid_parsed = int(row[0])

        await s.execute(
            text(
                "INSERT INTO all_day_quiz_topics(owner_id, chat_id, thread_id, registered_at) "
                "VALUES(:o, :c, :t, datetime('now')) "
                "ON CONFLICT(owner_id) DO UPDATE SET chat_id=:c, thread_id=:t, registered_at=datetime('now')"
            ),
            {"o": user.id, "c": int(gid_parsed), "t": int(tid_parsed)},
        )
        await s.commit()

    context.application.bot_data.pop(_TOPIC_INPUT_KEY, None)
    txt, kb = await render_all_day_control_panel(user.id)
    await msg.reply_text(
        f"✅ <b>Saved Target!</b> Group <code>{gid_parsed}</code> · Topic <code>{tid_parsed}</code>\n\n" + txt,
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )
    raise ApplicationHandlerStop


def _pick_free_group(app, preferred: int, step: int = 1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g += step
    return g


def install(app) -> None:
    from app.services.all_day_report_pro import handle_allday_report_callback

    grp = _pick_free_group(app, preferred=38, step=1)
    grp_in = _pick_free_group(app, preferred=-23, step=-1)
    app.add_handler(CommandHandler("alldayquiz", alldayquiz_command), group=grp)
    app.add_handler(CommandHandler("drippractice", drippractice_command), group=grp)
    app.add_handler(CallbackQueryHandler(on_adpro_callback, pattern=r"^adpro:"), group=grp)
    app.add_handler(CallbackQueryHandler(handle_allday_report_callback, pattern=r"^adrep:"), group=grp)
    app.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, on_adpro_topic_dm_input),
        group=grp_in,
    )
    print(f"✅ ELISHA All-Day Quiz Pro v79 registered (Red Report + Loud DM Pin + Reports Inbox + Back Buttons, grp={grp}/{grp_in})", flush=True)
