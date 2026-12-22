#!/usr/bin/env node
// Real footage above the game at the same moments around a contact. For judging only: the footage is not ours, so the
// pictures stay in build/. `--game` writes the lower rows alone, for docs/evidence.
//   node tests/anim/compare.mjs kong,cat-leap|all [--port 5172] [--pitch -0.17] [--tag now] [--game]
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdir, readFile, rm } from 'node:fs/promises';
import { openGame } from '../../tools/browser.mjs';
import { flag, has, root, run } from '../pursuit/node.mjs';

/** Situation: clip and second of the first contact, limb it is counted from, moments in ms around it. */
const HANDS = [-330, -200, -100, 0, 65, 130, 230, 400];
const TAKES = {
  kong: ['z8GxN8DoJbw', 67.92, 'Hand', HANDS],
  'speed-vault': ['LUjR7gWmBvY', 22.27, 'Hand', HANDS],
  'dash-vault': [null, 0, 'Hand', HANDS],
  'lazy-vault': [null, 0, 'Hand', HANDS],
  mantle: ['LUjR7gWmBvY', 37.72, 'Hand', [-250, -130, -60, 0, 100, 200, 350, 550]],
  'cat-leap': ['LUjR7gWmBvY', 28.42, 'Hand', [-600, -400, -230, -100, 0, 80, 200, 500]],
  'climb-up': ['LUjR7gWmBvY', 29.1, 'climb-up', [0, 200, 330, 450, 600, 900, 1200, 1600], 'cat-leap'],
  'wall-climb': ['LUjR7gWmBvY', 100.05, 'Hand', [-500, -350, -200, -100, 0, 100, 300, 700]],
  'far-gap-drop': ['LUjR7gWmBvY', 57.76, 'Hand', [-300, -170, -60, 0, 80, 150, 250, 450]],
  'drop-roll': ['LUjR7gWmBvY', 49.68, 'Hand', [-300, -130, 0, 130, 280, 430, 600, 850]],
  'hard-landing': ['LUjR7gWmBvY', 96.3, 'Hand', [-300, -130, -60, 0, 100, 250, 450, 800]],
  pipe: ['dtQ5OgTJLNk', 98.95, 'Hand', [-300, -100, 0, 300, 700, 1100, 1500, 2000]],
  precision: ['LUjR7gWmBvY', 73.62, 'Foot', [-600, -450, -300, -150, 0, 150, 300, 500]],
  balance: ['LUjR7gWmBvY', 76.6, 'balance', [0, 130, 260, 390, 520, 650, 780, 910]],
  sprint: ['LUjR7gWmBvY', 44.3, 'sprint', [0, 90, 180, 270, 360, 450, 540, 630]],
  'steady-run': ['LUjR7gWmBvY', 38.6, 'run', [900, 990, 1080, 1170, 1260, 1350, 1440, 1530]],
  slide: [null, 0, 'slide', [-150, 0, 150, 300, 450, 600, 800, 1000]],
  underbar: [null, 0, 'Hand', HANDS],
  'bar-swing': [null, 0, 'Hand', [-330, -200, -100, 0, 130, 260, 400, 550]],
  ladder: [null, 0, 'Hand', [-300, -100, 0, 200, 500, 800, 1100, 1500]],
  jump: [null, 0, 'jump', [0, 100, 200, 300, 400, 500, 600, 700], 'gap'],
  strides: [null, 0, 'stride', [0, 100, 200, 300, 400, 500, 600, 700]],
  'wall-run': [null, 0, 'wall-run', [-100, 0, 100, 200, 300, 400, 500, 650]],
  'shimmy-corner': [null, 0, 'shimmy', [0, 130, 260, 390, 520, 650, 780, 910]],
};
const wanted = (process.argv[2] ?? 'all') === 'all' ? Object.keys(TAKES) : process.argv[2].split(',');
const out = `${root}build/one/compare`;
await mkdir(out, { recursive: true });

