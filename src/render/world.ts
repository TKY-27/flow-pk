/**
 * The static city on the GPU. Every level of every chunk and prop is stored once, in pools, split into clusters of 128 triangles.
 * A table of instances says where they stand: one per chunk, one per copy of a prop. Compute passes per view decide which levels
 * and clusters are visible and write one index buffer, so a view costs five indirect draws, whatever the city holds.
 */
import type { Matrix4, Vector3 } from 'three/webgpu';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import type { Bound, Gpu } from './gpu';
import { FreeList } from './free-list';
import { CLUSTER_WORDS, instanceTurn, packFile, type Packed, type Triple, VERTEX_WORDS } from './pack';
import { fetchAsset } from '../core/fetch';
import cullCode from './wgsl/cull.wgsl?raw';

export { instanceMatrix, pack, type Packed, type Triple } from './pack';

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

/** `rand` and `tint` (a factor on the base colour, up to 2) tell copies apart. */
export interface PlacedProp {
  prop: string;
  chunk?: string;
  pos: Triple;
  yaw?: number;
  tilt?: [number, number];
  scale?: number;
  rand?: number;
  tint?: Triple;
}

export interface WorldFile {
  version: number;
  chunks: { id: string; kind?: string; lightmap: string; lightmapRect?: [number, number, number, number]; lods: { file: string; distance: number }[]; min: Triple; max: Triple; offset?: Triple }[];
  lightmaps: Record<string, { size: number }>;
  /** Meshes placed many times by `instances`. Lit by the probe volume. */
  props?: Record<string, { lods: { file: string; distance: number }[]; cards?: PlacedDecal[] }>;
  instances?: PlacedProp[];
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

const STATE_BYTES = 5 * 20 + 5 * 4;
const VIEW_BYTES = 240;
const PART_WORDS = 16;
const INSTANCE_WORDS = 24;
/** Room for one view: clusters to test, clusters and triangles to draw. What does not fit is left out and reported. */
const PAIRS = 262144;
const MOST_TRIANGLES = 5e6;
/** A prop is no longer drawn at this many times its radius, when it is about two pixels wide at High. */
const PROP_REACH = 500;
const CHUNK_REACH = 1e9;

export interface Model {
  prop: boolean;
  /** Index of its finest level in the table of parts; the others follow. */
  first: number;
  levels: { file: string; distance: number }[];
  held: (Held | null)[];
}
/** Where a level lies in the pools. */
interface Held {
  vertices: [at: number, size: number];
  indices: [at: number, size: number];
  clusters: [at: number, size: number];
  radius: number;
  clear: boolean;
}

/** Distances between which each level that is loaded is drawn, so that together they cover everything up to `reach` once. */
export function ranges(levels: readonly { distance: number }[], held: readonly unknown[], reach: number): ([number, number] | null)[] {
  const here = levels.map((_, i) => i).filter((i) => held[i]);
  return levels.map((level, i) => {
    const at = here.indexOf(i);
    if (at < 0) return null;
    return [at === 0 ? 0 : level.distance, here[at + 1] === undefined ? Math.max(reach, level.distance) : levels[here[at + 1]!]!.distance];
  });
}

export interface CullView {
  planes: Float32Array;
  /** Perspective eye, or the direction towards the light for a parallel view. */
  eye: Vector3;
  perspective: boolean;
  lodEye: Vector3;
  pixelsPerTangent: number;
  /** Multiplies distances for LOD choice: below 1 for a long lens, which enlarges what is far away. */
  lodScale: number;
  /** Chooses levels as if everything were this far away. */
  lodDistance?: number;
  /** Parallel views leave out chunks and props smaller than this. */
  minRadius?: number;
  /** Set when a depth pyramid may be used; the view-projection the pyramid was drawn with. */
  pyramid?: { viewProj: Matrix4; width: number; height: number; mips: number };
}

type Pool = 'vertices' | 'indices' | 'clusters';
const POOL_BYTES: Record<Pool, number> = { vertices: VERTEX_WORDS * 4, indices: 4, clusters: CLUSTER_WORDS * 4 };

export class World {
  file: WorldFile | null = null;
  /** Chunks in the order of the file, then props in the order of `props`. */
  models: Model[] = [];
  /** Statistics of the last main view, read back a few frames late. `lost` counts what found no room. */
  drawn = { triangles: 0, clusters: 0, lost: 0 };
  readonly geometryLayout: GPUBindGroupLayout;

