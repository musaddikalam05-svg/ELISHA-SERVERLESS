# -*- coding: utf-8 -*-
"""app/services/dm_start_rescuer.py — ELISHA Owner-DM /start Notification Scanner & Rescuer (v68).

Scans the Owner's Telegram DM chat with the bot (via Telethon) starting from any IST time
(e.g. `7:38pm`, `19:38`, `2026-12-08 19:38`, `6h`, `24h`, `all`), parses every:
  - `🔔 NEW USER STARTED ELISHA`
  - `🔔 NEW YPT REGISTRATION`
  - `🛡️ GUARD MODE — VERIFIED JOIN REQUEST`
notification, and atomically restores every user into:
  1. `data/dm_engagement.db` (`dm_contacts`: source='live_dm', status='active')
  2. `data/dm_forensic_archive.db` (`dm_users`)
  3. `data/scholars_dm_recipients.json` (`first_started_at` / `last_started_at`)
  4. Revives recovered IDs from `data/scholars_dm_dead_cache.json` & `countdown_dm_reports.db`
  5. NEVER touches `quiz_bot.db` (all 4,003+ verified questions stay 100% untouched!).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

logger = logging.getLogger("elisha.dm_start_rescuer")
IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"

_USER_ID_RE = re.compile(r"(?:User\s*ID|UID)\s*[:：]\s*`?(\d{5,16})`?", re.IGNORECASE)
_NAME_RE = re.compile(r"(?:👤\s*)?(?:Name|Member)\s*[:：]\s*([^\n]+)", re.IGNORECASE)
_USERNAME_RE = re.compile(r"(?:🔗\s*)?Username\s*[:：]\s*@?([A-Za-z0-9_]{3,32})", re.IGNORECASE)
_TG_USER_URL_RE = re.compile(r"tg://user\?id=(\d{5,16})", re.IGNORECASE)
_PAREN_ID_RE = re.compile(r"\((\d{5,16})\)")


def _load_env_creds() -> dict[str, str]:
    out: dict[str, str] = {}
    for fn in (".env", ".env.rebranding"):
        p = ROOT_DIR / fn
        if not p.is_file():
            continue
        for raw in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = raw.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    for k, v in os.environ.items():
        if v.strip():
            out[k] = v.strip()
    return out


def _get_owner_ids() -> set[int]:
    try:
        from app.config.owners import get_owner_ids
        return {int(x) for x in get_owner_ids()}
    except Exception:
        env = _load_env_creds()
        out = {int(env.get("OWNER_ID") or 8949872235)}
        for tok in str(env.get("OWNER_IDS") or "").split(","):
            if tok.strip().isdigit():
                out.add(int(tok.strip()))
        return out


def parse_since_ist(raw: str | None, now_dt: datetime | None = None) -> tuple[datetime | None, str]:
    """Parse flexible IST cutoff strings:
    - '7:38pm', '7:38 pm', '19:38' -> today at HH:MM IST (or yesterday if HH:MM is in the future)
    - '2026-12-08 19:38' -> exact IST timestamp
    - '6h', '24h', '2d' -> relative lookback
    - 'today' -> today 00:00 IST
    - 'all' -> None (full DM history)
    """
    now = now_dt.astimezone(IST) if isinstance(now_dt, datetime) else datetime.now(IST)
    s = str(raw or "").strip()
    low = s.lower()

    if low in ("all", "full", "everything"):
        return None, "All History"
    if not low or low == "today":
        dt = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return dt, dt.strftime("%d %b %Y, %I:%M %p IST")

    # Relative hours/days: 6h, 24h, 2d, 90m
    m_rel = re.fullmatch(r"(\d+)\s*([mhd])", low)
    if m_rel:
        val = int(m_rel.group(1))
        unit = m_rel.group(2)
        delta = timedelta(minutes=val) if unit == "m" else (timedelta(hours=val) if unit == "h" else timedelta(days=val))
        dt = now - delta
        return dt, f"Last {val}{unit} ({dt.strftime('%d %b, %I:%M %p IST')})"

    # Explicit date + time: 2026-12-08 19:38
    m_full = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})\s+(\d{1,2}):(\d{2})(?:\s*(am|pm))?", low)
    if m_full:
        yr, mo, dy, hh, mm, ap = int(m_full.group(1)), int(m_full.group(2)), int(m_full.group(3)), int(m_full.group(4)), int(m_full.group(5)), m_full.group(6)
        if ap == "pm" and hh < 12:
            hh += 12
        elif ap == "am" and hh == 12:
            hh = 0
        dt = datetime(yr, mo, dy, hh, mm, 0, tzinfo=IST)
        return dt, dt.strftime("%d %b %Y, %I:%M %p IST")

    # Time only: 7:38pm, 7:38 pm, 19:38, 7pm
    m_tm = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", low)
    if m_tm:
        hh = int(m_tm.group(1))
        mm = int(m_tm.group(2) or 0)
        ap = m_tm.group(3)
        if ap:
            if not (1 <= hh <= 12):
                raise ValueError(f"Invalid hour in '{raw}'")
            if ap == "pm" and hh < 12:
                hh += 12
            elif ap == "am" and hh == 12:
                hh = 0
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            raise ValueError(f"Invalid time '{raw}'")
        dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if dt > now + timedelta(minutes=2):
            dt = dt - timedelta(days=1)
        return dt, dt.strftime("%d %b %Y, %I:%M %p IST")

    raise ValueError(f"Unrecognized time format '{raw}'. Try: 7:38pm, 19:38, 6h, 24h, or all")


def extract_started_user_from_notification(
    text: str,
    entities: list[Any] | None = None,
    msg_ts: float = 0.0,
) -> dict[str, Any] | None:
    """Parse `🔔 NEW USER STARTED ELISHA`, `🔔 NEW YPT REGISTRATION`, or `🛡️ GUARD MODE` bot DM notifications."""
    raw = str(text or "").strip()
    if not raw:
        return None

    low = raw.lower()
    is_start_notif = (
        "new user started elisha" in low
        or "new ypt registration" in low
        or "guard mode — verified join request" in low
        or ("started elisha" in low and "user id" in low)
    )
    if not is_start_notif:
        return None

    uid: int | None = None
    m_uid = _USER_ID_RE.search(raw)
    if m_uid:
        uid = int(m_uid.group(1))

    # Fallback: check entities for tg://user?id=... or MessageEntityMentionName
    if uid is None and entities:
        for ent in entities:
            ent_url = getattr(ent, "url", None)
            if ent_url:
                mu = _TG_USER_URL_RE.search(str(ent_url))
                if mu:
                    uid = int(mu.group(1))
                    break
            ent_uid = getattr(ent, "user_id", None)
            if ent_uid and int(ent_uid) > 0:
                uid = int(ent_uid)
                break

    if uid is None:
        mp = _PAREN_ID_RE.search(raw)
        if mp:
            uid = int(mp.group(1))

    if not uid or uid <= 0:
        return None

    # Extract Name
    full_name = ""
    m_name = _NAME_RE.search(raw)
    if m_name:
        full_name = m_name.group(1).strip()
        # Strip trailing ` (@username) (123456)` if from Guard alert
        full_name = re.sub(r"\s*\(@?[A-Za-z0-9_]+\)\s*", " ", full_name)
        full_name = re.sub(r"\s*\(\d{5,16}\)\s*", " ", full_name).strip()
        full_name = re.sub(r"<[^>]+>", "", full_name).strip()

    first_name = full_name
    last_name = ""
    if " " in full_name:
        parts = full_name.split(None, 1)
        first_name, last_name = parts[0], parts[1]

    # Extract Username
    username = ""
    m_un = _USERNAME_RE.search(raw)
    if m_un:
        cand = m_un.group(1).strip().lstrip("@")
        if cand.lower() not in ("not", "none", "n/a", "set"):
            username = cand

    return {
        "user_id": int(uid),
        "first_name": first_name[:64],
        "last_name": last_name[:64],
        "username": username[:40],
        "started_ts": float(msg_ts or time.time()),
    }


async def _acquire_telethon_client() -> tuple[Any, bool, Path | None]:
    """Return `(client, should_disconnect, temp_session_dir)`.
    Prefers an already-connected Telethon client in memory; otherwise clones a saved `.session`
    into a temporary directory to avoid SQLite lock errors with running workers!
    """
    # 1. Reuse already-live ChatAutomation Userbot client if running!
    try:
        from app.services.chatautomation_userbot import USERBOT_BRIDGE
        cli = getattr(USERBOT_BRIDGE, "client", None)
        if cli is not None and cli.is_connected() and await cli.is_user_authorized():
            return cli, False, None
    except Exception:
        pass

    # 2. Reuse telethon_resolver client if connected & authorized
    try:
        from app.services import telethon_resolver as tr
        cli = tr._get_client()
        if cli is not None:
            if not cli.is_connected():
                await cli.connect()
            if await cli.is_user_authorized():
                return cli, False, None
    except Exception:
        pass

    # 3. Probe all authorized `.session` files cleanly via isolated temp copies (zero DB lock risk!)
    from telethon import TelegramClient

    env = _load_env_creds()
    api_id_raw = env.get("TELEGRAM_API_ID") or env.get("TG_API_ID") or ""
    api_hash = env.get("TELEGRAM_API_HASH") or env.get("TG_API_HASH") or ""
    if not api_id_raw.isdigit() or not api_hash:
        raise RuntimeError("TELEGRAM_API_ID / TELEGRAM_API_HASH missing in env.")
    api_id = int(api_id_raw)

    # ELISHA_SESSION_SHIELD_V105: NEVER clone active .session files!
    # Cloning an open Telethon auth_key triggers AuthKeyDuplicatedError and revokes ALL API sessions!
    # Step 1: Reuse an already-connected live Telethon client in this process (zero duplicate auth_key!)
    for mod_path, attr_names in (
        ("app.services.chatautomation_userbot", ("_client", "client")),
        ("app.services.telethon_resolver", ("_client",)),
        ("app.services.pdf_realtime_monitor", ("_client",)),
    ):
        try:
            mod = __import__(mod_path, fromlist=["*"])
            for an in attr_names:
                live_cli = getattr(mod, an, None)
                if live_cli is not None and live_cli.is_connected():
                    if await live_cli.is_user_authorized():
                        return live_cli, False, None
        except Exception as exc:
            logger.debug("Live client reuse skipped for %s: %s", mod_path, exc)

    # Step 2: Borrow the singleton resolver client safely (still zero cloning!)
    try:
        from app.services import telethon_resolver as _tr
        r_cli = _tr._get_client()
        if r_cli is not None:
            if not r_cli.is_connected():
                await r_cli.connect()
            if await r_cli.is_user_authorized():
                return r_cli, False, None
    except Exception as exc:
        logger.debug("Singleton resolver reuse skipped: %s", exc)

    raise RuntimeError(
        "No live authorized Owner Telethon client available (session cloning disabled by v105 Session Shield)."
    )


async def _resolve_bot_entity(client: Any, bot_username: str = "", bot_id: int = 0) -> Any:
    for target in (bot_username.lstrip("@"), bot_id):
        if not target:
            continue
        try:
            return await client.get_input_entity(target)
        except Exception:
            pass
    # Fallback: scan Owner's recent dialogs
    un_low = bot_username.lstrip("@").lower()
    async for d in client.iter_dialogs(limit=250):
        ent = getattr(d, "entity", None)
        if ent is None:
            continue
        eid = int(getattr(ent, "id", 0) or 0)
        eun = str(getattr(ent, "username", "") or "").lower()
        if (bot_id and eid == int(bot_id)) or (un_low and eun == un_low):
            return d.input_entity
    raise RuntimeError(f"Could not find bot DM chat (@{bot_username or bot_id}) in Owner's Telethon account.")


def import_recovered_users_sync(
    users: list[dict[str, Any]],
    *,
    root_dir: Path = ROOT_DIR,
) -> dict[str, int]:
    """Atomically write recovered `/start` users into ALL 3 DM stores & revive from dead caches.
    ZERO edits to `quiz_bot.db` (4,003+ questions stay 100% untouched!).
    """
    owner_ids = _get_owner_ids()
    data_dir = root_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    now_ts = time.time()

    clean_users = [u for u in users if int(u["user_id"]) > 0 and int(u["user_id"]) not in owner_ids]
    stats = {
        "input_unique": len(clean_users),
        "dm_eng_added": 0,
        "dm_eng_upgraded": 0,
        "forensic_added": 0,
        "scholars_added_or_updated": 0,
        "dead_cache_revived": 0,
        "countdown_revived": 0,
        "total_reachable_dm": 0,
    }
    if not clean_users:
        return stats

    # 1. data/dm_engagement.db -> dm_contacts
    dme_db = data_dir / "dm_engagement.db"
    if dme_db.is_file():
        con = sqlite3.connect(str(dme_db), timeout=20.0)
        try:
            con.execute("PRAGMA busy_timeout=15000;")
            for u in clean_users:
                uid = int(u["user_id"])
                fn, ln, un = u["first_name"], u["last_name"], u["username"]
                ts = float(u.get("started_ts") or now_ts)
                cur = con.execute(
                    """
                    INSERT OR IGNORE INTO dm_contacts(
                        user_id, username, first_name, last_name, source, status,
                        first_seen_ts, last_seen_ts, last_user_msg_ts, total_user_msgs
                    ) VALUES (?, ?, ?, ?, 'live_dm', 'active', ?, ?, ?, 1)
                    """,
                    (uid, un, fn, ln, ts, ts, ts),
                )
                if cur.rowcount > 0:
                    stats["dm_eng_added"] += 1
                else:
                    cur2 = con.execute(
                        """
                        UPDATE dm_contacts
                        SET source = CASE WHEN source IN ('quiz_db', '') THEN 'live_dm' ELSE source END,
                            status = 'active',
                            username = CASE WHEN ? != '' THEN ? ELSE username END,
                            first_name = CASE WHEN ? != '' THEN ? ELSE first_name END,
                            last_name = CASE WHEN ? != '' THEN ? ELSE last_name END,
                            last_seen_ts = MAX(COALESCE(last_seen_ts, 0), ?),
                            last_user_msg_ts = MAX(COALESCE(last_user_msg_ts, 0), ?)
                        WHERE user_id = ?
                          AND (source IN ('quiz_db', '') OR status != 'active' OR COALESCE(last_seen_ts, 0) < ?)
                        """,
                        (un, un, fn, fn, ln, ln, ts, ts, uid, ts),
                    )
                    if cur2.rowcount > 0:
                        stats["dm_eng_upgraded"] += 1
            con.commit()
            row = con.execute(
                "SELECT COUNT(*) FROM dm_contacts WHERE status='active' AND source IN ('live_dm', 'forensic_dm', 'miniapp')"
            ).fetchone()
            stats["total_reachable_dm"] = int((row[0] if row else 0) or 0)
        finally:
            con.close()

    # 2. data/dm_forensic_archive.db -> dm_users
    for_db = data_dir / "dm_forensic_archive.db"
    if for_db.is_file():
        con = sqlite3.connect(str(for_db), timeout=20.0)
        try:
            con.execute("PRAGMA busy_timeout=15000;")
            for u in clean_users:
                uid = int(u["user_id"])
                fn, ln, un = u["first_name"], u["last_name"], u["username"]
                ts = float(u.get("started_ts") or now_ts)
                cur = con.execute(
                    """
                    INSERT OR IGNORE INTO dm_users(
                        user_id, username, first_name, last_name, language_code, is_premium,
                        first_seen_ts, last_seen_ts, in_count, out_count, last_preview
                    ) VALUES (?, ?, ?, ?, '', 0, ?, ?, 1, 1, '/start [rescued]')
                    """,
                    (uid, un, fn, ln, ts, ts),
                )
                if cur.rowcount > 0:
                    stats["forensic_added"] += 1
                else:
                    con.execute(
                        """
                        UPDATE dm_users
                        SET last_seen_ts = MAX(last_seen_ts, ?),
                            in_count = MAX(in_count, 1),
                            username = CASE WHEN ? != '' THEN ? ELSE username END,
                            first_name = CASE WHEN ? != '' THEN ? ELSE first_name END
                        WHERE user_id = ?
                        """,
                        (ts, un, un, fn, fn, uid),
                    )
            con.commit()
        finally:
            con.close()

    # 3. data/scholars_dm_recipients.json (confirmed /start entries -> Tier-1 Active DM Priority!)
    reg_p = data_dir / "scholars_dm_recipients.json"
    try:
        reg = json.loads(reg_p.read_text(encoding="utf-8")) if reg_p.is_file() else {}
        if not isinstance(reg, dict):
            reg = {}
        changed = False
        for u in clean_users:
            uid = int(u["user_id"])
            k = str(uid)
            iso_s = datetime.fromtimestamp(float(u.get("started_ts") or now_ts), timezone.utc).isoformat()
            prev = reg.get(k) if isinstance(reg.get(k), dict) else {}
            prev_started = prev.get("first_started_at")
            if (not prev) or (not prev_started) or (str(prev.get("source") or "") not in ("start", "live_dm")):
                stats["scholars_added_or_updated"] += 1
                changed = True
            reg[k] = {
                **prev,
                "id": uid,
                "username": u["username"] or prev.get("username"),
                "first_name": u["first_name"] or prev.get("first_name") or "User",
                "last_name": u["last_name"] or prev.get("last_name"),
                "source": "start",
                "first_started_at": prev_started or iso_s,
                "last_started_at": iso_s,
            }
        if changed:
            tmp = reg_p.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, reg_p)
    except Exception as exc:
        logger.warning("Failed updating scholars_dm_recipients.json: %s", exc)

    # 4. Revive from scholars_dm_dead_cache.json
    dead_p = data_dir / "scholars_dm_dead_cache.json"
    if dead_p.is_file():
        try:
            dc = json.loads(dead_p.read_text(encoding="utf-8"))
            if isinstance(dc, dict):
                rev = 0
                for u in clean_users:
                    if str(int(u["user_id"])) in dc:
                        dc.pop(str(int(u["user_id"])), None)
                        rev += 1
                if rev > 0:
                    tmp = dead_p.with_suffix(".tmp")
                    tmp.write_text(json.dumps(dc, ensure_ascii=False), encoding="utf-8")
                    os.replace(tmp, dead_p)
                    stats["dead_cache_revived"] = rev
        except Exception:
            pass

    # 5. Revive from countdown_dm_reports.db -> countdown_dm_suppressed_users
    cd_db = data_dir / "countdown_dm_reports.db"
    if cd_db.is_file():
        con = sqlite3.connect(str(cd_db), timeout=15.0)
        try:
            rev_c = 0
            for u in clean_users:
                cur = con.execute("DELETE FROM countdown_dm_suppressed_users WHERE user_id=?", (int(u["user_id"]),))
                rev_c += int(cur.rowcount or 0)
            con.commit()
            stats["countdown_revived"] = rev_c
        except Exception:
            pass
        finally:
            con.close()

    return stats


async def scan_owner_bot_dm_and_rescue(
    *,
    since_raw: str = "7:38pm",
    bot_username: str = "",
    bot_id: int = 0,
    max_messages: int = 8000,
    progress_cb: Any = None,
) -> dict[str, Any]:
    """Scan Owner's DM history with Elisha bot via Telethon and restore every `/start` user since `since_raw`."""
    since_dt, since_label = parse_since_ist(since_raw)
    since_utc = since_dt.astimezone(timezone.utc) if since_dt is not None else None

    if not bot_username and not bot_id:
        env = _load_env_creds()
        bot_username = (env.get("BOT_USERNAME") or "Elisha_m_bot").strip().lstrip("@")
        tok = (env.get("BOT_TOKEN") or "").strip()
        if ":" in tok and tok.split(":", 1)[0].isdigit():
            bot_id = int(tok.split(":", 1)[0])

    client, should_disc, tmp_dir = await _acquire_telethon_client()
    scanned = 0
    matched_msgs = 0
    users_map: dict[int, dict[str, Any]] = {}

    try:
        peer = await _resolve_bot_entity(client, bot_username=bot_username, bot_id=bot_id)
        async for msg in client.iter_messages(peer, limit=max_messages):
            msg_date = getattr(msg, "date", None)
            if msg_date is not None:
                if msg_date.tzinfo is None:
                    msg_date = msg_date.replace(tzinfo=timezone.utc)
                if since_utc is not None and msg_date < since_utc:
                    break
            scanned += 1
            txt = getattr(msg, "raw_text", None) or getattr(msg, "message", None) or ""
            if txt:
                parsed = extract_started_user_from_notification(
                    txt,
                    entities=getattr(msg, "entities", None),
                    msg_ts=msg_date.timestamp() if msg_date else time.time(),
                )
                if parsed:
                    matched_msgs += 1
                    uid = int(parsed["user_id"])
                    prev = users_map.get(uid)
                    if prev is None:
                        users_map[uid] = parsed
                    else:
                        # Keep earliest started_ts, fill any missing name/username
                        prev["started_ts"] = min(prev["started_ts"], parsed["started_ts"])
                        if not prev["first_name"] and parsed["first_name"]:
                            prev["first_name"] = parsed["first_name"]
                        if not prev["username"] and parsed["username"]:
                            prev["username"] = parsed["username"]

            if progress_cb and scanned % 250 == 0:
                try:
                    await progress_cb(scanned, len(users_map))
                except Exception:
                    pass
    finally:
        if should_disc:
            try:
                await client.disconnect()
            except Exception:
                pass
        if tmp_dir is not None:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    recovered_list = sorted(users_map.values(), key=lambda x: x["started_ts"])
    import_stats = await asyncio.to_thread(import_recovered_users_sync, recovered_list)

    # Queue Cloud Vault sync immediately so Render never loses recovered users!
    vault_pushed = False
    try:
        import sync_state as _ss
        _ss.request_instant_sync("dm_start_rescue")
        if _ss.has_token() and len(recovered_list) > 0:
            res_p = await asyncio.to_thread(_ss.push_state_detailed, only_if_changed=False, reason="dm_start_rescue")
            vault_pushed = bool(res_p.get("pushed"))
    except Exception as exc:
        logger.warning("Post-rescue Cloud Vault push note: %s", exc)

    return {
        "since_label": since_label,
        "messages_scanned": scanned,
        "matched_notifications": matched_msgs,
        "unique_users_found": len(recovered_list),
        "vault_pushed": vault_pushed,
        **import_stats,
    }


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Scan Owner DM with ELISHA bot and rescue /start users")
    ap.add_argument("--since", default="7:38pm", help="Start time in IST (e.g. '7:38pm', '19:38', '24h', 'all')")
    ap.add_argument("--max", type=int, default=8000, help="Max messages to inspect")
    ns = ap.parse_args()
    res = asyncio.run(scan_owner_bot_dm_and_rescue(since_raw=ns.since, max_messages=ns.max))
    print(json.dumps(res, indent=2, ensure_ascii=False))
