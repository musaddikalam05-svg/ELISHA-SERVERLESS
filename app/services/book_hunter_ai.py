# -*- coding: utf-8 -*-
"""ELISHA AI Book & PDF Hunter + Real-Time Group Library Engine (v3.0 — Pure English).

Upgrades in v3.0:
  1. Instant Real-Time PDF Indexing (`upsert_group_pdf`) + Cache Auto-Invalidation:
     Newly uploaded group PDFs become searchable in /books within 1 second.
  2. Live Deleted-PDF Auto-Pruning (`verify_and_prune_deleted_pdfs` + `delete_group_pdf`):
     - Fast single-RPC batch check via Telethon removes deleted group PDFs BEFORE
       showing /books results.
     - Automatic DB cleanup whenever Telegram reports a deleted/missing message.
  3. Smarter AI Group Library Search:
     - Typo-tolerant fuzzy scoring + Indian NEET/JEE/NCERT synonym intelligence
       + AI semantic query normalization + smart subject classification.
     - Hard distinctive-token accuracy gate for /find (zero unrelated junk).
  4. Multi-Engine Web + Whole Public Telegram Hunter for /find.
  5. 100% pure English messages and error strings throughout.
"""
from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass, field
from difflib import SequenceMatcher
import html
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import time
from typing import Any
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import httpx

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
INDEX_DB = PROJECT_ROOT / "pdf_index.db"
TARGET_CHAT_ID = -1004424008724

MAX_DOWNLOAD_MB = 45
MAX_DOWNLOAD_BYTES = MAX_DOWNLOAD_MB * 1024 * 1024
HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/128.0.0.0 Mobile Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}

_TELETHON_LOCK = asyncio.Lock()
_VERIFIED_ALIVE_CACHE: dict[int, float] = {}
_VERIFIED_ALIVE_TTL = 180.0  # Re-verify a message ID at most once every 3 minutes

# ==============================================================================
# ACADEMIC SYNONYMS, GENERIC WORDS & SUBJECT DEFINITIONS
# ==============================================================================
ACADEMIC_SYNONYMS: dict[str, list[str]] = {
    "skc": ["skc", "saleem", "saleem sir", "saleem ahmed"],
    "saleem": ["saleem", "saleem sir", "skc"],
    "hcv": ["hc verma", "h c verma", "verma", "concepts of physics"],
    "hc verma": ["hc verma", "h c verma", "hcv", "concepts of physics"],
    "dcp": ["dc pandey", "d c pandey", "pandey", "understanding physics"],
    "dc pandey": ["dc pandey", "d c pandey", "dcp", "understanding physics"],
    "msc": ["ms chouhan", "m s chouhan", "chouhan"],
    "ms chouhan": ["ms chouhan", "m s chouhan", "msc", "chouhan"],
    "n awasthi": ["n awasthi", "narendra awasthi", "awasthi"],
    "awasthi": ["n awasthi", "narendra awasthi", "awasthi"],
    "vk jaiswal": ["vk jaiswal", "v k jaiswal", "jaiswal"],
    "jaiswal": ["vk jaiswal", "v k jaiswal", "jaiswal"],
    "jd lee": ["jd lee", "j d lee", "concise inorganic"],
    "irodov": ["irodov", "i e irodov"],
    "mtg": ["mtg", "fingertips", "ncert at your fingertips"],
    "fingertips": ["fingertips", "mtg", "ncert at your fingertips"],
    "punch": ["punch", "ncert punch", "pw ncert punch"],
    "trueman": ["trueman", "truemans", "elementary biology"],
    "campbell": ["campbell", "campbell biology"],
    "cengage": ["cengage", "bm sharma", "g tewani"],
    "errorless": ["errorless", "uss", "universal self scorer"],
    "med easy": ["med easy", "medeasy"],
    "medeasy": ["medeasy", "med easy"],
    "sl arora": ["sl arora", "s l arora", "arora"],
    "op tandon": ["op tandon", "o p tandon", "tandon"],
    "rd sharma": ["rd sharma", "r d sharma"],
    "krotov": ["krotov", "ss krotov"],
    "black book": ["black book", "vikas gupta"],
    "thermo": ["thermodynamics", "thermo", "thermal"],
    "electro": ["electrostatics", "electrochemistry", "electromagnetism"],
    "organic": ["organic", "goc", "hydrocarbon", "aldehyde", "ketone", "amine"],
    "inorganic": ["inorganic", "p block", "d block", "coordination", "periodic"],
    "bio": ["biology", "botany", "zoology", "bio"],
    "phy": ["physics", "phy"],
    "chem": ["chemistry", "chem"],
    "pyq": ["pyq", "previous year", "past year", "36 years", "37 years", "38 years"],
    "mr sir": ["mr sir", "manish raj", "medeasy"],
    "pankaj sir": ["pankaj sir", "pankaj sijairya"],
    "rj sir": ["rj sir", "rajwant sir"],
    "alakh": ["alakh", "alakh pandey"],
    "tarun sir": ["tarun sir"],
    "md sir": ["md sir", "manish dubey"],
    "vipin sir": ["vipin sir", "vipin sharma"],
    "samapti": ["samapti", "samapti mam"],
    "handbook": ["handbook", "formula", "short notes", "mind map"],
    "mindmap": ["mind map", "mindmap", "short notes", "revision"],
    "allen": ["allen", "allen module", "allen handbook", "allen race", "allen ncr"],
    "aakash": ["aakash", "aakash module", "catalyst", "momentum"],
    "pw": ["pw", "physics wallah", "yakeen", "lakshya", "arjuna"],
}

_STOPWORDS = {
    "pdf", "book", "books", "free", "download", "link", "send", "me", "give",
    "find", "search", "for", "the", "and", "of", "in", "to", "by", "with",
    "file", "full", "complete", "latest", "new", "edition", "dm", "please",
    "pls", "plz", "elisha", "from", "get", "all", "best", "top", "online",
    "read", "direct", "original", "need", "want", "show",
}

GENERIC_ACADEMIC_WORDS = {
    "physics", "phy", "chemistry", "chem", "biology", "bio", "botany", "zoology",
    "math", "maths", "mathematics", "science", "general",
    "neet", "jee", "main", "mains", "advanced", "adv", "cbse", "board", "exam", "ug",
    "class", "cls", "std", "grade", "11", "12", "11th", "12th", "xi", "xii",
    "part", "vol", "volume", "chapter", "unit", "set", "series", "level",
    "question", "questions", "bank", "booklet", "handbook", "module", "modules",
    "notes", "short", "revision", "formula", "sheet", "dpp", "test", "mock",
    "paper", "papers", "pyq", "pyqs", "previous", "year", "years", "solved",
    "solution", "solutions", "answer", "key", "practice", "problems", "mcq", "mcqs",
    "guide", "manual", "textbook", "material", "study", "package", "course",
    "sir", "mam", "maam", "madam", "dr", "prof", "teacher", "author", "publication",
    "publications", "pub", "press", "india", "indian", "english", "hindi",
    "pw", "physicswallah", "wallah", "allen", "aakash", "akash", "resonance",
    "fiitjee", "vedantu", "unacademy", "motion", "byjus", "arihant", "disha",
    "oswaal", "pearson", "cengage", "mcgraw", "grb", "pradeep", "dinesh",
    "2021", "2022", "2023", "2024", "2025", "2026", "2027", "2028",
    "1st", "2nd", "3rd", "4th", "one", "two", "first", "second", "both",
    "updated", "revised", "color", "colour", "handwritten", "typed", "scanned",
    "ncert", "exemplar",
}

SUBJECT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "physics": (
        "physics", "phy", "hc verma", "hcv", "dc pandey", "dcp", "irodov", "krotov",
        "sl arora", "mr sir", "saleem", "skc", "rj sir", "kinematics", "mechanics",
        "electrostatics", "optics", "magnetism", "gravitation", "rotational",
        "modern physics", "waves", "shm", "current electricity", "semiconductor",
        "laws of motion", "work energy", "fluid", "capacitor", "emi", "ac circuit",
    ),
    "chemistry": (
        "chemistry", "chem", "organic", "inorganic", "physical chem", "ms chouhan",
        "awasthi", "jaiswal", "jd lee", "op tandon", "pankaj sir", "goc", "mole",
        "equilibrium", "electrochemistry", "kinetics", "coordination", "p block",
        "d block", "f block", "hydrocarbon", "biomolecules", "aldehyde", "ketone",
        "haloalkane", "alcohol", "phenol", "ether", "amine", "atomic structure",
        "chemical bonding", "periodic", "solutions", "metallurgy",
    ),
    "biology": (
        "biology", "bio", "botany", "zoology", "trueman", "campbell", "genetics",
        "cell", "plant", "animal", "human physiology", "ecology", "evolution",
        "biotechnology", "reproduction", "morphology", "anatomy", "photosynthesis",
        "respiration", "microbes", "neural", "endocrine", "digestion", "breathing",
        "circulation", "excretion", "locomotion", "diversity", "taxonomy", "fungi",
        "samapti", "tarun sir", "md sir", "vipin sir",
    ),
    "maths": (
        "math", "maths", "mathematics", "calculus", "algebra", "trigonometry",
        "geometry", "rd sharma", "black book", "vectors", "matrices",
        "probability", "integration", "differentiation",
    ),
    "ncert": ("ncert", "exemplar", "ncr", "fingertips", "punch"),
    "pyq": (
        "pyq", "previous year", "test", "mock", "nta", "abhyas", "rts", "aits",
        "fts", "aiats", "nbts", "paper", "allen", "aakash", "yakeen", "module",
        "race", "dpp", "sheet",
    ),
}

