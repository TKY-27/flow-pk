/** Turns chunk and prop meshes into the pools' format. No GPU and no page, so that a worker can do it. */
import { Matrix4, type Mesh, Quaternion, Vector3 } from 'three';
import type { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

export type Triple = [number, number, number];

export const VERTEX_WORDS = 6;
const CLUSTER_TRIANGLES = 128;
export const CLUSTER_WORDS = 8;
const GLASS_FACADE = 28;
const GLASS_CLEAR = 29;
/** Swings in the vertex shader, by at most this many metres. */
const SHEET_CLOTH = 44;
const SWING = 0.07;

/** One level of a chunk or prop, ready for the pools. */
export interface Packed {
  vertices: Uint32Array<ArrayBuffer>;
  /** Vertex number in the low 23 bits, first corner of the cluster that uses the same vertex above them. */
  indices: Uint32Array<ArrayBuffer>;
  clusters: ArrayBuffer;
  anchor: Triple;
  /** Of everything, around the anchor. */
  radius: number;
  /** Positions are `origin` + whole numbers x `step`; the same for texture coordinates. */
  origin: Triple;
  step: number;
  uvOrigin: [number, number];
  uvStep: number;
  /** Holds panes that are drawn after the light. */
  clear: boolean;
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

/** The finest power-of-two step that covers `extent` with `bits`, at most 2^-limit. Coordinates the exporter snapped to a coarser one stay exact. */
function stepFor(extent: number, bits: number, limit: number): number {
  let k = limit;
  while (extent * 2 ** k > 2 ** bits - 1) k--;
  return 2 ** -k;
}

/** Turns one contract primitive into pool format, see `geometry.wgsl`. LOD distances are measured from `anchor`. */
export function pack(geometry: import('three').BufferGeometry, matrix: Matrix4, anchor: Triple): Packed {
  geometry.applyMatrix4(matrix);
  const attribute = (name: string) => {
    const a = geometry.getAttribute(name);
    if (!a) throw new Error(`Chunk mesh lacks ${name}; see the static world contract in docs/ARCHITECTURE.md`);
    return a;
  };
  const [p, n, uv, uv1, mat, color] = ['position', 'normal', 'uv', 'uv1', '_mat', 'color'].map(attribute) as [
    ReturnType<typeof attribute>, ReturnType<typeof attribute>, ReturnType<typeof attribute>, ReturnType<typeof attribute>, ReturnType<typeof attribute>, ReturnType<typeof attribute>];
  const count = p.count;
  if (count > 2 ** 23) throw new Error('A mesh level holds more than 8 million vertices');
  const lo = [Infinity, Infinity, Infinity, Infinity, Infinity];
  const hi = lo.map(() => -Infinity);
  const P = new Float64Array(count * 5); // x, y, z, u, v
  for (let i = 0; i < count; i++) {
    P.set([p.getX(i), p.getY(i), p.getZ(i), uv.getX(i), uv.getY(i)], i * 5);
    for (let k = 0; k < 5; k++) {
      lo[k] = Math.min(lo[k]!, P[i * 5 + k]!);
      hi[k] = Math.max(hi[k]!, P[i * 5 + k]!);
    }
  }
  const step = stepFor(Math.max(hi[0]! - lo[0]!, hi[1]! - lo[1]!, hi[2]! - lo[2]!), 21, 13);
  const uvStep = stepFor(Math.max(hi[3]! - lo[3]!, hi[4]! - lo[4]!), 16, 12);
  const origin = lo.map((v, k) => Math.floor(v / (k < 3 ? step : uvStep)) * (k < 3 ? step : uvStep));
  const vertices = new Uint32Array(count * VERTEX_WORDS);
  let radius = 0;
  for (let i = 0; i < count; i++) {
    const q = (k: number): number => Math.round((P[i * 5 + k]! - origin[k]!) / (k < 3 ? step : uvStep));
    const [x, y, z] = [q(0), q(1), q(2)];
    const o = octahedral(n.getX(i), n.getY(i), n.getZ(i)).map((v) => Math.round((v * 0.5 + 0.5) * 4095)) as [number, number];
    const byte = (v: number): number => Math.round(v * 255);
    vertices.set([
      x | (y << 21),
      (y >>> 11) | (z << 10),
      o[0] | (o[1] << 12) | (mat.getX(i) << 24),
      q(3) | (q(4) << 16),
      Math.round(uv1.getX(i) * 65535) | (Math.round(uv1.getY(i) * 65535) << 16),
      byte(color.getX(i)) | (byte(color.getY(i)) << 8) | (byte(color.getZ(i)) << 16) | (byte(color.getW(i)) << 24),
    ], i * VERTEX_WORDS);
    radius = Math.max(radius, Math.hypot(P[i * 5]! - anchor[0], P[i * 5 + 1]! - anchor[1], P[i * 5 + 2]! - anchor[2]));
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
  const clusters = new ArrayBuffer(ranges.length * CLUSTER_WORDS * 4);
  const cf = new Float32Array(clusters);
  const cu = new Uint32Array(clusters);
  let clear = false;
  const corner = new Map<number, number>();
  ranges.forEach(([start, end], c) => {
    let x0 = Infinity, y0 = Infinity, z0 = Infinity, x1 = -Infinity, y1 = -Infinity, z1 = -Infinity, ax = 0, ay = 0, az = 0;
    const normals: number[] = [];
    corner.clear();
    const X = (v: number, k: number): number => P[v * 5 + k] as number;
    for (let t = start; t < end; t++) {
      const [a, b, d] = [src[t * 3] as number, src[t * 3 + 1] as number, src[t * 3 + 2] as number];
      [a, b, d].forEach((v, k) => {
        x0 = Math.min(x0, X(v, 0)); y0 = Math.min(y0, X(v, 1)); z0 = Math.min(z0, X(v, 2));
        x1 = Math.max(x1, X(v, 0)); y1 = Math.max(y1, X(v, 1)); z1 = Math.max(z1, X(v, 2));
        const own = (t - start) * 3 + k;
        if (!corner.has(v)) corner.set(v, own);
        indices[t * 3 + k] = ((corner.get(v)! << 23) | v) >>> 0;
      });
      const ux = X(b, 0) - X(a, 0), uy = X(b, 1) - X(a, 1), uz = X(b, 2) - X(a, 2);
      const vx = X(d, 0) - X(a, 0), vy = X(d, 1) - X(a, 1), vz = X(d, 2) - X(a, 2);
      const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
      const l = Math.hypot(nx, ny, nz);
      if (l < 1e-12) continue;
      normals.push(nx / l, ny / l, nz / l);
      ax += nx / l; ay += ny / l; az += nz / l;
    }
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, cz = (z0 + z1) / 2;
    let r = 0;
    for (let i = start * 3; i < end * 3; i++) {
      const v = src[i] as number;
      r = Math.max(r, Math.hypot(X(v, 0) - cx, X(v, 1) - cy, X(v, 2) - cz));
    }
    const l = Math.hypot(ax, ay, az) || 1;
    ax /= l; ay /= l; az /= l;
    let narrow = 1;
    for (let i = 0; i < normals.length; i += 3) narrow = Math.min(narrow, ax * (normals[i] as number) + ay * (normals[i + 1] as number) + az * (normals[i + 2] as number));
    const o = c * CLUSTER_WORDS;
    const [ox, oy] = octahedral(ax, ay, az).map((v) => Math.round(v * 32767) & 0xffff) as [number, number];
    // The slack covers the rounding of positions and of the axis.
    cf.set([cx, cy, cz, r + step + (mat.getX(src[start * 3] as number) === SHEET_CLOTH ? SWING : 0)], o);
    cu[o + 4] = (ox | (oy << 16)) >>> 0;
    cf[o + 5] = narrow > 0.1 ? Math.sqrt(1 - narrow * narrow) + 3e-4 : 2;
    cu[o + 6] = start * 3;
    cu[o + 7] = end - start | (bin(start) << 8);
    clear ||= bin(start) === 2;
  });
  return { vertices, indices, clusters, anchor, radius: radius + step, origin: origin.slice(0, 3) as Triple, step, uvOrigin: origin.slice(3) as [number, number], uvStep, clear };
}

interface Placement {
  pos: Triple;
  yaw?: number;
  tilt?: [number, number];
  scale?: number;
}
const [X, Y, Z] = [new Vector3(1, 0, 0), new Vector3(0, 1, 0), new Vector3(0, 0, 1)];

/** Ry(yaw) Rz(-roll) Rx(pitch), as docs/city/export-format.md defines it. */
export function instanceTurn({ yaw = 0, tilt: [pitch, roll] = [0, 0] }: Pick<Placement, 'yaw' | 'tilt'>): Quaternion {
  return new Quaternion().setFromAxisAngle(Y, yaw).multiply(new Quaternion().setFromAxisAngle(Z, -roll)).multiply(new Quaternion().setFromAxisAngle(X, pitch));
}

export function instanceMatrix(it: Placement): Matrix4 {
  return new Matrix4().compose(new Vector3(...it.pos), instanceTurn(it), new Vector3().setScalar(it.scale ?? 1));
}

/** Decodes and packs one file of the contract: one node, one mesh, one primitive. */
export async function packFile(loader: GLTFLoader, data: ArrayBuffer, anchor: Triple): Promise<Packed> {
  const gltf = await loader.parseAsync(data, '');
  gltf.scene.updateMatrixWorld(true);
  const meshes: Mesh[] = [];
  gltf.scene.traverse((o) => {
    if ('isMesh' in o) meshes.push(o as Mesh);
  });
  if (meshes.length !== 1) throw new Error(`A chunk or prop file must hold one primitive, this one has ${meshes.length}`);
  return pack(meshes[0]!.geometry, meshes[0]!.matrixWorld, anchor);
}
