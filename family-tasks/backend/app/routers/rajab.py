from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.dependencies import require_family
from app.models import RajabCheckin, User

router = APIRouter(prefix="/rajab", tags=["rajab tracker"])

START_DATE = date(2026, 12, 10)
END_DATE = date(2027, 1, 8)
FIRST_FASTING_DAY = date(2026, 12, 14)
HABITS = {
    "morning_remembrance",
    "evening_remembrance",
    "quran",
    "salawat",
    "istighfar",
    "qiyam",
    "dua",
    "fasting",
    "weekly_lesson",
}


class CheckinUpdate(BaseModel):
    day: date
    habit: str
    status: Literal["done", "skipped"] | None


def planned_habits(day: date) -> set[str]:
    if not START_DATE <= day <= END_DATE:
        return set()
    habits = {
        "morning_remembrance",
        "evening_remembrance",
        "quran",
        "salawat",
        "istighfar",
        "qiyam",
        "dua",
    }
    if day >= FIRST_FASTING_DAY and day.weekday() in {0, 3}:
        habits.add("fasting")
    if day.weekday() == 3:
        habits.add("weekly_lesson")
    return habits


@router.get("")
def get_tracker(user: User = Depends(require_family), db: Session = Depends(get_db)):
    members = db.scalars(
        select(User)
        .where(User.family_id == user.family_id, User.is_active.is_(True))
        .order_by(User.created_at, User.id)
    ).all()
    checkins = db.scalars(
        select(RajabCheckin).where(
            RajabCheckin.family_id == user.family_id,
            RajabCheckin.day >= START_DATE,
            RajabCheckin.day <= END_DATE,
        )
    ).all()
    return {
        "members": [
            {"id": member.id, "name": member.name, "avatar_color": member.avatar_color}
            for member in members
        ],
        "checkins": [
            {
                "user_id": checkin.user_id,
                "day": checkin.day,
                "habit": checkin.habit,
                "status": checkin.status,
            }
            for checkin in checkins
        ],
    }


@router.put("/checkins")
def update_checkin(
    payload: CheckinUpdate,
    user: User = Depends(require_family),
    db: Session = Depends(get_db),
):
    if payload.habit not in HABITS or payload.habit not in planned_habits(payload.day):
        raise HTTPException(422, "This habit is not planned for that day")

    checkin = db.scalar(
        select(RajabCheckin).where(
            RajabCheckin.family_id == user.family_id,
            RajabCheckin.user_id == user.id,
            RajabCheckin.day == payload.day,
            RajabCheckin.habit == payload.habit,
        )
    )
    if payload.status is None:
        if checkin:
            db.delete(checkin)
    elif checkin:
        checkin.status = payload.status
    else:
        db.add(
            RajabCheckin(
                family_id=user.family_id,
                user_id=user.id,
                day=payload.day,
                habit=payload.habit,
                status=payload.status,
            )
        )
    db.commit()
    return {"ok": True}
