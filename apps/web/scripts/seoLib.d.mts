export interface SeoPageMeta {
  path: string;
  title: string;
  description: string;
  heading: string;
  origin?: string;
}

export const STATIC_PAGES: SeoPageMeta[];
export function buildJsonLd(origin?: string): Record<string, unknown>;
export function buildRobotsTxt(origin?: string): string;
export function buildSitemapXml(origin?: string, extraPaths?: string[]): string;
export function injectSeoHtml(baseHtml: string, meta: SeoPageMeta): string;
