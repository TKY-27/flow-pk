/**
 * The city's baked light on the GPU: one tile per chunk in an atlas, probe zones in a 3D texture, reflection probes in an array.
 * Places are fixed when the world opens; the files arrive nearest first and every one is used as soon as it is there. A cell
 * table tells shaders which zones and reflections matter at a point, so their number costs memory but no time.
 * File formats: pipeline/bake/finish.py.
 */
import { fetchAsset } from '../core/fetch';
import type { Bound, Gpu } from './gpu';
import type { Triple } from './pack';
import type { TextureLoader } from './textures';
import type { World, WorldFile } from './world';
import prefilterCode from './wgsl/prefilter.wgsl?raw';

interface Box { min: Triple; max: Triple }
export interface LightFile {
  version: number;
  /** `size` and `rect` are absent for a chunk without lightmapped surfaces. `copies`: prop instances with light of their own. */
  chunks: Record<string, { size?: [number, number]; rect?: [number, number]; page?: number; copies: number }>;
  zones: Record<string, Box & { dims: Triple }>;
  reflections: Record<string, Box & { pos: Triple }>;
}

const PAGE = 2048;
const CELL = 16;
/** Probe texture: columns of 16 x 96 texels in x and z, filled along y. */
const ZONE_WIDTH = 128;
const ZONE_HEIGHT = 128;
const ZONE_DEPTH = 96;
export const MAX_ZONES = 1000;
export const MAX_REFLECTIONS = 300;
const REFLECTION = 512;
const MIPS = 7;
/** Side of a cell of the table, metres, and how many entries of each kind it holds. */
const TABLE_CELL = 10;
const PER_CELL = 4;
const NONE = 0xffff;
/** Metres over which a zone or a reflection fades outside its box; as in the shaders. */
const FADE = 0.8;
const AT_ONCE = 8;
/** Electric light in the zones of rooms and stairs, irradiance / pi. `baked` in world.wgsl adds the same to their walls. */
const LAMPS: Triple = [0.0125, 0.0115, 0.0098];

interface Item {
  box: Box;
  load: () => Promise<void>;
  near: number;
}

const volume = (b: Box): number => (b.max[0] - b.min[0]) * (b.max[1] - b.min[1]) * (b.max[2] - b.min[2]);
const away = (b: Box, p: Triple): number => Math.hypot(...[0, 1, 2].map((k) => Math.max(b.min[k]! - p[k]!, 0, p[k]! - b.max[k]!)));

/** Tiles on square pages, tallest first. Sizes are whole cells. */
export function placeTiles(tiles: readonly { size: readonly [number, number] }[]): { page: number; x: number; y: number }[] {
  const out: { page: number; x: number; y: number }[] = [];
  const pages: { rows: [y: number, height: number, x: number][]; top: number }[] = [];
  for (const i of tiles.map((_, n) => n).sort((a, b) => tiles[b]!.size[1] - tiles[a]!.size[1] || tiles[b]!.size[0] - tiles[a]!.size[0])) {
    const [w, h] = tiles[i]!.size;
    if (w > PAGE || h > PAGE) throw new Error(`A light tile of ${w} x ${h} does not fit a page`);
    let page = 0;
    let row: [number, number, number] | undefined;
    for (; !row; page++) {
      const p = (pages[page] ??= { rows: [], top: 0 });
      row = p.rows.find((r) => r[2] + w <= PAGE && h <= r[1]);
      if (!row && p.top + h <= PAGE) {
        p.rows.push((row = [p.top, h, 0]));
        p.top += h;
      }
    }
    out[i] = { page: page - 1, x: row[2], y: row[0] };
    row[2] += w;
  }
  return out;
}

