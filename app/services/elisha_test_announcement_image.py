
from __future__ import annotations

import re
from pathlib import Path
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ImageFilter


BASE_DIR = Path(__file__).resolve().parents[2]
OUTPUT_DIR = BASE_DIR / "data" / "generated"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

WIDTH = 1700

BG = (10, 20, 29)
CARD = (27, 42, 53)
CARD2 = (32, 49, 61)
WHITE = (245, 248, 250)
MUTED = (169, 185, 195)
BORDER = (53, 74, 87)

TEAL = (72, 214, 204)
CYAN = (78, 207, 235)
ORANGE = (255, 178, 91)
GREEN = (91, 211, 125)
PURPLE = (177, 128, 255)
PINK = (255, 118, 170)


FONT_PATHS = [
    "/system/fonts/NotoSans-Regular.ttf",
    "/system/fonts/NotoSans-Medium.ttf",
    "/system/fonts/NotoSans-Bold.ttf",
    "/system/fonts/NotoSerif-Regular.ttf",
    "/system/fonts/NotoSerif-Bold.ttf",
    "/system/fonts/Roboto-Regular.ttf",
    "/system/fonts/Roboto-Bold.ttf",
]

BOLD_PATHS = [
    str(Path.home() / ".local" / "share" / "fonts" / "NotoSansMath-Regular.ttf"),
    "/system/fonts/NotoSans-Bold.ttf",
    "/system/fonts/Roboto-Bold.ttf",
    "/system/fonts/NotoSerif-Bold.ttf",
]

EGYPTIAN_FONT = "/system/fonts/NotoSansEgyptianHieroglyphs-Regular.ttf"
MATH_FONT = str(
    Path.home() / ".local" / "share" / "fonts" / "NotoSansMath-Regular.ttf"
)

ITALIC_PATHS = [
    "/system/fonts/NotoSans-Italic.ttf",
    "/system/fonts/Roboto-Italic.ttf",
    "/system/fonts/NotoSerif-Italic.ttf",
]


def _font_path(paths):
    for p in paths:
        if Path(p).exists():
            return p
    return None


def F(size, bold=False, italic=False):
    if italic:
        p = _font_path(ITALIC_PATHS)
    elif bold:
        p = _font_path(BOLD_PATHS)
    else:
        p = _font_path(FONT_PATHS)

    if p:
        return ImageFont.truetype(p, size)

    return ImageFont.load_default()


QUOTES = {
    "Laws of Motion":
        "Every force creates a response — master the balance.",

    "Work, Energy and Power":
        "Energy never disappears; learn where it goes.",

    "Centre of Mass and System of Particles":
        "Find the centre, and the system starts making sense.",

    "Electrochemistry":
        "Where electrons move, chemistry comes alive.",

    "Chemical Kinetics":
        "Understand the rate, and the reaction reveals its story.",

    "Structure of Atom":
        "Tiny particles build the world — know their structure.",

    "Plant Kingdom":
        "From algae to angiosperms, every branch has a story.",

    "Morphology of Flowering Plants":
        "Know the form, and function becomes easier to remember.",

    "Excretory Products & their Elimination":
        "Balance within the body is the key to survival.",

    "Locomotion & Movement":
        "Every movement begins with a coordinated system.",
}


SUBJECTS = {
    "Physics": ("P", CYAN),
    "Chemistry": ("C", ORANGE),
    "Botany": ("B", GREEN),
    "Zoology": ("Z", PURPLE),
    "Mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
}


def clean_html(text):
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&amp;", "&")
    text = text.replace("&lt;", "<")
    text = text.replace("&gt;", ">")
    text = text.replace("&quot;", '"')
    return text


