"""ELISHA SQLAlchemy Async SQLite Session — v113.2 Disk-I/O-Proof & Ultra-Low-RAM Tuned for Render 512MB."""
import os
from pathlib import Path as _SharedPath

from sqlalchemy import event as _shared_event
from sqlalchemy.exc import DisconnectionError as _DisconnectionError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

_ROOT_DIR = _SharedPath(__file__).resolve().parents[2]
_QUIZ_DB_PATH = _ROOT_DIR / "quiz_bot.db"
DATABASE_URL = f"sqlite+aiosqlite:///{_QUIZ_DB_PATH.as_posix()}"

engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
    pool_recycle=180,
    connect_args={"timeout": 30},
)

SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

# SHARED_QUESTION_BANK_ROUTING
_SHARED_LIBRARY_PATH = str(_SharedPath.home() / "elisha_shared_question_bank.db")
_IS_RENDER = os.environ.get("ELISHA_RENDER_MANAGED") == "1" or bool(os.environ.get("RENDER"))


def _current_db_inode() -> int | None:
    try:
        return int(os.stat(_QUIZ_DB_PATH).st_ino)
    except OSError:
        return None


@_shared_event.listens_for(engine.sync_engine, "connect")
def _attach_shared_question_library(dbapi_connection, connection_record):
    # Low-RAM + Disk-I/O-Safe SQLite PRAGMAs:
    # - temp_store=MEMORY prevents `disk I/O error` on Render ephemeral disk/tmp spikes
    # - cache_size=-1000 caps page cache at ~1MB/conn on Render (zero RAM bloat)
    # - wal_autocheckpoint=400 keeps WAL compact (~1.6MB) & avoids stale WAL growth
    cache_pragma = "PRAGMA cache_size=-1000" if _IS_RENDER else "PRAGMA cache_size=-6000"
    for _pragma in (
        "PRAGMA journal_mode=WAL",
        "PRAGMA synchronous=NORMAL",
        "PRAGMA busy_timeout=30000",
        "PRAGMA temp_store=MEMORY",
        cache_pragma,
        "PRAGMA mmap_size=0",
        "PRAGMA wal_autocheckpoint=400",
        "PRAGMA journal_size_limit=4194304",
    ):
        try:
            dbapi_connection.execute(_pragma)
        except Exception:
            pass

    if connection_record is not None:
        connection_record.info["db_ino"] = _current_db_inode()

    if _SharedPath(_SHARED_LIBRARY_PATH).is_file():
        escaped_path = _SHARED_LIBRARY_PATH.replace("'", "''")
        try:
            dbapi_connection.execute("ATTACH DATABASE '" + escaped_path + "' AS shared_library")
            dbapi_connection.execute(f"PRAGMA shared_library.cache_size={'-800' if _IS_RENDER else '-4000'}")
            dbapi_connection.execute("PRAGMA shared_library.mmap_size=0")
        except Exception:
            pass


@_shared_event.listens_for(engine.sync_engine, "checkout")
def _verify_db_inode_on_checkout(dbapi_connection, connection_record, connection_proxy):
    """Auto-reconnect transparently if quiz_bot.db was replaced on disk (e.g. Vault restore)."""
    if connection_record is None:
        return
    saved_ino = connection_record.info.get("db_ino")
    cur_ino = _current_db_inode()
    if saved_ino is not None and cur_ino is not None and saved_ino != cur_ino:
        connection_record.info["db_ino"] = cur_ino
        raise _DisconnectionError("SQLite quiz_bot.db inode changed; reconnecting cleanly.")


@_shared_event.listens_for(engine.sync_engine, "handle_error")
def _invalidate_on_sqlite_io_error(exception_context):
    """Immediately discard broken pooled connections on SQLite disk I/O errors so next query recovers."""
    orig = getattr(exception_context, "original_exception", None)
    if orig is None:
        return
    msg = str(orig).lower()
    if any(k in msg for k in ("disk i/o error", "malformed", "readonly", "unable to open", "short read")):
        try:
            exception_context.is_disconnect = True
        except Exception:
            pass
        rec = getattr(exception_context, "connection_record", None)
        if rec is not None:
            try:
                rec.invalidate()
            except Exception:
                pass


async def dispose_sqlite_pool() -> None:
    """Safely dispose all pooled SQLite connections so fresh file handles open on next query."""
    try:
        await engine.dispose()
    except Exception:
        pass


async def shrink_sqlite_memory() -> None:
    """Ask SQLite to release unused page-cache memory back to glibc immediately."""
    try:
        async with engine.connect() as conn:
            await conn.exec_driver_sql("PRAGMA shrink_memory")
    except Exception:
        pass
