"""app/services/sangmata_pro.py — Sangmata Pro v2 (Event-Driven Zero-Load + Fixed DM Controls).

Key upgrades in v2:
- Event-Only mode by default (background_poll_enabled=False): NO periodic Telethon polling,
  NO heavy startup member seeding. Scans ONLY when a user joins a tracked group or sends
  a new message after changing name/username (with O(1) RAM snapshot cache).
- Account Deleted detection (name -> "-" or entity.deleted) with "🏷 Account Deleted 🗑" tag
  + configurable 10s auto-delete; normal name/username changes default to 5m (300s) auto-delete.
- High-priority (group=-120) CallbackQueryHandler & DM input handler with full error reporting
  so 👥 Groups & Topics, Add/Remove Group, Set/Remove Topic, and Timers buttons always work.
"""
from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import re
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ApplicationHandlerStop, ContextTypes

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
BASE_DIR = Path(__file__).resolve().parents[2]
CONFIG_PATH = BASE_DIR / "app" / "data" / "sangmata_pro_config.json"
DEFAULT_TARGET_CHAT = -1004424008724

_LOCK = threading.RLock()
_PENDING_TTL_SECONDS = 300

# Cached active group IDs for O(1) message-event lookup
_ACTIVE_GROUPS_CACHE: set[int] | None = None
_ACTIVE_GROUPS_MTIME: float = 0.0

_HOOKS: dict[str, Any] = {
    "owner_id": 8949872235,
    "get_enabled": None,
    "set_enabled": None,
    "connect_db": None,
    "poll_fn": None,
    "seed_fn": None,
}


def bind_sangmata_hooks(
    *,
    owner_id: int,
    get_enabled: Callable[[], bool],
    set_enabled: Callable[[bool], None],
    connect_db: Callable[[], Any],
    poll_fn: Callable | None = None,
    seed_fn: Callable | None = None,
) -> None:
    _HOOKS["owner_id"] = int(owner_id)
    _HOOKS["get_enabled"] = get_enabled
    _HOOKS["set_enabled"] = set_enabled
    _HOOKS["connect_db"] = connect_db
    if poll_fn is not None:
        _HOOKS["poll_fn"] = poll_fn
    if seed_fn is not None:
        _HOOKS["seed_fn"] = seed_fn


def _owner_id() -> int:
    return int(_HOOKS.get("owner_id") or 8949872235)


def _is_owner_private(update: Update) -> bool:
    u = update.effective_user
    c = update.effective_chat
    return bool(u and c and u.id == _owner_id() and c.type == "private")


def _today_ist() -> str:
    return datetime.now(IST).date().isoformat()


def _default_config(default_chat: int = DEFAULT_TARGET_CHAT) -> dict[str, Any]:
    return {
        "version": 2,
        "background_poll_enabled": False,
        "auto_delete_enabled": True,
        "deleted_delete_sec": 10,
        "change_delete_sec": 300,
        "poll_interval_sec": 300,
        "groups": {
            str(int(default_chat)): {
                "title": "Scholar's Kingdom",
                "topic_id": None,
                "enabled": True,
                "added_at": time.time(),
            }
        },
        "stats": {
            "day_ist": _today_ist(),
            "changes_today": 0,
            "deleted_today": 0,
        },
    }


def _invalidate_group_cache() -> None:
    global _ACTIVE_GROUPS_CACHE, _ACTIVE_GROUPS_MTIME
    _ACTIVE_GROUPS_CACHE = None
    _ACTIVE_GROUPS_MTIME = 0.0


def _write_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".smpro_", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
    _invalidate_group_cache()


def load_config(default_chat: int = DEFAULT_TARGET_CHAT) -> dict[str, Any]:
    with _LOCK:
        cfg: dict[str, Any] | None = None
        try:
            if CONFIG_PATH.exists():
                raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    cfg = raw
        except Exception:
            cfg = None

        if cfg is None:
            cfg = _default_config(default_chat)
            try:
                _write_atomic(CONFIG_PATH, cfg)
            except Exception:
                pass
            return cfg

        dirty = False
        if int(cfg.get("version", 1) or 1) < 2:
            # Migrate v1 -> v2: turn OFF heavy continuous background polling by default
            cfg["version"] = 2
            cfg["background_poll_enabled"] = False
            dirty = True

        cfg.setdefault("background_poll_enabled", False)
        cfg.setdefault("auto_delete_enabled", True)
        cfg.setdefault("deleted_delete_sec", 10)
        cfg.setdefault("change_delete_sec", 300)
        cfg.setdefault("poll_interval_sec", 300)
        if not isinstance(cfg.get("groups"), dict):
            cfg["groups"] = _default_config(default_chat)["groups"]
            dirty = True
        stats = cfg.setdefault("stats", {})
        if stats.get("day_ist") != _today_ist():
            cfg["stats"] = {"day_ist": _today_ist(), "changes_today": 0, "deleted_today": 0}
        if dirty:
            try:
                _write_atomic(CONFIG_PATH, cfg)
            except Exception:
                pass
        return cfg


def save_config(cfg: dict[str, Any]) -> None:
    with _LOCK:
        _write_atomic(CONFIG_PATH, cfg)


def is_background_poll_enabled() -> bool:
    return bool(load_config().get("background_poll_enabled", False))


def get_active_groups(default_chat: int = DEFAULT_TARGET_CHAT) -> list[int]:
    cfg = load_config(default_chat)
    out: list[int] = []
    for k, meta in cfg.get("groups", {}).items():
        if isinstance(meta, dict) and meta.get("enabled", True):
            try:
                out.append(int(k))
            except (TypeError, ValueError):
                pass
    return out


