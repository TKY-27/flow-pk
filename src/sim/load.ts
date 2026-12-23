import * as M from '../core/exact';
import { buildChunk, type Chunk, CollisionWorld, type Rod, type TriMesh } from './collision';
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

/** Strips from west to east into which the placed props are divided: one tree over all of them would be slow to build. */
const STRIPS = 6;
type Part = { id: string; chunk: Chunk | null; rods?: readonly Rod[] };

/** Collision, rods and placed props, or every `of`-th piece of them. `read` takes a path below the world folder. */
export async function loadParts(read: (path: string) => Promise<ArrayBuffer>, region?: Region, n = 0, of = 1): Promise<{ parts: Part[]; index: WorldIndex; meshes: TriMesh[] }> {
  const json = async <T>(path: string): Promise<T> => JSON.parse(new TextDecoder().decode(await read(path))) as T;
  const [index, rows] = await Promise.all([json<WorldIndex>('world.json'), json<RodRow[]>('rods.json')]);
  const inside = (min: P3, max: P3): boolean => !region || (max[0] > region.x[0] && min[0] < region.x[1] && max[2] > region.z[0] && min[2] < region.z[1]);
  // The backdrop is out of reach.
  const chunks = index.chunks.filter((c) => c.collision && c.kind !== 'backdrop' && inside(c.min, c.max)).filter((_, i) => i % of === n);
  const mine = new Set(chunks.map((c) => c.id));
  const rods = new Map<string, Rod[]>();
  for (const r of rows) {
    if (!mine.has(r.chunk) || (!inside(r.a, r.a) && !inside(r.b, r.b))) continue;
    const list = rods.get(r.chunk) ?? [];
    list.push({ a: at(r.a), b: at(r.b), radius: r.radius, surface: r.surface });
    rods.set(r.chunk, list);
  }
  const meshes: TriMesh[] = [];
  // Always added in the same order: equal hits are settled by it, and replays must not depend on the network.
  const files = await Promise.all(chunks.map((c) => read(c.collision as string)));
  const parts: Part[] = chunks.map((c, i) => {
    const mesh = parseCollision(files[i] as ArrayBuffer);
    meshes.push(mesh);
    return { id: c.id, chunk: buildChunk(mesh), rods: rods.get(c.id) ?? [] };
  });

  const solid = index.instances.filter((i) => index.props[i.prop]?.collision);
  const [west, east] = solid.reduce(([lo, hi], i) => [Math.min(lo, i.pos[0]), Math.max(hi, i.pos[0])], [Infinity, -Infinity]);
  const shapes = new Map<string, Promise<Arrays>>();
  const shape = (name: string): Promise<Arrays> => {
    let s = shapes.get(name);
    if (!s) shapes.set(name, (s = read(index.props[name]!.collision as string).then(parseCollision)));
    return s;
  };
  for (let strip = n; strip < STRIPS; strip += of) {
    const placed = solid.filter((i) => Math.min(STRIPS - 1, Math.floor(((i.pos[0] - west) / Math.max(1, east - west)) * STRIPS)) === strip && inside(i.pos, i.pos));
    const of_ = await Promise.all(placed.map((i) => shape(i.prop)));
    const mesh = { positions: new Float32Array(of_.reduce((t, m) => t + m.positions.length, 0)), indices: new Uint32Array(of_.reduce((t, m) => t + m.indices.length, 0)), surfaces: new Uint8Array(of_.reduce((t, m) => t + m.surfaces.length, 0)) };
    let [v, k3, t] = [0, 0, 0];
    placed.forEach((i, m) => {
      const { positions, indices, surfaces } = of_[m]!;
      const [pitch, roll] = i.tilt ?? [0, 0];
      const [cy, sy, cr, sr, cp, sp] = [M.cos(i.yaw), M.sin(i.yaw), M.cos(-roll), M.sin(-roll), M.cos(pitch), M.sin(pitch)];
      const base = v / 3;
      for (let k = 0; k < positions.length; k += 3) {
        // T(pos) * Ry(yaw) * Rz(-roll) * Rx(pitch) * scale
        const x = (positions[k] as number) * i.scale;
        const y = (positions[k + 1] as number) * i.scale;
        const z = (positions[k + 2] as number) * i.scale;
        const y1 = y * cp - z * sp;
        const z1 = y * sp + z * cp;
        const x2 = x * cr - y1 * sr;
        mesh.positions[v++] = i.pos[0] + x2 * cy + z1 * sy;
        mesh.positions[v++] = i.pos[1] + x * sr + y1 * cr;
        mesh.positions[v++] = i.pos[2] - x2 * sy + z1 * cy;
      }
      for (const c of indices) mesh.indices[k3++] = base + c;
      mesh.surfaces.set(surfaces, t);
      t += surfaces.length;
    });
    if (t === 0) continue;
    meshes.push(mesh);
    parts.push({ id: `props_${strip}`, chunk: buildChunk(mesh) });
  }
  if (n === 0 && !region) {
    const mesh = brim();
    meshes.push(mesh);
    parts.push({ id: 'brim', chunk: buildChunk(mesh) });
  }
  return { parts, index, meshes };
}

/** Where the city ends in the north and the east, metres. The export closes these lines 5 m high, and a leap from a roof goes higher. */
const NORTH = -703.6;
const EAST = 1069.4;
function brim(): TriMesh {
  const wall = (ax: number, az: number, bx: number, bz: number): number[] => [ax, 15, az, bx, 15, bz, bx, 120, bz, ax, 120, az];
  return { positions: new Float32Array([...wall(-60, NORTH, EAST, NORTH), ...wall(EAST, NORTH, EAST, 0)]), indices: new Uint32Array([0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7]), surfaces: new Uint8Array(4) };
}

/** The whole collision world, on this thread. */
export async function loadWorld(read: (path: string) => Promise<ArrayBuffer>, region?: Region): Promise<{ world: CollisionWorld; index: WorldIndex; meshes: TriMesh[] }> {
  const { parts, index, meshes } = await loadParts(read, region);
  const world = new CollisionWorld();
  world.addBuilt(parts);
  return { world, index, meshes };
}
