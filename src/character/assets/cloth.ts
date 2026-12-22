/**
 * Cloth that moves. The loose part of a person's clothes is cut out of the skinned mesh and simulated on the GPU, vertex
 * by vertex, around its skinned place (cloth.wgsl). Rigid gear, gloves and boots stay with three.js.
 *
 * Nothing has to be called: `Character.update(dt)` marks a person, and the first draw of the frame runs the solver for
 * everybody who was marked, before three.js submits that draw.
 */
import * as THREE from 'three/webgpu';
import code from './cloth.wgsl?raw';
import skeleton from './skeleton.json';

/** Neighbours along edges, further away, and triangles around a vertex, as laid out in cloth.wgsl. */
const NEAR = 8;
const FAR = 8;
const FAN = 8;
const STRIDE = NEAR + FAR + FAN;
const NONE = 0xffff;
const LENGTH = 0.00002;
/** Fewer rigid triangles than this ride along with the loose ones. */
const SMALL = 1500;
/** Joints that carry most of a thigh. */
const THIGHS = [skeleton.joints.indexOf('leftThigh'), skeleton.joints.indexOf('rightThigh')];
/** Position quantisation box, as in pipeline/characters/glb.py. */
const SPAN = 1.15;
const CENTRE_Y = 0.95;
/** Room between cloth and body that a full byte stands for, metres, as in `play` of pipeline/characters/build.py. */
const ROOM = 0.08;
const BONES = 67;
/** Bytes of a `Person` in cloth.wgsl, and how many fit there. */
const PERSON = 64 + 128;
const MOST = 64;
/** Word pairs of state per vertex. */
const SECTIONS = 11;
/** Solver steps last at most this long. */
const TICK = 1 / 110;
const ROUNDS = 3;
/** Steps it takes to hang clothes anew. */
const SETTLING = 14;
const G = 9.81;
/** A steady breeze off the sea; at a run the runner's own speed is most of the wind. */
const BREEZE = new THREE.Vector3(2.1, 0, -1.8);

export interface ClothData {
  /** Vertices of the loose part, as indices into the mesh it was cut from. */
  from: Uint32Array;
  index: Uint32Array;
  /** Triangles that stay skinned. */
  rigid: Uint32Array;
  /** 32 bytes per vertex, `Still` in cloth.wgsl. */
  still: ArrayBuffer;
  links: Uint32Array;
  /** Trousers around each thigh at rest: upper and lower middle with radius, left then right. Radius 0 without trousers. */
  thighs: Float32Array;
}

export interface ClothSource {
  position: ArrayLike<number>;
  normal: ArrayLike<number>;
  /** Normalised as three.js reads them: 0..1. */
  uv: ArrayLike<number>;
  joints: ArrayLike<number>;
  weights: ArrayLike<number>;
  /** Second channel: number of the garment, over 15. The first garment is the trousers. */
  color: ArrayLike<number>;
  index: ArrayLike<number>;
}

const snorm = (x: number): number => Math.round(Math.min(1, Math.max(-1, x)) * 127) & 255;

/**
 * Splits a mesh into loose cloth and the rest, and prepares what the solver reads. Attributes have stride 3, 3, 2, 4, 4, 4.
 * `ease`: spare fabric per garment, 1.05 for 5 %. It is what folds are made of.
 */
