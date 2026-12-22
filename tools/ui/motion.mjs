#!/usr/bin/env node
// Steps through one movement of the interface at exact times, however slow the machine is.
//   node tools/ui/motion.mjs --port N --from "screen=title" --keys ArrowDown,Enter [--at 0,40,80,130,220,400,700] [--out DIR]
import { mkdir } from 'node:fs/promises';
import { chromium } from 'playwright';
import { parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
const out = args.out ?? 'build/ui/motion';
await mkdir(out, { recursive: true });
const browser = await chromium.launch({ channel: 'chrome', args: ['--enable-unsafe-webgpu', '--use-angle=metal', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
await (await page.context().newCDPSession(page)).send('Emulation.setFocusEmulationEnabled', { enabled: true });
await page.goto(`http://127.0.0.1:${args.port}/?scene=ui&auto=1&bg=still&lang=${args.lang ?? 'en'}&${args.from ?? 'screen=title'}`);
await page.waitForFunction(() => document.documentElement.dataset.posed, null, { timeout: 40000 });
await page.waitForTimeout(700);
await page.evaluate((keys) => {
  for (const code of keys) (document.activeElement ?? document.body).dispatchEvent(new KeyboardEvent('keydown', { code, bubbles: true, cancelable: true }));
  document.body.getBoundingClientRect();
  window.moving = document.getAnimations();
  for (const a of window.moving) a.pause();
}, (args.keys ?? 'ArrowDown').split(','));
for (const t of (args.at ?? '0,40,80,130,220,400,700').split(',').map(Number)) {
  await page.evaluate((ms) => { for (const a of window.moving) a.currentTime = ms; }, t);
  await page.screenshot({ path: `${out}/${String(t).padStart(4, '0')}.png` });
}
console.log(await page.evaluate(() => [...new Set(window.moving.flatMap((a) => (a.effect.getKeyframes?.() ?? []).flatMap((k) => Object.keys(k))))].filter((k) => !['offset', 'computedOffset', 'easing', 'composite'].includes(k)).join(', ')));
await browser.close();
