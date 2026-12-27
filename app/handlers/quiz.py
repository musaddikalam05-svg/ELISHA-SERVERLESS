from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import re
import asyncio
from html import escape
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from telegram import (
    MessageEntity,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.ext import ContextTypes, ConversationHandler
from telegram.error import BadRequest, RetryAfter
from sqlalchemy import text as sql_text

from app.db.session import SessionLocal
from app.services.quiz_service import QuizService
from app.services.quiz_activity_logger import send_quiz_creation_report
from app.services.quiz_run_service import QuizRunService
from app.services.group_service import GroupService
from app.repositories.quiz_run_repository import QuizRunRepository
from app.services.quiz_run_poll_launcher import QuizRunPollLauncher
from app.services.bot_message_tracker import track_bot_message
from app.handlers.group_access import request_menu_access
from app.services.ai_provider_router import ask_ai
from app.services.autoquiz_job_service import AutoQuizJobService
from app.handlers.api_keys import OWNER_ID

from app.utils.question_parser import (
    ParsedQuestion,
    QuestionParseError,
    parse_questions_detailed,
)


# ============================================================
# INTEGRATED AUTOQUIZ REFERENCE STYLE BLUEPRINT
# ============================================================
AUTOQUIZ_REFERENCE_BLOCK = r'''

REFERENCE QUESTION SET — STYLE/PATTERN BLUEPRINT ONLY

These examples define the expected NEET question quality,
difficulty, reasoning depth and pattern diversity.

IMPORTANT:
- NEVER copy these questions.
- NEVER paraphrase these questions.
- NEVER make a near-identical version.
- Generate completely NEW questions.
- Use the selected SUBJECT and CHAPTER as the actual content target.
- Level and Type are metadata only.
- NEVER output Level or Type.

REFERENCE PATTERNS:

1. NCERT direct concept
2. NCERT line-based recall
3. Conceptual application
4. Statement-based
5. Multiple-statement elimination
6. Assertion-Reason
7. Numerical
8. Multi-step numerical
9. Formula application
10. Numerical trap
11. Conceptual trap
12. Matching
13. Ordering / sequence
14. Negative statement
15. Data/application
16. Multi-concept
17. Comparison
18. Reasoning-based elimination
19. Physiology application
20. Occasional JEE-style conceptual challenge

REFERENCE DIFFICULTY:
- Easy
- Moderate
- Moderate-Hard
- Hard
- Occasional JEE-style challenging

REFERENCE QUESTION STYLE EXAMPLES:

Q1: Which statement is correct regarding cyanobacteria?
A) They are eukaryotic and lack chlorophyll
B) They are prokaryotic and may perform oxygenic photosynthesis
C) They possess mitochondria for respiration
D) They always reproduce sexually
Answer: B
Explanation: Cyanobacteria are prokaryotic organisms containing chlorophyll-a and may perform oxygenic photosynthesis.

Q2: A plant has vascular tissues but does not produce seeds. Its reproductive units are:
A) Seeds
B) Fruits
C) Spores
D) Embryos
Answer: C
Explanation: Pteridophytes possess vascular tissues but reproduce through spores rather than seeds.

Q3: Which quantum number determines the shape of an orbital?
A) Principal quantum number
B) Magnetic quantum number
C) Azimuthal quantum number
D) Spin quantum number
Answer: C
Explanation: The azimuthal quantum number l determines the subshell and orbital shape.

Q4: A solution contains 0.2 mol solute in 500 mL solution. Its molarity is:
A) 0.1 M
B) 0.2 M
C) 0.4 M
D) 2.5 M
Answer: C
Explanation: Molarity = moles/volume in litres = 0.2/0.5 = 0.4 M.

Q5: Which respiratory volume remains in the lungs even after forceful expiration?
A) Tidal volume
B) Inspiratory reserve volume
C) Expiratory reserve volume
D) Residual volume
Answer: D
Explanation: Residual volume remains in the lungs even after maximum forceful expiration.

Q6: Which pair is correctly matched?
A) Ascomycetes—basidiospores
B) Basidiomycetes—basidiospores
C) Deuteromycetes—ascospores
D) Phycomycetes—basidiospores
Answer: B
Explanation: Basidiomycetes produce basidiospores externally on basidia.

Q7: Consider the following statements:
1. Bryophytes are called amphibians of the plant kingdom.
2. They possess well-developed vascular tissues.
3. Water is required for fertilisation.
Which statements are correct?
A) 1 only
B) 1 and 3 only
C) 2 and 3 only
D) 1, 2 and 3
Answer: B
Explanation: Bryophytes lack vascular tissues but require water for sexual reproduction.

Q8: The wavelength of a moving particle is given by λ = h/p. If momentum becomes four times, wavelength becomes:
A) Four times
B) Two times
C) Half
D) One-fourth
Answer: D
Explanation: Since λ is inversely proportional to momentum, fourfold momentum gives one-fourth wavelength.

Q9: A galvanic cell operates spontaneously under standard conditions. Which combination must be true?
A) E°cell < 0 and ΔG° < 0
B) E°cell > 0 and ΔG° < 0
C) E°cell < 0 and ΔG° > 0
D) E°cell = 0 and ΔG° < 0
Answer: B
Explanation: ΔG° = −nFE°cell, so spontaneous standard reactions have positive E°cell and negative ΔG°.

Q10: Tidal volume is 500 mL, respiratory rate is 12/min and dead space is 150 mL. Alveolar ventilation is:
A) 4.2 L/min
B) 5.0 L/min
C) 6.0 L/min
D) 7.8 L/min
Answer: A
Explanation: Alveolar ventilation = (500 − 150) × 12 = 4200 mL/min = 4.2 L/min.

Q11: Which statement about diatoms is incorrect?
A) Their walls contain silica
B) Their remains may form diatomaceous earth
C) They are important aquatic plankton
D) Their walls are completely absent
Answer: D
Explanation: Diatoms possess silica-impregnated cell walls called frustules.

Q12: If an electron moves from n = 4 to n = 2 in hydrogen, the emitted radiation belongs to:
A) Lyman series
B) Balmer series
C) Paschen series
D) Brackett series
Answer: B
Explanation: Transitions ending at n = 2 constitute the Balmer series.

Q13: Consider:
Assertion (A): Euglenoids can behave as autotrophs and heterotrophs.
Reason (R): They possess chlorophyll but can obtain organic nutrients in the absence of light.
A) Both A and R are true, and R correctly explains A
B) Both A and R are true, but R does not explain A
C) A is true but R is false
D) A is false but R is true
Answer: A
Explanation: Euglenoids photosynthesise in light and can obtain organic nutrients when light is unavailable.

Q14: A species has 17 protons and 18 electrons. Its charge is:
A) +1
B) −1
C) +2
D) −2
Answer: B
Explanation: Charge = protons − electrons = 17 − 18 = −1.

Q15: Which sequence correctly represents increasing energy?
A) 3s < 3p < 4s < 3d
B) 3s < 3p < 3d < 4s
C) 4s < 3s < 3p < 3d
D) 3p < 3s < 4s < 3d
Answer: A
Explanation: In the Aufbau order, 3s is followed by 3p, 4s and then 3d.

Q16: An electron and a proton have the same kinetic energy. Which has the greater de Broglie wavelength?
A) Electron
B) Proton
C) Both equal
D) Depends only on charge
Answer: A
Explanation: For equal kinetic energy, the particle with smaller mass has greater de Broglie wavelength.

Q17: A respiratory gas crosses the alveolar membrane. Which parameter is most directly responsible for its direction of movement?
A) Molecular mass
B) Partial-pressure gradient
C) Blood volume
D) Haemoglobin mass
Answer: B
Explanation: Respiratory gases diffuse according to their partial-pressure gradients.

Q18: A plant possesses vascular tissue, produces microspores and megaspores, but does not produce seeds. It most likely belongs to:
A) Bryophytes
B) Pteridophytes
C) Gymnosperms
D) Angiosperms
Answer: B
Explanation: Some pteridophytes such as Selaginella are heterosporous but reproduce through spores.

Q19: Match the following:
1. Dinoflagellates
2. Diatoms
3. Euglenoids
4. Slime moulds

a. Pellicle
b. Cellulose plates
c. Silica wall
d. Saprophytic nutrition

A) 1-b, 2-c, 3-a, 4-d
B) 1-c, 2-b, 3-d, 4-a
C) 1-a, 2-c, 3-b, 4-d
D) 1-b, 2-a, 3-c, 4-d
Answer: A
Explanation: Dinoflagellates have cellulose plates, diatoms have silica walls, euglenoids have pellicles and slime moulds are saprophytic.

Q20: A student claims that positive E°cell means a reaction must occur rapidly. The best evaluation is:
A) Correct, because positive E° determines rate
B) Correct, because E° determines activation energy
C) Incorrect, because E° indicates thermodynamic feasibility, not reaction rate
D) Incorrect, because positive E° means non-spontaneous
Answer: C
Explanation: Positive E° indicates thermodynamic spontaneity, whereas reaction rate depends on kinetics and activation energy.
'''


QUIZ_SUBJECT = 1
QUIZ_QUESTIONS = 2
QUIZ_TITLE = 3
QUIZ_TIME = 4
QUIZ_SCHEDULE = 5
QUIZ_PICK_TIME = 6
QUIZ_TARGET_GROUP = 7

IST = ZoneInfo("Asia/Kolkata")


def parse_ist_time(value: str) -> time | None:
    value = value.strip().upper().replace(" ", "")

    formats = (
        "%I:%M%p",
        "%I%p",
    )

    for fmt in formats:
        try:
            return datetime.strptime(value, fmt).time()
        except ValueError:
            continue

    return None


# Active live countdown tasks for scheduled quiz alerts.
# Key: (chat_id, message_thread_id)
_SCHEDULED_ALERT_COUNTDOWN_TASKS: dict[tuple[int, int | None], asyncio.Task] = {}


def _format_countdown(total_seconds: int) -> str:
    """Countdown with balanced spacing between time groups."""
    total_seconds = max(0, int(total_seconds))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    def bold_digits(value: str) -> str:
        return value.translate(str.maketrans(
            "0123456789",
            "𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵"
        ))

    timer = (
        f"{hours:02d}     :     "
        f"{minutes:02d}     :     "
        f"{seconds:02d}"
    )
    timer = bold_digits(timer)

    return (
        "━━━━━━━━━━━━━━━━━━━━\n"
        "✨ 𝗤𝗨𝗜𝗭 𝗦𝗧𝗔𝗥𝗧𝗦 𝗜𝗡 ✨\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"⏳ {timer}\n"
        "𝗛 𝗥 𝗦　　　 𝗠 𝗜 𝗡　　　 𝗦 𝗘 𝗖\n"
        "━━━━━━━━━━━━━━━━━━━━"
    )


def _build_scheduled_quiz_alert_text(
    group_title: str,
    title: str,
    subject: str | None,
    total_questions: int,
    seconds_per_question: int,
    starts_in: str,
    scheduled_text: str,
    chapter: str | None = None,
    subject_chapters: list[tuple[str, list[str]]] | None = None,
) -> str:
    subject_text = subject or "Mixed"
    chapter_text = chapter or "Chapter not set"

    if subject_chapters:
        subject_sections = []
        for subject_name, chapter_names in subject_chapters:
            chapter_lines = "\n".join(
                f"{index}. {str(name)}"
                for index, name in enumerate(chapter_names, 1)
            )
            if chapter_lines:
                subject_sections.append(
                    f"{str(subject_name).upper()}\n{chapter_lines}"
                )
        subject_chapter_text = "\n".join(subject_sections)
    else:
        subject_chapter_text = (
            f"{str(subject_text).upper()}\n"
            f"1. {chapter_text}"
        )

    return (
        "🔔 𝗤𝗨𝗜𝗭 𝗔𝗟𝗘𝗥𝗧 🔔\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🏆 𝗚𝗥𝗢𝗨𝗣: {group_title}\n"
        "⚜️ Crafted with dedication, shared for a greater purpose.\n"
        "— 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪\n"
        f"📖 𝗤𝗨𝗜𝗭: {title}\n"
        f"{subject_chapter_text}\n"
        f"📝 𝗤𝗨𝗘𝗦𝗧𝗜𝗢𝗡𝗦: {total_questions}\n"
        f"⏱️ 𝗧𝗜𝗠𝗘: {seconds_per_question} SEC / QUESTION\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🌸 ⏰ 𝗦𝗖𝗛𝗘𝗗𝗨𝗟𝗘𝗗: {scheduled_text} IST\n"
        f"💗 🔥 𝗚𝗘𝗧 𝗥𝗘𝗔𝗗𝗬! QUIZ STARTS AUTOMATICALLY 🚀"
    )


def _build_scheduled_quiz_alert_entities(
    text: str,
    subject_chapters: list[tuple[str, list[str]]] | None = None,
    chapter: str | None = None,
) -> list[MessageEntity]:
    """Expandable quotes for chapter lists; normal quotes for alert footer."""
    ranges = []

    def add_range(value: str, entity_type: str) -> None:
        if not value:
            return
        start = 0
        while True:
            index = text.find(value, start)
            if index < 0:
                break
            ranges.append((index, index + len(value), entity_type))
            start = index + len(value)

    if subject_chapters:
        for _, chapter_names in subject_chapters:
            chapter_block = "\n".join(
                f"{index}. {str(name)}"
                for index, name in enumerate(chapter_names, 1)
            )
            if chapter_block:
                add_range(
                    chapter_block,
                    MessageEntity.EXPANDABLE_BLOCKQUOTE,
                )
    elif chapter:
        add_range(
            f"1. {str(chapter)}",
            MessageEntity.EXPANDABLE_BLOCKQUOTE,
        )

    position = 0
    for line in text.splitlines(keepends=True):
        visible = line.rstrip("\r\n")
        if visible.startswith("⏰ 𝗦𝗖𝗛𝗘𝗗𝗨𝗟𝗘𝗗:") or visible.startswith(
            "🔥 𝗚𝗘𝗧 𝗥𝗘𝗔𝗗𝗬!"
        ):
            ranges.append(
                (position, position + len(visible), MessageEntity.BLOCKQUOTE)
            )
        position += len(line)

    entities = []
    for start, end, entity_type in sorted(set(ranges)):
        if end <= start:
            continue
        offset = len(text[:start].encode("utf-16-le")) // 2
        length = len(text[start:end].encode("utf-16-le")) // 2
        entities.append(
            MessageEntity(
                type=entity_type,
                offset=offset,
                length=length,
            )
        )
    return entities


def _create_context_task(context, coroutine):
    """Create a task from either Application or CallbackContext."""
    create_task = getattr(context, "create_task", None)
    if create_task is not None:
        return create_task(coroutine)
    return context.application.create_task(coroutine)


async def _scheduled_alert_countdown(
    context,
    chat_id: int,
    message_id: int,
    group_title: str,
    title: str,
    subject: str | None,
    total_questions: int,
    seconds_per_question: int,
    scheduled_ist: datetime,
    scheduled_text: str,
    task_key: tuple[int, int | None],
    chapter: str | None = None,
    subject_chapters: list[tuple[str, list[str]]] | None = None,
) -> None:
    """Update one scheduled quiz alert every 5 seconds until it starts."""

    try:
        while True:
            now_ist = datetime.now(IST)
            remaining_seconds = max(
                0,
                int((scheduled_ist - now_ist).total_seconds()),
            )

            if remaining_seconds <= 0:
                break

            text = _build_scheduled_quiz_alert_text(
                group_title=group_title,
                title=title,
                subject=subject,
                total_questions=total_questions,
                seconds_per_question=seconds_per_question,
                starts_in=_format_countdown(remaining_seconds),
                scheduled_text=scheduled_text,
                chapter=chapter,
                subject_chapters=subject_chapters,
            )
            entities = _build_scheduled_quiz_alert_entities(
                text, subject_chapters, chapter
            )

            try:
                await context.bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=message_id,
                    text=text,
                    entities=entities,
                )
            except RetryAfter as exc:
                await asyncio.sleep(float(exc.retry_after))
                continue
            except BadRequest as exc:
                # An identical edit is harmless; keep the countdown running.
                if "message is not modified" in str(exc).lower():
                    await asyncio.sleep(5)
                    continue

                # Stop only when the message is deleted or cannot be edited.
                print(
                    f"⚠️ Countdown stopped for message "
                    f"{message_id}: {exc}"
                )
                return
            except Exception as exc:
                print(
                    f"⚠️ Countdown update failed for message "
                    f"{message_id}: {exc}"
                )

            await asyncio.sleep(5)

        # Final state exactly at quiz start.
        try:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=_build_scheduled_quiz_alert_text(
                    group_title=group_title,
                    title=title,
                    subject=subject,
                    total_questions=total_questions,
                    seconds_per_question=seconds_per_question,
                    starts_in="starting now",
                    scheduled_text=scheduled_text,
                    chapter=chapter,
                    subject_chapters=subject_chapters,
                ).replace(
                    "🕐 Starts in starting now",
                    "🚀 Quiz is starting now",
                ),
            )
        except BadRequest:
            pass
        except Exception as exc:
            print(
                f"⚠️ Could not finalize countdown "
                f"for message {message_id}: {exc}"
            )

    except asyncio.CancelledError:
        raise
    finally:
        current_task = _SCHEDULED_ALERT_COUNTDOWN_TASKS.get(task_key)
        if current_task is asyncio.current_task():
            _SCHEDULED_ALERT_COUNTDOWN_TASKS.pop(task_key, None)


