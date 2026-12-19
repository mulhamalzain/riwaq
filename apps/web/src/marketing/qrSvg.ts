/**
 * Minimal client-side QR Code SVG generator (Versions 1-4, Byte mode, ECC Level L).
 * Runs 100% in the browser with zero network calls or external dependencies.
 */

const GF_EXP = new Uint8Array(512);
const GF_LOG = new Uint8Array(256);
(() => {
  let x = 1;
  for (let i = 0; i < 255; i += 1) {
    GF_EXP[i] = x;
    GF_LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;
  }
  for (let i = 255; i < 512; i += 1) GF_EXP[i] = GF_EXP[i - 255];
})();

function gfMul(a: number, b: number): number {
  return a === 0 || b === 0 ? 0 : GF_EXP[GF_LOG[a] + GF_LOG[b]];
}

function rsGenerator(degree: number): Uint8Array {
  let poly = new Uint8Array([1]);
  for (let i = 0; i < degree; i += 1) {
    const next = new Uint8Array(poly.length + 1);
    const factor = GF_EXP[i];
    for (let j = 0; j < poly.length; j += 1) {
      next[j] ^= poly[j];
      next[j + 1] ^= gfMul(poly[j], factor);
    }
    poly = next;
  }
  return poly;
}

function rsEncode(data: Uint8Array, ecCount: number): Uint8Array {
  const gen = rsGenerator(ecCount);
  const res = new Uint8Array(data.length + ecCount);
  res.set(data);
  for (let i = 0; i < data.length; i += 1) {
    const coef = res[i];
    if (coef !== 0) {
      for (let j = 0; j < gen.length; j += 1) {
        res[i + j] ^= gfMul(gen[j], coef);
      }
    }
  }
  return res.slice(data.length);
}

// Version 1..4 ECC-L capacities (data codewords, ec codewords)
const VERSIONS = [
  { version: 1, size: 21, dataBytes: 19, ecBytes: 7, align: [] as number[] },
  { version: 2, size: 25, dataBytes: 34, ecBytes: 10, align: [6, 18] },
  { version: 3, size: 29, dataBytes: 55, ecBytes: 15, align: [6, 22] },
  { version: 4, size: 33, dataBytes: 80, ecBytes: 20, align: [6, 26] },
];

function placeFinder(grid: Int8Array, size: number, r0: number, c0: number) {
  for (let dr = -1; dr <= 7; dr += 1) {
    for (let dc = -1; dc <= 7; dc += 1) {
      const r = r0 + dr;
      const c = c0 + dc;
      if (r < 0 || c < 0 || r >= size || c >= size) continue;
      const inBorder = dr === 0 || dr === 6 || dc === 0 || dc === 6;
      const inCore = dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4;
      const inSep = dr === -1 || dr === 7 || dc === -1 || dc === 7;
      grid[r * size + c] = !inSep && (inBorder || inCore) ? 1 : 0;
    }
  }
}

function placeAlignment(grid: Int8Array, size: number, r0: number, c0: number) {
  for (let dr = -2; dr <= 2; dr += 1) {
    for (let dc = -2; dc <= 2; dc += 1) {
      const r = r0 + dr;
      const c = c0 + dc;
      const dark = Math.abs(dr) === 2 || Math.abs(dc) === 2 || (dr === 0 && dc === 0);
      grid[r * size + c] = dark ? 1 : 0;
    }
  }
}

function encodeBits(bytes: Uint8Array, dataBytes: number): Uint8Array {
  const bits: number[] = [];
  const push = (val: number, len: number) => {
    for (let i = len - 1; i >= 0; i -= 1) bits.push((val >> i) & 1);
  };
  push(0b0100, 4); // Byte mode
  push(bytes.length, 8);
  for (const b of bytes) push(b, 8);
  const maxBits = dataBytes * 8;
  for (let i = 0; i < 4 && bits.length < maxBits; i += 1) bits.push(0);
  while (bits.length % 8 !== 0) bits.push(0);
  const out = new Uint8Array(dataBytes);
  for (let i = 0; i < bits.length; i += 8) {
    let v = 0;
    for (let j = 0; j < 8; j += 1) v = (v << 1) | (bits[i + j] ?? 0);
    out[i >> 3] = v;
  }
  const pads = [0xec, 0x11];
  for (let idx = bits.length >> 3, p = 0; idx < dataBytes; idx += 1, p ^= 1) {
    out[idx] = pads[p];
  }
  return out;
}

