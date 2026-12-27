"""Per-group Class Mode & Night Mode settings with in-memory cache.

Default-all forum topics & General are covered automatically.
Topics exempted via /Excepexamtopic (emergency_mute_exempt_topics) stay open.
"""
from __future__ import annotations

import os
import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select, text

from app.db.session import SessionLocal
from app.models.night_mode_topic import NightModeTopic

IST = ZoneInfo("Asia/Kolkata")

_TABLE_READY = False
_TABLE_LOCK = asyncio.Lock()

# chat_id -> dict of settings
_QUIET_MODE_CACHE: dict[int, dict] = {}

VALID_BUTTON_STYLES = ("primary", "success", "danger")


def format_minute(minute: int) -> str:
    minute = int(minute) % 1440
    hour = (minute // 60) % 24
    minute_part = minute % 60
    suffix = "AM" if hour < 12 else "PM"
    display_hour = hour % 12 or 12
    return f"{display_hour}:{minute_part:02d} {suffix}"


def is_minute_in_window(now_minute: int, start_minute: int, end_minute: int) -> bool:
    start_minute = int(start_minute) % 1440
    end_minute = int(end_minute) % 1440
    if start_minute == end_minute:
        return False
    if start_minute < end_minute:
        return start_minute <= now_minute < end_minute
    return now_minute >= start_minute or now_minute < end_minute


def _default_row(chat_id: int) -> dict:
    return {
        "chat_id": int(chat_id),
        "day_enabled": False,
        "day_start_minute": 540,      # 9:00 AM
        "day_end_minute": 1020,       # 5:00 PM
        "day_admins_exempt": True,
        "day_notification_message_id": None,
        "day_btn_text": None,
        "day_btn_url": None,
        "day_btn_style": None,
        "night_enabled": False,
        "night_start_minute": 1380,   # 11:00 PM
        "night_end_minute": 360,      # 6:00 AM
        "night_admins_exempt": True,
        "night_notification_message_id": None,
        "night_btn_text": None,
        "night_btn_url": None,
        "night_btn_style": None,
    }


async def ensure_quiet_mode_table() -> None:
    global _TABLE_READY
    if _TABLE_READY:
        return
    async with _TABLE_LOCK:
        if _TABLE_READY:
            return
        async with SessionLocal() as session:
            await session.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS group_quiet_mode_settings (
                        chat_id BIGINT PRIMARY KEY,
                        day_enabled INTEGER NOT NULL DEFAULT 0,
                        day_start_minute INTEGER NOT NULL DEFAULT 540,
                        day_end_minute INTEGER NOT NULL DEFAULT 1020,
                        day_admins_exempt INTEGER NOT NULL DEFAULT 1,
                        day_notification_message_id INTEGER,
                        day_btn_text TEXT,
                        day_btn_url TEXT,
                        day_btn_style TEXT,
                        night_enabled INTEGER NOT NULL DEFAULT 0,
                        night_start_minute INTEGER NOT NULL DEFAULT 1380,
                        night_end_minute INTEGER NOT NULL DEFAULT 360,
                        night_admins_exempt INTEGER NOT NULL DEFAULT 1,
                        night_notification_message_id INTEGER,
                        night_btn_text TEXT,
                        night_btn_url TEXT,
                        night_btn_style TEXT,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )
            # Safe additive column migration for existing databases
            col_res = await session.execute(
                text("PRAGMA table_info(group_quiet_mode_settings)")
            )
            existing_cols = {row[1] for row in col_res.all()}
            for col_name in (
                "day_btn_text",
                "day_btn_url",
                "day_btn_style",
                "night_btn_text",
                "night_btn_url",
                "night_btn_style",
            ):
                if col_name not in existing_cols:
                    await session.execute(
                        text(
                            f"ALTER TABLE group_quiet_mode_settings ADD COLUMN {col_name} TEXT"
                        )
                    )

            # One-time additive migration from legacy night_mode_topics rows
            existing = await session.execute(
                text("SELECT chat_id FROM group_quiet_mode_settings")
            )
            existing_ids = {int(r[0]) for r in existing.all()}

            try:
                legacy_res = await session.execute(select(NightModeTopic))
                legacy_rows = list(legacy_res.scalars().all())
            except Exception:
                legacy_rows = []

            by_chat: dict[int, list[NightModeTopic]] = {}
            for r in legacy_rows:
                by_chat.setdefault(int(r.chat_id), []).append(r)

            for cid, rows in by_chat.items():
                if cid in existing_ids:
                    continue
                first = rows[0]
                await session.execute(
                    text(
                        """
                        INSERT OR IGNORE INTO group_quiet_mode_settings (
                            chat_id,
                            day_enabled, day_start_minute, day_end_minute, day_admins_exempt,
                            day_notification_message_id,
                            night_enabled, night_start_minute, night_end_minute, night_admins_exempt,
                            night_notification_message_id,
                            updated_at
                        ) VALUES (
                            :chat_id,
                            :day_enabled, :day_start, :day_end, :day_admins,
                            :day_notif,
                            :night_enabled, :night_start, :night_end, :night_admins,
                            :night_notif,
                            CURRENT_TIMESTAMP
                        )
                        """
                    ),
                    {
                        "chat_id": cid,
                        "day_enabled": int(any(bool(x.day_enabled) for x in rows)),
                        "day_start": int(getattr(first, "day_start_minute", 540) or 540),
                        "day_end": int(getattr(first, "day_end_minute", 1020) or 1020),
                        "day_admins": int(bool(getattr(first, "admins_exempt", True))),
                        "day_notif": next((x.day_notification_message_id for x in rows if x.day_notification_message_id), None),
                        "night_enabled": int(any(bool(x.enabled) for x in rows)),
                        "night_start": int(getattr(first, "night_start_minute", 1380) or 1380),
                        "night_end": int(getattr(first, "night_end_minute", 360) or 360),
                        "night_admins": int(bool(getattr(first, "admins_exempt", True))),
                        "night_notif": next((x.notification_message_id for x in rows if x.notification_message_id), None),
                    },
                )
            await session.commit()
        _TABLE_READY = True


def _clean_style(val: str | None) -> str | None:
    if val in VALID_BUTTON_STYLES:
        return val
    return None


def _row_to_dict(row) -> dict:
    return {
        "chat_id": int(row["chat_id"]),
        "day_enabled": bool(row["day_enabled"]),
        "day_start_minute": int(row["day_start_minute"]),
        "day_end_minute": int(row["day_end_minute"]),
        "day_admins_exempt": bool(row["day_admins_exempt"]),
        "day_notification_message_id": (
            int(row["day_notification_message_id"])
            if row["day_notification_message_id"] is not None
            else None
        ),
        "day_btn_text": (row["day_btn_text"] or None),
        "day_btn_url": (row["day_btn_url"] or None),
        "day_btn_style": _clean_style(row["day_btn_style"]),
        "night_enabled": bool(row["night_enabled"]),
        "night_start_minute": int(row["night_start_minute"]),
        "night_end_minute": int(row["night_end_minute"]),
        "night_admins_exempt": bool(row["night_admins_exempt"]),
        "night_notification_message_id": (
            int(row["night_notification_message_id"])
            if row["night_notification_message_id"] is not None
            else None
        ),
        "night_btn_text": (row["night_btn_text"] or None),
        "night_btn_url": (row["night_btn_url"] or None),
        "night_btn_style": _clean_style(row["night_btn_style"]),
    }


_SELECT_COLS = """
    chat_id,
    day_enabled, day_start_minute, day_end_minute,
    day_admins_exempt, day_notification_message_id,
    day_btn_text, day_btn_url, day_btn_style,
    night_enabled, night_start_minute, night_end_minute,
    night_admins_exempt, night_notification_message_id,
    night_btn_text, night_btn_url, night_btn_style
"""


async def refresh_quiet_mode_cache() -> dict[int, dict]:
    await ensure_quiet_mode_table()
    async with SessionLocal() as session:
        res = await session.execute(
            text(f"SELECT {_SELECT_COLS} FROM group_quiet_mode_settings")
        )
        rows = res.mappings().all()

    refreshed = {int(r["chat_id"]): _row_to_dict(r) for r in rows}
    _QUIET_MODE_CACHE.clear()
    _QUIET_MODE_CACHE.update(refreshed)
    return refreshed


def get_cached_quiet_mode(chat_id: int) -> dict | None:
    return _QUIET_MODE_CACHE.get(int(chat_id))


async def get_group_quiet_mode(chat_id: int) -> dict:
    await ensure_quiet_mode_table()
    cid = int(chat_id)
    async with SessionLocal() as session:
        res = await session.execute(
            text(
                f"SELECT {_SELECT_COLS} FROM group_quiet_mode_settings WHERE chat_id = :chat_id"
            ),
            {"chat_id": cid},
        )
        row = res.mappings().first()
    if row is None:
        return _default_row(cid)
    data = _row_to_dict(row)
    _QUIET_MODE_CACHE[cid] = data
    return data


async def update_group_quiet_mode(chat_id: int, **fields) -> dict:
    await ensure_quiet_mode_table()
    cid = int(chat_id)
    current = await get_group_quiet_mode(cid)
    allowed = {
        "day_enabled",
        "day_start_minute",
        "day_end_minute",
        "day_admins_exempt",
        "day_notification_message_id",
        "day_btn_text",
        "day_btn_url",
        "day_btn_style",
        "night_enabled",
        "night_start_minute",
        "night_end_minute",
        "night_admins_exempt",
        "night_notification_message_id",
        "night_btn_text",
        "night_btn_url",
        "night_btn_style",
    }
    for k, v in fields.items():
        if k in allowed:
            if k in ("day_btn_style", "night_btn_style"):
                current[k] = _clean_style(v)
            else:
                current[k] = v

    async with SessionLocal() as session:
        await session.execute(
            text(
                """
                INSERT INTO group_quiet_mode_settings (
                    chat_id,
                    day_enabled, day_start_minute, day_end_minute,
                    day_admins_exempt, day_notification_message_id,
                    day_btn_text, day_btn_url, day_btn_style,
                    night_enabled, night_start_minute, night_end_minute,
                    night_admins_exempt, night_notification_message_id,
                    night_btn_text, night_btn_url, night_btn_style,
                    updated_at
                ) VALUES (
                    :chat_id,
                    :day_enabled, :day_start_minute, :day_end_minute,
                    :day_admins_exempt, :day_notification_message_id,
                    :day_btn_text, :day_btn_url, :day_btn_style,
                    :night_enabled, :night_start_minute, :night_end_minute,
                    :night_admins_exempt, :night_notification_message_id,
                    :night_btn_text, :night_btn_url, :night_btn_style,
                    CURRENT_TIMESTAMP
                )
                ON CONFLICT(chat_id) DO UPDATE SET
                    day_enabled = excluded.day_enabled,
                    day_start_minute = excluded.day_start_minute,
                    day_end_minute = excluded.day_end_minute,
                    day_admins_exempt = excluded.day_admins_exempt,
                    day_notification_message_id = excluded.day_notification_message_id,
                    day_btn_text = excluded.day_btn_text,
                    day_btn_url = excluded.day_btn_url,
                    day_btn_style = excluded.day_btn_style,
                    night_enabled = excluded.night_enabled,
                    night_start_minute = excluded.night_start_minute,
                    night_end_minute = excluded.night_end_minute,
                    night_admins_exempt = excluded.night_admins_exempt,
                    night_notification_message_id = excluded.night_notification_message_id,
                    night_btn_text = excluded.night_btn_text,
                    night_btn_url = excluded.night_btn_url,
                    night_btn_style = excluded.night_btn_style,
                    updated_at = CURRENT_TIMESTAMP
                """
            ),
            {
                "chat_id": cid,
                "day_enabled": int(bool(current["day_enabled"])),
                "day_start_minute": int(current["day_start_minute"]),
                "day_end_minute": int(current["day_end_minute"]),
                "day_admins_exempt": int(bool(current["day_admins_exempt"])),
                "day_notification_message_id": current["day_notification_message_id"],
                "day_btn_text": current["day_btn_text"],
                "day_btn_url": current["day_btn_url"],
                "day_btn_style": current["day_btn_style"],
                "night_enabled": int(bool(current["night_enabled"])),
                "night_start_minute": int(current["night_start_minute"]),
                "night_end_minute": int(current["night_end_minute"]),
                "night_admins_exempt": int(bool(current["night_admins_exempt"])),
                "night_notification_message_id": current["night_notification_message_id"],
                "night_btn_text": current["night_btn_text"],
                "night_btn_url": current["night_btn_url"],
                "night_btn_style": current["night_btn_style"],
            },
        )
        await session.commit()

    _QUIET_MODE_CACHE[cid] = dict(current)
    return current


async def list_all_quiet_modes() -> list[dict]:
    data = await refresh_quiet_mode_cache()
    return list(data.values())


# Track last observed scheduled-window state per (chat_id, mode) so manual
# ON/OFF notifications are never immediately undone by the 30s scheduler loop.
_LAST_WINDOW_STATE: dict[tuple[int, str], bool] = {}


def get_last_window_state(chat_id: int, mode: str) -> bool | None:
    return _LAST_WINDOW_STATE.get((int(chat_id), mode))


def set_last_window_state(chat_id: int, mode: str, state: bool) -> None:
    _LAST_WINDOW_STATE[(int(chat_id), mode)] = bool(state)


async def _build_notification_button(bot, chat_id: int, mode: str, cfg: dict):
    """Build the configured inline button for Class Mode / Night Mode ON notifications.

    Uses the owner-configured Name, Style/Colour, and Link from /settings.
    If no custom link is set, falls back to the group's first exempt topic link (if any).
    """
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    from app.services.emergency_mute_service import get_exempt_topic_ids

    prefix = "day" if mode == "day" else "night"
    btn_text = (cfg.get(f"{prefix}_btn_text") or "").strip()
    btn_url = (cfg.get(f"{prefix}_btn_url") or "").strip()
    btn_style = _clean_style(cfg.get(f"{prefix}_btn_style"))

    if not btn_url:
        try:
            exempt_ids = await get_exempt_topic_ids(chat_id)
            target_tid = next((tid for tid in exempt_ids if tid != 1), None)
            if target_tid is not None:
                chat_obj = await bot.get_chat(chat_id)
                username = getattr(chat_obj, "username", None)
                if username:
                    btn_url = f"https://t.me/{username}/{target_tid}"
                elif str(chat_id).startswith("-100"):
                    btn_url = f"https://t.me/c/{str(chat_id)[4:]}/{target_tid}"
        except Exception:
            btn_url = ""

    if not btn_url:
        return None

    if not btn_text:
        btn_text = "💬 DOUBTS DISCUSSION"

    kwargs: dict = {"text": btn_text[:64], "url": btn_url}
    if btn_style in VALID_BUTTON_STYLES:
        kwargs["style"] = btn_style

    try:
        return InlineKeyboardMarkup([[InlineKeyboardButton(**kwargs)]])
    except TypeError:
        kwargs.pop("style", None)
        return InlineKeyboardMarkup([[InlineKeyboardButton(**kwargs)]])


async def send_quiet_mode_transition_banner(
    bot,
    *,
    chat_id: int,
    mode: str,
    is_on: bool,
) -> int | None:
    # [WINDOW_BANNER_GUARD_START]
    if is_on:
        from datetime import datetime as _q_dt
        from zoneinfo import ZoneInfo as _q_zi
        _q_cfg = await get_group_quiet_mode(int(chat_id))
        _q_now = _q_dt.now(_q_zi("Asia/Kolkata"))
        _q_min = _q_now.hour * 60 + _q_now.minute
        if str(mode).lower() == "night":
            _q_s = int(_q_cfg.get("night_start_minute", 1380))
            _q_e = int(_q_cfg.get("night_end_minute", 360))
        else:
            _q_s = int(_q_cfg.get("day_start_minute", 540))
            _q_e = int(_q_cfg.get("day_end_minute", 1020))
        if not is_minute_in_window(_q_min, _q_s, _q_e):
            return
    # [WINDOW_BANNER_GUARD_END]
    """Strictly delete previous ON notification FIRST, then send new ON/OFF PNG banner."""
    from app.services.mode_banner_card import build_mode_banner_async

    cfg = await get_group_quiet_mode(chat_id)
    notif_field = "day_notification_message_id" if mode == "day" else "night_notification_message_id"
    old_message_id = cfg.get(notif_field)

    if mode == "day":
        start_text = format_minute(cfg["day_start_minute"])
        end_text = format_minute(cfg["day_end_minute"])
        admins_exempt = bool(cfg["day_admins_exempt"])
    else:
        start_text = format_minute(cfg["night_start_minute"])
        end_text = format_minute(cfg["night_end_minute"])
        admins_exempt = bool(cfg["night_admins_exempt"])

    can_delete = False
    can_pin = False
    try:
        me = await bot.get_me()
        bot_member = await bot.get_chat_member(chat_id=chat_id, user_id=me.id)
        if getattr(bot_member, "status", None) == "administrator":
            can_delete = bool(getattr(bot_member, "can_delete_messages", False))
            can_pin = bool(getattr(bot_member, "can_pin_messages", False))
    except Exception:
        pass

    # ALWAYS unpin and delete the previous ON notification FIRST before sending.
    if old_message_id is not None:
        if can_pin:
            try:
                await bot.unpin_chat_message(chat_id=chat_id, message_id=int(old_message_id))
            except Exception:
                pass
        if can_delete:
            try:
                await bot.delete_message(chat_id=chat_id, message_id=int(old_message_id))
            except Exception:
                pass

    from app.handlers.quiet_notif_custom import get_quiet_notif_cfg, render_effective_on_text

    custom_cfg = get_quiet_notif_cfg(chat_id, mode)
    with_card = True if not is_on else bool(custom_cfg.get("with_card", True))

    caption = None
    reply_markup = None
    if is_on:
        caption = render_effective_on_text(chat_id, mode, start_text, end_text)
        reply_markup = await _build_notification_button(bot, chat_id, mode, cfg)

    # ELISHA_EASY_BUTTONS_V119: Always use exact primary slot (night_mode_on/off or day_mode_on/off) for Preview + capture live image/text/buttons!
    _primary_slot = ("day_mode_on" if is_on else "day_mode_off") if mode == "day" else ("night_mode_on" if is_on else "night_mode_off")
    _mode_lbl = "Class Mode" if mode == "day" else "Night Mode"
    _vmap = {"start": start_text, "end": end_text, "mode": _mode_lbl}
    try:
        from app.services.easy_buttons_pro import get_slot_custom_text, get_slot_rows, merge_easy_buttons
        _fallback_slot = "quiet_mode_on" if is_on else "quiet_mode_off"
        _custom_cap = get_slot_custom_text(_primary_slot, chat_id=chat_id, default_text="", vars_map=_vmap)
        if not _custom_cap:
            _custom_cap = get_slot_custom_text(_fallback_slot, chat_id=chat_id, default_text="", vars_map=_vmap)
        if _custom_cap:
            caption = _custom_cap
        _has_prim_rows = bool(get_slot_rows(_primary_slot, chat_id=chat_id, fallback_global=True))
        _eb_slot_use = _primary_slot if _has_prim_rows else _fallback_slot
        reply_markup = merge_easy_buttons(
            _eb_slot_use,
            chat_id=chat_id,
            base_markup=reply_markup,
            is_group=True,
            preview_slot=_primary_slot,
        )
    except Exception:
        pass

    if with_card:
        banner = await build_mode_banner_async(
            bot,
            mode=mode,
            is_on=is_on,
            start_text=start_text,
            end_text=end_text,
            admins_exempt=admins_exempt,
        )
        sent = await bot.send_photo(
            chat_id=chat_id,
            photo=banner,
            caption=caption,
            parse_mode="HTML" if caption else None,
            reply_markup=reply_markup,
        )
    else:
        sent = await bot.send_message(
            chat_id=chat_id,
            text=caption or "🔔 Mode is now ON.",
            parse_mode="HTML",
            reply_markup=reply_markup,
        )

    try:
        from app.services.easy_buttons_pro import capture_live_group_card
        capture_live_group_card(
            _primary_slot,
            chat_id=chat_id,
            text=caption or "",
            sent_message=sent,
            reply_markup=reply_markup,
            meta_vars=_vmap,
        )
    except Exception:
        pass

    if is_on and can_pin:
        try:
            await bot.pin_chat_message(
                chat_id=chat_id,
                message_id=sent.message_id,
                disable_notification=True,
            )
        except Exception as exc:
            print(f"⚠️ {mode.title()} Mode pin failed for {chat_id}: {exc}")

    # Persist: store ON message_id when ON; clear to None when OFF.
    await update_group_quiet_mode(
        chat_id,
        **{notif_field: int(sent.message_id) if is_on else None},
    )

    # Sync window tracker so scheduler won't undo a manual toggle on the next tick.
    now = datetime.now(IST)
    now_minute = now.hour * 60 + now.minute
    if mode == "day":
        in_win = is_minute_in_window(now_minute, cfg["day_start_minute"], cfg["day_end_minute"])
    else:
        in_win = is_minute_in_window(now_minute, cfg["night_start_minute"], cfg["night_end_minute"])
    set_last_window_state(chat_id, mode, in_win)

    return int(sent.message_id)

