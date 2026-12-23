#!/usr/bin/env node
// A piece of a bot's run through the runner's eyes, as one sheet of frames with the time on each.
//   node tests/pursuit/film.mjs --task normal,average,2 [--from 0] [--to 60] [--step 2] [--fps 24] [--cols 5] [--width 384] [--port 5187]
//                               [--back 40,42] [--size 1920x1080 --crop w:h:x:y] [--out build/hunt/film.jpg]
// --back a,b looks over the shoulder between these seconds. Runs are the same as in Node, so `trace.mjs` tells what is in the picture,
// unless course.json has a `restart`: the game starts there and Node does not. Map, course and collision always come from public/assets/world.
import { spawnSync } from 'node:child_process';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { openGame, parseArgs } from '../../tools/browser.mjs';

const args = parseArgs(process.argv.slice(2));
const [difficulty, bot, seed] = (args.task ?? 'normal,average,1').split(',');
const from = Number(args.from ?? 0);
const to = Number(args.to ?? 60);
const step = Number(args.step ?? 2);
const cols = Number(args.cols ?? 5);
const width = Number(args.width ?? 384);
const [w, h] = (args.size ?? '960x540').split('x').map(Number);
const crop = args.crop ? `crop=${args.crop},` : '';
const back = args.back ? args.back.split(',').map(Number) : null;
const dir = await mkdtemp(join(tmpdir(), 'film-'));
const game = await openGame({ port: args.port ? Number(args.port) : 5187, scene: 'game', width: w, height: h, params: { start: difficulty, bot, seed, set: 'lang:en', ...args.params } });
try {
  const { page, errors } = game;
  await page.evaluate(() => {
    const label = document.createElement('div');
    label.id = 'film';
    label.style.cssText = 'position:fixed;left:8px;top:6px;z-index:9999;font:600 26px monospace;color:#fff;background:#000a;padding:2px 8px';
    document.body.append(label);
  });
  // In pieces, because a page that is busy for a minute counts as dead.
  for (let t = 0; t < from; t += 20) await page.evaluate((k) => {
    const g = window.__game;
    for (let i = 0; i < k * 120 && !g.run?.outcome; i++) g.fixed();
  }, Math.min(20, from - t));
  let n = 0;
  let last;
  for (let t = from; t <= to; t += step) {
    const behind = back !== null && t >= back[0] && t <= back[1];
    const state = await page.evaluate(async ([seconds, look, fps]) => {
      const g = window.__game;
      if (look && !g.glancing) {
        g.glancing = g.pilot.frame;
        const { pilot } = g;
        pilot.frame = () => {
          const f = g.glancing.call(pilot);
          return { ...f, input: { ...f.input, glance: 2.6 } };
        };
      } else if (!look && g.glancing) {
        g.pilot.frame = g.glancing;
        g.glancing = null;
      }
      await window.__flow.advance(seconds, Math.max(6, Math.round(seconds * fps)));
      const s = window.__flow.state();
      document.getElementById('film').textContent = `${s.seconds.toFixed(1)} ${s.alarm}`;
      return { seconds: s.seconds, outcome: s.outcome };
    }, [t === from ? 0.1 : step, behind, Number(args.fps ?? 24)]);
    last = state;
    await page.screenshot({ path: join(dir, `${String(n++).padStart(3, '0')}.jpg`), type: 'jpeg', quality: 88 });
    if (state.outcome) break;
  }
  const out = args.out ?? 'build/hunt/film.jpg';
  spawnSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', join(dir, '%03d.jpg'), '-vf', `${crop}scale=${width}:-1,tile=${cols}x${Math.ceil(n / cols)}`, '-frames:v', '1', '-q:v', '4', out], { stdio: 'inherit' });
  console.log(out, JSON.stringify(last), errors.length ? [...new Set(errors)].slice(0, 3) : 'no errors');
} finally {
  await game.close();
  await rm(dir, { recursive: true });
}
