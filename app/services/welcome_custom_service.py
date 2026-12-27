"""Shared Welcome Message Studio service (storage, placeholders, media, buttons, sender)."""
from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

ROOT = Path(__file__).resolve().parents[2]
STORE_FILE = ROOT / "app" / "data" / "group_live_settings.json"
IST = ZoneInfo("Asia/Kolkata")


def _read_store() -> dict:
    try:
        if STORE_FILE.exists():
            data = json.loads(STORE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _write_store(data: dict) -> None:
    STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, STORE_FILE)


def get_welcome_cfg(group_id: int) -> dict[str, Any]:
    store = _read_store()
    g = store.get(str(group_id))
    if not isinstance(g, dict):
        g = {}
    return {
        "welcome_text": g.get("welcome_text") or "",
        "welcome_mode": g.get("welcome_mode") if g.get("welcome_mode") in ("always", "first_join") else "always",
        "welcome_delete_last": bool(g.get("welcome_delete_last", False)),
        "welcome_media": g.get("welcome_media") if isinstance(g.get("welcome_media"), dict) else None,
        "welcome_buttons_raw": g.get("welcome_buttons_raw") or "",
        "welcome_buttons": g.get("welcome_buttons") if isinstance(g.get("welcome_buttons"), list) else [],
        "welcome_thread_id": g.get("welcome_thread_id") or None,
        "welcome_last_msg_id": g.get("welcome_last_msg_id") or None,
        "rules_text": g.get("rules_text") or "1. Be respectful\n2. No spam or links\n3. Stay on topic",
    }


def update_welcome_cfg(group_id: int, **changes) -> dict[str, Any]:
    store = _read_store()
    gkey = str(group_id)
    cur = store.get(gkey)
    if not isinstance(cur, dict):
        cur = {}
    cur.update(changes)
    store[gkey] = cur
    _write_store(store)
    return get_welcome_cfg(group_id)


def render_welcome_placeholders(
    template: str,
    *,
    user,
    group_name: str,
    rules_text: str = "",
) -> str:
    if not template:
        return ""
    now = datetime.now(IST)
    uid = str(getattr(user, "id", ""))
    first = html.escape(str(getattr(user, "first_name", None) or "Member"))
    last = html.escape(str(getattr(user, "last_name", None) or ""))
    full = f"{first} {last}".strip()
    uname_raw = getattr(user, "username", None)
    uname = f"@{html.escape(uname_raw)}" if uname_raw else first
    lang = html.escape(str(getattr(user, "language_code", None) or "en"))
    mention = f'<a href="tg://user?id={uid}">{first}</a>'
    gname = html.escape(str(group_name or "Group"))
    rules = html.escape(str(rules_text or "No rules set."))

    replacements = {
        "id": uid,
        "name": first,
        "first_name": first,
        "surname": last,
        "last_name": last,
        "namesurname": full,
        "fullname": full,
        "lang": lang,
        "date": now.strftime("%d/%m/%Y"),
        "time": now.strftime("%I:%M %p"),
        "weekday": now.strftime("%A"),
        "mention": mention,
        "username": uname,
        "groupname": gname,
        "chatname": gname,
        "rules": rules,
    }
    return re.sub(
        r"\{([a-zA-Z_]+)\}",
        lambda m: replacements.get(m.group(1).lower(), m.group(0)),
        template,
    )



def parse_buttons_spec(raw: str) -> list[list[dict[str, str]]]:
    """Flexible button parser for Welcome & Leave messages.
    Supports:
    - Title - t.me/Link   (spaces around - optional)
    - Title | t.me/Link
    - Title https://...   or  Title t.me/...  or  Title @channel
    - Same row: &&  or  ||
    - Special: Title - popup: Text   |   Title - alert: Text
    """
    rows: list[list[dict[str, str]]] = []
    for line in (raw or "").splitlines():
        line = line.strip()
        if not line:
            continue
        row_items: list[dict[str, str]] = []
        for chunk in re.split(r"\s*(?:&&|\|\|)\s*", line):
            chunk = chunk.strip()
            if not chunk:
                continue
            title = ""
            target = ""
            m = re.split(r"\s*(?:[-–—]|\|)\s*", chunk, maxsplit=1)
            if len(m) == 2 and m[0].strip() and m[1].strip():
                title, target = m[0].strip(), m[1].strip()
            else:
                m_url = re.search(
                    r"\s+((?:https?://|tg://|t\.me/|telegram\.me/|www\.|@)[\S]+)$",
                    chunk,
                    flags=re.I,
                )
                if m_url:
                    title = chunk[: m_url.start()].strip()
                    target = m_url.group(1).strip()

            title = title[:60]
            if not title or not target:
                continue

            low = target.lower()
            if low.startswith("popup:"):
                row_items.append({"type": "popup", "text": title, "value": target[6:].strip()[:190]})
            elif low.startswith("alert:"):
                row_items.append({"type": "alert", "text": title, "value": target[6:].strip()[:190]})
            else:
                url = target
                if url.startswith("@") and len(url) > 1:
                    url = "https://t.me/" + url[1:]
                elif not re.match(r"^(?:https?://|tg://)", url, flags=re.I):
                    url = "https://" + url
                row_items.append({"type": "url", "text": title, "value": url})
        if row_items:
            rows.append(row_items)
    return rows



