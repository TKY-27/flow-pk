#!/usr/bin/env node
// Runs lines across the exported city block with the planning bot and measures their flow.
//   node tests/sim/lines-run.mjs [--count 30] [--from 1] [--seconds 40] [--jobs 6] [--tag after] [--notes 20]
// The ways come from tests/sim/ways.ts: crossings a trained person would expect to make, whatever the controller
// can do. The block is the frozen copy that tests/sim/freeze.py makes in build/slice; delete build/lines/ways.bin
// after freezing a new one. `--code build/base` runs the same lines with a copy of an older controller, made by
//   mkdir -p build/base && git archive COMMIT src tests/sim | tar -x -C build/base
// Writes build/lines/<tag>/line-N.json (inputs), and take-worst.json, take-median.json (snapshots at 60 Hz) for ?scene=slice-run.
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { isMainThread, parentPort, Worker, workerData } from 'node:worker_threads';
import { flag, root, run } from '../pursuit/node.mjs';

const count = flag('count', 30);
const from = flag('from', 1);
const seconds = flag('seconds', 40);
const jobs = Math.min(count, flag('jobs', 6));
const code = flag('code', '') && `/${flag('code', '')}`;
const dir = `${root}build/lines/${flag('tag', 'latest')}`;

const place = async (load) => {
  const { loadWorld } = await load(`${code}/src/sim/load.ts`);
  const { loadNav } = await load(`${code}/src/sim/nav/file.ts`);
  const { world, index } = await loadWorld(async (path) => {
    const b = await readFile(`${root}build/slice/${path}`);
    return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength);
  });
  const file = `${root}build/lines/ways.bin`;
  let b = await readFile(file).catch(() => null);
  if (!b) {
    const { ways } = await load('/tests/sim/ways.ts');
    const { saveNav } = await load('/src/sim/nav/file.ts');
    const top = Math.max(...index.chunks.map((c) => c.max[1]));
    const { grid, links } = ways(world, { min: { x: 384, y: 3, z: -345 }, max: { x: 550, y: top, z: -196 } });
    console.log(`${grid.count} cells, ${links.length} crossings`);
    b = Buffer.from(saveNav(grid, links, 0));
    await writeFile(file, b);
  }
  return { world, map: loadNav(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength)).map };
};

if (!isMainThread) {
  await run(async (load) => {
    const { world, map } = await place(load);
    const { runLine } = await load(`${code}/tests/sim/lines.ts`);
    for (const { seed, take } of workerData) {
      const snapshots = [];
      const line = runLine(world, map, seed, seconds, take ? (s) => snapshots.push(s) : undefined);
      if (take) await writeFile(`${dir}/take-${take}.json`, JSON.stringify(snapshots, (_, v) => (typeof v === 'number' ? Math.round(v * 1e5) / 1e5 : v)));
      parentPort.postMessage(line);
    }
  });
} else {
  await mkdir(dir, { recursive: true });
  // Build the shared map once, before the workers want it.
  await run(place);
  const work = (list) => {
    const n = Math.min(jobs, list.length);
    return Promise.all(Array.from({ length: n }, (_, k) => new Promise((resolve, reject) => {
      const got = [];
      const w = new Worker(new URL(import.meta.url), { argv: process.argv.slice(2), workerData: list.filter((_, i) => i % n === k) });
      w.on('message', (m) => got.push(m));
      w.once('error', reject);
      w.once('exit', () => resolve(got));
    }))).then((parts) => parts.flat());
  };
  const lines = (await work(Array.from({ length: count }, (_, i) => ({ seed: from + i })))).sort((a, b) => a.seed - b.seed);
  for (const l of lines) await writeFile(`${dir}/line-${l.seed}.json`, JSON.stringify(l));
  const grade = (l) => l.fast - 0.02 * l.refusals - 0.15 * l.falls - (0.5 * l.stuck) / l.seconds;
  const ranked = lines.toSorted((a, b) => grade(a) - grade(b));
  const sum = (f) => lines.reduce((a, l) => a + f(l), 0);
  const time = sum((l) => l.seconds);
  const mean = (g, f) => +(g.reduce((a, l) => a + f(l), 0) / Math.max(1, g.length)).toFixed(2);
  const each = (f) => ['expert', 'player', 'novice'].map((s) => `${s} ${mean(lines.filter((l) => l.skill === s), f)}`).concat(['roofs', 'site', 'lanes'].map((a) => `${a} ${mean(lines.filter((l) => l.area === a), f)}`)).join(', ');
  console.log(`${lines.length} lines, ${time.toFixed(0)} s, ${(sum((l) => l.metres) / 1000).toFixed(2)} km, ${(sum((l) => l.usPerTick) / lines.length).toFixed(1)} us per tick`);
  console.log(`above 4 m/s        ${((100 * sum((l) => l.fast * l.seconds)) / time).toFixed(1)} %   ${each((l) => l.fast)}`);
  console.log(`way gained         ${(sum((l) => l.gained * l.seconds) / time).toFixed(2)} m/s   ${each((l) => l.gained)}`);
  console.log(`refusals           ${((60 * sum((l) => l.refusals)) / time).toFixed(2)} per minute, ${sum((l) => l.refusals)} of ${sum((l) => l.presses)} presses`);
  console.log(`hard or fatal      ${(sum((l) => l.falls) / lines.length).toFixed(2)} per line   ${each((l) => l.falls)}`);
  console.log(`stuck over 1 s     ${((100 * sum((l) => l.stuck)) / time).toFixed(1)} % of time, ${sum((l) => l.stuck).toFixed(0)} s   ${each((l) => l.stuck)}`);
  console.log(`ways given up      ${sum((l) => l.lost)}   ${each((l) => l.lost)}`);
  const verbs = {};
  for (const l of lines) for (const [v, n] of Object.entries(l.verbs)) verbs[v] = (verbs[v] ?? 0) + n;
  console.log('verbs', Object.entries(verbs).sort((a, b) => b[1] - a[1]).map(([v, n]) => `${v} ${n}`).join(', '));
  const picks = [{ seed: ranked[0].seed, take: 'worst' }, { seed: ranked[ranked.length >> 1].seed, take: 'median' }];
  for (const p of picks) {
    const l = lines.find((x) => x.seed === p.seed);
    console.log(`${p.take}: seed ${l.seed} (${l.skill}, ${l.area}) ${(100 * l.fast).toFixed(0)} % fast, ${l.refusals} refusals, ${l.falls} falls, ${l.stuck.toFixed(1)} s stuck`);
  }
  const notes = lines.flatMap((l) => l.notes.map((n) => ({ seed: l.seed, ...n })));
  const kinds = {};
  for (const n of notes) { const k = n.what.replace(/[\d.]+ ?/g, ''); kinds[k] = (kinds[k] ?? 0) + 1; }
  console.log('notes', kinds);
  for (const n of notes.slice(0, flag('notes', 0))) console.log(`  seed ${n.seed} ${String(n.t).padStart(6)} s  ${n.what.padEnd(36)} at ${n.at.join(', ')}`);
  await work(picks);
}
