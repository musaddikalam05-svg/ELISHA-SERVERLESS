"""Read quiz questions from one configured Telegram forum topic and DM answers.

Configuration (environment variables):
  ELISHA_QUIZ_READER_CHAT_ID       target group/supergroup ID
  ELISHA_QUIZ_READER_TOPIC_ID      target forum message_thread_id
  ELISHA_QUIZ_READER_TOPIC_NAME    label used in owner DMs
  ELISHA_QUIZ_READER_OWNER_ID      optional DM recipient (defaults to bot owner)
  ELISHA_QUIZ_READER_TEXT_MODEL    optional text model
  ELISHA_QUIZ_READER_VISION_MODEL  optional vision model
  ELISHA_QUIZ_READER_VERIFY_MODEL  optional independent text verifier

The handler is intentionally inert unless both target chat and topic IDs are set.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
import time
from threading import Lock
from pathlib import Path
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import ApplicationHandlerStop, CallbackQueryHandler, ContextTypes

from app.services.api_key_manager import get_api_keys

logger = logging.getLogger(__name__)

DEFAULT_OWNER_ID = 8949872235
DEFAULT_TEXT_MODEL = "qwen/qwen3.8-27b"
DEFAULT_VISION_MODEL = "qwen/qwen3.8-27b"
DEFAULT_VERIFY_MODEL = "openai/gpt-oss-120b"
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MIN_CONFIDENCE = 0.95
_GROQ_COOLDOWN_UNTIL = 0.0
_GROQ_KEY_ROTATION_INDEX = 0
_GROQ_KEY_ROTATION_LOCK = Lock()

QUESTION_NUMBER_RE = re.compile(
    r"(?im)(?:\bquestion\s*#?\s*|\bq\s*\.?\s*)(\d{1,3})\b|^\s*(\d{1,3})\s*[.)]",
)


def _int_env(name: str) -> int | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        logger.error("Invalid integer for %s; quiz reader remains disabled.", name)
        return None


def _config_path() -> Path:
    # app/handlers/quiz_reader.py -> project root/app/data/quiz_reader_config.json
    return Path(__file__).resolve().parents[1] / "data" / "quiz_reader_config.json"


def _load_saved_config() -> dict[str, Any] | None:
    path = _config_path()
    try:
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
        return value if isinstance(value, dict) else None
    except FileNotFoundError:
        return None
    except Exception as exc:
        logger.warning("Quiz reader config could not be read (error=%s).", type(exc).__name__)
        return None


def _save_config(value: dict[str, Any]) -> None:
    path = _config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    with temp_path.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(temp_path, path)




def _configured_topics(saved: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Return normalized topic entries; legacy single-topic config remains supported."""
    if not isinstance(saved, dict):
        return []
    raw = saved.get("topics")
    result: list[dict[str, Any]] = []
    seen: set[int] = set()
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            try:
                topic_id = int(item.get("topic_id"))
            except (TypeError, ValueError):
                continue
            name = str(item.get("topic_name") or f"Topic {topic_id}").replace("\n", " ").strip()[:80]
            if topic_id > 0 and topic_id not in seen:
                result.append({"topic_id": topic_id, "topic_name": name or f"Topic {topic_id}"})
                seen.add(topic_id)
    if not result:
        try:
            topic_id = int(saved.get("topic_id"))
        except (TypeError, ValueError):
            topic_id = 0
        if topic_id > 0:
            name = str(saved.get("topic_name") or f"Topic {topic_id}").replace("\n", " ").strip()[:80]
            result.append({"topic_id": topic_id, "topic_name": name or f"Topic {topic_id}"})
    return result


def _settings() -> dict[str, Any] | None:
    saved = _load_saved_config()
    if saved is not None:
        if saved.get("enabled") is not True:
            return None
        try:
            chat_id = int(saved["chat_id"])
            owner_id = int(saved.get("owner_id") or _int_env("ELISHA_QUIZ_READER_OWNER_ID") or DEFAULT_OWNER_ID)
        except (KeyError, TypeError, ValueError):
            return None
        topics = _configured_topics(saved)
        if chat_id == 0 or not topics:
            return None
        primary = topics[0]
        return {
            "chat_id": chat_id,
            "topic_id": int(primary["topic_id"]),
            "topic_name": str(primary["topic_name"]),
            "topics": topics,
            "owner_id": owner_id,
            "text_model": os.getenv("ELISHA_QUIZ_READER_TEXT_MODEL", DEFAULT_TEXT_MODEL).strip() or DEFAULT_TEXT_MODEL,
            "vision_model": os.getenv("ELISHA_QUIZ_READER_VISION_MODEL", DEFAULT_VISION_MODEL).strip() or DEFAULT_VISION_MODEL,
            "verify_model": os.getenv("ELISHA_QUIZ_READER_VERIFY_MODEL", DEFAULT_VERIFY_MODEL).strip() or DEFAULT_VERIFY_MODEL,
        }

    chat_id = _int_env("ELISHA_QUIZ_READER_CHAT_ID")
    topic_id = _int_env("ELISHA_QUIZ_READER_TOPIC_ID")
    if chat_id is None or topic_id is None or chat_id == 0 or topic_id <= 0:
        return None
    topic_name = os.getenv("ELISHA_QUIZ_READER_TOPIC_NAME", "Quiz Topic").strip() or "Quiz Topic"
    return {
        "chat_id": chat_id,
        "topic_id": topic_id,
        "topic_name": topic_name,
        "topics": [{"topic_id": topic_id, "topic_name": topic_name}],
        "owner_id": _int_env("ELISHA_QUIZ_READER_OWNER_ID") or DEFAULT_OWNER_ID,
        "text_model": os.getenv("ELISHA_QUIZ_READER_TEXT_MODEL", DEFAULT_TEXT_MODEL).strip() or DEFAULT_TEXT_MODEL,
        "vision_model": os.getenv("ELISHA_QUIZ_READER_VISION_MODEL", DEFAULT_VISION_MODEL).strip() or DEFAULT_VISION_MODEL,
        "verify_model": os.getenv("ELISHA_QUIZ_READER_VERIFY_MODEL", DEFAULT_VERIFY_MODEL).strip() or DEFAULT_VERIFY_MODEL,
    }