export function prepareCloth(source: ClothSource, ease: readonly number[] = []): ClothData | null {
  const { index, uv } = source;
  const total = uv.length / 2;
  const packed = (i: number, k: number): number => Math.round(uv[i * 2 + k]! * 65535);
  const free = new Float32Array(total);
  for (let i = 0; i < total; i++) free[i] = (packed(i, 1) & 255) / 255;

  const loose: number[] = [];
  const rigid: number[] = [];
  for (let t = 0; t < index.length; t += 3) {
    const [a, b, c] = [index[t]!, index[t + 1]!, index[t + 2]!];
    (free[a]! + free[b]! + free[c]! > 0 ? loose : rigid).push(a, b, c);
  }
  // A pair of socks is not worth a draw of its own.
  if (loose.length > 0 && rigid.length < 3 * SMALL) loose.push(...rigid.splice(0));
  if (loose.length === 0) return null;
  const to = new Int32Array(total).fill(-1);
  const from: number[] = [];
  const mine = Uint32Array.from(loose, (v) => (to[v]! < 0 && (to[v] = from.push(v) - 1), to[v]!));
  const count = from.length;
  if (count >= NONE) throw new Error(`${count} loose vertices do not fit 16-bit links`);

  const p = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) for (let k = 0; k < 3; k++) p[i * 3 + k] = source.position[from[i]! * 3 + k]! * SPAN + (k === 1 ? CENTRE_Y : 0);
  const distance = (a: number, b: number): number => Math.hypot(p[a * 3]! - p[b * 3]!, p[a * 3 + 1]! - p[b * 3 + 1]!, p[a * 3 + 2]! - p[b * 3 + 2]!);

  const links = new Uint32Array(count * STRIDE).fill(NONE | (NONE << 16));
  const ring: number[][] = Array.from({ length: count }, () => []);
  const fans = new Uint8Array(count);
  let edges = 0;
  for (let t = 0; t < mine.length; t += 3) {
    for (let k = 0; k < 3; k++) {
      const [a, b, c] = [mine[t + k]!, mine[t + ((k + 1) % 3)]!, mine[t + ((k + 2) % 3)]!];
      if (fans[a]! < FAN) links[a * STRIDE + NEAR + FAR + fans[a]!++] = b | (c << 16);
      for (const q of [b, c]) if (!ring[a]!.includes(q)) ring[a]!.push(q);
      edges += distance(a, b);
    }
  }
  const mean = edges / mine.length;
  const garment = (i: number): number => Math.round(source.color[from[i]! * 4 + 1]! * 15);
  const link = (a: number, b: number, longer = 1): number => b | (Math.min(NONE, Math.round((distance(a, b) * longer) / LENGTH)) << 16);

  // The far links set the size of a fold: about 3 cm of cloth that would rather not bend.
  const reach = Math.max(0.028, mean * 2.4);
  const seen = new Int32Array(count).fill(-1);
  const u = [0, 0, 0];
  for (let i = 0; i < count; i++) {
    ring[i]!.sort((a, b) => distance(i, a) - distance(i, b)).slice(0, NEAR).forEach((q, k) => (links[i * STRIDE + k] = link(i, q, ease[garment(i)])));
    const best: number[] = new Array<number>(FAR).fill(-1);
    const score: number[] = new Array<number>(FAR).fill(Infinity);
    const queue = [i];
    seen[i] = i;
    // Two directions across the surface, to spread the links around the point.
    const n = [0, 1, 2].map((k) => source.normal[from[i]! * 3 + k]!) as [number, number, number];
    const side = Math.abs(n[1]) < 0.8 ? [n[2], 0, -n[0]] : [0, -n[2], n[1]];
    const sl = Math.hypot(...side) || 1;
    const e = side.map((x) => x / sl) as [number, number, number];
    const f = [n[1] * e[2] - n[2] * e[1], n[2] * e[0] - n[0] * e[2], n[0] * e[1] - n[1] * e[0]] as [number, number, number];
    for (let head = 0; head < queue.length; head++) {
      for (const q of ring[queue[head]!]!) {
        if (seen[q] === i) continue;
        seen[q] = i;
        const d = distance(i, q);
        if (d > reach * 1.3) continue;
        queue.push(q);
        if (d < reach * 0.6) continue;
        for (let k = 0; k < 3; k++) u[k] = p[q * 3 + k]! - p[i * 3 + k]!;
        const angle = Math.atan2(u[0]! * f[0] + u[1]! * f[1] + u[2]! * f[2], u[0]! * e[0] + u[1]! * e[1] + u[2]! * e[2]);
        const slot = Math.min(FAR - 1, Math.floor((angle / (2 * Math.PI) + 0.5) * FAR));
        const off = Math.abs(d - reach);
        if (off < score[slot]!) {
          score[slot] = off;
          best[slot] = q;
        }
      }
    }
    best.forEach((q, k) => q >= 0 && (links[i * STRIDE + NEAR + k] = link(i, q)));
  }

  const thighs = new Float32Array(16);
  THIGHS.forEach((joint, side) => {
    const mine: number[] = [];
    for (let i = 0; i < count; i++) if (garment(i) === 0) for (let k = 0; k < 4; k++) if (source.joints[from[i]! * 4 + k] === joint && source.weights[from[i]! * 4 + k]! > 0.6) mine.push(i);
    if (mine.length < 60) return;
    const heights = mine.map((i) => p[i * 3 + 1]!).sort((a, b) => b - a);
    // A slice near the top and one near the knee.
    [0.12, 0.88].forEach((share, end) => {
      const y = heights[Math.floor(share * heights.length)]!;
      const slice = mine.filter((i) => Math.abs(p[i * 3 + 1]! - y) < 0.04);
      const mid = [0, 1, 2].map((k) => slice.reduce((s, i) => s + p[i * 3 + k]!, 0) / slice.length) as [number, number, number];
      const radius = slice.reduce((s, i) => s + Math.hypot(p[i * 3]! - mid[0], p[i * 3 + 2]! - mid[2]), 0) / slice.length;
      thighs.set([...mid, radius + 0.004], side * 8 + end * 4);
    });
  });

  const still = new ArrayBuffer(count * 32);
  const floats = new Float32Array(still);
  const words = new Uint32Array(still);
  const g = [0, 0, 0];
  for (let i = 0; i < count; i++) {
    const v = from[i]!;
    floats.set(p.subarray(i * 3, i * 3 + 3), i * 8);
    const [x, y] = [packed(v, 0), packed(v, 1)];
    floats[i * 8 + 3] = ((x & 255) / 255) * ROOM;
    const four = (a: ArrayLike<number>, scale: number): number =>
      [0, 1, 2, 3].reduce((w, k) => w | (Math.round(a[v * 4 + k]! * scale) << (8 * k)), 0) >>> 0;
    words[i * 8 + 4] = (four(source.joints, 1) | (garment(i) > 0 ? 0x80000000 : 0)) >>> 0;
    words[i * 8 + 5] = four(source.weights, 255);
    // Octahedral, y up in the middle.
    const [ox, oz] = [(x >> 8) / 255 * 2 - 1, (y >> 8) / 255 * 2 - 1];
    const oy = 1 - Math.abs(ox) - Math.abs(oz);
    const fold = Math.max(-oy, 0);
    const b = [ox - Math.sign(ox) * fold, oy, oz - Math.sign(oz) * fold] as const;
    const bl = Math.hypot(...b);
    words[i * 8 + 6] = (snorm(b[0] / bl) | (snorm(b[1] / bl) << 8) | (snorm(b[2] / bl) << 16) | (snorm(free[v]!) << 24)) >>> 0;
    // The mesh's own normal, by the same rule as in the shader.
    g.fill(0);
    for (let k = NEAR + FAR; k < STRIDE; k++) {
      const pair = links[i * STRIDE + k]!;
      const [a, c] = [pair & NONE, pair >>> 16];
      if (a === NONE) continue;
      const [ax, ay, az] = [0, 1, 2].map((m) => p[a * 3 + m]! - p[i * 3 + m]!) as [number, number, number];
      const [cx, cy, cz] = [0, 1, 2].map((m) => p[c * 3 + m]! - p[i * 3 + m]!) as [number, number, number];
      const area = Math.max((ax * ax + ay * ay + az * az) * (cx * cx + cy * cy + cz * cz), 1e-14);
      g[0]! += (ay * cz - az * cy) / area;
      g[1]! += (az * cx - ax * cz) / area;
      g[2]! += (ax * cy - ay * cx) / area;
    }
    const gl = Math.hypot(...g) || 1;
    words[i * 8 + 7] = [0, 1, 2].reduce((w, k) => w | (snorm((source.normal[v * 3 + k]! - g[k]! / gl) / 2) << (8 * k)), 0) >>> 0;
  }
  return { from: Uint32Array.from(from), index: mine, rigid: Uint32Array.from(rigid), still, links, thighs };
}

