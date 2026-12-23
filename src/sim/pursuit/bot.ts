import * as M from '../../core/exact';
import { Rng } from '../../core/rng';
import { ASSIST, NO_INPUT, type InputFrame } from '../contract';
import { Driver, NO_SLIP, neededSpeed } from '../nav/driver';
import { RUNNER } from '../nav/links';
import { type ActionFrame, NO_ACTION } from './contract';
import { grasped } from './grasp';
import type { Hunt } from './hunt';
import type { Unit } from './unit';
import { clamp, dist, distH, dot, lenH, mad, norm, sub, v3, wrapAngle, yawDir, yawOf, type V3 } from '../vec';

/** What separates players: legs, timing, eyes, nerve. */
export interface Skill {
  name: string;
  /** Share of full pace held on open ground. */
  pace: number;
  /** Spread of take-off timing, metres, and of aim, radians. */
  timing: number;
  aim: number;
  /** Seconds of looking before a jump that needs courage. */
  pause: number;
  /** Seconds between noticing something and doing something. */
  react: number;
  /** How far the choice of way bends around people, seconds per person. */
  wary: number;
  /** Chance to answer a body in the way with a strike instead of running into it. */
  fight: number;
  /** Struggles per second when held. */
  fury: number;
  /** Health below which this player stops out of sight and lets the body recover. 0 never thinks of it. */
  heal: number;
}
export const SKILLS: Record<'novice' | 'average' | 'expert', Skill> = {
  novice: { name: 'novice', pace: 0.68, timing: 0.42, aim: 0.05, pause: 0.9, react: 0.7, wary: 2, fight: 0.2, fury: 1.6, heal: 0 },
  average: { name: 'average', pace: 0.86, timing: 0.2, aim: 0.02, pause: 0.25, react: 0.4, wary: 7, fight: 0.55, fury: 3, heal: 0.35 },
  expert: { name: 'expert', pace: 1, timing: 0.06, aim: 0.006, pause: 0, react: 0.22, wary: 14, fight: 0.9, fury: 5, heal: 0.6 },
};

const CAREFUL = { ...ASSIST.light, edges: true, auto: false };

/** Plays the hunt from what a player could see and hear. Never reads minds, only bodies. */
export class RunnerBot {
  readonly driver = new Driver();
  private readonly rng: Rng;
  private planned = -1e9;
  private judged = -1;
  private wait = 0;
  private tap = 0;
  private readonly avoid = new Map<number, number>();
  private wiggle = 0;
  private duck = 0;
  fails = 0;
  metAt = -1e9;

  constructor(
    private readonly h: Hunt,
    readonly skill: Skill,
    seed: number,
  ) {
    this.rng = new Rng(seed * 31 + 5);
  }

  /** People the player is aware of: in view, or close enough to be heard. */
  private known(): Unit[] {
    const eye = this.h.player.eye;
    return this.h.units.filter((u) => u.present && !u.out && (dist(u.com, eye) < 14 || (dist(u.com, eye) < 70 && this.h.world.clear(eye, u.com))));
  }

  /** On a ledge that no map knows, or on a balcony without a way out: by turns up to the nearest place above, and over the edge down to the next floor. */
  private stranded(): InputFrame | null {
    const { h, driver } = this;
    const p = h.player;
    if (driver.state !== 'going' && p.mode === 'ladder') return { ...NO_INPUT, yaw: p.yaw, moveY: -1 };
    if (this.fails < 3 || driver.state === 'going' || p.mode === 'path' || p.mode === 'air') return null;
    const feet = { ...p.position, y: p.position.y - 0.98 };
    if (h.tick - this.planned > 60 && p.mode === 'ground') this.plan();
    p.assist = CAREFUL;
    // A press now and then: up a wall it takes one, over its edge another. Down it is the same with crouch.
    const press = h.tick % 96 < 18;
    const c = h.tick % 1200 < 600 ? h.map.grid.near({ ...feet, y: feet.y + 2.2 }, 3, 1.8, 1.8) : -1;
    if (c >= 0) return { ...NO_INPUT, yaw: yawOf(sub(h.map.grid.at(c), p.position)), moveY: 1, jump: press };
    if (p.mode === 'hang') return { ...NO_INPUT, yaw: p.yaw, crouch: press };
    const chest = { ...feet, y: feet.y + 1.1 };
    const open = [0, 1, 2, 3, 4, 5, 6, 7].map((k) => p.yaw + (k * Math.PI) / 4).find((yaw) => {
      const out = mad(chest, yawDir(yaw), 1.4);
      return h.world.clear(chest, out) && !h.world.raycast(out, { x: 0, y: -1, z: 0 }, 3);
    });
    return open === undefined ? null : { ...NO_INPUT, yaw: open, moveY: 0.5, crouch: press };
  }

