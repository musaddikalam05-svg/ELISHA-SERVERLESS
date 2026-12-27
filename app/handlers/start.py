from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import os
import asyncio
import contextlib
import json
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, MessageEntity
from telegram.ext import ContextTypes


# ==============================================================================
# /start CHARACTER-BY-CHARACTER TYPEWRITER ANIMATION ENGINE (v116.0)
# ==============================================================================
_START_ANIM_ENABLED = (
    os.environ.get("ELISHA_START_ANIM", "1").strip().lower() not in ("0", "false", "off", "no")
)
_START_ANIM_DELAY_SEC = max(
    0.08, min(0.50, float(os.environ.get("ELISHA_START_ANIM_DELAY", "0.14") or "0.14"))
)
_START_ANIM_MAX_EDITS = max(
    6, min(28, int(os.environ.get("ELISHA_START_ANIM_MAX_EDITS", "18") or "18"))
)
_START_ANIM_CURSOR = "▌"
_ACTIVE_START_ANIM: dict[int, int] = {}
_START_ANIM_SEQ = 0


def _split_graphemes(text: str) -> list[str]:
    """Split text into intact visual characters (keeps emojis, ZWJ, flags, combining marks together)."""
    s = str(text or "")
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        cp = ord(ch)

        # Regional indicator flag pair (e.g. 🇮🇳)
        if 0x1F1E6 <= cp <= 0x1F1FF and (i + 1) < n and 0x1F1E6 <= ord(s[i + 1]) <= 0x1F1FF:
            out.append(s[i : i + 2])
            i += 2
            continue

        buf = [ch]
        i += 1
        while i < n:
            nxt = s[i]
            ncp = ord(nxt)
            cat = unicodedata.category(nxt)
            # Combining marks (Hindi matras/accents), variation selectors, keycap, skin tone modifiers
            if (
                cat in ("Mn", "Mc", "Me")
                or nxt in ("\ufe0f", "\ufe0e", "\u20e3")
                or (0x1F3FB <= ncp <= 0x1F3FF)
                or (0xE0020 <= ncp <= 0xE007F)
            ):
                buf.append(nxt)
                i += 1
            elif nxt == "\u200d" and (i + 1) < n:
                # Zero-Width Joiner sequence (e.g. ❤️‍🔥, 👨‍💻)
                buf.append(nxt)
                buf.append(s[i + 1])
                i += 2
            else:
                break
        out.append("".join(buf))
    return out


def _build_typewriter_frames(
    full_text: str,
    *,
    max_edits: int = _START_ANIM_MAX_EDITS,
    cursor: str = _START_ANIM_CURSOR,
) -> list[str]:
    """Build progressive edit frames:
    - Short messages: literally 1 character per edit from start to finish!
    - Longer /start cards: strict 1-by-1 character reveal for the opening characters,
      then smooth accelerated typewriter frames to complete the full message without hitting Telegram FloodWait.
    Returns frames EXCLUDING the final cursor-free complete text (caller sends final text + keyboard).
    """
    clean = str(full_text or "").strip()
    if not clean:
        return []

    units = _split_graphemes(clean)
    vis_ends: list[int] = []
    for idx, g in enumerate(units, start=1):
        if g.strip():
            vis_ends.append(idx)

    total_vis = len(vis_ends)
    if total_vis <= 1:
        return []

    step_candidates = vis_ends[:-1]
    if not step_candidates:
        return []

    budget = max(2, int(max_edits))
    if len(step_candidates) <= budget:
        chosen_ends = step_candidates
    else:
        # Phase 1: True 1-by-1 character typing for the first ~10 visible characters!
        one_by_one_count = min(10, max(4, budget - 6))
        phase1 = step_candidates[:one_by_one_count]
        rem = step_candidates[one_by_one_count:]
        rem_slots = max(1, budget - len(phase1))

        # Phase 2: Smooth progressive typing across the rest of the message
        phase2: list[int] = []
        if rem:
            for k in range(1, rem_slots + 1):
                frac = (k / float(rem_slots)) ** 1.35
                pos = min(len(rem) - 1, max(0, int(round(frac * (len(rem) - 1)))))
                end_i = rem[pos]
                if not phase2 or end_i > phase2[-1]:
                    phase2.append(end_i)
        chosen_ends = phase1 + phase2

    frames: list[str] = []
    last_frame = ""
    max_body_len = 4090 - len(cursor)
    for end_i in chosen_ends:
        piece = "".join(units[:end_i])
        if len(piece) > max_body_len:
            piece = piece[:max_body_len]
        frame = f"{piece}{cursor}"
        if frame != last_frame and frame != clean:
            frames.append(frame)
            last_frame = frame
    return frames


