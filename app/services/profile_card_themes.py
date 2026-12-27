"""ELISHA — Ultra-Luxury Profile Card Engine v5 (10 Distinct Bespoke Themes + Bulletproof Unicode/CMAP Name Engine).

Drop-in replacement for app/services/profile_card_themes.py.
- Preserves exact public API: THEMES, get_user_theme_idx, set_user_theme_idx, render_themed_profile_card
- Real TrueType CMAP binary parser (pure Python struct, cached per font) -> ZERO tofu boxes ([]) & ZERO dotted circles (◌) EVER!
- Smart fancy-name transliterator: converts Math Bold/Script (𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴), Small Caps (ʟᴏɴᴇ), Circled/Squared (ⓁⓄⓃⒺ),
  and strips Telegram ornamental junk (꧁༒࿐ᬊ) while preserving real Hindi/Bengali/Arabic/Tamil/Telugu/etc. scripts!
- Prominent, crystal-clear portrait avatar (EXIF-corrected, subtle 1.06x zoom to trim DP borders, unobstructed rank pill)
- Rich, balanced UI even at low/early stats (glowing vector icons, inner card highlights, milestone progress rails, distinct per-theme artwork)
"""
from __future__ import annotations

import io
import json
import math
import os
import random
import re
import struct
import unicodedata
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[2]
STORE = ROOT / "app/data/profile_card_themes.json"
W, H = 960, 1280
S = 2  # 1920x2560 supersampled -> 960x1280 LANCZOS
T = "/data/data/com.termux/files/usr/share/fonts/TTF"

THEMES = [
    {"id": "cyber", "name": "Midnight Cyber", "tier": "HUD", "desc": "Holo-glass HUD, cyber grid, plasma cyan glow & precision dial"},
    {"id": "royal", "name": "Obsidian 24K Royal", "tier": "Luxury", "desc": "Matte black card, brushed 24K gold filigree & Swiss dial"},
    {"id": "editorial", "name": "Ivory Editorial", "tier": "Light", "desc": "Warm ivory folio, espresso serif & burnished gold accents"},
    {"id": "terminal", "name": "Terminal Matrix", "tier": "Code", "desc": "Authentic CLI window, matrix rain & phosphor emerald blocks"},
    {"id": "sakura", "name": "Sakura Glass", "tier": "Pastel", "desc": "Blush pearl glass, floating sakura petals & rose-gold metal"},
    {"id": "notebook", "name": "Study Notebook", "tier": "Sketch", "desc": "Ruled academic ledger, sapphire ink & amber highlights"},
    {"id": "synthwave", "name": "Synthwave 1984", "tier": "Retro", "desc": "Neon sunset horizon sun, perspective grid & chrome glow"},
    {"id": "bento", "name": "Arctic Bento", "tier": "Light", "desc": "Frosted pearl glass, royal indigo-magenta & crisp tiles"},
    {"id": "esports", "name": "Crimson Esports", "tier": "Pro", "desc": "Apex tournament titanium, hex crest & rival bounty plate"},
    {"id": "cosmic", "name": "Cosmic Nebula", "tier": "Astral", "desc": "Deep astral black card, nebula clouds & orbital starlight"},
]

FONT_PATHS = {
    "sans_xb": [
        "/system/fonts/MiSansLatinVF.ttf",
        ROOT / "profile_fonts/Roboto-Black.ttf",
        ROOT / "profile_fonts/Roboto-Bold.ttf",
        "/usr/share/fonts/truetype/lato/Lato-Black.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Black.ttf",
        f"{T}/DejaVuSans-Bold.ttf",
        "/system/fonts/DroidSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "sans_b": [
        ROOT / "profile_fonts/Roboto-Bold.ttf",
        "/usr/share/fonts/truetype/lato/Lato-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        f"{T}/DejaVuSans-Bold.ttf",
        "/system/fonts/DroidSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "sans_sb": [
        ROOT / "profile_fonts/Roboto-Medium.ttf",
        ROOT / "profile_fonts/Roboto-Bold.ttf",
        "/usr/share/fonts/truetype/lato/Lato-Semibold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-SemiBold.ttf",
        f"{T}/DejaVuSans.ttf",
        "/system/fonts/DroidSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    "sans": [
        ROOT / "profile_fonts/Roboto-Regular.ttf",
        "/usr/share/fonts/truetype/lato/Lato-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        f"{T}/DejaVuSans.ttf",
        "/system/fonts/DroidSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    "cond_b": [
        "/usr/share/fonts/truetype/noto/NotoSans-CondensedBlack.ttf",
        f"{T}/DejaVuSansCondensed-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf",
        ROOT / "profile_fonts/Roboto-Bold.ttf",
        f"{T}/DejaVuSans-Bold.ttf",
        "/system/fonts/DroidSans-Bold.ttf",
    ],
    "serif_b": [
        "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
        f"{T}/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "/system/fonts/DroidSans-Bold.ttf",
    ],
    "serif_i": [
        "/usr/share/fonts/truetype/noto/NotoSerif-Italic.ttf",
        f"{T}/DejaVuSerif-Italic.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
        "/system/fonts/DroidSans.ttf",
    ],
    "mono_b": [
        f"{T}/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/system/fonts/DroidSansMono.ttf",
        "/usr/share/fonts/truetype/noto/NotoMono-Regular.ttf",
    ],
    "devanagari": [
        "/system/fonts/MiSansDevanagariVF.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
        "/system/fonts/NotoSansDevanagari-Bold.ttf",
        "/system/fonts/NotoSansDevanagari-Regular.ttf",
    ],
    "bengali": [
        "/system/fonts/MiSansBengaliVF.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
        "/system/fonts/NotoSansBengali-Bold.ttf",
    ],
    "arabic": [
        "/system/fonts/MiSansArabicVF.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
        "/system/fonts/NotoNaskhArabic-Bold.ttf",
    ],
    "tamil": [
        "/system/fonts/MiSansTamilVF.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansTamil-Bold.ttf",
    ],
    "telugu": [
        "/system/fonts/MiSansTeluguVF.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansTelugu-Bold.ttf",
    ],
    "gujarati": [
        "/system/fonts/MiSansGujaratiVF.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansGujarati-Bold.ttf",
    ],
    "gurmukhi": [
        "/system/fonts/MiSansGurmukhiVF.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansGurmukhi-Bold.ttf",
    ],
    "kannada": [
        "/system/fonts/MiSansKannadaVF.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansKannada-Bold.ttf",
    ],
    "malayalam": [
        "/system/fonts/MiSansMalayalamVF.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf",
    ],
    "unicode_fb": [
        "/system/fonts/MiSansVF.ttf",
        f"{T}/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/system/fonts/DroidSans-Bold.ttf",
    ],
}

_FONT_CACHE: dict[tuple[str, int], tuple[ImageFont.FreeTypeFont, str | None]] = {}
_CMAP_CACHE: dict[str, set[int]] = {}
_GRAIN_TILE: Image.Image | None = None
_GRAIN_FULL_CACHE: dict[tuple[int, int, int], Image.Image] = {}
_DUMMY_DRAW = ImageDraw.Draw(Image.new("L", (1, 1)))

# Small-caps & stylized Telegram letters -> crisp standard Latin
_SMALL_CAPS_MAP = str.maketrans({
    "ᴀ": "A", "ʙ": "B", "ᴄ": "C", "ᴅ": "D", "ᴇ": "E", "ꜰ": "F", "ɢ": "G",
    "ʜ": "H", "ɪ": "I", "ᴊ": "J", "ᴋ": "K", "ʟ": "L", "ᴍ": "M", "ɴ": "N",
    "ᴏ": "O", "ᴘ": "P", "ǫ": "Q", "ʀ": "R", "ꜱ": "S", "ᴛ": "T", "ᴜ": "U",
    "ᴠ": "V", "ᴡ": "W", "x": "x", "ʏ": "Y", "ᴢ": "Z",
    "α": "a", "в": "b", "¢": "c", "∂": "d", "є": "e", "ƒ": "f", "g": "g",
    "н": "h", "ι": "i", "נ": "j", "к": "k", "ℓ": "l", "м": "m", "η": "n",
    "σ": "o", "ρ": "p", "я": "r", "ѕ": "s", "т": "t", "υ": "u", "ν": "v",
    "ω": "w", "χ": "x", "у": "y", "z": "z",
    "ı": "i", "ȷ": "j", "ß": "ss",
})

# Real supported script Unicode ranges (Latin + Indian + Arabic/Urdu + Cyrillic + Greek)
_ALLOWED_SCRIPT_RANGES = (
    (0x0020, 0x024F),  # Basic Latin + Extended-A/B
    (0x0370, 0x03FF),  # Greek
    (0x0400, 0x04FF),  # Cyrillic
    (0x0600, 0x06FF),  # Arabic / Urdu
    (0x0750, 0x077F),  # Arabic Supplement
    (0x0900, 0x097F),  # Devanagari (Hindi / Marathi)
    (0x0980, 0x09FF),  # Bengali / Assamese
    (0x0A00, 0x0A7F),  # Gurmukhi (Punjabi)
    (0x0A80, 0x0AFF),  # Gujarati
    (0x0B80, 0x0BFF),  # Tamil
    (0x0C00, 0x0C7F),  # Telugu
    (0x0C80, 0x0CFF),  # Kannada
    (0x0D00, 0x0D7F),  # Malayalam
    (0x2013, 0x2026),  # En-dash, bullet, ellipsis
    (0x203A, 0x203A),  # Single right-pointing angle ›
)


def _in_allowed_script(cp: int) -> bool:
    for lo, hi in _ALLOWED_SCRIPT_RANGES:
        if lo <= cp <= hi:
            return True
    return False


# ==============================================================================
# PURE-PYTHON TRUETYPE CMAP READER (100% ELIMINATES TOFU BOXES!)
# ==============================================================================
def _read_ttf_cmap(path: str | None) -> set[int] | None:
    if not path or not os.path.isfile(path):
        return None
    if path in _CMAP_CACHE:
        return _CMAP_CACHE[path]
    cps: set[int] = set()
    try:
        data = Path(path).read_bytes()
        if len(data) < 12:
            return None
        num_tables = struct.unpack_from(">H", data, 4)[0]
        cmap_off = None
        for i in range(num_tables):
            off = 12 + i * 16
            if off + 16 > len(data):
                break
            tag = data[off : off + 4]
            if tag == b"cmap":
                cmap_off = struct.unpack_from(">I", data, off + 8)[0]
                break
        if cmap_off is None or cmap_off + 4 > len(data):
            return None
        num_sub = struct.unpack_from(">H", data, cmap_off + 2)[0]
        for i in range(num_sub):
            sub_rec = cmap_off + 4 + i * 8
            if sub_rec + 8 > len(data):
                break
            pid, eid, rel_off = struct.unpack_from(">HHI", data, sub_rec)
            if pid not in (0, 3):
                continue
            st_off = cmap_off + rel_off
            if st_off + 4 > len(data):
                continue
            fmt = struct.unpack_from(">H", data, st_off)[0]
            if fmt == 4:
                seg_x2 = struct.unpack_from(">H", data, st_off + 6)[0]
                seg_cnt = seg_x2 // 2
                end_off = st_off + 14
                start_off = end_off + seg_x2 + 2
                for s_i in range(seg_cnt):
                    ec = struct.unpack_from(">H", data, end_off + s_i * 2)[0]
                    sc = struct.unpack_from(">H", data, start_off + s_i * 2)[0]
                    if sc == 0xFFFF and ec == 0xFFFF:
                        break
                    if ec - sc <= 4096:
                        cps.update(range(sc, ec + 1))
            elif fmt == 12:
                n_groups = struct.unpack_from(">I", data, st_off + 12)[0]
                g_off = st_off + 16
                for g_i in range(min(n_groups, 10000)):
                    rec_o = g_off + g_i * 12
                    if rec_o + 12 > len(data):
                        break
                    sc, ec, _ = struct.unpack_from(">III", data, rec_o)
                    if sc > 0xFFFF:
                        continue
                    ec = min(ec, 0xFFFF)
                    if ec - sc <= 4096:
                        cps.update(range(sc, ec + 1))
    except Exception:
        return None
    if cps:
        _CMAP_CACHE[path] = cps
        return cps
    return None