def parse_announcement(raw):
    """
    Convert the existing Yakeen/NRTS HTML message into structured data.
    The existing planner remains the single source of truth.
    """
    text = clean_html(raw)

    lines = [
        x.strip()
        for x in text.splitlines()
        if x.strip()
    ]

    title = ""
    batch = ""
    date_text = ""
    countdown = ""

    # -------------------------
    # Header / metadata
    # -------------------------
    for line in lines:
        m = re.search(
            r"\b(?:NEET-\d+|AITS-\d+|Rank Booster Test-\d+)\b",
            line,
            re.I,
        )
        if m:
            title = m.group(0)
            continue

        if re.search(r"YAKEEN NEET 2\.0", line, re.I):
            batch = "YAKEEN NEET 2.0"
            continue

        if "Dropper NRTS" in line:
            m = re.search(
                r"Dropper NRTS\\s+(\\d+)\\s*[-•]\\s*2027",
                line,
                re.I,
            )
            if m:
                title = f"PW DROPPER NRTS {m.group(1)} - 2027"
            else:
                title = "PW DROPPER NRTS - 2027"
            continue

        if line.startswith(("📅", "◈")):
            date_text = (
                line
                .replace("📅", "")
                .replace("◈", "")
                .strip()
            )
            continue

        if line.startswith(("⏳", "◷")):
            countdown = (
                line
                .replace("⏳", "")
                .replace("◷", "")
                .strip()
            )
            continue

    if not title:
        title = "UPCOMING NEET TEST"

    if not date_text:
        for line in lines:
            if re.search(
                r"(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),",
                line,
                re.I,
            ):
                date_text = line
                break

    # -------------------------
    # Syllabus
    # -------------------------
    subjects = {
        "Physics": [],
        "Chemistry": [],
        "Botany": [],
        "Zoology": [],
    }

    current = None

    for line in lines:
        # Ignore decorative separators / footer.
        if line.startswith(("╭", "╰")):
            continue

        if (
            "KEEP GOING, KEEP GROWING" in line
            or "Every chapter mastered today" in line
            or line == "to the rank you dream of."
        ):
            continue

        normalized = line.lower().strip()

        # Exact subject heading detection.
        # Examples:
        #   ⚡ PHYSICS
        #   🧪 CHEMISTRY
        #   🌿 BOTANY
        #   🫀 ZOOLOGY
        heading = re.sub(r"^[^a-z]+", "", normalized).strip()

        if heading == "physics" and len(line) < 40:
            current = "Physics"
            continue

        if heading == "chemistry" and len(line) < 40:
            current = "Chemistry"
            continue

        if heading == "botany" and len(line) < 40:
            current = "Botany"
            continue

        if heading == "zoology" and len(line) < 40:
            current = "Zoology"
            continue

        if not current:
            continue

        # Metadata / decorative lines are never chapters.
        if normalized.startswith(("◆", "◇", "◈", "◷", "📅", "⏳")):
            continue

        # Chapter lines are formatted like:
        #   ┊ ◈ Laws of motion
        #   ┊ ◈ Electrochemistry
        # Strip all decorative characters from the beginning.
        chapter = re.sub(
            r"^[^A-Za-z0-9]+",
            "",
            line,
        ).strip()

        if not chapter:
            continue

        # Standalone separator lines such as "┊"
        if chapter in {"", "◈"}:
            continue

        # Remove a remaining leading ◈ if present.
        chapter = re.sub(r"^◈\\s*", "", chapter).strip()

        # Never allow footer/header text into syllabus.
        if (
            chapter.startswith(("📝", "📌", "📅", "⏳", "🎯", "📚"))
            or "KEEP GOING, KEEP GROWING" in chapter
            or "Every chapter mastered today" in chapter
            or chapter == "to the rank you dream of."
        ):
            continue

        if (
            len(chapter) > 2
            and chapter not in subjects[current]
        ):
            subjects[current].append(chapter)

    subjects = {
        subject: chapters
        for subject, chapters in subjects.items()
        if chapters
    }

    return {
        "title": title,
        "batch": batch,
        "date": date_text,
        "countdown": countdown,
        "subjects": subjects,
    }

def wrap(draw, text, fnt, max_width):
    words = text.split()
    lines = []
    current = ""

    for word in words:
        candidate = word if not current else current + " " + word
        box = draw.textbbox((0, 0), candidate, font=fnt)

        if box[2] - box[0] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines


