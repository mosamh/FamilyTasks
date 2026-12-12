from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import Family, Task, User


def seed() -> None:
    with SessionLocal() as db:
        if db.scalar(select(Family.id).where(Family.name == "Demo Family")):
            print("Demo family already exists.")
            return
        family = Family(name="Demo Family", invite_code="DEMO26", timezone="Africa/Cairo")
        db.add(family)
        db.flush()
        members = [
            User(name="Parent", email="parent@example.com", username="parent", role="admin"),
            User(name="Alex", email="alex@example.com", username="alex", role="member"),
            User(name="Mia", username="mia", role="child"),
            User(name="Leo", username="leo", role="child"),
        ]
        for member in members:
            member.family_id = family.id
            member.password_hash = hash_password("family-demo-123")
            db.add(member)
        db.flush()
        templates = [
            ("Set the table", "todo", "low"),
            ("Take out recycling", "todo", "medium"),
            ("Feed the cat", "in_progress", "medium"),
            ("Pack school bags", "todo", "high"),
            ("Water the plants", "todo", "low"),
            ("Clear the kitchen", "todo", "medium"),
            ("Walk the dog", "done", "high"),
            ("Tidy the living room", "todo", "low"),
            ("Prepare lunch", "in_progress", "medium"),
            ("Put away laundry", "todo", "high"),
            ("Wipe the table", "done", "low"),
            ("Check the shopping list", "todo", "medium"),
        ]
        now = datetime.now(UTC)
        for index, (title, status, priority) in enumerate(templates):
            creator = members[index % len(members)]
            assignee = members[(index + 1) % len(members)]
            db.add(
                Task(
                    family_id=family.id,
                    title=title,
                    description="",
                    status=status,
                    priority=priority,
                    creator_id=creator.id,
                    assignee_id=assignee.id,
                    due_at=now + timedelta(days=index % 5) if index % 4 != 0 else None,
                    completed_at=now if status == "done" else None,
                    completed_by=assignee.id if status == "done" else None,
                )
            )
        db.commit()
        print("Seeded Demo Family. All four accounts use password: family-demo-123")


if __name__ == "__main__":
    seed()
