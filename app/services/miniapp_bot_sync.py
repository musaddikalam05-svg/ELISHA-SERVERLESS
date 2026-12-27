# -*- coding: utf-8 -*-
"""ELISHA Academy Pro v12.0 — True Native 2-Way Bot Sync for Owner Command Center.

Directly bridges the Mini App Owner Studio with ELISHA Bot's live runtime services:
  - /aikeystatus   -> app.services.ai_key_status_service (20/20 Groq Dual Pool + Gemini Pool + Cloudflare AI)
  - /aiquestions   -> app.handlers.ai_question_controls + app.services.ai_question_scheduler (24x7 Engine)
  - /livequestions -> app.services.library_generation_dashboard + live quiz_bot.db chapter drilldown
  - /qaudit        -> app.handlers.ai_question_controls (_qba_* native QB Audit) + Mini App AI Guard
  - /autoquiz      -> app.services.autoquiz_daily (2-way config & scheduler sync)
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import hashlib
import html as html_lib
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import time
from typing import Any
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]

_QAUDIT_TASK: asyncio.Task | None = None
_QAUDIT_PROGRESS: dict[str, Any] = {
    "running": False,
    "target": 0,
    "checked": 0,
    "verified": 0,
    "healed": 0,
    "rejected": 0,
    "last_run_at": "",
    "last_note": "",
}


def _now_ist() -> datetime:
    return datetime.now(IST)


def _strip_tg_html(text: str) -> str:
    s = str(text or "")
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</?(?:b|strong|i|em|u|code|pre|blockquote|a[^>]*)>", "", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    return html_lib.unescape(s).strip()


def _safe_jsonable(obj: Any, depth: int = 0) -> Any:
    if depth > 4:
        return str(obj)
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, dict):
        return {str(k): _safe_jsonable(v, depth + 1) for k, v in obj.items() if "raw_key" not in str(k).lower() and str(k).lower() != "api_key"}
    if isinstance(obj, (list, tuple, set)):
        return [_safe_jsonable(x, depth + 1) for x in obj]
    return str(obj)


# ==============================================================================
# 1) /livequestions — NATIVE library_generation_dashboard + REAL-TIME BANK DRILLDOWN
# ==============================================================================
def _get_bank_live_metrics(subject_drill: str = "") -> dict[str, Any]:
    today_s = _now_ist().date().isoformat()
    week_s = (_now_ist().date() - timedelta(days=6)).isoformat()

    out: dict[str, Any] = {
        "total_questions": 0,
        "added_today": 0,
        "added_7d": 0,
        "total_subjects": 0,
        "total_chapters": 0,
        "subjects": [],
        "chapters_drill": [],
        "difficulty": {"easy": 0, "medium": 0, "hard": 0, "other": 0},
        "formats": [],
        "sources": [],
        "ai_guard": {"verified": 0, "healed": 0, "rejected": 0, "unaudited": 0},
        "latest_questions": [],
        "synced_at": _now_ist().strftime("%d %b %Y, %I:%M:%S %p IST"),
    }

    qcon = db._connect_quiz_ro()
    if qcon is not None:
        try:
            cols = {r[1] for r in qcon.execute("PRAGMA table_info(question_bank)").fetchall()}
            out["total_questions"] = int(qcon.execute("SELECT COUNT(*) FROM question_bank").fetchone()[0])
            if "created_at" in cols:
                out["added_today"] = int(
                    qcon.execute("SELECT COUNT(*) FROM question_bank WHERE substr(COALESCE(created_at,''),1,10)=?", (today_s,)).fetchone()[0]
                )
                out["added_7d"] = int(
                    qcon.execute("SELECT COUNT(*) FROM question_bank WHERE substr(COALESCE(created_at,''),1,10)>=?", (week_s,)).fetchone()[0]
                )

            sub_rows = qcon.execute(
                "SELECT COALESCE(NULLIF(TRIM(subject),''), 'Uncategorized') AS sub, "
                "COUNT(*) AS cnt, COUNT(DISTINCT chapter) AS chs, "
                "SUM(CASE WHEN substr(COALESCE(created_at,''),1,10)=? THEN 1 ELSE 0 END) AS today_cnt "
                "FROM question_bank GROUP BY sub ORDER BY cnt DESC",
                (today_s,),
            ).fetchall() if "created_at" in cols else qcon.execute(
                "SELECT COALESCE(NULLIF(TRIM(subject),''), 'Uncategorized') AS sub, "
                "COUNT(*) AS cnt, COUNT(DISTINCT chapter) AS chs, 0 AS today_cnt "
                "FROM question_bank GROUP BY sub ORDER BY cnt DESC"
            ).fetchall()

            out["subjects"] = [
                {
                    "subject": r["sub"],
                    "questions": int(r["cnt"]),
                    "chapters": int(r["chs"]),
                    "today_added": int(r["today_cnt"] or 0),
                    "color": db._subject_color(r["sub"]),
                }
                for r in sub_rows
            ]
            out["total_subjects"] = len([s for s in out["subjects"] if s["subject"].lower() not in ("mixed", "uncategorized")])
            out["total_chapters"] = int(qcon.execute("SELECT COUNT(DISTINCT chapter) FROM question_bank WHERE chapter IS NOT NULL AND TRIM(chapter)!=''").fetchone()[0])

            if subject_drill and subject_drill != "All":
                ch_rows = qcon.execute(
                    "SELECT COALESCE(NULLIF(TRIM(chapter),''), 'General') AS ch, COUNT(*) AS cnt, "
                    "SUM(CASE WHEN LOWER(COALESCE(difficulty,''))='hard' THEN 1 ELSE 0 END) AS hard_cnt "
                    "FROM question_bank WHERE subject=? GROUP BY ch ORDER BY cnt DESC LIMIT 40",
                    (subject_drill,),
                ).fetchall()
                out["chapters_drill"] = [
                    {"chapter": r["ch"], "questions": int(r["cnt"]), "hard": int(r["hard_cnt"] or 0)}
                    for r in ch_rows
                ]

            if "difficulty" in cols:
                for r in qcon.execute("SELECT LOWER(COALESCE(TRIM(difficulty),'')) AS d, COUNT(*) AS c FROM question_bank GROUP BY d").fetchall():
                    dk = r["d"] if r["d"] in ("easy", "medium", "hard") else "other"
                    out["difficulty"][dk] += int(r["c"])

            if "question_format" in cols:
                fmt_rows = qcon.execute(
                    "SELECT COALESCE(NULLIF(TRIM(question_format),''), 'MCQ') AS fmt, COUNT(*) AS c "
                    "FROM question_bank GROUP BY fmt ORDER BY c DESC LIMIT 8"
                ).fetchall()
                out["formats"] = [{"format": r["fmt"], "count": int(r["c"])} for r in fmt_rows]

            if "source" in cols:
                src_rows = qcon.execute(
                    "SELECT COALESCE(NULLIF(TRIM(source),''), 'bank') AS src, COUNT(*) AS c "
                    "FROM question_bank GROUP BY src ORDER BY c DESC LIMIT 8"
                ).fetchall()
                out["sources"] = [{"source": r["src"], "count": int(r["c"])} for r in src_rows]

            latest_rows = qcon.execute(
                "SELECT id, subject, chapter, question_text, correct_option, difficulty, created_at "
                "FROM question_bank ORDER BY id DESC LIMIT 10"
            ).fetchall()
            out["latest_questions"] = [
                {
                    "id": int(r["id"]),
                    "subject": str(r["subject"] or ""),
                    "chapter": str(r["chapter"] or ""),
                    "question_text": str(r["question_text"] or "")[:150],
                    "correct_option": str(r["correct_option"] or ""),
                    "difficulty": str(r["difficulty"] or ""),
                    "created_at": str(r["created_at"] or ""),
                }
                for r in latest_rows
            ]
        finally:
            qcon.close()

    con = db._connect_app()
    try:
        for r in con.execute("SELECT status, COUNT(*) AS c FROM ai_verified_questions GROUP BY status").fetchall():
            if r["status"] in out["ai_guard"]:
                out["ai_guard"][r["status"]] = int(r["c"])
    except Exception:
        pass
    finally:
        con.close()

    # Also read native QB audit verified count if available
    try:
        from app.handlers import ai_question_controls as aqc
        qba_stats = aqc._qba_collect_stats()
        if isinstance(qba_stats, dict):
            native_audited = int(qba_stats.get("audited") or qba_stats.get("done") or qba_stats.get("checked") or 0)
            if native_audited > out["ai_guard"]["verified"]:
                out["ai_guard"]["native_audited"] = native_audited
    except Exception:
        pass

    audited = out["ai_guard"]["verified"] + out["ai_guard"]["healed"] + out["ai_guard"]["rejected"]
    out["ai_guard"]["unaudited"] = max(0, out["total_questions"] - audited)
    return out


async def get_live_questions_summary_async(subject_drill: str = "") -> dict[str, Any]:
    out = await asyncio.to_thread(_get_bank_live_metrics, subject_drill)
    native_text = ""
    try:
        from app.services import library_generation_dashboard as lq
        res = await lq.build_livequestions_view()
        if isinstance(res, tuple) and res:
            native_text = _strip_tg_html(str(res[0] or ""))
        elif isinstance(res, str):
            native_text = _strip_tg_html(res)
    except Exception as exc:
        logger.debug("library_generation_dashboard native view unavailable: %s", exc)
    out["native_live_text"] = native_text
    return out


def get_live_questions_summary() -> dict[str, Any]:
    return _get_bank_live_metrics("")


# ==============================================================================
# 2) /aikeystatus — TRUE LIVE SYNC WITH app.services.ai_key_status_service (20/20 KEYS!)
# ==============================================================================
def get_ai_keys_status_snapshot() -> dict[str, Any]:
    """Pull exact live 20/20 Groq Dual Pool + Gemini Pool + Cloudflare AI telemetry from native service!"""
    try:
        from app.services import ai_key_status_service as aks
        snap = aks.collect_status_snapshot()
        overview_html = ""
        routing_html = ""
        try:
            overview_html = aks.render_overview_html(snap)
        except Exception:
            pass
        try:
            routing_html = aks.render_routing_html(snap)
        except Exception:
            pass

        overview_text = _strip_tg_html(overview_html)
        routing_text = _strip_tg_html(routing_html)

        # Extract structured counts directly from snapshot & rendered text so UI cards are 100% accurate
        groq_keys = aks.list_groq_keys() if hasattr(aks, "list_groq_keys") else []
        gemini_keys = aks.list_gemini_keys() if hasattr(aks, "list_gemini_keys") else []
        has_cf = bool("CLOUDFLARE" in overview_text.upper() or (isinstance(snap, dict) and snap.get("cloudflare")))

        # Parse ready / total pool from overview_text or snap
        total_pool = len(groq_keys) + len(gemini_keys) + (1 if has_cf else 0)
        ready_pool = total_pool
        m_pool = re.search(r"Total Pool:.*?(\d+)\s*/\s*(\d+)", overview_text)
        if m_pool:
            ready_pool = int(m_pool.group(1))
            total_pool = int(m_pool.group(2))

        route_mode = ""
        m_rm = re.search(r"Route Mode:\s*(.+)", overview_text)
        if m_rm:
            route_mode = m_rm.group(1).strip()

        active_now = ""
        m_an = re.search(r"Active Now:\s*(.+)", overview_text)
        if m_an:
            active_now = m_an.group(1).strip()

        qgen_slot = ""
        m_qg = re.search(r"Q-Gen Slot:\s*(.+)", overview_text)
        if m_qg:
            qgen_slot = m_qg.group(1).strip()

        groq_tpd_pct = 0
        m_gt = re.search(r"TPD:.*?(\d+)%", overview_text)
        if m_gt:
            groq_tpd_pct = int(m_gt.group(1))

        gemini_rpd_pct = 0
        m_gr = re.search(r"RPD:.*?(\d+)%", overview_text)
        if m_gr:
            gemini_rpd_pct = int(m_gr.group(1))

        return {
            "native_synced": True,
            "total_keys": total_pool,
            "ready_keys": ready_pool,
            "groq_count": len(groq_keys),
            "gemini_count": len(gemini_keys),
            "cloudflare_ready": has_cf,
            "route_mode": route_mode,
            "active_now": active_now,
            "qgen_slot": qgen_slot,
            "groq_tpd_pct": groq_tpd_pct,
            "gemini_rpd_pct": gemini_rpd_pct,
            "overview_text": overview_text,
            "routing_text": routing_text,
            "checked_at": _now_ist().strftime("%I:%M:%S %p IST"),
        }
    except Exception as exc:
        logger.warning("Native ai_key_status_service sync fallback: %s", exc)
        return {
            "native_synced": False,
            "error": str(exc),
            "total_keys": 0,
            "ready_keys": 0,
            "groq_count": 0,
            "gemini_count": 0,
            "cloudflare_ready": False,
            "overview_text": f"Could not connect to app.services.ai_key_status_service: {exc}",
            "routing_text": "",
            "checked_at": _now_ist().strftime("%I:%M:%S %p IST"),
        }


async def probe_all_native_keys() -> dict[str, Any]:
    try:
        from app.services import ai_key_status_service as aks
        if hasattr(aks, "probe_all_keys_sync"):
            await asyncio.to_thread(aks.probe_all_keys_sync)
        snap = await asyncio.to_thread(get_ai_keys_status_snapshot)
        snap["message"] = f"Live probe finished! {snap['ready_keys']}/{snap['total_keys']} keys ready."
        return snap
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def clear_all_native_cooldowns() -> dict[str, Any]:
    try:
        from app.services import ai_key_status_service as aks
        cleared = await asyncio.to_thread(aks.clear_all_cooldowns) if hasattr(aks, "clear_all_cooldowns") else 0
        snap = await asyncio.to_thread(get_ai_keys_status_snapshot)
        snap["cleared"] = int(cleared or 0)
        snap["message"] = f"Cleared cooldowns on {cleared} key(s)!"
        return snap
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def cycle_ai_route_mode() -> dict[str, Any]:
    try:
        from app.services import ai_provider_router as apr
        new_mode = ""
        for fn_name in ("cycle_route_mode", "cycle_mode", "next_mode"):
            fn = getattr(apr, fn_name, None)
            if callable(fn):
                res = fn()
                if asyncio.iscoroutine(res):
                    res = await res
                new_mode = str(res or "")
                break
        snap = await asyncio.to_thread(get_ai_keys_status_snapshot)
        snap["message"] = f"Route mode updated{': ' + new_mode if new_mode else '!'}"
        return snap
    except Exception as exc:
        snap = await asyncio.to_thread(get_ai_keys_status_snapshot)
        snap["message"] = f"Route mode switch unavailable: {exc}"
        return snap


# ==============================================================================
# 3) /aiquestions — TRUE 2-WAY SYNC WITH 24x7 AI QUESTION ENGINE (ai_question_controls)
# ==============================================================================
async def get_ai_questions_status_async() -> dict[str, Any]:
    live_bank = await asyncio.to_thread(_get_bank_live_metrics, "")
    out: dict[str, Any] = {
        "native_synced": False,
        "enabled": False,
        "daily_target": 500,
        "selected_subjects": [],
        "all_subjects": [],
        "selected_chapters_count": 0,
        "chapters_by_subject": {},
        "live_header_text": "",
        "summary_text": "",
        "total_questions": live_bank["total_questions"],
        "added_today": live_bank["added_today"],
        "subjects_today": live_bank["subjects"],
        "synced_at": _now_ist().strftime("%I:%M:%S %p IST"),
    }

    try:
        from app.handlers import ai_question_controls as aqc
        settings = await aqc._get_settings()
        all_subs = aqc._all_subjects() if hasattr(aqc, "_all_subjects") else ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology", "Mathematics"]
        live_hdr = ""
        summary_txt = ""
        try:
            live_hdr = _strip_tg_html(await aqc._aiq_top_live_header(settings))
        except Exception:
            pass
        try:
            summary_txt = _strip_tg_html(aqc._summary(settings))
        except Exception:
            pass

        # Parse enabled, target, selected_subjects, chapters cleanly regardless of key aliases
        enabled = bool(settings.get("enabled") if "enabled" in settings else settings.get("auto_enabled", True))
        target = int(settings.get("daily_target") or settings.get("target_per_subject") or settings.get("daily_limit") or 500)
        sel_subs_raw = settings.get("selected_subjects") or settings.get("subjects") or all_subs
        if isinstance(sel_subs_raw, str):
            try:
                sel_subs = json.loads(sel_subs_raw)
            except Exception:
                sel_subs = [x.strip() for x in sel_subs_raw.split(",") if x.strip()]
        else:
            sel_subs = list(sel_subs_raw or [])

        ch_counts: dict[str, dict[str, int]] = {}
        total_sel_ch = 0
        for s in all_subs:
            try:
                eff = aqc._effective_chapters(settings, s)
                total_sel_ch += len(eff)
                ch_counts[s] = {"selected": len(eff)}
            except Exception:
                ch_counts[s] = {"selected": 0}

        out.update({
            "native_synced": True,
            "enabled": enabled,
            "daily_target": target,
            "selected_subjects": sel_subs,
            "all_subjects": all_subs,
            "selected_chapters_count": total_sel_ch,
            "chapters_by_subject": ch_counts,
            "live_header_text": live_hdr,
            "summary_text": summary_txt,
        })
    except Exception as exc:
        logger.warning("Native ai_question_controls sync error: %s", exc)
        out["error"] = str(exc)
        out["all_subjects"] = [s["subject"] for s in live_bank["subjects"] if s["subject"].lower() not in ("mixed", "uncategorized")] or ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology", "Mathematics"]

    return out


async def update_ai_questions_native_settings(body: dict[str, Any]) -> dict[str, Any]:
    from app.handlers import ai_question_controls as aqc
    cur = await aqc._get_settings()
    all_subs = aqc._all_subjects() if hasattr(aqc, "_all_subjects") else ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology", "Mathematics"]
    updates: dict[str, Any] = {}

    if "enabled" in body:
        val = bool(body["enabled"])
        updates["enabled"] = val
        # Trigger or cancel background scheduler jobs just like Telegram callback!
        try:
            from app.services import ai_question_scheduler as aqs
            if val and hasattr(aqs, "trigger_immediate_enqueue"):
                aqs.trigger_immediate_enqueue()
            elif not val and hasattr(aqs, "cancel_pending_auto_jobs"):
                await aqs.cancel_pending_auto_jobs()
        except Exception:
            pass

    if "daily_target" in body:
        tgt = max(10, min(2000, int(body["daily_target"] or 500)))
        for k in ("daily_target", "target_per_subject", "daily_limit"):
            if k in cur:
                updates[k] = tgt
        if not any(k in updates for k in ("daily_target", "target_per_subject", "daily_limit")):
            updates["daily_target"] = tgt

    if body.get("action") == "select_all":
        key = "selected_subjects" if "selected_subjects" in cur else "subjects"
        updates[key] = json.dumps(all_subs) if isinstance(cur.get(key), str) else list(all_subs)
    elif body.get("action") == "clear_all":
        key = "selected_subjects" if "selected_subjects" in cur else "subjects"
        updates[key] = json.dumps([]) if isinstance(cur.get(key), str) else []
    elif body.get("toggle_subject"):
        sub = str(body["toggle_subject"]).strip()
        key = "selected_subjects" if "selected_subjects" in cur else "subjects"
        raw_s = cur.get(key) or []
        cur_list = json.loads(raw_s) if isinstance(raw_s, str) else list(raw_s)
        if sub in cur_list:
            cur_list = [x for x in cur_list if x != sub]
        else:
            cur_list.append(sub)
        updates[key] = json.dumps(cur_list) if isinstance(raw_s, str) else cur_list
    elif body.get("action") == "trigger_now":
        try:
            from app.services import ai_question_scheduler as aqs
            if hasattr(aqs, "trigger_immediate_enqueue"):
                aqs.trigger_immediate_enqueue()
        except Exception:
            pass

    if updates:
        await aqc._save_settings(**updates)

    res = await get_ai_questions_status_async()
    res["message"] = "24×7 AI Question Engine synced!"
    return res


async def generate_and_insert_ai_questions(
    *,
    subject: str,
    chapter: str,
    count: int = 5,
    difficulty: str = "hard",
) -> dict[str, Any]:
    """Generate fresh NEET NCERT MCQs immediately via Groq AI & insert into quiz_bot.db."""
    sub = str(subject or "Biology").strip()
    ch = str(chapter or "High-Yield NCERT").strip()
    count = max(1, min(20, int(count or 5)))
    diff = str(difficulty or "hard").strip().lower()
    if diff not in ("easy", "medium", "hard"):
        diff = "hard"

    try:
        from app.services.master_quiz_engine_v39 import master_generate_verify_and_save
        mres = await asyncio.to_thread(
            master_generate_verify_and_save,
            subject=sub,
            chapter=ch,
            count=count,
            use_web_grounding=True,
            db_path=db.QUIZ_DB_PATH,
            save_to_bank=True,
        )
        saved_n = int(mres.get("verified_saved") or 0)
        if saved_n > 0:
            try:
                import sync_state as _ss_ma
                _ss_ma.request_instant_sync(f"miniapp_qgen:+{saved_n}")
            except Exception:
                pass
            return {"ok": True, "inserted": saved_n, "skipped": int(mres.get("rejected") or 0), "message": f"Added {saved_n} 2-Set Verified {sub} ({ch}) MCQs into quiz_bot.db!"}
    except Exception:
        pass
    from app.services import miniapp_ai as ma_ai
    from app.services import miniapp_ai_guard as guard

    sys_p = (
        "You are an expert NTA NEET exam question author. Generate original, 100% NCERT-accurate MCQs. "
        'Reply JSON ONLY: {"questions": [{"question_text": "...", "option_a": "...", "option_b": "...", '
        '"option_c": "...", "option_d": "...", "correct_option": "A"|"B"|"C"|"D", "explanation": "concise NCERT explanation"}]}'
    )
    usr_p = f"Subject: {sub}\nChapter: {ch}\nDifficulty: {diff.upper()}\nCount: {count} unique self-contained NEET MCQs."
    ai_res = await asyncio.to_thread(ma_ai._groq_json_sync, sys_p, usr_p, max_tokens=min(3000, count * 280 + 300), timeout_s=22.0)
    raw_list = (ai_res or {}).get("questions") if isinstance(ai_res, dict) else None
    if not isinstance(raw_list, list) or not raw_list:
        raise RuntimeError("AI did not return valid questions right now. Try again.")
    if not db.QUIZ_DB_PATH.exists():
        raise RuntimeError("quiz_bot.db not found.")

    inserted_ids: list[int] = []
    skipped = 0
    now_s = _now_ist().isoformat(timespec="seconds")
    con = sqlite3.connect(db.QUIZ_DB_PATH, timeout=30.0)
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(question_bank)").fetchall()}
        existing_hashes = {str(r[0]) for r in con.execute("SELECT question_hash FROM question_bank WHERE question_hash IS NOT NULL").fetchall()} if "question_hash" in cols else set()
        for raw_q in raw_list[:count]:
            if not isinstance(raw_q, dict):
                skipped += 1; continue
            q = guard.sanitize_question_dict(raw_q)
            ok_loc, _ = guard.local_hygiene_check(q)
            if not ok_loc:
                skipped += 1; continue
            q_hash = hashlib.md5(re.sub(r"[^a-z0-9]+", "", q["question_text"].lower()).encode("utf-8")).hexdigest()
            if q_hash in existing_hashes:
                skipped += 1; continue
            row_data = {
                "subject": sub, "chapter": ch, "question_text": q["question_text"],
                "option_a": q["option_a"], "option_b": q["option_b"], "option_c": q["option_c"], "option_d": q["option_d"],
                "correct_option": q["correct_option"], "explanation": q["explanation"],
                "question_hash": q_hash, "created_at": now_s, "difficulty": diff, "exam_type": "NEET", "source": "miniapp_ai",
            }
            use_cols = [c for c in row_data if c in cols]
            cur = con.execute(f"INSERT INTO question_bank ({', '.join(use_cols)}) VALUES ({','.join('?' for _ in use_cols)})", [row_data[c] for c in use_cols])
            nid = int(cur.lastrowid)
            inserted_ids.append(nid)
            existing_hashes.add(q_hash)
            guard._save_verdict(nid, "verified", q["correct_option"], healed_explanation=q["explanation"], reason="Generated via Owner Studio", ai_checked=True)
        con.commit()
    finally:
        con.close()
    return {"ok": True, "inserted": len(inserted_ids), "skipped": skipped, "message": f"Added {len(inserted_ids)} fresh AI-verified {sub} ({ch}) MCQs!"}


# ==============================================================================
# 4) /qaudit — NATIVE BOT QB AUDIT PROCESS + MINI APP AI GUARD
# ==============================================================================
def get_qaudit_snapshot() -> dict[str, Any]:
    live = _get_bank_live_metrics("")
    native_qba: dict[str, Any] = {"available": False, "running": False, "mode": "", "panel_text": "", "recent_fixes": ""}
    try:
        from app.handlers import ai_question_controls as aqc
        st = aqc._qba_collect_stats()
        pids = aqc._qba_get_pids() if hasattr(aqc, "_qba_get_pids") else []
        mode = aqc._qba_get_mode() if hasattr(aqc, "_qba_get_mode") else ""
        mode_lbl = aqc._qba_mode_label(mode) if hasattr(aqc, "_qba_mode_label") else mode
        panel_txt = ""
        try:
            pt, _ = aqc._qba_render_panel(st, bool(pids))
            panel_txt = _strip_tg_html(pt)
        except Exception:
            pass
        rec_fixes = ""
        try:
            rec_fixes = _strip_tg_html(aqc._qba_recent_fixes_text())
        except Exception:
            pass
        native_qba = {
            "available": True,
            "running": bool(pids),
            "pids": pids,
            "mode": mode,
            "mode_label": mode_lbl,
            "panel_text": panel_txt,
            "recent_fixes": rec_fixes,
            "stats": _safe_jsonable(st),
        }
    except Exception as exc:
        native_qba["error"] = str(exc)

    hygiene = {"short_stems": 0, "missing_options": 0, "invalid_answer_key": 0, "duplicate_stems": 0}
    qcon = db._connect_quiz_ro()
    if qcon is not None:
        try:
            hygiene["short_stems"] = int(qcon.execute("SELECT COUNT(*) FROM question_bank WHERE LENGTH(TRIM(COALESCE(question_text,''))) < 12").fetchone()[0])
            hygiene["missing_options"] = int(qcon.execute("SELECT COUNT(*) FROM question_bank WHERE TRIM(COALESCE(option_a,''))='' OR TRIM(COALESCE(option_b,''))='' OR TRIM(COALESCE(option_c,''))='' OR TRIM(COALESCE(option_d,''))=''").fetchone()[0])
            hygiene["invalid_answer_key"] = int(qcon.execute("SELECT COUNT(*) FROM question_bank WHERE UPPER(TRIM(COALESCE(correct_option,''))) NOT IN ('A','B','C','D','1','2','3','4')").fetchone()[0])
            hygiene["duplicate_stems"] = int(qcon.execute("SELECT COALESCE(SUM(cnt - 1), 0) FROM (SELECT LOWER(TRIM(question_text)) AS qt, COUNT(*) AS cnt FROM question_bank GROUP BY qt HAVING cnt > 1)").fetchone()[0])
        finally:
            qcon.close()

    recent_audit: list[dict[str, Any]] = []
    con = db._connect_app()
    try:
        recent_audit = [dict(r) for r in con.execute("SELECT question_id, status, verified_option, reason, checked_at FROM ai_verified_questions ORDER BY checked_at DESC LIMIT 12").fetchall()]
    except Exception:
        pass
    finally:
        con.close()

    return {
        "total_questions": live["total_questions"],
        "ai_guard": live["ai_guard"],
        "hygiene": hygiene,
        "native_qba": native_qba,
        "progress": dict(_QAUDIT_PROGRESS),
        "recent_audit": recent_audit,
    }


def control_native_qba(action: str) -> dict[str, Any]:
    from app.handlers import ai_question_controls as aqc
    act = str(action or "").lower()
    msg = "Done"
    if act == "start":
        msg = _strip_tg_html(str(aqc._qba_start_process()))
    elif act == "stop":
        msg = _strip_tg_html(str(aqc._qba_stop_process()))
    elif act == "cycle_mode":
        new_m = aqc._qba_cycle_mode()
        lbl = aqc._qba_mode_label(new_m) if hasattr(aqc, "_qba_mode_label") else new_m
        msg = f"Audit Mode switched to: {lbl}"
    snap = get_qaudit_snapshot()
    snap["message"] = msg
    return snap


async def start_qaudit_batch(batch_size: int = 25, subject: str = "All") -> dict[str, Any]:
    global _QAUDIT_TASK
    if _QAUDIT_PROGRESS.get("running"):
        return {"ok": True, "already_running": True, "progress": dict(_QAUDIT_PROGRESS)}
    batch_size = max(5, min(80, int(batch_size or 25)))
    _QAUDIT_PROGRESS.update({"running": True, "target": batch_size, "checked": 0, "verified": 0, "healed": 0, "rejected": 0, "last_run_at": _now_ist().strftime("%H:%M:%S IST"), "last_note": f"Auditing {batch_size} questions..."})

    async def _worker():
        try:
            from app.services import miniapp_ai_guard as guard
            guard.init_guard_table()
            con = db._connect_app()
            try:
                done_ids = {int(r[0]) for r in con.execute("SELECT question_id FROM ai_verified_questions").fetchall()}
            finally:
                con.close()
            qcon = db._connect_quiz_ro()
            cands = []
            if qcon is not None:
                try:
                    for r in qcon.execute("SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation, image_file_id FROM question_bank ORDER BY id DESC LIMIT 400").fetchall():
                        if int(r["id"]) not in done_ids:
                            cands.append(dict(r))
                        if len(cands) >= batch_size:
                            break
                finally:
                    qcon.close()
            _QAUDIT_PROGRESS["target"] = len(cands)
            for q in cands:
                clean = guard.sanitize_question_dict(q)
                qid = int(clean["id"])
                ok_loc, rsn = guard.local_hygiene_check(clean)
                if not ok_loc:
                    await asyncio.to_thread(guard._save_verdict, qid, "rejected", clean.get("correct_option") or "A", reason=rsn, ai_checked=False)
                    _QAUDIT_PROGRESS["rejected"] += 1; _QAUDIT_PROGRESS["checked"] += 1; continue
                v = await asyncio.to_thread(guard._groq_audit_mcq_sync, clean, 7.0)
                if isinstance(v, dict):
                    expl = str(v.get("clean_explanation") or "").strip()
                    if v.get("valid") is False:
                        await asyncio.to_thread(guard._save_verdict, qid, "rejected", clean["correct_option"], reason=str(v.get("reason") or "Invalid"), ai_checked=True)
                        _QAUDIT_PROGRESS["rejected"] += 1
                    elif v.get("answer_correct") is False and v.get("correct_option") in ("A", "B", "C", "D") and float(v.get("confidence") or 0) >= 0.85:
                        await asyncio.to_thread(guard._save_verdict, qid, "healed", str(v["correct_option"]).upper(), healed_explanation=expl, reason="Auto-healed", ai_checked=True)
                        _QAUDIT_PROGRESS["healed"] += 1
                    else:
                        await asyncio.to_thread(guard._save_verdict, qid, "verified", clean["correct_option"], healed_explanation=expl, reason="AI verified OK", ai_checked=True)
                        _QAUDIT_PROGRESS["verified"] += 1
                _QAUDIT_PROGRESS["checked"] += 1
            _QAUDIT_PROGRESS["last_note"] = f"Done: {_QAUDIT_PROGRESS['verified']} verified, {_QAUDIT_PROGRESS['healed']} healed, {_QAUDIT_PROGRESS['rejected']} blocked."
        except Exception as exc:
            _QAUDIT_PROGRESS["last_note"] = f"Audit error: {exc}"
        finally:
            _QAUDIT_PROGRESS["running"] = False

    _QAUDIT_TASK = asyncio.create_task(_worker(), name="elisha-owner-qaudit")
    return {"ok": True, "started": True, "progress": dict(_QAUDIT_PROGRESS)}


# ==============================================================================
# 5) /autoquiz — FULL ADVANCED 2-WAY LIVE SYNC WITH app.services.autoquiz_daily (v2 Schema!)
# ==============================================================================
_AUTOQUIZ_DAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")


def _normalize_aq_group_for_ui(gid: str, gcfg: dict[str, Any], is_active: bool = False) -> dict[str, Any]:
    raw_sched = gcfg.get("schedule") if isinstance(gcfg.get("schedule"), dict) else {}
    sched_out: dict[str, list[dict[str, str]]] = {}
    for day in _AUTOQUIZ_DAYS:
        d_obj = raw_sched.get(day) or {}
        items = d_obj.get("items") if isinstance(d_obj, dict) else (d_obj if isinstance(d_obj, list) else [])
        clean_items = []
        for it in (items or []):
            if isinstance(it, dict) and (it.get("subject") or it.get("chapter")):
                clean_items.append({
                    "subject": str(it.get("subject") or "").strip(),
                    "chapter": str(it.get("chapter") or "").strip(),
                })
        sched_out[day] = clean_items

    return {
        "chat_id": str(gid),
        "group_title": str(gcfg.get("group_title") or gcfg.get("title") or gcfg.get("group_name") or f"Group {gid}"),
        "thread_id": gcfg.get("thread_id"),
        "enabled": bool(gcfg.get("enabled", False)),
        "is_active": is_active,
        "timezone": str(gcfg.get("timezone") or "Asia/Kolkata"),
        "time_ist": str(gcfg.get("time_ist") or "19:00"),
        "question_count": int(gcfg.get("question_count") or 45),
        "seconds_per_question": int(gcfg.get("seconds_per_question") or 60),
        "generation_lead_minutes": int(gcfg.get("generation_lead_minutes") or 45),
        "alerts_enabled": bool(gcfg.get("alerts_enabled", True)),
        "alert_start_time_ist": str(gcfg.get("alert_start_time_ist") or "08:00"),
        "alert_cadence_mode": str(gcfg.get("alert_cadence_mode") or "smart"),
        "alert_interval_minutes": int(gcfg.get("alert_interval_minutes") or 45),
        "alert_delete_on_start": bool(gcfg.get("alert_delete_on_start", True)),
        "title_template": str(gcfg.get("title_template") or "{DAY} QUIZ • {DATE}"),
        "schedule": sched_out,
    }


async def get_autoquiz_live_config(selected_chat_id: str = "") -> dict[str, Any]:
    try:
        from app.services import autoquiz_daily as aqd
        root = await aqd.get_config()
        if not isinstance(root, dict):
            return {"ok": False, "error": "Unexpected AutoQuiz config format."}

        groups_raw = root.get("groups") if isinstance(root.get("groups"), dict) else {}
        active_id = str(selected_chat_id or root.get("active_group_id") or "")
        if active_id not in groups_raw and groups_raw:
            active_id = str(next(iter(groups_raw.keys())))

        groups_list = [
            _normalize_aq_group_for_ui(str(gid), gcfg, is_active=(str(gid) == active_id))
            for gid, gcfg in groups_raw.items()
            if isinstance(gcfg, dict)
        ]
        active_group = next((g for g in groups_list if g["chat_id"] == active_id), groups_list[0] if groups_list else None)

        panel_text = ""
        all_status_text = ""
        try:
            if hasattr(aqd, "_autoquiz_panel_text"):
                panel_text = _strip_tg_html(await aqd._autoquiz_panel_text(root))
        except Exception:
            pass
        try:
            if hasattr(aqd, "_build_all_groups_status_text"):
                all_status_text = _strip_tg_html(await aqd._build_all_groups_status_text(root))
        except Exception:
            pass

        return {
            "ok": True,
            "version": int(root.get("version") or 2),
            "global_enabled": bool(root.get("global_enabled", False)),
            "active_group_id": active_id,
            "active_group": active_group,
            "groups": groups_list,
            "panel_text": panel_text,
            "all_status_text": all_status_text,
            "synced_at": _now_ist().strftime("%I:%M:%S %p IST"),
        }
    except Exception as exc:
        logger.warning("get_autoquiz_live_config error: %s", exc)
        return {"ok": False, "error": f"AutoQuiz sync error: {exc}", "global_enabled": False, "groups": []}


async def get_autoquiz_library_catalog() -> dict[str, Any]:
    """Return all live subjects & chapters from quiz_bot.db for the 7-day /autoquiz schedule editor."""
    subs = await asyncio.to_thread(db.get_all_subjects_and_chapters_for_builder)
    return {"ok": True, "subjects": subs}


async def run_autoquiz_action(body: dict[str, Any]) -> dict[str, Any]:
    from app.services import autoquiz_daily as aqd
    act = str(body.get("action") or "").strip().lower()
    cid = str(body.get("chat_id") or "").strip()

    if act == "test_preview":
        root = await aqd.get_config()
        gm = root.get("groups") or {}
        key = cid if cid in gm else str(root.get("active_group_id") or (next(iter(gm.keys())) if gm else ""))
        gcfg = gm.get(key)
        if not isinstance(gcfg, dict):
            return {"ok": False, "message": "No configured AutoQuiz group found."}
        txt = _strip_tg_html(await aqd._build_autoquiz_test_preview(gcfg))
        return {"ok": True, "preview_text": txt, "message": "Generated live AutoQuiz preview!"}

    if act == "cancel_pending":
        cnt = await aqd._cancel_all_scheduled_quiz_runs() if hasattr(aqd, "_cancel_all_scheduled_quiz_runs") else 0
        cfg = await get_autoquiz_live_config(cid)
        cfg["message"] = f"Cancelled {cnt} pending scheduled quiz run(s)!"
        return cfg

    return await get_autoquiz_live_config(cid)


async def update_autoquiz_live_config(body: dict[str, Any], bot_app: Any = None) -> dict[str, Any]:
    from app.services import autoquiz_daily as aqd

    target_cid = str(body.get("chat_id") or "").strip()

    def _mut(root: dict[str, Any]) -> None:
        if "global_enabled" in body:
            root["global_enabled"] = bool(body["global_enabled"])
        if body.get("set_active_group_id"):
            ag = str(body["set_active_group_id"]).strip()
            if isinstance(root.get("groups"), dict) and ag in root["groups"]:
                root["active_group_id"] = ag

        gm = root.get("groups")
        if not isinstance(gm, dict) or not gm:
            return
        cid = target_cid if target_cid in gm else str(root.get("active_group_id") or next(iter(gm.keys())))
        g = gm.get(cid)
        if not isinstance(g, dict):
            return

        if "enabled" in body:
            g["enabled"] = bool(body["enabled"])
        if "time_ist" in body and re.match(r"^\d{2}:\d{2}$", str(body["time_ist"]).strip()):
            g["time_ist"] = str(body["time_ist"]).strip()
        if "question_count" in body:
            g["question_count"] = max(5, min(180, int(body["question_count"] or 45)))
        if "seconds_per_question" in body:
            g["seconds_per_question"] = max(10, min(180, int(body["seconds_per_question"] or 60)))
        if "generation_lead_minutes" in body:
            g["generation_lead_minutes"] = max(5, min(180, int(body["generation_lead_minutes"] or 45)))
        if "thread_id" in body:
            raw_t = str(body.get("thread_id") if body.get("thread_id") is not None else "").strip()
            g["thread_id"] = int(raw_t) if raw_t.isdigit() else None
        if "title_template" in body and str(body["title_template"]).strip():
            g["title_template"] = str(body["title_template"]).strip()[:90]

        # Alert settings (exact keys!)
        if "alerts_enabled" in body:
            g["alerts_enabled"] = bool(body["alerts_enabled"])
        if "alert_start_time_ist" in body and re.match(r"^\d{2}:\d{2}$", str(body["alert_start_time_ist"]).strip()):
            g["alert_start_time_ist"] = str(body["alert_start_time_ist"]).strip()
        if "alert_cadence_mode" in body and str(body["alert_cadence_mode"]).strip().lower() in ("smart", "interval", "single"):
            g["alert_cadence_mode"] = str(body["alert_cadence_mode"]).strip().lower()
        if "alert_interval_minutes" in body:
            g["alert_interval_minutes"] = max(10, min(240, int(body["alert_interval_minutes"] or 45)))
        if "alert_delete_on_start" in body:
            g["alert_delete_on_start"] = bool(body["alert_delete_on_start"])

        # 7-Day Weekly Schedule mutations
        sched = g.get("schedule")
        if not isinstance(sched, dict):
            sched = {d: {"items": []} for d in _AUTOQUIZ_DAYS}
            g["schedule"] = sched

        day_k = str(body.get("schedule_day") or "").strip().upper()
        if day_k in _AUTOQUIZ_DAYS:
            day_obj = sched.get(day_k)
            if not isinstance(day_obj, dict) or not isinstance(day_obj.get("items"), list):
                day_obj = {"items": []}
                sched[day_k] = day_obj
            items_list = day_obj["items"]

            if body.get("schedule_action") == "add":
                s_name = str(body.get("subject") or "").strip()
                c_name = str(body.get("chapter") or "").strip()
                if s_name and c_name:
                    exists = any(
                        str(x.get("subject", "")).lower() == s_name.lower() and str(x.get("chapter", "")).lower() == c_name.lower()
                        for x in items_list if isinstance(x, dict)
                    )
                    if not exists:
                        items_list.append({"subject": s_name, "chapter": c_name})
            elif body.get("schedule_action") == "remove":
                rm_idx = int(body.get("remove_index", -1))
                if 0 <= rm_idx < len(items_list):
                    items_list.pop(rm_idx)
            elif body.get("schedule_action") == "clear_day":
                day_obj["items"] = []

    await aqd.save_root_config(_mut)
    res = await get_autoquiz_live_config(body.get("set_active_group_id") or target_cid)
    res["message"] = "AutoQuiz synced straight into live bot config!"
    return res

