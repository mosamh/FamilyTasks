import logging
import smtplib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from secrets import token_urlsafe

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.dependencies import get_current_user
from app.models import (
    Comment,
    Notification,
    PasswordResetToken,
    PhoneVerification,
    PushSubscription,
    RajabCheckin,
    RefreshToken,
    ReminderSent,
    Task,
    User,
    utcnow,
)
from app.schemas import (
    ChangePassword,
    LoginIn,
    MePatch,
    PasswordResetConfirm,
    PasswordResetRequest,
    PhoneLoginIn,
    PhoneRegisterIn,
    PhoneVerificationConfirm,
    PhoneVerificationRequest,
    RefreshIn,
    RegisterIn,
    TokenOut,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])
users_router = APIRouter(tags=["users"])
_attempts: dict[str, list[datetime]] = {}
logger = logging.getLogger(__name__)


def auth_rate_limit(request: Request) -> None:
    now = datetime.now(UTC)
    address = request.client.host if request.client else "unknown"
    recent = [item for item in _attempts.get(address, []) if now - item < timedelta(minutes=1)]
    if len(recent) >= 10:
        raise HTTPException(429, "Too many authentication attempts")
    recent.append(now)
    _attempts[address] = recent


def issue_tokens(db: Session, user: User, device_info: str | None) -> TokenOut:
    refresh, expires = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh),
            expires_at=expires,
            device_info=device_info,
        )
    )
    db.commit()
    db.refresh(user)
    return TokenOut(access_token=create_access_token(user.id), refresh_token=refresh, user=user)


@router.post("/register", response_model=UserOut, status_code=201)
def register(
    body: RegisterIn | PhoneRegisterIn,
    db: Session = Depends(get_db),
    _: None = Depends(auth_rate_limit),
):
    if isinstance(body, PhoneRegisterIn):
        if db.scalar(select(User.id).where(User.phone == body.phone)):
            raise HTTPException(409, "An account with this phone number already exists")
        verified_phone = db.scalar(
            select(PhoneVerification).where(
                PhoneVerification.phone == body.phone,
                PhoneVerification.verified_at.is_not(None),
                PhoneVerification.expires_at > datetime.now(UTC),
            )
        )
        if not verified_phone:
            raise HTTPException(403, "Phone number verification is required")
        user = User(
            name=body.name,
            phone=body.phone,
            phone_verified_at=utcnow(),
            password_hash=hash_password(body.password or token_urlsafe(32)),
        )
    else:
        if db.scalar(select(User.id).where(func.lower(User.email) == body.email)):
            raise HTTPException(409, "An account with this email already exists")
        user = User(
            name=body.name,
            email=body.email,
            password_hash=hash_password(body.password),
        )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists") from None
    db.refresh(user)
    return user


@router.post("/phone-verification/request")
def request_phone_verification(
    body: PhoneVerificationRequest,
    db: Session = Depends(get_db),
    _: None = Depends(auth_rate_limit),
):
    existing = db.scalar(
        select(PhoneVerification)
        .where(PhoneVerification.phone == body.phone, PhoneVerification.verified_at.is_(None))
        .order_by(PhoneVerification.created_at.desc())
    )
    if existing and existing.created_at:
        age = datetime.now(UTC) - _as_utc(existing.created_at)
        if age < timedelta(seconds=60):
            raise HTTPException(429, "Please wait before requesting another code")
        db.delete(existing)
    code = "123456"
    verification = PhoneVerification(
        phone=body.phone,
        code_hash=hash_token(code),
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
    )
    db.add(verification)
    db.commit()
    return {
        "message": "Verification code sent",
        "expires_at": verification.expires_at.isoformat(),
        "development_code": code,
    }


@router.post("/phone-verification/confirm")
def confirm_phone_verification(
    body: PhoneVerificationConfirm,
    db: Session = Depends(get_db),
    _: None = Depends(auth_rate_limit),
):
    verification = db.scalar(
        select(PhoneVerification)
        .where(
            PhoneVerification.phone == body.phone,
            PhoneVerification.verified_at.is_(None),
        )
        .order_by(PhoneVerification.created_at.desc())
    )
    if not verification or verification.expires_at <= datetime.now(UTC):
        raise HTTPException(400, "Invalid or expired verification code")
    if verification.attempts >= 5:
        raise HTTPException(429, "Too many verification attempts")
    if body.code != "123456" or verification.code_hash != hash_token("123456"):
        verification.attempts += 1
        db.commit()
        raise HTTPException(400, "Invalid verification code")
    verification.verified_at = utcnow()
    user = db.scalar(select(User).where(User.phone == body.phone))
    if user:
        user.phone_verified_at = utcnow()
    db.commit()
    return {"message": "Phone number verified"}


