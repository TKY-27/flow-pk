import { Rng } from '../../src/core/rng';
import { CollisionWorld } from '../../src/sim/collision';
import { ASSIST, DT, LIMBS, NO_INPUT, type InputFrame, type Limb, type PlayerSnapshot } from '../../src/sim/contract';
import { buildRandomGym } from '../../src/sim/gym';
import { Player } from '../../src/sim/player';
import { dist, len, type V3 } from '../../src/sim/vec';

export interface Violation {
  kind: 'displacement' | 'tunnel' | 'inside' | 'slide' | 'detached' | 'reach' | 'energy' | 'stuck' | 'number' | 'force';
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

/** Runs one gym with erratic input and checks on every tick what a player could notice. */
export function fuzz(seed: number, seconds: number, out: FuzzResult): void {
  const rng = new Rng(seed * 7919 + 13);
  const gym = buildRandomGym(seed);
  const world = new CollisionWorld();
  world.addChunk('gym', gym.mesh, gym.rods);
  const assist = rng.pick([ASSIST.off, ASSIST.light, ASSIST.light, ASSIST.full]);
  const spawnAt = (): Player => {
    const p = new Player(world, { at: { ...gym.spawn, y: gym.spawn.y + 0.02 }, yaw: Math.PI, seed, assist });
    if (rng.next() < 0.3) p.condition = rng.next();
    return p;
  };
  let player = spawnAt();
  let driver = new ErraticInput(rng, Math.PI);
  let last: PlayerSnapshot = player.snapshot();
  let held: Partial<Record<Limb, V3>> = {};
  let inside = 0;
  let anchor = { at: last.com, tick: 0, turns: 0, yaw: 0 };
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
        const thick = world.rodsNear(c.point, 0.5).reduce((r, rod) => Math.max(r, rod.radius), 0);
        if (!gap || gap.dist > 0.02 + thick) report('detached', tick, `${limb} holds nothing: ${gap ? `${(gap.dist * 100).toFixed(1)} cm away` : 'no surface near'}`);
      }
      const reach = dist(c.point, s.com);
      if (reach > (limb.endsWith('Hand') ? 1.4 : 1.36)) report('reach', tick, `${limb} ${reach.toFixed(2)} m from the centre of mass`);
    }

    energy.push(0.5 * len(s.velocity) ** 2 + 9.81 * s.com.y);
    if (energy.length > 121) {
      const gain = (energy[energy.length - 1] as number) - (energy[energy.length - 121] as number);
      if (gain > 34) report('energy', tick, `gained ${gain.toFixed(0)} J/kg in one second`);
    }

    // Stuck: pushing in several directions for seconds without getting anywhere.
    if (dist(s.com, anchor.at) > 0.35 || (input.moveX === 0 && input.moveY === 0) || s.mode === 'hang' || s.mode === 'swing' || s.mode === 'ladder') anchor = { at: s.com, tick, turns: 0, yaw: input.yaw };
    else if (Math.abs(input.yaw - anchor.yaw) > 1.2) anchor = { ...anchor, turns: anchor.turns + 1, yaw: input.yaw };
    if (tick - anchor.tick > 480 && anchor.turns >= 3) {
      report('stuck', tick, `at ${s.com.x.toFixed(2)},${s.com.y.toFixed(2)},${s.com.z.toFixed(2)} for ${((tick - anchor.tick) / 120).toFixed(1)} s`);
      anchor = { at: s.com, tick, turns: 0, yaw: input.yaw };
    }
    last = s;
    player.drain();
    if (s.dead || s.com.y < -11) {
      out.deaths += s.dead ? 1 : 0;
      player = spawnAt();
      driver = new ErraticInput(rng, Math.PI);
      last = player.snapshot();
      held = {};
      energy.length = 0;
      anchor = { at: last.com, tick, turns: 0, yaw: 0 };
    }
  }
  out.usPerTick = (out.usPerTick * out.seconds + (spent * 1000) / 120) / (out.seconds + seconds);
  out.seconds += seconds;
}

export const newResult = (): FuzzResult => ({ violations: [], verbs: {}, modes: {}, seconds: 0, deaths: 0, usPerTick: 0 });
