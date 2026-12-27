# -*- coding: utf-8 -*-
"""✨ELISHA v51 Pro — 100 Stylish Unicode Fonts & 24 Symbol Frames Engine (20 Per Page · 5 Pages)."""
from __future__ import annotations

import random
import re
from typing import Any

ALPHA_UP = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
ALPHA_LO = "abcdefghijklmnopqrstuvwxyz"
DIGITS = "0123456789"
PER_PAGE_DEFAULT = 20


def _range_map(
    up_start: int | None,
    lo_start: int | None = None,
    dig_start: int | None = None,
    overrides: dict[str, str] | None = None,
) -> dict[str, str]:
    m: dict[str, str] = {}
    if up_start is not None:
        for i, ch in enumerate(ALPHA_UP):
            m[ch] = chr(up_start + i)
    if lo_start is not None:
        for i, ch in enumerate(ALPHA_LO):
            m[ch] = chr(lo_start + i)
    if dig_start is not None:
        for i, ch in enumerate(DIGITS):
            m[ch] = chr(dig_start + i)
    if overrides:
        m.update(overrides)
    return m


def _str_map(
    up_str: str | None = None,
    lo_str: str | None = None,
    dig_str: str | None = None,
) -> dict[str, str]:
    m: dict[str, str] = {}
    if up_str:
        for a, b in zip(ALPHA_UP, up_str):
            m[a] = b
    if lo_str:
        for a, b in zip(ALPHA_LO, lo_str):
            m[a] = b
    if dig_str:
        for a, b in zip(DIGITS, dig_str):
            m[a] = b
    return m


