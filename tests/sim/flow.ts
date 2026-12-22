import type { InputFrame, PlayerSnapshot } from '../../src/sim/contract';
import { type GymBuilder, MAT } from '../../src/sim/gym';
import { GO, run, type Trace, worldOf } from './envelope';

/** What a movement costs the player: rule 2 of docs/FUN.md, and how a landing or a wall feels. */

const speed = (s: PlayerSnapshot): number => Math.hypot(s.velocity.x, s.velocity.z);
const HANDS = ['leftHand', 'rightHand'] as const;

export interface Drop {
  result: string;
  /** Lowest speed after touching down as a share of the speed before, and seconds until 80 % is back. */
  kept: number;
  back: number;
  /** Seconds until the body is on its feet and obeys again. */
  control: number;
  /** How far the eyes sink below a running head, cm, and milliseconds until half of that is made good. */
  headCm: number;
  halfMs: number;
  /** Longest time a palm stays down, how far it slides meanwhile, and the number of slaps. */
  palmMs: number;
  slideCm: number;
  slaps: number;
}

/** Runs off a platform and on. */
export function drop(height: number, input: Partial<InputFrame> = GO, crouch = false): Drop {
  const w = worldOf((g) => {
    g.block(-3, 3, 0, height, 4, -9, MAT.concrete);
    g.block(-6, 6, -1, 0, 4, -90, MAT.asphalt);
  });
  const { snapshots, events } = run(w, 6, (s) => ({ ...input, crouch: crouch && s.mode === 'air' && s.altitude < 1.4 }), { at: { x: 0, y: height, z: 3 } });
  const landing = events.find((e) => e.type === 'landing' && e.point.y < height - 0.3);
  const at = landing ? landing.tick : 0;
  const i0 = Math.max(1, snapshots.findIndex((s) => s.tick >= at));
  const before = speed(snapshots[i0 - 2] as PlayerSnapshot);
  const after = snapshots.slice(i0);
  const high = 1.62;
  const eyes = after.slice(0, 150).map((s) => s.head.position.y);
  const low = Math.min(...eyes);
  const lowAt = eyes.indexOf(low);
  const half = eyes.findIndex((y, i) => i > lowAt && y > (low + high) / 2);
  let palm = 0;
  let slide = 0;
  for (const limb of HANDS) {
    let since = 0;
    let far = 0;
    for (let i = 1; i < after.length; i++) {
      const c = (after[i] as PlayerSnapshot).contacts[limb];
      const last = (after[i - 1] as PlayerSnapshot).contacts[limb];
      since = c.active ? since + 1 : 0;
      far = c.active && last.active ? far + Math.hypot(c.point.x - last.point.x, c.point.z - last.point.z) : 0;
      palm = Math.max(palm, since);
      slide = Math.max(slide, far);
    }
  }
  const bad = after.findIndex((s) => s.mode === 'down');
  const upright = after.findIndex((s, i) => i >= Math.max(0, bad) && s.mode === 'ground' && s.verb !== 'land');
  const slow = after.findIndex((s, i) => i > 5 && speed(s) > 0.8 * before && after.slice(0, i).some((x) => speed(x) < 0.8 * before));
  return {
    result: landing?.type === 'landing' ? landing.result : 'none',
    kept: Math.min(...after.slice(0, 120).map(speed)) / before,
    back: slow < 0 ? 0 : slow / 120,
    control: upright / 120,
    headCm: (high - low) * 100,
    halfMs: ((half - 0) / 120) * 1000,
    palmMs: (palm / 120) * 1000,
    slideCm: slide * 100,
    slaps: events.filter((e) => e.type === 'hand' && e.kind === 'slap').length,
  };
}

export interface Kept {
  verb: string;
  before: number;
  /** Share of the speed left right after it: the middle and the best of many presses, and with the button held. */
  typical: number;
  best: number;
  held: number;
}

