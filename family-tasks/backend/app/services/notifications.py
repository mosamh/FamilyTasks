from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Notification, User


def create_notification(
    db: Session,
    user_id: UUID,
    family_id: UUID,
    kind: str,
    title: str,
    body: str = "",
    task_id: UUID | None = None,
) -> Notification | None:
    user = db.scalar(
        select(User).where(
            User.id == user_id,
            User.family_id == family_id,
            User.is_active.is_(True),
        )
    )
    if not user or (user.notification_prefs or {}).get(kind, True) is False:
        return None
    notification = Notification(user_id=user_id, type=kind, title=title, body=body, task_id=task_id)
    db.add(notification)
    return notification
