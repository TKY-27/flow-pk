#!/usr/bin/env node
// The films inside the real game, as a person starts them. Steps the clock frame by frame and measures the hand-over.
//   node tools/cinema-play.mjs [--port N] [--skip SECONDS] [--fps 60] [--out DIR]
import { mkdir, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { openGame, parseArgs } from './browser.mjs';

const args = parseArgs(process.argv.slice(2));
const out = args.out ?? 'build/cinema/play';
const fps = Number(args.fps ?? 60);
const skip = args.skip === undefined ? null : Number(args.skip);
await mkdir(out, { recursive: true });
const game = await openGame({ port: args.port && Number(args.port), scene: 'game', params: { auto: '0', quality: args.quality ?? 'low', seed: '5' }, width: 640, height: 360, timeout: 90000 });
const { page, errors } = game;
/** Camera, runner and stage at this frame. */
const look = () =>
  page.evaluate(() => {
    const g = window.__game;
    const c = g.app.camera;
    const p = g.run?.player;
    return { t: g.stage?.playing?.time ?? null, active: g.stage.active, black: g.flow.optics.fade ?? 0, cam: c.position.toArray(), yaw: c.rotation.y, pitch: c.rotation.x, roll: c.rotation.z, fov: c.fov,
      pos: p ? [p.position.x, p.position.y, p.position.z] : null, speed: p ? Math.hypot(p.velocity.x, p.velocity.z) : 0, line: g.dialogue?.state().line ?? null, scene: g.dialogue?.state().scene ?? null };
  });
const step = (n = 1) => page.evaluate(([s, k]) => window.__flow.advance(s, k), [n / fps, n]);
try {
  await page.waitForFunction(() => window.__game.stage.ahead?.get('intro') !== undefined, null, { timeout: 60000 }).catch(() => console.log('note: the intro was not prepared behind the title'));
  await page.waitForTimeout(1500);
  const began = Date.now();
  await page.evaluate(() => window.__game.send({ type: 'start', difficulty: 'normal', runner: window.__game.memoryRunner() }));
  await page.waitForFunction(() => window.__game.stage.playing?.ready, null, { timeout: 90000 });
  console.log(`film ready ${Date.now() - began} ms after the command`);
  const log = [];
  let s = await look();
  const shots = [];
  while (s.active && log.length < 90 * fps) {
    // Fast to the parts that matter, frame by frame through them.
    const slow = s.t !== null && s.t > (args.from ? Number(args.from) : 58);
    await step(slow || skip !== null ? 1 : 6);
    s = await look();
    log.push(s);
    if (skip !== null && s.t !== null && s.t >= skip && !log.skipped) {
      log.skipped = log.length;
      await page.evaluate(() => window.__game.send({ type: 'skip' }));
      s = await look();
      console.log(`skipped at ${skip} s: now at ${s.t?.toFixed(2)} s, line ${s.line ?? '-'}, runner at ${s.pos.map((v) => v.toFixed(2))}`);
    }
  }
  const end = log.length;
  console.log(`film ended: active ${s.active}, line still playing: ${s.line}, runner at ${s.pos.map((v) => v.toFixed(2))}, speed ${s.speed.toFixed(2)}`);
  // The player takes over: forward and sprint from the first frame.
  await page.screenshot({ path: join(out, 'end.png') });
  await page.evaluate(() => window.__flow.input({ moveY: 1, sprint: true }));
  for (let i = 0; i < fps * 1.5; i++) {
    await step();
    s = await look();
    log.push(s);
    if (i % Math.round(fps / 2) === 0) shots.push(await page.screenshot({ path: join(out, `after-${i}.png`) }));
  }
  const wrap = (a) => a - 2 * Math.PI * Math.round(a / (2 * Math.PI));
  const worst = (from, to) => {
    const m = { move: 0, turn: 0, tilt: 0, fov: 0 };
    for (let i = Math.max(1, from); i < Math.min(to, log.length); i++) {
      const [a, b] = [log[i - 1], log[i]];
      m.move = Math.max(m.move, Math.hypot(...b.cam.map((v, k) => v - a.cam[k])));
      m.turn = Math.max(m.turn, Math.abs(wrap(b.yaw - a.yaw)));
      m.tilt = Math.max(m.tilt, Math.abs(b.pitch - a.pitch), Math.abs(b.roll - a.roll));
      m.fov = Math.max(m.fov, Math.abs(b.fov - a.fov));
    }
    return `head ${(m.move * 100).toFixed(2)} cm, pan ${((m.turn * 180) / Math.PI).toFixed(2)} deg, tilt or roll ${((m.tilt * 180) / Math.PI).toFixed(2)} deg, lens ${m.fov.toFixed(3)} deg`;
  };
  console.log(`largest step between two frames at ${fps} fps`);
  console.log(`  last second of the film:        ${worst(end - fps, end - 1)}`);
  console.log(`  the frame of the hand-over:     ${worst(end - 1, end + 1)}`);
  console.log(`  first 1.5 s with sprint held:   ${worst(end + 1, log.length)}`);
  console.log(`  speed after 0.1, 0.4, 1, 1.5 s: ${[0.1, 0.4, 1, 1.45].map((t) => log[Math.min(log.length - 1, end + Math.round(t * fps))].speed.toFixed(2)).join(', ')} m/s`);
  await writeFile(join(out, 'log.json'), JSON.stringify(log));
  if (errors.length) console.log(`console errors:\n${[...new Set(errors)].join('\n').slice(0, 1200)}`);
} finally {
  await game.close();
}
