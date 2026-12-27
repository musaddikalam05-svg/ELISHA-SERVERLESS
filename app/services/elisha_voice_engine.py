# -*- coding: utf-8 -*-
"""✨ELISHA v59 Pro — Google AI Studio Free Smiling Girl Voice Engine (Primary) + Sarvam v4-Flash/v3 + ElevenLabs + Studio Auto-Fix DSP.

Key Upgrades:
- Dedicated Google AI Studio Free API Key (`AIza...`) support via `/voice` 1-tap paste wizard (strictly skips Vertex `AQ.` keys that cause HTTP 403!)
- 6 Expressive Google Gemini Native Audio Female Voices (Aoede, Zephyr, Leda, Callirrhoe, Autonoe, Kore) with smiling 18-year-old Indian Hinglish acting directions
- Live Key Validator (`validate_and_save_gemini_tts_key`) that tests real audio generation before locking
- Automatic fallback to Sarvam Bulbul v4-Flash / v3 -> ElevenLabs v2 -> Edge-TTS if free daily quota is ever hit
- Zero-Crack / Zero-Break Studio Auto-Fixation DSP (48kHz 64kbps OPUS) + AI Auto-Find Best Voice across Google, Sarvam & ElevenLabs
"""
from __future__ import annotations

import asyncio
import base64
import difflib
import gc
import io
import logging
import math
import os
import random
import re
import shutil
import sqlite3
import struct
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Any

logger = logging.getLogger("elisha.voice_engine")

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
VOICE_DB_PATH = DATA_DIR / "elisha_voice_prefs.db"

MAX_VOICE_DURATION_SEC = 60
MAX_VOICE_BYTES = 4 * 1024 * 1024

VALID_MODES: tuple[str, ...] = ("always", "sometimes", "voice_only", "text_only")
MODE_LABELS: dict[str, str] = {
    "always": "🔊 Every Msg Voice",
    "sometimes": "✨ Sometimes (Smart)",
    "voice_only": "🎙️ Only Voice-to-Voice",
    "text_only": "💬 Only Text",
}

SPEED_PRESETS: dict[str, dict[str, str]] = {
    "soft": {"label": "🐢 Soft", "rate_delta": "-4%", "pace_delta": "-0.05", "el_speed": "0.96", "g_pace": "slightly relaxed and gentle pace"},
    "normal": {"label": "⚡ Natural", "rate_delta": "+0%", "pace_delta": "0.00", "el_speed": "1.00", "g_pace": "smooth natural conversational pace"},
    "lively": {"label": "🚀 Lively", "rate_delta": "+4%", "pace_delta": "+0.05", "el_speed": "1.04", "g_pace": "lively upbeat conversational pace"},
}

TONE_LEVELS: dict[str, dict[str, str]] = {
    "smooth": {
        "label": "🙂 Ultra Smooth",
        "sarvam_temp": "0.54",
        "v4_pitch": "0.00",
        "eleven_stab": "0.60",
        "eleven_style": "0.24",
        "g_smile": "a soft, calm, warm smile",
    },
    "sweet": {
        "label": "😊 Sweet Smile",
        "sarvam_temp": "0.60",
        "v4_pitch": "0.05",
        "eleven_stab": "0.54",
        "eleven_style": "0.35",
        "g_smile": "a sweet, warm, genuine smile in her voice",
    },
    "lively": {
        "label": "✨ Lively Smile",
        "sarvam_temp": "0.65",
        "v4_pitch": "0.10",
        "eleven_stab": "0.49",
        "eleven_style": "0.42",
        "g_smile": "a bright, cheerful, playful smile and light bubbly energy",
    },
}

ENGINE_PRIORITY_OPTIONS: dict[str, str] = {
    "google_first": "💎 Google Smiling → Sarvam → Eleven",
    "sarvam_first": "🇮🇳 Sarvam v4/v3 → Google → Eleven",
    "eleven_first": "✨ ElevenLabs → Google → Sarvam",
}