def build_welcome_keyboard(group_id: int, buttons: list[list[dict[str, str]]]) -> InlineKeyboardMarkup | None:
    if not buttons:
        return None
    kb_rows: list[list[InlineKeyboardButton]] = []
    for r_idx, row in enumerate(buttons):
        kb_row: list[InlineKeyboardButton] = []
        for c_idx, btn in enumerate(row):
            btype = btn.get("type") or "url"
            raw_txt = str(btn.get("text") or "Button")
            em = str(btn.get("emoji") or "").strip()
            ceid = str(btn.get("icon_custom_emoji_id") or "").strip()
            btext = raw_txt if ceid else (f"{em} {raw_txt}" if (em and not raw_txt.startswith(em)) else raw_txt)
            bval = str(btn.get("value") or "").strip()
            kw: dict[str, Any] = {"text": btext[:64]}
            if btype in ("url", "web_app") and bval:
                kw["url"] = bval
            elif btype in ("popup", "alert"):
                kw["callback_data"] = f"wbtn:{group_id}:{r_idx}:{c_idx}"
            elif btype == "copy" and bval:
                try:
                    from telegram import CopyTextButton as _CTB
                    kw["copy_text"] = _CTB(text=bval[:256])
                except Exception:
                    kw["callback_data"] = f"wbtn:{group_id}:{r_idx}:{c_idx}"
            else:
                continue
            if btn.get("style") in ("primary", "success", "danger"):
                kw["style"] = btn["style"]
            if ceid and ceid.isdigit():
                kw["icon_custom_emoji_id"] = ceid
            try:
                kb_row.append(InlineKeyboardButton(**kw))
            except TypeError:
                kw.pop("icon_custom_emoji_id", None)
                kw.pop("style", None)
                kb_row.append(InlineKeyboardButton(**kw))
        if kb_row:
            kb_rows.append(kb_row)
    return InlineKeyboardMarkup(kb_rows) if kb_rows else None


async def send_rendered_welcome(
    bot,
    *,
    target_chat_id: int,
    source_group_id: int,
    user,
    group_name: str,
    thread_id: int | None = None,
    fallback_text: str | None = None,
):
    """Send welcome message (text / media + caption / inline buttons) and return sent Message."""
    cfg = get_welcome_cfg(source_group_id)
    media = cfg.get("welcome_media")
    raw_text = cfg.get("welcome_text") or ""
    rendered_text = (
        render_welcome_placeholders(raw_text, user=user, group_name=group_name, rules_text=cfg.get("rules_text", ""))
        if raw_text
        else (fallback_text or "")
    )
    markup = build_welcome_keyboard(source_group_id, cfg.get("welcome_buttons") or [])
    try:
        from app.services.easy_buttons_pro import is_group_preview_enabled, make_group_readonly_preview_button
        if is_group_preview_enabled("welcome_msg", source_group_id):
            _wrows = [list(r) for r in markup.inline_keyboard] if markup else []
            _wrows.append([make_group_readonly_preview_button("welcome_msg", source_group_id)])
            markup = InlineKeyboardMarkup(_wrows)
    except Exception:
        pass
    kwargs: dict[str, Any] = {"chat_id": target_chat_id}
    if thread_id:
        kwargs["message_thread_id"] = int(thread_id)
    if markup:
        kwargs["reply_markup"] = markup

    try:
        from app.services.easy_buttons_pro import capture_live_group_card
        _w_fid = str(media.get("file_id") or "") if isinstance(media, dict) and media.get("type") in ("photo", "animation") else ""
        capture_live_group_card("welcome_msg", chat_id=source_group_id, text=rendered_text, media_file_id=_w_fid, reply_markup=markup, meta_vars={"group_name": group_name})
    except Exception:
        pass
    if media and media.get("file_id") and media.get("type"):
        mtype = media["type"]
        fid = media["file_id"]
        cap = rendered_text or (
            render_welcome_placeholders(media.get("caption", ""), user=user, group_name=group_name, rules_text=cfg.get("rules_text", ""))
            if media.get("caption")
            else None
        )
        if mtype == "photo":
            return await bot.send_photo(photo=fid, caption=cap, parse_mode="HTML" if cap else None, **kwargs)
        if mtype == "video":
            return await bot.send_video(video=fid, caption=cap, parse_mode="HTML" if cap else None, **kwargs)
        if mtype == "animation":
            return await bot.send_animation(animation=fid, caption=cap, parse_mode="HTML" if cap else None, **kwargs)
        if mtype == "document":
            return await bot.send_document(document=fid, caption=cap, parse_mode="HTML" if cap else None, **kwargs)
        if mtype == "sticker":
            sent = await bot.send_sticker(sticker=fid, **kwargs)
            if rendered_text:
                await bot.send_message(
                    chat_id=target_chat_id,
                    text=rendered_text,
                    parse_mode="HTML",
                    message_thread_id=int(thread_id) if thread_id else None,
                    reply_markup=markup,
                )
            return sent

    if not rendered_text:
        return None
    return await bot.send_message(text=rendered_text, parse_mode="HTML", **kwargs)


