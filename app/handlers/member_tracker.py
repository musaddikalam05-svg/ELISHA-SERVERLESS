import json
import time

from telegram import Update
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.models.group import Group
from app.repositories.user_repository import UserRepository

# O(1) RAM cache: skips redundant SQLite writes for unchanged active group chatters (10 min TTL)
_MEMBER_SEEN_CACHE: dict[tuple[int, int], tuple[float, tuple[str | None, str | None, str | None]]] = {}
_MEMBER_CACHE_TTL = 600.0
_MEMBER_CACHE_MAX = 15000


async def _record_member(
    chat_id: int,
    chat_title: str,
    chat_type: str,
    user,
) -> None:
    if user is None or user.is_bot:
        return

    key = (int(chat_id), int(user.id))
    snap = (user.username, user.first_name, user.last_name)
    now = time.monotonic()
    cached = _MEMBER_SEEN_CACHE.get(key)
    if cached is not None and (now - cached[0]) < _MEMBER_CACHE_TTL and cached[1] == snap:
        return

    async with SessionLocal() as session:
        group = await session.get(Group, chat_id)

        if group is None:
            group = Group(
                id=chat_id,
                title=chat_title or "Unknown Group",
                chat_type=chat_type,
                is_bot_admin=False,
                is_approved=False,
                mute_enabled=False,
                member_ids="[]",
            )
            session.add(group)
            await session.flush()

        user_repo = UserRepository(session)
        await user_repo.get_or_create(
            user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
        )

        try:
            member_ids = json.loads(group.member_ids or "[]")
        except (TypeError, ValueError):
            member_ids = []

        if user.id not in member_ids:
            member_ids.append(user.id)
            group.member_ids = json.dumps(member_ids)

        await session.commit()

    if len(_MEMBER_SEEN_CACHE) > _MEMBER_CACHE_MAX:
        cutoff = now - _MEMBER_CACHE_TTL
        for k in [k for k, v in list(_MEMBER_SEEN_CACHE.items()) if v[0] < cutoff]:
            _MEMBER_SEEN_CACHE.pop(k, None)
        if len(_MEMBER_SEEN_CACHE) > _MEMBER_CACHE_MAX:
            _MEMBER_SEEN_CACHE.clear()
    _MEMBER_SEEN_CACHE[key] = (now, snap)


async def _remove_member(
    chat_id: int,
    user_id: int,
) -> None:
    _MEMBER_SEEN_CACHE.pop((int(chat_id), int(user_id)), None)
    async with SessionLocal() as session:
        group = await session.get(Group, chat_id)
        if group is None:
            return
        try:
            member_ids = json.loads(group.member_ids or "[]")
        except (TypeError, ValueError):
            member_ids = []
        if user_id in member_ids:
            member_ids.remove(user_id)
            group.member_ids = json.dumps(member_ids)
            await session.commit()


async def track_group_member(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if message is None or user is None or chat is None:
        return
    if chat.type not in ("group", "supergroup") or user.is_bot:
        return
    await _record_member(chat.id, chat.title or "Unknown Group", chat.type, user)


async def track_chat_member_update(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    chat_member = update.chat_member
    chat = update.effective_chat
    if chat_member is None or chat is None:
        return
    if chat.type not in ("group", "supergroup"):
        return
    member = chat_member.new_chat_member
    if member.status in ("member", "administrator", "creator", "restricted"):
        await _record_member(chat.id, chat.title or "Unknown Group", chat.type, member.user)
        return
    if member.status in ("left", "kicked"):
        if member.user is not None and not member.user.is_bot:
            await _remove_member(chat.id, member.user.id)
