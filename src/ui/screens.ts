import world from '../game/story/world.json';
import { ACTIONS, bind, DEFAULT_BINDINGS, PAD_ACTIONS, type Action } from './bindings';
import { DIFFICULTIES, LANGS, type Difficulty, type Lang, type RouteMark, type RunResult, type UiCommand, type UiHost } from './contract';
import { CREDITS } from './credits';
import { h, levelMark, logo } from './dom';
import { longSection, markerColour, plan } from './drawing';
import { inputGlyph, inputName, withGlyphs, type Device } from './glyphs';
import { subtitle } from './hud';
import { clock, LANG_NAMES, number, text, type Key, type Values } from './i18n';
import { languages } from './languages';
import { section, type RoofMap } from './map';
import type { NavKey } from './nav';
import { action, choice, range, toggle, type Row } from './rows';
import type { Runs, StoredRun } from './runs';
import { CHOICES, DEFAULTS, other, RANGES, type Settings } from './settings';

export type ScreenName = 'title' | 'difficulty' | 'runner' | 'settings' | 'controls' | 'runs' | 'credits' | 'pause' | 'score' | 'memory';
const PAGES = ['picture', 'motion', 'help', 'input', 'subtitles', 'sound', 'language'] as const;
export type Page = (typeof PAGES)[number];

/** What a screen may ask of the interface around it. */
export interface Shell {
  readonly host: UiHost;
  readonly settings: Settings;
  readonly lang: Lang;
  readonly device: Device;
  readonly map: RoofMap | null;
  readonly runs: Runs;
  readonly u: number;
  /** Seconds of the run that is paused. */
  readonly runTime: number;
  /** Choices that outlive a redraw but not the session. */
  readonly memory: { runner: string; difficulty: Difficulty; page: Page; result: { run: RunResult; before: StoredRun | null } | null; runsOf: Difficulty };
  t(key: Key, values?: Values): string;
  set(change: Partial<Settings>): void;
  open(name: ScreenName): void;
  back(): void;
  redraw(): void;
  send(command: UiCommand): void;
  start(command: Extract<UiCommand, { type: 'start' | 'restart' }>): void;
  /** Takes the next key or button instead of navigating. The promise gives null when it was cancelled. */
  capture(device: 'desk' | 'pad', tick: (secondsLeft: number) => void): Promise<string | number | null>;
}

export interface Screen {
  /** Width of the sheet in design units; the whole screen when null. */
  width: number | null;
  body: Node[];
  /** `data-id` of the line that has the focus first. */
  focus: string;
  key?(key: NavKey): boolean;
  /** Called when a line gets the focus. */
  focused?(id: string): void;
}

const heading = (words: string): HTMLElement => h('h1', { tabIndex: -1 }, words);
const column = (cls: string, rows: readonly Row[]): HTMLElement => h('div', { class: `rows ${cls}`, 'data-col': '' }, ...rows.map((r) => r.el));

/** Bottom line of a sheet: what the keys do here, on the device in the player's hand. */
function foot(s: Shell, ...items: [desk: string, pad: number, label: string, act: () => void][]): HTMLElement {
  return h('footer', null, ...items.map(([desk, pad, label, act]) =>
    h('button', { type: 'button', tabIndex: -1, class: 'hint', onclick: act }, inputGlyph(s.device === 'desk' ? desk : pad, s.device, s.lang), h('span', null, label))));
}
const backHint = (s: Shell): [string, number, string, () => void] => ['Escape', 1, s.t('common.back'), () => s.back()];

function title(s: Shell): Screen {
  const best = s.runs[s.memory.difficulty][0];
  const runner = s.host.runners.find((r) => r.id === s.memory.runner);
  return {
    width: 600,
    focus: 'run',
    body: [
      logo(),
      h('nav', { 'aria-label': s.t('aria.menu') }, column('menu', [
        action('run', s.t('menu.run'), () => s.open('difficulty'), best ? clock(best.time) : ''),
        action('runner', s.t('menu.runner'), () => s.open('runner'), runner?.name ?? ''),
        action('settings', s.t('menu.settings'), () => s.open('settings')),
        action('controls', s.t('menu.controls'), () => s.open('controls')),
        action('runs', s.t('menu.runs'), () => s.open('runs')),
        action('credits', s.t('menu.credits'), () => s.open('credits')),
      ])),
      languages(s),
      h('p', { class: 'place' }, s.t('menu.place')),
    ],
  };
}