def _owner_id(context: ContextTypes.DEFAULT_TYPE) -> int:
    configured = context.application.bot_data.get("owner_ids")
    if isinstance(configured, (set, list, tuple)) and configured:
        try:
            return int(next(iter(configured)))
        except (TypeError, ValueError):
            pass
    return _int_env("ELISHA_QUIZ_READER_OWNER_ID") or DEFAULT_OWNER_ID


async def quiz_reader_setup_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Start owner-only private-chat setup wizard."""
    user = update.effective_user
    logger.warning(
    "QUIZ_READER_DEBUG user=%s chat_type=%s state=%s owner=%s",
    getattr(user, "id", None),
    getattr(update.effective_chat, "type", None),
    context.user_data.get("quiz_reader_setup_state"),
    _owner_id(context),
)
    message = update.effective_message
    chat = update.effective_chat
    if not user or not message or not chat or chat.type != "private":
        return
    if user.id != _owner_id(context):
        await message.reply_text('⛔ Only the bot owner can run this setup command.')
        return
    context.user_data["quiz_reader_setup_state"] = "chat_id"
    await message.reply_text(
        "🧩 *Quiz Reader Setup*\n\n"
        "Step 1/3 — send the target group's numeric Chat ID.\n"
        "Run `/quizreaderid` inside the target Forum Topic to get its ID; the bot will send the IDs to your DM.\n\n"
        "Send /quizreadercancel to cancel.",
        parse_mode="Markdown",
    )




async def _quiz_reader_setup_text_inner(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle owner DM setup, add-topic wizard, and group/topic changes."""
    user = update.effective_user
    message = update.effective_message
    chat = update.effective_chat
    state = context.user_data.get("quiz_reader_setup_state")

    if not user or not message or not chat or chat.type != "private" or not state:
        return
    if user.id != _owner_id(context):
        context.user_data.pop("quiz_reader_setup_state", None)
        context.user_data.pop("quiz_reader_setup_values", None)
        return

    value = (message.text or "").strip()
    values = context.user_data.setdefault("quiz_reader_setup_values", {})
    mode = values.get("mode", "initial")

    if state in {"chat_id", "topic_id"}:
        try:
            number = int(value)
        except ValueError:
            await message.reply_text('❌ Please send a numeric ID, or send /quizreadercancel to abort setup.')
            return

        if state == "chat_id":
            if number >= 0:
                await message.reply_text('❌ Group Chat ID must be negative. Please try again.')
                return
            if mode == "change_group":
                saved = _load_saved_config() or {}
                saved["chat_id"] = number
                saved["enabled"] = True
                saved["owner_id"] = user.id
                try:
                    _save_config(saved)
                except Exception as exc:
                    logger.exception("Quiz Reader group update failed (%s).", type(exc).__name__)
                    await message.reply_text('❌ Failed to save configuration. Please check the logs.')
                    return
                context.user_data.pop("quiz_reader_setup_state", None)
                context.user_data.pop("quiz_reader_setup_values", None)
                topics = _configured_topics(saved)
                await message.reply_text(
                    '✅ Group ID updated. Existing topics have been preserved.\n\n'
                    f"🆔 Group ID: {saved['chat_id']}\n"
                    f"📚 Registered topics: {len(topics)}"
                )
                return
            values["chat_id"] = number
            context.user_data["quiz_reader_setup_state"] = "topic_id"
            await message.reply_text("Step 2/3 — send the target Forum Topic's numeric Topic ID (positive number).")
            return

        if number <= 0:
            await message.reply_text('❌ Topic ID must be a positive number. Please try again.')
            return
        values["topic_id"] = number
        context.user_data["quiz_reader_setup_state"] = "topic_name"
        await message.reply_text('Send the topic title, for example: Cell: The Unit of Life')
        return

    if state == "topic_name":
        if not value:
            await message.reply_text('❌ Topic title cannot be empty. Please try again.')
            return
        saved = _load_saved_config() or {}
        chat_id = values.get("chat_id", saved.get("chat_id"))
        topic_id = values.get("topic_id")
        if chat_id is None or topic_id is None:
            await message.reply_text('❌ Group ID or Topic ID is missing. Run /quizreadercancel and restart setup.')
            return

        topic_name = value.replace("\n", " ")[:80].strip()
        topics = _configured_topics(saved)
        if mode == "add_topic":
            if int(topic_id) in {int(t["topic_id"]) for t in topics}:
                await message.reply_text(
                    f"❌ Topic ID {topic_id} is already registered. Run /quizreadercancel and choose Add Topic to register a new ID."
                )
                context.user_data.pop("quiz_reader_setup_state", None)
                context.user_data.pop("quiz_reader_setup_values", None)
                return
            topics.append({"topic_id": int(topic_id), "topic_name": topic_name})
        else:
            # Initial setup / Change Topic deliberately sets a single topic.
            topics = [{"topic_id": int(topic_id), "topic_name": topic_name}]

        config = dict(saved)
        config.update({
            "enabled": True,
            "chat_id": int(chat_id),
            "topic_id": int(topics[0]["topic_id"]),
            "topic_name": str(topics[0]["topic_name"]),
            "topics": topics,
            "owner_id": user.id,
        })
        try:
            _save_config(config)
        except Exception as exc:
            logger.exception("Quiz Reader config save failed (%s).", type(exc).__name__)
            await message.reply_text('❌ Failed to save configuration. Please check the logs.')
            return

        context.user_data.pop("quiz_reader_setup_state", None)
        context.user_data.pop("quiz_reader_setup_values", None)
        action_label = 'Topic added successfully' if mode == "add_topic" else "Quiz Reader enabled!"
        await message.reply_text(
            f"✅ {action_label}\n\n"
            f"🆔 Group ID: {config['chat_id']}\n"
            f"📚 Registered topics: {len(topics)}\n"
            + "\n".join(f"• {t['topic_name']} (ID: {t['topic_id']})" for t in topics)
        )


