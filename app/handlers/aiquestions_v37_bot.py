# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v37.1 — Rebuilt /aiquestions Studio (Mixed/Single Subject, Chapters Picker, Custom Target & Custom Qs + 10-Type Auto-Gen Worker)."""
from __future__ import annotations

import asyncio
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import random
import re
import sqlite3
import time
from typing import Any
from zoneinfo import ZoneInfo

from app.services import ai_10type_generator_v37 as gen37

logger = logging.getLogger("elisha.aiq_v37_bot")
IST = ZoneInfo("Asia/Kolkata")
_HOOKED = False
_AUTO_TASK_STARTED = False

# Owner pending custom numeric input state: uid -> {"mode": "target"|"gencount", "expires": float}
_PENDING_CUSTOM_INPUT: dict[int, dict[str, Any]] = {}


def _esc(s: Any) -> str:
    return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _load_owner_ids() -> set[int]:
    ids: set[int] = set()
    env_p = Path(__file__).resolve().parents[2] / ".env"
    merged: dict[str, str] = {}
    if env_p.is_file():
        try:
            for raw in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                merged[k.strip()] = v.strip().strip('"').strip("'")
        except Exception:
            pass
    for k in ("OWNER_ID", "ADMIN_ID", "OWNER_IDS", "ADMIN_IDS"):
        val = os.environ.get(k) or merged.get(k) or ""
        for p in re.split(r"[\s,;]+", str(val)):
            if p.strip().isdigit():
                ids.add(int(p.strip()))
    return ids


def _is_owner(uid: int | None) -> bool:
    if not uid:
        return False
    try:
        from app.config.owners import is_owner as _cfg_is_owner
        if _cfg_is_owner(int(uid)):
            return True
    except Exception:
        pass
    return int(uid) in _load_owner_ids()


def _db_path() -> Path:
    return Path(gen37.DEFAULT_DB_PATH)


