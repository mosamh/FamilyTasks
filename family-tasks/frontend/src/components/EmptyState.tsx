import { CheckCircle2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
export function EmptyState() {
  const { t } = useTranslation();
  return <div className="empty-state"><span className="empty-icon"><CheckCircle2 size={26} /></span><strong>{t('noTasks')}</strong><span>{t('noTasksHint')}</span></div>;
}
