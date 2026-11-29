import type { TenantConfig } from '@riwaq/config-schema';
import { Card } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { BUILT_MODULES, moduleOn } from '../lib/modules';
import { toggleModule } from './ops';

type Run = (change: (cfg: TenantConfig) => TenantConfig) => boolean;

/** «الوحدات» in the designer (M7.7e, PRD 9.4): turn whole modules on or off. */
export function ModulesPanel({ config, run }: { config: TenantConfig; run: Run }) {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="designer-modules-title">
      <Card className="flex flex-col gap-2">
        <h2 id="designer-modules-title" className="text-lg font-semibold text-text">{t('designer.modulesPanel.title')}</h2>
        <p className="text-sm text-text-muted">{t('designer.modulesPanel.note')}</p>
        {BUILT_MODULES.map((key) => (
          <label key={key} className="inline-flex min-h-11 items-center gap-3 text-text">
            <input type="checkbox" className="size-5 accent-primary" checked={moduleOn(config, key)}
              onChange={(e) => run((c) => toggleModule(c, key, e.target.checked))} />
            {t(`designer.modulesPanel.names.${key}`)}
          </label>
        ))}
      </Card>
    </section>
  );
}