async def quiz_reader_setup_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle owner setup replies before other generic private-text handlers."""
    user = update.effective_user
    chat = update.effective_chat
    message = update.effective_message
    state = context.user_data.get("quiz_reader_setup_state")

    logger.warning(
        "QUIZ_READER_TEXT_ENTER user=%s chat_type=%s state=%s text=%r",
        getattr(user, "id", None),
        getattr(chat, "type", None),
        state,
        ((message.text or "")[:100] if message else None),
    )

    is_owner_setup = bool(
        user
        and chat
        and chat.type == "private"
        and state
        and user.id == _owner_id(context)
    )

    if not is_owner_setup:
        await _quiz_reader_setup_text_inner(update, context)
        return

    try:
        await _quiz_reader_setup_text_inner(update, context)
        logger.warning(
            "QUIZ_READER_TEXT_OK user=%s state_after=%s",
            user.id,
            context.user_data.get("quiz_reader_setup_state"),
        )
    except Exception:
        logger.exception(
            "QUIZ_READER_SETUP_UNHANDLED user=%s state=%s",
            user.id,
            context.user_data.get("quiz_reader_setup_state"),
        )
        try:
            await message.reply_text(
                "❌ Quiz Reader setup mein unexpected error aaya. "
                'Error recorded in bot.log. Please try again or send /quizreadercancel.'
            )
        except Exception:
            logger.exception("QUIZ_READER_SETUP_ERROR_REPLY_FAILED user=%s", user.id)
    finally:
        # Prevent other generic DM text handlers from consuming setup replies.
        raise ApplicationHandlerStop


async def quiz_reader_cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    message = update.effective_message
    chat = update.effective_chat
    if not user or not message or not chat or chat.type != "private":
        return
    if user.id != _owner_id(context):
        return
    context.user_data.pop("quiz_reader_setup_state", None)
    context.user_data.pop("quiz_reader_setup_values", None)
    await message.reply_text('Setup cancelled. Existing configuration remains unchanged.')





def _quiz_reader_menu_markup(enabled: bool) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("➕ Add Topic", callback_data="qrl:add_topic"),
         InlineKeyboardButton("📋 Manage Topics", callback_data="qrl:manage_topics")],
        [InlineKeyboardButton("🔄 Refresh", callback_data="qrl:refresh")],
        [InlineKeyboardButton("🏘️ Change Group", callback_data="qrl:change_group")],
        [InlineKeyboardButton("🧵 Change Topic", callback_data="qrl:change_topic")],
    ]
    if enabled:
        rows.append([InlineKeyboardButton("🔴 Disable Reader", callback_data="qrl:disable")])
    else:
        rows.append([InlineKeyboardButton("🟢 Enable Reader", callback_data="qrl:enable")])
    return InlineKeyboardMarkup(rows)



def _quiz_reader_menu_text() -> tuple[str, bool]:
    saved = _load_saved_config() or {}
    enabled = saved.get("enabled") is True
    try:
        chat_id = int(saved["chat_id"])
        topics = _configured_topics(saved)
        configured = bool(topics)
    except (KeyError, TypeError, ValueError):
        chat_id, topics, configured = None, [], False
    active = enabled and configured and chat_id is not None
    status = "🟢 Enabled" if active else "🔴 Disabled / not configured"
    topic_lines = "\n".join(
        f"• {t['topic_name']} (ID: {t['topic_id']})" for t in topics
    ) or "• Not configured"
    text = (
        "📋 Quiz Reader Settings\n\n"
        f"Status: {status}\n"
        f"🆔 Group ID: {chat_id if chat_id is not None else 'Not set'}\n"
        f"📚 Registered topics ({len(topics)}):\n{topic_lines}\n\n"
        "Use Add Topic to register another Forum Topic, or Manage Topics to remove one."
    )
    return text, active



async def quiz_reader_list_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    user = update.effective_user
    message = update.effective_message
    chat = update.effective_chat
    if not user or not message or not chat or chat.type != "private":
        return
    if user.id != _owner_id(context):
        await message.reply_text('⛔ Only the bot owner can access this menu.')
        return
    text, enabled = _quiz_reader_menu_text()
    await message.reply_text(text, reply_markup=_quiz_reader_menu_markup(enabled))



async def quiz_reader_list_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    user = update.effective_user
    if not query or not user:
        return
    if user.id != _owner_id(context):
        await query.answer('Only the bot owner can access this menu.', show_alert=True)
        return

    action = (query.data or "").removeprefix("qrl:")
    await query.answer()

    if action in {"change", "change_group"}:
        context.user_data["quiz_reader_setup_values"] = {"mode": "change_group"}
        context.user_data["quiz_reader_setup_state"] = "chat_id"
        await query.edit_message_text(
            "🏘️ Change Group\n\nEnter the numeric Chat ID of the target group.\n"
            "Existing topic list preserve rahegi.\n\nCancel: /quizreadercancel"
        )
        return

    if action == "add_topic":
        saved = _load_saved_config() or {}
        try:
            chat_id = int(saved["chat_id"])
        except (KeyError, TypeError, ValueError):
            await query.edit_message_text('❌ Please set the Quiz Reader group first (/quizreader).')
            return
        context.user_data["quiz_reader_setup_values"] = {"mode": "add_topic", "chat_id": chat_id}
        context.user_data["quiz_reader_setup_state"] = "topic_id"
        await query.edit_message_text(
            "➕ Add Forum Topic\n\nCurrent group preserve rahega.\n"
            "Send the new topic's numeric Topic ID, then send its name.\n\n"
            "Cancel: /quizreadercancel"
        )
        return

    if action == "manage_topics":
        saved = _load_saved_config() or {}
        topics = _configured_topics(saved)
        if not topics:
            await query.edit_message_text(
                'No topics are currently registered.',
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("➕ Add Topic", callback_data="qrl:add_topic"),
                    InlineKeyboardButton("↩️ Back", callback_data="qrl:refresh"),
                ]]),
            )
            return
        rows = []
        for topic in topics:
            rows.append([InlineKeyboardButton(
                f"🗑️ {topic['topic_name'][:35]} · {topic['topic_id']}",
                callback_data=f"qrl:remove_topic:{topic['topic_id']}",
            )])
        rows.append([
            InlineKeyboardButton("➕ Add Topic", callback_data="qrl:add_topic"),
            InlineKeyboardButton("↩️ Back", callback_data="qrl:refresh"),
        ])
        await query.edit_message_text(
            "📋 Manage Quiz Reader Topics\n\nTap a topic to remove it. Last topic cannot be removed; add another first.",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if action.startswith("remove_topic:"):
        try:
            topic_id = int(action.split(":", 1)[1])
        except ValueError:
            await query.edit_message_text("❌ Invalid topic ID.")
            return
        saved = _load_saved_config() or {}
        topics = _configured_topics(saved)
        if len(topics) <= 1:
            await query.edit_message_text(
                '⚠️ Cannot remove the last remaining topic. Add another topic first.',
                reply_markup=_quiz_reader_menu_markup(saved.get("enabled") is True),
            )
            return
        updated = [t for t in topics if int(t["topic_id"]) != topic_id]
        if len(updated) == len(topics):
            await query.edit_message_text('Topic list was not updated: this ID is not registered.')
            return
        saved["topics"] = updated
        saved["topic_id"] = int(updated[0]["topic_id"])
        saved["topic_name"] = str(updated[0]["topic_name"])
        try:
            _save_config(saved)
        except Exception as exc:
            logger.exception("Quiz Reader topic removal failed (%s).", type(exc).__name__)
            await query.edit_message_text('❌ Failed to save configuration. Please check the logs.')
            return
        rows = [[InlineKeyboardButton(
            f"🗑️ {t['topic_name'][:35]} · {t['topic_id']}",
            callback_data=f"qrl:remove_topic:{t['topic_id']}",
        )] for t in updated]
        rows.append([
            InlineKeyboardButton("➕ Add Topic", callback_data="qrl:add_topic"),
            InlineKeyboardButton("↩️ Back", callback_data="qrl:refresh"),
        ])
        await query.edit_message_text(
            f"✅ Topic {topic_id} removed.\n\n📋 Remaining topics: {len(updated)}",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if action == "change_topic":
        saved = _load_saved_config() or {}
        try:
            chat_id = int(saved["chat_id"])
        except (KeyError, TypeError, ValueError):
            await query.edit_message_text('❌ No valid Group ID found. Set the Group ID first via Change Group.')
            return
        context.user_data["quiz_reader_setup_values"] = {"mode": "change_topic", "chat_id": chat_id}
        context.user_data["quiz_reader_setup_state"] = "topic_id"
        await query.edit_message_text(
            "🧵 Change Topic\n\nCurrent Group ID preserve rahegi.\n"
            "Enter the new topic ID. This will set the topic list to a single topic.\n\n"
            "Cancel: /quizreadercancel"
        )
        return

    if action == "enable":
        saved = _load_saved_config() or {}
        try:
            int(saved["chat_id"])
            if not _configured_topics(saved):
                raise ValueError("No topics")
        except (KeyError, TypeError, ValueError):
            await query.edit_message_text('❌ Complete saved settings not found. Configure them via Change Group/Topic.')
            return
        saved["enabled"] = True
        saved["owner_id"] = _owner_id(context)
        try:
            _save_config(saved)
        except Exception as exc:
            logger.exception("Quiz Reader enable failed (%s).", type(exc).__name__)
            await query.edit_message_text('❌ Failed to save configuration. Please check the logs.')
            return
        text, enabled = _quiz_reader_menu_text()
        await query.edit_message_text(text, reply_markup=_quiz_reader_menu_markup(enabled))
        return

    if action == "disable":
        await query.edit_message_text(
            "⚠️ Quiz Reader disable karna hai?\nExisting settings save rahengi.",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("✅ Confirm Disable", callback_data="qrl:confirm_disable"),
                InlineKeyboardButton("↩️ Cancel", callback_data="qrl:refresh"),
            ]]),
        )
        return

    if action == "confirm_disable":
        try:
            saved = _load_saved_config() or {}
            saved["enabled"] = False
            saved["owner_id"] = _owner_id(context)
            _save_config(saved)
        except Exception as exc:
            logger.exception("Quiz Reader menu disable failed (%s).", type(exc).__name__)
            await query.edit_message_text('❌ Failed to save configuration. Please check the logs.')
            return
        context.user_data.pop("quiz_reader_setup_state", None)
        context.user_data.pop("quiz_reader_setup_values", None)
        await query.edit_message_text('🔴 Quiz Reader disabled. Open /quizreaderlist anytime to reconfigure.')
        return

    text, enabled = _quiz_reader_menu_text()
    await query.edit_message_text(text, reply_markup=_quiz_reader_menu_markup(enabled))




async def quiz_reader_status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    message = update.effective_message
    chat = update.effective_chat
    if not user or not message or not chat or chat.type != "private":
        return
    if user.id != _owner_id(context):
        return
    settings = _settings()
    if settings is None:
        await message.reply_text('🔴 Quiz Reader is currently disabled. Send /quizreader to set it up.')
        return
    topics = settings["topics"]
    topic_lines = "\n".join(
        f"• {t['topic_name']} (ID: {t['topic_id']})" for t in topics
    )
    await message.reply_text(
        "🟢 *Quiz Reader active hai*\n\n"
        f"🆔 Group ID: `{settings['chat_id']}`\n"
        f"📚 Topics ({len(topics)}):\n{topic_lines}\n\n"
        "Menu: /quizreaderlist\nReconfigure: /quizreader\nDisable: /quizreaderoff",
        parse_mode="Markdown",
    )



async def quiz_reader_off_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    message = update.effective_message
    chat = update.effective_chat
    if not user or not message or not chat or chat.type != "private":
        return
    if user.id != _owner_id(context):
        return
    try:
        saved = _load_saved_config() or {}
        saved["enabled"] = False
        saved["owner_id"] = user.id
        _save_config(saved)
    except Exception as exc:
        logger.exception("Quiz reader disable save failed (error=%s).", type(exc).__name__)
        await message.reply_text("❌ Could not save configuration.")
        return
    context.user_data.pop("quiz_reader_setup_state", None)
    context.user_data.pop("quiz_reader_setup_values", None)
    await message.reply_text('🔴 Quiz Reader disabled. Send /quizreader to set it up.')


async def quiz_reader_id_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send group/forum-topic IDs to the owner DM when run inside a topic."""
    user = update.effective_user
    message = update.effective_message
    chat = update.effective_chat
    if not user or not message or not chat or user.id != _owner_id(context):
        return
    if chat.type not in {"group", "supergroup"}:
        await message.reply_text('Send /quizreaderid inside the target Forum Topic of your group.')
        return
    topic_id = getattr(message, "message_thread_id", None)
    if not topic_id:
        await message.reply_text('❌ This message is not inside a Forum Topic. Send /quizreaderid inside the desired topic.')
        return
    topic_name = "Forum Topic"
    try:
        await context.bot.send_message(
            chat_id=user.id,
            text=(
                "🧩 *Quiz Reader IDs*\n\n"
                f"Group Chat ID: `{chat.id}`\n"
                f"Forum Topic ID: `{topic_id}`\n\n"
                'Enter these IDs in the `/quizreader` setup wizard.'
            ),
            parse_mode="Markdown",
        )
        await message.reply_text('✅ Group and Topic IDs have been sent to your DM.')
    except TelegramError:
        await message.reply_text('Unable to deliver DM. First send /start to the bot in private chat, then try again.')


