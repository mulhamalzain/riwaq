import { useTranslation } from 'react-i18next';

/** Same loading screen as index.html, so the page never flashes blank while code or data arrive. */
export function Splash() {
  const { t } = useTranslation();
  return (
    <div role="status" aria-busy="true" className="flex min-h-dvh flex-col items-center justify-center gap-4 bg-bg text-text">
      <img src="/icon.svg" alt="" width="64" height="64" className="animate-pulse motion-reduce:animate-none" />
      <p>{t('shell.loading')}</p>
    </div>
  );
}
