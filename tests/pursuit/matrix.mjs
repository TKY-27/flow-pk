#!/usr/bin/env node
// Many hunts side by side, summarised per difficulty and skill.
//   node tests/pursuit/matrix.mjs [--seeds 6] [--from 1] [--jobs 5] [--limit 900] [--difficulty easy,normal,hard] [--skill novice,average,expert] [--city] [--rows]
import { spawn } from 'node:child_process';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { flag, has } from './node.mjs';

const dir = await mkdtemp(join(tmpdir(), 'hunt-'));
const tasks = [];
const per = flag('per', 2);
for (const d of flag('difficulty', 'easy,normal,hard').split(',')) {
  for (const s of flag('skill', 'novice,average,expert').split(',')) {
    for (let from = flag('from', 1); from < flag('from', 1) + flag('seeds', 6); from += per) tasks.push({ d, s, from, n: Math.min(per, flag('from', 1) + flag('seeds', 6) - from) });
  }
}
const results = [];
const began = performance.now();
const worker = async () => {
  for (let t = tasks.shift(); t; t = tasks.shift()) {
    const out = join(dir, `${t.d}-${t.s}-${t.from}.json`);
    const args = [new URL('./run.mjs', import.meta.url).pathname, '--difficulty', t.d, '--skill', t.s, '--from', t.from, '--seeds', t.n, '--limit', flag('limit', 900), '--out', out, ...(has('city') ? ['--city'] : [])].map(String);
    await new Promise((resolve) => {
      const p = spawn('node', args, { stdio: ['ignore', 'pipe', 'inherit'] });
      p.stdout.on('data', (b) => has('rows') && process.stdout.write(b));
      p.on('exit', resolve);
    });
    results.push(...JSON.parse(await readFile(out, 'utf8').catch(() => '[]')));
  }
};
await Promise.all(Array.from({ length: flag('jobs', 5) }, worker));
await rm(dir, { recursive: true });

const mean = (list, f) => list.reduce((a, r) => a + f(r), 0) / Math.max(1, list.length);
const pc = (x) => `${(100 * x).toFixed(0)}%`;
const rows = [];
for (const d of ['easy', 'normal', 'hard']) {
  for (const s of ['novice', 'average', 'expert']) {
    const l = results.filter((r) => r.difficulty === d && r.skill === s);
    if (!l.length) continue;
    const share = (...o) => pc(l.filter((r) => o.includes(r.outcome)).length / l.length);
    const min = mean(l, (r) => r.seconds) / 60;
    rows.push({
      setting: `${d} ${s}`, n: l.length, escaped: share('extracted'), caught: share('caught'), shot: share('shot'), fell: share('fell'), late: share('too_late', 'time'), min: min.toFixed(1),
      pressed: pc(mean(l, (r) => r.pressure)), seen: pc(mean(l, (r) => r.seen)), 'shots/min': (mean(l, (r) => r.shots) / min).toFixed(1), 'hit rate': pc(mean(l, (r) => r.hits) / Math.max(1e-9, mean(l, (r) => r.shots))), unwarned: mean(l, (r) => r.unwarned).toFixed(2),
      'grabs/min': (mean(l, (r) => r.grabs) / min).toFixed(1), downs: mean(l, (r) => r.takedowns).toFixed(1), falls: mean(l, (r) => r.falls).toFixed(1), arrivals: mean(l, (r) => r.arrivals).toFixed(1), score: mean(l, (r) => r.score).toFixed(0),
    });
  }
}
console.table(rows);
const sum = (f) => results.reduce((a, r) => a + f(r), 0);
console.log(`${results.length} runs, ${sum((r) => r.seconds).toFixed(0)} simulated seconds in ${((performance.now() - began) / 1000).toFixed(0)} s`);
console.log(`arrivals ${sum((r) => r.arrivals)}, seen by the runner ${sum((r) => r.seenArrivals)}, nearest ${Math.min(...results.map((r) => r.nearestArrival)).toFixed(0)} m`);
console.log(`shots ${sum((r) => r.shots)}, strings without a call ${sum((r) => r.unwarned)}, hits by somebody who had seen the runner for under half a second ${sum((r) => r.snap)}`);
console.log(`stuck ${sum((r) => r.stuck).toFixed(0)} of ${sum((r) => r.unitSeconds).toFixed(0)} unit seconds (${((100 * sum((r) => r.stuck)) / sum((r) => r.unitSeconds)).toFixed(2)}%), hard landings ${sum((r) => r.falls)}, refusals ${sum((r) => r.refusals)}, collisions ${sum((r) => r.collisions)}, winded ${sum((r) => r.winded)}`);
console.log(`cost ${mean(results, (r) => r.msPerTick).toFixed(3)} ms per tick, worst run ${Math.max(...results.map((r) => r.msPerTick)).toFixed(3)}, p99.9 ${mean(results, (r) => r.worstMs).toFixed(2)} ms, most units ${Math.max(...results.map((r) => r.peakUnits))}`);
const total = (key) => {
  const out = {};
  for (const r of results) for (const [k, n] of Object.entries(r[key] ?? {})) out[k] = (out[k] ?? 0) + n;
  return Object.entries(out).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k} ${n}`).join(', ');
};
console.log(`strikes: ${total('strikes')}`);
console.log(`slow motion: ${total('moments') || 'none'}`);
if (has('detail')) console.log(`speech: ${total('speech')}\nevents: ${total('events')}`);
