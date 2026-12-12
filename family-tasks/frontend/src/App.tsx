import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Link, Navigate, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowRight, Bell, BookOpenCheck, CalendarDays, CalendarRange, Check, CheckCircle2, ChevronLeft,
  CircleHelp, ClipboardList, Download, Eye, EyeOff, Filter, Home, KeyRound, LockKeyhole, LogOut,
  Mail, Moon, Pencil, Plus, Search, Settings, ShieldCheck, Sparkles, Sun, Trash2, Users, X
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import i18n from './lib/i18n';
import {
  API_BASE, addComment, authenticate, currentUser, familyMembers, flushQueuedMutations, getComments,
  getFamily, getNotices, getQueueCount, joinOrCreateFamily, listTasks, markAllNoticesRead,
  setTaskStatus, createTask, updateTask, logout, subscribeToPush, unsubscribeFromPush, deleteTask,
  updateFamily, deleteFamily, updateProfile, changePassword, exportProfile, deleteProfile,
  ApiError
} from './lib/api';
import { EmptyState } from './components/EmptyState';
import { TaskFilters, type DueFilter } from './components/TaskFilters';
import { TaskForm } from './components/TaskForm';
import { TaskRow } from './components/TaskRow';
import { RajabTracker } from './components/RajabTracker';
import type { Notice, Status, Task, TaskInput } from './types';