function difficulty(s: Shell): Screen {
  const facts = h('dl', { class: 'facts' });
  const draw = (id: string): void => {
    const f = s.host.difficulties[id as Difficulty];
    if (!f) return;
    if (id === 'free') return facts.replaceChildren(h('div', { class: 'alone' }, h('dd', null, s.t('difficulty.free.note'))));
    const lines: [Key, string][] = [
      ['difficulty.pursuers', s.t('difficulty.pursuers.value', { n: f.pursuers })],
      ['difficulty.sight', s.t('common.seconds', { n: number(s.lang, f.sight, 1) })],
      ['difficulty.hits', number(s.lang, f.hits)],
      ['difficulty.hold', clock(f.hold).slice(0, -2)], // whole seconds
    ];
    facts.replaceChildren(...lines.map(([k, v]) => h('div', null, h('dt', null, s.t(k)), h('dd', null, v))));
  };
  return {
    width: 600,
    focus: s.memory.difficulty,
    focused: draw,
    body: [
      heading(s.t('difficulty.title')),
      column('menu', DIFFICULTIES.map((d) => action(d, s.t(`difficulty.${d}`), () => {
        s.memory.difficulty = d;
        s.start({ type: 'start', difficulty: d, runner: s.memory.runner });
      }))),
      facts,
      h('p', { class: 'note' }, s.t('difficulty.same')),
      foot(s, backHint(s)),
    ],
  };
}

function runner(s: Shell): Screen {
  const group = (body: 'woman' | 'man', label: Key): Node[] => {
    const rows = s.host.runners.filter((r) => r.body === body).map((r) => action(r.id, r.name, () => {
      s.memory.runner = r.id;
      s.back();
    }, r.id === s.memory.runner ? s.t('runner.selected') : ''));
    return [h('h2', null, s.t(label)), ...rows.map((r) => r.el)];
  };
  return {
    width: 600,
    focus: s.memory.runner,
    focused: (id) => s.send({ type: 'show-runner', runner: id }),
    body: [
      heading(s.t('runner.title')),
      h('div', { class: 'rows list', 'data-col': '' }, ...group('woman', 'runner.women'), ...group('man', 'runner.men')),
      h('p', { class: 'note' }, s.t('runner.note')),
      foot(s, backHint(s)),
    ],
  };
}

type Texts = Exclude<keyof Settings, 'lang' | 'bindings'>;

function settingsRows(s: Shell, page: Page): Row[] {
  const v = s.settings;
  const words = { on: s.t('common.on'), off: s.t('common.off') };
  const pick = <K extends 'view' | 'quality' | 'headMotion' | 'reducedMotion' | 'assistance' | 'aimAssist' | 'marker' | 'curve' | 'subtitleSize' | 'subtitleBackground' | 'output'>(key: K): Row =>
    choice<string>(key, s.t(key), CHOICES[key].map((value) => ({ value, label: s.t(`${key}.${value}` as Key) })), () => s.settings[key], (value) => s.set({ [key]: value }));
  const press = (key: 'crouch'): Row =>
    choice(key, s.t(key), CHOICES.press.map((value) => ({ value, label: s.t(`press.${value}`) })), () => s.settings[key], (value) => s.set({ [key]: value }));
  const flag = (key: Texts & ('dynamicResolution' | 'prompts' | 'ghost' | 'invertMouse' | 'invertStick' | 'subtitles' | 'speakerNames')): Row => toggle(key, s.t(key), words, () => s.settings[key], (value) => s.set({ [key]: value }));
  const amount = (key: keyof typeof RANGES, format: (n: number) => string = (n) => number(s.lang, n)): Row => range(key, s.t(key), RANGES[key], () => s.settings[key], (value) => s.set({ [key]: value }), format);
  const signed = (n: number): string => `${n > 0.01 ? '+' : n < -0.01 ? '−' : '±'}${number(s.lang, Math.abs(n), 1)}`;
  const twice = (n: number): string => number(s.lang, n, 2);
  switch (page) {
    case 'picture': return [pick('view'), pick('quality'), flag('dynamicResolution'), amount('fov', (n) => s.t('common.degrees', { n })), amount('exposure', signed)];
    case 'motion': return [pick('headMotion'), amount('cameraShake'), amount('motionBlur'), pick('reducedMotion')];
    case 'help': return [pick('assistance'), pick('aimAssist'), flag('prompts'), pick('marker'), flag('ghost')];
    case 'input': return [press('crouch'), amount('mouseSensitivity', twice), flag('invertMouse'), amount('stickSensitivity', twice), pick('curve'), flag('invertStick')];
    case 'subtitles': return [flag('subtitles'), pick('subtitleSize'), pick('subtitleBackground'), flag('speakerNames')];
    case 'sound': return [amount('master'), amount('voice'), amount('effects'), amount('ambience'), amount('music'), amount('interface'), pick('output')];
    case 'language': return LANGS.map((l) => {
      const row = action(`lang-${l}`, LANG_NAMES[l], () => s.set({ lang: l }), l === v.lang ? levelMark('mark here') : '');
      row.el.lang = l;
      return row;
    });
  }
}

