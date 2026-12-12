export const RAJAB_START = '2026-12-10';
export const RAJAB_END = '2027-01-08';

export const habits = [
  { id: 'morning_remembrance', label: 'rajabMorning', daily: true },
  { id: 'evening_remembrance', label: 'rajabEvening', daily: true },
  { id: 'quran', label: 'rajabQuran', daily: true },
  { id: 'salawat', label: 'rajabSalawat', daily: true },
  { id: 'istighfar', label: 'rajabIstighfar', daily: true },
  { id: 'qiyam', label: 'rajabQiyam', daily: true },
  { id: 'dua', label: 'rajabDua', daily: true },
  { id: 'fasting', label: 'rajabFasting', daily: false },
  { id: 'weekly_lesson', label: 'rajabLesson', daily: false }
] as const;

export type RajabHabit = typeof habits[number]['id'];
export type CheckinStatus = 'done' | 'skipped';
export type RajabCheckin = { user_id: string; day: string; habit: RajabHabit; status: CheckinStatus };
export type RajabMember = { id: string; name: string; avatar_color: string };
export type RajabTrackerData = { members: RajabMember[]; checkins: RajabCheckin[] };
export type RajabDay = { date: string; day: number; weekday: number; juz: number; salawatGoal: number; habits: RajabHabit[] };

const dateFromDay = (day: number) => {
  const date = new Date(`${RAJAB_START}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + day);
  return date.toISOString().slice(0, 10);
};

export const rajabDays: RajabDay[] = Array.from({ length: 30 }, (_, index) => {
  const day = index + 1;
  const date = dateFromDay(index);
  const weekday = new Date(`${date}T12:00:00Z`).getUTCDay();
  const plan: RajabHabit[] = habits.filter(habit => habit.daily).map(habit => habit.id);
  if (date >= '2026-12-14' && (weekday === 1 || weekday === 4)) plan.push('fasting');
  if (weekday === 4) plan.push('weekly_lesson');
  return { date, day, weekday, juz: day, salawatGoal: weekday === 5 ? 300 : 100, habits: plan };
});

export function summarizeRajab(checkins: RajabCheckin[], userId: string) {
  let planned = 0;
  let done = 0;
  let skipped = 0;
  for (const day of rajabDays) {
    for (const habit of day.habits) {
      planned += 1;
      const state = checkins.find(item => item.user_id === userId && item.day === day.date && item.habit === habit)?.status;
      if (state === 'done') done += 1;
      if (state === 'skipped') skipped += 1;
    }
  }
  const denominator = planned - skipped;
  return { planned, done, skipped, remaining: denominator - done, percentage: denominator ? Math.round(done / denominator * 100) : 0 };
}

export function rajabDateIsValid(day: string, habit: RajabHabit) {
  const plan = rajabDays.find(item => item.date === day);
  return Boolean(plan?.habits.includes(habit));
}
