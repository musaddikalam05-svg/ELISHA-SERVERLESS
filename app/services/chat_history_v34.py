# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v34.0 — Owner-Only Telegram Chat History Logger, 2-User PNG Chat Card Renderer, Text Transcript & Selective Delete."""
from __future__ import annotations

from datetime import datetime, timedelta
import io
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

RANGE_SECONDS: dict[str, int] = {
    "24h": 24 * 3600,
    "7d": 7 * 24 * 3600,
    "30d": 30 * 24 * 3600,
    "all": 0,
}

RANGE_LABELS: dict[str, str] = {
    "24h": "Last 24 Hours",
    "7d": "Last 7 Days",
    "30d": "Last 30 Days",
    "all": "All Time",
}


def _now_ist() -> datetime:
    return datetime.now(IST)


def _now_iso() -> str:
    return _now_ist().isoformat(timespec="seconds")


def _esc_html(s: Any) -> str:
    return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _fmt_ist_short(iso_or_ts: Any) -> str:
    try:
        if isinstance(iso_or_ts, (int, float)) and iso_or_ts > 0:
            dt = datetime.fromtimestamp(float(iso_or_ts), tz=IST)
        else:
            dt = datetime.fromisoformat(str(iso_or_ts).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            else:
                dt = dt.astimezone(IST)
        return dt.strftime("%d %b · %I:%M %p")
    except Exception:
        return ""


def _fmt_ist_time_only(iso_or_ts: Any) -> str:
    try:
        if isinstance(iso_or_ts, (int, float)) and iso_or_ts > 0:
            dt = datetime.fromtimestamp(float(iso_or_ts), tz=IST)
        else:
            dt = datetime.fromisoformat(str(iso_or_ts).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            else:
                dt = dt.astimezone(IST)
        return dt.strftime("%I:%M %p")
    except Exception:
        return ""


def _fmt_ist_date_only(iso_or_ts: Any) -> str:
    try:
        if isinstance(iso_or_ts, (int, float)) and iso_or_ts > 0:
            dt = datetime.fromtimestamp(float(iso_or_ts), tz=IST)
        else:
            dt = datetime.fromisoformat(str(iso_or_ts).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            else:
                dt = dt.astimezone(IST)
        return dt.strftime("%d %b %Y")
    except Exception:
        return ""


def ensure_chat_history_tables(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = db._connect_app()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS v34_chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                chat_title TEXT DEFAULT '',
                message_id INTEGER DEFAULT 0,
                user_id INTEGER NOT NULL,
                username TEXT DEFAULT '',
                full_name TEXT DEFAULT '',
                text TEXT DEFAULT '',
                media_type TEXT DEFAULT 'text',
                reply_to_msg_id INTEGER DEFAULT 0,
                reply_to_user_id INTEGER DEFAULT 0,
                reply_to_username TEXT DEFAULT '',
                reply_to_name TEXT DEFAULT '',
                reply_to_text TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                ts INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_v34_chat_uid_ts ON v34_chat_messages(user_id, ts);
            CREATE INDEX IF NOT EXISTS idx_v34_chat_rep_ts ON v34_chat_messages(reply_to_user_id, ts);
            CREATE INDEX IF NOT EXISTS idx_v34_chat_uname ON v34_chat_messages(username);
            CREATE INDEX IF NOT EXISTS idx_v34_chat_cid_ts ON v34_chat_messages(chat_id, ts);

            CREATE TABLE IF NOT EXISTS v34_user_directory (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT '',
                full_name TEXT DEFAULT '',
                last_chat_title TEXT DEFAULT '',
                msg_count INTEGER DEFAULT 0,
                last_seen_at TEXT NOT NULL,
                last_ts INTEGER DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_v34_udir_uname ON v34_user_directory(username);
        """)
        if own:
            con.commit()
    finally:
        if own:
            con.close()


# ==============================================================================
# 1) PASSIVE MESSAGE LOGGER (CAPTURES EVERY GROUP/DM MESSAGE & REPLY CONTEXT)
# ==============================================================================
def log_chat_message(
    *,
    chat_id: int,
    chat_title: str = "",
    message_id: int = 0,
    user_id: int,
    username: str = "",
    full_name: str = "",
    text: str = "",
    media_type: str = "text",
    reply_to_msg_id: int = 0,
    reply_to_user_id: int = 0,
    reply_to_username: str = "",
    reply_to_name: str = "",
    reply_to_text: str = "",
    ts: int | None = None,
) -> int:
    uid = int(user_id or 0)
    if uid <= 0:
        return 0
    now_ts = int(ts if ts is not None else time.time())
    now_iso = datetime.fromtimestamp(now_ts, tz=IST).isoformat(timespec="seconds")

    clean_uname = str(username or "").lstrip("@").strip()[:60]
    clean_name = re.sub(r"\s+", " ", str(full_name or "").strip())[:80] or (f"@{clean_uname}" if clean_uname else f"User {uid}")
    clean_text = str(text or "").strip()[:1800]
    clean_rep_uname = str(reply_to_username or "").lstrip("@").strip()[:60]
    clean_rep_name = re.sub(r"\s+", " ", str(reply_to_name or "").strip())[:80]
    clean_rep_text = re.sub(r"\s+", " ", str(reply_to_text or "").strip())[:240]

    con = db._connect_app()
    try:
        ensure_chat_history_tables(con)
        cur = con.execute(
            """
            INSERT INTO v34_chat_messages (
                chat_id, chat_title, message_id, user_id, username, full_name,
                text, media_type, reply_to_msg_id, reply_to_user_id,
                reply_to_username, reply_to_name, reply_to_text, created_at, ts
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(chat_id or 0),
                str(chat_title or "")[:120],
                int(message_id or 0),
                uid,
                clean_uname,
                clean_name,
                clean_text,
                str(media_type or "text")[:24],
                int(reply_to_msg_id or 0),
                int(reply_to_user_id or 0),
                clean_rep_uname,
                clean_rep_name,
                clean_rep_text,
                now_iso,
                now_ts,
            ),
        )
        row_id = int(cur.lastrowid or 0)

        con.execute(
            """
            INSERT INTO v34_user_directory (user_id, username, full_name, last_chat_title, msg_count, last_seen_at, last_ts)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username=CASE WHEN excluded.username != '' THEN excluded.username ELSE v34_user_directory.username END,
                full_name=CASE WHEN excluded.full_name != '' THEN excluded.full_name ELSE v34_user_directory.full_name END,
                last_chat_title=CASE WHEN excluded.last_chat_title != '' THEN excluded.last_chat_title ELSE v34_user_directory.last_chat_title END,
                msg_count=v34_user_directory.msg_count + 1,
                last_seen_at=excluded.last_seen_at,
                last_ts=excluded.last_ts
            """,
            (uid, clean_uname, clean_name, str(chat_title or "")[:120], now_iso, now_ts),
        )
        # Also keep replied-to user indexed in directory if present
        if int(reply_to_user_id or 0) > 0:
            con.execute(
                """
                INSERT INTO v34_user_directory (user_id, username, full_name, last_chat_title, msg_count, last_seen_at, last_ts)
                VALUES (?, ?, ?, ?, 0, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username=CASE WHEN excluded.username != '' THEN excluded.username ELSE v34_user_directory.username END,
                    full_name=CASE WHEN excluded.full_name != '' THEN excluded.full_name ELSE v34_user_directory.full_name END
                """,
                (int(reply_to_user_id), clean_rep_uname, clean_rep_name or f"User {reply_to_user_id}", str(chat_title or "")[:120], now_iso, now_ts),
            )
        con.commit()
        return row_id
    finally:
        con.close()


# ==============================================================================
# 2) USER LOOKUP, CONVERSATION HISTORY QUERY & TOP CHAT PARTNERS
# ==============================================================================
def resolve_user_target(query: str) -> dict[str, Any] | None:
    q = str(query or "").strip()
    if not q:
        return None
    con = db._connect_app()
    try:
        ensure_chat_history_tables(con)
        # 1) Numeric User ID
        digits = re.sub(r"[^0-9]", "", q)
        if q.isdigit() or (len(digits) >= 6 and q.lstrip("#") == digits):
            uid = int(digits)
            row = con.execute("SELECT * FROM v34_user_directory WHERE user_id=?", (uid,)).fetchone()
            if row:
                return dict(row)
            return {"user_id": uid, "username": "", "full_name": f"User {uid}", "msg_count": 0}

        # 2) @username exact match
        clean_u = q.lstrip("@").strip().lower()
        row = con.execute("SELECT * FROM v34_user_directory WHERE LOWER(username)=? LIMIT 1", (clean_u,)).fetchone()
        if row:
            return dict(row)

        # 3) Partial name or username match
        like = f"%{clean_u}%"
        row = con.execute(
            "SELECT * FROM v34_user_directory WHERE LOWER(username) LIKE ? OR LOWER(full_name) LIKE ? ORDER BY last_ts DESC LIMIT 1",
            (like, like),
        ).fetchone()
        return dict(row) if row else None
    finally:
        con.close()


def list_tracked_users(search: str = "", limit: int = 25) -> list[dict[str, Any]]:
    con = db._connect_app()
    try:
        ensure_chat_history_tables(con)
        q = str(search or "").strip().lower().lstrip("@")
        lim = max(1, min(80, int(limit or 25)))
        if q:
            like = f"%{q}%"
            rows = con.execute(
                "SELECT * FROM v34_user_directory WHERE CAST(user_id AS TEXT) LIKE ? OR LOWER(username) LIKE ? OR LOWER(full_name) LIKE ? "
                "ORDER BY last_ts DESC LIMIT ?",
                (like, like, like, lim),
            ).fetchall()
        else:
            rows = con.execute("SELECT * FROM v34_user_directory ORDER BY last_ts DESC LIMIT ?", (lim,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["last_seen_label"] = _fmt_ist_short(d.get("last_ts") or d.get("last_seen_at"))
            out.append(d)
        return out
    finally:
        con.close()


def normalize_range_key(raw: str) -> str:
    low = str(raw or "24h").strip().lower()
    if low in ("24h", "24", "1d", "today", "24hours", "24hr"):
        return "24h"
    if low in ("7d", "7", "week", "7days", "1w"):
        return "7d"
    if low in ("30d", "30", "month", "30days", "1m"):
        return "30d"
    if low in ("all", "full", "forever", "complete"):
        return "all"
    return "24h"


def get_user_chat_history(
    target_user_id: int,
    *,
    range_key: str = "24h",
    partner_user_id: int | None = None,
    chat_id: int | None = None,
    page: int = 1,
    per_page: int = 16,
) -> dict[str, Any]:
    uid = int(target_user_id or 0)
    if uid <= 0:
        raise ValueError("Valid user_id is required.")
    rk = normalize_range_key(range_key)
    sec = RANGE_SECONDS[rk]
    cutoff_ts = int(time.time()) - sec if sec > 0 else 0
    pid = int(partner_user_id) if partner_user_id and int(partner_user_id) > 0 else None
    pg = max(1, int(page or 1))
    pp = max(4, min(60, int(per_page or 16)))

    con = db._connect_app()
    try:
        ensure_chat_history_tables(con)

        # Resolve target user metadata
        urow = con.execute("SELECT * FROM v34_user_directory WHERE user_id=?", (uid,)).fetchone()
        target_info = dict(urow) if urow else {"user_id": uid, "username": "", "full_name": f"User {uid}"}

        partner_info = None
        if pid:
            prow = con.execute("SELECT * FROM v34_user_directory WHERE user_id=?", (pid,)).fetchone()
            partner_info = dict(prow) if prow else {"user_id": pid, "username": "", "full_name": f"User {pid}"}

        # Fetch ALL messages involving target user (sent BY target OR replied TO target!) within timeframe
        where_parts = ["ts >= ?"]
        params: list[Any] = [cutoff_ts]
        if chat_id and int(chat_id) != 0:
            where_parts.append("chat_id = ?")
            params.append(int(chat_id))

        if pid:
            # Strict 2-user conversation filter: User A <-> User B!
            where_parts.append("((user_id = ? AND reply_to_user_id = ?) OR (user_id = ? AND reply_to_user_id = ?))")
            params.extend([uid, pid, pid, uid])
        else:
            where_parts.append("(user_id = ? OR reply_to_user_id = ?)")
            params.extend([uid, uid])

        all_rows = con.execute(
            f"SELECT * FROM v34_chat_messages WHERE {' AND '.join(where_parts)} ORDER BY ts ASC, id ASC",
            params,
        ).fetchall()

        # Compute Top Conversation Partners across the full timeframe (even when filtered!)
        p_where = ["ts >= ?", "(user_id = ? OR reply_to_user_id = ?)"]
        p_params: list[Any] = [cutoff_ts, uid, uid]
        if chat_id and int(chat_id) != 0:
            p_where.append("chat_id = ?")
            p_params.append(int(chat_id))
        partner_rows = con.execute(
            f"SELECT user_id, username, full_name, reply_to_user_id, reply_to_username, reply_to_name "
            f"FROM v34_chat_messages WHERE {' AND '.join(p_where)}",
            p_params,
        ).fetchall()

        partner_tally: dict[int, dict[str, Any]] = {}
        for pr in partner_rows:
            suid = int(pr["user_id"] or 0)
            ruid = int(pr["reply_to_user_id"] or 0)
            if suid == uid and ruid > 0 and ruid != uid:
                other_id = ruid
                other_name = str(pr["reply_to_name"] or pr["reply_to_username"] or f"User {ruid}")
                other_uname = str(pr["reply_to_username"] or "")
            elif ruid == uid and suid > 0 and suid != uid:
                other_id = suid
                other_name = str(pr["full_name"] or pr["username"] or f"User {suid}")
                other_uname = str(pr["username"] or "")
            else:
                continue
            entry = partner_tally.setdefault(
                other_id,
                {"user_id": other_id, "full_name": other_name, "username": other_uname, "count": 0},
            )
            entry["count"] += 1
            if other_name and entry["full_name"].startswith("User "):
                entry["full_name"] = other_name
            if other_uname and not entry["username"]:
                entry["username"] = other_uname

        top_partners = sorted(partner_tally.values(), key=lambda x: -x["count"])[:6]

        # Pagination (page 1 = LATEST messages so Owner immediately sees the newest conversation!)
        total_msgs = len(all_rows)
        total_pages = max(1, (total_msgs + pp - 1) // pp)
        pg = min(pg, total_pages)
        end_idx = max(0, total_msgs - (pg - 1) * pp)
        start_idx = max(0, end_idx - pp)
        page_rows = all_rows[start_idx:end_idx]

        msgs_out = []
        chat_titles: set[str] = set()
        for r in page_rows:
            d = dict(r)
            if d.get("chat_title"):
                chat_titles.add(str(d["chat_title"]))
            d["time_short"] = _fmt_ist_short(d["ts"])
            d["time_only"] = _fmt_ist_time_only(d["ts"])
            d["date_only"] = _fmt_ist_date_only(d["ts"])
            d["is_target"] = int(d["user_id"]) == uid
            msgs_out.append(d)

        # Auto-detect 2-user label if there is a dominant partner or selected partner
        display_partner = partner_info
        if not display_partner and len(top_partners) == 1:
            display_partner = top_partners[0]

        return {
            "ok": True,
            "target": target_info,
            "partner": display_partner,
            "partner_filter_id": pid,
            "range_key": rk,
            "range_label": RANGE_LABELS[rk],
            "chat_title": next(iter(chat_titles), target_info.get("last_chat_title") or "ELISHA Group"),
            "total_messages": total_msgs,
            "page": pg,
            "total_pages": total_pages,
            "top_partners": top_partners,
            "messages": msgs_out,
        }
    finally:
        con.close()


def delete_user_chat_history(
    target_user_id: int,
    *,
    range_key: str = "24h",
    partner_user_id: int | None = None,
    row_id: int | None = None,
) -> dict[str, Any]:
    uid = int(target_user_id or 0)
    con = db._connect_app()
    try:
        ensure_chat_history_tables(con)
        if row_id and int(row_id) > 0:
            cur = con.execute("DELETE FROM v34_chat_messages WHERE id=?", (int(row_id),))
            deleted = int(cur.rowcount or 0)
            con.commit()
            return {"ok": True, "deleted_count": deleted, "scope": f"message #{row_id}"}

        if uid <= 0:
            raise ValueError("Valid user_id required to delete chat history.")

        rk = normalize_range_key(range_key)
        sec = RANGE_SECONDS[rk]
        cutoff_ts = int(time.time()) - sec if sec > 0 else 0
        pid = int(partner_user_id) if partner_user_id and int(partner_user_id) > 0 else None

        if pid:
            cur = con.execute(
                "DELETE FROM v34_chat_messages WHERE ts >= ? AND ((user_id=? AND reply_to_user_id=?) OR (user_id=? AND reply_to_user_id=?))",
                (cutoff_ts, uid, pid, pid, uid),
            )
            scope = f"2-user chat ({uid} <-> {pid}) · {RANGE_LABELS[rk]}"
        else:
            cur = con.execute(
                "DELETE FROM v34_chat_messages WHERE ts >= ? AND (user_id=? OR reply_to_user_id=?)",
                (cutoff_ts, uid, uid),
            )
            scope = f"User {uid} · {RANGE_LABELS[rk]}"

        deleted = int(cur.rowcount or 0)
        # Update cached msg_count in directory
        rem_cnt = int(con.execute("SELECT COUNT(*) FROM v34_chat_messages WHERE user_id=?", (uid,)).fetchone()[0] or 0)
        con.execute("UPDATE v34_user_directory SET msg_count=? WHERE user_id=?", (rem_cnt, uid))
        con.commit()
        return {"ok": True, "deleted_count": deleted, "remaining_count": rem_cnt, "scope": scope}
    finally:
        con.close()


# ==============================================================================
# 3) DEMO / TEST SAMPLE 2-USER CONVERSATION (FOR INSTANT "🧪 Test Card" BUTTON!)
# ==============================================================================
def build_sample_test_history() -> dict[str, Any]:
    now_ts = int(time.time())
    sample_msgs = [
        {
            "id": 9001, "chat_id": -1001, "chat_title": "SCHOLAR'S KINGDOM · NEET 2027",
            "user_id": 20002, "username": "priya_neet", "full_name": "Priya Sharma",
            "text": "Kal subah 10 baje Practice Test-03 ka Physics syllabus kya hai?",
            "media_type": "text", "reply_to_user_id": 0, "reply_to_name": "", "reply_to_text": "",
            "ts": now_ts - 900, "is_target": False,
        },
        {
            "id": 9002, "chat_id": -1001, "chat_title": "SCHOLAR'S KINGDOM · NEET 2027",
            "user_id": 10001, "username": "rahul_air1", "full_name": "Rahul Verma",
            "text": "Units & Measurements aur Motion in a Straight Line complete chapter hai bhai! ELISHA Mini App me View Syllabus me bhi aa gaya hai.",
            "media_type": "text", "reply_to_user_id": 20002, "reply_to_name": "Priya Sharma",
            "reply_to_text": "Kal subah 10 baje Practice Test-03 ka Physics syllabus kya hai?",
            "ts": now_ts - 780, "is_target": True,
        },
        {
            "id": 9003, "chat_id": -1001, "chat_title": "SCHOLAR'S KINGDOM · NEET 2027",
            "user_id": 20002, "username": "priya_neet", "full_name": "Priya Sharma",
            "text": "Oh awesome! Aur Chemistry me Mole Concept + Redox dono revise kar liya tune?",
            "media_type": "text", "reply_to_user_id": 10001, "reply_to_name": "Rahul Verma",
            "reply_to_text": "Units & Measurements aur Motion in a Straight Line complete chapter hai...",
            "ts": now_ts - 620, "is_target": False,
        },
        {
            "id": 9004, "chat_id": -1001, "chat_title": "SCHOLAR'S KINGDOM · NEET 2027",
            "user_id": 10001, "username": "rahul_air1", "full_name": "Rahul Verma",
            "text": "Haan abhi Custom Mix 30 Qs timer ke saath solve kiya — 92% accuracy aayi! Kal 650+ target karte hain.",
            "media_type": "text", "reply_to_user_id": 20002, "reply_to_name": "Priya Sharma",
            "reply_to_text": "Oh awesome! Aur Chemistry me Mole Concept + Redox dono revise kar liya...",
            "ts": now_ts - 420, "is_target": True,
        },
        {
            "id": 9005, "chat_id": -1001, "chat_title": "SCHOLAR'S KINGDOM · NEET 2027",
            "user_id": 20002, "username": "priya_neet", "full_name": "Priya Sharma",
            "text": "Done! Chalo 10 baje live mock me milte hain, all the best!",
            "media_type": "text", "reply_to_user_id": 10001, "reply_to_name": "Rahul Verma",
            "reply_to_text": "Haan abhi Custom Mix 30 Qs timer ke saath solve kiya — 92% accuracy...",
            "ts": now_ts - 210, "is_target": False,
        },
    ]
    for m in sample_msgs:
        m["time_short"] = _fmt_ist_short(m["ts"])
        m["time_only"] = _fmt_ist_time_only(m["ts"])
        m["date_only"] = _fmt_ist_date_only(m["ts"])

    return {
        "ok": True,
        "is_sample": True,
        "target": {"user_id": 10001, "username": "rahul_air1", "full_name": "Rahul Verma"},
        "partner": {"user_id": 20002, "username": "priya_neet", "full_name": "Priya Sharma"},
        "partner_filter_id": 20002,
        "range_key": "24h",
        "range_label": "Last 24 Hours (TEST SAMPLE)",
        "chat_title": "SCHOLAR'S KINGDOM · NEET 2027",
        "total_messages": len(sample_msgs),
        "page": 1,
        "total_pages": 1,
        "top_partners": [{"user_id": 20002, "full_name": "Priya Sharma", "username": "priya_neet", "count": 5}],
        "messages": sample_msgs,
    }


# ==============================================================================
# 4) TELEGRAM HTML TEXT TRANSCRIPT FORMATTER (NON-EXPANDABLE HEADER + EXPANDABLE QUOTES!)
# ==============================================================================
def format_chat_history_text_html(data: dict[str, Any]) -> str:
    target = data.get("target") or {}
    partner = data.get("partner")
    t_name = str(target.get("full_name") or f"User {target.get('user_id', '')}")
    t_u = f" (@{target['username']})" if target.get("username") else ""
    rk_lbl = str(data.get("range_label") or "Last 24 Hours")
    tot = int(data.get("total_messages") or 0)
    pg = int(data.get("page") or 1)
    tpg = int(data.get("total_pages") or 1)
    chat_title = str(data.get("chat_title") or "Group Chat")

    if partner:
        p_name = str(partner.get("full_name") or f"User {partner.get('user_id', '')}")
        title_line = f"💬 <b>{_esc_html(t_name)} ↔ {_esc_html(p_name)}</b>"
    else:
        title_line = f"🕵️ <b>Chat History — {_esc_html(t_name)}</b>{_esc_html(t_u)}"

    partners_list = data.get("top_partners") or []
    partners_str = ", ".join(f"{_esc_html(p['full_name'])} ({p['count']})" for p in partners_list[:4])

    head_lines = [
        f"✨ <b>ELISHA CHAT ARCHIVE</b> · <i>{_esc_html(rk_lbl)}</i>",
        title_line,
        f"🆔 <code>{target.get('user_id', '')}</code> · 📍 {_esc_html(chat_title)}",
        f"📊 <b>Messages:</b> {tot}  |  📄 Page {pg}/{tpg}",
    ]
    if partners_str:
        head_lines.append(f"👥 <b>Talked With:</b> {partners_str}")

    msgs = data.get("messages") or []
    if not msgs:
        return (
            "\n".join(head_lines)
            + "\n\n<blockquote>📭 Is timeframe me koi message record nahi mila.\n"
            "Timeframe badlein (7 Days / 30 Days / All) ya <b>🧪 Test Card</b> tap karke preview dekhein.</blockquote>"
        )

    body_lines: list[str] = []
    for m in msgs:
        who_ico = "🟦" if m.get("is_target") else "🟩"
        sender = str(m.get("full_name") or "User")
        t_lbl = str(m.get("time_short") or "")
        txt = str(m.get("text") or f"[{m.get('media_type', 'media')}]").strip()
        if len(txt) > 220:
            txt = txt[:217].rstrip() + "…"

        entry = [f"{who_ico} <b>{_esc_html(sender)}</b>  <code>[{_esc_html(t_lbl)}]</code>"]
        if m.get("reply_to_name") or m.get("reply_to_text"):
            r_who = str(m.get("reply_to_name") or "User")
            r_snip = str(m.get("reply_to_text") or "message")[:70]
            entry.append(f"   ↳ <i>Replying to {_esc_html(r_who)}:</i> “{_esc_html(r_snip)}”")
        entry.append(f"   {_esc_html(txt)}")
        body_lines.append("\n".join(entry))

    transcript = "\n\n".join(body_lines)
    if len(transcript) > 3250:
        transcript = transcript[:3230].rstrip() + "\n… (use Next Page for more)"

    return (
        "<blockquote>" + "\n".join(head_lines) + "</blockquote>\n\n"
        "<blockquote expandable>" + transcript + "</blockquote>"
    )


# ==============================================================================
# 5) STUDIO-GRADE 2-USER PNG CHAT CARD RENDERER (PILLOW PIL — ZERO EXTERNAL APIS!)
# ==============================================================================
_FONT_CACHE: dict[tuple[bool, int], Any] = {}


def _find_ttf_font(bold: bool = False) -> str | None:
    bold_cands = (
        "/system/fonts/Roboto-Bold.ttf",
        "/system/fonts/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    )
    reg_cands = (
        "/system/fonts/Roboto-Regular.ttf",
        "/system/fonts/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf",
    )
    for p in (bold_cands if bold else reg_cands):
        if os.path.isfile(p):
            return p
    for p in (reg_cands if bold else bold_cands):
        if os.path.isfile(p):
            return p
    return None


def _get_pil_font(size: int, bold: bool = False) -> Any:
    from PIL import ImageFont
    key = (bold, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    fp = _find_ttf_font(bold=bold)
    try:
        fnt = ImageFont.truetype(fp, size) if fp else ImageFont.load_default()
    except Exception:
        fnt = ImageFont.load_default()
    _FONT_CACHE[key] = fnt
    return fnt


def _safe_card_str(s: Any) -> str:
    # Strip characters outside BMP (like 4-byte colour emoji) that bitmap/TTF fonts render as tofu boxes
    raw = str(s or "")
    cleaned = "".join(ch for ch in raw if ord(ch) <= 0x2BFF or (0x0900 <= ord(ch) <= 0x097F))
    cleaned = re.sub(r"[ \t]+", " ", cleaned).strip()
    return cleaned


def _wrap_text_px(draw: Any, text: str, font: Any, max_w: int) -> list[str]:
    lines: list[str] = []
    for raw_para in _safe_card_str(text).splitlines():
        para = raw_para.strip()
        if not para:
            continue
        words = para.split(" ")
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip() if cur else w
            bbox = draw.textbbox((0, 0), cand, font=font)
            if (bbox[2] - bbox[0]) <= max_w:
                cur = cand
            else:
                if cur:
                    lines.append(cur)
                # Break extra-long token if single word exceeds max_w
                if draw.textbbox((0, 0), w, font=font)[2] > max_w:
                    chunk = ""
                    for ch in w:
                        if draw.textbbox((0, 0), chunk + ch, font=font)[2] <= max_w:
                            chunk += ch
                        else:
                            if chunk:
                                lines.append(chunk)
                            chunk = ch
                    cur = chunk
                else:
                    cur = w
        if cur:
            lines.append(cur)
    return lines or ["[media]"]


def render_chat_card_png(data: dict[str, Any]) -> bytes:
    """Render a crisp 1080px Messenger-style 2-User Chat History PNG Card with exact timestamps & reply boxes."""
    from PIL import Image, ImageDraw

    W = 1080
    PAD_X = 44
    HEADER_H = 178
    FOOTER_H = 74
    MAX_BUBBLE_W = 680

    f_brand = _get_pil_font(20, bold=True)
    f_title = _get_pil_font(33, bold=True)
    f_sub   = _get_pil_font(20, bold=False)
    f_pill  = _get_pil_font(18, bold=True)
    f_name  = _get_pil_font(19, bold=True)
    f_body  = _get_pil_font(23, bold=False)
    f_rep   = _get_pil_font(18, bold=False)
    f_time  = _get_pil_font(16, bold=False)
    f_date  = _get_pil_font(17, bold=True)

    target = data.get("target") or {}
    partner = data.get("partner")
    t_name = _safe_card_str(target.get("full_name") or f"User {target.get('user_id', '')}")[:30]
    p_name = _safe_card_str(partner.get("full_name") or "")[:30] if partner else ""
    rk_lbl = _safe_card_str(data.get("range_label") or "Last 24 Hours").upper()
    chat_title = _safe_card_str(data.get("chat_title") or "ELISHA Group")[:42]
    tot_msgs = int(data.get("total_messages") or 0)
    msgs = (data.get("messages") or [])[-12:]  # Render up to 12 crisp bubbles per card so image stays razor sharp!

    # Pass 1: Measure exact height needed using a dummy canvas
    dummy = Image.new("RGB", (W, 100), (11, 17, 32))
    ddraw = ImageDraw.Draw(dummy)

    layout_blocks: list[dict[str, Any]] = []
    cur_y = HEADER_H + 28
    last_date = ""

    if not msgs:
        cur_y += 170
    else:
        for m in msgs:
            d_str = str(m.get("date_only") or "")
            if d_str and d_str != last_date:
                last_date = d_str
                layout_blocks.append({"kind": "date", "y": cur_y, "label": d_str})
                cur_y += 44

            is_right = bool(m.get("is_target"))
            sender = _safe_card_str(m.get("full_name") or "User")[:28]
            msg_txt = _safe_card_str(m.get("text") or f"[{m.get('media_type', 'media')}]")[:380]
            body_lines = _wrap_text_px(ddraw, msg_txt, f_body, MAX_BUBBLE_W - 44)

            rep_lines: list[str] = []
            rep_who = _safe_card_str(m.get("reply_to_name") or "")[:24]
            rep_raw = _safe_card_str(m.get("reply_to_text") or "")[:110]
            if rep_who or rep_raw:
                rep_header = f"Replying to {rep_who}" if rep_who else "Replied message"
                rep_lines = [rep_header] + _wrap_text_px(ddraw, rep_raw or "[message]", f_rep, MAX_BUBBLE_W - 64)[:2]

            # Calculate tight bubble width based on longest line
            max_line_w = max(
                [ddraw.textbbox((0, 0), sender, font=f_name)[2] + 90]
                + [ddraw.textbbox((0, 0), ln, font=f_body)[2] for ln in body_lines]
                + [ddraw.textbbox((0, 0), rl, font=f_rep)[2] + 24 for rl in rep_lines]
            )
            bub_w = min(MAX_BUBBLE_W, max(280, max_line_w + 48))

            rep_h = (len(rep_lines) * 23 + 18) if rep_lines else 0
            body_h = len(body_lines) * 31
            bub_h = 20 + 26 + (rep_h + 10 if rep_h else 0) + body_h + 26

            layout_blocks.append({
                "kind": "bubble",
                "y": cur_y,
                "w": bub_w,
                "h": bub_h,
                "is_right": is_right,
                "sender": sender,
                "rep_lines": rep_lines,
                "rep_h": rep_h,
                "body_lines": body_lines,
                "time_lbl": _safe_card_str(m.get("time_only") or m.get("time_short") or ""),
            })
            cur_y += bub_h + 18

    H = max(560, cur_y + FOOTER_H + 20)
    img = Image.new("RGB", (W, H), (11, 17, 32))
    draw = ImageDraw.Draw(img)

    # Subtle vertical midnight gradient background (#0b1120 -> #101b33)
    for yy in range(H):
        ratio = yy / max(1, H - 1)
        r = int(11 + 6 * ratio)
        g = int(17 + 11 * ratio)
        b = int(32 + 22 * ratio)
        draw.line([(0, yy), (W, yy)], fill=(r, g, b))

    # Top Header Panel (#131f3b with Indigo/Cyan accent bar)
    draw.rectangle([(0, 0), (W, HEADER_H)], fill=(19, 31, 59))
    for xx in range(W):
        ratio = xx / max(1, W - 1)
        rr = int(99 + (6 - 99) * ratio)
        gg = int(102 + (182 - 102) * ratio)
        bb = int(241 + (212 - 241) * ratio)
        draw.line([(xx, HEADER_H - 5), (xx, HEADER_H)], fill=(rr, gg, bb))

    # Top-left Brand Tag & Top-right Timeframe Pill
    draw.rounded_rectangle([(PAD_X, 26), (PAD_X + 270, 60)], radius=17, fill=(30, 41, 78), outline=(56, 189, 248), width=2)
    draw.text((PAD_X + 18, 32), "ELISHA CHAT ARCHIVE", font=f_brand, fill=(56, 189, 248))

    pill_w = draw.textbbox((0, 0), rk_lbl, font=f_pill)[2] + 34
    draw.rounded_rectangle([(W - PAD_X - pill_w, 26), (W - PAD_X, 60)], radius=17, fill=(79, 70, 229))
    draw.text((W - PAD_X - pill_w + 17, 33), rk_lbl, font=f_pill, fill=(255, 255, 255))

    # Header Title: Clearly states 2-User Chat ("User A  <->  User B") or Target User!
    if p_name:
        header_title = f"{t_name}  <->  {p_name}"
        mode_tag = f"2-User Conversation  |  {chat_title}  |  {tot_msgs} msgs"
    else:
        header_title = f"{t_name}  (ID: {target.get('user_id', '')})"
        mode_tag = f"Group Chat Log  |  {chat_title}  |  {tot_msgs} msgs"

    draw.text((PAD_X, 78), header_title[:46], font=f_title, fill=(255, 255, 255))
    draw.text((PAD_X, 126), mode_tag[:74], font=f_sub, fill=(148, 163, 184))

    # Empty state card if no messages
    if not msgs:
        draw.rounded_rectangle([(PAD_X + 60, HEADER_H + 55), (W - PAD_X - 60, HEADER_H + 175)], radius=20, fill=(23, 35, 64), outline=(71, 85, 105), width=2)
        draw.text((PAD_X + 140, HEADER_H + 98), "No messages recorded in this timeframe yet.", font=f_body, fill=(203, 213, 225))
    else:
        for blk in layout_blocks:
            if blk["kind"] == "date":
                lbl = blk["label"]
                tw = draw.textbbox((0, 0), lbl, font=f_date)[2]
                px = (W - tw - 36) // 2
                py = blk["y"]
                draw.rounded_rectangle([(px, py), (px + tw + 36, py + 30)], radius=15, fill=(30, 41, 59))
                draw.text((px + 18, py + 5), lbl, font=f_date, fill=(148, 163, 184))
                continue

            is_r = blk["is_right"]
            bw, bh = blk["w"], blk["h"]
            bx = (W - PAD_X - bw) if is_r else PAD_X
            by = blk["y"]

            # Right bubble (Target User): Rich Indigo (#4338ca); Left bubble (Partner): Slate Navy (#1e293b)
            fill_col = (67, 56, 202) if is_r else (30, 41, 59)
            out_col  = (129, 140, 248) if is_r else (51, 65, 85)
            name_col = (199, 210, 254) if is_r else (56, 189, 248)
            time_col = (199, 210, 254) if is_r else (148, 163, 184)

            draw.rounded_rectangle([(bx, by), (bx + bw, by + bh)], radius=22, fill=fill_col, outline=out_col, width=2)

            # Sender Name & Right-aligned Timestamp on top row inside bubble
            draw.text((bx + 20, by + 15), blk["sender"], font=f_name, fill=name_col)
            tm_w = draw.textbbox((0, 0), blk["time_lbl"], font=f_time)[2]
            draw.text((bx + bw - tm_w - 20, by + 17), blk["time_lbl"], font=f_time, fill=time_col)

            cy = by + 48

            # Quoted Reply Box inside bubble!
            if blk["rep_lines"]:
                rh = blk["rep_h"]
                rep_bg = (49, 46, 129) if is_r else (15, 23, 42)
                bar_col = (56, 189, 248) if is_r else (245, 158, 11)
                draw.rounded_rectangle([(bx + 18, cy), (bx + bw - 18, cy + rh)], radius=12, fill=rep_bg)
                draw.rounded_rectangle([(bx + 18, cy), (bx + 24, cy + rh)], radius=3, fill=bar_col)
                ry = cy + 8
                for ri, rln in enumerate(blk["rep_lines"]):
                    r_col = bar_col if ri == 0 else (203, 213, 225)
                    draw.text((bx + 34, ry), rln, font=f_rep, fill=r_col)
                    ry += 22
                cy += rh + 12

            # Message Text Lines
            for bln in blk["body_lines"]:
                draw.text((bx + 20, cy), bln, font=f_body, fill=(248, 250, 252))
                cy += 31

    # Footer Bar
    fy = H - FOOTER_H
    draw.line([(PAD_X, fy), (W - PAD_X, fy)], fill=(30, 41, 59), width=2)
    gen_str = _now_ist().strftime("%d %b %Y, %I:%M %p IST")
    draw.text((PAD_X, fy + 24), "ELISHA ACADEMY  |  Owner Chat Archive  |  by Musaddik", font=f_pill, fill=(148, 163, 184))
    gw = draw.textbbox((0, 0), gen_str, font=f_time)[2]
    draw.text((W - PAD_X - gw, fy + 26), gen_str, font=f_time, fill=(100, 116, 139))

    out_buf = io.BytesIO()
    img.save(out_buf, format="PNG", optimize=True)
    return out_buf.getvalue()
