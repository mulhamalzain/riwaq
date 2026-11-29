import { expect, type Page } from '@playwright/test';

/** Text that does not fit its box (owner rule: no truncated text anywhere), and sideways scroll. */
export async function clippedText(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const out: string[] = [];
    const root = document.documentElement;
    if (root.scrollWidth > root.clientWidth + 1) out.push(`PAGE ${root.scrollWidth}>${root.clientWidth}`);
    for (const el of document.querySelectorAll<HTMLElement>('body *')) {
      const own = [...el.childNodes].some((n) => n.nodeType === Node.TEXT_NODE && n.textContent?.trim());
      if (!own || el.closest('.sr-only, script, style, svg, option, datalist, textarea, input, select')) continue;
      const style = getComputedStyle(el);
      if (style.visibility === 'hidden' || style.display === 'none' || el.offsetParent === null) continue;
      // Hidden off-screen for screen readers (e.g. table headings on phones).
      if (el.closest('thead') && el.closest('thead')!.clientWidth <= 1) continue;
      const label = `${el.tagName.toLowerCase()} «${el.textContent?.trim().slice(0, 40)}»`;
      // Inline boxes have no client width: their block is checked below.
      if (style.display !== 'inline' && el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1) out.push(`${label} ${el.scrollWidth}>${el.clientWidth}`);
      if (style.textOverflow === 'ellipsis' || style.webkitLineClamp !== 'none') out.push(`${label} truncating style`);
      // Cut by an ancestor that hides overflow.
      const box = el.getBoundingClientRect();
      for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
        const ps = getComputedStyle(p);
        // A row that slides sideways hides its last words; only named regions (tables, boards) may.
        if (/auto|scroll/.test(ps.overflowX) && p.scrollWidth > p.clientWidth + 1 && p.getAttribute('role') !== 'region') out.push(`${label} in a row that slides sideways`);
        if (ps.overflowX !== 'hidden' && ps.overflowX !== 'clip') continue;
        const pb = p.getBoundingClientRect();
        if (box.width > 0 && (box.left < pb.left - 1 || box.right > pb.right + 1)) out.push(`${label} cut by ancestor`);
      }
    }
    return [...new Set(out)];
  });
}

export async function expectNothingClipped(page: Page, where: string): Promise<void> {
  expect(await clippedText(page), `clipped text on ${where}`).toEqual([]);
}
