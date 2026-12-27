"""AI-generated, cached explanation delivery for Drip Practice polls only."""
import os
import asyncio
import json
import logging
import re
from html import escape

from telegram import Update
from telegram.error import Forbidden, TelegramError
from telegram.ext import ContextTypes
from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.groq_ai import ask_groq

log = logging.getLogger(__name__)
_generation_locks: dict[str, asyncio.Lock] = {}


def _clean_ai_text(value: str) -> str:
    """Normalize AI explanations into readable Telegram plain text."""
    import re

    result = str(value or "").replace("\r\n", "\n").replace("\r", "\n")

    # Remove math delimiters and LaTeX spacing commands.
    result = re.sub(r"\\\[|\\\]|\\\(|\\\)", "", result)
    result = result.replace("$$", "").replace("$", "")
    for old, new in {
        r"\,": " ", r"\;": " ", r"\:": " ", r"\!": "",
        r"\quad": " ", r"\qquad": " ",
        r"\times": "×", r"\cdot": "·", r"\rightarrow": "→",
        r"\pm": "±", r"\leq": "≤", r"\geq": "≥",
    }.items():
        result = result.replace(old, new)

    # Parse nested braces in fractions, including denominators such as t^{2}.
    def read_group(source, opening):
        depth = 0
        for i in range(opening, len(source)):
            if source[i] == "{":
                depth += 1
            elif source[i] == "}":
                depth -= 1
                if depth == 0:
                    return source[opening + 1:i], i + 1
        return None, None

    def convert_fractions(source):
        pattern = re.compile(r"\\(?:dfrac|frac)\s*\{")
        while True:
            match = pattern.search(source)
            if not match:
                break
            numerator, after_num = read_group(source, match.end() - 1)
            if numerator is None or after_num >= len(source) or source[after_num] != "{":
                break
            denominator, after_den = read_group(source, after_num)
            if denominator is None:
                break
            source = (
                source[:match.start()]
                + f"({numerator})/({denominator})"
                + source[after_den:]
            )
        return source

    result = convert_fractions(result)

    # Convert simple superscripts and common one-half notation.
    result = re.sub(r"\^\{([^{}]+)\}", r"^\1", result)
    result = result.replace("^2", "²").replace("^3", "³")
    result = result.replace("(1)/(2)", "½").replace("1/2", "½")

    # Remove common LaTeX text wrappers and leftover formatting.
    result = re.sub(r"\\(?:text|mathrm)\{([^{}]*)\}", r"\1", result)
    result = re.sub(r"\\(?:left|right)\b", "", result)
    result = re.sub(r"(?m)^\s*#{1,6}\s*", "", result)
    result = result.replace("**", "").replace("__", "")
    result = re.sub(r"(?m)^\s*[-*]\s+", "• ", result)

    # Normalize section spacing and remove excessive blank lines.
    headings = (
        "🟢 CORRECT ANSWER", "🔵 NCERT CONCEPT",
        "🟣 GIVEN INFORMATION", "🟣 IMPORTANT CONCEPTS",
        "🟠 FORMULA USED", "🟠 FORMULA & SYMBOLS",
        "🟡 STEP-BY-STEP SOLUTION", "🩷 QUICK REVISION",
    )
    for heading in headings:
        result = re.sub(
            r"(?m)^[ \t]*" + re.escape(heading) + r"[ \t]*:?[ \t]*",
            "\n\n" + heading + "\n",
            result,
            flags=re.IGNORECASE,
        )

    result = re.sub(
        r"(?m)^[ \t]*(?:✅\s*)?FINAL ANSWER\s*:?",
        "\n\n✅ FINAL ANSWER\n",
        result,
        flags=re.IGNORECASE,
    )
    result = re.sub(r"[ \t]+\n", "\n", result)
    result = re.sub(r"[ \t]{2,}", " ", result)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


async def _get_row(poll_id: str):
    async with SessionLocal() as session:
        result = await session.execute(text("""
            SELECT poll_id, question_text, correct_option, explanation, options_json
            FROM drip_poll_tracking WHERE poll_id = :poll_id
        """), {"poll_id": poll_id})
        row = result.mappings().first()
        return dict(row) if row else None