const tabs = [
  { to: '/', key: 'today', icon: Home },
  { to: '/tasks', key: 'tasks', icon: ClipboardList },
  { to: '/rajab', key: 'rajabTab', icon: BookOpenCheck },
  { to: '/calendar', key: 'calendar', icon: CalendarDays },
  { to: '/family', key: 'family', icon: Users },
  { to: '/me', key: 'me', icon: Settings }
];
const queryDate = (date: string | null, days: number) => {
  if (!date) return false;
  const d = new Date(date); const now = new Date(); const end = new Date(now);
  end.setDate(now.getDate() + days); end.setHours(23, 59, 59, 999);
  return d.toDateString() === now.toDateString() || (days > 0 && d > now && d <= end);
};
function App() {
  return <Routes><Route path="/auth" element={<AuthPage />} /><Route path="/family/setup" element={<FamilySetup />} /><Route path="*" element={<Shell />} /></Routes>;
}
function Shell() {
  const { t } = useTranslation(); const location = useLocation(); const navigate = useNavigate();
  const queryClient = useQueryClient(); const user = currentUser();
  useEffect(() => {
    if (API_BASE === undefined) return;
    if (!localStorage.getItem('family-tasks-token') && location.pathname !== '/auth') navigate('/auth', { replace: true });
  }, [location.pathname, navigate]);
  const [adding, setAdding] = useState(false); const [filterOpen, setFilterOpen] = useState(false);
  const [editingTask, setEditingTask] = useState<Task | undefined>();
  const [dueFilter, setDueFilter] = useState<DueFilter>('any'); const [status, setStatus] = useState<Status | 'all'>('all');
  const [filterPriority, setFilterPriority] = useState<'all' | 'low' | 'medium' | 'high'>('all');
  const [filterAssignee, setFilterAssignee] = useState('all'); const [sortBy, setSortBy] = useState<'due' | 'priority' | 'created'>('due');
  const [view, setView] = useState<'my' | 'family'>('my'); const [search, setSearch] = useState('');
  const [snackbar, setSnackbar] = useState<{ message: string; undo?: () => void } | null>(null);
  const [online, setOnline] = useState(navigator.onLine); const [queueCount, setQueueCount] = useState(getQueueCount());
  const [installPrompt, setInstallPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [iosInstall, setIosInstall] = useState(false);
  const tasksQuery = useQuery({ queryKey: ['tasks'], queryFn: () => listTasks() });
  const tasks = Array.isArray(tasksQuery.data) ? tasksQuery.data : [];
  const members = familyMembers();
  const familyQuery = useQuery({ queryKey: ['family'], queryFn: getFamily });
  const noticesQuery = useQuery({ queryKey: ['notices'], queryFn: getNotices });
  const unreadCount = noticesQuery.data?.filter(item => !item.read).length || 0;
  const saveMutation = useMutation({
    mutationFn: (input: TaskInput) => createTask(input),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ['tasks'] }); setAdding(false); notify(t('taskSaved')); refreshQueue(); }
  });
  const updateMutation = useMutation({ mutationFn: ({ id, input }: { id: string; input: Partial<TaskInput> }) => updateTask(id, input), onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tasks'] }) });
  const statusMutation = useMutation({
    mutationFn: ({ id, status: next }: { id: string; status: Status }) => setTaskStatus(id, next),
    onSuccess: (changed, variables) => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
      notify(t(variables.status === 'done' ? 'taskCompleted' : 'taskSaved'), variables.status === 'done' ? () => statusMutation.mutate({ id: changed.id, status: 'todo' }) : undefined);
      refreshQueue();
    }
  });
  function notify(message: string, undo?: () => void) {
    setSnackbar({ message, undo }); window.setTimeout(() => setSnackbar(current => current?.message === message ? null : current), 5000);
  }
  function refreshQueue() { setQueueCount(getQueueCount()); }
  useEffect(() => {
    const onlineHandler = () => { setOnline(true); void flushQueuedMutations().finally(() => { refreshQueue(); queryClient.invalidateQueries({ queryKey: ['tasks'] }); queryClient.invalidateQueries({ queryKey: ['rajab'] }); }); };
    const offlineHandler = () => setOnline(false);
    const installHandler = (event: Event) => { event.preventDefault(); setInstallPrompt(event as BeforeInstallPromptEvent); };
    window.addEventListener('online', onlineHandler); window.addEventListener('offline', offlineHandler);
    window.addEventListener('beforeinstallprompt', installHandler);
    setIosInstall(/iphone|ipad|ipod/i.test(navigator.userAgent) && !window.matchMedia('(display-mode: standalone)').matches);
    document.documentElement.lang = i18n.language; document.documentElement.dir = i18n.language === 'ar' ? 'rtl' : 'ltr';
    document.documentElement.classList.toggle('dark', localStorage.getItem('family-tasks-theme') === 'dark');
    return () => { window.removeEventListener('online', onlineHandler); window.removeEventListener('offline', offlineHandler); window.removeEventListener('beforeinstallprompt', installHandler); };
  }, []);
  function toggleTheme() {
    const dark = !document.documentElement.classList.contains('dark');
    document.documentElement.classList.toggle('dark', dark); localStorage.setItem('family-tasks-theme', dark ? 'dark' : 'light');
  }
  async function changeLanguage(language: string) {
    await i18n.changeLanguage(language); localStorage.setItem('family-tasks-language', language);
    document.documentElement.lang = language; document.documentElement.dir = language === 'ar' ? 'rtl' : 'ltr';
  }
  async function installApp() {
    if (!installPrompt) return;
    await installPrompt.prompt(); setInstallPrompt(null);
  }
  const path = location.pathname;
  const nav = useMemo(() => tabs.map(tab => ({ ...tab, label: t(tab.key) })), [t, i18n.language]);
  function saveTask(input: TaskInput, task?: Task) {
    if (task) updateMutation.mutate({ id: task.id, input }); else saveMutation.mutate(input);
    if (task) { setAdding(false); notify(t('taskSaved')); }
  }
  function onToggle(task: Task) {
    const oldStatus = task.status;
    statusMutation.mutate({ id: task.id, status: oldStatus === 'done' ? 'todo' : 'done' });
  }
  const visibleTasks = tasks.filter(task => {
    if (status !== 'all' && task.status !== status) return false;
    if (search && !task.title.toLocaleLowerCase().includes(search.toLocaleLowerCase())) return false;
    if (dueFilter === 'overdue' && !task.is_overdue) return false;
    if (dueFilter === 'today' && !queryDate(task.due_at, 0)) return false;
    if (dueFilter === 'week' && !queryDate(task.due_at, 7)) return false;
    if (dueFilter === 'none' && task.due_at) return false;
    if (filterPriority !== 'all' && task.priority !== filterPriority) return false;
    if (filterAssignee !== 'all' && (task.assignee?.id || '') !== filterAssignee) return false;
    if (path === '/tasks' && view === 'my' && task.assignee?.id !== user.id) return false;
    return true;
  }).sort((a, b) => sortBy === 'priority'
    ? ({ high: 0, medium: 1, low: 2 }[a.priority] - { high: 0, medium: 1, low: 2 }[b.priority])
    : sortBy === 'due' ? (a.due_at ? new Date(a.due_at).getTime() : Number.MAX_SAFE_INTEGER) - (b.due_at ? new Date(b.due_at).getTime() : Number.MAX_SAFE_INTEGER) : 0);
  const completedToday = tasks.filter(task => task.status === 'done').length;
  const todayTasks = tasks.filter(task => task.status !== 'done');
  const overdueTasks = todayTasks.filter(task => task.is_overdue);
  const dueTodayTasks = todayTasks.filter(task => queryDate(task.due_at, 0) && !task.is_overdue);
  const noDateTasks = todayTasks.filter(task => !task.due_at);

  return (
    <div className="app-shell">
      {!online && <div className="offline-banner"><CircleHelp size={16} />{t('offline')}</div>}
      {online && queueCount > 0 && <div className="sync-banner">{t('syncing', { count: queueCount })}</div>}
      <header className="topbar">
        <div className="brand-lockup"><span className="brand-mark"><Check size={18} /></span><span>{t('appName')}</span></div>
        <div className="topbar-actions">
          <button className="icon-button notification-button" aria-label={t('notifications')} onClick={() => navigate('/notifications')}><Bell size={20} />{unreadCount > 0 && <span className="unread-dot" />}</button>
          <button className="avatar avatar-top" onClick={() => navigate('/me')} aria-label={t('profile')} style={{ backgroundColor: user.avatar_color }}>{user.name.slice(0, 1)}</button>
        </div>
      </header>
      <main className="content">
        <Routes>
          <Route path="/" element={<section className="page"><div className="page-heading"><div><p className="eyebrow">{new Intl.DateTimeFormat(i18n.language, { weekday: 'long', month: 'long', day: 'numeric' }).format(new Date())}</p><h1>{t('hello', { name: user.name })}</h1><p className="subheading">{t('todaySubtitle')}</p></div></div>
            <section className="progress-card"><div className="progress-text"><span>{t('progress')}</span><strong>{t('doneOf', { done: completedToday, total: tasks.length })}</strong></div><div className="progress-track"><span style={{ width: `${tasks.length ? Math.min(100, completedToday / tasks.length * 100) : 0}%` }} /></div><div className="progress-icon"><CheckCircle2 size={26} /></div></section>
            {tasksQuery.isLoading ? <SkeletonList /> : tasksQuery.isError ? <ErrorState onRetry={() => tasksQuery.refetch()} /> :
              <>{overdueTasks.length > 0 && <TaskSection title={t('overdue')} tasks={overdueTasks} onToggle={onToggle} onOpen={id => navigate(`/tasks/${id}`)} tone="danger" />}
                {dueTodayTasks.length > 0 && <TaskSection title={t('dueToday')} tasks={dueTodayTasks} onToggle={onToggle} onOpen={id => navigate(`/tasks/${id}`)} />}
                {noDateTasks.length > 0 && <TaskSection title={t('noDate')} tasks={noDateTasks} onToggle={onToggle} onOpen={id => navigate(`/tasks/${id}`)} />}
                {!overdueTasks.length && !dueTodayTasks.length && !noDateTasks.length && <EmptyState />}
              </>}
          </section>} />
          <Route path="/tasks" element={<section className="page"><div className="page-heading"><div><p className="eyebrow">{t('familyTasks')}</p><h1>{t('tasks')}</h1></div><button className="button button-outline filter-trigger" onClick={() => setFilterOpen(true)}><Filter size={17} />{t('filter')}</button></div>
            <div className="segmented"><button className={view === 'my' ? 'selected' : ''} onClick={() => setView('my')}>{t('myTasks')}</button><button className={view === 'family' ? 'selected' : ''} onClick={() => setView('family')}>{t('familyTasks')}</button></div>
            <div className="search-field"><Search size={18} /><input value={search} onChange={event => setSearch(event.target.value)} placeholder={t('searchTasks')} aria-label={t('searchTasks')} />{search && <button aria-label={t('clear')} onClick={() => setSearch('')}><X size={15} /></button>}</div>
            <div className="status-chips">{(['all', 'todo', 'in_progress', 'done'] as const).map(value => <button key={value} className={`chip ${status === value ? 'chip-active' : ''}`} onClick={() => setStatus(value)}>{t(value === 'in_progress' ? 'inProgress' : value)}</button>)}</div>
            {dueFilter !== 'any' && <button className="active-filter" onClick={() => setFilterOpen(true)}>{dueFilter === 'week' ? t('thisWeek') : t(dueFilter === 'today' ? 'dueToday' : dueFilter)}<X size={14} onClick={event => { event.stopPropagation(); setDueFilter('any'); }} /></button>}
            {tasksQuery.isLoading ? <SkeletonList /> : tasksQuery.isError ? <ErrorState onRetry={() => tasksQuery.refetch()} /> : visibleTasks.length ? <div className="task-list card">{visibleTasks.map(task => <TaskRow key={task.id} task={task} onToggle={() => onToggle(task)} onOpen={() => navigate(`/tasks/${task.id}`)} />)}</div> : <EmptyState />}
          </section>} />
          <Route path="/calendar" element={<CalendarPage tasks={tasks} onOpen={id => navigate(`/tasks/${id}`)} />} />
          <Route path="/rajab" element={<RajabTracker />} />
          <Route path="/tasks/:taskId" element={<TaskDetail tasks={tasks} onSetStatus={(task, nextStatus) => statusMutation.mutate({ id: task.id, status: nextStatus })} onEdit={task => { setEditingTask(task); setAdding(true); }} onDelete={async task => { if (window.confirm(t('deleteConfirm'))) { await deleteTask(task.id); await queryClient.invalidateQueries({ queryKey: ['tasks'] }); navigate('/tasks'); } }} />} />
          <Route path="/family" element={<FamilyPage family={familyQuery.data} onSetup={() => navigate('/family/setup')} onNotify={notify} />} />
          <Route path="/notifications" element={<NotificationsPage notices={noticesQuery.data || []} onRead={() => { void markAllNoticesRead().then(() => queryClient.invalidateQueries({ queryKey: ['notices'] })); }} />} />
          <Route path="/me" element={<ProfilePage onLanguage={changeLanguage} onTheme={toggleTheme} onInstall={installApp} canInstall={Boolean(installPrompt)} iosInstall={iosInstall} pushSupported={Boolean(import.meta.env.VITE_API_BASE_URL || import.meta.env.PROD) && 'PushManager' in window} onLogout={() => { void logout().finally(() => navigate('/auth')); }} />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      {path !== '/notifications' && path !== '/rajab' && <button className="fab" aria-label={t('addTask')} onClick={() => { setEditingTask(undefined); setAdding(true); }}><Plus size={24} /></button>}
      <nav className="bottom-tabs" aria-label={t('mainNavigation')}>
        {nav.map(({ to, icon: Icon, label }) => <Link key={to} to={to} className={`tab-link ${path === to || (to === '/tasks' && path.startsWith('/tasks/')) ? 'tab-active' : ''}`}><Icon size={20} strokeWidth={path === to ? 2.4 : 1.8} /><span>{label}</span></Link>)}
      </nav>
      {adding && <div className="sheet-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) setAdding(false); }}><section className="bottom-sheet" role="dialog" aria-modal="true" aria-labelledby="sheet-title"><div className="sheet-handle" /><div className="sheet-heading"><h2 id="sheet-title">{editingTask ? t('editTask') : t('addTask')}</h2><button className="icon-button" onClick={() => setAdding(false)} aria-label={t('cancel')}><X size={20} /></button></div><TaskForm members={members} task={editingTask} onSave={input => saveTask(input, editingTask)} onCancel={() => setAdding(false)} /></section></div>}
      {filterOpen && <div className="sheet-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) setFilterOpen(false); }}><section className="bottom-sheet compact-sheet" role="dialog" aria-modal="true" aria-labelledby="filter-title"><div className="sheet-handle" /><div className="sheet-heading"><h2 id="filter-title">{t('filters')}</h2><button className="icon-button" onClick={() => setFilterOpen(false)} aria-label={t('cancel')}><X size={20} /></button></div><p className="field-label">{t('due')}</p><TaskFilters due={dueFilter} onChange={setDueFilter} />
        <div className="filter-selects"><label className="field-label">{t('assignee')}<select value={filterAssignee} onChange={event => setFilterAssignee(event.target.value)}><option value="all">{t('allMembers')}</option>{members.map(member => <option key={member.id} value={member.id}>{member.name}</option>)}</select></label>
          <label className="field-label">{t('priority')}<select value={filterPriority} onChange={event => setFilterPriority(event.target.value as typeof filterPriority)}><option value="all">{t('allPriorities')}</option>{(['high', 'medium', 'low'] as const).map(value => <option key={value} value={value}>{t(value)}</option>)}</select></label>
          <label className="field-label">{t('sortBy')}<select value={sortBy} onChange={event => setSortBy(event.target.value as typeof sortBy)}><option value="due">{t('sortDue')}</option><option value="priority">{t('sortPriority')}</option><option value="created">{t('sortCreated')}</option></select></label></div>
        <div className="filter-actions"><button className="button button-ghost" onClick={() => { setDueFilter('any'); setFilterPriority('all'); setFilterAssignee('all'); setSortBy('due'); }}>{t('clear')}</button><button className="button button-primary" onClick={() => setFilterOpen(false)}>{t('tasks')}</button></div></section></div>}
      {online && queueCount > 0 && <button className="sr-only" onClick={() => { void flushQueuedMutations().then(() => { refreshQueue(); queryClient.invalidateQueries({ queryKey: ['tasks'] }); }); }}>{t('synced')}</button>}
      {snackbar && <div className="snackbar" role="status"><span>{snackbar.message}</span>{snackbar.undo && <button onClick={() => { snackbar.undo?.(); setSnackbar(null); }}>{t('undo')}</button>}</div>}
    </div>
  );
}

function TaskSection({ title, tasks, onToggle, onOpen, tone }: { title: string; tasks: Task[]; onToggle: (task: Task) => void; onOpen: (id: string) => void; tone?: 'danger' }) {
  return <section className="task-section"><div className="section-title"><h2>{title}</h2><span className={tone === 'danger' ? 'count-pill danger-pill' : 'count-pill'}>{tasks.length}</span></div><div className="task-list card">{tasks.map(task => <TaskRow key={task.id} task={task} onToggle={() => onToggle(task)} onOpen={() => onOpen(task.id)} />)}</div></section>;
}

function CalendarPage({ tasks, onOpen }: { tasks: Task[]; onOpen: (id: string) => void }) {
  const { t } = useTranslation();
  const [cursor, setCursor] = useState(() => { const date = new Date(); date.setDate(1); return date; });
  const year = cursor.getFullYear();
  const month = cursor.getMonth();
  const first = new Date(year, month, 1);
  const start = new Date(first);
  start.setDate(first.getDate() - first.getDay());
  const days = Array.from({ length: 42 }, (_, index) => {
    const date = new Date(start); date.setDate(start.getDate() + index); return date;
  });
  const monthLabel = new Intl.DateTimeFormat(i18n.language, { month: 'long', year: 'numeric' }).format(cursor);
  function move(monthOffset: number) {
    setCursor(new Date(year, month + monthOffset, 1));
  }
  return <section className="page"><div className="page-heading"><div><p className="eyebrow">{t('calendar')}</p><h1>{monthLabel}</h1></div><div className="calendar-nav"><button className="icon-button" onClick={() => move(-1)} aria-label={t('previousMonth')}><ChevronLeft size={20} /></button><button className="icon-button" onClick={() => setCursor(new Date(new Date().getFullYear(), new Date().getMonth(), 1))} aria-label={t('today')}><CalendarRange size={20} /></button><button className="icon-button calendar-next" onClick={() => move(1)} aria-label={t('nextMonth')}><ChevronLeft size={20} /></button></div></div>
    <div className="calendar-card card"><div className="calendar-weekdays">{[0, 1, 2, 3, 4, 5, 6].map(day => <span key={day}>{t(['sun','mon','tue','wed','thu','fri','sat'][day])}</span>)}</div><div className="calendar-grid">{days.map(date => {
      const dateKey = `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;
      const dayTasks = tasks.filter(task => task.due_at && new Date(task.due_at).getFullYear() === date.getFullYear() && new Date(task.due_at).getMonth() === date.getMonth() && new Date(task.due_at).getDate() === date.getDate());
      const outside = date.getMonth() !== month;
      const isToday = date.toDateString() === new Date().toDateString();
      return <button key={dateKey} className={`calendar-day ${outside ? 'outside' : ''} ${isToday ? 'today' : ''}`} onClick={() => dayTasks[0] && onOpen(dayTasks[0].id)}><span className="calendar-number">{date.getDate()}</span><span className="calendar-dots">{dayTasks.slice(0, 3).map(task => <i key={task.id} className={`priority-${task.priority}`} />)}{dayTasks.length > 3 && <small>+{dayTasks.length - 3}</small>}</span></button>;
    })}</div></div>
  </section>;
}

function SkeletonList() { const { t } = useTranslation(); return <div className="skeleton-list" aria-label={t('loadingTasks')}>{[1, 2, 3].map(key => <div className="skeleton-row" key={key}><i /><span /></div>)}</div>; }
function ErrorState({ onRetry }: { onRetry: () => void }) { const { t } = useTranslation(); return <div className="error-state"><p>{t('error')}</p><button className="button button-outline" onClick={onRetry}>{t('retry')}</button></div>; }

function TaskDetail({ tasks, onSetStatus, onEdit, onDelete }: { tasks: Task[]; onSetStatus: (task: Task, status: Status) => void; onEdit: (task: Task) => void; onDelete: (task: Task) => void }) {
  const { taskId } = useParams(); const { t } = useTranslation(); const navigate = useNavigate(); const user = currentUser();
  const task = tasks.find(item => item.id === taskId); const [comments, setComments] = useState<string[]>([]); const [comment, setComment] = useState('');
  useEffect(() => { if (taskId) void getComments(taskId).then(setComments); }, [taskId]);
  if (!task) return <section className="page"><button className="back-link" onClick={() => navigate('/tasks')}><ChevronLeft size={18} />{t('tasks')}</button><EmptyState /></section>;
  const activeTask = task;
  async function submitComment(event: FormEvent) { event.preventDefault(); if (!comment.trim()) return; const saved = await addComment(activeTask.id, comment.trim()); setComments(saved); setComment(''); }
  return <section className="page detail-page"><button className="back-link" onClick={() => navigate(-1)}><ChevronLeft size={18} />{t('tasks')}</button><div className="detail-title-row"><div><p className="eyebrow">{t('taskDetails')}</p><h1>{activeTask.title}</h1></div><div className="detail-actions"><button className="button button-outline" onClick={() => onEdit(activeTask)}>{t('editTask')}</button><button className="button button-danger" onClick={() => onDelete(activeTask)} aria-label={t('deleteTask')}><Trash2 size={16} />{t('deleteTask')}</button></div></div>
    <div className="detail-card card"><div className="detail-status"><span className={`status-dot status-${activeTask.status}`} /><span>{t(activeTask.status === 'in_progress' ? 'inProgress' : activeTask.status)}</span><div className="detail-status-actions">{(['todo', 'in_progress', 'done'] as const).map(value => <button key={value} className={`status-choice ${activeTask.status === value ? 'selected' : ''}`} onClick={() => onSetStatus(activeTask, value)}>{t(value === 'in_progress' ? 'inProgress' : value)}</button>)}</div></div>
      <DetailItem label={t('assignee')}><span className="avatar avatar-xs" style={{ backgroundColor: activeTask.assignee?.avatar_color || '#8192a5' }}>{activeTask.assignee?.name[0] || 'A'}</span>{activeTask.assignee?.name || t('assignToAll')}</DetailItem>
      <DetailItem label={t('dueDate')}><CalendarDays size={16} />{activeTask.due_at ? new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium' }).format(new Date(activeTask.due_at)) : t('noDate')}</DetailItem>
      <DetailItem label={t('priority')}><span className={`priority-mark priority-${activeTask.priority}`} />{t(activeTask.priority)}</DetailItem>
      {activeTask.recurrence_rule && <DetailItem label={t('repeat')}><span>{t(activeTask.recurrence_rule.freq)}</span></DetailItem>}
      {activeTask.description && <p className="detail-description">{activeTask.description}</p>}
      <p className="created-line">{t('createdBy', { name: user.name })}</p>
    </div>
    <section className="comments-section"><div className="section-title"><h2>{t('comments')}</h2><span className="count-pill">{comments.length}</span></div><div className="comment-list">{comments.map((item, index) => <div className="comment-card" key={`${index}-${item}`}><span className="avatar avatar-xs" style={{ backgroundColor: index % 2 ? '#f08c59' : '#8b75d7' }}>{index % 2 ? 'O' : 'S'}</span><div><strong>{index % 2 ? 'Omar' : 'Sara'}</strong><p>{item}</p></div></div>)}</div>
      <form className="comment-form" onSubmit={event => void submitComment(event)}><input value={comment} onChange={event => setComment(event.target.value)} placeholder={t('writeComment')} aria-label={t('writeComment')} /><button className="button button-primary" type="submit">{t('send')}</button></form>
    </section>
  </section>;
}
function DetailItem({ label, children }: { label: string; children: React.ReactNode }) { return <div className="detail-item"><span>{label}</span><strong>{children}</strong></div>; }

function FamilyPage({ family, onSetup, onNotify }: { family?: { name: string; members: { id: string; name: string; role: string; avatar_color: string }[]; invite_code: string }; onSetup: () => void; onNotify: (message: string) => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(family?.name || '');
  useEffect(() => { if (family) setName(family.name); }, [family?.name]);
  async function saveName(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) return;
    await updateFamily(name.trim());
    await queryClient.invalidateQueries({ queryKey: ['family'] });
    setEditing(false);
    onNotify(t('familyUpdated'));
  }
  if (!family) return <section className="page"><h1>{t('family')}</h1><EmptyState /><button className="button button-primary" onClick={onSetup}>{t('createFamily')}</button></section>;
  return <section className="page"><div className="page-heading"><div><p className="eyebrow">{family.name}</p><h1>{t('family')}</h1></div><div className="detail-actions">{family.invite_code && <><button className="icon-button" onClick={() => setEditing(true)} aria-label={t('editFamily')}><Pencil size={19} /></button><button className="icon-button danger-icon" onClick={async () => { if (!window.confirm(t('deleteFamilyConfirm'))) return; try { await deleteFamily(); await queryClient.invalidateQueries({ queryKey: ['family'] }); window.location.href = '/family/setup'; } catch { onNotify(t('deleteFamilyHint')); } }} aria-label={t('deleteFamily')}><Trash2 size={19} /></button></>}<button className="icon-button" onClick={onSetup} aria-label={t('joinFamily')}><Plus size={21} /></button></div></div>
    {editing && <form className="family-edit-card card" onSubmit={event => void saveName(event)}><label className="field-label" htmlFor="family-name">{t('familyName')}<input id="family-name" value={name} onChange={event => setName(event.target.value)} maxLength={120} required /></label><div className="form-actions"><button type="button" className="button button-ghost" onClick={() => setEditing(false)}>{t('cancel')}</button><button type="submit" className="button button-primary">{t('save')}</button></div></form>}
    <div className="invite-card"><div className="invite-icon"><Users size={20} /></div><div><span>{t('inviteCode')}</span><strong>{family.invite_code}</strong></div><button className="button button-light" onClick={() => { void navigator.clipboard?.writeText(family.invite_code); onNotify(t('copied')); }}>{t('copyCode')}</button></div>
    <div className="section-title"><h2>{t('members')}</h2><span className="count-pill">{family.members.length}</span></div><div className="member-list card">{family.members.map(member => <div className="member-row" key={member.id}><span className="avatar" style={{ backgroundColor: member.avatar_color }}>{member.name[0]}</span><div><strong>{member.name}</strong><span>{t(member.role)}</span></div><span className={`role-badge role-${member.role}`}>{t(member.role)}</span></div>)}</div>
  </section>;
}

function NotificationsPage({ notices, onRead }: { notices: Notice[]; onRead: () => void }) {
  const { t } = useTranslation(); const navigate = useNavigate();
  return <section className="page"><div className="page-heading"><div><p className="eyebrow">{t('inbox')}</p><h1>{t('notifications')}</h1></div>{notices.some(notice => !notice.read) && <button className="button button-ghost mark-read" onClick={onRead}>{t('markAllRead')}</button>}</div>
    {notices.length ? <div className="notice-list card">{notices.map(notice => <button className={`notice-row ${notice.read ? '' : 'notice-unread'}`} key={notice.id} onClick={() => navigate('/tasks')}><span className="notice-icon"><Bell size={17} /></span><span><strong>{notice.title}</strong><span>{notice.body}</span><small>{new Intl.DateTimeFormat(i18n.language, { hour: 'numeric', minute: '2-digit' }).format(new Date(notice.created_at))}</small></span>{!notice.read && <i />}</button>)}</div> : <EmptyState />}
  </section>;
}

function ProfilePage({ onLanguage, onTheme, onInstall, canInstall, iosInstall, pushSupported, onLogout }: { onLanguage: (language: string) => void; onTheme: () => void; onInstall: () => void; canInstall: boolean; iosInstall: boolean; pushSupported: boolean; onLogout: () => void }) {
  const { t } = useTranslation(); const user = currentUser(); const [language, setLanguage] = useState(i18n.language);
  const [pushEnabled, setPushEnabled] = useState(Boolean(localStorage.getItem('family-tasks-push-enabled')));
  const [pushError, setPushError] = useState('');
  const [editingProfile, setEditingProfile] = useState(false);
  const [name, setName] = useState(user.name);
  const [passwordOpen, setPasswordOpen] = useState(false);
  const [passwordMessage, setPasswordMessage] = useState('');
  async function togglePush() {
    setPushError('');
    try {
      if (pushEnabled) await unsubscribeFromPush(); else await subscribeToPush();
      const enabled = !pushEnabled; setPushEnabled(enabled);
      if (enabled) localStorage.setItem('family-tasks-push-enabled', 'true'); else localStorage.removeItem('family-tasks-push-enabled');
    } catch { setPushError(t('pushError')); }
  }
  return <section className="page"><div className="page-heading"><div><p className="eyebrow">{t('profile')}</p><h1>{t('settings')}</h1></div></div>
    <div className="profile-card card"><span className="avatar avatar-large" style={{ backgroundColor: user.avatar_color }}>{user.name[0]}</span><div><strong>{user.name}</strong><span>{user.email}</span><small>{t(user.role)}</small></div><button className="icon-button profile-edit" onClick={() => setEditingProfile(true)} aria-label={t('editProfile')}><Pencil size={18} /></button></div>
    {editingProfile && <form className="profile-edit-card card" onSubmit={async event => { event.preventDefault(); if (!name.trim()) return; await updateProfile({ name: name.trim() }); setEditingProfile(false); window.location.reload(); }}><label className="field-label" htmlFor="profile-name">{t('name')}<input id="profile-name" value={name} onChange={event => setName(event.target.value)} required maxLength={120} /></label><div className="form-actions"><button type="button" className="button button-ghost" onClick={() => setEditingProfile(false)}>{t('cancel')}</button><button type="submit" className="button button-primary">{t('save')}</button></div></form>}
    <div className="settings-card card"><div className="setting-row"><div><strong>{t('language')}</strong><span>{t('english')} / العربية</span></div><select aria-label={t('language')} value={language} onChange={event => { setLanguage(event.target.value); void onLanguage(event.target.value); }}><option value="en">{t('english')}</option><option value="ar">{t('arabic')}</option></select></div>
      <button className="setting-row" onClick={onTheme}><div><strong>{t('theme')}</strong><span>{t('light')} / {t('dark')}</span></div>{document.documentElement.classList.contains('dark') ? <Moon size={20} /> : <Sun size={20} />}</button>
      {pushSupported && <button className="setting-row" onClick={() => void togglePush()}><div><strong>{t('pushNotifications')}</strong><span>{pushEnabled ? t('enabled') : t('disabled')}</span></div><span className={`push-switch ${pushEnabled ? 'switch-on' : ''}`} aria-hidden="true" /></button>}
      <button className="setting-row" onClick={() => setPasswordOpen(value => !value)}><div><strong>{t('changePassword')}</strong><span>{t('changePasswordHint')}</span></div><KeyRound size={20} /></button>
      <button className="setting-row" onClick={async () => { const data = await exportProfile(); const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }); const url = URL.createObjectURL(blob); const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'family-tasks-export.json'; anchor.click(); URL.revokeObjectURL(url); }}><div><strong>{t('exportData')}</strong><span>{t('exportDataHint')}</span></div><Download size={20} /></button>
      <button className="setting-row danger-setting" onClick={async () => { if (window.confirm(t('deleteAccountConfirm'))) { await deleteProfile(); onLogout(); } }}><div><strong>{t('deleteAccount')}</strong><span>{t('deleteAccountHint')}</span></div><Trash2 size={20} /></button>
    </div>
    {passwordOpen && <form className="profile-edit-card card" onSubmit={async event => { event.preventDefault(); const form = new FormData(event.currentTarget); const current = String(form.get('current')); const next = String(form.get('new')); try { await changePassword(current, next); setPasswordMessage(t('passwordChanged')); setPasswordOpen(false); } catch { setPasswordMessage(t('error')); } }}><label className="field-label" htmlFor="current-password">{t('currentPassword')}<input id="current-password" name="current" type="password" minLength={8} required /></label><label className="field-label" htmlFor="new-password">{t('newPassword')}<input id="new-password" name="new" type="password" minLength={8} required /></label><div className="form-actions"><button type="button" className="button button-ghost" onClick={() => setPasswordOpen(false)}>{t('cancel')}</button><button type="submit" className="button button-primary">{t('save')}</button></div></form>}
    {passwordMessage && <p className="profile-message" role="status">{passwordMessage}</p>}
    {pushError && <p className="field-error" role="alert">{pushError}</p>}
    {(canInstall || iosInstall) && <div className="install-card"><div className="install-icon"><Plus size={20} /></div><div><strong>{t('installApp')}</strong><span>{iosInstall ? t('iosInstallHint') : t('installHint')}</span></div>{canInstall && <button className="button button-primary" onClick={onInstall}>{t('installApp')}</button>}</div>}
    <button className="logout-button" onClick={onLogout}><LogOut size={18} />{t('logout')}</button>
  </section>;
}

function AuthPage() {
  const { t } = useTranslation(); const navigate = useNavigate();
  const [register, setRegister] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setError('');
    setBusy(true);
    const form = new FormData(event.currentTarget);
    const email = String(form.get('email')).trim().toLowerCase();
    const password = String(form.get('password'));
    const body: Record<string, string> = { email, password };
    if (register) body.name = String(form.get('name')).trim();
    try {
      await authenticate(register ? '/auth/register' : '/auth/login', body);
      navigate(register ? '/family/setup' : '/');
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 409) setError(t('emailAlreadyRegistered'));
      else if (reason instanceof ApiError && reason.status === 401) setError(t('invalidCredentials'));
      else if (reason instanceof ApiError && reason.status === 429) setError(t('tooManyAttempts'));
      else if (reason instanceof ApiError && reason.status === 422) setError(t('checkInputs'));
      else setError(t('error'));
    } finally {
      setBusy(false);
    }
  }
  return <main className="auth-page auth-page--polished">
    <header className="auth-brand"><span className="brand-mark"><Check size={18} /></span><span>{t('appName')}</span><span className="auth-brand-caption">{t('authBrandCaption')}</span></header>
    <div className="auth-layout">
      <aside className="auth-promo">
        <div className="auth-promo-orb auth-promo-orb-one" /><div className="auth-promo-orb auth-promo-orb-two" />
        <span className="auth-promo-eyebrow"><Sparkles size={15} />{t('authKicker')}</span>
        <h1>{t('authPromoTitle')}</h1><p>{t('authPromoBody')}</p>
        <div className="auth-promo-visual"><div className="auth-visual-card"><span className="auth-visual-icon"><Home size={24} /></span><div><strong>{t('authVisualTitle')}</strong><span>{t('authVisualSubtitle')}</span></div><span className="auth-visual-check"><Check size={16} /></span></div><div className="auth-visual-spark"><Sparkles size={20} /></div></div>
        <div className="auth-trust"><ShieldCheck size={17} />{t('authPrivacyNote')}</div>
      </aside>
      <section className="auth-card auth-card--polished">
        <div className="auth-mobile-mark"><span className="brand-mark"><Check size={18} /></span>{t('appName')}</div>
        <span className="auth-form-eyebrow">{register ? t('authCreateEyebrow') : t('authLoginEyebrow')}</span>
        <h2>{register ? t('authCreateTitle') : t('authLoginTitle')}</h2>
        <p className="auth-subtitle">{register ? t('authCreateSubtitle') : t('authLoginSubtitle')}</p>
        <form onSubmit={event => void submit(event)}>
          {register && <label className="field-label auth-field" htmlFor="auth-name"><span>{t('name')}</span><div className="auth-input-wrap"><Users size={18} /><input id="auth-name" name="name" autoComplete="name" placeholder={t('authNamePlaceholder')} required maxLength={100} /></div></label>}
          <label className="field-label auth-field" htmlFor="auth-email"><span>{t('email')}</span><div className="auth-input-wrap"><Mail size={18} /><input id="auth-email" name="email" type="email" autoComplete="email" placeholder="name@example.com" required /></div></label>
          <label className="field-label auth-field" htmlFor="auth-password"><span>{t('password')}</span><div className="auth-input-wrap"><LockKeyhole size={18} /><input id="auth-password" name="password" type={showPassword ? 'text' : 'password'} autoComplete={register ? 'new-password' : 'current-password'} placeholder={t('authPasswordPlaceholder')} minLength={8} required /><button className="password-visibility" type="button" onClick={() => setShowPassword(!showPassword)} aria-label={showPassword ? t('hidePassword') : t('showPassword')}>{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button></div></label>
          {register && <p className="auth-password-hint">{t('passwordHint')}</p>}
          {error && <span role="alert" className="field-error auth-error">{error}</span>}
          <button className="button button-primary full-button auth-submit" disabled={busy}>{busy ? t('pleaseWait') : register ? t('register') : t('login')}<ArrowRight size={17} /></button>
        </form>
        <div className="auth-switch">{register ? t('authHaveAccount') : t('authNeedAccount')}<button type="button" onClick={() => { setRegister(!register); setError(''); setShowPassword(false); }}>{register ? t('login') : t('register')}</button></div>
        <div className="auth-separator"><span>{t('authOr')}</span></div>
        <Link className="auth-family-link" to="/family/setup"><Users size={17} />{t('joinFamily')}<ChevronLeft className="auth-link-chevron" size={16} /></Link>
        <div className="auth-card-footer"><span><ShieldCheck size={15} />{t('authSecureNote')}</span><LanguageSwitch /></div>
      </section>
    </div>
  </main>;
}
function LanguageSwitch() {
  const { t } = useTranslation();
  return <div className="language-switch" aria-label={t('language')}><button className={i18n.language === 'en' ? 'selected' : ''} onClick={() => { void i18n.changeLanguage('en'); localStorage.setItem('family-tasks-language', 'en'); document.documentElement.lang = 'en'; document.documentElement.dir = 'ltr'; }}>EN</button><button className={i18n.language === 'ar' ? 'selected' : ''} onClick={() => { void i18n.changeLanguage('ar'); localStorage.setItem('family-tasks-language', 'ar'); document.documentElement.lang = 'ar'; document.documentElement.dir = 'rtl'; }}>ع</button></div>;
}
function FamilySetup() {
  const { t } = useTranslation(); const navigate = useNavigate(); const [join, setJoin] = useState(false); const [error, setError] = useState('');
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const data = new FormData(event.currentTarget); const value = String(data.get(join ? 'code' : 'family'));
    if (join && value.length !== 6) { setError(t('joinCode')); return; }
    try { await joinOrCreateFamily(value, join ? value.toUpperCase() : undefined); navigate('/'); } catch { setError(t('error')); }
  }
  return <main className="auth-page"><div className="auth-brand"><span className="brand-mark"><Check size={18} /></span>{t('appName')}</div><section className="auth-card setup-card"><button className="back-link" onClick={() => navigate('/auth')}><ChevronLeft size={18} />{t('login')}</button><div className="auth-illustration small-illustration"><Users size={32} /></div><h1>{join ? t('joinFamily') : t('createFamily')}</h1><p className="subheading">{t('setupSubtitle')}</p>
    <div className="setup-choice"><button className={!join ? 'selected' : ''} onClick={() => { setJoin(false); setError(''); }}>{t('createFamily')}</button><button className={join ? 'selected' : ''} onClick={() => { setJoin(true); setError(''); }}>{t('joinFamily')}</button></div>
    <form onSubmit={event => void submit(event)}><label className="field-label" htmlFor="family-input">{join ? t('joinCode') : t('familyName')}<input id="family-input" name={join ? 'code' : 'family'} required maxLength={join ? 6 : 80} autoCapitalize={join ? 'characters' : 'sentences'} /></label>{error && <span role="alert" className="field-error">{error}</span>}<button className="button button-primary full-button">{join ? t('join') : t('create')}</button></form>
  </section></main>;
}

interface BeforeInstallPromptEvent extends Event { prompt: () => Promise<void>; userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }> }
export default App;
