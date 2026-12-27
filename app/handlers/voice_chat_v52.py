# -*- coding: utf-8 -*-
"""✨ELISHA v59 Pro — Google AI Studio Free Smiling Girl Voice Studio + 1-Tap Key Paste + 26+ Voices."""
from __future__ import annotations

import asyncio
import html
import io
import logging
import re
import time
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputFile, Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.config.owners import is_owner_user
from app.services import elisha_voice_engine as ve

logger = logging.getLogger("elisha.voice_chat_v52")

# Interactive DM key-paste wizard state: {owner_uid: {"mode": "google"|"elevenlabs"|"sarvam", "ts": float}}
_VOICE_KEY_INPUT: dict[int, dict[str, Any]] = {}
_BENCHMARK_RUNNING: bool = False


def _cycle_mode(cur: str) -> str:
    order = ve.VALID_MODES
    return order[(order.index(cur) + 1) % len(order)] if cur in order else "sometimes"


def _cycle_engine_priority(cur: str) -> str:
    order = ("google_first", "sarvam_first", "eleven_first")
    return order[(order.index(cur) + 1) % len(order)] if cur in order else "google_first"


def render_voice_studio_panel(
    user_id: int,
    *,
    is_owner: bool = False,
    from_dmsent: bool = False,
    flash: str = "",
) -> tuple[str, InlineKeyboardMarkup]:
    pref = ve.get_user_voice_pref(user_id)
    cur_preset = ve.get_global_voice_preset() if is_owner else pref["preset"]
    p_info = ve.GIRL_VOICE_PRESETS.get(cur_preset, ve.GIRL_VOICE_PRESETS["g_aoede"])

    dm_mode = ve.get_dm_voice_mode()
    grp_mode = ve.get_group_voice_mode()
    chance = ve.get_sometimes_chance_pct()
    cap_on = ve.is_voice_caption_enabled()
    autofix_on = ve.is_autofix_dsp_enabled()
    tone_k = ve.get_tone_level()
    tone_lbl = ve.TONE_LEVELS.get(tone_k, ve.TONE_LEVELS["sweet"])["label"]
    speed_k = ve.get_voice_speed()
    speed_lbl = ve.SPEED_PRESETS.get(speed_k, ve.SPEED_PRESETS["normal"])["label"]

    has_google = bool(ve.get_gemini_tts_key_pool())
    google_src = ve.get_gemini_tts_key_source()
    has_eleven = bool(ve.get_elevenlabs_api_key())
    has_sarvam = bool(ve.get_sarvam_api_key())
    eng_prio = ve.get_engine_priority()
    engine_lbl = ve.ENGINE_PRIORITY_OPTIONS.get(eng_prio, "💎 Google Smiling → Sarvam → Eleven")
    last_st = ve.get_last_engine_status()

    if is_owner:
        last_line = ""
        if last_st.get("ts"):
            af_tag = " · Auto-Fix ✅" if last_st.get("autofix_applied") else ""
            last_line = f"📡 <b>Last Voice:</b> <code>{html.escape(str(last_st.get('engine')))}</code> ({html.escape(str(last_st.get('detail')))}{af_tag})"

        lines = [
            "🎙️ <b>ELISHA GOOGLE SMILING VOICE STUDIO (v59 Pro)</b>",
            "━━━━━━━━━━━━━━━━━━",
            f"💃 <b>Active Voice:</b> <b>{html.escape(p_info['label'])}</b>",
            f"<i>{html.escape(p_info['desc'])}</i>",
            f"🔊 <b>Engine:</b> <code>{engine_lbl}</code>",
            *([last_line] if last_line else []),
            "",
            "🎛️ <b>Controls &amp; Studio Auto-Fixation:</b>",
            f"• 📩 <b>DM:</b> <b>{ve.MODE_LABELS.get(dm_mode, dm_mode)}</b>  |  👥 <b>Group:</b> <b>{ve.MODE_LABELS.get(grp_mode, grp_mode)}</b>",
            f"• 🎚️ <b>Auto-Fix (No-Break / No-Crack):</b> {'🟢 ON' if autofix_on else '⚪ OFF'}  |  😊 <b>{tone_lbl}</b>",
            f"• ⚡ <b>Speed:</b> <b>{speed_lbl}</b>  |  🎲 <b>Chance:</b> <b>{chance}%</b>  |  📝 <b>Cap:</b> {'ON' if cap_on else 'OFF'}",
            f"• 🔑 <b>Keys:</b> Google {'🟢 (' + html.escape(google_src) + ')' if has_google else '🔴 Not set'}  |  Sarvam {'🟢' if has_sarvam else '🔴'}  |  Eleven {'🟢' if has_eleven else '🔴'}",
        ]
    else:
        u_mode = pref["mode"]
        lines = [
            "🎙️ <b>ELISHA GIRL VOICE STUDIO</b>",
            "━━━━━━━━━━━━━━━━━━",
            f"• 💃 <b>Girl Voice:</b> <b>{html.escape(p_info['label'])}</b>",
            f"• 🎧 <b>Your DM Mode:</b> <b>{ve.MODE_LABELS.get(u_mode, u_mode)}</b>",
            "",
            "💬 <i>DM me voice note bhejo ya 'voice me bol' likho — ELISHA smooth smiling girl voice me reply karegi!</i>",
        ]

    if flash:
        lines.extend(["", flash])

    rows: list[list[InlineKeyboardButton]] = []

    if is_owner:
        # Row 1: Prominent Google Free Voice Key setup if not set, else instant Sample + Google Voices!
        if not has_google:
            rows.append([
                InlineKeyboardButton("💎 Set Google Free Voice Key (2 Min)", callback_data=f"vc52:google_ask:{user_id}"),
            ])
        rows.append([
            InlineKeyboardButton("🔊 Hear Sample Voice", callback_data=f"vc52:sample:{user_id}"),
            InlineKeyboardButton("💎 Google 6 Voices", callback_data=f"vc52:catalog:{user_id}:google"),
        ])
        rows.append([
            InlineKeyboardButton("🎧 Audition 5 Alag Voices", callback_data=f"vc52:aud5:{user_id}"),
            InlineKeyboardButton("🧠 AI Auto-Find Best", callback_data=f"vc52:autofind:{user_id}"),
        ])
        rows.append([
            InlineKeyboardButton(f"🔀 {engine_lbl}", callback_data=f"vc52:engprio:{user_id}"),
            InlineKeyboardButton("🎙️ All 26+ Voices", callback_data=f"vc52:catalog:{user_id}:v4"),
        ])
        rows.append([
            InlineKeyboardButton(f"📩 DM: {ve.MODE_LABELS[dm_mode]}", callback_data=f"vc52:dm_cyc:{user_id}"),
            InlineKeyboardButton(f"👥 Grp: {ve.MODE_LABELS[grp_mode]}", callback_data=f"vc52:grp_cyc:{user_id}"),
        ])
        rows.append([
            InlineKeyboardButton("🔊 All Voice", callback_data=f"vc52:all:{user_id}:always"),
            InlineKeyboardButton("✨ Sometimes", callback_data=f"vc52:all:{user_id}:sometimes"),
            InlineKeyboardButton("🎙️ V2V Only", callback_data=f"vc52:all:{user_id}:voice_only"),
            InlineKeyboardButton("💬 Only Text", callback_data=f"vc52:all:{user_id}:text_only"),
        ])
        rows.append([
            InlineKeyboardButton(f"{tone_lbl}", callback_data=f"vc52:tone:{user_id}"),
            InlineKeyboardButton(f"🎚️ Auto-Fix: {'ON' if autofix_on else 'OFF'}", callback_data=f"vc52:autofix:{user_id}"),
            InlineKeyboardButton(f"⚡ {speed_lbl}", callback_data=f"vc52:speed:{user_id}"),
        ])
        rows.append([
            InlineKeyboardButton(f"🎲 {chance}%", callback_data=f"vc52:chance:{user_id}"),
            InlineKeyboardButton(f"📝 Cap: {'ON' if cap_on else 'OFF'}", callback_data=f"vc52:cap:{user_id}"),
            InlineKeyboardButton("🩺 Check Engines", callback_data=f"vc52:diag:{user_id}"),
        ])
        rows.append([
            InlineKeyboardButton("💎 Google Key ✅" if has_google else "💎 Google Key", callback_data=f"vc52:google_ask:{user_id}"),
            InlineKeyboardButton("🇮🇳 Sarvam ✅" if has_sarvam else "🇮🇳 Sarvam Key", callback_data=f"vc52:sarvam_ask:{user_id}"),
            InlineKeyboardButton("✨ Eleven ✅" if has_eleven else "✨ Eleven Key", callback_data=f"vc52:eleven_ask:{user_id}"),
        ])
        if from_dmsent:
            rows.append([InlineKeyboardButton("⬅️ Back to /dmsent", callback_data="dms:ai")])
    else:
        rows.append([
            InlineKeyboardButton("💎 Browse Girl Voices", callback_data=f"vc52:catalog:{user_id}:google"),
            InlineKeyboardButton("🔊 Hear Sample", callback_data=f"vc52:sample:{user_id}"),
        ])
        rows.append([
            InlineKeyboardButton("🔊 Every Msg", callback_data=f"vc52:umode:{user_id}:always"),
            InlineKeyboardButton("✨ Sometimes", callback_data=f"vc52:umode:{user_id}:sometimes"),
        ])
        rows.append([
            InlineKeyboardButton("🎙️ Voice Only", callback_data=f"vc52:umode:{user_id}:voice_only"),
            InlineKeyboardButton("💬 Only Text", callback_data=f"vc52:umode:{user_id}:text_only"),
        ])

    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def _render_voice_catalog_page(
    user_id: int,
    tab: str = "google",
    *,
    is_owner: bool = False,
) -> tuple[str, InlineKeyboardMarkup]:
    cur_preset = ve.get_global_voice_preset() if is_owner else ve.get_user_voice_pref(user_id)["preset"]
    cur_el_vid = ve.get_custom_eleven_voice_id()
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton("• 💎 Google (6) •" if tab == "google" else "💎 Google (6)", callback_data=f"vc52:catalog:{user_id}:google"),
            InlineKeyboardButton("• 🌟 v4 (6) •" if tab == "v4" else "🌟 v4 (6)", callback_data=f"vc52:catalog:{user_id}:v4"),
            InlineKeyboardButton("• 🇮🇳 v3 (14) •" if tab == "v3" else "🇮🇳 v3 (14)", callback_data=f"vc52:catalog:{user_id}:v3"),
            InlineKeyboardButton("• ✨ Eleven •" if tab == "el" else "✨ Eleven", callback_data=f"vc52:catalog:{user_id}:el"),
        ]
    ]

    if tab == "google":
        g_list = [p for p in ve.GIRL_VOICE_PRESETS.values() if p.get("group") == "google"]
        has_g = bool(ve.get_gemini_tts_key_pool())
        lines = [
            "💎 <b>GOOGLE AI STUDIO FREE SMILING VOICES (6 Girls)</b>",
            "<i>Real natural smile &amp; smooth Indian Hinglish — kisi par bhi tap karo, select hoga aur turant awaaz sunai degi!</i>\n",
        ]
        if not has_g:
            lines.append("⚠️ <b>Note:</b> Pehle niche <b>💎 Set Google Voice Key</b> se apni free <code>AIza...</code> key paste karo!\n")
        for p in g_list:
            mark = "✅ " if p["id"] == cur_preset else "• "
            lines.append(f"{mark}<b>{html.escape(p['short'])}</b> — {html.escape(p['desc'])}")
        for i in range(0, len(g_list), 2):
            buf = []
            for p in g_list[i : i + 2]:
                mk = "✅ " if p["id"] == cur_preset else ""
                buf.append(InlineKeyboardButton(f"{mk}{p['short']}", callback_data=f"vc52:try_pick:{user_id}:{p['id']}"))
            rows.append(buf)
        if not has_g and is_owner:
            rows.append([InlineKeyboardButton("💎 Set Google Free Voice Key", callback_data=f"vc52:google_ask:{user_id}")])

    elif tab == "v4":
        v4_list = [p for p in ve.GIRL_VOICE_PRESETS.values() if p.get("group") == "v4"]
        lines = [
            "🌟 <b>SARVAM BULBUL v4-FLASH COMPANION VOICES (6)</b>",
            "<i>Kisi par bhi tap karo — select hoga aur turant sample clip aayega!</i>\n",
        ]
        for p in v4_list:
            mark = "✅ " if p["id"] == cur_preset else "• "
            lines.append(f"{mark}<b>{html.escape(p['short'])}</b> — {html.escape(p['desc'])}")
        for i in range(0, len(v4_list), 2):
            buf = []
            for p in v4_list[i : i + 2]:
                mk = "✅ " if p["id"] == cur_preset else ""
                buf.append(InlineKeyboardButton(f"{mk}{p['short']}", callback_data=f"vc52:try_pick:{user_id}:{p['id']}"))
            rows.append(buf)

    elif tab == "v3":
        v3_list = [p for p in ve.GIRL_VOICE_PRESETS.values() if p.get("group") == "v3"]
        lines = [
            "🇮🇳 <b>SARVAM BULBUL v3 — 14 ALAG-ALAG GIRL VOICES</b>",
            "<i>Kisi bhi button par tap karo — turant sample voice aayegi!</i>\n",
        ]
        for p in v3_list[:7]:
            mark = "✅ " if p["id"] == cur_preset else "• "
            lines.append(f"{mark}<b>{html.escape(p['short'])}</b> — {html.escape(p['desc'])}")
        lines.append("<i>(+ 7 aur voices niche buttons me)</i>")
        for i in range(0, len(v3_list), 3):
            buf = []
            for p in v3_list[i : i + 3]:
                mk = "✅ " if p["id"] == cur_preset else ""
                buf.append(InlineKeyboardButton(f"{mk}{p['short']}", callback_data=f"vc52:try_pick:{user_id}:{p['id']}"))
            rows.append(buf)

    else:
        has_el = bool(ve.get_elevenlabs_api_key())
        if not has_el:
            lines = [
                "✨ <b>ELEVENLABS ACCOUNT VOICES</b>",
                "🔴 ElevenLabs key set nahi hai — optional backup ke liye set kar sakte ho.",
            ]
            if is_owner:
                rows.append([InlineKeyboardButton("✨ Set ElevenLabs Key", callback_data=f"vc52:eleven_ask:{user_id}")])
        else:
            el_voices = await asyncio.to_thread(ve.discover_elevenlabs_voices_sync)
            lines = [f"✨ <b>ELEVENLABS ACCOUNT VOICES ({len(el_voices)} Found)</b>\n"]
            if not el_voices:
                lines.append(f"⚠️ <code>{html.escape(str(ve.get_last_engine_status().get('eleven_last_err') or 'No free voices'))}</code>")
            else:
                for ev in el_voices[:10]:
                    mk = "✅ " if ev["voice_id"] == cur_el_vid else "• "
                    lines.append(f"{mk}<b>{html.escape(ev['name'])}</b> · <code>{ev['category'] or 'premade'}</code>")
                for i in range(0, min(10, len(el_voices)), 2):
                    buf = []
                    for ev in el_voices[i : i + 2]:
                        mk = "✅ " if ev["voice_id"] == cur_el_vid else ""
                        buf.append(InlineKeyboardButton(f"{mk}✨ {ev['name'][:16]}", callback_data=f"vc52:pick_el:{user_id}:{ev['voice_id']}"))
                    rows.append(buf)

    rows.append([InlineKeyboardButton("⬅️ Back to Voice Studio", callback_data=f"vc52:back:{user_id}")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def send_voice_note_reply(
    msg: Any,
    bot: Any,
    chat_id: int,
    spoken_text: str,
    *,
    preset_id: str | None = None,
    thread_id: int | None = None,
    include_caption: bool | None = None,
) -> Any | None:
    try:
        act_kw: dict[str, Any] = {"chat_id": chat_id, "action": ChatAction.RECORD_VOICE}
        if thread_id is not None:
            act_kw["message_thread_id"] = int(thread_id)
        await bot.send_chat_action(**act_kw)
    except Exception:
        pass

    synth = await ve.synthesize_girl_voice(spoken_text, preset_id=preset_id)
    if not synth:
        return None

    audio_bytes, fname = synth
    send_kw: dict[str, Any] = {"voice": InputFile(io.BytesIO(audio_bytes), filename=fname)}
    if thread_id is not None:
        send_kw["message_thread_id"] = int(thread_id)
    use_cap = ve.is_voice_caption_enabled() if include_caption is None else bool(include_caption)
    if use_cap and spoken_text:
        send_kw["caption"] = spoken_text.strip()[:950]

    return await msg.reply_voice(**send_kw)


async def cmd_voice_studio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """ELISHA Google Smiling Voice Studio (/voice, /voice google <AIza...>, /voice say <text>)."""
    user = update.effective_user
    msg = update.effective_message
    chat = update.effective_chat
    if not user or not msg or not chat:
        return

    uid = int(user.id)
    owner = is_owner_user(uid)
    args = list(context.args or [])

    if args:
        sub = args[0].strip().lower()
        if sub in ("say", "speak", "test"):
            sample_txt = " ".join(args[1:]).strip() or (
                f"Hey {user.first_name or 'yaar'}, main Elisha bol rahi hoon, batao aaj ka kya plan hai?"
            )
            pref = ve.get_user_voice_pref(uid)
            tid = getattr(msg, "message_thread_id", None) if getattr(msg, "is_topic_message", False) else None
            sent = await send_voice_note_reply(
                msg, context.bot, int(chat.id), sample_txt,
                preset_id=ve.get_global_voice_preset() if owner else pref["preset"],
                thread_id=tid,
            )
            if not sent:
                await msg.reply_text("⚠️ Voice synthesis temporarily unavailable — check /voice -> Check Engines.")
            return

        if sub in ("google", "gemini", "aistudio", "gkey") and owner:
            if len(args) < 2:
                _VOICE_KEY_INPUT[uid] = {"mode": "google", "ts": time.time()}
                await msg.reply_text(
                    "💎 <b>Paste Your Google AI Studio Key (`AIza...`)</b>\n\n"
                    "Seedha apni free <code>AIza...</code> key yahan DM me paste karke bhej do — main turant test karke ELISHA ki smiling voice chalu kar dunga!",
                    parse_mode=ParseMode.HTML,
                )
                return
            raw_k = args[1].strip()
            try:
                await msg.delete()
            except Exception:
                pass
            if raw_k.lower() in ("clear", "off", "remove", "none"):
                ve.set_voice_setting("gemini_tts_api_key", "")
                body, kb = render_voice_studio_panel(uid, is_owner=True, flash="🗑️ Dedicated Google Voice key removed.")
                await context.bot.send_message(chat_id=chat.id, text=body, parse_mode=ParseMode.HTML, reply_markup=kb)
                return
            wait_m = await context.bot.send_message(chat_id=chat.id, text="💎 <b>Testing your Google AI Studio key &amp; generating smiling voice sample...</b>", parse_mode=ParseMode.HTML)
            res = await ve.validate_and_save_gemini_tts_key(raw_k)
            if res.get("ok"):
                flash = f"✅ <b>Google Smiling Voice LIVE!</b> (Model: <code>{html.escape(res['model'])}</code> · Voice: <b>{html.escape(res['voice'])}</b>)"
                body, kb = render_voice_studio_panel(uid, is_owner=True, flash=flash)
                await wait_m.edit_text(body, parse_mode=ParseMode.HTML, reply_markup=kb)
                if res.get("sample_audio"):
                    await context.bot.send_voice(
                        chat_id=chat.id,
                        voice=InputFile(io.BytesIO(res["sample_audio"]), filename=res["sample_filename"]),
                        caption="💎 Google Smiling Voice LIVE! (Aoede · Sweet Smile)",
                    )
            else:
                body, kb = render_voice_studio_panel(uid, is_owner=True, flash=f"❌ <b>Google Key Error:</b> <code>{html.escape(str(res.get('error'))[:180])}</code>")
                await wait_m.edit_text(body, parse_mode=ParseMode.HTML, reply_markup=kb)
            return

        if sub in ("eleven", "elevenlabs", "el") and owner:
            if len(args) < 2:
                _VOICE_KEY_INPUT[uid] = {"mode": "elevenlabs", "ts": time.time()}
                await msg.reply_text("✨ Apni ElevenLabs `sk_...` key yahan paste karke bhej do.", parse_mode=ParseMode.HTML)
                return
            raw_k = args[1].strip()
            try:
                await msg.delete()
            except Exception:
                pass
            if raw_k.lower() in ("clear", "off", "remove", "none"):
                ve.set_voice_setting("elevenlabs_api_key", "")
                ve.set_voice_setting("elevenlabs_voice_id", "")
                ve.set_voice_setting("elevenlabs_voice_name", "")
                flash = "🗑️ ElevenLabs key removed."
            else:
                v = await ve.validate_and_save_elevenlabs_key(raw_k)
                flash = (
                    f"✅ <b>ElevenLabs Connected!</b> ({v['voices_count']} voices)"
                    if v.get("ok")
                    else f"❌ <b>ElevenLabs Error:</b> <code>{html.escape(str(v.get('error'))[:140])}</code>"
                )
            body, kb = render_voice_studio_panel(uid, is_owner=True, flash=flash)
            await context.bot.send_message(chat_id=chat.id, text=body, parse_mode=ParseMode.HTML, reply_markup=kb)
            return

        if sub in ("voiceid", "vid", "clone") and owner:
            raw_v = args[1].strip() if len(args) >= 2 else ""
            if not raw_v or raw_v.lower() in ("clear", "reset", "default"):
                ve.set_voice_setting("elevenlabs_voice_id", "")
                ve.set_voice_setting("elevenlabs_voice_name", "")
                flash = "🔄 Custom ElevenLabs Voice ID reset."
            else:
                ve.set_voice_setting("elevenlabs_voice_id", raw_v)
                ve.set_voice_setting("elevenlabs_voice_name", raw_v[:14])
                ve.set_voice_setting("engine_priority", "eleven_first")
                flash = f"✅ Custom ElevenLabs Voice ID locked: <code>{html.escape(raw_v)}</code>"
            body, kb = render_voice_studio_panel(uid, is_owner=True, flash=flash)
            await msg.reply_text(body, parse_mode=ParseMode.HTML, reply_markup=kb)
            return

        if sub in ("sarvam", "key", "apikey") and owner:
            if len(args) < 2:
                _VOICE_KEY_INPUT[uid] = {"mode": "sarvam", "ts": time.time()}
                await msg.reply_text("🇮🇳 Apni Sarvam AI key yahan paste karo (ya `cancel` likho).", parse_mode=ParseMode.HTML)
                return
            raw_k = args[1].strip()
            try:
                await msg.delete()
            except Exception:
                pass
            if raw_k.lower() in ("clear", "off", "remove", "none"):
                ve.set_voice_setting("sarvam_api_key", "")
                flash = "🗑️ Sarvam key removed."
            else:
                ve.set_voice_setting("sarvam_api_key", raw_k)
                flash = "✅ <b>Sarvam AI key saved!</b>"
            body, kb = render_voice_studio_panel(uid, is_owner=True, flash=flash)
            await context.bot.send_message(chat_id=chat.id, text=body, parse_mode=ParseMode.HTML, reply_markup=kb)
            return

        alias_map = {
            "always": "always", "all": "always", "on": "always",
            "sometimes": "sometimes", "smart": "sometimes", "auto": "sometimes",
            "voice": "voice_only", "voice_only": "voice_only", "v2v": "voice_only",
            "text": "text_only", "text_only": "text_only", "off": "text_only",
        }
        if sub in alias_map:
            target_mode = alias_map[sub]
            if owner:
                ve.set_voice_setting("dm_voice_mode", target_mode)
                ve.set_voice_setting("group_voice_mode", target_mode)
            else:
                ve.set_user_voice_pref(uid, mode=target_mode)
            body, kb = render_voice_studio_panel(uid, is_owner=owner, flash=f"✅ Mode set: <b>{ve.MODE_LABELS[target_mode]}</b>")
            await msg.reply_text(body, parse_mode=ParseMode.HTML, reply_markup=kb)
            return

    body, kb = render_voice_studio_panel(uid, is_owner=owner)
    await msg.reply_text(body, parse_mode=ParseMode.HTML, reply_markup=kb)


async def on_voice_key_paste_dm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Interactive 1-tap DM key paste handler for Google AI Studio (`AIza...`), ElevenLabs & Sarvam keys."""
    user = update.effective_user
    msg = update.effective_message
    chat = update.effective_chat
    if not user or not msg or not chat or chat.type != "private" or not msg.text:
        return
    uid = int(user.id)
    st = _VOICE_KEY_INPUT.get(uid)
    if not st:
        return
    if (time.time() - float(st.get("ts") or 0)) > 600:
        _VOICE_KEY_INPUT.pop(uid, None)
        return

    raw = msg.text.strip()
    mode = st.get("mode", "")
    _VOICE_KEY_INPUT.pop(uid, None)

    if raw.lower() == "cancel":
        body, kb = render_voice_studio_panel(uid, is_owner=is_owner_user(uid), flash="Cancelled.")
        await msg.reply_text(body, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()

    try:
        await msg.delete()
    except Exception:
        pass

    if mode == "google":
        wait_m = await context.bot.send_message(
            chat_id=chat.id,
            text="💎 <b>Google AI Studio key check ho rahi hai &amp; pehla smiling voice note ban raha hai...</b>",
            parse_mode=ParseMode.HTML,
        )
        res = await ve.validate_and_save_gemini_tts_key(raw)
        if res.get("ok"):
            flash = (
                f"✅ <b>Google Free Smiling Voice LIVE!</b>\n"
                f"• Model: <code>{html.escape(res['model'])}</code> · Voice: <b>{html.escape(res['voice'])}</b>\n"
                f"• Niche sample voice suno aur <b>💎 Google 6 Voices</b> me baaki 5 voices bhi try kar sakte ho!"
            )
            body, kb = render_voice_studio_panel(uid, is_owner=True, flash=flash)
            await wait_m.edit_text(body, parse_mode=ParseMode.HTML, reply_markup=kb)
            if res.get("sample_audio"):
                await context.bot.send_voice(
                    chat_id=chat.id,
                    voice=InputFile(io.BytesIO(res["sample_audio"]), filename=res["sample_filename"]),
                    caption="💎 Google Smiling Voice LIVE! (Aoede · Sweet 18yr Smile)",
                )
        else:
            flash = f"❌ <b>Google Key Error:</b> <code>{html.escape(str(res.get('error'))[:200])}</code>"
            body, kb = render_voice_studio_panel(uid, is_owner=True, flash=flash)
            await wait_m.edit_text(body, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()

    if mode == "elevenlabs":
        wait_m = await context.bot.send_message(chat_id=chat.id, text="🔍 <b>Verifying ElevenLabs API Key...</b>", parse_mode=ParseMode.HTML)
        res = await ve.validate_and_save_elevenlabs_key(raw)
        if res.get("ok"):
            names_s = ", ".join(res.get("sample_names") or [])
            ve.set_voice_setting("engine_priority", "eleven_first")
            flash = f"✅ <b>ElevenLabs Connected!</b> ({res['voices_count']} voices: <i>{html.escape(names_s)}</i>)"
        else:
            flash = f"❌ <b>ElevenLabs Rejected:</b> <code>{html.escape(str(res.get('error'))[:160])}</code>"
        body, kb = render_voice_studio_panel(uid, is_owner=True, flash=flash)
        await wait_m.edit_text(body, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()

    if mode == "sarvam":
        ve.set_voice_setting("sarvam_api_key", raw)
        body, kb = render_voice_studio_panel(uid, is_owner=True, flash="✅ <b>Sarvam AI API key saved!</b>")
        await context.bot.send_message(chat_id=chat.id, text=body, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()


async def on_voice_studio_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    global _BENCHMARK_RUNNING
    cq = update.callback_query
    user = update.effective_user
    if not cq or not user or not cq.data:
        return
    parts = cq.data.split(":")
    if len(parts) < 3 or parts[0] != "vc52":
        return

    act = parts[1]
    try:
        target_uid = int(parts[2])
    except ValueError:
        await cq.answer("Invalid button.", show_alert=True)
        return

    uid = int(user.id)
    owner = is_owner_user(uid)
    if uid != target_uid and not owner:
        await cq.answer("Apna /voice open karo — yeh dusre user ka panel hai!", show_alert=True)
        return

    from_dms = bool(cq.message and cq.message.reply_markup and any(
        b.callback_data == "dms:ai"
        for row in cq.message.reply_markup.inline_keyboard
        for b in row
    ))

    async def _edit(t: str, kb: InlineKeyboardMarkup) -> None:
        try:
            await cq.edit_message_text(t, parse_mode=ParseMode.HTML, reply_markup=kb)
        except BadRequest as exc:
            if "not modified" not in str(exc).lower():
                raise

    # === 1) AI SMART AUTO-FIND BEST VOICE ===
    if act == "autofind" and owner:
        if _BENCHMARK_RUNNING:
            await cq.answer("AI benchmark chal raha hai, 5 sec ruko!", show_alert=True)
            return
        _BENCHMARK_RUNNING = True
        await cq.answer("🧠 Testing Google Smiling + Sarvam + ElevenLabs voices...")
        await _edit(
            "🧠 <b>AI SMART VOICE AUTO-BENCHMARK RUNNING...</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "• Testing <b>Google Free Smiling Voices</b> + <b>Sarvam</b> + <b>ElevenLabs</b>...\n"
            "• Scoring smoothness, zero-crack quality &amp; Hinglish clarity...\n\n"
            "<i>10–15 seconds ruko — Top 3 voice clips yahan bhejunga!</i>",
            InlineKeyboardMarkup([]),
        )
        try:
            test_line = f"Hey {user.first_name or 'yaar'}, main Elisha bol rahi hoon, batao aaj ka kya plan hai?"
            res = await ve.ai_benchmark_and_pick_best_voice(test_line)
            if not res.get("ok"):
                body, kb = render_voice_studio_panel(
                    uid, is_owner=True, from_dmsent=from_dms,
                    flash=f"⚠️ <b>Auto-Find Failed:</b> <code>{html.escape(str(res.get('error'))[:160])}</code>",
                )
                await _edit(body, kb)
                return

            w = res["winner"]
            rank_lines = [
                "🏆 <b>AI SMART VOICE BENCHMARK COMPLETE!</b>",
                f"<i>Tested <b>{res['tested_count']}</b> alag-alag voices.</i>",
                "━━━━━━━━━━━━━━━━━━",
            ]
            medals = ("🥇", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣")
            for idx, r in enumerate(res["ranked"]):
                m = medals[idx] if idx < len(medals) else "•"
                rank_lines.append(
                    f"{m} <b>{html.escape(r['label'])}</b> — <b>{r['final_score']}/100</b> "
                    f"(Smooth: {r['acoustic_score']} · Clarity: {r['clarity_score']} · {r['latency_s']}s)"
                )
            rank_lines.extend([
                "",
                f"✅ <b>Auto-Locked #1 Winner:</b> <b>{html.escape(w['label'])}</b>",
            ])
            await _edit(
                "\n".join(rank_lines),
                InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Voice Studio", callback_data=f"vc52:back:{uid}")]]),
            )

            chat_id = int(cq.message.chat_id)
            for idx, item in enumerate(res["top3"], start=1):
                medal = medals[idx - 1]
                if item["engine"] == "elevenlabs":
                    pick_cb = f"vc52:pick_el:{uid}:{item['eleven_voice_id']}"
                elif item["engine"] == "google":
                    pick_cb = f"vc52:lock_g:{uid}:{item['preset_id']}"
                else:
                    pick_cb = f"vc52:lock_p:{uid}:{item['preset_id']}"
                cap = f"{medal} #{idx} {item['label']} ({item['engine_tag']}) · AI Score: {item['final_score']}/100"
                await context.bot.send_voice(
                    chat_id=chat_id,
                    voice=InputFile(io.BytesIO(item["audio_bytes"]), filename=item["filename"]),
                    caption=cap[:900],
                    reply_markup=InlineKeyboardMarkup([[
                        InlineKeyboardButton(f"✅ Pick {medal} This Voice", callback_data=pick_cb),
                    ]]),
                )
        finally:
            _BENCHMARK_RUNNING = False
        return

    # === 2) AUDITION 5 ALAG-ALAG VOICES ===
    if act == "aud5" and owner:
        await cq.answer("🎧 Generating 5 alag-alag smiling girl voices...")
        chat_id = int(cq.message.chat_id)
        phrase = f"Hey {user.first_name or 'yaar'}, main Elisha bol rahi hoon, batao aaj ka kya plan hai?"
        if ve.get_gemini_tts_key_pool():
            lineup = [
                {"engine": "google", "preset_id": "g_aoede"},
                {"engine": "google", "preset_id": "g_zephyr"},
                {"engine": "google", "preset_id": "g_leda"},
                {"engine": "google", "preset_id": "g_callirrhoe"},
                {"engine": "google", "preset_id": "g_autonoe"},
            ]
        else:
            lineup = [
                {"engine": "sarvam", "preset_id": "v4_ishita"},
                {"engine": "sarvam", "preset_id": "v4_roopa"},
                {"engine": "sarvam", "preset_id": "priya"},
                {"engine": "sarvam", "preset_id": "neha"},
                {"engine": "sarvam", "preset_id": "suhani"},
            ]

        sent_cnt = 0
        for sp in lineup:
            res = await ve.synthesize_specific_candidate(phrase, engine=sp["engine"], preset_id=sp["preset_id"])
            if not res:
                continue
            pick_cb = (
                f"vc52:lock_g:{uid}:{res['preset_id']}"
                if res["engine"] == "google"
                else f"vc52:lock_p:{uid}:{res['preset_id']}"
            )
            await context.bot.send_voice(
                chat_id=chat_id,
                voice=InputFile(io.BytesIO(res["audio_bytes"]), filename=res["filename"]),
                caption=f"🎧 {res['label']} ({res['engine_tag']} · Smooth: {res['acoustic_score']}/100)",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("✅ Set as ELISHA Voice", callback_data=pick_cb),
                ]]),
            )
            sent_cnt += 1
        if sent_cnt == 0:
            await context.bot.send_message(chat_id=chat_id, text="⚠️ Audition failed — pehle 💎 Set Google Voice Key karo ya Check Engines dekho.")
        return

    # === 3) BROWSE ALL 26+ VOICES CATALOG ===
    if act == "catalog" and len(parts) >= 4:
        tab = parts[3].strip().lower()
        await cq.answer()
        body, kb = await _render_voice_catalog_page(uid, tab=tab, is_owner=owner)
        await _edit(body, kb)
        return

    # === 4) TRY & PICK ANY CATALOG VOICE ===
    if act == "try_pick" and len(parts) >= 4:
        pk = ve._normalize_preset_id(parts[3])
        p_info = ve.GIRL_VOICE_PRESETS[pk]
        grp = p_info.get("group", "google")
        ve.set_user_voice_pref(uid, preset=pk)
        if owner:
            ve.set_voice_setting("voice_preset", pk)
            ve.set_voice_setting("engine_priority", "google_first" if grp == "google" else "sarvam_first")
        await cq.answer(f"🎧 Playing & locking {p_info['short']}...")
        phrase = f"Hey {user.first_name or 'yaar'}, main Elisha bol rahi hoon, batao kaisi lagi meri nayi awaaz?"
        eng = "google" if grp == "google" else "sarvam"
        res = await ve.synthesize_specific_candidate(phrase, engine=eng, preset_id=pk)
        if res and cq.message:
            await context.bot.send_voice(
                chat_id=int(cq.message.chat_id),
                voice=InputFile(io.BytesIO(res["audio_bytes"]), filename=res["filename"]),
                caption=f"✅ Active Voice: {res['label']} ({res['engine_tag']} · Smooth: {res['acoustic_score']}/100)",
            )
        elif cq.message and grp == "google":
            err = ve.get_last_engine_status().get("gemini_last_err") or "Set Google Free Voice Key first!"
            await context.bot.send_message(chat_id=int(cq.message.chat_id), text=f"⚠️ Google Voice: <code>{html.escape(err)}</code>", parse_mode=ParseMode.HTML)
        body, kb = await _render_voice_catalog_page(uid, tab=grp, is_owner=owner)
        await _edit(body, kb)
        return

    if act == "lock_g" and len(parts) >= 4:
        pk = ve._normalize_preset_id(parts[3])
        ve.set_user_voice_pref(uid, preset=pk)
        if owner:
            ve.set_voice_setting("voice_preset", pk)
            ve.set_voice_setting("engine_priority", "google_first")
        await cq.answer(f"✅ Locked Google Voice: {ve.GIRL_VOICE_PRESETS[pk]['short']}!", show_alert=True)
        return

    if act == "lock_p" and len(parts) >= 4:
        pk = ve._normalize_preset_id(parts[3])
        ve.set_user_voice_pref(uid, preset=pk)
        if owner:
            ve.set_voice_setting("voice_preset", pk)
            ve.set_voice_setting("engine_priority", "sarvam_first")
        await cq.answer(f"✅ Locked: {ve.GIRL_VOICE_PRESETS[pk]['short']}!", show_alert=True)
        return

    if act == "pick_el" and len(parts) >= 4 and owner:
        vid = parts[3].strip()
        el_voices = await asyncio.to_thread(ve.discover_elevenlabs_voices_sync)
        v_obj = next((v for v in el_voices if v["voice_id"] == vid), None)
        vname = v_obj["name"] if v_obj else vid[:12]
        ve.set_voice_setting("elevenlabs_voice_id", vid)
        ve.set_voice_setting("elevenlabs_voice_name", vname)
        ve.set_voice_setting("engine_priority", "eleven_first")
        await cq.answer(f"✨ Locked ElevenLabs: {vname}!")
        phrase = f"Hey {user.first_name or 'yaar'}, main Elisha bol rahi hoon, batao kaisi lagi meri nayi awaaz?"
        res = await ve.synthesize_specific_candidate(phrase, engine="elevenlabs", eleven_voice_id=vid, eleven_voice_name=vname)
        if res and cq.message:
            await context.bot.send_voice(
                chat_id=int(cq.message.chat_id),
                voice=InputFile(io.BytesIO(res["audio_bytes"]), filename=res["filename"]),
                caption=f"✅ Active ElevenLabs: {vname} (Smooth: {res['acoustic_score']}/100)",
            )
        return

    # === STANDARD SETTINGS CALLBACKS ===
    if act == "dm_cyc" and owner:
        nxt = _cycle_mode(ve.get_dm_voice_mode())
        ve.set_voice_setting("dm_voice_mode", nxt)
        await cq.answer(f"DM: {ve.MODE_LABELS[nxt]}")
        body, kb = render_voice_studio_panel(uid, is_owner=True, from_dmsent=from_dms)
        await _edit(body, kb)
        return

    if act == "grp_cyc" and owner:
        nxt = _cycle_mode(ve.get_group_voice_mode())
        ve.set_voice_setting("group_voice_mode", nxt)
        await cq.answer(f"Group: {ve.MODE_LABELS[nxt]}")
        body, kb = render_voice_studio_panel(uid, is_owner=True, from_dmsent=from_dms)
        await _edit(body, kb)
        return

    if act == "all" and owner and len(parts) >= 4:
        m = parts[3].strip().lower()
        if m in ve.VALID_MODES:
            ve.set_voice_setting("dm_voice_mode", m)
            ve.set_voice_setting("group_voice_mode", m)
            await cq.answer(f"All: {ve.MODE_LABELS[m]}")
            body, kb = render_voice_studio_panel(uid, is_owner=True, from_dmsent=from_dms, flash=f"✅ DM &amp; Group: <b>{ve.MODE_LABELS[m]}</b>")
            await _edit(body, kb)
        return

    if act == "umode" and len(parts) >= 4:
        m = parts[3].strip().lower()
        if m in ve.VALID_MODES:
            ve.set_user_voice_pref(uid, mode=m)
            await cq.answer(f"Mode: {ve.MODE_LABELS[m]}")
            body, kb = render_voice_studio_panel(uid, is_owner=owner, from_dmsent=from_dms)
            await _edit(body, kb)
        return

    if act == "tone" and owner:
        order = ("smooth", "sweet", "lively")
        cur_t = ve.get_tone_level()
        nxt_t = order[(order.index(cur_t) + 1) % len(order)] if cur_t in order else "sweet"
        ve.set_voice_setting("tone_level", nxt_t)
        await cq.answer(f"Tone: {ve.TONE_LEVELS[nxt_t]['label']}")
        body, kb = render_voice_studio_panel(uid, is_owner=True, from_dmsent=from_dms)
        await _edit(body, kb)
        return

    if act == "autofix" and owner:
        nxt_af = "0" if ve.is_autofix_dsp_enabled() else "1"
        ve.set_voice_setting("autofix_dsp", nxt_af)
        await cq.answer(f"Auto-Fix DSP: {'ON' if nxt_af == '1' else 'OFF'}")
        body, kb = render_voice_studio_panel(uid, is_owner=True, from_dmsent=from_dms)
        await _edit(body, kb)
        return

    if act == "chance" and owner:
        cur_c = ve.get_sometimes_chance_pct()
        steps = (25, 40, 60, 75)
        nxt_c = steps[(steps.index(cur_c) + 1) % len(steps)] if cur_c in steps else 40
        ve.set_voice_setting("sometimes_chance_pct", str(nxt_c))
        await cq.answer(f"Chance: {nxt_c}%")
        body, kb = render_voice_studio_panel(uid, is_owner=True, from_dmsent=from_dms)
        await _edit(body, kb)
        return

    if act == "speed" and owner:
        order = ("soft", "normal", "lively")
        cur_s = ve.get_voice_speed()
        nxt_s = order[(order.index(cur_s) + 1) % len(order)] if cur_s in order else "normal"
        ve.set_voice_setting("voice_speed", nxt_s)
        await cq.answer(f"Speed: {ve.SPEED_PRESETS[nxt_s]['label']}")
        body, kb = render_voice_studio_panel(uid, is_owner=True, from_dmsent=from_dms)
        await _edit(body, kb)
        return

    if act == "cap" and owner:
        nxt_v = "0" if ve.is_voice_caption_enabled() else "1"
        ve.set_voice_setting("voice_caption_enabled", nxt_v)
        await cq.answer(f"Caption: {'ON' if nxt_v == '1' else 'OFF'}")
        body, kb = render_voice_studio_panel(uid, is_owner=True, from_dmsent=from_dms)
        await _edit(body, kb)
        return

    if act == "engprio" and owner:
        nxt_p = _cycle_engine_priority(ve.get_engine_priority())
        ve.set_voice_setting("engine_priority", nxt_p)
        lbl = ve.ENGINE_PRIORITY_OPTIONS[nxt_p]
        await cq.answer(f"Engine: {lbl}")
        body, kb = render_voice_studio_panel(uid, is_owner=True, from_dmsent=from_dms, flash=f"🔀 <b>Engine Order:</b> <code>{lbl}</code>")
        await _edit(body, kb)
        return

    if act == "diag" and owner:
        await cq.answer("Checking engines...")
        d = await ve.diagnose_voice_engines()
        last = d["last"]
        gm_mods = ", ".join(d["google_tts_models"]) if d["google_tts_models"] else "None"
        txt = (
            "🩺 <b>ELISHA VOICE ENGINE DIAGNOSTICS (v59 Pro)</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"• 💎 <b>Google AI Studio Smiling TTS:</b> {'🟢 Ready (' + html.escape(d['google_tts_source']) + ')' if d['google_tts_set'] else '🔴 Not set (Tap Set Google Key)'}\n"
            f"  <i>Models:</i> <code>{html.escape(gm_mods)}</code>\n"
            f"  <i>Status:</i> <code>{html.escape(str(last.get('gemini_last_err') or 'OK'))}</code>\n"
            f"• 🇮🇳 <b>Sarvam v4-Flash &amp; v3 (Backup):</b> {'🟢 Ready' if d['sarvam_set'] else '⚪ Not set'}\n"
            f"  <i>Status:</i> <code>{html.escape(str(last.get('sarvam_last_err') or 'OK'))}</code>\n"
            f"• ✨ <b>ElevenLabs (Backup):</b> {'🟢 Ready' if d['elevenlabs_set'] else '⚪ Not set'}\n"
            f"• 🎚️ <b>FFmpeg Studio Auto-Fix DSP:</b> {'🟢 Ready & ON' if (d['ffmpeg_available'] and d['autofix_dsp_enabled']) else '🟡 Check'}\n\n"
            f"📡 <b>Last Voice:</b> <b>{html.escape(str(last.get('engine') or 'None'))}</b> ({html.escape(str(last.get('detail') or ''))})"
        )
        await _edit(
            txt,
            InlineKeyboardMarkup([
                [InlineKeyboardButton("💎 Set Google Free Key", callback_data=f"vc52:google_ask:{uid}")],
                [InlineKeyboardButton("⬅️ Back to Voice Studio", callback_data=f"vc52:back:{uid}")],
            ]),
        )
        return

    if act == "google_ask" and owner:
        await cq.answer()
        _VOICE_KEY_INPUT[uid] = {"mode": "google", "ts": time.time()}
        await _edit(
            "💎 <b>GOOGLE FREE SMILING VOICE SETUP (2 Minute ka Kaam)</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "1️⃣ Phone/PC browser me kholo: <b>aistudio.google.com/apikey</b>\n"
            "2️⃣ Apne normal Gmail se login karo (koi card nahi lagta, 100% free).\n"
            "3️⃣ <b>Create API key</b> button dabao → jo <code>AIza...</code> wali key bane, use Copy kar lo.\n"
            "4️⃣ <b>Seedha yahan DM chat me wo <code>AIza...</code> key paste karke bhej do!</b>\n\n"
            "🔒 <i>Main turant test karke ELISHA ki smooth smiling girl voice chalu kar dunga aur tumhara key message auto-delete kar dunga.</i>\n"
            "<i>Cancel karne ke liye <code>cancel</code> likho ya Back dabao.</i>",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel / Back", callback_data=f"vc52:back:{uid}")]]),
        )
        return

    if act == "eleven_ask" and owner:
        await cq.answer()
        _VOICE_KEY_INPUT[uid] = {"mode": "elevenlabs", "ts": time.time()}
        await _edit(
            "✨ <b>ElevenLabs API Key Paste</b>\n\n"
            "Apni <code>sk_...</code> key seedha yahan chat me paste karke bhej do (auto-delete ho jayegi).",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel / Back", callback_data=f"vc52:back:{uid}")]]),
        )
        return

    if act == "sarvam_ask" and owner:
        await cq.answer()
        _VOICE_KEY_INPUT[uid] = {"mode": "sarvam", "ts": time.time()}
        await _edit(
            "🇮🇳 <b>Sarvam AI Key Paste</b>\n\n"
            "Apni Sarvam key seedha yahan chat me paste karke bhej do (auto-delete ho jayegi).",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel / Back", callback_data=f"vc52:back:{uid}")]]),
        )
        return

    if act == "back":
        _VOICE_KEY_INPUT.pop(uid, None)
        await cq.answer()
        body, kb = render_voice_studio_panel(uid, is_owner=owner, from_dmsent=from_dms)
        await _edit(body, kb)
        return

    if act == "sample":
        await cq.answer("🎙️ Recording smooth smiling girl voice...")
        cur_preset = ve.get_global_voice_preset() if owner else ve.get_user_voice_pref(uid)["preset"]
        sample_line = (
            f"Hey {user.first_name or 'yaar'}, main Elisha bol rahi hoon, "
            "ab bilkul smooth aur sweet smiling voice mein baat hogi, batao kaisi lagi meri nayi awaaz?"
        )
        msg = cq.message
        if msg:
            tid = getattr(msg, "message_thread_id", None) if getattr(msg, "is_topic_message", False) else None
            sent = await send_voice_note_reply(msg, context.bot, int(msg.chat_id), sample_line, preset_id=cur_preset, thread_id=tid)
            if sent and owner:
                st_now = ve.get_last_engine_status()
                af_txt = " + Auto-Fix ✅" if st_now.get("autofix_applied") else ""
                body, kb = render_voice_studio_panel(
                    uid, is_owner=True, from_dmsent=from_dms,
                    flash=f"📡 <b>Sample Ready:</b> <code>{html.escape(str(st_now.get('engine')))}</code> ({html.escape(str(st_now.get('detail')))}{af_txt})",
                )
                await _edit(body, kb)
            elif not sent:
                await cq.answer("⚠️ Voice synthesis unavailable — tap Set Google Key or Check Engines.", show_alert=True)
        return


# ==============================================================================
# PRIVATE DM & GROUP VOICE-TO-VOICE HANDLERS (EXACT SAME ELISHA PERSONALITY)
# ==============================================================================
async def dm_voice_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    user = update.effective_user
    msg = update.effective_message
    if not chat or chat.type != "private" or not user or user.is_bot or not msg:
        return
    voice_obj = getattr(msg, "voice", None) or getattr(msg, "audio", None)
    if voice_obj is None:
        return

    uid = int(user.id)
    owner = is_owner_user(uid)
    if owner:
        try:
            from app.features import dm_engagement as dme
            if uid in getattr(dme, "_ADMIN_INPUT_STATE", {}) or getattr(msg, "reply_to_message", None) is not None:
                return
        except Exception:
            pass

    from app.features import dm_engagement as dme
    if not owner and dme._has_active_bot_workflow(context.user_data):
        return

    lock = dme._USER_AI_LOCKS.setdefault(uid, asyncio.Lock())
    async with lock:
        if not owner:
            if dme.is_user_in_takeover(uid):
                await dme.relay_dm_to_owners(context.bot, user, "[🎤 Sent a Voice Message]", None, "👤 Human Takeover active — AI paused.")
                return
            if not dme.get_setting_bool("dm_ai_enabled"):
                await dme.relay_dm_to_owners(context.bot, user, "[🎤 Sent a Voice Message]", None, "🔴 Global DM AI is OFF.")
                return
            contact = dme.get_contact(uid)
            is_vip = bool(contact and contact.get("is_vip"))
            limit = dme.get_setting_int("daily_ai_limit", 10)
            ai_used, _, limit_notified = dme.get_user_today_quota(uid)
            if not is_vip and ai_used >= limit:
                if not limit_notified:
                    dme.mark_limit_notified(uid)
                    await msg.reply_text(f"Aaj ke {limit} messages poore ho gaye ✨ Ab thoda aaram karo, kal subah phir baat karte hain.")
                return

        want_voice_reply = ve.should_reply_with_voice(scope="dm", incoming_is_voice=True, user_id=None if owner else uid)
        try:
            await context.bot.send_chat_action(chat_id=chat.id, action=ChatAction.RECORD_VOICE if want_voice_reply else ChatAction.TYPING)
        except Exception:
            pass

        try:
            raw_audio = await ve.download_telegram_voice_bytes(context.bot, voice_obj)
        except ValueError as exc:
            await msg.reply_text(f"⚠️ {exc}")
            raise ApplicationHandlerStop()
        except Exception:
            return

        mime_t = str(getattr(voice_obj, "mime_type", "") or "audio/ogg")
        transcript = await ve.transcribe_voice_bytes(raw_audio, filename="dm_voice.ogg", mime_type=mime_t)
        if not transcript:
            await msg.reply_text("Awaaz clear nahi aayi yaar, ek baar phir se bol kar bhejo na 🎙️")
            raise ApplicationHandlerStop()

        if not owner:
            dme.record_dm_user_activity(user, preview=f"🎤 {transcript}", is_message=True)
            dme.log_dm_message(uid, "user", f"[🎤 Voice] {transcript}")

        history = dme.get_recent_dm_history(uid, limit=9) if not owner else []
        if history and history[-1].get("role") == "user" and transcript in history[-1].get("content", ""):
            history = history[:-1]

        sys_prompt = dme.DM_GROUPAI_SYSTEM_PROMPT
        try:
            from app.handlers import group_ai as gai
            core_rules = getattr(gai, "ELISHA_CORE_RULES", "")
            owner_bestie = getattr(gai, "OWNER_BESTIE_PROMPT", "")
            if owner and owner_bestie:
                sys_prompt = f"{core_rules}\n\n{owner_bestie}"
            elif core_rules:
                sys_prompt = f"{core_rules}\n\n{sys_prompt}"
        except Exception:
            pass

        fname = str(getattr(user, "first_name", "") or "").strip()
        if fname:
            sys_prompt += f"\n\nCurrent speaker's first name: {fname}"
        if owner:
            sys_prompt += "\nSPEAKER RELATIONSHIP: YOUR OWNER & CREATOR (Musaddik) — reply with genuine respect and warm best-friend energy."

        if dme.get_setting_bool("sawaal_context_enabled"):
            ed_raat = dme.get_sawaal_edition(dme.edition_key_for_slot(None, "raat"))
            ed_subah = dme.get_sawaal_edition(dme.edition_key_for_slot(None, "subah"))
            ctx_cards = []
            if ed_subah and ed_subah.get("status") == "sent":
                ctx_cards.append(f"Today's 'Subah Ki Baat' morning note sent by Elisha:\n{dme.card_plain_summary(ed_subah['body'])}")
            if ed_raat and ed_raat.get("status") == "sent":
                ctx_cards.append(f"Today's 'Raat Ki Baat' reflection sent by Elisha:\n{dme.card_plain_summary(ed_raat['body'])}")
            if ctx_cards:
                sys_prompt += "\n\n" + "\n\n".join(ctx_cards)

        if want_voice_reply:
            sys_prompt += f"\n\n{ve.VOICE_SYSTEM_PROMPT_ADDON}"

        answer = ""
        try:
            raw_ans = await asyncio.to_thread(dme._call_ask_ai_sync, transcript, history, sys_prompt)
            answer = dme._clean_no_devanagari(raw_ans or "")
        except Exception:
            logger.exception("DM Voice AI reply failed for user %s", uid)

        if not answer:
            if not owner:
                await dme.relay_dm_to_owners(context.bot, user, f"[🎤 Voice] {transcript}", None, "⚠️ AI provider temporarily unavailable.")
            raise ApplicationHandlerStop()

        sent_voice_msg = None
        if want_voice_reply:
            preset_id = ve.get_global_voice_preset() if owner else ve.get_user_voice_pref(uid)["preset"]
            sent_voice_msg = await send_voice_note_reply(msg, context.bot, int(chat.id), answer, preset_id=preset_id)

        if sent_voice_msg is None:
            await msg.reply_text(answer[:3500])

        if not owner:
            dme.increment_user_ai_reply(uid)
            tag_prefix = "[🎙️ Voice] " if sent_voice_msg is not None else ""
            dme.log_dm_message(uid, "assistant", f"{tag_prefix}{answer}")
            await dme.relay_dm_to_owners(context.bot, user, f"[🎤 Voice] {transcript}", f"{tag_prefix}{answer}", "")

        raise ApplicationHandlerStop()


async def group_voice_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update is None or getattr(update, "edited_message", None) is not None:
        return
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user or chat.type not in {"group", "supergroup"}:
        return
    if getattr(user, "is_bot", False) or getattr(user, "id", None) == getattr(context.bot, "id", None):
        return
    voice_obj = getattr(msg, "voice", None)
    if voice_obj is None:
        return

    from app.handlers import group_ai as gai
    try:
        if not gai.is_group_ai_enabled(chat.id) or gai._is_group_ai_silent(context, chat.id):
            return
    except Exception:
        return

    bot_id = getattr(context.bot, "id", None)
    bot_username = getattr(context.bot, "username", None)
    direct_reply = gai._is_reply_to_elisha(msg, bot_id=bot_id, bot_username=bot_username)

    try:
        raw_audio = await ve.download_telegram_voice_bytes(context.bot, voice_obj)
    except Exception:
        return

    transcript = await ve.transcribe_voice_bytes(raw_audio, filename="grp_voice.ogg", mime_type="audio/ogg")
    if not transcript:
        return

    called_by_name = bool(re.search(r"\belisha\b", transcript, re.IGNORECASE))
    if not direct_reply and not called_by_name:
        return

    want_voice_reply = ve.should_reply_with_voice(scope="group", incoming_is_voice=True, incoming_text=transcript, user_id=int(user.id))
    thread_id = getattr(msg, "message_thread_id", None)
    rec_thread_id = thread_id if getattr(msg, "is_topic_message", False) else None
    try:
        act_kw: dict[str, Any] = {"chat_id": chat.id, "action": ChatAction.RECORD_VOICE if want_voice_reply else ChatAction.TYPING}
        if rec_thread_id is not None:
            act_kw["message_thread_id"] = int(rec_thread_id)
        await context.bot.send_chat_action(**act_kw)
    except Exception:
        pass

    try:
        chatty_modes = gai.get_group_ai_modes(chat.id)
    except Exception:
        chatty_modes = {}

    class _VoiceMsgProxy:
        def __init__(self, orig_m, spoken_txt: str):
            self._m = orig_m
            self.text = spoken_txt
            self.caption = None
        def __getattr__(self, name: str):
            return getattr(self._m, name)

    proxy_msg = _VoiceMsgProxy(msg, transcript)
    system_prompt, user_prompt, temperature, _ = await gai._build_prompts(context, proxy_msg, chatty_modes, is_jumpin=False)
    if want_voice_reply:
        system_prompt = f"{system_prompt}\n\n{ve.VOICE_SYSTEM_PROMPT_ADDON}"

    raw_reply, _ = await gai._ask_elisha_llm(user_prompt, system_prompt, temperature)
    reply = gai._normalise_ai_response(raw_reply)
    if not gai._response_is_usable(reply):
        return

    sent = await gai._send_group_ai_response(reply, context, msg, reply_to=True, as_voice=want_voice_reply)
    if sent:
        raise ApplicationHandlerStop()


def register_voice_chat_v52(application: Application) -> None:
    ve.init_voice_db()
    application.add_handler(CommandHandler(["voice", "elishavoice"], cmd_voice_studio), group=-5)
    application.add_handler(CallbackQueryHandler(on_voice_studio_callback, pattern=r"^vc52:"), group=-5)
    application.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, on_voice_key_paste_dm),
        group=-6,
    )
    application.add_handler(MessageHandler(filters.ChatType.PRIVATE & (filters.VOICE | filters.AUDIO), dm_voice_message_handler), group=90)
    application.add_handler(MessageHandler(filters.ChatType.GROUPS & filters.VOICE, group_voice_message_handler), group=90)
    logger.info("💎 ELISHA v59 Pro Google Free Smiling Voice Studio registered cleanly.")
