from dataclasses import dataclass
import re


@dataclass
class ParsedQuestion:
    question_text: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    correct_option: str
    explanation: str
    question_type: str = "normal"


@dataclass
class SkippedQuestion:
    question_number: str
    reason: str


@dataclass
class QuestionParseResult:
    questions: list[ParsedQuestion]
    skipped: list[SkippedQuestion]

    @property
    def total_found(self) -> int:
        return len(self.questions) + len(self.skipped)


class QuestionParseError(ValueError):
    pass


QUESTION_HEADER_RE = re.compile(
    r"^Q\s*(\d+)\s*[:.)-]\s*(.*)$",
    re.IGNORECASE,
)


OPTION_RE = re.compile(
    r"^([ABCD])\s*[).:-]\s*(.+)$",
    re.IGNORECASE,
)


ANSWER_RE = re.compile(
    r"^Answer\s*:\s*([ABCD])\s*$",
    re.IGNORECASE,
)


EXPLANATION_RE = re.compile(
    r"^Explanation\s*:\s*(.*)$",
    re.IGNORECASE,
)


def parse_questions_detailed(text: str) -> QuestionParseResult:
    if not text or not text.strip():
        raise QuestionParseError("Question text is empty.")

    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()

    # Detect every question header:
    # Q1:
    # Q 1:
    # Q1)
    # Q1.
    # Q1-
    header_matches = list(
        re.finditer(
            r"(?im)^Q\s*\d+\s*[:.)-]",
            text,
        )
    )

    if not header_matches:
        raise QuestionParseError(
            "No question headers found.\n\n"
            "Expected format such as:\n"
            "Q1: Question?\n"
            "A) Option A\n"
            "B) Option B\n"
            "C) Option C\n"
            "D) Option D\n"
            "Answer: B\n"
            "Explanation: ..."
        )

    questions: list[ParsedQuestion] = []
    skipped: list[SkippedQuestion] = []
    seen_numbers: set[int] = set()

    blocks = []

    for index, match in enumerate(header_matches):
        start = match.start()
        end = (
            header_matches[index + 1].start()
            if index + 1 < len(header_matches)
            else len(text)
        )

        blocks.append(text[start:end].strip())

    for block in blocks:
        lines = [
            line.strip()
            for line in block.split("\n")
            if line.strip()
        ]

        if not lines:
            continue

        question_match = QUESTION_HEADER_RE.match(lines[0])

        if not question_match:
            skipped.append(
                SkippedQuestion(
                    question_number="Unknown",
                    reason="Invalid question header.",
                )
            )
            continue

        question_number = question_match.group(1)
        question_number_int = int(question_number)

        if question_number_int in seen_numbers:
            skipped.append(
                SkippedQuestion(
                    question_number=f"Q{question_number}",
                    reason="Duplicate question number.",
                )
            )
            continue

        seen_numbers.add(question_number_int)
        question_text = question_match.group(2).strip()

        if not question_text:
            skipped.append(
                SkippedQuestion(
                    question_number=f"Q{question_number}",
                    reason="Question text is empty.",
                )
            )
            continue

        option_values: dict[str, str] = {}

        answer_match = None
        explanation_lines: list[str] = []

        # Preserve all lines between Q header and first option.
        # This supports multiline Assertion + Reason questions.
        question_text_lines = [question_text]
        options_started = False
        parse_failed = False

        for line in lines[1:]:
            option_match = OPTION_RE.match(line)

            if option_match:
                options_started = True

                option = option_match.group(1).upper()
                value = option_match.group(2).strip()

                if option in option_values:
                    skipped.append(
                        SkippedQuestion(
                            question_number=f"Q{question_number}",
                            reason=f"Duplicate option {option}.",
                        )
                    )
                    parse_failed = True
                    break

                option_values[option] = value
                continue

            current_answer = ANSWER_RE.match(line)

            if current_answer:
                answer_match = current_answer
                continue

            current_explanation = EXPLANATION_RE.match(line)

            if current_explanation:
                explanation_lines.append(
                    current_explanation.group(1).strip()
                )
                continue

            # Preserve question continuation lines before options.
            if not options_started and answer_match is None:
                if line.strip():
                    question_text_lines.append(line.strip())
                continue

            # Allow explanation to continue on following lines.
            if explanation_lines:
                explanation_lines.append(line)

        if parse_failed:
            continue

        question_text = "\n".join(
            part for part in question_text_lines if part
        ).strip()

        missing_options = [
            option
            for option in ("A", "B", "C", "D")
            if option not in option_values
        ]

        if missing_options:
            skipped.append(
                SkippedQuestion(
                    question_number=f"Q{question_number}",
                    reason=(
                        "Missing option(s): "
                        + ", ".join(missing_options)
                        + "."
                    ),
                )
            )
            continue

        if answer_match is None:
            skipped.append(
                SkippedQuestion(
                    question_number=f"Q{question_number}",
                    reason="Missing or invalid Answer line.",
                )
            )
            continue

        correct_option = answer_match.group(1).upper()

        explanation = " ".join(
            part for part in explanation_lines if part
        ).strip()

        if not explanation:
            skipped.append(
                SkippedQuestion(
                    question_number=f"Q{question_number}",
                    reason="Missing or empty Explanation line.",
                )
            )
            continue

        parsed_question = ParsedQuestion(
            question_text=question_text,
            option_a=option_values["A"],
            option_b=option_values["B"],
            option_c=option_values["C"],
            option_d=option_values["D"],
            correct_option=correct_option,
            explanation=explanation,
        )

        validation_errors = validate_parsed_question(parsed_question)

        if validation_errors:
            for error in validation_errors:
                skipped.append(
                    SkippedQuestion(
                        question_number=f"Q{question_number}",
                        reason=error,
                    )
                )
            continue

        questions.append(parsed_question)

    return QuestionParseResult(
        questions=questions,
        skipped=skipped,
    )


def validate_parsed_question(question: ParsedQuestion) -> list[str]:
    """
    Validate limits and values before a question enters the quiz queue.

    Telegram limits:
    - Poll question: 300 characters
    - Poll option: 100 characters each
    - Poll explanation: 200 characters
    """

    errors: list[str] = []

    question_length = len(question.question_text)
    if question_length > 300:
        errors.append(
            f"Poll question is too long ({question_length}/300 characters)."
        )

    option_limits = {
        "A": question.option_a,
        "B": question.option_b,
        "C": question.option_c,
        "D": question.option_d,
    }

    for option, value in option_limits.items():
        value_length = len(value)
        if value_length > 100:
            errors.append(
                f"Option {option} is too long ({value_length}/100 characters)."
            )

    explanation_length = len(question.explanation or "")
    if explanation_length > 200:
        errors.append(
            f"Explanation is too long ({explanation_length}/200 characters)."
        )

    if question.correct_option.upper().strip() not in {"A", "B", "C", "D"}:
        errors.append(
            f"Invalid answer key: {question.correct_option}."
        )

    return errors


def parse_questions(text: str) -> list[ParsedQuestion]:
    result = parse_questions_detailed(text)

    if not result.questions and result.skipped:
        first = result.skipped[0]
        raise QuestionParseError(
            f"{first.question_number}: {first.reason}"
        )

    return result.questions
