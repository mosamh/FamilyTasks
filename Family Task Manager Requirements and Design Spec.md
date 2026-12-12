# Family Task Manager: Requirements and Design Spec

Version 1.0 | Audience: an AI coding model or developer who will build the app | Format: PWA (React + FastAPI)

## 0. How to use this document

You are building a private task-management app for one family (a "team"). Read the whole spec before writing code. Build in the milestone order in section 17. After each milestone, show the folder tree, the run commands, and the tests that pass. Do not add features outside the scope in section 2. If something is ambiguous, choose the simplest option, state your assumption in one line, and continue.

## 1. Product summary

A mobile-first Progressive Web App where family members create, assign, and complete tasks together. It is installed on phones from the browser (Add to Home Screen), works with a flaky connection, and sends reminders. Users: parents and children in one or more families. Languages: English and Arabic (with right-to-left layout).

**Success criteria**

- A new family can sign up, invite members, and assign the first task in under 3 minutes.
- Installable on Android (Chrome) and iPhone (Safari, iOS 16.4+).
- Every member sees only their own family's data.

## 2. Scope

**In scope (MVP)**: auth, family creation and invites, tasks (CRUD, assign, status, priority, due date), recurring tasks, filters, reminders (web push and in-app), comments, PWA install, English/Arabic UI, light/dark theme.

**Phase 2 (design for it, do not build yet)**: shared shopping list, points and leaderboard, calendar view, file attachments, categories/labels beyond a simple list.

**Out of scope**: native iOS/Android apps, payments, public sign-up marketplace, email marketing, third-party calendar sync, AI features.

## 3. Roles and permissions

| Action | Admin (parent) | Member | Child |
| --- | --- | --- | --- |
| Create family, rotate invite code | Yes | No | No |
| Invite / remove members, change roles | Yes | No | No |
| Create task for anyone | Yes | Yes | Only for self |
| Edit any task | Yes | Own created tasks | Own assigned tasks (status only) |
| Delete task | Yes | Own created tasks | No |
| Change status of a task | Yes | Yes (own or created) | Own assigned only |
| View tasks | All family tasks | All family tasks | Only tasks assigned to them |
| Comment | Yes | Yes | On visible tasks |

Rules: a family has at least one admin. The last admin cannot leave or be demoted. A user belongs to exactly one family in the MVP.

## 4. Functional requirements

### 4.1 Authentication and accounts

- FR-1: Register with name, email, password (min 8 chars). Email is unique and case-insensitive.
- FR-2: Log in with email and password; receive an access token (30 min) and a refresh token (30 days).
- FR-3: Log out (revokes the refresh token on that device).
- FR-4: Change name, password, language, and theme in a profile screen.
- FR-5: Password reset by email link. If email sending is not configured, an admin can set a temporary password for a member.

### 4.2 Family

- FR-6: After first login, a user either creates a family (becomes admin) or joins with a 6-character invite code.
- FR-7: Admin can view the member list, change roles, remove a member, and regenerate the invite code (old code stops working).
- FR-8: Admin can create a child account directly (name, username or email, password) without the child needing an email.

### 4.3 Tasks

- FR-9: Create a task with: title (required, max 120 chars), description (optional, max 2000), assignee (optional, defaults to creator), due date and optional time, priority (Low, Medium, High), and recurrence.
- FR-10: Status flow: To Do → In Progress → Done. Any member may move a task back. Setting Done records `completed_at` and `completed_by`.
- FR-11: Edit and delete tasks per the permissions table. Deletion is soft (kept 30 days, then purged).
- FR-12: Views: **Today**, **My Tasks**, **Family Tasks**, **Done**. Each is a list, with a status segmented control.
- FR-13: Filters: assignee, status, priority, due (overdue, today, this week, none). Sort: due date, priority, created. Text search on title.
- FR-14: Overdue tasks (due date passed and not Done) are visually flagged.
- FR-15: Quick-complete: tapping the checkbox on a list row sets Done, with an Undo snackbar for 5 seconds.

### 4.4 Recurring tasks

- FR-16: Recurrence options: none, daily, weekly (choose weekdays), monthly (same day), custom interval in days.
- FR-17: When a recurring task is completed, the system creates the next occurrence with the next due date, same assignee, and links it to the same `series_id`. The completed occurrence stays in history.
- FR-18: Optional "rotate assignee": next occurrence goes to the next family member in a chosen list (chore rotation).
- FR-19: Editing a recurring task asks: "This task only" or "All future tasks".