# ELISHA_AI_QUIZ_ALERT_SYNC_V1
async def send_scheduled_quiz_alert(
    context,
    chat_id: int,
    group_title: str,
    title: str,
    subject: str | None,
    total_questions: int,
    seconds_per_question: int,
    scheduled_at: datetime,
    message_thread_id: int | None = None,
    chapter: str | None = None,
    subject_chapters: list[tuple[str, list[str]]] | None = None,
    ui_key: str = "group_b53a58c42930eb44",
    alert_kind: str = "",
    force: bool = False,
    extra_delete_ids: list[int] | None = None,
):
    """Send a synced, duplicate-proof, auto-deleting AI Quiz Alert with expandable subjects."""
    task_key = (chat_id, message_thread_id)
    old_task = _SCHEDULED_ALERT_COUNTDOWN_TASKS.pop(task_key, None)
    if old_task is not None and not old_task.done():
        old_task.cancel()

    from app.services.quiz_alert_engine import send_synced_quiz_alert

    return await send_synced_quiz_alert(
        context,
        chat_id=chat_id,
        group_title=group_title,
        title=title,
        subject=subject,
        total_questions=total_questions,
        seconds_per_question=seconds_per_question,
        scheduled_at=scheduled_at,
        message_thread_id=message_thread_id,
        chapter=chapter,
        subject_chapters=subject_chapters,
        alert_kind=alert_kind,
        force=force,
        extra_delete_ids=extra_delete_ids,
    )

def build_parse_report(
    result,
    subject: str,
    source: str = "questions",
) -> str:
    """
    Show separate valid and invalid question sections.
    Never expose question text, options, answer, or explanation.
    """
    valid_questions = list(result.questions)
    invalid_questions = list(result.skipped)

    valid_count = len(valid_questions)
    invalid_count = len(invalid_questions)
    total_count = valid_count + invalid_count

    valid_numbers = []

    for index, question in enumerate(valid_questions, start=1):
        question_number = (
            getattr(question, "question_number", None)
            or getattr(question, "number", None)
        )

        if question_number is None:
            question_number = f"Q{index}"
        elif not str(question_number).upper().startswith("Q"):
            question_number = f"Q{question_number}"

        valid_numbers.append(str(question_number))

    lines = [
        "⚠️ Question Report",
        "",
        f"📊 TOTAL QUESTIONS: {total_count}",
        "",
        "━━━━━━━━━━━━━━━━━━",
        f"✅ VALID QUESTIONS: {valid_count}",
        "━━━━━━━━━━━━━━━━━━",
        "",
        " • ".join(valid_numbers),
        "",
        "",
        "━━━━━━━━━━━━━━━━━━",
        f"🙂‍↔️ INVALID QUESTIONS: {invalid_count}",
        "━━━━━━━━━━━━━━━━━━",
        "",
    ]

    for item in invalid_questions:
        lines.append(
            f"🙂‍↔️ {item.question_number} — {item.reason}"
        )

    lines.extend(
        [
            "",
            "━━━━━━━━━━━━━━━━━━",
            f"📌 {valid_count} questions are ready for the quiz.",
        ]
    )

    return "\n".join(lines)


def build_quiz_nav(back_data=None):
    rows=[]
    if back_data:
        rows.append([InlineKeyboardButton("⬅️ Back", callback_data=back_data)])
    rows.append([
        InlineKeyboardButton("🙂‍↔️ Cancel", callback_data="quiz_nav_cancel"),
        InlineKeyboardButton("🔄 Reset Operation", callback_data="quiz_nav_reset"),
    ])
    return InlineKeyboardMarkup(rows)


def build_library_question_count_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("10", callback_data="library_count:10"),
            InlineKeyboardButton("20", callback_data="library_count:20"),
            InlineKeyboardButton("30", callback_data="library_count:30"),
        ],
        [
            InlineKeyboardButton("40", callback_data="library_count:40"),
            InlineKeyboardButton("50", callback_data="library_count:50"),
            InlineKeyboardButton("60", callback_data="library_count:60"),
        ],
        [
            InlineKeyboardButton(
                "✏️ Custom",
                callback_data="library_count:custom",
            ),
        ],
        [
            InlineKeyboardButton(
                "⬅️ Back",
                callback_data="quiz_nav_back_questions",
            ),
            InlineKeyboardButton(
                "🙂‍↔️ Cancel",
                callback_data="quiz_nav_cancel",
            ),
        ],
    ])



CHAPTERS_BY_SUBJECT = {
    "Physics": [
        "Units and Measurements",
        "Motion in a Straight Line",
        "Motion in a Plane",
        "Laws of Motion",
        "Work, Energy and Power",
        "System of Particles and Rotational Motion",
        "Gravitation",
        "Mechanical Properties of Solids",
        "Mechanical Properties of Fluids",
        "Thermal Properties of Matter",
        "Thermodynamics",
        "Kinetic Theory",
        "Oscillations",
        "Waves",
        "Electric Charges and Fields",
        "Electrostatic Potential and Capacitance",
        "Current Electricity",
        "Moving Charges and Magnetism",
        "Magnetism and Matter",
        "Electromagnetic Induction",
        "Alternating Current",
        "Electromagnetic Waves",
        "Ray Optics and Optical Instruments",
        "Wave Optics",
        "Dual Nature of Radiation and Matter",
        "Atoms",
        "Nuclei",
        "Semiconductor Electronics",
    ],
    "Physical Chemistry": [
        "Some Basic Concepts of Chemistry",
        "Structure of Atom",
        "States of Matter",
        "Thermodynamics",
        "Equilibrium",
        "Redox Reactions",
        "Solutions",
        "Electrochemistry",
        "Chemical Kinetics",
        "Surface Chemistry",
    ],
    "Inorganic Chemistry": [
        "Periodic Classification of Elements",
        "Chemical Bonding and Molecular Structure",
        "Hydrogen",
        "s-Block Elements",
        "p-Block Elements",
        "d- and f-Block Elements",
        "Coordination Compounds",
        "Environmental Chemistry",
    ],
    "Organic Chemistry": [
        "Purification and Characterisation of Organic Compounds",
        "Some Basic Principles of Organic Chemistry",
        "Hydrocarbons",
        "Haloalkanes and Haloarenes",
        "Alcohols, Phenols and Ethers",
        "Aldehydes, Ketones and Carboxylic Acids",
        "Amines",
        "Biomolecules",
        "Polymers",
        "Chemistry in Everyday Life",
    ],
    "Botany": [
        "The Living World",
        "Biological Classification",
        "Plant Kingdom",
        "Morphology of Flowering Plants",
        "Anatomy of Flowering Plants",
        "Cell: The Unit of Life",
        "Biomolecules",
        "Cell Cycle and Cell Division",
        "Transport in Plants",
        "Mineral Nutrition",
        "Photosynthesis in Higher Plants",
        "Respiration in Plants",
        "Plant Growth and Development",
        "Sexual Reproduction in Flowering Plants",
        "Principles of Inheritance and Variation",
        "Molecular Basis of Inheritance",
        "Strategies for Enhancement in Food Production",
        "Organisms and Populations",
        "Ecosystem",
        "Biodiversity and Conservation",
        "Environmental Issues",
        "Microbes in Human Welfare",
    ],
    "Zoology": [
        "Animal Kingdom",
        "Structural Organisation in Animals",
        "Digestion and Absorption",
        "Breathing and Exchange of Gases",
        "Body Fluids and Circulation",
        "Excretory Products and their Elimination",
        "Locomotion and Movement",
        "Neural Control and Coordination",
        "Chemical Coordination and Integration",
        "Human Reproduction",
        "Reproductive Health",
        "Human Health and Disease",
        "Evolution",
        "Animal Husbandry",
        "Biotechnology: Principles and Processes",
        "Biotechnology and its Applications",
    ],
    "Mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    "Mixed": [
        "Mixed / Multiple Chapters",
    ],
}







def build_queue_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [
            InlineKeyboardButton(
                "▶️ Continue to Start Quiz",
                callback_data="quiz_queue_start",
            )
        ],
        [
            InlineKeyboardButton(
                "💾 Save Quiz",
                callback_data="quiz_queue_save",
            )
        ],
        [
            InlineKeyboardButton(
                "📋 View Queue",
                callback_data="quiz_queue_view",
            )
        ],
        [
            InlineKeyboardButton(
                "🗑️ Cancel & Clear Queue",
                callback_data="quiz_queue_clear",
            )
        ],
        [
            InlineKeyboardButton("⬅️ Back", callback_data="quiz_nav_back_subject"),
            InlineKeyboardButton("🙂‍↔️ Cancel", callback_data="quiz_nav_cancel"),
            InlineKeyboardButton("🔄 Reset Operation", callback_data="quiz_nav_reset"),
        ],
    ]

    return InlineKeyboardMarkup(keyboard)



