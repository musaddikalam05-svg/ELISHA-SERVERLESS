# -*- coding: utf-8 -*-
"""app/services/ai_profanity_guard.py — ELISHA Strict-Abuse-Only 2-Layer Smart AI Profanity Guard (v82.1).

Upgrades in v82.1:
- STRICT ABUSE-ONLY POLICY: NEVER flags normal casual Hinglish/English teasing or banter
  (`pagal`, `paagal`, `pagli`, `bewakoof`, `nalayak`, `gadha`, `ullu`, `idiot`, `stupid`,
  `dumb`, `bakwas`, `chup`, `mental`, `psycho`, `loser`, `noob`, `buddhu`, `dhakkan`,
  `shut up`, `damn`, `hell`, `crap`, `wtf`, `sale`, `saala`, `kutta`, `kamina`, `पागल`, etc.)!
- Catches ALL genuine hard abusive/vulgar profanity & maa-behen slurs (Hindi, Hinglish, English,
  Devanagari) even when obfuscated with symbols (`/*._-@!#`), leetspeak, fancy Unicode fonts,
  extra spaces (`b / c`, `m * c`, `f u c k`, `b s d k`), censored stars (`f***`, `ch*t`, `l*nd`),
  or half/short forms (`mc`, `bc`, `bkl`, `mkc`, `bsdk`, `tmkc`)!
- Zero False-Positive Protection for NEET/JEE study terms & math (`Q=mcΔT`, `E=mc²`, `x^2`, `a*b`,
  `m*g`, `triangle ABC`, `side BC`, `MCQ`, `cockroach`, `sex chromosomes`, `homozygous`, `titration`, etc.)!
- Layer 2 Smart AI strictly gated (`>= 92%` confidence, 2.4s timeout, LRU cache).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import unicodedata
from collections import OrderedDict

logger = logging.getLogger("elisha.ai_profanity_guard")

# ==============================================================================
# 1. UNICODE, LEETSPEAK & SYMBOL OBFUSCATION NORMALIZER
# ==============================================================================
_INVISIBLE_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad\u034f\u115f\u1160\u17b4\u17b5\u3164\uffa0]")
_URL_RE = re.compile(r"(?:https?://\S+|www\.\S+|t\.me/\S+|(?<!\w)@[A-Za-z0-9_]{3,32}\b)", re.I)

_LEET_MAP = str.maketrans({
    "0": "o",
    "1": "i",
    "3": "e",
    "4": "a",
    "5": "s",
    "7": "t",
    "8": "b",
    "@": "a",
    "$": "s",
    "!": "i",
    "+": "t",
    "|": "i",
})

_SAFE_SLASH_RE = re.compile(
    r"^(?:m/s|m/s2|km/h|cm/s|kg/m|kg/m3|g/cm3|g/mol|j/kg|j/mol|w/m|n/m|n/m2|pa/s|mol/l|v/m|c/m|"
    r"d/dx|dy/dx|dv/dt|dq/dt|dp/dt|dr/dt|ds/dt|dl/l|dv/v|dt/dx|a/b|b/c|c/d|x/y|p/q|u/v|r/2|l/2|"
    r"yes/no|on/off|and/or|his/her|he/she|him/her|true/false|right/wrong|pass/fail|day/night|"
    r"dm/group|group/dm|phy/chem|bio/chem|neet/jee|jee/neet|11th/12th|11/12|a/b/c/d|i/ii|i/o|"
    r"w/o|c/o|n/a|s/o|d/o|b/w|a/c|i/c|p/v|t/2|k/2|f/a|q/t|v/r|i/r|v/i|e/m|q/m|h/l)$",
    re.I,
)

# Academic / NEET / JEE / safe everyday terms (NEVER flag!)
_STUDY_CONTEXT_RE = re.compile(
    r"(?i)(?:"
    r"\bq\s*=\s*m\s*c|\bm\s*c\s*(?:Δ|delta|dt|dT|θ|t\b)|\be\s*=\s*m\s*c\s*(?:2|²|\^2)|"
    r"\b(?:triangle|angle|side|line|segment|chord|arc|vector|ratio|length|prove|find|area)\s+[a-d]{1,3}\b|"
    r"\b(?:ab|bc|cd|ac|bd)\s*(?:=|\+|-|/|\*|<|>|cm|mm|m\b|km)|"
    r"\b\d+\s*(?:bc|ad|b\.c\.|a\.d\.)\b|"
    r"\b(?:mcq|mcqs|m\.c\.q|mbbs|ncert|cbse|allen|aakash|pw|yakeen)\b|"
    r"\b(?:cockroach|periplaneta|sex[\s\-]?(?:chromosome|chromosomes|linked|determination|ratio|organs?|hormone|cell|reproduction)|"
    r"asexual|bisexual|unisexual|sexual\s+reproduction|homozygous|homologous|homogeneous|homopolymer|homolytic|"
    r"titration|titrant|titanium|title|subtitle|class|classic|classify|classification|pass|passage|passive|bypass|compass|mass|glass|grass|brass|"
    r"analysis|analyse|analyze|analog|anatomy|anaphase|assess|assessment|assign|assignment|assist|assistant|associate|assume|assumption|assimilat\w+|"
    r"dickinson|scrotum|testis|testes|ovary|uterus|gamete|zygote|embryo|placenta|menstrual|sperm|ovum|lactation)\b"
    r")"
)

# Normal casual teasing/banter words that are 100% ALLOWED in Indian groups (NEVER treat as gali!)
_CASUAL_BANTER_RE = re.compile(
    r"(?i)\b(?:pagal|paagal|pagli|pagla|pagalpan|bewakoof|bevakoof|bewkuf|nalayak|naalayak|"
    r"gadha|gadhe|gadhi|ullu|idiot|stupid|dumb|moron|fool|foolish|nonsense|bakwas|bakwaas|"
    r"buddhu|budhu|dhakkan|chomu|chapri|chhapri|nibba|nibbi|mental|psycho|crazy|mad|insane|"
    r"loser|noob|bot|chup|shut\s*up|damn|hell|crap|wtf|shit|bullshit|trash|ugly|boring|"
    r"sale|saala|saale|sala|kutta|kutte|kutti|kutiya|kamina|kamine|kaminey|tatti|suar|bakchodi|aukat)\b|"
    r"(?:पागल|पगली|पगला|बेवकूफ|नालायक|गधा|गधे|उल्लू|बकवास|बुद्धू|ढक्कन|चुप|साला|साले|कुत्ता|कुत्ते|कुत्ती|कमीना|कमीने|सुअर|औकात)"
)


def _strip_accents_and_invisibles(raw: str) -> str:
    s = unicodedata.normalize("NFKC", str(raw or ""))
    s = _INVISIBLE_RE.sub("", s)
    out_chars: list[str] = []
    for ch in s:
        if unicodedata.category(ch) == "Mn" and ord(ch) < 0x0900:
            continue
        out_chars.append(ch)
    return "".join(out_chars)


def _collapse_spaced_letters(text: str) -> str:
    """Turn `b s d k`, `f u c k`, `b / c`, `c.h.u.t`, `ch o m u` into compact words while preserving normal text."""
    def _join_run(m: re.Match) -> str:
        letters = re.findall(r"[A-Za-z0-9@$!]", m.group(0))
        return "".join(letters)

    s = re.sub(r"(?<!\w)[A-Za-z](?:[\s]*[/*._\-~^#\\]+[\s]*[A-Za-z0-9@$!])+(?!\w)", _join_run, text)
    s = re.sub(r"(?<!\w)[A-Za-z]{2}(?:\s+[A-Za-z]){2,}(?!\w)", _join_run, s)
    s = re.sub(r"(?<!\w)(?:[A-Za-z]\s+){2,}[A-Za-z](?!\w)", _join_run, s)
    return s


def _deobfuscate_token(tok: str) -> str:
    if _SAFE_SLASH_RE.match(tok):
        return tok.lower()
    if not re.search(r"[A-Za-z]", tok):
        return tok.lower()
    t = tok.lower()
    t = re.sub(r"[/*._\-~^#`'\"]+", "", t)
    if re.search(r"[0134578@$!+|]", t):
        t = t.translate(_LEET_MAP)
    return t


def normalize_for_profanity(raw: str) -> tuple[str, str, str]:
    base = _strip_accents_and_invisibles(raw)
    no_urls = _URL_RE.sub(" ", base)
    plain = re.sub(r"\s+", " ", no_urls).strip().lower()

    collapsed = _collapse_spaced_letters(no_urls)
    raw_tokens = re.findall(r"[A-Za-z0-9@$!+|/*._\-~^#\\]+|[\u0900-\u097F]+", collapsed)
    norm_tokens = [_deobfuscate_token(tok) for tok in raw_tokens]
    deobf = " ".join(t for t in norm_tokens if t)
    squashed = re.sub(r"(.)\1+", r"\1", deobf)
    return plain, deobf, squashed


# ==============================================================================
# 2. LAYER 1: INSTANT (<3ms) HARD PROFANITY & MANUAL BANNED-WORD ENGINE
# ==============================================================================
_INSTANT_EXPLICIT_PATTERNS: tuple[re.Pattern, ...] = (
    # Hindi / Hinglish HARD slurs only (full, stretched, half/short, leetspeak, symbol-stripped)
    re.compile(r"\b(?:madarchod\w*|maderchod\w*|mdrchod|madrchd|mdrchd|maderchd)\b"),
    re.compile(r"\b(?:bhenchod\w*|behenchod\w*|bhainchod\w*|bhnchod\w*|bhncd|bhenchd|behenchd)\b"),
    re.compile(r"\b(?:bhosdi\w*|bhosd\w*|bhosad\w*|bsdk|bhsdk|bhosdk)\b"),
    re.compile(r"\b(?:chutiya\w*|chutiye|chutiyapa|chutya|chtya|chutad|chutmar\w*|chudwa\w*|chudai|chodu|chodna|chodega|chodo)\b"),
    re.compile(r"\b(?:gandu\w*|gaandu\w*|gaand\w*|gandmara|gandmasti|gandfaad|gandfat\w*)\b"),
    re.compile(r"\b(?:lodu\w*|lauda\w*|laude\w*|lavda\w*|lavde\w*|lund\w*|lnd\w*|lwda|lwde)\b"),
    re.compile(r"\b(?:randi\w*|raandi\w*|randwa|randikhana|chinal|chinaal|chhinal)\b"),
    re.compile(r"\b(?:bkl|mkc|tmkc|bkmkb|mkb|pkmkb|bklol)\b"),
    re.compile(r"\b(?:haramzad\w*|haraamzad\w*|haramkhor\w*|suar\s*ki\s*aulad|kutte\s*ki\s*aulad)\b"),
    re.compile(r"\b(?:maa\s*ki\s*chut|teri\s*maa\s*ki\s*(?:chut|gand|gaand)|behen\s*ke\s*lode|bhen\s*ke\s*lode|maa\s*chuda\w*|bhen\s*chuda\w*)\b"),
    re.compile(r"\b(?:jhatu|jhaatu|jhantu|jhaantu|jhaat\s*ke)\b"),
    # English HARD explicit slurs only
    re.compile(r"\b(?:fuck\w*|fuk\w*|fck\w*|fvck\w*|phuck\w*|motherfuck\w*|mofo)\b"),
    re.compile(r"\b(?:bitch\w*|btch\w*)\b"),
    re.compile(r"\b(?:asshole\w*|arsehole\w*|bastard\w*|cunt\w*|whore\w*|slut\w*|dickhead\w*|cocksuck\w*)\b"),
    re.compile(r"\b(?:suck\s+my\s+(?:dick|cock|balls)|eat\s+my\s+ass)\b"),
    # Devanagari HARD explicit profanity only
    re.compile(r"(?:मादरचोद|मदरचोद|बहनचोद|भेनचोद|भोसड़ी|भोसडी|भोसद|चूतिया|चूतिए|चूत|गांडू|गांड|लौड़ा|लौड़े|लंड|रंडी|हरामजाद|हरामखोर)"),
)

# Censored star/slash/symbol hard slurs on raw text (`f***`, `f*ck`, `m*c`, `b*c`, `ch*t`, `l*nd`, `g*nd`, `b**dk`, `r*ndi`)
_INSTANT_CENSORED_RAW_RE = re.compile(
    r"(?i)(?<!\w)(?:"
    r"f[\*\#\@\$\!]{2,4}(?:k|ing|er|ed)?|"
    r"f[\*\#\@\$\!\/\\_\-\.]{1,3}(?:c?k|u?ck|k)|"
    r"b[\*\#\@\$\!\/\\_\-\.]{1,2}t?ch|"
    r"c[\*\#\@\$\!\/\\_\-\.]{1,2}nt|"
    r"ch[\*\#\@\$\!\/\\_\-\.]{1,3}t(?:i?ya|e)?|"
    r"m[\*\#\@\$\!\\_\-]{1,2}c|"
    r"b[\*\#\@\$\!\\_\-]{1,2}c|"
    r"b[\*\#\@\$\!\/\\_\-\.]{1,2}s[\*\#\@\$\!\/\\_\-\.]{0,2}d[\*\#\@\$\!\/\\_\-\.]{0,2}k|"
    r"b[\*\#\@\$\!\/\\_\-\.]{1,2}k[\*\#\@\$\!\/\\_\-\.]{1,2}l|"
    r"m[\*\#\@\$\!\/\\_\-\.]{1,2}k[\*\#\@\$\!\/\\_\-\.]{1,2}c|"
    r"l[\*\#\@\$\!\/\\_\-\.]{1,2}n?d|"
    r"g[\*\#\@\$\!\/\\_\-\.]{1,2}n?d(?:u)?|"
    r"r[\*\#\@\$\!\/\\_\-\.]{1,2}nd(?:i|y)|"
    r"m[\*\#\@\$\!\/\\_\-\.]{1,3}d[\*\#\@\$\!\/\\_\-\.]{0,2}r[\*\#\@\$\!\/\\_\-\.]{0,2}ch[\*\#\@\$\!\/\\_\-\.]{0,2}d|"
    r"bh[\*\#\@\$\!\/\\_\-\.]{1,3}n[\*\#\@\$\!\/\\_\-\.]{0,2}ch[\*\#\@\$\!\/\\_\-\.]{0,2}d|"
    r"bh[\*\#\@\$\!\/\\_\-\.]{1,3}sd(?:i|k|e)?"
    r")(?!\w)"
)

_SLASH_SHORT_GALI_RE = re.compile(r"(?i)(?<!\w)(?:m\s*[/\\*]+\s*c|b\s*[/\\*]+\s*c)(?!\w)")
_MATH_RATIO_RE = re.compile(r"(?i)(?:a\s*/\s*b|c\s*/\s*d|=|Δ|delta|triangle|angle|ratio|side|line|prove|find|sin|cos|tan|cm|mm)")


def match_manual_banned_words(message_text: str, words: list[str]) -> str | None:
    """Match owner's manual `/addban` words on BOTH plain AND symbol/leetspeak/spaced normalized text."""
    if not message_text or not words:
        return None
    plain, deobf, squashed = normalize_for_profanity(message_text)

    for word in words:
        w_raw = str(word or "").strip()
        if not w_raw:
            continue
        w_cf = w_raw.casefold()
        if re.search(rf"(?<!\w){re.escape(w_cf)}(?!\w)", plain):
            return w_raw
        _, w_deobf, w_sq = normalize_for_profanity(w_raw)
        if w_deobf and len(w_deobf) >= 2 and re.search(rf"(?<!\w){re.escape(w_deobf)}(?!\w)", deobf):
            if len(w_deobf) <= 2 and _STUDY_CONTEXT_RE.search(plain):
                continue
            return w_raw
        if w_sq and len(w_sq) >= 4 and re.search(rf"(?<!\w){re.escape(w_sq)}(?!\w)", squashed):
            return w_raw
    return None


