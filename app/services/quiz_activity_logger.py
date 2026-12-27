from html import escape

OWNER_ID = 8949872235
MAX_MESSAGE_LENGTH = 3900


def _chunks(text: str, size: int = MAX_MESSAGE_LENGTH) -> list[str]:
    return [
        text[i:i + size]
        for i in range(0, len(text), size)
    ] or [""]


def build_quiz_creation_report(
    *,
    creator,
    title: str,
    subject: str | None,
    group_title: str,
    target_chat_id: int,
    target_thread_id: int | None,
    quiz_id: int,
    quiz_run_id: int,
    questions,
    seconds_per_question: int,
    schedule: str,
    quiz_date=None,
    quiz_time=None,
    status: str = "created",
) -> str:
    creator_name = "Unknown"
    creator_id = "Unknown"

    if creator is not None:
        creator_name = (
            getattr(creator, "full_name", None)
            or getattr(creator, "username", None)
            or getattr(creator, "first_name", None)
            or "Unknown"
        )
        creator_id = getattr(creator, "id", "Unknown")

    lines = [
        "🛠️ QUIZ ACTIVITY REPORT",
        "",
        f"📌 Status: {status}",
        f"👤 Creator: {escape(str(creator_name))}",
        f"🆔 Creator ID: {creator_id}",
        f"📝 Title: {escape(str(title))}",
        f"📚 Subject: {escape(str(subject or 'Not set'))}",
        f"👥 Group: {escape(str(group_title))}",
        f"💬 Chat ID: {target_chat_id}",
        f"🧵 Thread ID: {target_thread_id or 'None'}",
        f"🆔 Quiz ID: {quiz_id}",
        f"🆔 Quiz Run ID: {quiz_run_id}",
        f"📊 Total Questions: {len(questions)}",
        f"⏱️ Seconds/Question: {seconds_per_question}",
        f"📅 Schedule: {escape(str(schedule))}",
    ]

    if quiz_date is not None:
        lines.append(f"🗓️ Date: {escape(str(quiz_date))}")

    if quiz_time is not None:
        lines.append(f"⏰ Time: {escape(str(quiz_time))} IST")

    lines.append("")
    lines.append("━━━━━━━━━━━━━━━━━━━━")
    lines.append("📖 COMPLETE QUIZ DETAILS")
    lines.append("━━━━━━━━━━━━━━━━━━━━")

    for index, question in enumerate(questions, start=1):
        lines.extend(
            [
                "",
                f"Q{index}: {escape(str(question.question_text))}",
                f"A) {escape(str(question.option_a))}",
                f"B) {escape(str(question.option_b))}",
                f"C) {escape(str(question.option_c))}",
                f"D) {escape(str(question.option_d))}",
                f"✅ Answer: {escape(str(question.correct_option))}",
                f"📚 Chapter: {escape(str(getattr(question, 'chapter', None) or 'Not set'))}",
                f"💡 Explanation: {escape(str(getattr(question, 'explanation', None) or 'Not provided'))}",
            ]
        )

    return "\n".join(lines)


async def send_quiz_creation_report(
    *,
    bot,
    creator,
    title: str,
    subject: str | None,
    group_title: str,
    target_chat_id: int,
    target_thread_id: int | None,
    quiz_id: int,
    quiz_run_id: int,
    questions,
    seconds_per_question: int,
    schedule: str,
    quiz_date=None,
    quiz_time=None,
    status: str = "created",
) -> None:
    report = build_quiz_creation_report(
        creator=creator,
        title=title,
        subject=subject,
        group_title=group_title,
        target_chat_id=target_chat_id,
        target_thread_id=target_thread_id,
        quiz_id=quiz_id,
        quiz_run_id=quiz_run_id,
        questions=questions,
        seconds_per_question=seconds_per_question,
        schedule=schedule,
        quiz_date=quiz_date,
        quiz_time=quiz_time,
        status=status,
    )

    for chunk in _chunks(report):
        await bot.send_message(
            chat_id=OWNER_ID,
            text=chunk,
            parse_mode="HTML",
        )
