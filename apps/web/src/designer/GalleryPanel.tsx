import type { TenantConfig } from '@riwaq/config-schema';
import { Button, Card, Chip } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { useSession } from '../lib/session';
import gallery from '../../../../templates/gallery.json';
import { addFromGallery, galleryItemAdded, type GalleryItem } from './ops';

type Run = (change: (cfg: TenantConfig) => TenantConfig) => boolean;
const ITEMS = gallery.items as unknown as GalleryItem[];

/** «معرض الشاشات الجاهزة» (M7.7f, PRD 9.4): add a ready-made screen to the draft in one tap. */
export function GalleryPanel({ config, run }: { config: TenantConfig; run: Run }) {
  const { t } = useTranslation();
  const fits = useSession((s) => s.me?.profile?.screens) ?? [];
  const mine = ITEMS.filter((i) => fits.includes(i.id));
  const others = ITEMS.filter((i) => !fits.includes(i.id));
  const list = (items: GalleryItem[]) => (
    <ul className="flex flex-col divide-y divide-border">
      {items.map((item) => (
        <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-2">
          <div className="min-w-48 flex-1">
            <p className="font-medium text-text">{item.title}</p>
            <p className="text-sm text-text-muted">{item.summary}</p>
          </div>
          {galleryItemAdded(config, item) ? (
            <Chip tone="success">{t('designer.gallery.added')}</Chip>
          ) : (
            <Button variant="secondary" aria-label={t('designer.gallery.addNamed', { name: item.title })}
              onClick={() => run((c) => addFromGallery(c, item))}>
              {t('designer.gallery.add')}
            </Button>
          )}
        </li>
      ))}
    </ul>
  );
  return (
    <section aria-labelledby="designer-gallery-title">
      <Card className="flex flex-col gap-3">
        <h2 id="designer-gallery-title" className="text-lg font-semibold text-text">{t('designer.gallery.title')}</h2>
        <p className="text-sm text-text-muted">{t('designer.gallery.note')}</p>
        {mine.length ? list(mine) : null}
        {others.length ? (
          <details className="rounded-card border border-border px-3">
            <summary className="min-h-11 cursor-pointer content-center text-text">{t('designer.gallery.others')}</summary>
            {list(others)}
          </details>
        ) : null}
      </Card>
    </section>
  );
}
