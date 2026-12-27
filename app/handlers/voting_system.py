from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import os
import json
import sqlite3
from pathlib import Path
from typing import Optional

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, MessageEntity, Update
from telegram.constants import ChatType
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters
)

from app.handlers.api_keys import OWNER_ID

DB_PATH = Path(__file__).resolve().parents[2] / "voting_system.db"
PREFIX = "elvote:"
WIZARD_KEY = "elvote_wizard"


def _connect():
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def _init_db():
    with _connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS campaigns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER NOT NULL,
            chat_id INTEGER NOT NULL,
            message_thread_id INTEGER,
            message_id INTEGER,
            caption TEXT NOT NULL,
            caption_entities TEXT NOT NULL DEFAULT '[]',
            image_file_id TEXT,
            target INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'draft',
            unlocked INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS campaign_options (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
            label TEXT NOT NULL,
            style TEXT NOT NULL DEFAULT 'primary',
            position INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS campaign_votes (
            campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL,
            option_id INTEGER NOT NULL REFERENCES campaign_options(id) ON DELETE CASCADE,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (campaign_id, user_id)
        );
        """)
        # Safe migration for databases created by earlier versions of this module.
        columns = {row[1] for row in con.execute("PRAGMA table_info(campaigns)").fetchall()}
        if "message_thread_id" not in columns:
            con.execute("ALTER TABLE campaigns ADD COLUMN message_thread_id INTEGER")
        if "caption_entities" not in columns:
            con.execute("ALTER TABLE campaigns ADD COLUMN caption_entities TEXT NOT NULL DEFAULT '[]'")


def _owner_private(update: Update) -> bool:
    user = update.effective_user
    chat = update.effective_chat
    return bool(user and chat and _elisha_is_owner(user.id) and chat.type == ChatType.PRIVATE)


def _campaign(campaign_id: int):
    with _connect() as con:
        return con.execute("SELECT * FROM campaigns WHERE id=?", (campaign_id,)).fetchone()


def _options(campaign_id: int):
    with _connect() as con:
        return con.execute("""
            SELECT o.*, COUNT(v.user_id) AS votes
            FROM campaign_options o
            LEFT JOIN campaign_votes v ON v.option_id=o.id AND v.campaign_id=o.campaign_id
            WHERE o.campaign_id=?
            GROUP BY o.id ORDER BY o.position
        """, (campaign_id,)).fetchall()


def _total_votes(campaign_id: int) -> int:
    with _connect() as con:
        row = con.execute("SELECT COUNT(*) n FROM campaign_votes WHERE campaign_id=?", (campaign_id,)).fetchone()
        return int(row["n"])


def _caption_entities(campaign, bot=None):
    """Rebuild Telegram entities saved from the owner's original DM message."""
    try:
        raw = json.loads(campaign["caption_entities"] or "[]")
    except (TypeError, ValueError, KeyError):
        raw = []
    return [MessageEntity.de_json(item, bot) for item in raw]


def _post_text(campaign_id: int) -> str:
    campaign = _campaign(campaign_id)
    if not campaign:
        return "Voting campaign not found."
    opts = _options(campaign_id)
    total = sum(int(o["votes"]) for o in opts)
    target = int(campaign["target"])
    unlocked = bool(campaign["unlocked"])
    lines = [campaign["caption"], "", "━━━━━━━━━━━━━━━━━━"]
    for option in opts:
        lines.append(f'{option["label"]} — {option["votes"]}')
    lines.append("━━━━━━━━━━━━━━━━━━")
    if target > 0:
        progress = min(100, int(total * 100 / target))
        filled = min(10, int(progress / 10))
        bar = "█" * filled + "░" * (10 - filled)
        lines.extend(["", f"🎯 Unlock Goal: {target}", f"Progress: {total}/{target} · {progress}%", bar])
    if unlocked:
        lines.extend(["", "🔓 UNLOCKED — target reached!"])
    elif campaign["status"] == "closed":
        lines.extend(["", "🔒 Voting is closed."])
    else:
        lines.extend(["", "👇 Vote using the buttons below."])
    return "\n".join(lines)


def _vote_markup(campaign_id: int):
    campaign = _campaign(campaign_id)
    if not campaign:
        return None
    options = _options(campaign_id)
    if campaign["status"] != "open" or campaign["unlocked"]:
        return InlineKeyboardMarkup([[InlineKeyboardButton("🔒 Voting closed", callback_data=f"{PREFIX}closed:{campaign_id}")]])
    rows = []
    for option in options:
        style = option["style"] if option["style"] in {"primary", "success", "danger"} else "primary"
        rows.append([InlineKeyboardButton(
            f'{option["label"]} · {option["votes"]}',
            callback_data=f"{PREFIX}vote:{campaign_id}:{option['id']}",
            style=style,
        )])
    return InlineKeyboardMarkup(rows)


async def _refresh_post(context: ContextTypes.DEFAULT_TYPE, campaign_id: int):
    campaign = _campaign(campaign_id)
    if not campaign or not campaign["message_id"]:
        return False
    markup = _vote_markup(campaign_id)
    try:
        if campaign["image_file_id"]:
            await context.bot.edit_message_caption(
                chat_id=campaign["chat_id"], message_id=campaign["message_id"],
                caption=_post_text(campaign_id), caption_entities=_caption_entities(campaign, context.bot),
                reply_markup=markup,
            )
        else:
            await context.bot.edit_message_text(
                chat_id=campaign["chat_id"], message_id=campaign["message_id"],
                text=_post_text(campaign_id), entities=_caption_entities(campaign, context.bot),
                reply_markup=markup,
            )
        return True
    except BadRequest as exc:
        if "Message is not modified" in str(exc):
            return True
        return False
    except TelegramError:
        return False


def _manage_keyboard(campaign_id: int):
    campaign = _campaign(campaign_id)
    is_open = bool(campaign and campaign["status"] == "open")
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 Live Vote Count", callback_data=f"{PREFIX}stats:{campaign_id}")],
        [
            InlineKeyboardButton("🔒 Close" if is_open else "🔓 Reopen",
                                 callback_data=f"{PREFIX}toggle:{campaign_id}"),
            InlineKeyboardButton("📢 Update Post", callback_data=f"{PREFIX}refresh:{campaign_id}"),
        ],
        [InlineKeyboardButton("🗑️ Delete Voting Post", callback_data=f"{PREFIX}delete:{campaign_id}")],
        [InlineKeyboardButton("⬅️ Manage Votes", callback_data=f"{PREFIX}list")],
    ])


