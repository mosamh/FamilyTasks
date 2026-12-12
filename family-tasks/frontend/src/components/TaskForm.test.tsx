import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import '../lib/i18n';
import { TaskForm } from './TaskForm';
import type { User } from '../types';
const members: User[] = [{ id: 'u1', name: 'Sara', email: 'sara@example.com', role: 'admin', avatar_color: '#888' }];
afterEach(cleanup);

describe('TaskForm', () => {
  it('submits a family-wide assignee', () => {
    const onSave = vi.fn();
    render(<TaskForm members={members} onSave={onSave} onCancel={() => undefined} />);
    fireEvent.change(screen.getByLabelText('What needs to be done?'), { target: { value: 'Family chore' } });
    fireEvent.change(screen.getByLabelText('Assigned to'), { target: { value: 'all' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save task' }));
    expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ title: 'Family chore', assignee_id: null }));
  });
  it('validates a required title and submits a valid task', () => {
    const onSave = vi.fn();
    render(<TaskForm members={members} onSave={onSave} onCancel={() => undefined} />);
    fireEvent.click(screen.getByRole('button', { name: 'Save task' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Please enter a task title.');
    fireEvent.change(screen.getByLabelText('What needs to be done?'), { target: { value: 'Tidy up' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save task' }));
    expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ title: 'Tidy up', assignee_id: 'u1', priority: 'medium' }));
  });
});