export function buildQrMatrix(text: string): { size: number; modules: boolean[] } {
  const raw = new TextEncoder().encode(text.trim() || 'https://riwaq.sa');
  const spec = VERSIONS.find((v) => v.dataBytes >= raw.length + 2) ?? VERSIONS[VERSIONS.length - 1];
  const payload = raw.slice(0, spec.dataBytes - 2);
  const data = encodeBits(payload, spec.dataBytes);
  const ec = rsEncode(data, spec.ecBytes);
  const stream = new Uint8Array(data.length + ec.length);
  stream.set(data);
  stream.set(ec, data.length);

  const size = spec.size;
  const grid = new Int8Array(size * size).fill(-1);

  placeFinder(grid, size, 0, 0);
  placeFinder(grid, size, 0, size - 7);
  placeFinder(grid, size, size - 7, 0);

  if (spec.align.length === 2) {
    placeAlignment(grid, size, spec.align[1], spec.align[1]);
  }

  for (let i = 8; i < size - 8; i += 1) {
    if (grid[6 * size + i] === -1) grid[6 * size + i] = i % 2 === 0 ? 1 : 0;
    if (grid[i * size + 6] === -1) grid[i * size + 6] = i % 2 === 0 ? 1 : 0;
  }
  grid[(4 * spec.version + 9) * size + 8] = 1; // Dark module

  // Reserve format info areas
  for (let i = 0; i < 9; i += 1) {
    if (grid[8 * size + i] === -1) grid[8 * size + i] = 0;
    if (grid[i * size + 8] === -1) grid[i * size + 8] = 0;
  }
  for (let i = size - 8; i < size; i += 1) {
    if (grid[8 * size + i] === -1) grid[8 * size + i] = 0;
    if (grid[i * size + 8] === -1) grid[i * size + 8] = 0;
  }

  // Place data bits (mask 0: (r + c) % 2 === 0)
  let bitIdx = 0;
  const totalBits = stream.length * 8;
  let dir = -1;
  for (let col = size - 1; col > 0; col -= 2) {
    if (col === 6) col -= 1;
    for (let step = 0; step < size; step += 1) {
      const r = dir === -1 ? size - 1 - step : step;
      for (const c of [col, col - 1]) {
        if (grid[r * size + c] !== -1) continue;
        let bit = 0;
        if (bitIdx < totalBits) {
          bit = (stream[bitIdx >> 3] >> (7 - (bitIdx & 7))) & 1;
          bitIdx += 1;
        }
        if ((r + c) % 2 === 0) bit ^= 1;
        grid[r * size + c] = bit;
      }
    }
    dir = -dir;
  }

  // Format info for ECC L (01) + Mask 0 (000) -> 0x77c4
  const fmt = 0x77c4;
  for (let i = 0; i < 15; i += 1) {
    const bit = (fmt >> (14 - i)) & 1;
    if (i < 6) grid[8 * size + i] = bit;
    else if (i < 8) grid[8 * size + i + 1] = bit;
    else grid[(14 - i) * size + 8] = bit;

    if (i < 8) grid[(size - 1 - i) * size + 8] = bit;
    else grid[8 * size + (size - 15 + i)] = bit;
  }

  return { size, modules: Array.from(grid, (v) => v === 1) };
}

export function qrSvgMarkup(text: string): string {
  const { size, modules } = buildQrMatrix(text);
  const quiet = 2;
  const full = size + quiet * 2;
  const rects: string[] = [];
  for (let r = 0; r < size; r += 1) {
    for (let c = 0; c < size; c += 1) {
      if (modules[r * size + c]) {
        rects.push(`<rect x="${c + quiet}" y="${r + quiet}" width="1" height="1"/>`);
      }
    }
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${full} ${full}" shape-rendering="crispEdges"><rect width="${full}" height="${full}" fill="white"/><g fill="black">${rects.join('')}</g></svg>`;
}
