#!/usr/bin/env node
// Frames from the cutting room (src/scenes/cinema.ts), at exact times of a film or from free camera positions.
import { execFileSync } from 'node:child_process';
import { mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { openGame, parseArgs } from './browser.mjs';

const args = parseArgs(process.argv.slice(2));
if (args.help) {
  console.log(`node tools/cinema.mjs --port N [options]      one sheet of numbered frames: OUT/sheet.jpg and OUT/NNN.png
  --seq NAME            intro (default), extraction, failure
  --at 1,2.5,4          times in seconds
  --shot NAME --n 9     N frames spread over one shot; several shots: --shot 1,2,3
  --views file.json     [[x, y, z, yaw, pitch, lens], ...] instead, at the time --at (default 0)
  --size WxH (1280x720)  --cols N (3)  --width PX of one frame in the sheet (620)  --settle N (14)  --out DIR
Video: node tools/shot.mjs --scene cinema --param seq=intro --param from=12 --video 6 --sheet 16`);
  process.exit(0);
}
const [width, height] = (args.size ?? '1280x720').split('x').map(Number);
const out = args.out ?? 'build/cinema/frames';
await rm(out, { recursive: true, force: true });
await mkdir(out, { recursive: true });
const game = await openGame({ port: args.port && Number(args.port), scene: 'cinema', params: { seq: args.seq ?? 'intro', ...args.params }, width, height });
try {
  const { page } = game;
  const state = () => page.evaluate(() => window.__flow.state());
  const { shots } = await state();
  let list = (args.at ?? '0').split(',').map((t) => ({ t: Number(t) }));
  if (args.shot) {
    const n = Number(args.n ?? 9);
    list = args.shot.split(',').flatMap((name) => {
      const i = shots.findIndex((s) => s.name === name);
      if (i < 0) throw new Error(`No shot "${name}". There are ${shots.map((s) => s.name).join(', ')}`);
      const end = shots[i + 1]?.at ?? shots[i].at + 6;
      return Array.from({ length: n }, (_, k) => ({ t: shots[i].at + 0.02 + ((end - shots[i].at - 0.06) * k) / Math.max(1, n - 1) }));
    });
  } else if (args.views) list = JSON.parse(await readFile(args.views, 'utf8')).map((view) => ({ t: list[0].t, view }));
  const files = [];
  const log = [];
  for (const [i, { t, view }] of list.entries()) {
    await page.evaluate((c) => window.__flow.input(c), { seek: t, ...(view && { view }) });
    await page.evaluate((n) => window.__flow.advance(n / 60, n), Number(args.settle ?? 14));
    const file = join(out, `${String(i).padStart(3, '0')}.png`);
    await page.screenshot({ path: file });
    files.push(file);
    const s = await state();
    log.push(`${String(i).padStart(3, '0')} t=${t.toFixed(2)} shot=${s.shot} camera=${s.camera.map((v) => v.toFixed(2)).join(',')}`);
  }
  console.log(log.join('\n'));
  await writeFile(join(out, 'log.txt'), `${log.join('\n')}\n`);
  const cols = Math.min(files.length, Number(args.cols ?? 3));
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', '1', '-i', join(out, '%03d.png'), '-vf', `scale=${args.width ?? 620}:-2,tile=${cols}x${Math.ceil(files.length / cols)}:padding=4:color=white`, '-frames:v', '1', '-q:v', '3', join(out, 'sheet.jpg')]);
  if (game.errors.length) {
    console.error(`Console errors:\n${[...new Set(game.errors)].join('\n').slice(0, 1500)}`);
    process.exitCode = 1;
  }
} finally {
  await game.close();
}
