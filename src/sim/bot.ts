import * as M from '../core/exact';
import { Rng } from '../core/rng';
import type { CollisionWorld } from './collision';
import { DT, NO_INPUT, type InputFrame } from './contract';
import type { Player } from './player';
import { clamp, dist, distH, sub, v3, wrapAngle, yawOf, type V3 } from './vec';

/** One idea of what to press for the next second or two. */
interface Plan {
  /** Heading relative to the goal direction, radians. */
  turn: number;
  sprint: boolean;
  /** Seconds from now at which jump goes down and up again. */
  jump: readonly [number, number] | null;
  crouch: readonly [number, number] | null;
}

/** How well the bot executes what it decides. */
export interface Skill {
  /** Largest error in the moment of a press, seconds, and in the direction, radians. */
  late: number;
  aim: number;
}
export const SKILL: Record<'expert' | 'player' | 'novice', Skill> = {
  expert: { late: 0, aim: 0 },
  player: { late: 0.07, aim: 0.04 },
  novice: { late: 0.16, aim: 0.1 },
};

const LOOK = 1.5;
const THINK = 0.3;
const TURNS = [0, 0.4, -0.4, 1.1, -1.1];
const MOVES: readonly Omit<Plan, 'turn'>[] = [
  { sprint: true, jump: null, crouch: null },
  { sprint: true, jump: [0, 0.6], crouch: null },
  { sprint: false, jump: [0.1, 1.5], crouch: null },
  { sprint: true, jump: null, crouch: [0.1, 0.9] },
  { sprint: true, jump: [0, 0.4], crouch: [0.55, 1.5] },
];

/**
 * Plays towards a goal the way a person would have to: only by choosing inputs. It tries plans on a copy of the
 * player in the real world and follows the one that gets furthest in one piece.
 */
export class Bot {
  goal: V3 | null = null;
  /** Goals reached so far. */
  reached = 0;
  private readonly rng: Rng;
  private plan: Plan = { turn: 0, ...(MOVES[0] as Omit<Plan, 'turn'>) };
  private t = Infinity;
  private yaw = 0;
  private started = false;
  private best = Infinity;
  private since = 0;
  private total = 0;
  private slip: Skill = SKILL.expert;
  /** A step aside, to get a run-up or a way round when the straight line does not work. */
  private detour: { at: V3; left: number } | null = null;

  constructor(
    private readonly world: CollisionWorld,
    seed: number,
    /** Half extent of the square in which it picks its own goals when none is set. */
    private readonly roam = 26,
    private readonly skill: Skill = SKILL.expert,
  ) {
    this.rng = new Rng(seed);
  }

  /** A way to run instead of a single goal: points at the height of the centre of mass. */
  follow(course: readonly V3[]): void {
    this.course = course;
    this.along = [0];
    for (let i = 1; i < course.length; i++) this.along.push((this.along[i - 1] as number) + dist(course[i - 1] as V3, course[i] as V3));
    this.done = this.idle = this.gained = 0;
    this.t = Infinity;
    this.plan = { turn: 0, ...(MOVES[0] as Omit<Plan, 'turn'>) };
  }
  private course: readonly V3[] | null = null;
  private along: number[] = [];
  /** Metres of the course behind the player, and seconds without gaining any. */
  done = 0;
  idle = 0;
  private gained = 0;
  get length(): number {
    return this.along[this.along.length - 1] ?? 0;
  }

  /** How far along the course `p` is, less what it strayed from it. Looks only a little ahead, so loops do not confuse it. */
  private progress(p: V3): number {
    const c = this.course as readonly V3[];
    let best = -Infinity;
    let near = p;
    for (let i = 1; i < c.length; i++) {
      const from = this.along[i - 1] as number;
      if ((this.along[i] as number) < this.done - 4 || from > this.done + 16) continue;
      const a = c[i - 1] as V3;
      const d = sub(c[i] as V3, a);
      const length = Math.max(1e-6, dist(c[i] as V3, a));
      const k = clamp(((p.x - a.x) * d.x + (p.y - a.y) * d.y + (p.z - a.z) * d.z) / (length * length), 0, 1);
      const q = { x: a.x + d.x * k, y: a.y + d.y * k, z: a.z + d.z * k };
      const value = from + k * length - 1.2 * Math.max(0, dist(p, q) - 0.6);
      if (value > best) {
        best = value;
        near = q;
      }
    }
    // Next to it but on the other side of a wall is not there.
    return this.world.clear({ ...p, y: p.y + 0.4 }, { ...near, y: near.y + 0.4 }) ? best : best - 1.5;
  }

