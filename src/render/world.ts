/**
 * The static city on the GPU: every chunk in one vertex and one index pool, split into clusters of 128 triangles.
 * A compute pass per view decides which clusters survive and packs their indices, so each view costs two indirect draws.
 */
import { Matrix4, Vector3 } from 'three/webgpu';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import type { Bound, Gpu } from './gpu';
import { fetchAsset } from './textures';
import cullCode from './wgsl/cull.wgsl?raw';

export type Triple = [number, number, number];

/** `pos` is the centre; `size` in metres defaults to the decal's own. */
export interface PlacedDecal {
  name: string;
  pos: Triple;
  normal: Triple;
  up: Triple;
  size?: [number, number];
  opacity?: number;
  flip?: boolean;
}

export interface WorldFile {
  version: number;
  chunks: { id: string; kind?: string; lightmap: string; lods: { file: string; distance: number }[]; min: Triple; max: Triple; offset?: Triple }[];
  lightmaps: Record<string, { size: number }>;
  /** Meshes placed many times by `instances`. Lit by the probe volume. */
  props?: Record<string, { lods: { file: string; distance: number }[]; cards?: PlacedDecal[] }>;
  instances?: { prop: string; pos: Triple; yaw?: number; tilt?: [number, number]; scale?: number; rand?: number }[];
  probeVolumes: { id: string; min: Triple; max: Triple; spacing: number }[];
  reflectionProbes: { id: string; pos: Triple; min: Triple; max: Triple }[];
  /** Stains and repairs from build/textures/decals, laid 2.5 mm over a flat surface. */
  decals?: PlacedDecal[];
  /** The same for build/textures/signs. */
  signs?: PlacedDecal[];
  /** Leaf cards from build/textures/foliage. `pos` is where the stem starts, `up` the way it grows. Props carry their own list in prop space. */
  cards?: PlacedDecal[];
  /** Boxes a player can stand in, floor at min y. Used for random review viewpoints. */
  reviewArea?: { min: Triple; max: Triple }[];
}

export interface LightFile {
  lightmaps: Record<string, { scaleSize: number }>;
  probeVolumes: Record<string, { dims: Triple }>;
  reflectionProbes: Record<string, { size: number }>;
}

const VERTEX_BYTES = 36;
const CLUSTER_TRIANGLES = 128;
const CLUSTER_WORDS = 16;
const GLASS_FACADE = 28;
const GLASS_CLEAR = 29;
const DRAW_BYTES = 80;
const VIEW_BYTES = 240;

export const worldVertexLayout: GPUVertexBufferLayout = {
  arrayStride: VERTEX_BYTES,
  attributes: [
    { shaderLocation: 0, offset: 0, format: 'float32x3' },
    { shaderLocation: 1, offset: 12, format: 'snorm16x2' },
    { shaderLocation: 2, offset: 16, format: 'float32x2' },
    { shaderLocation: 3, offset: 24, format: 'unorm16x2' },
    { shaderLocation: 4, offset: 28, format: 'unorm8x4' },
    { shaderLocation: 5, offset: 32, format: 'uint8x4' },
  ],
};

export interface CullView {
  planes: Float32Array;
  /** Perspective eye, or the direction towards the light for a parallel view. */
  eye: Vector3;
  perspective: boolean;
  lodEye: Vector3;
  pixelsPerTangent: number;
  /** Multiplies distances for LOD choice: below 1 for a long lens, which enlarges what is far away. */
  lodScale: number;
  /** Set when a depth pyramid may be used; the view-projection the pyramid was drawn with. */
  pyramid?: { viewProj: Matrix4; width: number; height: number; mips: number };
}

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

export class World {
  file: WorldFile | null = null;
  vertices: GPUBuffer | null = null;
  /** LOD anchor and range of every chunk and prop level, for the dissolve. */
  parts: GPUBuffer | null = null;
  triangles = 0;
  clusterCount = 0;
  hasClearGlass = false;
  /** Statistics of the last main view, read back a few frames late. */
  drawn = { triangles: 0, clusters: 0 };

