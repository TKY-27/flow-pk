import { type Body, other, sideOf } from './body';
import { DT, type Verb } from './contract';
import { Follow, type Plan } from './follow';
import { aimAt, bestPushOff, harms, type Launch, type Option, plantContact, pushOff, type Toe } from './launch';
import { ballistic, type Path, type PathContact, peakForce, push, type Segment, segEnd, segState, type State, withinStrength } from './path';
import { fly, footAt, type Obstacle, room } from './perceive';
import { Stride } from './stride';
import { BODY, FALL, G, JUMP } from './tuning';
import { clamp, clamp01, dot, lerp, mad, mul, norm, sub, v3, UP, yawOf, yawRight, type V3 } from './vec';

interface Style {
  verb: Verb;
  /** Centre of mass over the top while crossing. */
  clear: number;
  /** Centre of mass before (−) and past (+) the front edge when the hands land and leave. */
  on: number;
  off: number;
  hands: 'near' | 'both' | 'behind' | 'none';
  pitch: number;
  roll: number;
  keep: number;
  /** Torso pitch as the hands leave. Coming upright over the arm is what lets the palm stay down longer. */
  leave?: number;
}

/** Which vault fits: a body picks this from the shape of the thing, the angle and the speed. */
function style(b: Body, o: Obstacle, square: number): Style {
  const v = b.speed;
  if (o.depth > 0.6) {
    return { verb: 'kong', clear: 0.36, on: -0.66, off: clamp(o.depth * 0.5, 0.35, 0.8), hands: 'both', pitch: 1.25, roll: 0, keep: 0.99 };
  }
  if (o.height < 0.72) return { verb: 'step-vault', clear: 0.62, on: -0.12, off: 0.3, hands: 'none', pitch: 0.35, roll: 0, keep: 1 };
  if (square < 0.82) return { verb: 'lazy-vault', clear: 0.28, on: -0.42, off: 0.42, hands: 'near', pitch: -0.12, roll: 0.3, keep: 0.96 };
  if (v > 6 && o.height > 0.8) return { verb: 'dash-vault', clear: 0.28, on: -0.05, off: 0.62, hands: 'behind', pitch: -0.5, roll: 0, keep: 0.99 };
  if (v > 3.4) return { verb: 'speed-vault', clear: 0.3, on: -0.75, off: 0.56, hands: 'near', pitch: 0.75, roll: 0.68, keep: 0.99, leave: 0.1 };
  return { verb: 'lazy-vault', clear: 0.28, on: -0.42, off: 0.42, hands: 'near', pitch: -0.12, roll: 0.3, keep: 0.94 };
}

/** Seconds for which the legs stay drawn up after a vault. */
const TUCK = 0.2;

/** Whether a tucked body passes along these segments without touching anything. */
export function passable(b: Body, segments: Segment[], radius = 0.17, step = 0.05): boolean {
  for (const s of segments) {
    const n = Math.max(2, Math.ceil(s.time / step));
    for (let i = 1; i <= n; i++) {
      const { p } = segState(s, (s.time * i) / n);
      if (b.world.blocked(p, { ...p, y: p.y + 0.15 }, radius)) return false;
    }
  }
  return true;
}

/** Palm positions on a top edge: the shoulder width apart, moved to where there is something to press on. */
export function palms(b: Body, edge: V3, inward: V3, inset: number): { left: V3; right: V3; normal: V3; surface: number } | null {
  const right = yawRight(yawOf(inward));
  const find = (side: number): { point: V3; normal: V3; surface: number } | null => {
    for (const w of [0.24, 0.16, 0.3, 0.06]) {
      for (const d of [inset, 0.03, 0.09]) {
        const s = mad(mad(edge, right, side * w), inward, d);
        // A second sheet may lie a hand's breadth above the first.
        const hold = footAt(b.world, s.x, s.z, edge.y + 0.2, edge.y - 0.15) ?? footAt(b.world, s.x, s.z, edge.y + 0.1, edge.y - 0.15);
        if (hold) return hold;
      }
    }
    return null;
  };
  const l = find(-1);
  const r = find(1);
  const any = l ?? r;
  // Under a second sheet a finger's breadth above there is only the edge itself to hold.
  if (!any) {
    const bare = inset < 0.06 ? b.world.closest(edge, 0.1) : null;
    const at = (side: number): V3 => b.world.closest(mad(edge, right, side * 0.2), 0.05)?.point ?? edge;
    return bare ? { left: at(-1), right: at(1), normal: UP, surface: bare.surface } : null;
  }
  return { left: (l ?? any).point, right: (r ?? any).point, normal: any.normal, surface: any.surface };
}

