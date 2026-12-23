#!/usr/bin/env node
// Where a step off a roof or a floor leads into nothing: no wall in the way and no ground below. In a finished city there are none.
//   node tools/play/holes.mjs [--world FOLDER]        exits with 1 when it finds any; needs the nav.bin of that world
import { readWorld, run } from '../../tests/pursuit/node.mjs';

/** The sea lies south of the quay, the canal west of x 0. East the noise wall behind the motorway closes the map, north the escarpment. */
const inTown = (p, bounds) => p.z < -75 && p.x > bounds.min.x + 62 && p.x < 1068 && p.z > bounds.min.z + 5;

await run(async (load) => {
  const { loadWorld } = await load('/src/sim/load.ts');
  const { loadNav } = await load('/src/sim/nav/file.ts');
  const { DIRS } = await load('/src/sim/nav/grid.ts');
  const { map: { grid } } = loadNav(await readWorld('nav.bin'));
  const { world } = await loadWorld(readWorld);
  const places = [];
  for (let c = 0; c < grid.count; c++) {
    const at = grid.at(c);
    // Cells lie on round numbers, where a ray runs exactly along many a box of the collision tree and misses what is in it.
    const p = { ...at, x: at.x + 1e-4, z: at.z + 1e-4 };
    if (grid.room[c] > 0 || !inTown(p, grid.bounds)) continue;
    for (const d of [0, 2, 4, 6]) {
      if (grid.walk[c] & (1 << d)) continue;
      const out = { x: p.x + DIRS[d][0] * 0.9, y: p.y + 1, z: p.z + DIRS[d][1] * 0.9 };
      const beyond = { x: p.x + DIRS[d][0], z: p.z + DIRS[d][1] };
      const open = [0.3, 1].every((h) => world.clear({ ...p, y: p.y + h }, { ...beyond, y: p.y + h }));
      // Cells lie on round numbers, and so do many seams between slabs: a second ray beside the first tells a seam from a hole.
      if (!open || [0, 0.031].some((e) => world.raycast({ x: out.x + e, y: out.y, z: out.z + e }, { x: 0, y: -1, z: 0 }, 200))) continue;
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
