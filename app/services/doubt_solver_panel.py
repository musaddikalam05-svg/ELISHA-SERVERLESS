# -*- coding: utf-8 -*-
"""app/services/doubt_solver_panel.py — ELISHA Doubt Solver Multi-Group & Multi-Forum Button Studio (v76).

Features:
- Unlimited Supergroups, Normal Groups & Multiple Forum Topics per group (`targets` map in doubt_solver_config.json)
- 100% backward-compatible auto-migration from legacy single `{chat_id, topic_id, enabled}` config
- Common Groups Sync (groups where BOTH Owner and Elisha are members) + 1-tap toggle to All Elisha Groups
- Automatic Forum Topic Discovery:
  1) Passive zero-overhead topic name recorder (`app/data/doubt_known_topics.json`)
  2) On-demand live Telethon `GetForumTopicsRequest` fetcher (graceful fallback if no Telethon session)
  3) Add by `t.me/c/<id>/<topic>` link, forwarded message, or raw numeric ID
  4) Owner-only in-group 1-tap `/dsadd` & `/dsremove` commands
- Auto-queues Cloud Vault sync (`sync_state.request_instant_sync`) on every config update!
"""
from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import re
import time
from math import ceil
from pathlib import Path
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ApplicationHandlerStop, ContextTypes

logger = logging.getLogger("elisha.doubt_solver_panel")
HTML = ParseMode.HTML

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "app" / "data"
CONFIG_PATH = DATA_DIR / "doubt_solver_config.json"
KNOWN_TOPICS_PATH = DATA_DIR / "doubt_known_topics.json"

_GROUPS_PAGE_SIZE = 8
_TOPICS_PAGE_SIZE = 8
_GROUPS_CACHE: dict[str, Any] = {"ts": 0.0, "items": []}
_GROUPS_CACHE_TTL = 180.0
_GROUPS_SYNC_LOCK = asyncio.Lock()
_TOPICS_MEM_CACHE: dict[str, dict[str, str]] | None = None
_PANEL_INPUT_KEY = "doubt_solver_panel_input_v76"


def _request_vault_sync(reason: str = "doubt_solver_config") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def _get_owner_ids(context: ContextTypes.DEFAULT_TYPE | None = None) -> set[int]:
    out = {int(os.getenv("OWNER_ID", "8949872235"))}
    try:
        from app.config.owners import get_owner_ids
        out.update(int(x) for x in get_owner_ids())
    except Exception:
        pass
    if context and getattr(context, "application", None):
        vals = context.application.bot_data.get("owner_ids", [])
        if isinstance(vals, (list, tuple, set)):
            for v in vals:
                try:
                    out.add(int(v))
                except (TypeError, ValueError):
                    pass
    return out


def _is_owner_user(user_id: int | None, context: ContextTypes.DEFAULT_TYPE | None = None) -> bool:
    return bool(user_id and int(user_id) in _get_owner_ids(context))


# ==============================================================================
# MULTI-GROUP & MULTI-FORUM CONFIG STORE (BACKWARD-COMPATIBLE AUTO-MIGRATION)
# ==============================================================================
def load_doubt_config() -> dict[str, Any]:
    """Load and auto-normalize config into multi-group `targets` schema while preserving legacy keys."""
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raw = {}
    except (OSError, ValueError, TypeError):
        raw = {}

    cfg: dict[str, Any] = {
        "enabled": bool(raw.get("enabled", True if raw.get("targets") or raw.get("chat_id") else False)),
        "sync_mode": str(raw.get("sync_mode") or "common"),  # "common" (Owner+Elisha) or "all" (All Elisha)
        "targets": {},
    }

    raw_targets = raw.get("targets")
    if isinstance(raw_targets, dict):
        for gid_k, gobj in raw_targets.items():
            if not isinstance(gobj, dict):
                continue
            try:
                gid_str = str(int(gid_k))
            except (TypeError, ValueError):
                continue
            topics_clean: dict[str, dict[str, Any]] = {}
            if isinstance(gobj.get("topics"), dict):
                for tid_k, tobj in gobj["topics"].items():
                    try:
                        tid_str = str(int(tid_k))
                    except (TypeError, ValueError):
                        continue
                    if isinstance(tobj, dict):
                        topics_clean[tid_str] = {
                            "name": str(tobj.get("name") or ("General" if tid_str == "1" else f"Topic #{tid_str}"))[:64],
                            "enabled": bool(tobj.get("enabled", True)),
                        }
                    else:
                        topics_clean[tid_str] = {
                            "name": str(tobj or f"Topic #{tid_str}")[:64],
                            "enabled": True,
                        }
            cfg["targets"][gid_str] = {
                "title": str(gobj.get("title") or gid_str)[:80],
                "enabled": bool(gobj.get("enabled", True)),
                "is_forum": bool(gobj.get("is_forum", bool(topics_clean))),
                "all_topics": bool(gobj.get("all_topics", False)),
                "topics": topics_clean,
            }

    # Auto-migrate legacy single `{chat_id, topic_id}` seamlessly if not yet in `targets`
    if raw.get("chat_id") is not None and not cfg["targets"]:
        try:
            lgid = str(int(raw["chat_id"]))
            ltid = str(int(raw.get("topic_id") or 1))
            cfg["targets"][lgid] = {
                "title": str(raw.get("title") or f"Group {lgid}"),
                "enabled": True,
                "is_forum": (ltid != "1"),
                "all_topics": False,
                "topics": {
                    ltid: {
                        "name": "General" if ltid == "1" else f"Topic #{ltid}",
                        "enabled": True,
                    }
                },
            }
        except (TypeError, ValueError):
            pass

    # Mirror first active target into legacy keys for backward compatibility
    first_cid, first_tid = _first_active_legacy_pair(cfg)
    if first_cid is not None:
        cfg["chat_id"] = first_cid
        cfg["topic_id"] = first_tid
    elif raw.get("chat_id") is not None:
        cfg["chat_id"] = raw.get("chat_id")
        cfg["topic_id"] = raw.get("topic_id", 1)

    return cfg


