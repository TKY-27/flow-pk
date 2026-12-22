#!/usr/bin/env node
// One picture per gym situation: the same moments from the side (upper half) and through the runner's eyes (lower half).
//   node tests/anim/review.mjs kong,slide|all [--port 5178] [--frames 8] [--pitch -0.35] [--who noor]
//        [--before 0.35] [--start SECONDS] [--length SECONDS] [--cams side,fp] [--dist 5.2]
import { spawn } from 'node:child_process';
import { mkdir, rm } from 'node:fs/promises';
import { openGame } from '../../tools/browser.mjs';
import { flag, root, run } from '../pursuit/node.mjs';

const wanted = process.argv[2] ?? 'all';
const frames = flag('frames', 8);
const cams = flag('cams', 'side,fp').split(',');
const out = `${root}build/anim/review`;
await mkdir(out, { recursive: true });

// When the interesting part happens comes from the simulation itself.
const windows = [];
await run(async (load) => {
  const { buildGym } = await load('/src/sim/gym.ts');
  const { CollisionWorld } = await load('/src/sim/collision.ts');
  const { Player } = await load('/src/sim/player.ts');
  const { CuePlayer } = await load('/src/sim/replay.ts');
  const gym = buildGym();
  const world = new CollisionWorld();
  world.addChunk('gym', gym.mesh, gym.rods);
  for (const s of gym.situations) {
    if (wanted !== 'all' && !wanted.split(',').includes(s.name)) continue;
    const player = new Player(world, { at: s.spawn, yaw: s.yaw ?? 0 });
    const cues = new CuePlayer(s);
    const times = [];
    for (let i = 0; i < s.seconds * 120; i++) {
      player.step(cues.frame(player.position));
      if (s.expect.includes(player.verb)) times.push(i / 120);
    }
    const from = Math.max(0, flag('start', 0) || (times[0] ?? 1) - flag('before', 0.35));
    const length = flag('length', 0) || Math.min(2.4, Math.max(0.9, (times.at(-1) ?? from + 1) - from + 0.35));
    windows.push({ name: s.name, from, length });
  }
});

const shell = (cmd, args) =>
  new Promise((ok, no) => {
    spawn(cmd, args, { stdio: ['ignore', 'ignore', 'inherit'] }).on('exit', (c) => (c ? no(new Error(`${cmd} failed`)) : ok()));
  });
const shot = (w, cam, i) => `${out}/tmp-${w.name}-${cam}-${String(i).padStart(2, '0')}.png`;

async function film(w, cam) {
  const params = { sit: w.name, cam, from: String(w.from), who: flag('who', 'noor'), hud: '1' };
  if (cam === 'fp') params.pitch = String(flag('pitch', -0.35));
  else params.dist = String(flag('dist', 5.2));
  const game = await openGame({ port: flag('port', 5178), scene: 'anim', params, width: 960, height: 540 });
  try {
    // Drawn at 60 frames a second, so that everything that depends on the frame time behaves as in play.
    const step = Math.max(1, Math.round((w.length / frames) * 60));
    for (let i = 0; i < frames; i++) {
      await game.page.evaluate((n) => window.__flow.advance(n / 60, n), step);
      await game.page.screenshot({ path: shot(w, cam, i) });
    }
    if (game.errors.length) console.error(w.name, cam, [...new Set(game.errors)].slice(0, 3).join('\n'));
  } finally {
    await game.close();
  }
}

const jobs = windows.flatMap((w) => cams.map((cam) => () => film(w, cam)));
const worker = async () => {
  while (jobs.length) await jobs.shift()();
};
await Promise.all([worker(), worker(), worker()]);

for (const w of windows) {
  const inputs = cams.flatMap((cam) => ['-i', `${out}/tmp-${w.name}-${cam}-%02d.png`]);
  const tiles = cams.map((_, i) => `[${i}]scale=640:-1,tile=4x${Math.ceil(frames / 4)}[t${i}]`).join(';');
  const join = cams.length > 1 ? `;${cams.map((_, i) => `[t${i}]`).join('')}vstack=inputs=${cams.length}[all]` : ';[t0]null[all]';
  await shell('ffmpeg', ['-y', '-loglevel', 'error', ...inputs, '-filter_complex', tiles + join, '-map', '[all]', '-frames:v', '1', `${out}/${w.name}.png`]);
  for (const cam of cams) for (let i = 0; i < frames; i++) await rm(shot(w, cam, i));
  console.log(`${out}/${w.name}.png  from ${w.from.toFixed(2)} s, ${w.length.toFixed(2)} s long`);
}