  private readonly pools: Record<Pool, { buffer: GPUBuffer; list: FreeList }>;
  private instances: GPUBuffer;
  private parts: GPUBuffer;
  private table = new Float32Array(0);
  private instanceCount = 0;
  private instanceData = new Float32Array(0);
  /** Numbers of the copies that stand on a chunk, in the order of the file. */
  private standing = new Map<string, number[]>();
  private readonly output: GPUBuffer;
  private readonly visible: GPUBuffer;
  private readonly pairs: GPUBuffer;
  private readonly state: GPUBuffer;
  private readonly sizes: GPUBuffer;
  private readonly sizesGroup: Bound;
  private readonly stats: GPUBuffer;
  private statsBusy = false;
  private readonly module: GPUShaderModule;
  private pipelines: Record<'reset' | 'place' | 'placed' | 'cull' | 'finish' | 'copy' | 'resetLate' | 'cullLate', GPUComputePipeline> | null = null;
  private readonly views = new Map<string, { buffer: GPUBuffer; group: Bound; pyramid: GPUTextureView }>();
  private geometry: GPUBindGroup | null = null;
  private readonly noPyramid: GPUTextureView;

  constructor(private readonly gpu: Gpu) {
    this.module = gpu.shader('cull', cullCode);
    const pool = (name: Pool): { buffer: GPUBuffer; list: FreeList } => ({ buffer: gpu.buffer(`world ${name}`, 0, GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC), list: new FreeList() });
    this.pools = { vertices: pool('vertices'), indices: pool('indices'), clusters: pool('clusters') };
    this.instances = gpu.buffer('instances', INSTANCE_WORDS * 4, GPUBufferUsage.STORAGE);
    this.parts = gpu.buffer('parts', PART_WORDS * 4, GPUBufferUsage.STORAGE);
    this.output = gpu.buffer('visible indices', MOST_TRIANGLES * 12, GPUBufferUsage.STORAGE | GPUBufferUsage.INDEX);
    this.visible = gpu.buffer('visible clusters', PAIRS * 16, GPUBufferUsage.STORAGE);
    this.pairs = gpu.buffer('cluster pairs', PAIRS * 16, GPUBufferUsage.STORAGE);
    this.state = gpu.buffer('cull state', STATE_BYTES, GPUBufferUsage.STORAGE | GPUBufferUsage.INDIRECT | GPUBufferUsage.COPY_SRC);
    this.sizes = gpu.buffer('dispatch sizes', 48, GPUBufferUsage.STORAGE | GPUBufferUsage.INDIRECT);
    this.sizesGroup = gpu.bind('dispatch sizes', [{ write: this.sizes }]);
    this.stats = gpu.device.createBuffer({ size: STATE_BYTES, usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ });
    this.noPyramid = gpu.target('no pyramid', 1, 1, 'r32float').createView();
    // Fragment shaders look up the copy and the level they belong to; the rest is for vertices only.
    this.geometryLayout = gpu.device.createBindGroupLayout({
      label: 'geometry',
      entries: [0, 1, 2, 3, 4, 5].map((binding) => ({ binding, visibility: binding < 4 ? GPUShaderStage.VERTEX : GPUShaderStage.VERTEX | GPUShaderStage.FRAGMENT, buffer: { type: 'read-only-storage' as const } })),
    });
  }

