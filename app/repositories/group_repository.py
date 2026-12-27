from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.group import Group


class GroupRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        group_id: int,
        title: str,
        chat_type: str,
        *,
        is_bot_admin: bool = False,
        is_approved: bool = False,
    ) -> Group:
        group = Group(
            id=group_id,
            title=title,
            chat_type=chat_type,
            is_bot_admin=is_bot_admin,
            is_approved=is_approved,
        )

        self.session.add(group)
        await self.session.flush()

        return group

    async def get_by_id(
        self,
        group_id: int,
    ) -> Group | None:
        result = await self.session.execute(
            select(Group).where(Group.id == group_id)
        )
        return result.scalar_one_or_none()

    async def list_approved(self) -> list[Group]:
        result = await self.session.execute(
            select(Group)
            .where(Group.is_approved.is_(True))
            .order_by(Group.title.asc())
        )
        return list(result.scalars().all())

    async def set_mute(
        self,
        group_id: int,
        enabled: bool,
        mute_until=None,
    ) -> Group | None:
        group = await self.get_by_id(group_id)

        if group is None:
            return None

        group.mute_enabled = enabled
        group.mute_until = mute_until if enabled else None
        await self.session.flush()

        return group

    async def update_status(
        self,
        group_id: int,
        *,
        is_bot_admin: bool | None = None,
        is_approved: bool | None = None,
    ) -> Group | None:
        group = await self.get_by_id(group_id)

        if group is None:
            return None

        if is_bot_admin is not None:
            group.is_bot_admin = is_bot_admin

        if is_approved is not None:
            group.is_approved = is_approved

        await self.session.flush()

        return group
