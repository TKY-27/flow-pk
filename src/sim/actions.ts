import { footLimb, other, type Body, type ModeRun } from './body';
import { underbar } from './bars';
import { catchNow, catLeap, lower, mantle, overLedge, wallClimb } from './climb';
import type { Rod } from './collision';
import type { Verb } from './contract';
import { Follow } from './follow';
import { aimAt, harms, jump, type Launch, leaps, leave, type Option, plantContact, plantTime, pushOff, pushOffTo, scoreArc, SLOW, type Toe, turnLimit } from './launch';
import { Ladder } from './ladder';
import { ballistic, type PathContact, push, segEnd, type State, withinStrength } from './path';
import { type Ahead, type Arc, fly, footAt, type LadderHold, ladderNear, type Ledge, ledgeInFront, ledges, lookAhead, onRod, type Obstacle, pipeNear, rodDir, topOf } from './perceive';
import { Slide } from './slide';
import { Stride } from './stride';
import { surfaceProps } from './surfaces';
import { hold, rodUse } from './swing';
import { BODY, FALL, G, JUMP } from './tuning';
import { clamp, clamp01, dist, distH, dot, lenH, mad, mul, norm, reject, sub, turn, v3, wrapAngle, yawOf, yawRight, type V3 } from './vec';
import { passable, vault } from './vault';
import { scale } from './onto';
import { mount, spring } from './top';
import { WallRun, wallRun } from './wall';

/** Free height under a hold that a hanging body needs, knees a little bent. */
const HANG_CLEAR = 1.95;

interface Flight {
  airTime: number;
  foot: 0 | 1;
  launched: boolean;
  /** The next stride had ground to land on, so this is only the gap between two steps. */
  grounded: boolean;
}

/**
 * Turns intent plus geometry into the next movement. Every option is solved to the end, within human limits,
 * before it is offered. The best one is executed; when none fits, nothing happens or the player simply jumps.
 */
