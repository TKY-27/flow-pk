import * as M from '../../core/exact';
import { ASSIST, DT, NO_INPUT, type Assist, type InputFrame } from '../contract';
import type { Player } from '../player';
import { ability, BODY, FALL, G, RUN } from '../tuning';
import { clamp, clamp01, distH, dot, lenH, lerp, mad, norm, sub, v3, wrapAngle, yawOf, type V3 } from '../vec';
import type { LinkKind } from './links';

/** One stage of a way: walk to `at`, or cross a link that leaves at `off` and lands at `at`. */
export interface Stage {
  at: V3;
  /** Hardly wider than a foot on some side: arrive here slowly and stop before anything else. */
  narrow?: boolean;
  /** The way here passes close to a rim: no sprinting. */
  tight?: boolean;
  /** An edge is within a metre and a half: arrive with speed that can still be turned. */
  rim?: boolean;
  /** `out`: metres of ground beyond the landing in the direction of the jump. */
  cross: { kind: LinkKind; off: V3; gap: number; rise: number; index: number; out?: number } | null;
}

/** How somebody moves. The body and its physics are the runner's; strength and pace differ. */
export interface Fitness {
  /** Pace on open ground, m/s. */
  pace: number;
  /** Movement health of the body: strength, grip, steadiness. */
  condition: number;
}
/** Indexed by `Mover`: runner, interceptor, warden. */
export const FITNESS: readonly [Fitness, Fitness, Fitness] = [
  { pace: 7.9, condition: 1 },
  { pace: 7.2, condition: 0.9 },
  { pace: 4.9, condition: 0.5 },
];

/** Feet of a body that hangs by its hands, below the edge. */
const HANGS = 1.95;
/** Longest gap for a leap from a standstill to a landing `rise` higher or lower. */
export const leapReach = (rise: number): number => (rise > 0.4 ? 0 : 0.45 + 2.9 * airTime(rise, 3.2));

const FREE: Assist = { ...ASSIST.light, edges: false, auto: false };
const SAFE: Assist = { ...ASSIST.light, edges: true, auto: false };

/** Small mistakes of one crossing. Zero is what the verified link was tested with. */
export interface Slip {
  /** Metres by which the press for a take-off comes late (positive) or early. */
  late: number;
  /** Heading error, radians. */
  aim: number;
}
export const NO_SLIP: Slip = { late: 0, aim: 0 };

/** Seconds in the air on the way to a landing `rise` higher or lower. */
const airTime = (rise: number, up = 3.05): number => (up + Math.sqrt(Math.max(0, up * up - 2 * G * Math.min(rise, 0.45)))) / G;

/** Slowest run that still carries a body over a gap, feet first or hands first. */
export const neededSpeed = (gap: number, rise: number): number => (rise > 0.45 ? Math.max(0, gap - 0.3) / airTime(rise - 1.3) : Math.max(0, gap - 0.55) / airTime(rise));

/**
 * How fast each stage may be reached so that every corner after it can still be taken. Worked out from the end
 * backwards, as a driver reads a road.
 */
function profile(stages: readonly Stage[], from: V3 | null): number[] {
  const out = new Array<number>(stages.length).fill(0);
  for (let i = stages.length - 1; i >= 0; i--) {
    const s = stages[i] as Stage;
    const next = stages[i + 1];
    if (s.narrow) {
      out[i] = 0.5;
      continue;
    }
    if (!next) {
      out[i] = 0.8;
      continue;
    }
    const before = i > 0 ? (stages[i - 1] as Stage).at : from;
    const aim = next.cross ? next.cross.off : next.at;
    const out2 = v3(aim.x - s.at.x, 0, aim.z - s.at.z);
    const into = before ? norm(v3(s.at.x - before.x, 0, s.at.z - before.z)) : norm(out2);
    const straight = lenH(out2) < 0.3 ? 1 : dot(into, norm(out2));
    let corner = straight > 0.97 ? 9 : 1.7 + 4.4 * Math.max(0, straight) ** 2;
    if (straight <= 0.97 && (s.rim || next.cross)) corner = Math.min(corner, next.cross && next.cross.gap > 1 ? 1.5 : 2.3);
    // A step down is no leap: there has to be time left to brake for it.
    if (next.cross && next.cross.rise < -0.42 && next.cross.gap < 0.8) corner = Math.min(corner, Math.sqrt(1.5 ** 2 + 2 * 4 * distH(s.at, next.cross.off)));
    out[i] = next.cross ? corner : Math.min(corner, Math.sqrt((out[i + 1] as number) ** 2 + 2 * 4.2 * distH(s.at, next.at)));
  }
  return out;
}

