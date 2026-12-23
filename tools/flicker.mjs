#!/usr/bin/env node
// Finds what flickers: surfaces that fight for one place, crawling edges. The camera creeps 2 mm a frame, so whatever changes should not.
//   node tools/flicker.mjs --port 5170 [--random 8 --seed 1] [--cam x,y,z,yaw,pitch,fov] [--quality medium] [--frames 10] [--out build/flicker]
// Then: uv run --project pipeline python tools/flicker.py build/flicker     marks and ranks the places, writes <view>-map.jpg
import { mkdir, writeFile } from 'node:fs/promises';
import { openGame, parseArgs } from './browser.mjs';

const args = parseArgs(process.argv.slice(2));
const out = args.out ?? 'build/flicker';
const frames = Number(args.frames ?? 10);
await mkdir(out, { recursive: true });
const game = await openGame({ port: args.port && Number(args.port), scene: 'city', width: 1512, height: 850, params: { quality: args.quality ?? 'medium', dpr: args.dpr ?? '2', ...args.params } });
const { page, errors } = game;
try {
  const views = args.cam
    ? args.cam.split(';').map((c, i) => { const [x, y, z, yaw, pitch, fov = 74] = c.split(',').map(Number); return { name: `cam${i}`, pos: [x, y, z], yaw, pitch, fov }; })
    : (await page.evaluate(([n, s]) => window.__flow.randomViews(n, s), [Number(args.random ?? 8), Number(args.seed ?? 1)])).map((v, i) => ({ ...v, name: `s${args.seed ?? 1}-${String(i).padStart(2, '0')}` }));
  await writeFile(`${out}/views-${args.seed ?? 'cam'}.json`, JSON.stringify(views));
  for (const v of views) {
    await page.evaluate(async (view) => { window.__flow.setView(view); await window.__flow.advance(1, 50); }, v);
    for (let i = 0; i < frames; i++) {
      await page.evaluate(async ([view, s]) => {
        const [x, y, z] = view.pos;
        window.__flow.setView({ ...view, pos: [x - Math.sin(view.yaw) * s + Math.cos(view.yaw) * s, y, z - Math.cos(view.yaw) * s - Math.sin(view.yaw) * s] });
        await window.__flow.advance(1 / 60, 1);
      }, [v, (i + 1) * 0.002]);
      await page.screenshot({ path: `${out}/${v.name}-${String(i).padStart(2, '0')}.png`, scale: 'css' });
    }
  }
  if (errors.length) console.log([...new Set(errors)].slice(0, 5).join('\n'));
} finally {
  await game.close();
}
