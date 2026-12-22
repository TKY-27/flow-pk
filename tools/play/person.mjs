#!/usr/bin/env node
// Walks through the game as a person does: real keys and mouse on the title, intro, run, pause, focus loss, death, restart, title.
//   node tools/play/person.mjs [--port 5187] [--out build/play/person] [--size 1280x720]
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { openGame, parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
const out = args.out ?? 'build/play/person';
const [width, height] = (args.size ?? '1280x720').split('x').map(Number);
await mkdir(out, { recursive: true });
const game = await openGame({ port: args.port && Number(args.port), scene: 'game', params: { auto: '0', quality: 'low', seed: '5', ...args.params }, width, height, vsync: true });
const { page, errors } = game;
const state = () => page.evaluate(() => { const s = window.__flow.state(); return { state: s.state, screen: s.screen, seconds: s.seconds, tick: s.tick, scale: window.__game.app.loop.timeScale, locked: !!document.pointerLockElement, stage: window.__game.stage.active, x: s.position?.x, z: s.position?.z, yaw: s.yaw, outcome: s.outcome, restarted: s.restarted, mix: s.audio?.mix, music: s.audio?.music?.section, line: s.dialogue?.line }; });
const shot = (name) => page.screenshot({ path: join(out, `${name}.jpg`), type: 'jpeg', quality: 88 });
let failed = 0;
const check = (what, ok, detail = '') => { if (!ok) failed++; console.log(`${ok ? 'ok  ' : 'FAIL'} ${what} ${detail}`); };
const until = async (what, f, ms = 8000) => {
  const t0 = Date.now();
  let s = await state();
  while (!f(s) && Date.now() - t0 < ms) { await page.waitForTimeout(60); s = await state(); }
  check(what, f(s), `${Date.now() - t0} ms ${f(s) ? '' : JSON.stringify(s)}`);
  return s;
};
const wait = (ms) => page.waitForTimeout(ms);
try {
  await until('title', (s) => s.screen === 'title');
  await wait(800);
  await shot('01-title');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await until('choice of runner', (s) => s.screen === 'runner');
  await wait(1500);
  await shot('02-runner');
  await page.keyboard.press('Escape');
  await until('back on the title', (s) => s.screen === 'title');
  await page.keyboard.press('ArrowUp');
  await page.keyboard.press('Enter');
  await until('difficulty', (s) => s.screen === 'difficulty');
  await wait(500);
  await shot('03-difficulty');
  await page.keyboard.press('Enter');
  await until('intro plays', (s) => s.stage && s.state === 'run');
  await wait(2500);
  await shot('04-intro');
  await page.keyboard.down('Space');
  const skipped = await until('holding the key skips it', (s) => !s.stage, 3000);
  await page.keyboard.up('Space');
  check('pointer is captured', skipped.locked);
  await page.keyboard.down('KeyW');
  await page.keyboard.down('ShiftLeft');
  await wait(1700);
  for (let i = 0; i < 10; i++) { await page.mouse.move(640 + i * 12, 360); await wait(16); }
  const ran = await state();
  check('keys move the runner', Math.hypot(ran.x - skipped.x, ran.z - skipped.z) > 2, `${Math.hypot(ran.x - skipped.x, ran.z - skipped.z).toFixed(1)} m`);
  await shot('05-running');
  await page.keyboard.up('KeyW');
  await page.keyboard.up('ShiftLeft');
  await page.keyboard.press('Escape');
  const paused = await until('Escape pauses', (s) => s.state === 'paused' && s.screen === 'pause', 2000);
  await wait(700);
  const still = await state();
  check('the clock stands', still.tick === paused.tick && still.scale === 0, `mix ${still.mix}`);
  await shot('06-pause');
  await page.keyboard.press('Enter');
  const on = await until('Enter resumes', (s) => s.state === 'run' && s.tick > still.tick, 2000);
  await wait(1800);
  check('pointer comes back', (await state()).locked);
  await page.evaluate(() => window.dispatchEvent(new Event('blur')));
  await until('losing focus pauses', (s) => s.state === 'paused', 1500);
  await page.keyboard.press('Enter');
  await until('resumed', (s) => s.state === 'run', 1500);
  // A hold on the restart key.
  await page.keyboard.down('KeyR');
  const again = await until('holding R restarts', (s) => s.tick < on.tick && s.state === 'run' && s.tick > 0, 3000);
  await page.keyboard.up('KeyR');
  check('restart to first tick', again.restarted < 400, `${again.restarted.toFixed(0)} ms after the wall`);
  // Off the roof: straight up is not possible, so the test lets the hunt decide.
  await page.evaluate(() => window.__game.run.hunt.finish('caught'));
  await until('death shows', (s) => s.state === 'over', 2000);
  await wait(1200);
  await shot('07-dead');
  await page.keyboard.press('KeyR');
  await until('run again', (s) => s.state === 'run' && !s.outcome && s.tick > 0, 2500);
  await page.evaluate(() => window.__game.run.hunt.finish('extracted'));
  await until('extraction plays', (s) => s.stage, 2000);
  await wait(4000);
  await shot('08-extraction');
  await page.keyboard.down('Space');
  await until('skipped to the score', (s) => s.screen === 'score', 3000);
  await page.keyboard.up('Space');
  await wait(1200);
  await shot('09-score');
  await page.keyboard.press('Enter');
  await until('run again from the score', (s) => s.state === 'run' && !s.outcome && s.tick > 0, 2500);
  check('no console errors', errors.length === 0, [...new Set(errors)].slice(0, 5).join(' | '));
} finally {
  await game.close();
}
process.exitCode = failed ? 1 : 0;
