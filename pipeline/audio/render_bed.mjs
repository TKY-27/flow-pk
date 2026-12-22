// Renders takes of ?scene=audio to WAV through the real engine in Chrome.
// node pipeline/audio/render_bed.mjs [--port 5176] [--takes run,spaces] [--out build/audio/bed] [--codec aac] [--set night=true,smallSpeaker=true]
import { mkdir, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { openGame, parseArgs } from '../../tools/browser.mjs';

const args = parseArgs(process.argv.slice(2));
const out = args.out ?? 'build/audio/bed'; // one directory per variant of the settings
await mkdir(out, { recursive: true });
const settings = Object.fromEntries((args.set ?? '').split(',').filter(Boolean).map((kv) => {
  const [k, v] = kv.split('=');
  return [k, v === 'true' ? true : v === 'false' ? false : Number.isNaN(Number(v)) ? v : Number(v)];
}));

const game = await openGame({ port: args.port && Number(args.port), scene: 'audio', width: 320, height: 180 });
try {
  const { page } = game;
  page.on('console', (m) => m.type() === 'info' && console.log(m.text()));
  await page.evaluate(() => window.__flow.advance(0, 1)); // stop the live loop: only the audio matters here
  const all = await page.evaluate(() => window.__audio.takes);
  for (const take of args.takes ? args.takes.split(',') : all) {
    const info = await page.evaluate(async ([name, set, codec]) => {
      const r = await window.__audio.render(name, set, codec);
      window.__pcm = r.pcm;
      return { length: r.pcm.length, log: r.log, loadMs: r.loadMs, renderMs: r.renderMs, seconds: r.seconds };
    }, [take, settings, args.codec]);
    const chunks = [];
    for (let at = 0; at < info.length; at += 1 << 20) {
      chunks.push(Buffer.from(await page.evaluate((from) => {
        const bytes = new Uint8Array(window.__pcm.buffer, from * 2, Math.min(1 << 21, (window.__pcm.length - from) * 2));
        let s = '';
        for (let i = 0; i < bytes.length; i += 32768) s += String.fromCharCode(...bytes.subarray(i, i + 32768));
        return btoa(s);
      }, at), 'base64'));
    }
    const data = Buffer.concat(chunks);
    const head = Buffer.alloc(44);
    head.write('RIFF', 0); head.writeUInt32LE(36 + data.length, 4); head.write('WAVEfmt ', 8); head.writeUInt32LE(16, 16);
    head.writeUInt16LE(1, 20); head.writeUInt16LE(2, 22); head.writeUInt32LE(48000, 24); head.writeUInt32LE(192000, 28);
    head.writeUInt16LE(4, 32); head.writeUInt16LE(16, 34); head.write('data', 36); head.writeUInt32LE(data.length, 40);
    await writeFile(join(out, `${take}.wav`), Buffer.concat([head, data]));
    await writeFile(join(out, `${take}.json`), JSON.stringify(info.log));
    const cost = info.log.map((l) => l.updateMs);
    console.log(`${take}: ${info.seconds.toFixed(0)} s rendered in ${(info.renderMs / 1000).toFixed(1)} s (${((info.renderMs / 10) / info.seconds).toFixed(1)}% of real time), load ${(info.loadMs / 1000).toFixed(1)} s, update ${Math.max(...cost).toFixed(2)} ms worst smoothed, voices ${Math.max(...info.log.map((l) => l.voices))} max`);
  }
  if (game.errors.length) {
    console.error([...new Set(game.errors)].join('\n'));
    process.exitCode = 1;
  }
} finally {
  await game.close();
}
