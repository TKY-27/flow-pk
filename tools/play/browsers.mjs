#!/usr/bin/env node
// Opens a build in WebKit, Firefox and installed Chrome channels, says what each can do, and plays the first seconds where it can.
//   node tools/play/browsers.mjs --url http://127.0.0.1:5189 [--only webkit,firefox,chrome,msedge] [--out build/play/browsers]
import { mkdir } from 'node:fs/promises';
import { chromium, firefox, webkit } from 'playwright';
import { parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
const out = args.out ?? 'build/play/browsers';
await mkdir(out, { recursive: true });
const kinds = {
  webkit: () => webkit.launch({ headless: true }),
  firefox: () => firefox.launch({ headless: true, firefoxUserPrefs: { 'dom.webgpu.enabled': true, 'gfx.webgpu.ignore-blocklist': true } }),
  chrome: () => chromium.launch({ channel: 'chrome', headless: true, args: ['--enable-unsafe-webgpu', '--use-angle=metal', '--ignore-gpu-blocklist'] }),
  msedge: () => chromium.launch({ channel: 'msedge', headless: true, args: ['--enable-unsafe-webgpu', '--use-angle=metal', '--ignore-gpu-blocklist'] }),
};
for (const name of (args.only ?? 'webkit,firefox,chrome,msedge').split(',')) {
  const browser = await kinds[name]().catch(() => null);
  if (!browser) {
    console.log(`${name}: not on this machine`);
    continue;
  }
  const errors = [];
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
    page.on('response', (r) => r.status() >= 400 && errors.push(`${r.status()} ${r.url()}`));
    const began = performance.now();
    await page.goto(`${args.url}/?auto=0&set=lang:en,quality:low`);
    const gpu = await page.evaluate(async () => {
      const a = await navigator.gpu?.requestAdapter();
      return !navigator.gpu ? 'no WebGPU' : !a ? 'WebGPU without an adapter' : `WebGPU, ${a.info?.vendor || 'unnamed'}, BC textures ${a.features.has('texture-compression-bc') ? 'yes' : 'no'}`;
    });
    // Playwright's own waiting needs `eval` in WebKit, which the policy of the page forbids. Asking from outside does not.
    const until = async (ask, limit) => {
      for (const t0 = performance.now(); performance.now() - t0 < limit; await new Promise((r) => setTimeout(r, 200))) {
        const v = await page.evaluate(ask);
        if (v) return v;
      }
      return 'nothing';
    };
    const end = await until(() => (document.documentElement.dataset.error && document.querySelector('.boot-words h1') && 'message') || (window.__game?.timing.ready && 'ready'), 90000);
    const ms = Math.round(performance.now() - began);
    if (end === 'ready') {
      await page.keyboard.press('Enter');
      await page.waitForTimeout(400);
      for (let i = 0; i < 2; i++) await page.keyboard.press('ArrowDown');
      await page.keyboard.press('Enter');
      await until(() => window.__game.run?.hunt.tick > 0, 20000);
      await page.waitForTimeout(3000);
    }
    const own = [...errors]; // WebKit reports the style sheet that a screenshot adds
    await page.screenshot({ path: `${out}/${name}.jpg`, type: 'jpeg', quality: 80, caret: 'initial' });
    console.log(`${name} ${browser.version()}: ${gpu}; ${end} after ${ms} ms; ${await page.evaluate(() => JSON.stringify({ ticks: window.__game?.run?.hunt.tick, timing: window.__game?.timing, words: document.querySelector('.boot-words h1')?.textContent, sound: window.__game?.audio?.context.state }))}; ${own.length ? [...new Set(own)].slice(0, 4).join(' | ') : 'no errors'}`);
  } finally {
    await browser.close();
  }
}
