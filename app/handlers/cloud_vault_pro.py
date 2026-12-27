"""app/handlers/cloud_vault_pro.py — Owner DM Zero-Loss Cloud Vault Control Center (v54.2)."""
from __future__ import annotations

import asyncio
import contextlib
import html
import logging
import os
import time
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes

logger = logging.getLogger("elisha.cloud_vault_pro")
HTML = ParseMode.HTML
_ARMED_RESTORE: dict[tuple[int, str], float] = {}


def _get_owner_ids() -> set[int]:
    try:
        from app.config.owners import get_owner_ids
        return set(int(x) for x in get_owner_ids())
    except Exception:
        return {int(os.getenv("OWNER_ID", "8949872235"))}


def _build_vault_dashboard_sync(note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    import sync_guard as sg
    import sync_state as ss

    files = ss.collect_state_files()
    counts = {"db": 0, "json": 0, "pdf": 0, "media": 0, "other": 0}
    total_bytes = 0
    for src, rel in files:
        low = rel.lower()
        try:
            total_bytes += src.stat().st_size
        except OSError:
            pass
        if low.endswith((".db", ".sqlite", ".sqlite3")):
            counts["db"] += 1
        elif low.endswith(".json"):
            counts["json"] += 1
        elif low.endswith(".pdf"):
            counts["pdf"] += 1
        elif low.endswith((".jpg", ".jpeg", ".png", ".webp")):
            counts["media"] += 1
        else:
            counts["other"] += 1

    last_info = ss.read_last_sync_info()
    last_ist = str(last_info.get("ist") or "Never")
    last_reason = str(last_info.get("reason") or "-")

    db_ok, db_detail, _ = sg._inspect_db(sg.DB_PATH)
    db_badge = f"🟢 {db_detail}" if db_ok else f"🔴 {db_detail}"

    snaps: list[dict[str, Any]] = []
    snap_err = ""
    if ss.has_token():
        try:
            snaps = ss.list_remote_snapshots()
        except Exception as exc:
            snap_err = str(exc)[:120]
    else:
        snap_err = "BACKUP_GH_TOKEN not set"

    lines = [
        "🛡️ <b>ELISHA ZERO-LOSS CLOUD VAULT PRO (v54.2)</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        "⚡ <b>Auto-Sync Mode:</b> Every <b>15s</b> on change (WAL-safe + 10m rolling BAKs)",
        f"🗄️ <b>DB Health:</b> <code>{html.escape(db_badge[:110])}</code>",
        f"📦 <b>Tracked State:</b> <code>{len(files)}</code> files (<code>{total_bytes / 1048576:.2f} MB</code>)",
        f"• DBs: <b>{counts['db']}</b> | Settings JSON: <b>{counts['json']}</b> | PDFs: <b>{counts['pdf']}</b> | Media: <b>{counts['media']}</b>",
        f"• 🕒 Last Sync: <code>{html.escape(last_ist)}</code> (<i>{html.escape(last_reason)}</i>)",
        "",
        "☁️ <b>Cloud Rolling Snapshots:</b>",
    ]
    if snaps:
        for s in snaps:
            ico = "🟢" if s["slot"] == "live" else "🗂️"
            lines.append(
                f"{ico} <b>{html.escape(s['slot'].upper())}</b> — <code>{s['size_mb']:.2f} MB</code> · {html.escape(s['updated_ist'])}"
            )
    else:
        lines.append(f"⚠️ <i>{html.escape(snap_err or 'No snapshots found yet.')}</i>")

    if note:
        lines.append(f"\n<blockquote>{note}</blockquote>")

    rows = [
        [
            InlineKeyboardButton("☁️ Backup Now", callback_data="cvault:push"),
            InlineKeyboardButton("🛠️ Repair DB", callback_data="cvault:repair"),
            InlineKeyboardButton("🔄 Refresh", callback_data="cvault:refresh"),
        ],
        [
            InlineKeyboardButton("📄 Synced PDFs & Files", callback_data="cvault:files"),
            InlineKeyboardButton("📥 Pull Latest Live", callback_data="cvault:pull:live"),
        ],
    ]
    bak_row = []
    for s in snaps:
        if s["slot"] in ("bak1", "bak2", "bak3"):
            bak_row.append(
                InlineKeyboardButton(f"⏪ {s['slot'].upper()}", callback_data=f"cvault:pull:{s['slot']}")
            )
    if bak_row:
        rows.append(bak_row)

    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _build_files_inventory_sync() -> tuple[str, InlineKeyboardMarkup]:
    import sync_state as ss

    files = ss.collect_state_files()
    pdfs = [(src, rel) for src, rel in files if rel.lower().endswith(".pdf")]
    jsons = [(src, rel) for src, rel in files if rel.lower().endswith(".json")]
    media = [(src, rel) for src, rel in files if rel.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))]

    lines = [
        "📋 <b>VAULT SYNCED PDFs &amp; KEY FILES</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"📄 <b>Synced PDFs ({len(pdfs)}):</b>",
    ]
    if pdfs:
        for src, rel in pdfs[:20]:
            sz_kb = src.stat().st_size / 1024 if src.exists() else 0
            lines.append(f"• <code>{html.escape(rel)}</code> ({sz_kb:.0f} KB)")
    else:
        lines.append("• <i>No uploaded PDFs yet.</i>")

    lines.append(f"\n🖼️ <b>Synced Web Avatars / Media ({len(media)}):</b>")
    if media:
        for _, rel in media[:8]:
            lines.append(f"• <code>{html.escape(rel)}</code>")
        if len(media) > 8:
            lines.append(f"• <i>+{len(media) - 8} more media files</i>")
    else:
        lines.append("• <i>None yet</i>")

    lines.append(f"\n⚙️ <b>Settings JSONs ({len(jsons)} total):</b>")
    priority_keys = ("batch_syllabi", "miniapp_updates_news", "yakeen", "scholars", "countdown", "autoquiz", "start_ui")
    shown = [rel for _, rel in jsons if any(k in rel.lower() for k in priority_keys)][:12]
    for rel in shown:
        lines.append(f"• <code>{html.escape(rel)}</code>")

    kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Vault", callback_data="cvault:refresh")]])
    return "\n".join(lines), kb


