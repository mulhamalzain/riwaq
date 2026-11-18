/**
 * Arabic search normalization (PRD 7.1): remove diacritics and tatweel, unify alef forms,
 * taa marbuta -> haa, alef maqsura -> yaa, Arabic-Indic digits -> western.
 */
const DIACRITICS = /[ً-ْٰـ]/g;

export function normalizeArabic(text: string): string {
  return text
    .replace(DIACRITICS, '')
    .replace(/[أإآٱ]/g, 'ا')
    .replace(/ة/g, 'ه')
    .replace(/ى/g, 'ي')
    .replace(/ؤ/g, 'و')
    .replace(/ئ/g, 'ي')
    .replace(/[٠-٩]/g, (d) => String('٠١٢٣٤٥٦٧٨٩'.indexOf(d)))
    .replace(/\s+/g, ' ')
    .trim()
    .toLowerCase();
}

export function matches(haystack: string, query: string): boolean {
  const q = normalizeArabic(query);
  return q === '' || normalizeArabic(haystack).includes(q);
}
