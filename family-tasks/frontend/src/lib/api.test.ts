import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createTask, listTasks, setTaskStatus } from './api';
import type { TaskInput } from '../types';

describe('recurring task occurrences', () => {
  beforeEach(() => {
    const data: Record<string, string> = {};
    vi.stubGlobal('localStorage', {
      getItem: (key: string) => data[key] ?? null,
      setItem: (key: string, value: string) => { data[key] = value; },
      removeItem: (key: string) => { delete data[key]; },
      clear: () => { Object.keys(data).forEach(key => delete data[key]); }
    });
  });

  it('creates the next weekly occurrence on a selected weekday and rotates assignees', async () => {
    const input: TaskInput = {
      title: 'Water the garden',
      description: '',
      priority: 'medium',
      due_at: '2026-03-02T17:00:00.000Z',
      has_time: false,
      recurrence_rule: { freq: 'weekly', interval: 1, weekdays: [3], rotate_assignee_ids: ['user-sara', 'user-omar'] },
      reminder: 'none',
      assignee_id: 'user-sara'
    };
    const original = await createTask(input);
    await setTaskStatus(original.id, 'done');
    const next = (await listTasks()).find(task => task.id !== original.id && task.series_id === original.series_id);
    expect(next?.due_at).toBe('2026-03-04T17:00:00.000Z');
    expect(next?.assignee?.id).toBe('user-omar');
    expect(next?.status).toBe('todo');
  });
});
