# Family Tasks backend

This folder contains the FastAPI backend for milestones M1–M6. It implements account and refresh-token auth, family membership/roles, tenant-scoped tasks and comments, recurring task completion, in-app notifications, optional Web Push, and the reminder/purge scheduler. The frontend and PWA milestones are not included here.

## Local development (SQLite)

From `family-tasks/backend`:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

API docs: <http://localhost:8000/docs>. Health check: <http://localhost:8000/health>. Set `DATABASE_URL` in `.env` to a PostgreSQL SQLAlchemy URL to use PostgreSQL instead.

## PostgreSQL with Docker Compose

From the workspace root, run `docker compose up --build db backend`. The supplied compose file starts PostgreSQL and the migrated API; the frontend service is not part of this backend deliverable.

## Seed data

After migrations, run `py seed.py` from `family-tasks/backend`. This creates a demo family with four accounts and twelve tasks. All demo accounts use `family-demo-123`; change those credentials before exposing the service.

## Tests and lint

```powershell
pytest
ruff check app seed.py
```

Tests use an isolated in-memory SQLite database. The auth endpoints apply a process-local limit of ten requests per minute per client IP. Configure a strong `SECRET_KEY`, HTTPS, and narrow `CORS_ORIGINS` for deployment. If SMTP is not configured, password-reset request responses reveal a reset token only when `ENV=dev`; production responses do not disclose whether an address exists. An admin can set a member's temporary password with `PATCH /api/v1/families/me/members/{user_id}`. Web Push is a no-op until VAPID keys and user subscriptions are configured.

## Phone install (once the PWA frontend is available)

On Android, open the deployed HTTPS site in Chrome and choose **Install app**. On iPhone, open it in Safari, tap **Share**, then **Add to Home Screen**. Sign in and allow notifications. Push on iPhone requires the installed Home Screen app on iOS 16.4 or newer. This backend alone does not provide the installable PWA shell or offline queue.