interface Model {
  data: ClothData;
  loose: THREE.BufferGeometry;
  /** First vertex in the shared buffers. */
  base: number;
}

interface Backend {
  device: GPUDevice;
  get(o: object): { buffer?: GPUBuffer };
}

type Timed = { timestamps(name: string): GPUComputePassTimestampWrites | undefined } | undefined;

/** One GPU buffer that many share, piece after piece. Growing keeps what is in it. */
class Pool {
  buffer: GPUBuffer;
  private used = 0;

  constructor(private readonly device: GPUDevice, private readonly label: string, private readonly stride: number, capacity: number) {
    this.buffer = this.make(capacity);
  }

  private make(capacity: number): GPUBuffer {
    return this.device.createBuffer({ label: this.label, size: capacity * this.stride, usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST | GPUBufferUsage.COPY_SRC });
  }

  /** Room for `count` items. Returns the first. */
  take(count: number): number {
    const first = this.used;
    this.used += count;
    if (this.used * this.stride > this.buffer.size) {
      const old = this.buffer;
      this.buffer = this.make(Math.ceil(this.used * 1.5));
      const encoder = this.device.createCommandEncoder();
      encoder.copyBufferToBuffer(old, 0, this.buffer, 0, old.size);
      this.device.queue.submit([encoder.finish()]);
      old.destroy();
    }
    return first;
  }

