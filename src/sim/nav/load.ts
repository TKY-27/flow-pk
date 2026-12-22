import { CollisionWorld, type Rod, type TriMesh } from '../collision';
import { SURFACE_CLASSES, type SurfaceClass } from '../surfaces';
import type { V3 } from '../vec';

/** The parts of world.json that the simulation needs. See docs/city/export-format.md. */
export interface WorldIndex {
  surfaces: SurfaceClass[];
  spawn: { pos: [number, number, number]; yaw: number };
  sliceSpawn?: { pos: [number, number, number]; yaw: number };
  landingSites: { id: string; pos: [number, number, number] }[];
  chunks: { id: string; kind: string; bounds: [[number, number, number], [number, number, number]]; collision?: string }[];
}
type RodRow = { a: [number, number, number]; b: [number, number, number]; radius: number; surface: number; chunk: string };

/** The exporter numbers surfaces by class; the simulation numbers them by material. Any material of the class behaves the same. */
const remap = (index: WorldIndex): number[] => index.surfaces.map((c) => Math.max(0, SURFACE_CLASSES.indexOf(c)));

export function parseCollision(data: ArrayBuffer, surfaces: readonly number[]): TriMesh {
  const head = new DataView(data);
  if (head.getUint32(0, true) !== 0x4c4f4346) throw new Error('Not an FCOL file');
  if (head.getUint32(4, true) !== 1) throw new Error(`FCOL version ${head.getUint32(4, true)} is not supported`);
  const vertices = head.getUint32(8, true);
  const triangles = head.getUint32(12, true);
  const ids = new Uint8Array(data, 16 + vertices * 12 + triangles * 12, triangles);
  return {
    positions: new Float32Array(data, 16, vertices * 3),
    indices: new Uint32Array(data, 16 + vertices * 12, triangles * 3),
    surfaces: Uint8Array.from(ids, (s) => surfaces[s] ?? 0),
  };
}

/** Loads every collision chunk through `read`, which takes a path below public/assets/world. */
export async function loadCollision(read: (path: string) => Promise<ArrayBuffer>): Promise<{ world: CollisionWorld; index: WorldIndex }> {
  const json = async <T>(path: string): Promise<T> => JSON.parse(new TextDecoder().decode(await read(path))) as T;
  const [index, rows] = await Promise.all([json<WorldIndex>('world.json'), json<RodRow[]>('rods.json')]);
  const surfaces = remap(index);
  const at = (p: [number, number, number]): V3 => ({ x: p[0], y: p[1], z: p[2] });
  const rods = new Map<string, Rod[]>();
  for (const r of rows) {
    const list = rods.get(r.chunk) ?? [];
    list.push({ a: at(r.a), b: at(r.b), radius: r.radius, surface: surfaces[r.surface] ?? 0 });
    rods.set(r.chunk, list);
  }
  const world = new CollisionWorld();
  const files = await Promise.all(index.chunks.map((c) => (c.collision ? read(c.collision) : null)));
  index.chunks.forEach((c, i) => {
    const file = files[i];
    if (file) world.addChunk(c.id, parseCollision(file, surfaces), rods.get(c.id));
  });
  return { world, index };
}
