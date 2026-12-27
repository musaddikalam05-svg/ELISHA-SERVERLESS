import os
from pathlib import Path

from dotenv import load_dotenv
from telethon import TelegramClient

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(dotenv_path=PROJECT_ROOT / ".env.rebranding")

_client = None


def _get_client():
    global _client

    if _client is None:
        api_id = os.getenv("TG_API_ID")
        api_hash = os.getenv("TG_API_HASH")
        session_name = os.getenv(
            "TG_SESSION_NAME",
            "elisha_moderation",
        )

        if not api_id or not api_hash:
            return None

        try:
            api_id = int(api_id)
        except ValueError:
            return None

        session_path = str(
            Path(__file__).resolve().parents[2] / session_name
        )

        _client = TelegramClient(
            session_path,
            api_id,
            api_hash,
        )

    return _client


async def resolve_telegram_username(username: str, *, allow_bots: bool = False):
    """
    Resolve a Telegram @username using the dedicated
    Elisha Telethon user session.

    Returns a Telethon User-like entity or None.
    Set allow_bots=True (e.g. from /chup) to also resolve Bot entities.
    Never raises lookup errors to the moderation handler.
    """
    username = username.lstrip("@").strip()

    if not username:
        return None

    client = _get_client()

    if client is None:
        return None

    try:
        if not client.is_connected():
            await client.connect()

        if not await client.is_user_authorized():
            return None

        entity = await client.get_entity(username)

        # Only accept user/bot entities (skip channels/groups without user attributes).
        if not hasattr(entity, "id"):
            return None

        if getattr(entity, "bot", False) and not allow_bots:
            return None

        # Reject channels/megagroups when expecting a User/Bot
        cls_name = type(entity).__name__.lower()
        if cls_name in ("channel", "chat"):
            return None

        return entity

    except Exception as exc:
        print(
            "⚠️ TELETHON USERNAME LOOKUP FAILED:",
            username,
            repr(exc),
        )
        return None


async def resolve_telegram_entity_by_id(entity_id: int, *, allow_bots: bool = True):
    """Resolve a numeric Telegram user/bot ID via the authorized Telethon session."""
    client = _get_client()
    if client is None:
        return None
    try:
        if not client.is_connected():
            await client.connect()
        if not await client.is_user_authorized():
            return None
        entity = await client.get_entity(int(entity_id))
        if not hasattr(entity, "id"):
            return None
        if getattr(entity, "bot", False) and not allow_bots:
            return None
        cls_name = type(entity).__name__.lower()
        if cls_name in ("channel", "chat"):
            return None
        return entity
    except Exception:
        return None


async def get_message_sender_id(chat_id: int, message_id: int):
    """Return message sender ID via the authorized Telethon session."""
    client = _get_client()
    if client is None:
        return None
    try:
        if not client.is_connected():
            await client.connect()
        if not await client.is_user_authorized():
            return None
        message = await client.get_messages(chat_id, ids=message_id)
        return getattr(message, "sender_id", None) if message else None
    except Exception as exc:
        print("REACTION LOCK: sender verification failed:", repr(exc), flush=True)
        return None


async def close_telethon_client():
    """Disconnect Telethon before the asyncio event loop closes."""
    client = _client
    if client is None or not client.is_connected():
        return

    await client.disconnect()
    print("Telethon client disconnected cleanly.", flush=True)


_STANDARD_POSITIVE_REACTIONS: tuple[str, ...] = (
    "👍", "❤️", "🔥", "🥰", "👏", "😁", "🎉", "🤩", "🙏", "👌",
    "🕊", "😍", "🐳", "❤️‍🔥", "🌭", "💯", "🤣", "⚡️", "🏆", "🍓",
    "🍾", "💋", "😈", "😴", "😭", "🤓", "👻", "👨‍💻", "👀", "🎃",
    "🙈", "😇", "😨", "🤝", "✍️", "🤗", "🫡", "🎅", "🎄", "☃️",
    "💅", "🤪", "🗿", "🆒", "💘", "🙉", "🦄", "😘", "💊", "🙊",
    "😎", "👾", "🤷‍♂️", "🤷", "🤷‍♀️", "😡", "🤔", "🤯", "😱", "🤬",
    "😢", "🤮", "💩", "🤡", "🥱", "🥴", "💔", "🤨", "😐", "🍌",
    "🖕", "👎",
)


