import { BRAND } from '@riwaq/brand';
import { Card } from '@riwaq/ui';
import type { ReactNode } from 'react';

/** Centered single-card layout for login and onboarding: one primary action per screen. */
export function AuthLayout({ title, intro, children, wide = false }: { title: string; intro?: string; children: ReactNode; wide?: boolean }) {
  return (
    <main className="flex min-h-dvh items-start justify-center px-4 py-12 sm:items-center">
      <div className={`flex w-full flex-col gap-6 ${wide ? 'max-w-2xl' : 'max-w-sm'}`}>
        <p className="font-display text-2xl text-primary">{BRAND.nameAr}</p>
        <Card className="flex flex-col gap-6 p-6">
          <header className="flex flex-col gap-1">
            <h1 className="text-2xl text-text">{title}</h1>
            {intro ? <p className="text-text-muted">{intro}</p> : null}
          </header>
          {children}
        </Card>
      </div>
    </main>
  );
}
