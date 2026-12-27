from sqlalchemy import text


async def ensure_wallet_schema(session):
    """Create the shared wallet and idempotent reward-event table."""
    await session.execute(text("""
        CREATE TABLE IF NOT EXISTS bonus_points (
            chat_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            balance INTEGER NOT NULL DEFAULT 0 CHECK(balance >= 0),
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(chat_id, user_id)
        )
    """))
    await session.execute(text("""
        CREATE TABLE IF NOT EXISTS points_wallet_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            source_type TEXT NOT NULL,
            source_id TEXT NOT NULL,
            requested_delta INTEGER NOT NULL,
            applied_delta INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(chat_id, user_id, source_type, source_id)
        )
    """))


async def apply_wallet_delta(
    session,
    chat_id: int,
    user_id: int,
    source_type: str,
    source_id: str,
    delta: int,
) -> bool:
    """
    Apply one wallet change per unique source event.

    Negative changes are clamped at zero. Call this inside the caller's
    transaction so the event and balance update commit atomically.
    """
    await ensure_wallet_schema(session)

    result = await session.execute(text("""
        INSERT OR IGNORE INTO points_wallet_events
            (chat_id, user_id, source_type, source_id, requested_delta)
        VALUES (:chat_id, :user_id, :source_type, :source_id, :delta)
    """), {
        "chat_id": int(chat_id),
        "user_id": int(user_id),
        "source_type": str(source_type),
        "source_id": str(source_id),
        "delta": int(delta),
    })

    if result.rowcount != 1:
        return False

    balance_result = await session.execute(text("""
        SELECT balance
        FROM bonus_points
        WHERE chat_id = :chat_id AND user_id = :user_id
    """), {"chat_id": int(chat_id), "user_id": int(user_id)})

    row = balance_result.first()
    current = int(row[0]) if row else 0
    requested = int(delta)
    applied = requested if requested >= 0 else max(requested, -current)
    new_balance = max(0, current + applied)

    await session.execute(text("""
        INSERT INTO bonus_points
            (chat_id, user_id, balance, updated_at)
        VALUES (:chat_id, :user_id, :balance, CURRENT_TIMESTAMP)
        ON CONFLICT(chat_id, user_id) DO UPDATE SET
            balance = excluded.balance,
            updated_at = CURRENT_TIMESTAMP
    """), {
        "chat_id": int(chat_id),
        "user_id": int(user_id),
        "balance": new_balance,
    })

    await session.execute(text("""
        UPDATE points_wallet_events
        SET applied_delta = :applied
        WHERE chat_id = :chat_id
          AND user_id = :user_id
          AND source_type = :source_type
          AND source_id = :source_id
    """), {
        "applied": applied,
        "chat_id": int(chat_id),
        "user_id": int(user_id),
        "source_type": str(source_type),
        "source_id": str(source_id),
    })
    return True
