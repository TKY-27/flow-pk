#!/usr/bin/env node
// Where a step off a roof or a floor leads into nothing: no wall in the way and no ground below. In a finished city there are none.
//   node tools/play/holes.mjs [--world FOLDER]        exits with 1 when it finds any; needs the nav.bin of that world
import { readWorld, run } from '../../tests/pursuit/node.mjs';

/** The sea lies south of the quay, and the ground ends at the border of the map. */
const inTown = (p, bounds) => p.z < -75 && p.x > bounds.min.x + 62 && p.x < 998 && p.z > bounds.min.z + 5;

await run(async (load) => {
  const { loadWorld } = await load('/src/sim/load.ts');
  const { loadNav } = await load('/src/sim/nav/file.ts');
  const { DIRS } = await load('/src/sim/nav/grid.ts');
  const { map: { grid } } = loadNav(await readWorld('nav.bin'));
  const { world } = await loadWorld(readWorld);
  const places = [];
  for (let c = 0; c < grid.count; c++) {
    const p = grid.at(c);
    if (grid.room[c] > 0 || !inTown(p, grid.bounds)) continue;
    for (const d of [0, 2, 4, 6]) {
      if (grid.walk[c] & (1 << d)) continue;
      const out = { x: p.x + DIRS[d][0] * 0.9, y: p.y + 1, z: p.z + DIRS[d][1] * 0.9 };
      const open = [0.3, 1].every((h) => world.clear({ ...p, y: p.y + h }, { ...out, y: p.y + h }));
      if (!open || world.raycast(out, { x: 0, y: -1, z: 0 }, 200)) continue;
      const near = places.find((q) => q.d === d && Math.abs(q.p.y - p.y) < 1.5 && Math.hypot(q.p.x - p.x, q.p.z - p.z) < 12);
      if (near) near.cells++;
      else places.push({ p, d, cells: 1 });
    }
  }
  places.sort((a, b) => b.cells - a.cells);
  for (const { p, d, cells } of places) console.log(`${p.x.toFixed(1)}, ${p.y.toFixed(1)}, ${p.z.toFixed(1)}  towards ${'+x +z -x -z'.split(' ')[d / 2]}  ${(cells / 2).toFixed(1)} m`);
  console.log(`${places.length} places, ${(places.reduce((n, q) => n + q.cells, 0) / 2).toFixed(0)} m`);
  process.exitCode = places.length ? 1 : 0;
});
