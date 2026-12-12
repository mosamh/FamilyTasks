from datetime import UTC, datetime, time, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.dependencies import require_family
from app.models import Comment, Family, Task, User, utcnow
from app.schemas import (
    CommentCreate,
    CommentOut,
    CommentPage,
    CommentPatch,
    TaskCreate,
    TaskOut,
    TaskPatch,
)
from app.services.notifications import create_notification
from app.services.recurrence import next_due_date

router = APIRouter(tags=["tasks"])


def _get_task(db: Session, task_id: UUID, user: User, for_update: bool = False) -> Task:
    query = select(Task).where(
        Task.id == task_id,
        Task.family_id == user.family_id,
        Task.deleted_at.is_(None),
    )
    if user.role == "child":
        query = query.where(Task.assignee_id == user.id)
    if for_update:
        query = query.with_for_update()
    task = db.scalar(query)
    if not task:
        raise HTTPException(404, "Task not found")
    return task


def _task_out(task: Task, db: Session) -> dict:
    user = (
        db.scalar(
            select(User).where(
                User.id == task.assignee_id,
                User.family_id == task.family_id,
                User.is_active.is_(True),
            )
        )
        if task.assignee_id
        else None
    )
    comments = (
        db.scalar(
            select(func.count(Comment.id))
            .where(
                Comment.task_id == task.id,
                Comment.deleted_at.is_(None),
            )
            .join(Task, Task.id == Comment.task_id)
            .where(Task.family_id == task.family_id)
        )
        or 0
    )
    due = _as_utc(task.due_at) if task.due_at else None
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "priority": task.priority,
        "due_at": task.due_at,
        "has_time": task.has_time,
        "assignee_id": task.assignee_id,
        "creator_id": task.creator_id,
        "completed_at": task.completed_at,
        "completed_by": task.completed_by,
        "reminder_offset_minutes": task.reminder_offset_minutes,
        "series_id": task.series_id,
        "recurrence_rule": task.recurrence_rule,
        "rotate_assignees": task.rotate_assignees,
        "created_at": task.created_at,
        "is_overdue": due is not None and due < datetime.now(UTC) and task.status != "done",
        "comment_count": comments,
        "assignee": {"id": user.id, "name": user.name, "avatar_color": user.avatar_color}
        if user
        else None,
    }


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _check_assignee(db: Session, family_id: UUID, assignee_id: UUID | None) -> None:
    if assignee_id and not db.scalar(
        select(User.id).where(
            User.id == assignee_id,
            User.family_id == family_id,
            User.is_active.is_(True),
        )
    ):
        raise HTTPException(422, "Assignee must be an active member of this family")


def _complete(task: Task, user: User, db: Session) -> Task | None:
    if task.status == "done":
        return None
    task.status = "done"
    task.completed_at = utcnow()
    task.completed_by = user.id
    if task.creator_id != user.id:
        create_notification(
            db, task.creator_id, task.family_id, "completed", "Task completed", task.title, task.id
        )
    rule = task.recurrence_rule
    if not rule or not task.series_id:
        return None
    due = next_due_date(task.due_at, rule)
    if not due:
        return None
    if db.scalar(
        select(Task.id).where(
            Task.family_id == task.family_id,
            Task.series_id == task.series_id,
            Task.due_at == due,
            Task.deleted_at.is_(None),
        )
    ):
        return None
    next_assignee = task.assignee_id
    if next_assignee and not db.scalar(
        select(User.id).where(
            User.id == next_assignee,
            User.family_id == task.family_id,
            User.is_active.is_(True),
        )
    ):
        next_assignee = None
    rotate = task.rotate_assignees or []
    if rotate:
        try:
            ids = [UUID(str(item)) for item in rotate]
        except ValueError:
            ids = []
        if ids:
            active_ids = set(
                db.scalars(
                    select(User.id).where(
                        User.id.in_(ids),
                        User.family_id == task.family_id,
                        User.is_active.is_(True),
                    )
                )
            )
            ids = [member_id for member_id in ids if member_id in active_ids]
        if ids and task.assignee_id in ids:
            next_assignee = ids[(ids.index(task.assignee_id) + 1) % len(ids)]
        elif ids:
            next_assignee = ids[0]
    next_task = Task(
        family_id=task.family_id,
        title=task.title,
        description=task.description,
        status="todo",
        priority=task.priority,
        due_at=due,
        has_time=task.has_time,
        assignee_id=next_assignee,
        creator_id=task.creator_id,
        points=task.points,
        reminder_offset_minutes=task.reminder_offset_minutes,
        series_id=task.series_id,
        recurrence_rule=task.recurrence_rule,
        rotate_assignees=task.rotate_assignees,
    )
    db.add(next_task)
    if next_assignee and next_assignee != task.assignee_id:
        db.flush()
        create_notification(
            db,
            next_assignee,
            task.family_id,
            "assigned",
            "Task assigned",
            next_task.title,
            next_task.id,
        )
    return next_task


