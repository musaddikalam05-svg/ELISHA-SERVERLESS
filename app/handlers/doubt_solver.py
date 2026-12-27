"""Independent NEET PCBZ doubt solver for one configured Telegram forum topic."""

import asyncio
import html
import base64
import json
import logging
import os
import re
from pathlib import Path

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    Update,
)
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from app.services.groq_ai import groq_chat_completion

logger = logging.getLogger(__name__)

DEFAULT_OWNER_ID = 8949872235
TEXT_MODEL = os.getenv("DOUBT_SOLVER_TEXT_MODEL", "openai/gpt-oss-120b")
VISION_MODEL = os.getenv(
    "DOUBT_SOLVER_VISION_MODEL",
    "qwen/qwen3.8-27b",
)
MAX_IMAGE_BYTES = 10 * 1024 * 1024

# Setup steps are kept in memory; saved configuration survives restarts.
_SETUP_KEY = "doubt_solver_setup"


def _config_path() -> Path:
    return Path(__file__).resolve().parents[1] / "data" / "doubt_solver_config.json"


def _load_config() -> dict:
    try:
        data = json.loads(_config_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}



def is_doubt_solver_topic(chat_id: int | None, thread_id: int | None) -> bool:
    """ELISHA_MULTI_GROUP_DOUBT_V76: True when (chat_id, thread_id) matches ANY active group/topic."""
    try:
        from app.services.doubt_solver_panel import is_doubt_solver_active_for
        return is_doubt_solver_active_for(chat_id, thread_id)
    except Exception:
        pass
    if chat_id is None:
        return False
    config = _load_config()
    if not config.get("enabled"):
        return False
    try:
        if int(chat_id) != int(config["chat_id"]):
            return False
        configured_topic = int(config["topic_id"])
    except (KeyError, TypeError, ValueError):
        return False
    actual_topic = 1 if thread_id is None else int(thread_id)
    return actual_topic == configured_topic



def is_doubt_explain_trigger(message, bot_username: str | None = None, bot_id: int | None = None) -> bool:
    """Return True if message contains an explicit Elisha + explain doubt trigger."""
    if not message:
        return False
    raw_text = str(getattr(message, "text", None) or getattr(message, "caption", None) or "").strip()
    if not raw_text:
        return False
    has_explain = bool(re.search(r"(?i)(?<!\w)(?:explain(?:ing|ed)?|solve)(?!\w)", raw_text))
    if not has_explain:
        return False
    if re.search(r"(?i)(?<!\w)elisha(?!\w)", raw_text):
        return True
    bun = (bot_username or "").strip().lstrip("@")
    if bun and re.search(rf"(?<!\w)@{re.escape(bun)}(?!\w)", raw_text, re.IGNORECASE):
        return True
    ents = list(getattr(message, "entities", None) or []) + list(getattr(message, "caption_entities", None) or [])
    return any(
        getattr(e, "type", None) == "text_mention" and getattr(getattr(e, "user", None), "id", None) == bot_id
        for e in ents
    )


def _save_config(data: dict) -> None:
    path = _config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(path)


def _owner_ids(context: ContextTypes.DEFAULT_TYPE) -> set[int]:
    result = {DEFAULT_OWNER_ID}
    values = context.application.bot_data.get("owner_ids", [])
    if isinstance(values, (int, str)):
        values = [values]
    if isinstance(values, (list, tuple, set)):
        for value in values:
            try:
                result.add(int(value))
            except (TypeError, ValueError):
                pass
    return result