async def queue_save_quiz(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """Save the current question queue without starting the quiz."""
    query = update.callback_query

    if query is None:
        return QUIZ_QUESTIONS

    await query.answer()

    queue = context.user_data.get("quiz_queue", [])
    subject = (context.user_data.get("quiz_subject") or "").strip()
    chapter_details = context.user_data.get("quiz_chapter_details") or []
    selected_chapters = [
        str(item.get("chapter") or "").strip()
        for item in chapter_details
        if isinstance(item, dict) and str(item.get("chapter") or "").strip()
    ]
    selected_chapter = " • ".join(dict.fromkeys(selected_chapters))

    if not selected_chapter:
        selected_chapter = (
            context.user_data.get("quiz_chapter") or ""
        ).strip()

    # Automatically generate the quiz title from subject and chapter.
    old_title = (context.user_data.get("quiz_title") or "").strip()

    if old_title:
        title = old_title
    elif subject and selected_chapter:
        title = f"{subject} — {selected_chapter}"
    elif subject:
        title = f"{subject} — Saved Quiz"
    elif selected_chapter:
        title = f"{selected_chapter} — Saved Quiz"
    else:
        title = "Saved Quiz"

    if not queue:
        await query.edit_message_text(
            "🙂‍↔️ Question queue is empty. Add questions first."
        )
        return QUIZ_QUESTIONS

    # Attach selected chapter to every question.
    if selected_chapter:
        for item in queue:
            try:
                item.chapter = selected_chapter
            except AttributeError:
                pass

    try:
        async with SessionLocal() as session:
            service = QuizService(session)

            quiz = await service.create_quiz_with_questions(
                title=title,
                description=None,
                questions=queue,
                subject=subject,
                target_chat_id=None,
                target_thread_id=None,
            )

            await session.commit()

        context.user_data["quiz_id"] = quiz.id

        await query.edit_message_text(
            "✅ <b>Quiz saved successfully!</b>\n\n"
            f"📝 <b>Title:</b> {escape(title)}\n"
            f"📚 <b>Subject:</b> {escape(str(subject or 'Not set'))}\n"
            f"❓ <b>Questions:</b> {len(queue)}\n"
            f"🆔 <b>Quiz ID:</b> {quiz.id}\n\n"
            "💾 Quiz saved to the database.\n"
            "🚫 The quiz was not started.",
            parse_mode="HTML",
        )

        return ConversationHandler.END

    except Exception as exc:
        print(f"🙂‍↔️ Save quiz failed: {exc}")

        await query.edit_message_text(
            '⚠️ <b>Failed to save quiz.</b>\n\n'
            "Please check bot.log for the exact error.",
            parse_mode="HTML",
        )

        return QUIZ_QUESTIONS


async def queue_start_quiz(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return QUIZ_QUESTIONS

    await query.answer()

    queue = context.user_data.get("quiz_queue", [])

    if not queue:
        await query.edit_message_text(
            "⚠️ Your queue is empty.\n\n"
            "Please add questions first."
        )
        return QUIZ_QUESTIONS

    await query.edit_message_text(
        "⏱️ How many seconds per question?\n"
        "Reply with a number (e.g. 45), or send "
        "/skip for the default (60s).",
        reply_markup=build_quiz_nav("quiz_nav_back_questions"),
    )

    return QUIZ_TIME


async def queue_view(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return QUIZ_QUESTIONS

    await query.answer()

    queue = context.user_data.get("quiz_queue", [])

    if not queue:
        await query.edit_message_text(
            "📋 Queue is empty."
        )
        return QUIZ_QUESTIONS

    lines = [
        "📋 Quiz Queue",
        "",
        f"Total questions: {len(queue)}",
        "",
    ]

    for index, question in enumerate(queue, start=1):
        question_text = question.question_text.strip()

        if len(question_text) > 100:
            question_text = question_text[:97] + "..."

        lines.append(
            f"{index}. {question_text}"
        )

    await query.edit_message_text(
        "\n".join(lines),
        reply_markup=build_queue_keyboard(),
    )

    return QUIZ_QUESTIONS


async def queue_clear(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return QUIZ_QUESTIONS

    await query.answer()

    context.user_data.pop("quiz_queue", None)
    context.user_data.pop("parsed_questions", None)

    await query.edit_message_text(
        "🗑️ Queue cleared successfully.\n\n"
        "📋 0 question(s) now in your queue.",
        reply_markup=build_quiz_nav("quiz_nav_back_subject"),
    )

    return QUIZ_QUESTIONS


def build_schedule_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [
            InlineKeyboardButton(
                "▶️ Start now",
                callback_data="quiz_schedule_now",
            )
        ],
        [
            InlineKeyboardButton(
                "⏰ Pick a time",
                callback_data="quiz_schedule_pick",
            )
        ],
        [
            InlineKeyboardButton(
                "⬅️ Back",
                callback_data="quiz_nav_back_time",
            ),
            InlineKeyboardButton(
                "🙂‍↔️ Cancel",
                callback_data="quiz_nav_cancel",
            ),
            InlineKeyboardButton(
                "🔄 Reset Operation",
                callback_data="quiz_nav_reset",
            ),
        ],
    ]

    return InlineKeyboardMarkup(keyboard)


async def receive_quiz_time(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    if update.effective_message is None:
        return QUIZ_TIME

    message = update.effective_message
    value = (message.text or "").strip()

    if value.lower() == "/skip":
        seconds = 60
    else:
        try:
            seconds = int(value)
        except ValueError:
            await message.reply_text(
                "⚠️ Please enter a valid number of seconds.\n\n"
                "Example: 45\n"
                "Or send /skip for the default (60s)."
            )
            return QUIZ_TIME

        if seconds < 5 or seconds > 600:
            await message.reply_text(
                "⚠️ Timer must be between 5 and 600 seconds.\n\n"
                "Example: 45"
            )
            return QUIZ_TIME

    queue = context.user_data.get("quiz_queue", [])

    autoquiz_status = context.user_data.get(
        "autoquiz_generation_status"
    )

    # During background AutoQuiz generation the queue is
    # intentionally empty until generation finishes.
    # Allow the creator to continue the normal setup flow.
    if not queue and not (
        context.user_data.get("quiz_input_mode") == "auto"
        and autoquiz_status in {
            "starting",
            "running",
        }
    ):
        await message.reply_text(
            "⚠️ Your question queue is empty.\n\n"
            "Please add questions first."
        )
        return QUIZ_QUESTIONS

    context.user_data["seconds_per_question"] = seconds

    await message.reply_text(
        f"⏱️ Timer set to {seconds}s per question.\n\n"
        "When should this quiz run?",
        reply_markup=build_schedule_keyboard(),
    )

    return QUIZ_SCHEDULE


async def schedule_start_now(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return QUIZ_SCHEDULE

    await query.answer()

    context.user_data["quiz_schedule"] = "now"

    await query.edit_message_text(
        "▶️ Quiz will start now.\n\n"
        "📝 What's this quiz called? (e.g. \"Animal Kingdom\") — reply here with the name.",
        reply_markup=build_quiz_nav("quiz_nav_back_schedule"),
    )

    return QUIZ_TITLE


async def schedule_pick_time(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return QUIZ_PICK_TIME

    await query.answer()

    await query.edit_message_text(
        "⏰ What time? Reply with something like\n"
        "6:30PM.",
        reply_markup=build_quiz_nav("quiz_nav_back_schedule"),
    )

    return QUIZ_PICK_TIME


async def receive_quiz_pick_time(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    if update.effective_message is None:
        return QUIZ_PICK_TIME

    message = update.effective_message
    value = (message.text or "").strip()

    if not value:
        await message.reply_text(
            "⚠️ Please enter a valid time.\n\n"
            "Example: 6:30PM"
        )
        return QUIZ_PICK_TIME

    parsed_time = parse_ist_time(value)

    if parsed_time is None:
        await message.reply_text(
            "⚠️ Invalid time format.\n\n"
            "Please use 12-hour format.\n"
            "Example: 6:30PM\n"
            "Example: 8:15 PM"
        )
        return QUIZ_PICK_TIME

    formatted_time = parsed_time.strftime("%I:%M %p").lstrip("0")

    context.user_data["quiz_time"] = formatted_time
    context.user_data["quiz_timezone"] = "Asia/Kolkata"

    keyboard = [
        [
            InlineKeyboardButton(
                "Today",
                callback_data="quiz_day_today",
            )
        ],
        [
            InlineKeyboardButton(
                "Tomorrow",
                callback_data="quiz_day_tomorrow",
            )
        ],
        [
            InlineKeyboardButton(
                "📅 Custom date",
                callback_data="quiz_day_custom",
            )
        ],
        [
            InlineKeyboardButton(
                "⬅️ Back",
                callback_data="quiz_nav_back_pick_time",
            ),
            InlineKeyboardButton(
                "🙂‍↔️ Cancel",
                callback_data="quiz_nav_cancel",
            ),
            InlineKeyboardButton(
                "🔄 Reset Operation",
                callback_data="quiz_nav_reset",
            ),
        ],
    ]

    await message.reply_text(
        f"⏰ Got it — {formatted_time}. Which day?",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

    return QUIZ_SCHEDULE



async def schedule_day_today(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return QUIZ_SCHEDULE

    await query.answer()

    today = datetime.now(IST).date()

    context.user_data["quiz_date"] = today
    context.user_data["quiz_schedule"] = "scheduled"

    await query.edit_message_text(
        '📝 What\'s this quiz called? (e.g. "Animal Kingdom") '
        "— reply here with the name.",
        reply_markup=build_quiz_nav("quiz_nav_back_schedule"),
    )

    return QUIZ_TITLE


async def schedule_day_tomorrow(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return QUIZ_SCHEDULE

    await query.answer()

    from datetime import timedelta

    tomorrow = datetime.now(IST).date() + timedelta(days=1)

    context.user_data["quiz_date"] = tomorrow
    context.user_data["quiz_schedule"] = "scheduled"

    await query.edit_message_text(
        f"📅 Date selected: Tomorrow ({tomorrow.strftime('%d %b %Y')})\n\n"
        f"⏰ Time: {context.user_data.get('quiz_time', 'Not set')}\n\n"
        "📝 Now enter the quiz title:",
        reply_markup=build_quiz_nav("quiz_nav_back_schedule"),
    )

    return QUIZ_TITLE


async def schedule_day_custom(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return QUIZ_SCHEDULE

    await query.answer()

    context.user_data["quiz_date_mode"] = "custom"

    await query.edit_message_text(
        "📅 Which date? Reply with something like\n"
        "15 Aug.",
        reply_markup=build_quiz_nav("quiz_nav_back_pick_time"),
    )

    return QUIZ_SCHEDULE


async def receive_custom_quiz_date(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    if update.effective_message is None:
        return QUIZ_SCHEDULE

    message = update.effective_message
    value = (message.text or "").strip()

    if not value:
        await message.reply_text(
            "⚠️ Please enter a valid date.\n\n"
            "Example: 15 Aug",
            reply_markup=build_quiz_nav("quiz_nav_back_pick_time"),
        )
        return QUIZ_SCHEDULE

    parsed_date = None

    formats = (
        "%d %b %Y",
        "%d %B %Y",
        "%d %b",
        "%d %B",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d/%m",
        "%d-%m",
    )

    for fmt in formats:
        try:
            parsed_date = datetime.strptime(value, fmt).date()

            # If year was not provided, use current IST year.
            if "%Y" not in fmt:
                today = datetime.now(IST).date()
                parsed_date = parsed_date.replace(year=today.year)
                # A month/day without a year such as "1 Jan" entered in
                # December should naturally mean the next calendar year.
                if parsed_date < today and parsed_date.month <= 2:
                    parsed_date = parsed_date.replace(year=today.year + 1)

            break
        except ValueError:
            continue

    if parsed_date is None:
        await message.reply_text(
            "⚠️ Invalid date format.\n\n"
            "Please use something like:\n"
            "15 Aug\n"
            "15 August\n"
            "15/08",
            reply_markup=build_quiz_nav("quiz_nav_back_pick_time"),
        )
        return QUIZ_SCHEDULE

    today = datetime.now(IST).date()

    if parsed_date < today:
        await message.reply_text(
            "⚠️ That date has already passed.\n\n"
            "Please enter today or a future date.\n"
            "Example: 15 Sep",
            reply_markup=build_quiz_nav("quiz_nav_back_pick_time"),
        )
        return QUIZ_SCHEDULE

    context.user_data["quiz_date"] = parsed_date
    context.user_data["quiz_schedule"] = "scheduled"

    formatted_date = parsed_date.strftime("%d %b %Y")
    formatted_time = context.user_data.get(
        "quiz_time",
        "Not set",
    )

    await message.reply_text(
        '📝 What\'s this quiz called? (e.g. "Animal Kingdom") '
        "— reply here with the name.",
        reply_markup=build_quiz_nav("quiz_nav_back_schedule"),
    )

    return QUIZ_TITLE


async def show_quiz_group_selection(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    message = update.effective_message

    if message is None:
        return ConversationHandler.END

    try:
        async with SessionLocal() as session:
            group_service = GroupService(session)

            groups = await group_service.group_repo.list_approved()

            groups = [
                group
                for group in groups
                if group.is_approved and group.is_bot_admin
            ]

    except Exception as exc:
        await message.reply_text(
            "🙂‍↔️ Could not load approved groups.\n\n"
            f"Error: {exc}"
        )
        return ConversationHandler.END

    keyboard = []

    # 8426068937 is allowed to create quizzes only in the designated group.
    restricted_quiz_user = (
        update.effective_user is not None
        and update.effective_user.id == 8426068937
    )
    restricted_group_id = -1003960855529

    if restricted_quiz_user:
        groups = [
            group
            for group in groups
            if group.id == restricted_group_id
        ]

    # Private DM fallback keeps quiz creation usable when no eligible
    # group is available.
    if not groups:
        keyboard.append([
            InlineKeyboardButton(
                "📩 My Private Chat",
                callback_data="quiz_target_dm",
            )
        ])
        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Back",
                callback_data="quiz_nav_back_title",
            ),
            InlineKeyboardButton(
                "🙂‍↔️ Cancel",
                callback_data="quiz_nav_cancel",
            ),
            InlineKeyboardButton(
                "🔄 Reset Operation",
                callback_data="quiz_nav_reset",
            ),
        ])

        await message.reply_text(
            "🎯 Where should this quiz run?\n\n"
            "No approved group is currently available, "
            "so you can run it in your private chat.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return QUIZ_TARGET_GROUP

    for group in groups:
        keyboard.append(
            [
                InlineKeyboardButton(
                    group.title,
                    callback_data=f"quiz_target_group:{group.id}",
                )
            ]
        )

    keyboard.append([
        InlineKeyboardButton("⬅️ Back", callback_data="quiz_nav_back_title"),
        InlineKeyboardButton("🙂‍↔️ Cancel", callback_data="quiz_nav_cancel"),
        InlineKeyboardButton("🔄 Reset Operation", callback_data="quiz_nav_reset"),
    ])

    await message.reply_text(
        "🎯 Where should this quiz run?\n\n"
        "Select an approved group:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

    return QUIZ_TARGET_GROUP


async def receive_quiz_title(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    if update.effective_message is None:
        return QUIZ_TITLE

    message = update.effective_message
    title = (message.text or "").strip()

    if not title:
        await message.reply_text(
            "⚠️ Quiz title cannot be empty.\n\n"
            "📝 Please enter the quiz title:"
        )
        return QUIZ_TITLE

    queue = context.user_data.get("quiz_queue", [])

    autoquiz_status = context.user_data.get(
        "autoquiz_generation_status"
    )

    # Background AutoQuiz may still be generating while the
    # creator completes the normal title/group setup.
    if not queue and not (
        context.user_data.get("quiz_input_mode") == "auto"
        and autoquiz_status in {
            "starting",
            "running",
        }
    ):
        await message.reply_text(
            "⚠️ Your question queue is empty.\n\n"
            "Please add questions first."
        )
        return QUIZ_QUESTIONS

    context.user_data["quiz_title"] = title

    await show_quiz_group_selection(
        update,
        context,
    )

    return QUIZ_TARGET_GROUP


async def select_quiz_target_group(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query
    if query is None:
        return QUIZ_TARGET_GROUP

    await query.answer()
    data = query.data or ""

    if data == "quiz_target_dm":
        if query.from_user.id == 8426068937:
            await query.answer(
                "⛔ You can only run quizzes in the authorized group.",
                show_alert=True,
            )
            return QUIZ_TARGET_GROUP
        user = query.from_user
        context.user_data["target_chat_id"] = user.id
        context.user_data["target_group_title"] = "Private Chat"
        context.user_data["target_thread_id"] = None
        return await show_quiz_preview(update, context)

    if not data.startswith("quiz_target_group:"):
        return QUIZ_TARGET_GROUP

    try:
        group_id = int(data.split(":", 1)[1])
    except ValueError:
        await query.answer("🙂‍↔️ Invalid group.", show_alert=True)
        return QUIZ_TARGET_GROUP

    try:
        async with SessionLocal() as session:
            group_service = GroupService(session)
            group = await group_service.get_group(group_id)

            if group is None:
                await query.answer("🙂‍↔️ Group not found.", show_alert=True)
                return QUIZ_TARGET_GROUP

            if (
                query.from_user.id == 8426068937
                and group.id != -1003960855529
            ):
                await query.answer(
                    "⛔ You can only run quizzes in the authorized group.",
                    show_alert=True,
                )
                return QUIZ_TARGET_GROUP

            if not group.is_approved or not group.is_bot_admin:
                await query.answer(
                    "⛔ This group is not eligible.",
                    show_alert=True,
                )
                return QUIZ_TARGET_GROUP

    except Exception as exc:
        print(f"⚠️ Quiz target verification failed: {exc}")
        await query.answer(
            "🙂‍↔️ Could not verify group.",
            show_alert=True,
        )
        return QUIZ_TARGET_GROUP

    context.user_data["target_chat_id"] = group.id
    context.user_data["target_group_title"] = group.title
    context.user_data["target_thread_id"] = group.quiz_thread_id

    return await show_quiz_preview(update, context)


async def show_quiz_preview(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """Show a final read-only preview before anything is written to the DB."""
    title = (context.user_data.get("quiz_title") or "").strip()
    subject = context.user_data.get("quiz_subject") or "Not set"
    queue = context.user_data.get("quiz_queue") or []
    seconds = int(context.user_data.get("seconds_per_question") or 60)
    schedule = context.user_data.get("quiz_schedule", "now")
    target = context.user_data.get("target_group_title") or "Private Chat"

    if (
        context.user_data.get("quiz_input_mode") == "auto"
        and context.user_data.get("autoquiz_generation_status") in {
            "starting",
            "running",
        }
        and title
        and context.user_data.get("target_chat_id")
    ):
        waiting_text = (
            "⏳ <b>AutoQuiz is still generating...</b>\n\n"
            f"📚 <b>{escape(str(subject))}</b>\n"
            f"📝 Requested: <b>{context.user_data.get('autoquiz_requested_count', '?')}</b> questions\n"
            f"✅ Generated: <b>{len(queue)}</b>\n\n"
            "Your timer, schedule, title and destination are saved.\n"
            "Wait for generation to finish, then refresh the preview."
        )

        waiting_markup = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🔄 Refresh Preview",
                    callback_data="quiz_preview_refresh",
                )
            ],
            [
                InlineKeyboardButton(
                    "🙂‍↔️ Cancel",
                    callback_data="quiz_nav_cancel",
                )
            ],
        ])

        if update.callback_query:
            await update.callback_query.edit_message_text(
                waiting_text,
                parse_mode="HTML",
                reply_markup=waiting_markup,
            )
        else:
            await update.effective_message.reply_text(
                waiting_text,
                parse_mode="HTML",
                reply_markup=waiting_markup,
            )

        return QUIZ_TARGET_GROUP

    if not title or not queue or not context.user_data.get("target_chat_id"):
        if update.callback_query:
            await update.callback_query.answer(
                "🙂‍↔️ Quiz preview is incomplete.",
                show_alert=True,
            )
        return QUIZ_TARGET_GROUP

    if schedule == "now":
        when = "Start immediately"
    else:
        quiz_date = context.user_data.get("quiz_date")
        quiz_time = context.user_data.get("quiz_time")
        when = (
            f"{quiz_date.strftime('%d %b %Y') if hasattr(quiz_date, 'strftime') else quiz_date}"
            f" • {quiz_time}"
        )

    text = (
        "👀 <b>𝗤𝗨𝗜𝗭 𝗣𝗥𝗘𝗩𝗜𝗘𝗪</b>\n\n"
        f"📝 <b>Title:</b> {escape(title)}\n"
        f"📚 <b>Subject:</b> {escape(str(subject))}\n"
        f"❓ <b>Questions:</b> {len(queue)}\n"
        f"⏱️ <b>Timer:</b> {seconds}s/question\n"
        f"📍 <b>Destination:</b> {escape(str(target))}\n"
        f"🕐 <b>When:</b> {escape(str(when))}\n\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Everything looks ready.\n"
        "Create the quiz now?"
    )

    markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🚀 Confirm & Create",
                callback_data="quiz_preview_confirm",
            )
        ],
        [
            InlineKeyboardButton(
                "✏️ Edit Questions",
                callback_data="quiz_preview_edit_questions",
            ),
            InlineKeyboardButton(
                "⏱️ Edit Timer",
                callback_data="quiz_preview_edit_timer",
            ),
        ],
        [
            InlineKeyboardButton(
                "🕐 Edit Schedule",
                callback_data="quiz_preview_edit_schedule",
            ),
            InlineKeyboardButton(
                "📍 Edit Destination",
                callback_data="quiz_preview_edit_destination",
            ),
        ],
        [
            InlineKeyboardButton(
                "🙂‍↔️ Cancel",
                callback_data="quiz_nav_cancel",
            ),
        ],
    ])

    if update.callback_query:
        await update.callback_query.edit_message_text(
            text,
            parse_mode="HTML",
            reply_markup=markup,
        )
    else:
        await update.effective_message.reply_text(
            text,
            parse_mode="HTML",
            reply_markup=markup,
        )

    return QUIZ_TARGET_GROUP


async def handle_quiz_preview_action(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query
    if query is None:
        return QUIZ_TARGET_GROUP

    await query.answer()
    data = query.data or ""

    if data == "quiz_preview_refresh":
        status = context.user_data.get(
            "autoquiz_generation_status"
        )

        if (
            context.user_data.get("quiz_input_mode") != "auto"
            or status not in {"starting", "running", "ready"}
        ):
            await query.answer(
                "🙂‍↔️ AutoQuiz preview is not available.",
                show_alert=True,
            )
            return QUIZ_TARGET_GROUP

        if status in {"starting", "running"}:
            await query.answer(
                "⏳ AutoQuiz is still generating...",
                show_alert=True,
            )
            return await show_quiz_preview(update, context)

        await query.answer("✅ AutoQuiz is ready!")
        return await show_quiz_preview(update, context)

    if data == "quiz_preview_confirm":
        await query.edit_message_text(
            "🚀 <b>Creating quiz...</b>\n\n"
            "Please wait while Elisha prepares everything.",
            parse_mode="HTML",
        )
        try:
            await create_quiz_after_group_selection(update, context)
        except Exception as exc:
            print(f"🙂‍↔️ Quiz creation failed: {exc}")
            await query.message.reply_text(
                "🙂‍↔️ <b>Quiz could not be created.</b>\n\n"
                "No silent retry was performed, so a duplicate quiz "
                "will not be created accidentally.",
                parse_mode="HTML",
            )
        return ConversationHandler.END

    if data == "quiz_preview_edit_questions":
        await query.edit_message_text(
            "❓ <b>Edit Questions</b>\n\n"
            "Send the corrected question set. "
            "Your current queue will be replaced after parsing.",
            parse_mode="HTML",
            reply_markup=build_quiz_nav("quiz_nav_back_target"),
        )
        return QUIZ_QUESTIONS

    if data == "quiz_preview_edit_timer":
        await query.edit_message_text(
            "⏱️ <b>Edit Timer</b>\n\n"
            "Reply with seconds per question (e.g. 55).",
            parse_mode="HTML",
            reply_markup=build_quiz_nav("quiz_nav_back_target"),
        )
        return QUIZ_TIME

    if data == "quiz_preview_edit_schedule":
        await query.edit_message_text(
            "🕐 <b>Edit Schedule</b>\n\n"
            "Choose when this quiz should run.",
            parse_mode="HTML",
            reply_markup=build_schedule_keyboard(),
        )
        return QUIZ_SCHEDULE

    if data == "quiz_preview_edit_destination":
        await query.edit_message_text(
            "📍 <b>Edit Destination</b>\n\n"
            "Choose the quiz destination again.",
            parse_mode="HTML",
        )
        await show_quiz_group_selection(update, context)
        return QUIZ_TARGET_GROUP

    return QUIZ_TARGET_GROUP


async def create_quiz_after_group_selection(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    if message is None:
        return

    title = context.user_data.get("quiz_title")
    queue = context.user_data.get("quiz_queue", [])
    subject = context.user_data.get("quiz_subject")
    target_chat_id = context.user_data.get("target_chat_id")
    target_thread_id = context.user_data.get("target_thread_id")
    chapter_details = context.user_data.get("quiz_chapter_details") or []
    selected_chapters = [
        str(item.get("chapter") or "").strip()
        for item in chapter_details
        if isinstance(item, dict) and str(item.get("chapter") or "").strip()
    ]
    selected_chapter = " • ".join(dict.fromkeys(selected_chapters))

    if not selected_chapter:
        selected_chapter = (
            context.user_data.get("quiz_chapter") or ""
        ).strip()

    # Attach selected chapter to every parsed question.
    if selected_chapter:
        for item in queue:
            try:
                item.chapter = selected_chapter
            except AttributeError:
                pass


    if not title:
        raise ValueError("Quiz title is missing.")

    if not queue:
        raise ValueError("Question queue is empty.")

    if not target_chat_id:
        raise ValueError("Quiz destination group is missing.")

    try:
        async with SessionLocal() as session:
            service = QuizService(session)

            quiz = await service.create_quiz_with_questions(
                title=title,
                description=None,
                questions=queue,
                subject=subject,
                target_chat_id=target_chat_id,
                target_thread_id=target_thread_id,
            )

    except ValueError as exc:
        raise ValueError(f"Could not create quiz: {exc}") from exc

    context.user_data["quiz_id"] = quiz.id

    seconds_per_question = context.user_data.get(
        "seconds_per_question",
        60,
    )

    schedule = context.user_data.get(
        "quiz_schedule",
        "now",
    )

    try:
        async with SessionLocal() as session:
            run_repository = QuizRunRepository(session)
            run_service = QuizRunService(run_repository)

            if schedule == "now":
                quiz_run = await run_service.create_run(
                    quiz_id=quiz.id,
                    scheduled_at=None,
                    seconds_per_question=seconds_per_question,
                    status="scheduled",
                    subject=subject,
                )
            else:
                quiz_date = context.user_data.get("quiz_date")
                quiz_time = context.user_data.get("quiz_time")

                scheduled_at = None

                if not quiz_date or not quiz_time:
                    raise ValueError(
                        "Scheduled quiz is missing its date or time."
                    )

                parsed_time = parse_ist_time(str(quiz_time))
                if parsed_time is None:
                    raise ValueError(
                        "Scheduled quiz has an invalid time."
                    )

                scheduled_at = datetime.combine(
                    quiz_date,
                    parsed_time,
                ).replace(tzinfo=None)

                # Do not allow a scheduled run in the past.
                now_ist = datetime.now(IST).replace(tzinfo=None)
                if scheduled_at <= now_ist:
                    raise ValueError(
                        "The selected date/time has already passed."
                    )

                quiz_run = await run_service.create_run(
                    quiz_id=quiz.id,
                    scheduled_at=scheduled_at,
                    seconds_per_question=seconds_per_question,
                    status="scheduled",
                    subject=subject,
                )

            await session.commit()

    except ValueError as exc:
        raise ValueError(f"Could not create quiz run: {exc}") from exc

    context.user_data["quiz_run_id"] = quiz_run.id

    group_title = context.user_data.get(
        "target_group_title",
        "Selected group",
    )

    if schedule == "now":
        try:
            async with SessionLocal() as session:
                run_repository = QuizRunRepository(session)
                run_service = QuizRunService(run_repository)

                started_run = await run_service.start_run(
                    quiz_run.id,
                )

                if started_run is None:
                    raise ValueError(
                        "Quiz run could not be started."
                    )

                launcher = QuizRunPollLauncher(
                    session=session,
                    bot=context.bot,
                )

                await launcher.launch(
                    quiz_run_id=quiz_run.id,
                    chat_id=target_chat_id,
                    message_thread_id=target_thread_id,
                )

        except Exception as exc:
            raise ValueError(
                f"Quiz was created, but could not be started: {exc}"
            ) from exc

        await message.reply_text(
            f"🚀 Quiz started successfully!\n\n"
            f"📝 Title: {title}\n"
            f"📚 Subject: {subject or 'Not set'}\n"
            f"📊 Questions: {len(queue)}\n"
            f"👥 Group: {group_title}\n"
            f"🆔 Quiz ID: {quiz.id}\n"
            f"🆔 Quiz Run ID: {quiz_run.id}\n"
            f"⏱️ {seconds_per_question}s per question\n\n"
            "📩 Telegram quiz polls have been sent."
        )

        try:
            await send_quiz_creation_report(
                bot=context.bot,
                creator=update.effective_user,
                title=title,
                subject=subject,
                group_title=group_title,
                target_chat_id=target_chat_id,
                target_thread_id=target_thread_id,
                quiz_id=quiz.id,
                quiz_run_id=quiz_run.id,
                questions=queue,
                seconds_per_question=seconds_per_question,
                schedule=schedule,
                status="started",
            )
        except Exception:
            # Reporting must never break quiz creation.
            pass

    else:
        quiz_date = context.user_data.get(
            "quiz_date",
            "Not set",
        )

        quiz_time = context.user_data.get(
            "quiz_time",
            "Not set",
        )

        await message.reply_text(
            f"⏰ {title} is scheduled for "
            f"{quiz_date.strftime('%-d %b') if hasattr(quiz_date, 'strftime') else quiz_date}, "
            f"{quiz_time} IST, {seconds_per_question}s per question.\n\n"
            "It'll launch automatically, even if the bot restarts in between — "
            "see /scheduledquizzes to review or cancel it.\n\n"
            "Countdown reminders will start posting in the group on the day of the quiz."
        )

        try:
            await send_quiz_creation_report(
                bot=context.bot,
                creator=update.effective_user,
                title=title,
                subject=subject,
                group_title=group_title,
                target_chat_id=target_chat_id,
                target_thread_id=target_thread_id,
                quiz_id=quiz.id,
                quiz_run_id=quiz_run.id,
                questions=queue,
                seconds_per_question=seconds_per_question,
                schedule=schedule,
                quiz_date=quiz_date,
                quiz_time=quiz_time,
                status="scheduled",
            )
        except Exception:
            # Reporting must never break quiz creation.
            pass

        # Send the creator's exact original question message.
        # Do not reconstruct questions from parsed objects.
        original_quiz_text = context.user_data.get("original_quiz_text")

        if original_quiz_text:
            try:
                await message.reply_text(original_quiz_text)
            except Exception as exc:
                print(
                    f"⚠️ Could not resend original quiz text: {exc}"
                )


async def quiz_navigation(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return ConversationHandler.END

    try:
        await query.answer()
    except Exception as exc:
        error_text = str(exc).lower()
        if (
            "query is too old" not in error_text
            and "query id is invalid" not in error_text
            and "response timeout expired" not in error_text
        ):
            raise

    data = query.data or ""

    # -----------------------------------------------------
    # CANCEL
    # Ends only the current conversation.
    # Does NOT touch already scheduled quizzes.
    # -----------------------------------------------------
    if data == "quiz_nav_cancel":
        task = context.user_data.pop("question_batch_task", None)
        if task is not None and not task.done():
            task.cancel()

        autoquiz_job_id = context.user_data.pop(
            "autoquiz_job_id",
            None,
        )

        if autoquiz_job_id is not None:
            await AutoQuizJobService.update_status(
                int(autoquiz_job_id),
                status="cancelled",
                last_error="Cancelled by owner.",
            )

        await query.edit_message_text(
            "🙂‍↔️ Quiz operation cancelled.\n\n"
            "Any quiz that was already scheduled remains unchanged."
        )

        return ConversationHandler.END

    # -----------------------------------------------------
    # RESET
    # Clears only temporary quiz-generation data.
    # Does NOT delete/cancel DB quiz runs.
    # -----------------------------------------------------
    if data == "quiz_nav_reset":
        autoquiz_job_id = context.user_data.pop(
            "autoquiz_job_id",
            None,
        )

        if autoquiz_job_id is not None:
            await AutoQuizJobService.update_status(
                int(autoquiz_job_id),
                status="cancelled",
                last_error="Reset by owner.",
            )

        for key in (
            "quiz_subject",
            "question_parts",
            "parsed_questions",
            "quiz_queue",
            "seconds_per_question",
            "quiz_schedule",
            "quiz_time",
            "quiz_timezone",
            "quiz_date",
            "quiz_date_mode",
            "quiz_title",
            "target_chat_id",
            "target_group_title",
            "target_thread_id",
            "quiz_id",
            "quiz_run_id",
            "question_batch_generation",
        ):
            context.user_data.pop(key, None)

        task = context.user_data.pop("question_batch_task", None)
        if task is not None and not task.done():
            task.cancel()

        await query.edit_message_text(
            "🔄 Operation Reset\n\n"
            "Current quiz-generation data has been cleared.\n\n"
            "📚 Which subject is this quiz for?",
            reply_markup=build_subject_keyboard(),
        )

        return QUIZ_SUBJECT

    # -----------------------------------------------------
    # BACK → SUBJECT
    # -----------------------------------------------------
    if data == "quiz_nav_back_subject":
        autoquiz_job_id = context.user_data.pop(
            "autoquiz_job_id",
            None,
        )

        if autoquiz_job_id is not None:
            await AutoQuizJobService.update_status(
                int(autoquiz_job_id),
                status="cancelled",
                last_error="Returned to subject selection.",
            )

        task = context.user_data.pop("question_batch_task", None)
        if task is not None and not task.done():
            task.cancel()
        context.user_data["question_batch_generation"] = (
            context.user_data.get("question_batch_generation", 0) + 1
        )
        for key in (
    "question_parts",
    "question_raw_parts",
    "original_quiz_text",
    "parsed_questions",
    "quiz_queue",
):
            context.user_data.pop(key, None)

        await query.edit_message_text(
            "📚 Which subject is this quiz for? "
            "(Pasted questions can already freely mix topics "
            "— pick Mixed below if this isn't all one "
            "subject/chapter.)",
            reply_markup=build_subject_keyboard(),
        )

        return QUIZ_SUBJECT

    # -----------------------------------------------------
    # BACK → QUESTIONS
    # -----------------------------------------------------
    if data == "quiz_nav_back_questions":
        await query.edit_message_text(
            "✏️ Paste your questions now "
            "(as one message, or split across several — "
            "I'll wait a few seconds after the last one "
            "before parsing).\n\n"
            "📄 You can also upload a .txt file "
            "using the same format.",
            reply_markup=build_quiz_nav(
                "quiz_nav_back_subject"
            ),
        )

        return QUIZ_QUESTIONS

    # -----------------------------------------------------
    # BACK → TIMER
    # -----------------------------------------------------
    if data == "quiz_nav_back_time":
        await query.edit_message_text(
            "⏱️ How many seconds per question?\n"
            "Reply with a number (e.g. 45), or send "
            "/skip for the default (60s).",
            reply_markup=build_quiz_nav(
                "quiz_nav_back_questions"
            ),
        )

        return QUIZ_TIME

    # -----------------------------------------------------
    # BACK → SCHEDULE
    # -----------------------------------------------------
    if data == "quiz_nav_back_schedule":
        await query.edit_message_text(
            "When should this quiz run?",
            reply_markup=build_schedule_keyboard(),
        )

        return QUIZ_SCHEDULE

    # -----------------------------------------------------
    # BACK → TARGET / PREVIEW
    # -----------------------------------------------------
    if data == "quiz_nav_back_target":
        return await show_quiz_preview(update, context)

    # -----------------------------------------------------
    # BACK → TITLE
    # -----------------------------------------------------
    if data == "quiz_nav_back_title":
        await query.edit_message_text(
            '📝 What\'s this quiz called? (e.g. "Animal Kingdom") — reply here with the name.',
            reply_markup=build_quiz_nav("quiz_nav_back_schedule"),
        )
        return QUIZ_TITLE

    # -----------------------------------------------------
    # BACK → PICK TIME
    # -----------------------------------------------------
    if data == "quiz_nav_back_pick_time":
        await query.edit_message_text(
            "⏰ What time? Reply with something like\n"
            "6:30PM.",
            reply_markup=build_quiz_nav(
                "quiz_nav_back_schedule"
            ),
        )

        return QUIZ_PICK_TIME

    return QUIZ_SUBJECT



async def library_schedule_handoff(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """
    Library → existing /newquiz flow.

    First asks for the requested number of questions.
    Actual question selection happens inside receive_quiz_questions()
    so the existing QUIZ_QUESTIONS → QUIZ_TIME → scheduler flow is reused.
    """
    query = update.callback_query

    if query is None:
        return ConversationHandler.END

    await query.answer()

    pairs = context.user_data.get("library_schedule_chapters") or []

    cleaned_pairs: list[tuple[str, str]] = []
    seen_pairs: set[tuple[str, str]] = set()

    for item in pairs:
        if not isinstance(item, str) or "|" not in item:
            continue

        subject, chapter = item.split("|", 1)
        subject = subject.strip()
        chapter = chapter.strip()

        if not subject or not chapter:
            continue

        pair = (subject, chapter)

        if pair in seen_pairs:
            continue

        seen_pairs.add(pair)
        cleaned_pairs.append(pair)

    if not cleaned_pairs:
        await query.edit_message_text(
            "⚠️ Selected chapters are missing.\n\n"
            "Please select the chapters again."
        )
        return ConversationHandler.END

    # Store the selected Library scope.
    context.user_data["library_count_pending"] = True
    context.user_data["library_schedule_cleaned_pairs"] = cleaned_pairs

    # Clear any old Library queue before asking for a fresh count.
    context.user_data.pop("quiz_queue", None)
    context.user_data.pop("parsed_questions", None)

    if len(cleaned_pairs) == 1:
        scope_text = (
            f"📚 {cleaned_pairs[0][0]}\n"
            f"📖 {cleaned_pairs[0][1]}"
        )
    else:
        lines = [
            f"• {subject} → {chapter}"
            for subject, chapter in cleaned_pairs
        ]
        scope_text = "\n".join(lines)

    await query.edit_message_text(
        "📚 <b>Library Quiz</b>\n\n"
        f"{scope_text}\n\n"
        "❓ <b>How many questions do you want?</b>\n\n"
        "For multiple chapters, questions will be distributed "
        "<b>as equally as possible</b>.\n"
        "Duplicate questions will not be included.",
        reply_markup=build_library_question_count_keyboard(),
        parse_mode="HTML",
    )

    return QUIZ_QUESTIONS


async def newquiz_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """Start (or restart) the quiz creation flow from /newquiz."""
    if not await request_menu_access(update, context):
        return ConversationHandler.END

    # Cancel any delayed question parser from a previous attempt.
    task = context.user_data.pop("question_batch_task", None)
    if task is not None and not task.done():
        task.cancel()

    # Clear only temporary quiz-creation state.
    for key in (
        "quiz_subject",
        "question_parts",
        "question_raw_parts",
        "original_quiz_text",
        "parsed_questions",
        "quiz_queue",
        "seconds_per_question",
        "quiz_schedule",
        "quiz_time",
        "quiz_timezone",
        "quiz_date",
        "quiz_date_mode",
        "quiz_title",
        "target_chat_id",
        "target_group_title",
        "target_thread_id",
        "quiz_id",
        "quiz_run_id",
        "question_batch_generation",
    ):
        context.user_data.pop(key, None)

    message = update.effective_message
    if message is None:
        return ConversationHandler.END

    # ELISHA_NEWQUIZ_PRO_V1: Advanced Quiz & Poll Studio header + Pro launchers above classic subjects
    try:
        from app.handlers.menu_pro_studio import build_newquiz_pro_header, enhance_newquiz_keyboard
        _pro_hdr = build_newquiz_pro_header()
        _pro_kb = enhance_newquiz_keyboard(build_subject_keyboard())
        await message.reply_text(_pro_hdr, reply_markup=_pro_kb, parse_mode="HTML")
    except Exception:
        await message.reply_text(
            "📚 Which subject is this quiz for? "
            "(Pasted questions can already freely mix topics "
            "— pick Mixed below if this isn't all one "
            "subject/chapter.)",
            reply_markup=build_subject_keyboard(),
        )
    return QUIZ_SUBJECT


async def create_quiz_start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return ConversationHandler.END

    await query.answer()

    # Starting from the menu always means a fresh quiz operation.
    task = context.user_data.pop("question_batch_task", None)
    if task is not None and not task.done():
        task.cancel()

    for key in (
        "quiz_subject",
        "question_parts",
        "parsed_questions",
        "quiz_queue",
        "seconds_per_question",
        "quiz_schedule",
        "quiz_time",
        "quiz_timezone",
        "quiz_date",
        "quiz_date_mode",
        "quiz_title",
        "target_chat_id",
        "target_group_title",
        "target_thread_id",
        "quiz_id",
        "quiz_run_id",
        "question_batch_generation",
    ):
        context.user_data.pop(key, None)

    try:
        from app.handlers.menu_pro_studio import build_newquiz_pro_header, enhance_newquiz_keyboard
        await query.edit_message_text(
            build_newquiz_pro_header(),
            reply_markup=enhance_newquiz_keyboard(build_subject_keyboard()),
            parse_mode="HTML",
        )
    except Exception:
        await query.edit_message_text(
            "📚 Which subject is this quiz for? "
            "(Pasted questions can already freely mix topics "
            "— pick Mixed below if this isn't all one "
            "subject/chapter.)",
            reply_markup=build_subject_keyboard(),
        )

    return QUIZ_SUBJECT




def build_autoquiz_style_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📝 Normal", callback_data="quiz_auto_style_normal")],
        [InlineKeyboardButton("📊 Statement-Based", callback_data="quiz_auto_style_statement")],
        [InlineKeyboardButton("⚖️ Assertion–Reason", callback_data="quiz_auto_style_assertion")],
        [InlineKeyboardButton("🔀 Mixed (All Types)", callback_data="quiz_auto_style_mixed")],
        [InlineKeyboardButton("⬅️ Back", callback_data="quiz_auto_style_back")],
        [InlineKeyboardButton("❌ Cancel", callback_data="quiz_nav_cancel")],
    ])


def build_autoquiz_count_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("10", callback_data="quiz_auto_count_10"),
            InlineKeyboardButton("20", callback_data="quiz_auto_count_20"),
            InlineKeyboardButton("30", callback_data="quiz_auto_count_30"),
        ],
        [
            InlineKeyboardButton("45", callback_data="quiz_auto_count_45"),
            InlineKeyboardButton("✏️ Custom", callback_data="quiz_auto_count_custom"),
        ],
        [
            InlineKeyboardButton("⬅️ Back", callback_data="quiz_auto_count_back"),
            InlineKeyboardButton("❌ Cancel", callback_data="quiz_nav_cancel"),
        ],
    ])


def build_quiz_mode_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🤖 AutoQuiz",
                callback_data="quiz_mode_auto",
            ),
            InlineKeyboardButton(
                "📝 Paste Your Own Questions",
                callback_data="quiz_mode_text",
            ),
        ],
        [
            InlineKeyboardButton(
                "⬅️ Back",
                callback_data="quiz_mode_back_chapter",
            ),
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="quiz_nav_cancel",
            ),
        ],
    ])



async def _validate_autoquiz_chapter_scope(
    questions,
    chapter_lines: str,
) -> None:
    """
    Independent second-pass relevance gate.

    Every generated question must belong to at least one explicitly
    selected Subject -> Chapter pair.
    """

    if not questions:
        raise ValueError("Chapter gate received no questions.")

    numbered_questions = []

    for index, question in enumerate(questions, start=1):
        text = str(getattr(question, "question_text", "")).strip()
        if not text:
            raise ValueError(
                f"Chapter gate found empty question Q{index}."
            )

        numbered_questions.append(
            f"Q{index}: {text}"
        )

    verification_prompt = f"""
You are a STRICT NEET syllabus relevance auditor.

SELECTED SUBJECT / CHAPTER SCOPE:
{chapter_lines}

Your ONLY job is to determine whether each question belongs
EXCLUSIVELY to at least one of the selected Subject -> Chapter
pairs above.

IMPORTANT:
- Do NOT judge difficulty.
- Do NOT judge quality.
- Do NOT judge whether the answer is correct.
- Do NOT use the reference examples.
- Do NOT expand the syllabus scope.
- Do NOT accept a question merely because it is generally related
  to the same subject.
- A prerequisite concept is acceptable ONLY when the question is
  directly testing the selected chapter.
- A question from another chapter is INVALID.
- A question from another subject is INVALID.

For MULTI-CHAPTER selection:
A question is valid if it clearly belongs to AT LEAST ONE
explicitly selected Subject -> Chapter pair.

Examples:
Target Botany -> Plant Kingdom
A question about plant-group classification = YES
A question about cell division = NO
A question about chemical kinetics = NO

Target Physical Chemistry -> Electrochemistry
A question about electrode potential = YES
A question about chemical kinetics = NO
A question about thermodynamics alone = NO

Return EXACTLY one line for every question, in order:

Q1: YES
Q2: NO
Q3: YES

Do not output explanations.
Do not omit any question.
Do not use markdown.
Do not add any other text.

QUESTIONS TO AUDIT:
{chr(10).join(numbered_questions)}
"""

    audit_raw = await asyncio.to_thread(
        ask_ai,
        verification_prompt,
        None,
        max_completion_tokens=max(
            500,
            len(questions) * 35,
        ),
    )

    if not audit_raw or not str(audit_raw).strip():
        raise ValueError(
            "Chapter gate returned an empty audit."
        )

    audit = str(audit_raw).strip()

    decisions = {}

    for line in audit.splitlines():
        line = line.strip()

        if not line:
            continue

        match = re.match(
            r"^Q(\d+)\s*:\s*(YES|NO)\s*$",
            line,
            flags=re.IGNORECASE,
        )

        if match:
            decisions[int(match.group(1))] = (
                match.group(2).upper()
            )

    missing = [
        index
        for index in range(1, len(questions) + 1)
        if index not in decisions
    ]

    if missing:
        raise ValueError(
            "Chapter gate produced incomplete audit. "
            f"Missing: {missing}"
        )

    invalid = [
        index
        for index in range(1, len(questions) + 1)
        if decisions[index] != "YES"
    ]

    if invalid:
        raise ValueError(
            "Chapter relevance check failed for question(s): "
            + ", ".join(f"Q{i}" for i in invalid)
        )

async def _generate_integrated_autoquiz(
    context: ContextTypes.DEFAULT_TYPE,
    question_count: int = 45,
    *,
    allow_partial: bool = False,
) -> tuple[str, object]:

    subject = context.user_data.get(
        "quiz_subject",
        "Mixed",
    )

    details = context.user_data.get(
        "quiz_chapter_details",
        [],
    )

    if details:
        chapter_lines = "\n".join(
            f"- {item.get('subject', subject)} → "
            f"{item.get('chapter', 'General')}"
            for item in details
        )
    else:
        chapter_lines = (
            f"- {subject} → "
            f"{context.user_data.get('quiz_chapter', 'General')}"
        )

    print(
        "🔎 AUTOQUIZ TARGET SCOPE:"
        f" subject={subject!r}"
        f" details={details!r}"
        f" chapter={context.user_data.get('quiz_chapter')!r}"
        f" chapter_lines={chapter_lines!r}"
    )

    question_style = str(context.user_data.get("autoquiz_question_style", "normal") or "normal")
    style_instructions = {
        "normal": "QUESTION FORMAT: Normal direct/conceptual MCQs. Do not force statement-based or assertion-reason format.",
        "statement": "QUESTION FORMAT: EVERY question must be statement-based. Include clearly numbered statements (I, II, III, etc.) and ask which statements are correct/incorrect. Options A-D must represent combinations or conclusions.",
        "assertion_reason": "QUESTION FORMAT: EVERY question must be Assertion–Reason format. Include explicit 'Assertion (A): ...' and 'Reason (R): ...' lines. Use standard four assertion-reason options and one scientifically correct answer.",
        "mixed": "QUESTION FORMAT: Create a balanced random mix of Normal MCQs, Statement-Based MCQs, and Assertion–Reason MCQs. Vary types across the batch; do not make every question the same type.",
    }.get(question_style, "QUESTION FORMAT: Normal MCQs.")

    prompt = f"""
You are an expert NEET UG question-paper setter.

SELECTED QUESTION STYLE: {question_style}
{style_instructions}

Generate exactly {question_count} ORIGINAL MCQs.

SELECTED SUBJECT / CHAPTER:
{chapter_lines}

The following reference set is provided ONLY as a
STYLE, DIFFICULTY and QUESTION-PATTERN BLUEPRINT.



============================================================
REFERENCE STYLE BLUEPRINT — STRUCTURE ONLY
============================================================

Use the following patterns ONLY as structural inspiration.

IMPORTANT:
There are NO reference questions or factual examples here.
Do not import facts from any external example.

STYLE PATTERNS TO MIX NATURALLY:

1. NCERT DIRECT CONCEPT
   Test one important concept directly from the selected chapter.

2. NCERT LINE-BASED
   Test a precise statement, definition, example, characteristic,
   classification, relation or data from the selected chapter.

3. CONCEPTUAL APPLICATION
   Apply a selected-chapter concept to a new situation.

4. STATEMENT-BASED
   Provide multiple statements and ask which are correct.

5. ELIMINATION/TRAP
   Use closely related concepts where careful understanding is
   required to eliminate distractors.

6. ASSERTION-REASON
   Use only when scientifically appropriate for the chapter.

7. NUMERICAL
   Use chapter-specific equations/data only when the selected
   chapter genuinely contains numerical applications.

8. MULTI-STEP NUMERICAL
   Combine two or more concepts ONLY from the selected chapter.

9. FORMULA APPLICATION
   Apply a formula belonging specifically to the selected chapter.

10. CONCEPTUAL TRAP
    Create plausible distractors based on common misconceptions
    within the selected chapter.

11. MATCHING
    Match terms, properties, examples, quantities or relationships
    belonging specifically to the selected chapter.

12. ORDERING/SEQUENCE
    Ask for a sequence only when the selected chapter contains
    a meaningful sequence.

13. NEGATIVE/INCORRECT
    Ask NOT/incorrect questions carefully and unambiguously.

14. DATA/APPLICATION
    Use a short dataset, observation or situation only when it is
    relevant to the selected chapter.

15. MULTI-CONCEPT
    Combine multiple concepts from the SAME selected chapter.

16. CHALLENGING/JEE-STYLE
    A difficult reasoning question is allowed, but its entire
    scientific content MUST remain inside the selected chapter.

DIFFICULTY STYLE:
- Easy: direct NCERT/concept recall
- Moderate: application and statement reasoning
- Hard: conceptual traps, multi-step reasoning and elimination
- Challenging: deeper reasoning/JEE-style application

CRITICAL:
The patterns above describe HOW to construct questions.
They do NOT provide WHAT content to use.

The selected Subject → Chapter is the ONLY source of content.
============================================================
END REFERENCE STYLE BLUEPRINT
============================================================


============================================================
ABSOLUTE TARGET CONTENT LOCK — HIGHEST PRIORITY
============================================================

The selected SUBJECT and CHAPTER(S) above are the ONLY content
scope for this quiz.

REFERENCE EXAMPLES ARE STYLE-ONLY.
They are NOT factual sources.

IGNORE every factual detail appearing inside the reference
examples, including:
- subject names
- chapter names
- organisms
- chemicals
- reactions
- formulas
- numerical values
- diseases
- anatomical structures
- physical situations
- biological facts
- chemistry facts
- physics facts
- answers

NEVER transfer reference content into the generated questions.

CONTENT RULE:
Every generated question MUST belong exclusively to the
selected subject and selected chapter.

If the selected chapter is:
Subject X → Chapter Y

then every question must test concepts, facts, applications,
data, statements, formulas, examples or reasoning that belong
to Chapter Y of Subject X.

DO NOT generate questions from:
- another chapter of the same subject
- another subject
- neighboring chapters
- prerequisite chapters unless the question is directly
  testing the selected chapter
- reference-example topics

STRICT EXAMPLES:

If target = Botany → Plant Kingdom:
✓ Plant Kingdom concepts
✓ classification of plant groups
✓ features, examples and life cycles specifically relevant
  to Plant Kingdom
✗ Cell Biology
✗ Morphology of Flowering Plants
✗ Anatomy of Flowering Plants
✗ Genetics
✗ Chemistry
✗ Physics

If target = Chemistry → Chemical Bonding:
✓ Chemical Bonding concepts
✓ VSEPR
✓ hybridisation
✓ molecular geometry
✓ bond parameters
✓ MOT
✓ ionic/covalent bonding
✗ Thermodynamics
✗ Electrochemistry
✗ Chemical Kinetics
✗ Physics
✗ Biology

If target = Physics → Units and Measurements:
✓ units
✓ dimensions
✓ significant figures
✓ errors
✓ measurements
✓ dimensional analysis
✗ Kinematics
✗ Laws of Motion
✗ Work Energy Power
✗ Chemistry
✗ Biology

These examples are illustrative only. Apply the SAME rule to
EVERY subject and EVERY chapter.

MULTI-CHAPTER RULE:
If multiple subject/chapter pairs are selected, each question
must belong to AT LEAST ONE explicitly selected pair.

A question must NOT belong merely because it is generally
related to the same subject.

If you are unsure whether a question belongs to the selected
chapter, DO NOT generate that question. Replace it with a
question whose chapter relevance is certain.

HIGHEST PRIORITY:
Target subject/chapter scope ALWAYS overrides the reference
examples.

============================================================
END ABSOLUTE TARGET CONTENT LOCK
============================================================


============================================================
STRICT GENERATION RULES
============================================================

SUBJECT / CHAPTER
- Every question MUST belong to the selected subject/chapter.
- Do not mix unrelated chapters.
- Use NCERT as the primary authority for NEET Biology.
- Physics and Chemistry must remain NEET-appropriate.
- Occasional challenging/JEE-style conceptual questions are allowed,
  but they must remain relevant to the selected chapter.

DIFFICULTY
Create a natural mixed difficulty paper:
- Easy: approximately 20%
- Moderate: approximately 35%
- Hard: approximately 35%
- Challenging/JEE-style: approximately 10%

Do NOT print these difficulty labels.

QUESTION PATTERN
Use varied patterns according to the chapter:
- NCERT concept
- NCERT line-based
- Direct concept
- Conceptual application
- Statement-based
- Multiple-statement elimination
- Assertion-Reason
- Numerical
- Multi-step numerical
- Formula application
- Numerical trap
- Conceptual trap
- Matching
- Ordering/sequence
- NOT/incorrect questions
- Data/application
- Multi-concept
- Comparison
- Reasoning/elimination
- Physiology application where relevant

Do NOT force a pattern when it does not make sense for the chapter.

============================================================
ORIGINALITY / DUPLICATE PROTECTION
============================================================

THIS IS MANDATORY.

The reference questions are NOT a question bank to copy from.

NEVER:
- copy a reference question
- paraphrase a reference question
- reproduce the same question with changed words
- reproduce the same numerical problem with changed numbers
- reproduce the same reasoning path with superficial changes
- repeat the same fact unnecessarily
- create near-duplicate questions within the 45-question set

Every question must be genuinely new.

Questions may test the same broad chapter, but should test
different concepts, facts, relationships, applications or reasoning.

Before final output, compare all 45 questions against each other
and replace any exact or near-duplicate.

============================================================
OPTIONS
============================================================

- Exactly four options: A), B), C), D).
- Exactly one correct answer.
- Distractors must be plausible.
- Avoid silly or obviously wrong options.
- Avoid clues from option length or wording.
- Distribute correct answers naturally across A/B/C/D.
- Do not create a predictable answer pattern.

============================================================
NUMERICAL QUESTIONS
============================================================

Where numerical questions are suitable:
- Use valid scientific values.
- Check calculations carefully.
- Make the question solvable at the intended level.
- Distractors should represent realistic mistakes.
- Do not copy numerical structures from the references.

============================================================
EXPLANATIONS
============================================================

Every question must have a short, accurate explanation.

The explanation should:
- justify the correct answer
- remain NEET-level
- avoid unnecessary textbook paragraphs
- contain no Level/Type label

============================================================
OUTPUT FORMAT
============================================================

Output ONLY the questions.

Use EXACTLY this format:

Q1: Question text?
A) Option A
B) Option B
C) Option C
D) Option D
Answer: B
Explanation: Short explanation.

Q2: Question text?
A) Option A
B) Option B
C) Option C
D) Option D
Answer: C
Explanation: Short explanation.

Continue sequentially until Q{question_count}.

DO NOT OUTPUT:
- Level:
- Type:
- Easy/Moderate/Hard labels
- question-pattern labels
- reference labels
- introductory text
- concluding text
- answer-key section
- markdown code fences

============================================================
FINAL SELF-CHECK
============================================================

Before returning:
1. Exactly {question_count} questions.
2. Q1 through Q{question_count} sequentially.
3. Every question has exactly A-D.
4. Exactly one correct answer.
5. Explanation matches the answer.
6. No exact duplicates.
7. No near-duplicates.
8. No copied/paraphrased reference questions.
9. Every question matches the selected chapter.
10. No Level or Type labels.
"""

    last_error = None

    for attempt in range(1, 4):
        try:
            # AutoQuiz needs a much larger output budget than normal AI replies.
            # Scale with question count while keeping a sensible upper bound.
            autoquiz_token_budget = min(
                16000,
                max(2000, question_count * 300),
            )

            raw = await asyncio.to_thread(
                ask_ai,
                prompt,
                None,
                max_completion_tokens=autoquiz_token_budget,
            )

            print(
                "🔎 AUTOQUIZ RAW RESPONSE START\\n"
                + str(raw)[:16000]
                + "\\n🔎 AUTOQUIZ RAW RESPONSE END"
            )

            if not raw or not str(raw).strip():
                raise ValueError(
                    "Groq returned an empty response."
                )

            raw = str(raw).strip()

            if raw.startswith("```"):
                raw = raw.removeprefix("```").strip()

                if raw.lower().startswith("text"):
                    raw = raw[4:].lstrip("\n")

                if raw.endswith("```"):
                    raw = raw[:-3].rstrip()

            result = parse_questions_detailed(raw)

            questions = list(result.questions)
            if question_style == "statement":
                for question in questions:
                    question.question_type = "statement"
            elif question_style == "assertion_reason":
                for question in questions:
                    question.question_type = "assertion_reason"
            elif question_style == "mixed":
                import random
                mixed_types = ["normal", "statement", "assertion_reason"]
                random.shuffle(mixed_types)
                for index, question in enumerate(questions):
                    question.question_type = mixed_types[index % len(mixed_types)]
            else:
                for question in questions:
                    question.question_type = "normal"

            if not questions:
                raise ValueError(
                    "Generator returned no valid questions."
                )

            if not allow_partial and len(questions) != question_count:
                raise ValueError(
                    f"Expected {question_count} valid questions, "
                    f"got {len(questions)}."
                )

            if allow_partial and len(questions) > question_count:
                questions = questions[:question_count]
                result.questions = questions

            # Exact duplicate protection.
            seen = set()

            for question in questions:
                key = " ".join(
                    str(question.question_text)
                    .lower()
                    .split()
                )

                if key in seen:
                    raise ValueError(
                        "Generated batch contains duplicate "
                        "question stems."
                    )

                seen.add(key)

            # ========================================================
            # HARD CHAPTER RELEVANCE GATE
            # ========================================================
            # The prompt already enforces chapter scope. This second,
            # independent pass prevents an off-chapter question from
            # reaching the existing quiz queue.
            await _validate_autoquiz_chapter_scope(
                questions,
                chapter_lines,
            )

            return raw, result

        except Exception as exc:
            last_error = exc

            print(
                f"⚠️ AutoQuiz attempt {attempt}/3 failed: "
                f"{type(exc).__name__}: {exc!r}"
            )

            if attempt < 3:
                await asyncio.sleep(1)

    raise RuntimeError(
        "AutoQuiz generation failed after 3 attempts: "
        f"{last_error}"
    )



def _restore_autoquiz_questions(
    payload: list[dict],
) -> list[ParsedQuestion]:
    """Restore persisted AutoQuiz dictionaries into question objects."""
    restored: list[ParsedQuestion] = []

    required = (
        "question_text",
        "option_a",
        "option_b",
        "option_c",
        "option_d",
        "correct_option",
        "explanation",
    )

    for item in payload or []:
        if not isinstance(item, dict):
            continue

        if any(key not in item for key in required):
            continue

        restored.append(
            ParsedQuestion(
                question_text=str(item["question_text"]),
                option_a=str(item["option_a"]),
                option_b=str(item["option_b"]),
                option_c=str(item["option_c"]),
                option_d=str(item["option_d"]),
                correct_option=str(
                    item["correct_option"]
                ).upper().strip(),
                explanation=str(
                    item["explanation"] or ""
                ),
                question_type=str(item.get("question_type", "normal") or "normal"),
            )
        )

    return restored


async def _persist_autoquiz_checkpoint(
    context: ContextTypes.DEFAULT_TYPE,
    *,
    questions: list,
    retry_round: int | None = None,
    status: str | None = None,
    last_error: str | None = None,
) -> None:
    """Persist the current AutoQuiz generation checkpoint safely."""
    job_id = context.user_data.get("autoquiz_job_id")

    if job_id is None:
        return

    try:
        await AutoQuizJobService().save_progress(
            int(job_id),
            questions=list(questions),
            retry_round=retry_round,
            status=status,
            last_error=last_error,
            progress_chat_id=context.user_data.get(
                "autoquiz_progress_chat_id"
            ),
            progress_message_id=context.user_data.get(
                "autoquiz_progress_message_id"
            ),
        )
    except Exception as exc:
        # Checkpoint failure must never crash the generation worker.
        print(
            "⚠️ AutoQuiz DB checkpoint failed: "
            f"{type(exc).__name__}: {exc!r}"
        )


async def _send_autoquiz_progress(
    context: ContextTypes.DEFAULT_TYPE,
    message_id: int | None,
    text: str,
) -> int | None:
    """Edit the persistent AutoQuiz DM progress message."""
    user = context.user_data.get(
        "autoquiz_progress_chat_id"
    )

    if user is None:
        return message_id

    try:
        if message_id is None:
            message = await context.bot.send_message(
                chat_id=user,
                text=text,
            )
            return message.message_id

        await context.bot.edit_message_text(
            chat_id=user,
            message_id=message_id,
            text=text,
        )
        return message_id

    except Exception as exc:
        print(
            "⚠️ AutoQuiz progress message failed: "
            f"{type(exc).__name__}: {exc!r}"
        )
        return message_id


async def _run_background_autoquiz(
    context: ContextTypes.DEFAULT_TYPE,
    question_count: int,
    *,
    job_id: int | None = None,
    resume: bool = False,
) -> None:
    """
    Generate AutoQuiz in the background while the user continues
    the normal quiz setup flow.

    Partial batches are retained. Only missing questions are retried.
    """
    generation_id = context.user_data.get(
        "question_batch_generation",
        0,
    )

    subject = context.user_data.get(
        "quiz_subject",
        "Mixed",
    )

    chapter = context.user_data.get(
        "quiz_chapter",
        "General",
    )

    context.user_data["autoquiz_generation_status"] = "running"
    context.user_data["autoquiz_generation_id"] = generation_id

    # Preserve valid questions from the current conversation state.
    existing_questions = list(
        context.user_data.get(
            "autoquiz_generated_questions",
            [],
        )
    )

    retry_round = 0
    max_retry_rounds = max(5, question_count * 2)

    # Restart recovery loads the durable checkpoint first.
    if resume and job_id is not None:
        job_service = AutoQuizJobService()
        job = await job_service.get_job(int(job_id))

        if job is None:
            raise RuntimeError(
                f"AutoQuiz job {job_id} no longer exists."
            )

        if job.status not in {"starting", "running"}:
            print(
                "ℹ️ AutoQuiz recovery skipped for job "
                f"{job_id}: status={job.status!r}"
            )
            return

        context.user_data["autoquiz_question_style"] = str(
            getattr(job, "question_style", "normal") or "normal"
        )
        question_payload = await job_service.load_questions(
            int(job_id)
        )

        existing_questions = _restore_autoquiz_questions(
            question_payload
        )

        retry_round = int(job.retry_round or 0)
        max_retry_rounds = int(
            job.max_retry_rounds or max(5, question_count * 2)
        )

        context.user_data["autoquiz_job_id"] = int(job_id)
        context.user_data["autoquiz_progress_chat_id"] = (
            job.progress_chat_id
        )
        context.user_data["autoquiz_progress_message_id"] = (
            job.progress_message_id
        )

        print(
            "♻️ AutoQuiz checkpoint restored: "
            f"job={job_id}, "
            f"questions={len(existing_questions)}/"
            f"{question_count}, "
            f"retry_round={retry_round}"
        )

    context.user_data["autoquiz_generated_questions"] = (
        list(existing_questions)
    )

    progress_message_id = context.user_data.get(
        "autoquiz_progress_message_id"
    )
    collected = list(existing_questions)

    # For a resumed job, continue from the persisted retry round.
    # For a fresh/retry-in-conversation job, start from zero.

    try:
        progress_message_id = await _send_autoquiz_progress(
            context,
            progress_message_id,
            (
                "🤖 AutoQuiz Generation\n\n"
                f"📚 {subject}\n"
                f"📖 {chapter}\n\n"
                f"🚀 Started: 0/{question_count}\n"
                "⏳ Generation running in background..."
            ),
        )

        while len(collected) < question_count:
            # Operation was replaced/reset.
            if context.user_data.get(
                "question_batch_generation",
                0,
            ) != generation_id:
                print(
                    "🛑 Background AutoQuiz cancelled: "
                    "generation token changed."
                )
                return

            remaining = question_count - len(collected)
            retry_round += 1

            if retry_round > max_retry_rounds:
                raise RuntimeError(
                    "Maximum AutoQuiz retry rounds exceeded."
                )

            # Generate exactly one question per request.
            # This keeps failures isolated and makes pacing predictable.
            batch_count = 1

            try:
                _, result = await _generate_integrated_autoquiz(
                    context,
                    question_count=batch_count,
                    allow_partial=True,
                )

                batch_questions = list(result.questions)

                # Global duplicate protection across background batches.
                existing_keys = {
                    " ".join(
                        str(q.question_text)
                        .lower()
                        .split()
                    )
                    for q in collected
                }

                fresh = []

                for question in batch_questions:
                    key = " ".join(
                        str(question.question_text)
                        .lower()
                        .split()
                    )

                    if key not in existing_keys:
                        existing_keys.add(key)
                        fresh.append(question)

                if fresh:
                    collected.extend(
                        fresh[:remaining]
                    )

                    context.user_data[
                        "autoquiz_generated_questions"
                    ] = list(collected)

                    # Persist every successful batch immediately.
                    # Restart-safe generation checkpoint.
                    await _persist_autoquiz_checkpoint(
                        context,
                        questions=collected,
                        retry_round=retry_round,
                        status="running",
                        last_error=None,
                    )

                progress_message_id = await _send_autoquiz_progress(
                    context,
                    progress_message_id,
                    (
                        "🤖 AutoQuiz Generation\n\n"
                        f"📚 {subject}\n"
                        f"📖 {chapter}\n\n"
                        f"✅ Generated: "
                        f"{len(collected)}/{question_count}\n"
                        f"⏳ Remaining: "
                        f"{question_count - len(collected)}\n"
                        f"🔄 Retry round: {retry_round}\n\n"
                        "Generation continues in background..."
                    ),
                )

                if len(collected) >= question_count:
                    break

                # Target roughly 30 seconds per generated question.
                await asyncio.sleep(30)

            except asyncio.CancelledError:
                raise

            except Exception as exc:
                print(
                    "⚠️ Background AutoQuiz batch failed: "
                    f"{type(exc).__name__}: {exc!r}"
                )

                progress_message_id = await _send_autoquiz_progress(
                    context,
                    progress_message_id,
                    (
                        "🤖 AutoQuiz Generation\n\n"
                        f"📚 {subject}\n"
                        f"📖 {chapter}\n\n"
                        f"✅ Generated: "
                        f"{len(collected)}/{question_count}\n"
                        f"⏳ Remaining: "
                        f"{question_count - len(collected)}\n"
                        f"🔄 Retrying remaining questions...\n\n"
                        "Generation continues in background."
                    ),
                )

                await asyncio.sleep(5)

        # Final operation-token check.
        if context.user_data.get(
            "question_batch_generation",
            0,
        ) != generation_id:
            return

        context.user_data["quiz_input_mode"] = "auto"
        context.user_data["parsed_questions"] = list(collected)
        context.user_data["quiz_queue"] = list(collected)
        context.user_data["autoquiz_generation_status"] = "ready"
        context.user_data["autoquiz_generation_error"] = None

        await _persist_autoquiz_checkpoint(
            context,
            questions=collected,
            retry_round=retry_round,
            status="ready",
            last_error=None,
        )

        progress_message_id = await _send_autoquiz_progress(
            context,
            progress_message_id,
            (
                "🎉 AutoQuiz Ready!\n\n"
                f"📚 {subject}\n"
                f"📖 {chapter}\n\n"
                f"✅ {question_count}/{question_count} "
                "questions generated.\n\n"
                "You can continue the quiz setup."
            ),
        )

        print(
            f"✅ Background AutoQuiz ready: "
            f"{len(collected)}/{question_count}"
        )

    except asyncio.CancelledError:
        context.user_data["autoquiz_generation_status"] = (
            "cancelled"
        )

        try:
            await _persist_autoquiz_checkpoint(
                context,
                questions=collected,
                retry_round=retry_round,
                status="cancelled",
                last_error="Background AutoQuiz task cancelled.",
            )
        except Exception as persist_exc:
            print(
                "⚠️ Failed to persist AutoQuiz cancellation: "
                f"{type(persist_exc).__name__}: {persist_exc!r}"
            )

        print("🛑 Background AutoQuiz task cancelled.")

    except Exception as exc:
        context.user_data["autoquiz_generation_status"] = "failed"
        context.user_data["autoquiz_generation_error"] = str(exc)

        try:
            await _persist_autoquiz_checkpoint(
                context,
                questions=collected,
                retry_round=retry_round,
                status="failed",
                last_error=str(exc),
            )
        except Exception as persist_exc:
            print(
                "⚠️ Failed to persist AutoQuiz failure: "
                f"{type(persist_exc).__name__}: {persist_exc!r}"
            )

        # Preserve every valid question already generated.
        context.user_data["autoquiz_generated_questions"] = list(
            collected
        )
        context.user_data["autoquiz_retry_remaining"] = (
            max(0, question_count - len(collected))
        )
        context.user_data["autoquiz_retry_question_count"] = (
            question_count
        )

        print(
            "❌ Background AutoQuiz failed: "
            f"{type(exc).__name__}: {exc!r}"
        )

        retry_remaining = max(
            0,
            question_count - len(collected),
        )

        retry_markup = None

        if retry_remaining > 0:
            retry_markup = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        f"🔄 Retry {retry_remaining} Remaining",
                        callback_data="autoquiz_retry_remaining",
                    )
                ],
                [
                    InlineKeyboardButton(
                        "❌ Cancel",
                        callback_data="quiz_nav_cancel",
                    )
                ],
            ])

        # The progress helper normally edits the existing message.
        # If editing with a reply_markup is needed, use the Telegram
        # message directly so the retry button is attached safely.
        try:
            if (
                progress_message_id is not None
                and context.user_data.get(
                    "autoquiz_progress_chat_id"
                ) is not None
            ):
                await context.bot.edit_message_text(
                    chat_id=context.user_data[
                        "autoquiz_progress_chat_id"
                    ],
                    message_id=progress_message_id,
                    text=(
                        "❌ <b>AutoQuiz generation failed</b>\n\n"
                        f"📚 {subject}\n"
                        f"📖 {chapter}\n\n"
                        f"✅ Generated: "
                        f"{len(collected)}/{question_count}\n"
                        f"⏳ Missing: "
                        f"{retry_remaining}\n\n"
                        "Your generated questions are preserved."
                    ),
                    parse_mode="HTML",
                    reply_markup=retry_markup,
                )
            else:
                await _send_autoquiz_progress(
                    context,
                    progress_message_id,
                    (
                        "❌ AutoQuiz generation failed.\n\n"
                        f"📚 {subject}\n"
                        f"📖 {chapter}\n\n"
                        f"✅ Generated: "
                        f"{len(collected)}/{question_count}\n"
                        f"⏳ Missing: "
                        f"{retry_remaining}\n\n"
                        "Your generated questions are preserved."
                    ),
                )
        except Exception as progress_exc:
            print(
                "⚠️ Failed to attach AutoQuiz retry button: "
                f"{type(progress_exc).__name__}: "
                f"{progress_exc!r}"
            )


