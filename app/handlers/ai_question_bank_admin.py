from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
import os
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.question_bank_service import _question_hash

PREFIX = "aibank:"
PAGE_SIZE = 5
EDIT_STATE = "aibank_edit_id"


def _owner_private(update, owner_id):
    user = update.effective_user
    chat = update.effective_chat
    return bool(
        user and chat
        and _elisha_eq_owner(user.id, owner_id)
        and chat.type == "private"
    )


def _menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📚 Browse AI Questions", callback_data=PREFIX + "list:0")],
        [InlineKeyboardButton("🔄 Refresh", callback_data=PREFIX + "home")],
    ])


async def _home_text():
    async with SessionLocal() as session:
        total = (await session.execute(text(
            "SELECT COUNT(*) FROM question_bank WHERE source='ai_generated'"
        ))).scalar_one()

        legacy = (await session.execute(text(
            "SELECT COUNT(*) FROM question_bank WHERE source='legacy'"
        ))).scalar_one()

    return (
        "🤖 ELISHA — AI QUESTION BANK\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        f"AI-generated questions: {total:,}\n"
        f"Legacy questions: {legacy:,}\n\n"
        "Select Browse to preview, edit or delete AI-generated questions."
    )


async def _show_list(query, offset):
    async with SessionLocal() as session:
        total = (await session.execute(text(
            "SELECT COUNT(*) FROM question_bank WHERE source='ai_generated'"
        ))).scalar_one()

        rows = (await session.execute(text("""
            SELECT id, subject, chapter, question_text
            FROM question_bank
            WHERE source='ai_generated'
            ORDER BY id DESC
            LIMIT :limit OFFSET :offset
        """), {"limit": PAGE_SIZE, "offset": offset})).fetchall()

    buttons = []
    for row in rows:
        label = f"#{row[0]} | {row[1]} | {row[3][:35]}"
        buttons.append([
            InlineKeyboardButton(
                label[:60],
                callback_data=f"{PREFIX}view:{row[0]}"
            )
        ])

    nav = []
    if offset > 0:
        nav.append(InlineKeyboardButton(
            "⬅️ Previous",
            callback_data=f"{PREFIX}list:{max(0, offset-PAGE_SIZE)}"
        ))
    if offset + PAGE_SIZE < total:
        nav.append(InlineKeyboardButton(
            "Next ➡️",
            callback_data=f"{PREFIX}list:{offset+PAGE_SIZE}"
        ))
    if nav:
        buttons.append(nav)

    buttons.append([
        InlineKeyboardButton("🏠 Home", callback_data=PREFIX + "home")
    ])

    await query.edit_message_text(
        f"📚 AI QUESTION BANK\n\n"
        f"Total: {total}\n"
        f"Showing: {offset+1 if total else 0}–{min(offset+PAGE_SIZE,total)}",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def _show_question(query, question_id):
    async with SessionLocal() as session:
        row = (await session.execute(text("""
            SELECT id, subject, chapter, question_text,
                   option_a, option_b, option_c, option_d,
                   correct_option, explanation, topic, difficulty
            FROM question_bank
            WHERE id=:id AND source='ai_generated'
        """), {"id": question_id})).first()

    if not row:
        await query.answer("Question not found.", show_alert=True)
        return

    (
        qid, subject, chapter, question, a, b, c, d,
        correct, explanation, topic, difficulty
    ) = row

    body = (
        f"📝 AI QUESTION #{qid}\n"
        f"Subject: {subject}\nChapter: {chapter}\n"
        f"Topic: {topic or '—'} | Difficulty: {difficulty}\n\n"
        f"{question}\n\n"
        f"A. {a}\nB. {b}\nC. {c}\nD. {d}\n\n"
        f"Correct answer: {correct}\n\n"
        f"Explanation:\n{explanation or 'Not provided'}"
    )

    await query.edit_message_text(
        body[:4000],
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✏️ Edit", callback_data=f"{PREFIX}edit:{qid}"),
                InlineKeyboardButton("🗑 Delete", callback_data=f"{PREFIX}delask:{qid}"),
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data=PREFIX + "list:0")],
        ]),
    )


