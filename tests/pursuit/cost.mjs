#!/usr/bin/env node
// Cost of the hunt per tick with a full field: 14 people and a drone after a running bot. Run it under tools/gpu-lock.sh.
//   tools/gpu-lock.sh node tests/pursuit/cost.mjs [--seconds 60] [--units 14] [--city [--slice]]
import { flag, place, run } from './node.mjs';

await run(async (load) => {
  const { Player } = await load('/src/sim/player.ts');
  const { Hunt } = await load('/src/sim/pursuit/hunt.ts');
  const { RunnerBot, SKILLS } = await load('/src/sim/pursuit/bot.ts');
  const all = [];
  const parts = { snapshot: 0, snapshots: 0 };
  for (const seed of [1, 2, 3]) {
    const here = await place(load);
    const player = new Player(here.world, { at: here.spawn, seed, yaw: -1.57 });
    const h = new Hunt({ world: here.world, player, map: here.map, seed, difficulty: 'hard', sites: here.sites, layout: { lines: here.lines, panes: here.panes } });
    const bot = new RunnerBot(h, SKILLS.average, seed);
    const { grid } = here.map;
    h.runnerHealth.hurt = () => {};
    h.finish = () => {};
    const fill = () => {
      // Keep the field full and close, which play never does for long.
      for (let tries = 0; h.units.filter((u) => u.able).length < flag('units', 14) && tries < 200; tries++) {
        const a = h.rng.range(0, 6.28), r = h.rng.range(14, 60), p = player.position;
        const c = grid.near({ x: p.x + Math.cos(a) * r, y: p.y, z: p.z + Math.sin(a) * r }, 2, 4, 12);
        if (c < 0) continue;
        const u = h.join(tries % 3 ? 'interceptor' : 'warden', c, 'stair', 0);
        u.alert = 1;
      }
      for (const u of [...h.units]) if (u.out && h.units.length > flag('units', 14) + 4) h.units.splice(h.units.indexOf(u), 1);
    };
    while (h.seconds < flag('seconds', 60)) {
      if (h.tick % 60 === 0) fill();
      const { input, action } = bot.frame();
      const t = performance.now();
      h.step(input, action);
      if (h.tick > 240) all.push(performance.now() - t);
      if (h.tick % 2 === 0) {
        const s = performance.now();
        h.snapshot();
        parts.snapshot += performance.now() - s;
        parts.snapshots++;
      }
      h.drain();
      if (player.dead || player.position.y < grid.bounds.min.y - 5) break;
    }
  }
  all.sort((a, b) => a - b);
  const at = (q) => all[Math.min(all.length - 1, Math.floor(all.length * q))].toFixed(3);
  console.log(`${all.length} ticks with ${flag('units', 14)} active: mean ${(all.reduce((a, b) => a + b, 0) / all.length).toFixed(3)} ms, p50 ${at(0.5)}, p95 ${at(0.95)}, p99 ${at(0.99)}, p99.9 ${at(0.999)}, worst ${at(1)}; snapshot ${(parts.snapshot / parts.snapshots).toFixed(3)} ms`);
});
