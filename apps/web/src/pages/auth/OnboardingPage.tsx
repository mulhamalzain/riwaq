import { Button, TextField } from '@riwaq/ui';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { ApiError, api } from '../../lib/api';
import { useSession } from '../../lib/session';
import { loadMe } from '../../lib/tenant';
import { AuthLayout } from './AuthLayout';
import { BusinessTypePicker } from './BusinessTypePicker';
import { DEFAULT_NEEDS, NeedsPicker, ProposedSystem, type Need, type Preview } from './OtherBusiness';

export function OnboardingPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const setAccessToken = useSession((s) => s.setAccessToken);
  const hasShop = useSession((s) => s.me !== null);
  const [name, setName] = useState('');
  const [type, setType] = useState('');
  const [errors, setErrors] = useState<{ name?: string; type?: string; form?: string }>({});
  const [busy, setBusy] = useState(false);
  // M9.6: «نشاط آخر» describes the business, picks its needs, and reviews the proposed system.
  const [description, setDescription] = useState('');
  const [needs, setNeeds] = useState<Need[]>(DEFAULT_NEEDS);
  const [preview, setPreview] = useState<Preview | null>(null);
  const other = type === 'other';

  async function create(then: '/home' | '/designer') {
    setBusy(true);
    try {
      const res = await api<{ access_token: string }>('/tenants', {
        method: 'POST',
        body: {
          name: name.trim(),
          business_type: type,
          ...(other ? { needs, description: description.trim() || null } : {}),
        },
      });
      setAccessToken(res.access_token);
      await loadMe();
      // Adding a second shop: start clean, nothing of the first one stays in memory.
      if (hasShop) window.location.assign(then);
      else navigate(then, { replace: true });
    } catch (err) {
      setPreview(null);
      if (err instanceof ApiError) {
        setErrors({ name: err.fields.name, type: err.fields.business_type, form: err.message });
      } else {
        setErrors({ form: t('errors.unexpected') });
      }
    } finally {
      setBusy(false);
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const next = {
      name: name.trim() ? undefined : t('errors.required'),
      type: type ? undefined : t('errors.required'),
    };
    setErrors(next);
    if (next.name || next.type) return;
    if (!other) {
      await create('/home');
      return;
    }
    setBusy(true);
    try {
      setPreview(await api<Preview>('/tenants/preview', { method: 'POST', body: { needs } }));
    } catch (err) {
      setErrors({ form: err instanceof ApiError ? err.message : t('errors.unexpected') });
    } finally {
      setBusy(false);
    }
  }

  if (preview) {
    return (
      <AuthLayout wide title={t('other.planTitle')} intro={t('other.planIntro', { name: name.trim() })}>
        <div className="flex flex-col gap-4">
          <ProposedSystem preview={preview} />
          <Button size="lg" loading={busy} onClick={() => void create('/home')}>{t('other.start')}</Button>
          <Button variant="secondary" disabled={busy} onClick={() => void create('/designer')}>{t('other.startDesigner')}</Button>
          <Button variant="ghost" disabled={busy} onClick={() => setPreview(null)}>{t('other.change')}</Button>
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout wide title={t('onboarding.title')} intro={t('onboarding.intro')}>
      <form className="flex flex-col gap-4" noValidate onSubmit={submit}>
        <TextField
          label={t('onboarding.name')}
          required
          maxLength={120}
          autoFocus
          value={name}
          onChange={(e) => setName(e.target.value)}
          error={errors.name}
        />
        <p aria-hidden className="text-base font-medium text-text">{t('onboarding.type')}</p>
        <BusinessTypePicker value={type} onChange={setType} error={errors.type} />
        {other ? <NeedsPicker description={description} onDescription={setDescription} needs={needs} onNeeds={setNeeds} /> : null}
        {errors.form && !errors.name && !errors.type ? (
          <p role="alert" className="text-sm text-danger">{errors.form}</p>
        ) : null}
        <Button type="submit" size="lg" loading={busy}>
          {t('onboarding.submit')}
        </Button>
        {hasShop ? <Link to="/home" className="inline-flex min-h-11 items-center justify-center text-primary underline">{t('onboarding.cancel')}</Link> : null}
      </form>
    </AuthLayout>
  );
}
