# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v38.0 — Instant Tunnel Switcher (Custom Domain <-> Quick Cloudflare Tunnel / Localhost) + BotFather Sync."""
from __future__ import annotations

from datetime import datetime
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import time
from typing import Any
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger("elisha.tunnel_v38")
IST = ZoneInfo("Asia/Kolkata")

DEFAULT_CUSTOM_DOMAIN_URL = "https://app.elishaacademy.dpdns.org"
DEFAULT_BOT_USERNAME = "ELISHA_M_Ai"
DEFAULT_MINIAPP_SHORT_NAME = "academy"


def _now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _repo_root() -> Path:
    r = getattr(db, "ROOT_DIR", None)
    return Path(r) if r else Path(__file__).resolve().parents[2]


def _read_env_map() -> dict[str, str]:
    merged: dict[str, str] = {}
    env_p = _repo_root() / ".env"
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
    for k, v in os.environ.items():
        if v and (k not in merged or not merged[k]):
            merged[k] = v
    return merged


def _quick_url_file() -> Path:
    return _repo_root() / "data" / "v38_quick_tunnel_url.txt"


def _quick_log_file() -> Path:
    return _repo_root() / "data" / "v38_quick_cloudflared.log"


def ensure_tunnel_tables(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = db._connect_app()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS v38_tunnel_config (
                id INTEGER PRIMARY KEY,
                mode TEXT DEFAULT 'custom_domain',
                custom_url TEXT DEFAULT 'https://app.elishaacademy.dpdns.org',
                quick_url TEXT DEFAULT '',
                bot_username TEXT DEFAULT 'ELISHA_M_Ai',
                short_name TEXT DEFAULT 'academy',
                auto_sync_botfather INTEGER DEFAULT 1,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS v38_tunnel_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mode TEXT NOT NULL,
                active_url TEXT NOT NULL,
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
        """)
        row = con.execute("SELECT id FROM v38_tunnel_config WHERE id=1").fetchone()
        if not row:
            con.execute(
                """
                INSERT INTO v38_tunnel_config (
                    id, mode, custom_url, quick_url, bot_username, short_name, auto_sync_botfather, updated_at
                ) VALUES (1, 'custom_domain', ?, '', ?, ?, 1, ?)
                """,
                (DEFAULT_CUSTOM_DOMAIN_URL, DEFAULT_BOT_USERNAME, DEFAULT_MINIAPP_SHORT_NAME, _now_iso()),
            )
        if own:
            con.commit()
    finally:
        if own:
            con.close()


def detect_active_quick_tunnel_url() -> str:
    """Detect active trycloudflare.com URL from quick tunnel URL cache file or log file."""
    qfile = _quick_url_file()
    if qfile.is_file():
        u = qfile.read_text(encoding="utf-8", errors="ignore").strip()
        if re.match(r"^https://[a-z0-9-]+\.trycloudflare\.com/?$", u, re.I):
            return u.rstrip("/")

    lfile = _quick_log_file()
    if lfile.is_file():
        txt = lfile.read_text(encoding="utf-8", errors="ignore")
        matches = re.findall(r"https://[a-z0-9-]+\.trycloudflare\.com", txt, re.I)
        if matches:
            return matches[-1].rstrip("/")
    return ""


def get_tunnel_status() -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_tunnel_tables(con)
        row = dict(con.execute("SELECT * FROM v38_tunnel_config WHERE id=1").fetchone())
    finally:
        con.close()

    custom_url = str(row.get("custom_url") or DEFAULT_CUSTOM_DOMAIN_URL).strip().rstrip("/") or DEFAULT_CUSTOM_DOMAIN_URL
    detected_quick = detect_active_quick_tunnel_url()
    quick_url = detected_quick or str(row.get("quick_url") or "").strip().rstrip("/")
    mode = str(row.get("mode") or "custom_domain").strip().lower()
    if mode not in ("custom_domain", "quick_tunnel"):
        mode = "custom_domain"

    if mode == "quick_tunnel":
        active_url = quick_url or "http://127.0.0.1:8088"
        mode_label = "Quick Cloudflare Tunnel (Disconnected Custom Domain)"
        is_disconnected = True
    else:
        active_url = custom_url
        mode_label = "Custom Domain Connected (app.elishaacademy.dpdns.org)"
        is_disconnected = False

    bot_u = str(row.get("bot_username") or DEFAULT_BOT_USERNAME).lstrip("@").strip() or DEFAULT_BOT_USERNAME
    short_n = str(row.get("short_name") or DEFAULT_MINIAPP_SHORT_NAME).strip() or DEFAULT_MINIAPP_SHORT_NAME
    tg_link = f"https://t.me/{bot_u}/{short_n}" if short_n else f"https://t.me/{bot_u}"

    return {
        "ok": True,
        "mode": mode,
        "mode_label": mode_label,
        "is_disconnected": is_disconnected,
        "active_url": active_url,
        "custom_url": custom_url,
        "quick_url": quick_url,
        "bot_username": bot_u,
        "short_name": short_n,
        "tg_miniapp_link": tg_link,
        "direct_startapp_link": f"https://t.me/{bot_u}?startapp=home",
        "auto_sync_botfather": bool(int(row.get("auto_sync_botfather") or 0)),
        "updated_at": str(row.get("updated_at") or ""),
    }


def _update_env_url(env_path: Path, new_url: str) -> None:
    if not env_path.is_file():
        return
    keys = ("MINIAPP_URL", "WEBAPP_URL", "PUBLIC_URL", "APP_URL", "TUNNEL_URL")
    lines = env_p_lines = env_path.read_text(encoding="utf-8", errors="ignore").splitlines(keepends=True)
    changed = False
    new_lines: list[str] = []
    for ln in lines:
        m = re.match(r"^([A-Za-z0-9_]+)\s*=", ln)
        if m and m.group(1) in keys:
            new_lines.append(f'{m.group(1)}={new_url}\n')
            changed = True
        else:
            new_lines.append(ln)
    if changed:
        env_path.write_text("".join(new_lines), encoding="utf-8")


def _try_sync_botfather_web_app(url: str) -> tuple[bool, str]:
    """Best-effort Telegram Bot API `setChatMenuButton` update so Telegram menu button matches active URL immediately."""
    if not url.startswith("https://"):
        return False, "Menu button sync skipped (requires HTTPS URL)"
    env = _read_env_map()
    token = env.get("BOT_TOKEN", "").strip()
    if not token:
        return False, "BOT_TOKEN not set"
    api_url = f"https://api.telegram.org/bot{token}/setChatMenuButton"
    payload = json.dumps({
        "menu_button": {
            "type": "web_app",
            "text": "ELISHA ACADEMY",
            "web_app": {"url": url},
        }
    }).encode("utf-8")
    try:
        req = urllib.request.Request(api_url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=8) as resp:
            res = json.loads(resp.read().decode("utf-8", errors="ignore"))
            if res.get("ok"):
                return True, "Synced Telegram Menu Button URL"
            return False, str(res.get("description") or "Telegram API declined")
    except Exception as exc:
        return False, str(exc)[:90]


def switch_tunnel_mode(
    target_mode: str,
    *,
    custom_quick_url: str = "",
    start_quick_process: bool = False,
) -> dict[str, Any]:
    """Switch between `quick_tunnel` (disconnect custom domain & use Cloudflare Quick Tunnel)
    and `custom_domain` (reconnect `https://app.elishaacademy.dpdns.org`)!"""
    m = str(target_mode or "").strip().lower()
    if m in ("disconnect", "quick", "quick_tunnel", "cloudflare", "temp"):
        m = "quick_tunnel"
    elif m in ("reconnect", "connect", "custom", "custom_domain", "dpdns", "main"):
        m = "custom_domain"
    else:
        raise ValueError(f"Unsupported tunnel mode: {target_mode}")

    con = db._connect_app()
    try:
        ensure_tunnel_tables(con)
        row = dict(con.execute("SELECT * FROM v38_tunnel_config WHERE id=1").fetchone())
    finally:
        con.close()

    custom_url = str(row.get("custom_url") or DEFAULT_CUSTOM_DOMAIN_URL).strip().rstrip("/") or DEFAULT_CUSTOM_DOMAIN_URL
    quick_url = str(custom_quick_url or "").strip().rstrip("/") or detect_active_quick_tunnel_url() or str(row.get("quick_url") or "").strip().rstrip("/")

    if m == "quick_tunnel":
        if start_quick_process and not quick_url:
            # Launch ephemeral `cloudflared tunnel --url http://127.0.0.1:8088` if cloudflared binary exists
            cf_bin = shutil.which("cloudflared") or "/data/data/com.termux/files/usr/bin/cloudflared"
            if cf_bin and os.path.isfile(cf_bin):
                log_p = _quick_log_file()
                log_p.parent.mkdir(parents=True, exist_ok=True)
                subprocess.Popen(
                    [cf_bin, "tunnel", "--url", "http://127.0.0.1:8088", "--no-autoupdate"],
                    stdout=open(log_p, "a", encoding="utf-8"),
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                for _ in range(10):
                    time.sleep(1.0)
                    found = detect_active_quick_tunnel_url()
                    if found:
                        quick_url = found
                        break
        if quick_url:
            _quick_url_file().write_text(quick_url + "\n", encoding="utf-8")
        active_url = quick_url or "http://127.0.0.1:8088"
        note = "Disconnected custom domain -> switched to Cloudflare Quick Tunnel"
    else:
        # Reconnect permanent custom domain cleanly!
        active_url = custom_url
        # Remove temporary quick tunnel file so only permanent custom domain is active
        try:
            _quick_url_file().unlink(missing_ok=True)
        except Exception:
            pass
        note = "Reconnected permanent Custom Domain (https://app.elishaacademy.dpdns.org)"

    now = _now_iso()
    con = db._connect_app()
    try:
        ensure_tunnel_tables(con)
        con.execute(
            """
            UPDATE v38_tunnel_config
            SET mode=?, custom_url=?, quick_url=?, updated_at=?
            WHERE id=1
            """,
            (m, custom_url, quick_url, now),
        )
        con.execute(
            "INSERT INTO v38_tunnel_history (mode, active_url, note, created_at) VALUES (?, ?, ?, ?)",
            (m, active_url, note, now),
        )
        con.commit()
    finally:
        con.close()

    _update_env_url(_repo_root() / ".env", active_url)
    tg_ok, tg_msg = _try_sync_botfather_web_app(active_url)

    status = get_tunnel_status()
    status["message"] = note
    status["tg_menu_synced"] = tg_ok
    status["tg_menu_note"] = tg_msg
    return status
