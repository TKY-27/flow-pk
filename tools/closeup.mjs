#!/usr/bin/env node
// Clothes and skin at arm's length while somebody runs, from several cameras in one go, under the game's own light.
import { spawnSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { openGame, parseArgs } from './browser.mjs';

const VIEWS = {
  shin: { cam: 1.2, aim: 'leftCalf', dist: 1.3, up: 0.3 },
  forearm: { cam: 1, aim: 'leftForearm', dist: 1, up: 0.2 },
  back: { cam: 2.4, aim: 'spine2', dist: 2, up: 0.1 },
  front: { cam: 0.35, aim: 'spine2', dist: 2.6, up: 0.1 },
  face: { cam: 0.4, aim: 'head', dist: 1.1, up: 0.05 },
  ear: { cam: 1.9, aim: 'head', dist: 0.9, up: 0.05 },
  hip: { cam: -0.8, aim: 'hips', dist: 1.2, up: 0 },
  hand: { cam: 0.7, aim: 'leftHand', dist: 0.5, up: 0.2 },
  sunear: { cam: -2.6, aim: 'head', dist: 0.8, up: 0.02 },
  fist: { cam: 2.2, aim: 'rightHand', dist: 0.45, up: 0.05 },
  whole: { cam: 0.6, aim: 'hips', dist: 4, up: 0.2 },
};
const args = parseArgs(process.argv.slice(2));
if (args.help) {
  console.log(`node tools/closeup.mjs [--port N] [--who ID] [--views ${Object.keys(VIEWS).join(',')}] [--frames 4] [--every 4] [--at x,y,z,yaw]
  [--size 960x540] [--tile 480] [--param k=v] [--out FILE.jpg]   one row per view: consecutive frames of a run on the block's roof
  --own LOOK  a first row through the runner's own eyes, looking down by LOOK radians`);
  process.exit(0);
}
const [width, height] = (args.size ?? '960x540').split('x').map(Number);
const out = args.out ?? 'build/shots/closeup.jpg';
const dir = `${out}.frames`;
mkdirSync(dir, { recursive: true });
const names = (args.views ?? 'shin,forearm,back,face').split(',');
const frames = Number(args.frames ?? 4);
const every = Number(args.every ?? 4);
const own = args.own !== undefined;
const first = VIEWS[names[0]];
const params = { place: 'block', go: '1', at: args.at ?? '403,18.02,-259,-1.6', who: args.who ?? 'ines', ...(own ? { look: args.own } : {}), ...args.params };
const files = [];
const shoot = async (extra, rows) => {
  const game = await openGame({ port: args.port && Number(args.port), scene: 'anim', params: { ...params, ...extra }, width, height });
  try {
    const step = (n) => game.page.evaluate((k) => window.__flow.advance(k / 60, k), n);
    await step(75);
    for (const [r, row] of rows.entries()) {
      if (row.view) await game.page.evaluate((p) => window.__flow.input({ params: p }), Object.fromEntries(Object.entries(row.view).map(([k, v]) => [k, String(v)])));
      await step(8);
      for (let f = 0; f < frames; f++) {
        await step(every);
        const path = join(dir, `${row.name}-${f}.jpg`);
        await game.page.screenshot({ path, type: 'jpeg', quality: 92 });
        files[row.at * frames + f] = path;
      }
    }
    for (const e of new Set(game.errors)) console.error(e.slice(0, 500));
  } finally {
    await game.close();
  }
};
await Promise.all([
  ...(own ? [shoot({}, [{ name: 'own', at: 0 }])] : []),
  shoot(Object.fromEntries(Object.entries(first).map(([k, v]) => [k, String(v)])), names.map((name, i) => ({ name, view: VIEWS[name], at: i + (own ? 1 : 0) }))),
]);
const tile = Number(args.tile ?? 480);
const layout = files.map((_, i) => `${(i % frames) * tile}_${Math.floor(i / frames) * Math.round((tile * height) / width / 2) * 2}`).join('|');
const scaled = files.map((_, i) => `[${i}]scale=${tile}:${Math.round((tile * height) / width / 2) * 2}[s${i}]`).join(';');
const r = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', ...files.flatMap((f) => ['-i', f]), '-filter_complex', `${scaled};${files.map((_, i) => `[s${i}]`).join('')}xstack=inputs=${files.length}:layout=${layout}`, '-q:v', '3', out], { stdio: 'inherit' });
if (r.status) process.exit(1);
console.log(out);