/** Turns a way into the inputs of a person who runs it. Knows only the way and its own body. */
export class Driver {
  /** Stage being worked on. */
  index = 0;
  state: 'going' | 'arrived' | 'lost' = 'arrived';
  crossing = false;
  slip: Slip = NO_SLIP;
  /** Why the last way was given up, for tools. */
  why = '';
  private stages: Stage[] = [];
  /** Speed with which each stage may be reached. */
  private arrive: number[] = [];
  /** The jump is on. Before that the crossing can still be refused. */
  private committed = false;
  private t = 0;
  private flown = false;
  private stuck = 0;
  private balk = 0;
  /** Seconds off the ground during what should have been a walk. */
  private astray = 0;
  /** Getting onto the line of a run-up. */
  private lining = false;
  /** Seconds left of stepping back from whatever the body is caught on. */
  private shuffle = 0;
  /** Seconds without getting on in a walk. Below zero: getting past the place, with small steps. */
  private held = 0;
  /** Just across: the body still heeds the rim it landed at. */
  private fresh = false;
  /** Seconds spent on the present attempt to get down from a rim, and attempts made. */
  private eased = 0;
  private tries = 0;
  /** No room to run up: this gap is jumped from a standstill. */
  private leap = false;
  private shuffles = 0;
  /** Seconds of hanging without a plan. */
  private hung = 0;
  /** Stuck in front of a gap and not of a wall. */
  private rimmed = false;
  private mark: V3 = v3();
  private pulse = 0;
  private yaw = 0;

  /** Takes a new way. `from` is where the body stands, for judging the first corner. */
  follow(stages: Stage[], from: V3 | null = null): void {
    this.stages = stages;
    this.arrive = profile(stages, from);
    this.committed = false;
    this.lining = false;
    this.leap = false;
    this.eased = this.tries = 0;
    this.astray = 0;
    this.index = 0;
    this.state = stages.length > 0 ? 'going' : 'arrived';
    this.crossing = false;
    this.flown = false;
    this.t = 0;
    this.stuck = 0;
  }
  /** Busy getting free: no new way until that is done. */
  get caught(): boolean {
    return this.shuffle > 0;
  }
  get way(): readonly Stage[] {
    return this.stages;
  }
  get stage(): Stage | null {
    return this.state === 'going' ? (this.stages[this.index] ?? null) : null;
  }
  /** The far side of the crossing just made. */
  get crossed(): V3 | null {
    const last = this.stages[this.index - 1];
    return last?.cross ? last.at : null;
  }
  get next(): Stage | null {
    return this.state === 'going' ? (this.stages[this.index + 1] ?? null) : null;
  }

  /** Stand still, optionally turning to look at something. */
  rest(player: Player, look: V3 | null, turnRate = 5): InputFrame {
    if (look) this.turn(yawOf(sub(look, player.position)), turnRate);
    player.assist = SAFE;
    const input = { ...NO_INPUT, yaw: this.yaw };
    if (player.mode === 'hang') {
      // Up, and if that does not go, along, and in the end down.
      this.hung += DT;
      if (this.hung < 2) return { ...input, moveY: 1, jump: this.tap() };
      if (this.hung < 5) return { ...input, moveX: this.shuffles % 2 ? 1 : -1, jump: this.hung > 4.5 && this.tap(), moveY: this.hung > 4 ? 1 : 0 };
      return { ...input, crouch: this.tap() };
    }
    // A failed pull-up is still the same wall.
    if (player.mode === 'ground') this.hung = 0;
    if (player.mode === 'cable' || player.mode === 'swing') return { ...input, crouch: this.tap() };
    if (player.mode === 'ladder') return { ...input, moveY: 1 };
    if (this.shuffle > 0) {
      this.shuffle -= DT;
      if (this.shuffle <= 0) this.shuffles++;
      // First over whatever is in the way, towards where the way goes. Then steps to the side, and never a jump into the unknown.
      const side = [0, 2.6, -2.2, 0, 1.4, -1.4][this.shuffles % 6] as number;
      return { ...input, moveX: M.sin(side) * 0.6, moveY: M.cos(side) * (side === 0 ? 1 : 0.6), jump: side === 0 && !this.rimmed && this.shuffle < 0.4 && this.shuffle > 0.3 };
    }
    return player.mode === 'ground' && lenH(player.velocity) > 1.2 ? this.brake(player) : input;
  }

