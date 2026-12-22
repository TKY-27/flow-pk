#!/usr/bin/env node
// One run in the city, second by second: what everybody near the runner is doing and why.
//   node tests/pursuit/trace.mjs --task hard,expert,2 [--from 0] [--to 60]
// A person reads: kind+id distance/degrees off the view, order>intent (a dot: not walking anywhere), seconds to the runner on foot,
// ! sees the runner, * in the picture.
import { readFile } from 'node:fs/promises';
import { flag, readWorld, root, run } from './node.mjs';

const NOTED = ['hold', 'strike', 'arrive', 'hurt', 'reaction', 'alarm', 'leave'];

await run(async (load) => {
  const { playRun } = await load('/tests/game/headless.ts');
  const { loadWorld } = await load('/src/sim/load.ts');
  const { loadNav } = await load('/src/sim/nav/file.ts');
  const b = await readFile(`${root}public/assets/world/nav.bin`);
  const { map } = loadNav(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
  const { world, index } = await loadWorld(readWorld);
  const course = JSON.parse(await readFile(`${root}public/assets/world/course.json`, 'utf8'));
  const script = JSON.parse(await readFile(`${root}src/game/lines-draft.json`, 'utf8'));
  const [difficulty, skill, seed] = flag('task', 'normal,average,1').split(',');
  let notes = [];
  const person = (h, u) => {
    const p = h.player.position;
    const x = u.com.x - p.x;
    const z = u.com.z - p.z;
    const flat = Math.max(0.1, Math.hypot(x, z));
    const { yaw } = h.view;
    const off = Math.round((Math.acos(Math.max(-1, Math.min(1, (-x * Math.sin(yaw) - z * Math.cos(yaw)) / flat))) * 180) / Math.PI);
    const time = h.net.time(u, p);
    const d = Math.hypot(flat, u.com.y - p.y);
    const marks = (u.sees ? '!' : '') + (off < 52 && world.clear(h.player.eye, u.com) ? '*' : '');
    return { d, text: `${u.kind[0]}${u.id} ${Math.round(d)}/${off} ${u.order?.kind ?? '-'}>${u.intent}${u.goal >= 0 ? '' : '.'} ${Number.isFinite(time) ? Math.round(time) : 'x'}${marks}` };
  };
  const r = playRun({ world, map, index, course }, script, Number(seed), difficulty, skill, flag('to', 200), (g, events) => {
    const h = g.hunt;
    for (const e of events) if (NOTED.includes(e.type)) notes.push(`${e.type}:${e.kind ?? e.alarm ?? ''}${e.phase ?? ''}${e.unit ?? e.by ?? ''}`);
    if (h.tick % 120 !== 0 || h.seconds < flag('from', 0)) return;
    const p = h.player.position;
    const people = h.units.filter((u) => u.present && !u.out).map((u) => person(h, u)).sort((a, c) => a.d - c.d).slice(0, 6).map((x) => x.text);
    const v = Math.hypot(h.player.velocity.x, h.player.velocity.z);
    console.log(`${h.seconds.toFixed(0).padStart(3)} ${h.director.phase}${h.director.stress.toFixed(1)} ${h.net.alarm.slice(0, 4)} ${p.x.toFixed(0)},${p.z.toFixed(0)} v${v.toFixed(0)} +${h.director.arrivals.length} | ${people.join(' | ')}  ${notes.join(' ')}`);
    notes = [];
  });
  console.log(r.outcome);
});
