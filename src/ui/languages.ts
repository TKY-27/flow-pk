import { LANGS } from './contract';
import { h } from './dom';
import { LANG_NAMES } from './i18n';
import type { Settings } from './settings';

/** The four languages in their own words, one step from the title. */
export function languages(s: { settings: Settings; set(change: Partial<Settings>): void }): HTMLElement {
  return h('div', { class: 'languages' }, ...LANGS.map((l) =>
    h('button', { type: 'button', lang: l, 'aria-pressed': String(l === s.settings.lang), 'data-nav': '', 'data-id': `lang-${l}`, onclick: () => s.set({ lang: l }) }, LANG_NAMES[l])));
}
