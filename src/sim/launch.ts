import * as M from '../core/exact';
import { footLimb, type Body, type ModeRun } from './body';
import type { Verb } from './contract';
import { Follow, type Plan } from './follow';
import { fallTime, push, riseSpeed, type Segment, type State, withinStrength } from './path';
import { type Ahead, type Arc, fly, footAt, LAND_LEG, room, STEP } from './perceive';
import { type Aim, Stride } from './stride';
import { surfaceProps } from './surfaces';
import { FALL, G, JUMP, RUN } from './tuning';
import { add, clamp, clamp01, distH, dot, lenH, lerp, mad, mul, norm, sub, v3, yawOf, type V3 } from './vec';

/** The foot a take-off would push from. */
export interface Launch {
  foot: 0 | 1;
  /** 1 just planted, 0 about to leave. */
  fresh: number;
  standing: boolean;
  nextGround: boolean;
  contactTime: number;
  /** The next foot is already on its way to the edge ahead. */
  fitted?: boolean;
}

export interface Option {
  name: string;
  score: number;
  /** A later step would serve better: distance ahead of the body where that foot should land, metres. */
  wait?: number | undefined;
  /** Ends in a fall the body does not take well. Only a fresh press asks for that, never a button that is still held. */
  hurts?: boolean;
  /** Ends in a fall nobody survives, or in nothing at all. */
  deadly?: boolean;
  /** Goes over open air to another roof. Never done unasked. */
  leap?: boolean;
  /** Speed at which it has to be approached, while waiting for it. */
  pace?: number;
  /** Where the hands will go, so that they can set out during the last strides. */
  coming?: Body['coming'];
  make: () => ModeRun | null;
}

/** A solved push-off: the plant segment and the state at toe-off. */
export interface Toe {
  segment: Segment;
  state: State;
}

const TOE_REACH = 0.55;
/** With no ground ahead for another step, the runner stays on the last toe for longer. */
const LAST_REACH = 0.62;

/** Height of the centre of mass at toe-off. The body rises over the planted leg while it pushes, up to the toes. */
const toeHeight = (b: Body, footY: number, vy: number, time: number): number =>
  clamp(b.p.y + ((b.v.y + vy) / 2) * time, footY + 0.88, footY + 1.14);

const SHORTEST = 0.055;

/** Contact time left for a push-off at average horizontal speed `v`. Under SHORTEST a leg cannot do anything useful. */
export function plantTime(b: Body, from: Launch, v: number): number {
  const foot = b.contacts[footLimb(from.foot)].point;
  const passed = dot(sub(b.p, foot), b.heading);
  const longest = lerp(JUMP.gather, JUMP.plant, clamp01(b.speed / 3));
  return from.standing ? longest : Math.min(longest, ((from.nextGround ? TOE_REACH : LAST_REACH) - passed) / Math.max(0.1, v));
}

/**
 * Pushes off to horizontal velocity `vh` and vertical speed `vy`. Returns null when the leg is too strained:
 * too little time on the foot, too much force, or more change of direction than friction allows.
 */
export function pushOff(b: Body, from: Launch, vh: V3, vy: number): Toe | null {
  const foot = b.contacts[footLimb(from.foot)];
  const v0 = v3(b.v.x, 0, b.v.z);
  const mean = mul(add(v0, vh), 0.5);
  const time = plantTime(b, from, lenH(mean));
  if (time < SHORTEST) return null;
  const change = lenH(sub(vh, v0));
  const grip = surfaceProps(foot.surface).sole;
  // Both feet against an edge push harder along than friction alone would let them.
  if (change > (from.standing ? 1.35 : 0.85) * grip * Math.max(0, vy - b.v.y + G * time)) return null;
  const p = mad(b.p, mean, time);
  p.y = toeHeight(b, foot.point.y, vy, time);
  const state = { p, v: v3(vh.x, vy, vh.z) };
  const now = v3(b.force.x, clamp(b.force.y, 0, 40) - G, b.force.z);
  const segment = push(from.standing ? 'legs' : 'leg', { p: b.p, v: b.v }, state, time, now);
  return withinStrength(segment, b.can.power) ? { segment, state } : null;
}