def check_instant_ai_profanity(message_text: str) -> tuple[bool, str]:
    """Layer 1 (<3ms): Catch ONLY unmistakable hard explicit or symbol-disguised profanity."""
    if not message_text or len(message_text.strip()) < 2:
        return False, ""

    base = _strip_accents_and_invisibles(message_text)
    no_urls = _URL_RE.sub(" ", base)
    plain, deobf, squashed = normalize_for_profanity(no_urls)

    # 1. Explicit censored hard slurs on raw text (`f***`, `ch*t`, `m*c`, `b*c`, `l*nd`, `g*nd`, `r*ndi`)
    m_cens = _INSTANT_CENSORED_RAW_RE.search(no_urls)
    if m_cens:
        tok = m_cens.group(0).strip()
        if not _SAFE_SLASH_RE.match(tok) and not (tok.lower() in ("b.c", "m.c", "b/c", "m/c") and _MATH_RATIO_RE.search(no_urls)):
            return True, f"disguised_profanity:{tok[:24]}"

    # 2. Check `m/c`, `b/c`, `m/*c`, `b/*c` when NOT inside a math/physics ratio or formula
    if _SLASH_SHORT_GALI_RE.search(no_urls) and not _MATH_RATIO_RE.search(no_urls) and not _STUDY_CONTEXT_RE.search(no_urls):
        return True, "disguised_short_slur"

    # 3. Unambiguous hard patterns on both de-obfuscated AND repeat-squashed text
    safe_stripped_deobf = _STUDY_CONTEXT_RE.sub(" ", deobf)
    safe_stripped_sq = _STUDY_CONTEXT_RE.sub(" ", squashed)

    for pat in _INSTANT_EXPLICIT_PATTERNS:
        m = pat.search(safe_stripped_deobf)
        if m:
            return True, f"explicit:{m.group(0)[:24]}"
        m2 = pat.search(safe_stripped_sq)
        if m2 and len(m2.group(0)) >= 4:
            return True, f"stretched:{m2.group(0)[:24]}"

    return False, ""


