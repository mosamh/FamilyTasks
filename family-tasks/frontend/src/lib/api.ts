import type { Notice, Status, Task, TaskInput, User } from '../types';
import type { CheckinStatus, RajabCheckin, RajabHabit, RajabTrackerData } from './rajab';

export const API_BASE = import.meta.env.MODE === 'test'
  ? undefined
  : ((import.meta.env.VITE_API_BASE_URL as string | undefined) ?? (import.meta.env.PROD ? '' : undefined));
const STORAGE_KEY = 'family-tasks-data';
const RAJAB_STORAGE_KEY = 'family-tasks-rajab-checkins';
const QUEUE_KEY = 'family-tasks-queue';
const me: User = { id: 'user-sara', name: 'Sara', email: 'sara@example.com', role: 'admin', avatar_color: '#8b75d7' };
const family: User[] = [
  me,
  { id: 'user-omar', name: 'Omar', email: 'omar@example.com', role: 'member', avatar_color: '#f08c59' },
  { id: 'user-lina', name: 'Lina', email: 'lina@example.com', role: 'child', avatar_color: '#48a994' }
];
const seedTasks = (): Task[] => {
  const now = new Date();
  const today = (hour: number) => { const d = new Date(now); d.setHours(hour, 0, 0, 0); return d.toISOString(); };
  return [
    { id: 'task-1', title: 'Pack Lina’s school lunch', description: 'Her favorite sandwich and an apple.', status: 'todo', priority: 'high', due_at: today(8), has_time: false, assignee: { id: 'user-sara', name: 'Sara', avatar_color: '#8b75d7' }, creator_id: me.id, recurrence_rule: { freq: 'daily', interval: 1 }, is_overdue: false, comment_count: 2 },
    { id: 'task-2', title: 'Water the balcony plants', description: '', status: 'in_progress', priority: 'medium', due_at: today(17), has_time: false, assignee: { id: 'user-omar', name: 'Omar', avatar_color: '#f08c59' }, creator_id: me.id, recurrence_rule: null, is_overdue: false, comment_count: 0 },
    { id: 'task-3', title: 'Read together for 20 minutes', description: '', status: 'todo', priority: 'low', due_at: null, has_time: false, assignee: { id: 'user-lina', name: 'Lina', avatar_color: '#48a994' }, creator_id: me.id, recurrence_rule: null, is_overdue: false, comment_count: 1 },
    { id: 'task-4', title: 'Pick up groceries', description: 'Milk, bread, oranges', status: 'done', priority: 'medium', due_at: today(12), has_time: true, assignee: { id: 'user-sara', name: 'Sara', avatar_color: '#8b75d7' }, creator_id: me.id, recurrence_rule: null, is_overdue: false, comment_count: 0 }
  ];
};
type Store = { tasks: Task[]; notices: Notice[]; comments: Record<string, string[]>; inviteCode: string; familyName: string };
const initialStore = (): Store => ({
  tasks: seedTasks(),
  notices: [{ id: 'n1', title: 'A new task for you', body: 'Omar assigned “Water the balcony plants” to you.', read: false, created_at: new Date().toISOString() }],
  comments: { 'task-1': ['Don’t forget the water bottle!', 'Packed and ready.'] },
  inviteCode: 'HOME26',
  familyName: 'The Hassan family'
});
function store(): Store {
  try { const data = localStorage.getItem(STORAGE_KEY); if (data) return JSON.parse(data) as Store; } catch { /* use initial state */ }
  const data = initialStore(); persist(data); return data;
}
function persist(data: Store) { localStorage.setItem(STORAGE_KEY, JSON.stringify(data)); }
export function getQueueCount() { try { return (JSON.parse(localStorage.getItem(QUEUE_KEY) || '[]') as unknown[]).length; } catch { return 0; } }
export async function flushQueuedMutations() {
  if (API_BASE === undefined || !navigator.onLine) return;
  const queue = JSON.parse(localStorage.getItem(QUEUE_KEY) || '[]') as { path: string; method: string; body?: unknown }[];
  const remaining = [];
  for (const item of queue) {
    try { await request(item.path, item.method, item.body, true); } catch { remaining.push(item); }
  }
  localStorage.setItem(QUEUE_KEY, JSON.stringify(remaining));
}
function queueMutation(path: string, method: string, body?: unknown) {
  const queue = JSON.parse(localStorage.getItem(QUEUE_KEY) || '[]') as { path: string; method: string; body?: unknown }[];
  queue.push({ path, method, body }); localStorage.setItem(QUEUE_KEY, JSON.stringify(queue));
}
export class ApiError extends Error {
  constructor(readonly status: number, message = `Request failed: ${status}`) { super(message); }
}
async function request<T>(path: string, method = 'GET', body?: unknown, replay = false): Promise<T> {
  if (API_BASE === undefined) throw new Error('API is not configured');
  const send = () => fetch(`${API_BASE}/api/v1${path}`, {
    method, headers: { 'Content-Type': 'application/json', ...(replay ? { 'X-Queued-Replay': 'true' } : {}), ...(localStorage.getItem('family-tasks-token') ? { Authorization: `Bearer ${localStorage.getItem('family-tasks-token')}` } : {}) },
    ...(body === undefined ? {} : { body: JSON.stringify(body) })
  });
  let response = await send();
  const skipRefresh = ['/auth/login', '/auth/register', '/auth/refresh', '/auth/logout'].some(route => path.startsWith(route));
  if (response.status === 401 && !skipRefresh && localStorage.getItem('family-tasks-refresh-token')) {
    const refreshed = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: localStorage.getItem('family-tasks-refresh-token') })
    });
    if (refreshed.ok) {
      const tokens = await refreshed.json() as { access_token?: string; refresh_token?: string };
      if (tokens.access_token) localStorage.setItem('family-tasks-token', tokens.access_token);
      if (tokens.refresh_token) localStorage.setItem('family-tasks-refresh-token', tokens.refresh_token);
      response = await send();
    } else {
      localStorage.removeItem('family-tasks-token'); localStorage.removeItem('family-tasks-refresh-token');
    }
  }
  if (!response.ok) {
    let message = `Request failed: ${response.status}`;
    try {
      const payload = await response.json() as { error?: { message?: string }; detail?: string };
      message = payload.error?.message || payload.detail || message;
    } catch { /* use the HTTP status when the server response is not JSON */ }
    throw new ApiError(response.status, message);
  }
  return response.status === 204 ? undefined as T : response.json() as Promise<T>;
}
async function remoteOr<T>(path: string, method: string, body: unknown, fallback: () => T): Promise<T> {
  if (API_BASE !== undefined && navigator.onLine) {
    try { return await request<T>(path, method, body); }
    catch (error) {
      if (error instanceof ApiError) throw error;
      if (method !== 'GET' && new URL(API_BASE, location.origin).origin !== location.origin) queueMutation(path, method, body);
    }
  }
  if (method !== 'GET' && !navigator.onLine) queueMutation(path, method, body);
  return fallback();
}
export async function listTasks(params: { view?: string; status?: Status | 'all'; q?: string; due?: string } = {}): Promise<Task[]> {
  const result = await remoteOr<unknown>('/tasks', 'GET', undefined, () => {
    let tasks = store().tasks;
    if (params.view === 'my') tasks = tasks.filter(task => task.assignee?.id === me.id);
    if (params.status && params.status !== 'all') tasks = tasks.filter(task => task.status === params.status);
    if (params.q) tasks = tasks.filter(task => task.title.toLowerCase().includes(params.q!.toLowerCase()));
    if (params.due === 'none') tasks = tasks.filter(task => !task.due_at);
    return tasks.map(task => ({ ...task, is_overdue: Boolean(task.due_at && new Date(task.due_at) < new Date() && task.status !== 'done') }));
  });
  if (Array.isArray(result)) return result as Task[];
  if (typeof result === 'object' && result !== null && 'items' in result && Array.isArray(result.items)) {
    return result.items as Task[];
  }
  return [];
}
export async function getRajabTracker(): Promise<RajabTrackerData> {
  return remoteOr('/rajab', 'GET', undefined, () => {
    let checkins: RajabCheckin[] = [];
    try { checkins = JSON.parse(localStorage.getItem(RAJAB_STORAGE_KEY) || '[]') as RajabCheckin[]; } catch { /* start with an empty tracker */ }
    return {
      members: family.map(({ id, name, avatar_color }) => ({ id, name, avatar_color })),
      checkins
    };
  });
}
export async function setRajabCheckin(day: string, habit: RajabHabit, status: CheckinStatus | null) {
  return remoteOr('/rajab/checkins', 'PUT', { day, habit, status }, () => {
    const userId = currentUser().id;
    let checkins: RajabCheckin[] = [];
    try { checkins = JSON.parse(localStorage.getItem(RAJAB_STORAGE_KEY) || '[]') as RajabCheckin[]; } catch { /* start with an empty tracker */ }
    checkins = checkins.filter(item => !(item.user_id === userId && item.day === day && item.habit === habit));
    if (status) checkins.push({ user_id: userId, day, habit, status });
    localStorage.setItem(RAJAB_STORAGE_KEY, JSON.stringify(checkins));
    return { ok: true };
  });
}
export async function createTask(input: TaskInput): Promise<Task> {
  return remoteOr('/tasks', 'POST', { ...input, assignee_id: input.assignee_id }, () => {
    const data = store(); const assignee = input.assignee_id ? family.find(user => user.id === input.assignee_id) || me : null;
    const task: Task = { ...input, id: crypto.randomUUID(), status: 'todo', assignee, creator_id: me.id, is_overdue: false, comment_count: 0, ...(input.recurrence_rule ? { series_id: crypto.randomUUID() } : {}) };
    data.tasks = [task, ...data.tasks]; persist(data); return task;
  });
}
export async function updateTask(id: string, input: Partial<TaskInput>): Promise<Task> {
  return remoteOr(`/tasks/${id}`, 'PATCH', input, () => {
    const data = store(); const index = data.tasks.findIndex(task => task.id === id);
    if (index < 0) throw new Error('Task not found');
    const task = { ...data.tasks[index], ...input };
    if (input.assignee_id !== undefined) task.assignee = input.assignee_id ? family.find(user => user.id === input.assignee_id) || me : null;
    data.tasks[index] = task; persist(data); return task;
  });
}
export async function deleteTask(id: string) {
  return remoteOr(`/tasks/${id}`, 'DELETE', undefined, () => {
    const data = store(); data.tasks = data.tasks.filter(task => task.id !== id); persist(data);
  });
}
export async function setTaskStatus(id: string, status: Status): Promise<Task> {
  const path = status === 'in_progress' ? `/tasks/${id}` : `/tasks/${id}/${status === 'done' ? 'complete' : 'reopen'}`;
  const method = status === 'in_progress' ? 'PATCH' : 'POST';
  return remoteOr(path, method, status === 'in_progress' ? { status } : {}, () => {
    const data = store(); const index = data.tasks.findIndex(task => task.id === id);
    if (index < 0) throw new Error('Task not found');
    const current = data.tasks[index]; const updated = { ...current, status };
    data.tasks[index] = updated;
    if (status === 'done' && current.recurrence_rule && current.series_id) {
      const nextDate = current.due_at ? new Date(current.due_at) : new Date();
      const rule = current.recurrence_rule;
      if (rule.freq === 'daily') nextDate.setDate(nextDate.getDate() + 1);
      if (rule.freq === 'custom') nextDate.setDate(nextDate.getDate() + (rule.interval || 1));
      if (rule.freq === 'weekly') {
        const weekdays = rule.weekdays?.length ? rule.weekdays : [nextDate.getDay()];
        do { nextDate.setDate(nextDate.getDate() + 1); } while (!weekdays.includes(nextDate.getDay()));
      }
      if (rule.freq === 'monthly') {
        const day = nextDate.getDate();
        nextDate.setDate(1); nextDate.setMonth(nextDate.getMonth() + 1);
        const monthEnd = new Date(nextDate.getFullYear(), nextDate.getMonth() + 1, 0).getDate();
        nextDate.setDate(Math.min(day, monthEnd));
      }
      const rotation = rule.rotate_assignee_ids || [];
      const currentAssigneeId = current.assignee?.id || '';
      const currentIndex = rotation.indexOf(currentAssigneeId);
      const nextAssigneeId = currentIndex >= 0 && rotation.length > 1 ? rotation[(currentIndex + 1) % rotation.length] : rotation.length && currentIndex < 0 ? rotation[0] : currentAssigneeId;
      const nextAssignee = family.find(user => user.id === nextAssigneeId) || current.assignee;
      data.tasks.unshift({ ...current, id: crypto.randomUUID(), status: 'todo', due_at: nextDate.toISOString(), assignee: nextAssignee, is_overdue: false, comment_count: 0 });
    }
    persist(data); return updated;
  });
}
export async function getFamily() { return remoteOr('/families/me', 'GET', undefined, () => ({ name: store().familyName, members: family, invite_code: store().inviteCode })); }
export async function joinOrCreateFamily(name: string, code?: string) {
  return remoteOr(code ? '/families/join' : '/families', 'POST', code ? { invite_code: code } : { name }, () => {
    const data = store(); if (!code) data.familyName = name; persist(data); return { name: data.familyName, invite_code: data.inviteCode };
  });
}
export async function updateFamily(name: string) {
  return remoteOr('/families/me', 'PATCH', { name }, () => {
    const data = store(); data.familyName = name; persist(data); return { name, members: family, invite_code: data.inviteCode };
  });
}
export async function deleteFamily() {
  await remoteOr('/families/me', 'DELETE', undefined, () => {
    const data = store();
    data.familyName = '';
    data.tasks = [];
    persist(data);
  });
}
export async function updateProfile(input: { name?: string; language?: string; theme?: string }) {
  return remoteOr('/me', 'PATCH', input, () => {
    const user = currentUser();
    const updated = { ...user, ...(input.name ? { name: input.name } : {}) };
    localStorage.setItem('family-tasks-user', JSON.stringify(updated));
    return updated;
  });
}
export async function changePassword(current: string, newPassword: string) {
  await remoteOr('/me/password', 'POST', { current, new: newPassword }, () => undefined);
}
export async function exportProfile() {
  if (API_BASE !== undefined) {
    const data = await request<unknown>('/me/export', 'GET');
    return data;
  }
  return { user: currentUser(), family: store().familyName, tasks: store().tasks };
}
export async function deleteProfile() {
  await remoteOr('/me', 'DELETE', undefined, () => {
    localStorage.clear();
  });
}
export async function getNotices(): Promise<Notice[]> {
  const result = await remoteOr<unknown>('/notifications', 'GET', undefined, () => store().notices);
  if (Array.isArray(result)) return result as Notice[];
  if (typeof result === 'object' && result !== null && 'items' in result && Array.isArray(result.items)) {
    return result.items as Notice[];
  }
  return [];
}
export async function markAllNoticesRead() { return remoteOr('/notifications/read-all', 'POST', {}, () => { const data = store(); data.notices = data.notices.map(n => ({ ...n, read: true })); persist(data); return undefined; }); }
export async function addComment(taskId: string, value: string) {
  await remoteOr(`/tasks/${taskId}/comments`, 'POST', { body: value }, () => {
    const data = store(); data.comments[taskId] = [...(data.comments[taskId] || []), value];
    data.tasks = data.tasks.map(task => task.id === taskId ? { ...task, comment_count: task.comment_count + 1 } : task);
    persist(data); return data.comments[taskId];
  });
  return getComments(taskId);
}
export async function getComments(taskId: string) {
  const result = await remoteOr<unknown>(`/tasks/${taskId}/comments`, 'GET', undefined, () => store().comments[taskId] || []);
  const entries = Array.isArray(result) ? result : typeof result === 'object' && result !== null && 'items' in result && Array.isArray(result.items) ? result.items : [];
  return entries.map(item => {
    if (typeof item === 'string') return item;
    if (typeof item === 'object' && item !== null && 'body' in item && typeof item.body === 'string') return item.body;
    if (typeof item === 'object' && item !== null && 'content' in item && typeof item.content === 'string') return item.content;
    return '';
  }).filter(Boolean);
}
export async function requestPhoneVerification(phone: string): Promise<{ development_code?: string }> {
  if (API_BASE === undefined) return { development_code: '123456' };
  return request('/auth/phone-verification/request', 'POST', { phone });
}
export async function confirmPhoneVerification(phone: string, code: string): Promise<unknown> {
  if (API_BASE === undefined) return { message: 'Phone number verified' };
  return request('/auth/phone-verification/confirm', 'POST', { phone, code });
}
export async function authenticate(path: '/auth/login' | '/auth/register', body: Record<string, string>) {
  let result: { access_token?: string; refresh_token?: string; user?: User };
  if (API_BASE !== undefined) {
    if (path === '/auth/register') await request<User>(path, 'POST', { name: body.name, email: body.email, password: body.password });
    result = await request('/auth/login', 'POST', { email_or_username: body.email, password: body.password });
  } else {
    result = { access_token: 'demo-access-token', refresh_token: 'demo-refresh-token', user: { ...me, name: body.name || me.name, email: body.email || me.email } };
  }
  if (result.access_token) localStorage.setItem('family-tasks-token', result.access_token);
  if (result.refresh_token) localStorage.setItem('family-tasks-refresh-token', result.refresh_token);
  localStorage.setItem('family-tasks-user', JSON.stringify(result.user || me));
  return result.user || me;
}
export async function logout() {
  const refreshToken = localStorage.getItem('family-tasks-refresh-token');
  if (refreshToken) await remoteOr('/auth/logout', 'POST', { refresh_token: refreshToken }, () => undefined);
  localStorage.removeItem('family-tasks-token');
  localStorage.removeItem('family-tasks-refresh-token');
}
function decodeVapidKey(value: string) {
  const padding = '='.repeat((4 - value.length % 4) % 4);
  const base64 = (value + padding).replace(/-/g, '+').replace(/_/g, '/');
  return Uint8Array.from(atob(base64), character => character.charCodeAt(0));
}
export async function subscribeToPush() {
  if (!('serviceWorker' in navigator) || !('PushManager' in window)) throw new Error('Push is not supported on this device');
  const response = await request<{ public_key?: string; vapid_public_key?: string }>('/push/vapid-public-key');
  const key = response.public_key || response.vapid_public_key;
  if (!key) throw new Error('Push configuration is missing');
  const registration = await navigator.serviceWorker.ready;
  const subscription = await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: decodeVapidKey(key) });
  await request('/push/subscribe', 'POST', subscription.toJSON());
  return subscription;
}
export async function unsubscribeFromPush() {
  const registration = await navigator.serviceWorker.ready;
  const subscription = await registration.pushManager.getSubscription();
  if (subscription) {
    await request('/push/subscribe', 'DELETE');
    await subscription.unsubscribe();
  }
}
export function currentUser(): User {
  try { const user = localStorage.getItem('family-tasks-user'); if (user) return JSON.parse(user) as User; } catch { /* use demo user */ }
  return me;
}
export function familyMembers() { return family; }
