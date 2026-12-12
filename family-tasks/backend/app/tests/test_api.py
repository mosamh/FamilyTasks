from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.core.config import settings
from app.core.scheduler import process_reminders
from app.core.security import create_access_token, hash_password
from app.models import Family, Notification, ReminderSent, Task, User
from app.services.recurrence import next_due_date


def register_and_family(client, email, name):
    response = client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": "test-password-123"},
    )
    assert response.status_code == 201, response.text
    token_response = client.post(
        "/api/v1/auth/login",
        json={"email_or_username": email, "password": "test-password-123"},
    )
    assert token_response.status_code == 200
    token = token_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    family_response = client.post(
        "/api/v1/families", json={"name": f"{name} family"}, headers=headers
    )
    assert family_response.status_code == 201, family_response.text
    return headers, family_response.json()


def test_register_login_refresh_and_logout(test_context):
    client, _ = test_context
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Ari",
            "email": "ARI@example.com",
            "password": "test-password-123",
        },
    )
    assert response.status_code == 201
    assert response.json()["email"] == "ari@example.com"
    login = client.post(
        "/api/v1/auth/login",
        json={
            "email_or_username": "ari@example.com",
            "password": "test-password-123",
        },
    ).json()
    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert refreshed.status_code == 200
    assert refreshed.json()["refresh_token"] != login["refresh_token"]
    assert (
        client.post(
            "/api/v1/auth/logout",
            json={
                "refresh_token": refreshed.json()["refresh_token"],
            },
        ).status_code
        == 204
    )
    assert (
        client.post(
            "/api/v1/auth/refresh",
            json={
                "refresh_token": refreshed.json()["refresh_token"],
            },
        ).status_code
        == 401
    )


def test_phone_registration_requires_and_accepts_verified_code(test_context):
    client, _ = test_context
    phone = "+201234567890"
    requested = client.post(
        "/api/v1/auth/phone-verification/request",
        json={"phone": phone},
    )
    assert requested.status_code == 200
    code = requested.json()["development_code"]
    confirmed = client.post(
        "/api/v1/auth/phone-verification/confirm",
        json={"phone": phone, "code": code},
    )
    assert confirmed.status_code == 200
    registered = client.post(
        "/api/v1/auth/register",
        json={"name": "Phone User", "phone": phone, "password": "test-password-123"},
    )
    assert registered.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email_or_username": phone, "password": "test-password-123"},
    )
    assert login.status_code == 200


def test_password_reset_is_single_use_and_does_not_disclose_unknown_accounts(
    test_context, monkeypatch
):
    client, _ = test_context
    monkeypatch.setattr(settings, "env", "dev")
    monkeypatch.setattr(settings, "smtp_host", "")
    client.post(
        "/api/v1/auth/register",
        json={
            "name": "Reset User",
            "email": "reset@example.com",
            "password": "old-password-123",
        },
    )
    old_login = client.post(
        "/api/v1/auth/login",
        json={"email_or_username": "reset@example.com", "password": "old-password-123"},
    ).json()
    unknown = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "unknown@example.com"},
    ).json()
    request = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "reset@example.com"},
    ).json()
    assert "development_token" not in unknown
    assert request["message"] == unknown["message"]
    token = request["development_token"]
    assert (
        client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": token, "new_password": "new-password-123"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": token, "new_password": "another-password-123"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email_or_username": "reset@example.com", "password": "new-password-123"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_login["refresh_token"]},
        ).status_code
        == 401
    )


