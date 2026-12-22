#!/usr/bin/env node
// Where the main thread spends the start: from navigation to the title, to ready, and from "Run" to control.
//   node tools/play/profile.mjs --port 5188 [--top 14]
import { chromium } from 'playwright';
import { parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
const browser = await chromium.launch({ channel: 'chrome', headless: true, args: ['--enable-unsafe-webgpu', '--use-angle=metal', '--ignore-gpu-blocklist'] });
try {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Profiler.enable');
  await cdp.send('Profiler.setSamplingInterval', { interval: 500 });
  const part = async (name, action) => {
    await cdp.send('Profiler.start');
    const t = performance.now();
    await action();
    const { profile } = await cdp.send('Profiler.stop');
    const byId = new Map(profile.nodes.map((n) => [n.id, n]));
    const parent = new Map(profile.nodes.flatMap((n) => (n.children ?? []).map((c) => [c, n.id])));
    const own = {}, all = {};
    const label = (n) => `${n.callFrame.functionName || '(anonymous)'} ${n.callFrame.url.split('/').slice(-2).join('/').split('?')[0]}:${n.callFrame.lineNumber + 1}`;
    profile.samples.forEach((id, i) => {
      const ms = profile.timeDeltas[i] / 1000;
      const leaf = byId.get(id);
      if (['(idle)', '(program)'].includes(leaf.callFrame.functionName)) return;
      own[label(leaf)] = (own[label(leaf)] ?? 0) + ms;
      const seen = new Set();
      for (let k = id; k !== undefined; k = parent.get(k)) {
        const l = label(byId.get(k));
        if (!seen.has(l)) all[l] = (all[l] ?? 0) + ms;
        seen.add(l);
      }
    });
    const top = (o, n) => Object.entries(o).sort((a, b) => b[1] - a[1]).slice(0, n).map(([k, v]) => `    ${v.toFixed(0).padStart(5)} ms  ${k}`).join('\n');
    console.log(`${name}: ${(performance.now() - t).toFixed(0)} ms\n  own\n${top(own, Number(args.top ?? 14))}\n  with what they call\n${top(all, Number(args.top ?? 14) * 2)}`);
  };
  await part('to the title', async () => {
    await page.goto(`http://127.0.0.1:${args.port ?? 5188}/?auto=0&set=lang:en`);
    await page.waitForFunction(() => document.querySelector('.ui[data-screen]'), null, { timeout: 60000 });
  });
  await part('to ready', () => page.waitForFunction(() => window.__game.timing.ready, null, { timeout: 60000 }));
  await page.keyboard.press('Enter');
  await page.waitForTimeout(150);
  await part('from Run to control', async () => {
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => window.__game.run && window.__game.ui.phase !== 'title', null, { timeout: 30000 });
    await page.keyboard.down('Space');
    await page.waitForFunction(() => window.__game.run.hunt.tick > 0 && !window.__game.stage.active, null, { timeout: 30000 });
  });
} finally {
  await browser.close();
}
