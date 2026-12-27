# -*- coding: utf-8 -*-
"""ELISHA — More Settings › Sticker Ban Manager Pro (v113.0).

Upgrades in v113.0:
1. Complete Paginated View / Remove List (ALL items visible — zero truncation!):
   - Tabs: `📋 All`, `📦 Packs`, `🎯 Singles`, `😀 Emojis` + `◀ Prev` / `Next ▶` pagination.
   - Every Pack, EVERY Single Sticker (with emoji/pack label + 👁️ live sticker preview button),
     and EVERY Emoji has its own 1-tap `❌` remove button!
   - Quick `➕ Pack` / `➕ Single` / `➕ Emoji` buttons right inside View / Remove.
   - Auto-enriches legacy banned single stickers with emoji, pack name & `file_id` metadata when seen.
2. Owner-Only Reply Commands (case-insensitive, silent to non-owners, works in Groups & DM):
   - `/addstickerban` (reply to sticker = ban single sticker + delete it; `/addstickerban pack` = ban pack;
     `/addstickerban emoji` = ban emoji; or pass pack link/name/emoji directly).
   - `/delstickerban` / `/Delstickerban` (reply to sticker = unban matching single/pack;
     `/delstickerban pack|all` = unban pack/all; or pass pack name / single ID / emoji directly).
3. Retains ALL v87.1 features:
   - Exclusive ultra-priority guard group (`-195`), Cloud Vault persistence + legacy mirror,
     glued/ZWJ/skin-tone emoji matching, custom_emoji_id, `/approve` exemption, and 🛠️ Live Debug.
"""
from __future__ import annotations

from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import contextlib
import html
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

ROOT = Path(__file__).resolve().parents[2]
STORE_FILE = ROOT / "data" / "sticker_ban_settings.json"
LEGACY_STORE_FILE = ROOT / "app" / "data" / "sticker_ban_settings.json"
OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
PREFIX = "stban:"
IST = ZoneInfo("Asia/Kolkata")

_DEL_SEM = asyncio.Semaphore(20)
_CACHE: dict[int, dict[str, Any]] = {}
_GLOBAL_CFG: dict[str, Any] | None = None
_CACHE_LOADED = False
_CREATOR_IDS: dict[int, int] = {}
_ADMIN_IDS: dict[int, set[int]] = {}
_ADMIN_SCAN_AT: dict[int, float] = {}
_ADMIN_SCAN_INTERVAL = 300.0

# Registration & Live Diagnostics telemetry
_GUARD_GROUP: int | None = None
_UI_GROUP: int | None = None
_CMD_GROUP: int | None = None
_OLD_106_CONFLICTS: list[str] = []
_GLOBAL_STICKERS_SEEN: int = 0
_LAST_GLOBAL_DIAG: dict[str, Any] | None = None
_DELETED_TOTAL: dict[int, int] = {}
_LAST_DIAG: dict[int, dict[str, Any]] = {}

_ITEMS_PER_PAGE = 8


def _now_ist_time() -> str:
    return datetime.now(IST).strftime("%I:%M:%S %p IST")


def _request_vault_sync(reason: str = "sticker_ban") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def _read_json_file(path: Path) -> dict[str, Any]:
    try:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _load_store() -> dict[str, Any]:
    primary = _read_json_file(STORE_FILE)
    legacy = _read_json_file(LEGACY_STORE_FILE)
    if primary and not legacy:
        return primary
    if legacy and not primary:
        with contextlib.suppress(Exception):
            _save_store(legacy, sync=True)
        return legacy
    if primary and legacy:
        p_cfg = _pick_master_cfg(primary)
        l_cfg = _pick_master_cfg(legacy)
        p_cnt = len(p_cfg["packs"]) + len(p_cfg["singles"]) + len(p_cfg["emojis"])
        l_cnt = len(l_cfg["packs"]) + len(l_cfg["singles"]) + len(l_cfg["emojis"])
        if l_cnt > p_cnt and p_cnt == 0:
            merged = dict(primary)
            merged["global"] = l_cfg
            with contextlib.suppress(Exception):
                _save_store(merged, sync=True)
            return merged
        return primary
    return {}


def _save_store(data: dict[str, Any], *, sync: bool = True) -> None:
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    for target in (STORE_FILE, LEGACY_STORE_FILE):
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".tmp")
            tmp.write_text(payload, encoding="utf-8")
            os.replace(tmp, target)
        except Exception:
            pass
    if sync:
        _request_vault_sync("sticker_ban")


def _normalize_emoji_token(raw: str) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    s = s.replace("\ufe0f", "").replace("\ufe0e", "")
    s = "".join(ch for ch in s if not (0x1F3FB <= ord(ch) <= 0x1F3FF))
    return s.strip()


def _extract_emojis(text: str) -> list[str]:
    raw = (text or "").strip()
    if not raw:
        return []
    clusters: list[str] = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        o = ord(ch)
        if ch.isspace() or ch in ",;|/":
            i += 1
            continue
        if 0x1F1E6 <= o <= 0x1F1FF and (i + 1) < n and 0x1F1E6 <= ord(raw[i + 1]) <= 0x1F1FF:
            clusters.append(raw[i : i + 2])
            i += 2
            continue
        if o < 128:
            if (i + 1) < n and raw[i + 1] in ("\ufe0f", "\u20e3"):
                end = i + 1
                while end < n and raw[end] in ("\ufe0f", "\u20e3"):
                    end += 1
                if "\u20e3" in raw[i:end]:
                    clusters.append(raw[i:end])
                i = end
                continue
            i += 1
            continue
        buf = [ch]
        i += 1
        while i < n:
            nxt = raw[i]
            no = ord(nxt)
            if nxt in ("\ufe0f", "\ufe0e", "\u20e3") or (0x1F3FB <= no <= 0x1F3FF):
                buf.append(nxt)
                i += 1
            elif nxt == "\u200d" and (i + 1) < n:
                buf.append(nxt)
                buf.append(raw[i + 1])
                i += 2
            else:
                break
        tok = "".join(buf).strip()
        if tok and tok not in ("\ufe0f", "\ufe0e", "\u200d"):
            clusters.append(tok)

    seen_norm: set[str] = set()
    out: list[str] = []
    for c in clusters:
        norm = _normalize_emoji_token(c)
        if norm and norm not in seen_norm:
            seen_norm.add(norm)
            out.append(c)
    return out


def _normalize_cfg(raw: Any) -> dict[str, Any]:
    g = raw if isinstance(raw, dict) else {}
    raw_emojis = g.get("emojis") or []
    fixed_emojis: list[str] = []
    seen_em: set[str] = set()
    for item in raw_emojis:
        for em in _extract_emojis(str(item)):
            nm = _normalize_emoji_token(em)
            if nm and nm not in seen_em:
                seen_em.add(nm)
                fixed_emojis.append(em)

    singles = sorted({str(x).strip() for x in (g.get("singles") or []) if str(x).strip()})
    singles_set = set(singles)

    raw_meta = g.get("single_meta")
    clean_meta: dict[str, dict[str, str]] = {}
    if isinstance(raw_meta, dict):
        for k, v in raw_meta.items():
            ks = str(k).strip()
            if ks in singles_set and isinstance(v, dict):
                clean_meta[ks] = {
                    "file_id": str(v.get("file_id") or "").strip(),
                    "emoji": str(v.get("emoji") or "").strip()[:16],
                    "set_name": str(v.get("set_name") or "").strip()[:64],
                }

    return {
        "enabled": bool(g.get("enabled", False)),
        "except_admin": bool(g.get("except_admin", True)),
        "packs": sorted({str(x).strip().lower() for x in (g.get("packs") or []) if str(x).strip()}),
        "singles": singles,
        "emojis": sorted(fixed_emojis),
        "single_meta": clean_meta,
    }


