#!/usr/bin/env node
// Plays the runner by hand from a terminal, half a second at a time: keep a list of moves, see the frames, add the next.
//   node tools/play-sim.mjs --moves build/play/moves.json [--port 5172] [--at X,Y,Z,YAW] [--last 1] [--out build/play]
// moves.json: [{ "s": 0.5, "fwd": 1, "side": 0, "turn": 20, "pitch": -10, "sprint": 1, "jump": 1, "crouch": 0, "back": 0 }, ...]
// `turn` is degrees to the left spread over the move, `pitch` the absolute gaze, `jump` may be [from, to] in seconds.
// The run is simulated from the start every time, so it is exact, and only the last `--last` seconds are drawn, four frames a second.
import { mkdir, readdir, readFile, rm, writeFile } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';
import { openGame, parseArgs } from './browser.mjs';
import { run } from '../tests/pursuit/node.mjs';

const args = parseArgs(process.argv.slice(2));
const out = args.out ?? 'build/play';
await mkdir(out, { recursive: true });
const moves = JSON.parse(await readFile(args.moves, 'utf8'));
const [x, y, z, yaw0] = (args.at ?? '394,28.32,-320.6,-1.5708').split(',').map(Number);
const snapshots = [];
await run(async (load) => {
  const { loadWorld } = await load('/src/sim/load.ts');
  const { Player } = await load('/src/sim/player.ts');
  const { world } = await loadWorld(async (path) => {
    const b = await readFile(new URL(`../build/slice/${path}`, import.meta.url));
    return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength);
  });
  const player = new Player(world, { at: { x, y, z }, yaw: yaw0 });
  let yaw = yaw0;
  let pitch = -0.1;
  let t = 0;
  for (const [i, m] of moves.entries()) {
    const n = Math.round(m.s * 120);
    const from = pitch;
    const to = m.pitch === undefined ? pitch : (m.pitch * Math.PI) / 180;
    player.onRefusal = args.why && i === moves.length - 1 ? (r) => console.log('      ', r) : null;
    const span = (v, k) => (Array.isArray(v) ? k / 120 >= v[0] && k / 120 < v[1] : !!v);
    for (let k = 0; k < n; k++) {
      yaw += ((m.turn ?? 0) * Math.PI) / 180 / n;
      pitch = from + (to - from) * Math.min(1, (k + 1) / Math.min(n, 30));
      player.step({ moveX: m.side ?? 0, moveY: m.fwd ?? 0, yaw, pitch, sprint: !!m.sprint, jump: span(m.jump, k), crouch: span(m.crouch, k), glance: m.back ? 2.45 : 0 });
      t += 1 / 120;
      for (const e of player.drain()) if (['verb', 'landing', 'stumble', 'bump'].includes(e.type) && i >= moves.length - Number(args.show ?? 2)) console.log(t.toFixed(2), e.type, e.verb ?? e.result ?? e.cause ?? '', e.impact?.toFixed(1) ?? (e.type === 'bump' ? e.speed.toFixed(1) : ''));
      if (snapshots.length < Math.floor(t * 60)) snapshots.push(player.snapshot());
    }
  }
  const s = player.snapshot();
  console.log(`t ${t.toFixed(1)}  ${s.mode}/${s.verb}  feet ${s.com.x.toFixed(1)}, ${(s.com.y - 0.98).toFixed(1)}, ${s.com.z.toFixed(1)}  yaw ${((s.viewYaw * 180) / Math.PI).toFixed(0)}  ${Math.hypot(s.velocity.x, s.velocity.z).toFixed(1)} m/s  offer ${s.offer?.verb ?? '-'}`);
});
if (args.why) process.exit(0);
await writeFile(join(out, 'take.json'), JSON.stringify(snapshots));
for (const old of (await readdir(out)).filter((n) => /^f\d+\.png$/.test(n))) await rm(join(out, old));
const last = Number(args.last ?? 1);
const from = Math.max(0, snapshots.length / 60 - last);
const game = await openGame({ port: args.port && Number(args.port), scene: 'slice-run', params: { world: '/build/slice', take: `/${join(out, 'take.json')}`, from: String(from), fov: args.fov ?? '75' }, width: 800, height: 450 });
const n = Math.max(1, Math.round(last * 4));
for (let i = 0; i < n; i++) {
  await game.page.evaluate((s) => window.__flow.advance(s, 1), last / n);
  await game.page.screenshot({ path: join(out, `f${i}.png`) });
}
await game.close();
spawnSync('ffmpeg', ['-y', '-loglevel', 'error', '-start_number', '0', '-i', join(out, 'f%d.png'), '-frames:v', '1', '-vf', `tile=${Math.min(4, n)}x${Math.ceil(n / 4)}`, join(out, 'sheet.png')]);