def test_family_invites_and_tenant_isolation(test_context):
    client, _ = test_context
    owner_headers, family = register_and_family(client, "owner@example.com", "Owner")
    client.post(
        "/api/v1/auth/register",
        json={
            "name": "Guest",
            "email": "guest@example.com",
            "password": "test-password-123",
        },
    )
    guest_login = client.post(
        "/api/v1/auth/login",
        json={
            "email_or_username": "guest@example.com",
            "password": "test-password-123",
        },
    ).json()
    guest_headers = {"Authorization": f"Bearer {guest_login['access_token']}"}
    joined = client.post(
        "/api/v1/families/join",
        json={
            "invite_code": family["invite_code"],
        },
        headers=guest_headers,
    )
    assert joined.status_code == 200
    assert joined.json()["id"] == family["id"]
    assert joined.json()["invite_code"] == ""

    task = client.post("/api/v1/tasks", json={"title": "Shared"}, headers=owner_headers).json()
    assert client.get(f"/api/v1/tasks/{task['id']}", headers=guest_headers).status_code == 200
    rotated = client.post("/api/v1/families/me/invite-code/rotate", headers=owner_headers)
    assert rotated.status_code == 200
    client.post(
        "/api/v1/auth/register",
        json={
            "name": "New joiner",
            "email": "new-joiner@example.com",
            "password": "test-password-123",
        },
    )
    joiner = client.post(
        "/api/v1/auth/login",
        json={
            "email_or_username": "new-joiner@example.com",
            "password": "test-password-123",
        },
    ).json()
    joiner_headers = {"Authorization": f"Bearer {joiner['access_token']}"}
    assert (
        client.post(
            "/api/v1/families/join",
            json={"invite_code": family["invite_code"]},
            headers=joiner_headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/families/join",
            json={"invite_code": rotated.json()["invite_code"]},
            headers=joiner_headers,
        ).status_code
        == 200
    )

    other_headers, _ = register_and_family(client, "other@example.com", "Other")
    assert client.get(f"/api/v1/tasks/{task['id']}", headers=other_headers).status_code == 404
    assert (
        client.patch(
            f"/api/v1/tasks/{task['id']}", json={"title": "stolen"}, headers=other_headers
        ).status_code
        == 404
    )


def test_rajab_checkins_are_shared_within_family_and_tenant_scoped(test_context):
    client, test_session = test_context
    owner_headers, family = register_and_family(client, "rajab-owner@example.com", "Owner")
    member_phone = "+201555987654"
    client.post("/api/v1/auth/phone-verification/request", json={"phone": member_phone})
    client.post(
        "/api/v1/auth/phone-verification/confirm",
        json={"phone": member_phone, "code": "123456"},
    )
    client.post("/api/v1/auth/register", json={"name": "Member", "phone": member_phone})
    member_login = client.post("/api/v1/auth/login", json={"phone": member_phone}).json()
    member_headers = {"Authorization": f"Bearer {member_login['access_token']}"}
    assert (
        client.post(
            "/api/v1/families/join",
            json={"invite_code": family["invite_code"]},
            headers=member_headers,
        ).status_code
        == 200
    )

    done = client.put(
        "/api/v1/rajab/checkins",
        json={"day": "2026-12-10", "habit": "morning_remembrance", "status": "done"},
        headers=owner_headers,
    )
    skipped = client.put(
        "/api/v1/rajab/checkins",
        json={"day": "2026-12-10", "habit": "evening_remembrance", "status": "skipped"},
        headers=owner_headers,
    )
    assert done.status_code == skipped.status_code == 200

    family_view = client.get("/api/v1/rajab", headers=member_headers).json()
    assert len(family_view["members"]) == 2
    assert {item["status"] for item in family_view["checkins"]} == {"done", "skipped"}

    member_checkin = client.put(
        "/api/v1/rajab/checkins",
        json={"day": "2026-12-10", "habit": "evening_remembrance", "status": "done"},
        headers=member_headers,
    )
    assert member_checkin.status_code == 200
    member_view = client.get("/api/v1/rajab", headers=owner_headers).json()
    assert len(member_view["checkins"]) == 3
    member_export = client.get("/api/v1/me/export", headers=member_headers).json()
    assert member_export["rajab_checkins"] == [
        {"day": "2026-12-10", "habit": "evening_remembrance", "status": "done"}
    ]

    cleared = client.put(
        "/api/v1/rajab/checkins",
        json={"day": "2026-12-10", "habit": "evening_remembrance", "status": None},
        headers=member_headers,
    )
    assert cleared.status_code == 200
    owner_view = client.get("/api/v1/rajab", headers=owner_headers).json()
    assert len(owner_view["checkins"]) == 2
    assert {item["status"] for item in owner_view["checkins"]} == {"done", "skipped"}

    assert client.put(
        "/api/v1/rajab/checkins",
        json={"day": "2026-12-10", "habit": "quran", "status": "done"},
        headers=member_headers,
    ).status_code == 200
    member_id = client.get("/api/v1/me", headers=member_headers).json()["id"]
    removed = client.delete(f"/api/v1/families/me/members/{member_id}", headers=owner_headers)
    assert removed.status_code == 204
    owner_view = client.get("/api/v1/rajab", headers=owner_headers).json()
    assert len(owner_view["members"]) == 1
    assert len(owner_view["checkins"]) == 2

    not_planned = client.put(
        "/api/v1/rajab/checkins",
        json={"day": "2026-12-10", "habit": "fasting", "status": "done"},
        headers=owner_headers,
    )
    assert not_planned.status_code == 422

    session = test_session()
    other_family = Family(name="Other family", invite_code="OTHER1")
    session.add(other_family)
    session.flush()
    other_user = User(
        name="Other",
        family_id=other_family.id,
        phone="+201555123456",
        password_hash=hash_password("test-password-123"),
    )
    session.add(other_user)
    session.commit()
    other_headers = {"Authorization": f"Bearer {create_access_token(other_user.id)}"}
    session.close()
    assert client.get("/api/v1/rajab", headers=other_headers).json()["checkins"] == []


