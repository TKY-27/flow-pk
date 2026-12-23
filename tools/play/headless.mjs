#!/usr/bin/env node
// Plays complete runs of the game in Node with bots and says how they ended.
//   node tools/play/headless.mjs [--seeds 4] [--from 1] [--difficulty easy,normal,hard] [--skill novice,average,expert]
//                                [--limit 1200] [--jobs 3] [--out build/play/runs.json] [--log] [--lines] [--roofs] [--world FOLDER]
// `--roofs`: bots that keep off the street and the railway deck wherever there is another way.
import { spawn } from 'node:child_process';
import { mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { dirname } from 'node:path';
import { flag, has, readWorld, root, run, worldFolder } from '../../tests/pursuit/node.mjs';

const list = (name, all) => flag(name, all).split(',');
const jobs = flag('jobs', 1);
const out = flag('out', 'build/play/runs.json');

if (jobs > 1) {
  const tasks = list('difficulty', 'normal').flatMap((d) => list('skill', 'average').flatMap((s) => Array.from({ length: flag('seeds', 1) }, (_, i) => [d, s, flag('from', 1) + i])));
  const results = [];
  await mkdir(dirname(out), { recursive: true });
  // Each worker takes every nth seed, so that the world is loaded once per worker.
  const share = Array.from({ length: jobs }, (_, j) => tasks.filter((_, i) => i % jobs === j)).filter((t) => t.length);
  await Promise.all(share.map((mine, j) => new Promise((resolve) => {
    const file = `${out}.${j}`;
    const p = spawn('nice', ['-n', '10', 'node', new URL(import.meta.url).pathname, '--tasks', JSON.stringify(mine), '--out', file, '--world', worldFolder, '--limit', String(flag('limit', 1200)), ...(has('roofs') ? ['--roofs'] : [])], { stdio: ['ignore', 'inherit', 'inherit'] });
    p.on('exit', async () => {
      results.push(...JSON.parse(await readFile(file, 'utf8').catch(() => '[]')));
      await rm(file, { force: true });
      resolve();
    });
  })));
  await writeFile(out, JSON.stringify(results));
  const groups = Map.groupBy(results, (r) => `${r.difficulty} ${r.skill}`);
  const median = (l) => l.toSorted((a, b) => a - b)[l.length >> 1] ?? 0;
  const pc = (l, k) => `${Math.round((100 * l.reduce((a, r) => a + r[k], 0)) / l.length)}%`;
  console.table([...groups].map(([setting, l]) => {
    const won = l.filter((r) => r.outcome === 'extracted');
    const share = (o) => `${Math.round((100 * l.filter((r) => r.outcome === o).length) / l.length)}%`;
    return { setting, n: l.length, extracted: share('extracted'), caught: share('caught'), shot: share('shot'), fell: share('fell'), late: share('too_late'), time: share('time'), 'median s': Math.round(median(won.map((r) => r.seconds))), metres: Math.round(median(won.map((r) => r.distance))), seen: pc(l, 'seen'), street: pc(l, 'street'), deck: pc(l, 'deck'), 'in view': pc(l, 'inView'), close: pc(l, 'close'), quiet: pc(l, 'quiet'), peak: pc(l, 'peak'), breather: Math.round(median(l.map((r) => r.breather))), speech: pc(l, 'speech'), 'ms/tick': median(l.map((r) => r.msPerTick)).toFixed(3) };
  }));
} else {
  await run(async (load) => {
    const { playRun } = await load('/tests/game/headless.ts');
    const { loadWorld } = await load('/src/sim/load.ts');
    const { loadNav } = await load('/src/sim/nav/file.ts');
    const { map } = loadNav(await readWorld('nav.bin'));
    const { world, index } = await loadWorld(readWorld);
    const course = JSON.parse(new TextDecoder().decode(await readWorld('course.json')));
    const script = JSON.parse(await readFile(`${root}src/game/story/lines.json`, 'utf8').catch(() => readFile(`${root}src/game/lines-draft.json`, 'utf8')));
    const tasks = flag('tasks', '') ? JSON.parse(flag('tasks', '')) : list('difficulty', 'normal').flatMap((d) => list('skill', 'average').flatMap((s) => Array.from({ length: flag('seeds', 1) }, (_, i) => [d, s, flag('from', 1) + i])));
    const reports = [];
    for (const [difficulty, skill, seed] of tasks) {
      const log = (r, events) => {
        for (const e of events) if (['story', 'outcome', 'alarm', 'hurt', 'strike', 'hold', 'kestrel', 'foam', 'moment', 'shot', 'arrive'].includes(e.type)) console.log((e.tick / 120).toFixed(1).padStart(6), e.type, JSON.stringify(e, (k, v) => (k === 'path' || k === 'impulse' ? undefined : typeof v === 'number' ? Math.round(v * 10) / 10 : v)).slice(0, 150));
      };
      const r = playRun({ world, map, index, course }, script, seed, difficulty, skill, flag('limit', 1200), has('log') ? log : undefined, has('roofs'));
      reports.push(r);
      console.log(`${difficulty.padEnd(6)} ${skill.padEnd(7)} #${String(seed).padEnd(3)} ${r.outcome.padEnd(9)} ${r.seconds.toFixed(0).padStart(4)} s act ${r.act} ${r.distance.toFixed(0).padStart(5)} m, ${r.left.toFixed(0)} m left, ${r.verb} at ${r.at.map((v) => v.toFixed(1))}  mean ${r.meanSpeed.toFixed(1)} m/s seen ${(100 * r.seen).toFixed(0)}% shots ${r.shots}/${r.hits}  speech ${(100 * r.speech).toFixed(0)}% ${r.lines.length} lines, ${r.prompts.length} prompts  ${r.msPerTick.toFixed(2)} ms p99.9 ${r.worstMs.toFixed(1)}  ${r.hash}`);
      if (has('lines')) console.log(`   ${r.lines.join(' ')}\n   prompts: ${r.prompts.join(' ')}`);
    }
    await mkdir(dirname(out), { recursive: true });
    await writeFile(out, JSON.stringify(reports));
  });
}
