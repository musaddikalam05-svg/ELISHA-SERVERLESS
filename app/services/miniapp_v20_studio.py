# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v20.1 — Digital Bot Telemetry, PDF Rename, Cart & Save-to-Library Engine."""
from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import re
import sqlite3
import subprocess
from typing import Any
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

IST = ZoneInfo("Asia/Kolkata")

SUBJECT_PALETTE = {
    "physics": ("⚡", "#3b82f6"),
    "botany": ("🌿", "#10b981"),
    "zoology": ("🫀", "#ec4899"),
    "physical chemistry": ("🧪", "#f59e0b"),
    "inorganic chemistry": ("⚗️", "#06b6d4"),
    "organic chemistry": ("🧬", "#a855f7"),
    "chemistry": ("⚗️", "#f59e0b"),
    "biology": ("🌿", "#10b981"),
    "mathematics": ("📐", "#6366f1"),
    "maths": ("📐", "#6366f1"),
}


def _now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y · %I:%M:%S %p IST")


def _now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _today_prefix() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d")


def _repo_root() -> Path:
    root = getattr(db, "ROOT_DIR", None)
    if root:
        return Path(root)
    return Path(__file__).resolve().parents[2]


def _get_table_columns(con: sqlite3.Connection, table: str) -> list[str]:
    try:
        return [str(r[1]) for r in con.execute(f"PRAGMA table_info({table})").fetchall()]
    except Exception:
        return []


