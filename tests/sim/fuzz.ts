import { Rng } from '../../src/core/rng';
import { CollisionWorld } from '../../src/sim/collision';
import { ASSIST, DT, LIMBS, NO_INPUT, type InputFrame, type Limb, type PlayerSnapshot } from '../../src/sim/contract';
import { buildRandomGym } from '../../src/sim/gym';
import { onRod } from '../../src/sim/perceive';
import { Player } from '../../src/sim/player';
import { dist, len, type V3 } from '../../src/sim/vec';

export interface Violation {
  kind: 'displacement' | 'tunnel' | 'inside' | 'slide' | 'detached' | 'reach' | 'energy' | 'stuck' | 'number' | 'force' | 'camera';
  seed: number;
  tick: number;
  detail: string;
}

export interface FuzzResult {
  violations: Violation[];
  verbs: Record<string, number>;
  modes: Record<string, number>;
  seconds: number;
  deaths: number;
  usPerTick: number;
}

/** Inputs like those of an erratic player: held for a while, changed abruptly, sometimes mashed. */
export class ErraticInput {
  private input: InputFrame;
  private readonly until = { move: 0, look: 0, jump: 0, crouch: 0 };
  private yawRate = 0;
  constructor(
    private readonly rng: Rng,
    yaw = 0,
  ) {
    this.input = { ...NO_INPUT, yaw };
  }
  next(tick: number): InputFrame {
    const { rng, until } = this;
    const i = { ...this.input };
    if (tick >= until.move) {
      until.move = tick + rng.int(20, 260);
      const forward = rng.next() < 0.8;
      i.moveY = forward ? 1 : rng.range(-1, 1);
      i.moveX = rng.next() < 0.6 ? 0 : rng.range(-1, 1);
      if (rng.next() < 0.06) i.moveX = i.moveY = 0;
      i.sprint = rng.next() < 0.65;
    }
    if (tick >= until.look) {
      until.look = tick + rng.int(10, 160);
      this.yawRate = rng.next() < 0.4 ? 0 : rng.range(-3, 3);
      if (rng.next() < 0.08) i.yaw += rng.range(-3, 3);
      i.pitch = rng.range(-0.9, 0.5);
    }
    i.yaw += this.yawRate * DT;
    if (tick >= until.jump) {
      i.jump = !i.jump && rng.next() < 0.7;
      until.jump = tick + (i.jump ? rng.int(4, 90) : rng.int(10, 120));
    }
    if (tick >= until.crouch) {
      i.crouch = !i.crouch && rng.next() < 0.35;
      until.crouch = tick + (i.crouch ? rng.int(6, 110) : rng.int(30, 220));
    }
    this.input = i;
    return i;
  }
}

/** A yard of random things to climb on, and where to begin. */
export function yard(seed: number): Place {
  const gym = buildRandomGym(seed);
  const world = new CollisionWorld();
  world.addChunk('gym', gym.mesh, gym.rods);
  return { world, spawn: gym.spawn, floor: -11 };
}
export interface Place {
  world: CollisionWorld;
  spawn: V3;
  /** Below this the runner has left the place. */
  floor: number;
}

const holding = (s: PlayerSnapshot): boolean => s.mode === 'hang' || s.mode === 'swing' || s.mode === 'ladder';

/** Whether the stick points somewhere a body could go: free at chest and knee, with ground or a small drop there. */
function wants(world: CollisionWorld, s: PlayerSnapshot, input: InputFrame): boolean {
  const size = Math.hypot(input.moveX, input.moveY);
  if (size < 0.5) return false;
  const sin = Math.sin(input.yaw);
  const cos = Math.cos(input.yaw);
  const way = { x: ((input.moveX * cos - input.moveY * sin) / size) * 0.6, y: 0, z: ((-input.moveX * sin - input.moveY * cos) / size) * 0.6 };
  const knee = { ...s.com, y: s.com.y - 0.4 };
  if (world.sweep(knee, { ...s.com, y: s.com.y + 0.55 }, 0.24, way)) return false;
  return world.raycast({ x: s.com.x + way.x, y: s.com.y, z: s.com.z + way.z }, { x: 0, y: -1, z: 0 }, 2.2) !== null;
}

