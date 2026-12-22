#!/usr/bin/env node
// Play the game by hand from pictures: write what you do next, look at what you saw, go on.
//   node tools/play/hands.mjs --moves build/play/moves.json [--port 5187] [--seed 1] [--difficulty normal] [--frames 6] [--last 1] [--out build/play/hands.jpg]
// moves.json: [{ "for": 0.5, "moveY": 1, "sprint": true, "turn": -20, "pitch": -5, "jump": true }, ...]
//   for: seconds   turn: degrees added to the view over the burst, left positive   pitch: degrees, absolute   the rest as in
//   InputFrame and ActionFrame (moveX, moveY, sprint, jump, crouch, glance, strike, fire, aim, use, reload)
// All bursts are simulated again from the start, which takes a second; the pictures show the last ones (--last N).
import { spawnSync } from 'node:child_process';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { openGame, parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
const moves = JSON.parse(await readFile(args.moves ?? 'build/play/moves.json', 'utf8'));
const shown = Number(args.last ?? 1);
const frames = Number(args.frames ?? 6);
const game = await openGame({ port: args.port && Number(args.port), scene: 'game', width: 960, height: 540, params: { start: args.difficulty ?? 'normal', seed: String(args.seed ?? 1), set: 'lang:en', ...args.params } });
const dir = await mkdtemp(join(tmpdir(), 'hands-'));
try {
  const { page } = game;
  await page.evaluate(async () => {
    const g = window.__game;
    // A new run with the clock stopped, so that the same bursts always give the same pictures.
    g.app.loop.stop();
    const old = g.run;
    g.ui.start({ type: 'restart' });
    while (g.run === old || !g.run) await new Promise((r) => setTimeout(r, 5));
    let yaw = g.course.yaw;
    /** One burst; `draw` renders this many frames of it. */
    window.__burst = async (m, draw) => {
      const { for: seconds = 0.5, turn = 0, pitch = -4, ...held } = m;
      const ticks = Math.round(seconds * 120);
      // Somebody may have pulled the view round in the meantime.
      if (g.run.hunt.holds.length || g.run.hunt.freed) yaw = g.run.hunt.view.yaw;
      const from = yaw;
      for (let i = 0; i < ticks; i++) {
        yaw = from + ((turn * Math.PI) / 180) * Math.min(1, (i + 1) / Math.min(ticks, 40));
        g.scripted = { moveX: 0, moveY: 0, sprint: false, jump: false, crouch: false, glance: 0, ...held, yaw, pitch: (pitch * Math.PI) / 180 };
        if (!draw) g.fixed();
        else await window.__flow.advance(1 / 120, 1);
      }
    };
  });
  for (const m of moves.slice(0, -shown)) await page.evaluate((x) => window.__burst(x, false), m);
  let n = 0;
  await page.evaluate(() => window.__burst({ for: 1 / 120 }, true));
  for (const m of moves.slice(-shown)) {
    const parts = Math.max(1, Math.round(frames / shown));
    for (let i = 0; i < parts; i++) {
      await page.evaluate((x) => window.__burst(x, true), { ...m, for: (m.for ?? 0.5) / parts, turn: (m.turn ?? 0) / parts });
      await page.screenshot({ path: join(dir, `${String(n++).padStart(3, '0')}.jpg`), type: 'jpeg', quality: 88 });
    }
  }
  const out = args.out ?? 'build/play/hands.jpg';
  spawnSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', join(dir, '%03d.jpg'), '-vf', `scale=640:-1,tile=3x${Math.ceil(n / 3)}`, '-frames:v', '1', out], { stdio: 'inherit' });
  const s = await page.evaluate(() => window.__flow.state());
  const deg = (r) => Math.round((r * 180) / Math.PI);
  const p = s.position;
  const bearing = Math.atan2(-(s.goal.position.x - p.x), -(s.goal.position.z - p.z)) - s.yaw;
  console.log(JSON.stringify({ t: s.seconds, at: [p.x, p.y - 0.98, p.z].map((v) => Math.round(v * 10) / 10), speed: Math.round(s.speed * 10) / 10, verb: s.verb, offer: s.offer?.verb ?? null, health: Math.round(s.health * 100), goal: `${Math.round(s.toGoal)} m, ${deg(Math.atan2(Math.sin(bearing), Math.cos(bearing)))} deg left, ${Math.round(s.goal.position.y - p.y + 0.98)} m up`, alarm: s.alarm, near: s.units.filter((u) => u.distance < 40), gun: s.gun?.rounds ?? null, said: s.dialogue?.line, outcome: s.outcome }));
  if (game.errors.length) console.log([...new Set(game.errors)].slice(0, 3));
} finally {
  await game.close();
  await rm(dir, { recursive: true });
}