export function vault(b: Body, from: Launch, dir: V3, o: Obstacle): Option | null {
  const ledge = o.ledge;
  if (!ledge || o.height < 0.4 || o.height > 1.42 || o.depth > 2.3) return null;
  const square = -dot(o.out, dir);
  if (square < 0.4) return null;
  const s = style(b, o, square);
  if (ledge.headroom < s.clear + 0.35) return null;
  const v = Math.max(b.speed, 2.4);
  // A speed vault leaves earlier, so that the hand is down while the body is still behind the wall.
  const ideal = clamp(0.55 + v * 0.16 + (s.verb === 'speed-vault' ? 0.32 : 0), 0.7, 1.9);
  // Step on while there is still a better foothold to come; `dist` is measured from the body, the foot is close to it.
  const stride = b.speed * (from.contactTime + 0.13);
  const wait = from.nextGround && o.dist - stride > ideal * 0.6 && !from.standing;
  const farthest = 0.9 + v * 0.42;
  if (o.dist > farthest && !wait) return null;

  // What is behind decides whether this is a way at all. Nobody vaults into a drop they do not survive.
  const beyond = fly(b.world, { ...mad(ledge.point, dir, Math.max(0.3, o.depth)), y: ledge.point.y + s.clear }, v3(dir.x * v * 0.9, 0.6, dir.z * v * 0.9), 2.2);
  const impact = beyond.kind === 'land' ? -dot(beyond.velocity, beyond.normal) : Infinity;
  if (impact > FALL.roll) {
    b.why?.(`${s.verb}: nothing to land on behind it`);
    return null;
  }
  const hurts = harms(b, beyond);

  const path = wait ? null : solve(b, from, dir, o, s, ideal);
  if (!wait && !path) return null;
  return {
    name: s.verb,
    hurts,
    score: (hurts ? 1.6 : 3) - (from.standing ? 0.5 : 0) - 0.3 * clamp01(o.height - 1),
    wait: wait ? o.dist - ideal + 0.45 : undefined,
    coming: wait ? announce(b, from, dir, o, s, stride) : null,
    make: () => {
      if (!path) return null;
      b.takeJump();
      return new Follow(b, path);
    },
  };
}

/** The palms on the top, for a take-off that is still a step or more away. */
function announce(b: Body, from: Launch, dir: V3, o: Obstacle, s: Style, stride: number): Body['coming'] {
  if (!o.ledge || (s.hands !== 'both' && s.hands !== 'near')) return null;
  const grip = palms(b, o.ledge.point, dir, inset(s, o));
  if (!grip) return null;
  const foot = Math.round((o.dist - 1) / Math.max(0.5, stride)) % 2 === 1 ? other(from.foot) : from.foot;
  const side = support(dir, o, foot);
  const holds = ([-1, 1] as const)
    .filter((k) => s.hands === 'both' || k === side)
    .map((k) => ({ limb: k < 0 ? ('leftHand' as const) : ('rightHand' as const), point: k < 0 ? grip.left : grip.right, normal: grip.normal, surface: grip.surface }));
  return { holds, due: b.tick + Math.round((o.dist + s.on) / Math.max(1, b.speed) / DT) };
}

/** Seconds before the take-off within which a press counts as timed. */
const CRISP = 0.2;

/** How far onto the top the palms go. Deep things are reached into, which keeps the hands in front of the eyes. */
const inset = (s: Style, o: Obstacle): number => (s.hands === 'both' ? Math.min(0.4, o.depth * 0.4) : Math.min(0.12, o.depth * 0.5));

/** The carrying side: the one the obstacle is on, or opposite the push-off foot when it is straight ahead. */
function support(dir: V3, o: Obstacle, foot: 0 | 1): number {
  const across = -dot(yawRight(yawOf(dir)), o.ledge?.out ?? o.out);
  return Math.abs(across) > 0.25 ? Math.sign(across) : -sideOf(foot);
}

