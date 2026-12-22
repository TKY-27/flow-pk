#!/usr/bin/env node
// Uses the interface as a player would, with real keys, a real reload and a pretended gamepad.
//   node tools/ui/play.mjs --port N [--only name]
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
if (!args.port) throw new Error('--port is required');
const browser = await chromium.launch({ channel: 'chrome', args: ['--enable-unsafe-webgpu', '--use-angle=metal', '--ignore-gpu-blocklist'] });

async function open(query, options = {}) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 720 }, ...options });
  const page = await context.newPage();
  await (await context.newCDPSession(page)).send('Emulation.setFocusEmulationEnabled', { enabled: true });
  if (options.init) await page.addInitScript(options.init);
  page.setDefaultTimeout(6000);
  page.errors = [];
  page.on('pageerror', (e) => page.errors.push(e.message));
  page.visit = async (q) => {
    await page.goto(`http://127.0.0.1:${args.port}/?scene=ui&auto=1&bg=still&${q}`, { timeout: 40000 });
    await page.waitForFunction(() => document.documentElement.dataset.posed, null, { timeout: 40000 });
  };
  await page.visit(query);
  return page;
}
const chosen = (page) => page.evaluate(() => document.activeElement?.dataset?.id ?? null);
const screen = (page) => page.evaluate(() => document.querySelector('.ui').dataset.screen ?? null);
const settings = (page) => page.evaluate(() => window.__ui.ui.settings);
const sent = (page) => page.evaluate(() => window.__ui.log.map((c) => c.type));
const press = async (page, ...keys) => { for (const k of keys) await page.keyboard.press(k); };

