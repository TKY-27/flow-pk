import { type Body, footLimb, type ModeRun } from './body';
import type { CollisionWorld } from './collision';
import type { Verb } from './contract';
import { Follow, type Plan } from './follow';
import { Hang } from './hang';
import { bestPushOff, harms, type Launch, type Option, plantContact, pushOffTo } from './launch';
import { ballistic, type Path, pathAt, type PathContact, peakForce, push, type Segment, segEnd, segState, type State, withinStrength } from './path';
import { edgeAhead, edgeAt, fly, footAt, type Foothold, type Ledge, ledgeInFront, type Obstacle, type Top, topOf } from './perceive';
import { Stride } from './stride';
import { surfaceProps } from './surfaces';
import { BODY, G, JUMP } from './tuning';
import { clamp, clamp01, dist, dot, len, lenH, mad, mul, sub, v3, yawOf, yawRight, type V3 } from './vec';
import { palms, passable } from './vault';

/** Centre of mass to wall face while hanging with the feet against it, and while climbing. */
export const HANG_OUT = 0.36;

export const hangPoint = (l: Ledge): V3 => ({ ...mad(l.point, l.out, HANG_OUT), y: l.point.y - BODY.hang });

export const hands = (b: Body, l: Ledge, from: number, to: number): PathContact[] | null => {
  const grip = palms(b, l.point, mul(l.out, -1), 0.05);
  if (!grip) return null;
  const base = { from, to, normal: grip.normal, surface: grip.surface, weight: 0.45 };
  return [
    { ...base, limb: 'leftHand', point: grip.left },
    { ...base, limb: 'rightHand', point: grip.right },
  ];
};

/** A foot against the wall below the body, if there is wall there. */
export function wallFoot(b: Body, p: V3, out: V3, side: number, below: number): { point: V3; normal: V3; surface: number } | null {
  const o = mad(p, yawRight(yawOf(out)), -side * 0.12);
  o.y -= below;
  const hit = b.world.raycast(o, mul(out, -1), 1);
  return hit && hit.face.y > -0.3 ? { point: hit.point, normal: hit.face, surface: hit.surface } : null;
}

/** Parts of a path that take the body from hands on an edge to feet on top of it. */
export interface Over {
  segments: Segment[];
  contacts: PathContact[];
  poses: Path['poses'];
  then: Plan['then'];
  exit: Path['exit'];
}

/** How a climb ends: running on along the top, stopping on it, or passing over it and down the far side. */
type Finish = 'run' | 'on' | 'over';

/** What the player asks for, given what is up there. The first one the body can do is done. */
function finishes(b: Body, top: Top, inward: V3): Finish[] {
  // The far side is one step down, or there is room to see the drop and decide.
  if (top.fall < 0.5 || top.depth > 1.6) return ['run', 'on'];
  const onward = b.wishSpeed > 0 && dot(b.wish, inward) > 0.5;
  const eager = b.input.sprint || b.input.jump || top.fall < 1.5;
  if (top.fall < b.safeFall && onward && eager) return ['over', 'on'];
  return top.fall < b.safeFall ? ['on', 'over'] : ['on'];
}

/** Two footholds side by side on a top, `inset` metres in from its edge. */
export function perch(b: Body, l: Ledge, inset: number): { left: Foothold; right: Foothold } | null {
  const side = yawRight(yawOf(mul(l.out, -1)));
  const find = (s: number): Foothold | null => {
    for (const w of [0.13, 0.07, 0.2, 0]) {
      for (const d of [inset, inset * 0.5, 0.02]) {
        const at = mad(mad(l.point, l.out, -d), side, s * w);
        const hold = footAt(b.world, at.x, at.z, l.point.y + 0.3, l.point.y - 0.12);
        if (hold) return hold;
      }
    }
    return null;
  };
  const left = find(-1);
  const right = find(1);
  return left && right ? { left, right } : null;
}

/** Hands the body over to standing still on a top, looking at a drop it has not agreed to yet. */
export const settle: Plan['then'] = (b) => {
  b.lift('leftHand');
  b.lift('rightHand');
  b.apex = b.p.y;
  b.heed();
  return new Stride('stand', { leg: 0.9 });
};

/** Where the body comes to rest on a top. */
export const standOn = (l: Ledge, inset: number, feet: { left: Foothold; right: Foothold }): State => ({
  p: { ...mad(l.point, l.out, -inset), y: Math.max(feet.left.point.y, feet.right.point.y) + BODY.stand * 0.9 },
  v: v3(),
});
/** How far in from its edge somebody can stand on a top, if anywhere. */
export const roomOn = (b: Body, l: Ledge, top: Top): number | undefined =>
  l.headroom < 1.05 ? undefined : [insetFor(top), 0.2, 0.08].find((d) => b.fits({ ...mad(l.point, l.out, -d), y: l.point.y + BODY.stand * 0.9 }, false, 0.85));
