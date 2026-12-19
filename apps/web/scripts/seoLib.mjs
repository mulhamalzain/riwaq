const BASE_ORIGIN = 'https://riwaq.sa';

export const STATIC_PAGES = [
  {
    path: '/',
    title: 'رِواق | كل محلك… في شاشة واحدة',
    description: 'الكاشير والمخزون والعملاء والفواتير والطلبات، لأي نوع نشاط، وتعدّله بنفسك بدون مبرمج.',
    heading: 'كل محلك… في شاشة واحدة',
  },
  {
    path: '/pricing',
    title: 'الأسعار والباقات | رِواق',
    description: 'أسعار واضحة شاملة ضريبة القيمة المضافة مع تجربة مجانية 14 يومًا بدون بطاقة.',
    heading: 'الأسعار والباقات',
  },
  {
    path: '/tools',
    title: 'أدوات مجانية للتجار | رِواق',
    description: 'تسع أدوات مجانية في المتصفح: حاسبة الضريبة، رمز المنيو، رابط واتساب، هامش الربح، ونقطة التعادل.',
    heading: 'أدوات مجانية للتجار',
  },
  {
    path: '/help',
    title: 'مركز المساعدة | رِواق',
    description: 'أدلة سريعة وعملية لتشغيل الكاشير والمخزون والفوترة الإلكترونية والمنيو العام في رِواق.',
    heading: 'مركز المساعدة',
  },
  {
    path: '/status',
    title: 'حالة المنصة | رِواق',
    description: 'متابعة فورية لحالة الخدمات الأساسية لمنصة رِواق.',
    heading: 'حالة المنصة',
  },
  {
    path: '/privacy',
    title: 'سياسة الخصوصية وحماية البيانات الشخصية | رِواق',
    description: 'سياسة الخصوصية لمنصة رِواق وفق نظام حماية البيانات الشخصية في المملكة العربية السعودية.',
    heading: 'سياسة الخصوصية وحماية البيانات الشخصية',
  },
  {
    path: '/terms',
    title: 'الشروط والأحكام | رِواق',
    description: 'الشروط والأحكام المنظمة لاستخدام منصة رِواق لنقاط البيع وإدارة الأنشطة التجارية.',
    heading: 'الشروط والأحكام',
  },
  {
    path: '/contact',
    title: 'تواصل معنا | رِواق',
    description: 'تواصل مع فريق رِواق للاستفسار عن الباقات وتشغيل نظام نشاطك.',
    heading: 'تواصل معنا',
  },
];

export function buildJsonLd(origin = BASE_ORIGIN) {
  return {
    '@context': 'https://schema.org',
    '@type': 'SoftwareApplication',
    name: 'رِواق',
    applicationCategory: 'BusinessApplication',
    operatingSystem: 'Web, Android, iOS',
    inLanguage: 'ar',
    url: origin,
    description: 'نظام سحابي سعودي لإدارة المحلات: الكاشير والمخزون والعملاء والفواتير والطلبات أونلاين.',
    offers: {
      '@type': 'Offer',
      price: '0',
      priceCurrency: 'SAR',
      description: 'تجربة مجانية 14 يومًا بدون بطاقة',
    },
  };
}

export function buildRobotsTxt(origin = BASE_ORIGIN) {
  const clean = origin.replace(/\/+$/, '');
  return [
    'User-agent: *',
    'Allow: /',
    'Disallow: /api/',
    'Disallow: /app/',
    'Disallow: /pos',
    'Disallow: /designer',
    'Disallow: /home',
    `Sitemap: ${clean}/sitemap.xml`,
    '',
  ].join('\n');
}

export function buildSitemapXml(origin = BASE_ORIGIN, extraPaths = []) {
  const clean = origin.replace(/\/+$/, '');
  const paths = [...STATIC_PAGES.map((p) => p.path), ...extraPaths];
  const urls = paths
    .map((p) => `  <url>\n    <loc>${clean}${p}</loc>\n  </url>`)
    .join('\n');
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`;
}

function escapeHtml(text) {
  return String(text)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}

export function injectSeoHtml(baseHtml, { path, title, description, heading, origin = BASE_ORIGIN }) {
  const cleanOrigin = origin.replace(/\/+$/, '');
  const safeTitle = escapeHtml(title);
  const safeDesc = escapeHtml(description);
  const safeHeading = escapeHtml(heading);
  const url = `${cleanOrigin}${path}`;
  const jsonLd = JSON.stringify(buildJsonLd(cleanOrigin));

  const metaBlock = [
    `<title>${safeTitle}</title>`,
    `<meta name="description" content="${safeDesc}" />`,
    `<link rel="canonical" href="${escapeHtml(url)}" />`,
    `<meta property="og:type" content="website" />`,
    `<meta property="og:locale" content="ar_SA" />`,
    `<meta property="og:title" content="${safeTitle}" />`,
    `<meta property="og:description" content="${safeDesc}" />`,
    `<meta property="og:url" content="${escapeHtml(url)}" />`,
    `<meta property="og:image" content="${cleanOrigin}/og-riwaq.svg" />`,
    `<script type="application/ld+json">${jsonLd}</script>`,
  ].join('\n    ');

  let out = baseHtml.replace(/<title>[\s\S]*?<\/title>/i, metaBlock);
  out = out.replace(/<meta\s+name="description"[^>]*>/i, '');
  out = out.replace(
    /<div id="root">[\s\S]*?<\/div>\s*<\/div>?/i,
    `<div id="root"><main class="mx-auto max-w-4xl px-4 py-12"><h1>${safeHeading}</h1><p>${safeDesc}</p></main></div>`,
  );
  if (!out.includes(`<h1>${safeHeading}</h1>`)) {
    out = out.replace(
      '<div id="root">',
      `<div id="root"><main><h1>${safeHeading}</h1><p>${safeDesc}</p></main>`,
    );
  }
  return out;
}