/** The strongest push-off up to `vy`. */
export function bestPushOff(b: Body, from: Launch, vh: V3, vy: number): Toe | null {
  for (let k = 1; k > 0.35; k -= 0.05) {
    const toe = pushOff(b, from, vh, vy * k);
    if (toe) return toe;
  }
  return null;
}

/** Horizontal speeds a take-off can leave with, most natural first. */
export function speeds(b: Body, from: Launch): number[] {
  const v = b.speed;
  if (from.standing || v < 2.2) return [2.6, 2, 3.1, 1.5, 4, JUMP.broad].map((s) => Math.min(s, v + JUMP.broad) * b.can.power);
  const s = b.assist.stride;
  return [0.96, 0.96 + gain(b), 0.96 - s, 0.8, 0.65].map((k) => v * k);
}

/** Share of speed the last step can still add. A jogger can surge into a jump; at full sprint nothing is left. */
const gain = (b: Body): number => b.assist.stride * clamp01((RUN.sprint - 0.4 - b.speed) / 3.5) + 0.02;

/** How far a take-off may turn away from the present direction of travel, radians. */
export const turnLimit = (b: Body): number => (b.speed < 1.5 ? Math.PI : b.speed < SLOW ? 1.9 : b.assist.aim + 0.5 / b.speed);
/** Below this speed one step can send the body anywhere ahead. Friction still has the last word in `pushOff`. */
export const SLOW = 3.2;

/** Take-off that brings the centre of mass through `target`, with the flight time to it. */
export function pushOffTo(b: Body, from: Launch, target: V3, minRise = 0.3, pace = speeds(b, from)): { toe: Toe; time: number } | null {
  const dir = norm(sub({ ...target, y: 0 }, { ...b.p, y: 0 }), b.heading);
  if (b.speed > 1.5 && M.acos(clamp(dot(dir, b.heading), -1, 1)) > turnLimit(b)) return null;
  const limit = (from.standing ? JUMP.standing : JUMP.running) * b.can.power;
  const foot = b.contacts[footLimb(from.foot)].point;
  for (const s of pace) {
    const vh = mul(dir, s);
    const mean = mul(add(v3(b.v.x, 0, b.v.z), vh), 0.5);
    const time = plantTime(b, from, lenH(mean));
    if (time < SHORTEST) continue;
    const start = mad(b.p, mean, time);
    // Friction may have turned the plant sideways a little, so aim from where the foot leaves.
    const left = sub(target, start);
    if (dot(left, dir) < 0.05) continue;
    const flight = lenH(left) / s;
    // The toe-off height depends on the rise asked for; two rounds settle it.
    let vy = riseSpeed(target.y - (foot.y + 1.07), flight);
    for (let i = 0; i < 2; i++) vy = riseSpeed(target.y - toeHeight(b, foot.y, vy, time), flight);
    if (vy < minRise || vy > limit) continue;
    const toe = pushOff(b, from, v3(left.x / flight, 0, left.z / flight), vy);
    if (toe) return { toe, time: flight };
  }
  return null;
}

export const plantContact = (b: Body, from: Launch, until: number): Plan['contacts'] => {
  const c = b.contacts[footLimb(from.foot)];
  const list = [{ limb: footLimb(from.foot), from: 0, to: until, point: c.point, normal: c.normal, surface: c.surface, weight: 1 }];
  const second = b.contacts[footLimb(from.foot === 0 ? 1 : 0)];
  if (from.standing && second.active) {
    list.push({ limb: footLimb(from.foot === 0 ? 1 : 0), from: 0, to: until, point: second.point, normal: second.normal, surface: second.surface, weight: 0.5 });
  }
  return list;
};