  /** The point of the course `s` metres from its start. */
  private point(s: number): V3 {
    const c = this.course as readonly V3[];
    let i = 1;
    while (i < c.length - 1 && (this.along[i] as number) < s) i++;
    const a = c[i - 1] ?? (c[0] as V3);
    const b = c[i] ?? a;
    const from = this.along[i - 1] ?? 0;
    const k = clamp((s - from) / Math.max(1e-6, (this.along[i] ?? 0) - from), 0, 1);
    return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k, z: a.z + (b.z - a.z) * k };
  }

  frame(player: Player): InputFrame {
    if (!this.started) {
      this.started = true;
      this.yaw = player.snapshot().yaw;
    }
    const at = player.position;
    if (this.course) {
      const now = this.progress(at);
      this.idle += DT;
      if (now > this.gained + 0.3) {
        this.gained = now;
        this.idle = 0;
      }
      this.done = Math.max(this.done, now);
      this.goal = this.point(this.done + 4.5);
      return this.play(player);
    }
    if (!this.goal || dist(at, this.goal) < 1.8 || this.total > 40) {
      if (this.goal && this.total <= 40) this.reached++;
      this.goal = this.pick(at);
      this.best = Infinity;
      this.since = 0;
      this.total = 0;
      this.detour = null;
      this.t = Infinity;
    }
    const away = dist(at, this.goal);
    if (away < this.best - 0.5) {
      this.best = away;
      this.since = 0;
    }
    this.since += DT;
    this.total += DT;
    if (this.detour) {
      this.detour.left -= DT;
      if (this.detour.left <= 0 || distH(at, this.detour.at) < 1.5) {
        this.detour = null;
        this.since = 0;
        this.t = Infinity;
      }
    } else if (this.since > 2.5) {
      const turn = this.rng.range(0, 2 * Math.PI);
      const far = this.rng.range(5, 13);
      this.detour = { at: { x: at.x + M.sin(turn) * far, y: at.y, z: at.z + M.cos(turn) * far }, left: 2.8 };
      this.t = Infinity;
    }
    return this.play(player);
  }

  private play(player: Player): InputFrame {
    const at = player.position;
    if (this.t >= THINK) {
      this.think(player);
      this.slip = { late: this.rng.range(-1, 1) * this.skill.late, aim: this.rng.range(-1, 1) * this.skill.aim };
    }
    const { late, aim } = this.slip;
    const shown = { ...this.plan, turn: this.plan.turn + aim, jump: shift(this.plan.jump, -late), crouch: shift(this.plan.crouch, -late) };
    const input = this.press(shown, this.t, at, this.yaw);
    this.yaw = input.yaw;
    this.t += DT;
    return input;
  }

  private think(player: Player): void {
    const ideas: Plan[] = [{ ...this.plan, jump: shift(this.plan.jump, this.t), crouch: shift(this.plan.crouch, this.t) }];
    for (const turn of TURNS) for (const move of MOVES) ideas.push({ turn, ...move });
    // Follow every idea half way, then only the promising ones to the end.
    const half = Math.round(LOOK / DT / 2);
    let tries = ideas.map((plan, i) => ({ plan, twin: player.clone(), yaw: this.yaw, pain: i === 0 ? -0.25 : 0, value: 0 }));
    for (const t of tries) this.imagine(t, 0, half);
    // Somebody who gets nowhere starts to try things.
    const doubt = this.course ? Math.min(3, Math.max(0, this.idle - 1)) : 0;
    for (const t of tries) t.pain += this.rng.next() * doubt;
    tries = tries.toSorted((x, y) => y.value - x.value).slice(0, 7);
    for (const t of tries) this.imagine(t, half, LOOK / DT);
    this.plan = tries.reduce((x, y) => (y.value > x.value ? y : x)).plan;
    this.t = 0;
  }

  private get heading(): V3 {
    return this.detour?.at ?? (this.goal as V3);
  }

  /** Plays an idea on its copy of the player from one tick to another and judges where that leads. */
  private imagine(idea: { plan: Plan; twin: Player; yaw: number; pain: number; value: number }, from: number, to: number): void {
    const { twin } = idea;
    for (let i = from; i < to; i++) {
      const input = this.press(idea.plan, i * DT, twin.position, idea.yaw);
      idea.yaw = input.yaw;
      twin.step(input);
      for (const e of twin.drain()) {
        if (e.type === 'landing') idea.pain += e.result === 'fatal' ? 60 : e.result === 'hard' ? 4 : 0;
        else if (e.type === 'stumble') idea.pain += 1.2 * e.severity;
      }
    }
    const end = twin.snapshot();
    // Being on the way down to somewhere deep is worse than it looks from the height reached so far.
    const doom = end.mode === 'air' && end.altitude > 4 ? 6 + end.altitude : 0;
    const pace = 0.12 * Math.hypot(end.velocity.x, end.velocity.z);
    const goal = this.heading;
    const depth = Math.max(0, goal.y - 3 - end.com.y) * 0.8;
    const gain = this.course ? this.progress(end.com) : -dist(end.com, goal) - depth;
    idea.value = gain + pace - idea.pain - doom;
  }

  private press(plan: Plan, t: number, at: V3, yaw: number): InputFrame {
    const goal = this.heading;
    const target = yawOf(sub({ ...goal, y: 0 }, { ...at, y: 0 })) + (distH(at, goal) < 2.5 ? 0 : plan.turn);
    // A hand on a mouse turns fast but not instantly.
    const turn = clamp(wrapAngle(target - yaw) * 9, -6, 6) * DT;
    const within = (range: readonly [number, number] | null): boolean => range !== null && t >= range[0] && t < range[1];
    return { ...NO_INPUT, moveY: 1, yaw: yaw + turn, pitch: -0.12, sprint: plan.sprint, jump: within(plan.jump), crouch: within(plan.crouch) };
  }

  /** A solid spot somewhere else on top of things. */
  private pick(at: V3): V3 {
    for (let i = 0; i < 60; i++) {
      const p = v3(this.rng.range(-this.roam, this.roam), 14, this.rng.range(-this.roam, this.roam));
      const hit = this.world.raycast(p, v3(0, -1, 0), 24);
      // Within the climb and drop of a few moves; higher walls are for a planner with a map.
      if (hit && hit.face.y > 0.9 && distH(p, at) > 8 && distH(p, at) < 20 && Math.abs(hit.point.y + 0.98 - at.y) < 2.6) return { ...hit.point, y: hit.point.y + 0.98 };
    }
    return { ...at };
  }
}

const shift = (range: readonly [number, number] | null, by: number): readonly [number, number] | null =>
  range === null || range[1] <= by ? null : [range[0] - by, range[1] - by];