  private indices: GPUBuffer | null = null;
  private clusters: GPUBuffer | null = null;
  private output: GPUBuffer | null = null;
  private survivors: GPUBuffer | null = null;
  private rejected: GPUBuffer | null = null;
  /** Where each bin starts in the output buffer. */
  private binStart = [0, 0, 0, 0];
  /** For measurements only: cull whole 64 m chunks instead of clusters. */
  chunkCulling = false;
  private readonly draws: GPUBuffer;
  private readonly counters: GPUBuffer;
  private readonly sizes: GPUBuffer;
  private readonly sizesGroup: Bound;
  private readonly stats: GPUBuffer;
  private statsBusy = false;
  private readonly module: GPUShaderModule;
  private pipelines: Record<'reset' | 'resetLate' | 'cull' | 'cullLate' | 'finish' | 'copy', GPUComputePipeline> | null = null;
  private readonly views = new Map<string, { buffer: GPUBuffer; group: Bound; pyramid: GPUTextureView }>();
  private readonly noPyramid: GPUTextureView;

  constructor(private readonly gpu: Gpu) {
    this.module = gpu.shader('cull', cullCode);
    this.draws = gpu.buffer('draws', DRAW_BYTES, GPUBufferUsage.STORAGE | GPUBufferUsage.INDIRECT | GPUBufferUsage.COPY_SRC);
    this.counters = gpu.buffer('cull counters', 16, GPUBufferUsage.STORAGE);
    this.sizes = gpu.buffer('dispatch sizes', 32, GPUBufferUsage.STORAGE | GPUBufferUsage.INDIRECT);
    this.sizesGroup = gpu.bind('dispatch sizes', [{ write: this.sizes }]);
    this.stats = gpu.device.createBuffer({ size: DRAW_BYTES, usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ });
    this.noPyramid = gpu.target('no pyramid', 1, 1, 'r32float').createView();
  }

