import json
import logging
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import (
    Comment,
    Family,
    Notification,
    PushSubscription,
    ReminderSent,
    SchedulerLock,
    Task,
    User,
    utcnow,
)
from app.services.notifications import create_notification

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler(timezone="UTC")


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _quiet_now(user: User, family: Family, now: datetime) -> bool:
    if not user.quiet_hours_start or not user.quiet_hours_end:
        return False
    try:
        local = now.astimezone(ZoneInfo(family.timezone))
        start = time.fromisoformat(user.quiet_hours_start)
        end = time.fromisoformat(user.quiet_hours_end)
    except (ValueError, KeyError):
        return False
    current = local.timetz().replace(tzinfo=None)
    return start <= current < end if start <= end else current >= start or current < end


def _acquire_lock(db: Session, name: str, now: datetime) -> bool:
    until = now + timedelta(seconds=55)
    result = db.execute(
        update(SchedulerLock)
        .where(
            SchedulerLock.name == name,
            SchedulerLock.locked_until < now,
        )
        .values(locked_until=until)
    )
    if result.rowcount:
        db.commit()
        return True
    if db.get(SchedulerLock, name):
        db.rollback()
        return False
    try:
        db.add(SchedulerLock(name=name, locked_until=until))
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def _send_push(db: Session, notification: Notification) -> None:
    if not settings.vapid_public_key or not settings.vapid_private_key:
        return
    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        logger.warning("pywebpush is not installed")
        return
    subscriptions = list(
        db.scalars(
            select(PushSubscription).where(
                PushSubscription.user_id == notification.user_id,
            )
        )
    )
    for subscription in subscriptions:
        try:
            webpush(
                subscription_info={
                    "endpoint": subscription.endpoint,
                    "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
                },
                data=json.dumps(
                    {
                        "title": notification.title,
                        "body": notification.body,
                        "task_id": str(notification.task_id) if notification.task_id else None,
                    }
                ),
                vapid_private_key=settings.vapid_private_key,
                vapid_claims={"sub": settings.vapid_subject},
            )
            subscription.last_success_at = utcnow()
            notification.sent_push_at = utcnow()
        except WebPushException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in (404, 410):
                db.delete(subscription)
            else:
                logger.warning("Push delivery failed: %s", exc)
    db.commit()


def process_reminders(db: Session | None = None, now: datetime | None = None) -> None:
    owns_session = db is None
    db = db or SessionLocal()
    now = _utc(now or datetime.now(UTC))
    try:
        if not _acquire_lock(db, "reminders", now):
            return
        rows = db.execute(
            select(Task, User, Family)
            .join(
                User,
                (User.id == Task.assignee_id)
                & (User.family_id == Task.family_id)
                & User.is_active.is_(True),
            )
            .join(Family, Family.id == Task.family_id)
            .where(
                Task.status != "done",
                Task.deleted_at.is_(None),
                Task.due_at.is_not(None),
                Task.reminder_offset_minutes.is_not(None),
                Task.due_at <= now + timedelta(days=366),
            )
        ).all()
        push_ids: list = []
        for task, user, family in rows:
            due = _utc(task.due_at)
            reminder_at = due - timedelta(minutes=task.reminder_offset_minutes or 0)
            if reminder_at > now or _quiet_now(user, family, now):
                continue
            if user.notification_prefs.get("due_soon", True) is False:
                continue
            if db.scalar(
                select(ReminderSent.id).where(
                    ReminderSent.task_id == task.id,
                    ReminderSent.user_id == user.id,
                    ReminderSent.due_at_snapshot == task.due_at,
                )
            ):
                continue
            db.add(ReminderSent(task_id=task.id, user_id=user.id, due_at_snapshot=task.due_at))
            notification = create_notification(
                db,
                user.id,
                family.id,
                "due_soon",
                "Task due soon",
                task.title,
                task.id,
            )
            if not notification:
                continue
            db.flush()
            push_ids.append(notification.id)
        # Notify overdue once; the notification is the idempotency record.
        overdue_rows = db.execute(
            select(Task, User, Family)
            .join(
                User,
                (User.id == Task.assignee_id)
                & (User.family_id == Task.family_id)
                & User.is_active.is_(True),
            )
            .join(Family, Family.id == Task.family_id)
            .where(Task.status != "done", Task.deleted_at.is_(None), Task.due_at < now)
        ).all()
        for task, user, family in overdue_rows:
            if (
                _quiet_now(user, family, now)
                or user.notification_prefs.get("overdue", True) is False
            ):
                continue
            if db.scalar(
                select(Notification.id).where(
                    Notification.task_id == task.id,
                    Notification.user_id == user.id,
                    Notification.type == "overdue",
                )
            ):
                continue
            notification = create_notification(
                db, user.id, family.id, "overdue", "Task overdue", task.title, task.id
            )
            if not notification:
                continue
            db.flush()
            push_ids.append(notification.id)
        db.commit()
        for notification_id in push_ids:
            notification = db.get(Notification, notification_id)
            if notification:
                _send_push(db, notification)
    except Exception:
        db.rollback()
        logger.exception("Reminder scheduler run failed")
    finally:
        if owns_session:
            db.close()


def purge_deleted_tasks(db: Session | None = None, now: datetime | None = None) -> None:
    owns_session = db is None
    db = db or SessionLocal()
    cutoff = _utc(now or datetime.now(UTC)) - timedelta(days=30)
    try:
        if not _acquire_lock(db, "purge", _utc(now or datetime.now(UTC))):
            return
        task_ids = list(
            db.scalars(
                select(Task.id).where(
                    Task.deleted_at.is_not(None),
                    Task.deleted_at < cutoff,
                )
            )
        )
        if not task_ids:
            return
        db.execute(delete(Comment).where(Comment.task_id.in_(task_ids)))
        db.execute(delete(Notification).where(Notification.task_id.in_(task_ids)))
        db.execute(delete(ReminderSent).where(ReminderSent.task_id.in_(task_ids)))
        db.execute(delete(Task).where(Task.id.in_(task_ids)))
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Soft-delete purge failed")
    finally:
        if owns_session:
            db.close()


def start_scheduler() -> None:
    if not settings.scheduler_enabled or scheduler.running:
        return
    scheduler.add_job(
        process_reminders,
        "interval",
        minutes=1,
        id="reminders",
        max_instances=1,
        replace_existing=True,
    )
    scheduler.add_job(
        purge_deleted_tasks, "cron", hour=3, id="purge", max_instances=1, replace_existing=True
    )
    scheduler.start()


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
