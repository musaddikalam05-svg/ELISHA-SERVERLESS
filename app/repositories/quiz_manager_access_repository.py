from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.quiz_manager_access import QuizManagerAccess


class QuizManagerAccessRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, user_id: int, group_id: int):
        result = await self.session.execute(
            select(QuizManagerAccess).where(
                QuizManagerAccess.user_id == user_id,
                QuizManagerAccess.group_id == group_id,
            )
        )
        return result.scalar_one_or_none()

    async def is_enabled(self, user_id: int, group_id: int) -> bool:
        access = await self.get(user_id, group_id)
        return bool(access and access.enabled)

    async def set_access(
        self,
        user_id: int,
        group_id: int,
        enabled: bool,
    ):
        access = await self.get(user_id, group_id)

        if access is None:
            access = QuizManagerAccess(
                user_id=user_id,
                group_id=group_id,
                enabled=enabled,
            )
            self.session.add(access)
        else:
            access.enabled = enabled

        await self.session.flush()
        return access

    async def list_for_group(self, group_id: int):
        result = await self.session.execute(
            select(QuizManagerAccess).where(
                QuizManagerAccess.group_id == group_id
            )
        )
        return list(result.scalars().all())

    async def delete_for_group(self, group_id: int) -> None:
        await self.session.execute(
            delete(QuizManagerAccess).where(
                QuizManagerAccess.group_id == group_id
            )
        )

    async def delete_for_user_group(
        self,
        user_id: int,
        group_id: int,
    ) -> None:
        await self.session.execute(
            delete(QuizManagerAccess).where(
                QuizManagerAccess.user_id == user_id,
                QuizManagerAccess.group_id == group_id,
            )
        )