NCERT_OFFICIAL_CATALOG: list[dict[str, str]] = [
    {
        "title": "NCERT Physics Class 11 Part 1 (Official Free PDF)",
        "keywords": "ncert physics class 11 xi part 1 units motion laws work energy gravitation",
        "pdf_url": "https://ncert.nic.in/textbook/pdf/keph101.pdf",
        "source_url": "https://ncert.nic.in/textbook.php?keph1=0-7",
        "subject": "physics",
        "cls": "11",
    },
    {
        "title": "NCERT Physics Class 11 Part 2 (Thermal, Thermodynamics, Waves)",
        "keywords": "ncert physics class 11 xi part 2 solids fluids thermal thermodynamics kinetic oscillations waves",
        "pdf_url": "https://ncert.nic.in/textbook/pdf/keph204.pdf",
        "source_url": "https://ncert.nic.in/textbook.php?keph2=0-7",
        "subject": "physics",
        "cls": "11",
    },
    {
        "title": "NCERT Physics Class 12 Part 1 (Electrostatics, Current, Magnetism, EMI)",
        "keywords": "ncert physics class 12 xii part 1 electric charges electrostatics capacitor current magnetism emi ac",
        "pdf_url": "https://ncert.nic.in/textbook/pdf/leph101.pdf",
        "source_url": "https://ncert.nic.in/textbook.php?leph1=0-8",
        "subject": "physics",
        "cls": "12",
    },
    {
        "title": "NCERT Physics Class 12 Part 2 (Optics, Dual Nature, Atoms, Nuclei, Semiconductors)",
        "keywords": "ncert physics class 12 xii part 2 ray optics wave optics dual nature atoms nuclei semiconductor",
        "pdf_url": "https://ncert.nic.in/textbook/pdf/leph201.pdf",
        "source_url": "https://ncert.nic.in/textbook.php?leph2=0-6",
        "subject": "physics",
        "cls": "12",
    },
    {
        "title": "NCERT Chemistry Class 11 Part 1 (Mole, Atom, Bonding, Thermodynamics, Equilibrium)",
        "keywords": "ncert chemistry class 11 xi part 1 basic concepts structure atom periodic bonding thermodynamics equilibrium",
        "pdf_url": "https://ncert.nic.in/textbook/pdf/kech101.pdf",
        "source_url": "https://ncert.nic.in/textbook.php?kech1=0-6",
        "subject": "chemistry",
        "cls": "11",
    },
    {
        "title": "NCERT Chemistry Class 11 Part 2 (Redox, GOC, Organic, Hydrocarbons)",
        "keywords": "ncert chemistry class 11 xi part 2 redox organic chemistry goc hydrocarbons",
        "pdf_url": "https://ncert.nic.in/textbook/pdf/kech202.pdf",
        "source_url": "https://ncert.nic.in/textbook.php?kech2=0-3",
        "subject": "chemistry",
        "cls": "11",
    },
    {
        "title": "NCERT Chemistry Class 12 Part 1 (Solutions, Electrochemistry, Kinetics, d/f Block, Coordination)",
        "keywords": "ncert chemistry class 12 xii part 1 solutions electrochemistry chemical kinetics d f block coordination",
        "pdf_url": "https://ncert.nic.in/textbook/pdf/lech101.pdf",
        "source_url": "https://ncert.nic.in/textbook.php?lech1=0-5",
        "subject": "chemistry",
        "cls": "12",
    },
    {
        "title": "NCERT Chemistry Class 12 Part 2 (Haloalkanes, Alcohols, Aldehydes, Amines, Biomolecules)",
        "keywords": "ncert chemistry class 12 xii part 2 haloalkanes alcohols phenols ethers aldehydes ketones amines biomolecules",
        "pdf_url": "https://ncert.nic.in/textbook/pdf/lech201.pdf",
        "source_url": "https://ncert.nic.in/textbook.php?lech2=0-5",
        "subject": "chemistry",
        "cls": "12",
    },
    {
        "title": "NCERT Biology Class 11 (Living World, Plant Kingdom, Cell, Plant & Human Physiology)",
        "keywords": "ncert biology class 11 xi botany zoology living world biological classification plant kingdom animal morphology anatomy cell photosynthesis respiration physiology",
        "pdf_url": "https://ncert.nic.in/textbook/pdf/kebo101.pdf",
        "source_url": "https://ncert.nic.in/textbook.php?kebo1=0-19",
        "subject": "biology",
        "cls": "11",
    },
    {
        "title": "NCERT Biology Class 12 (Reproduction, Genetics, Evolution, Biotech, Ecology)",
        "keywords": "ncert biology class 12 xii botany zoology reproduction genetics molecular inheritance evolution human health microbes biotechnology ecology biodiversity",
        "pdf_url": "https://ncert.nic.in/textbook/pdf/lebo101.pdf",
        "source_url": "https://ncert.nic.in/textbook.php?lebo1=0-13",
        "subject": "biology",
        "cls": "12",
    },
]

_BAD_DOMAINS = (
    "duckduckgo.com", "bing.com", "yahoo.com", "google.com/search",
    "amazon.", "flipkart.", "meesho.", "snapdeal.", "indiamart.",
    "youtube.com", "youtu.be", "instagram.com", "facebook.com", "twitter.com", "x.com",
    "quora.com", "reddit.com/r/ask", "pinterest.", "linkedin.com", "wikipedia.org",
    "pw.live/store", "store.pw.live", "allen.ac.in/shop", "arihantbooks.com/shop",
)


@dataclass
class BookQueryAnalysis:
    raw_query: str
    title: str
    author: str = ""
    subject: str = ""
    edition: str = ""
    class_level: str = ""
    must_match_terms: list[str] = field(default_factory=list)
    channel_keywords: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    search_queries: list[str] = field(default_factory=list)
    from_image: bool = False
    ai_used: bool = False


@dataclass
class BookResult:
    title: str
    source: str
    source_label: str
    url: str = ""
    pdf_url: str = ""
    tg_chat_id: int | None = None
    tg_message_id: int | None = None
    size_mb: float | None = None
    score: float = 0.0
    extra: str = ""

    @property
    def can_send_pdf(self) -> bool:
        if self.source == "vault" and self.tg_chat_id and self.tg_message_id:
            return True
        if self.source == "telegram" and self.tg_chat_id and self.tg_message_id:
            return True
        if self.pdf_url and self.pdf_url.startswith(("http://", "https://")):
            return True
        return False


