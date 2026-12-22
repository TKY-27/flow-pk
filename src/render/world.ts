/**
 * The static city on the GPU: every chunk in one vertex and one index pool, split into clusters of 128 triangles.
 * A compute pass per view decides which clusters survive and packs their indices, so each view costs two indirect draws.
 */
import { Matrix4, Vector3 } from 'three/webgpu';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import type { Bound, Gpu } from './gpu';
import { CLUSTER_WORDS, instanceMatrix, pack, type Packed, place, type Triple, VERTEX_BYTES } from './pack';
import { fetchAsset } from '../core/fetch';
import cullCode from './wgsl/cull.wgsl?raw';

export { instanceMatrix, pack, type Packed, place, type Triple } from './pack';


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

const packRange = (near: number, far: number): number => (Math.min(65535, Math.round(near)) | (Math.min(65535, Math.round(far)) << 16)) >>> 0;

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
  private readonly views = new Map<string, { buffer: GPUBuffer; group: Bound; pyramid: GPUTextureView | null }>();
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
    // Fetch and decode everything at once, then pack in file order so buffers do not depend on network timing.
    const chunkMeshes = file.chunks.map((c) => Promise.all(c.lods.map((lod) => read(lod.file))));
    for (const [index, chunk] of file.chunks.entries()) {
      const anchor = new Vector3().fromArray(chunk.min).add(new Vector3().fromArray(chunk.max)).multiplyScalar(0.5);
      const move = new Matrix4().makeTranslation(...(chunk.offset ?? [0, 0, 0]));
      anchor.applyMatrix4(move);
      const meshes = await chunkMeshes[index]!;
      chunk.lods.forEach((lod, i) => {
        for (const { geometry, matrix } of meshes[i]!) {
          parts.push(pack(geometry, matrix.clone().premultiply(move), lightmapIds.indexOf(chunk.lightmap), 0, 0, anchor, i === 0 ? 0 : lod.distance, chunk.lods[i + 1]?.distance ?? 65535));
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
            parts.push(place(local, instanceMatrix(it), it.rand, 0, 0));
          }
          geometry.dispose();
        }
      }
    }
    this.clear();
    this.append(parts);
  }

  // Pools ------------------------------------------------------------------------------------------------------------

  private readonly used = { vertices: 0, indices: 0, clusters: 0, parts: 0 };
  private readonly bins = [0, 0, 0];
  /** What the cluster pool and the part table hold, kept here because distances change when finer levels arrive. */
  private mirror = new Uint32Array(0);
  private table = new Float32Array(0);
  /** First cluster of every part. */
  private starts: number[] = [];

  private clear(): void {
    for (const b of [this.vertices, this.indices, this.clusters, this.output, this.survivors, this.rejected]) b?.destroy();
    this.vertices = this.indices = this.clusters = this.output = this.survivors = this.rejected = null;
    Object.assign(this.used, { vertices: 0, indices: 0, clusters: 0, parts: 0 });
    this.bins.fill(0);
    this.starts = [];
    this.table = new Float32Array(65536 * 4);
    this.parts ??= this.gpu.buffer('LOD parts', this.table.byteLength, GPUBufferUsage.STORAGE);
  }

  /** Starts an empty city that `append` fills. */
  open(file: WorldFile): void {
    this.file = file;
    file.chunks = file.chunks.filter((c) => c.kind !== 'water');
    this.clear();
  }

  /** A buffer that can hold `bytes`, with the content of the old one. */
  private room(old: GPUBuffer | null, label: string, bytes: number, usage: GPUBufferUsageFlags, keep: number): GPUBuffer {
    if (old && old.size >= bytes) return old;
    const next = this.gpu.buffer(label, old ? Math.max(bytes, old.size * 1.4) : bytes, usage | GPUBufferUsage.COPY_SRC);
    if (old && keep > 0) {
      const encoder = this.gpu.device.createCommandEncoder({ label: `grow ${label}` });
      encoder.copyBufferToBuffer(old, 0, next, 0, keep);
      this.gpu.device.queue.submit([encoder.finish()]);
    }
    old?.destroy();
    for (const v of this.views.values()) v.pyramid = null; // their bind groups hold the old one
    return next;
  }

  /** Adds packed levels, each numbered from zero, to the pools. Returns the number of the first part. */
  append(parts: readonly Packed[]): number {
    const { used, bins, gpu } = this;
    const { queue } = gpu.device;
    const first = used.parts;
    if (first + parts.length > 65536) throw new Error('More than 65,536 chunk and prop levels; the vertex format holds 16 bits');
    const sum = (f: (p: Packed) => number): number => parts.reduce((n, p) => n + f(p), 0);
    const [v, i, c] = [sum((p) => p.vertices.byteLength), sum((p) => p.indices.length), sum((p) => p.clusters.byteLength / (CLUSTER_WORDS * 4))];
    this.vertices = this.room(this.vertices, 'world vertices', used.vertices * VERTEX_BYTES + v, GPUBufferUsage.VERTEX, used.vertices * VERTEX_BYTES);
    this.indices = this.room(this.indices, 'world indices', (used.indices + i) * 4, GPUBufferUsage.STORAGE, used.indices * 4);
    this.clusters = this.room(this.clusters, 'world clusters', (used.clusters + c) * CLUSTER_WORDS * 4, GPUBufferUsage.STORAGE, used.clusters * CLUSTER_WORDS * 4);
    if (this.mirror.length < (used.clusters + c) * CLUSTER_WORDS) {
      const more = new Uint32Array(Math.ceil((used.clusters + c) * CLUSTER_WORDS * 1.4));
      more.set(this.mirror);
      this.mirror = more;
    }
    const ranges = new Uint32Array(this.table.buffer);
    for (const p of parts) {
      const u16 = new Uint16Array(p.vertices);
      for (let w = 17; w < u16.length; w += VERTEX_BYTES / 2) u16[w] = used.parts;
      for (let k = 0; k < p.indices.length; k++) p.indices[k]! += used.vertices;
      const u = new Uint32Array(p.clusters);
      for (let o = 0; o < u.length; o += CLUSTER_WORDS) {
        u[o + 12]! += used.indices;
        bins[u[o + 14]!]! += u[o + 13]!;
      }
      queue.writeBuffer(this.vertices, used.vertices * VERTEX_BYTES, p.vertices);
      queue.writeBuffer(this.indices, used.indices * 4, p.indices.buffer as ArrayBuffer, p.indices.byteOffset, p.indices.byteLength);
      queue.writeBuffer(this.clusters, used.clusters * CLUSTER_WORDS * 4, p.clusters);
      this.mirror.set(u, used.clusters * CLUSTER_WORDS);
      this.table.set(p.anchor, used.parts * 4);
      ranges[used.parts * 4 + 3] = packRange(p.near, p.far);
      this.starts.push(used.clusters);
      used.vertices += p.vertices.byteLength / VERTEX_BYTES;
      used.indices += p.indices.length;
      used.clusters += u.length / CLUSTER_WORDS;
      used.parts++;
    }
    if (parts.length > 0) queue.writeBuffer(this.parts!, first * 16, this.table, first * 4, parts.length * 4);
    this.clusterCount = used.clusters;
    this.triangles = used.indices / 3;
    this.hasClearGlass = bins[2]! > 0;
    // Clusters between two LODs go to a fourth bin. It can hold half of the opaque world, far more than ever dissolves at once.
    this.binStart = [0, bins[0]!, bins[0]! + bins[1]!, used.indices];
    this.output = this.room(this.output, 'visible indices', (used.indices + bins[0]! / 2) * 4, GPUBufferUsage.STORAGE | GPUBufferUsage.INDEX, 0);
    this.survivors = this.room(this.survivors, 'visible clusters', used.clusters * 8, GPUBufferUsage.STORAGE, 0);
    this.rejected = this.room(this.rejected, 'hidden clusters', used.clusters * 4, GPUBufferUsage.STORAGE, 0);
    return first;
  }

  /** Changes the distances between which `count` parts from `first` on are drawn. */
  setRange(first: number, count: number, near: number, far: number): void {
    const range = packRange(near, far);
    const from = this.starts[first]!;
    const to = this.starts[first + count] ?? this.used.clusters;
    for (let c = from; c < to; c++) this.mirror[c * CLUSTER_WORDS + 15] = range;
    const ranges = new Uint32Array(this.table.buffer);
    for (let p = first; p < first + count; p++) ranges[p * 4 + 3] = range;
    const { queue } = this.gpu.device;
    queue.writeBuffer(this.clusters!, from * CLUSTER_WORDS * 4, this.mirror, from * CLUSTER_WORDS, (to - from) * CLUSTER_WORDS);
    queue.writeBuffer(this.parts!, first * 16, this.table, first * 4, count * 4);
  }

  /** Bytes the pools take on the GPU. */
  get bytes(): number {
    return [this.vertices, this.indices, this.clusters, this.output, this.survivors, this.rejected].reduce((n, b) => n + (b?.size ?? 0), 0);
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
