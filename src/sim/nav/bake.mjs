#!/usr/bin/env node
// Builds public/assets/world/nav.bin from the exported collision and the stair cores in pipeline/city/*.tbl.
//   node src/sim/nav/bake.mjs --city [--slice] [--jobs 5]
//   node src/sim/nav/bake.mjs --city --since COMMIT      (or the folder of a copy of that world)
// The second form keeps every way that begins further than 12 m from anything that changed since the commit whose world the
// present file was built from. That is only valid while the controller, the driver and the search are the same.
//   node src/sim/nav/bake.mjs --city --more      after jumps have become stronger: keeps all ways and tries only the leaps that are missing;
//                                                    --area x0,x1,z0,z1 tries those of a part of the city
// `--world FOLDER` works on an export that is not live yet. With --yard N it builds the test quarter N of src/sim/pursuit/yard.ts into build/yard-N.nav.bin instead.
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { isMainThread, parentPort, Worker, workerData } from 'node:worker_threads';
import { flag, navFile, readWorld, region, root, run, worldAt } from '../../../tests/pursuit/node.mjs';

const yard = process.argv.includes('--city') ? 0 : flag('yard', 1);
const target = root + navFile();

/** Metres round a change within which every way is tried again. */
const MARGIN = 12;

const theWorld = async (load) => {
  if (yard) {
    const { CollisionWorld } = await load('/src/sim/collision.ts');
    const { buildQuarter } = await load('/src/sim/pursuit/yard.ts');
    const quarter = buildQuarter(yard);
    const world = new CollisionWorld();
    world.addChunk('quarter', quarter.mesh, quarter.rods);
    return { world, bounds: quarter.bounds, cores: quarter.cores };
  }
  const { loadWorld } = await load('/src/sim/load.ts');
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
  return { world, bounds: { min: { x: lo[0], y: lo[1], z: lo[2] }, max: { x: hi[0], y: hi[1], z: hi[2] } } };
};

