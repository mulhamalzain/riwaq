import type { TenantConfig } from '@riwaq/config-schema';
import { Button, Card } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import gallery from '../../../../templates/gallery.json';
import { addFromGallery, type GalleryItem } from './ops';

type Run = (change: (cfg: TenantConfig) => TenantConfig) => void;
const ITEMS = gallery.items as unknown as GalleryItem[];

/** «معرض الشاشات الجاهزة» (M7.7f, PRD 9.4): add a ready-made screen to the draft in one tap. */
export function GalleryPanel({ run }: { run: Run }) {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="designer-gallery-title">
      <Card className="flex flex-col gap-3">
        <h2 id="designer-gallery-title" className="text-lg font-semibold text-text">{t('designer.gallery.title')}</h2>
        <p className="text-sm text-text-muted">{t('designer.gallery.note')}</p>
        <ul className="flex flex-col divide-y divide-border">
          {ITEMS.map((item) => (
            <li key={item.id} className="flex items-center justify-between gap-3 py-2">
              <div className="min-w-0">
                <p className="font-medium text-text">{item.title}</p>
                <p className="text-sm text-text-muted">{item.summary}</p>
              </div>
              <Button variant="secondary" aria-label={t('designer.gallery.addNamed', { name: item.title })}
                onClick={() => run((c) => addFromGallery(c, item))}>
                {t('designer.gallery.add')}
              </Button>
            </li>
          ))}
        </ul>
      </Card>
    </section>
  );
}