def _number_from_text(text: str) -> int | None:
    match = QUESTION_NUMBER_RE.search(text or "")
    if not match:
        return None
    value = match.group(1) or match.group(2)
    try:
        number = int(value)
        return number if number > 0 else None
    except (TypeError, ValueError):
        return None


def _fallback_number(context: ContextTypes.DEFAULT_TYPE, chat_id: int, topic_id: int) -> int:
    counters = context.application.bot_data.setdefault("quiz_reader_counters", {})
    key = f"{chat_id}:{topic_id}"
    counters[key] = int(counters.get(key, 0)) + 1
    return counters[key]


def _parse_json_response(raw: str) -> dict[str, Any] | None:
    """Parse JSON responses, including JSON wrapped in Markdown or extra text."""
    value = str(raw or "").strip()
    if not value:
        return None

    # Remove common Markdown code fences.
    value = re.sub(r"^\s*```(?:json)?\s*", "", value, flags=re.I)
    value = re.sub(r"\s*```\s*$", "", value)

    candidates = [value]

    # Try each plausible JSON object in the response.
    decoder = json.JSONDecoder()
    for index, char in enumerate(value):
        if char != "{":
            continue
        try:
            parsed, _ = decoder.raw_decode(value[index:])
        except (json.JSONDecodeError, TypeError, ValueError):
            continue
        if isinstance(parsed, dict):
            candidates.append(json.dumps(parsed))
            break

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except (json.JSONDecodeError, TypeError, ValueError):
            continue

        if not isinstance(parsed, dict):
            continue

        questions = parsed.get("questions")
        if isinstance(questions, list):
            return parsed

    return None


