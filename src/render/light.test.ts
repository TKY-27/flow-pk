import { expect, it } from 'vitest';
import { Rng } from '../core/rng';
import { cellTable, half, placeTiles } from './light';
import type { Triple } from './pack';

it('places light tiles on pages without overlap', () => {
  const rng = new Rng(5);
  const tiles = Array.from({ length: 400 }, () => ({ size: [16 * (1 + Math.floor(rng.range(0, 40))), 16 * (1 + Math.floor(rng.range(0, 30)))] as [number, number] }));
  const taken = new Set<string>();
  placeTiles(tiles).forEach((p, i) => {
    const [w, h] = tiles[i]!.size;
    expect(p.x + w).toBeLessThanOrEqual(2048);
    expect(p.y + h).toBeLessThanOrEqual(2048);
    for (let y = p.y; y < p.y + h; y += 16) for (let x = p.x; x < p.x + w; x += 16) {
      expect(taken.has(`${p.page}/${x}/${y}`)).toBe(false);
      taken.add(`${p.page}/${x}/${y}`);
    }
  });
});

it('names for every point the boxes that hold it, up to the first that covers its whole cell', () => {
  const rng = new Rng(8);
  const box = (at: Triple, size: number): { min: Triple; max: Triple } => ({ min: at, max: at.map((v) => v + size) as Triple });
  // A floor of large zones side by side, and small rooms anywhere in it.
  const boxes = [0, 60, 120].flatMap((x) => [0, 60].map((z) => box([x, 0, z], 60)));
  for (let i = 0; i < 6; i++) boxes.push(box([rng.range(0, 160), rng.range(0, 40), rng.range(0, 100)], rng.range(3, 14)));
  const dims: Triple = [19, 7, 13];
  const table = cellTable(boxes, [-5, -5, -5], dims);
  for (let n = 0; n < 4000; n++) {
    const p: Triple = [rng.range(0, 180), rng.range(0, 60), rng.range(0, 120)];
    const c = p.map((v) => Math.floor((v + 5) / 10));
    const at = (c[0]! + dims[0] * (c[1]! + dims[1] * c[2]!)) * 4;
    const listed = [...table.subarray(at, at + 4)].filter((i) => i !== 0xffff);
    const holds = boxes.map((b, i) => ({ b, i })).filter(({ b }) => p.every((v, k) => v >= b.min[k]! && v <= b.max[k]!));
    const smallest = holds.sort((a, b) => a.b.max[0] - a.b.min[0] - (b.b.max[0] - b.b.min[0]))[0]!;
    // Equal zones meet at their faces, so any of them will do there.
    expect(listed.some((i) => holds.some((h) => h.i === i && h.b.max[0] - h.b.min[0] === smallest.b.max[0] - smallest.b.min[0]))).toBe(true);
  }
});

it('packs half floats', () => {
  for (const [v, b] of [[0, 0], [1, 0x3c00], [0.5, 0x3800], [1.5, 0x3e00], [65504, 0x7bff], [2 ** -20, 16], [1.9999, 0x4000]] as const) expect(half(v)).toBe(b);
});
