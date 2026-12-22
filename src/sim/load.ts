import * as M from '../core/exact';
import { CollisionWorld, type Rod, type TriMesh } from './collision';
import type { V3 } from './vec';

type P3 = [number, number, number];

/** The parts of world.json that a body needs. The format is described in docs/city/export-format.md. */
export interface WorldIndex {
  spawn: { pos: P3; yaw: number };
  sliceSpawn: { pos: P3; yaw: number };
  chunks: { id: string; kind: string; min: P3; max: P3; collision?: string | null }[];
  props: Record<string, { collision?: string | null }>;
  instances: { prop: string; chunk: string; pos: P3; yaw: number; tilt?: [number, number]; scale: number }[];
  /** Things that react: washing lines, and panes that break. Panes have no static collision. */
  layout?: { lines?: { a: P3; b: P3 }[]; panes?: { centre: P3; normal: P3; half: [number, number] }[] };
}
interface RodRow {
  a: P3;
  b: P3;
  radius: number;
  surface: number;
  chunk: string;
}
/** Runtime x and z extents of the part of the city to load. */
export interface Region {
  x: [number, number];
  z: [number, number];
}

type Arrays = { positions: Float32Array; indices: Uint32Array; surfaces: Uint8Array };

export function parseCollision(data: ArrayBuffer): Arrays {
  const head = new DataView(data);
  if (head.getUint32(0, true) !== 0x4c4f4346) throw new Error('Not an FCOL file');
  if (head.getUint32(4, true) !== 1) throw new Error(`FCOL version ${head.getUint32(4, true)} is not supported`);
  const v = head.getUint32(8, true);
  const t = head.getUint32(12, true);
  return { positions: new Float32Array(data, 16, v * 3), indices: new Uint32Array(data, 16 + v * 12, t * 3), surfaces: new Uint8Array(data, 16 + v * 12 + t * 12, t) };
}

const at = (p: P3): V3 => ({ x: p[0], y: p[1], z: p[2] });

/** Loads collision, rods and placed props through `read`, which takes a path below the world folder. */
export async function loadWorld(read: (path: string) => Promise<ArrayBuffer>, region?: Region): Promise<{ world: CollisionWorld; index: WorldIndex; meshes: TriMesh[] }> {
  const json = async <T>(path: string): Promise<T> => JSON.parse(new TextDecoder().decode(await read(path))) as T;
  const [index, rows] = await Promise.all([json<WorldIndex>('world.json'), json<RodRow[]>('rods.json')]);
  const inside = (min: P3, max: P3): boolean => !region || (max[0] > region.x[0] && min[0] < region.x[1] && max[2] > region.z[0] && min[2] < region.z[1]);
  const rods = new Map<string, Rod[]>();
  for (const r of rows) {
    if (!inside(r.a, r.a) && !inside(r.b, r.b)) continue;
    const list = rods.get(r.chunk) ?? [];
    list.push({ a: at(r.a), b: at(r.b), radius: r.radius, surface: r.surface });
    rods.set(r.chunk, list);
  }
  const world = new CollisionWorld();
  const meshes: TriMesh[] = [];
  // The backdrop is out of reach.
  const chunks = index.chunks.filter((c) => c.collision && c.kind !== 'backdrop' && inside(c.min, c.max));
  // Always added in the same order: equal hits are settled by it, and replays must not depend on the network.
  const files = await Promise.all(chunks.map((c) => read(c.collision as string)));
  chunks.forEach((c, i) => {
    const mesh = parseCollision(files[i] as ArrayBuffer);
    meshes.push(mesh);
    world.addChunk(c.id, mesh, rods.get(c.id));
  });

  const placed = index.instances.filter((i) => index.props[i.prop]?.collision && inside(i.pos, i.pos));
  const shapes = new Map<string, Arrays>();
  await Promise.all([...new Set(placed.map((i) => i.prop))].map(async (name) => shapes.set(name, parseCollision(await read(index.props[name]!.collision as string)))));
  const positions: number[] = [];
  const indices: number[] = [];
  const surfaces: number[] = [];
  for (const i of placed) {
    const mesh = shapes.get(i.prop) as Arrays;
    const [pitch, roll] = i.tilt ?? [0, 0];
    const [cy, sy, cr, sr, cp, sp] = [M.cos(i.yaw), M.sin(i.yaw), M.cos(-roll), M.sin(-roll), M.cos(pitch), M.sin(pitch)];
    const base = positions.length / 3;
    for (let k = 0; k < mesh.positions.length; k += 3) {
      // T(pos) * Ry(yaw) * Rz(-roll) * Rx(pitch) * scale
      const x = (mesh.positions[k] as number) * i.scale;
      const y = (mesh.positions[k + 1] as number) * i.scale;
      const z = (mesh.positions[k + 2] as number) * i.scale;
      const y1 = y * cp - z * sp;
      const z1 = y * sp + z * cp;
      const x2 = x * cr - y1 * sr;
      const y2 = x * sr + y1 * cr;
      positions.push(i.pos[0] + x2 * cy + z1 * sy, i.pos[1] + y2, i.pos[2] - x2 * sy + z1 * cy);
    }
    for (const n of mesh.indices) indices.push(base + n);
    for (const s of mesh.surfaces) surfaces.push(s);
  }
  if (surfaces.length > 0) {
    const mesh = { positions: Float32Array.from(positions), indices: Uint32Array.from(indices), surfaces: Uint8Array.from(surfaces) };
    meshes.push(mesh);
    world.addChunk('props', mesh);
  }
  return { world, index, meshes };
}
