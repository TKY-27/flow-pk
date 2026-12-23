#!/usr/bin/env node
// Frame times, frame drops and memory at chosen moments of runs, in one page, after background loading has ended.
//   GPU_PRIORITY=3 tools/gpu-lock.sh node tools/play/moments.mjs [--port 5187] [--at hard,novice,3,58;...] [--seconds 6] [--quality high]
//                                                               [--size 1920x1080] [--out FILE.json] [--passes]
import { writeFile } from 'node:fs/promises';
import { openGame, parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
const [width, height] = (args.size ?? '1920x1080').split('x').map(Number);
const moments = (args.at ?? 'normal,expert,2,3;normal,expert,2,30;normal,expert,2,64;hard,novice,3,58;hard,novice,3,68;hard,novice,3,80').split(';').map((m) => m.split(','));
const game = await openGame({ port: args.port && Number(args.port), scene: 'game', width, height, params: { start: 'normal', bot: 'expert', seed: '1', quality: args.quality ?? 'high' } });
const { page, errors } = game;
const rows = [];
try {
  const cdp = await page.context().newCDPSession(page);
  await page.waitForFunction(() => window.__flow.state().timing.textures, null, { timeout: 60000 });
  for (const [difficulty, bot, seed, skip] of moments) {
    const s = await page.evaluate(async ([difficulty, bot, seed, skip]) => {
      const g = window.__game;
      window.__bot(bot);
      g.options.seed = seed;
      const old = g.run;
      window.__flow.play();
      g.ui.phase = 'ended';
      g.ui.start({ type: 'start', difficulty, runner: 'ines' });
      while (g.run === old || !g.run) await new Promise((r) => setTimeout(r, 10));
      for (let i = 0; i < skip * 120 && !g.run.outcome; i++) g.fixed();
      await window.__flow.advance(1, 60);
      window.__flow.play();
      await new Promise((r) => setTimeout(r, 1500)); // what this place needs from the network
      return window.__flow.state();
    }, [difficulty, bot, Number(seed), Number(skip)]);
    const f = await page.evaluate((n) => window.__flow.measure(n), Number(args.seconds ?? 6));
    const e = await page.evaluate(() => window.__flow.state());
    await cdp.send('HeapProfiler.collectGarbage');
    const heap = (await cdp.send('Runtime.getHeapUsage')).usedSize / 1048576;
    const r = (x) => Math.round(x * 10) / 10;
    rows.push({ moment: `${difficulty} ${bot} #${seed} ${skip}s`, verb: s.verb, near: e.units?.filter((u) => u.distance < 40).length, 'gpu p50': r(f.gpu.p50), 'gpu p95': r(f.gpu.p95), 'gpu worst': r(f.gpu.worst), 'cpu p50': r(f.cpu.p50), 'cpu p95': r(f.cpu.p95), 'cpu worst': r(f.cpu.worst), 'interval p95': r(f.interval.p95), frames: f.frames, 'heap MB': Math.round(heap), 'gpu MB': e.stream.gpuMB, late: e.stream.late, ended: e.outcome ?? '' });
    if (args.passes) console.log(rows.at(-1).moment, Object.entries(f.passes).sort((a, b) => b[1].p50 - a[1].p50).slice(0, 9).map(([k, v]) => `${k} ${v.p50.toFixed(1)}`).join(', '), `${(f.triangles / 1e6).toFixed(2)} M triangles`, JSON.stringify(e.units?.filter((u) => u.distance < 60).map((u) => u.distance)));
    if (args.out) await writeFile(args.out, JSON.stringify(rows, null, 1));
  }
  console.table(rows);
  console.log(errors.length ? [...new Set(errors)].slice(0, 6) : 'no console errors');
} finally {
  await game.close();
}
