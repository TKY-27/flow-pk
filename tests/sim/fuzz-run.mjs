#!/usr/bin/env node
// Long fuzz over random gyms: node tests/sim/fuzz-run.mjs [--seconds 10000] [--per 50] [--from 1] [--seed N]
import { createServer } from 'vite';

const argv = process.argv.slice(2);
const flag = (name, fallback) => {
  const i = argv.indexOf(`--${name}`);
  return i < 0 ? fallback : Number(argv[i + 1]);
};
const total = flag('seconds', 1000);
const per = flag('per', 50);
const only = flag('seed', 0);
const vite = await createServer({ configFile: false, root: new URL('../..', import.meta.url).pathname, server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } });
try {
  const { fuzz, newResult } = await vite.ssrLoadModule('/tests/sim/fuzz.ts');
  const result = newResult();
  if (only) fuzz(only, per, result);
  else for (let seed = flag('from', 1); result.seconds < total; seed++) fuzz(seed, per, result);
  const kinds = {};
  for (const v of result.violations) kinds[v.kind] = (kinds[v.kind] ?? 0) + 1;
  console.log(`${result.seconds} simulated seconds, ${result.usPerTick.toFixed(1)} us per tick, ${result.deaths} deaths`);
  console.log('violations', kinds);
  const shown = {};
  for (const v of result.violations) {
    shown[v.kind] = (shown[v.kind] ?? 0) + 1;
    if (shown[v.kind] <= flag('show', 6)) console.log(`  ${v.kind} seed ${v.seed} tick ${v.tick}: ${v.detail}`);
  }
  console.log('verbs', result.verbs);
  const ticks = Object.values(result.modes).reduce((a, b) => a + b, 0);
  console.log('modes %', Object.fromEntries(Object.entries(result.modes).map(([k, v]) => [k, +((100 * v) / ticks).toFixed(1)])));
  process.exitCode = result.violations.length ? 1 : 0;
} finally {
  await vite.close();
}