/** Response of the stick for every curve. The game must use the same function. */
export const stickResponse = (x: number, curve: Settings['curve']): number => (curve === 'linear' ? x : curve === 'smooth' ? 0.4 * x + 0.6 * x ** 2.2 : x ** 3);

function curveDrawing(s: Shell): HTMLElement {
  const line = Array.from({ length: 33 }, (_, i) => `${i ? 'L' : 'M'}${(i / 32) * 200} ${120 - 120 * stickResponse(i / 32, s.settings.curve)}`).join('');
  const box = h('div', { class: 'curve' });
  box.innerHTML = `<svg viewBox="-2 -2 204 124" aria-hidden="true"><path d="M0 0V120H200" class="axis"/><path d="${line}" class="line"/></svg>`;
  return box;
}

function settings(s: Shell): Screen {
  const page = s.memory.page;
  const rows = settingsRows(s, page);
  const note = h('p', { class: 'note', 'aria-live': 'polite' });
  const extra = h('div', { class: 'sample' });
  const turn = (by: number): boolean => {
    s.memory.page = PAGES[(PAGES.indexOf(page) + by + PAGES.length) % PAGES.length] as Page;
    s.redraw();
    return true;
  };
  const sample = (): void => {
    const line = SAMPLE[s.lang];
    extra.replaceChildren(...(page === 'subtitles' && s.settings.subtitles ? [h('div', { class: 'subtitle' }, subtitle(s.settings, s.lang, 'handler', 'radio', line))] : []));
  };
  const reset = (): void => {
    const change: Record<string, unknown> = {};
    for (const r of rows) {
      const id = r.el.dataset.row as keyof Settings;
      if (id in DEFAULTS) change[id] = DEFAULTS[id];
    }
    s.set(change as Partial<Settings>);
    s.redraw();
  };
  return {
    width: 1176,
    focus: page === 'language' ? `lang-${s.lang}` : ((rows[0] as Row).el.dataset.row as string),
    focused(id) {
      const key = `${id}.note` as Key;
      note.textContent = NOTES.has(key) ? s.t(key) : '';
      if (id === 'curve') note.append(curveDrawing(s));
      sample();
    },
    key: (k) => (k === 'previous' ? turn(-1) : k === 'next' ? turn(1) : k === 'reset' && page !== 'language' ? (reset(), true) : false),
    body: [
      heading(s.t('menu.settings')),
      h('div', { class: 'pages' },
        h('div', { class: 'tabs', role: 'tablist', 'aria-orientation': 'vertical' }, ...PAGES.map((p) =>
          h('button', { type: 'button', role: 'tab', tabIndex: -1, 'aria-selected': String(p === page), onclick: () => { s.memory.page = p; s.redraw(); } }, s.t(`page.${p}`)))),
        h('div', { role: 'tabpanel' }, column(page === 'language' ? 'menu' : 'settings', rows), note, extra)),
      foot(s, backHint(s), ['KeyQ', 4, '', () => turn(-1)], ['KeyE', 5, s.t(`page.${PAGES[(PAGES.indexOf(page) + 1) % PAGES.length] as Page}`), () => turn(1)],
        ...(page === 'language' ? [] : [['KeyR', 3, s.t('common.reset'), reset] as [string, number, string, () => void]])),
    ],
  };
}

