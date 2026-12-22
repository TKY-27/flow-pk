#!/usr/bin/env node
// Plays whole hunts with bots and prints what happened.
//   node tests/pursuit/run.mjs [--seeds 4] [--from 1] [--difficulty easy,normal,hard] [--skill novice,average,expert]
//                              [--limit 900] [--city | --yard N] [--out file.json] [--log]
import { writeFile } from 'node:fs/promises';
import { flag, has, place, run } from './node.mjs';

await run(async (load) => {
  const { runHunt } = await load('/tests/pursuit/run.ts');
  const reports = [];
  const began = performance.now();
  for (const difficulty of flag('difficulty', 'normal').split(',')) {
    for (const skill of flag('skill', 'average').split(',')) {
      for (let seed = flag('from', 1); seed < flag('from', 1) + flag('seeds', 1); seed++) {
        // Glass and foam change the collision world, so every run gets a fresh one.
        const here = await place(load);
        const log = (h, events) => {
          for (const e of events) {
            if (['unit-body', 'footfall', 'hand', 'scrape', 'near-miss', 'takeoff', 'impact', 'loose', 'sheet', 'speech-void', 'bump', ...(has('body') ? [] : ['landing', 'stumble', 'verb'])].includes(e.type)) continue;
            const { type, tick, ...rest } = e;
            console.log((tick / 120).toFixed(1).padStart(6), type.padEnd(9), JSON.stringify(rest, (k, v) => (typeof v === 'number' ? Math.round(v * 10) / 10 : ['impulse', 'normal', 'path'].includes(k) ? undefined : v)).slice(0, 190));
          }
        };
        const frames = has('frames') ? [] : undefined;
        const r = runHunt(here, seed, difficulty, skill, flag('limit', 900), has('log') ? log : undefined, frames, has('peace'));
        if (frames) r.frames = frames;
        reports.push(r);
        const pc = (x) => `${(100 * x).toFixed(0)}%`;
        console.log(`${difficulty.padEnd(6)} ${skill.padEnd(7)} #${String(seed).padEnd(3)} ${r.outcome.padEnd(9)} ${r.seconds.toFixed(0).padStart(4)} s act ${r.act}  seen ${pc(r.seen)} pressed ${pc(r.pressure)} quiet ${pc(r.quiet)}  shots ${r.shots}/${r.hits} grabs ${r.grabs} esc ${r.escapes} down ${r.takedowns}  falls ${r.falls} (${r.fatalFalls}) refuse ${r.refusals} winded ${r.winded}  arrivals ${r.arrivals} seen ${r.seenArrivals} near ${r.nearestArrival.toFixed(0)}  stuck ${r.stuck.toFixed(0)}/${r.unitSeconds.toFixed(0)} s  ${r.msPerTick.toFixed(2)} ms p99.9 ${r.worstMs.toFixed(1)} peak ${r.peakUnits} ${r.hash}`);
        if (has('detail')) console.log(JSON.stringify(r.kinds), JSON.stringify(r.speech), JSON.stringify(r.events));
      }
    }
  }
  console.log(`${reports.length} runs in ${((performance.now() - began) / 1000).toFixed(0)} s`);
  if (flag('out', '')) await writeFile(flag('out', ''), JSON.stringify(reports));
});