export const act = {
  /** With a foot on the ground. Returns the chosen manoeuvre or null. */
  onGround(b: Body, from: Launch, jumpNow: boolean): ModeRun | null {
    if (b.crouchPressed && !b.input.jump && b.speed > 3.3 && !from.standing) {
      b.takeCrouch();
      b.liftAll();
      return new Slide(from.foot);
    }
    // Crouching at an edge means going over it the careful way.
    if ((b.crouchPressed || (b.input.crouch && b.tick % 6 === 0)) && !b.input.jump && b.speed < 2) {
      const down = lower(b, from);
      if (down) return down;
    }
    const auto = !jumpNow && b.assist.auto && b.input.sprint && b.speed > 2.5 && from.fresh > 0.95;
    // Walking up to rungs and going on means climbing them.
    if (b.wishSpeed > 0 && b.speed < 5 && b.tick % 4 === 0) {
      const rungs = ladderNear(b.world, b.p, b.wish, 0.62);
      if (rungs && dot(b.wish, rungs.out) < -0.75) return climbOn(b, rungs);
    }
    if (!jumpNow && !auto) {
      // Keep the cue for tutorials alive without paying for it every step.
      if (from.fresh === 1 && b.tick % 2 === 0) b.offer = null;
      return null;
    }
    // Too late on this foot: it is already leaving the ground.
    if (!from.standing && plantTime(b, from, b.speed) < 0.06) {
      b.promise(0.25);
      return null;
    }
    const options = survey(b, from);
    b.approach = Infinity;
    // A press kept alive for something ahead is not a wish for whatever else there is.
    const fresh = b.jumpPressAge <= b.assist.buffer;
    for (const o of options) {
      if (!fresh && b.jumpPressed && (o.score < 0.6 || (o.hurts && o.score < 1.5))) break;
      if (auto && o.score < 2) break;
      if (auto && o.leap) continue;
      // A held button only asks for a traversal; a plain hop needs a press.
      if (!b.jumpPressed && o.score < 1.5) break;
      if (!b.jumpPressed && o.hurts) continue;
      if (o.wait !== undefined) {
        if (canWait(b, from)) {
          b.plantAt = o.wait;
          b.coming = o.coming ?? null;
          b.approach = o.pace ?? Infinity;
          b.promise(o.wait / Math.max(1, b.speed) + 0.12);
          return null;
        }
        continue;
      }
      const run = o.make();
      if (run) return run;
    }
    // Nothing yet, for instance deep in a landing: the press waits for the leg to be able to push.
    b.promise(0.2);
    return null;
  },

  /**
   * Kicks away from a wall. The look decides where to, the leg decides how hard. `safe` asks for something to arrive at.
   * Whoever looks and steers into the wall wants what is above it: they are only thrown back onto ground that is really there.
   */
  kickOff(b: Body, out: V3, foot: 0 | 1, safe = false): ModeRun | null {
    const inward = mul(out, -1);
    const o = { ...b.p, y: b.p.y - 0.45 };
    const wall = b.world.raycast(o, inward, 1.05);
    if (!wall) return null;
    const power = b.can.power;
    const look = b.wishSpeed > 0 && dot(b.wish, out) > -0.3 ? b.wish : b.look;
    const tangent = reject(v3(b.v.x, 0, b.v.z), out);
    const steer = reject(look, out);
    const push1 = clamp(2.4 + 0.9 * dot(look, out), 2, 3.3) * power;
    let best: { score: number; state: State; time: number; arc: ReturnType<typeof fly> } | null = null;
    for (const k of [1, 0.8]) {
      for (const up of [2.9, 2.4]) {
        const vh = mad(mad(mul(tangent, 0.85), out, push1 * k), steer, 1.1 * power);
        const v = v3(vh.x, up * power, vh.z);
        for (const time of [0.17, 0.2, 0.24, 0.28]) {
          const p = { x: b.p.x + ((b.v.x + v.x) / 2) * time, y: b.p.y + ((b.v.y + v.y) / 2) * time * 0.8, z: b.p.z + ((b.v.z + v.z) / 2) * time };
          const state = { p, v };
          const seg = push('legs', { p: b.p, v: b.v }, state, time, v3(b.force.x, b.force.y - G, b.force.z));
          if (!withinStrength(seg, power) || !passable(b, [seg], 0.13)) continue;
          const arc = fly(b.world, p, v, 2);
          const score = scoreArc(b, arc, b.p, b.p.y - BODY.stand, 0) + 0.3 * k + (up > 2.5 ? 0.1 : 0);
          if (!best || score > best.score) best = { score, state, time, arc };
          break;
        }
      }
    }
    if (!best) return null;
    const { state, time, arc } = best;
    const facing = dot(b.look, out) < -0.3 && (b.wishSpeed === 0 || dot(b.wish, out) < -0.3);
    if (facing && (arc.kind !== 'land' || harms(b, arc))) {
      b.why?.('wall kick: nothing to land on behind, and the runner faces the wall');
      return null;
    }
    if (safe && (arc.kind === 'none' || (arc.kind === 'land' && -dot(arc.velocity, arc.normal) > FALL.roll) || (arc.kind === 'wall' && arc.time > 1))) return null;
    b.takeJump();
    const limb = footLimb(foot);
    return new Follow(b, {
      verb: 'wall-kick',
      segments: [push('legs', { p: b.p, v: b.v }, state, time, v3(b.force.x, b.force.y - G, b.force.z))],
      contacts: [{ limb, from: 0, to: time, point: b.contacts[limb].active ? b.contacts[limb].point : wall.point, normal: wall.face, surface: wall.surface, weight: 1 }],
      poses: [
        { t: 0, pitch: b.pitch.value, roll: b.roll.value, stature: 0.8 },
        { t: time, pitch: 0.1, roll: 0, stature: 1 },
      ],
      exit: 'air',
      quality: clamp01(0.5 + 0.12 * lenH(tangent)),
      error: 0,
      yaw: yawOf(v3(state.v.x, 0, state.v.z)),
      then: (body) => {
        // Whoever let go of an edge on purpose does not take it again on the way out.
        if (safe) body.noGrab = 45;
        body.emit({ type: 'takeoff', tick: body.tick, verb: 'wall-kick', point: wall.point, surface: wall.surface, velocity: { ...body.v }, quality: 1 });
        body.liftAll();
        body.apex = body.p.y;
        const aim = arc.kind === 'land' ? aimAt(body, state, arc, body.wishSpeed === 0) : null;
        return new Stride('flight', { launched: true, foot, aim });
      },
    });
  },

  /** Out of a slide straight into a jump, off the leading foot. Weaker than an upright take-off. */
  slideJump(b: Body, foot: 0 | 1): ModeRun | null {
    const ground = b.world.raycast(b.p, v3(0, -1, 0), 0.8);
    if (!ground) return null;
    const time = 0.24;
    const v = mul(v3(b.v.x, 0, b.v.z), 0.92);
    const p = mad(b.p, mul(v, 1 / 0.96), time);
    p.y = ground.point.y + BODY.stand * 0.95;
    const state = { p, v: { ...v, y: 2.3 * b.can.power } };
    const seg = push('legs', { p: b.p, v: b.v }, state, time, v3(b.force.x, b.force.y - G, b.force.z));
    if (!withinStrength(seg, b.can.power) || !b.fits(p, false, 0.9)) return null;
    b.low = false;
    const spot = mad(ground.point, b.heading, 0.35);
    const hold = footAt(b.world, spot.x, spot.z, ground.point.y + 0.3, ground.point.y - 0.3);
    if (!hold) return null;
    b.touch(footLimb(foot), hold.point, hold.normal, hold.surface, 1);
    const from: Launch = { foot, fresh: 1, standing: false, nextGround: true, contactTime: time };
    const arc = fly(b.world, p, state.v, 2);
    return leave(b, from, { segment: seg, state }, 'jump', 1, 0, arc.kind === 'land' ? aimAt(b, state, arc, false) : null);
  },

  /** Without support: late jumps, walls, ledges, bars, ladders. */
  inFlight(b: Body, f: Flight): ModeRun | null {
    if (b.noGrab > 0) b.noGrab--;
    if (!f.launched && !f.grounded && f.airTime <= b.assist.coyote && b.jumpWanted) {
      const late = lateJump(b, f);
      if (late) return late;
    }
    if (!f.launched && f.airTime < 0.18) return null;
    if (b.noGrab > 0) return null;
    const holding = b.input.jump;
    const reaching = holding || b.assist.catch;
    // Spread the queries over ticks: hands and eyes are not faster than this either.
    if (b.tick % 3 === 0 && reaching) {
      const rod = grabRod(b);
      if (rod) return rod;
    }
    if (b.tick % 3 === 1 && reaching && b.v.y < 1.5) {
      const caught = grabLedge(b, holding);
      if (caught) return caught;
    }
    if (holding && b.jumpPressed) return meetWall(b, f);
    return null;
  },
};

