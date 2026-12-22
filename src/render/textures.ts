/** Loads images and material sets, builds mip maps and compresses them to BC blocks on the GPU. */
import type { Bound, Gpu } from './gpu';
import compressCode from './wgsl/compress.wgsl?raw';

type Encoding = 'bc7' | 'bc5';

interface MaterialRow {
  id: number;
  name: string;
  tile: number;
  res: number;
  stochastic: boolean;
  metalMask: boolean;
  metal: number;
  relief: boolean;
  heightRange: number;
  detail: string | null;
  streak: number;
}

async function image(url: string): Promise<ImageBitmap> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return createImageBitmap(await r.blob(), { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
}

export class TextureLoader {
  private readonly module: GPUShaderModule;
  private readonly pipelines = new Map<string, GPUComputePipeline>();

  constructor(private readonly gpu: Gpu) {
    this.module = gpu.shader('compress', compressCode);
  }

  private uploadBitmap(bitmap: ImageBitmap, mips: number): GPUTexture {
    const t = this.gpu.device.createTexture({
      size: [bitmap.width, bitmap.height],
      format: 'rgba8unorm',
      mipLevelCount: mips,
      usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.STORAGE_BINDING | GPUTextureUsage.COPY_DST | GPUTextureUsage.RENDER_ATTACHMENT,
    });
    this.gpu.device.queue.copyExternalImageToTexture({ source: bitmap }, { texture: t, premultipliedAlpha: false }, [bitmap.width, bitmap.height]);
    return t;
  }

  /** Scales a bitmap to a square power of two when a set arrives at another size than its array. */
  private async sized(bitmap: ImageBitmap, size: number): Promise<ImageBitmap> {
    if (bitmap.width === size && bitmap.height === size) return bitmap;
    return createImageBitmap(bitmap, { resizeWidth: size, resizeHeight: size, resizeQuality: 'high', premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
  }

  private run(encoder: GPUCommandEncoder, entry: string, size: number, src: GPUTextureView, other: GPUTextureView, dst: GPUTextureView, blocks: GPUBuffer, kind: number, trash: GPUBuffer[]): void {
    const stride = Math.max(16, Math.ceil(size / 4));
    const params = this.gpu.upload('compress', new Uint32Array([size, size, stride, kind]), GPUBufferUsage.UNIFORM);
    trash.push(params);
    const group: Bound = this.gpu.bind('compress', [{ uniform: params }, { tex: src }, { tex: other }, { store: dst, format: 'rgba8unorm' }, { write: blocks }]);
    let pipeline = this.pipelines.get(entry);
    if (!pipeline) this.pipelines.set(entry, (pipeline = this.gpu.compute(entry, this.module, entry, [group])));
    const pass = encoder.beginComputePass({ label: entry });
    pass.setPipeline(pipeline);
    pass.setBindGroup(0, group.group);
    const n = entry.startsWith('mip') ? Math.ceil(size / 8) : Math.ceil(size / 32);
    pass.dispatchWorkgroups(n, n);
    pass.end();
  }

  /** Compresses one square image, with all its mips if `mipEntry` is given, into a layer of several arrays. */
  private compress(sources: { texture: GPUTexture; mip: 'mipColor' | 'mipSurface' | null }[], size: number, jobs: { array: GPUTexture; encoding: Encoding; src: number; kind: number }[], layer: number): void {
    const { device } = this.gpu;
    const mips = sources[0]!.texture.mipLevelCount;
    const encoder = device.createCommandEncoder();
    const trash: (GPUBuffer | GPUTexture)[] = [];
    const view = (t: GPUTexture, level: number): GPUTextureView => t.createView({ baseMipLevel: level, mipLevelCount: 1 });
    const unused = this.gpu.target('unused', 1, 1, 'rgba8unorm', { storage: true });
    const tiny = this.gpu.buffer('unused', 16, GPUBufferUsage.STORAGE);
    trash.push(unused, tiny);
    for (let level = 0; level < mips; level++) {
      const s = Math.max(1, size >> level);
      if (level > 0) for (const src of sources) if (src.mip) this.run(encoder, src.mip, s, view(src.texture, level - 1), view(src.texture, level - 1), view(src.texture, level), tiny, 0, trash as GPUBuffer[]);
      const across = Math.ceil(s / 4);
      const stride = Math.max(16, across);
      for (const job of jobs) {
        const blocks = this.gpu.buffer('blocks', stride * across * 16, GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC);
        trash.push(blocks);
        const src = sources[job.src]!.texture;
        this.run(encoder, job.encoding, s, view(src, level), view(sources[0]!.texture, level), unused.createView(), blocks, job.kind, trash as GPUBuffer[]);
        encoder.copyBufferToTexture({ buffer: blocks, bytesPerRow: stride * 16, rowsPerImage: across }, { texture: job.array, mipLevel: level, origin: [0, 0, layer] }, [across * 4, across * 4]);
      }
    }
    device.queue.submit([encoder.finish()]);
    void device.queue.onSubmittedWorkDone().then(() => {
      for (const t of trash) t.destroy();
      for (const s of sources) s.texture.destroy();
    });
  }

  private array(label: string, size: number, layers: number, format: GPUTextureFormat, mips: number): GPUTexture {
    return this.gpu.device.createTexture({ label, size: [size, size, Math.max(1, layers)], format, mipLevelCount: mips, usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST });
  }

  /** All material sets as two families of arrays (2048 and 1024 texels), plus the parameter table for world.wgsl. */
  async materials(base: string, scale = 1): Promise<{ arrays: GPUTexture[]; table: GPUBuffer; surfaces: string[] }> {
    const { materials } = (await (await fetch(`${base}/materials.json`)).json()) as { materials: MaterialRow[] };
    const families = [materials.filter((m) => m.res > 1024), materials.filter((m) => m.res <= 1024)];
    const sizes = [2048 * scale, 1024 * scale];
    const arrays: GPUTexture[] = [];
    const table = new Float32Array(materials.length * 8);
    const work: Promise<void>[] = [];
    families.forEach((rows, set) => {
      const size = sizes[set]!;
      const mips = Math.log2(size) + 1;
      const color = this.array(`color ${size}`, size, rows.length, 'bc7-rgba-unorm', mips);
      const normal = this.array(`normal ${size}`, size, rows.length, 'bc5-rg-unorm', mips);
      const surface = this.array(`surface ${size}`, size, rows.length, 'bc5-rg-unorm', mips);
      arrays.push(color, normal, surface);
      rows.forEach((m, layer) => {
        table.set([1 / m.tile, layer, set, (m.stochastic ? 1 : 0) | (m.metalMask ? 2 : 0) | (m.detail ? 4 : 0) | (m.relief ? 8 : 0), 0, m.metal, m.streak, m.heightRange], m.id * 8);
        work.push((async () => {
          const pair = await Promise.all(['color', 'surface'].map(async (k) => this.sized(await image(`${base}/${m.name}.${k}.avif`), size)));
          const [c, s] = pair.map((b) => this.uploadBitmap(b, mips)) as [GPUTexture, GPUTexture];
          for (const b of pair) b.close();
          this.compress([{ texture: c, mip: 'mipColor' }, { texture: s, mip: 'mipSurface' }], size, [
            { array: color, encoding: 'bc7', src: 0, kind: 0 },
            { array: normal, encoding: 'bc5', src: 1, kind: 0 },
            { array: surface, encoding: 'bc5', src: 1, kind: 1 },
          ], layer);
        })());
      });
    });
    await Promise.all(work);
    return { arrays, table: this.gpu.upload('materials', table, GPUBufferUsage.STORAGE), surfaces: materials.map((m) => m.name) };
  }

  /** Same-sized images without mips, one per layer. */
  async layers(label: string, urls: string[], size: number): Promise<GPUTexture> {
    const array = this.array(label, size, urls.length, 'bc7-rgba-unorm', 1);
    await Promise.all(urls.map(async (url, layer) => {
      const b = await image(url);
      if (b.width !== size) throw new Error(`${url} is ${b.width} px, expected ${size}`);
      this.compress([{ texture: this.uploadBitmap(b, 1), mip: null }], size, [{ array, encoding: 'bc7', src: 0, kind: 0 }], layer);
      b.close();
    }));
    return array;
  }
}

/** Tileable 512 noise. RG: two independent fractal fields; BA: slope of a third, for water. */
export function noiseTexture(gpu: Gpu): GPUTexture {
  const n = 512;
  let state = 1755;
  const random = (): number => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 4294967296;
  };
  const field = (octaves: number, start: number, gain: number): Float32Array => {
    const out = new Float32Array(n * n);
    let amp = 1;
    for (let o = 0, cells = start; o < octaves; o++, cells *= 2, amp *= gain) {
      const lattice = Float32Array.from({ length: cells * cells }, random);
      const at = (x: number, y: number): number => lattice[(y % cells) * cells + (x % cells)] as number;
      for (let y = 0; y < n; y++) {
        const v = (y * cells) / n;
        const iy = Math.floor(v);
        const fy = v - iy;
        const wy = fy * fy * fy * (fy * (fy * 6 - 15) + 10);
        for (let x = 0; x < n; x++) {
          const u = (x * cells) / n;
          const ix = Math.floor(u);
          const fx = u - ix;
          const wx = fx * fx * fx * (fx * (fx * 6 - 15) + 10);
          out[y * n + x]! += amp * ((at(ix, iy) * (1 - wx) + at(ix + 1, iy) * wx) * (1 - wy) + (at(ix, iy + 1) * (1 - wx) + at(ix + 1, iy + 1) * wx) * wy);
        }
      }
    }
    // Rank-normalise: a uniform histogram makes thresholds in the shader mean what they say.
    const order = Uint32Array.from({ length: n * n }, (_, i) => i).sort((a, b) => (out[a] as number) - (out[b] as number));
    order.forEach((cell, rank) => (out[cell] = rank / (n * n)));
    return out;
  };
  const a = field(6, 4, 0.55);
  const b = field(6, 6, 0.6);
  const w = field(4, 32, 0.6);
  const texture = gpu.device.createTexture({ label: 'noise', size: [n, n], format: 'rgba8unorm', mipLevelCount: 10, usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST });
  let level = new Float32Array(n * n * 4);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const i = y * n + x;
    const h = (dx: number, dy: number): number => w[((y + dy + n) % n) * n + ((x + dx + n) % n)] as number;
    level.set([a[i]!, b[i]!, 0.5 + (h(1, 0) - h(-1, 0)) * 2.2, 0.5 + (h(0, 1) - h(0, -1)) * 2.2], i * 4);
  }
  for (let mip = 0, size = n; mip < 10; mip++, size >>= 1) {
    gpu.device.queue.writeTexture({ texture, mipLevel: mip }, Uint8Array.from(level, (v) => Math.max(0, Math.min(255, Math.round(v * 255)))), { bytesPerRow: size * 4 }, [size, size]);
    if (size === 1) break;
    const half = size >> 1;
    const next = new Float32Array(half * half * 4);
    for (let y = 0; y < half; y++) for (let x = 0; x < half; x++) for (let c = 0; c < 4; c++) {
      const s = (dx: number, dy: number): number => level[((y * 2 + dy) * size + x * 2 + dx) * 4 + c] as number;
      next[(y * half + x) * 4 + c] = (s(0, 0) + s(1, 0) + s(0, 1) + s(1, 1)) / 4;
    }
    level = next;
  }
  return texture;
}
