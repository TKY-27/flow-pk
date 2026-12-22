import { readdirSync, readFileSync } from 'node:fs';
import { brotliDecompressSync } from 'node:zlib';
import { describe, expect, it } from 'vitest';
import world from '../../src/game/story/world.json';
import { LANGS, type Lang } from '../../src/ui/contract';
import { clock, LANG_NAMES, TABLES, text, type Key } from '../../src/ui/i18n';

const KEYS = Object.keys(TABLES.en) as Key[];
/** Values and key caps a string needs. The plural form is an English matter. */
const slots = (s: string): string[] => [...s.matchAll(/\{(@?\w+)(\|)?/g)].filter((m) => !m[2]).map((m) => m[1] as string).sort();

/** Characters a shipped WOFF2 really has a glyph for, read from its own `cmap`. */
function covered(file: string): Set<number> {
  const b = readFileSync(file);
  const count = b.readUInt16BE(12);
  let p = 48, offset = 0, at = -1;
  const varint = (): number => {
    let v = 0;
    for (;;) {
      const x = b[p++] as number;
      v = v * 128 + (x & 127);
      if (!(x & 128)) return v;
    }
  };
  for (let i = 0; i < count; i++) {
    const flags = b[p++] as number, tag = flags & 63;
    if (tag === 63) p += 4;
    const size = varint();
    // `glyf` (10) and `loca` (11) are transformed unless marked 3; other tables are when marked at all.
    const transformed = tag === 10 || tag === 11 ? flags >> 6 !== 3 : flags >> 6 !== 0;
    const stored = transformed ? varint() : size;
    if (tag === 0) at = offset;
    offset += stored;
  }
  const t = brotliDecompressSync(b.subarray(p, p + b.readUInt32BE(20))).subarray(at);
  const out = new Set<number>();
  for (let i = 0; i < t.readUInt16BE(2); i++) {
    const s = t.subarray(t.readUInt32BE(4 + i * 8 + 4));
    if (s.readUInt16BE(0) === 12) {
      for (let g = 0; g < s.readUInt32BE(12); g++) for (let c = s.readUInt32BE(16 + g * 12); c <= s.readUInt32BE(20 + g * 12); c++) out.add(c);
    } else if (s.readUInt16BE(0) === 4) {
      const n = s.readUInt16BE(6);
      for (let g = 0; g < n; g += 2) for (let c = s.readUInt16BE(16 + n + g); c <= s.readUInt16BE(14 + g) && c < 0xffff; c++) out.add(c);
    }
  }
  return out;
}

/** Everything the game may print in a language: the interface, the dialogue and the papers. */
function printed(lang: Lang): string {
  const prefix = { en: 'en ', ja: 'ja ', 'zh-Hans': 'cn ', 'zh-Hant': 'tw ' }[lang];
  const dir = 'docs/story/lines/';
  const lines = readdirSync(dir).filter((f) => f.endsWith('.txt')).flatMap((f) => readFileSync(dir + f, 'utf8').split('\n')).filter((l) => l.startsWith(prefix)).map((l) => l.slice(3));
  const papers: string[] = [];
  JSON.stringify(world, (k, v: unknown) => {
    if (k === lang && typeof v === 'string') papers.push(v);
    return v;
  });
  return [...Object.values(TABLES[lang]), ...lines, ...papers].join('');
}

describe('strings', () => {
  it.each(LANGS)('%s fills the same slots as English', (lang) => {
    const wrong = KEYS.filter((k) => slots(TABLES[lang][k]).join() !== slots(TABLES.en[k]).join());
    expect(wrong).toEqual([]);
  });

  it.each(LANGS)('%s has a glyph for every character the game prints', (lang) => {
    const has = covered('public/assets/fonts/archivo.woff2');
    if (lang !== 'en') for (const c of covered(`public/assets/fonts/noto-${lang}.woff2`)) has.add(c);
    const missing = [...new Set(printed(lang))].filter((c) => c > ' ' && !has.has(c.codePointAt(0) as number));
    expect(missing).toEqual([]);
  });

  it('can write the name of each language before its whole font is loaded', () => {
    for (const lang of LANGS.filter((l) => l !== 'en')) {
      const has = covered(`public/assets/fonts/name-${lang}.woff2`);
      expect([...LANG_NAMES[lang]].filter((c) => !has.has(c.codePointAt(0) as number))).toEqual([]);
    }
  });

  it('formats values for the language and refuses a string without them', () => {
    expect(text('en', 'score.length', { n: 1786 })).toBe('1,786 m of roofs');
    expect(text('ja', 'mark.fall', { n: 5.6 })).toBe('5.6 m 落下');
    expect(() => text('en', 'score.length')).toThrow(/Missing value/);
  });

  it('leaves key caps for the caller', () => {
    expect(text('ja', 'prompt.balance')).toContain('{@sprint}');
  });

  it('shows times that never run ahead of the run', () => {
    expect([0, 59.99, 60, 754.32, 3600].map(clock)).toEqual(['0:00.0', '0:59.9', '1:00.0', '12:34.3', '60:00.0']);
  });
});
