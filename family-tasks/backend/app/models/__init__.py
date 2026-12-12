from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import JSON, TypeDecorator, Uuid


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator):
    impl = DateTime
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(DateTime(timezone=True))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)


JsonType = JSON().with_variant(JSONB, "postgresql")


class Family(TimestampMixin, Base):
    __tablename__ = "families"
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    invite_code: Mapped[str] = mapped_column(String(6), unique=True, index=True, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Africa/Cairo", nullable=False)
    default_language: Mapped[str] = mapped_column(String(2), default="en", nullable=False)


class User(TimestampMixin, Base):
    __tablename__ = "users"
    family_id: Mapped[UUID | None] = mapped_column(ForeignKey("families.id"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), unique=True, index=True)
    username: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    phone_verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), default="member", nullable=False)
    language: Mapped[str] = mapped_column(String(2), default="en", nullable=False)
    theme: Mapped[str] = mapped_column(String(16), default="system", nullable=False)
    avatar_color: Mapped[str] = mapped_column(String(16), default="#2F80ED", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notification_prefs: Mapped[dict] = mapped_column(JsonType, default=dict, nullable=False)
    quiet_hours_start: Mapped[str | None] = mapped_column(String(5), default="22:00")
    quiet_hours_end: Mapped[str | None] = mapped_column(String(5), default="07:00")
    points_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Task(TimestampMixin, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_family_status", "family_id", "status"),
        Index("ix_tasks_family_assignee_status", "family_id", "assignee_id", "status"),
        Index("ix_tasks_family_due", "family_id", "due_at"),
        UniqueConstraint("family_id", "series_id", "due_at", name="uq_task_series_due"),
    )
    family_id: Mapped[UUID] = mapped_column(ForeignKey("families.id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(2000), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="todo", nullable=False)
    priority: Mapped[str] = mapped_column(String(12), default="medium", nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    has_time: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    assignee_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    creator_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    completed_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    reminder_offset_minutes: Mapped[int | None] = mapped_column(Integer)
    points: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    series_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), index=True)
    recurrence_rule: Mapped[dict | None] = mapped_column(JsonType)
    rotate_assignees: Mapped[list | None] = mapped_column(JsonType)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class RajabCheckin(TimestampMixin, Base):
    __tablename__ = "rajab_checkins"
    __table_args__ = (
        UniqueConstraint(
            "family_id", "user_id", "day", "habit", name="uq_rajab_checkin_member_day_habit"
        ),
        CheckConstraint("status IN ('done', 'skipped')", name="ck_rajab_checkin_status"),
    )
    family_id: Mapped[UUID] = mapped_column(ForeignKey("families.id"), index=True, nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    habit: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)


class Comment(TimestampMixin, Base):
    __tablename__ = "comments"
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id"), index=True, nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    text: Mapped[str] = mapped_column(String(2000), nullable=False)
    edited_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class Notification(TimestampMixin, Base):
    __tablename__ = "notifications"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    task_id: Mapped[UUID | None] = mapped_column(ForeignKey("tasks.id"))
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    sent_push_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class PushSubscription(TimestampMixin, Base):
    __tablename__ = "push_subscriptions"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    endpoint: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    p256dh: Mapped[str] = mapped_column(Text, nullable=False)
    auth: Mapped[str] = mapped_column(Text, nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(500))
    last_success_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class RefreshToken(TimestampMixin, Base):
    __tablename__ = "refresh_tokens"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    device_info: Mapped[str | None] = mapped_column(String(500))


class PasswordResetToken(TimestampMixin, Base):
    __tablename__ = "password_reset_tokens"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class PhoneVerification(TimestampMixin, Base):
    __tablename__ = "phone_verifications"
    phone: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class ReminderSent(TimestampMixin, Base):
    __tablename__ = "reminders_sent"
    __table_args__ = (
        UniqueConstraint("task_id", "user_id", "due_at_snapshot", name="uq_reminder_task_user_due"),
    )
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    due_at_snapshot: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class SchedulerLock(Base):
    __tablename__ = "scheduler_locks"
    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    locked_until: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


__all__ = [
    "Base",
    "Family",
    "User",
    "Task",
    "RajabCheckin",
    "Comment",
    "Notification",
    "PushSubscription",
    "RefreshToken",
    "PasswordResetToken",
    "PhoneVerification",
    "ReminderSent",
    "SchedulerLock",
    "utcnow",
]