/** Value of ending a flight like this, for the player's evident purpose. Shared by jumps, kicks and releases. */
export function scoreArc(b: Body, arc: Arc, start: V3, feetY: number, edge: number | null): number {
  if (arc.kind === 'none') return -3;
  const length = distH(arc.point, start);
  if (arc.kind === 'wall') return -1;
  const dir = norm(sub({ ...arc.point, y: 0 }, { ...start, y: 0 }), b.heading);
  const space = room(b.world, arc.point, dir);
  const crossing = edge !== null && length > edge + 0.15;
  const up = arc.point.y - feetY;
  const impact = -dot(arc.velocity, arc.normal);
  let score = crossing ? 2.4 : up > 0.42 ? 2 : 0.8;
  if (edge !== null && !crossing) score -= 0.4;
  // Of two ways across, the flatter one is kinder to the knees.
  score -= 0.15 * Math.max(0, impact - FALL.hands);
  if (impact > FALL.legs) score -= 1.2;
  if (impact > FALL.roll) score -= 4;
  if (space.before < 0.15) score -= 0.5;
  if (space.after < 0.3 && b.speed > 4.5) score -= 0.2;
  score -= 0.12 * Math.max(0, -up);
  // Looking at a landing means wanting it.
  const eye = b.eye;
  const pitch = M.atan2(arc.point.y - eye.y, Math.max(0.3, distH(arc.point, eye)));
  score -= 0.35 * Math.min(1, Math.abs(pitch - b.input.pitch));
  score += 0.1 * length;
  return score;
}

export interface Leap {
  toe: Toe;
  arc: Arc;
  score: number;
}

/** Every distinct flight this foot could send the body on along `dir`. */
export function leaps(b: Body, from: Launch, dir: V3, edge: number | null): Leap[] {
  const out: Leap[] = [];
  const top = (from.standing ? JUMP.standing : JUMP.running) * b.can.power;
  const feetY = b.contacts[footLimb(from.foot)].point.y;
  const still = b.speed < 1.2 && b.wishSpeed === 0;
  // Up on the spot is what is left where every way ahead is blocked.
  const pace = still ? [0] : from.standing ? [...speeds(b, from), 0] : speeds(b, from).slice(0, b.speed < 2.2 ? 6 : 3);
  // A tap that is already released asks for less than a held button.
  const strength = b.input.jump ? [1, 0.82, 0.62] : [0.78, 0.6];
  for (const s of pace) {
    for (const k of strength) {
      const toe = bestPushOff(b, from, mul(dir, s), top * k);
      if (!toe) continue;
      const arc = fly(b.world, toe.state.p, toe.state.v, 2.4);
      out.push({ toe, arc, score: scoreArc(b, arc, b.p, feetY, edge) + 0.12 * k - (s === pace[0] ? 0 : 0.08) });
    }
  }
  // Sampled flights miss small targets, so also solve for what is actually there to land on.
  if (!still) {
    for (const spot of platforms(b, dir, feetY, edge)) {
      const solved = pushOffTo(b, from, spot, 0.6);
      if (!solved) {
        b.why?.(`jump: no take-off lands at ${distH(spot, b.p).toFixed(1)} m, ${(spot.y - LAND_LEG - feetY).toFixed(1)} m up`);
        continue;
      }
      const arc = fly(b.world, solved.toe.state.p, solved.toe.state.v, 2.4);
      if (arc.kind === 'land' && Math.abs(arc.com.y - spot.y) < 0.35) out.push({ toe: solved.toe, arc, score: scoreArc(b, arc, b.p, feetY, edge) + 0.1 });
    }
  }
  const best = (): Leap[] => out.sort((x, y) => y.score - x.score);
  // Landing at speed on something short with nothing behind it is a fall with a delay. Checked until a favourite passes.
  const seen = new Set<Leap>();
  for (let l = best()[0]; l && !seen.has(l); l = best()[0]) {
    seen.add(l);
    const { arc } = l;
    if (arc.kind === 'land' && runsOut(b, arc.point, dir, lenH(arc.velocity))) l.score -= 2.2;
    b.why?.(`jump: lands ${distH(arc.point, b.p).toFixed(1)} m away at ${(arc.point.y - feetY).toFixed(1)} m, ${lenH(arc.velocity).toFixed(1)} m/s: ${l.score.toFixed(1)}`);
  }
  return best();
}

