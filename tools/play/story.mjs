#!/usr/bin/env node
// A bot plays one run as a person gets it: intro, turn at the hospital, landing on the tower, extraction, score, and the start of the next run. Pictures of all of it.
//   node tools/play/story.mjs --port 5188 [--seed 2] [--difficulty normal] [--skill expert] [--runner ines] [--out build/play/story]
//                             [--fps 15] [--every 20] [--limit SECONDS] [--lang en] [--url http://127.0.0.1:5189]  (a served release)
// Films and the turn are photographed every 2 s, the run between them every --every seconds. File names: what, seconds of the run.
import { mkdir } from 'node:fs/promises';
import { openGame, parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
const out = args.out ?? 'build/play/story';
const fps = Number(args.fps ?? 15);
await mkdir(out, { recursive: true });
const game = await openGame({
  port: args.port && Number(args.port), url: args.url, scene: args.url ? undefined : 'game', width: 1280, height: 720, timeout: 180000,
  params: { auto: '0', start: args.difficulty ?? 'normal', bot: args.skill ?? 'expert', runner: args.runner ?? 'ines', seed: String(args.seed ?? 2), quality: args.quality ?? 'high', set: `lang:${args.lang ?? 'en'}` },
});
const { page, errors } = game;
let n = 0;
const shot = (what, t) => page.screenshot({ path: `${out}/${String(n++).padStart(3, '0')}-${what}-${Math.round(t)}.jpg`, type: 'jpeg', quality: 82 });
try {
  await page.waitForFunction(() => window.__game?.run && window.__game.timing.props, null, { timeout: 120000 });
  let clock = 0;
  let last = -1e9;
  let turnAt = -1;
  let overAt = -1;
  let stuck = 0;
  while (clock < Number(args.limit ?? 1300)) {
    const s = await page.evaluate(async (frames) => {
      const g = window.__game;
      await window.__flow.advance(1, frames);
      if (g.state === 'paused') g.ui.key?.('pause'); // a headless window has no pointer to lose, but may lose focus
      const r = g.run;
      const p = r?.player.position;
      return { state: g.state, film: g.stage.active, seconds: r?.seconds ?? 0, outcome: r?.outcome ?? null, heli: r?.hunt.helicopter.state, act: r?.hunt.act, p: p && [p.x, p.y, p.z].map((v) => Math.round(v * 10) / 10), screen: document.querySelector('.ui')?.dataset.screen ?? null, near: r?.hunt.units.filter((u) => u.present && Math.hypot(u.com.x - p.x, u.com.z - p.z) < 25).length };
    }, fps);
    clock++;
    if (s.heli === 'waved-off' && turnAt < 0) turnAt = clock;
    const what = s.film ? (s.outcome ? s.outcome : 'intro') : turnAt > 0 && clock - turnAt < 16 ? 'turn' : s.heli === 'landing' || s.heli === 'waiting' ? 'landing' : s.outcome ? 'end' : 'run';
    if (clock - last >= (what === 'run' ? Number(args.every ?? 20) : 2) || (s.outcome && overAt < 0)) {
      await shot(what, s.seconds);
      last = clock;
      if (what === 'run') console.log(`${Math.round(s.seconds)} s act ${s.act} ${s.p} near ${s.near}`);
    }
    if (s.state === 'paused' && ++stuck > 3) throw new Error('the game paused itself');
    if (s.outcome && overAt < 0) {
      overAt = clock;
      console.log(`${s.outcome} after ${Math.round(s.seconds)} s at ${s.p}, act ${s.act}`);
    }
    if (overAt > 0 && !s.film && clock - overAt > 4) {
      await page.waitForTimeout(1500);
      await shot(s.screen ?? 'dead', s.seconds);
      // And once more, as `R` or "Run again" does it.
      await page.evaluate(async () => { const old = window.__game.run; window.__game.ui.start({ type: 'restart' }); window.__flow.play(); while (window.__game.run === old || !(window.__game.run?.hunt.tick > 0)) await new Promise((r) => setTimeout(r, 20)); await window.__flow.advance(0.5, 20); });
      await shot('again', 0);
      break;
    }
  }
  console.log(`${n} pictures; ${errors.length ? [...new Set(errors)].slice(0, 6).join(' | ') : 'no console errors'}`);
} finally {
  await game.close();
}
