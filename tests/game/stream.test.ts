import { expect, it } from 'vitest';
import { away, stacksOf } from '../../src/world/stream';

const levels = [{ file: 'a', distance: 0 }, { file: 'b', distance: 45 }, { file: 'c', distance: 140 }];
it('knows every place a prop stands at', () => {
  const file = {
    lightmaps: { lm0: { size: 1 } }, props: { pot: { lods: [{ file: 'pot', distance: 0 }] } },
    chunks: [{ id: 'q1', lightmap: 'lm0', lods: levels, min: [0, 0, 0], max: [10, 10, 10] }],
    instances: [{ prop: 'pot', chunk: 'q1', pos: [1, 2, 3] }, { prop: 'pot', chunk: 'q1', pos: [5, 2, 3] }, { prop: 'pot', chunk: 'q2', pos: [500, 2, 3] }],
  } as unknown as Parameters<typeof stacksOf>[0];
  const s = stacksOf(file);
  expect(s.map((x) => [x.prop, x.boxes.length])).toEqual([[false, 1], [true, 2]]);
  expect(away(s[1]!.boxes, { x: 3, y: 2, z: 3 })).toBe(0);
  expect(away(s[1]!.boxes, { x: 490, y: 2, z: 3 })).toBe(10);
  expect(away(s[0]!.boxes, { x: 13, y: 5, z: 14 })).toBe(5);
});
