# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v49 Pro — Custom Profile (Name & Picture) + Website Login (Gmail Account Link)."""
from __future__ import annotations

import base64
from datetime import datetime, timedelta
import hashlib
import io
import logging
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from typing import Any
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

LINK_CODE_TTL_SEC = 600  # 10 minutes, strictly one-time use
LINK_SESSION_TTL_DAYS = 30
# Unambiguous uppercase alphanumeric alphabet (excludes 0/O, 1/I/L)
_CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{2,253}\.[A-Za-z]{2,24}$")
_MAX_AVATAR_RAW_BYTES = 3 * 1024 * 1024  # 3 MB upload cap before resize


def _now_ist() -> datetime:
    return datetime.now(IST)


def _now_iso() -> str:
    return _now_ist().isoformat(timespec="seconds")


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(str(raw_token).encode("utf-8")).hexdigest()


def _trigger_cloud_sync(reason: str) -> None:
    try:
        import sync_state
        if hasattr(sync_state, "request_instant_sync"):
            sync_state.request_instant_sync(reason)
    except Exception:
        pass


def ensure_v49_tables(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = db._connect_app()
    try:
        # Ensure new profile/gmail columns on miniapp_users safely
        db._ensure_column(con, "miniapp_users", "custom_display_name", "TEXT DEFAULT ''")
        db._ensure_column(con, "miniapp_users", "linked_gmail", "TEXT DEFAULT ''")
        db._ensure_column(con, "miniapp_users", "linked_google_sub", "TEXT DEFAULT ''")
        db._ensure_column(con, "miniapp_users", "linked_at", "TEXT DEFAULT ''")

        con.executescript("""
            CREATE TABLE IF NOT EXISTS v49_custom_avatars (
                user_id INTEGER PRIMARY KEY,
                mime_type TEXT NOT NULL DEFAULT 'image/jpeg',
                image_blob BLOB NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS v49_gmail_link_codes (
                code TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_ts REAL NOT NULL,
                used INTEGER NOT NULL DEFAULT 0,
                used_email TEXT DEFAULT '',
                used_at TEXT DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_v49_link_uid ON v49_gmail_link_codes(user_id, used);

            CREATE TABLE IF NOT EXISTS v49_linked_web_sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                gmail TEXT NOT NULL,
                google_sub TEXT DEFAULT '',
                user_agent TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_v49_wsess_uid ON v49_linked_web_sessions(user_id);
        """)
        con.commit()
    finally:
        if own:
            con.close()


# ==============================================================================
# PART 1: CUSTOM PROFILE NAME & PICTURE (TELEGRAM + WEB UNIFIED)
# ==============================================================================
def _clean_display_name(raw_name: str) -> str:
    # Preserve Unicode script fonts, symbols, emojis & international scripts; strip control chars only
    cleaned = re.sub(r"[\x00-\x1f\x7f\r\n\t]+", " ", str(raw_name or "")).strip()
    cleaned = re.sub(r" {2,}", " ", cleaned)
    return cleaned[:48]


def _decode_and_compress_avatar(image_base64: str) -> tuple[bytes, str]:
    raw_s = str(image_base64 or "").strip()
    if not raw_s:
        raise ValueError("No image data provided.")
    if "," in raw_s and raw_s.lower().startswith("data:image/"):
        raw_s = raw_s.split(",", 1)[1]
    try:
        raw_bytes = base64.b64decode(raw_s, validate=False)
    except Exception:
        raise ValueError("Invalid image format.")
    if len(raw_bytes) < 64:
        raise ValueError("Image file is empty or corrupted.")
    if len(raw_bytes) > _MAX_AVATAR_RAW_BYTES:
        raise ValueError("Image too large. Please pick a photo under 3 MB.")

    # Detect magic header
    mime = ""
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif raw_bytes.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        mime = "image/webp"
    else:
        raise ValueError("Unsupported image format. Please use JPG, PNG, or WEBP.")

    # Center-crop & compress to crisp 320x320 JPEG (~20-45 KB) using Pillow if installed
    try:
        from PIL import Image, ImageOps  # type: ignore

        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGB")
            w, h = img.size
            side = min(w, h)
            left = (w - side) // 2
            top = (h - side) // 2
            img = img.crop((left, top, left + side, top + side))
            img = img.resize((320, 320), Image.Resampling.LANCZOS)
            if img.mode == "RGBA":
                bg = Image.new("RGB", (320, 320), (24, 28, 42))
                bg.paste(img, mask=img.split()[-1])
                img = bg
            out_buf = io.BytesIO()
            img.save(out_buf, format="JPEG", quality=86, optimize=True)
            return out_buf.getvalue(), "image/jpeg"
    except Exception:
        # Fallback: store raw bytes if under 450 KB
        if len(raw_bytes) > 450 * 1024:
            raise ValueError("Image too large. Please pick a smaller photo (under 450 KB).")
        return raw_bytes, mime


def get_custom_avatar_blob(user_id: int) -> tuple[bytes, str] | None:
    uid = int(user_id or 0)
    if uid <= 0:
        return None
    con = db._connect_app()
    try:
        ensure_v49_tables(con)
        row = con.execute(
            "SELECT image_blob, mime_type FROM v49_custom_avatars WHERE user_id=?",
            (uid,),
        ).fetchone()
        if not row or not row["image_blob"]:
            return None
        return bytes(row["image_blob"]), str(row["mime_type"] or "image/jpeg")
    except Exception:
        return None
    finally:
        con.close()


def has_custom_avatar(user_id: int) -> bool:
    uid = int(user_id or 0)
    if uid <= 0:
        return False
    con = db._connect_app()
    try:
        ensure_v49_tables(con)
        row = con.execute("SELECT 1 FROM v49_custom_avatars WHERE user_id=? LIMIT 1", (uid,)).fetchone()
        return row is not None
    except Exception:
        return False
    finally:
        con.close()


def update_user_profile(
    user_id: int,
    *,
    display_name: str | None = None,
    avatar_base64: str | None = None,
    remove_avatar: bool = False,
) -> dict[str, Any]:
    """Update user's display name (up to 48 chars, any Unicode/emoji) and/or custom profile picture."""
    uid = int(user_id)
    db.ensure_user(uid)
    now_s = _now_iso()

    cleaned_name: str | None = None
    if display_name is not None:
        cleaned_name = _clean_display_name(display_name)
        if not cleaned_name:
            raise ValueError("Name cannot be empty.")

    img_blob: bytes | None = None
    img_mime: str = "image/jpeg"
    if avatar_base64:
        img_blob, img_mime = _decode_and_compress_avatar(avatar_base64)

    con = db._connect_app()
    try:
        ensure_v49_tables(con)

        if cleaned_name is not None:
            con.execute(
                "UPDATE miniapp_users SET custom_display_name=?, first_name=?, last_name='', updated_at=? WHERE user_id=?",
                (cleaned_name, cleaned_name, now_s, uid),
            )
            # Keep v23_web_users in sync if it's a web-only account
            try:
                con.execute(
                    "UPDATE v23_web_users SET display_name=? WHERE web_user_id=?",
                    (cleaned_name, uid),
                )
            except Exception:
                pass

        if img_blob is not None:
            con.execute(
                """
                INSERT INTO v49_custom_avatars (user_id, mime_type, image_blob, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    mime_type=excluded.mime_type,
                    image_blob=excluded.image_blob,
                    updated_at=excluded.updated_at
                """,
                (uid, img_mime, sqlite3.Binary(img_blob), now_s),
            )
            ver_tag = str(int(time.time()))
            photo_url = f"/api/avatar/user/{uid}?v={ver_tag}"
            con.execute(
                "UPDATE miniapp_users SET selected_avatar='custom_upload', photo_url=?, updated_at=? WHERE user_id=?",
                (photo_url, now_s, uid),
            )
            try:
                con.execute("UPDATE v23_web_users SET photo_url=? WHERE web_user_id=?", (photo_url, uid))
            except Exception:
                pass
        elif remove_avatar:
            con.execute("DELETE FROM v49_custom_avatars WHERE user_id=?", (uid,))
            con.execute(
                "UPDATE miniapp_users SET selected_avatar='original', updated_at=? WHERE user_id=?",
                (now_s, uid),
            )

        con.commit()
        row = con.execute("SELECT * FROM miniapp_users WHERE user_id=?", (uid,)).fetchone()
        has_cust = con.execute("SELECT 1 FROM v49_custom_avatars WHERE user_id=?", (uid,)).fetchone() is not None
    finally:
        con.close()

    _trigger_cloud_sync(f"profile_edit:{uid}")
    d = dict(row) if row else {}
    eff_name = str(d.get("custom_display_name") or d.get("first_name") or "Scholar")
    sel_av = str(d.get("selected_avatar") or "original")
    ver_q = int(time.time())
    if sel_av == "custom_upload" and has_cust:
        av_url = f"/api/avatar/user/{uid}?v={ver_q}"
    else:
        av_url = db.resolve_user_avatar_url(uid, sel_av)

    return {
        "ok": True,
        "user_id": uid,
        "display_name": eff_name,
        "selected_avatar": sel_av,
        "has_custom_avatar": has_cust,
        "photo_url": av_url,
    }


# ==============================================================================
# PART 2: WEBSITE LOGIN — LINK MY GMAIL (ONE-TIME 8-CHAR CODE -> SAME ACCOUNT!)
# ==============================================================================
def _resolve_public_web_url(fallback_base: str = "") -> str:
    # Prefer custom Cloudflare domain / saved miniapp_public_url.txt / env
    candidates = [
        os.environ.get("MINIAPP_PUBLIC_URL", ""),
        os.environ.get("MINIAPP_URL", ""),
        fallback_base,
    ]
    try:
        url_file = db.ROOT_DIR / "data" / "miniapp_public_url.txt"
        if url_file.is_file():
            candidates.insert(1, url_file.read_text(encoding="utf-8", errors="ignore").strip())
    except Exception:
        pass
    try:
        st = db.get_app_settings()
        custom_l = str(st.get("miniapp_custom_link") or "").strip()
        if custom_l.startswith("http"):
            candidates.insert(0, custom_l)
    except Exception:
        pass

    for c in candidates:
        s = str(c or "").strip().rstrip("/")
        if s.startswith("https://") or s.startswith("http://"):
            # Skip t.me links — Website Login needs an actual browser https URL!
            if "t.me/" in s.lower() or "telegram.me/" in s.lower():
                continue
            return s
    return "https://app.elishaacademy.dpdns.org"


def get_gmail_link_status(user_id: int, *, fallback_base: str = "") -> dict[str, Any]:
    uid = int(user_id)
    db.ensure_user(uid)
    google_enabled = False
    google_client_id = ""
    try:
        from app.services import miniapp_web_auth_v23 as wa
        cfg = wa.get_public_web_auth_config()
        google_enabled = bool(cfg.get("google_enabled"))
        google_client_id = str(cfg.get("google_client_id") or "")
    except Exception:
        pass

    con = db._connect_app()
    try:
        ensure_v49_tables(con)
        row = con.execute(
            "SELECT linked_gmail, linked_at, custom_display_name, first_name, selected_avatar FROM miniapp_users WHERE user_id=?",
            (uid,),
        ).fetchone()
        has_cust = con.execute("SELECT 1 FROM v49_custom_avatars WHERE user_id=?", (uid,)).fetchone() is not None
    finally:
        con.close()

    gmail = str((row["linked_gmail"] if row else "") or "").strip()
    linked_at = str((row["linked_at"] if row else "") or "").strip()
    pub_url = _resolve_public_web_url(fallback_base)
    return {
        "ok": True,
        "linked": bool(gmail),
        "gmail": gmail,
        "linked_at": linked_at,
        "public_url": pub_url,
        "google_enabled": google_enabled,
        "google_client_id": google_client_id,
        "has_custom_avatar": has_cust,
        "custom_display_name": str((row["custom_display_name"] if row else "") or ""),
    }


def create_gmail_link_code(user_id: int, *, fallback_base: str = "") -> dict[str, Any]:
    """Generate a single-use 8-character code valid for 10 minutes to connect Gmail to this exact account."""
    uid = int(user_id)
    db.ensure_user(uid)
    now_ts = time.time()
    exp_ts = now_ts + LINK_CODE_TTL_SEC
    now_s = _now_iso()

    con = db._connect_app()
    try:
        ensure_v49_tables(con)
        # Clean expired codes & invalidate previous unused codes for this user
        con.execute("DELETE FROM v49_gmail_link_codes WHERE expires_ts < ? OR (user_id=? AND used=0)", (now_ts, uid))

        code = ""
        for _ in range(12):
            cand = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))
            exists = con.execute("SELECT 1 FROM v49_gmail_link_codes WHERE code=?", (cand,)).fetchone()
            if not exists:
                code = cand
                break
        if not code:
            raise RuntimeError("Could not generate unique link code. Please try again.")

        con.execute(
            "INSERT INTO v49_gmail_link_codes (code, user_id, created_at, expires_ts, used) VALUES (?, ?, ?, ?, 0)",
            (code, uid, now_s, exp_ts),
        )
        con.commit()
    finally:
        con.close()

    pub_url = _resolve_public_web_url(fallback_base)
    magic_url = f"{pub_url}/?link_code={code}"
    return {
        "ok": True,
        "code": code,
        "spaced_code": " ".join(list(code)),
        "url": magic_url,
        "expires_in_sec": LINK_CODE_TTL_SEC,
        "expires_minutes": 10,
    }


