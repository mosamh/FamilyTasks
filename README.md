# Family Tasks

Mobile-first family task manager based on `Family Task Manager Requirements and Design Spec.md`.

The app also includes a shared Rajab 1448 tracker based on the attached 30-day plan. Family members can mark their own daily goals complete or skipped, and view family progress in Arabic or English. Tracker updates are family-scoped and saved per member.

## Structure

```text
family-tasks/
  backend/   FastAPI, SQLAlchemy, Alembic, APScheduler
  frontend/  React, TypeScript, Vite, PWA
docker-compose.yml
.env.example
```

## Run with Docker

```sh
docker compose up --build
```

- Frontend: http://localhost:3000
- API: http://localhost:8000
- API docs: http://localhost:8000/docs

Copy `.env.example` to `.env` and replace development secrets before deployment.

## Run locally

Backend:

```sh
cd family-tasks/backend
python -m venv .venv
.venv/Scripts/python -m pip install -e .
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
```

Frontend:

```sh
cd family-tasks/frontend
npm ci
npm run dev
```

## Phone install

- Android Chrome: open the HTTPS site, open the browser menu, and select **Install app**.
- iPhone Safari iOS 16.4+: open the HTTPS site, tap **Share**, then **Add to Home Screen**.
- Enable notifications after installation. The in-app inbox remains the fallback.

## Deployment

Use HTTPS for the PWA and push subscriptions. Set strong `SECRET_KEY`, VAPID keys, CORS origins, and database credentials. PostgreSQL and an attached 14-day backup volume/object store are required for production. Schedule `pg_dump` nightly.