# ==============================================================================
# COMPLETE 26-VOICE DISTINCT GIRL CATALOG:
#   - 6 Google AI Studio Free Smiling Female Voices (Primary — group="google")
#   - 6 Sarvam Bulbul v4-Flash Companion Voices (group="v4")
#   - 14 Sarvam Bulbul v3 Female Voices (group="v3")
# ==============================================================================
GIRL_VOICE_PRESETS: dict[str, dict[str, str]] = {
    # --- TIER 1: GOOGLE AI STUDIO FREE SMILING GIRL VOICES (GEMINI 2.5 FLASH TTS) ---
    "g_aoede": {
        "id": "g_aoede",
        "group": "google",
        "label": "💎 Aoede (Sweet 18yr Smile · Best)",
        "short": "💎 Aoede Smile",
        "gemini_voice": "Aoede",
        "gemini_vibe": "a sweet, breezy, warm 18-year-old Indian college girl best friend talking naturally in Hinglish",
        "sarvam_model": "bulbul:v4-flash",
        "sarvam_speaker": "ishita_enhi_companion",
        "sarvam_lang": "hi-IN",
        "sarvam_pace": "1.03",
        "eleven_voice_id": "21m00Tcm4TlvDq8ikWAM",
        "desc": "Warm, smooth, naturally smiling 18-year-old Indian girl bestie voice (Google Free TTS)",
    },
    "g_zephyr": {
        "id": "g_zephyr",
        "group": "google",
        "label": "✨ Zephyr (Bright & Playful)",
        "short": "✨ Zephyr Cute",
        "gemini_voice": "Zephyr",
        "gemini_vibe": "a bright, cheerful, cute and playfully teasing 18-year-old Indian girl friend talking in Hinglish",
        "sarvam_model": "bulbul:v4-flash",
        "sarvam_speaker": "aparna_hi_customer",
        "sarvam_lang": "hi-IN",
        "sarvam_pace": "1.04",
        "eleven_voice_id": "MF3mGyEYCl7XYWbV9V6O",
        "desc": "Bright, lively & playful smiling Hinglish girl voice (Google Free TTS)",
    },
    "g_leda": {
        "id": "g_leda",
        "group": "google",
        "label": "🌸 Leda (Soft & Sweet 18yr)",
        "short": "🌸 Leda Sweet",
        "gemini_voice": "Leda",
        "gemini_vibe": "a soft, youthful, sweet and caring 18-year-old Indian girl talking gently to her close friend in Hinglish",
        "sarvam_model": "bulbul:v4-flash",
        "sarvam_speaker": "roopa_hi_companion",
        "sarvam_lang": "hi-IN",
        "sarvam_pace": "1.01",
        "eleven_voice_id": "EXAVITQu4vr4xnSDxMaL",
        "desc": "Youthful, gentle & super sweet caring girl tone (Google Free TTS)",
    },
    "g_callirrhoe": {
        "id": "g_callirrhoe",
        "group": "google",
        "label": "🎀 Callirrhoe (Relaxed Bestie)",
        "short": "🎀 Callirrhoe",
        "gemini_voice": "Callirrhoe",
        "gemini_vibe": "an easy-going, relaxed, smiling young Indian girl chatting casually with her best friend in Hinglish",
        "sarvam_model": "bulbul:v4-flash",
        "sarvam_speaker": "sanchita_en_companion",
        "sarvam_lang": "hi-IN",
        "sarvam_pace": "1.02",
        "eleven_voice_id": "21m00Tcm4TlvDq8ikWAM",
        "desc": "Easy-going, warm & relaxed everyday girl-friend voice (Google Free TTS)",
    },
    "g_autonoe": {
        "id": "g_autonoe",
        "group": "google",
        "label": "🦋 Autonoe (Bubbly & Witty)",
        "short": "🦋 Autonoe",
        "gemini_voice": "Autonoe",
        "gemini_vibe": "a bright, expressive, witty 19-year-old Indian college girl with lively smiling charm in Hinglish",
        "sarvam_model": "bulbul:v4-flash",
        "sarvam_speaker": "shalini_enhi_companion",
        "sarvam_lang": "hi-IN",
        "sarvam_pace": "1.04",
        "eleven_voice_id": "XB0fDUnXU5powFXDhCwa",
        "desc": "Expressive, upbeat & witty Hinglish girl voice (Google Free TTS)",
    },
    "g_kore": {
        "id": "g_kore",
        "group": "google",
        "label": "🌙 Kore (Calm Late-Night)",
        "short": "🌙 Kore Calm",
        "gemini_voice": "Kore",
        "gemini_vibe": "a calm, warm, reassuring young Indian girl talking softly at night in natural Hinglish",
        "sarvam_model": "bulbul:v3",
        "sarvam_speaker": "kavya",
        "sarvam_lang": "hi-IN",
        "sarvam_pace": "0.98",
        "eleven_voice_id": "XB0fDUnXU5powFXDhCwa",
        "desc": "Calm, soothing & cozy late-night best-friend voice (Google Free TTS)",
    },

    # --- TIER 2: SARVAM BULBUL v4-FLASH COMPANION VOICES (6) ---
    "v4_ishita": {
        "id": "v4_ishita",
        "group": "v4",
        "label": "🌟 Ishita Companion (v4-Flash · Hinglish)",
        "short": "🌟 Ishita v4",
        "gemini_voice": "Aoede",
        "gemini_vibe": "a sweet, warm 18-year-old Indian girl talking in Hinglish",
        "sarvam_model": "bulbul:v4-flash",
        "sarvam_speaker": "ishita_enhi_companion",
        "sarvam_lang": "hi-IN",
        "sarvam_pace": "1.03",
        "eleven_voice_id": "21m00Tcm4TlvDq8ikWAM",
        "desc": "Expressive English+Hindi companion girl voice — warm & natural",
    },
    "v4_roopa": {
        "id": "v4_roopa",
        "group": "v4",
        "label": "🌸 Roopa Companion (v4-Flash · Soothing)",
        "short": "🌸 Roopa v4",
        "gemini_voice": "Leda",
        "gemini_vibe": "a soft, sweet 18-year-old Indian girl talking in Hinglish",
        "sarvam_model": "bulbul:v4-flash",
        "sarvam_speaker": "roopa_hi_companion",
        "sarvam_lang": "hi-IN",
        "sarvam_pace": "1.01",
        "eleven_voice_id": "EXAVITQu4vr4xnSDxMaL",
        "desc": "Soothing, soft-spoken & expressive Hindi companion girl voice",
    },
    "v4_aparna": {
        "id": "v4_aparna",
        "group": "v4",
        "label": "✨ Aparna Lively (v4-Flash · Warm)",
        "short": "✨ Aparna v4",
        "gemini_voice": "Zephyr",
        "gemini_vibe": "a warm, lively Indian girl talking in Hinglish",
        "sarvam_model": "bulbul:v4-flash",
        "sarvam_speaker": "aparna_hi_customer",
        "sarvam_lang": "hi-IN",
        "sarvam_pace": "1.03",
        "eleven_voice_id": "MF3mGyEYCl7XYWbV9V6O",
        "desc": "Warm, lively & super clear Indian female conversational voice",
    },
    "v4_shalini": {
        "id": "v4_shalini",
        "group": "v4",
        "label": "💫 Shalini Companion (v4-Flash · Hinglish)",
        "short": "💫 Shalini v4",
        "gemini_voice": "Autonoe",
        "gemini_vibe": "an expressive, witty Indian girl talking in Hinglish",
        "sarvam_model": "bulbul:v4-flash",
        "sarvam_speaker": "shalini_enhi_companion",
        "sarvam_lang": "hi-IN",
        "sarvam_pace": "1.04",
        "eleven_voice_id": "XB0fDUnXU5powFXDhCwa",
        "desc": "Expressive English+Hindi companion voice with distinctive character",
    },
    "v4_sanchita": {
        "id": "v4_sanchita",
        "group": "v4",
        "label": "🎀 Sanchita Companion (v4-Flash · Lively)",
        "short": "🎀 Sanchita v4",
        "gemini_voice": "Callirrhoe",
        "gemini_vibe": "a cheerful, friendly Indian girl talking in Hinglish",
        "sarvam_model": "bulbul:v4-flash",
        "sarvam_speaker": "sanchita_en_companion",
        "sarvam_lang": "hi-IN",
        "sarvam_pace": "1.02",
        "eleven_voice_id": "21m00Tcm4TlvDq8ikWAM",
        "desc": "Bright, lively & full Indian girl companion voice",
    },
    "v4_aparna_ed": {
        "id": "v4_aparna_ed",
        "group": "v4",
        "label": "🎓 Aparna Study (v4-Flash · Engaging)",
        "short": "🎓 Aparna Ed",
        "gemini_voice": "Leda",
        "gemini_vibe": "a friendly study mentor Indian girl talking in Hinglish",
        "sarvam_model": "bulbul:v4-flash",
        "sarvam_speaker": "aparna_en_edtech",
        "sarvam_lang": "hi-IN",
        "sarvam_pace": "1.02",
        "eleven_voice_id": "EXAVITQu4vr4xnSDxMaL",
        "desc": "Engaging, upbeat & crystal-clear study mentor female voice",
    },

    # --- TIER 3: SARVAM BULBUL v3 — ALL 14 DISTINCT FEMALE VOICES ---
    "priya": {"id": "priya", "group": "v3", "label": "✨ Priya (v3 · Cheerful)", "short": "✨ Priya", "gemini_voice": "Aoede", "gemini_vibe": "a cheerful Indian girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "priya", "sarvam_lang": "hi-IN", "sarvam_pace": "1.01", "eleven_voice_id": "21m00Tcm4TlvDq8ikWAM", "desc": "Cheerful, engaging & warm Indian girl voice"},
    "ritu": {"id": "ritu", "group": "v3", "label": "🌸 Ritu (v3 · Lively)", "short": "🌸 Ritu", "gemini_voice": "Leda", "gemini_vibe": "a lively Indian girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "ritu", "sarvam_lang": "hi-IN", "sarvam_pace": "1.00", "eleven_voice_id": "EXAVITQu4vr4xnSDxMaL", "desc": "Expressive, lively & friendly conversational voice"},
    "neha": {"id": "neha", "group": "v3", "label": "⚡ Neha (v3 · Energetic)", "short": "⚡ Neha", "gemini_voice": "Zephyr", "gemini_vibe": "an energetic Indian girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "neha", "sarvam_lang": "hi-IN", "sarvam_pace": "1.01", "eleven_voice_id": "MF3mGyEYCl7XYWbV9V6O", "desc": "Energetic, warm & bright Indian girl voice"},
    "pooja": {"id": "pooja", "group": "v3", "label": "🌺 Pooja (v3 · Sweet)", "short": "🌺 Pooja", "gemini_voice": "Leda", "gemini_vibe": "a sweet Indian girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "pooja", "sarvam_lang": "hi-IN", "sarvam_pace": "1.00", "eleven_voice_id": "EXAVITQu4vr4xnSDxMaL", "desc": "Sweet, crisp & friendly Hindi-Hinglish voice"},
    "simran": {"id": "simran", "group": "v3", "label": "🦋 Simran (v3 · Playful)", "short": "🦋 Simran", "gemini_voice": "Autonoe", "gemini_vibe": "a playful Indian girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "simran", "sarvam_lang": "hi-IN", "sarvam_pace": "1.02", "eleven_voice_id": "XB0fDUnXU5powFXDhCwa", "desc": "Playful, friendly conversational bestie voice"},
    "kavya": {"id": "kavya", "group": "v3", "label": "🌙 Kavya (v3 · Calm)", "short": "🌙 Kavya", "gemini_voice": "Kore", "gemini_vibe": "a calm Indian girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "kavya", "sarvam_lang": "hi-IN", "sarvam_pace": "0.98", "eleven_voice_id": "XB0fDUnXU5powFXDhCwa", "desc": "Calm, smooth & comforting conversational voice"},
    "ishita": {"id": "ishita", "group": "v3", "label": "🎀 Ishita (v3 · Crisp)", "short": "🎀 Ishita", "gemini_voice": "Aoede", "gemini_vibe": "a crisp young Indian girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "ishita", "sarvam_lang": "hi-IN", "sarvam_pace": "1.02", "eleven_voice_id": "MF3mGyEYCl7XYWbV9V6O", "desc": "Young, crisp & poised Indian girl voice"},
    "shreya": {"id": "shreya", "group": "v3", "label": "💫 Shreya (v3 · Bright)", "short": "💫 Shreya", "gemini_voice": "Aoede", "gemini_vibe": "a bright Indian girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "shreya", "sarvam_lang": "hi-IN", "sarvam_pace": "1.00", "eleven_voice_id": "21m00Tcm4TlvDq8ikWAM", "desc": "Bright, clear & articulate Indian female voice"},
    "suhani": {"id": "suhani", "group": "v3", "label": "🌷 Suhani (v3 · Cute)", "short": "🌷 Suhani", "gemini_voice": "Leda", "gemini_vibe": "a cute Indian girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "suhani", "sarvam_lang": "hi-IN", "sarvam_pace": "1.01", "eleven_voice_id": "EXAVITQu4vr4xnSDxMaL", "desc": "Gentle, cute & sweet young girl voice"},
    "tanya": {"id": "tanya", "group": "v3", "label": "💖 Tanya (v3 · Modern)", "short": "💖 Tanya", "gemini_voice": "Zephyr", "gemini_vibe": "a modern Indian college girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "tanya", "sarvam_lang": "hi-IN", "sarvam_pace": "1.02", "eleven_voice_id": "MF3mGyEYCl7XYWbV9V6O", "desc": "Modern college-girl Hinglish tone"},
    "shruti": {"id": "shruti", "group": "v3", "label": "🌼 Shruti (v3 · Bubbly)", "short": "🌼 Shruti", "gemini_voice": "Aoede", "gemini_vibe": "a bubbly Indian girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "shruti", "sarvam_lang": "hi-IN", "sarvam_pace": "1.01", "eleven_voice_id": "21m00Tcm4TlvDq8ikWAM", "desc": "Soft, bubbly & pleasant Indian female voice"},
    "roopa": {"id": "roopa", "group": "v3", "label": "🪻 Roopa (v3 · Warm)", "short": "🪻 Roopa", "gemini_voice": "Kore", "gemini_vibe": "a warm Indian girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "roopa", "sarvam_lang": "hi-IN", "sarvam_pace": "0.99", "eleven_voice_id": "XB0fDUnXU5powFXDhCwa", "desc": "Velvet warm & gentle Indian girl voice"},
    "rupali": {"id": "rupali", "group": "v3", "label": "💎 Rupali (v3 · Sweet)", "short": "💎 Rupali", "gemini_voice": "Leda", "gemini_vibe": "a sweet Indian girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "rupali", "sarvam_lang": "hi-IN", "sarvam_pace": "1.00", "eleven_voice_id": "EXAVITQu4vr4xnSDxMaL", "desc": "Polished, sweet & clean Indian female voice"},
    "kavitha": {"id": "kavitha", "group": "v3", "label": "🌿 Kavitha (v3 · Soft)", "short": "🌿 Kavitha", "gemini_voice": "Kore", "gemini_vibe": "a soft Indian girl", "sarvam_model": "bulbul:v3", "sarvam_speaker": "kavitha", "sarvam_lang": "hi-IN", "sarvam_pace": "0.99", "eleven_voice_id": "XB0fDUnXU5powFXDhCwa", "desc": "Soft, melodic & calm Indian girl voice"},
}

_PRESET_ALIASES: dict[str, str] = {
    "smile": "g_aoede",
    "neerja": "g_aoede",
    "bubbly": "g_zephyr",
    "ananya": "g_zephyr",
    "sweet": "g_leda",
    "swara": "g_leda",
    "playful": "g_autonoe",
    "latenight": "g_kore",
}

_LAST_ENGINE_STATUS: dict[str, Any] = {
    "engine": "not_run_yet",
    "detail": "Tap 'Set Google Voice Key' or 'Hear Sample' to test.",
    "ts": 0.0,
    "autofix_applied": False,
    "quality_retries": 0,
    "last_duration_s": 0.0,
    "gemini_discovered_tts": [],
    "gemini_last_err": "",
    "sarvam_last_err": "",
    "eleven_last_err": "",
}
_GEMINI_TTS_MODELS_CACHE: list[str] = []
_GEMINI_TTS_MODELS_TS: float = 0.0
_ELEVEN_FREE_VOICES_CACHE: list[dict[str, str]] = []
_ELEVEN_FREE_VOICES_TS: float = 0.0
_ELEVEN_BLOCKED_VOICES: set[str] = set()

VOICE_REQUEST_REGEX = re.compile(
    r"\b(?:voice\s*(?:me|mein|note|msg|message|reply)|awaaz|awaz|bol\s*ke\s*bata|bolkar|speak|audio\s*(?:me|mein|bhej)|sunao|suna\s*do)\b",
    re.IGNORECASE,
)

VOICE_SYSTEM_PROMPT_ADDON = """
SPOKEN HINGLISH VOICE-NOTE MODE (CRITICAL — KEEP YOUR EXACT ELISHA PERSONALITY):
- Stay 100% in your real Elisha Indian female best-friend personality: feminine Hindi grammar ("kar rahi hoon", "samajh gayi", "bataungi", "bolungi"), warm smiling 18-year-old friend vibe, respectful "tum / tumhe / tumhara" (never "tu / tera").
- Your reply will be spoken aloud as a smooth, smiling Telegram girl voice note.
- Output ONLY natural conversational Roman Hinglish (Latin script ONLY — NEVER Devanagari in chat output).
- NEVER include emojis, markdown (** or * or _ or `), hashtags, bullet points, URLs, or brackets.
- Write 2 short, flowing sentences (14 to 35 words max) with simple commas — DO NOT use choppy dots ("...") or exclamation marks after single words, so the voice flows smoothly in one clean breath without pauses or cracks.
- Write abbreviations how they sound when spoken ("Neet" instead of "NEET", "Doctor" instead of "Dr.").
""".strip()

_SPOKEN_REPLACEMENTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bDr\.?\s+", re.IGNORECASE), "Doctor "),
    (re.compile(r"\bMr\.?\s+", re.IGNORECASE), "Mister "),
    (re.compile(r"\bMs\.?\s+", re.IGNORECASE), "Miss "),
    (re.compile(r"\bpls\b", re.IGNORECASE), "please"),
    (re.compile(r"\bplz\b", re.IGNORECASE), "please"),
    (re.compile(r"\bu\b", re.IGNORECASE), "you"),
    (re.compile(r"\br\b", re.IGNORECASE), "are"),
    (re.compile(r"\bmsg\b", re.IGNORECASE), "message"),
    (re.compile(r"\bmsgs\b", re.IGNORECASE), "messages"),
    (re.compile(r"\bvs\.?\b", re.IGNORECASE), "versus"),
    (re.compile(r"\bNEET\b"), "Neet"),
    (re.compile(r"\bJEE\b"), "J E E"),
    (re.compile(r"\bNCERT\b"), "N C E R T"),
    (re.compile(r"\bPYQs?\b", re.IGNORECASE), "P Y Q"),
    (re.compile(r"\bMCQs?\b", re.IGNORECASE), "M C Q"),
    (re.compile(r"\bAIIMS\b"), "Aiims"),
    (re.compile(r"\bMBBS\b"), "M B B S"),
    (re.compile(r"\bNTA\b"), "N T A"),
    (re.compile(r"\bCBT\b"), "C B T"),
    (re.compile(r"\bDM\b"), "D M"),
    (re.compile(r"\bPDFs?\b", re.IGNORECASE), "P D F"),
]

_EMOJI_STRIP_RE = re.compile(
    "["
    "\U0001F1E0-\U0001F1FF"
    "\U0001F300-\U0001F5FF"
    "\U0001F600-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "\u200d"
    "\ufe0f"
    "]+",
    flags=re.UNICODE,
)


# ==============================================================================
# SETTINGS & SQLITE PERSISTENCE
# ==============================================================================
def _normalize_preset_id(raw: str | None) -> str:
    s = str(raw or "g_aoede").strip().lower()
    s = _PRESET_ALIASES.get(s, s)
    return s if s in GIRL_VOICE_PRESETS else "g_aoede"


def _read_env_any(key: str) -> str:
    val = (os.environ.get(key) or "").strip()
    if val:
        return val
    for fname in (".env", ".env.rebranding"):
        p = ROOT_DIR / fname
        if not p.is_file():
            continue
        try:
            for raw_ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                ln = raw_ln.strip()
                if not ln or ln.startswith("#") or "=" not in ln:
                    continue
                k, v = ln.split("=", 1)
                if k.strip() == key:
                    cleaned = v.strip().strip('"').strip("'")
                    if cleaned:
                        return cleaned
        except Exception:
            pass
    return ""


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(str(VOICE_DB_PATH), timeout=15.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA synchronous=NORMAL;")
    con.execute("PRAGMA busy_timeout=10000;")
    return con


def init_voice_db() -> None:
    with _connect() as con:
        con.execute("CREATE TABLE IF NOT EXISTS voice_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS user_voice_prefs (
                user_id INTEGER PRIMARY KEY,
                mode TEXT NOT NULL DEFAULT 'global',
                preset TEXT NOT NULL DEFAULT '',
                updated_ts REAL NOT NULL DEFAULT 0
            )
            """
        )
        con.commit()


def _notify_cloud_sync(reason: str) -> None:
    try:
        import sync_state
        if hasattr(sync_state, "request_instant_sync"):
            sync_state.request_instant_sync(reason)
    except Exception:
        pass


def get_voice_setting(key: str, default: str = "") -> str:
    init_voice_db()
    with _connect() as con:
        row = con.execute("SELECT value FROM voice_settings WHERE key=?", (key,)).fetchone()
    return str(row["value"]) if row else default


def set_voice_setting(key: str, value: str) -> None:
    init_voice_db()
    with _connect() as con:
        con.execute(
            "INSERT INTO voice_settings(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )
        con.commit()
    _notify_cloud_sync(f"voice_cfg:{key}")


def get_dm_voice_mode() -> str:
    m = get_voice_setting("dm_voice_mode", "sometimes").strip().lower()
    return m if m in VALID_MODES else "sometimes"


def get_group_voice_mode() -> str:
    m = get_voice_setting("group_voice_mode", "sometimes").strip().lower()
    return m if m in VALID_MODES else "sometimes"


def get_sometimes_chance_pct() -> int:
    try:
        v = int(get_voice_setting("sometimes_chance_pct", "40"))
        return max(10, min(90, v))
    except Exception:
        return 40


def is_voice_caption_enabled() -> bool:
    return get_voice_setting("voice_caption_enabled", "0").strip().lower() in ("1", "true", "yes", "on")


def is_autofix_dsp_enabled() -> bool:
    return get_voice_setting("autofix_dsp", "1").strip().lower() in ("1", "true", "yes", "on")


def get_tone_level() -> str:
    lv = get_voice_setting("tone_level", "sweet").strip().lower()
    if lv == "gentle":
        lv = "smooth"
    elif lv == "extra":
        lv = "lively"
    return lv if lv in TONE_LEVELS else "sweet"


def get_global_voice_preset() -> str:
    return _normalize_preset_id(get_voice_setting("voice_preset", "g_aoede"))


def get_voice_speed() -> str:
    sp = get_voice_setting("voice_speed", "normal").strip().lower()
    return sp if sp in SPEED_PRESETS else "normal"


def get_gemini_tts_api_key() -> str:
    """Dedicated Google AI Studio Free key (`AIza...`) saved via /voice or env."""
    db_k = get_voice_setting("gemini_tts_api_key", "").strip()
    if db_k:
        return db_k
    for env_k in ("GEMINI_TTS_API_KEY", "AISTUDIO_API_KEY"):
        val = _read_env_any(env_k)
        if val:
            return val
    return ""


def get_gemini_tts_key_pool() -> list[str]:
    """Returns Google AI Studio `AIza...` keys ONLY (strictly filters out Vertex `AQ.` keys that fail TTS with HTTP 403!)."""
    pool: list[str] = []
    dedicated = get_gemini_tts_api_key()
    if dedicated:
        pool.append(dedicated)

    # Also collect any AIza... keys from existing Gemini pool as automatic backup
    for k in _get_gemini_keys_list():
        if k.startswith("AIza") and k not in pool:
            pool.append(k)
    return pool


def get_gemini_tts_key_source() -> str:
    if get_voice_setting("gemini_tts_api_key", "").strip():
        return "Saved in /voice"
    if _read_env_any("GEMINI_TTS_API_KEY") or _read_env_any("AISTUDIO_API_KEY"):
        return "Render/.env"
    if any(k.startswith("AIza") for k in _get_gemini_keys_list()):
        return "Shared AIza Pool"
    return "Not set"


def get_elevenlabs_api_key() -> str:
    return get_voice_setting("elevenlabs_api_key", "").strip() or _read_env_any("ELEVENLABS_API_KEY")


def get_elevenlabs_key_source() -> str:
    if get_voice_setting("elevenlabs_api_key", "").strip():
        return "Saved in /voice"
    if _read_env_any("ELEVENLABS_API_KEY"):
        return "Render/.env"
    return "Not set"


def get_custom_eleven_voice_id() -> str:
    return get_voice_setting("elevenlabs_voice_id", "").strip() or _read_env_any("ELEVENLABS_VOICE_ID")


def get_custom_eleven_voice_name() -> str:
    return get_voice_setting("elevenlabs_voice_name", "").strip()


def get_sarvam_api_key() -> str:
    return get_voice_setting("sarvam_api_key", "").strip() or _read_env_any("SARVAM_API_KEY")


def get_engine_priority() -> str:
    p = get_voice_setting("engine_priority", "google_first").strip().lower()
    return p if p in ENGINE_PRIORITY_OPTIONS else "google_first"


def get_last_engine_status() -> dict[str, Any]:
    return dict(_LAST_ENGINE_STATUS)


def get_user_voice_pref(user_id: int) -> dict[str, str]:
    init_voice_db()
    with _connect() as con:
        row = con.execute("SELECT mode, preset FROM user_voice_prefs WHERE user_id=?", (int(user_id),)).fetchone()
    raw_mode = str((row["mode"] if row else "") or "global").strip().lower()
    eff_mode = raw_mode if raw_mode in VALID_MODES else get_dm_voice_mode()
    raw_preset = str((row["preset"] if row else "") or "").strip().lower()
    eff_preset = _normalize_preset_id(raw_preset) if raw_preset else get_global_voice_preset()
    return {
        "raw_mode": raw_mode if raw_mode in (*VALID_MODES, "global") else "global",
        "mode": eff_mode,
        "preset": eff_preset,
    }


def set_user_voice_pref(user_id: int, *, mode: str | None = None, preset: str | None = None) -> dict[str, str]:
    cur = get_user_voice_pref(user_id)
    new_mode = cur["raw_mode"]
    if mode is not None:
        m = mode.strip().lower()
        if m in (*VALID_MODES, "global"):
            new_mode = m
    new_preset = cur["preset"]
    if preset is not None:
        p = preset.strip().lower()
        new_preset = "" if p == "" else _normalize_preset_id(p)
    with _connect() as con:
        con.execute(
            """
            INSERT INTO user_voice_prefs(user_id, mode, preset, updated_ts)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                mode=excluded.mode,
                preset=excluded.preset,
                updated_ts=excluded.updated_ts
            """,
            (int(user_id), new_mode, new_preset, time.time()),
        )
        con.commit()
    _notify_cloud_sync(f"voice_user:{user_id}")
    return get_user_voice_pref(user_id)


def user_explicitly_asked_voice(text: str) -> bool:
    return bool(VOICE_REQUEST_REGEX.search(str(text or "")))


def should_reply_with_voice(
    *,
    scope: str,
    incoming_is_voice: bool,
    incoming_text: str = "",
    user_id: int | None = None,
) -> bool:
    if scope == "group":
        mode = get_group_voice_mode()
    else:
        mode = get_user_voice_pref(user_id)["mode"] if user_id is not None else get_dm_voice_mode()

    if mode == "text_only":
        return False
    if mode == "always":
        return True
    if mode == "voice_only":
        return bool(incoming_is_voice)
    if incoming_is_voice:
        return True
    if user_explicitly_asked_voice(incoming_text):
        return True
    return random.randint(1, 100) <= get_sometimes_chance_pct()


# ==============================================================================
# STAGE 1: AUTHENTIC CODE-MIXED HINGLISH FORMATTER
# ==============================================================================
def prepare_text_for_speech(raw_text: str) -> str:
    txt = str(raw_text or "").strip()
    if not txt:
        return ""
    txt = re.sub(r"https?://\S+", "", txt)
    txt = re.sub(r"[*_`~#>|\[\](){}]+", " ", txt)
    txt = _EMOJI_STRIP_RE.sub(" ", txt)
    txt = re.sub(r"\s*(?:\.{2,}|…+)\s*", ", ", txt)
    txt = re.sub(r"\s*[•·▪◦—–]\s*", ", ", txt)
    txt = re.sub(r"\s*\n+\s*", ", ", txt)
    txt = re.sub(r"^([A-Za-z\u0900-\u097F]{2,12})\s*!\s+", r"\1, ", txt)
    txt = re.sub(r"!{2,}", "!", txt)
    txt = re.sub(r"\?{2,}", "?", txt)
    txt = re.sub(r",\s*,+", ", ", txt)
    for pat, repl in _SPOKEN_REPLACEMENTS:
        txt = pat.sub(repl, txt)
    txt = re.sub(r"\s{2,}", " ", txt).strip(" ,.-")
    if len(txt) > 420:
        cut = txt[:420]
        last_stop = max(cut.rfind("."), cut.rfind("!"), cut.rfind("?"), cut.rfind(","))
        txt = cut[: last_stop + 1] if last_stop > 140 else cut
    return txt.strip()


def _get_groq_keys_list() -> list[str]:
    keys: list[str] = []
    try:
        from app.services.api_key_manager import get_api_keys
        for _, k in get_api_keys("groq"):
            if k and k not in keys:
                keys.append(k)
    except Exception:
        pass
    env_k = _read_env_any("GROQ_API_KEY")
    if env_k and env_k not in keys:
        keys.append(env_k)
    return keys


def _get_gemini_keys_list() -> list[str]:
    keys: list[str] = []
    try:
        from app.services.gemini_ai import get_all_gemini_key_entries
        for _, k in get_all_gemini_key_entries():
            if k and k not in keys:
                keys.append(k)
    except Exception:
        pass
    try:
        from app.services.api_key_manager import get_api_keys
        for _, k in get_api_keys("gemini"):
            if k and k not in keys:
                keys.append(k)
    except Exception:
        pass
    for ek in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "VERTEX_API_KEY"):
        val = _read_env_any(ek)
        if val and val not in keys:
            keys.append(val)
    return keys


def _clean_code_mixed_script(text: str) -> str:
    s = str(text or "").strip()
    s = re.sub(r"\belisha\b", "एलीशा", s, flags=re.IGNORECASE)
    s = re.sub(r"ओ\s*,\s*हो", "ओहो", s)
    s = re.sub(r"अरे\s*,\s*अरे", "अरे अरे", s)
    s = re.sub(r"\s*(?:\.{2,}|…+)\s*", ", ", s)
    s = re.sub(r"\s*\n+\s*", " ", s)
    s = re.sub(r",\s*,+", ", ", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def build_code_mixed_hinglish_sync(spoken_roman: str) -> str:
    s = prepare_text_for_speech(spoken_roman)
    if not s:
        return ""
    s_pre = re.sub(r"\belisha\b", "एलीशा", s, flags=re.IGNORECASE)

    sys_p = (
        "Rewrite the given Roman Hinglish sentence into natural CODE-MIXED HINGLISH for an expressive Indian female voice:\n"
        "1. Write Hindi words in crisp Hindi Devanagari (e.g. 'मैं', 'बोल रही हूं', 'अब बिल्कुल', 'और', 'में बात होगी', 'बताओ कैसी लगी मेरी नई आवाज़').\n"
        "2. KEEP real English words in normal English Latin letters (e.g. 'smooth', 'sweet', 'smiling', 'voice', 'plan', 'actually', 'ready', 'special', 'chill', 'bestie', 'hey').\n"
        "3. ALWAYS write 'Elisha' as 'एलीशा'.\n"
        "4. Use smooth commas so the sentence flows continuously without abrupt pauses.\n"
        "Output ONLY the final code-mixed line."
    )
    for api_key in _get_groq_keys_list()[:3]:
        try:
            from groq import Groq
            client = Groq(api_key=api_key, timeout=6.0)
            resp = client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=[
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": s_pre},
                ],
                temperature=0.05,
                max_tokens=240,
            )
            out = (resp.choices[0].message.content or "").strip().strip('"').strip("'")
            if out and re.search(r"[\u0900-\u097F]", out):
                return _clean_code_mixed_script(out)
        except Exception:
            continue

    hindi_only_map = {
        "elisha": "एलीशा",
        "main": "मैं", "mein": "में", "me": "में", "hoon": "हूं", "hu": "हूं",
        "hai": "है", "hain": "हैं", "ho": "हो", "kya": "क्या", "kaisa": "कैसा",
        "kaisi": "कैसी", "kaise": "कैसे", "haal": "हाल", "aaj": "आज", "kal": "कल",
        "tum": "तुम", "tumhe": "तुम्हें", "tumhara": "तुम्हारा", "tumhari": "तुम्हारी",
        "tumhare": "तुम्हारे", "mera": "मेरा", "meri": "मेरी", "mere": "मेरे",
        "rahi": "रही", "bol": "बोल", "baat": "बात", "hogi": "होगी", "batao": "बताओ",
        "suno": "सुनो", "yaar": "यार", "achha": "अच्छा", "accha": "अच्छा",
        "arre": "अरे", "are": "अरे", "oho": "ओहो", "nahi": "नहीं", "haan": "हां",
        "bilkul": "बिल्कुल", "padhai": "पढ़ाई", "karo": "करो", "kar": "कर",
        "sakti": "सकती", "lag": "लग", "lagi": "लगी", "awaaz": "आवाज़", "nayi": "नई",
        "ab": "अब", "aur": "और", "bhi": "भी", "toh": "तो", "liye": "लिए", "koi": "कोई",
        "ka": "का", "ki": "की", "ke": "के", "se": "से", "par": "पर", "sab": "सब",
        "theek": "ठीक", "thik": "ठीक", "mat": "मत", "karna": "करना", "chalo": "चलो",
        "abhi": "अभी", "phir": "फिर", "fir": "फिर", "samajh": "समझ", "gayi": "गई",
    }
    tokens = re.split(r"(\W+)", s_pre)
    joined = "".join(hindi_only_map.get(tok.lower(), tok) if tok.isalpha() else tok for tok in tokens)
    return _clean_code_mixed_script(joined)


# ==============================================================================
# STAGE 2: SPEECH-TO-TEXT (GROQ WHISPER + GEMINI AUDIO FALLBACK)
# ==============================================================================
def _transcribe_with_groq_sync(audio_bytes: bytes, filename: str = "voice.ogg") -> str:
    keys = _get_groq_keys_list()
    if not keys:
        return ""
    from groq import Groq
    for api_key in keys[:6]:
        try:
            client = Groq(api_key=api_key, timeout=22.0)
            resp = client.audio.transcriptions.create(
                file=(filename, audio_bytes),
                model="whisper-large-v3-turbo",
                prompt="Hindi, Hinglish, and Indian English casual conversation and NEET JEE study chat.",
                response_format="text",
                temperature=0.0,
            )
            txt = resp.strip() if isinstance(resp, str) else str(getattr(resp, "text", "") or "").strip()
            if txt:
                return txt
        except Exception:
            continue
    return ""


def _transcribe_with_gemini_sync(audio_bytes: bytes, mime_type: str = "audio/ogg") -> str:
    keys = get_gemini_tts_key_pool() or _get_gemini_keys_list()
    if not keys:
        return ""
    import httpx
    b64_audio = base64.b64encode(audio_bytes).decode("ascii")
    payload = {
        "contents": [{
            "parts": [
                {"text": "Transcribe this Telegram voice message accurately in natural Roman Hinglish (Latin letters ONLY). Output ONLY the transcript."},
                {"inline_data": {"mime_type": mime_type, "data": b64_audio}},
            ]
        }],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 240},
    }
    for api_key in keys[:4]:
        for model in ("gemini-2.5-flash", "gemini-3.5-flash-lite", "gemini-3.5-flash"):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            try:
                with httpx.Client(timeout=22.0) as client:
                    r = client.post(url, headers={"x-goog-api-key": api_key, "Content-Type": "application/json"}, json=payload)
                if r.status_code != 200:
                    continue
                cands = r.json().get("candidates") or []
                if cands:
                    parts = ((cands[0].get("content") or {}).get("parts")) or []
                    txt = "".join(str(p.get("text") or "") for p in parts).strip()
                    if txt:
                        return txt
            except Exception:
                continue
    return ""


async def transcribe_voice_bytes(audio_bytes: bytes, *, filename: str = "voice.ogg", mime_type: str = "audio/ogg") -> str:
    if not audio_bytes or len(audio_bytes) < 64:
        return ""
    txt = await asyncio.to_thread(_transcribe_with_groq_sync, audio_bytes, filename)
    if not txt:
        txt = await asyncio.to_thread(_transcribe_with_gemini_sync, audio_bytes, mime_type)
    try:
        from app.features.dm_engagement import _clean_no_devanagari
        txt = _clean_no_devanagari(txt)
    except Exception:
        pass
    return re.sub(r"\s+", " ", str(txt or "")).strip()


# ==============================================================================
# STAGE 3: AUDIO QUALITY SCORER & STUDIO AUTO-FIXATION DSP
# ==============================================================================
def _pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def inspect_audio_quality_sync(raw_audio: bytes) -> dict[str, Any]:
    pcm_samples: list[int] = []
    sr = 24000

    if raw_audio.startswith(b"RIFF") and b"WAVE" in raw_audio[:16]:
        try:
            with wave.open(io.BytesIO(raw_audio), "rb") as wf:
                sr = wf.getframerate() or 24000
                ch = wf.getnchannels() or 1
                sw = wf.getsampwidth()
                frames = wf.readframes(wf.getnframes())
                if sw == 2 and len(frames) >= 4:
                    count = len(frames) // 2
                    all_s = struct.unpack(f"<{count}h", frames)
                    pcm_samples = list(all_s[::ch]) if ch > 1 else list(all_s)
        except Exception:
            pcm_samples = []

    if not pcm_samples:
        ffmpeg_bin = shutil.which("ffmpeg")
        if ffmpeg_bin:
            try:
                proc = subprocess.run(
                    [ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le", "-ac", "1", "-ar", "24000", "pipe:1"],
                    input=raw_audio,
                    capture_output=True,
                    timeout=10,
                )
                if proc.returncode == 0 and len(proc.stdout) >= 4:
                    cnt = len(proc.stdout) // 2
                    pcm_samples = list(struct.unpack(f"<{cnt}h", proc.stdout))
                    sr = 24000
            except Exception:
                pass

    if not pcm_samples:
        ok = len(raw_audio) > 512
        return {"ok": ok, "score": 65.0 if ok else 0.0, "duration_s": 0.0, "rms_db": -20.0, "silence_ratio": 0.0, "cracks": 0, "reason": "uninspected"}

    n = len(pcm_samples)
    dur_s = n / float(sr)
    if dur_s < 0.35:
        return {"ok": False, "score": 0.0, "duration_s": round(dur_s, 2), "rms_db": -90.0, "silence_ratio": 1.0, "cracks": 0, "reason": "too_short"}

    step = max(1, n // 12000)
    sub = pcm_samples[::step]
    mean_sq = sum(x * x for x in sub) / float(len(sub))
    rms_norm = math.sqrt(mean_sq) / 32768.0
    rms_db = 20.0 * math.log10(max(rms_norm, 1e-6))

    clipped = sum(1 for x in sub if abs(x) >= 32200)
    cracks = sum(1 for i in range(1, len(sub)) if abs(sub[i] - sub[i - 1]) > 15500)

    win = max(1, int(sr * 0.025))
    n_fr = n // win
    silent_flags = []
    for i in range(n_fr):
        seg = pcm_samples[i * win : (i + 1) * win : 4]
        if seg:
            f_rms = math.sqrt(sum(x * x for x in seg) / float(len(seg))) / 32768.0
            silent_flags.append(f_rms < 0.008)
    sil_ratio = sum(1 for f in silent_flags if f) / float(max(1, len(silent_flags)))

    nz = [idx for idx, f in enumerate(silent_flags) if not f]
    long_breaks = 0
    if len(nz) >= 2:
        run = 0
        for f in silent_flags[nz[0] : nz[-1] + 1]:
            if f:
                run += 1
            else:
                if run >= 11:
                    long_breaks += 1
                run = 0

    if rms_db < -46.0:
        return {"ok": False, "score": 0.0, "duration_s": round(dur_s, 2), "rms_db": round(rms_db, 1), "silence_ratio": round(sil_ratio, 2), "cracks": cracks, "reason": "silent_audio"}
    if dur_s > 2.0 and sil_ratio > 0.62:
        return {"ok": False, "score": 15.0, "duration_s": round(dur_s, 2), "rms_db": round(rms_db, 1), "silence_ratio": round(sil_ratio, 2), "cracks": cracks, "reason": "excessive_breaks"}

    score = 100.0
    score -= min(30.0, long_breaks * 8.0)
    score -= min(25.0, max(0.0, sil_ratio - 0.18) * 60.0)
    score -= min(25.0, (cracks / max(1, len(sub))) * 1500.0)
    score -= min(15.0, (clipped / max(1, len(sub))) * 800.0)
    if rms_db < -28.0:
        score -= min(12.0, (-28.0 - rms_db) * 0.8)
    score = round(max(10.0, min(100.0, score)), 1)

    return {
        "ok": True,
        "score": score,
        "duration_s": round(dur_s, 2),
        "rms_db": round(rms_db, 1),
        "silence_ratio": round(sil_ratio, 2),
        "long_breaks": long_breaks,
        "cracks": cracks,
        "reason": "clean",
    }


def autofix_and_encode_opus_sync(
    raw_audio: bytes,
    fallback_ext: str = "wav",
    *,
    apply_autofix: bool = True,
) -> tuple[bytes, str, bool]:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return raw_audio, f"elisha_voice.{fallback_ext}", False

    if apply_autofix:
        studio_filter = (
            "volume=-3dB,"
            "highpass=f=75,lowpass=f=11500,"
            "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-42dB"
            ":stop_periods=-1:stop_duration=0.28:stop_threshold=-40dB:leave_silence=0.13,"
            "areverse,silenceremove=start_periods=1:start_duration=0.02:start_threshold=-42dB,areverse,"
            "equalizer=f=240:t=q:w=1.2:g=1.2,"
            "equalizer=f=6400:t=q:w=2.0:g=-2.0,"
            "dynaudnorm=f=150:g=11:p=0.88:m=5:s=8,"
            "alimiter=level_in=1:level_out=0.92:limit=0.89:attack=5:release=60,"
            "afade=t=in:st=0:d=0.015"
        )
        cmd_full = [
            ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
            "-af", studio_filter,
            "-c:a", "libopus", "-b:a", "64k", "-ar", "48000", "-ac", "1",
            "-vbr", "on", "-application", "audio", "-f", "ogg", "pipe:1",
        ]
        try:
            proc = subprocess.run(cmd_full, input=raw_audio, capture_output=True, timeout=18)
            if proc.returncode == 0 and proc.stdout and len(proc.stdout) > 256:
                return proc.stdout, "elisha_voice.ogg", True
        except Exception:
            pass

    cmd_safe = [
        ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
        "-af", "volume=-2dB,highpass=f=75,alimiter=limit=0.90",
        "-c:a", "libopus", "-b:a", "64k", "-ar", "48000", "-ac", "1",
        "-vbr", "on", "-application", "audio", "-f", "ogg", "pipe:1",
    ]
    try:
        proc2 = subprocess.run(cmd_safe, input=raw_audio, capture_output=True, timeout=15)
        if proc2.returncode == 0 and proc2.stdout and len(proc2.stdout) > 256:
            return proc2.stdout, "elisha_voice.ogg", False
    except Exception:
        pass

    return raw_audio, f"elisha_voice.{fallback_ext}", False


# ==============================================================================
# STAGE 4: ENGINE 1 — GOOGLE AI STUDIO FREE SMILING GIRL VOICE (GEMINI TTS!)
# ==============================================================================
def _discover_gemini_tts_models_sync(api_key: str, *, force: bool = False) -> list[str]:
    global _GEMINI_TTS_MODELS_CACHE, _GEMINI_TTS_MODELS_TS
    now = time.time()
    if not force and _GEMINI_TTS_MODELS_CACHE and (now - _GEMINI_TTS_MODELS_TS) < 1800:
        return list(_GEMINI_TTS_MODELS_CACHE)
    import httpx
    found: list[str] = []
    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                headers={"x-goog-api-key": api_key},
                params={"pageSize": 100},
            )
        if r.status_code == 200:
            for m in (r.json().get("models") or []):
                name = str(m.get("name") or "").replace("models/", "").strip()
                methods = m.get("supportedGenerationMethods") or []
                if "tts" in name.lower() and "generateContent" in methods:
                    found.append(name)
    except Exception:
        pass
    # Prefer Flash TTS (fastest + highest free quota)
    found.sort(key=lambda x: (0 if "flash" in x.lower() else 1, x))
    if found:
        _GEMINI_TTS_MODELS_CACHE = found
        _GEMINI_TTS_MODELS_TS = now
        _LAST_ENGINE_STATUS["gemini_discovered_tts"] = list(found)
    return found


def _synthesize_with_google_smiling_tts_sync(
    code_mixed_text: str,
    cfg: dict[str, str],
    speed_key: str,
    tone_key: str,
    *,
    explicit_api_key: str | None = None,
) -> tuple[bytes | None, str, str]:
    """Google AI Studio Free Gemini Native Audio TTS (expressive smiling Indian girl Hinglish voice!)."""
    keys = [explicit_api_key.strip()] if explicit_api_key else get_gemini_tts_key_pool()
    if not keys:
        _LAST_ENGINE_STATUS["gemini_last_err"] = "Google AI Studio key (AIza...) not set yet"
        return None, "", ""
    import httpx

    voice_name = cfg.get("gemini_voice", "Aoede")
    vibe = cfg.get("gemini_vibe", "a sweet, warm 18-year-old Indian girl talking naturally in Hinglish")
    smile_desc = TONE_LEVELS.get(tone_key, TONE_LEVELS["sweet"]).get("g_smile", "a sweet warm smile")
    pace_desc = SPEED_PRESETS.get(speed_key, SPEED_PRESETS["normal"]).get("g_pace", "smooth natural pace")

    # Clean official Gemini TTS acting prompt (speaks ONLY the text after the colon, never the direction!)
    prompt_text = (
        f"Speak as {vibe}, with {smile_desc}, at a {pace_desc}, with natural Indian Hinglish pronunciation: "
        f"{code_mixed_text[:440]}"
    )

    payload = {
        "contents": [{"parts": [{"text": prompt_text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": voice_name}
                }
            },
        },
    }

    discovered = _discover_gemini_tts_models_sync(keys[0])
    candidate_models = list(
        dict.fromkeys([*discovered, "gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"])
    )

    last_err = "Google TTS request failed"
    for api_key in keys[:4]:
        for model in candidate_models[:2]:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            try:
                with httpx.Client(timeout=24.0) as client:
                    r = client.post(
                        url,
                        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                        json=payload,
                    )
                if r.status_code != 200:
                    last_err = f"{model} HTTP {r.status_code}: {r.text[:110]}"
                    if r.status_code in (400, 403):
                        # If key itself is invalid/restricted, try next key
                        if "API_KEY_INVALID" in r.text or "permission" in r.text.lower():
                            break
                    continue
                data = r.json()
                cands = data.get("candidates") or []
                if not cands:
                    last_err = f"{model}: empty response"
                    continue
                parts = ((cands[0].get("content") or {}).get("parts")) or []
                for p in parts:
                    inline = p.get("inlineData") or p.get("inline_data") or {}
                    b64 = inline.get("data")
                    mime = str(inline.get("mimeType") or inline.get("mime_type") or "")
                    if b64:
                        raw = base64.b64decode(b64)
                        if len(raw) < 256:
                            continue
                        _LAST_ENGINE_STATUS["gemini_last_err"] = ""
                        if "wav" in mime.lower() or raw.startswith(b"RIFF"):
                            return raw, voice_name, model
                        m_rate = re.search(r"rate=(\d+)", mime)
                        srate = int(m_rate.group(1)) if m_rate else 24000
                        return _pcm16_to_wav_bytes(raw, sample_rate=srate), voice_name, model
            except Exception as exc:
                last_err = f"{model}: {str(exc)[:85]}"
                continue

    _LAST_ENGINE_STATUS["gemini_last_err"] = last_err
    return None, "", ""


async def validate_and_save_gemini_tts_key(raw_key: str) -> dict[str, Any]:
    """Validate a Google AI Studio `AIza...` key live by generating a quick audio test & locking Google Smiling Voice."""
    key = str(raw_key or "").strip()
    if key.startswith("AQ."):
        return {
            "ok": False,
            "error": "Yeh Vertex/Cloud key (`AQ...`) hai! Google AI Studio se free `AIza...` key banao (aistudio.google.com/apikey).",
        }
    if not key.startswith("AIza") or len(key) < 30:
        return {
            "ok": False,
            "error": "Invalid key format! Google AI Studio key `AIza...` se start hoti hai. Poori key copy karke paste karo.",
        }

    # Live model discovery + real 1-line audio test!
    models = await asyncio.to_thread(_discover_gemini_tts_models_sync, key, force=True)
    wav_b, vname, used_mdl = await asyncio.to_thread(
        _synthesize_with_google_smiling_tts_sync,
        "अरे यार, मैं एलीशा बोल रही हूं, अब Google की sweet smiling voice बिल्कुल ready है!",
        GIRL_VOICE_PRESETS["g_aoede"],
        "normal",
        "sweet",
        explicit_api_key=key,
    )
    if not wav_b:
        return {
            "ok": False,
            "error": _LAST_ENGINE_STATUS.get("gemini_last_err") or "Audio test failed on this key.",
        }

    # Save key + switch ELISHA to Google Smiling Voice (Aoede) automatically!
    set_voice_setting("gemini_tts_api_key", key)
    set_voice_setting("engine_priority", "google_first")
    set_voice_setting("voice_preset", "g_aoede")

    out_b, fname, dsp_used = await asyncio.to_thread(
        autofix_and_encode_opus_sync, wav_b, "wav", apply_autofix=is_autofix_dsp_enabled()
    )
    _LAST_ENGINE_STATUS.update({
        "engine": f"Google {used_mdl}",
        "detail": f"{vname} · Sweet Smile",
        "ts": time.time(),
        "autofix_applied": dsp_used,
    })
    return {
        "ok": True,
        "model": used_mdl,
        "voice": vname,
        "models_found": models[:4],
        "sample_audio": out_b,
        "sample_filename": fname,
    }


# ==============================================================================
# ENGINE 2 & 3: SARVAM BULBUL v4-FLASH / v3 & ELEVENLABS v2 (BACKUPS)
# ==============================================================================
def _synthesize_with_sarvam_sync(
    code_mixed_text: str,
    cfg: dict[str, str],
    speed_key: str,
    tone_key: str,
    *,
    force_safe_temp: float | None = None,
) -> tuple[bytes | None, str, str]:
    api_key = get_sarvam_api_key()
    if not api_key:
        _LAST_ENGINE_STATUS["sarvam_last_err"] = "Not configured"
        return None, "", ""
    import httpx

    tn = TONE_LEVELS.get(tone_key, TONE_LEVELS["sweet"])
    temp = force_safe_temp if force_safe_temp is not None else float(tn["sarvam_temp"])
    v4_pitch = float(tn.get("v4_pitch", "0.05"))
    speed_delta = float(SPEED_PRESETS.get(speed_key, SPEED_PRESETS["normal"])["pace_delta"])
    base_pace = float(cfg.get("sarvam_pace", "1.01"))
    pace = round(max(0.85, min(1.18, base_pace + speed_delta)), 2)

    req_model = cfg.get("sarvam_model", "bulbul:v3")
    req_spk = cfg.get("sarvam_speaker", "priya")
    lang_code = cfg.get("sarvam_lang", "hi-IN")

    attempts: list[tuple[str, str, dict[str, Any]]] = []
    if req_model == "bulbul:v4-flash":
        attempts.extend([
            ("bulbul:v4-flash", req_spk, {
                "inputs": [code_mixed_text[:440]], "target_language_code": lang_code,
                "speaker": req_spk, "pace": pace, "pitch": v4_pitch, "loudness": 1.0,
                "enable_preprocessing": True, "speech_sample_rate": 24000, "model": "bulbul:v4-flash",
            }),
            ("bulbul:v3", "priya", {
                "inputs": [code_mixed_text[:440]], "target_language_code": "hi-IN",
                "speaker": "priya", "pace": pace, "temperature": temp,
                "speech_sample_rate": 24000, "model": "bulbul:v3",
            }),
        ])
    else:
        attempts.extend([
            ("bulbul:v3", req_spk, {
                "inputs": [code_mixed_text[:440]], "target_language_code": lang_code,
                "speaker": req_spk, "pace": pace, "temperature": temp,
                "speech_sample_rate": 24000, "model": "bulbul:v3",
            }),
            ("bulbul:v3", "priya", {
                "inputs": [code_mixed_text[:440]], "target_language_code": "hi-IN",
                "speaker": "priya", "pace": 1.0, "temperature": 0.56,
                "speech_sample_rate": 24000, "model": "bulbul:v3",
            }),
        ])

    last_err = "Unknown Sarvam error"
    for mdl, spk_label, payload in attempts:
        try:
            with httpx.Client(timeout=20.0) as client:
                r = client.post(
                    "https://api.sarvam.ai/text-to-speech",
                    headers={"api-subscription-key": api_key, "Content-Type": "application/json"},
                    json=payload,
                )
            if r.status_code == 200:
                audios = r.json().get("audios") or []
                if audios and audios[0]:
                    wav_b = base64.b64decode(audios[0])
                    if len(wav_b) > 256:
                        _LAST_ENGINE_STATUS["sarvam_last_err"] = ""
                        return wav_b, spk_label, mdl
            last_err = f"HTTP {r.status_code} ({mdl}/{spk_label}): {r.text[:100]}"
            if r.status_code in (401, 403, 429):
                break
        except Exception as exc:
            last_err = str(exc)[:90]
            continue

    _LAST_ENGINE_STATUS["sarvam_last_err"] = last_err
    return None, "", ""


def discover_elevenlabs_voices_sync(api_key: str | None = None, *, force: bool = False) -> list[dict[str, str]]:
    global _ELEVEN_FREE_VOICES_CACHE, _ELEVEN_FREE_VOICES_TS
    key = (api_key or get_elevenlabs_api_key()).strip()
    if not key:
        return []
    now = time.time()
    if not force and _ELEVEN_FREE_VOICES_CACHE and (now - _ELEVEN_FREE_VOICES_TS) < 1800:
        return list(_ELEVEN_FREE_VOICES_CACHE)
    import httpx

    found: list[tuple[int, dict[str, str]]] = []
    try:
        with httpx.Client(timeout=12.0) as client:
            r = client.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": key})
        if r.status_code != 200:
            _LAST_ENGINE_STATUS["eleven_last_err"] = f"HTTP {r.status_code}: {r.text[:90]}"
            return []
        for v in (r.json().get("voices") or []):
            vid = str(v.get("voice_id") or "").strip()
            if not vid or vid in _ELEVEN_BLOCKED_VOICES:
                continue
            name = str(v.get("name") or vid).strip()
            cat = str(v.get("category") or "").strip().lower()
            labels = v.get("labels") or {}
            gender = str(labels.get("gender") or "").strip().lower()
            accent = str(labels.get("accent") or "").strip().lower()
            desc = str(labels.get("description") or labels.get("use_case") or cat).strip()
            if cat in ("professional", "high_quality"):
                continue
            if cat == "cloned":
                prio = 0
            elif gender == "female" and "indian" in accent:
                prio = 1
            elif gender == "female" and cat in ("premade", "generated", ""):
                prio = 2
            elif cat == "premade" and gender != "male":
                prio = 3
            else:
                continue
            found.append((prio, {"voice_id": vid, "name": name, "category": cat, "accent": accent, "desc": desc}))
    except Exception as exc:
        _LAST_ENGINE_STATUS["eleven_last_err"] = str(exc)[:90]
        return []

    found.sort(key=lambda x: (x[0], x[1]["name"]))
    out = [item for _, item in found]
    if out:
        _ELEVEN_FREE_VOICES_CACHE = out
        _ELEVEN_FREE_VOICES_TS = now
        _LAST_ENGINE_STATUS["eleven_last_err"] = ""
    return out


async def validate_and_save_elevenlabs_key(raw_key: str) -> dict[str, Any]:
    key = str(raw_key or "").strip()
    if len(key) < 12:
        return {"ok": False, "error": "API key looks too short."}
    _ELEVEN_BLOCKED_VOICES.clear()
    voices = await asyncio.to_thread(discover_elevenlabs_voices_sync, key, force=True)
    if not voices:
        return {"ok": False, "error": _LAST_ENGINE_STATUS.get("eleven_last_err") or "Invalid key."}
    set_voice_setting("elevenlabs_api_key", key)
    return {"ok": True, "voices_count": len(voices), "sample_names": [v["name"] for v in voices[:5]]}


def _synthesize_with_elevenlabs_sync(
    code_mixed_text: str,
    cfg: dict[str, str],
    tone_key: str,
    speed_key: str,
    *,
    explicit_voice_id: str | None = None,
    explicit_voice_name: str | None = None,
    force_safe_stab: float | None = None,
) -> tuple[bytes | None, str]:
    api_key = get_elevenlabs_api_key()
    if not api_key:
        _LAST_ENGINE_STATUS["eleven_last_err"] = "Not configured"
        return None, ""
    import httpx

    tn = TONE_LEVELS.get(tone_key, TONE_LEVELS["sweet"])
    stab = force_safe_stab if force_safe_stab is not None else float(tn["eleven_stab"])
    style = float(tn["eleven_style"])
    spd = float(SPEED_PRESETS.get(speed_key, SPEED_PRESETS["normal"])["el_speed"])

    candidates: list[tuple[str, str]] = []
    if explicit_voice_id:
        candidates.append((explicit_voice_id, explicit_voice_name or explicit_voice_id[:8]))
    else:
        custom_vid = get_custom_eleven_voice_id()
        if custom_vid:
            candidates.append((custom_vid, get_custom_eleven_voice_name() or "Custom"))
        for v in discover_elevenlabs_voices_sync(api_key):
            if not any(c[0] == v["voice_id"] for c in candidates):
                candidates.append((v["voice_id"], v["name"]))
        preset_vid = cfg.get("eleven_voice_id", "")
        if preset_vid and not any(c[0] == preset_vid for c in candidates):
            candidates.append((preset_vid, cfg["short"]))

    last_err = "No usable voice found"
    for vid, vname in candidates[:5]:
        if vid in _ELEVEN_BLOCKED_VOICES:
            continue
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format=mp3_44100_128"
        payload = {
            "text": code_mixed_text[:440],
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": stab,
                "similarity_boost": 0.78,
                "style": style,
                "speed": spd,
                "use_speaker_boost": True,
            },
        }
        try:
            with httpx.Client(timeout=22.0) as client:
                r = client.post(
                    url,
                    headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
                    json=payload,
                )
            if r.status_code == 200 and len(r.content) > 512:
                _LAST_ENGINE_STATUS["eleven_last_err"] = ""
                return r.content, vname
            body_snip = r.text[:140]
            last_err = f"HTTP {r.status_code} ({vname}): {body_snip}"
            if r.status_code == 402 and "paid_plan_required" in body_snip.lower():
                _ELEVEN_BLOCKED_VOICES.add(vid)
                continue
            if r.status_code in (401, 429):
                break
        except Exception as exc:
            last_err = str(exc)[:90]
            continue

    _LAST_ENGINE_STATUS["eleven_last_err"] = last_err
    return None, ""


# ==============================================================================
# STAGE 5: AI SMART VOICE AUTO-BENCHMARK & AUDITION ENGINE
# ==============================================================================
async def synthesize_specific_candidate(
    text: str,
    *,
    engine: str,  # "google" | "sarvam" | "elevenlabs"
    preset_id: str = "g_aoede",
    eleven_voice_id: str = "",
    eleven_voice_name: str = "",
) -> dict[str, Any] | None:
    spoken_clean = prepare_text_for_speech(text)
    if not spoken_clean:
        return None
    code_mixed = await asyncio.to_thread(build_code_mixed_hinglish_sync, spoken_clean)
    speed_key = get_voice_speed()
    tone_key = get_tone_level()
    autofix_on = is_autofix_dsp_enabled()
    cfg = GIRL_VOICE_PRESETS.get(_normalize_preset_id(preset_id), GIRL_VOICE_PRESETS["g_aoede"])

    t0 = time.monotonic()
    raw_audio: bytes | None = None
    ext = "wav"
    label = ""
    eng_tag = ""

    if engine == "google":
        wav_b, vname, mdl = await asyncio.to_thread(_synthesize_with_google_smiling_tts_sync, code_mixed, cfg, speed_key, tone_key)
        if not wav_b:
            return None
        raw_audio, ext = wav_b, "wav"
        label = cfg["label"]
        eng_tag = f"Google {mdl}"
    elif engine == "elevenlabs":
        mp3_b, vname = await asyncio.to_thread(
            _synthesize_with_elevenlabs_sync,
            code_mixed, cfg, tone_key, speed_key,
            explicit_voice_id=eleven_voice_id or None,
            explicit_voice_name=eleven_voice_name or None,
        )
        if not mp3_b:
            return None
        raw_audio, ext = mp3_b, "mp3"
        label = f"✨ ElevenLabs: {vname}"
        eng_tag = "ElevenLabs v2"
    else:
        wav_b, spk, mdl = await asyncio.to_thread(_synthesize_with_sarvam_sync, code_mixed, cfg, speed_key, tone_key)
        if not wav_b:
            return None
        raw_audio, ext = wav_b, "wav"
        label = cfg["label"]
        eng_tag = f"Sarvam {mdl}"

    latency_s = round(time.monotonic() - t0, 2)
    q = await asyncio.to_thread(inspect_audio_quality_sync, raw_audio)
    out_b, fname, dsp_used = await asyncio.to_thread(
        autofix_and_encode_opus_sync, raw_audio, ext, apply_autofix=autofix_on
    )
    return {
        "engine": engine,
        "engine_tag": eng_tag,
        "preset_id": cfg["id"],
        "eleven_voice_id": eleven_voice_id,
        "eleven_voice_name": eleven_voice_name,
        "label": label,
        "audio_bytes": out_b,
        "filename": fname,
        "duration_s": q.get("duration_s", 0.0),
        "acoustic_score": float(q.get("score", 60.0)),
        "long_breaks": int(q.get("long_breaks", 0)),
        "cracks": int(q.get("cracks", 0)),
        "latency_s": latency_s,
        "autofix_applied": dsp_used,
    }


async def ai_benchmark_and_pick_best_voice(test_line: str = "") -> dict[str, Any]:
    phrase = test_line.strip() or "Hey yaar, main Elisha bol rahi hoon, batao aaj ka kya plan hai?"
    candidates_spec: list[dict[str, str]] = []

    if get_gemini_tts_key_pool():
        for pid in ("g_aoede", "g_zephyr", "g_leda", "g_callirrhoe"):
            candidates_spec.append({"engine": "google", "preset_id": pid})

    if get_sarvam_api_key():
        for pid in ("v4_ishita", "v4_roopa", "priya", "ritu"):
            candidates_spec.append({"engine": "sarvam", "preset_id": pid})

    if get_elevenlabs_api_key():
        el_voices = await asyncio.to_thread(discover_elevenlabs_voices_sync)
        for ev in el_voices[:2]:
            candidates_spec.append({
                "engine": "elevenlabs",
                "preset_id": "g_aoede",
                "eleven_voice_id": ev["voice_id"],
                "eleven_voice_name": ev["name"],
            })

    if not candidates_spec:
        return {"ok": False, "error": "Pehle Google AI Studio key (AIza...) ya Sarvam key set karo."}

    sem = asyncio.Semaphore(3)
    results: list[dict[str, Any]] = []

    async def _probe(spec: dict[str, str]) -> None:
        async with sem:
            try:
                r = await synthesize_specific_candidate(
                    phrase,
                    engine=spec["engine"],
                    preset_id=spec["preset_id"],
                    eleven_voice_id=spec.get("eleven_voice_id", ""),
                    eleven_voice_name=spec.get("eleven_voice_name", ""),
                )
                if r is not None:
                    results.append(r)
            except Exception:
                pass

    await asyncio.gather(*(_probe(sp) for sp in candidates_spec))
    if not results:
        return {"ok": False, "error": "All voices failed — tap Check Engines to see exact API error."}

    results.sort(key=lambda x: (-x["acoustic_score"], x["latency_s"]))
    ref_norm = re.sub(r"[^a-z0-9\s]", "", phrase.lower()).strip()

    for item in results[:4]:
        clarity_score = 78.0
        try:
            heard = await transcribe_voice_bytes(item["audio_bytes"], filename=item["filename"])
            heard_norm = re.sub(r"[^a-z0-9\s]", "", heard.lower()).strip()
            if heard_norm:
                ratio = difflib.SequenceMatcher(None, ref_norm, heard_norm).ratio()
                clarity_score = round(min(100.0, max(40.0, ratio * 105.0)), 1)
        except Exception:
            pass
        item["clarity_score"] = clarity_score
        # Expressive smiling voice preference bonus for Google Native Audio TTS
        eng_bonus = 5.0 if item["engine"] == "google" else (3.0 if "v4-flash" in item["engine_tag"].lower() else 1.5)
        speed_bonus = max(0.0, min(5.0, 5.0 - item["latency_s"]))
        item["final_score"] = round(
            min(100.0, 0.48 * item["acoustic_score"] + 0.42 * clarity_score + eng_bonus + speed_bonus),
            1,
        )

    for item in results[4:]:
        item["clarity_score"] = 75.0
        item["final_score"] = round(min(100.0, 0.55 * item["acoustic_score"] + 0.40 * 75.0), 1)

    results.sort(key=lambda x: (-x["final_score"], x["latency_s"]))
    winner = results[0]

    if winner["engine"] == "google":
        set_voice_setting("engine_priority", "google_first")
        set_voice_setting("voice_preset", winner["preset_id"])
    elif winner["engine"] == "elevenlabs":
        set_voice_setting("engine_priority", "eleven_first")
        if winner["eleven_voice_id"]:
            set_voice_setting("elevenlabs_voice_id", winner["eleven_voice_id"])
            set_voice_setting("elevenlabs_voice_name", winner["eleven_voice_name"])
    else:
        set_voice_setting("engine_priority", "sarvam_first")
        set_voice_setting("voice_preset", winner["preset_id"])

    return {
        "ok": True,
        "tested_count": len(results),
        "winner": winner,
        "top3": results[:3],
        "ranked": [
            {
                "label": r["label"],
                "engine_tag": r["engine_tag"],
                "final_score": r["final_score"],
                "acoustic_score": r["acoustic_score"],
                "clarity_score": r["clarity_score"],
                "latency_s": r["latency_s"],
            }
            for r in results[:6]
        ],
    }


async def diagnose_voice_engines() -> dict[str, Any]:
    gm_pool = get_gemini_tts_key_pool()
    gm_models = await asyncio.to_thread(_discover_gemini_tts_models_sync, gm_pool[0]) if gm_pool else []
    el_k = get_elevenlabs_api_key()
    sv_k = get_sarvam_api_key()
    el_voices = await asyncio.to_thread(discover_elevenlabs_voices_sync, el_k) if el_k else []
    return {
        "google_tts_set": bool(gm_pool),
        "google_tts_source": get_gemini_tts_key_source(),
        "google_tts_keys_count": len(gm_pool),
        "google_tts_models": gm_models[:4],
        "sarvam_set": bool(sv_k),
        "elevenlabs_set": bool(el_k),
        "elevenlabs_key_source": get_elevenlabs_key_source(),
        "elevenlabs_free_voices": [v["name"] for v in el_voices[:6]],
        "ffmpeg_available": bool(shutil.which("ffmpeg")),
        "autofix_dsp_enabled": is_autofix_dsp_enabled(),
        "last": get_last_engine_status(),
    }


async def synthesize_girl_voice(text: str, *, preset_id: str | None = None) -> tuple[bytes, str] | None:
    """Main production synthesis pipeline: respects priority (default: Google Smiling -> Sarvam -> ElevenLabs -> Edge)."""
    spoken_clean = prepare_text_for_speech(text)
    if not spoken_clean:
        return None

    pid = _normalize_preset_id(preset_id or get_global_voice_preset())
    cfg = GIRL_VOICE_PRESETS[pid]
    speed_key = get_voice_speed()
    tone_key = get_tone_level()
    autofix_on = is_autofix_dsp_enabled()
    priority = get_engine_priority()

    code_mixed = await asyncio.to_thread(build_code_mixed_hinglish_sync, spoken_clean)
    retries = 0

    async def _finalize(raw_audio: bytes, ext: str, engine_name: str, detail: str) -> tuple[bytes, str]:
        q = await asyncio.to_thread(inspect_audio_quality_sync, raw_audio)
        out_b, fname, dsp_used = await asyncio.to_thread(
            autofix_and_encode_opus_sync, raw_audio, ext, apply_autofix=autofix_on
        )
        _LAST_ENGINE_STATUS.update({
            "engine": engine_name,
            "detail": detail,
            "ts": time.time(),
            "autofix_applied": dsp_used,
            "quality_retries": retries,
            "last_duration_s": q.get("duration_s", 0.0),
        })
        gc.collect()
        return out_b, fname

    async def _try_google() -> tuple[bytes, str] | None:
        nonlocal retries
        wav_b, vname, mdl = await asyncio.to_thread(
            _synthesize_with_google_smiling_tts_sync, code_mixed, cfg, speed_key, tone_key
        )
        if not wav_b:
            return None
        q = await asyncio.to_thread(inspect_audio_quality_sync, wav_b)
        if not q["ok"]:
            retries += 1
            wav_r, vname_r, mdl_r = await asyncio.to_thread(
                _synthesize_with_google_smiling_tts_sync, code_mixed, cfg, speed_key, "smooth"
            )
            if wav_r:
                wav_b, vname, mdl = wav_r, vname_r, mdl_r
        return await _finalize(wav_b, "wav", f"Google {mdl}", f"{vname} · {TONE_LEVELS[tone_key]['label']}")

    async def _try_sarvam() -> tuple[bytes, str] | None:
        nonlocal retries
        wav_b, spk, mdl = await asyncio.to_thread(_synthesize_with_sarvam_sync, code_mixed, cfg, speed_key, tone_key)
        if not wav_b:
            return None
        q = await asyncio.to_thread(inspect_audio_quality_sync, wav_b)
        if not q["ok"]:
            retries += 1
            wav_r, spk_r, mdl_r = await asyncio.to_thread(
                _synthesize_with_sarvam_sync, code_mixed, cfg, speed_key, "smooth", force_safe_temp=0.52
            )
            if wav_r:
                wav_b, spk, mdl = wav_r, spk_r, mdl_r
        return await _finalize(wav_b, "wav", f"Sarvam {mdl}", f"{spk} · {TONE_LEVELS[tone_key]['label']}")

    async def _try_eleven() -> tuple[bytes, str] | None:
        nonlocal retries
        mp3_b, vname = await asyncio.to_thread(_synthesize_with_elevenlabs_sync, code_mixed, cfg, tone_key, speed_key)
        if not mp3_b:
            return None
        q = await asyncio.to_thread(inspect_audio_quality_sync, mp3_b)
        if not q["ok"]:
            retries += 1
            mp3_r, vname_r = await asyncio.to_thread(
                _synthesize_with_elevenlabs_sync, code_mixed, cfg, "smooth", speed_key, force_safe_stab=0.62
            )
            if mp3_r:
                mp3_b, vname = mp3_r, vname_r
        return await _finalize(mp3_b, "mp3", "ElevenLabs v2", f"{vname} · {TONE_LEVELS[tone_key]['label']}")

    if priority == "sarvam_first":
        order = (_try_sarvam, _try_google, _try_eleven)
    elif priority == "eleven_first":
        order = (_try_eleven, _try_google, _try_sarvam)
    else:
        order = (_try_google, _try_sarvam, _try_eleven)

    for runner in order:
        res = await runner()
        if res is not None:
            return res

    # Fallback: Edge-TTS
    try:
        import edge_tts  # type: ignore
    except ImportError:
        try:
            await asyncio.to_thread(subprocess.run, [sys.executable, "-m", "pip", "install", "-q", "edge-tts"], timeout=60, check=True)
            import edge_tts  # type: ignore
        except Exception:
            return None

    try:
        rate_str = SPEED_PRESETS.get(speed_key, SPEED_PRESETS["normal"])["rate_delta"]
        comm = edge_tts.Communicate(code_mixed, voice="hi-IN-SwaraNeural", rate=rate_str, pitch="+0Hz")
        buf = io.BytesIO()
        async for chunk in comm.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                buf.write(chunk["data"])
        mp3_bytes = buf.getvalue()
        if len(mp3_bytes) > 256:
            return await _finalize(mp3_bytes, "mp3", "Edge-TTS Fallback", "hi-IN-SwaraNeural")
    except Exception:
        pass
    return None


async def download_telegram_voice_bytes(bot: Any, voice_obj: Any) -> bytes:
    if voice_obj is None:
        return b""
    if int(getattr(voice_obj, "file_size", 0) or 0) > MAX_VOICE_BYTES:
        raise ValueError("Voice note is too large (max 4 MB).")
    if int(getattr(voice_obj, "duration", 0) or 0) > MAX_VOICE_DURATION_SEC:
        raise ValueError(f"Please keep voice messages under {MAX_VOICE_DURATION_SEC} seconds.")
    tg_file = await bot.get_file(voice_obj.file_id)
    buf = io.BytesIO()
    await tg_file.download_to_memory(out=buf)
    return buf.getvalue()