  put(bytes: ArrayBuffer, count: number): number {
    const first = this.take(count);
    this.device.queue.writeBuffer(this.buffer, first * this.stride, bytes);
    return first;
  }
}

const NAMES = ['skin', 'predict', 'solveA', 'solveB', 'finish', 'output'] as const;
/** Slots of the step table: everybody, people who hang their clothes anew, up to 4 steps, then one per person. */
const SETTLE = 1;
const TICKS = 2;
const PERSONS = 6;

export class ClothSolver {
  private readonly device: GPUDevice;
  private readonly backend: Backend;
  private readonly pipelines = {} as Record<(typeof NAMES)[number], GPUComputePipeline>;
  private readonly layouts: [GPUBindGroupLayout, GPUBindGroupLayout, GPUBindGroupLayout];
  private readonly still: Pool;
  private readonly links: Pool;
  private readonly state: Pool;
  private readonly persons: GPUBuffer;
  private readonly bones: GPUBuffer;
  private readonly steps: GPUBuffer;
  private readonly stepGroup: GPUBindGroup;
  private jobs: GPUBuffer;
  private shared: { of: GPUBuffer[]; group: GPUBindGroup } | null = null;
  private readonly pending = new Set<Cloth>();
  private readonly numbers = new ArrayBuffer(MOST * PERSON);
  private readonly matrices = new Float32Array(MOST * BONES * 16);
  private readonly table = new ArrayBuffer((PERSONS + MOST) * 256);

  constructor(renderer: THREE.WebGPURenderer) {
    this.backend = renderer.backend as unknown as Backend;
    const { device } = this.backend;
    this.device = device;
    const layout = (label: string, types: GPUBufferBindingLayout[]): GPUBindGroupLayout =>
      device.createBindGroupLayout({ label, entries: types.map((buffer, binding) => ({ binding, visibility: GPUShaderStage.COMPUTE, buffer })) });
    const read: GPUBufferBindingLayout = { type: 'read-only-storage' };
    const write: GPUBufferBindingLayout = { type: 'storage' };
    this.layouts = [
      layout('cloth', [{ type: 'uniform' }, read, read, read, write, read]),
      layout('cloth step', [{ type: 'uniform', hasDynamicOffset: true }]),
      layout('cloth out', [write, write, write]),
    ];
    const module = device.createShaderModule({ label: 'cloth', code });
    const [solve, out] = [2, 3].map((n) => device.createPipelineLayout({ bindGroupLayouts: this.layouts.slice(0, n) })) as [GPUPipelineLayout, GPUPipelineLayout];
    for (const name of NAMES) this.pipelines[name] = device.createComputePipeline({ label: `cloth ${name}`, layout: name === 'output' ? out : solve, compute: { module, entryPoint: name } });
    this.still = new Pool(device, 'cloth still', 32, 60_000);
    this.links = new Pool(device, 'cloth links', STRIDE * 4, 60_000);
    this.state = new Pool(device, 'cloth state', 8 * SECTIONS, 60_000);
    this.persons = this.buffer('cloth persons', this.numbers.byteLength, GPUBufferUsage.UNIFORM);
    this.bones = this.buffer('cloth bones', this.matrices.byteLength, GPUBufferUsage.STORAGE);
    this.steps = this.buffer('cloth steps', this.table.byteLength, GPUBufferUsage.UNIFORM);
    this.jobs = this.buffer('cloth jobs', 4096 * 8, GPUBufferUsage.STORAGE);
    this.stepGroup = device.createBindGroup({ layout: this.layouts[1], entries: [{ binding: 0, resource: { buffer: this.steps, size: 16 } }] });
  }