  /** Factor on the time through a place. The street belongs to people with vans. */
  shun = (c: V3): number => (c.y < this.h.streetY(c) + 4 ? 3.5 : 1);

  /** For somebody who has understood that the open street and the railway are watched: only where there is no other way, and then quickly. */
  keepToRoofs(): this {
    this.shun = (c) => {
      const ground = c.y < this.h.streetY(c) + 4 ? 'street' : this.h.groundAt(c);
      if (ground !== 'street' && ground !== 'deck') return 1;
      // Turning back halfway across is worse than either side.
      return ground === 'deck' && this.h.ground === 'deck' ? 6 : 12;
    };
    return this;
  }

  /** The place within six metres that is furthest from any rim. */
  private middle(p: V3): V3 {
    const { grid } = this.h.map;
    let best = p;
    let most = -1;
    for (let i = 0; i < 8; i++) for (let far = 0; far <= 6; far += 0.5) {
      const c = grid.near(mad(p, yawDir((i * Math.PI) / 4), far), 0.4, 0.5, 0.5);
      if (c >= 0 && grid.room[c]! - far * 0.05 > most) [most, best] = [grid.room[c]! - far * 0.05, grid.at(c)];
    }
    return best;
  }

  private plan(): void {
    const { h } = this;
    this.planned = h.tick;
    const from = h.map.locate(h.player.position, this.driver.crossed);
    const to = h.map.grid.near(h.goal.position, 3, 2, 2);
    const people = this.known().map((u) => mad(u.com, u.velocity, 0.8));
    const { grid, links } = h.map;
    const way = h.map.way(from, to, RUNNER, (i) => {
      const at = grid.at(links[i]!.from);
      const l = links[i]!;
      let cost = (this.avoid.get(i) ?? 0) + Math.max(0, l.gap - 3) * (1 - this.skill.pace) * 6;
      // People know what they cannot reach at their pace.
      if (l.gap > 1.2 && neededSpeed(l.gap, l.rise) > 6.6 * this.skill.pace) cost += 300;
      for (const p of people) {
        const d = dist(p, at);
        if (d < 14) cost += this.skill.wary * (1 - d / 14);
      }
      if (h.things.foamed(at) || h.things.foamed(grid.at(links[i]!.to))) cost += 30;
      return cost;
    }, (tile) => this.shun(h.map.centre[tile]!));
    this.judged = -1;
    if (!way || way.stages.length === 0) {
      this.fails++;
      this.avoid.clear();
      return;
    }
    // The mole is a road ten metres wide. The shortest way runs along its kerb, where nobody would sprint.
    let last = from;
    way.stages.forEach((s, i) => {
      const next = way.stages[i + 1];
      const on = next ? grid.near(next.at) : -1;
      const at = !s.cross && h.groundAt(s.at) === 'mole' ? grid.near(this.middle(s.at)) : -1;
      // Not where that would cut a corner: the way bends round what stands on the road.
      if (at >= 0 && last >= 0 && grid.straight(last, at) && (on < 0 || grid.straight(at, on))) Object.assign(s, { at: grid.at(at), tight: false, rim: false });
      last = grid.near(s.at);
    });
    this.fails = 0;
    this.driver.follow(way.stages, h.player.position);
  }

