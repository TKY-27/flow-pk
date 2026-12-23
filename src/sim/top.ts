import type { Body } from './body';
import { insetFor, perch, settle, standOn } from './climb';
import type { Verb } from './contract';
import { Follow } from './follow';
import { aimAt, bestPushOff, harms, type Launch, type Option, plantContact, pushOff, scoreArc, type Toe } from './launch';
import { ballistic, type PathContact, push, riseSpeed, type Segment, segEnd, type State, withinStrength } from './path';
import { type Arc, fly, footAt, ledgeInFront, type Obstacle, topOf } from './perceive';
import { Stride } from './stride';
import { BODY, G, JUMP } from './tuning';
import { clamp, clamp01, distH, dot, lerp, mad, mul, sub, v3, yawOf, type V3 } from './vec';
import { palms, passable } from './vault';

/**
 * Tops up to hip and chest height as places to stand on or to jump from. A vault passes over; these two use the
 * top itself, which is what a runner does with a parapet that has a street behind it.
 */

/** Steps up and comes to rest on top, however little room there is. */
export function mount(b: Body, from: Launch, dir: V3, o: Obstacle): Option | null {
  const l = o.ledge;
  if (!l || o.height < 0.42 || o.height > 1.3 || l.headroom < 1.2) return null;
  const inward = mul(l.out, -1);
  if (dot(inward, dir) < 0.4) return null;
  const top = topOf(b.world, l.point, inward);
  const score = 1.9;
  const strideLength = b.speed * (from.contactTime + 0.13);
  const wait = from.nextGround && !from.standing && o.dist - strideLength > 0.7;
  if (o.dist > 1.1 + b.speed * 0.25 && !wait) return null;
  if (wait) return { name: 'mount', score, wait: o.dist - 0.95, pace: 4.4, make: () => null };
  const inset = insetFor(top);
  const feet = perch(b, l, inset);
  if (!feet) return null;
  const stand = standOn(l, inset, feet);
  if (!b.fits(stand.p, false, 0.85)) return null;
  const refuse = (reason: string): void => b.why?.(`mount: ${reason}`);
  const away = dot(sub(stand.p, b.p), inward);
  // As much of the speed as the ground takes is left there, the rest goes into the leg and the hands on top.
  // Right at it, standing or slipping along, the body goes up more than it goes forward.
  const close = from.standing || o.dist < 0.4;
  for (const pace of close ? [0.7, 1.1, 1.6] : [0.45, 0.6, 0.75, 0.9].map((keep) => clamp(b.speed * keep, 1.6, 6))) {
    for (const rise of [1.6, 2.2, 2.8, 3.4, JUMP.standing]) {
      const toe = bestPushOff(b, from, mul(inward, pace), rise * b.can.power);
      if (!toe) continue;
      const left = away - dot(sub(toe.state.p, b.p), inward);
      const speed = dot(toe.state.v, inward);
      // The front foot lands on top while the hips are still short of it, and the body stops over it.
      const brake = clamp(0.16 + speed * 0.14, 0.25, 1);
      // Right at it the way forward is nothing and the way up is all: the foot waits until the hips are high enough.
      const need = l.point.y + BODY.fold + 0.05 - toe.state.p.y;
      const up = toe.state.v.y;
      if (close && up * up < 2 * G * need) continue;
      const time = Math.max((left - brake) / Math.max(0.5, speed), close && need > 0 ? (up - Math.sqrt(up * up - 2 * G * need)) / G : -1);
      if ((time < 0 && !close) || time > 0.5) continue;
      const rising = ballistic(toe.state, Math.max(0.01, time));
      const on = segEnd(rising);
      if (on.p.y < l.point.y + BODY.fold || dot(sub(on.p, l.point), l.out) > 1.05) continue;
      for (const stop of [0.32, 0.38, 0.46, 0.56, 0.7]) {
        // Fast, the front foot is jammed against the edge and takes the run out of the body.
        const press = push(speed > 3 ? 'brace' : 'mixed', on, stand, stop, v3(0, -G, 0), v3());
        if (!withinStrength(press, b.can.power) || !passable(b, [rising, press], 0.14)) continue;
        const t0 = toe.segment.time;
        const t1 = t0 + rising.time;
        const front = from.foot === 0 ? 'rightFoot' : 'leftFoot';
        const back = from.foot === 0 ? 'leftFoot' : 'rightFoot';
        const contacts: PathContact[] = [
          ...plantContact(b, from, t0),
          { limb: front, from: t1, to: t1 + stop + 1, ...feet[front === 'leftFoot' ? 'left' : 'right'], weight: 0.6 },
          { limb: back, from: t1 + stop * 0.6, to: t1 + stop + 1, ...feet[back === 'leftFoot' ? 'left' : 'right'], weight: 0.4 },
        ];
        const grip = o.height > 0.8 ? palms(b, l.point, inward, 0.06) : null;
        if (grip) {
          const base = { from: t1 - 0.05, to: t1 + stop * 0.5, normal: grip.normal, surface: grip.surface, weight: 0.2 };
          contacts.push({ ...base, limb: 'leftHand', point: grip.left }, { ...base, limb: 'rightHand', point: grip.right });
        }
        return {
          name: 'mount',
          score,
          make: () => {
            b.takeJump();
            return new Follow(b, {
              verb: 'mount',
              segments: [toe.segment, rising, press],
              contacts,
              poses: [
                { t: 0, pitch: b.pitch.value, roll: b.roll.value, stature: 0.88 },
                { t: t1, pitch: grip ? 0.5 : 0.3, roll: 0, stature: 0.7 },
                { t: t1 + stop * 0.5, pitch: grip ? 0.45 : 0.2, roll: 0, stature: 0.72 },
                { t: t1 + stop, pitch: 0.12, roll: 0, stature: 0.92 },
              ],
              exit: 'ground',
              quality: 1,
              error: 0,
              yaw: yawOf(inward),
              then: settle,
            });
          },
        };
      }
      refuse(`cannot stop ${speed.toFixed(1)} m/s on top`);
    }
  }
  return null;
}