/** Whether the press will still count when the next foot lands. */
const canWait = (b: Body, from: Launch): boolean =>
  from.nextGround && !from.standing && ((b.assist.hold && b.input.jump) || (b.jumpPressed && b.assist.buffer > 0.12));

/** Reads the way ahead and lists everything the body could do about it, best first. */
export function survey(b: Body, from: Launch): Option[] {
  const speed = b.speed;
  const foot = b.contacts[footLimb(from.foot)].point;
  const dir = leading(b);
  const range = clamp(1.6 + speed * 0.62, 2, 6.8);
  const ahead = lookAhead(b.world, b.p, foot.y, dir, range);
  const options: Option[] = [];
  const o = ahead.obstacle;
  const push = (x: Option | null): void => {
    if (x) options.push(x);
  };
  const moving = b.wishSpeed > 0 || speed > 1.5;
  if (o && moving) {
    const tall = o.height > 2 || !o.ledge;
    if (tall) push(wallRun(b, from, dir, o));
    // With a gap in front of it, the way to reach it is a jump, solved below.
    if (ahead.edge === null || o.dist < ahead.edge + 0.3) {
      push(vault(b, from, dir, o));
      push(spring(b, from, dir, o));
      push(mount(b, from, dir, o));
      push(mantle(b, from, o));
      if (tall && dot(o.out, dir) < -0.55) push(wallClimb(b, from, o, climbHold(b, o, foot.y)));
    }
  }
  if (o && o.under > 0.62 && o.under < 1.5 && o.dist < 3) {
    // There is a way under: crouch is the answer, so do not jump into the lintel.
    for (const x of options) x.score -= 0.3;
  }
  options.push(...rods(b, from, dir));
  push(underbar(b, from, dir));
  const rungs = moving ? ladderNear(b.world, b.p, dir, 1.2 + speed * 0.3) : null;
  if (rungs) options.push({ name: 'ladder', score: 2.7, wait: distH(rungs.rungs[0] as V3, b.p) > 0.85 ? distH(rungs.rungs[0] as V3, b.p) - 0.6 : undefined, make: () => climbOn(b, rungs) });

  const pipe = moving && !rungs ? pipeNear(b.world, b.p, dir, 0.9 + speed * 0.3) : null;
  if (pipe) {
    const away = distH(pipe.rungs[0] as V3, b.p);
    const make = ontoPipe(b, from, pipe);
    if (make) options.push({ name: 'pipe', score: 1.95, make });
    else if (from.nextGround && away > 1) options.push({ name: 'pipe', score: 1.95, wait: away - 0.95, make: () => null });
  }

  // At a wall that can be climbed the answer is now, from this very foot. A cleaner way a step later is for walls further off.
  const hold = o && moving && o.dist < 2.5 && (ahead.edge === null || o.dist < ahead.edge + 0.3) && dot(o.out, dir) < -0.5 && o.height > 0.95
    ? (o.ledge && o.height < 3 && o.ledge.headroom >= 1.05 ? o.ledge : climbHold(b, o, foot.y)) : null;
  const plan = hold && o && (o.height > 1.42 || o.depth > 2.3) ? scale(b, from, hold) : null;
  if (plan) {
    options.splice(0, options.length, ...options.filter((x) => x.wait === undefined));
    options.push({ name: 'scale', score: 1.95, make: () => (b.takeJump(), new Follow(b, plan)) });
  }

  const edge = ahead.edge;
  // The soonest next foothold: finish this stance, a chopped step, and the foot lands ahead of the body.
  const chop = speed * (from.fresh * from.contactTime + 0.055) + Math.min(0.5, speed * 0.065);
  const early = edge !== null && from.nextGround && !from.standing && (from.fitted || edge - chop > 0.08);
  if (early) {
    // Only somebody who asks right now is taken over an edge with nothing to land on.
    const over = fly(b.world, { ...mad(b.p, dir, edge + 0.3), y: foot.y + 1.12 }, { ...mul(dir, speed * 0.95), y: JUMP.running * 0.95 * b.can.power }, 2.2);
    const lands = over.kind === 'land' ? -dot(over.velocity, over.normal) < FALL.roll : over.kind === 'wall' && over.time < 0.8 && Math.abs(over.normal.y) < 0.5;
    options.push({ name: 'jump at the edge', score: lands ? 2.2 : 1.2, hurts: over.kind === 'land' ? harms(b, over) : !lands, wait: edge - 0.12, make: () => null });
  }
  // The push-off has to get past what stands in front of the feet, a railing for instance.
  const flights = leaps(b, from, dir, edge).filter((l) => passable(b, [l.toe.segment], 0.13) && !(o && !b.input.sprint && overshoots(b, l.arc, dir)));
  // One more step and the foot is at the edge: that is where a jumper wants to leave from.
  const last = options.find((x) => x.name === 'jump at the edge');
  const stride = speed * (from.contactTime + 0.125);
  if (last && last.score > 2 && edge !== null && (from.fitted || edge - dot(sub(foot, b.p), dir) < stride * 2.45)) last.score = Math.max(last.score, (flights[0]?.score ?? 0) + 0.05);
  for (const l of flights) {
    if (l.arc.kind !== 'wall' || options.length > 8) continue;
    const inward = norm(v3(-l.arc.normal.x, 0, -l.arc.normal.z), dir);
    if (dot(inward, dir) < 0.45 || Math.abs(l.arc.normal.y) > 0.5) continue;
    const ledge = ledgeInFront(b.world, l.arc.com, inward, 1, l.arc.com.y - 0.1, l.arc.com.y + 1.5);
    if (!ledge) continue;
    push(catLeap(b, from, ledge, edge));
    break;
  }
  const best = flights[0];
  // A hop into the wall in front helps little. In a moment the leg may be able to do better. If not, a hop is still an answer,
  // though not one that ends with the belly on a low wall: from a stand there is one on the spot.
  const futile = o && o.dist < 1 && best?.arc.kind === 'wall' && best.score < -0.5 && (b.jumpPressAge < 0.07 || (o.height < 1.5 && !from.standing));
  if (best && !futile) options.push(jump(b, from, best, ahead));
  // What lies behind something in the way cannot be seen: a harmful drop there is not what the player asked for.
  // Springing off it at a sprint, with a landing that a roll takes, is the exception: that is the rhythm of roofs.
  if (o && o.height > 0.42) for (const x of options) if (x.hurts && !(x.name === 'spring' && b.input.sprint)) x.score -= 1;
  // Over the open edge of a roof the player sees what is there and may jump. Over a wall the runner refuses.
  if (o && o.height > 0.42) options.splice(0, options.length, ...options.filter((x) => !x.deadly));
  options.sort((x, y) => y.score - x.score);
  b.why?.(`choice: ${options.map((x) => `${x.name} ${x.score.toFixed(1)}${x.wait === undefined ? '' : ' (later)'}`).join(', ')}`);
  const first = options[0];
  b.offer = first && first.score > 1.5 && o ? { verb: offerVerb(o, ahead), point: { ...(o.ledge?.point ?? o.point) } } : best && edge !== null ? { verb: 'jump', point: { ...best.arc.point } } : null;
  return options;
}