/** Whether a body landing at `p` with speed `v` along `dir` cannot stop in time and has nowhere to go from the edge. */
export function runsOut(b: Body, p: V3, dir: V3, v: number): boolean {
  const need = (v * v) / 16 + 0.1;
  const fall = b.safeFall;
  let y = p.y;
  for (let d = 0.15; d < need; d += 0.2) {
    const at = mad(p, dir, d);
    if (b.world.raycast({ x: at.x - dir.x * 0.2, y: y + STEP + 0.05, z: at.z - dir.z * 0.2 }, dir, 0.2)) return false;
    const hit = b.world.raycast({ x: at.x, y: y + STEP + 0.05, z: at.z }, { x: 0, y: -1, z: 0 }, STEP + 0.05 + fall);
    if (hit) {
      y = hit.point.y;
      continue;
    }
    if (v < 2.5) return true;
    const arc = fly(b.world, { x: at.x, y: y + 1.1, z: at.z }, { ...mul(dir, v * 0.95), y: JUMP.running * 0.9 * b.can.power }, 1.9);
    return arc.kind === 'none' || (arc.kind === 'land' && harms(b, arc));
  }
  return false;
}

/** Where the centre of mass should be to land on each separate top along `dir`: near its front and at its middle. */
function platforms(b: Body, dir: V3, feetY: number, edge: number | null): V3[] {
  if (edge === null) return [];
  const step = 0.13;
  const out: V3[] = [];
  let start = -1;
  let level = 0;
  const close = (end: number): void => {
    if (start < 0) return;
    const length = end - start;
    const lead = clamp(b.speed * 0.06, 0.05, 0.4);
    for (const d of length < 0.7 ? [start + length / 2] : [start + 0.3, start + Math.min(1.1, length / 2)]) {
      out.push({ ...mad(b.p, dir, d - lead), y: level + LAND_LEG });
    }
    start = -1;
  };
  for (let d = edge + 0.4; d < edge + 6.5 && out.length < 8; d += step) {
    const o = mad(b.p, dir, d);
    o.y = feetY + 1.25;
    const hit = b.world.raycast(o, { x: 0, y: -1, z: 0 }, 7.5);
    const y = hit && hit.face.y > 0.6 ? hit.point.y : null;
    if (start >= 0 && (y === null || Math.abs(y - level) > 0.2)) close(d - step);
    if (y !== null && y > feetY - 6) {
      if (start < 0) start = d;
      level = y;
    }
  }
  close(edge + 6.5);
  return out;
}

/** Turns the arc's coarse landing into an exact foothold and touchdown time. */
export function aimAt(b: Body, state: State, arc: Arc, stick: boolean): Aim | null {
  const time = fallTime(state.v.y, arc.point.y + LAND_LEG - state.p.y);
  if (time === null) return null;
  const h = norm(v3(state.v.x, 0, state.v.z), b.heading);
  const speed = lenH(state.v);
  const lead = stick ? clamp(speed * 0.13, 0, 0.45) : clamp(speed * 0.06, 0, 0.4);
  const at = mad(state.p, v3(state.v.x, 0, state.v.z), time);
  for (const s of [lead, lead * 0.4, 0, -0.15, lead + 0.15]) {
    const hold = footAt(b.world, at.x + h.x * s, at.z + h.z * s, arc.point.y + 0.35, arc.point.y - 0.12);
    if (hold && Math.abs(hold.point.y - arc.point.y) < 0.12) return { ...hold, ticks: Math.round(time * 120), stick };
  }
  // Treads and gratings: the very spot the flight was found to end on.
  return { point: arc.point, normal: arc.normal, surface: arc.surface, ticks: Math.round(time * 120), stick };
}