  private buffer(label: string, size: number, usage: GPUBufferUsageFlags): GPUBuffer {
    return this.device.createBuffer({ label, size, usage: usage | GPUBufferUsage.COPY_DST });
  }

  /** Cuts the loose cloth out of a skinned mesh, once per geometry. */
  model(geometry: THREE.BufferGeometry, ease: readonly number[]): Model | null {
    const known = geometry.userData.cloth as Model | null | undefined;
    if (known !== undefined) return known;
    const read = (name: string, size: number): Float32Array => {
      const a = geometry.getAttribute(name);
      const out = new Float32Array(a.count * size);
      for (let i = 0; i < a.count; i++) for (let k = 0; k < size; k++) out[i * size + k] = a.getComponent(i, k);
      return out;
    };
    const data = prepareCloth({ position: read('position', 3), normal: read('normal', 3), uv: read('uv', 2), joints: read('skinIndex', 4), weights: read('skinWeight', 4), color: read('color', 4), index: geometry.index!.array }, ease);
    if (!data) return (geometry.userData.cloth = null);
    const loose = new THREE.BufferGeometry();
    const pick = (name: string): THREE.BufferAttribute => {
      const a = geometry.getAttribute(name) as THREE.BufferAttribute;
      const Type = a.array.constructor as new (n: number) => Int16Array;
      const out = new THREE.BufferAttribute(new Type(data.from.length * 4), 4, a.normalized);
      data.from.forEach((v, i) => out.setXYZW(i, a.getX(v), a.getY(v), a.getZ(v), a.itemSize > 3 ? a.getW(v) : 0));
      return out;
    };
    loose.setAttribute('color', pick('color'));
    loose.setAttribute('rest', pick('position'));
    loose.setAttribute('restNormal', pick('normal'));
    loose.setIndex(new THREE.BufferAttribute(data.index, 1));
    geometry.setIndex(new THREE.BufferAttribute(data.rigid, 1));
    const count = data.from.length;
    const base = this.still.put(data.still, count);
    this.links.put(data.links.buffer as ArrayBuffer, count);
    return (geometry.userData.cloth = { data, loose, base } satisfies Model);
  }

  bind(cloth: Cloth): void {
    // three.js takes a buffer that is already there instead of making its own.
    const out = (['position', 'was', 'normal'] as const).map((name) => {
      const attribute = cloth.mesh.geometry.getAttribute(name);
      const b = this.buffer(`cloth ${name}`, attribute.array.byteLength, GPUBufferUsage.STORAGE | GPUBufferUsage.VERTEX);
      this.backend.get(attribute).buffer = b;
      return b;
    });
    cloth.gpu = { state: this.state.take(cloth.count), out, group: this.group(this.layouts[2], out) };
  }

  private group(layout: GPUBindGroupLayout, buffers: GPUBuffer[]): GPUBindGroup {
    return this.device.createBindGroup({ layout, entries: buffers.map((buffer, binding) => ({ binding, resource: { buffer } })) });
  }

  mark(cloth: Cloth): void {
    this.pending.add(cloth);
  }

  forget(cloth: Cloth): void {
    this.pending.delete(cloth);
    cloth.gpu?.out.forEach((b) => b.destroy());
    cloth.gpu = null;
  }

