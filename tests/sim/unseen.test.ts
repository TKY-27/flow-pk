import { describe, expect, it } from 'vitest';
import { fuzz, newResult } from './fuzz';

describe('gate G2 on gyms the controller has never seen', () => {
  // 10,000 s run in tests/sim/fuzz-run.mjs; this is the part that fits in every test run.
  it.each([101, 102, 103, 104])('batch %i: no jumps, tunnelling, sliding contacts, impossible forces or dead ends', (batch) => {
    const result = newResult();
    for (let i = 0; i < 12; i++) fuzz(batch * 1000 + i, 40, result);
    expect(result.violations).toEqual([]);
    expect(Object.keys(result.verbs).length).toBeGreaterThan(20);
  }, 30000);
});