const offerVerb = (o: Obstacle, ahead: Ahead): Verb =>
  o.height < 0.72 ? 'step-vault' : o.height <= 1.42 && o.depth <= 2.3 ? (o.depth > 0.6 ? 'kong' : 'speed-vault') : o.height < 2.45 ? 'mantle' : ahead.edge !== null ? 'cat-leap' : 'wall-climb';

/** Lands on something too short to come to rest on, with a fall behind it that hurts. Only a sprinter means to run on from there. */
function overshoots(b: Body, arc: Arc, dir: V3): boolean {
  if (arc.kind !== 'land') return false;
  const top = topOf(b.world, arc.point, dir);
  return top.depth < 1.2 && top.fall > b.safeFall;
}

/** The direction a take-off would really go: travel, bent towards the intent as far as a step can bend it. */
function leading(b: Body): V3 {
  if (b.speed < 1.5) return b.intent;
  const diff = wrapAngle(yawOf(b.intent) - yawOf(b.heading));
  return Math.abs(diff) > (b.speed < SLOW ? 1.9 : 1.1) ? b.heading : turn(b.heading, clamp(diff, -turnLimit(b), turnLimit(b)));
}

/** Highest hold a wall climb could reach. */
function climbHold(b: Body, o: Obstacle, groundY: number): Ledge | null {
  // A slot under a ceiling leads nowhere. Somebody has to look up at it to want it.
  const list = ledges(b.world, o.point, mul(o.out, -1), groundY + 1.9, groundY + 3.75).filter((l) => l.headroom > 1.05 || (l.headroom > 0.3 && b.input.pitch > 0.3));
  return list.find((l) => l.point.y - groundY < 3.3) ?? list[list.length - 1] ?? null;
}

