"""ELISHA ChatAutomation v5 — Telethon Userbot Bridge (Natural Slow Seen->Type->Reply, Per-Chat Gender/Vibe, Anti-Delete & 1-Time Media)."""
from __future__ import annotations

import asyncio
import html
import io
import logging
import os
import random
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from app.services.chatautomation_ai import generate_owner_reply
from app.services.chatautomation_store import (
    MEDIA_CACHE_DIR,
    SESSION_PATH,
    TURN_BROKER,
    make_thread_key,
    append_memory,
    cache_message,
    get_cached_message,
    get_chat_entry,
    get_delay_bounds,
    is_auto_reply_active,
    is_message_handled,
    load_config,
    mark_message_handled,
    was_business_delivered,
    pop_cached_messages,
    prune_old_cache,
    update_cached_media_path,
    update_chat_entry,
    update_config,
    upsert_chat_entry,
)

logger = logging.getLogger(__name__)
OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
IST = ZoneInfo("Asia/Kolkata")
PREFIX = "ca:"


def _fmt_time(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts or time.time(), IST).strftime("%d %b %Y, %I:%M:%S %p IST")


class ChatAutomationUserbot:
    def __init__(self) -> None:
        self.client = None
        self.bot = None
        self.me = None
        self.running = False
        self._sent_ai_ids: set[tuple[int, int]] = set()
        self._pending_login: dict[str, Any] = {}
        self._cleanup_task: asyncio.Task | None = None
        self._groups_cache: list[dict[str, Any]] = []
        self._groups_cache_ts: float = 0.0

    def status_summary(self) -> str:
        if self.running and self.client and self.me:
            uname = f"@{self.me.username}" if getattr(self.me, "username", None) else str(self.me.id)
            return f"🟢 Connected ({html.escape(self.me.first_name or 'Account')} · {html.escape(uname)})"
        if Path(f"{SESSION_PATH}.session").exists():
            return "🟡 Session Saved (Stopped)"
        return "🔴 Not Connected"

    async def mark_seen(self, chat_id: int, max_id: int | None = None) -> bool:
        if not self.running or not self.client:
            return False
        try:
            await self.client.send_read_acknowledge(int(chat_id), max_id=int(max_id) if max_id else None)
            return True
        except Exception:
            return False

    async def sync_top_bar(self, chat_id: int, paused: bool) -> bool:
        """2-way sync: when Owner toggles OFF/Pause/ON from Elisha DM, also toggle Telegram Business top bar if supported."""
        if not self.running or not self.client:
            return False
        try:
            from telethon.tl.functions.account import ToggleConnectedBotPausedRequest

            peer = await self.client.get_input_entity(int(chat_id))
            await self.client(ToggleConnectedBotPausedRequest(peer=peer, paused=bool(paused)))
            return True
        except Exception as exc:
            logger.debug("sync_top_bar skipped for %s: %s", chat_id, exc)
            return False

    async def _check_peer_bar_paused(self, chat_id: int) -> bool | None:
        """Query Telegram PeerSettings directly to check if Business bot is paused on the top bar."""
        if not self.running or not self.client:
            return None
        try:
            from telethon.tl.functions.messages import GetPeerSettingsRequest

            peer = await self.client.get_input_entity(int(chat_id))
            res = await self.client(GetPeerSettingsRequest(peer=peer))
            settings = getattr(res, "settings", None)
            if settings is not None and hasattr(settings, "business_bot_paused"):
                return bool(getattr(settings, "business_bot_paused", False))
        except Exception:
            pass
        return None

    async def _apply_top_bar_state(self, chat_id: int, paused: bool, title: str = "") -> None:
        entry = get_chat_entry(chat_id)
        if not entry or entry.get("chat_type") != "private":
            return
        name = title or entry.get("title") or f"Chat {chat_id}"
        if paused:
            if entry.get("state") != "off" or not entry.get("stopped_by_bar"):
                update_chat_entry(chat_id, state="off", paused_until=0.0, stopped_by_bar=True)
                if self.bot and entry.get("state") != "off":
                    kb = InlineKeyboardMarkup([[
                        InlineKeyboardButton("🟢 Resume ON", callback_data=f"{PREFIX}cstate:{chat_id}:on:private:0"),
                        InlineKeyboardButton("⚙️ Open Chat", callback_data=f"{PREFIX}chat:{chat_id}:private:0"),
                    ]])
                    try:
                        await self.bot.send_message(
                            chat_id=OWNER_ID,
                            text=f"🛑 <b>Auto-Stopped:</b> <b>{html.escape(name)}</b>\n<i>(Synced with Telegram's top Stop button — auto-replies paused)</i>",
                            reply_markup=kb,
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
        else:
            if entry.get("stopped_by_bar") and entry.get("state") == "off":
                update_chat_entry(chat_id, state="on", paused_until=0.0, stopped_by_bar=False)
                if self.bot:
                    try:
                        await self.bot.send_message(
                            chat_id=OWNER_ID,
                            text=f"🟢 <b>Auto-Resumed:</b> <b>{html.escape(name)}</b>\n<i>(Resumed via Telegram chat top bar)</i>",
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass

    async def _sync_bar_stop_after_msg(self, chat_id: int, msg_id: int, title: str) -> None:
        """If Telegram Business did NOT deliver this private message, top bar is Stopped -> sync OFF to Elisha DM."""
        try:
            await asyncio.sleep(1.8)
            if was_business_delivered(chat_id, msg_id):
                return
            peer_paused = await self._check_peer_bar_paused(chat_id)
            if peer_paused is False:
                return
            await self._apply_top_bar_state(chat_id, paused=True, title=title)
        except Exception as exc:
            logger.debug("_sync_bar_stop_after_msg error: %s", exc)

    async def fetch_joined_groups(self, limit: int = 50, force_refresh: bool = False) -> list[dict[str, Any]]:
        if not self.running or not self.client:
            return []
        if not force_refresh and self._groups_cache and (time.monotonic() - self._groups_cache_ts) < 120.0:
            return list(self._groups_cache)
        groups: list[dict[str, Any]] = []
        try:
            async for dlg in self.client.iter_dialogs(limit=100):
                if dlg.is_group:
                    ent = dlg.entity
                    groups.append({
                        "chat_id": int(dlg.id),
                        "title": (dlg.name or f"Group {dlg.id}")[:80],
                        "username": getattr(ent, "username", "") or "",
                    })
                    if len(groups) >= limit:
                        break
            self._groups_cache = groups
            self._groups_cache_ts = time.monotonic()
        except Exception as exc:
            logger.warning("fetch_joined_groups error: %s", exc)
        return list(groups)

    async def resolve_group(self, query_str: str) -> tuple[int, str, str] | None:
        if not self.running or not self.client:
            return None
        raw = query_str.strip()
        try:
            target: Any = int(raw) if raw.lstrip("-").isdigit() else raw
            ent = await self.client.get_entity(target)
            cid = int(await self.client.get_peer_id(ent))
            title = getattr(ent, "title", None) or getattr(ent, "first_name", None) or f"Group {cid}"
            uname = getattr(ent, "username", "") or ""
            return cid, title[:80], uname[:64]
        except Exception:
            return None

    async def start_if_configured(self, bot) -> bool:
        self.bot = bot
        cfg = load_config()
        if not cfg.get("userbot_enabled"):
            return False
        if not Path(f"{SESSION_PATH}.session").exists():
            return False
        api_id = str(cfg.get("userbot_api_id") or os.getenv("TELEGRAM_API_ID") or os.getenv("API_ID") or "").strip()
        api_hash = str(cfg.get("userbot_api_hash") or os.getenv("TELEGRAM_API_HASH") or os.getenv("API_HASH") or "").strip()
        if not api_id.isdigit() or not api_hash:
            return False
        return await self.start(bot, int(api_id), api_hash)

    async def start(self, bot, api_id: int, api_hash: str) -> bool:
        self.bot = bot
        if self.running and self.client:
            return True
        try:
            from telethon import TelegramClient, events
        except Exception as exc:
            logger.error("Telethon unavailable: %s", exc)
            return False

        client = TelegramClient(str(SESSION_PATH), int(api_id), api_hash)
        await client.connect()
        if not await client.is_user_authorized():
            await client.disconnect()
            return False

        self.client = client
        self.me = await client.get_me()
        self.running = True
        self._register_events(client, events)

        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._periodic_cleanup())

        logger.info("ChatAutomation Userbot Bridge connected as %s", getattr(self.me, "id", "?"))
        return True

    async def stop(self) -> None:
        self.running = False
        if self._cleanup_task and not self._cleanup_task.done():
            self._cleanup_task.cancel()
        if self.client:
            try:
                await self.client.disconnect()
            except Exception:
                pass
            self.client = None
        self.me = None

    async def disconnect_and_clear(self) -> None:
        await self.stop()
        for p in (Path(f"{SESSION_PATH}.session"), Path(f"{SESSION_PATH}.session-journal")):
            try:
                if p.exists():
                    p.unlink()
            except Exception:
                pass
        update_config(userbot_enabled=False)

    async def begin_login(self, api_id: int, api_hash: str, phone: str) -> tuple[bool, str]:
        try:
            from telethon import TelegramClient
        except Exception as exc:
            return False, f"Telethon import error: {exc}"

        await self.stop()
        client = TelegramClient(str(SESSION_PATH), int(api_id), api_hash)
        await client.connect()
        try:
            sent = await client.send_code_request(phone)
            self._pending_login = {
                "client": client,
                "api_id": int(api_id),
                "api_hash": api_hash,
                "phone": phone,
                "phone_code_hash": sent.phone_code_hash,
                "need_2fa": False,
            }
            return True, '✅ Telegram OTP code has been sent! Please enter the code (e.g., <code>1 2 3 4 5</code>).'
        except Exception as exc:
            await client.disconnect()
            return False, f"❌ OTP request failed: {exc}"

    async def submit_code(self, code: str, bot) -> tuple[bool, str, bool]:
        pl = self._pending_login
        if not pl or not pl.get("client"):
            return False, "❌ No active login session. Restart Connect Wizard.", False
        from telethon.errors import SessionPasswordNeededError

        client = pl["client"]
        clean_code = "".join(ch for ch in code if ch.isdigit())
        try:
            await client.sign_in(phone=pl["phone"], code=clean_code, phone_code_hash=pl["phone_code_hash"])
        except SessionPasswordNeededError:
            pl["need_2fa"] = True
            return False, '🔐 2-Step Verification is enabled. Please enter your <b>2FA Password</b>:', True
        except Exception as exc:
            return False, f"❌ Invalid code or error: {exc}", False

        return await self._finalize_login(bot)

    async def submit_2fa(self, password: str, bot) -> tuple[bool, str]:
        pl = self._pending_login
        if not pl or not pl.get("client"):
            return False, "❌ No active login session."
        try:
            await pl["client"].sign_in(password=password)
        except Exception as exc:
            return False, f"❌ 2FA password incorrect: {exc}"
        ok, msg, _ = await self._finalize_login(bot)
        return ok, msg

    async def _finalize_login(self, bot) -> tuple[bool, str, bool]:
        pl = self._pending_login
        client, api_id, api_hash, phone = pl["client"], pl["api_id"], pl["api_hash"], pl["phone"]
        self._pending_login = {}
        update_config(userbot_enabled=True, userbot_api_id=str(api_id), userbot_api_hash=api_hash, userbot_phone=phone)
        await client.disconnect()
        started = await self.start(bot, api_id, api_hash)
        if started:
            return True, f"✅ <b>Userbot Bridge Connected!</b>\n{self.status_summary()}", False
        return False, "⚠️ Session saved but failed to attach bridge.", False

    async def _periodic_cleanup(self) -> None:
        while self.running:
            try:
                await asyncio.to_thread(prune_old_cache, 48)
            except Exception:
                pass
            await asyncio.sleep(3600)

    def _register_events(self, client, events) -> None:
        @client.on(events.NewMessage(incoming=True))
        async def _on_incoming(event):
            try:
                await self._handle_incoming(event)
            except Exception as exc:
                logger.warning("Userbot incoming error: %s", exc)

        @client.on(events.NewMessage(outgoing=True))
        async def _on_outgoing(event):
            try:
                await self._handle_outgoing(event)
            except Exception as exc:
                logger.warning("Userbot outgoing error: %s", exc)

        @client.on(events.MessageDeleted())
        async def _on_deleted(event):
            try:
                await self._handle_deleted(event)
            except Exception as exc:
                logger.warning("Userbot deleted error: %s", exc)

        @client.on(events.MessageEdited(incoming=True))
        async def _on_edited(event):
            try:
                await self._handle_edited(event)
            except Exception as exc:
                logger.warning("Userbot edited error: %s", exc)

        @client.on(events.Raw())
        async def _on_raw_update(update):
            try:
                await self._handle_raw_peer_settings(update)
            except Exception:
                pass

    async def _handle_raw_peer_settings(self, update) -> None:
        """Instantly catch Telegram's top-bar Stop/Start click (UpdatePeerSettings -> business_bot_paused)."""
        if type(update).__name__ != "UpdatePeerSettings":
            return
        settings = getattr(update, "settings", None)
        peer = getattr(update, "peer", None)
        if settings is None or peer is None or not hasattr(settings, "business_bot_paused"):
            return
        uid = getattr(peer, "user_id", None)
        if not uid:
            return
        paused = bool(getattr(settings, "business_bot_paused", False))
        await self._apply_top_bar_state(int(uid), paused=paused)

    async def _send_approval_card(self, entry: dict[str, Any]) -> None:
        if not self.bot:
            return
        cid = entry["chat_id"]
        badge = "👤 Private Chat" if entry["chat_type"] == "private" else "👥 Group"
        uname = f" (@{entry['username']})" if entry.get("username") else ""
        text = (
            "🔔 <b>CHATAUTOMATION APPROVAL REQUEST</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"• <b>Type:</b> {badge}\n"
            f"• <b>Name:</b> <b>{html.escape(entry['title'])}</b>{html.escape(uname)}\n"
            f"• <b>Chat ID:</b> <code>{cid}</code>\n\n"
            'Enable ChatAutomation for this chat?'
        )
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✅ Approve & ON", callback_data=f"{PREFIX}appr:{cid}:on"),
                InlineKeyboardButton("⏸️ Approve Paused", callback_data=f"{PREFIX}appr:{cid}:pause"),
            ],
            [InlineKeyboardButton("❌ Reject / Ignore", callback_data=f"{PREFIX}appr:{cid}:reject")],
        ])
        try:
            await self.bot.send_message(chat_id=OWNER_ID, text=text, reply_markup=kb, parse_mode="HTML")
        except Exception:
            pass

    async def _bg_download_media(self, msg, chat_id: int, media_type: str) -> None:
        try:
            fsize = getattr(getattr(msg, "file", None), "size", 0) or 0
            if fsize > 12 * 1024 * 1024:
                return
            ext = {"photo": ".jpg", "voice": ".ogg", "video": ".mp4", "video_note": ".mp4"}.get(media_type, ".bin")
            target_path = MEDIA_CACHE_DIR / f"ub_{chat_id}_{msg.id}{ext}"
            saved = await msg.download_media(file=str(target_path))
            if saved:
                update_cached_media_path("userbot", chat_id, int(msg.id), str(saved))
        except Exception:
            pass

    async def _bg_save_view_once(self, msg, ttl: int, sender_name: str, sender_uname: str, sender_id: int, chat_title: str) -> None:
        if not self.bot:
            return
        try:
            raw_bytes = await msg.download_media(bytes)
            if not raw_bytes:
                return
            is_photo = getattr(msg, "photo", None) is not None
            is_video = getattr(msg, "video", None) is not None or getattr(msg, "video_note", None) is not None
            is_voice = getattr(msg, "voice", None) is not None
            uname_str = f" (@{sender_uname})" if sender_uname else ""
            cap_text = (msg.message or "").strip()
            cap_line = f"\n💬 <b>Caption:</b> {html.escape(cap_text[:400])}" if cap_text else ""
            caption = (
                "👁️ <b>1-TIME VISIBLE MEDIA SAVED!</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"• <b>From:</b> {html.escape(sender_name)}{html.escape(uname_str)} (<code>{sender_id}</code>)\n"
                f"• <b>Chat:</b> {html.escape(chat_title)}\n"
                f"• <b>Self-Destruct Timer:</b> <code>{ttl}s</code>\n"
                f"• <b>Time:</b> {_fmt_time()}"
                f"{cap_line}"
            )
            bio = io.BytesIO(raw_bytes)
            if is_photo:
                bio.name = f"viewonce_{msg.id}.jpg"
                await self.bot.send_photo(chat_id=OWNER_ID, photo=bio, caption=caption, parse_mode="HTML")
            elif is_video:
                bio.name = f"viewonce_{msg.id}.mp4"
                await self.bot.send_video(chat_id=OWNER_ID, video=bio, caption=caption, parse_mode="HTML")
            elif is_voice:
                bio.name = f"viewonce_{msg.id}.ogg"
                await self.bot.send_voice(chat_id=OWNER_ID, voice=bio, caption=caption, parse_mode="HTML")
            else:
                bio.name = f"viewonce_{msg.id}.bin"
                await self.bot.send_document(chat_id=OWNER_ID, document=bio, caption=caption, parse_mode="HTML")
        except Exception as exc:
            logger.warning("View-once save failed: %s", exc)

    async def _handle_incoming(self, event) -> None:
        if not event.is_private and not event.is_group:
            return
        sender = await event.get_sender()
        if not sender or getattr(sender, "bot", False):
            return
        if self.me and sender.id == self.me.id:
            return
        if self.bot and getattr(self.bot, "id", None) == sender.id:
            return

        chat = await event.get_chat()
        chat_id = int(event.chat_id)
        chat_type = "private" if event.is_private else "group"
        sender_name = " ".join(x for x in [getattr(sender, "first_name", ""), getattr(sender, "last_name", "")] if x).strip() or "User"
        sender_uname = getattr(sender, "username", "") or ""
        chat_title = sender_name if chat_type == "private" else (getattr(chat, "title", None) or f"Group {chat_id}")
        cfg = load_config()
        msg = event.message

        # 1. Intercept 1-Time Visible Media in background
        ttl = getattr(getattr(msg, "media", None), "ttl_seconds", None)
        if ttl and cfg.get("save_view_once", True):
            asyncio.create_task(self._bg_save_view_once(msg, int(ttl), sender_name, sender_uname, int(sender.id), chat_title))

        # 2. Register chat
        entry, is_new = upsert_chat_entry(
            chat_id,
            chat_type=chat_type,
            title=chat_title,
            username=sender_uname if chat_type == "private" else (getattr(chat, "username", "") or ""),
            source="userbot",
        )
        if is_new and entry.get("approval") == "pending":
            if not (chat_type == "private" and cfg.get("private_state") == "on"):
                await self._send_approval_card(entry)

        # 3. Cache for Anti-Delete
        msg_text = (event.raw_text or "").strip()
        media_type = ""
        if msg.photo:
            media_type = "photo"
        elif msg.video:
            media_type = "video"
        elif msg.voice:
            media_type = "voice"
        elif msg.video_note:
            media_type = "video_note"
        elif msg.sticker:
            media_type = "sticker"
        elif msg.document:
            media_type = "document"

        cache_message(
            source="userbot",
            chat_id=chat_id,
            msg_id=int(msg.id),
            sender_id=int(sender.id),
            sender_name=sender_name,
            chat_title=chat_title,
            chat_type=chat_type,
            text=msg_text,
            media_type=media_type,
            media_path="",
        )
        if (
            chat_type == "private"
            and cfg.get("anti_delete_private", True)
            and media_type in ("photo", "voice", "video", "video_note")
            and not ttl
        ):
            asyncio.create_task(self._bg_download_media(msg, chat_id, media_type))

        # 4. Auto-Reply & Realistic Slow Timing
        if not msg_text:
            return
        active, _ = is_auto_reply_active(chat_id, chat_type)
        if not active:
            return

        engine = cfg.get("reply_engine", "business_first")
        has_active_biz = any(
            isinstance(v, dict) and v.get("is_enabled") and v.get("can_reply", True)
            for v in (cfg.get("business_connections") or {}).values()
        )
        if chat_type == "private":
            if engine == "business" or (engine == "business_first" and has_active_biz):
                # Telegram Business API exclusively handles private replies so native top [Stop] button ALWAYS stops replies!
                # Also auto-sync to Elisha DM if Business didn't receive this message (meaning top [Stop] was clicked).
                if has_active_biz and entry.get("state") == "on":
                    asyncio.create_task(self._sync_bar_stop_after_msg(chat_id, int(msg.id), chat_title))
                return

        if not mark_message_handled(chat_id, int(msg.id)):
            return

        if chat_type == "group":
            trig = entry.get("trigger", "mention")
            if trig == "mention":
                mentioned = bool(msg.mentioned)
                if not mentioned and self.me and getattr(self.me, "username", None):
                    mentioned = f"@{self.me.username.lower()}" in msg_text.lower()
                owner_name = (cfg.get("owner_name") or "").strip().lower()
                if not mentioned and owner_name and len(owner_name) >= 3:
                    mentioned = owner_name in msg_text.lower()
                if not mentioned:
                    return

        # Queue into strict per-thread Sequential Broker (coalesces rapid bursts & isolates each group user!)
        tkey = make_thread_key(chat_id, chat_type, int(sender.id))
        dmin, dmax = get_delay_bounds(cfg.get("reply_delay_mode", "slow"))
        debounce = 0.25 if dmin < 1.0 else (1.5 if dmin < 5.0 else 2.6)

        async def _process_batch(batch: list[dict[str, Any]]) -> None:
            latest = batch[-1]
            combined_text = "\n".join(x["text"] for x in batch if x["text"]).strip()
            if not combined_text:
                return
            live_cfg = load_config()
            live_entry = get_chat_entry(chat_id) or entry
            still_active, _ = is_auto_reply_active(chat_id, chat_type)
            if not still_active:
                return

            ldmin, ldmax = get_delay_bounds(live_cfg.get("reply_delay_mode", "slow"))
            total_delay = max(0.0, random.uniform(ldmin, ldmax) - debounce)
            pre_seen = min(2.5, total_delay * 0.3) if total_delay >= 2.0 else 0.0
            t0 = time.monotonic()

            if pre_seen > 0.15:
                await asyncio.sleep(pre_seen)

            still_active, _ = is_auto_reply_active(chat_id, chat_type)
            if not still_active:
                return

            if live_cfg.get("auto_read_seen", True):
                asyncio.create_task(self.mark_seen(chat_id, int(latest["msg_id"])))

            if live_cfg.get("typing_action", True):
                async with self.client.action(chat_id, "typing"):
                    reply_text = await generate_owner_reply(
                        chat_id=chat_id,
                        chat_type=chat_type,
                        sender_id=int(latest["sender_id"]),
                        sender_name=latest["sender_name"],
                        sender_username=latest["sender_uname"],
                        incoming_text=combined_text,
                        chat_title=chat_title,
                        custom_note=live_entry.get("custom_note", ""),
                        custom_personality=live_entry.get("custom_personality", ""),
                        gender_override=live_entry.get("gender", "auto") if chat_type == "private" else "auto",
                        thread_key=tkey,
                    )
                    if not reply_text:
                        return
                    rem = total_delay - (time.monotonic() - t0)
                    if rem > 0.1:
                        await asyncio.sleep(rem)
            else:
                reply_text = await generate_owner_reply(
                    chat_id=chat_id,
                    chat_type=chat_type,
                    sender_id=int(latest["sender_id"]),
                    sender_name=latest["sender_name"],
                    sender_username=latest["sender_uname"],
                    incoming_text=combined_text,
                    chat_title=chat_title,
                    custom_note=live_entry.get("custom_note", ""),
                    custom_personality=live_entry.get("custom_personality", ""),
                    gender_override=live_entry.get("gender", "auto") if chat_type == "private" else "auto",
                    thread_key=tkey,
                )
                if not reply_text:
                    return
                rem = total_delay - (time.monotonic() - t0)
                if rem > 0.1:
                    await asyncio.sleep(rem)

            still_active, _ = is_auto_reply_active(chat_id, chat_type)
            if not still_active:
                return

            sent = (
                await latest["event"].reply(reply_text)
                if chat_type == "group"
                else await self.client.send_message(chat_id, reply_text)
            )
            if sent and getattr(sent, "id", None):
                self._sent_ai_ids.add((chat_id, int(sent.id)))
                if len(self._sent_ai_ids) > 500:
                    self._sent_ai_ids.clear()
            append_memory(chat_id, "user", combined_text, sender_name=latest["sender_name"], thread_key=tkey)
            append_memory(chat_id, "assistant", reply_text, thread_key=tkey)

        TURN_BROKER.enqueue(
            tkey,
            {
                "text": msg_text,
                "msg_id": int(msg.id),
                "sender_id": int(sender.id),
                "sender_name": sender_name,
                "sender_uname": sender_uname,
                "event": event,
            },
            _process_batch,
            debounce_sec=debounce,
        )

    async def _handle_outgoing(self, event) -> None:
        chat_id = int(event.chat_id)
        mid = int(event.message.id)
        if (chat_id, mid) in self._sent_ai_ids:
            return

        raw_orig = (event.raw_text or "").strip()
        raw = raw_orig.lower()

        # ==================================================================
        # ELISHA_PROFILE_CLONER_V122: Silent `.copy` & `.restore`/`. restore`
        # Works in ANY group or DM via Userbot — ZERO bot name, works even if ELISHA isn't in that group!
        # ==================================================================
        import re as _pc_re
        _m_copy = _pc_re.fullmatch(r"\.\s*copy(?:\s+(.+))?", raw_orig, flags=_pc_re.IGNORECASE)
        _m_restore = _pc_re.fullmatch(r"\.\s*restore", raw_orig, flags=_pc_re.IGNORECASE)

        if _m_copy or _m_restore:
            from app.services.profile_clone_pro import (
                clone_target_profile,
                load_clone_state,
                restore_original_profile,
            )

            pc_st = load_clone_state()
            if not pc_st.get("enabled", True):
                return  # Feature OFF in DM -> ignore completely!

            # 1. Silently delete command in group/chat immediately (zero trace, zero bot name!)
            if pc_st.get("delete_cmd", True):
                try:
                    await event.delete()
                except Exception:
                    pass

            if _m_restore:
                ok_r, msg_r, prev_c = await restore_original_profile(self.client)
                if self.bot and pc_st.get("dm_notify", True):
                    orig_bk = load_clone_state().get("original_backup") or {}
                    oname = " ".join(x for x in (orig_bk.get("first_name", ""), orig_bk.get("last_name", "")) if x).strip() or "Original"
                    prev_nm = (prev_c or {}).get("full_name") or "Previous Clone"
                    dm_txt = (
                        (
                            "♻️ <b>PROFILE RESTORED TO ORIGINAL</b>\n"
                            "━━━━━━━━━━━━━━━━━━\n"
                            f"• <b>Active Name:</b> <code>{html.escape(oname)}</code>\n"
                            f"• <b>Active Bio:</b> <code>{html.escape((orig_bk.get('bio') or '—')[:120])}</code>\n"
                            f"• <b>Cleared Clone:</b> {html.escape(prev_nm)}\n"
                            "• <b>Photo:</b> Exact original restored ✅"
                        )
                        if ok_r
                        else f"⚠️ <b>Profile Restore Failed:</b> <code>{html.escape(msg_r)}</code>"
                    )
                    kb_r = InlineKeyboardMarkup([[
                        InlineKeyboardButton("🎭 Open Profile Cloner", callback_data=f"{PREFIX}cln_home"),
                    ]])
                    try:
                        await self.bot.send_message(chat_id=OWNER_ID, text=dm_txt, parse_mode="HTML", reply_markup=kb_r)
                    except Exception:
                        pass
                return

            # `.copy` -> resolve target from replied message OR explicit argument (`@username` / `user_id`)
            arg_target = (_m_copy.group(1) or "").strip() if _m_copy else ""
            target_ref = None
            if event.is_reply:
                try:
                    rep_msg = await event.get_reply_message()
                    if rep_msg is not None:
                        target_ref = await rep_msg.get_sender()
                        if target_ref is None and getattr(rep_msg, "sender_id", None):
                            target_ref = int(rep_msg.sender_id)
                except Exception:
                    target_ref = None
            elif arg_target:
                target_ref = int(arg_target) if arg_target.lstrip("-").isdigit() else arg_target.lstrip("@")

            if target_ref is None:
                if self.bot and pc_st.get("dm_notify", True):
                    try:
                        await self.bot.send_message(
                            chat_id=OWNER_ID,
                            text="ℹ️ <b>.copy tip:</b> Reply to someone's message and send <code>.copy</code> (or <code>.copy @username</code>).",
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
                return

            cls_low = type(target_ref).__name__.lower()
            if cls_low in ("channel", "chat"):
                if self.bot and pc_st.get("dm_notify", True):
                    try:
                        await self.bot.send_message(
                            chat_id=OWNER_ID,
                            text="⚠️ Cannot copy a channel/anonymous group post — reply to a user's message.",
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
                return

            chat_obj = None
            try:
                chat_obj = await event.get_chat()
            except Exception:
                pass
            chat_title = (
                " ".join(x for x in [getattr(chat_obj, "first_name", ""), getattr(chat_obj, "last_name", "")] if x).strip()
                if event.is_private
                else (getattr(chat_obj, "title", None) or f"Group {chat_id}")
            ) or f"Chat {chat_id}"

            ok_c, msg_c, rec = await clone_target_profile(
                self.client,
                target_ref,
                chat_id=chat_id,
                chat_title=chat_title,
                source="group_reply" if event.is_reply else "arg",
            )
            if self.bot and pc_st.get("dm_notify", True):
                if ok_c and rec:
                    un_s = f" (@{html.escape(rec['username'])})" if rec.get("username") else ""
                    p_lbl = "✅ Copied" if rec.get("photo_copied") else f"ℹ️ {rec.get('photo_note', 'skipped')}"
                    dm_txt = (
                        "🎭 <b>PROFILE COPIED SUCCESSFULLY</b>\n"
                        "━━━━━━━━━━━━━━━━━━\n"
                        f"• <b>Copied User:</b> <a href=\"tg://user?id={rec['user_id']}\">{html.escape(rec['full_name'])}</a>{un_s}\n"
                        f"• <b>User ID:</b> <code>{rec['user_id']}</code>\n"
                        f"• <b>Bio:</b> <code>{html.escape((rec.get('bio') or '—')[:120])}</code>\n"
                        f"• <b>Photo:</b> {html.escape(p_lbl)}\n"
                        f"• <b>From Chat:</b> {html.escape(rec['chat_title'])}\n"
                        f"• <b>Total Cloned So Far:</b> <code>{load_clone_state().get('total_clones', 0)}</code>\n\n"
                        "<i>Type <code>.restore</code> in any chat OR tap Restore below anytime!</i>"
                    )
                    kb_c = InlineKeyboardMarkup([
                        [InlineKeyboardButton("♻️ Restore Original Now", callback_data=f"{PREFIX}cln_restore")],
                        [
                            InlineKeyboardButton("📋 Total List", callback_data=f"{PREFIX}cln_list:0"),
                            InlineKeyboardButton("🎭 Cloner Panel", callback_data=f"{PREFIX}cln_home"),
                        ],
                    ])
                else:
                    dm_txt = f"⚠️ <b>Profile Copy Failed:</b> <code>{html.escape(msg_c)}</code>"
                    kb_c = InlineKeyboardMarkup([[InlineKeyboardButton("🎭 Cloner Panel", callback_data=f"{PREFIX}cln_home")]])
                try:
                    await self.bot.send_message(chat_id=OWNER_ID, text=dm_txt, parse_mode="HTML", reply_markup=kb_c)
                except Exception:
                    pass
            return

        # ==================================================================
        # ELISHA_CA_GROUP_PURGE_V123: `/delete all`, `/delete 1d / 2d / 3d`, `/delete stop`
        # Works silently in ANY group or topic via Owner's Telethon Userbot (zero bot name!)
        # ==================================================================
        if not event.is_private and raw_orig[:1] in ("/", "."):
            from app.services.chatautomation_purge_pro import (
                _extract_topic_id as _prg_topic_id,
                load_purge_state as _load_prg_st,
                parse_purge_command as _parse_prg_cmd,
                run_group_purge as _run_prg_job,
                stop_purge_job as _stop_prg_job,
            )

            _prg_plan = _parse_prg_cmd(raw_orig)
            if _prg_plan is not None:
                _prg_st = _load_prg_st()
                if not _prg_st.get("enabled", True):
                    return  # Purge disabled from DM -> ignore completely!

                # Silently delete command message in group immediately (zero trace!)
                if _prg_st.get("delete_cmd", True):
                    try:
                        await event.delete()
                    except Exception:
                        pass

                if _prg_plan["kind"] == "stop":
                    stopped = _stop_prg_job(chat_id)
                    if self.bot and _prg_st.get("dm_notify", True):
                        try:
                            await self.bot.send_message(
                                chat_id=OWNER_ID,
                                text=(
                                    f"🛑 <b>Purge stop requested</b> for chat <code>{chat_id}</code>."
                                    if stopped
                                    else f"ℹ️ No active purge was running in chat <code>{chat_id}</code>."
                                ),
                                parse_mode="HTML",
                            )
                        except Exception:
                            pass
                    return

                rep_from_id = None
                if _prg_plan["kind"] == "reply_from":
                    if not event.is_reply:
                        if self.bot and _prg_st.get("dm_notify", True):
                            try:
                                await self.bot.send_message(
                                    chat_id=OWNER_ID,
                                    text=(
                                        "ℹ️ <b>/delete usage in any group:</b>\n"
                                        "• <code>/delete all</code> — Delete all messages\n"
                                        "• <code>/delete 1d</code> / <code>2d</code> / <code>3d</code> — Last 1/2/3 days\n"
                                        "• <code>/delete old 3d</code> — Older than 3 days\n"
                                        "• <code>/delete 50</code> — Last 50 messages\n"
                                        "• Reply + <code>/delete</code> — From replied message to now\n"
                                        "• <code>/delete stop</code> — Stop active purge"
                                    ),
                                    parse_mode="HTML",
                                )
                            except Exception:
                                pass
                        return
                    try:
                        rm_obj = await event.get_reply_message()
                        rep_from_id = int(rm_obj.id) if rm_obj and getattr(rm_obj, "id", None) else None
                    except Exception:
                        rep_from_id = None

                chat_obj_p = None
                try:
                    chat_obj_p = await event.get_chat()
                except Exception:
                    pass
                ctitle_p = (getattr(chat_obj_p, "title", None) or f"Group {chat_id}")[:80]
                tid_p = _prg_topic_id(event.message)

                asyncio.create_task(
                    _run_prg_job(
                        self.client,
                        self.bot,
                        chat_id=chat_id,
                        chat_title=ctitle_p,
                        plan=_prg_plan,
                        topic_id=tid_p,
                        reply_from_msg_id=rep_from_id,
                        cmd_msg_id=mid,
                    ),
                    name=f"ca-purge-{chat_id}",
                )
                return

        # Silent In-Chat Commands: .on / .off / .pause / .resume / .ca / .male / .female / .auto / .vibe <text>
        is_vibe_cmd = raw.startswith(".vibe ") or raw == ".vibe"
        if raw in (".on", ".off", ".pause", ".resume", ".ca", ".auto", ".male", ".female") or is_vibe_cmd:
            try:
                await event.delete()
            except Exception:
                pass
            chat = await event.get_chat()
            ctype = "private" if event.is_private else "group"
            title = (
                " ".join(x for x in [getattr(chat, "first_name", ""), getattr(chat, "last_name", "")] if x).strip()
                if ctype == "private"
                else (getattr(chat, "title", None) or f"Group {chat_id}")
            ) or f"Chat {chat_id}"
            uname = getattr(chat, "username", "") or ""
            upsert_chat_entry(chat_id, chat_type=ctype, title=title, username=uname, source="userbot", auto_approve=True)

            if raw in (".on", ".resume"):
                update_chat_entry(chat_id, approval="approved", state="on", paused_until=0.0, stopped_by_bar=False)
                if ctype == "private":
                    asyncio.create_task(self.sync_top_bar(chat_id, paused=False))
                status_msg = f"🟢 <b>ChatAutomation ON</b> for <b>{html.escape(title)}</b>"
            elif raw == ".pause":
                update_chat_entry(chat_id, approval="approved", state="paused", paused_until=0.0, stopped_by_bar=False)
                if ctype == "private":
                    asyncio.create_task(self.sync_top_bar(chat_id, paused=True))
                status_msg = f"⏸️ <b>ChatAutomation PAUSED</b> for <b>{html.escape(title)}</b>"
            elif raw == ".off":
                update_chat_entry(chat_id, state="off", paused_until=0.0, stopped_by_bar=False)
                if ctype == "private":
                    asyncio.create_task(self.sync_top_bar(chat_id, paused=True))
                status_msg = f"🔴 <b>ChatAutomation OFF</b> for <b>{html.escape(title)}</b>"
            elif raw in (".male", ".female", ".auto"):
                gval = raw[1:]
                update_chat_entry(chat_id, gender=gval)
                status_msg = f"⚧ <b>Gender set to {gval.upper()}</b> for <b>{html.escape(title)}</b>"
            elif is_vibe_cmd:
                vtxt = raw_orig[5:].strip()
                val = "" if vtxt.lower() in ("", "clear", "reset", "default") else vtxt[:600]
                update_chat_entry(chat_id, custom_personality=val)
                status_msg = (
                    f"🎭 <b>Personal Vibe updated</b> for <b>{html.escape(title)}</b>\n<blockquote>{html.escape(val)}</blockquote>"
                    if val
                    else f"🔄 <b>Personal Vibe reset to Global</b> for <b>{html.escape(title)}</b>"
                )
            else:
                ent = get_chat_entry(chat_id) or {}
                status_msg = f"⚙️ <b>{html.escape(title)}</b> — Status: <code>{str(ent.get('state', 'off')).upper()}</code> · Gender: <code>{str(ent.get('gender', 'auto')).upper()}</code>"

            if self.bot:
                kb = InlineKeyboardMarkup([[
                    InlineKeyboardButton("🟢 ON", callback_data=f"{PREFIX}cstate:{chat_id}:on:{ctype}:0"),
                    InlineKeyboardButton("⏸️ Pause", callback_data=f"{PREFIX}cstate:{chat_id}:paused:{ctype}:0"),
                    InlineKeyboardButton("🔴 OFF", callback_data=f"{PREFIX}cstate:{chat_id}:off:{ctype}:0"),
                ]])
                try:
                    await self.bot.send_message(chat_id=OWNER_ID, text=status_msg, reply_markup=kb, parse_mode="HTML")
                except Exception:
                    pass
            return

        if not event.is_private:
            return
        cfg = load_config()
        if not cfg.get("auto_pause_on_owner_reply", True):
            return
        entry = get_chat_entry(chat_id)
        if not entry or entry.get("approval") != "approved" or entry.get("state") != "on":
            return
        mins = max(1, int(cfg.get("auto_pause_minutes", 15)))
        update_chat_entry(chat_id, paused_until=time.time() + mins * 60)
        if event.raw_text:
            append_memory(chat_id, "assistant", event.raw_text.strip(), thread_key=make_thread_key(chat_id, "private"))

    async def _handle_deleted(self, event) -> None:
        if not self.bot:
            return
        cfg = load_config()
        cid = int(event.chat_id) if event.chat_id else None
        rows = pop_cached_messages("userbot", list(event.deleted_ids or []), chat_id=cid)
        for row in rows:
            ctype = row.get("chat_type", "private")
            entry = get_chat_entry(int(row["chat_id"]))
            if ctype == "private":
                if not cfg.get("anti_delete_private", True):
                    continue
                if entry and not entry.get("anti_delete", True):
                    continue
            else:
                if not cfg.get("anti_delete_group", False):
                    continue
                if entry and not entry.get("anti_delete", False):
                    continue

            text_body = (row.get("text") or "").strip()
            mtype = row.get("media_type") or ""
            mpath = row.get("media_path") or ""
            header = (
                "🗑️ <b>DELETED MESSAGE CAUGHT!</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"• <b>From:</b> {html.escape(row.get('sender_name') or 'Unknown')} (<code>{row.get('sender_id') or 0}</code>)\n"
                f"• <b>Chat:</b> {html.escape(row.get('chat_title') or 'Private')} ({ctype.upper()})\n"
                f"• <b>Sent At:</b> {_fmt_time(row.get('created_at'))}\n"
            )
            if mtype:
                header += f"• <b>Media Type:</b> <code>{html.escape(mtype)}</code>\n"
            if text_body:
                header += f"\n💬 <b>Deleted Message:</b>\n<blockquote>{html.escape(text_body[:3200])}</blockquote>"
            else:
                header += "\n<i>(No text content)</i>"

            try:
                if mpath and os.path.exists(mpath):
                    with open(mpath, "rb") as fh:
                        if mtype == "photo":
                            await self.bot.send_photo(chat_id=OWNER_ID, photo=fh, caption=header[:1024], parse_mode="HTML")
                        elif mtype in ("video", "video_note"):
                            await self.bot.send_video(chat_id=OWNER_ID, video=fh, caption=header[:1024], parse_mode="HTML")
                        elif mtype == "voice":
                            await self.bot.send_voice(chat_id=OWNER_ID, voice=fh, caption=header[:1024], parse_mode="HTML")
                        else:
                            await self.bot.send_document(chat_id=OWNER_ID, document=fh, caption=header[:1024], parse_mode="HTML")
                    try:
                        os.remove(mpath)
                    except Exception:
                        pass
                else:
                    await self.bot.send_message(chat_id=OWNER_ID, text=header[:4096], parse_mode="HTML")
            except Exception as exc:
                logger.warning("Failed sending deleted alert: %s", exc)

    async def _handle_edited(self, event) -> None:
        if not event.is_private or not self.bot:
            return
        cfg = load_config()
        if not cfg.get("log_edited_private", False):
            return
        chat_id = int(event.chat_id)
        mid = int(event.message.id)
        new_txt = (event.raw_text or "").strip()
        old = get_cached_message("userbot", chat_id, mid)
        if not old:
            return
        old_txt = (old.get("text") or "").strip()
        if not old_txt or old_txt == new_txt:
            return
        cache_message(
            source="userbot",
            chat_id=chat_id,
            msg_id=mid,
            sender_id=int(old.get("sender_id") or 0),
            sender_name=old.get("sender_name") or "User",
            chat_title=old.get("chat_title") or "Private",
            chat_type="private",
            text=new_txt,
            media_type=old.get("media_type") or "",
            media_path=old.get("media_path") or "",
        )
        alert = (
            "✏️ <b>MESSAGE EDITED (PRIVATE DM)</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"• <b>From:</b> {html.escape(old.get('sender_name') or 'User')}\n"
            f"• <b>Before:</b>\n<blockquote>{html.escape(old_txt[:1500])}</blockquote>\n"
            f"• <b>After:</b>\n<blockquote>{html.escape(new_txt[:1500])}</blockquote>"
        )
        try:
            await self.bot.send_message(chat_id=OWNER_ID, text=alert, parse_mode="HTML")
        except Exception:
            pass


USERBOT_BRIDGE = ChatAutomationUserbot()


async def start_chatautomation_bridge(application) -> None:
    try:
        await USERBOT_BRIDGE.start_if_configured(application.bot)
    except Exception as exc:
        logger.warning("ChatAutomation bridge auto-start skipped: %s", exc)
