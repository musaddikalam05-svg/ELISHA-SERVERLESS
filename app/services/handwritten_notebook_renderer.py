"""app/services/handwritten_notebook_renderer.py — HD Crisp Zero-LaTeX-Leak Ruled JEE/NEET Notebook Renderer (v75).

Upgrades in v75:
  - ZERO Raw LaTeX Leakage anywhere on the page:
    * Real drawn vector arrows (\vec a, \vec{c}, \overrightarrow{AB}), unit-vector hats (\hat i, \hat j, \hat k),
      and overbars (\bar x, \overline{AB}) rendered directly above letters!
    * Fixes \Bigl/\Bigr, \sin15°, \neq0, \sqrt3, \in\{1,\dots,10\}, ^{2} (uses (?![A-Za-z]) instead of \b!)
    * Final catch-all sanitizer guarantees ZERO stray backslashes (`\`) ever render on any page.
  - Rich Math Token Rendering inside TITLE, GREEN ANSWER BOX, AND ∴ CONCLUSION (real drawn √, fractions, vectors, powers!)
  - High-Yield Exam Tip / Trap amber highlight pill (`HIGH_YIELD:` / `TRAP:` / `SHORTCUT:`)
  - Clean Multi-Question Support (`---` horizontal divider + per-question green answer box placement!)
  - Subtle bottom-right watermark: "Elisha · 1/N"
"""
from __future__ import annotations

import html
import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
FONT_DIR = ROOT / "app" / "assets" / "fonts"

_HANDWRITING_REGULAR_CANDIDATES = (
    FONT_DIR / "Kalam-Regular.ttf",
    FONT_DIR / "PatrickHand-Regular.ttf",
    FONT_DIR / "Caveat-Regular.ttf",
    Path("/system/fonts/ComingSoon.ttf"),
    FONT_DIR / "Z003-MediumItalic.otf",
    Path("/usr/share/fonts/opentype/urw-base35/Z003-MediumItalic.otf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/GoogleSans-Regular.ttf"),
)

_HANDWRITING_BOLD_CANDIDATES = (
    FONT_DIR / "Kalam-Bold.ttf",
    FONT_DIR / "Kalam-Regular.ttf",
    FONT_DIR / "PatrickHand-Regular.ttf",
    Path("/system/fonts/ComingSoon.ttf"),
    FONT_DIR / "Z003-MediumItalic.otf",
    Path("/usr/share/fonts/opentype/urw-base35/Z003-MediumItalic.otf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/GoogleSans-Regular.ttf"),
)

_MATH_FALLBACK_CANDIDATES = (
    FONT_DIR / "DejaVuSans.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
    Path("/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf"),
    Path("/usr/share/fonts/opentype/urw-base35/NimbusSans-Regular.otf"),
    Path("/system/fonts/Roboto-Regular.ttf"),
)

_MATH_BOLD_CANDIDATES = (
    FONT_DIR / "DejaVuSans-Bold.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"),
    Path("/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf"),
    Path("/system/fonts/Roboto-Bold.ttf"),
)

# Warm ruled notebook palette
PAPER_BG = "#FAF7EE"
RULE_LINE_COLOR = "#CADAF0"
MARGIN_LINE_COLOR = "#E5A5AE"
DIVIDER_LINE_COLOR = "#B8C7DC"

TITLE_INK = "#63237B"
TITLE_HL = "#F6C84C"

GIVEN_INK = "#0E6B7B"
GIVEN_BG = "#CBEFF2"
GIVEN_UL = "#1B8A9C"

CONCEPT_INK = "#6B2B85"
CONCEPT_BG = "#E8DCF7"
CONCEPT_UL = "#8C52B5"

STEP_INK = "#173D87"
STEP_BG = "#CFE4FA"
STEP_UL = "#3668B8"

HIGH_YIELD_INK = "#92400E"
HIGH_YIELD_BG = "#FEF3C7"
HIGH_YIELD_UL = "#D97706"

BODY_INK = "#182854"
BULLET_INK = "#0F6C80"

ANS_INK = "#166E3E"
ANS_BG = "#E7F7ED"
ANS_BORDER = "#2B8A57"

WATERMARK_INK = "#8B97A4"

_SUP_REV = {
    "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
    "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9",
    "⁺": "+", "⁻": "-", "⁼": "=", "⁽": "(", "⁾": ")",
    "ⁿ": "n", "ⁱ": "i", "ʲ": "j", "ᵏ": "k",
}
_SUB_REV = {
    "₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4",
    "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9",
    "₊": "+", "₋": "-", "₌": "=", "₍": "(", "₎": ")",
    "ₐ": "a", "ₑ": "e", "ₒ": "o", "ₓ": "x", "ₕ": "h",
    "ₖ": "k", "ₗ": "l", "ₘ": "m", "ₙ": "n", "ₚ": "p",
    "ₛ": "s", "ₜ": "t",
}

_FORCE_MATH_CHARS = set("ρθαβγδΔλμπΩωφψστυηεζξχΣΠ±×÷≈≠≤≥∞√⇒⇐⇔→←↔∴∵✓✔°·∫∑∂∝∈∉⊂⊆⊃∪∩∅⊥∥∠△∀∃…‖ℝℕℤℚℂ")