async def _has_answered(poll_id: str, user_id: int) -> bool:
    async with SessionLocal() as session:
        result = await session.execute(text("""
            SELECT 1 FROM drip_poll_answers
            WHERE poll_id = :poll_id AND user_id = :user_id LIMIT 1
        """), {"poll_id": poll_id, "user_id": user_id})
        return result.first() is not None


async def _get_or_generate_explanation(poll_id: str):
    """Generate once per poll and persist; concurrent clicks share the cached result."""
    lock = _generation_locks.setdefault(poll_id, asyncio.Lock())
    async with lock:
        row = await _get_row(poll_id)
        if not row:
            return None
        cached = (row.get("explanation") or "").strip()
        # Only our own generated explanation is a cache hit. Any original
        # question-bank explanation is ignored and never used as AI reference.
        if cached.startswith("[DRIP_AI_V8]") and len(cached) > 40:
            return {**row, "explanation": cached[len("[DRIP_AI_V8]"):].strip()}
        options = {}
        try:
            options = json.loads(row.get("options_json") or "{}")
        except (TypeError, json.JSONDecodeError):
            options = {}
        prompt = (
            "Write an accurate, concise, NCERT-based NEET explanation in clean Telegram text. "
            "Use colourful emojis and generous spacing. Never combine two sections on one line. "
            "Put a blank line between sections and separate solution steps. No Markdown, "
            "HTML, tables, LaTeX delimiters, or raw escape sequences. Use readable formulas. "
            "Never output backslash commands such as \\frac, \\dfrac, or \\, . "
            "Write one-half as ½, powers as t² or m/s², multiplication as ×, "
            "division as ÷, and units plainly as m, s, m/s, or m/s². "
            "Use simple text only; do not use LaTeX or Markdown. "
            "Follow this exact layout:\\n\\n"
            "🟢 CORRECT ANSWER\\n"
            "Option letter and correct answer.\\n\\n"
            "🔵 NCERT CONCEPT\\n"
            "Explain the concept in 2-4 clear sentences.\\n\\n"
            "🟣 GIVEN INFORMATION\\n"
            "List each known value on its own line, with symbol and unit.\\n\\n"
            "🟠 FORMULA USED\\n"
            "Write formulas separately and explain the symbols briefly.\\n\\n"
            "🟡 STEP-BY-STEP SOLUTION\\n"
            "Put every step on a separate line, with blank lines between major steps. "
            "Show substitution, intermediate calculations, and units. End with "
            "FINAL ANSWER clearly. For conceptual questions, explain the reasoning instead.\\n\\n"
            "🩷 QUICK REVISION\\n"
            "One short exam takeaway or common mistake.\\n\\n"
            "Keep it readable and avoid repetition. Independently verify calculations. "
            "Do not invent facts or option text. Do not silently change the supplied answer. "
            "Generate the explanation from the question, options, and correct option only. "
            "Ignore any pre-existing database explanation; it may be incorrect.\\n\\n"
            f"Question: {row.get('question_text') or ''}\\n"
            f"Options: {json.dumps(options, ensure_ascii=False)}\\n"
            f"Correct option: {row.get('correct_option') or ''}"
        )
        generated = ""
        try:
            generated = (await asyncio.to_thread(
                ask_groq,
                prompt,
                system_prompt=(
                    "You are a careful NEET Biology/Physics/Chemistry tutor. Be accurate, detailed, "
                    "NCERT-oriented, independently verify calculations, and never guess missing option text. "
                    "Use only the supplied question, options and correct option."
                ),
                max_completion_tokens=1100,
                raise_on_unavailable=True,
                temperature=0.2,
            )).strip()
        except Exception as exc:
            log.warning("Drip AI explanation generation failed for poll %s: %s", poll_id, exc)
        if generated:
            generated = _clean_ai_text(generated)
        if generated:
            async with SessionLocal() as session:
                await session.execute(text("""
                    UPDATE drip_poll_tracking SET explanation = :explanation
                    WHERE poll_id = :poll_id
                """), {"poll_id": poll_id, "explanation": "[DRIP_AI_V8]\n" + generated})
                await session.commit()
            row["explanation"] = generated
        else:
            # Never send an old/short explanation as if AI generated the detailed version.
            log.warning("No detailed AI explanation available for poll %s", poll_id)
            return None
        return row