def _serialize_available_reactions(avail) -> dict:
    if avail is None:
        return {"kind": "all", "allow_custom": True}
    cls = type(avail).__name__
    if cls == "ChatReactionsNone":
        return {"kind": "none"}
    if cls == "ChatReactionsAll":
        return {"kind": "all", "allow_custom": bool(getattr(avail, "allow_custom", True))}
    if cls == "ChatReactionsSome":
        items = []
        for r in (getattr(avail, "reactions", None) or []):
            rcls = type(r).__name__
            if rcls == "ReactionEmoji":
                items.append({"type": "emoji", "emoticon": str(getattr(r, "emoticon", ""))})
            elif rcls == "ReactionCustomEmoji":
                items.append({"type": "custom", "document_id": int(getattr(r, "document_id", 0))})
        return {"kind": "some", "reactions": items}
    return {"kind": "all", "allow_custom": True}


def _deserialize_available_reactions(data: dict | None):
    from telethon.tl.types import (
        ChatReactionsAll,
        ChatReactionsNone,
        ChatReactionsSome,
        ReactionCustomEmoji,
        ReactionEmoji,
    )
    if not isinstance(data, dict):
        return ChatReactionsAll(allow_custom=True)
    kind = str(data.get("kind") or "all").lower()
    if kind == "none":
        return ChatReactionsNone()
    if kind == "some":
        out = []
        for item in (data.get("reactions") or []):
            if not isinstance(item, dict):
                continue
            if item.get("type") == "emoji" and item.get("emoticon"):
                out.append(ReactionEmoji(emoticon=str(item["emoticon"])))
            elif item.get("type") == "custom" and item.get("document_id"):
                out.append(ReactionCustomEmoji(document_id=int(item["document_id"])))
        if out:
            return ChatReactionsSome(reactions=out)
    return ChatReactionsAll(allow_custom=bool(data.get("allow_custom", True)))


async def set_chat_native_reactions_lock(
    chat_id: int,
    *,
    mode: str = "lock_all",
    blocked_emojis: list[str] | None = None,
    restore_saved: dict | None = None,
) -> tuple[bool, str, dict | None]:
    """Apply or restore Telegram-native group reactions via authorized Telethon userbot."""
    client = _get_client()
    if client is None:
        return False, "Telethon session not configured (Bot Live Guard active)", None

    try:
        if not client.is_connected():
            await client.connect()
        if not await client.is_user_authorized():
            return False, "Telethon session unauthorized (Bot Live Guard active)", None

        from telethon.tl.functions.channels import GetFullChannelRequest
        from telethon.tl.functions.messages import SetChatAvailableReactionsRequest
        from telethon.tl.types import (
            ChatReactionsNone,
            ChatReactionsSome,
            ReactionEmoji,
        )

        peer = await client.get_input_entity(int(chat_id))
        prev_saved: dict | None = None
        if mode in ("lock_all", "filter_selected"):
            try:
                full = await client(GetFullChannelRequest(channel=peer))
                prev_saved = _serialize_available_reactions(
                    getattr(getattr(full, "full_chat", None), "available_reactions", None)
                )
            except Exception:
                prev_saved = None

        if mode == "lock_all":
            target_avail = ChatReactionsNone()
            note = "Native Telegram Hard-Lock applied (picker disabled)"
        elif mode == "filter_selected":
            blocked_set = {str(e).strip().replace("\ufe0f", "") for e in (blocked_emojis or []) if str(e).strip()}
            allowed = [
                ReactionEmoji(emoticon=e)
                for e in _STANDARD_POSITIVE_REACTIONS
                if e.replace("\ufe0f", "") not in blocked_set
            ]
            target_avail = ChatReactionsSome(reactions=allowed) if allowed else ChatReactionsNone()
            note = f"Native Telegram Picker synced ({len(blocked_set)} blocked emojis hidden)"
        else:
            target_avail = _deserialize_available_reactions(restore_saved)
            note = "Native Telegram reactions restored"

        await client(
            SetChatAvailableReactionsRequest(
                peer=peer,
                available_reactions=target_avail,
            )
        )
        return True, note, prev_saved
    except Exception as exc:
        err_name = type(exc).__name__
        return False, f"Native lock skipped ({err_name}) — Bot Live Guard active", None


# ==============================================================================
# ELISHA_TELETHON_BOT_DEMOTE_V120: Ultra-Fast Admin-Bot Demotion (Owner Session)
# ==============================================================================
import asyncio as _tr_asyncio

_TR_CONNECT_LOCK: _tr_asyncio.Lock | None = None
_TR_SELF_ID: int | None = None


def _get_tr_connect_lock() -> _tr_asyncio.Lock:
    global _TR_CONNECT_LOCK
    if _TR_CONNECT_LOCK is None:
        _TR_CONNECT_LOCK = _tr_asyncio.Lock()
    return _TR_CONNECT_LOCK


