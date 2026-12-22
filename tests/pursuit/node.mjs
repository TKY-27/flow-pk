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