def is_group_tracked_fast(chat_id: int, default_chat: int = DEFAULT_TARGET_CHAT) -> bool:
    """Fast O(1) RAM check for incoming group messages (reloads only if config file mtime changed)."""
    global _ACTIVE_GROUPS_CACHE, _ACTIVE_GROUPS_MTIME
    try:
        mtime = CONFIG_PATH.stat().st_mtime if CONFIG_PATH.exists() else -1.0
    except OSError:
        mtime = -1.0
    if _ACTIVE_GROUPS_CACHE is None or mtime != _ACTIVE_GROUPS_MTIME:
        _ACTIVE_GROUPS_CACHE = set(get_active_groups(default_chat))
        _ACTIVE_GROUPS_MTIME = mtime
    return int(chat_id) in _ACTIVE_GROUPS_CACHE


def get_all_configured_groups(default_chat: int = DEFAULT_TARGET_CHAT) -> list[tuple[int, dict[str, Any]]]:
    cfg = load_config(default_chat)
    items: list[tuple[int, dict[str, Any]]] = []
    for k, meta in cfg.get("groups", {}).items():
        try:
            cid = int(k)
        except (TypeError, ValueError):
            continue
        if isinstance(meta, dict):
            items.append((cid, meta))
    items.sort(key=lambda x: (not x[1].get("enabled", True), str(x[1].get("title") or "").lower(), x[0]))
    return items


def get_group_topic(chat_id: int) -> int | None:
    cfg = load_config()
    meta = cfg.get("groups", {}).get(str(int(chat_id)))
    if not isinstance(meta, dict):
        return None
    tid = meta.get("topic_id")
    if tid in (None, "", 0, "0"):
        return None
    try:
        return int(tid)
    except (TypeError, ValueError):
        return None


def get_poll_interval_sec() -> int:
    cfg = load_config()
    return max(30, min(86400, int(cfg.get("poll_interval_sec", 300) or 300)))


def upsert_group(chat_id: int, title: str | None = None, topic_id: int | None = None) -> dict[str, Any]:
    with _LOCK:
        cfg = load_config()
        key = str(int(chat_id))
        existing = cfg.setdefault("groups", {}).get(key)
        if not isinstance(existing, dict):
            existing = {
                "title": (title or f"Group {chat_id}").strip(),
                "topic_id": int(topic_id) if (topic_id is not None and int(topic_id) > 0) else None,
                "enabled": True,
                "added_at": time.time(),
            }
            cfg["groups"][key] = existing
        else:
            if title:
                existing["title"] = title.strip()
            if topic_id is not None:
                existing["topic_id"] = int(topic_id) if int(topic_id) > 0 else None
            existing["enabled"] = True
        save_config(cfg)
        return existing


def update_group_title_if_changed(chat_id: int, title: str | None) -> None:
    clean = str(title or "").strip()
    if not clean:
        return
    with _LOCK:
        cfg = load_config()
        meta = cfg.get("groups", {}).get(str(int(chat_id)))
        if isinstance(meta, dict) and meta.get("title") != clean:
            meta["title"] = clean
            try:
                save_config(cfg)
            except Exception:
                pass


def remove_group(chat_id: int) -> bool:
    with _LOCK:
        cfg = load_config()
        key = str(int(chat_id))
        if key in cfg.get("groups", {}):
            del cfg["groups"][key]
            save_config(cfg)
            return True
        return False


def set_group_topic(chat_id: int, topic_id: int | None) -> bool:
    with _LOCK:
        cfg = load_config()
        key = str(int(chat_id))
        meta = cfg.get("groups", {}).get(key)
        if not isinstance(meta, dict):
            return False
        meta["topic_id"] = int(topic_id) if (topic_id is not None and int(topic_id) > 0) else None
        save_config(cfg)
        return True


def toggle_group_enabled(chat_id: int) -> bool | None:
    with _LOCK:
        cfg = load_config()
        key = str(int(chat_id))
        meta = cfg.get("groups", {}).get(key)
        if not isinstance(meta, dict):
            return None
        meta["enabled"] = not bool(meta.get("enabled", True))
        save_config(cfg)
        return bool(meta["enabled"])


def fmt_duration(seconds: int | float) -> str:
    sec = max(0, int(round(float(seconds))))
    if sec < 60:
        return f"{sec}s"
    if sec % 3600 == 0:
        return f"{sec // 3600}h"
    if sec % 60 == 0:
        return f"{sec // 60}m"
    m, s = divmod(sec, 60)
    return f"{m}m {s}s"


def parse_user_duration(raw: str) -> int | None:
    s = str(raw or "").strip().lower()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    total = 0
    found = False
    for num, unit in re.findall(r"(\d+)\s*(h|hr|hrs|hour|hours|m|min|mins|minute|minutes|s|sec|secs|second|seconds)", s):
        found = True
        v = int(num)
        if unit.startswith("h"):
            total += v * 3600
        elif unit.startswith("m"):
            total += v * 60
        else:
            total += v
    return total if found and total > 0 else None


def parse_chat_or_topic_input(raw: str) -> tuple[int | None, int | None]:
    """Extract (chat_id, topic_id) from raw ID, '-100... 12345', or Telegram t.me/c/... link."""
    s = str(raw or "").strip()
    m = re.search(r"t\.me/c/(\d+)(?:/(\d+))?(?:/(\d+))?", s)
    if m:
        chat_id = int("-100" + m.group(1))
        topic_id = int(m.group(2)) if m.group(2) else None
        return chat_id, topic_id

    parts = s.split()
    if len(parts) == 2 and re.fullmatch(r"-\d+", parts[0]) and parts[1].isdigit():
        return int(parts[0]), int(parts[1])

    if re.fullmatch(r"-?\d+", s):
        val = int(s)
        if val < 0:
            return val, None
        return None, val
    return None, None