async def _ensure_authorized_client():
    """Return a connected, authorized Telethon client (safe for concurrent calls)."""
    global _TR_SELF_ID
    client = _get_client()
    if client is None:
        return None, "telethon_not_configured"
    async with _get_tr_connect_lock():
        if not client.is_connected():
            await client.connect()
        if not await client.is_user_authorized():
            return None, "telethon_not_authorized"
        if _TR_SELF_ID is None:
            try:
                me = await client.get_me()
                if me is not None and getattr(me, "id", None):
                    _TR_SELF_ID = int(me.id)
            except Exception:
                pass
    return client, "ok"


def get_telethon_owner_id_cached() -> int | None:
    return _TR_SELF_ID


async def _resolve_chat_input_peer(client, chat_id: int):
    cid = int(chat_id)
    try:
        return await client.get_input_entity(cid)
    except Exception:
        pass
    # Warm dialogs cache once if Telethon hasn't cached this group's access_hash yet
    try:
        await client.get_dialogs(limit=60)
        return await client.get_input_entity(cid)
    except Exception:
        return None


async def _resolve_bot_input_peer(client, chat_peer, bot_id: int, bot_username: str | None = None):
    bid = int(bot_id)
    # 1. Fast local cache lookup by numeric ID
    try:
        return await client.get_input_entity(bid)
    except Exception:
        pass

    # 2. Resolve by @username (always works for Telegram bots even if never seen before!)
    clean_un = str(bot_username or "").strip().lstrip("@")
    if clean_un:
        try:
            ent = await client.get_input_entity(clean_un)
            if ent is not None:
                return ent
        except Exception:
            pass

    # 3. Last-resort fallback: scan group admins list via Telethon to grab exact InputUser + access_hash!
    if chat_peer is not None:
        try:
            from telethon.tl.functions.channels import GetParticipantsRequest
            from telethon.tl.types import ChannelParticipantsAdmins, InputPeerUser

            res = await client(
                GetParticipantsRequest(
                    channel=chat_peer,
                    filter=ChannelParticipantsAdmins(),
                    offset=0,
                    limit=100,
                    hash=0,
                )
            )
            for u in (getattr(res, "users", None) or []):
                if int(getattr(u, "id", 0) or 0) == bid and getattr(u, "access_hash", None) is not None:
                    return InputPeerUser(user_id=bid, access_hash=int(u.access_hash))
        except Exception:
            pass
    return None


async def demote_bot_via_telethon(
    chat_id: int,
    bot_id: int,
    *,
    bot_username: str | None = None,
) -> tuple[bool, str]:
    """Strip ALL admin rights from `bot_id` in `chat_id` using Musaddik's authorized Telethon session.

    Works even when another admin added the bot directly as an Admin (which Telegram Bot API forbids
    ELISHA from demoting or banning directly).
    Returns `(demoted_ok: bool, detail: str)`.
    """
    try:
        client, status = await _ensure_authorized_client()
        if client is None:
            return False, status

        cid = int(chat_id)
        bid = int(bot_id)
        if _TR_SELF_ID is not None and bid == _TR_SELF_ID:
            return False, "cannot_demote_self"

        chat_peer = await _resolve_chat_input_peer(client, cid)
        if chat_peer is None:
            return False, f"chat_entity_not_found:{cid}"

        bot_peer = await _resolve_bot_input_peer(client, chat_peer, bid, bot_username=bot_username)
        if bot_peer is None:
            return False, f"bot_entity_not_found:{bid}"

        # Supergroup / Megagroup (-100...)
        if str(cid).startswith("-100"):
            from telethon.tl.functions.channels import EditAdminRequest
            from telethon.tl.types import ChatAdminRights

            await client(
                EditAdminRequest(
                    channel=chat_peer,
                    user_id=bot_peer,
                    admin_rights=ChatAdminRights(),
                    rank="",
                )
            )
            return True, "demoted_supergroup"

        # Legacy Basic Group (-...)
        from telethon.tl.functions.messages import EditChatAdminRequest

        await client(
            EditChatAdminRequest(
                chat_id=abs(cid),
                user_id=bot_peer,
                is_admin=False,
            )
        )
        return True, "demoted_basic_group"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


async def kick_bot_via_telethon(
    chat_id: int,
    bot_id: int,
    *,
    bot_username: str | None = None,
) -> tuple[bool, str]:
    """Fallback removal via Telethon if ELISHA Bot API cannot kick after demotion."""
    try:
        client, status = await _ensure_authorized_client()
        if client is None:
            return False, status

        cid = int(chat_id)
        bid = int(bot_id)
        if _TR_SELF_ID is not None and bid == _TR_SELF_ID:
            return False, "cannot_kick_self"

        chat_peer = await _resolve_chat_input_peer(client, cid)
        if chat_peer is None:
            return False, f"chat_entity_not_found:{cid}"
        bot_peer = await _resolve_bot_input_peer(client, chat_peer, bid, bot_username=bot_username)
        if bot_peer is None:
            return False, f"bot_entity_not_found:{bid}"

        await client.kick_participant(chat_peer, bot_peer)
        return True, "kicked_via_telethon"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