def _pick_master_cfg(raw: dict[str, Any]) -> dict[str, Any]:
    if isinstance(raw.get("global"), dict):
        return _normalize_cfg(raw["global"])
    best: dict[str, Any] | None = None
    best_score = -1
    for _, v in raw.items():
        if not isinstance(v, dict):
            continue
        norm = _normalize_cfg(v)
        score = (100 if norm["enabled"] else 0) + len(norm["packs"]) + len(norm["singles"]) + len(norm["emojis"])
        if score > best_score:
            best_score = score
            best = norm
    return best if best is not None else _normalize_cfg({})


def _ensure_cache() -> None:
    global _CACHE_LOADED, _GLOBAL_CFG
    if _CACHE_LOADED:
        return
    raw = _load_store()
    master = _pick_master_cfg(raw)
    _GLOBAL_CFG = dict(master)
    _CACHE.clear()
    for k in raw.keys():
        try:
            _CACHE[int(k)] = dict(master)
        except Exception:
            continue
    _CACHE_LOADED = True


def get_sticker_ban_cfg(chat_id: int) -> dict[str, Any]:
    _ensure_cache()
    if _GLOBAL_CFG is not None:
        return dict(_GLOBAL_CFG)
    return dict(_CACHE.get(int(chat_id)) or _normalize_cfg({}))


def update_sticker_ban_cfg(chat_id: int, **changes) -> dict[str, Any]:
    global _GLOBAL_CFG
    _ensure_cache()
    cid = int(chat_id)
    cur = dict(_GLOBAL_CFG or _CACHE.get(cid) or _normalize_cfg({}))
    cur["single_meta"] = dict(cur.get("single_meta") or {})
    cur.update(changes)
    for list_key in ("packs", "singles", "emojis"):
        if list_key in changes:
            cur[list_key] = list(changes[list_key])
    if "single_meta" in changes and isinstance(changes["single_meta"], dict):
        cur["single_meta"] = dict(changes["single_meta"])
    final_norm = _normalize_cfg(cur)
    _GLOBAL_CFG = dict(final_norm)

    raw = _load_store()
    raw["global"] = dict(final_norm)
    known_ids = {cid} | set(_CACHE.keys())
    for k in list(raw.keys()):
        try:
            known_ids.add(int(k))
        except Exception:
            pass
    for gid in known_ids:
        if gid < 0:
            _CACHE[gid] = dict(final_norm)
            raw[str(gid)] = dict(final_norm)

    _save_store(raw, sync=True)
    return dict(final_norm)


def _record_single_sticker_meta(chat_id: int, st: Any, *, sync_now: bool = False) -> dict[str, dict[str, str]]:
    """Return updated single_meta dict with file_id, emoji, set_name for a sticker."""
    cfg = get_sticker_ban_cfg(chat_id)
    meta = dict(cfg.get("single_meta") or {})
    fuid = str(getattr(st, "file_unique_id", "") or "").strip()
    ceid = str(getattr(st, "custom_emoji_id", "") or "").strip()
    fid = str(getattr(st, "file_id", "") or "").strip()
    em = str(getattr(st, "emoji", "") or "").strip()
    sname = str(getattr(st, "set_name", "") or "").strip()
    rec = {"file_id": fid, "emoji": em, "set_name": sname}
    changed = False
    for key in ([fuid] if fuid else []) + ([f"ce:{ceid}"] if ceid else []):
        if meta.get(key) != rec:
            meta[key] = rec
            changed = True
    if sync_now and changed:
        update_sticker_ban_cfg(chat_id, single_meta=meta)
    return meta


def _extract_pack_names(text: str) -> list[str]:
    found: list[str] = []
    for m in re.finditer(
        r"(?:https?://)?(?:t\.me|telegram\.me|telegram\.dog)/(?:addstickers|addemoji|stickers)/([A-Za-z0-9_]+)",
        text or "",
        flags=re.I,
    ):
        found.append(m.group(1).lower())
    if found:
        return sorted(set(found))
    for token in re.split(r"[\s,]+", (text or "").strip()):
        tok = token.strip()
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,63}", tok):
            found.append(tok.lower())
    return sorted(set(found))


def _sbtn(label: str, callback_data: str, style: str | None = None) -> InlineKeyboardButton:
    if style in ("primary", "success", "danger"):
        try:
            return InlineKeyboardButton(label, callback_data=callback_data, style=style)
        except TypeError:
            pass
    return InlineKeyboardButton(label, callback_data=callback_data)


async def _scan_group_roles(bot, chat_id: int, *, force: bool = False) -> None:
    cid = int(chat_id)
    now = time.monotonic()
    if not force and cid in _ADMIN_IDS and (now - _ADMIN_SCAN_AT.get(cid, 0.0)) < _ADMIN_SCAN_INTERVAL:
        return
    try:
        admins_list = await bot.get_chat_administrators(cid)
        creator_id = next(
            (int(a.user.id) for a in admins_list if str(a.status).lower() in ("creator", "owner") and a.user),
            None,
        )
        if creator_id is not None:
            _CREATOR_IDS[cid] = creator_id
        _ADMIN_IDS[cid] = {
            int(a.user.id)
            for a in admins_list
            if str(a.status).lower() in ("administrator", "creator", "owner") and a.user
        }
        _ADMIN_SCAN_AT[cid] = now
    except asyncio.CancelledError:
        raise
    except Exception:
        pass


async def _check_elisha_delete_perm(bot, chat_id: int) -> bool | None:
    if bot is None:
        return None
    try:
        me_id = int(getattr(bot, "id", 0) or 0)
        if not me_id:
            me = await bot.get_me()
            me_id = int(me.id)
        cm = await bot.get_chat_member(chat_id=int(chat_id), user_id=me_id)
        st = str(getattr(cm, "status", "")).lower()
        if "creator" in st or "owner" in st:
            return True
        if "administrator" in st:
            return bool(getattr(cm, "can_delete_messages", False))
        return False
    except Exception:
        return None


async def _safe_edit(query, text: str, kb: InlineKeyboardMarkup) -> None:
    try:
        await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML")
    except TelegramError as exc:
        if "message is not modified" not in str(exc).lower() and query.message:
            await query.message.reply_text(text, reply_markup=kb, parse_mode="HTML")


def _single_label(idx: int, uid: str, meta: dict[str, dict[str, str]]) -> str:
    info = meta.get(uid) or {}
    em = str(info.get("emoji") or "").strip()
    sn = str(info.get("set_name") or "").strip()
    short_id = uid[:12] + ("…" if len(uid) > 12 else "")
    if em and sn:
        return f"#{idx + 1} {em} {sn[:16]}"
    if sn:
        return f"#{idx + 1} 🎯 {sn[:18]}"
    if em:
        return f"#{idx + 1} {em} {short_id}"
    return f"#{idx + 1} 🎯 {short_id}"


