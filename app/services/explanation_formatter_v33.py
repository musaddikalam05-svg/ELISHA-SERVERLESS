# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v33.0 — Line-by-Line Explanation Formatter + /autoquiz Full Blockquote Engine (Non-Expandable + Expandable)."""
from __future__ import annotations

import logging
from pathlib import Path
import re
import sqlite3
from typing import Any

logger = logging.getLogger(__name__)


def _esc_html(text: Any) -> str:
    return (
        str(text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _clean_math(text: str) -> str:
    s = str(text or "").strip()
    if not s:
        return s
    try:
        from app.services import ai_smart_guard_v27 as sg
        return sg.clean_math_latex(s)
    except Exception:
        return s


def _quiz_db_path() -> Path | None:
    try:
        from app.services import miniapp_db as db
        qp = getattr(db, "QUIZ_DB_PATH", None)
        if qp and Path(qp).is_file():
            return Path(qp)
        root = getattr(db, "ROOT_DIR", None)
        if root and (Path(root) / "quiz_bot.db").is_file():
            return Path(root) / "quiz_bot.db"
    except Exception:
        pass
    cand = Path(__file__).resolve().parents[2] / "quiz_bot.db"
    return cand if cand.is_file() else None


def recover_full_explanation_from_db(partial_text: str) -> str:
    """If a legacy handler truncated an explanation to ~195 chars ending in '...', recover the full explanation from quiz_bot.db!"""
    raw = str(partial_text or "").strip()
    if not raw or not (raw.endswith("...") or raw.endswith("…")):
        return raw

    db_path = _quiz_db_path()
    if not db_path:
        return raw

    # Strip leading heading badges like "✅ Why Option (C) is Correct:" to build a reliable substring search key
    core = re.sub(r"^[✅✔📖🧮💡\s]*", "", raw)
    core = core.rstrip(".…").strip()
    if len(core) < 28:
        return raw

    # Try exact prefix first, then stripped-heading prefix
    probes = [core[:90]]
    m_after = re.search(r"is\s+Correct\s*[:\-]\s*(.+)$", core, re.I)
    if m_after and len(m_after.group(1).strip()) >= 24:
        probes.append(m_after.group(1).strip()[:85])

    con = sqlite3.connect(db_path, timeout=5)
    try:
        cols = {str(r[1]) for r in con.execute("PRAGMA table_info(question_bank)").fetchall()}
        exp_col = next((c for c in ("explanation", "solution", "rationale") if c in cols), None)
        if not exp_col:
            return raw

        for probe in probes:
            # Escape LIKE wildcards cleanly
            esc_p = probe.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            row = con.execute(
                f"SELECT {exp_col} FROM question_bank WHERE {exp_col} LIKE ? ESCAPE '\\' ORDER BY LENGTH({exp_col}) DESC LIMIT 1",
                (f"%{esc_p}%",),
            ).fetchone()
            if row and row[0] and len(str(row[0]).strip()) > len(raw) + 10:
                return str(row[0]).strip()
    except Exception as exc:
        logger.debug("DB explanation recovery skipped: %s", exc)
    finally:
        con.close()
    return raw


def _split_sentences_clean(text: str) -> list[str]:
    """Break long dense paragraphs into clean, readable lines without breaking decimals or abbreviations."""
    s = re.sub(r"[ \t]+", " ", str(text or "").strip())
    if not s:
        return []
    # Preserve intentional newlines first
    out: list[str] = []
    for para in [p.strip() for p in s.splitlines() if p.strip()]:
        if len(para) <= 170:
            out.append(para)
            continue
        # Split on sentence boundary `. ` / `? ` / `! ` (avoiding e.g., i.e., vs., Dr., Fig., Eq., No., approx., decimals)
        parts = re.split(
            r"(?<!\be\.g)(?<!\bi\.e)(?<!\bvs)(?<!\bDr)(?<!\bMr)(?<!\bFig)(?<!\bEq)(?<!\bNo)(?<!\bSp)(?<!\d)(?<=[.!?])\s+(?=[A-Z0-9(•\-])",
            para,
        )
        for p in parts:
            p = p.strip()
            if p:
                out.append(p)
    return out


def _parse_incorrect_options(block: str) -> list[tuple[str, str]]:
    """Parse '• Option (A): ... • Option (C): ... • Option (D): ...' into clean separate (label, body) lines."""
    txt = str(block or "").strip()
    if not txt:
        return []

    # Match non-overlapping Option headers cleanly: "• Option (A):", "Option A:", "(A):", "A)"
    opt_re = re.compile(
        r"(?:^|[\n\s])(?:[•●▪◦\-–\*❌✗✘]\s*)?(?:Option\s*\(?([A-D])\)?|\(([A-D])\)|([A-D])\))\s*[:\-]?\s+",
        re.I,
    )
    matches = list(opt_re.finditer(txt))
    if matches:
        items: list[tuple[str, str]] = []
        for idx, m in enumerate(matches):
            letter = (m.group(1) or m.group(2) or m.group(3) or "").upper()
            start = m.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(txt)
            body = re.sub(r"^[•●▪◦\-–\*❌✗✘\s]+", "", txt[start:end]).strip()
            body = re.sub(r"[•●▪◦\s]+$", "", body).strip()
            if body:
                items.append((f"Option ({letter})", body))
        if items:
            return items

    # Fallback: split by explicit bullet dots or newlines
    norm = re.sub(r"(?<!\n)\s*[•●▪◦]\s+", "\n", txt)
    out: list[tuple[str, str]] = []
    for raw_ln in [x.strip() for x in norm.splitlines() if x.strip()]:
        ln = re.sub(r"^[•●▪◦\-–\*❌✗✘]+\s*", "", raw_ln).strip()
        if ln:
            out.append(("", ln))
    return out


def parse_structured_explanation(raw_text: str) -> dict[str, Any]:
    """Parse ANY messy single-paragraph explanation into structured line-by-line sections."""
    text = _clean_math(raw_text)
    if not text:
        return {
            "topic_header": "",
            "correct_heading": "",
            "correct_lines": [],
            "incorrect_heading": "",
            "incorrect_items": [],
            "remember": "",
            "raw_lines": [],
        }

    # 1) Optional leading "Subject — Chapter" line (like "Botany — Biomolecules")
    topic_header = ""
    first_nl = text.find("\n")
    if first_nl > 0 and first_nl < 75:
        first_ln = text[:first_nl].strip()
        if ("—" in first_ln or " - " in first_ln) and not re.search(r"(why\s+option|correct|remember|concept|solution|given)", first_ln, re.I):
            topic_header = first_ln
            text = text[first_nl + 1 :].strip()

    # 2) Extract trailing Remember / Key Takeaway / Tip section
    remember = ""
    m_rem = re.search(
        r"(?:^|\n|\s+)(?:📌|💡|🔑|⭐)?\s*(?:Remember|Key\s*Takeaway|Exam\s*Tip|Quick\s*Tip|Note)\s*[:\-]\s*([\s\S]+)$",
        text,
        re.I,
    )
    if m_rem and m_rem.start() > 15:
        remember = m_rem.group(1).strip()
        text = text[: m_rem.start()].strip()

    # v37_step_format: Detect Given / Find / Concept / Step 1..N / Answer format cleanly!
    if re.search(r"(?:^|\n)\s*(?:Given|Find|Concept|Step\s*1|Answer)\s*:", text, re.I):
        rem_step = ""
        m_r = re.search(r"(?:^|\n)\s*(?:📌|💡)?\s*(?:Remember|Key\s*Takeaway)\s*[:\-]\s*([\s\S]+)$", text, re.I)
        if m_r:
            rem_step = m_r.group(1).strip()
            text = text[: m_r.start()].strip()
        inc_step: list[tuple[str, str]] = []
        m_i = re.search(r"(?:^|\n)\s*(?:❌)?\s*Why\s+(?:the\s+)?Other\s+Options?\s+(?:are|is)\s+(?:Incorrect|Wrong)\s*[:\-]?\s*([\s\S]+)$", text, re.I)
        if m_i:
            inc_step = _parse_incorrect_options(m_i.group(1))
            text = text[: m_i.start()].strip()
        step_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        return {
            "topic_header": topic_header,
            "correct_heading": "Step-by-Step Solution",
            "correct_lines": step_lines,
            "incorrect_heading": "Why Other Options are Incorrect" if inc_step else "",
            "incorrect_items": inc_step,
            "remember": rem_step,
            "raw_lines": step_lines,
        }

    # 3) Split at "❌ Why Other Options are Incorrect:" (or "Why the Other Options are Wrong:")
    incorrect_heading = ""
    incorrect_items: list[tuple[str, str]] = []
    m_inc = re.search(
        r"(?:^|\n|\s+)(?:❌|✗|✘|🚫)?\s*(Why\s+(?:the\s+)?Other\s+Options?\s+(?:are|is)\s+(?:Incorrect|Wrong))\s*[:\-]?\s*([\s\S]+)$",
        text,
        re.I,
    )
    if m_inc:
        incorrect_heading = "Why Other Options are Incorrect"
        incorrect_items = _parse_incorrect_options(m_inc.group(2))
        text = text[: m_inc.start()].strip()

    # 4) Extract "✅ Why Option (X) is Correct:" heading & body
    correct_heading = ""
    m_cor = re.search(
        r"(?:^|\n|\s+)(?:✅|✔|🟢)?\s*(Why\s+Option\s*\(?[A-D]\)?\s+is\s+Correct|Why\s+This\s+is\s+Correct|Correct\s+Explanation)\s*[:\-]\s*([\s\S]+)$",
        text,
        re.I,
    )
    if m_cor:
        pre_txt = text[: m_cor.start()].strip()
        if pre_txt and not topic_header and len(pre_txt) < 75:
            topic_header = pre_txt
        correct_heading = re.sub(r"\s+", " ", m_cor.group(1)).strip()
        # Normalize Option (B) format
        correct_heading = re.sub(r"Option\s*\(?([A-D])\)?", lambda m: f"Option ({m.group(1).upper()})", correct_heading, flags=re.I)
        correct_body = m_cor.group(2).strip()
    else:
        correct_body = text.strip()

    # 5) Split numbered steps (`1. ... 2. ... 3. ...`) & long sentences onto clean separate lines
    step_norm = re.sub(r"(?<!\n)\s+(?=(?:[1-9]\.\s+[A-Z0-9Δ√(]))", "\n", correct_body)
    correct_lines = _split_sentences_clean(step_norm)

    return {
        "topic_header": topic_header,
        "correct_heading": correct_heading,
        "correct_lines": correct_lines,
        "incorrect_heading": incorrect_heading,
        "incorrect_items": incorrect_items,
        "remember": remember,
        "raw_lines": correct_lines,
    }


def format_explanation_telegram_html(
    answer_text: str,
    raw_explanation: str,
    *,
    subject: str = "",
    chapter: str = "",
    brand_prefix: str = "",
) -> str:
    """Build crisp, ZERO-TRUNCATION Telegram HTML explanation with:
    - Non-expandable <blockquote>: Answer + Concept / Why Option (X) is Correct (line-by-line, new lines!)
    - Expandable <blockquote expandable>: Why Other Options are Incorrect (each Option on a new line) + Remember / Extra details!
    """
    full_exp = recover_full_explanation_from_db(raw_explanation)
    parsed = parse_structured_explanation(full_exp)

    # Top Header (outside quotes, always crisp & visible)
    top_lines: list[str] = []
    if brand_prefix:
        top_lines.append(brand_prefix.strip())
    if subject or chapter or parsed["topic_header"]:
        hdr = parsed["topic_header"] or (" — ".join(p for p in (subject, chapter) if p))
        if hdr:
            top_lines.append(f"📚 <b>{_esc_html(hdr)}</b>")
    if answer_text:
        clean_ans = re.sub(r"^[✅✔\s]*(?:Answer\s*[:\-]\s*)?", "", str(answer_text).strip(), flags=re.I)
        top_lines.append(f"✅ <b>Answer:</b> {_esc_html(clean_ans)}")

    # Section A -> NON-EXPANDABLE <blockquote> (Core Correct Explanation — ALWAYS visible line-by-line!)
    cor_lines = parsed["correct_lines"]
    inc_items = parsed["incorrect_items"]
    rem_txt = parsed["remember"]

    non_exp_lines: list[str] = ["💡 <b>Explanation</b>", ""]
    if parsed["correct_heading"]:
        non_exp_lines.append(f"✅ <b>{_esc_html(parsed['correct_heading'])}:</b>")
    else:
        non_exp_lines.append("📖 <b>Concept / Solution:</b>")

    exp_lines: list[str] = []

    if inc_items:
        # Put ALL correct-option lines cleanly inside non-expandable quote
        for ln in cor_lines:
            non_exp_lines.append(_esc_html(ln))
        # Put ALL wrong-option lines (each starting on its own new line!) inside EXPANDABLE quote
        exp_lines.append("❌ <b>Why Other Options are Incorrect:</b>")
        for opt_lbl, opt_body in inc_items:
            if opt_lbl:
                exp_lines.append(f"• <b>{_esc_html(opt_lbl)}:</b> {_esc_html(opt_body)}")
            else:
                exp_lines.append(f"• {_esc_html(opt_body)}")
        if rem_txt:
            exp_lines.append("")
            exp_lines.append(f"📌 <b>Remember:</b>\n{_esc_html(rem_txt)}")
    else:
        # No "Why Other Options" section: keep first 2 core lines in non-expandable quote, put rest in expandable quote if long!
        if len(cor_lines) > 2 or len(" ".join(cor_lines)) > 280:
            for ln in cor_lines[:2]:
                non_exp_lines.append(_esc_html(ln))
            exp_lines.append("🔎 <b>Detailed Breakdown:</b>")
            for ln in cor_lines[2:]:
                exp_lines.append(f"• {_esc_html(ln)}")
            if rem_txt:
                exp_lines.append("")
                exp_lines.append(f"📌 <b>Remember:</b>\n{_esc_html(rem_txt)}")
        else:
            for ln in cor_lines:
                non_exp_lines.append(_esc_html(ln))
            if rem_txt:
                exp_lines.append(f"📌 <b>Remember:</b>\n{_esc_html(rem_txt)}")

    blocks: list[str] = []
    if top_lines:
        blocks.append("\n".join(top_lines))
    blocks.append("<blockquote>" + "\n".join(non_exp_lines).strip() + "</blockquote>")
    if exp_lines:
        blocks.append("<blockquote expandable>" + "\n".join(exp_lines).strip() + "</blockquote>")

    out = "\n\n".join(blocks)
    # Telegram message limit is 4096 chars — safe guard only at 3980 chars (preserving valid closing tag!)
    if len(out) > 3980:
        if "<blockquote expandable>" in out:
            pre, exp_part = out.split("<blockquote expandable>", 1)
            allow = max(200, 3950 - len(pre) - 40)
            exp_inner = exp_part.rsplit("</blockquote>", 1)[0][:allow].rstrip()
            out = pre + "<blockquote expandable>" + exp_inner + "…</blockquote>"
        else:
            out = out[:3950].rstrip() + "…</blockquote>"
    return out


# ==============================================================================
# SAFE RUNTIME MIDDLEWARE FOR TELEGRAM BOT (/autoquiz & Quiz Explanation Messages!)
# ==============================================================================
_PTB_HOOKED = False


def _transform_outgoing_autoquiz_explanation(text: str) -> tuple[str, bool]:
    """Detects outgoing /autoquiz explanation messages containing '✅ Answer:' & '💡 Explanation',
    recovers full untruncated text from quiz_bot.db if sliced, and upgrades to Non-Expandable + Expandable Blockquotes!"""
    s = str(text or "")
    if not s or "<blockquote>" in s or "<blockquote expandable>" in s:
        return s, False
    if "💡 Explanation" not in s and "Why Option (" not in s:
        return s, False
    if "✅ Answer:" not in s and "Answer:" not in s:
        return s, False

    # Strip any existing HTML tags from raw message before rebuilding cleanly
    plain = re.sub(r"<[^>]+>", "", s).strip()

    # Extract Answer line and raw explanation body
    m_ans = re.search(r"(?:^|\n)([^\n]*Answer\s*[:\-][^\n]+)", plain, re.I)
    if not m_ans:
        return s, False

    ans_line = m_ans.group(1).strip()
    pre_brand = plain[: m_ans.start()].strip()
    after_ans = plain[m_ans.end() :].strip()

    # Strip legacy "💡 Explanation", "📖 Concept", "🧮 Solution / Explanation" headers
    after_ans = re.sub(r"^(?:💡\s*Explanation\s*)+", "", after_ans, flags=re.I).strip()
    after_ans = re.sub(r"^(?:📖\s*Concept|🧮\s*Solution\s*/\s*Explanation|📖\s*Explanation)\s*", "", after_ans, flags=re.I).strip()
    if not after_ans:
        return s, False

    formatted = format_explanation_telegram_html(
        answer_text=ans_line,
        raw_explanation=after_ans,
        brand_prefix=_esc_html(pre_brand) if pre_brand else "",
    )
    return formatted, True


def install_telegram_autoquiz_blockquote_hook() -> bool:
    """Safely wraps python-telegram-bot Bot.send_message once so /autoquiz explanations ALWAYS send full line-by-line quotes!"""
    global _PTB_HOOKED
    if _PTB_HOOKED:
        return True
    try:
        from telegram import Bot  # type: ignore
        orig_send = Bot.send_message

        async def _v33_send_message(self: Any, chat_id: Any, text: Any, *args: Any, **kwargs: Any) -> Any:
            try:
                if isinstance(text, str) and ("💡 Explanation" in text or "Why Option (" in text):
                    new_txt, changed = _transform_outgoing_autoquiz_explanation(text)
                    if changed:
                        text = new_txt
                        kwargs["parse_mode"] = "HTML"
            except Exception as exc:
                logger.debug("v33 send_message format hook skipped: %s", exc)
            return await orig_send(self, chat_id, text, *args, **kwargs)

        Bot.send_message = _v33_send_message  # type: ignore[method-assign]
        _PTB_HOOKED = True
        logger.info("✨ ELISHA v33.0 /autoquiz Full Blockquote Explanation Hook active!")
        return True
    except Exception as exc:
        logger.debug("PTB Bot hook deferred: %s", exc)
        return False