async def vault_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or user.id not in _get_owner_ids():
        return
    txt, kb = await asyncio.to_thread(_build_vault_dashboard_sync)
    await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb)


async def backupnow_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or user.id not in _get_owner_ids():
        return
    status = await msg.reply_text("⏳ <b>Running Zero-Loss Vault Backup (WAL-safe + PDFs + Settings)…</b>", parse_mode=HTML)
    try:
        import sync_state as ss
        res = await asyncio.to_thread(ss.push_state_detailed, only_if_changed=False, reason="owner_backupnow_cmd")
        if res.get("pushed"):
            c = res.get("counts") or {}
            note = (
                f"✅ <b>Backup Complete!</b> Synced <code>{res.get('total', 0)}</code> files "
                f"(DBs:{c.get('db', 0)}, JSON:{c.get('json', 0)}, PDFs:{c.get('pdf', 0)}, Media:{c.get('media', 0)}) "
                f"in <code>{res.get('elapsed_sec', 0)}s</code> [{res.get('size_mb', 0):.2f} MB]."
            )
        else:
            note = f"⚠️ Backup skipped: <code>{html.escape(str(res.get('reason') or 'unknown'))}</code>"
        txt, kb = await asyncio.to_thread(_build_vault_dashboard_sync, note)
        await status.edit_text(txt, parse_mode=HTML, reply_markup=kb)
    except Exception as exc:
        await status.edit_text(f"❌ <b>Backup failed:</b> <code>{html.escape(str(exc)[:220])}</code>", parse_mode=HTML)


