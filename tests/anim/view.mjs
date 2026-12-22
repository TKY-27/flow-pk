#!/usr/bin/env node
// Where hands and shoes are in the picture, without a browser.
//   node tests/anim/view.mjs all [--gaze -10]              share of each verb with a hand, both hands, a shoe in view
//   node tests/anim/view.mjs kong --line [--every 2]       the same moment by moment, around the first hand contact
import { readFile } from 'node:fs/promises';
import { flag, has, root, run } from '../pursuit/node.mjs';

const wanted = (process.argv[2] ?? 'all').split(',');
await run(async (load) => {
  const { play, rigOf } = await load('/tests/anim/probe.ts');
  const { buildGym } = await load('/src/sim/gym.ts');
  const { CollisionWorld } = await load('/src/sim/collision.ts');
  const { Player } = await load('/src/sim/player.ts');
  const { CuePlayer } = await load('/src/sim/replay.ts');
  const rig = rigOf(await readFile(`${root}src/character/assets/noor.glb`));
  const gym = buildGym();
  const world = new CollisionWorld();
  world.addChunk('gym', gym.mesh, gym.rods);
  const verbs = {};
  for (const s of gym.situations) {
    if (wanted[0] !== 'all' && !wanted.includes(s.name)) continue;
    const player = new Player(world, { at: s.spawn, yaw: s.yaw ?? 0 });
    const cues = new CuePlayer(s);
    const { sights } = play(world, rig, player, (p) => cues.frame(p.position), s.seconds, 60, (flag('gaze', -10) * Math.PI) / 180);
    for (const f of sights) {
      const v = (verbs[f.verb] ??= { frames: 0, one: 0, both: 0, shoe: 0, held: 0, heldSeen: 0 });
      const n = f.hands.filter((h) => h.inside).length;
      v.frames++;
      v.one += n > 0;
      v.both += n > 1;
      v.shoe += f.shoes.some((h) => h.inside);
      if (f.hands.some((h) => h.active)) {
        v.held++;
        v.heldSeen += f.hands.some((h) => h.active && h.inside);
      }
    }
    // Around the first touch: how long before it a hand is in the picture, and how long after.
    const t0 = sights.find((f) => f.hands.some((h) => h.active))?.at;
    if (t0 !== undefined) {
      const near = (n) => sights.filter((f) => f.hands.filter((h) => h.inside).length >= n);
      const before = (n) => (near(n).filter((f) => f.at >= t0 - 0.5 && f.at < t0).length * 1000) / 60;
      const after = (n) => (near(n).filter((f) => f.at >= t0 && f.at < t0 + 0.5).length * 1000) / 60;
      console.log(`${s.name.padEnd(15)} touch ${t0.toFixed(2)} s   in view before: one ${before(1).toFixed(0)} both ${before(2).toFixed(0)} ms   after: one ${after(1).toFixed(0)} both ${after(2).toFixed(0)} ms (of 500)`);
      if (has('line')) {
        const spot = (h) => `${h.inside ? '#' : ' '}${h.x.toFixed(2).padStart(6)}${h.y.toFixed(2).padStart(6)} ${h.active ? `HOLD${h.miss > 0.005 ? '+' + (h.miss * 100).toFixed(0) : '  '}` : h.eta >= 0 ? h.eta.toFixed(2) : '  - '}`;
        sights.filter((f, i) => f.at > t0 - 0.45 && f.at < t0 + flag('after', 0.6) && i % flag('every', 2) === 0)
          .forEach((f) => console.log(`${((f.at - t0) * 1000).toFixed(0).padStart(5)} ${f.verb.padEnd(12)} gaze ${f.gaze.toFixed(0).padStart(4)} | L${spot(f.hands[0])} | R${spot(f.hands[1])} | shoes ${f.shoes.map((h) => (h.inside ? '#' : '.')).join('')}`));
      }
    }
  }
  if (wanted[0] === 'all') for (const [k, v] of Object.entries(verbs).sort()) {
    const p = (a, b) => `${((100 * a) / Math.max(1, b)).toFixed(0)}`.padStart(4);
    console.log(`${k.padEnd(15)} ${String(v.frames).padStart(5)} frames  hand${p(v.one, v.frames)} %  both${p(v.both, v.frames)} %  shoe${p(v.shoe, v.frames)} %  hold in view${v.held ? p(v.heldSeen, v.held) : '   -'} %`);
  }
});
