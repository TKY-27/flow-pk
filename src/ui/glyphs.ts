import { h, svg } from './dom';
import type { Lang } from './contract';
import type { Action, Bindings } from './bindings';

export type Device = 'desk' | 'xbox' | 'playstation' | 'nintendo';

/** Which drawings to use for a connected pad. Unknown pads follow the Xbox layout, as the standard mapping does. */
export const padKind = (id: string): Exclude<Device, 'desk'> =>
  /054c|dualsense|dualshock|playstation/i.test(id) ? 'playstation' : /057e|nintendo|switch|joy-con/i.test(id) ? 'nintendo' : 'xbox';

const NAMED: Record<string, string | Partial<Record<Lang, string>>> = {
  Space: { en: 'Space', ja: 'スペース', 'zh-Hans': '空格', 'zh-Hant': '空白鍵' },
  ShiftLeft: 'Shift', ShiftRight: 'Shift', ControlLeft: 'Ctrl', ControlRight: 'Ctrl', AltLeft: 'Alt', AltRight: 'Alt',
  Escape: 'Esc', Enter: 'Enter', Tab: 'Tab', Backspace: 'Back', CapsLock: 'Caps', ArrowUp: '↑', ArrowDown: '↓', ArrowLeft: '←', ArrowRight: '→',
  MetaLeft: 'Cmd', MetaRight: 'Cmd', Backquote: '`', Minus: '-', Equal: '=', BracketLeft: '[', BracketRight: ']', Backslash: '\\',
  Semicolon: ';', Quote: "'", Comma: ',', Period: '.', Slash: '/',
};

let layout: ReadonlyMap<string, string> | null = null;
/** Letters as printed on the player's own keyboard, where the browser tells. Resolves when labels are final. */
export async function readKeyboardLayout(): Promise<void> {
  const keyboard = (navigator as { keyboard?: { getLayoutMap(): Promise<ReadonlyMap<string, string>> } }).keyboard;
  layout = (await keyboard?.getLayoutMap().catch(() => null)) ?? null;
}

export function keyName(code: string, lang: Lang): string {
  const named = NAMED[code];
  if (typeof named === 'string') return layout?.get(code)?.toUpperCase() ?? named;
  if (named) return named[lang] ?? code;
  return layout?.get(code)?.toUpperCase() ?? code.replace(/^(Key|Digit|Numpad)/, '');
}

const MOUSE = ['M4 12V9.5A6.5 6.5 0 0 1 10.5 3H11V12Z', 'M9.5 5H12.5V11H9.5Z', 'M18 12V9.5A6.5 6.5 0 0 0 11.5 3H11V12Z'];
const mouse = (part: string): SVGSVGElement =>
  svg(`<svg class="glyph" viewBox="0 0 22 30" aria-hidden="true"><path d="M11 2a8 8 0 0 1 8 8v10a8 8 0 0 1-16 0V10a8 8 0 0 1 8-8Z" fill="none" stroke="currentColor" stroke-width="2"/>${part}</svg>`);
const mouseButton = (n: number): SVGSVGElement => mouse(MOUSE[n === 1 ? 1 : n === 2 ? 2 : 0] ? `<path d="${MOUSE[n === 1 ? 1 : n === 2 ? 2 : 0]}" fill="currentColor"/>` : '');
const mouseMove = (): SVGSVGElement => svg('<svg class="glyph wide" viewBox="0 0 38 30" aria-hidden="true"><path d="M19 4a7 7 0 0 1 7 7v8a7 7 0 0 1-14 0v-8a7 7 0 0 1 7-7Z" fill="none" stroke="currentColor" stroke-width="2"/><path d="M7 10 1 15l6 5zM31 10l6 5-6 5z" fill="currentColor"/></svg>');
const stick = (letter: string): SVGSVGElement => svg(`<svg class="glyph" viewBox="0 0 30 30" aria-hidden="true"><circle cx="15" cy="15" r="13" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="15" cy="15" r="8.5" fill="currentColor"/><text x="15" y="19.2" text-anchor="middle" font-size="12" font-weight="700" class="cut">${letter}</text></svg>`);

