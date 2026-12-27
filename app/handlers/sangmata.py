from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import os
import html
import asyncio
import sqlite3
import time
from collections import OrderedDict
from pathlib import Path

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.handlers.api_keys import OWNER_ID

# SANGMATA_PRO_V2
from telegram.ext import CallbackQueryHandler
from app.services.sangmata_pro import (
    bind_sangmata_hooks,
    deliver_sangmata_alert,
    get_active_groups,
    get_poll_interval_sec,
    is_background_poll_enabled,
    is_deleted_account_change,
    is_group_tracked_fast,
    sangmata_callback,
    sangmata_panel_command,
    sangmata_pending_input,
    sync_background_poll_job,
    update_group_title_if_changed,
)


ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "sangmata.db"

# Poll a limited number of users per cycle.
BATCH_SIZE = 25
PROFILE_POLL_INTERVAL = 300
TARGET_SANGMATA_CHAT = -1004424008724
_PROFILE_SNAPSHOT_CACHE = OrderedDict()
_GROUP_MEMBERSHIP_CACHE = OrderedDict()
_PROFILE_CACHE_MAX = 20000
_MEMBERSHIP_CACHE_MAX = 40000


def connect_db():
    db = sqlite3.connect(DB_PATH, timeout=15)
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('PRAGMA synchronous=NORMAL')
    db.execute('PRAGMA busy_timeout=15000')
    db.row_factory = sqlite3.Row
    return db