def _ensure_control_schema(con: sqlite3.Connection) -> None:
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS ai_question_control (
            id INTEGER PRIMARY KEY,
            enabled INTEGER DEFAULT 0,
            daily_target INTEGER DEFAULT 100,
            selected_subjects_json TEXT DEFAULT '[]',
            last_run_date TEXT DEFAULT '',
            last_enqueued_count INTEGER DEFAULT 0,
            updated_at TEXT DEFAULT '',
            selected_chapters_json TEXT DEFAULT '{}'
        )
        """
    )
    cols = {str(r[1]) for r in con.execute("PRAGMA table_info(ai_question_control)").fetchall()}
    if "selected_chapters_json" not in cols:
        con.execute("ALTER TABLE ai_question_control ADD COLUMN selected_chapters_json TEXT DEFAULT '{}'")
    if "mix_mode" not in cols:
        con.execute("ALTER TABLE ai_question_control ADD COLUMN mix_mode TEXT DEFAULT 'mixed'")
    if "focus_subject" not in cols:
        con.execute("ALTER TABLE ai_question_control ADD COLUMN focus_subject TEXT DEFAULT 'Physics'")


def _get_control_state() -> dict[str, Any]:
    db_p = _db_path()
    con = sqlite3.connect(str(db_p), timeout=15.0)
    con.row_factory = sqlite3.Row
    try:
        _ensure_control_schema(con)
        enabled = False
        daily_target = 100
        all_subjs = list(gen37.ALL_7_SUBJECTS_CHAPTERS.keys())
        sel_subjs = all_subjs[:]
        sel_chaps: dict[str, list[str]] = {}
        mix_mode = "mixed"
        focus_subj = "Physics"
        today_str = datetime.now(IST).strftime("%Y-%m-%d")
        today_count = 0

        row = con.execute("SELECT * FROM ai_question_control WHERE id=1").fetchone()
        if row:
            enabled = bool(int(row["enabled"] or 0))
            daily_target = int(row["daily_target"] or 100)
            mix_mode = "single" if str(row["mix_mode"] or "mixed").lower() == "single" else "mixed"
            fs = str(row["focus_subject"] or "Physics").strip()
            if fs in gen37.ALL_7_SUBJECTS_CHAPTERS:
                focus_subj = fs
            if str(row["last_run_date"] or "") == today_str:
                today_count = int(row["last_enqueued_count"] or 0)
            try:
                parsed_s = json.loads(row["selected_subjects_json"] or "[]")
                if isinstance(parsed_s, list) and parsed_s:
                    sel_subjs = [s for s in parsed_s if s in gen37.ALL_7_SUBJECTS_CHAPTERS] or all_subjs[:]
            except Exception:
                pass
            try:
                parsed_c = json.loads(row["selected_chapters_json"] or "{}")
                if isinstance(parsed_c, dict):
                    clean_c: dict[str, list[str]] = {}
                    for k, v in parsed_c.items():
                        if k in gen37.ALL_7_SUBJECTS_CHAPTERS and isinstance(v, list):
                            valid_c = [c for c in v if c in gen37.ALL_7_SUBJECTS_CHAPTERS[k]]
                            if valid_c:
                                clean_c[k] = valid_c
                    sel_chaps = clean_c
            except Exception:
                pass

        total_qb = 0
        by_subj: dict[str, int] = {}
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='question_bank'").fetchone():
            total_qb = int(con.execute("SELECT COUNT(*) FROM question_bank").fetchone()[0] or 0)
            for r in con.execute("SELECT subject, COUNT(*) FROM question_bank GROUP BY subject").fetchall():
                by_subj[str(r[0] or "Other")] = int(r[1] or 0)

        return {
            "enabled": enabled,
            "daily_target": daily_target,
            "today_count": today_count,
            "mix_mode": mix_mode,
            "focus_subject": focus_subj,
            "selected_subjects": sel_subjs,
            "selected_chapters": sel_chaps,
            "total_qb": total_qb,
            "by_subj": by_subj,
        }
    finally:
        con.close()



def _notify_cloud_sync_after_qgen(saved_count: int, tag: str = "aiq") -> None:
    """Zero-RAM trigger so Render supervisor pushes quiz_bot.db within ~8s + runs GC."""
    import gc
    try:
        if int(saved_count or 0) > 0:
            import sync_state
            sync_state.request_instant_sync(f"{tag}:+{int(saved_count)}")
    except Exception:
        pass
    finally:
        gc.collect()


def _save_control_state(
    *,
    enabled: bool | None = None,
    daily_target: int | None = None,
    mix_mode: str | None = None,
    focus_subject: str | None = None,
    selected_subjects: list[str] | None = None,
    selected_chapters: dict[str, list[str]] | None = None,
    add_today_count: int = 0,
) -> None:
    db_p = _db_path()
    con = sqlite3.connect(str(db_p), timeout=15.0)
    try:
        _ensure_control_schema(con)
        cur_st = _get_control_state()
        en = cur_st["enabled"] if enabled is None else bool(enabled)
        dt = cur_st["daily_target"] if daily_target is None else max(5, min(10000, int(daily_target)))
        mm = cur_st["mix_mode"] if mix_mode is None else ("single" if mix_mode == "single" else "mixed")
        fs = cur_st["focus_subject"] if focus_subject is None else (focus_subject if focus_subject in gen37.ALL_7_SUBJECTS_CHAPTERS else cur_st["focus_subject"])
        ss = cur_st["selected_subjects"] if selected_subjects is None else list(selected_subjects)
        sc = cur_st["selected_chapters"] if selected_chapters is None else dict(selected_chapters)
        today_str = datetime.now(IST).strftime("%Y-%m-%d")
        t_cnt = cur_st["today_count"] + max(0, int(add_today_count or 0))

        con.execute(
            """
            INSERT INTO ai_question_control (
                id, enabled, daily_target, selected_subjects_json,
                last_run_date, last_enqueued_count, updated_at,
                selected_chapters_json, mix_mode, focus_subject
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                enabled=excluded.enabled,
                daily_target=excluded.daily_target,
                selected_subjects_json=excluded.selected_subjects_json,
                last_run_date=excluded.last_run_date,
                last_enqueued_count=excluded.last_enqueued_count,
                updated_at=excluded.updated_at,
                selected_chapters_json=excluded.selected_chapters_json,
                mix_mode=excluded.mix_mode,
                focus_subject=excluded.focus_subject
            """,
            (
                1 if en else 0,
                dt,
                json.dumps(ss, ensure_ascii=False),
                today_str,
                t_cnt,
                datetime.now(IST).isoformat(timespec="seconds"),
                json.dumps(sc, ensure_ascii=False),
                mm,
                fs,
            ),
        )
        con.commit()
    finally:
        con.close()


def _pick_generation_target(st: dict[str, Any]) -> tuple[str, str]:
    """Pick (subject, chapter) honoring Mixed vs Single Subject mode AND selected_chapters!"""
    if st["mix_mode"] == "single" and st["focus_subject"] in gen37.ALL_7_SUBJECTS_CHAPTERS:
        subj = st["focus_subject"]
    else:
        pool = st["selected_subjects"] or list(gen37.ALL_7_SUBJECTS_CHAPTERS.keys())
        subj = random.choice(pool)
    custom_chs = (st["selected_chapters"] or {}).get(subj) or []
    chap_pool = custom_chs if custom_chs else gen37.ALL_7_SUBJECTS_CHAPTERS.get(subj, ["General"])
    return subj, random.choice(chap_pool)


def _render_dashboard_html_and_kb() -> tuple[str, Any]:
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup  # type: ignore

    st = _get_control_state()
    en_badge = "🟢 AUTO-GEN ON" if st["enabled"] else "⏸️ AUTO-GEN PAUSED"
    mode_lbl = (
        f"📘 Single Subject ({st['focus_subject']})"
        if st["mix_mode"] == "single"
        else f"🔀 Mixed ({len(st['selected_subjects'])}/7 Subjects)"
    )

    total_custom_chs = sum(len(v) for v in (st["selected_chapters"] or {}).values())
    chap_summary = (
        f"{total_custom_chs} specific chapter(s) selected"
        if total_custom_chs > 0
        else "All chapters across active subjects"
    )

    subj_lines = []
    for s in gen37.ALL_7_SUBJECTS_CHAPTERS:
        mark = "✅" if s in st["selected_subjects"] else "⬜"
        cnt = st["by_subj"].get(s, 0)
        ch_sel = (st["selected_chapters"] or {}).get(s)
        ch_tag = f" <i>[{len(ch_sel)}/{len(gen37.ALL_7_SUBJECTS_CHAPTERS[s])} ch]</i>" if ch_sel else ""
        focus_tag = " 🎯" if (st["mix_mode"] == "single" and st["focus_subject"] == s) else ""
        subj_lines.append(f"{mark} <b>{_esc(s)}:</b> {cnt:,} Qs{ch_tag}{focus_tag}")

    gen_btn_lbl = (
        f"⚡ Gen 5 ({st['focus_subject'][:12]})"
        if st["mix_mode"] == "single"
        else "⚡ Generate 5 (Mixed)"
    )

    html = (
        f"🧬 <b>ELISHA 10-TYPE × L1–L4 AI QUESTION ENGINE (v37.1)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"⚙️ <b>Status:</b> {en_badge}  |  🎯 <b>Target:</b> {st['today_count']}/{st['daily_target']} Qs\n"
        f"🔀 <b>Mode:</b> {_esc(mode_lbl)}\n"
        f"📑 <b>Chapters:</b> {_esc(chap_summary)}\n"
        f"🏦 <b>Live Verified Bank:</b> <code>{st['total_qb']:,}</code> Qs\n"
        f"🌐 <b>Check:</b> NCERT + Internet · 3-Way Consensus\n"
        f"📝 <b>Solution:</b> Given → Find → Concept → Step 1..N → Answer\n\n"
        f"<blockquote><b>10 Locked Types &amp; Levels:</b>\n"
        f"• <b>L1 (20%):</b> T1 Direct NCERT\n"
        f"• <b>L2 (40%):</b> T2 Statement I/II · T4 Match 4×4 · T6 Trap · T7 Numerical\n"
        f"• <b>L3 (25%):</b> T3 Assertion-Reason · T9 Order/Sequence\n"
        f"• <b>L4 (15%):</b> T5 Count-Based · T8 Multi-Concept · T10 Case/Chain</blockquote>\n\n"
        f"📚 <b>Subjects &amp; Chapters:</b>\n"
        + "\n".join(subj_lines)
    )

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(gen_btn_lbl, callback_data="v37aq:gen:AUTO:0:AUTO:5"),
            InlineKeyboardButton("✏️ Custom Qs", callback_data="v37aq:ask_q:0:0:0:0"),
        ],
        [
            InlineKeyboardButton(
                "🔀 Mode: Mixed" if st["mix_mode"] == "mixed" else f"📘 Subject: {st['focus_subject'][:11]}",
                callback_data="v37aq:mode_menu:0:0:0:0",
            ),
            InlineKeyboardButton("🎯 Pick Type (1–10)", callback_data="v37aq:types:0:0:0:0"),
        ],
        [
            InlineKeyboardButton(f"📚 Subjects ({len(st['selected_subjects'])}/7)", callback_data="v37aq:subjs:0:0:0:0"),
            InlineKeyboardButton(
                f"📑 Chapters ({total_custom_chs or 'All'})",
                callback_data="v37aq:chap_subjs:0:0:0:0",
            ),
        ],
        [
            InlineKeyboardButton("▶️ Start Auto-Gen" if not st["enabled"] else "⏸️ Pause Auto-Gen", callback_data=f"v37aq:toggle:{0 if st['enabled'] else 1}:0:0:0"),
            InlineKeyboardButton(f"🎯 Target ({st['daily_target']})", callback_data="v37aq:target_menu:0:0:0:0"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh Status", callback_data="v37aq:home:0:0:0:0"),
        ],
    ])
    return html, kb


async def cmd_aiquestions_v37(update: Any, context: Any) -> None:
    msg = getattr(update, "effective_message", None)
    user = getattr(update, "effective_user", None)
    if not msg or not user:
        return
    if not _is_owner(user.id):
        await msg.reply_text("👑 /aiquestions Control Studio is Owner-only.")
        return

    args = list(getattr(context, "args", None) or [])
    if args:
        sub = args[0].lower()
        if sub in ("target", "settarget") and len(args) > 1 and args[1].isdigit():
            val = max(5, min(10000, int(args[1])))
            await asyncio.to_thread(_save_control_state, daily_target=val)
            await msg.reply_text(f"🎯 Daily target updated to <b>{val} Qs</b>!", parse_mode="HTML")
            return
        if sub in ("gen", "generate", "run"):
            subj_arg = args[1] if len(args) > 1 else "AUTO"
            cnt_arg = int(args[2]) if len(args) > 2 and args[2].isdigit() else 5
            st = await asyncio.to_thread(_get_control_state)
            if subj_arg.upper() in ("AUTO", "MIX", "MIXED"):
                subjs = st["selected_subjects"]
            else:
                match_s = next((s for s in gen37.ALL_7_SUBJECTS_CHAPTERS if s.lower().startswith(subj_arg.lower())), None)
                subjs = [match_s] if match_s else st["selected_subjects"]
            wait_m = await msg.reply_text(f"⚡ Generating & 3-Way Verifying {cnt_arg} questions (10-Type × L1–L4 + NCERT/Web)...")
            res = await asyncio.to_thread(
                gen37.run_scheduled_10type_wave,
                total_target=min(25, max(1, cnt_arg)),
                subjects=subjs,
                chapters_by_subject=st["selected_chapters"],
            )
            await asyncio.to_thread(_save_control_state, add_today_count=int(res.get("saved") or 0))
            _notify_cloud_sync_after_qgen(int(res.get("saved") or 0), "aiq_cmd")
            await wait_m.edit_text(
                f"✅ <b>10-Type Generation Complete!</b>\n"
                f"• Generated: <b>{res['generated']}</b> | 3-Way Verified &amp; Saved: <b>{res['saved']}</b>\n"
                + "\n".join(f"  • {_esc(x)}" for x in res.get("logs", [])[:8]),
                parse_mode="HTML",
            )
            return

    html, kb = await asyncio.to_thread(_render_dashboard_html_and_kb)
    await msg.reply_text(html, parse_mode="HTML", reply_markup=kb)


async def handle_owner_custom_numeric_reply(update: Any, context: Any) -> None:
    """Captures Owner's custom number reply after tapping '✏️ Custom Target' or '✏️ Custom Qs'."""
    msg = getattr(update, "effective_message", None)
    user = getattr(update, "effective_user", None)
    if not msg or not user or not getattr(msg, "text", None):
        return
    uid = int(user.id)
    pending = _PENDING_CUSTOM_INPUT.get(uid)
    if not pending:
        return
    if time.monotonic() > pending.get("expires", 0):
        _PENDING_CUSTOM_INPUT.pop(uid, None)
        return
    if not _is_owner(uid):
        return

    raw_txt = str(msg.text).strip()
    if raw_txt.lower() in ("cancel", "stop", "exit"):
        _PENDING_CUSTOM_INPUT.pop(uid, None)
        await msg.reply_text("❌ Cancelled custom input.")
        return

    digits = re.sub(r"[^0-9]", "", raw_txt)
    if not digits:
        return

    _PENDING_CUSTOM_INPUT.pop(uid, None)
    val = int(digits)
    mode = pending.get("mode")

    if mode == "target":
        val = max(5, min(10000, val))
        await asyncio.to_thread(_save_control_state, daily_target=val)
        html, kb = await asyncio.to_thread(_render_dashboard_html_and_kb)
        await msg.reply_text(f"✅ Custom Daily Target set to <b>{val} Qs</b>!\n\n{html}", parse_mode="HTML", reply_markup=kb)
    elif mode == "gencount":
        cnt = max(1, min(25, val))
        st = await asyncio.to_thread(_get_control_state)
        subjs = [st["focus_subject"]] if st["mix_mode"] == "single" else st["selected_subjects"]
        wait_m = await msg.reply_text(
            f"⏳ <b>Generating {cnt} Custom Questions...</b>\n"
            f"🔀 Mode: <b>{st['mix_mode'].upper()}</b> · 🌐 NCERT + Web Grounded · 3-Way Verified",
            parse_mode="HTML",
        )
        res = await asyncio.to_thread(
            gen37.run_scheduled_10type_wave,
            total_target=cnt,
            subjects=subjs,
            chapters_by_subject=st["selected_chapters"],
        )
        await asyncio.to_thread(_save_control_state, add_today_count=int(res.get("saved") or 0))
        _notify_cloud_sync_after_qgen(int(res.get("saved") or 0), "aiq_custom")
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup  # type: ignore
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to /aiquestions", callback_data="v37aq:home:0:0:0:0")]])
        await wait_m.edit_text(
            f"✅ <b>Custom Batch Complete ({cnt} Requested)!</b>\n"
            f"• Generated: <b>{res['generated']}</b> | ✅ 3-Way Verified &amp; Saved: <b>{res['saved']}</b>\n"
            + "\n".join(f"  • {_esc(x)}" for x in res.get("logs", [])[:8]),
            parse_mode="HTML",
            reply_markup=kb,
        )

    try:
        from telegram.ext import ApplicationHandlerStop  # type: ignore
        raise ApplicationHandlerStop()
    except ImportError:
        pass


async def handle_v37_aiq_callback(update: Any, context: Any) -> None:
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup  # type: ignore

    cq = getattr(update, "callback_query", None)
    user = getattr(update, "effective_user", None)
    if not cq or not user:
        return
    if not _is_owner(user.id):
        await cq.answer("👑 Owner only!", show_alert=True)
        return

    parts = str(cq.data or "").split(":")
    if len(parts) < 6 or parts[0] != "v37aq":
        await cq.answer()
        return

    action, p1, p2, p3, p4 = parts[1], parts[2], parts[3], parts[4], parts[5]
    msg = cq.message
    all_subjs = list(gen37.ALL_7_SUBJECTS_CHAPTERS.keys())

    if action == "home":
        await cq.answer("🔄 Refreshed")
        html, kb = await asyncio.to_thread(_render_dashboard_html_and_kb)
        await msg.edit_text(html, parse_mode="HTML", reply_markup=kb)
        return

    if action == "toggle":
        new_en = p1 == "1"
        await asyncio.to_thread(_save_control_state, enabled=new_en)
        global _V37_WORKER_LAUNCHED
        if new_en and not _V37_WORKER_LAUNCHED:
            _V37_WORKER_LAUNCHED = True
            asyncio.create_task(_v37_auto_generation_worker())
        await cq.answer("🟢 10-Type Auto-Generation STARTED!" if new_en else "⏸️ Auto-Generation Paused")
        html, kb = await asyncio.to_thread(_render_dashboard_html_and_kb)
        await msg.edit_text(html, parse_mode="HTML", reply_markup=kb)
        return

    # --- MODE MENU: MIXED VS SINGLE SUBJECT ---
    if action == "mode_menu":
        await cq.answer()
        st = await asyncio.to_thread(_get_control_state)
        rows = [
            [InlineKeyboardButton(
                f"{'✅ ' if st['mix_mode'] == 'mixed' else ''}🔀 Mixed Mode (All Active Subjects & Chapters)",
                callback_data="v37aq:setmode:mixed:0:0:0",
            )]
        ]
        for idx, s in enumerate(all_subjs):
            is_f = st["mix_mode"] == "single" and st["focus_subject"] == s
            rows.append([InlineKeyboardButton(
                f"{'✅ ' if is_f else '📘 '}Single Subject: {s}",
                callback_data=f"v37aq:setmode:single:{idx}:0:0",
            )])
        rows.append([InlineKeyboardButton("⬅️ Back to /aiquestions", callback_data="v37aq:home:0:0:0:0")])
        await msg.edit_text(
            "🔀 <b>Choose Generation Mode:</b>\n"
            "• <b>Mixed Mode:</b> Balances across all active subjects &amp; selected chapters.\n"
            "• <b>Single Subject Mode:</b> Focuses 100% on one chosen subject &amp; its selected chapters.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if action == "setmode":
        if p1 == "mixed":
            await asyncio.to_thread(_save_control_state, mix_mode="mixed")
            await cq.answer("🔀 Switched to Mixed Mode")
        else:
            idx = int(p2) if p2.isdigit() else 0
            fs = all_subjs[idx] if 0 <= idx < len(all_subjs) else "Physics"
            st = await asyncio.to_thread(_get_control_state)
            ss = list(st["selected_subjects"])
            if fs not in ss:
                ss.append(fs)
            await asyncio.to_thread(_save_control_state, mix_mode="single", focus_subject=fs, selected_subjects=ss)
            await cq.answer(f"📘 Focused on {fs}")
        html, kb = await asyncio.to_thread(_render_dashboard_html_and_kb)
        await msg.edit_text(html, parse_mode="HTML", reply_markup=kb)
        return

    # --- TARGET MENU + CUSTOM TARGET ---
    if action == "target_menu":
        await cq.answer()
        st = await asyncio.to_thread(_get_control_state)
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("🎯 50 Qs", callback_data="v37aq:settarget:50:0:0:0"),
                InlineKeyboardButton("🎯 100 Qs", callback_data="v37aq:settarget:100:0:0:0"),
                InlineKeyboardButton("🎯 250 Qs", callback_data="v37aq:settarget:250:0:0:0"),
            ],
            [
                InlineKeyboardButton("🎯 500 Qs", callback_data="v37aq:settarget:500:0:0:0"),
                InlineKeyboardButton("🎯 1000 Qs", callback_data="v37aq:settarget:1000:0:0:0"),
                InlineKeyboardButton("🎯 2000 Qs", callback_data="v37aq:settarget:2000:0:0:0"),
            ],
            [
                InlineKeyboardButton("✏️ Enter Custom Target Number", callback_data="v37aq:ask_target:0:0:0:0"),
            ],
            [
                InlineKeyboardButton("⬅️ Back to /aiquestions", callback_data="v37aq:home:0:0:0:0"),
            ],
        ])
        await msg.edit_text(
            f"🎯 <b>Daily Generation Target</b> (Current: <b>{st['daily_target']} Qs</b>)\n"
            "Select a preset or tap <b>✏️ Enter Custom Target Number</b>:",
            parse_mode="HTML",
            reply_markup=kb,
        )
        return

    if action == "settarget":
        val = max(5, min(10000, int(p1 or 100)))
        await asyncio.to_thread(_save_control_state, daily_target=val)
        await cq.answer(f"🎯 Daily target set to {val} Qs")
        html, kb = await asyncio.to_thread(_render_dashboard_html_and_kb)
        await msg.edit_text(html, parse_mode="HTML", reply_markup=kb)
        return

    if action == "ask_target":
        _PENDING_CUSTOM_INPUT[int(user.id)] = {"mode": "target", "expires": time.monotonic() + 120.0}
        await cq.answer("✏️ Type your custom target number in chat!")
        await msg.reply_text(
            "🎯 <b>Enter Custom Daily Target:</b>\n"
            "Type any number between <code>5</code> and <code>10000</code> (e.g. <code>750</code> or <code>1500</code>), or type <code>cancel</code>.",
            parse_mode="HTML",
        )
        return

    if action == "ask_q":
        _PENDING_CUSTOM_INPUT[int(user.id)] = {"mode": "gencount", "expires": time.monotonic() + 120.0}
        await cq.answer("✏️ Type how many questions to generate!")
        await msg.reply_text(
            "⚡ <b>Enter Custom Question Count to Generate Now:</b>\n"
            "Type any number between <code>1</code> and <code>25</code> (e.g. <code>12</code> or <code>20</code>), or type <code>cancel</code>.",
            parse_mode="HTML",
        )
        return

    # --- SUBJECT TOGGLES ---
    if action == "subjs":
        await cq.answer()
        st = await asyncio.to_thread(_get_control_state)
        rows = [
            [
                InlineKeyboardButton("✅ Select All (7)", callback_data="v37aq:subj_all:1:0:0:0"),
                InlineKeyboardButton("📘 Only Active Focus", callback_data="v37aq:subj_all:0:0:0:0"),
            ]
        ]
        for idx, s in enumerate(all_subjs):
            on = s in st["selected_subjects"]
            rows.append([InlineKeyboardButton(f"{'✅' if on else '⬜'} {s}", callback_data=f"v37aq:togsubj:{idx}:0:0:0")])
        rows.append([InlineKeyboardButton("⬅️ Back to /aiquestions", callback_data="v37aq:home:0:0:0:0")])
        await msg.edit_text("📚 <b>Toggle Active Subjects for Generation:</b>", parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))
        return

    if action == "subj_all":
        st = await asyncio.to_thread(_get_control_state)
        new_list = all_subjs[:] if p1 == "1" else [st["focus_subject"]]
        await asyncio.to_thread(_save_control_state, selected_subjects=new_list)
        await cq.answer("Updated subjects")
        st = await asyncio.to_thread(_get_control_state)
        rows = [[InlineKeyboardButton("✅ Select All (7)", callback_data="v37aq:subj_all:1:0:0:0"), InlineKeyboardButton("📘 Only Active Focus", callback_data="v37aq:subj_all:0:0:0:0")]]
        for idx, s in enumerate(all_subjs):
            rows.append([InlineKeyboardButton(f"{'✅' if s in st['selected_subjects'] else '⬜'} {s}", callback_data=f"v37aq:togsubj:{idx}:0:0:0")])
        rows.append([InlineKeyboardButton("⬅️ Back to /aiquestions", callback_data="v37aq:home:0:0:0:0")])
        await msg.edit_text("📚 <b>Toggle Active Subjects for Generation:</b>", parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))
        return

    if action == "togsubj":
        idx = int(p1) if p1.isdigit() else 0
        if 0 <= idx < len(all_subjs):
            target_s = all_subjs[idx]
            st = await asyncio.to_thread(_get_control_state)
            cur_list = list(st["selected_subjects"])
            if target_s in cur_list and len(cur_list) > 1:
                cur_list.remove(target_s)
            elif target_s not in cur_list:
                cur_list.append(target_s)
            await asyncio.to_thread(_save_control_state, selected_subjects=cur_list)
        await cq.answer("Updated subject")
        st = await asyncio.to_thread(_get_control_state)
        rows = [[InlineKeyboardButton("✅ Select All (7)", callback_data="v37aq:subj_all:1:0:0:0"), InlineKeyboardButton("📘 Only Active Focus", callback_data="v37aq:subj_all:0:0:0:0")]]
        for i, s in enumerate(all_subjs):
            rows.append([InlineKeyboardButton(f"{'✅' if s in st['selected_subjects'] else '⬜'} {s}", callback_data=f"v37aq:togsubj:{i}:0:0:0")])
        rows.append([InlineKeyboardButton("⬅️ Back to /aiquestions", callback_data="v37aq:home:0:0:0:0")])
        await msg.edit_text("📚 <b>Toggle Active Subjects for Generation:</b>", parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))
        return

    # --- CHAPTERS PICKER (SUBJECT -> PAGINATED CHAPTERS WITH LIVE Q COUNTS!) ---
    if action == "chap_subjs":
        await cq.answer()
        st = await asyncio.to_thread(_get_control_state)
        rows = []
        for idx, s in enumerate(all_subjs):
            tot_c = len(gen37.ALL_7_SUBJECTS_CHAPTERS[s])
            sel_c = (st["selected_chapters"] or {}).get(s)
            badge = f"{len(sel_c)}/{tot_c} selected" if sel_c else f"All {tot_c} ch"
            rows.append([InlineKeyboardButton(f"📑 {s} ({badge})", callback_data=f"v37aq:chlist:{idx}:0:0:0")])
        rows.append([InlineKeyboardButton("⬅️ Back to /aiquestions", callback_data="v37aq:home:0:0:0:0")])
        await msg.edit_text(
            "📑 <b>Select a Subject to Configure Chapters:</b>\n"
            "<i>(By default all chapters are active; pick specific chapters to focus generation!)</i>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if action in ("chlist", "chtog", "chall"):
        s_idx = int(p1) if p1.isdigit() else 0
        s_idx = max(0, min(len(all_subjs) - 1, s_idx))
        subj = all_subjs[s_idx]
        all_ch = gen37.ALL_7_SUBJECTS_CHAPTERS[subj]
        st = await asyncio.to_thread(_get_control_state)
        sc_map = dict(st["selected_chapters"] or {})

        if action == "chtog":
            c_idx = int(p2) if p2.isdigit() else 0
            page = int(p3) if p3.isdigit() else 0
            if 0 <= c_idx < len(all_ch):
                ch_name = all_ch[c_idx]
                cur_set = set(sc_map.get(subj) or all_ch)
                if ch_name in cur_set:
                    if len(cur_set) > 1:
                        cur_set.remove(ch_name)
                else:
                    cur_set.add(ch_name)
                if len(cur_set) == len(all_ch):
                    sc_map.pop(subj, None)
                else:
                    sc_map[subj] = [c for c in all_ch if c in cur_set]
                await asyncio.to_thread(_save_control_state, selected_chapters=sc_map)
            await cq.answer("Updated chapter")
        elif action == "chall":
            mode_all = p2
            page = int(p3) if p3.isdigit() else 0
            if mode_all == "all":
                sc_map.pop(subj, None)
            else:
                sc_map[subj] = [all_ch[0]]
            await asyncio.to_thread(_save_control_state, selected_chapters=sc_map)
            await cq.answer("Updated chapters")
        else:
            page = int(p2) if p2.isdigit() else 0
            await cq.answer()

        st = await asyncio.to_thread(_get_control_state)
        active_set = set((st["selected_chapters"] or {}).get(subj) or all_ch)
        q_counts = await asyncio.to_thread(gen37.get_chapter_question_counts)

        per_pg = 8
        total_pg = max(1, (len(all_ch) + per_pg - 1) // per_pg)
        page = max(0, min(total_pg - 1, page))
        slice_ch = all_ch[page * per_pg : (page + 1) * per_pg]

        rows = [
            [
                InlineKeyboardButton("✅ All Chapters", callback_data=f"v37aq:chall:{s_idx}:all:{page}:0"),
                InlineKeyboardButton("1️⃣ Only 1st Chapter", callback_data=f"v37aq:chall:{s_idx}:one:{page}:0"),
            ]
        ]
        for offset, cname in enumerate(slice_ch):
            c_idx = page * per_pg + offset
            on = cname in active_set
            qcnt = q_counts.get((subj, cname), 0)
            rows.append([
                InlineKeyboardButton(
                    f"{'✅' if on else '⬜'} {cname[:32]} ({qcnt})",
                    callback_data=f"v37aq:chtog:{s_idx}:{c_idx}:{page}:0",
                )
            ])

        if total_pg > 1:
            nav = []
            if page > 0:
                nav.append(InlineKeyboardButton("◀️ Prev", callback_data=f"v37aq:chlist:{s_idx}:{page - 1}:0:0"))
            nav.append(InlineKeyboardButton(f"📄 {page + 1}/{total_pg}", callback_data="v37aq:home:0:0:0:0"))
            if page + 1 < total_pg:
                nav.append(InlineKeyboardButton("Next ▶️", callback_data=f"v37aq:chlist:{s_idx}:{page + 1}:0:0"))
            rows.append(nav)

        rows.append([
            InlineKeyboardButton(f"⚡ Gen 5 ({subj[:11]})", callback_data=f"v37aq:gen:{s_idx}:0:AUTO:5"),
            InlineKeyboardButton("⬅️ Subjects", callback_data="v37aq:chap_subjs:0:0:0:0"),
        ])
        await msg.edit_text(
            f"📑 <b>{_esc(subj)} — Chapters ({len(active_set)}/{len(all_ch)} Active)</b>\n"
            f"Tap chapters to toggle (numbers show live verified Qs in bank):",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    # --- PICK QUESTION TYPE (1-10) ---
    if action == "types":
        await cq.answer()
        rows = []
        for tid, meta in gen37.QUESTION_TYPES_10.items():
            rows.append([InlineKeyboardButton(f"⚡ {meta['short']} ({meta['default_level']}) — 5 Qs", callback_data=f"v37aq:gen:AUTO:{tid}:{meta['default_level']}:5")])
        rows.append([InlineKeyboardButton("⬅️ Back to /aiquestions", callback_data="v37aq:home:0:0:0:0")])
        await msg.edit_text(
            "🎯 <b>Generate Specific Question Type (NCERT + Web Check &amp; 3-Way Verification):</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    # --- GENERATE BATCH (HONORS MIXED VS SINGLE SUBJECT + SELECTED CHAPTERS!) ---
    if action == "gen":
        tid = int(p2) if p2.isdigit() else 0
        lv = p3 if p3 in gen37.LEVEL_LABELS else None
        cnt = max(1, min(15, int(p4) if p4.isdigit() else 5))

        await cq.answer("⚡ Generating & 3-Way Verifying...")
        st = await asyncio.to_thread(_get_control_state)

        if p1.isdigit() and 0 <= int(p1) < len(all_subjs):
            chosen_subj = all_subjs[int(p1)]
            custom_chs = (st["selected_chapters"] or {}).get(chosen_subj) or []
            chosen_chap = random.choice(custom_chs or gen37.ALL_7_SUBJECTS_CHAPTERS[chosen_subj])
        elif p1 in gen37.ALL_7_SUBJECTS_CHAPTERS:
            chosen_subj = p1
            custom_chs = (st["selected_chapters"] or {}).get(chosen_subj) or []
            chosen_chap = random.choice(custom_chs or gen37.ALL_7_SUBJECTS_CHAPTERS[chosen_subj])
        else:
            chosen_subj, chosen_chap = _pick_generation_target(st)

        await msg.edit_text(
            f"⏳ <b>Generating {cnt} Verified Questions...</b>\n"
            f"📚 <b>Subject:</b> {_esc(chosen_subj)} · <i>{_esc(chosen_chap)}</i>\n"
            f"🎯 <b>Type:</b> {_esc(gen37.QUESTION_TYPES_10[tid]['name'] if tid in gen37.QUESTION_TYPES_10 else 'All 10 Types Balanced (L1–L4)')}\n"
            f"🌐 Grounding with NCERT + Internet &amp; running 3-Way Verification...",
            parse_mode="HTML",
        )

        res = await asyncio.to_thread(
            gen37.generate_and_verify_10type_batch,
            subject=chosen_subj,
            chapter=chosen_chap,
            count=cnt,
            force_type=tid if tid in gen37.QUESTION_TYPES_10 else None,
            force_level=lv,
            use_web_grounding=True,
            save_to_bank=True,
        )
        saved_n = int(res.get("verified_saved") or 0)
        await asyncio.to_thread(_save_control_state, add_today_count=saved_n)
        _notify_cloud_sync_after_qgen(saved_n, f"aiq_manual:{chosen_subj[:12]}")

        items = res.get("items") or []
        sample_block = ""
        if items:
            s0 = items[0]
            sample_block = (
                f"\n\n<blockquote><b>Sample Verified ({_esc(s0['level'])} · {_esc(s0['type_name'])}):</b>\n"
                f"{_esc(s0['question_text'][:280])}\n"
                f"<b>Answer:</b> ({s0['correct_option']}) {_esc(s0['options']['ABCD'.index(s0['correct_option'])][:80])}</blockquote>\n"
                f"<blockquote expandable>{_esc(s0['explanation'][:700])}</blockquote>"
            )

        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("⚡ Generate 5 More", callback_data=f"v37aq:gen:{p1}:{tid}:{p3}:{cnt}"),
                InlineKeyboardButton("⬅️ Back to /aiquestions", callback_data="v37aq:home:0:0:0:0"),
            ]
        ])
        await msg.edit_text(
            f"✅ <b>10-Type Generation Complete!</b>\n"
            f"📚 <b>{_esc(chosen_subj)}</b> — <i>{_esc(chosen_chap)}</i>\n"
            f"• Generated: <b>{res.get('generated', 0)}</b> | ✅ Verified &amp; Saved: <b>{saved_n}</b> | 🛡️ Filtered: <b>{res.get('rejected', 0)}</b>"
            + (f"\n⚠️ <i>{_esc(res.get('error'))}</i>" if (not res.get("ok") and res.get("error")) else "")
            + sample_block,
            parse_mode="HTML",
            reply_markup=kb,
        )


# ==============================================================================
# BACKGROUND 10-TYPE AUTO-GENERATOR LOOP (WHEN "Start Auto-Gen" IS ENABLED!)
# ==============================================================================
async def _v37_auto_generation_worker() -> None:
    await asyncio.sleep(15)
    logger.info("🧬 ELISHA v37.1 10-Type Auto-Generator background worker active.")
    while True:
        try:
            st = await asyncio.to_thread(_get_control_state)
            if st["enabled"] and st["today_count"] < st["daily_target"]:
                rem = st["daily_target"] - st["today_count"]
                batch_n = min(5, rem)
                subj, chap = _pick_generation_target(st)
                res = await asyncio.to_thread(
                    gen37.generate_and_verify_10type_batch,
                    subject=subj,
                    chapter=chap,
                    count=batch_n,
                    use_web_grounding=True,
                    save_to_bank=True,
                )
                saved = int(res.get("verified_saved") or 0)
                if saved > 0:
                    await asyncio.to_thread(_save_control_state, add_today_count=saved)
                    _notify_cloud_sync_after_qgen(saved, f"aiq_auto:{subj[:12]}")
                    logger.info("🧬 Auto-Gen saved +%d verified Qs (%s · %s) [cloud sync queued]", saved, subj, chap)
                await asyncio.sleep(25 if saved > 0 else 60)
            else:
                await asyncio.sleep(45)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.debug("v37 auto-gen cycle note: %s", exc)
            await asyncio.sleep(60)


# ==============================================================================
# EXCLUSIVE HANDLER REGISTRATION (BLOCKS LEGACY /aiquestions COMPLETELY!)
# ==============================================================================
async def _cmd_aiquestions_v37_exclusive(update: Any, context: Any) -> None:
    try:
        await cmd_aiquestions_v37(update, context)
    finally:
        try:
            from telegram.ext import ApplicationHandlerStop  # type: ignore
            raise ApplicationHandlerStop()
        except ImportError:
            pass


async def _handle_v37_aiq_callback_exclusive(update: Any, context: Any) -> None:
    try:
        await handle_v37_aiq_callback(update, context)
    finally:
        try:
            from telegram.ext import ApplicationHandlerStop  # type: ignore
            raise ApplicationHandlerStop()
        except ImportError:
            pass


def _purge_legacy_aiquestions_handlers(application: Any) -> None:
    handlers_dict = getattr(application, "handlers", None)
    if not isinstance(handlers_dict, dict):
        return
    for grp, hlist in list(handlers_dict.items()):
        if grp == -1 or not isinstance(hlist, list):
            continue
        kept = []
        for h in hlist:
            cmds = getattr(h, "commands", None)
            cb = getattr(h, "callback", None)
            if cmds and "aiquestions" in {str(c).lower() for c in cmds} and cb is not _cmd_aiquestions_v37_exclusive:
                continue
            kept.append(h)
        handlers_dict[grp] = kept


_V37_REGISTERED_APPS: set[int] = set()
_V37_WORKER_LAUNCHED: bool = False


def register_v37_aiquestions_handlers(application: Any) -> None:
    global _AUTO_TASK_STARTED
    app_id = id(application)
    if app_id in _V37_REGISTERED_APPS or getattr(application, "_v37_aiq_registered", False):
        _purge_legacy_aiquestions_handlers(application)
        return
    try:
        from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters  # type: ignore

        application.add_handler(CommandHandler("aiquestions", _cmd_aiquestions_v37_exclusive), group=-1)
        application.add_handler(CallbackQueryHandler(_handle_v37_aiq_callback_exclusive, pattern=r"^v37aq:"), group=-1)
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_owner_custom_numeric_reply), group=-2)
        _purge_legacy_aiquestions_handlers(application)

        # Optional monkey-patch (read-only on PTB 22+ slotted Application; safe to skip)
        try:
            orig_add = getattr(application, "add_handler", None)
            if callable(orig_add) and not getattr(application, "_v37_add_wrapped", False):
                def _guarded_add_handler(handler: Any, group: int = 0) -> Any:
                    cmds = getattr(handler, "commands", None)
                    cb = getattr(handler, "callback", None)
                    if group != -1 and cmds and "aiquestions" in {str(c).lower() for c in cmds} and cb is not _cmd_aiquestions_v37_exclusive:
                        return None
                    return orig_add(handler, group=group)

                application.add_handler = _guarded_add_handler  # type: ignore[method-assign]
                setattr(application, "_v37_add_wrapped", True)
        except Exception:
            pass

        # Launch background 10-Type Auto-Generator worker cleanly on PTB 22+
        if not _AUTO_TASK_STARTED:
            _AUTO_TASK_STARTED = True

            async def _launch_v37_worker_once(app_or_ctx: Any = None) -> None:
                global _V37_WORKER_LAUNCHED
                if _V37_WORKER_LAUNCHED:
                    return
                _V37_WORKER_LAUNCHED = True
                try:
                    app_obj = getattr(app_or_ctx, "application", app_or_ctx)
                    if app_obj is not None:
                        _purge_legacy_aiquestions_handlers(app_obj)
                except Exception:
                    pass
                asyncio.create_task(_v37_auto_generation_worker())
                logger.info("🧬 ELISHA v37.1 background auto-generation worker started!")

            attached = False
            jq = getattr(application, "job_queue", None)
            if jq is not None:
                try:
                    jq.run_once(_launch_v37_worker_once, when=15, name="v37_aiq_autostart", job_kwargs={"misfire_grace_time": 300})
                    attached = True
                except Exception:
                    pass

            if not attached:
                orig_post_init = getattr(application, "post_init", None)

                async def _v37_post_init(app: Any) -> None:
                    if callable(orig_post_init):
                        res = orig_post_init(app)
                        if asyncio.iscoroutine(res):
                            await res
                    await _launch_v37_worker_once(app)

                try:
                    application.post_init = _v37_post_init
                except Exception:
                    pass

        _V37_REGISTERED_APPS.add(app_id)
        try:
            setattr(application, "_v37_aiq_registered", True)
        except Exception:
            pass
        logger.info("✨ ELISHA v37.1 Rebuilt 10-Type /aiquestions studio (Mixed/Subject, Chapters, Custom Target) registered!")
    except Exception as exc:
        logger.warning("Failed to register v37.1 /aiquestions handlers: %s", exc)

def install_v37_aiquestions_autohook() -> bool:
    global _HOOKED
    if _HOOKED:
        return True
    try:
        from telegram.ext import ApplicationBuilder  # type: ignore
        orig_build = ApplicationBuilder.build

        def _v37_build(self: Any) -> Any:
            app = orig_build(self)
            register_v37_aiquestions_handlers(app)
            return app

        ApplicationBuilder.build = _v37_build  # type: ignore[method-assign]
        _HOOKED = True
        return True
    except Exception:
        return False
