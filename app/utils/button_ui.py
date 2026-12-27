"""Global Telegram button styling and Premium Custom Emoji icons for ELISHA.

This module wraps python-telegram-bot button constructors once at startup.
It reads the active emoji replacement map written by premium_pack_manager.py.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from telegram import (
    InlineKeyboardButton,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

log = logging.getLogger(__name__)

_DANGER_WORDS = re.compile(
    r"\b(delete|remove|ban|kick|purge|clear|stop|cancel|reject|decline|"
    r"deny|disable|block|revoke|terminate|reset|discard|leave|close|off)\b",
    re.IGNORECASE,
)
_SUCCESS_WORDS = re.compile(
    r"\b(save|start|confirm|enable|approve|allow|accept|yes|done|apply|"
    r"add|join|unlock|restore|activate|resume|submit|verify|unmute|"
    r"subscribe|continue|send|create|publish|grant|promote|unban|unblock|restart|on)\b",
    re.IGNORECASE,
)

# app/utils/button_ui.py -> project root
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_EMOJI_STORE = _PROJECT_ROOT / "data" / "premium_pack_store.json"
_mapping_cache: dict[str, str] = {}
_mapping_mtime: int | None = None


def get_button_style(text=None, callback_data=None):
    """Return a semantic Telegram button style without changing its action."""
    label = str(text or "")
    callback = str(callback_data or "")
    combined = f"{label} {callback}"

    if _DANGER_WORDS.search(combined):
        return "danger"
    if _SUCCESS_WORDS.search(combined):
        return "success"
    return "primary"


def _active_emoji_mapping() -> dict[str, str]:
    """Read the active replacement map, refreshing automatically after imports."""
    global _mapping_cache, _mapping_mtime

    try:
        mtime = _EMOJI_STORE.stat().st_mtime_ns
    except OSError:
        _mapping_cache = {}
        _mapping_mtime = None
        return {}

    if _mapping_mtime == mtime:
        return _mapping_cache

    try:
        data = json.loads(_EMOJI_STORE.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not data.get("emoji_replacement_enabled"):
            mapping = {}
        else:
            raw = data.get("emoji_replacements") or {}
            mapping = {
                str(emoji): str(custom_id)
                for emoji, custom_id in raw.items()
                if emoji and custom_id
            }
        _mapping_cache = mapping
        _mapping_mtime = mtime
        return mapping
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        log.debug("Could not load ELISHA premium emoji map", exc_info=True)
        return {}


def _find_button_emoji(text: str, mapping: dict[str, str]):
    """Find the earliest matching emoji; longest key wins at the same position."""
    if not text or not mapping:
        return None

    best = None
    for emoji, custom_id in sorted(mapping.items(), key=lambda item: len(item[0]), reverse=True):
        position = text.find(emoji)
        if position < 0:
            continue
        candidate = (position, -len(emoji), emoji, custom_id)
        if best is None or candidate[:2] < best[:2]:
            best = candidate

    if best is None:
        return None
    return best[2], best[3], best[0]


def _set_constructor_text(args, kwargs, new_text):
    """Replace text regardless of whether it was passed positionally or by keyword."""
    if "text" in kwargs:
        kwargs["text"] = new_text
        return args
    if args:
        updated = list(args)
        updated[0] = new_text
        return tuple(updated)
    kwargs["text"] = new_text
    return args


def _wrap_button_class(button_class, *, inline: bool):
    current_init = button_class.__init__
    marker = "_elisha_premium_emoji_button_wrapper"
    if getattr(current_init, marker, False):
        return

    original_init = current_init

    def _wrapped_init(self, *args, **kwargs):
        args = tuple(args)
        text = kwargs.get("text")
        if text is None and args:
            text = args[0]

        # Preserve explicitly selected custom icons, including positional args.
        icon_position = 12 if inline else 8
        style_position = 11 if inline else 7
        explicit_icon = kwargs.get("icon_custom_emoji_id")
        if len(args) > icon_position and args[icon_position] is not None:
            explicit_icon = args[icon_position]
        if isinstance(text, str) and not explicit_icon:
            match = _find_button_emoji(text, _active_emoji_mapping())
            if match:
                emoji, custom_id, position = match
                kwargs["icon_custom_emoji_id"] = custom_id

                # Inline button text is display-only; remove the old glyph to
                # avoid showing both the Unicode emoji and its custom icon.
                # Reply-keyboard text is sent back as a user message, so keep
                # it byte-for-byte unchanged to preserve existing handlers.
                if inline:
                    new_text = text[:position] + text[position + len(emoji):]
                    new_text = re.sub(r"^\s+", "", new_text)
                    args = _set_constructor_text(args, kwargs, new_text)

        positional_style = len(args) > style_position and args[style_position] is not None
        if inline and kwargs.get("style") is None and not positional_style:
            callback_data = kwargs.get("callback_data")
            kwargs["style"] = get_button_style(text=text, callback_data=callback_data)

        original_init(self, *args, **kwargs)

    setattr(_wrapped_init, marker, True)
    _wrapped_init._elisha_original_init = original_init
    button_class.__init__ = _wrapped_init


def _wrap_reply_keyboard_markup():
    """Convert matching string cells into KeyboardButton objects with custom icons.

    The KeyboardButton.text value remains unchanged, so tapping it still sends
    exactly the same text expected by the bot's existing handlers.
    """
    current_init = ReplyKeyboardMarkup.__init__
    marker = "_elisha_premium_emoji_reply_markup_wrapper"
    if getattr(current_init, marker, False):
        return

    original_init = current_init

    def _wrapped_init(self, *args, **kwargs):
        args = tuple(args)
        keyboard = kwargs.get("keyboard")
        positional = bool(args)

        if keyboard is None and args:
            keyboard = args[0]

        mapping = _active_emoji_mapping()
        if keyboard and mapping:
            transformed_rows = []
            changed = False
            for row in keyboard:
                transformed_row = []
                for item in row:
                    if isinstance(item, str):
                        match = _find_button_emoji(item, mapping)
                        if match:
                            _emoji, custom_id, _position = match
                            transformed_row.append(
                                KeyboardButton(
                                    text=item,
                                    icon_custom_emoji_id=custom_id,
                                )
                            )
                            changed = True
                        else:
                            transformed_row.append(item)
                    else:
                        transformed_row.append(item)
                transformed_rows.append(transformed_row)

            if changed:
                if "keyboard" in kwargs:
                    kwargs["keyboard"] = transformed_rows
                elif positional:
                    updated = list(args)
                    updated[0] = transformed_rows
                    args = tuple(updated)
                else:
                    kwargs["keyboard"] = transformed_rows

        original_init(self, *args, **kwargs)

    setattr(_wrapped_init, marker, True)
    _wrapped_init._elisha_original_init = original_init
    ReplyKeyboardMarkup.__init__ = _wrapped_init


def install_global_button_styles():
    """Install global inline/reply keyboard Premium Emoji mapping exactly once."""
    _wrap_button_class(InlineKeyboardButton, inline=True)
    _wrap_button_class(KeyboardButton, inline=False)
    _wrap_reply_keyboard_markup()


# Keep the original module's import-time installation behaviour.
install_global_button_styles()