def _first_active_legacy_pair(cfg: dict[str, Any]) -> tuple[int | None, int]:
    for gid_str, gobj in (cfg.get("targets") or {}).items():
        if not gobj.get("enabled"):
            continue
        try:
            gid = int(gid_str)
        except (TypeError, ValueError):
            continue
        if gobj.get("all_topics") or not gobj.get("is_forum"):
            return gid, 1
        for tid_str, tobj in (gobj.get("topics") or {}).items():
            if tobj.get("enabled"):
                try:
                    return gid, int(tid_str)
                except (TypeError, ValueError):
                    pass
    return None, 1


def save_doubt_config(cfg: dict[str, Any]) -> None:
    first_cid, first_tid = _first_active_legacy_pair(cfg)
    out = dict(cfg)
    if first_cid is not None:
        out["chat_id"] = first_cid
        out["topic_id"] = first_tid
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(CONFIG_PATH)
    _request_vault_sync("doubt_solver_config")


def is_doubt_solver_active_for(chat_id: int | None, thread_id: int | None) -> bool:
    """Multi-group & multi-forum check: True if Doubt Solver is enabled for `(chat_id, thread_id)`."""
    if chat_id is None:
        return False
    cfg = load_doubt_config()
    if not cfg.get("enabled"):
        return False
    gobj = (cfg.get("targets") or {}).get(str(int(chat_id)))
    if not isinstance(gobj, dict) or not gobj.get("enabled"):
        return False
    if gobj.get("all_topics"):
        return True
    if not gobj.get("is_forum"):
        return True
    actual_tid = "1" if thread_id is None else str(int(thread_id))
    tobj = (gobj.get("topics") or {}).get(actual_tid)
    return bool(isinstance(tobj, dict) and tobj.get("enabled"))


def add_or_enable_target(
    chat_id: int,
    *,
    title: str = "",
    topic_id: int | None = None,
    topic_name: str = "",
    is_forum: bool | None = None,
    all_topics: bool | None = None,
) -> dict[str, Any]:
    """Programmatically add or enable a group + optional forum topic in `targets`."""
    cfg = load_doubt_config()
    cfg["enabled"] = True
    gid_s = str(int(chat_id))
    gobj = cfg["targets"].get(gid_s)
    if not isinstance(gobj, dict):
        gobj = {
            "title": str(title or f"Group {gid_s}")[:80],
            "enabled": True,
            "is_forum": bool(is_forum if is_forum is not None else (topic_id is not None and int(topic_id) > 1)),
            "all_topics": bool(all_topics) if all_topics is not None else False,
            "topics": {},
        }
    else:
        gobj["enabled"] = True
        if title:
            gobj["title"] = str(title)[:80]
        if is_forum is not None:
            gobj["is_forum"] = bool(is_forum)
        if all_topics is not None:
            gobj["all_topics"] = bool(all_topics)

    if topic_id is not None:
        tid_s = str(int(topic_id))
        if int(topic_id) > 1:
            gobj["is_forum"] = True
        existing_t = gobj["topics"].get(tid_s, {})
        t_name = str(topic_name or existing_t.get("name") or ("General" if tid_s == "1" else f"Topic #{tid_s}"))[:64]
        gobj["topics"][tid_s] = {"name": t_name, "enabled": True}
        record_known_topic(int(chat_id), int(topic_id), t_name)

    cfg["targets"][gid_s] = gobj
    save_doubt_config(cfg)
    return cfg


def count_active_summary(cfg: dict[str, Any]) -> tuple[int, int]:
    """Return `(active_groups_count, active_topics_or_whole_count)`."""
    active_g = 0
    active_t = 0
    for gobj in (cfg.get("targets") or {}).values():
        if not isinstance(gobj, dict) or not gobj.get("enabled"):
            continue
        if gobj.get("all_topics") or not gobj.get("is_forum"):
            active_g += 1
            active_t += 1
        else:
            on_t = sum(1 for tobj in (gobj.get("topics") or {}).values() if isinstance(tobj, dict) and tobj.get("enabled"))
            if on_t > 0:
                active_g += 1
                active_t += on_t
    return active_g, active_t


