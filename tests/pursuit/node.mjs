// Runs TypeScript of this repository in Node: `await run(async (load) => { const m = await load('/src/...'); })`.
import { readFile } from 'node:fs/promises';
import { createServer } from 'vite';

export const root = new URL('../..', import.meta.url).pathname;
export async function run(main) {
  const vite = await createServer({ configFile: false, root, server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } });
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
/** Reads below public/assets/world as an aligned ArrayBuffer. */
export const readWorld = async (path) => {
  const b = await readFile(`${root}public/assets/world/${path}`);
  return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength);
};
/** The world a script works in: the test quarter (`--yard N`, the default) or the exported city (`--city`). */
export async function place(load) {
  const { loadNav } = await load('/src/sim/nav/file.ts');
  if (has('city')) {
    const { loadCollision } = await load('/src/sim/nav/load.ts');
    const { world, index } = await loadCollision(readWorld);
    const at = ([x, y, z]) => ({ x, y, z });
    return { world, map: loadNav(await readWorld('nav.bin')).map, spawn: at((index.sliceSpawn ?? index.spawn).pos), sites: index.landingSites.map((s) => ({ id: s.id, at: at(s.pos) })), lines: [], panes: [] };
  }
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

/** The roof nearest to each planned landing site that a runner can get to from the place before. */
function reachable(map, quarter) {
  const { grid } = map;
  let from = grid.near(quarter.spawn, 3, 2, 3);
  return quarter.sites.map(({ id, at }) => {
    const { time, order } = map.flood(from, 0, Infinity);
    const back = (k) => map.flood(map.rep[k], 0, 40).order.length > 60;
    const [k] = order.filter((k) => map.size[k] > 100 && map.centre[k].y > 7 && time[k] < Infinity).sort((a, b) => Math.hypot(map.centre[a].x - at.x, map.centre[a].z - at.z) - Math.hypot(map.centre[b].x - at.x, map.centre[b].z - at.z)).slice(0, 12).filter(back);
    from = map.rep[k];
    return { id, at: grid.at(from), seconds: time[k] };
  });
}
