import { NavMap } from './graph';
import { type Bounds, NavGrid } from './grid';
import { type Link, LINK_KINDS } from './links';

/**
 * `nav.bin`: "FNAV", u32 length of the JSON head, the head, padding to 4 bytes, then the arrays it lists.
 * Heights are stored in steps of 5 mm above the lower bound.
 */
interface Head {
  version: 1;
  bounds: Bounds;
  size: number;
  cells: number;
  links: number;
  /** Triangles of the collision this was made from, to notice a stale file. */
  triangles: number;
}
const FIELDS = 12;
const pad = (n: number): number => (n + 3) & ~3;

export function saveNav(grid: NavGrid, links: readonly Link[], triangles: number): Uint8Array {
  const head: Head = { version: 1, bounds: grid.bounds, size: grid.size, cells: grid.count, links: links.length, triangles };
  const text = new TextEncoder().encode(JSON.stringify(head));
  const columns = grid.nx * grid.nz;
  const lengths = [pad(text.length), pad(columns), pad(grid.count * 2), pad(grid.count), pad(grid.count), pad(grid.count), links.length * FIELDS * 4];
  const out = new Uint8Array(8 + lengths.reduce((a, b) => a + b, 0));
  const view = new DataView(out.buffer);
  view.setUint32(0, 0x56414e46, true);
  view.setUint32(4, text.length, true);
  out.set(text, 8);
  let at = 8 + lengths[0]!;
  for (let c = 0; c < columns; c++) out[at + c] = grid.start[c + 1]! - grid.start[c]!;
  at += lengths[1]!;
  for (let c = 0; c < grid.count; c++) view.setUint16(at + c * 2, Math.round((grid.y[c]! - grid.bounds.min.y) * 200), true);
  at += lengths[2]!;
  out.set(grid.walk, at);
  at += lengths[3]!;
  out.set(grid.surface, at);
  at += lengths[4]!;
  for (let c = 0; c < grid.count; c++) out[at + c] = grid.room[c]! | (grid.sky[c]! << 7);
  at += lengths[5]!;
  links.forEach((l, i) => {
    const row = [LINK_KINDS.indexOf(l.kind), l.from, l.to, l.gap, l.rise, l.run, ...l.time, ...l.risk];
    row.forEach((x, k) => view.setFloat32(at + (i * FIELDS + k) * 4, x, true));
  });
  return out;
}

export function loadNav(data: ArrayBuffer): { map: NavMap; triangles: number } {
  const view = new DataView(data);
  if (view.getUint32(0, true) !== 0x56414e46) throw new Error('Not a nav file');
  const length = view.getUint32(4, true);
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 8, length))) as Head;
  if (head.version !== 1) throw new Error(`Nav version ${String(head.version)} is not supported`);
  const grid = new NavGrid(head.bounds, head.size);
  const columns = grid.nx * grid.nz;
  let at = 8 + pad(length);
  const counts = new Uint8Array(data, at, columns);
  const column = new Uint32Array(head.cells);
  let n = 0;
  for (let c = 0; c < columns; c++) {
    grid.start[c] = n;
    for (let k = 0; k < counts[c]!; k++) column[n++] = c;
  }
  grid.start[columns] = n;
  at += pad(columns);
  const y = Float32Array.from({ length: n }, (_, c) => head.bounds.min.y + view.getUint16(at + c * 2, true) / 200);
  at += pad(n * 2);
  const walk = new Uint8Array(data, at, n);
  at += pad(n);
  const surface = new Uint8Array(data, at, n);
  at += pad(n);
  const packed = new Uint8Array(data, at, n);
  at += pad(n);
  grid.adopt(y, column, surface, packed.map((x) => x >> 7));
  grid.walk.set(walk);
  grid.room.set(packed.map((x) => x & 127));
  const links: Link[] = [];
  for (let i = 0; i < head.links; i++) {
    const f = (k: number): number => view.getFloat32(at + (i * FIELDS + k) * 4, true);
    links.push({ kind: LINK_KINDS[f(0)]!, from: f(1), to: f(2), gap: f(3), rise: f(4), run: f(5), time: [f(6), f(7), f(8)], risk: [f(9), f(10), f(11)] });
  }
  return { map: new NavMap(grid, links), triangles: head.triangles };
}
