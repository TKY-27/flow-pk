#!/usr/bin/env node
// Prints the runner's measured envelope: node tests/sim/measure.mjs
import { createServer } from 'vite';

const vite = await createServer({ configFile: false, root: new URL('../..', import.meta.url).pathname, server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } });
try {
  const { measureAll } = await vite.ssrLoadModule('/tests/sim/envelope.ts');
  for (const [k, v] of Object.entries(measureAll())) console.log(k.padEnd(18), JSON.stringify(v));
} finally {
  await vite.close();
}