@router.get("/tasks")
def list_tasks(
    assignee: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    due: str | None = Query(default=None, pattern="^(overdue|today|week|none)$"),
    q: str | None = None,
    sort: str = Query(default="due", pattern="^(due|priority|created)$"),
    include_done: bool = True,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = None,
    user: User = Depends(require_family),
    db: Session = Depends(get_db),
):
    query = select(Task).where(Task.family_id == user.family_id, Task.deleted_at.is_(None))
    if user.role == "child":
        query = query.where(Task.assignee_id == user.id)
    if assignee:
        assignee_id = user.id if assignee == "me" else _parse_uuid(assignee)
        query = query.where(Task.assignee_id == assignee_id)
    if status:
        if status not in {"todo", "in_progress", "done"}:
            raise HTTPException(422, "Invalid status")
        query = query.where(Task.status == status)
    elif not include_done:
        query = query.where(Task.status != "done")
    if priority:
        if priority not in {"low", "medium", "high"}:
            raise HTTPException(422, "Invalid priority")
        query = query.where(Task.priority == priority)
    if q:
        query = query.where(Task.title.ilike(f"%{q.strip()}%"))
    now = datetime.now(UTC)
    if due == "overdue":
        query = query.where(Task.due_at < now, Task.status != "done")
    elif due == "none":
        query = query.where(Task.due_at.is_(None))
    elif due in ("today", "week"):
        family_timezone = db.scalar(select(Family.timezone).where(Family.id == user.family_id))
        try:
            local_tz = ZoneInfo(family_timezone or "UTC")
        except ZoneInfoNotFoundError:
            local_tz = ZoneInfo("UTC")
        local_date = now.astimezone(local_tz).date()
        if due == "week":
            local_date -= timedelta(days=local_date.weekday())
        end_date = local_date + timedelta(days=1 if due == "today" else 7)
        start = datetime.combine(local_date, time.min, tzinfo=local_tz).astimezone(UTC)
        end = datetime.combine(end_date, time.min, tzinfo=local_tz).astimezone(UTC)
        query = query.where(Task.due_at >= start, Task.due_at < end, Task.status != "done")
    if sort == "due":
        query = query.order_by(Task.due_at.is_(None), Task.due_at, Task.created_at.desc())
    elif sort == "priority":
        query = query.order_by(
            case(
                (Task.priority == "high", 0),
                (Task.priority == "medium", 1),
                else_=2,
            ),
            Task.created_at.desc(),
        )
    else:
        query = query.order_by(Task.created_at.desc())
    offset = 0
    if cursor:
        try:
            offset = max(0, int(cursor))
        except ValueError:
            raise HTTPException(422, "Invalid cursor") from None
    tasks = list(db.scalars(query.offset(offset).limit(limit + 1)))
    more = len(tasks) > limit
    tasks = tasks[:limit]
    return {
        "items": [_task_out(task, db) for task in tasks],
        "next_cursor": str(offset + limit) if more else None,
    }


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(
    body: TaskCreate,
    user: User = Depends(require_family),
    db: Session = Depends(get_db),
):
    _check_assignee(db, user.family_id, body.assignee_id)
    assignee_id = body.assignee_id or user.id
    if user.role == "child" and assignee_id != user.id:
        raise HTTPException(403, "Children may only create tasks for themselves")
    _validate_recurrence(body.recurrence_rule)
    recurrence_rule = _normalize_recurrence(body.recurrence_rule, body.due_at)
    task = Task(
        **body.model_dump(exclude={"recurrence_rule", "rotate_assignees", "assignee_id"}),
        family_id=user.family_id,
        creator_id=user.id,
        assignee_id=assignee_id,
        series_id=uuid4() if recurrence_rule else None,
        recurrence_rule=recurrence_rule,
        rotate_assignees=_rotation(body.rotate_assignees, user.family_id, db),
    )
    db.add(task)
    if assignee_id != user.id:
        db.flush()
        create_notification(
            db, assignee_id, user.family_id, "assigned", "Task assigned", task.title, task.id
        )
    db.commit()
    db.refresh(task)
    return _task_out(task, db)