def _campaign_summary(campaign_id: int) -> str:
    c = _campaign(campaign_id)
    if not c:
        return "Campaign not found."
    opts = _options(campaign_id)
    total = _total_votes(campaign_id)
    lines = [f"🗳️ Campaign #{campaign_id}", f"Status: {c['status']}", f"Total voters: {total}"]
    if c["target"]:
        lines.append(f"Unlock target: {c['target']} ({min(100, total * 100 // c['target'])}%)")
    lines.extend(["", "Individual option counts:"])
    lines.extend([f"• {o['label']}: {o['votes']}" for o in opts])
    return "\n".join(lines)


def _list_keyboard():
    with _connect() as con:
        rows = con.execute("SELECT id, caption, status FROM campaigns ORDER BY id DESC LIMIT 20").fetchall()
    keyboard = [[InlineKeyboardButton(
        f"#{r['id']} · {r['caption'][:28]} [{r['status']}]",
        callback_data=f"{PREFIX}manage:{r['id']}"
    )] for r in rows]
    keyboard.append([InlineKeyboardButton("➕ Create New Vote", callback_data=f"{PREFIX}create")])
    return InlineKeyboardMarkup(keyboard)


async def voting_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _init_db()
    if not _owner_private(update):
        return
    context.user_data.pop(WIZARD_KEY, None)
    await update.effective_message.reply_text(
        "🗳️ ELISHA Voting Control Panel\n\nCreate and manage group voting campaigns.",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Create New Vote", callback_data=f"{PREFIX}create")],
            [InlineKeyboardButton("📊 Manage Votes", callback_data=f"{PREFIX}list")],
        ]),
    )