def _format_explanation(row):
    if not row:
        return "💡 Drip Practice explanation is not available for this question."
    explanation = (row.get("explanation") or "").strip()
    if explanation.startswith("[DRIP_AI_V8]"):
        explanation = explanation[len("[DRIP_AI_V8]"):].strip()
    # Escape all database/AI text because the message is sent with HTML parse mode.
    return (
        "💡 <b>Drip Practice — Detailed Explanation</b>\n\n"
        f"<b>Question:</b> {escape(str(row.get('question_text') or ''))}\n"
        f"<b>Correct option:</b> {escape(str(row.get('correct_option') or ''))}\n\n"
        f"{escape(explanation or 'Explanation is not available yet.')}"
    )


async def _send_explanation_dm(bot, user_id: int, poll_id: str) -> bool:
    if not await _has_answered(poll_id, user_id):
        return False
    row = await _get_or_generate_explanation(poll_id)
    if not row:
        return False
    message = _format_explanation(row)
    # Telegram message limit is 4096 characters; split safely on paragraph boundaries.
    chunks = []
    while len(message) > 3900:
        cut = message.rfind("\n", 0, 3900)
        if cut < 1000:
            cut = 3900
        chunks.append(message[:cut])
        message = message[cut:].lstrip()
    chunks.append(message)
    for chunk in chunks:
        await bot.send_message(chat_id=user_id, text=chunk, parse_mode="HTML", disable_web_page_preview=True)
    return True


async def drip_explanation_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not query.from_user:
        return
    data = str(query.data or "")
    if not data.startswith("drip_exp:"):
        await query.answer("Could not identify this Drip poll.", show_alert=True)
        return
    poll_id = data[len("drip_exp:"):].strip()
    if not poll_id or len(poll_id.encode("utf-8")) > 60:
        await query.answer("Could not identify this Drip poll.", show_alert=True)
        return
    if not await _has_answered(poll_id, query.from_user.id):
        await query.answer("Answer this poll first to unlock its explanation.", show_alert=True)
        return
    try:
        sent = await _send_explanation_dm(
            context.bot, query.from_user.id, poll_id
        )
        if not sent:
            await query.answer(
                "⚠️ Detailed explanation is unavailable right now. Please try again shortly.",
                show_alert=True,
            )
            return
        await query.answer("✅ Explanation sent to your DM!", show_alert=True)
    except Forbidden:
        try:
            me = await context.bot.get_me()
            payload = "dripexp_" + poll_id
            if not me.username or len(payload) > 64:
                await query.answer("Open ELISHA's private chat and press Start, then try again.", show_alert=True)
                return
            # Telegram callback URLs are opened by the client; Start payload auto-delivers the explanation.
            await query.answer("Open ELISHA and press Start to receive your explanation in DM.", show_alert=True, url=f"https://t.me/{me.username}?start={payload}")
        except TelegramError:
            await query.answer("Open ELISHA's private chat and press Start, then try again.", show_alert=True)
    except Exception as exc:
        log.exception("Drip explanation delivery failed for poll %s user %s", poll_id, query.from_user.id)
        try:
            await query.answer("❌ DM delivery failed. Please try again shortly.", show_alert=True)
        except TelegramError:
            pass


async def deliver_start_deep_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    args = getattr(context, "args", None) or []
    if not args or not args[0].startswith("dripexp_"):
        return False
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat or chat.type != "private":
        return True
    poll_id = args[0][8:]
    if not await _has_answered(poll_id, user.id):
        await context.bot.send_message(chat_id=chat.id, text="You need to answer that exact Drip Practice poll with this Telegram account before viewing its explanation.")
        return True
    try:
        sent = await _send_explanation_dm(context.bot, user.id, poll_id)
        if not sent:
            await context.bot.send_message(
                chat_id=chat.id,
                text="⚠️ I couldn't generate the detailed explanation right now. Please try again later.",
            )
            return True
        await context.bot.send_message(
            chat_id=chat.id,
            text="✅ Your Drip Practice explanation has been sent above.",
        )
    except Exception:
        log.exception("Drip deep-link explanation delivery failed for poll %s user %s", poll_id, user.id)
        await context.bot.send_message(chat_id=chat.id, text="❌ I couldn't send the explanation right now. Please try the Explanation button again.")
    return True