  async load(base: string, file: WorldFile, onProgress?: (done: number, total: number) => void): Promise<void> {
    this.file = file;
    file.chunks = file.chunks.filter((c) => c.kind !== 'water'); // the lighting pass draws the sea
    const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
    const lightmapIds = Object.keys(file.lightmaps);
    const parts: Packed[] = [];
    let vertexBase = 0;
    let indexBase = 0;
    let done = 0;
    const total = file.chunks.reduce((s, c) => s + c.lods.length, 0) + [...new Set(file.instances?.map((i) => i.prop))].reduce((s, p) => s + (file.props?.[p]?.lods.length ?? 0), 0);
    const read = async (name: string): Promise<{ geometry: import('three').BufferGeometry; matrix: Matrix4 }[]> => {
      const response = await fetchAsset(`${base}/${name}`);
      const gltf = await loader.parseAsync(await response.arrayBuffer(), '');
      gltf.scene.updateMatrixWorld(true);
      const meshes: { geometry: import('three').BufferGeometry; matrix: Matrix4 }[] = [];
      gltf.scene.traverse((o) => {
        if ('isMesh' in o) meshes.push({ geometry: (o as import('three').Mesh).geometry, matrix: o.matrixWorld });
      });
      onProgress?.(++done, total);
      return meshes;
    };
    const push = (p: Packed): void => {
      if (parts.length > 65535) throw new Error('More than 65,536 chunk and prop levels; the vertex format holds 16 bits');
      parts.push(p);
      vertexBase += p.vertices.byteLength / VERTEX_BYTES;
      indexBase += p.indices.length;
    };
    // Fetch and decode everything at once, then pack in file order so buffers do not depend on network timing.
    const chunkMeshes = file.chunks.map((c) => Promise.all(c.lods.map((lod) => read(lod.file))));
    for (const [index, chunk] of file.chunks.entries()) {
      const anchor = new Vector3().fromArray(chunk.min).add(new Vector3().fromArray(chunk.max)).multiplyScalar(0.5);
      const move = new Matrix4().makeTranslation(...(chunk.offset ?? [0, 0, 0]));
      anchor.applyMatrix4(move);
      const meshes = await chunkMeshes[index]!;
      chunk.lods.forEach((lod, i) => {
        for (const { geometry, matrix } of meshes[i]!) {
          push(pack(geometry, matrix.clone().premultiply(move), lightmapIds.indexOf(chunk.lightmap), vertexBase, indexBase, anchor, i === 0 ? 0 : lod.distance, chunk.lods[i + 1]?.distance ?? 65535, parts.length));
          geometry.dispose();
        }
      });
    }
    const placed = Map.groupBy(file.instances ?? [], (i) => i.prop);
    const propMeshes = [...placed].map(([name, instances]) => {
      const lods = file.props?.[name]?.lods;
      if (!lods) throw new Error(`world.json places unknown prop "${name}"`);
      return { instances, lods, meshes: Promise.all(lods.map((lod) => read(lod.file))) };
    });
    for (const { instances, lods, meshes } of propMeshes) {
      for (const [i, lod] of lods.entries()) {
        for (const { geometry, matrix } of (await meshes)[i]!) {
          const local = pack(geometry, matrix, 0, 0, 0, new Vector3(), i === 0 ? 0 : lod.distance, lods[i + 1]?.distance ?? 65535);
          for (const it of instances) {
            push(place(local, instanceMatrix(it), it.rand, vertexBase, indexBase, parts.length));
          }
          geometry.dispose();
        }
      }
    }
    const join = (label: string, buffers: (ArrayBuffer | Uint32Array)[], usage: GPUBufferUsageFlags): GPUBuffer => {
      const size = buffers.reduce((s, b) => s + b.byteLength, 0);
      const out = this.gpu.buffer(label, size, usage);
      let offset = 0;
      for (const b of buffers) {
        this.gpu.device.queue.writeBuffer(out, offset, b instanceof Uint32Array ? (b.buffer as ArrayBuffer) : b, 0, b.byteLength);
        offset += b.byteLength;
      }
      return out;
    };
    for (const b of [this.vertices, this.indices, this.clusters, this.output, this.survivors, this.rejected]) b?.destroy();
    this.vertices = join('world vertices', parts.map((p) => p.vertices), GPUBufferUsage.VERTEX);
    this.indices = join('world indices', parts.map((p) => p.indices), GPUBufferUsage.STORAGE);
    this.clusters = join('world clusters', parts.map((p) => p.clusters), GPUBufferUsage.STORAGE);
    this.clusterCount = parts.reduce((s, p) => s + p.clusters.byteLength, 0) / (CLUSTER_WORDS * 4);
    this.triangles = indexBase / 3;
    const sizes = [0, 0, 0];
    for (const p of parts) {
      const u = new Uint32Array(p.clusters);
      for (let i = 0; i < u.length; i += CLUSTER_WORDS) sizes[u[i + 14] as number]! += u[i + 13] as number;
    }
    this.hasClearGlass = sizes[2]! > 0;
    // Clusters between two LODs go to a fourth bin. It can hold half of the opaque world, far more than ever dissolves at once.
    this.binStart = [0, sizes[0]!, sizes[0]! + sizes[1]!, indexBase];
    const table = new Float32Array(parts.length * 4);
    parts.forEach((p, i) => {
      table.set(p.anchor, i * 4);
      new Uint32Array(table.buffer)[i * 4 + 3] = Math.min(65535, Math.round(p.near)) | (Math.min(65535, Math.round(p.far)) << 16);
    });
    this.parts?.destroy();
    this.parts = this.gpu.upload('LOD parts', table, GPUBufferUsage.STORAGE);
    this.output = this.gpu.buffer('visible indices', (indexBase + sizes[0]! / 2) * 4, GPUBufferUsage.STORAGE | GPUBufferUsage.INDEX);
    this.survivors = this.gpu.buffer('visible clusters', this.clusterCount * 8, GPUBufferUsage.STORAGE);
    this.rejected = this.gpu.buffer('hidden clusters', this.clusterCount * 4, GPUBufferUsage.STORAGE);
    this.views.clear();
  }

  private view(name: string, pyramid: GPUTextureView): { buffer: GPUBuffer; group: Bound } {
    const known = this.views.get(name);
    if (known && known.pyramid === pyramid) return known;
    const buffer = known?.buffer ?? this.gpu.buffer(`cull view ${name}`, VIEW_BYTES, GPUBufferUsage.UNIFORM);
    const group = this.gpu.bind('cull', [
      { uniform: buffer },
      { read: this.clusters as GPUBuffer },
      { read: this.indices as GPUBuffer },
      { write: this.output as GPUBuffer },
      { write: this.draws },
      { write: this.survivors as GPUBuffer },
      { write: this.counters },
      { write: this.rejected as GPUBuffer },
      { tex: pyramid, type: 'unfilterable-float' },
    ]);
    const made = { buffer, group, pyramid };
    this.views.set(name, made);
    this.pipelines ??= {
      reset: this.gpu.compute('cull reset', this.module, 'reset', [group, this.sizesGroup]),
      resetLate: this.gpu.compute('cull reset late', this.module, 'resetLate', [group, this.sizesGroup]),
      cull: this.gpu.compute('cull', this.module, 'cull', [group]),
      cullLate: this.gpu.compute('cull late', this.module, 'cullLate', [group]),
      finish: this.gpu.compute('cull finish', this.module, 'finish', [group, this.sizesGroup]),
      copy: this.gpu.compute('cull copy', this.module, 'copy', [group]),
    };
    return made;
  }

