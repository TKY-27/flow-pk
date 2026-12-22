#!/usr/bin/env node
// Measures the pose engine without a browser.
//   node tests/anim/measure.mjs [situation,situation|all] [--who noor] [--worst N]
//   node tests/anim/measure.mjs --bots 12 --from 100 --seconds 40     random yards the engine has never seen
import { readFile } from 'node:fs/promises';
import { flag, has, root, run } from '../pursuit/node.mjs';

const wanted = process.argv[2] && !process.argv[2].startsWith('--') ? process.argv[2].split(',') : ['all'];
const at = (list, q) => (list.length ? list.toSorted((a, b) => a - b)[Math.min(list.length - 1, Math.floor(q * list.length))] : 0);
const cm = (x) => (x * 100).toFixed(1);

await run(async (load) => {
  const { play, rigOf } = await load('/tests/anim/probe.ts');
  const { buildGym, buildRandomGym } = await load('/src/sim/gym.ts');
  const { CollisionWorld } = await load('/src/sim/collision.ts');
  const { Player } = await load('/src/sim/player.ts');
  const { CuePlayer } = await load('/src/sim/replay.ts');
  const { Bot } = await load('/src/sim/bot.ts');
  const rig = rigOf(await readFile(`${root}src/character/assets/${flag('who', 'noor')}.glb`));
  const reports = [];
  if (has('bots')) {
    for (let i = 0; i < flag('bots', 4); i++) {
      const seed = flag('from', 100) + i;
      const gym = buildRandomGym(seed);
      const world = new CollisionWorld();
      world.addChunk('gym', gym.mesh, gym.rods);
      const player = new Player(world, { at: gym.spawn, yaw: Math.PI, seed });
      const bot = new Bot(world, seed);
      reports.push([`seed ${seed}`, play(world, rig, player, (p) => bot.frame(p), flag('seconds', 30))]);
    }
  } else {
    const gym = buildGym();
    const world = new CollisionWorld();
    world.addChunk('gym', gym.mesh, gym.rods);
    for (const s of gym.situations) {
      if (wanted[0] !== 'all' && !wanted.includes(s.name)) continue;
      const player = new Player(world, { at: s.spawn, yaw: s.yaw ?? 0 });
      const cues = new CuePlayer(s);
      reports.push([s.name, play(world, rig, player, (p) => cues.frame(p.position), s.seconds)]);
    }
  }
  const worst = flag('worst', 8);
  const all = (key) => reports.flatMap(([name, r]) => r[key].map((x) => ({ ...x, where: name })));
  const steps = all('steps');
  const holds = all('holds');
  const pops = all('pops');
  const list = (title, items, text) => {
    console.log(`\n${title}`);
    for (const x of items.slice(0, worst)) console.log(`  ${x.where} ${x.at.toFixed(2)} s ${x.verb}: ${text(x)}`);
  };
  console.log(`steps ${steps.length}: slide median ${cm(at(steps.map((s) => s.slide), 0.5))} p95 ${cm(at(steps.map((s) => s.slide), 0.95))} worst ${cm(at(steps.map((s) => s.slide), 1))} cm; sole short of the ground p95 ${cm(at(steps.map((s) => s.miss), 0.95))} cm; beside the simulated contact median ${cm(at(steps.map((s) => s.off), 0.5))} p95 ${cm(at(steps.map((s) => s.off), 0.95))} cm`);
  console.log(`feet late or early: ${((100 * reports.reduce((t, [, r]) => t + r.away.reduce((a, b) => a + b, 0), 0)) / reports.reduce((t, [, r]) => t + r.stood, 0)).toFixed(1)} % of the time on the ground`);
  const known = holds.filter((h) => h.announced);
  const sudden = holds.filter((h) => !h.announced);
  for (const [name, h] of [['announced', known], ['sudden', sudden]]) {
    console.log(`holds ${name} ${h.length}: error median ${cm(at(h.map((x) => x.error), 0.5))} p95 ${cm(at(h.map((x) => x.error), 0.95))} worst ${cm(at(h.map((x) => x.error), 1))} cm; over 2 cm ${h.filter((x) => x.error > 0.02).length}; hold beyond the arm ${((100 * h.reduce((t, x) => t + x.beyondTime, 0)) / Math.max(1e-9, h.reduce((t, x) => t + x.time, 0))).toFixed(0)} % of the time, by up to p95 ${cm(at(h.map((x) => x.beyond), 0.95))} cm`);
  }
  list('Worst steps', steps.toSorted((a, b) => b.slide + b.miss - a.slide - a.miss), (s) => `${s.foot} slide ${cm(s.slide)} miss ${cm(s.miss)} off ${cm(s.off)} cm at ${s.speed.toFixed(1)} m/s`);
  list('Worst holds', holds.toSorted((a, b) => b.error - a.error), (h) => `${h.hand} ${cm(h.error)} cm ${h.announced ? 'announced' : 'sudden'}, up to ${cm(h.beyond)} cm beyond the arm for ${(h.beyondTime * 1000).toFixed(0)} of ${(h.time * 1000).toFixed(0)} ms, settled after ${(h.settle * 1000).toFixed(0)}`);
  // One line per moment, not per frame.
  const seen = [];
  for (const p of pops.toSorted((a, b) => b.value - a.value)) {
    if (seen.length >= worst) break;
    if (!seen.some((o) => o.where === p.where && Math.abs(o.at - p.at) < 0.3)) seen.push(p);
  }
  console.log(`\nlimb acceleration p99 ${at(pops.map((p) => p.value), 0.99).toFixed(0)} p99.9 ${at(pops.map((p) => p.value), 0.999).toFixed(0)} m/s²`);
  list('Hardest jerks', seen, (p) => `${p.joint} ${p.value.toFixed(0)} m/s²`);
  const rates = {};
  for (const [, r] of reports) for (const [k, v] of Object.entries(r.rates)) rates[k] = Math.max(rates[k] ?? 0, v);
  console.log('\nFastest joints, deg/s:', Object.entries(rates).sort((a, b) => b[1] - a[1]).slice(0, worst + 4).map(([k, v]) => `${k} ${v.toFixed(0)}`).join(', '));
  const rushed = all('rushed');
  const drawn = reports.reduce((t, [, r]) => t + r.frames, 0);
  const per = {};
  for (const r of rushed) (per[r.joint.split(' ')[1]] ??= []).push(r.rate);
  console.log(`joints faster than a person's: ${Object.entries(per).map(([k, v]) => `${k} ${((50 * v.length) / drawn).toFixed(2)} %`).join(', ')} of frames`);
  const once = [];
  for (const r of rushed.toSorted((a, b) => b.rate - a.rate)) if (once.length < worst && !once.some((o) => o.where === r.where && Math.abs(o.at - r.at) < 0.3)) once.push(r);
  list('Fastest moments', once, (r) => `${r.joint} ${r.rate.toFixed(0)} deg/s`);
  const look = reports.reduce((a, [, r]) => ({ frames: a.frames + r.seen.frames, one: a.one + r.seen.one, both: a.both + r.seen.both, shoe: a.shoe + r.seen.shoe }), { frames: 0, one: 0, both: 0, shoe: 0 });
  if (look.frames) console.log(`running frames ${look.frames}: hand in view ${((100 * look.one) / look.frames).toFixed(0)} %, both ${((100 * look.both) / look.frames).toFixed(0)} %, shoe ${((100 * look.shoe) / look.frames).toFixed(0)} %`);
  const cpu = reports.flatMap(([, r]) => r.cpu.slice(30));
  console.log(`cpu per body median ${(at(cpu, 0.5) * 1000).toFixed(0)} p95 ${(at(cpu, 0.95) * 1000).toFixed(0)} p99.9 ${(at(cpu, 0.999) * 1000).toFixed(0)} us`);
});
