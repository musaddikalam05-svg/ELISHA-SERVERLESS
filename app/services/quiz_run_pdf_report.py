# Automatic PDF report generator for completed Telegram quiz runs.
from __future__ import annotations

import html
import io
import logging
import re
from collections import Counter, defaultdict

from sqlalchemy import select, text
from telegram.error import RetryAfter

log = logging.getLogger(__name__)


def _safe_text(value):
    value = str(value if value is not None else "—")
    return value.replace("\x00", "").strip() or "—"


def _option_letter(value):
    value = str(value or "").strip().upper()
    if value in {"A", "B", "C", "D"}:
        return value
    if value in {"0", "1", "2", "3"}:
        return "ABCD"[int(value)]
    return value[:1] if value else "—"


async def _ensure_report_columns(session):
    result = await session.execute(text("PRAGMA table_info(quiz_runs)"))
    columns = {row[1] for row in result.fetchall()}
    if "result_pdf_status" not in columns:
        await session.execute(text(
            "ALTER TABLE quiz_runs ADD COLUMN result_pdf_status VARCHAR(20)"
        ))
    if "result_pdf_message_id" not in columns:
        await session.execute(text(
            "ALTER TABLE quiz_runs ADD COLUMN result_pdf_message_id INTEGER"
        ))
    await session.commit()


