/**
 * Cloth that moves. The loose part of a person's clothes is cut out of the skinned mesh and simulated on the GPU, vertex
 * by vertex, around its skinned place (cloth.wgsl). Rigid gear, gloves and boots stay with three.js.
 *
 * Nothing has to be called: `Character.update(dt)` marks a person, and the first draw of the frame runs the solver for
 * everybody who was marked, before three.js submits that draw.
 */
import * as THREE from 'three/webgpu';
import code from './cloth.wgsl?raw';
import type { ClothAnswer, ClothJob } from './cloth.worker';
import { CENTRE_Y, type ClothData, type ClothSource, SPAN, STRIDE, THIGHS } from './cloth-data';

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

/** Hair in the terms of cloth (see `play` in pipeline/characters/build.py): blue in its vertex colour is how freely it swings. */
function hairPacking(normal: Float32Array, color: Float32Array): Float32Array {
  const out = new Float32Array((normal.length / 3) * 2);
  for (let i = 0; i < out.length / 2; i++) {
    const [x, y, z] = [normal[i * 3]!, normal[i * 3 + 1]!, normal[i * 3 + 2]!];
    const l = Math.abs(x) + Math.abs(y) + Math.abs(z) || 1;
    const fold = (a: number, b: number): number => (y < 0 ? (1 - Math.abs(b / l)) * (a < 0 ? -1 : 1) : a / l);
    const byte = (v: number): number => Math.round(Math.min(1, Math.max(0, v)) * 255);
    const free = color[i * 4 + 2]!;
    out[i * 2] = (byte(fold(x, z) * 0.5 + 0.5) * 256 + byte(free * 0.65)) / 65535;
    out[i * 2 + 1] = (byte(fold(z, x) * 0.5 + 0.5) * 256 + byte(free)) / 65535;
  }
  return out;
}

/** Preparing takes a tenth of a second per body, which would show as a hitch, so another thread does it. */
let worker: Worker | null = null;
const waiting = new Map<number, (answer: ClothAnswer) => void>();
let asked = 0;
async function cut(source: ClothSource, ease: readonly number[]): Promise<ClothData | null> {
  if (!worker) {
    worker = new Worker(new URL('./cloth.worker.ts', import.meta.url), { type: 'module' });
    worker.onmessage = ({ data }: MessageEvent<ClothAnswer>) => {
      waiting.get(data.id)?.(data);
      waiting.delete(data.id);
    };
    worker.onerror = (e) => {
      for (const [id, tell] of waiting) tell({ id, error: e.message });
      waiting.clear();
    };
  }
  const id = asked++;
  const answer = await new Promise<ClothAnswer>((resolve) => {
    waiting.set(id, resolve);
    worker!.postMessage({ id, source, ease } satisfies ClothJob);
  });
  if ('error' in answer) throw new Error(`Clothes could not be prepared: ${answer.error}`);
  return answer.cloth;
}

export interface ClothModel {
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

  /** Cuts the loose cloth out of a skinned mesh, once per geometry. Bodies made from it afterwards find it in `userData.cloth`. */
  async prepare(geometry: THREE.BufferGeometry, ease: readonly number[], hair = false): Promise<void> {
    const read = (name: string, size: number): Float32Array => {
      const a = geometry.getAttribute(name);
      const out = new Float32Array(a.count * size);
      for (let i = 0; i < a.count; i++) for (let k = 0; k < size; k++) out[i * size + k] = a.getComponent(i, k);
      return out;
    };
    const normal = read('normal', 3);
    const data = await cut({ position: read('position', 3), normal, uv: hair ? hairPacking(normal, read('color', 4)) : read('uv', 2), joints: read('skinIndex', 4), weights: read('skinWeight', 4), color: read('color', 4), index: geometry.index!.array }, ease);
    if (!data) return;
    const loose = new THREE.BufferGeometry();
    const pick = (name: string, size = 4): THREE.BufferAttribute => {
      const a = geometry.getAttribute(name) as THREE.BufferAttribute;
      const Type = a.array.constructor as new (n: number) => Int16Array;
      const out = new THREE.BufferAttribute(new Type(data.from.length * size), size, a.normalized);
      data.from.forEach((v, i) => {
        for (let k = 0; k < size; k++) out.setComponent(i, k, k < a.itemSize ? a.getComponent(v, k) : 0);
      });
      return out;
    };
    loose.setAttribute('color', pick('color'));
    if (hair) loose.setAttribute('uv', pick('uv', 2));
    loose.setAttribute('rest', pick('position'));
    loose.setAttribute('restNormal', pick('normal'));
    loose.setIndex(new THREE.BufferAttribute(data.index, 1));
    geometry.setIndex(new THREE.BufferAttribute(data.rigid, 1));
    const count = data.from.length;
    const base = this.still.put(data.still, count);
    this.links.put(data.links.buffer as ArrayBuffer, count);
    geometry.userData.cloth = { data, loose, base } satisfies ClothModel;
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

  constructor(private readonly solver: ClothSolver, readonly model: ClothModel, private readonly skinned: THREE.SkinnedMesh, material: THREE.Material) {
    this.count = model.data.from.length;
    const geometry = new THREE.BufferGeometry();
    for (const [name, a] of Object.entries(model.loose.attributes)) geometry.setAttribute(name, a);
    geometry.setIndex(model.loose.index);
    geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(this.count * 3), 3));
    geometry.setAttribute('was', new THREE.BufferAttribute(new Float32Array(this.count * 3), 3));
    geometry.setAttribute('normal', new THREE.BufferAttribute(new Int16Array(this.count * 4), 4, true));
    const mesh = (this.mesh = new THREE.Mesh(geometry, material));
    mesh.name = `${skinned.name.startsWith('hair') ? 'hair' : 'cloth'} loose`;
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
    // A lock of hair is far heavier for its surface than a shirt.
    f[11] = this.mesh.name.startsWith('hair') ? 0.22 : 0.9;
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
