#!/usr/bin/env node
// What moves cost the player (rule 2 of docs/FUN.md), how drops land and what a wall does: node tests/sim/flow-run.mjs
import { run } from '../pursuit/node.mjs';

const line = (o) => Object.entries(o).map(([k, v]) => `${k} ${typeof v === 'number' ? (Math.abs(v) >= 20 ? v.toFixed(0) : v.toFixed(2)) : v}`).join('  ');
await run(async (load) => {
  const { drop, kept, wall } = await load('/tests/sim/flow.ts');
  for (const v of ['step-vault', 'speed-vault', 'deep-vault', 'kong', 'roll', 'slide']) console.log(line(kept(v)));
  for (const h of [0.75, 1.5, 2, 2.2, 2.4, 2.8, 3.4, 3.9, 4.4, 6]) console.log(`drop ${h.toFixed(2)}  ${line(drop(h))}`);
  for (const h of [2.4, 3.9]) console.log(`drop ${h.toFixed(2)} rolled  ${line(drop(h, undefined, true))}`);
  console.log(`wall, sprint  ${line(wall())}`);
  console.log(`wall, run  ${line(wall({ moveY: 1 }))}`);
});
