"""Best-effort script-aware Unicode font registration for ELISHA PDFs.

Fonts are discovered from the project bundle and common Android/Linux locations.
No single bundled/system font is assumed to cover every Unicode writing system.
"""
from __future__ import annotations

from html import escape
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

ROOT = Path(__file__).resolve().parents[2]
FONT_DIR = ROOT / "assets" / "pdf_fonts"
PROFILE_FONT_DIR = ROOT / "profile_fonts"
DEVANAGARI_FONT = FONT_DIR / "NotoSansDevanagari-Regular.ttf"
FONT_NAME = "ElishaDevanagari"


def register_unicode_fonts() -> bool:
    """Backward-compatible registration used by existing quiz PDF reports."""
    if not DEVANAGARI_FONT.is_file() or DEVANAGARI_FONT.stat().st_size < 10000:
        return False
    if FONT_NAME not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(FONT_NAME, str(DEVANAGARI_FONT)))
    return True


def safe_paragraph_text(value) -> str:
    return escape("" if value is None else str(value))


def paragraph_markup(value) -> str:
    return safe_paragraph_text(value)


def register_pdf_fallback_fonts(root: Path | None = None) -> dict[str, str]:
    """Register available script fonts and return script -> ReportLab font name.

    Android system fonts are preferred when present; bundled project fonts are
    used for Devanagari, mathematical notation, Cherokee and Egyptian symbols.
    Missing scripts gracefully fall back to the default Latin font.
    """
    root = Path(root or ROOT)
    candidates = {
        "default": [
            Path("/system/fonts/NotoSans-Regular.ttf"),
            Path("/system/fonts/Roboto-Regular.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
        ],
        "devanagari": [root / "assets/pdf_fonts/NotoSansDevanagari-Regular.ttf",
                       Path("/system/fonts/NotoSansDevanagari-Regular.ttf")],
        "arabic": [Path("/system/fonts/NotoSansArabic-Regular.ttf"),
                   Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf")],
        "bengali": [Path("/system/fonts/NotoSansBengali-Regular.ttf")],
        "gurmukhi": [Path("/system/fonts/NotoSansGurmukhi-Regular.ttf")],
        "gujarati": [Path("/system/fonts/NotoSansGujarati-Regular.ttf")],
        "tamil": [Path("/system/fonts/NotoSansTamil-Regular.ttf")],
        "telugu": [Path("/system/fonts/NotoSansTelugu-Regular.ttf")],
        "kannada": [Path("/system/fonts/NotoSansKannada-Regular.ttf")],
        "malayalam": [Path("/system/fonts/NotoSansMalayalam-Regular.ttf")],
        "thai": [Path("/system/fonts/NotoSansThai-Regular.ttf")],
        "hebrew": [Path("/system/fonts/NotoSansHebrew-Regular.ttf")],
        "math": [root / "profile_fonts/NotoSansMath-Regular.ttf"],
        "cherokee": [root / "profile_fonts/NotoSansCherokee-Regular.ttf"],
        "egyptian": [root / "profile_fonts/NotoSansEgyptianHieroglyphs-Regular.ttf"],
    }
    registered: dict[str, str] = {}
    for script, paths in candidates.items():
        for path in paths:
            if not path.is_file():
                continue
            name = f"ElishaUnicode_{script}"
            try:
                if name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(name, str(path)))
                    pdfmetrics.registerFontFamily(
                        name, normal=name, bold=name, italic=name, boldItalic=name
                    )
                registered[script] = name
                break
            except Exception as exc:
                print(f"PDF_UNICODE_FONT_SKIP {path}: {type(exc).__name__}: {exc}", flush=True)
    registered.setdefault("default", "Helvetica")
    for script in candidates:
        registered.setdefault(script, registered["default"])
    return registered


def _script_for_char(char: str) -> str:
    code = ord(char)
    if 0x0900 <= code <= 0x097F:
        return "devanagari"
    if 0x0980 <= code <= 0x09FF:
        return "bengali"
    if 0x0A00 <= code <= 0x0A7F:
        return "gurmukhi"
    if 0x0A80 <= code <= 0x0AFF:
        return "gujarati"
    if 0x0B80 <= code <= 0x0BFF:
        return "tamil"
    if 0x0C00 <= code <= 0x0C7F:
        return "telugu"
    if 0x0C80 <= code <= 0x0CFF:
        return "kannada"
    if 0x0D00 <= code <= 0x0D7F:
        return "malayalam"
    if 0x0E00 <= code <= 0x0E7F:
        return "thai"
    if 0x0590 <= code <= 0x05FF:
        return "hebrew"
    if 0x0600 <= code <= 0x08FF or 0xFB50 <= code <= 0xFEFF:
        return "arabic"
    if 0x13A0 <= code <= 0x13FF or 0xAB70 <= code <= 0xABBF:
        return "cherokee"
    if 0x13000 <= code <= 0x1342F:
        return "egyptian"
    if 0x2200 <= code <= 0x22FF or 0x27C0 <= code <= 0x27EF or 0x1D400 <= code <= 0x1D7FF:
        return "math"
    return "default"


def unicode_paragraph_markup(value, fonts: dict[str, str] | None = None) -> str:
    """Escape text and wrap script runs in the best available registered font."""
    fonts = fonts or register_pdf_fallback_fonts()
    text = "" if value is None else str(value)
    pieces: list[str] = []
    run_font = None
    run_chars: list[str] = []

    def flush():
        nonlocal run_font, run_chars
        if not run_chars:
            return
        content = escape("".join(run_chars)).replace("\n", "<br/>")
        if run_font and run_font != fonts.get("default", "Helvetica"):
            pieces.append(f'<font name="{run_font}">{content}</font>')
        else:
            pieces.append(content)
        run_chars = []

    for char in text:
        if char == "\n":
            script = "default"
        else:
            script = _script_for_char(char)
        font = fonts.get(script, fonts.get("default", "Helvetica"))
        if run_font is None:
            run_font = font
        elif font != run_font:
            flush()
            run_font = font
        run_chars.append(char)
    flush()
    return "".join(pieces)
