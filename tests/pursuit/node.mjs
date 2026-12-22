// Runs TypeScript of this repository in Node: `await run(async (load) => { const m = await load('/src/...'); })`.
import { execFile } from 'node:child_process';
import { existsSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { promisify } from 'node:util';
import { createServer } from 'vite';

export const root = new URL('../..', import.meta.url).pathname;
export async function run(main) {
  const vite = await createServer({ configFile: false, root, server: { middlewareMode: true, hmr: false, ws: false, watch: null }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } });
  try {
    await main((path) => vite.ssrLoadModule(path));
  } finally {
    await vite.close();
  }
}
export const flag = (name, fallback) => {
  const i = process.argv.indexOf(`--${name}`);
  if (i < 0) return fallback;
  const value = process.argv[i + 1];
  return typeof fallback === 'number' ? Number(value) : value;
};
export const has = (name) => process.argv.includes(`--${name}`);
/** The world the tools work on: the shipped one, or an export that is not live yet with `--world FOLDER`. */
export const worldFolder = flag('world', 'public/assets/world');
/** Reads below that folder as an aligned ArrayBuffer. */
export const readWorld = async (path) => {
  const b = await readFile(`${root}${worldFolder}/${path}`);
  return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength);
};
/** Reads the world folder as it was at a commit, or a copy of it in another folder. */
export const worldAt = (from) => async (path) => {
  const { stdout: b } = existsSync(`${root}${from}`)
    ? { stdout: await readFile(`${root}${from}/${path}`) }
    : await promisify(execFile)('git', ['show', `${from}:public/assets/world/${path}`], { cwd: root, encoding: 'buffer', maxBuffer: 2 ** 28 });
  return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength);
};
/** `--region x0,x1,z0,z1` limits the city; `--slice` is the block that was finished first. */
export const region = () => {
  const text = flag('region', has('slice') ? '360,565,-365,-170' : '');
  if (!text) return undefined;
  const [x0, x1, z0, z1] = text.split(',').map(Number);
  return { x: [x0, x1], z: [z0, z1] };
};
export const navFile = () => (has('city') ? (has('slice') ? 'build/slice.nav.bin' : `${worldFolder}/nav.bin`) : `build/yard-${flag('yard', 1)}.nav.bin`);
async function city(load) {
  const { loadWorld } = await load('/src/sim/load.ts');
  const { loadNav } = await load('/src/sim/nav/file.ts');
  const { world, index } = await loadWorld(readWorld, region());
  const b = await readFile(root + navFile());
  return { world, index, map: loadNav(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength)).map };
}

/** The world a script works in: the test quarter (`--yard N`, the default) or the exported city (`--city [--slice]`). */
export async function place(load) {
  if (has('city')) {
    const { world, index, map } = await city(load);
    const at = ([x, y, z]) => ({ x, y, z });
    const spawn = has('slice') ? widest(map) : at(index.spawn.pos);
    // Inside the slice there is no hospital: run to the far ends of what a runner can reach instead.
    const sites = has('slice') ? reachable(map, { spawn, sites: [{ id: 'hospital' }, { id: 'pilot_tower' }] }) : index.landingSites.map((s) => ({ id: s.id, at: at(s.pos) }));
    return { world, map, spawn, sites, lines: [], panes: [] };
  }
  const { loadNav } = await load('/src/sim/nav/file.ts');
  const n = flag('yard', 1);
  const { CollisionWorld } = await load('/src/sim/collision.ts');
  const { buildQuarter } = await load('/src/sim/pursuit/yard.ts');
  const quarter = buildQuarter(n);
  const world = new CollisionWorld();
  world.addChunk('quarter', quarter.mesh, quarter.rods);
  const b = await readFile(`${root}build/yard-${n}.nav.bin`);
  const { map } = loadNav(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
  return { ...quarter, world, map, sites: reachable(map, quarter) };
}

/** The roof from which a runner gets furthest. */
function widest(map) {
  const { grid } = map;
  let best = null;
  let most = 0;
  for (let k = 0; k < map.count; k += 3) {
    if (map.size[k] < 120 || map.centre[k].y < grid.bounds.min.y + 9 || !grid.sky[map.rep[k]]) continue;
    const roofs = map.flood(map.rep[k], 0, 70).order.filter((q) => map.centre[q].y > grid.bounds.min.y + 9 && map.size[q] > 40).length;
    if (roofs <= most) continue;
    most = roofs;
    best = map.centre[k];
  }
  return best;
}

/** The roof nearest to each planned landing site that a runner can get to from the place before. */
function reachable(map, quarter) {
  const { grid } = map;
  let from = grid.near(quarter.spawn, 3, 2, 3);
  return quarter.sites.map(({ id, at }) => {
    const { time, order } = map.flood(from, 0, Infinity);
    const cost = (k) => (at ? Math.hypot(map.centre[k].x - at.x, map.centre[k].z - at.z) : -time[k]);
    // A landing roof that is a dead end would strand the second leg.
    const roofs = order.filter((k) => map.size[k] > 60 && map.centre[k].y > map.grid.bounds.min.y + 7).sort((a, b) => cost(a) - cost(b));
    const k = roofs.slice(0, 150).find((r) => map.flood(map.rep[r], 0, 40).order.length > 60) ?? roofs[0] ?? order.at(-1);
    from = map.rep[k];
    return { id, at: grid.at(from), seconds: time[k] };
  });
}