async def _send_animated_start_message(
    message,
    welcome_text: str,
    reply_markup: InlineKeyboardMarkup,
    *,
    user_id: int,
) -> None:
    """Send `/start` welcome text with smooth character-by-character edit animation & FloodWait safety."""
    global _START_ANIM_SEQ
    text_final = str(welcome_text or "").strip() or "👋 Welcome to ELISHA!"
    if not _START_ANIM_ENABLED or len(text_final) < 3:
        await message.reply_text(text_final, reply_markup=reply_markup)
        return

    frames = _build_typewriter_frames(text_final, max_edits=_START_ANIM_MAX_EDITS)
    if not frames:
        await message.reply_text(text_final, reply_markup=reply_markup)
        return

    _START_ANIM_SEQ += 1
    run_id = _START_ANIM_SEQ
    _ACTIVE_START_ANIM[int(user_id)] = run_id

    try:
        sent = await message.reply_text(frames[0])
    except Exception:
        await message.reply_text(text_final, reply_markup=reply_markup)
        return

    for frame in frames[1:]:
        if _ACTIVE_START_ANIM.get(int(user_id)) != run_id:
            with contextlib.suppress(Exception):
                await sent.edit_text(text_final, reply_markup=reply_markup)
            return

        await asyncio.sleep(_START_ANIM_DELAY_SEC)

        if _ACTIVE_START_ANIM.get(int(user_id)) != run_id:
            with contextlib.suppress(Exception):
                await sent.edit_text(text_final, reply_markup=reply_markup)
            return

        try:
            await sent.edit_text(frame)
        except RetryAfter as exc:
            wait_s = min(3.0, max(0.3, float(getattr(exc, "retry_after", 1.0) or 1.0)))
            await asyncio.sleep(wait_s)
            break
        except BadRequest as exc:
            err_low = str(exc).lower()
            if "message is not modified" in err_low:
                continue
            if "message to edit not found" in err_low:
                return
            break
        except (Forbidden, TelegramError):
            break
        except Exception:
            break

    await asyncio.sleep(min(0.12, _START_ANIM_DELAY_SEC))
    try:
        await sent.edit_text(text_final, reply_markup=reply_markup)
    except RetryAfter as exc:
        wait_s = min(4.0, max(0.5, float(getattr(exc, "retry_after", 1.5) or 1.5)))
        await asyncio.sleep(wait_s)
        with contextlib.suppress(Exception):
            await sent.edit_text(text_final, reply_markup=reply_markup)
    except BadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            with contextlib.suppress(Exception):
                await message.reply_text(text_final, reply_markup=reply_markup)
    except Exception:
        with contextlib.suppress(Exception):
            await message.reply_text(text_final, reply_markup=reply_markup)
    finally:
        if _ACTIVE_START_ANIM.get(int(user_id)) == run_id:
            _ACTIVE_START_ANIM.pop(int(user_id), None)


SCHOLARS_DM_REGISTRY = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "scholars_dm_recipients.json"
)
_scholars_registry_lock = asyncio.Lock()


async def _record_private_start(user):
    if user is None or user.is_bot or _elisha_is_owner(user.id):
        return

    async with _scholars_registry_lock:
        path = SCHOLARS_DM_REGISTRY
        path.parent.mkdir(parents=True, exist_ok=True)

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            data = {}

        key = str(user.id)
        previous = data.get(key, {})
        if not isinstance(previous, dict):
            previous = {}

        now = datetime.now(timezone.utc).isoformat()
        data[key] = {
            "id": user.id,
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "first_started_at": previous.get("first_started_at", now),
            "last_started_at": now,
        }

        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(path)


YPT_REGISTRY = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "ypt_registrations.json"
)
_ypt_registry_lock = asyncio.Lock()


async def _register_ypt_user(user):
    """Persist one YPT registration per Telegram user ID."""
    async with _ypt_registry_lock:
        path = YPT_REGISTRY
        path.parent.mkdir(parents=True, exist_ok=True)

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object")
        except FileNotFoundError:
            data = {}
        except (json.JSONDecodeError, OSError, ValueError) as exc:
            print(f"YPT_REGISTRY_READ_ERROR: {type(exc).__name__}: {exc}")
            return None

        key = str(user.id)
        if key in data:
            return False

        now = datetime.now(timezone.utc).isoformat()
        data[key] = {
            "id": user.id,
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "full_name": user.full_name,
            "registered_at": now,
        }

        tmp = path.with_suffix(".json.tmp")
        try:
            tmp.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp.replace(path)
        except OSError as exc:
            print(f"YPT_REGISTRY_WRITE_ERROR: {type(exc).__name__}: {exc}")
            return None

        return True