const zero = {};
await run(async (load) => {
  const { buildGym } = await load('/src/sim/gym.ts');
  const { CollisionWorld } = await load('/src/sim/collision.ts');
  const { Player } = await load('/src/sim/player.ts');
  const { CuePlayer } = await load('/src/sim/replay.ts');
  const gym = buildGym();
  const world = new CollisionWorld();
  world.addChunk('gym', gym.mesh, gym.rods);
  for (const name of wanted) {
    const [, , mark, , lane = name] = TAKES[name];
    const s = gym.situations.find((x) => x.name === lane);
    const player = new Player(world, { at: s.spawn, yaw: s.yaw ?? 0 });
    const cues = new CuePlayer(s);
    let flying = false;
    for (let i = 0; i < s.seconds * 120 && zero[name] === undefined; i++) {
      player.step(cues.frame(player.position));
      const { contacts, verb } = player.snapshot();
      flying ||= verb === s.expect[0];
      const limbs = [contacts[`left${mark}`], contacts[`right${mark}`]];
      if (limbs[0] ? limbs.some((c) => c.active) && (mark === 'Hand' || (flying && player.mode === 'ground')) : verb === mark) zero[name] = i / 120;
    }
  }
});

const shell = (args) => new Promise((ok, no) => spawn('ffmpeg', ['-y', '-loglevel', 'error', ...args], { stdio: ['ignore', 'ignore', 'inherit'] }).on('exit', (c) => (c ? no(new Error('ffmpeg')) : ok())));
const sources = JSON.parse(await readFile(`${root}tools/reference/motion/clips.json`, 'utf8'));
async function film(name) {
  const [clip, t0, , moments, lane = name] = TAKES[name];
  if (zero[name] === undefined) return console.error(`${name}: the contact never happened`);
  const from = Math.max(0, zero[name] + moments[0] / 1000 - 0.5);
  const game = await openGame({ port: flag('port', 5172), scene: 'anim', params: { sit: lane, cam: 'fp', from: String(from), pitch: String(flag('pitch', -0.17)), head: flag('head', 'comfortable') }, width: 640, height: 360 });
  let shown = 0;
  for (const [i, ms] of moments.entries()) {
    const n = Math.round((zero[name] - from + ms / 1000) * 60);
    if (n > shown) await game.page.evaluate((k) => window.__flow.advance(k / 60, k), n - shown);
    shown = n;
    await game.page.screenshot({ path: `${out}/g-${name}-${i}.png` });
  }
  if (game.errors.length) console.error(name, game.errors[0]);
  await game.close();
  const kind = sources.find((c) => c.id === clip)?.kind;
  const file = clip && !has('game') ? `${root}reference/media/motion/${kind}_${clip}.mp4` : null;
  const real = file && existsSync(file);
  if (real) await Promise.all(moments.map((ms, i) => shell(['-ss', String(t0 + ms / 1000), '-i', file, '-frames:v', '1', `${out}/r-${name}-${i}.png`])));
  const row = (k) => ['-i', `${out}/${k}-${name}-%d.png`];
  const tile = (i, o) => `[${i}]scale=240:135:force_original_aspect_ratio=increase,crop=240:135,tile=${moments.length}x1:padding=2[${o}]`;
  await shell([...(real ? row('r') : []), ...row('g'), '-filter_complex', real ? `${tile(0, 'a')};${tile(1, 'b')};[a][b]vstack[o]` : tile(0, 'o'), '-map', '[o]', '-frames:v', '1', `${out}/${name}-${flag('tag', 'now')}.png`]);
  for (let i = 0; i < moments.length; i++) await Promise.all(['r', 'g'].map((k) => rm(`${out}/${k}-${name}-${i}.png`, { force: true })));
}
const jobs = [...wanted];
await Promise.all([0, 1, 2].map(async () => { while (jobs.length) await film(jobs.shift()); }));
await shell([...wanted.flatMap((n) => ['-i', `${out}/${n}-${flag('tag', 'now')}.png`]), ...(wanted.length > 1 ? ['-filter_complex', `vstack=inputs=${wanted.length}`] : []), '-q:v', '3', `${out}/sheet-${flag('tag', 'now')}.jpg`]);
console.log(`${out}/sheet-${flag('tag', 'now')}.jpg: ${wanted.join(', ')} from top to bottom`);