# Core Unicode Alphabet Tables
M_BOLD_SERIF = _range_map(0x1D400, 0x1D41A, 0x1D7CE)
M_ITALIC_SERIF = _range_map(0x1D434, 0x1D44E, None, {"h": "\u210E"})
M_BOLD_ITALIC_SERIF = _range_map(0x1D468, 0x1D482, 0x1D7CE)
M_SCRIPT = _range_map(
    0x1D49C,
    0x1D4B6,
    None,
    {
        "B": "\u212C", "E": "\u2130", "F": "\u2131", "H": "\u210B", "I": "\u2110",
        "L": "\u2112", "M": "\u2133", "R": "\u211B", "e": "\u212F", "g": "\u210A", "o": "\u2134",
    },
)
M_BOLD_SCRIPT = _range_map(0x1D4D0, 0x1D4EA, 0x1D7CE)
M_FRAKTUR = _range_map(
    0x1D504,
    0x1D51E,
    None,
    {"C": "\u212D", "H": "\u210C", "I": "\u2111", "R": "\u211C", "Z": "\u2128"},
)
M_BOLD_FRAKTUR = _range_map(0x1D56C, 0x1D586, 0x1D7CE)
M_DOUBLE_STRUCK = _range_map(
    0x1D538,
    0x1D552,
    0x1D7D8,
    {"C": "\u2102", "H": "\u210D", "N": "\u2115", "P": "\u2119", "Q": "\u211A", "R": "\u211D", "Z": "\u2124"},
)
M_SANS = _range_map(0x1D5A0, 0x1D5BA, 0x1D7E2)
M_SANS_BOLD = _range_map(0x1D5D4, 0x1D5EE, 0x1D7EC)
M_SANS_ITALIC = _range_map(0x1D608, 0x1D622, 0x1D7E2)
M_SANS_BI = _range_map(0x1D63C, 0x1D656, 0x1D7EC)
M_MONO = _range_map(0x1D670, 0x1D68A, 0x1D7F6)
M_FULLWIDTH = _range_map(0xFF21, 0xFF41, 0xFF10)
M_CIRCLED = _range_map(
    0x24B6,
    0x24D0,
    None,
    {"0": "⓪", "1": "①", "2": "②", "3": "③", "4": "④", "5": "⑤", "6": "⑥", "7": "⑦", "8": "⑧", "9": "⑨"},
)
M_CIRCLED_DARK = _range_map(
    0x1F150,
    0x1F150,
    None,
    {"0": "⓿", "1": "❶", "2": "❷", "3": "❸", "4": "❹", "5": "❺", "6": "❻", "7": "❼", "8": "❽", "9": "❾"},
)
M_SQUARED = _range_map(0x1F130, 0x1F130)
M_SQUARED_DARK = _range_map(0x1F170, 0x1F170)
M_PAREN = _range_map(
    0x1F110,
    0x249C,
    None,
    {"1": "⑴", "2": "⑵", "3": "⑶", "4": "⑷", "5": "⑸", "6": "⑹", "7": "⑺", "8": "⑻", "9": "⑼"},
)
M_SMALL_CAPS = _str_map("ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ", "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ", "⁰¹²³⁴⁵⁶⁷⁸⁹")
M_SUPERSCRIPT = _str_map("ᴬᴮᶜᴰᴱᶠᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾQᴿˢᵀᵁⱽᵂˣʸᶻ", "ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖqʳˢᵗᵘᵛʷˣʸᶻ", "⁰¹²³⁴⁵⁶⁷⁸⁹")
M_SUBSCRIPT = _str_map("ₐBCDₑFGₕᵢⱼₖₗₘₙₒₚQᵣₛₜᵤᵥWₓYZ", "ₐbcdₑfgₕᵢⱼₖₗₘₙₒₚqᵣₛₜᵤᵥwₓyz", "₀₁₂₃₄₅₆₇₈₉")
M_FLIPPED = _str_map("∀qƆpƎℲפHIſʞ˥WNOԀQɹS┴∩ΛMX⅄Z", "ɐqɔpǝɟƃɥᴉɾʞlɯuodbɹsʇnʌʍxʎz", "0ƖᄅƐㄣϛ9ㄥ86")
M_MIRROR = _str_map("AᙠƆᗡƎꟻGHIႱʞLMИOꟼϘЯƧTUVWXYZ", "ɒdɔbɘʇǫʜiꞁʞlmnoqpɿƨtuvwxyz", "0123456789")
M_CURVY = _str_map("ค๒ς๔єŦﻮђเןкl๓ภ๏קợгรՇยשฬאץչ", "ค๒ς๔єŦﻮђเןкl๓ภ๏קợгรՇยשฬאץչ", "０１２３４５６７８９")
M_FANCY_MIX = _str_map("₳฿₵ĐɆ₣₲ⱧłJ₭Ⱡ₥₦Ø₱QⱤ₴₮ɄV₩ӾɎⱫ", "₳฿₵đɇ₣₲ⱨłɉ₭ⱡ₥₦ø₱qɽ₴₮ʉv₩ӿɏⱬ", "0123456789")
M_RUNIC = _str_map("ꪖꪉᥴᦔꫀᠻᧁꫝ𝓲𝓳𝘬ꪶꪑꪀꪮρ𝘲𝘳𝘴𝓽ꪊꪜ᭙᥊ꪗɀ", "ꪖꪉᥴᦔꫀᠻᧁꫝ𝓲𝓳𝘬ꪶꪑꪀꪮρ𝘲𝘳𝘴𝓽ꪊꪜ᭙᥊ꪗɀ", "０１２３４５６７８９")
M_CUTE = _str_map("ǟɮƈɖɛʄɢɦɨʝӄʟʍռօքզʀֆȶʊʋաӼʏʐ", "ǟɮƈɖɛʄɢɦɨʝӄʟʍռօքզʀֆȶʊʋաӼʏʐ", "0123456789")
M_GREEK = _str_map("ΔβĆĐ€₣ǤĦΞĴҜŁΜŇØƤΩŘŞŦỮVŴЖ¥Ž", "αв¢∂єfgнιנкℓмησρqяѕтυνωχуz", "0123456789")
M_SHARP = _str_map("ΛBᄃDΣFGΉIJKᄂMПӨPQЯƧƬЦVЩXYZ", "αb¢dєfghíjklmnσpqrstuvwхчz", "0123456789")
M_STYLISH = _str_map("ȺƀȻđɆfǤħƗɈꝀłM₦Ø₱Ɋɍ$ŦɄvWӾɎƵ", "ąɓƈɗęƒɠɦįʝƙłɱŋøƥǫɾʂƭųʋωӽყȥ", "0123456789")
M_EXOTIC = _str_map("ǞßÇĎĒƑĞĤĪĴĶŁMŇŌPQRŚŤŪVWXŸŹ", "äβçďēƒğĥīĵķłmňōpqŕśťūvwxÿź", "0123456789")
M_WIDE_CAPS = _str_map("ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ", "ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ", "０１２３４５６７８９")
M_BUBBLE_CAPS = _str_map("ⒶⒷⒸⒹⒺⒻⒼⒽⒾⒿⓀⓁⓂⓃⓄⓅⓆⓇⓈⓉⓊⓋⓌⓍⓎⓏ", "ⒶⒷⒸⒹⒺⒻⒼⒽⒾⒿⓀⓁⓂⓃⓄⓅⓆⓇⓈⓉⓊⓋⓌⓍⓎⓏ", "⓪①②③④⑤⑥⑦⑧⑨")
M_MONO_CAPS = _str_map("𝙰𝙱𝙲𝙳𝙴𝙵𝙶𝙷𝙸𝙹𝙺𝙻𝙼𝙽𝙾𝙿𝚀𝚁𝚂𝚃𝚄𝚅𝚆𝚇𝚈𝚉", "𝙰𝙱𝙲𝙳𝙴𝙵𝙶𝙷𝙸𝙹𝙺𝙻𝙼𝙽𝙾𝙿𝚀𝚁𝚂𝚃𝚄𝚅𝚆𝚇𝚈𝚉", "𝟶𝟷𝟸𝟹𝟺𝟻𝟼𝟽𝟾𝟿")
M_BOLD_CAPS = _str_map("𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙", "𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙", "𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗")
M_SANS_BOLD_CAPS = _str_map("𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭", "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭", "𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵")
M_DOUBLE_CAPS = _str_map("𝔸𝔹ℂ𝔻𝔼𝔽𝔾ℍ𝕀𝕁𝕂𝕃𝕄ℕ𝕆ℙℚℝ𝕊𝕋𝕌𝕍𝕎𝕏𝕐ℤ", "𝔸𝔹ℂ𝔻𝔼𝔽𝔾ℍ𝕀𝕁𝕂𝕃𝕄ℕ𝕆ℙℚℝ𝕊𝕋𝕌𝕍𝕎𝕏𝕐ℤ", "𝟘𝟙𝟚𝟛𝟜𝟝𝟞𝟟𝟠𝟡")

