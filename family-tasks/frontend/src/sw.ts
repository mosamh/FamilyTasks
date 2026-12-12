import { clientsClaim } from 'workbox-core';
import { BackgroundSyncPlugin } from 'workbox-background-sync';
import { precacheAndRoute } from 'workbox-precaching';
import { NavigationRoute, registerRoute } from 'workbox-routing';
import { createHandlerBoundToURL } from 'workbox-precaching';
import { NetworkOnly, StaleWhileRevalidate } from 'workbox-strategies';

declare let self: ServiceWorkerGlobalScope & { __WB_MANIFEST: Array<unknown> };
self.skipWaiting();
clientsClaim();
precacheAndRoute(self.__WB_MANIFEST);
registerRoute(new NavigationRoute(createHandlerBoundToURL('/index.html')));

registerRoute(
  ({ url, request }) => url.pathname.startsWith('/api/v1/tasks') && request.method === 'GET',
  new StaleWhileRevalidate({ cacheName: 'task-lists' })
);
registerRoute(
  ({ url, request }) => url.pathname.startsWith('/api/v1/') && request.headers.get('X-Queued-Replay') !== 'true',
  new NetworkOnly({ plugins: [new BackgroundSyncPlugin('family-task-mutations', { maxRetentionTime: 24 * 60 })] }),
  'POST'
);
for (const method of ['PATCH', 'DELETE'] as const) {
  registerRoute(
    ({ url, request }) => url.pathname.startsWith('/api/v1/') && request.headers.get('X-Queued-Replay') !== 'true',
    new NetworkOnly({ plugins: [new BackgroundSyncPlugin('family-task-mutations', { maxRetentionTime: 24 * 60 })] }),
    method
  );
}

self.addEventListener('push', event => {
  let payload: { title?: string; body?: string; url?: string } = {};
  try { payload = event.data?.json() as typeof payload || {}; } catch { payload = { body: event.data?.text() }; }
  event.waitUntil(self.registration.showNotification(payload.title || 'Family Tasks', {
    body: payload.body || 'You have a family task update.',
    icon: '/icons/icon-192.png',
    badge: '/icons/icon-192.png',
    data: { url: payload.url || '/' }
  }));
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  const target = new URL(String(event.notification.data?.url || '/'), self.location.origin).href;
  event.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(windowClients => {
    const existing = windowClients.find(client => client.url.startsWith(self.location.origin));
    if (existing) return existing.navigate(target).then(() => existing.focus());
    return self.clients.openWindow(target);
  }));
});