### 4.5 Reminders and notifications

- FR-20: Per task reminder: none, at due time, 15 min, 1 hour, 1 day before.
- FR-21: Notify the assignee when a task is assigned to them, when its due soon, and when someone comments on it.
- FR-22: Notify the creator when their task is marked Done.
- FR-23: Channels: web push (when subscribed), plus an in-app notification inbox with unread badge as a fallback.
- FR-24: User settings to turn each notification type on or off, and quiet hours (default 22:00 to 07:00).
- FR-25: A background scheduler checks for due reminders every minute and sends each exactly once.

### 4.6 Comments

- FR-26: Add, edit (own, within 10 minutes), and delete (own, or admin) comments on a task. Plain text only.

### 4.7 PWA

- FR-27: Installable with a web app manifest and service worker; shows an "Install" hint on first visit when supported.
- FR-28: Offline: the app shell loads offline, and the last-fetched task lists are readable. Changes made offline are queued and synced when online, with last-write-wins and a visible "Syncing" indicator.
- FR-29: Show a banner when offline.

### 4.8 Localization

- FR-30: English and Arabic. Arabic switches the layout to RTL (use CSS logical properties). All strings are in translation files. Dates and numbers follow the selected locale. Default language comes from the browser.

## 5. Non-functional requirements

- **Performance**: first load under 2 s on 4G (JS bundle under 250 KB gzipped on the initial route); API p95 under 300 ms for list endpoints.
- **Scale target**: up to 50 families and 500 users with no architecture change.
- **Security**: bcrypt or argon2 password hashing, HTTPS only, CORS limited to the app origin, rate limiting on auth endpoints (10 per minute per IP), input validation on every endpoint, no secrets in the repo, and strict tenant isolation (every query filtered by `family_id` from the token, never from client input).
- **Privacy**: no third-party analytics or trackers. A user can export and delete their data.
- **Reliability**: daily automated database backup, kept 14 days. Timestamps are stored in UTC and shown in the user's timezone.
- **Accessibility**: WCAG 2.1 AA; touch targets at least 44×44 px; visible focus; screen-reader labels; never rely on color alone.
- **Browser support**: last 2 versions of Chrome, Safari (iOS 16.4+), Firefox, Edge.
- **Maintainability**: typed code (TypeScript on frontend, type hints on backend), linting, and at least 70% test coverage on backend business logic.

## 6. Architecture

```
[Phone / Browser PWA]  <--HTTPS/JSON-->  [FastAPI app]  <-->  [PostgreSQL]
   React + Service Worker                  |   |
                                           |   +--> APScheduler job (reminders, recurrence cleanup)
                                           +------> Web Push (pywebpush, VAPID)
```

- Single deployable backend container plus a static frontend (served by the backend or a CDN).
- Stateless API; auth via bearer tokens.
- The scheduler runs in the same process for the MVP (use a DB lock so it runs only once if scaled to multiple instances).

## 7. Tech stack (pin versions in lockfiles)

| Area | Choice |
| --- | --- |
| Frontend | React 18, TypeScript, Vite |
| Styling | Tailwind CSS (with logical-property utilities for RTL) |
| Routing / data | React Router, TanStack Query (caching and offline queue) |
| Forms / validation | React Hook Form + Zod |
| i18n | i18next (en, ar) |
| PWA | vite-plugin-pwa (Workbox) |
| Icons | lucide-react |
| Backend | Python 3.12, FastAPI, Pydantic v2, Uvicorn |
| DB / ORM | PostgreSQL 16 (SQLite allowed for local dev), SQLAlchemy 2, Alembic |
| Auth | python-jose or PyJWT, passlib\[bcrypt\] |
| Push | pywebpush (VAPID keys) |
| Scheduler | APScheduler |
| Tests | pytest + httpx (backend); Vitest + Testing Library + Playwright (frontend) |
| Tooling | Docker + docker-compose, Ruff, mypy, ESLint, Prettier, GitHub Actions |

## 8. Data model

All tables have `id` (UUID, primary key), `created_at`, and `updated_at` (UTC) unless noted.

**families**: name (str), invite\_code (str(6), unique), timezone (str, default "Africa/Cairo"), default\_language (en|ar).

**users**: family\_id (FK, nullable until joined), name, email (unique, lowercased, nullable for child accounts), username (unique, nullable), password\_hash, role (admin|member|child), language (en|ar), theme (system|light|dark), avatar\_color (str), is\_active (bool), notification\_prefs (JSON), quiet\_hours\_start, quiet\_hours\_end.