/** Bars, cables and ladders within a jump. */
function rods(b: Body, from: Launch, dir: V3): Option[] {
  const out: Option[] = [];
  const foot = b.contacts[footLimb(from.foot)].point;
  for (const rod of b.world.rodsNear(b.p, 5)) {
    const use = rodUse(rod, dir);
    if (!use) continue;
    const grip = gripAhead(b, rod, use, dir, foot.y);
    if (!grip) continue;
    const ahead = distH(grip, b.p);
    for (const [below, back] of [[1.02, 0.25], [1.1, 0.05], [0.9, 0.4]] as const) {
      const target = { ...mad(grip, dir, -back), y: grip.y - below };
      const solved = ahead < 0.35 ? null : pushOffTo(b, from, target, 0.5);
      const toe = solved?.toe ?? (ahead < 0.35 ? hopTo(b, from, target) : null);
      if (!toe) continue;
      const time = solved?.time ?? 0.12;
      const path = ballistic(toe.state, time);
      if (!passable(b, [path], 0.14) || dist(segEnd(path).p, grip) > BODY.reach) continue;
      const T = toe.segment.time + time;
      const point = grip;
      const right = yawRight(yawOf(dir));
      const hand = (s: number) => ({
        limb: s < 0 ? ('leftHand' as const) : ('rightHand' as const),
        from: T - 0.001,
        to: T + 1,
        point: onRod(rod, mad(point, right, s * 0.2)).point,
        normal: v3(0, 1, 0),
        surface: rod.surface,
        weight: 0.5,
      });
      out.push({
        name: use,
        score: 2.5 - 0.1 * ahead,
        make: () => {
          b.takeJump();
          return new Follow(b, {
            verb: 'jump',
            segments: [toe.segment, path],
            contacts: [...plantContact(b, from, toe.segment.time), hand(-1), hand(1)],
            poses: [
              { t: 0, pitch: b.pitch.value, roll: 0, stature: 0.88 },
              { t: T, pitch: -0.1, roll: 0, stature: 1 },
            ],
            exit: 'air',
            quality: 1,
            error: 0,
            yaw: yawOf(dir),
            then: (body) => hold(body, rod, use, point),
          });
        },
      });
      break;
    }
  }
  return out;
}

