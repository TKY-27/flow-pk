#!/usr/bin/env node
// Every film in the real game, one after the other: skip at three moments, restart, the extraction with its last cut on the
// live clock, the failure ending once and only once.   node tools/cinema-check.mjs [--port N] [--calm]
import { openGame, parseArgs } from './browser.mjs';

const args = parseArgs(process.argv.slice(2));
const game = await openGame({ port: args.port && Number(args.port), scene: 'game', params: { auto: '0', quality: 'low', seed: '5' }, width: 480, height: 270, timeout: 90000 });
const { page, errors } = game;
let failed = 0;
const check = (what, ok, detail = '') => {
  if (!ok) failed++;
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${what} ${detail}`);
};
const look = () =>
  page.evaluate(() => {
    const g = window.__game;
    const p = g.run?.player;
    return { state: g.state, film: g.stage.playing?.sequence.name ?? null, t: g.stage.playing?.time ?? null, ready: g.stage.playing?.ready ?? false, fade: g.flow.optics.fade ?? 0, line: g.dialogue?.state().line ?? null,
      at: p ? [p.position.x, p.position.y, p.position.z].map((v) => +v.toFixed(2)) : null, mode: p?.mode, screen: document.querySelector('.ui')?.dataset.screen ?? null, me: g.people?.me?.group.parent !== null, fov: g.app.camera.fov, out: g.run?.outcome ?? null };
  });
const send = (c) => page.evaluate((x) => void window.__game.send(x), c);
/** Lets the clock run in steps of a tenth of a second until something holds. */
const until = async (f, seconds) => {
  let s = await look();
  for (let t = 0; t < seconds && !f(s); t += 0.1) {
    await page.evaluate(() => window.__flow.advance(0.1, 6));
    s = await look();
  }
  return s;
};
const begin = async () => {
  await send({ type: 'start', difficulty: 'normal', runner: 'ines' });
  await page.evaluate(() => window.__flow.play());
  await page.waitForFunction(() => window.__game.stage.playing?.ready, null, { timeout: 60000 });
};
try {
  if (args.calm) {
    await page.evaluate(() => window.__game.ui.set?.({ reducedMotion: 'on' }));
    await page.emulateMedia({ reducedMotion: 'reduce' });
  }
  const ends = [];
  for (const skip of args.calm ? [30] : (args.skips ? args.skips.split(',').map(Number) : [3, 30, 63])) {
    await begin();
    const there = await until((s) => s.t === null || s.t >= Math.min(skip, 59), 70);
    if (skip > 60) await until((s) => s.t === null || s.t >= skip, 10);
    check(`the introduction runs to ${skip} s`, there.film === 'intro', JSON.stringify(there.at));
    await send({ type: 'skip' });
    let s = await look();
    if (skip < 60) check('  a skip goes on at the roof door', s.film === 'intro' && s.t > 60 && s.t < 61, `at ${s.t?.toFixed(2)} s`);
    s = await until((x) => x.film === null, 12);
    check('  control, on the feet, on the roof', s.film === null && s.mode === 'ground' && s.fade === 0 && s.at[1] > 35, `${s.at} line ${s.line}`);
    ends.push(s.at);
    if (skip !== 30) await send({ type: 'quit-to-title' });
  }
  if (!args.calm) check('every way in ends on the same roof', ends.every((e) => Math.hypot(e[0] - ends[0][0], e[2] - ends[0][2]) < 3), JSON.stringify(ends));

  await send({ type: 'restart' });
  await until((s) => s.state === 'run' && s.mode !== undefined, 2);
  let s = await until(() => false, 0.6);
  check('a restart has no film', s.film === null && s.state === 'run', `${s.at} ${s.mode}`);

  // As if the runner had got there: the machine waits, the runner stands beside its right door.
  const board = () => page.evaluate(() => {
    const { run } = window.__game;
    const pad = run.options.course.sites.at(-1).at;
    run.hunt.act = 3;
    run.hunt.helicopter.state = 'waiting';
    run.hunt.helicopter.remaining = 60;
    window.__game.stage.prepare('extraction');
    run.helicopter.step();
    const y = run.helicopter.snapshot().yaw;
    Object.assign(run.player.position, { x: pad.x + Math.cos(y) * 2.4, y: pad.y + 1, z: pad.z - Math.sin(y) * 2.4 });
  });
  await page.evaluate(() => window.__flow.play());
  await board();
  await page.waitForFunction(() => window.__game.stage.ahead?.get('extraction')?.sequence.shots.length > 0 || window.__game.stage.playing?.ready, null, { timeout: 40000 }).catch(() => {});
  await page.evaluate(() => window.__game.run.outcome ?? window.__game.run.hunt.finish('extracted'));
  s = await until((x) => x.film === 'extraction' && x.t !== null && x.t > 39.6, 60);
  check('the extraction runs to its last seconds', s.film === 'extraction', `t ${s.t?.toFixed(1)}`);
  const cut = await page.evaluate(() => new Promise((done) => {
    const g = window.__game;
    const context = g.audio?.context;
    const own = g.audio?.clicks.bind(g.audio);
    let click = null;
    if (own) g.audio.clicks = (who) => { click = context.currentTime; own(who); };
    const began = performance.now();
    window.__flow.play();
    const poll = () => {
      if (g.flow.optics.fade === 1 || performance.now() - began > 6000) return done({ click, black: context?.currentTime ?? null, latency: context ? context.outputLatency || context.baseLatency : null, state: context?.state, fade: g.flow.optics.fade ?? 0 });
      requestAnimationFrame(poll);
    };
    poll();
  }));
  const late = cut.click === null ? NaN : (cut.black - cut.click - 0.27 - cut.latency) * 1000;
  check('black on the second click', cut.fade === 1 && Math.abs(late) < 34, `${late.toFixed(0)} ms from the click at the loudspeaker (sound ${cut.state}, latency ${(cut.latency * 1000).toFixed(0)} ms)`);
  await page.waitForFunction(() => window.__game.stage.playing === null, null, { timeout: 8000 }).catch(() => {});
  await page.waitForTimeout(600);
  s = await look();
  check('  then the score', s.film === null && s.screen === 'score' && s.fade === 0, `state ${s.state}, fade ${s.fade}, film ${s.film}`);

  for (const time of [1, 2]) {
    await send({ type: 'restart' });
    await until((x) => x.state === 'run' && x.out === null, 3);
    await page.evaluate(() => window.__game.run.hunt.finish('caught'));
    await page.evaluate(() => window.__flow.play());
    await page.waitForTimeout(3000);
    s = await look();
    if (time === 1) {
      check('the failure ending plays', s.film === 'failure', `t ${s.t?.toFixed(1)}`);
      s = await until((x) => x.film === null, 26);
      check('  and gives way to "run again"', s.film === null && s.state === 'over' && s.fade === 0, `screen ${s.screen}`);
    } else check('a second failure has no film', s.film === null && s.state === 'over', `screen ${s.screen}`);
  }
  check('no console errors', errors.length === 0, [...new Set(errors)].join(' | ').slice(0, 500));
} finally {
  await game.close();
}
process.exitCode = failed ? 1 : 0;