  frame(): { input: InputFrame; action: ActionFrame } {
    const { h, driver: d, skill } = this;
    const p = h.player;
    const at = p.position;
    this.tap = (this.tap + 1) % Math.max(8, Math.round(120 / skill.fury));
    const action: ActionFrame = { ...NO_ACTION };

    const holds = h.holds;
    // Being grabbed is a surprise. The hands of a good player are quicker to answer than those of a new one.
    if (holds.length > 0) {
      const awake = holds[0]!.kind !== 'grab' || holds[0]!.time > skill.react;
      const input = this.tear(holds[0]!.by);
      return awake ? { input, action: { ...action, strike: this.tap < 4 } } : { input: { ...input, moveY: 0.3, jump: false }, action };
    }

    const out = this.stranded();
    if (out) return { input: out, action };

    const every = (d.state === 'going' ? 2.2 : 0.3) * 120;
    if (!d.crossing && (d.state !== 'going' || h.tick - this.planned > every)) {
      const s = d.way[d.index];
      if (d.state === 'lost' && s?.cross) this.avoid.set(s.cross.index, (this.avoid.get(s.cross.index) ?? 0) * 3 + 25);
      if (h.tick - this.planned > 30 && p.mode === 'ground' && !d.caught) this.plan();
    }
    // Steps round people are taken with an eye on the rim.
    p.assist = CAREFUL;
    const dodge = this.dodge();
    if (dodge) return { input: dodge, action };
    const near = this.near();
    if (near && !d.crossing) {
      const answer = this.meet(near, action);
      if (answer) this.metAt = h.tick;
      if (answer) return { input: answer, action };
    }
    if (this.breathe()) return { input: d.rest(p, null), action };
    // A door or a window of courage: weaker players stop and look first.
    const cross = d.next?.cross ?? d.stage?.cross;
    const before = d.next?.cross !== undefined && d.next.cross !== null && !d.stage?.cross;
    if (cross && this.judged !== cross.index && distH(at, cross.off) < 9) {
      this.judged = cross.index;
      const g = (): number => this.rng.next() + this.rng.next() - 1;
      d.slip = skill.timing > 0 ? { late: g() * skill.timing, aim: g() * skill.aim } : NO_SLIP;
      if (cross.gap > 2 && before) this.wait = this.rng.next() * skill.pause;
    }
    if (this.wait > 0 && !d.crossing) {
      this.wait -= 1 / 120;
      return { input: d.rest(p, h.goal.position), action };
    }
    if (h.things.itemNear(at, 1.2)) action.use = this.tap < 4;
    // Pace drops when hurt people nurse themselves out of sight.
    const pace = 7.9 * skill.pace;
    return { input: d.frame(p, pace), action };
  }

  private healing = 0;
  /** Hurt, unseen and with nobody close: the best move is none. */
  private breathe(): boolean {
    const { h, skill, driver } = this;
    const { value } = h.runnerHealth;
    const watched = h.units.some((u) => u.sees || (u.able && dist(u.com, h.player.position) < 16)) || h.kestrels.some((k) => k.sees);
    if (this.healing <= 0 && value < skill.heal && !watched && !driver.crossing && h.player.mode === 'ground') this.healing = 12;
    if (watched || value > 0.85) this.healing = 0;
    this.healing -= 1 / 120;
    return this.healing > 0;
  }

  /** Floor for the next few steps that way, and not along a rim. */
  private floor(yaw: number): boolean {
    const { grid } = this.h.map;
    return [1.2, 2.4, 3.6].every((d) => {
      const q = mad(this.h.player.position, yawDir(yaw), d);
      const c = grid.near({ ...q, y: q.y - 0.98 }, 0.5);
      return c >= 0 && grid.room[c]! > 0;
    });
  }

  private laser = 0;
  private juke = 0;
  private jukeYaw = 0;
  /** A red dot that stops moving is about to become something else. Whoever sees it in time is elsewhere by then. */
  private dodge(): InputFrame | null {
    const { h, driver } = this;
    const p = h.player;
    if (this.juke > 0) {
      this.juke -= 1 / 120;
      return { ...NO_INPUT, yaw: this.jukeYaw, moveY: 1, sprint: true };
    }
    const aimed = h.units.some((u) => u.laser && u.laser.lock >= 0.45 && dist(u.laser.to, p.position) < 3);
    this.laser = aimed ? this.laser + 1 / 120 : 0;
    if (this.laser < this.skill.react + 0.35 || driver.crossing || p.mode !== 'ground' || this.skill.react > 0.5) return null;
    this.laser = 0;
    const yaw = lenH(p.velocity) > 1 ? yawOf(p.velocity) : p.yaw;
    for (const turn of [1.2, -1.2, 2.4, -2.4]) {
      if (!this.floor(yaw + turn)) continue;
      this.juke = 0.55;
      this.jukeYaw = yaw + turn;
      this.planned = -1e9;
      return null;
    }
    return null;
  }

