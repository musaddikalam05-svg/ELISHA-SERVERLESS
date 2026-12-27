# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v23.0 — Separate Browser Web Auth (Continue with Google + Separate Account Sign-Up/Login)."""
from __future__ import annotations

from datetime import datetime, timedelta
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
import secrets
import sqlite3
from typing import Any
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

# Dedicated high numeric ID namespace so Web Browser accounts NEVER collide with Telegram user IDs!
WEB_UID_BASE = 900_000_000_000
SESSION_TTL_DAYS = 30
COOKIE_NAME = "elisha_web_session"


def _now_ist() -> datetime:
    return datetime.now(IST)


def _now_iso() -> str:
    return _now_ist().isoformat(timespec="seconds")


def _repo_root() -> Path:
    root = getattr(db, "ROOT_DIR", None)
    if root:
        return Path(root)
    return Path(__file__).resolve().parents[2]


def _read_env_var(key: str) -> str:
    val = os.environ.get(key, "").strip()
    if val:
        return val
    env_p = _repo_root() / ".env"
    if env_p.is_file():
        try:
            for raw in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k.strip() == key:
                    return v.strip().strip('"').strip("'")
        except Exception:
            pass
    return ""


def ensure_web_auth_tables(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = db._connect_app()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS v23_web_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                web_user_id INTEGER UNIQUE NOT NULL,
                auth_provider TEXT NOT NULL DEFAULT 'web',
                google_sub TEXT UNIQUE,
                email TEXT UNIQUE,
                username TEXT UNIQUE NOT NULL,
                display_name TEXT NOT NULL,
                photo_url TEXT DEFAULT '',
                password_hash TEXT DEFAULT '',
                password_salt TEXT DEFAULT '',
                is_active INTEGER DEFAULT 1,
                created_at TEXT NOT NULL,
                last_login_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS v23_web_sessions (
                token_hash TEXT PRIMARY KEY,
                web_user_id INTEGER NOT NULL,
                user_agent TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_v23_sess_uid ON v23_web_sessions(web_user_id);

            CREATE TABLE IF NOT EXISTS v23_web_auth_config (
                cfg_key TEXT PRIMARY KEY,
                cfg_value TEXT NOT NULL,
                updated_by INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            );
        """)
        if own:
            con.commit()
    finally:
        if own:
            con.close()


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _hash_password(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    salt = salt_hex or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 200_000)
    return dk.hex(), salt


def _verify_password(password: str, expected_hash: str, salt_hex: str) -> bool:
    if not expected_hash or not salt_hex:
        return False
    try:
        actual, _ = _hash_password(password, salt_hex)
        return hmac.compare_digest(actual, expected_hash)
    except Exception:
        return False


def get_google_client_id() -> str:
    """Return configured Google OAuth Web Client ID (SQLite Owner setting first, then .env)."""
    con = db._connect_app()
    try:
        ensure_web_auth_tables(con)
        row = con.execute("SELECT cfg_value FROM v23_web_auth_config WHERE cfg_key='google_client_id'").fetchone()
        if row and str(row["cfg_value"] or "").strip():
            return str(row["cfg_value"]).strip()
    except Exception:
        pass
    finally:
        con.close()
    return _read_env_var("GOOGLE_CLIENT_ID")


def save_google_client_id(owner_id: int, client_id: str) -> dict[str, Any]:
    cid = str(client_id or "").strip()
    if cid and not cid.endswith(".apps.googleusercontent.com"):
        raise ValueError("Invalid Google Client ID. It must end with .apps.googleusercontent.com")
    con = db._connect_app()
    try:
        ensure_web_auth_tables(con)
        if not cid:
            con.execute("DELETE FROM v23_web_auth_config WHERE cfg_key='google_client_id'")
        else:
            con.execute(
                """
                INSERT INTO v23_web_auth_config (cfg_key, cfg_value, updated_by, updated_at)
                VALUES ('google_client_id', ?, ?, ?)
                ON CONFLICT(cfg_key) DO UPDATE SET
                    cfg_value=excluded.cfg_value,
                    updated_by=excluded.updated_by,
                    updated_at=excluded.updated_at
                """,
                (cid, int(owner_id), _now_iso()),
            )
        con.commit()
    finally:
        con.close()
    return {"ok": True, "google_client_id": cid, "google_enabled": bool(cid)}


def get_public_web_auth_config() -> dict[str, Any]:
    cid = get_google_client_id()
    return {
        "ok": True,
        "google_enabled": bool(cid),
        "google_client_id": cid,
    }


def _row_to_user_dict(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(row)
    uid = int(d["web_user_id"])
    full_name = str(d.get("display_name") or "Scholar").strip()
    parts = full_name.split(" ", 1)
    first = parts[0] or "Scholar"
    last = parts[1] if len(parts) > 1 else ""
    return {
        "id": uid,
        "user_id": uid,
        "first_name": full_name,
        "last_name": last,
        "username": str(d.get("username") or f"web_{d.get('id', 0)}"),
        "email": str(d.get("email") or ""),
        "photo_url": str(d.get("photo_url") or ""),
        "is_owner": False,
        "is_web_user": True,
        "auth_provider": str(d.get("auth_provider") or "web"),
    }


def _sync_web_user_to_app_profile(con: sqlite3.Connection, user_dict: dict[str, Any]) -> None:
    """Best-effort upsert into miniapp's users table if present so profile/streaks/boot render seamlessly."""
    try:
        tables = {str(r[0]) for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for t in ("users", "miniapp_users", "user_profiles"):
            if t not in tables:
                continue
            cols = {str(r[1]) for r in con.execute(f"PRAGMA table_info({t})").fetchall()}
            ucol = "user_id" if "user_id" in cols else ("id" if "id" in cols else None)
            if not ucol:
                continue
            exists = con.execute(f"SELECT 1 FROM {t} WHERE {ucol}=?", (user_dict["user_id"],)).fetchone()
            now = _now_iso()
            if exists:
                upd_map = {}
                if "first_name" in cols:
                    upd_map["first_name"] = user_dict["first_name"]
                if "username" in cols:
                    upd_map["username"] = user_dict["username"]
                if "photo_url" in cols and user_dict.get("photo_url"):
                    upd_map["photo_url"] = user_dict["photo_url"]
                if "updated_at" in cols:
                    upd_map["updated_at"] = now
                if upd_map:
                    sql = ", ".join(f"{k}=?" for k in upd_map)
                    con.execute(f"UPDATE {t} SET {sql} WHERE {ucol}=?", list(upd_map.values()) + [user_dict["user_id"]])
            else:
                ins_map: dict[str, Any] = {ucol: user_dict["user_id"]}
                if "first_name" in cols:
                    ins_map["first_name"] = user_dict["first_name"]
                if "last_name" in cols:
                    ins_map["last_name"] = user_dict.get("last_name", "")
                if "username" in cols:
                    ins_map["username"] = user_dict["username"]
                if "photo_url" in cols:
                    ins_map["photo_url"] = user_dict.get("photo_url", "")
                if "created_at" in cols:
                    ins_map["created_at"] = now
                if "updated_at" in cols:
                    ins_map["updated_at"] = now
                ph = ",".join("?" for _ in ins_map)
                con.execute(f"INSERT OR IGNORE INTO {t} ({', '.join(ins_map.keys())}) VALUES ({ph})", list(ins_map.values()))
    except Exception as exc:
        logger.debug("Optional web user profile sync skipped: %s", exc)


def _create_session(con: sqlite3.Connection, web_user_id: int, user_agent: str = "") -> str:
    raw_token = secrets.token_urlsafe(32)
    t_hash = _hash_token(raw_token)
    now = _now_ist()
    exp = (now + timedelta(days=SESSION_TTL_DAYS)).isoformat(timespec="seconds")
    con.execute(
        "INSERT INTO v23_web_sessions (token_hash, web_user_id, user_agent, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
        (t_hash, int(web_user_id), str(user_agent or "")[:200], now.isoformat(timespec="seconds"), exp),
    )
    # Prune expired sessions occasionally
    con.execute("DELETE FROM v23_web_sessions WHERE expires_at < ?", (now.isoformat(timespec="seconds"),))
    return raw_token


def verify_web_session(raw_token: str) -> dict[str, Any] | None:
    tok = str(raw_token or "").strip()
    if len(tok) < 16:
        return None
    t_hash = _hash_token(tok)
    now_iso = _now_iso()
    con = db._connect_app()
    try:
        ensure_web_auth_tables(con)
        row = con.execute(
            """
            SELECT u.* FROM v23_web_sessions s
            JOIN v23_web_users u ON u.web_user_id = s.web_user_id
            WHERE s.token_hash=? AND s.expires_at > ? AND u.is_active=1
            LIMIT 1
            """,
            (t_hash, now_iso),
        ).fetchone()
        if not row:
            return None
        return _row_to_user_dict(row)
    except Exception:
        return None
    finally:
        con.close()


def revoke_web_session(raw_token: str) -> None:
    tok = str(raw_token or "").strip()
    if not tok:
        return
    con = db._connect_app()
    try:
        ensure_web_auth_tables(con)
        con.execute("DELETE FROM v23_web_sessions WHERE token_hash=?", (_hash_token(tok),))
        con.commit()
    finally:
        con.close()


def _make_unique_username(con: sqlite3.Connection, seed: str) -> str:
    base = re.sub(r"[^a-z0-9_]+", "", str(seed or "").lower().replace(" ", "_").replace(".", "_"))[:22]
    if len(base) < 3:
        base = "scholar"
    cand = base
    n = 1
    while con.execute("SELECT 1 FROM v23_web_users WHERE LOWER(username)=?", (cand.lower(),)).fetchone():
        n += 1
        cand = f"{base[:18]}_{n}"
    return cand


# ==============================================================================
# 1) SEPARATE ACCOUNT REGISTRATION & LOGIN (NO GMAIL PASSWORD NEEDED!)
# ==============================================================================
def register_web_account(
    *,
    display_name: str,
    username: str,
    password: str,
    email: str = "",
    user_agent: str = "",
) -> tuple[dict[str, Any], str]:
    name = re.sub(r"\s+", " ", str(display_name or "").strip())
    if len(name) < 2 or len(name) > 50:
        raise ValueError("Please enter a valid name (2–50 characters).")

    uname = re.sub(r"[^a-zA-Z0-9_.]", "", str(username or "").strip()).lower()
    if len(uname) < 3 or len(uname) > 28:
        raise ValueError("Username must be 3–28 characters (letters, numbers, underscore).")

    pwd = str(password or "")
    if len(pwd) < 6 or len(pwd) > 72:
        raise ValueError("Create a new ELISHA password of at least 6 characters (not your Gmail password).")

    clean_email = str(email or "").strip().lower()
    if clean_email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean_email):
        raise ValueError("Please enter a valid email address or leave email blank.")

    p_hash, p_salt = _hash_password(pwd)
    now = _now_iso()

    con = db._connect_app()
    try:
        ensure_web_auth_tables(con)
        if con.execute("SELECT 1 FROM v23_web_users WHERE LOWER(username)=?", (uname,)).fetchone():
            raise ValueError(f"Username '{uname}' is already taken. Try another username.")
        if clean_email and con.execute("SELECT 1 FROM v23_web_users WHERE LOWER(email)=?", (clean_email,)).fetchone():
            raise ValueError("An account with this email already exists. Please Sign In or Continue with Google.")

        # Allocate next clean separate web_user_id
        max_row = con.execute("SELECT COALESCE(MAX(id), 0) FROM v23_web_users").fetchone()
        next_num = int(max_row[0] or 0) + 1
        web_uid = WEB_UID_BASE + next_num
        while con.execute("SELECT 1 FROM v23_web_users WHERE web_user_id=?", (web_uid,)).fetchone():
            web_uid += 1

        con.execute(
            """
            INSERT INTO v23_web_users (
                web_user_id, auth_provider, google_sub, email, username,
                display_name, photo_url, password_hash, password_salt,
                is_active, created_at, last_login_at
            ) VALUES (?, 'web', NULL, ?, ?, ?, '', ?, ?, 1, ?, ?)
            """,
            (web_uid, clean_email or None, uname, name, p_hash, p_salt, now, now),
        )
        row = con.execute("SELECT * FROM v23_web_users WHERE web_user_id=?", (web_uid,)).fetchone()
        user_dict = _row_to_user_dict(row)
        _sync_web_user_to_app_profile(con, user_dict)
        token = _create_session(con, web_uid, user_agent=user_agent)
        con.commit()
        return user_dict, token
    finally:
        con.close()


def login_web_account(
    *,
    identifier: str,
    password: str,
    user_agent: str = "",
) -> tuple[dict[str, Any], str]:
    ident = str(identifier or "").strip().lower()
    pwd = str(password or "")
    if not ident or not pwd:
        raise ValueError("Enter your ELISHA username/email and password.")

    con = db._connect_app()
    try:
        ensure_web_auth_tables(con)
        row = con.execute(
            "SELECT * FROM v23_web_users WHERE (LOWER(username)=? OR LOWER(email)=?) AND is_active=1 LIMIT 1",
            (ident, ident),
        ).fetchone()
        if not row:
            raise ValueError("Account not found. Please check your username or create a new account.")
        if row["auth_provider"] == "google" and not row["password_hash"]:
            raise ValueError("This account uses Google Sign-In. Please tap 'Continue with Google'.")
        if not _verify_password(pwd, str(row["password_hash"] or ""), str(row["password_salt"] or "")):
            raise ValueError("Incorrect password. Please try again.")

        now = _now_iso()
        con.execute("UPDATE v23_web_users SET last_login_at=? WHERE id=?", (now, row["id"]))
        user_dict = _row_to_user_dict(row)
        _sync_web_user_to_app_profile(con, user_dict)
        token = _create_session(con, int(row["web_user_id"]), user_agent=user_agent)
        con.commit()
        return user_dict, token
    finally:
        con.close()


# ==============================================================================
# 2) OFFICIAL "CONTINUE WITH GOOGLE" (Google Identity Services ID Token Verification)
# ==============================================================================
def _verify_google_id_token_online(id_token: str, expected_client_id: str) -> dict[str, Any]:
    tok = str(id_token or "").strip()
    if len(tok) < 40:
        raise ValueError("Invalid Google sign-in token.")
    url = "https://oauth2.googleapis.com/tokeninfo?" + urllib.parse.urlencode({"id_token": tok})
    req = urllib.request.Request(url, headers={"Accept": "application/json"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            info = json.loads(resp.read().decode("utf-8", errors="ignore"))
    except urllib.error.HTTPError:
        raise ValueError("Google token verification failed or expired. Please try again.")
    except Exception as exc:
        raise ValueError(f"Could not reach Google verification servers: {exc}")

    aud = str(info.get("aud") or "").strip()
    if expected_client_id and aud != expected_client_id:
        raise ValueError("Google sign-in Client ID mismatch.")
    if str(info.get("email_verified") or "").lower() not in ("true", "1"):
        raise ValueError("Your Google email is not verified.")
    sub = str(info.get("sub") or "").strip()
    if not sub:
        raise ValueError("Invalid Google account payload.")
    return info


def continue_with_google(
    *,
    credential: str,
    user_agent: str = "",
    verified_payload_override: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str]:
    client_id = get_google_client_id()
    if verified_payload_override is None:
        if not client_id:
            raise ValueError("Google Sign-In is not configured yet. Owner can add GOOGLE_CLIENT_ID in Owner Studio.")
        info = _verify_google_id_token_online(credential, client_id)
    else:
        info = verified_payload_override

    gsub = str(info.get("sub") or "").strip()
    email = str(info.get("email") or "").strip().lower()
    name = re.sub(r"\s+", " ", str(info.get("name") or info.get("given_name") or (email.split("@")[0] if email else "Scholar")).strip())[:50]
    picture = str(info.get("picture") or "").strip()
    now = _now_iso()

    con = db._connect_app()
    try:
        ensure_web_auth_tables(con)
        row = con.execute("SELECT * FROM v23_web_users WHERE google_sub=? LIMIT 1", (gsub,)).fetchone()
        if row is None and email:
            row = con.execute("SELECT * FROM v23_web_users WHERE LOWER(email)=? LIMIT 1", (email,)).fetchone()

        if row is not None:
            con.execute(
                """
                UPDATE v23_web_users
                SET google_sub=COALESCE(google_sub, ?),
                    display_name=COALESCE(NULLIF(?, ''), display_name),
                    photo_url=COALESCE(NULLIF(?, ''), photo_url),
                    last_login_at=?
                WHERE id=?
                """,
                (gsub, name, picture, now, row["id"]),
            )
            row = con.execute("SELECT * FROM v23_web_users WHERE id=?", (row["id"],)).fetchone()
        else:
            max_row = con.execute("SELECT COALESCE(MAX(id), 0) FROM v23_web_users").fetchone()
            web_uid = WEB_UID_BASE + int(max_row[0] or 0) + 1
            while con.execute("SELECT 1 FROM v23_web_users WHERE web_user_id=?", (web_uid,)).fetchone():
                web_uid += 1
            uname_seed = email.split("@")[0] if email else name
            uname = _make_unique_username(con, uname_seed)
            con.execute(
                """
                INSERT INTO v23_web_users (
                    web_user_id, auth_provider, google_sub, email, username,
                    display_name, photo_url, password_hash, password_salt,
                    is_active, created_at, last_login_at
                ) VALUES (?, 'google', ?, ?, ?, ?, ?, '', '', 1, ?, ?)
                """,
                (web_uid, gsub, email or None, uname, name, picture, now, now),
            )
            row = con.execute("SELECT * FROM v23_web_users WHERE web_user_id=?", (web_uid,)).fetchone()

        user_dict = _row_to_user_dict(row)
        _sync_web_user_to_app_profile(con, user_dict)
        token = _create_session(con, int(row["web_user_id"]), user_agent=user_agent)
        con.commit()
        return user_dict, token
    finally:
        con.close()


# ==============================================================================
# 3) MANUAL CUSTOM PROFILE PICTURE (DP) UPLOAD, REMOVE & SERVE (v23.1)
# ==============================================================================
def _web_avatars_dir() -> Path:
    d = _repo_root() / "data" / "web_avatars"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _detect_image_ext_and_mime(raw: bytes) -> tuple[str, str]:
    if raw.startswith(b"\xff\xd8\xff"):
        return ("jpg", "image/jpeg")
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return ("png", "image/png")
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return ("webp", "image/webp")
    raise ValueError("Unsupported image format. Please choose a JPG, PNG, or WebP photo.")


def _clear_equipped_avatar_on_profile(con: sqlite3.Connection, web_user_id: int, photo_url: str) -> None:
    """Keep users/miniapp_users profile tables aligned with custom DP so native app.js renders it."""
    try:
        tables = {str(r[0]) for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for t in ("users", "miniapp_users", "user_profiles"):
            if t not in tables:
                continue
            cols = {str(r[1]) for r in con.execute(f"PRAGMA table_info({t})").fetchall()}
            ucol = "user_id" if "user_id" in cols else ("id" if "id" in cols else None)
            if not ucol:
                continue
            upd: dict[str, Any] = {}
            if "photo_url" in cols:
                upd["photo_url"] = photo_url
            for av_col in ("avatar_id", "equipped_avatar", "selected_avatar", "custom_avatar"):
                if av_col in cols:
                    upd[av_col] = ""
            if upd:
                sql = ", ".join(f"{k}=?" for k in upd)
                con.execute(f"UPDATE {t} SET {sql} WHERE {ucol}=?", list(upd.values()) + [int(web_user_id)])
    except Exception as exc:
        logger.debug("Optional avatar profile clear skipped: %s", exc)


def save_web_user_avatar(web_user_id: int, image_base64: str) -> dict[str, Any]:
    uid = int(web_user_id or 0)
    if uid < WEB_UID_BASE:
        raise ValueError("Custom web DP upload is only for web accounts.")

    b64 = str(image_base64 or "").strip()
    if "," in b64[:80]:
        b64 = b64.split(",", 1)[1]
    if not b64:
        raise ValueError("No image data received.")

    import base64 as _b64
    try:
        raw = _b64.b64decode(b64, validate=False)
    except Exception:
        raise ValueError("Invalid image encoding.")

    if len(raw) < 64:
        raise ValueError("Image file is too small or corrupted.")
    if len(raw) > 3 * 1024 * 1024:
        raise ValueError("Image is too large (max 3 MB).")

    ext, mime = _detect_image_ext_and_mime(raw)
    av_dir = _web_avatars_dir()

    # Remove any old extension variants for this user
    for old_ext in ("jpg", "png", "webp"):
        old_p = av_dir / f"u_{uid}.{old_ext}"
        if old_p.exists():
            try:
                old_p.unlink()
            except Exception:
                pass

    out_path = av_dir / f"u_{uid}.{ext}"
    out_path.write_bytes(raw)

    ts = int(_now_ist().timestamp())
    photo_url = f"/api/web_auth/avatar/{uid}?v={ts}"

    con = db._connect_app()
    try:
        ensure_web_auth_tables(con)
        con.execute("UPDATE v23_web_users SET photo_url=? WHERE web_user_id=?", (photo_url, uid))
        _clear_equipped_avatar_on_profile(con, uid, photo_url)
        con.commit()
    finally:
        con.close()

    return {"ok": True, "photo_url": photo_url, "mime_type": mime, "bytes": len(raw)}


def remove_web_user_avatar(web_user_id: int) -> dict[str, Any]:
    uid = int(web_user_id or 0)
    av_dir = _web_avatars_dir()
    for ext in ("jpg", "png", "webp"):
        p = av_dir / f"u_{uid}.{ext}"
        if p.exists():
            try:
                p.unlink()
            except Exception:
                pass

    con = db._connect_app()
    try:
        ensure_web_auth_tables(con)
        con.execute("UPDATE v23_web_users SET photo_url='' WHERE web_user_id=?", (uid,))
        _clear_equipped_avatar_on_profile(con, uid, "")
        con.commit()
    finally:
        con.close()

    return {"ok": True, "photo_url": ""}


def get_web_user_avatar_file(web_user_id: int) -> tuple[bytes, str] | None:
    uid = int(web_user_id or 0)
    if uid < WEB_UID_BASE:
        return None
    av_dir = _web_avatars_dir()
    for ext, mime in (("jpg", "image/jpeg"), ("png", "image/png"), ("webp", "image/webp")):
        p = av_dir / f"u_{uid}.{ext}"
        if p.is_file():
            return p.read_bytes(), mime
    return None