# ==============================================================================
# KNOWN FORUM TOPICS AUTO-DISCOVERY CACHE (PASSIVE + TELETHON LIVE FETCH)
# ==============================================================================
def _load_known_topics() -> dict[str, dict[str, str]]:
    global _TOPICS_MEM_CACHE
    if _TOPICS_MEM_CACHE is not None:
        return _TOPICS_MEM_CACHE
    try:
        raw = json.loads(KNOWN_TOPICS_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            _TOPICS_MEM_CACHE = raw
            return _TOPICS_MEM_CACHE
    except Exception:
        pass
    _TOPICS_MEM_CACHE = {}
    return _TOPICS_MEM_CACHE


def _save_known_topics() -> None:
    if _TOPICS_MEM_CACHE is None:
        return
    try:
        KNOWN_TOPICS_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = KNOWN_TOPICS_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(_TOPICS_MEM_CACHE, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(KNOWN_TOPICS_PATH)
    except Exception:
        pass


def record_known_topic(chat_id: int, topic_id: int, name: str = "") -> None:
    if not chat_id or not topic_id or int(topic_id) < 1:
        return
    cache = _load_known_topics()
    gid_s = str(int(chat_id))
    tid_s = str(int(topic_id))
    gmap = cache.setdefault(gid_s, {})
    clean_name = str(name or "").strip()[:64]
    prev = gmap.get(tid_s, "")
    if clean_name and clean_name != prev:
        gmap[tid_s] = clean_name
        _save_known_topics()
    elif tid_s not in gmap:
        gmap[tid_s] = "General" if tid_s == "1" else f"Topic #{tid_s}"
        _save_known_topics()


def get_known_topics_for_group(chat_id: int) -> dict[str, str]:
    cache = _load_known_topics()
    out: dict[str, str] = {"1": "General"}
    out.update(cache.get(str(int(chat_id)), {}))
    # Also include any topics already configured in doubt_solver_config.json
    cfg = load_doubt_config()
    gobj = (cfg.get("targets") or {}).get(str(int(chat_id)))
    if isinstance(gobj, dict):
        for tid_s, tobj in (gobj.get("topics") or {}).items():
            if isinstance(tobj, dict) and tobj.get("name"):
                out[str(tid_s)] = str(tobj["name"])
    return out


async def passive_topic_observer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Zero-overhead passive observer that learns forum topic IDs & real names automatically."""
    msg = getattr(update, "effective_message", None)
    chat = getattr(update, "effective_chat", None)
    if not msg or not chat or chat.type not in ("group", "supergroup"):
        return
    tid = getattr(msg, "message_thread_id", None)
    if not tid:
        return

    tname = ""
    ftc = getattr(msg, "forum_topic_created", None)
    fte = getattr(msg, "forum_topic_edited", None)
    if ftc and getattr(ftc, "name", None):
        tname = str(ftc.name)
    elif fte and getattr(fte, "name", None):
        tname = str(fte.name)
    else:
        rep = getattr(msg, "reply_to_message", None)
        r_ftc = getattr(rep, "forum_topic_created", None) if rep else None
        if r_ftc and getattr(r_ftc, "name", None):
            tname = str(r_ftc.name)

    if tname or str(int(tid)) not in _load_known_topics().get(str(int(chat.id)), {}):
        record_known_topic(int(chat.id), int(tid), tname)


async def fetch_forum_topics_via_telethon(chat_id: int) -> tuple[int, str]:
    """Try fetching ALL live forum topics & names via Telethon `GetForumTopicsRequest` (6s safe timeout)."""
    try:
        from telethon.tl.functions.channels import GetForumTopicsRequest
    except Exception:
        return 0, "Telethon GetForumTopicsRequest unavailable"

    client = None
    # 1. Reuse live ChatAutomation userbot client if running
    try:
        from app.services.chatautomation_userbot import USERBOT_BRIDGE
        cli = getattr(USERBOT_BRIDGE, "client", None)
        if cli is not None and cli.is_connected() and await cli.is_user_authorized():
            client = cli
    except Exception:
        pass

    # 2. Reuse telethon_resolver if authorized
    if client is None:
        try:
            from app.services import telethon_resolver as tr
            cli = tr._get_client()
            if cli is not None:
                if not cli.is_connected():
                    await asyncio.wait_for(cli.connect(), timeout=4.0)
                if await asyncio.wait_for(cli.is_user_authorized(), timeout=4.0):
                    client = cli
        except Exception:
            pass

    if client is None:
        return 0, "No active Telethon session (add topics via /dsadd or Link/ID)"

    try:
        peer = await asyncio.wait_for(client.get_input_entity(int(chat_id)), timeout=5.0)
        res = await asyncio.wait_for(
            client(
                GetForumTopicsRequest(
                    channel=peer,
                    offset_date=None,
                    offset_id=0,
                    offset_topic=0,
                    limit=60,
                )
            ),
            timeout=6.0,
        )
        found = 0
        for t in (getattr(res, "topics", None) or []):
            tid = getattr(t, "id", None)
            title = getattr(t, "title", None)
            if tid and title:
                record_known_topic(int(chat_id), int(tid), str(title))
                found += 1
        return found, f"Fetched {found} forum topic(s)!"
    except Exception as exc:
        logger.debug("Telethon forum topic fetch note for %s: %s", chat_id, exc)
        return 0, f"Auto-fetch skipped ({type(exc).__name__})"


# ==============================================================================
# COMMON GROUPS + ALL ELISHA GROUPS LIVE SYNC ENGINE
# ==============================================================================
async def _collect_candidate_group_ids() -> dict[int, str]:
    """Gather all groups known to Elisha from DB, Group AI settings & existing Doubt Solver targets."""
    cands: dict[int, str] = {}

    # 1. Main SQLite `groups` table (same source as /groupai)
    try:
        from sqlalchemy import select
        from app.db.session import SessionLocal
        from app.models.group import Group

        async with SessionLocal() as session:
            res = await session.execute(
                select(Group).where(Group.chat_type.in_(("group", "supergroup")))
            )
            for grp in res.scalars().all():
                cands[int(grp.id)] = str(grp.title or grp.id)
    except Exception as exc:
        logger.debug("Doubt panel DB group scan note: %s", exc)

    # 2. Existing configured doubt_solver targets
    cfg = load_doubt_config()
    for gid_s, gobj in (cfg.get("targets") or {}).items():
        try:
            gid = int(gid_s)
            cands.setdefault(gid, str(gobj.get("title") or gid_s))
        except (TypeError, ValueError):
            pass

    # 3. Group AI settings JSON (extra safety net)
    try:
        gai_p = DATA_DIR / "group_ai_settings.json"
        if gai_p.is_file():
            gdata = json.loads(gai_p.read_text(encoding="utf-8"))
            if isinstance(gdata, dict):
                for k in gdata.keys():
                    if re.fullmatch(r"-\d{5,18}", str(k)):
                        cands.setdefault(int(k), str(k))
    except Exception:
        pass

    return cands


async def sync_doubt_groups(bot, owner_id: int, *, force: bool = False) -> list[dict[str, Any]]:
    """Live-verify which groups Elisha is in AND which ones are COMMON groups (Owner + Elisha both present!)."""
    now = time.monotonic()
    if not force and _GROUPS_CACHE["items"] and (now - float(_GROUPS_CACHE["ts"])) < _GROUPS_CACHE_TTL:
        return list(_GROUPS_CACHE["items"])

    async with _GROUPS_SYNC_LOCK:
        now = time.monotonic()
        if not force and _GROUPS_CACHE["items"] and (now - float(_GROUPS_CACHE["ts"])) < _GROUPS_CACHE_TTL:
            return list(_GROUPS_CACHE["items"])

        cands = await _collect_candidate_group_ids()
        if not cands:
            _GROUPS_CACHE["items"] = []
            _GROUPS_CACHE["ts"] = time.monotonic()
            return []

        try:
            bot_id = (await bot.get_me()).id
        except Exception:
            return list(_GROUPS_CACHE["items"])

        sem = asyncio.Semaphore(6)

        async def _probe(gid: int, fallback_title: str) -> dict[str, Any] | None:
            async with sem:
                try:
                    bmem = await bot.get_chat_member(gid, bot_id)
                    bstatus = getattr(bmem, "status", "")
                    bot_present = bstatus in ("creator", "administrator", "member") or (
                        bstatus == "restricted" and getattr(bmem, "is_member", False)
                    )
                    if not bot_present:
                        return None
                except Exception:
                    return None

                title = fallback_title
                is_forum = False
                try:
                    cinfo = await bot.get_chat(gid)
                    if getattr(cinfo, "title", None):
                        title = str(cinfo.title)
                    is_forum = bool(getattr(cinfo, "is_forum", False))
                except Exception:
                    pass

                is_common = False
                try:
                    omem = await bot.get_chat_member(gid, int(owner_id))
                    ostatus = getattr(omem, "status", "")
                    is_common = ostatus in ("creator", "administrator", "member") or (
                        ostatus == "restricted" and getattr(omem, "is_member", False)
                    )
                except Exception:
                    is_common = False

                return {
                    "chat_id": int(gid),
                    "title": title[:64],
                    "is_forum": is_forum,
                    "is_common": is_common,
                }

        results = await asyncio.gather(*(_probe(gid, t) for gid, t in cands.items()))
        items = [r for r in results if r is not None]
        items.sort(key=lambda x: (not x["is_common"], x["title"].lower()))

        # Update stored titles/is_forum inside targets if already configured
        cfg = load_doubt_config()
        changed = False
        for it in items:
            gid_s = str(it["chat_id"])
            if gid_s in cfg["targets"]:
                if cfg["targets"][gid_s].get("title") != it["title"] or cfg["targets"][gid_s].get("is_forum") != it["is_forum"]:
                    cfg["targets"][gid_s]["title"] = it["title"]
                    cfg["targets"][gid_s]["is_forum"] = it["is_forum"]
                    changed = True
        if changed:
            save_doubt_config(cfg)

        _GROUPS_CACHE["items"] = items
        _GROUPS_CACHE["ts"] = time.monotonic()
        return list(items)


# ==============================================================================
# LINK / ID PARSER (SUPPORTS t.me/c/<id>/<topic>, -100... & RAW TOPIC IDs!)
# ==============================================================================
def parse_group_or_topic_input(raw: str, *, default_chat_id: int | None = None) -> tuple[int | None, int | None]:
    """Parse flexible owner inputs:
    - `https://t.me/c/1234567890/42` or `t.me/c/1234567890/42/999` -> `(-1001234567890, 42)`
    - `-1001234567890 42` -> `(-1001234567890, 42)`
    - `-1001234567890` -> `(-1001234567890, None)`
    - `42` (when inside a group screen) -> `(default_chat_id, 42)`
    """
    s = str(raw or "").strip()
    if not s:
        return None, None

    # 1. t.me/c/<internal_id>/<topic_or_msg>[/<msg>]
    m_c = re.search(r"(?:t\.me|telegram\.me)/c/(\d+)(?:/(\d+))?(?:/(\d+))?", s, re.IGNORECASE)
    if m_c:
        gid = int(f"-100{m_c.group(1)}")
        tid = int(m_c.group(2)) if m_c.group(2) else None
        return gid, tid

    # 2. `-1001234567890 42` or `-1001234567890:42`
    m_pair = re.fullmatch(r"(-100\d{5,16})[\s:,/]+(\d{1,10})", s)
    if m_pair:
        return int(m_pair.group(1)), int(m_pair.group(2))

    # 3. Single negative group ID `-1001234567890`
    m_gid = re.fullmatch(r"(-\d{5,18})", s)
    if m_gid:
        return int(m_gid.group(1)), None

    # 4. Single positive topic ID `42` (requires default_chat_id)
    m_tid = re.fullmatch(r"#?(\d{1,10})", s)
    if m_tid and default_chat_id is not None:
        val = int(m_tid.group(1))
        if val >= 1:
            return int(default_chat_id), val

    return None, None


# ==============================================================================
# INTERACTIVE INLINE BUTTON SCREENS
# ==============================================================================
def _build_home_view(cfg: dict[str, Any], synced_groups: list[dict[str, Any]]) -> tuple[str, InlineKeyboardMarkup]:
    enabled = bool(cfg.get("enabled"))
    sync_mode = str(cfg.get("sync_mode") or "common")
    active_g, active_t = count_active_summary(cfg)
    common_cnt = sum(1 for g in synced_groups if g.get("is_common"))
    all_cnt = len(synced_groups)

    active_lines: list[str] = []
    for gid_s, gobj in (cfg.get("targets") or {}).items():
        if not isinstance(gobj, dict) or not gobj.get("enabled"):
            continue
        title = html.escape(str(gobj.get("title") or gid_s)[:34])
        if gobj.get("all_topics") or not gobj.get("is_forum"):
            tag = "🌐 All Topics" if gobj.get("is_forum") else "👥 Whole Group"
            active_lines.append(f"• <b>{title}</b> — <code>{tag}</code>")
        else:
            on_topics = [
                f"{html.escape(str(t.get('name') or f'#{tid}')[:20])} (<code>#{tid}</code>)"
                for tid, t in (gobj.get("topics") or {}).items()
                if isinstance(t, dict) and t.get("enabled")
            ]
            if on_topics:
                joined = ", ".join(on_topics[:4])
                if len(on_topics) > 4:
                    joined += f" +{len(on_topics) - 4} more"
                active_lines.append(f"• <b>{title}</b> — {joined}")

    active_block = (
        "\n".join(active_lines[:8])
        + (f"\n<i>…and {len(active_lines) - 8} more group(s)</i>" if len(active_lines) > 8 else "")
        if active_lines
        else "<i>Abhi koi group/topic active nahi hai — neeche Manage Groups se 1-tap add karo!</i>"
    )

    mode_lbl = "🤝 Common Groups (Owner + Elisha)" if sync_mode == "common" else "🌐 All Elisha Groups"
    text = (
        "🧠 <b>ELISHA DOUBT SOLVER PRO · CONTROL CENTER</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Master Status:</b> {'🟢 ACTIVE' if enabled else '⏸ PAUSED'}\n"
        f"• <b>Active Targets:</b> <b>{active_g}</b> group(s) · <b>{active_t}</b> active slot(s)\n"
        f"• <b>Group Sync Filter:</b> <code>{mode_lbl}</code>\n"
        f"• <b>Synced Groups:</b> <code>{common_cnt}</code> Common  |  <code>{all_cnt}</code> Total Elisha\n\n"
        "<b>📍 Active Groups &amp; Forum Topics:</b>\n"
        f"<blockquote>{active_block}</blockquote>\n"
        "<i>💡 Tip: Kisi bhi group ya forum topic ke andar seedha</i> <code>/dsadd</code> <i>bhejne par woh 1-tap add ho jata hai!</i>"
    )

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⏸ Turn OFF" if enabled else "🟢 Turn ON", callback_data="dspanel:toggle_global"),
            InlineKeyboardButton("🔄 Sync Groups", callback_data="dspanel:sync"),
        ],
        [
            InlineKeyboardButton(
                f"📋 Manage Groups & Forums ({common_cnt if sync_mode == 'common' else all_cnt})",
                callback_data="dspanel:groups:0",
            ),
        ],
        [
            InlineKeyboardButton(
                "🤝 Mode: Common ✓" if sync_mode == "common" else "🤝 Switch to Common",
                callback_data="dspanel:mode:common",
            ),
            InlineKeyboardButton(
                "🌐 Mode: All Elisha ✓" if sync_mode == "all" else "🌐 Switch to All Elisha",
                callback_data="dspanel:mode:all",
            ),
        ],
        [
            InlineKeyboardButton("➕ Add Group / Topic by Link or ID", callback_data="dspanel:add_manual"),
        ],
    ])
    return text, kb


def _build_groups_view(
    cfg: dict[str, Any],
    synced_groups: list[dict[str, Any]],
    page: int = 0,
) -> tuple[str, InlineKeyboardMarkup]:
    sync_mode = str(cfg.get("sync_mode") or "common")
    targets = cfg.get("targets") or {}

    if sync_mode == "common":
        filtered = [g for g in synced_groups if g.get("is_common") or str(g["chat_id"]) in targets]
    else:
        filtered = list(synced_groups)

    # Also ensure any manually added target not in DB still appears!
    known_ids = {int(g["chat_id"]) for g in filtered}
    for gid_s, gobj in targets.items():
        try:
            gid = int(gid_s)
        except (TypeError, ValueError):
            continue
        if gid not in known_ids:
            filtered.append({
                "chat_id": gid,
                "title": str(gobj.get("title") or gid_s),
                "is_forum": bool(gobj.get("is_forum")),
                "is_common": True,
            })

    total_pages = max(1, ceil(len(filtered) / _GROUPS_PAGE_SIZE))
    page = max(0, min(page, total_pages - 1))
    visible = filtered[page * _GROUPS_PAGE_SIZE : (page + 1) * _GROUPS_PAGE_SIZE]

    mode_lbl = "🤝 Common Groups (Owner + Elisha)" if sync_mode == "common" else "🌐 All Elisha Groups"
    text = (
        "📋 <b>SELECT GROUP OR FORUM</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Filter:</b> <code>{mode_lbl}</code>\n"
        f"• <b>Showing:</b> <code>{len(filtered)}</code> group(s) · Page <b>{page + 1}/{total_pages}</b>\n\n"
        "<i>🟢 = Active · 🧵 = Forum (Multiple Topics) · 👥 = Normal Group</i>\n"
        "👇 Kisi bhi group par tap karke uske topics ya status manage karo:"
    )

    rows: list[list[InlineKeyboardButton]] = []
    for g in visible:
        gid = int(g["chat_id"])
        gobj = targets.get(str(gid))
        is_active = False
        suffix = ""
        if isinstance(gobj, dict) and gobj.get("enabled"):
            if gobj.get("all_topics") or not gobj.get("is_forum"):
                is_active = True
                suffix = " (All)"
            else:
                cnt = sum(1 for t in (gobj.get("topics") or {}).values() if isinstance(t, dict) and t.get("enabled"))
                if cnt > 0:
                    is_active = True
                    suffix = f" ({cnt}T)"
        dot = "🟢" if is_active else "⚪"
        kind = "🧵" if g.get("is_forum") else "👥"
        lbl = f"{dot} {kind} {str(g['title'])[:32]}{suffix}"
        rows.append([InlineKeyboardButton(lbl, callback_data=f"dspanel:g:{gid}:0")])

    if not visible:
        rows.append([InlineKeyboardButton("🔄 Tap to Sync Groups", callback_data="dspanel:sync")])

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀ Prev", callback_data=f"dspanel:groups:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ▶", callback_data=f"dspanel:groups:{page + 1}"))
    if nav:
        rows.append(nav)

    rows.append([
        InlineKeyboardButton("➕ Add by Link/ID", callback_data="dspanel:add_manual"),
        InlineKeyboardButton("🔄 Refresh", callback_data="dspanel:sync"),
    ])
    rows.append([InlineKeyboardButton("🏠 Back to Home", callback_data="dspanel:home")])
    return text, InlineKeyboardMarkup(rows)


def _build_group_detail_view(
    cfg: dict[str, Any],
    chat_id: int,
    *,
    synced_groups: list[dict[str, Any]],
    topic_page: int = 0,
    note: str = "",
) -> tuple[str, InlineKeyboardMarkup]:
    gid_s = str(int(chat_id))
    gobj = (cfg.get("targets") or {}).get(gid_s)
    meta = next((g for g in synced_groups if int(g["chat_id"]) == int(chat_id)), None)

    title = str((gobj or {}).get("title") or (meta or {}).get("title") or f"Group {gid_s}")
    is_forum = bool((meta or {}).get("is_forum") if meta is not None else (gobj or {}).get("is_forum", False))
    g_enabled = bool(gobj and gobj.get("enabled"))
    all_topics = bool(gobj and gobj.get("all_topics"))
    topics_cfg = (gobj or {}).get("topics") or {}

    known_topics = get_known_topics_for_group(chat_id)
    # Sort: enabled topics first, then General (#1), then by ID
    sorted_tids = sorted(
        known_topics.keys(),
        key=lambda tid: (
            not bool((topics_cfg.get(tid) or {}).get("enabled")),
            int(tid) != 1,
            int(tid) if tid.isdigit() else 999999,
        ),
    )

    on_count = sum(1 for t in topics_cfg.values() if isinstance(t, dict) and t.get("enabled"))
    status_str = (
        "🟢 ON (All Topics)" if (g_enabled and (all_topics or not is_forum))
        else (f"🟢 ON ({on_count} Topic(s))" if (g_enabled and on_count > 0) else "🔴 OFF")
    )
    note_line = f"\n<i>ℹ️ {html.escape(note)}</i>" if note else ""

    text = (
        f"{'🧵' if is_forum else '👥'} <b>{html.escape(title)}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Chat ID:</b> <code>{chat_id}</code>\n"
        f"• <b>Type:</b> <code>{'Forum Supergroup' if is_forum else 'Normal Group'}</code>\n"
        f"• <b>Doubt Solver:</b> <b>{status_str}</b>\n"
        f"{note_line}\n\n"
    )

    rows: list[list[InlineKeyboardButton]] = []

    if not is_forum:
        text += "<i>Normal group mein Doubt Solver poore group mein `Elisha explain` par chalega (Zero duplicate Group AI!).</i>"
        rows.append([
            InlineKeyboardButton(
                "🔴 Disable in This Group" if g_enabled else "🟢 Enable in This Group",
                callback_data=f"dspanel:gtog:{chat_id}",
            )
        ])
        rows.append([
            InlineKeyboardButton("🧵 Treat as Forum (Add Topic ID)", callback_data=f"dspanel:add_topic:{chat_id}"),
        ])
    else:
        total_tp = max(1, ceil(len(sorted_tids) / _TOPICS_PAGE_SIZE))
        topic_page = max(0, min(topic_page, total_tp - 1))
        vis_tids = sorted_tids[topic_page * _TOPICS_PAGE_SIZE : (topic_page + 1) * _TOPICS_PAGE_SIZE]

        text += (
            f"<b>🧵 Forum Topics ({on_count} active · Page {topic_page + 1}/{total_tp}):</b>\n"
            "<i>Multiple topics ko 1-tap ON/OFF karo, ya All Topics mode enable karo!</i>"
        )

        rows.append([
            InlineKeyboardButton(
                "🔴 Disable Group" if g_enabled else "🟢 Enable Group",
                callback_data=f"dspanel:gtog:{chat_id}",
            ),
            InlineKeyboardButton(
                "🌐 All Topics: ON ✓" if all_topics else "🌐 All Topics: OFF",
                callback_data=f"dspanel:gall:{chat_id}",
            ),
        ])

        # 2-column toggle grid for Forum Topics!
        pair: list[InlineKeyboardButton] = []
        for tid_s in vis_tids:
            is_on = bool(g_enabled and (all_topics or (topics_cfg.get(tid_s) or {}).get("enabled")))
            tname = str(known_topics.get(tid_s) or f"Topic #{tid_s}")[:18]
            chk = "✅" if is_on else "⬜"
            pair.append(
                InlineKeyboardButton(
                    f"{chk} {tname} (#{tid_s})",
                    callback_data=f"dspanel:ttog:{chat_id}:{tid_s}:{topic_page}",
                )
            )
            if len(pair) == 2:
                rows.append(pair)
                pair = []
        if pair:
            rows.append(pair)

        tnav: list[InlineKeyboardButton] = []
        if topic_page > 0:
            tnav.append(InlineKeyboardButton("◀ Prev Topics", callback_data=f"dspanel:g:{chat_id}:{topic_page - 1}"))
        if topic_page + 1 < total_tp:
            tnav.append(InlineKeyboardButton("Next Topics ▶", callback_data=f"dspanel:g:{chat_id}:{topic_page + 1}"))
        if tnav:
            rows.append(tnav)

        rows.append([
            InlineKeyboardButton("🔍 Auto-Fetch Topics", callback_data=f"dspanel:tfetch:{chat_id}"),
            InlineKeyboardButton("➕ Add Topic Link/ID", callback_data=f"dspanel:add_topic:{chat_id}"),
        ])

    if gobj is not None:
        rows.append([InlineKeyboardButton("🗑️ Remove Group from Config", callback_data=f"dspanel:gdel:{chat_id}")])

    rows.append([
        InlineKeyboardButton("◀ Groups", callback_data="dspanel:groups:0"),
        InlineKeyboardButton("🏠 Home", callback_data="dspanel:home"),
    ])
    return text, InlineKeyboardMarkup(rows)


# ==============================================================================
# COMMAND & CALLBACK HANDLERS
# ==============================================================================
async def open_doubt_solver_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Open the Owner-only interactive Doubt Solver Control Center in DM."""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not _is_owner_user(user.id, context):
        return

    context.application.bot_data.pop(_PANEL_INPUT_KEY, None)
    status_m = await msg.reply_text("🔄 <b>Syncing Common Groups &amp; Forum Topics...</b>", parse_mode=HTML)
    synced = await sync_doubt_groups(context.bot, user.id, force=False)
    cfg = load_doubt_config()
    text, kb = _build_home_view(cfg, synced)
    try:
        await status_m.edit_text(text, parse_mode=HTML, reply_markup=kb)
    except Exception:
        await msg.reply_text(text, parse_mode=HTML, reply_markup=kb)


async def doubt_solver_panel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle all `dspanel:` inline button taps (Owner-Only)."""
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not _is_owner_user(user.id, context):
        if q:
            await q.answer("⛔ Owner only.", show_alert=True)
        return

    data = str(q.data or "")
    parts = data.split(":")
    action = parts[1] if len(parts) > 1 else "home"

    async def _edit(txt: str, kb: InlineKeyboardMarkup) -> None:
        try:
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        except BadRequest as exc:
            if "not modified" not in str(exc).lower():
                raise

    if action == "home":
        context.application.bot_data.pop(_PANEL_INPUT_KEY, None)
        await q.answer()
        synced = await sync_doubt_groups(context.bot, user.id, force=False)
        text, kb = _build_home_view(load_doubt_config(), synced)
        await _edit(text, kb)
        return

    if action == "sync":
        await q.answer("🔄 Syncing live groups...")
        synced = await sync_doubt_groups(context.bot, user.id, force=True)
        text, kb = _build_home_view(load_doubt_config(), synced)
        await _edit(text, kb)
        return

    if action == "toggle_global":
        cfg = load_doubt_config()
        cfg["enabled"] = not bool(cfg.get("enabled"))
        save_doubt_config(cfg)
        await q.answer("🟢 Doubt Solver ON!" if cfg["enabled"] else "⏸ Doubt Solver PAUSED")
        synced = await sync_doubt_groups(context.bot, user.id, force=False)
        text, kb = _build_home_view(cfg, synced)
        await _edit(text, kb)
        return

    if action == "mode":
        new_mode = parts[2] if len(parts) > 2 else "common"
        cfg = load_doubt_config()
        cfg["sync_mode"] = "all" if new_mode == "all" else "common"
        save_doubt_config(cfg)
        await q.answer("🤝 Common Groups Mode" if cfg["sync_mode"] == "common" else "🌐 All Elisha Groups Mode")
        synced = await sync_doubt_groups(context.bot, user.id, force=False)
        text, kb = _build_home_view(cfg, synced)
        await _edit(text, kb)
        return

    if action == "groups":
        page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        await q.answer()
        synced = await sync_doubt_groups(context.bot, user.id, force=False)
        text, kb = _build_groups_view(load_doubt_config(), synced, page=page)
        await _edit(text, kb)
        return

    if action == "g":
        gid = int(parts[2])
        tpage = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
        await q.answer()
        synced = await sync_doubt_groups(context.bot, user.id, force=False)
        text, kb = _build_group_detail_view(load_doubt_config(), gid, synced_groups=synced, topic_page=tpage)
        await _edit(text, kb)
        return

    if action == "gtog":
        gid = int(parts[2])
        synced = await sync_doubt_groups(context.bot, user.id, force=False)
        meta = next((g for g in synced if int(g["chat_id"]) == gid), None)
        cfg = load_doubt_config()
        gid_s = str(gid)
        gobj = cfg["targets"].get(gid_s)
        if not isinstance(gobj, dict):
            gobj = {
                "title": str((meta or {}).get("title") or f"Group {gid_s}")[:80],
                "enabled": True,
                "is_forum": bool((meta or {}).get("is_forum", False)),
                "all_topics": not bool((meta or {}).get("is_forum", False)),
                "topics": {},
            }
            cfg["targets"][gid_s] = gobj
            cfg["enabled"] = True
        else:
            gobj["enabled"] = not bool(gobj.get("enabled"))
            if gobj["enabled"]:
                cfg["enabled"] = True
        save_doubt_config(cfg)
        await q.answer("🟢 Group Enabled!" if gobj["enabled"] else "🔴 Group Disabled")
        text, kb = _build_group_detail_view(cfg, gid, synced_groups=synced)
        await _edit(text, kb)
        return

    if action == "gall":
        gid = int(parts[2])
        synced = await sync_doubt_groups(context.bot, user.id, force=False)
        meta = next((g for g in synced if int(g["chat_id"]) == gid), None)
        cfg = load_doubt_config()
        gid_s = str(gid)
        gobj = cfg["targets"].setdefault(
            gid_s,
            {
                "title": str((meta or {}).get("title") or f"Group {gid_s}")[:80],
                "enabled": True,
                "is_forum": True,
                "all_topics": False,
                "topics": {},
            },
        )
        gobj["all_topics"] = not bool(gobj.get("all_topics"))
        if gobj["all_topics"]:
            gobj["enabled"] = True
            cfg["enabled"] = True
        save_doubt_config(cfg)
        await q.answer("🌐 All Topics ON!" if gobj["all_topics"] else "🧵 Specific Topics Mode")
        text, kb = _build_group_detail_view(cfg, gid, synced_groups=synced)
        await _edit(text, kb)
        return

    if action == "ttog":
        gid = int(parts[2])
        tid_s = str(int(parts[3]))
        tpage = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else 0
        synced = await sync_doubt_groups(context.bot, user.id, force=False)
        meta = next((g for g in synced if int(g["chat_id"]) == gid), None)
        known = get_known_topics_for_group(gid)
        tname = str(known.get(tid_s) or ("General" if tid_s == "1" else f"Topic #{tid_s}"))[:64]

        cfg = load_doubt_config()
        gid_s = str(gid)
        gobj = cfg["targets"].setdefault(
            gid_s,
            {
                "title": str((meta or {}).get("title") or f"Group {gid_s}")[:80],
                "enabled": True,
                "is_forum": True,
                "all_topics": False,
                "topics": {},
            },
        )
        gobj["is_forum"] = True
        gobj["all_topics"] = False
        cur_t = gobj["topics"].get(tid_s)
        new_state = not bool(isinstance(cur_t, dict) and cur_t.get("enabled") and gobj.get("enabled"))
        gobj["topics"][tid_s] = {"name": tname, "enabled": new_state}
        if new_state:
            gobj["enabled"] = True
            cfg["enabled"] = True
        save_doubt_config(cfg)
        await q.answer(f"{'✅ Enabled' if new_state else '⬜ Disabled'} {tname}")
        text, kb = _build_group_detail_view(cfg, gid, synced_groups=synced, topic_page=tpage)
        await _edit(text, kb)
        return

    if action == "tfetch":
        gid = int(parts[2])
        await q.answer("🔍 Fetching forum topics...")
        found, msg_note = await fetch_forum_topics_via_telethon(gid)
        synced = await sync_doubt_groups(context.bot, user.id, force=False)
        text, kb = _build_group_detail_view(load_doubt_config(), gid, synced_groups=synced, note=msg_note)
        await _edit(text, kb)
        return

    if action == "gdel":
        gid = int(parts[2])
        cfg = load_doubt_config()
        cfg["targets"].pop(str(gid), None)
        save_doubt_config(cfg)
        await q.answer("🗑️ Group removed from Doubt Solver")
        synced = await sync_doubt_groups(context.bot, user.id, force=False)
        text, kb = _build_groups_view(cfg, synced, page=0)
        await _edit(text, kb)
        return

    if action in ("add_manual", "add_topic"):
        target_gid = int(parts[2]) if (action == "add_topic" and len(parts) > 2) else None
        context.application.bot_data[_PANEL_INPUT_KEY] = {
            "owner_id": user.id,
            "chat_id": target_gid,
            "ts": time.time(),
        }
        await q.answer()
        if target_gid is not None:
            prompt = (
                "➕ <b>ADD FORUM TOPIC</b>\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"Target Group: <code>{target_gid}</code>\n\n"
                "Bhejo inmein se koi bhi:\n"
                "• <b>Topic Link:</b> <code>https://t.me/c/1234567890/42</code>\n"
                "• <b>Topic ID:</b> <code>42</code> (ya <code>42 Physics Doubts</code>)\n"
                "• Ya us forum topic ke andar seedha <code>/dsadd</code> bhej do!"
            )
            back_cb = f"dspanel:g:{target_gid}:0"
        else:
            prompt = (
                "➕ <b>ADD GROUP OR FORUM TOPIC</b>\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "Bhejo inmein se koi bhi:\n"
                "• <b>Topic Link:</b> <code>https://t.me/c/1234567890/42</code>\n"
                "• <b>Group + Topic ID:</b> <code>-1001234567890 42</code>\n"
                "• <b>Group ID Only:</b> <code>-1001234567890</code>\n"
                "• Ya kisi bhi group/topic mein seedha <code>/dsadd</code> bhej do!"
            )
            back_cb = "dspanel:home"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel & Back", callback_data=back_cb)]])
        await _edit(prompt, kb)
        return

    await q.answer()


async def handle_panel_manual_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Consume Owner DM manual Link/ID input when `➕ Add` button is active. Returns True if consumed."""
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat or chat.type != "private":
        return False

    state = context.application.bot_data.get(_PANEL_INPUT_KEY)
    if not isinstance(state, dict) or int(state.get("owner_id", 0)) != int(user.id):
        return False
    if (time.time() - float(state.get("ts", 0))) > 300.0:
        context.application.bot_data.pop(_PANEL_INPUT_KEY, None)
        return False
    if not _is_owner_user(user.id, context):
        return False

    raw = str(msg.text or "").strip()
    if not raw:
        return False

    default_gid = state.get("chat_id")
    # Support optional label after numeric ID like `42 Physics Doubts`
    custom_topic_name = ""
    parse_str = raw
    m_named = re.fullmatch(r"#?(\d{1,10})\s+(.+)", raw)
    if m_named and default_gid is not None:
        parse_str = m_named.group(1)
        custom_topic_name = m_named.group(2).strip()[:64]

    gid, tid = parse_group_or_topic_input(parse_str, default_chat_id=default_gid)
    if gid is None:
        await msg.reply_text(
            "⚠️ Format samajh nahi aaya.\n"
            "Bhejo: <code>https://t.me/c/.../42</code>, <code>-1001234567890 42</code>, ya <code>42</code>.\n"
            "Cancel ke liye <code>/cancel</code> bhejo.",
            parse_mode=HTML,
        )
        return True

    # Live-fetch group title & forum status via Bot API
    title = ""
    is_forum = bool(tid is not None and int(tid) > 1)
    try:
        cinfo = await context.bot.get_chat(gid)
        title = str(getattr(cinfo, "title", "") or "")
        is_forum = bool(getattr(cinfo, "is_forum", is_forum))
    except Exception:
        pass

    add_or_enable_target(
        gid,
        title=title,
        topic_id=tid,
        topic_name=custom_topic_name,
        is_forum=is_forum,
        all_topics=(tid is None and not is_forum),
    )
    context.application.bot_data.pop(_PANEL_INPUT_KEY, None)

    synced = await sync_doubt_groups(context.bot, user.id, force=False)
    text, kb = _build_group_detail_view(
        load_doubt_config(),
        gid,
        synced_groups=synced,
        note=f"Added successfully! {'Topic #' + str(tid) if tid else 'Group'} enabled.",
    )
    await msg.reply_text(text, parse_mode=HTML, reply_markup=kb)
    return True


async def dsadd_group_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Owner-Only In-Group 1-Tap Command: `/dsadd` (or `/doubtadd`) — instantly adds current group/forum topic!"""
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user or chat.type not in ("group", "supergroup"):
        return
    if not _is_owner_user(user.id, context):
        return  # Strict silent non-response for non-owners!

    is_forum = bool(getattr(chat, "is_forum", False))
    tid = getattr(msg, "message_thread_id", None)
    if is_forum and tid is None:
        tid = 1

    custom_name = " ".join(context.args or []).strip()[:64]
    if not custom_name and tid is not None:
        rep = getattr(msg, "reply_to_message", None)
        ftc = getattr(rep, "forum_topic_created", None) if rep else None
        if ftc and getattr(ftc, "name", None):
            custom_name = str(ftc.name)[:64]

    add_or_enable_target(
        int(chat.id),
        title=str(getattr(chat, "title", "") or str(chat.id)),
        topic_id=int(tid) if is_forum else None,
        topic_name=custom_name,
        is_forum=is_forum,
        all_topics=(not is_forum),
    )
    where = f"Topic <code>#{tid}</code>" + (f" (<b>{html.escape(custom_name)}</b>)" if custom_name else "") if is_forum else "<b>Poora Group</b>"
    await msg.reply_text(
        f"✅ <b>Doubt Solver Enabled!</b>\n"
        f"• Group: <b>{html.escape(str(chat.title or chat.id))}</b>\n"
        f"• Active Scope: {where}\n"
        "<i>Ab yahan `Elisha explain` bolne par 2-Pass Verified Notes aayenge (zero duplicate Group AI).</i>",
        parse_mode=HTML,
    )
    raise ApplicationHandlerStop


async def dsremove_group_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Owner-Only In-Group 1-Tap Command: `/dsremove` (or `/doubtremove`) — disables current topic/group!"""
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user or chat.type not in ("group", "supergroup"):
        return
    if not _is_owner_user(user.id, context):
        return

    cfg = load_doubt_config()
    gid_s = str(int(chat.id))
    gobj = (cfg.get("targets") or {}).get(gid_s)
    if not isinstance(gobj, dict):
        await msg.reply_text("ℹ️ Is group mein Doubt Solver active nahi tha.")
        raise ApplicationHandlerStop

    is_forum = bool(getattr(chat, "is_forum", False) or gobj.get("is_forum"))
    tid = getattr(msg, "message_thread_id", None)
    if is_forum and not gobj.get("all_topics"):
        tid_s = str(int(tid or 1))
        if tid_s in gobj.get("topics", {}):
            gobj["topics"][tid_s]["enabled"] = False
        save_doubt_config(cfg)
        await msg.reply_text(f"🔕 Doubt Solver disabled for Topic <code>#{tid_s}</code>.", parse_mode=HTML)
    else:
        gobj["enabled"] = False
        save_doubt_config(cfg)
        await msg.reply_text("🔕 Doubt Solver disabled for this group.")
    raise ApplicationHandlerStop
