"""app/handlers/api_keys.py — Advanced Live /aikeystatus Mission Control + Key Manager (v2)."""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import os
import asyncio
import html
import logging
import time

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ApplicationHandlerStop, ContextTypes

from app.services.api_key_manager import (
    get_api_key,
    get_api_keys,
    mask_api_key,
    set_api_key,
)
from app.services.ai_key_status_service import (
    add_gemini_key,
    clear_all_cooldowns,
    collect_status_snapshot,
    delete_gemini_key,
    delete_groq_key,
    list_gemini_keys,
    list_groq_keys,
    probe_all_keys_sync,
    render_keys_detail_html,
    render_overview_html,
    render_routing_html,
    replace_gemini_key,
    replace_groq_key,
    validate_gemini_key,
    validate_groq_key,
)

logger = logging.getLogger(__name__)

OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()
_PENDING_TTL_SECONDS = 300


def _is_owner_private(update: Update) -> bool:
    user = update.effective_user
    chat = update.effective_chat
    return bool(user and chat and _elisha_is_owner(user.id) and chat.type == "private")


def _validate_groq_key(api_key: str) -> bool:
    ok, _, _ = validate_groq_key(api_key)
    return ok


def _short_tail(api_key: str) -> str:
    s = str(api_key or "").strip()
    return s[-4:] if len(s) >= 4 else "key"


def _provider_switch_view() -> tuple[str, InlineKeyboardMarkup]:
    from app.services.ai_provider_router import VALID_MODES, get_provider_mode_info

    info = get_provider_mode_info()
    cur = info["mode"]
    eff = " → ".join(p.upper() for p in info["effective_order"])
    cooling_note = (
        "\n⚠️ <b>Groq keys are currently on cooldown</b> — In Auto Smart mode, requests are currently routing automatically to <b>GEMINI</b> !"
        if info["groq_all_cooling"]
        else "\n🟢 <b>Groq keys are ready.</b>"
    )
    text = (
        "🔀 <b>AI PROVIDER SWITCHER &amp; AUTO-FAILOVER</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🎯 <b>Current Mode:</b> <b>{html.escape(info['label'])}</b>\n"
        f"⚡ <b>Live Order Now:</b> <code>{html.escape(eff)}</code>"
        f"{cooling_note}\n\n"
        "• <b>⚡ Auto Smart:</b> Groq normal chalega; jab saari Groq keys cooldown par hon toh turant Gemini → CF par shift ho jayega.\n"
        "• <b>🔵 Gemini First:</b> Q-Gen, Doubts &amp; Chat seedha Gemini par chalenge (manual switch).\n"
        "• <b>🟠 Groq First:</b> Groq primary rahega (fail hone par Gemini → CF backup).\n"
        "• <b>☁️ Cloudflare First:</b> Cloudflare Workers AI primary rahega.\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "<i>This setting stays saved after a restart. Switch below with one tap:</i>"
    )
    rows = []
    for key in ("auto", "gemini", "groq", "cloudflare"):
        mark = "✅ " if cur == key else ""
        rows.append([
            InlineKeyboardButton(
                f"{mark}{VALID_MODES[key]['label']}",
                callback_data=f"aikeys:switch:set:{key}",
            )
        ])
    rows.append([InlineKeyboardButton("⬅️ Back to Overview", callback_data="aikeys:view:overview")])
    return text, InlineKeyboardMarkup(rows)


def _overview_kb() -> InlineKeyboardMarkup:
    try:
        from app.services.ai_provider_router import get_provider_mode_info
        short_mode = get_provider_mode_info().get("short", "⚡ Auto Smart")
    except Exception:
        short_mode = "⚡ Auto Smart"
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔄 Refresh", callback_data="aikeys:view:overview"),
            InlineKeyboardButton("🧪 Live Probe All", callback_data="aikeys:probe"),
        ],
        [
            InlineKeyboardButton(f"🔀 Switch AI ({short_mode})", callback_data="aikeys:switch:menu"),
        ],
        [
            InlineKeyboardButton("📊 Key Details", callback_data="aikeys:view:keys:0"),
            InlineKeyboardButton("🧭 Models & Usage", callback_data="aikeys:view:routing"),
        ],
        [
            InlineKeyboardButton("➕ Add Key", callback_data="aikeys:add:menu"),
            InlineKeyboardButton("✏️ Change Key", callback_data="aikeys:change:menu"),
            InlineKeyboardButton("🗑 Delete Key", callback_data="aikeys:del:menu"),
        ],
        [
            InlineKeyboardButton("⚡ Reset Cooldowns", callback_data="aikeys:reset_cd"),
            InlineKeyboardButton("❌ Close", callback_data="aikeys:close"),
        ],
    ])


