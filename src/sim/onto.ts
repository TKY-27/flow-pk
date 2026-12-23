import type { Body, ModeRun } from './body';
import { catchSegment, feetOnWall, hands, hangPoint, holdOn, overLedge, roomOn, wallFoot } from './climb';
import type { Verb } from './contract';
import { Follow, type Plan } from './follow';
import { Hang } from './hang';
import { type Launch, plantContact } from './launch';
import { ballistic, type PathContact, peakForce, push, type Segment, segEnd, type State, withinStrength } from './path';
import { type Ledge, ledges, topOf } from './perceive';
import { Stride } from './stride';
import { BODY, FALL, G } from './tuning';
import { passable } from './vault';
import { clamp, dist, dot, lerp, mad, mul, sub, v3, yawOf, type V3 } from './vec';

/**
 * Answers that always exist. The other climbs look for the clean way and give up where a body could not do it well; these
 * two take the runner up from wherever they are, at the price of some speed and grace.
 */

/** Most a body takes when it meets a wall, m/s²: more than it likes, less than breaks it. */
const HARD = 170;

/** The same push with as much more time as a body needs for it. Out of a fast fall it takes longer than out of a run. */
function eased(time: number, make: (time: number) => Segment): Segment {
  let segment = make(time);
  for (let T = time * 1.25; peakForce(segment) > HARD && T < 0.5; T *= 1.25) segment = make(T);
  return segment;
}

/** Runs into the wall hands and one foot first, turns the speed upwards and goes on over the edge. From any foot, or from the air. */
export const scale = (b: Body, from: Launch | null, l: Ledge): Plan | null =>
  against(b, from, l, false) ?? against(b, from, l, true);

/** `easy` rises no more than it takes to hang from the edge, for edges that cannot be climbed over at once. */
function against(b: Body, from: Launch | null, l: Ledge, easy: boolean): Plan | null {
  const inward = mul(l.out, -1);
  const away = (p: V3): number => dot(sub(p, l.point), l.out);
  const near = away(b.p) < 0.5;
  const into = near ? 0 : Math.max(1.8, dot(b.v, inward));
  /** Upward speed that carries the hips from `y` to where they hang. */
  const lift = (y: number): number => Math.sqrt(2 * G * Math.max(0.02, hangPoint(l).y - y + 0.05));
  const refuse = (reason: string): null => (b.why?.(`scale: ${reason}`), null);
  if (away(b.p) < 0 || away(b.p) > 3 || l.point.y - b.p.y > 2.3) return refuse(`edge ${away(b.p).toFixed(2)} m away, ${(l.point.y - b.p.y).toFixed(2)} m up`);
  // The faster, the longer the leg that meets the wall.
  const first = clamp(0.4 + into * 0.075, 0.5, 0.95);
  const segments: Segment[] = [];
  const contacts: PathContact[] = [];
  let s: State = { p: b.p, v: b.v };
  let t = 0;
  const add = (segment: Segment): void => {
    segments.push(segment);
    s = segEnd(segment);
    t += segment.time;
  };
  if (from) {
    const time = near ? 0.2 : 0.11;
    const rise = Math.min(clamp((l.point.y - b.p.y) * 2.6, 1.2, 3.2) * b.can.power, easy ? lift(b.p.y) : 9);
    // Whoever leans on the wall comes off it far enough to get past the edge.
    const ahead = mad(b.p, inward, near ? Math.min(0, away(b.p) - 0.4) : Math.min(into * time, Math.max(0, away(b.p) - 0.4)));
    contacts.push(...plantContact(b, from, time));
    add(eased(time, (T) => push('leg', { p: b.p, v: b.v }, { p: { ...ahead, y: b.p.y + rise * T * 0.55 }, v: { ...mul(inward, into), y: rise } }, T)));
  }
  const gap = away(s.p) - first;
  if (gap > 0.02) add(ballistic({ p: s.p, v: { ...mul(inward, into), y: s.v.y } }, gap / into));
  // On the wall: what was speed becomes height, as far as a sole grips.
  const time = near ? 0.14 : clamp((2 * (away(s.p) - 0.38)) / into, 0.14, 0.32);
  const up = easy ? lift(s.p.y + s.v.y * time * 0.7) : clamp(s.v.y * 0.7 + into * 0.45 - G * time * 0.5, 1.2, 3.1) * b.can.power;
  const met = t;
  const foot = wallFoot(b, s.p, l.out, from?.foot === 0 ? 1 : -1, 0.5);
  const high = { ...mad(s.p, l.out, Math.min(0, 0.38 - away(s.p))), y: s.p.y + ((s.v.y + up) / 2) * time };
  // Along the wall the body stops where it is.
  const arrived = s;
  add(eased(time, (T) => push('brace', arrived, { p: high, v: v3(0, up, 0) }, T)));
  if (foot) contacts.push({ limb: from?.foot === 0 ? 'rightFoot' : 'leftFoot', from: met, to: t - 0.01, ...foot, weight: 0.8 });
  // Higher than the hands get from here: the rise carries the body on until they do.
  const float = clamp((l.point.y - s.p.y - BODY.reach + 0.12) / up, 0, up / G);
  if (float > 0.01) add(ballistic(s, float));
  if (!passable(b, segments, 0.13)) return refuse('something in the way');
  const poses: Plan['poses'] = [
    { t: 0, pitch: b.pitch.value, roll: b.roll.value, stature: 0.9 },
    { t: met, pitch: -0.05, roll: 0, stature: 0.88 },
  ];
  const common = { quality: 0.4, error: 0, yaw: yawOf(inward), verb: 'wall-climb' as Verb };
  const over = overLedge(b, s, t, l, v3(0, -G, 0));
  if (over) return { ...common, segments: [...segments, ...over.segments], contacts: [...contacts, ...over.contacts], poses: [...poses, ...over.poses], exit: over.exit, then: over.then };
  const seg = catchSegment(b, s, l);
  const grip = hands(b, l, t, t + 5);
  if (!seg || !grip) return refuse(`the hands do not get there (${grip ? 'too fast' : 'no hold'} at ${l.point.y.toFixed(2)}, headroom ${l.headroom.toFixed(1)}, body ${away(s.p).toFixed(2)} m off, ${(l.point.y - s.p.y).toFixed(2)} m under, ${s.v.y.toFixed(1)} m/s up)`);
  return { ...common, segments: [...segments, seg], contacts: [...contacts, ...grip], poses: [...poses, { t: t + seg.time, pitch: 0, roll: 0, stature: 0.95 }], exit: 'hang', then: holdOn(l) };
}