# 24 Premium Symbol Frames (wrappable around ANY of the 100 fonts!)
SYMBOL_FRAMES: list[dict[str, str]] = [
    {"id": "none", "label": "None", "prefix": "", "suffix": ""},
    {"id": "wings", "label": "𓆩 𓆪 Wings", "prefix": "𓆩", "suffix": "𓆪"},
    {"id": "royal", "label": "꧁ ꧂ Royal", "prefix": "꧁", "suffix": "꧂"},
    {"id": "sparkle", "label": "✨ Sparkle", "prefix": "✨ ", "suffix": " ✨"},
    {"id": "crown", "label": "👑 Crown", "prefix": "👑 ", "suffix": " 👑"},
    {"id": "brackets", "label": "『 』 Frame", "prefix": "『 ", "suffix": " 』"},
    {"id": "diamond", "label": "❖ Diamond", "prefix": "❖ ", "suffix": " ❖"},
    {"id": "bolt", "label": "⚡ Bolt", "prefix": "⚡ ", "suffix": " ⚡"},
    {"id": "star", "label": "★ Star", "prefix": "★ ", "suffix": " ★"},
    {"id": "heart", "label": "♡ Heart", "prefix": "♡ ", "suffix": " ♡"},
    {"id": "flower", "label": "✿ Blossom", "prefix": "✿ ", "suffix": " ✿"},
    {"id": "star4", "label": "✦ Orbit", "prefix": "✦ ", "suffix": " ✦"},
    {"id": "queen", "label": "♛ Sovereign", "prefix": "♛ ", "suffix": " ♛"},
    {"id": "flame", "label": "🔥 Flame", "prefix": "🔥 ", "suffix": " 🔥"},
    {"id": "butterfly", "label": "🦋 Dream", "prefix": "🦋 ", "suffix": " 🦋"},
    {"id": "lentic", "label": "【 】 Box", "prefix": "【", "suffix": "】"},
    {"id": "celestial", "label": "•° °• Aura", "prefix": "•° ", "suffix": " °•"},
    {"id": "angel", "label": "༺ ༻ Angel", "prefix": "༺ ", "suffix": " ༻"},
    {"id": "moon", "label": "☾ ☽ Moon", "prefix": "☾ ", "suffix": " ☽"},
    {"id": "chevron", "label": "« » Classic", "prefix": "« ", "suffix": " »"},
    {"id": "cyber", "label": "◤ ◥ Cyber", "prefix": "◤ ", "suffix": " ◥"},
    {"id": "prism", "label": "◈ Prism", "prefix": "◈ ", "suffix": " ◈"},
    {"id": "doctor", "label": "🩺 Doctor", "prefix": "🩺 Dr. ", "suffix": " ✨"},
    {"id": "scholar", "label": "🎓 Scholar", "prefix": "🎓 ", "suffix": " ✨"},
]
FRAME_BY_ID: dict[str, dict[str, str]] = {f["id"]: f for f in SYMBOL_FRAMES}


