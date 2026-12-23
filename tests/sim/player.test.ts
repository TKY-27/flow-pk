import { readFileSync } from 'node:fs';
import { describe, expect, it, vi } from 'vitest';
import { CollisionWorld } from '../../src/sim/collision';
import { ASSIST, HEAD, type InputFrame, type Verb } from '../../src/sim/contract';
import { buildGym, MAT } from '../../src/sim/gym';
import { Player } from '../../src/sim/player';
import { CuePlayer } from '../../src/sim/replay';
import { SURFACE_CLASSES } from '../../src/sim/surfaces';
import { dist } from '../../src/sim/vec';
import * as env from './envelope';

// The machine is shared by several agents; the default 5 s is a statement about load, not about the code.
vi.setConfig({ testTimeout: 60000 });

const loadGym = (gym: { mesh: Parameters<CollisionWorld['addChunk']>[1]; rods: Parameters<CollisionWorld['addChunk']>[2] }): CollisionWorld => {
  const w = new CollisionWorld();
  w.addChunk('gym', gym.mesh, gym.rods);
  return w;
};
const between = (x: number, lo: number, hi: number): void => {
  expect(x).toBeGreaterThanOrEqual(lo);
  expect(x).toBeLessThanOrEqual(hi);
};

describe('the hand-built gym', () => {
  const gym = buildGym();
  const world = loadGym(gym);
  it.each(gym.situations.map((s) => [s.name, s] as const))('%s: the geometry alone leads to the expected movement', (_, s) => {
    const player = new Player(world, { at: s.spawn, yaw: s.yaw ?? 0 });
    const cues = new CuePlayer(s);
    const verbs: Verb[] = [];
    for (let i = 0; i < s.seconds * 120; i++) {
      player.step(cues.frame(player.position));
      for (const e of player.drain()) if (e.type === 'verb') verbs.push(e.verb);
    }
    let next = 0;
    for (const v of verbs) if (v === s.expect[next]) next++;
    expect(verbs, `expected ${s.expect.join(', ')} in this order`).toSatisfy(() => next === s.expect.length);
  });
});

describe('human envelope (docs/reference/motion-standard.md)', () => {
  it.each([
    ['sprint', env.GO, { speed: [7, 9], cadence: [3.4, 4.4], contactMs: [110, 150], flightMs: [105, 150], riseCm: [3.5, 6.5] }],
    ['run', { moveY: 1 }, { speed: [3.9, 4.5], cadence: [2.6, 3.2], contactMs: [185, 245], flightMs: [115, 150], riseCm: [6, 9.5] }],
    ['walk', { moveY: 0.5 }, { speed: [1.3, 1.7], cadence: [1.6, 2.1], contactMs: [520, 680], flightMs: [0, 0], riseCm: [2.5, 5] }],
  ] as const)('%s has human timing and planted feet', (_, input, limits) => {
    const g = env.gaitAt(input);
    for (const [key, [lo, hi]] of Object.entries(limits)) between(g[key as keyof typeof g], lo, hi);
    expect(g.slipCm).toBeLessThan(2);
    expect(g.peakBW).toBeLessThan(3.6);
  });

  it('gathers speed and stops like a body with mass', () => {
    between(env.speedAfter(1), 4.2, 5.2);
    between(env.speedAfter(2.8), 6.8, 7.9);
    between(env.stopping().metres, 3.2, 6);
    between(env.turning().radius, 2.2, 6);
  });

  it('jumps further than a person can, and climbs, runs walls and slides as far as one', () => {
    const standing = env.standingJump();
    // A roof next door that looks near has to be near: decision 14.
    between(standing.length, 4.6, 5.6);
    between(standing.rise, 0.5, 0.72);
    // Beyond the 5.5 m of the standard on purpose: see docs/movement.md.
    between(env.longestGap(), 5, 6.5);
    between(env.longestGap({ moveY: 1 }), 2.8, 4.2);
    const wall = env.wallRunLength();
    between(wall.length, 2, 4.2);
    expect(wall.seconds).toBeLessThan(0.9);
    between(env.highestLedge(), 3, 3.7);
    // Half as far again as cloth on concrete: a slide must not cost the flow (rule 2 of docs/FUN.md).
    between(env.slideDistance(), 3.2, 8.8);
  });

  it('decides landings by height: legs, then a roll, then injury, then death', () => {
    expect([1, 2.2, 3.5, 5, 6.5, 10].map((h) => [h, env.dropFrom(h, false), env.dropFrom(h, true)])).toEqual([
      [1, 'absorbed', 'rolled'],
      [2.2, 'absorbed', 'rolled'],
      [3.5, 'hard', 'rolled'],
      [5, 'hard', 'rolled'],
      [6.5, 'hard', 'hard'],
      [10, 'fatal', 'fatal'],
    ]);
  });

  it('answers a jump press before the player doubts it', () => {
    const sprint = env.jumpLatency(env.GO);
    expect(sprint.median).toBeLessThan(170);
    expect(sprint.worst).toBeLessThan(260);
    expect(env.jumpLatency({}).worst).toBeLessThan(260);
  });
});

