// Real-time cost and glitches of the live engine. Take it under the lock, on a quiet machine:
// tools/gpu-lock.sh node pipeline/audio/perf_live.mjs [--port 5176] [--take run] [--seconds 20] [--throttle 4]
// --throttle slows the main thread by that factor (Chrome cannot throttle the audio thread, so offline cost is reported too).
import { openGame, parseArgs } from '../../tools/browser.mjs';

const args = parseArgs(process.argv.slice(2));
const take = args.take ?? 'run';
const seconds = Number(args.seconds ?? 20);
const game = await openGame({ port: args.port && Number(args.port), scene: 'audio', width: 480, height: 270, vsync: true });
try {
  const { page } = game;
  if (args.throttle) await (await page.context().newCDPSession(page)).send('Emulation.setCPUThrottlingRate', { rate: Number(args.throttle) });
  await page.evaluate((t) => [...document.querySelectorAll('button')].find((b) => b.textContent === t).click(), take);
  await page.waitForFunction(() => window.__flow.state().mix === 'play', null, { timeout: 60000 });
  const live = await page.evaluate(async (s) => {
    const read = () => {
      const p = window.__audioContext.playbackStats;
      return p ? { underruns: p.underrunEvents, lost: p.underrunDuration, latency: p.averageLatency } : null;
    };
    const costs = [];
    const dropouts = [];
    const before = read();
    const t0 = window.__audioContext.currentTime;
    const w0 = performance.now();
    for (let i = 0; i < s * 4; i++) {
      await new Promise((r) => setTimeout(r, 250));
      costs.push(window.__flow.state().updateMs);
      const now = read();
      if (now && now.underruns > (dropouts.at(-1)?.count ?? before.underruns)) dropouts.push({ at: Number(((performance.now() - w0) / 1000).toFixed(1)), count: now.underruns });
    }
    return { before, after: read(), dropouts, clock: (window.__audioContext.currentTime - t0) / ((performance.now() - w0) / 1000), update: Math.max(...costs), base: window.__audioContext.baseLatency, out: window.__audioContext.outputLatency };
  }, seconds);
  console.log('live', JSON.stringify(live));
  await page.evaluate(() => window.__flow.advance(0, 1));
  const offline = await page.evaluate(async (t) => {
    const { renderMs, seconds: s } = await window.__audio.render(t);
    const c = new OfflineAudioContext(2, 48000 * 20, 48000);
    const t0 = performance.now();
    for (let k = 1; k < 1190; k++) void c.suspend(k / 60).then(() => c.resume());
    await c.startRendering();
    return { percent: renderMs / 10 / s, emptyPercent: (performance.now() - t0) / 200 };
  }, take);
  console.log(`offline ${take}: ${offline.percent.toFixed(1)}% of real time, of which ${offline.emptyPercent.toFixed(1)}% is the cost of stopping 60 times a second`);
} finally {
  await game.close();
}
