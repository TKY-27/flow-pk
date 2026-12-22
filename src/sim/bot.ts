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

const LOOK = 1.5;
const THINK = 0.3;
const TURNS = [0, 0.4, -0.4, 1.1, -1.1];
const MOVES: readonly Omit<Plan, 'turn'>[] = [
  { sprint: true, jump: null, crouch: null },
  { sprint: true, jump: [0, 0.6], crouch: null },
  { sprint: false, jump: [0.1, 1.5], crouch: null },
  { sprint: true, jump: null, crouch: [0.1, 0.9] },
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
  /** A step aside, to get a run-up or a way round when the straight line does not work. */
  private detour: { at: V3; left: number } | null = null;

  constructor(
    private readonly world: CollisionWorld,
    seed: number,
    /** Half extent of the square in which it picks its own goals when none is set. */
    private readonly roam = 26,
  ) {
    this.rng = new Rng(seed);
  }

  frame(player: Player): InputFrame {
    if (!this.started) {
      this.started = true;
      this.yaw = player.snapshot().yaw;
    }
    const at = player.position;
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
      this.detour = { at: { x: at.x + Math.sin(turn) * far, y: at.y, z: at.z + Math.cos(turn) * far }, left: 2.8 };
      this.t = Infinity;
    }
    if (this.t >= THINK) this.think(player);
    const input = this.press(this.plan, this.t, at, this.yaw);
    this.yaw = input.yaw;
    this.t += DT;
    return input;
  }

  private think(player: Player): void {
    const ideas: Plan[] = [{ ...this.plan, jump: shift(this.plan.jump, this.t), crouch: shift(this.plan.crouch, this.t) }];
    for (const turn of TURNS) for (const move of MOVES) ideas.push({ turn, ...move });
    let best = -Infinity;
    for (const [i, idea] of ideas.entries()) {
      const value = this.imagine(player, idea) + (i === 0 ? 0.25 : 0);
      if (value > best) {
        best = value;
        this.plan = idea;
      }
    }
    this.t = 0;
  }

  private get heading(): V3 {
    return this.detour?.at ?? (this.goal as V3);
  }

  private imagine(player: Player, plan: Plan): number {
    const twin = player.clone();
    const goal = this.heading;
    let yaw = this.yaw;
    const start = dist(player.position, goal);
    let pain = 0;
    for (let i = 0; i < LOOK / DT; i++) {
      const input = this.press(plan, i * DT, twin.position, yaw);
      yaw = input.yaw;
      twin.step(input);
      for (const e of twin.drain()) {
        if (e.type === 'landing') pain += e.result === 'fatal' ? 60 : e.result === 'hard' ? 9 : 0;
        else if (e.type === 'stumble') pain += 1.2 * e.severity;
      }
    }
    const end = twin.snapshot();
    // Being on the way down to somewhere deep is worse than it looks from the height reached so far.
    const doom = end.mode === 'air' && end.altitude > 4 ? 6 + end.altitude : 0;
    const depth = Math.max(0, goal.y - 3 - end.com.y) * 0.8;
    return start - dist(end.com, goal) + 0.12 * Math.hypot(end.velocity.x, end.velocity.z) - pain - doom - depth;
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