const SHAPES = ['M9 9 21 21M21 9 9 21', 'M15 8.5a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13Z', 'M9.5 9.5h11v11h-11Z', 'M15 8 22 20.5H8Z'];
const FACE: Record<Exclude<Device, 'desk' | 'playstation'>, string[]> = { xbox: ['A', 'B', 'X', 'Y'], nintendo: ['B', 'A', 'Y', 'X'] };
const SHOULDER: Record<Exclude<Device, 'desk'>, string[]> = {
  xbox: ['LB', 'RB', 'LT', 'RT', 'View', 'Menu', 'LS', 'RS'],
  playstation: ['L1', 'R1', 'L2', 'R2', 'Create', 'Options', 'L3', 'R3'],
  nintendo: ['L', 'R', 'ZL', 'ZR', '−', '+', 'LS', 'RS'],
};
const ARMS = ['M11 3h8v8h-8Z', 'M11 19h8v8h-8Z', 'M3 11h8v8H3Z', 'M19 11h8v8h-8Z'];

export function padName(button: number, kind: Exclude<Device, 'desk'>): string {
  if (button < 4) return kind === 'playstation' ? (['Cross', 'Circle', 'Square', 'Triangle'][button] as string) : (FACE[kind][button] as string);
  if (button < 12) return SHOULDER[kind][button - 4] as string;
  return button < 16 ? (['Up', 'Down', 'Left', 'Right'][button - 12] as string) : 'Home';
}

function padButton(button: number, kind: Exclude<Device, 'desk'>): Element {
  if (button < 4) {
    const mark = kind === 'playstation'
      ? `<path d="${SHAPES[button]}" class="cut-line"/>`
      : `<text x="15" y="20.4" text-anchor="middle" font-size="15" font-weight="700" class="cut">${FACE[kind][button]}</text>`;
    return svg(`<svg class="glyph" viewBox="0 0 30 30" aria-hidden="true"><circle cx="15" cy="15" r="14" fill="currentColor"/>${mark}</svg>`);
  }
  if (button >= 12 && button < 16)
    return svg(`<svg class="glyph" viewBox="0 0 30 30" aria-hidden="true"><path d="M11 3h8v8h8v8h-8v8h-8v-8H3v-8h8Z" fill="none" stroke="currentColor" stroke-width="2"/><path d="${ARMS[button - 12]}" fill="currentColor"/></svg>`);
  return h('kbd', null, padName(button, kind));
}

/** One key, mouse button or pad button as it looks on the device. */
export function inputGlyph(input: string | number | null, device: Device, lang: Lang): Element {
  if (input === null) return h('span', { class: 'unbound' }, '–');
  if (typeof input === 'number') return padButton(input, device === 'desk' ? 'xbox' : device);
  if (/^Mouse\d$/.test(input)) return Number(input[5]) < 3 ? mouseButton(Number(input[5])) : h('kbd', null, `M${Number(input[5]) + 1}`);
  return h('kbd', null, keyName(input, lang));
}

/** Spoken form of the same input, for labels that a screen reader announces. */
export const inputName = (input: string | number | null, device: Device, lang: Lang): string =>
  input === null ? '–' : typeof input === 'number' ? padName(input, device === 'desk' ? 'xbox' : device) : /^Mouse\d$/.test(input) ? `Mouse ${Number(input[5]) + 1}` : keyName(input, lang);

/** The glyphs for an action on the device in use. `move` and `look` stand for all four directions. */
export function actionGlyph(action: Action | 'move' | 'look', bindings: Bindings, device: Device, lang: Lang): Element {
  if (action === 'look') return device === 'desk' ? mouseMove() : stick('R');
  if (action === 'move') {
    if (device !== 'desk') return stick('L');
    return h('span', { class: 'keys' }, ...(['forward', 'left', 'back', 'right'] as const).map((a) => inputGlyph(bindings.desk[a], device, lang)));
  }
  return inputGlyph(device === 'desk' ? bindings.desk[action] : bindings.pad[action], device, lang);
}

/** Text with `{@action}` tokens turned into glyphs. */
export function withGlyphs(source: string, bindings: Bindings, device: Device, lang: Lang): (Element | string)[] {
  return source.split(/\{@(\w+)\}/).map((part, i) => (i % 2 ? actionGlyph(part as Action, bindings, device, lang) : part)).filter((p) => p !== '');
}
