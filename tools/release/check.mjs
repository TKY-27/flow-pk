#!/usr/bin/env node
// Builds the release and looks at it as Cloudflare would serve it: `wrangler pages dev` on this machine, nothing is sent anywhere.
//   node tools/release/check.mjs [--build] [--final] [--port 5189]
// --final refuses the example address in release.json; `pnpm deploy:cloudflare` uses it.
import { spawn, spawnSync } from 'node:child_process';
import { readdir, readFile, stat } from 'node:fs/promises';
import { join } from 'node:path';
import { chromium, firefox } from 'playwright';
import { parseArgs } from '../browser.mjs';
import { address, PAGES } from './pages.mjs';

const args = parseArgs(process.argv.slice(2));
const root = new URL('../../', import.meta.url).pathname;
const dist = join(root, 'dist');
let failed = 0;
const check = (what, ok, detail = '') => {
  if (!ok) failed++;
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${detail ? `: ${detail}` : ''}`);
};

if (args.build) {
  for (const [cmd, ...rest] of [['node_modules/.bin/tsc', '--noEmit'], ['node_modules/.bin/vite', 'build', '--logLevel', 'error']]) {
    const r = spawnSync(cmd, rest, { cwd: root, stdio: 'inherit' });
    if (r.status) process.exit(r.status);
  }
}

// What is in the folder ------------------------------------------------------------------------------------------------
const files = (await readdir(dist, { recursive: true, withFileTypes: true })).filter((e) => e.isFile()).map((e) => join(e.parentPath, e.name));
const sizes = await Promise.all(files.map((f) => stat(f).then((s) => s.size)));
const name = (f) => f.slice(dist.length + 1);
const total = sizes.reduce((a, b) => a + b, 0);
check('no file above 25 MiB', sizes.every((s) => s <= 25 * 1048576), `largest ${(Math.max(...sizes) / 1e6).toFixed(1)} MB, ${name(files[sizes.indexOf(Math.max(...sizes))])}`);
check('300 MB in total', total <= 300e6, `${(total / 1e6).toFixed(1)} MB in ${files.length} files`);
check('no source maps', !files.some((f) => f.endsWith('.map')));
const secret = /\/Users\/|\/home\/[a-z]|node_modules\/\.pnpm|sourceMappingURL|BEGIN [A-Z ]*PRIVATE KEY|[\w.+-]+@(?:gmail|icloud|outlook|privaterelay)\.[a-z.]+/;
const leaks = [];
for (const f of files) {
  const hit = (await readFile(f)).toString('latin1').match(secret);
  if (hit) leaks.push(`${name(f)} has ${hit[0]}`);
}
check('no private paths, addresses or keys', leaks.length === 0, leaks.slice(0, 5).join('; '));
const hashed = files.map(name).filter((f) => f.startsWith('assets/') && !f.endsWith('.txt') && !/[.-][\w-]{8,10}\.\w+(\.gz)?$/.test(f));
check('every asset has a hash in its name', hashed.length === 0, hashed.slice(0, 5).join(', '));
for (const f of ['assets/ui/LICENSE-three.txt', 'assets/ui/LICENSE-MHR.txt', 'assets/fonts/OFL-Archivo.txt', 'assets/fonts/OFL-NotoSans.txt', 'social.jpg', 'favicon.ico', '404.html', '_headers']) check(`has ${f}`, files.some((x) => name(x) === f));
if (args.final) check('release.json has the real address', !address.endsWith('.example'), address);
else if (address.endsWith('.example')) console.log(`note ${address} is an example. Set "address" in release.json before the game is published`);

// As it is served ------------------------------------------------------------------------------------------------------
const port = Number(args.port ?? 5189);
const url = `http://127.0.0.1:${port}`;
const server = spawn('node_modules/.bin/wrangler', ['pages', 'dev', '--port', String(port), '--ip', '127.0.0.1', '--log-level', 'warn'], { cwd: root, detached: true, stdio: ['ignore', 'pipe', 'pipe'], env: { ...process.env, WRANGLER_SEND_METRICS: 'false', CI: '1' } });
let log = '';
for (const s of [server.stdout, server.stderr]) s.on('data', (d) => (log += d));
const stop = () => {
  try {
    process.kill(-server.pid, 'SIGTERM');
  } catch {
    // It has ended by itself.
  }
};
try {
  for (let i = 0; ; i++) {
    if (await fetch(url).then((r) => r.ok, () => false)) break;
    if (i > 240 || server.exitCode !== null) throw new Error(`wrangler pages dev did not start: ${log.slice(-600)}`);
    await new Promise((r) => setTimeout(r, 250));
  }
  const get = (path) => fetch(url + path, { redirect: 'manual' });
  const one = (pattern) => name(files.find((f) => pattern.test(f)) ?? '');
  for (const [what, pattern, type] of [
    ['wasm', /\.wasm$/, 'application/wasm'], ['avif', /\.avif$/, 'image/avif'], ['opus', /\.opus$/, 'audio/'], ['glb', /\.glb$/, 'model/gltf-binary'], ['packed', /\.gz$/, 'application/gzip'],
    ['font', /\.woff2$/, 'font/woff2'], ['script', /\.js$/, /^(text|application)\/javascript/], ['style', /\.css$/, 'text/css'], ['ktx2', /\.ktx2$/, 'image/ktx2'],
  ]) {
    const path = one(pattern);
    const r = await get(`/${path}`);
    await r.body?.cancel();
    const [t, c] = [r.headers.get('content-type') ?? '', r.headers.get('cache-control')];
    check(`${what} is served as ${type}, for ever`, r.status === 200 && (type instanceof RegExp ? type.test(t) : t.startsWith(type)) && c === 'public, max-age=31536000, immutable' && (what !== 'packed' || !r.headers.get('content-encoding')), `${t}, ${c}`);
  }
  for (const p of PAGES) {
    const r = await get(p.path);
    const html = await r.text();
    const ok = r.status === 200 && html.includes(`<html lang="${p.lang}"`) && html.includes(`<link rel="canonical" href="${address}${p.path}"`) && (html.match(/hreflang="/g)?.length ?? 0) >= PAGES.length + 1 && html.includes('application/ld+json') && html.includes(p.lead);
    const c = r.headers.get('cache-control') ?? '';
    check(`page ${p.path}`, ok && /max-age=0/.test(c) && (r.headers.get('content-security-policy') ?? '').includes("default-src 'none'"), c);
    JSON.parse(html.match(/ld\+json">([^<]+)</)[1]);
  }
  for (const [path, type] of [['/robots.txt', 'text/plain'], ['/sitemap.xml', 'xml'], ['/site.webmanifest', 'manifest+json'], ['/favicon.ico', 'image/'], ['/social.jpg', 'image/jpeg']]) {
    const r = await get(path);
    await r.body?.cancel();
    check(path, r.status === 200 && (r.headers.get('content-type') ?? '').includes(type), r.headers.get('content-type') ?? '');
  }
  check('unknown address is 404', (await get('/assets/nothing.bin')).status === 404);

  // In browsers --------------------------------------------------------------------------------------------------------
  const errors = [];
  const watch = (page) => {
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  };
  const chrome = await chromium.launch({ channel: 'chrome', headless: true, args: ['--enable-unsafe-webgpu', '--use-angle=metal', '--ignore-gpu-blocklist'] });
  try {
    const page = await chrome.newPage({ viewport: { width: 1280, height: 720 } });
    watch(page);
    await page.goto(`${url}/?auto=0`);
    await page.waitForFunction(() => window.__game?.timing.textures || document.documentElement.dataset.error, null, { timeout: 120000 })
      .catch(async (e) => { throw new Error(`${e.message} ${JSON.stringify(await page.evaluate(() => window.__game?.timing))} ${[...new Set(errors)].slice(0, 6).join(' | ')}`); });
    await page.keyboard.press('Enter');
    await page.waitForTimeout(300);
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => window.__game.stage.active, null, { timeout: 20000 });
    await page.keyboard.down('Space');
    await page.waitForFunction(() => window.__game.run?.hunt.tick > 60, null, { timeout: 60000 });
    await page.keyboard.up('Space');
    check('the game plays under the policy, without an error', errors.length === 0, [...new Set(errors)].slice(0, 6).join(' | '));
  } finally {
    await chrome.close();
  }
  errors.length = 0;
  const none = await firefox.launch({ headless: true, firefoxUserPrefs: { 'dom.webgpu.enabled': false } }).catch(() => null);
  if (!none) console.log('skip Firefox is not installed for Playwright');
  else {
    try {
      const page = await none.newPage();
      watch(page);
      let bytes = 0;
      page.on('response', async (r) => (bytes += (await r.body().catch(() => '')).length));
      const began = performance.now();
      await page.goto(`${url}/ja/`);
      await page.waitForFunction(() => document.querySelector('.boot-words h1'), null, { timeout: 10000 });
      const ms = Math.round(performance.now() - began);
      const words = await page.evaluate(() => [document.querySelector('.boot-words h1').textContent, getComputedStyle(document.getElementById('about')).display]);
      check('a browser without WebGPU gets the page about the game', words[1] === 'block' && /FlowPK/.test(words[0]) && errors.length === 0 && bytes < 1.5e6, `${ms} ms, ${(bytes / 1000).toFixed(0)} kB, "${words[0]}" ${errors.join(' | ')}`);
    } finally {
      await none.close();
    }
  }
} finally {
  stop();
}
console.log(failed ? `${failed} checks failed` : 'ready to be published');
process.exitCode = failed ? 1 : 0;
