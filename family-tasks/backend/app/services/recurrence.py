from calendar import monthrange
from datetime import UTC, date, datetime, time, timedelta
from typing import Any


def next_due_date(due_at: datetime | None, rule: dict[str, Any]) -> datetime | None:
    """Return the next scheduled occurrence, anchored to the prior due date."""
    if due_at is None:
        return None
    freq = rule.get("freq")
    interval = max(1, int(rule.get("interval", 1)))
    if freq == "daily":
        candidate = due_at + timedelta(days=interval)
    elif freq == "weekly":
        weekdays = sorted({int(day) for day in rule.get("weekdays", []) if 0 <= int(day) <= 6})
        if not weekdays:
            candidate = due_at + timedelta(weeks=interval)
        else:
            for offset in range(1, 8 * interval + 1):
                candidate = due_at + timedelta(days=offset)
                week_number = ((candidate.date() - due_at.date()).days + due_at.weekday()) // 7
                if candidate.weekday() in weekdays and week_number % interval == 0:
                    return _until(candidate, rule)
            return None
    elif freq == "monthly":
        month_index = due_at.year * 12 + due_at.month - 1 + interval
        year, month = divmod(month_index, 12)
        month += 1
        day = int(rule.get("day_of_month", due_at.day))
        candidate = due_at.replace(year=year, month=month, day=min(day, monthrange(year, month)[1]))
    elif freq == "custom":
        candidate = due_at + timedelta(days=interval)
    else:
        return None
    return _until(candidate, rule)


def _until(candidate: datetime, rule: dict[str, Any]) -> datetime | None:
    until = rule.get("until")
    if not until:
        return candidate
    if isinstance(until, str):
        if "T" not in until and " " not in until:
            until = date.fromisoformat(until)
        else:
            until = datetime.fromisoformat(until.replace("Z", "+00:00"))
    if isinstance(until, date) and not isinstance(until, datetime):
        until = datetime.combine(until, time.max, tzinfo=candidate.tzinfo or UTC)
    if until.tzinfo is None and candidate.tzinfo is not None:
        until = until.replace(tzinfo=candidate.tzinfo)
    return candidate if candidate <= until else None
