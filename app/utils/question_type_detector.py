"""Detect question formats used by the shared Question Library.

The library schema predates explicit question-type metadata, so this helper
uses clear NCERT/NEET stem markers and defaults safely to normal MCQ.
"""
from __future__ import annotations

import re

ASSERTION_REASON = "assertion_reason"
STATEMENT_BASED = "statement_based"
NORMAL = "normal"
POLL_HINT = "📊 See above question 👆"


def detect_question_type(question_text: str, explicit_type: str | None = None) -> str:
    value = str(explicit_type or "").strip().lower().replace("-", "_").replace(" ", "_")
    if value in {ASSERTION_REASON, "assertion", "assertion_reason", "assertionreason", "ar"}:
        return ASSERTION_REASON
    if value in {STATEMENT_BASED, "statement", "statements", "statementbased"}:
        return STATEMENT_BASED

    text = str(question_text or "").strip()
    lower = text.lower()
    # Explicit A/R labels take precedence over general statement wording.
    if (
        re.search(r"\bassertion\s*\(?\s*a\s*\)?\s*[:：\-]", lower)
        or re.search(r"\breason\s*\(?\s*r\s*\)?\s*[:：\-]", lower)
        or ("assertion" in lower and "reason" in lower and
            re.search(r"\b(choose|select|correct)\b", lower))
    ):
        return ASSERTION_REASON

    if (
        re.search(r"\bstatements?\s*(?:i{1,3}|iv|1|2|3|4)\b", lower)
        or re.search(r"\bstatement\s*[-#]?\s*[12]\b", lower)
        or "consider the following statements" in lower
        or "which of the following statements" in lower
        or "how many of the above statements" in lower
    ):
        return STATEMENT_BASED

    return NORMAL


def needs_question_message(question_text: str, explicit_type: str | None = None) -> bool:
    return detect_question_type(question_text, explicit_type) in {
        STATEMENT_BASED, ASSERTION_REASON
    }