def _detail_kb(page: int, total_pages: int) -> InlineKeyboardMarkup:
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"aikeys:view:keys:{page - 1}"))
    nav.append(InlineKeyboardButton("🔄 Refresh", callback_data=f"aikeys:view:keys:{page}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"aikeys:view:keys:{page + 1}"))
    return InlineKeyboardMarkup([
        nav,
        [
            InlineKeyboardButton("🏠 Overview", callback_data="aikeys:view:overview"),
            InlineKeyboardButton("🧪 Live Probe All", callback_data="aikeys:probe"),
            InlineKeyboardButton("🧭 Models", callback_data="aikeys:view:routing"),
        ],
        [
            InlineKeyboardButton("➕ Add", callback_data="aikeys:add:menu"),
            InlineKeyboardButton("✏️ Change", callback_data="aikeys:change:menu"),
            InlineKeyboardButton("🗑 Delete", callback_data="aikeys:del:menu"),
        ],
    ])


def _routing_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🏠 Overview", callback_data="aikeys:view:overview"),
            InlineKeyboardButton("📊 Key Details", callback_data="aikeys:view:keys:0"),
        ],
        [
            InlineKeyboardButton("🧪 Live Probe All", callback_data="aikeys:probe"),
            InlineKeyboardButton("🔄 Refresh", callback_data="aikeys:view:routing"),
        ],
    ])


async def _safe_edit(query, text: str, kb: InlineKeyboardMarkup) -> None:
    safe_txt = str(text or "")[:4050]
    try:
        await query.edit_message_text(text=safe_txt, parse_mode="HTML", reply_markup=kb)
    except Exception as exc:
        if "message is not modified" in str(exc).lower():
            return
        try:
            await query.message.reply_text(text=safe_txt, parse_mode="HTML", reply_markup=kb)
        except Exception:
            raise


# ==============================================================================
# SLASH COMMANDS: /aikeystatus, /aikeyadd, /aikeychange, /aikeydel
# ==============================================================================
async def aikeystatus_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not _is_owner_private(update):
        return
    context.user_data.pop("aikeys_pending", None)
    snap = await asyncio.to_thread(collect_status_snapshot)
    await update.effective_message.reply_text(
        render_overview_html(snap),
        parse_mode="HTML",
        reply_markup=_overview_kb(),
    )


async def aikey_add_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not _is_owner_private(update):
        return
    try:
        await update.effective_message.delete()
    except Exception:
        pass

    if len(context.args) != 2:
        await update.effective_chat.send_message(
            "Usage:\n/aikeyadd groq YOUR_GROQ_KEY\n/aikeyadd gemini YOUR_GEMINI_KEY"
        )
        return

    provider = context.args[0].lower().strip()
    api_key = context.args[1].strip()

    if provider == "groq":
        ok, detail, _ = await asyncio.to_thread(validate_groq_key, api_key)
        if not ok:
            await update.effective_chat.send_message(f"❌ Groq key invalid ({detail}).")
            return
        existing = get_api_keys("groq")
        used = {s for s, _ in existing}
        free_slot = next((s for s in range(1, 21) if s not in used), None)
        if free_slot is None:
            await update.effective_chat.send_message(
                "All 20 Groq slots are full. Use /aikeychange groq SLOT NEW_KEY or /aikeystatus."
            )
            return
        set_api_key("groq", api_key, free_slot)
        await update.effective_chat.send_message(f"✅ Groq Key #{free_slot} saved ({detail}).")
        return

    if provider == "gemini":
        ok, detail, _ = await asyncio.to_thread(validate_gemini_key, api_key)
        if not ok:
            await update.effective_chat.send_message(f"❌ Gemini key invalid ({detail}).")
            return
        saved, msg = await asyncio.to_thread(add_gemini_key, api_key, OWNER_ID)
        await update.effective_chat.send_message(f"{'✅' if saved else '⚠️'} {msg} ({detail})")
        return

    await update.effective_chat.send_message("Supported providers: groq, gemini")


