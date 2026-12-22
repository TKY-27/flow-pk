#!/usr/bin/env node
// Long fuzz over random gyms: node tests/sim/fuzz-run.mjs [--seconds 10000] [--per 50] [--from 1] [--seed N] [--city]
// --seed N --trace TICK [--ticks 150] tells what happened there
// --city runs over real roofs instead of random yards
import { createServer } from 'vite';
import { readWorld } from '../pursuit/node.mjs';

const argv = process.argv.slice(2);
const flag = (name, fallback) => {
  const i = argv.indexOf(`--${name}`);
  return i < 0 ? fallback : Number(argv[i + 1]);
};
const total = flag('seconds', 1000);
const per = flag('per', 50);
const only = flag('seed', 0);
/** Random places on the real roofs. */
async function roofs(server) {
  const { loadWorld } = await server.ssrLoadModule('/src/sim/load.ts');
  const { Rng } = await server.ssrLoadModule('/src/core/rng.ts');
  const { world } = await loadWorld(readWorld, { x: [380, 550], z: [-345, -190] });
  return (seed) => {
    const rng = new Rng(seed * 104729);
    for (;;) {
      const top = world.raycast({ x: rng.range(390, 540), y: 60, z: rng.range(-335, -200) }, { x: 0, y: -1, z: 0 }, 60);
      if (top && top.face.y > 0.95 && top.point.y > 5 && !world.blocked({ ...top.point, y: top.point.y + 0.5 }, { ...top.point, y: top.point.y + 1.6 }, 0.3)) return { world, spawn: top.point, floor: -5 };
    }
  };
}

const vite = await createServer({ configFile: false, root: new URL('../..', import.meta.url).pathname, server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } });
try {
  const { fuzz, newResult } = await vite.ssrLoadModule('/tests/sim/fuzz.ts');
  const result = newResult();
  const place = argv.includes('--city') ? await roofs(vite) : () => undefined;
  const [from, to] = [flag('trace', -1), flag('trace', -1) + flag('ticks', 150)];
  const said = new Set();
  const watch = (tick, player, i) => {
    if (tick === from - 1) player.onRefusal = (why) => said.has(why) || (said.add(why), console.log('       ', why));
    if (tick < from || tick > to || (tick - from) % 6) return;
    const { x, y, z } = player.position;
    const v = player.velocity;
    console.log(tick, player.mode, player.verb, [x, y, z].map((n) => n.toFixed(2)).join(' '), 'v', [v.x, v.y, v.z].map((n) => n.toFixed(1)).join(' '), 'stick', i.moveX.toFixed(1), i.moveY.toFixed(1), i.jump ? 'J' : '', i.crouch ? 'C' : '', i.sprint ? 'S' : '');
    said.clear();
  };
  if (only) fuzz(only, per, result, place(only), from < 0 ? undefined : watch);
  else for (let seed = flag('from', 1); result.seconds < total; seed++) fuzz(seed, per, result, place(seed));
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