/** Whether a landing is more than the legs, or a roll that is being asked for, can take. */
export const harms = (b: Body, arc: Arc): boolean => -dot(arc.velocity, arc.normal) > (b.input.crouch ? FALL.roll : FALL.legs * lerp(0.8, 1, b.condition));

/** Turns a leap into a running or standing jump. */
export function jump(b: Body, from: Launch, leap: Leap, ahead: Ahead): Option {
  const { arc } = leap;
  const speed = b.speed;
  return {
    name: `jump (${arc.kind})`,
    score: leap.score,
    deadly: arc.kind === 'none' || (arc.kind === 'land' && -dot(arc.velocity, arc.normal) > FALL.roll),
    hurts: arc.kind === 'none' || (arc.kind === 'land' && harms(b, arc)),
    make: () => {
      const dir = norm(v3(leap.toe.state.v.x, 0, leap.toe.state.v.z), b.heading);
      let toe = leap.toe;
      let stick = false;
      let aim: Aim | null = null;
      if (arc.kind === 'land') {
        const space = room(b.world, arc.point, dir);
        const depth = space.before + space.after;
        stick = b.wishSpeed === 0 || (depth < 0.85 && speed < 5.6);
        // Nudge the speed so the feet meet the platform with some margin, within what a stride can change.
        const lack = space.before < 0.3 ? 0.3 - space.before : space.after < 0.3 && space.before > 0.45 ? space.after - 0.3 : 0;
        const nudge = clamp(lack / arc.time, -1, 1) * Math.min(1, b.assist.stride * 10);
        const limit = b.assist.stride * Math.max(speed, 2.5);
        if (nudge !== 0) {
          const s = lenH(toe.state.v) + clamp(nudge, -limit, Math.min(limit, (gain(b) + 0.02) * speed));
          const better = pushOff(b, from, mul(dir, s), toe.state.v.y);
          if (better) toe = better;
        }
        aim = aimAt(b, toe.state, arc, stick);
      }
      const gap = ahead.edge;
      const error = gap === null ? 0 : gap - distH(toe.state.p, b.p) - 0.15;
      const verb: Verb = stick && gap !== null ? 'precision' : from.standing || speed < 2.2 ? 'standing-jump' : gap !== null && arc.kind === 'land' && room(b.world, arc.point, dir).after < 0.8 ? 'stride' : 'jump';
      return leave(b, from, toe, verb, gap === null ? 1 : clamp01(1.15 - Math.abs(error) / 1.1), error, aim);
    },
  };
}

/** Executes a push-off and hands over to free flight. */
export function leave(b: Body, from: Launch, toe: Toe, verb: Verb, quality: number, error: number, aim: Aim | null): ModeRun {
  b.takeJump();
  const T = toe.segment.time;
  return new Follow(b, {
    verb,
    segments: [toe.segment],
    contacts: plantContact(b, from, T),
    poses: [
      { t: 0, pitch: b.pitch.value, roll: b.roll.value, stature: 0.88 },
      { t: T, pitch: 0.1, roll: 0, stature: 1.05 },
    ],
    exit: 'air',
    quality,
    error,
    yaw: yawOf(lenH(toe.state.v) > 1 ? v3(toe.state.v.x, 0, toe.state.v.z) : b.look),
    then: (body) => {
      body.emit({ type: 'takeoff', tick: body.tick, verb, point: { ...body.contacts[footLimb(from.foot)].point }, surface: body.surface, velocity: { ...body.v }, quality });
      body.liftAll();
      body.apex = body.p.y;
      return new Stride('flight', { aim, foot: from.foot, launched: true });
    },
  });
}