def _set_groq_cooldown(error_text: str) -> None:
    """Honor Groq retry hints so a busy topic does not hammer an exhausted quota."""
    global _GROQ_COOLDOWN_UNTIL
    text = str(error_text or "").lower()
    seconds = 60.0
    match = re.search(r"try again in\s+(?:(\d+)m)?\s*([\d.]+)s", text)
    if match:
        seconds = (int(match.group(1) or 0) * 60) + float(match.group(2))
    elif "tokens per day" in text or "tpd" in text:
        seconds = 300.0
    _GROQ_COOLDOWN_UNTIL = max(_GROQ_COOLDOWN_UNTIL, time.monotonic() + min(max(seconds, 15.0), 900.0))


def _groq_key_order():
    """Return configured Groq keys in round-robin order (never log key material)."""
    global _GROQ_KEY_ROTATION_INDEX
    keys = get_api_keys("groq")
    if not keys:
        logger.error("Quiz reader has no Groq API key configured.")
        return []
    with _GROQ_KEY_ROTATION_LOCK:
        start = _GROQ_KEY_ROTATION_INDEX % len(keys)
        _GROQ_KEY_ROTATION_INDEX = (start + 1) % len(keys)
    return keys[start:] + keys[:start]


def _groq_client_for_key(key: str):
    try:
        from groq import Groq
    except Exception:
        logger.exception("Quiz reader could not import the Groq SDK.")
        return None
    return Groq(api_key=key, timeout=25.0, max_retries=0)


def _is_org_otpm_limit(detail: str) -> bool:
    text = str(detail or "").lower()
    return "otpm" in text or ("organization" in text and "tokens per minute" in text)