# ==============================================================================
# LEAVE MESSAGE STUDIO (mirrors Welcome Message Studio)
# ==============================================================================
def get_leave_cfg(group_id: int) -> dict[str, Any]:
    store = _read_store()
    g = store.get(str(group_id))
    if not isinstance(g, dict):
        g = {}
    return {
        "leave_enabled": bool(g.get("leave_enabled", False)),
        "leave_text": g.get("leave_text") or "",
        "leave_delete_last": bool(g.get("leave_delete_last", False)),
        "leave_media": g.get("leave_media") if isinstance(g.get("leave_media"), dict) else None,
        "leave_buttons_raw": g.get("leave_buttons_raw") or "",
        "leave_buttons": g.get("leave_buttons") if isinstance(g.get("leave_buttons"), list) else [],
        "leave_thread_id": g.get("leave_thread_id") or None,
        "leave_last_msg_id": g.get("leave_last_msg_id") or None,
        "rules_text": g.get("rules_text") or "1. Be respectful\n2. No spam or links\n3. Stay on topic",
    }


def update_leave_cfg(group_id: int, **changes) -> dict[str, Any]:
    store = _read_store()
    gkey = str(group_id)
    cur = store.get(gkey)
    if not isinstance(cur, dict):
        cur = {}
    cur.update(changes)
    store[gkey] = cur
    _write_store(store)
    return get_leave_cfg(group_id)


async def send_rendered_leave(
    bot,
    *,
    target_chat_id: int,
    source_group_id: int,
    user,
    group_name: str,
    thread_id: int | None = None,
    fallback_text: str = "",
):
    lcfg = get_leave_cfg(source_group_id)
    raw_text = (lcfg.get("leave_text") or "").strip()
    media = lcfg.get("leave_media")
    has_media = bool(media and isinstance(media, dict) and media.get("file_id"))
    if not raw_text and not has_media:
        if not fallback_text:
            return None
        raw_text = fallback_text

    rendered_text = render_welcome_placeholders(
        raw_text,
        user=user,
        group_name=group_name,
        rules_text=lcfg.get("rules_text") or "",
    ) if raw_text else ""

    reply_markup = build_welcome_keyboard(source_group_id, lcfg.get("leave_buttons") or [])
    try:
        from app.services.easy_buttons_pro import is_group_preview_enabled, make_group_readonly_preview_button
        if is_group_preview_enabled("leave_msg", source_group_id):
            _lrows = [list(r) for r in reply_markup.inline_keyboard] if reply_markup else []
            _lrows.append([make_group_readonly_preview_button("leave_msg", source_group_id)])
            reply_markup = InlineKeyboardMarkup(_lrows)
    except Exception:
        pass
    kwargs: dict[str, Any] = {"chat_id": target_chat_id}
    if thread_id:
        kwargs["message_thread_id"] = int(thread_id)
    if reply_markup:
        kwargs["reply_markup"] = reply_markup

    try:
        from app.services.easy_buttons_pro import capture_live_group_card
        _l_fid = str(media.get("file_id") or "") if has_media and media.get("type") in ("photo", "animation") else ""
        capture_live_group_card("leave_msg", chat_id=source_group_id, text=rendered_text, media_file_id=_l_fid, reply_markup=reply_markup, meta_vars={"group_name": group_name})
    except Exception:
        pass
    if has_media:
        mtype = media.get("type")
        fid = media.get("file_id")
        if mtype == "photo":
            return await bot.send_photo(photo=fid, caption=rendered_text or None, parse_mode="HTML" if rendered_text else None, **kwargs)
        if mtype == "video":
            return await bot.send_video(video=fid, caption=rendered_text or None, parse_mode="HTML" if rendered_text else None, **kwargs)
        if mtype == "animation":
            return await bot.send_animation(animation=fid, caption=rendered_text or None, parse_mode="HTML" if rendered_text else None, **kwargs)
        if mtype == "document":
            return await bot.send_document(document=fid, caption=rendered_text or None, parse_mode="HTML" if rendered_text else None, **kwargs)
        if mtype == "sticker":
            sent = await bot.send_sticker(sticker=fid, **kwargs)
            if rendered_text:
                await bot.send_message(text=rendered_text, parse_mode="HTML", **kwargs)
            return sent

    if rendered_text:
        return await bot.send_message(text=rendered_text, parse_mode="HTML", **kwargs)
    return None