  private lose(why: string): void {
    this.state = 'lost';
    this.why = why;
  }

  private turn(to: number, rate: number): void {
    const d = wrapAngle(to - this.yaw);
    this.yaw = wrapAngle(this.yaw + clamp(d * 14 * DT, -rate * DT, rate * DT));
  }
  face(yaw: number): void {
    this.yaw = yaw;
  }
  private tap(): boolean {
    this.pulse = (this.pulse + 1) % 24;
    return this.pulse < 8;
  }

  /** Seconds stopped on the far side of a gap. */
  private halt = 0;
  /** The input for this tick at up to `pace` m/s. */
  frame(player: Player, pace: number): InputFrame {
    const input = this.drive(player, pace);
    if (this.state !== 'going') this.crossing = false;
    return input;
  }

  private drive(player: Player, pace: number): InputFrame {
    const p = player.position;
    if (this.state !== 'going') return this.rest(player, null);
    this.t += DT;
    // Somebody who does not get anywhere for a while has to think again.
    if (distH(p, this.mark) > 0.4 || Math.abs(p.y - this.mark.y) > 0.4) {
      this.mark = { ...p };
      this.stuck = 0;
    } else this.stuck += DT;
    if (this.stuck > 1.6) {
      const cross = this.stages[this.index]?.cross;
      this.rimmed = cross !== undefined && cross !== null && cross.gap > 0.8;
      this.lose('stuck');
      this.shuffle = 0.55;
    }

    // Landed somewhere else than the way says: whatever comes next was planned for another roof. A stair goes down on the way.
    if (!this.stages[this.index]?.cross) {
      if (player.mode === 'air' || player.mode === 'path' || player.mode === 'hang') this.astray += DT;
      else if (this.astray > 0.2 && Math.abs(p.y - BODY.stand - (this.stages[this.index] as Stage).at.y) > 0.9 + 0.7 * distH(p, (this.stages[this.index] as Stage).at)) {
        this.astray = 0;
        this.lose('off the way');
        return this.rest(player, null);
      } else this.astray = 0;
    }

    // Walk on to the next stage while the present one is behind.
    for (let guard = 0; guard < 4; guard++) {
      const s = this.stages[this.index] as Stage;
      if (s.cross) break;
      const speed = lenH(player.velocity);
      const last = this.index === this.stages.length - 1;
      const cross = this.stages[this.index + 1]?.cross;
      const exact = last || (cross && (cross.gap > 1 || cross.rise > 1));
      const reach = exact ? 0.35 + speed * 0.06 : s.tight ? clamp(0.2 + speed * 0.06, 0.25, 0.5) : clamp(0.3 + speed * 0.09, 0.4, 0.95);
      const before = this.stages[this.index - 1];
      const passed = before !== undefined && !exact && dot(sub(p, s.at), norm(v3(s.at.x - before.at.x, 0, s.at.z - before.at.z))) > 0 && distH(p, s.at) < 1.2;
      if (s.narrow ? distH(p, s.at) > 0.3 || speed > 0.8 : distH(p, s.at) > reach && !passed) break;
      if (!this.advance()) return this.rest(player, null);
    }
    const stage = this.stages[this.index] as Stage;
    // A stair is a door to walk up to. Whoever owns the body takes it from there.
    if (stage.cross?.kind === 'stair') {
      this.t = 0;
      return this.walk(player, { at: stage.cross.off, cross: null, narrow: true }, pace);
    }
    return stage.cross ? this.over(player, stage, stage.cross, pace) : this.walk(player, stage, pace);
  }