  /** Somebody close enough to matter, in front or on the heels. */
  private near(): Unit | null {
    const { h } = this;
    const p = h.player.position;
    let best: Unit | null = null;
    let close = 5.5;
    for (const u of h.units) {
      if (!u.able && !(u.present && u.state === 'up' && !u.out)) continue;
      const d = dist(u.com, p);
      if (d < close) {
        close = d;
        best = u;
      }
    }
    return best;
  }

  private meet(u: Unit, action: ActionFrame): InputFrame | null {
    const { h, driver, skill } = this;
    const p = h.player;
    const to = v3(u.com.x - p.position.x, 0, u.com.z - p.position.z);
    const d = lenH(to);
    const dir = norm(to);
    const v = p.velocity;
    const speed = lenH(v);
    const ahead = speed > 1 ? dot(norm(v3(v.x, 0, v.z)), dir) : 0.5;
    if (this.duck > 0) {
      this.duck -= 1 / 120;
      return { ...NO_INPUT, yaw: yawOf(dir), moveY: 1, sprint: true, crouch: true };
    }
    // The dice are thrown once per meeting, not once per tick.
    const brave = ((u.id * 7919 + Math.floor(h.tick / 240)) % 97) / 97 < skill.fight;
    if (ahead > 0.75 && brave) {
      if (speed > 4.6 && d < 3.4 && d > 1.7 && p.mode === 'ground' && this.floor(yawOf(dir))) {
        this.duck = 0.5;
        return { ...NO_INPUT, yaw: yawOf(dir), moveY: 1, sprint: true, crouch: true };
      }
      if (d < 1.35) {
        action.strike = this.tap < 4;
        return { ...NO_INPUT, yaw: yawOf(dir), moveY: this.floor(yawOf(dir)) ? 1 : 0, sprint: true };
      }
    }
    if (ahead > 0.6 && d < 4 && !brave) {
      // Steps aside: past the shoulder that is nearer to the way.
      const s = driver.stage;
      const goal = s ? sub(s.at, p.position) : yawDir(p.yaw);
      const side = Math.sign(wrapAngle(yawOf(goal) - yawOf(dir))) || 1;
      for (const s of [side, -side]) {
        const yaw = yawOf(dir) + s * clamp(1.3 - d * 0.15, 0.6, 1.2);
        if (!this.floor(yaw)) continue;
        this.wiggle = s;
        return { ...NO_INPUT, yaw, moveY: 1, sprint: skill.pace > 0.8 };
      }
    }
    return null;
  }

  /** Pulls away, twists and jumps, as hard as this player can. */
  private tear(by: number): InputFrame {
    const { h } = this;
    const p = h.player;
    // Face to face with whoever has hold: step back and hit.
    const look = h.holderOf(by) ? grasped(h, h.view) : null;
    if (look) return { ...NO_INPUT, ...look, moveY: this.floor(look.yaw + Math.PI) ? -1 : 0, jump: this.skill.fury > 2.5 && this.tap < 3 };
    const holder: V3 | undefined = h.units.find((u) => u.id === by)?.com ?? h.kestrels.find((k) => k.id === by)?.position;
    const away = holder ? norm(v3(p.position.x - holder.x, 0, p.position.z - holder.z), yawDir(p.yaw)) : yawDir(p.yaw);
    const swing = M.sin(h.tick * 0.05 * this.skill.fury * 0.5) * 0.8;
    // Not over the edge.
    const pull = yawOf(away) + swing;
    const turn = [0, 0.8, -0.8, 1.6, -1.6, 2.4, -2.4, Math.PI].find((x) => this.floor(pull + x));
    return { ...NO_INPUT, yaw: pull + (turn ?? 0), moveY: turn === undefined ? 0 : 1, sprint: true, jump: this.skill.fury > 2.5 && this.tap < 3 };
  }
}
