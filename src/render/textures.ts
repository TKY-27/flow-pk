/** Loads images and material sets, builds mip maps and compresses them to BC blocks on the GPU. */
import { fetchAsset } from '../core/fetch';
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
  surface: string;
  tint: boolean;
}

export interface DecalKind {
  /** 0: stains and repairs, 1: signs. */
  page: number;
  /** x, y, width, height in atlas uv. */
  rect: [number, number, number, number];
  /** Natural size in metres. */
  size: [number, number];
  anchor: string;
  surface: string;
}

export interface MaterialSet {
  /** color, normal, surface at 2048, then the same at 1024. */
  arrays: GPUTexture[];
  details: [GPUTexture, GPUTexture];
  reliefs: GPUTexture;
  decals: [GPUTexture, GPUTexture];
  decalKinds: Record<string, DecalKind>;
  /** Leaf cards: color with coverage, normal, surface. */
  leaves: [GPUTexture, GPUTexture, GPUTexture];
  leafKinds: Record<string, DecalKind>;
  table: GPUBuffer;
  tints: GPUBuffer;
}

/** Blocks per row in a buffer that is copied to a texture: rows start at multiples of 256 bytes. */
const rowOfBlocks = (width: number): number => Math.ceil(width / 64) * 16;

/** Texels compressed in one go while the game is running: about three milliseconds. */
const SLICE = 2 ** 19;
const nextFrame = (): Promise<void> => new Promise((done) => requestAnimationFrame(() => done()));

