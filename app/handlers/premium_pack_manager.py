"""Owner-managed Telegram sticker/custom-emoji packs for ELISHA."""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import os
import json
import logging
import random
import time
import re
from pathlib import Path
from typing import Any

from telegram import MessageEntity, InlineKeyboardButton, InlineKeyboardMarkup, ReactionTypeEmoji
from telegram.error import TelegramError
from telegram.ext import CommandHandler, CallbackQueryHandler, ContextTypes

log = logging.getLogger(__name__)
OWNER_IDS = _elisha_get_owner_ids()
STORE_PATH = Path.cwd() / "data" / "premium_pack_store.json"
_STICKER_LAST_SENT_FALLBACK: dict[int, float] = {}


def _load() -> dict[str, Any]:
    try:
        data = json.loads(STORE_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("sticker_packs", {})
            data.setdefault("emoji_packs", {})
            data.setdefault("premium_reactions", True)
            data.setdefault("premium_stickers", True)
            data.setdefault("emoji_replacements", {})
            data.setdefault("emoji_replacement_enabled", False)
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {
        "sticker_packs": {}, "emoji_packs": {},
        "premium_reactions": True, "premium_stickers": True,
        "emoji_replacements": {}, "emoji_replacement_enabled": False,
    }


def _save(data: dict[str, Any]) -> None:
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp = STORE_PATH.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(STORE_PATH)


def _short_name(value: str) -> str | None:
    value = value.strip()
    if not value:
        return None
    if re.fullmatch(r"[A-Za-z0-9_]{3,64}", value):
        return value
    match = re.search(r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me)/(?:addstickers|addemoji)/([A-Za-z0-9_]{3,64})", value, re.I)
    return match.group(1) if match else None


def _is_owner(update) -> bool:
    user = update.effective_user
    return bool(user and user.id in OWNER_IDS)


async def _owner_allowed(update, context) -> bool:
    """Allow the bot owner to manage packs in DM or in a group."""
    message = update.effective_message
    if not message:
        return False
    if not _is_owner(update):
        await message.reply_text('🔒 Only the bot owner can add or manage packs.')
        return False
    return True


def _utf16_slice(value: str, offset: int, length: int) -> str:
    raw = value.encode("utf-16-le")
    return raw[offset * 2:(offset + length) * 2].decode("utf-16-le", "ignore")


async def _import_sticker_set(context, set_name: str) -> tuple[str, int]:
    pack = await context.bot.get_sticker_set(name=set_name)
    if getattr(pack, "sticker_type", "regular") != "regular":
        raise ValueError('This is not a standard sticker pack. For custom emojis, use /addemojipack.')
    items = [{"file_id": s.file_id, "emoji": getattr(s, "emoji", None)} for s in pack.stickers]
    data = _load()
    data["sticker_packs"][set_name] = {"title": pack.title, "items": items}
    _save(data)
    return pack.title, len(items)


async def _import_replied_sticker(update, context) -> tuple[str, int] | None:
    message = update.effective_message
    target = message.reply_to_message if message else None
    sticker = getattr(target, "sticker", None) if target else None
    if not sticker:
        return None
    set_name = getattr(sticker, "set_name", None)
    if set_name:
        return await _import_sticker_set(context, set_name)
    # A sticker without a public set name can still be saved as an individual item.
    data = _load()
    bucket = data.setdefault("sticker_packs", {})
    pack = bucket.setdefault("__replied_stickers__", {"title": "Stickers added by reply", "items": []})
    if not any(item.get("file_id") == sticker.file_id for item in pack["items"]):
        pack["items"].append({"file_id": sticker.file_id, "emoji": getattr(sticker, "emoji", None)})
        _save(data)
    return pack["title"], len(pack["items"])


async def _import_replied_custom_emojis(update) -> tuple[int, int] | None:
    message = update.effective_message
    target = message.reply_to_message if message else None
    if not target:
        return None
    text = target.text or target.caption or ""
    entities = list(target.entities or []) + list(target.caption_entities or [])
    found = []
    for entity in entities:
        if entity.type != MessageEntity.CUSTOM_EMOJI or not entity.custom_emoji_id:
            continue
        alt = _utf16_slice(text, entity.offset, entity.length) or "✨"
        found.append({"custom_emoji_id": entity.custom_emoji_id, "alt": alt})
    if not found:
        return None
    data = _load()
    bucket = data.setdefault("emoji_packs", {})
    pack = bucket.setdefault("__replied_custom_emojis__", {"title": "Custom emojis added by reply", "items": []})
    existing = {item.get("custom_emoji_id") for item in pack["items"]}
    added = 0
    for item in found:
        if item["custom_emoji_id"] not in existing:
            pack["items"].append(item)
            existing.add(item["custom_emoji_id"])
            added += 1
    if added:
        _save(data)
    return added, len(pack["items"])


async def addpack_command(update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _owner_allowed(update, context):
        return
    message = update.effective_message
    try:
        if message.reply_to_message and not context.args:
            imported = await _import_replied_sticker(update, context)
            if imported:
                title, count = imported
                await message.reply_text(
                    f"✅ Sticker added to ELISHA library!\n\n📦 {title}\n🧩 {count} stickers\n\n"
                    'If the sticker belongs to a public pack, the entire pack has been imported.'
                )
                return
            await message.reply_text('⚠️ No sticker found in this message. Reply to a sticker with /addpack.')
            return
        if not context.args:
            await message.reply_text(
                'Usage: Reply to a sticker with /addpack\n'
                "Ya pack link: /addpack https://t.me/addstickers/PACK_NAME"
            )
            return
        name = _short_name(" ".join(context.args))
        if not name:
            await message.reply_text('❌ Please send a valid t.me/addstickers pack link.')
            return
        title, count = await _import_sticker_set(context, name)
        await message.reply_text(f"✅ Sticker pack imported!\n\n📦 {title}\n🧩 {count} stickers")
    except ValueError as exc:
        await message.reply_text(f"⚠️ {exc}")
    except TelegramError as exc:
        await message.reply_text(f"❌ Unable to import Telegram pack: {str(exc)[:350]}")
    except Exception:
        log.exception("Sticker pack import failed")
        await message.reply_text('❌ Import failed. Please check the bot logs.')


async def addemojipack_command(update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _owner_allowed(update, context):
        return
    message = update.effective_message
    try:
        if message.reply_to_message and not context.args:
            imported = await _import_replied_custom_emojis(update)
            if imported:
                added, total = imported
                await message.reply_text(
                    f"✅ Custom emojis from the replied message have been saved to the ELISHA library!\n\n"
                    f"➕ Newly added: {added}\n✨ Total saved: {total}\n\n"
                    "Note: Telegram Bot API replied message se visible custom emoji IDs deta hai; "
                    "poore original emoji pack ka naam/contents expose nahi karta."
                )
                return
            await message.reply_text(
                "⚠️ Reply wale message mein Telegram custom emoji nahi mile. "
                "Kisi custom emoji wale message ko reply karke /addemojipack bhejo."
            )
            return
        if not context.args:
            await message.reply_text(
                'Usage: Reply to a message containing custom emojis with /addemojipack\n'
                "Ya pack link: /addemojipack https://t.me/addemoji/PACK_NAME"
            )
            return
        name = _short_name(" ".join(context.args))
        if not name:
            await message.reply_text('❌ Please send a valid t.me/addemoji pack link.')
            return
        pack = await context.bot.get_sticker_set(name=name)
        if getattr(pack, "sticker_type", "") != "custom_emoji":
            await message.reply_text('⚠️ This is not a custom emoji pack. For sticker packs, use /addpack.')
            return
        items = [
            {"custom_emoji_id": getattr(s, "custom_emoji_id", None),
             "alt": getattr(s, "emoji", None) or "✨"}
            for s in pack.stickers if getattr(s, "custom_emoji_id", None)
        ]
        if not items:
            await message.reply_text('❌ No usable custom emoji IDs found in this pack.')
            return
        data = _load()
        data["emoji_packs"][name] = {"title": pack.title, "items": items}
        _save(data)
        await message.reply_text(f"✅ Custom emoji pack imported!\n\n✨ {pack.title}\n🔢 {len(items)} custom emojis")
    except TelegramError as exc:
        await message.reply_text(f"❌ Unable to import Telegram pack: {str(exc)[:350]}")
    except Exception:
        log.exception("Custom emoji pack import failed")
        await message.reply_text('❌ Import failed. Please check the bot logs.')


async def mypacks_command(update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _owner_allowed(update, context):
        return
    data = _load()
    lines = ["📦 ELISHA PACK LIBRARY", ""]
    for kind, label in (("sticker_packs", "Stickers"), ("emoji_packs", "Custom emoji")):
        lines.append(f"{label}:")
        packs = data.get(kind, {})
        if not packs:
            lines.append("  • None")
        for name, pack in packs.items():
            lines.append(f"  • {pack.get('title', name)} — {len(pack.get('items', []))} items")
            lines.append(f"    ID: {name}")
    lines += ["", f"Premium reactions: {'ON' if data.get('premium_reactions') else 'OFF'}",
              f"Occasional sticker replies: {'ON' if data.get('premium_stickers') else 'OFF'}"]
    await update.effective_message.reply_text("\n".join(lines))


async def delpack_command(update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _owner_allowed(update, context):
        return
    if not context.args:
        await update.effective_message.reply_text("Use: /delpack PACK_SHORT_NAME")
        return
    name = context.args[0]
    data = _load()
    removed = data.get("sticker_packs", {}).pop(name, None) is not None
    removed = data.get("emoji_packs", {}).pop(name, None) is not None or removed
    if removed:
        _save(data)
        await update.effective_message.reply_text(f"🗑 Pack removed: {name}")
    else:
        await update.effective_message.reply_text('❌ Pack ID not found. Check /mypacks.')


async def _toggle(update, context, key: str, label: str) -> None:
    if not await _owner_allowed(update, context):
        return
    value = (context.args[0].lower() if context.args else "").strip()
    if value not in {"on", "off"}:
        await update.effective_message.reply_text(f"Use: /{label} on  ya  /{label} off")
        return
    data = _load()
    data[key] = value == "on"
    _save(data)
    await update.effective_message.reply_text(f"✅ {label.replace('premium', 'Premium ').title()} {'ON' if data[key] else 'OFF'}")


async def premiumreact_command(update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _toggle(update, context, "premium_reactions", "premiumreact")


async def premiumsticker_command(update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _toggle(update, context, "premium_stickers", "premiumsticker")


def random_custom_emoji_id() -> str | None:
    data = _load()
    if not data.get("premium_reactions", True):
        return None
    items = [item for pack in data.get("emoji_packs", {}).values() for item in pack.get("items", []) if item.get("custom_emoji_id")]
    return random.choice(items)["custom_emoji_id"] if items else None


def add_custom_emoji_entity(text: str):
    """Preserve the AI-written message; never append a random unrelated custom emoji."""
    return text, None


async def maybe_add_reaction(message, context, response_text: str = "") -> bool:
    """Occasionally add one matching reaction without sending a second message.

    The old implementation sent a sticker after the text reply, creating a second
    bot message bubble that looked like a duplicate answer. This now uses the
    sticker pack's emoji tag as a Telegram reaction instead.
    """
    text = str(response_text or "")
    if not text:
        return False

    data = _load()
    if not data.get("premium_stickers", True):
        return False

    blocked_auto_emojis = {"🍑", "😏"}
    matched_emojis = {
        str(item.get("emoji") or "").strip()
        for pack in data.get("sticker_packs", {}).values()
        for item in pack.get("items", [])
        if item.get("file_id")
        and item.get("emoji")
        and str(item.get("emoji") or "").strip() not in blocked_auto_emojis
        and str(item.get("emoji") or "").strip() in text
    }
    if not matched_emojis:
        return False

    chat = getattr(message, "chat", None)
    chat_id = getattr(chat, "id", None)
    message_id = getattr(message, "message_id", None)
    if chat_id is None or message_id is None:
        return False

    bot_data = getattr(context, "bot_data", None)
    if isinstance(bot_data, dict):
        last_sent = bot_data.setdefault("_elisha_reaction_last_sent", {})
    else:
        last_sent = _STICKER_LAST_SENT_FALLBACK

    now = time.monotonic()
    try:
        previous = float(last_sent.get(chat_id, 0.0))
    except (TypeError, ValueError):
        previous = 0.0
    if now - previous < 75:
        return False

    if random.random() >= 0.28:
        return False

    emoji = random.choice(sorted(matched_emojis))
    try:
        await context.bot.set_message_reaction(
            chat_id=chat_id,
            message_id=message_id,
            reaction=[ReactionTypeEmoji(emoji=emoji)],
        )
        last_sent[chat_id] = now
        return True
    except Exception:
        log.debug("Occasional matching reaction unavailable", exc_info=True)
        return False


# Backwards-compatible alias for any older internal caller.
maybe_send_sticker_reply = maybe_add_reaction



# ---------------------------------------------------------------------------
# GLOBAL OUTGOING EMOJI REPLACEMENT
# ---------------------------------------------------------------------------

def _utf16_length(value: str) -> int:
    return len(value.encode("utf-16-le")) // 2


def _replacement_spans(text: str, mapping: dict[str, str]):
    """Return non-overlapping (python_start, python_end, custom_emoji_id) spans."""
    if not text or not mapping:
        return []
    # Longest-first avoids matching a shorter emoji inside a compound sequence.
    keys = sorted((key for key in mapping if key), key=len, reverse=True)
    spans = []
    occupied_until = -1
    for start in range(len(text)):
        if start < occupied_until:
            continue
        for key in keys:
            if text.startswith(key, start):
                custom_id = mapping.get(key)
                if custom_id:
                    end = start + len(key)
                    spans.append((start, end, str(custom_id)))
                    occupied_until = end
                    break
    return spans


def _entity_value(entity, key, default=None):
    if isinstance(entity, dict):
        return entity.get(key, default)
    return getattr(entity, key, default)


def _html_custom_emoji(text: str, spans) -> str:
    """Inject Telegram's tg-emoji tags into HTML text nodes, not tag attributes."""
    if not spans:
        return text
    by_start = {start: (end, custom_id) for start, end, custom_id in spans}
    out = []
    i = 0
    in_tag = False
    blocked_tags = []
    while i < len(text):
        if text[i] == '<':
            close = text.find('>', i + 1)
            if close != -1:
                tag = text[i:close + 1]
                m = re.match(r"<\s*(/?)\s*([A-Za-z0-9_-]+)", tag)
                if m:
                    closing, name = m.group(1), m.group(2).lower()
                    if closing:
                        if name in blocked_tags:
                            blocked_tags.reverse()
                            try:
                                blocked_tags.remove(name)
                            except ValueError:
                                pass
                            blocked_tags.reverse()
                    elif name in {"code", "pre"} and not tag.rstrip().endswith('/>'):
                        blocked_tags.append(name)
                out.append(tag)
                i = close + 1
                continue
        if not blocked_tags and i in by_start:
            end, custom_id = by_start[i]
            alt = text[i:end]
            out.append(f'<tg-emoji emoji-id="{custom_id}">{alt}</tg-emoji>')
            i = end
            continue
        out.append(text[i])
        i += 1
    return ''.join(out)


def _apply_custom_emoji(text: str, kwargs: dict, *, caption: bool = False):
    """Mutate outgoing text/caption kwargs using the owner's active emoji map."""
    if not isinstance(text, str) or not text:
        return text
    data = _load()
    if not data.get("emoji_replacement_enabled"):
        return text
    mapping = data.get("emoji_replacements") or {}
    if not mapping:
        return text
    spans = _replacement_spans(text, mapping)
    if not spans:
        return text

    parse_mode = kwargs.get("parse_mode")
    if parse_mode is None:
        parse_mode = getattr(getattr(kwargs.get("_bot", None), "defaults", None), "parse_mode", None)
    mode = str(parse_mode or "").upper()
    if "HTML" in mode:
        return _html_custom_emoji(text, spans)
    if mode and "MARKDOWN" in mode:
        # Do not corrupt MarkdownV2 escaping or formatting.
        return text

    entity_key = "caption_entities" if caption else "entities"
    existing = list(kwargs.get(entity_key) or [])
    new_entities = []
    utf16_offsets = []
    for start, end, custom_id in spans:
        offset = _utf16_length(text[:start])
        length = _utf16_length(text[start:end])
        overlaps = False
        for entity in existing:
            e_start = int(_entity_value(entity, "offset", 0) or 0)
            e_end = e_start + int(_entity_value(entity, "length", 0) or 0)
            if offset < e_end and e_start < offset + length:
                overlaps = True
                break
        if overlaps:
            continue
        new_entities.append(MessageEntity(
            type=MessageEntity.CUSTOM_EMOJI,
            offset=offset,
            length=length,
            custom_emoji_id=custom_id,
        ))
    if new_entities:
        kwargs[entity_key] = existing + new_entities
    return text


def install_global_emoji_replacement() -> None:
    """Patch supported PTB Bot send/edit methods once for global future output."""
    from telegram import Bot

    if getattr(Bot, "_elisha_emoji_replacement_installed", False):
        return

    def wrap_text_method(method_name: str, text_position: int, *, caption: bool = False):
        original = getattr(Bot, method_name, None)
        if original is None:
            return

        async def wrapped(self, *args, **kwargs):
            args = list(args)
            if len(args) > text_position:
                text = args[text_position]
                kwargs_copy = dict(kwargs)
                kwargs_copy["_bot"] = self
                transformed = _apply_custom_emoji(text, kwargs_copy, caption=caption)
                args[text_position] = transformed
                entity_key = "caption_entities" if caption else "entities"
                if entity_key in kwargs_copy:
                    kwargs[entity_key] = kwargs_copy[entity_key]
            else:
                key = "caption" if caption else "text"
                if key in kwargs:
                    kwargs_copy = dict(kwargs)
                    kwargs_copy["_bot"] = self
                    kwargs[key] = _apply_custom_emoji(kwargs[key], kwargs_copy, caption=caption)
                    entity_key = "caption_entities" if caption else "entities"
                    if entity_key in kwargs_copy:
                        kwargs[entity_key] = kwargs_copy[entity_key]
            return await original(self, *args, **kwargs)

        setattr(Bot, method_name, wrapped)

    # Bot API methods whose text/caption is editable or newly sent.
    for method, pos in (("send_message", 1), ("edit_message_text", 2)):
        wrap_text_method(method, pos, caption=False)
    for method in (
        "send_photo", "send_video", "send_animation", "send_document",
        "send_audio", "send_voice", "edit_message_caption",
    ):
        # PTB signatures put caption after chat_id + media (or after message ids).
        wrap_text_method(method, 2, caption=True)

    # Albums use InputMedia objects rather than a top-level caption argument.
    for method_name, media_position in (("send_media_group", 1), ("edit_message_media", 2)):
        original = getattr(Bot, method_name, None)
        if original is None:
            continue

        async def wrapped_media(self, *args, __original=original, __position=media_position, **kwargs):
            args = list(args)
            if len(args) > __position:
                media_items = args[__position]
                media_in_kwargs = False
            else:
                media_items = kwargs.get("media")
                media_in_kwargs = True
            if media_items is not None:
                items = media_items if isinstance(media_items, (list, tuple)) else [media_items]
                for item in items:
                    caption_text = getattr(item, "caption", None)
                    if not caption_text:
                        continue
                    item_kwargs = {
                        "parse_mode": getattr(item, "parse_mode", None),
                        "caption_entities": getattr(item, "caption_entities", None),
                        "_bot": self,
                    }
                    updated = _apply_custom_emoji(caption_text, item_kwargs, caption=True)
                    try:
                        item.caption = updated
                        if "caption_entities" in item_kwargs:
                            item.caption_entities = item_kwargs["caption_entities"]
                    except Exception:
                        log.debug("Could not update media caption for custom emoji", exc_info=True)
            if media_in_kwargs:
                kwargs["media"] = media_items
            else:
                args[__position] = media_items
            return await __original(self, *args, **kwargs)

        setattr(Bot, method_name, wrapped_media)

    Bot._elisha_emoji_replacement_installed = True




# ---------------------------------------------------------------------------
# PREMIUM EMOJI SELECTION PANEL
# ---------------------------------------------------------------------------

def _emoji_selection_catalog(data: dict[str, Any]) -> list[dict[str, str]]:
    """Return every imported custom emoji, preserving pack/import order."""
    catalog: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    for pack in (data.get("emoji_packs") or {}).values():
        for item in pack.get("items", []):
            custom_id = str(item.get("custom_emoji_id") or "")
            alt = str(item.get("alt") or "✨")
            key = (custom_id, alt)
            if custom_id and key not in seen:
                catalog.append({"custom_emoji_id": custom_id, "alt": alt})
                seen.add(key)

    # Keep older mappings visible if their pack record is unavailable.
    for alt, custom_id in (data.get("emoji_replacements") or {}).items():
        key = (str(custom_id), str(alt))
        if key[0] and key not in seen:
            catalog.append({"custom_emoji_id": key[0], "alt": key[1]})
            seen.add(key)

    return catalog



# Each page contains up to 50 custom emoji variants. Variants with the same
# visible Unicode emoji are kept together and retain their import order.
EMOJI_SELECTOR_PAGE_SIZE = 50


def _emoji_selection_groups(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Group imported premium variants by their visible/base emoji in import order."""
    groups: list[dict[str, Any]] = []
    by_alt: dict[str, dict[str, Any]] = {}

    for item in _emoji_selection_catalog(data):
        alt = str(item.get("alt") or "✨")
        group = by_alt.get(alt)
        if group is None:
            group = {"alt": alt, "items": []}
            by_alt[alt] = group
            groups.append(group)
        group["items"].append(item)

    return groups


def _emoji_selection_pages(data: dict[str, Any]) -> list[list[dict[str, Any]]]:
    """Paginate whole emoji groups; never split similar variants across pages."""
    groups = _emoji_selection_groups(data)
    pages: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    current_size = 0

    for group in groups:
        group_size = len(group["items"])
        if current and current_size + group_size > EMOJI_SELECTOR_PAGE_SIZE:
            pages.append(current)
            current = []
            current_size = 0
        current.append(group)
        current_size += group_size

    if current:
        pages.append(current)

    return pages or [[]]


def _emoji_selection_page_count(data: dict[str, Any]) -> int:
    return len(_emoji_selection_pages(data))


def _emoji_selection_page_variants(
    data: dict[str, Any], page: int = 0
) -> list[dict[str, Any]]:
    pages = _emoji_selection_pages(data)
    page = max(0, min(int(page), len(pages) - 1))
    variants: list[dict[str, Any]] = []
    for group in pages[page]:
        total = len(group["items"])
        for variant_index, item in enumerate(group["items"], start=1):
            variants.append({
                **item,
                "group_alt": group["alt"],
                "variant_index": variant_index,
                "variant_total": total,
            })
    return variants


def _emoji_selection_markup(data: dict[str, Any], page: int = 0) -> InlineKeyboardMarkup:
    """Show premium variants together, with the active variant marked ON."""
    pages = _emoji_selection_pages(data)
    page_count = len(pages)
    page = max(0, min(int(page), page_count - 1))
    variants = _emoji_selection_page_variants(data, page)
    replacements = data.get("emoji_replacements") or {}

    rows = []
    row = []
    for item in variants:
        alt = item["group_alt"]
        custom_id = item["custom_emoji_id"]
        active = replacements.get(alt) == custom_id
        label = (
            f"{'🟢' if active else '⚪'} {alt} "
            f"{item['variant_index']}/{item['variant_total']}"
        )
        row.append(InlineKeyboardButton(
            text=label,
            callback_data=f"pem:pick:{item['custom_emoji_id']}:{page}",
            icon_custom_emoji_id=custom_id,
        ))
        if len(row) == 2:
            rows.append(row)
            row = []

    if row:
        rows.append(row)

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(
            text="⬅️ Previous",
            callback_data=f"pem:page:{page - 1}",
        ))
    nav.append(InlineKeyboardButton(
        text=f"📄 {page + 1}/{page_count}",
        callback_data="pem:noop",
    ))
    if page + 1 < page_count:
        nav.append(InlineKeyboardButton(
            text="Next ➡️",
            callback_data=f"pem:page:{page + 1}",
        ))
    rows.append(nav)

    return InlineKeyboardMarkup(rows)


def _emoji_selection_text(data: dict[str, Any], page: int = 0) -> str:
    catalog = _emoji_selection_catalog(data)
    groups = _emoji_selection_groups(data)
    pages = _emoji_selection_pages(data)
    replacements = data.get("emoji_replacements") or {}
    active_count = sum(
        1 for alt, custom_id in replacements.items()
        if any(
            item["group_alt"] == alt and item["custom_emoji_id"] == custom_id
            for item in _emoji_selection_page_variants(data, page)
        )
    )
    # Count all active mappings, not just the current page.
    active_count = len(replacements)
    master_on = bool(data.get("emoji_replacement_enabled"))
    master_label = "ON" if master_on else "PAUSED"
    page = max(0, min(int(page), len(pages) - 1))
    page_groups = pages[page]
    page_variant_count = sum(len(group["items"]) for group in page_groups)
    group_summary = "  ".join(
        f"{group['alt']} ×{len(group['items'])}" for group in page_groups[:12]
    )
    if len(page_groups) > 12:
        group_summary += f"  … +{len(page_groups) - 12} groups"

    return (
        "<b>✨ ELISHA PREMIUM EMOJI SELECTOR</b>\n\n"
        f"📚 Premium variants: <b>{len(catalog)}</b>\n"
        f"🔤 Similar-emoji groups: <b>{len(groups)}</b>\n"
        f"🟢 Selected replacements: <b>{active_count}</b>\n"
        f"⚙️ Global replacement: <b>{master_label}</b>\n"
        f"📄 Page: <b>{page + 1}/{len(pages)}</b> "
        f"(<b>{page_variant_count}</b> variants; target 50)\n\n"
        "<b>Variants are grouped in import sequence.</b>\n"
        "Each group stays together on one page. Tap the premium variant you want "
        "to use for that base emoji.\n"
        "🟢 = currently selected  •  ⚪ = available alternative\n\n"
        f"<b>Groups on this page:</b>\n{group_summary}\n\n"
        "Selecting another variant replaces the previous choice for that emoji. "
        "Tap the selected one again to turn that emoji replacement OFF."
    )


async def _show_emoji_selection_panel(message) -> None:
    data = _load()
    catalog = _emoji_selection_catalog(data)
    if not catalog:
        await message.reply_text(
            '✨ No custom emojis have been imported yet.\n\n'
            'first custom emoji pack link bhejo aur usko reply karke '
            "/Replaceemoji bhejo."
        )
        return

    await message.reply_text(
        _emoji_selection_text(data, page=0),
        reply_markup=_emoji_selection_markup(data, page=0),
        parse_mode="HTML",
    )


async def emoji_selection_callback(update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Navigate grouped pages or choose one premium variant for a base emoji."""
    query = update.callback_query
    if not query:
        return

    user = query.from_user
    if not user or user.id not in OWNER_IDS:
        await query.answer("Owner only.", show_alert=True)
        return

    message = query.message
    if not message or getattr(getattr(message, "chat", None), "type", None) != "private":
        await query.answer("Use the emoji selector in Elisha's DM.", show_alert=True)
        return

    callback_data = str(query.data or "")
    data = _load()
    pages = _emoji_selection_pages(data)
    page_count = len(pages)

    page_match = re.fullmatch(r"pem:page:(\d+)", callback_data)
    if page_match:
        page = int(page_match.group(1))
        if page < 0 or page >= page_count:
            await query.answer("Page unavailable.", show_alert=True)
            return
        await query.answer(f"Page {page + 1}/{page_count}")
        await query.edit_message_text(
            _emoji_selection_text(data, page=page),
            reply_markup=_emoji_selection_markup(data, page=page),
            parse_mode="HTML",
        )
        return

    if callback_data == "pem:noop":
        await query.answer()
        return

    pick_match = re.fullmatch(r"pem:pick:(\d+):(\d+)", callback_data)
    if not pick_match:
        await query.answer("Invalid selection.", show_alert=True)
        return

    custom_id = pick_match.group(1)
    page = int(pick_match.group(2))
    if page < 0 or page >= page_count:
        await query.answer("Page unavailable. Reopen /Replaceemoji.", show_alert=True)
        return

    variants = _emoji_selection_page_variants(data, page)
    item = next((entry for entry in variants if entry["custom_emoji_id"] == custom_id), None)
    if item is None:
        await query.answer("List changed. Reopen /Replaceemoji.", show_alert=True)
        return

    alt = item["group_alt"]
    replacements = data.setdefault("emoji_replacements", {})

    if replacements.get(alt) == custom_id:
        replacements.pop(alt, None)
        status = "OFF"
        if not replacements:
            data["emoji_replacement_enabled"] = False
    else:
        # Exactly one premium variant can be selected for each base emoji.
        replacements[alt] = custom_id
        data["emoji_replacement_enabled"] = True
        status = "ON"

    _save(data)
    await query.answer(f"{alt} variant {item['variant_index']}/{item['variant_total']} {status}")
    try:
        await query.edit_message_text(
            _emoji_selection_text(data, page=page),
            reply_markup=_emoji_selection_markup(data, page=page),
            parse_mode="HTML",
        )
    except Exception:
        log.debug("Could not refresh emoji selection panel", exc_info=True)


async def replaceemoji_command(update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Import a replied custom-emoji message/pack and activate global replacement."""
    if not await _owner_allowed(update, context):
        return
    message = update.effective_message
    if not message:
        return
    if message.chat.type != "private":
        await message.reply_text("🔒 Please use /Replaceemoji in ELISHA's DM.")
        return

    args = [str(arg).strip() for arg in (context.args or [])]
    if args and args[0].lower() in {"off", "disable", "stop"}:
        data = _load()
        data["emoji_replacement_enabled"] = False
        _save(data)
        await message.reply_text("⏸ Premium Emoji Replacement OFF. Saved mapping safe hai.")
        return
    if args and args[0].lower() in {"on", "enable", "start"}:
        data = _load()
        if not data.get("emoji_replacements"):
            await message.reply_text('⚠️ First reply to a custom emoji message with /Replaceemoji.')
            return
        data["emoji_replacement_enabled"] = True
        _save(data)
        await message.reply_text(f"✅ Premium Emoji Replacement ON. {len(data['emoji_replacements'])} emoji mappings are active.")
        return

    target = message.reply_to_message
    if not target and args:
        target = message
    if not target:
        data = _load()
        if _emoji_selection_catalog(data):
            await _show_emoji_selection_panel(message)
        else:
            await message.reply_text(
                "✨ ELISHA PREMIUM EMOJI REPLACEMENT\n\n"
                "1. DM mein custom emoji pack link bhejo.\n"
                "2. Us link ko reply karke /Replaceemoji bhejo.\n\n"
                "Disable all: /Replaceemoji off\nEnable all selected: /Replaceemoji on",
            )
        return

    imported_items = []
    target_text = target.text or target.caption or ""
    entities = list(target.entities or []) + list(target.caption_entities or [])
    for entity in entities:
        if entity.type != MessageEntity.CUSTOM_EMOJI or not entity.custom_emoji_id:
            continue
        alt = _utf16_slice(target_text, entity.offset, entity.length) or "✨"
        imported_items.append({"custom_emoji_id": entity.custom_emoji_id, "alt": alt})

    pack_name = None
    candidate = " ".join(args) if args else target_text.strip()
    if not imported_items and not args:
        # Telegram may display a friendly label while storing the pack URL in a text_link entity.
        for entity in entities:
            if entity.type == MessageEntity.TEXT_LINK and getattr(entity, "url", None):
                pack_name = _short_name(entity.url)
                if pack_name:
                    break
    if not imported_items:
        pack_name = pack_name or _short_name(candidate)
        if pack_name:
            try:
                pack = await context.bot.get_sticker_set(name=pack_name)
                if getattr(pack, "sticker_type", "") != "custom_emoji":
                    await message.reply_text('⚠️ This is not a custom emoji pack. Please send a t.me/addemoji link.')
                    return
                imported_items = [
                    {"custom_emoji_id": getattr(sticker, "custom_emoji_id", None),
                     "alt": getattr(sticker, "emoji", None) or "✨"}
                    for sticker in pack.stickers if getattr(sticker, "custom_emoji_id", None)
                ]
                if not target.reply_to_message and args:
                    target = None
                pack_title = pack.title
            except TelegramError as exc:
                await message.reply_text(f"❌ Unable to import Telegram pack: {str(exc)[:300]}")
                return
        else:
            await message.reply_text(
                "⚠️ Replied message mein Telegram Premium Custom Emoji entities nahi mile.\n"
                "Custom emoji wala message reply karo, ya /Replaceemoji https://t.me/addemoji/PACK_NAME use karo."
            )
            return
    else:
        pack_title = "Custom emojis imported from replied message"

    data = _load()
    emoji_packs = data.setdefault("emoji_packs", {})
    bucket = emoji_packs.setdefault("__replaceemoji_imports__", {"title": "Replaceemoji imports", "items": []})
    seen_ids = {item.get("custom_emoji_id") for item in bucket.get("items", [])}
    replacements = data.setdefault("emoji_replacements", {})
    added = 0
    for item in imported_items:
        custom_id = item.get("custom_emoji_id")
        alt = str(item.get("alt") or "✨")
        if not custom_id or not alt:
            continue
        if custom_id not in seen_ids:
            bucket["items"].append({"custom_emoji_id": custom_id, "alt": alt})
            seen_ids.add(custom_id)
            added += 1
        # Latest imported pack takes priority for duplicate visible emoji.
        replacements[alt] = str(custom_id)
    data["emoji_replacement_enabled"] = bool(replacements)
    _save(data)
    await message.reply_text(
        "<b>✅ PREMIUM EMOJI REPLACEMENT ACTIVATED</b>\n\n"
        f"📦 Pack: {pack_title}\n"
        f"➕ New custom emoji IDs: {added}\n"
        f"🔁 Active emoji mappings: {len(replacements)}\n\n"
        "Matching emojis in ELISHA's supported outgoing messages and captions will now automatically render as Premium Custom Emojis.\n"
        "⏸ Disable: /Replaceemoji off",
        parse_mode="HTML",
    )

def register_premium_pack_handlers(application) -> None:
    install_global_emoji_replacement()
    for name, callback in (
        ("addpack", addpack_command),
        ("addemojipack", addemojipack_command),
        ("mypacks", mypacks_command),
        ("delpack", delpack_command),
        ("premiumreact", premiumreact_command),
        ("premiumsticker", premiumsticker_command),
        ("replaceemoji", replaceemoji_command),
    ):
        application.add_handler(CommandHandler(name, callback, filters=None), group=-4)
    application.add_handler(
        CallbackQueryHandler(emoji_selection_callback, pattern=r"^pem:(?:pick:\d+:\d+|toggle:\d+(?::\d+)?|page:\d+|noop)$"),
        group=-4,
    )

