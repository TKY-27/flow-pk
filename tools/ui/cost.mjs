#!/usr/bin/env node
// What the HUD costs per displayed frame, over the real renderer. Run under tools/gpu-lock.sh.
//   node tools/ui/cost.mjs --port N [--seconds 6] [--size 1920x1080]
import { chromium } from 'playwright';
import { parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
const seconds = Number(args.seconds ?? 6);
const [width, height] = (args.size ?? '1920x1080').split('x').map(Number);
const browser = await chromium.launch({ channel: 'chrome', args: ['--enable-unsafe-webgpu', '--use-angle=metal', '--ignore-gpu-blocklist', '--disable-frame-rate-limit', '--disable-gpu-vsync'] });
const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: Number(args.dpr ?? 1) });
const cdp = await page.context().newCDPSession(page);
await cdp.send('Performance.enable');
await page.goto(`http://127.0.0.1:${args.port}/?scene=ui&auto=1&bg=block&lang=en&screen=hud&t=150&rounds=5&condition=.6`);
await page.waitForFunction(() => document.documentElement.dataset.posed, null, { timeout: 60000 });
await page.waitForTimeout(2500);

const read = async () => Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map((m) => [m.name, m.value]));
async function span(label, setup) {
  await page.evaluate(setup);
  await page.waitForTimeout(400);
  const a = await read();
  const f = await page.evaluate((s) => new Promise((done) => {
    const times = [], end = performance.now() + s * 1000;
    let last = performance.now();
    const next = (now) => {
      times.push(now - last);
      last = now;
      if (now < end) return void requestAnimationFrame(next);
      times.sort((a, b) => a - b);
      const at = (q) => times[Math.floor(q * (times.length - 1))];
      done({ frames: times.length, p50Ms: at(0.5), p95Ms: at(0.95), p99Ms: at(0.99) });
    };
    requestAnimationFrame(next);
  }), seconds);
  const b = await read();
  const per = (k) => ((b[k] - a[k]) / f.frames) * 1000;
  const row = { frames: f.frames, 'p50 ms': f.p50Ms, 'p95 ms': f.p95Ms, 'p99 ms': f.p99Ms, 'script ms': per('ScriptDuration'), 'style ms': per('RecalcStyleDuration'), 'layout ms': per('LayoutDuration') };
  return [label, Object.fromEntries(Object.entries(row).map(([k, v]) => [k, Number(v.toFixed(3))]))];
}
/** The interface is taken off the page and out of the loop, then put back, in turns, so that drift cannot favour either. */
const off = () => { const w = window.__ui; w.frame ??= w.ui.frame; w.ui.frame = () => undefined; document.querySelector('.ui').style.display = 'none'; };
const on = () => { const w = window.__ui; if (w.frame) w.ui.frame = w.frame; document.querySelector('.ui').style.display = ''; };
const rows = [];
for (const [label, setup] of [['without', off], ['with', on], ['without', off], ['with', on]]) rows.push(await span(label, setup));
console.table(Object.fromEntries(rows.map(([l, r], i) => [`${i} ${l}`, r])));
console.log('HUD update alone, 3000 calls:', await page.evaluate(() => {
  const { ui, host } = window.__ui;
  const f = { dt: 0.008, runTime: 100, player: { pos: { x: 300, y: 24, z: -400 }, yaw: 0, condition: 0.6 }, objective: { id: 'hospital', pos: { x: 860, y: 44, z: -518 } }, pursuers: [1, 2, 3, 4, 5].map((id) => ({ id, kind: 'warden', pos: { x: 290 + id * 9, y: 20 + id * 2, z: -390 }, sees: id % 2 === 0 })), rounds: 5 };
  void host;
  const times = [];
  for (let i = 0; i < 3000; i++) {
    f.player.pos.x = 100 + (i % 800);
    f.player.yaw = i * 0.01;
    const a = performance.now();
    ui.hud.frame(f);
    times.push(performance.now() - a);
  }
  times.sort((a, b) => a - b);
  return `p50 ${times[1500].toFixed(3)} ms, p95 ${times[2850].toFixed(3)} ms, p99 ${times[2970].toFixed(3)} ms`;
}));
await browser.close();