async def autoquiz_retry_remaining(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    user = update.effective_user

    if query is None or user is None or (not _elisha_is_owner(user.id)):
        return QUIZ_QUESTIONS

    await query.answer()

    remaining = int(
        context.user_data.get(
            "autoquiz_retry_remaining",
            0,
        ) or 0
    )

    total = int(
        context.user_data.get(
            "autoquiz_retry_question_count",
            0,
        ) or 0
    )

    existing = list(
        context.user_data.get(
            "autoquiz_generated_questions",
            [],
        )
    )

    if remaining <= 0 or total <= len(existing):
        await query.answer(
            "✅ No questions are missing.",
            show_alert=True,
        )
        return QUIZ_QUESTIONS

    # New generation token invalidates the failed worker.
    context.user_data["question_batch_generation"] = (
        context.user_data.get(
            "question_batch_generation",
            0,
        ) + 1
    )

    old_task = context.user_data.pop(
        "question_batch_task",
        None,
    )

    if old_task is not None and not old_task.done():
        old_task.cancel()

    context.user_data["autoquiz_progress_chat_id"] = (
        query.from_user.id
    )
    context.user_data["autoquiz_generation_status"] = (
        "starting"
    )
    context.user_data["autoquiz_generation_error"] = None
    context.user_data["autoquiz_retry_remaining"] = remaining

    # Keep the already generated questions.
    context.user_data["autoquiz_generated_questions"] = (
        existing
    )

    task = asyncio.create_task(
        _run_background_autoquiz(
            context,
            total,
        )
    )

    context.user_data["question_batch_task"] = task

    await query.edit_message_text(
        "🔄 <b>Retrying Remaining Questions</b>\n\n"
        f"✅ Existing: <b>{len(existing)}/{total}</b>\n"
        f"⏳ Remaining: <b>{remaining}</b>\n\n"
        "Only the missing questions will be generated.",
        parse_mode="HTML",
    )

    return QUIZ_QUESTIONS


async def autoquiz_continue_setup(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    user = update.effective_user

    if query is None or user is None or (not _elisha_is_owner(user.id)):
        return QUIZ_QUESTIONS

    await query.answer()

    status = context.user_data.get(
        "autoquiz_generation_status"
    )

    if status == "failed":
        await query.answer(
            "❌ AutoQuiz failed. Retry the remaining questions first.",
            show_alert=True,
        )
        return QUIZ_QUESTIONS

    await query.edit_message_text(
        "⏱️ <b>Quiz Timer</b>\n\n"
        "Send the time per question in seconds.\n"
        "Example: <b>60</b>\n\n"
        "Allowed range: <b>5–600</b> seconds.",
        parse_mode="HTML",
    )

    return QUIZ_TIME


async def select_autoquiz_count(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    user = update.effective_user

    # Owner-only protection remains active here too.
    if query is None or user is None or (not _elisha_is_owner(user.id)):
        return QUIZ_QUESTIONS

    await query.answer()

    data = query.data or ""

    if data == "quiz_auto_count_back":
        await query.edit_message_text(
            "Choose how to create the quiz:",
            reply_markup=build_quiz_mode_keyboard(),
        )
        return QUIZ_QUESTIONS

    if data == "quiz_auto_count_custom":
        context.user_data["autoquiz_custom_count"] = True

        await query.edit_message_text(
            "✏️ <b>Custom Question Count</b>\n\n"
            "Enter the number of questions you want.\n"
            "Allowed range: <b>1–100</b>.",
            parse_mode="HTML",
        )
        return QUIZ_QUESTIONS

    match = re.fullmatch(r"quiz_auto_count_(\d+)", data)

    if not match:
        return QUIZ_QUESTIONS

    question_count = int(match.group(1))

    if question_count < 1 or question_count > 100:
        await query.answer(
            "❌ Question count must be between 1 and 100.",
            show_alert=True,
        )
        return QUIZ_QUESTIONS

    context.user_data["autoquiz_custom_count"] = False
    context.user_data["quiz_input_mode"] = "auto"

    # Invalidate any previous background generation.
    context.user_data["question_batch_generation"] = (
        context.user_data.get("question_batch_generation", 0) + 1
    )

    old_task = context.user_data.pop(
        "question_batch_task",
        None,
    )

    if old_task is not None and not old_task.done():
        old_task.cancel()

    # Explicit DM/chat target for live progress updates.
    context.user_data["autoquiz_progress_chat_id"] = (
        query.from_user.id
    )
    context.user_data["autoquiz_requested_count"] = (
        question_count
    )
    context.user_data["autoquiz_generation_status"] = (
        "starting"
    )
    context.user_data["autoquiz_generation_error"] = None
    context.user_data["autoquiz_generated_questions"] = []

    # Persist the generation job BEFORE starting the background task.
    chapter_details = context.user_data.get(
        "quiz_chapter_details",
        [],
    )

    autoquiz_job_id = await AutoQuizJobService().create_job(
        owner_id=query.from_user.id,
        subject=str(
            context.user_data.get(
                "quiz_subject",
                "Mixed",
            )
        ),
        chapter=str(
            context.user_data.get(
                "quiz_chapter",
                "General",
            )
        ),
        chapter_details=chapter_details,
        requested_count=question_count,
        question_style=str(context.user_data.get("autoquiz_question_style", "normal") or "normal"),
        progress_chat_id=query.from_user.id,
    )

    context.user_data["autoquiz_job_id"] = autoquiz_job_id

    task = asyncio.create_task(
        _run_background_autoquiz(
            context,
            question_count,
        )
    )

    context.user_data["question_batch_task"] = task

    await query.edit_message_text(
        "🤖 <b>AutoQuiz Started</b>\n\n"
        f"📝 Questions: <b>{question_count}</b>\n"
        "🚀 Generation is running in the background.\n\n"
        "You can continue setting up the quiz while "
        "the questions are being generated.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "➡️ Continue Setup",
                    callback_data="autoquiz_continue_setup",
                )
            ],
            [
                InlineKeyboardButton(
                    "❌ Cancel",
                    callback_data="quiz_nav_cancel",
                )
            ],
        ]),
    )
    return QUIZ_QUESTIONS


