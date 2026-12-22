#!/usr/bin/env node
// Every screen of the interface, in every language, at every size: pictures to look at and checks that need no eye.
import { mkdir } from 'node:fs/promises';
import { parseArgs } from '../browser.mjs';
import { chromium } from 'playwright';

const HELP = `node tools/ui/review.mjs --port N [options]
  --screens a,b   names from the list below (default: all)
  --langs a,b     default: en,ja,zh-Hans,zh-Hant
  --sizes a,b     default: 1280x720,1920x1080,3440x1440
  --out DIR       default: build/ui/review
  --bg MODE       still (default, fast) or block (the real renderer)
  --dpr N         device pixel ratio (default 1)
  --no-shots      only the checks`;

const args = parseArgs(process.argv.slice(2).map((a) => (a === '--help' ? '--help' : a)));
/** Screen name in the file, and what to ask ?scene=ui for. */
const SCREENS = {
  loading: 'screen=loading', failed: 'screen=failed', memory: 'screen=memory', title: 'screen=title', difficulty: 'screen=difficulty', runner: 'screen=runner',
  picture: 'screen=settings&page=picture', motion: 'screen=settings&page=motion', help: 'screen=settings&page=help', input: 'screen=settings&page=input&focus=curve',
  subtitles: 'screen=settings&page=subtitles', sound: 'screen=settings&page=sound&focus=output', language: 'screen=settings&page=language',
  controls: 'screen=controls', controlsPad: 'screen=controls&pad=playstation', pause: 'screen=pause&focus=quit', credits: 'screen=credits', runs: 'screen=runs', runsEmpty: 'screen=runs&empty=1',
  hud: 'screen=hud&t=150&rounds=5&condition=.6&hurt=1', hudAway: 'screen=hud&t=640&pad=xbox', skip: 'screen=skip', dead: 'screen=dead', score: 'screen=score', scoreSlow: 'screen=score&slow=1',
};
if (args.help || !args.port) {
  console.log(`${HELP}\n\n  Screens: ${Object.keys(SCREENS).join(', ')}`);
  process.exit(args.help ? 0 : 1);
}
const list = (v, all) => (v ? v.split(',') : all);
const screens = list(args.screens, Object.keys(SCREENS)), langs = list(args.langs, ['en', 'ja', 'zh-Hans', 'zh-Hant']), sizes = list(args.sizes, ['1280x720', '1920x1080', '3440x1440']);
const out = args.out ?? 'build/ui/review';
await mkdir(out, { recursive: true });

/** Runs in the page. Returns what a careful proofreader would underline. */
function inspect() {
  const found = [];
  const say = (el, what) => found.push(`${what}: ${(el.textContent ?? '').trim().slice(0, 50)} <${el.className?.baseVal ?? el.className ?? el.tagName}>`);
  const shown = (el) => el.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  const roots = [...document.querySelectorAll('.ui, #boot')].filter(shown);
  for (const root of roots) {
    const leaves = [...root.querySelectorAll('*')].filter((el) => shown(el) && [...el.childNodes].some((n) => n.nodeType === 3 && n.data.trim()) && !el.closest('.sr'));
    const boxes = [];
    for (const el of leaves) {
      const range = document.createRange();
      range.selectNodeContents(el);
      const box = range.getBoundingClientRect();
      if (!box.width) continue;
      if (!el.closest('.credits') && (box.left < -1 || box.top < -1 || box.right > innerWidth + 1 || box.bottom > innerHeight + 1)) say(el, 'outside the screen');
      const body = el.closest('.body');
      if (body && !el.closest('.place, .score, .credits')) {
        const b = body.getBoundingClientRect(), pad = parseFloat(getComputedStyle(body).paddingRight);
        if (box.right > b.right - pad + 2) say(el, `past the margin by ${Math.round(box.right - b.right + pad)}`);
      }
      if (parseFloat(getComputedStyle(el).fontSize) < 12.5 && !el.closest('svg')) say(el, `small text ${getComputedStyle(el).fontSize}`);
      if (!el.closest('svg, .credits')) boxes.push([el, box]);
    }
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
      const [a, p] = boxes[i], [b, q] = boxes[j];
      if (a.contains(b) || b.contains(a)) continue;
      const w = Math.min(p.right, q.right) - Math.max(p.left, q.left), t = Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top);
      if (w > 2 && t > 0.3 * Math.min(p.height, q.height)) say(a, `overlaps "${b.textContent.trim().slice(0, 30)}"`);
    }
    for (const el of root.querySelectorAll('button, input, [role=listbox]')) {
      if (!shown(el)) continue;
      const b = el.getBoundingClientRect();
      // WCAG 2.2 target size, minimum 24 CSS pixels.
      if (b.width < 24 || b.height < 24) say(el, `target ${Math.round(b.width)}x${Math.round(b.height)}`);
    }
  }
  return found;
}

const browser = await chromium.launch({ channel: 'chrome', args: ['--enable-unsafe-webgpu', '--use-angle=metal', '--ignore-gpu-blocklist'] });
const jobs = screens.flatMap((s) => sizes.flatMap((z) => langs.map((l) => [s, z, l])));
let bad = 0;
async function work() {
  for (let job; (job = jobs.shift()); ) {
    const [screen, size, lang] = job;
    if (!SCREENS[screen]) throw new Error(`Unknown screen ${screen}`);
    const [width, height] = size.split('x').map(Number);
    const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: Number(args.dpr ?? 1) });
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
    try {
      await page.goto(`http://127.0.0.1:${args.port}/?scene=ui&auto=1&bg=${args.bg ?? 'still'}&lang=${lang}&${SCREENS[screen]}`);
      await page.waitForFunction(() => document.documentElement.dataset.ready || document.documentElement.dataset.error, null, { timeout: 40000 });
      await page.evaluate(async () => {
        await document.fonts.ready;
        await new Promise((r) => setTimeout(r, 900));
        await document.fonts.ready;
      });
      const found = [...errors, ...(await page.evaluate(inspect))];
      if (found.length) bad++, console.log(`${screen} ${size} ${lang}\n  ${[...new Set(found)].join('\n  ')}`);
      if (!args['no-shots']) await page.screenshot({ path: `${out}/${screen}.${size}.${lang}.png` });
    } finally {
      await page.close();
    }
  }
}
const total = jobs.length;
await Promise.all([work(), work(), work(), work(), work()]);
await browser.close();
console.log(`${total - bad} of ${total} clean`);
process.exitCode = bad ? 1 : 0;
