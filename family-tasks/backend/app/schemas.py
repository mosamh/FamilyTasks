import re
from datetime import datetime
from ipaddress import ip_address
from typing import Literal
from urllib.parse import urlparse
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).lower()

    @field_validator("name")
    @classmethod
    def nonblank_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name is required")
        return value


class PhoneRegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=8, max_length=32)
    password: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        digits = re.sub(r"\D", "", value)
        if len(digits) < 8 or len(digits) > 15:
            raise ValueError("Enter a valid phone number")
        return f"+{digits}"

    @field_validator("name")
    @classmethod
    def nonblank_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name is required")
        return value


class LoginIn(BaseModel):
    email_or_username: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email_or_username")
    @classmethod
    def normalize_identifier(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Email or username is required")
        return value.lower()


class PhoneLoginIn(BaseModel):
    phone: str = Field(min_length=8, max_length=32)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        digits = re.sub(r"\D", "", value)
        if len(digits) < 8 or len(digits) > 15:
            raise ValueError("Enter a valid phone number")
        return f"+{digits}"


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=256)


class PhoneVerificationRequest(BaseModel):
    phone: str = Field(min_length=8, max_length=32)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        digits = re.sub(r"\D", "", value)
        if len(digits) < 8 or len(digits) > 15:
            raise ValueError("Enter a valid phone number")
        return f"+{digits}"


class PhoneVerificationConfirm(BaseModel):
    phone: str = Field(min_length=8, max_length=32)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        digits = re.sub(r"\D", "", value)
        if len(digits) < 8 or len(digits) > 15:
            raise ValueError("Enter a valid phone number")
        return f"+{digits}"


class UserOut(ORMModel):
    id: UUID
    name: str
    email: str | None
    username: str | None
    phone: str | None
    phone_verified_at: datetime | None
    family_id: UUID | None
    role: str
    language: str
    theme: str
    avatar_color: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


class FamilyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    timezone: str = "Africa/Cairo"

    @field_validator("name")
    @classmethod
    def nonblank_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name is required")
        return value

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError:
            raise ValueError("Unknown timezone") from None
        return value


class FamilyJoin(BaseModel):
    invite_code: str = Field(min_length=6, max_length=6)


class FamilyPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    timezone: str | None = Field(default=None, max_length=64)

    @field_validator("name")
    @classmethod
    def nonblank_name(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()
            if not value:
                raise ValueError("Name cannot be blank")
        return value

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except ZoneInfoNotFoundError:
                raise ValueError("Unknown timezone") from None
        return value


class MemberCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    role: Literal["member", "child"] = "child"
    email: EmailStr | None = None
    username: str | None = Field(
        default=None, min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$"
    )

    @field_validator("name")
    @classmethod
    def nonblank_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name is required")
        return value

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str | None) -> str | None:
        return value.strip().lower() if value is not None else None

    @model_validator(mode="after")
    def require_login_identifier(self):
        if self.role == "member" and not self.email:
            raise ValueError("Member accounts require an email address")
        if self.role == "child" and not self.email and not self.username:
            raise ValueError("Child accounts require a username or email address")
        return self


class MemberPatch(BaseModel):
    role: Literal["admin", "member", "child"] | None = None
    is_active: bool | None = None
    temporary_password: str | None = Field(default=None, min_length=8, max_length=128)


class FamilyOut(ORMModel):
    id: UUID
    name: str
    invite_code: str
    timezone: str
    default_language: str
    members: list[UserOut] = Field(default_factory=list)


class MePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    language: Literal["en", "ar"] | None = None
    theme: Literal["system", "light", "dark"] | None = None
    notification_prefs: dict[str, bool] | None = None
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None

    @field_validator("name")
    @classmethod
    def nonblank_name(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()
            if not value:
                raise ValueError("Name cannot be blank")
        return value

    @field_validator("quiet_hours_start", "quiet_hours_end")
    @classmethod
    def valid_quiet_hour(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                datetime.strptime(value, "%H:%M")
            except ValueError:
                raise ValueError("Quiet hours must use HH:MM") from None
        return value


class ChangePassword(BaseModel):
    current: str = Field(max_length=128)
    new: str = Field(min_length=8, max_length=128)


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    priority: Literal["low", "medium", "high"] = "medium"
    due_at: datetime | None = None
    has_time: bool = False
    assignee_id: UUID | None = None
    reminder_offset_minutes: int | None = Field(default=None, ge=0, le=525600)
    recurrence_rule: dict | None = None
    rotate_assignees: list[UUID] | None = None

    @field_validator("title")
    @classmethod
    def nonblank_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title is required")
        return value


class TaskPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    status: Literal["todo", "in_progress", "done"] | None = None
    priority: Literal["low", "medium", "high"] | None = None
    due_at: datetime | None = None
    has_time: bool | None = None
    assignee_id: UUID | None = None
    reminder_offset_minutes: int | None = Field(default=None, ge=0, le=525600)
    recurrence_rule: dict | None = None
    rotate_assignees: list[UUID] | None = None
    scope: Literal["this", "future"] = "this"

    @field_validator("title")
    @classmethod
    def nonblank_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be blank")
        return value


class AssigneeOut(BaseModel):
    id: UUID
    name: str
    avatar_color: str


class TaskOut(ORMModel):
    id: UUID
    title: str
    description: str
    status: str
    priority: str
    due_at: datetime | None
    has_time: bool
    assignee_id: UUID | None
    creator_id: UUID
    completed_at: datetime | None
    completed_by: UUID | None
    reminder_offset_minutes: int | None
    series_id: UUID | None
    recurrence_rule: dict | None
    rotate_assignees: list | None
    created_at: datetime
    is_overdue: bool = False
    comment_count: int = 0
    assignee: AssigneeOut | None = None


class CommentCreate(BaseModel):
    text: str = Field(min_length=1, max_length=2000)

    @field_validator("text")
    @classmethod
    def nonblank_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Comment cannot be blank")
        return value


class CommentPatch(BaseModel):
    text: str = Field(min_length=1, max_length=2000)

    @field_validator("text")
    @classmethod
    def nonblank_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Comment cannot be blank")
        return value


class CommentOut(ORMModel):
    id: UUID
    task_id: UUID
    user_id: UUID
    text: str
    edited_at: datetime | None
    created_at: datetime


class CommentPage(BaseModel):
    items: list[CommentOut]
    next_cursor: str | None = None


class NotificationOut(ORMModel):
    id: UUID
    type: str
    task_id: UUID | None
    title: str
    body: str
    read_at: datetime | None
    created_at: datetime


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    next_cursor: str | None = None


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=512)
    auth: str = Field(min_length=1, max_length=512)


class PushSubscribe(BaseModel):
    endpoint: str = Field(max_length=2048)
    keys: PushKeys

    @field_validator("endpoint")
    @classmethod
    def secure_push_endpoint(cls, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("Push endpoint must use HTTPS")
        hostname = parsed.hostname.lower().rstrip(".")
        if hostname in {"localhost"} or hostname.endswith(
            (".local", ".localhost", ".internal", ".test", ".invalid")
        ):
            raise ValueError("Push endpoint must be publicly routable")
        try:
            address = ip_address(hostname)
        except ValueError:
            address = None
        if address is not None and not address.is_global:
            raise ValueError("Push endpoint must be publicly routable")
        if parsed.username or parsed.password:
            raise ValueError("Push endpoint cannot contain credentials")
        return value


class PushUnsubscribe(BaseModel):
    endpoint: str = Field(min_length=1, max_length=2048)


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)