/** Runs through one place with erratic input and checks on every tick what a player could notice. */
export function fuzz(seed: number, seconds: number, out: FuzzResult, place: Place = yard(seed), watch?: (tick: number, player: Player, input: InputFrame) => void): void {
  const rng = new Rng(seed * 7919 + 13);
  const { world, spawn, floor } = place;
  const assist = rng.pick([ASSIST.off, ASSIST.light, ASSIST.light, ASSIST.full]);
  const spawnAt = (): Player => {
    const p = new Player(world, { at: { ...spawn, y: spawn.y + 0.02 }, yaw: Math.PI, seed, assist });
    if (rng.next() < 0.3) p.condition = rng.next();
    return p;
  };
  let player = spawnAt();
  let driver = new ErraticInput(rng, Math.PI);
  let last: PlayerSnapshot = player.snapshot();
  let held: Partial<Record<Limb, V3>> = {};
  let inside = 0;
  // Since when nothing has come of what the player asks for, and how far the body has moved since.
  let anchor = { way: 0, tick: 0 };
  let asked = false;
  let pressed: InputFrame = NO_INPUT;
  const energy: number[] = [];
  const report = (kind: Violation['kind'], tick: number, detail: string): void => {
    const same = out.violations.filter((v) => v.kind === kind && v.seed === seed);
    if (same.length < 3 || tick - (same[same.length - 1] as Violation).tick > 120) out.violations.push({ kind, seed, tick, detail: `${detail} [${last.mode}/${last.verb} -> ${player.snapshot().mode}/${player.snapshot().verb}]` });
  };
  let spent = 0;
  for (let tick = 1; tick <= seconds * 120; tick++) {
    const input = driver.next(tick);
    const before = performance.now();
    player.step(input);
    spent += performance.now() - before;
    const s = player.snapshot();
    out.verbs[s.verb] = (out.verbs[s.verb] ?? 0) + (s.verb === last.verb ? 0 : 1);
    out.modes[s.mode] = (out.modes[s.mode] ?? 0) + 1;

    if (![s.com.x, s.com.y, s.com.z, s.velocity.x, s.velocity.y, s.velocity.z, s.head.position.y].every(Number.isFinite)) {
      report('number', tick, 'not finite');
      player = spawnAt();
      last = player.snapshot();
      continue;
    }
    const moved = dist(s.com, last.com);
    const allowed = Math.max(len(s.velocity), len(last.velocity)) * DT + 0.01;
    if (moved > allowed) report('displacement', tick, `moved ${(moved * 100).toFixed(1)} cm, allowed ${(allowed * 100).toFixed(1)}`);
    if (moved > 1e-6 && !world.clear(last.com, s.com)) report('tunnel', tick, `through a surface at ${s.com.x.toFixed(2)},${s.com.y.toFixed(2)},${s.com.z.toFixed(2)}`);
    inside = world.blocked(s.com, s.com, 0.06) ? inside + 1 : 0;
    if (inside === 12) report('inside', tick, `body centre within 6 cm of a surface at ${s.com.x.toFixed(2)},${s.com.y.toFixed(2)},${s.com.z.toFixed(2)}`);
    if (len(s.force) > 230) report('force', tick, `${(len(s.force) / 9.81).toFixed(0)} body weights`);

    for (const limb of LIMBS) {
      const c = s.contacts[limb];
      const was = last.contacts[limb];
      if (!c.active || c.sliding) {
        delete held[limb];
        continue;
      }
      // The same uninterrupted contact must stay where it was made.
      if (was.active && c.time > was.time && held[limb]) {
        const slip = dist(c.point, held[limb] as V3);
        if (slip > 0.02) report('slide', tick, `${limb} slid ${(slip * 100).toFixed(1)} cm`);
      } else {
        held[limb] = c.point;
        const gap = world.closest(c.point, 0.2);
        const near = world.rodsNear(c.point, 0.5);
        const thick = near.reduce((r, rod) => Math.max(r, rod.radius), 0);
        // Some cables are a line to hold without a mesh.
        const line = near.some((rod) => onRod(rod, c.point).dist < rod.radius + 0.03);
        if (!line && (!gap || gap.dist > 0.02 + thick)) report('detached', tick, `${limb} holds nothing: ${gap ? `${(gap.dist * 100).toFixed(1)} cm away` : 'no surface near'}`);
      }
      const reach = dist(c.point, s.com);
      if (reach > (limb.endsWith('Hand') ? 1.43 : 1.36)) report('reach', tick, `${limb} ${reach.toFixed(2)} m from the centre of mass`);
    }

    energy.push(0.5 * len(s.velocity) ** 2 + 9.81 * s.com.y);
    if (energy.length > 121) {
      const gain = (energy[energy.length - 1] as number) - (energy[energy.length - 121] as number);
      if (gain > 34) report('energy', tick, `gained ${gain.toFixed(0)} J/kg in one second`);
    }

    // The eyes go with the body: faster than a head can move on a neck reads as a cut.
    const flick = dist(s.head.position, last.head.position) - dist(s.com, last.com);
    if (flick > 0.05) report('camera', tick, `eyes jumped ${(flick * 100).toFixed(1)} cm`);

    // Stuck: for a second the player asks for something there is room for, and nothing comes of it.
    if (holding(s)) asked ||= (input.jump && !pressed.jump) || (input.crouch && !pressed.crouch);
    else asked = s.mode !== 'down' && (tick % 10 !== 0 ? asked : wants(world, s, input));
    anchor.way += moved;
    if (anchor.way > 0.4 || !asked || s.mode !== last.mode) {
      anchor = { way: 0, tick };
      if (holding(s)) asked = false;
    }
    if (tick - anchor.tick > 120) {
      report('stuck', tick, `at ${s.com.x.toFixed(2)},${s.com.y.toFixed(2)},${s.com.z.toFixed(2)} for a second`);
      anchor = { way: 0, tick };
      asked = false;
    }
    pressed = input;
    watch?.(tick, player, input);
    last = s;
    player.drain();
    if (s.dead || s.com.y < floor) {
      out.deaths += s.dead ? 1 : 0;
      player = spawnAt();
      driver = new ErraticInput(rng, Math.PI);
      last = player.snapshot();
      held = {};
      energy.length = 0;
      anchor = { way: 0, tick };
      asked = false;
    }
  }
  out.usPerTick = (out.usPerTick * out.seconds + (spent * 1000) / 120) / (out.seconds + seconds);
  out.seconds += seconds;
}

export const newResult = (): FuzzResult => ({ violations: [], verbs: {}, modes: {}, seconds: 0, deaths: 0, usPerTick: 0 });