def _tx(
    text: str,
    cmap: dict[str, str] | None = None,
    *,
    joiner: str = "",
    combine: str = "",
    prefix: str = "",
    suffix: str = "",
    reverse: bool = False,
    alt_case: bool = False,
) -> str:
    s = str(text or "")
    if alt_case:
        s = "".join(c.upper() if i % 2 == 0 else c.lower() for i, c in enumerate(s))
    if reverse:
        s = s[::-1]
    out: list[str] = []
    for ch in s:
        mapped = cmap.get(ch, ch) if cmap else ch
        if combine and mapped.strip():
            mapped = mapped + combine
        out.append(mapped)
    body = joiner.join(out) if joiner else "".join(out)
    return f"{prefix}{body}{suffix}"


# Exactly 100 Distinct Styles (20 Per Page x 5 Pages)
FONT_STYLES_100: list[dict[str, Any]] = [
    # === PAGE 1 (1-20): CLASSIC & ROYAL UNICODE FONTS ===
    {"id": 1, "name": "Royal Bold Script", "category": "Classic", "fn": lambda t: _tx(t, M_BOLD_SCRIPT)},
    {"id": 2, "name": "Elegant Cursive", "category": "Classic", "fn": lambda t: _tx(t, M_SCRIPT)},
    {"id": 3, "name": "Classic Bold Serif", "category": "Classic", "fn": lambda t: _tx(t, M_BOLD_SERIF)},
    {"id": 4, "name": "Italic Serif", "category": "Classic", "fn": lambda t: _tx(t, M_ITALIC_SERIF)},
    {"id": 5, "name": "Bold Italic Serif", "category": "Classic", "fn": lambda t: _tx(t, M_BOLD_ITALIC_SERIF)},
    {"id": 6, "name": "Clean Sans", "category": "Classic", "fn": lambda t: _tx(t, M_SANS)},
    {"id": 7, "name": "Heavy Sans Bold", "category": "Classic", "fn": lambda t: _tx(t, M_SANS_BOLD)},
    {"id": 8, "name": "Slanted Sans", "category": "Classic", "fn": lambda t: _tx(t, M_SANS_ITALIC)},
    {"id": 9, "name": "Dynamic Sans BI", "category": "Classic", "fn": lambda t: _tx(t, M_SANS_BI)},
    {"id": 10, "name": "Royal Fraktur", "category": "Classic", "fn": lambda t: _tx(t, M_FRAKTUR)},
    {"id": 11, "name": "Gothic Bold Fraktur", "category": "Classic", "fn": lambda t: _tx(t, M_BOLD_FRAKTUR)},
    {"id": 12, "name": "Double Struck", "category": "Classic", "fn": lambda t: _tx(t, M_DOUBLE_STRUCK)},
    {"id": 13, "name": "Cyber Monospace", "category": "Classic", "fn": lambda t: _tx(t, M_MONO)},
    {"id": 14, "name": "Small Caps", "category": "Classic", "fn": lambda t: _tx(t, M_SMALL_CAPS)},
    {"id": 15, "name": "Vaporwave Fullwidth", "category": "Classic", "fn": lambda t: _tx(t, M_FULLWIDTH)},
    {"id": 16, "name": "Circled Bubbles", "category": "Classic", "fn": lambda t: _tx(t, M_CIRCLED)},
    {"id": 17, "name": "Dark Bubbles", "category": "Classic", "fn": lambda t: _tx(t, M_CIRCLED_DARK)},
    {"id": 18, "name": "Squared Outline", "category": "Classic", "fn": lambda t: _tx(t, M_SQUARED)},
    {"id": 19, "name": "Squared Filled", "category": "Classic", "fn": lambda t: _tx(t, M_SQUARED_DARK)},
    {"id": 20, "name": "Parenthesized", "category": "Classic", "fn": lambda t: _tx(t, M_PAREN)},

    # === PAGE 2 (21-40): AESTHETIC, FANCY & SPACED ===
    {"id": 21, "name": "Tiny Superscript", "category": "Aesthetic", "fn": lambda t: _tx(t, M_SUPERSCRIPT)},
    {"id": 22, "name": "Mini Subscript", "category": "Aesthetic", "fn": lambda t: _tx(t, M_SUBSCRIPT)},
    {"id": 23, "name": "Aesthetic Curve", "category": "Aesthetic", "fn": lambda t: _tx(t, M_CURVY)},
    {"id": 24, "name": "Currency Cyber", "category": "Aesthetic", "fn": lambda t: _tx(t, M_FANCY_MIX)},
    {"id": 25, "name": "Soft Fairy Script", "category": "Aesthetic", "fn": lambda t: _tx(t, M_RUNIC)},
    {"id": 26, "name": "Cute Rounded", "category": "Aesthetic", "fn": lambda t: _tx(t, M_CUTE)},
    {"id": 27, "name": "Greek Accent", "category": "Aesthetic", "fn": lambda t: _tx(t, M_GREEK)},
    {"id": 28, "name": "Sharp Futuristic", "category": "Aesthetic", "fn": lambda t: _tx(t, M_SHARP)},
    {"id": 29, "name": "Stylish Swash", "category": "Aesthetic", "fn": lambda t: _tx(t, M_STYLISH)},
    {"id": 30, "name": "Exotic Diacritic", "category": "Aesthetic", "fn": lambda t: _tx(t, M_EXOTIC)},
    {"id": 31, "name": "Spaced Small Caps", "category": "Aesthetic", "fn": lambda t: _tx(t, M_SMALL_CAPS, joiner=" ")},
    {"id": 32, "name": "Spaced Bold Serif", "category": "Aesthetic", "fn": lambda t: _tx(t, M_BOLD_SERIF, joiner=" ")},
    {"id": 33, "name": "Spaced Monospace", "category": "Aesthetic", "fn": lambda t: _tx(t, M_MONO, joiner=" ")},
    {"id": 34, "name": "Spaced Sans Bold", "category": "Aesthetic", "fn": lambda t: _tx(t, M_SANS_BOLD, joiner=" ")},
    {"id": 35, "name": "Spaced Double Struck", "category": "Aesthetic", "fn": lambda t: _tx(t, M_DOUBLE_STRUCK, joiner=" ")},
    {"id": 36, "name": "Wide Vapor Caps", "category": "Aesthetic", "fn": lambda t: _tx(t, M_WIDE_CAPS)},
    {"id": 37, "name": "Bubble All Caps", "category": "Aesthetic", "fn": lambda t: _tx(t, M_BUBBLE_CAPS)},
    {"id": 38, "name": "Mono All Caps", "category": "Aesthetic", "fn": lambda t: _tx(t, M_MONO_CAPS)},
    {"id": 39, "name": "Bold Serif Caps", "category": "Aesthetic", "fn": lambda t: _tx(t, M_BOLD_CAPS)},
    {"id": 40, "name": "Sans Bold Caps", "category": "Aesthetic", "fn": lambda t: _tx(t, M_SANS_BOLD_CAPS)},

    # === PAGE 3 (41-60): DECORATED UNDERLINES, HALOS & DIVIDERS ===
    {"id": 41, "name": "Underlined Clean", "category": "Decorated", "fn": lambda t: _tx(t, M_SANS, combine="\u0332")},
    {"id": 42, "name": "Underlined Bold", "category": "Decorated", "fn": lambda t: _tx(t, M_BOLD_SERIF, combine="\u0332")},
    {"id": 43, "name": "Double Underlined", "category": "Decorated", "fn": lambda t: _tx(t, M_SANS_BOLD, combine="\u0333")},
    {"id": 44, "name": "Overlined Royal", "category": "Decorated", "fn": lambda t: _tx(t, M_BOLD_SCRIPT, combine="\u0305")},
    {"id": 45, "name": "Boxed Top & Bottom", "category": "Decorated", "fn": lambda t: _tx(t, M_SMALL_CAPS, combine="\u0305\u0332")},
    {"id": 46, "name": "Strikethrough Bold", "category": "Decorated", "fn": lambda t: _tx(t, M_SANS_BOLD, combine="\u0336")},
    {"id": 47, "name": "Slashed Cyber", "category": "Decorated", "fn": lambda t: _tx(t, M_MONO, combine="\u0338")},
    {"id": 48, "name": "Wave Accent", "category": "Decorated", "fn": lambda t: _tx(t, M_SANS_BI, combine="\u0330")},
    {"id": 49, "name": "Sparkle Dots Above", "category": "Decorated", "fn": lambda t: _tx(t, M_SMALL_CAPS, combine="\u0307")},
    {"id": 50, "name": "Crown Caret Style", "category": "Decorated", "fn": lambda t: _tx(t, M_SANS_BOLD, combine="\u0302")},
    {"id": 51, "name": "Halo Ring Above", "category": "Decorated", "fn": lambda t: _tx(t, M_SANS, combine="\u030A")},
    {"id": 52, "name": "Lightning Zigzag", "category": "Decorated", "fn": lambda t: _tx(t, M_MONO, combine="\u035B")},
    {"id": 53, "name": "Double Dot Accent", "category": "Decorated", "fn": lambda t: _tx(t, M_BOLD_SERIF, combine="\u0308")},
    {"id": 54, "name": "Bridge Accent", "category": "Decorated", "fn": lambda t: _tx(t, M_SMALL_CAPS, combine="\u032A")},
    {"id": 55, "name": "Seagull Beneath", "category": "Decorated", "fn": lambda t: _tx(t, M_SANS_BOLD, combine="\u033C")},
    {"id": 56, "name": "Arrow Below", "category": "Decorated", "fn": lambda t: _tx(t, M_SMALL_CAPS, combine="\u034E")},
    {"id": 57, "name": "Dot Separated", "category": "Decorated", "fn": lambda t: _tx(t, M_SMALL_CAPS, joiner="·")},
    {"id": 58, "name": "Star Separated", "category": "Decorated", "fn": lambda t: _tx(t, M_SANS_BOLD, joiner="✦")},
    {"id": 59, "name": "Diamond Separated", "category": "Decorated", "fn": lambda t: _tx(t, M_BOLD_SERIF, joiner="◈")},
    {"id": 60, "name": "Bullet Separated", "category": "Decorated", "fn": lambda t: _tx(t, M_MONO, joiner="•")},

    # === PAGE 4 (61-80): ROYAL WINGS, CROWNS & LUXURY SYMBOL FRAMES ===
    {"id": 61, "name": "Royal Script Wings", "category": "Royal", "fn": lambda t: _tx(t, M_BOLD_SCRIPT, prefix="𓆩", suffix="𓆪")},
    {"id": 62, "name": "Royal Fraktur Wings", "category": "Royal", "fn": lambda t: _tx(t, M_BOLD_FRAKTUR, prefix="꧁", suffix="꧂")},
    {"id": 63, "name": "Golden Sparkle Script", "category": "Royal", "fn": lambda t: _tx(t, M_BOLD_SCRIPT, prefix="✨ ", suffix=" ✨")},
    {"id": 64, "name": "Crown Sovereign", "category": "Royal", "fn": lambda t: _tx(t, M_BOLD_SERIF, prefix="👑 ", suffix=" 👑")},
    {"id": 65, "name": "Diamond Elite", "category": "Royal", "fn": lambda t: _tx(t, M_SANS_BOLD, prefix="❖ ", suffix=" ❖")},
    {"id": 66, "name": "Japanese Brackets", "category": "Royal", "fn": lambda t: _tx(t, M_SMALL_CAPS, prefix="『 ", suffix=" 』")},
    {"id": 67, "name": "Bold Lenticular", "category": "Royal", "fn": lambda t: _tx(t, M_SANS_BOLD, prefix="【", suffix="】")},
    {"id": 68, "name": "Electric Bolt", "category": "Royal", "fn": lambda t: _tx(t, M_SANS_BI, prefix="⚡ ", suffix=" ⚡")},
    {"id": 69, "name": "Starlight Crest", "category": "Royal", "fn": lambda t: _tx(t, M_DOUBLE_STRUCK, prefix="★彡 ", suffix=" 彡★")},
    {"id": 70, "name": "Aesthetic Blossom", "category": "Royal", "fn": lambda t: _tx(t, M_SCRIPT, prefix="✿ ", suffix=" ✿")},
    {"id": 71, "name": "Celestial Moon", "category": "Royal", "fn": lambda t: _tx(t, M_BOLD_SCRIPT, prefix="☾ ", suffix=" ☽")},
    {"id": 72, "name": "Royal Queen Crown", "category": "Royal", "fn": lambda t: _tx(t, M_BOLD_ITALIC_SERIF, prefix="♛ ", suffix=" ♛")},
    {"id": 73, "name": "Angel Wings", "category": "Royal", "fn": lambda t: _tx(t, M_BOLD_SCRIPT, prefix="༺ ", suffix=" ༻")},
    {"id": 74, "name": "Flame Legend", "category": "Royal", "fn": lambda t: _tx(t, M_SANS_BOLD_CAPS, prefix="🔥 ", suffix=" 🔥")},
    {"id": 75, "name": "Soft Heart Aura", "category": "Royal", "fn": lambda t: _tx(t, M_SCRIPT, prefix="♡ ", suffix=" ♡")},
    {"id": 76, "name": "Double Chevron", "category": "Royal", "fn": lambda t: _tx(t, M_MONO_CAPS, prefix="« ", suffix=" »")},
    {"id": 77, "name": "Sparkle Orbit", "category": "Royal", "fn": lambda t: _tx(t, M_SMALL_CAPS, prefix="•°✦ ", suffix=" ✦°•")},
    {"id": 78, "name": "Butterfly Dream", "category": "Royal", "fn": lambda t: _tx(t, M_RUNIC, prefix="🦋 ", suffix=" 🦋")},
    {"id": 79, "name": "Infinity Scholar", "category": "Royal", "fn": lambda t: _tx(t, M_DOUBLE_CAPS, prefix="∞ ", suffix=" ∞")},
    {"id": 80, "name": "Crystal Prism", "category": "Royal", "fn": lambda t: _tx(t, M_SANS_BOLD, prefix="◈ ✦ ", suffix=" ✦ ◈")},

    # === PAGE 5 (81-100): DOCTOR, NEET PRO, GAMER & ART STYLES ===
    {"id": 81, "name": "Doctor Stethoscope", "category": "Pro & Art", "fn": lambda t: _tx(t, M_BOLD_SERIF, prefix="🩺 Dr. ", suffix=" ✨")},
    {"id": 82, "name": "NEET Topper Crest", "category": "Pro & Art", "fn": lambda t: _tx(t, M_SANS_BOLD, prefix="🎓 ", suffix=" • 720")},
    {"id": 83, "name": "Cyber Glitch Bracket", "category": "Pro & Art", "fn": lambda t: _tx(t, M_MONO, prefix="◤ ", suffix=" ◥")},
    {"id": 84, "name": "Sniper Scope", "category": "Pro & Art", "fn": lambda t: _tx(t, M_SANS_BOLD_CAPS, prefix="⌖ ", suffix=" ⌖")},
    {"id": 85, "name": "Sword Champion", "category": "Pro & Art", "fn": lambda t: _tx(t, M_BOLD_FRAKTUR, prefix="⚔️ ", suffix=" ⚔️")},
    {"id": 86, "name": "Shield Guardian", "category": "Pro & Art", "fn": lambda t: _tx(t, M_BOLD_CAPS, prefix="🛡️ ", suffix=" 🛡️")},
    {"id": 87, "name": "Neon Arrow Flow", "category": "Pro & Art", "fn": lambda t: _tx(t, M_SANS_BI, prefix="➤ ", suffix=" ◄")},
    {"id": 88, "name": "Minimal Dash Frame", "category": "Pro & Art", "fn": lambda t: _tx(t, M_SMALL_CAPS, prefix="— ", suffix=" —")},
    {"id": 89, "name": "Square Bracket Code", "category": "Pro & Art", "fn": lambda t: _tx(t, M_MONO, prefix="[ ", suffix=" ]")},
    {"id": 90, "name": "Angle Tag Hacker", "category": "Pro & Art", "fn": lambda t: _tx(t, M_MONO, prefix="<", suffix="/>")},
    {"id": 91, "name": "Starry Night", "category": "Pro & Art", "fn": lambda t: _tx(t, M_ITALIC_SERIF, prefix="☆.｡.:* ", suffix=" *:.｡.☆")},
    {"id": 92, "name": "Ribbon Bow Cute", "category": "Pro & Art", "fn": lambda t: _tx(t, M_CUTE, prefix="🎀 ", suffix=" 🎀")},
    {"id": 93, "name": "Music Vibe", "category": "Pro & Art", "fn": lambda t: _tx(t, M_CURVY, prefix="♪ ", suffix=" ♫")},
    {"id": 94, "name": "Lightning Slash", "category": "Pro & Art", "fn": lambda t: _tx(t, M_SHARP, prefix="⚡// ", suffix=" //⚡")},
    {"id": 95, "name": "AltCase Bold", "category": "Pro & Art", "fn": lambda t: _tx(t, M_SANS_BOLD, alt_case=True)},
    {"id": 96, "name": "AltCase Script", "category": "Pro & Art", "fn": lambda t: _tx(t, M_BOLD_SCRIPT, alt_case=True)},
    {"id": 97, "name": "Upside Down", "category": "Pro & Art", "fn": lambda t: _tx(t, M_FLIPPED, reverse=True)},
    {"id": 98, "name": "Mirrored Text", "category": "Pro & Art", "fn": lambda t: _tx(t, M_MIRROR, reverse=True)},
    {"id": 99, "name": "Royal Boxed Emblem", "category": "Pro & Art", "fn": lambda t: _tx(t, M_SQUARED, prefix="✦ ", suffix=" ✦")},
    {"id": 100, "name": "Ultimate Legend Aura", "category": "Pro & Art", "fn": lambda t: _tx(t, M_BOLD_SCRIPT, prefix="꧁𓆩✨ ", suffix=" ✨𓆪꧂")},
]
STYLE_BY_ID: dict[int, dict[str, Any]] = {int(s["id"]): s for s in FONT_STYLES_100}


