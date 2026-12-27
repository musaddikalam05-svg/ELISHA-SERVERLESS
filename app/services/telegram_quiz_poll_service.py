from telegram import Bot
from telegram.error import RetryAfter, NetworkError, TimedOut, BadRequest
import asyncio
import re

from app.models.question import Question
from app.models.group import Group
from app.services.bot_message_tracker import tracked_send_message, track_bot_message
from app.db.session import SessionLocal
from app.services.poll_option_photo_service import build_poll_options
from sqlalchemy import select



def _format_assertion_reason_html(value: str, html_escape):
    """Bold only Q•, Assertion (A), and Reason (R) labels."""
    raw = str(value or "").strip()

    def readable(text):
        text = text.strip()

        # Separate numbered statements: 1. 2. 3.
        text = re.sub(r"\s+(?=\d+[.)]\s)", "\n\n", text)

        # Keep Options heading separate.
        text = re.sub(
            r"\s+(?=Options?\s*:)",
            "\n\n",
            text,
            flags=re.I,
        )

        # Separate individual options: A. B. C. D.
        text = re.sub(r"\s+(?=[A-D][.)]\s)", "\n", text)

        # Separate complete sentences.
        text = re.sub(
            r"(?<=[.!?])\s+(?=[A-Z0-9])",
            "\n\n",
            text,
        )

        text = re.sub(r"\n{3,}", "\n\n", text)
        return html_escape(text)

    pattern = re.compile(
        r"(?is)\bAssertion\s*\(\s*A\s*\)\s*:\s*"
        r"(.*?)\s*\bReason\s*\(\s*R\s*\)\s*:\s*(.*)$"
    )
    match = pattern.search(raw)

    if match:
        before = raw[:match.start()].strip()
        assertion = match.group(1).strip()
        reason = match.group(2).strip()

        prefix = readable(before) + "\n\n" if before else ""

        return (
            prefix
            + "<b>Assertion (A):</b> "
            + html_escape(assertion)
            + "\n\n"
            + "<b>Reason (R):</b> "
            + html_escape(reason)
        )

    return readable(raw)


def _format_poll_question_text(value: str, question_number: int | None = None, total_questions: int | None = None) -> str:
    """Format native Telegram poll text as clean plain text starting with Q<n>/<total>•."""
    raw = str(value or "").strip()
    raw = re.sub(r"<[^>]+>", "", raw)
    raw = (
        raw.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
    )
    raw = re.sub(r"^(?:Q\d+/\d+•|Q•)\s*", "", raw, flags=re.I).strip()
    prefix = (
        f"Q{int(question_number)}/{int(total_questions)}• "
        if question_number and total_questions
        else "Q• "
    )
    out = prefix + raw
    return out[:297].rstrip() + "..." if len(out) > 300 else out