describe('what the player controls', () => {
  it('a weak runner is slower and jumps no higher through one number', () => {
    const top = (condition: number): number => Math.max(...env.run(env.flat, 5, () => env.GO, { condition }).snapshots.map((s) => Math.hypot(s.velocity.x, s.velocity.z)));
    expect(top(0.2)).toBeLessThan(top(1) * 0.8);
    const hop = (condition: number): number => Math.max(...env.run(env.flat, 1.5, (_, t) => ({ jump: t > 0.2 && t < 0.6 }), { condition }).snapshots.map((s) => s.com.y));
    expect(hop(0.2)).toBeLessThanOrEqual(hop(1));
  });

  it('an early press counts for as long as the assist says and no longer', () => {
    // A jump pressed in the air, `early` seconds before touchdown, from a standing hop.
    const rebounds = (early: number, assist = ASSIST.off): boolean => {
      const once = env.run(env.flat, 2.5, (_, t) => ({ jump: t > 0.2 && t < 0.25 }), { assist });
      const land = once.events.find((e) => e.type === 'landing');
      const at = (land?.tick ?? 0) / 120;
      const { events } = env.run(env.flat, 2.5, (_, t) => ({ jump: (t > 0.2 && t < 0.25) || (t > at - early && t < at - early + 0.03) }), { assist });
      return events.filter((e) => e.type === 'takeoff').length > 1;
    };
    expect(rebounds(0.05)).toBe(true);
    expect(rebounds(0.3)).toBe(false);
    expect(rebounds(0.2, ASSIST.full)).toBe(true);
  });

  it('with edge assist a jogger stops at a drop; without it they run off', () => {
    const roof = env.worldOf((g) => g.block(-4, 4, -20, 0, 4, -9, MAT.membrane));
    const lowest = (assist: typeof ASSIST.off): number => Math.min(...env.run(roof, 5, () => ({ moveY: 1 }), { assist }).snapshots.map((s) => s.com.y));
    expect(lowest(ASSIST.light)).toBeGreaterThan(0.6);
    expect(lowest(ASSIST.off)).toBeLessThan(-5);
  });

  it('refuses a gap nobody can jump instead of pulling the player across', () => {
    const gap = env.worldOf((g) => {
      g.block(-3, 3, -9, 0, 4, -16, MAT.concrete);
      g.block(-3, 3, -9, 0, -24.5, -40, MAT.concrete);
    });
    const { snapshots } = env.run(gap, 6, (s) => ({ ...env.GO, jump: -s.com.z > 12.5 }), { assist: ASSIST.full });
    expect(Math.min(...snapshots.map((s) => s.com.y))).toBeLessThan(-3);
  });

  it('keeps the horizon level and the bob out of the motion-safe head, and nods the default one gently', () => {
    const bob = (head: (typeof HEAD)['authentic']): number => {
      const y = env.run(env.flat, 8, () => env.GO, { head }).snapshots.slice(600).map((q) => q.head.position.y);
      return Math.max(...y) - Math.min(...y);
    };
    expect(bob(HEAD.motion_safe)).toBeLessThan(0.02);
    expect(bob(HEAD.authentic)).toBeGreaterThan(0.05);
    const nod = (head: (typeof HEAD)['authentic']): number => {
      const s = env.run(env.flat, 8, () => env.GO, { head }).snapshots.slice(600);
      const pitch = s.map((q) => q.head.pitch);
      return ((Math.max(...pitch) - Math.min(...pitch)) * 180) / Math.PI;
    };
    expect(nod(HEAD.motion_safe)).toBeLessThan(0.01);
    between(nod(HEAD.comfortable), 0.4, 2);
    between(nod(HEAD.authentic), 1.6, 5.4);
    const tower = env.worldOf((g) => {
      g.block(-3, 3, 0, 4, 4, -4, MAT.concrete);
      g.block(-6, 6, -1, 0, 4, -60, MAT.asphalt);
    });
    const roll = env.run(tower, 4, (s) => ({ ...env.GO, crouch: s.mode === 'air' && s.altitude < 1.4 }), { at: { x: 0, y: 4, z: 0 }, head: HEAD.motion_safe });
    expect(roll.snapshots.some((s) => s.verb === 'roll')).toBe(true);
    expect(Math.max(...roll.snapshots.map((s) => Math.abs(s.head.pitch) + Math.abs(s.head.roll)))).toBeLessThan(0.02);
  });

  it('announces every planted hand and foot contact before it happens', () => {
    const { snapshots } = env.run(
      env.worldOf((g) => {
        g.block(-6, 6, -1, 0, 6, -60, MAT.asphalt);
        g.block(-3, 3, 0, 1, -10, -11.1, MAT.concrete);
      }),
      4,
      (s) => ({ ...env.GO, jump: -s.com.z > 7 && -s.com.z < 11 }),
    );
    const touch = snapshots.findIndex((s) => s.verb === 'kong' && s.contacts.leftHand.active);
    expect(touch).toBeGreaterThan(0);
    const hand = snapshots[touch]!.contacts.leftHand.point;
    const before = snapshots[touch - 12]!.contacts.leftHand;
    between(before.eta, 0.06, 0.2);
    expect(dist(before.point, hand)).toBeLessThan(0.001);
  });
});

it('surface ids match the material library', () => {
  const toml = readFileSync('pipeline/materials.toml', 'utf8');
  const rows = [...toml.matchAll(/^id = (\d+)[\s\S]*?^surface = "(\w+)"/gm)].map((m) => [Number(m[1]), m[2]]);
  expect(rows.length).toBeGreaterThan(30);
  expect(rows).toEqual(rows.map(([id]) => [id, SURFACE_CLASSES[id as number]]));
});

it('the frame type of the input layer fits the simulation', async () => {
  const { ControlState } = await import('../../src/core/input');
  const frame: InputFrame = new ControlState().frame(1 / 120);
  expect(frame.moveY).toBe(0);
});
