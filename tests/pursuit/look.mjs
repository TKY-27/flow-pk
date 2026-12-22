#!/usr/bin/env node
// Contact sheet of the running hunt scene: stills every few seconds from a chosen camera, taken in Chrome.
//   node tests/pursuit/look.mjs [--seed 3] [--difficulty normal] [--skill average] [--skip 165] [--every 1.5] [--count 9] [--cam chase|top|fp] [--port 5177] [--city 1 --slice 1] [--out build/look]
import { mkdir, writeFile } from 'node:fs/promises';
import { chromium } from 'playwright';
import { openGame, parseArgs } from '../../tools/browser.mjs';
import { root } from './node.mjs';

const a = parseArgs(process.argv.slice(2));
const params = { seed: a.seed ?? '3', difficulty: a.difficulty ?? 'normal', bot: a.skill ?? 'average', skip: a.skip ?? '20', cam: a.cam ?? 'chase' };
if (a.city) params.world = 'city';
if (a.slice) params.slice = '1';
if (a.yard) params.yard = a.yard;
const width = 960;
const height = 540;
const game = await openGame({ scene: 'pursuit', params, width, height, timeout: 150000, ...(a.port ? { port: Number(a.port) } : {}) });
const shots = [];
try {
  const count = Number(a.count ?? 9);
  for (let i = 0; i < count; i++) {
    await game.page.evaluate((s) => window.__flow.advance(s, 3), i === 0 ? 0.1 : Number(a.every ?? 1.5));
    shots.push((await game.page.screenshot({ type: 'jpeg', quality: 88 })).toString('base64'));
  }
  if (game.errors.length) console.log('page errors:', [...new Set(game.errors)].slice(0, 5).join('\n'));
} finally {
  await game.close();
}
const out = `${root}${a.out ?? 'build/look'}`;
await mkdir(new URL('.', `file://${out}`), { recursive: true });
const browser = await chromium.launch({ channel: 'chrome' });
try {
  const page = await browser.newPage({ viewport: { width: 1920, height: Math.ceil(shots.length / 3) * 360 } });
  await page.setContent(`<body style="margin:0;display:grid;grid-template-columns:repeat(3,640px);gap:0">${shots.map((s) => `<img width=640 height=360 src="data:image/jpeg;base64,${s}">`).join('')}</body>`);
  await writeFile(`${out}.jpg`, await page.screenshot({ type: 'jpeg', quality: 88 }));
} finally {
  await browser.close();
}
console.log(`${out}.jpg`);
