import * as M from '../core/exact';
import { farSide } from '../sim/climb';
import { DT, type InputFrame, type Verb } from '../sim/contract';
import type { GameEvent } from '../sim/pursuit/contract';
import { dist, lenH, mad, type V3, yawDir } from '../sim/vec';
import type { PromptId } from '../ui/contract';
import type { Run } from './run';

export type Prompted = { type: 'prompt'; id: PromptId } | { type: 'prompt-done'; id: PromptId; success: boolean };

/** What the simulation offers for a press of jump, as the prompt that names it. */
const OFFER: Partial<Record<Verb, PromptId>> = {
  'step-vault': 'vault', 'speed-vault': 'vault', kong: 'vault', 'dash-vault': 'vault', 'lazy-vault': 'vault', mount: 'climb', mantle: 'climb', 'wall-climb': 'climb', 'climb-up': 'climb', 'cat-leap': 'jump',
  jump: 'jump', precision: 'jump', stride: 'jump', 'wall-run': 'wallRun',
};
const SHOWN_WHILE_OFFERED: ReadonlySet<PromptId> = new Set(['vault', 'climb', 'jump', 'wallRun']);
/** Verbs that show that a player has understood a prompt. */
const DONE: Partial<Record<PromptId, readonly Verb[]>> = {
  vault: ['step-vault', 'speed-vault', 'kong', 'dash-vault', 'lazy-vault'], climb: ['mount', 'mantle', 'wall-climb', 'climb-up', 'cat-leap'], jump: ['jump', 'precision', 'stride', 'cat-leap', 'standing-jump'],
  wallRun: ['wall-run'], slide: ['slide'], roll: ['roll'], drop: ['drop', 'fall', 'lower'], swing: ['jump', 'precision', 'fall'], overRail: ['lower'],
};
/** How often a prompt is shown at most, over all runs, and the seconds before the same words may come again. After that the player has read it. */
const TIMES = 3;
const ONCE: ReadonlySet<PromptId> = new Set(['overRail', 'swingIn']);
const AGAIN = 45;
/** Seconds of peace after a prompt that was not followed. */
const PEACE = 6;
/** Metres above the feet from which going over something is a vault. A rim is a step, and nobody needs a word for it. */
const RIM = 0.7;
const STAND = 0.98;
/** Seconds somebody stands about on a floor with no way off it before they hear of the one over the railing, and how far its ends may be, metres. */
const LOST = 2.5;
const SMALL = 8;
const AROUND = Array.from({ length: 8 }, (_, i) => yawDir((i * Math.PI) / 4));
/** Seconds a prompt stays before the moment has passed. */
const PATIENCE = 6;
/** The first time a move is possible the clock runs at this rate for this many real seconds. */
const SLOW = { scale: 0.3, seconds: 1.1 };
const SLOWS: ReadonlySet<PromptId> = new Set(['jump', 'vault', 'climb', 'wallRun', 'slide', 'roll', 'strike', 'disarm', 'lightBreak']);

/**
 * Names a move the first time it is possible. It never waits for the player: the prompt goes when the move is done or
 * the moment has passed. A move the player already did without being told is never explained. Reads the run only.
 */
export class Tutorial {
  private current: { id: PromptId; time: number } | null = null;
  private slow = 0;
  private rest = 0;
  private moved = 0;
  private turned = 0;
  private yaw: number | null = null;
  private readonly last = new Map<PromptId, number>();

  /** `known` holds what has been learned before on this machine, `seen` how often each prompt was shown. Both are added to, and the caller stores them. */
  constructor(readonly known: Set<PromptId>, public enabled = true, readonly seen: Partial<Record<PromptId, number>> = {}) {}

  /** What the clock should run at now, for the caller to multiply with. */
  get timeScale(): number {
    return this.slow > 0 ? SLOW.scale : 1;
  }

  /** Real seconds, once per displayed frame. */
  real(dt: number): void {
    this.slow = Math.max(0, this.slow - dt);
  }