async def neutralize_rogue_admin_via_telethon(
    chat_id: int,
    admin_id: int,
    *,
    admin_username: str | None = None,
    mode: str = "strip_add_admins",
) -> tuple[bool, str]:
    """Auto-countermeasure via Owner's Telethon session when a promoted admin adds an
    unauthorized Admin-Bot that Telethon cannot directly demote (ChatAdminRequiredError).

    Modes:
      - "strip_add_admins" (default): Keeps the admin's other rights but immediately sets
        `add_admins=False` so they can NEVER promote or add another admin-bot. Falls back to
        full demotion if current rights cannot be read.
      - "full_demote": Immediately strips ALL admin rights (`ChatAdminRights()`).

    Returns `(success: bool, detail: str)`.
    """
    try:
        client, status = await _ensure_authorized_client()
        if client is None:
            return False, status

        cid = int(chat_id)
        aid = int(admin_id)
        if _TR_SELF_ID is not None and aid == _TR_SELF_ID:
            return False, "cannot_neutralize_self"

        chat_peer = await _resolve_chat_input_peer(client, cid)
        if chat_peer is None:
            return False, f"chat_entity_not_found:{cid}"

        admin_peer = await _resolve_bot_input_peer(client, chat_peer, aid, bot_username=admin_username)
        if admin_peer is None:
            return False, f"admin_entity_not_found:{aid}"

        eff_mode = str(mode or "strip_add_admins").strip().lower()

        # Legacy basic group (-...) only supports full demote
        if not str(cid).startswith("-100"):
            from telethon.tl.functions.messages import EditChatAdminRequest

            await client(
                EditChatAdminRequest(
                    chat_id=abs(cid),
                    user_id=admin_peer,
                    is_admin=False,
                )
            )
            return True, "admin_fully_demoted_basic_group"

        from telethon.tl.functions.channels import EditAdminRequest, GetParticipantRequest
        from telethon.tl.types import ChatAdminRights

        if eff_mode == "full_demote":
            await client(
                EditAdminRequest(
                    channel=chat_peer,
                    user_id=admin_peer,
                    admin_rights=ChatAdminRights(),
                    rank="",
                )
            )
            return True, "admin_fully_demoted"

        # Default: "strip_add_admins" -> read current rights & flip add_admins=False
        cur_rights = None
        cur_rank = ""
        try:
            part_res = await client(GetParticipantRequest(channel=chat_peer, participant=admin_peer))
            part = getattr(part_res, "participant", None)
            p_cls = type(part).__name__ if part is not None else ""
            if "Creator" in p_cls:
                return False, "target_is_group_creator"
            cur_rights = getattr(part, "admin_rights", None)
            cur_rank = str(getattr(part, "rank", "") or "")
        except Exception:
            cur_rights = None

        if cur_rights is not None:
            right_fields = (
                "change_info",
                "post_messages",
                "edit_messages",
                "delete_messages",
                "ban_users",
                "invite_users",
                "pin_messages",
                "anonymous",
                "manage_call",
                "other",
                "manage_topics",
                "post_stories",
                "edit_stories",
                "delete_stories",
            )
            kw = {}
            for fld in right_fields:
                val = getattr(cur_rights, fld, None)
                if val is not None:
                    kw[fld] = bool(val)
            kw["add_admins"] = False
            try:
                new_rights = ChatAdminRights(**kw)
            except TypeError:
                # Older Telethon version fallback (core fields only)
                core = {
                    k: bool(getattr(cur_rights, k, False))
                    for k in ("change_info", "post_messages", "edit_messages", "delete_messages", "ban_users", "invite_users", "pin_messages", "anonymous", "manage_call", "other")
                }
                core["add_admins"] = False
                new_rights = ChatAdminRights(**core)

            await client(
                EditAdminRequest(
                    channel=chat_peer,
                    user_id=admin_peer,
                    admin_rights=new_rights,
                    rank=cur_rank,
                )
            )
            return True, "stripped_add_admins_right"

        # Fallback if current rights couldn't be inspected -> full demote to stop further admin-bots
        await client(
            EditAdminRequest(
                channel=chat_peer,
                user_id=admin_peer,
                admin_rights=ChatAdminRights(),
                rank="",
            )
        )
        return True, "admin_fully_demoted_fallback"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"