async function image(url: string): Promise<ImageBitmap> {
  const r = await fetchAsset(url);
  return createImageBitmap(await r.blob(), { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
}

export class TextureLoader {
  private readonly module: GPUShaderModule;
  private readonly pipelines = new Map<string, GPUComputePipeline>();

  constructor(private readonly gpu: Gpu) {
    this.module = gpu.shader('compress', compressCode);
  }

  private readonly later: (() => Promise<void>)[] = [];
  /** Replaces the first tier, one image at a time so that no frame waits for it. */
  async finish(): Promise<void> {
    for (let job = this.later.shift(); job; job = this.later.shift()) {
      await job();
      await new Promise((r) => setTimeout(r, 30));
    }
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

  private run(encoder: GPUCommandEncoder, entry: string, [width, height]: [number, number], src: GPUTextureView, other: GPUTextureView, dst: GPUTextureView, blocks: GPUBuffer, kind: number, trash: GPUBuffer[], first = 0, rows = Math.ceil(height / 4)): void {
    const stride = rowOfBlocks(width);
    const params = this.gpu.upload('compress', new Uint32Array([width, height, stride, kind, 0, first, 0, 0]), GPUBufferUsage.UNIFORM);
    trash.push(params);
    const group: Bound = this.gpu.bind('compress', [{ uniform: params }, { tex: src }, { tex: other }, { store: dst, format: 'rgba8unorm' }, { write: blocks }]);
    let pipeline = this.pipelines.get(entry);
    if (!pipeline) this.pipelines.set(entry, (pipeline = this.gpu.compute(entry, this.module, entry, [group])));
    const pass = encoder.beginComputePass({ label: entry });
    pass.setPipeline(pipeline);
    pass.setBindGroup(0, group.group);
    if (entry.startsWith('mip')) pass.dispatchWorkgroups(Math.ceil(width / 8), Math.ceil(height / 8));
    else pass.dispatchWorkgroups(Math.ceil(width / 32), Math.ceil(rows / 8));
    pass.end();
  }

  /**
   * Compresses one square image, with all its mips if `mipEntry` is given, into a layer of several arrays. With `pause` the work is
   * cut into slices and the promise waited for between them, so that no frame has to carry a whole image.
   */
  private async compress(sources: { texture: GPUTexture; mip: 'mipColor' | 'mipSurface' | null }[], size: number, jobs: { array: GPUTexture; encoding: Encoding; src: number; kind: number }[], layer: number, pause?: () => Promise<void>): Promise<void> {
    const { device } = this.gpu;
    const mips = sources[0]!.texture.mipLevelCount;
    const steps: { texels: number; run: (encoder: GPUCommandEncoder) => void }[] = [];
    const trash: (GPUBuffer | GPUTexture)[] = [];
    const view = (t: GPUTexture, level: number): GPUTextureView => t.createView({ baseMipLevel: level, mipLevelCount: 1 });
    const unused = this.gpu.target('unused', 1, 1, 'rgba8unorm', { storage: true });
    const tiny = this.gpu.buffer('unused', 16, GPUBufferUsage.STORAGE);
    trash.push(unused, tiny);
    for (let level = 0; level < mips; level++) {
      const s = Math.max(1, size >> level);
      if (level > 0) for (const src of sources) {
        const { mip } = src;
        if (mip) steps.push({ texels: s * s, run: (e) => this.run(e, mip, [s, s], view(src.texture, level - 1), view(src.texture, level - 1), view(src.texture, level), tiny, 0, trash as GPUBuffer[]) });
      }
      const across = Math.ceil(s / 4);
      const stride = rowOfBlocks(s);
      const band = Math.max(8, Math.floor(SLICE / 16 / across / 8) * 8);
      for (const job of jobs) {
        let blocks: GPUBuffer;
        const src = sources[job.src]!.texture;
        for (let first = 0; first < across; first += band) {
          const rows = Math.min(band, across - first);
          steps.push({ texels: rows * across * 16, run: (e) => {
            if (first === 0) trash.push((blocks = this.gpu.buffer('blocks', stride * across * 16, GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC)));
            this.run(e, job.encoding, [s, s], view(src, level), view(sources[0]!.texture, level), unused.createView(), blocks, job.kind, trash as GPUBuffer[], first, rows);
          } });
        }
        steps.push({ texels: 0, run: (e) => e.copyBufferToTexture({ buffer: blocks, bytesPerRow: stride * 16, rowsPerImage: across }, { texture: job.array, mipLevel: level, origin: [0, 0, layer] }, [across * 4, across * 4]) });
      }
    }
    while (steps.length > 0) {
      const encoder = device.createCommandEncoder({ label: 'compress' });
      let texels = 0;
      while (steps.length > 0 && (!pause || texels === 0 || texels + steps[0]!.texels <= SLICE)) {
        const step = steps.shift()!;
        texels += step.texels;
        step.run(encoder);
      }
      device.queue.submit([encoder.finish()]);
      if (pause && steps.length > 0) await pause();
    }
    void device.queue.onSubmittedWorkDone().then(() => {
      for (const t of trash) t.destroy();
      for (const s of sources) s.texture.destroy();
    });
  }

  private array(label: string, size: number, layers: number, format: GPUTextureFormat, mips: number): GPUTexture {
    return this.gpu.device.createTexture({ label, size: [size, size, Math.max(1, layers)], format, mipLevelCount: mips, usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST });
  }

  /** All material sets as two families of arrays (2048 and 1024 texels), plus the parameter table for world.wgsl. */
  /** With `quick`, everything starts from a small first tier; `finish` brings the full images afterwards. */
  async materials(base: string, scale = 1, quick = false): Promise<MaterialSet> {
    const index = (await (await fetch(`${base}/materials.json`)).json()) as { materials: MaterialRow[]; details: string[]; detailTiles: Record<string, number>; tint: Record<string, [number, number, number][]>; decals: Record<string, DecalKind>; leaves: Record<string, DecalKind> };
    const { materials, details } = index;
    const relief = materials.filter((m) => m.relief);
    const families = [materials.filter((m) => m.res > 1024), materials.filter((m) => m.res <= 1024)];
    const arrays: GPUTexture[] = [];
    const table = new Float32Array(materials.length * 12);
    const hues: number[] = [];
    const work: Promise<void>[] = [];
    /** Loads images, compresses them into the given arrays. */
    const add = (urls: [string, 'mipColor' | 'mipSurface'][], size: number, jobs: Parameters<TextureLoader['compress']>[2], layer: number): void => {
      const put = async (folder: string, pause?: () => Promise<void>): Promise<void> => {
        const mips = jobs[0]!.array.mipLevelCount;
        const bitmaps = await Promise.all(urls.map(async ([u]) => this.sized(await image(`${folder}/${u}`), size)));
        const sources = bitmaps.map((b, i) => ({ texture: this.uploadBitmap(b, mips), mip: urls[i]![1] }));
        for (const b of bitmaps) b.close();
        await this.compress(sources, size, jobs, layer, pause);
      };
      work.push(put(quick ? `${base}/low` : base));
      if (quick) this.later.push(() => put(base, nextFrame));
    };
    const trio = (label: string, size: number, layers: number): [GPUTexture, GPUTexture, GPUTexture] => {
      const mips = Math.log2(size) + 1;
      return [this.array(`color ${label}`, size, layers, 'bc7-rgba-unorm', mips), this.array(`normal ${label}`, size, layers, 'bc5-rg-unorm', mips), this.array(`surface ${label}`, size, layers, 'bc5-rg-unorm', mips)];
    };
    const jobs = ([color, normal, surface]: GPUTexture[]): Parameters<TextureLoader['compress']>[2] => [
      { array: color!, encoding: 'bc7', src: 0, kind: 0 }, { array: normal!, encoding: 'bc5', src: 1, kind: 0 }, { array: surface!, encoding: 'bc5', src: 1, kind: 1 }];
    families.forEach((rows, family) => {
      const size = (family === 0 ? 2048 : 1024) * scale;
      const set = trio(String(size), size, rows.length);
      arrays.push(...set);
      rows.forEach((m, layer) => {
        const tint = (m.tint && index.tint[m.name]) || [];
        const flags = (m.stochastic ? 1 : 0) | (m.metalMask ? 2 : 0) | (m.tint ? 4 : 0) | (m.surface === 'fabric' || m.surface === 'foliage' ? 8 : 0);
        table.set([1 / m.tile, layer, family, flags, m.metal, m.streak, m.detail ? details.indexOf(m.detail) : -1, relief.indexOf(m), m.heightRange, 1 / (index.detailTiles[m.detail ?? ''] ?? 0.5), hues.length / 4, tint.length], m.id * 12);
        for (const c of tint) hues.push(...c, 1);
        add([[`${m.name}.color.avif`, 'mipColor'], [`${m.name}.surface.avif`, 'mipSurface']], size, jobs(set), layer);
      });
    });
    const fine = 1024 * scale;
    const detail: [GPUTexture, GPUTexture] = [this.array('detail normals', fine, details.length, 'bc5-rg-unorm', Math.log2(fine) + 1), this.array('detail tones', fine, details.length, 'bc5-rg-unorm', Math.log2(fine) + 1)];
    // Plain averaging is right for detail and relief: they fade out long before their mips matter.
    details.forEach((n, layer) => add([[`detail.${n}.avif`, 'mipColor']], fine, [{ array: detail[0], encoding: 'bc5', src: 0, kind: 0 }, { array: detail[1], encoding: 'bc5', src: 0, kind: 1 }], layer));
    const deep = 2048 * scale;
    const reliefs = this.array('relief', deep, relief.length, 'bc5-rg-unorm', Math.log2(deep) + 1);
    relief.forEach((m, layer) => add([[`${m.name}.relief.avif`, 'mipColor']], deep, [{ array: reliefs, encoding: 'bc5', src: 0, kind: 0 }], layer));
    const atlas = trio('decals', 4096 * scale, 2);
    ['decals', 'signs'].forEach((page, layer) => add([[`${page}.color.avif`, 'mipColor'], [`${page}.surface.avif`, 'mipSurface']], 4096 * scale, jobs(atlas), layer));
    const leaves = trio('leaves', 2048 * scale, 1);
    add([['leafcards.color.avif', 'mipColor'], ['leafcards.surface.avif', 'mipSurface']], 2048 * scale, jobs(leaves), 0);
    await Promise.all(work);
    if (quick) this.later.push(async () => atlas[1].destroy());
    else atlas[1].destroy();
    return { arrays, details: detail, reliefs, decals: [atlas[0], atlas[2]], decalKinds: index.decals, leaves, leafKinds: index.leaves, table: this.gpu.upload('materials', table, GPUBufferUsage.STORAGE), tints: this.gpu.upload('tints', Float32Array.from(hues.length ? hues : [1, 1, 1, 1]), GPUBufferUsage.STORAGE) };
  }

  /**
   * The two images of one moving object as plain textures with mips: colour (square root of albedo), normal (xy), and a
   * mask whose red is roughness and whose green is the alpha of the colour image. Sources are square powers of two.
   */
  async object(base: string): Promise<{ color: GPUTexture; normal: GPUTexture; mask: GPUTexture }> {
    const [c, s] = await Promise.all([image(`${base}.color.avif`), image(`${base}.surface.avif`)]);
    const size = c.width;
    const mips = Math.log2(size) + 1;
    if (!Number.isInteger(mips) || c.height !== size || s.width !== size) throw new Error(`${base}: images must be square, equal and a power of two`);
    const out = {
      color: this.array(`${base} color`, size, 1, 'bc7-rgba-unorm', mips),
      normal: this.array(`${base} normal`, size, 1, 'bc5-rg-unorm', mips),
      mask: this.array(`${base} mask`, size, 1, 'bc5-rg-unorm', mips),
    };
    await this.compress([{ texture: this.uploadBitmap(c, mips), mip: 'mipColor' }, { texture: this.uploadBitmap(s, mips), mip: 'mipSurface' }], size, [
      { array: out.color, encoding: 'bc7', src: 0, kind: 0 }, { array: out.normal, encoding: 'bc5', src: 1, kind: 0 }, { array: out.mask, encoding: 'bc5', src: 1, kind: 1 }], 0);
    c.close();
    s.close();
    return out;
  }

  /** One tiling image with mips, uncompressed. */
  async plain(url: string): Promise<GPUTexture> {
    const b = await image(url);
    const mips = Math.log2(b.width) + 1;
    const t = this.uploadBitmap(b, mips);
    const encoder = this.gpu.device.createCommandEncoder();
    const trash: GPUBuffer[] = [];
    const blocks = this.gpu.buffer('unused', 16, GPUBufferUsage.STORAGE);
    const view = (m: number): GPUTextureView => t.createView({ baseMipLevel: m, mipLevelCount: 1 });
    for (let m = 1; m < mips; m++) this.run(encoder, 'mipColor', [Math.max(1, b.width >> m), Math.max(1, b.width >> m)], view(m - 1), view(m - 1), view(m), blocks, 0, trash);
    this.gpu.device.queue.submit([encoder.finish()]);
    void this.gpu.device.queue.onSubmittedWorkDone().then(() => [...trash, blocks].forEach((x) => x.destroy()));
    b.close();
    return t;
  }

  /** An image as it is, for one use. */
  upload(bitmap: ImageBitmap): GPUTexture {
    const t = this.uploadBitmap(bitmap, 1);
    bitmap.close();
    return t;
  }

  /** Compresses an image into one place of a BC7 array. Sizes and places are multiples of four. */
  tile(bitmap: ImageBitmap, array: GPUTexture, [x, y, layer]: [number, number, number]): void {
    const { device } = this.gpu;
    const { width, height } = bitmap;
    const src = this.upload(bitmap);
    const stride = rowOfBlocks(width);
    const blocks = this.gpu.buffer('blocks', stride * (height / 4) * 16, GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC);
    const unused = this.gpu.target('unused', 1, 1, 'rgba8unorm', { storage: true });
    const trash: GPUBuffer[] = [blocks];
    const encoder = device.createCommandEncoder({ label: 'light tile' });
    this.run(encoder, 'bc7', [width, height], src.createView(), src.createView(), unused.createView(), blocks, 0, trash);
    encoder.copyBufferToTexture({ buffer: blocks, bytesPerRow: stride * 16, rowsPerImage: height / 4 }, { texture: array, origin: [x, y, layer] }, [width, height]);
    device.queue.submit([encoder.finish()]);
    void device.queue.onSubmittedWorkDone().then(() => [src, unused, ...trash].forEach((t) => t.destroy()));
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
