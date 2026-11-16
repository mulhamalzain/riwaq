import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { BRAND } from '@riwaq/brand';

export function App() {
  const { t } = useTranslation();

  useEffect(() => {
    document.documentElement.lang = 'ar';
    document.documentElement.dir = 'rtl';
  }, []);

  return (
    <main>
      <h1>{BRAND.nameAr}</h1>
      <p>{t('app.tagline')}</p>
    </main>
  );
}
