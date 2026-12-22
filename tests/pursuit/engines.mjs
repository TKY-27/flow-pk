#!/usr/bin/env node
// Plays the same hunt in Chrome (?scene=pursuit) and in Node and compares everybody's position to the last bit.
//   node tests/pursuit/engines.mjs [--seed 3] [--seconds 120] [--skill average] [--difficulty normal]
import { openGame } from '../../tools/browser.mjs';
import { flag, place, run } from './node.mjs';

const seconds = flag('seconds', 120);
const [seed, skill, difficulty] = [flag('seed', 3), flag('skill', 'average'), flag('difficulty', 'normal')];
const brief = (s) => [s.tick, s.alarm, s.stats.shotsAtRunner, s.runner.health, ...s.units.flatMap((u) => [u.id, u.body.com.x, u.body.com.y, u.body.com.z, u.breath]), ...s.kestrels.flatMap((k) => [k.position.x, k.position.y, k.position.z])];

const game = await openGame({ scene: 'pursuit', params: { seed: String(seed), bot: skill, difficulty, skip: String(seconds), hud: '0' }, width: 320, height: 180, timeout: 180000 });
let browser;
try {
  browser = await game.page.evaluate(() => {
    const { snapshot, sites } = window.__flow.state().first;
    return { snapshot, sites };
  });
} finally {
  await game.close();
}
await run(async (load) => {
  const { Player } = await load('/src/sim/player.ts');
  const { Hunt } = await load('/src/sim/pursuit/hunt.ts');
  const { RunnerBot, SKILLS } = await load('/src/sim/pursuit/bot.ts');
  const here = await place(load);
  const player = new Player(here.world, { at: here.spawn, seed, yaw: -Math.PI / 2 });
  const h = new Hunt({ world: here.world, player, map: here.map, seed, difficulty, sites: browser.sites, layout: { lines: here.lines, panes: here.panes } });
  const bot = new RunnerBot(h, SKILLS[skill], seed);
  while (h.tick < browser.snapshot.tick) {
    const { input, action } = bot.frame();
    h.step(input, action);
    h.drain();
  }
  const a = brief(browser.snapshot);
  const b = brief(JSON.parse(JSON.stringify(h.snapshot())));
  const off = a.findIndex((x, i) => x !== b[i]);
  console.log(off < 0 && a.length === b.length ? `identical after ${browser.snapshot.tick} ticks: ${a.length} numbers, ${browser.snapshot.units.length} people` : `DIFFERENT at value ${off}: Chrome ${a[off]}, Node ${b[off]} (${a.length} and ${b.length} values)`);
  process.exitCode = off < 0 && a.length === b.length ? 0 : 1;
});
