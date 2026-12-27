# -*- coding: utf-8 -*-
"""app/handlers/sticker_maker.py — ELISHA Pure Floating Hollow Neon Tube Group Sticker Maker (v73).

Group Usage:
- `/sticker HELLO` -> 💗 Hot Pink Hollow Neon Tube Moving Sticker (transparent background!)
- `/sticker X` -> Huge glowing tilted Hot Pink Neon X (exact neon sign look!)
- `/sticker cyan HELLO` · `fire` · `gold` · `green` · `purple` · `ice` · `rgb`
- Reply to ANY message or photo with `/sticker` (or `/sticker rgb`)!

Private DM `/Sticker` stays 100% handled by ELISHA Sticker Studio Pro Mini App (`sticker_studio_cmd.py`)!
"""
from __future__ import annotations

import asyncio
import contextlib
import logging

from telegram import InputFile, Update
from telegram.ext import CommandHandler, ContextTypes, filters

from app.services import animated_sticker_engine as eng

logger = logging.getLogger("elisha.sticker_maker")
_STICKER_RENDER_LOCK = asyncio.Lock()


def _parse_theme_and_text(args: list[str]) -> tuple[str, str]:
    if not args:
        return "pink", ""
    first_low = args[0].strip().lower()
    if first_low in eng.THEME_ALIASES and len(args) >= 2:
        return eng.THEME_ALIASES[first_low], " ".join(args[1:]).strip()
    if first_low in eng.THEME_ALIASES and len(args) == 1:
        return eng.THEME_ALIASES[first_low], ""
    return "pink", " ".join(args).strip()


async def sticker_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    chat = update.effective_chat
    sender = update.effective_user
    if not msg or not chat or not sender:
        return

    # Private DM `/Sticker` opens Sticker Studio Pro Mini App (`:8090`)
    if chat.type == "private":
        return

    theme_key, arg_text = _parse_theme_and_text(list(context.args or []))
    reply = msg.reply_to_message

    text_to_render = arg_text
    photo_bytes: bytes | None = None

    if reply is not None:
        if getattr(reply, "photo", None):
            try:
                fid = reply.photo[-1].file_id
                tg_f = await context.bot.get_file(fid)
                photo_bytes = bytes(await tg_f.download_as_bytearray())
            except Exception:
                photo_bytes = None
        if not text_to_render:
            text_to_render = (reply.text or reply.caption or "").strip()

    if not text_to_render and photo_bytes is None:
        await msg.reply_text(
            "✨ <b>ELISHA Glowing Neon Moving Sticker</b>\n"
            "• <code>/sticker HELLO</code> — 💗 Hot Pink Neon\n"
            "• <code>/sticker cyan HELLO</code> · <code>fire</code> · <code>gold</code> · <code>green</code> · <code>purple</code> · <code>ice</code> · <code>rgb</code>\n"
            "• Kisi bhi <b>message ya photo</b> par reply karke <code>/sticker</code> bhejo!",
            parse_mode="HTML",
        )
        return

    th_label = eng.THEMES.get(theme_key, eng.THEMES["pink"])["label"]
    sts = await msg.reply_text(f"✨ <b>Glowing {th_label} Sticker...</b>", parse_mode="HTML")

    try:
        async with _STICKER_RENDER_LOCK:
            file_bytes, fname, _fmt = await asyncio.to_thread(
                eng.generate_realistic_sticker,
                text_to_render,
                photo_bytes=photo_bytes,
                theme=theme_key,
                animated=True,
            )
        await msg.reply_sticker(sticker=InputFile(file_bytes, filename=fname))
        with contextlib.suppress(Exception):
            await sts.delete()
    except Exception as exc:
        logger.exception("Group /sticker neon render failed: %s", exc)
        with contextlib.suppress(Exception):
            await sts.edit_text(f"❌ Sticker render failed: {type(exc).__name__}")


def register_sticker_maker_handlers(application) -> None:
    application.add_handler(
        CommandHandler(
            "sticker",
            sticker_cmd,
            filters=filters.ChatType.GROUPS,
        )
    )
