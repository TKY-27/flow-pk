// Renders the live kernels to WAV in Node so Python can measure them.
// node pipeline/audio/render_kernels.mjs OUT_DIR
import { mkdirSync, writeFileSync } from 'node:fs';
import { Aeolian, Cloth, Friction, Rotor, Wind } from '../../src/audio/dsp/kernels.ts';

const RATE = 48000;
const BLOCK = 128;
const out = process.argv[2];
mkdirSync(out, { recursive: true });

function render(name, kernel, seconds, params, gain = 1) {
  const blocks = Math.ceil((seconds * RATE) / BLOCK);
  const pcm = new Int16Array(blocks * BLOCK * 2);
  const l = new Float32Array(BLOCK);
  const r = new Float32Array(BLOCK);
  const t0 = performance.now();
  let clipped = 0;
  for (let b = 0; b < blocks; b++) {
    kernel.process(l, r, params((b * BLOCK) / RATE));
    for (let i = 0; i < BLOCK; i++) {
      for (const [c, x] of [l[i] * gain, r[i] * gain].entries()) {
        if (Math.abs(x) > 1 || !Number.isFinite(x)) clipped++;
        pcm[(b * BLOCK + i) * 2 + c] = Math.max(-1, Math.min(1, x)) * 32767;
      }
    }
  }
  const ms = performance.now() - t0;
  const head = Buffer.alloc(44);
  head.write('RIFF', 0); head.writeUInt32LE(36 + pcm.byteLength, 4); head.write('WAVEfmt ', 8); head.writeUInt32LE(16, 16);
  head.writeUInt16LE(1, 20); head.writeUInt16LE(2, 22); head.writeUInt32LE(RATE, 24); head.writeUInt32LE(RATE * 4, 28);
  head.writeUInt16LE(4, 32); head.writeUInt16LE(16, 34); head.write('data', 36); head.writeUInt32LE(pcm.byteLength, 40);
  writeFileSync(`${out}/${name}.wav`, Buffer.concat([head, Buffer.from(pcm.buffer)]));
  console.log(`${name}: ${((ms / 10 / seconds)).toFixed(2)}% of real time${clipped ? `, ${clipped} CLIPPED SAMPLES` : ''}`);
}

const concrete = { load: 1, grain: 260, width: 0.45, grit: 1.1, rub: 0.55, centre: 1100, ringHz: 300, ring: 0, squeal: 0.1 };
const tri = (t, hz) => Math.abs(Math.sin(Math.PI * hz * t));
render('wind_ear__run', new Wind(RATE), 8, () => ({ speed: 8, angle: 0, gust: 0.6, edge: 0 }), 6);
render('wind_ear__high', new Wind(RATE, 3), 8, () => ({ speed: 14, angle: 0.8, gust: 0.9, edge: 0.2 }), 2);
render('wind_whistle__cable', new Aeolian(RATE), 8, (t) => ({ speed: 9 + 4 * Math.sin(t), diameter: 0.004, length: 1.2, count: 1 }), 3);
render('wind_whistle__scaffold', new Aeolian(RATE, 5), 8, () => ({ speed: 11, diameter: 0.012, length: 2.5, count: 5 }), 3);
render('slide__concrete', new Friction(RATE), 3, (t) => ({ ...concrete, speed: Math.max(0, 6 - 2 * t) }), 0.6);
render('slide__metal', new Friction(RATE, 2), 3, (t) => ({ ...concrete, grain: 300, grit: 0.3, ring: 0.5, ringHz: 210, speed: Math.max(0, 6 - 2 * t) }), 0.8);
render('cloth__run', new Cloth(RATE), 6, (t) => ({ left: 4.5 * tri(t, 1.45), right: 4.5 * tri(t + 0.34, 1.45), torso: 0.4, flap: 0 }), 1.2);
render('drone__hover', new Rotor(RATE, 'drone'), 8, (t) => ({ speed: 1 + 0.08 * Math.sin(1.3 * t), load: 0.4, near: 0.8 }), 0.4);
render('heli__near', new Rotor(RATE, 'helicopter'), 8, () => ({ speed: 1, load: 0.7, near: 0.8 }), 0.25);
render('heli__far', new Rotor(RATE, 'helicopter', 4), 8, () => ({ speed: 1, load: 0.3, near: 0 }), 0.35);
render('hvac__condenser', new Rotor(RATE, 'condenser'), 8, () => ({ speed: 1, load: 0.5, near: 0.4 }), 0.8);
render('hvac__extract', new Rotor(RATE, 'extract'), 8, () => ({ speed: 1, load: 0.5, near: 0.3 }), 0.8);
render('hum__transformer', new Rotor(RATE, 'transformer'), 4, () => ({ speed: 1, load: 0, near: 0 }), 0.8);
