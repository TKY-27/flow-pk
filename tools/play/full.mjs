#!/usr/bin/env node
// Plays complete runs with a bot in the real game in Chrome, restarts in the same page, and reports outcome, errors, restart times and memory.
//   node tools/play/full.mjs [--port 5187] [--runs 3] [--seed 1] [--difficulty normal] [--skill average] [--quality high]
//                            [--limit 400] [--fps 20] [--size 1280x720] [--shots build/play/full] [--every 5] [--param k=v] [--out file.json]
// Time is simulated, --fps frames per simulated second, so a run takes less than real time. `--live` plays in real time
// instead and measures frame times (use it under tools/gpu-lock.sh).
import { mkdir, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { openGame, parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
const runs = Number(args.runs ?? 1);
const fps = Number(args.fps ?? 20);
const limit = Number(args.limit ?? 400);
const [width, height] = (args.size ?? '1280x720').split('x').map(Number);
if (args.shots) await mkdir(args.shots, { recursive: true });

const game = await openGame({
  port: args.port && Number(args.port), scene: 'game', width, height,
  params: { start: args.difficulty ?? 'normal', bot: args.skill ?? 'average', seed: String(args.seed ?? 1), ...(args.quality && { quality: args.quality }), ...args.params },
});
const { page, errors } = game;
const reports = [];
try {
  const cdp = await page.context().newCDPSession(page);
  const heap = async () => {
    await cdp.send('HeapProfiler.collectGarbage');
    return (await cdp.send('Runtime.getHeapUsage')).usedSize / 1048576;
  };
  const gpu = () => page.evaluate(() => {
    const info = window.__game.app.renderer.info.memory;
    return { geometries: info.geometries, textures: info.textures, nodes: document.querySelectorAll('*').length };
  });
  for (let i = 0; i < runs; i++) {
    const began = Date.now();
    let state;
    let shots = 0;
    let frames = null;
    if (args.live) {
      // One long measurement would hide where the time goes; pieces of ten seconds say what was happening.
      frames = [];
      while (!(state = await page.evaluate(() => window.__flow.state())).outcome && state.seconds < limit) {
        const f = await page.evaluate(() => window.__flow.measure(10));
        const s = await page.evaluate(() => window.__flow.state());
        frames.push({ at: Math.round(s.seconds ?? 0), alarm: s.alarm, units: s.units?.length ?? 0, scale: s.scale, frames: f.frames, interval: f.interval, cpu: f.cpu, gpu: f.gpu, triangles: f.triangles });
      }
    } else {
      while (true) {
        state = await page.evaluate(async ([seconds, n]) => {
          await window.__flow.advance(seconds, n);
          return window.__flow.state();
        }, [2, 2 * fps]);
        if (args.shots && state.seconds >= shots * Number(args.every ?? 5)) await page.screenshot({ path: join(args.shots, `run${i}-${String(shots++).padStart(3, '0')}.jpg`), type: 'jpeg', quality: 85 });
        if (state.outcome || state.seconds > limit) break;
      }
      if (args.shots) await page.screenshot({ path: join(args.shots, `run${i}-end.jpg`), type: 'jpeg', quality: 85 });
      // A few seconds of what comes after.
      await page.evaluate(() => window.__flow.advance(3, 40));
      if (args.shots) await page.screenshot({ path: join(args.shots, `run${i}-after.jpg`), type: 'jpeg', quality: 85 });
    }
    const memory = { heapMB: Math.round((await heap()) * 10) / 10, ...(await gpu()) };
    // Restart as the interface does and wait until the first tick has been taken.
    const restart = await page.evaluate(async () => {
      const t0 = performance.now();
      const before = window.__game.run;
      window.__game.ui.start({ type: 'restart' });
      window.__flow.play();
      while (window.__game.run === before || !window.__game.run || window.__game.run.hunt.tick === 0) await new Promise((r) => requestAnimationFrame(r));
      return { total: Math.round(performance.now() - t0), reset: Math.round(window.__game.restarted) };
    });
    const { outcome, seconds, position, verb, act, toGoal, health, result, dialogue, timing } = state;
    const r = { run: i, outcome: outcome ?? 'time', seconds: Math.round(seconds), position, verb, act, toGoal: Math.round(toGoal), health, dialogue, wall: Math.round((Date.now() - began) / 1000), memory, restart, ...(i === 0 && { timing }), ...(frames && { frames }), result: result && { ...result, route: result.route.length } };
    reports.push(r);
    const { frames: _, ...line } = r;
    console.log(JSON.stringify(line));
    for (const f of frames ?? []) console.log(`  ${String(f.at).padStart(4)} s ${f.alarm} ${f.units} people, scale ${f.scale.toFixed(2)}: ${f.frames} frames, interval p50 ${f.interval.p50.toFixed(1)} p95 ${f.interval.p95.toFixed(1)} worst ${f.interval.worst.toFixed(0)}, cpu p95 ${f.cpu.p95.toFixed(1)} worst ${f.cpu.worst.toFixed(0)}, gpu p50 ${f.gpu?.p50.toFixed(1)} p95 ${f.gpu?.p95.toFixed(1)}, ${(f.triangles / 1e6).toFixed(2)} M tris`);
  }
  if (errors.length) {
    console.log(`Console errors (${errors.length}):\n${[...new Set(errors)].slice(0, 12).join('\n')}`);
    process.exitCode = 1;
  } else console.log('No console errors');
  if (args.out) {
    await mkdir(dirname(args.out), { recursive: true });
    await writeFile(args.out, JSON.stringify({ reports, errors }, null, 1));
  }
} finally {
  await game.close();
}