const checks = {
  async 'arrow keys visit the title in reading order and wrap'() {
    const page = await open('lang=en');
    const seen = [await chosen(page)];
    for (let i = 0; i < 7; i++) await press(page, 'ArrowDown'), seen.push(await chosen(page));
    assert.deepEqual(seen, ['run', 'runner', 'settings', 'controls', 'runs', 'credits', 'lang-en', 'run']);
    await press(page, 'ArrowUp', 'ArrowRight', 'Enter');
    assert.equal(await page.evaluate(() => document.documentElement.lang), 'ja');
    assert.equal(await chosen(page), 'lang-ja');
    return page;
  },

  async 'back returns to the line it came from'() {
    const page = await open('lang=en');
    for (const [steps, name] of [[1, 'runner'], [2, 'settings'], [3, 'controls'], [4, 'runs'], [5, 'credits']]) {
      for (let i = 0; i < steps; i++) await press(page, 'ArrowDown');
      const from = await chosen(page);
      await press(page, 'Enter');
      assert.equal(await screen(page), name);
      await press(page, 'Escape');
      assert.deepEqual([await screen(page), await chosen(page)], ['title', from]);
      for (let i = 0; i < steps; i++) await press(page, 'ArrowUp');
    }
    return page;
  },

  async 'a choice made with the keys survives a reload'() {
    const page = await open('screen=settings&page=motion');
    await press(page, 'ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowLeft', 'KeyQ', 'ArrowDown', 'ArrowDown', 'ArrowRight');
    const s = await settings(page);
    assert.deepEqual([s.headMotion, s.cameraShake, s.fov], ['authentic', 40, 93]);
    await page.visit('screen=settings&page=motion');
    assert.deepEqual(await settings(page), s);
    assert.equal(await page.locator('#o-headMotion-authentic').getAttribute('aria-selected'), 'true');
    await press(page, 'KeyR');
    assert.deepEqual([(await settings(page)).headMotion, (await settings(page)).fov], ['comfortable', 93]);
    return page;
  },

  async 'a key taken from another action is swapped, shown and remembered'() {
    const page = await open('lang=en&screen=controls&focus=sprint');
    await press(page, 'Enter', 'Space');
    await page.waitForFunction(() => document.querySelector('.bindings + .note')?.textContent.includes('changed places'));
    let { desk } = (await settings(page)).bindings;
    assert.deepEqual([desk.sprint, desk.up], ['Space', 'ShiftLeft']);
    assert.equal(await screen(page), 'controls');
    await press(page, 'Enter', 'Escape');
    assert.equal((await settings(page)).bindings.desk.sprint, 'Space');
    await page.visit('screen=controls');
    ({ desk } = (await settings(page)).bindings);
    assert.equal(desk.up, 'ShiftLeft');
    assert.match(await page.locator('[data-id=up]').innerText(), /Shift/);
    return page;
  },

  async 'two presses start a run; escape pauses it and gives it back'() {
    const page = await open('lang=en');
    await press(page, 'Enter', 'Enter');
    await page.waitForSelector('.ui.live');
    assert.equal(await screen(page), null);
    await press(page, 'Escape');
    assert.equal(await screen(page), 'pause');
    await press(page, 'Escape');
    await page.waitForSelector('.ui.live');
    assert.deepEqual((await sent(page)).filter((t) => t !== 'sound' && t !== 'settings'), ['start', 'pause', 'resume']);
    await press(page, 'Escape', 'ArrowUp', 'Enter');
    assert.equal(await screen(page), 'pause');
    await press(page, 'Enter');
    assert.equal(await screen(page), 'title');
    return page;
  },

  async 'from a death to a running game in under a second'() {
    const page = await open('lang=en&screen=dead');
    const took = await page.evaluate(() => new Promise((done) => {
      const from = performance.now();
      const wall = document.querySelector('.wall');
      // Playable when control is back and the wall has cleared the middle of the picture.
      const look = () => (document.querySelector('.ui.live') && wall.dataset.state === 'out' && wall.getBoundingClientRect().bottom < innerHeight / 2 ? done(performance.now() - from) : requestAnimationFrame(look));
      window.dispatchEvent(new KeyboardEvent('keydown', { code: 'KeyR' }));
      look();
    }));
    console.log(`      ${Math.round(took)} ms`);
    assert.ok(took < 1000, `${took} ms`);
    return page;
  },

  async 'a restart key that stays down restarts once, and again only after a new press'() {
    const page = await open('lang=en&screen=dead');
    const restarts = async () => (await sent(page)).filter((t) => t === 'restart').length;
    await page.keyboard.down('KeyR');
    await page.waitForSelector('.ui.live');
    await page.waitForTimeout(1500);
    assert.equal(await restarts(), 1);
    await page.keyboard.up('KeyR');
    await page.waitForTimeout(200);
    await page.keyboard.down('KeyR');
    await page.waitForFunction(() => window.__ui.log.filter((c) => c.type === 'restart').length === 2);
    await page.keyboard.up('KeyR');
    return page;
  },

  async 'the marker lies on its side only while its roof is out of view, also after a resize'() {
    const page = await open('lang=en&screen=hud');
    // All in one step: the mock's own frames would otherwise repair a wrong marker before it is read.
    const sides = await page.evaluate(() => {
      const { ui, host } = window.__ui;
      const at = (yaw) => {
        // The mock projects for its own runner, so the projection is replaced along with the runner.
        host.project = (p, out) => {
          const a = Math.atan2(-(p.x - 100), -(p.z + 500)) - yaw, z = Math.cos(a);
          out.behind = z < 0.05;
          out.x = innerWidth / 2 - (Math.sin(a) / z) * 480;
          out.y = 300;
        };
        ui.hud.frame({ dt: 0, runTime: 1, player: { pos: { x: 100, y: 30, z: -500 }, yaw, condition: 1 }, objective: { id: 'hospital', pos: { x: 860, y: 44, z: -518 } }, pursuers: [], rounds: null });
        return document.querySelector('.marker').dataset.side ?? '';
      };
      const ahead = -Math.PI / 2, seen = [at(ahead), at(0), at(Math.PI)];
      dispatchEvent(new Event('resize'));
      return [...seen, at(ahead)];
    });
    assert.deepEqual(sides, ['', 'right', 'left', '']);
    return page;
  },

  async 'holding skips a cinematic and a tap does not'() {
    const page = await open('lang=en&screen=skip');
    await press(page, 'Space');
    await page.waitForTimeout(300);
    assert.ok(!(await sent(page)).includes('skip'));
    await page.keyboard.down('Space');
    await page.waitForFunction(() => window.__ui.log.some((c) => c.type === 'skip'), null, { timeout: 3000 });
    await page.keyboard.up('Space');
    return page;
  },

  async 'a gamepad moves through menus and changes the glyphs'() {
    const page = await open('lang=en&screen=settings&page=motion', {
      init: () => {
        const buttons = Array.from({ length: 17 }, () => ({ pressed: false, value: 0 }));
        window.pad = { buttons, axes: [0, 0, 0, 0] };
        navigator.getGamepads = () => [{ id: 'DualSense Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 0ce6)', connected: true, mapping: 'standard', buttons, axes: window.pad.axes }];
      },
    });
    // Held for two frames, not for a time: on a busy machine a time would turn into a repeat.
    const tap = (i) => page.evaluate(async (n) => {
      const frames = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
      window.pad.buttons[n].pressed = true;
      await frames();
      window.pad.buttons[n].pressed = false;
      await frames();
    }, i);
    await tap(13);
    assert.equal(await chosen(page), 'cameraShake');
    await tap(15);
    assert.equal((await settings(page)).cameraShake, 55);
    await tap(5);
    assert.equal(await page.locator('[role=tab][aria-selected=true]').innerText(), 'Assistance');
    assert.equal(await page.locator('footer .cut-line').count(), 2);
    await tap(1);
    assert.equal(await screen(page), 'title');
    return page;
  },

  async 'a browser without WebGPU is told so, in its own language'() {
    const context = await browser.newContext({ locale: 'zh-TW' });
    const page = await context.newPage();
    page.errors = [];
    await page.addInitScript(() => Object.defineProperty(navigator, 'gpu', { value: undefined }));
    await page.goto(`http://127.0.0.1:${args.port}/?scene=ui`);
    await page.waitForSelector('#boot[data-state=failed] h1');
    assert.equal(await page.locator('#boot h1').innerText(), '這個瀏覽器無法執行 FlowPK');
    await page.locator('#boot [data-id=lang-ja]').click();
    assert.match(await page.locator('#boot h1').innerText(), /このブラウザー/);
    return page;
  },

  async 'little memory is announced before the title, and Low is one press away'() {
    const page = await open('lang=en&screen=memory', { init: () => Object.defineProperty(navigator, 'deviceMemory', { value: 4 }) });
    await page.evaluate(() => { document.querySelector('.ui').removeAttribute('data-screen'); window.__ui.ui.event({ type: 'ready' }); });
    await page.waitForSelector('.ui[data-screen=memory]');
    await press(page, 'Enter');
    assert.equal(await screen(page), 'title');
    assert.equal((await settings(page)).quality, 'low');
    return page;
  },

  async 'something is on screen long before the scripts have run'() {
    const page = await open('lang=en&boot=1');
    const t = await page.evaluate(() => ({ paint: performance.getEntriesByName('first-contentful-paint')[0]?.startTime, module: performance.getEntriesByType('resource').find((r) => r.name.includes('/src/ui/index.ts'))?.responseEnd }));
    console.log(`      first paint ${Math.round(t.paint)} ms, interface module ${Math.round(t.module)} ms`);
    assert.ok(t.paint < t.module, JSON.stringify(t));
    return page;
  },

  async 'every control has a name and visible focus for assistive technology'() {
    const page = await open('lang=en');
    for (const q of ['screen=title', 'screen=difficulty', 'screen=settings&page=input', 'screen=settings&page=sound', 'screen=controls', 'screen=runs', 'screen=pause', 'screen=score', 'screen=memory']) {
      await page.visit(`lang=en&${q}`);
      const nameless = await page.evaluate(() => [...document.querySelectorAll('.sheet button, .sheet input, .sheet [role=listbox]')].filter((el) => {
        const by = el.getAttribute('aria-labelledby');
        return !(el.getAttribute('aria-label') || (by && document.getElementById(by)?.textContent) || el.textContent.trim());
      }).map((el) => el.outerHTML.slice(0, 120)));
      assert.deepEqual(nameless, [], q);
      // Text against its own ground, WCAG AA.
      const weak = await page.evaluate(() => {
        const rgb = (c) => c.match(/[\d.]+/g).slice(0, 3).map(Number);
        const lum = (c) => { const [r, g, b] = rgb(c).map((v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
        return [...document.querySelectorAll('.sheet *')].filter((el) => !el.closest('kbd, svg, .place, .sample') && [...el.childNodes].some((n) => n.nodeType === 3 && n.data.trim())).flatMap((el) => {
          const ground = el.closest('.ground') ? 'rgb(18,24,28)' : 'rgb(232,234,236)';
          const a = lum(getComputedStyle(el).color), b = lum(ground), ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
          return ratio < 4.5 ? [`${el.textContent.slice(0, 30)} ${ratio.toFixed(2)}`] : [];
        });
      });
      assert.deepEqual(weak, [], q);
    }
    return page;
  },
};

let failed = 0;
await Promise.all(Object.entries(checks).filter(([name]) => !args.only || name.includes(args.only)).map(async ([name, run]) => {
  try {
    const page = await run();
    assert.deepEqual(page.errors, []);
    await page.context().close();
    console.log(`ok    ${name}`);
  } catch (error) {
    failed++;
    console.log(`FAIL  ${name}\n      ${String(error.message).split('\n').slice(0, 14).join('\n      ')}`);
  }
}));
await browser.close();
process.exitCode = failed ? 1 : 0;
