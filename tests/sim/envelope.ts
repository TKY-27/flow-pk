import { CollisionWorld } from '../../src/sim/collision';
import { ASSIST, NO_INPUT, type InputFrame, type PlayerSnapshot, type SimEvent } from '../../src/sim/contract';
import { GymBuilder, MAT } from '../../src/sim/gym';
import { Player, type PlayerOptions } from '../../src/sim/player';

/** Measurements of the runner taken the way a tape measure and a force plate would take them. */

export const worldOf = (make: (g: GymBuilder) => void): CollisionWorld => {
  const g = new GymBuilder();
  make(g);
  const w = new CollisionWorld();
  const built = g.build();
  w.addChunk('t', built.mesh, built.rods);
  return w;
};
/** Runs towards −Z from the origin. Distances below are along that line. */
export const flat = worldOf((g) => g.block(-6, 6, -1, 0, 6, -200, MAT.asphalt));

export interface Trace {
  snapshots: PlayerSnapshot[];
  events: SimEvent[];
  player: Player;
}
export function run(world: CollisionWorld, seconds: number, input: (s: PlayerSnapshot, t: number) => Partial<InputFrame>, options: Partial<PlayerOptions> & { condition?: number } = {}): Trace {
  const player = new Player(world, { at: { x: 0, y: 0, z: 0 }, ...options });
  if (options.condition !== undefined) player.condition = options.condition;
  const snapshots = [player.snapshot()];
  const events: SimEvent[] = [];
  for (let i = 1; i <= seconds * 120; i++) {
    player.step({ ...NO_INPUT, ...input(snapshots[snapshots.length - 1] as PlayerSnapshot, i / 120) });
    snapshots.push(player.snapshot());
    events.push(...player.drain());
  }
  return { snapshots, events, player };
}
export const GO = { moveY: 1, sprint: true };
const speed = (s: PlayerSnapshot): number => Math.hypot(s.velocity.x, s.velocity.z);

export interface Gait {
  speed: number;
  cadence: number;
  contactMs: number;
  flightMs: number;
  peakBW: number;
  riseCm: number;
  sweep: number;
  slipCm: number;
}

/** Steady running at the pace the given input settles into. */
export function gaitAt(input: Partial<InputFrame>): Gait {
  const { snapshots } = run(flat, 14, () => input);
  const s = snapshots.slice(8 * 120);
  const contacts: number[] = [];
  const flights: number[] = [];
  const peaks: number[] = [];
  const sweeps: number[] = [];
  let slip = 0;
  let air = 0;
  for (const foot of ['leftFoot', 'rightFoot'] as const) {
    let start = -1;
    for (let i = 1; i < s.length; i++) {
      const c = s[i]!.contacts[foot];
      const was = s[i - 1]!.contacts[foot];
      if (c.active && !was.active) start = i;
      if (c.active && was.active) slip = Math.max(slip, Math.hypot(c.point.x - was.point.x, c.point.z - was.point.z));
      if (!c.active && was.active && start > 0) {
        contacts.push((i - start) / 0.12);
        peaks.push(Math.max(...s.slice(start, i).map((q) => q.force.y)) / 9.81);
        sweeps.push(s[start]!.com.z - s[i - 1]!.com.z);
      }
    }
  }
  for (const q of s) {
    const grounded = q.contacts.leftFoot.active || q.contacts.rightFoot.active;
    if (grounded && air > 0) flights.push(air / 0.12);
    air = grounded ? 0 : air + 1;
  }
  const mean = (a: number[]): number => a.reduce((x, y) => x + y, 0) / Math.max(1, a.length);
  // Up-and-down travel per step, from windows of one step.
  const step = Math.round((mean(contacts) + mean(flights)) * 0.12);
  const rises: number[] = [];
  for (let i = 0; i + step < s.length; i += step) {
    const y = s.slice(i, i + step + 1).map((q) => q.com.y);
    rises.push(Math.max(...y) - Math.min(...y));
  }
  return {
    speed: mean(s.map(speed)),
    cadence: contacts.length / (s.length / 120),
    contactMs: mean(contacts),
    flightMs: mean(flights),
    peakBW: mean(peaks),
    riseCm: mean(rises) * 100,
    sweep: mean(sweeps),
    slipCm: slip * 100,
  };
}

export function speedAfter(seconds: number): number {
  return speed(run(flat, seconds, () => GO).snapshots.at(-1) as PlayerSnapshot);
}