  get empty(): boolean {
    return this.pools.clusters.list.used === 0;
  }
  /** Stored triangles. Copies of props do not count. */
  get triangles(): number {
    return this.pools.indices.list.used / 3;
  }
  get hasClearGlass(): boolean {
    return this.models.some((m) => m.held.some((h) => h?.clear));
  }
  /** Bytes all buffers of the static world take on the GPU. */
  get bytes(): number {
    return [...Object.values(this.pools).map((p) => p.buffer), this.instances, this.parts, this.output, this.visible, this.pairs].reduce((n, b) => n + b.size, 0);
  }

  /** Starts an empty city. `put` brings in its levels. */
  open(file: WorldFile): void {
    this.file = file;
    file.chunks = file.chunks.filter((c) => c.kind !== 'water'); // the lighting pass draws the sea
    for (const pool of Object.values(this.pools)) pool.list = new FreeList();
    let first = 0;
    const model = (levels: Model['levels'], prop: boolean): Model => {
      const m: Model = { prop, first, levels, held: levels.map(() => null) };
      first += levels.length;
      return m;
    };
    const props = Object.entries(file.props ?? {});
    this.models = [...file.chunks.map((c) => model(c.lods, false)), ...props.map(([, p]) => model(p.lods, true))];
    if (first > 65536) throw new Error('More than 65,536 levels of chunks and props');

    const placed = file.instances ?? [];
    const count = this.instanceCount = file.chunks.length + placed.length;
    if (count >= 2 ** 24) throw new Error('More than 16 million instances');
    const data = this.instanceData = new Float32Array(Math.max(1, count) * INSTANCE_WORDS);
    this.standing = new Map();
    const u32 = new Uint32Array(data.buffer);
    const u8 = new Uint8Array(data.buffer);
    const head = (i: number, m: Model): void => {
      u32[i * INSTANCE_WORDS + 8] = m.first | (m.levels.length << 24);
    };
    file.chunks.forEach((c, i) => {
      const o = i * INSTANCE_WORDS;
      data.set([...(c.offset ?? [0, 0, 0]), 1, 0, 0, 0, 1], o);
      head(i, this.models[i]!);
      u32.set([0x808080, c.kind === 'interior' ? 4 : 0], o + 9);
    });
    const numbers = new Map(props.map(([name], i) => [name, file.chunks.length + i]));
    placed.forEach((it, k) => {
      const number = numbers.get(it.prop);
      if (number === undefined) throw new Error(`world.json places unknown prop "${it.prop}"`);
      const i = file.chunks.length + k;
      const o = i * INSTANCE_WORDS;
      data.set([...it.pos, it.scale ?? 1, ...instanceTurn(it).toArray()], o);
      head(i, this.models[number]!);
      (it.tint ?? [1, 1, 1]).forEach((v, c) => (u8[(o + 9) * 4 + c] = Math.min(255, Math.round(v * 128))));
      u8[(o + 9) * 4 + 3] = Math.round((it.rand ?? 0) * 255);
      u32[o + 10] = it.rand === undefined ? 0 : 1;
      if (it.chunk !== undefined) {
        const list = this.standing.get(it.chunk);
        if (list) list.push(i);
        else this.standing.set(it.chunk, [i]);
      }
    });
    this.instances.destroy();
    this.instances = this.gpu.upload('instances', data, GPUBufferUsage.STORAGE);
    this.table = new Float32Array(Math.max(1, first) * PART_WORDS);
    this.parts.destroy();
    this.parts = this.gpu.upload('parts', this.table, GPUBufferUsage.STORAGE);
    this.rebind();
  }

