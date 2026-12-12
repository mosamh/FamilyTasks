from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import hash_password, new_invite_code
from app.dependencies import get_current_user, require_admin, require_family
from app.models import (
    Comment,
    Family,
    Notification,
    RajabCheckin,
    RefreshToken,
    ReminderSent,
    Task,
    User,
    utcnow,
)
from app.schemas import (
    FamilyCreate,
    FamilyJoin,
    FamilyOut,
    FamilyPatch,
    MemberCreate,
    MemberPatch,
    UserOut,
)

router = APIRouter(prefix="/families", tags=["families"])


def _unique_invite_code(db: Session) -> str:
    for _ in range(10):
        code = new_invite_code()
        if not db.scalar(select(Family.id).where(Family.invite_code == code)):
            return code
    raise HTTPException(503, "Unable to generate an invite code")


def _family_response(family: Family, user: User, db: Session) -> FamilyOut:
    members = list(
        db.scalars(
            select(User).where(
                User.family_id == family.id,
                User.is_active.is_(True),
            )
        )
    )
    return FamilyOut(
        id=family.id,
        name=family.name,
        invite_code=family.invite_code if user.role == "admin" else "",
        timezone=family.timezone,
        default_language=family.default_language,
        members=members,
    )


@router.post("", response_model=FamilyOut, status_code=201)
def create_family(
    body: FamilyCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if user.family_id:
        raise HTTPException(409, "You already belong to a family")
    family = Family(
        name=body.name.strip(), timezone=body.timezone, invite_code=_unique_invite_code(db)
    )
    db.add(family)
    db.flush()
    user.family_id = family.id
    user.role = "admin"
    db.commit()
    db.refresh(family)
    return _family_response(family, user, db)


@router.post("/join", response_model=FamilyOut)
def join_family(
    body: FamilyJoin, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if user.family_id:
        raise HTTPException(409, "You already belong to a family")
    family = db.scalar(select(Family).where(Family.invite_code == body.invite_code.upper()))
    if not family:
        raise HTTPException(404, "Invite code not found")
    user.family_id = family.id
    user.role = "member"
    db.commit()
    db.refresh(family)
    return _family_response(family, user, db)


@router.get("/me", response_model=FamilyOut)
def get_family(user: User = Depends(require_family), db: Session = Depends(get_db)):
    family = db.get(Family, user.family_id)
    if not family:
        raise HTTPException(404, "Family not found")
    return _family_response(family, user, db)


@router.patch("/me", response_model=FamilyOut)
def update_family(
    body: FamilyPatch,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    family = db.get(Family, user.family_id)
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(family, key, value)
    db.commit()
    db.refresh(family)
    return _family_response(family, user, db)


@router.post("/me/invite-code/rotate", response_model=FamilyOut)
def rotate_invite_code(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    family = db.get(Family, user.family_id)
    family.invite_code = _unique_invite_code(db)
    db.commit()
    db.refresh(family)
    return _family_response(family, user, db)


@router.delete("/me", status_code=204)
def delete_family(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    family = db.get(Family, user.family_id)
    if not family:
        raise HTTPException(404, "Family not found")
    member_count = db.scalar(
        select(func.count(User.id)).where(
            User.family_id == family.id,
            User.is_active.is_(True),
        )
    )
    if member_count and member_count > 1:
        raise HTTPException(409, "Remove all other family members before deleting the family")
    tasks = list(db.scalars(select(Task).where(Task.family_id == family.id)))
    for task in tasks:
        db.execute(delete(Comment).where(Comment.task_id == task.id))
        db.execute(delete(Notification).where(Notification.task_id == task.id))
        db.execute(delete(ReminderSent).where(ReminderSent.task_id == task.id))
    db.execute(delete(Task).where(Task.family_id == family.id))
    db.execute(delete(RajabCheckin).where(RajabCheckin.family_id == family.id))
    user.family_id = None
    user.role = "member"
    db.delete(family)
    db.commit()
    return Response(status_code=204)


@router.post("/me/members", response_model=UserOut, status_code=201)
def create_member(
    body: MemberCreate, user: User = Depends(require_admin), db: Session = Depends(get_db)
):
    email = str(body.email).lower() if body.email else None
    username = body.username.lower() if body.username else None
    member = User(
        family_id=user.family_id,
        name=body.name.strip(),
        email=email,
        username=username,
        role=body.role,
        password_hash=hash_password(body.password),
    )
    db.add(member)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email or username is already in use") from None
    db.refresh(member)
    return member


@router.patch("/me/members/{user_id}", response_model=UserOut)
def update_member(
    user_id: UUID,
    body: MemberPatch,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    member = db.scalar(select(User).where(User.id == user_id, User.family_id == user.family_id))
    if not member:
        raise HTTPException(404, "Member not found")
    changes = body.model_dump(exclude_unset=True)
    temporary_password = changes.pop("temporary_password", None)
    if temporary_password:
        member.password_hash = hash_password(temporary_password)
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == member.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
    if member.role == "admin" and changes.get("role") not in (None, "admin"):
        admins = db.scalar(
            select(func.count(User.id)).where(
                User.family_id == user.family_id,
                User.role == "admin",
                User.is_active.is_(True),
            )
        )
        if admins <= 1:
            raise HTTPException(409, "The last administrator cannot be demoted")
    if changes.get("is_active") is False and member.role == "admin":
        admins = db.scalar(
            select(func.count(User.id)).where(
                User.family_id == user.family_id,
                User.role == "admin",
                User.is_active.is_(True),
            )
        )
        if admins <= 1:
            raise HTTPException(409, "The last administrator cannot be deactivated")
    for key, value in changes.items():
        if value is not None:
            setattr(member, key, value)
    db.commit()
    db.refresh(member)
    return member


@router.delete("/me/members/{user_id}", status_code=204)
def remove_member(
    user_id: UUID, user: User = Depends(require_admin), db: Session = Depends(get_db)
):
    member = db.scalar(select(User).where(User.id == user_id, User.family_id == user.family_id))
    if not member:
        raise HTTPException(404, "Member not found")
    if member.id == user.id:
        raise HTTPException(409, "Use account deletion to remove yourself")
    if member.role == "admin":
        admins = db.scalar(
            select(func.count(User.id)).where(
                User.family_id == user.family_id,
                User.role == "admin",
                User.is_active.is_(True),
            )
        )
        if admins <= 1:
            raise HTTPException(409, "The last administrator cannot leave")
    member.family_id = None
    member.role = "member"
    member.is_active = False
    db.execute(delete(RajabCheckin).where(RajabCheckin.user_id == member.id))
    db.commit()
    return None
