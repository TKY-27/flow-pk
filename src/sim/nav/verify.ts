import * as M from '../../core/exact';
import type { CollisionWorld } from '../collision';
import { DT } from '../contract';
import { Player } from '../player';
import { BODY } from '../tuning';
import { distH, mad, type V3 } from '../vec';
import { Driver, FITNESS, type Stage } from './driver';
import type { NavGrid } from './grid';
import { type Candidate, heading, INTERCEPTOR, type Link, type Mover, RUNNER, runOut, WARDEN } from './links';

/** Things a person of this kind does not even try. */
function willing(m: Mover, c: Candidate): boolean {
  if (m === WARDEN) return c.kind === 'ladder' ? c.rise < 7 : c.gap <= 1.25 && c.rise <= 1.2 && c.rise >= -1.6;
  if (m === INTERCEPTOR) return c.gap <= 5 && c.rise >= -4.4 && c.rise <= 3.1;
  return true;
}

/** Room for the run-up that this crossing deserves, metres. */
export const wantedRun = (gap: number, rise: number): number => (gap < 0.8 && rise < 0.5 ? 1 : gap < 0.8 && rise > 1.4 ? 3.2 : 1.8 + gap * 1.5);

/** Share of full pace per trial: tired, careful and wounded people use the same ways. */
const PACES = [1, 1, 0.8, 0.92, 0.7];

export interface Trial {
  ok: boolean;
  time: number;
  end: V3;
  /** What went wrong, for tools. */
  why: string;
}

/** One person tries the crossing in the real world with the real controller. */
export function attempt(world: CollisionWorld, g: NavGrid, c: Candidate, m: Mover, seed: number, skill: { pace: number; late: number } | null = null): Trial {
  const off = g.at(c.from);
  const at = g.at(c.to);
  const dir = heading(c.dir);
  const run = Math.min(c.run, wantedRun(c.gap, c.rise) + (seed % 3) * 0.5);
  // Nobody arrives at a run-up exactly on the line and square to the edge, and most people come round a corner.
  const side = ((seed % 3) - 1) * 0.28;
  const across = { x: -dir.z, y: 0, z: dir.x };
  const line = mad(off, dir, -run);
  const start = mad(line, across, side);
  // At the height of the ground there, which slopes. A saw-tooth roof has another floor two metres lower right behind it.
  let back = c.from;
  for (let n = g.next(back, (c.dir + 4) & 7); n >= 0 && distH(g.at(n), off) < run + 0.1; n = g.next(n, (c.dir + 4) & 7)) back = n;
  start.y = g.y[back]!;
  let under = g.near(start, 0.6);
  // Beside the line there may be a wall, and houses are hollow.
  if (under < 0 || !world.clear({ ...off, y: off.y + 0.9 }, { ...start, y: start.y + 0.9 })) Object.assign(start, g.at((under = back)));
  if (under >= 0) Object.assign(start, g.room[under] === 0 ? g.at(under) : { y: g.y[under]! });
  const stages: Stage[] = [{ at, narrow: g.narrow(c.to), cross: { kind: c.kind, off, gap: c.gap, rise: c.rise, index: 0, out: runOut(g, c.to, c.dir) } }];
  // Nobody crosses in order to stand there. Go on to the side afterwards, where there is somewhere to go.
  const on = [1, -1].map((s) => g.near(mad(at, across, s * (seed % 2 ? 2.4 : -2.4)), 0.5, 0.4, 0.4)).find((k) => k >= 0 && k !== c.to && g.straight(c.to, k));
  if (on !== undefined) stages.push({ at: g.at(on), cross: null, rim: g.room[on]! < 3 });
  let from = start;
  if (seed % 3 === 0 && under >= 0) {
    const corner = [1, -1].map((s) => g.near(mad(line, across, s * 2.2), 0.5)).find((k) => k >= 0 && g.straight(k, under));
    if (corner !== undefined) {
      stages.unshift({ at: g.at(under), cross: null, rim: g.room[under]! < 3 });
      from = g.at(corner);
    }
  }
  const yaw = M.atan2(from === start ? -dir.x : from.x - start.x, from === start ? -dir.z : from.z - start.z);
  const player = new Player(world, { at: from, yaw, seed });
  player.condition = FITNESS[m].condition;
  const driver = new Driver();
  driver.slip = { late: skill?.late ?? 0, aim: -side * 0.1 };
  driver.face(yaw + side * 1.2);
  driver.follow(stages, from);
  let t = 0;
  let hurt = false;
  while (driver.state === 'going' && t < 14 + Math.max(0, c.rise)) {
    player.step(driver.frame(player, FITNESS[m].pace * (skill?.pace ?? (PACES[seed % PACES.length] as number))));
    for (const e of player.drain()) if (e.type === 'landing' && (e.result === 'hard' || e.result === 'fatal')) hurt = true;
    t += DT;
  }
  // It only counts when the body then comes to rest there on its feet.
  for (let i = 0; i < 160 && !hurt; i++) {
    player.step(driver.rest(player, null));
    for (const e of player.drain()) if (e.type === 'landing' && e.drop > 2) hurt = true;
  }
  const p = player.position;
  // A roll carries far, but it has to end on the ground that the link promises.
  const rest = g.near({ x: p.x, y: p.y - BODY.stand, z: p.z }, 0.8);
  const level = Math.abs(p.y - BODY.stand - at.y) < 0.9;
  const same = rest >= 0 && (rest === c.to || g.straight(c.to, rest) || (level && distH(p, at) < 3));
  const why = hurt || player.dead ? 'hurt'
    : driver.state !== 'arrived' ? `gave up: ${driver.why}`
    : player.mode !== 'ground' || Math.abs(player.velocity.y) >= 1 ? 'does not come to rest'
    : !same || distH(p, at) >= 10 ? 'ends somewhere else' : '';
  return { ok: why === '', time: t, end: { ...p }, why };
}