async def select_quiz_mode(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return QUIZ_QUESTIONS

    data = query.data or ""

    # -----------------------------------------------------
    # OWNER-ONLY AUTOQUIZ
    # -----------------------------------------------------
    if data == "quiz_mode_auto":
        user = update.effective_user

        if user is None or (not _elisha_is_owner(user.id)):
            return QUIZ_QUESTIONS

        await query.answer()

        context.user_data["quiz_input_mode"] = "auto"
        context.user_data["autoquiz_custom_count"] = False
        context.user_data["autoquiz_question_style"] = "normal"

        await query.edit_message_text(
            "🤖 <b>AutoQuiz — Question Style</b>\n\n"
            "Choose the question format first:",
            parse_mode="HTML",
            reply_markup=build_autoquiz_style_keyboard(),
        )

        return QUIZ_QUESTIONS

    if data.startswith("quiz_auto_style_"):
        user = update.effective_user
        if user is None or (not _elisha_is_owner(user.id)):
            await query.answer("Owner-only AutoQuiz control.", show_alert=True)
            return QUIZ_QUESTIONS
        await query.answer()
        style = data.removeprefix("quiz_auto_style_")
        if style == "back":
            await query.edit_message_text(
                "Choose how to create the quiz:",
                reply_markup=build_quiz_mode_keyboard(),
            )
            return QUIZ_QUESTIONS
        style_map = {
            "normal": "normal",
            "statement": "statement",
            "assertion": "assertion_reason",
            "mixed": "mixed",
        }
        if style not in style_map:
            return QUIZ_QUESTIONS
        context.user_data["autoquiz_question_style"] = style_map[style]
        await query.edit_message_text(
            f"🤖 <b>AutoQuiz</b>\n\n"
            f"📚 Style: <b>{style_map[style].replace('_', ' ').title()}</b>\n"
            "How many questions do you want?",
            parse_mode="HTML",
            reply_markup=build_autoquiz_count_keyboard(),
        )
        return QUIZ_QUESTIONS

    if data == "quiz_mode_text":
        await query.answer()

        context.user_data["quiz_input_mode"] = "text"

        await query.edit_message_text(
            f"📚 Subject: "
            f"{context.user_data.get('quiz_subject', 'Not set')}\n"
            f"📖 Chapter: "
            f"{context.user_data.get('quiz_chapter', 'General')}\n\n"
            "✏️ Paste your questions now "
            "(one message or several).\n\n"
            "📄 You can also upload a .txt file "
            "using the same format.",
            reply_markup=build_quiz_nav(
                "quiz_nav_back_subject"
            ),
        )

        return QUIZ_QUESTIONS

    # -----------------------------------------------------
    # BACK TO CHAPTER SELECTION
    # -----------------------------------------------------
    if data == "quiz_mode_back_chapter":
        await query.answer()

        options = context.user_data.get(
            "quiz_multi_chapter_options",
            [],
        )

        selected = context.user_data.get(
            "quiz_multi_selected_chapters",
            [],
        )

        await query.edit_message_text(
            '📖 Select chapters:',
            reply_markup=_multi_chapter_keyboard(
                options,
                selected,
            ),
        )

        return QUIZ_QUESTIONS

    return QUIZ_QUESTIONS


async def _finalize_question_batch(
    message,
    context: ContextTypes.DEFAULT_TYPE,
    generation: int | None = None,
) -> None:
    try:
        await asyncio.sleep(3)

        if generation is not None and context.user_data.get(
            "question_batch_generation"
        ) != generation:
            return

        parts = context.user_data.get("question_parts", [])

        if not parts:
            return

        text = "\n\n".join(parts)

        # Keep the creator's original message exactly as received.
        # This is NOT the stripped/reconstructed parser text.
        raw_parts = context.user_data.get("question_raw_parts", [])
        if raw_parts:
            context.user_data["original_quiz_text"] = "\n\n".join(raw_parts)
        else:
            context.user_data["original_quiz_text"] = text

        try:
            result = parse_questions_detailed(text)
        except QuestionParseError as exc:
            await message.reply_text(
                f"🙂‍↔️ Question parsing failed.\n\n"
                f"{exc}\n\n"
                "Please check the format and try again."
            )
            return

        subject = context.user_data.get("quiz_subject")

        if not subject:
            await message.reply_text(
                "⚠️ Quiz session expired. Please start again."
            )
            return

        if not result.questions:
            await message.reply_text(
                "🙂‍↔️ No valid questions were found.\n\n"
                "Please check the format and try again."
            )
            return

        context.user_data["parsed_questions"] = result.questions
        context.user_data["quiz_queue"] = result.questions

        parse_report = build_parse_report(
            result,
            subject,
            source="questions",
        )

        if parse_report:
            await message.reply_text(parse_report)

        await message.reply_text(
            "Questions are ready. Choose an action below.",
            reply_markup=build_queue_keyboard(),
        )

        context.user_data["question_parts"] = []

    except asyncio.CancelledError:
        print(
            "[QUESTION_BATCH] Processing task cancelled",
            flush=True,
        )
        raise

    except Exception as exc:
        import traceback

        print(
            f"[QUESTION_BATCH] Unexpected failure: "
            f"{type(exc).__name__}: {exc}",
            flush=True,
        )
        traceback.print_exc()

        try:
            await message.reply_text(
                "Question processing failed unexpectedly. "
                "Please check the bot logs and try again."
            )
        except Exception as reply_exc:
            print(
                f"[QUESTION_BATCH] Could not send error reply: "
                f"{type(reply_exc).__name__}: {reply_exc}",
                flush=True,
            )

    finally:
        current_task = context.user_data.get("question_batch_task")
        if current_task is asyncio.current_task():
            context.user_data.pop("question_batch_task", None)


async def handle_library_question_count(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """
    Handles preset/custom question count buttons for Library quizzes.
    Actual question selection is delegated to the same Library count
    logic used by receive_quiz_questions().
    """
    query = update.callback_query

    if query is None:
        return QUIZ_QUESTIONS

    await query.answer()

    if not context.user_data.get("library_count_pending"):
        return QUIZ_QUESTIONS

    data = query.data or ""

    if data == "library_count:custom":
        context.user_data["library_custom_count_pending"] = True

        await query.edit_message_text(
            "✏️ <b>Custom Question Count</b>\\n\\n"
            "Enter the number of questions you want.\\n"
            "Allowed range: <b>1–100</b>.\\n\\n"
            "For multiple chapters, questions will be "
            "<b>distributed as equally as possible</b>.\\n"
            "Duplicate questions will not be included.",
            parse_mode="HTML",
        )

        return QUIZ_QUESTIONS

    if not data.startswith("library_count:"):
        return QUIZ_QUESTIONS

    try:
        question_count = int(data.split(":", 1)[1])
    except ValueError:
        await query.answer(
            "❌ Invalid question count.",
            show_alert=True,
        )
        return QUIZ_QUESTIONS

    if not 1 <= question_count <= 100:
        await query.answer(
            "❌ Question count must be between 1 and 100.",
            show_alert=True,
        )
        return QUIZ_QUESTIONS

    # Store the selected preset count.
    context.user_data["library_selected_count"] = question_count

    # Reuse the exact same selection logic by invoking the
    # existing count processor with a synthetic text message
    # is unsafe, so use the dedicated helper below.
    return await process_library_question_count(
        update,
        context,
        question_count,
    )


async def process_library_question_count(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    question_count: int,
) -> int:
    """
    Select exactly question_count unique questions from the selected
    Library chapters with equal/as-even-as-possible distribution.
    Then continue directly into the existing QUIZ_TIME scheduler state.
    """
    message = update.effective_message

    pairs = context.user_data.get(
        "library_schedule_cleaned_pairs",
        [],
    )

    if not pairs:
        context.user_data.pop("library_count_pending", None)

        if message:
            await message.reply_text(
                "⚠️ Library selection expired.\n\n"
                "Please select the chapters again."
            )

        return ConversationHandler.END

    chapter_count = len(pairs)
    base = question_count // chapter_count
    remainder = question_count % chapter_count

    allocations = [
        base + (1 if index < remainder else 0)
        for index in range(chapter_count)
    ]

    try:
        async with SessionLocal() as session:
            chapter_rows = []

            for (subject, chapter), needed in zip(
                pairs,
                allocations,
            ):
                result = await session.execute(
                    sql_text(
                        """
                        SELECT
                            id,
                            subject,
                            chapter,
                            question_text,
                            option_a,
                            option_b,
                            option_c,
                            option_d,
                            correct_option,
                            explanation,
                            image_file_id,
                            question_hash
                        FROM question_bank
                        WHERE subject = :subject
                          AND chapter = :chapter
                        ORDER BY RANDOM()
                        """
                    ),
                    {
                        "subject": subject,
                        "chapter": chapter,
                    },
                )

                rows = result.mappings().all()

                # Chapter-level duplicate protection.
                unique_rows = []
                seen_hashes = set()
                seen_questions = set()

                for row in rows:
                    qhash = str(
                        row.get("question_hash") or ""
                    ).strip()

                    qtext = " ".join(
                        str(
                            row.get("question_text") or ""
                        ).split()
                    ).casefold()

                    if qhash and qhash in seen_hashes:
                        continue

                    if qtext and qtext in seen_questions:
                        continue

                    if qhash:
                        seen_hashes.add(qhash)

                    if qtext:
                        seen_questions.add(qtext)

                    unique_rows.append(row)

                if len(unique_rows) < needed:
                    if message:
                        await message.reply_text(
                            '⚠️ <b>Equal distribution is not possible.</b>\\n\\n'
                            f"📖 {subject} → {chapter}\\n"
                            f"Required: <b>{needed}</b>\\n"
                            f"Available unique: <b>{len(unique_rows)}</b>\\n\\n"
                            "Please select fewer questions or another chapter.",
                            parse_mode="HTML",
                        )

                    return QUIZ_QUESTIONS

                chapter_rows.append(unique_rows[:needed])

    except Exception as exc:
        print(
            "❌ Library question selection failed: "
            f"{exc}"
        )

        if message:
            await message.reply_text(
                '❌ Failed to load Library questions.\\n\\n'
                "Please try again."
            )

        return QUIZ_QUESTIONS

    queue = []
    global_hashes = set()
    global_questions = set()

    for rows in chapter_rows:
        for row in rows:
            qhash = str(
                row.get("question_hash") or ""
            ).strip()

            qtext = " ".join(
                str(
                    row.get("question_text") or ""
                ).split()
            ).casefold()

            if qhash and qhash in global_hashes:
                continue

            if qtext and qtext in global_questions:
                continue

            item = ParsedQuestion(
                question_text=str(
                    row["question_text"] or ""
                ).strip(),
                option_a=str(
                    row["option_a"] or ""
                ).strip(),
                option_b=str(
                    row["option_b"] or ""
                ).strip(),
                option_c=str(
                    row["option_c"] or ""
                ).strip(),
                option_d=str(
                    row["option_d"] or ""
                ).strip(),
                correct_option=str(
                    row["correct_option"] or ""
                ).upper().strip(),
                explanation=str(
                    row["explanation"] or ""
                ).strip(),
            )

            item.chapter = str(
                row["chapter"] or ""
            ).strip()
            item.image_file_id = row["image_file_id"]

            queue.append(item)

            if qhash:
                global_hashes.add(qhash)

            if qtext:
                global_questions.add(qtext)

    if len(queue) != question_count:
        if message:
            await message.reply_text(
                "⚠️ Duplicate protection changed the final "
                f"count to {len(queue)} instead of {question_count}.\\n\\n"
                "Please try another chapter selection."
            )
        return QUIZ_QUESTIONS

    # Same state used by existing /newquiz.
    context.user_data["quiz_queue"] = queue
    context.user_data["parsed_questions"] = list(queue)
    context.user_data["quiz_input_mode"] = "library"
    context.user_data["library_count_pending"] = False
    context.user_data["library_custom_count_pending"] = False
    context.user_data["library_question_count"] = question_count

    if len(pairs) == 1:
        context.user_data["quiz_subject"] = pairs[0][0]
        context.user_data["quiz_chapter"] = pairs[0][1]
    else:
        subjects = list(
            dict.fromkeys(
                subject for subject, _ in pairs
            )
        )

        context.user_data["quiz_subject"] = (
            subjects[0]
            if len(subjects) == 1
            else "Multiple Subjects"
        )
        context.user_data["quiz_chapter"] = "Multiple Chapters"

    context.user_data["quiz_chapter_details"] = [
        {
            "subject": subject,
            "chapter": chapter,
        }
        for subject, chapter in pairs
    ]

    for key in (
        "seconds_per_question",
        "quiz_schedule",
        "quiz_time",
        "quiz_timezone",
        "quiz_date",
        "quiz_date_mode",
        "quiz_title",
        "target_chat_id",
        "target_group_title",
        "target_thread_id",
        "quiz_id",
        "quiz_run_id",
    ):
        context.user_data.pop(key, None)

    distribution = "\n".join(
        f"• {subject} → {chapter}: <b>{needed}</b>"
        for (subject, chapter), needed in zip(
            pairs,
            allocations,
        )
    )

    if message:
        await message.reply_text(
            "✅ <b>Library questions ready!</b>\n\n"
            f"❓ Total: <b>{len(queue)}</b>\n\n"
            "<b>Distribution:</b>\n"
            f"{distribution}\n\n"
            "⏱️ <b>How many seconds per question?</b>\n"
            "Reply with a number (e.g. 45), or send "
            "/skip for the default (60s).",
            reply_markup=build_quiz_nav(
                "quiz_nav_back_questions"
            ),
            parse_mode="HTML",
        )
    else:
        await update.callback_query.edit_message_text(
            "✅ <b>Library questions ready!</b>\n\n"
            f"❓ Total: <b>{len(queue)}</b>\n\n"
            "<b>Distribution:</b>\n"
            f"{distribution}\n\n"
            "⏱️ <b>How many seconds per question?</b>\n"
            "Reply with a number (e.g. 45), or send "
            "/skip for the default (60s).",
            reply_markup=build_quiz_nav(
                "quiz_nav_back_questions"
            ),
            parse_mode="HTML",
        )

    return QUIZ_TIME


async def receive_quiz_questions(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:

    # ========================================================
    # LIBRARY QUESTION COUNT
    # ========================================================
    # This is intentionally separate from AUTOQUIZ.
    if context.user_data.get("library_count_pending"):
        if update.message is None:
            return QUIZ_QUESTIONS

        text = (update.message.text or "").strip()

        try:
            question_count = int(text)
        except ValueError:
            await update.message.reply_text(
                "❌ Please enter a valid number between 1 and 100."
            )
            return QUIZ_QUESTIONS

        if not 1 <= question_count <= 100:
            await update.message.reply_text(
                "❌ Question count must be between 1 and 100."
            )
            return QUIZ_QUESTIONS

        pairs = context.user_data.get(
            "library_schedule_cleaned_pairs",
            [],
        )

        if not pairs:
            context.user_data.pop("library_count_pending", None)
            await update.message.reply_text(
                "⚠️ Library selection expired.\n\n"
                "Please select the chapters again."
            )
            return ConversationHandler.END

        # ----------------------------------------------------
        # Calculate equal distribution.
        #
        # Example:
        # 40 / 2 = 20 + 20
        # 40 / 3 = 14 + 13 + 13
        # ----------------------------------------------------
        chapter_count = len(pairs)
        base = question_count // chapter_count
        remainder = question_count % chapter_count

        allocations = [
            base + (1 if index < remainder else 0)
            for index in range(chapter_count)
        ]

        try:
            async with SessionLocal() as session:
                chapter_rows: list[list[dict]] = []

                for (subject, chapter), needed in zip(
                    pairs,
                    allocations,
                ):
                    result = await session.execute(
                        sql_text(
                            """
                            SELECT
                                id,
                                subject,
                                chapter,
                                question_text,
                                option_a,
                                option_b,
                                option_c,
                                option_d,
                                correct_option,
                                explanation,
                                image_file_id,
                                question_hash
                            FROM question_bank
                            WHERE subject = :subject
                              AND chapter = :chapter
                            ORDER BY RANDOM()
                            """
                        ),
                        {
                            "subject": subject,
                            "chapter": chapter,
                        },
                    )

                    rows = result.mappings().all()

                    # Extra safety: remove duplicates inside this
                    # chapter before allocation.
                    unique_rows = []
                    seen_hashes: set[str] = set()
                    seen_questions: set[str] = set()

                    for row in rows:
                        qhash = str(
                            row.get("question_hash") or ""
                        ).strip()

                        qtext = " ".join(
                            str(
                                row.get("question_text") or ""
                            ).split()
                        ).casefold()

                        duplicate = False

                        if qhash and qhash in seen_hashes:
                            duplicate = True

                        if qtext and qtext in seen_questions:
                            duplicate = True

                        if duplicate:
                            continue

                        if qhash:
                            seen_hashes.add(qhash)

                        if qtext:
                            seen_questions.add(qtext)

                        unique_rows.append(row)

                    if len(unique_rows) < needed:
                        available = len(unique_rows)

                        await update.message.reply_text(
                            '⚠️ <b>Equal distribution is not possible.</b>\n\n'
                            f"📖 {subject} → {chapter}\n"
                            f"Required: <b>{needed}</b>\n"
                            f"Available unique: <b>{available}</b>\n\n"
                            "Please select fewer questions or choose "
                            "another chapter.",
                            parse_mode="HTML",
                        )

                        return QUIZ_QUESTIONS

                    chapter_rows.append(
                        unique_rows[:needed]
                    )

        except Exception as exc:
            print(
                "❌ Library equal-question selection failed: "
                f"{exc}"
            )

            await update.message.reply_text(
                '❌ Failed to load Library questions.\n\n'
                "Please try again."
            )
            return QUIZ_QUESTIONS

        # ----------------------------------------------------
        # Build final queue.
        #
        # Global duplicate protection is applied as an extra
        # safety layer in case identical question text exists
        # across different chapters.
        # ----------------------------------------------------
        queue: list[ParsedQuestion] = []
        global_seen_hashes: set[str] = set()
        global_seen_questions: set[str] = set()

        for rows in chapter_rows:
            for row in rows:
                qhash = str(
                    row.get("question_hash") or ""
                ).strip()

                qtext_key = " ".join(
                    str(
                        row.get("question_text") or ""
                    ).split()
                ).casefold()

                if qhash and qhash in global_seen_hashes:
                    continue

                if qtext_key and qtext_key in global_seen_questions:
                    continue

                try:
                    item = ParsedQuestion(
                        question_text=str(
                            row["question_text"] or ""
                        ).strip(),
                        option_a=str(
                            row["option_a"] or ""
                        ).strip(),
                        option_b=str(
                            row["option_b"] or ""
                        ).strip(),
                        option_c=str(
                            row["option_c"] or ""
                        ).strip(),
                        option_d=str(
                            row["option_d"] or ""
                        ).strip(),
                        correct_option=str(
                            row["correct_option"] or ""
                        ).upper().strip(),
                        explanation=str(
                            row["explanation"] or ""
                        ).strip(),
                    )

                    item.chapter = str(
                        row["chapter"] or ""
                    ).strip()

                    item.image_file_id = row[
                        "image_file_id"
                    ]

                    queue.append(item)

                    if qhash:
                        global_seen_hashes.add(qhash)

                    if qtext_key:
                        global_seen_questions.add(qtext_key)

                except Exception as exc:
                    print(
                        "⚠️ Skipping invalid Library question "
                        f"id={row.get('id')}: {exc}"
                    )

        # The global duplicate guard should almost never remove
        # anything because question_bank already has unique hashes.
        if len(queue) != question_count:
            await update.message.reply_text(
                "⚠️ Duplicate protection reduced the final "
                f"question count to {len(queue)} instead of "
                f"{question_count}.\n\n"
                "Please try again with another chapter selection."
            )
            return QUIZ_QUESTIONS

        # ----------------------------------------------------
        # Same state shape as /newquiz.
        # ----------------------------------------------------
        context.user_data["quiz_queue"] = queue
        context.user_data["parsed_questions"] = list(queue)
        context.user_data["quiz_input_mode"] = "library"
        context.user_data["library_count_pending"] = False
        context.user_data["library_question_count"] = question_count

        if len(pairs) == 1:
            context.user_data["quiz_subject"] = pairs[0][0]
            context.user_data["quiz_chapter"] = pairs[0][1]
        else:
            subjects = list(
                dict.fromkeys(
                    subject for subject, _ in pairs
                )
            )

            context.user_data["quiz_subject"] = (
                subjects[0]
                if len(subjects) == 1
                else "Multiple Subjects"
            )
            context.user_data["quiz_chapter"] = (
                "Multiple Chapters"
            )

        context.user_data["quiz_chapter_details"] = [
            {
                "subject": subject,
                "chapter": chapter,
            }
            for subject, chapter in pairs
        ]

        # Clear stale scheduler values.
        for key in (
            "seconds_per_question",
            "quiz_schedule",
            "quiz_time",
            "quiz_timezone",
            "quiz_date",
            "quiz_date_mode",
            "quiz_title",
            "target_chat_id",
            "target_group_title",
            "target_thread_id",
            "quiz_id",
            "quiz_run_id",
        ):
            context.user_data.pop(key, None)

        distribution_lines = [
            f"• {subject} → {chapter}: "
            f"<b>{needed}</b>"
            for (subject, chapter), needed in zip(
                pairs,
                allocations,
            )
        ]

        await update.message.reply_text(
            "✅ <b>Library questions ready!</b>\n\n"
            f"❓ Total: <b>{len(queue)}</b>\n\n"
            "<b>Distribution:</b>\n"
            + "\n".join(distribution_lines)
            + "\n\n"
            "⏱️ <b>How many seconds per question?</b>\n"
            "Reply with a number (e.g. 45), or send "
            "/skip for the default (60s).",
            reply_markup=build_quiz_nav(
                "quiz_nav_back_questions"
            ),
            parse_mode="HTML",
        )

        return QUIZ_TIME

    # --------------------------------------------------------
    # AutoQuiz custom question-count input
    # --------------------------------------------------------
    if context.user_data.get("autoquiz_custom_count"):
        text = (update.message.text or "").strip()

        try:
            question_count = int(text)
        except ValueError:
            await update.message.reply_text(
                "❌ Please enter a valid number between 1 and 100."
            )
            return QUIZ_QUESTIONS

        if not 1 <= question_count <= 100:
            await update.message.reply_text(
                "❌ Question count must be between 1 and 100."
            )
            return QUIZ_QUESTIONS

        context.user_data["autoquiz_custom_count"] = False
        context.user_data["quiz_input_mode"] = "auto"

        # Invalidate any previous background generation.
        context.user_data["question_batch_generation"] = (
            context.user_data.get("question_batch_generation", 0) + 1
        )

        old_task = context.user_data.pop(
            "question_batch_task",
            None,
        )

        if old_task is not None and not old_task.done():
            old_task.cancel()

        # Store the owner's DM chat for live progress updates.
        context.user_data["autoquiz_progress_chat_id"] = (
            update.effective_user.id
            if update.effective_user is not None
            else update.effective_chat.id
        )

        context.user_data["autoquiz_requested_count"] = (
            question_count
        )
        context.user_data["autoquiz_generation_status"] = (
            "starting"
        )
        context.user_data["autoquiz_generation_error"] = None
        context.user_data["autoquiz_generated_questions"] = []

        # Persist the generation job BEFORE starting the background task.
        chapter_details = context.user_data.get(
            "quiz_chapter_details",
            [],
        )

        autoquiz_job_id = await AutoQuizJobService().create_job(
            owner_id=(
                update.effective_user.id
                if update.effective_user is not None
                else update.effective_chat.id
            ),
            subject=str(
                context.user_data.get(
                    "quiz_subject",
                    "Mixed",
                )
            ),
            chapter=str(
                context.user_data.get(
                    "quiz_chapter",
                    "General",
                )
            ),
            chapter_details=chapter_details,
            requested_count=question_count,
            question_style=str(context.user_data.get("autoquiz_question_style", "normal") or "normal"),
            progress_chat_id=context.user_data.get(
                "autoquiz_progress_chat_id"
            ),
        )

        context.user_data["autoquiz_job_id"] = autoquiz_job_id

        task = asyncio.create_task(
            _run_background_autoquiz(
                context,
                question_count,
            )
        )

        context.user_data["question_batch_task"] = task

        await update.message.reply_text(
            "🤖 <b>AutoQuiz Started</b>\n\n"
            f"📝 Questions: <b>{question_count}</b>\n"
            "🚀 Generation is running in the background.\n\n"
            "You can continue setting up the quiz while "
            "the questions are being generated.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "➡️ Continue Setup",
                        callback_data="autoquiz_continue_setup",
                    )
                ],
                [
                    InlineKeyboardButton(
                        "❌ Cancel",
                        callback_data="quiz_nav_cancel",
                    )
                ],
            ]),
        )

        return QUIZ_QUESTIONS

    if update.effective_message is None:
        return QUIZ_QUESTIONS

    message = update.effective_message
    text = message.text

    print("\n===== RECEIVED QUIZ TEXT =====")
    print(repr(text))
    print("===== END QUIZ TEXT =====\n")

    if not text or not text.strip():
        await message.reply_text(
            "⚠️ Please paste your questions as text "
            "or upload a .txt file."
        )
        return QUIZ_QUESTIONS

    subject = context.user_data.get("quiz_subject")

    if not subject:
        await message.reply_text(
            "⚠️ Quiz session expired. Please start again."
        )
        return ConversationHandler.END

    parts = context.user_data.setdefault(
        "question_parts",
        [],
    )

    # Preserve the creator's exact original question message.
    # Do NOT strip or reconstruct this copy.
    raw_parts = context.user_data.setdefault(
        "question_raw_parts",
        [],
    )
    raw_parts.append(text)

    parts.append(text.strip())

    old_task = context.user_data.get("question_batch_task")

    if old_task is not None and not old_task.done():
        old_task.cancel()

    generation = context.user_data.get("question_batch_generation", 0) + 1
    context.user_data["question_batch_generation"] = generation

    task = context.application.create_task(
        _finalize_question_batch(
            message,
            context,
            generation,
        )
    )

    context.user_data["question_batch_task"] = task

    return QUIZ_QUESTIONS


