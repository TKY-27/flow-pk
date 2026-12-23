#!/usr/bin/env node
// What a player gets for pressing jump at a gap: share of presses, 1 to 5 m before the edge, that end on the far roof.
//   node tests/sim/gaps.mjs [--assist full] [--set JUMP.running=4.2,FORCE.leg=80]
import { flag, run } from '../pursuit/node.mjs';

await run(async (load) => {
  const { worldOf } = await load('/tests/sim/envelope.ts');
  const { Player } = await load('/src/sim/player.ts');
  const { ASSIST, NO_INPUT } = await load('/src/sim/contract.ts');
  const { MAT } = await load('/src/sim/gym.ts');
  const tuning = await load('/src/sim/tuning.ts');
  for (const kv of flag('set', '').split(',').filter(Boolean)) {
    const [path, value] = kv.split('=');
    const [group, key] = path.split('.');
    tuning[group][key] = Number(value);
  }
  const assist = ASSIST[flag('assist', 'full')];
  const RUN = 14;
  for (const rise of [-2, 0, 0.6, 1.2]) for (const wall of [0, 0.6, 0.95]) {
    const row = [];
    for (const gap of [3, 4, 5, 6, 7]) {
      const world = worldOf((g) => {
        g.block(-8, 8, -20, 0, 6, -RUN, MAT.concrete);
        if (wall) g.block(-8, 8, 0, wall, -RUN + 0.3, -RUN, MAT.concrete);
        g.block(-8, 8, -20, rise, -RUN - gap, -RUN - gap - 30, MAT.concrete);
        if (wall) g.block(-8, 8, rise, rise + wall, -RUN - gap, -RUN - gap - 0.3, MAT.concrete);
      });
      let feet = 0, tries = 0, fell = 0;
      for (let d = 1; d <= 5; d += 0.5) for (const slow of [0, 5]) {
        const p = new Player(world, { at: { x: 0, y: 0, z: -slow }, yaw: 0, seed: 1 + d * 2, assist });
        let at = -1;
        for (let t = 0; t < 7 * 120; t++) {
          const z = -p.position.z;
          if (at < 0 && z > RUN - d - (wall ? 0.3 : 0)) at = t;
          // A person holds the key for a third of a second, and presses again when nothing came of it or while hanging.
          const again = at >= 0 && t - at > 90 && (p.mode === 'hang' || p.mode === 'ground') && z < RUN + gap + 0.5 && (t - at) % 90 < 30;
          const over = z > RUN + gap + 1.5 && p.mode !== 'hang';
          p.step({ ...NO_INPUT, moveY: over ? 0 : 1, sprint: !over, pitch: -0.1, jump: !over && ((at >= 0 && t - at < 40) || again) });
        }
        tries++;
        if (p.position.y < rise - 3) fell++;
        else if (-p.position.z > RUN + gap) feet++;
      }
      row.push(`${gap} m ${String(Math.round((100 * feet) / tries)).padStart(3)}%${fell ? ` (${Math.round((100 * fell) / tries)}% fall)` : ''}`.padEnd(19));
    }
    console.log(`rise ${String(rise).padStart(4)}  parapet ${String(wall).padEnd(4)}  ${row.join(' ')}`);
  }
});
