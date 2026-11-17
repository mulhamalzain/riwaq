import { FloppyDisk, MagnifyingGlass, X } from '@phosphor-icons/react';
import {
  Button,
  Card,
  Chip,
  CupIllustration,
  Dialog,
  EmptyState,
  IconButton,
  Money,
  ReceiptIllustration,
  Skeleton,
  TextField,
} from '@riwaq/ui';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { applyTheme, loadTheme, type ThemeChoice } from '../theme';

const TOKEN_KEYS = [
  'bg', 'surface', 'surface-2', 'border', 'border-input', 'text', 'text-muted',
  'primary', 'primary-tint', 'accent', 'success', 'warning', 'danger', 'info',
] as const;

const THEMES: ThemeChoice[] = ['light', 'dark', 'auto'];

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-4 border-t border-border pt-6">
      <h2 className="text-xl text-text">{title}</h2>
      {children}
    </section>
  );
}

export function DesignPage() {
  const { t } = useTranslation();
  const [theme, setTheme] = useState<ThemeChoice>(loadTheme);

  function choose(next: ThemeChoice) {
    setTheme(next);
    applyTheme(next);
  }

  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-8 px-4 py-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl text-text">{t('design.title')}</h1>
          <p className="text-text-muted">{t('design.intro')}</p>
        </div>
        <div role="radiogroup" aria-label={t('theme.label')} className="flex gap-2">
          {THEMES.map((choice) => (
            <Button
              key={choice}
              role="radio"
              aria-checked={theme === choice}
              variant={theme === choice ? 'primary' : 'secondary'}
              onClick={() => choose(choice)}
            >
              {t(`theme.${choice}`)}
            </Button>
          ))}
        </div>
      </header>

      <Section title={t('design.colors')}>
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
          {TOKEN_KEYS.map((key) => (
            <li key={key} className="flex flex-col gap-2">
              <span
                aria-hidden
                className="h-14 rounded-field border border-border"
                style={{ background: `var(--${key})` }}
              />
              <span className="text-sm text-text">{t(`design.tokens.${key}`)}</span>
            </li>
          ))}
        </ul>
      </Section>

      <Section title={t('design.typography')}>
        <p className="font-display text-4xl text-text">{t('design.headline')}</p>
        <p className="text-base text-text">{t('design.body')}</p>
        <p className="text-sm text-text-muted">{t('design.body')}</p>
        <p className="font-display text-4xl text-text">
          <Money halalas={125000} />
        </p>
      </Section>

      <Section title={t('design.buttons')}>
        <div className="flex flex-wrap items-center gap-3">
          <Button icon={<FloppyDisk aria-hidden className="size-5" />}>{t('design.variants.primary')}</Button>
          <Button variant="secondary">{t('design.variants.secondary')}</Button>
          <Button variant="ghost">{t('design.variants.ghost')}</Button>
          <Button variant="danger">{t('design.variants.danger')}</Button>
          <Button loading>{t('design.variants.loading')}</Button>
          <Button disabled>{t('design.variants.disabled')}</Button>
          <Button size="pos">{t('design.variants.pos')}</Button>
          <IconButton label={t('actions.search')} icon={<MagnifyingGlass aria-hidden className="size-5" />} />
          <IconButton label={t('actions.close')} icon={<X aria-hidden className="size-5" />} />
        </div>
      </Section>

      <Section title={t('design.fields')}>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label={t('design.fieldName')} hint={t('design.fieldNameHint')} />
          <TextField
            label={t('design.fieldPhone')}
            hint={t('design.fieldPhoneHint')}
            error={t('design.fieldRequired')}
            required
            inputMode="tel"
          />
          <TextField label={t('design.fieldName')} defaultValue={t('design.fieldLong')} />
          <TextField label={t('design.fieldName')} disabled />
        </div>
      </Section>

      <Section title={t('design.money')}>
        <div className="flex flex-wrap gap-6 text-lg text-text">
          <Money halalas={4500} />
          <Money halalas={125000} />
          <Money halalas={-1999} />
          <Money halalas={0} />
        </div>
      </Section>

      <Section title={t('design.chips')}>
        <div className="flex flex-wrap gap-2">
          <Chip tone="success">{t('design.chipAvailable')}</Chip>
          <Chip tone="danger">{t('design.chipBusy')}</Chip>
          <Chip tone="info">{t('design.chipReserved')}</Chip>
          <Chip tone="warning">{t('design.chipWaiting')}</Chip>
          <Chip tone="primary">{t('design.chipNew')}</Chip>
        </div>
      </Section>

      <Section title={t('design.cards')}>
        <Card className="max-w-sm">
          <h3 className="text-base text-text-muted">{t('design.cardTitle')}</h3>
          <p className="font-display text-3xl text-text">
            <Money halalas={384050} />
          </p>
          <p className="text-sm text-text-muted">{t('design.cardBody')}</p>
        </Card>
      </Section>

      <Section title={t('design.empty')}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Card>
            <EmptyState
              illustration={<CupIllustration />}
              text={t('design.emptyProducts')}
              actionLabel={t('actions.addProduct')}
              onAction={() => undefined}
            />
          </Card>
          <Card>
            <EmptyState illustration={<ReceiptIllustration />} text={t('design.emptyOrders')} />
          </Card>
        </div>
      </Section>

      <Section title={t('design.loading')}>
        <div className="flex max-w-sm flex-col gap-2">
          <Skeleton className="h-6 w-2/3" />
          <Skeleton className="h-4" />
          <Skeleton className="h-4 w-5/6" />
        </div>
      </Section>

      <Section title={t('design.dialogs')}>
        <div>
          <Dialog
          trigger={<Button variant="danger">{t('actions.delete')}</Button>}
          title={t('design.dialogTitle')}
          description={t('design.dialogBody')}
          confirmLabel={t('actions.delete')}
          cancelLabel={t('actions.cancel')}
          tone="danger"
          onConfirm={() => undefined}
          />
        </div>
      </Section>
    </main>
  );
}
