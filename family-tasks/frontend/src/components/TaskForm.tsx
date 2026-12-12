import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import type { Recurrence, Task, TaskInput, User } from '../types';

type Props = { members: User[]; task?: Task; onSave: (input: TaskInput) => void; onCancel: () => void };
export function TaskForm({ members, task, onSave, onCancel }: Props) {
  const { t } = useTranslation();
  const [title, setTitle] = useState(task?.title || '');
  const [description, setDescription] = useState(task?.description || '');
  const currentUserId = typeof localStorage !== 'undefined'
    ? (() => { try { return (JSON.parse(localStorage.getItem('family-tasks-user') || '{}') as { id?: string }).id || members[0]?.id || ''; } catch { return members[0]?.id || ''; } })()
    : members[0]?.id || '';
  const [assignee, setAssignee] = useState(task?.assignee?.id || 'me');
  const [priority, setPriority] = useState<TaskInput['priority']>(task?.priority || 'medium');
  const [reminder, setReminder] = useState<TaskInput['reminder']>(task?.reminder || 'none');
  const [due, setDue] = useState(task?.due_at ? new Date(task.due_at).toISOString().slice(0, 10) : '');
  const [dueTime, setDueTime] = useState(task?.has_time && task.due_at ? new Date(task.due_at).toISOString().slice(11, 16) : '');
  const [recurrence, setRecurrence] = useState<Recurrence>(task?.recurrence_rule || null);
  const [interval, setInterval] = useState(task?.recurrence_rule?.interval || 2);
  const [weekdays, setWeekdays] = useState<number[]>(task?.recurrence_rule?.weekdays || []);
  const [rotation, setRotation] = useState<string[]>(task?.recurrence_rule?.rotate_assignee_ids || []);
  const [error, setError] = useState('');
  function submit(event: FormEvent) {
    event.preventDefault();
    if (!title.trim()) { setError(t('requiredTitle')); return; }
    const recurrenceRule = recurrence ? { ...recurrence, ...(recurrence.freq === 'custom' ? { interval } : {}), ...(recurrence.freq === 'weekly' ? { weekdays: weekdays.length ? weekdays : [new Date().getDay()] } : {}), ...(rotation.length ? { rotate_assignee_ids: rotation } : {}) } : null;
    onSave({ title: title.trim(), description: description.trim(), priority, due_at: due ? new Date(`${due}T${dueTime || '23:59'}:00`).toISOString() : null, has_time: Boolean(dueTime), recurrence_rule: recurrenceRule, reminder, assignee_id: assignee === 'all' ? null : assignee === 'me' ? currentUserId : assignee });
  }
  return (
    <form className="task-form" onSubmit={submit}>
      <label className="field-label" htmlFor="task-title">{t('taskTitle')}</label>
      <input id="task-title" autoFocus maxLength={120} value={title} onChange={event => { setTitle(event.target.value); setError(''); }} placeholder={t('taskTitle')} />
      {error && <span className="field-error" role="alert">{error}</span>}
      <label className="field-label" htmlFor="task-assignee">{t('assignee')}</label>
      <select id="task-assignee" value={assignee} onChange={event => setAssignee(event.target.value)}>
        <option value="me">{t('assignToMe')}</option>
        <option value="all">{t('assignToAll')}</option>
        {members.map(member => <option key={member.id} value={member.id}>{member.name}</option>)}
      </select>
      <div className="form-grid">
        <div><label className="field-label" htmlFor="task-due">{t('dueDate')}</label><input id="task-due" type="date" value={due} onChange={event => setDue(event.target.value)} /></div>
        <div><label className="field-label" htmlFor="task-priority">{t('priority')}</label><select id="task-priority" value={priority} onChange={event => setPriority(event.target.value as TaskInput['priority'])}>{(['low', 'medium', 'high'] as const).map(value => <option key={value} value={value}>{t(value)}</option>)}</select></div>
      </div>
      {due && <label className="field-label" htmlFor="task-time">{t('dueTime')}<input id="task-time" type="time" value={dueTime} onChange={event => setDueTime(event.target.value)} /></label>}
      <label className="field-label" htmlFor="task-repeat">{t('repeat')}</label>
      <select id="task-repeat" value={recurrence?.freq || ''} onChange={event => setRecurrence(event.target.value ? { freq: event.target.value as NonNullable<Recurrence>['freq'], interval: 1 } : null)}>
        <option value="">{t('never')}</option><option value="daily">{t('daily')}</option><option value="weekly">{t('weekly')}</option><option value="monthly">{t('monthly')}</option><option value="custom">{t('customInterval')}</option>
      </select>
      {recurrence?.freq === 'custom' && <label className="field-label" htmlFor="repeat-interval">{t('everyDays')}<input id="repeat-interval" type="number" min={1} max={365} value={interval} onChange={event => setInterval(Math.max(1, Number(event.target.value)))} /></label>}
      {recurrence?.freq === 'weekly' && <div><span className="field-label">{t('repeatOn')}</span><div className="weekday-picker">{['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'].map((day, index) => <button type="button" key={day} aria-pressed={weekdays.includes(index)} className={`weekday-chip ${weekdays.includes(index) ? 'selected' : ''}`} onClick={() => setWeekdays(values => values.includes(index) ? values.filter(value => value !== index) : [...values, index])}>{t(day)}</button>)}</div></div>}
      {recurrence && members.length > 1 && <fieldset className="rotation-picker"><legend>{t('rotateAssignee')}</legend>{members.map(member => <label key={member.id}><input type="checkbox" checked={rotation.includes(member.id)} onChange={event => setRotation(values => event.target.checked ? [...values, member.id] : values.filter(value => value !== member.id))} />{member.name}</label>)}</fieldset>}
      <label className="field-label" htmlFor="task-reminder">{t('remindMe')}</label>
      <select id="task-reminder" value={reminder} onChange={event => setReminder(event.target.value as TaskInput['reminder'])}><option value="none">{t('never')}</option><option value="at_due">{t('atDueTime')}</option><option value="15m">{t('15minutes')}</option><option value="1h">{t('1hour')}</option><option value="1d">{t('1day')}</option></select>
      <label className="field-label" htmlFor="task-description">{t('description')}</label>
      <textarea id="task-description" maxLength={2000} rows={3} value={description} onChange={event => setDescription(event.target.value)} placeholder={t('description')} />
      <div className="form-actions"><button type="button" className="button button-ghost" onClick={onCancel}>{t('cancel')}</button><button type="submit" className="button button-primary">{t('saveTask')}</button></div>
    </form>
  );
}