def _is_rate_limit(detail: str) -> bool:
    text = str(detail or "").lower()
    return "429" in text or "rate_limit" in text or "rate limit" in text


def _ask_model_sync(
    *,
    prompt: str,
    model: str,
    image_data_url: str | None = None,
) -> dict[str, Any] | None:
    """Primary solve pass with round-robin key fallback and conservative output budget."""
    if time.monotonic() < _GROQ_COOLDOWN_UNTIL:
        logger.warning("QUIZ_READER_GROQ_COOLDOWN active; primary request deferred.")
        return None

    keys = _groq_key_order()
    if not keys:
        return None

    user_content: Any
    if image_data_url:
        user_content = [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": image_data_url}},
        ]
    else:
        user_content = prompt

    system = (
        "You are a careful NEET-level exam solver. Read the complete question and every option. "
        "For MCQs, independently solve before matching the result to the option text. "
        "For numerical problems, recompute the result and check units, signs, powers and rounding. "
        "For Biology/Chemistry/Physics, use standard NCERT/NEET-level facts and do not invent missing details. "
        "If the image/text is ambiguous, incomplete, or unreadable, return no question rather than guessing. "
        "Return only JSON: "
        '{"questions":[{"number":15,"question":"complete readable question with options when present",'
        '"answer":"D) acceleration","confidence":0.98}]} '
        "Use null for number if not visible. Confidence is an estimate, not proof; use below 0.95 "
        "if any meaningful uncertainty remains. Return an empty questions array if the input is not a question."
    )
    last_exc = None
    for slot, key in keys:
        client = _groq_client_for_key(key)
        if client is None:
            return None
        try:
            kwargs = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user_content},
                ],
                "max_tokens": 600,
                "response_format": {"type": "json_object"},
            }
            if model == "qwen/qwen3.8-27b":
                kwargs["reasoning_effort"] = "medium"
                kwargs["temperature"] = 1
                kwargs["top_p"] = 0.95
            else:
                kwargs["temperature"] = 0
            response = client.chat.completions.create(**kwargs)
            raw = response.choices[0].message.content or ""
            parsed = _parse_json_response(raw)
            if parsed is None:
                logger.warning("QUIZ_READER_PRIMARY_NON_JSON model=%s key_slot=%s", model, slot)
            return parsed
        except Exception as exc:
            last_exc = exc
            detail = " ".join(str(exc).split())[:500]
            logger.warning("Quiz reader primary attempt failed (model=%s key_slot=%s error=%s detail=%s).", model, slot, type(exc).__name__, detail)
            if _is_org_otpm_limit(detail):
                _set_groq_cooldown(detail)
                logger.warning("QUIZ_READER_ORG_OTPM_COOLDOWN; key fallback skipped because quota is organization-wide.")
                return None
            if _is_rate_limit(detail):
                continue
            # Authentication/key-specific failures can safely fall through to another configured key.
            if any(code in detail.lower() for code in ("401", "403", "invalid api key", "authentication")):
                continue
            break
    if last_exc is not None:
        detail = " ".join(str(last_exc).split())[:500]
        if _is_rate_limit(detail):
            _set_groq_cooldown(detail)
    return None


def _normal_answer(value: str) -> str:
    value = str(value or "").strip().lower()
    value = re.sub(r"^[\(\[]?([a-d])[\)\].:\s-]+", r"\1 ", value)
    value = re.sub(r"[\s\W_]+", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def _verify_answer_sync(*, question: str, candidate_answer: str, model: str) -> dict[str, Any] | None:
    """Independent verification pass with round-robin key fallback."""
    if time.monotonic() < _GROQ_COOLDOWN_UNTIL:
        logger.warning("QUIZ_READER_GROQ_COOLDOWN active; verification deferred.")
        return None
    keys = _groq_key_order()
    if not keys:
        return None
    system = (
        "You are an independent NEET answer verifier. Solve the supplied question yourself; "
        "do not assume the candidate is correct. Compare your independently derived answer with "
        "the candidate. For MCQs compare the option letter and option meaning. For numerical or "
        "short-answer questions compare the actual result and units. If the question lacks enough "
        "information, mark uncertain. Return only JSON with keys candidate_is_correct (boolean), "
        "correct_answer (string), confidence (number from 0 to 1)."
    )
    prompt = (
        "Question and all available options:\n" + question[:5000] +
        "\n\nCandidate answer:\n" + candidate_answer[:300] +
        "\n\nIndependently solve and verify."
    )
    last_exc = None
    for slot, key in keys:
        client = _groq_client_for_key(key)
        if client is None:
            return None
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=250,
                response_format={"type": "json_object"},
                reasoning_effort="low",
            )
            raw = response.choices[0].message.content or ""
            try:
                result = json.loads(raw)
            except (TypeError, ValueError, json.JSONDecodeError):
                result = _parse_json_response(raw)
            if not isinstance(result, dict):
                logger.warning("QUIZ_READER_VERIFY_NON_JSON")
                return None
            return result
        except Exception as exc:
            last_exc = exc
            detail = " ".join(str(exc).split())[:500]
            logger.warning("Quiz reader verification attempt failed (model=%s key_slot=%s error=%s detail=%s).", model, slot, type(exc).__name__, detail)
            if _is_org_otpm_limit(detail):
                _set_groq_cooldown(detail)
                logger.warning("QUIZ_READER_ORG_OTPM_COOLDOWN; verification key fallback skipped.")
                return None
            if _is_rate_limit(detail) or any(code in detail.lower() for code in ("401", "403", "invalid api key", "authentication")):
                continue
            break
    if last_exc is not None and _is_rate_limit(str(last_exc)):
        _set_groq_cooldown(str(last_exc))
    return None