async def start_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Show the animated ELISHA welcome screen and notify the owner."""

    user = update.effective_user
    chat = update.effective_chat

    if user is None or chat is None:
        return

    # Notify only when someone starts the bot in private chat.
    if chat.type != "private":
        return

    await _record_private_start(user)

    # Drip explanation deep links are handled before other start payloads.
    from app.handlers.drip_explanation import deliver_start_deep_link
    if await deliver_start_deep_link(update, context):
        return

    # YPT registration is requested through the card's deep link.
    args = getattr(context, "args", None) or []
    if args and (args[0].strip().lower() in {"study_tracker", "tracker"} or args[0].strip().lower().startswith("study_tracker_")):
        from app.handlers.study_tracker import open_tracker_for_user
        await open_tracker_for_user(update, context)
        return

    if args and args[0].strip().lower() == "ypt_register":
        result = await _register_ypt_user(user)

        from html import escape
        name = escape(user.full_name or "Student")

        if result is True:
            owner_id = 8949872235
            safe_name = escape(user.full_name or "Unknown")
            safe_username = (
                f"@{escape(user.username)}"
                if user.username else "Not set"
            )
            registered_at = datetime.now(timezone.utc).strftime(
                "%d-%m-%Y %I:%M:%S %p UTC"
            )

            owner_message = (
                "🔔 <b>NEW YPT REGISTRATION</b>\n\n"
                f"👤 Name: <a href=\"tg://user?id={user.id}\">"
                f"{safe_name}</a>\n"
                f"🆔 User ID: <code>{user.id}</code>\n"
                f"🔗 Username: {safe_username}\n"
                f"🕒 Registered: <code>{registered_at}</code>"
            )

            try:
                await context.bot.send_message(
                    chat_id=owner_id,
                    text=owner_message,
                    parse_mode="HTML",
                )
            except Exception as exc:
                print(
                    f"YPT_OWNER_NOTIFY_ERROR: "
                    f"{type(exc).__name__}: {exc}"
                )
            reply = (
                "🎉 <b>YPT Registration Successful!</b>\n\n"
                f"Welcome, <b>{name}</b>!\n"
                "Your registration has been saved successfully.\n\n"
                "📚 Study together, grow together, achieve together!\n\n"
                f"🔗 <a href=\"{__import__('send_ypt_card_topic').YPT_LINK}\">JOIN OUR YPT STUDY GROUP</a>"
            )
        elif result is False:
            reply = (
                "ℹ️ <b>Already Registered!</b>\n\n"
                f"{name}, you are already registered in YPT.\n"
                'You do not need to register again. ✅\n\n'
                f"🔗 <a href=\"{__import__('send_ypt_card_topic').YPT_LINK}\">JOIN OUR YPT STUDY GROUP</a>"
            )
        else:
            reply = (
                "⚠️ <b>Registration temporarily unavailable</b>\n\n"
                "Please try again in a little while."
            )

        await context.bot.send_message(
            chat_id=chat.id,
            text=reply,
            parse_mode="HTML",
        )
        return

    OWNER_ID = 8949872235
    from html import escape

    # Notify owner in background so /start typing animation starts instantaneously!
    if not _elisha_is_owner(user.id):
        name = escape(user.full_name or "Unknown")
        clickable_name = f'<a href="tg://user?id={user.id}">{name}</a>'
        username_line = (
            f"\n🔗 Username: @{escape(user.username)}"
            if user.username
            else ""
        )
        notification = (
            "🔔 <b>NEW USER STARTED ELISHA</b>\n\n"
            f"👤 Name: {clickable_name}\n"
            f"🆔 User ID: <code>{user.id}</code>"
            f"{username_line}"
        )

        async def _notify_owner_bg():
            try:
                await context.bot.send_message(
                    chat_id=OWNER_ID,
                    text=notification,
                    parse_mode="HTML",
                )
            except Exception as exc:
                print(
                    "START_NOTIFY_OWNER_ERROR: "
                    f"{type(exc).__name__}: {exc}"
                )

        asyncio.create_task(_notify_owner_bg())

    # Welcome screen: keep each action on its own row for a clean layout.
    display_name = user.first_name or "there"
    bot_info = await context.bot.get_me()
    group_add_url = f"https://t.me/{bot_info.username}?startgroup=true"

    # Owner-editable private /start UI, configured through /UI > Private DM.
    try:
        from app.handlers.group_ui_studio import load_start_ui_config
        start_ui = load_start_ui_config()
    except Exception:
        start_ui = {}

    default_buttons = [
        [{"text": "➕ Add to Group", "url": group_add_url, "style": "success"}],
        [{"text": "📘 Help & Commands", "callback_data": "start_help_commands", "style": "primary"}],
        [{"text": "👑 Contact Owner", "callback_data": "contact_owner", "style": "primary"}],
    ]
    button_rows = start_ui.get("buttons") if isinstance(start_ui.get("buttons"), list) else default_buttons
    keyboard = []
    for row in button_rows:
        if not isinstance(row, list):
            continue
        built_row = []
        for item in row:
            if not isinstance(item, dict) or not item.get("text"):
                continue
            kwargs = {"text": str(item["text"])[:64]}
            if item.get("url"):
                kwargs["url"] = str(item["url"])
            elif item.get("callback_data"):
                kwargs["callback_data"] = str(item["callback_data"])[:64]
            else:
                continue
            if item.get("style") in {"primary", "success", "danger"}:
                kwargs["style"] = item["style"]
            if item.get("icon_custom_emoji_id"):
                kwargs["icon_custom_emoji_id"] = str(item["icon_custom_emoji_id"])
            built_row.append(InlineKeyboardButton(**kwargs))
        if built_row:
            keyboard.append(built_row)

    default_welcome_text = (
        f"👋 Welcome, {display_name}!\n\n"
        "🎓 Welcome to your Quiz Bot.\n\n"
        "📝 Create and manage quizzes\n"
        "⏱️ Run live quizzes\n"
        "🏆 Track leaderboards & statistics\n"
        "📅 Schedule upcoming quizzes\n\n"
        "👇 Choose an option below."
    )
    welcome_text = (
        str(start_ui.get("text") or default_welcome_text)
        .replace("{{first_name}}", display_name)
        .replace("{first_name}", display_name)
        .replace("{{full_name}}", user.full_name or display_name)
    )

    final_start_kb = InlineKeyboardMarkup(keyboard)
    try:
        from app.services.easy_buttons_pro import get_slot_custom_text, merge_easy_buttons
        welcome_text = get_slot_custom_text(
            "private_start_ui",
            chat_id=0,
            default_text=welcome_text,
            vars_map={"first_name": display_name, "full_name": user.full_name or display_name},
        )
        _merged_st = merge_easy_buttons("private_start_ui", chat_id=0, base_markup=final_start_kb, is_group=False)
        if _merged_st is not None:
            final_start_kb = _merged_st
    except Exception:
        pass

    await _send_animated_start_message(
        update.effective_message,
        welcome_text,
        final_start_kb,
        user_id=int(user.id),
    )


async def contact_owner_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Show a clickable owner mention without a privacy-restricted URL button."""
    query = update.callback_query
    if query is None:
        return

    await query.answer()
    owner_id = 8949872235
    try:
        owner_profile = await context.bot.get_chat(owner_id)
        owner_name = " ".join(
            part for part in (
                getattr(owner_profile, "first_name", None),
                getattr(owner_profile, "last_name", None),
            )
            if part
        ).strip()
    except Exception:
        owner_name = ""

    if not owner_name:
        owner_name = "Open Telegram profile"

    prefix = "Contact owner: "
    text = prefix + owner_name
    offset = len(prefix.encode("utf-16-le")) // 2
    length = len(owner_name.encode("utf-16-le")) // 2

    await query.message.reply_text(
        text=text,
        entities=[
            MessageEntity(
                type=MessageEntity.TEXT_LINK,
                offset=offset,
                length=length,
                url=f"tg://user?id={owner_id}",
            )
        ],
        disable_web_page_preview=True,
    )


async def start_help_commands_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """ELISHA_START_HELP_V78: Open the interactive A-to-Z Help Center from /start."""
    from app.services.help_center_pro import send_interactive_help
    await send_interactive_help(update, context)


async def start_open_menu_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    from app.handlers.group_access import request_menu_access

    query = update.callback_query

    if query is None:
        return

    chat = update.effective_chat
    if chat is not None and chat.type in ("group", "supergroup"):
        await query.answer(
            "Please use /start in the bot's private chat.",
            show_alert=True,
        )
        return

    await query.answer()

    has_access = await request_menu_access(update, context)

    if not has_access:
        return

    from app.handlers.menu import build_main_menu

    await query.edit_message_text(
        "╭──────────────────────────╮\n"
        "│      ✦ <b>ELISHA</b> ✦          │\n"
        "│        <b>QUIZ BOT</b>          │\n"
        "│   <code>SMART • SIMPLE • FAST</code>   │\n"
        "╰──────────────────────────╯\n\n"
        "<b>Choose an option:</b>",
        parse_mode="HTML",
        reply_markup=build_main_menu(_elisha_is_owner(query.from_user.id)),
    )
