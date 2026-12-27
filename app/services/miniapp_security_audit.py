# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v15.0 — App Lock Password Engine & Deep Member Activity Audit (7d / 30d / All Time)."""
from __future__ import annotations

from datetime import datetime, timedelta
import json
import logging
import random
import re
import sqlite3
import time
from typing import Any
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")


def _now_ist() -> datetime:
    return datetime.now(IST)


def _fmt_ist_nice(iso_str: str) -> tuple[str, str]:
    if not iso_str:
        return ("", "")
    try:
        dt = datetime.fromisoformat(str(iso_str).replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(IST)
        return (dt.strftime("%d %b %Y"), dt.strftime("%I:%M %p").lstrip("0"))
    except Exception:
        s = str(iso_str)
        return (s[:10], s[11:16] if len(s) >= 16 else "")


def ensure_security_audit_tables(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = db._connect_app()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS user_app_locks (
                user_id INTEGER PRIMARY KEY,
                enabled INTEGER DEFAULT 0,
                password_plain TEXT DEFAULT '',
                recovery_email TEXT DEFAULT '',
                prompt_seen INTEGER DEFAULT 0,
                otp_code TEXT DEFAULT '',
                otp_expires_ts REAL DEFAULT 0,
                failed_attempts INTEGER DEFAULT 0,
                last_unlocked_at TEXT DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS user_activity_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                action TEXT NOT NULL,
                title TEXT DEFAULT '',
                details TEXT DEFAULT '',
                meta_json TEXT DEFAULT '{}',
                event_date TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_ual_user_dt ON user_activity_log(user_id, event_date DESC, id DESC);
            CREATE INDEX IF NOT EXISTS idx_ual_dt ON user_activity_log(event_date DESC, id DESC);
        """)
        if own:
            con.commit()
    finally:
        if own:
            con.close()


# ==============================================================================
# UNIFIED ACTIVITY LOGGER
# ==============================================================================
def log_user_activity(
    user_id: int,
    *,
    category: str,
    action: str,
    title: str = "",
    details: str = "",
    meta: dict[str, Any] | None = None,
) -> None:
    try:
        uid = int(user_id)
        if uid <= 0:
            return
        now_dt = _now_ist()
        con = db._connect_app()
        try:
            ensure_security_audit_tables(con)
            # Avoid spamming identical app_open logs within 5 minutes
            if action == "app_open":
                prev = con.execute(
                    "SELECT created_at FROM user_activity_log WHERE user_id=? AND action='app_open' ORDER BY id DESC LIMIT 1",
                    (uid,),
                ).fetchone()
                if prev and prev["created_at"]:
                    try:
                        pdt = datetime.fromisoformat(str(prev["created_at"]).replace("Z", "+00:00"))
                        if pdt.tzinfo is None:
                            pdt = pdt.replace(tzinfo=IST)
                        if (now_dt - pdt).total_seconds() < 300:
                            return
                    except Exception:
                        pass
            con.execute(
                """
                INSERT INTO user_activity_log (
                    user_id, category, action, title, details, meta_json, event_date, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    str(category or "general")[:32],
                    str(action or "event")[:48],
                    str(title or "")[:140],
                    str(details or "")[:280],
                    json.dumps(meta or {}, ensure_ascii=False)[:600],
                    now_dt.date().isoformat(),
                    now_dt.isoformat(timespec="seconds"),
                ),
            )
            con.commit()
        finally:
            con.close()
    except Exception as exc:
        logger.debug("log_user_activity error: %s", exc)


# ==============================================================================
# USER APP LOCK / PASSWORD ENGINE
# ==============================================================================
def _validate_email_optional(email: str | None) -> str:
    em = str(email or "").strip()
    if not em:
        return ""
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", em) or len(em) > 120:
        raise ValueError("Please enter a valid recovery email (or leave it blank).")
    return em


def _mask_email(email: str) -> str:
    em = str(email or "").strip()
    if "@" not in em:
        return ""
    local, dom = em.split("@", 1)
    if len(local) <= 2:
        return f"{local[:1]}••@{dom}"
    return f"{local[:2]}•••{local[-1:]}@{dom}"


def get_lock_status_for_user(user_id: int, *, include_secret: bool = False) -> dict[str, Any]:
    uid = int(user_id)
    con = db._connect_app()
    try:
        ensure_security_audit_tables(con)
        row = con.execute("SELECT * FROM user_app_locks WHERE user_id=?", (uid,)).fetchone()
        if not row:
            out = {
                "has_password": False,
                "enabled": False,
                "prompt_seen": False,
                "recovery_email": "",
                "masked_email": "",
                "last_unlocked_at": "",
                "updated_at": "",
            }
            if include_secret:
                out["password"] = ""
            return out
        d = dict(row)
        pw = str(d.get("password_plain") or "")
        em = str(d.get("recovery_email") or "")
        has_pw = len(pw) > 0
        out = {
            "has_password": has_pw,
            "enabled": bool(d.get("enabled")) and has_pw,
            "prompt_seen": bool(d.get("prompt_seen")) or has_pw,
            "recovery_email": em,
            "masked_email": _mask_email(em),
            "last_unlocked_at": str(d.get("last_unlocked_at") or ""),
            "updated_at": str(d.get("updated_at") or ""),
        }
        if include_secret:
            out["password"] = pw
        return out
    finally:
        con.close()


def mark_lock_prompt_seen(user_id: int) -> dict[str, Any]:
    uid = int(user_id)
    now_s = _now_ist().isoformat(timespec="seconds")
    con = db._connect_app()
    try:
        ensure_security_audit_tables(con)
        con.execute(
            """
            INSERT INTO user_app_locks (user_id, enabled, password_plain, recovery_email, prompt_seen, updated_at)
            VALUES (?, 0, '', '', 1, ?)
            ON CONFLICT(user_id) DO UPDATE SET prompt_seen=1, updated_at=excluded.updated_at
            """,
            (uid, now_s),
        )
        con.commit()
    finally:
        con.close()
    return get_lock_status_for_user(uid)


def setup_or_change_password(
    user_id: int,
    *,
    new_password: str,
    current_password: str = "",
    recovery_email: str | None = None,
    enable: bool = True,
    bypass_current_check: bool = False,
) -> dict[str, Any]:
    uid = int(user_id)
    new_pw = str(new_password or "").strip()
    if len(new_pw) < 4 or len(new_pw) > 32:
        raise ValueError("Password must be 4 to 32 characters long.")

    em = _validate_email_optional(recovery_email) if recovery_email is not None else None
    now_s = _now_ist().isoformat(timespec="seconds")

    con = db._connect_app()
    try:
        ensure_security_audit_tables(con)
        row = con.execute("SELECT * FROM user_app_locks WHERE user_id=?", (uid,)).fetchone()
        existing_pw = str(row["password_plain"] or "") if row else ""
        if existing_pw and not bypass_current_check:
            if str(current_password or "").strip() != existing_pw:
                raise ValueError("Current password is incorrect.")

        final_email = em if em is not None else (str(row["recovery_email"] or "") if row else "")
        con.execute(
            """
            INSERT INTO user_app_locks (
                user_id, enabled, password_plain, recovery_email, prompt_seen,
                otp_code, otp_expires_ts, failed_attempts, last_unlocked_at, updated_at
            ) VALUES (?, ?, ?, ?, 1, '', 0, 0, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                enabled=excluded.enabled,
                password_plain=excluded.password_plain,
                recovery_email=excluded.recovery_email,
                prompt_seen=1,
                otp_code='',
                otp_expires_ts=0,
                failed_attempts=0,
                last_unlocked_at=excluded.last_unlocked_at,
                updated_at=excluded.updated_at
            """,
            (uid, 1 if enable else 0, new_pw, final_email, now_s, now_s),
        )
        con.commit()
    finally:
        con.close()

    action_tag = "password_changed" if existing_pw else "password_set"
    log_user_activity(
        uid,
        category="security",
        action=action_tag,
        title="App Lock Password Updated" if existing_pw else "App Lock Password Created",
        details=f"Lock {'ON' if enable else 'OFF'}" + (f" · Email: {final_email}" if final_email else ""),
    )
    return get_lock_status_for_user(uid)


def update_recovery_email(user_id: int, recovery_email: str) -> dict[str, Any]:
    uid = int(user_id)
    em = _validate_email_optional(recovery_email)
    now_s = _now_ist().isoformat(timespec="seconds")
    con = db._connect_app()
    try:
        ensure_security_audit_tables(con)
        con.execute(
            """
            INSERT INTO user_app_locks (user_id, enabled, password_plain, recovery_email, prompt_seen, updated_at)
            VALUES (?, 0, '', ?, 1, ?)
            ON CONFLICT(user_id) DO UPDATE SET recovery_email=excluded.recovery_email, updated_at=excluded.updated_at
            """,
            (uid, em, now_s),
        )
        con.commit()
    finally:
        con.close()
    log_user_activity(uid, category="security", action="email_updated", title="Recovery Email Updated", details=em or "Cleared")
    return get_lock_status_for_user(uid)


def toggle_user_lock(user_id: int, enabled: bool, *, password: str = "", bypass_check: bool = False) -> dict[str, Any]:
    uid = int(user_id)
    now_s = _now_ist().isoformat(timespec="seconds")
    con = db._connect_app()
    try:
        ensure_security_audit_tables(con)
        row = con.execute("SELECT * FROM user_app_locks WHERE user_id=?", (uid,)).fetchone()
        existing_pw = str(row["password_plain"] or "") if row else ""
        if not existing_pw:
            raise ValueError("Please set a password first before turning App Lock ON.")
        if not enabled and not bypass_check:
            if password and str(password).strip() != existing_pw:
                raise ValueError("Incorrect password.")
        con.execute(
            "UPDATE user_app_locks SET enabled=?, updated_at=? WHERE user_id=?",
            (1 if enabled else 0, now_s, uid),
        )
        con.commit()
    finally:
        con.close()
    log_user_activity(
        uid,
        category="security",
        action="lock_toggled",
        title=f"App Lock Turned {'ON' if enabled else 'OFF'}",
        details="Updated from Profile" if not bypass_check else "Updated by Owner",
    )
    return get_lock_status_for_user(uid)


def verify_user_password(user_id: int, password: str) -> dict[str, Any]:
    uid = int(user_id)
    pw_in = str(password or "").strip()
    now_s = _now_ist().isoformat(timespec="seconds")
    con = db._connect_app()
    try:
        ensure_security_audit_tables(con)
        row = con.execute("SELECT * FROM user_app_locks WHERE user_id=?", (uid,)).fetchone()
        if not row or not bool(row["enabled"]) or not str(row["password_plain"] or ""):
            return {"ok": True, "unlocked": True}
        if pw_in == str(row["password_plain"]):
            con.execute(
                "UPDATE user_app_locks SET failed_attempts=0, last_unlocked_at=?, updated_at=? WHERE user_id=?",
                (now_s, now_s, uid),
            )
            con.commit()
            log_user_activity(uid, category="security", action="app_unlocked", title="Unlocked App Lock", details="Correct password entered")
            return {"ok": True, "unlocked": True}
        fails = int(row["failed_attempts"] or 0) + 1
        con.execute("UPDATE user_app_locks SET failed_attempts=?, updated_at=? WHERE user_id=?", (fails, now_s, uid))
        con.commit()
        return {"ok": False, "unlocked": False, "failed_attempts": fails, "error": "Incorrect password. Try again or tap Forgot Password."}
    finally:
        con.close()


def create_forgot_otp(user_id: int) -> dict[str, Any]:
    uid = int(user_id)
    code = f"{random.randint(100000, 999999)}"
    exp_ts = time.time() + 600  # 10 minutes
    now_s = _now_ist().isoformat(timespec="seconds")
    con = db._connect_app()
    try:
        ensure_security_audit_tables(con)
        row = con.execute("SELECT recovery_email FROM user_app_locks WHERE user_id=?", (uid,)).fetchone()
        if not row:
            raise ValueError("No password is set on your account.")
        con.execute(
            "UPDATE user_app_locks SET otp_code=?, otp_expires_ts=?, updated_at=? WHERE user_id=?",
            (code, exp_ts, now_s, uid),
        )
        con.commit()
        em = str(row["recovery_email"] or "")
    finally:
        con.close()
    log_user_activity(uid, category="security", action="otp_requested", title="Forgot Password OTP Requested", details="6-digit recovery OTP generated")
    return {"otp_code": code, "masked_email": _mask_email(em), "expires_in_min": 10}


def reset_password_with_otp(user_id: int, otp_code: str, new_password: str) -> dict[str, Any]:
    uid = int(user_id)
    code_in = re.sub(r"\s+", "", str(otp_code or ""))
    new_pw = str(new_password or "").strip()
    if len(new_pw) < 4 or len(new_pw) > 32:
        raise ValueError("New password must be 4 to 32 characters long.")

    con = db._connect_app()
    try:
        ensure_security_audit_tables(con)
        row = con.execute("SELECT otp_code, otp_expires_ts FROM user_app_locks WHERE user_id=?", (uid,)).fetchone()
        if not row or not str(row["otp_code"] or ""):
            raise ValueError("Please request a new OTP code first.")
        if time.time() > float(row["otp_expires_ts"] or 0):
            raise ValueError("OTP expired. Please request a fresh OTP code.")
        if code_in != str(row["otp_code"]):
            raise ValueError("Invalid OTP code. Check the 6-digit code in your Telegram DM.")
    finally:
        con.close()

    res = setup_or_change_password(uid, new_password=new_pw, enable=True, bypass_current_check=True)
    log_user_activity(uid, category="security", action="password_reset_otp", title="Password Reset via Telegram OTP", details="Account unlocked cleanly")
    return res


def owner_manage_user_lock(
    target_user_id: int,
    *,
    action: str,
    new_password: str = "",
) -> dict[str, Any]:
    uid = int(target_user_id)
    act = str(action or "").strip().lower()
    now_s = _now_ist().isoformat(timespec="seconds")

    if act == "toggle_on":
        return {"ok": True, "lock": toggle_user_lock(uid, True, bypass_check=True), "message": "User App Lock turned ON."}
    if act == "toggle_off":
        return {"ok": True, "lock": toggle_user_lock(uid, False, bypass_check=True), "message": "User App Lock turned OFF."}
    if act == "set_password":
        st = setup_or_change_password(uid, new_password=new_password, enable=True, bypass_current_check=True)
        return {"ok": True, "lock": get_lock_status_for_user(uid, include_secret=True), "message": "User password updated by Owner."}
    if act == "remove_password":
        con = db._connect_app()
        try:
            ensure_security_audit_tables(con)
            con.execute(
                "UPDATE user_app_locks SET enabled=0, password_plain='', otp_code='', otp_expires_ts=0, updated_at=? WHERE user_id=?",
                (now_s, uid),
            )
            con.commit()
        finally:
            con.close()
        log_user_activity(uid, category="security", action="password_removed_owner", title="App Lock Removed by Owner", details="Password cleared")
        return {"ok": True, "lock": get_lock_status_for_user(uid, include_secret=True), "message": "User password removed & lock disabled."}
    raise ValueError("Invalid lock action")


def get_all_user_locks_map() -> dict[int, dict[str, Any]]:
    con = db._connect_app()
    try:
        ensure_security_audit_tables(con)
        rows = con.execute("SELECT * FROM user_app_locks").fetchall()
        out: dict[int, dict[str, Any]] = {}
        for r in rows:
            d = dict(r)
            pw = str(d.get("password_plain") or "")
            out[int(d["user_id"])] = {
                "has_password": bool(pw),
                "enabled": bool(d.get("enabled")) and bool(pw),
                "password": pw,
                "recovery_email": str(d.get("recovery_email") or ""),
                "last_unlocked_at": str(d.get("last_unlocked_at") or ""),
            }
        return out
    finally:
        con.close()


# ==============================================================================
# DEEP MEMBER ACTIVITY & GLOBAL ACTIVITY AUDIT (LAST 7 DAYS / 30 DAYS / ALL TIME)
# ==============================================================================
def _cutoff_date_for_range(range_key: str) -> str:
    rk = str(range_key or "30d").strip().lower()
    today = _now_ist().date()
    if rk in ("7d", "7", "week"):
        return (today - timedelta(days=6)).isoformat()
    if rk in ("30d", "30", "month"):
        return (today - timedelta(days=29)).isoformat()
    return ""  # all time


def get_member_detailed_audit(
    user_id: int,
    *,
    range_key: str = "30d",
    category: str = "all",
    limit: int = 120,
) -> dict[str, Any]:
    """Return full Owner Inspector dossier for one user:
    - Profile + Pass + Lock Password & Email (Owner-only)
    - Period KPIs (7d / 30d / All Time): Questions, Accuracy, Points, Sessions, Mocks, Flash, QOTD, Focus mins, Library/Orders
    - Subject breakdown in selected timeframe
    - Chronological Activity Timeline ("kisne kya kiya, kab kiya") with exact IST Date & Time!
    """
    uid = int(user_id)
    u = db.ensure_user(uid)
    cutoff_d = _cutoff_date_for_range(range_key)
    lock_info = get_lock_status_for_user(uid, include_secret=True)

    con = db._connect_app()
    try:
        ensure_security_audit_tables(con)
        if hasattr(db, "_ensure_practice_sessions_table"):
            db._ensure_practice_sessions_table(con)

        # 1) Period Answers & Subject Breakdown
        if cutoff_d:
            ua_agg = con.execute(
                "SELECT COUNT(*) AS tot, COALESCE(SUM(is_correct),0) AS cor, COUNT(DISTINCT answered_date) AS days "
                "FROM user_answers WHERE user_id=? AND answered_date >= ?",
                (uid, cutoff_d),
            ).fetchone()
            sub_rows = con.execute(
                "SELECT subject, COUNT(*) AS tot, COALESCE(SUM(is_correct),0) AS cor "
                "FROM user_answers WHERE user_id=? AND answered_date >= ? AND subject != '' GROUP BY subject ORDER BY tot DESC",
                (uid, cutoff_d),
            ).fetchall()
        else:
            ua_agg = con.execute(
                "SELECT COUNT(*) AS tot, COALESCE(SUM(is_correct),0) AS cor, COUNT(DISTINCT answered_date) AS days "
                "FROM user_answers WHERE user_id=?",
                (uid,),
            ).fetchone()
            sub_rows = con.execute(
                "SELECT subject, COUNT(*) AS tot, COALESCE(SUM(is_correct),0) AS cor "
                "FROM user_answers WHERE user_id=? AND subject != '' GROUP BY subject ORDER BY tot DESC",
                (uid,),
            ).fetchall()

        tot_q = int(ua_agg["tot"] or 0)
        cor_q = int(ua_agg["cor"] or 0)
        wrg_q = max(0, tot_q - cor_q)
        acc_pct = round((cor_q / tot_q) * 100) if tot_q > 0 else 0
        active_days = int(ua_agg["days"] or 0)

        subjects_breakdown = [
            {
                "subject": str(r["subject"]),
                "answered": int(r["tot"]),
                "correct": int(r["cor"]),
                "accuracy": round((int(r["cor"]) / max(1, int(r["tot"]))) * 100),
            }
            for r in sub_rows
        ]

        # 2) Build rich unified chronological timeline across ALL app tables!
        timeline: list[dict[str, Any]] = []

        def _push(cat: str, icon: str, title: str, details: str, ts_iso: str, extra: str = ""):
            d_lbl, t_lbl = _fmt_ist_nice(ts_iso)
            timeline.append({
                "category": cat,
                "icon": icon,
                "title": title,
                "details": details,
                "extra": extra,
                "timestamp": ts_iso or "",
                "date_label": d_lbl,
                "time_label": t_lbl,
            })

        # A) Practice Sessions
        ps_q = "SELECT * FROM practice_sessions WHERE user_id=?" + (" AND played_date >= ?" if cutoff_d else "") + " ORDER BY id DESC LIMIT 60"
        ps_rows = con.execute(ps_q, (uid, cutoff_d) if cutoff_d else (uid,)).fetchall()
        for r in ps_rows:
            _push(
                "practice", "📖",
                f"Practice: {r['title']}",
                f"{r['correct_count']}✓ / {r['wrong_count']}✗ / {r['skipped_count']} skip · {r['accuracy_pct']}% acc · {r['score']:+d} pts",
                str(r["finished_at"] or r["started_at"] or ""),
                str(r["mode"] or "practice").upper(),
            )

        # B) Mock Tests
        ma_q = (
            "SELECT a.id, a.test_id, t.title, a.score, a.correct_count, a.wrong_count, a.skipped_count, a.total_questions, a.duration_used_sec, a.created_at, a.status "
            "FROM mock_attempts a LEFT JOIN mock_tests t ON a.test_id=t.id WHERE a.user_id=?"
            + (" AND substr(a.created_at,1,10) >= ?" if cutoff_d else "")
            + " ORDER BY a.id DESC LIMIT 40"
        )
        ma_rows = con.execute(ma_q, (uid, cutoff_d) if cutoff_d else (uid,)).fetchall()
        for r in ma_rows:
            _push(
                "mock", "📝",
                f"Mock Test: {r['title'] or r['test_id']}",
                f"Score {int(r['score'] or 0):+d} · {r['correct_count']}✓ / {r['wrong_count']}✗ / {r['skipped_count']} skip ({r['status']})",
                str(r["created_at"] or ""),
                "NTA MOCK",
            )

        # C) Flash Quiz Runs
        fl_rows = []
        try:
            fl_q = "SELECT * FROM flash_runs WHERE user_id=?" + (" AND played_date >= ?" if cutoff_d else "") + " ORDER BY id DESC LIMIT 40"
            fl_rows = con.execute(fl_q, (uid, cutoff_d) if cutoff_d else (uid,)).fetchall()
            for r in fl_rows:
                _push(
                    "flash", "⚡",
                    f"Flash Quiz: {r['subject']}",
                    f"Score {r['score']} · {r['correct_count']}/{r['total_questions']} right · Streak {r['best_streak']} · +{r['coins_earned']} coins",
                    str(r["created_at"] or ""),
                    f"{r['pace_sec']}s PACE",
                )
        except Exception:
            pass

        # D) Question of the Day
        qotd_q = "SELECT * FROM qotd_log WHERE user_id=?" + (" AND qotd_date >= ?" if cutoff_d else "") + " ORDER BY answered_at DESC LIMIT 35"
        qotd_rows = con.execute(qotd_q, (uid, cutoff_d) if cutoff_d else (uid,)).fetchall()
        for r in qotd_rows:
            _push(
                "qotd", "💡",
                f"QOTD ({r['qotd_date']}): {'Correct ✓' if r['is_correct'] else 'Wrong ✕'}",
                f"Picked Option {r['selected_option']} · {int(r['points'] or 0):+d} pts (Q#{r['question_id']})",
                str(r["answered_at"] or ""),
                "QOTD",
            )

        # E) Focus Timer Logs
        foc_q = "SELECT * FROM focus_logs WHERE user_id=?" + (" AND logged_date >= ?" if cutoff_d else "") + " ORDER BY id DESC LIMIT 35"
        foc_rows = con.execute(foc_q, (uid, cutoff_d) if cutoff_d else (uid,)).fetchall()
        focus_mins = sum(int(r["minutes"] or 0) for r in foc_rows)
        for r in foc_rows:
            _push(
                "focus", "⏱",
                f"Focus Session: {r['minutes']} min ({r['subject']})",
                f"Integrity: {r['integrity_pct'] if 'integrity_pct' in r.keys() and r['integrity_pct'] is not None else 100}%",
                str(r["created_at"] or ""),
                "FOCUS",
            )

        # F) Store / Library PDFs & Purchases & UPI Payments
        lib_q = (
            "SELECT l.item_id, l.acquired_via, l.added_at, s.title, s.subject "
            "FROM user_library l LEFT JOIN store_items s ON l.item_id=s.id WHERE l.user_id=?"
            + (" AND substr(l.added_at,1,10) >= ?" if cutoff_d else "")
            + " ORDER BY l.added_at DESC LIMIT 30"
        )
        lib_rows = con.execute(lib_q, (uid, cutoff_d) if cutoff_d else (uid,)).fetchall()
        for r in lib_rows:
            _push(
                "store", "📚",
                f"PDF Added: {r['title'] or r['item_id']}",
                f"{r['subject'] or 'Library'} · via {r['acquired_via']}",
                str(r["added_at"] or ""),
                "PDF",
            )

        pur_q = (
            "SELECT item_type, item_id, method, amount_label, purchased_at FROM user_item_purchases WHERE user_id=?"
            + (" AND substr(purchased_at,1,10) >= ?" if cutoff_d else "")
            + " ORDER BY purchased_at DESC LIMIT 30"
        )
        pur_rows = con.execute(pur_q, (uid, cutoff_d) if cutoff_d else (uid,)).fetchall()
        for r in pur_rows:
            _push(
                "store", "💳",
                f"Unlocked {str(r['item_type']).upper()}: {r['item_id']}",
                f"via {r['method']} · {r['amount_label'] or 'Paid'}",
                str(r["purchased_at"] or ""),
                "ORDER",
            )

        pay_q = (
            "SELECT target_label, amount_label, utr_ref, status, created_at FROM payment_requests WHERE user_id=?"
            + (" AND substr(created_at,1,10) >= ?" if cutoff_d else "")
            + " ORDER BY id DESC LIMIT 20"
        )
        pay_rows = con.execute(pay_q, (uid, cutoff_d) if cutoff_d else (uid,)).fetchall()
        for r in pay_rows:
            _push(
                "store", "🧾",
                f"UPI Submitted: {r['target_label']} ({r['amount_label']})",
                f"UTR: {r['utr_ref']} · Status: {str(r['status']).upper()}",
                str(r["created_at"] or ""),
                str(r["status"]).upper(),
            )

        # G) Explicit Audit Log Events (App Opens, Unlocks, Password Changes, PDF Reads, etc.)
        al_q = "SELECT * FROM user_activity_log WHERE user_id=?" + (" AND event_date >= ?" if cutoff_d else "") + " ORDER BY id DESC LIMIT 80"
        al_rows = con.execute(al_q, (uid, cutoff_d) if cutoff_d else (uid,)).fetchall()
        for r in al_rows:
            cat_i = str(r["category"] or "general").lower()
            ico = {"security": "🔐", "pdf": "📄", "app": "🚀", "store": "🛍", "practice": "📖"}.get(cat_i, "⚡")
            _push(
                cat_i if cat_i != "app" else "security",
                ico,
                str(r["title"] or r["action"]),
                str(r["details"] or ""),
                str(r["created_at"] or ""),
                str(r["action"] or "").upper(),
            )

        # Also fetch all purchases & mock attempts for quick inspector compatibility
        all_purchases = [dict(r) for r in con.execute("SELECT item_type, item_id, method, amount_label, purchased_at FROM user_item_purchases WHERE user_id=? ORDER BY purchased_at DESC LIMIT 20", (uid,)).fetchall()]
        all_attempts = [dict(r) for r in con.execute("SELECT a.id, a.test_id, t.title, a.score, a.correct_count, a.wrong_count, a.created_at FROM mock_attempts a LEFT JOIN mock_tests t ON a.test_id=t.id WHERE a.user_id=? AND a.status='submitted' ORDER BY a.id DESC LIMIT 10", (uid,)).fetchall()]
    finally:
        con.close()

    # Filter & Sort timeline newest-first
    cat_f = str(category or "all").strip().lower()
    if cat_f != "all":
        timeline = [t for t in timeline if t["category"] == cat_f]
    timeline.sort(key=lambda x: x["timestamp"], reverse=True)

    return {
        "range": range_key,
        "user": {
            **u,
            "avatar_url": db.resolve_user_avatar_url(uid, u.get("selected_avatar")),
        },
        "lock": lock_info,
        "stats": {
            "answered": tot_q,
            "correct": cor_q,
            "wrong": wrg_q,
            "accuracy": acc_pct,
            "active_days": active_days,
            "practice_sessions": len(ps_rows),
            "mock_tests": len(ma_rows),
            "flash_runs": len(fl_rows),
            "qotd_count": len(qotd_rows),
            "focus_minutes": focus_mins,
            "orders_count": len(pur_rows) + len(lib_rows),
        },
        "subjects": subjects_breakdown,
        "timeline": timeline[:limit],
        "purchases": all_purchases,
        "attempts": all_attempts,
    }


def get_global_activity_feed(
    *,
    range_key: str = "7d",
    category: str = "all",
    query: str = "",
    limit: int = 120,
) -> dict[str, Any]:
    """Owner-only Global Activity Audit across ALL members (7 Days / 30 Days / All Time)."""
    cutoff_d = _cutoff_date_for_range(range_key)
    q_low = str(query or "").strip().lower()
    cat_f = str(category or "all").strip().lower()

    con = db._connect_app()
    try:
        ensure_security_audit_tables(con)
        if hasattr(db, "_ensure_practice_sessions_table"):
            db._ensure_practice_sessions_table(con)

        # User display name & avatar map
        u_map: dict[int, dict[str, str]] = {}
        for r in con.execute("SELECT user_id, first_name, last_name, username, selected_avatar FROM miniapp_users").fetchall():
            uid = int(r["user_id"])
            disp = db.format_display_name(r["first_name"], r["last_name"], r["username"], uid) if hasattr(db, "format_display_name") else (r["first_name"] or f"User {uid}")
            u_map[uid] = {
                "name": disp,
                "username": str(r["username"] or ""),
                "avatar_url": db.resolve_user_avatar_url(uid, r["selected_avatar"]),
            }

        events: list[dict[str, Any]] = []

        def _add(uid: int, cat: str, icon: str, title: str, details: str, ts_iso: str, tag: str = ""):
            if cat_f != "all" and cat != cat_f:
                return
            ui = u_map.get(uid, {"name": f"User {uid}", "username": "", "avatar_url": db.resolve_user_avatar_url(uid)})
            if q_low:
                hay = f"{uid} {ui['name']} {ui['username']} {title} {details}".lower()
                if q_low not in hay:
                    return
            d_lbl, t_lbl = _fmt_ist_nice(ts_iso)
            events.append({
                "user_id": uid,
                "user_name": ui["name"],
                "username": ui["username"],
                "avatar_url": ui["avatar_url"],
                "category": cat,
                "icon": icon,
                "title": title,
                "details": details,
                "tag": tag,
                "timestamp": ts_iso or "",
                "date_label": d_lbl,
                "time_label": t_lbl,
            })

        # 1) Practice Sessions
        ps_sql = "SELECT user_id, title, mode, correct_count, wrong_count, skipped_count, accuracy_pct, score, finished_at FROM practice_sessions" + (" WHERE played_date >= ?" if cutoff_d else "") + " ORDER BY id DESC LIMIT 120"
        for r in con.execute(ps_sql, (cutoff_d,) if cutoff_d else ()).fetchall():
            _add(int(r["user_id"]), "practice", "📖", f"Practice: {r['title']}", f"{r['correct_count']}✓/{r['wrong_count']}✗ · {r['accuracy_pct']}% · {r['score']:+d} pts", str(r["finished_at"] or ""), str(r["mode"] or "practice").upper())

        # 2) Mock Attempts
        ma_sql = "SELECT a.user_id, t.title, a.test_id, a.score, a.correct_count, a.wrong_count, a.status, a.created_at FROM mock_attempts a LEFT JOIN mock_tests t ON a.test_id=t.id" + (" WHERE substr(a.created_at,1,10) >= ?" if cutoff_d else "") + " ORDER BY a.id DESC LIMIT 80"
        for r in con.execute(ma_sql, (cutoff_d,) if cutoff_d else ()).fetchall():
            _add(int(r["user_id"]), "mock", "📝", f"Mock: {r['title'] or r['test_id']}", f"Score {int(r['score'] or 0):+d} · {r['correct_count']}✓/{r['wrong_count']}✗ ({r['status']})", str(r["created_at"] or ""), "MOCK")

        # 3) Flash Runs
        try:
            fl_sql = "SELECT user_id, subject, score, correct_count, total_questions, best_streak, created_at FROM flash_runs" + (" WHERE played_date >= ?" if cutoff_d else "") + " ORDER BY id DESC LIMIT 80"
            for r in con.execute(fl_sql, (cutoff_d,) if cutoff_d else ()).fetchall():
                _add(int(r["user_id"]), "flash", "⚡", f"Flash Quiz: {r['subject']}", f"Score {r['score']} · {r['correct_count']}/{r['total_questions']} right · Streak {r['best_streak']}", str(r["created_at"] or ""), "FLASH")
        except Exception:
            pass

        # 4) QOTD
        qotd_sql = "SELECT user_id, qotd_date, selected_option, is_correct, points, answered_at FROM qotd_log" + (" WHERE qotd_date >= ?" if cutoff_d else "") + " ORDER BY answered_at DESC LIMIT 80"
        for r in con.execute(qotd_sql, (cutoff_d,) if cutoff_d else ()).fetchall():
            _add(int(r["user_id"]), "qotd", "💡", f"QOTD ({r['qotd_date']}): {'Correct ✓' if r['is_correct'] else 'Wrong ✕'}", f"Option {r['selected_option']} · {int(r['points'] or 0):+d} pts", str(r["answered_at"] or ""), "QOTD")

        # 5) Store / Orders / UPI
        pur_sql = "SELECT user_id, item_type, item_id, method, amount_label, purchased_at FROM user_item_purchases" + (" WHERE substr(purchased_at,1,10) >= ?" if cutoff_d else "") + " ORDER BY purchased_at DESC LIMIT 60"
        for r in con.execute(pur_sql, (cutoff_d,) if cutoff_d else ()).fetchall():
            _add(int(r["user_id"]), "store", "💳", f"Unlocked {str(r['item_type']).upper()}: {r['item_id']}", f"via {r['method']} · {r['amount_label'] or 'Paid'}", str(r["purchased_at"] or ""), "ORDER")

        # 6) Security, App Opens, PDF Reads
        al_sql = "SELECT user_id, category, action, title, details, created_at FROM user_activity_log" + (" WHERE event_date >= ?" if cutoff_d else "") + " ORDER BY id DESC LIMIT 120"
        for r in con.execute(al_sql, (cutoff_d,) if cutoff_d else ()).fetchall():
            cat_i = str(r["category"] or "general").lower()
            ico = {"security": "🔐", "pdf": "📄", "app": "🚀", "store": "🛍"}.get(cat_i, "⚡")
            _add(int(r["user_id"]), "security" if cat_i == "app" else cat_i, ico, str(r["title"] or r["action"]), str(r["details"] or ""), str(r["created_at"] or ""), str(r["action"] or "").upper())

        # Summary KPIs for selected timeframe
        if cutoff_d:
            ans_cnt = int(con.execute("SELECT COUNT(*) FROM user_answers WHERE answered_date >= ?", (cutoff_d,)).fetchone()[0])
            act_users = int(con.execute("SELECT COUNT(DISTINCT user_id) FROM user_answers WHERE answered_date >= ?", (cutoff_d,)).fetchone()[0])
        else:
            ans_cnt = int(con.execute("SELECT COUNT(*) FROM user_answers").fetchone()[0])
            act_users = int(con.execute("SELECT COUNT(DISTINCT user_id) FROM user_answers").fetchone()[0])
        locked_users_cnt = int(con.execute("SELECT COUNT(*) FROM user_app_locks WHERE enabled=1 AND password_plain != ''").fetchone()[0])
    finally:
        con.close()

    events.sort(key=lambda x: x["timestamp"], reverse=True)
    return {
        "range": range_key,
        "summary": {
            "total_events": len(events),
            "answers_in_range": ans_cnt,
            "active_members": act_users,
            "members_with_lock": locked_users_cnt,
        },
        "events": events[:limit],
    }
