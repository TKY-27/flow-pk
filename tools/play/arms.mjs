#!/usr/bin/env node
// Pictures of the hero props in play, on a broad roof: the gun in the runner's own hands through a shot, an empty magazine
// and a throw, then opponents, drones and foam put in front of the runner by hand.
//   node tools/play/arms.mjs --port 5188 [--only gun,empty,drop,units,kestrel,foam] [--out build/play/arms]
import { mkdir } from 'node:fs/promises';
import { chromium } from 'playwright';
import { parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
const out = args.out ?? 'build/play/arms';
const only = args.only?.split(',');
await mkdir(out, { recursive: true });
const browser = await chromium.launch({ channel: 'chrome', headless: true, args: ['--enable-unsafe-webgpu', '--use-angle=metal', '--ignore-gpu-blocklist'] });
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.routeWebSocket(/./, () => {}); // no reload when somebody saves a file
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.stack));
  page.on('console', (m) => ['error', 'warning'].includes(m.type()) && errors.push(m.text()));
  // The runner starts on a broad roof, whatever the planned course says.
  await page.route('**/world/course.json', async (route) => {
    const course = await (await route.fetch()).json();
    const world = await (await page.request.get(`http://127.0.0.1:${args.port ?? 5188}/assets/world/world.json`)).json();
    const { pos: [x, y, z], yaw } = world.sliceSpawn;
    await route.fulfill({ json: { ...course, restart: undefined, spawn: { x, y, z }, yaw: (yaw * Math.PI) / 180 } });
  });
  await page.goto(`http://127.0.0.1:${args.port ?? 5188}/?auto=1&start=normal&seed=3&set=lang:en,prompts:false&quality=high`);
  await page.waitForFunction(() => window.__game?.run && window.__game.timing.props, null, { timeout: 90000 }).catch(async (e) => { console.log(errors.slice(0, 6), await page.evaluate(() => [window.__game?.timing, window.__game?.state, document.documentElement.dataset.error])); throw e; });
  const shot = async (name, seconds = 0.4) => {
    await page.evaluate((s) => window.__flow.advance(s, Math.max(2, Math.round(s * 60))), seconds);
    await page.screenshot({ path: `${out}/${name}.jpg`, type: 'jpeg', quality: 85 });
  };
  const input = (i) => page.evaluate((x) => window.__flow.input(x), i);
  const parts = {
    async gun() {
      await page.evaluate(() => window.__game.run.hunt.takeGun(7));
      await shot('gun-carried', 1);
      await input({ aim: true });
      await shot('gun-aimed', 1.2);
      await input({ aim: true, fire: true });
      await shot('gun-fired', 0.05);
      await shot('gun-after', 0.05);
      await input({ aim: true, fire: false });
    },
    async empty() {
      await page.evaluate(() => { const g = window.__game.run.hunt.gun; g.rounds = 0; g.spare = 0; });
      await input({ aim: true, fire: false });
      await shot('gun-empty', 0.6);
    },
    async drop() {
      const before = await page.evaluate(() => window.__game.run.hunt.gun.held);
      await input({ aim: false, drop: true });
      await shot('gun-dropped-0', 0.1);
      await input({ drop: false, pitch: -1.0 });
      await shot('gun-dropped', 0.8);
      console.log('held before', before, 'after', await page.evaluate(() => [window.__game.run.hunt.gun.held, window.__game.run.hunt.things.items.length]));
      await input({ pitch: 0 });
    },
    async radio() {
      await input({ pitch: -1.25, aim: false });
      await page.evaluate(() => window.__game.props.receive(9));
      await shot('radio', 0.8);
      await page.evaluate(() => { const g = window.__game; g.radioLook = g.eyes.bind(g); g.eyes = (run, dt) => { g.radioLook(run, dt); const c = g.app.camera; const p = g.people.me.character.joint('hips').getWorldPosition(c.position.clone()); const y = g.run.after.player.yaw; c.position.set(p.x - Math.cos(y) * 0.8 - Math.sin(y) * 0.5, p.y + 0.35, p.z + Math.sin(y) * 0.8 - Math.cos(y) * 0.5); c.lookAt(p.x, p.y, p.z); }; });
      await shot('radio-outside', 0.4);
      await page.evaluate(() => { const g = window.__game; g.eyes = g.radioLook; });
      await input({ pitch: 0 });
    },
    async units() {
      // Real opponents stand still in front of the camera; only place, weapon and aim are set here.
      for (const [kind, weapon, far] of [['warden', 'handgun', 2.2], ['interceptor', 'baton', 2.2], ['marksman', 'rifle', 2.6], ['warden', 'foam', 2.4]]) {
        for (const aimed of [false, true]) {
          await page.evaluate(([kind, weapon, far, aimed]) => {
            const g = window.__game;
            const p = g.run.after.player;
            const f = { x: -Math.sin(p.yaw), z: -Math.cos(p.yaw) };
            const move = (o, dx, dy, dz) => JSON.parse(JSON.stringify(o), (k, v) => (v && typeof v === 'object' && 'x' in v && 'y' in v && 'z' in v && Math.abs(v.x) > 2 ? { x: v.x + dx, y: v.y + dy, z: v.z + dz } : v));
            const body = move(p, f.x * far, 0, f.z * far);
            const turn = p.yaw + (aimed ? 1.9 : 2.6);
            Object.assign(body, { yaw: turn, viewYaw: turn, viewPitch: 0 });
            const to = { x: body.eye.x - Math.sin(turn) * 20, y: body.eye.y - 1, z: body.eye.z - Math.cos(turn) * 20 };
            const unit = { id: 900, kind, voice: 'a', intent: 'chase', gesture: aimed ? 'aim' : 'none', gestureTime: 0.5, body, gaze: to, target: aimed ? to : null, weapon, alert: 1, sees: true, breath: 1, impulse: { x: 0, y: 0, z: 0 }, wound: null, ragdoll: null, glint: 0, laser: weapon === 'rifle' && aimed ? { from: body.eye, to, lock: 0.5 } : null };
            window.__unit = unit;
            if (!g.run.__wrapped) {
              g.run.__wrapped = true;
              const step = g.run.step.bind(g.run);
              g.run.step = (...a) => { step(...a); for (const b of [g.run.before, g.run.after]) { b.units.clear(); b.units.set(900, window.__unit); } };
              const snap = g.run.snapshot.bind(g.run);
              g.run.snapshot = () => { const s = snap(); s.hunt.units = [window.__unit]; return s; };
            }
          }, [kind, weapon, far, aimed]);
          await shot(`unit-${kind}-${weapon}${aimed ? '-aimed' : ''}`, 1);
        }
      }
    },
    async kestrel() {
      await fake('kestrels', { id: 901, intent: 'track', velocity: { x: 0, y: 0, z: 0 }, pitch: -0.1, roll: 0.15, throttle: 0.6, sees: true }, 1.6, 0.35, { end: [0.2, -1.1, 0.2], held: true, strain: 0.2, charge: 0.5 });
      await shot('kestrel', 0.6);
      await clear();
    },
    async foam() {
      for (const [phase, time, radius] of [['flight', 0.5, 0.09], ['swell', 0.5, 0.5], ['set', 0.5, 0.85], ['crumble', 0.2, 0.85], ['crumble', 0.6, 0.85], ['crumble', 0.95, 0.85]]) {
        await fake('foam', { id: 902, phase, time, radius, full: 0.85 }, 2.4, phase === 'flight' ? 0 : -0.95, null);
        await shot(`foam-${phase}-${time}`, 0.5);
      }
      await clear();
    },
  };
  const fake = (list, thing, far, up, tether) => page.evaluate(([list, thing, far, up, tether]) => {
    const g = window.__game;
    const p = g.run.after.player;
    const at = { x: p.eye.x - Math.sin(p.yaw) * far, y: p.eye.y + up, z: p.eye.z - Math.cos(p.yaw) * far };
    window.__things = { [list]: [{ ...thing, position: at, yaw: p.yaw + 2.5, gaze: p.eye, ...(list === 'kestrels' && { tether: tether && { ...tether, end: { x: at.x + tether.end[0], y: at.y + tether.end[1], z: at.z + tether.end[2] } } }) }] };
    if (!g.run.__things) {
      g.run.__things = true;
      const snap = g.run.snapshot.bind(g.run);
      g.run.snapshot = () => { const s = snap(); Object.assign(s.hunt, window.__things); return s; };
    }
  }, [list, thing, far, up, tether]);
  const clear = () => page.evaluate(() => (window.__things = {}));
  for (const [name, run] of Object.entries(parts)) if (!only || only.includes(name)) await run();
  console.log(errors.length ? [...new Set(errors)].slice(0, 5) : 'no errors');
} finally {
  await browser.close();
}
