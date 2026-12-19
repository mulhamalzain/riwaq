import { type FormEvent, useState } from 'react';
import { useTranslation } from 'react-i18next';
import businessTypes from '../../../../templates/business_types.json';
import { MarketingLayout } from './MarketingLayout';

const ALL_TYPES = businessTypes.groups.flatMap((g) => g.types);

export function ContactPage() {
  const { t } = useTranslation();
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [businessName, setBusinessName] = useState('');
  const [businessType, setBusinessType] = useState(ALL_TYPES[0]?.key ?? 'other');
  const [website, setWebsite] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [sentMessage, setSentMessage] = useState('');

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const res = await fetch('/api/v1/public/contact', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name,
          phone,
          business_name: businessName,
          business_type: businessType,
          website,
        }),
      });
      const body = (await res.json().catch(() => ({}))) as {
        message?: string;
        detail?: string;
      };
      if (!res.ok) {
        setError(body.detail ?? body.message ?? t('contact.error'));
        return;
      }
      setSentMessage(body.message ?? t('contact.successTitle'));
      setName('');
      setPhone('');
      setBusinessName('');
      setWebsite('');
    } catch {
      setError(t('contact.error'));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <MarketingLayout>
      <section className="mx-auto max-w-2xl px-4 py-12">
        <h1 className="font-display text-3xl font-semibold text-text">
          {t('contact.title')}
        </h1>
        <p className="mt-3 text-base text-text-muted">{t('contact.subtitle')}</p>

        {sentMessage ? (
          <div
            role="status"
            aria-live="polite"
            className="mt-8 rounded-card border border-success/40 bg-surface p-6"
          >
            <h2 className="text-lg font-semibold text-success">{t('contact.successTitle')}</h2>
            <p className="mt-2 text-sm text-text">{sentMessage}</p>
            <button
              type="button"
              onClick={() => setSentMessage('')}
              className="mt-4 inline-flex min-h-11 items-center rounded-button border border-border-input bg-surface px-4 text-sm font-medium text-text hover:bg-surface-2"
            >
              {t('contact.newMessage')}
            </button>
          </div>
        ) : (
          <form
            onSubmit={handleSubmit}
            className="mt-8 space-y-5 rounded-card border border-border bg-surface p-6"
          >
            {error ? (
              <p
                role="alert"
                className="rounded-input border border-danger/40 bg-surface-2 px-4 py-3 text-sm text-danger"
              >
                {error}
              </p>
            ) : null}

            <div>
              <label htmlFor="contact-name" className="block text-sm font-medium text-text">
                {t('contact.name')}
              </label>
              <input
                id="contact-name"
                type="text"
                required
                maxLength={120}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={t('contact.namePlaceholder')}
                className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
              />
            </div>

            <div>
              <label htmlFor="contact-phone" className="block text-sm font-medium text-text">
                {t('contact.phone')}
              </label>
              <input
                id="contact-phone"
                type="tel"
                required
                minLength={7}
                maxLength={32}
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder={t('contact.phonePlaceholder')}
                className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
              />
            </div>

            <div>
              <label htmlFor="contact-business" className="block text-sm font-medium text-text">
                {t('contact.businessName')}
              </label>
              <input
                id="contact-business"
                type="text"
                required
                maxLength={160}
                value={businessName}
                onChange={(e) => setBusinessName(e.target.value)}
                placeholder={t('contact.businessNamePlaceholder')}
                className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
              />
            </div>

            <div>
              <label htmlFor="contact-type" className="block text-sm font-medium text-text">
                {t('contact.businessType')}
              </label>
              <select
                id="contact-type"
                value={businessType}
                onChange={(e) => setBusinessType(e.target.value)}
                className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
              >
                {ALL_TYPES.map((item) => (
                  <option key={item.key} value={item.key}>
                    {item.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="sr-only" aria-hidden="true">
              <label htmlFor="contact-website">{t('contact.websiteTrap')}</label>
              <input
                id="contact-website"
                type="text"
                tabIndex={-1}
                autoComplete="off"
                value={website}
                onChange={(e) => setWebsite(e.target.value)}
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="inline-flex min-h-11 w-full items-center justify-center rounded-button bg-primary px-6 text-sm font-semibold text-on-primary hover:bg-primary-pressed disabled:opacity-60"
            >
              {submitting ? t('contact.submitting') : t('contact.submit')}
            </button>
          </form>
        )}
      </section>
    </MarketingLayout>
  );
}
