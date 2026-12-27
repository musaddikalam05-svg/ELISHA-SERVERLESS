# -*- coding: utf-8 -*-
"""ELISHA Academy Pro v3.0 — /app Launcher + Menu Button + Instant Stars Unlock (Pass/PDF/Test/Avatar)."""
from __future__ import annotations

import os
from pathlib import Path
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, MenuButtonWebApp, Update, WebAppInfo
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, PreCheckoutQueryHandler, filters

from app.services.miniapp_db import is_owner_id

ROOT = Path(__file__).resolve().parents[2]
URL_FILE = ROOT / "data" / "miniapp_public_url.txt"


def get_miniapp_url() -> str:
    env_url = (os.environ.get("MINIAPP_URL") or "").strip()
    if env_url.startswith("https://"):
        return env_url.rstrip("/")
    if URL_FILE.is_file():
        saved = URL_FILE.read_text(encoding="utf-8", errors="ignore").strip()
        if saved.startswith("https://"):
            return saved.rstrip("/")
    return ""


async def sync_bot_menu_button(bot) -> bool:
    url = get_miniapp_url()
    if not url:
        return False
    try:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="✨ELISHA ACADEMY", web_app=WebAppInfo(url=url))
        )
        return True
    except Exception:
        return False


async def open_miniapp_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return
    url = get_miniapp_url()
    if not url:
        if is_owner_id(user.id):
            await msg.reply_text(
                "⚠️ <b>Mini App HTTPS URL not active yet.</b>\n"
                "Run <code>bash miniapp_tunnel.sh start</code> or set <code>/setminiappurl https://...</code>",
                parse_mode="HTML",
            )
        else:
            await msg.reply_text("⏳ <b>ELISHA Academy Mini App</b> is starting up — please try again shortly!", parse_mode="HTML")
        return

    # ELISHA_ACADEMY_GROUP_FIX_V98: Telegram forbids web_app buttons in groups (Button_type_invalid)!
    # Use native WebApp button in Private DM and direct t.me/<bot>/academy Mini App link in Groups.
    is_own = is_owner_id(user.id)
    chat = update.effective_chat
    is_private = bool(chat and str(getattr(chat, "type", "")).lower().endswith("private"))
    if is_private:
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("🚀 Open ✨ELISHA ACADEMY", web_app=WebAppInfo(url=url))]])
    else:
        bot_un = (getattr(context.bot, "username", None) or "").strip().lstrip("@")
        if not bot_un:
            try:
                me = await context.bot.get_me()
                bot_un = (getattr(me, "username", None) or "").strip().lstrip("@")
            except Exception:
                bot_un = "Elisha_m_bot"
        short_name = "academy"
        try:
            from app.services import miniapp_db as _mdb98
            _sn = str(_mdb98.get_setting("miniapp_short_name", "academy") or "academy").strip().strip("/")
            if _sn:
                short_name = _sn
        except Exception:
            pass
        grp_url = f"https://t.me/{bot_un}/{short_name}" if bot_un else url
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("🚀 Open ✨ELISHA ACADEMY", url=grp_url)]])
    await msg.reply_text(
        "✨ <b>ELISHA ACADEMY PRO</b>\n"
        + ("👑 <b>Owner Command Studio + Full Study App</b>\n" if is_own else "🎓 <b>AI-Powered NEET Study Studio</b>\n")
        + "━━━━━━━━━━━━━━━━━━━━\n"
        "• 📚 <b>10,000+ MCQs</b> · Subject &amp; Custom Mix Drills\n"
        "• 📝 <b>Real NTA CBT Mock Tests</b> (+4 / -1 · Analytics)\n"
        "• 🧠 <b>AI Deep Explanations</b> &amp; Study Timetable\n"
        "• 📖 <b>Built-In PDF Reader</b> &amp; Personal Library\n\n"
        "Tap below to launch inside Telegram:",
        parse_mode="HTML",
        reply_markup=kb,
    )


async def set_miniapp_url_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not is_owner_id(user.id):
        return
    if not context.args or not context.args[0].startswith("https://"):
        await msg.reply_text("Usage: <code>/setminiappurl https://your-https-url</code>", parse_mode="HTML")
        return
    url = context.args[0].strip().rstrip("/")
    URL_FILE.parent.mkdir(parents=True, exist_ok=True)
    URL_FILE.write_text(url, encoding="utf-8")
    ok = await sync_bot_menu_button(context.bot)
    await msg.reply_text(f"✅ <b>Mini App URL saved:</b> <code>{url}</code>\nMenu Button Synced: <b>{'YES' if ok else 'Pending'}</b>", parse_mode="HTML")


async def on_stars_precheckout(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.pre_checkout_query
    if not q:
        return
    pl = str(q.invoice_payload or "")
    if pl.startswith("elisha_buy:") or pl.startswith("elisha_pass:"):
        await q.answer(ok=True)


async def on_stars_successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    if not msg or not msg.successful_payment:
        return
    pl = str(msg.successful_payment.invoice_payload or "")
    from app.services.miniapp_payments import fulfill_target_unlock, grant_practice_pass

    if pl.startswith("elisha_buy:"):
        parts = pl.split(":", 3)
        tt = parts[1] if len(parts) > 1 else "pass"
        tid = parts[2] if len(parts) > 2 else "practice_pass"
        uid = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else int(update.effective_user.id)
        stars_amt = int(msg.successful_payment.total_amount or 0)
        summary = fulfill_target_unlock(uid, tt, tid, method="stars", amount_label=f"{stars_amt} ⭐")
        await msg.reply_text(
            f"⭐ <b>Payment Successful!</b>\n✅ {summary}\n\nYour unlock is active immediately inside ELISHA Academy Pro! ✨",
            parse_mode="HTML",
        )
    elif pl.startswith("elisha_pass:"):
        parts = pl.split(":")
        uid = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else int(update.effective_user.id)
        days = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 30
        exp = grant_practice_pass(uid, days)
        await msg.reply_text(f"⭐ <b>Practice Pass Unlocked!</b>\nValid until <code>{exp}</code>.", parse_mode="HTML")


def register_miniapp_commands(application: Application) -> None:
    application.add_handler(CommandHandler(["app", "miniapp", "academy"], open_miniapp_command), group=-48)
    application.add_handler(CommandHandler("setminiappurl", set_miniapp_url_command), group=15)
    application.add_handler(PreCheckoutQueryHandler(on_stars_precheckout), group=15)
    application.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, on_stars_successful_payment), group=15)
