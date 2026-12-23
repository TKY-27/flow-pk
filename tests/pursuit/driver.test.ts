import { describe, expect, it, vi } from 'vitest';
import { type GymBuilder, MAT } from '../../src/sim/gym';
import { survey } from '../../src/sim/nav/build';
import { type LinkKind, RUNNER } from '../../src/sim/nav/links';
import { attempt } from '../../src/sim/nav/verify';
import { worldOf } from '../sim/envelope';

vi.setConfig({ testTimeout: 60000 });

/** Two roofs with their ends facing each other. The near one ends at z = 0, the far one begins `gap` metres on, `rise` higher. */
interface Roofs { gap: number; rise: number; depth?: number; near?: number; far?: number; run?: number }
const roofs = ({ gap, rise, depth = 14, near = 0, far = 0, run = 12 }: Roofs) => (g: GymBuilder): void => {
  g.block(-5, 5, -12, 0, run, 0);
  if (near) g.block(-5, 5, 0, near, 0.2, 0);
  g.block(-5, 5, -12, rise, -gap, -gap - depth);
  if (far) g.block(-5, 5, rise, rise + far, -gap, -gap - 0.2);
  g.block(-20, 20, -13, -12, 20, -30);
};

describe('the autopilot knows the controller', () => {
  it.each<[string, LinkKind, Roofs]>([
    ['steps down onto a ledge a metre deep', 'drop', { gap: 0, rise: -1.4, depth: 1.1 }],
    ['goes down three metres by the hands', 'drop', { gap: 0, rise: -3, depth: 3 }],
    ['the same over a parapet', 'drop', { gap: 0, rise: -3, depth: 3, near: 0.6 }],
    ['rolls out of three metres where there is room', 'drop', { gap: 0, rise: -3 }],
    ['climbs a wall with a parapet on top', 'climb', { gap: 0, rise: 2.8, far: 0.6 }],
    ['leaps two metres without a run-up', 'jump', { gap: 2, rise: 0, run: 1.6 }],
    ['crosses a lane of 3.8 m between parapets', 'jump', { gap: 3.8, rise: 0, near: 0.9, far: 0.5 }],
    ['stops on a parapet and leaps from it to a lower roof', 'jump', { gap: 2.4, rise: -2.6, near: 1 }],
    ['catches a higher edge across a gap', 'jump', { gap: 2.2, rise: 1.4 }],
  ])('%s', (_, kind, shape) => {
    const world = worldOf(roofs(shape));
    const { grid, found } = survey(world, { min: { x: -5, y: -11, z: -25 }, max: { x: 5, y: 12, z: 15 } });
    // Straight across, in the middle of the roof.
    const ways = found.filter((c) => c.kind === kind && c.dir === 6 && Math.abs(grid.at(c.from).x) < 3.5 && grid.at(c.from).y > -1 && !grid.narrow(c.to) && !grid.narrow(c.from) && Math.abs(c.rise - shape.rise) < 0.1);
    expect(ways.length).toBeGreaterThan(0);
    const tries = ways.flatMap((c) => [1, 2, 3].map((seed) => attempt(world, grid, c, RUNNER, seed)));
    expect(tries.filter((t) => t.ok).length / tries.length, [...new Set(tries.map((t) => t.why))].join(', ')).toBeGreaterThan(0.79);
  });

  it('starts its run-up on a saw-tooth roof on the slope, not in the valley behind it', () => {
    const world = worldOf((g) => {
      g.block(-5, 5, -12, 0, 14, 5);
      // Two metres up from the eaves to the ridge, and the valley right behind it.
      g.quad({ x: -5, y: 2, z: 5 }, { x: 5, y: 2, z: 5 }, { x: 5, y: 0, z: 0 }, { x: -5, y: 0, z: 0 }, MAT.concrete);
      g.quad({ x: -5, y: 0, z: 5 }, { x: 5, y: 0, z: 5 }, { x: 5, y: 2, z: 5 }, { x: -5, y: 2, z: 5 }, MAT.concrete);
      g.block(-5, 5, -12, 0, -3, -14);
    });
    const { grid, found } = survey(world, { min: { x: -5, y: -11, z: -25 }, max: { x: 5, y: 12, z: 15 } });
    const ways = found.filter((c) => c.kind === 'jump' && c.dir === 6 && Math.abs(grid.at(c.from).x) < 3.5 && grid.at(c.to).z < -3);
    expect(ways.length).toBeGreaterThan(0);
    expect(ways.flatMap((c) => [1, 2, 3].map((seed) => attempt(world, grid, c, RUNNER, seed).why))).toEqual(ways.flatMap(() => ['', '', '']));
  });

  it('knows a balcony under the eaves, and leaves out a room without a way in', () => {
    const world = worldOf((g) => {
      g.block(-10, 10, -12, -11, 10, -10);
      // A house 6 m deep with the roof reaching out over a balcony, and a closed room inside.
      g.block(-5, 5, 0, 0.2, 2, -6);
      for (const [x0, x1, z0, z1] of [[-5, 5, 0.2, 0], [-5, 5, -5.8, -6], [-5, -4.8, 0.2, -6], [4.8, 5, 0.2, -6]] as const) g.block(x0, x1, 0.2, 3, z0, z1);
      g.block(-5, 5, 3, 3.2, 2.2, -6);
    });
    const { grid } = survey(world, { min: { x: -10, y: -13, z: -10 }, max: { x: 10, y: 8, z: 10 } });
    expect(grid.near({ x: 0, y: 0.2, z: 1 }, 0.5, 0.2, 0.2)).toBeGreaterThanOrEqual(0);
    expect(grid.near({ x: 0, y: 0.2, z: -3 }, 0.5, 0.2, 0.2)).toBe(-1);
  });
});
