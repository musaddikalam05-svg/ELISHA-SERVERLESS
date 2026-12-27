from datetime import datetime, timedelta

from sqlalchemy import delete, select

from app.db.session import SessionLocal
from app.models.group_ai_memory import GroupAIMemory


MEMORY_HOURS = 24 * 7
DEFAULT_MEMORY_LIMIT = 25


def _now() -> datetime:
    return datetime.utcnow()


async def cleanup_group_memory(group_id: int | None = None) -> int:
    cutoff = _now() - timedelta(hours=MEMORY_HOURS)

    async with SessionLocal() as session:
        stmt = delete(GroupAIMemory).where(
            GroupAIMemory.created_at < cutoff
        )

        if group_id is not None:
            stmt = stmt.where(
                GroupAIMemory.group_id == group_id
            )

        result = await session.execute(stmt)
        await session.commit()

        return result.rowcount or 0


async def save_group_message(
    group_id: int,
    user_id: int,
    user_name: str,
    username: str | None,
    message_text: str,
) -> None:
    text = (message_text or "").strip()

    if not text:
        return

    # Keep the database clean before adding fresh context.
    await cleanup_group_memory(group_id)

    async with SessionLocal() as session:
        memory = GroupAIMemory(
            group_id=group_id,
            user_id=user_id,
            user_name=user_name or "Unknown User",
            username=username,
            message_text=text,
            created_at=_now(),
        )

        session.add(memory)
        await session.commit()


async def get_group_memory(
    group_id: int,
    limit: int = DEFAULT_MEMORY_LIMIT,
) -> list[GroupAIMemory]:
    cutoff = _now() - timedelta(hours=MEMORY_HOURS)

    async with SessionLocal() as session:
        result = await session.execute(
            select(GroupAIMemory)
            .where(
                GroupAIMemory.group_id == group_id,
                GroupAIMemory.created_at >= cutoff,
            )
            .order_by(GroupAIMemory.created_at.desc())
            .limit(limit)
        )

        memories = list(result.scalars().all())

    memories.reverse()
    return memories


async def get_member_group_memory(
    group_id: int,
    user_id: int,
    limit: int = 8,
) -> list[GroupAIMemory]:
    """Return recent messages for one user in one group only."""
    cutoff = _now() - timedelta(hours=MEMORY_HOURS)
    safe_limit = max(1, min(int(limit), 20))
    async with SessionLocal() as session:
        result = await session.execute(
            select(GroupAIMemory)
            .where(
                GroupAIMemory.group_id == group_id,
                GroupAIMemory.user_id == user_id,
                GroupAIMemory.created_at >= cutoff,
            )
            .order_by(GroupAIMemory.created_at.desc())
            .limit(safe_limit)
        )
        memories = list(result.scalars().all())
    memories.reverse()
    return memories


async def format_group_memory(
    group_id: int,
    limit: int = DEFAULT_MEMORY_LIMIT,
) -> list[dict]:
    memories = await get_group_memory(
        group_id=group_id,
        limit=limit,
    )

    return [
        {
            "user_id": memory.user_id,
            "user_name": memory.user_name,
            "username": memory.username,
            "message": memory.message_text,
            "created_at": memory.created_at.isoformat(),
        }
        for memory in memories
    ]