export const insetFor = (top: Top): number => clamp(top.depth / 2, 0.02, 0.36);

/**
 * Pulls and presses the body over an edge starting from `s`, `t0` seconds into the path, and ends the way the
 * player and the far side call for. Null when there is no room on top or the arms are not strong enough.
 */
export function overLedge(b: Body, s: State, t0: number, l: Ledge, a0: V3): Over | null {
  if (l.headroom < 1.05) return null;
  const inward = mul(l.out, -1);
  const top = topOf(b.world, l.point, inward);
  for (const finish of finishes(b, top, inward)) {
    const over = climbOver(b, s, t0, l, a0, top, finish);
    if (over) return over;
    b.why?.(`climb: cannot end by '${finish}' (${top.depth.toFixed(2)} m deep, ${top.fall.toFixed(1)} m down behind)`);
  }
  return null;
}

function climbOver(b: Body, s: State, t0: number, l: Ledge, a0: V3, top: Top, finish: Finish): Over | null {
  const inward = mul(l.out, -1);
  const strength = b.can.grip * surfaceProps(l.surface).grip;
  const flow = finish === 'on' ? 0 : clamp(dot(s.v, inward) * 0.5 + Math.max(0, s.v.y) * 0.35, 0, 1.6);
  // Something may stand on the top behind the feet: then nearer to the edge.
  const inset = finish === 'on' ? roomOn(b, l, top) ?? insetFor(top) : insetFor(top);
  const feet = finish === 'on' ? perch(b, l, inset) : null;
  if (finish === 'on' && !feet) return null;
  const spot = mad(l.point, inward, finish === 'over' ? inset : 0.36);
  const step = footAt(b.world, spot.x, spot.z, l.point.y + 0.35, l.point.y - 0.45) ?? footAt(b.world, spot.x - inward.x * 0.2, spot.z - inward.z * 0.2, l.point.y + 0.35, l.point.y - 0.2);
  if (finish === 'run' && !step) return null;
  const into = finish === 'on' ? 0.75 : 0.9 + flow;
  const mount: State = { p: { ...mad(l.point, inward, 0.02), y: l.point.y + 0.46 }, v: v3(inward.x * into, 0.45, inward.z * into) };
  const rise = Math.max(0.2, mount.p.y - s.p.y);
  const grip = hands(b, l, t0, 0);
  if (!grip) return null;
  // From a dead hang the pull takes most of a second. Momentum from a climb or a jump shortens it.
  const fastest = rise / clamp(1.65 + Math.max(0, s.v.y) * 0.45 + flow * 0.3, 1.65, 3);
  for (const time of [0.3, 0.36, 0.44, 0.54, 0.66, 0.78, 0.9, 1.05, 1.25, 1.6, 2.1]) {
    if (time < fastest) continue;
    const pull = pullTo(b, s, mount, time, l, a0, strength);
    if (!pull) continue;
    const t1 = t0 + time;
    const poses: Path['poses'] = [
      { t: t0, pitch: 0.05, roll: 0, stature: 0.95 },
      { t: t0 + time * 0.55, pitch: 0.35, roll: 0, stature: 0.85 },
      { t: t1, pitch: 0.75, roll: 0, stature: 0.52 },
    ];
    const end = finish === 'on' ? rest(b, l, mount, t1, inset, feet as NonNullable<typeof feet>) : finish === 'over' ? across(b, l, top, mount, t1, flow, step) : onward(b, l, mount, t1, flow, step as Foothold);
    if (!end) continue;
    for (const g of grip) g.to = t1 + end.hands;
    const contacts: PathContact[] = [...grip];
    for (const side of [-1, 1]) {
      const at = pathAt({ segments: pull }, time * (side < 0 ? 0.1 : 0.4)).p;
      const w = wallFoot(b, at, l.out, side, 0.7);
      if (w && w.point.y < l.point.y - 0.1) contacts.push({ limb: side < 0 ? 'leftFoot' : 'rightFoot', from: t0 + time * (side < 0 ? 0.08 : 0.38), to: t0 + time * (side < 0 ? 0.5 : 0.82), ...w, weight: 0.2 });
    }
    return { segments: [...pull, end.segment], contacts: [...contacts, ...end.contacts], poses: [...poses, ...end.poses], exit: end.exit, then: end.then };
  }
  return null;
}

