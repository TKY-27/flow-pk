import { readdirSync, readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import * as exact from '../../src/core/exact';
import { Rng } from '../../src/core/rng';

type Name = keyof typeof exact;

describe('exact functions', () => {
  const rng = new Rng(5);
  const cases: [Name, () => number[]][] = [
    ['sin', () => [rng.range(-400, 400)]], ['cos', () => [rng.range(-400, 400)]], ['tan', () => [rng.range(-1.5, 1.5)]],
    ['atan', () => [rng.range(-9, 9)]], ['atan2', () => [rng.range(-2, 2), rng.range(-2, 2)]],
    ['asin', () => [rng.range(-1, 1)]], ['acos', () => [rng.range(-1, 1)]], ['exp', () => [rng.range(-40, 40)]], ['log', () => [10 ** rng.range(-12, 12)]],
  ];
  it.each(cases)('%s agrees with the engine to a few last digits', (name, args) => {
    let worst = 0;
    for (let i = 0; i < 20000; i++) {
      const a = args();
      const want = (Math[name] as (...x: number[]) => number)(...a);
      const got = (exact[name] as (...x: number[]) => number)(...a);
      worst = Math.max(worst, Math.abs(got - want) / Math.max(0.1, Math.abs(want)));
    }
    expect(worst).toBeLessThan(2e-14);
  });

  it('keeps the corners', () => {
    for (const [y, x] of [[0, 1], [0, -1], [-0, -1], [1, 0], [-1, 0], [0, 0], [-0, 0], [0, -0], [-0, -0], [1, -1], [-1, -1]] as const) expect(exact.atan2(y, x)).toBeCloseTo(Math.atan2(y, x), 14);
    expect([exact.exp(-1e3), exact.exp(0), exact.exp(1e3), exact.log(0), exact.log(1), exact.asin(1.1)]).toEqual([0, 1, Infinity, -Infinity, 0, NaN]);
  });

  it('has the same bits as on the day it was written', () => {
    const f = new Float64Array(1);
    const u = new Uint32Array(f.buffer);
    const r = new Rng(9);
    let h = 0;
    for (let i = 0; i < 5000; i++) {
      const values = [exact.sin(r.range(-50, 50)), exact.cos(r.range(-50, 50)), exact.atan2(r.range(-1, 1), r.range(-1, 1)), exact.exp(r.range(-9, 9)), exact.log(r.next() + 1e-9), exact.acos(r.range(-1, 1))];
      for (const v of values) {
        f[0] = v;
        h = (Math.imul(h ^ u[0]!, 16777619) ^ u[1]!) >>> 0;
      }
    }
    expect(h).toMatchInlineSnapshot(`4002065242`);
  });
});

it('is what the simulation uses', () => {
  const all = ['src/sim', 'src/game'].flatMap((d) => readdirSync(d, { recursive: true, encoding: 'utf8' }).filter((f) => f.endsWith('.ts')).map((f) => `${d}/${f}`));
  // Presentation may use the engine's own.
  const files = all.filter((f) => f.startsWith('src/sim') || /src\/game\/(run|helicopter|course|dialogue|tutorial)\.ts$/.test(f));
  expect(files.length).toBeGreaterThan(40);
  for (const f of files) expect(readFileSync(f, 'utf8').match(/Math\.(sin|cos|tan|atan2?|asin|acos|exp|log\w*|sinh|cosh|tanh|cbrt|expm1)\b/g), f).toBeNull();
});