class TelegramQuizPollService:
    """
    Sends Telegram quiz polls for a QuizRun.

    Quiz messages are routed to the topic configured by /setquiz.
    No Telegram chat/topic IDs are hard-coded here.
    """

    def __init__(self, bot: Bot):
        self.bot = bot

    async def _telegram_call(self, func, **kwargs):
        max_attempts = 10

        for attempt in range(max_attempts):
            try:
                return await func(**kwargs)

            except RetryAfter as exc:
                wait = int(getattr(exc, "retry_after", 5)) + 1
                print(
                    f"⏳ Telegram flood control: waiting {wait}s "
                    f"(attempt {attempt + 1}/{max_attempts})"
                )
                await asyncio.sleep(wait)

            except (NetworkError, TimedOut) as exc:
                # Sending a Telegram message/poll is not safely idempotent.
                # Telegram may have accepted the request before the timeout.
                print(
                    f"🙂‍↔️ Telegram send failed without retry: {exc}. "
                    "The request may already have reached Telegram."
                )
                raise

        raise RuntimeError(
            f"Telegram API failed after {max_attempts} retries."
        )

    async def _get_quiz_thread_id(
        self,
        chat_id: int,
        message_thread_id: int | None = None,
    ) -> int | None:
        """
        Resolve the quiz topic.

        Explicit message_thread_id wins.
        Otherwise use the topic saved by /setquiz.
        """
        if message_thread_id is not None:
            return message_thread_id

        async with SessionLocal() as session:
            result = await session.execute(
                select(Group.quiz_thread_id).where(
                    Group.id == chat_id
                )
            )
            return result.scalar_one_or_none()

    async def send_quiz_start_message(
        self,
        chat_id: int,
        title: str,
        subject: str | None,
        total_questions: int,
        seconds_per_question: int,
        message_thread_id: int | None = None,
        use_saved_thread: bool = True,
    ):
        subject_text = subject or "Not set"

        if use_saved_thread:
            quiz_thread_id = await self._get_quiz_thread_id(
                chat_id=chat_id,
                message_thread_id=message_thread_id,
            )
        else:
            quiz_thread_id = message_thread_id

        thread_kwargs = {}
        if quiz_thread_id is not None:
            thread_kwargs["message_thread_id"] = quiz_thread_id

        return await self._telegram_call(
            tracked_send_message,
            bot=self.bot,
            chat_id=chat_id,
            text=(
                "◈ 𝗟𝗜𝗩𝗘 𝗤𝗨𝗜𝗭 ◈\n"
                "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n\n"
                f"{title}\n"
                f"📖 {subject_text}\n"
                f"📝 {total_questions} question(s)\n\n"
                "» First question's coming right up — lock in!"
            ),
            **thread_kwargs,
        )

    async def send_question_poll(
        self,
        chat_id: int,
        question: Question,
        question_number: int,
        total_questions: int,
        seconds_per_question: int,
        message_thread_id: int | None = None,
        use_timer: bool = True,
        use_saved_thread: bool = True,
        show_question_number: bool = True,
        drip_explanation_button: bool = False,
        poll_prompt_override: str | None = None,
        option_photo_scope: str = "live_quiz",
        options_override: list[str] | None = None,
    ):
        if use_timer and not 5 <= seconds_per_question <= 600:
            raise ValueError(
                "Telegram poll timer must be between "
                "5 and 600 seconds."
            )

        if options_override and len(options_override) == 4:
            options = [str(o) for o in options_override]
        else:
            options = [
                question.option_a,
                question.option_b,
                question.option_c,
                question.option_d,
            ]

        # Validate before calling Telegram so malformed questions fail early.
        if any(not isinstance(option, str) or not option.strip()
               for option in options):
            raise ValueError(
                f"Q{question_number}: all four poll options must be non-empty."
            )

        for option_index, option in enumerate(options, start=1):
            if len(option) > 100:
                raise ValueError(
                    f"Q{question_number}: option {option_index} has "
                    f"{len(option)} characters; maximum is 100."
                )

        question_text = (question.question_text or "").strip()
        # Live Quiz, AutoQuiz and Drip use one consistent question layout.
        # Native Telegram polls support plain text and line breaks, not HTML bold.
        if poll_prompt_override:
            _ov = re.sub(r"<[^>]+>", "", str(poll_prompt_override)).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').strip()
            if question_number and total_questions and not re.match(r"^Q\d+/\d+•", _ov, flags=re.I):
                _ov = re.sub(r"^(?:Q\d+/\d+•|Q•)\s*", "", _ov, flags=re.I).strip()
                _ov = f"Q{int(question_number)}/{int(total_questions)}• {_ov}"
            poll_question = _ov[:297].rstrip() + "..." if len(_ov) > 300 else _ov
        else:
            poll_question = _format_poll_question_text(question_text, question_number=question_number, total_questions=total_questions)

        if not 1 <= len(poll_question) <= 300:
            raise ValueError(
                f"Q{question_number}: poll question must contain "
                f"1-300 characters (got {len(poll_question)})."
            )

        correct_index = ord(
            question.correct_option.upper()
        ) - ord("A")

        if correct_index not in range(4):
            raise ValueError(
                f"Invalid correct option: "
                f"{question.correct_option}"
            )


        if use_saved_thread:
            quiz_thread_id = await self._get_quiz_thread_id(
                chat_id=chat_id,
                message_thread_id=message_thread_id,
            )
        else:
            quiz_thread_id = message_thread_id

        # Drip Explanation is sent as a separate reply message by drip_engine,
        # not attached to the poll itself. Keep the argument for compatibility.
        poll_kwargs = {}
        if quiz_thread_id is not None:
            poll_kwargs["message_thread_id"] = quiz_thread_id


        if use_timer:
            poll_kwargs["open_period"] = seconds_per_question

        poll_options = await build_poll_options(option_photo_scope, options)
        try:
            poll = await self._telegram_call(
                self.bot.send_poll,
                chat_id=chat_id,
                question=poll_question,
                options=poll_options,
                type="quiz",
                correct_option_id=correct_index,
                is_anonymous=False,
                **poll_kwargs,
            )
        except BadRequest as exc:
            # A partially configured option-photo set can be rejected by
            # Telegram (for example Answer_3_media_empty). Retry only this
            # definite validation rejection using plain text options.
            error_text = str(exc).lower()
            if "media_empty" not in error_text and "answer_" not in error_text:
                raise
            from telegram import InputPollOption
            plain_options = [InputPollOption(text=value) for value in options]
            poll = await self._telegram_call(
                self.bot.send_poll,
                chat_id=chat_id,
                question=poll_question,
                options=plain_options,
                type="quiz",
                correct_option_id=correct_index,
                is_anonymous=False,
                **poll_kwargs,
            )

        try:
            await track_bot_message(poll)
        except Exception as exc:
            print(f"⚠️ Poll message tracking failed: {exc}")

        return poll

    async def send_question_result(
        self,
        chat_id: int,
        question: Question,
        question_number: int,
        total_questions: int,
        message_thread_id: int | None = None,
        use_saved_thread: bool = True,
    ):
        correct_option = question.correct_option.upper().strip()

        option_map = {
            "A": question.option_a,
            "B": question.option_b,
            "C": question.option_c,
            "D": question.option_d,
        }

        correct_text = option_map.get(correct_option)

        if correct_text is None:
            raise ValueError(
                f"Invalid correct option: {question.correct_option}"
            )

        explanation = (question.explanation or "").strip()

        # Only format the post-question result message.
        # Do not modify the saved question or Telegram poll explanation.
        answer_line = f"✅ Answer: {correct_option}) {correct_text}"
        formatted_explanation = ""

        if explanation:
            structured_markers = (
                "📖 Concept", "🧠 Reasoning", "📌 Given",
                "🎯 To find", "🧮 Solution", "🏁 Answer:"
            )

            # Preserve explanations that already have their own structure.
            if any(marker in explanation for marker in structured_markers):
                formatted_explanation = explanation
            else:
                question_and_explanation = (
                    question.question_text + " " + explanation
                )
                numerical = bool(re.search(
                    r"\d|\b(?:calculate|calculation|solve|"
                    r"mol|moles|molarity|volume|pressure|temperature|"
                    r"velocity|acceleration|mass|energy|work|current|"
                    r"resistance|concentration|pH)\b",
                    question_and_explanation,
                    re.IGNORECASE,
                ))

                if numerical:
                    formatted_explanation = (
                        "🧮 Solution / Explanation\n"
                        f"{explanation}"
                    )
                else:
                    formatted_explanation = (
                        "📖 Concept\n"
                        f"{explanation}"
                    )

        text = answer_line

        if formatted_explanation:
            text += "\n\n💡 Explanation\n\n" + formatted_explanation

        # Split long results without dropping any explanation text.
        # Stay comfortably below Telegram's 4096-character message limit.
        max_chars = 3500
        messages = []

        remaining = text.strip()
        while remaining:
            if len(remaining) <= max_chars:
                messages.append(remaining)
                break

            # Prefer splitting at a paragraph or line boundary.
            split_at = remaining.rfind("\n", 0, max_chars + 1)

            # If no useful line break exists, split at a word boundary.
            if split_at < max_chars // 2:
                split_at = remaining.rfind(" ", 0, max_chars + 1)

            # Extremely long unbroken text: split safely at the limit.
            if split_at <= 0:
                split_at = max_chars

            chunk = remaining[:split_at].rstrip()
            if not chunk:
                split_at = max_chars
                chunk = remaining[:split_at].rstrip()

            messages.append(chunk)
            remaining = remaining[split_at:].lstrip()

        if use_saved_thread:
            quiz_thread_id = await self._get_quiz_thread_id(
                chat_id=chat_id,
                message_thread_id=message_thread_id,
            )
        else:
            quiz_thread_id = message_thread_id

        thread_kwargs = {}
        if quiz_thread_id is not None:
            thread_kwargs["message_thread_id"] = quiz_thread_id

        sent_messages = []
        total_parts = len(messages)

        for index, message_text in enumerate(messages, start=1):
            if total_parts > 1:
                message_text = (
                    f"💡 Result / Explanation — Part {index}/{total_parts}\n\n"
                    + message_text
                )

            sent = await self._telegram_call(
                tracked_send_message,
                bot=self.bot,
                chat_id=chat_id,
                text=message_text,
                **thread_kwargs,
            )
            sent_messages.append(sent)

        return sent_messages[0] if len(sent_messages) == 1 else sent_messages