async def receive_quiz_questions_file(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    if update.effective_message is None:
        return QUIZ_QUESTIONS

    message = update.effective_message

    old_task = context.user_data.pop("question_batch_task", None)
    if old_task is not None and not old_task.done():
        old_task.cancel()
    context.user_data["question_batch_generation"] = (
        context.user_data.get("question_batch_generation", 0) + 1
    )

    if message.document is None:
        return QUIZ_QUESTIONS

    filename = message.document.file_name or ""

    if not filename.lower().endswith(".txt"):
        await message.reply_text(
            "⚠️ Only .txt files are supported."
        )
        return QUIZ_QUESTIONS

    telegram_file = await message.document.get_file()
    file_bytes = await telegram_file.download_as_bytearray()

    try:
        text = bytes(file_bytes).decode("utf-8-sig")
    except UnicodeDecodeError:
        await message.reply_text(
            "🙂‍↔️ Could not read the file as UTF-8 text.\n\n"
            "Please save the file as UTF-8 and try again."
        )
        return QUIZ_QUESTIONS

    try:
        result = parse_questions_detailed(text)
    except QuestionParseError as exc:
        await message.reply_text(
            f"🙂‍↔️ Question parsing failed.\n\n"
            f"{exc}\n\n"
            "Please check the TXT format and try again."
        )
        return QUIZ_QUESTIONS

    if not result.questions:
        await message.reply_text(
            "🙂‍↔️ No valid questions were found in the TXT file.\n\n"
            "Please check the format and try again."
        )
        return QUIZ_QUESTIONS

    # Smart duplicate protection inside the uploaded TXT file.
    # Question text + all options + correct answer are compared.
    def _dedup_key(item):
        values = (
            item.question_text,
            item.option_a,
            item.option_b,
            item.option_c,
            item.option_d,
            item.correct_option,
        )

        return tuple(
            " ".join(str(value or "").strip().lower().split())
            for value in values
        )

    unique_questions = []
    duplicate_count = 0
    seen_questions = set()

    for item in result.questions:
        key = _dedup_key(item)

        if key in seen_questions:
            duplicate_count += 1
            continue

        seen_questions.add(key)
        unique_questions.append(item)

    result.questions = unique_questions

    if not result.questions:
        await message.reply_text(
            "🙂‍↔️ All questions in this TXT file are duplicates."
        )
        return QUIZ_QUESTIONS

    subject = context.user_data.get("quiz_subject")

    if not subject:
        await message.reply_text(
            "⚠️ Quiz session expired. Please start again."
        )
        return ConversationHandler.END

    context.user_data["parsed_questions"] = result.questions
    context.user_data["quiz_queue"] = result.questions

    duplicate_note = ""
    if duplicate_count:
        duplicate_note = (
            f"\\n🛡️ <b>Duplicates skipped:</b> {duplicate_count}"
        )

    parse_report = build_parse_report(
        result,
        subject,
        source="txt",
    )

    if parse_report:
        full_report = parse_report + duplicate_note

        # Telegram message limit protection.
        # Keep the report within a safe size.
        max_report_length = 3500

        if len(full_report) > max_report_length:
            full_report = (
                full_report[:max_report_length]
                + "\n\n⚠️ Report shortened because it was too long."
                + "\n✅ Questions are still ready for the next step."
            )

        await message.reply_text(full_report)

    elif duplicate_note:
        await message.reply_text(
            "📊 <b>TXT Import Report</b>" + duplicate_note,
            parse_mode="HTML",
        )

    await message.reply_text(
        "Questions are ready. Choose an action below.",
        reply_markup=build_queue_keyboard(),
    )

    return QUIZ_QUESTIONS

# ============================================================
# NEET MULTI-SELECT PATCH V2
# ============================================================

from app.neet_chapters import (
    NEET_CHAPTERS_BY_SUBJECT,
    NEET_SUBJECTS,
)


def _multi_subject_keyboard(selected=None):
    selected = set(selected or [])
    rows = []

    for index, subject in enumerate(NEET_SUBJECTS):
        mark = "☑️" if subject in selected else "⬜"

        rows.append([
            InlineKeyboardButton(
                f"{mark} {subject}",
                callback_data=f"quiz_multi_subject_{index}",
            )
        ])

    rows.append([
        InlineKeyboardButton(
            "✅ Confirm Subjects",
            callback_data="quiz_multi_subject_confirm",
        )
    ])

    rows.append([
        InlineKeyboardButton(
            "🙂‍↔️ Cancel",
            callback_data="quiz_nav_cancel",
        ),
        InlineKeyboardButton(
            "🔄 Reset",
            callback_data="quiz_nav_reset",
        ),
    ])

    return InlineKeyboardMarkup(rows)


def _multi_chapter_keyboard(options, selected=None):
    selected = set(selected or [])
    rows = []

    for index, (subject, chapter) in enumerate(options):
        mark = "☑️" if index in selected else "⬜"

        # Subject prefix helps distinguish duplicate chapter names.
        label = f"{mark} {subject}: {chapter}"

        rows.append([
            InlineKeyboardButton(
                label[:60],
                callback_data=f"quiz_multi_chapter_{index}",
            )
        ])

    rows.append([
        InlineKeyboardButton(
            "✅ Confirm Chapters",
            callback_data="quiz_multi_chapter_confirm",
        )
    ])

    rows.append([
        InlineKeyboardButton(
            "⬅️ Back",
            callback_data="quiz_multi_back_subject",
        )
    ])

    rows.append([
        InlineKeyboardButton(
            "🙂‍↔️ Cancel",
            callback_data="quiz_nav_cancel",
        ),
        InlineKeyboardButton(
            "🔄 Reset",
            callback_data="quiz_nav_reset",
        ),
    ])

    return InlineKeyboardMarkup(rows)


def build_subject_keyboard() -> InlineKeyboardMarkup:
    return _multi_subject_keyboard([])


def build_chapter_keyboard(subject: str) -> InlineKeyboardMarkup:
    subjects = (
        [subject]
        if subject in NEET_CHAPTERS_BY_SUBJECT
        else list(NEET_SUBJECTS)
    )

    options = []

    for item in subjects:
        for chapter in NEET_CHAPTERS_BY_SUBJECT.get(item, []):
            options.append((item, chapter))

    return _multi_chapter_keyboard(options, [])


async def receive_quiz_subject(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return QUIZ_SUBJECT

    await query.answer()
    data = query.data or ""

    selected = context.user_data.setdefault(
        "quiz_multi_selected_subjects",
        [],
    )

    if not data.startswith("quiz_multi_subject_"):
        await query.answer("Invalid subject.", show_alert=True)
        return QUIZ_SUBJECT

    suffix = data.removeprefix("quiz_multi_subject_")

    if suffix == "confirm":
        if not selected:
            await query.answer(
                'Please select at least one subject.',
                show_alert=True,
            )
            return QUIZ_SUBJECT

        context.user_data["quiz_subjects"] = list(selected)
        context.user_data["quiz_subject"] = (
            selected[0] if len(selected) == 1 else "Mixed"
        )

        options = []

        for subject in selected:
            for chapter in NEET_CHAPTERS_BY_SUBJECT.get(subject, []):
                options.append((subject, chapter))

        context.user_data["quiz_multi_chapter_options"] = options
        context.user_data["quiz_multi_selected_chapters"] = []

        await query.edit_message_text(
            "📚 Selected Subjects:\n"
            + "\n".join(f"• {item}" for item in selected)
            + '\n\n📖 Now select chapters:',
            reply_markup=_multi_chapter_keyboard(options, []),
        )

        return QUIZ_QUESTIONS

    try:
        index = int(suffix)
        subject = NEET_SUBJECTS[index]
    except (ValueError, IndexError):
        await query.answer("Invalid subject.", show_alert=True)
        return QUIZ_SUBJECT

    if subject in selected:
        selected.remove(subject)
    else:
        selected.append(subject)

    await query.edit_message_reply_markup(
        reply_markup=_multi_subject_keyboard(selected),
    )

    return QUIZ_SUBJECT


async def receive_quiz_chapter(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return QUIZ_QUESTIONS

    await query.answer()
    data = query.data or ""

    if data == "quiz_multi_back_subject":
        await query.edit_message_text(
            '📚 Select subjects:',
            reply_markup=_multi_subject_keyboard(
                context.user_data.get(
                    "quiz_multi_selected_subjects",
                    [],
                ),
            ),
        )

        return QUIZ_SUBJECT

    if not data.startswith("quiz_multi_chapter_"):
        await query.answer("Invalid chapter.", show_alert=True)
        return QUIZ_QUESTIONS

    suffix = data.removeprefix("quiz_multi_chapter_")

    options = context.user_data.get(
        "quiz_multi_chapter_options",
        [],
    )

    selected = context.user_data.setdefault(
        "quiz_multi_selected_chapters",
        [],
    )

    if suffix == "confirm":
        if not selected:
            await query.answer(
                'Please select at least one chapter.',
                show_alert=True,
            )
            return QUIZ_QUESTIONS

        details = [
            options[index]
            for index in selected
            if 0 <= index < len(options)
        ]

        context.user_data["quiz_chapter_details"] = [
            {
                "subject": subject,
                "chapter": chapter,
            }
            for subject, chapter in details
        ]

        context.user_data["quiz_chapters"] = [
            chapter
            for _, chapter in details
        ]

        context.user_data["quiz_chapter"] = (
            details[0][1]
            if len(details) == 1
            else "Mixed / Multiple Chapters"
        )

        context.user_data["quiz_input_mode"] = None

        await query.edit_message_text(
            "📚 Subjects: "
            + ", ".join(
                context.user_data.get("quiz_subjects", [])
            )
            + "\n\n📖 Selected Chapters:\n"
            + "\n".join(
                f"• {subject}: {chapter}"
                for subject, chapter in details
            )
            + "\n\n"
            "Choose how to create the quiz:",
            reply_markup=build_quiz_mode_keyboard(),
        )

        return QUIZ_QUESTIONS

    try:
        index = int(suffix)
    except ValueError:
        await query.answer("Invalid chapter.", show_alert=True)
        return QUIZ_QUESTIONS

    if index < 0 or index >= len(options):
        await query.answer("Invalid chapter.", show_alert=True)
        return QUIZ_QUESTIONS

    if index in selected:
        selected.remove(index)
    else:
        selected.append(index)

    await query.edit_message_reply_markup(
        reply_markup=_multi_chapter_keyboard(options, selected),
    )

    return QUIZ_QUESTIONS