  /** Loads every level of everything. Games stream instead, see src/world/stream.ts. */
  async load(base: string, file: WorldFile, onProgress?: (done: number, total: number) => void): Promise<void> {
    this.open(file);
    const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
    let done = 0;
    const used = new Set(file.instances?.map((i) => i.prop));
    const names = Object.keys(file.props ?? {});
    const wanted = this.models.map((m, i) => ({ m, i })).filter(({ m, i }) => !m.prop || used.has(names[i - file.chunks.length]!));
    const total = wanted.reduce((n, { m }) => n + m.levels.length, 0);
    // A browser refuses requests when thousands wait at once.
    const queue = wanted.flatMap(({ m, i }) => m.levels.map((level, l) => ({ i, l, file: level.file })));
    await Promise.all(Array.from({ length: 24 }, async () => {
      for (let next = queue.pop(); next; next = queue.pop()) {
        const response = await fetchAsset(`${base}/${next.file}`);
        this.put(next.i, next.l, await packFile(loader, await response.arrayBuffer(), this.anchorOf(next.i)));
        onProgress?.(++done, total);
      }
    }));
  }

  /** Where the distance of a model's levels is measured from, in its own space. */
  anchorOf(model: number): Triple {
    const chunk = this.file!.chunks[model];
    return chunk ? ([0, 1, 2].map((k) => (chunk.min[k]! + chunk.max[k]!) / 2 - (chunk.offset?.[k] ?? 0)) as Triple) : [0, 0, 0];
  }

  // Light, written by light.ts ----------------------------------------------------------------------------------------

  /** Tells a chunk where its light tile lies: page, lightmap coordinate to atlas (scale, offset), bounds in cells of the scale map. */
  light(chunk: number, page: number, rect: [number, number, number, number], [x0, y0, x1, y1]: [number, number, number, number]): void {
    const o = chunk * INSTANCE_WORDS;
    const u32 = new Uint32Array(this.instanceData.buffer);
    u32[o + 11] = page;
    this.instanceData.set(rect, o + 12);
    u32[o + 23] = (x0 | (y0 << 8) | (x1 << 16) | (y1 << 24)) >>> 0;
    this.writeInstances(chunk, chunk);
  }

  /** Gives every copy that stands on a chunk its light: eight words each, in the order of the file. */
  cubes(chunk: string, data: Uint32Array): void {
    const list = this.standing.get(chunk) ?? [];
    if (list.length * 8 !== data.length) {
      console.warn(`The light of ${chunk} belongs to another set of props; run pipeline/bake/world.sh`);
      return;
    }
    const u32 = new Uint32Array(this.instanceData.buffer);
    list.forEach((i, n) => {
      u32.set(data.subarray(n * 8, n * 8 + 8), i * INSTANCE_WORDS + 16);
      u32[i * INSTANCE_WORDS + 10]! |= 2;
    });
    if (list.length > 0) this.writeInstances(list[0]!, list.at(-1)!);
  }

  private writeInstances(first: number, last: number): void {
    this.gpu.device.queue.writeBuffer(this.instances, first * INSTANCE_WORDS * 4, this.instanceData, first * INSTANCE_WORDS, (last + 1 - first) * INSTANCE_WORDS);
  }

  // Pools ------------------------------------------------------------------------------------------------------------

  /** Writes into a pool, which grows if it has to. */
  private store(name: Pool, data: ArrayBuffer | Uint32Array<ArrayBuffer>, count: number, prepare?: (at: number) => void): [number, number] {
    const pool = this.pools[name];
    const { device } = this.gpu;
    const before = pool.list.end;
    const at = pool.list.take(count);
    const bytes = POOL_BYTES[name];
    if (pool.list.end * bytes > pool.buffer.size) {
      const old = pool.buffer;
      pool.buffer = this.gpu.buffer(`world ${name}`, Math.max(pool.list.end * bytes, old.size * 1.3), GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC);
      const encoder = device.createCommandEncoder({ label: `grow ${name}` });
      encoder.copyBufferToBuffer(old, 0, pool.buffer, 0, Math.min(old.size, before * bytes));
      device.queue.submit([encoder.finish()]);
      old.destroy();
      this.rebind();
    }
    prepare?.(at);
    if (data instanceof ArrayBuffer) device.queue.writeBuffer(pool.buffer, at * bytes, data);
    else device.queue.writeBuffer(pool.buffer, at * bytes, data.buffer, data.byteOffset, data.byteLength);
    return [at, count];
  }