  private advance(): boolean {
    this.index++;
    this.t = 0;
    this.stuck = 0;
    this.flown = false;
    this.crossing = false;
    this.committed = false;
    this.lining = false;
    this.leap = false;
    this.balk = this.eased = this.tries = this.halt = 0;
    this.fresh = true;
    if (this.index < this.stages.length) return true;
    this.state = 'arrived';
    return false;
  }

  private walk(player: Player, stage: Stage, pace: number): InputFrame {
    const p = player.position;
    const to = v3(stage.at.x - p.x, 0, stage.at.z - p.z);
    const far = lenH(to);
    const v = lenH(player.velocity);
    // Slow down in time for this corner and those behind it.
    const exit = stage === this.stages[this.index] ? Math.min(pace, this.arrive[this.index] ?? 0) : 0.4;
    const limit = Math.sqrt(exit * exit + 2 * 4.5 * Math.max(0, far - 0.3));
    // Down a steep stair at a walk: whoever runs flies over the landing and steps onto its railing.
    let want = Math.min(pace, stage.tight ? (stage.at.y < p.y - BODY.stand - 0.8 ? 1.9 : 3.2) : pace, Math.max(stage.narrow ? 0.5 : 1.2, limit));
    // Turning on the spot beats running in a circle.
    const yaw = yawOf(to);
    const same = v > 1.5 ? dot(norm(v3(player.velocity.x, 0, player.velocity.z)), norm(to)) : 1;
    // Speed in the wrong direction is what carries people over edges: lose it first, on careful feet.
    if (same < 0.8 && v > 2.5) want = Math.min(want, 1.6);
    else want *= clamp(0.58 + 0.65 * same, 0.3, 1);
    this.turn(yaw, 9);
    const off = wrapAngle(yaw - this.yaw);
    player.assist = SAFE;
    // The hands have taken hold of a rail in passing, and this way needs none: let go.
    if (player.mode === 'swing' || player.mode === 'cable') return { ...NO_INPUT, yaw: this.yaw, crouch: this.tap() };
    // The same for an edge, unless the way goes on above it. If that takes too long, something up there is in the way.
    if (player.mode === 'hang') return stage.at.y > p.y - 0.5 && this.astray < 1.5 ? { ...NO_INPUT, yaw: this.yaw, moveY: 1, jump: this.tap() } : { ...NO_INPUT, yaw: this.yaw, crouch: this.tap() };
    // Held up at a rim that the way only runs along: let go of the stick, which says that it has been seen, then on with small steps.
    if (this.fresh && player.mode === 'ground') {
      this.fresh = false;
      return { ...NO_INPUT, yaw: this.yaw };
    }
    this.held = v < Math.min(0.9, 0.6 * want) && want > 0.6 && Math.abs(off) < 0.5 ? this.held + DT : Math.min(0, this.held + DT);
    if (this.held > 0.35) {
      this.held = -1;
      return { ...NO_INPUT, yaw: this.yaw };
    }
    if (this.held < 0) {
      player.assist = FREE;
      want = Math.min(want, 1.4);
    }
    // Move along the way while the eyes still turn.
    return this.go(want * (Math.abs(off) > 1.2 ? 0.5 : 1), player, off);
  }

  /** Stick input for a speed: the inverse of `Body.listen`. `side` is the direction relative to the view, left positive. */
  private go(speed: number, player: Player, side = 0): InputFrame {
    const u = speed / ability(player.condition).speed;
    const sprint = u > RUN.run && Math.abs(side) < 1;
    const cap = sprint ? RUN.sprint : RUN.run;
    const size = u <= RUN.walk ? (0.5 * u) / RUN.walk : 0.5 + 0.5 * clamp01((u - RUN.walk) / (cap - RUN.walk));
    return { ...NO_INPUT, yaw: this.yaw, moveX: -M.sin(side) * size, moveY: M.cos(side) * size, sprint };
  }