  /** Runs everybody who was marked. Called by the first draw of a frame; later draws find nothing to do. */
  flush(time: Timed): void {
    if (this.pending.size === 0) return;
    const { device } = this;
    // Somebody who is posed but hidden waits until they are seen again.
    const everybody = [...this.pending].filter((c) => c.seen());
    this.pending.clear();
    if (everybody.length === 0) return;
    if (everybody.length > MOST) throw new Error(`Clothes of ${everybody.length} people at once, at most ${MOST}`);
    everybody.forEach((c) => c.prepare());
    everybody.sort((a, b) => Number(b.fresh) - Number(a.fresh));
    const steps = Math.min(4, Math.max(1, ...everybody.map((c) => (c.fresh ? 1 : Math.ceil(c.dt / TICK)))));
    const jobs: number[] = [];
    let settling = 0;
    everybody.forEach((c, i) => {
      c.write(this.numbers, i * PERSON, this.matrices.subarray(i * BONES * 16, (i + 1) * BONES * 16), steps);
      for (let first = 0; first < c.count; first += 64) jobs.push(i, first);
      if (c.settling) settling = jobs.length / 2;
    });
    const total = jobs.length / 2;
    if (jobs.length * 4 > this.jobs.size) {
      this.jobs.destroy();
      this.jobs = this.buffer('cloth jobs', jobs.length * 8, GPUBufferUsage.STORAGE);
    }
    const slot = (n: number, start: number, end: number, job: number, person: number): void => {
      new Float32Array(this.table, n * 256, 2).set([start, end]);
      new Uint32Array(this.table, n * 256 + 8, 2).set([job, person]);
    };
    slot(0, 0, 1, 0, 0);
    slot(SETTLE, 0, 1, 0, 0);
    for (let k = 0; k < steps; k++) slot(TICKS + k, k / steps, (k + 1) / steps, settling, 0);
    everybody.forEach((_, i) => slot(PERSONS + i, 0, 1, 0, i));
    device.queue.writeBuffer(this.steps, 0, this.table, 0, (PERSONS + everybody.length) * 256);
    device.queue.writeBuffer(this.persons, 0, this.numbers, 0, everybody.length * PERSON);
    device.queue.writeBuffer(this.bones, 0, this.matrices, 0, everybody.length * BONES * 16);
    device.queue.writeBuffer(this.jobs, 0, Uint32Array.from(jobs));

    const of = [this.persons, this.bones, this.still.buffer, this.links.buffer, this.state.buffer, this.jobs];
    if (!this.shared || of.some((b, k) => b !== this.shared!.of[k])) this.shared = { of, group: this.group(this.layouts[0], of) };
    const encoder = device.createCommandEncoder({ label: 'cloth' });
    const pass = encoder.beginComputePass({ label: 'cloth', timestampWrites: time?.timestamps('cloth') });
    const run = (name: (typeof NAMES)[number], groups: number): void => {
      pass.setPipeline(this.pipelines[name]);
      pass.dispatchWorkgroups(groups);
    };
    const step = (n: number, groups: number): void => {
      if (groups === 0) return;
      pass.setBindGroup(1, this.stepGroup, [n * 256]);
      run('predict', groups);
      for (let r = 0; r < ROUNDS; r++) {
        run('solveA', groups);
        run('solveB', groups);
      }
      run('finish', groups);
    };
    pass.setBindGroup(0, this.shared.group);
    pass.setBindGroup(1, this.stepGroup, [0]);
    run('skin', total);
    for (let k = 0; k < SETTLING; k++) step(SETTLE, settling);
    for (let k = 0; k < steps; k++) step(TICKS + k, total - settling);
    everybody.forEach((c, i) => {
      pass.setBindGroup(1, this.stepGroup, [(PERSONS + i) * 256]);
      pass.setBindGroup(2, c.gpu!.group);
      run('output', Math.ceil(c.count / 64));
    });
    pass.end();
    device.queue.submit([encoder.finish()]);
  }
}

const v = new THREE.Vector3();
const bone = new THREE.Matrix4();

/** The loose clothes of one person at one level of detail. */
export class Cloth {
  readonly mesh: THREE.Mesh;
  readonly count: number;
  gpu: { state: number; out: GPUBuffer[]; group: GPUBindGroup } | null = null;
  /** To be hung anew at the next draw, instead of flying there from where it was last seen. */
  fresh = true;
  /** The clothes were hung anew in this draw. */
  settling = false;
  /** Seconds since the last draw. */
  dt = 0;
  private readonly place = new THREE.Vector3();
  private readonly speed = new THREE.Vector3();
  private readonly pull = new THREE.Vector3(0, -G, 0);
  private readonly thighs = new Float32Array(32);
  private time = Math.random() * 50;
  private parity = 0;

