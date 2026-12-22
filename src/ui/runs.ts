import { DIFFICULTIES, type Difficulty, type RouteMark, type RunResult } from './contract';
import { CHOICES } from './settings';

const KEY = 'flowpk.runs';
const VERSION = 1;
const KEEP = 5;
const MARKS: readonly RouteMark['kind'][] = ['fall', 'gap', 'seen', 'lost', 'hit', 'turn', 'end'];

/** Finished runs of one difficulty, fastest first. */
export type Runs = Record<Difficulty, StoredRun[]>;
export interface StoredRun extends RunResult {
  /** Milliseconds since 1970. */
  when: number;
}

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

function readRun(v: unknown): StoredRun | null {
  if (typeof v !== 'object' || v === null) return null;
  const r = v as Record<string, unknown>;
  const route = Array.isArray(r.route) ? r.route.filter((s): s is number[] => Array.isArray(s) && s.length === 4 && s.every(num)) : [];
  const numbers = ['time', 'flow', 'style', 'evasion', 'damage', 'when'];
  if (!numbers.every((k) => num(r[k])) || route.length < 2) return null;
  if (!DIFFICULTIES.includes(r.difficulty as Difficulty) || !CHOICES.assistance.includes(r.assistance as RunResult['assistance'])) return null;
  const marks = (Array.isArray(r.marks) ? r.marks : []).filter((m): m is RouteMark => MARKS.includes(m?.kind) && num(m.t) && (m.value === undefined || num(m.value)));
  return {
    outcome: 'extracted', difficulty: r.difficulty as Difficulty, assistance: r.assistance as RunResult['assistance'], runner: String(r.runner).slice(0, 40),
    time: r.time as number, flow: r.flow as number, style: r.style as number, evasion: r.evasion as number, damage: r.damage as number, when: r.when as number,
    marks, route: route.map(([x, y, z, t]) => ({ pos: { x: x as number, y: y as number, z: z as number }, t: t as number })),
  };
}

export function readRuns(stored: unknown): Runs {
  const out: Runs = { easy: [], normal: [], hard: [], free: [] };
  const s = stored as { version?: unknown; runs?: unknown } | null;
  if (typeof s !== 'object' || s?.version !== VERSION || !Array.isArray(s.runs)) return out;
  for (const v of s.runs) {
    const run = readRun(v);
    if (run) out[run.difficulty].push(run);
  }
  for (const d of DIFFICULTIES) out[d] = out[d].sort((a, b) => a.time - b.time).slice(0, KEEP);
  return out;
}

export function loadRuns(): Runs {
  try {
    return readRuns(JSON.parse(localStorage.getItem(KEY) ?? 'null'));
  } catch {
    return readRuns(null);
  }
}

/** Adds a finished run and returns the best one before it, if there was one. */
export function addRun(runs: Runs, result: RunResult, when: number): StoredRun | null {
  const list = runs[result.difficulty];
  const best = list[0] ?? null;
  // A sample per second over a quarter of an hour is more than the drawing can show.
  const every = Math.ceil(result.route.length / 400);
  const route = result.route.filter((_, i) => i % every === 0 || i === result.route.length - 1);
  list.push({ ...result, route, when });
  list.sort((a, b) => a.time - b.time).splice(KEEP);
  return best;
}

/** False when the browser refuses. */
export function saveRuns(runs: Runs): boolean {
  const round = (v: number): number => Math.round(v * 10) / 10;
  const flat = DIFFICULTIES.flatMap((d) => runs[d]).map((r) => ({ ...r, route: r.route.map((s) => [s.pos.x, s.pos.y, s.pos.z, s.t].map(round)) }));
  try {
    localStorage.setItem(KEY, JSON.stringify({ version: VERSION, runs: flat }));
    return true;
  } catch {
    return false;
  }
}