  /** Full stick against the way the body moves. */
  private brake(player: Player): InputFrame {
    const v = player.velocity;
    const side = wrapAngle(yawOf(v3(-v.x, 0, -v.z)) - this.yaw);
    const size = clamp01(lenH(v) / 2);
    return { ...NO_INPUT, yaw: this.yaw, moveX: -M.sin(side) * size, moveY: M.cos(side) * size };
  }

  private over(player: Player, stage: Stage, link: NonNullable<Stage['cross']>, pace: number): InputFrame {
    const p = player.position;
    const v = player.velocity;
    const dir = norm(v3(stage.at.x - link.off.x, 0, stage.at.z - link.off.z));
    const along = dot(sub(p, link.off), dir);
    const mode = player.mode;
    this.crossing = true;
    player.assist = FREE;
    if (mode !== 'ground' && mode !== 'slide' && along > -1.5) this.flown = true;

    const feet = p.y - BODY.stand;
    const beyond = distH(p, stage.at);
    // From cell to cell, parapets and all. `link.gap` is what has to be flown over.
    const span = Math.max(0, distH(link.off, stage.at) - 0.5);
    // A step of half a metre is only behind somebody who stands on it.
    const step = Math.abs(link.rise);
    // Behind a gap there may be a ledge just under the roof, and nobody has arrived there.
    const level = span < 0.8 ? (step > 0.4 && step < 0.9 ? step * 0.5 : 0.6) : 0.3 + 0.2 * beyond;
    if (mode === 'ground' && Math.abs(feet - stage.at.y) < level && (beyond < 0.9 || (along > span + 0.2 && beyond < (this.flown ? 9 : 3)))) {
      if (stage.narrow && lenH(v) > 0.6) {
        // The top is as wide as a foot is long: stop on it, not behind it.
        player.assist = SAFE;
        return this.brake(player);
      }
      this.advance();
      return this.state === 'going' ? this.drive(player, pace) : this.rest(player, null);
    }
    if (link.kind === 'drop' || (span < 0.8 && link.rise < -0.42)) return this.down(player, stage, link, dir, along, pace);
    // Over nothing, and too far for a stride.
    const open = link.gap > 1.2 && link.kind !== 'vault';
    // Without the metres for a run-up a short gap is still one good leap.
    const reached = Math.sqrt(Math.max(0, dot(v, dir)) ** 2 + 2 * 4 * Math.max(0, -along - 0.4));
    if (this.t <= DT * 1.5) this.leap = open && link.gap <= leapReach(link.rise) - 0.3 && reached < neededSpeed(link.gap, link.rise);
    // Up on a parapet at the rim, with the gap still ahead: from there it is a leap as well.
    if (mode === 'ground' && (!this.leap || this.flown) && feet - link.off.y > 0.35 && along > 0.1 && along < span && lenH(v) < 1.2) {
      // Too far for that: back down and another run-up, not hops on the spot.
      if (open && link.gap - 0.4 > leapReach(stage.at.y - feet)) {
        this.lose('up on the parapet');
        player.assist = SAFE;
        return this.brake(player);
      }
      this.leap = true;
      this.committed = this.flown = false;
      this.eased = 0;
    }
    if (this.leap && mode === 'ground' && !this.flown) return this.leapOff(player, stage, link, dir, pace);
    // At the rim without speed: the moment for it has gone. Better to step back and think.
    this.balk = mode === 'ground' && along > -0.9 && lenH(v) < 0.8 && link.kind !== 'ladder' ? this.balk + DT : 0;
    if (this.balk > 0.55) {
      this.lose('stopped at the rim');
      player.assist = SAFE;
      return this.brake(player);
    }
    // Beside the line of the run-up: get onto it first. A jump at a slant ends in the street.
    const off = sub(p, mad(link.off, dir, along));
    const aside = Math.hypot(off.x, off.z);
    const speed = lenH(v);
    const rate = Math.max(0, dot(v, dir));
    // Within the last stride the body picks the foot by itself. A press before that is a hop on this side.
    const press = -(0.4 + speed * 0.3) + this.slip.late;
    if (mode === 'ground' && !this.flown && !this.committed) {
      // A short run-up leaves no time to get onto the line on the way: half a metre beside it is two metres over there.
      if (aside > (this.lining ? 0.2 : open && along > -4.2 ? 0.45 : 0.6) && -along - 0.5 - (speed * speed) / 9 > 0.4 && this.t < 5) {
        this.lining = true;
        this.balk = 0;
        return this.walk(player, { at: mad(link.off, dir, Math.min(along - 0.4, -Math.min(1.2 + span, 4))), cross: null, tight: true, narrow: true }, pace);
      }
      this.lining = false;
      // Plant and turn before running up: speed to the side is still there at the rim.
      const drift = Math.hypot(v.x - dir.x * dot(v, dir), v.z - dir.z * dot(v, dir));
      if (drift > 0.9 && (along < press - 0.3 || !open)) {
        this.turn(yawOf(dir), 9);
        player.assist = SAFE;
        return this.brake(player);
      }
      if (along > press) {
        // The last moment to say no. Speed at the rim against what the gap asks for, and the line against the plan.
        const atRim = Math.sqrt(rate ** 2 + 2 * 4 * Math.max(0, -along - 0.4));
        if (open && (aside > 1.1 || drift > 2.2 || atRim < 0.8 * neededSpeed(link.gap, link.rise))) {
          this.lose(aside > 1.1 ? 'beside the line' : drift > 2.2 ? 'at a slant' : 'too slow');
          player.assist = SAFE;
          return this.brake(player);
        }
        this.committed = true;
      }
    }
    // Whoever is still fast on top of the parapet goes over the edge either way, and then better with a leap.
    // Stopped on the rim by a parapet, or past the place with the feet at another height: the way is not this way any more.
    // Jumping from there, out of a standstill, is how people end up in the street.
    // A wall that is climbed takes the speed away, and that is no failure.
    const short = open && link.rise < 1.8 && this.committed && along > -1.8 && along < span * 0.5 && speed < Math.min(2.6, 0.75 * neededSpeed(link.gap, link.rise));
    const past = this.flown && along > span + 0.7 && span < 0.8 && Math.abs(v.y) < 0.6 && feet < stage.at.y - level;
    if (mode === 'ground' && (short || past)) {
      this.lose(short ? 'jumped short' : 'went past');
      this.shuffle = 0;
      player.assist = SAFE;
      return this.brake(player);
    }
    // The ground over there may slope.
    const below = this.flown && feet < Math.min(link.off.y, stage.at.y) - 0.9 - 0.25 * beyond;
    if ((mode === 'ground' && below) || this.t > (link.kind === 'ladder' ? 14 + Math.max(0, link.rise) : 7)) this.lose(below ? 'fell below' : 'took too long');

    // Hold the line of the run-up until the edge, then look at the landing.
    const lead = along < -0.5 ? mad(link.off, dir, Math.min(0, along + 2.5)) : stage.at;
    this.turn(yawOf(v3(lead.x - p.x, 0, lead.z - p.z)) + (along < 0 ? this.slip.aim : 0), 9);
    const long = link.gap > 2 || link.rise > 1.4;
    const want = link.kind === 'ladder' ? Math.min(pace, 2.2) : long ? pace : Math.min(pace, 4.6 + link.gap);
    // No faster than the landing has room for, and never slower than the gap allows.
    // Out of a height comes a roll, and it goes on for another second.
    const room = link.out ?? 12;
    const slow = neededSpeed(link.gap, link.rise);
    const deep = -link.rise + 0.5 > this.legs(player) ** 2 / (2 * G);
    // It has to begin behind the parapet over there, not on it.
    const roomy = deep ? Math.max((span * 1.05) / airTime(link.rise) + 0.3, (span + room * 0.7) / (airTime(link.rise) + 1)) : Math.max(slow * 1.2 + 0.6, Math.sqrt(2 * 4 * room) + (open && room < 3 ? 0 : 1));
    // Onto a wall top with a drop behind it nobody runs: walk up, then step up from close by.
    const perch = stage.narrow && span < 0.8 && link.rise > 0 && link.rise < 1.4;
    const input = this.go(Math.min(want, roomy, perch ? 2.0 : Infinity), player);

    if (mode === 'hang') return { ...input, moveY: 1, sprint: false, jump: this.tap() };
    // A ladder taken in passing is left again, on the side where the way goes on.
    if (mode === 'ladder') return { ...input, moveY: link.kind === 'ladder' || stage.at.y > feet ? 1 : -1, pitch: link.kind === 'ladder' ? 0.7 : 0 };
    if (mode === 'swing' || mode === 'cable') return { ...input, jump: this.tap() };
    if (mode === 'air' && this.rolls(player, stage.at.y)) return { ...input, crouch: true };
    // Stopped at its foot beside the rungs: a press takes hold of them.
    if (link.kind === 'ladder') return { ...input, jump: mode === 'ground' && !this.flown && along > -0.7 && speed < 0.5 && this.tap() };
    // Across. Whatever is still to be corrected is walked. A parapet in front of a ledge takes one press; the next would kick off it, back into the gap.
    if (mode === 'ground' && this.flown && span > 0.8 && along > span * 0.6) {
      this.halt = speed < 0.4 ? this.halt + DT : 0;
      return { ...this.go(2, player), jump: this.halt > 0.2 && this.halt % 1.5 < 0.3 };
    }
    // Letting go of the stick in flight asks for a landing on the spot.
    if ((stage.narrow || (link.out ?? 12) < 2.5) && mode === 'air' && beyond < 2.4) return { ...input, moveX: 0, moveY: 0, sprint: false };
    // From a standstill a held button is not a wish to jump: press again.
    if (perch) return along > -0.4 ? { ...input, sprint: false, jump: this.committed && (!this.flown || feet < stage.at.y - 0.35) && this.tap() } : input;
    // A press that has not become a jump by the time the rim is there is pressed again, as anybody would.
    const spent = mode === 'ground' && this.committed && link.gap > 1.2 && along > -0.9;
    // In stride on the parapet there is one short step to press in, and the button is still down from the first press.
    const again = spent ? (this.flown && speed > 3 ? Math.round(this.t / DT) % 2 === 0 : this.tap()) : speed > 1.5 || mode !== 'ground' || this.tap();
    const aimed = mode !== 'ground' || Math.abs(wrapAngle(yawOf(v3(stage.at.x - p.x, 0, stage.at.z - p.z)) - this.yaw)) < 0.5;
    // Once over a wall or a step, another press only leads off the other side.
    return { ...input, jump: again && aimed && this.committed && !(span < 0.8 && (along > span + 0.4 || (mode === 'air' && v.y < 0))) };
  }
  /** Impact the legs take without harm. */
  private legs(player: Player): number {
    return FALL.legs * lerp(0.8, 1, player.condition);
  }

