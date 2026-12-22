#!/usr/bin/env node
// Production build with compressed data, and what a cold start costs over a slow line.
//   node tools/play/dist.mjs --build                      dist/ and what it weighs
//   node tools/play/dist.mjs --measure [--mbit 100] [--latency 20] [--log FILE]    time and bytes to title and first playable
//                                                         frame; --log writes when each file was asked for and had arrived
import { spawnSync } from 'node:child_process';
import { createReadStream } from 'node:fs';
import { readdir, readFile, stat, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { extname, join } from 'node:path';
import { promisify } from 'node:util';
import { gzip } from 'node:zlib';
import { chromium } from 'playwright';
import { parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
const root = new URL('../../', import.meta.url).pathname;
const dist = join(root, 'dist');
const files = async () => (await readdir(dist, { recursive: true, withFileTypes: true })).filter((e) => e.isFile()).map((e) => join(e.parentPath, e.name));

if (args.build) {
  const r = spawnSync('node_modules/.bin/vite', ['build', '--logLevel', 'error'], { cwd: root, stdio: 'inherit' });
  if (r.status) process.exit(r.status);
  let total = 0;
  const by = {};
  for (const f of await files()) {
    const { size } = await stat(f);
    total += size;
    const k = f.slice(dist.length + 1).split('/').slice(0, 2).join('/').replace(/\/[^/]*\.\w+$/, '/build');
    by[k] = (by[k] ?? 0) + size;
  }
  console.log(`dist ${(total / 1e6).toFixed(1)} MB:`, Object.entries(by).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k} ${(v / 1e6).toFixed(1)}`).join(', '));
}

if (args.measure) {
  const rate = (Number(args.mbit ?? 100) * 1e6) / 8;
  const latency = Number(args.latency ?? 20);
  const type = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.wasm': 'application/wasm', '.woff2': 'font/woff2', '.avif': 'image/avif', '.opus': 'audio/ogg', '.jpg': 'image/jpeg', '.gz': 'application/gzip' };
  let free = 0; // when the line is free again
  let bytes = 0;
  const log = [];
  const zip = promisify(gzip);
  const server = createServer(async (req, res) => {
    const path = decodeURIComponent(req.url.split('?')[0]);
    const file = join(dist, path === '/' ? 'index.html' : path);
    const size = await stat(file).then((s) => s.size, () => -1);
    await new Promise((r) => setTimeout(r, latency));
    if (size < 0) return void res.writeHead(404).end();
    const text = ['.html', '.js', '.css'].includes(extname(file));
    const body = text ? await zip(await readFile(file)) : null;
    res.writeHead(200, { 'cache-control': path.startsWith('/assets/') ? 'public, max-age=31536000, immutable' : 'no-cache', 'content-type': type[extname(file)] ?? 'application/octet-stream', 'content-length': body ? body.length : size, ...(text && { 'content-encoding': 'gzip' }) });
    const entry = [path, body ? body.length : size, Math.round(performance.now() - began), 0];
    log.push(entry);
    for await (const chunk of body ? [body] : createReadStream(file, { highWaterMark: 65536 })) {
      const now = performance.now();
      free = Math.max(free, now) + (chunk.length / rate) * 1000;
      bytes += chunk.length;
      if (free - now > 4) await new Promise((r) => setTimeout(r, free - now));
      if (!res.write(chunk)) await new Promise((r) => res.once('drain', r));
    }
    res.end();
    entry[3] = Math.round(performance.now() - began);
  });
  let began = performance.now();
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ channel: 'chrome', headless: true, args: ['--enable-unsafe-webgpu', '--use-angle=metal', '--ignore-gpu-blocklist'] });
  try {
    const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
    began = performance.now();
    const since = () => ((performance.now() - began) / 1000).toFixed(1);
    await page.goto(`http://127.0.0.1:${server.address().port}/?auto=0&set=lang:en`);
    await page.waitForFunction(() => document.querySelector('.ui[data-screen]') || document.documentElement.dataset.error, null, { timeout: 180000 });
    void page.waitForFunction(() => window.__game?.timing.ready, null, { timeout: 60000 }).then(() => log.push(['/READY', 0, Math.round(performance.now() - began), 0]));
    log.push(['/TITLE', 0, Math.round(performance.now() - began), 0]);
    const title = { s: since(), MB: (bytes / 1e6).toFixed(1) };
    await page.keyboard.press('Enter');
    await page.waitForTimeout(150);
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => window.__game?.run, null, { timeout: 12000 }).catch(async (e) => { console.log(await page.evaluate(() => ({ screen: document.querySelector('.ui')?.dataset.screen, phase: window.__game?.ui.phase, state: window.__game?.state, error: document.documentElement.dataset.error })), errors.slice(0, 5)); await page.screenshot({ path: 'build/play/dist.jpg', type: 'jpeg' }); throw e; });
    await page.keyboard.down('Space'); // skips the intro
    await page.waitForFunction(() => window.__game.run.hunt.tick > 0 && !window.__game.stage.active, null, { timeout: 30000 });
    await page.keyboard.up('Space');
    const control = await page.evaluate(() => window.__flow.state().timing);
    console.log(`at ${args.mbit ?? 100} Mbit/s and ${latency} ms, cold: title after ${title.s} s and ${title.MB} MB; ready to play after ${(control.ready / 1000).toFixed(1)} s and ${(log.filter((e) => e[3] && e[3] <= log.find((r) => r[0] === '/READY')[2]).reduce((s, e) => s + e[1], 0) / 1e6).toFixed(1)} MB; in control after ${since()} s and ${(bytes / 1e6).toFixed(1)} MB`);
    if (args.log) await writeFile(args.log, JSON.stringify(log.map(([p, n, a, b]) => ({ p, n, a, b }))));
    console.log('stages, ms:', JSON.stringify(control));
    const group = {};
    for (const [p, n] of log) { const k = /\/(chunks|props|textures\/low|collision)\//.exec(p) ? p.replace(/.*\/(chunks|props|low|collision)\/.*?([._]lod\d)?(\.\w+)*$/, '$1$2') : /world\/light/.test(p) ? 'light' : p.split('/').slice(1, 3).join('/').replace(/\/[^/]*\.\w+$/, '/build'); group[k] = (group[k] ?? 0) + n; }
    console.log('requested by now:', Object.entries(group).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k} ${(v / 1e6).toFixed(1)}`).join(', '));
    console.log(errors.length ? [...new Set(errors)].slice(0, 5) : 'no errors');
  } finally {
    await browser.close();
    server.close();
    server.closeAllConnections();
  }
}
