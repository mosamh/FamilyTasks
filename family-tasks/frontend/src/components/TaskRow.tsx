import { CalendarDays, Check, ChevronRight, Repeat2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { Task } from '../types';

type Props = { task: Task; onToggle: () => void; onOpen?: () => void };
export function TaskRow({ task, onToggle, onOpen }: Props) {
  const { t, i18n } = useTranslation();
  const due = task.due_at ? new Intl.DateTimeFormat(i18n.language, { month: 'short', day: 'numeric' }).format(new Date(task.due_at)) : null;
  return (
    <article className={`task-row group ${task.status === 'done' ? 'is-done' : ''}`}>
      <button className={`task-check ${task.status === 'done' ? 'checked' : ''}`} onClick={onToggle} aria-label={`${task.status === 'done' ? t('todo') : t('done')}: ${task.title}`}>
        {task.status === 'done' && <Check size={16} strokeWidth={3} />}
      </button>
      <button className="task-main" onClick={onOpen} aria-label={`${t('taskDetails')}: ${task.title}`}>
        <span className="task-title">{task.title}</span>
        <span className="task-meta">
          <span className="avatar avatar-xs" style={{ backgroundColor: task.assignee?.avatar_color || '#8192a5' }}>{task.assignee?.name.slice(0, 1) || 'A'}</span>
          <span>{task.assignee?.name || t('assignToAll')}</span>
          {due && <span className={`due-label ${task.is_overdue ? 'text-danger' : ''}`}><CalendarDays size={13} />{due}</span>}
          {task.recurrence_rule && <Repeat2 size={13} aria-label={t('repeat')} />}
        </span>
      </button>
      <span className={`priority-mark priority-${task.priority}`} title={`${t('priority')}: ${t(task.priority)}`} aria-label={`${t('priority')}: ${t(task.priority)}`} />
      {onOpen && <ChevronRight className="row-chevron" size={17} aria-hidden="true" />}
    </article>
  );
}
