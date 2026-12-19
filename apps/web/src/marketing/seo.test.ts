import { describe, expect, it } from 'vitest';
import { buildJsonLd, buildRobotsTxt, buildSitemapXml, injectSeoHtml } from '../../scripts/seoLib.mjs';

describe('M15.6 SEO and prerender outputs', () => {
  it('generates SoftwareApplication JSON-LD in Arabic', () => {
    const ld = buildJsonLd('https://riwaq.sa');
    expect(ld['@type']).toBe('SoftwareApplication');
    expect(ld.inLanguage).toBe('ar');
    expect(ld.name).toBe('رِواق');
  });

  it('generates robots.txt and sitemap.xml with marketing & industry routes', () => {
    const robots = buildRobotsTxt('https://riwaq.sa');
    expect(robots).toContain('Allow: /');
    expect(robots).toContain('Disallow: /api/');
    expect(robots).toContain('Sitemap: https://riwaq.sa/sitemap.xml');

    const sitemap = buildSitemapXml('https://riwaq.sa', ['/for/restaurant', '/for/cafe']);
    expect(sitemap).toContain('<loc>https://riwaq.sa/</loc>');
    expect(sitemap).toContain('<loc>https://riwaq.sa/tools</loc>');
    expect(sitemap).toContain('<loc>https://riwaq.sa/help</loc>');
    expect(sitemap).toContain('<loc>https://riwaq.sa/status</loc>');
    expect(sitemap).toContain('<loc>https://riwaq.sa/for/restaurant</loc>');
  });

  it('injects Arabic title, description, OG tags, JSON-LD, and prerendered heading into HTML', () => {
    const base = '<!doctype html><html lang="ar" dir="rtl"><head><title>رِواق</title><meta name="description" content="x" /></head><body><div id="root"><p>loading</p></div></body></html>';
    const html = injectSeoHtml(base, {
      path: '/pricing',
      title: 'الأسعار والباقات | رِواق',
      description: 'أسعار واضحة شاملة الضريبة.',
      heading: 'الأسعار والباقات',
      origin: 'https://riwaq.sa',
    });
    expect(html).toContain('<title>الأسعار والباقات | رِواق</title>');
    expect(html).toContain('property="og:locale" content="ar_SA"');
    expect(html).toContain('application/ld+json');
    expect(html).toContain('<h1>الأسعار والباقات</h1>');
  });
});