/** For every cell of a grid the entries that count there, smallest box first. An entry that covers a whole cell hides all larger ones. */
export function cellTable(boxes: readonly (Box | null)[], origin: Triple, dims: Triple): Uint16Array<ArrayBuffer> {
  const out = new Uint16Array(dims[0] * dims[1] * dims[2] * PER_CELL).fill(NONE);
  const filled = new Uint8Array(dims[0] * dims[1] * dims[2]);
  for (const i of boxes.map((_, n) => n).filter((n) => boxes[n]).sort((a, b) => volume(boxes[a]!) - volume(boxes[b]!))) {
    const b = boxes[i]!;
    const [lo, hi] = [0, 1, 2].map((k) => [Math.max(0, Math.floor((b.min[k]! - FADE - origin[k]!) / TABLE_CELL)), Math.min(dims[k]! - 1, Math.floor((b.max[k]! + FADE - origin[k]!) / TABLE_CELL))] as const).reduce<[number[], number[]]>(([l, h], [a, c]) => [[...l, a], [...h, c]], [[], []]);
    for (let z = lo[2]!; z <= hi[2]!; z++) for (let y = lo[1]!; y <= hi[1]!; y++) for (let x = lo[0]!; x <= hi[0]!; x++) {
      const c = x + dims[0] * (y + dims[1] * z);
      if (filled[c]! >= PER_CELL) continue;
      out[c * PER_CELL + filled[c]!++] = i;
      const inside = [x, y, z].every((n, k) => origin[k]! + n * TABLE_CELL >= b.min[k]! - 1e-3 && origin[k]! + (n + 1) * TABLE_CELL <= b.max[k]! + 1e-3);
      if (inside) filled[c] = PER_CELL;
    }
  }
  return out;
}

export class CityLight {
  lightmaps!: GPUTexture;
  directions!: GPUTexture;
  peaks!: GPUTexture;
  probes!: GPUTexture;
  reflections!: GPUTexture;
  zoneCells!: GPUTexture;
  reflectionCells!: GPUTexture;
  /** ProbeZones in common.wgsl. */
  zones!: GPUBuffer;
  /** Probes in probes.wgsl. */
  probeList!: GPUBuffer;
  /** Files still on their way. */
  waiting = 0;

  private zoneBoxes: (Box | null)[] = [];
  private reflectionBoxes: (Box | null)[] = [];
  private grid: { origin: Triple; dims: Triple } = { origin: [0, 0, 0], dims: [1, 1, 1] };
  private queue: Item[] = [];
  private stale = false;
  private opened = 0;
  private readonly prefilterModule: GPUShaderModule;
  private readonly prefilters = new Map<string, GPUComputePipeline>();

  constructor(private readonly gpu: Gpu, private readonly textures: TextureLoader, private readonly world: World, private readonly sky: Triple) {
    this.prefilterModule = gpu.shader('prefilter', prefilterCode);
    this.open('', null, null);
  }