/** The next edge up or down the same wall, set back or jutting out by up to an arm's length. Those in `tried` led nowhere. */
function others(b: Body, l: Ledge, low: number, high: number, tried: readonly V3[]): Ledge[] {
  const inward = mul(l.out, -1);
  const found: Ledge[] = [];
  // Looked for behind the wall, the underside of a lintel passes for an edge. A hand would have to go through the wall to it.
  const open = (p: V3): boolean => b.world.clear({ ...mad(l.point, l.out, 0.3), y: p.y + 0.09 }, { ...p, y: p.y + 0.09 });
  for (const set of [0, 0.25, 0.5, -0.3]) {
    for (const e of ledges(b.world, mad(l.point, inward, set), inward, l.point.y + low, l.point.y + high)) {
      if (dot(e.out, l.out) > 0.5 && Math.abs(dot(sub(e.point, l.point), l.out)) < 0.65 && open(e.point) && !tried.some((p) => Math.abs(p.y - e.point.y) < 0.12 && dist(p, e.point) < 1.2) && !found.some((f) => dist(f.point, e.point) < 0.08)) found.push(e);
    }
  }
  return found;
}

/** Hand over hand from one edge to another on the same wall. */
export function change(b: Body, l: Ledge, next: Ledge, tried: readonly V3[]): ModeRun | null {
  const goal: State = { p: hangPoint(next), v: v3() };
  // Out round whatever the edge juts out over.
  const out = Math.max(0, dot(sub(next.point, l.point), l.out)) + 0.12;
  const round = mad(mad(b.p, sub(goal.p, b.p), 0.5), l.out, out);
  const time = clamp((dist(round, b.p) + dist(goal.p, round)) / 2.1, 0.28, 1.1);
  const via: State = { p: round, v: mul(sub(goal.p, b.p), 1.2 / time) };
  const segments = [push('brace', { p: b.p, v: b.v }, via, time / 2, v3(), v3()), push('brace', via, goal, time / 2, v3(), v3())];
  const grip = hands(b, next, 0, 0);
  if (!grip || !b.fits(goal.p, false, 0.95) || !passable(b, segments, 0.12)) {
    b.why?.(`from edge to edge: ${grip ? (b.fits(goal.p, false, 0.95) ? 'something in between' : 'no room to hang') : 'no hold'} at ${(next.point.y - l.point.y).toFixed(2)} m`);
    return null;
  }
  const contacts = grip.flatMap((g): PathContact[] => {
    const [off, on] = g.limb === 'rightHand' ? [0.2, 0.55] : [0.5, 0.88];
    const old = b.contacts[g.limb];
    return [{ ...g, from: 0, to: time * off, point: old.point, normal: old.normal }, { ...g, from: time * on, to: time + 1 }];
  });
  return new Follow(b, {
    verb: 'climb-up', segments, contacts, exit: 'hang', quality: 1, error: 0, yaw: yawOf(mul(next.out, -1)), then: (body) => new Hang(body, next, tried),
    poses: [{ t: 0, pitch: 0.05, roll: 0, stature: 0.95 }, { t: time * 0.5, pitch: 0.12, roll: 0.08, stature: 0.9 }, { t: time, pitch: 0.05, roll: 0, stature: 0.95 }],
  });
}

