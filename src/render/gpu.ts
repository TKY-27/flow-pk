/**
 * Thin layer over raw WebGPU: shader includes, bind groups from a list, and a timed command stream.
 * Everything the renderer draws or computes goes through `Frame`, so every pass has a GPU timestamp.
 */
import common from './wgsl/common.wgsl?raw';

/** `at` narrows the stages one binding is visible to. The number of storage buffers per stage is limited to 8 or 10. */
export type Binding = { at?: GPUShaderStageFlags } & (
  | { uniform: GPUBuffer }
  | { read: GPUBuffer | GPUBufferBinding }
  | { write: GPUBuffer | GPUBufferBinding }
  | { tex: GPUTextureView; type?: GPUTextureSampleType; dim?: GPUTextureViewDimension }
  | { store: GPUTextureView; format: GPUTextureFormat; access?: GPUStorageTextureAccess; dim?: GPUTextureViewDimension }
  | { sampler: GPUSampler; type?: GPUSamplerBindingType });

export interface Bound {
  layout: GPUBindGroupLayout;
  group: GPUBindGroup;
}

export interface PassTime {
  name: string;
  ms: number;
}

const QUERIES = 128;

export class Gpu {
  readonly canTime: boolean;
  /** Milliseconds per pass, averaged over roughly the last 30 frames, in execution order. */
  readonly timings = new Map<string, number>();
  /** First pass begin to last pass end of the most recent resolved frame. Passes overlap on tile GPUs, so this is less than the sum. */
  gpuFrameMs = 0;
  onTimings: ((passes: PassTime[], frameMs: number) => void) | null = null;
  readonly linear: GPUSampler;
  readonly nearest: GPUSampler;
  readonly repeat: GPUSampler;
  readonly compare: GPUSampler;

  private readonly querySet: GPUQuerySet | null = null;
  private readonly resolveBuffer: GPUBuffer | null = null;
  private readonly readback: { buffer: GPUBuffer; busy: boolean }[] = [];
  private names: string[] = [];

  constructor(readonly device: GPUDevice) {
    this.canTime = device.features.has('timestamp-query');
    if (this.canTime) {
      this.querySet = device.createQuerySet({ type: 'timestamp', count: QUERIES });
      this.resolveBuffer = device.createBuffer({ size: QUERIES * 8, usage: GPUBufferUsage.QUERY_RESOLVE | GPUBufferUsage.COPY_SRC });
      for (let i = 0; i < 6; i++) this.readback.push({ buffer: device.createBuffer({ size: QUERIES * 8, usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ }), busy: false });
    }
    this.linear = device.createSampler({ magFilter: 'linear', minFilter: 'linear', mipmapFilter: 'linear' });
    this.nearest = device.createSampler({});
    this.repeat = device.createSampler({ magFilter: 'linear', minFilter: 'linear', mipmapFilter: 'linear', addressModeU: 'repeat', addressModeV: 'repeat', maxAnisotropy: 8 });
    this.compare = device.createSampler({ magFilter: 'linear', minFilter: 'linear', compare: 'greater-equal' });
  }

  shader(label: string, code: string): GPUShaderModule {
    const module = this.device.createShaderModule({ label, code: `${common}\n${code}` });
    void module.getCompilationInfo().then((info) => {
      const offset = common.split('\n').length;
      for (const m of info.messages) if (m.type === 'error') console.error(`${label}.wgsl:${m.lineNum - offset}:${m.linePos} ${m.message}`);
    });
    return module;
  }

  buffer(label: string, size: number, usage: GPUBufferUsageFlags): GPUBuffer {
    return this.device.createBuffer({ label, size: Math.max(16, Math.ceil(size / 4) * 4), usage: usage | GPUBufferUsage.COPY_DST });
  }

  upload(label: string, data: ArrayBufferView, usage: GPUBufferUsageFlags): GPUBuffer {
    const buffer = this.buffer(label, data.byteLength, usage);
    this.device.queue.writeBuffer(buffer, 0, data.buffer as ArrayBuffer, data.byteOffset, data.byteLength);
    return buffer;
  }

  target(label: string, width: number, height: number, format: GPUTextureFormat, extra: Partial<GPUTextureDescriptor> & { storage?: boolean; attach?: boolean } = {}): GPUTexture {
    const { storage, attach, ...rest } = extra;
    return this.device.createTexture({
      label,
      size: [Math.max(1, width), Math.max(1, height)],
      format,
      usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_SRC | (storage ? GPUTextureUsage.STORAGE_BINDING : 0) | (attach ? GPUTextureUsage.RENDER_ATTACHMENT : 0),
      ...rest,
    });
  }