def _build_pdf(group_title, quiz_title, questions, attempts, responses, users_by_id):
    """Build a premium educational PDF. Never include participant data."""
    import os
    import html
    import io
    import re

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
        PageBreak, KeepTogether, HRFlowable,
    )

    # Premium navy / teal / gold palette.
    navy = colors.HexColor("#10243A")
    navy2 = colors.HexColor("#183B56")
    teal = colors.HexColor("#087E8B")
    gold = colors.HexColor("#D5A642")
    ink = colors.HexColor("#203448")
    muted = colors.HexColor("#617487")
    border = colors.HexColor("#C6DCE5")
    pale_blue = colors.HexColor("#EAF4F8")
    pale_teal = colors.HexColor("#E4F4F2")
    pale_gold = colors.HexColor("#FFF6DF")
    pale_green = colors.HexColor("#E6F4E9")
    green = colors.HexColor("#237447")
    pale_red = colors.HexColor("#FCEBE9")
    red = colors.HexColor("#B84242")
    white = colors.white

    # ELISHA_UNICODE_FONT_FIX_V1 — keep Unicode; never ASCII-strip formulas.
    from app.services.pdf_unicode_support import register_unicode_fonts
    unicode_fonts_ready = register_unicode_fonts()
    regular = "ElishaDevanagari" if "ElishaDevanagari" in pdfmetrics.getRegisteredFontNames() else "ElishaNoto"
    bold = "ElishaDevanagari-Bold" if "ElishaDevanagari-Bold" in pdfmetrics.getRegisteredFontNames() else "ElishaNoto-Bold"
    if regular not in pdfmetrics.getRegisteredFontNames():
        regular, bold = "Helvetica", "Helvetica-Bold"

    def safe(value, fallback="—"):
        value = str(value if value is not None else fallback)
        value = value.replace("\x00", "").strip()
        return value or fallback

    def esc(value):
        return html.escape(safe(value)).replace("\n", "<br/>")

    def letter(value):
        value = safe(value, "").strip().upper()
        if value in ("A", "B", "C", "D"):
            return value
        if value in ("0", "1", "2", "3"):
            return "ABCD"[int(value)]
        return "—"

    def clean_question(value):
        return re.sub(
            r"^\s*Q\s*\d+\s*[:.)-]\s*", "", safe(value),
            count=1, flags=re.IGNORECASE,
        ).strip()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        rightMargin=15*mm, leftMargin=15*mm,
        topMargin=17*mm, bottomMargin=17*mm,
        title=f"{safe(quiz_title)} — Study Report",
        author=safe(group_title),
    )

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="CoverBrandX", fontName=bold, fontSize=23, leading=29,
        textColor=white, alignment=TA_CENTER, spaceAfter=8,
    ))
    styles.add(ParagraphStyle(
        name="CoverSubtitleX", fontName=regular, fontSize=10, leading=15,
        textColor=colors.HexColor("#DCEAF3"), alignment=TA_CENTER,
    ))
    styles.add(ParagraphStyle(
        name="SectionPremiumX", fontName=bold, fontSize=15, leading=20,
        textColor=navy, spaceBefore=4, spaceAfter=10,
    ))
    styles.add(ParagraphStyle(
        name="QuestionPremiumX", fontName=bold, fontSize=9.5, leading=14,
        textColor=navy, spaceAfter=6,
    ))
    styles.add(ParagraphStyle(
        name="BodyPremiumX", fontName=regular, fontSize=8.5, leading=12,
        textColor=ink, spaceAfter=3, wordWrap="CJK",
    ))
    styles.add(ParagraphStyle(
        name="OptionPremiumX", fontName=regular, fontSize=8.2, leading=11,
        textColor=ink, leftIndent=5, spaceAfter=2, wordWrap="CJK",
    ))
    styles.add(ParagraphStyle(
        name="SmallPremiumX", fontName=regular, fontSize=7.2, leading=10,
        textColor=muted,
    ))
    styles.add(ParagraphStyle(
        name="AnswerPremiumX", fontName=bold, fontSize=9, leading=13,
        textColor=green, spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="SolutionPremiumX", fontName=regular, fontSize=8.5, leading=12,
        textColor=ink, spaceAfter=4, wordWrap="CJK",
    ))
    styles.add(ParagraphStyle(
        name="TableHeadPremiumX", fontName=bold, fontSize=7.5, leading=9,
        textColor=white, alignment=TA_CENTER,
    ))
    styles.add(ParagraphStyle(
        name="TableCellPremiumX", fontName=regular, fontSize=8, leading=10,
        textColor=ink, alignment=TA_CENTER,
    ))

    def para(value, style="BodyPremiumX"):
        return Paragraph(esc(value), styles[style])

    story = [Spacer(1, 14*mm)]

    # Cover panel.
    cover_content = [
        Spacer(1, 5*mm),
        para(safe(group_title), "CoverBrandX"),
        para("QUIZ • ANSWER KEY • DETAILED SOLUTIONS", "CoverSubtitleX"),
        Spacer(1, 6*mm),
        para(safe(quiz_title), "CoverSubtitleX"),
        Spacer(1, 5*mm),
    ]
    cover = Table([[cover_content]], colWidths=[180*mm])
    cover.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), navy),
        ("BOX", (0, 0), (-1, -1), 1.8, gold),
        ("LINEBELOW", (0, 0), (-1, -1), 3, teal),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ]))
    story += [cover, Spacer(1, 10*mm)]

    total_q = len(questions)
    stats = Table([[
        [para(str(total_q), "SectionPremiumX"),
         para("QUESTIONS", "SmallPremiumX")],
        [para("A–D", "SectionPremiumX"),
         para("MULTIPLE-CHOICE FORMAT", "SmallPremiumX")],
        [para("3 PARTS", "SectionPremiumX"),
         para("PAPER • KEY • SOLUTIONS", "SmallPremiumX")],
    ]], colWidths=[60*mm]*3)
    stats.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), pale_blue),
        ("BOX", (0, 0), (-1, -1), 0.8, border),
        ("INNERGRID", (0, 0), (-1, -1), 0.6, border),
        ("LINEABOVE", (0, 0), (-1, 0), 2, gold),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story += [
        stats, Spacer(1, 8*mm),
        para("A focused revision resource: attempt the questions first, "
             "check the answer key next, then review the explanations."),
        Spacer(1, 4*mm),
        HRFlowable(width="100%", thickness=1, color=gold),
        PageBreak(),
    ]

    # Part I: question paper — intentionally no correct answers or explanations.
    story.append(para("01  |  QUESTION PAPER", "SectionPremiumX"))
    story.append(para(
        "Choose the best option for each question. Answers are not shown "
        "in this section.", "SmallPremiumX",
    ))
    story.append(Spacer(1, 4*mm))

    answer_key = []
    for idx, q in enumerate(questions, 1):
        correct = letter(getattr(q, "correct_option", None))
        answer_key.append((idx, correct))

        block = [
            Paragraph(
                f"<b>Q{idx}.</b> {esc(clean_question(getattr(q, 'question_text', None)))}",
                styles["QuestionPremiumX"],
            )
        ]
        for option_letter, attr in zip(
            "ABCD", ("option_a", "option_b", "option_c", "option_d")
        ):
            block.append(Paragraph(
                f"<b>{option_letter}.</b> {esc(getattr(q, attr, None))}",
                styles["OptionPremiumX"],
            ))
        block.append(Spacer(1, 2*mm))

        card = Table([[block]], colWidths=[180*mm])
        card.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1),
             pale_blue if idx % 2 else pale_teal),
            ("BOX", (0, 0), (-1, -1), 0.7, border),
            ("LINEBEFORE", (0, 0), (0, -1), 3, teal),
            ("LINEABOVE", (0, 0), (-1, 0), 1.1, gold),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(KeepTogether([card, Spacer(1, 3*mm)]))

    # Part II: answer key.
    story += [PageBreak(), para("02  |  ANSWER KEY", "SectionPremiumX")]
    story.append(para(
        "Use this section only after attempting the question paper.",
        "SmallPremiumX",
    ))
    story.append(Spacer(1, 4*mm))

    key_rows = [[
        para("QUESTION", "TableHeadPremiumX"),
        para("CORRECT OPTION", "TableHeadPremiumX"),
    ]]
    key_rows.extend([
        [para(f"Q{number}", "TableCellPremiumX"),
         para(answer, "TableCellPremiumX")]
        for number, answer in answer_key
    ])
    key_table = Table(key_rows, colWidths=[70*mm, 70*mm], repeatRows=1)
    key_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy2),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, pale_blue]),
        ("GRID", (0, 0), (-1, -1), 0.45, border),
        ("LINEBELOW", (0, 0), (-1, 0), 1.5, gold),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(key_table)

    # Part III: stored explanations only; never invent missing science.
    story += [PageBreak(), para("03  |  DETAILED SOLUTIONS", "SectionPremiumX")]
    story.append(para(
        "Solutions below use the explanation saved with each question. "
        "Where no explanation is stored, that gap is stated explicitly.",
        "SmallPremiumX",
    ))
    story.append(Spacer(1, 4*mm))

    for idx, q in enumerate(questions, 1):
        chapter = safe(getattr(q, "chapter", None), "")
        explanation = safe(getattr(q, "explanation", None), "")
        correct = letter(getattr(q, "correct_option", None))

        solution_block = [
            Paragraph(f"Q{idx}. {esc(clean_question(getattr(q, 'question_text', None)))}",
                      styles["QuestionPremiumX"]),
            Paragraph(f"Correct option: {esc(correct)}",
                      styles["AnswerPremiumX"]),
        ]
        if chapter and chapter != "—":
            solution_block.append(para(f"Chapter: {chapter}", "SmallPremiumX"))
        if explanation and explanation != "—":
            solution_block.append(Paragraph(
                f"<b>Explanation</b><br/>{esc(explanation)}",
                styles["SolutionPremiumX"],
            ))
        else:
            solution_block.append(Paragraph(
                "<b>Explanation not provided.</b> No additional explanation "
                "was stored for this question.",
                styles["SolutionPremiumX"],
            ))

        solution_block.append(Spacer(1, 2*mm))
        solution_card = Table([[solution_block]], colWidths=[180*mm])
        solution_card.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1),
             pale_green if idx % 2 else pale_gold),
            ("BOX", (0, 0), (-1, -1), 0.7, border),
            ("LINEBEFORE", (0, 0), (0, -1), 3, green if idx % 2 else gold),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]))
        story.append(KeepTogether([solution_card, Spacer(1, 3*mm)]))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFillColor(navy)
        canvas.rect(0, A4[1]-4*mm, A4[0], 4*mm, fill=1, stroke=0)
        canvas.setFillColor(gold)
        canvas.rect(0, A4[1]-4*mm, 4*mm, 4*mm, fill=1, stroke=0)

        canvas.setStrokeColor(border)
        canvas.setLineWidth(0.55)
        canvas.roundRect(
            7*mm, 5*mm, A4[0]-14*mm, A4[1]-14*mm,
            3*mm, fill=0, stroke=1,
        )
        canvas.setStrokeColor(gold)
        canvas.setLineWidth(0.7)
        canvas.line(15*mm, 12*mm, A4[0]-15*mm, 12*mm)
        canvas.setFont(regular, 7)
        canvas.setFillColor(muted)
        canvas.drawString(15*mm, 7*mm, safe(group_title)[:90])
        canvas.drawRightString(A4[0]-15*mm, 7*mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    buffer.seek(0)
    return buffer


async def send_quiz_run_pdf_report(
    *, bot, session, quiz_run_id, quiz, questions, leaderboard_rows,
    chat_id, message_thread_id=None,
):
    # SQLite-backed delivery guard; no Alembic executable is required.
    await _ensure_report_columns(session)
    state_result = await session.execute(text(
        "SELECT result_pdf_status, result_pdf_message_id FROM quiz_runs WHERE id = :id"
    ), {"id": quiz_run_id})
    state = state_result.first()
    if state and (state[0] in {"sent", "sending"} or state[1]):
        log.warning("QuizRun %s PDF already handled (status=%s); skipping duplicate.", quiz_run_id, state[0])
        return

    claim_update = await session.execute(text(
        "UPDATE quiz_runs SET result_pdf_status = 'sending' WHERE id = :id "
        "AND (result_pdf_status IS NULL OR result_pdf_status = 'failed')"
    ), {"id": quiz_run_id})
    await session.commit()
    if claim_update.rowcount != 1:
        log.warning("QuizRun %s PDF claim not acquired; skipping.", quiz_run_id)
        return

    # Privacy-first analytics PDF: do not fetch participant attempts,
    # responses, user profiles, scores, or individual performance.
    attempts, responses, users_by_id = [], [], {}

    import unicodedata

    try:
        chat = await bot.get_chat(chat_id)
        raw_group_title = (
            getattr(chat, "title", None)
            or getattr(chat, "full_name", None)
            or "Quiz Group"
        )
        group_title = _safe_text(
            unicodedata.normalize("NFKC", str(raw_group_title))
        )
        log.info(
            "QuizRun %s PDF group title resolved: chat_id=%s, title=%r",
            quiz_run_id, chat_id, group_title,
        )
    except Exception:
        log.exception(
            "QuizRun %s PDF group-title fetch failed for chat_id=%s.",
            quiz_run_id, chat_id,
        )
        group_title = "Quiz Group"

    pdf = _build_pdf(group_title, _safe_text(quiz.title), questions, attempts, responses, users_by_id)
    filename_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", group_title).strip("_")[:45] or "quiz_group"
    caption = (
        f"📘 <b>{html.escape(group_title)}</b>\n"
        "📊 <b>Quiz Analytics</b>\n\n"
        "<blockquote expandable>"
        "Premium question paper, separate answer key, "
        "and detailed stored explanations."
        "</blockquote>"
    )
    kwargs = {
        "chat_id": chat_id, "document": pdf,
        "filename": f"{filename_stem}_quiz_report_{quiz_run_id}.pdf",
        "caption": caption, "parse_mode": "HTML",
    }
    if message_thread_id is not None:
        kwargs["message_thread_id"] = message_thread_id

    # Retry explicit rate limits only. Timeouts can mean Telegram accepted the
    # file, so an uncertain send remains 'sending' to avoid duplicate uploads.
    try:
        for attempt_no in range(5):
            try:
                sent = await bot.send_document(**kwargs)
                await session.execute(text(
                    "UPDATE quiz_runs SET result_pdf_status = 'sent', "
                    "result_pdf_message_id = :message_id WHERE id = :id"
                ), {"message_id": sent.message_id, "id": quiz_run_id})
                await session.commit()
                log.info("QuizRun %s PDF sent as message %s.", quiz_run_id, sent.message_id)
                return
            except RetryAfter as exc:
                if attempt_no == 4:
                    raise
                await __import__("asyncio").sleep(int(getattr(exc, "retry_after", 5)) + 1)
    except Exception:
        log.exception(
            "QuizRun %s PDF upload failed or has uncertain delivery. Status stays 'sending' "
            "to prevent duplicates; inspect/reset manually if necessary.", quiz_run_id,
        )
        return
