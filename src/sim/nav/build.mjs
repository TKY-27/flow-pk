#!/usr/bin/env node
// Builds public/assets/world/nav.bin from the exported collision and the stair cores in pipeline/city/*.tbl.
//   node src/sim/nav/build.mjs --city [--slice] [--jobs 5]
// With --yard N it builds the test quarter N of src/sim/pursuit/yard.ts into build/yard-N.nav.bin instead.
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { isMainThread, parentPort, Worker, workerData } from 'node:worker_threads';
import { flag, navFile, readWorld, region, root, run } from '../../../tests/pursuit/node.mjs';

const yard = process.argv.includes('--city') ? 0 : flag('yard', 1);
const target = root + navFile();

const prepare = async (load) => {
  if (yard) {
    const build = await load('/src/sim/nav/build.ts');
    const { CollisionWorld } = await load('/src/sim/collision.ts');
    const { buildQuarter } = await load('/src/sim/pursuit/yard.ts');
    const quarter = buildQuarter(yard);
    const world = new CollisionWorld();
    world.addChunk('quarter', quarter.mesh, quarter.rods);
    return { world, build, bounds: quarter.bounds, cores: quarter.cores, ...build.survey(world, quarter.bounds) };
  }
  const { loadWorld } = await load('/src/sim/load.ts');
  const build = await load('/src/sim/nav/build.ts');
  const only = region();
  const { world, index } = await loadWorld(readWorld, only);
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  for (const c of index.chunks.filter((c) => c.collision && c.kind !== 'backdrop' && c.kind !== 'water')) {
    if (only && (c.max[0] < only.x[0] || c.min[0] > only.x[1] || c.max[2] < only.z[0] || c.min[2] > only.z[1])) continue;
    for (let k = 0; k < 3; k++) {
      lo[k] = Math.min(lo[k], c.min[k]);
      hi[k] = Math.max(hi[k], c.max[k]);
    }
  }
  if (only) {
    [lo[0], hi[0], lo[2], hi[2]] = [Math.max(lo[0], only.x[0]), Math.min(hi[0], only.x[1]), Math.max(lo[2], only.z[0]), Math.min(hi[2], only.z[1])];
  }
  const bounds = { min: { x: lo[0], y: lo[1], z: lo[2] }, max: { x: hi[0], y: hi[1], z: hi[2] } };
  return { world, build, bounds, ...build.survey(world, bounds) };
};

/** Stair cores of the plan. The street door is on the wall nearest to the core. */
async function cores(bounds) {
  const out = [];
  for (const file of ['buildings.tbl', 'district.tbl']) {
    for (const line of (await readFile(`${root}pipeline/city/${file}`, 'utf8')).split('\n')) {
      if (!/^Q\d/.test(line)) continue;
      const c = line.split('|').map((s) => s.trim());
      const [x0, y0, x1, y1] = c[4].split(' ').map(Number);
      const [storeys, ground, upper] = c[5].split(' ').map(Number);
      const [x, y] = c[10].split(' ').map(Number);
      if (![x, y, x0, y0].every(Number.isFinite) || x < bounds.min.x || x > bounds.max.x || -y < bounds.min.z || -y > bounds.max.z) continue;
      const sides = [[x - x0, x0 - 1.2, y], [x1 - x, x1 + 1.2, y], [y - y0, x, y0 - 1.2], [y1 - y, x, y1 + 1.2]].sort((a, b) => a[0] - b[0]);
      const [, sx, sy] = sides[0];
      out.push({ id: c[0], storeys, height: ground + (storeys - 1) * upper, street: { x: sx, y: 0, z: -sy }, roof: { x, y: 0, z: -y } });
    }
  }
  return out;
}

if (isMainThread) {
  const jobs = flag('jobs', 5);
  const began = performance.now();
  const parts = Array.from({ length: jobs }, (_, share) => new Promise((resolve, reject) => {
    const w = new Worker(new URL(import.meta.url), { argv: process.argv.slice(2), workerData: { share, jobs } });
    w.once('message', resolve);
    w.once('error', reject);
  }));
  await run(async (load) => {
    const { build, world, grid, found, bounds, cores: known } = await prepare(load);
    const { saveNav } = await load('/src/sim/nav/file.ts');
    const plan = known ? [] : await cores(bounds);
    // The plan has no absolute heights here: the highest cell at the core is the roof, the lowest at the door the street.
    for (const c of plan) {
      const pick = (p, high) => {
        let y = high ? -Infinity : Infinity;
        for (let dx = -3; dx <= 3; dx++) for (let dz = -3; dz <= 3; dz++) {
          const col = grid.columnAt(p.x + dx, p.z + dz);
          if (col < 0) continue;
          for (let k = grid.start[col]; k < grid.start[col + 1]; k++) if (grid.sky[k] && grid.room[k] > 0) y = high ? Math.max(y, grid.y[k]) : Math.min(y, grid.y[k]);
        }
        return y;
      };
      c.street.y = pick(c.street, false);
      const top = pick(c.roof, true);
      // A stair house stands on the core: its door opens onto the roof around it, one storey lower.
      const beside = grid.near({ x: c.roof.x, y: top - 2.75, z: c.roof.z }, 5, 0.4, 0.4, true);
      c.roof.y = beside >= 0 ? grid.y[beside] : top;
      if (beside >= 0) c.roof = grid.at(beside);
    }
    const usable = known ?? plan.filter((c) => Number.isFinite(c.street.y) && Number.isFinite(c.roof.y));
    const links = (await Promise.all(parts)).flat().sort((a, b) => a.index - b.index).map((x) => x.link);
    const all = [...links, ...build.stairLinks(grid, usable)];
    const file = saveNav(grid, all, world.triangleCount);
    await mkdir(new URL('.', `file://${target}`), { recursive: true });
    await writeFile(target, file);
    const kinds = {};
    for (const l of all) kinds[l.kind] = (kinds[l.kind] ?? 0) + 1;
    console.log(`${grid.count} cells, ${found.length} candidates, ${links.length} crossings survived simulation, ${all.length - links.length} stairs`, kinds);
    console.log(`${(file.length / 1024).toFixed(0)} KB in ${((performance.now() - began) / 1000).toFixed(1)} s`);
  });
} else {
  await run(async (load) => {
    const { build, world, grid, found } = await prepare(load);
    parentPort.postMessage(build.verifyShare(world, grid, found, workerData.share, workerData.jobs));
  });
}