def test_recurring_completion_is_anchored_to_due_date(test_context):
    client, _ = test_context
    headers, _ = register_and_family(client, "recurring@example.com", "Rae")
    owner_id = client.get("/api/v1/me", headers=headers).json()["id"]
    child = client.post(
        "/api/v1/families/me/members",
        json={
            "name": "Rotation child",
            "username": "rotation-kid",
            "password": "test-password-123",
        },
        headers=headers,
    ).json()
    due = datetime.now(UTC) - timedelta(days=4)
    created = client.post(
        "/api/v1/tasks",
        json={
            "title": "Water plants",
            "due_at": due.isoformat(),
            "recurrence_rule": {"freq": "daily", "interval": 1},
            "rotate_assignees": [owner_id, child["id"]],
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    completed = client.post(f"/api/v1/tasks/{created.json()['id']}/complete", headers=headers)
    assert completed.status_code == 200
    assert completed.json()["status"] == "done"
    listing = client.get("/api/v1/tasks", headers=headers).json()["items"]
    next_task = next(task for task in listing if task["id"] != created.json()["id"])
    assert datetime.fromisoformat(next_task["due_at"].replace("Z", "+00:00")) == due + timedelta(
        days=1
    )
    assert next_task["series_id"] == created.json()["series_id"]
    assert next_task["assignee_id"] == child["id"]
    assert (
        client.post(f"/api/v1/tasks/{created.json()['id']}/reopen", headers=headers).status_code
        == 200
    )
    assert (
        client.post(f"/api/v1/tasks/{created.json()['id']}/complete", headers=headers).status_code
        == 200
    )
    assert len(client.get("/api/v1/tasks", headers=headers).json()["items"]) == 2


def test_child_permissions_comments_and_notifications(test_context):
    client, _ = test_context
    admin_headers, _ = register_and_family(client, "parent@example.com", "Parent")
    child = client.post(
        "/api/v1/families/me/members",
        json={"name": "Child", "username": "kid", "password": "test-password-123"},
        headers=admin_headers,
    )
    assert child.status_code == 201
    child_login = client.post(
        "/api/v1/auth/login",
        json={"email_or_username": "kid", "password": "test-password-123"},
    ).json()
    assert child_login["user"]["role"] == "child"
    child_headers = {"Authorization": f"Bearer {child_login['access_token']}"}

    assigned = client.post(
        "/api/v1/tasks",
        json={"title": "Child chore", "assignee_id": child.json()["id"]},
        headers=admin_headers,
    ).json()
    assert client.get(f"/api/v1/tasks/{assigned['id']}", headers=child_headers).status_code == 200
    assert (
        client.patch(
            f"/api/v1/tasks/{assigned['id']}",
            json={"title": "Changed title"},
            headers=child_headers,
        ).status_code
        == 403
    )
    comment = client.post(
        f"/api/v1/tasks/{assigned['id']}/comments",
        json={"text": "I finished it"},
        headers=child_headers,
    )
    assert comment.status_code == 201
    comments = client.get(f"/api/v1/tasks/{assigned['id']}/comments", headers=child_headers).json()
    assert comments["items"][0]["id"] == comment.json()["id"]
    assert (
        client.post(f"/api/v1/tasks/{assigned['id']}/complete", headers=child_headers).status_code
        == 200
    )
    inbox = client.get("/api/v1/notifications", headers=admin_headers).json()["items"]
    assert {item["type"] for item in inbox} >= {"commented", "completed"}
    admin_id = client.get("/api/v1/me", headers=admin_headers).json()["id"]
    assert (
        client.patch(
            f"/api/v1/families/me/members/{admin_id}",
            json={"role": "member"},
            headers=admin_headers,
        ).status_code
        == 409
    )


def test_account_deletion_removes_private_rows_and_preserves_family_task(test_context):
    client, _ = test_context
    admin_headers, _ = register_and_family(client, "delete-admin@example.com", "Admin")
    client.post(
        "/api/v1/families/me/members",
        json={"name": "Member", "username": "to-delete", "password": "test-password-123"},
        headers=admin_headers,
    ).json()
    login = client.post(
        "/api/v1/auth/login",
        json={"email_or_username": "to-delete", "password": "test-password-123"},
    ).json()
    member_headers = {"Authorization": f"Bearer {login['access_token']}"}
    task = client.post(
        "/api/v1/tasks", json={"title": "Keep family chore"}, headers=member_headers
    ).json()
    comment = client.post(
        f"/api/v1/tasks/{task['id']}/comments",
        json={"text": "Private comment"},
        headers=member_headers,
    )
    assert comment.status_code == 201
    assert client.delete("/api/v1/me", headers=member_headers).status_code == 204
    assert client.get("/api/v1/me", headers=member_headers).status_code == 401
    remaining = client.get(f"/api/v1/tasks/{task['id']}", headers=admin_headers)
    assert remaining.status_code == 200
    assert (
        remaining.json()["creator_id"]
        == client.get("/api/v1/me", headers=admin_headers).json()["id"]
    )
    assert remaining.json()["assignee_id"] is None
    assert (
        client.get(f"/api/v1/tasks/{task['id']}/comments", headers=admin_headers).json()["items"]
        == []
    )


def test_recurring_weekday_and_month_end_calculation():
    monday = datetime(2026, 11, 16, 9, tzinfo=UTC)
    assert next_due_date(monday, {"freq": "weekly", "weekdays": [2]}) == datetime(
        2026,
        11,
        18,
        9,
        tzinfo=UTC,
    )
    month_end = datetime(2026, 1, 31, 9, tzinfo=UTC)
    assert next_due_date(month_end, {"freq": "monthly"}) == datetime(
        2026,
        2,
        28,
        9,
        tzinfo=UTC,
    )
    assert next_due_date(
        datetime(2026, 2, 28, 9, tzinfo=UTC),
        {"freq": "monthly", "day_of_month": 31},
    ) == datetime(2026, 3, 31, 9, tzinfo=UTC)
    assert next_due_date(monday, {"freq": "weekly", "interval": 2, "weekdays": [0]}) == datetime(
        2026, 11, 30, 9, tzinfo=UTC
    )


def test_reminders_are_persisted_once(test_context):
    _, session_factory = test_context
    now = datetime.now(UTC)
    with session_factory() as db:
        family = Family(name="Reminder family", timezone="UTC", invite_code="ABC234")
        db.add(family)
        db.flush()
        user = User(
            family_id=family.id,
            name="Sam",
            email="sam@example.com",
            password_hash=hash_password("test-password-123"),
            role="admin",
            quiet_hours_start="00:00",
            quiet_hours_end="00:00",
        )
        db.add(user)
        db.flush()
        task = Task(
            family_id=family.id,
            title="Due now",
            creator_id=user.id,
            assignee_id=user.id,
            due_at=now - timedelta(minutes=2),
            reminder_offset_minutes=0,
        )
        db.add(task)
        db.commit()
        process_reminders(db, now)
        process_reminders(db, now + timedelta(seconds=61))
        assert db.scalar(select(func.count(ReminderSent.id))) == 1
        assert (
            db.scalar(
                select(func.count(Notification.id)).where(
                    Notification.type == "due_soon",
                )
            )
            == 1
        )