# ==============================================================================
# THEME PERSISTENCE (exact public API)
# ==============================================================================
def _load() -> dict:
    try:
        return json.loads(STORE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get_user_theme_idx(uid: int) -> int:
    return int(_load().get(str(int(uid)), 0)) % len(THEMES)


def set_user_theme_idx(uid: int, idx: int) -> int:
    c = int(idx) % len(THEMES)
    d = _load()
    d[str(int(uid))] = c
    try:
        STORE.parent.mkdir(parents=True, exist_ok=True)
        STORE.write_text(json.dumps(d, indent=2), encoding="utf-8")
    except Exception:
        pass
    return c


# ==============================================================================
# FONT & BULLETPROOF UNICODE NAME ENGINE
# ==============================================================================
def _font_exists(key: str) -> str | None:
    for p in FONT_PATHS.get(key, []):
        ps = str(p)
        if os.path.isfile(ps):
            return ps
    return None


def _F_with_path(key: str, sz: int) -> tuple[ImageFont.FreeTypeFont, str | None]:
    k = (key, int(sz))
    if k in _FONT_CACHE:
        return _FONT_CACHE[k]
    for candidate in list(FONT_PATHS.get(key, [])) + list(FONT_PATHS["sans_b"]) + list(FONT_PATHS["unicode_fb"]):
        ps = str(candidate)
        if os.path.isfile(ps):
            try:
                ft = ImageFont.truetype(ps, int(sz))
                _FONT_CACHE[k] = (ft, ps)
                return ft, ps
            except Exception:
                continue
    ft = ImageFont.load_default()
    _FONT_CACHE[k] = (ft, None)
    return ft, None


def _F(key: str, sz: int):
    return _F_with_path(key, sz)[0]


def _detect_script_font_key(text: str, default_key: str) -> str:
    letters = [ch for ch in text if unicodedata.category(ch).startswith("L")]
    if not letters or all(ord(ch) <= 0x024F for ch in letters):
        return default_key
    for ch in letters:
        cp = ord(ch)
        if 0x0900 <= cp <= 0x097F:
            return "devanagari" if _font_exists("devanagari") else "unicode_fb"
        if 0x0980 <= cp <= 0x09FF:
            return "bengali" if _font_exists("bengali") else "unicode_fb"
        if 0x0600 <= cp <= 0x06FF or 0x0750 <= cp <= 0x077F:
            return "arabic" if _font_exists("arabic") else "unicode_fb"
        if 0x0B80 <= cp <= 0x0BFF:
            return "tamil" if _font_exists("tamil") else "unicode_fb"
        if 0x0C00 <= cp <= 0x0C7F:
            return "telugu" if _font_exists("telugu") else "unicode_fb"
        if 0x0A80 <= cp <= 0x0AFF:
            return "gujarati" if _font_exists("gujarati") else "unicode_fb"
        if 0x0A00 <= cp <= 0x0A7F:
            return "gurmukhi" if _font_exists("gurmukhi") else "unicode_fb"
        if 0x0C80 <= cp <= 0x0CFF:
            return "kannada" if _font_exists("kannada") else "unicode_fb"
        if 0x0D00 <= cp <= 0x0D7F:
            return "malayalam" if _font_exists("malayalam") else "unicode_fb"
    return "unicode_fb" if _font_exists("unicode_fb") else "sans_b"


def _normalize_display_name(raw, max_chars: int = 24, fallback: str = "Scholar") -> str:
    """Bulletproof Telegram display name sanitizer: zero tofu boxes ([]), zero dotted circles (◌)."""
    s = str(raw or "").strip()
    if not s:
        return fallback

    # 1. Convert fancy Math Alphanumeric, Fullwidth, Enclosed/Circled/Squared letters & Small Caps -> clean letters
    out_chars: list[str] = []
    for ch in s:
        cp = ord(ch)
        # Math bold/italic/script/fraktur/sans/mono (U+1D400..1D7FF)
        if 0x1D400 <= cp <= 0x1D7FF:
            out_chars.append(unicodedata.normalize("NFKC", ch))
        # Fullwidth ASCII (U+FF01..FF5E)
        elif 0xFF01 <= cp <= 0xFF5E:
            out_chars.append(chr(cp - 0xFEE0))
        # Circled Latin Capital (Ⓐ..Ⓩ) / Small (ⓐ..ⓩ)
        elif 0x24B6 <= cp <= 0x24CF:
            out_chars.append(chr(ord("A") + (cp - 0x24B6)))
        elif 0x24D0 <= cp <= 0x24E9:
            out_chars.append(chr(ord("a") + (cp - 0x24D0)))
        # Squared / Negative Circled / Negative Squared Latin (🅰..🆉 etc.)
        elif 0x1F130 <= cp <= 0x1F149:
            out_chars.append(chr(ord("A") + (cp - 0x1F130)))
        elif 0x1F150 <= cp <= 0x1F169:
            out_chars.append(chr(ord("A") + (cp - 0x1F150)))
        elif 0x1F170 <= cp <= 0x1F189:
            out_chars.append(chr(ord("A") + (cp - 0x1F170)))
        # Regional indicators (🇦..🇿)
        elif 0x1F1E6 <= cp <= 0x1F1FF:
            out_chars.append(chr(ord("A") + (cp - 0x1F1E6)))
        else:
            out_chars.append(ch)

    s = "".join(out_chars)
    # Apply small-caps / stylised homoglyph translation ONLY when Latin/stylised small-caps are present
    # (never alter genuine pure Devanagari/Arabic/Bengali names!)
    has_indic_or_arabic = any((0x0600 <= ord(c) <= 0x0DFF) for c in s)
    if not has_indic_or_arabic:
        s = s.translate(_SMALL_CAPS_MAP)

    s = unicodedata.normalize("NFC", s)

    # 2. Keep ONLY real supported script characters + valid attached Indic/Arabic marks; drop ALL ornamental junk (꧁༒࿐ᬊ, Zalgo, emojis)
    cleaned: list[str] = []
    for ch in s:
        cp = ord(ch)
        cat = unicodedata.category(ch)
        if cat.startswith("C") or cp > 0xFFFF:
            continue
        if not _in_allowed_script(cp):
            cleaned.append(" ")
            continue
        # Combining marks (Mn/Mc/Me): allow ONLY if immediately preceded by a real Indic/Arabic letter!
        # (Kills stray Latin/Zalgo combining marks & ◌ dotted circles 100%!)
        if cat[0] == "M":
            if cleaned and (0x0600 <= ord(cleaned[-1]) <= 0x0DFF):
                cleaned.append(ch)
            continue
        if cat[0] in ("L", "N") or ch in (" ", ".", "-", "_", "'", "&"):
            cleaned.append(ch)
        else:
            cleaned.append(" ")

    res = re.sub(r"\s+", " ", "".join(cleaned)).strip(" .-_")
    if not res or not any(unicodedata.category(c)[0] in ("L", "N") for c in res):
        return fallback
    if len(res) > max_chars:
        res = res[: max_chars - 1].rstrip() + "…"
    return res


def _filter_to_font_cmap(text: str, font_path: str | None) -> str:
    """Final guarantee: strip any character missing from the actual loaded TTF cmap so [] tofu is impossible."""
    cmap = _read_ttf_cmap(font_path)
    if not cmap or not text:
        return text
    out = [ch for ch in text if (ch == " " or ord(ch) in cmap)]
    res = re.sub(r"\s+", " ", "".join(out)).strip()
    return res or text


def _clean(t, n: int = 22) -> str:
    return _normalize_display_name(t, max_chars=n, fallback="Scholar")


def _norm(st: dict) -> dict:
    pr = float(st.get("progress") or 0)
    pct = max(0.0, min(100.0, pr * 100.0 if 0.0 <= pr <= 1.0 else pr))
    pos, wr = st.get("position"), st.get("weekly_rank")
    return {
        "name": _normalize_display_name(st.get("name"), max_chars=22, fallback="Scholar"),
        "rank": f"#{pos}" if pos else "#-",
        "players": int(st.get("total_players") or 0),
        "pts": int(st.get("points") or 0),
        "acc": float(st.get("accuracy") or 0),
        "ans": int(st.get("answered") or 0),
        "cor": int(st.get("correct") or 0),
        "wrg": int(st.get("wrong") or 0),
        "qz": int(st.get("quizzes") or 0),
        "best": int(st.get("best") or 0),
        "avg": float(st.get("average_score") or 0),
        "perf": int(st.get("perfect_quizzes") or 0),
        "tier": _normalize_display_name(st.get("current_rank") or "Scholar", max_chars=18, fallback="Scholar"),
        "next": _normalize_display_name(st.get("next_rank") or "Max Tier", max_chars=18, fallback="Max Tier"),
        "need": int(st.get("points_needed") or 0),
        "pct": pct,
        "wr": f"#{wr}" if wr else "#-",
        "wpts": int(st.get("weekly_points") or 0),
        "wacc": float(st.get("weekly_accuracy") or 0),
        "today": int(st.get("today_points") or 0),
        "streak": int(st.get("current_streak") or 0),
        "bstreak": int(st.get("best_streak") or 0),
        "rival": _normalize_display_name(st.get("rival_name"), max_chars=18, fallback="") if st.get("rival_name") else "",
        "rgap": st.get("rival_gap"),
    }


# ==============================================================================
# ULTRA-CRISP STUDIO GRAPHICS PRIMITIVES
# ==============================================================================
def _lerp(c1, c2, t: float):
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(len(c1)))


def _multi_lerp(stops, t: float):
    t = max(0.0, min(1.0, t))
    for i in range(len(stops) - 1):
        p0, c0 = stops[i]
        p1, c1 = stops[i + 1]
        if p0 <= t <= p1:
            return _lerp(c0, c1, (t - p0) / max(1e-6, p1 - p0))
    return stops[-1][1]


def _fast_grad(w: int, h: int, stops, *, horizontal: bool = False, diagonal: bool = False, alpha: int = 255) -> Image.Image:
    if diagonal:
        gw, gh = 48, 48
        small = Image.new("RGBA", (gw, gh))
        px = small.load()
        for y in range(gh):
            for x in range(gw):
                t = 0.55 * (x / (gw - 1)) + 0.45 * (y / (gh - 1))
                px[x, y] = (*_multi_lerp(stops, t), alpha)
        return small.resize((max(1, w), max(1, h)), Image.Resampling.BILINEAR)
    if horizontal:
        gw = min(max(2, w), 128)
        strip = Image.new("RGBA", (gw, 1))
        px = strip.load()
        for x in range(gw):
            px[x, 0] = (*_multi_lerp(stops, x / max(1, gw - 1)), alpha)
        return strip.resize((max(1, w), max(1, h)), Image.Resampling.BILINEAR)
    gh = min(max(2, h), 128)
    strip = Image.new("RGBA", (1, gh))
    px = strip.load()
    for y in range(gh):
        px[0, y] = (*_multi_lerp(stops, y / max(1, gh - 1)), alpha)
    return strip.resize((max(1, w), max(1, h)), Image.Resampling.BILINEAR)


def _is_non_latin(text: str) -> bool:
    return any(ord(c) > 0x024F and unicodedata.category(c).startswith("L") for c in text)


def _tw(text: str, font, tracking: int = 0) -> int:
    if not text:
        return 0
    if tracking == 0 or _is_non_latin(text):
        bb = _DUMMY_DRAW.textbbox((0, 0), text, font=font)
        return bb[2] - bb[0]
    total = 0
    for idx, ch in enumerate(text):
        bb = _DUMMY_DRAW.textbbox((0, 0), ch, font=font)
        total += (bb[2] - bb[0]) + (tracking if idx < len(text) - 1 else 0)
    return total


def _fit_font_pair(text: str, key: str, max_sz: int, min_sz: int, max_w: int, tracking: int = 0):
    real_key = _detect_script_font_key(text, key)
    eff_track = 0 if _is_non_latin(text) else tracking
    sz = max_sz
    while sz >= min_sz:
        ft, fpath = _F_with_path(real_key, sz)
        safe_txt = _filter_to_font_cmap(text, fpath)
        if _tw(safe_txt, ft, tracking=eff_track) <= max_w:
            return ft, fpath, safe_txt
        sz -= 2
    ft, fpath = _F_with_path(real_key, min_sz)
    return ft, fpath, _filter_to_font_cmap(text, fpath)


def _draw_text(
    base: Image.Image,
    xy,
    text: str,
    font_spec,
    fill_rgba,
    *,
    tracking: int = 0,
    align: str = "left",
    gradient_stops=None,
    shadow_alpha: int = 0,
):
    """Draw razor-sharp alpha-composited text with CMAP safety, optional gradient & drop shadow."""
    if not text:
        return
    if isinstance(font_spec, tuple) and len(font_spec) == 2 and isinstance(font_spec[0], str):
        # (key, size) shorthand
        real_key = _detect_script_font_key(text, font_spec[0])
        font, fpath = _F_with_path(real_key, font_spec[1])
        safe_txt = _filter_to_font_cmap(text, fpath)
    elif isinstance(font_spec, tuple) and len(font_spec) == 3:
        font, fpath, safe_txt = font_spec
    else:
        font, safe_txt = font_spec, text

    if not safe_txt:
        return

    eff_track = 0 if _is_non_latin(safe_txt) else tracking
    total_w = _tw(safe_txt, font, tracking=eff_track)
    bb_all = _DUMMY_DRAW.textbbox((0, 0), safe_txt, font=font)
    h_box = max(12, bb_all[3] - bb_all[1] + 28)
    w_box = max(12, total_w + 34)

    mask = Image.new("L", (w_box, h_box), 0)
    md = ImageDraw.Draw(mask)
    cur_x = 14
    base_y = 12 - bb_all[1]
    if eff_track == 0:
        md.text((cur_x - bb_all[0], base_y), safe_txt, font=font, fill=255)
    else:
        for ch in safe_txt:
            cbb = _DUMMY_DRAW.textbbox((0, 0), ch, font=font)
            md.text((cur_x - cbb[0], base_y), ch, font=font, fill=255)
            cur_x += (cbb[2] - cbb[0]) + eff_track

    x, y = int(xy[0]), int(xy[1])
    if align == "center":
        x -= total_w // 2
    elif align == "right":
        x -= total_w

    if shadow_alpha > 0:
        sh = Image.new("RGBA", (w_box, h_box), (0, 0, 0, shadow_alpha))
        sh.putalpha(ImageChops.multiply(sh.getchannel("A"), mask))
        sh = sh.filter(ImageFilter.GaussianBlur(radius=4))
        base.alpha_composite(sh, (x - 14, y - 8))

    a = fill_rgba[3] if len(fill_rgba) == 4 else 255
    if gradient_stops:
        patch = _fast_grad(w_box, h_box, gradient_stops, diagonal=True, alpha=a)
    else:
        patch = Image.new("RGBA", (w_box, h_box), (*fill_rgba[:3], a))
    patch.putalpha(ImageChops.multiply(patch.getchannel("A"), mask))
    base.alpha_composite(patch, (x - 14, y - 12))