# ==============================================================================
# NORMALIZATION, DISTINCTIVE TOKEN EXTRACTION & HARD ACCURACY GATE
# ==============================================================================
def normalize_text(text: str) -> str:
    s = str(text or "").lower()
    s = re.sub(r"[_\-\.\(\)\[\]\{\}\/\\|:,;+`'\"!?@#&*]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def extract_tokens(text: str, *, keep_stopwords: bool = False) -> list[str]:
    norm = normalize_text(text)
    toks = [t for t in norm.split() if len(t) >= 2 or t.isdigit()]
    if keep_stopwords:
        return toks
    filtered = [t for t in toks if t not in _STOPWORDS]
    return filtered or toks


def detect_class_level(text: str) -> str:
    norm = normalize_text(text)
    has_11 = bool(re.search(r"\b(?:11|11th|xi)\b", norm))
    has_12 = bool(re.search(r"\b(?:12|12th|xii)\b", norm))
    if has_11 and has_12:
        return "11+12"
    if has_11:
        return "11"
    if has_12:
        return "12"
    return ""


def detect_explicit_subject(text: str) -> str:
    norm = normalize_text(text)
    if re.search(r"\b(?:physics|phy)\b", norm):
        return "physics"
    if re.search(r"\b(?:chemistry|chem|organic|inorganic)\b", norm):
        return "chemistry"
    if re.search(r"\b(?:biology|bio|botany|zoology)\b", norm):
        return "biology"
    if re.search(r"\b(?:maths|mathematics|math)\b", norm):
        return "maths"
    return ""


def classify_filename_subjects(filename: str) -> set[str]:
    norm = normalize_text(filename)
    tags: set[str] = set()
    for subj, kws in SUBJECT_KEYWORDS.items():
        for kw in kws:
            if re.search(rf"(?:^|\s){re.escape(kw)}(?:\s|$)", norm):
                tags.add(subj)
                break
    return tags or {"other"}


def extract_distinctive_terms(
    title: str,
    author: str = "",
    raw_query: str = "",
    ai_must: list[str] | None = None,
) -> list[str]:
    terms: list[str] = []

    def _add(term: str) -> None:
        n = normalize_text(term)
        if not n or len(n) < 2:
            return
        parts = [p for p in n.split() if p not in _STOPWORDS]
        if not parts:
            return
        if all(p in GENERIC_ACADEMIC_WORDS for p in parts):
            return
        if len(parts) == 1:
            if parts[0] not in terms:
                terms.append(parts[0])
        else:
            non_gen = [p for p in parts if p not in GENERIC_ACADEMIC_WORDS]
            for ng in non_gen:
                if len(ng) >= 2 and ng not in terms:
                    terms.append(ng)
            if len(parts) <= 3 and n not in terms:
                terms.append(n)

    for m in (ai_must or []):
        _add(m)

    for tok in extract_tokens(f"{title} {author} {raw_query}"):
        if tok not in GENERIC_ACADEMIC_WORDS and not tok.isdigit():
            _add(tok)

    expanded = list(terms)
    for t in list(terms):
        for syn in ACADEMIC_SYNONYMS.get(t, []):
            sn = normalize_text(syn)
            for sp in sn.split():
                if sp not in GENERIC_ACADEMIC_WORDS and sp not in _STOPWORDS and len(sp) >= 3 and sp not in expanded:
                    expanded.append(sp)
            if " " in sn and sn not in expanded:
                expanded.append(sn)

    return expanded[:10]


def _word_matches_text(term: str, norm_text: str, text_tokens: list[str], *, allow_fuzzy: bool = True) -> float:
    tn = normalize_text(term)
    if not tn or not norm_text:
        return 0.0

    if " " in tn:
        if re.search(rf"(?:^|\s){re.escape(tn)}(?:\s|$)", norm_text):
            return 1.0
        parts = [p for p in tn.split() if p not in _STOPWORDS]
        if parts and all(_word_matches_text(p, norm_text, text_tokens, allow_fuzzy=False) >= 0.9 for p in parts):
            return 0.95
        return 0.0

    if len(tn) <= 4:
        if tn in text_tokens:
            return 1.0
        if len(tn) >= 3 and any(ft.startswith(tn) and (len(ft) == len(tn) or ft[len(tn):].isdigit()) for ft in text_tokens):
            return 0.95
        return 0.0

    if tn in text_tokens:
        return 1.0
    if tn in norm_text:
        return 0.94
    if allow_fuzzy and len(tn) >= 5:
        best = 0.0
        for ft in text_tokens:
            if abs(len(ft) - len(tn)) <= 2 and len(ft) >= 4:
                r = SequenceMatcher(None, tn, ft).ratio()
                if r > best:
                    best = r
        if best >= 0.82:
            return round(best * 0.9, 3)
    return 0.0


def evaluate_hard_relevance(
    candidate_title: str,
    analysis: BookQueryAnalysis,
    *,
    extra_text: str = "",
    url: str = "",
    strict: bool = True,
) -> tuple[bool, float]:
    full_raw = f"{candidate_title} {extra_text} {unquote(url or '')}"
    norm_cand = normalize_text(full_raw)
    cand_tokens = norm_cand.split()
    if not norm_cand:
        return False, 0.0

    want_cls = analysis.class_level or detect_class_level(f"{analysis.title} {analysis.raw_query}")
    cand_cls = detect_class_level(f"{candidate_title} {extra_text}")
    if want_cls in ("11", "12") and cand_cls in ("11", "12") and cand_cls != want_cls:
        return False, 0.0

    want_subj = analysis.subject or detect_explicit_subject(f"{analysis.title} {analysis.raw_query}")
    cand_subj_explicit = detect_explicit_subject(candidate_title)
    if want_subj in ("physics", "chemistry", "biology", "maths") and cand_subj_explicit:
        if cand_subj_explicit != want_subj and want_subj not in norm_cand:
            return False, 0.0

    sig_terms = analysis.must_match_terms or extract_distinctive_terms(
        analysis.title, analysis.author, analysis.raw_query
    )

    score = 0.0
    sig_hits = 0

    if sig_terms:
        for st in sig_terms:
            strength = _word_matches_text(st, norm_cand, cand_tokens, allow_fuzzy=True)
            if strength > 0:
                sig_hits += 1
                score += 65.0 * strength

        if strict and sig_hits == 0:
            return False, 0.0
    else:
        core_toks = extract_tokens(f"{analysis.title} {analysis.author}", keep_stopwords=False)
        if not core_toks:
            return False, 0.0
        matched_core = 0
        for ct in core_toks:
            if _word_matches_text(ct, norm_cand, cand_tokens, allow_fuzzy=True) >= 0.85:
                matched_core += 1
                score += 24.0
        coverage = matched_core / len(core_toks)
        if strict and coverage < 0.65:
            return False, 0.0
        score += coverage * 45.0

    norm_title = normalize_text(analysis.title)
    if norm_title and norm_title in norm_cand:
        score += 45.0

    all_q_toks = extract_tokens(f"{analysis.title} {analysis.author}", keep_stopwords=False)
    if all_q_toks:
        ctx_hits = sum(1 for t in all_q_toks if t in cand_tokens or (len(t) >= 4 and t in norm_cand))
        score += (ctx_hits / len(all_q_toks)) * 35.0

    if want_cls and cand_cls == want_cls:
        score += 18.0
    if want_subj and want_subj in norm_cand:
        score += 14.0
    if ".pdf" in (candidate_title.lower() + " " + (url or "").lower()):
        score += 10.0

    return True, round(score, 2)


def _safe_json_extract(raw: str) -> dict[str, Any] | None:
    txt = str(raw or "").strip()
    if not txt:
        return None
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\s*```$", "", txt).strip()
    a = txt.find("{")
    b = txt.rfind("}")
    if a != -1 and b > a:
        txt = txt[a : b + 1]
    try:
        obj = json.loads(txt)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _build_channel_discovery_keywords(
    title: str,
    author: str,
    subject: str,
    must_match: list[str],
    ai_ch_kws: list[str] | None = None,
) -> list[str]:
    kws: list[str] = []
    for k in (ai_ch_kws or []):
        nk = normalize_text(k)
        if 2 <= len(nk) <= 28 and nk not in kws:
            kws.append(nk)

    for m in must_match[:3]:
        if m not in kws:
            kws.append(m)
        if subject and f"{m} {subject}" not in kws and len(m) <= 12:
            kws.append(f"{m} {subject}")

    if author:
        first_auth = normalize_text(author.split(",")[0]).strip()
        if 3 <= len(first_auth) <= 22 and first_auth not in kws:
            kws.append(first_auth)

    comb = normalize_text(f"{title} {author}")
    if any(w in comb for w in ("pw", "physics wallah", "yakeen", "saleem", "mr sir", "pankaj", "medeasy")):
        for s in ("pw books", "pw neet pdf", "physics wallah pdf", "yakeen pdf"):
            if s not in kws:
                kws.append(s)
    if "allen" in comb:
        for s in ("allen modules", "allen neet pdf"):
            if s not in kws:
                kws.append(s)
    if "aakash" in comb:
        for s in ("aakash modules", "aakash neet pdf"):
            if s not in kws:
                kws.append(s)
    if "neet" in comb:
        for s in ("neet books pdf", "neet pdf", "neet material"):
            if s not in kws:
                kws.append(s)
    elif "jee" in comb:
        for s in ("jee books pdf", "jee pdf"):
            if s not in kws:
                kws.append(s)
    else:
        for s in (f"{subject} books pdf" if subject else "free books pdf", "pdf books"):
            if s not in kws:
                kws.append(s)

    return kws[:10]


# ==============================================================================
# 1. AI VISION BOOK IDENTIFIER (GEMINI VISION -> GROQ VISION FALLBACK)
# ==============================================================================
def _identify_book_from_image_sync(image_bytes: bytes, hint: str = "") -> BookQueryAnalysis:
    b64 = base64.b64encode(image_bytes).decode("ascii")
    mime = "image/png" if image_bytes[:8].startswith(b"\x89PNG") else "image/jpeg"
    data_url = f"data:{mime};base64,{b64}"

    prompt = (
        "You are an expert Indian academic and general book identifier. "
        "Carefully read ALL visible text on this book cover / spine / title page "
        "(acronyms like SKC, HCV, DCP, teacher name like Saleem Sir / MR Sir / Pankaj Sir, "
        "exact title, coaching/publisher, class 11/12, edition).\n"
        f"Extra user hint: {hint or 'None'}\n"
        "Return ONLY valid JSON with these exact keys:\n"
        '{"title": "exact book title printed on cover", '
        '"author": "author/teacher/publisher", '
        '"subject": "physics|chemistry|biology|maths|general", '
        '"class_level": "11|12|11+12|", '
        '"edition": "edition/year if shown", '
        '"must_match": ["2-4 unique distinctive words/acronyms that MUST appear in matching PDFs"], '
        '"channel_keywords": ["3 short 1-2 word Telegram channel search terms"], '
        '"search_queries": ["best exact short search query 1", "query 2 with author"]}'
    )

    raw = ""
    try:
        from app.services.gemini_ai import ask_gemini_contents
        contents = [{
            "role": "user",
            "parts": [
                {"text": prompt},
                {"inlineData": {"mimeType": mime, "data": b64}},
            ],
        }]
        raw = ask_gemini_contents(
            contents,
            max_completion_tokens=360,
            temperature=0.05,
            response_mime_type="application/json",
        )
    except Exception as exc:
        logger.warning("Gemini Vision book identify failed: %s", exc)

    if not raw:
        try:
            from app.services.groq_ai import ask_groq
            raw = ask_groq(
                prompt,
                image_data_url=data_url,
                model="meta-llama/llama-4-scout-17b-16e-instruct",
                max_completion_tokens=360,
                temperature=0.05,
            )
        except Exception as exc:
            logger.warning("Groq Vision book identify failed: %s", exc)

    parsed = _safe_json_extract(raw) or {}
    title = str(parsed.get("title") or hint or "").strip()
    author = str(parsed.get("author") or "").strip()
    subject = str(parsed.get("subject") or "").strip().lower()
    if subject == "general":
        subject = ""
    edition = str(parsed.get("edition") or "").strip()
    cls_lvl = str(parsed.get("class_level") or "").strip() or detect_class_level(f"{title} {edition} {hint}")
    ai_must = [str(x).strip() for x in (parsed.get("must_match") or []) if str(x).strip()]
    ai_ch = [str(x).strip() for x in (parsed.get("channel_keywords") or []) if str(x).strip()]
    sqs = [str(x).strip() for x in (parsed.get("search_queries") or []) if str(x).strip()][:4]

    if not title and raw:
        first_ln = raw.strip().splitlines()[0].strip(' "\'`{}')
        if 3 <= len(first_ln) <= 100:
            title = first_ln
    if not title:
        title = hint.strip() or "Study Book"

    must_terms = extract_distinctive_terms(title, author, hint, ai_must=ai_must)
    ch_kws = _build_channel_discovery_keywords(title, author, subject or detect_explicit_subject(title), must_terms, ai_ch)

    if not sqs:
        sqs = [f"{title} {author}".strip(), title]
    if must_terms:
        short_sig = " ".join(must_terms[:2])
        if short_sig not in sqs:
            sqs.append(short_sig)

    return BookQueryAnalysis(
        raw_query=hint or title,
        title=title,
        author=author,
        subject=subject or detect_explicit_subject(f"{title} {author}"),
        edition=edition,
        class_level=cls_lvl,
        must_match_terms=must_terms,
        channel_keywords=ch_kws,
        keywords=list(dict.fromkeys([*must_terms, *extract_tokens(f"{title} {author}")]))[:14],
        search_queries=list(dict.fromkeys(sqs))[:5],
        from_image=True,
        ai_used=bool(parsed),
    )


async def identify_book_from_image(image_bytes: bytes, hint: str = "") -> BookQueryAnalysis:
    return await asyncio.to_thread(_identify_book_from_image_sync, image_bytes, hint)


# ==============================================================================
# 2. AI QUERY INTELLIGENCE & DISTINCTIVE TOKEN BUILDER
# ==============================================================================
def _expand_query_local(raw_query: str) -> BookQueryAnalysis:
    clean_q = re.sub(r"\s+", " ", str(raw_query or "")).strip()
    core_tokens = extract_tokens(clean_q, keep_stopwords=False)
    core_title = " ".join(core_tokens).strip() or clean_q
    subj = detect_explicit_subject(clean_q)
    cls_lvl = detect_class_level(clean_q)
    must_terms = extract_distinctive_terms(core_title, "", clean_q)
    ch_kws = _build_channel_discovery_keywords(core_title, "", subj, must_terms)

    sqs = [core_title]
    if must_terms:
        sqs.append(" ".join(must_terms[:2]))
    if clean_q.lower() != core_title.lower():
        sqs.append(clean_q)

    return BookQueryAnalysis(
        raw_query=clean_q,
        title=core_title,
        subject=subj,
        class_level=cls_lvl,
        must_match_terms=must_terms,
        channel_keywords=ch_kws,
        keywords=list(dict.fromkeys([*must_terms, *core_tokens]))[:14],
        search_queries=list(dict.fromkeys(sqs))[:4],
        from_image=False,
        ai_used=False,
    )


def _ai_enrich_query_sync(local: BookQueryAnalysis) -> BookQueryAnalysis:
    prompt = (
        "Analyze this book/PDF search query carefully. Fix spelling mistakes, identify the exact book title, "
        "author/teacher/publisher, class (11/12 if applicable), 2-4 unique distinctive identity terms "
        "(must_match: e.g. author surname, chapter topic, or book acronym like 'skc', 'saleem', 'verma', 'punch'), "
        "and 3 short Telegram channel search terms.\n"
        f"Query: {local.raw_query}\n"
        'Return ONLY JSON: {"title": "exact title", "author": "author or empty", '
        '"subject": "physics|chemistry|biology|maths|general", "class_level": "11|12|11+12|", '
        '"must_match": ["term1", "term2"], "channel_keywords": ["ch1", "ch2"], '
        '"search_queries": ["query 1", "query 2"]}'
    )
    raw = ""
    try:
        from app.services.ai_provider_router import chat_completion_compat
        _bh_resp = chat_completion_compat(
            [{"role": "user", "content": prompt}],
            max_completion_tokens=220,
            temperature=0.05,
        )
        raw = str(_bh_resp.choices[0].message.content or "")
    except Exception:
        try:
            from app.services.gemini_ai import ask_gemini
            raw = ask_gemini(prompt, max_completion_tokens=220, temperature=0.05)
        except Exception:
            raw = ""

    parsed = _safe_json_extract(raw)
    if not parsed:
        return local

    ai_title = str(parsed.get("title") or local.title).strip()
    ai_author = str(parsed.get("author") or local.author).strip()
    ai_subj = str(parsed.get("subject") or local.subject).strip().lower()
    if ai_subj == "general":
        ai_subj = local.subject
    ai_cls = str(parsed.get("class_level") or local.class_level).strip() or detect_class_level(ai_title)
    ai_must = [str(x).strip() for x in (parsed.get("must_match") or []) if str(x).strip()]
    ai_ch = [str(x).strip() for x in (parsed.get("channel_keywords") or []) if str(x).strip()]
    ai_sqs = [str(x).strip() for x in (parsed.get("search_queries") or []) if str(x).strip()][:3]

    must_terms = extract_distinctive_terms(ai_title, ai_author, local.raw_query, ai_must=ai_must)
    ch_kws = _build_channel_discovery_keywords(ai_title, ai_author, ai_subj, must_terms, ai_ch)

    return BookQueryAnalysis(
        raw_query=local.raw_query,
        title=ai_title or local.title,
        author=ai_author,
        subject=ai_subj,
        class_level=ai_cls,
        must_match_terms=must_terms,
        channel_keywords=ch_kws,
        keywords=list(dict.fromkeys([*must_terms, *local.keywords]))[:15],
        search_queries=list(dict.fromkeys([*ai_sqs, ai_title, *local.search_queries]))[:5],
        from_image=local.from_image,
        ai_used=True,
    )


async def analyze_book_query(raw_query: str, *, use_ai: bool = True) -> BookQueryAnalysis:
    local = _expand_query_local(raw_query)
    if not use_ai:
        return local
    try:
        return await asyncio.wait_for(asyncio.to_thread(_ai_enrich_query_sync, local), timeout=4.5)
    except Exception:
        return local


# ==============================================================================
# 3. REAL-TIME GROUP LIBRARY VAULT ENGINE (`pdf_index.db`) + AUTO-SYNC & PRUNE
# ==============================================================================
_DB_CACHE_MTIME: float = 0.0
_DB_CACHE_ROWS: list[dict[str, Any]] = []


def invalidate_group_library_cache() -> None:
    global _DB_CACHE_MTIME, _DB_CACHE_ROWS
    _DB_CACHE_MTIME = 0.0
    _DB_CACHE_ROWS = []


def upsert_group_pdf(
    chat_id: int,
    message_id: int,
    filename: str,
    *,
    thread_id: int | None = None,
    message_date: str | None = None,
    message_link: str | None = None,
    db_path: Path = INDEX_DB,
) -> bool:
    """Instantly index a newly uploaded group PDF into `pdf_index.db`."""
    clean_name = str(filename or "").strip()
    if not clean_name:
        return False
    link = message_link or f"https://t.me/c/{str(chat_id)[4:]}/{message_id}" if str(chat_id).startswith("-100") else ""
    try:
        with sqlite3.connect(db_path, timeout=30) as db:
            db.execute("PRAGMA busy_timeout=30000")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS indexed_pdfs (
                    chat_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    thread_id INTEGER,
                    filename TEXT NOT NULL,
                    message_date TEXT,
                    message_link TEXT NOT NULL,
                    PRIMARY KEY (chat_id, message_id)
                )
                """
            )
            db.execute(
                """
                INSERT INTO indexed_pdfs
                    (chat_id, message_id, thread_id, filename, message_date, message_link)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(chat_id, message_id) DO UPDATE SET
                    thread_id=excluded.thread_id,
                    filename=excluded.filename,
                    message_date=excluded.message_date,
                    message_link=excluded.message_link
                """,
                (int(chat_id), int(message_id), thread_id, clean_name, message_date, link),
            )
        _VERIFIED_ALIVE_CACHE[int(message_id)] = time.time()
        if db_path == INDEX_DB:
            invalidate_group_library_cache()
        return True
    except Exception as exc:
        logger.warning("upsert_group_pdf failed: %s", exc)
        return False


def delete_group_pdf(chat_id: int, message_ids: list[int] | int, *, db_path: Path = INDEX_DB) -> int:
    """Immediately remove one or more deleted PDF message IDs from `pdf_index.db`."""
    ids = [int(message_ids)] if isinstance(message_ids, int) else [int(x) for x in message_ids]
    if not ids or not db_path.exists():
        return 0
    try:
        with sqlite3.connect(db_path, timeout=30) as db:
            db.execute("PRAGMA busy_timeout=30000")
            placeholders = ",".join("?" for _ in ids)
            cur = db.execute(
                f"DELETE FROM indexed_pdfs WHERE chat_id = ? AND message_id IN ({placeholders})",
                [int(chat_id), *ids],
            )
            try:
                db.execute(
                    f"DELETE FROM pdf_monitor_missing WHERE chat_id = ? AND message_id IN ({placeholders})",
                    [int(chat_id), *ids],
                )
            except Exception:
                pass
            removed = int(cur.rowcount or 0)
        for mid in ids:
            _VERIFIED_ALIVE_CACHE.pop(mid, None)
        if removed > 0 and db_path == INDEX_DB:
            invalidate_group_library_cache()
        return removed
    except Exception as exc:
        logger.warning("delete_group_pdf failed: %s", exc)
        return 0


async def verify_and_prune_deleted_pdfs(
    rows: list[dict[str, Any]],
    *,
    max_check: int = 18,
    chat_id: int = TARGET_CHAT_ID,
    db_path: Path = INDEX_DB,
) -> list[dict[str, Any]]:
    """Live single-RPC verification of top candidate PDFs via Telethon.

    Any PDF deleted from the group is immediately removed from `pdf_index.db` and
    excluded from `/books` results before they are displayed!
    """
    if not rows:
        return rows

    now = time.time()
    head = rows[:max_check]
    tail = rows[max_check:]
    to_check_ids = [
        int(r["message_id"])
        for r in head
        if (now - _VERIFIED_ALIVE_CACHE.get(int(r["message_id"]), 0.0)) > _VERIFIED_ALIVE_TTL
    ]
    if not to_check_ids:
        return rows

    try:
        from app.services.telethon_resolver import _get_client
        client = _get_client()
        if client is None:
            return rows
    except Exception:
        return rows

    dead_ids: set[int] = set()

    async def _batch_verify() -> None:
        if not client.is_connected():
            await client.connect()
        if not await client.is_user_authorized():
            return
        msgs = await client.get_messages(chat_id, ids=to_check_ids)
        if not isinstance(msgs, list):
            msgs = [msgs]
        for mid, msg in zip(to_check_ids, msgs):
            if msg is None or getattr(msg, "document", None) is None:
                dead_ids.add(int(mid))
            else:
                _VERIFIED_ALIVE_CACHE[int(mid)] = time.time()

    try:
        async with _TELETHON_LOCK:
            await asyncio.wait_for(_batch_verify(), timeout=3.0)
    except Exception as exc:
        logger.debug("Live PDF existence check skipped/timed out: %s", exc)
        return rows

    if dead_ids:
        removed = delete_group_pdf(chat_id, list(dead_ids), db_path=db_path)
        logger.info("Purged %s deleted group PDFs during live /books search: %s", removed, sorted(dead_ids))
        return [r for r in rows if int(r["message_id"]) not in dead_ids]

    return rows


def load_group_library_rows(db_path: Path = INDEX_DB, chat_id: int = TARGET_CHAT_ID) -> list[dict[str, Any]]:
    global _DB_CACHE_MTIME, _DB_CACHE_ROWS
    if not db_path.exists():
        return []
    try:
        mtime = db_path.stat().st_mtime
    except OSError:
        mtime = 0.0

    if _DB_CACHE_ROWS and mtime == _DB_CACHE_MTIME and db_path == INDEX_DB:
        return _DB_CACHE_ROWS

    rows: list[dict[str, Any]] = []
    with sqlite3.connect(db_path, timeout=15) as db:
        db.execute("PRAGMA busy_timeout=15000")
        cur = db.execute(
            """
            SELECT chat_id, message_id, filename, message_link, COALESCE(message_date, '')
            FROM indexed_pdfs
            WHERE chat_id = ?
            ORDER BY message_id DESC
            """,
            (chat_id,),
        )
        for cid, mid, fname, link, mdate in cur.fetchall():
            norm = normalize_text(fname)
            rows.append({
                "chat_id": int(cid),
                "message_id": int(mid),
                "filename": str(fname),
                "norm": norm,
                "tokens": norm.split(),
                "message_link": str(link),
                "message_date": str(mdate or ""),
                "subjects": classify_filename_subjects(fname),
            })

    if db_path == INDEX_DB:
        _DB_CACHE_MTIME = mtime
        _DB_CACHE_ROWS = rows
    return rows


def get_group_library_stats(db_path: Path = INDEX_DB) -> dict[str, int]:
    rows = load_group_library_rows(db_path)
    counts = {"total": len(rows), "physics": 0, "chemistry": 0, "biology": 0, "ncert": 0, "pyq": 0}
    for r in rows:
        for s in ("physics", "chemistry", "biology", "ncert", "pyq"):
            if s in r["subjects"]:
                counts[s] += 1
    return counts


def search_group_library_ai(
    query: str,
    *,
    analysis: BookQueryAnalysis | None = None,
    subject_filter: str = "all",
    db_path: Path = INDEX_DB,
    limit: int = 120,
    strict: bool = True,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Precision fuzzy + AI-aware search over `pdf_index.db`."""
    rows = load_group_library_rows(db_path)
    if not rows:
        return [], []

    subj_f = (subject_filter or "all").strip().lower()
    raw_norm = normalize_text(query)

    if not raw_norm or raw_norm in ("all", "*"):
        filtered = [r for r in rows if subj_f == "all" or subj_f in r["subjects"]]
        return [{**r, "score": 50.0} for r in filtered[:limit]], []

    if analysis is None:
        analysis = _expand_query_local(query)

    scored: list[dict[str, Any]] = []
    for r in rows:
        if subj_f != "all" and subj_f not in r["subjects"]:
            continue
        ok, sc = evaluate_hard_relevance(r["filename"], analysis, strict=strict)
        if ok and sc >= 30.0:
            scored.append({**r, "score": sc})

    scored.sort(key=lambda x: (-x["score"], -x["message_id"]))

    suggestions: list[str] = []
    if not scored:
        q_tokens = analysis.must_match_terms or extract_tokens(query, keep_stopwords=False)
        vocab: set[str] = set()
        for r in rows:
            for t in r["tokens"]:
                if len(t) >= 4 and not t.isdigit():
                    vocab.add(t)
        for qt in q_tokens[:2]:
            near = sorted(
                ((SequenceMatcher(None, qt, v).ratio(), v) for v in vocab),
                reverse=True,
            )[:4]
            for ratio, word in near:
                if ratio >= 0.65 and word not in suggestions:
                    suggestions.append(word)

    return scored[:limit], suggestions[:4]


# ==============================================================================
# 4. MULTI-ENGINE WEB SEARCH (GEMINI GOOGLE GROUNDING + BING + YAHOO + DDG + ARCHIVE)
# ==============================================================================
def _is_good_web_url(url: str) -> bool:
    if not url or not url.startswith(("http://", "https://")):
        return False
    low = url.lower()
    if any(bad in low for bad in _BAD_DOMAINS):
        return False
    return True


def _extract_tme_refs(url: str) -> tuple[str, int | None]:
    m = re.match(
        r"^https?://(?:www\.)?(?:t\.me|telegram\.me)/(?:s/)?([A-Za-z][A-Za-z0-9_]{3,31})(?:/(\d+))?",
        str(url or "").strip(),
        flags=re.IGNORECASE,
    )
    if not m:
        return "", None
    uname = m.group(1)
    if uname.lower() in ("joinchat", "addlist", "share", "proxy", "socks", "iv", "c", "s"):
        return "", None
    mid = int(m.group(2)) if m.group(2) else None
    return uname, mid


def _unwrap_bing_url(href: str) -> str:
    h = html.unescape(str(href or "").strip())
    if "bing.com/ck/a" in h:
        qs = parse_qs(urlparse(h).query)
        u_val = (qs.get("u") or [""])[0]
        if u_val.startswith("a1"):
            b64 = u_val[2:]
            b64 += "=" * (-len(b64) % 4)
            try:
                dec = base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8", errors="ignore")
                if dec.startswith(("http://", "https://")):
                    return dec
            except Exception:
                pass
    return h


def _unwrap_yahoo_url(href: str) -> str:
    h = html.unescape(str(href or "").strip())
    m = re.search(r"/RU=([^/]+)/R[KT]=", h)
    if m:
        dec = unquote(m.group(1))
        if dec.startswith(("http://", "https://")):
            return dec
    return h


def _unwrap_ddg_url(href: str) -> str:
    h = html.unescape(str(href or "").strip())
    if h.startswith("//"):
        h = "https:" + h
    if "duckduckgo.com/l/?" in h:
        qs = parse_qs(urlparse(h).query)
        uddg = qs.get("uddg", [""])[0]
        if uddg:
            return unquote(uddg)
    return h


def _classify_web_link(url: str, title: str, snippet: str, analysis: BookQueryAnalysis) -> BookResult | None:
    if not _is_good_web_url(url):
        return None
    ok, sc = evaluate_hard_relevance(title, analysis, extra_text=snippet, url=url, strict=True)
    if not ok:
        return None

    dom = urlparse(url).netloc.lower().replace("www.", "")
    low_url = url.lower()
    is_direct_pdf = low_url.split("?")[0].endswith(".pdf") or "/pdf/" in low_url or "download.pdf" in low_url
    is_gdrive = "drive.google.com" in dom
    is_tg = ("t.me" in dom) or ("telegram.me" in dom) or ("tgstat." in dom) or ("telemetr." in dom)

    pdf_url = ""
    if is_direct_pdf:
        pdf_url = url
        sc += 22.0
    elif is_gdrive:
        m_gd = re.search(r"/file/d/([A-Za-z0-9_\-]{15,})", url)
        if m_gd:
            pdf_url = f"https://drive.google.com/uc?export=download&id={m_gd.group(1)}"
            sc += 18.0
    elif is_tg:
        sc += 12.0

    src = "telegram" if ("t.me" in dom or "telegram.me" in dom) else "web"
    if is_tg:
        src_lbl = f"Telegram Web ({dom[:24]})"
    elif is_gdrive:
        src_lbl = "Google Drive PDF"
    elif is_direct_pdf:
        src_lbl = f"Direct PDF ({dom[:22]})"
    else:
        src_lbl = f"Web ({dom[:26]})"

    return BookResult(
        title=title[:115] or dom,
        source=src,
        source_label=src_lbl,
        url=url,
        pdf_url=pdf_url,
        score=round(sc, 2),
        extra=snippet[:160],
    )


async def _resolve_grounding_redirect(client: httpx.AsyncClient, uri: str) -> str:
    if "grounding-api-redirect" not in uri and "vertexaisearch.cloud.google.com" not in uri:
        return uri
    try:
        r = await client.get(uri, follow_redirects=False, timeout=5.0)
        loc = r.headers.get("location")
        if loc and loc.startswith(("http://", "https://")):
            return loc
    except Exception:
        pass
    return uri


async def _search_google_via_gemini(
    client: httpx.AsyncClient,
    analysis: BookQueryAnalysis,
) -> tuple[list[BookResult], list[tuple[str, int | None]]]:
    out: list[BookResult] = []
    tme_discovered: list[tuple[str, int | None]] = []

    try:
        from app.services.ai_key_status_service import list_gemini_keys
        gem_keys = list_gemini_keys()
    except Exception:
        gem_keys = []

    if not gem_keys:
        return out, tme_discovered

    q_desc = f"{analysis.title} {analysis.author}".strip()
    search_prompt = (
        f"Search Google right now for FREE PDF download links, Google Drive links, Internet Archive links, "
        f"and public Telegram channels/posts (t.me/...) for this exact book:\n"
        f"Book: {q_desc}\n"
        f"Exclude unrelated books and paid shopping sites (Amazon/Flipkart/PW Store). "
        f"List exact matching PDF links, Google Drive links, and Telegram t.me links with their titles."
    )

    body = {
        "contents": [{"role": "user", "parts": [{"text": search_prompt}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 700},
    }

    models_try = ("gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-3.5-flash-lite", "gemini-3.5-flash")
    resp_json: dict[str, Any] | None = None

    for _, api_key, _ in gem_keys[:3]:
        k = api_key.strip()
        for mod in models_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mod}:generateContent"
            try:
                r = await client.post(
                    url,
                    headers={"x-goog-api-key": k, "Content-Type": "application/json"},
                    json=body,
                    timeout=13.0,
                )
                if r.status_code == 200:
                    data = r.json()
                    cands = data.get("candidates") or []
                    if cands:
                        resp_json = data
                        break
            except Exception:
                continue
        if resp_json:
            break

    if not resp_json:
        return out, tme_discovered

    cand0 = (resp_json.get("candidates") or [{}])[0]
    gmeta = cand0.get("groundingMetadata") or {}
    chunks = gmeta.get("groundingChunks") or []

    raw_items: list[tuple[str, str]] = []
    for ch in chunks[:15]:
        web = ch.get("web") or {}
        u = str(web.get("uri") or "").strip()
        t = str(web.get("title") or "").strip()
        if u:
            raw_items.append((u, t))

    parts = ((cand0.get("content") or {}).get("parts") or [])
    full_txt = "\n".join(str(p.get("text") or "") for p in parts if isinstance(p, dict))
    for u_match in re.findall(r"https?://[^\s\)\]>\"'`]+", full_txt):
        clean_u = u_match.rstrip(".,;:!?")
        raw_items.append((clean_u, f"{analysis.title} — {urlparse(clean_u).netloc}"))

    async def _proc(u: str, t: str) -> None:
        final_u = await _resolve_grounding_redirect(client, u)
        uname, mid = _extract_tme_refs(final_u)
        if uname:
            tme_discovered.append((uname, mid))
        res = _classify_web_link(final_u, t or analysis.title, q_desc, analysis)
        if res:
            res.score += 10.0
            out.append(res)

    await asyncio.gather(*(_proc(u, t) for u, t in raw_items[:18]), return_exceptions=True)
    return out, tme_discovered


async def _search_bing_web(
    client: httpx.AsyncClient,
    analysis: BookQueryAnalysis,
) -> tuple[list[BookResult], list[tuple[str, int | None]]]:
    out: list[BookResult] = []
    tme_discovered: list[tuple[str, int | None]] = []

    q_base = f"{analysis.title} {analysis.author}".strip()
    sig_short = " ".join(analysis.must_match_terms[:2]) or analysis.title
    queries = [
        f"{q_base} pdf free download",
        f"{sig_short} {analysis.subject} pdf site:t.me".strip(),
        f"{sig_short} {analysis.subject} pdf site:drive.google.com OR filetype:pdf".strip(),
    ]

    async def _one_bing(q_str: str) -> None:
        try:
            r = await client.get(
                "https://www.bing.com/search",
                params={"q": q_str, "count": 12, "setlang": "en-IN"},
                headers=HTTP_HEADERS,
                timeout=9.0,
            )
            if r.status_code != 200 or len(r.text) < 800:
                return
            blocks = re.findall(r'<li class="b_algo"[^>]*>(.*?)</li>', r.text, flags=re.IGNORECASE | re.DOTALL)
            for blk in blocks[:10]:
                m_a = re.search(r'<h2[^>]*>.*?<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', blk, flags=re.IGNORECASE | re.DOTALL)
                if not m_a:
                    continue
                url = _unwrap_bing_url(m_a.group(1))
                title = re.sub(r"<[^>]+>", "", html.unescape(m_a.group(2))).strip()
                title = re.sub(r"\s+", " ", title)
                m_p = re.search(r"<p[^>]*>(.*?)</p>", blk, flags=re.IGNORECASE | re.DOTALL)
                snip = re.sub(r"<[^>]+>", "", html.unescape(m_p.group(1))).strip() if m_p else ""

                uname, mid = _extract_tme_refs(url)
                if uname:
                    tme_discovered.append((uname, mid))
                item = _classify_web_link(url, title, snip, analysis)
                if item:
                    out.append(item)
        except Exception as exc:
            logger.debug("Bing search failed for %r: %s", q_str, exc)

    await asyncio.gather(*(_one_bing(q) for q in queries), return_exceptions=True)
    return out, tme_discovered


async def _search_yahoo_web(
    client: httpx.AsyncClient,
    analysis: BookQueryAnalysis,
) -> tuple[list[BookResult], list[tuple[str, int | None]]]:
    out: list[BookResult] = []
    tme_discovered: list[tuple[str, int | None]] = []

    q_base = f"{analysis.title} {analysis.author}".strip()
    sig_short = " ".join(analysis.must_match_terms[:2]) or analysis.title
    queries = [
        f"{q_base} pdf download",
        f"{sig_short} {analysis.subject} telegram pdf site:t.me".strip(),
    ]

    async def _one_yahoo(q_str: str) -> None:
        try:
            r = await client.get(
                "https://in.search.yahoo.com/search",
                params={"p": q_str},
                headers=HTTP_HEADERS,
                timeout=9.0,
            )
            if r.status_code != 200 or len(r.text) < 800:
                return
            matches = re.findall(
                r'<a[^>]+href="(https?://r\.search\.yahoo\.com/[^"]+|https?://[^"]+)"[^>]*>(.*?)</a>',
                r.text,
                flags=re.IGNORECASE | re.DOTALL,
            )
            seen_u: set[str] = set()
            for raw_href, raw_t in matches:
                url = _unwrap_yahoo_url(raw_href)
                if url in seen_u or not _is_good_web_url(url):
                    continue
                seen_u.add(url)
                title = re.sub(r"<[^>]+>", "", html.unescape(raw_t)).strip()
                title = re.sub(r"\s+", " ", title)
                if len(title) < 6:
                    continue
                uname, mid = _extract_tme_refs(url)
                if uname:
                    tme_discovered.append((uname, mid))
                item = _classify_web_link(url, title, "", analysis)
                if item:
                    out.append(item)
        except Exception as exc:
            logger.debug("Yahoo search failed for %r: %s", q_str, exc)

    await asyncio.gather(*(_one_yahoo(q) for q in queries), return_exceptions=True)
    return out, tme_discovered


async def _search_ddg_get(
    client: httpx.AsyncClient,
    analysis: BookQueryAnalysis,
) -> tuple[list[BookResult], list[tuple[str, int | None]]]:
    out: list[BookResult] = []
    tme_discovered: list[tuple[str, int | None]] = []
    q_str = f"{analysis.title} {analysis.author} pdf".strip()
    try:
        r = await client.get(
            "https://html.duckduckgo.com/html/",
            params={"q": q_str, "kl": "in-en"},
            headers=HTTP_HEADERS,
            timeout=8.0,
        )
        if r.status_code == 200 and "anomaly-modal" not in r.text:
            matches = re.findall(
                r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
                r.text,
                flags=re.IGNORECASE | re.DOTALL,
            )
            for raw_href, raw_t in matches[:10]:
                url = _unwrap_ddg_url(raw_href)
                title = re.sub(r"<[^>]+>", "", html.unescape(raw_t)).strip()
                uname, mid = _extract_tme_refs(url)
                if uname:
                    tme_discovered.append((uname, mid))
                item = _classify_web_link(url, title, "", analysis)
                if item:
                    out.append(item)
    except Exception as exc:
        logger.debug("DDG GET search failed: %s", exc)
    return out, tme_discovered


async def _search_internet_archive(client: httpx.AsyncClient, analysis: BookQueryAnalysis) -> list[BookResult]:
    out: list[BookResult] = []
    q_core = f"{analysis.title} {analysis.author}".replace('"', "").strip()
    if not q_core:
        return out
    try:
        resp = await client.get(
            "https://archive.org/advancedsearch.php",
            params={
                "q": f"({q_core}) AND mediatype:(texts)",
                "fl[]": ["identifier", "title", "creator", "downloads"],
                "sort[]": "downloads desc",
                "rows": 8,
                "page": 1,
                "output": "json",
            },
            timeout=9.0,
        )
        if resp.status_code != 200:
            return out
        docs = ((resp.json().get("response") or {}).get("docs") or [])[:6]

        async def _resolve_ia(doc: dict[str, Any]) -> BookResult | None:
            ident = str(doc.get("identifier") or "").strip()
            if not ident:
                return None
            title = str(doc.get("title") or ident).strip()
            creator = doc.get("creator")
            if isinstance(creator, list):
                creator = ", ".join(str(x) for x in creator[:2])
            creator_s = str(creator or "").strip()

            ok, sc = evaluate_hard_relevance(title, analysis, extra_text=creator_s, strict=True)
            if not ok:
                return None

            pdf_url = ""
            size_mb: float | None = None
            try:
                mresp = await client.get(f"https://archive.org/metadata/{ident}/files", timeout=6.0)
                if mresp.status_code == 200:
                    files = mresp.json().get("result") or []
                    pdfs = [f for f in files if isinstance(f, dict) and str(f.get("name", "")).lower().endswith(".pdf")]
                    pdfs.sort(key=lambda f: int(f.get("size") or 999_999_999))
                    if pdfs:
                        best = pdfs[0]
                        fname = str(best.get("name"))
                        sz = int(best.get("size") or 0)
                        size_mb = round(sz / (1024 * 1024), 2) if sz > 0 else None
                        pdf_url = f"https://archive.org/download/{ident}/{quote_plus(fname, safe='/')}"
                        sc += 15.0
            except Exception:
                pass

            return BookResult(
                title=f"{title} — {creator_s}" if creator_s else title,
                source="archive",
                source_label="Internet Archive",
                url=f"https://archive.org/details/{ident}",
                pdf_url=pdf_url,
                size_mb=size_mb,
                score=round(sc, 2),
            )

        resolved = await asyncio.gather(*(_resolve_ia(d) for d in docs), return_exceptions=True)
        for item in resolved:
            if isinstance(item, BookResult):
                out.append(item)
    except Exception as exc:
        logger.debug("Internet Archive search failed: %s", exc)
    return out


async def _search_openlibrary(client: httpx.AsyncClient, analysis: BookQueryAnalysis) -> list[BookResult]:
    out: list[BookResult] = []
    q_core = analysis.title.strip()
    if not q_core:
        return out
    try:
        resp = await client.get(
            "https://openlibrary.org/search.json",
            params={"q": q_core, "limit": 6, "fields": "key,title,author_name,ia"},
            timeout=8.0,
        )
        if resp.status_code != 200:
            return out
        for doc in (resp.json().get("docs") or [])[:6]:
            title = str(doc.get("title") or "").strip()
            authors = ", ".join((doc.get("author_name") or [])[:2])
            ok, sc = evaluate_hard_relevance(title, analysis, extra_text=authors, strict=True)
            if not ok:
                continue
            ia_list = doc.get("ia") or []
            key = str(doc.get("key") or "")
            url = f"https://openlibrary.org{key}" if key else ""
            pdf_url = ""
            if ia_list:
                ia_id = str(ia_list[0]).strip()
                url = f"https://archive.org/details/{ia_id}"
                pdf_url = f"https://archive.org/download/{ia_id}/{ia_id}.pdf"
                sc += 10.0
            if url:
                out.append(BookResult(
                    title=f"{title} ({authors})" if authors else title,
                    source="archive" if ia_list else "web",
                    source_label="OpenLibrary / Archive" if ia_list else "OpenLibrary",
                    url=url,
                    pdf_url=pdf_url,
                    score=round(sc, 2),
                ))
    except Exception as exc:
        logger.debug("OpenLibrary search failed: %s", exc)
    return out


def _search_ncert_official(analysis: BookQueryAnalysis) -> list[BookResult]:
    norm = normalize_text(f"{analysis.raw_query} {analysis.title}")
    if "ncert" not in norm and "exemplar" not in norm:
        return []

    want_subj = analysis.subject or detect_explicit_subject(norm)
    want_cls = analysis.class_level or detect_class_level(norm)
    out: list[BookResult] = []
    for item in NCERT_OFFICIAL_CATALOG:
        if want_subj in ("physics", "chemistry", "biology") and item["subject"] != want_subj:
            continue
        if want_cls in ("11", "12") and item["cls"] != want_cls:
            continue
        ok, sc = evaluate_hard_relevance(item["title"], analysis, extra_text=item["keywords"], strict=False)
        if ok:
            out.append(BookResult(
                title=item["title"],
                source="web",
                source_label="NCERT Official (Free)",
                url=item["source_url"],
                pdf_url=item["pdf_url"],
                score=round(sc + 20.0, 2),
            ))
    return out


# ==============================================================================
# 5. WHOLE TELEGRAM PUBLIC GROUP & CHANNEL HUNTER
# ==============================================================================
def _build_tg_message_link(entity: Any, chat_id: int, msg_id: int) -> str:
    uname = getattr(entity, "username", None)
    if uname:
        return f"https://t.me/{uname}/{msg_id}"
    cid_str = str(chat_id)
    if cid_str.startswith("-100"):
        return f"https://t.me/c/{cid_str[4:]}/{msg_id}"
    return f"https://t.me/c/{abs(chat_id)}/{msg_id}"


def _extract_doc_info(msg: Any) -> tuple[str, str, float | None]:
    doc = getattr(msg, "document", None)
    if not doc:
        return "", "", None
    mime = str(getattr(doc, "mime_type", "") or "").lower()
    fname = ""
    for attr in getattr(doc, "attributes", None) or []:
        fn = getattr(attr, "file_name", None)
        if fn:
            fname = str(fn).strip()
            break
    is_pdf = ("pdf" in mime) or fname.lower().endswith(".pdf")
    if not is_pdf:
        return "", "", None
    size_bytes = int(getattr(doc, "size", 0) or 0)
    size_mb = round(size_bytes / (1024 * 1024), 2) if size_bytes > 0 else None
    caption = str(getattr(msg, "message", None) or "").strip()
    if not fname:
        first_ln = (caption.splitlines()[0] if caption else "Document")[:70]
        fname = f"{first_ln}.pdf"
    return fname, caption[:250], size_mb


async def search_telegram_pdfs(
    analysis: BookQueryAnalysis,
    *,
    web_tme_refs: list[tuple[str, int | None]] | None = None,
    limit: int = 16,
) -> list[BookResult]:
    try:
        from telethon.tl.functions.contacts import SearchRequest as ContactsSearchRequest
        from telethon.tl.functions.messages import SearchGlobalRequest, SearchRequest
        from telethon.tl.types import InputMessagesFilterDocument, InputPeerEmpty
        from app.services.telethon_resolver import _get_client
    except Exception as exc:
        logger.debug("Telethon search unavailable: %s", exc)
        return []

    client = _get_client()
    if client is None:
        return []

    results: list[BookResult] = []
    seen_msg_keys: set[tuple[int, int]] = set()
    scanned_channel_ids: set[int] = set()

    tg_doc_queries: list[str] = []
    for m in (analysis.must_match_terms or [])[:3]:
        if m not in tg_doc_queries:
            tg_doc_queries.append(m)
    if analysis.must_match_terms and analysis.subject:
        comb_q = f"{analysis.must_match_terms[0]} {analysis.subject}"
        if comb_q not in tg_doc_queries:
            tg_doc_queries.append(comb_q)
    if not tg_doc_queries:
        tg_doc_queries.append(" ".join(extract_tokens(analysis.title)[:3]) or analysis.title[:32])
    tg_doc_queries = tg_doc_queries[:3]

    def _consider_tg_message(msg: Any, entity: Any, full_cid: int, *, boost: float = 15.0) -> None:
        if full_cid == TARGET_CHAT_ID:
            return
        key_id = (full_cid, int(msg.id))
        if key_id in seen_msg_keys:
            return
        fname, caption, size_mb = _extract_doc_info(msg)
        if not fname:
            return
        ok, sc = evaluate_hard_relevance(fname, analysis, extra_text=caption, strict=True)
        if not ok:
            return
        seen_msg_keys.add(key_id)
        ch_uname = getattr(entity, "username", None)
        ch_title = getattr(entity, "title", None) or ch_uname or "Public Telegram"
        src_lbl = f"Telegram (@{ch_uname})" if ch_uname else f"Telegram ({str(ch_title)[:24]})"
        link = _build_tg_message_link(entity, full_cid, int(msg.id))
        display_title = fname
        if caption and analysis.must_match_terms and not any(m in normalize_text(fname) for m in analysis.must_match_terms):
            cap_ln = caption.splitlines()[0][:55].strip()
            if cap_ln:
                display_title = f"{fname} ({cap_ln})"
        results.append(BookResult(
            title=display_title[:115],
            source="telegram",
            source_label=src_lbl,
            url=link,
            tg_chat_id=full_cid,
            tg_message_id=int(msg.id),
            size_mb=size_mb,
            score=round(sc + boost, 2),
            extra=caption[:120],
        ))

    async def _scan_public_entity(entity: Any, queries: list[str]) -> None:
        eid = int(getattr(entity, "id", 0) or 0)
        if not eid or eid in scanned_channel_ids:
            return
        scanned_channel_ids.add(eid)
        full_cid = int(f"-100{eid}") if (getattr(entity, "broadcast", False) or getattr(entity, "megagroup", False)) else eid
        try:
            inp_peer = await client.get_input_entity(entity)
        except Exception:
            return

        for q_try in queries[:2]:
            try:
                mres = await client(SearchRequest(
                    peer=inp_peer,
                    q=q_try[:45],
                    filter=InputMessagesFilterDocument(),
                    min_date=None,
                    max_date=None,
                    offset_id=0,
                    add_offset=0,
                    limit=8,
                    max_id=0,
                    min_id=0,
                    hash=0,
                ))
                for msg in getattr(mres, "messages", None) or []:
                    _consider_tg_message(msg, entity, full_cid, boost=18.0)
            except Exception:
                continue

    async def _run_telethon() -> None:
        if not client.is_connected():
            await client.connect()
        if not await client.is_user_authorized():
            return

        web_channels_to_scan: list[str] = []
        for uname, mid in (web_tme_refs or [])[:12]:
            if mid:
                try:
                    ent = await client.get_entity(uname)
                    msg = await client.get_messages(ent, ids=mid)
                    if msg:
                        eid = int(getattr(ent, "id", 0) or 0)
                        full_cid = int(f"-100{eid}") if (getattr(ent, "broadcast", False) or getattr(ent, "megagroup", False)) else eid
                        _consider_tg_message(msg, ent, full_cid, boost=24.0)
                except Exception:
                    pass
            if uname.lower() not in web_channels_to_scan:
                web_channels_to_scan.append(uname.lower())

        for uname in web_channels_to_scan[:6]:
            try:
                ent = await client.get_entity(uname)
                await _scan_public_entity(ent, tg_doc_queries)
            except Exception:
                continue

        discovered_public: list[Any] = []
        seen_disc_ids: set[int] = set(scanned_channel_ids)

        for ck in (analysis.channel_keywords or tg_doc_queries)[:6]:
            try:
                cres = await client(ContactsSearchRequest(q=ck[:35], limit=10))
                for ch in getattr(cres, "chats", None) or []:
                    is_pub_ch = getattr(ch, "broadcast", False) or getattr(ch, "megagroup", False)
                    if is_pub_ch and getattr(ch, "username", None) and int(ch.id) not in seen_disc_ids:
                        seen_disc_ids.add(int(ch.id))
                        discovered_public.append(ch)
            except Exception:
                continue

        for ch in discovered_public[:14]:
            await _scan_public_entity(ch, tg_doc_queries)
            if len(results) >= limit:
                break

        for q_try in tg_doc_queries[:2]:
            try:
                gres = await client(SearchGlobalRequest(
                    q=q_try[:45],
                    filter=InputMessagesFilterDocument(),
                    min_date=None,
                    max_date=None,
                    offset_rate=0,
                    offset_peer=InputPeerEmpty(),
                    offset_id=0,
                    limit=25,
                ))
                chats_map = {int(c.id): c for c in (getattr(gres, "chats", None) or []) if hasattr(c, "id")}
                for msg in getattr(gres, "messages", None) or []:
                    peer = getattr(msg, "peer_id", None)
                    raw_cid = getattr(peer, "channel_id", None) or getattr(peer, "chat_id", None) or getattr(peer, "user_id", None)
                    if not raw_cid:
                        continue
                    ent = chats_map.get(int(raw_cid))
                    full_cid = int(f"-100{raw_cid}") if getattr(peer, "channel_id", None) else int(raw_cid)
                    _consider_tg_message(msg, ent, full_cid, boost=16.0)
            except Exception as exc:
                logger.debug("Telethon SearchGlobalRequest error for %r: %s", q_try, exc)

        if len(results) < limit:
            try:
                from telethon.tl.functions.channels import SearchPostsRequest
                for q_try in tg_doc_queries[:1]:
                    pres = await client(SearchPostsRequest(
                        hashtag="",
                        query=q_try[:40],
                        offset_rate=0,
                        offset_peer=InputPeerEmpty(),
                        offset_id=0,
                        limit=15,
                    ))
                    chats_map = {int(c.id): c for c in (getattr(pres, "chats", None) or []) if hasattr(c, "id")}
                    for msg in getattr(pres, "messages", None) or []:
                        peer = getattr(msg, "peer_id", None)
                        raw_cid = getattr(peer, "channel_id", None)
                        if not raw_cid:
                            continue
                        ent = chats_map.get(int(raw_cid))
                        _consider_tg_message(msg, ent, int(f"-100{raw_cid}"), boost=20.0)
            except Exception:
                pass

    try:
        async with _TELETHON_LOCK:
            await asyncio.wait_for(_run_telethon(), timeout=24.0)
    except Exception as exc:
        logger.warning("Whole-Telegram public search timed out/failed: %s", exc)

    results.sort(key=lambda r: -r.score)
    return results[:limit]


_RELAY_PENDING: dict[str, Any] = {
    "active": False,
    "sender_id": 0,
    "future": None,
}


def consume_relay_document(sender_id: int, file_id: str, file_size: int = 0) -> bool:
    """Capture Telegram file_id from Telethon's forwarded/uploaded relay message."""
    if not _RELAY_PENDING.get("active"):
        return False
    expected_sender = int(_RELAY_PENDING.get("sender_id") or 0)
    if expected_sender and int(sender_id) != expected_sender:
        return False
    fut = _RELAY_PENDING.get("future")
    if fut is None or fut.done():
        return False
    fut.set_result(file_id)
    return True


async def _resolve_telethon_msg(client, chat_id: int, message_id: int, source_url: str = ""):
    """Resolve Telegram message via numeric chat_id or t.me/username fallback."""
    target_chat: Any = chat_id
    msg = None
    try:
        msg = await client.get_messages(target_chat, ids=message_id)
    except Exception:
        msg = None

    if not msg and source_url:
        m_u = re.search(r"t\.me/([A-Za-z0-9_]{4,})/\d+", source_url)
        if m_u:
            target_chat = m_u.group(1)
            try:
                msg = await client.get_messages(target_chat, ids=message_id)
            except Exception:
                msg = None
    return target_chat, msg


async def relay_telegram_pdf_to_bot(
    chat_id: int,
    message_id: int,
    bot_username: str,
    source_url: str = "",
) -> tuple[str | None, str]:
    """Zero-download instant forward via Telethon -> Bot DM (works up to 2 GB / 4 GB)."""
    if not bot_username:
        return None, "no_bot_username"
    try:
        from app.services.telethon_resolver import _get_client
    except Exception:
        return None, "telethon_unavailable"

    client = _get_client()
    if client is None:
        return None, "telethon_unconfigured"

    async def _relay() -> tuple[str | None, str]:
        if not client.is_connected():
            await client.connect()
        if not await client.is_user_authorized():
            return None, "telethon_unauthorized"

        me = await client.get_me()
        if not me:
            return None, "telethon_no_me"

        target_chat, msg = await _resolve_telethon_msg(client, chat_id, message_id, source_url)
        if not msg or not getattr(msg, "document", None):
            return None, "not_found"

        chat_ent = getattr(msg, "chat", None)
        if getattr(msg, "noforwards", False) or getattr(chat_ent, "noforwards", False):
            return None, "noforwards"

        bot_peer = "@" + bot_username.lstrip("@")
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[str] = loop.create_future()
        _RELAY_PENDING["active"] = True
        _RELAY_PENDING["sender_id"] = int(me.id)
        _RELAY_PENDING["future"] = fut

        fwd_msgs = None
        try:
            fwd_msgs = await client.forward_messages(bot_peer, message_id, target_chat)
            file_id = await asyncio.wait_for(fut, timeout=15.0)
            return file_id, ""
        except asyncio.TimeoutError:
            return None, "relay_timeout"
        except Exception as exc:
            low = str(exc).lower()
            if any(
                k in low
                for k in (
                    "noforwards",
                    "protected",
                    "restricted",
                    "can't forward",
                    "cannot forward",
                    "chat_forwards_restricted",
                )
            ):
                return None, "noforwards"
            return None, f"relay_err:{str(exc)[:80]}"
        finally:
            _RELAY_PENDING["active"] = False
            _RELAY_PENDING["future"] = None
            if fwd_msgs:
                try:
                    ids = [m.id for m in fwd_msgs] if isinstance(fwd_msgs, list) else [fwd_msgs.id]
                    await client.delete_messages(bot_peer, ids)
                except Exception:
                    pass

    try:
        async with _TELETHON_LOCK:
            return await asyncio.wait_for(_relay(), timeout=25.0)
    except asyncio.TimeoutError:
        return None, "relay_timeout"
    except Exception as exc:
        logger.warning("relay_telegram_pdf_to_bot failed: %s", exc)
        return None, f"relay_err:{str(exc)[:80]}"


async def upload_file_via_telethon_relay(
    file_path: Path,
    bot_username: str,
    progress_cb=None,
) -> tuple[str | None, str]:
    """Upload large local files (up to 2 GB / 4 GB) via Telethon -> Bot DM to bypass 50 MB Bot API limit."""
    import time
    if not bot_username:
        return None, "no_bot_username"
    try:
        from app.services.telethon_resolver import _get_client
    except Exception:
        return None, "telethon_unavailable"

    client = _get_client()
    if client is None:
        return None, "telethon_unconfigured"

    async def _up() -> tuple[str | None, str]:
        if not client.is_connected():
            await client.connect()
        if not await client.is_user_authorized():
            return None, "telethon_unauthorized"

        me = await client.get_me()
        if not me:
            return None, "telethon_no_me"

        bot_peer = "@" + bot_username.lstrip("@")
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[str] = loop.create_future()
        _RELAY_PENDING["active"] = True
        _RELAY_PENDING["sender_id"] = int(me.id)
        _RELAY_PENDING["future"] = fut

        last_emit = [0.0]

        async def _on_prog(sent: int, tot: int):
            if not progress_cb:
                return
            now = time.monotonic()
            if tot > 0 and sent < tot and (now - last_emit[0]) < 1.5:
                return
            last_emit[0] = now
            try:
                res = progress_cb(sent, tot)
                if asyncio.iscoroutine(res):
                    await res
            except Exception:
                pass

        sent_msg = None
        try:
            sent_msg = await client.send_file(
                bot_peer,
                str(file_path),
                force_document=True,
                progress_callback=_on_prog if progress_cb else None,
            )
            file_id = await asyncio.wait_for(fut, timeout=20.0)
            return file_id, ""
        except Exception as exc:
            return None, f"telethon_upload_err:{str(exc)[:90]}"
        finally:
            _RELAY_PENDING["active"] = False
            _RELAY_PENDING["future"] = None
            if sent_msg:
                try:
                    await client.delete_messages(bot_peer, [sent_msg.id])
                except Exception:
                    pass

    try:
        async with _TELETHON_LOCK:
            return await asyncio.wait_for(_up(), timeout=600.0)
    except asyncio.TimeoutError:
        return None, "Large file upload timed out."
    except Exception as exc:
        logger.warning("upload_file_via_telethon_relay failed: %s", exc)
        return None, f"Upload error: {str(exc)[:90]}"


async def download_telegram_pdf(
    chat_id: int,
    message_id: int,
    fallback_name: str = "book.pdf",
    progress_cb=None,
    source_url: str = "",
) -> tuple[Path | None, str]:
    import time
    try:
        from app.services.telethon_resolver import _get_client
    except Exception:
        return None, "Telethon session is currently unavailable."

    client = _get_client()
    if client is None:
        return None, "Telethon client is not configured."

    async def _dl() -> tuple[Path | None, str]:
        if not client.is_connected():
            await client.connect()
        if not await client.is_user_authorized():
            return None, "Telethon session is not authorized."

        me = await client.get_me()
        max_bytes = (
            int(3.9 * 1024 * 1024 * 1024)
            if getattr(me, "premium", False)
            else int(1.95 * 1024 * 1024 * 1024)
        )

        _, msg = await _resolve_telethon_msg(client, chat_id, message_id, source_url)
        if not msg or not getattr(msg, "document", None):
            return None, "This PDF message could not be found on Telegram (it may be deleted or private)."
        size = int(getattr(msg.document, "size", 0) or 0)
        if size > max_bytes:
            return None, f"File size ({size / (1024*1024):.1f} MB) exceeds Telegram account limit."

        safe_name = re.sub(r"[^A-Za-z0-9._\-\s]+", "_", fallback_name or "book.pdf").strip() or "book.pdf"
        if not safe_name.lower().endswith(".pdf"):
            safe_name += ".pdf"
        tmp_dir = Path(tempfile.mkdtemp(prefix="elisha_tgpdf_"))
        out_path = tmp_dir / safe_name[:90]

        last_emit = [0.0]

        async def _on_prog(rec: int, tot: int):
            if not progress_cb:
                return
            now = time.monotonic()
            if tot > 0 and rec < tot and (now - last_emit[0]) < 1.5:
                return
            last_emit[0] = now
            try:
                res = progress_cb(rec, tot)
                if asyncio.iscoroutine(res):
                    await res
            except Exception:
                pass

        downloaded = await client.download_media(
            msg,
            file=str(out_path),
            progress_callback=_on_prog if progress_cb else None,
        )
        if not downloaded or not Path(downloaded).exists():
            return None, "Failed to download the PDF from Telegram."
        return Path(downloaded), ""

    try:
        async with _TELETHON_LOCK:
            return await asyncio.wait_for(_dl(), timeout=600.0)
    except asyncio.TimeoutError:
        return None, "Download timed out. Please open the source link instead."
    except Exception as exc:
        logger.warning("download_telegram_pdf failed: %s", exc)
        return None, f"Download error: {str(exc)[:100]}"



# ==============================================================================
# 6. UNIFIED GLOBAL ORCHESTRATOR (FOR /find)
# ==============================================================================
async def hunt_books_global(
    analysis: BookQueryAnalysis,
    *,
    include_vault: bool = True,
) -> list[BookResult]:
    results: list[BookResult] = []
    web_tme_refs: list[tuple[str, int | None]] = []

    if include_vault:
        vault_rows, _ = search_group_library_ai(analysis.title, analysis=analysis, limit=8, strict=True)
        vault_rows = await verify_and_prune_deleted_pdfs(vault_rows, max_check=8)
        for r in vault_rows[:6]:
            results.append(BookResult(
                title=r["filename"],
                source="vault",
                source_label="Group Library Vault",
                url=r["message_link"],
                tg_chat_id=r["chat_id"],
                tg_message_id=r["message_id"],
                score=r["score"] + 15.0,
            ))

    results.extend(_search_ncert_official(analysis))

    async with httpx.AsyncClient(headers=HTTP_HEADERS, follow_redirects=True) as client:
        web_gathered = await asyncio.gather(
            _search_google_via_gemini(client, analysis),
            _search_bing_web(client, analysis),
            _search_yahoo_web(client, analysis),
            _search_ddg_get(client, analysis),
            _search_internet_archive(client, analysis),
            _search_openlibrary(client, analysis),
            return_exceptions=True,
        )

    for g in web_gathered:
        if isinstance(g, tuple) and len(g) == 2:
            items, trefs = g
            if isinstance(items, list):
                results.extend(items)
            if isinstance(trefs, list):
                web_tme_refs.extend(trefs)
        elif isinstance(g, list):
            results.extend(g)

    tg_results = await search_telegram_pdfs(analysis, web_tme_refs=web_tme_refs, limit=16)
    results.extend(tg_results)

    dedup: list[BookResult] = []
    seen_url: set[str] = set()
    seen_tg: set[tuple[int, int]] = set()
    seen_title: set[str] = set()

    results.sort(key=lambda r: (-(1 if r.can_send_pdf else 0), -r.score))
    for r in results:
        u_key = (r.pdf_url or r.url or "").strip().lower().rstrip("/")
        if u_key and u_key in seen_url:
            continue
        if r.tg_chat_id and r.tg_message_id:
            tk = (r.tg_chat_id, r.tg_message_id)
            if tk in seen_tg:
                continue
            seen_tg.add(tk)
        t_key = normalize_text(r.title)[:55]
        if t_key and t_key in seen_title and not r.can_send_pdf:
            continue
        if u_key:
            seen_url.add(u_key)
        if t_key:
            seen_title.add(t_key)
        dedup.append(r)

    return dedup[:30]


# ==============================================================================
# 7. SAFE STREAMING WEB PDF DOWNLOADER
# ==============================================================================
async def download_web_pdf(url: str, fallback_name: str = "book.pdf") -> tuple[Path | None, str]:
    if not url or not url.startswith(("http://", "https://")):
        return None, "No direct PDF URL is available for this result."

    safe_name = re.sub(r"[^A-Za-z0-9._\-\s]+", "_", fallback_name or "book.pdf").strip() or "book.pdf"
    if not safe_name.lower().endswith(".pdf"):
        safe_name = safe_name[:80] + ".pdf"

    tmp_dir = Path(tempfile.mkdtemp(prefix="elisha_webpdf_"))
    out_path = tmp_dir / safe_name[:90]

    try:
        async with httpx.AsyncClient(headers=HTTP_HEADERS, follow_redirects=True, timeout=45.0) as client:
            async with client.stream("GET", url) as resp:
                if resp.status_code != 200:
                    return None, f"Server returned HTTP {resp.status_code}. Please open the source link instead."
                clen = resp.headers.get("content-length")
                if clen and clen.isdigit() and int(clen) > MAX_DOWNLOAD_BYTES:
                    mb = int(clen) / (1024 * 1024)
                    return None, f"PDF size is {mb:.1f} MB (exceeds the 45 MB bot upload limit). Please use the source link."

                total = 0
                first_chunk = b""
                with out_path.open("wb") as fh:
                    async for chunk in resp.aiter_bytes(chunk_size=65536):
                        if not first_chunk:
                            first_chunk = chunk[:16]
                            ctype = str(resp.headers.get("content-type") or "").lower()
                            if (b"%PDF" not in first_chunk) and ("pdf" not in ctype):
                                return None, "This URL points to a webpage or preview rather than a direct PDF file. Please open the source link."
                        total += len(chunk)
                        if total > MAX_DOWNLOAD_BYTES:
                            return None, "PDF size exceeds the 45 MB bot upload limit. Please use the source link."
                        fh.write(chunk)

                if total < 512:
                    return None, "The downloaded file is empty or invalid. Please open the source link."
        return out_path, ""
    except Exception as exc:
        logger.warning("download_web_pdf failed for %s: %s", url, exc)
        try:
            if out_path.exists():
                out_path.unlink()
        except OSError:
            pass
        return None, f"Direct download failed ({str(exc)[:80]}). Please open the source link."
