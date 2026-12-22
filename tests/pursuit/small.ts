import { CollisionWorld } from '../../src/sim/collision';
import { GymBuilder, MAT } from '../../src/sim/gym';
import { buildNav } from '../../src/sim/nav/build';
import { NavMap } from '../../src/sim/nav/graph';
import { Player } from '../../src/sim/player';
import type { Difficulty } from '../../src/sim/pursuit/contract';
import { Hunt } from '../../src/sim/pursuit/hunt';
import { v3, type V3 } from '../../src/sim/vec';

/** Two roofs at 9 m with a 2.5 m lane between them, a wall to hide behind, a stair house and a street. Built once per test file. */
function build(): { mesh: ReturnType<GymBuilder['build']>; map: NavMap } {
  const g = new GymBuilder();
  g.block(-6, 58, -1, 0, -8, 26, MAT.asphalt);
  g.block(0, 24, -0.5, 9, 0, 18, MAT.concrete);
  g.block(26.5, 52, -0.5, 9, 0, 18, MAT.concrete);
  g.block(38, 38.4, 9, 11.4, 3, 15, MAT.brick);
  g.block(6, 9, 9, 11.6, 12, 16, MAT.render);
  const mesh = g.build();
  const world = new CollisionWorld();
  world.addChunk('small', mesh.mesh, mesh.rods);
  const { grid, links } = buildNav(world, { min: v3(-6, -0.5, -8), max: v3(58, 14, 26) }, [{ id: 'A', storeys: 3, roof: v3(7.5, 9, 10.5), street: v3(7.5, 0, 19.5) }]);
  return { mesh, map: new NavMap(grid, links) };
}
let built: ReturnType<typeof build> | null = null;

/** A hunt in the small world with nobody about, so a test can place people itself. */
export function smallHunt(at: V3, yaw = 0, seed = 1, difficulty: Difficulty = 'normal'): Hunt {
  built ??= build();
  const world = new CollisionWorld();
  world.addChunk('small', built.mesh.mesh, built.mesh.rods);
  const player = new Player(world, { at, yaw, seed });
  const hunt = new Hunt({ world, player, map: built.map, seed, difficulty, sites: [{ id: 'hospital', at: v3(500, 9, 9) }, { id: 'pilot_tower', at: v3(900, 9, 9) }] });
  // The director stays out of it, with everything allowed.
  hunt.director.phase = 'peak';
  hunt.director.step = () => {};
  return hunt;
}
export const cellAt = (h: Hunt, p: V3): number => h.map.grid.near(p, 1);