  step(run: Run, input: InputFrame, events: readonly GameEvent[]): Prompted[] {
    const out: Prompted[] = [];
    const s = run.after.player;
    const { hunt } = run;
    this.moved += lenH(s.velocity) * DT;
    this.turned += Math.abs(input.yaw - (this.yaw ?? input.yaw));
    this.yaw = input.yaw;
    this.rest = Math.max(0, this.rest - DT);

    for (const e of events) {
      if (e.type === 'verb') for (const [id, verbs] of Object.entries(DONE) as [PromptId, readonly Verb[]][]) if (verbs.includes(e.verb) && !(id === 'drop' && !['hang', 'shimmy'].includes(e.from)) && !(id === 'swing' && e.from !== 'swing')) this.learn(id, out);
      if (e.type === 'verb' && e.verb === 'drop' && e.from === 'hang' && s.mode === 'path') this.learn('swingIn', out);
      if (e.type === 'strike' && e.by === 'runner') this.learn(e.kind === 'disarm' ? 'disarm' : 'strike', out);
      if (e.type === 'shot' && e.by === 'runner') this.learn('fire', out);
    }
    if (this.moved > 3) this.learn('move', out);
    if (this.turned > 0.9) this.learn('look', out);
    if (input.sprint && lenH(s.velocity) > 5.5) this.learn('sprint', out);
    if (input.glance) this.learn('lookBack', out);

    // A narrow place is one with a drop beside it, and lasts longer than a step on a stair.
    this.narrow = s.mode === 'ground' && s.supportWidth < 0.22 && this.above(run) ? this.narrow + DT : 0;
    this.stood = s.mode === 'ground' && lenH(s.velocity) < 0.8 ? this.stood + DT : 0;
    const offered = s.offer ? OFFER[s.offer.verb] : undefined;
    const c = this.current;
    if (c) {
      c.time += DT;
      // What was offered is behind: the words go with it.
      const about = c.id === 'balance' ? this.narrow > 0 : SHOWN_WHILE_OFFERED.has(c.id) ? offered === c.id || s.mode !== 'ground' : true;
      this.gone = about ? 0 : this.gone + DT;
      if (c.time > PATIENCE || this.gone > 1.2 || run.outcome) {
        out.push({ type: 'prompt-done', id: c.id, success: false });
        if ((this.seen[c.id] ?? 0) >= (ONCE.has(c.id) ? 1 : TIMES)) this.known.add(c.id);
        this.current = null;
        this.rest = PEACE;
      }
      return out;
    }
    if (!this.enabled || this.rest > 0 || run.outcome) return out;
    const wanted = this.wanted(run, hunt.seconds);
    if (wanted) {
      this.current = { id: wanted, time: 0 };
      this.last.set(wanted, hunt.seconds);
      this.seen[wanted] = (this.seen[wanted] ?? 0) + 1;
      this.gone = 0;
      if (SLOWS.has(wanted)) this.slow = SLOW.seconds;
      out.push({ type: 'prompt', id: wanted });
    }
    return out;
  }

  private learn(id: PromptId, out: Prompted[]): void {
    this.known.add(id);
    if (this.current?.id !== id) return;
    out.push({ type: 'prompt-done', id, success: true });
    this.current = null;
    this.slow = 0;
    this.rest = 0.8;
  }

  /** The most pressing thing to name now, if any. */
  private wanted(run: Run, seconds: number): PromptId | null {
    const { hunt } = run;
    const s = run.after.player;
    const speed = lenH(s.velocity);
    const p = hunt.player.position;
    const fresh = (id: PromptId): boolean => !this.known.has(id) && seconds - (this.last.get(id) ?? -Infinity) > AGAIN;
    if (seconds < 25) {
      if (fresh('move') && seconds > 1.2) return 'move';
      if (fresh('look') && !fresh('move') && seconds > 3) return 'look';
    }
    if (hunt.units.some((u) => u.laser && u.laser.lock > 0.05 && dist(u.laser.to, p) < 4) && fresh('lightBreak')) return 'lightBreak';
    if (hunt.holds.some((x) => x.kind === 'grab') && fresh('strike')) return 'strike';
    const near = hunt.units.find((u) => u.able && dist(u.com, p) < 2.6);
    if (near && s.mode === 'ground') {
      if (near.weapon === 'handgun' && fresh('disarm')) return 'disarm';
      if (fresh('strike')) return 'strike';
    }
    if (hunt.gun.held && hunt.gun.rounds > 0 && fresh('fire') && hunt.units.some((u) => u.able && u.sees && u.intent !== 'post' && dist(u.com, p) < 8)) return 'fire';
    if (s.mode === 'air' && s.velocity.y < -6 && s.altitude > 1.5 && s.altitude < 6 && fresh('roll')) return 'roll';
    if (s.mode === 'hang' && s.verbTime > 1.5 && fresh('drop') && s.altitude < 3.2) return 'drop';
    if (s.mode === 'hang' && s.verbTime > 0.8 && s.altitude > 3.2 && fresh('swingIn') && this.opening(run)) return 'swingIn';
    if (this.stood > LOST && fresh('overRail')) {
      // Looked at now and then: the answer costs forty rays.
      this.stood = LOST - 0.5;
      if (this.balcony(run)) return 'overRail';
    }
    if (s.mode === 'swing' && s.verbTime > 0.8 && fresh('swing')) return 'swing';
    if (this.narrow > 0.6 && speed > 4 && fresh('balance')) return 'balance';
    const offer = s.offer ? OFFER[s.offer.verb] : undefined;
    if (offer && fresh(offer) && speed > 2) {
      const away = Math.hypot(s.offer!.point.x - p.x, s.offer!.point.z - p.z);
      if (away < 1 + speed * 0.75 && this.sound(run, offer)) return offer;
    }
    if (fresh('sprint') && !fresh('move') && speed > 2.5 && speed < 5 && seconds > 6 && s.mode === 'ground') return 'sprint';
    if (fresh('lookBack') && seconds > 40 && speed > 4 && hunt.units.some((u) => u.sees && u.intent === 'chase' && dist(u.com, p) < 18 && (u.com.x - p.x) * s.velocity.x + (u.com.z - p.z) * s.velocity.z < 0)) return 'lookBack';
    if (fresh('slide') && s.mode === 'ground' && speed > 5 && seconds > 20 && this.low(run)) return 'slide';
    return null;
  }