def clean_input_text(raw: str, fallback: str = "ELISHA") -> str:
    s = re.sub(r"[\x00-\x1f\x7f\r\n\t]+", " ", str(raw or "")).strip()
    s = re.sub(r" {2,}", " ", s)[:40]
    return s or fallback


def apply_frame(styled_text: str, frame_id: str = "none") -> str:
    fr = FRAME_BY_ID.get(str(frame_id or "none").lower())
    if not fr or fr["id"] == "none":
        return styled_text
    return f"{fr['prefix']}{styled_text}{fr['suffix']}"


def render_single_font(text: str, font_id: int, frame_id: str = "none") -> dict[str, Any]:
    clean = clean_input_text(text)
    st = STYLE_BY_ID.get(int(font_id), FONT_STYLES_100[0])
    out = apply_frame(st["fn"](clean), frame_id)
    return {
        "id": st["id"],
        "name": st["name"],
        "category": st["category"],
        "frame_id": frame_id if frame_id in FRAME_BY_ID else "none",
        "styled": out,
    }


def render_font_page(
    text: str,
    *,
    page: int = 1,
    per_page: int = PER_PAGE_DEFAULT,
    frame_id: str = "none",
    category: str = "All",
    query: str = "",
) -> dict[str, Any]:
    clean = clean_input_text(text)
    pp = max(1, min(20, int(per_page or PER_PAGE_DEFAULT)))
    fid = frame_id if frame_id in FRAME_BY_ID else "none"
    cat = str(category or "All").strip()
    q_low = str(query or "").strip().lower()

    pool = FONT_STYLES_100
    if cat and cat.lower() != "all":
        pool = [s for s in pool if s["category"].lower() == cat.lower()]
    if q_low:
        pool = [s for s in pool if q_low in s["name"].lower() or q_low in s["category"].lower() or q_low == str(s["id"])]

    total = len(pool)
    total_pages = max(1, (total + pp - 1) // pp)
    pg = max(1, min(total_pages, int(page or 1)))
    start = (pg - 1) * pp
    slice_items = pool[start : start + pp]

    items = [
        {
            "id": s["id"],
            "name": s["name"],
            "category": s["category"],
            "styled": apply_frame(s["fn"](clean), fid),
        }
        for s in slice_items
    ]
    return {
        "ok": True,
        "text": clean,
        "page": pg,
        "per_page": pp,
        "total": total,
        "total_pages": total_pages,
        "frame_id": fid,
        "frame_label": FRAME_BY_ID[fid]["label"],
        "items": items,
        "frames": SYMBOL_FRAMES,
    }


def render_random_combo(text: str) -> dict[str, Any]:
    clean = clean_input_text(text)
    st = random.choice(FONT_STYLES_100[:60])
    fr = random.choice(SYMBOL_FRAMES[1:])
    return {
        "id": st["id"],
        "name": st["name"],
        "frame_id": fr["id"],
        "frame_label": fr["label"],
        "styled": apply_frame(st["fn"](clean), fr["id"]),
    }
