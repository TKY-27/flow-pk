import type { Course } from '../../src/game/course';
import type { Script } from '../../src/game/dialogue';
import { Run } from '../../src/game/run';
import draft from '../../src/game/lines-draft.json';
import { CollisionWorld } from '../../src/sim/collision';
import { GymBuilder, MAT } from '../../src/sim/gym';
import { buildNav } from '../../src/sim/nav/build';
import { NavMap } from '../../src/sim/nav/graph';
import type { Difficulty } from '../../src/sim/pursuit/contract';
import { v3 } from '../../src/sim/vec';

/** A row of roofs with lanes between them, two landing sites and a street: enough city for a whole run in seconds. */
function build(): { mesh: ReturnType<GymBuilder['build']>; map: NavMap } {
  const g = new GymBuilder();
  g.block(-8, 112, -1, 0, -10, 52, MAT.asphalt);
  for (const [i, x] of [0, 27, 54, 81].entries()) g.block(x, x + 24.6, -0.5, 9 - 0.4 * i, 0, 18, MAT.concrete);
  g.block(81, 105.6, -0.5, 6.4, 20.4, 42, MAT.concrete);
  g.block(6, 9, 9, 11.6, 12, 16, MAT.render);
  const mesh = g.build();
  const world = new CollisionWorld();
  world.addChunk('quarter', mesh.mesh, mesh.rods);
  const { grid, links } = buildNav(world, { min: v3(-8, -0.5, -10), max: v3(112, 14, 52) }, [{ id: 'A', storeys: 3, roof: v3(7.5, 9, 10.5), street: v3(7.5, 0, 19.5) }]);
  return { mesh, map: new NavMap(grid, links) };
}
let built: ReturnType<typeof build> | null = null;

export const course: Course = { spawn: v3(3, 9, 6), yaw: -Math.PI / 2, sites: [{ id: 'hospital', at: v3(98, 7.8, 8) }, { id: 'pilots', at: v3(92, 6.4, 34) }], planned: false, legs: [20, 8] };
export const script = draft as unknown as Script;

export function freshWorld(): CollisionWorld {
  built ??= build();
  const world = new CollisionWorld();
  world.addChunk('quarter', built.mesh.mesh, built.mesh.rods);
  return world;
}
export function newRun(world: CollisionWorld, seed = 1, difficulty: Difficulty = 'easy', assistance: 'off' | 'light' | 'full' = 'light'): Run {
  return new Run({ world, map: built!.map, course, seed, difficulty, assistance });
}
