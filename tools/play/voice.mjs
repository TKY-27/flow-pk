#!/usr/bin/env node
// Plays spoken lines in the real game in Chrome and measures what arrives: level on the voice bus, ducking of music and effects, a cut, subtitles.
//   GPU_PRIORITY=3 tools/gpu-lock.sh node tools/play/voice.mjs [--port 5186] [--lines a,b,c] [--shots build/play/voice] [--lang ja] [--run]
import { mkdir } from 'node:fs/promises';
import { openGame, parseArgs } from '../browser.mjs';

const args = parseArgs(process.argv.slice(2));
const lines = (args.lines ?? 'inside.a,turn.06,marksman_near.a,last_seen.lusa,pa_city.b,spot.w1a,extraction.05').split(',');
const shots = args.shots ?? 'build/play/voice';
await mkdir(shots, { recursive: true });
const game = await openGame({ port: args.port && Number(args.port), scene: 'game', width: 1280, height: 720, params: { start: 'normal', seed: '1', quality: 'low', ...(args.lang && { lang: args.lang }) } });
const { page, errors } = game;
const missing = [];
page.on('response', (r) => r.url().includes('/assets/voice/') && !r.ok() && missing.push(`${r.status()} ${r.url()}`));
let bad = 0;
const check = (name, ok, detail) => {
  if (!ok) bad++;
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}  ${detail}`);
};
try {
  await page.keyboard.press('Shift'); // the gesture that lets a page make sound
  await page.waitForFunction(() => window.__game.run && window.__game.audio?.context.state === 'running', null, { timeout: 60000 });
  await page.evaluate((run) => {
    const { audio } = window.__game;
    const tap = new AnalyserNode(audio.context, { fftSize: 2048 });
    audio.mixer.inputs.voice.connect(tap);
    const data = new Float32Array(2048);
    window.__voice = {
      level: () => {
        tap.getFloatTimeDomainData(data);
        return 10 * Math.log10(data.reduce((a, x) => a + x * x, 0) / data.length + 1e-12);
      },
      duck: () => 20 * Math.log10(audio.mixer.duckMusic.gain.value),
    };
    // The run goes on underneath. Note what it says by itself, and keep it quiet unless --run asks for it.
    const { dialogue } = window.__game;
    window.__own = [];
    if (!run) dialogue.look = dialogue.event = () => {};
    const { speak } = dialogue.stage;
    dialogue.stage.speak = (s) => (window.__own.push(s.line.id), speak(s));
    window.__flow.play();
  }, Boolean(args.run));
  for (const id of lines) {
    // say() is the game's own way to a line: the same speak(), captions and mixer as in a run.
    const r = await page.evaluate(async (id) => {
      const g = window.__game;
      g.dialogue.stop();
      const before = window.__voice.duck();
      const seconds = g.dialogue.say(id);
      const line = g.script.lines.find((l) => l.id === id);
      const t0 = performance.now();
      const seen = { peak: -120, duck: 0, first: null, texts: new Set() };
      while (performance.now() - t0 < Math.min(seconds, 4) * 1000 + 250) {
        await new Promise((done) => setTimeout(done, 25));
        const level = window.__voice.level();
        if (level > -50) seen.first ??= Math.round(performance.now() - t0);
        seen.peak = Math.max(seen.peak, level);
        seen.duck = Math.min(seen.duck, window.__voice.duck());
      }
      return { ...seen, before, seconds, treatment: line.treatment, text: line.text.en[0].replace('\n', ' ') };
    }, id);
    check(id.padEnd(18), r.peak > -40 && r.duck < -5 && r.first !== null, `[${r.treatment}] heard after ${r.first} ms, peak ${r.peak.toFixed(1)} dB, music ${r.before.toFixed(1)} -> ${r.duck.toFixed(1)} dB`);
    await page.evaluate((id) => { window.__game.dialogue.stop(); window.__game.dialogue.say(id); }, id);
    await page.waitForTimeout(700);
    await page.screenshot({ path: `${shots}/${id}.jpg`, type: 'jpeg', quality: 80 });
  }
  const cut = await page.evaluate(async () => {
    const g = window.__game;
    g.dialogue.stop();
    g.dialogue.say('inside.a');
    await new Promise((done) => setTimeout(done, 1200));
    const during = Math.max(...(await Promise.all([0, 40, 80, 120, 160].map((ms) => new Promise((done) => setTimeout(() => done(window.__voice.level()), ms))))));
    g.dialogue.stop();
    await new Promise((done) => setTimeout(done, 200));
    return { during, after: window.__voice.level(), said: window.__own.slice(-3).join(' ') };
  });
  check('a cut line stops   ', cut.during > -40 && cut.after < cut.during - 25, `${cut.during.toFixed(1)} -> ${cut.after.toFixed(1)} dB after 200 ms (last said: ${cut.said})`);
  check('files', missing.length === 0, missing.join(' ') || 'all found');
  check('console', errors.length === 0, errors.slice(0, 3).join(' | ') || 'no errors');
} finally {
  await game.close();
}
process.exit(bad ? 1 : 0);
