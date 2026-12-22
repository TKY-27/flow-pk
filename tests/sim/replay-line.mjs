#!/usr/bin/env node
// Plays the inputs of a recorded line again and prints what the body does.
//   node tests/sim/replay-line.mjs build/lines/after/line-7.json --from 20 --to 30 [--every 0.25] [--why] [--take out.json]
import { readFile, writeFile } from 'node:fs/promises';
import { flag, has, root, run } from '../pursuit/node.mjs';

await run(async (load) => {
  const { loadWorld } = await load('/src/sim/load.ts');
  const { Player } = await load('/src/sim/player.ts');
  const { Playback } = await load('/src/sim/replay.ts');
  const { world } = await loadWorld(async (path) => {
    const b = await readFile(`${root}build/slice/${path}`);
    return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength);
  });
  const { recording } = JSON.parse(await readFile(process.argv[2], 'utf8'));
  const player = new Player(world, recording.options);
  const playback = new Playback(recording);
  const [from, to, every] = [flag('from', 0), flag('to', 1e9), Math.round(flag('every', 0.25) * 120)];
  const snapshots = [];
  let tick = 0;
  for (let input = playback.frame(); input && tick < to * 120; input = playback.frame()) {
    tick++;
    const on = tick >= from * 120;
    player.onRefusal = on && has('why') ? (r) => console.log('          ', r) : null;
    player.step(input);
    const events = player.drain();
    if (!on) continue;
    const t = (tick / 120).toFixed(2).padStart(6);
    for (const e of events) if (e.type === 'verb' || e.type === 'landing' || e.type === 'stumble' || e.type === 'bump') console.log(t, e.type.toUpperCase(), e.verb ?? e.result ?? e.cause ?? '', e.impact?.toFixed(1) ?? e.speed?.toFixed(1) ?? '');
    const s = player.snapshot();
    if (tick % 2 === 0) snapshots.push(s);
    if (tick % every === 0) {
      const f = (x, n = 2) => x.toFixed(n);
      console.log(t, `${s.mode}/${s.verb}`.padEnd(18), `at ${f(s.com.x)}, ${f(s.com.y - 0.98)}, ${f(s.com.z)}`.padEnd(30), `v ${f(Math.hypot(s.velocity.x, s.velocity.z), 1)} ${f(s.velocity.y, 1)}`.padEnd(12), `yaw ${f(input.yaw)} move ${f(input.moveX, 1)} ${f(input.moveY, 1)}${input.sprint ? ' sprint' : ''}${input.jump ? ' JUMP' : ''}${input.crouch ? ' CROUCH' : ''}`);
    }
  }
  if (has('take')) await writeFile(flag('take', ''), JSON.stringify(snapshots, (_, v) => (typeof v === 'number' ? Math.round(v * 1e5) / 1e5 : v)));
});