def _looks_like_quiz_text(text: str) -> bool:
    """Cheap prefilter: avoid spending model tokens on ordinary topic chat."""
    value = (text or "").strip()
    if len(value) < 12:
        return False
    patterns = (
        r"\?", r"\bquestion\b", r"\b(?:which|what|calculate|find|determine|identify|select|choose)\b",
        r"\b(?:according to|how many|how much|what is the|name the)\b",
        r"(?im)^\s*(?:[A-D][).:]|\([A-D]\))\s+",
        r"(?im)^\s*(?:Q\s*\.?\s*\d{1,3}|\d{1,3}[.)])\s+",
    )
    return any(re.search(pattern, value, flags=re.I) for pattern in patterns)


async def _download_photo_data_url(message, context) -> str | None:
    photo = getattr(message, "photo", None)
    document = getattr(message, "document", None)
    file_id = None
    if photo:
        file_obj = photo[-1]
        if getattr(file_obj, "file_size", None) and file_obj.file_size > MAX_IMAGE_BYTES:
            logger.info("Quiz reader skipped oversized photo.")
            return None
        file_id = file_obj.file_id
    elif document and str(getattr(document, "mime_type", "")).lower().startswith("image/"):
        if getattr(document, "file_size", None) and document.file_size > MAX_IMAGE_BYTES:
            logger.info("Quiz reader skipped oversized image document.")
            return None
        file_id = document.file_id

    if not file_id:
        return None

    try:
        telegram_file = await context.bot.get_file(file_id)
        data = bytes(await telegram_file.download_as_bytearray())
        if not data or len(data) > MAX_IMAGE_BYTES:
            return None
        encoded = base64.b64encode(data).decode("ascii")
        mime_type = "image/jpeg"
        if document is not None:
            candidate = str(getattr(document, "mime_type", "") or "").lower()
            if candidate.startswith("image/"):
                mime_type = candidate
        return f"data:{mime_type};base64," + encoded
    except Exception as exc:
        logger.warning("Quiz reader image download failed (error=%s).", type(exc).__name__)
        return None


def _poll_payload(poll) -> tuple[str, list[str], str | None]:
    question = str(getattr(poll, "question", "") or "").strip()
    options = []
    for index, option in enumerate(getattr(poll, "options", []) or []):
        letter = chr(ord("A") + index)
        options.append(f"{letter}) {getattr(option, 'text', '')}")
    correct_id = getattr(poll, "correct_option_id", None)
    direct_answer = None
    if isinstance(correct_id, int) and 0 <= correct_id < len(options):
        direct_answer = chr(ord("A") + correct_id)
    return question, options, direct_answer


