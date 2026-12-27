"""ELISHA — Owner Mute & Chup Protection Guard (Commands + Telegram Native Permissions Sync).

Rules enforced:
1. /chup (soft mute): Strictly ONLY Musaddik (OWNER_ID) can unmute — neither other admins
   nor the Group Owner can release it. Any attempt triggers a professional English notice
   with clickable user name and clickable Musaddik.
2. /mute (personal mute by Musaddik):
   - ONLY Musaddik (OWNER_ID) and the Group Owner (creator) can unmute.
   - Any other admin attempting /unmute, "Elisha unmute", OR manually unrestricting the
     user via Telegram's native group permissions UI is blocked: Elisha immediately
     re-mutes the user and posts a professional English notice with clickable user + clickable Musaddik.
   - If Musaddik or the Group Owner turns full permissions back ON via Telegram's native
     group permissions UI, Elisha automatically clears the user from GroupPersonalMute DB
     and _PERSONAL_MUTE_CACHE (so Telegram UI and Elisha cache stay 100% synchronized).
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import html
import logging
import os
import time
from datetime import datetime, timezone

from telegram import ChatPermissions, Update
from telegram.constants import ChatMemberStatus
from telegram.ext import ChatMemberHandler, ContextTypes

logger = logging.getLogger("elisha.owner_mute_guard")

OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
OWNER_DISPLAY_NAME = os.getenv("OWNER_DISPLAY_NAME", "Musaddik").strip() or "Musaddik"

# Short cooldown per (chat_id, target_id) so rapid permission toggles don't spam notices
_NOTICE_COOLDOWN: dict[tuple[int, int], float] = {}
_NOTICE_COOLDOWN_SEC = 5.0

_MUTE_PERMS = ChatPermissions(
    can_send_messages=False,
    can_send_audios=False,
    can_send_documents=False,
    can_send_photos=False,
    can_send_videos=False,
    can_send_video_notes=False,
    can_send_voice_notes=False,
    can_send_polls=False,
    can_send_other_messages=False,
    can_add_web_page_previews=False,
)


def build_owner_mute_restricted_notice(
    target_id: int,
    target_name: str,
    *,
    reapplied_from_telegram_ui: bool = False,
) -> str:
    """Professional English restriction card with clickable user name + clickable Musaddik."""
    safe_target = html.escape((target_name or "User").strip() or "User")
    safe_owner = html.escape(OWNER_DISPLAY_NAME)
    target_link = f'<a href="tg://user?id={int(target_id)}">{safe_target}</a>'
    owner_link = f'<a href="tg://user?id={int(OWNER_ID)}">{safe_owner}</a>'

    sub = (
        "🔄 <i>Manual unrestrict reverted — mute re-applied.</i>\n\n"
        if reapplied_from_telegram_ui
        else ""
    )
    return (
        f"{sub}"
        f"👤 {target_link}'s mute was issued by {owner_link} and remains protected.\n"
        f"<blockquote>✨ Only {owner_link} can revoke this restriction.</blockquote>\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
    )


def _is_full_permissions_restored(cm) -> bool:
    """True when Telegram member status has all core permissions restored (Unrestricted / Full ON)."""
    status = getattr(cm, "status", None)
    if status in (
        ChatMemberStatus.MEMBER,
        ChatMemberStatus.ADMINISTRATOR,
        ChatMemberStatus.OWNER,
        "member",
        "administrator",
        "creator",
    ):
        return True
    if status in (ChatMemberStatus.RESTRICTED, "restricted"):
        core_flags = (
            "can_send_messages",
            "can_send_audios",
            "can_send_documents",
            "can_send_photos",
            "can_send_videos",
            "can_send_video_notes",
            "can_send_voice_notes",
            "can_send_polls",
            "can_send_other_messages",
        )
        # Treat as full permissions ON when send_messages + all present media flags are True
        if not bool(getattr(cm, "can_send_messages", False)):
            return False
        present = [getattr(cm, f) for f in core_flags if getattr(cm, f, None) is not None]
        return bool(present) and all(bool(v) for v in present)
    return False


def _is_unrestricted_attempt(new_cm) -> bool:
    """True when a muted user's status/permissions allow sending messages again."""
    status = getattr(new_cm, "status", None)
    if status in (
        ChatMemberStatus.MEMBER,
        ChatMemberStatus.ADMINISTRATOR,
        ChatMemberStatus.OWNER,
        "member",
        "administrator",
        "creator",
    ):
        return True
    if status in (ChatMemberStatus.RESTRICTED, "restricted"):
        return bool(getattr(new_cm, "can_send_messages", False))
    return False


async def _is_group_creator(bot, chat_id: int, user_id: int) -> bool:
    try:
        cm = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        return cm.status in (ChatMemberStatus.OWNER, "creator")
    except Exception:
        return False


def _should_send_notice(chat_id: int, target_id: int) -> bool:
    now = time.monotonic()
    key = (int(chat_id), int(target_id))
    last = _NOTICE_COOLDOWN.get(key, 0.0)
    if now - last < _NOTICE_COOLDOWN_SEC:
        return False
    _NOTICE_COOLDOWN[key] = now
    return True