  /** The moment for the crouch that turns a hard landing at height `floor` into a roll. Held any longer it would end in a slide. */
  private rolls(player: Player, floor: number): boolean {
    const left = player.position.y - BODY.stand - floor;
    const { y } = player.velocity;
    return y < -3 && left < 1.4 && Math.sqrt(y * y + 2 * G * Math.max(0, left)) > this.legs(player) * 0.93;
  }

  /** Stands on the rim, looks across and jumps with both feet. */
  private leapOff(player: Player, stage: Stage, link: NonNullable<Stage['cross']>, dir: V3, pace: number): InputFrame {
    const p = player.position;
    player.assist = SAFE;
    if (distH(p, link.off) > 0.3 && !this.committed && p.y - BODY.stand - link.off.y < 0.35) return this.walk(player, { at: link.off, cross: null, narrow: true }, pace);
    this.turn(yawOf(v3(stage.at.x - p.x, 0, stage.at.z - p.z)), 9);
    if (!this.committed && (lenH(player.velocity) > 0.5 || Math.abs(wrapAngle(yawOf(dir) - this.yaw)) > 0.2)) return this.rest(player, null);
    this.committed = true;
    player.assist = FREE;
    this.eased += DT;
    // A button still down from the way up is no press.
    if (this.eased > 1.2) this.lose('no leap');
    return { ...this.go(link.gap > 1.6 ? 9 : 3.5, player), jump: this.eased > 0.06 && this.eased < 0.3 };
  }

