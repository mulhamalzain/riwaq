import { Button, TextField } from '@riwaq/ui';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { ApiError, api } from '../../lib/api';
import { useSession, type Membership } from '../../lib/session';
import { enterTenant } from '../../lib/tenant';
import { AuthLayout } from './AuthLayout';

const PHONE = /^05\d{8}$/;
const CODE = /^\d{6}$/;
const ARABIC_DIGITS: Record<string, string> = {
  '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4', '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9',
};

/** Accept Arabic-Indic digits and spaces as typed on Arabic keyboards. */
export function normalizeDigits(value: string): string {
  return value.replace(/[٠-٩]/g, (d) => ARABIC_DIGITS[d] ?? d).replace(/[\s-]/g, '');
}

interface VerifyResponse {
  access_token: string;
  memberships: Membership[];
}

type Step = { kind: 'phone' } | { kind: 'code'; phone: string } | { kind: 'choose'; memberships: Membership[] };

export function LoginPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const setAccessToken = useSession((s) => s.setAccessToken);
  const [step, setStep] = useState<Step>({ kind: 'phone' });
  const [value, setValue] = useState('');
  const [error, setError] = useState<string | undefined>();
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(undefined);
    try {
      await action();
    } catch (err) {
      setError(err instanceof ApiError ? (Object.values(err.fields)[0] ?? err.message) : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  async function finish(memberships: Membership[]) {
    if (memberships.length === 0) {
      navigate('/onboarding', { replace: true });
    } else if (memberships.length === 1 && memberships[0]) {
      await enterTenant(memberships[0].tenant_id);
      navigate('/home', { replace: true });
    } else {
      setStep({ kind: 'choose', memberships });
    }
  }

  function sendCode(e: FormEvent) {
    e.preventDefault();
    const phone = normalizeDigits(value);
    if (!PHONE.test(phone)) {
      setError(t('errors.phone'));
      return;
    }
    void run(async () => {
      await api('/auth/otp/request', { method: 'POST', body: { phone } });
      setValue('');
      setStep({ kind: 'code', phone });
    });
  }

  function verify(e: FormEvent, phone: string) {
    e.preventDefault();
    const code = normalizeDigits(value);
    if (!CODE.test(code)) {
      setError(t('errors.code'));
      return;
    }
    void run(async () => {
      const res = await api<VerifyResponse>('/auth/otp/verify', { method: 'POST', body: { phone, code } });
      setAccessToken(res.access_token);
      await finish(res.memberships);
    });
  }

  if (step.kind === 'choose') {
    return (
      <AuthLayout title={t('auth.chooseTitle')} intro={t('auth.chooseIntro')}>
        <ul className="flex flex-col gap-2">
          {step.memberships.map((m) => (
            <li key={m.tenant_id}>
              <Button
                variant="secondary"
                className="w-full justify-start"
                loading={busy}
                onClick={() =>
                  void run(async () => {
                    await enterTenant(m.tenant_id);
                    navigate('/home', { replace: true });
                  })
                }
              >
                {m.name}
              </Button>
            </li>
          ))}
        </ul>
        {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      </AuthLayout>
    );
  }

  if (step.kind === 'code') {
    return (
      <AuthLayout title={t('auth.codeTitle')} intro={t('auth.codeIntro', { phone: step.phone })}>
        <form className="flex flex-col gap-4" noValidate onSubmit={(e) => verify(e, step.phone)}>
          <TextField
            label={t('auth.code')}
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            dir="ltr"
            autoFocus
            required
            value={value}
            onChange={(e) => setValue(e.target.value)}
            error={error}
          />
          <Button type="submit" size="lg" loading={busy}>
            {t('auth.verify')}
          </Button>
          <Button
            variant="ghost"
            onClick={() => {
              setValue('');
              setError(undefined);
              setStep({ kind: 'phone' });
            }}
          >
            {t('auth.changePhone')}
          </Button>
        </form>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout title={t('auth.loginTitle')} intro={t('auth.loginIntro')}>
      <form className="flex flex-col gap-4" noValidate onSubmit={sendCode}>
        <TextField
          label={t('auth.phone')}
          hint={t('auth.phoneHint')}
          inputMode="tel"
          autoComplete="tel"
          dir="ltr"
          autoFocus
          required
          value={value}
          onChange={(e) => setValue(e.target.value)}
          error={error}
        />
        <Button type="submit" size="lg" loading={busy}>
          {t('auth.sendCode')}
        </Button>
      </form>
    </AuthLayout>
  );
}
