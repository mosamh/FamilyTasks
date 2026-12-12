import { describe, expect, it } from 'vitest';
import { rajabDays, summarizeRajab } from './rajab';

describe('Rajab plan', () => {
  it('matches the 30-day calendar and 223 planned check-ins', () => {
    expect(rajabDays).toHaveLength(30);
    expect(rajabDays[0]).toMatchObject({ date: '2026-12-10', day: 1, weekday: 4 });
    expect(rajabDays[29]).toMatchObject({ date: '2027-01-08', day: 30, weekday: 5, salawatGoal: 300 });
    expect(rajabDays.reduce((count, day) => count + day.habits.length, 0)).toBe(223);
    expect(rajabDays[0].habits).toContain('weekly_lesson');
    expect(rajabDays[0].habits).not.toContain('fasting');
    expect(rajabDays[4].habits).toContain('fasting');
  });

  it('removes skipped items from the completion denominator', () => {
    const result = summarizeRajab([
      { user_id: 'member-1', day: '2026-12-10', habit: 'morning_remembrance', status: 'done' },
      { user_id: 'member-1', day: '2026-12-10', habit: 'evening_remembrance', status: 'skipped' }
    ], 'member-1');
    expect(result).toMatchObject({ planned: 223, done: 1, skipped: 1, remaining: 221, percentage: 0 });
  });
});