def _create_linked_web_session(
    con: sqlite3.Connection,
    user_id: int,
    gmail: str,
    *,
    google_sub: str = "",
    user_agent: str = "",
) -> str:
    raw_token = secrets.token_urlsafe(36)
    t_hash = _hash_token(raw_token)
    now = _now_ist()
    exp = (now + timedelta(days=LINK_SESSION_TTL_DAYS)).isoformat(timespec="seconds")
    con.execute(
        """
        INSERT INTO v49_linked_web_sessions (token_hash, user_id, gmail, google_sub, user_agent, created_at, expires_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (t_hash, int(user_id), gmail.lower().strip(), str(google_sub or ""), str(user_agent or "")[:180], now.isoformat(timespec="seconds"), exp),
    )
    return raw_token


def complete_gmail_link(
    *,
    code: str,
    gmail: str = "",
    google_credential: str = "",
    user_agent: str = "",
    verified_google_override: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str]:
    """Redeem one-time 8-char code on the website, attach Gmail to that Telegram user_id, and issue 30d web cookie."""
    clean_code = re.sub(r"[^A-Za-z0-9]", "", str(code or "")).upper()
    if len(clean_code) != 8:
        raise ValueError("Invalid link code. Please enter the exact 8-character code from Telegram.")

    resolved_email = ""
    resolved_sub = ""

    if google_credential or verified_google_override is not None:
        from app.services import miniapp_web_auth_v23 as wa
        if verified_google_override is not None:
            info = verified_google_override
        else:
            cid = wa.get_google_client_id()
            if not cid:
                raise ValueError("Google Sign-In is not configured on this server. Enter your Gmail address directly instead.")
            info = wa._verify_google_id_token_online(google_credential, cid)
        resolved_email = str(info.get("email") or "").strip().lower()
        resolved_sub = str(info.get("sub") or "").strip()
        if not resolved_email:
            raise ValueError("Google account did not return an email address.")
    else:
        resolved_email = str(gmail or "").strip().lower()
        if not _EMAIL_RE.fullmatch(resolved_email):
            raise ValueError("Please enter a valid Gmail / email address (e.g. name@gmail.com).")

    now_ts = time.time()
    now_s = _now_iso()

    con = db._connect_app()
    try:
        ensure_v49_tables(con)
        row = con.execute("SELECT * FROM v49_gmail_link_codes WHERE code=?", (clean_code,)).fetchone()
        if not row:
            raise ValueError("Link code not found. Generate a fresh code in Profile -> Link my Gmail.")
        if int(row["used"] or 0) == 1:
            raise ValueError("This link code has already been used. Generate a new one in Telegram.")
        if float(row["expires_ts"] or 0) < now_ts:
            raise ValueError("This link code has expired (10 min limit). Generate a new one in Telegram.")

        target_uid = int(row["user_id"])

        # Detach this Gmail from any older account if re-linked explicitly by code
        con.execute(
            "UPDATE miniapp_users SET linked_gmail='', linked_google_sub='' WHERE LOWER(linked_gmail)=? AND user_id!=?",
            (resolved_email, target_uid),
        )
        con.execute(
            "UPDATE miniapp_users SET linked_gmail=?, linked_google_sub=COALESCE(NULLIF(?, ''), linked_google_sub), linked_at=?, updated_at=? WHERE user_id=?",
            (resolved_email, resolved_sub, now_s, now_s, target_uid),
        )
        con.execute(
            "UPDATE v49_gmail_link_codes SET used=1, used_email=?, used_at=? WHERE code=?",
            (resolved_email, now_s, clean_code),
        )
        token = _create_linked_web_session(
            con,
            target_uid,
            resolved_email,
            google_sub=resolved_sub,
            user_agent=user_agent,
        )
        con.commit()
    finally:
        con.close()

    _trigger_cloud_sync(f"gmail_link:{target_uid}")
    user = db.ensure_user(target_uid)
    user["auth_provider"] = "gmail_linked"
    user["linked_gmail"] = resolved_email
    user["email"] = resolved_email
    user["is_web_account"] = True
    return user, token


def login_via_linked_gmail(
    *,
    gmail: str = "",
    google_credential: str = "",
    user_agent: str = "",
    verified_google_override: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str]:
    """Allow returning users whose Telegram account is already linked to a Gmail to log straight in on the web."""
    resolved_email = ""
    resolved_sub = ""

    if google_credential or verified_google_override is not None:
        from app.services import miniapp_web_auth_v23 as wa
        if verified_google_override is not None:
            info = verified_google_override
        else:
            cid = wa.get_google_client_id()
            if not cid:
                raise ValueError("Google Sign-In is not configured.")
            info = wa._verify_google_id_token_online(google_credential, cid)
        resolved_email = str(info.get("email") or "").strip().lower()
        resolved_sub = str(info.get("sub") or "").strip()
    else:
        resolved_email = str(gmail or "").strip().lower()
        if not _EMAIL_RE.fullmatch(resolved_email):
            raise ValueError("Please enter a valid linked Gmail address.")

    con = db._connect_app()
    try:
        ensure_v49_tables(con)
        row = None
        if resolved_sub:
            row = con.execute(
                "SELECT user_id, linked_gmail FROM miniapp_users WHERE linked_google_sub=? LIMIT 1",
                (resolved_sub,),
            ).fetchone()
        if row is None and resolved_email:
            row = con.execute(
                "SELECT user_id, linked_gmail FROM miniapp_users WHERE LOWER(linked_gmail)=? LIMIT 1",
                (resolved_email,),
            ).fetchone()
        if row is None:
            raise ValueError("This Gmail is not linked yet. Open ELISHA in Telegram -> Profile -> Link my Gmail first.")

        target_uid = int(row["user_id"])
        token = _create_linked_web_session(
            con,
            target_uid,
            str(row["linked_gmail"] or resolved_email),
            google_sub=resolved_sub,
            user_agent=user_agent,
        )
        con.commit()
    finally:
        con.close()

    user = db.ensure_user(target_uid)
    user["auth_provider"] = "gmail_linked"
    user["linked_gmail"] = str(row["linked_gmail"] or resolved_email)
    user["email"] = user["linked_gmail"]
    user["is_web_account"] = True
    return user, token


def verify_linked_web_session(raw_token: str) -> dict[str, Any] | None:
    """Resolve an `elisha_web_session` cookie belonging to a Gmail-linked Telegram account."""
    tok = str(raw_token or "").strip()
    if len(tok) < 16:
        return None
    t_hash = _hash_token(tok)
    now_s = _now_iso()
    con = db._connect_app()
    try:
        ensure_v49_tables(con)
        row = con.execute(
            "SELECT user_id, gmail FROM v49_linked_web_sessions WHERE token_hash=? AND expires_at > ? LIMIT 1",
            (t_hash, now_s),
        ).fetchone()
        if not row:
            return None
        uid = int(row["user_id"])
        gmail = str(row["gmail"] or "")
    except Exception:
        return None
    finally:
        con.close()

    user = db.ensure_user(uid)
    user["auth_provider"] = "gmail_linked"
    user["linked_gmail"] = gmail
    user["email"] = gmail
    user["is_web_account"] = True
    return user


def revoke_linked_web_session(raw_token: str) -> None:
    tok = str(raw_token or "").strip()
    if not tok:
        return
    con = db._connect_app()
    try:
        ensure_v49_tables(con)
        con.execute("DELETE FROM v49_linked_web_sessions WHERE token_hash=?", (_hash_token(tok),))
        con.commit()
    finally:
        con.close()


def unlink_gmail(user_id: int) -> dict[str, Any]:
    uid = int(user_id)
    now_s = _now_iso()
    con = db._connect_app()
    try:
        ensure_v49_tables(con)
        con.execute(
            "UPDATE miniapp_users SET linked_gmail='', linked_google_sub='', linked_at='', updated_at=? WHERE user_id=?",
            (now_s, uid),
        )
        con.execute("DELETE FROM v49_linked_web_sessions WHERE user_id=?", (uid,))
        con.execute("DELETE FROM v49_gmail_link_codes WHERE user_id=?", (uid,))
        con.commit()
    finally:
        con.close()
    _trigger_cloud_sync(f"gmail_unlink:{uid}")
    return {"ok": True, "linked": False, "gmail": ""}
