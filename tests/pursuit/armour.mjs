#!/usr/bin/env node
// Rules 3 and 5 of docs/FUN.md: does speed protect, and does pressure breathe?
//   node tests/pursuit/armour.mjs [--seeds 8] [--difficulty easy,normal,hard] [--skill novice,average] [--jobs 3] [--city [--slice]]
// Counts every round and every reaching hand by the speed the runner had at that moment, and spells of ten seconds and more in which
// nobody sees the runner.
import { spawn } from 'node:child_process';
import { flag, has, place, run } from './node.mjs';

const FAST = 5;
const SPELL = 10;

if (has('one')) {
  await run(async (load) => {
    const { runHunt } = await load('/tests/pursuit/run.ts');
    for (let seed = flag('from', 1); seed < flag('from', 1) + flag('seeds', 1); seed++) {
      const n = { shots: [0, 0], hits: [0, 0], hands: [0, 0], holds: [0, 0], time: [0, 0], spells: 0, longest: 0 };
      let hunt = null;
      let since = 0;
      const speed = () => (Math.hypot(hunt.player.velocity.x, hunt.player.velocity.z) >= FAST ? 1 : 0);
      const each = (h, events) => {
        if (!hunt) {
          hunt = h;
          const { shot, seize } = h;
          h.shot = function (...a) {
            const [k, before] = [speed(), h.score.stats.hitsOnRunner];
            shot.apply(h, a);
            n.shots[k]++;
            n.hits[k] += h.score.stats.hitsOnRunner - before;
          };
          h.seize = function (u) {
            const k = speed();
            const got = seize.call(h, u);
            n.hands[k]++;
            if (got) n.holds[k]++;
            return got;
          };
        }
        n.time[speed()] += 1 / 120;
        if (h.units.some((u) => u.sees && u.able) || h.kestrels.some((k) => k.sees)) since = h.seconds;
        const quiet = h.seconds - since;
        n.longest = Math.max(n.longest, quiet);
        if (quiet >= SPELL && quiet - 1 / 120 < SPELL) n.spells++;
      };
      const r = runHunt(await place(load), seed, flag('difficulty', 'normal'), flag('skill', 'average'), flag('limit', 900), each);
      console.log(`@${JSON.stringify({ ...n, difficulty: r.difficulty, skill: r.skill, outcome: r.outcome, seconds: r.seconds })}`);
    }
  });
} else {
  const tasks = flag('difficulty', 'easy,normal,hard').split(',').flatMap((d) => flag('skill', 'novice,average').split(',').flatMap((s) => Array.from({ length: Math.ceil(flag('seeds', 8) / 4) }, (_, i) => ({ d, s, from: 1 + i * 4 }))));
  const rows = [];
  await Promise.all(Array.from({ length: flag('jobs', 3) }, async () => {
    for (let t = tasks.shift(); t; t = tasks.shift()) {
      const p = spawn('nice', ['-n', '10', 'node', new URL(import.meta.url).pathname, '--one', '--difficulty', t.d, '--skill', t.s, '--from', t.from, '--seeds', 4, '--limit', flag('limit', 900), ...(has('city') ? ['--city'] : []), ...(has('slice') ? ['--slice'] : [])].map(String), { stdio: ['ignore', 'pipe', 'inherit'] });
      let text = '';
      p.stdout.on('data', (b) => (text += b));
      await new Promise((r) => p.on('exit', r));
      rows.push(...text.split('\n').filter((l) => l[0] === '@').map((l) => JSON.parse(l.slice(1))));
    }
  }));
  const share = (a, b) => (b ? `${Math.round((100 * a) / b)}% of ${b}` : '-');
  const table = {};
  for (const d of [...new Set(rows.map((r) => r.difficulty))].sort()) for (const s of [...new Set(rows.map((r) => r.skill))].sort()) {
    const g = rows.filter((r) => r.difficulty === d && r.skill === s);
    const sum = (k, i) => g.reduce((t, r) => t + r[k][i], 0);
    const sorted = g.map((r) => r.spells).sort((a, b) => a - b);
    table[`${d} ${s}`] = {
      runs: g.length, ends: Object.entries(Object.groupBy(g, (r) => r.outcome)).map(([k, v]) => `${k} ${v.length}`).join(' '), 'median s': Math.round(g.map((r) => r.seconds).sort((a, b) => a - b)[g.length >> 1]), 'fast %': Math.round((100 * sum('time', 1)) / (sum('time', 0) + sum('time', 1))),
      'rounds slow': share(sum('hits', 0), sum('shots', 0)), 'rounds fast': share(sum('hits', 1), sum('shots', 1)), 'hands slow': share(sum('holds', 0), sum('hands', 0)), 'hands fast': share(sum('holds', 1), sum('hands', 1)),
      'spells, median': sorted[sorted.length >> 1], 'runs with 2+': share(sorted.filter((x) => x >= 2).length, g.length),
    };
  }
  console.table(table);
}