/** The present file and which of its ground is touched by what changed since the commit it was built from. */
async function present(load, commit, bounds) {
  const { loadNav } = await load('/src/sim/nav/file.ts');
  const { loadWorld, parseCollision } = await load('/src/sim/load.ts');
  const { changedBoxes } = await load('/src/sim/nav/changed.ts');
  const b = await readFile(target);
  const { map, triangles } = loadNav(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
  const before = worldAt(commit);
  const { world } = await loadWorld(before);
  if (world.triangleCount !== triangles) throw new Error(`nav.bin was not built from ${commit}: ${triangles} triangles against ${world.triangleCount}`);
  const { bounds: old, size } = map.grid;
  // Where the city has grown, whole tiles are added, so that all cells and tiles stay where they were.
  const tile = 16 * size;
  const lower = (k) => old.min[k] - Math.ceil(Math.max(0, old.min[k] - bounds.min[k] - 1e-3) / tile) * tile;
  const min = { x: lower('x'), y: Math.min(old.min.y, bounds.min.y), z: lower('z') };
  const max = { x: Math.max(old.max.x, bounds.max.x), y: Math.max(old.max.y, bounds.max.y), z: Math.max(old.max.z, bounds.max.z) };
  const nx = Math.ceil((max.x - min.x) / size);
  const nz = Math.ceil((max.z - min.z) / size);
  const touched = new Uint8Array(nx * nz);
  const cell = (v, lo) => Math.floor((v - lo) / size);
  for (const [x0, z0, x1, z1] of await changedBoxes(before, readWorld, parseCollision)) {
    const [i0, i1, k0, k1] = [cell(x0 - MARGIN, min.x), cell(x1 + MARGIN, min.x), cell(z0 - MARGIN, min.z), cell(z1 + MARGIN, min.z)];
    for (let k = Math.max(0, k0); k <= Math.min(nz - 1, k1); k++) touched.fill(1, k * nx + Math.max(0, i0), k * nx + Math.max(0, Math.min(nx - 1, i1) + 1));
  }
  return { map, touched, bounds: { min, max } };
}

/** The present file with all its ways, and the leaps between its cells that no runner makes in it. */
async function stronger(load, world) {
  const { loadNav } = await load('/src/sim/nav/file.ts');
  const { candidates } = await load('/src/sim/nav/links.ts');
  const b = await readFile(target);
  const { map } = loadNav(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
  const pair = (l) => map.of[l.from] * 1048576 + map.of[l.to];
  const links = map.links.filter((l) => l.kind !== 'stair');
  const made = new Set(links.filter((l) => l.time[0] < Infinity).map(pair));
  const [x0, x1, z0, z1] = flag('area', '-1e9,1e9,-1e9,1e9').split(',').map(Number);
  const within = (c) => {
    const p = map.grid.at(c);
    return p.x > x0 && p.x < x1 && p.z > z0 && p.z < z1;
  };
  const found = candidates(world, map.grid, map.of, within).filter((c) => c.kind === 'jump' && c.gap >= 1.2 && !made.has(pair(c)));
  console.log(`${links.length} ways stand, ${found.length} leaps to try`);
  return { grid: map.grid, links, found };
}

/** The same cell in another grid, or -1. */
const same = (from, c, to) => {
  const p = from.at(c);
  return to.inColumn(to.columnAt(p.x, p.z), p.y, 0.02);
};

/** Ground that the present file did not have counts as touched too, with what lies round it. Returns the test for a cell. */
function touchNew({ map, touched }, grid) {
  const reach = Math.round(MARGIN / 2 / grid.size);
  for (let c = 0; c < grid.count; c++) {
    if (same(grid, c, map.grid) >= 0) continue;
    const [i, k] = [grid.column[c] % grid.nx, Math.floor(grid.column[c] / grid.nx)];
    for (let z = Math.max(0, k - reach); z <= Math.min(grid.nz - 1, k + reach); z++) touched.fill(1, z * grid.nx + Math.max(0, i - reach), z * grid.nx + Math.min(grid.nx - 1, i + reach) + 1);
  }
  return (c) => touched[grid.column[c]] === 1;
}

/** The ways of the present file that still stand, on the cells of the new grid. */
function kept({ map, touched }, grid) {
  return map.links.filter((l) => l.kind !== 'stair').map((l) => ({ ...l, from: same(map.grid, l.from, grid), to: same(map.grid, l.to, grid) })).filter((l) => l.from >= 0 && l.to >= 0 && !touched[grid.column[l.from]]);
}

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

/** Hands the squares to the workers, the next one to whoever is free. Returns the ways of each square in the order given. */
async function tryAll(parts, map, jobs) {
  const out = parts.map(() => []);
  const total = parts.reduce((n, p) => n + p.list.length, 0);
  const began = performance.now();
  let next = 0;
  let tried = 0;
  await Promise.all(Array.from({ length: Math.min(jobs, parts.length) }, () => new Promise((resolve, reject) => {
    const w = new Worker(new URL(import.meta.url), { argv: process.argv.slice(2), workerData: map });
    w.on('error', reject);
    w.on('message', (done) => {
      if (done) {
        out[done.k] = done.links;
        const before = tried;
        tried += parts[done.k].list.length;
        if (Math.floor((tried * 10) / total) > Math.floor((before * 10) / total)) console.log(`${Math.floor((tried * 100) / total)} % of ${total} tried, ${((performance.now() - began) / 60000).toFixed(1)} min`);
      }
      if (next < parts.length) w.postMessage({ k: next, ...parts[next++] });
      else w.terminate().then(resolve);
    });
  })));
  return out.flat();
}

if (isMainThread) {
  const began = performance.now();
  const since = flag('since', '');
  await run(async (load) => {
    const build = await load('/src/sim/nav/build.ts');
    const { saveNav } = await load('/src/sim/nav/file.ts');
    const { world, bounds: fresh, cores: known } = await theWorld(load);
    const more = process.argv.includes('--more') ? await stronger(load, world) : null;
    const old = since ? await present(load, since, fresh) : null;
    const bounds = old ? old.bounds : more ? more.grid.bounds : fresh;
    const { grid, found } = more ?? build.survey(world, bounds, old ? (g) => touchNew(old, g) : undefined);
    const still = more ? more.links : old ? kept(old, grid) : [];
    if (old) console.log(`${still.length} of ${old.map.links.filter((l) => l.kind !== 'stair').length} ways stand, ${found.length} to try, ${((100 * old.touched.reduce((a, b) => a + b, 0)) / old.touched.length).toFixed(1)} % of the ground touched`);
    const stand = build.squares(grid, still);
    const parts = [...build.squares(grid, found)].map(([key, list]) => ({ list, known: stand.get(key) ?? [] }));
    const crossings = [...still, ...(await tryAll(parts, saveNav(grid, [], 0), flag('jobs', 5)))];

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
    const all = [...crossings, ...build.stairLinks(grid, usable)];
    const file = saveNav(grid, all, world.triangleCount);
    await mkdir(new URL('.', `file://${target}`), { recursive: true });
    await writeFile(target, file);
    const kinds = {};
    for (const l of all) kinds[l.kind] = (kinds[l.kind] ?? 0) + 1;
    console.log(`${grid.count} cells, ${found.length} candidates, ${crossings.length} crossings survived simulation, ${all.length - crossings.length} stairs`, kinds);
    console.log(`${(file.length / 1024).toFixed(0)} KB in ${((performance.now() - began) / 1000).toFixed(1)} s`);
  });
} else {
  await run(async (load) => {
    const { loadNav } = await load('/src/sim/nav/file.ts');
    const { verifier } = await load('/src/sim/nav/build.ts');
    const { world } = await theWorld(load);
    const attempt = verifier(world, loadNav(workerData.buffer).map.grid);
    parentPort.on('message', ({ k, list, known }) => parentPort.postMessage({ k, links: attempt(list, known) }));
    parentPort.postMessage(null);
    await new Promise(() => {});
  });
}
