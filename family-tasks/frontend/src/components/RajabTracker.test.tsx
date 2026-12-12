import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import '../lib/i18n';
import type { RajabTrackerData } from '../lib/rajab';
import { RajabTracker } from './RajabTracker';

const api = vi.hoisted(() => ({
  get: vi.fn(),
  set: vi.fn(),
  user: { id: 'user-sara', name: 'Sara', avatar_color: '#8b75d7' }
}));

vi.mock('../lib/api', () => ({
  currentUser: () => api.user,
  getRajabTracker: () => api.get(),
  setRajabCheckin: (...args: unknown[]) => api.set(...args)
}));

describe('RajabTracker', () => {
  let data: RajabTrackerData;

  beforeEach(() => {
    data = {
      members: [
        { id: 'user-sara', name: 'Sara', avatar_color: '#8b75d7' },
        { id: 'user-omar', name: 'Omar', avatar_color: '#f08c59' }
      ],
      checkins: []
    };
    api.get.mockImplementation(async () => data);
    api.set.mockImplementation(async (day: string, habit: string, status: 'done' | 'skipped' | null) => {
      data.checkins = data.checkins.filter(item => !(item.user_id === api.user.id && item.day === day && item.habit === habit));
      if (status) data.checkins.push({ user_id: api.user.id, day, habit, status } as RajabTrackerData['checkins'][number]);
    });
  });

  it('lets a member mark and unmark a planned goal', async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={queryClient}><RajabTracker /></QueryClientProvider>);

    const doneButton = await screen.findByRole('button', { name: 'Done: Morning adhkar' });
    fireEvent.click(doneButton);
    await waitFor(() => expect(doneButton).toHaveAttribute('aria-pressed', 'true'));
    expect(api.set).toHaveBeenLastCalledWith(expect.any(String), 'morning_remembrance', 'done');

    fireEvent.click(doneButton);
    await waitFor(() => expect(doneButton).toHaveAttribute('aria-pressed', 'false'));
    expect(api.set).toHaveBeenLastCalledWith(expect.any(String), 'morning_remembrance', null);
    queryClient.clear();
  });
});
