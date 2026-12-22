import type { PlayerSnapshot } from '../sim/contract';
import { interpolate } from '../sim/player';
import type { Difficulty } from '../sim/pursuit/contract';
import type { Course } from './course';

/** Ticks between two samples: 20 a second, blended in between like everybody's ticks. */
const EVERY = 6;
const VERSION = 1;
/** What a body that is only looked at does not need. */
const SKIP: ReadonlySet<string> = new Set(['technique', 'offer']);

/**
 * The body of a finished run, sample by sample. A replay from its inputs would need the hunt of that run as well, and its foam and
 * broken glass would then stand in the way of the runner of today.
 */
export interface Tape {
  version: number;
  /** The course it was run on. Another course is another race. */
  course: string;
  runner: string;
  /** Seconds. */
  time: number;
  /** Where each number of a row belongs, such as `com.x`. */
  paths: string[];
  /** Values that are words, by number. */
  words: string[];
  rows: Float32Array<ArrayBuffer>;
}

export const courseKey = (c: Course): string => [c.spawn, ...c.sites.map((s) => s.at)].flatMap((p) => [p.x, p.y, p.z]).map((v) => v.toFixed(1)).join(' ');

function pathsOf(o: object, before = ''): string[] {
  return Object.entries(o).flatMap(([k, v]) => (SKIP.has(k) ? [] : typeof v === 'object' && v !== null ? pathsOf(v, `${before}${k}.`) : [before + k]));
}

export class Recorder {
  private paths: string[] = [];
  private keys: string[][] = [];
  private readonly words: string[] = [];
  private rows = new Float32Array(0);
  private used = 0;
  private ticks = 0;

  /** Every tick, from the first one of the run. */
  add(s: PlayerSnapshot): void {
    if (this.ticks++ % EVERY !== 0) return;
    if (this.paths.length === 0) {
      this.paths = pathsOf(s);
      this.keys = this.paths.map((p) => p.split('.'));
    }
    if (this.used + this.paths.length > this.rows.length) {
      const more = new Float32Array(Math.max(this.paths.length * 1200, this.rows.length * 2));
      more.set(this.rows);
      this.rows = more;
    }
    for (const path of this.keys) {
      let v: unknown = s;
      for (const k of path) v = (v as Record<string, unknown>)[k];
      if (typeof v === 'string') {
        let n = this.words.indexOf(v);
        if (n < 0) n = this.words.push(v) - 1;
        v = n;
      }
      this.rows[this.used++] = Number(v);
    }
  }

  tape(course: string, runner: string, time: number): Tape {
    return { version: VERSION, course, runner, time, paths: this.paths, words: this.words, rows: this.rows.slice(0, this.used) };
  }
}

const WORDS: ReadonlySet<string> = new Set(['mode', 'verb']);
const FLAGS = /(^dead|\.active|\.sliding)$/;

/** The body `seconds` into the run, or null when that run was over by then. */
export function moment(t: Tape, seconds: number): PlayerSnapshot | null {
  const at = Math.max(0, seconds * (120 / EVERY));
  const n = Math.floor(at);
  if ((n + 2) * t.paths.length > t.rows.length) return null;
  const row = (i: number): PlayerSnapshot => {
    const out: Record<string, unknown> = { technique: null, offer: null };
    t.paths.forEach((path, k) => {
      const v = t.rows[i * t.paths.length + k]!;
      const keys = path.split('.');
      const last = keys.pop()!;
      let o = out;
      for (const key of keys) o = (o[key] ??= {}) as Record<string, unknown>;
      o[last] = WORDS.has(path) ? t.words[v] : FLAGS.test(path) ? v > 0.5 : v;
    });
    return out as unknown as PlayerSnapshot;
  };
  return interpolate(row(n), row(n + 1), at - n);
}

// Kept in this browser ---------------------------------------------------------------------------------------------------

/** Runs `use` on the store. Private windows and full disks give undefined: a ghost is a pleasure, not a need. */
async function store<T>(mode: IDBTransactionMode, use: (s: IDBObjectStore) => IDBRequest<T>): Promise<T | undefined> {
  try {
    const db = await new Promise<IDBDatabase>((done, fail) => {
      const open = indexedDB.open('flowpk', 1);
      open.onupgradeneeded = () => open.result.createObjectStore('ghosts');
      open.onsuccess = () => done(open.result);
      open.onerror = () => fail(open.error);
      open.onblocked = () => fail(new Error('blocked'));
    });
    try {
      return await new Promise<T>((done, fail) => {
        const r = use(db.transaction('ghosts', mode).objectStore('ghosts'));
        r.onsuccess = () => done(r.result);
        r.onerror = () => fail(r.error);
      });
    } finally {
      db.close();
    }
  } catch {
    return undefined;
  }
}

/** The best run on this course at this difficulty. */
export async function bestTape(d: Difficulty, course: string): Promise<Tape | null> {
  const t = (await store<unknown>('readonly', (s) => s.get(d))) as Partial<Tape> | undefined;
  const whole = t?.version === VERSION && t.course === course && t.rows instanceof Float32Array && Array.isArray(t.paths) && t.paths.length > 0 && Array.isArray(t.words) && typeof t.time === 'number' && typeof t.runner === 'string';
  return whole ? (t as Tape) : null;
}

/** Keeps a finished run if it is faster than the one that is kept. */
export async function keepTape(d: Difficulty, tape: Tape): Promise<void> {
  const old = await bestTape(d, tape.course);
  if (!old || tape.time < old.time) await store('readwrite', (s) => s.put(tape, d));
}