# ==============================================================================
# 3. LAYER 2: STRICT HARD-ABUSE-ONLY AI CLASSIFIER (NEVER FLAGS CASUAL BANTER!)
# ==============================================================================
# Pre-filter triggers Layer 2 AI ONLY on genuine hard-slur abbreviations, half-words, sexual/vulgar words,
# or maa-behen family abuse — NEVER on casual banter like pagal, bewakoof, nalayak, saala, kutta, idiot, wtf!
_AI_SUSPICIOUS_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:mc|bc|mf|stfu|chut|chud|gand|lund|laud|lavd|rand|bsdk|bkl|mkc|"
    r"harami|haraami|bakchod|chodu|chod|hijda|hijra|chakka|"
    r"dick|cock|pussy|boobs|porn|nude|nanga|nangi|fck|fuk|fk|btch|cnt|dck|mthrfkr|mofo|bstrd)\b|"
    r"\b(?:teri\s+(?:maa|ma|bhen|behen|didi)|apni\s+(?:maa|bhen|behen)|baap\s+ko\s+(?:bol|bhej)|maa\s+behen)\b|"
    # Spaced 2-letter `m c` or `b c`
    r"(?<!\w)(?:m\s+c|b\s+c)(?!\w)|"
    # Censored/starred stems with 2+ mask chars (`x**y`, `a###`) — avoids math like `x^2`, `a*b`, `m*g`!
    r"(?<!\w)[A-Za-z]{1,4}[\*\#]{2,}[A-Za-z0-9\*\#]{0,6}(?!\w)|"
    # Devanagari hard-slur / family-abuse roots ONLY (NO पागल/बेवकूफ/साला/कुत्ता!)
    r"(?:हरामी|बकचोद|चोद|नंगा|नंगी|तेरी\s+माँ|तेरी\s+बहन)"
    r")"
)