  /** Makes room for a world's light. Without a light file everything is lit by an even sky, so geometry can be reviewed before a bake. */
  open(base: string, file: WorldFile | null, light: LightFile | null): void {
    const { device } = this.gpu;
    for (const t of [this.lightmaps, this.directions, this.peaks, this.probes, this.reflections, this.zoneCells, this.reflectionCells, this.zones, this.probeList]) t?.destroy();
    this.opened++;
    this.queue = [];
    this.waiting = 0;
    const usage = GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST;
    const chunks = (file?.chunks ?? []).flatMap((chunk, index) => {
      const entry = light?.chunks[chunk.id];
      return entry ? [{ chunk, index, entry }] : [];
    });
    const lit = chunks.filter((c) => c.entry.size && this.fits(c.chunk, c.entry.size));
    const places = placeTiles(lit.map((c) => ({ size: c.entry.size! })));
    const pages = Math.max(1, ...places.map((p) => p.page + 1));
    this.lightmaps = device.createTexture({ label: 'lightmaps', size: [PAGE, PAGE, pages], format: 'bc7-rgba-unorm', usage });
    this.directions = device.createTexture({ label: 'light directions', size: [PAGE, PAGE, pages], format: 'bc7-rgba-unorm', usage });
    this.peaks = device.createTexture({ label: 'light peaks', size: [PAGE / CELL, PAGE / CELL, pages], format: 'r16float', usage });
    const tileOf = new Map(lit.map((c, i) => [c.index, places[i]!]));
    if (light) {
      const missing = (file?.chunks ?? []).filter((c) => !light.chunks[c.id] && c.kind !== 'water').length;
      if (missing > 0) console.warn(`${missing} chunks have no light yet; run pipeline/bake/world.sh`);
    }
    for (const c of chunks) this.queue.push({ box: c.chunk, near: 0, load: () => this.loadChunk(`${base}/light/${c.chunk.id}.chunk.bin`, c.index, c.entry, tileOf.get(c.index) ?? null) });

    const zones = Object.entries(light?.zones ?? {});
    if (zones.length > MAX_ZONES) throw new Error(`More than ${MAX_ZONES} probe zones`);
    const slots = this.placeZones(zones.map(([, z]) => z.dims));
    const layers = Math.max(1, ...slots.map((s) => Math.floor(s[2] / ZONE_DEPTH) + 1));
    this.probes = device.createTexture({ label: 'probes', size: zones.length ? [ZONE_WIDTH, ZONE_HEIGHT, ZONE_DEPTH * layers] : [1, 1, 6], dimension: '3d', format: 'rgba16float', usage });
    const table = new Float32Array(12 + MAX_ZONES * 16);
    // The grid over the city is called z…; every other zone is a room.
    const room = (id: string): boolean => !/^z-?\d/.test(id);
    zones.forEach(([id, z], i) => table.set([...z.min, 0, ...z.max, 0, ...z.dims, 0, ...slots[i]!, Number(room(id))], 12 + i * 16));
    this.zoneBoxes = zones.map(() => null);
    zones.forEach(([id, z], i) => this.queue.push({ box: z, near: 0, load: () => this.loadZone(`${base}/light/${id}.zone.bin`, i, z, slots[i]!, room(id) ? LAMPS : [0, 0, 0]) }));

    const reflections = Object.entries(light?.reflections ?? {}).sort((a, b) => volume(a[1]) - volume(b[1]));
    if (reflections.length > MAX_REFLECTIONS) throw new Error(`More than ${MAX_REFLECTIONS} reflection probes`);
    // The last layer is an even sky for places no probe covers yet.
    this.reflections = device.createTexture({ label: 'reflections', size: [REFLECTION, REFLECTION, reflections.length + 1], format: 'rgb9e5ufloat', mipLevelCount: MIPS, usage });
    this.fillSky(reflections.length);
    const list = new Float32Array(12 + MAX_REFLECTIONS * 12);
    reflections.forEach(([, r], i) => list.set([...r.pos, 0, ...r.min, 0, ...r.max, 0], 12 + i * 12));
    this.reflectionBoxes = reflections.map(() => null);
    reflections.forEach(([id, r], i) => this.queue.push({ box: r, near: 0, load: () => this.loadReflection(`${base}/light/${id}.reflection.bin`, i, r) }));

    const all = [...zones, ...reflections].map(([, b]) => b as Box);
    const origin = (all.length ? [0, 1, 2].map((k) => Math.floor((Math.min(...all.map((b) => b.min[k]!)) - 1) / TABLE_CELL) * TABLE_CELL) : [0, 0, 0]) as Triple;
    const dims = (all.length ? [0, 1, 2].map((k) => Math.ceil((Math.max(...all.map((b) => b.max[k]!)) + 1 - origin[k]!) / TABLE_CELL)) : [1, 1, 1]) as Triple;
    this.grid = { origin, dims };
    const head = [...origin, TABLE_CELL, ...dims, 0];
    table.set([...head, this.probes.width, this.probes.height, this.probes.depthOrArrayLayers, 0]);
    list.set(head);
    this.zones = this.gpu.upload('probe zones', table, GPUBufferUsage.UNIFORM);
    this.probeList = this.gpu.upload('reflection probes', list, GPUBufferUsage.UNIFORM);
    const cells = (label: string): GPUTexture => device.createTexture({ label, size: dims, dimension: '3d', format: 'rgba16uint', usage });
    this.zoneCells = cells('probe cells');
    this.reflectionCells = cells('reflection cells');
    this.writeCells();
    this.writeFallback();
    this.waiting = this.queue.length;
  }