# ==============================================================================
# DELETED ACCOUNT DETECTION + ALERT FORMATTING + SMART AUTO-DELETE DELIVERY
# ==============================================================================
def is_deleted_account_change(
    kind: str,
    previous: str,
    current: str,
    *,
    entity_deleted: bool = False,
) -> bool:
    if entity_deleted:
        return True
    prev_s = str(previous or "").strip()
    curr_s = str(current or "").strip()
    if kind == "name" and curr_s in ("", "-", "Deleted Account") and prev_s not in ("", "-"):
        return True
    return False


def format_sangmata_alert(
    user_id: int,
    kind: str,
    previous: str,
    current: str,
    *,
    is_deleted: bool = False,
) -> str:
    prev_esc = html.escape(str(previous))
    curr_esc = html.escape(str(current))
    if is_deleted:
        return (
            f"👀 User <code>{user_id}</code> changed {html.escape(kind)} "
            f"from <code>{prev_esc}</code> to <code>{curr_esc}</code>\n"
            f"🏷 <b>Account Deleted</b> 🗑"
        )
    return (
        f"👀 User <code>{user_id}</code> changed {html.escape(kind)} "
        f"from <code>{prev_esc}</code> to <code>{curr_esc}</code>"
    )


async def _job_delete_notice(context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id, message_id = context.job.data
    try:
        await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
    except Exception as exc:
        if "message to delete not found" not in str(exc).lower() and "can't be deleted" not in str(exc).lower():
            print(f"SANGMATA: Auto-delete failed ({chat_id}/{message_id}): {exc!r}", flush=True)


async def _sleep_and_delete(bot: Any, chat_id: int, message_id: int, delay: int) -> None:
    try:
        await asyncio.sleep(max(1, int(delay)))
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except Exception as exc:
        if "message to delete not found" not in str(exc).lower() and "can't be deleted" not in str(exc).lower():
            print(f"SANGMATA: Auto-delete failed ({chat_id}/{message_id}): {exc!r}", flush=True)


def _record_delivery_stat(is_deleted: bool) -> None:
    with _LOCK:
        cfg = load_config()
        st = cfg.setdefault("stats", {"day_ist": _today_ist(), "changes_today": 0, "deleted_today": 0})
        if st.get("day_ist") != _today_ist():
            st["day_ist"] = _today_ist()
            st["changes_today"] = 0
            st["deleted_today"] = 0
        st["changes_today"] = int(st.get("changes_today", 0)) + 1
        if is_deleted:
            st["deleted_today"] = int(st.get("deleted_today", 0)) + 1
        try:
            save_config(cfg)
        except Exception:
            pass


async def deliver_sangmata_alert(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    user_id: int,
    kind: str,
    previous: str,
    current: str,
    *,
    entity_deleted: bool = False,
    force_topic_id: int | None = None,
) -> bool:
    cfg = load_config()
    is_deleted = is_deleted_account_change(kind, previous, current, entity_deleted=entity_deleted)
    text = format_sangmata_alert(user_id, kind, previous, current, is_deleted=is_deleted)
    topic_id = force_topic_id if force_topic_id is not None else get_group_topic(chat_id)

    bot = context.application.bot if getattr(context, "application", None) else context.bot
    send_kwargs: dict[str, Any] = {
        "chat_id": int(chat_id),
        "text": text,
        "parse_mode": "HTML",
    }
    if topic_id is not None and int(topic_id) > 0:
        send_kwargs["message_thread_id"] = int(topic_id)

    try:
        sent_message = await bot.send_message(**send_kwargs)
    except Exception as exc:
        if "message_thread_id" in send_kwargs and any(
            tok in str(exc).lower() for tok in ("thread", "topic", "forum")
        ):
            send_kwargs.pop("message_thread_id", None)
            try:
                sent_message = await bot.send_message(**send_kwargs)
            except Exception as exc2:
                print(f"SANGMATA: Delivery failed for chat={chat_id}: {exc2!r}", flush=True)
                return False
        else:
            print(f"SANGMATA: Delivery failed for chat={chat_id}: {exc!r}", flush=True)
            return False

    _record_delivery_stat(is_deleted)

    if bool(cfg.get("auto_delete_enabled", True)):
        delay = (
            max(1, int(cfg.get("deleted_delete_sec", 10) or 10))
            if is_deleted
            else max(1, int(cfg.get("change_delete_sec", 300) or 300))
        )
        app = getattr(context, "application", None)
        jq = getattr(app, "job_queue", None) if app is not None else getattr(context, "job_queue", None)
        if jq is not None:
            jq.run_once(
                _job_delete_notice,
                when=delay,
                data=(sent_message.chat_id, sent_message.message_id),
            )
        else:
            asyncio.create_task(_sleep_and_delete(bot, sent_message.chat_id, sent_message.message_id, delay))

    tag = "ACCOUNT_DELETED" if is_deleted else kind
    print(f"SANGMATA: Delivered {tag} update for {user_id} -> chat={chat_id} topic={topic_id}", flush=True)
    return True


def sync_background_poll_job(application: Any) -> bool:
    """Start or completely remove the repeating background poll job based on config."""
    poll_fn = _HOOKS.get("poll_fn")
    jq = getattr(application, "job_queue", None)
    if jq is None:
        return False
    try:
        for job in jq.get_jobs_by_name("sangmata_profile_monitor"):
            job.schedule_removal()
        if not is_background_poll_enabled():
            print("SANGMATA: Background continuous scan is OFF (Event-only mode active — zero load).", flush=True)
            return True
        if poll_fn is None:
            return False
        interval = get_poll_interval_sec()
        jq.run_repeating(
            poll_fn,
            interval=interval,
            first=min(15, interval),
            name="sangmata_profile_monitor",
        )
        print(f"SANGMATA: Background poll enabled (every {interval}s).", flush=True)
        return True
    except Exception as exc:
        print(f"SANGMATA: Poll job sync failed: {exc!r}", flush=True)
        return False


def reschedule_poll_job(application: Any) -> bool:
    return sync_background_poll_job(application)


# ==============================================================================
# OWNER DM PRO CONTROL PANEL (/sangmata)
# ==============================================================================
def _db_stats() -> dict[str, Any]:
    out: dict[str, Any] = {"users": 0, "history": 0, "known_groups": []}
    conn_fn = _HOOKS.get("connect_db")
    if not callable(conn_fn):
        return out
    try:
        with conn_fn() as db:
            out["users"] = int(db.execute("SELECT COUNT(*) FROM sangmata_users").fetchone()[0])
            out["history"] = int(db.execute("SELECT COUNT(*) FROM sangmata_history").fetchone()[0])
            rows = db.execute(
                """
                SELECT chat_id, MAX(chat_title) AS title, COUNT(*) AS members
                FROM sangmata_groups
                GROUP BY chat_id
                ORDER BY members DESC
                LIMIT 15
                """
            ).fetchall()
            out["known_groups"] = [
                {"chat_id": int(r["chat_id"]), "title": str(r["title"] or f"Group {r['chat_id']}"), "members": int(r["members"])}
                for r in rows
            ]
    except Exception:
        pass
    return out


def _get_tracking_enabled() -> bool:
    fn = _HOOKS.get("get_enabled")
    return bool(fn()) if callable(fn) else True


def _set_tracking_enabled(val: bool) -> None:
    fn = _HOOKS.get("set_enabled")
    if callable(fn):
        fn(bool(val))


def render_dashboard_html() -> str:
    cfg = load_config()
    on = _get_tracking_enabled()
    bg_poll = bool(cfg.get("background_poll_enabled", False))
    auto_del = bool(cfg.get("auto_delete_enabled", True))
    del_sec = int(cfg.get("deleted_delete_sec", 10) or 10)
    chg_sec = int(cfg.get("change_delete_sec", 300) or 300)
    poll_sec = int(cfg.get("poll_interval_sec", 300) or 300)
    groups = get_all_configured_groups()
    active_cnt = sum(1 for _, m in groups if m.get("enabled", True))
    st = cfg.get("stats", {})
    dbs = _db_stats()

    mode_str = (
        f"🔄 Event + Bg Poll ({fmt_duration(poll_sec)})"
        if bg_poll
        else "⚡ Event-Only (New Msg / Join • Zero Load)"
    )

    lines = [
        "👁️ <b>ELISHA SANGMATA PRO • MISSION CONTROL</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"📡 <b>Sangmata Tracking:</b> {'🟢 ON' if on else '🔴 OFF'}",
        f"⚙️ <b>Scan Mode:</b> <b>{mode_str}</b>",
        f"🧹 <b>Auto-Delete Alerts:</b> {'🟢 ON' if auto_del else '🔴 OFF'}",
        f"🗑 <b>Account Deleted Tag + Delete:</b> <b>{fmt_duration(del_sec)}</b>",
        f"✏️ <b>Name/Username Change Delete:</b> <b>{fmt_duration(chg_sec)}</b>",
        "",
        f"👥 <b>Active Groups ({active_cnt}/{len(groups)}):</b>",
    ]
    if not groups:
        lines.append("   <i>No groups added yet. Tap 👥 Groups &amp; Topics → ➕ Add Group.</i>")
    else:
        for cid, meta in groups[:8]:
            icon = "🟢" if meta.get("enabled", True) else "⏸"
            title = html.escape(str(meta.get("title") or f"Group {cid}")[:32])
            tid = meta.get("topic_id")
            topic_str = f"Topic <code>#{tid}</code>" if tid else "Main Chat"
            lines.append(f"   {icon} <b>{title}</b> (<code>{cid}</code>) • {topic_str}")
        if len(groups) > 8:
            lines.append(f"   <i>… +{len(groups) - 8} more (tap 👥 Groups &amp; Topics)</i>")

    lines += [
        "",
        f"📊 <b>Today:</b> {st.get('changes_today', 0)} alerts (🗑 {st.get('deleted_today', 0)} deleted accounts)",
        f"🗄 <b>Database:</b> {dbs['users']:,} users • {dbs['history']:,} history logs",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        "<i>Commands: /sangmata • /sangmataon • /sangmataoff • /namehistory ID • /usernamehistory ID</i>",
    ]
    return "\n".join(lines)[:4050]


def _dashboard_kb() -> InlineKeyboardMarkup:
    on = _get_tracking_enabled()
    cfg = load_config()
    auto_del = bool(cfg.get("auto_delete_enabled", True))
    bg_poll = bool(cfg.get("background_poll_enabled", False))
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                f"📡 Sangmata: {'ON ✅' if on else 'OFF 🔴'}",
                callback_data="smpro:toggle_main",
            ),
            InlineKeyboardButton(
                f"🧹 Auto-Del: {'ON ✅' if auto_del else 'OFF 🔴'}",
                callback_data="smpro:toggle_autodel",
            ),
        ],
        [
            InlineKeyboardButton(
                f"🔄 Bg Scan: {'ON ⚠️' if bg_poll else 'OFF ⚡'}",
                callback_data="smpro:toggle_bgpoll",
            ),
            InlineKeyboardButton("⏱ Timers", callback_data="smpro:timers"),
        ],
        [
            InlineKeyboardButton("👥 Groups & Topics", callback_data="smpro:groups"),
            InlineKeyboardButton("🔍 History Lookup", callback_data="smpro:history_prompt"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh", callback_data="smpro:home"),
            InlineKeyboardButton("❌ Close", callback_data="smpro:close"),
        ],
    ])