async def handle_owner_mute_chat_member(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Monitor Telegram native ChatMember permission edits for muted users."""
    cm_upd = getattr(update, "chat_member", None)
    if cm_upd is None:
        return

    chat = cm_upd.chat
    actor = cm_upd.from_user
    new_cm = cm_upd.new_chat_member
    old_cm = cm_upd.old_chat_member

    if chat is None or actor is None or new_cm is None:
        return
    if chat.type not in ("group", "supergroup"):
        return

    bot_id = getattr(context.bot, "id", None)
    if bot_id is not None and int(actor.id) == int(bot_id):
        # Ignore Elisha's own API calls to prevent any feedback loop
        return

    target = getattr(new_cm, "user", None)
    if target is None or getattr(target, "is_bot", False):
        return

    chat_id = int(chat.id)
    target_id = int(target.id)
    actor_id = int(actor.id)

    # If target was banned (kicked), immediately clear stale personal mute so no guard ever re-mutes/unbans them!
    new_st_low = str(getattr(new_cm, "status", "") or "").lower()
    if new_st_low in ("kicked", "banned"):
        try:
            from app.handlers import personal_mute as _pm_ban_clr
            await _pm_ban_clr._remove_mute(chat_id, target_id)
        except Exception:
            pass
        return

    # Ignore joins/leaves/bans where old member wasn't restricted or target isn't being unrestricted
    if not _is_unrestricted_attempt(new_cm):
        return

    # Quick check: ignore pure new joins (left/kicked -> member) unless target actually has an active mute record
    old_status = getattr(old_cm, "status", None)
    was_restricted = old_status in (ChatMemberStatus.RESTRICTED, "restricted")

    # Look up active GroupPersonalMute record in DB
    from app.db.session import SessionLocal
    from app.models.group_personal_mute import GroupPersonalMute
    from app.handlers import personal_mute as pm

    async with SessionLocal() as session:
        mute_row = await session.get(
            GroupPersonalMute,
            {"chat_id": chat_id, "user_id": target_id},
        )

    if mute_row is None:
        return

    # Check if mute already expired naturally
    if mute_row.mute_until is not None:
        now_utc_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        if mute_row.mute_until <= now_utc_naive:
            await pm._remove_mute(chat_id, target_id)
            return

    # Ignore non-permission events (like a banned user rejoining only if wasn't restricted and no native lock)
    if not was_restricted and not bool(mute_row.native_lock):
        return

    actor_is_bot_owner = _elisha_is_owner(actor_id)
    actor_is_creator = False if actor_is_bot_owner else await _is_group_creator(context.bot, chat_id, actor_id)

    # ------------------------------------------------------------------
    # CASE 1: Musaddik (Bot Owner) OR Group Owner restored full permissions in Telegram UI
    # -> Automatically clear Elisha's DB + in-memory cache so everything stays in sync!
    # ------------------------------------------------------------------
    if actor_is_bot_owner or actor_is_creator:
        if _is_full_permissions_restored(new_cm):
            removed = await pm._remove_mute(chat_id, target_id)
            logger.info(
                "OWNER_MUTE_GUARD_SYNC_CLEAR chat=%s target=%s by=%s (bot_owner=%s creator=%s) removed=%s",
                chat_id,
                target_id,
                actor_id,
                actor_is_bot_owner,
                actor_is_creator,
                removed,
            )
        return

    # ------------------------------------------------------------------
    # CASE 2: ANY OTHER ADMIN tried to unrestrict a user muted by Musaddik!
    # -> Immediately RE-MUTE in Telegram + preserve DB/cache + send clickable English notice!
    # ------------------------------------------------------------------
    if (not _elisha_is_owner(mute_row.muted_by or 0)):
        # Muted by another regular admin (not Musaddik) -> don't override regular admin workflow
        return

    until_dt = None
    if mute_row.mute_until is not None:
        until_dt = mute_row.mute_until.replace(tzinfo=timezone.utc)

    try:
        # If the other admin tried to promote/unrestrict a regular member, re-apply native mute
        if getattr(new_cm, "status", None) not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER, "administrator", "creator"):
            await context.bot.restrict_chat_member(
                chat_id=chat_id,
                user_id=target_id,
                permissions=_MUTE_PERMS,
                until_date=until_dt,
            )
            await pm._refresh_personal_mute_cache_key(chat_id, target_id)
            logger.info(
                "OWNER_MUTE_GUARD_REMUTED chat=%s target=%s tampered_by=%s",
                chat_id,
                target_id,
                actor_id,
            )
    except Exception as exc:
        logger.warning(
            "OWNER_MUTE_GUARD_REMUTE_FAILED chat=%s target=%s err=%s",
            chat_id,
            target_id,
            exc,
        )

    if _should_send_notice(chat_id, target_id):
        target_name = target.first_name or target.full_name or target.username or "User"
        notice = build_owner_mute_restricted_notice(
            target_id,
            target_name,
            reapplied_from_telegram_ui=True,
        )
        try:
            await context.bot.send_message(
                chat_id=chat_id,
                text=notice,
                parse_mode="HTML",
            )
        except Exception as exc:
            logger.warning("OWNER_MUTE_GUARD_NOTICE_FAILED chat=%s err=%s", chat_id, exc)


def _pick_free_group(application, preferred: int = -5) -> int:
    existing = getattr(application, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g -= 1
    return g


def register_owner_mute_guard_handlers(application) -> None:
    grp = _pick_free_group(application, preferred=-5)
    application.add_handler(
        ChatMemberHandler(
            handle_owner_mute_chat_member,
            ChatMemberHandler.CHAT_MEMBER,
        ),
        group=grp,
    )
    print(f"✅ Owner Mute & Native Permission Guard registered in group={grp}", flush=True)