  /** Bind groups hold buffers, so they are made again after a buffer was replaced. */
  private rebind(): void {
    this.geometry = null;
    for (const v of this.views.values()) v.group.group = this.cullGroup(v.buffer, v.pyramid).group;
  }

  /** Brings in one level of a model. */
  put(model: number, level: number, p: Packed): void {
    const m = this.models[model]!;
    if (m.held[level]) throw new Error('This level is already loaded');
    const part = m.first + level;
    const vertices = this.store('vertices', p.vertices, p.vertices.length / VERTEX_WORDS);
    const indices = this.store('indices', p.indices, p.indices.length);
    const u32 = new Uint32Array(p.clusters);
    const clusters = this.store('clusters', p.clusters, u32.length / CLUSTER_WORDS, () => {
      for (let o = 0; o < u32.length; o += CLUSTER_WORDS) {
        u32[o + 6]! += indices[0];
        u32[o + 7]! |= part << 16;
      }
    });
    m.held[level] = { vertices, indices, clusters, radius: p.radius, clear: p.clear };
    const o = part * PART_WORDS;
    this.table.set([...p.anchor, p.radius, ...p.origin, p.step, ...p.uvOrigin, p.uvStep], o);
    new Uint32Array(this.table.buffer).set([vertices[0], clusters[0]], o + 11);
    this.arrange(m);
  }

  /** Gives the memory of one level back. The levels that remain take over its distances. */
  drop(model: number, level: number): void {
    const m = this.models[model]!;
    const held = m.held[level];
    if (!held) return;
    for (const name of ['vertices', 'indices', 'clusters'] as const) this.pools[name].list.give(held[name][0], held[name][1]);
    m.held[level] = null;
    this.arrange(m);
  }

  private arrange(m: Model): void {
    const u32 = new Uint32Array(this.table.buffer);
    const reach = m.prop ? Math.max(...m.held.map((h) => h?.radius ?? 0)) * PROP_REACH : CHUNK_REACH;
    ranges(m.levels, m.held, reach).forEach((r, i) => {
      const o = (m.first + i) * PART_WORDS;
      u32[o + 13] = r ? m.held[i]!.clusters[1] : 0;
      this.table.set(r ?? [0, 0], o + 14);
    });
    this.gpu.device.queue.writeBuffer(this.parts, m.first * PART_WORDS * 4, this.table, m.first * PART_WORDS, m.levels.length * PART_WORDS);
  }

  // Views ------------------------------------------------------------------------------------------------------------

  private cullGroup(view: GPUBuffer, pyramid: GPUTextureView): Bound {
    const { vertices: _, indices, clusters } = this.pools;
    return this.gpu.bind('cull', [
      { uniform: view }, { read: this.instances }, { read: this.parts }, { read: clusters.buffer }, { read: indices.buffer },
      { write: this.output }, { write: this.state }, { write: this.visible }, { write: this.pairs }, { tex: pyramid, type: 'unfilterable-float' },
    ]);
  }

  private view(name: string, pyramid: GPUTextureView): { buffer: GPUBuffer; group: Bound } {
    const known = this.views.get(name);
    if (known && known.pyramid === pyramid) return known;
    const buffer = known?.buffer ?? this.gpu.buffer(`cull view ${name}`, VIEW_BYTES, GPUBufferUsage.UNIFORM);
    const group = this.cullGroup(buffer, pyramid);
    const made = { buffer, group, pyramid };
    this.views.set(name, made);
    const pipe = (entry: string, ...groups: Bound[]): GPUComputePipeline => this.gpu.compute(`cull: ${entry}`, this.module, entry, [group, ...groups]);
    this.pipelines ??= {
      reset: pipe('reset'), place: pipe('place'), placed: pipe('placed', this.sizesGroup), cull: pipe('cull'), finish: pipe('finish', this.sizesGroup), copy: pipe('copy'),
      resetLate: pipe('resetLate', this.sizesGroup), cullLate: pipe('cullLate'),
    };
    return made;
  }