function solve(b: Body, from: Launch, dir: V3, o: Obstacle, s: Style, ideal: number): Plan | null {
  const ledge = o.ledge;
  if (!ledge) return null;
  const top = ledge.point.y;
  const error = ideal - o.dist;
  const quality = clamp01(1.1 - Math.abs(error) / 1.2);
  const v0 = Math.max(b.speed, 2.2);
  // A clumsy distance costs speed: the body has to brake into its hands. A press at the right moment, rather than a button
  // held since long before, throws the body over it.
  const crisp = quality > 0.75 && b.jumpPressAge < CRISP ? 1.04 : 1;
  const speed = v0 * s.keep * crisp * (1 - 0.12 * (1 - quality));
  const cap = (from.standing ? JUMP.standing : JUMP.running) * b.can.power;
  const crossing = { ...ledge.point, y: top + s.clear };
  // Along-travel distance to a point past the edge, measured from toe-off.
  const reachTo = (state: State, d: number): number => dot(sub(mad(crossing, dir, d), state.p), dir);

  const refuse = (reason: string): void => b.why?.(`${s.verb}: ${reason}`);
  // Average share of the weight the supporting limb takes while it is down: little when the jump suffices.
  const effort = s.hands === 'none' ? [0.6, 1.2, 1.9, 2.6] : [0.6, 1.1, 1.6];
  for (const tempo of [1, 0.88, 0.76, 0.62]) {
    const vx = speed * tempo;
    const probe = bestPushOff(b, from, mul(dir, vx), 1.6);
    if (!probe) {
      refuse(`no push-off at ${vx.toFixed(1)} m/s`);
      continue;
    }
    const off = Math.max(s.off, 0.2);
    if (reachTo(probe.state, off) < 0.1) {
      refuse('already past the edge');
      continue;
    }
    const toHands = Math.max(0.02, reachTo(probe.state, s.on) / vx);
    const onHands = Math.max(0.07, reachTo(probe.state, off) / vx - toHands);
    const whole = toHands + onHands;
    for (const share of effort) {
      const gain = (share * G * onHands * onHands) / 2;
      const need = (from0: Toe): number => (crossing.y - from0.state.p.y + (G / 2) * whole * whole - gain) / whole;
      let toe: Toe | null = pushOff(b, from, mul(dir, vx), clamp(need(probe), 0.4, cap));
      if (toe) toe = pushOff(b, from, mul(dir, vx), clamp(need(toe), 0.4, cap)) ?? toe;
      else toe = bestPushOff(b, from, mul(dir, vx), cap);
      if (!toe) continue;
      const rise = ballistic(toe.state, toHands);
      const start = segEnd(rise);
      // The support adds a smooth push to the ballistic arc, so its force has a natural bell shape.
      const over = mad(start.p, dir, vx * onHands);
      over.y = start.p.y + start.v.y * onHands - (G / 2) * onHands * onHands + gain;
      const end: State = { p: over, v: { ...start.v, y: start.v.y + (share - 1) * G * onHands } };
      if (over.y < crossing.y - 0.05) {
        refuse(`${(crossing.y - over.y).toFixed(2)} m too low over the top`);
        continue;
      }
      if (end.v.y > 1.7 || onHands > 0.6) {
        refuse('too slow to carry over');
        break;
      }
      const press = push(s.hands === 'none' ? 'leg' : 'mixed', start, end, onHands);
      if (!withinStrength(press, b.can.power)) {
        refuse(`support would need ${(peakForce(press) / G).toFixed(1)} body weights`);
        break;
      }
      // The rest of the top still has to be cleared.
      const rest = Math.max(0, o.depth - off + 0.1) / vx;
      if (over.y + end.v.y * rest - (G / 2) * rest * rest < top + 0.24) {
        refuse('would not clear the far edge');
        continue;
      }
      if (!passable(b, [rise, press])) {
        refuse('no room to pass');
        continue;
      }
      const plan = assemble(b, from, dir, o, s, [toe.segment, rise, press], quality, error);
      if (plan) return plan;
      refuse('nothing to press on');
    }
  }
  return null;
}

