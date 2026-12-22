// Shared launcher: headless Chrome with real WebGPU, plus a private dev server when none is given.
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const root = fileURLToPath(new URL('..', import.meta.url));

const freePort = () =>
  new Promise((resolve, reject) => {
    const s = createServer();
    s.once('error', reject);
    s.listen(0, '127.0.0.1', () => {
      const { port } = s.address();
      s.close(() => resolve(port));
    });
  });

async function reachable(url) {
  try {
    return (await fetch(url)).ok;
  } catch {
    return false;
  }
}

/**
 * Opens the game with automation enabled and waits until it is ready.
 * @param {{port?: number, scene?: string, params?: Record<string,string>, width?: number, height?: number,
 *   vsync?: boolean, timeout?: number, headed?: boolean}} options
 */
export async function openGame(options = {}) {
  const { scene = 'game', params = {}, width = 1920, height = 1080, vsync = false, timeout = 120000, headed = false } = options;
  let server = null;
  let port = options.port;
  let cache = null;
  let died = '';
  if (!port) {
    port = await freePort();
    cache = mkdtempSync(join(tmpdir(), 'flowpk-vite-'));
    server = spawn(`${root}node_modules/.bin/vite`, ['--host', '127.0.0.1', '--port', String(port), '--strictPort'], {
      cwd: root,
      stdio: ['ignore', 'ignore', 'pipe'],
      env: { ...process.env, FLOW_HARNESS_CACHE: cache },
    });
    let log = '';
    server.stderr.on('data', (d) => (log += d));
    server.on('exit', () => (died = `The dev server exited: ${log.slice(0, 600)}`));
  }
  const base = `http://127.0.0.1:${port}/`;
  const stop = () => {
    server?.kill();
    if (cache) rmSync(cache, { recursive: true, force: true, maxRetries: 3 });
  };
  let browser;
  try {
    const deadline = Date.now() + 60000;
    while (!(await reachable(base))) {
      if (died) throw new Error(died);
      if (Date.now() > deadline) throw new Error(`No dev server at ${base}`);
      await new Promise((r) => setTimeout(r, 150));
    }
    browser = await chromium.launch({
      channel: 'chrome',
      headless: !headed,
      args: [
        '--enable-unsafe-webgpu',
        '--use-angle=metal',
        '--ignore-gpu-blocklist',
        '--autoplay-policy=no-user-gesture-required',
        ...(vsync ? [] : ['--disable-frame-rate-limit', '--disable-gpu-vsync']),
      ],
    });
    const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
    // Someone else's saved file must not reload the page in the middle of a check: the dev server's messages end here.
    await page.routeWebSocket(/./, () => {});
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('console', (m) => {
      if (m.type() === 'error') errors.push(m.text());
    });
    const query = new URLSearchParams({ auto: '1', dpr: '1', scene, ...params });
    await page.goto(`${base}?${query}`);
    await page.waitForFunction(() => document.documentElement.dataset.ready || document.documentElement.dataset.error, null, { timeout });
    const failure = await page.evaluate(() => document.documentElement.dataset.error);
    if (failure) throw new Error(`Game failed to start: ${failure}\n${errors.join('\n')}`);
    return {
      page,
      errors,
      async close() {
        await browser.close();
        stop();
      },
    };
  } catch (error) {
    await browser?.close();
    stop();
    throw error;
  }
}

/** Minimal `--key value` parser; repeated `--param k=v` collects query parameters. */
export function parseArgs(argv) {
  const out = { params: {} };
  for (let i = 0; i < argv.length; i++) {
    if (!argv[i].startsWith('--')) throw new Error(`Unexpected argument ${argv[i]}`);
    const key = argv[i].slice(2);
    const value = argv[i + 1] === undefined || argv[i + 1].startsWith('--') ? 'true' : argv[++i];
    if (key === 'param') {
      const [k, ...v] = value.split('=');
      out.params[k] = v.join('=');
    } else out[key] = value;
  }
  return out;
}
