import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarDays, Check, ChevronLeft, ChevronRight, CircleHelp, SkipForward } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { currentUser, getRajabTracker, setRajabCheckin } from '../lib/api';
import { habits, rajabDays, summarizeRajab, type CheckinStatus, type RajabHabit, type RajabTrackerData } from '../lib/rajab';

function currentPlanDate() {
  const now = new Date();
  const date = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
  return rajabDays.some(day => day.date === date) ? date : rajabDays[0].date;
}

function replaceCheckin(data: RajabTrackerData, userId: string, day: string, habit: RajabHabit, status: CheckinStatus | null) {
  const checkins = data.checkins.filter(item => !(item.user_id === userId && item.day === day && item.habit === habit));
  if (status) checkins.push({ user_id: userId, day, habit, status });
  return { ...data, checkins };
}

export function RajabTracker() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const user = currentUser();
  const [selectedDate, setSelectedDate] = useState(currentPlanDate);
  const [selectedMemberId, setSelectedMemberId] = useState(user.id);
  const trackerQuery = useQuery({ queryKey: ['rajab'], queryFn: getRajabTracker });
  const checkinMutation = useMutation({
    mutationFn: ({ day, habit, status }: { day: string; habit: RajabHabit; status: CheckinStatus | null }) => setRajabCheckin(day, habit, status),
    onMutate: async change => {
      await queryClient.cancelQueries({ queryKey: ['rajab'] });
      const previous = queryClient.getQueryData<RajabTrackerData>(['rajab']);
      if (previous) queryClient.setQueryData(['rajab'], replaceCheckin(previous, user.id, change.day, change.habit, change.status));
      return { previous };
    },
    onError: (_error, _change, context) => {
      if (context?.previous) queryClient.setQueryData(['rajab'], context.previous);
    },
    onSettled: () => { void queryClient.invalidateQueries({ queryKey: ['rajab'] }); }
  });

  if (trackerQuery.isLoading) return <section className="page"><div className="skeleton-list" aria-label={t('loadingTasks')}><div className="skeleton-row"><i /><span /></div><div className="skeleton-row"><i /><span /></div></div></section>;
  if (trackerQuery.isError || !trackerQuery.data) return <section className="page"><div className="error-state"><p>{t('error')}</p><button className="button button-outline" onClick={() => void trackerQuery.refetch()}>{t('retry')}</button></div></section>;

  const data = trackerQuery.data;
  const selectedMember = data.members.find(member => member.id === selectedMemberId) || data.members.find(member => member.id === user.id) || data.members[0];
  const currentDay = rajabDays.find(day => day.date === selectedDate) || rajabDays[0];
  const ownView = selectedMember?.id === user.id;
  const summary = summarizeRajab(data.checkins, selectedMember?.id || user.id);
  const familySummary = data.members.map(member => ({ member, ...summarizeRajab(data.checkins, member.id) }));
  const familyDone = familySummary.reduce((count, item) => count + item.done, 0);
  const familyPlanned = familySummary.reduce((count, item) => count + item.planned - item.skipped, 0);
  const dateLabel = new Intl.DateTimeFormat(i18n.language, { month: 'long', year: 'numeric' }).format(new Date(`${currentDay.date}T12:00:00`));
  const weekdayLabel = new Intl.DateTimeFormat(i18n.language, { weekday: 'long' }).format(new Date(`${currentDay.date}T12:00:00`));
  const getStatus = (habit: RajabHabit) => data.checkins.find(item => item.user_id === selectedMember?.id && item.day === currentDay.date && item.habit === habit)?.status;
  const changeDate = (offset: number) => {
    const index = rajabDays.findIndex(day => day.date === currentDay.date);
    setSelectedDate(rajabDays[Math.min(rajabDays.length - 1, Math.max(0, index + offset))].date);
  };

  return <section className="page rajab-page">
    <div className="page-heading"><div><p className="eyebrow">{t('rajabMonth')}</p><h1>{t('rajabTitle')}</h1><p className="subheading">{t('rajabDateRange')}</p></div></div>
    <div className="rajab-progress-card">
      <div className="rajab-progress-heading"><span className="avatar" style={{ backgroundColor: selectedMember?.avatar_color || '#8192a5' }}>{selectedMember?.name.slice(0, 1)}</span><div><span className="eyebrow">{t(ownView ? 'rajabMyProgress' : 'rajabMemberProgress')}</span><strong>{selectedMember?.name}</strong></div><b>{summary.percentage}%</b></div>
      <div className="progress-track"><span style={{ width: `${summary.percentage}%` }} /></div>
      <div className="rajab-stats"><span>{t('rajabDoneCount', { done: summary.done })}</span><span>{t('rajabRemainingCount', { remaining: summary.remaining })}</span><span>{t('rajabSkippedCount', { skipped: summary.skipped })}</span></div>
    </div>
    {checkinMutation.isError && <p className="field-error" role="alert">{t('rajabSaveError')}</p>}
    <section className="rajab-family card">
      <div className="section-title"><h2>{t('rajabFamilyProgress')}</h2><span className="count-pill">{familyDone}/{familyPlanned}</span></div>
      {familySummary.map(item => <button key={item.member.id} className={`rajab-member ${item.member.id === selectedMember?.id ? 'selected' : ''}`} onClick={() => setSelectedMemberId(item.member.id)}>
        <span className="avatar avatar-xs" style={{ backgroundColor: item.member.avatar_color }}>{item.member.name.slice(0, 1)}</span><strong>{item.member.name}</strong><span className="rajab-member-count">{item.done}/{item.planned - item.skipped}</span><span className="rajab-member-track"><i style={{ width: `${item.percentage}%` }} /></span>
      </button>)}
      {!ownView && <p className="rajab-readonly"><CircleHelp size={15} />{t('rajabReadOnly')}</p>}
    </section>
    <div className="rajab-date-heading">
      <button className="icon-button" onClick={() => changeDate(-1)} disabled={currentDay.day === 1} aria-label={t('previousDay')}><ChevronLeft size={20} /></button>
      <div><p className="eyebrow">{dateLabel}</p><h2>{t('rajabDay', { day: currentDay.day })} · {weekdayLabel}</h2><span>{new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium' }).format(new Date(`${currentDay.date}T12:00:00`))}</span></div>
      <button className="icon-button" onClick={() => changeDate(1)} disabled={currentDay.day === 30} aria-label={t('nextDay')}><ChevronRight size={20} /></button>
    </div>
    <div className="rajab-day-strip" aria-label={t('rajabChooseDay')}>{rajabDays.map(day => <button key={day.date} className={`rajab-day-chip ${day.day === currentDay.day ? 'selected' : ''}`} aria-pressed={day.day === currentDay.day} onClick={() => setSelectedDate(day.date)}><span>{t('rajabDayShort', { day: day.day })}</span><small>{new Intl.DateTimeFormat(i18n.language, { day: 'numeric' }).format(new Date(`${day.date}T12:00:00`))}</small></button>)}</div>
    <section className="rajab-checkins">
      <div className="section-title"><h2>{t('rajabDailyTasks')}</h2><span className="count-pill">{currentDay.habits.length}</span></div>
      <div className="rajab-checkin-list card">{currentDay.habits.map(habitId => {
        const habit = habits.find(item => item.id === habitId)!;
        const state = getStatus(habitId);
        const detail = habitId === 'quran' ? t('rajabJuz', { juz: currentDay.juz }) : habitId === 'salawat' ? t('rajabSalawatGoal', { count: currentDay.salawatGoal }) : '';
        return <article className={`rajab-checkin ${state === 'done' ? 'is-done' : ''}`} key={habitId}>
          <div className={`rajab-checkin-icon ${state === 'done' ? 'done' : state === 'skipped' ? 'skipped' : ''}`}>{state === 'done' ? <Check size={17} /> : state === 'skipped' ? <SkipForward size={15} /> : <CalendarDays size={16} />}</div>
          <div className="rajab-checkin-title"><strong>{t(habit.label)}</strong>{detail && <span>{detail}</span>}</div>
          {ownView && <div className="rajab-checkin-actions">
            <button className={`rajab-action done-action ${state === 'done' ? 'active' : ''}`} aria-label={`${t('done')}: ${t(habit.label)}`} aria-pressed={state === 'done'} onClick={() => checkinMutation.mutate({ day: currentDay.date, habit: habitId, status: state === 'done' ? null : 'done' })}><Check size={17} /></button>
            <button className={`rajab-action skip-action ${state === 'skipped' ? 'active' : ''}`} aria-label={`${t('rajabSkip')}: ${t(habit.label)}`} aria-pressed={state === 'skipped'} onClick={() => checkinMutation.mutate({ day: currentDay.date, habit: habitId, status: state === 'skipped' ? null : 'skipped' })}><SkipForward size={16} /></button>
          </div>}
          {!ownView && <span className={`rajab-state-label ${state || ''}`}>{state ? t(state === 'done' ? 'done' : 'rajabSkipped') : t('rajabPending')}</span>}
        </article>;
      })}</div>
    </section>
    <p className="rajab-footnote">{t('rajabPlanNote')}</p>
  </section>;
}