/** The arms' part of a climb: in one curve if nothing is in its way, else straight up in front of the wall and then in. */
function pullTo(b: Body, s: State, mount: State, time: number, l: Ledge, a0: V3, strength: number): Segment[] | null {
  const ways = [[push('mixed', s, mount, time, a0, v3(0, -3, 0))]];
  const rise = l.point.y + 0.1 - s.p.y;
  if (rise > 0.15) {
    // Close in front of the edge, or further out round a lip that is thicker than it looks.
    for (const [away, last] of [[0.26, 0.3], [0.44, 0.45]] as const) {
      const late = Math.min(last, time * 0.45);
      const turn: State = { p: { ...mad(s.p, l.out, away - dot(sub(s.p, l.point), l.out)), y: l.point.y + 0.1 }, v: { ...mul(l.out, -0.9), y: clamp((rise / (time - late)) * 1.1, 1.1, 1.9) } };
      ways.push([push('mixed', s, turn, time - late, a0, v3(0, -3, 0)), push('mixed', turn, mount, late, v3(0, -3, 0), v3(0, -3, 0))]);
    }
  }
  for (const pull of ways) {
    const weak = pull.find((x) => !withinStrength(x, strength));
    if (weak) {
      b.why?.(`climb: ${time} s pull needs ${(peakForce(weak) / G).toFixed(1)} body weights`);
      continue;
    }
    // Keep in front of the wall until the chest is over the edge.
    let clear = true;
    for (let i = 1; i < 12; i++) {
      const { p } = pathAt({ segments: pull }, (time * i) / 12);
      if (p.y < l.point.y + 0.12 && dot(sub(p, l.point), l.out) < 0.2) clear = false;
    }
    if (clear && passable(b, pull, 0.14)) return pull;
    b.why?.(`climb: ${time} s pull ${clear ? 'hits something' : 'goes through the wall'}`);
  }
  return null;
}

/** The part of a climb after the chest is over the edge. */
interface Ending {
  segment: Segment;
  contacts: PathContact[];
  poses: Path['poses'];
  exit: Path['exit'];
  then: Plan['then'];
  /** Seconds the hands stay down after it begins. */
  hands: number;
}

/** Steps up with one foot and runs on. */
function onward(b: Body, l: Ledge, mount: State, t1: number, flow: number, step: Foothold): Ending | null {
  const inward = mul(l.out, -1);
  const speed = 1.5 + flow;
  const stand: State = { p: { ...mad(l.point, inward, 0.66), y: step.point.y + BODY.stand * 0.9 }, v: v3(inward.x * speed, 0.9, inward.z * speed) };
  const time = clamp(0.64 / ((0.9 + flow + speed) / 2), 0.26, 0.55);
  const segment = push('leg', mount, stand, time, v3(0, -3, 0));
  if (!withinStrength(segment, b.can.power) || !b.fits(stand.p, false, 0.85) || !passable(b, [segment], 0.16)) return null;
  return {
    segment,
    contacts: [{ limb: 'rightFoot', from: t1, to: t1 + time, ...step, weight: 1 }],
    poses: [{ t: t1 + time, pitch: 0.2, roll: 0, stature: 0.93 }],
    exit: 'ground',
    hands: 0.12,
    then: (body) => {
      body.liftAll();
      body.apex = body.p.y;
      body.heed();
      return new Stride('flight', { foot: 1, leg: 0.94 });
    },
  };
}

/** Brings both feet up and stands still. */
function rest(b: Body, l: Ledge, mount: State, t1: number, inset: number, feet: { left: Foothold; right: Foothold }): Ending | null {
  const stand = standOn(l, inset, feet);
  if (!b.fits(stand.p, false, 0.85)) return null;
  for (const time of [0.5, 0.6, 0.75]) {
    const segment = push('mixed', mount, stand, time, v3(0, -3, 0), v3());
    if (!withinStrength(segment, b.can.power) || !passable(b, [segment], 0.14)) {
      b.why?.(`climb: coming to rest in ${time} s needs ${(peakForce(segment) / G).toFixed(1)} body weights or room`);
      continue;
    }
    return {
      segment,
      contacts: [
        { limb: 'rightFoot', from: t1 + 0.02, to: t1 + time + 1, ...feet.right, weight: 0.5 },
        { limb: 'leftFoot', from: t1 + time * 0.55, to: t1 + time + 1, ...feet.left, weight: 0.5 },
      ],
      poses: [
        { t: t1 + time * 0.55, pitch: 0.6, roll: 0, stature: 0.7 },
        { t: t1 + time, pitch: 0.16, roll: 0, stature: 0.92 },
      ],
      exit: 'ground',
      hands: time * 0.5,
      then: settle,
    };
  }
  return null;
}