def rounded(draw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(
        box,
        radius=radius,
        fill=fill,
        outline=outline,
        width=width,
    )


def draw_elisha_branding(draw, x, y, size=28, fill=TEAL):
    """
    Render 𓆩𝓔𝓵𝓲𝓼𝓱𝓪𓆪 using the correct font for each Unicode block.
    """

    egyptian_path = Path(EGYPTIAN_FONT)

    math_path = Path(MATH_FONT)

    if egyptian_path.exists():
        egyptian = ImageFont.truetype(
            str(egyptian_path),
            size,
        )
    else:
        egyptian = F(size)

    if math_path.exists():
        script = ImageFont.truetype(
            str(math_path),
            size,
        )
    else:
        script = F(size)

    parts = [
        ("𓆩", egyptian),
        ("𝓔𝓵𝓲𝓼𝓱𝓪", script),
        ("𓆪", egyptian),
    ]

    current_x = x

    for text, fnt in parts:
        draw.text(
            (current_x, y),
            text,
            font=fnt,
            fill=fill,
        )

        bbox = draw.textbbox(
            (current_x, y),
            text,
            font=fnt,
        )

        current_x = bbox[2] + 2

    return current_x


def chapter_quote(chapter):
    key = chapter.strip().casefold()

    for title, quote in QUOTES.items():
        if title.casefold() == key:
            return quote

    return "One chapter mastered today becomes confidence tomorrow."


def draw_header(img, draw, y, data, accent):
    margin = 45
    right = WIDTH - margin
    h = 220

    rounded(
        draw,
        (margin, y, right, y + h),
        30,
        CARD,
    )

    # Accent glow
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)

    gd.ellipse(
        (WIDTH - 300, y - 100, WIDTH + 100, y + 260),
        fill=(*accent, 45),
    )

    glow = glow.filter(ImageFilter.GaussianBlur(50))
    img.alpha_composite(glow)

    # Elisha branding
    draw_elisha_branding(
        draw,
        margin + 30,
        y + 24,
        size=48,
        fill=accent,
    )

    draw.text(
        (margin + 30, y + 70),
        data["title"],
        font=F(48, bold=True),
        fill=WHITE,
    )

    if data.get("batch"):
        draw.text(
            (margin + 30, y + 121),
            data["batch"],
            font=F(23, bold=True),
            fill=WHITE,
        )

    if data["date"]:
        draw.text(
            (margin + 30, y + 153),
            data["date"],
            font=F(27, bold=True),
            fill=WHITE,
        )

    if data["countdown"]:
        badge_font = F(24, bold=True)
        label = data["countdown"].upper()

        bb = draw.textbbox((0, 0), label, font=badge_font)
        bw = bb[2] - bb[0] + 34

        bx = right - bw - 22
        by = y + 24

        rounded(
            draw,
            (bx, by, bx + bw, by + 46),
            23,
            accent,
        )

        draw.text(
            (bx + 17, by + 10),
            label,
            font=badge_font,
            fill=BG,
        )

    return y + h + 24


def draw_subject(draw, y, subject):
    margin = 45
    right = WIDTH - margin

    icon, accent = SUBJECTS.get(
        subject,
        ("•", TEAL),
    )

    rounded(
        draw,
        (margin, y, right, y + 76),
        22,
        CARD2,
    )

    rounded(
        draw,
        (margin, y, margin + 7, y + 76),
        4,
        accent,
    )

    draw.ellipse(
        (margin + 24, y + 16, margin + 58, y + 50),
        fill=accent,
    )

    ib = draw.textbbox(
        (0, 0),
        icon,
        font=F(18, bold=True),
    )

    draw.text(
        (
            margin + 41 - (ib[2] - ib[0]) / 2,
            y + 21,
        ),
        icon,
        font=F(18, bold=True),
        fill=BG,
    )

    draw.text(
        (margin + 78, y + 18),
        subject.upper(),
        font=F(31, bold=True),
        fill=WHITE,
    )

    return y + 94


def draw_chapter(draw, y, chapter, accent):
    margin = 45
    right = WIDTH - margin

    title_font = F(30, bold=True)

    # Chapter cards contain only the chapter name.
    # Chapter-level motivational quotes are intentionally removed.
    box_h = 70

    rounded(
        draw,
        (margin, y, right, y + box_h),
        22,
        CARD,
        outline=BORDER,
        width=1,
    )

    rounded(
        draw,
        (margin, y, margin + 7, y + box_h),
        4,
        accent,
    )

    draw.text(
        (margin + 28, y + 17),
        chapter,
        font=title_font,
        fill=WHITE,
    )

    return y + box_h + 16


