#!/usr/bin/env node
// Frame cost per viewpoint, from GPU timestamps. Run it through tools/gpu-lock.sh so other jobs do not distort it.
import { mkdir, writeFile } from 'node:fs/promises';
import { dirname } from 'node:path';
import { openGame, parseArgs } from './browser.mjs';

const args = parseArgs(process.argv.slice(2));
if (args.help) {
  console.log(`tools/gpu-lock.sh node tools/perf.mjs [--scene NAME] [--port N] [--param k=v] [--size WxH]
  [--seconds N per view, default 3] [--views a,b | --random N --seed S | --live | all named views]
  --live leaves the camera to the scene, for example with --param run=1, and reports the worst frames as well
  [--passes] every pass, averaged over the views   [--out FILE.json] raw results
  [--prove] plant a known load and check that the numbers follow it

Columns: gpu = first pass begin to last pass end (timestamps); cpu = main-thread work per frame;
interval = time between frames with vsync off and at most two frames in flight.
A frame meets 60 Hz when the p95 of gpu AND of cpu stay under 16.6 ms.`);
  process.exit(0);
}
const [width, height] = (args.size ?? '1920x1080').split('x').map(Number);
const seconds = Number(args.seconds ?? 3);
const open = (params) => openGame({ port: args.port && Number(args.port), scene: args.scene, params: { ...args.params, ...params }, width, height });
const f = (v) => Number(v.toFixed(2));

async function measure(game, view, time = seconds) {
  await game.page.evaluate((v) => window.__flow.setView(v), view);
  // Warm-up in frames, not seconds: the first one compiles every pipeline and can take a second on a busy machine.
  await game.page.evaluate(() => window.__flow.advance(0.8, 48));
  return game.page.evaluate((t) => window.__flow.measure(t), time);
}
const pickViews = async (game) => {
  if (args.live) return [null];
  if (args.random) return game.page.evaluate(([n, s]) => window.__flow.randomViews(n, s), [Number(args.random), Number(args.seed ?? 1)]);
  const all = await game.page.evaluate(() => window.__flow.views());
  return args.views ? all.filter((v) => args.views.split(',').includes(v.name)) : all;
};

if (args.prove) {
  // Same view with 0, 1, 2 and 4 units of load. Honest timings rise in proportion, in the pass and in the frame total.
  const rows = [];
  for (const load of [0, 2000, 4000, 8000]) {
    const game = await open({ load: String(load) });
    try {
      const [view] = await pickViews(game);
      const s = await measure(game, view, 2);
      const planted = s.passes['planted load']?.p50 ?? 0;
      rows.push({ load, gpu: f(s.gpu.p50), planted: f(planted), others: f(s.gpu.p50 - planted), interval: f(s.interval.p50) });
    } finally {
      await game.close();
    }
  }
  console.table(rows);
  const [a, b, c, d] = rows;
  const linear = Math.abs(d.planted / b.planted / 4 - 1) < 0.12 && Math.abs(c.planted / b.planted / 2 - 1) < 0.12;
  const total = Math.abs(d.gpu - a.gpu - d.planted) < 0.12 * d.planted + 0.6;
  console.log(linear && total ? 'PASS: the planted load scales linearly and appears in the frame total' : 'FAIL: timings do not follow the planted load');
  process.exit(linear && total ? 0 : 1);
}

const game = await open({});
try {
  const rows = [];
  const raw = [];
  for (const [i, view] of (await pickViews(game)).entries()) {
    const s = await measure(game, view);
    raw.push({ view, ...s });
    rows.push({
      view: view ? (view.name ?? `random ${i}`) : 'live', 'gpu p50': s.gpu ? f(s.gpu.p50) : 'n/a', 'gpu p95': s.gpu ? f(s.gpu.p95) : 'n/a', ...(args.live && s.gpu ? { 'gpu p99': f(s.gpu.p99), 'gpu worst': f(s.gpu.worst) } : {}), 'cpu p50': f(s.cpu.p50), 'cpu p95': f(s.cpu.p95),
      'interval p95': f(s.interval.p95), 'Mtris drawn': f(s.triangles / 1e6), frames: s.frames, 'gpu samples': s.gpuSamples,
    });
  }
  console.log(`${width}x${height}, ${seconds} s per view`);
  console.table(rows);
  if (args.passes && raw[0]?.gpu) {
    const names = [...new Set(raw.flatMap((r) => Object.keys(r.passes)))];
    console.table(names.map((name) => {
      const p = raw.map((r) => r.passes[name]).filter(Boolean);
      return { pass: name, 'mean of p50': f(p.reduce((a, x) => a + x.p50, 0) / p.length), 'worst p95': f(Math.max(...p.map((x) => x.p95))), views: p.length };
    }));
  }
  if (args.out) {
    await mkdir(dirname(args.out), { recursive: true });
    await writeFile(args.out, JSON.stringify({ width, height, date: new Date().toISOString(), params: args.params, results: raw }, null, 1));
  }
  if (game.errors.length) {
    console.error([...new Set(game.errors)].join('\n'));
    process.exitCode = 1;
  }
} finally {
  await game.close();
}