/** Carries the hips low over the top on the hands and one foot, and lets go on the far side. */
function across(b: Body, l: Ledge, top: Top, mount: State, t1: number, flow: number, step: Foothold | null): Ending | null {
  const inward = mul(l.out, -1);
  const speed = 1.7 + flow * 0.8;
  const length = top.depth + 0.34;
  for (const [up, sink] of [[0.42, -0.5], [0.56, 0]] as const) {
    const past: State = { p: { ...mad(l.point, inward, length), y: l.point.y + up }, v: v3(inward.x * speed, sink, inward.z * speed) };
    const time = clamp(length / ((mount.v.x * inward.x + mount.v.z * inward.z + speed) / 2), 0.2, 0.7);
    const segment = push('mixed', mount, past, time, v3(0, -3, 0));
    if (!withinStrength(segment, b.can.power) || !passable(b, [segment], 0.14)) continue;
    // Where the body really comes down counts, not what lies right behind the top.
    const arc = fly(b.world, past.p, past.v, 3);
    if (arc.kind !== 'land' || harms(b, arc)) continue;
    return {
      segment,
      contacts: step ? [{ limb: 'rightFoot', from: t1 + 0.03, to: t1 + time * 0.75, ...step, weight: 0.6 }] : [],
      poses: [{ t: t1 + time, pitch: 0.35, roll: 0, stature: 0.62 }],
      exit: 'air',
      hands: time,
      then: drop,
    };
  }
  return null;
}

const drop = (b: Body): ModeRun => {
  b.liftAll();
  b.apex = b.p.y;
  b.noGrab = 40;
  return new Stride('flight', { launched: true });
};

/** Pushing on into the wall means going up it, not hanging there. */
export const upwards = (b: Body, inward: V3): boolean => b.assist.hold && b.wishSpeed > 0 && dot(b.wish, inward) > 0.6;

export const holdOn = (l: Ledge): Plan['then'] => (b) => new Hang(b, l);

/** Arrests the body into a hang from free flight state `s`. */
export function catchSegment(b: Body, s: State, l: Ledge): Segment | null {
  const strength = b.can.grip * surfaceProps(l.surface).grip;
  const end: State = { p: hangPoint(l), v: v3() };
  // With a wall under the edge the legs take the speed into it and the arms only hold the weight.
  const support = wallFoot(b, end.p, l.out, 0, 0.5) ? 'brace' : 'mixed';
  for (const time of [0.2, 0.24, 0.28, 0.33, 0.38, 0.48, 0.6]) {
    const seg = push(support, s, end, time, v3(0, -G, 0), v3());
    if (!withinStrength(seg, 0.6 + 0.4 * strength)) {
      b.why?.(`catch: ${time} s needs ${(peakForce(seg) / G).toFixed(1)} body weights`);
      continue;
    }
    let clear = true;
    for (let i = 1; i < 8; i++) {
      const { p } = segState(seg, (time * i) / 8);
      if (dot(sub(p, l.point), l.out) < 0.16 || (i > 1 && len(sub(l.point, p)) > BODY.reach)) clear = false;
    }
    if (clear && passable(b, [seg], 0.12)) return seg;
    b.why?.(`catch: ${time} s ${clear ? 'hits something' : 'is out of reach or in the wall'}`);
  }
  return null;
}

/** Ledge catch straight out of a fall or a drifting jump. */
export function catchNow(b: Body, l: Ledge, verb: Verb = 'catch'): ModeRun | null {
  const s: State = { p: b.p, v: b.v };
  if (len(sub(l.point, b.p)) > BODY.reach) return null;
  const seg = catchSegment(b, s, l);
  if (!seg) return null;
  const grip = hands(b, l, 0, seg.time + 1);
  if (!grip) return null;
  b.takeJump();
  return new Follow(b, hangPath(b, [seg], [...grip, ...feetOnWall(b, l, seg.time * 0.5, seg.time + 1)], 0, seg.time, verb, l, 1, 0));
}

/** The far edge of a railing or a breast wall in front of the feet, up to waist height and thin enough to be climbed over in one. */
export function farSide(world: CollisionWorld, p: V3, floor: number, dir: V3): Ledge | null {
  const near = ledgeInFront(world, p, dir, 0.85, floor + 0.4, floor + 1.35);
  if (!near || dot(near.out, dir) > -0.7) return null;
  const inward = mul(near.out, -1);
  const top = topOf(world, near.point, inward);
  return top.depth < 0.4 && top.fall > 2.1 ? { ...near, point: mad(near.point, inward, top.depth), out: inward } : null;
}

/** Up in front of the railing, then the hips over it. */
function overRail(b: Body, l: Ledge, squat: State): Segment[] {
  const back = Math.min(-0.3, dot(sub(b.p, l.point), l.out));
  const up: State = { p: { ...mad(l.point, l.out, back), y: l.point.y + 0.42 }, v: { ...mul(l.out, 0.3), y: 0.5 } };
  return [push('mixed', { p: b.p, v: b.v }, up, 0.6, v3(), v3()), push('mixed', up, squat, 0.4, v3(), v3())];
}