async def voting_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _owner_private(update):
        return
    state = context.user_data.get(WIZARD_KEY)
    if not state:
        return
    message = update.effective_message
    step = state.get("step")
    text = (message.text if message and message.text is not None else (message.caption if message else "")) or ""
    if step == "caption":
        if not text.strip():
            await message.reply_text('Caption cannot be empty. Please send a heading and description.')
            return
        if len(text) > 900:
            await message.reply_text('Caption exceeds 900 characters. Please shorten the text and resend.')
            return
        # Keep the exact text and its Telegram entities (blockquote, bold, italic, links, etc.).
        # Entity offsets are only valid while the original text remains unchanged.
        source_entities = message.entities if message.text is not None else message.caption_entities
        state["caption"] = text
        state["caption_entities"] = [entity.to_dict() for entity in (source_entities or [])]
        state["step"] = "chat_id"
        await message.reply_text("Send the destination group's numeric Chat ID (e.g., -1001234567890).")
    elif step == "chat_id":
        try:
            state["chat_id"] = int(text)
        except ValueError:
            await message.reply_text('Please send a valid numeric group Chat ID.')
            return
        state["step"] = "topic_id"
        await message.reply_text(
            "Now enter the Forum Topic ID. Send 0 for General chat.\n"
            "Topic ID is the message_thread_id, not the group chat ID."
        )
    elif step == "topic_id":
        try:
            topic_id = int(text)
            if topic_id < 0:
                raise ValueError
        except ValueError:
            await message.reply_text('Forum Topic ID must be 0 or a positive integer.')
            return
        state["message_thread_id"] = topic_id or None
        state["step"] = "target"
        await message.reply_text('Send the target vote count to unlock (0 = no target).')
    elif step == "target":
        try:
            target = int(text)
            if target < 0:
                raise ValueError
        except ValueError:
            await message.reply_text('Enter 0 or a positive whole number.')
            return
        state["target"] = target
        state["step"] = "button_count"
        await message.reply_text('How many buttons do you need? Send a number from 1 to 10.')
    elif step == "button_count":
        try:
            count = int(text)
            if not 1 <= count <= 10:
                raise ValueError
        except ValueError:
            await message.reply_text('Button count must be an integer between 1 and 10.')
            return
        state["button_count"] = count
        state["step"] = "options"
        await message.reply_text(
            f"Ab exactly {count} button label(s), separated by |.\n"
            "Example: Physics | Chemistry | Biology\n"
            "Har label max 48 characters."
        )
    elif step == "options":
        labels = [x.strip() for x in text.split("|") if x.strip()]
        expected = int(state.get("button_count", 0))
        if len(labels) != expected or not 1 <= len(labels) <= 10 or any(len(x) > 48 for x in labels):
            await message.reply_text(f"Exactly {expected} labels required; max 48 characters each, separated by |.")
            return
        state["options"] = labels
        state["step"] = "image"
        await message.reply_text(
            'Optional: Send a campaign image now, or tap Skip if none is needed.',
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⏭️ Skip Image", callback_data=f"{PREFIX}skipimage")]]),
        )
    elif step == "image":
        if message.photo:
            state["image_file_id"] = message.photo[-1].file_id
            await _publish_campaign(update, context)
        else:
            await message.reply_text('Please send a photo or tap the Skip Image button.')
    else:
        await message.reply_text('Wizard state expired. Please restart with /voting.')


