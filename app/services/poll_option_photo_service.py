from __future__ import annotations

from sqlalchemy import text
from app.db.session import SessionLocal

SCOPES = {
    "drip_practice": "Drip Practice",
    "all_day_quiz": "All-Day Quiz",
    "live_quiz": "Live Quiz",
}


async def _ensure_table() -> None:
    async with SessionLocal() as session:
        await session.execute(text("""
            CREATE TABLE IF NOT EXISTS poll_option_photo_settings (
                scope TEXT NOT NULL,
                option_number INTEGER NOT NULL CHECK(option_number BETWEEN 1 AND 4),
                file_id TEXT NOT NULL,
                updated_by INTEGER,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(scope, option_number)
            )
        """))
        await session.commit()


async def get_option_photo_map(scope: str) -> dict[int, str]:
    if scope not in SCOPES:
        return {}
    await _ensure_table()
    async with SessionLocal() as session:
        result = await session.execute(
            text("SELECT option_number, file_id FROM poll_option_photo_settings WHERE scope=:scope"),
            {"scope": scope},
        )
        return {int(row[0]): str(row[1]) for row in result.fetchall()}


async def save_option_photo(scope: str, option_number: int, file_id: str, user_id: int) -> None:
    if scope not in SCOPES or int(option_number) not in (1, 2, 3, 4):
        raise ValueError("Invalid poll option photo target")
    await _ensure_table()
    async with SessionLocal() as session:
        await session.execute(text("""
            INSERT INTO poll_option_photo_settings(scope, option_number, file_id, updated_by, updated_at)
            VALUES(:scope, :number, :file_id, :user_id, CURRENT_TIMESTAMP)
            ON CONFLICT(scope, option_number) DO UPDATE SET
                file_id=excluded.file_id,
                updated_by=excluded.updated_by,
                updated_at=CURRENT_TIMESTAMP
        """), {"scope": scope, "number": int(option_number), "file_id": str(file_id), "user_id": int(user_id)})
        await session.commit()


async def remove_option_photo(scope: str, option_number: int) -> bool:
    if scope not in SCOPES or int(option_number) not in (1, 2, 3, 4):
        raise ValueError("Invalid poll option photo target")
    await _ensure_table()
    async with SessionLocal() as session:
        result = await session.execute(
            text("DELETE FROM poll_option_photo_settings WHERE scope=:scope AND option_number=:number"),
            {"scope": scope, "number": int(option_number)},
        )
        await session.commit()
        return bool(result.rowcount)


async def build_poll_options(scope: str, option_texts):
    """Return native Telegram poll options with saved per-position media, if configured."""
    from telegram import InputMediaPhoto, InputPollOption

    texts = [str(value or "") for value in option_texts]
    photo_map = await get_option_photo_map(scope)
    if not photo_map:
        return texts

    # Telegram requires media to be supplied consistently for every poll
    # answer when option media is used. A partially configured photo map
    # previously produced errors such as Answer_3_media_empty and stopped
    # the entire live quiz. Fall back to plain-text options unless all four
    # configured slots have a usable file_id.
    if len(texts) < 2 or len(texts) > 12:
        raise ValueError("Telegram polls require 2-12 answer options.")
    if any(not photo_map.get(index) for index in range(1, len(texts) + 1)):
        print(
            f"⚠️ Poll option media incomplete for scope={scope}; "
            "using plain-text options for this poll.",
            flush=True,
        )
        return texts

    result = []
    for index, option_text in enumerate(texts, start=1):
        file_id = photo_map[index]
        media = InputMediaPhoto(media=file_id)
        result.append(InputPollOption(text=option_text, media=media))
    return result
