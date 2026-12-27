# -*- coding: utf-8 -*-
"""Persistent, group-scoped member permission toggles & 3-tier RBAC hierarchy for /approve (v93)."""
from __future__ import annotations

from typing import Any
from sqlalchemy import text
from app.config.owners import is_owner_user as _elisha_is_owner
from app.db.session import SessionLocal

_CACHE: dict[tuple[int, int], dict[str, bool]] = {}
_READY = False

PERM_KEYS: tuple[str, ...] = (
    "total_silence",
    "emergency_mute",
    "night_mode",
    "class_mode",
    "general_mute",
)

DEFAULT_PERMS: dict[str, bool] = {k: False for k in PERM_KEYS}


def _request_vault_sync(reason: str = "approved_members") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def norm_chat_status(member_or_status: Any) -> str:
    """Safely normalize PTB ChatMember / ChatMemberStatus Enum / str to lowercase status name."""
    raw = getattr(member_or_status, "status", member_or_status)
    val = getattr(raw, "value", raw)
    s = str(val or "").strip().lower()
    if "." in s:
        s = s.rsplit(".", 1)[-1]
    return s


async def resolve_approve_role(bot: Any, chat_id: int, user_id: int | None) -> str:
    """Resolve user's role in `chat_id`: 'bot_owner' | 'group_owner' | 'admin' | 'member'."""
    if not user_id:
        return "member"
    uid = int(user_id)
    if _elisha_is_owner(uid):
        return "bot_owner"
    try:
        mem = await bot.get_chat_member(int(chat_id), uid)
        st = norm_chat_status(mem)
        if st in ("creator", "owner"):
            return "group_owner"
        if st == "administrator":
            return "admin"
    except Exception:
        pass
    return "member"


async def check_approve_hierarchy(
    bot: Any,
    chat_id: int,
    actor_id: int | None,
    target_id: int | None,
    *,
    action_label: str = "approve",
) -> tuple[bool, str, str, str]:
    """Enforce exact 3-tier /approve & /unapprove hierarchy:
    - Bot Owner   : can manage EVERYONE (members, admins, group owner)
    - Group Owner : can manage Group Admins & Regular Members (not Bot Owner)
    - Group Admin : can manage Regular Members ONLY (NOT other admins, NOT Group Owner, NOT Bot Owner)
    - Member      : not authorized

    Returns `(allowed, reason_text, actor_role, target_role)`.
    """
    if not actor_id:
        return False, "✨ Only group admins or owners can use this.", "member", "member"

    actor_role = await resolve_approve_role(bot, chat_id, actor_id)
    if actor_role == "member":
        return False, "✨ Only group admins or owners can use this.", actor_role, "member"

    if not target_id:
        return False, "✨ Target user not found.", actor_role, "member"

    target_role = await resolve_approve_role(bot, chat_id, target_id)

    # 1. Bot Owner -> unrestricted access for everyone (members, admins, group owner)
    if actor_role == "bot_owner":
        return True, "", actor_role, target_role

    # 2. Group Owner (Creator) -> can approve/unapprove Group Admins & Regular Members (not Bot Owner)
    if actor_role == "group_owner":
        if target_role == "bot_owner":
            return (
                False,
                f"✨ Only the Bot Owner can {action_label} the Bot Owner.",
                actor_role,
                target_role,
            )
        return True, "", actor_role, target_role

    # 3. Group Admin -> can approve/unapprove Regular Members ONLY (NOT admins, Group Owner, or Bot Owner)
    if target_role == "member":
        return True, "", actor_role, target_role

    if target_role == "admin":
        if int(actor_id) == int(target_id):
            return (
                False,
                f"✨ Admins cannot {action_label} themselves. Ask the Group Owner or Bot Owner.",
                actor_role,
                target_role,
            )
        return (
            False,
            f"✨ Admins can only {action_label} regular members — not other admins.",
            actor_role,
            target_role,
        )

    if target_role == "group_owner":
        return (
            False,
            f"✨ Admins can only {action_label} regular members — not the Group Owner.",
            actor_role,
            target_role,
        )

    return (
        False,
        f"✨ Only the Bot Owner can {action_label} this user.",
        actor_role,
        target_role,
    )