  /** Fills the visible index buffer for one view. Must be followed by its draw before the next cull. */
  cull(encoder: GPUCommandEncoder, name: string, v: CullView, pyramid?: GPUTextureView, late = false): void {
    if (!this.clusters) return;
    const { buffer, group } = this.view(name, pyramid ?? this.noPyramid);
    const data = new Float32Array(VIEW_BYTES / 4);
    const useful = v.pyramid && pyramid;
    if (useful) data.set(v.pyramid!.viewProj.elements, 0);
    data.set(v.planes, 16);
    data.set([v.eye.x, v.eye.y, v.eye.z, v.perspective ? 1 : 0], 40);
    data.set(useful ? [v.pyramid!.width, v.pyramid!.height, v.pyramid!.mips - 1, 1] : [1, 1, 0, this.chunkCulling ? 2 : 0], 44);
    data.set([v.lodEye.x, v.lodEye.y, v.lodEye.z, v.pixelsPerTangent], 48);
    new Uint32Array(data.buffer).set([...this.binStart, this.clusterCount], 52);
    data[57] = v.lodScale;
    this.gpu.device.queue.writeBuffer(buffer, 0, data);
    const p = this.pipelines!;
    this.gpu.computePass(encoder, `cull ${name}`, (pass) => {
      pass.setBindGroup(0, group.group);
      pass.setBindGroup(1, this.sizesGroup.group);
      pass.setPipeline(late ? p.resetLate : p.reset);
      pass.dispatchWorkgroups(1);
      pass.setPipeline(late ? p.cullLate : p.cull);
      if (late) pass.dispatchWorkgroupsIndirect(this.sizes, 16);
      else pass.dispatchWorkgroups(Math.min(1024, Math.ceil(this.clusterCount / 64)), Math.ceil(this.clusterCount / 65536));
      pass.setPipeline(p.finish);
      pass.dispatchWorkgroups(1);
      pass.setPipeline(p.copy);
      pass.dispatchWorkgroupsIndirect(this.sizes, 0);
    });
  }

  /** Draws the opaque clusters (0), coated glass (1), clear glass (2) or dissolving opaque clusters (3) of the last culled view. */
  draw(pass: GPURenderPassEncoder, bin: 0 | 1 | 2 | 3): void {
    if (!this.vertices || !this.output) return;
    pass.setVertexBuffer(0, this.vertices);
    pass.setIndexBuffer(this.output, 'uint32');
    pass.drawIndexedIndirect(this.draws, bin * 20);
  }

  /** Copies the draw arguments of the current view so `drawn` can report them. */
  readStats(encoder: GPUCommandEncoder): () => void {
    if (this.statsBusy) return () => {};
    encoder.copyBufferToBuffer(this.draws, 0, this.stats, 0, DRAW_BYTES);
    this.statsBusy = true;
    return () => {
      void this.stats.mapAsync(GPUMapMode.READ).then(() => {
        const u = new Uint32Array(this.stats.getMappedRange());
        this.drawn.triangles = ((u[0] as number) + (u[5] as number) + (u[10] as number) + (u[15] as number)) / 3;
        this.stats.unmap();
        this.statsBusy = false;
      }, () => {});
    };
  }
}

/** Six inward planes from a view-projection matrix. A reversed infinite projection has no far plane, so that one always passes. */
export function frustumPlanes(m: Matrix4): Float32Array {
  const e = m.elements;
  const row = (i: number): number[] => [e[i] as number, e[i + 4] as number, e[i + 8] as number, e[i + 12] as number];
  const [x, y, z, w] = [row(0), row(1), row(2), row(3)] as [number[], number[], number[], number[]];
  const planes = [x.map((v, i) => w[i]! + v), x.map((v, i) => w[i]! - v), y.map((v, i) => w[i]! + v), y.map((v, i) => w[i]! - v), w.map((v, i) => v - z[i]!), [...z]];
  const out = new Float32Array(24);
  planes.forEach((p, i) => {
    const l = Math.hypot(p[0]!, p[1]!, p[2]!);
    out.set(l > 1e-9 ? p.map((v) => v / l) : [0, 0, 0, 1], i * 4);
  });
  return out;
}