def _render_main(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_sticker_ban_cfg(chat_id)
    en = cfg["enabled"]
    ex = cfg["except_admin"]
    n_packs = len(cfg["packs"])
    n_singles = len(cfg["singles"])
    n_emojis = len(cfg["emojis"])
    del_cnt = int(_DELETED_TOTAL.get(int(chat_id), 0))

    text = (
        "🚫 <b>STICKER BAN PRO (v113.0)</b>\n"
        "<i>More Settings › Sticker Ban</i>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Status:</b> {'🟢 ON' if en else '🔴 OFF'}\n"
        f"• <b>👮 Except Admin:</b> {'🟢 ON' if ex else '🔴 OFF'}\n"
        f"• <b>🗑️ Deleted (Session):</b> <code>{del_cnt}</code>\n\n"
        "📦 <b>BANNED ITEMS (Synced Across All Groups)</b>\n"
        f"• Sticker Packs: <b>{n_packs}</b>\n"
        f"• Single Stickers: <b>{n_singles}</b>\n"
        f"• Sticker Emojis: <b>{n_emojis}</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "<i>Quick Reply Commands (Owner Only):</i>\n"
        "<code>/addstickerban</code> (reply: single · add <code>pack</code> for full pack)\n"
        "<code>/delstickerban</code> (reply: unban sticker/pack)"
    )

    kb = InlineKeyboardMarkup([
        [
            _sbtn(f"Status: {'🟢 ON' if en else '🔴 OFF'}", f"{PREFIX}{chat_id}:toggle", "success" if en else "danger"),
            _sbtn(f"👮 Except Admin: {'ON' if ex else 'OFF'}", f"{PREFIX}{chat_id}:admins", "primary"),
        ],
        [
            _sbtn("📦 Ban Sticker Pack", f"{PREFIX}{chat_id}:add_pack", "primary"),
            _sbtn("🎯 Ban Single Sticker", f"{PREFIX}{chat_id}:add_single", "primary"),
        ],
        [
            _sbtn("😀 Ban Sticker Emoji", f"{PREFIX}{chat_id}:add_emoji", "primary"),
            _sbtn(f"📋 View / Remove ({n_packs + n_singles + n_emojis})", f"{PREFIX}{chat_id}:ls:a:0", "success"),
        ],
        [
            _sbtn("🛠️ Live Debug", f"{PREFIX}{chat_id}:debug", "primary"),
            _sbtn("⬅️ Back to More Settings", f"adv:{chat_id}:page:home", "danger"),
        ],
    ])
    return text, kb


def _render_debug(chat_id: int, *, can_del: bool | None = None) -> tuple[str, InlineKeyboardMarkup]:
    cid = int(chat_id)
    cfg = get_sticker_ban_cfg(cid)
    diag = _LAST_DIAG.get(cid)
    store_ok = STORE_FILE.is_file()
    del_perm_s = "✅ YES" if can_del is True else ("❌ NO (Grant Delete Messages!)" if can_del is False else "❓ Unknown")
    old106_s = ", ".join(_OLD_106_CONFLICTS) if _OLD_106_CONFLICTS else "none"

    lines = [
        "🛠️ <b>STICKER BAN — LIVE DIAGNOSTIC (v113.0)</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"• <b>Chat ID:</b> <code>{cid}</code>",
        f"• <b>Elisha Delete Perm:</b> <b>{del_perm_s}</b>",
        f"• <b>Groups:</b> Guard=<code>{_GUARD_GROUP}</code> · UI=<code>{_UI_GROUP}</code> · Cmd=<code>{_CMD_GROUP}</code>",
        f"• <b>Old -106 had:</b> <i>{html.escape(old106_s)}</i>",
        f"• <b>Status:</b> {'🟢 ON' if cfg['enabled'] else '🔴 OFF'} · <b>Except Admin:</b> {'🟢 ON' if cfg['except_admin'] else '🔴 OFF'}",
        f"• <b>Rules Loaded:</b> Packs=<code>{len(cfg['packs'])}</code> · Singles=<code>{len(cfg['singles'])}</code> · Emojis=<code>{len(cfg['emojis'])}</code>",
        f"• <b>Vault Store:</b> <code>{'data/sticker_ban_settings.json ✅' if store_ok else 'Not saved yet'}</code>",
        f"• <b>Cached Admins:</b> <code>{len(_ADMIN_IDS.get(cid, ()))}</code> · <b>Creator:</b> <code>{_CREATOR_IDS.get(cid) or 'not scanned'}</code>",
        f"• <b>Counters:</b> GlobalStickersSeen=<code>{_GLOBAL_STICKERS_SEEN}</code> · DeletedInChat=<code>{_DELETED_TOTAL.get(cid, 0)}</code>",
        "",
    ]
    if diag:
        lines.extend([
            "👀 <b>Last Sticker Seen In This Group:</b>",
            f"• <b>Time:</b> <code>{html.escape(str(diag.get('time', '')))}</code>",
            f"• <b>Sender:</b> <code>{diag.get('sender_id')}</code> ({html.escape(str(diag.get('sender_role', 'member')))})",
            f"• <b>Pack (set_name):</b> <code>{html.escape(str(diag.get('set_name') or 'none'))}</code>",
            f"• <b>Single ID:</b> <code>{html.escape(str(diag.get('uid') or 'none'))}</code>",
            f"• <b>Emoji:</b> <code>{html.escape(str(diag.get('emoji') or 'none'))}</code>",
            f"• <b>Result:</b> <b>{html.escape(str(diag.get('result', '')))}</b>",
        ])
    else:
        lines.append("<i>No sticker has been received in this group since restart.</i>")
        if _LAST_GLOBAL_DIAG:
            g = _LAST_GLOBAL_DIAG
            lines.extend([
                "",
                "🌐 <b>Last Sticker Seen In Another Group:</b>",
                f"• <b>Chat:</b> {html.escape(str(g.get('chat_title') or g.get('chat_id')))} (<code>{g.get('chat_id')}</code>)",
                f"• <b>Sender:</b> <code>{g.get('sender_id')}</code> ({html.escape(str(g.get('sender_role', 'member')))})",
                f"• <b>Result:</b> <b>{html.escape(str(g.get('result', '')))}</b>",
            ])

    kb = InlineKeyboardMarkup([
        [
            _sbtn("🔄 Refresh Debug", f"{PREFIX}{chat_id}:debug", "primary"),
            _sbtn("⬅️ Back to Sticker Ban", f"{PREFIX}{chat_id}:open", "danger"),
        ]
    ])
    return "\n".join(lines), kb


def _render_list(chat_id: int, tab: str = "a", page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    """Full Paginated View / Remove showing EVERY Pack, EVERY Single Sticker & EVERY Emoji!"""
    cfg = get_sticker_ban_cfg(chat_id)
    packs: list[str] = list(cfg["packs"])
    singles: list[str] = list(cfg["singles"])
    emojis: list[str] = list(cfg["emojis"])
    meta: dict[str, dict[str, str]] = dict(cfg.get("single_meta") or {})

    tab = tab if tab in ("a", "p", "s", "e") else "a"

    # Build unified flat item list for the active tab
    flat: list[tuple[str, int, str]] = []
    if tab in ("a", "p"):
        for idx, p in enumerate(packs):
            flat.append(("p", idx, p))
    if tab in ("a", "s"):
        for idx, uid in enumerate(singles):
            flat.append(("s", idx, uid))
    if tab in ("a", "e"):
        for idx, em in enumerate(emojis):
            flat.append(("e", idx, em))

    total_all = len(packs) + len(singles) + len(emojis)
    total_tab = len(flat)
    pages = max(1, (total_tab + _ITEMS_PER_PAGE - 1) // _ITEMS_PER_PAGE)
    page = max(0, min(int(page), pages - 1))
    chunk = flat[page * _ITEMS_PER_PAGE : (page + 1) * _ITEMS_PER_PAGE]

    tab_names = {
        "a": f"All ({total_all})",
        "p": f"Packs ({len(packs)})",
        "s": f"Single Stickers ({len(singles)})",
        "e": f"Emojis ({len(emojis)})",
    }

    lines = [
        "📋 <b>BANNED STICKERS LIST — VIEW &amp; REMOVE</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"📦 <b>Packs:</b> <code>{len(packs)}</code>  ·  🎯 <b>Singles:</b> <code>{len(singles)}</code>  ·  😀 <b>Emojis:</b> <code>{len(emojis)}</code>",
        f"🗂️ <b>Showing:</b> {tab_names[tab]}  ·  <b>Page {page + 1}/{pages}</b>",
        "",
    ]

    if not chunk:
        lines.append("<i>No banned items in this tab.</i>")
    else:
        for kind, idx, val in chunk:
            if kind == "p":
                lines.append(f"• 📦 <b>Pack #{idx + 1}:</b> <code>{html.escape(val)}</code>")
            elif kind == "s":
                info = meta.get(val) or {}
                em = str(info.get("emoji") or "").strip()
                sn = str(info.get("set_name") or "").strip()
                extra = " · ".join(x for x in (em, sn) if x)
                extra_s = f" ({html.escape(extra)})" if extra else ""
                lines.append(f"• 🎯 <b>Single #{idx + 1}:</b> <code>{html.escape(val)}</code>{extra_s}")
            else:
                lines.append(f"• 😀 <b>Emoji #{idx + 1}:</b> {html.escape(val)}")

    lines.append("")
    lines.append("<i>Tip: Use</i> <code>/addstickerban</code> <i>or</i> <code>/delstickerban</code> <i>by replying to any sticker!</i>")

    rows: list[list[InlineKeyboardButton]] = []

    # Row 1: Category filter tabs
    rows.append([
        _sbtn(f"{'• ' if tab == 'a' else ''}All ({total_all})", f"{PREFIX}{chat_id}:ls:a:0", "success" if tab == "a" else "primary"),
        _sbtn(f"{'• ' if tab == 'p' else ''}📦 {len(packs)}", f"{PREFIX}{chat_id}:ls:p:0", "success" if tab == "p" else "primary"),
        _sbtn(f"{'• ' if tab == 's' else ''}🎯 {len(singles)}", f"{PREFIX}{chat_id}:ls:s:0", "success" if tab == "s" else "primary"),
        _sbtn(f"{'• ' if tab == 'e' else ''}😀 {len(emojis)}", f"{PREFIX}{chat_id}:ls:e:0", "success" if tab == "e" else "primary"),
    ])

    # Individual Item Rows (EVERY item has its own remove button; Singles with file_id also get 👁️ Preview!)
    emoji_row: list[InlineKeyboardButton] = []
    for kind, idx, val in chunk:
        if kind != "e" and emoji_row:
            rows.append(emoji_row)
            emoji_row = []

        if kind == "p":
            rows.append([
                _sbtn(f"❌ Pack: {val[:24]}", f"{PREFIX}{chat_id}:rmp:{idx}:{tab}:{page}", "danger"),
            ])
        elif kind == "s":
            lbl = _single_label(idx, val, meta)
            has_fid = bool((meta.get(val) or {}).get("file_id"))
            if has_fid:
                rows.append([
                    _sbtn(f"👁️ {lbl[:20]}", f"{PREFIX}{chat_id}:vs:{idx}", "primary"),
                    _sbtn("❌ Remove", f"{PREFIX}{chat_id}:rms:{idx}:{tab}:{page}", "danger"),
                ])
            else:
                rows.append([
                    _sbtn(f"❌ {lbl[:26]}", f"{PREFIX}{chat_id}:rms:{idx}:{tab}:{page}", "danger"),
                ])
        else:
            emoji_row.append(_sbtn(f"❌ {val}", f"{PREFIX}{chat_id}:rme:{idx}:{tab}:{page}", "danger"))
            if len(emoji_row) == 4:
                rows.append(emoji_row)
                emoji_row = []
    if emoji_row:
        rows.append(emoji_row)

    # Pagination Row
    if pages > 1:
        nav: list[InlineKeyboardButton] = []
        if page > 0:
            nav.append(_sbtn("◀ Prev", f"{PREFIX}{chat_id}:ls:{tab}:{page - 1}", "primary"))
        nav.append(_sbtn(f"📄 {page + 1}/{pages}", f"{PREFIX}{chat_id}:noop", "primary"))
        if page + 1 < pages:
            nav.append(_sbtn("Next ▶", f"{PREFIX}{chat_id}:ls:{tab}:{page + 1}", "primary"))
        rows.append(nav)

    # Quick Add Row right inside View/Remove!
    rows.append([
        _sbtn("➕ Pack", f"{PREFIX}{chat_id}:add_pack", "success"),
        _sbtn("➕ Single", f"{PREFIX}{chat_id}:add_single", "success"),
        _sbtn("➕ Emoji", f"{PREFIX}{chat_id}:add_emoji", "success"),
    ])

    # Bulk Clear Row (only if items exist)
    if total_all > 0:
        clr_row: list[InlineKeyboardButton] = []
        if singles:
            clr_row.append(_sbtn(f"🗑️ Clear Singles ({len(singles)})", f"{PREFIX}{chat_id}:clr_singles", "danger"))
        clr_row.append(_sbtn("🗑️ Clear ALL", f"{PREFIX}{chat_id}:clr_all", "danger"))
        rows.append(clr_row)

    rows.append([_sbtn("⬅️ Back to Sticker Ban", f"{PREFIX}{chat_id}:open", "primary")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def _stban_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user:
        return
    if not _elisha_is_owner(user.id):
        try:
            from app.services.settings_rbac_pro import STICKER_BAN_OWNER_ALERT
            await q.answer(STICKER_BAN_OWNER_ALERT, show_alert=True)
        except Exception:
            pass
        raise ApplicationHandlerStop
    data = q.data or ""
    if not data.startswith(PREFIX):
        return

    parts = data.split(":")
    if len(parts) < 3:
        return
    chat_id = int(parts[1])
    act = parts[2]
    context.user_data.pop("stban_input", None)

    if act == "noop":
        await q.answer()
        raise ApplicationHandlerStop

    if act == "open":
        await q.answer()
        txt, kb = _render_main(chat_id)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "debug":
        await q.answer()
        await _scan_group_roles(context.bot, chat_id, force=True)
        can_del = await _check_elisha_delete_perm(context.bot, chat_id)
        txt, kb = _render_debug(chat_id, can_del=can_del)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "toggle":
        cfg = get_sticker_ban_cfg(chat_id)
        nv = not cfg["enabled"]
        update_sticker_ban_cfg(chat_id, enabled=nv)
        await q.answer(f"Sticker Ban {'ON 🟢' if nv else 'OFF 🔴'}")
        txt, kb = _render_main(chat_id)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "admins":
        cfg = get_sticker_ban_cfg(chat_id)
        nv = not cfg["except_admin"]
        update_sticker_ban_cfg(chat_id, except_admin=nv)
        await q.answer(f"Except Admin {'ON 🟢' if nv else 'OFF 🔴'}")
        txt, kb = _render_main(chat_id)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "add_pack":
        await q.answer()
        context.user_data["stban_input"] = {"kind": "pack", "chat_id": chat_id}
        await _safe_edit(
            q,
            "📦 <b>BAN STICKER PACK</b>\n\n"
            "Send any of the following below:\n"
            "• <b>Pack Link:</b> <code>t.me/addstickers/PackName</code>\n"
            "• <b>Pack Name:</b> <code>PackName</code>\n"
            "• Or simply send <b>any sticker</b> from that pack!",
            InlineKeyboardMarkup([[_sbtn("❌ Cancel", f"{PREFIX}{chat_id}:ls:p:0", "danger")]]),
        )
        raise ApplicationHandlerStop

    if act == "add_single":
        await q.answer()
        context.user_data["stban_input"] = {"kind": "single", "chat_id": chat_id}
        await _safe_edit(
            q,
            "🎯 <b>BAN SINGLE STICKER</b>\n\n"
            "Send the exact <b>single sticker</b> here — only that specific sticker will be banned (not the entire pack).\n"
            "<i>Tip: In any group or DM, you can also reply to a sticker with</i> <code>/addstickerban</code>!",
            InlineKeyboardMarkup([[_sbtn("❌ Cancel", f"{PREFIX}{chat_id}:ls:s:0", "danger")]]),
        )
        raise ApplicationHandlerStop

    if act == "add_emoji":
        await q.answer()
        context.user_data["stban_input"] = {"kind": "emoji", "chat_id": chat_id}
        await _safe_edit(
            q,
            "😀 <b>BAN STICKER EMOJI</b>\n\n"
            "Send any <b>emoji(s)</b> (e.g. <code>😂 🔥 💀</code>) or send a <b>sticker</b> — "
            "all stickers matching those emojis will be auto-deleted!",
            InlineKeyboardMarkup([[_sbtn("❌ Cancel", f"{PREFIX}{chat_id}:ls:e:0", "danger")]]),
        )
        raise ApplicationHandlerStop

    # Paginated View / Remove (`list` legacy + `ls:<tab>:<page>`)
    if act in ("list", "ls"):
        tab = parts[3] if len(parts) >= 4 else "a"
        pg = int(parts[4]) if len(parts) >= 5 and parts[4].isdigit() else 0
        await q.answer()
        txt, kb = _render_list(chat_id, tab=tab, page=pg)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    # Preview Single Sticker (`vs:<idx>`)
    if act == "vs" and len(parts) >= 4 and parts[3].isdigit():
        idx = int(parts[3])
        cfg = get_sticker_ban_cfg(chat_id)
        singles = list(cfg["singles"])
        meta = dict(cfg.get("single_meta") or {})
        if 0 <= idx < len(singles):
            uid = singles[idx]
            fid = str((meta.get(uid) or {}).get("file_id") or "").strip()
            if fid and q.message:
                try:
                    await context.bot.send_sticker(chat_id=q.message.chat_id, sticker=fid)
                    await q.answer(f"👁️ Previewing Single #{idx + 1}")
                except Exception as exc:
                    await q.answer(f"Preview unavailable: {str(exc)[:80]}", show_alert=True)
            else:
                await q.answer("Preview file_id not stored for this legacy sticker yet.", show_alert=True)
        else:
            await q.answer("Sticker not found.", show_alert=True)
        raise ApplicationHandlerStop

    # Remove Pack (`rm_pack` legacy + `rmp:<idx>:<tab>:<page>`)
    if act in ("rm_pack", "rmp") and len(parts) >= 4 and parts[3].isdigit():
        idx = int(parts[3])
        tab = parts[4] if len(parts) >= 5 else "a"
        pg = int(parts[5]) if len(parts) >= 6 and parts[5].isdigit() else 0
        cfg = get_sticker_ban_cfg(chat_id)
        packs = list(cfg["packs"])
        if 0 <= idx < len(packs):
            removed = packs.pop(idx)
            update_sticker_ban_cfg(chat_id, packs=packs)
            await q.answer(f"Removed pack: {removed}")
        else:
            await q.answer()
        txt, kb = _render_list(chat_id, tab=tab, page=pg)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    # Remove Individual Single Sticker (`rms:<idx>:<tab>:<page>`)
    if act == "rms" and len(parts) >= 4 and parts[3].isdigit():
        idx = int(parts[3])
        tab = parts[4] if len(parts) >= 5 else "s"
        pg = int(parts[5]) if len(parts) >= 6 and parts[5].isdigit() else 0
        cfg = get_sticker_ban_cfg(chat_id)
        singles = list(cfg["singles"])
        meta = dict(cfg.get("single_meta") or {})
        if 0 <= idx < len(singles):
            removed = singles.pop(idx)
            meta.pop(removed, None)
            update_sticker_ban_cfg(chat_id, singles=singles, single_meta=meta)
            await q.answer(f"Removed single sticker #{idx + 1}")
        else:
            await q.answer()
        txt, kb = _render_list(chat_id, tab=tab, page=pg)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    # Remove Emoji (`rm_emoji` legacy + `rme:<idx>:<tab>:<page>`)
    if act in ("rm_emoji", "rme") and len(parts) >= 4 and parts[3].isdigit():
        idx = int(parts[3])
        tab = parts[4] if len(parts) >= 5 else "a"
        pg = int(parts[5]) if len(parts) >= 6 and parts[5].isdigit() else 0
        cfg = get_sticker_ban_cfg(chat_id)
        emojis = list(cfg["emojis"])
        if 0 <= idx < len(emojis):
            removed = emojis.pop(idx)
            update_sticker_ban_cfg(chat_id, emojis=emojis)
            await q.answer(f"Removed emoji: {removed}")
        else:
            await q.answer()
        txt, kb = _render_list(chat_id, tab=tab, page=pg)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "clr_singles":
        update_sticker_ban_cfg(chat_id, singles=[], single_meta={})
        await q.answer("Cleared all banned single stickers.")
        txt, kb = _render_list(chat_id, tab="a", page=0)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "clr_all":
        update_sticker_ban_cfg(chat_id, packs=[], singles=[], emojis=[], single_meta={})
        await q.answer("Cleared all banned sticker rules.")
        txt, kb = _render_list(chat_id, tab="a", page=0)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop


async def _stban_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    if not user or (not _elisha_is_owner(user.id)) or not msg:
        return
    pending = context.user_data.get("stban_input")
    if not isinstance(pending, dict):
        return

    kind = pending.get("kind")
    chat_id = int(pending.get("chat_id", 0))
    cfg = get_sticker_ban_cfg(chat_id)

    if kind == "pack":
        added: list[str] = []
        if msg.sticker:
            if msg.sticker.set_name:
                added = [msg.sticker.set_name.strip().lower()]
            else:
                await msg.reply_text("❌ This sticker has no pack name. Use Single Sticker ban instead.")
                raise ApplicationHandlerStop
        elif msg.text:
            added = _extract_pack_names(msg.text)
        if not added:
            await msg.reply_text(
                "❌ Please send a valid pack link (<code>t.me/addstickers/PackName</code>) or a sticker from that pack.",
                parse_mode="HTML",
            )
            raise ApplicationHandlerStop
        packs = sorted(set(cfg["packs"]) | set(added))
        update_sticker_ban_cfg(chat_id, enabled=True, packs=packs)
        context.user_data.pop("stban_input", None)
        txt, kb = _render_list(chat_id, tab="p", page=0)
        await msg.reply_text(
            f"✅ <b>Banned Sticker Pack(s):</b> {', '.join(f'<code>{html.escape(p)}</code>' for p in added)}\n\n" + txt,
            reply_markup=kb,
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop

    if kind == "single":
        if msg.sticker:
            ids_to_add = set()
            if msg.sticker.file_unique_id:
                ids_to_add.add(msg.sticker.file_unique_id.strip())
            if getattr(msg.sticker, "custom_emoji_id", None):
                ids_to_add.add(f"ce:{str(msg.sticker.custom_emoji_id).strip()}")
            singles = sorted(set(cfg["singles"]) | ids_to_add)
            meta = _record_single_sticker_meta(chat_id, msg.sticker, sync_now=False)
            update_sticker_ban_cfg(chat_id, enabled=True, singles=singles, single_meta=meta)
            context.user_data.pop("stban_input", None)
            txt, kb = _render_list(chat_id, tab="s", page=0)
            await msg.reply_text("✅ <b>Single Sticker Banned &amp; Synced!</b>\n\n" + txt, reply_markup=kb, parse_mode="HTML")
            raise ApplicationHandlerStop
        elif msg.text and any(k in msg.text.lower() for k in ("addstickers/", "addemoji/", "stickers/")):
            added = _extract_pack_names(msg.text)
            if added:
                packs = sorted(set(cfg["packs"]) | set(added))
                update_sticker_ban_cfg(chat_id, enabled=True, packs=packs)
                context.user_data.pop("stban_input", None)
                txt, kb = _render_list(chat_id, tab="p", page=0)
                await msg.reply_text(
                    f"✅ <b>Sticker Pack Banned:</b> <code>{html.escape(added[0])}</code>\n\n" + txt,
                    reply_markup=kb,
                    parse_mode="HTML",
                )
                raise ApplicationHandlerStop
        await msg.reply_text("❌ Please send the exact single sticker you want to ban.")
        raise ApplicationHandlerStop

    if kind == "emoji":
        added_em: list[str] = []
        if msg.sticker and msg.sticker.emoji:
            added_em = _extract_emojis(msg.sticker.emoji)
        elif msg.text:
            added_em = _extract_emojis(msg.text)
        if not added_em:
            await msg.reply_text("❌ Please send an emoji (e.g. <code>😂 🔥</code>) or a sticker.", parse_mode="HTML")
            raise ApplicationHandlerStop
        emojis = sorted(set(cfg["emojis"]) | set(added_em))
        update_sticker_ban_cfg(chat_id, enabled=True, emojis=emojis)
        context.user_data.pop("stban_input", None)
        txt, kb = _render_list(chat_id, tab="e", page=0)
        await msg.reply_text(
            f"✅ <b>Banned Sticker Emoji(s):</b> {' '.join(html.escape(e) for e in added_em)}\n\n" + txt,
            reply_markup=kb,
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop


# ==============================================================================
# OWNER-ONLY REPLY COMMANDS: /addstickerban & /delstickerban (CASE-INSENSITIVE)
# ==============================================================================
async def _cmd_addstickerban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Owner-only `/addstickerban` (reply to sticker = single ban; `pack` = pack ban; `emoji` = emoji ban)."""
    user = update.effective_user
    msg = update.effective_message
    chat = update.effective_chat
    if not user or not msg or not chat:
        return
    # Strictly Owner-Only — completely silent on non-owners!
    if not _elisha_is_owner(user.id):
        raise ApplicationHandlerStop

    cid = int(chat.id)
    cfg = get_sticker_ban_cfg(cid)
    raw_parts = (msg.text or "").split(maxsplit=1)
    arg = raw_parts[1].strip() if len(raw_parts) > 1 else ""
    arg_low = arg.lower()

    rep = msg.reply_to_message
    st = getattr(rep, "sticker", None) if rep else None

    if st is not None:
        # Mode 1: `/addstickerban pack` -> ban entire pack of replied sticker
        if arg_low in ("pack", "set", "all"):
            sname = str(getattr(st, "set_name", "") or "").strip().lower()
            if not sname:
                await msg.reply_text("❌ Is sticker ka koi pack name nahi hai — bina `pack` likhe single sticker ban karo.")
                raise ApplicationHandlerStop
            packs = sorted(set(cfg["packs"]) | {sname})
            update_sticker_ban_cfg(cid, enabled=True, packs=packs)
            # Delete replied sticker if in group & non-owner sent it
            if chat.type in ("group", "supergroup") and rep and rep.from_user and not _elisha_is_owner(rep.from_user.id):
                with contextlib.suppress(Exception):
                    await rep.delete()
            kb = InlineKeyboardMarkup([[_sbtn(f"📋 View / Remove ({len(packs) + len(cfg['singles']) + len(cfg['emojis'])})", f"{PREFIX}{cid}:ls:p:0", "primary")]])
            await msg.reply_text(
                f"🚫 <b>Sticker Pack Banned!</b>\n"
                f"• <b>Pack:</b> <code>{html.escape(sname)}</code>\n"
                f"• <b>Total Packs:</b> <code>{len(packs)}</code>  ·  <b>Status:</b> 🟢 ON",
                parse_mode="HTML",
                reply_markup=kb,
            )
            raise ApplicationHandlerStop

        # Mode 2: `/addstickerban emoji` -> ban emoji of replied sticker
        if arg_low == "emoji":
            em_list = _extract_emojis(str(getattr(st, "emoji", "") or ""))
            if not em_list:
                await msg.reply_text("❌ Is sticker par koi emoji attached nahi hai.")
                raise ApplicationHandlerStop
            emojis = sorted(set(cfg["emojis"]) | set(em_list))
            update_sticker_ban_cfg(cid, enabled=True, emojis=emojis)
            kb = InlineKeyboardMarkup([[_sbtn(f"📋 View / Remove ({len(cfg['packs']) + len(cfg['singles']) + len(emojis)})", f"{PREFIX}{cid}:ls:e:0", "primary")]])
            await msg.reply_text(
                f"🚫 <b>Sticker Emoji Banned!</b>\n"
                f"• <b>Emoji:</b> {' '.join(html.escape(e) for e in em_list)}\n"
                f"• <b>Total Emojis:</b> <code>{len(emojis)}</code>  ·  <b>Status:</b> 🟢 ON",
                parse_mode="HTML",
                reply_markup=kb,
            )
            raise ApplicationHandlerStop

        # Mode 3 (Default): `/addstickerban` -> ban exact single sticker + save metadata!
        ids_to_add: set[str] = set()
        if getattr(st, "file_unique_id", None):
            ids_to_add.add(str(st.file_unique_id).strip())
        if getattr(st, "custom_emoji_id", None):
            ids_to_add.add(f"ce:{str(st.custom_emoji_id).strip()}")
        if not ids_to_add:
            await msg.reply_text("❌ Sticker ID read nahi ho paya.")
            raise ApplicationHandlerStop

        singles = sorted(set(cfg["singles"]) | ids_to_add)
        meta = _record_single_sticker_meta(cid, st, sync_now=False)
        update_sticker_ban_cfg(cid, enabled=True, singles=singles, single_meta=meta)

        if chat.type in ("group", "supergroup") and rep and rep.from_user and not _elisha_is_owner(rep.from_user.id):
            with contextlib.suppress(Exception):
                await rep.delete()

        em_disp = str(getattr(st, "emoji", "") or "🎯")
        sn_disp = str(getattr(st, "set_name", "") or "none")
        tot_n = len(cfg["packs"]) + len(singles) + len(cfg["emojis"])
        kb = InlineKeyboardMarkup([[
            _sbtn(f"📋 View / Remove ({tot_n})", f"{PREFIX}{cid}:ls:s:0", "primary"),
        ]])
        await msg.reply_text(
            f"🚫 <b>Single Sticker Added to Ban List!</b>\n"
            f"• <b>Sticker:</b> {html.escape(em_disp)}  ·  <b>Pack:</b> <code>{html.escape(sn_disp)}</code>\n"
            f"• <b>ID:</b> <code>{html.escape(next(iter(ids_to_add)))}</code>\n"
            f"• <b>Total Single Stickers:</b> <code>{len(singles)}</code>  ·  <b>Status:</b> 🟢 ON\n"
            f"<i>Poora pack ban karna ho toh reply karke</i> <code>/addstickerban pack</code> <i>bhejo.</i>",
            parse_mode="HTML",
            reply_markup=kb,
        )
        raise ApplicationHandlerStop

    # No sticker replied — check text arguments (pack link/name or emojis)
    if arg:
        pack_hits = _extract_pack_names(arg)
        if pack_hits:
            packs = sorted(set(cfg["packs"]) | set(pack_hits))
            update_sticker_ban_cfg(cid, enabled=True, packs=packs)
            kb = InlineKeyboardMarkup([[_sbtn(f"📋 View / Remove ({len(packs) + len(cfg['singles']) + len(cfg['emojis'])})", f"{PREFIX}{cid}:ls:p:0", "primary")]])
            await msg.reply_text(
                f"🚫 <b>Sticker Pack(s) Banned:</b> {', '.join(f'<code>{html.escape(p)}</code>' for p in pack_hits)}\n"
                f"• <b>Total Packs:</b> <code>{len(packs)}</code>  ·  <b>Status:</b> 🟢 ON",
                parse_mode="HTML",
                reply_markup=kb,
            )
            raise ApplicationHandlerStop

        em_hits = _extract_emojis(arg)
        if em_hits:
            emojis = sorted(set(cfg["emojis"]) | set(em_hits))
            update_sticker_ban_cfg(cid, enabled=True, emojis=emojis)
            kb = InlineKeyboardMarkup([[_sbtn(f"📋 View / Remove ({len(cfg['packs']) + len(cfg['singles']) + len(emojis)})", f"{PREFIX}{cid}:ls:e:0", "primary")]])
            await msg.reply_text(
                f"🚫 <b>Sticker Emoji(s) Banned:</b> {' '.join(html.escape(e) for e in em_hits)}\n"
                f"• <b>Total Emojis:</b> <code>{len(emojis)}</code>  ·  <b>Status:</b> 🟢 ON",
                parse_mode="HTML",
                reply_markup=kb,
            )
            raise ApplicationHandlerStop

    # Usage help + 1-tap list button
    tot_n = len(cfg["packs"]) + len(cfg["singles"]) + len(cfg["emojis"])
    kb = InlineKeyboardMarkup([[_sbtn(f"📋 View / Remove ({tot_n})", f"{PREFIX}{cid}:ls:a:0", "primary")]])
    await msg.reply_text(
        "🚫 <b>/addstickerban Usage</b>\n"
        "• Sticker par <b>Reply</b> karke <code>/addstickerban</code> → Single Sticker Ban\n"
        "• Sticker par <b>Reply</b> karke <code>/addstickerban pack</code> → Full Pack Ban\n"
        "• Sticker par <b>Reply</b> karke <code>/addstickerban emoji</code> → Sticker Emoji Ban\n"
        "• Direct: <code>/addstickerban PackName</code> ya <code>/addstickerban 😂 🔥</code>",
        parse_mode="HTML",
        reply_markup=kb,
    )
    raise ApplicationHandlerStop


async def _cmd_delstickerban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Owner-only `/delstickerban` / `/Delstickerban` (reply to sticker = unban single/pack; or pass pack/ID/emoji)."""
    user = update.effective_user
    msg = update.effective_message
    chat = update.effective_chat
    if not user or not msg or not chat:
        return
    # Strictly Owner-Only — completely silent on non-owners!
    if not _elisha_is_owner(user.id):
        raise ApplicationHandlerStop

    cid = int(chat.id)
    cfg = get_sticker_ban_cfg(cid)
    raw_parts = (msg.text or "").split(maxsplit=1)
    arg = raw_parts[1].strip() if len(raw_parts) > 1 else ""
    arg_low = arg.lower()

    rep = msg.reply_to_message
    st = getattr(rep, "sticker", None) if rep else None

    if st is not None:
        packs = list(cfg["packs"])
        singles = list(cfg["singles"])
        emojis = list(cfg["emojis"])
        meta = dict(cfg.get("single_meta") or {})
        removed_notes: list[str] = []

        fuid = str(getattr(st, "file_unique_id", "") or "").strip()
        ceid = str(getattr(st, "custom_emoji_id", "") or "").strip()
        sname = str(getattr(st, "set_name", "") or "").strip().lower()
        st_ems = _extract_emojis(str(getattr(st, "emoji", "") or ""))

        want_single = arg_low in ("", "single", "all")
        want_pack = arg_low in ("pack", "set", "all")
        want_emoji = arg_low in ("emoji", "all")

        # Remove single sticker ID if present
        if want_single:
            for cand in ([fuid] if fuid else []) + ([f"ce:{ceid}", ceid] if ceid else []):
                if cand in singles:
                    singles.remove(cand)
                    meta.pop(cand, None)
                    removed_notes.append(f"Single Sticker (<code>{html.escape(cand)}</code>)")

        # Remove pack if explicitly requested OR if single wasn't banned and pack was banned
        if (want_pack or not removed_notes) and sname and sname in packs:
            packs.remove(sname)
            removed_notes.append(f"Sticker Pack (<code>{html.escape(sname)}</code>)")

        # Remove emoji if requested OR nothing else matched and its emoji was banned
        if (want_emoji or not removed_notes) and st_ems:
            target_norms = {_normalize_emoji_token(e) for e in st_ems}
            kept_em = []
            for e in emojis:
                if _normalize_emoji_token(e) in target_norms:
                    removed_notes.append(f"Sticker Emoji ({html.escape(e)})")
                else:
                    kept_em.append(e)
            emojis = kept_em

        if not removed_notes:
            await msg.reply_text("ℹ️ Yeh sticker / pack / emoji ban list mein nahi hai.")
            raise ApplicationHandlerStop

        update_sticker_ban_cfg(cid, packs=packs, singles=singles, emojis=emojis, single_meta=meta)
        tot_n = len(packs) + len(singles) + len(emojis)
        kb = InlineKeyboardMarkup([[_sbtn(f"📋 View / Remove ({tot_n})", f"{PREFIX}{cid}:ls:a:0", "primary")]])
        await msg.reply_text(
            "✅ <b>Removed from Sticker Ban List!</b>\n"
            + "\n".join(f"• {n}" for n in removed_notes)
            + f"\n\n📦 Packs: <code>{len(packs)}</code> · 🎯 Singles: <code>{len(singles)}</code> · 😀 Emojis: <code>{len(emojis)}</code>",
            parse_mode="HTML",
            reply_markup=kb,
        )
        raise ApplicationHandlerStop

    # Without reply: remove by pack name/link, single ID / `#index`, or emoji
    if arg:
        packs = list(cfg["packs"])
        singles = list(cfg["singles"])
        emojis = list(cfg["emojis"])
        meta = dict(cfg.get("single_meta") or {})
        removed_notes = []

        # Check `#N` single index (e.g. `/delstickerban #3`)
        m_idx = re.fullmatch(r"#(\d+)", arg)
        if m_idx:
            n = int(m_idx.group(1)) - 1
            if 0 <= n < len(singles):
                rem = singles.pop(n)
                meta.pop(rem, None)
                removed_notes.append(f"Single Sticker #{n + 1} (<code>{html.escape(rem)}</code>)")

        # Check exact single ID match
        if not removed_notes and arg in singles:
            singles.remove(arg)
            meta.pop(arg, None)
            removed_notes.append(f"Single Sticker (<code>{html.escape(arg)}</code>)")

        # Check pack name/link
        if not removed_notes:
            for pname in _extract_pack_names(arg):
                if pname in packs:
                    packs.remove(pname)
                    removed_notes.append(f"Sticker Pack (<code>{html.escape(pname)}</code>)")

        # Check emoji
        if not removed_notes:
            ems = _extract_emojis(arg)
            if ems:
                tnorms = {_normalize_emoji_token(e) for e in ems}
                kept = []
                for e in emojis:
                    if _normalize_emoji_token(e) in tnorms:
                        removed_notes.append(f"Sticker Emoji ({html.escape(e)})")
                    else:
                        kept.append(e)
                emojis = kept

        if removed_notes:
            update_sticker_ban_cfg(cid, packs=packs, singles=singles, emojis=emojis, single_meta=meta)
            tot_n = len(packs) + len(singles) + len(emojis)
            kb = InlineKeyboardMarkup([[_sbtn(f"📋 View / Remove ({tot_n})", f"{PREFIX}{cid}:ls:a:0", "primary")]])
            await msg.reply_text(
                "✅ <b>Removed from Sticker Ban List!</b>\n" + "\n".join(f"• {n}" for n in removed_notes),
                parse_mode="HTML",
                reply_markup=kb,
            )
            raise ApplicationHandlerStop

        await msg.reply_text(f"ℹ️ <code>{html.escape(arg)}</code> ban list mein nahi mila.", parse_mode="HTML")
        raise ApplicationHandlerStop

    # No reply & no arg -> open the full View/Remove list directly!
    txt, kb = _render_list(cid, tab="a", page=0)
    await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb)
    raise ApplicationHandlerStop


async def refresh_sticker_ban_cache(bot=None) -> None:
    global _CACHE_LOADED, _GLOBAL_CFG
    raw = _load_store()
    master = _pick_master_cfg(raw)
    _GLOBAL_CFG = dict(master)
    new_cache: dict[int, dict[str, Any]] = {}
    for k in raw.keys():
        try:
            gid = int(k)
            if gid < 0:
                new_cache[gid] = dict(master)
        except Exception:
            continue
    _CACHE.clear()
    _CACHE.update(new_cache)
    _CACHE_LOADED = True

    if bot is None or not master.get("enabled"):
        return

    for chat_id in list(new_cache.keys()):
        await _scan_group_roles(bot, chat_id, force=False)


async def _sticker_ban_worker(application) -> None:
    while True:
        await asyncio.sleep(20.0)
        try:
            await refresh_sticker_ban_cache(application.bot)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass


async def start_sticker_ban_worker(application) -> None:
    existing = application.bot_data.get("sticker_ban_worker")
    if existing is not None and not existing.done():
        return
    await refresh_sticker_ban_cache(application.bot)
    application.bot_data["sticker_ban_worker"] = asyncio.create_task(
        _sticker_ban_worker(application),
        name="sticker-ban-cache-worker",
    )


async def _delete_sticker_task(bot, chat_id: int, message_id: int) -> None:
    cid = int(chat_id)
    mid = int(message_id)
    async with _DEL_SEM:
        try:
            await bot.delete_message(chat_id=cid, message_id=mid)
            _DELETED_TOTAL[cid] = _DELETED_TOTAL.get(cid, 0) + 1
            if cid in _LAST_DIAG:
                _LAST_DIAG[cid]["result"] = f"🗑️ DELETED ({_LAST_DIAG[cid].get('match_reason', 'matched')})"
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            err_s = f"{type(exc).__name__}: {str(exc)[:100]}"
            if "message to delete not found" not in err_s.lower():
                if cid in _LAST_DIAG:
                    _LAST_DIAG[cid]["result"] = f"⚠️ Delete Failed: {err_s}"
                print(f"STBAN_DEL_FAILED chat={cid} msg={mid} err={err_s}", flush=True)


def _match_banned_sticker(st, cfg: dict[str, Any]) -> str:
    fuid = str(getattr(st, "file_unique_id", "") or "").strip()
    ceid = str(getattr(st, "custom_emoji_id", "") or "").strip()
    sname = str(getattr(st, "set_name", "") or "").strip().lower()
    st_em = str(getattr(st, "emoji", "") or "").strip()

    singles = set(cfg.get("singles") or ())
    if fuid and fuid in singles:
        return f"single:{fuid[:12]}"
    if ceid and (f"ce:{ceid}" in singles or ceid in singles):
        return f"custom_emoji:{ceid[:12]}"

    packs = set(cfg.get("packs") or ())
    if sname and sname in packs:
        return f"pack:{sname}"

    if st_em and cfg.get("emojis"):
        banned_norms = {_normalize_emoji_token(e) for e in cfg["emojis"]}
        banned_norms.discard("")
        for tok in _extract_emojis(st_em):
            if _normalize_emoji_token(tok) in banned_norms:
                return f"emoji:{tok}"

    return ""


async def _sticker_ban_guard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    global _GLOBAL_STICKERS_SEEN, _LAST_GLOBAL_DIAG

    msg = update.effective_message
    chat = update.effective_chat
    if msg is None or msg.sticker is None or chat is None or chat.type not in ("group", "supergroup"):
        return

    if not _CACHE_LOADED:
        _ensure_cache()

    cid = int(chat.id)
    ctitle = str(getattr(chat, "title", "") or cid)
    cfg = _GLOBAL_CFG or _CACHE.get(cid)
    if not cfg and _CACHE:
        cfg = next(iter(_CACHE.values()))

    st = msg.sticker
    user = msg.from_user
    uid_int = int(user.id) if user is not None else 0
    own_bot_id = int(getattr(getattr(context, "bot", None), "id", 0) or 0)

    if uid_int and uid_int == own_bot_id:
        return

    _GLOBAL_STICKERS_SEEN += 1

    # Auto-enrich legacy single_meta whenever a banned single sticker is seen (zero latency: only when missing!)
    if cfg and cfg.get("singles"):
        fuid = str(getattr(st, "file_unique_id", "") or "").strip()
        if fuid and fuid in cfg["singles"] and not (cfg.get("single_meta") or {}).get(fuid, {}).get("file_id"):
            with contextlib.suppress(Exception):
                _record_single_sticker_meta(cid, st, sync_now=True)

    def _record_diag(role: str, result: str, match_reason: str = "") -> None:
        global _LAST_GLOBAL_DIAG
        entry = {
            "time": _now_ist_time(),
            "chat_id": cid,
            "chat_title": ctitle,
            "sender_id": uid_int,
            "sender_role": role,
            "set_name": getattr(st, "set_name", None) or "",
            "uid": getattr(st, "file_unique_id", None) or "",
            "emoji": getattr(st, "emoji", None) or "",
            "result": result,
            "match_reason": match_reason,
        }
        _LAST_DIAG[cid] = entry
        _LAST_GLOBAL_DIAG = entry

    if not cfg or not cfg.get("enabled"):
        _record_diag("member", "Skipped: Sticker Ban Status is OFF")
        return

    if cid not in _ADMIN_IDS:
        await _scan_group_roles(context.bot, cid, force=True)

    if _elisha_is_owner(uid_int):
        _record_diag("bot_owner", "Exempt: Bot Owner is always protected (test with a member account)")
        return
    if uid_int and uid_int == _CREATOR_IDS.get(cid):
        _record_diag("group_creator", "Exempt: Group Creator is always protected")
        return

    if uid_int:
        try:
            from app.services.approved_members import is_approved_member as _is_appr_sb_v96
            if await _is_appr_sb_v96(cid, uid_int):
                _record_diag("approved", "Exempt: /approve member is protected")
                return
        except Exception:
            pass

    is_admin_sender = bool(msg.sender_chat is not None or (uid_int and uid_int in _ADMIN_IDS.get(cid, ())))
    role_lbl = "admin" if is_admin_sender else ("bot" if (user is not None and user.is_bot) else "member")

    if cfg.get("except_admin") and is_admin_sender:
        _record_diag("admin", "Exempt: Sender is Admin & Except Admin is ON")
        return

    match_reason = _match_banned_sticker(st, cfg)
    if not match_reason:
        _record_diag(role_lbl, "Allowed: Not in banned packs/singles/emojis")
        return

    _record_diag(role_lbl, f"Matched ({match_reason}) -> Deleting...", match_reason=match_reason)
    try:
        context.application.create_task(
            _delete_sticker_task(context.bot, cid, msg.message_id),
            update=update,
            name=f"stban-del-{cid}-{msg.message_id}",
        )
    except Exception:
        asyncio.create_task(_delete_sticker_task(context.bot, cid, msg.message_id))

    raise ApplicationHandlerStop


def _pick_free_group(application, preferred: int) -> int:
    existing = getattr(application, "handlers", {}) or {}
    g = int(preferred)
    while g in existing:
        g -= 1
    return g


def register_sticker_ban_manager(application) -> None:
    """Register Sticker Ban Pro v113.0 (Full Paginated List + /addstickerban & /delstickerban + Exclusive Guard)."""
    global _GUARD_GROUP, _UI_GROUP, _CMD_GROUP, _OLD_106_CONFLICTS
    existing = getattr(application, "handlers", {}) or {}
    _OLD_106_CONFLICTS = [
        getattr(getattr(h, "callback", None), "__name__", type(h).__name__)
        for h in (existing.get(-106) or [])
    ]

    ui_grp = _pick_free_group(application, preferred=-60)
    cmd_grp = _pick_free_group(application, preferred=-144)
    guard_grp = _pick_free_group(application, preferred=-195)
    _UI_GROUP = ui_grp
    _CMD_GROUP = cmd_grp
    _GUARD_GROUP = guard_grp

    # Owner-only Reply Commands (/addstickerban & /delstickerban — case-insensitive, silent to non-owners)
    application.add_handler(
        MessageHandler(
            filters.Regex(r"(?i)^/addstickerban(?:@\w+)?(?:\s|$)"),
            _cmd_addstickerban,
        ),
        group=cmd_grp,
    )
    application.add_handler(
        MessageHandler(
            filters.Regex(r"(?i)^/(?:delstickerban|removestickerban)(?:@\w+)?(?:\s|$)"),
            _cmd_delstickerban,
        ),
        group=cmd_grp,
    )

    application.add_handler(CallbackQueryHandler(_stban_callback, pattern=r"^stban:-?\d+:"), group=ui_grp)
    application.add_handler(
        MessageHandler(
            (filters.ChatType.PRIVATE | filters.ChatType.GROUPS)
            & (filters.TEXT | filters.Sticker.ALL)
            & ~filters.COMMAND
            & filters.User(_elisha_get_owner_ids()),
            _stban_input_handler,
        ),
        group=ui_grp,
    )
    application.add_handler(
        MessageHandler(filters.ChatType.GROUPS & filters.Sticker.ALL, _sticker_ban_guard),
        group=guard_grp,
    )
    print(
        f"✅ Sticker Ban Manager Pro v113.0 registered (guard={guard_grp}, cmd={cmd_grp}, ui={ui_grp}, /addstickerban, /delstickerban)",
        flush=True,
    )