/** Speed a sprinter keeps through a move, pressing at different distances. */
export function kept(name: string): Kept {
  const course: Record<string, (g: GymBuilder) => void> = {
    'step-vault': (g) => g.block(-3, 3, 0, 0.5, -20, -20.4),
    'speed-vault': (g) => g.block(-3, 3, 0, 0.95, -20, -20.3),
    'deep-vault': (g) => g.block(-3, 3, 0, 1.05, -20, -20.8),
    kong: (g) => g.block(-3, 3, 0, 1.05, -20, -21.1),
  };
  const w = worldOf((g) => {
    g.block(-6, 6, -1, 0, 6, -120, MAT.concrete);
    course[name]?.(g);
  });
  const over = name in course;
  const once = (lead: number, held: boolean): { verb: string; before: number; kept: number } | null => {
    const all = run(w, 6, (s, t) => ({
      ...GO,
      jump: over ? s.com.z < -20 + lead && (held || s.com.z > -20 + lead - 0.8) : name === 'roll' && t > 2.6 && t < 2.72,
      crouch: name === 'roll' ? s.mode === 'air' && s.velocity.y < 0 : name === 'slide' && t > 2.6 && t < 3.1,
    })).snapshots;
    const inside = (s: PlayerSnapshot): boolean => (name === 'slide' ? s.mode === 'slide' : name === 'roll' ? s.verb === 'roll' : s.mode === 'path');
    const i0 = all.findIndex(inside);
    const i1 = all.findIndex((s, i) => i > i0 && !inside(s));
    if (i0 < 0 || i1 < 0) return null;
    const after = all.slice(i1, i1 + 24).reduce((a, s) => a + speed(s) / 24, 0);
    const before = speed(all[i0 - 1] as PlayerSnapshot);
    return { verb: all[i0]?.verb ?? '', before, kept: after / before };
  };
  const runs = (over ? [1.3, 1.6, 1.9, 2.2, 2.5, 2.8, 3.1, 3.4] : [0]).flatMap((lead) => once(lead, false) ?? []).sort((a, b) => a.kept - b.kept);
  const middle = runs[runs.length >> 1];
  return { verb: `${name} (${[...new Set(runs.map((r) => r.verb))]}, ${runs.length})`, before: middle?.before ?? 0, typical: middle?.kept ?? 0, best: runs.at(-1)?.kept ?? 0, held: over ? once(4.5, true)?.kept ?? 0 : 0 };
}

/** Runs into a high wall and keeps pushing: hardest braking, hands on it before the chest, how far the head gives. */
export function wall(input: Partial<InputFrame> = GO): { into: number; peakG: number; brakeMs: number; hands: boolean; leadMs: number; pitchDeg: number; backCm: number } {
  const w = worldOf((g) => {
    g.block(-6, 6, -1, 0, 6, -40, MAT.concrete);
    g.block(-6, 6, 0, 5, -14, -15, MAT.brick);
  });
  const { snapshots } = run(w, 5, () => input);
  const v = snapshots.map((s) => -s.velocity.z);
  let peakG = 0;
  for (let i = 1; i < v.length; i++) peakG = Math.max(peakG, ((v[i - 1] as number) - (v[i] as number)) * 12.23);
  const stop = v.findIndex((x, i) => i > 60 && x < 0.2);
  let start = stop;
  while (start > 1 && (v[start - 1] as number) >= (v[start] as number) - 1e-6 && (v[start] as number) < 0.95 * Math.max(...v)) start--;
  const touch = snapshots.findIndex((s) => HANDS.some((h) => s.contacts[h].active));
  const zs = snapshots.slice(stop, stop + 60).map((s) => s.com.z);
  const lowest = Math.min(...snapshots.map((s) => s.com.z));
  return {
    into: v[start] as number,
    peakG,
    brakeMs: ((stop - start) / 120) * 1000,
    hands: touch > 0,
    leadMs: touch < 0 ? 0 : ((stop - touch) / 120) * 1000,
    pitchDeg: Math.max(...snapshots.slice(Math.max(0, stop - 20), stop + 40).map((s) => s.torsoPitch)) * 57.3,
    backCm: (Math.max(...zs) - lowest) * 100,
  };
}