/** Where along the rod the hands would meet it when jumping along `dir`, if it is at a height arms can reach. */
function gripAhead(b: Body, rod: Rod, use: 'bar' | 'cable', dir: V3, feetY: number): V3 | null {
  const d = rodDir(rod);
  const length = Math.sqrt((rod.b.x - rod.a.x) ** 2 + (rod.b.y - rod.a.y) ** 2 + (rod.b.z - rod.a.z) ** 2);
  let point: V3;
  if (use === 'bar') {
    // Intersect the line of travel with the bar, seen from above.
    const denom = dir.x * d.z - dir.z * d.x;
    if (Math.abs(denom) < 0.3) return null;
    const rx = rod.a.x - b.p.x;
    const rz = rod.a.z - b.p.z;
    const s = (rx * dir.z - rz * dir.x) / denom;
    if (s < 0.15 || s > length - 0.15) return null;
    point = mad(rod.a, d, s);
  } else {
    const near = onRod(rod, mad(b.p, dir, 0.6 + b.speed * 0.35)).point;
    point = near;
    if (distH(onRod(rod, near).point, mad(b.p, dir, dot(sub(near, b.p), dir))) > 0.6) return null;
  }
  const height = point.y - feetY;
  const away = dot(sub(point, b.p), dir);
  if (height < 1.75 || height > 3.1 || away < -0.15 || away > 4.5) return null;
  if (b.world.raycast({ ...point, y: point.y - 0.1 }, v3(0, -1, 0), HANG_CLEAR)) return null;
  return b.world.clear(b.p, mad({ ...point, y: point.y - 0.15 }, dir, -0.1)) ? point : null;
}

/** Straight up to something right above. */
function hopTo(b: Body, from: Launch, target: V3): Toe | null {
  for (const vy of [1.6, 2.1, 2.6, 3]) {
    if (b.contacts[footLimb(from.foot)].point.y + 1.05 + (vy * vy) / (2 * G) < target.y - 0.05) continue;
    const toe = pushOff(b, from, mul(sub({ ...target, y: 0 }, { ...b.p, y: 0 }), 0.8), Math.min(vy, JUMP.standing * b.can.power));
    if (toe) return toe;
  }
  return null;
}

