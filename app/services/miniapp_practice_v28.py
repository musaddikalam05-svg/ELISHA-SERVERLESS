# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v31.0 — Complete Unified Practice Engine (NEET/JEE Home, Chapter Picker, Timers, Resume, Saved, Recent & Protected DM PDF)."""
from __future__ import annotations

from datetime import datetime
import json
import logging
from pathlib import Path
import random
import re
import sqlite3
from typing import Any
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

NEET_SUBJECT_ORDER = (
    "Physics",
    "Physical Chemistry",
    "Inorganic Chemistry",
    "Organic Chemistry",
    "Botany",
    "Zoology",
)
JEE_SUBJECT_ORDER = (
    "Physics",
    "Physical Chemistry",
    "Organic Chemistry",
    "Inorganic Chemistry",
    "Mathematics",
)
ALL_SUBJECT_ORDER = (
    "Physics",
    "Physical Chemistry",
    "Inorganic Chemistry",
    "Organic Chemistry",
    "Botany",
    "Zoology",
    "Mathematics",
)


def _now_ist() -> datetime:
    return datetime.now(IST)


def _now_iso() -> str:
    return _now_ist().isoformat(timespec="seconds")


def _table_exists(con: sqlite3.Connection, table: str) -> bool:
    try:
        return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())
    except Exception:
        return False