async def on_vault_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or user.id not in _get_owner_ids():
        if q:
            await q.answer("Owner only.", show_alert=True)
        return

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else "refresh"

    if act == "refresh":
        await q.answer("Refreshing Vault...")
        txt, kb = await asyncio.to_thread(_build_vault_dashboard_sync)
        with contextlib.suppress(Exception):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "files":
        await q.answer()
        txt, kb = await asyncio.to_thread(_build_files_inventory_sync)
        with contextlib.suppress(Exception):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "repair":
        await q.answer("🛠️ Checking & repairing quiz_bot.db...", show_alert=False)
        with contextlib.suppress(Exception):
            await q.edit_message_text("🛠️ <b>Checking &amp; repairing SQLite database (Error-522 Safe Heal)…</b>", parse_mode=HTML)
        try:
            import sync_guard as sg
            import sync_state as ss

            def _do_repair():
                fh = ss._acquire_file_lock()
                try:
                    rep = sg.repair_sqlite_db(sg.DB_PATH, enforce_floor=True)
                    if rep.get("ok") and rep.get("repaired"):
                        ss.request_instant_sync("db_repaired")
                    return rep
                finally:
                    ss._release_file_lock(fh)

            rep = await asyncio.to_thread(_do_repair)
            if rep.get("ok"):
                if rep.get("repaired"):
                    note = f"✅ <b>DB Auto-Repaired ({html.escape(str(rep.get('method') or ''))})!</b> {html.escape(str(rep.get('detail') or ''))}"
                else:
                    note = f"🟢 <b>DB Already Healthy:</b> {html.escape(str(rep.get('detail') or ''))}"
            else:
                note = f"⚠️ <b>Repair Failed:</b> <code>{html.escape(str(rep.get('detail') or ''))}</code>"
        except Exception as exc:
            note = f"❌ Repair error: <code>{html.escape(str(exc)[:180])}</code>"
        txt, kb = await asyncio.to_thread(_build_vault_dashboard_sync, note)
        with contextlib.suppress(Exception):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "push":
        await q.answer("☁️ Starting atomic backup...", show_alert=False)
        with contextlib.suppress(Exception):
            await q.edit_message_text("⏳ <b>Uploading full Zero-Loss Vault snapshot (WAL-safe + Auto-Heal)…</b>", parse_mode=HTML)
        try:
            import sync_state as ss
            res = await asyncio.to_thread(ss.push_state_detailed, only_if_changed=False, reason="owner_vault_button")
            if res.get("pushed"):
                c = res.get("counts") or {}
                note = (
                    f"✅ <b>Atomic Backup Pushed!</b> <code>{res.get('total', 0)}</code> files "
                    f"(DBs:{c.get('db', 0)}, JSON:{c.get('json', 0)}, PDFs:{c.get('pdf', 0)}, Media:{c.get('media', 0)}) "
                    f"· <code>{res.get('size_mb', 0):.2f} MB</code> in <code>{res.get('elapsed_sec', 0)}s</code>."
                )
            else:
                note = f"⚠️ Push skipped: <code>{html.escape(str(res.get('reason') or ''))}</code>"
        except Exception as exc:
            note = f"❌ Push error: <code>{html.escape(str(exc)[:180])}</code>"
        txt, kb = await asyncio.to_thread(_build_vault_dashboard_sync, note)
        with contextlib.suppress(Exception):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "pull":
        slot = parts[2] if len(parts) > 2 else "live"
        arm_key = (user.id, slot)
        now = time.time()
        if now - _ARMED_RESTORE.get(arm_key, 0.0) > 25.0:
            _ARMED_RESTORE[arm_key] = now
            await q.answer(
                f"⚠️ Tap {slot.upper()} again within 25s to confirm restoring from cloud.",
                show_alert=True,
            )
            return
        _ARMED_RESTORE.pop(arm_key, None)
        await q.answer(f"📥 Restoring {slot.upper()}...", show_alert=False)
        with contextlib.suppress(Exception):
            await q.edit_message_text(f"⏳ <b>Pulling &amp; verifying cloud snapshot ({html.escape(slot.upper())})…</b>", parse_mode=HTML)
        try:
            import sync_state as ss
            asset_map = {
                "live": ss.ASSET_NAME,
                "bak1": ss.ROLLING_BAK_NAMES[0],
                "bak2": ss.ROLLING_BAK_NAMES[1],
                "bak3": ss.ROLLING_BAK_NAMES[2],
            }
            target_asset = asset_map.get(slot, ss.ASSET_NAME)
            meta = await asyncio.to_thread(ss.pull_state, target_asset)
            if meta.get("skipped"):
                note = f"🛡️ Restore guarded: <code>{html.escape(str(meta.get('reason') or 'skipped'))}</code>"
            else:
                note = (
                    f"✅ <b>Restored {html.escape(slot.upper())}!</b> <code>{meta.get('restored', 0)}</code> files "
                    f"({html.escape(str(meta.get('pushed_ist') or '-'))})."
                )
        except Exception as exc:
            note = f"❌ Restore error: <code>{html.escape(str(exc)[:180])}</code>"
        txt, kb = await asyncio.to_thread(_build_vault_dashboard_sync, note)
        with contextlib.suppress(Exception):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    await q.answer()


def _pick_free_group(app, preferred: int, step: int = 1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g += step
    return g


def install(app) -> None:
    grp = _pick_free_group(app, preferred=45, step=1)
    app.add_handler(CommandHandler(["vault", "backupnow"], vault_command), group=grp)
    app.add_handler(CommandHandler("forcebackup", backupnow_command), group=grp)
    app.add_handler(CallbackQueryHandler(on_vault_callback, pattern=r"^cvault:"), group=grp)
    print(f"✅ ELISHA Zero-Loss Cloud Vault Pro v54.2 registered (/vault, /backupnow, group={grp})", flush=True)