  /**
   * Down from a rim, or from a parapet that stands on it. A height for the legs is stepped off, at a pace that ends on the
   * ground there is. A greater one is taken with a roll where that has room, and else by the hands: over the edge, hang, let go.
   */
  private down(player: Player, stage: Stage, link: NonNullable<Stage['cross']>, dir: V3, along: number, pace: number): InputFrame {
    const p = player.position;
    const { mode } = player;
    const speed = lenH(player.velocity);
    const depth = Math.max(0.3, -link.rise);
    const room = link.out ?? 12;
    const soft = this.legs(player) ** 2 / (2 * G) - 0.15;
    const rolling = depth > soft && room >= 8;
    const hands = depth > soft && !rolling && depth - HANGS < soft;
    this.turn(yawOf(dir), 9);
    const still = { ...NO_INPUT, yaw: this.yaw };
    if (mode === 'hang') return { ...still, crouch: this.tap() };
    if (mode === 'ladder') return { ...still, moveY: -1 };
    // On another footing the attempt starts from the beginning.
    if (mode !== 'ground') this.eased = 0;
    if (mode === 'path') return still;
    if (mode !== 'ground') {
      if (this.rolls(player, stage.at.y)) return { ...this.go(3, player), crouch: true };
      return room < 2.5 && along > 0.2 ? still : this.go(rolling ? 4 : 2, player);
    }
    if (this.flown && p.y - BODY.stand < stage.at.y - 0.9 - 0.25 * distH(p, stage.at)) this.lose('fell below');
    else if (this.t > 9 || this.tries > 3) this.lose('no way down');
    // Down, and only the knees still have to straighten.
    if (this.flown && p.y - BODY.stand < link.off.y - depth * 0.6) return distH(p, stage.at) > 0.8 ? this.walk(player, { at: stage.at, cross: null, narrow: true }, pace) : still;
    // Up on a parapet it starts again from there.
    const high = p.y - BODY.stand - link.off.y > 0.35;
    if (hands && !high && along < -0.45) return this.walk(player, { at: link.off, cross: null, narrow: true }, pace);
    // Round the corner first: what lies below was only looked at along this line.
    const aside = Math.abs((p.x - link.off.x) * dir.z - (p.z - link.off.z) * dir.x);
    if (!hands && !high && !this.flown && aside > 0.6 && along < 0.1) return this.walk(player, { at: mad(link.off, dir, Math.min(along, -0.3)), cross: null, tight: true }, pace);
    // Up on something beside the way or far beyond the rim, like the side wall of a bridge: a leap from there goes past it.
    if ((high && aside > 0.6) || (along > 2.6 && p.y - BODY.stand > link.off.y - 0.5)) {
      this.lose('beside the way');
      return still;
    }
    if (hands || high || (along > -1.3 && speed < 0.4)) this.eased += DT;
    else this.eased = 0;
    // The rim may lie a step beyond the last cell: creep on as long as that goes.
    if (hands && this.eased > 0.4 && this.eased < 0.65 && speed > 0.35 && along < 1.4) this.eased -= DT;
    this.stuck = 0;
    const push = hands || high ? 1 : clamp((room * 0.55 + 0.1) / Math.sqrt((2 * depth) / G), 0.65, Math.min(pace, 3.4));
    if (this.eased === 0) return this.go(push, player);
    if (this.eased > 1.5) {
      this.eased = 0;
      this.tries++;
    }
    // A stick let go for a moment says that the rim has been seen. Then over it, and if something is in the way, up onto that first.
    if (this.eased < 0.1 || Math.abs(wrapAngle(yawOf(dir) - this.yaw)) > 0.3) return still;
    const slow = hands || (high && depth > soft);
    if (this.eased < (slow ? 0.65 : 0.3)) return { ...this.go(push, player), crouch: slow };
    // From a stand, or the leap goes over the parapet and all.
    return this.eased < (slow ? 0.9 : 0.36) ? still : { ...this.go(1.2, player), jump: this.eased < (slow ? 1.02 : 0.48) };
  }
}
