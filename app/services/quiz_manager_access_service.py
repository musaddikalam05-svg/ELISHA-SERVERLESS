from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.quiz_manager_access_repository import (
    QuizManagerAccessRepository,
)


class QuizManagerAccessService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = QuizManagerAccessRepository(session)

    async def is_enabled(self, user_id: int, group_id: int) -> bool:
        return await self.repo.is_enabled(user_id, group_id)

    async def set_access(
        self,
        user_id: int,
        group_id: int,
        enabled: bool,
    ):
        access = await self.repo.set_access(
            user_id=user_id,
            group_id=group_id,
            enabled=enabled,
        )
        await self.session.commit()
        return access

    async def delete_for_group(self, group_id: int) -> None:
        await self.repo.delete_for_group(group_id)
        await self.session.commit()

    async def delete_for_user_group(
        self,
        user_id: int,
        group_id: int,
    ) -> None:
        await self.repo.delete_for_user_group(
            user_id=user_id,
            group_id=group_id,
        )
        await self.session.commit()

    async def list_for_group(self, group_id: int):
        return await self.repo.list_for_group(group_id)