def create_elisha_announcement(raw_messages):
    parsed = [
        parse_announcement(x)
        for x in raw_messages
        if x
    ]

    # Height calculation
    dummy = Image.new("RGB", (WIDTH, 100), BG)
    dd = ImageDraw.Draw(dummy)

    height = 45

    for data in parsed:
        height += 244

        for subject, chapters in data["subjects"].items():
            height += 94

            for chapter in chapters:
                # Match the compact chapter card height.
                height += 70 + 16

        height += 30

    height += 70

    img = Image.new(
        "RGBA",
        (WIDTH, height),
        (*BG, 255),
    )

    draw = ImageDraw.Draw(img)

    # subtle background decoration
    for cx, cy, r in [
        (80, 100, 150),
        (WIDTH - 45, 280, 210),
        (70, height - 120, 180),
        (WIDTH - 45, height - 100, 150),
    ]:
        draw.ellipse(
            (cx-r, cy-r, cx+r, cy+r),
            outline=(24, 43, 55, 180),
            width=3,
        )

    y = 45

    accents = [TEAL, PURPLE]

    for index, data in enumerate(parsed):
        accent = accents[index % len(accents)]

        y = draw_header(
            img,
            draw,
            y,
            data,
            accent,
        )

        for subject, chapters in data["subjects"].items():

            _, subject_accent = SUBJECTS.get(
                subject,
                ("•", accent),
            )

            y = draw_subject(
                draw,
                y,
                subject,
            )

            for chapter in chapters:
                y = draw_chapter(
                    draw,
                    y,
                    chapter,
                    subject_accent,
                )

        if index < len(parsed) - 1:
            draw.line(
                (75, y, WIDTH - 75, y),
                fill=BORDER,
                width=2,
            )
            y += 30

    footer_text = "  •  Every chapter mastered today is one step closer to the rank you dream of."

    footer_font = F(26, italic=True)

    footer_bbox = draw.textbbox(
        (0, 0),
        footer_text,
        font=footer_font,
    )

    footer_width = footer_bbox[2] - footer_bbox[0]

    # Approximate branding width for centering.
    branding_width = 280

    footer_x = (
        WIDTH - branding_width - footer_width
    ) // 2

    draw_elisha_branding(
        draw,
        footer_x,
        height - 78,
        size=38,
        fill=TEAL,
    )

    draw.text(
        (
            footer_x + branding_width + 18,
            height - 80,
        ),
        footer_text,
        font=footer_font,
        fill=WHITE,
    )

    # Keep Yakeen and NRTS as separate image files.
    first_title = parsed[0]["title"].upper() if parsed else ""

    if "NRTS" in first_title or "DROPPER" in first_title:
        filename = "elisha_nrts_announcement.png"
    else:
        filename = "elisha_yakeen_announcement.png"

    output = OUTPUT_DIR / filename

    img.convert("RGB").save(
        output,
        "PNG",
        optimize=True,
    )

    return output


async def send_elisha_announcement_photo(
    bot,
    chat_id,
    thread_id,
    raw_messages,
):
    """
    Generate and send the premium Elisha announcement image.

    Keeps the existing function name/API so /yakeen, /rts and /yakeen5
    callers remain unchanged.
    """
    if not raw_messages:
        raise ValueError("No announcement content supplied.")

    if len(raw_messages) != 1:
        raise ValueError(
            "send_elisha_announcement_photo() accepts exactly one announcement."
        )

    output = create_elisha_announcement(raw_messages)

    from telegram import InlineKeyboardButton, InlineKeyboardMarkup

    data = parse_announcement(raw_messages[0])
    title = data["title"].strip()
    is_nrts = "NRTS" in title.upper() or "DROPPER" in title.upper()

    if is_nrts:
        button_text = "『 ✦ UPCOMING NRTS TEST ✦ 』"
        callback_data = "elisha_inert_nrts"
    else:
        button_text = "『 ✦ UPCOMING YAKEEN TEST ✦ 』"
        callback_data = "elisha_inert_yakeen"

    reply_markup = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    button_text,
                    callback_data=callback_data,
                )
            ]
        ]
    )

    with output.open("rb") as photo:
        sent = await bot.send_photo(
            chat_id=chat_id,
            message_thread_id=thread_id,
            photo=photo,
            reply_markup=reply_markup,
        )

    return sent
