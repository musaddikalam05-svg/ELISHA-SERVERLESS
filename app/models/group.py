from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    chat_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    is_bot_admin: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    is_approved: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    # When enabled, incoming group messages are deleted automatically.
    mute_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    # Persistent auto-delete expiry time.
    mute_until: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
        default=None,
    )

    # Original Telegram chat permissions saved before whole-group mute.
    muted_permissions: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        default=None,
    )

    # JSON list of Telegram user IDs observed in this group.
    quiz_thread_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        default=None,
    )

    # Forum topic where live quiz leaderboard messages are posted.
    live_leaderboard_thread_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        default=None,
    )

    # Forum topic where daily Yakeen announcements are posted.
    yakeen_announcement_thread_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        default=None,
    )

    # Telegram message ID of the latest daily Yakeen announcement.
    yakeen_announcement_message_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        default=None,
    )

    # Telegram message ID of the latest daily NRTS announcement.
    yakeen_announcement_nrts_message_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        default=None,
    )

    # Enable/disable daily Yakeen announcements for the configured topic.
    yakeen_announcement_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="1",
    )
    member_ids: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        default="[]",
    )

    # AI-generated group welcome/rejoin/leave messages.
    welcome_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    # Enable/disable /profile for this group.
    profile_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="1",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
