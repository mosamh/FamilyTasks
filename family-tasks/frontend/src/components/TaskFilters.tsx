import { useTranslation } from 'react-i18next';
export type DueFilter = 'any' | 'overdue' | 'today' | 'week' | 'none';
type Props = { due: DueFilter; onChange: (value: DueFilter) => void };
export function TaskFilters({ due, onChange }: Props) {
  const { t } = useTranslation();
  const options: { value: DueFilter; label: string }[] = [
    { value: 'any', label: t('anytime') }, { value: 'overdue', label: t('overdue') },
    { value: 'today', label: t('dueToday') }, { value: 'week', label: t('thisWeek') }, { value: 'none', label: t('noDate') }
  ];
  return <div className="filter-options" role="group" aria-label={t('due')}>{options.map(option => <button key={option.value} type="button" onClick={() => onChange(option.value)} className={`chip ${due === option.value ? 'chip-active' : ''}`}>{option.label}</button>)}</div>;
}