def _render_groups_view() -> tuple[str, InlineKeyboardMarkup]:
    groups = get_all_configured_groups()
    lines = [
        "👥 <b>SANGMATA • GROUPS &amp; FORUM TOPICS</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
    ]
    rows: list[list[InlineKeyboardButton]] = []
    if not groups:
        lines.append("<i>No group configured yet. Tap ➕ Add Group below.</i>")
    else:
        for idx, (cid, meta) in enumerate(groups[:15], start=1):
            icon = "🟢" if meta.get("enabled", True) else "⏸"
            raw_title = str(meta.get("title") or "").strip() or f"Group {cid}"
            title = html.escape(raw_title[:30])
            tid = meta.get("topic_id")
            t_label = f"Topic #{tid}" if tid else "Main/General"
            lines.append(f"{idx}. {icon} <b>{title}</b>\n   ID: <code>{cid}</code> • 📌 {t_label}")
            clean_short = re.sub(r"[^0-9A-Za-z_ .-]+", "", raw_title).strip()
            short = (clean_short or f"Group {cid}")[:16]
            rows.append([
                InlineKeyboardButton(f"{icon} {short}", callback_data=f"smpro:grp:open:{cid}"),
                InlineKeyboardButton("📌 Topic", callback_data=f"smpro:grp:topic:{cid}"),
                InlineKeyboardButton("🗑 Del", callback_data=f"smpro:grp:del_ask:{cid}"),
            ])

    rows.append([InlineKeyboardButton("➕ Add Group", callback_data="smpro:grp:add")])
    rows.append([InlineKeyboardButton("⬅️ Back to Dashboard", callback_data="smpro:home")])
    return "\n".join(lines)[:4050], InlineKeyboardMarkup(rows)