  /** Builds a layout and a group from one list, so the two cannot disagree. Bindings are numbered in order. */
  bind(label: string, bindings: Binding[], visibility: GPUShaderStageFlags = GPUShaderStage.COMPUTE): Bound {
    const layoutEntries: GPUBindGroupLayoutEntry[] = [];
    const entries: GPUBindGroupEntry[] = [];
    bindings.forEach((b, binding) => {
      const entry: GPUBindGroupLayoutEntry = { binding, visibility: b.at ?? visibility };
      let resource: GPUBindingResource;
      if ('uniform' in b) {
        entry.buffer = { type: 'uniform' };
        resource = { buffer: b.uniform };
      } else if ('read' in b || 'write' in b) {
        const buffer = 'read' in b ? b.read : b.write;
        entry.buffer = { type: 'read' in b ? 'read-only-storage' : 'storage' };
        resource = 'buffer' in buffer ? buffer : { buffer };
      } else if ('tex' in b) {
        entry.texture = { sampleType: b.type ?? 'float', viewDimension: b.dim ?? '2d' };
        resource = b.tex;
      } else if ('store' in b) {
        entry.storageTexture = { format: b.format, access: b.access ?? 'write-only', viewDimension: b.dim ?? '2d' };
        resource = b.store;
      } else {
        entry.sampler = { type: b.type ?? 'filtering' };
        resource = b.sampler;
      }
      layoutEntries.push(entry);
      entries.push({ binding, resource });
    });
    const layout = this.device.createBindGroupLayout({ label, entries: layoutEntries });
    return { layout, group: this.device.createBindGroup({ label, layout, entries }) };
  }

  compute(label: string, code: string | GPUShaderModule, entryPoint: string, groups: Bound[], constants?: Record<string, number>): GPUComputePipeline {
    return this.device.createComputePipeline({
      label,
      layout: this.device.createPipelineLayout({ bindGroupLayouts: groups.map((g) => g.layout) }),
      compute: { module: typeof code === 'string' ? this.shader(label, code) : code, entryPoint, constants },
    });
  }

  /** Readbacks still in flight, for diagnosis. */
  get pendingTimings(): number {
    return this.readback.filter((r) => r.busy).length;
  }

  private done: Promise<void>[] = [];
  /** Resolves when all but the newest submitted frame have left the GPU. */
  async settled(): Promise<void> {
    this.done.push(this.device.queue.onSubmittedWorkDone());
    if (this.done.length > 1) await this.done.shift();
  }

  /** Marks the start of a frame's timestamps. */
  beginFrame(): void {
    this.names = [];
  }

  timestamps(name: string): { querySet: GPUQuerySet; beginningOfPassWriteIndex: number; endOfPassWriteIndex: number } | undefined {
    if (!this.querySet || this.names.length * 2 + 2 > QUERIES) return undefined;
    const i = this.names.push(name) * 2 - 2;
    return { querySet: this.querySet, beginningOfPassWriteIndex: i, endOfPassWriteIndex: i + 1 };
  }

  computePass(encoder: GPUCommandEncoder, name: string, body: (pass: GPUComputePassEncoder) => void): void {
    const pass = encoder.beginComputePass({ label: name, timestampWrites: this.timestamps(name) });
    body(pass);
    pass.end();
  }

  renderPass(encoder: GPUCommandEncoder, name: string, descriptor: Omit<GPURenderPassDescriptor, 'timestampWrites'>, body: (pass: GPURenderPassEncoder) => void): void {
    const pass = encoder.beginRenderPass({ label: name, ...descriptor, timestampWrites: this.timestamps(name) });
    body(pass);
    pass.end();
  }

  /** Resolves this frame's timestamps into a free readback buffer. Returns a callback to run after submit. */
  endFrame(encoder: GPUCommandEncoder): () => void {
    const slot = this.readback.find((r) => !r.busy);
    if (!slot || !this.querySet || !this.resolveBuffer || this.names.length === 0) return () => {};
    const names = this.names;
    encoder.resolveQuerySet(this.querySet, 0, names.length * 2, this.resolveBuffer, 0);
    encoder.copyBufferToBuffer(this.resolveBuffer, 0, slot.buffer, 0, names.length * 16);
    slot.busy = true;
    return () => {
      void slot.buffer.mapAsync(GPUMapMode.READ, 0, names.length * 16).then(
        () => {
          const t = new BigUint64Array(slot.buffer.getMappedRange(0, names.length * 16));
          let first = 0n;
          let last = 0n;
          const passes: PassTime[] = [];
          names.forEach((name, i) => {
            const a = t[i * 2] as bigint;
            const b = t[i * 2 + 1] as bigint;
            if (a === 0n || b < a) return;
            if (first === 0n || a < first) first = a;
            if (b > last) last = b;
            passes.push({ name, ms: Number(b - a) / 1e6 });
          });
          slot.buffer.unmap();
          slot.busy = false;
          this.gpuFrameMs = Number(last - first) / 1e6;
          for (const p of passes) this.timings.set(p.name, (this.timings.get(p.name) ?? p.ms) * 0.97 + p.ms * 0.03);
          this.onTimings?.(passes, this.gpuFrameMs);
        },
        (error: unknown) => {
          slot.busy = false;
          console.warn(`GPU timings lost for one frame: ${error instanceof Error ? error.message : String(error)}`);
        },
      );
    };
  }
}
