import { BRAND } from '@riwaq/brand';
import { Card } from '@riwaq/ui';
import type { ReactNode } from 'react';

/** Centered single-card layout for login and onboarding: one primary action per screen. */
export function AuthLayout({ title, intro, children }: { title: string; intro?: string; children: ReactNode }) {
  return (
    <main className="flex min-h-dvh items-start justify-center px-4 py-12 sm:items-center">
      <div className="flex w-full max-w-sm flex-col gap-6">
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