async def _callback(update, context, owner_id):
    query = update.callback_query
    if not query:
        return

    if not _owner_private(update, owner_id):
        await query.answer("Owner private access only.", show_alert=True)
        return

    data = query.data or ""
    if not data.startswith(PREFIX):
        return

    action = data[len(PREFIX):]
    await query.answer()

    if action == "home":
        await query.edit_message_text(
            await _home_text(),
            reply_markup=_menu()
        )
        return

    if action.startswith("list:"):
        await _show_list(query, max(0, int(action.split(":")[1])))
        return

    if action.startswith("view:"):
        await _show_question(query, int(action.split(":")[1]))
        return

    if action.startswith("edit:"):
        qid = int(action.split(":")[1])
        async with SessionLocal() as session:
            exists = (await session.execute(text(
                "SELECT id FROM question_bank WHERE id=:id AND source='ai_generated'"
            ), {"id": qid})).first()

        if not exists:
            await query.edit_message_text("Question not found.")
            return

        context.user_data[EDIT_STATE] = qid
        await query.message.reply_text(
            f"✏️ Editing AI Question #{qid}\n\n"
            "Send the complete updated question in this format:\n\n"
            "Question: Your question\n"
            "A: Option A\n"
            "B: Option B\n"
            "C: Option C\n"
            "D: Option D\n"
            "Correct: A\n"
            "Explanation: Your explanation\n\n"
            "All seven fields are required. Correct must be A, B, C or D.\n"
            "Send /cancel to cancel editing."
        )
        return

    if action.startswith("delask:"):
        qid = int(action.split(":")[1])
        await query.edit_message_text(
            f"⚠️ Confirm deletion of AI Question #{qid}?",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("✅ Confirm Delete", callback_data=f"{PREFIX}delete:{qid}"),
                    InlineKeyboardButton("Cancel", callback_data=f"{PREFIX}view:{qid}"),
                ]
            ])
        )
        return

    if action.startswith("delete:"):
        qid = int(action.split(":")[1])
        async with SessionLocal() as session:
            result = await session.execute(text("""
                DELETE FROM question_bank
                WHERE id=:id AND source='ai_generated'
            """), {"id": qid})
            await session.commit()

        await query.edit_message_text(
            f"{'✅ Deleted' if result.rowcount else 'Question not found'}: #{qid}",
            reply_markup=_menu()
        )


async def _edit_message(update, context, owner_id):
    if not _owner_private(update, owner_id):
        return

    qid = context.user_data.get(EDIT_STATE)
    if not qid:
        return

    message = update.effective_message
    if not message:
        return

    raw = (message.text or "").strip()
    if raw.lower() == "/cancel":
        context.user_data.pop(EDIT_STATE, None)
        await message.reply_text("Editing cancelled.")
        return

    fields = {}
    for line in raw.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields[key.strip().lower()] = value.strip()

    required = ("question", "a", "b", "c", "d", "correct", "explanation")
    if any(not fields.get(key) for key in required):
        await message.reply_text(
            "❌ Missing field. Send all seven fields in the requested format."
        )
        return

    correct = fields["correct"].upper()
    if correct not in {"A", "B", "C", "D"}:
        await message.reply_text("❌ Correct answer must be A, B, C or D.")
        return

    options = [fields["a"], fields["b"], fields["c"], fields["d"]]
    if len({x.casefold() for x in options}) != 4:
        await message.reply_text("❌ All four options must be different.")
        return

    digest = _question_hash(
        fields["question"], *options, correct
    )

    async with SessionLocal() as session:
        current = (await session.execute(text("""
            SELECT subject, chapter FROM question_bank
            WHERE id=:id AND source='ai_generated'
        """), {"id": qid})).first()

        if not current:
            context.user_data.pop(EDIT_STATE, None)
            await message.reply_text("Question no longer exists.")
            return

        duplicate = (await session.execute(text("""
            SELECT id FROM question_bank
            WHERE subject=:subject AND chapter=:chapter
              AND question_hash=:hash AND id<>:id
            LIMIT 1
        """), {
            "subject": current[0],
            "chapter": current[1],
            "hash": digest,
            "id": qid,
        })).first()

        if duplicate:
            await message.reply_text(
                f"❌ Duplicate of question #{duplicate[0]}. Edit not saved."
            )
            return

        await session.execute(text("""
            UPDATE question_bank
            SET question_text=:question,
                option_a=:a, option_b=:b, option_c=:c, option_d=:d,
                correct_option=:correct,
                explanation=:explanation,
                question_hash=:hash
            WHERE id=:id AND source='ai_generated'
        """), {
            "question": fields["question"],
            "a": fields["a"], "b": fields["b"],
            "c": fields["c"], "d": fields["d"],
            "correct": correct,
            "explanation": fields["explanation"],
            "hash": digest,
            "id": qid,
        })
        await session.commit()

    context.user_data.pop(EDIT_STATE, None)
    await message.reply_text(f"✅ AI Question #{qid} updated successfully.")


def register_ai_question_bank_handlers(application, owner_id):
    async def command(update, context):
        if not _owner_private(update, owner_id):
            return
        await update.effective_message.reply_text(
            await _home_text(),
            reply_markup=_menu()
        )

    async def callback(update, context):
        await _callback(update, context, owner_id)

    async def edit_message(update, context):
        await _edit_message(update, context, owner_id)

    application.add_handler(
        CommandHandler("aibank", command, filters=filters.ChatType.PRIVATE),
        group=10,
    )
    application.add_handler(
        CommandHandler("cancel", edit_message, filters=filters.ChatType.PRIVATE),
        group=10,
    )
    application.add_handler(
        CallbackQueryHandler(callback, pattern=r"^aibank:"),
        group=10,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
            edit_message,
        ),
        group=10,
    )