def _is_owner(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user = update.effective_user
    return bool(user and user.id in _owner_ids(context))


async def doubt_solver_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Owner DM setup and independent on/off/status controls."""
    message = update.effective_message
    chat = update.effective_chat

    if not message or not chat or chat.type != "private":
        if message:
            await message.reply_text('Please message me in DM for setup and controls.')
        return

    if not _is_owner(update, context):
        await message.reply_text('⛔ Only the bot owner can use this command.')
        return

    args = [str(x).strip() for x in context.args]
    config = _load_config()

    if args and args[0].lower() == "on":
        from app.services.doubt_solver_panel import load_doubt_config, save_doubt_config, count_active_summary
        mcfg = load_doubt_config()
        mcfg["enabled"] = True
        save_doubt_config(mcfg)
        ag, at = count_active_summary(mcfg)
        await message.reply_text(f"✅ Doubt Solver ON ({ag} group(s), {at} active slot(s)). Use /doubtsolver to manage buttons.")
        return

    if args and args[0].lower() == "off":
        from app.services.doubt_solver_panel import load_doubt_config, save_doubt_config
        mcfg = load_doubt_config()
        mcfg["enabled"] = False
        save_doubt_config(mcfg)
        await message.reply_text("⏸ Doubt Solver OFF. Use /doubtsolver anytime to turn ON.")
        return

    if args and args[0].lower() == "status":
        await message.reply_text(
            "🧠 DOUBT SOLVER STATUS\n"
            f"Enabled: {'Yes' if config.get('enabled') else 'No'}\n"
            f"Group ID: {config.get('chat_id', 'Not set')}\n"
            f"Forum topic ID: {config.get('topic_id', 'Not set')}\n"
            f"Subjects: Physics, Chemistry, Botany, Zoology, Mathematics\n"
            f"Text model: {TEXT_MODEL}\n"
            f"Vision model: {VISION_MODEL}"
        )
        return

    # Optional one-command setup: /doubtsolver GROUP_ID TOPIC_ID
    if len(args) >= 2:
        try:
            group_id = int(args[0])
            topic_id = int(args[1])
            if group_id >= 0 or topic_id < 1:
                raise ValueError
        except ValueError:
            await message.reply_text(
                "Format: /doubtsolver -1001234567890 123456\n"
                'Group ID must be negative and Topic ID must be positive.'
            )
            return

        from app.services.doubt_solver_panel import add_or_enable_target
        add_or_enable_target(group_id, topic_id=topic_id)
        await message.reply_text(
            "✅ Doubt Solver configured!\n"
            f"Group ID: {group_id}\nTopic ID: {topic_id}\n"
            'Only doubts in this topic will be processed now.\n'
            "Status: /doubtsolver status"
        )
        return

    # ELISHA_DOUBT_PANEL_CMD_V76: Open advanced interactive multi-group/forum Button Studio!
    from app.services.doubt_solver_panel import open_doubt_solver_panel
    await open_doubt_solver_panel(update, context)


async def doubt_solver_setup_text(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Consume private setup replies only while the owner is configuring."""
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not message or not user or not chat or chat.type != "private":
        return

    # ELISHA_PANEL_INPUT_HOOK_V76: handle interactive button studio Link/ID add flow
    try:
        from app.services.doubt_solver_panel import handle_panel_manual_input
        if await handle_panel_manual_input(update, context):
            return
    except Exception:
        pass

    state = context.application.bot_data.get(_SETUP_KEY)
    if not state or state.get("owner_id") != user.id:
        return
    if not _is_owner(update, context):
        return

    value = str(message.text or "").strip()
    if not value:
        await message.reply_text('Please send a valid numeric ID.')
        return

    if state.get("step") == "group":
        try:
            group_id = int(value)
            if group_id >= 0:
                raise ValueError
        except ValueError:
            await message.reply_text(
                "Group ID must be a valid numeric supergroup ID, "
                "jaise -1001234567890."
            )
            return

        state["group_id"] = group_id
        state["step"] = "topic"
        await message.reply_text(
            "Step 2/2: Please enter the Forum Topic ID.\n"
            "Note: use the topic's message_thread_id, not the topic name."
        )
        return

    try:
        topic_id = int(value)
        if topic_id < 1:
            raise ValueError
    except ValueError:
        await message.reply_text('Topic ID must be a positive number.')
        return

    _save_config(
        {
            "chat_id": int(state["group_id"]),
            "topic_id": topic_id,
            "enabled": True,
        }
    )
    context.application.bot_data.pop(_SETUP_KEY, None)
    context.application.bot_data.pop("doubt_solver_panel_input_v76", None)
    await message.reply_text(
        "✅ DOUBT SOLVER READY!\n\n"
        f"Group ID: {state['group_id']}\n"
        f"Topic ID: {topic_id}\n"
        "Subjects: Physics, Chemistry, Botany, Zoology, Mathematics\n"
        "Mode: NEET-level step-by-step explanation\n"
        "AI ON/OFF: independent\n\n"
        "Use /doubtsolver status to check configuration."
    )


async def doubt_solver_cancel(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not _is_owner(update, context):
        return
    context.application.bot_data.pop(_SETUP_KEY, None)
    if update.effective_message:
        await update.effective_message.reply_text("Setup cancelled.")


async def _image_data_url(message, context) -> str | None:
    """Download a Telegram image and encode it for the vision model."""
    photo = getattr(message, "photo", None)
    document = getattr(message, "document", None)
    file_id = None
    mime_type = "image/jpeg"
    size = None

    if photo:
        item = photo[-1]
        file_id = item.file_id
        size = getattr(item, "file_size", None)
    elif document:
        mime_type = str(getattr(document, "mime_type", "") or "").lower()
        if not mime_type.startswith("image/"):
            return None
        file_id = document.file_id
        size = getattr(document, "file_size", None)

    if not file_id:
        return None
    if size and size > MAX_IMAGE_BYTES:
        return None

    try:
        telegram_file = await context.bot.get_file(file_id)
        content = bytes(await telegram_file.download_as_bytearray())
        if not content or len(content) > MAX_IMAGE_BYTES:
            return None
        if mime_type not in {
            "image/jpeg", "image/png", "image/webp", "image/gif"
        }:
            mime_type = "image/jpeg"
        encoded = base64.b64encode(content).decode("ascii")
        return f"data:{mime_type};base64,{encoded}"
    except Exception as exc:
        logger.warning("Doubt solver image download failed: %s", type(exc).__name__)
        return None


def _ask_model_sync(
    prompt: str,
    model: str,
    image_data_url: str | None = None,
    *,
    mode: str = "solve",
) -> str | None:
    """Advanced human-like Hinglish NEET doubt solver with smart multi-model fallback."""
    from app.services.doubt_solver_v2_engine import ask_doubt_model_v2
    return ask_doubt_model_v2(prompt, model=model, image_data_url=image_data_url, mode=mode)



def _clean_latex_text(text: str) -> str:
    """Convert common LaTeX fragments to readable Telegram-safe text."""
    text = str(text or "")
    text = text.replace("\\(", "").replace("\\)", "")
    text = text.replace("\\[", "").replace("\\]", "")
    text = text.replace("$$", "").replace("$", "")
    text = re.sub(r"\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}", r"(\1)/(\2)", text)
    text = re.sub(r"\\sqrt\s*\{([^{}]+)\}", r"√(\1)", text)
    text = re.sub(r"\\(?:mathrm|text|operatorname)\s*\{([^{}]+)\}", r"\1", text)
    replacements = {
        r"\times": "×", r"\cdot": "·", r"\div": "÷",
        r"\pm": "±", r"\neq": "≠", r"\leq": "≤",
        r"\geq": "≥", r"\approx": "≈", r"\infty": "∞",
        r"\pi": "π", r"\theta": "θ", r"\Delta": "Δ",
        r"\alpha": "α", r"\beta": "β", r"\mu": "μ",
        r"\rho": "ρ", r"\Omega": "Ω", r"\degree": "°",
        r"\left": "", r"\right": "", r"\,": " ",
        r"\;": " ", r"\!": "", r"\%": "%",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = re.sub(r"\\([{}])", r"\1", text)
    text = re.sub(r"(?m)^\s*#{1,6}\s*", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _telegram_html_answer(answer: str) -> str:
    """Return a safe, minimal HTML answer; model-supplied tags are not trusted."""
    raw = html.unescape(str(answer or ""))
    raw = re.sub(r"</?[^>]+>", "", raw)
    raw = _clean_latex_text(raw)
    escaped = html.escape(raw, quote=False)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped, flags=re.DOTALL)
    escaped = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", escaped, flags=re.DOTALL)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    return escaped.strip()


def _telegram_plain_answer(answer: str) -> str:
    text = html.unescape(str(answer or ""))
    text = re.sub(r"</?[^>]+>", "", text)
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text, flags=re.DOTALL)
    text = re.sub(r"(?<!\*)\*(?!\*)(.*?)(?<!\*)\*(?!\*)", r"\1", text, flags=re.DOTALL)
    text = text.replace("`", "")
    return _clean_latex_text(text)


def _doubt_solver_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🧠 More Simple", callback_data="doubt_solver:simplify"),
            InlineKeyboardButton("⚡ Shortcut/Trick", callback_data="doubt_solver:trick"),
        ],
        [
            InlineKeyboardButton("📝 1 Practice MCQ", callback_data="doubt_solver:practice"),
            InlineKeyboardButton("🔄 Regenerate", callback_data="doubt_solver:regenerate"),
            InlineKeyboardButton("🗑 Delete", callback_data="doubt_solver:delete"),
        ],
    ])





