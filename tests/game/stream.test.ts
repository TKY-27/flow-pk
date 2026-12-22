import { expect, it } from 'vitest';
import { away, ranges, stacksOf } from '../../src/world/stream';

const levels = [{ file: 'a', distance: 0 }, { file: 'b', distance: 45 }, { file: 'c', distance: 140 }];
const here = { first: 0, count: 1 };

it('covers every distance exactly once, whichever levels have arrived', () => {
  for (let mask = 1; mask < 8; mask++) {
    const r = ranges({ levels, parts: levels.map((_, i) => (mask & (1 << i) ? here : null)) });
    for (const d of [0, 10, 44, 46, 139, 141, 900]) expect(r.filter((x) => x && d >= x[0] && d < x[1])).toHaveLength(1);
  }
  expect(ranges({ levels, parts: [here, here, here] })).toEqual([[0, 45], [45, 140], [140, 65535]]);
});

it('keeps the copies of a prop with the chunk they stand on', () => {
  const file = {
    lightmaps: { lm0: { size: 1 } }, props: { pot: { lods: [{ file: 'pot', distance: 0 }] } },
    chunks: [{ id: 'q1', lightmap: 'lm0', lods: levels, min: [0, 0, 0], max: [10, 10, 10] }],
    instances: [{ prop: 'pot', chunk: 'q1', pos: [1, 2, 3] }, { prop: 'pot', chunk: 'q1', pos: [5, 2, 3] }, { prop: 'pot', chunk: 'q2', pos: [500, 2, 3] }],
  } as unknown as Parameters<typeof stacksOf>[0];
  const s = stacksOf(file);
  expect(s.map((x) => x.instances?.length ?? 0)).toEqual([0, 2, 1]);
  expect(away(s[1]!, { x: 3, y: 2, z: 3 })).toBe(0);
  expect(away(s[0]!, { x: 13, y: 5, z: 14 })).toBe(5);
});