const NOTES: ReadonlySet<string> = new Set<Key>(['view.note', 'quality.note', 'dynamicResolution.note', 'fov.note', 'exposure.note', 'headMotion.note', 'cameraShake.note', 'motionBlur.note', 'reducedMotion.note',
  'assistance.note', 'aimAssist.note', 'prompts.note', 'marker.note', 'ghost.note', 'curve.note', 'output.note']);

/** `first_sighting.a` from docs/story/lines/01-handler.txt: the subtitle a player reads under the most pressure. */
export const SAMPLE: Record<Lang, string> = { en: 'They’ve seen you. They’ll want stairs.', ja: '見つかった 連中は階段で来る', 'zh-Hans': '被看见了 他们要走楼梯', 'zh-Hant': '被看到了，他們要走樓梯' };

function controls(s: Shell): Screen {
  const device = s.device === 'desk' ? 'desk' : 'pad';
  const note = h('p', { class: 'note', 'aria-live': 'polite' }, s.t(device === 'desk' ? 'controls.connect' : 'controls.sticks'));
  const rebind = async (a: Action, cap: HTMLElement): Promise<void> => {
    const ask = (n: number): void => { note.textContent = device === 'desk' ? s.t('controls.pressKey') : s.t('controls.pressButton', { n }); };
    cap.replaceChildren(h('span', { class: 'waiting' }));
    ask(5);
    const input = await s.capture(device, ask);
    let words = '';
    if (input !== null) {
      const bindings = structuredClone(s.settings.bindings);
      const loser = bind(bindings, device, a, input as never);
      s.set({ bindings });
      if (loser) words = s.t('controls.swapped', { a: s.t(`action.${a}`), b: s.t(`action.${loser}`) });
    }
    s.redraw();
    if (words) for (const n of document.querySelectorAll('.bindings + .note')) n.textContent = words;
  };
  const actions = device === 'desk' ? ACTIONS : PAD_ACTIONS;
  const rows = actions.map((a) => {
    const cap = h('span', { class: 'cap' }, inputGlyph(s.settings.bindings[device][a], s.device, s.lang));
    const row = action(a, s.t(`action.${a}`), () => void rebind(a, cap), cap);
    row.el.querySelector('button')?.setAttribute('aria-label', `${s.t(`action.${a}`)}: ${inputName(s.settings.bindings[device][a], s.device, s.lang)}`);
    return row;
  });
  const reset = (): void => {
    s.set({ bindings: structuredClone(DEFAULT_BINDINGS) });
    s.redraw();
  };
  return {
    width: 900,
    focus: actions[0] as string,
    key: (k) => k === 'reset' && (reset(), true),
    body: [
      heading(s.t('controls.title')),
      h('h2', null, s.t(device === 'desk' ? 'controls.desk' : 'controls.pad')),
      column('bindings', rows), note,
      foot(s, backHint(s), ['KeyR', 3, s.t('common.reset'), reset]),
    ],
  };
}

function pause(s: Shell): Screen {
  let asked = false;
  const note = h('p', { class: 'note', 'aria-live': 'polite' });
  return {
    width: 600,
    focus: 'resume',
    focused: (id) => {
      if (id !== 'quit') asked = false;
      if (!asked) note.textContent = '';
    },
    body: [
      heading(s.t('pause.title')),
      h('p', { class: 'clock' }, clock(s.runTime)),
      column('menu', [
        action('resume', s.t('pause.resume'), () => s.back()),
        action('view', s.t('view'), () => { s.set({ view: other(s.settings.view) }); s.redraw(); }, s.t(`view.${s.settings.view}`)),
        action('restart', s.t('pause.restart'), () => s.start({ type: 'restart' })),
        action('settings', s.t('menu.settings'), () => s.open('settings')),
        action('controls', s.t('menu.controls'), () => s.open('controls')),
        action('quit', s.t('pause.quit'), () => {
          if (asked) s.send({ type: 'quit-to-title' }), s.open('title');
          asked = true;
          note.textContent = s.t('pause.confirm');
        }),
      ]),
      note,
      foot(s, backHint(s)),
    ],
  };
}

