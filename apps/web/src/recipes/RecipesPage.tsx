import { Card, EmptyState, Money, ShelfIllustration, Skeleton } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { useRecipes } from './api';

/** M11.4 (PRD 13.5 «الوصفات»): every dish with what it costs to make. */
export function RecipesPage() {
  const { t } = useTranslation();
  const recipes = useRecipes();
  const navigate = useNavigate();
  const items = recipes.data?.items ?? [];
  return (
    <main className="flex flex-col gap-4 p-4">
      <h1 className="text-2xl text-text">{t('recipes.title')}</h1>
      <p className="text-sm text-text-muted">{t('recipes.hint')}</p>
      {recipes.isPending ? (
        <div aria-busy="true" className="flex flex-col gap-3"><Skeleton className="h-16" /><Skeleton className="h-16" /></div>
      ) : recipes.isError ? (
        <p role="status" className="text-text">{recipes.error.message}</p>
      ) : items.length === 0 ? (
        <Card>
          <EmptyState illustration={<ShelfIllustration />} text={t('recipes.empty')}
            actionLabel={t('stock.addProduct')} onAction={() => void navigate('/app/products/new')} />
        </Card>
      ) : (
        <Card>
          <ul className="flex flex-col divide-y divide-border">
            {items.map((r) => (
              <li key={r.product_id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 py-2">
                <Link to={`/recipes/${r.product_id}`} aria-label={t('recipes.of', { name: r.name })}
                  className="inline-flex min-h-11 items-center font-medium text-primary underline wrap-break-word">{r.name}</Link>
                <span className="flex flex-wrap items-baseline gap-x-3 text-sm text-text-muted">
                  {r.lines === 0 ? t('recipes.none') : (
                    <span className="flex items-baseline gap-1">{t('recipes.cost')} <Money halalas={r.cost ?? 0} className="text-text" /></span>
                  )}
                  <span className="flex items-baseline gap-1">{t('recipes.price')} <Money halalas={r.price} className="text-text" /></span>
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </main>
  );
}
