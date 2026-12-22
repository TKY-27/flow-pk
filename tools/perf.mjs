#!/usr/bin/env node
// Frame timing per viewpoint. Run it through tools/gpu-lock.sh so other jobs do not distort it.
import { openGame, parseArgs } from './browser.mjs';

const args = parseArgs(process.argv.slice(2));
if (args.help) {
  console.log(`tools/gpu-lock.sh node tools/perf.mjs [--scene NAME] [--port N] [--param k=v] [--size WxH]
  [--seconds N per view, default 4] [--random N --seed S | all named views]
Runs without vsync, so the numbers are the true cost of a frame rather than the display interval.`);
  process.exit(0);
}
const [width, height] = (args.size ?? '1920x1080').split('x').map(Number);
const game = await openGame({ port: args.port && Number(args.port), scene: args.scene, params: args.params, width, height });
try {
  const views = args.random
    ? await game.page.evaluate(([n, s]) => window.__flow.randomViews(n, s), [Number(args.random), Number(args.seed ?? 1)])
    : await game.page.evaluate(() => window.__flow.views());
  const rows = [];
  for (const [i, view] of views.entries()) {
    await game.page.evaluate((v) => window.__flow.setView(v), view);
    await game.page.evaluate(() => window.__flow.measure(1)); // warm-up: pipelines, streaming
    const s = await game.page.evaluate((t) => window.__flow.measure(t), Number(args.seconds ?? 4));
    rows.push({ view: view.name ?? `random ${i}`, ...Object.fromEntries(Object.entries(s).map(([k, v]) => [k, Number(v.toFixed(2))])) });
  }
  console.log(`${width}x${height}`);
  console.table(rows);
  if (game.errors.length) {
    console.error([...new Set(game.errors)].join('\n'));
    process.exitCode = 1;
  }
} finally {
  await game.close();
}