/** Longest level gap that a sprint with a held jump clears onto its feet. */
export function longestGap(input: Partial<InputFrame> = GO, runUp = 16): number {
  let best = 0;
  for (let gap = 1; gap <= 8; gap += 0.25) {
    const w = worldOf((g) => {
      g.block(-3, 3, -9, 0, 4, -runUp, MAT.concrete);
      g.block(-3, 3, -9, 0, -runUp - gap, -runUp - gap - 14, MAT.concrete);
    });
    const { snapshots, events } = run(w, 6, (s) => ({ ...input, jump: -s.com.z > runUp - 3.4 && -s.com.z < runUp + 1 }));
    const landed = events.find((e) => e.type === 'landing');
    const caught = snapshots.some((s) => s.mode === 'hang');
    if (landed && landed.type === 'landing' && landed.point.y > -0.3 && landed.point.z < -runUp - gap + 0.05 && !caught) best = gap;
    else if (gap > best + 0.6) break;
  }
  return best;
}

/** Standing long jump, toe to heel. */
export function standingJump(): { length: number; rise: number } {
  const long = run(flat, 2.5, (_, t) => ({ moveY: t > 0.3 && t < 0.8 ? 1 : 0, jump: t > 0.3 && t < 0.8 }));
  const land = long.events.find((e) => e.type === 'landing');
  const off = long.events.find((e) => e.type === 'takeoff');
  const up = run(flat, 2, (_, t) => ({ jump: t > 0.3 && t < 0.8 }));
  return {
    length: land?.type === 'landing' && off?.type === 'takeoff' ? off.point.z - land.point.z : 0,
    rise: Math.max(...up.snapshots.map((s) => s.com.y)) - 0.98,
  };
}

/** Metres along the wall between the first and the last foot on it, and the time between them. */
export function wallRunLength(): { length: number; seconds: number } {
  const w = worldOf((g) => {
    g.block(-6, 6, -1, 0, 6, -14, MAT.asphalt);
    g.block(1.5, 2, -4, 6, -6, -40, MAT.concrete);
  });
  let best = { length: 0, seconds: 0 };
  for (const yaw of [-0.1, -0.16, -0.22, -0.3]) {
    const { events } = run(w, 4.5, (s) => ({ ...GO, yaw, jump: s.com.z < -10 }), { at: { x: 1.1 - Math.tan(-yaw) * 13, y: 0, z: 0 }, yaw });
    const steps = events.filter((e) => e.type === 'footfall' && e.kind === 'wall');
    const a = steps[0];
    const b = steps.at(-1);
    if (a?.type !== 'footfall' || b?.type !== 'footfall') continue;
    const length = Math.hypot(a.point.x - b.point.x, a.point.z - b.point.z);
    if (length > best.length) best = { length, seconds: (b.tick - a.tick) / 120 };
  }
  return best;
}

/** What happens after stepping off a height, with and without asking for a roll. */
export function dropFrom(height: number, roll: boolean): string {
  const w = worldOf((g) => {
    g.block(-3, 3, 0, height, 4, -4, MAT.concrete);
    g.block(-6, 6, -1, 0, 4, -60, MAT.asphalt);
  });
  const { events } = run(w, 5, (s) => ({ ...GO, crouch: roll && s.mode === 'air' && s.altitude < 1.4 }), { at: { x: 0, y: height, z: 0 } });
  const land = events.find((e) => e.type === 'landing' && e.point.y < height - 0.5);
  return land?.type === 'landing' ? land.result : 'none';
}

/** Highest ledge reached from a run with jump held, over flat ground. */
export function highestLedge(): number {
  let best = 0;
  for (let h = 1.6; h <= 4.4; h += 0.1) {
    const w = worldOf((g) => {
      g.block(-3, 3, -1, 0, 4, -12, MAT.asphalt);
      g.block(-3, 3, 0, h, -8, -14, MAT.render);
    });
    const { snapshots } = run(w, 6, (s) => ({ ...GO, sprint: -s.com.z < 4, jump: -s.com.z > 5 }));
    if (snapshots.some((s) => s.com.y > h + 0.7 && -s.com.z > 8)) best = h;
  }
  return best;
}

export function slideDistance(): number {
  const { snapshots } = run(flat, 7, (s) => ({ ...GO, crouch: -s.com.z > 14 }));
  const slide = snapshots.filter((s) => s.mode === 'slide');
  return slide.length ? (slide[0] as PlayerSnapshot).com.z - (slide.at(-1) as PlayerSnapshot).com.z : 0;
}

/** Milliseconds from the press to toe-off for presses at every phase of a stride. */
export function jumpLatency(input: Partial<InputFrame>, assist = ASSIST.light): { first: number; median: number; worst: number } {
  const times: number[] = [];
  for (let k = 0; k < 36; k++) {
    const press = 3 + k / 120;
    const { events } = run(flat, 4.2, (_, t) => ({ ...input, jump: t > press && t < press + 0.4 }), { assist });
    const off = events.find((e) => e.type === 'takeoff');
    times.push(off ? (off.tick / 120 - press) * 1000 : 1000);
  }
  times.sort((a, b) => a - b);
  return { first: times[0] as number, median: times[18] as number, worst: times[35] as number };
}

