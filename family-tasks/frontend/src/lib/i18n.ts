import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import en from '../locales/en.json';
import ar from '../locales/ar.json';

const saved = typeof localStorage?.getItem === 'function' ? localStorage.getItem('family-tasks-language') : null;
i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, ar: { translation: ar } },
  lng: import.meta.env.MODE === 'test' ? 'en' : (saved || 'ar'),
  fallbackLng: 'en',
  interpolation: { escapeValue: false }
});
if (typeof document !== 'undefined') {
  document.documentElement.lang = i18n.language;
  document.documentElement.dir = i18n.language === 'ar' ? 'rtl' : 'ltr';
}

export default i18n;