_AI_SYSTEM_PROMPT = (
    "You are an ultra-strict HARD PROFANITY & GALI classifier for an Indian NEET/JEE student Telegram group "
    "(Hindi, Hinglish, and English).\n\n"
    "ONLY mark abusive=true for GENUINE HARD PROFANITY / VULGAR GALI / SEXUAL SLURS / MAA-BEHEN ABUSE:\n"
    "- Hindi/Hinglish hard galis & their half/short/symbol-disguised forms: madarchod, bhenchod, bsdk, bkl, mkc, tmkc, "
    "chutiya, chut, chudai, lund, lauda, lodu, gandu, gaand, randi, haramzada, bc/mc used as gali (e.g. 'abe bc', 'tu mc hai', 'b/c', 'm*c'), "
    "maa-behen family insults ('teri maa ki', 'teri behen ki').\n"
    "- English hard slurs & censored forms: fuck, f***, motherfucker, bitch, asshole, bastard, cunt, whore, slut, dick, cock, pussy, stfu.\n\n"
    "STRICT ZERO-FALSE-POSITIVE RULE (MUST return abusive=false):\n"
    "1) Normal everyday Indian teasing & mild banter is 100% ALLOWED — NEVER flag: "
    "pagal, paagal, pagli, bewakoof, nalayak, gadha, ullu, idiot, stupid, dumb, bakwas, chup, shut up, "
    "mental, psycho, loser, noob, buddhu, dhakkan, kamina, kutta, saala, sale, damn, hell, crap, wtf, shit, bullshit!\n"
    "2) ALL academic/NEET/JEE science/math terms MUST return abusive=false: "
    "Q=mcΔT, E=mc², triangle ABC, side BC, 200 BC, MCQ, cockroach, sex chromosomes, sexual reproduction, homozygous, titration, class, pass, analysis, a/b = b/c.\n\n"
    'Reply ONLY with strict JSON (no markdown, no extra text): {"abusive": true/false, "confidence": 0-100, "reason": "short 3-5 word reason"}'
)