/** Up onto straight arms on this edge and from there over something that lies or stands on it. */
function press(b: Body, l: Ledge, next: Ledge): ModeRun | null {
  const away = dot(sub(b.p, l.point), l.out);
  const time = 0.62;
  const now = v3(b.force.x, b.force.y - G, b.force.z);
  const first = push('mixed', { p: b.p, v: b.v }, { p: { ...mad(b.p, l.out, 0.3 - away), y: l.point.y + 0.12 }, v: v3(0, 1.2, 0) }, time, now, v3(0, -3, 0));
  const over = passable(b, [first], 0.12) ? overLedge(b, segEnd(first), time, next, v3(0, -3, 0)) : null;
  const old = hands(b, l, 0, time - 0.02);
  if (!over || !old) return null;
  return new Follow(b, {
    verb: 'climb-up', segments: [first, ...over.segments], contacts: [...old, ...over.contacts], exit: over.exit, then: over.then, quality: 1, error: 0, yaw: yawOf(mul(l.out, -1)),
    poses: [{ t: 0, pitch: 0.05, roll: 0, stature: 0.95 }, { t: time * 0.6, pitch: 0.3, roll: 0, stature: 0.85 }, ...over.poses],
  });
}

/** Whether an edge can be climbed over to stand on, or over and down. */
export const leadsOn = (b: Body, l: Ledge): boolean => roomOn(b, l, topOf(b.world, l.point, mul(l.out, -1))) !== undefined;

/** From an edge that cannot be climbed over to one above it. */
export function reachOn(b: Body, l: Ledge, tried: readonly V3[]): ModeRun | null {
  // Something that leads out comes first, then whatever is highest.
  const list = others(b, l, 0.2, 1.5, tried).sort((x, y) => Number(leadsOn(b, y)) - Number(leadsOn(b, x)) || y.point.y - x.point.y);
  for (const next of list) {
    const run = change(b, l, next, tried) ?? press(b, l, next);
    if (run) return run;
  }
  return null;
}

/** How far, how fast and how long the body slides down the wall, hands and feet braking, before it lets go to swing in. */
const SLIDES = [[0.35, 1.6, 0.5], [0.65, 2, 0.62], [0.95, 2.3, 0.75]] as const;