/** From standing at an edge down into a hang on it: squat, hands down, turn, and let the legs over. */
export function lower(b: Body, from: Launch): ModeRun | null {
  const foot = b.contacts[footLimb(from.foot)];
  if (!foot.active) return null;
  const ways = b.wishSpeed > 0 ? [b.wish] : [b.look, mul(b.look, -1)];
  // The edge of the floor, or where a railing stands in front of that, the railing.
  for (const [dir, guarded] of ways.flatMap((way): [V3, boolean][] => [[way, false], [way, true]])) {
    const rail = guarded ? farSide(b.world, b.p, foot.point.y, dir) : null;
    const far = guarded ? null : edgeAhead(b.world, b.p, foot.point.y, dir, b.wishSpeed > 0 ? 0.8 : 0.6);
    const l = far === null ? rail : edgeAt(b.world, { ...mad(b.p, dir, far - 0.03), y: foot.point.y }, mul(dir, -1), foot.surface);
    if (!l || dot(l.out, dir) < 0.5) {
      b.why?.(`lower: ${guarded ? 'no railing' : far === null ? 'no edge' : 'no edge for hands'} within reach`);
      continue;
    }
    // Lower than a hanging body: with less than that below, one simply steps down.
    const below = b.world.raycast({ ...mad(l.point, l.out, HANG_OUT), y: l.point.y - 0.05 }, v3(0, -1, 0), 2.1);
    if (below) {
      b.why?.(`lower: ground ${(l.point.y - below.point.y).toFixed(1)} m below, one steps down`);
      continue;
    }
    const late = rail ? 0.5 : 0;
    const grip = hands(b, l, 0.65, 9);
    // A real edge for both hands with a wall under it, not the tip of a corner.
    const face = b.world.raycast({ ...mad(l.point, l.out, 0.4), y: l.point.y - 0.12 }, mul(l.out, -1), 0.95);
    if (!grip || (!rail && (!face || dot(face.face, l.out) < 0.9)) || dist(grip[0]!.point, grip[1]!.point) < 0.15) {
      b.why?.(`lower: ${!grip ? 'no hold' : !face ? 'no wall under it' : 'too narrow or slanting'}`);
      continue;
    }
    const at = (out: number, up: number, vOut: number, vUp: number): State => ({ p: { ...mad(l.point, l.out, out), y: l.point.y + up }, v: { ...mul(l.out, vOut), y: vUp } });
    const now = v3(b.force.x, b.force.y - G, b.force.z);
    const squat = at(-0.2, 0.52, 0.2, -0.25);
    const edge = at(0.14, 0.27, 0.35, -0.75);
    const segments = [
      ...(rail ? overRail(b, l, squat) : [push('legs', { p: b.p, v: b.v }, squat, 0.5, now, v3())]),
      push('mixed', squat, edge, 0.42, v3(), v3(0, -1.5, 0)),
      push('arms', edge, { p: hangPoint(l), v: v3() }, 0.75, v3(0, -1.5, 0), v3()),
    ];
    if (!segments.every((s) => withinStrength(s, b.can.power)) || !passable(b, rail ? segments : segments.slice(1), 0.12)) {
      b.why?.(`lower: ${segments.every((x) => withinStrength(x, b.can.power)) ? 'no room to turn at the edge' : `too much for the arms (${segments.map((x) => peakForce(x).toFixed(0)).join(', ')} m/s²)`}`);
      continue;
    }
    b.takeCrouch();
    const standing: PathContact[] = (['leftFoot', 'rightFoot'] as const).flatMap((limb) => {
      const c = b.contacts[limb];
      return c.active ? [{ limb, from: 0, to: 0.62, point: c.point, normal: c.normal, surface: c.surface, weight: 0.4 }] : [];
    });
    return new Follow(b, {
      verb: 'lower',
      segments,
      contacts: [...standing, ...grip, ...feetOnWall(b, l, 1.1 + late, 9)],
      poses: [
        { t: 0, pitch: b.pitch.value, roll: 0, stature: b.stature.value },
        { t: 0.5 + late, pitch: 0.75, roll: 0, stature: 0.55 },
        { t: 0.95 + late, pitch: 0.7, roll: 0.12, stature: 0.62 },
        { t: 1.67 + late, pitch: 0.05, roll: 0, stature: 0.95 },
      ],
      exit: 'hang',
      quality: 1,
      error: 0,
      yaw: yawOf(mul(l.out, -1)),
      then: holdOn(l),
    });
  }
  return null;
}

