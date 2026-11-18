/**
 * Readiness gate before any test: load the built app and its scripts and round-trip the API
 * through the preview proxy until responses are consistently fast. Right after the build,
 * the first requests were slow (several seconds) and failed the first tests of a run.
 */
const BASE = process.env.E2E_BASE_URL ?? 'http://localhost:4173';

async function timed(url: string): Promise<number> {
  const start = performance.now();
  const res = await fetch(url);
  await res.arrayBuffer();
  if (!res.ok) throw new Error(`${url} -> ${res.status}`);
  return performance.now() - start;
}

export default async function globalSetup(): Promise<void> {
  const html = await (await fetch(BASE)).text();
  const assets = [...html.matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g)].map((m) => `${BASE}${m[1]}`);
  const deadline = Date.now() + 120_000;
  let fastRounds = 0;
  while (fastRounds < 3) {
    if (Date.now() > deadline) throw new Error('app/API did not become responsive within 120s');
    const times = await Promise.all([
      timed(`${BASE}/api/v1/health`),
      timed(`${BASE}/login`),
      ...assets.map((a) => timed(a)),
    ]);
    fastRounds = Math.max(...times) < 1000 ? fastRounds + 1 : 0;
  }
}