# NOTE: Every command uses `(?![A-Za-z])` instead of `\b` so `\neq0`, `\sin15°`, `\sqrt3`, `\pi/12` ALL match!
_LATEX_SYMBOL_SUBS: tuple[tuple[str, str], ...] = (
    (r"\\(?:displaystyle|textstyle|scriptstyle|scriptscriptstyle|limits|nolimits)(?![A-Za-z])", ""),
    (r"\\(?:left|right|middle)(?![A-Za-z])", ""),
    (r"\\(?:big|Big|bigg|Bigg)[lrm]?(?![A-Za-z])", ""),
    (r"\\(?:quad|qquad|enspace|thinspace)(?![A-Za-z])", " "),
    (r"\\[,;:!]", " "),
    (r"\\ ", " "),
    (r"\\\{", "{"),
    (r"\\\}", "}"),
    (r"\\\|", "‖"),
    (r"\\mid(?![A-Za-z])", " | "),
    (r"\\%", "%"),
    (r"\\(?:ldots|cdots|dots|vdots|ddots)(?![A-Za-z])", "…"),
    (r"\\notin(?![A-Za-z])", " ∉ "),
    (r"\\in(?![A-Za-z])", " ∈ "),
    (r"\\subseteq(?![A-Za-z])", " ⊆ "),
    (r"\\subset(?![A-Za-z])", " ⊂ "),
    (r"\\supseteq(?![A-Za-z])", " ⊇ "),
    (r"\\supset(?![A-Za-z])", " ⊃ "),
    (r"\\cup(?![A-Za-z])", " ∪ "),
    (r"\\cap(?![A-Za-z])", " ∩ "),
    (r"\\(?:emptyset|varnothing)(?![A-Za-z])", "∅"),
    (r"\\forall(?![A-Za-z])", "∀"),
    (r"\\exists(?![A-Za-z])", "∃"),
    (r"\\perp(?![A-Za-z])", " ⊥ "),
    (r"\\parallel(?![A-Za-z])", " ∥ "),
    (r"\\angle(?![A-Za-z])", "∠"),
    (r"\\triangle(?![A-Za-z])", "△"),
    (r"\\times(?![A-Za-z])", " × "),
    (r"\\cdot(?![A-Za-z])", " · "),
    (r"\\div(?![A-Za-z])", " ÷ "),
    (r"\\pm(?![A-Za-z])", "±"),
    (r"\\mp(?![A-Za-z])", "∓"),
    (r"\\approx(?![A-Za-z])", " ≈ "),
    (r"\\equiv(?![A-Za-z])", " ≡ "),
    (r"\\cong(?![A-Za-z])", " ≅ "),
    (r"\\sim(?![A-Za-z])", " ~ "),
    (r"\\neq?(?![A-Za-z])", " ≠ "),
    (r"\\leq?(?![A-Za-z])", " ≤ "),
    (r"\\geq?(?![A-Za-z])", " ≥ "),
    (r"\\infty(?![A-Za-z])", "∞"),
    (r"\\(?:Rightarrow|implies)(?![A-Za-z])", " ⇒ "),
    (r"\\Leftarrow(?![A-Za-z])", " ⇐ "),
    (r"\\(?:Leftrightarrow|iff)(?![A-Za-z])", " ⇔ "),
    (r"\\(?:rightarrow|to|longrightarrow)(?![A-Za-z])", " → "),
    (r"\\(?:leftarrow|longleftarrow)(?![A-Za-z])", " ← "),
    (r"\\leftrightarrow(?![A-Za-z])", " ↔ "),
    (r"\\therefore(?![A-Za-z])", "∴ "),
    (r"\\because(?![A-Za-z])", "∵ "),
    (r"\\propto(?![A-Za-z])", " ∝ "),
    (r"\\(?:degree|circ)(?![A-Za-z])", "°"),
    (r"\\partial(?![A-Za-z])", "∂"),
    (r"\\nabla(?![A-Za-z])", "∇"),
    (r"\\sum(?![A-Za-z])", "∑"),
    (r"\\prod(?![A-Za-z])", "∏"),
    (r"\\int(?![A-Za-z])", "∫"),
    (r"\\alpha(?![A-Za-z])", "α"),
    (r"\\beta(?![A-Za-z])", "β"),
    (r"\\gamma(?![A-Za-z])", "γ"),
    (r"\\Gamma(?![A-Za-z])", "Γ"),
    (r"\\delta(?![A-Za-z])", "δ"),
    (r"\\Delta(?![A-Za-z])", "Δ"),
    (r"\\(?:varepsilon|epsilon)(?![A-Za-z])", "ε"),
    (r"\\zeta(?![A-Za-z])", "ζ"),
    (r"\\eta(?![A-Za-z])", "η"),
    (r"\\(?:vartheta|theta)(?![A-Za-z])", "θ"),
    (r"\\Theta(?![A-Za-z])", "Θ"),
    (r"\\kappa(?![A-Za-z])", "κ"),
    (r"\\lambda(?![A-Za-z])", "λ"),
    (r"\\Lambda(?![A-Za-z])", "Λ"),
    (r"\\mu(?![A-Za-z])", "μ"),
    (r"\\nu(?![A-Za-z])", "ν"),
    (r"\\xi(?![A-Za-z])", "ξ"),
    (r"\\pi(?![A-Za-z])", "π"),
    (r"\\Pi(?![A-Za-z])", "Π"),
    (r"\\(?:varrho|rho)(?![A-Za-z])", "ρ"),
    (r"\\sigma(?![A-Za-z])", "σ"),
    (r"\\Sigma(?![A-Za-z])", "Σ"),
    (r"\\tau(?![A-Za-z])", "τ"),
    (r"\\upsilon(?![A-Za-z])", "υ"),
    (r"\\(?:varphi|phi)(?![A-Za-z])", "φ"),
    (r"\\Phi(?![A-Za-z])", "Φ"),
    (r"\\chi(?![A-Za-z])", "χ"),
    (r"\\psi(?![A-Za-z])", "ψ"),
    (r"\\Psi(?![A-Za-z])", "Ψ"),
    (r"\\omega(?![A-Za-z])", "ω"),
    (r"\\Omega(?![A-Za-z])", "Ω"),
)

_BLACKBOARD_MAP = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ"}