async def quiz_reader_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle new quiz-like content only in the configured group forum topic."""
    message = update.effective_message
    chat = update.effective_chat
    logger.warning(
        "QUIZ_READER_GROUP_ENTRY chat_id=%s chat_type=%s thread_id=%s "
        "has_text=%s has_poll=%s has_photo=%s",
        getattr(chat, "id", None),
        getattr(chat, "type", None),
        getattr(message, "message_thread_id", None),
        bool(getattr(message, "text", None) or getattr(message, "caption", None)),
        bool(getattr(message, "poll", None)),
        bool(getattr(message, "photo", None)),
    )

    settings = _settings()
    if settings is None:
        logger.warning("QUIZ_READER_SKIP reason=no_active_settings")
        return

    message = update.effective_message
    chat = update.effective_chat
    if message is None or chat is None or chat.type not in {"group", "supergroup"}:
        logger.warning("QUIZ_READER_SKIP reason=not_group_message")
        return
    if chat.id != settings["chat_id"]:
        logger.warning(
            "QUIZ_READER_SKIP reason=chat_mismatch actual=%s configured=%s",
            chat.id, settings["chat_id"],
        )
        return
    active_topic_id = getattr(message, "message_thread_id", None)

    # Telegram Forum General topic may arrive without message_thread_id.
    if active_topic_id is None:
        active_topic = next(
            (topic for topic in settings["topics"] if int(topic["topic_id"]) == 1),
            None,
        )
    else:
        active_topic = next(
            (topic for topic in settings["topics"]
             if int(topic["topic_id"]) == int(active_topic_id)),
            None,
        )
    if active_topic is None:
        logger.debug(
            "QUIZ_READER_SKIP reason=topic_mismatch actual=%s registered=%s",
            active_topic_id, [t["topic_id"] for t in settings["topics"]],
        )
        return
    active_topic_id = int(active_topic["topic_id"])
    active_topic_name = str(active_topic["topic_name"])

    processed = context.application.bot_data.setdefault("quiz_reader_processed_messages", {})
    processed_key = f"{chat.id}:{message.message_id}"
    if processed_key in processed:
        logger.debug("QUIZ_READER_SKIP reason=duplicate_message message_id=%s", message.message_id)
        return

    logger.warning(
        "QUIZ_READER_MATCH chat_id=%s topic_id=%s topic_name=%s",
        chat.id, active_topic_id, active_topic_name,
    )

    # Do not discard a message solely because Telegram marks its sender as a bot.
    # Some integrations may deliver bot-authored messages; process them when received.
    # Telegram Bot API still does not reliably deliver messages from other bots.
    user = update.effective_user

    raw_text = str(
        getattr(message, "text", None)
        or getattr(message, "caption", None)
        or ""
    ).strip()
    poll = getattr(message, "poll", None)
    image_data_url = None
    direct_poll_answer = None
    payload_parts: list[str] = []

    if poll is not None:
        poll_question, poll_options, direct_poll_answer = _poll_payload(poll)
        raw_text = poll_question or raw_text
        payload_parts.append("Telegram poll:")
        payload_parts.append(poll_question)
        payload_parts.extend(poll_options)
    elif getattr(message, "photo", None) or (
        getattr(message, "document", None)
        and str(getattr(message.document, "mime_type", "")).lower().startswith("image/")
    ):
        image_data_url = await _download_photo_data_url(message, context)
        if image_data_url is None:
            return
        payload_parts.append("Solve the quiz question(s) visible in this image.")
        if raw_text:
            payload_parts.append("Image caption/context: " + raw_text)
    else:
        if not raw_text:
            return
        if not _looks_like_quiz_text(raw_text):
            logger.debug("QUIZ_READER_SKIP reason=not_quiz_like_text")
            return
        payload_parts.append(raw_text)

    # A Telegram quiz poll can expose its answer key directly; avoid a model call.
    if direct_poll_answer:
        parsed = {
            "questions": [{
                "number": _number_from_text(raw_text),
                "answer": direct_poll_answer,
                "confidence": 1.0,
            }]
        }
    else:
        model = settings["vision_model"] if image_data_url else settings["text_model"]
        prompt = (
            "Solve the question(s) in this content, including screenshot/photo questions. "
            "For images, inspect all text, mathematical notation, graph coordinates/axes, "
            "diagram labels, and answer options. This may be a numerical or theory question "
            "with no options; do not require MCQ format. Return the visible question number, "
            "a concise but complete transcription of the question, and only the final answer. "
            "For MCQs return option letter and option text (for example D) 9 m). "
            "Do not provide explanations. Do not guess. If unreadable or uncertain, confidence < 0.90.\n\n"
            + "\n".join(part for part in payload_parts if part)
        )
        parsed = await asyncio.to_thread(
            _ask_model_sync,
            prompt=prompt,
            model=model,
            image_data_url=image_data_url,
        )

    questions = (parsed or {}).get("questions", [])
    if not isinstance(questions, list) or not questions:
        safe_keys = list(parsed.keys())[:20] if isinstance(parsed, dict) else []
        logger.warning(
            "QUIZ_READER_NO_QUESTIONS parsed_type=%s keys=%s questions_type=%s",
            type(parsed).__name__,
            safe_keys,
            type(questions).__name__,
        )
        return

    answers: list[str] = []
    seen: set[tuple[int, str]] = set()
    verification_context = "\n".join(part for part in payload_parts if part)
    verify_model = settings.get("verify_model", DEFAULT_VERIFY_MODEL)

    for item in questions[:10]:
        if not isinstance(item, dict):
            continue
        answer = " ".join(str(item.get("answer", "") or "").split()).strip()
        if not answer or len(answer) > 180:
            continue
        try:
            confidence = float(item.get("confidence", 0))
        except (TypeError, ValueError):
            confidence = 0.0
        if confidence < MIN_CONFIDENCE:
            logger.info(
                "QUIZ_READER_LOW_CONFIDENCE number=%s confidence=%.2f threshold=%.2f",
                item.get("number"), confidence, MIN_CONFIDENCE,
            )
            continue

        question_text = " ".join(str(item.get("question", "") or "").split()).strip()
        if len(question_text) > 500:
            question_text = question_text[:497].rstrip() + "..."
        verification_question = (
            (question_text + "\n\n") if question_text else ""
        ) + verification_context
        if len(verification_question.strip()) < 12:
            logger.warning("QUIZ_READER_VERIFY_SKIP reason=insufficient_question_context")
            continue

        verification = await asyncio.to_thread(
            _verify_answer_sync,
            question=verification_question,
            candidate_answer=answer,
            model=verify_model,
        )
        if not isinstance(verification, dict):
            logger.warning("QUIZ_READER_VERIFY_UNAVAILABLE number=%s; answer withheld", item.get("number"))
            continue
        verified_confidence = verification.get("confidence", 0)
        try:
            verified_confidence = float(verified_confidence)
        except (TypeError, ValueError):
            verified_confidence = 0.0

        correct_flag = verification.get("candidate_is_correct") is True
        independent_answer = str(verification.get("correct_answer", "") or "").strip()
        if (
            not correct_flag
            or verified_confidence < 0.90
            or not independent_answer
            or _normal_answer(independent_answer) != _normal_answer(answer)
        ):
            logger.warning(
                "QUIZ_READER_VERIFY_REJECT number=%s primary_confidence=%.2f verifier_confidence=%.2f",
                item.get("number"), confidence, verified_confidence,
            )
            continue

        number = item.get("number")
        try:
            number = int(number) if number is not None else None
            if number is not None and number <= 0:
                number = None
        except (TypeError, ValueError):
            number = None
        if number is None:
            number = _number_from_text(raw_text)
        if number is None:
            number = _fallback_number(context, chat.id, active_topic_id)

        key = (number, _normal_answer(answer))
        if key in seen:
            continue
        seen.add(key)
        if question_text:
            answers.append(f"Q{number}\n📋 Question: {question_text}\n✅ Correct Answer: {answer}")
        else:
            answers.append(f"Q{number}\n✅ Correct Answer: {answer}")

    if not answers:
        logger.warning(
            "QUIZ_READER_NO_VALID_ANSWERS questions=%s",
            len(questions),
        )
        return

    topic_name = active_topic_name.replace("\n", " ").strip()[:80] or "Quiz Topic"
    dm_text = "📚 " + topic_name + "\n\n" + "\n".join(answers)
    configured_owner = int(settings["owner_id"])
    recipients = list(dict.fromkeys([configured_owner]))

    for recipient_id in recipients:
        try:
            await context.bot.send_message(
                chat_id=recipient_id,
                text=dm_text,
                disable_web_page_preview=True,
            )
            logger.info("QUIZ_READER_DM_SENT recipient=%s", recipient_id)
            processed[processed_key] = True
            if len(processed) > 2000:
                for old_key in list(processed)[:500]:
                    processed.pop(old_key, None)
        except TelegramError as exc:
            logger.warning(
                "Quiz reader DM failed recipient=%s error=%s. "
                "Recipient may need to start the bot first.",
                recipient_id,
                type(exc).__name__,
            )

