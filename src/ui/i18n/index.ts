import type { Lang } from '../contract';
import { en, type Key, type Table } from './en';
import { ja } from './ja';
import { zhHans } from './zh-Hans';
import { zhHant } from './zh-Hant';

export type { Key } from './en';

export const TABLES: Readonly<Record<Lang, Table>> = { en, ja, 'zh-Hans': zhHans, 'zh-Hant': zhHant };
/** Each language in its own words, for the language list. */
export const LANG_NAMES: Readonly<Record<Lang, string>> = { en: 'English', ja: '日本語', 'zh-Hans': '简体中文', 'zh-Hant': '繁體中文' };

export type Values = Readonly<Record<string, string | number>>;

const numbers = new Map<string, Intl.NumberFormat>();
export function number(lang: Lang, value: number, digits = 0): string {
  const key = `${lang}${digits}`;
  let f = numbers.get(key);
  if (!f) numbers.set(key, (f = new Intl.NumberFormat(lang, { minimumFractionDigits: digits, maximumFractionDigits: digits })));
  return f.format(value);
}

/** `{@action}` tokens survive as written, so the caller can put a key cap in their place. */
export function text(lang: Lang, key: Key, values: Values = {}): string {
  return TABLES[lang][key].replace(/\{(\w+)(?:\|([^|}]*)\|([^}]*))?\}/g, (_, name: string, one?: string, other?: string) => {
    const v = values[name];
    if (v === undefined) throw new Error(`Missing value "${name}" for "${key}"`);
    if (one !== undefined) return new Intl.PluralRules(lang).select(Number(v)) === 'one' ? one : (other as string);
    return typeof v === 'number' ? number(lang, v, Number.isInteger(v) ? 0 : 1) : v;
  });
}

/** 754.32 becomes 12:34.3. */
export function clock(seconds: number): string {
  const tenths = Math.floor(Math.max(0, seconds) * 10);
  const s = Math.floor(tenths / 10) % 60;
  return `${Math.floor(tenths / 600)}:${String(s).padStart(2, '0')}.${tenths % 10}`;
}
