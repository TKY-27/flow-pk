#!/usr/bin/env node
// Is a run the same in Node and in the browser? Same seed, same bot; compares position, health and people once a second.
//   node tools/play/same.mjs [--port 5187] [--run hard,novice,3] [--seconds 80] [--runs 2]   later runs come after restarts in the same page
import { readFile } from 'node:fs/promises';
import { openGame } from '../browser.mjs';
import { flag, readWorld, root, run } from '../../tests/pursuit/node.mjs';

const [difficulty, bot, seed] = flag('run', 'hard,novice,3').split(',');
const seconds = flag('seconds', 80);
const sample = (r) => [r.player.position.x, r.player.position.y, r.player.position.z, r.hunt.runnerHealth.value, r.helicopter.position.x, ...r.hunt.units.flatMap((u) => [u.com.x, u.com.z])].map((x) => Math.round(x * 1e4) / 1e4);
const here = [];
await run(async (load) => {
  const { loadWorld } = await load('/src/sim/load.ts');
  const { loadNav } = await load('/src/sim/nav/file.ts');
  const { Run } = await load('/src/game/run.ts');
  const { RunnerBot, SKILLS } = await load('/src/sim/pursuit/bot.ts');
  const { districtOf, layoutOf, streetLevel } = await load('/src/world/places.ts');
  const b = await readFile(`${root}public/assets/world/nav.bin`);
  const { map } = loadNav(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
  const { world, index } = await loadWorld(readWorld);
  const r = new Run({ world, map, course: JSON.parse(await readFile(`${root}public/assets/world/course.json`, 'utf8')), seed: Number(seed), difficulty, district: districtOf(index), streetY: streetLevel(map), layout: layoutOf(index) });
  const player = new RunnerBot(r.hunt, SKILLS[bot], Number(seed));
  for (let i = 1; i <= seconds * 120 && !r.outcome; i++) {
    const f = player.frame();
    r.step(f.input, f.action);
    r.drain();
    if (i % 120 === 0) here.push(sample(r));
  }
});
const game = await openGame({ port: flag('port', 5187), scene: 'game', width: 640, height: 360, params: { start: difficulty, bot, seed, quality: 'low' } });
try {
  for (let n = 0; n < flag('runs', 2); n++) {
    const there = await game.page.evaluate(async ([seconds, fn]) => {
      const f = eval(fn);
      const g = window.__game;
      window.__flow.play();
      const old = g.run;
      g.ui.start({ type: 'restart' });
      while (g.run === old || !g.run) await new Promise((r) => setTimeout(r, 5));
      g.app.loop.stop();
      const out = [];
      while (g.run.hunt.tick < seconds * 120 && !g.run.outcome) {
        g.fixed();
        if (g.run.hunt.tick % 120 === 0) out.push(f(g.run));
      }
      return out;
    }, [seconds, sample.toString()]);
    const at = here.findIndex((a, i) => JSON.stringify(a) !== JSON.stringify(there[i]));
    console.log(at < 0 && here.length === there.length ? `run ${n}: identical for ${here.length} s` : `run ${n}: differs from second ${at + 1}: node ${here[at]?.slice(0, 7)} | browser ${there[at]?.slice(0, 7)} (${here.length} / ${there.length} s)`);
    if (at >= 0) process.exitCode = 1;
  }
} finally {
  await game.close();
}