  /** Starts loading, nearest to `eyes` first. Resolves when everything within `radius` metres of them is there. */
  async load(eyes: readonly Triple[] = [], radius = Infinity, seen: (box: Box) => boolean = () => true, rest?: Promise<unknown>): Promise<void> {
    const mine = this.opened;
    for (const q of this.queue) q.near = eyes.length ? Math.min(...eyes.map((e) => away(q.box, e))) : 0;
    this.queue.sort((a, b) => a.near - b.near);
    const first = new Set(this.queue.filter((q) => q.near <= radius && (q.near < 20 || seen(q.box))));
    this.queue.sort((a, b) => Number(first.has(b)) - Number(first.has(a)));
    let needed = first.size;
    await new Promise<void>((resolve) => {
      if (needed === 0) resolve();
      const work = async (): Promise<void> => {
        for (let q = this.queue.shift(); q && mine === this.opened; q = this.queue.shift()) {
          if (!first.has(q)) await rest;
          await q.load().catch((error: unknown) => console.warn(error instanceof Error ? error.message : String(error)));
          if (mine !== this.opened) return;
          this.waiting--;
          if (first.has(q) && --needed === 0) {
            this.update();
            resolve();
          }
        }
      };
      for (let i = 0; i < AT_ONCE; i++) void work();
    });
  }

  /** Once per frame: makes zones and reflections that have arrived visible to the shaders. */
  update(): void {
    if (!this.stale) return;
    this.stale = false;
    this.writeCells();
    this.writeFallback();
  }

  /** Places outside every box take the largest probe there is, or the even sky in the last layer. */
  private writeFallback(): void {
    const largest = this.reflectionBoxes.findLastIndex((b) => b !== null);
    this.gpu.device.queue.writeBuffer(this.probeList, 32, new Float32Array([largest < 0 ? this.reflectionBoxes.length : largest]));
  }

  private fits(chunk: WorldFile['chunks'][number], size: [number, number]): boolean {
    const r = chunk.lightmapRect;
    if (!r || [0, 1].every((k) => Math.ceil(r[k + 2]! / CELL) * CELL === size[k])) return true;
    console.warn(`The light of ${chunk.id} belongs to an older version of its charts; run pipeline/bake/world.sh`);
    return false;
  }

  private placeZones(dims: Triple[]): Triple[] {
    const across = ZONE_WIDTH / 16;
    const heights: number[] = [];
    const out: Triple[] = [];
    for (const i of dims.map((_, n) => n).sort((a, b) => dims[b]![1] - dims[a]![1])) {
      const h = dims[i]![1];
      let c = heights.findIndex((y) => y + h <= ZONE_HEIGHT);
      if (c < 0) c = heights.push(0) - 1;
      out[i] = [(c % across) * 16, heights[c]!, Math.floor(c / across) * ZONE_DEPTH];
      heights[c]! += h;
    }
    return out;
  }

  private writeCells(): void {
    const { origin, dims } = this.grid;
    for (const [texture, boxes] of [[this.zoneCells, this.zoneBoxes], [this.reflectionCells, this.reflectionBoxes]] as const) {
      this.gpu.device.queue.writeTexture({ texture }, cellTable(boxes, origin, dims), { bytesPerRow: dims[0] * 8, rowsPerImage: dims[1] }, dims);
    }
  }

