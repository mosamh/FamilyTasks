import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import '../lib/i18n';
import { TaskRow } from './TaskRow';
import type { Task } from '../types';

const task: Task = { id: '1', title: 'Water the plants', description: '', status: 'todo', priority: 'high', due_at: null, has_time: false, assignee: { id: 'u1', name: 'Sara', avatar_color: '#8b75d7' }, creator_id: 'u1', recurrence_rule: null, is_overdue: false, comment_count: 0 };
describe('TaskRow', () => {
  it('shows task and assignee and toggles status', () => {
    const onToggle = vi.fn();
    render(<TaskRow task={task} onToggle={onToggle} />);
    expect(screen.getByText('Water the plants')).toBeInTheDocument();
    expect(screen.getByText('Sara')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Done: Water the plants/i }));
    expect(onToggle).toHaveBeenCalledOnce();
  });
  it('marks completed tasks visually', () => {
    render(<TaskRow task={{ ...task, status: 'done' }} onToggle={() => undefined} />);
    expect(screen.getByRole('button', { name: /To do: Water the plants/i })).toHaveClass('checked');
  });
});
