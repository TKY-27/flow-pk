import { h, levelMark } from './dom';
import type { NavKey } from './nav';

/** A focusable line of a menu. `data-nav` puts it in the reach of arrow keys and pads; `data-id` brings the focus back after a redraw. */
export interface Row {
  el: HTMLElement;
  /** Answers left and right, and `choose` where that means something. True when handled. */
  key?(key: NavKey): boolean;
}

/** Rows by the element that takes the focus, so navigation can ask the focused one first. */
export const ROWS = new WeakMap<Element, Row>();

const frame = (id: string, ...children: (Node | false)[]): HTMLElement => h('div', { class: 'row', 'data-row': id }, levelMark(), ...children);

function register(focus: HTMLElement, id: string, row: Row): Row {
  focus.dataset.nav = '';
  focus.dataset.id = id;
  ROWS.set(focus, row);
  return row;
}

/** A line that does something. */
export function action(id: string, label: string, choose: () => void, value: string | Node = '', cls = ''): Row {
  const button = h('button', { type: 'button', class: `choose ${cls}`, onclick: choose }, h('span', { class: 'label' }, label), value !== '' && h('span', { class: 'value' }, value));
  return register(button, id, { el: frame(id, button) });
}

/** One of a few values, all visible. */
export function choice<T extends string>(id: string, label: string, options: readonly { value: T; label: string }[], get: () => T, set: (v: T) => void): Row {
  const name = h('span', { class: 'label', id: `l-${id}` }, label);
  const items = options.map((o) => h('span', { role: 'option', id: `o-${id}-${o.value}`, class: 'option', onclick: () => pick(o.value) }, o.label));
  const list = h('div', { class: 'options', role: 'listbox', tabIndex: 0, 'aria-labelledby': name.id, 'aria-orientation': 'horizontal' }, ...items);
  const draw = (): void => {
    options.forEach((o, i) => items[i]?.setAttribute('aria-selected', String(o.value === get())));
    list.setAttribute('aria-activedescendant', `o-${id}-${get()}`);
  };
  const pick = (v: T): void => {
    if (v !== get()) set(v);
    draw();
  };
  draw();
  const move = (by: number, around: boolean): boolean => {
    const i = options.findIndex((o) => o.value === get()) + by;
    const next = options[around ? (i + options.length) % options.length : Math.min(options.length - 1, Math.max(0, i))];
    if (next) pick(next.value);
    return true;
  };
  return register(list, id, { el: frame(id, name, list), key: (k) => (k === 'left' ? move(-1, false) : k === 'right' ? move(1, false) : k === 'choose' ? move(1, true) : false) });
}

export function toggle(id: string, label: string, words: { on: string; off: string }, get: () => boolean, set: (v: boolean) => void): Row {
  return choice(id, label, [{ value: 'off', label: words.off }, { value: 'on', label: words.on }], () => (get() ? 'on' : 'off'), (v) => set(v === 'on'));
}

/** A number on a line, with the level mark as its handle. */
export function range(id: string, label: string, limits: { min: number; max: number; step: number }, get: () => number, set: (v: number) => void, format: (v: number) => string): Row {
  const name = h('span', { class: 'label', id: `l-${id}` }, label);
  const shown = h('output', { class: 'value' });
  const input = h('input', { type: 'range', min: String(limits.min), max: String(limits.max), step: String(limits.step), 'aria-labelledby': name.id });
  const draw = (): void => {
    const v = get();
    input.value = String(v);
    shown.textContent = format(v);
    input.setAttribute('aria-valuetext', format(v));
    input.style.setProperty('--at', String((v - limits.min) / (limits.max - limits.min)));
  };
  const write = (v: number): void => {
    // Steps of a tenth would otherwise collect rounding errors.
    const clean = Math.round(Math.min(limits.max, Math.max(limits.min, v)) / limits.step) * limits.step;
    if (Math.abs(clean - get()) > 1e-6) set(Number(clean.toFixed(3)));
    draw();
  };
  input.addEventListener('input', () => write(input.valueAsNumber));
  draw();
  return register(input, id, { el: frame(id, name, h('div', { class: 'range' }, input), shown), key: (k) => (k === 'left' || k === 'right' ? (write(get() + (k === 'left' ? -1 : 1) * limits.step), true) : false) });
}
