from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.group_repository import GroupRepository


class GroupService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.group_repo = GroupRepository(session)

    async def register_group(
        self,
        group_id: int,
        title: str,
        chat_type: str,
    ):
        title = title.strip()

        if not title:
            raise ValueError("Group title cannot be empty.")

        if chat_type not in {"group", "supergroup"}:
            raise ValueError(
                "Only group and supergroup chats are supported."
            )

        existing = await self.group_repo.get_by_id(group_id)

        if existing is not None:
            existing.title = title
            existing.chat_type = chat_type

            # ELISHA personal-bot mode: no owner approval required.
            existing.is_approved = True

            await self.session.commit()
            await self.session.refresh(existing)

            return existing

        group = await self.group_repo.create(
            group_id=group_id,
            title=title,
            chat_type=chat_type,
            is_approved=True,
        )

        await self.session.commit()
        await self.session.refresh(group)

        return group

    async def get_group(self, group_id: int):
        return await self.group_repo.get_by_id(group_id)

    async def approve_group(self, group_id: int):
        group = await self.group_repo.get_by_id(group_id)

        if group is None:
            raise ValueError("Group not found.")

        group.is_approved = True

        await self.session.commit()
        await self.session.refresh(group)

        return group

    async def set_bot_admin_status(
        self,
        group_id: int,
        is_bot_admin: bool,
    ):
        group = await self.group_repo.get_by_id(group_id)

        if group is None:
            raise ValueError("Group not found.")

        group.is_bot_admin = is_bot_admin

        await self.session.commit()
        await self.session.refresh(group)

        return group

    async def set_mute(
        self,
        group_id: int,
        enabled: bool,
        mute_until=None,
    ):
        group = await self.group_repo.get_by_id(group_id)

        if group is None:
            raise ValueError("Group not found.")

        group.mute_enabled = enabled
        group.mute_until = mute_until if enabled else None

        await self.session.commit()
        await self.session.refresh(group)

        return group

    async def can_host_quiz(self, group_id: int) -> bool:
        group = await self.group_repo.get_by_id(group_id)

        if group is None:
            return False

        return (
            group.is_approved
            and group.is_bot_admin
            and group.chat_type in {"group", "supergroup"}
        )
