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
  return { ...quarter, world, map: loadNav(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength)).map };
}
