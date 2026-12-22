import { readFileSync, statSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { SURFACE_CLASSES } from '../sim/surfaces';
import type { V3 } from '../sim/vec';
import { airCutoff, SPACES, Surroundings, trace, type AcousticWorld } from './acoustics';
import { Aeolian, Friction, Master, Rotor, Wind, type Kernel } from './dsp/kernels';

const RATE = 48000;
const ASSETS = new URL('../../public/assets/audio/', import.meta.url);

function run<K extends string>(kernel: Kernel<K>, seconds: number, params: Record<K, number>): [Float32Array, Float32Array] {
  const n = Math.floor((seconds * RATE) / 128) * 128;
  const l = new Float32Array(n);
  const r = new Float32Array(n);
  for (let i = 0; i < n; i += 128) kernel.process(l.subarray(i, i + 128), r.subarray(i, i + 128), params);
  return [l, r];
}
const level = (x: Float32Array): number => 10 * Math.log10(x.reduce((s, v) => s + v * v, 0) / x.length + 1e-20);
/** Energy at one frequency, by correlation. */
const tone = (x: Float32Array, hz: number): number => {
  let c = 0;
  let s = 0;
  for (let i = 0; i < x.length; i++) {
    c += x[i]! * Math.cos((2 * Math.PI * hz * i) / RATE);
    s += x[i]! * Math.sin((2 * Math.PI * hz * i) / RATE);
  }
  return Math.hypot(c, s) / x.length;
};

/** An endless wall at x = `at`, `top` metres high, on open ground. */
const wall = (at: number, top: number): AcousticWorld => ({
  raycast(o, d, max) {
    const t = (at - o.x) / (d.x || 1e-12);
    const y = o.y + d.y * t;
    return t > 0 && t < max && y < top ? { dist: t, point: { x: at, y, z: o.z + d.z * t }, normal: { x: -Math.sign(d.x), y: 0, z: 0 }, surface: 0 } : null;
  },
});
const v = (x: number, y: number, z: number): V3 => ({ x, y, z });

describe('shipped assets', () => {
  const manifest = JSON.parse(readFileSync(new URL('manifest.json', ASSETS), 'utf8')) as { files: Record<string, { opus: string; aac: string; seconds: number }>; clips: Record<string, { file: string; at: [number, number][] }> };

  it('has every contact sound for every surface the simulation can report', () => {
    for (const s of new Set(SURFACE_CLASSES)) {
      for (const clip of [`strike.${s}.soft`, `strike.${s}.hard`, `push.${s}`, `land.${s}`, `slap.${s}`, `grab.${s}`]) expect(manifest.clips[clip]?.at.length, clip).toBeGreaterThanOrEqual(4);
    }
  });

  it('has a response for every space and a clip for every note of the score', () => {
    for (const s of SPACES) expect(manifest.clips).toHaveProperty([s]);
    const score = JSON.parse(readFileSync(new URL('score.json', ASSETS), 'utf8')) as { forms: Record<string, string[]>; sections: Record<string, { bars: number; layers: Record<string, [number, string][]> }> };
    for (const [name, section] of Object.entries(score.sections)) {
      for (const [time, clip] of Object.values(section.layers).flat()) {
        expect(manifest.clips, `${name}: ${clip}`).toHaveProperty([clip]);
        expect(time, `${name}: ${clip}`).toBeLessThan(section.bars * 8);
      }
    }
    for (const name of Object.values(score.forms).flat()) expect(score.sections).toHaveProperty([name]);
  });

  it('stays inside its files and under 25 MB', () => {
    for (const [name, c] of Object.entries(manifest.clips)) for (const [start, length] of c.at) expect(start + length, name).toBeLessThanOrEqual(manifest.files[c.file]!.seconds);
    const bytes = Object.values(manifest.files).reduce((s, f) => s + statSync(new URL(f.opus, ASSETS)).size + statSync(new URL(f.aac, ASSETS)).size, 0);
    expect(bytes / 1e6).toBeLessThan(25);
  });
});

describe('occlusion', () => {
  const ear = v(0, 1.6, 0);
  it('leaves a clear line alone', () => {
    expect(trace(wall(50, 3), v(20, 1.6, 0), ear)).toMatchObject({ gainDb: 0, distance: 20 });
  });
  it('bends over a low wall: quieter, duller, and from above', () => {
    const p = trace(wall(10, 3), v(20, 1.6, 0), ear);
    expect(p.gainDb).toBeLessThan(-5);
    expect(p.gainDb).toBeGreaterThan(-24);
    expect(p.cutoff).toBeLessThan(8000);
    expect(p.from.y).toBeGreaterThan(1.6);
    expect(p.distance).toBeGreaterThan(20);
  });
  it('loses more behind a higher wall, and most when there is no way round', () => {
    const low = trace(wall(10, 3), v(20, 1.6, 0), ear).gainDb;
    const high = trace(wall(10, 9), v(20, 1.6, 0), ear).gainDb;
    expect(high).toBeLessThan(low);
    expect(trace(wall(10, 500), v(20, 1.6, 0), ear).gainDb).toBeLessThan(high);
  });
  it('dulls with distance', () => {
    expect(airCutoff(30)).toBeCloseTo(8000, -2);
    expect(airCutoff(600)).toBeLessThan(1500);
  });
});

describe('surroundings', () => {
  const dominant = (world: AcousticWorld): string => {
    const s = new Surroundings();
    s.sense(world, v(0, 1.6, 0), 0, 64, 0);
    expect(s.weights.reduce((a, b) => a + b, 0)).toBeCloseTo(1, 4);
    return SPACES[s.weights.indexOf(Math.max(...s.weights))]!;
  };
  /** Inside of a box centred on the listener, with or without a lid. */
  const inside = (x: number, z: number, height: number, lid: boolean): AcousticWorld => ({
    raycast(o, d, max) {
      const hits: { dist: number; normal: V3 }[] = [];
      for (const [k, limit] of [['x', x / 2], ['z', z / 2]] as const) {
        const t = (Math.sign(d[k]) * limit - o[k]) / (d[k] || 1e-12);
        if (o.y + d.y * t < height) hits.push({ dist: t, normal: { x: k === 'x' ? -Math.sign(d.x) : 0, y: 0, z: k === 'z' ? -Math.sign(d.z) : 0 } });
      }
      if (d.y < 0) hits.push({ dist: -o.y / d.y, normal: v(0, 1, 0) });
      else if (lid) hits.push({ dist: (height - o.y) / d.y, normal: v(0, -1, 0) });
      const h = hits.sort((a, b) => a.dist - b.dist)[0];
      return h && h.dist < max ? { ...h, point: v(o.x + d.x * h.dist, o.y + d.y * h.dist, o.z + d.z * h.dist), surface: 0 } : null;
    },
  });
  it.each([
    ['roof', inside(170, 170, 0.5, false)], ['street', inside(160, 18, 24, false)], ['lane', inside(90, 3.6, 15, false)], ['stair', inside(5.6, 2.8, 5, true)],
    ['corridor', inside(34, 2.1, 2.6, true)], ['room', inside(11, 7, 2.8, true)], ['hall', inside(44, 26, 13, true)], ['carpark', inside(60, 32, 2.7, true)],
  ] as const)('recognises a %s from rays alone', (name, world) => {
    expect(dominant(world)).toBe(name);
  });
});

describe('live kernels', () => {
  it('wind grows about 50 dB per decade of speed and is quieter in the windward ear', () => {
    const at = (speed: number, angle = 0): [number, number] => {
      const [l, r] = run(new Wind(RATE), 6, { speed, angle, gust: 0, edge: 0 });
      return [level(l), level(r)];
    };
    const slope = (at(12)[0] - at(4)[0]) / Math.log10(3);
    expect(slope).toBeGreaterThan(35);
    expect(slope).toBeLessThan(65);
    const [left, right] = at(8, Math.PI / 2); // wind from the right
    expect(left - right).toBeGreaterThan(3);
  });

  it('a cable sings at the Strouhal frequency and follows the wind', () => {
    const peak = (speed: number): number => {
      const [x] = run(new Aeolian(RATE, 3), 2, { speed, diameter: 0.004, length: 400, count: 1 });
      let best = 0;
      let at = 0;
      for (let hz = 150; hz < 1000; hz *= 1.06) {
        const e = tone(x, hz) + tone(x, hz * 1.02) + tone(x, hz * 1.04);
        if (e > best) [best, at] = [e, hz];
      }
      return at;
    };
    expect(peak(12) / peak(6)).toBeGreaterThan(1.5);
  });

  it('a helicopter thumps at its blade rate, and slower rotors thump slower', () => {
    const [x] = run(new Rotor(RATE, 'helicopter'), 4, { speed: 1, load: 0.5, near: 0 });
    const f = 6.38 * 4;
    expect(tone(x, f)).toBeGreaterThan(8 * tone(x, f * 1.5));
    expect(Math.abs(x.reduce((a, b) => a + b, 0) / x.length)).toBeLessThan(0.02);
  });

  it('dragging is silent when nothing moves and louder when it moves faster', () => {
    const p = { load: 1, grain: 260, width: 0.45, grit: 1, rub: 0.5, centre: 1100, ringHz: 200, ring: 0, squeal: 0 };
    expect(level(run(new Friction(RATE), 1, { ...p, speed: 0 })[0])).toBeLessThan(-90);
    expect(level(run(new Friction(RATE), 2, { ...p, speed: 6 })[0])).toBeGreaterThan(level(run(new Friction(RATE), 2, { ...p, speed: 2 })[0]) + 4);
  });

  const sine = (hz: number, gain: number, seconds = 2): Float32Array => Float32Array.from({ length: seconds * RATE }, (_, i) => gain * Math.sin((2 * Math.PI * hz * i) / RATE));
  const master = (x: Float32Array, p: { ceiling: number; night: number; small: number }): Float32Array => {
    const m = new Master(RATE);
    const l = x.slice();
    const r = x.slice();
    for (let i = 0; i + 128 <= x.length; i += 128) m.process(l.subarray(i, i + 128), r.subarray(i, i + 128), p);
    return l.subarray(RATE / 2, x.length - 128);
  };
  it('the limiter holds its ceiling and leaves quiet sound alone', () => {
    expect(master(sine(300, 4), { ceiling: 0.86, night: 0, small: 0 }).reduce((a, b) => Math.max(a, Math.abs(b)), 0)).toBeLessThanOrEqual(0.861);
    expect(level(master(sine(300, 0.1), { ceiling: 0.86, night: 0, small: 0 }))).toBeCloseTo(level(sine(300, 0.1)), 1);
  });
  it('night mode brings loud and quiet closer together', () => {
    const p = { ceiling: 0.86, night: 1, small: 0 };
    const before = level(sine(500, 0.3)) - level(sine(500, 0.01));
    expect(level(master(sine(500, 0.3), p)) - level(master(sine(500, 0.01), p))).toBeLessThan(before - 8);
  });
  it('small-speaker mode moves a 50 Hz pulse up to where a laptop can play it', () => {
    const plain = master(sine(50, 0.2), { ceiling: 0.86, night: 0, small: 0 });
    const small = master(sine(50, 0.2), { ceiling: 0.86, night: 0, small: 1 });
    expect(tone(small, 50)).toBeLessThan(0.5 * tone(plain, 50));
    expect(tone(small, 150) + tone(small, 200) + tone(small, 250)).toBeGreaterThan(10 * (tone(plain, 150) + tone(plain, 200) + tone(plain, 250)));
  });
});
