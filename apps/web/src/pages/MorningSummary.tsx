import { Card } from '@riwaq/ui';
import { useQuery } from '@tanstack/react-query';
import { useId } from 'react';
import { api } from '../lib/api';
import { useSession } from '../lib/session';

/** M12.6 «ملخص الصباح»: every line is written by the server (templates and real numbers). */
export interface MorningSummary {
  title: string;
  day: string;
  lines: string[];
  source: 'ai' | 'fallback';
}

export function MorningSummaryCard({ summary }: { summary: MorningSummary }) {
  const id = useId();
  return (
    <Card>
      <section aria-labelledby={id} className="flex flex-col gap-2">
        <h2 id={id} className="text-lg font-semibold text-text">{summary.title}</h2>
        <ul className="flex flex-col gap-1">
          {summary.lines.map((line) => <li key={line} className="text-base text-text wrap-break-word">{line}</li>)}
        </ul>
      </section>
    </Card>
  );
}

/** Shown to whoever sees the money; the server asks the model at most once a day per shop. */
export function MorningSummaryHome() {
  const allowed = useSession((s) => s.me?.permissions.includes('reports.financial') ?? false);
  const summary = useQuery({
    queryKey: ['morning-summary'],
    queryFn: () => api<MorningSummary>('/reports/morning'),
    enabled: allowed,
    staleTime: 10 * 60_000,
    retry: false,
  });
  // Not essential: hidden while loading or if it cannot be read (e.g. a branch-only role).
  return summary.data ? <MorningSummaryCard summary={summary.data} /> : null;
}
