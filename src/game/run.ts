import type { CollisionWorld } from '../sim/collision';
import { ASSIST, DT, HEAD, type HeadProfile, type InputFrame, type PlayerSnapshot } from '../sim/contract';
import type { Layout } from '../sim/combat/things';
import type { NavMap } from '../sim/nav/graph';
import type { District } from '../sim/pursuit/net';
import { Player } from '../sim/player';
import { type ActionFrame, type Difficulty, type GameEvent, type HuntSnapshot, NO_ACTION, type Outcome, type UnitSnapshot } from '../sim/pursuit/contract';
import { Hunt } from '../sim/pursuit/hunt';
import { distH, lenH, type V3 } from '../sim/vec';
import type { Outcome as UiOutcome, RouteMark, RouteSample, RunResult } from '../ui/contract';
import type { Course } from './course';
import { Helicopter, type HelicopterSnapshot } from './helicopter';

export interface RunOptions {
  world: CollisionWorld;
  map: NavMap;
  course: Course;
  /** The one number everything random of this run comes from. */
  seed: number;
  difficulty: Difficulty;
  runner?: string;
  assistance?: keyof typeof ASSIST;
  head?: HeadProfile;
  layout?: Layout;
  district?: District;
  streetY?: (p: V3) => number;
}

/** Bodies at the end of one tick. */
export interface Bodies {
  player: PlayerSnapshot;
  units: Map<number, UnitSnapshot>;
  helicopter: HelicopterSnapshot;
}
export type RunSnapshot = Bodies & { hunt: HuntSnapshot };

const OUTCOME: Readonly<Record<Outcome, UiOutcome>> = { extracted: 'extracted', caught: 'caught', shot: 'caught', fell: 'fell', too_late: 'late' };
/** Speed that counts as keeping one's stride, m/s, and how long it has to last. */
const STRIDE = 3.2;
const STREAK = 2;

/**
 * One run of the whole game, without a screen: the runner, the hunt, the helicopter, the record of the way. Seed and
 * inputs decide everything in here. Node, bots and the browser use this same class.
 */
export class Run {
  readonly player: Player;
  readonly hunt: Hunt;
  readonly helicopter: Helicopter;
  readonly route: RouteSample[] = [];
  readonly marks: RouteMark[] = [];
  /** The last two ticks, for display between them. */
  before: Bodies;
  after: Bodies;
  private log: GameEvent[] = [];
  private streak = 0;
  private flowing = 0;
  private takeoff: V3 | null = null;
  private seen = false;

  constructor(readonly options: RunOptions) {
    const { world, map, course, seed, difficulty, assistance = 'light', head = HEAD.comfortable, layout = {}, district, streetY } = options;
    this.player = new Player(world, { at: course.spawn, yaw: course.yaw, seed, assist: ASSIST[assistance], head });
    this.hunt = new Hunt({ world, player: this.player, map, seed, difficulty, sites: course.sites, layout, ...(district && { district }), ...(streetY && { streetY }) });
    this.helicopter = new Helicopter(this.hunt, course);
    this.after = this.bodies();
    this.before = this.after;
  }

  get seconds(): number {
    return this.hunt.seconds;
  }
  get outcome(): Outcome | null {
    return this.hunt.outcome;
  }

  /** One tick of 1/120 s. */
  step(input: InputFrame, action: ActionFrame = NO_ACTION): void {
    const { hunt } = this;
    const over = hunt.outcome !== null;
    hunt.step(input, action);
    this.helicopter.step();
    const events = hunt.drain();
    if (!over) {
      for (const e of events) this.record(e);
      this.follow();
    }
    this.log.push(...events);
    this.before = this.after;
    this.after = this.bodies();
    // Nobody flies back to the roof they fell from: there is nothing to show between the two.
    if (events.some((e) => e.type === 'setback')) this.before = this.after;
  }

  /** Everything that happened since the last call, in order. */
  drain(): GameEvent[] {
    const { log } = this;
    this.log = [];
    return log;
  }

  private bodies(): Bodies {
    const units = new Map<number, UnitSnapshot>();
    for (const u of this.hunt.units) if (u.present) units.set(u.id, u.snapshot());
    return { player: this.player.snapshot(), units, helicopter: this.helicopter.snapshot() };
  }

  private follow(): void {
    const { player, hunt } = this;
    if (lenH(player.velocity) > STRIDE) {
      this.streak += DT;
      if (this.streak > STREAK) this.flowing += DT;
    } else if (player.mode === 'ground' || player.mode === 'down') this.streak = 0;
    if (hunt.tick % 120 === 1) {
      const { x, y, z } = player.position;
      this.route.push({ pos: { x, y: y - 0.98, z }, t: hunt.seconds });
    }
  }

  private mark(kind: RouteMark['kind'], value?: number): void {
    this.marks.push({ kind, t: this.hunt.seconds, ...(value !== undefined && { value }) });
  }

  private record(e: GameEvent): void {
    if (e.type === 'takeoff') this.takeoff = e.point;
    else if (e.type === 'landing') {
      const gap = this.takeoff ? distH(this.takeoff, e.point) : 0;
      this.takeoff = null;
      if (e.drop >= 3) this.mark('fall', e.drop);
      else if (gap >= 3.5) this.mark('gap', gap);
    } else if (e.type === 'alarm') {
      if (e.alarm === 'contact' && !this.seen) this.mark('seen');
      if (e.alarm === 'search' && this.seen) this.mark('lost');
      this.seen = e.alarm === 'contact' || (this.seen && e.alarm === 'pursuit');
    } else if (e.type === 'hurt' && (e.cause === 'round' || e.cause === 'baton')) this.mark('hit');
    else if (e.type === 'story' && e.beat === 'turn') this.mark('turn');
    else if (e.type === 'outcome') this.mark('end');
  }

  snapshot(): RunSnapshot {
    return { ...this.after, hunt: this.hunt.snapshot() };
  }

  result(): RunResult {
    const { hunt, options } = this;
    const { score, stats } = hunt.snapshot();
    const seconds = Math.max(1, hunt.seconds);
    // The largest of each kind are worth a word on the drawing. The rest is noise.
    const best = (kind: RouteMark['kind'], n: number): RouteMark[] => this.marks.filter((m) => m.kind === kind).sort((a, b) => (b.value ?? 0) - (a.value ?? 0)).slice(0, n);
    const marks = [...best('fall', 2), ...best('gap', 2), ...best('seen', 1), ...best('lost', 1), ...best('hit', 1), ...best('turn', 1), ...best('end', 1)].sort((a, b) => a.t - b.t);
    return {
      outcome: OUTCOME[hunt.outcome ?? 'too_late'], difficulty: options.difficulty, runner: options.runner ?? 'ines', time: hunt.seconds,
      flow: Math.round((100 * this.flowing) / seconds), style: score.style * 10, evasion: Math.round(100 * (1 - stats.secondsSeen / seconds)), damage: Math.min(100, Math.round(stats.damageTaken * 100)),
      route: this.route, marks, assistance: options.assistance ?? 'light',
    };
  }

  /** Before the next run in the same world. */
  dispose(): void {
    this.hunt.dispose();
  }
}