async def _is_group_admin(context: ContextTypes.DEFAULT_TYPE, chat_id: int, user_id: int) -> bool:
    try:
        member = await context.bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        status = getattr(member, "status", "")
        status = getattr(status, "value", status)
        return str(status).lower() in {"administrator", "creator"}
    except Exception as exc:
        logger.warning("Doubt solver admin check failed: %s", type(exc).__name__)
        return False


def _remember_doubt_answer(context, chat_id: int, message_id: int, data: dict) -> None:
    cache = context.application.bot_data.setdefault("_doubt_solver_answer_cache", {})
    cache[(int(chat_id), int(message_id))] = data
    while len(cache) > 100:
        cache.pop(next(iter(cache)))
    image_keys = [k for k, value in cache.items() if value.get("image_url")]
    while len(image_keys) > 5:
        cache.pop(image_keys.pop(0), None)



async def doubt_solver_button_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Admin-only regenerate/delete controls for generated doubt answers."""
    query = update.callback_query
    msg = query.message if query else None
    user = query.from_user if query else None
    if not query or not msg or not user:
        return

    if not await _is_group_admin(context, msg.chat_id, user.id):
        await query.answer('⛔ Only group administrators can perform this action.', show_alert=True)
        return

    action = str(query.data or "").split(":", 1)[-1]
    cache = context.application.bot_data.get("_doubt_solver_answer_cache", {})
    key = (int(msg.chat_id), int(msg.message_id))

    if action == "delete":
        await query.answer('Deleting answer…')
        try:
            await msg.delete()
        except Exception as exc:
            logger.warning("Doubt solver answer delete failed: %s", type(exc).__name__)
            return
        cache.pop(key, None)
        return

    if action != "regenerate":
        await query.answer()
        return

    saved = cache.get(key)
    if not saved:
        await query.answer(
            'Regeneration session expired. Please resend your doubt.',
            show_alert=True,
        )
        return

    await query.answer('🔄 Generating a new answer…')
    try:
        answer = await asyncio.to_thread(
            _ask_model_sync,
            saved["prompt"],
            saved["model"],
            saved.get("image_url"),
        )
        if not answer:
            raise RuntimeError("empty model response")

        keyboard = _doubt_solver_keyboard()
        if saved.get("has_image"):
            from io import BytesIO
            png = await asyncio.to_thread(_render_solution_image, answer)
            photo = BytesIO(png)
            photo.name = "elisha_solution.png"
            caption = _telegram_plain_answer(answer)[:900]
            await query.edit_message_media(
                media=InputMediaPhoto(media=photo, caption=caption or "📘 Elisha Solution"),
                reply_markup=keyboard,
            )
        else:
            formatted = _telegram_html_answer(answer)
            if len(formatted) > 3900:
                formatted = formatted[:3850].rsplit("\n", 1)[0] + "\n\n(Explanation shortened.)"
            try:
                await query.edit_message_text(
                    text=formatted,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                    disable_web_page_preview=True,
                )
            except BadRequest:
                await query.edit_message_text(
                    text=_telegram_plain_answer(answer)[:3900],
                    reply_markup=keyboard,
                    disable_web_page_preview=True,
                )
        saved["last_answer"] = answer
        cache[key] = saved
    except Exception as exc:
        logger.warning("Doubt solver regenerate failed: %s", type(exc).__name__)
        try:
            await msg.reply_text('Unable to regenerate the answer. Please try again later.')
        except Exception:
            pass


def _render_solution_image(answer: str) -> bytes:
    """Render doubt solution as an HD ruled notebook page in authentic handwriting font."""
    from app.services.handwritten_notebook_renderer import render_handwritten_notebook_card
    return render_handwritten_notebook_card(answer)

async def doubt_solver_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """DOUBT_SOLVER_MULTIPAGE_V6:
    - Triggers STRICTLY on 'Elisha explain' (Elisha/@bot + explain) in the configured Doubt Solver topic
    - Continuous live ChatAction.TYPING indicator at top until all pages are sent
    - Crisp, big-font, MAX 2 PAGES notebook solution (Elisha · 1/N watermark)
    - 1 page -> single photo + caption + [🇮🇳 Hinglish] button
    - 2 pages -> BOTH pages together in 1 album (send_media_group) + compact caption & [🇮🇳 Hinglish] button right below
    - Zero duplicate group_ai reply (bot_data shield + ApplicationHandlerStop)
    """
    from io import BytesIO
    from telegram.constants import ChatAction
    from telegram.ext import ApplicationHandlerStop

    message = update.effective_message
    chat = update.effective_chat
    if not message or not chat or chat.type not in {"group", "supergroup"}:
        return

    # ELISHA_MULTI_GROUP_MSG_V76: support unlimited groups, multiple forum topics & normal non-forum groups!
    raw_thread_id = getattr(message, "message_thread_id", None)
    is_topic_msg = bool(getattr(message, "is_topic_message", False))
    if not is_doubt_solver_topic(chat.id, raw_thread_id):
        return
    configured_topic = int(raw_thread_id) if (is_topic_msg and raw_thread_id) else 1

    user = update.effective_user
    if user and user.is_bot:
        return

    raw_text = str(message.text or message.caption or "").strip()

    # STRICT TRIGGER: Elisha (@bot / name / text_mention) + "explain"
    bot_username = (getattr(context.bot, "username", None) or "").strip()
    name_mentioned = bool(re.search(r"(?i)(?<!\w)elisha(?!\w)", raw_text))
    username_mentioned = bool(
        bot_username
        and re.search(
            rf"(?<!\w)@{re.escape(bot_username)}(?!\w)",
            raw_text,
            re.IGNORECASE,
        )
    )
    entities = list(getattr(message, "entities", None) or [])
    entities += list(getattr(message, "caption_entities", None) or [])
    bot_id = getattr(context.bot, "id", None)
    entity_mentioned = any(
        getattr(entity, "type", None) == "text_mention"
        and getattr(getattr(entity, "user", None), "id", None) == bot_id
        for entity in entities
    )

    explicit_mention = bool(name_mentioned or username_mentioned or entity_mentioned)
    has_explain_trigger = bool(re.search(r"(?i)(?<!\w)(?:explain(?:ing|ed)?|solve)(?!\w)", raw_text))
    if not (explicit_mention and has_explain_trigger):
        return

    print(f"DOUBT_SOLVER_TRIGGERED chat={chat.id} topic={configured_topic} msg={message.message_id}", flush=True)
    # Shield immediately so group_ai never sends a duplicate response
    handled_set = context.application.bot_data.setdefault("_elisha_doubt_handled_msgs", set())
    handled_set.add((int(chat.id), int(message.message_id)))
    if len(handled_set) > 500:
        handled_set.clear()
        handled_set.add((int(chat.id), int(message.message_id)))

    def _is_image_message(msg) -> bool:
        if not msg:
            return False
        if getattr(msg, "photo", None):
            return True
        document = getattr(msg, "document", None)
        return bool(
            document
            and str(getattr(document, "mime_type", "")).lower().startswith("image/")
        )

    def _strip_trigger(txt: str) -> str:
        cleaned = re.sub(r"(?i)(?<!\w)elisha(?!\w)", "", txt or "")
        if bot_username:
            cleaned = re.sub(rf"(?i)(?<!\w)@{re.escape(bot_username)}(?!\w)", "", cleaned)
        cleaned = re.sub(
            r"(?i)(?<!\w)explain(?:ing|ed)?(?:\s+(?:karo|kardo|krdo|plz|pls|please|this|it|question|q))?(?!\w)",
            "",
            cleaned,
        )
        cleaned = re.sub(r"^[\s,:\-!?]+", "", cleaned).strip()
        return cleaned

    reply = getattr(message, "reply_to_message", None)
    own_has_image = _is_image_message(message)
    reply_has_image = _is_image_message(reply)
    stripped_cmd = _strip_trigger(raw_text)

    reply_mode = bool(
        reply
        and not own_has_image
        and (
            reply_has_image
            or bool(str(getattr(reply, "text", None) or getattr(reply, "caption", None) or "").strip())
        )
    )

    source_message = reply if reply_mode else message

    if reply_mode:
        source_caption = str(
            getattr(source_message, "text", None) or getattr(source_message, "caption", None) or ""
        ).strip()
        question_text = "\n".join(part for part in (source_caption, stripped_cmd) if part).strip()
    else:
        question_text = stripped_cmd

    has_image = _is_image_message(source_message)
    if not question_text and not has_image:
        raise ApplicationHandlerStop

    # ELISHA_LIVE_TYPING_V75: instant awaited TYPING + automatic UPLOAD_PHOTO heartbeat
    stop_typing = asyncio.Event()
    _active_action = [ChatAction.TYPING]
    _msg_tid = getattr(message, 'message_thread_id', None)
    _action_tid = _msg_tid if getattr(message, 'is_topic_message', False) else (configured_topic if configured_topic != 1 else None)

    async def _send_typing_once(action_override=None) -> None:
        act = action_override or _active_action[0]
        try:
            kw = {"chat_id": chat.id, "action": act}
            if _action_tid is not None:
                kw["message_thread_id"] = _action_tid
            await context.bot.send_chat_action(**kw)
        except Exception:
            try:
                await context.bot.send_chat_action(chat_id=chat.id, action=act)
            except Exception:
                pass

    async def _typing_loop() -> None:
        while not stop_typing.is_set():
            try:
                await asyncio.wait_for(stop_typing.wait(), timeout=3.8)
                break
            except asyncio.TimeoutError:
                await _send_typing_once()

    await _send_typing_once(ChatAction.TYPING)
    typing_task = asyncio.create_task(_typing_loop())

    try:
        image_url = None
        if has_image:
            image_url = await _image_data_url(source_message, context)
            if not image_url:
                await message.reply_text(
                    "Image read nahi ho paayi ya 10 MB se badi hai — clear JPG/PNG bhej kar 'Elisha explain' likho."
                )
                raise ApplicationHandlerStop

        first_name = (getattr(user, "first_name", "") or "").strip() if user else ""

        from app.services.doubt_notebook_engine import ask_doubt_detailed_notebook
        from app.services.handwritten_notebook_renderer import render_handwritten_notebook_pages

        answer, extracted_q = await asyncio.to_thread(
            ask_doubt_detailed_notebook,
            question_text,
            image_data_url=image_url,
            student_name=first_name,
            lang="english",
        )

        if not answer:
            await message.reply_text(
                "Abhi solution generate nahi ho paaya — thodi der baad dobara 'Elisha explain' likh kar try karo."
            )
            raise ApplicationHandlerStop

        _active_action[0] = ChatAction.UPLOAD_PHOTO
        await _send_typing_once(ChatAction.UPLOAD_PHOTO)
        pages = await asyncio.to_thread(
            render_handwritten_notebook_pages,
            answer,
            brand="Elisha",
            max_pages=3,
        )

        # Single clean Hinglish button (uses existing bot.py callback pattern doubt_solver:simplify)
        hinglish_kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("🇮🇳 Hinglish", callback_data="doubt_solver:simplify"),
        ]])

        total_p = len(pages)
        cache_entry = {
            "v6_notebook": True,
            "question_text": question_text,
            "extracted_q": extracted_q,
            "image_url": image_url,
            "english_answer": answer,
            "configured_topic": configured_topic,
            "reply_to_id": message.message_id,
            "is_single_photo": (total_p == 1),
        }

        if total_p == 1:
            photo = BytesIO(pages[0])
            photo.name = "elisha_solution_1.png"
            send_kw = {
                "chat_id": chat.id,
                "photo": photo,
                "caption": "✍️ <b>Elisha Notes</b>",
                "parse_mode": "HTML",
                "reply_to_message_id": message.message_id,
                "reply_markup": hinglish_kb,
            }
            if configured_topic != 1:
                send_kw["message_thread_id"] = configured_topic
            sent = await context.bot.send_photo(**send_kw)
            _remember_doubt_answer(context, chat.id, sent.message_id, cache_entry)
        else:
            # Send ALL pages TOGETHER in 1 album (send_media_group)!
            media_items = []
            for idx, png in enumerate(pages, start=1):
                bio = BytesIO(png)
                bio.name = f"elisha_solution_{idx}.png"
                media_items.append(InputMediaPhoto(media=bio))

            mg_kw = {
                "chat_id": chat.id,
                "media": media_items,
                "reply_to_message_id": message.message_id,
            }
            if configured_topic != 1:
                mg_kw["message_thread_id"] = configured_topic
            sent_group = await context.bot.send_media_group(**mg_kw)

            # Telegram Bot API doesn't allow inline buttons on media groups,
            # so place compact caption + [🇮🇳 Hinglish] button immediately below the album
            cap_kw = {
                "chat_id": chat.id,
                "text": f"✍️ <b>Elisha Notes · {total_p} Pages</b>",
                "parse_mode": "HTML",
                "reply_markup": hinglish_kb,
            }
            if configured_topic != 1:
                cap_kw["message_thread_id"] = configured_topic
            if sent_group:
                cap_kw["reply_to_message_id"] = sent_group[0].message_id
            sent_btn = await context.bot.send_message(**cap_kw)
            _remember_doubt_answer(context, chat.id, sent_btn.message_id, cache_entry)

    except ApplicationHandlerStop:
        raise
    except Exception as exc:
        logger.exception("Doubt solver v6 render/send failed: %s", exc)
        try:
            await message.reply_text(
                "Solution banane mein thoda issue aa gaya — ek baar dobara 'Elisha explain' likh do."
            )
        except Exception:
            pass
    finally:
        stop_typing.set()
        typing_task.cancel()
        try:
            await typing_task
        except BaseException:
            pass

    raise ApplicationHandlerStop



# ==============================================================================
# DOUBT SOLVER V2 INTERACTIVE FOLLOW-UP ACTIONS (SIMPLIFY / TRICK / PRACTICE)
# ==============================================================================
if "_orig_doubt_solver_button_callback_v1" not in globals():
    _orig_doubt_solver_button_callback_v1 = doubt_solver_button_callback

    async def doubt_solver_button_callback(
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        query = update.callback_query
        if not query or not query.data:
            return
        action = query.data.split(":", 1)[1].strip().lower() if ":" in query.data else ""
        if action in {"regenerate", "delete"}:
            return await _orig_doubt_solver_button_callback_v1(update, context)

        if action not in {"simplify", "trick", "practice"}:
            await query.answer("Unknown action.", show_alert=False)
            return

        status_map = {
            "simplify": "🧠 Explaining in simpler terms...",
            "trick": "⚡ Finding a NEET shortcut and memory trick...",
            "practice": "📝 Creating 1 practice MCQ on the same concept...",
        }
        try:
            await query.answer(status_map[action], show_alert=False)
        except Exception:
            pass

        msg = query.message
        if not msg:
            return

        prev_answer = str(getattr(msg, "text", None) or getattr(msg, "caption", None) or "").strip()
        replied = getattr(msg, "reply_to_message", None)
        orig_doubt = str(getattr(replied, "text", None) or getattr(replied, "caption", None) or "").strip() if replied else ""

        context_blob = ""
        if orig_doubt:
            context_blob += f"Student's Original Doubt:\n{orig_doubt}\n\n"
        if prev_answer:
            context_blob += f"Previous Explanation:\n{prev_answer}\n"
        if not context_blob.strip():
            await msg.reply_text("Could not find the doubt context for this message — please send the doubt again!")
            return

        task_map = {
            "simplify": "Is doubt ko aur zyada simple, daily-life example ke saath easy Hinglish mein samjhao.",
            "trick": "Is doubt ke liye NEET exam ka fastest shortcut, elimination trick, aur 1-line yaad rakhne ka trick do.",
            "practice": "Isi exact concept par 1 naya NEET-level Practice MCQ banao with spoiler answer.",
        }
        follow_prompt = f"{context_blob}\nTask: {task_map[action]}"

        from app.services.doubt_solver_v2_engine import safe_telegram_html
        reply_text = await asyncio.to_thread(
            _ask_model_sync,
            follow_prompt,
            TEXT_MODEL,
            None,
            mode=action,
        )
        if not reply_text:
            await msg.reply_text("AI is a bit busy right now — please try again in 10 seconds!")
            return

        formatted = safe_telegram_html(reply_text)
        try:
            await msg.reply_text(formatted, parse_mode="HTML")
        except Exception:
            plain = re.sub(r"<[^>]+>", "", reply_text)
            await msg.reply_text(plain[:4000])


# ==============================================================================
# DOUBT SOLVER V3 — HANDWRITTEN NOTEBOOK + ZERO-LATEX FOLLOW-UP ACTIONS
# ==============================================================================
if "_orig_doubt_solver_button_callback_v3_base" not in globals():
    _orig_doubt_solver_button_callback_v3_base = doubt_solver_button_callback

    async def doubt_solver_button_callback(
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        query = update.callback_query
        if not query or not query.data:
            return
        action = query.data.split(":", 1)[1].strip().lower() if ":" in query.data else ""
        if action in {"regenerate", "delete"}:
            return await _orig_doubt_solver_button_callback_v3_base(update, context)

        if action not in {"handwritten", "simplify", "trick", "practice"}:
            return await _orig_doubt_solver_button_callback_v3_base(update, context)

        from io import BytesIO
        from app.services.doubt_solver_v2_engine import latex_to_unicode, safe_telegram_html
        from app.services.handwritten_notebook_renderer import render_handwritten_notebook_card

        msg = query.message
        if not msg:
            return

        prev_answer = str(getattr(msg, "text", None) or getattr(msg, "caption", None) or "").strip()

        if action == "handwritten":
            try:
                await query.answer("✍️ Creating a handwritten notebook page...", show_alert=False)
            except Exception:
                pass
            if not prev_answer:
                await msg.reply_text("No text found in this message to create a notebook page!")
                return
            png = await asyncio.to_thread(
                render_handwritten_notebook_card,
                prev_answer,
                header_badge="ELISHA  •  NEET HANDWRITTEN NOTE",
            )
            bio = BytesIO(png)
            bio.name = "elisha_handwritten_note.png"
            await msg.reply_photo(
                photo=bio,
                caption="✍️ <b>Handwritten Notebook Note</b> — Save karke revise kar lena!",
                parse_mode="HTML",
            )
            return

        status_map = {
            "simplify": "🧠 Creating a simpler handwritten note...",
            "trick": "⚡ Creating a NEET shortcut and trick note...",
            "practice": "📝 Creating a handwritten practice MCQ on the same concept...",
        }
        try:
            await query.answer(status_map[action], show_alert=False)
        except Exception:
            pass

        replied = getattr(msg, "reply_to_message", None)
        orig_doubt = str(getattr(replied, "text", None) or getattr(replied, "caption", None) or "").strip() if replied else ""

        context_blob = ""
        if orig_doubt:
            context_blob += f"Student's Original Doubt:\n{orig_doubt}\n\n"
        if prev_answer:
            context_blob += f"Previous Explanation:\n{prev_answer}\n"
        if not context_blob.strip():
            await msg.reply_text("Could not find the doubt context for this message — please send the doubt again!")
            return

        task_map = {
            "simplify": "Is doubt ko aur zyada simple, daily-life example ke saath easy Hinglish mein samjhao. ZERO LaTeX.",
            "trick": "Is doubt ke liye NEET exam ka fastest shortcut, elimination trick, aur 1-line yaad rakhne ka trick do. ZERO LaTeX.",
            "practice": "Isi exact concept par 1 naya NEET-level Practice MCQ banao with spoiler answer. ZERO LaTeX.",
        }
        follow_prompt = f"{context_blob}\nTask: {task_map[action]}"

        reply_text = await asyncio.to_thread(
            _ask_model_sync,
            follow_prompt,
            TEXT_MODEL,
            None,
            mode=action,
        )
        if not reply_text:
            await msg.reply_text("AI is a bit busy right now — please try again in 10 seconds!")
            return

        reply_text = latex_to_unicode(reply_text)
        badge_map = {
            "simplify": "ELISHA  •  SIMPLE HINGLISH NOTE",
            "trick": "ELISHA  •  NEET SHORTCUT & TRICK",
            "practice": "ELISHA  •  PRACTICE MCQ CARD",
        }
        png = await asyncio.to_thread(
            render_handwritten_notebook_card,
            reply_text,
            header_badge=badge_map[action],
        )
        bio = BytesIO(png)
        bio.name = f"elisha_{action}_note.png"

        if action == "practice":
            m_sp = re.search(r"<tg-spoiler>(.*?)</tg-spoiler>", reply_text, flags=re.DOTALL | re.IGNORECASE)
            if m_sp:
                ans_clean = safe_telegram_html(m_sp.group(1).strip())
                caption = f"📝 <b>Practice MCQ (Handwritten)</b>\n\n👀 <b>Answer:</b> <tg-spoiler>{ans_clean}</tg-spoiler>"
            else:
                caption = "📝 <b>Practice MCQ (Handwritten)</b> — Share your answer in the comments!"
        elif action == "trick":
            caption = "⚡ <b>NEET Shortcut & Memory Trick (Handwritten Note)</b>"
        else:
            caption = "🧠 <b>Simple Hinglish Explanation (Handwritten Note)</b>"

        try:
            await msg.reply_photo(photo=bio, caption=caption[:1000], parse_mode="HTML")
        except Exception:
            formatted = safe_telegram_html(reply_text)
            await msg.reply_text(formatted[:4000], parse_mode="HTML")


# ==============================================================================
# DOUBT SOLVER V4 — CARD-FIRST REGENERATE + CACHE-AWARE FOLLOW-UP BUTTONS
# ==============================================================================
if "_doubt_solver_v4_cb_installed" not in globals():
    _doubt_solver_v4_cb_installed = True
    _doubt_solver_v1_cb_ref = (
        globals().get("_orig_doubt_solver_button_callback_v1")
        or globals().get("_orig_doubt_solver_button_callback_v3_base")
        or doubt_solver_button_callback
    )

    async def doubt_solver_button_callback(
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        query = update.callback_query
        if not query or not query.data:
            return
        action = query.data.split(":", 1)[1].strip().lower() if ":" in query.data else ""
        msg = query.message
        if not msg:
            return

        if action == "delete":
            return await _doubt_solver_v1_cb_ref(update, context)

        from io import BytesIO
        from app.services.doubt_solver_v2_engine import latex_to_unicode, safe_telegram_html
        from app.services.handwritten_notebook_renderer import render_handwritten_notebook_card

        cache = context.application.bot_data.setdefault("_doubt_solver_answer_cache", {})
        cache_key = (int(msg.chat_id), int(msg.message_id))
        saved = cache.get(cache_key) if isinstance(cache, dict) else None

        if action == "regenerate":
            user = update.effective_user
            if not user or not (
                _is_owner(update, context)
                or await _is_group_admin(context, msg.chat_id, user.id)
            ):
                await query.answer("Sirf admins/owner regenerate kar sakte hain.", show_alert=True)
                return
            if not saved:
                await query.answer("Is answer ka context expire ho gaya hai.", show_alert=True)
                return
            try:
                await query.answer("🔄 Generating a fresh high-accuracy solution card...", show_alert=False)
            except Exception:
                pass
            try:
                answer = await asyncio.to_thread(
                    _ask_model_sync,
                    saved["prompt"],
                    saved["model"],
                    saved.get("image_url"),
                )
                if not answer:
                    raise RuntimeError("empty response")
                png = await asyncio.to_thread(_render_solution_image, answer)
                photo = BytesIO(png)
                photo.name = "elisha_solution.png"
                await query.edit_message_media(
                    media=InputMediaPhoto(
                        media=photo,
                        caption="✍️ <b>Elisha Handwritten Solution</b>",
                        parse_mode="HTML",
                    ),
                    reply_markup=_doubt_solver_keyboard(),
                )
                saved["last_answer"] = answer
                saved["has_image"] = True
                cache[cache_key] = saved
            except Exception as exc:
                logger.warning("Doubt solver v4 regenerate failed: %s", type(exc).__name__)
                try:
                    await msg.reply_text('Could not regenerate right now — please try again shortly.')
                except Exception:
                    pass
            return

        if action not in {"handwritten", "simplify", "trick", "practice"}:
            return await _doubt_solver_v1_cb_ref(update, context)

        prev_answer = ""
        orig_doubt = ""
        if isinstance(saved, dict):
            prev_answer = str(saved.get("last_answer") or "").strip()
            orig_doubt = str(saved.get("orig_question") or "").strip()

        if not prev_answer:
            prev_answer = str(getattr(msg, "text", None) or getattr(msg, "caption", None) or "").strip()
        if not orig_doubt:
            replied = getattr(msg, "reply_to_message", None)
            if replied:
                orig_doubt = str(getattr(replied, "text", None) or getattr(replied, "caption", None) or "").strip()

        if action == "handwritten":
            try:
                await query.answer("✍️ Creating a handwritten notebook page...", show_alert=False)
            except Exception:
                pass
            if not prev_answer:
                await msg.reply_text("Could not find the solution context for this message!")
                return
            png = await asyncio.to_thread(
                render_handwritten_notebook_card,
                prev_answer,
                header_badge="ELISHA  •  NEET HANDWRITTEN NOTE",
            )
            bio = BytesIO(png)
            bio.name = "elisha_handwritten_note.png"
            await msg.reply_photo(
                photo=bio,
                caption="✍️ <b>Handwritten Notebook Note</b>",
                parse_mode="HTML",
            )
            return

        status_map = {
            "simplify": "🧠 Creating a simpler note...",
            "trick": "⚡ Creating a NEET shortcut & trick note...",
            "practice": "📝 Creating a practice MCQ card on the same concept...",
        }
        try:
            await query.answer(status_map[action], show_alert=False)
        except Exception:
            pass

        context_blob = ""
        if orig_doubt:
            context_blob += f"Student's Original Doubt:\n{orig_doubt}\n\n"
        if prev_answer:
            context_blob += f"Verified Explanation:\n{prev_answer}\n"
        if not context_blob.strip():
            await msg.reply_text("Yaar is message ka doubt context expire ho gaya — ek baar doubt dobara bhej do!")
            return

        task_map = {
            "simplify": "Is doubt ko aur zyada simple, daily-life example ke saath easy Hinglish mein samjhao. ZERO LaTeX.",
            "trick": "Is doubt ke liye NEET exam ka fastest shortcut, elimination trick, aur 1-line yaad rakhne ka trick do. ZERO LaTeX.",
            "practice": "Isi exact concept par 1 naya 100% accurate NEET-level Practice MCQ banao with spoiler answer. ZERO LaTeX.",
        }
        follow_prompt = f"{context_blob}\nTask: {task_map[action]}"

        reply_text = await asyncio.to_thread(
            _ask_model_sync,
            follow_prompt,
            TEXT_MODEL,
            None,
            mode=action,
        )
        if not reply_text:
            await msg.reply_text("AI is a bit busy right now — please try again in 10 seconds!")
            return

        reply_text = latex_to_unicode(reply_text)
        badge_map = {
            "simplify": "ELISHA  •  SIMPLE HINGLISH NOTE",
            "trick": "ELISHA  •  NEET SHORTCUT & TRICK",
            "practice": "ELISHA  •  PRACTICE MCQ CARD",
        }
        png = await asyncio.to_thread(
            render_handwritten_notebook_card,
            reply_text,
            header_badge=badge_map[action],
        )
        bio = BytesIO(png)
        bio.name = f"elisha_{action}_note.png"

        if action == "practice":
            m_sp = re.search(r"<tg-spoiler>(.*?)</tg-spoiler>", reply_text, flags=re.DOTALL | re.IGNORECASE)
            if m_sp:
                ans_clean = safe_telegram_html(m_sp.group(1).strip())
                caption = f"📝 <b>Practice MCQ (Handwritten)</b>\n\n👀 <b>Answer:</b> <tg-spoiler>{ans_clean}</tg-spoiler>"
            else:
                caption = "📝 <b>Practice MCQ (Handwritten)</b>"
        elif action == "trick":
            caption = "⚡ <b>NEET Shortcut & Memory Trick</b>"
        else:
            caption = "🧠 <b>Simple Hinglish Explanation</b>"

        try:
            await msg.reply_photo(photo=bio, caption=caption[:1000], parse_mode="HTML")
        except Exception:
            await msg.reply_text('Card bhejne mein thoda issue aa gaya, dobara try please.')

# ==============================================================================
# DOUBT_SOLVER_V6_HINGLISH_CALLBACK
# ==============================================================================
if "_doubt_solver_v6_cb_installed" not in globals():
    _doubt_solver_v6_cb_installed = True
    _doubt_solver_prev_cb_v6 = doubt_solver_button_callback

    async def doubt_solver_button_callback(
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        query = update.callback_query
        if not query or not query.message:
            return await _doubt_solver_prev_cb_v6(update, context)

        data = str(query.data or "")
        chat_id = query.message.chat_id
        msg_id = query.message.message_id
        cache = context.application.bot_data.get("_doubt_solver_answer_cache", {})
        entry = cache.get((chat_id, msg_id))

        if not (isinstance(entry, dict) and entry.get("v6_notebook") and data == "doubt_solver:simplify"):
            return await _doubt_solver_prev_cb_v6(update, context)

        if entry.get("hinglish_busy"):
            await query.answer("⏳ Hinglish mein ban raha hai...")
            return

        entry["hinglish_busy"] = True
        await query.answer("🇮🇳 Hinglish mein samjha rahi hoon...")

        from io import BytesIO
        from telegram.constants import ChatAction

        configured_topic = int(entry.get("configured_topic", 1) or 1)
        stop_typing = asyncio.Event()

        # ELISHA_HINGLISH_TYPING_V75: immediate awaited TYPING heartbeat
        async def _send_cb_action(act=ChatAction.TYPING) -> None:
            try:
                kw = {"chat_id": chat_id, "action": act}
                if configured_topic != 1:
                    kw["message_thread_id"] = configured_topic
                await context.bot.send_chat_action(**kw)
            except Exception:
                try:
                    await context.bot.send_chat_action(chat_id=chat_id, action=act)
                except Exception:
                    pass

        async def _pulse_typing() -> None:
            while not stop_typing.is_set():
                try:
                    await asyncio.wait_for(stop_typing.wait(), timeout=3.8)
                    break
                except asyncio.TimeoutError:
                    await _send_cb_action(ChatAction.TYPING)

        await _send_cb_action(ChatAction.TYPING)
        t_task = asyncio.create_task(_pulse_typing())
        try:
            from app.services.doubt_notebook_engine import ask_doubt_detailed_notebook
            from app.services.handwritten_notebook_renderer import render_handwritten_notebook_pages

            hinglish_ans = entry.get("hinglish_answer")
            if not hinglish_ans:
                hinglish_ans, _ = await asyncio.to_thread(
                    ask_doubt_detailed_notebook,
                    str(entry.get("question_text") or ""),
                    image_data_url=entry.get("image_url"),
                    lang="hinglish",
                    pre_extracted_text=str(entry.get("extracted_q") or ""),
                    reference_english=str(entry.get("english_answer") or ""),
                )
                if hinglish_ans:
                    entry["hinglish_answer"] = hinglish_ans

            if not hinglish_ans:
                await query.answer("Abhi Hinglish generate nahi ho paaya, dobara try karo.", show_alert=True)
                return

            pages = await asyncio.to_thread(
                render_handwritten_notebook_pages,
                hinglish_ans,
                brand="Elisha",
                max_pages=3,
            )

            # Remove button so nobody double-clicks
            try:
                await query.edit_message_reply_markup(reply_markup=None)
            except Exception:
                pass

            reply_to_id = entry.get("reply_to_id") or msg_id
            if len(pages) == 1:
                photo = BytesIO(pages[0])
                photo.name = "elisha_hinglish_1.png"
                send_kw = {
                    "chat_id": chat_id,
                    "photo": photo,
                    "caption": "🇮🇳 <b>Elisha Hinglish Notes</b>",
                    "parse_mode": "HTML",
                    "reply_to_message_id": reply_to_id,
                }
                if configured_topic != 1:
                    send_kw["message_thread_id"] = configured_topic
                await context.bot.send_photo(**send_kw)
            else:
                media_items = []
                for idx, png in enumerate(pages, start=1):
                    bio = BytesIO(png)
                    bio.name = f"elisha_hinglish_{idx}.png"
                    if idx == 1:
                        media_items.append(
                            InputMediaPhoto(
                                media=bio,
                                caption=f"🇮🇳 <b>Elisha Hinglish Notes · {len(pages)} Pages</b>",
                                parse_mode="HTML",
                            )
                        )
                    else:
                        media_items.append(InputMediaPhoto(media=bio))
                mg_kw = {
                    "chat_id": chat_id,
                    "media": media_items,
                    "reply_to_message_id": reply_to_id,
                }
                if configured_topic != 1:
                    mg_kw["message_thread_id"] = configured_topic
                await context.bot.send_media_group(**mg_kw)
        except Exception as exc:
            logger.exception("Doubt solver v6 Hinglish button failed: %s", exc)
            try:
                await query.answer("Hinglish card banane mein issue aaya, dobara tap karo.", show_alert=True)
            except Exception:
                pass
        finally:
            entry["hinglish_busy"] = False
            stop_typing.set()
            t_task.cancel()
            try:
                await t_task
            except BaseException:
                pass