def _render_single_group_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = load_config()
    meta = cfg.get("groups", {}).get(str(int(chat_id)))
    if not isinstance(meta, dict):
        return _render_groups_view()
    on = bool(meta.get("enabled", True))
    title = html.escape(str(meta.get("title") or f"Group {chat_id}"))
    tid = meta.get("topic_id")
    topic_txt = f"<code>{tid}</code> (Forum Topic)" if tid else "<i>None (Main / General chat)</i>"

    text = (
        f"⚙️ <b>GROUP SETTINGS</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🏷 <b>Group:</b> {title}\n"
        f"🆔 <b>Chat ID:</b> <code>{chat_id}</code>\n"
        f"📡 <b>Status:</b> {'🟢 Active' if on else '⏸ Paused'}\n"
        f"📌 <b>Forum Topic ID:</b> {topic_txt}\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━"
    )
    kb_rows = [
        [
            InlineKeyboardButton(
                f"📡 {'Pause Group' if on else 'Enable Group'}",
                callback_data=f"smpro:grp:toggle:{chat_id}",
            ),
            InlineKeyboardButton("🧪 Test Alert", callback_data=f"smpro:grp:test:{chat_id}"),
        ],
        [
            InlineKeyboardButton("📌 Set / Change Topic", callback_data=f"smpro:grp:topic:{chat_id}"),
            InlineKeyboardButton("🧹 Remove Topic", callback_data=f"smpro:grp:topic_clear:{chat_id}"),
        ],
        [
            InlineKeyboardButton("🗑 Remove Group", callback_data=f"smpro:grp:del_ask:{chat_id}"),
            InlineKeyboardButton("⬅️ Back", callback_data="smpro:groups"),
        ],
    ]
    return text, InlineKeyboardMarkup(kb_rows)


def _render_timers_view() -> tuple[str, InlineKeyboardMarkup]:
    cfg = load_config()
    auto_del = bool(cfg.get("auto_delete_enabled", True))
    bg_poll = bool(cfg.get("background_poll_enabled", False))
    del_sec = int(cfg.get("deleted_delete_sec", 10) or 10)
    chg_sec = int(cfg.get("change_delete_sec", 300) or 300)
    poll_sec = int(cfg.get("poll_interval_sec", 300) or 300)

    text = (
        "⏱ <b>SANGMATA • TIMERS &amp; SCAN MODE</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🧹 <b>Auto-Delete Master:</b> {'🟢 ON' if auto_del else '🔴 OFF'}\n"
        f"🔄 <b>Background Anytime Scan:</b> {'🟢 ON' if bg_poll else '🔴 OFF (Event-Only ⚡)'}\n"
        f"🗑 <b>Account Deleted Delete Time:</b> <b>{fmt_duration(del_sec)}</b>\n"
        f"✏️ <b>Name/Username Change Delete Time:</b> <b>{fmt_duration(chg_sec)}</b>\n"
        f"⏲ <b>Bg Poll Interval (if ON):</b> <b>{fmt_duration(poll_sec)}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "<i>Tap a preset or choose Custom and enter your interval (e.g., 15s, 5m):</i>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                f"🧹 Auto-Delete: {'ON ✅' if auto_del else 'OFF 🔴'}",
                callback_data="smpro:toggle_autodel_timers",
            ),
            InlineKeyboardButton(
                f"🔄 Bg Scan: {'ON ⚠️' if bg_poll else 'OFF ⚡'}",
                callback_data="smpro:toggle_bgpoll_timers",
            ),
        ],
        [
            InlineKeyboardButton("🗑 Del: 5s", callback_data="smpro:set_time:deleted_delete_sec:5"),
            InlineKeyboardButton("🗑 10s", callback_data="smpro:set_time:deleted_delete_sec:10"),
            InlineKeyboardButton("🗑 20s", callback_data="smpro:set_time:deleted_delete_sec:20"),
            InlineKeyboardButton("✏️ Custom", callback_data="smpro:custom_time:deleted_delete_sec"),
        ],
        [
            InlineKeyboardButton("✏️ Chg: 1m", callback_data="smpro:set_time:change_delete_sec:60"),
            InlineKeyboardButton("✏️ 2m", callback_data="smpro:set_time:change_delete_sec:120"),
            InlineKeyboardButton("✏️ 5m", callback_data="smpro:set_time:change_delete_sec:300"),
            InlineKeyboardButton("✏️ Custom", callback_data="smpro:custom_time:change_delete_sec"),
        ],
        [InlineKeyboardButton("⬅️ Back to Dashboard", callback_data="smpro:home")],
    ])
    return text, kb


