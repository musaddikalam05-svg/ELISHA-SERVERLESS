from datetime import datetime, timezone

from sqlalchemy import select, text

from app.db.session import SessionLocal
from app.models.emergency_mute_setting import EmergencyMuteSetting
from app.models.group_topic_mute import GroupTopicMute

# Sentinel thread_id=0 represents group-wide default-all Emergency Mute /
# whole-group mute state. Real Telegram topics use thread_id >= 1 (1 = General).
GROUP_WIDE_THREAD_ID = 0

_EXEMPT_TABLE_READY = False


async def ensure_exempt_topics_table() -> None:
    global _EXEMPT_TABLE_READY
    if _EXEMPT_TABLE_READY:
        return
    async with SessionLocal() as session:
        await session.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS emergency_mute_exempt_topics (
                    chat_id BIGINT NOT NULL,
                    thread_id INTEGER NOT NULL,
                    exempt_by BIGINT,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (chat_id, thread_id)
                )
                """
            )
        )
        await session.commit()
    _EXEMPT_TABLE_READY = True


async def get_exempt_topic_ids(chat_id: int) -> list[int]:
    await ensure_exempt_topics_table()
    async with SessionLocal() as session:
        result = await session.execute(
            text(
                "SELECT thread_id FROM emergency_mute_exempt_topics "
                "WHERE chat_id = :chat_id ORDER BY thread_id ASC"
            ),
            {"chat_id": int(chat_id)},
        )
        return [int(row[0]) for row in result.all()]


async def get_all_exempt_topics() -> set[tuple[int, int]]:
    await ensure_exempt_topics_table()
    async with SessionLocal() as session:
        result = await session.execute(
            text("SELECT chat_id, thread_id FROM emergency_mute_exempt_topics")
        )
        return {(int(row[0]), int(row[1])) for row in result.all()}


async def toggle_exempt_topic(
    chat_id: int,
    thread_id: int,
    actor_id: int | None = None,
) -> bool:
    """Toggle /Excepexamtopic exemption for a topic/General.

    Returns True if the topic is now exempt, False if exemption was removed.
    """
    await ensure_exempt_topics_table()
    cid = int(chat_id)
    tid = int(thread_id)
    async with SessionLocal() as session:
        res = await session.execute(
            text(
                "SELECT 1 FROM emergency_mute_exempt_topics "
                "WHERE chat_id = :chat_id AND thread_id = :thread_id"
            ),
            {"chat_id": cid, "thread_id": tid},
        )
        exists = res.first() is not None
        if exists:
            await session.execute(
                text(
                    "DELETE FROM emergency_mute_exempt_topics "
                    "WHERE chat_id = :chat_id AND thread_id = :thread_id"
                ),
                {"chat_id": cid, "thread_id": tid},
            )
            await session.commit()
            return False

        await session.execute(
            text(
                "INSERT OR REPLACE INTO emergency_mute_exempt_topics "
                "(chat_id, thread_id, exempt_by, created_at) "
                "VALUES (:chat_id, :thread_id, :exempt_by, CURRENT_TIMESTAMP)"
            ),
            {"chat_id": cid, "thread_id": tid, "exempt_by": actor_id},
        )
        await session.commit()
        return True


async def get_emergency_setting(
    chat_id: int,
    thread_id: int = GROUP_WIDE_THREAD_ID,
) -> EmergencyMuteSetting | None:
    async with SessionLocal() as session:
        result = await session.execute(
            select(EmergencyMuteSetting).where(
                EmergencyMuteSetting.chat_id == chat_id,
                EmergencyMuteSetting.thread_id == thread_id,
            )
        )
        return result.scalar_one_or_none()


async def set_emergency_setting(
    chat_id: int,
    thread_id: int = GROUP_WIDE_THREAD_ID,
    *,
    enabled: bool | None = None,
    admins_exempt: bool | None = None,
) -> EmergencyMuteSetting:
    async with SessionLocal() as session:
        result = await session.execute(
            select(EmergencyMuteSetting).where(
                EmergencyMuteSetting.chat_id == chat_id,
                EmergencyMuteSetting.thread_id == thread_id,
            )
        )
        setting = result.scalar_one_or_none()

        if setting is None:
            setting = EmergencyMuteSetting(
                chat_id=chat_id,
                thread_id=thread_id,
                enabled=False,
                admins_exempt=True,
                updated_at=datetime.utcnow(),
            )
            session.add(setting)

        if enabled is not None:
            setting.enabled = enabled

        if admins_exempt is not None:
            setting.admins_exempt = admins_exempt

        setting.updated_at = datetime.utcnow()

        await session.commit()
        await session.refresh(setting)

        return setting


async def get_saved_topic_ids(chat_id: int) -> list[int]:
    async with SessionLocal() as session:
        result = await session.execute(
            select(GroupTopicMute.thread_id).where(
                GroupTopicMute.chat_id == chat_id,
            )
        )
        return list(result.scalars().all())


async def set_group_emergency_mute(
    chat_id: int,
    *,
    enabled: bool | None = None,
    admins_exempt: bool | None = None,
    mute_until: datetime | None = None,
    muted_by: int | None = None,
) -> int:
    """Apply Emergency Mute / Whole-Group Mute settings to all topics by default.

    Uses thread_id=0 as the group-wide state so every forum topic and General
    topic is covered automatically unless exempted via /Excepexamtopic.
    """
    now = datetime.utcnow()
    async with SessionLocal() as session:
        existing_em_result = await session.execute(
            select(EmergencyMuteSetting).where(
                EmergencyMuteSetting.chat_id == chat_id,
            )
        )
        existing_em_rows = list(existing_em_result.scalars().all())

        group_em = next(
            (r for r in existing_em_rows if int(r.thread_id) == GROUP_WIDE_THREAD_ID),
            None,
        )
        if group_em is None:
            inherited_admins_exempt = (
                all(r.admins_exempt for r in existing_em_rows)
                if existing_em_rows
                else True
            )
            group_em = EmergencyMuteSetting(
                chat_id=chat_id,
                thread_id=GROUP_WIDE_THREAD_ID,
                enabled=False,
                admins_exempt=inherited_admins_exempt,
                updated_at=now,
            )
            session.add(group_em)
            existing_em_rows.append(group_em)

        for row in existing_em_rows:
            if enabled is not None:
                row.enabled = enabled
            if admins_exempt is not None:
                row.admins_exempt = admins_exempt
            row.updated_at = now

        # Keep GroupTopicMute synchronized with Emergency Mute for both
        # indefinite and timed `Elisha mute whole group` states.
        if enabled is not None:
            topic_res = await session.execute(
                select(GroupTopicMute).where(
                    GroupTopicMute.chat_id == chat_id,
                )
            )
            topic_rows = list(topic_res.scalars().all())
            group_topic = next(
                (r for r in topic_rows if int(r.thread_id) == GROUP_WIDE_THREAD_ID),
                None,
            )
            if enabled:
                activation_until = (
                    mute_until if mute_until is not None else datetime.max
                )
                if group_topic is None:
                    group_topic = GroupTopicMute(
                        chat_id=chat_id,
                        thread_id=GROUP_WIDE_THREAD_ID,
                        mute_until=activation_until,
                        muted_by=muted_by,
                        created_at=now,
                    )
                    session.add(group_topic)
                else:
                    group_topic.mute_until = activation_until
                    if muted_by is not None:
                        group_topic.muted_by = muted_by
                for row in topic_rows:
                    row.mute_until = activation_until
                    if muted_by is not None:
                        row.muted_by = muted_by
            else:
                for row in topic_rows:
                    row.mute_until = None

        await session.commit()
        return 1


async def get_group_emergency_state(
    chat_id: int,
) -> tuple[bool, bool, bool]:
    """Return (has_topics, enabled, admins_exempt) for the group.

    Because all forum topics and General are covered by default, `has_topics`
    is always True.
    """
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    async with SessionLocal() as session:
        settings_result = await session.execute(
            select(EmergencyMuteSetting).where(
                EmergencyMuteSetting.chat_id == chat_id,
            )
        )
        em_rows = list(settings_result.scalars().all())

        topic_result = await session.execute(
            select(GroupTopicMute).where(
                GroupTopicMute.chat_id == chat_id,
            )
        )
        topic_rows = list(topic_result.scalars().all())

    group_em = next(
        (r for r in em_rows if int(r.thread_id) == GROUP_WIDE_THREAD_ID),
        None,
    )
    if group_em is not None:
        em_enabled = bool(group_em.enabled)
        admins_exempt = bool(group_em.admins_exempt)
    else:
        em_enabled = any(bool(r.enabled) for r in em_rows)
        admins_exempt = all(bool(r.admins_exempt) for r in em_rows) if em_rows else True

    topic_active = False
    for row in topic_rows:
        mu = row.mute_until
        if isinstance(mu, str):
            try:
                mu = datetime.fromisoformat(mu.replace("Z", "+00:00"))
            except ValueError:
                mu = None
        if mu is not None and mu.tzinfo is not None:
            mu = mu.astimezone(timezone.utc).replace(tzinfo=None)
        if mu is not None and now_utc < mu:
            topic_active = True
            break

    enabled = em_enabled or topic_active
    return True, enabled, admins_exempt
