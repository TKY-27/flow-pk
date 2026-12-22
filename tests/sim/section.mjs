#!/usr/bin/env node
// Heights along a line through the frozen block, as a runner at X,Z standing at Y would meet them.
//   node tests/sim/section.mjs X,Y,Z YAW [--length 8] [--step 0.1]
import { readFile } from 'node:fs/promises';
import { flag, root, run } from '../pursuit/node.mjs';

await run(async (load) => {
  const { loadWorld } = await load('/src/sim/load.ts');
  const { world } = await loadWorld(async (path) => {
    const b = await readFile(`${root}build/slice/${path}`);
    return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength);
  });
  const [x, y, z] = process.argv[2].split(',').map(Number);
  const yaw = Number(process.argv[3]);
  const dir = { x: -Math.sin(yaw), z: -Math.cos(yaw) };
  let line = '';
  for (let d = 0; d <= flag('length', 8); d += flag('step', 0.1)) {
    const tops = [];
    let from = y + 6;
    for (let i = 0; i < 8; i++) {
      const hit = world.raycast({ x: x + dir.x * d, y: from, z: z + dir.z * d }, { x: 0, y: -1, z: 0 }, from - y + 25);
      if (!hit) break;
      if (hit.face.y > 0) tops.push((hit.point.y - y).toFixed(2));
      from = hit.point.y - 0.04;
    }
    const now = tops.slice(0, 4).join(' ');
    if (now !== line) console.log(d.toFixed(2).padStart(6), now);
    line = now;
  }
  for (const r of world.rodsNear({ x, y: y + 1, z }, 2.5)) console.log('rod', [r.a, r.b].map((p) => `${(p.x - x).toFixed(2)},${(p.y - y).toFixed(2)},${(p.z - z).toFixed(2)}`).join(' to '), 'r', r.radius.toFixed(3));
});
