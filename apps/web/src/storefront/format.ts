const EASTERN = ['٠', '١', '٢', '٣', '٤', '٥', '٦', '٧', '٨', '٩'] as const;

/** Convert Western digits (0-9) to Eastern Arabic numerals (٠-٩) for the public menu only. */
export function toEasternDigits(text: string): string {
  return text.replace(/[0-9]/g, (d) => EASTERN[Number(d)] ?? d);
}

/** Format halalas as «12.50» (or «١٢.٥٠» when Eastern numerals are enabled). */
export function formatPublicPrice(halalas: number, eastern: boolean): string {
  const formatted = (halalas / 100).toFixed(2);
  return eastern ? toEasternDigits(formatted) : formatted;
}

/** Format an integer count in Western or Eastern Arabic numerals. */
export function formatPublicNumber(value: number, eastern: boolean): string {
  const text = String(value);
  return eastern ? toEasternDigits(text) : text;
}