async def _safe_edit(query, text: str, kb: InlineKeyboardMarkup) -> None:
    try:
        await query.edit_message_text(text=text, parse_mode="HTML", reply_markup=kb)
    except Exception as exc:
        if "message is not modified" in str(exc).lower():
            return
        # Fallback: send a fresh panel message if original message can't be edited
        try:
            await query.message.reply_text(text=text, parse_mode="HTML", reply_markup=kb)
        except Exception:
            raise


async def sangmata_panel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or update.effective_chat.type != "private":
        return
    if not _is_owner_private(update):
        await update.effective_message.reply_text("⛔ Owner only.")
        return
    context.user_data.pop("smpro_pending", None)
    await update.effective_message.reply_text(
        render_dashboard_html(),
        parse_mode="HTML",
        reply_markup=_dashboard_kb(),
    )


async def sangmata_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data or not query.data.startswith("smpro:"):
        return
    if not update.effective_user or update.effective_user.id != _owner_id():
        await query.answer("⛔ Owner only.", show_alert=True)
        raise ApplicationHandlerStop

    try:
        parts = query.data.split(":")
        action = parts[1] if len(parts) > 1 else "home"

        if action == "close":
            context.user_data.pop("smpro_pending", None)
            try:
                await query.message.delete()
            except Exception:
                await query.answer("Closed")
            raise ApplicationHandlerStop

        if action == "cancel":
            context.user_data.pop("smpro_pending", None)
            await query.answer("Cancelled")
            await _safe_edit(query, render_dashboard_html(), _dashboard_kb())
            raise ApplicationHandlerStop

        if action == "home":
            context.user_data.pop("smpro_pending", None)
            await query.answer("🔄 Updated")
            await _safe_edit(query, render_dashboard_html(), _dashboard_kb())
            raise ApplicationHandlerStop

        if action == "toggle_main":
            new_state = not _get_tracking_enabled()
            _set_tracking_enabled(new_state)
            await query.answer(f"Sangmata {'ON ✅' if new_state else 'OFF 🔴'}")
            await _safe_edit(query, render_dashboard_html(), _dashboard_kb())
            raise ApplicationHandlerStop

        if action in ("toggle_bgpoll", "toggle_bgpoll_timers"):
            cfg = load_config()
            cfg["background_poll_enabled"] = not bool(cfg.get("background_poll_enabled", False))
            save_config(cfg)
            sync_background_poll_job(context.application)
            await query.answer(
                "🔄 Background Scan ON" if cfg["background_poll_enabled"] else "⚡ Event-Only Mode ON (Bg Scan OFF)"
            )
            if action == "toggle_bgpoll_timers":
                txt, kb = _render_timers_view()
                await _safe_edit(query, txt, kb)
            else:
                await _safe_edit(query, render_dashboard_html(), _dashboard_kb())
            raise ApplicationHandlerStop

        if action in ("toggle_autodel", "toggle_autodel_timers"):
            cfg = load_config()
            cfg["auto_delete_enabled"] = not bool(cfg.get("auto_delete_enabled", True))
            save_config(cfg)
            await query.answer(f"Auto-Delete {'ON ✅' if cfg['auto_delete_enabled'] else 'OFF 🔴'}")
            if action == "toggle_autodel_timers":
                txt, kb = _render_timers_view()
                await _safe_edit(query, txt, kb)
            else:
                await _safe_edit(query, render_dashboard_html(), _dashboard_kb())
            raise ApplicationHandlerStop

        if action == "groups":
            context.user_data.pop("smpro_pending", None)
            await query.answer()
            txt, kb = _render_groups_view()
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "timers":
            context.user_data.pop("smpro_pending", None)
            await query.answer()
            txt, kb = _render_timers_view()
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "set_time" and len(parts) >= 4:
            field = parts[2]
            sec = int(parts[3])
            if field in ("deleted_delete_sec", "change_delete_sec", "poll_interval_sec"):
                cfg = load_config()
                cfg[field] = max(30, sec) if field == "poll_interval_sec" else max(1, sec)
                save_config(cfg)
                if field == "poll_interval_sec":
                    sync_background_poll_job(context.application)
                await query.answer(f"Updated to {fmt_duration(cfg[field])} ✅")
            txt, kb = _render_timers_view()
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "custom_time" and len(parts) >= 3:
            field = parts[2]
            labels = {
                "deleted_delete_sec": "🗑 Account Deleted Auto-Delete Time (e.g. 10s, 15s, 30s)",
                "change_delete_sec": "✏️ Name/Username Change Auto-Delete Time (e.g. 2m, 5m, 300s)",
                "poll_interval_sec": "🔄 Poll Check Interval (min 30s, e.g. 1m, 3m, 5m)",
            }
            context.user_data["smpro_pending"] = {
                "mode": "custom_time",
                "field": field,
                "msg_id": query.message.message_id,
                "expires": time.time() + _PENDING_TTL_SECONDS,
            }
            await query.answer()
            await _safe_edit(
                query,
                f"⏱ <b>SET CUSTOM TIME</b>\n\n{labels.get(field, field)}\n\n"
                "DM me time likh kar bhejo (examples: <code>10s</code>, <code>5m</code>, <code>120</code>):",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="smpro:timers")]]),
            )
            raise ApplicationHandlerStop

        if action == "history_prompt":
            context.user_data["smpro_pending"] = {
                "mode": "history",
                "msg_id": query.message.message_id,
                "expires": time.time() + _PENDING_TTL_SECONDS,
            }
            await query.answer()
            await _safe_edit(
                query,
                "🔍 <b>QUICK HISTORY LOOKUP</b>\n\n"
                "Kisi bhi user ka <b>User ID</b> bhejo (e.g. <code>8637678411</code>) — uski latest Name &amp; Username history turant dikh jayegi:",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="smpro:home")]]),
            )
            raise ApplicationHandlerStop

        if action == "grp" and len(parts) >= 3:
            sub = parts[2]

            if sub == "add":
                await query.answer()
                dbs = _db_stats()
                existing_ids = {cid for cid, _ in get_all_configured_groups()}
                quick_rows: list[list[InlineKeyboardButton]] = []
                for g in dbs["known_groups"]:
                    if g["chat_id"] not in existing_ids:
                        _gid = g["chat_id"]
                        short = (re.sub(r"[^0-9A-Za-z_ .-]+", "", str(g["title"] or "")).strip() or f"Group {_gid}")[:22]
                        quick_rows.append([
                            InlineKeyboardButton(
                                f"➕ {short} ({g['members']})",
                                callback_data=f"smpro:grp:quickadd:{g['chat_id']}",
                            )
                        ])
                quick_rows.append([InlineKeyboardButton("❌ Cancel", callback_data="smpro:groups")])

                context.user_data["smpro_pending"] = {
                    "mode": "add_group",
                    "msg_id": query.message.message_id,
                    "expires": time.time() + _PENDING_TTL_SECONDS,
                }
                await _safe_edit(
                    query,
                    "➕ <b>ADD GROUP TO SANGMATA</b>\n\n"
                    "Neeche se known group tap karo, <b>YA</b> direct <b>Group Chat ID</b> "
                    "(e.g. <code>-1004424008724</code>) ya koi <code>https://t.me/c/...</code> topic link DM me bhejo:",
                    InlineKeyboardMarkup(quick_rows),
                )
                raise ApplicationHandlerStop

            if sub == "quickadd" and len(parts) >= 4:
                cid = int(parts[3])
                title = f"Group {cid}"
                try:
                    chat_obj = await context.bot.get_chat(cid)
                    title = getattr(chat_obj, "title", None) or title
                except Exception:
                    pass
                upsert_group(cid, title=title)
                context.user_data.pop("smpro_pending", None)
                await query.answer(f"Added {title} ✅")
                txt, kb = _render_single_group_view(cid)
                await _safe_edit(query, txt, kb)
                raise ApplicationHandlerStop

            if sub == "open" and len(parts) >= 4:
                cid = int(parts[3])
                await query.answer()
                txt, kb = _render_single_group_view(cid)
                await _safe_edit(query, txt, kb)
                raise ApplicationHandlerStop

            if sub == "toggle" and len(parts) >= 4:
                cid = int(parts[3])
                new_st = toggle_group_enabled(cid)
                await query.answer(f"Group {'Enabled ✅' if new_st else 'Paused ⏸'}")
                txt, kb = _render_single_group_view(cid)
                await _safe_edit(query, txt, kb)
                raise ApplicationHandlerStop

            if sub == "topic" and len(parts) >= 4:
                cid = int(parts[3])
                context.user_data["smpro_pending"] = {
                    "mode": "set_topic",
                    "chat_id": cid,
                    "msg_id": query.message.message_id,
                    "expires": time.time() + _PENDING_TTL_SECONDS,
                }
                await query.answer()
                await _safe_edit(
                    query,
                    f"📌 <b>SET / CHANGE FORUM TOPIC</b>\n"
                    f"Group: <code>{cid}</code>\n\n"
                    "Us Forum Topic ka <b>Topic ID</b> (e.g. <code>179219</code>) ya us topic ke kisi message ka <b>link</b> "
                    "(<code>https://t.me/c/.../179219</code>) DM me bhejo.\n"
                    "<i>Topic hatane ke liye neeche Remove Topic tap karo ya <code>0</code> bhejo.</i>",
                    InlineKeyboardMarkup([
                        [InlineKeyboardButton("🧹 Remove Topic (Use Main Chat)", callback_data=f"smpro:grp:topic_clear:{cid}")],
                        [InlineKeyboardButton("❌ Cancel", callback_data=f"smpro:grp:open:{cid}")],
                    ]),
                )
                raise ApplicationHandlerStop

            if sub == "topic_clear" and len(parts) >= 4:
                cid = int(parts[3])
                set_group_topic(cid, None)
                context.user_data.pop("smpro_pending", None)
                await query.answer("Topic removed — ab Main chat me jayega ✅")
                txt, kb = _render_single_group_view(cid)
                await _safe_edit(query, txt, kb)
                raise ApplicationHandlerStop

            if sub == "del_ask" and len(parts) >= 4:
                cid = int(parts[3])
                await query.answer()
                await _safe_edit(
                    query,
                    f"⚠️ <b>REMOVE GROUP?</b>\n\nPakka group <code>{cid}</code> ko Sangmata list se hatana hai?",
                    InlineKeyboardMarkup([
                        [
                            InlineKeyboardButton("✅ Yes, Remove", callback_data=f"smpro:grp:del_do:{cid}"),
                            InlineKeyboardButton("❌ Cancel", callback_data="smpro:groups"),
                        ]
                    ]),
                )
                raise ApplicationHandlerStop

            if sub == "del_do" and len(parts) >= 4:
                cid = int(parts[3])
                remove_group(cid)
                await query.answer("Group removed ✅")
                txt, kb = _render_groups_view()
                await _safe_edit(query, txt, kb)
                raise ApplicationHandlerStop

            if sub == "test" and len(parts) >= 4:
                cid = int(parts[3])
                ok = await deliver_sangmata_alert(
                    context,
                    cid,
                    _owner_id(),
                    "name",
                    "Test User",
                    "-",
                    entity_deleted=True,
                )
                if ok:
                    del_s = load_config().get("deleted_delete_sec", 10)
                    await query.answer(f"🧪 Test alert sent! Auto-deletes in {del_s}s.", show_alert=True)
                else:
                    await query.answer("❌ Send failed — check bot admin/topic permissions.", show_alert=True)
                raise ApplicationHandlerStop

    except ApplicationHandlerStop:
        raise
    except Exception as exc:
        logger.exception("Sangmata Pro callback error for data=%r", query.data)
        print(f"SANGMATA PRO CALLBACK ERROR ({query.data}): {exc!r}", flush=True)
        try:
            await query.answer(f"⚠️ Error: {type(exc).__name__}: {str(exc)[:120]}", show_alert=True)
        except Exception:
            pass
        raise ApplicationHandlerStop