  /** Fills the visible index buffer for one view. Must be followed by its draw before the next cull. */
  cull(encoder: GPUCommandEncoder, name: string, v: CullView, pyramid?: GPUTextureView, late = false): void {
    if (this.empty) return;
    const { buffer, group } = this.view(name, pyramid ?? this.noPyramid);
    const data = new Float32Array(VIEW_BYTES / 4);
    const useful = v.pyramid && pyramid;
    if (useful) data.set(v.pyramid!.viewProj.elements, 0);
    data.set(v.planes, 16);
    data.set([v.eye.x, v.eye.y, v.eye.z, v.perspective ? 1 : 0], 40);
    data.set(useful ? [v.pyramid!.width, v.pyramid!.height, v.pyramid!.mips - 1, 1] : [1, 1, 0, 0], 44);
    data.set([v.lodEye.x, v.lodEye.y, v.lodEye.z, v.pixelsPerTangent], 48);
    data.set([v.lodScale, v.lodDistance ?? -1, v.minRadius ?? 0], 52);
    new Uint32Array(data.buffer).set([this.instanceCount, PAIRS, MOST_TRIANGLES * 3], 56);
    this.gpu.device.queue.writeBuffer(buffer, 0, data);
    const p = this.pipelines!;
    this.gpu.computePass(encoder, `cull ${name}`, (pass) => {
      pass.setBindGroup(0, group.group);
      pass.setBindGroup(1, this.sizesGroup.group);
      if (late) {
        pass.setPipeline(p.resetLate);
        pass.dispatchWorkgroups(1);
        pass.setPipeline(p.cullLate);
        pass.dispatchWorkgroupsIndirect(this.sizes, 16);
      } else {
        pass.setPipeline(p.reset);
        pass.dispatchWorkgroups(1);
        pass.setPipeline(p.place);
        pass.dispatchWorkgroups(Math.ceil(this.instanceCount / 64));
        pass.setPipeline(p.placed);
        pass.dispatchWorkgroups(1);
        pass.setPipeline(p.cull);
        pass.dispatchWorkgroupsIndirect(this.sizes, 32);
      }
      pass.setPipeline(p.finish);
      pass.dispatchWorkgroups(1);
      pass.setPipeline(p.copy);
      pass.dispatchWorkgroupsIndirect(this.sizes, 0);
    });
  }

  /** Draws the opaque clusters (0), coated glass (1), clear glass (2) or the first two while they dissolve (3, 4) of the last culled view. Binds group 1. */
  draw(pass: GPURenderPassEncoder, bin: 0 | 1 | 2 | 3 | 4): void {
    if (this.empty) return;
    this.geometry ??= this.gpu.device.createBindGroup({
      label: 'geometry', layout: this.geometryLayout,
      entries: [this.pools.vertices.buffer, this.pools.indices.buffer, this.pools.clusters.buffer, this.visible, this.instances, this.parts].map((buffer, binding) => ({ binding, resource: { buffer } })),
    });
    pass.setBindGroup(1, this.geometry);
    pass.setIndexBuffer(this.output, 'uint32');
    pass.drawIndexedIndirect(this.state, bin * 20);
  }

  /** Copies the draw arguments of the current view so `drawn` can report them. */
  readStats(encoder: GPUCommandEncoder): () => void {
    if (this.statsBusy) return () => {};
    encoder.copyBufferToBuffer(this.state, 0, this.stats, 0, STATE_BYTES);
    this.statsBusy = true;
    return () => {
      void this.stats.mapAsync(GPUMapMode.READ).then(() => {
        const u = new Uint32Array(this.stats.getMappedRange());
        this.drawn = { triangles: [0, 1, 2, 3, 4].reduce((n, i) => n + u[i * 5]!, 0) / 3, clusters: u[27]!, lost: u[29]! };
        if (this.drawn.lost > 0) console.warn(`The view holds more than fits: ${this.drawn.lost} clusters or triangles were left out`);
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