export const feetOnWall = (b: Body, l: Ledge, from: number, to: number): PathContact[] => {
  const out: PathContact[] = [];
  for (const side of [-1, 1]) {
    const w = wallFoot(b, hangPoint(l), l.out, side, 0.52 + side * 0.06);
    if (w) out.push({ limb: side < 0 ? 'leftFoot' : 'rightFoot', from: from + (side > 0 ? 0.04 : 0), to, ...w, weight: 0.05 });
  }
  return out;
};

const hangPath = (b: Body, segments: Segment[], contacts: PathContact[], t0: number, t1: number, verb: Verb, l: Ledge, quality: number, error: number): Plan => ({
  verb,
  segments,
  contacts,
  poses: [
    { t: 0, pitch: b.pitch.value, roll: b.roll.value, stature: 0.95 },
    { t: t0, pitch: -0.12, roll: 0, stature: 1 },
    { t: t1, pitch: 0.05, roll: 0, stature: 0.95 },
  ],
  exit: 'hang',
  quality,
  error,
  yaw: yawOf(mul(l.out, -1)),
  then: holdOn(l),
});

/** Jump across to a wall and catch its edge: the arms meet the ledge while the feet meet the wall. */
export function catLeap(b: Body, from: Launch, l: Ledge, gap: number | null): Option | null {
  // Aim to arrive a little in front of the hang and slightly high, so that the arms take load from above.
  for (const [out, below] of [[0.75, 0.72], [0.62, 0.86], [0.85, 0.95], [0.6, 0.55]] as const) {
    const target = { ...mad(l.point, l.out, out), y: l.point.y - below };
    const solved = pushOffTo(b, from, target, 0.4);
    if (!solved) {
      b.why?.('cat-leap: no take-off reaches the edge');
      continue;
    }
    const fly = ballistic(solved.toe.state, solved.time);
    if (!passable(b, [fly])) {
      b.why?.('cat-leap: something in the way');
      continue;
    }
    const seg = catchSegment(b, segEnd(fly), l);
    if (!seg) {
      const s = segEnd(fly);
      b.why?.(`cat-leap: arms cannot stop ${len(s.v).toFixed(1)} m/s`);
      continue;
    }
    const t0 = solved.toe.segment.time;
    const t1 = t0 + solved.time;
    const t2 = t1 + seg.time;
    const grip = hands(b, l, t1, t2 + 1);
    if (!grip) continue;
    const error = gap === null ? 0 : gap - 0.3;
    return {
      name: 'cat-leap',
      score: gap === null ? 1.6 : 1.9,
      make: () => {
        b.takeJump();
        const verb: Verb = gap === null ? 'mantle' : 'cat-leap';
        return new Follow(b, hangPath(b, [solved.toe.segment, fly, seg], [...plantContact(b, from, t0), ...grip, ...feetOnWall(b, l, t1 + 0.04, t2 + 1)], t1, t2, verb, l, clamp01(1.1 - Math.abs(error)), error));
      },
    };
  }
  return null;
}

/** Up and over something chest to overhead high, in one movement. */
export function mantle(b: Body, from: Launch, o: Obstacle): Option | null {
  const l = o.ledge;
  if (!l || o.height < 0.95 || o.height > 2.45) return null;
  const strideLength = b.speed * (from.contactTime + 0.13);
  const wait = from.nextGround && !from.standing && o.dist - strideLength > 0.75;
  if (o.dist > 1.2 + b.speed * 0.3 && !wait) return null;
  const score = 2.1 - 0.25 * Math.max(0, 1.3 - o.height);
  if (wait) return { name: 'mantle', score, wait: o.dist - 0.9, pace: 5.4, make: () => null };
  let lowest = Infinity;
  for (const below of [0.35, 0.55, 0.75, 0.95]) {
    // The hips are above a low wall almost at once: the hands go down on it as the feet leave.
    const y = Math.max(l.point.y - below, b.p.y + 0.14);
    if (y > lowest - 0.05) continue;
    lowest = y;
    // Arrive slowly enough for the hands to turn the run into a climb.
    // Whoever leans on it already goes straight up from there.
    const here = dot(sub(b.p, l.point), l.out);
    const target = here < 0.5 ? { ...b.p, y } : { ...mad(l.point, l.out, 0.5), y };
    const near = lenH(sub(target, b.p)) < 0.25;
    const solved = near ? straightUp(b, from, target) : pushOffTo(b, from, target, 0.4, [...[2.4, 1.9, 1.4, 3].map((s) => Math.max(s, b.speed * 0.45)), b.speed * 0.6, b.speed * 0.75]);
    if (!solved) {
      b.why?.('mantle: no take-off reaches the edge');
      continue;
    }
    const fly = ballistic(solved.toe.state, solved.time);
    if (!passable(b, [fly], 0.15)) {
      b.why?.('mantle: something in the way');
      continue;
    }
    const t0 = solved.toe.segment.time;
    const t1 = t0 + solved.time;
    // A foot against the wall takes the run out of the body when the arms alone cannot turn it upwards.
    const straight = overLedge(b, segEnd(fly), t1, l, v3(0, -G, 0));
    const meet = straight ? null : meetWall(b, segEnd(fly), l, t1);
    const over = straight ?? (meet && overLedge(b, segEnd(meet.segment), t1 + meet.segment.time, l, v3(0, -G, 0)));
    if (!over) {
      b.why?.('mantle: cannot pull over from there');
      continue;
    }
    return {
      name: 'mantle',
      score,
      make: () => {
        b.takeJump();
        return new Follow(b, {
          verb: 'mantle',
          segments: [solved.toe.segment, fly, ...(meet ? [meet.segment] : []), ...over.segments],
          contacts: [...plantContact(b, from, t0), ...(meet ? meet.contacts : []), ...over.contacts],
          poses: [{ t: 0, pitch: b.pitch.value, roll: b.roll.value, stature: 0.88 }, ...over.poses],
          exit: over.exit,
          quality: 1,
          error: 0,
          yaw: yawOf(mul(l.out, -1)),
          then: over.then,
        });
      },
    };
  }
  return null;
}

