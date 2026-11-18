import { Button, SelectField, TextField, type SelectGroup } from '@riwaq/ui';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import businessTypes from '../../../../../templates/business_types.json';
import { ApiError, api } from '../../lib/api';
import { useSession } from '../../lib/session';
import { loadMe } from '../../lib/tenant';
import { AuthLayout } from './AuthLayout';

const GROUPS: SelectGroup[] = businessTypes.groups.map((g) => ({
  label: g.name,
  options: g.types.map((type) => ({ value: type.key, label: type.name })),
}));

export function OnboardingPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const setAccessToken = useSession((s) => s.setAccessToken);
  const [name, setName] = useState('');
  const [type, setType] = useState('');
  const [errors, setErrors] = useState<{ name?: string; type?: string; form?: string }>({});
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const next = {
      name: name.trim() ? undefined : t('errors.required'),
      type: type ? undefined : t('errors.required'),
    };
    setErrors(next);
    if (next.name || next.type) return;
    setBusy(true);
    try {
      const res = await api<{ access_token: string }>('/tenants', {
        method: 'POST',
        body: { name: name.trim(), business_type: type },
      });
      setAccessToken(res.access_token);
      await loadMe();
      navigate('/home', { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setErrors({ name: err.fields.name, type: err.fields.business_type, form: err.message });
      } else {
        setErrors({ form: t('errors.unexpected') });
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout title={t('onboarding.title')} intro={t('onboarding.intro')}>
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
        <SelectField
          label={t('onboarding.type')}
          placeholder={t('onboarding.typePlaceholder')}
          groups={GROUPS}
          required
          value={type}
          onChange={(e) => setType(e.target.value)}
          error={errors.type}
        />
        {errors.form && !errors.name && !errors.type ? (
          <p role="alert" className="text-sm text-danger">{errors.form}</p>
        ) : null}
        <Button type="submit" size="lg" loading={busy}>
          {t('onboarding.submit')}
        </Button>
      </form>
    </AuthLayout>
  );
}