  private async read<T extends string>(url: string): Promise<{ head: Record<string, unknown>; blob: (name: T) => Uint8Array<ArrayBuffer> }> {
    const data = await (await fetchAsset(url)).arrayBuffer();
    const n = new DataView(data).getUint32(0, true);
    const head = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 4, n))) as Record<string, [number, number]>;
    return { head, blob: (name) => new Uint8Array(data, 4 + n + (head[name]?.[0] ?? 0), head[name]?.[1] ?? 0) };
  }

  private bitmap(data: Uint8Array<ArrayBuffer>): Promise<ImageBitmap> {
    return createImageBitmap(new Blob([data], { type: 'image/avif' }), { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
  }

  private async loadChunk(url: string, index: number, entry: LightFile['chunks'][string], place: { page: number; x: number; y: number } | null): Promise<void> {
    const mine = this.opened;
    const { blob } = await this.read<'image' | 'dir' | 'scale' | 'cubes'>(url);
    const images = place ? await Promise.all([this.bitmap(blob('image')), this.bitmap(blob('dir'))]) : [];
    if (mine !== this.opened) return;
    const chunk = this.world.file!.chunks[index]!;
    if (place) {
      const [w, h] = entry.size!;
      this.textures.tile(images[0]!, this.lightmaps, [place.x, place.y, place.page]);
      this.textures.tile(images[1]!, this.directions, [place.x, place.y, place.page]);
      this.gpu.device.queue.writeTexture({ texture: this.peaks, origin: [place.x / CELL, place.y / CELL, place.page] }, blob('scale'), { bytesPerRow: (w / CELL) * 2 }, [w / CELL, h / CELL]);
      const [x, y] = chunk.lightmapRect ?? entry.rect!;
      const page = this.world.file!.lightmaps[chunk.lightmap]!.size;
      const cell = [place.x, place.y, place.x + w, place.y + h].map((v) => v / CELL) as [number, number, number, number];
      this.world.light(index, place.page, [page / PAGE, page / PAGE, (place.x - x) / PAGE, (place.y - y) / PAGE], cell);
    }
    if (entry.copies > 0) this.world.cubes(chunk.id, new Uint32Array(blob('cubes').slice().buffer));
  }

  private async loadZone(url: string, i: number, z: Box & { dims: Triple }, slot: Triple, lamps: Triple): Promise<void> {
    const mine = this.opened;
    const { blob } = await this.read<'light' | 'sun'>(url);
    if (mine !== this.opened) return;
    const light = new Uint32Array(blob('light').slice().buffer);
    const sun = blob('sun');
    const out = new Uint16Array(light.length * 4);
    for (let n = 0; n < light.length; n++) {
      const w = light[n]!;
      const s = 2 ** ((w >>> 27) - 24);
      out[n * 4] = half((w & 511) * s + lamps[0]);
      out[n * 4 + 1] = half(((w >>> 9) & 511) * s + lamps[1]);
      out[n * 4 + 2] = half(((w >>> 18) & 511) * s + lamps[2]);
      out[n * 4 + 3] = half(sun[n % sun.length]! / 255);
    }
    const [x, y, d] = z.dims;
    this.gpu.device.queue.writeTexture({ texture: this.probes, origin: slot }, out, { bytesPerRow: x * 8, rowsPerImage: y }, [x, y, d * 6]);
    this.zoneBoxes[i] = z;
    this.stale = true;
  }

  // Reflections ------------------------------------------------------------------------------------------------------

  private fillSky(layer: number): void {
    const { device } = this.gpu;
    const scale = 2 ** -9;
    const word = this.sky.reduce((w, v, k) => w | (Math.min(511, Math.round(v / scale)) << (9 * k)), 15 << 27) >>> 0;
    for (let m = 0; m < MIPS; m++) {
      const s = REFLECTION >> m;
      device.queue.writeTexture({ texture: this.reflections, mipLevel: m, origin: [0, 0, layer] }, new Uint32Array(s * s).fill(word), { bytesPerRow: s * 4 }, [s, s]);
    }
  }

  /** Decodes one probe, convolves it with the GGX lobe, rougher in every mip, and packs it. */
  private async loadReflection(url: string, layer: number, box: Box): Promise<void> {
    const mine = this.opened;
    const { blob } = await this.read<'image' | 'scale'>(url);
    const bitmap = await this.bitmap(blob('image'));
    if (mine !== this.opened) return;
    const { device } = this.gpu;
    const image = this.textures.upload(bitmap);
    const cells = REFLECTION / CELL;
    const peak = device.createTexture({ size: [cells, cells], format: 'r16float', usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST });
    device.queue.writeTexture({ texture: peak }, blob('scale'), { bytesPerRow: cells * 2 }, [cells, cells]);
    const usage = GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.STORAGE_BINDING;
    const box_ = device.createTexture({ size: [REFLECTION, REFLECTION], format: 'rgba16float', mipLevelCount: MIPS, usage });
    const lobe = device.createTexture({ size: [REFLECTION, REFLECTION], format: 'rgba16float', mipLevelCount: MIPS, usage });
    const trash: (GPUTexture | GPUBuffer)[] = [image, peak, box_, lobe];
    const encoder = device.createCommandEncoder({ label: 'prefilter' });
    const level = (t: GPUTexture, m: number): GPUTextureView => t.createView({ baseMipLevel: m, mipLevelCount: 1 });
    const run = (entry: string, m: number, src: GPUTextureView, scale: GPUTextureView, dst: GPUTextureView, words: GPUBuffer): void => {
      const s = REFLECTION >> m;
      const params = this.gpu.upload('prefilter', new Float32Array([m / (MIPS - 1), REFLECTION, Math.max(64, s), 0]), GPUBufferUsage.UNIFORM);
      trash.push(params);
      const g: Bound = this.gpu.bind('prefilter', [{ uniform: params }, { sampler: this.gpu.linear }, { tex: src }, { tex: scale }, { store: dst, format: 'rgba16float' }, { write: words }]);
      let pipeline = this.prefilters.get(entry);
      if (!pipeline) this.prefilters.set(entry, (pipeline = this.gpu.compute(entry, this.prefilterModule, entry, [g])));
      const pass = encoder.beginComputePass({ label: entry });
      pass.setPipeline(pipeline);
      pass.setBindGroup(0, g.group);
      pass.dispatchWorkgroups(Math.ceil(s / 8), Math.ceil(s / 8));
      pass.end();
    };
    const none = this.gpu.buffer('unused', 16, GPUBufferUsage.STORAGE);
    const nowhere = device.createTexture({ size: [1, 1], format: 'rgba16float', usage });
    trash.push(none, nowhere);
    run('decode', 0, image.createView(), peak.createView(), level(box_, 0), none);
    for (let m = 1; m < MIPS; m++) run('shrink', m, level(box_, m - 1), peak.createView(), level(box_, m), none);
    for (let m = 1; m < MIPS; m++) run('convolve', m, box_.createView(), peak.createView(), level(lobe, m), none);
    for (let m = 0; m < MIPS; m++) {
      const s = REFLECTION >> m;
      const stride = Math.max(64, s);
      const words = this.gpu.buffer('packed reflection', stride * s * 4, GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC);
      trash.push(words);
      run('encode', m, level(m === 0 ? box_ : lobe, m), peak.createView(), nowhere.createView(), words);
      encoder.copyBufferToTexture({ buffer: words, bytesPerRow: stride * 4, rowsPerImage: s }, { texture: this.reflections, mipLevel: m, origin: [0, 0, layer] }, [s, s]);
    }
    device.queue.submit([encoder.finish()]);
    void device.queue.onSubmittedWorkDone().then(() => trash.forEach((t) => t.destroy()));
    this.reflectionBoxes[layer] = box;
    this.stale = true;
  }
}

const float = new Float32Array(1);
const bits = new Uint32Array(float.buffer);
/** Half-precision bits of a value from 0 to 65504. */
export function half(v: number): number {
  float[0] = v;
  const e = (bits[0]! >>> 23) - 112;
  if (e <= 0) return Math.round(v * 2 ** 24);
  return Math.min(0x7bff, (e << 10) + Math.round((bits[0]! & 0x7fffff) / 8192));
}