/** Out of a hang feet first through an opening under it and onto the floor inside, as from one balcony to the next below. */
export function swingIn(b: Body, l: Ledge): ModeRun | null {
  const inward = mul(l.out, -1);
  const away = dot(sub(b.p, l.point), l.out);
  for (const [drop, slide, time] of SLIDES) for (const inside of [0.65, 0.5, 0.9]) {
    const start = b.p.y - drop;
    // Seen from the opening, which begins somewhere below the hips.
    const spot = mad(b.p, inward, away + inside);
    const floor = [1, 1.4, 0.7].map((deep) => b.world.raycast({ ...spot, y: b.p.y - deep }, v3(0, -1, 0), 2.2)).find((hit) => hit && hit.face.y > 0.8);
    if (!floor) continue;
    const end = floor.point.y + BODY.stand * 0.78;
    const impact = Math.sqrt(slide ** 2 + 2 * G * (start - end));
    if (!(impact > slide) || impact > FALL.legs * lerp(0.8, 1, b.condition)) continue;
    const fall = (impact - slide) / G;
    const speed = (away + inside) / (fall + time * 0.25);
    const go: State = { p: { ...mad(b.p, inward, speed * time * 0.25), y: start }, v: { ...mul(inward, speed), y: -slide } };
    const segments = [push('brace', { p: b.p, v: b.v }, go, time, v3(b.force.x, b.force.y - G, b.force.z), v3()), ballistic(go, fall)];
    // Laid back, the hips lead and the shoulders follow behind and above them.
    const clear = passable(b, segments, 0.13, 0.025);
    const room = b.fits({ ...spot, y: floor.point.y + BODY.stand }, true, 0.9);
    const grip = hands(b, l, 0, time * 0.7);
    if (!clear || !room || !grip || !withinStrength(segments[0]!, b.can.grip)) {
      b.why?.(`swing in: ${!room ? 'no room inside' : !clear ? 'something in the way' : 'the arms do not hold that'}, ${inside} m behind the wall`);
      continue;
    }
    return new Follow(b, {
      verb: 'drop', segments, contacts: grip, exit: 'air', quality: 1, error: 0, yaw: yawOf(inward),
      poses: [
        { t: 0, pitch: 0.05, roll: 0, stature: 0.95 },
        { t: time, pitch: -0.4, roll: 0, stature: 0.8 },
        { t: time + fall * 0.5, pitch: -0.6, roll: 0, stature: 0.72 },
        { t: time + fall, pitch: 0, roll: 0, stature: 0.8 },
      ],
      then: (body) => {
        body.liftAll();
        body.noGrab = 45;
        return new Stride('flight', { launched: true });
      },
    });
  }
  return null;
}

/** The arms give this much between the catch and the hang, metres. */
const GIVE = 0.75;
/** Most the arms and legs take in that, m/s². It hurts nobody, but it is felt. */
const JOLT = 75;

/** Falls that a roll still saves, metres. */
const TAKEN = FALL.roll ** 2 / (2 * G);

/** Where the ground is too far to let go: down to an edge further down on the same wall, hands on it at the height of the shoulders, feet against the wall. */
export function fallTo(b: Body, l: Ledge): ModeRun | null {
  if (b.world.raycast(b.p, v3(0, -1, 0), BODY.stand + TAKEN)) return null;
  for (const next of others(b, l, -3.2, -1, [])) {
    const goal: State = { p: hangPoint(next), v: v3() };
    const drop = b.p.y - goal.p.y - GIVE;
    if (drop < 0.2) continue;
    const fall = Math.sqrt((2 * drop) / G);
    const from: State = { p: b.p, v: mul(sub({ ...goal.p, y: 0 }, { ...b.p, y: 0 }), 0.8 / fall) };
    const down = ballistic(from, fall);
    const caught = segEnd(down);
    const time = (1.7 * GIVE) / -caught.v.y;
    const segments = [down, push('brace', caught, goal, time, v3(), v3())];
    const grip = hands(b, next, fall, 9);
    if (!grip || peakForce(segments[1]!) > JOLT * b.can.grip || !b.fits(goal.p, false, 0.95) || !passable(b, segments, 0.13, 0.025)) {
      b.why?.(`fall to the edge ${(l.point.y - next.point.y).toFixed(1)} m below: ${!grip ? 'no hold' : peakForce(segments[1]!) > JOLT * b.can.grip ? `${peakForce(segments[1]!).toFixed(0)} m/s² are too much` : 'something in the way'}`);
      continue;
    }
    return new Follow(b, {
      verb: 'catch', segments, contacts: [...grip, ...feetOnWall(b, next, fall, 9)], exit: 'hang', quality: 1, error: 0, yaw: yawOf(mul(next.out, -1)),
      poses: [{ t: 0, pitch: 0.05, roll: 0, stature: 0.95 }, { t: fall, pitch: 0.12, roll: 0, stature: 0.86 }, { t: fall + time * 0.6, pitch: -0.12, roll: 0, stature: 0.92 }, { t: fall + time, pitch: 0.05, roll: 0, stature: 0.95 }],
      then: (body) => {
        body.shaken = 0.35;
        return new Hang(body, next);
      },
    });
  }
  return null;
}

/** Down the wall to the next edge below. */
export function climbDown(b: Body, l: Ledge, tried: readonly V3[]): ModeRun | null {
  for (const next of others(b, l, -2.3, -0.4, tried)) {
    const run = change(b, l, next, tried);
    if (run) return run;
  }
  return null;
}