/** The foot has just left an edge but the leg still reaches it. */
function lateJump(b: Body, f: Flight): ModeRun | null {
  const limb = footLimb(f.foot);
  const c = b.contacts[limb];
  const away = Math.sqrt((c.point.x - b.p.x) ** 2 + (c.point.y - b.p.y) ** 2 + (c.point.z - b.p.z) ** 2);
  if (away > BODY.leg + 0.16) return null;
  const v = v3(b.v.x * 0.96, 0, b.v.z * 0.96);
  const time = 0.09;
  const state: State = { p: { x: b.p.x + b.v.x * time, y: b.p.y + 0.06, z: b.p.z + b.v.z * time }, v: { ...v, y: 0 } };
  for (const vy of [2.7, 2.3, 1.9, 1.5]) {
    state.v.y = vy * b.can.power;
    const segment = push('leg', { p: b.p, v: b.v }, state, time, v3(0, -G, 0));
    if (!withinStrength(segment, b.can.power)) continue;
    const from: Launch = { foot: f.foot, fresh: 0, standing: false, nextGround: false, contactTime: time };
    const arc = fly(b.world, state.p, state.v, 2.4);
    // A button that is merely still held does not throw anybody into the depth.
    if (!b.jumpPressed && (arc.kind !== 'land' || harms(b, arc))) return null;
    b.touch(limb, c.point, c.normal, c.surface, 1);
    return leave(b, from, { segment, state }, 'jump', 0.3, -0.4, arc.kind === 'land' ? aimAt(b, state, arc, false) : null);
  }
  return null;
}

function grabRod(b: Body): ModeRun | null {
  const list = b.world.rodsNear(b.p, 1.6);
  if (list.length === 0) return null;
  const travel = b.speed > 0.8 ? b.heading : b.look;
  const chest = { ...mad(b.p, travel, 0.1), y: b.p.y + 1 };
  let best: { rod: Rod; point: V3; use: 'bar' | 'cable'; dist: number } | null = null;
  for (const rod of list) {
    const use = rodUse(rod, travel);
    if (!use) continue;
    const { point, dist: away } = onRod(rod, chest);
    const reach = Math.sqrt((point.x - b.p.x) ** 2 + (point.y - b.p.y) ** 2 + (point.z - b.p.z) ** 2);
    if (point.y - b.p.y < 0.55 || reach > 1.22 || away > 0.5 || (best && away > best.dist)) continue;
    // Nobody hangs from a bar with the feet on the ground.
    if (b.world.raycast(point, v3(0, -1, 0), HANG_CLEAR)) continue;
    best = { rod, point, use, dist: away };
  }
  if (best) {
    b.takeJump();
    return hold(b, best.rod, best.use, best.point);
  }
  const ladder = ladderNear(b.world, b.p, b.wishSpeed > 0 ? b.wish : b.look, 0.95);
  if (ladder && lenH(b.v) < 5 && b.v.y > -6) return climbOn(b, ladder);
  const pipe = b.input.jump && lenH(b.v) < 4 && b.v.y > -5 && b.v.y < 1.5 ? pipeNear(b.world, b.p, b.wishSpeed > 0 ? b.wish : b.look, 0.75) : null;
  return pipe ? climbOn(b, pipe) : null;
}

/** The step or small jump that brings the body to a pipe with the hands on it. */
function ontoPipe(b: Body, from: Launch, pipe: LadderHold): (() => ModeRun) | null {
  const near = pipe.rungs.reduce((a, r) => (Math.abs(r.y - b.p.y - 0.4) < Math.abs(a.y - b.p.y - 0.4) ? r : a));
  const target = { ...mad(near, pipe.out, 0.44), y: b.p.y + 0.3 };
  if (distH(target, b.p) < 0.2) return () => climbOn(b, pipe);
  const solved = pushOffTo(b, from, target, 0.3, [2.4, 1.8, 3, 1.3].map((s) => Math.max(s, b.speed * 0.5)));
  if (!solved) return null;
  const path = ballistic(solved.toe.state, solved.time);
  if (!passable(b, [path], 0.14)) return null;
  const T = solved.toe.segment.time + solved.time;
  const grip = (limb: 'leftHand' | 'rightHand', y: number): PathContact => ({ limb, from: T - 0.01, to: T + 1, point: { ...near, y }, normal: pipe.out, surface: pipe.surface, weight: 0.5 });
  return () => {
    b.takeJump();
    return new Follow(b, {
      verb: 'pipe',
      segments: [solved.toe.segment, path],
      contacts: [...plantContact(b, from, solved.toe.segment.time), grip('leftHand', target.y + 0.5), grip('rightHand', target.y + 0.68)],
      poses: [
        { t: 0, pitch: b.pitch.value, roll: 0, stature: 0.9 },
        { t: T, pitch: 0.05, roll: 0, stature: 0.95 },
      ],
      exit: 'air',
      quality: 1,
      error: 0,
      yaw: yawOf(mul(pipe.out, -1)),
      then: (body) => climbOn(body, pipe),
    });
  };
}