def _list_tables(con: sqlite3.Connection) -> list[str]:
    try:
        return [str(r[0]) for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    except Exception:
        return []


def _subject_style(subj: str) -> tuple[str, str]:
    low = str(subj or "").strip().lower()
    for k, v in SUBJECT_PALETTE.items():
        if k in low:
            return v
    return ("📘", "#6366f1")


def _fmt_size(n_bytes: int | float | None) -> str:
    try:
        b = float(n_bytes or 0)
    except Exception:
        b = 0.0
    if b <= 0:
        return ""
    if b >= 1024 * 1024:
        return f"{b / (1024 * 1024):.1f} MB"
    if b >= 1024:
        return f"{b / 1024:.0f} KB"
    return f"{int(b)} B"


def _mask_secret(val: str) -> str:
    s = str(val or "").strip()
    if len(s) <= 8:
        return "••••••"
    return f"{s[:4]}•••••{s[-4:]}"


def _read_env_dict() -> dict[str, str]:
    merged: dict[str, str] = {}
    env_p = _repo_root() / ".env"
    if env_p.is_file():
        try:
            for raw in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k:
                    merged[k] = v
        except Exception:
            pass
    for k, v in os.environ.items():
        if k not in merged or not merged[k]:
            merged[k] = v
    return merged


def _check_process_running(pattern: str) -> tuple[bool, str]:
    try:
        out = subprocess.check_output(["ps", "-ef"], text=True, stderr=subprocess.DEVNULL, timeout=2)
        for ln in out.splitlines():
            if pattern in ln and "awk" not in ln and "grep" not in ln:
                parts = ln.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    return True, parts[1]
    except Exception:
        pass
    return False, ""


# ==============================================================================
# 1) USER CART & LIBRARY STATE TABLES (Persistent SQLite)
# ==============================================================================
def ensure_store_library_tables(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = db._connect_app()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS v20_user_library (
                user_id INTEGER NOT NULL,
                pdf_key TEXT NOT NULL,
                pdf_title TEXT DEFAULT '',
                is_saved INTEGER DEFAULT 1,
                is_pinned INTEGER DEFAULT 0,
                is_removed INTEGER DEFAULT 0,
                last_read_at TEXT DEFAULT '',
                read_count INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (user_id, pdf_key)
            );
            CREATE TABLE IF NOT EXISTS v20_user_cart (
                user_id INTEGER NOT NULL,
                pdf_key TEXT NOT NULL,
                pdf_title TEXT DEFAULT '',
                added_at TEXT NOT NULL,
                PRIMARY KEY (user_id, pdf_key)
            );
        """)
        if own:
            con.commit()
    finally:
        if own:
            con.close()


def _norm_key(pdf_id: str | None, pdf_title: str | None = "") -> str:
    pid = str(pdf_id or "").strip()
    if pid:
        return pid
    return "t:" + re.sub(r"\s+", " ", str(pdf_title or "").strip().lower())


def get_user_store_library_state(user_id: int) -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_store_library_tables(con)
        lib_rows = con.execute(
            "SELECT * FROM v20_user_library WHERE user_id=? ORDER BY updated_at DESC",
            (int(user_id),),
        ).fetchall()
        cart_rows = con.execute(
            "SELECT * FROM v20_user_cart WHERE user_id=? ORDER BY added_at DESC",
            (int(user_id),),
        ).fetchall()

        saved_keys = []
        pinned_keys = []
        removed_keys = []
        recent_map: dict[str, dict[str, Any]] = {}
        for r in lib_rows:
            k = str(r["pdf_key"])
            if int(r["is_saved"] or 0) == 1 and int(r["is_removed"] or 0) == 0:
                saved_keys.append(k)
            if int(r["is_pinned"] or 0) == 1:
                pinned_keys.append(k)
            if int(r["is_removed"] or 0) == 1:
                removed_keys.append(k)
            if r["last_read_at"]:
                recent_map[k] = {
                    "last_read_at": str(r["last_read_at"]),
                    "read_count": int(r["read_count"] or 0),
                }

        cart_keys = [str(r["pdf_key"]) for r in cart_rows]
        return {
            "ok": True,
            "saved_keys": saved_keys,
            "pinned_keys": pinned_keys,
            "removed_keys": removed_keys,
            "cart_keys": cart_keys,
            "recent_map": recent_map,
        }
    finally:
        con.close()


def mutate_user_library(
    user_id: int,
    action: str,
    *,
    pdf_key: str,
    pdf_title: str = "",
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    key = _norm_key(pdf_key, pdf_title)
    now = _now_iso()
    con = db._connect_app()
    try:
        ensure_store_library_tables(con)
        if act == "save":
            con.execute(
                """
                INSERT INTO v20_user_library (user_id, pdf_key, pdf_title, is_saved, is_pinned, is_removed, updated_at)
                VALUES (?, ?, ?, 1, 0, 0, ?)
                ON CONFLICT(user_id, pdf_key) DO UPDATE SET
                    pdf_title=COALESCE(NULLIF(excluded.pdf_title,''), v20_user_library.pdf_title),
                    is_saved=1,
                    is_removed=0,
                    updated_at=excluded.updated_at
                """,
                (int(user_id), key, str(pdf_title or "")[:160], now),
            )
            # Also remove from cart once saved to library & sync native user_library table!
            con.execute("DELETE FROM v20_user_cart WHERE user_id=? AND pdf_key=?", (int(user_id), key))
            try:
                con.execute(
                    "INSERT OR IGNORE INTO user_library (user_id, item_id, acquired_via, added_at) VALUES (?, ?, 'saved', ?)",
                    (int(user_id), str(pdf_key or key), now),
                )
            except Exception:
                pass
        elif act == "remove":
            con.execute(
                """
                INSERT INTO v20_user_library (user_id, pdf_key, pdf_title, is_saved, is_pinned, is_removed, updated_at)
                VALUES (?, ?, ?, 0, 0, 1, ?)
                ON CONFLICT(user_id, pdf_key) DO UPDATE SET
                    is_saved=0,
                    is_pinned=0,
                    is_removed=1,
                    updated_at=excluded.updated_at
                """,
                (int(user_id), key, str(pdf_title or "")[:160], now),
            )
        elif act == "pin":
            row = con.execute(
                "SELECT is_pinned FROM v20_user_library WHERE user_id=? AND pdf_key=?",
                (int(user_id), key),
            ).fetchone()
            new_pin = 0 if (row and int(row["is_pinned"] or 0) == 1) else 1
            con.execute(
                """
                INSERT INTO v20_user_library (user_id, pdf_key, pdf_title, is_saved, is_pinned, is_removed, updated_at)
                VALUES (?, ?, ?, 1, ?, 0, ?)
                ON CONFLICT(user_id, pdf_key) DO UPDATE SET
                    is_pinned=excluded.is_pinned,
                    is_removed=0,
                    updated_at=excluded.updated_at
                """,
                (int(user_id), key, str(pdf_title or "")[:160], new_pin, now),
            )
        elif act == "mark_read":
            con.execute(
                """
                INSERT INTO v20_user_library (user_id, pdf_key, pdf_title, is_saved, is_pinned, is_removed, last_read_at, read_count, updated_at)
                VALUES (?, ?, ?, 1, 0, 0, ?, 1, ?)
                ON CONFLICT(user_id, pdf_key) DO UPDATE SET
                    last_read_at=excluded.last_read_at,
                    read_count=v20_user_library.read_count + 1,
                    is_removed=0,
                    updated_at=excluded.updated_at
                """,
                (int(user_id), key, str(pdf_title or "")[:160], now, now),
            )
        else:
            raise ValueError(f"Unsupported library action: {act}")
        con.commit()
    finally:
        con.close()
    return get_user_store_library_state(user_id)


def mutate_user_cart(
    user_id: int,
    action: str,
    *,
    pdf_key: str = "",
    pdf_title: str = "",
    bulk_keys: list[str] | None = None,
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    now = _now_iso()
    con = db._connect_app()
    try:
        ensure_store_library_tables(con)
        if act == "add":
            key = _norm_key(pdf_key, pdf_title)
            con.execute(
                """
                INSERT INTO v20_user_cart (user_id, pdf_key, pdf_title, added_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, pdf_key) DO UPDATE SET
                    pdf_title=COALESCE(NULLIF(excluded.pdf_title,''), v20_user_cart.pdf_title),
                    added_at=excluded.added_at
                """,
                (int(user_id), key, str(pdf_title or "")[:160], now),
            )
        elif act == "remove":
            key = _norm_key(pdf_key, pdf_title)
            con.execute("DELETE FROM v20_user_cart WHERE user_id=? AND pdf_key=?", (int(user_id), key))
        elif act == "clear":
            con.execute("DELETE FROM v20_user_cart WHERE user_id=?", (int(user_id),))
        elif act == "save_free_bulk":
            keys = [str(k).strip() for k in (bulk_keys or []) if str(k).strip()]
            for k in keys:
                con.execute(
                    """
                    INSERT INTO v20_user_library (user_id, pdf_key, pdf_title, is_saved, is_pinned, is_removed, updated_at)
                    VALUES (?, ?, '', 1, 0, 0, ?)
                    ON CONFLICT(user_id, pdf_key) DO UPDATE SET
                        is_saved=1,
                        is_removed=0,
                        updated_at=excluded.updated_at
                    """,
                    (int(user_id), k, now),
                )
                con.execute("DELETE FROM v20_user_cart WHERE user_id=? AND pdf_key=?", (int(user_id), k))
        else:
            raise ValueError(f"Unsupported cart action: {act}")
        con.commit()
    finally:
        con.close()
    return get_user_store_library_state(user_id)


# ==============================================================================
# 2) DIGITAL TELEMETRY COMMAND ENGINE (/livequestions, /qaudit, /aikeystatus, /aiquestions, /autoquiz)
# ==============================================================================
def _cmd_livequestions() -> dict[str, Any]:
    qcon = db._connect_quiz_ro()
    if qcon is None:
        return {
            "ok": True,
            "cmd": "livequestions",
            "title": "📊 /livequestions — Live Question Bank",
            "status_led": "WARN",
            "status_text": "DB OFFLINE",
            "badge_val": "0 Qs",
            "updated_at": _now_ist_str(),
            "kpis": [{"label": "TOTAL MCQS", "value": "0", "sub": "quiz_bot.db missing", "tone": "warn"}],
            "bars": [],
            "rows": [],
            "note": "quiz_bot.db could not be opened.",
        }
    try:
        cols = set(_get_table_columns(qcon, "question_bank"))
        total = int(qcon.execute("SELECT COUNT(*) FROM question_bank").fetchone()[0] or 0)
        subj_rows = qcon.execute(
            "SELECT COALESCE(NULLIF(TRIM(subject),''), 'Uncategorized') AS s, "
            "COUNT(*) AS cnt, COUNT(DISTINCT NULLIF(TRIM(chapter),'')) AS ch_cnt "
            "FROM question_bank GROUP BY s ORDER BY cnt DESC"
        ).fetchall()

        total_chapters = int(
            qcon.execute(
                "SELECT COUNT(DISTINCT subject || '::' || chapter) FROM question_bank "
                "WHERE chapter IS NOT NULL AND TRIM(chapter)!=''"
            ).fetchone()[0]
            or 0
        )

        today_cnt = 0
        ts_col = next((c for c in ("created_at", "added_at", "timestamp", "updated_at") if c in cols), None)
        if ts_col:
            try:
                today_cnt = int(
                    qcon.execute(
                        f"SELECT COUNT(*) FROM question_bank WHERE CAST({ts_col} AS TEXT) LIKE ?",
                        (f"{_today_prefix()}%",),
                    ).fetchone()[0]
                    or 0
                )
            except Exception:
                today_cnt = 0

        verified_cnt = total
        for vc in ("is_verified", "verified", "ai_verified", "audit_passed"):
            if vc in cols:
                try:
                    verified_cnt = int(qcon.execute(f"SELECT COUNT(*) FROM question_bank WHERE {vc}=1").fetchone()[0] or 0)
                except Exception:
                    pass
                break

        bars = []
        for r in subj_rows:
            sname = str(r["s"])
            cnt = int(r["cnt"] or 0)
            chc = int(r["ch_cnt"] or 0)
            ico, col = _subject_style(sname)
            pct = round((cnt / total) * 100, 1) if total > 0 else 0
            bars.append({
                "label": f"{ico} {sname}",
                "value": f"{cnt:,} Qs",
                "meta": f"{chc} ch · {pct}%",
                "pct": pct,
                "color": col,
            })

        top_ch = qcon.execute(
            "SELECT subject, chapter, COUNT(*) AS cnt FROM question_bank "
            "WHERE chapter IS NOT NULL AND TRIM(chapter)!='' "
            "GROUP BY subject, chapter ORDER BY cnt DESC LIMIT 8"
        ).fetchall()
        rows = [
            {
                "title": str(r["chapter"]),
                "sub": str(r["subject"]),
                "right": f"{int(r['cnt']):,} Qs",
                "tone": "cyan",
            }
            for r in top_ch
        ]

        return {
            "ok": True,
            "cmd": "livequestions",
            "title": "📊 /livequestions — Live Question Bank",
            "status_led": "ONLINE",
            "status_text": "LIVE SYNCED",
            "badge_val": f"{total:,}",
            "updated_at": _now_ist_str(),
            "kpis": [
                {"label": "TOTAL LIVE MCQS", "value": f"{total:,}", "sub": f"{len(subj_rows)} subjects", "tone": "cyan"},
                {"label": "CHAPTERS INDEXED", "value": f"{total_chapters:,}", "sub": "NCERT mapped", "tone": "indigo"},
                {"label": "ADDED TODAY", "value": f"+{today_cnt:,}", "sub": _today_prefix(), "tone": "emerald"},
                {"label": "VERIFIED BANK", "value": f"{verified_cnt:,}", "sub": f"{round((verified_cnt/total)*100,1) if total else 0}% ready", "tone": "amber"},
            ],
            "bars": bars,
            "rows_title": "Top High-Density Chapters",
            "rows": rows,
            "note": "Direct real-time telemetry from quiz_bot.db.",
        }
    finally:
        qcon.close()


def _cmd_qaudit() -> dict[str, Any]:
    qcon = db._connect_quiz_ro()
    if qcon is None:
        return {
            "ok": True,
            "cmd": "qaudit",
            "title": "🛡 /qaudit — Question Guard Audit",
            "status_led": "WARN",
            "status_text": "DB OFFLINE",
            "badge_val": "N/A",
            "updated_at": _now_ist_str(),
            "kpis": [],
            "bars": [],
            "rows": [],
            "note": "quiz_bot.db unavailable.",
        }
    try:
        cols = set(_get_table_columns(qcon, "question_bank"))
        total = int(qcon.execute("SELECT COUNT(*) FROM question_bank").fetchone()[0] or 0)

        q_col = next((c for c in ("question_text", "question", "text", "prompt") if c in cols), None)
        exp_col = next((c for c in ("explanation", "solution", "rationale") if c in cols), None)
        ans_col = next((c for c in ("correct_option", "correct_index", "answer", "correct_answer") if c in cols), None)

        missing_q = 0
        if q_col:
            missing_q = int(qcon.execute(f"SELECT COUNT(*) FROM question_bank WHERE {q_col} IS NULL OR LENGTH(TRIM({q_col})) < 6").fetchone()[0] or 0)

        missing_ans = 0
        if ans_col:
            missing_ans = int(qcon.execute(f"SELECT COUNT(*) FROM question_bank WHERE {ans_col} IS NULL OR TRIM(CAST({ans_col} AS TEXT))=''").fetchone()[0] or 0)

        missing_exp = 0
        if exp_col:
            missing_exp = int(qcon.execute(f"SELECT COUNT(*) FROM question_bank WHERE {exp_col} IS NULL OR LENGTH(TRIM({exp_col})) < 5").fetchone()[0] or 0)

        missing_ch = int(qcon.execute("SELECT COUNT(*) FROM question_bank WHERE chapter IS NULL OR TRIM(chapter)=''").fetchone()[0] or 0)

        dup_cnt = 0
        if q_col:
            try:
                dup_cnt = int(
                    qcon.execute(
                        f"SELECT COALESCE(SUM(c - 1), 0) FROM ("
                        f"SELECT COUNT(*) AS c FROM question_bank WHERE {q_col} IS NOT NULL "
                        f"GROUP BY LOWER(SUBSTR(TRIM({q_col}), 1, 90)) HAVING c > 1)"
                    ).fetchone()[0]
                    or 0
                )
            except Exception:
                dup_cnt = 0

        critical_issues = missing_q + missing_ans
        health_pct = round(max(0.0, ((total - critical_issues - dup_cnt) / total) * 100.0), 1) if total > 0 else 100.0
        exp_cov = round(((total - missing_exp) / total) * 100.0, 1) if total > 0 and exp_col else 100.0
        ch_cov = round(((total - missing_ch) / total) * 100.0, 1) if total > 0 else 100.0

        bars = [
            {"label": "✅ Structural Integrity", "value": f"{health_pct}%", "meta": f"{critical_issues} critical", "pct": health_pct, "color": "#10b981"},
            {"label": "📖 Explanation Coverage", "value": f"{exp_cov}%", "meta": f"{missing_exp:,} missing", "pct": exp_cov, "color": "#06b6d4"},
            {"label": "🏷 Chapter Tagging", "value": f"{ch_cov}%", "meta": f"{missing_ch:,} untagged", "pct": ch_cov, "color": "#6366f1"},
        ]

        rows = [
            {"title": "Empty / Broken Question Text", "sub": "Minimum 6 chars check", "right": f"{missing_q:,}", "tone": "emerald" if missing_q == 0 else "rose"},
            {"title": "Missing Correct Answer Key", "sub": "Answer index validation", "right": f"{missing_ans:,}", "tone": "emerald" if missing_ans == 0 else "rose"},
            {"title": "Potential Duplicate Questions", "sub": "90-char normalized prefix match", "right": f"{dup_cnt:,}", "tone": "emerald" if dup_cnt == 0 else "amber"},
            {"title": "Missing Explanation / Solution", "sub": "AI & NCERT rationale check", "right": f"{missing_exp:,}", "tone": "cyan" if missing_exp == 0 else "amber"},
            {"title": "Missing Chapter Classification", "sub": "Required for syllabus mapping", "right": f"{missing_ch:,}", "tone": "cyan" if missing_ch == 0 else "amber"},
        ]

        return {
            "ok": True,
            "cmd": "qaudit",
            "title": "🛡 /qaudit — Question Guard Audit",
            "status_led": "ONLINE" if critical_issues == 0 else "WARN",
            "status_text": "GUARD HEALTHY" if critical_issues == 0 else f"{critical_issues} ISSUES",
            "badge_val": f"{health_pct}%",
            "updated_at": _now_ist_str(),
            "kpis": [
                {"label": "AUDIT HEALTH", "value": f"{health_pct}%", "sub": "ELISHA AI Guard", "tone": "emerald" if health_pct >= 95 else "amber"},
                {"label": "AUDITED MCQS", "value": f"{total:,}", "sub": "Full bank scan", "tone": "cyan"},
                {"label": "CRITICAL ERRORS", "value": f"{critical_issues:,}", "sub": "Broken Q / Key", "tone": "emerald" if critical_issues == 0 else "rose"},
                {"label": "DUPLICATES", "value": f"{dup_cnt:,}", "sub": "Prefix collisions", "tone": "indigo" if dup_cnt == 0 else "amber"},
            ],
            "bars": bars,
            "rows_title": "Integrity Diagnostics",
            "rows": rows,
            "note": "Real-time SQLite integrity & quality scan across question_bank.",
        }
    finally:
        qcon.close()


def _cmd_aikeystatus() -> dict[str, Any]:
    env = _read_env_dict()
    provider_rules = [
        ("GROQ", "⚡ Groq Llama/Mixtral", "#f97316"),
        ("GEMINI", "✨ Google Gemini", "#3b82f6"),
        ("GOOGLE_API", "✨ Google AI", "#3b82f6"),
        ("OPENAI", "🧠 OpenAI", "#10b981"),
        ("OPENROUTER", "🌐 OpenRouter", "#a855f7"),
        ("DEEPSEEK", "🔷 DeepSeek", "#06b6d4"),
        ("MISTRAL", "🌀 Mistral", "#ec4899"),
        ("CEREBRAS", "🚀 Cerebras", "#eab308"),
    ]

    found_keys: list[dict[str, Any]] = []
    provider_counts: dict[str, int] = {}
    seen_vals: set[str] = set()

    for k, v in sorted(env.items()):
        ku = k.upper()
        if not v or ("KEY" not in ku and "TOKEN" not in ku):
            continue
        if any(skip in ku for skip in ("BOT_TOKEN", "OWNER", "WEBHOOK", "SECRET_KEY", "PAY", "UPI")):
            continue
        matched_p = None
        for prefix, label, col in provider_rules:
            if prefix in ku:
                matched_p = (label, col)
                break
        if not matched_p:
            continue

        parts = [p.strip() for p in re.split(r"[\s,;]+", v) if len(p.strip()) >= 12]
        for idx, secret in enumerate(parts, start=1):
            if secret in seen_vals:
                continue
            seen_vals.add(secret)
            label, col = matched_p
            provider_counts[label] = provider_counts.get(label, 0) + 1
            slot_name = f"{k} #{idx}" if len(parts) > 1 else k
            found_keys.append({
                "title": slot_name,
                "sub": f"{label} · {_mask_secret(secret)}",
                "right": "READY",
                "tone": "emerald",
                "color": col,
            })

    ai_running, ai_pid = _check_process_running("ai_generation_runner")
    total_keys = len(found_keys)

    bars = []
    for label, cnt in sorted(provider_counts.items(), key=lambda x: -x[1]):
        col = next((c for _, l, c in provider_rules if l == label), "#06b6d4")
        pct = round((cnt / total_keys) * 100, 1) if total_keys else 0
        bars.append({
            "label": label,
            "value": f"{cnt} key{'s' if cnt != 1 else ''}",
            "meta": f"{pct}% of pool",
            "pct": pct,
            "color": col,
        })

    return {
        "ok": True,
        "cmd": "aikeystatus",
        "title": "🔑 /aikeystatus — AI Key Pool Monitor",
        "status_led": "ONLINE" if total_keys > 0 else "WARN",
        "status_text": f"{total_keys} KEYS LOADED" if total_keys > 0 else "NO KEYS FOUND",
        "badge_val": f"{total_keys} KEY{'S' if total_keys != 1 else ''}",
        "updated_at": _now_ist_str(),
        "kpis": [
            {"label": "ACTIVE KEY POOL", "value": f"{total_keys}", "sub": f"{len(provider_counts)} providers", "tone": "emerald" if total_keys > 0 else "rose"},
            {"label": "AI ENGINE WORKER", "value": "ONLINE" if ai_running else "IDLE", "sub": f"PID {ai_pid}" if ai_pid else "Not running", "tone": "cyan" if ai_running else "amber"},
            {"label": "ROTATION MODE", "value": "AUTO" if total_keys > 1 else "SINGLE", "sub": "Failover safe", "tone": "indigo"},
            {"label": "KEY SECURITY", "value": "MASKED", "sub": "Zero plain exposure", "tone": "amber"},
        ],
        "bars": bars,
        "rows_title": "Configured API Key Slots (Masked)",
        "rows": found_keys[:24] if found_keys else [{"title": "No AI API keys detected in .env", "sub": "Add GROQ_API_KEY / GEMINI_API_KEY in .env", "right": "MISSING", "tone": "rose"}],
        "note": "Keys are strictly masked for security; live worker status checked via Termux process table.",
    }


def _cmd_aiquestions() -> dict[str, Any]:
    ai_running, ai_pid = _check_process_running("ai_generation_runner")
    qcon = db._connect_quiz_ro()
    ai_total = 0
    total_bank = 0
    ai_today = 0
    bars = []
    rows = []

    if qcon is not None:
        try:
            cols = set(_get_table_columns(qcon, "question_bank"))
            total_bank = int(qcon.execute("SELECT COUNT(*) FROM question_bank").fetchone()[0] or 0)

            where_ai = None
            if "is_ai" in cols:
                where_ai = "is_ai = 1"
            elif "ai_generated" in cols:
                where_ai = "ai_generated = 1"
            elif "source" in cols:
                where_ai = "LOWER(COALESCE(source,'')) LIKE '%ai%' OR LOWER(COALESCE(source,'')) LIKE '%groq%' OR LOWER(COALESCE(source,'')) LIKE '%gemini%'"
            elif "origin" in cols:
                where_ai = "LOWER(COALESCE(origin,'')) LIKE '%ai%'"

            if where_ai:
                ai_total = int(qcon.execute(f"SELECT COUNT(*) FROM question_bank WHERE {where_ai}").fetchone()[0] or 0)
                ts_col = next((c for c in ("created_at", "added_at", "timestamp") if c in cols), None)
                if ts_col:
                    ai_today = int(
                        qcon.execute(
                            f"SELECT COUNT(*) FROM question_bank WHERE ({where_ai}) AND CAST({ts_col} AS TEXT) LIKE ?",
                            (f"{_today_prefix()}%",),
                        ).fetchone()[0]
                        or 0
                    )
                srows = qcon.execute(
                    f"SELECT COALESCE(NULLIF(TRIM(subject),''),'Other') AS s, COUNT(*) AS c "
                    f"FROM question_bank WHERE {where_ai} GROUP BY s ORDER BY c DESC"
                ).fetchall()
                for r in srows:
                    ico, col = _subject_style(str(r["s"]))
                    c = int(r["c"] or 0)
                    pct = round((c / ai_total) * 100, 1) if ai_total else 0
                    bars.append({"label": f"{ico} {r['s']}", "value": f"{c:,}", "meta": f"{pct}%", "pct": pct, "color": col})
            else:
                ai_total = total_bank
                bars.append({"label": "🧠 Unified AI-Verified Bank", "value": f"{total_bank:,}", "meta": "100%", "pct": 100, "color": "#a855f7"})
        finally:
            qcon.close()

    log_p = _repo_root() / "ai_engine.log"
    if log_p.is_file():
        try:
            lines = [ln.strip() for ln in log_p.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()][-6:]
            for ln in reversed(lines):
                rows.append({
                    "title": ln[:110],
                    "sub": "ai_engine.log",
                    "right": "LOG",
                    "tone": "rose" if ("ERR" in ln.upper() or "FAIL" in ln.upper()) else "cyan",
                })
        except Exception:
            pass
    if not rows:
        rows.append({"title": "AI Engine log quiet / ready", "sub": "No recent error entries", "right": "OK", "tone": "emerald"})

    share_pct = round((ai_total / total_bank) * 100, 1) if total_bank else 0
    return {
        "ok": True,
        "cmd": "aiquestions",
        "title": "🧠 /aiquestions — AI Question Engine",
        "status_led": "ONLINE" if ai_running else "STANDBY",
        "status_text": f"WORKER PID {ai_pid}" if ai_running else "STANDBY",
        "badge_val": f"{ai_total:,} AI",
        "updated_at": _now_ist_str(),
        "kpis": [
            {"label": "AI QUESTIONS", "value": f"{ai_total:,}", "sub": f"{share_pct}% of bank", "tone": "magenta"},
            {"label": "GENERATED TODAY", "value": f"+{ai_today:,}", "sub": _today_prefix(), "tone": "emerald"},
            {"label": "ENGINE STATUS", "value": "RUNNING" if ai_running else "IDLE", "sub": f"PID {ai_pid}" if ai_pid else "Stopped", "tone": "cyan" if ai_running else "amber"},
            {"label": "TOTAL BANK", "value": f"{total_bank:,}", "sub": "Combined pool", "tone": "indigo"},
        ],
        "bars": bars,
        "rows_title": "Live AI Worker Telemetry (ai_engine.log)",
        "rows": rows,
        "note": "Monitors background ai_generation_runner & AI-tagged MCQs in quiz_bot.db.",
    }


def _cmd_autoquiz() -> dict[str, Any]:
    bot_running, bot_pid = _check_process_running("bot.py")
    tun_running, tun_pid = _check_process_running("cloudflared")
    active_groups = 0
    total_groups = 0
    rows: list[dict[str, Any]] = []

    qcon = db._connect_quiz_ro()
    if qcon is not None:
        try:
            tables = _list_tables(qcon)
            # Prioritize exact groups/autoquiz tables and ignore huge message/log tables
            cand = [
                t for t in tables
                if any(k in t.lower() for k in ("groups", "autoquiz", "auto_quiz", "sched", "group_setting"))
                and not any(bad in t.lower() for bad in ("message", "log", "history", "member", "context", "mute"))
            ]
            for t in cand[:6]:
                cols = _get_table_columns(qcon, t)
                cols_low = {c.lower(): c for c in cols}
                cnt = int(qcon.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] or 0)
                en_col = next((cols_low[k] for k in ("enabled", "is_enabled", "auto_quiz", "autoquiz_enabled", "active", "is_active") if k in cols_low), None)
                en_cnt = cnt
                if en_col:
                    try:
                        en_cnt = int(qcon.execute(f"SELECT COUNT(*) FROM {t} WHERE {en_col}=1").fetchone()[0] or 0)
                    except Exception:
                        en_cnt = cnt
                if t.lower() in ("groups", "autoquiz_groups", "auto_quiz_groups", "group_settings") or "autoquiz" in t.lower():
                    total_groups = max(total_groups, cnt)
                    active_groups = max(active_groups, en_cnt)
                rows.append({
                    "title": f"Table: {t}",
                    "sub": f"{cnt} total records · {en_cnt} enabled",
                    "right": "ACTIVE" if en_cnt > 0 else "IDLE",
                    "tone": "emerald" if en_cnt > 0 else "amber",
                })
        finally:
            qcon.close()

    now_ist = datetime.now(IST)
    qotd_open = 9 <= now_ist.hour < 21

    bars = [
        {"label": "🤖 Core Bot Scheduler", "value": "ONLINE" if bot_running else "OFFLINE", "meta": f"PID {bot_pid}" if bot_pid else "Stopped", "pct": 100 if bot_running else 0, "color": "#10b981"},
        {"label": "☁️ Permanent Tunnel", "value": "ONLINE" if tun_running else "OFFLINE", "meta": f"PID {tun_pid}" if tun_pid else "Stopped", "pct": 100 if tun_running else 0, "color": "#06b6d4"},
        {"label": "⏱ QOTD 9AM–9PM Window", "value": "OPEN" if qotd_open else "VIEW ONLY", "meta": now_ist.strftime("%I:%M %p IST"), "pct": 100 if qotd_open else 45, "color": "#f59e0b"},
    ]

    if not rows:
        rows.append({"title": "Auto-Quiz Scheduler Running", "sub": "Controlled inside bot.py job queue", "right": "ACTIVE" if bot_running else "OFF", "tone": "emerald" if bot_running else "rose"})

    return {
        "ok": True,
        "cmd": "autoquiz",
        "title": "⏱ /autoquiz — Auto-Quiz & Scheduler HUD",
        "status_led": "ONLINE" if bot_running else "WARN",
        "status_text": "SCHEDULER LIVE" if bot_running else "BOT STOPPED",
        "badge_val": "LIVE" if bot_running else "OFF",
        "updated_at": _now_ist_str(),
        "kpis": [
            {"label": "SCHEDULER", "value": "ONLINE" if bot_running else "OFF", "sub": f"Bot PID {bot_pid or '-'}", "tone": "emerald" if bot_running else "rose"},
            {"label": "ACTIVE GROUPS", "value": f"{active_groups}", "sub": f"of {total_groups} tracked", "tone": "cyan"},
            {"label": "QOTD WINDOW", "value": "OPEN" if qotd_open else "LOCKED", "sub": "9:00 AM–9:00 PM IST", "tone": "amber"},
            {"label": "CF TUNNEL", "value": "24×7" if tun_running else "DOWN", "sub": "elisha-app", "tone": "indigo" if tun_running else "rose"},
        ],
        "bars": bars,
        "rows_title": "Scheduler & Group Tables Telemetry",
        "rows": rows[:10],
        "note": "Live Bot job-queue, QOTD 9AM–9PM engine & Cloudflare tunnel monitor.",
    }


def get_digital_command_telemetry(cmd_name: str) -> dict[str, Any]:
    c = str(cmd_name or "").strip().lower().lstrip("/")
    dispatch = {
        "livequestions": _cmd_livequestions,
        "qaudit": _cmd_qaudit,
        "aikeystatus": _cmd_aikeystatus,
        "aiquestions": _cmd_aiquestions,
        "autoquiz": _cmd_autoquiz,
    }
    fn = dispatch.get(c)
    if not fn:
        raise ValueError(f"Unknown telemetry command: {c}")
    return fn()


def get_digital_deck_overview() -> dict[str, Any]:
    cmds = ("livequestions", "qaudit", "aikeystatus", "aiquestions", "autoquiz")
    summary = {}
    for c in cmds:
        try:
            d = get_digital_command_telemetry(c)
            summary[c] = {
                "badge_val": d.get("badge_val", "—"),
                "status_led": d.get("status_led", "ONLINE"),
                "status_text": d.get("status_text", "READY"),
            }
        except Exception:
            summary[c] = {"badge_val": "—", "status_led": "WARN", "status_text": "ERR"}
    return {"ok": True, "updated_at": _now_ist_str(), "commands": summary}


# ==============================================================================
# 3) DYNAMIC PDF TABLE DISCOVERY + RENAME + RICH METADATA ENGINE
# ==============================================================================
def _discover_pdf_table(con: sqlite3.Connection) -> tuple[str, dict[str, str]] | tuple[None, dict[str, str]]:
    tables = _list_tables(con)
    ranked = sorted(
        [t for t in tables if any(k in t.lower() for k in ("pdf", "book", "document", "material", "store_item")) and not t.lower().startswith("v20_")],
        key=lambda x: (
            0 if x.lower() in ("pdfs", "store_pdfs", "pdf_store", "study_pdfs") else
            1 if ("pdf" in x.lower() and "unlock" not in x.lower() and "purch" not in x.lower() and "user" not in x.lower() and "progress" not in x.lower()) else
            2
        ),
    )
    for t in ranked:
        cols = _get_table_columns(con, t)
        clow = {c.lower(): c for c in cols}
        title_col = next((clow[k] for k in ("title", "name", "pdf_title", "display_name") if k in clow), None)
        id_col = next((clow[k] for k in ("id", "pdf_id", "item_id") if k in clow), None)
        if not title_col or not id_col:
            continue
        if not any(k in clow for k in ("file_path", "filename", "stored_name", "price_inr", "subject", "file_size", "size_bytes")):
            continue
        colmap = {
            "id": id_col,
            "title": title_col,
            "subject": next((clow[k] for k in ("subject", "subject_name") if k in clow), ""),
            "category": next((clow[k] for k in ("category", "pdf_type", "kind", "tag") if k in clow), ""),
            "price_inr": next((clow[k] for k in ("price_inr", "price", "inr_price") if k in clow), ""),
            "price_stars": next((clow[k] for k in ("price_stars", "stars", "stars_price") if k in clow), ""),
            "size": next((clow[k] for k in ("file_size", "size_bytes", "size", "bytes") if k in clow), ""),
            "pages": next((clow[k] for k in ("pages", "page_count", "num_pages") if k in clow), ""),
            "created_at": next((clow[k] for k in ("created_at", "uploaded_at", "updated_at") if k in clow), ""),
        }
        return t, colmap
    return None, {}


def list_pdfs_v20(user_id: int, is_owner: bool = False) -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_store_library_tables(con)
        tbl, cmap = _discover_pdf_table(con)
        if not tbl:
            return {"ok": True, "table": None, "pdfs": [], "state": get_user_store_library_state(user_id)}

        rows = con.execute(f"SELECT * FROM {tbl} ORDER BY {cmap['id']} DESC").fetchall()

        owned_ids: set[str] = set()
        for t in _list_tables(con):
            tl = t.lower()
            if tl.startswith("v20_"):
                continue
            if any(k in tl for k in ("pdf_unlock", "user_pdf", "library_item", "purchase", "entitlement")):
                cols = {c.lower(): c for c in _get_table_columns(con, t)}
                ucol = next((cols[k] for k in ("user_id", "uid") if k in cols), None)
                pcol = next((cols[k] for k in ("pdf_id", "item_id", "target_id") if k in cols), None)
                if ucol and pcol:
                    try:
                        for ur in con.execute(f"SELECT {pcol} FROM {t} WHERE {ucol}=?", (int(user_id),)).fetchall():
                            owned_ids.add(str(ur[0]))
                    except Exception:
                        pass

        out = []
        for r in rows:
            d = dict(r)
            pid = str(d.get(cmap["id"], ""))
            title = str(d.get(cmap["title"], "Untitled PDF")).strip()
            subj = str(d.get(cmap["subject"], "General") or "General").strip() if cmap["subject"] else "General"
            cat = str(d.get(cmap["category"], "Notes") or "Notes").strip() if cmap["category"] else "Notes"
            p_inr = int(d.get(cmap["price_inr"], 0) or 0) if cmap["price_inr"] else 0
            p_str = int(d.get(cmap["price_stars"], 0) or 0) if cmap["price_stars"] else 0
            sz = int(d.get(cmap["size"], 0) or 0) if cmap["size"] else 0
            pages = int(d.get(cmap["pages"], 0) or 0) if cmap["pages"] else 0
            is_free = (p_inr <= 0 and p_str <= 0)
            ico, col = _subject_style(subj)
            can_read_flag = bool(db.can_user_read_pdf(int(user_id), d)) if hasattr(db, "can_user_read_pdf") else bool(is_owner or is_free or (pid in owned_ids))
            has_local_flag = bool(db.resolve_local_pdf_path(d.get("local_pdf_path"), pid) is not None) if hasattr(db, "resolve_local_pdf_path") else bool(d.get("local_pdf_path"))
            out.append({
                "id": pid,
                "title": title,
                "subject": subj,
                "category": cat,
                "price_inr": p_inr,
                "price_stars": p_str,
                "is_free": is_free,
                "purchased": bool(pid in owned_ids),
                "owned": bool(is_owner or is_free or (pid in owned_ids)),
                "can_read": can_read_flag,
                "has_local_pdf": has_local_flag,
                "size_bytes": sz,
                "size_label": _fmt_size(sz),
                "pages": pages,
                "icon": ico,
                "color": col,
                "created_at": str(d.get(cmap["created_at"], "") or "") if cmap["created_at"] else "",
            })
        return {"ok": True, "table": tbl, "pdfs": out, "state": get_user_store_library_state(user_id)}
    finally:
        con.close()


def rename_pdf_v20(
    owner_id: int,
    *,
    pdf_id: str | None = None,
    old_title: str | None = None,
    new_title: str,
    new_subject: str | None = None,
    new_category: str | None = None,
) -> dict[str, Any]:
    clean_title = re.sub(r"\s+", " ", str(new_title or "").strip())
    if not clean_title:
        raise ValueError("New PDF title cannot be empty.")
    if len(clean_title) > 160:
        clean_title = clean_title[:160]

    con = db._connect_app()
    try:
        tbl, cmap = _discover_pdf_table(con)
        if not tbl:
            raise ValueError("PDF store table not found in database.")

        id_col = cmap["id"]
        t_col = cmap["title"]
        row = None
        if pdf_id is not None and str(pdf_id).strip():
            row = con.execute(f"SELECT * FROM {tbl} WHERE CAST({id_col} AS TEXT)=?", (str(pdf_id).strip(),)).fetchone()
        if row is None and old_title and str(old_title).strip():
            row = con.execute(
                f"SELECT * FROM {tbl} WHERE LOWER(TRIM({t_col}))=?",
                (str(old_title).strip().lower(),),
            ).fetchone()
        if row is None:
            raise ValueError("PDF record not found. Refresh the PDFs tab and try again.")

        target_id = row[id_col]
        sets = [f"{t_col}=?"]
        params: list[Any] = [clean_title]

        if new_subject and str(new_subject).strip() and cmap["subject"]:
            sets.append(f"{cmap['subject']}=?")
            params.append(str(new_subject).strip()[:60])
        if new_category and str(new_category).strip() and cmap["category"]:
            sets.append(f"{cmap['category']}=?")
            params.append(str(new_category).strip()[:60])

        params.append(target_id)
        con.execute(f"UPDATE {tbl} SET {', '.join(sets)} WHERE {id_col}=?", params)
        con.commit()

        updated = dict(con.execute(f"SELECT * FROM {tbl} WHERE {id_col}=?", (target_id,)).fetchone())
        return {
            "ok": True,
            "pdf": {
                "id": str(updated.get(id_col, "")),
                "title": str(updated.get(t_col, clean_title)),
                "subject": str(updated.get(cmap["subject"], "")) if cmap["subject"] else "",
                "category": str(updated.get(cmap["category"], "")) if cmap["category"] else "",
            },
        }
    finally:
        con.close()
