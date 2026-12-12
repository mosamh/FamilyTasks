# Family Tasks frontend

Mobile-first React 18 PWA built with Vite, TypeScript, Tailwind CSS and i18next. It includes the M4 task-management flow, recurring rules/assignee rotation, notification inbox, offline task cache and queued writes, Arabic RTL, theme switching and an installable service worker shell.

## Run locally

```sh
npm ci
npm run dev
```

The local development configuration uses the real API via `.env.local`:

```env
VITE_API_BASE_URL=http://localhost:8000
```

Requests use the spec's `/api/v1` routes. API responses are used when reachable; the local store keeps the last task data available offline. Failed offline writes are persisted and retried when connectivity returns. The PWA's Workbox configuration caches the app shell and task GET responses and queues same-origin POST/PATCH/DELETE mutations.

## Checks and container

```sh
npm test
npm run build
npm run lint
docker build -t family-tasks-frontend .
```

The production image serves the static build with Nginx and proxies `/api/` to the `backend` service.

## Install on phones

- **Android:** open the HTTPS site in Chrome and choose **Install app** (or use the install prompt in Settings).
- **iPhone:** open the HTTPS site in Safari, tap **Share → Add to Home Screen**, then open the installed app. Web Push on iOS requires the installed Home Screen app; the in-app inbox remains available as a fallback.

For offline testing, load the app once while online, then enable airplane mode. Previously fetched tasks remain available and completed/created changes show the queued sync indicator.
