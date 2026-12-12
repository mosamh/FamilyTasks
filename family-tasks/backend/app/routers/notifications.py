from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.dependencies import get_current_user
from app.models import Notification, PushSubscription, User, utcnow
from app.schemas import NotificationOut, NotificationPage, PushSubscribe, PushUnsubscribe

router = APIRouter(tags=["notifications"])


@router.get("/notifications", response_model=NotificationPage)
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    offset = 0
    if cursor:
        try:
            offset = max(0, int(cursor))
        except ValueError:
            raise HTTPException(422, "Invalid cursor") from None
    items = list(
        db.scalars(query.order_by(Notification.created_at.desc()).offset(offset).limit(limit + 1))
    )
    more = len(items) > limit
    return {
        "items": items[:limit],
        "next_cursor": str(offset + limit) if more else None,
    }


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_read(
    notification_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user.id,
        )
    )
    if not notification:
        raise HTTPException(404, "Notification not found")
    notification.read_at = notification.read_at or utcnow()
    db.commit()
    db.refresh(notification)
    return notification


@router.post("/notifications/read-all")
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Notification).where(
            Notification.user_id == user.id,
            Notification.read_at.is_(None),
        )
    )
    now = utcnow()
    count = 0
    for notification in rows:
        notification.read_at = now
        count += 1
    db.commit()
    return {"updated": count}


@router.get("/push/vapid-public-key")
def vapid_key():
    return {"public_key": settings.vapid_public_key}


@router.post("/push/subscribe", status_code=201)
def subscribe(
    body: PushSubscribe,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    user_agent: str | None = Header(default=None, alias="User-Agent"),
):
    subscription = db.scalar(
        select(PushSubscription).where(PushSubscription.endpoint == body.endpoint)
    )
    if subscription and subscription.user_id != user.id:
        subscription.user_id = user.id
    elif not subscription:
        subscription = PushSubscription(
            user_id=user.id,
            endpoint=body.endpoint,
            p256dh=body.keys.p256dh,
            auth=body.keys.auth,
        )
        db.add(subscription)
    subscription.p256dh = body.keys.p256dh
    subscription.auth = body.keys.auth
    subscription.user_agent = user_agent
    db.commit()
    return {"subscribed": True}


@router.delete("/push/subscribe", status_code=204)
def unsubscribe(
    body: PushUnsubscribe,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(PushSubscription).filter(
        PushSubscription.user_id == user.id,
        PushSubscription.endpoint == body.endpoint,
    ).delete(synchronize_session=False)
    db.commit()
    return None
