#!/usr/bin/env node
// Is the runner's shadow closed? Finds bright lines, specks and gaps inside it (R-10).
//   node tools/shadow-holes.mjs [--runners ines,noor,tomas,kenji] [--grounds gravel,paving,membrane] [--out build/shadow-holes]
//                               [--resolve FILE.wgsl]   another temporal.wgsl, to compare
// Each case draws one moment as the player sees it in motion, then frozen until the picture has settled, then frozen without the
// shadows of moving things, and last without the moving things, which shows where the body is. Divided by the third, a picture shows sun or shade, whatever the ground looks like.
//   motion: share of the settled shadow, without its rim, that is lit in the picture the player sees
//   shape:  share of the settled shadow that is lit in lines and specks up to 4 pixels wide
// Fails if either is above 2 %.
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { openGame, parseArgs } from './browser.mjs';

const LIMIT = 0.02;
const args = parseArgs(process.argv.slice(2));
const list = (v, all) => (v ? v.split(',') : all);
const runners = list(args.runners, ['ines', 'noor', 'tomas', 'kenji']);
// Feet of the runner, where the roof is open for 12 m along the shadow.
const places = { gravel: [430.5, 24.2, -249], paving: [415.5, 19.34, -244.5], membrane: [496.5, 34.36, -306] };
const grounds = list(args.grounds, Object.keys(places));
const out = args.out ?? 'build/shadow-holes';
await mkdir(out, { recursive: true });
const ALONG = -0.61; // yaw that looks down the shadow
const cases = {
  stand: [[0.7, { pitch: -0.95 }]],
  far: [[0.7, { pitch: -0.45 }]],
  run: [[0.9, { moveY: 1, sprint: true, pitch: -0.8 }]],
  slide: [[1.1, { moveY: 1, sprint: true, pitch: -0.8 }], [0.35, { moveY: 1, sprint: true, crouch: true, pitch: -0.8 }]],
  roll: [[0.8, { moveY: 1, sprint: true, pitch: -0.8 }], [0.25, { moveY: 1, sprint: true, jump: true, pitch: -0.8 }], [0.55, { moveY: 1, crouch: true, pitch: -0.9 }]],
};

