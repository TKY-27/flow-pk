/** Turns chunk and prop meshes into the pools' format. No GPU and no page, so that a worker can do it. */
import { Matrix4, type Vector3 } from 'three';

export type Triple = [number, number, number];

export const VERTEX_BYTES = 36;
const CLUSTER_TRIANGLES = 128;
export const CLUSTER_WORDS = 16;
const GLASS_FACADE = 28;
const GLASS_CLEAR = 29;

export interface Packed {
  vertices: ArrayBuffer;
  indices: Uint32Array;
  clusters: ArrayBuffer;
  anchor: Triple;
  near: number;
  far: number;
}

function octahedral(x: number, y: number, z: number): [number, number] {
  const s = 1 / (Math.abs(x) + Math.abs(y) + Math.abs(z));
  let u = x * s;
  let v = y * s;
  if (z < 0) {
    const t = (1 - Math.abs(v)) * (u >= 0 ? 1 : -1);
    v = (1 - Math.abs(u)) * (v >= 0 ? 1 : -1);
    u = t;
  }
  return [u, v];
}

/** Turns one contract primitive into pool format. `anchor` is where LOD distance is measured from. */
export function pack(
  geometry: import('three').BufferGeometry, matrix: Matrix4, lightmap: number, vertexBase: number, indexBase: number,
  anchor: Vector3, near: number, far: number, part = 0,
): Packed {
  geometry.applyMatrix4(matrix);
  const attribute = (name: string) => {
    const a = geometry.getAttribute(name);
    if (!a) throw new Error(`Chunk mesh lacks ${name}; see the static world contract in docs/ARCHITECTURE.md`);
    return a;
  };
  const [p, n, uv, uv1, mat, color] = ['position', 'normal', 'uv', 'uv1', '_mat', 'color'].map(attribute) as [
    ReturnType<typeof attribute>, ReturnType<typeof attribute>, ReturnType<typeof attribute>, ReturnType<typeof attribute>, ReturnType<typeof attribute>, ReturnType<typeof attribute>];
  const count = p.count;
  const vertices = new ArrayBuffer(count * VERTEX_BYTES);
  const f32 = new Float32Array(vertices);
  const i16 = new Int16Array(vertices);
  const u16 = new Uint16Array(vertices);
  const u8 = new Uint8Array(vertices);
  for (let i = 0; i < count; i++) {
    const w = i * 9;
    f32[w] = p.getX(i);
    f32[w + 1] = p.getY(i);
    f32[w + 2] = p.getZ(i);
    const o = octahedral(n.getX(i), n.getY(i), n.getZ(i));
    i16[w * 2 + 6] = Math.round(o[0] * 32767);
    i16[w * 2 + 7] = Math.round(o[1] * 32767);
    f32[w + 4] = uv.getX(i);
    f32[w + 5] = uv.getY(i);
    u16[w * 2 + 12] = Math.round(uv1.getX(i) * 65535);
    u16[w * 2 + 13] = Math.round(uv1.getY(i) * 65535);
    u8[w * 4 + 28] = Math.round(color.getX(i) * 255);
    u8[w * 4 + 29] = Math.round(color.getY(i) * 255);
    u8[w * 4 + 30] = Math.round(color.getZ(i) * 255);
    u8[w * 4 + 31] = Math.round(color.getW(i) * 255);
    u8[w * 4 + 32] = mat.getX(i);
    u8[w * 4 + 33] = lightmap;
    u16[w * 2 + 17] = part;
  }

  const index = geometry.getIndex();
  if (!index) throw new Error('Chunk mesh must be indexed');
  const src = index.array;
  const triangles = src.length / 3;
  const bin = (t: number): number => {
    const m = mat.getX(src[t * 3] as number);
    return m === GLASS_FACADE ? 1 : m === GLASS_CLEAR ? 2 : 0;
  };
  const ranges: [number, number][] = [];
  for (let start = 0; start < triangles; ) {
    let end = start + 1;
    const b = bin(start);
    while (end < triangles && end - start < CLUSTER_TRIANGLES && bin(end) === b) end++;
    ranges.push([start, end]);
    start = end;
  }
  const indices = new Uint32Array(src.length);
  for (let i = 0; i < src.length; i++) indices[i] = (src[i] as number) + vertexBase;
  const clusters = new ArrayBuffer(ranges.length * CLUSTER_WORDS * 4);
  const cf = new Float32Array(clusters);
  const cu = new Uint32Array(clusters);
  ranges.forEach(([start, end], c) => {
    let x0 = Infinity, y0 = Infinity, z0 = Infinity, x1 = -Infinity, y1 = -Infinity, z1 = -Infinity, ax = 0, ay = 0, az = 0;
    const normals: number[] = [];
    for (let t = start; t < end; t++) {
      const [a, b, d] = [src[t * 3] as number * 9, src[t * 3 + 1] as number * 9, src[t * 3 + 2] as number * 9];
      const P = (v: number, k: number): number => f32[v + k] as number;
      for (const v of [a, b, d]) {
        x0 = Math.min(x0, P(v, 0)); y0 = Math.min(y0, P(v, 1)); z0 = Math.min(z0, P(v, 2));
        x1 = Math.max(x1, P(v, 0)); y1 = Math.max(y1, P(v, 1)); z1 = Math.max(z1, P(v, 2));
      }
      const ux = P(b, 0) - P(a, 0), uy = P(b, 1) - P(a, 1), uz = P(b, 2) - P(a, 2);
      const vx = P(d, 0) - P(a, 0), vy = P(d, 1) - P(a, 1), vz = P(d, 2) - P(a, 2);
      const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
      const l = Math.hypot(nx, ny, nz);
      if (l < 1e-12) continue;
      normals.push(nx / l, ny / l, nz / l);
      ax += nx / l; ay += ny / l; az += nz / l;
    }
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, cz = (z0 + z1) / 2;
    let radius = 0;
    for (let i = start * 3; i < end * 3; i++) {
      const v = (src[i] as number) * 9;
      radius = Math.max(radius, Math.hypot((f32[v] as number) - cx, (f32[v + 1] as number) - cy, (f32[v + 2] as number) - cz));
    }
    const l = Math.hypot(ax, ay, az) || 1;
    ax /= l; ay /= l; az /= l;
    let narrow = 1;
    for (let i = 0; i < normals.length; i += 3) narrow = Math.min(narrow, ax * (normals[i] as number) + ay * (normals[i + 1] as number) + az * (normals[i + 2] as number));
    const o = c * CLUSTER_WORDS;
    cf.set([cx, cy, cz, radius, ax, ay, az, narrow > 0.1 ? Math.sqrt(1 - narrow * narrow) : 2, anchor.x, anchor.y, anchor.z, 0], o);
    cu.set([indexBase + start * 3, (end - start) * 3, bin(start), Math.min(65535, Math.round(near)) | (Math.min(65535, Math.round(far)) << 16)], o + 12);
  });
  return { vertices, indices, clusters, anchor: anchor.toArray(), near, far };
}