_AI_CACHE: OrderedDict[str, tuple[float, bool, int, str]] = OrderedDict()
_AI_CACHE_MAX = 512
_AI_CACHE_TTL = 600.0


def needs_ai_profanity_check(message_text: str) -> bool:
    """Fast (<1ms) gate: returns True ONLY if the message has genuine hard-profanity cues."""
    if not message_text:
        return False
    base = _strip_accents_and_invisibles(message_text)
    no_urls = _URL_RE.sub(" ", base).strip()
    if len(no_urls) < 2:
        return False

    # Strip known safe study phrases & casual banter words before checking hard-slur cues!
    cleaned = _STUDY_CONTEXT_RE.sub(" ", no_urls)
    cleaned = _CASUAL_BANTER_RE.sub(" ", cleaned)
    tokens = cleaned.split()
    filtered_tokens = [t for t in tokens if not _SAFE_SLASH_RE.match(t.strip(".,;:!?()[]"))]
    probe = " ".join(filtered_tokens).strip()
    if len(probe) < 2:
        return False

    return bool(_AI_SUSPICIOUS_RE.search(probe))


def _call_fast_ai_classifier_sync(text_snippet: str) -> tuple[bool, int, str]:
    """High-accuracy Groq JSON classification with router fallback."""
    raw_out = ""
    user_prompt = f"Message to classify:\n{text_snippet[:420]}"
    messages = [
        {"role": "system", "content": _AI_SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]

    try:
        from app.services.groq_ai import groq_chat_completion
        for mdl in ("openai/gpt-oss-20b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"):
            try:
                resp = groq_chat_completion(
                    messages=messages,
                    model=mdl,
                    temperature=0.0,
                    max_completion_tokens=90,
                )
                cand = str(resp.choices[0].message.content or "").strip()
                if cand:
                    raw_out = cand
                    break
            except Exception:
                continue
    except Exception:
        pass

    if not raw_out:
        try:
            from app.services.ai_provider_router import ask_ai
            raw_out = str(ask_ai(user_prompt, system_prompt=_AI_SYSTEM_PROMPT) or "").strip()
        except Exception as exc:
            logger.debug("AI profanity classifier skipped cleanly: %s", exc)
            return False, 0, ""

    m_js = re.search(r"\{[^{}]*\}", raw_out, re.S)
    if not m_js:
        return False, 0, ""
    try:
        data = json.loads(m_js.group(0))
        abusive = bool(data.get("abusive", False))
        conf = int(float(data.get("confidence", 0) or 0))
        reason = str(data.get("reason") or "AI profanity detected").strip()[:60]
        return abusive, max(0, min(100, conf)), reason
    except Exception:
        return False, 0, ""


async def check_ai_profanity_context(message_text: str, *, min_confidence: int = 92) -> tuple[bool, str]:
    """Layer 2: Context-aware Smart AI check with 2.4s hard timeout, LRU cache & strict >=92% confidence gate."""
    if not needs_ai_profanity_check(message_text):
        return False, ""

    plain, _, _ = normalize_for_profanity(message_text)
    cache_key = plain[:220]
    now = time.monotonic()

    cached = _AI_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _AI_CACHE_TTL:
        _AI_CACHE.move_to_end(cache_key)
        _, is_ab, conf, rsn = cached
        return (is_ab and conf >= min_confidence), (f"ai:{rsn}" if (is_ab and conf >= min_confidence) else "")

    try:
        is_ab, conf, rsn = await asyncio.wait_for(
            asyncio.to_thread(_call_fast_ai_classifier_sync, message_text[:450]),
            timeout=2.4,
        )
    except asyncio.TimeoutError:
        logger.debug("AI profanity classifier timed out (2.4s) — skipping safely.")
        return False, ""
    except Exception as exc:
        logger.debug("AI profanity classifier error: %s", exc)
        return False, ""

    _AI_CACHE[cache_key] = (now, is_ab, conf, rsn)
    _AI_CACHE.move_to_end(cache_key)
    while len(_AI_CACHE) > _AI_CACHE_MAX:
        _AI_CACHE.popitem(last=False)

    if is_ab and conf >= min_confidence:
        return True, f"ai:{rsn or 'profanity'}"
    return False, ""


# ==============================================================================
# 4. SMART BAN-LIST AUDITOR (REMOVES AI-COVERED & NON-ABUSE WORDS FROM DB!)
# ==============================================================================
_BANLIST_AUDIT_PROMPT = (
    "You are auditing a manual banned_words list for an Indian NEET/JEE Telegram group that ALREADY has "
    "a 2-layer Smart AI Profanity Guard enabled.\n"
    "For each input word/phrase, classify it into EXACTLY ONE category:\n"
    '- "ai_covered": ANY Hindi/Hinglish/English/Devanagari cuss word, hard gali, vulgar/sexual slur, '
    "or obfuscated/short form (because the Smart AI Profanity Guard ALREADY auto-detects these!).\n"
    '- "not_abuse": ANY casual teasing, mild insult, everyday Hinglish/English banter, or normal word '
    "(e.g. pagal, bewakoof, nalayak, gadha, idiot, stupid, bakwas, chup, saala, kutta, kamina, chomu, "
    "chapri, nibba, mental, loser, wtf, shit, bullshit, study words, normal words) — MUST BE REMOVED.\n"
    '- "keep": ONLY genuinely harmful non-profane spam/scam/competitor keywords that are NOT casual words '
    "and NOT standard profanity.\n\n"
    'Reply ONLY with strict JSON mapping each exact input string to "ai_covered", "not_abuse", or "keep". '
    'Example: {"pagal": "not_abuse", "madarchod": "ai_covered", "telegram_scam_promo": "keep"}'
)


def _ai_audit_remaining_words_sync(words: list[str]) -> dict[str, str]:
    """Batch-classify remaining manual words via fast Groq/Router LLM."""
    if not words:
        return {}
    out: dict[str, str] = {}
    for i in range(0, len(words), 35):
        chunk = words[i : i + 35]
        user_msg = "Classify every word in this JSON list:\n" + json.dumps(chunk, ensure_ascii=False)
        messages = [
            {"role": "system", "content": _BANLIST_AUDIT_PROMPT},
            {"role": "user", "content": user_msg},
        ]
        raw_out = ""
        try:
            from app.services.groq_ai import groq_chat_completion
            for mdl in ("openai/gpt-oss-20b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"):
                try:
                    resp = groq_chat_completion(
                        messages=messages,
                        model=mdl,
                        temperature=0.0,
                        max_completion_tokens=700,
                    )
                    cand = str(resp.choices[0].message.content or "").strip()
                    if cand:
                        raw_out = cand
                        break
                except Exception:
                    continue
        except Exception:
            pass

        if not raw_out:
            try:
                from app.services.ai_provider_router import ask_ai
                raw_out = str(ask_ai(user_msg, system_prompt=_BANLIST_AUDIT_PROMPT) or "").strip()
            except Exception:
                continue

        m_js = re.search(r"\{.*\}", raw_out, re.S)
        if not m_js:
            continue
        try:
            parsed = json.loads(m_js.group(0))
            if isinstance(parsed, dict):
                low_map = {str(k).strip().casefold(): str(v).strip().lower() for k, v in parsed.items()}
                for w in chunk:
                    verdict = low_map.get(w.strip().casefold(), "")
                    if verdict in ("ai_covered", "not_abuse", "keep"):
                        out[w] = verdict
        except Exception:
            continue
    return out


async def audit_manual_banlist(words: list[str], *, use_ai: bool = True) -> dict[str, list[str]]:
    """Classify all manual `banned_words` into `remove_ai_covered`, `remove_not_abuse`, and `keep_custom`."""
    remove_ai: list[str] = []
    remove_non_abuse: list[str] = []
    unknown: list[str] = []

    for w in words:
        s = str(w or "").strip()
        if not s:
            continue
        # 1. Local instant check: already auto-detected by our Smart AI Profanity Guard?
        hit_l1, _ = check_instant_ai_profanity(s)
        if hit_l1 or needs_ai_profanity_check(s):
            remove_ai.append(s)
            continue
        # 2. Local instant check: casual banter / mild teasing / safe study word (NOT hard abuse)?
        plain, deobf, _ = normalize_for_profanity(s)
        if (
            _CASUAL_BANTER_RE.search(s)
            or _CASUAL_BANTER_RE.search(plain)
            or _CASUAL_BANTER_RE.search(deobf)
            or _STUDY_CONTEXT_RE.search(s)
            or _SAFE_SLASH_RE.match(s)
        ):
            remove_non_abuse.append(s)
            continue
        unknown.append(s)

    keep_custom: list[str] = []
    if unknown and use_ai:
        try:
            ai_map = await asyncio.wait_for(
                asyncio.to_thread(_ai_audit_remaining_words_sync, unknown),
                timeout=18.0,
            )
        except Exception as exc:
            logger.debug("AI banlist batch audit skipped: %s", exc)
            ai_map = {}

        for w in unknown:
            verdict = ai_map.get(w, "keep")
            if verdict == "ai_covered":
                remove_ai.append(w)
            elif verdict == "not_abuse":
                remove_non_abuse.append(w)
            else:
                keep_custom.append(w)
    else:
        keep_custom.extend(unknown)

    return {
        "remove_ai_covered": remove_ai,
        "remove_not_abuse": remove_non_abuse,
        "keep_custom": keep_custom,
    }