async def _publish_campaign(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = context.user_data.get(WIZARD_KEY)
    if not state:
        return
    chat_id = int(state["chat_id"])
    try:
        dest = await context.bot.get_chat(chat_id)
        if dest.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
            await update.effective_message.reply_text('Destination must be a group or supergroup. Please restart with /voting.')
            context.user_data.pop(WIZARD_KEY, None)
            return
    except TelegramError as exc:
        await update.effective_message.reply_text(f"Group access verification failed: {exc}")
        return
    with _connect() as con:
        cur = con.execute(
            "INSERT INTO campaigns(owner_id,chat_id,message_thread_id,caption,caption_entities,image_file_id,target,status) VALUES(?,?,?,?,?,?,?,'open')",
            (OWNER_ID, chat_id, state.get("message_thread_id"), state["caption"], json.dumps(state.get("caption_entities", []), ensure_ascii=False), state.get("image_file_id"), int(state["target"])),
        )
        campaign_id = cur.lastrowid
        for i, label in enumerate(state["options"]):
            style = ("success", "primary", "primary", "danger", "primary", "primary")[i] if i < 6 else "primary"
            con.execute("INSERT INTO campaign_options(campaign_id,label,style,position) VALUES(?,?,?,?)",
                        (campaign_id, label, style, i))
    text = _post_text(campaign_id)
    markup = _vote_markup(campaign_id)
    try:
        if state.get("image_file_id"):
            sent = await context.bot.send_photo(
                chat_id=chat_id, photo=state["image_file_id"], caption=text,
                caption_entities=[MessageEntity.de_json(item, context.bot) for item in state.get("caption_entities", [])],
                reply_markup=markup, message_thread_id=state.get("message_thread_id") or None,
            )
        else:
            sent = await context.bot.send_message(
                chat_id=chat_id, text=text,
                entities=[MessageEntity.de_json(item, context.bot) for item in state.get("caption_entities", [])],
                reply_markup=markup, message_thread_id=state.get("message_thread_id") or None,
            )
    except TelegramError as exc:
        with _connect() as con:
            con.execute("UPDATE campaigns SET status='draft' WHERE id=?", (campaign_id,))
        await update.effective_message.reply_text(
            f"Campaign #{campaign_id}' was saved, but could not be posted to the group.\nError: '{exc}\n"
            'Please add the bot to the group and ensure it has permission to send messages.'
        )
        context.user_data.pop(WIZARD_KEY, None)
        return
    with _connect() as con:
        con.execute("UPDATE campaigns SET message_id=? WHERE id=?", (sent.message_id, campaign_id))
    context.user_data.pop(WIZARD_KEY, None)
    await update.effective_message.reply_text(
        f"✅ Voting campaign #{campaign_id} has been published!",
        reply_markup=_manage_keyboard(campaign_id),
    )


async def voting_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _init_db()
    query = update.callback_query
    if not query:
        return
    data = query.data or ""
    user = update.effective_user
    chat = update.effective_chat
    if data.startswith(PREFIX + "vote:"):
        parts = data.split(":")
        if len(parts) != 4:
            await query.answer("Invalid vote button.", show_alert=True)
            return
        _, _, cid_s, oid_s = parts
        try:
            cid, oid = int(cid_s), int(oid_s)
        except ValueError:
            await query.answer("Invalid vote.", show_alert=True)
            return
        c = _campaign(cid)
        if not c or c["status"] != "open" or c["unlocked"]:
            await query.answer("Voting is closed.", show_alert=True)
            return
        with _connect() as con:
            valid = con.execute("SELECT 1 FROM campaign_options WHERE id=? AND campaign_id=?", (oid, cid)).fetchone()
            if not valid:
                await query.answer("Option not found.", show_alert=True)
                return
            previous = con.execute("SELECT option_id FROM campaign_votes WHERE campaign_id=? AND user_id=?", (cid, user.id)).fetchone()
            con.execute("""
                INSERT INTO campaign_votes(campaign_id,user_id,option_id)
                VALUES(?,?,?)
                ON CONFLICT(campaign_id,user_id) DO UPDATE SET
                    option_id=excluded.option_id, updated_at=CURRENT_TIMESTAMP
            """, (cid, user.id, oid))
            target = int(c["target"])
            total = int(con.execute("SELECT COUNT(*) n FROM campaign_votes WHERE campaign_id=?", (cid,)).fetchone()["n"])
            if target > 0 and total >= target:
                con.execute("UPDATE campaigns SET unlocked=1 WHERE id=?", (cid,))
        await query.answer("Vote recorded!" if not previous else "Your vote has been changed.")
        await _refresh_post(context, cid)
        return
    if data.startswith(PREFIX + "closed:"):
        await query.answer("Voting is currently closed.", show_alert=True)
        return
    # All management actions must originate in owner's private chat.
    if not user or (not _elisha_is_owner(user.id)) or not chat or chat.type != ChatType.PRIVATE:
        await query.answer("Owner-only control.", show_alert=True)
        return
    if data == PREFIX + "create":
        context.user_data[WIZARD_KEY] = {"step": "caption"}
        await query.answer()
        await query.message.reply_text('Send the campaign heading and caption (max 900 characters).')
    elif data == PREFIX + "list":
        await query.answer()
        await query.message.reply_text("🗳️ Your voting campaigns:", reply_markup=_list_keyboard())
    elif data == PREFIX + "skipimage":
        state = context.user_data.get(WIZARD_KEY)
        if not state or state.get("step") != "image":
            await query.answer("No image step active.", show_alert=True)
            return
        await query.answer()
        await _publish_campaign(update, context)
    elif data.startswith(PREFIX + "manage:"):
        cid = int(data.split(":")[-1])
        if not _campaign(cid):
            await query.answer("Campaign not found.", show_alert=True)
            return
        await query.answer()
        await query.message.reply_text(_campaign_summary(cid), reply_markup=_manage_keyboard(cid))
    elif data.startswith(PREFIX + "stats:"):
        cid = int(data.split(":")[-1])
        await query.answer()
        await query.message.reply_text(_campaign_summary(cid), reply_markup=_manage_keyboard(cid))
    elif data.startswith(PREFIX + "toggle:"):
        cid = int(data.split(":")[-1])
        c = _campaign(cid)
        if not c:
            await query.answer("Campaign not found.", show_alert=True)
            return
        new_status = "closed" if c["status"] == "open" else "open"
        with _connect() as con:
            con.execute("UPDATE campaigns SET status=? WHERE id=?", (new_status, cid))
        await _refresh_post(context, cid)
        await query.answer(f"Voting {new_status}.")
        await query.message.reply_text(_campaign_summary(cid), reply_markup=_manage_keyboard(cid))
    elif data.startswith(PREFIX + "refresh:"):
        cid = int(data.split(":")[-1])
        ok = await _refresh_post(context, cid)
        await query.answer("Post updated." if ok else "Post update failed.", show_alert=not ok)
        await query.message.reply_text(_campaign_summary(cid), reply_markup=_manage_keyboard(cid))
    elif data.startswith(PREFIX + "delete:"):
        cid = int(data.split(":")[-1])
        c = _campaign(cid)
        if not c:
            await query.answer("Campaign not found.", show_alert=True)
            return
        try:
            if c["message_id"]:
                await context.bot.delete_message(chat_id=c["chat_id"], message_id=c["message_id"])
        except TelegramError:
            pass
        with _connect() as con:
            con.execute("UPDATE campaigns SET status='deleted', message_id=NULL WHERE id=?", (cid,))
        await query.answer("Voting post deleted.")
        await query.message.reply_text(f"🗑️ Campaign #{cid} post deletion attempted. Vote history retained.")
    else:
        await query.answer("Unknown action.", show_alert=True)


# ELISHA_AI_VOTING_STUDIO_PRO_V19
def register_voting_system(application):
    from app.services.voting_studio_pro import register_voting_studio_pro
    register_voting_studio_pro(application)