async def aikey_change_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not _is_owner_private(update):
        return
    try:
        await update.effective_message.delete()
    except Exception:
        pass

    if len(context.args) != 3:
        await update.effective_chat.send_message(
            "Usage:\n/aikeychange groq SLOT NEW_KEY\n/aikeychange gemini SLOT NEW_KEY"
        )
        return

    provider = context.args[0].lower().strip()
    try:
        slot = int(context.args[1])
    except ValueError:
        await update.effective_chat.send_message("Slot must be a number (e.g. 1, 2, 7).")
        return
    api_key = context.args[2].strip()

    if provider == "groq":
        ok, detail, _ = await asyncio.to_thread(validate_groq_key, api_key)
        if not ok:
            await update.effective_chat.send_message(f"❌ Groq key invalid ({detail}).")
            return
        replaced, msg = await asyncio.to_thread(replace_groq_key, slot, api_key)
        await update.effective_chat.send_message(f"{'✅' if replaced else '⚠️'} {msg} ({detail})")
        return

    if provider == "gemini":
        ok, detail, _ = await asyncio.to_thread(validate_gemini_key, api_key)
        if not ok:
            await update.effective_chat.send_message(f"❌ Gemini key invalid ({detail}).")
            return
        replaced, msg = await asyncio.to_thread(replace_gemini_key, slot, api_key, OWNER_ID)
        await update.effective_chat.send_message(f"{'✅' if replaced else '⚠️'} {msg} ({detail})")
        return

    await update.effective_chat.send_message("Supported providers: groq, gemini")


async def aikey_del_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not _is_owner_private(update):
        return
    if len(context.args) != 2:
        await update.effective_message.reply_text("Usage:\n/aikeydel groq 3\n/aikeydel gemini 1")
        return
    provider = context.args[0].lower().strip()
    try:
        slot = int(context.args[1])
    except ValueError:
        slot = 0
    if provider == "groq":
        ok = await asyncio.to_thread(delete_groq_key, slot)
        await update.effective_message.reply_text(
            f"✅ Groq Key #{slot} deleted." if ok else f"⚠️ Groq Key #{slot} not found."
        )
    elif provider == "gemini":
        ok, msg = await asyncio.to_thread(delete_gemini_key, slot)
        await update.effective_message.reply_text(f"{'✅' if ok else '⚠️'} {msg}")
    else:
        await update.effective_message.reply_text("Supported providers: groq, gemini")


