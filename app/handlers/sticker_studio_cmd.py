# -*- coding: utf-8 -*-
"""app/handlers/sticker_studio_cmd.py — DM `/Stickerstudio` & `/Sticker` Launcher (v74)."""
from __future__ import annotations

import asyncio
import contextlib
import html
import logging
import os
import urllib.parse
from pathlib import Path
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, WebAppInfo
from telegram.constants import ParseMode
from telegram.ext import ApplicationHandlerStop, CommandHandler, ContextTypes, MessageHandler, filters

from app.services import sticker_studio_store as store

logger = logging.getLogger("elisha.sticker_studio_cmd")
HTML = ParseMode.HTML


def _get_sticker_studio_base_url() -> str:
    s_url = (os.getenv("STICKER_STUDIO_URL") or "").strip()
    if s_url:
        return (s_url if s_url.startswith("http") else f"https://{s_url}").rstrip("/")

    has_cf = bool((os.getenv("CF_TUNNEL_CREDS_JSON") or "").strip())
    render_url = (os.getenv("RENDER_EXTERNAL_URL") or "").strip()
    if not has_cf and render_url.startswith("http"):
        return render_url.rstrip("/")

    for k in ("MINIAPP_URL", "RENDER_EXTERNAL_URL", "CF_TUNNEL_HOSTNAME"):
        v = (os.getenv(k) or "").strip()
        if v:
            return (v if v.startswith("http") else f"https://{v}").rstrip("/")
    try:
        ufile = Path(__file__).resolve().parents[2] / "data" / "miniapp_public_url.txt"
        if ufile.is_file():
            saved = ufile.read_text(encoding="utf-8", errors="ignore").strip()
            if saved.startswith("https://"):
                return saved.rstrip("/")
    except Exception:
        pass
    return "https://app.elishaacademy.dpdns.org"


async def sticker_studio_dm_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user or chat.type != "private":
        return

    import_pack = ""
    raw_arg = " ".join(context.args or []).strip()

    if getattr(msg, "reply_to_message", None) and getattr(msg.reply_to_message, "sticker", None):
        import_pack = str(getattr(msg.reply_to_message.sticker, "set_name", "") or "").strip()
    elif raw_arg:
        parsed_pack = store.normalize_pack_input(raw_arg)
        if "addstickers" in raw_arg.lower() or "addemoji" in raw_arg.lower():
            import_pack = parsed_pack
        elif parsed_pack and " " not in raw_arg and ("_by_" in raw_arg.lower() or len(raw_arg) >= 6):
            import_pack = parsed_pack

    base_url = _get_sticker_studio_base_url()
    studio_url = f"{base_url}/sticker-studio"
    if import_pack:
        studio_url += f"?import_pack={urllib.parse.quote(import_pack)}"

    stats = await asyncio.to_thread(store.get_user_studio_stats, int(user.id))
    imp_note = (
        f"\n🎯 <b>Auto-Loaded Pack:</b> <code>{html.escape(import_pack)}</code>"
        if import_pack
        else ""
    )

    caption = (
        "🎨 <b>ELISHA STICKER STUDIO PRO · v74</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "• 🔄 <b>Clone &amp; Link Changer:</b> Apna custom Name &amp; New Link lagao\n"
        "• 😀 <b>Sticker ↔ Custom Emoji (Whole Pack):</b> 512×512 ↔ 100×100 (Static &amp; Video)\n"
        "• 🔗 <b>Multi-Pack Merger:</b> 2, 3 … <b>10 Packs ko EK Pack</b> mein merge karo\n"
        "• 🔷 <b>5 Visual Shapes:</b> Barely Rounded, Rounded, Very Rounded, Square, Circle\n"
        "• ✨ <b>fStik Visual Emoji Picker:</b> Single + Bulk Pack Emoji &amp; Search Tags\n"
        "• 🌌 <b>Aurora Glass UI + Cursor Sparkle FX + Full/Half Screen Toggle</b>\n"
        f"• 📦 <b>Your Vault:</b> <code>{stats['my_packs']}</code> packs · <code>{stats['my_stickers']}</code> items"
        f"{imp_note}\n\n"
        "<i>💡 Tip: Kisi bhi sticker par reply karke</i> <code>/Stickerstudio</code> <i>bhejo uska pack auto-load karne ke liye!</i>"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🚀 Open Sticker Studio Pro", web_app=WebAppInfo(url=studio_url))],
    ])
    await msg.reply_text(caption, parse_mode=HTML, reply_markup=kb)
    raise ApplicationHandlerStop


def _pick_free_group(app, preferred: int, step: int = -1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g += step
    return g


def install(app) -> None:
    grp = _pick_free_group(app, preferred=-15, step=-1)
    app.add_handler(
        CommandHandler(
            ["sticker", "stickerstudio", "packstudio"],
            sticker_studio_dm_command,
            filters=filters.ChatType.PRIVATE,
        ),
        group=grp,
    )
    app.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.Regex(r"^/(?i:sticker|stickerstudio|packstudio)(?:@\w+)?(?:\s|$)"),
            sticker_studio_dm_command,
        ),
        group=grp,
    )

    async def _boot_sticker_studio(app_or_ctx: Any = None) -> None:
        try:
            from app.services.sticker_studio_server import start_sticker_studio_server
            bot_app = getattr(app_or_ctx, "application", app_or_ctx) or app
            await start_sticker_studio_server(bot_app)
        except Exception as _se:
            logger.warning("Sticker Studio standalone boot skipped: %s", _se)

    jq = getattr(app, "job_queue", None)
    if jq is not None:
        try:
            jq.run_once(_boot_sticker_studio, when=2, name="elisha_sticker_studio_standalone_boot", job_kwargs={"misfire_grace_time": 300})
        except Exception:
            pass
    else:
        orig_pi = getattr(app, "post_init", None)

        async def _ss_pi(a: Any) -> None:
            if callable(orig_pi):
                res = orig_pi(a)
                if asyncio.iscoroutine(res):
                    await res
            await _boot_sticker_studio(a)

        with contextlib.suppress(Exception):
            app.post_init = _ss_pi

    print(f"✅ ELISHA Sticker Studio Pro v74 registered (/Stickerstudio & /Sticker in DM + Standalone :8090, grp={grp})", flush=True)