@router.post("/login", response_model=TokenOut)
def login(
    body: LoginIn | PhoneLoginIn,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(auth_rate_limit),
):
    if isinstance(body, PhoneLoginIn):
        verification = db.scalar(
            select(PhoneVerification).where(
                PhoneVerification.phone == body.phone,
                PhoneVerification.verified_at.is_not(None),
                PhoneVerification.expires_at > datetime.now(UTC),
            )
        )
        if not verification:
            raise HTTPException(403, "Phone number verification is required")
        user = db.scalar(select(User).where(User.phone == body.phone))
        if not user or not user.is_active:
            raise HTTPException(401, "Phone number is not registered")
        if user.phone and not user.phone_verified_at:
            raise HTTPException(403, "Phone number verification is required")
    else:
        identifier = body.email_or_username
        user = db.scalar(
            select(User).where(
                or_(
                    func.lower(User.email) == identifier,
                    func.lower(User.username) == identifier,
                    User.phone == identifier,
                )
            )
        )
        if (
            not user
            or not user.is_active
            or not verify_password(body.password, user.password_hash)
        ):
            raise HTTPException(401, "Email, username, or password is incorrect")
    return issue_tokens(db, user, request.headers.get("user-agent", "")[:500])


@router.post("/refresh", response_model=TokenOut)
def refresh(
    body: RefreshIn,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(auth_rate_limit),
):
    row = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token))
    )
    now = datetime.now(UTC)
    if not row or row.revoked_at or _as_utc(row.expires_at) <= now:
        raise HTTPException(401, "Invalid or expired refresh token")
    user = db.get(User, row.user_id)
    if not user or not user.is_active:
        raise HTTPException(401, "User is inactive or unavailable")
    claimed = db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.id == row.id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > now,
        )
        .values(revoked_at=now)
    )
    if not claimed.rowcount:
        db.rollback()
        raise HTTPException(401, "Invalid or expired refresh token")
    return issue_tokens(db, user, request.headers.get("user-agent", "")[:500])


@router.post("/logout", status_code=204)
def logout(
    body: RefreshIn,
    db: Session = Depends(get_db),
    _: None = Depends(auth_rate_limit),
):
    row = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token))
    )
    if row and row.revoked_at is None:
        row.revoked_at = utcnow()
        db.commit()
    return Response(status_code=204)


@router.post("/password-reset/request")
def request_password_reset(
    body: PasswordResetRequest,
    db: Session = Depends(get_db),
    _: None = Depends(auth_rate_limit),
):
    user = db.scalar(select(User).where(func.lower(User.email) == str(body.email).lower()))
    response = {"message": "If the account exists, password reset instructions have been sent."}
    if user:
        token = token_urlsafe(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(token),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        db.commit()
        if settings.smtp_host:
            message = EmailMessage()
            message["Subject"] = "Reset your Family Tasks password"
            message["From"] = settings.smtp_username or settings.vapid_subject.replace(
                "mailto:", ""
            )
            message["To"] = user.email
            message.set_content(
                f"Reset your password: "
                f"{settings.app_base_url.rstrip('/')}/reset-password?token={token}"
            )
            try:
                with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
                    smtp.starttls()
                    if settings.smtp_username:
                        smtp.login(settings.smtp_username, settings.smtp_password)
                    smtp.send_message(message)
            except (OSError, smtplib.SMTPException):
                logger.exception("Password reset email delivery failed")
        # Until SMTP is configured, expose the token only in development for local testing.
        elif settings.env == "dev":
            response["development_token"] = token
    return response


@router.post("/password-reset/confirm")
def confirm_password_reset(
    body: PasswordResetConfirm,
    db: Session = Depends(get_db),
    _: None = Depends(auth_rate_limit),
):
    row = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == hash_token(body.token),
            PasswordResetToken.used_at.is_(None),
        )
    )
    if not row or _as_utc(row.expires_at) <= datetime.now(UTC):
        raise HTTPException(400, "Invalid or expired password reset token")
    user = db.get(User, row.user_id)
    user.password_hash = hash_password(body.new_password)
    row.used_at = utcnow()
    for token in db.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None),
        )
    ):
        token.revoked_at = utcnow()
    db.commit()
    return {"message": "Password changed"}


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