# ==============================================================================
# INTERACTIVE INLINE BUTTONS (REFRESH / PROBE / ADD / CHANGE / DELETE)
# ==============================================================================
async def aikeystatus_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query
    if not query or not query.data or not query.data.startswith("aikeys:"):
        return
    user = update.effective_user
    if not user or (not _elisha_is_owner(user.id)):
        await query.answer("⛔ Owner only.", show_alert=True)
        raise ApplicationHandlerStop

    try:
        parts = query.data.split(":")
        action = parts[1] if len(parts) > 1 else ""

        if action == "close":
            context.user_data.pop("aikeys_pending", None)
            try:
                await query.message.delete()
            except Exception:
                await query.answer("Closed")
            raise ApplicationHandlerStop

        if action == "cancel":
            context.user_data.pop("aikeys_pending", None)
            await query.answer("Cancelled")
            snap = await asyncio.to_thread(collect_status_snapshot)
            await _safe_edit(query, render_overview_html(snap), _overview_kb())
            raise ApplicationHandlerStop

        if action == "view":
            sub = parts[2] if len(parts) > 2 else "overview"
            await query.answer("🔄 Refreshing...")
            snap = await asyncio.to_thread(collect_status_snapshot)
            if sub == "keys":
                pg = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
                txt, tot_pg = render_keys_detail_html(snap, page=pg)
                await _safe_edit(query, txt, _detail_kb(pg, tot_pg))
            elif sub == "routing":
                await _safe_edit(query, render_routing_html(snap), _routing_kb())
            else:
                await _safe_edit(query, render_overview_html(snap), _overview_kb())
            raise ApplicationHandlerStop

        if action == "probe":
            await query.answer("🧪 Probing all keys live (takes ~3-6s)...", show_alert=False)
            res = await asyncio.to_thread(probe_all_keys_sync)
            snap = await asyncio.to_thread(collect_status_snapshot)
            cf_s = "OK" if res.get("cf_ok") is True else ("Fail" if res.get("cf_ok") is False else "N/A")
            banner = (
                f"🧪 <i>Probe Done: Groq {res['groq_ok']}✅/{res['groq_fail']}❌ • "
                f"Gemini {res['gemini_ok']}✅/{res['gemini_fail']}❌ • CF {cf_s}</i>\n\n"
            )
            await _safe_edit(query, banner + render_overview_html(snap), _overview_kb())
            raise ApplicationHandlerStop

        if action == "reset_cd":
            cleared = await asyncio.to_thread(clear_all_cooldowns)
            await query.answer(f"⚡ Cleared {cleared} key cooldown(s)!", show_alert=True)
            snap = await asyncio.to_thread(collect_status_snapshot)
            await _safe_edit(query, render_overview_html(snap), _overview_kb())
            raise ApplicationHandlerStop

        # --- PROVIDER SWITCHER FLOW ---
        if action == "switch":
            sub = parts[2] if len(parts) > 2 else "menu"
            if sub == "set" and len(parts) >= 4:
                target_mode = parts[3].strip().lower()
                from app.services.ai_provider_router import set_provider_mode
                info = await asyncio.to_thread(set_provider_mode, target_mode)
                await query.answer(f"✅ Switched to {info['short']}!", show_alert=False)
                snap = await asyncio.to_thread(collect_status_snapshot)
                banner = f"🔀 <i>Switched AI Route → <b>{html.escape(info['label'])}</b></i>\n\n"
                await _safe_edit(query, banner + render_overview_html(snap), _overview_kb())
                raise ApplicationHandlerStop
            await query.answer()
            txt, kb = await asyncio.to_thread(_provider_switch_view)
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        # --- ADD KEY FLOW ---
        if action == "add":
            sub = parts[2] if len(parts) > 2 else "menu"
            await query.answer()
            if sub == "menu":
                kb = InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton("🟠 Add Groq Key", callback_data="aikeys:add:groq"),
                        InlineKeyboardButton("🔵 Add Gemini Key", callback_data="aikeys:add:gemini"),
                    ],
                    [InlineKeyboardButton("⬅️ Back", callback_data="aikeys:view:overview")],
                ])
                await _safe_edit(
                    query,
                    "➕ <b>ADD NEW AI API KEY</b>\n\nChoose provider to add a new key to:",
                    kb,
                )
                raise ApplicationHandlerStop
            if sub in ("groq", "gemini"):
                context.user_data["aikeys_pending"] = {
                    "mode": "add",
                    "provider": sub,
                    "slot": None,
                    "msg_id": query.message.message_id,
                    "expires": time.time() + _PENDING_TTL_SECONDS,
                }
                kb = InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="aikeys:cancel")]])
                await _safe_edit(
                    query,
                    f"➕ <b>ADD {sub.upper()} API KEY</b>\n\n"
                    "Now send your new API key here in DM.\n"
                    "<i>(The bot will verify it live, save it, and immediately delete your message 🔐)</i>",
                    kb,
                )
                raise ApplicationHandlerStop

        # --- CHANGE KEY FLOW ---
        if action == "change":
            sub = parts[2] if len(parts) > 2 else "menu"
            await query.answer()
            if sub == "menu":
                kb = InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton("🟠 Change Groq Slot", callback_data="aikeys:change:pick:groq"),
                        InlineKeyboardButton("🔵 Change Gemini Slot", callback_data="aikeys:change:pick:gemini"),
                    ],
                    [InlineKeyboardButton("⬅️ Back", callback_data="aikeys:view:overview")],
                ])
                await _safe_edit(query, "✏️ <b>CHANGE EXISTING API KEY</b>\n\nSelect a provider:", kb)
                raise ApplicationHandlerStop
            if sub == "pick" and len(parts) > 3:
                prov = parts[3]
                entries = (
                    [(s, k) for s, k in list_groq_keys()]
                    if prov == "groq"
                    else [(s, k) for s, k, _ in list_gemini_keys()]
                )
                if not entries:
                    await _safe_edit(
                        query,
                        f"⚠️ {prov.upper()} has no keys configured yet. Use ➕ Add Key first.",
                        InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="aikeys:view:overview")]]),
                    )
                    raise ApplicationHandlerStop
                rows = []
                row = []
                for s, k in entries:
                    row.append(
                        InlineKeyboardButton(
                            f"#{s} • {_short_tail(k)}",
                            callback_data=f"aikeys:change:slot:{prov}:{s}",
                        )
                    )
                    if len(row) == 3:
                        rows.append(row)
                        row = []
                if row:
                    rows.append(row)
                rows.append([InlineKeyboardButton("⬅️ Back", callback_data="aikeys:change:menu")])
                await _safe_edit(
                    query,
                    f"✏️ <b>CHANGE {prov.upper()} KEY</b>\n\nWhich slot do you want to replace?",
                    InlineKeyboardMarkup(rows),
                )
                raise ApplicationHandlerStop
            if sub == "slot" and len(parts) > 4:
                prov = parts[3]
                slot = int(parts[4])
                context.user_data["aikeys_pending"] = {
                    "mode": "change",
                    "provider": prov,
                    "slot": slot,
                    "msg_id": query.message.message_id,
                    "expires": time.time() + _PENDING_TTL_SECONDS,
                }
                kb = InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="aikeys:cancel")]])
                await _safe_edit(
                    query,
                    f"✏️ <b>REPLACE {prov.upper()} SLOT #{slot}</b>\n\n"
                    "Now send the new API key here in DM.\n"
                    "<i>(The bot will verify it live, replace the slot, and immediately delete your message 🔐)</i>",
                    kb,
                )
                raise ApplicationHandlerStop

        # --- DELETE KEY FLOW ---
        if action == "del":
            sub = parts[2] if len(parts) > 2 else "menu"
            await query.answer()
            if sub == "menu":
                kb = InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton("🟠 Delete Groq Key", callback_data="aikeys:del:pick:groq"),
                        InlineKeyboardButton("🔵 Delete Gemini Key", callback_data="aikeys:del:pick:gemini"),
                    ],
                    [InlineKeyboardButton("⬅️ Back", callback_data="aikeys:view:overview")],
                ])
                await _safe_edit(query, "🗑 <b>DELETE API KEY</b>\n\nSelect a provider:", kb)
                raise ApplicationHandlerStop
            if sub == "pick" and len(parts) > 3:
                prov = parts[3]
                entries = (
                    [(s, k) for s, k in list_groq_keys()]
                    if prov == "groq"
                    else [(s, k) for s, k, _ in list_gemini_keys()]
                )
                if not entries:
                    await _safe_edit(
                        query,
                        f"⚠️ {prov.upper()} has no keys configured.",
                        InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="aikeys:view:overview")]]),
                    )
                    raise ApplicationHandlerStop
                rows = []
                row = []
                for s, k in entries:
                    row.append(
                        InlineKeyboardButton(
                            f"Del #{s} • {_short_tail(k)}",
                            callback_data=f"aikeys:del:confirm:{prov}:{s}",
                        )
                    )
                    if len(row) == 3:
                        rows.append(row)
                        row = []
                if row:
                    rows.append(row)
                rows.append([InlineKeyboardButton("⬅️ Back", callback_data="aikeys:del:menu")])
                await _safe_edit(
                    query,
                    f"🗑 <b>DELETE {prov.upper()} KEY</b>\n\nWhich slot do you want to delete?",
                    InlineKeyboardMarkup(rows),
                )
                raise ApplicationHandlerStop
            if sub == "confirm" and len(parts) > 4:
                prov = parts[3]
                slot = int(parts[4])
                kb = InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton("✅ Yes, Delete", callback_data=f"aikeys:del:do:{prov}:{slot}"),
                        InlineKeyboardButton("❌ Cancel", callback_data="aikeys:view:overview"),
                    ]
                ])
                await _safe_edit(
                    query,
                    f"⚠️ <b>CONFIRM DELETE</b>\n\nPakka <b>{prov.upper()} Slot #{slot}</b> delete?",
                    kb,
                )
                raise ApplicationHandlerStop
            if sub == "do" and len(parts) > 4:
                prov = parts[3]
                slot = int(parts[4])
                if prov == "groq":
                    ok = await asyncio.to_thread(delete_groq_key, slot)
                    msg = f"Groq Slot #{slot} deleted ✅" if ok else f"Groq Slot #{slot} not found"
                else:
                    ok, msg = await asyncio.to_thread(delete_gemini_key, slot)
                snap = await asyncio.to_thread(collect_status_snapshot)
                banner = f"🗑 <i>{html.escape(msg)}</i>\n\n"
                await _safe_edit(query, banner + render_overview_html(snap), _overview_kb())
                raise ApplicationHandlerStop

    except ApplicationHandlerStop:
        raise
    except Exception as exc:
        logger.exception("AIKeyStatus callback error for data=%r", query.data)
        print(f"AIKEYSTATUS CALLBACK ERROR ({query.data}): {exc!r}", flush=True)
        try:
            await query.answer(f"⚠️ Error: {type(exc).__name__}: {str(exc)[:110]}", show_alert=True)
        except Exception:
            pass
        raise ApplicationHandlerStop


