import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { bind, DEFAULT_BINDINGS, readBindings } from '../../src/ui/bindings';
import type { RunResult } from '../../src/ui/contract';
import { addRun, loadRuns, readRuns, saveRuns } from '../../src/ui/runs';
import { browserLang, DEFAULTS, loadSettings, readSettings, saveSettings } from '../../src/ui/settings';

function storage(refuse = false): Map<string, string> {
  const data = new Map<string, string>();
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => {
      if (refuse) throw new DOMException('no', 'QuotaExceededError');
      data.set(k, v);
    },
  });
  return data;
}
afterEach(() => vi.unstubAllGlobals());

describe('language', () => {
  it.each([
    [['zh-TW'], 'zh-Hant'], [['zh-HK', 'en'], 'zh-Hant'], [['zh-Hans-HK'], 'zh-Hans'], [['zh'], 'zh-Hans'], [['zh-SG'], 'zh-Hans'],
    [['fr-FR', 'ja-JP', 'en'], 'ja'], [['en-GB'], 'en'], [['de'], 'en'], [[], 'en'],
  ] as const)('%j gives %s', (preferred, lang) => {
    expect(browserLang(preferred)).toBe(lang);
  });
});

describe('settings', () => {
  /** The page may name its own language: /ja/ does, the plain address does not. */
  const page = (lang?: string): unknown => vi.stubGlobal('document', { documentElement: { dataset: { page: lang } } });
  beforeEach(() => void page());

  it('survive a reload', () => {
    storage();
    vi.stubGlobal('navigator', { languages: ['ja'] });
    expect(loadSettings()).toEqual({ ...DEFAULTS, lang: 'ja' });
    const mine = { ...DEFAULTS, lang: 'zh-Hant', fov: 97, headMotion: 'safe', subtitles: false } as const;
    expect(saveSettings(mine)).toBe(true);
    expect(loadSettings()).toEqual(mine);
  });

  it('start in the language of the page the player opened', () => {
    storage();
    vi.stubGlobal('navigator', { languages: ['en'] });
    page('ja');
    expect(loadSettings().lang).toBe('ja');
  });

  it('keep what is valid and mend the rest', () => {
    const s = readSettings({ version: 1, values: { fov: 400, exposure: 'bright', headMotion: 'wild', marker: 'blue', subtitles: 'yes', music: 15, cameraShake: Number.NaN, extra: 1 } }, 'en');
    expect(s).toEqual({ ...DEFAULTS, fov: 118, marker: 'blue', music: 15 });
  });

  it.each([null, 7, 'x', [], { version: 0, values: { fov: 80 } }, { version: 1 }, { version: 1, values: null }])('ignore %j', (stored) => {
    expect(readSettings(stored, 'en')).toEqual(DEFAULTS);
  });

  it('do not stop the game when the browser forbids storage', () => {
    storage(true);
    vi.stubGlobal('navigator', { languages: ['en'] });
    expect(saveSettings(DEFAULTS)).toBe(false);
    expect(loadSettings()).toEqual(DEFAULTS);
  });
});

describe('bindings', () => {
  it('do not take a key for the view that the player had given to something else', () => {
    const { view: _, ...desk } = { ...DEFAULT_BINDINGS.desk, up: 'KeyV' };
    expect(readBindings({ desk }).desk).toMatchObject({ up: 'KeyV', view: null });
    expect(readBindings({ desk: { up: 'Space' } }).desk.view).toBe('KeyV');
  });

  it('swap instead of leaving an action without a key', () => {
    const b = structuredClone(DEFAULT_BINDINGS);
    expect(bind(b, 'desk', 'down', 'Space')).toBe('up');
    expect([b.desk.down, b.desk.up]).toEqual(['Space', 'ShiftLeft']);
    expect(bind(b, 'pad', 'attack', 16)).toBeNull();
  });

  it('start afresh when they come from the version with fourteen keys', () => {
    const old = { version: 1, values: { fov: 90, assistance: 'light', bindings: { desk: { down: 'KeyC', up: 'KeyJ' } } } };
    const s = readSettings(old, 'en');
    expect([s.fov, s.assistance, s.bindings.desk.down, s.bindings.desk.up]).toEqual([90, 'full', 'ShiftLeft', 'Space']);
  });

  it('always leave a way to pause, whatever was stored', () => {
    const b = readBindings({ desk: { pause: null, up: '<b>', down: 'KeyX' }, pad: { pause: null, up: 99, forward: 3 } });
    expect([b.desk.pause, b.desk.up, b.desk.down]).toEqual(['Escape', 'Space', 'KeyX']);
    expect([b.pad.pause, b.pad.up, b.pad.forward]).toEqual([9, 0, null]);
  });
});

describe('best runs', () => {
  const run = (time: number, difficulty: RunResult['difficulty'] = 'normal'): RunResult => ({
    outcome: 'extracted', difficulty, runner: 'ines', assistance: 'off', time, flow: 80, style: 100, evasion: 50, damage: 0,
    route: Array.from({ length: 900 }, (_, t) => ({ pos: { x: t + 0.123, y: 20, z: -t }, t })), marks: [{ kind: 'fall', t: 3, value: 2.5 }, { kind: 'end', t: 899 }],
  });

  it('keep the five fastest of each difficulty and name the one that was beaten', () => {
    const runs = readRuns(null);
    expect(addRun(runs, run(900), 1)).toBeNull();
    for (const t of [800, 950, 700, 990, 850, 999]) addRun(runs, run(t), 2);
    expect(runs.normal.map((r) => r.time)).toEqual([700, 800, 850, 900, 950]);
    expect(addRun(runs, run(600), 3)?.time).toBe(700);
    expect(runs.hard).toEqual([]);
  });

  it('come back from storage with their route from start to landing', () => {
    storage();
    const runs = readRuns(null);
    addRun(runs, run(640, 'hard'), 5);
    expect(saveRuns(runs)).toBe(true);
    const back = loadRuns().hard[0];
    expect(back).toMatchObject({ time: 640, assistance: 'off', when: 5, marks: run(1).marks });
    expect(back?.route[1]).toEqual({ pos: { x: 3.1, y: 20, z: -3 }, t: 3 });
    expect(back?.route.at(-1)?.t).toBe(899);
    expect(back?.route.length).toBeLessThanOrEqual(401);
  });

  it('drop damaged entries and keep their neighbours', () => {
    storage().set('flowpk.runs', JSON.stringify({ version: 1, runs: [{ time: 5 }, null, { ...run(500), when: 1, route: [[0, 0, 0, 0], [1, 1, 1, 'x'], [2, 2, 2, 2]] }, { ...run(400), when: 1, difficulty: 'nightmare', route: [[0, 0, 0, 0], [2, 2, 2, 2]] }] }));
    expect(loadRuns().normal.map((r) => [r.time, r.route.length])).toEqual([[500, 2]]);
  });
});