const link = (href: string, words: string): HTMLElement => h('a', { href, target: '_blank', rel: 'noreferrer', tabIndex: -1 }, words);

function credits(s: Shell): Screen {
  return {
    width: 1176,
    focus: 'text',
    key: (k) => {
      const box = document.querySelector('.credits');
      if (k !== 'up' && k !== 'down') return false;
      box?.scrollBy({ top: (k === 'up' ? -1 : 1) * 140 * s.u, behavior: 'smooth' });
      return true;
    },
    body: [
      heading(s.t('credits.title')),
      h('div', { class: 'credits', tabIndex: 0, 'data-nav': '', 'data-id': 'text' },
        h('p', { class: 'lead' }, s.t('credits.made')),
        ...CREDITS.flatMap((g) => [h('h2', null, s.t(g.title)), g.note ? h('p', { class: 'given' }, s.t(g.note)) : '', h('ul', null, ...g.entries.map((e) =>
          h('li', null, h('b', null, e.name), h('span', { lang: 'en' }, e.by), h('span', { lang: 'en' }, e.licence), h('span', { class: 'links' }, link(e.text, s.t('credits.licence')), e.source ? link(e.source, s.t('credits.source')) : ''))))])),
      foot(s, backHint(s)),
    ],
  };
}

const place = (id: string, lang: Lang): string => {
  const p = world.places.find((x) => x.id === id);
  return p ? p[lang] : id;
};

function markWords(s: Pick<Shell, 'lang' | 't'>, m: RouteMark): string {
  const n = m.value === undefined ? undefined : number(s.lang, m.value, 1);
  if (m.kind === 'fall' || m.kind === 'gap') return s.t(`mark.${m.kind}`, { n: n ?? '?' });
  return m.kind === 'turn' ? s.t('mark.turn', { place: place('hospital', s.lang) }) : s.t(`mark.${m.kind}`);
}

const level = (s: Shell, y: number): string => `+${number(s.lang, y, 1)}`;

function runDrawings(s: Shell, run: RunResult, best: RunResult | null, planWidth: number, sectionHeight: number, sectionWidth = innerWidth): { plan: Node | false; section: Node | false; length: number } {
  if (!s.map) return { plan: false, section: false, length: 0 };
  const cut = section(s.map, run.route);
  const drawing = plan(s.map, run, best, planWidth * s.u, markerColour(s.settings.marker));
  drawing.setAttribute('role', 'img');
  drawing.setAttribute('aria-label', s.t('aria.map'));
  return { plan: drawing, section: longSection(cut, run, sectionWidth, sectionHeight * s.u, s.u, (m) => markWords(s, m), (y) => level(s, y)), length: cut.length };
}

function figures(s: Shell, r: RunResult): HTMLElement {
  const item = (key: 'flow' | 'style' | 'evasion' | 'damage', value: string): HTMLElement => h('div', null, h('dt', null, s.t(`score.${key}`)), h('dd', null, value), h('dd', { class: 'what' }, s.t(`score.${key}.note`)));
  const share = (v: number): string => new Intl.NumberFormat(s.lang, { style: 'percent' }).format(v / 100);
  return h('dl', { class: 'figures' }, item('flow', share(r.flow)), item('style', number(s.lang, r.style)), r.difficulty === 'free' ? '' : item('evasion', share(r.evasion)), item('damage', share(r.damage)));
}

