"""Separate MTProto transports for ELISHA rebranding.

- Personal user session: reads/downloads source media that the user uploaded
  into ELISHA's private bot chat.
- Bot-authenticated session: uploads/sends the processed file, so the visible
  sender remains ELISHA BOT.

The personal session is shared with app.services.telethon_resolver; never open
its SQLite session file a second time in this module.
"""
import logging
import os

from telethon import TelegramClient
from telethon.network.connection.tcpobfuscated import ConnectionTcpObfuscated

from app.rebrand import config
from app.services.telethon_resolver import _get_client

logger = logging.getLogger(__name__)
_BOT_SESSION_PATH = os.path.join(config.BASE_DIR, "data", "elisha_correct_sender_test")


async def start_mtproto_client(app) -> None:
    """Start the bot sender client and the existing personal downloader."""
    app.bot_data["mtproto_client"] = None
    app.bot_data["personal_mtproto_client"] = None
    # ELISHA_RENDER_MTPROTO_GATE_V72: save ~55MB idle RAM on 512MB Render unless explicitly enabled
    if (os.environ.get("ELISHA_RENDER_MANAGED") == "1" or os.environ.get("RENDER")) and os.environ.get("ENABLE_REBRAND_MTPROTO_ON_RENDER", "0") != "1":
        logger.info("Render 512MB mode: skipped eager Rebrand MTProto boot clients (~55MB RAM saved).")
        return

    # 1) Bot-authenticated MTProto client: used ONLY for final uploads/sends.
    if config.TELEGRAM_API_ID and config.TELEGRAM_API_HASH and config.BOT_TOKEN:
        os.makedirs(os.path.dirname(_BOT_SESSION_PATH), exist_ok=True)
        transports = (("obfuscated", ConnectionTcpObfuscated), ("default", None))
        last_error = None
        for label, connection_type in transports:
            kwargs = {
                "timeout": 20,
                "connection_retries": 3,
                "retry_delay": 2,
                "auto_reconnect": True,
            }
            if connection_type is not None:
                kwargs["connection"] = connection_type
            client = TelegramClient(
                _BOT_SESSION_PATH,
                config.TELEGRAM_API_ID,
                config.TELEGRAM_API_HASH,
                **kwargs,
            )
            try:
                await client.start(bot_token=config.BOT_TOKEN)
                me = await client.get_me()
                if not getattr(me, "bot", False):
                    raise RuntimeError("MTProto sender session is not a bot account")
                app.bot_data["mtproto_client"] = client
                logger.info(
                    "ELISHA bot MTProto sender connected (bot_id=%s, transport=%s).",
                    me.id, label,
                )
                break
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "Bot MTProto startup (%s) failed: %s: %s",
                    label, type(exc).__name__, exc,
                )
                try:
                    await client.disconnect()
                except Exception:
                    logger.debug("Failed bot-client cleanup", exc_info=True)
        if app.bot_data["mtproto_client"] is None:
            logger.error(
                "ELISHA bot MTProto sender unavailable; large-file final sends "
                "cannot be guaranteed to use the bot identity. Last error: %r",
                last_error,
            )
    else:
        logger.error(
            "TELEGRAM_API_ID/HASH or BOT_TOKEN missing; bot MTProto sender unavailable."
        )

    # 2) Existing authorized personal user session: download/read only.
    try:
        personal = _get_client()
        if personal is None:
            raise RuntimeError(
                "Personal session config missing (TG_API_ID/TG_API_HASH in .env.rebranding)."
            )
        if not personal.is_connected():
            await personal.connect()
        if not await personal.is_user_authorized():
            raise RuntimeError("Personal Telegram session is not authorized.")
        me = await personal.get_me()
        if getattr(me, "bot", False):
            raise RuntimeError("Configured personal downloader session is a bot, not a user.")
        app.bot_data["personal_mtproto_client"] = personal
        logger.info(
            "Personal Telegram MTProto downloader connected (user_id=%s). "
            "This client is download-only; it will not send destination messages.",
            me.id,
        )
    except Exception:
        logger.exception("Personal MTProto downloader unavailable.")
        app.bot_data["personal_mtproto_client"] = None


async def stop_mtproto_client(app) -> None:
    """Disconnect the bot sender; the shared personal resolver owns its client."""
    client = app.bot_data.get("mtproto_client")
    if client is not None:
        try:
            await client.disconnect()
            logger.info("ELISHA bot MTProto sender disconnected cleanly.")
        except Exception:
            logger.warning("Bot MTProto disconnect failed.", exc_info=True)
    app.bot_data["mtproto_client"] = None
    app.bot_data["personal_mtproto_client"] = None


def get_mtproto_client(context):
    """Return bot-authenticated client for final upload/send operations."""
    return context.bot_data.get("mtproto_client")


def get_personal_mtproto_client(context):
    """Return personal user session for source message lookup/download only."""
    return context.bot_data.get("personal_mtproto_client")