/** Stops the run-up with hands on the edge and a foot on the wall under it, keeping some of the rise. */
function meetWall(b: Body, s: State, l: Ledge, t: number): { segment: Segment; contacts: PathContact[] } | null {
  const inward = mul(l.out, -1);
  const into = dot(s.v, inward);
  const room = -dot(sub(s.p, l.point), inward) - 0.3;
  const grip = hands(b, l, t, t + 1);
  if (into < 1.2 || room < 0.05 || !grip) return null;
  const strength = b.can.grip * surfaceProps(l.surface).grip;
  for (const time of [0.16, 0.2, 0.26, 0.32]) {
    const up = Math.max(0.7, s.v.y * 0.7);
    const p = mad(s.p, inward, Math.min(room, (into * time) / 2));
    p.y = s.p.y + ((s.v.y + up) / 2) * time;
    const segment = push('brace', s, { p, v: v3(0, up, 0) }, time);
    const foot = wallFoot(b, s.p, l.out, 1, 0.5);
    if (!foot || !withinStrength(segment, 0.6 + 0.4 * strength) || !passable(b, [segment], 0.14)) continue;
    // The path to come takes the hands over where they are.
    return { segment, contacts: [...grip.map((g) => ({ ...g, to: t + time - 0.001 })), { limb: 'leftFoot', from: t, to: t + time - 0.01, ...foot, weight: 0.8 }] };
  }
  return null;
}

/** Vertical push-off for a wall that is already at arm's length. */
function straightUp(b: Body, from: Launch, target: V3): { toe: { segment: Segment; state: State }; time: number } | null {
  for (const vy of [1.4, 1.9, 2.4, 2.8, JUMP.standing]) {
    const toe = bestPushOff(b, from, mul(sub(target, b.p), 0.6), vy * b.can.power);
    if (!toe) continue;
    const d = toe.state.v.y ** 2 - 2 * G * (target.y - toe.state.p.y);
    if (d < 0) continue;
    // On the toes the hips may be high enough already. The hands then go down as the feet leave.
    return { toe, time: Math.max(0.03, (toe.state.v.y - Math.sqrt(d)) / G) };
  }
  return null;
}