def init_db():
    with connect_db() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS sangmata_users (
                user_id INTEGER PRIMARY KEY,
                first_name TEXT NOT NULL DEFAULT '',
                last_name TEXT NOT NULL DEFAULT '',
                username TEXT,
                updated_at REAL NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS sangmata_groups (
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                chat_title TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (chat_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS sangmata_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                change_type TEXT NOT NULL,
                old_value TEXT NOT NULL,
                new_value TEXT NOT NULL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sangmata_config (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                enabled INTEGER NOT NULL DEFAULT 1
            );

            INSERT OR IGNORE INTO sangmata_config (id, enabled)
            VALUES (1, 1);

            CREATE TABLE IF NOT EXISTS sangmata_seed_state (
                chat_id INTEGER PRIMARY KEY,
                completed_at REAL NOT NULL
            );
        """)


def enabled():
    with connect_db() as db:
        row = db.execute(
            "SELECT enabled FROM sangmata_config WHERE id=1"
        ).fetchone()
        return bool(row["enabled"]) if row else True


def set_enabled(value):
    with connect_db() as db:
        db.execute(
            "UPDATE sangmata_config SET enabled=? WHERE id=1",
            (int(value),),
        )


def owner_only(update):
    user = update.effective_user
    return user is not None and _elisha_is_owner(user.id)


async def sangmata_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await sangmata_panel_command(update, context)


async def sangmata_on(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_chat or update.effective_chat.type != "private":
        return
    if not owner_only(update):
        await update.effective_message.reply_text("⛔ Owner only.")
        return

    set_enabled(True)
    await update.effective_message.reply_text(
        "👁️ SangMata tracking enabled."
    )


async def sangmata_off(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_chat or update.effective_chat.type != "private":
        return
    if not owner_only(update):
        await update.effective_message.reply_text("⛔ Owner only.")
        return

    set_enabled(False)
    await update.effective_message.reply_text(
        "👁️ SangMata tracking disabled."
    )


async def history_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    change_type: str,
):
    if not update.effective_chat or update.effective_chat.type != "private":
        return
    if not owner_only(update):
        await update.effective_message.reply_text("⛔ Owner only.")
        return

    if context.args:
        try:
            user_id = int(context.args[0])
        except ValueError:
            await update.effective_message.reply_text(
                "Usage: /namehistory USER_ID"
            )
            return
    else:
        await update.effective_message.reply_text(
            "User ID do. Example: /namehistory 7593808939"
        )
        return

    with connect_db() as db:
        rows = db.execute(
            """
            SELECT old_value, new_value, created_at
            FROM sangmata_history
            WHERE user_id=? AND change_type=?
            ORDER BY id DESC LIMIT 20
            """,
            (user_id, change_type),
        ).fetchall()

    if not rows:
        await update.effective_message.reply_text(
            f"👁️ No recorded {change_type} changes for {user_id}."
        )
        return

    from datetime import datetime
    from zoneinfo import ZoneInfo

    ist = ZoneInfo("Asia/Kolkata")
    lines = [f"👁️ {change_type.title()} history — {user_id}"]

    for row in rows:
        timestamp = datetime.fromtimestamp(
            row["created_at"], ist
        ).strftime("%d-%m-%Y | %I:%M:%S %p")

        lines.append(
            f"\n📅 {timestamp} IST"
            f"\n<code>{html.escape(str(row['old_value']))}</code>"
            f" → <code>{html.escape(str(row['new_value']))}</code>"
        )

    await update.effective_message.reply_text(
        "\n".join(lines),
        parse_mode="HTML",
    )


async def name_history(update, context):
    await history_command(update, context, "name")


async def username_history(update, context):
    await history_command(update, context, "username")


def _cache_put(cache: OrderedDict, key, value, max_size: int) -> None:
    cache[key] = value
    cache.move_to_end(key)
    while len(cache) > max_size:
        cache.popitem(last=False)


def _sync_user_snapshot(chat_id: int, chat_title: str, user) -> list[tuple[str, str, str]]:
    """Compare user's live Telegram profile against RAM cache / SQLite; return changes (if any)."""
    user_id = int(user.id)
    first = str(getattr(user, "first_name", "") or "")
    last = str(getattr(user, "last_name", "") or "")
    username = getattr(user, "username", None)
    snap = (first, last, username)

    # Fast O(1) RAM hit -> ZERO SQLite queries for unchanged active chatters!
    cached_snap = _PROFILE_SNAPSHOT_CACHE.get(user_id)
    mem_key = (int(chat_id), user_id)
    if cached_snap == snap and mem_key in _GROUP_MEMBERSHIP_CACHE:
        _PROFILE_SNAPSHOT_CACHE.move_to_end(user_id)
        _GROUP_MEMBERSHIP_CACHE.move_to_end(mem_key)
        return []

    now = time.time()
    changes: list[tuple[str, str, str]] = []

    with connect_db() as db:
        row = db.execute(
            "SELECT first_name, last_name, username FROM sangmata_users WHERE user_id=?",
            (user_id,),
        ).fetchone()

        if row is None:
            # First time seeing this user (e.g. just joined or first message): store baseline silently
            db.execute(
                """
                INSERT OR REPLACE INTO sangmata_users
                (user_id, first_name, last_name, username, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, first, last, username, now),
            )
        else:
            old_name = " ".join(x for x in (row["first_name"], row["last_name"]) if x) or "-"
            new_name = " ".join(x for x in (first, last) if x) or "-"
            if old_name != new_name:
                changes.append(("name", old_name, new_name))

            old_user = row["username"]
            if old_user != username:
                changes.append((
                    "username",
                    "@" + old_user if old_user else "-",
                    "@" + username if username else "-",
                ))

            if changes or cached_snap is None:
                db.execute(
                    """
                    UPDATE sangmata_users
                    SET first_name=?, last_name=?, username=?, updated_at=?
                    WHERE user_id=?
                    """,
                    (first, last, username, now, user_id),
                )
            for kind, prev_v, curr_v in changes:
                db.execute(
                    """
                    INSERT INTO sangmata_history
                    (user_id, change_type, old_value, new_value, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (user_id, kind, prev_v, curr_v, now),
                )

        if mem_key not in _GROUP_MEMBERSHIP_CACHE:
            db.execute(
                """
                INSERT OR REPLACE INTO sangmata_groups (chat_id, user_id, chat_title)
                VALUES (?, ?, ?)
                """,
                (int(chat_id), user_id, chat_title or ""),
            )

    _cache_put(_PROFILE_SNAPSHOT_CACHE, user_id, snap, _PROFILE_CACHE_MAX)
    _cache_put(_GROUP_MEMBERSHIP_CACHE, mem_key, True, _MEMBERSHIP_CACHE_MAX)
    return changes


async def observe_group_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Event-driven Sangmata check: fires ONLY when a user sends a new message in a tracked group."""
    chat = update.effective_chat
    user = update.effective_user
    if not chat or not user or getattr(user, "is_bot", False):
        return
    if not is_group_tracked_fast(chat.id, default_chat=TARGET_SANGMATA_CHAT):
        return
    if not enabled():
        return

    chat_title = str(getattr(chat, "title", "") or "")
    update_group_title_if_changed(chat.id, chat_title)

    try:
        changes = _sync_user_snapshot(chat.id, chat_title, user)
    except Exception as exc:
        print(f"SANGMATA: observe_group_message sync error: {exc!r}", flush=True)
        return

    if not changes:
        return

    account_deleted_now = any(
        is_deleted_account_change(k, p, c) for k, p, c in changes
    )
    deliver_list = (
        [item for item in changes if item[0] == "name"]
        if (account_deleted_now and any(k == "name" for k, _, _ in changes))
        else changes
    )
    msg = update.effective_message
    if msg is not None and getattr(msg, "is_topic_message", False) and getattr(msg, "message_thread_id", None):
        same_topic_id = int(msg.message_thread_id)
    elif msg is not None and getattr(chat, "is_forum", False) and getattr(msg, "message_thread_id", None):
        same_topic_id = int(msg.message_thread_id)
    else:
        same_topic_id = 0
    if same_topic_id == 1:
        same_topic_id = 0

    for kind, previous, current in deliver_list:
        await deliver_sangmata_alert(
            context,
            chat.id,
            int(user.id),
            kind,
            previous,
            current,
            entity_deleted=account_deleted_now,
            force_topic_id=same_topic_id,
        )


async def observe_new_members(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Record baseline profile when a new member joins a tracked group (no join spam)."""
    chat = update.effective_chat
    msg = update.effective_message
    if not chat or not msg or not getattr(msg, "new_chat_members", None):
        return
    if not is_group_tracked_fast(chat.id, default_chat=TARGET_SANGMATA_CHAT):
        return
    if not enabled():
        return

    chat_title = str(getattr(chat, "title", "") or "")
    for member in msg.new_chat_members:
        if getattr(member, "is_bot", False):
            continue
        try:
            # Record/sync baseline silently; alerts trigger when they send a new message
            _sync_user_snapshot(chat.id, chat_title, member)
        except Exception as exc:
            print(f"SANGMATA: observe_new_members sync error: {exc!r}", flush=True)


async def seed_known_group_members(context: ContextTypes.DEFAULT_TYPE):
    """Initialize member profiles from groups already known to ELISHA."""
    try:
        from app.services.telethon_resolver import _get_client
        client = _get_client()

        if client is None:
            print("SANGMATA: Telethon client unavailable.", flush=True)
            return

        if not client.is_connected():
            await client.connect()

        if not await client.is_user_authorized():
            print("SANGMATA: Telethon session is unauthorized.", flush=True)
            return

        with connect_db() as db:
            already_seeded = db.execute(
                "SELECT 1 FROM sangmata_seed_state WHERE chat_id=?",
                (TARGET_SANGMATA_CHAT,),
            ).fetchone()
        if already_seeded:
            print("SANGMATA: Initial seed already completed; skipping restart scan.", flush=True)
            return

        entity = await client.get_entity(TARGET_SANGMATA_CHAT)
        known_groups = [(
            TARGET_SANGMATA_CHAT,
            getattr(entity, "title", "Scholar's Kingdom") or "Scholar's Kingdom",
        )]

        total = 0
        seed_ok = bool(known_groups)

        for chat_id, title in known_groups:
            try:
                entity = await client.get_entity(chat_id)
                user_batch = []
                group_batch = []

                async for user in client.iter_participants(entity):
                    if user is None or getattr(user, "bot", False):
                        continue
                    user_batch.append((
                        int(user.id),
                        getattr(user, "first_name", "") or "",
                        getattr(user, "last_name", "") or "",
                        getattr(user, "username", None),
                        time.time(),
                    ))
                    group_batch.append((chat_id, int(user.id), title))

                    if len(user_batch) >= 100:
                        with connect_db() as db:
                            db.executemany(
                                """INSERT OR IGNORE INTO sangmata_users
                                   (user_id, first_name, last_name, username, updated_at)
                                   VALUES (?, ?, ?, ?, ?)""",
                                user_batch,
                            )
                            db.executemany(
                                """INSERT OR IGNORE INTO sangmata_groups
                                   (chat_id, user_id, chat_title) VALUES (?, ?, ?)""",
                                group_batch,
                            )
                        total += len(user_batch)
                        user_batch.clear()
                        group_batch.clear()
                        await asyncio.sleep(0.1)

                if user_batch:
                    with connect_db() as db:
                        db.executemany(
                            """INSERT OR IGNORE INTO sangmata_users
                               (user_id, first_name, last_name, username, updated_at)
                               VALUES (?, ?, ?, ?, ?)""",
                            user_batch,
                        )
                        db.executemany(
                            """INSERT OR IGNORE INTO sangmata_groups
                               (chat_id, user_id, chat_title) VALUES (?, ?, ?)""",
                            group_batch,
                        )
                    total += len(user_batch)

                print(
                    f"SANGMATA: Scanned monitored group {title} ({chat_id})",
                    flush=True,
                )

            except Exception as exc:
                seed_ok = False
                print(
                    f"SANGMATA: Could not scan {title} ({chat_id}): {exc!r}",
                    flush=True,
                )

            await asyncio.sleep(0.5)

        if seed_ok:
            with connect_db() as db:
                db.execute(
                    "INSERT OR REPLACE INTO sangmata_seed_state(chat_id, completed_at) VALUES (?, ?)",
                    (TARGET_SANGMATA_CHAT, time.time()),
                )
        print(
            f"SANGMATA: One-time target-group seed finished; {total} member records processed.",
            flush=True,
        )

    except Exception as exc:
        print("SANGMATA: Initial scan failed:", repr(exc), flush=True)



async def _install_sangmata_raw_listener(client, context):
    """Listen for MTProto profile updates and resolve the updated user."""
    if getattr(client, "_sangmata_listener_installed", False):
        return

    from telethon import events, types

    async def on_profile_update(event):
        if not enabled():
            return

        if not isinstance(event, types.UpdateUserName):
            return

        user_id = getattr(event, "user_id", None)
        print(
            f"SANGMATA: PROFILE EVENT user={user_id}",
            flush=True,
        )
        if not user_id:
            return

        try:
            # UpdateUserName carries the user ID and new profile fields.
            first = getattr(event, "first_name", "") or ""
            last = getattr(event, "last_name", "") or ""
            raw_usernames = getattr(event, "usernames", None)
            username = next(
                (
                    getattr(item, "username", None)
                    for item in (raw_usernames or [])
                    if getattr(item, "active", False)
                ),
                None,
            )
            if username is None:
                username = getattr(event, "username", None)

            with connect_db() as db:
                old = db.execute(
                    "SELECT * FROM sangmata_users WHERE user_id=?",
                    (user_id,),
                ).fetchone()

                if old is None:
                    return

                old_name = " ".join(
                    x for x in (old["first_name"], old["last_name"]) if x
                ) or "-"
                new_name = " ".join(x for x in (first, last) if x) or "-"

                changes = []
                if old_name != new_name:
                    changes.append(("name", old_name, new_name))
                if old["username"] != username:
                    changes.append((
                        "username",
                        "@" + old["username"] if old["username"] else "-",
                        "@" + username if username else "-",
                    ))

                if not changes:
                    return

                db.execute(
                    """
                    UPDATE sangmata_users
                    SET first_name=?, last_name=?, username=?, updated_at=?
                    WHERE user_id=?
                    """,
                    (first, last, username, time.time(), user_id),
                )

                groups = db.execute(
                    "SELECT chat_id FROM sangmata_groups WHERE user_id=? AND chat_id=-1004424008724",
                    (user_id,),
                ).fetchall()

                for kind, previous, current in changes:
                    db.execute(
                        """
                        INSERT INTO sangmata_history
                        (user_id, change_type, old_value, new_value, created_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (user_id, kind, previous, current, time.time()),
                    )

            for kind, previous, current in changes:
                message = (
                    f"👀 User {user_id} changed {kind} "
                    f"from <code>{html.escape(str(previous))}</code> to <code>{html.escape(str(current))}</code>"
                )
                for group in groups:
                    try:
                        sent_message = await context.application.bot.send_message(
                            chat_id=group["chat_id"],
                            text=message,
                            parse_mode='HTML',
                        )
                        job_queue = context.application.job_queue
                        if job_queue is not None:
                            job_queue.run_once(
                                _delete_sangmata_notice,
                                when=300,
                                data=(sent_message.chat_id, sent_message.message_id),
                            )
                        print(
                            f"SANGMATA: Delivered {kind} update for {user_id} "
                            f"to {group['chat_id']}",
                            flush=True,
                        )
                    except Exception as exc:
                        print(
                            f"SANGMATA: Delivery failed for "
                            f"{group['chat_id']}: {exc!r}",
                            flush=True,
                        )
        except Exception as exc:
            print(
                f"SANGMATA: Profile event failed for {user_id}: {exc!r}",
                flush=True,
            )


    # ELISHA_OWNER_REACTION_GUARD_V1
    _reaction_in_flight = set()
    _reaction_last_success = {}

    async def on_owner_message_reactions(event):
        """Remove target bot reactions only from the owner's group messages."""
        import time
        from telethon import functions, utils
        from telethon.tl import types

        target_bot_id = 8910001844

        if not isinstance(event, types.UpdateMessageReactions):
            return

        peer = getattr(event, "peer", None)
        message_id = getattr(event, "msg_id", None)
        if peer is None or not message_id:
            return

        try:
            chat_id = utils.get_peer_id(peer)
            if chat_id != -1004424008724:
                return

            key = (chat_id, message_id)
            now = time.monotonic()

            # Ignore duplicate updates while an identical check is running.
            if key in _reaction_in_flight:
                return

            # Telegram may emit multiple updates for the same reaction.
            if now - _reaction_last_success.get(key, 0) < 1.0:
                return

            _reaction_in_flight.add(key)

            message = await client.get_messages(chat_id, ids=message_id)
            if not message or not getattr(message, "is_group", False):
                return

            if (not _elisha_is_owner(getattr(message, "sender_id", None))):
                return

            # Fast path: the raw update may already identify recent reactors.
            reaction_state = getattr(event, "reactions", None)
            recent = getattr(reaction_state, "recent_reactions", None) or []
            target_seen = any(
                utils.get_peer_id(item.peer_id) == target_bot_id
                for item in recent
                if getattr(item, "peer_id", None) is not None
            )

            # Fallback when the raw update doesn't expose the target reactor.
            if not target_seen:
                input_peer = await client.get_input_entity(chat_id)
                result = await client(
                    functions.messages.GetMessageReactionsListRequest(
                        peer=input_peer,
                        id=message_id,
                        limit=100,
                    )
                )
                target_seen = any(
                    utils.get_peer_id(item.peer_id) == target_bot_id
                    for item in (getattr(result, "reactions", None) or [])
                    if getattr(item, "peer_id", None) is not None
                )

            if not target_seen:
                return

            removed = await context.application.bot.delete_message_reaction(
                chat_id=chat_id,
                message_id=message_id,
                user_id=target_bot_id,
            )

            if removed:
                _reaction_last_success[key] = time.monotonic()
                print(
                    "OWNER REACTION GUARD: removed target reaction "
                    f"chat={chat_id} message={message_id}",
                    flush=True,
                )

        except Exception as exc:
            print(
                "OWNER REACTION GUARD: check/removal failed: "
                f"{exc!r}",
                flush=True,
            )
        finally:
            _reaction_in_flight.discard(
                (utils.get_peer_id(peer), message_id)
                if peer is not None and message_id
                else None
            )

    # Disabled instant MTProto on_profile_update — alerts now fire ONLY on new group message
    client.add_event_handler(
        on_owner_message_reactions,
        events.Raw(),
    )
    client._sangmata_listener_installed = True
    print("SANGMATA: Reaction guard installed (instant profile alerts OFF — message-only mode).", flush=True)



async def poll_profiles(context: ContextTypes.DEFAULT_TYPE):
    """Monitor profiles and keep the independent reaction guard installed."""
    target_chat = -1004424008724

    try:
        from app.services.telethon_resolver import _get_client
        from telethon import functions, utils

        client = _get_client()
        if client is None:
            print("SANGMATA: Telethon client unavailable.", flush=True)
            return

        if not client.is_connected():
            await client.connect()

        if not await client.is_user_authorized():
            print("SANGMATA: Telethon session unauthorized.", flush=True)
            return

        # Install reaction guard even when SangMata profile tracking is OFF.
        await _install_sangmata_raw_listener(client, context)

        if not enabled():
            return


        if not is_background_poll_enabled():
            return
        active_groups = get_active_groups(default_chat=TARGET_SANGMATA_CHAT)
        if not active_groups:
            return

        total_checked = 0
        for group_chat_id in active_groups:
            with connect_db() as db:
                rows = db.execute(
                    """
                    SELECT u.*
                    FROM sangmata_users AS u
                    WHERE EXISTS (
                        SELECT 1 FROM sangmata_groups AS g
                        WHERE g.user_id=u.user_id AND g.chat_id=?
                    )
                    ORDER BY u.updated_at ASC
                    LIMIT ?
                    """,
                    (group_chat_id, BATCH_SIZE),
                ).fetchall()

            if not rows:
                continue

            inputs = []
            input_rows = []

            for row in rows:
                try:
                    peer = await client.get_input_entity(int(row["user_id"]))
                    inputs.append(utils.get_input_user(peer))
                    input_rows.append(row)
                except Exception as exc:
                    print(
                        f"SANGMATA: Cannot resolve user {row['user_id']}: {exc!r}",
                        flush=True,
                    )

            if not inputs:
                continue

            entities = await client(functions.users.GetUsersRequest(id=inputs))
            profiles = {
                int(entity.id): entity
                for entity in entities
                if getattr(entity, "id", None) is not None
            }
            total_checked += len(profiles)

            for old in input_rows:
                user_id = int(old["user_id"])
                entity = profiles.get(user_id)
                if entity is None:
                    continue

                entity_deleted = bool(getattr(entity, "deleted", False))
                first = getattr(entity, "first_name", "") or ""
                last = getattr(entity, "last_name", "") or ""
                username = getattr(entity, "username", None)

                old_name = " ".join(x for x in (old["first_name"], old["last_name"]) if x) or "-"
                new_name = " ".join(x for x in (first, last) if x) or "-"

                changes = []
                if old_name != new_name:
                    changes.append(("name", old_name, new_name))

                if old["username"] != username:
                    changes.append((
                        "username",
                        "@" + old["username"] if old["username"] else "-",
                        "@" + username if username else "-",
                    ))

                with connect_db() as db:
                    db.execute(
                        """
                        UPDATE sangmata_users
                        SET first_name=?, last_name=?, username=?, updated_at=?
                        WHERE user_id=?
                        """,
                        (first, last, username, time.time(), user_id),
                    )
                    for kind, previous, current in changes:
                        db.execute(
                            """
                            INSERT INTO sangmata_history
                            (user_id, change_type, old_value, new_value, created_at)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (user_id, kind, previous, current, time.time()),
                        )

                account_deleted_now = entity_deleted or any(
                    is_deleted_account_change(k, p, c, entity_deleted=entity_deleted)
                    for k, p, c in changes
                )

                # If account was deleted and both name & username cleared to '-', send one clean tagged alert on name
                if account_deleted_now and any(k == "name" for k, _, _ in changes):
                    deliver_list = [item for item in changes if item[0] == "name"]
                else:
                    deliver_list = changes

                for kind, previous, current in deliver_list:
                    await deliver_sangmata_alert(
                        context,
                        group_chat_id,
                        user_id,
                        kind,
                        previous,
                        current,
                        entity_deleted=account_deleted_now,
                    )

        if total_checked:
            print(f"SANGMATA: Checked {total_checked} profiles across {len(active_groups)} group(s).", flush=True)
    except Exception as exc:
        print(f"SANGMATA: Batch poll failed: {exc!r}", flush=True)


async def _delete_sangmata_notice(context: ContextTypes.DEFAULT_TYPE):
    """Delete a SangMata notification after two minutes."""
    chat_id, message_id = context.job.data
    try:
        await context.bot.delete_message(
            chat_id=chat_id,
            message_id=message_id,
        )
        print(
            f"SANGMATA: Auto-deleted notification {message_id} "
            f"from {chat_id}",
            flush=True,
        )
    except Exception as exc:
        if "message to delete not found" not in str(exc).lower() and "can\'t be deleted" not in str(exc).lower():
            print(f"SANGMATA: Auto-delete failed: {exc!r}", flush=True)


def register_sangmata(application: Application):
    init_db()

    bind_sangmata_hooks(
        owner_id=OWNER_ID,
        get_enabled=enabled,
        set_enabled=set_enabled,
        connect_db=connect_db,
        poll_fn=poll_profiles,
        seed_fn=seed_known_group_members,
    )

    private = filters.ChatType.PRIVATE

    application.add_handler(
        CommandHandler("sangmata", sangmata_command, filters=private)
    )
    application.add_handler(
        CommandHandler("sangmataon", sangmata_on, filters=private)
    )
    application.add_handler(
        CommandHandler("sangmataoff", sangmata_off, filters=private)
    )
    application.add_handler(
        CommandHandler("namehistory", name_history, filters=private)
    )
    application.add_handler(
        CommandHandler("usernamehistory", username_history, filters=private)
    )

    # High-priority (-120) DM inline buttons & pending inputs so no catch-all handler in bot.py can shadow them
    application.add_handler(
        CallbackQueryHandler(sangmata_callback, pattern=r"^smpro:"),
        group=-120,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
            sangmata_pending_input,
        ),
        group=-120,
    )

    # Event-driven group tracking ONLY (new member join + new message)
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & filters.StatusUpdate.NEW_CHAT_MEMBERS,
            observe_new_members,
        ),
        group=19,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & ~filters.COMMAND,
            observe_group_message,
        ),
        group=20,
    )

    if application.job_queue is not None:
        # One-shot startup hook ONLY to install Telethon reaction guard (exits immediately when bg poll is OFF)
        application.job_queue.run_once(
            poll_profiles,
            when=10,
            name="sangmata_reaction_guard_boot",
        )
        sync_background_poll_job(application)
    else:
        print(
            "SANGMATA: Running in pure Event-Only mode (JobQueue unavailable).",
            flush=True,
        )

