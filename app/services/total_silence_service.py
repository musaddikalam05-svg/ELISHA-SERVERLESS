"""Persistent per-group TOTAL SILENCE setting and fast in-memory cache."""

from sqlalchemy import text

from app.db.session import SessionLocal


async def get_total_silence_state(chat_id: int) -> bool:
    async with SessionLocal() as session:
        result = await session.execute(
            text("SELECT enabled FROM total_silence_settings WHERE chat_id = :chat_id"),
            {"chat_id": int(chat_id)},
        )
        row = result.first()
        return bool(row[0]) if row else False


async def set_total_silence_state(chat_id: int, enabled: bool) -> None:
    async with SessionLocal() as session:
        result = await session.execute(
            text("SELECT chat_id FROM total_silence_settings WHERE chat_id = :chat_id"),
            {"chat_id": int(chat_id)},
        )
        if result.first():
            await session.execute(
                text(
                    "UPDATE total_silence_settings SET enabled = :enabled, "
                    "updated_at = CURRENT_TIMESTAMP WHERE chat_id = :chat_id"
                ),
                {"chat_id": int(chat_id), "enabled": int(bool(enabled))},
            )
        else:
            await session.execute(
                text(
                    "INSERT INTO total_silence_settings (chat_id, enabled, updated_at) "
                    "VALUES (:chat_id, :enabled, CURRENT_TIMESTAMP)"
                ),
                {"chat_id": int(chat_id), "enabled": int(bool(enabled))},
            )
        if not enabled:
            await session.execute(text(
                "CREATE TABLE IF NOT EXISTS total_silence_warnings ("
                "chat_id BIGINT NOT NULL, "
                "user_id BIGINT NOT NULL, "
                "warning_count INTEGER NOT NULL DEFAULT 0, "
                "PRIMARY KEY (chat_id, user_id))"
            ))
            await session.execute(text(
                "DELETE FROM total_silence_warnings WHERE chat_id = :chat_id"
            ), {"chat_id": int(chat_id)})

        await session.commit()


async def increment_total_silence_warning(chat_id: int, user_id: int) -> int:
    """Atomically increment and return a member's warning count."""
    async with SessionLocal() as session:
        await session.execute(text(
            "CREATE TABLE IF NOT EXISTS total_silence_warnings ("
            "chat_id BIGINT NOT NULL, "
            "user_id BIGINT NOT NULL, "
            "warning_count INTEGER NOT NULL DEFAULT 0, "
            "PRIMARY KEY (chat_id, user_id))"
        ))

        await session.execute(
            text(
                "INSERT INTO total_silence_warnings "
                "(chat_id, user_id, warning_count) "
                "VALUES (:chat_id, :user_id, 1) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET "
                "warning_count = warning_count + 1"
            ),
            {"chat_id": int(chat_id), "user_id": int(user_id)},
        )

        result = await session.execute(
            text(
                "SELECT warning_count FROM total_silence_warnings "
                "WHERE chat_id = :chat_id AND user_id = :user_id"
            ),
            {"chat_id": int(chat_id), "user_id": int(user_id)},
        )
        row = result.first()
        await session.commit()

        return int(row[0]) if row else 0