async def sangmata_pending_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_owner_private(update):
        return
    pending = context.user_data.get("smpro_pending")
    if not isinstance(pending, dict):
        return
    if time.time() > float(pending.get("expires", 0) or 0):
        context.user_data.pop("smpro_pending", None)
        return

    raw = str((update.effective_message.text or "")).strip()
    if not raw or raw.startswith("/"):
        return

    context.user_data.pop("smpro_pending", None)
    mode = pending.get("mode")
    panel_msg_id = pending.get("msg_id")

    banner = ""
    render_txt = ""
    render_kb = _dashboard_kb()

    if mode == "add_group":
        cid, tid = parse_chat_or_topic_input(raw)
        if cid is None:
            banner = "⚠️ Valid Group ID (e.g. <code>-1004424008724</code>) ya <code>t.me/c/...</code> link please enter."
            render_txt, render_kb = _render_groups_view()
        else:
            title = f"Group {cid}"
            try:
                chat_obj = await context.bot.get_chat(cid)
                title = getattr(chat_obj, "title", None) or title
            except Exception:
                pass
            upsert_group(cid, title=title, topic_id=tid)
            banner = f"✅ Group <b>{html.escape(title)}</b> (<code>{cid}</code>) added!" + (f" (Topic <code>#{tid}</code>)" if tid else "")
            render_txt, render_kb = _render_single_group_view(cid)

    elif mode == "set_topic":
        cid = int(pending["chat_id"])
        low = raw.lower()
        if low in ("0", "none", "clear", "remove", "off", "-"):
            set_group_topic(cid, None)
            banner = "✅ Forum Topic removed (alerts will go to Main chat)."
        else:
            _, tid = parse_chat_or_topic_input(raw)
            if tid is None or tid <= 0:
                banner = "⚠️ Valid Topic ID (e.g. <code>179219</code>) ya topic link please enter."
            else:
                set_group_topic(cid, tid)
                banner = f"✅ Forum Topic set to <code>#{tid}</code>!"
        render_txt, render_kb = _render_single_group_view(cid)

    elif mode == "custom_time":
        field = str(pending.get("field") or "")
        sec = parse_user_duration(raw)
        if sec is None or sec < 1 or sec > 86400:
            banner = "⚠️ Valid time bhejo (1s – 24h, e.g. <code>10s</code>, <code>5m</code>, <code>120</code>)."
        else:
            cfg = load_config()
            if field == "poll_interval_sec":
                sec = max(30, sec)
            cfg[field] = sec
            save_config(cfg)
            if field == "poll_interval_sec":
                sync_background_poll_job(context.application)
            banner = f"✅ Timer updated to <b>{fmt_duration(sec)}</b>!"
        render_txt, render_kb = _render_timers_view()

    elif mode == "history":
        if not raw.isdigit():
            banner = "⚠️ Valid numeric User ID please enter."
            render_txt = render_dashboard_html()
        else:
            uid = int(raw)
            conn_fn = _HOOKS.get("connect_db")
            rows = []
            if callable(conn_fn):
                try:
                    with conn_fn() as db:
                        rows = db.execute(
                            """
                            SELECT change_type, old_value, new_value, created_at
                            FROM sangmata_history
                            WHERE user_id=?
                            ORDER BY id DESC LIMIT 20
                            """,
                            (uid,),
                        ).fetchall()
                except Exception:
                    rows = []
            if not rows:
                render_txt = f"👁️ No recorded changes for user <code>{uid}</code>."
            else:
                lines = [f"👁️ <b>SANGMATA HISTORY — <code>{uid}</code></b>", "━━━━━━━━━━━━━━━━━━━━━━━━"]
                for r in rows:
                    ts = datetime.fromtimestamp(float(r["created_at"]), IST).strftime("%d-%m-%Y %I:%M %p IST")
                    kind = str(r["change_type"])
                    ov = str(r["old_value"])
                    nv = str(r["new_value"])
                    tag = " 🗑 <b>[Account Deleted]</b>" if is_deleted_account_change(kind, ov, nv) else ""
                    lines.append(
                        f"• <b>{html.escape(kind.title())}</b> ({ts}){tag}\n"
                        f"  <code>{html.escape(ov)}</code> → <code>{html.escape(nv)}</code>"
                    )
                render_txt = "\n".join(lines)[:4000]
            render_kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Dashboard", callback_data="smpro:home")]])
    else:
        render_txt = render_dashboard_html()

    full_text = (f"{banner}\n\n{render_txt}" if banner else render_txt)[:4050]
    if panel_msg_id:
        try:
            await context.bot.edit_message_text(
                chat_id=update.effective_chat.id,
                message_id=panel_msg_id,
                text=full_text,
                parse_mode="HTML",
                reply_markup=render_kb,
            )
            try:
                await update.effective_message.delete()
            except Exception:
                pass
            raise ApplicationHandlerStop
        except ApplicationHandlerStop:
            raise
        except Exception:
            pass

    await update.effective_message.reply_text(full_text, parse_mode="HTML", reply_markup=render_kb)
    raise ApplicationHandlerStop