const rows = [];
async function check(runner) {
  const game = await openGame({ scene: 'game', width: 960, height: 540, params: { start: 'normal', seed: '1', runner, set: 'prompts:false' } });
  const { page } = game;
  try {
    if (args.resolve) {
      const text = await readFile(args.resolve, 'utf8');
      await page.route('**/temporal.wgsl*', (r) => r.fulfill({ contentType: 'text/javascript', body: `export default ${JSON.stringify(text)}` }));
      await page.reload();
      await page.waitForFunction(() => document.documentElement.dataset.ready || document.documentElement.dataset.error, null, { timeout: 120000 });
    }
    await page.addStyleTag({ content: '.ui { display: none !important; }' });
    await page.evaluate(() => {
      const g = window.__game;
      const { shadows } = g.flow;
      const write = shadows.writeUniform.bind(shadows);
      shadows.writeUniform = () => {
        if (window.__noMovingShadow) shadows.movingLive = false;
        write();
      };
      g.app.loop.stop();
      // Blur of the shutter and noise are meant to be there.
      g.flow.optics = Object.assign(g.flow.optics, { shutter: 0, noise: 0, sharpen: 0 });
    });
    for (const ground of grounds) for (const [name, moves] of Object.entries(cases)) {
      await page.evaluate(async ({ at, yaw, moves }) => {
        const g = window.__game;
        g.course.spawn = { x: at[0], y: at[1], z: at[2] };
        g.course.yaw = yaw;
        const old = g.run;
        g.ui.start({ type: 'restart' });
        while (g.run === old || !g.run) await new Promise((r) => setTimeout(r, 5));
        window.__noMovingShadow = false;
        g.flow.resetHistory();
        for (const [seconds, input] of moves) {
          window.__flow.input({ moveX: 0, moveY: 0, jump: false, crouch: false, sprint: false, yaw, ...input });
          await window.__flow.advance(seconds, Math.round(seconds * 60));
        }
      }, { at: places[ground], yaw: ALONG, moves });
      const seen = await page.screenshot();
      await page.evaluate(() => window.__flow.advance(0, 40));
      const settled = await page.screenshot();
      await page.evaluate(() => { window.__noMovingShadow = true; return window.__flow.advance(0, 40); });
      const without = await page.screenshot();
      await page.evaluate(() => { window.__game.flow.dynamic.visible = false; return window.__flow.advance(0, 40); });
      const world = await page.screenshot();
      await page.evaluate(() => { window.__game.flow.dynamic.visible = true; });
      const r = await page.evaluate(async (images) => {
        const light = await Promise.all(images.map(async (b64) => {
          const b = await createImageBitmap(await (await fetch(`data:image/png;base64,${b64}`)).blob());
          const c = new OffscreenCanvas(b.width, b.height).getContext('2d');
          c.drawImage(b, 0, 0);
          const d = c.getImageData(0, 0, b.width, b.height).data;
          return Float32Array.from({ length: b.width * b.height }, (_, i) => 0.2126 * (d[i * 4] / 255) ** 2.2 + 0.7152 * (d[i * 4 + 1] / 255) ** 2.2 + 0.0722 * (d[i * 4 + 2] / 255) ** 2.2 + 0.002);
        }));
        const [w, h] = [960, 540];
        const shadeOf = (l) => Uint8Array.from({ length: w * h }, (_, i) => (l[i] / light[2][i] < 0.5 ? 1 : 0));
        const [player, still] = [shadeOf(light[0]), shadeOf(light[1])];
        const body = light[2].map((v, i) => (Math.abs(v / light[3][i] - 1) > 0.12 ? 1 : 0));
        /** Everything within R pixels of a `value` becomes that value. */
        const spread = (m, value, R) => {
          let a = m;
          for (const step of [1, w]) {
            const b = new Uint8Array(a);
            for (let i = 0; i < a.length; i++) if (a[i] === value) for (let k = -R; k <= R; k++) { const j = i + k * step; if (j >= 0 && j < b.length) b[j] = value; }
            a = b;
          }
          return a;
        };
        const closed = spread(spread(still, 1, 2), 0, 2);
        const core = spread(closed, 0, 3);
        const near = spread(body, 1, 3);
        const n = { area: 0, shape: 0, core: 0, motion: 0 };
        for (let i = 0; i < closed.length; i++) {
          if (near[i]) continue;
          if (closed[i]) { n.area++; if (!still[i]) n.shape++; }
          if (core[i] && still[i]) { n.core++; if (!player[i]) n.motion++; }
        }
        return n;
      }, [seen, settled, without, world].map((x) => x.toString('base64')));
      const [motion, shape] = [r.motion / Math.max(1, r.core), r.shape / Math.max(1, r.area)];
      // A smaller shadow means the case did not show what it should.
      const verdict = r.core < 1000 ? 'NO SHADOW IN VIEW' : Math.max(motion, shape) > LIMIT ? 'HOLES' : 'ok';
      rows.push({ runner, ground, case: name, 'shadow px': r.area, 'motion %': Number((motion * 100).toFixed(2)), 'shape %': Number((shape * 100).toFixed(2)), verdict });
      await writeFile(join(out, `${runner}-${ground}-${name}.png`), seen);
    }
    if (game.errors.length) throw new Error([...new Set(game.errors)].slice(0, 2).join('\n'));
  } finally {
    await game.close();
  }
}
// Two at a time keeps the machine usable for others.
const queue = [...runners];
await Promise.all([0, 1].map(async () => { for (let r = queue.shift(); r; r = queue.shift()) await check(r); }));
const worst = (r) => Math.max(r['motion %'], r['shape %']);
rows.sort((a, b) => worst(b) - worst(a));
console.table(rows);
const bad = rows.filter((r) => r.verdict !== 'ok');
console.log(bad.length ? `FAIL: ${bad.length} of ${rows.length} cases` : `PASS: ${rows.length} cases, worst ${worst(rows[0])} %`);
process.exitCode = bad.length ? 1 : 0;