@router.get("/tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: UUID, user: User = Depends(require_family), db: Session = Depends(get_db)):
    task = _get_task(db, task_id, user)
    return _task_out(task, db)


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(
    task_id: UUID,
    body: TaskPatch,
    user: User = Depends(require_family),
    db: Session = Depends(get_db),
):
    task = _get_task(db, task_id, user, for_update=True)
    data = body.model_dump(exclude_unset=True, exclude={"scope"})
    if user.role == "child" and body.model_fields_set != {"status"}:
        raise HTTPException(403, "Children may only change task status")
    if user.role == "child" and set(data) != {"status"}:
        raise HTTPException(403, "Children may only change task status")
    if not _can_edit(task, user):
        can_change_status = set(data).issubset({"status"}) and (
            task.assignee_id == user.id or task.creator_id == user.id
        )
        if not can_change_status:
            raise HTTPException(403, "You cannot edit this task")
    old_assignee = task.assignee_id
    if "assignee_id" in data:
        _check_assignee(db, user.family_id, data["assignee_id"])
    if "recurrence_rule" in data:
        _validate_recurrence(data["recurrence_rule"])
        data["recurrence_rule"] = _normalize_recurrence(
            data["recurrence_rule"], data.get("due_at", task.due_at)
        )
    if "rotate_assignees" in data:
        data["rotate_assignees"] = _rotation(data["rotate_assignees"], user.family_id, db)
    if data.get("recurrence_rule") and not task.series_id:
        task.series_id = uuid4()
    if body.scope == "future" and task.series_id:
        targets = list(
            db.scalars(
                select(Task).where(
                    Task.family_id == user.family_id,
                    Task.series_id == task.series_id,
                    Task.deleted_at.is_(None),
                    or_(Task.id == task.id, Task.status != "done"),
                )
            )
        )
    else:
        targets = [task]
    if data.get("status") == "done":
        _complete(task, user, db)
        data.pop("status", None)
    for target in targets:
        for key, value in data.items():
            setattr(target, key, value)
    if task.assignee_id and task.assignee_id != old_assignee:
        create_notification(
            db,
            task.assignee_id,
            task.family_id,
            "assigned",
            "Task assigned",
            task.title,
            task.id,
        )
    db.commit()
    db.refresh(task)
    return _task_out(task, db)


@router.post("/tasks/{task_id}/complete", response_model=TaskOut)
def complete_task(
    task_id: UUID, user: User = Depends(require_family), db: Session = Depends(get_db)
):
    task = _get_task(db, task_id, user, for_update=True)
    if user.role != "admin" and task.assignee_id != user.id and task.creator_id != user.id:
        raise HTTPException(403, "You cannot change this task's status")
    _complete(task, user, db)
    db.commit()
    db.refresh(task)
    return _task_out(task, db)


@router.post("/tasks/{task_id}/reopen", response_model=TaskOut)
def reopen_task(task_id: UUID, user: User = Depends(require_family), db: Session = Depends(get_db)):
    task = _get_task(db, task_id, user, for_update=True)
    if user.role != "admin" and task.assignee_id != user.id and task.creator_id != user.id:
        raise HTTPException(403, "You cannot change this task's status")
    task.status, task.completed_at, task.completed_by = "todo", None, None
    db.commit()
    db.refresh(task)
    return _task_out(task, db)


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(
    task_id: UUID,
    scope: str = Query(default="this", pattern="^(this|future)$"),
    user: User = Depends(require_family),
    db: Session = Depends(get_db),
):
    task = _get_task(db, task_id, user)
    if not _can_edit(task, user) or user.role == "child":
        raise HTTPException(403, "You cannot delete this task")
    targets = [task]
    if scope == "future" and task.series_id:
        targets = list(
            db.scalars(
                select(Task).where(
                    Task.family_id == user.family_id,
                    Task.series_id == task.series_id,
                    Task.status != "done",
                    Task.deleted_at.is_(None),
                )
            )
        )
    for target in targets:
        target.deleted_at = utcnow()
    db.commit()
    return None


@router.get("/tasks/{task_id}/comments", response_model=CommentPage)
def list_comments(
    task_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = None,
    user: User = Depends(require_family),
    db: Session = Depends(get_db),
):
    _get_task(db, task_id, user)
    offset = _cursor_offset(cursor)
    comments = list(
        db.scalars(
            select(Comment)
            .join(Task, Task.id == Comment.task_id)
            .where(
                Comment.task_id == task_id,
                Comment.deleted_at.is_(None),
                Task.family_id == user.family_id,
            )
            .order_by(Comment.created_at)
            .offset(offset)
            .limit(limit + 1)
        )
    )
    more = len(comments) > limit
    comments = comments[:limit]
    return {
        "items": comments,
        "next_cursor": str(offset + limit) if more else None,
    }


@router.post("/tasks/{task_id}/comments", response_model=CommentOut, status_code=201)
def create_comment(
    task_id: UUID,
    body: CommentCreate,
    user: User = Depends(require_family),
    db: Session = Depends(get_db),
):
    task = _get_task(db, task_id, user)
    comment = Comment(task_id=task.id, user_id=user.id, text=body.text.strip())
    db.add(comment)
    for recipient in {task.assignee_id, task.creator_id} - {None, user.id}:
        create_notification(
            db, recipient, task.family_id, "commented", "New task comment", task.title, task.id
        )
    db.commit()
    db.refresh(comment)
    return comment


@router.patch("/comments/{comment_id}", response_model=CommentOut)
def update_comment(
    comment_id: UUID,
    body: CommentPatch,
    user: User = Depends(require_family),
    db: Session = Depends(get_db),
):
    comment = _comment_for_family(comment_id, user, db)
    if comment.user_id != user.id or _as_utc(comment.created_at) < datetime.now(UTC) - timedelta(
        minutes=10
    ):
        raise HTTPException(403, "Comments can only be edited by their author within 10 minutes")
    comment.text, comment.edited_at = body.text.strip(), utcnow()
    db.commit()
    db.refresh(comment)
    return comment


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(
    comment_id: UUID, user: User = Depends(require_family), db: Session = Depends(get_db)
):
    comment = _comment_for_family(comment_id, user, db)
    if comment.user_id != user.id and user.role != "admin":
        raise HTTPException(403, "You cannot delete this comment")
    comment.deleted_at = utcnow()
    db.commit()
    return None


def _comment_for_family(comment_id: UUID, user: User, db: Session) -> Comment:
    query = (
        select(Comment)
        .join(Task, Task.id == Comment.task_id)
        .where(
            Comment.id == comment_id,
            Comment.deleted_at.is_(None),
            Task.family_id == user.family_id,
            Task.deleted_at.is_(None),
        )
    )
    if user.role == "child":
        query = query.where(Task.assignee_id == user.id)
    comment = db.scalar(query)
    if not comment:
        raise HTTPException(404, "Comment not found")
    return comment


def _can_edit(task: Task, user: User) -> bool:
    if user.role == "admin":
        return True
    if user.role == "member":
        return task.creator_id == user.id
    return False


def _parse_uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError:
        raise HTTPException(422, "Invalid user id") from None


def _cursor_offset(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        return max(0, int(cursor))
    except ValueError:
        raise HTTPException(422, "Invalid cursor") from None


def _validate_recurrence(rule: dict | None) -> None:
    if rule is not None:
        if rule.get("freq") not in {"daily", "weekly", "monthly", "custom"}:
            raise HTTPException(422, "Invalid recurrence frequency")
        raw_interval = rule.get("interval", 1)
        try:
            interval = int(raw_interval)
        except (ValueError, TypeError):
            raise HTTPException(422, "Invalid recurrence interval") from None
        if (
            isinstance(raw_interval, bool)
            or str(raw_interval) != str(interval)
            or interval < 1
            or interval > 365
        ):
            raise HTTPException(422, "Invalid recurrence interval")
        if rule.get("freq") == "weekly":
            weekdays = rule.get("weekdays", [])
            if not isinstance(weekdays, list) or any(
                not isinstance(day, int) or isinstance(day, bool) or day < 0 or day > 6
                for day in weekdays
            ):
                raise HTTPException(422, "Weekdays must be integers from 0 to 6")
        if rule.get("until") is not None:
            try:
                datetime.fromisoformat(str(rule["until"]).replace("Z", "+00:00"))
            except ValueError:
                try:
                    datetime.strptime(str(rule["until"]), "%Y-%m-%d")
                except ValueError:
                    raise HTTPException(
                        422, "Recurrence until must be an ISO date or datetime"
                    ) from None


def _normalize_recurrence(rule: dict | None, due_at: datetime | None) -> dict | None:
    if rule is None:
        return None
    result = dict(rule)
    if result.get("freq") == "monthly" and due_at is not None:
        result.setdefault("day_of_month", due_at.day)
    return result


def _rotation(values: list[UUID] | None, family_id: UUID, db: Session) -> list[str] | None:
    if values is None:
        return None
    if not values:
        return []
    if len(values) != len(set(values)):
        raise HTTPException(422, "Rotation members must be unique")
    allowed = set(
        db.scalars(
            select(User.id).where(
                User.id.in_(values),
                User.family_id == family_id,
                User.is_active.is_(True),
            )
        )
    )
    if len(allowed) != len(set(values)):
        raise HTTPException(422, "All rotation members must be active members of this family")
    return [str(value) for value in values]
