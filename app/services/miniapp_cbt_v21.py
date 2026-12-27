# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v21.1 — Authentic NTA NEET CBT Engine + Owner Test Lock/Unlock & Pricing Studio."""
from __future__ import annotations

from datetime import datetime
import json
import logging
import sqlite3
from typing import Any
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

NTA_SUBJECTS = ("Physics", "Chemistry", "Botany", "Zoology", "Mathematics")


def _now_ist() -> datetime:
    return datetime.now(IST)


def _now_iso() -> str:
    return _now_ist().isoformat(timespec="seconds")


def _get_table_columns(con: sqlite3.Connection, table: str) -> list[str]:
    try:
        return [str(r[1]) for r in con.execute(f"PRAGMA table_info({table})").fetchall()]
    except Exception:
        return []


def _table_exists(con: sqlite3.Connection, table: str) -> bool:
    try:
        return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())
    except Exception:
        return False


def _list_tables(con: sqlite3.Connection) -> list[str]:
    try:
        return [str(r[0]) for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    except Exception:
        return []


def ensure_cbt_tables(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = db._connect_app()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS v21_cbt_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                test_id TEXT NOT NULL,
                test_title TEXT NOT NULL,
                batch TEXT DEFAULT '',
                status TEXT DEFAULT 'in_progress',
                language TEXT DEFAULT 'English',
                total_questions INTEGER NOT NULL,
                duration_minutes INTEGER NOT NULL,
                max_marks INTEGER NOT NULL,
                started_at TEXT NOT NULL,
                submitted_at TEXT DEFAULT '',
                time_taken_seconds INTEGER DEFAULT 0,
                remaining_seconds INTEGER DEFAULT 0,
                current_index INTEGER DEFAULT 0,
                questions_json TEXT NOT NULL,
                responses_json TEXT DEFAULT '{}',
                statuses_json TEXT DEFAULT '{}',
                result_json TEXT DEFAULT '',
                obtained_marks INTEGER DEFAULT 0,
                accuracy_pct REAL DEFAULT 0.0,
                xp_earned INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_v21_cbt_user_test ON v21_cbt_attempts(user_id, test_id, status);

            CREATE TABLE IF NOT EXISTS v21_test_access_config (
                test_id TEXT PRIMARY KEY,
                is_locked INTEGER DEFAULT 0,
                price_inr INTEGER DEFAULT 0,
                price_stars INTEGER DEFAULT 0,
                allow_pass INTEGER DEFAULT 0,
                updated_by INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS v21_user_test_unlocks (
                user_id INTEGER NOT NULL,
                test_id TEXT NOT NULL,
                source TEXT DEFAULT 'purchase',
                unlocked_at TEXT NOT NULL,
                PRIMARY KEY (user_id, test_id)
            );
        """)
        if own:
            con.commit()
    finally:
        if own:
            con.close()


def _map_subject_to_nta(raw_subject: str) -> str:
    low = str(raw_subject or "").strip().lower()
    if "physic" in low and "chem" not in low:
        return "Physics"
    if "chem" in low or "organic" in low or "inorganic" in low:
        return "Chemistry"
    if "math" in low:
        return "Mathematics"
    if "zoolog" in low:
        return "Zoology"
    if "botan" in low or "bio" in low:
        return "Botany"
    return "Physics"


def _parse_correct_index(raw_ans: Any, options: list[str]) -> tuple[int | None, str]:
    if raw_ans is None:
        return (0, "A")
    s = str(raw_ans).strip()
    if not s:
        return (0, "A")
    su = s.upper()
    letter_map = {"A": 0, "B": 1, "C": 2, "D": 3, "(A)": 0, "(B)": 1, "(C)": 2, "(D)": 3}
    if su in letter_map:
        idx = letter_map[su]
        return (idx, "ABCD"[idx])
    if su in ("0", "1", "2", "3"):
        iv = int(su)
        return (iv, "ABCD"[iv])
    if su == "4":
        return (3, "D")
    for i, opt in enumerate(options):
        if str(opt).strip().lower() == s.lower():
            return (i, "ABCD"[i])
    return (0, s)


def _extract_question_row(r: dict[str, Any], sec_override: str | None = None) -> dict[str, Any]:
    qid = int(r.get("id") or r.get("qid") or 0)
    raw_subj = str(r.get("subject") or sec_override or "Physics").strip()
    section = sec_override if sec_override in NTA_SUBJECTS else _map_subject_to_nta(raw_subj)
    chapter = str(r.get("chapter") or "").strip()

    q_text = ""
    for k in ("question_text", "question", "text", "prompt", "stem"):
        if r.get(k):
            q_text = str(r[k]).strip()
            break

    options: list[str] = []
    for k in ("options_json", "options", "choices_json", "choices"):
        raw_o = r.get(k)
        if raw_o:
            try:
                parsed = json.loads(raw_o) if isinstance(raw_o, str) else raw_o
                if isinstance(parsed, list) and len(parsed) >= 2:
                    options = [str(x).strip() for x in parsed[:4]]
                    break
                if isinstance(parsed, dict):
                    opts = [parsed.get(ch) or parsed.get(ch.lower()) for ch in ("A", "B", "C", "D")]
                    if any(opts):
                        options = [str(x or "").strip() for x in opts]
                        break
            except Exception:
                pass

    if not options:
        for group in (
            ("option_a", "option_b", "option_c", "option_d"),
            ("opt_a", "opt_b", "opt_c", "opt_d"),
            ("option1", "option2", "option3", "option4"),
            ("opt1", "opt2", "opt3", "opt4"),
            ("a", "b", "c", "d"),
        ):
            vals = [r.get(k) for k in group]
            if sum(1 for v in vals if v is not None and str(v).strip() != "") >= 2:
                options = [str(v or "").strip() for v in vals]
                break

    raw_type = str(r.get("question_type") or r.get("q_type") or r.get("type") or "").strip().lower()
    is_numerical = any(k in raw_type for k in ("num", "int", "fill")) or (
        len(options) < 2 and bool(r.get("numerical_answer") or r.get("integer_answer"))
    )

    raw_correct = None
    for k in ("correct_option", "correct_index", "correct_answer", "answer", "ans", "numerical_answer", "integer_answer"):
        if r.get(k) is not None and str(r.get(k)).strip() != "":
            raw_correct = r.get(k)
            break

    if is_numerical:
        q_type = "Numerical"
        correct_idx = None
        correct_val = str(raw_correct or "0").strip()
        options = []
    else:
        q_type = "Single"
        while len(options) < 4:
            options.append(f"Option {'ABCD'[len(options)]}")
        correct_idx, correct_val = _parse_correct_index(raw_correct, options)

    explanation = ""
    for k in ("explanation", "solution", "rationale", "hint"):
        if r.get(k):
            explanation = str(r[k]).strip()
            break

    image_url = ""
    for k in ("image_url", "diagram_url", "img_url", "image", "diagram", "media_url"):
        if r.get(k):
            val = str(r[k]).strip()
            if val and (val.startswith("http") or val.startswith("/") or val.startswith("data:image")):
                image_url = val
                break

    return {
        "id": qid,
        "section": section,
        "subject": raw_subj or section,
        "chapter": chapter,
        "type": q_type,
        "marks_pos": 4,
        "marks_neg": 1,
        "text": q_text or "Question text unavailable.",
        "image_url": image_url,
        "options": options,
        "correct_index": correct_idx,
        "correct_value": correct_val,
        "explanation": explanation,
    }


# ==============================================================================
# OWNER LOCK / UNLOCK & PRICE ENGINE
# ==============================================================================
def _get_effective_test_access(
    con: sqlite3.Connection,
    test_row: dict[str, Any],
    cfg_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    tid = str(test_row.get("id") or "")
    cfg = cfg_map.get(tid)
    if cfg:
        is_locked = bool(int(cfg.get("is_locked") or 0))
        p_inr = max(0, int(cfg.get("price_inr") or 0))
        p_str = max(0, int(cfg.get("price_stars") or 0))
        allow_pass = bool(int(cfg.get("allow_pass") or 0))
    else:
        p_inr = max(0, int(test_row.get("price_inr") or 0))
        p_str = max(0, int(test_row.get("price_stars") or 0))
        # Default: Unlocked unless Owner explicitly locked it OR it has an explicit price > 0!
        raw_locked = test_row.get("is_locked")
        if raw_locked is not None:
            is_locked = bool(int(raw_locked or 0)) or p_inr > 0 or p_str > 0
        else:
            is_locked = (p_inr > 0 or p_str > 0)
        allow_pass = False

    return {
        "is_locked": is_locked,
        "price_inr": p_inr,
        "price_stars": p_str,
        "allow_pass": allow_pass,
    }


def _user_unlocked_test_ids(con: sqlite3.Connection, user_id: int) -> set[str]:
    unlocked: set[str] = set()
    try:
        for r in con.execute("SELECT test_id FROM v21_user_test_unlocks WHERE user_id=?", (int(user_id),)).fetchall():
            unlocked.add(str(r[0]))
    except Exception:
        pass

    # Also inspect any legacy test purchase/unlock tables
    for t in _list_tables(con):
        tl = t.lower()
        if tl.startswith("v21_"):
            continue
        if any(k in tl for k in ("test_unlock", "mock_unlock", "user_test", "entitlement", "purchase")):
            cols = {c.lower(): c for c in _get_table_columns(con, t)}
            ucol = next((cols[k] for k in ("user_id", "uid") if k in cols), None)
            tcol = next((cols[k] for k in ("test_id", "item_id", "target_id") if k in cols), None)
            if ucol and tcol:
                try:
                    for ur in con.execute(f"SELECT {tcol} FROM {t} WHERE {ucol}=?", (int(user_id),)).fetchall():
                        unlocked.add(str(ur[0]))
                except Exception:
                    pass
    return unlocked


def _user_has_active_pass(con: sqlite3.Connection, user_id: int) -> bool:
    """Check if user holds an active Practice / Test Pass across miniapp_db + legacy tables."""
    try:
        if db.is_owner_id(int(user_id)) or db.is_user_pass_active(db.ensure_user(int(user_id))):
            return True
    except Exception:
        pass
    now_iso = _now_iso()
    for t in ("users", "miniapp_users", "user_passes", "subscriptions", "entitlements"):
        if not _table_exists(con, t):
            continue
        cols = {c.lower(): c for c in _get_table_columns(con, t)}
        ucol = next((cols[k] for k in ("user_id", "uid", "id") if k in cols), None)
        if not ucol:
            continue
        exp_col = next((cols[k] for k in ("pass_expires_at", "pro_expires_at", "expires_at", "valid_until") if k in cols), None)
        flag_col = next((cols[k] for k in ("has_pass", "is_pro", "pro_active", "pass_active") if k in cols), None)
        try:
            row = con.execute(f"SELECT * FROM {t} WHERE {ucol}=? ORDER BY rowid DESC LIMIT 1", (int(user_id),)).fetchone()
            if not row:
                continue
            d = dict(row)
            if exp_col and str(d.get(exp_col) or "") > now_iso:
                return True
            if flag_col and int(d.get(flag_col) or 0) == 1:
                return True
        except Exception:
            pass
    return False


def get_owner_tests_access_list() -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_cbt_tables(con)
        if not _table_exists(con, "mock_tests"):
            return {"ok": True, "tests": []}
        rows = [dict(r) for r in con.execute("SELECT * FROM mock_tests ORDER BY id ASC").fetchall()]
        cfg_map = {str(r["test_id"]): dict(r) for r in con.execute("SELECT * FROM v21_test_access_config").fetchall()}
        out = []
        for idx, r in enumerate(rows):
            tid = str(r.get("id") or "")
            acc = _get_effective_test_access(con, r, cfg_map)
            tot_q = int(r.get("total_questions") or 180)
            max_m = int(r.get("max_marks") or (tot_q * 4))
            dur_m = int(r.get("duration_minutes") or 180)
            out.append({
                "id": tid,
                "title": str(r.get("title") or f"Mock Test {idx + 1}").strip(),
                "total_questions": tot_q,
                "max_marks": max_m,
                "duration_minutes": dur_m,
                "is_locked": acc["is_locked"],
                "price_inr": acc["price_inr"],
                "price_stars": acc["price_stars"],
                "allow_pass": acc["allow_pass"],
            })
        return {"ok": True, "tests": out}
    finally:
        con.close()


def save_owner_test_access(
    owner_id: int,
    test_id: str,
    *,
    is_locked: bool,
    price_inr: int = 0,
    price_stars: int = 0,
    allow_pass: bool = False,
) -> dict[str, Any]:
    tid = str(test_id or "").strip()
    if not tid:
        raise ValueError("test_id is required.")
    p_inr = max(0, int(price_inr or 0))
    p_str = max(0, int(price_stars or 0))
    locked_int = 1 if (bool(is_locked) or p_inr > 0 or p_str > 0) else 0
    # If explicitly unlocking to Free, reset price to 0 only when caller passed is_locked=False & price=0
    if not bool(is_locked) and p_inr == 0 and p_str == 0:
        locked_int = 0
    allow_pass_int = 1 if bool(allow_pass) else 0
    now = _now_iso()

    con = db._connect_app()
    try:
        ensure_cbt_tables(con)
        if _table_exists(con, "mock_tests"):
            row = con.execute("SELECT * FROM mock_tests WHERE CAST(id AS TEXT)=?", (tid,)).fetchone()
            if not row:
                row = con.execute("SELECT * FROM mock_tests WHERE LOWER(TRIM(title))=?", (tid.lower(),)).fetchone()
            if not row:
                raise ValueError(f"Mock test '{tid}' not found.")
            tid = str(row["id"])

            # Mirror columns onto mock_tests if those columns exist
            mcols = set(_get_table_columns(con, "mock_tests"))
            sets = []
            params: list[Any] = []
            if "is_locked" in mcols:
                sets.append("is_locked=?"); params.append(locked_int)
            if "is_free" in mcols:
                sets.append("is_free=?"); params.append(0 if locked_int else 1)
            if "price_inr" in mcols:
                sets.append("price_inr=?"); params.append(p_inr)
            if "price_stars" in mcols:
                sets.append("price_stars=?"); params.append(p_str)
            if sets:
                params.append(row["id"])
                con.execute(f"UPDATE mock_tests SET {', '.join(sets)} WHERE id=?", params)

        con.execute(
            """
            INSERT INTO v21_test_access_config (test_id, is_locked, price_inr, price_stars, allow_pass, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(test_id) DO UPDATE SET
                is_locked=excluded.is_locked,
                price_inr=excluded.price_inr,
                price_stars=excluded.price_stars,
                allow_pass=excluded.allow_pass,
                updated_by=excluded.updated_by,
                updated_at=excluded.updated_at
            """,
            (tid, locked_int, p_inr, p_str, allow_pass_int, int(owner_id), now),
        )
        con.commit()
        try:
            import sync_state as _ss63
            _ss63.request_instant_sync("mock_test_access_v63")
        except Exception:
            pass
        return {
            "ok": True,
            "config": {
                "test_id": tid,
                "is_locked": bool(locked_int),
                "price_inr": p_inr,
                "price_stars": p_str,
                "allow_pass": bool(allow_pass_int),
            },
        }
    finally:
        con.close()


# ==============================================================================
# QUESTION LOADER (Balanced 4-section NTA paper)
# ==============================================================================
def _load_questions_for_test(con: sqlite3.Connection, test_row: dict[str, Any]) -> list[dict[str, Any]]:
    total_q = max(4, int(test_row.get("total_questions") or 180))
    tid = str(test_row.get("id") or "")

    qcon = db._connect_quiz_ro()
    if qcon is None or not _table_exists(qcon, "question_bank"):
        if qcon:
            qcon.close()
        raise ValueError("Question bank (quiz_bot.db) is currently unavailable.")

    try:
        fixed_ids: list[int] = []
        if _table_exists(con, "v22_auto_test_papers"):
            v22r = con.execute("SELECT question_ids_json FROM v22_auto_test_papers WHERE test_id=?", (tid,)).fetchone()
            if v22r and v22r[0]:
                try:
                    arr = json.loads(v22r[0])
                    if isinstance(arr, list) and arr:
                        fixed_ids = [int(x) for x in arr if str(x).isdigit()]
                except Exception:
                    pass
        if not fixed_ids:
            for col in ("question_ids_json", "questions_json", "qids_json"):
                raw = test_row.get(col)
                if raw:
                    try:
                        arr = json.loads(raw) if isinstance(raw, str) else raw
                        if isinstance(arr, list) and arr:
                            for item in arr:
                                if isinstance(item, dict) and item.get("id"):
                                    fixed_ids.append(int(item["id"]))
                                elif str(item).isdigit():
                                    fixed_ids.append(int(item))
                            if fixed_ids:
                                break
                    except Exception:
                        pass

        if fixed_ids:
            ph = ",".join("?" for _ in fixed_ids)
            rows = [dict(x) for x in qcon.execute(f"SELECT * FROM question_bank WHERE id IN ({ph})", fixed_ids).fetchall()]
            by_id = {int(x["id"]): x for x in rows}
            ordered = [_extract_question_row(by_id[i]) for i in fixed_ids if i in by_id]
            if ordered:
                by_sec: dict[str, list[dict[str, Any]]] = {s: [] for s in NTA_SUBJECTS}
                for q in ordered:
                    by_sec.setdefault(q["section"], []).append(q)
                final_q = []
                for s in NTA_SUBJECTS:
                    final_q.extend(by_sec[s])
                for i, q in enumerate(final_q[:total_q], start=1):
                    q["qno"] = i
                return final_q[:total_q]

        syllabus_chapters: dict[str, list[str]] = {s: [] for s in NTA_SUBJECTS}
        if _table_exists(con, "mock_test_syllabus"):
            srow = con.execute("SELECT syllabus_json FROM mock_test_syllabus WHERE test_id=?", (tid,)).fetchone()
            if srow and srow[0]:
                try:
                    sobj = json.loads(srow[0])
                    if isinstance(sobj, dict):
                        for s in NTA_SUBJECTS:
                            for ch in (sobj.get(s) or []):
                                cname = ch.get("chapter") if isinstance(ch, dict) else str(ch)
                                if cname and str(cname).strip():
                                    syllabus_chapters[s].append(str(cname).strip().lower())
                except Exception:
                    pass

        is_jee_test = bool(syllabus_chapters.get("Mathematics")) or ("jee" in str(test_row.get("title") or "").lower()) or ("math" in str(test_row.get("title") or "").lower())
        active_secs = ("Physics", "Chemistry", "Mathematics") if is_jee_test else ("Physics", "Chemistry", "Botany", "Zoology")
        base_per_sec = total_q // len(active_secs)
        rem = total_q % len(active_secs)
        quotas = {s: (base_per_sec + (1 if active_secs.index(s) < rem else 0)) if s in active_secs else 0 for s in NTA_SUBJECTS}

        section_sql_filters = {
            "Physics": "LOWER(COALESCE(subject,'')) LIKE '%physic%' AND LOWER(COALESCE(subject,'')) NOT LIKE '%chem%'",
            "Chemistry": "(LOWER(COALESCE(subject,'')) LIKE '%chem%' OR LOWER(COALESCE(subject,'')) LIKE '%organic%')",
            "Botany": "LOWER(COALESCE(subject,'')) LIKE '%botan%'",
            "Zoology": "LOWER(COALESCE(subject,'')) LIKE '%zoolog%'",
            "Mathematics": "LOWER(COALESCE(subject,'')) LIKE '%math%'",
        }

        picked_ids: set[int] = set()
        final_questions: list[dict[str, Any]] = []

        for sec in NTA_SUBJECTS:
            need = quotas[sec]
            sec_picked: list[dict[str, Any]] = []
            where_s = section_sql_filters[sec]

            chs = syllabus_chapters.get(sec) or []
            if chs:
                ph = ",".join("?" for _ in chs)
                c_rows = qcon.execute(
                    f"SELECT * FROM question_bank WHERE ({where_s}) AND LOWER(TRIM(COALESCE(chapter,''))) IN ({ph}) "
                    f"ORDER BY RANDOM() LIMIT ?",
                    [*chs, need * 2],
                ).fetchall()
                for row in c_rows:
                    d = dict(row)
                    qid = int(d.get("id") or 0)
                    if qid and qid not in picked_ids:
                        picked_ids.add(qid)
                        sec_picked.append(_extract_question_row(d, sec_override=sec))
                        if len(sec_picked) >= need:
                            break

            if len(sec_picked) < need:
                still = need - len(sec_picked)
                s_rows = qcon.execute(
                    f"SELECT * FROM question_bank WHERE ({where_s}) ORDER BY RANDOM() LIMIT ?",
                    (still * 2 + 20,),
                ).fetchall()
                for row in s_rows:
                    d = dict(row)
                    qid = int(d.get("id") or 0)
                    if qid and qid not in picked_ids:
                        picked_ids.add(qid)
                        sec_picked.append(_extract_question_row(d, sec_override=sec))
                        if len(sec_picked) >= need:
                            break

            if len(sec_picked) < need and sec in ("Botany", "Zoology"):
                still = need - len(sec_picked)
                b_rows = qcon.execute(
                    "SELECT * FROM question_bank WHERE LOWER(COALESCE(subject,'')) LIKE '%bio%' ORDER BY RANDOM() LIMIT ?",
                    (still * 2 + 20,),
                ).fetchall()
                for row in b_rows:
                    d = dict(row)
                    qid = int(d.get("id") or 0)
                    if qid and qid not in picked_ids:
                        picked_ids.add(qid)
                        sec_picked.append(_extract_question_row(d, sec_override=sec))
                        if len(sec_picked) >= need:
                            break

            final_questions.extend(sec_picked)

        if len(final_questions) < total_q:
            missing = total_q - len(final_questions)
            g_rows = qcon.execute("SELECT * FROM question_bank ORDER BY RANDOM() LIMIT ?", (missing * 2 + 30,)).fetchall()
            for row in g_rows:
                d = dict(row)
                qid = int(d.get("id") or 0)
                if qid and qid not in picked_ids:
                    picked_ids.add(qid)
                    final_questions.append(_extract_question_row(d))
                    if len(final_questions) >= total_q:
                        break

        if not final_questions:
            raise ValueError("No questions available in question_bank to build this mock test.")

        ordered_final: list[dict[str, Any]] = []
        for s in NTA_SUBJECTS:
            ordered_final.extend([q for q in final_questions if q["section"] == s])
        for i, q in enumerate(ordered_final, start=1):
            q["qno"] = i
        return ordered_final
    finally:
        qcon.close()


# ==============================================================================
# DASHBOARD (ALL LIVE BY DEFAULT · ZERO MISSED · SCORE UPTO 720 · LOCK/PRICE SYNC)
# ==============================================================================
def get_cbt_dashboard(user_id: int, is_owner: bool = False) -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_cbt_tables(con)
        if not _table_exists(con, "mock_tests"):
            return {"ok": True, "tests": [], "stats": {"total": 0, "completed": 0, "live": 0}}

        rows = [dict(r) for r in con.execute("SELECT * FROM mock_tests ORDER BY id ASC").fetchall()]
        cfg_map = {str(r["test_id"]): dict(r) for r in con.execute("SELECT * FROM v21_test_access_config").fetchall()}
        unlocked_ids = _user_unlocked_test_ids(con, int(user_id))
        has_pass = _user_has_active_pass(con, int(user_id))

        v21_rows = con.execute(
            "SELECT id, test_id, status, obtained_marks, max_marks, accuracy_pct, submitted_at, remaining_seconds "
            "FROM v21_cbt_attempts WHERE user_id=? ORDER BY id DESC",
            (int(user_id),),
        ).fetchall()

        attempts_by_tid: dict[str, list[dict[str, Any]]] = {}
        in_progress_by_tid: dict[str, dict[str, Any]] = {}

        for ar in v21_rows:
            d = dict(ar)
            tid = str(d["test_id"])
            if d["status"] == "submitted":
                attempts_by_tid.setdefault(tid, []).append(d)
            elif d["status"] == "in_progress" and tid not in in_progress_by_tid:
                in_progress_by_tid[tid] = d

        legacy_counts: dict[str, int] = {}
        if _table_exists(con, "mock_attempts"):
            mcols = set(_get_table_columns(con, "mock_attempts"))
            if "user_id" in mcols and "test_id" in mcols:
                st_cond = "AND status='submitted'" if "status" in mcols else ""
                for lr in con.execute(
                    f"SELECT CAST(test_id AS TEXT) AS tid, COUNT(*) AS cnt FROM mock_attempts WHERE user_id=? {st_cond} GROUP BY tid",
                    (int(user_id),),
                ).fetchall():
                    legacy_counts[str(lr["tid"])] = int(lr["cnt"] or 0)

        syl_by_id: dict[str, Any] = {}
        try:
            from app.services import miniapp_mock_syllabus as ms
            sdata = ms.get_all_mock_syllabi_summary()
            syl_by_id = sdata.get("by_id") or {}
        except Exception:
            pass

        tests_out = []
        completed_cnt = 0
        live_cnt = 0

        for idx, r in enumerate(rows):
            tid = str(r.get("id") or "")
            title = str(r.get("title") or f"Mock Test {idx + 1}").strip()
            batch = str(r.get("batch") or "NEET NTA Pattern").strip()
            tot_q = int(r.get("total_questions") or 180)
            dur_m = int(r.get("duration_minutes") or 180)
            max_m = int(r.get("max_marks") or (tot_q * 4))

            subs = attempts_by_tid.get(tid) or []
            attempts_cnt = len(subs) + legacy_counts.get(tid, 0)
            best_score = max((int(x["obtained_marks"] or 0) for x in subs), default=None)
            last_attempt_id = int(subs[0]["id"]) if subs else None
            in_prog = in_progress_by_tid.get(tid)

            # DYNAMIC STATUS: NEVER HARDCODED MISSED!
            # Default = Live; automatically turns Result Declared once user actually submits!
            if attempts_cnt > 0:
                status = "Result Declared"
                completed_cnt += 1
            else:
                status = "Live"
                live_cnt += 1

            # ELISHA_CBT_STRICT_ACCESS_V63: Strict Free | Pass Only | Paid | Locked evaluation (zero leaks!)
            acc = _get_effective_test_access(con, r, cfg_map)
            _p_inr = int(acc.get("price_inr") or 0)
            _p_str = int(acc.get("price_stars") or 0)
            _allow_pass = bool(acc.get("allow_pass"))
            if not acc["is_locked"] and _p_inr <= 0 and _p_str <= 0:
                _acc_mode = "free"
            elif _p_inr > 0 or _p_str > 0:
                _acc_mode = "paid_or_pass" if _allow_pass else "paid"
            elif _allow_pass:
                _acc_mode = "pass_only"
            else:
                _acc_mode = "locked"
            user_unlocked = (
                bool(is_owner)
                or db.is_owner_id(int(user_id))
                or (_acc_mode == "free")
                or (tid in unlocked_ids)
                or (_allow_pass and has_pass)
            )

            s_info = syl_by_id.get(tid) or {}

            tests_out.append({
                "id": tid,
                "title": title,
                "batch": batch,
                "status": status,
                "total_questions": tot_q,
                "max_marks": max_m,
                "duration_minutes": dur_m,
                "attempts": attempts_cnt,
                "best_score": best_score,
                "last_attempt_id": last_attempt_id,
                "has_in_progress": bool(in_prog and int(in_prog.get("remaining_seconds") or 0) > 10),
                "in_progress_id": int(in_prog["id"]) if in_prog else None,
                "syllabus_chapters_count": int(s_info.get("total_chapters") or 0),
                # Access & Pricing fields controlled by Owner Studio
                "is_locked": acc["is_locked"],
                "price_inr": acc["price_inr"],
                "price_stars": acc["price_stars"],
                "allow_pass": acc["allow_pass"],
                "access_mode": _acc_mode,
                "can_start": user_unlocked,
                "is_locked_for_user": not user_unlocked,
            })

        return {
            "ok": True,
            "tests": tests_out,
            "stats": {
                "total": len(tests_out),
                "completed": completed_cnt,
                "live": live_cnt,
            },
        }
    finally:
        con.close()


def get_cbt_syllabus(test_id: str) -> dict[str, Any]:
    """Read exact saved syllabus directly from SQLite (mock_test_syllabus / v22_auto_test_papers) FIRST!"""
    tid = str(test_id or "").strip()
    con = db._connect_app()
    try:
        t_title = f"Mock Test {tid}"
        if _table_exists(con, "mock_tests"):
            trow = con.execute("SELECT id, title FROM mock_tests WHERE CAST(id AS TEXT)=? OR LOWER(TRIM(title))=?", (tid, tid.lower())).fetchone()
            if trow:
                tid = str(trow["id"])
                t_title = str(trow["title"] or t_title)

        # 1) Direct read from mock_test_syllabus (saved by v22.1 Smart AI or Owner Studio)
        if _table_exists(con, "mock_test_syllabus"):
            srow = con.execute("SELECT syllabus_type, summary_note, syllabus_json FROM mock_test_syllabus WHERE test_id=?", (tid,)).fetchone()
            if srow and srow["syllabus_json"]:
                try:
                    sobj = json.loads(srow["syllabus_json"])
                    if isinstance(sobj, dict):
                        sec_map = {}
                        for s in NTA_SUBJECTS:
                            arr = sobj.get(s) or []
                            sec_map[s] = [
                                (str(c["chapter"]).strip() if isinstance(c, dict) else str(c).strip())
                                for c in arr
                                if (isinstance(c, dict) and c.get("chapter")) or (isinstance(c, str) and c.strip())
                            ]
                        if any(sec_map.values()):
                            bio_list = (sec_map.get("Botany") or []) + (sec_map.get("Zoology") or [])
                            return {
                                "ok": True,
                                "test_id": tid,
                                "title": t_title,
                                "syllabus_type": str(srow["syllabus_type"] or "PART_SYLLABUS"),
                                "summary_note": str(srow["summary_note"] or ""),
                                "physics": sec_map.get("Physics") or [],
                                "chemistry": sec_map.get("Chemistry") or [],
                                "botany": sec_map.get("Botany") or [],
                                "zoology": sec_map.get("Zoology") or [],
                                "mathematics": sec_map.get("Mathematics") or [],
                                "biology": bio_list,
                            }
                except Exception:
                    pass

        # 2) Direct read from v22_auto_test_papers (parsed_json)
        if _table_exists(con, "v22_auto_test_papers"):
            vrow = con.execute("SELECT parsed_json FROM v22_auto_test_papers WHERE test_id=?", (tid,)).fetchone()
            if vrow and vrow["parsed_json"]:
                try:
                    pobj = json.loads(vrow["parsed_json"])
                    secs = (pobj.get("sections") or {}) if isinstance(pobj, dict) else {}
                    if any(secs.get(s) for s in NTA_SUBJECTS):
                        bot = list(secs.get("Botany") or [])
                        zoo = list(secs.get("Zoology") or [])
                        return {
                            "ok": True,
                            "test_id": tid,
                            "title": str(pobj.get("title") or t_title),
                            "syllabus_type": "PART_SYLLABUS",
                            "summary_note": str(pobj.get("batch") or ""),
                            "physics": list(secs.get("Physics") or []),
                            "chemistry": list(secs.get("Chemistry") or []),
                            "botany": bot,
                            "zoology": zoo,
                            "biology": bot + zoo,
                        }
                except Exception:
                    pass
    finally:
        con.close()

    # 3) Secondary fallback to miniapp_mock_syllabus (v19) if present
    try:
        from app.services import miniapp_mock_syllabus as ms
        syl = ms.get_mock_test_syllabus(tid)
        sec_map = {s["section"]: [c["chapter"] for c in (s.get("chapters") or [])] for s in (syl.get("sections") or [])}
        bio_list = (sec_map.get("Botany") or []) + (sec_map.get("Zoology") or [])
        return {
            "ok": True,
            "test_id": syl["test_id"],
            "title": syl["title"],
            "syllabus_type": syl.get("syllabus_type", "PART_SYLLABUS"),
            "summary_note": syl.get("summary_note", ""),
            "physics": sec_map.get("Physics") or [],
            "chemistry": sec_map.get("Chemistry") or [],
            "botany": sec_map.get("Botany") or [],
            "zoology": sec_map.get("Zoology") or [],
                                "mathematics": sec_map.get("Mathematics") or [],
            "biology": bio_list,
        }
    except Exception:
        return {
            "ok": True,
            "test_id": tid,
            "title": f"Mock Test {tid}",
            "syllabus_type": "PART_SYLLABUS",
            "summary_note": "Syllabus not uploaded yet for this test.",
            "physics": [],
            "chemistry": [],
            "botany": [],
            "zoology": [],
            "biology": [],
        }



def _sanitize_questions_for_client(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for i, q in enumerate(questions, start=1):
        out.append({
            "qno": int(q.get("qno") or i),
            "id": int(q.get("id") or i),
            "section": q.get("section") or "Physics",
            "subject": q.get("subject") or q.get("section") or "Physics",
            "chapter": q.get("chapter") or "",
            "type": q.get("type") or "Single",
            "marks_pos": int(q.get("marks_pos") or 4),
            "marks_neg": int(q.get("marks_neg") or 1),
            "text": q.get("text") or "",
            "image_url": q.get("image_url") or "",
            "options": q.get("options") or [],
        })
    return out


def start_or_resume_cbt_attempt(
    user_id: int,
    test_id: str,
    *,
    language: str = "English",
    force_new: bool = False,
    is_owner: bool = False,
) -> dict[str, Any]:
    tid = str(test_id or "").strip()
    if not tid:
        raise ValueError("test_id is required.")

    con = db._connect_app()
    try:
        ensure_cbt_tables(con)
        row = con.execute("SELECT * FROM mock_tests WHERE CAST(id AS TEXT)=?", (tid,)).fetchone()
        if not row:
            row = con.execute("SELECT * FROM mock_tests WHERE LOWER(TRIM(title))=?", (tid.lower(),)).fetchone()
        if not row:
            raise ValueError(f"Mock test '{tid}' not found.")
        tdict = dict(row)
        real_tid = str(tdict["id"])

        # STRICT SERVER-SIDE LOCK CHECK!
        cfg_map = {str(r["test_id"]): dict(r) for r in con.execute("SELECT * FROM v21_test_access_config").fetchall()}
        acc = _get_effective_test_access(con, tdict, cfg_map)
        if not is_owner and not db.is_owner_id(int(user_id)) and (acc["is_locked"] or acc["price_inr"] > 0 or acc["price_stars"] > 0):
            unlocked_ids = _user_unlocked_test_ids(con, int(user_id))
            has_pass = _user_has_active_pass(con, int(user_id)) if acc["allow_pass"] else False
            if real_tid not in unlocked_ids and not has_pass:
                if acc["price_inr"] > 0:
                    price_hint = f"Paid ₹{acc['price_inr']}" + (" or Scholar Pass" if acc["allow_pass"] else "")
                elif acc["allow_pass"]:
                    price_hint = "Scholar Pass Only"
                else:
                    price_hint = "Locked by Owner"
                raise PermissionError(f"This test requires {price_hint}. Please unlock it first.")

        if not force_new:
            active = con.execute(
                "SELECT * FROM v21_cbt_attempts WHERE user_id=? AND test_id=? AND status='in_progress' ORDER BY id DESC LIMIT 1",
                (int(user_id), real_tid),
            ).fetchone()
            if active:
                ad = dict(active)
                try:
                    started_dt = datetime.fromisoformat(ad["started_at"])
                    if started_dt.tzinfo is None:
                        started_dt = started_dt.replace(tzinfo=IST)
                    elapsed = max(0, int((_now_ist() - started_dt).total_seconds()))
                    total_sec = int(ad["duration_minutes"]) * 60
                    rem_sec = max(0, total_sec - elapsed)
                except Exception:
                    rem_sec = int(ad.get("remaining_seconds") or 0)

                if rem_sec > 15:
                    qs = json.loads(ad["questions_json"])
                    return {
                        "ok": True,
                        "resumed": True,
                        "attempt_id": int(ad["id"]),
                        "test_id": real_tid,
                        "title": str(ad["test_title"]),
                        "batch": str(ad["batch"]),
                        "language": str(ad["language"] or language),
                        "total_questions": len(qs),
                        "duration_minutes": int(ad["duration_minutes"]),
                        "max_marks": int(ad["max_marks"]),
                        "remaining_seconds": rem_sec,
                        "current_index": int(ad.get("current_index") or 0),
                        "responses": json.loads(ad.get("responses_json") or "{}"),
                        "statuses": json.loads(ad.get("statuses_json") or "{}"),
                        "questions": _sanitize_questions_for_client(qs),
                    }

        con.execute(
            "UPDATE v21_cbt_attempts SET status='abandoned', updated_at=? WHERE user_id=? AND test_id=? AND status='in_progress'",
            (_now_iso(), int(user_id), real_tid),
        )

        questions = _load_questions_for_test(con, tdict)
        tot_q = len(questions)
        dur_m = max(5, int(tdict.get("duration_minutes") or 180))
        max_m = tot_q * 4
        now = _now_iso()

        init_statuses = {"0": "not_answered"}
        cur = con.execute(
            """
            INSERT INTO v21_cbt_attempts (
                user_id, test_id, test_title, batch, status, language,
                total_questions, duration_minutes, max_marks,
                started_at, remaining_seconds, current_index,
                questions_json, responses_json, statuses_json, updated_at
            ) VALUES (?, ?, ?, ?, 'in_progress', ?, ?, ?, ?, ?, ?, 0, ?, '{}', ?, ?)
            """,
            (
                int(user_id),
                real_tid,
                str(tdict.get("title") or "NEET Mock Test"),
                str(tdict.get("batch") or "NEET NTA Pattern"),
                str(language or "English")[:24],
                tot_q,
                dur_m,
                max_m,
                now,
                dur_m * 60,
                json.dumps(questions, ensure_ascii=False),
                json.dumps(init_statuses),
                now,
            ),
        )
        attempt_id = int(cur.lastrowid)
        con.commit()

        return {
            "ok": True,
            "resumed": False,
            "attempt_id": attempt_id,
            "test_id": real_tid,
            "title": str(tdict.get("title") or "NEET Mock Test"),
            "batch": str(tdict.get("batch") or "NEET NTA Pattern"),
            "language": str(language or "English"),
            "total_questions": tot_q,
            "duration_minutes": dur_m,
            "max_marks": max_m,
            "remaining_seconds": dur_m * 60,
            "current_index": 0,
            "responses": {},
            "statuses": init_statuses,
            "questions": _sanitize_questions_for_client(questions),
        }
    finally:
        con.close()


def save_cbt_progress(
    user_id: int,
    attempt_id: int,
    *,
    responses: dict[str, Any],
    statuses: dict[str, Any],
    current_index: int = 0,
    remaining_seconds: int = 0,
    language: str | None = None,
) -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_cbt_tables(con)
        row = con.execute(
            "SELECT id, status FROM v21_cbt_attempts WHERE id=? AND user_id=?",
            (int(attempt_id), int(user_id)),
        ).fetchone()
        if not row:
            raise ValueError("Exam attempt not found.")
        if row["status"] != "in_progress":
            return {"ok": True, "already_submitted": True}

        sets = ["responses_json=?", "statuses_json=?", "current_index=?", "remaining_seconds=?", "updated_at=?"]
        params: list[Any] = [
            json.dumps(responses or {}, ensure_ascii=False),
            json.dumps(statuses or {}, ensure_ascii=False),
            max(0, int(current_index or 0)),
            max(0, int(remaining_seconds or 0)),
            _now_iso(),
        ]
        if language:
            sets.append("language=?")
            params.append(str(language)[:24])
        params.extend([int(attempt_id), int(user_id)])
        con.execute(f"UPDATE v21_cbt_attempts SET {', '.join(sets)} WHERE id=? AND user_id=?", params)
        con.commit()
        return {"ok": True, "saved_at": _now_iso()}
    finally:
        con.close()


def _is_answer_correct(q: dict[str, Any], user_ans: Any) -> bool:
    if user_ans is None or str(user_ans).strip() == "":
        return False
    if q.get("type") == "Numerical":
        try:
            return abs(float(str(user_ans).strip()) - float(str(q.get("correct_value", "")).strip())) < 1e-4
        except Exception:
            return str(user_ans).strip().lower() == str(q.get("correct_value", "")).strip().lower()
    try:
        u_idx = int(user_ans)
        c_idx = q.get("correct_index")
        if c_idx is not None:
            return u_idx == int(c_idx)
    except Exception:
        pass
    return str(user_ans).strip().upper() == str(q.get("correct_value", "")).strip().upper()


def submit_cbt_attempt(
    user_id: int,
    attempt_id: int,
    *,
    responses: dict[str, Any],
    statuses: dict[str, Any],
    time_taken_seconds: int | None = None,
) -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_cbt_tables(con)
        row = con.execute(
            "SELECT * FROM v21_cbt_attempts WHERE id=? AND user_id=?",
            (int(attempt_id), int(user_id)),
        ).fetchone()
        if not row:
            raise ValueError("Exam attempt not found.")
        ad = dict(row)

        if ad["status"] == "submitted" and ad.get("result_json"):
            return json.loads(ad["result_json"])

        questions = json.loads(ad["questions_json"])
        total_q = len(questions)
        max_marks = total_q * 4

        if time_taken_seconds is None or time_taken_seconds <= 0:
            try:
                st_dt = datetime.fromisoformat(ad["started_at"])
                if st_dt.tzinfo is None:
                    st_dt = st_dt.replace(tzinfo=IST)
                time_taken_seconds = max(1, min(int(ad["duration_minutes"]) * 60, int((_now_ist() - st_dt).total_seconds())))
            except Exception:
                time_taken_seconds = 60

        obtained = 0
        correct = 0
        incorrect = 0
        unattempted = 0

        subj_stats: dict[str, dict[str, Any]] = {
            s: {"subject": s, "total": 0, "max_marks": 0, "obtained": 0, "correct": 0, "incorrect": 0, "unattempted": 0, "accuracy": 0.0}
            for s in NTA_SUBJECTS
        }
        analysis: list[dict[str, Any]] = []

        for idx, q in enumerate(questions):
            sk = str(idx)
            st_val = str((statuses or {}).get(sk) or "not_visited")
            u_ans = (responses or {}).get(sk)
            sec = q.get("section") if q.get("section") in subj_stats else "Physics"
            ss = subj_stats[sec]
            ss["total"] += 1
            ss["max_marks"] += 4

            has_eval_ans = (
                u_ans is not None
                and str(u_ans).strip() != ""
                and st_val in ("answered", "answered_marked")
            )

            if not has_eval_ans:
                unattempted += 1
                ss["unattempted"] += 1
                outcome = "unattempted"
                marks_awarded = 0
            elif _is_answer_correct(q, u_ans):
                correct += 1
                ss["correct"] += 1
                obtained += 4
                ss["obtained"] += 4
                outcome = "correct"
                marks_awarded = 4
            else:
                incorrect += 1
                ss["incorrect"] += 1
                obtained -= 1
                ss["obtained"] -= 1
                outcome = "incorrect"
                marks_awarded = -1

            opts = q.get("options") or []
            c_idx = q.get("correct_index")
            if q.get("type") == "Numerical":
                correct_label = str(q.get("correct_value") or "")
                selected_label = str(u_ans) if has_eval_ans else "Unattempted"
            else:
                c_let = "ABCD"[int(c_idx)] if c_idx is not None and 0 <= int(c_idx) < 4 else str(q.get("correct_value") or "A")
                c_txt = opts[int(c_idx)] if c_idx is not None and 0 <= int(c_idx) < len(opts) else ""
                correct_label = f"({c_let}) {c_txt}".strip()
                if has_eval_ans:
                    try:
                        ui = int(u_ans)
                        u_let = "ABCD"[ui] if 0 <= ui < 4 else str(u_ans)
                        u_txt = opts[ui] if 0 <= ui < len(opts) else ""
                        selected_label = f"({u_let}) {u_txt}".strip()
                    except Exception:
                        selected_label = str(u_ans)
                else:
                    selected_label = "Unattempted"

            analysis.append({
                "qno": int(q.get("qno") or (idx + 1)),
                "section": sec,
                "chapter": q.get("chapter") or "",
                "type": q.get("type") or "Single",
                "text": q.get("text") or "",
                "image_url": q.get("image_url") or "",
                "options": opts,
                "selected_index": int(u_ans) if (has_eval_ans and q.get("type") != "Numerical" and str(u_ans).isdigit()) else None,
                "correct_index": int(c_idx) if c_idx is not None else None,
                "selected_label": selected_label,
                "correct_label": correct_label,
                "outcome": outcome,
                "marks_awarded": marks_awarded,
                "explanation": q.get("explanation") or "",
            })

        attempted_total = correct + incorrect
        accuracy_pct = round((correct / attempted_total) * 100.0, 1) if attempted_total > 0 else 0.0
        percentage = round(max(0.0, (obtained / max_marks) * 100.0), 1) if max_marks > 0 else 0.0

        subjects_list = []
        for s in NTA_SUBJECTS:
            ss = subj_stats[s]
            if ss["total"] == 0:
                continue
            att_s = ss["correct"] + ss["incorrect"]
            ss["accuracy"] = round((ss["correct"] / att_s) * 100.0, 1) if att_s > 0 else 0.0
            subjects_list.append(ss)

        now = _now_iso()
        result_payload = {
            "ok": True,
            "attempt_id": int(attempt_id),
            "test_id": str(ad["test_id"]),
            "title": str(ad["test_title"]),
            "batch": str(ad["batch"]),
            "submitted_at": now,
            "total_questions": total_q,
            "max_marks": max_marks,
            "obtained_marks": obtained,
            "percentage": percentage,
            "correct": correct,
            "incorrect": incorrect,
            "unattempted": unattempted,
            "accuracy_pct": accuracy_pct,
            "time_taken_seconds": int(time_taken_seconds),
            "marking_scheme": "+4 / -1 / 0",
            "subjects": subjects_list,
            "analysis": analysis,
        }

        con.execute(
            """
            UPDATE v21_cbt_attempts
            SET status='submitted',
                submitted_at=?,
                time_taken_seconds=?,
                responses_json=?,
                statuses_json=?,
                result_json=?,
                obtained_marks=?,
                accuracy_pct=?,
                updated_at=?
            WHERE id=? AND user_id=?
            """,
            (
                now,
                int(time_taken_seconds),
                json.dumps(responses or {}, ensure_ascii=False),
                json.dumps(statuses or {}, ensure_ascii=False),
                json.dumps(result_payload, ensure_ascii=False),
                obtained,
                accuracy_pct,
                now,
                int(attempt_id),
                int(user_id),
            ),
        )
        con.commit()
        return result_payload
    finally:
        con.close()


def get_cbt_result(user_id: int, attempt_id: int, is_owner: bool = False) -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_cbt_tables(con)
        if is_owner:
            row = con.execute("SELECT result_json FROM v21_cbt_attempts WHERE id=? AND status='submitted'", (int(attempt_id),)).fetchone()
        else:
            row = con.execute(
                "SELECT result_json FROM v21_cbt_attempts WHERE id=? AND user_id=? AND status='submitted'",
                (int(attempt_id), int(user_id)),
            ).fetchone()
        if not row or not row[0]:
            raise ValueError("Submitted result not found.")
        return json.loads(row[0])
    finally:
        con.close()
