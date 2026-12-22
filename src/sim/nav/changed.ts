import type { parseCollision, WorldIndex } from '../load';

/** Reads a file of a world folder. */
export type Read = (path: string) => Promise<ArrayBuffer>;
/** x0, z0, x1, z1 on the ground. */
export type Box = [number, number, number, number];

type P3 = [number, number, number];
type Triangle = [P3, P3, P3, number];
type Rod = { a: P3; b: P3 };
interface Export {
  read: Read;
  index: WorldIndex;
  rods: Rod[];
}

/** How far a placed prop reaches from its origin, metres. */
const PROP = 4;

const same = (a: ArrayBuffer, b: ArrayBuffer): boolean => {
  const [p, q] = [new Uint8Array(a), new Uint8Array(b)];
  return p.length === q.length && p.every((x, i) => x === q[i]);
};
const span = (...p: P3[]): Box => [Math.min(...p.map((q) => q[0])), Math.min(...p.map((q) => q[2])), Math.max(...p.map((q) => q[0])), Math.max(...p.map((q) => q[2]))];

/** What only one of two lists holds. */
function difference<T>(a: readonly T[], b: readonly T[]): T[] {
  const count = new Map<string, { x: T; n: number }>();
  for (const [list, sign] of [[a, 1], [b, -1]] as const) {
    for (const x of list) {
      const key = JSON.stringify(x);
      const e = count.get(key) ?? { x, n: 0 };
      e.n += sign;
      count.set(key, e);
    }
  }
  return [...count.values()].filter((e) => e.n !== 0).map((e) => e.x);
}

/** Where the solid world differs between two exports of the city: triangles, rods and placed props. */
export async function changedBoxes(before: Read, after: Read, parse: typeof parseCollision): Promise<Box[]> {
  const open = async (read: Read): Promise<Export> => {
    const json = async <T>(path: string): Promise<T> => JSON.parse(new TextDecoder().decode(await read(path))) as T;
    return { read, index: await json<WorldIndex>('world.json'), rods: await json<Rod[]>('rods.json') };
  };
  const [was, is] = await Promise.all([open(before), open(after)]);

  const solid = (side: Export): Map<string, string> => new Map(side.index.chunks.filter((c) => c.collision && c.kind !== 'backdrop').map((c) => [c.id, c.collision as string]));
  const triangles = (data: ArrayBuffer | null): Triangle[] => {
    if (!data) return [];
    const { positions, indices, surfaces } = parse(data);
    const corner = (i: number): P3 => [0, 1, 2].map((k) => Math.round((positions[indices[i]! * 3 + k] as number) * 1000) / 1000) as P3;
    return Array.from(surfaces, (s, t) => [corner(t * 3), corner(t * 3 + 1), corner(t * 3 + 2), s]);
  };
  const boxes: Box[] = [];
  const [a, b] = [solid(was), solid(is)];
  for (const id of new Set([...a.keys(), ...b.keys()])) {
    const [p, q] = await Promise.all([a.has(id) ? was.read(a.get(id)!) : null, b.has(id) ? is.read(b.get(id)!) : null]);
    if (!p || !q || !same(p, q)) boxes.push(...difference(triangles(p), triangles(q)).map((t) => span(t[0], t[1], t[2])));
  }
  boxes.push(...difference(was.rods, is.rods).map((r) => span(r.a, r.b)));

  // A prop of another shape counts as moved wherever it stands.
  const shape = async (side: Export, name: string): Promise<ArrayBuffer> => {
    const path = side.index.props[name]?.collision;
    return path ? side.read(path) : new ArrayBuffer(0);
  };
  const other = new Set<string>();
  for (const name of new Set([...Object.keys(was.index.props), ...Object.keys(is.index.props)])) {
    if (!same(await shape(was, name), await shape(is, name))) other.add(name);
  }
  const placed = (side: Export, mark: string): { prop: string; pos: P3 }[] =>
    side.index.instances.filter((i) => side.index.props[i.prop]?.collision).map(({ prop, pos, yaw, tilt, scale }) => ({ prop: other.has(prop) ? `${prop} ${mark}` : prop, pos, yaw, tilt, scale }));
  boxes.push(...difference(placed(was, 'was'), placed(is, 'is')).map(({ pos }): Box => [pos[0] - PROP, pos[2] - PROP, pos[0] + PROP, pos[2] + PROP]));
  return boxes;
}