**tasks**: family\_id (FK), title, description, status (todo|in\_progress|done), priority (low|medium|high), due\_at (timestamp, nullable), has\_time (bool), assignee\_id (FK users, nullable), creator\_id (FK users), completed\_at, completed\_by (FK), reminder\_offset\_minutes (int, nullable), series\_id (UUID, nullable), recurrence\_rule (JSON, nullable), rotate\_assignees (JSON list of user ids, nullable), deleted\_at (nullable). Indexes: (family\_id, status), (family\_id, assignee\_id, status), (family\_id, due\_at).

**comments**: task\_id (FK), user\_id (FK), text, edited\_at (nullable), deleted\_at (nullable).

**notifications**: user\_id (FK), type (assigned|due\_soon|overdue|commented|completed), task\_id (FK, nullable), title, body, read\_at (nullable), sent\_push\_at (nullable).

**push\_subscriptions**: user\_id (FK), endpoint (unique), p256dh, auth, user\_agent, last\_success\_at.

**refresh\_tokens**: user\_id (FK), token\_hash, expires\_at, revoked\_at, device\_info.

**reminders\_sent**: task\_id, user\_id, due\_at\_snapshot; unique on that triple, to guarantee exactly-once sending.

`recurrence_rule` JSON example: `{"freq":"weekly","interval":1,"weekdays":[1,3],"until":null}`.

## 9. API specification

Base path `/api/v1`. JSON only. Auth: `Authorization: Bearer <access_token>`. Errors use `{ "error": { "code": "string", "message": "string", "fields": {} } }` with proper HTTP codes (400, 401, 403, 404, 409, 422, 429). List endpoints support `limit` (default 50, max 100) and `cursor` pagination. Interactive docs are auto-generated at `/docs`.

**Auth**

- `POST /auth/register` {name, email, password} → 201 user
- `POST /auth/login` {email\_or\_username, password} → {access\_token, refresh\_token, user}
- `POST /auth/refresh` {refresh\_token} → new tokens (rotate the refresh token)
- `POST /auth/logout` {refresh\_token} → 204
- `POST /auth/password-reset/request`, `POST /auth/password-reset/confirm`

**Users**

- `GET /me`, `PATCH /me` (name, language, theme, notification\_prefs, quiet hours)
- `POST /me/password` {current, new}
- `DELETE /me` (delete account), `GET /me/export` (JSON data export)

**Family**

- `POST /families` {name} → family (caller becomes admin)
- `POST /families/join` {invite\_code} → family
- `GET /families/me` → family with members
- `PATCH /families/me` (admin) name, timezone
- `POST /families/me/invite-code/rotate` (admin)
- `POST /families/me/members` (admin) create child or member account
- `PATCH /families/me/members/{user_id}` (admin) role, is\_active
- `DELETE /families/me/members/{user_id}` (admin)

**Tasks**

- `GET /tasks` query: `assignee` (id or `me`), `status`, `priority`, `due` (overdue|today|week|none), `q`, `sort`, `include_done`
- `POST /tasks`
- `GET /tasks/{id}`
- `PATCH /tasks/{id}` fields plus `scope` (`this`|`future`) for recurring tasks
- `POST /tasks/{id}/complete` and `POST /tasks/{id}/reopen`
- `DELETE /tasks/{id}` (soft delete; `scope` for recurring)

**Comments**

- `GET /tasks/{id}/comments`, `POST /tasks/{id}/comments`
- `PATCH /comments/{id}`, `DELETE /comments/{id}`

**Notifications and push**

- `GET /notifications`, `POST /notifications/{id}/read`, `POST /notifications/read-all`
- `GET /push/vapid-public-key`
- `POST /push/subscribe` {endpoint, keys}, `DELETE /push/subscribe`

**Health**: `GET /health` → {status: "ok"}.

Task response example:

```json
{
  "id": "uuid", "title": "Take out trash", "description": "",
  "status": "todo", "priority": "medium",
  "due_at": "2026-11-20T18:00:00Z", "has_time": true,
  "assignee": {"id": "uuid", "name": "Omar", "avatar_color": "#2F80ED"},
  "creator_id": "uuid", "recurrence_rule": {"freq": "daily", "interval": 1},
  "is_overdue": false, "comment_count": 2
}
```

## 10. Business logic details

