#!/usr/bin/env node
// Screenshots and deterministic video from the running game.
import { spawn } from 'node:child_process';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { openGame, parseArgs } from './browser.mjs';

const HELP = `node tools/shot.mjs [options]
  --scene NAME          scene file in src/scenes (default: game)
  --port N              use a running dev server (default: start a private one)
  --param k=v           extra query parameter, repeatable
  --size WxH            output size (default 1920x1080)
  --out DIR             output directory (default build/shots)
  --settle N            frames drawn before each still, for temporal effects (default 48)

Stills (pick one):
  --views a,b           named viewpoints of the scene (default: all named ones)
  --cam x,y,z,yaw,pitch[,fov]   one explicit runtime-space pose, radians
  --file views.json     list of View objects
  --random N --seed S   N unselected viewpoints

Video:
  --video SECONDS       record deterministically at --fps (default 60) to video.mp4
  --from SECONDS        play this long before recording starts
  --script replay.json  [{t: seconds, input: {...}}] sent to the scene as time passes
  --sheet N             also write a contact sheet of N evenly spaced frames`;

const args = parseArgs(process.argv.slice(2));
if (args.help) {
  console.log(HELP);
  process.exit(0);
}

const [width, height] = (args.size ?? '1920x1080').split('x').map(Number);
const out = args.out ?? 'build/shots';
await mkdir(out, { recursive: true });

const run = (cmd, argv, feed) =>
  new Promise((resolve, reject) => {
    const p = spawn(cmd, argv, { stdio: [feed ? 'pipe' : 'ignore', 'ignore', 'inherit'] });
    p.on('error', reject);
    p.on('exit', (code) => (code === 0 ? resolve() : reject(new Error(`${cmd} exited with ${code}`))));
    feed?.(p.stdin);
  });

const game = await openGame({ port: args.port && Number(args.port), scene: args.scene, params: args.params, width, height });
try {
  const { page } = game;
  if (args.video) {
    const fps = Number(args.fps ?? 60);
    const frames = Math.round(Number(args.video) * fps);
    const script = args.script ? JSON.parse(await readFile(args.script, 'utf8')) : [];
    const file = join(out, 'video.mp4');
    let next = 0;
    const lead = Math.round(Number(args.from ?? 0) * fps);
    if (lead) await page.evaluate(([s, n]) => window.__flow.advance(s, n), [lead / fps, lead]);
    const encoder = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(fps), '-c:v', 'mjpeg', '-i', '-',
      '-c:v', 'libx264', '-crf', '16', '-pix_fmt', 'yuv420p', file], { stdio: ['pipe', 'ignore', 'inherit'] });
    const encoded = new Promise((resolve, reject) => {
      encoder.on('error', reject);
      encoder.on('exit', (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg exited with ${code}`))));
    });
    for (let f = 0; f < frames; f++) {
      while (next < script.length && script[next].t <= f / fps) await page.evaluate((i) => window.__flow.input(i), script[next++].input);
      await page.evaluate((s) => window.__flow.advance(s, 1), 1 / fps);
      const jpg = await page.screenshot({ type: 'jpeg', quality: 95 });
      if (!encoder.stdin.write(jpg)) await new Promise((r) => encoder.stdin.once('drain', r));
    }
    encoder.stdin.end();
    await encoded;
    if (args.sheet) {
      const n = Number(args.sheet);
      const cols = Math.ceil(Math.sqrt(n));
      const every = Math.max(1, Math.floor(frames / n));
      await run('ffmpeg', ['-y', '-loglevel', 'error', '-i', file, '-vf',
        `select=not(mod(n\\,${every})),scale=640:-1,tile=${cols}x${Math.ceil(n / cols)}`, '-frames:v', '1', join(out, 'sheet.png')]);
    }
    await writeFile(join(out, 'state.json'), JSON.stringify(await page.evaluate(() => window.__flow.state()), null, 1));
    console.log(file);
  } else {
    let views;
    if (args.cam) {
      const [x, y, z, yaw, pitch, fov] = args.cam.split(',').map(Number);
      views = [{ name: 'cam', pos: [x, y, z], yaw, pitch, fov }];
    } else if (args.file) views = JSON.parse(await readFile(args.file, 'utf8'));
    else if (args.random) views = await page.evaluate(([n, s]) => window.__flow.randomViews(n, s), [Number(args.random), Number(args.seed ?? 1)]);
    else {
      views = await page.evaluate(() => window.__flow.views());
      const wanted = args.views?.split(',');
      if (wanted) {
        const missing = wanted.filter((w) => !views.some((v) => v.name === w));
        if (missing.length) throw new Error(`Unknown views: ${missing.join(', ')}`);
        views = views.filter((v) => wanted.includes(v.name));
      }
    }
    if (views.length === 0) throw new Error('The scene offers no viewpoints');
    for (const [i, view] of views.entries()) {
      await page.evaluate((v) => window.__flow.setView(v), view);
      await page.evaluate((n) => window.__flow.advance(n / 60, n), Number(args.settle ?? 48));
      const file = join(out, `${view.name ?? `random-${args.seed ?? 1}-${String(i).padStart(2, '0')}`}.png`);
      await page.screenshot({ path: file });
      console.log(file, JSON.stringify(view));
    }
  }
  if (game.errors.length) {
    console.error(`Console errors:\n${[...new Set(game.errors)].join('\n')}`);
    process.exitCode = 1;
  }
} finally {
  await game.close();
}