# ==============================================================================
# PRIVATE DM SECRET-KEY INPUT HANDLER (HIGH PRIORITY, AUTO-DELETES SECRET MSG)
# ==============================================================================
async def aikey_pending_text_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not _is_owner_private(update):
        return
    pending = context.user_data.get("aikeys_pending")
    if not isinstance(pending, dict):
        return
    if time.time() > float(pending.get("expires", 0) or 0):
        context.user_data.pop("aikeys_pending", None)
        return

    raw_key = str((update.effective_message.text or "")).strip()
    if not raw_key or raw_key.startswith("/"):
        return

    # Delete owner's raw API key message immediately for privacy!
    try:
        await update.effective_message.delete()
    except Exception:
        pass

    context.user_data.pop("aikeys_pending", None)
    mode = pending.get("mode")
    prov = pending.get("provider")
    slot = pending.get("slot")
    panel_msg_id = pending.get("msg_id")

    try:
        if prov == "groq":
            ok, detail, _ = await asyncio.to_thread(validate_groq_key, raw_key)
            if not ok:
                status_note = f"❌ <b>Groq key verification failed</b> ({html.escape(detail)}). Keys unchanged."
            else:
                if mode == "add":
                    existing = get_api_keys("groq")
                    used = {s for s, _ in existing}
                    free_slot = next((s for s in range(1, 21) if s not in used), None)
                    if free_slot is None:
                        status_note = "⚠️ All 20 Groq slots are full. Use Change Key instead."
                    else:
                        set_api_key("groq", raw_key, free_slot)
                        status_note = f"✅ <b>Groq Key #{free_slot} added</b> ({html.escape(detail)})!"
                else:
                    replaced, msg = await asyncio.to_thread(replace_groq_key, int(slot), raw_key)
                    status_note = f"{'✅' if replaced else '❌'} <b>{html.escape(msg)}</b> ({html.escape(detail)})"
        else:
            ok, detail, _ = await asyncio.to_thread(validate_gemini_key, raw_key)
            if not ok:
                status_note = f"❌ <b>Gemini key verification failed</b> ({html.escape(detail)}). Keys unchanged."
            else:
                if mode == "add":
                    saved, msg = await asyncio.to_thread(add_gemini_key, raw_key, OWNER_ID)
                    status_note = f"{'✅' if saved else '❌'} <b>{html.escape(msg)}</b> ({html.escape(detail)})"
                else:
                    replaced, msg = await asyncio.to_thread(replace_gemini_key, int(slot), raw_key, OWNER_ID)
                    status_note = f"{'✅' if replaced else '❌'} <b>{html.escape(msg)}</b> ({html.escape(detail)})"
    except Exception as exc:
        logger.exception("AIKeyStatus pending input error")
        status_note = f"❌ <b>Operation error:</b> {html.escape(type(exc).__name__)}: {html.escape(str(exc)[:120])}"

    snap = await asyncio.to_thread(collect_status_snapshot)
    full_text = (f"{status_note}\n\n" + render_overview_html(snap))[:4050]
    if panel_msg_id:
        try:
            await context.bot.edit_message_text(
                chat_id=update.effective_chat.id,
                message_id=panel_msg_id,
                text=full_text,
                parse_mode="HTML",
                reply_markup=_overview_kb(),
            )
            raise ApplicationHandlerStop
        except ApplicationHandlerStop:
            raise
        except Exception:
            pass

    await update.effective_chat.send_message(
        full_text,
        parse_mode="HTML",
        reply_markup=_overview_kb(),
    )
    raise ApplicationHandlerStop