- **Complete a recurring task**: in one DB transaction, mark the current task Done, compute the next due date from the rule (based on the original due date, not the completion time, so schedules don't drift), clone the task as To Do with the same `series_id`, pick the assignee (rotation if enabled), and create the notification. Stop if `until` has passed.
- **Reminder scheduler (every minute)**: find tasks that are not Done and not deleted, with `due_at - reminder_offset <= now`, with no matching row in `reminders_sent`. Respect quiet hours by deferring until quiet hours end. Insert the in-app notification, attempt web push, and remove subscriptions that return 404 or 410.
- **Overdue**: computed (`due_at < now` and status ≠ Done). Send one "overdue" notification per task, at the first run after the due time.
- **Soft delete purge**: a daily job removes tasks deleted more than 30 days ago.
- **Tenant isolation**: a dependency injects `current_user` and `family_id` from the token. Repository functions require `family_id`. Add tests that user A cannot read or modify family B's data.

## 11. UI/UX design specification

### 11.1 Principles

Mobile-first (design at 390 px width, scale up to a centered column of max 720 px on desktop). One-handed use: primary actions in the bottom area. Few taps: adding a task takes 3 taps and a title. Friendly and calm, not corporate.

### 11.2 Design tokens

- **Colors (light)**: primary `#2F6FED`, primary-dark `#1F4FB8`, success `#1E9E6A`, warning `#E5A100`, danger `#D64545`, background `#F7F8FA`, surface `#FFFFFF`, text `#1B1F27`, muted text `#5F6B7A`, border `#E3E7ED`.
- **Colors (dark)**: background `#0F1318`, surface `#181E26`, text `#ECEFF4`, muted `#9AA5B4`, border `#2A323D`, primary `#6B9BFF`.
- **Priority colors**: High = danger, Medium = warning, Low = muted blue-gray (always paired with an icon or label).
- **Member avatars**: colored circle with initials; 8 preset colors.
- **Typography**: Inter for English; Noto Sans Arabic for Arabic (self-hosted). Sizes: 12, 14, 16 (body), 18, 22, 28. Line height 1.5.
- **Spacing scale**: 4, 8, 12, 16, 24, 32. **Radius**: 12 px for cards and inputs, 999 px for chips and buttons. **Shadow**: one soft elevation for cards and sheets.
- **Motion**: 150 to 200 ms ease-out; respect `prefers-reduced-motion`.

### 11.3 Navigation

Bottom tab bar with 4 tabs: **Today**, **Tasks** (My / Family toggle), **Family**, **Me**. A floating action button (+) opens the Add Task sheet. A bell icon in the header opens Notifications with an unread badge. On desktop (≥1024 px), the tab bar becomes a left sidebar.

### 11.4 Screens

1. **Welcome / Login / Register**: logo, email and password fields, show/hide password, language switcher, link to "Join with code".
2. **Family setup** (first run): two cards, "Create a family" and "Join with a code" (6-box code input).
3. **Today**: greeting with date; sections Overdue, Due today, No date (assigned to me); progress ring ("3 of 5 done"); empty state with a friendly message.
4. **Tasks**: segmented control My | Family; status chips (All, To Do, In Progress, Done); filter button opening a bottom sheet; search; task rows with checkbox, title, assignee avatar, due label, priority dot, and recurring icon.
5. **Task detail**: title, status selector, assignee, due, priority, recurrence, reminder, description, comments thread with input, activity line ("Created by Sara, 2 days ago"), edit and delete in a menu.
6. **Add/Edit task** (bottom sheet): title field (auto-focused), assignee avatars picker, due date quick chips (Today, Tomorrow, Weekend, Pick date), priority, "Repeat" row, "Remind me" row, description (collapsed), Save button.
7. **Family**: member list with role badges; admin sees invite code card (copy and share buttons), add child account, change role, remove.
8. **Notifications**: list grouped by day, unread highlighted, tap opens the task, "Mark all read".
9. **Me / Settings**: profile, language, theme, notification toggles, quiet hours, install app hint, change password, export data, delete account, log out.

### 11.5 Components

Button (primary, secondary, ghost, danger), TextField, Select/Sheet picker, Chip, SegmentedControl, TaskRow, TaskCard, Avatar and AvatarStack, Badge, BottomSheet, Dialog, Snackbar (with Undo), EmptyState, Skeleton loader, OfflineBanner, TabBar, ProgressRing.

### 11.6 States and feedback

Every list has loading (skeletons), empty, error (retry button), and offline states. Destructive actions need confirmation. Forms show inline validation messages. Success feedback uses a snackbar, never a blocking dialog.

### 11.7 RTL and localization

Use logical properties (`ms-`, `me-`, `ps-`, `pe-`, `start`, `end`). Mirror directional icons (chevrons, back arrows). Keep numbers and dates in the locale's format. Test every screen in both directions.

## 12. PWA specification

- `manifest.webmanifest`: name "Family Tasks", short\_name "Tasks", `display: standalone`, `start_url: /`, `theme_color` and `background_color` set from tokens, icons at 192, 512, and a maskable 512 PNG.
- Service worker (Workbox): precache the app shell; stale-while-revalidate for API GET requests on task lists; background sync queue for failed mutations; handles `push` and `notificationclick` (opens the related task).
- iPhone notes: push works only after the app is added to the Home Screen (iOS 16.4+), so show an "Add to Home Screen" instruction card on iOS Safari, and always keep the in-app inbox as a fallback.
- Must pass Lighthouse PWA and Accessibility checks with scores of 90 or higher.

## 13. Project structure

```
family-tasks/
  docker-compose.yml
  .env.example
  README.md
  backend/
    app/
      main.py
      core/ (config.py, security.py, db.py, scheduler.py)
      models/  schemas/  routers/  services/  repositories/
      tests/
    alembic/
    pyproject.toml
    Dockerfile
  frontend/
    src/
      app/ (router, providers)
      features/ (auth, family, tasks, notifications, settings)
      components/  hooks/  lib/ (api, i18n, push)
      locales/ (en.json, ar.json)
      styles/
    public/ (icons, manifest)
    vite.config.ts  package.json
```

## 14. Configuration (environment variables)

`DATABASE_URL`, `SECRET_KEY`, `ACCESS_TOKEN_MINUTES=30`, `REFRESH_TOKEN_DAYS=30`, `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` (mailto), `CORS_ORIGINS`, `SMTP_*` (optional), `APP_BASE_URL`, `ENV` (dev|prod).

## 15. Deployment and phone setup

- Provide a `docker-compose.yml` for local use (backend, frontend, Postgres).
- Deploy to any host that provides HTTPS (Render, Railway, Fly.io, or a home server or Raspberry Pi behind Cloudflare Tunnel). HTTPS is mandatory for the service worker and push.
- CI: lint, type-check, and test on every push.
- Backups: nightly `pg_dump` to a mounted volume or object storage, 14-day retention.
- **Phone install guide to include in the README**: Android (Chrome menu → Install app), iPhone (Safari Share → Add to Home Screen), then log in and allow notifications.

## 16. Testing and quality

- Backend unit tests for permissions, recurrence calculation, reminder scheduling (exactly once), and tenant isolation.
- API tests for every endpoint's success and failure paths.
- Frontend component tests for TaskRow, Add Task sheet, and filters.
- End-to-end (Playwright) for: register → create family → add task → assign → complete → recurring next occurrence appears; run once in LTR and once in RTL.
- Manual device checklist: Android Chrome and iPhone Safari (install, offline, push).

## 17. Milestones and acceptance criteria

| # | Deliverable | Done when |
| --- | --- | --- |
| M1 | Repo, Docker, DB models, migrations, auth | Register, login, refresh, logout work with tests |
| M2 | Families, roles, invites | Create, join, rotate code; permissions enforced and tested |
| M3 | Tasks API, filters, comments | All task endpoints and tenant-isolation tests pass |
| M4 | Frontend core: auth, tabs, Today, Tasks, Add/Edit, Detail | A family can manage tasks from a phone-size browser |
| M5 | Recurring tasks and rotation | Completing a recurring task creates the next one correctly |
| M6 | Notifications: inbox, scheduler, web push | A reminder arrives once on Android and in-app on iPhone |
| M7 | PWA, offline queue, i18n and RTL, dark mode | Installable; offline read and queued writes; Arabic fully mirrored |
| M8 | Hardening, docs, deployment | Lighthouse 90+, README with deploy and phone guide, backups working |

## 18. Phase 2 hooks (keep the design ready)

Add `categories` and `task_categories` tables later without changing tasks. Reserve a `points` integer on tasks (default 0) and a `points_total` on users. Keep notification types extensible. A shopping list can be a separate `lists` and `list_items` module.

## 19. Instructions for the building model

- Deliver working code, not pseudocode, one milestone at a time.
- Prefer simple, boring solutions; do not introduce libraries outside section 7 without a reason.
- Include `.env.example`, seed script (one demo family with 4 users and 12 tasks), and run commands in the README.
- Write the tests listed in section 16 alongside the code.
- At the end of each milestone, list what is done, what is next, and any assumptions you made.