function assemble(b: Body, from: Launch, dir: V3, o: Obstacle, s: Style, segments: Segment[], quality: number, error: number): Plan | null {
  const ledge = o.ledge;
  if (!ledge) return null;
  const T0 = (segments[0] as Segment).time;
  const T1 = T0 + (segments[1] as Segment).time;
  const T2 = T1 + (segments[2] as Segment).time;
  const contacts: PathContact[] = [...plantContact(b, from, T0)];
  const inward = mul(ledge.out, -1);
  const grip = palms(b, ledge.point, norm(v3(dir.x + inward.x, 0, dir.z + inward.z), dir), inset(s, o));
  const side = support(dir, o, from.foot);
  if (s.hands === 'none') {
    const spot = mad(ledge.point, dir, Math.min(0.14, o.depth * 0.5));
    const hold = footAt(b.world, spot.x, spot.z, ledge.point.y + 0.2, ledge.point.y - 0.2);
    if (!hold) return null;
    contacts.push({ limb: from.foot === 0 ? 'rightFoot' : 'leftFoot', from: T1, to: T2, ...hold, weight: 1 });
  } else {
    if (!grip) return null;
    const left = { limb: 'leftHand' as const, from: T1, to: T2, point: grip.left, normal: grip.normal, surface: grip.surface, weight: 0.5 };
    const right = { limb: 'rightHand' as const, from: T1, to: T2, point: grip.right, normal: grip.normal, surface: grip.surface, weight: 0.5 };
    if (s.hands === 'near') contacts.push({ ...(side > 0 ? right : left), weight: 1 });
    else contacts.push(left, right);
    if (s.verb === 'lazy-vault') contacts.push({ ...(side > 0 ? left : right), from: lerp(T1, T2, 0.5), weight: 0.5 });
  }
  // The torso leans over the hand that carries it.
  const roll = s.roll * side;
  const poses: Path['poses'] = [
    { t: 0, pitch: b.pitch.value, roll: b.roll.value, stature: 0.88 },
    { t: T0 * 0.7, pitch: s.pitch * 0.45, roll: roll * 0.4, stature: 0.95 },
    { t: Math.max(T0, T1 - 0.05), pitch: s.pitch, roll, stature: 0.66 },
    { t: lerp(T1, T2, 0.7), pitch: s.leave === undefined ? s.pitch : lerp(s.pitch, s.leave, 0.75), roll, stature: 0.62 },
    { t: T2 + 0.05, pitch: s.leave ?? s.pitch * 0.5, roll: roll * (s.leave === undefined ? 0.5 : 0.85), stature: 0.66 },
  ];
  const end = segEnd(segments[2] as Segment);
  // Reckoned from where the legs come down again, not from above the thing itself.
  const clear = segEnd(ballistic(end, TUCK));
  const ahead = fly(b.world, clear.p, clear.v, 2.4);
  const arc = { ...ahead, time: ahead.time + TUCK };
  // The flight that was really solved has the last word: nobody is thrown over a wall into the depth.
  const floor = arc.kind === 'wall' ? b.world.raycast(arc.com, v3(0, -1, 0), 30) : null;
  const impact = arc.kind === 'land' ? -dot(arc.velocity, arc.normal) : floor ? Math.sqrt(arc.velocity.y ** 2 + 2 * G * Math.max(0, floor.dist - BODY.stand)) : Infinity;
  // Nor onto the last hand's breadth of the far side.
  const brink = arc.kind === 'land' && room(b.world, arc.point, dir).before < 0.24 && !b.world.raycast({ ...mad(arc.point, dir, -0.45), y: arc.point.y + 0.2 }, v3(0, -1, 0), 0.2 + b.safeFall);
  if (impact > FALL.roll || brink) {
    b.why?.(`${s.verb}: the flight behind it ends badly`);
    return null;
  }
  return {
    verb: s.verb,
    segments,
    contacts,
    poses,
    exit: 'air',
    tucked: TUCK,
    quality,
    error,
    yaw: yawOf(dir),
    then: (body) => {
      body.liftAll();
      body.apex = body.p.y;
      const aim = arc.kind === 'land' ? aimAt(body, end, arc, false) : null;
      return new Stride('flight', { aim, launched: true, foot: from.foot });
    },
  };
}