  constructor(private readonly solver: ClothSolver, readonly model: Model, private readonly skinned: THREE.SkinnedMesh, material: THREE.Material) {
    this.count = model.data.from.length;
    const geometry = new THREE.BufferGeometry();
    for (const [name, a] of Object.entries(model.loose.attributes)) geometry.setAttribute(name, a);
    geometry.setIndex(model.loose.index);
    geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(this.count * 3), 3));
    geometry.setAttribute('was', new THREE.BufferAttribute(new Float32Array(this.count * 3), 3));
    geometry.setAttribute('normal', new THREE.BufferAttribute(new Int16Array(this.count * 4), 4, true));
    const mesh = (this.mesh = new THREE.Mesh(geometry, material));
    mesh.name = 'cloth loose';
    mesh.frustumCulled = false;
    mesh.castShadow = mesh.receiveShadow = true;
    // Vertices come out in world axes around the feet, so only the place of the person is left for the matrix.
    mesh.matrixAutoUpdate = mesh.matrixWorldAutoUpdate = false;
    mesh.onBeforeRender = (_r, scene) => solver.flush(scene.userData.gpu as Timed);
  }

  /** The pose has changed or time has passed. */
  step(dt: number): void {
    this.dt += dt;
    this.solver.mark(this);
  }

  seen(): boolean {
    for (let o: THREE.Object3D | null = this.mesh; o; o = o.parent) if (!o.visible) return false;
    return true;
  }

  /** Follows the person and decides whether the cloth can go on from where it was. */
  prepare(): void {
    if (!this.gpu) this.solver.bind(this);
    v.setFromMatrixPosition(this.skinned.matrixWorld);
    this.mesh.matrixWorld.makeTranslation(v.x, v.y, v.z);
    // Away for a moment, a hitch, a cut: what the cloth did in between is lost.
    if (this.dt > 0.3 || v.distanceToSquared(this.place) > 1 + (25 * this.dt) ** 2) this.fresh = true;
  }

  /** Pose and air for the shader, `Person` and its bones in cloth.wgsl. */
  write(numbers: ArrayBuffer, offset: number, matrices: Float32Array, steps: number): void {
    const { fresh } = this;
    const dt = Math.max(this.dt, 1e-4);
    v.setFromMatrixPosition(this.skinned.matrixWorld);
    if (fresh) {
      this.speed.set(0, 0, 0);
      this.pull.set(0, -G, 0);
    } else {
      // Loose cloth feels the body fall, land and turn, but a hard stop must not throw it about.
      const now = this.place.sub(v).multiplyScalar(-1 / dt);
      const jerk = this.speed.sub(now).multiplyScalar(1 / dt).clampLength(0, 25);
      this.pull.lerp(jerk.setY(jerk.y - G), 1 - Math.exp(-dt / 0.03));
      this.speed.copy(now);
    }
    this.place.copy(v);
    this.time += dt;
    this.parity ^= 1;

    const { bones, boneInverses } = this.skinned.skeleton;
    for (let j = 0; j < BONES; j++) {
      const e = bone.multiplyMatrices(bones[j]!.matrixWorld, boneInverses[j]!).elements;
      // Undo the quantisation box, so that rest positions can stay in metres.
      for (let k = 0; k < 12; k++) e[k]! /= SPAN;
      e[12] -= v.x + e[4]! * CENTRE_Y;
      e[13] -= v.y + e[5]! * CENTRE_Y;
      e[14] -= v.z + e[6]! * CENTRE_Y;
      matrices.set(e, j * 16);
    }
    const scale = this.skinned.matrixWorld.getMaxScaleOnAxis();
    const f = new Float32Array(numbers, offset, PERSON / 4);
    const u = new Uint32Array(numbers, offset, PERSON / 4);
    v.copy(BREEZE).sub(this.speed);
    f.set([v.x, v.y, v.z], 0);
    u[3] = this.count;
    f.set([this.pull.x, this.pull.y, this.pull.z, this.time], 4);
    f[8] = fresh ? TICK : dt / steps;
    u[9] = this.parity;
    f[10] = scale;
    f[11] = 0.9;
    u.set([this.model.base, this.gpu!.state * SECTIONS, fresh ? 1 : 0, 0], 12);
    const { thighs } = this;
    thighs.copyWithin(16, 0, 16);
    for (let k = 0; k < 4; k++) {
      v.fromArray(this.model.data.thighs, k * 4).applyMatrix4(bone.fromArray(matrices, THIGHS[k >> 1]! * 16));
      thighs.set([v.x, v.y, v.z, this.model.data.thighs[k * 4 + 3]! * scale], k * 4);
    }
    if (fresh) thighs.copyWithin(16, 0, 16);
    f.set(thighs, 16);
    this.dt = 0;
    this.settling = fresh;
    this.fresh = false;
  }

  dispose(): void {
    this.solver.forget(this);
  }
}
