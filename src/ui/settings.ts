import { LANGS, type Lang } from './contract';
import { DEFAULT_BINDINGS, readBindings, type Bindings } from './bindings';

/** Allowed values of every choice, in the order the settings screen shows them. */
export const CHOICES = {
  view: ['first', 'third'],
  quality: ['auto', 'low', 'medium', 'high', 'ultra'],
  headMotion: ['comfortable', 'authentic', 'safe'],
  reducedMotion: ['system', 'off', 'on'],
  assistance: ['off', 'light', 'full'],
  aimAssist: ['off', 'light', 'full'],
  press: ['hold', 'toggle'],
  curve: ['linear', 'smooth', 'steep'],
  subtitleSize: ['small', 'medium', 'large', 'huge'],
  subtitleBackground: ['none', 'soft', 'solid'],
  marker: ['red', 'blue', 'yellow', 'white'],
  output: ['headphones', 'speakers'],
} as const;
type Choice<K extends keyof typeof CHOICES> = (typeof CHOICES)[K][number];

/** Limits and steps of every number. */
export const RANGES = {
  fov: { min: 70, max: 118, step: 1 },
  /** Stops added to the camera's own metering. */
  exposure: { min: -1, max: 1, step: 0.1 },
  cameraShake: { min: 0, max: 100, step: 5 },
  motionBlur: { min: 0, max: 100, step: 5 },
  mouseSensitivity: { min: 0.1, max: 4, step: 0.05 },
  stickSensitivity: { min: 0.1, max: 4, step: 0.05 },
  master: { min: 0, max: 100, step: 5 },
  voice: { min: 0, max: 100, step: 5 },
  effects: { min: 0, max: 100, step: 5 },
  ambience: { min: 0, max: 100, step: 5 },
  music: { min: 0, max: 100, step: 5 },
  interface: { min: 0, max: 100, step: 5 },
} as const;

export interface Settings {
  lang: Lang;
  /** Through the runner's eyes, or from behind the shoulder. */
  view: Choice<'view'>;
  quality: Choice<'quality'>;
  dynamicResolution: boolean;
  /** Horizontal field of view at 16:9, degrees. */
  fov: number;
  exposure: number;
  headMotion: Choice<'headMotion'>;
  cameraShake: number;
  motionBlur: number;
  reducedMotion: Choice<'reducedMotion'>;
  /** Selects `ASSIST` in src/sim/contract.ts. */
  assistance: Choice<'assistance'>;
  aimAssist: Choice<'aimAssist'>;
  prompts: boolean;
  marker: Choice<'marker'>;
  /** The best run of this difficulty runs along. */
  ghost: boolean;
  crouch: Choice<'press'>;
  mouseSensitivity: number;
  stickSensitivity: number;
  curve: Choice<'curve'>;
  invertMouse: boolean;
  invertStick: boolean;
  subtitles: boolean;
  subtitleSize: Choice<'subtitleSize'>;
  subtitleBackground: Choice<'subtitleBackground'>;
  speakerNames: boolean;
  master: number;
  voice: number;
  effects: number;
  ambience: number;
  music: number;
  interface: number;
  output: Choice<'output'>;
  bindings: Bindings;
}

export const DEFAULTS: Readonly<Settings> = {
  lang: 'en',
  view: 'first',
  quality: 'auto',
  dynamicResolution: true,
  fov: 104,
  exposure: 0,
  headMotion: 'comfortable',
  cameraShake: 50,
  motionBlur: 50,
  reducedMotion: 'system',
  assistance: 'full',
  aimAssist: 'light',
  prompts: true,
  marker: 'red',
  ghost: false,
  crouch: 'hold',
  mouseSensitivity: 1,
  stickSensitivity: 1,
  curve: 'smooth',
  invertMouse: false,
  invertStick: false,
  subtitles: true,
  subtitleSize: 'medium',
  subtitleBackground: 'none',
  speakerNames: true,
  master: 80,
  voice: 80,
  effects: 80,
  ambience: 80,
  music: 80,
  interface: 80,
  output: 'headphones',
  bindings: DEFAULT_BINDINGS,
};

export const other = (view: Settings['view']): Settings['view'] => (view === 'first' ? 'third' : 'first');

const KEY = 'flowpk.settings';
/** Raise when a field changes meaning, and convert old values in `readSettings`. New fields need no new version. */
const VERSION = 2;

/** The browser's preferred language that we have. `maximize` knows the script each Chinese-speaking region writes. */
export function browserLang(preferred: readonly string[] = navigator.languages): Lang {
  for (const tag of preferred) {
    const { language, script } = new Intl.Locale(tag).maximize();
    if (language === 'zh') return script === 'Hant' ? 'zh-Hant' : 'zh-Hans';
    if (language === 'ja' || language === 'en') return language;
  }
  return 'en';
}

const isOneOf = <T extends string>(list: readonly T[], v: unknown): v is T => list.includes(v as T);

/** Keeps every stored value that is still valid and replaces the rest with its default. */
export function readSettings(stored: unknown, lang: Lang): Settings {
  const out: Settings = { ...DEFAULTS, lang, bindings: structuredClone(DEFAULT_BINDINGS) };
  if (typeof stored !== 'object' || stored === null) return out;
  const { version, values } = stored as { version?: unknown; values?: unknown };
  if ((version !== VERSION && version !== 1) || typeof values !== 'object' || values === null) return out;
  const from = { ...values } as Record<string, unknown>;
  // Version 1 had fourteen keys and other jumps. Its keys and its assistance no longer fit the game.
  if (version === 1) delete from['bindings'], delete from['assistance'];
  const write = out as unknown as Record<string, unknown>;
  const choice: Partial<Record<keyof Settings, readonly string[]>> = {
    ...CHOICES, crouch: CHOICES.press, lang: LANGS,
  };
  for (const key of Object.keys(DEFAULTS) as (keyof Settings)[]) {
    const v = from[key];
    const range = (RANGES as Record<string, { min: number; max: number }>)[key];
    const list = choice[key];
    if (key === 'bindings') out.bindings = readBindings(v);
    else if (range) {
      if (typeof v === 'number' && Number.isFinite(v)) write[key] = Math.min(range.max, Math.max(range.min, v));
    } else if (list) {
      if (isOneOf(list, v)) write[key] = v;
    } else if (typeof v === 'boolean') write[key] = v;
  }
  return out;
}

export function loadSettings(): Settings {
  let stored: unknown = null;
  try {
    stored = JSON.parse(localStorage.getItem(KEY) ?? 'null');
  } catch {
    // Unreadable or forbidden storage: play with defaults.
  }
  // A page of one language starts in it, until its reader chooses another.
  const page = document.documentElement.dataset['page'];
  return readSettings(stored, LANGS.find((l) => l === page) ?? browserLang());
}

/** False when the browser refuses, for example in private windows. */
export function saveSettings(values: Settings): boolean {
  try {
    localStorage.setItem(KEY, JSON.stringify({ version: VERSION, values }));
    return true;
  } catch {
    return false;
  }
}

export const prefersReducedMotion = (s: Pick<Settings, 'reducedMotion'>): boolean =>
  s.reducedMotion === 'on' || (s.reducedMotion === 'system' && matchMedia('(prefers-reduced-motion: reduce)').matches);
