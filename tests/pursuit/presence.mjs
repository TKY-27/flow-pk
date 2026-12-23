#!/usr/bin/env node
// What the hunt is like from the runner's eyes, over whole runs in the city with bots.
//   node tests/pursuit/presence.mjs [--seeds 4] [--from 1] [--difficulty easy,normal,hard] [--skill novice,average,expert] [--jobs 3]
//                                   [--roofs] [--laps 300] [--each] [--world FOLDER] [--out build/hunt/presence.json]
// `--roofs` sends bots that keep off the open street and the railway; without it they take what looks quickest.
// `--laps SECONDS` runs from roof to roof without a helicopter, for judging the rhythm of a long run on a short course.
import { spawn } from 'node:child_process';
import { mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { dirname } from 'node:path';
import { flag, has, readWorld, root, run, worldFolder } from './node.mjs';

const list = (name, all) => flag(name, all).split(',');
const out = flag('out', 'build/hunt/presence.json');
const laps = flag('laps', 0);
const all = list('difficulty', 'easy,normal,hard').flatMap((d) => list('skill', 'novice,average,expert').flatMap((s) => Array.from({ length: flag('seeds', 4) }, (_, i) => [d, s, flag('from', 1) + i])));
const mean = (l) => l.reduce((a, b) => a + b, 0) / Math.max(1, l.length);
const pc = (x) => `${Math.round(100 * x)}%`;

function table(results, key) {
  const groups = Map.groupBy(results, key);
  console.table(Object.fromEntries([...groups].map(([name, l]) => {
    const minutes = l.reduce((a, r) => a + r.seconds, 0) / 60;
    const sum = (k) => l.reduce((a, r) => a + r[k], 0);
    const share = (k) => pc(l.reduce((a, r) => a + r[k] * r.seconds, 0) / (minutes * 60));
    const quiet = l.flatMap((r) => r.quiet);
    const won = l.filter((r) => r.outcome === 'extracted');
    const ended = (o) => pc(l.filter((r) => r.outcome === o).length / l.length);
    return [name, {
      n: l.length, won: ended('extracted'), caught: ended('caught'), shot: ended('shot'), fell: ended('fell'), alone: pc(l.filter((r) => r.slipped).length / l.length), late: ended('too_late'), s: Math.round(mean((won.length ? won : l).map((r) => r.seconds))),
      roof: share('onRoof'), street: share('onStreet'), deck: share('onDeck'), 'quiet/run': (quiet.length / l.length).toFixed(1),
      view: share('view'), '<35': share('read'), '<15': share('near'), '<7': share('face'), runs: share('runs'), beside: share('beside'), sky: share('sky'), felt: share('felt'), nobody: share('nobody'), hidden: share('hidden'), behind: share('behind'),
      'esc/min': (sum('escapes') / minutes).toFixed(2), 'caught/min': (l.filter((r) => ['caught', 'shot'].includes(r.outcome)).length / minutes).toFixed(2), 'grab/min': (sum('grabs') / minutes).toFixed(2), 'harm/min': (sum('damage') / minutes).toFixed(2), 'quiet/min': (quiet.length / minutes).toFixed(2), 'quiet s': Math.round(mean(quiet)), warned: pc(sum('told') / Math.max(1, sum('dangers'))),
      first: Math.round(mean(l.filter((r) => r.first >= 0).map((r) => r.first))),
    }];
  })));
}

if (flag('jobs', 1) > 1) {
  const jobs = flag('jobs', 1);
  await mkdir(dirname(out), { recursive: true });
  const results = [];
  await Promise.all(Array.from({ length: jobs }, (_, j) => new Promise((resolve) => {
    const mine = all.filter((_, i) => i % jobs === j);
    const file = `${out}.${j}`;
    const p = spawn('nice', ['-n', '10', 'node', new URL(import.meta.url).pathname, '--tasks', JSON.stringify(mine), '--out', file, '--world', worldFolder, '--laps', String(laps), ...(has('each') ? ['--each'] : []), ...(has('roofs') ? ['--roofs'] : [])], { stdio: ['ignore', 'inherit', 'inherit'] });
    p.on('exit', async () => {
      results.push(...JSON.parse(await readFile(file, 'utf8').catch(() => '[]')));
      await rm(file, { force: true });
      resolve();
    });
  })));
  await writeFile(out, JSON.stringify(results));
  table(results, (r) => `${r.difficulty} ${r.skill}`);
  table(results, (r) => r.difficulty);
  const ends = Map.groupBy(results.filter((r) => r.outcome !== 'extracted'), (r) => `${r.outcome} near ${r.at.filter((_, i) => i !== 1).map((v) => Math.round(v / 30) * 30).join(', ')}`);
  for (const [where, l] of [...ends].sort((a, b) => b[1].length - a[1].length)) console.log(where, l.map((r) => `${r.difficulty[0]}${r.skill[0]}${r.seed} ${Math.round(r.seconds)}s`).join(' '));
} else {
  await run(async (load) => {
    const { playRun } = await load('/tests/game/headless.ts');
    const { Presence } = await load('/tests/pursuit/presence.ts');
    const { loadWorld } = await load('/src/sim/load.ts');
    const { loadNav } = await load('/src/sim/nav/file.ts');
    const { map } = loadNav(await readWorld('nav.bin'));
    const { world, index } = await loadWorld(readWorld);
    const course = JSON.parse(new TextDecoder().decode(await readWorld('course.json')));
    const script = { lines: [], scenes: {}, pools: {} };
    const real = JSON.parse(await readFile(`${root}src/game/story/lines.json`, 'utf8').catch(() => readFile(`${root}src/game/lines-draft.json`, 'utf8')).catch(() => JSON.stringify(script)));
    const stops = laps ? roofs(map, course) : [];
    const reports = [];
    for (const [difficulty, skill, seed] of flag('tasks', '') ? JSON.parse(flag('tasks', '')) : all) {
      const meter = new Presence();
      let alone = 0;
      const on = { roof: 0, lane: 0, street: 0, deck: 0, mole: 0 };
      let ticks = 0;
      let stop = seed % Math.max(1, stops.length);
      let started = false;
      const r = playRun({ world, map, index, course }, real, seed, difficulty, skill, laps || 1200, (game, events) => {
        const h = game.hunt;
        if (laps && !started) h.director.story = () => {
          // From roof to roof, through the three acts by the clock.
          h.act = h.seconds < laps * 0.3 ? 1 : h.seconds < laps * 0.6 ? 2 : 3;
          const p = h.player.position;
          if (started && Math.hypot(p.x - h.goal.position.x, p.z - h.goal.position.z) > 6) return;
          started = true;
          const far = stops.map((at, i) => [i, Math.hypot(at.x - p.x, at.z - p.z)]).filter(([i, d]) => i !== stop && d > 40);
          stop = (far.length ? far : stops.map((_, i) => [i]))[(seed + Math.floor(h.seconds)) % Math.max(1, far.length)][0];
          h.goal = { site: 'lap', position: { ...stops[stop] } };
          h.legLength = Math.hypot(p.x - stops[stop].x, p.z - stops[stop].z);
        };
        ticks++;
        // Seconds since anybody was near enough to have had a part in what happens next.
        alone = h.units.some((u) => u.able && Math.hypot(u.com.x - h.player.position.x, u.com.z - h.player.position.z) < 6) || h.holds.length ? 0 : alone + 1 / 120;
        on[h.ground]++;
        meter.events(h, events);
        meter.step(h, h.view.yaw);
      }, has('roofs'));
      const m = meter.report();
      const one = { ...m, difficulty, skill, seed, outcome: r.outcome, seconds: r.seconds, at: r.at, damage: r.damage ?? 0, told: Math.round(m.warned * m.dangers), onRoof: on.roof / ticks, onStreet: (on.street + on.lane) / ticks, onDeck: on.deck / ticks, on, slipped: r.outcome === 'fell' && alone > 4 };
      reports.push(one);
      if (has('each')) console.log(`${difficulty} ${skill} #${seed} ${r.outcome} ${r.seconds.toFixed(0)}s at ${r.at.map((v) => v.toFixed(0))} view ${pc(m.view)} read ${pc(m.read)} near ${pc(m.near)} esc ${m.escapes} grab ${m.grabs} quiet ${m.quiet} ${m.line.join(' ')}`);
    }
    await mkdir(dirname(out), { recursive: true });
    await writeFile(out, JSON.stringify(reports));
  });
}

/** Roofs far from each other that a runner can go to and come back from. */
function roofs(map, course) {
  const near = (p) => map.grid.near(p, 3, 2, 3);
  const home = near(course.sites[0].at);
  const { order } = map.flood(home, 0, 60);
  const good = order.filter((k) => map.size[k] > 60 && map.centre[k].y > map.grid.bounds.min.y + 9 && map.grid.sky[map.rep[k]]);
  const picked = [map.grid.at(home)];
  for (const k of good.sort((a, b) => map.size[b] - map.size[a])) {
    if (picked.length >= 9) break;
    const at = map.grid.at(map.rep[k]);
    if (picked.some((p) => Math.hypot(p.x - at.x, p.z - at.z) < 28)) continue;
    if (!Number.isFinite(map.flood(map.rep[k], 0, 60).time[map.of[home]])) continue;
    picked.push(at);
  }
  return picked;
}
