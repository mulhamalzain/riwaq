import { TextField } from '@riwaq/ui';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import businessTypes from '../../../../../templates/business_types.json';

/** Arabic search that ignores hamza, taa marbuta, alef maqsura and the article. */
export function fold(text: string): string {
  return text
    .replace(/[ً-ْ]/g, '')
    .replace(/[أإآ]/g, 'ا')
    .replace(/ة/g, 'ه')
    .replace(/ى/g, 'ي')
    .replace(/(^|\s)ال/g, '$1')
    .trim();
}

/** Business types as grouped choices with a search box (PRD 11.2): no 49-line dropdown. */
export function BusinessTypePicker({ value, onChange, error }: { value: string; onChange: (key: string) => void; error?: string }) {
  const { t } = useTranslation();
  const [query, setQuery] = useState('');
  const q = fold(query);
  const groups = businessTypes.groups
    .map((g) => ({ ...g, types: g.types.filter((type) => !q || fold(type.name).includes(q)) }))
    .filter((g) => g.types.length > 0);

  return (
    <div role="radiogroup" aria-label={t('onboarding.type')} aria-required aria-invalid={error ? true : undefined}
      aria-describedby={error ? 'business-type-error' : undefined} className="flex flex-col gap-4">
      <TextField type="search" label={t('onboarding.typeSearch')} hint={t('onboarding.typeSearchHint')} value={query} onChange={(e) => setQuery(e.target.value)} />
      {error ? <p id="business-type-error" role="alert" className="text-sm text-danger">{error}</p> : null}
      {groups.length === 0 ? <p role="status" className="text-text-muted">{t('onboarding.typeNone')}</p> : null}
      {groups.map((g) => (
        <section key={g.key} aria-label={g.name} className="flex flex-col gap-2">
          <h2 className="text-base font-semibold text-text">{g.name}</h2>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {g.types.map((type) => (
              <label key={type.key} className="flex cursor-pointer">
                <input type="radio" name="business_type" value={type.key} checked={value === type.key} onChange={() => onChange(type.key)} className="peer sr-only" />
                <span className="flex min-h-14 w-full items-center rounded-button border border-border-input bg-surface px-3 py-2 text-text wrap-break-word hover:bg-surface-2 peer-checked:border-primary peer-checked:bg-primary-tint peer-checked:font-semibold peer-checked:text-primary peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-[var(--focus)]">{type.name}</span>
              </label>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