@users_router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@users_router.patch("/me", response_model=UserOut)
def update_me(
    body: MePatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = body.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(user, key, value)
    db.commit()
    db.refresh(user)
    return user


@users_router.post("/me/password")
def change_password(
    body: ChangePassword,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(body.current, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    user.password_hash = hash_password(body.new)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.commit()
    return {"message": "Password changed"}


@users_router.get("/me/export")
def export_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models import Comment, Notification, Task

    tasks = (
        db.scalars(
            select(Task).where(Task.family_id == user.family_id, Task.deleted_at.is_(None))
        ).all()
        if user.family_id
        else []
    )
    task_ids = [task.id for task in tasks]
    comments = (
        db.scalars(select(Comment).where(Comment.task_id.in_(task_ids))).all() if task_ids else []
    )
    notifications = db.scalars(select(Notification).where(Notification.user_id == user.id)).all()
    rajab_checkins = db.scalars(
        select(RajabCheckin).where(RajabCheckin.user_id == user.id)
    ).all()
    return {
        "user": UserOut.model_validate(user).model_dump(mode="json"),
        "tasks": [
            dict(
                id=str(t.id),
                title=t.title,
                description=t.description,
                status=t.status,
                priority=t.priority,
                due_at=t.due_at.isoformat() if t.due_at else None,
            )
            for t in tasks
        ],
        "comments": [
            dict(
                id=str(c.id),
                task_id=str(c.task_id),
                text=c.text,
                created_at=c.created_at.isoformat(),
            )
            for c in comments
        ],
        "notifications": [
            dict(id=str(n.id), type=n.type, title=n.title, body=n.body) for n in notifications
        ],
        "rajab_checkins": [
            dict(day=checkin.day.isoformat(), habit=checkin.habit, status=checkin.status)
            for checkin in rajab_checkins
        ],
    }


@users_router.delete("/me", status_code=204)
def delete_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    family_id = user.family_id
    replacement_admin = None
    if user.role == "admin" and user.family_id:
        replacement_admin = db.scalar(
            select(User).where(
                User.family_id == family_id,
                User.id != user.id,
                User.role == "admin",
                User.is_active.is_(True),
            )
        )
        if not replacement_admin:
            raise HTTPException(409, "The last administrator cannot delete their account")
    elif family_id:
        replacement_admin = db.scalar(
            select(User).where(
                User.family_id == family_id,
                User.role == "admin",
                User.is_active.is_(True),
            )
        )
    if family_id:
        if not replacement_admin:
            raise HTTPException(409, "The family must retain an active administrator")
        db.execute(
            update(Task)
            .where(Task.family_id == family_id, Task.creator_id == user.id)
            .values(creator_id=replacement_admin.id)
        )
        db.execute(
            update(Task)
            .where(Task.family_id == family_id, Task.completed_by == user.id)
            .values(completed_by=None)
        )
        db.execute(
            update(Task)
            .where(Task.family_id == family_id, Task.assignee_id == user.id)
            .values(assignee_id=None)
        )
        for task in db.scalars(select(Task).where(Task.family_id == family_id)):
            if task.rotate_assignees:
                task.rotate_assignees = [
                    member_id
                    for member_id in task.rotate_assignees
                    if str(member_id) != str(user.id)
                ]
    db.execute(delete(Comment).where(Comment.user_id == user.id))
    db.execute(delete(Notification).where(Notification.user_id == user.id))
    db.execute(delete(PushSubscription).where(PushSubscription.user_id == user.id))
    db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
    db.execute(delete(ReminderSent).where(ReminderSent.user_id == user.id))
    db.execute(delete(RajabCheckin).where(RajabCheckin.user_id == user.id))
    user.name = "Deleted user"
    user.email = None
    user.username = None
    user.password_hash = hash_password(token_urlsafe(32))
    user.family_id = None
    user.is_active = False
    db.commit()
    return Response(status_code=204)