function climbOn(b: Body, rungs: LadderHold): ModeRun {
  b.takeJump();
  b.liftAll();
  return new Ladder(b, rungs);
}

/** Whether this fall ends badly unless the hands find something. */
function doomed(b: Body): boolean {
  const drop = Math.max(...[0, -0.4].map((back) => b.world.raycast(mad(b.p, b.facing, back), v3(0, -1, 0), 20)?.dist ?? Infinity)) - BODY.stand;
  return drop > 0.8 && Math.min(0, b.v.y) ** 2 + 2 * G * drop > FALL.legs ** 2;
}

function grabLedge(b: Body, asked: boolean): ModeRun | null {
  const dirs = b.wishSpeed > 0 ? [b.wish, b.facing] : [b.facing];
  // Feet that are about to land do not need hands. A sill in the wall is no landing.
  const below = (ahead: number): boolean => b.world.raycast(mad(b.p, b.facing, ahead), v3(0, -1, 0), 1.45) !== null;
  if (b.v.y > -5 && b.world.raycast(b.p, v3(0, -1, 0), 1.35) && below(-0.4)) return null;
  for (const dir of dirs) {
    const l = ledgeInFront(b.world, b.p, dir, 0.95, b.p.y + 0.35, b.p.y + BODY.reach);
    // Hands go to something that leads on, or to anything at all when it saves the runner.
    if (!l || ((!asked || l.headroom < 1.05) && !doomed(b))) continue;
    const run = catchNow(b, l);
    if (run) return run;
  }
  return ontoTop(b);
}

/** The feet are about to strike below a top that is no higher than the chest, over a deep fall: hands on it, and over it in one. */
function ontoTop(b: Body): ModeRun | null {
  if (b.wishSpeed === 0) return null;
  const l = ledgeInFront(b.world, b.p, b.wish, 0.6, b.p.y - BODY.stand + 0.1, b.p.y + 0.35);
  if (!l || !doomed(b)) return null;
  // What the feet still clear needs no hands.
  const into = -dot(b.v, l.out);
  const left = into > 0.5 ? Math.max(0, dot(sub(b.p, l.point), l.out) - BODY.radius) / into : 0;
  if (b.p.y - BODY.stand + b.v.y * left - (G / 2) * left * left > l.point.y - 0.05) return null;
  const over = overLedge(b, { p: b.p, v: b.v }, 0, l, v3(b.force.x, b.force.y - G, b.force.z));
  if (!over) return null;
  b.takeJump();
  return new Follow(b, { verb: 'mantle', ...over, quality: 1, error: 0, yaw: yawOf(mul(l.out, -1)) });
}

/** A jump press in the air next to a wall: run along it or kick off it. */
function meetWall(b: Body, f: Flight): ModeRun | null {
  const v = b.speed;
  const right = yawRight(yawOf(b.heading));
  for (const dir of [b.heading, b.intent, right, mul(right, -1)]) {
    const wall = b.world.raycast({ ...b.p, y: b.p.y - 0.3 }, dir, 0.85);
    if (!wall || Math.abs(wall.face.y) > 0.35) continue;
    const out = norm(v3(wall.face.x, 0, wall.face.z));
    const into = -dot(b.v, out);
    const along = Math.sqrt(Math.max(0, v * v - into * into));
    const wantsAlong = dot(b.intent, out) < 0.3;
    if (along > 3 && into > 0.4 && wantsAlong && b.v.y > -2.5) {
      b.takeJump();
      return new WallRun(b, out, f.foot, wall.dist);
    }
    if (b.v.y > -6) return act.kickOff(b, out, other(f.foot));
  }
  return null;
}

export const gripOf = (surface: number): number => surfaceProps(surface).grip;
