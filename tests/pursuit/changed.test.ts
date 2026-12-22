import { expect, it } from 'vitest';
import { changedBoxes } from '../../src/sim/nav/changed';
import { parseCollision } from '../../src/sim/load';

type P = [number, number, number];

/** An export with one chunk of triangles, one rod and one placed crate. */
function exported(triangles: P[][], rod: P, crate: P): (path: string) => Promise<ArrayBuffer> {
  const fcol = (list: P[][]): ArrayBuffer => {
    const n = list.length;
    const b = new ArrayBuffer(16 + n * 49);
    const head = new DataView(b);
    [0x4c4f4346, 1, n * 3, n].forEach((v, i) => head.setUint32(i * 4, v, true));
    new Float32Array(b, 16, n * 9).set(list.flat(2));
    new Uint32Array(b, 16 + n * 36, n * 3).set(Array.from({ length: n * 3 }, (_, i) => i));
    return b;
  };
  const json = (x: unknown): ArrayBuffer => new TextEncoder().encode(JSON.stringify(x)).buffer as ArrayBuffer;
  const files: Record<string, ArrayBuffer> = {
    'world.json': json({ chunks: [{ id: 'a', kind: 'infra', collision: 'a.bin' }], props: { crate: { collision: 'crate.bin' } }, instances: [{ prop: 'crate', pos: crate, yaw: 0, scale: 1 }] }),
    'rods.json': json([{ a: rod, b: [rod[0], rod[1] + 3, rod[2]], radius: 0.03, surface: 1, chunk: 'a' }]),
    'a.bin': fcol(triangles),
    'crate.bin': fcol([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]]),
  };
  return async (path) => files[path]!;
}

const floor: P[] = [[0, 0, 0], [5, 0, 0], [0, 0, 5]];
const tread: P[] = [[40, 2, 10], [41, 2, 10], [40, 2, 11]];
const before = exported([floor], [100, 0, 0], [200, 0, 0]);

it('finds nothing between two equal exports, in whatever order the triangles come', async () => {
  expect(await changedBoxes(exported([floor, tread], [100, 0, 0], [200, 0, 0]), exported([tread, floor], [100, 0, 0], [200, 0, 0]), parseCollision)).toEqual([]);
});

it('finds a new tread, a moved pipe and a moved crate, and nothing else', async () => {
  const boxes = await changedBoxes(before, exported([floor, tread], [101, 0, 0], [200, 0, 30]), parseCollision);
  expect(boxes).toEqual([[40, 10, 41, 11], [100, 0, 100, 0], [101, 0, 101, 0], [196, -4, 204, 4], [196, 26, 204, 34]]);
});