def _get_cols(con: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {str(r[1]) for r in con.execute(f"PRAGMA table_info({table})").fetchall()}
    except Exception:
        return set()


def _clean_text(text: str) -> str:
    s = str(text or "").strip()
    if not s:
        return s
    try:
        from app.services import ai_smart_guard_v27 as sg
        return sg.clean_math_latex(s)
    except Exception:
        return s


def _time_ago_label(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(str(iso_str).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        sec = max(0, int((_now_ist() - dt).total_seconds()))
        if sec < 60:
            return "just now"
        if sec < 3600:
            return f"{sec // 60} min ago"
        if sec < 86400:
            return f"{sec // 3600} h ago"
        return f"{sec // 86400} d ago"
    except Exception:
        return "recently"


def ensure_practice_v28_tables(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = db._connect_app()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS v28_practice_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                exam_track TEXT DEFAULT 'NEET',
                total_questions INTEGER NOT NULL,
                correct_count INTEGER DEFAULT 0,
                wrong_count INTEGER DEFAULT 0,
                skipped_count INTEGER DEFAULT 0,
                score INTEGER DEFAULT 0,
                max_score INTEGER DEFAULT 0,
                accuracy_pct REAL DEFAULT 0.0,
                time_taken_seconds INTEGER DEFAULT 0,
                timer_mode TEXT DEFAULT 'off',
                show_answers TEXT DEFAULT 'each',
                chapters_count INTEGER DEFAULT 0,
                title TEXT DEFAULT '',
                review_json TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_v28_prac_uid ON v28_practice_sessions(user_id, created_at);

            CREATE TABLE IF NOT EXISTS v31_saved_questions (
                user_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                subject TEXT DEFAULT '',
                chapter TEXT DEFAULT '',
                saved_at TEXT NOT NULL,
                PRIMARY KEY (user_id, question_id)
            );

            CREATE TABLE IF NOT EXISTS v31_paused_sessions (
                user_id INTEGER PRIMARY KEY,
                exam_track TEXT DEFAULT 'NEET',
                title TEXT DEFAULT 'Practice mix',
                answered_count INTEGER DEFAULT 0,
                total_questions INTEGER DEFAULT 0,
                state_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS v31_question_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                subject TEXT NOT NULL,
                chapter TEXT DEFAULT '',
                is_correct INTEGER NOT NULL,
                attempted_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_v31_att_uid ON v31_question_attempts(user_id, subject, chapter);
        """)
        # Safe column migration if upgrading from v28.0
        cols = _get_cols(con, "v28_practice_sessions")
        if "title" not in cols:
            con.execute("ALTER TABLE v28_practice_sessions ADD COLUMN title TEXT DEFAULT ''")
        if "review_json" not in cols:
            con.execute("ALTER TABLE v28_practice_sessions ADD COLUMN review_json TEXT DEFAULT ''")
        if own:
            con.commit()
    finally:
        if own:
            con.close()


def _normalize_subject_name(raw: str) -> str:
    s = str(raw or "").strip()
    low = s.lower()
    if "physical" in low and "chem" in low:
        return "Physical Chemistry"
    if "inorganic" in low and "chem" in low:
        return "Inorganic Chemistry"
    if "organic" in low and "chem" in low:
        return "Organic Chemistry"
    if "chem" in low:
        return "Physical Chemistry"
    if "physic" in low:
        return "Physics"
    if "botan" in low:
        return "Botany"
    if "zoolog" in low:
        return "Zoology"
    if "math" in low:
        return "Mathematics"
    return s or "Physics"


def _subject_sql_clause(norm_subj: str) -> str:
    low = norm_subj.lower()
    if low == "physics":
        return "(LOWER(COALESCE(subject,'')) LIKE '%physic%' AND LOWER(COALESCE(subject,'')) NOT LIKE '%chem%')"
    if low == "physical chemistry":
        return "(LOWER(COALESCE(subject,'')) LIKE '%physical%' AND LOWER(COALESCE(subject,'')) LIKE '%chem%' OR LOWER(TRIM(COALESCE(subject,''))) = 'chemistry')"
    if low == "inorganic chemistry":
        return "(LOWER(COALESCE(subject,'')) LIKE '%inorganic%')"
    if low == "organic chemistry":
        return "(LOWER(COALESCE(subject,'')) LIKE '%organic%' AND LOWER(COALESCE(subject,'')) NOT LIKE '%inorganic%')"
    if low == "botany":
        return "(LOWER(COALESCE(subject,'')) LIKE '%botan%')"
    if low == "zoology":
        return "(LOWER(COALESCE(subject,'')) LIKE '%zoolog%')"
    if low == "mathematics":
        return "(LOWER(COALESCE(subject,'')) LIKE '%math%')"
    return "LOWER(TRIM(COALESCE(subject,''))) = LOWER(?)"


def _extract_question_item(row: sqlite3.Row, saved_ids: set[int] | None = None) -> dict[str, Any]:
    r = dict(row)
    qid = int(r.get("id") or 0)
    subj = _normalize_subject_name(str(r.get("subject") or "Physics"))
    ch = str(r.get("chapter") or "General").strip()

    q_text = ""
    for k in ("question_text", "question", "text", "prompt"):
        if r.get(k):
            q_text = _clean_text(str(r[k]))
            break

    opts: list[str] = []
    for k in ("options_json", "options", "choices_json"):
        if r.get(k):
            try:
                p = json.loads(r[k]) if isinstance(r[k], str) else r[k]
                if isinstance(p, list) and len(p) >= 2:
                    opts = [_clean_text(str(x)) for x in p[:4]]
                    break
            except Exception:
                pass
    if not opts:
        for grp in (
            ("option_a", "option_b", "option_c", "option_d"),
            ("opt_a", "opt_b", "opt_c", "opt_d"),
            ("option1", "option2", "option3", "option4"),
            ("a", "b", "c", "d"),
        ):
            vals = [r.get(k) for k in grp]
            if sum(1 for v in vals if v is not None and str(v).strip()) >= 2:
                opts = [_clean_text(str(v or "")) for v in vals]
                break
    while len(opts) < 4:
        opts.append(f"Option {'ABCD'[len(opts)]}")

    c_idx = 0
    for k in ("correct_index", "correct_option", "correct_answer", "answer"):
        v = r.get(k)
        if v is None or str(v).strip() == "":
            continue
        sv = str(v).strip().upper().strip("()")
        if sv in ("A", "B", "C", "D"):
            c_idx = "ABCD".index(sv)
            break
        if sv in ("0", "1", "2", "3"):
            c_idx = int(sv)
            break
        if sv == "4":
            c_idx = 3
            break

    exp = ""
    for k in ("explanation", "solution", "rationale"):
        if r.get(k):
            exp = _clean_text(str(r[k]))
            break

    img = ""
    for k in ("image_url", "diagram_url", "img_url", "image", "media_url"):
        v = str(r.get(k) or "").strip()
        if v.startswith(("http", "/", "data:image")):
            img = v
            break

    return {
        "id": qid,
        "subject": subj,
        "chapter": ch,
        "text": q_text or "Question text unavailable.",
        "options": opts,
        "correct_index": c_idx,
        "explanation": exp,
        "image_url": img,
        "is_saved": bool(saved_ids and qid in saved_ids),
    }


def _get_user_saved_ids(con: sqlite3.Connection, user_id: int) -> set[int]:
    ensure_practice_v28_tables(con)
    ids = {
        int(r[0])
        for r in con.execute("SELECT question_id FROM v31_saved_questions WHERE user_id=?", (int(user_id),)).fetchall()
    }
    # Also include legacy bookmark tables if they exist
    for tbl in ("bookmarks", "saved_questions", "user_bookmarks"):
        if _table_exists(con, tbl):
            cols = _get_cols(con, tbl)
            ucol = "user_id" if "user_id" in cols else None
            qcol = "question_id" if "question_id" in cols else ("qid" if "qid" in cols else None)
            if ucol and qcol:
                try:
                    for r in con.execute(f"SELECT {qcol} FROM {tbl} WHERE {ucol}=?", (int(user_id),)).fetchall():
                        if str(r[0]).isdigit():
                            ids.add(int(r[0]))
                except Exception:
                    pass
    return ids


# ==============================================================================
# 1) UNIFIED PRACTICE HOME + CATALOG (Subject Stats, Chapter Accuracy, Advanced, NCERT Figures, Saved, Resume, Recent)
# ==============================================================================
def get_practice_catalog(user_id: int, track: str = "ALL") -> dict[str, Any]:
    tr = str(track or "NEET").strip().upper()
    order = NEET_SUBJECT_ORDER if tr == "NEET" else (JEE_SUBJECT_ORDER if tr == "JEE" else ALL_SUBJECT_ORDER)

    # Pull user's per-subject & per-chapter accuracy from v31_question_attempts (+ v26_math_attempts)
    subj_att: dict[str, list[int]] = {}  # subj -> [att, cor]
    ch_att: dict[tuple[str, str], list[int]] = {}
    acon = db._connect_app()
    try:
        ensure_practice_v28_tables(acon)
        for r in acon.execute(
            "SELECT subject, chapter, COUNT(*) AS att, COALESCE(SUM(is_correct), 0) AS cor "
            "FROM v31_question_attempts WHERE user_id=? GROUP BY subject, chapter",
            (int(user_id),),
        ).fetchall():
            ns = _normalize_subject_name(str(r["subject"] or ""))
            ck = str(r["chapter"] or "").strip().lower()
            att, cor = int(r["att"] or 0), int(r["cor"] or 0)
            s_arr = subj_att.setdefault(ns, [0, 0])
            s_arr[0] += att
            s_arr[1] += cor
            c_arr = ch_att.setdefault((ns, ck), [0, 0])
            c_arr[0] += att
            c_arr[1] += cor

        if _table_exists(acon, "v26_math_attempts"):
            for r in acon.execute(
                "SELECT chapter, COUNT(*) AS att, COALESCE(SUM(is_correct), 0) AS cor "
                "FROM v26_math_attempts WHERE user_id=? GROUP BY chapter",
                (int(user_id),),
            ).fetchall():
                ck = str(r["chapter"] or "").strip().lower()
                att, cor = int(r["att"] or 0), int(r["cor"] or 0)
                if ("Mathematics", ck) not in ch_att:
                    s_arr = subj_att.setdefault("Mathematics", [0, 0])
                    s_arr[0] += att
                    s_arr[1] += cor
                    ch_att[("Mathematics", ck)] = [att, cor]

        saved_ids = _get_user_saved_ids(acon, int(user_id))

        paused_row = acon.execute(
            "SELECT exam_track, title, answered_count, total_questions, updated_at FROM v31_paused_sessions WHERE user_id=?",
            (int(user_id),),
        ).fetchone()
        paused = None
        if paused_row:
            paused = {
                "exam_track": str(paused_row["exam_track"] or "NEET"),
                "title": str(paused_row["title"] or "Practice mix"),
                "answered_count": int(paused_row["answered_count"] or 0),
                "total_questions": int(paused_row["total_questions"] or 0),
                "time_ago": _time_ago_label(str(paused_row["updated_at"] or "")),
            }

        recent_rows = acon.execute(
            "SELECT id, exam_track, title, total_questions, correct_count, wrong_count, skipped_count, "
            "score, max_score, accuracy_pct, time_taken_seconds, chapters_count, created_at, "
            "CASE WHEN LENGTH(COALESCE(review_json,'')) > 5 THEN 1 ELSE 0 END AS has_review "
            "FROM v28_practice_sessions WHERE user_id=? ORDER BY id DESC LIMIT 8",
            (int(user_id),),
        ).fetchall()
        recent_sessions = []
        for rr in recent_rows:
            t_lbl = str(rr["title"] or "").strip() or (f"{rr['exam_track']} mix ({rr['chapters_count']} ch)" if rr["chapters_count"] else f"{rr['exam_track']} Practice")
            recent_sessions.append({
                "id": int(rr["id"]),
                "title": t_lbl,
                "exam_track": str(rr["exam_track"] or "NEET"),
                "score": int(rr["score"] or 0),
                "max_score": int(rr["max_score"] or 0),
                "correct_count": int(rr["correct_count"] or 0),
                "total_questions": int(rr["total_questions"] or 0),
                "accuracy_pct": float(rr["accuracy_pct"] or 0.0),
                "time_ago": _time_ago_label(str(rr["created_at"] or "")),
                "has_review": bool(rr["has_review"]),
            })
    finally:
        acon.close()

    qcon = db._connect_quiz_ro()
    if qcon is None or not _table_exists(qcon, "question_bank"):
        if qcon:
            qcon.close()
        return {
            "ok": True, "track": tr, "subjects": [], "total_chapters": 0, "total_questions": 0,
            "advanced_count": 0, "ncert_figures_count": 0, "saved_count": len(saved_ids),
            "paused_session": paused, "recent_sessions": recent_sessions,
        }

    try:
        qcols = _get_cols(qcon, "question_bank")
        rows = qcon.execute(
            "SELECT COALESCE(NULLIF(TRIM(subject),''), 'Physics') AS s, "
            "COALESCE(NULLIF(TRIM(chapter),''), 'General') AS ch, "
            "COUNT(*) AS cnt "
            "FROM question_bank GROUP BY s, ch ORDER BY cnt DESC, ch ASC"
        ).fetchall()

        # Count Advanced / Hard questions for this track
        track_filter = "LOWER(COALESCE(subject,'')) NOT LIKE '%math%'" if tr == "NEET" else (
            "LOWER(COALESCE(subject,'')) NOT LIKE '%botan%' AND LOWER(COALESCE(subject,'')) NOT LIKE '%zoolog%' AND LOWER(COALESCE(subject,'')) NOT LIKE '%bio%'"
            if tr == "JEE" else "1=1"
        )
        q_col = next((c for c in ("question_text", "question", "text", "prompt") if c in qcols), "question_text")
        if "difficulty" in qcols:
            adv_cnt = int(
                qcon.execute(
                    f"SELECT COUNT(*) FROM question_bank WHERE ({track_filter}) AND "
                    f"(LOWER(COALESCE(difficulty,'')) IN ('hard','advanced','tough','high') OR LENGTH(COALESCE({q_col},'')) > 170)"
                ).fetchone()[0]
                or 0
            )
        else:
            adv_cnt = int(
                qcon.execute(
                    f"SELECT COUNT(*) FROM question_bank WHERE ({track_filter}) AND LENGTH(COALESCE({q_col},'')) > 150"
                ).fetchone()[0]
                or 0
            )

        # Count NCERT diagram / image questions if image column exists
        img_col = next((c for c in ("image_url", "diagram_url", "img_url", "image", "media_url") if c in qcols), None)
        fig_cnt = 0
        if img_col:
            fig_cnt = int(
                qcon.execute(
                    f"SELECT COUNT(*) FROM question_bank WHERE ({track_filter}) AND {img_col} IS NOT NULL AND TRIM({img_col}) != ''"
                ).fetchone()[0]
                or 0
            )
    finally:
        qcon.close()

    by_subj: dict[str, dict[str, dict[str, Any]]] = {s: {} for s in order}
    for r in rows:
        raw_s = str(r["s"]).strip()
        norm_s = _normalize_subject_name(raw_s)
        if norm_s not in by_subj:
            continue
        ch_name = str(r["ch"]).strip()
        cnt = int(r["cnt"] or 0)
        key = ch_name.lower()
        if key not in by_subj[norm_s]:
            c_stat = ch_att.get((norm_s, key)) or [0, 0]
            by_subj[norm_s][key] = {
                "chapter": ch_name,
                "count": cnt,
                "attempted": c_stat[0],
                "accuracy": round((c_stat[1] / c_stat[0]) * 100) if c_stat[0] > 0 else None,
            }
        else:
            by_subj[norm_s][key]["count"] += cnt

    subjects_out: list[dict[str, Any]] = []
    tot_ch = 0
    tot_q = 0
    for s in order:
        ch_list = sorted(by_subj[s].values(), key=lambda x: (-x["count"], x["chapter"].lower()))
        s_q = sum(x["count"] for x in ch_list)
        if not ch_list:
            continue
        tot_ch += len(ch_list)
        tot_q += s_q
        s_stat = subj_att.get(s) or [0, 0]
        subjects_out.append({
            "subject": s,
            "total_questions": s_q,
            "total_chapters": len(ch_list),
            "attempted": s_stat[0],
            "accuracy_pct": round((s_stat[1] / s_stat[0]) * 100) if s_stat[0] > 0 else None,
            "chapters": ch_list,
        })

    return {
        "ok": True,
        "track": tr,
        "subjects": subjects_out,
        "total_chapters": tot_ch,
        "total_questions": tot_q,
        "advanced_count": adv_cnt,
        "ncert_figures_count": fig_cnt,
        "saved_count": len(saved_ids),
        "paused_session": paused,
        "recent_sessions": recent_sessions,
    }


# ==============================================================================
# 2) START CUSTOM / CHAPTER MIX OR SPECIAL PRACTICE MODE (Advanced / NCERT Figures / Saved)
# ==============================================================================
def start_custom_practice_set(
    user_id: int,
    *,
    selections: list[dict[str, str]],
    count: int = 20,
    track: str = "NEET",
) -> dict[str, Any]:
    req_count = max(1, min(200, int(count or 20)))
    if not selections:
        raise ValueError("Please select at least 1 chapter to practise.")

    acon = db._connect_app()
    try:
        saved_ids = _get_user_saved_ids(acon, int(user_id))
    finally:
        acon.close()

    qcon = db._connect_quiz_ro()
    if qcon is None or not _table_exists(qcon, "question_bank"):
        if qcon:
            qcon.close()
        raise ValueError("Question bank (quiz_bot.db) is unavailable.")

    try:
        subj_ch_map: dict[str, list[str]] = {}
        for sel in selections:
            s = _normalize_subject_name(str(sel.get("subject") or ""))
            ch = str(sel.get("chapter") or "").strip()
            if s and ch:
                subj_ch_map.setdefault(s, [])
                if ch.lower() not in [x.lower() for x in subj_ch_map[s]]:
                    subj_ch_map[s].append(ch)
        if not subj_ch_map:
            raise ValueError("No valid chapters selected.")

        per_subj_pool: list[list[dict[str, Any]]] = []
        seen_ids: set[int] = set()
        for subj, ch_list in subj_ch_map.items():
            s_clause = _subject_sql_clause(subj)
            chs_low = [c.lower() for c in ch_list]
            ph = ",".join("?" for _ in chs_low)
            params: list[Any] = []
            if "?" in s_clause:
                params.append(subj)
            params.extend(chs_low)
            params.append(req_count * 2 + 20)

            rows = qcon.execute(
                f"SELECT * FROM question_bank WHERE {s_clause} AND LOWER(TRIM(COALESCE(chapter,''))) IN ({ph}) "
                f"ORDER BY RANDOM() LIMIT ?",
                params,
            ).fetchall()

            bucket: list[dict[str, Any]] = []
            for row in rows:
                qid = int(row["id"])
                if qid not in seen_ids:
                    seen_ids.add(qid)
                    bucket.append(_extract_question_item(row, saved_ids))
            if bucket:
                per_subj_pool.append(bucket)

        if not per_subj_pool:
            raise ValueError("No questions found for the selected chapters.")

        picked: list[dict[str, Any]] = []
        idx = 0
        while len(picked) < req_count:
            progressed = False
            for b in per_subj_pool:
                if idx < len(b):
                    picked.append(b[idx])
                    progressed = True
                    if len(picked) >= req_count:
                        break
            if not progressed:
                break
            idx += 1

        random.shuffle(picked)
        subjs = list(subj_ch_map.keys())
        ch_tot = sum(len(v) for v in subj_ch_map.values())
        if len(subjs) == 1 and ch_tot == 1:
            session_title = subj_ch_map[subjs[0]][0]
        elif len(subjs) == 1:
            session_title = f"{subjs[0]} mix"
        else:
            session_title = f"{track} Custom mix"

        return {
            "ok": True,
            "title": session_title,
            "track": str(track or "NEET").upper(),
            "requested_count": req_count,
            "actual_count": len(picked),
            "chapters_count": ch_tot,
            "subjects": subjs,
            "questions": picked,
        }
    finally:
        qcon.close()


def start_special_practice_mode(
    user_id: int,
    *,
    mode: str,
    count: int = 20,
    track: str = "NEET",
) -> dict[str, Any]:
    m = str(mode or "").strip().lower()
    tr = str(track or "NEET").strip().upper()
    lim = max(1, min(100, int(count or 20)))

    acon = db._connect_app()
    try:
        saved_ids = _get_user_saved_ids(acon, int(user_id))
    finally:
        acon.close()

    qcon = db._connect_quiz_ro()
    if qcon is None or not _table_exists(qcon, "question_bank"):
        if qcon:
            qcon.close()
        raise ValueError("Question bank unavailable.")

    try:
        qcols = _get_cols(qcon, "question_bank")
        q_col = next((c for c in ("question_text", "question", "text", "prompt") if c in qcols), "question_text")
        track_filter = "LOWER(COALESCE(subject,'')) NOT LIKE '%math%'" if tr == "NEET" else (
            "LOWER(COALESCE(subject,'')) NOT LIKE '%botan%' AND LOWER(COALESCE(subject,'')) NOT LIKE '%zoolog%' AND LOWER(COALESCE(subject,'')) NOT LIKE '%bio%'"
            if tr == "JEE" else "1=1"
        )

        if m == "saved":
            if not saved_ids:
                raise ValueError("You have no saved questions yet. Tap the bookmark icon on any question to save it!")
            id_list = list(saved_ids)[:lim]
            ph = ",".join("?" for _ in id_list)
            rows = qcon.execute(f"SELECT * FROM question_bank WHERE id IN ({ph}) ORDER BY RANDOM()", id_list).fetchall()
            title = "Saved questions"
        elif m == "ncert_figures":
            img_col = next((c for c in ("image_url", "diagram_url", "img_url", "image", "media_url") if c in qcols), None)
            if not img_col:
                raise ValueError("No diagram/figure questions available yet.")
            rows = qcon.execute(
                f"SELECT * FROM question_bank WHERE ({track_filter}) AND {img_col} IS NOT NULL AND TRIM({img_col}) != '' ORDER BY RANDOM() LIMIT ?",
                (lim,),
            ).fetchall()
            title = "NCERT figures"
        elif m == "advanced":
            if "difficulty" in qcols:
                rows = qcon.execute(
                    f"SELECT * FROM question_bank WHERE ({track_filter}) AND "
                    f"(LOWER(COALESCE(difficulty,'')) IN ('hard','advanced','tough','high') OR LENGTH(COALESCE({q_col},'')) > 170) "
                    f"ORDER BY RANDOM() LIMIT ?",
                    (lim,),
                ).fetchall()
            else:
                rows = qcon.execute(
                    f"SELECT * FROM question_bank WHERE ({track_filter}) AND LENGTH(COALESCE({q_col},'')) > 150 ORDER BY RANDOM() LIMIT ?",
                    (lim,),
                ).fetchall()
            title = f"{tr} Advanced practice"
        else:
            raise ValueError(f"Unknown practice mode: {m}")

        qs = [_extract_question_item(r, saved_ids) for r in rows]
        if not qs:
            raise ValueError(f"No questions found for {title}.")
        return {
            "ok": True,
            "title": title,
            "track": tr,
            "requested_count": lim,
            "actual_count": len(qs),
            "chapters_count": len({q["chapter"] for q in qs}),
            "subjects": sorted({q["subject"] for q in qs}),
            "questions": qs,
        }
    finally:
        qcon.close()


# ==============================================================================
# 3) SAVE / BOOKMARK, FLAG TO QUARANTINE, PAUSE & RESUME, FINISH & RECENT REVIEW
# ==============================================================================
def toggle_saved_question(user_id: int, question_id: int, subject: str = "", chapter: str = "") -> dict[str, Any]:
    uid = int(user_id)
    qid = int(question_id or 0)
    if qid <= 0:
        raise ValueError("Invalid question_id.")
    con = db._connect_app()
    try:
        ensure_practice_v28_tables(con)
        exists = con.execute("SELECT 1 FROM v31_saved_questions WHERE user_id=? AND question_id=?", (uid, qid)).fetchone()
        if exists:
            con.execute("DELETE FROM v31_saved_questions WHERE user_id=? AND question_id=?", (uid, qid))
            saved = False
        else:
            con.execute(
                "INSERT INTO v31_saved_questions (user_id, question_id, subject, chapter, saved_at) VALUES (?, ?, ?, ?, ?)",
                (uid, qid, str(subject or "")[:60], str(chapter or "")[:100], _now_iso()),
            )
            saved = True
        con.commit()
        total = int(con.execute("SELECT COUNT(*) FROM v31_saved_questions WHERE user_id=?", (uid,)).fetchone()[0] or 0)
        return {"ok": True, "saved": saved, "saved_count": total}
    finally:
        con.close()


def flag_question_to_guard(
    user_id: int,
    question_id: int,
    reason: str = "Flagged by user during practice",
    *,
    details: str = "",
    username: str = "",
    first_name: str = "",
    is_owner: bool = False,
) -> dict[str, Any]:
    """Log user/owner report into question_reports, move broken Q to quarantine_question_bank for AI Auto-Edit, remove from live bank if broken/owner, & alert Owner."""
    qid = int(question_id or 0)
    if qid <= 0:
        raise ValueError("Invalid question_id.")
    clean_reason = str(reason or "Reported issue").strip()[:140]
    clean_details = str(details or "").strip()[:400]
    now = _now_iso()

    subj, chap, q_text = "Unknown", "General", ""
    removed_live = False
    quarantined = False

    # 1) Fetch question from quiz_bot.db & enqueue into quarantine_question_bank (remove from live bank if owner OR structurally broken!)
    q_path = getattr(db, "QUIZ_DB_PATH", None)
    if not q_path:
        q_path = Path(getattr(db, "ROOT_DIR", Path(__file__).resolve().parents[2])) / "quiz_bot.db"
    q_path = Path(q_path)
    if q_path.is_file():
        qcon = sqlite3.connect(str(q_path), timeout=20.0)
        qcon.row_factory = sqlite3.Row
        try:
            if _table_exists(qcon, "question_bank"):
                qcols = _get_cols(qcon, "question_bank")
                row = qcon.execute("SELECT * FROM question_bank WHERE id=?", (qid,)).fetchone()
                if row:
                    rd = dict(row)
                    subj = str(rd.get("subject") or "Mixed").strip()
                    chap = str(rd.get("chapter") or "General").strip()
                    q_text = str(rd.get("question_text") or rd.get("question") or "").strip()
                    opts = [
                        str(rd.get("option_a") or "").strip(),
                        str(rd.get("option_b") or "").strip(),
                        str(rd.get("option_c") or "").strip(),
                        str(rd.get("option_d") or "").strip(),
                    ]
                    corr = str(rd.get("correct_option") or "A").strip().upper()[:1] or "A"
                    exp = str(rd.get("explanation") or "").strip()

                    # Check if structurally broken (e.g. missing Column II)
                    struct_broken = False
                    try:
                        from app.services import quarantine_zero_error_gate as qg
                        qg.ensure_gate_tables(qcon)
                        ok_m, _ = qg.check_match_question_complete(q_text, opts)
                        struct_broken = not ok_m
                    except Exception:
                        pass

                    full_reason = f"user_report: {clean_reason}" + (f" ({clean_details})" if clean_details else "")
                    with qcon:
                        # Avoid duplicate pending quarantine rows for same orig_question_id
                        dup = qcon.execute(
                            "SELECT id FROM quarantine_question_bank WHERE orig_question_id=? AND status='quarantined' LIMIT 1",
                            (qid,),
                        ).fetchone()
                        if dup:
                            qcon.execute(
                                "UPDATE quarantine_question_bank SET failure_reason=?, verifier_notes=?, heal_attempts=0, updated_at=? WHERE id=?",
                                (full_reason[:260], f"Reported by user #{user_id}", now, int(dup[0])),
                            )
                        else:
                            qcon.execute(
                                """
                                INSERT INTO quarantine_question_bank (
                                    orig_question_id, subject, chapter, question_text, options_json,
                                    correct_option, explanation, raw_row_json, failure_reason,
                                    verifier_notes, status, heal_attempts, promoted_question_id, created_at, updated_at
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'quarantined', 0, 0, ?, ?)
                                """,
                                (
                                    qid, subj, chap, q_text,
                                    json.dumps(opts, ensure_ascii=False),
                                    corr, exp, json.dumps(rd, ensure_ascii=False, default=str),
                                    full_reason[:260], f"Reported by user #{user_id}", now, now,
                                ),
                            )
                        quarantined = True
                        if is_owner or struct_broken:
                            qcon.execute("DELETE FROM question_bank WHERE id=?", (qid,))
                            removed_live = True
        except Exception as exc:
            logger.warning("flag_question_to_guard quiz_bot.db error: %s", exc)
        finally:
            qcon.close()

    # 2) Save into data/elisha_miniapp_pro.db -> question_reports (so it shows up in Owner Studio Reports!)
    acon = db._connect_app()
    try:
        if _table_exists(acon, "question_reports"):
            rcols = _get_cols(acon, "question_reports")
            ins: dict[str, Any] = {}
            if "user_id" in rcols: ins["user_id"] = int(user_id)
            if "username" in rcols: ins["username"] = str(username or "")[:60]
            if "first_name" in rcols: ins["first_name"] = str(first_name or "Scholar")[:60]
            if "question_id" in rcols: ins["question_id"] = qid
            if "subject" in rcols: ins["subject"] = subj[:60]
            if "chapter" in rcols: ins["chapter"] = chap[:100]
            if "question_text" in rcols: ins["question_text"] = q_text[:400]
            if "reason" in rcols: ins["reason"] = clean_reason
            if "details" in rcols: ins["details"] = clean_details
            if "status" in rcols: ins["status"] = "open"
            if "created_at" in rcols: ins["created_at"] = now
            if ins:
                kl = list(ins.keys())
                ph = ",".join("?" for _ in kl)
                acon.execute(f"INSERT INTO question_reports ({', '.join(kl)}) VALUES ({ph})", [ins[k] for k in kl])
                acon.commit()
    except Exception as exc:
        logger.debug("question_reports insert skipped: %s", exc)
    finally:
        acon.close()

    # 3) Send concise Telegram DM alert to Owner (non-blocking best-effort)
    try:
        from app.services.miniapp_autopay_v24 import notify_owner_telegram
        esc = lambda x: str(x or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        badge = "🗑️ Pulled from Live Bank -> Auto-Edit Queue" if removed_live else "🛡️ Queued for AI Re-Verify & Auto-Edit"
        notify_owner_telegram(
            f"🚩 <b>QUESTION REPORTED (Q#{qid})</b>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"📚 <b>{esc(subj)}</b> · {esc(chap)}\n"
            f"👤 <b>By:</b> {esc(first_name or f'User {user_id}')} (<code>{user_id}</code>)\n"
            f"⚠️ <b>Reason:</b> {esc(clean_reason)}\n"
            + (f"📝 <b>Note:</b> {esc(clean_details)}\n" if clean_details else "")
            + f"💬 <i>{esc(q_text[:180])}</i>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"{badge}"
        )
    except Exception:
        pass

    msg = (
        "Reported & removed from live bank! Turbo AI Gate will auto-edit & double-verify it."
        if removed_live
        else "Reported! Queued for AI Auto-Edit & Owner has been notified."
    )
    return {
        "ok": True,
        "flagged": True,
        "quarantined": quarantined,
        "removed_live": removed_live,
        "message": msg,
    }

def save_paused_practice_session(user_id: int, state_payload: dict[str, Any]) -> dict[str, Any]:
    uid = int(user_id)
    title = str(state_payload.get("title") or "Practice mix")[:120]
    track = str(state_payload.get("track") or "NEET")[:12]
    answered = int(state_payload.get("answered_count") or 0)
    total_q = int(state_payload.get("total_questions") or len(state_payload.get("questions") or []))
    now = _now_iso()

    con = db._connect_app()
    try:
        ensure_practice_v28_tables(con)
        con.execute(
            """
            INSERT INTO v31_paused_sessions (user_id, exam_track, title, answered_count, total_questions, state_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                exam_track=excluded.exam_track,
                title=excluded.title,
                answered_count=excluded.answered_count,
                total_questions=excluded.total_questions,
                state_json=excluded.state_json,
                updated_at=excluded.updated_at
            """,
            (uid, track, title, answered, total_q, json.dumps(state_payload, ensure_ascii=False), now),
        )
        con.commit()
        return {"ok": True, "saved": True}
    finally:
        con.close()


def load_paused_practice_session(user_id: int) -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_practice_v28_tables(con)
        row = con.execute("SELECT state_json FROM v31_paused_sessions WHERE user_id=?", (int(user_id),)).fetchone()
        if not row or not row["state_json"]:
            raise ValueError("No paused practice session found.")
        return {"ok": True, "state": json.loads(row["state_json"])}
    finally:
        con.close()


def finish_practice_session(
    user_id: int,
    *,
    title: str = "",
    exam_track: str = "NEET",
    total_questions: int = 0,
    correct_count: int = 0,
    wrong_count: int = 0,
    skipped_count: int = 0,
    time_taken_seconds: int = 0,
    timer_mode: str = "off",
    show_answers: str = "each",
    chapters_count: int = 0,
    review_items: list[dict[str, Any]] | None = None,
    math_answers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    tot = max(1, int(total_questions or 0))
    cor = max(0, int(correct_count or 0))
    wrg = max(0, int(wrong_count or 0))
    skp = max(0, int(skipped_count or 0))
    score = cor * 4 - wrg
    max_score = tot * 4
    att = cor + wrg
    acc = round((cor / att) * 100.0, 1) if att > 0 else 0.0
    now = _now_iso()
    clean_title = str(title or f"{exam_track} Practice")[:120]

    con = db._connect_app()
    try:
        ensure_practice_v28_tables(con)
        rev_json = json.dumps(review_items or [], ensure_ascii=False) if review_items else ""
        cur = con.execute(
            """
            INSERT INTO v28_practice_sessions (
                user_id, exam_track, total_questions, correct_count, wrong_count, skipped_count,
                score, max_score, accuracy_pct, time_taken_seconds, timer_mode, show_answers,
                chapters_count, title, review_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(user_id), str(exam_track or "NEET")[:12], tot, cor, wrg, skp,
                score, max_score, acc, max(0, int(time_taken_seconds or 0)),
                str(timer_mode or "off")[:20], str(show_answers or "each")[:20],
                max(0, int(chapters_count or 0)), clean_title, rev_json, now,
            ),
        )
        sid = int(cur.lastrowid)

        # Clear paused session upon completion
        con.execute("DELETE FROM v31_paused_sessions WHERE user_id=?", (int(user_id),))

        # Record per-question attempts across ALL subjects so Subject & Chapter accuracy bars stay live!
        if review_items:
            for it in review_items:
                st = str(it.get("status") or "").lower()
                if st in ("right", "correct", "wrong", "incorrect"):
                    con.execute(
                        "INSERT INTO v31_question_attempts (user_id, question_id, subject, chapter, is_correct, attempted_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (
                            int(user_id),
                            int(it.get("id") or 0),
                            _normalize_subject_name(str(it.get("subject") or "Physics")),
                            str(it.get("chapter") or "")[:100],
                            1 if st in ("right", "correct") else 0,
                            now,
                        ),
                    )

        if math_answers and _table_exists(con, "v26_math_attempts"):
            for ma in math_answers:
                con.execute(
                    "INSERT INTO v26_math_attempts (user_id, question_id, chapter, is_correct, attempted_at) VALUES (?, ?, ?, ?, ?)",
                    (int(user_id), int(ma.get("question_id") or 0), str(ma.get("chapter") or "")[:100], 1 if ma.get("is_correct") else 0, now),
                )
        con.commit()
        return {"ok": True, "session_id": sid, "score": score, "max_score": max_score, "accuracy_pct": acc}
    finally:
        con.close()


def get_recent_session_detail(user_id: int, session_id: int) -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_practice_v28_tables(con)
        row = con.execute(
            "SELECT * FROM v28_practice_sessions WHERE id=? AND user_id=?",
            (int(session_id), int(user_id)),
        ).fetchone()
        if not row:
            raise ValueError("Practice session not found.")
        d = dict(row)
        d["review_items"] = json.loads(d["review_json"]) if d.get("review_json") else []
        d.pop("review_json", None)
        return {"ok": True, "session": d}
    finally:
        con.close()