  /**
   * Whether an offer of the simulation is one to teach with. It offers a way over every rim, and what lies behind is the player's own
   * business; words may only lead where a beginner comes down on their feet.
   */
  private sound(run: Run, id: PromptId): boolean {
    const { offer, velocity: v, position } = run.after.player;
    const { point } = offer!;
    const feet = position.y - STAND;
    if (id === 'vault' && point.y - feet < RIM) return false;
    const l = Math.max(0.1, lenH(v));
    // How far behind the hold there has to be ground, and how far below the feet, or for a climb below the hold, it may lie.
    const [behind, deep] = id === 'vault' ? [[0.9, 1.7, 2.6], feet - 0.8] : id === 'climb' ? [[0.35, 0.9], point.y - 0.8] : [[0.2, 1.2], feet - 2.4];
    return behind.every((d) => {
      const from = { x: point.x + (v.x / l) * d, y: point.y + 0.6, z: point.z + (v.z / l) * d };
      return run.hunt.world.raycast(from, { x: 0, y: -1, z: 0 }, from.y - deep) !== null;
    });
  }

  private narrow = 0;
  private stood = 0;
  private gone = 0;
  /** A floor that ends at a wall or a fall on every side, with a railing in reach that a body gets over into a hang. */
  private balcony(run: Run): boolean {
    const { world } = run.hunt;
    const p = run.after.player.com;
    const feet = p.y - STAND;
    const ends = (dir: V3): boolean => !world.clear(p, mad(p, dir, SMALL)) || [1, 2, 4, SMALL].some((d) => world.clear(mad(p, dir, d), { ...mad(p, dir, d), y: feet - 2 }));
    return AROUND.some((dir) => farSide(world, p, feet, dir) !== null) && AROUND.every(ends);
  }

  /** From a hang: a floor inside, behind an opening below the edge. */
  private opening(run: Run): boolean {
    const { world } = run.hunt;
    const { com, yaw } = run.after.player;
    const from = { ...com, y: com.y - 1.15 };
    const inside = mad(from, yawDir(yaw), 1);
    return world.clear(com, from) && world.clear(from, inside) && world.raycast(inside, { x: 0, y: -1, z: 0 }, 2) !== null;
  }

  /** Nothing to stand on for 3 m below, on both sides of the feet: a beam or the top of a wall, not a bridge or a kerb. */
  private above(run: Run): boolean {
    const p = run.hunt.player.position;
    const yaw = run.after.player.yaw;
    return [-1, 1].every((side) => {
      const at = { x: p.x + M.cos(yaw) * 0.6 * side, y: p.y, z: p.z - M.sin(yaw) * 0.6 * side };
      return run.hunt.world.clear(at, { ...at, y: at.y - 3 });
    });
  }

  /** Something at the height of the chest ahead with room below it. */
  private low(run: Run): boolean {
    const { world } = run.hunt;
    const p = run.hunt.player.position;
    const v = run.hunt.player.velocity;
    const l = lenH(v);
    const to = (h: number): boolean => world.clear({ ...p, y: p.y + h }, { x: p.x + (v.x / l) * 5, y: p.y + h, z: p.z + (v.z / l) * 5 });
    return !to(0.45) && to(-0.45) && to(-0.2);
  }
}