/** Placement of a prop, as docs/city/export-format.md defines it. */
export function instanceMatrix(it: { pos: Triple; yaw?: number; tilt?: [number, number]; scale?: number }): Matrix4 {
  const [pitch, roll] = it.tilt ?? [0, 0];
  const s = it.scale ?? 1;
  return new Matrix4().makeTranslation(...it.pos).multiply(new Matrix4().makeRotationY(it.yaw ?? 0)).multiply(new Matrix4().makeRotationZ(-roll)).multiply(new Matrix4().makeRotationX(pitch)).multiply(new Matrix4().makeScale(s, s, s));
}

/** A placed copy of a packed prop: moves positions, normals, culling bounds and the LOD anchor. */
export function place(p: Packed, m: Matrix4, rand: number | undefined, vertexShift: number, indexBase: number, part = 0): Packed {
  const e = m.elements;
  const scale = Math.hypot(e[0]!, e[1]!, e[2]!);
  const point = (x: number, y: number, z: number): [number, number, number] => [e[0]! * x + e[4]! * y + e[8]! * z + e[12]!, e[1]! * x + e[5]! * y + e[9]! * z + e[13]!, e[2]! * x + e[6]! * y + e[10]! * z + e[14]!];
  const direction = (x: number, y: number, z: number): [number, number, number] => [(e[0]! * x + e[4]! * y + e[8]! * z) / scale, (e[1]! * x + e[5]! * y + e[9]! * z) / scale, (e[2]! * x + e[6]! * y + e[10]! * z) / scale];
  const vertices = p.vertices.slice(0);
  const f32 = new Float32Array(vertices);
  const i16 = new Int16Array(vertices);
  const u8 = new Uint8Array(vertices);
  const u16 = new Uint16Array(vertices);
  for (let w = 0; w < f32.length; w += VERTEX_BYTES / 4) {
    f32.set(point(f32[w]!, f32[w + 1]!, f32[w + 2]!), w);
    const u = i16[w * 2 + 6]! / 32767;
    const v = i16[w * 2 + 7]! / 32767;
    const z = 1 - Math.abs(u) - Math.abs(v);
    const t = Math.max(-z, 0);
    const o = octahedral(...direction(u + (u >= 0 ? -t : t), v + (v >= 0 ? -t : t), z));
    i16[w * 2 + 6] = Math.round(o[0] * 32767);
    i16[w * 2 + 7] = Math.round(o[1] * 32767);
    u16[w * 2 + 17] = part;
    if (rand !== undefined) u8[w * 4 + 30] = Math.round(rand * 255);
  }
  const clusters = p.clusters.slice(0);
  const cf = new Float32Array(clusters);
  const cu = new Uint32Array(clusters);
  for (let o = 0; o < cf.length; o += CLUSTER_WORDS) {
    cf.set(point(cf[o]!, cf[o + 1]!, cf[o + 2]!), o);
    cf[o + 3]! *= scale;
    cf.set(direction(cf[o + 4]!, cf[o + 5]!, cf[o + 6]!), o + 4);
    cf.set([e[12]!, e[13]!, e[14]!], o + 8);
    cu[o + 12]! += indexBase;
  }
  return { vertices, indices: p.indices.map((i) => i + vertexShift), clusters, anchor: [e[12]!, e[13]!, e[14]!], near: p.near, far: p.far };
}