/** One foot on the top as the body comes over it, and off again into a jump. */
export function spring(b: Body, from: Launch, dir: V3, o: Obstacle): Option | null {
  const l = o.ledge;
  if (!l || o.height < 0.42 || o.height > 1.15 || o.depth > 1 || b.speed < 3 || from.standing || l.headroom < 1.7) return null;
  const square = -dot(o.out, dir);
  if (square < 0.6) return null;
  const strideLength = b.speed * (from.contactTime + 0.13);
  // Far enough away to rise to it: the hips have to get to 0.58 m over the top before the foot does.
  const up = JUMP.standing * 0.97 * b.can.power;
  const lift = clamp(o.height + 0.58 - 1.05, 0, (up * up) / (2 * G) - 0.02);
  const least = 0.3 + b.speed * (0.09 + (0.85 * (up - Math.sqrt(up * up - 2 * G * lift))) / G);
  const ideal = clamp(least + 0.2, 0.6, 3);
  // The next foot is only worth waiting for while it still lands far enough away.
  const wait = from.nextGround && o.dist - strideLength > least;
  if (o.dist > 0.9 + b.speed * 0.42 && !wait) return null;
  const refuse = (reason: string): void => b.why?.(`spring: ${reason}`);
  const inset = clamp(o.depth - 0.1, 0.02, 0.45);
  const spot = mad(l.point, dir, inset);
  const foot = footAt(b.world, spot.x, spot.z, l.point.y + 0.2, l.point.y - 0.12) ?? footAt(b.world, l.point.x + dir.x * 0.03, l.point.z + dir.z * 0.03, l.point.y + 0.2, l.point.y - 0.12);
  if (!foot) return null;
  const reach = dot(sub(foot.point, b.p), dir);
  const cap = JUMP.standing * b.can.power;
  // Up to knee height the foot only taps the top. Something waist high is stepped on deep and slower, and pushed off for longer.
  const deep = clamp01((o.height - 0.6) / 0.4);
  const behind = lerp(0.36, 0.52, deep);
  const past = lerp(0.42, 0.56, deep);

  /** From the top onwards: the push and the flight it buys. */
  const leap = (on: State, v: number): { press: Segment; off: State; arc: Arc; score: number } | null => {
    let best: { press: Segment; off: State; arc: Arc; score: number } | null = null;
    for (const vy of [2.8, 2.1, 1.4, 3.6, JUMP.leap]) {
      // The wider the gap, the more goes into it: what the step up has cost comes back in the push.
      for (const vh of vy > 3 ? [v * 0.97, Math.max(v * 0.97, JUMP.surge * b.can.speed)] : [v * 0.97]) {
        const off: State = { p: { ...mad(foot.point, dir, past), y: foot.point.y + 1.05 - 0.06 * deep }, v: { ...mul(dir, vh), y: vy * b.can.power } };
        const time = dot(sub(off.p, on.p), dir) / ((v + vh) / 2);
        const press = push('leg', on, off, time);
        if (!withinStrength(press, b.can.power)) continue;
        const arc = fly(b.world, off.p, off.v, 2);
        // Short of the far roof there is still its edge: hands take what the feet do not reach.
        const caught = arc.kind === 'wall' && dot(arc.normal, dir) < -0.5 && (ledgeInFront(b.world, arc.com, dir, 1, arc.com.y + 0.1, arc.com.y + 1.1)?.headroom ?? 0) > 1.05;
        // No more height and pace than the gap asks for.
        const score = (caught ? 1.4 : scoreArc(b, arc, on.p, foot.point.y, 0.2)) - 0.45 * Math.max(0, vy - 2.8) - 0.12 * Math.max(0, vh - v);
        if ((arc.kind === 'land' || caught) && (!best || score > best.score) && passable(b, [press], 0.15)) best = { press, off, arc, score };
      }
    }
    return best;
  };

  if (wait) {
    // Worth preparing for only when there is somewhere to go from the top.
    const v = b.speed * lerp(0.95, 0.8, deep);
    const on: State = { p: { ...mad(foot.point, dir, -behind), y: foot.point.y + lerp(0.72, 0.6, deep) }, v: { ...mul(dir, v), y: 0.3 } };
    const next = leap(on, v);
    return next && next.score > 0.7 ? { name: 'spring', score: 2.95, leap: distH(next.arc.point, foot.point) > 1.8, hurts: next.arc.kind === 'land' && harms(b, next.arc), wait: o.dist - ideal + 0.3, make: () => null } : null;
  }
  for (const k of deep > 0.3 ? [0.9, 0.82, 0.74, 0.66] : [0.96, 0.86, 0.74]) {
    const v = b.speed * k;
    const probe: Toe | null = bestPushOff(b, from, mul(dir, v), 2);
    if (!probe) continue;
    const time = (reach - behind - dot(sub(probe.state.p, b.p), dir)) / v;
    if (time < 0.03) {
      refuse('too close');
      continue;
    }
    for (const over of [0.78, 0.66, 0.59, 0.55]) {
      const toe = pushOff(b, from, mul(dir, v), riseSpeed(foot.point.y + over - probe.state.p.y, time));
      if (!toe || toe.state.v.y > cap || toe.state.v.y < 0.2) continue;
      const rising = ballistic(toe.state, time);
      const on = segEnd(rising);
      if (on.p.y < foot.point.y + BODY.fold + 0.04 || on.v.y < -1.2 || !passable(b, [rising], 0.15)) continue;
      const next = leap(on, v);
      if (!next) {
        refuse('nowhere to go from the top');
        continue;
      }
      if (next.score < 0.7) continue;
      const t0 = toe.segment.time;
      const t1 = t0 + time;
      const t2 = t1 + next.press.time;
      const quality = clamp01(1.1 - Math.abs(ideal - o.dist) / 1.2);
      const limb = from.foot === 0 ? 'rightFoot' : 'leftFoot';
      const depth = distH(next.arc.point, foot.point);
      return {
        name: 'spring',
        score: 2.95,
        leap: depth > 1.8,
        hurts: next.arc.kind === 'land' && harms(b, next.arc),
        make: () => {
          b.takeJump();
          return new Follow(b, {
            verb: 'step-vault',
            segments: [toe.segment, rising, next.press],
            contacts: [...plantContact(b, from, t0), { limb, from: t1, to: t2, ...foot, weight: 1 }],
            poses: [
              { t: 0, pitch: b.pitch.value, roll: b.roll.value, stature: 0.88 },
              { t: t1, pitch: 0.28, roll: 0, stature: 0.74 },
              { t: t2, pitch: 0.12, roll: 0, stature: 1.04 },
            ],
            exit: 'air',
            quality,
            error: ideal - o.dist,
            yaw: yawOf(dir),
            then: (body) => {
              const verb: Verb = depth > 1.2 ? 'jump' : 'drop';
              body.emit({ type: 'takeoff', tick: body.tick, verb, point: { ...foot.point }, surface: foot.surface, velocity: { ...body.v }, quality });
              body.liftAll();
              body.apex = body.p.y;
              body.act(verb);
              return new Stride('flight', { aim: next.arc.kind === 'land' ? aimAt(body, next.off, next.arc, false) : null, foot: from.foot === 0 ? 1 : 0, launched: true });
            },
          });
        },
      };
    }
  }
  return null;
}