/** Share of runners who fall, among slow, late and early ones, over a gap that leads into the depth. A hard landing counts a tenth. */
export function danger(world: CollisionWorld, g: NavGrid, c: Candidate, trials = 12): number {
  let falls = 0;
  for (let i = 0; i < trials; i++) {
    const r = attempt(world, g, c, RUNNER, i + 1, { pace: [0.68, 0.76, 0.86, 1][i % 4]!, late: [0, 0.2, -0.2, 0.35, -0.35][i % 5]! * (1 - (i % 4) * 0.25) });
    if (r.ok) continue;
    falls += r.end.y - BODY.stand < Math.min(g.y[c.from]!, g.y[c.to]!) - 1.5 ? 1 : r.why === 'hurt' ? 0.1 : 0.02;
  }
  return falls / trials;
}

/** More than this under a gap, metres, and a slip is the end of the run. */
const DEEP = 4;
export function deadly(world: CollisionWorld, g: NavGrid, c: Candidate): boolean {
  if (c.kind !== 'jump' && c.kind !== 'drop') return false;
  const a = g.at(c.from);
  const b = g.at(c.to);
  const low = Math.min(a.y, b.y);
  return [0.3, 0.5, 0.7].some((k) => !world.raycast({ x: a.x + (b.x - a.x) * k, y: low + 0.5, z: a.z + (b.z - a.z) * k }, { x: 0, y: -1, z: 0 }, DEEP + 0.5));
}

/** Lets each kind of person try, and keeps the crossing if anyone can do it. */
export function verify(world: CollisionWorld, g: NavGrid, c: Candidate, trials = 3): Link | null {
  const time: Link['time'] = [Infinity, Infinity, Infinity];
  const risk: Link['risk'] = [1, 1, 1];
  let any = false;
  // On a wall top one failure in three is a fall into the street, so it must never fail.
  const perch = g.narrow(c.to) || g.narrow(c.from) || (c.gap > 0 && runOut(g, c.to, c.dir) < 2.5);
  if (perch) trials += 2;
  for (const m of [RUNNER, INTERCEPTOR, WARDEN] as const) {
    if (!willing(m, c) || (m === WARDEN && g.narrow(c.to))) continue;
    let made = 0;
    let sum = 0;
    let done = 0;
    for (let i = 0; i < trials; i++) {
      const r = attempt(world, g, c, m, i + 1);
      done++;
      if (r.ok) {
        made++;
        sum += r.time;
      } else if (perch || (i === 1 && made === 0)) break;
    }
    if (made < (perch ? trials : 2)) continue;
    any = true;
    time[m] = sum / made;
    risk[m] = m === RUNNER && deadly(world, g, c) ? danger(world, g, c) : m === RUNNER ? 0.02 * (1 - made / done) : 1 - made / done;
  }
  return any ? { kind: c.kind, from: c.from, to: c.to, gap: c.gap, rise: c.rise, run: c.run, time, risk } : null;
}