async def _ensure_table():
    global _READY
    if _READY:
        return
    async with SessionLocal() as session:
        await session.execute(text("""
            CREATE TABLE IF NOT EXISTS approved_group_members (
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                approved_by INTEGER NOT NULL,
                total_silence INTEGER NOT NULL DEFAULT 0,
                emergency_mute INTEGER NOT NULL DEFAULT 0,
                night_mode INTEGER NOT NULL DEFAULT 0,
                class_mode INTEGER NOT NULL DEFAULT 0,
                general_mute INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (chat_id, user_id)
            )
        """))
        for col in PERM_KEYS:
            try:
                await session.execute(text(
                    f"ALTER TABLE approved_group_members ADD COLUMN {col} INTEGER NOT NULL DEFAULT 0"
                ))
            except Exception:
                pass
        await session.commit()
    _READY = True


async def get_member_permissions(chat_id: int, user_id: int) -> dict[str, bool]:
    if not chat_id or not user_id:
        return dict(DEFAULT_PERMS)
    key = (int(chat_id), int(user_id))
    await _ensure_table()
    if key in _CACHE:
        return dict(_CACHE[key])
    async with SessionLocal() as session:
        result = await session.execute(text(
            "SELECT total_silence, emergency_mute, night_mode, class_mode, general_mute "
            "FROM approved_group_members WHERE chat_id=:chat_id AND user_id=:user_id LIMIT 1"
        ), {"chat_id": key[0], "user_id": key[1]})
        row = result.first()
    if row is None:
        perms = dict(DEFAULT_PERMS)
    else:
        perms = {
            "total_silence": bool(row[0]),
            "emergency_mute": bool(row[1]),
            "night_mode": bool(row[2]),
            "class_mode": bool(row[3]),
            "general_mute": bool(row[4]),
        }
    _CACHE[key] = perms
    return dict(perms)


async def set_member_permission(chat_id: int, user_id: int, perm: str, enabled: bool, actor_id: int) -> bool:
    if perm not in DEFAULT_PERMS:
        return False
    await _ensure_table()
    key = (int(chat_id), int(user_id))
    val = 1 if enabled else 0
    async with SessionLocal() as session:
        row = (await session.execute(text(
            "SELECT 1 FROM approved_group_members WHERE chat_id=:chat_id AND user_id=:user_id LIMIT 1"
        ), {"chat_id": key[0], "user_id": key[1]})).first()
        if row is None:
            vals = {k: (val if k == perm else 0) for k in PERM_KEYS}
            await session.execute(text(
                "INSERT INTO approved_group_members"
                "(chat_id, user_id, approved_by, total_silence, emergency_mute, night_mode, class_mode, general_mute) "
                "VALUES(:chat_id, :user_id, :approved_by, :total_silence, :emergency_mute, :night_mode, :class_mode, :general_mute)"
            ), {
                "chat_id": key[0],
                "user_id": key[1],
                "approved_by": int(actor_id),
                **vals,
            })
        else:
            await session.execute(text(
                f"UPDATE approved_group_members SET {perm}=:val WHERE chat_id=:chat_id AND user_id=:user_id"
            ), {"val": val, "chat_id": key[0], "user_id": key[1]})
        await session.commit()
    _CACHE.pop(key, None)
    await get_member_permissions(key[0], key[1])
    _request_vault_sync("approved_members_perm")
    return True


async def is_approved_member(chat_id: int, user_id: int, perm: str | None = None) -> bool:
    perms = await get_member_permissions(chat_id, user_id)
    if perm in DEFAULT_PERMS:
        return bool(perms.get(perm, False))
    return any(perms.values())


async def set_approved_member(chat_id: int, user_id: int, approved_by: int, *, approved: bool):
    await _ensure_table()
    key = (int(chat_id), int(user_id))
    async with SessionLocal() as session:
        if approved:
            await session.execute(text(
                "INSERT INTO approved_group_members"
                "(chat_id, user_id, approved_by, total_silence, emergency_mute, night_mode, class_mode, general_mute) "
                "VALUES(:chat_id, :user_id, :approved_by, 0, 0, 0, 0, 0) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET approved_by=excluded.approved_by"
            ), {"chat_id": key[0], "user_id": key[1], "approved_by": int(approved_by)})
        else:
            await session.execute(text(
                "DELETE FROM approved_group_members WHERE chat_id=:chat_id AND user_id=:user_id"
            ), {"chat_id": key[0], "user_id": key[1]})
        await session.commit()
    _CACHE.pop(key, None)
    _request_vault_sync("approved_members")
    return True


async def list_approved_members(chat_id: int):
    await _ensure_table()
    async with SessionLocal() as session:
        result = await session.execute(text(
            "SELECT user_id, created_at FROM approved_group_members WHERE chat_id=:chat_id ORDER BY created_at DESC"
        ), {"chat_id": int(chat_id)})
        return [(int(row[0]), str(row[1])) for row in result.fetchall()]