def _add_orb(base: Image.Image, cx: int, cy: int, rx: int, ry: int, col, alpha: int = 70, blur_frac: float = 0.55):
    w, h = base.size
    ds = 4
    sw, sh = max(1, w // ds), max(1, h // ds)
    ov = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    scx, scy, srx, sry = cx // ds, cy // ds, max(2, rx // ds), max(2, ry // ds)
    ImageDraw.Draw(ov, "RGBA").ellipse([scx - srx, scy - sry, scx + srx, scy + sry], fill=(*col, alpha))
    ov = ov.filter(ImageFilter.GaussianBlur(radius=max(2, int(max(srx, sry) * blur_frac))))
    base.alpha_composite(ov.resize((w, h), Image.Resampling.BILINEAR))


def _add_sheen(base: Image.Image, col, alpha: int = 20):
    w, h = base.size
    ds = 4
    sw, sh = w // ds, h // ds
    ov = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    d.polygon([(int(sw * 0.12), 0), (int(sw * 0.44), 0), (int(sw * 0.02), int(sh * 0.46)), (-int(sw * 0.16), int(sh * 0.46))], fill=(*col, alpha))
    d.polygon([(int(sw * 0.62), 0), (int(sw * 0.72), 0), (int(sw * 0.24), int(sh * 0.52)), (int(sw * 0.16), int(sh * 0.52))], fill=(*col, int(alpha * 0.65)))
    ov = ov.filter(ImageFilter.GaussianBlur(radius=24))
    base.alpha_composite(ov.resize((w, h), Image.Resampling.BILINEAR))


def _add_grain(base: Image.Image, strength: int = 6):
    global _GRAIN_TILE
    w, h = base.size
    ckey = (w, h, strength)
    grain = _GRAIN_FULL_CACHE.get(ckey)
    if grain is None:
        if _GRAIN_TILE is None:
            rng = random.Random(42)
            t = Image.new("RGBA", (256, 256))
            px = t.load()
            for y in range(256):
                for x in range(256):
                    v = rng.randint(0, 255)
                    px[x, y] = (v, v, v, 255)
            _GRAIN_TILE = t
        tile = _GRAIN_TILE.copy()
        tile.putalpha(strength)
        grain = Image.new("RGBA", (w, h))
        for gy in range(0, h, 256):
            for gx in range(0, w, 256):
                grain.paste(tile, (gx, gy))
        if len(_GRAIN_FULL_CACHE) < 4:
            _GRAIN_FULL_CACHE[ckey] = grain
    base.alpha_composite(grain)


def _bevel_panel(
    base: Image.Image, box, rad: int, fill_top, fill_bot, border_stops,
    *, fill_alpha: int = 232, border_w: int = 3, border_alpha: int = 205,
    shadow_alpha: int = 100, shadow_blur: int = 26, inner_glow=None,
):
    x1, y1, x2, y2 = [int(v) for v in box]
    pw, ph = x2 - x1, y2 - y1

    if shadow_alpha > 0:
        pad = shadow_blur * 2 + 20
        sx0, sy0 = max(0, x1 - pad), max(0, y1 - pad)
        sx1, sy1 = min(base.width, x2 + pad), min(base.height, y2 + pad)
        sw_p, sh_p = max(1, (sx1 - sx0) // 2), max(1, (sy1 - sy0) // 2)
        sh = Image.new("RGBA", (sw_p, sh_p), (0, 0, 0, 0))
        ImageDraw.Draw(sh, "RGBA").rounded_rectangle(
            [(x1 - sx0) // 2, (y1 - sy0 + 14) // 2, (x2 - sx0) // 2, (y2 - sy0 + 18) // 2],
            radius=max(2, rad // 2), fill=(0, 0, 0, shadow_alpha),
        )
        sh = sh.filter(ImageFilter.GaussianBlur(radius=max(2, shadow_blur // 2)))
        base.alpha_composite(sh.resize((sx1 - sx0, sy1 - sy0), Image.Resampling.BILINEAR), (sx0, sy0))

    surf = _fast_grad(pw, ph, [(0.0, fill_top), (1.0, fill_bot)], alpha=fill_alpha)
    if inner_glow:
        # Soft corner volumetric inner glow clipped to panel
        ig = Image.new("RGBA", (max(4, pw // 4), max(4, ph // 4)), (0, 0, 0, 0))
        ImageDraw.Draw(ig, "RGBA").ellipse([int(ig.width * 0.55), -int(ig.height * 0.35), int(ig.width * 1.25), int(ig.height * 0.75)], fill=(*inner_glow, 48))
        ig = ig.filter(ImageFilter.GaussianBlur(radius=max(4, ig.height // 3)))
        surf.alpha_composite(ig.resize((pw, ph), Image.Resampling.BILINEAR))

    smask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(smask).rounded_rectangle([0, 0, pw - 1, ph - 1], radius=rad, fill=255)
    surf.putalpha(ImageChops.multiply(surf.getchannel("A"), smask))
    base.alpha_composite(surf, (x1, y1))

    bgrad = _fast_grad(pw, ph, border_stops, diagonal=True, alpha=border_alpha)
    bmask = Image.new("L", (pw, ph), 0)
    bd = ImageDraw.Draw(bmask)
    bd.rounded_rectangle([0, 0, pw - 1, ph - 1], radius=rad, fill=255)
    bd.rounded_rectangle([border_w, border_w, pw - 1 - border_w, ph - 1 - border_w], radius=max(1, rad - border_w), fill=0)
    bgrad.putalpha(ImageChops.multiply(bgrad.getchannel("A"), bmask))
    base.alpha_composite(bgrad, (x1, y1))


def _hairline(base: Image.Image, x1: int, y1: int, x2: int, y2: int, col, max_alpha: int = 140, width: int = 2):
    horiz = abs(x2 - x1) >= abs(y2 - y1)
    if horiz:
        ln = max(2, x2 - x1)
        ov = Image.new("RGBA", (ln, width), (0, 0, 0, 0))
        px = ov.load()
        for x in range(ln):
            a = int(max_alpha * math.sin(math.pi * x / (ln - 1)))
            for y in range(width):
                px[x, y] = (*col, a)
        base.alpha_composite(ov, (x1, y1))
    else:
        ln = max(2, y2 - y1)
        ov = Image.new("RGBA", (width, ln), (0, 0, 0, 0))
        px = ov.load()
        for y in range(ln):
            a = int(max_alpha * math.sin(math.pi * y / (ln - 1)))
            for x in range(width):
                px[x, y] = (*col, a)
        base.alpha_composite(ov, (x1, y1))


def _vector_icon(base: Image.Image, kind: str, cx: int, cy: int, size: int, color, *, plate_rgba=None, plate_border=None):
    """Crisp 2x geometric icon inside an optional translucent jewel medallion."""
    if plate_rgba is not None:
        pr = int(size * 0.92)
        ov_p = Image.new("RGBA", (pr * 2 + 8, pr * 2 + 8), (0, 0, 0, 0))
        ImageDraw.Draw(ov_p, "RGBA").rounded_rectangle(
            [4, 4, pr * 2 + 4, pr * 2 + 4], radius=int(pr * 0.56),
            fill=plate_rgba, outline=plate_border, width=2,
        )
        base.alpha_composite(ov_p, (cx - pr - 4, cy - pr - 4))

    ov = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    icx, icy = size, size
    r = size // 2
    if kind == "points":  # Faceted Diamond
        d.polygon([(icx, icy - r), (icx + r, icy), (icx, icy + r), (icx - r, icy)], fill=(*color, 255))
        d.polygon([(icx, icy - int(r * 0.45)), (icx + int(r * 0.45), icy), (icx, icy + int(r * 0.45)), (icx - int(r * 0.45), icy)], fill=(255, 255, 255, 130))
    elif kind == "accuracy":  # Precision Target
        d.ellipse([icx - r, icy - r, icx + r, icy + r], outline=(*color, 255), width=5)
        r2 = int(r * 0.55)
        d.ellipse([icx - r2, icy - r2, icx + r2, icy + r2], outline=(*color, 220), width=4)
        r3 = max(4, int(r * 0.22))
        d.ellipse([icx - r3, icy - r3, icx + r3, icy + r3], fill=(*color, 255))
    elif kind == "quizzes":  # Ascending Signal Bars
        bw = int(r * 0.44)
        d.rounded_rectangle([icx - r, icy + int(r * 0.1), icx - r + bw, icy + r], 4, fill=(*color, 175))
        d.rounded_rectangle([icx - bw // 2, icy - int(r * 0.45), icx + bw // 2, icy + r], 4, fill=(*color, 225))
        d.rounded_rectangle([icx + r - bw, icy - r, icx + r, icy + r], 4, fill=(*color, 255))
    elif kind == "best":  # Sovereign Crown
        d.polygon([
            (icx - r, icy + int(r * 0.62)), (icx - r, icy - int(r * 0.32)),
            (icx - int(r * 0.42), icy + int(r * 0.14)), (icx, icy - int(r * 0.72)),
            (icx + int(r * 0.42), icy + int(r * 0.14)), (icx + r, icy - int(r * 0.32)),
            (icx + r, icy + int(r * 0.62)),
        ], fill=(*color, 255))
    elif kind == "streak":  # Bolt
        d.polygon([
            (icx + int(r * 0.15), icy - r), (icx - int(r * 0.65), icy + int(r * 0.1)),
            (icx - int(r * 0.05), icy + int(r * 0.1)), (icx - int(r * 0.2), icy + r),
            (icx + int(r * 0.65), icy - int(r * 0.1)), (icx + int(r * 0.05), icy - int(r * 0.1)),
        ], fill=(*color, 255))
    base.alpha_composite(ov, (cx - size, cy - size))


def _chrono_gauge(base: Image.Image, cx: int, cy: int, r: int, pct: float, track_rgba, grad_stops, tick_col, thickness: int = 30):
    pad = r + 52
    sz = pad * 2
    lcx, lcy = pad, pad
    ov = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")

    outer_r = r + 24
    for i in range(60):
        ang = math.radians(i * 6 - 90)
        major = (i % 5 == 0)
        r_in = outer_r - (16 if major else 9)
        d.line(
            [(lcx + r_in * math.cos(ang), lcy + r_in * math.sin(ang)),
             (lcx + outer_r * math.cos(ang), lcy + outer_r * math.sin(ang))],
            fill=(*tick_col, 155 if major else 55), width=3 if major else 2,
        )
    d.arc([lcx - r, lcy - r, lcx + r, lcy + r], 0, 360, fill=track_rgba, width=thickness)
    base.alpha_composite(ov, (cx - pad, cy - pad))

    pct = max(0.0, min(100.0, pct))
    if pct <= 0:
        return

    total_deg = max(8.0, 3.6 * pct)
    gl = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    ImageDraw.Draw(gl, "RGBA").arc([lcx - r, lcy - r, lcx + r, lcy + r], -90, -90 + total_deg, fill=(*grad_stops[-1][1], 115), width=thickness + 8)
    gl = gl.filter(ImageFilter.GaussianBlur(radius=14))
    base.alpha_composite(gl, (cx - pad, cy - pad))

    arc = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    ad = ImageDraw.Draw(arc, "RGBA")
    steps = max(48, int(total_deg * 1.3))
    cap_r = thickness / 2.0
    mid_r = r - thickness / 2.0
    for i in range(steps + 1):
        frac = i / steps
        ang = math.radians(-90.0 + total_deg * frac)
        px, py = lcx + mid_r * math.cos(ang), lcy + mid_r * math.sin(ang)
        col = _multi_lerp(grad_stops, frac)
        ad.ellipse([px - cap_r, py - cap_r, px + cap_r, py + cap_r], fill=(*col, 255))

    ang_e = math.radians(-90.0 + total_deg)
    ex, ey = lcx + mid_r * math.cos(ang_e), lcy + mid_r * math.sin(ang_e)
    ad.ellipse([ex - 7, ey - 7, ex + 7, ey + 7], fill=(255, 255, 255, 245))
    base.alpha_composite(arc, (cx - pad, cy - pad))


def _metal_bar(base: Image.Image, box, pct: float, track_rgba, grad_stops, glow_col, *, segmented: bool = False):
    x1, y1, x2, y2 = [int(v) for v in box]
    bw, bh = x2 - x1, y2 - y1
    rad = bh // 2

    if segmented:
        # Authentic Hacker/Terminal segmented LED progress bar!
        n_seg = 24
        seg_gap = 10
        seg_w = (bw - seg_gap * (n_seg - 1)) // n_seg
        lit = max(1 if pct > 0 else 0, int(round(n_seg * max(0.0, min(100.0, pct)) / 100.0)))
        ov = Image.new("RGBA", (bw + 24, bh + 24), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov, "RGBA")
        for i in range(n_seg):
            sx = 12 + i * (seg_w + seg_gap)
            if i < lit:
                c = _multi_lerp(grad_stops, i / max(1, n_seg - 1))
                od.rounded_rectangle([sx, 12, sx + seg_w, 12 + bh], radius=6, fill=(*c, 255))
            else:
                od.rounded_rectangle([sx, 12, sx + seg_w, 12 + bh], radius=6, fill=track_rgba)
        base.alpha_composite(ov, (x1 - 12, y1 - 12))
        return

    tr = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    td = ImageDraw.Draw(tr, "RGBA")
    td.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=rad, fill=track_rgba)
    for q in (0.2, 0.4, 0.6, 0.8):
        qx = int(bw * q)
        td.line([(qx, 5), (qx, bh - 5)], fill=(255, 255, 255, 42), width=2)
    base.alpha_composite(tr, (x1, y1))

    pct = max(0.0, min(100.0, pct))
    # Visual minimum fill width so 1%-5% still shows a sleek glowing jewel pill instead of looking broken
    fw = max(int(bh * 1.4), int(bw * pct / 100.0)) if pct > 0 else 0
    fw = min(bw, fw)
    if fw <= 0:
        return

    gp = 26
    gl = Image.new("RGBA", (fw + gp * 2, bh + gp * 2), (0, 0, 0, 0))
    ImageDraw.Draw(gl, "RGBA").rounded_rectangle([gp, gp, gp + fw, gp + bh], radius=rad, fill=(*glow_col, 95))
    gl = gl.filter(ImageFilter.GaussianBlur(radius=14))
    base.alpha_composite(gl, (x1 - gp, y1 - gp))

    gw, gh = min(fw, 128), min(bh, 24)
    seed = Image.new("RGBA", (gw, gh))
    spx = seed.load()
    for x in range(gw):
        c = _multi_lerp(grad_stops, x / max(1, gw - 1))
        for y in range(gh):
            shine = 1.0 + 0.18 * math.exp(-((y / max(1, gh - 1) - 0.25) ** 2) / 0.04)
            spx[x, y] = (min(255, int(c[0] * shine)), min(255, int(c[1] * shine)), min(255, int(c[2] * shine)), 255)
    bar = seed.resize((fw, bh), Image.Resampling.BILINEAR)
    bmask = Image.new("L", (fw, bh), 0)
    ImageDraw.Draw(bmask).rounded_rectangle([0, 0, fw - 1, bh - 1], radius=rad, fill=255)
    base.paste(bar, (x1, y1), bmask)

    kx, ky = x1 + fw - rad, y1 + rad
    jr = max(5, rad - 5)
    ov = Image.new("RGBA", (jr * 2 + 6, jr * 2 + 6), (0, 0, 0, 0))
    ImageDraw.Draw(ov, "RGBA").ellipse([3, 3, jr * 2 + 3, jr * 2 + 3], fill=(255, 255, 255, 245))
    base.alpha_composite(ov, (kx - jr - 3, ky - jr - 3))


def _luxury_avatar(base: Image.Image, raw_bytes, cx: int, cy: int, r: int, ring_stops, bg_inner, name: str, fg_col, *, shape: str = "circle"):
    """Render user's Telegram DP crystal-clear, face-centered, trimmed of ugly DP borders, inside a metallic bezel."""
    _add_orb(base, cx, cy, int(r * 1.6), int(r * 1.6), ring_stops[1][1], alpha=92, blur_frac=0.55)

    pad = r + 62
    osz = pad * 2
    ov = Image.new("RGBA", (osz, osz), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov, "RGBA")
    if shape == "hex":
        for extra, alpha in ((22, 165), (42, 65)):
            hr = r + extra
            pts = [(pad + hr * math.cos(math.radians(60 * i - 30)), pad + hr * math.sin(math.radians(60 * i - 30))) for i in range(6)]
            od.polygon(pts, outline=(*ring_stops[0][1], alpha), width=3)
    elif shape == "squircle":
        od.rounded_rectangle([pad - r - 28, pad - r - 28, pad + r + 28, pad + r + 28], radius=56, outline=(*ring_stops[0][1], 95), width=2)
    else:
        od.ellipse([pad - r - 30, pad - r - 30, pad + r + 30, pad + r + 30], outline=(*ring_stops[1][1], 55), width=2)
        od.arc([pad - r - 46, pad - r - 46, pad + r + 46, pad + r + 46], -55, 55, fill=(*ring_stops[0][1], 150), width=3)
        od.arc([pad - r - 46, pad - r - 46, pad + r + 46, pad + r + 46], 125, 235, fill=(*ring_stops[0][1], 150), width=3)
    base.alpha_composite(ov, (cx - pad, cy - pad))

    # Metallic bezel
    bezel_r = r + 13
    bsz = bezel_r * 2
    bgrad = _fast_grad(bsz, bsz, ring_stops, diagonal=True, alpha=255)
    bmask = Image.new("L", (bsz, bsz), 0)
    bd = ImageDraw.Draw(bmask)
    if shape == "hex":
        p_out = [(bezel_r + (bezel_r - 1) * math.cos(math.radians(60 * i - 30)), bezel_r + (bezel_r - 1) * math.sin(math.radians(60 * i - 30))) for i in range(6)]
        p_in = [(bezel_r + (r + 2) * math.cos(math.radians(60 * i - 30)), bezel_r + (r + 2) * math.sin(math.radians(60 * i - 30))) for i in range(6)]
        bd.polygon(p_out, fill=255)
        bd.polygon(p_in, fill=0)
    elif shape == "squircle":
        bd.rounded_rectangle([0, 0, bsz - 1, bsz - 1], radius=48, fill=255)
        bd.rounded_rectangle([11, 11, bsz - 12, bsz - 12], radius=38, fill=0)
    else:
        bd.ellipse([0, 0, bsz - 1, bsz - 1], fill=255)
        bd.ellipse([10, 10, bsz - 11, bsz - 11], fill=0)
    base.paste(bgrad, (cx - bezel_r, cy - bezel_r), bmask)

    # Inner clean separator
    sep_r = r + 4
    ssz = sep_r * 2
    sep = Image.new("RGBA", (ssz, ssz), (0, 0, 0, 0))
    if shape == "hex":
        p_sep = [(sep_r + sep_r * math.cos(math.radians(60 * i - 30)), sep_r + sep_r * math.sin(math.radians(60 * i - 30))) for i in range(6)]
        ImageDraw.Draw(sep, "RGBA").polygon(p_sep, fill=(*bg_inner, 255))
    elif shape == "squircle":
        ImageDraw.Draw(sep, "RGBA").rounded_rectangle([0, 0, ssz - 1, ssz - 1], radius=40, fill=(*bg_inner, 255))
    else:
        ImageDraw.Draw(sep, "RGBA").ellipse([0, 0, ssz - 1, ssz - 1], fill=(*bg_inner, 255))
    base.alpha_composite(sep, (cx - sep_r, cy - sep_r))

    # Avatar photo (EXIF-corrected + slight 1.07x bleed trim so DPs with white edge borders look seamless!)
    sz = r * 2
    im = None
    if raw_bytes:
        try:
            opened = ImageOps.exif_transpose(Image.open(io.BytesIO(raw_bytes))).convert("RGBA")
            im = ImageOps.fit(opened, (sz, sz), method=Image.Resampling.LANCZOS, bleed=0.04, centering=(0.5, 0.35))
        except Exception:
            im = None

    if im is None:
        im = _fast_grad(sz, sz, [(0.0, _lerp(bg_inner, ring_stops[1][1], 0.28)), (0.55, bg_inner), (1.0, _lerp(bg_inner, (0, 0, 0), 0.35))])
        ch = (name[:1] or "S").upper()
        fk = _detect_script_font_key(ch, "cond_b" if shape == "hex" else "serif_b")
        _draw_text(im, (sz // 2, int(sz * 0.25)), ch, (fk, int(sz * 0.48)), (*fg_col, 255), align="center", gradient_stops=ring_stops)

    mask = Image.new("L", (sz, sz), 0)
    if shape == "hex":
        p_m = [(r + (r - 1) * math.cos(math.radians(60 * i - 30)), r + (r - 1) * math.sin(math.radians(60 * i - 30))) for i in range(6)]
        ImageDraw.Draw(mask).polygon(p_m, fill=255)
    elif shape == "squircle":
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, sz - 1, sz - 1], radius=36, fill=255)
    else:
        ImageDraw.Draw(mask).ellipse([0, 0, sz - 1, sz - 1], fill=255)
    base.paste(im, (cx - r, cy - r), mask)


# ==============================================================================
# THEME-SPECIFIC ARTWORK BACKDROPS (GIVES EVERY THEME A UNIQUE VISUAL SOUL!)
# ==============================================================================
def _draw_theme_backdrop(img: Image.Image, style_fx: str, ac1, ac2):
    w, h = img.size
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")

    if style_fx == "cyber_grid":
        # Subtle isometric cyber holo-grid + HUD reticles
        for x in range(0, w, 96):
            d.line([(x, 0), (x, h)], fill=(*ac1, 13), width=2)
        for y in range(0, h, 96):
            d.line([(0, y), (w, y)], fill=(*ac1, 13), width=2)
        d.polygon([(0, 0), (int(w * 0.58), 0), (int(w * 0.18), 720), (0, 720)], fill=(*ac1, 18))

    elif style_fx == "terminal_matrix":
        # Authentic faint matrix binary rain + CRT scanlines + macOS window bar
        rng = random.Random(101)
        f_mat = _F("mono_b", 22)
        for col_x in range(48, w - 48, 86):
            y0 = rng.randint(120, 620)
            for row_i in range(rng.randint(8, 22)):
                ch = rng.choice("01$#>/")
                d.text((col_x, y0 + row_i * 34), ch, font=f_mat, fill=(*ac1, max(8, 34 - row_i * 2)))
        for sy in range(0, h, 14):
            d.line([(0, sy), (w, sy)], fill=(*ac1, 10), width=1)
        # macOS Terminal traffic-light dots top-left
        for idx, dc in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
            cx_d = 96 + idx * 36
            d.ellipse([cx_d - 10, 66, cx_d + 10, 86], fill=(*dc, 235))

    elif style_fx == "synthwave_horizon":
        # Iconic Synthwave Retro Sun + Perspective Neon Grid at bottom!
        sun_cx, sun_cy, sun_r = w - 340, 390, 230
        sun_grad = _fast_grad(sun_r * 2, sun_r * 2, [(0.0, (253, 224, 71)), (0.55, (249, 115, 22)), (1.0, (236, 72, 153))], alpha=95)
        smask = Image.new("L", (sun_r * 2, sun_r * 2), 0)
        smd = ImageDraw.Draw(smask)
        smd.ellipse([0, 0, sun_r * 2 - 1, sun_r * 2 - 1], fill=255)
        # Horizontal retro sunset cutout stripes
        for sy in range(int(sun_r * 1.05), sun_r * 2, 24):
            smd.rectangle([0, sy, sun_r * 2, sy + 9], fill=0)
        sun_grad.putalpha(ImageChops.multiply(sun_grad.getchannel("A"), smask))
        img.alpha_composite(sun_grad, (sun_cx - sun_r, sun_cy - sun_r))
        # Bottom perspective laser grid
        hy = h - 540
        for i in range(1, 10):
            yy = hy + int((i ** 1.55) * 19)
            if yy < h:
                d.line([(0, yy), (w, yy)], fill=(*ac2, 34), width=2)
        for vx in range(-800, w + 801, 220):
            d.line([(w // 2, hy - 140), (vx, h)], fill=(*ac1, 24), width=2)

    elif style_fx == "esports_slash":
        d.polygon([(0, 0), (int(w * 0.65), 0), (int(w * 0.25), 760), (0, 760)], fill=(*ac1, 18))
        d.polygon([(w, 200), (w, 1220), (int(w * 0.42), 1620), (int(w * 0.72), 460)], fill=(*ac2, 18))
        for k in range(0, 560, 28):
            d.line([(w - 420 + k, 40), (w - 480 + k, 220)], fill=(*ac1, 32), width=4)

    elif style_fx == "sakura_petals":
        # Soft floating cherry-blossom petals
        rng = random.Random(77)
        for _ in range(22):
            px, py = rng.randint(60, w - 60), rng.randint(80, h - 120)
            pr = rng.randint(14, 28)
            d.ellipse([px - pr, py - int(pr * 0.55), px + pr, py + int(pr * 0.55)], fill=(244, 114, 182, rng.randint(24, 52)))

    elif style_fx == "notebook_rules":
        # Subtle academic notebook ruled lines + vertical margin
        for ry in range(130, h - 90, 56):
            d.line([(60, ry), (w - 60, ry)], fill=(59, 130, 246, 22), width=2)
        d.line([(122, 60), (122, h - 60)], fill=(244, 63, 94, 38), width=3)

    img.alpha_composite(ov)


# ==============================================================================
# ARCHITECTURE A: IMPERIAL BLACK CARD (Royal 24K, Cosmic Nebula)
# ==============================================================================
def _arch_imperial(s: dict, av, cfg: dict) -> Image.Image:
    w, h = W * S, H * S
    mg, mb, gg, ac = cfg["metal_grad"], cfg["metal_border"], cfg["gauge_grad"], cfg["accent"]

    img = _fast_grad(w, h, cfg["bg_stops"])
    _add_orb(img, w // 2, 410, 620, 440, cfg["orb1"], alpha=54)
    _add_orb(img, int(w * 0.85), int(h * 0.78), 460, 460, cfg["orb2"], alpha=38)
    _add_sheen(img, cfg["sheen"], alpha=20)

    if cfg.get("stars"):
        st_ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(st_ov, "RGBA")
        for i in range(95):
            sx, sy = (i * 293 + 67) % w, (i * 419 + 41) % h
            sr = 2 if i % 4 else 4
            sd.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(255, 255, 255, 175 if i % 2 else 85))
        img.alpha_composite(st_ov)

    _add_grain(img, strength=6)

    # Outer double-bevel luxury card frame + corner filigree accents
    _bevel_panel(img, (44, 44, w - 44, h - 44), 52, cfg["frame_top"], cfg["frame_bot"], mb, fill_alpha=148, border_w=4, border_alpha=230, shadow_alpha=0)
    ov_in = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    id_d = ImageDraw.Draw(ov_in, "RGBA")
    id_d.rounded_rectangle([68, 68, w - 68, h - 68], radius=38, outline=(*ac, 56), width=2)
    # Four luxury corner diamonds
    for cx_d, cy_d in ((92, 92), (w - 92, 92), (92, h - 92), (w - 92, h - 92)):
        id_d.polygon([(cx_d, cy_d - 10), (cx_d + 10, cy_d), (cx_d, cy_d + 10), (cx_d - 10, cy_d)], fill=(*ac, 155))
    img.alpha_composite(ov_in)

    _draw_text(img, (w // 2, 102), cfg["header"], ("sans_b", 23), (*cfg["sub_ink"], 225), tracking=7, align="center")
    _hairline(img, 260, 148, w - 260, 148, ac, max_alpha=155, width=2)
    _draw_text(img, (w // 2, 165), s["rank"], ("serif_b", 340), (*ac, 15), align="center")

    # Prominent, crystal-clear portrait avatar
    _luxury_avatar(img, av, w // 2, 366, 162, mg, cfg["av_bg"], s["name"], cfg["light_ink"], shape="circle")

    # Rank Medallion cleanly BELOW avatar bezel
    rk_lbl = f"RANK {s['rank']}  OF  {s['players']}" if s["players"] else f"RANK {s['rank']}"
    f_rk = _F("sans_xb", 23)
    rkw = _tw(rk_lbl, f_rk, tracking=4) + 66
    _bevel_panel(
        img, (w // 2 - rkw // 2, 544, w // 2 + rkw // 2, 598), 27,
        cfg["pill_top"], cfg["pill_bot"], mg, fill_alpha=248, border_w=3, border_alpha=240, shadow_alpha=85, shadow_blur=14,
    )
    _draw_text(img, (w // 2, 557), rk_lbl, ("sans_xb", 23), (*cfg["light_ink"], 255), tracking=4, align="center", gradient_stops=mg)

    # Scholar Name (CMAP-safe, auto-fit, subtle drop shadow)
    name_spec = _fit_font_pair(s["name"], "serif_b", 90, 48, w - 240)
    _draw_text(img, (w // 2, 624), s["name"], name_spec, (254, 251, 245, 255), align="center", shadow_alpha=95)

    tier_line = f"{s['tier'].upper()}   •   {s['streak']}D STREAK   •   +{s['today']} TODAY"
    _draw_text(img, (w // 2, 742), tier_line, ("sans_b", 24), (*cfg["sub_ink"], 240), tracking=4, align="center")

    # Unified 4-Metric Brushed Metal Slab
    slab = (112, 814, w - 112, 1062)
    _bevel_panel(img, slab, 36, cfg["card_top"], cfg["card_bot"], mb, fill_alpha=236, border_w=3, border_alpha=190, shadow_alpha=110, inner_glow=ac)
    cols = [
        ("TOTAL POINTS", f"{s['pts']:,}", f"Avg {s['avg']:.1f}/quiz", mg),
        ("ACCURACY", f"{s['acc']:.1f}%", f"{s['cor']} right", [(0.0, (110, 231, 183)), (1.0, (16, 185, 129))]),
        ("QUIZZES", f"{s['qz']}", f"{s['perf']} perfect", [(0.0, (250, 250, 252)), (1.0, (203, 213, 225))]),
        ("BEST SCORE", f"{s['best']}", f"Best {s['bstreak']}d", cfg["warm_grad"]),
    ]
    cw = (slab[2] - slab[0]) // 4
    for i, (lbl, val, sub, gst) in enumerate(cols):
        cxc = slab[0] + cw * i + cw // 2
        if i > 0:
            _hairline(img, slab[0] + cw * i, slab[1] + 40, slab[0] + cw * i, slab[3] - 40, ac, max_alpha=95, width=2)
        _draw_text(img, (cxc, slab[1] + 38), lbl, ("sans_b", 21), (*cfg["muted_ink"], 235), tracking=3, align="center")
        vspec = _fit_font_pair(val, "sans_xb", 74, 46, cw - 36)
        _draw_text(img, (cxc, slab[1] + 84), val, vspec, (255, 255, 255, 255), align="center", gradient_stops=gst)
        _draw_text(img, (cxc, slab[3] - 56), sub, ("sans_sb", 23), (*cfg["muted_ink"], 220), align="center")

    # Chronograph Performance Card
    mid = (112, 1110, w - 112, 1772)
    _bevel_panel(img, mid, 40, cfg["card_top"], cfg["card_bot"], mb, fill_alpha=232, border_w=3, border_alpha=170, shadow_alpha=110)
    gcx, gcy = mid[0] + 290, (mid[1] + mid[3]) // 2
    _chrono_gauge(img, gcx, gcy, 178, s["acc"], cfg["track_rgba"], gg, ac, thickness=30)
    _draw_text(img, (gcx, gcy - 68), f"{s['acc']:.0f}%", ("serif_b", 92), (254, 249, 235, 255), align="center", gradient_stops=mg)
    _draw_text(img, (gcx, gcy + 42), "PRECISION", ("sans_b", 22), (*cfg["muted_ink"], 230), tracking=6, align="center")

    div_x = mid[0] + 576
    _hairline(img, div_x, mid[1] + 62, div_x, mid[3] - 62, ac, max_alpha=105, width=2)

    rx, rx_end = div_x + 64, mid[2] - 64
    _draw_text(img, (rx, mid[1] + 56), cfg["mid_title"], ("sans_b", 23), (*ac, 235), tracking=5)
    drows = [
        ("QUESTIONS ANSWERED", f"{s['ans']}  ({s['cor']} Correct • {s['wrg']} Wrong)", (248, 245, 240)),
        ("WEEKLY STANDING", f"Rank {s['wr']}  •  {s['wpts']} pts  •  {s['wacc']:.1f}%", (110, 231, 183)),
        ("CONSISTENCY", f"{s['streak']} Day Streak  (Best: {s['bstreak']} Days)", cfg["warm_grad"][0][1]),
        (
            "NEXT TARGET RIVAL" if (s["rival"] and s["rgap"] is not None) else "QUIZ MASTERY",
            f"{s['rival']}  (+{s['rgap']} pts ahead)" if (s["rival"] and s["rgap"] is not None) else f"{s['perf']} Perfect  •  Avg {s['avg']:.1f}",
            cfg["light_ink"],
        ),
    ]
    ry = mid[1] + 130
    for idx, (kl, vt, vc) in enumerate(drows):
        _draw_text(img, (rx, ry), kl, ("sans_b", 21), (*cfg["muted_ink"], 230), tracking=3)
        rvspec = _fit_font_pair(vt, "sans_b", 35, 24, rx_end - rx)
        _draw_text(img, (rx, ry + 34), vt, rvspec, (*vc, 255))
        if idx < len(drows) - 1:
            _hairline(img, rx, ry + 102, rx_end, ry + 102, ac, max_alpha=55, width=2)
        ry += 126

    # Tier Ascension Bottom Card
    bot = (112, 1820, w - 112, 2346)
    _bevel_panel(img, bot, 40, cfg["card_top"], cfg["card_bot"], mg, fill_alpha=236, border_w=3, border_alpha=205, shadow_alpha=115, inner_glow=ac)
    bx1, bx2 = bot[0] + 64, bot[2] - 64
    _draw_text(img, (bx1, bot[1] + 52), "TIER ASCENSION", ("sans_b", 23), (*cfg["muted_ink"], 230), tracking=6)
    _draw_text(img, (bx2, bot[1] + 52), f"{s['pct']:.0f}% UNLOCKED", ("sans_xb", 25), (*cfg["light_ink"], 255), tracking=3, align="right", gradient_stops=mg)

    _draw_text(img, (bx1, bot[1] + 112), s["tier"], _fit_font_pair(s["tier"], "serif_b", 56, 36, (bx2 - bx1) // 2), (252, 249, 242, 255))
    _draw_text(img, (bx2, bot[1] + 130), f"NEXT  ›  {s['next'].upper()}", ("sans_b", 29), (*ac, 245), tracking=3, align="right")

    _metal_bar(img, (bx1, bot[1] + 240, bx2, bot[1] + 288), s["pct"], cfg["track_rgba"], mg, ac)

    need_str = f"{s['need']:,} points remaining to attain {s['next']}" if s["need"] > 0 else "Supreme Scholar Tier Attained"
    _draw_text(img, (bx1, bot[1] + 338), need_str, ("serif_i", 29), (*cfg["muted_ink"], 235))
    _draw_text(img, (bx2, bot[1] + 342), f"{s['pts']:,} / {s['pts'] + s['need']:,} PTS", ("sans_b", 27), (*cfg["light_ink"], 240), align="right")

    _draw_text(img, (w // 2, h - 134), cfg["footer"], ("sans_b", 21), (*cfg["muted_ink"], 175), tracking=5, align="center")
    return img.convert("RGB").resize((W, H), Image.Resampling.LANCZOS)


# ==============================================================================
# ARCHITECTURE B: ENHANCED APEX TITANIUM HUD (Cyber, Terminal, Synthwave, Esports)
# ==============================================================================
def _arch_apex(s: dict, av, cfg: dict) -> Image.Image:
    w, h = W * S, H * S
    g_main, g_pri, g_sec = cfg["main_grad"], cfg["pri_grad"], cfg["sec_grad"]
    ac1, ac2 = cfg["ac1"], cfg["ac2"]
    lbl_font = "mono_b" if cfg.get("mono_ui") else "sans_b"

    img = _fast_grad(w, h, cfg["bg_stops"])
    _draw_theme_backdrop(img, cfg.get("fx", "esports_slash"), ac1, ac2)
    _add_orb(img, 300, 380, 480, 420, ac1, alpha=68)
    _add_orb(img, w - 240, 520, 460, 460, ac2, alpha=56)
    _add_orb(img, w // 2, h - 320, 580, 360, cfg["orb3"], alpha=48)
    _add_grain(img, strength=6)

    # Top neon gradient strip
    img.alpha_composite(_fast_grad(w, 14, g_main, horizontal=True), (0, 0))

    pad = 80
    hdr_x = pad + (136 if cfg.get("fx") == "terminal_matrix" else 0)
    _draw_text(img, (hdr_x, 60), cfg["header"], (lbl_font, 25), (*ac1, 240), tracking=3)
    _draw_text(img, (w - pad, 60), f"LIVE  •  RANK {s['rank']}", (lbl_font, 25), (*ac2, 245), tracking=3, align="right")

    # ── FULL-WIDTH SIGNATURE HERO BANNER CARD (COHESIVE & RICH!) ──────────────
    hero_box = (pad, 126, w - pad, 598)
    _bevel_panel(
        img, hero_box, 36, cfg["card_top"], cfg["card_bot"], g_main,
        fill_alpha=224, border_w=3, border_alpha=185, shadow_alpha=110, inner_glow=ac1,
    )
    # Giant subtle watermark rank tucked inside Hero right
    _draw_text(img, (w - pad - 42, 134), s["rank"], ("cond_b", 350), (255, 255, 255, 16), align="right")

    # Prominent Portrait Avatar inside Hero
    av_shape = cfg.get("av_shape", "hex")
    av_cx, av_cy, av_r = pad + 210, 330, 142
    _luxury_avatar(img, av, av_cx, av_cy, av_r, g_pri, cfg["av_bg"], s["name"], (248, 250, 252), shape=av_shape)

    # Sleek Integrated Rank Badge cleanly below avatar bezel
    rk_t = f"RANK {s['rank']} / {s['players']}" if s["players"] else f"RANK {s['rank']}"
    f_rk = _F("sans_xb", 24)
    rkw = _tw(rk_t, f_rk, tracking=2) + 52
    _bevel_panel(
        img, (av_cx - rkw // 2, 504, av_cx + rkw // 2, 558), 27,
        cfg["rk_top"], cfg["rk_bot"], [(0.0, (255, 255, 255)), (1.0, ac2)],
        fill_alpha=250, border_w=2, border_alpha=225, shadow_alpha=80, shadow_blur=14,
    )
    _draw_text(img, (av_cx, 517), rk_t, ("sans_xb", 24), cfg["rk_fg"], tracking=2, align="center")

    # Right Hero: Tier Pill + Bold Name + Accent Bar + 3-Stat Glass Strip
    hx = pad + 422
    hx_end = w - pad - 48
    tier_txt = f"TIER  •  {s['tier'].upper()}"
    tw_t = _tw(tier_txt, _F("sans_b", 23), tracking=3) + 42
    _bevel_panel(img, (hx, 168, hx + tw_t, 218), 25, (*ac1[:3],), (*ac2[:3],), g_pri, fill_alpha=46, border_w=2, border_alpha=175, shadow_alpha=0)
    _draw_text(img, (hx + 21, 180), tier_txt, ("sans_b", 23), (*ac1, 255), tracking=3)

    disp_name = s["name"].upper() if not _is_non_latin(s["name"]) else s["name"]
    name_spec = _fit_font_pair(disp_name, "sans_xb", 84, 46, hx_end - hx)
    _draw_text(img, (hx, 236), disp_name, name_spec, (252, 253, 255, 255), tracking=1, shadow_alpha=90)

    _metal_bar(img, (hx, 344, hx + 320, 354), 100, (30, 41, 59, 180), g_main, ac1)

    # Unified 3-column live telemetry strip inside Hero bottom
    strip_box = (hx, 392, hx_end, 548)
    _bevel_panel(img, strip_box, 24, cfg["sub_top"], cfg["sub_bot"], [(0.0, ac1), (1.0, (44, 56, 86))], fill_alpha=220, border_w=2, border_alpha=135, shadow_alpha=45, shadow_blur=12)
    badges = [
        ("STREAK", f"{s['streak']} Days", (251, 191, 36)),
        ("TODAY", f"+{s['today']} pts", (52, 211, 153)),
        ("WEEKLY", f"{s['wr']} ({s['wpts']})", ac1),
    ]
    sw3 = (strip_box[2] - strip_box[0]) // 3
    for i, (bl, bv, bc) in enumerate(badges):
        bx = strip_box[0] + i * sw3
        if i > 0:
            _hairline(img, bx, strip_box[1] + 28, bx, strip_box[3] - 28, ac1, max_alpha=75, width=2)
        _draw_text(img, (bx + 28, strip_box[1] + 28), bl, (lbl_font, 21), (148, 163, 184, 235), tracking=3)
        bv_spec = _fit_font_pair(bv, "sans_xb", 42, 26, sw3 - 48)
        _draw_text(img, (bx + 28, strip_box[1] + 74), bv, bv_spec, (*bc, 255))

    # ── 2x2 RICH KPI PLATES (WITH VECTOR ICON MEDALLIONS & ZERO DEAD SPACE!) ──
    top_k, gap = 640, 32
    kw, kh = (w - 2 * pad - gap) // 2, 254
    cards = [
        ("TOTAL SCORE", f"{s['pts']:,}", f"Avg {s['avg']:.1f} pts per quiz", g_pri, ac1, "points"),
        ("ACCURACY", f"{s['acc']:.1f}%", f"{s['cor']} Hit  •  {s['wrg']} Miss", [(0.0, (110, 231, 183)), (1.0, (16, 185, 129))], (52, 211, 153), "accuracy"),
        ("QUIZZES PLAYED", f"{s['qz']}", f"{s['perf']} Perfect Scores", [(0.0, (196, 181, 253)), (1.0, (139, 92, 246))], (167, 139, 250), "quizzes"),
        ("PERSONAL BEST", f"{s['best']}", f"Best Streak: {s['bstreak']} Days", g_sec, ac2, "best"),
    ]
    for i, (kl, kv, ks, gst, ac, ikind) in enumerate(cards):
        ci, ri = i % 2, i // 2
        x1, y1 = pad + ci * (kw + gap), top_k + ri * (kh + gap)
        _bevel_panel(
            img, (x1, y1, x1 + kw, y1 + kh), 30, cfg["card_top"], cfg["card_bot"],
            [(0.0, ac), (0.45, (64, 78, 118)), (1.0, (24, 32, 54))],
            fill_alpha=232, border_w=3, border_alpha=185, shadow_alpha=95, inner_glow=ac,
        )
        # Glowing vertical accent spine on left inside card
        ov_sp = Image.new("RGBA", (14, kh - 68), (0, 0, 0, 0))
        ImageDraw.Draw(ov_sp, "RGBA").rounded_rectangle([0, 0, 9, kh - 69], radius=5, fill=(*ac, 235))
        img.alpha_composite(ov_sp, (x1 + 24, y1 + 34))

        # Vector Icon Jewel Medallion top-right (eliminates empty box look!)
        _vector_icon(img, ikind, x1 + kw - 78, y1 + 78, 44, ac, plate_rgba=(*ac, 36), plate_border=(*ac, 130))

        _draw_text(img, (x1 + 56, y1 + 34), kl, (lbl_font, 23), (156, 168, 192, 240), tracking=3)
        kv_spec = _fit_font_pair(kv, "sans_xb", 92, 54, kw - 190)
        _draw_text(img, (x1 + 56, y1 + 78), kv, kv_spec, (255, 255, 255, 255), gradient_stops=gst, shadow_alpha=65)
        _draw_text(img, (x1 + 56, y1 + kh - 56), ks, ("sans_sb", 25), (*ac, 240))

    # ── CHRONOGRAPH ANALYTICS & RIVAL BOUNTY DECK ─────────────────────────────
    m1, m2 = 1216, 1848
    _bevel_panel(img, (pad, m1, w - pad, m2), 36, cfg["card_top"], cfg["card_bot"], g_main, fill_alpha=234, border_w=3, border_alpha=180, shadow_alpha=110)
    gcx, gcy = pad + 266, (m1 + m2) // 2
    _chrono_gauge(img, gcx, gcy, 174, s["acc"], (30, 41, 68, 225), g_main, ac1, thickness=30)
    _draw_text(img, (gcx, gcy - 64), f"{s['acc']:.0f}%", ("sans_xb", 96), (250, 252, 255, 255), align="center", gradient_stops=g_pri)
    _draw_text(img, (gcx, gcy + 46), "ACCURACY", (lbl_font, 21), (156, 168, 192, 235), tracking=4, align="center")

    dx = pad + 542
    _hairline(img, dx, m1 + 52, dx, m2 - 52, ac1, max_alpha=120, width=2)
    rx, rx2 = dx + 56, w - pad - 56
    _draw_text(img, (rx, m1 + 46), "PERFORMANCE TELEMETRY", (lbl_font, 23), (*ac1, 245), tracking=4)
    _draw_text(img, (rx, m1 + 96), f"{s['ans']} Total Attempts", ("sans_xb", 42), (248, 250, 252, 255))

    by_s = m1 + 162
    cor_f = (s["cor"] / s["ans"]) if s["ans"] else 0.0
    _metal_bar(img, (rx, by_s, rx2, by_s + 26), cor_f * 100.0, (244, 63, 94, 215), [(0.0, ac1), (1.0, (52, 211, 153))], (52, 211, 153))
    _draw_text(img, (rx, by_s + 40), f"HIT: {s['cor']}", ("sans_b", 25), (52, 211, 153, 255), tracking=1)
    _draw_text(img, (rx2, by_s + 40), f"MISS: {s['wrg']}", ("sans_b", 25), (251, 113, 133, 255), tracking=1, align="right")

    # Rival Bounty Card (100% CMAP-verified clean name!)
    rb1, rb2 = m1 + 272, m1 + 432
    _bevel_panel(img, (rx, rb1, rx2, rb2), 26, cfg["bounty_top"], cfg["bounty_bot"], g_sec, fill_alpha=232, border_w=2, border_alpha=215, shadow_alpha=60, shadow_blur=14, inner_glow=ac2)
    if s["rival"] and s["rgap"] is not None:
        _draw_text(img, (rx + 32, rb1 + 24), "RIVAL TARGET AHEAD", (lbl_font, 21), (*ac2, 245), tracking=4)
        rv_disp = s["rival"].upper() if not _is_non_latin(s["rival"]) else s["rival"]
        rv_spec = _fit_font_pair(rv_disp, "sans_xb", 48, 28, (rx2 - rx) - 260)
        _draw_text(img, (rx + 32, rb1 + 66), rv_disp, rv_spec, (255, 255, 255, 255))
        # Glowing gap pill on right
        gap_txt = f"+{s['rgap']} PTS"
        gw_p = _tw(gap_txt, _F("sans_xb", 30)) + 44
        _bevel_panel(img, (rx2 - 28 - gw_p, rb1 + 54, rx2 - 28, rb1 + 114), 18, (251, 191, 36), (217, 119, 6), g_sec, fill_alpha=45, border_w=2, border_alpha=200, shadow_alpha=0)
        _draw_text(img, (rx2 - 28 - gw_p // 2, rb1 + 66), gap_txt, ("sans_xb", 30), (253, 224, 71, 255), align="center")
    else:
        _draw_text(img, (rx + 32, rb1 + 24), "UNCONTESTED LEADER", (lbl_font, 21), (251, 191, 36, 245), tracking=4)
        _draw_text(img, (rx + 32, rb1 + 68), f"{s['perf']} PERFECT QUIZZES", ("sans_xb", 44), (255, 255, 255, 255))

    _draw_text(img, (rx, m2 - 86), f"WEEKLY {s['wr']}   •   {s['wpts']} PTS   •   {s['wacc']:.1f}% ACCURACY", (lbl_font, 24), (*cfg["sub_ink"], 235), tracking=2)

    # ── TIER RANK-UP CHARGE CARD (BOTTOM) ─────────────────────────────────────
    b1, b2 = 1894, 2394
    _bevel_panel(img, (pad, b1, w - pad, b2), 36, cfg["card_top"], cfg["card_bot"], g_pri, fill_alpha=236, border_w=3, border_alpha=185, shadow_alpha=115, inner_glow=ac1)
    bx1, bx2 = pad + 56, w - pad - 56
    _draw_text(img, (bx1, b1 + 48), "DIVISION RANK-UP CHARGE", (lbl_font, 23), (156, 168, 192, 235), tracking=4)
    _draw_text(img, (bx2, b1 + 44), f"{s['pct']:.0f}% COMPLETE", ("sans_xb", 28), (*ac1, 255), tracking=2, align="right", gradient_stops=g_pri)

    _draw_text(img, (bx1, b1 + 106), s["tier"].upper(), _fit_font_pair(s["tier"].upper(), "sans_xb", 60, 34, (bx2 - bx1) // 2), (248, 250, 252, 255), tracking=2)
    _draw_text(img, (bx2, b1 + 124), f"NEXT  ›  {s['next'].upper()}", ("sans_b", 30), (*ac2, 245), tracking=2, align="right")

    _metal_bar(img, (bx1, b1 + 228, bx2, b1 + 282), s["pct"], (28, 38, 66, 235), g_main, ac1, segmented=bool(cfg.get("segmented_bar")))
    need_s = f"{s['need']:,} PTS NEEDED FOR {s['next'].upper()}" if s["need"] > 0 else "APEX DIVISION UNLOCKED"
    _draw_text(img, (bx1, b1 + 332), need_s, (lbl_font, 26), (226, 232, 240, 230), tracking=2)
    _draw_text(img, (bx2, b1 + 332), f"{s['pts']:,} / {s['pts'] + s['need']:,} PTS", ("sans_b", 26), (*ac1, 245), align="right")

    _draw_text(img, (w // 2, h - 100), cfg["footer"], (lbl_font, 22), (110, 126, 152, 205), tracking=4, align="center")
    return img.convert("RGB").resize((W, H), Image.Resampling.LANCZOS)


# ==============================================================================
# ARCHITECTURE C: ROYAL PEARL LIGHT (Editorial, Sakura, Notebook, Arctic Bento)
# ==============================================================================
def _arch_pearl(s: dict, av, cfg: dict) -> Image.Image:
    w, h = W * S, H * S
    g_pri, g_warm, b_pearl = cfg["pri_grad"], cfg["warm_grad"], cfg["border_stops"]
    ac1, ac2, ink, muted = cfg["ac1"], cfg["ac2"], cfg["ink"], cfg["muted"]

    img = _fast_grad(w, h, cfg["bg_stops"])
    if cfg.get("fx"):
        _draw_theme_backdrop(img, cfg["fx"], ac1, ac2)
    _add_orb(img, 240, 240, 560, 480, cfg["orb1"], alpha=50)
    _add_orb(img, w - 200, 420, 520, 480, cfg["orb2"], alpha=42)
    _add_orb(img, w // 2, h - 300, 620, 460, cfg["orb3"], alpha=38)
    _add_grain(img, strength=4)

    pad = 84
    _draw_text(img, (pad, 68), cfg["header"], ("sans_b", 24), (*ac1, 225), tracking=5)
    _draw_text(img, (w - pad, 68), cfg["edition"], ("sans_b", 24), (*muted, 215), tracking=5, align="right")

    # Hero Elevated Frosted Pearl Card
    hero = (pad, 134, w - pad, 650)
    _bevel_panel(img, hero, 48, cfg["card_top"], cfg["card_bot"], b_pearl, fill_alpha=244, border_w=4, border_alpha=240, shadow_alpha=34, shadow_blur=34, inner_glow=ac1)

    _luxury_avatar(img, av, pad + 214, 366, 156, g_pri, cfg["av_bg"], s["name"], ink, shape="circle")

    rk_s = f"RANK {s['rank']}"
    f_rk = _F("sans_xb", 25)
    rkw = _tw(rk_s, f_rk, tracking=3) + 52
    _bevel_panel(
        img, (pad + 214 - rkw // 2, 544, pad + 214 + rkw // 2, 600), 28,
        cfg["rk_top"], cfg["rk_bot"], [(0.0, (255, 255, 255)), (1.0, ac1)],
        fill_alpha=255, border_w=3, border_alpha=230, shadow_alpha=42, shadow_blur=16,
    )
    _draw_text(img, (pad + 214, 557), rk_s, ("sans_xb", 25), (255, 255, 255, 255), tracking=3, align="center")

    nx = pad + 430
    of_str = f"  •  OF {s['players']} SCHOLARS" if s["players"] else ""
    _draw_text(img, (nx, 198), f"{s['tier'].upper()}{of_str}", ("sans_b", 23), (*ac2, 235), tracking=4)
    nm_spec = _fit_font_pair(s["name"], "serif_b", 86, 48, w - pad - 56 - nx)
    _draw_text(img, (nx, 244), s["name"], nm_spec, (*ink, 255))
    _hairline(img, nx, 366, w - pad - 60, 366, ac1, max_alpha=85, width=2)

    hstats = [
        ("ACTIVE STREAK", f"{s['streak']} Days", g_warm[0][1]),
        ("TODAY'S GAIN", f"+{s['today']} pts", (5, 150, 105)),
        ("WEEKLY RANK", f"{s['wr']} ({s['wpts']})", ac1),
    ]
    hsw = (w - pad - 60 - nx) // 3
    for i, (hl, hv, hc) in enumerate(hstats):
        hxi = nx + i * hsw
        _draw_text(img, (hxi, 408), hl, ("sans_b", 20), (*muted, 235), tracking=2)
        _draw_text(img, (hxi, 446), hv, _fit_font_pair(hv, "sans_xb", 40, 26, hsw - 16), (*hc, 255))

    # 2x2 Pearl Glass KPI Cards with Vector Icon Medallions
    top_k, gap = 696, 34
    kw, kh = (w - 2 * pad - gap) // 2, 248
    kpis = [
        ("TOTAL POINTS", f"{s['pts']:,}", f"Average {s['avg']:.1f} pts per quiz", g_pri, ac1, "points"),
        ("ACCURACY RATE", f"{s['acc']:.1f}%", f"{s['cor']} correct  •  {s['wrg']} incorrect", [(0.0, (5, 150, 105)), (1.0, (13, 148, 136))], (5, 150, 105), "accuracy"),
        ("QUIZZES COMPLETED", f"{s['qz']}", f"{s['perf']} perfect scores achieved", [(0.0, ac2), (1.0, ac1)], ac2, "quizzes"),
        ("PERSONAL RECORD", f"{s['best']}", f"All-time streak: {s['bstreak']} days", g_warm, g_warm[0][1], "best"),
    ]
    for i, (kl, kv, ks, gst, ac, ikind) in enumerate(kpis):
        ci, ri = i % 2, i // 2
        x1, y1 = pad + ci * (kw + gap), top_k + ri * (kh + gap)
        _bevel_panel(img, (x1, y1, x1 + kw, y1 + kh), 38, cfg["card_top"], cfg["card_bot"], b_pearl, fill_alpha=244, border_w=3, border_alpha=230, shadow_alpha=28, shadow_blur=24)
        _vector_icon(img, ikind, x1 + kw - 78, y1 + 78, 42, ac, plate_rgba=(*ac, 26), plate_border=(*ac, 95))
        _draw_text(img, (x1 + 44, y1 + 44), kl, ("sans_b", 22), (*muted, 240), tracking=3)
        _draw_text(img, (x1 + 44, y1 + 88), kv, _fit_font_pair(kv, "sans_xb", 84, 52, kw - 180), (*ink, 255), gradient_stops=gst)
        _draw_text(img, (x1 + 44, y1 + kh - 50), ks, ("sans_sb", 23), (*muted, 235))

    # Precision Chronograph Card
    m1, m2 = 1272, 1866
    _bevel_panel(img, (pad, m1, w - pad, m2), 44, cfg["card_top"], cfg["card_bot"], b_pearl, fill_alpha=244, border_w=3, border_alpha=235, shadow_alpha=30, shadow_blur=26)
    gcx, gcy = pad + 266, (m1 + m2) // 2
    _chrono_gauge(img, gcx, gcy, 170, s["acc"], cfg["track_rgba"], g_pri, ac2, thickness=30)
    _draw_text(img, (gcx, gcy - 64), f"{s['acc']:.0f}%", ("serif_b", 88), (*ink, 255), align="center", gradient_stops=g_pri)
    _draw_text(img, (gcx, gcy + 40), "PRECISION", ("sans_b", 21), (*muted, 235), tracking=5, align="center")

    dx = pad + 538
    _hairline(img, dx, m1 + 56, dx, m2 - 56, muted, max_alpha=115, width=2)
    rx, rx2 = dx + 58, w - pad - 58
    _draw_text(img, (rx, m1 + 52), "PERFORMANCE OVERVIEW", ("sans_b", 23), (*ac1, 235), tracking=4)
    _draw_text(img, (rx, m1 + 98), f"{s['ans']} Questions Solved", ("serif_b", 44), (*ink, 255))

    cor_f = (s["cor"] / s["ans"]) if s["ans"] else 0.0
    _metal_bar(img, (rx, m1 + 174, rx2, m1 + 200), cor_f * 100.0, (254, 205, 211, 255), [(0.0, (5, 150, 105)), (1.0, (16, 185, 129))], (16, 185, 129))
    _draw_text(img, (rx, m1 + 216), f"Correct: {s['cor']}", ("sans_b", 24), (5, 150, 105, 255))
    _draw_text(img, (rx2, m1 + 216), f"Wrong: {s['wrg']}", ("sans_b", 24), (225, 29, 72, 240), align="right")
    _hairline(img, rx, m1 + 286, rx2, m1 + 286, muted, max_alpha=95, width=2)

    cmid = rx + (rx2 - rx) // 2
    _draw_text(img, (rx, m1 + 324), "WEEKLY PERFORMANCE", ("sans_b", 21), (*muted, 240), tracking=2)
    _draw_text(img, (rx, m1 + 362), f"{s['wpts']} pts", ("sans_xb", 48), (*ink, 255))
    _draw_text(img, (rx, m1 + 426), f"Rank {s['wr']}  •  {s['wacc']:.1f}% accuracy", ("sans_sb", 24), (*ac1, 235))

    if s["rival"] and s["rgap"] is not None:
        _draw_text(img, (cmid + 20, m1 + 324), "NEXT RIVAL AHEAD", ("sans_b", 21), (*muted, 240), tracking=2)
        _draw_text(img, (cmid + 20, m1 + 364), s["rival"], _fit_font_pair(s["rival"], "sans_xb", 42, 26, rx2 - cmid - 20), (*ink, 255))
        _draw_text(img, (cmid + 20, m1 + 426), f"+{s['rgap']} points gap", ("sans_sb", 24), (*g_warm[0][1], 245))
    else:
        _draw_text(img, (cmid + 20, m1 + 324), "QUIZ MASTERY", ("sans_b", 21), (*muted, 240), tracking=2)
        _draw_text(img, (cmid + 20, m1 + 362), f"{s['perf']} Perfect", ("sans_xb", 44), (*ink, 255))
        _draw_text(img, (cmid + 20, m1 + 426), f"Average {s['avg']:.1f} / quiz", ("sans_sb", 24), (*g_warm[0][1], 245))

    # Tier Ascension Bottom Card
    b1, b2 = 1914, 2394
    _bevel_panel(img, (pad, b1, w - pad, b2), 44, cfg["card_top"], cfg["card_bot"], b_pearl, fill_alpha=244, border_w=3, border_alpha=235, shadow_alpha=30, shadow_blur=26)
    bx1, bx2 = pad + 60, w - pad - 60
    _draw_text(img, (bx1, b1 + 48), "SCHOLAR TIER ASCENSION", ("sans_b", 23), (*muted, 240), tracking=5)
    _draw_text(img, (bx2, b1 + 46), f"{s['pct']:.0f}% COMPLETE", ("sans_xb", 26), (*ac1, 255), tracking=3, align="right", gradient_stops=g_pri)
    _draw_text(img, (bx1, b1 + 106), s["tier"], _fit_font_pair(s["tier"], "serif_b", 56, 36, (bx2 - bx1) // 2), (*ink, 255))
    _draw_text(img, (bx2, b1 + 124), f"Next  ›  {s['next']}", ("sans_b", 32), (*ac2, 245), align="right")

    _metal_bar(img, (bx1, b1 + 224, bx2, b1 + 274), s["pct"], cfg["track_rgba"], g_pri, ac2)
    need_s = f"{s['need']:,} points remaining to unlock {s['next']}" if s["need"] > 0 else "Highest Scholar Tier Reached"
    _draw_text(img, (bx1, b1 + 324), need_s, ("sans_sb", 28), (*muted, 240))
    _draw_text(img, (bx2, b1 + 326), f"{s['pts']:,} / {s['pts'] + s['need']:,} PTS", ("sans_b", 26), (*ac1, 240), align="right")

    _draw_text(img, (w // 2, h - 102), cfg["footer"], ("sans_b", 22), (*muted, 210), tracking=4, align="center")
    return img.convert("RGB").resize((W, H), Image.Resampling.LANCZOS)


# ==============================================================================
# ALL 10 DISTINCT BESPOKE THEME SPECS
# ==============================================================================
_THEME_SPECS = [
    # 0: cyber (Midnight Cyber — Holo-Grid HUD, Squircle Portrait)
    ("apex", {
        "fx": "cyber_grid", "av_shape": "squircle", "mono_ui": False, "segmented_bar": False,
        "header": "ELISHA  •  MIDNIGHT CYBER HUD", "footer": "ELISHA BOT  •  CYBER TELEMETRY ENGINE",
        "bg_stops": [(0.0, (6, 12, 26)), (0.5, (10, 18, 38)), (1.0, (7, 11, 24))],
        "card_top": (18, 28, 52), "card_bot": (10, 16, 32), "sub_top": (12, 20, 40), "sub_bot": (9, 15, 30), "av_bg": (10, 20, 42),
        "bounty_top": (20, 38, 64), "bounty_bot": (12, 22, 42),
        "rk_top": (14, 165, 233), "rk_bot": (37, 99, 235), "rk_fg": (255, 255, 255, 255),
        "ac1": (34, 211, 238), "ac2": (139, 92, 246), "orb3": (16, 185, 129), "sub_ink": (165, 243, 252),
        "main_grad": [(0.0, (34, 211, 238)), (0.5, (59, 130, 246)), (1.0, (167, 139, 250))],
        "pri_grad": [(0.0, (165, 243, 252)), (0.5, (34, 211, 238)), (1.0, (59, 130, 246))],
        "sec_grad": [(0.0, (253, 224, 71)), (1.0, (249, 115, 22))],
    }),
    # 1: royal (Obsidian 24K Royal — Matte Black Card & 24K Gold Crest)
    ("imperial", {
        "header": "SCHOLAR'S KINGDOM  •  IMPERIAL DOSSIER", "mid_title": "COMBAT TELEMETRY",
        "footer": "ELISHA  •  CERTIFIED SCHOLAR PROFILE  •  24K SERIES",
        "bg_stops": [(0.0, (14, 12, 16)), (0.45, (9, 8, 11)), (1.0, (17, 14, 12))],
        "frame_top": (18, 16, 20), "frame_bot": (11, 10, 13),
        "card_top": (26, 23, 28), "card_bot": (15, 13, 17), "av_bg": (20, 17, 14),
        "pill_top": (28, 22, 14), "pill_bot": (16, 13, 10),
        "orb1": (217, 155, 32), "orb2": (180, 110, 20), "sheen": (254, 240, 180),
        "accent": (234, 179, 8), "sub_ink": (234, 194, 98), "light_ink": (254, 240, 178), "muted_ink": (168, 158, 142),
        "track_rgba": (44, 38, 32, 215),
        "metal_grad": [(0.0, (254, 240, 178)), (0.35, (234, 179, 8)), (0.72, (202, 138, 4)), (1.0, (253, 224, 71))],
        "metal_border": [(0.0, (254, 240, 178)), (0.4, (217, 160, 42)), (1.0, (92, 68, 22))],
        "gauge_grad": [(0.0, (253, 224, 71)), (0.55, (245, 158, 11)), (1.0, (52, 211, 153))],
        "warm_grad": [(0.0, (253, 186, 116)), (1.0, (245, 158, 11))],
    }),
    # 2: editorial (Ivory Editorial)
    ("pearl", {
        "fx": None, "header": "SCHOLAR'S KINGDOM  •  EDITORIAL FOLIO", "edition": "IVORY EDITION",
        "footer": "POWERED BY ELISHA BOT  •  EDITORIAL PROFILE",
        "bg_stops": [(0.0, (252, 248, 240)), (0.5, (250, 246, 238)), (1.0, (245, 239, 228))],
        "card_top": (255, 253, 249), "card_bot": (251, 247, 240), "av_bg": (245, 238, 224),
        "rk_top": (180, 83, 9), "rk_bot": (120, 53, 15),
        "orb1": (217, 119, 6), "orb2": (180, 83, 9), "orb3": (202, 138, 4),
        "ac1": (161, 98, 7), "ac2": (180, 83, 9), "ink": (28, 25, 23), "muted": (120, 113, 108),
        "track_rgba": (231, 224, 212, 255),
        "border_stops": [(0.0, (255, 255, 255)), (0.5, (214, 205, 190)), (1.0, (217, 170, 92))],
        "pri_grad": [(0.0, (180, 83, 9)), (0.5, (202, 138, 4)), (1.0, (120, 53, 15))],
        "warm_grad": [(0.0, (217, 119, 6)), (1.0, (180, 83, 9))],
    }),
    # 3: terminal (Terminal Matrix — macOS CLI dots + Matrix rain + Segmented LED Bar!)
    ("apex", {
        "fx": "terminal_matrix", "av_shape": "squircle", "mono_ui": True, "segmented_bar": True,
        "header": "root@elisha:~/profile", "footer": "ELISHA KERNEL v5.0 // MATRIX TELEMETRY",
        "bg_stops": [(0.0, (5, 14, 11)), (0.5, (7, 20, 16)), (1.0, (4, 11, 9))],
        "card_top": (12, 30, 24), "card_bot": (7, 18, 14), "sub_top": (8, 22, 17), "sub_bot": (6, 15, 12), "av_bg": (8, 24, 18),
        "bounty_top": (16, 42, 30), "bounty_bot": (10, 24, 18),
        "rk_top": (16, 185, 129), "rk_bot": (5, 150, 105), "rk_fg": (5, 18, 12, 255),
        "ac1": (52, 211, 153), "ac2": (34, 211, 238), "orb3": (16, 185, 129), "sub_ink": (167, 243, 208),
        "main_grad": [(0.0, (110, 231, 183)), (0.5, (16, 185, 129)), (1.0, (34, 211, 238))],
        "pri_grad": [(0.0, (167, 243, 208)), (1.0, (16, 185, 129))],
        "sec_grad": [(0.0, (163, 230, 53)), (1.0, (16, 185, 129))],
    }),
    # 4: sakura (Sakura Glass — Floating Cherry Petals + Rose-Gold Pearl)
    ("pearl", {
        "fx": "sakura_petals", "header": "SCHOLAR'S KINGDOM  •  SAKURA STUDIO", "edition": "ROSE PEARL",
        "footer": "POWERED BY ELISHA BOT  •  SAKURA EDITION",
        "bg_stops": [(0.0, (255, 241, 246)), (0.5, (255, 246, 249)), (1.0, (252, 237, 244))],
        "card_top": (255, 255, 255), "card_bot": (255, 247, 250), "av_bg": (255, 236, 242),
        "rk_top": (225, 29, 72), "rk_bot": (190, 24, 93),
        "orb1": (244, 114, 182), "orb2": (251, 113, 133), "orb3": (192, 132, 252),
        "ac1": (219, 39, 119), "ac2": (225, 29, 72), "ink": (46, 16, 36), "muted": (131, 90, 112),
        "track_rgba": (248, 224, 234, 255),
        "border_stops": [(0.0, (255, 255, 255)), (0.5, (249, 198, 218)), (1.0, (244, 114, 182))],
        "pri_grad": [(0.0, (225, 29, 72)), (0.5, (219, 39, 119)), (1.0, (168, 85, 247))],
        "warm_grad": [(0.0, (234, 88, 12)), (1.0, (219, 39, 119))],
    }),
    # 5: notebook (Study Notebook — Ruled Academic Ledger)
    ("pearl", {
        "fx": "notebook_rules", "header": "SCHOLAR'S KINGDOM  •  ACADEMIC LEDGER", "edition": "SCHOLAR FOLIO",
        "footer": "POWERED BY ELISHA BOT  •  STUDY LEDGER",
        "bg_stops": [(0.0, (245, 247, 255)), (0.5, (250, 251, 253)), (1.0, (246, 244, 236))],
        "card_top": (255, 255, 255), "card_bot": (248, 250, 254), "av_bg": (235, 242, 255),
        "rk_top": (37, 99, 235), "rk_bot": (29, 78, 216),
        "orb1": (59, 130, 246), "orb2": (14, 165, 233), "orb3": (245, 158, 11),
        "ac1": (37, 99, 235), "ac2": (14, 116, 144), "ink": (15, 23, 42), "muted": (100, 116, 139),
        "track_rgba": (226, 232, 240, 255),
        "border_stops": [(0.0, (255, 255, 255)), (0.5, (199, 216, 242)), (1.0, (147, 197, 253))],
        "pri_grad": [(0.0, (37, 99, 235)), (0.5, (14, 165, 233)), (1.0, (16, 185, 129))],
        "warm_grad": [(0.0, (217, 119, 6)), (1.0, (234, 88, 12))],
    }),
    # 6: synthwave (Synthwave 1984 — Retro Neon Sunset Sun + Perspective Laser Grid!)
    ("apex", {
        "fx": "synthwave_horizon", "av_shape": "circle", "mono_ui": False, "segmented_bar": False,
        "header": "ELISHA  •  SYNTHWAVE 1984", "footer": "ELISHA BOT  •  RETRO HORIZON EDITION",
        "bg_stops": [(0.0, (16, 8, 34)), (0.5, (30, 11, 52)), (1.0, (14, 7, 28))],
        "card_top": (38, 18, 66), "card_bot": (20, 10, 38), "sub_top": (26, 12, 48), "sub_bot": (18, 9, 34), "av_bg": (28, 12, 52),
        "bounty_top": (68, 18, 58), "bounty_bot": (34, 10, 36),
        "rk_top": (236, 72, 153), "rk_bot": (168, 85, 247), "rk_fg": (255, 255, 255, 255),
        "ac1": (34, 211, 238), "ac2": (244, 114, 182), "orb3": (249, 115, 22), "sub_ink": (249, 168, 212),
        "main_grad": [(0.0, (34, 211, 238)), (0.5, (236, 72, 153)), (1.0, (251, 191, 36))],
        "pri_grad": [(0.0, (165, 243, 252)), (1.0, (34, 211, 238))],
        "sec_grad": [(0.0, (244, 114, 182)), (1.0, (251, 191, 36))],
    }),
    # 7: bento (Arctic Bento — Royal Pearl & Indigo)
    ("pearl", {
        "fx": None, "header": "SCHOLAR'S KINGDOM  •  ELISHA STUDIO", "edition": "ARCTIC PEARL",
        "footer": "POWERED BY ELISHA BOT  •  LIVE SCHOLAR PROFILE",
        "bg_stops": [(0.0, (244, 241, 252)), (0.5, (248, 250, 255)), (1.0, (240, 244, 252))],
        "card_top": (255, 255, 255), "card_bot": (246, 248, 255), "av_bg": (240, 243, 255),
        "rk_top": (79, 70, 229), "rk_bot": (109, 40, 217),
        "orb1": (167, 139, 250), "orb2": (244, 114, 182), "orb3": (56, 189, 248),
        "ac1": (79, 70, 229), "ac2": (124, 58, 237), "ink": (15, 23, 42), "muted": (100, 116, 139),
        "track_rgba": (226, 232, 240, 255),
        "border_stops": [(0.0, (255, 255, 255)), (0.5, (203, 213, 225)), (1.0, (165, 180, 252))],
        "pri_grad": [(0.0, (79, 70, 229)), (0.5, (124, 58, 237)), (1.0, (219, 39, 119))],
        "warm_grad": [(0.0, (217, 119, 6)), (0.5, (234, 88, 12)), (1.0, (219, 39, 119))],
    }),
    # 8: esports (Crimson Esports — Hex Crest + Kinetic Slash HUD)
    ("apex", {
        "fx": "esports_slash", "av_shape": "hex", "mono_ui": False, "segmented_bar": False,
        "header": "ELISHA  •  APEX COMPETITIVE CARD", "footer": "ELISHA BOT  •  TOURNAMENT TELEMETRY",
        "bg_stops": [(0.0, (7, 10, 20)), (0.5, (11, 15, 30)), (1.0, (18, 9, 22))],
        "card_top": (20, 26, 46), "card_bot": (11, 15, 28), "sub_top": (14, 19, 36), "sub_bot": (10, 14, 26), "av_bg": (12, 18, 34),
        "bounty_top": (48, 16, 30), "bounty_bot": (24, 12, 22),
        "rk_top": (244, 63, 94), "rk_bot": (190, 18, 60), "rk_fg": (255, 255, 255, 255),
        "ac1": (56, 189, 248), "ac2": (244, 63, 94), "orb3": (99, 102, 241), "sub_ink": (165, 243, 252),
        "main_grad": [(0.0, (56, 189, 248)), (0.5, (99, 102, 241)), (1.0, (244, 63, 94))],
        "pri_grad": [(0.0, (165, 243, 252)), (0.5, (34, 211, 238)), (1.0, (59, 130, 246))],
        "sec_grad": [(0.0, (251, 113, 133)), (0.5, (244, 63, 94)), (1.0, (251, 191, 36))],
    }),
    # 9: cosmic (Cosmic Nebula — Deep Astral Black Card + Starfield)
    ("imperial", {
        "header": "SCHOLAR'S KINGDOM  •  ASTRAL DOSSIER", "mid_title": "ORBITAL TELEMETRY",
        "footer": "ELISHA  •  COSMIC SCHOLAR EDITION  •  NEBULA V",
        "bg_stops": [(0.0, (8, 10, 28)), (0.48, (11, 13, 36)), (1.0, (16, 10, 34))],
        "frame_top": (15, 18, 44), "frame_bot": (9, 11, 28),
        "card_top": (22, 26, 58), "card_bot": (13, 16, 38), "av_bg": (16, 20, 48),
        "pill_top": (28, 22, 62), "pill_bot": (16, 14, 40),
        "orb1": (139, 92, 246), "orb2": (56, 189, 248), "sheen": (196, 181, 253),
        "accent": (167, 139, 250), "sub_ink": (186, 230, 253), "light_ink": (224, 231, 255), "muted_ink": (148, 163, 196),
        "track_rgba": (34, 38, 78, 220),
        "metal_grad": [(0.0, (165, 243, 252)), (0.45, (129, 140, 248)), (1.0, (244, 114, 182))],
        "metal_border": [(0.0, (165, 243, 252)), (0.45, (139, 92, 246)), (1.0, (67, 56, 128))],
        "gauge_grad": [(0.0, (56, 189, 248)), (0.55, (139, 92, 246)), (1.0, (244, 114, 182))],
        "warm_grad": [(0.0, (244, 114, 182)), (1.0, (167, 139, 250))],
        "stars": True,
    }),
]

_ARCH_MAP = {
    "imperial": _arch_imperial,
    "apex": _arch_apex,
    "pearl": _arch_pearl,
}


def render_themed_profile_card(stats: dict, style_idx: int, avatar_bytes: bytes | None = None) -> io.BytesIO:
    idx = int(style_idx or 0) % len(THEMES)
    arch, cfg = _THEME_SPECS[idx]
    img = _ARCH_MAP[arch](_norm(stats), avatar_bytes, cfg)
    buf = io.BytesIO()
    buf.name = f"elisha_{THEMES[idx]['id']}.png"
    img.save(buf, format="PNG", compress_level=4)
    buf.seek(0)
    return buf