/** Runs up a wall: one foot on it turns speed into height, then hands take an edge if there is one in reach. */
export function wallClimb(b: Body, from: Launch, o: Obstacle, l: Ledge | null): Option | null {
  const strideLength = b.speed * (from.contactTime + 0.13);
  const wait = from.nextGround && !from.standing && o.dist - strideLength > 0.95;
  if (o.dist > 1.5 + b.speed * 0.25 && !wait) return null;
  const score = l ? 2 : 1.2;
  if (wait) return { name: 'wall-climb', score, wait: o.dist - 1.2, make: () => null };
  const refuse = (reason: string): void => b.why?.(`wall-climb: ${reason}`);
  const inward = mul(o.out, -1);
  const mu = surfaceProps(o.surface).sole;
  for (const s of [3, 2.4, 3.6, 4.4, 1.8].map((v) => Math.max(v, b.speed * 0.6))) {
    const toe = bestPushOff(b, from, mul(inward, Math.min(s, b.speed + 2.4)), JUMP.running * 0.92 * b.can.power);
    if (!toe) {
      refuse(`no push-off at ${s.toFixed(1)} m/s`);
      continue;
    }
    const moved = dot(sub(toe.state.p, b.p), inward);
    const into = dot(toe.state.v, inward);
    // A faster body meets the wall with a longer leg and has more room to stop in.
    const first = clamp(0.4 + into * 0.095, 0.5, 0.92);
    const time = Math.max(0.03, (o.dist - first - moved) / into);
    if (time > 0.55) {
      refuse('wall too far');
      continue;
    }
    const fly = ballistic(toe.state, time);
    const at = segEnd(fly);
    if (!passable(b, [fly], 0.15)) {
      refuse('something in the way');
      continue;
    }
    // The wall can only lift as hard as it is pushed: friction times the impulse that stops the body.
    // A foot stays on the wall for about a third of a second; sprinting at a wall leaves less time and gains nothing.
    const contact = clamp((2 * (first - 0.4)) / into, 0.2, 0.37);
    const up = Math.min(3.35 * b.can.power, at.v.y + mu * (into + 0.5) * 1.05 - G * contact);
    if (up < 0.8) {
      refuse('no speed to climb with');
      continue;
    }
    const top: State = {
      p: mad(at.p, inward, (into * contact) / 2),
      v: v3(0, up, 0),
    };
    top.p.y = at.p.y + ((at.v.y + up) / 2) * contact;
    const kick = push('leg', at, top, contact);
    if (!withinStrength(kick, b.can.power)) {
      refuse(`leg would need ${(peakForce(kick) / G).toFixed(1)} body weights`);
      continue;
    }
    const foot = wallFoot(b, at.p, o.out, from.foot === 0 ? 1 : -1, 0.45);
    if (!foot) continue;
    const t0 = toe.segment.time;
    const t1 = t0 + time;
    const t2 = t1 + contact;
    const other = from.foot === 0 ? 1 : 0;
    const base: PathContact[] = [...plantContact(b, from, t0), { limb: other === 0 ? 'leftFoot' : 'rightFoot', from: t1, to: t2, ...foot, weight: 1 }];
    const poses: Path['poses'] = [
      { t: 0, pitch: b.pitch.value, roll: b.roll.value, stature: 0.88 },
      { t: t1, pitch: -0.15, roll: 0, stature: 0.85 },
      { t: t2, pitch: -0.05, roll: 0, stature: 1.05 },
    ];
    const plan = l ? withLedge(b, l, top, [toe.segment, fly, kick], base, poses, t2) : null;
    if (l && !plan) {
      refuse(`edge at ${(l.point.y - b.p.y + BODY.stand).toFixed(1)} m stays out of reach`);
      continue;
    }
    if (plan) return { name: 'wall-climb', score, make: () => (b.takeJump(), new Follow(b, plan)) };
    // Nothing to hold on to: up, a moment to kick off, and down again.
    const float = ballistic(top, clamp(up / G + 0.12, 0.15, 0.5));
    if (!passable(b, [float], 0.14)) continue;
    return {
      name: 'wall-climb',
      score,
      make: () => {
        b.takeJump();
        return new Follow(b, {
          verb: 'wall-climb',
          segments: [toe.segment, fly, kick, float],
          contacts: base,
          poses,
          exit: 'air',
          quality: 1,
          error: 0,
          yaw: yawOf(inward),
          kick: { from: t1 + 0.05, to: t2 + float.time, normal: o.out, foot: other },
          then: drop,
        });
      },
    };
  }
  return null;
}

function withLedge(b: Body, l: Ledge, top: State, segments: Segment[], contacts: PathContact[], poses: Path['poses'], t2: number): Plan | null {
  const inward = mul(l.out, -1);
  // Fly until the hands arrive, as late as the rise allows: higher hands mean an easier pull.
  const apex = top.v.y / G;
  for (const part of [0.9, 0.7, 0.5, 0.3, 0.12]) {
    const float = ballistic(top, Math.max(0.03, apex * part));
    const s = segEnd(float);
    const away = l.point.y - s.p.y;
    if (away > BODY.reach - 0.04 || away < 0.15 || !passable(b, [float], 0.14)) continue;
    const t3 = t2 + float.time;
    const common = { quality: 1, error: 0, yaw: yawOf(inward) };
    if ((b.input.jump || upwards(b, inward)) && away < 1.05) {
      const over = overLedge(b, s, t3, l, v3(0, -G, 0));
      if (over) return { ...common, verb: 'wall-climb', segments: [...segments, float, ...over.segments], contacts: [...contacts, ...over.contacts], poses: [...poses, ...over.poses], exit: over.exit, then: over.then };
    }
    const seg = catchSegment(b, s, l);
    const grip = hands(b, l, t3, t3 + 5);
    if (!seg || !grip) continue;
    return {
      ...common,
      verb: 'wall-climb',
      segments: [...segments, float, seg],
      contacts: [...contacts, ...grip],
      poses: [...poses, { t: t3 + seg.time, pitch: 0, roll: 0, stature: 0.95 }],
      exit: 'hang',
      then: holdOn(l),
    };
  }
  return null;
}
