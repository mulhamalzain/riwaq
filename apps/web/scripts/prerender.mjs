/* global console */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { STATIC_PAGES, buildRobotsTxt, buildSitemapXml, injectSeoHtml } from './seoLib.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(__dirname, '..');
const distDir = path.join(webRoot, 'dist');
const templatesPath = path.resolve(webRoot, '../../templates/business_types.json');

const baseHtml = fs.readFileSync(path.join(distDir, 'index.html'), 'utf8');
const btRaw = JSON.parse(fs.readFileSync(templatesPath, 'utf8'));
const industryPages = (btRaw.groups ?? []).flatMap((g) =>
  (g.types ?? []).map((t) => ({
    path: `/for/${t.key}`,
    title: `نظام رِواق لإدارة ${t.name} | رِواق`,
    description: `الكاشير والمخزون والفواتير والطلبات الجاهزة لنشاط ${t.name} في رِواق.`,
    heading: t.name,
  })),
);

const origin = 'https://riwaq.sa';
fs.writeFileSync(path.join(distDir, 'robots.txt'), buildRobotsTxt(origin), 'utf8');
fs.writeFileSync(
  path.join(distDir, 'sitemap.xml'),
  buildSitemapXml(
    origin,
    industryPages.map((p) => p.path),
  ),
  'utf8',
);

for (const page of [...STATIC_PAGES, ...industryPages]) {
  const html = injectSeoHtml(baseHtml, { ...page, origin });
  if (page.path === '/') {
    fs.writeFileSync(path.join(distDir, 'index.html'), html, 'utf8');
  } else {
    const targetDir = path.join(distDir, page.path.replace(/^\/+/, ''));
    fs.mkdirSync(targetDir, { recursive: true });
    fs.writeFileSync(path.join(targetDir, 'index.html'), html, 'utf8');
  }
}

console.log(`prerender: ${STATIC_PAGES.length + industryPages.length} public pages + sitemap.xml + robots.txt`);