export interface TakeOffs {
  /** Metres between the edge and the take-off foot: median, 90th percentile and worst. */
  median: number;
  p90: number;
  worst: number;
  /** Share within 0.3 m. */
  close: number;
  /** Presses after which nobody jumped. */
  missed: number;
  /** Largest change of speed between the last steps before the plant, m/s. */
  surge: number;
}

/** Where a sprint takes off when the press comes `early` seconds before the body reaches the edge, for every phase of the stride. */
export function takeOffs(early: number, input: Partial<InputFrame> = GO, assist = ASSIST.light): TakeOffs {
  const gaps: number[] = [];
  let missed = 0;
  let surge = 0;
  for (let k = 0; k < 21; k++) {
    const edge = 15 + k * 0.1;
    const w = worldOf((g) => {
      g.block(-3, 3, -9, 0, 4, -edge, MAT.concrete);
      g.block(-3, 3, -9, 0, -edge - 3, -edge - 20, MAT.concrete);
    });
    let pressed = -1;
    const { events, snapshots } = run(w, 5, (s, t) => {
      if (pressed < 0 && edge + s.com.z < early * speed(s)) pressed = t;
      return { ...input, jump: pressed >= 0 && t - pressed < 0.12 };
    }, { assist });
    const off = events.find((e) => e.type === 'takeoff');
    if (off?.type !== 'takeoff') {
      missed++;
      continue;
    }
    gaps.push(edge + off.point.z);
    const steps = events.filter((e) => e.type === 'footfall' && e.tick < off.tick).slice(-4).map((e) => speed(snapshots[e.tick] as PlayerSnapshot));
    for (let i = 1; i < steps.length; i++) surge = Math.max(surge, Math.abs(steps[i]! - steps[i - 1]!));
  }
  gaps.sort((a, b) => a - b);
  const at = (q: number): number => gaps[Math.min(gaps.length - 1, Math.floor(q * gaps.length))] ?? NaN;
  return { median: at(0.5), p90: at(0.9), worst: at(1), close: gaps.filter((x) => x <= 0.3).length / 21, missed, surge };
}

/** Distance and time to stop from full sprint. */
export function stopping(): { metres: number; seconds: number } {
  const { snapshots } = run(flat, 9, (_, t) => (t < 5 ? GO : {}));
  const from = snapshots[5 * 120] as PlayerSnapshot;
  const still = snapshots.findIndex((s, i) => i > 600 && speed(s) < 0.4);
  return { metres: from.com.z - (snapshots[still] as PlayerSnapshot).com.z, seconds: (still - 600) / 120 };
}

/** Turning circle of a full sprint while the view turns steadily. */
export function turning(): { radius: number; speed: number } {
  const open = worldOf((g) => g.block(-80, 80, -1, 0, 80, -80, MAT.asphalt));
  const { snapshots } = run(open, 9, (_, t) => ({ ...GO, yaw: Math.max(0, t - 4) * 1.4 }));
  const s = snapshots.slice(-240);
  const v = s.reduce((a, q) => a + speed(q), 0) / s.length;
  let turned = 0;
  for (let i = 1; i < s.length; i++) {
    const a = Math.atan2(s[i]!.velocity.x, s[i]!.velocity.z) - Math.atan2(s[i - 1]!.velocity.x, s[i - 1]!.velocity.z);
    turned += Math.abs(a - 2 * Math.PI * Math.round(a / (2 * Math.PI)));
  }
  return { radius: (v * 2) / turned, speed: v };
}

export function measureAll(): Record<string, unknown> {
  const r = (x: number): number => Math.round(x * 100) / 100;
  const round = (o: object): object => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, typeof v === 'number' ? r(v) : v]));
  return {
    sprint: round(gaitAt(GO)),
    run: round(gaitAt({ moveY: 1 })),
    walk: round(gaitAt({ moveY: 0.5 })),
    speedAfter1s: r(speedAfter(1)),
    speedAfter2_8s: r(speedAfter(2.8)),
    standing: round(standingJump()),
    longestGapSprint: longestGap(),
    longestGapRun: longestGap({ moveY: 1 }),
    wallRun: round(wallRunLength()),
    highestLedge: r(highestLedge()),
    slide: r(slideDistance()),
    stopping: round(stopping()),
    turning: round(turning()),
    latencySprintMs: round(jumpLatency(GO)),
    latencyRunMs: round(jumpLatency({ moveY: 1 })),
    latencyStandMs: round(jumpLatency({})),
    takeOffs: Object.fromEntries([0.5, 0.4, 0.3, 0.2, 0.1, 0.03, -0.05].map((t) => [`${t * 1000} ms before`, round(takeOffs(t))])),
    drops: Object.fromEntries([1, 1.8, 2.2, 2.6, 3.5, 5, 6, 8, 10].map((h) => [h, `${dropFrom(h, false)} / ${dropFrom(h, true)}`])),
  };
}