_FONT_CACHE: dict[tuple[tuple[str, ...], int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
_GLYPH_SUPPORT_CACHE: dict[tuple[int, str], bool] = {}


def _pick_font(candidates: tuple[Path, ...], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    key = (tuple(str(p) for p in candidates), int(size))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    for p in candidates:
        if p.exists():
            try:
                f = ImageFont.truetype(str(p), size=int(size))
                _FONT_CACHE[key] = f
                return f
            except Exception:
                continue
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def _font_has_char(font: Any, ch: str) -> bool:
    if not ch or ch == " ":
        return True
    if ch in _FORCE_MATH_CHARS:
        return False
    if ord(ch) < 127:
        return True
    key = (id(font), ch)
    if key in _GLYPH_SUPPORT_CACHE:
        return _GLYPH_SUPPORT_CACHE[key]
    try:
        m = font.getmask(ch)
        ok = m.size[0] > 0 and m.size[1] > 0
        if ok:
            try:
                ref = font.getmask("\ufffd")
                if bytes(m) == bytes(ref) and m.size == ref.size:
                    ok = False
            except Exception:
                pass
    except Exception:
        ok = False
    _GLYPH_SUPPORT_CACHE[key] = ok
    return ok


class _FontSet:
    def __init__(self, scale: float = 1.0) -> None:
        s = float(scale)
        self.scale = s
        self.title = _pick_font(_HANDWRITING_BOLD_CANDIDATES, max(32, int(round(50 * s))))
        self.label = _pick_font(_HANDWRITING_BOLD_CANDIDATES, max(26, int(round(37 * s))))
        self.body = _pick_font(_HANDWRITING_REGULAR_CANDIDATES, max(26, int(round(37 * s))))
        self.body_bold = _pick_font(_HANDWRITING_BOLD_CANDIDATES, max(26, int(round(37 * s))))
        self.script = _pick_font(_HANDWRITING_REGULAR_CANDIDATES, max(17, int(round(24 * s))))
        self.frac = _pick_font(_HANDWRITING_REGULAR_CANDIDATES, max(21, int(round(29 * s))))
        self.frac_script = _pick_font(_HANDWRITING_REGULAR_CANDIDATES, max(15, int(round(20 * s))))
        self.math = _pick_font(_MATH_FALLBACK_CANDIDATES, max(22, int(round(31 * s))))
        self.math_bold = _pick_font(_MATH_BOLD_CANDIDATES, max(22, int(round(31 * s))))
        self.math_title = _pick_font(_MATH_BOLD_CANDIDATES, max(28, int(round(42 * s))))
        self.math_script = _pick_font(_MATH_FALLBACK_CANDIDATES, max(15, int(round(21 * s))))
        self.math_frac = _pick_font(_MATH_FALLBACK_CANDIDATES, max(19, int(round(25 * s))))
        self.ans = _pick_font(_HANDWRITING_BOLD_CANDIDATES, max(25, int(round(35 * s))))
        self.ans_sm = _pick_font(_HANDWRITING_BOLD_CANDIDATES, max(22, int(round(29 * s))))
        self.watermark = _pick_font(_HANDWRITING_REGULAR_CANDIDATES, 24)


def _normalize_math_text(raw: str) -> str:
    s = html.unescape(str(raw or ""))
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"</?(?:b|i|u|code|blockquote|strong|em|tg-spoiler)>", "", s, flags=re.IGNORECASE)
    s = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u26FF\u2700-\u27BF\uFE0F\u200D]", "", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = re.sub(r"(?m)^\s*#{1,6}\s*", "", s)
    s = s.replace(r"\{", "\x01").replace(r"\}", "\x02")
    s = s.replace(r"\(", "").replace(r"\)", "")
    s = s.replace(r"\[", "").replace(r"\]", "")
    s = s.replace("$$", "").replace("$", "")

    # Normalize fraction / vector / accent aliases (keep \frac, \sqrt, \vec, \hat, \bar for rich token drawing!)
    s = re.sub(r"\\(?:dfrac|tfrac|cfrac)(?![A-Za-z])", r"\\frac", s)
    s = re.sub(r"\\overrightarrow(?![A-Za-z])", r"\\vec", s)
    s = re.sub(r"\\widehat(?![A-Za-z])", r"\\hat", s)
    s = re.sub(r"\\overline(?![A-Za-z])", r"\\bar", s)

    s = re.sub(
        r"\\mathbb\s*\{([A-Za-z])\}",
        lambda m: _BLACKBOARD_MAP.get(m.group(1).upper(), m.group(1)),
        s,
    )

    for _ in range(3):
        s = re.sub(r"\{\s*\\(?:rm|bf|it|sf|tt|cal)\s+([^{}]+?)\s*\}", r"\1", s)
        s = re.sub(
            r"\\(?:mathrm|text|textrm|textbf|textit|operatorname|mathbf|mathit|mathsf|mathcal|unit|rm|bf|it)\s*\{([^{}]*)\}",
            r"\1",
            s,
        )

    s = re.sub(
        r"\\(sin|cos|tan|cot|sec|csc|arcsin|arccos|arctan|sinh|cosh|tanh|log|ln|exp|lim|max|min|det|deg|arg)(?![A-Za-z])",
        r"\1",
        s,
    )
    s = re.sub(r"\b(sin|cos|tan|cot|sec|csc|log|ln|exp)(\d)", r"\1 \2", s)

    for pat, rep in _LATEX_SYMBOL_SUBS:
        s = re.sub(pat, rep, s)

    s = s.replace("=>", " ⇒ ").replace("->", " → ")

    lines = [re.sub(r"[ \t]{2,}", " ", ln).rstrip() for ln in s.splitlines()]
    return "\n".join(lines)


@dataclass
class _Tok:
    kind: str  # "text", "sup", "sub", "frac", "sqrt", "vec", "hat", "bar"
    val: Any
    val2: Any = None


def _read_braced(s: str, idx: int, *, single_char_default: bool = False) -> tuple[str, int]:
    while idx < len(s) and s[idx] == " ":
        idx += 1
    if idx >= len(s):
        return "", idx
    if s[idx] != "{":
        if single_char_default:
            return s[idx], idx + 1
        m = re.match(r"^[+-]?\d+|^[A-Za-z0-9]", s[idx:])
        if m:
            return m.group(0), idx + len(m.group(0))
        return s[idx], idx + 1
    depth = 0
    start = idx + 1
    i = idx
    while i < len(s):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return s[start:i], i + 1
        i += 1
    return s[start:], len(s)


def _tokenize_inline(expr: str) -> list[_Tok]:
    tokens: list[_Tok] = []
    buf: list[str] = []
    i = 0
    n = len(expr)

    def flush():
        if buf:
            tokens.append(_Tok("text", "".join(buf)))
            buf.clear()

    while i < n:
        if expr.startswith(r"\frac", i) and (i + 5 >= n or not expr[i + 5].isalpha()):
            flush()
            num, j = _read_braced(expr, i + 5)
            den, k = _read_braced(expr, j)
            tokens.append(_Tok("frac", _tokenize_inline(num), _tokenize_inline(den)))
            i = k
            continue

        if expr.startswith(r"\sqrt", i) and (i + 5 >= n or not expr[i + 5].isalpha()):
            flush()
            j = i + 5
            if j < n and expr[j] == "[":
                end_br = expr.find("]", j)
                if end_br != -1:
                    j = end_br + 1
            inner, k = _read_braced(expr, j)
            tokens.append(_Tok("sqrt", _tokenize_inline(inner)))
            i = k
            continue

        if expr.startswith(r"\vec", i) and (i + 4 >= n or not expr[i + 4].isalpha()):
            flush()
            inner, k = _read_braced(expr, i + 4, single_char_default=True)
            tokens.append(_Tok("vec", inner.strip() or "a"))
            i = k
            continue

        if expr.startswith(r"\hat", i) and (i + 4 >= n or not expr[i + 4].isalpha()):
            flush()
            inner, k = _read_braced(expr, i + 4, single_char_default=True)
            tokens.append(_Tok("hat", inner.strip() or "i"))
            i = k
            continue

        if expr.startswith(r"\bar", i) and (i + 4 >= n or not expr[i + 4].isalpha()):
            flush()
            inner, k = _read_braced(expr, i + 4, single_char_default=True)
            tokens.append(_Tok("bar", inner.strip() or "x"))
            i = k
            continue

        # Final ZERO-LEAK catch-all for any unknown LaTeX command `\foo{bar}` or `\foo`!
        if expr[i] == "\\":
            m_cmd = re.match(r"\\([A-Za-z]+)", expr[i:])
            if m_cmd:
                j = i + len(m_cmd.group(0))
                if j < n and expr[j] == "{":
                    inner, k = _read_braced(expr, j)
                    flush()
                    tokens.extend(_tokenize_inline(inner))
                    i = k
                    continue
                cmd_name = m_cmd.group(1)
                if cmd_name not in ("rm", "bf", "it", "sf", "tt", "cal", "bold", "tiny", "small", "large", "Huge", "notag", "nonumber"):
                    buf.append(cmd_name)
                i = j
                continue
            i += 1
            continue

        ch = expr[i]
        if ch == "^" and i + 1 < n:
            flush()
            val, j = _read_braced(expr, i + 1)
            tokens.append(_Tok("sup", val))
            i = j
            continue

        if ch == "_" and i + 1 < n:
            flush()
            val, j = _read_braced(expr, i + 1)
            tokens.append(_Tok("sub", val))
            i = j
            continue

        if ch in _SUP_REV:
            flush()
            run = []
            while i < n and expr[i] in _SUP_REV:
                run.append(_SUP_REV[expr[i]])
                i += 1
            tokens.append(_Tok("sup", "".join(run)))
            continue

        if ch in _SUB_REV:
            flush()
            run = []
            while i < n and expr[i] in _SUB_REV:
                run.append(_SUB_REV[expr[i]])
                i += 1
            tokens.append(_Tok("sub", "".join(run)))
            continue

        if ch == "√" and i + 1 < n and expr[i + 1] == "(":
            depth = 0
            j = i + 1
            while j < n:
                if expr[j] == "(":
                    depth += 1
                elif expr[j] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            if j < n and expr[j] == ")":
                flush()
                inner = expr[i + 2 : j]
                tokens.append(_Tok("sqrt", _tokenize_inline(inner)))
                i = j + 1
                continue

        if ch == '\x01':
            buf.append('{')
        elif ch == '\x02':
            buf.append('}')
        elif ch in ('{', '}'):
            pass
        else:
            buf.append(ch)
        i += 1

    flush()
    return tokens


def _split_runs(text: str, main_font, math_font) -> list[tuple[str, Any]]:
    runs: list[tuple[str, Any]] = []
    cur_chars: list[str] = []
    cur_is_math: bool | None = None
    for ch in text:
        use_math = not _font_has_char(main_font, ch)
        if cur_is_math is None:
            cur_is_math = use_math
            cur_chars.append(ch)
        elif use_math == cur_is_math:
            cur_chars.append(ch)
        else:
            runs.append(("".join(cur_chars), math_font if cur_is_math else main_font))
            cur_chars = [ch]
            cur_is_math = use_math
    if cur_chars:
        runs.append(("".join(cur_chars), math_font if cur_is_math else main_font))
    return runs


def _measure_plain(draw: ImageDraw.ImageDraw, text: str, main_font, math_font) -> tuple[int, int]:
    if not text:
        return 0, 30
    total_w = 0
    max_h = 0
    for seg, fnt in _split_runs(text, main_font, math_font):
        bb = draw.textbbox((0, 0), seg, font=fnt)
        adv = int(round(draw.textlength(seg, font=fnt))) if hasattr(draw, "textlength") else (bb[2] - bb[0])
        total_w += max(adv, bb[2] - bb[0])
        max_h = max(max_h, bb[3] - bb[1])
    return total_w, max(max_h, 24)


def _draw_plain(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, main_font, math_font, fill: str) -> int:
    cur_x = x
    for seg, fnt in _split_runs(text, main_font, math_font):
        y_adj = y + (4 if fnt is math_font and fnt is not main_font else 0)
        draw.text((cur_x, y_adj), seg, font=fnt, fill=fill)
        bb = draw.textbbox((0, 0), seg, font=fnt)
        adv = int(round(draw.textlength(seg, font=fnt))) if hasattr(draw, "textlength") else (bb[2] - bb[0])
        cur_x += max(adv, bb[2] - bb[0])
    return cur_x - x


def _select_token_fonts(fs: _FontSet, *, small: bool = False, style: str = "body"):
    if style == "title":
        return fs.title, fs.math_title, fs.label, fs.math_bold
    if style == "ans":
        return fs.ans, fs.math_bold, fs.script, fs.math_script
    if style == "ans_sm":
        return fs.ans_sm, fs.math_bold, fs.frac_script, fs.math_script
    if small:
        return fs.frac, fs.math_frac, fs.frac_script, fs.math_script
    return fs.body, fs.math, fs.script, fs.math_script


def _measure_tokens(
    draw: ImageDraw.ImageDraw,
    tokens: list[_Tok],
    fs: _FontSet,
    *,
    small: bool = False,
    style: str = "body",
) -> tuple[int, int, int]:
    main_f, math_f, scr_f, mscr_f = _select_token_fonts(fs, small=small, style=style)

    s = fs.scale
    mult = 1.32 if style == "title" else (0.96 if style == "ans" else (0.85 if style == "ans_sm" else 1.0))
    base_asc = int(round((21 if small else 26) * s * mult))
    base_desc = int(round((15 if small else 20) * s * mult))
    total_w = 0
    max_asc = base_asc
    max_desc = base_desc

    for tok in tokens:
        if tok.kind == "text":
            w, _ = _measure_plain(draw, tok.val, main_f, math_f)
            total_w += w
        elif tok.kind in ("vec", "hat", "bar"):
            w, _ = _measure_plain(draw, tok.val, main_f, math_f)
            total_w += max(w + 4, int(round(16 * s * mult)))
            max_asc = max(max_asc, base_asc + int(round(10 * s * mult)))
        elif tok.kind == "sup":
            w, _ = _measure_plain(draw, tok.val, scr_f, mscr_f)
            total_w += w + 2
            max_asc = max(max_asc, base_asc + int(round(10 * s * mult)))
        elif tok.kind == "sub":
            w, _ = _measure_plain(draw, tok.val, scr_f, mscr_f)
            total_w += w + 2
            max_desc = max(max_desc, base_desc + int(round(8 * s * mult)))
        elif tok.kind == "frac":
            nw, na, nd = _measure_tokens(draw, tok.val, fs, small=True)
            dw, da, dd = _measure_tokens(draw, tok.val2, fs, small=True)
            fw = max(nw, dw) + 22
            total_w += fw + 10
            max_asc = max(max_asc, na + nd + 8)
            max_desc = max(max_desc, da + dd + 8)
        elif tok.kind == "sqrt":
            iw, ia, id_ = _measure_tokens(draw, tok.val, fs, small=small, style=style)
            total_w += iw + 24
            max_asc = max(max_asc, ia + 8)
            max_desc = max(max_desc, id_ + 3)

    return total_w, max_asc, max_desc


def _draw_tokens(
    draw: ImageDraw.ImageDraw,
    x: int,
    mid_y: int,
    tokens: list[_Tok],
    fs: _FontSet,
    fill: str,
    *,
    small: bool = False,
    style: str = "body",
) -> int:
    main_f, math_f, scr_f, mscr_f = _select_token_fonts(fs, small=small, style=style)
    s = fs.scale
    mult = 1.32 if style == "title" else (0.96 if style == "ans" else (0.85 if style == "ans_sm" else 1.0))
    text_y = mid_y - int(round((21 if small else 26) * s * mult))

    cur_x = x
    for tok in tokens:
        if tok.kind == "text":
            cur_x += _draw_plain(draw, cur_x, text_y, tok.val, main_f, math_f, fill)

        elif tok.kind == "vec":
            w, _ = _measure_plain(draw, tok.val, main_f, math_f)
            adv = max(w + 4, int(round(16 * s * mult)))
            _draw_plain(draw, cur_x + 2, text_y, tok.val, main_f, math_f, fill)
            ay = text_y + int(round(3 * s * mult))
            ax1 = cur_x + 1
            ax2 = cur_x + adv - 2
            lw = max(2, int(round(2.1 * s * (1.2 if style == "title" else 1.0))))
            draw.line([(ax1, ay), (ax2, ay)], fill=fill, width=lw)
            ah = max(4, int(round(5 * s * mult)))
            draw.line([(ax2 - ah, ay - ah + 1), (ax2, ay), (ax2 - ah, ay + ah - 1)], fill=fill, width=lw)
            cur_x += adv

        elif tok.kind == "hat":
            w, _ = _measure_plain(draw, tok.val, main_f, math_f)
            adv = max(w + 4, int(round(15 * s * mult)))
            _draw_plain(draw, cur_x + 2, text_y, tok.val, main_f, math_f, fill)
            hx = cur_x + adv // 2
            hy = text_y + int(round(1 * s * mult))
            hw = max(5, int(round(6 * s * mult)))
            hh = max(4, int(round(5 * s * mult)))
            lw = max(2, int(round(2.1 * s * (1.2 if style == "title" else 1.0))))
            draw.line([(hx - hw, hy + hh), (hx, hy), (hx + hw, hy + hh)], fill=fill, width=lw)
            cur_x += adv

        elif tok.kind == "bar":
            w, _ = _measure_plain(draw, tok.val, main_f, math_f)
            adv = max(w + 4, int(round(15 * s * mult)))
            _draw_plain(draw, cur_x + 2, text_y, tok.val, main_f, math_f, fill)
            by = text_y + int(round(3 * s * mult))
            lw = max(2, int(round(2.1 * s * (1.2 if style == "title" else 1.0))))
            draw.line([(cur_x + 1, by), (cur_x + adv - 2, by)], fill=fill, width=lw)
            cur_x += adv

        elif tok.kind == "sup":
            cur_x += _draw_plain(draw, cur_x + 1, text_y - int(round(11 * s * mult)), tok.val, scr_f, mscr_f, fill) + 1

        elif tok.kind == "sub":
            cur_x += _draw_plain(draw, cur_x + 1, text_y + int(round((15 if small else 19) * s * mult)), tok.val, scr_f, mscr_f, fill) + 1

        elif tok.kind == "frac":
            nw, na, nd = _measure_tokens(draw, tok.val, fs, small=True)
            dw, da, dd = _measure_tokens(draw, tok.val2, fs, small=True)
            fw = max(nw, dw) + 22
            bar_x1 = cur_x + 4
            bar_x2 = bar_x1 + fw
            draw.line([(bar_x1, mid_y + 1), (bar_x2, mid_y + 1)], fill=fill, width=2)
            num_mid = mid_y - nd - 3
            num_x = bar_x1 + (fw - nw) // 2
            _draw_tokens(draw, num_x, num_mid, tok.val, fs, fill, small=True)
            den_mid = mid_y + da + 6
            den_x = bar_x1 + (fw - dw) // 2
            _draw_tokens(draw, den_x, den_mid, tok.val2, fs, fill, small=True)
            cur_x = bar_x2 + 6

        elif tok.kind == "sqrt":
            iw, ia, id_ = _measure_tokens(draw, tok.val, fs, small=small, style=style)
            top_y = mid_y - ia - 2
            bot_y = mid_y + id_ - 2
            r_x = cur_x + 2
            draw.line(
                [
                    (r_x, mid_y + 2),
                    (r_x + 5, mid_y),
                    (r_x + 9, bot_y),
                    (r_x + 16, top_y),
                    (r_x + 21 + iw, top_y),
                ],
                fill=fill,
                width=2,
            )
            _draw_tokens(draw, r_x + 19, mid_y, tok.val, fs, fill, small=small, style=style)
            cur_x = r_x + 24 + iw

    return cur_x - x


def _split_wrappable_units(tokens: list[_Tok]) -> list[list[_Tok]]:
    units: list[list[_Tok]] = []
    cur: list[_Tok] = []
    for tok in tokens:
        if tok.kind == "text":
            parts = re.split(r"(\s+)", tok.val)
            for part in parts:
                if not part:
                    continue
                if part.isspace():
                    if cur:
                        units.append(cur)
                        cur = []
                    units.append([_Tok("text", " ")])
                else:
                    cur.append(_Tok("text", part))
        elif tok.kind in ("sup", "sub", "vec", "hat", "bar"):
            cur.append(tok)
        else:
            if cur:
                units.append(cur)
                cur = []
            units.append([tok])
    if cur:
        units.append(cur)
    return units


def _wrap_tokens(
    draw: ImageDraw.ImageDraw,
    tokens: list[_Tok],
    fs: _FontSet,
    first_w: int,
    cont_w: int,
    *,
    style: str = "body",
) -> list[list[_Tok]]:
    units = _split_wrappable_units(tokens)
    lines: list[list[_Tok]] = []
    cur_line: list[_Tok] = []
    cur_w = 0
    limit = first_w

    for u in units:
        is_space = len(u) == 1 and u[0].kind == "text" and u[0].val == " "
        if is_space and not cur_line:
            continue
        uw, _, _ = _measure_tokens(draw, u, fs, small=False, style=style)
        if cur_line and cur_w + uw > limit:
            if cur_line and cur_line[-1].kind == "text" and cur_line[-1].val == " ":
                cur_line.pop()
            lines.append(cur_line)
            cur_line = [] if is_space else list(u)
            cur_w = 0 if is_space else uw
            limit = cont_w
        else:
            cur_line.extend(u)
            cur_w += uw

    if cur_line:
        if cur_line[-1].kind == "text" and cur_line[-1].val == " ":
            cur_line.pop()
        if cur_line:
            lines.append(cur_line)
    return lines or [[_Tok("text", "")]]


@dataclass
class _Block:
    kind: str  # "title", "labeled", "line", "bullet", "answer_row", "divider"
    label: str = ""
    style: str = "body"
    text: str = ""
    extra: str = ""


def _parse_structured_solution(raw_text: str) -> list[_Block]:
    cleaned = _normalize_math_text(raw_text)
    lines = [ln.rstrip() for ln in cleaned.splitlines()]

    blocks: list[_Block] = []
    box_answer = ""
    conclusion = ""

    def _flush_answer_row() -> None:
        nonlocal box_answer, conclusion
        if box_answer or conclusion:
            if not box_answer and conclusion:
                box_answer = conclusion
                conclusion = ""
            blocks.append(_Block("answer_row", text=box_answer, extra=conclusion))
            box_answer = ""
            conclusion = ""

    for raw_ln in lines:
        ln = raw_ln.strip()
        if not ln:
            continue

        if re.fullmatch(r"[-_=*—–]{3,}", ln):
            _flush_answer_row()
            if blocks and blocks[-1].kind != "divider":
                blocks.append(_Block("divider"))
            continue

        m = re.match(r"^(?:TITLE|TOPIC|QUESTION\s*\d*)\s*:\s*(.+)$", ln, flags=re.I)
        if m:
            _flush_answer_row()
            blocks.append(_Block("title", text=m.group(1).strip()))
            continue

        m = re.match(r"^(GIVEN)\s*:\s*(.*)$", ln, flags=re.I)
        if m:
            val = m.group(2).strip()
            if val and val.lower() not in ("none", "n/a", "-"):
                blocks.append(_Block("labeled", label="Given", style="given", text=val))
            continue

        m = re.match(r"^(?:TO_FIND|TO\s+FIND)\s*:\s*(.*)$", ln, flags=re.I)
        if m:
            val = m.group(1).strip()
            if val and val.lower() not in ("none", "n/a", "-"):
                blocks.append(_Block("labeled", label="To find", style="concept", text=val))
            continue

        m = re.match(r"^(?:CONCEPT|FORMULA|NCERT\s+POINT|PRINCIPLE|SIMPLE\s+SAMAJH)\s*:\s*(.*)$", ln, flags=re.I)
        if m:
            val = m.group(1).strip()
            if val:
                blocks.append(_Block("labeled", label="Concept", style="concept", text=val))
            continue

        m = re.match(r"^(?:HIGH_YIELD|HIGH\s+YIELD|EXAM_TIP|EXAM\s+TIP|SHORTCUT|TRAP|NEET\s+TRAP|JEE\s+TRAP)\s*:\s*(.*)$", ln, flags=re.I)
        if m:
            val = m.group(1).strip()
            if val:
                blocks.append(_Block("labeled", label="High-Yield", style="high_yield", text=val))
            continue

        m = re.match(r"^(STEP\s*\d+)\s*:\s*(.*)$", ln, flags=re.I)
        if m:
            step_num = re.sub(r"\s+", " ", m.group(1).strip()).title()
            blocks.append(_Block("labeled", label=step_num, style="step", text=m.group(2).strip()))
            continue

        m = re.match(r"^(?:BOX_ANSWER|FINAL\s+ANSWER)\s*:\s*(.+)$", ln, flags=re.I)
        if m:
            if box_answer:
                _flush_answer_row()
            box_answer = m.group(1).strip()
            continue

        m = re.match(r"^(?:CONCLUSION|CORRECT\s+ANSWER)\s*:\s*(.+)$", ln, flags=re.I)
        if m:
            conclusion = m.group(1).strip()
            continue

        m = re.match(r"^(?:NOTE|KEY\s+POINT|TAKEAWAY)\s*:\s*(.+)$", ln, flags=re.I)
        if m:
            blocks.append(_Block("bullet", text=m.group(1).strip()))
            continue

        if ln.startswith(("•", "- ", "* ")):
            blocks.append(_Block("bullet", text=ln.lstrip("•-* ").strip()))
            continue

        blocks.append(_Block("line", text=ln))

    _flush_answer_row()

    if not any(b.kind == "title" for b in blocks):
        blocks.insert(0, _Block("title", text="Verified Step-by-Step Solution"))

    return blocks


def _create_blank_notebook_page(width: int, height: int, rule_step: int, margin_x: int) -> Image.Image:
    img = Image.new("RGB", (width, height), PAPER_BG)
    draw = ImageDraw.Draw(img)

    y = 66
    while y < height - 54:
        draw.line([(0, y), (width, y)], fill=RULE_LINE_COLOR, width=2)
        y += rule_step

    draw.line([(margin_x - 22, 0), (margin_x - 22, height)], fill=MARGIN_LINE_COLOR, width=2)
    return img


def _draw_label_pill(
    draw: ImageDraw.ImageDraw,
    x: int,
    mid_y: int,
    label: str,
    style: str,
    fs: _FontSet,
) -> int:
    if style == "given":
        ink, bg, ul = GIVEN_INK, GIVEN_BG, GIVEN_UL
    elif style == "concept":
        ink, bg, ul = CONCEPT_INK, CONCEPT_BG, CONCEPT_UL
    elif style == "high_yield":
        ink, bg, ul = HIGH_YIELD_INK, HIGH_YIELD_BG, HIGH_YIELD_UL
    else:
        ink, bg, ul = STEP_INK, STEP_BG, STEP_UL

    text_y = mid_y - int(round(26 * fs.scale))
    lw, lh = _measure_plain(draw, label, fs.label, fs.math_bold)
    pad_x = 10
    rect_x1 = x - 4
    rect_x2 = x + lw + pad_x
    rect_y1 = text_y + 4
    rect_y2 = text_y + lh + 13

    draw.rounded_rectangle([(rect_x1, rect_y1), (rect_x2, rect_y2)], radius=7, fill=bg)
    draw.line([(rect_x1 + 2, rect_y2), (rect_x2 - 2, rect_y2)], fill=ul, width=3)
    _draw_plain(draw, x + 2, text_y, label, fs.label, fs.math_bold, ink)

    colon_x = rect_x2 + 4
    cw, _ = _measure_plain(draw, ":", fs.label, fs.math_bold)
    _draw_plain(draw, colon_x, text_y, ":", fs.label, fs.math_bold, ink)
    return (colon_x + cw + 14) - x


@dataclass
class _RenderItem:
    kind: str  # "title", "line", "bullet", "answer_row", "divider"
    height: int
    tokens: list[_Tok] | None = None
    tokens2: list[_Tok] | None = None
    label: str = ""
    style: str = "body"
    indent_x: int = 0
    text: str = ""
    extra: str = ""
    ascent: int = 26
    descent: int = 20
    keep_with_next: bool = False


def _build_render_items(
    blocks: list[_Block],
    draw: ImageDraw.ImageDraw,
    fs: _FontSet,
    content_x: int,
    max_w: int,
    rule_step: int,
) -> list[_RenderItem]:
    items: list[_RenderItem] = []

    for blk in blocks:
        if blk.kind == "divider":
            items.append(_RenderItem(kind="divider", height=max(24, rule_step // 2), indent_x=content_x))
            continue

        if blk.kind == "title":
            toks = _tokenize_inline(blk.text)
            wrapped = _wrap_tokens(draw, toks, fs, first_w=max_w - 8, cont_w=max_w - 8, style="title")
            for ti, line_toks in enumerate(wrapped):
                _, asc, desc = _measure_tokens(draw, line_toks, fs, small=False, style="title")
                th = max(rule_step + 6, asc + desc + 14)
                items.append(
                    _RenderItem(
                        kind="title",
                        height=th,
                        tokens=line_toks,
                        indent_x=content_x,
                        ascent=asc,
                        descent=desc,
                        keep_with_next=(ti == 0),
                    )
                )

        elif blk.kind == "labeled":
            lw, _ = _measure_plain(draw, blk.label, fs.label, fs.math_bold)
            pill_w = lw + 36
            first_w = max(240, max_w - pill_w - 8)
            cont_indent = content_x + 28
            cont_w = max_w - 28
            toks = _tokenize_inline(blk.text)
            wrapped = _wrap_tokens(draw, toks, fs, first_w=first_w, cont_w=cont_w)
            for li, line_toks in enumerate(wrapped):
                _, asc, desc = _measure_tokens(draw, line_toks, fs, small=False)
                raw_h = asc + desc + 16
                h = max(rule_step, int(round(raw_h / (rule_step * 0.5)) * (rule_step * 0.5)))
                items.append(
                    _RenderItem(
                        kind="line",
                        height=h,
                        tokens=line_toks,
                        label=blk.label if li == 0 else "",
                        style=blk.style,
                        indent_x=content_x if li == 0 else cont_indent,
                        ascent=asc,
                        descent=desc,
                        keep_with_next=(li == 0 and len(wrapped) > 1),
                    )
                )

        elif blk.kind == "bullet":
            toks = _tokenize_inline(blk.text)
            bullet_indent = content_x + 28
            wrapped = _wrap_tokens(draw, toks, fs, first_w=max_w - 30, cont_w=max_w - 30)
            for li, line_toks in enumerate(wrapped):
                _, asc, desc = _measure_tokens(draw, line_toks, fs, small=False)
                raw_h = asc + desc + 14
                h = max(rule_step, int(round(raw_h / (rule_step * 0.5)) * (rule_step * 0.5)))
                items.append(
                    _RenderItem(
                        kind="bullet" if li == 0 else "line",
                        height=h,
                        tokens=line_toks,
                        indent_x=bullet_indent,
                        ascent=asc,
                        descent=desc,
                    )
                )

        elif blk.kind == "line":
            toks = _tokenize_inline(blk.text)
            eq_indent = content_x + 28
            wrapped = _wrap_tokens(draw, toks, fs, first_w=max_w - 28, cont_w=max_w - 28)
            for line_toks in wrapped:
                _, asc, desc = _measure_tokens(draw, line_toks, fs, small=False)
                raw_h = asc + desc + 16
                h = max(rule_step, int(round(raw_h / (rule_step * 0.5)) * (rule_step * 0.5)))
                items.append(
                    _RenderItem(
                        kind="line",
                        height=h,
                        tokens=line_toks,
                        indent_x=eq_indent,
                        ascent=asc,
                        descent=desc,
                    )
                )

        elif blk.kind == "answer_row":
            ans_str = f"✓ {blk.text.lstrip('✓✔ ').strip()}"
            ans_toks = _tokenize_inline(ans_str)
            ans_style = "ans"
            aw, a_asc, a_desc = _measure_tokens(draw, ans_toks, fs, style=ans_style)
            if aw + 44 > max_w:
                ans_style = "ans_sm"
                aw, a_asc, a_desc = _measure_tokens(draw, ans_toks, fs, style=ans_style)
            ans_lines = _wrap_tokens(draw, ans_toks, fs, first_w=max_w - 44, cont_w=max_w - 44, style=ans_style)
            box_line_h = max(36, a_asc + a_desc + 12)
            box_h = max(64, len(ans_lines) * box_line_h + 24)
            box_w = min(max_w, max((_measure_tokens(draw, ln, fs, style=ans_style)[0] for ln in ans_lines), default=aw) + 42)

            conc_toks: list[_Tok] | None = None
            conc_lines: list[list[_Tok]] = []
            cw = 0
            c_h = 0
            if blk.extra:
                conc = blk.extra.strip()
                if not conc.startswith("∴"):
                    conc = f"∴ {conc}"
                conc_toks = _tokenize_inline(conc)
                c_style = "ans"
                cw, c_asc, c_desc = _measure_tokens(draw, conc_toks, fs, style=c_style)
                if cw > max_w:
                    c_style = "ans_sm"
                    cw, c_asc, c_desc = _measure_tokens(draw, conc_toks, fs, style=c_style)
                conc_lines = _wrap_tokens(draw, conc_toks, fs, first_w=max_w - 4, cont_w=max_w - 4, style=c_style)
                c_line_h = max(38, c_asc + c_desc + 18)
                c_h = len(conc_lines) * c_line_h

            inline_ok = bool(conc_toks and len(ans_lines) == 1 and len(conc_lines) == 1 and (box_w + 26 + cw <= max_w))
            total_h = (max(box_h, c_h) + 28) if inline_ok else (box_h + (22 + c_h + 16 if conc_toks else 24))
            items.append(
                _RenderItem(
                    kind="answer_row",
                    height=max(rule_step * 2, total_h),
                    tokens=ans_toks,
                    tokens2=conc_toks,
                    text=blk.text,
                    extra=blk.extra,
                    indent_x=content_x,
                )
            )

    return items


def _paginate_items(items: list[_RenderItem], usable_h: int) -> list[list[_RenderItem]]:
    pages: list[list[_RenderItem]] = []
    cur_page: list[_RenderItem] = []
    cur_h = 0

    for idx, it in enumerate(items):
        need_h = it.height
        if it.keep_with_next and idx + 1 < len(items):
            need_h += items[idx + 1].height

        if cur_page and cur_h + need_h > usable_h:
            pages.append(cur_page)
            cur_page = [it]
            cur_h = it.height
        else:
            cur_page.append(it)
            cur_h += it.height

    if cur_page:
        pages.append(cur_page)
    return pages


def render_handwritten_notebook_pages(
    answer_text: str,
    *,
    brand: str = "Elisha",
    max_pages: int = 3,
) -> list[bytes]:
    """Render crisp JEE/NEET solution into 1..max_pages portrait ruled notebook PNG pages (Zero LaTeX Leak)."""
    blocks = _parse_structured_solution(answer_text)

    # Auto-allow up to 4 pages when multiple distinct questions are solved in one image!
    n_answers = sum(1 for b in blocks if b.kind == "answer_row")
    eff_max_pages = max(max_pages, 4 if n_answers >= 2 else max_pages)

    width = 960
    height = 1280
    margin_x = 84
    right_pad = 40
    max_w = width - margin_x - right_pad  # 836px full usable writing width

    chosen_pages: list[list[_RenderItem]] = []
    chosen_fs = _FontSet(1.0)
    chosen_rule = 64

    for scale, rule_step in (
        (1.00, 64),
        (0.94, 60),
        (0.88, 56),
        (0.82, 52),
        (0.76, 48),
        (0.70, 44),
    ):
        fs = _FontSet(scale)
        tmp = Image.new("RGB", (width, 200), PAPER_BG)
        tdraw = ImageDraw.Draw(tmp)
        items = _build_render_items(blocks, tdraw, fs, margin_x, max_w, rule_step)
        usable_h = height - 148
        pages = _paginate_items(items, usable_h)
        chosen_pages, chosen_fs, chosen_rule = pages, fs, rule_step
        if len(pages) <= eff_max_pages:
            break

    if len(chosen_pages) > eff_max_pages:
        last_ans = [it for pg in chosen_pages[eff_max_pages:] for it in pg if it.kind == "answer_row"]
        chosen_pages = chosen_pages[:eff_max_pages]
        if last_ans and not any(it.kind == "answer_row" for it in chosen_pages[-1]):
            if chosen_pages[-1]:
                chosen_pages[-1].pop()
            chosen_pages[-1].append(last_ans[-1])

    total_pages = len(chosen_pages)
    png_pages: list[bytes] = []

    for page_idx, page_items in enumerate(chosen_pages, start=1):
        img = _create_blank_notebook_page(width, height, chosen_rule, margin_x)
        draw = ImageDraw.Draw(img)

        cur_y = 66
        for it in page_items:
            if it.kind == "divider":
                dy = cur_y + it.height // 2
                draw.line([(margin_x, dy), (width - right_pad, dy)], fill=DIVIDER_LINE_COLOR, width=3)
                cur_y += it.height

            elif it.kind == "title":
                toks = it.tokens or [_Tok("text", it.text)]
                tw, asc, desc = _measure_tokens(draw, toks, chosen_fs, style="title")
                mid_y = cur_y + asc + 4
                hl_y = mid_y + desc + 2
                draw.rounded_rectangle(
                    [(it.indent_x - 4, hl_y - 14), (min(width - right_pad, it.indent_x + tw + 10), hl_y + 2)],
                    radius=4,
                    fill=TITLE_HL,
                )
                _draw_tokens(draw, it.indent_x, mid_y, toks, chosen_fs, TITLE_INK, style="title")
                cur_y += it.height

            elif it.kind == "bullet":
                mid_y = cur_y + max(28, it.ascent + 5)
                draw.ellipse(
                    [(margin_x + 4, mid_y - 6), (margin_x + 15, mid_y + 5)],
                    fill=BULLET_INK,
                )
                if it.tokens:
                    _draw_tokens(draw, it.indent_x, mid_y, it.tokens, chosen_fs, BODY_INK)
                cur_y += it.height

            elif it.kind == "line":
                mid_y = cur_y + max(28, it.ascent + 5)
                tx = it.indent_x
                if it.label:
                    pill_w = _draw_label_pill(draw, margin_x, mid_y, it.label, it.style, chosen_fs)
                    tx = margin_x + pill_w
                if it.tokens:
                    _draw_tokens(draw, tx, mid_y, it.tokens, chosen_fs, BODY_INK)
                cur_y += it.height

            elif it.kind == "answer_row":
                row_y = cur_y + 12
                ans_toks = it.tokens or _tokenize_inline(f"✓ {it.text.lstrip('✓✔ ').strip()}")
                ans_style = "ans"
                aw, a_asc, a_desc = _measure_tokens(draw, ans_toks, chosen_fs, style=ans_style)
                if aw + 44 > max_w:
                    ans_style = "ans_sm"
                    aw, a_asc, a_desc = _measure_tokens(draw, ans_toks, chosen_fs, style=ans_style)
                ans_lines = _wrap_tokens(draw, ans_toks, chosen_fs, first_w=max_w - 44, cont_w=max_w - 44, style=ans_style)
                box_line_h = max(36, a_asc + a_desc + 12)
                max_ans_w = max((_measure_tokens(draw, ln, chosen_fs, style=ans_style)[0] for ln in ans_lines), default=aw)
                box_w = min(max_w, max_ans_w + 42)
                box_h = max(62, len(ans_lines) * box_line_h + 20)
                box_x1 = margin_x
                box_x2 = box_x1 + box_w
                box_y1 = row_y
                box_y2 = row_y + box_h
                draw.rounded_rectangle(
                    [(box_x1, box_y1), (box_x2, box_y2)],
                    radius=10,
                    fill=ANS_BG,
                    outline=ANS_BORDER,
                    width=3,
                )
                if len(ans_lines) == 1:
                    ans_mid_y = box_y1 + (box_h - (a_asc + a_desc)) // 2 + a_asc
                    _draw_tokens(draw, box_x1 + 18, ans_mid_y, ans_lines[0], chosen_fs, ANS_INK, style=ans_style)
                else:
                    ay = box_y1 + 12
                    for aln in ans_lines:
                        _, la, ld = _measure_tokens(draw, aln, chosen_fs, style=ans_style)
                        _draw_tokens(draw, box_x1 + 18, ay + la, aln, chosen_fs, ANS_INK, style=ans_style)
                        ay += box_line_h

                if it.tokens2:
                    conc_style = "ans"
                    cw, c_asc, c_desc = _measure_tokens(draw, it.tokens2, chosen_fs, style=conc_style)
                    if cw > max_w:
                        conc_style = "ans_sm"
                        cw, c_asc, c_desc = _measure_tokens(draw, it.tokens2, chosen_fs, style=conc_style)
                    conc_lines = _wrap_tokens(draw, it.tokens2, chosen_fs, first_w=max_w - 4, cont_w=max_w - 4, style=conc_style)

                    if len(ans_lines) == 1 and len(conc_lines) == 1 and (box_x2 + 24 + cw <= width - right_pad):
                        cx = width - right_pad - cw
                        c_mid = box_y1 + (box_h - (c_asc + c_desc)) // 2 + c_asc
                        _draw_tokens(draw, cx, c_mid, conc_lines[0], chosen_fs, ANS_INK, style=conc_style)
                        draw.line([(cx, c_mid + c_desc + 6), (cx + cw, c_mid + c_desc + 6)], fill=ANS_BORDER, width=3)
                    else:
                        cy = box_y2 + 16
                        for cln in conc_lines:
                            lw, la, ld = _measure_tokens(draw, cln, chosen_fs, style=conc_style)
                            c_mid = cy + la
                            _draw_tokens(draw, margin_x, c_mid, cln, chosen_fs, ANS_INK, style=conc_style)
                            draw.line(
                                [(margin_x, c_mid + ld + 6), (min(width - right_pad, margin_x + lw), c_mid + ld + 6)],
                                fill=ANS_BORDER,
                                width=3,
                            )
                            cy += max(38, la + ld + 18)

                cur_y += it.height

        wm_text = f"{brand}  ·  {page_idx}/{total_pages}"
        wm_w, _ = _measure_plain(draw, wm_text, chosen_fs.watermark, chosen_fs.math_script)
        _draw_plain(draw, width - right_pad - wm_w, height - 46, wm_text, chosen_fs.watermark, chosen_fs.math_script, WATERMARK_INK)

        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        png_pages.append(buf.getvalue())

    return png_pages


def render_handwritten_notebook_card(
    answer_text: str,
    *,
    header_badge: str = "ELISHA  •  NEET HANDWRITTEN NOTE",
    footer_note: str = "Elisha",
) -> bytes:
    pages = render_handwritten_notebook_pages(answer_text, brand="Elisha", max_pages=2)
    return pages[0]