function score(s: Shell): Screen {
  const { run, before } = s.memory.result as NonNullable<Shell['memory']['result']>;
  const best = !before || run.time < before.time;
  // What the words above and the ground below leave over, in design units.
  const free = innerHeight / s.u - 132 - 505;
  const d = runDrawings(s, run, before, Math.min(660, (free + 250) * 1.06), Math.min(400, Math.max(230, free)));
  return {
    width: null,
    focus: 'again',
    body: [
      h('div', { class: 'score' },
        h('div', { class: 'told' },
          heading(s.t(`score.${run.outcome}`)),
          h('p', { class: 'time' }, h('span', { class: 'sr' }, `${s.t('score.time')} `), clock(run.time)),
          h('p', { class: 'against' }, best && levelMark('mark here'), !before ? s.t('score.first') : best ? `${s.t('score.best')} · ${s.t('score.ahead', { t: clock(before.time - run.time) })}` : s.t('score.behind', { t: clock(run.time - before.time) }),
            h('span', { class: 'terms' }, s.t('score.terms', { difficulty: s.t(`difficulty.${run.difficulty}`), assistance: s.t(`assistance.${run.assistance}`) }))),
          figures(s, run)),
        d.plan),
      h('div', { class: 'cut' }, d.section,
        h('div', { class: 'ground' },
          h('p', { class: 'length' }, s.t('score.length', { n: Math.round(d.length) })),
          h('div', { class: 'choices', 'data-col': 'across' },
            ...[action('again', s.t('score.again'), () => s.start({ type: 'restart' })), action('title', s.t('pause.quit'), () => { s.send({ type: 'quit-to-title' }); s.open('title'); })].map((r) => r.el)))),
    ],
  };
}

function runsScreen(s: Shell): Screen {
  const list = s.runs[s.memory.runsOf];
  const view = h('div', { class: 'view' });
  const date = new Intl.DateTimeFormat(s.lang, { year: 'numeric', month: 'short', day: 'numeric' });
  const show = (id: string): void => {
    const run = list[Number(id.slice(4))];
    if (!run) return;
    // The drawing is almost square; what is under it needs about 120 units.
    const d = runDrawings(s, run, null, Math.min(620, (innerHeight / s.u - 370) * 1.06), 0);
    view.replaceChildren(...[d.plan, figures(s, run)].filter((n): n is Node => n !== false));
  };
  const turn = (by: number): boolean => {
    s.memory.runsOf = DIFFICULTIES[(DIFFICULTIES.indexOf(s.memory.runsOf) + by + DIFFICULTIES.length) % DIFFICULTIES.length] as Difficulty;
    s.redraw();
    return true;
  };
  return {
    width: 1500,
    focus: list.length ? 'run-0' : 'none',
    focused: show,
    key: (k) => (k === 'previous' || k === 'left' ? turn(-1) : k === 'next' || k === 'right' ? turn(1) : false),
    body: [
      heading(s.t('runs.title')),
      h('p', { class: 'aside' }, s.t('runs.local')),
      h('div', { class: 'pages' },
        h('div', { class: 'tabs', role: 'tablist' }, ...DIFFICULTIES.map((d) =>
          h('button', { type: 'button', role: 'tab', tabIndex: -1, 'aria-selected': String(d === s.memory.runsOf), onclick: () => { s.memory.runsOf = d; s.redraw(); } }, s.t(`difficulty.${d}`)))),
        list.length
          ? h('div', { class: 'best' }, column('menu', list.map((r, i) => action(`run-${i}`, clock(r.time), () => undefined, date.format(r.when)))), view)
          : h('p', { class: 'lead', tabIndex: 0, 'data-nav': '', 'data-id': 'none' }, s.t('runs.empty'))),
      foot(s, backHint(s), ['KeyQ', 4, '', () => turn(-1)], ['KeyE', 5, s.t(`difficulty.${DIFFICULTIES[(DIFFICULTIES.indexOf(s.memory.runsOf) + 1) % DIFFICULTIES.length] as Difficulty}`), () => turn(1)]),
    ],
  };
}

function memory(s: Shell): Screen {
  return {
    width: 900,
    focus: 'low',
    body: [
      heading(s.t('boot.memory')),
      h('p', { class: 'lead' }, s.t('boot.memory.note')),
      column('menu', [
        action('low', s.t('boot.memory.low'), () => { s.set({ quality: 'low' }); s.open('title'); }),
        action('keep', s.t('boot.memory.keep'), () => s.open('title')),
      ]),
    ],
  };
}

export const SCREENS: Readonly<Record<ScreenName, (s: Shell) => Screen>> = { title, difficulty, runner, settings, controls, runs: runsScreen, credits, pause, score, memory };

/** The line under a failed run, while the picture is still there. */
export const deadLine = (s: Pick<Shell, 'settings' | 'device' | 'lang' | 't'>): (Element | string)[] => withGlyphs(s.t('dead.again'), s.settings.bindings, s.device, s.lang);
