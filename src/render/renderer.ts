/**
 * The FlowPK renderer. Static world: GPU-culled clusters with path-traced light. Moving objects: ordinary three.js
 * meshes added to `dynamic`. Both land in one G-buffer and are lit together. See docs/render.md.
 */
import * as THREE from 'three/webgpu';
import type { App, GpuTimer } from '../core/app';
import { fetchAsset } from '../core/fetch';
import { Gpu, type Bound } from './gpu';
import { DepthOfField } from './dof';
import { DynamicPass } from './dynamic';
import { CityLight, type LightFile } from './light';
import { Effects } from './effects';
import { MOVING_SIZE, SunShadows } from './shadows';
import { TextureLoader, noiseTexture, type DecalKind, type MaterialSet } from './textures';
import { World, frustumPlanes, instanceMatrix, type PlacedDecal, type Triple, type WorldFile } from './world';
import aoCode from './wgsl/ao.wgsl?raw';
import cameraCode from './wgsl/camera.wgsl?raw';
import forwardCode from './wgsl/forward.wgsl?raw';
import geometryCode from './wgsl/geometry.wgsl?raw';
import { ClearPass } from './clear';
import fleshCode from './wgsl/flesh.wgsl?raw';
import lightingCode from './wgsl/lighting.wgsl?raw';
import probeCode from './wgsl/probes.wgsl?raw';
import pyramidCode from './wgsl/pyramid.wgsl?raw';
import reflectCode from './wgsl/reflect.wgsl?raw';
import shadowCode from './wgsl/shadow.wgsl?raw';
import temporalCode from './wgsl/temporal.wgsl?raw';
import worldCode from './wgsl/world.wgsl?raw';

export interface Quality {
  /** Rendered pixels per output pixel along one axis. */
  scale: number;
  /** Lets the renderer lower `scale` down to this to hold the frame budget; equal to `scale` to switch it off. */
  minScale: number;
  shadowSize: 1024 | 2048 | 4096;
  textureScale: 0.5 | 1;
  ambientOcclusion: boolean;
  screenReflections: boolean;
  motionBlur: boolean;
  occlusionCulling: boolean;
  /** Factor on distances when a level of detail is chosen: at 0.5 the finer one lasts twice as far. */
  detail: number;
}

export const QUALITY: Record<'low' | 'medium' | 'high' | 'ultra', Quality> = {
  low: { scale: 0.58, minScale: 0.5, shadowSize: 1024, textureScale: 0.5, ambientOcclusion: false, screenReflections: false, motionBlur: false, occlusionCulling: true, detail: 1 },
  medium: { scale: 0.72, minScale: 0.55, shadowSize: 2048, textureScale: 0.5, ambientOcclusion: true, screenReflections: false, motionBlur: true, occlusionCulling: true, detail: 0.75 },
  high: { scale: 0.85, minScale: 0.62, shadowSize: 2048, textureScale: 1, ambientOcclusion: true, screenReflections: true, motionBlur: true, occlusionCulling: true, detail: 0.55 },
  ultra: { scale: 1, minScale: 1, shadowSize: 4096, textureScale: 1, ambientOcclusion: true, screenReflections: true, motionBlur: true, occlusionCulling: true, detail: 0.45 },
};

/** Everything that makes the image look filmed. Each part can be switched off on its own. */
export interface Optics {
  /** Barrel distortion of the lens; 0 is a perfect rectilinear lens. */
  distortion: number;
  /** Shutter time in seconds; 0 disables motion blur. */
  shutter: number;
  glare: number;
  noise: number;
  sharpen: number;
  vignette: number;
  fringe: number;
  /** Stops added to the meter's choice. */
  exposureBias: number;
  autoExposure: boolean;
  /** Fixed exposure in stops around that of a sunlit roof, at once and without the meter. Null or absent leaves it to the meter. */
  exposure?: number | null;
  /**
   * Depth of field, for cinematics: metres to what is sharp, and the f-number of a full-frame lens with the camera's field of view.
   * Without both it is off and costs nothing.
   */
  focus?: number | null;
  aperture?: number | null;
  /** Fade to black after everything else, 0 to 1. Exact to the frame. */
  fade?: number;
  /** Local tone mapping: how far regions much darker or brighter than the metered level are pulled towards it. */
  local: number;
}

export const ACTION_CAMERA: Optics = { distortion: 0.055, shutter: 1 / 160, glare: 0.012, noise: 0.28, sharpen: 0.5, vignette: 0.16, fringe: 0.7, exposureBias: 0, autoExposure: true, local: 0.34 };
export const PLAIN_CAMERA: Optics = { distortion: 0, shutter: 0, glare: 0, noise: 0, sharpen: 0, vignette: 0, fringe: 0, exposureBias: 0, autoExposure: true, local: 0 };

export type DebugView = 'none' | 'albedo' | 'normal' | 'irradiance' | 'occlusion' | 'roughness' | 'reflection' | 'bakedSun' | 'lightmap' | 'direction' | 'weathering';
const DEBUG: DebugView[] = ['none', 'albedo', 'normal', 'irradiance', 'occlusion', 'roughness', 'reflection', 'bakedSun', 'lightmap', 'direction', 'weathering'];

const FORWARD = `${shadowCode}\n${probeCode}\n${geometryCode}\n${forwardCode}`;
const FRAME_BYTES = 5 * 64 + 4 * 16 + 3 * 16 + 4 * 16;
const NEAR = 0.04;
const CLEAR_MOTION = 8;
/** Vertical field of view that LOD distances in world.json are chosen for, degrees. */
const PLAY_FOV = 74;
const OUTPUT_SIZED = new Set(['resolved', 'seen', 'velocity', 'tiles', 'blurred', 'bloomDown', 'bloomUp', 'grid']);

interface SkyFile {
  sky: [number, number];
  aerial: [number, number, number];
  sunDirection: [number, number, number];
  sunIrradiance: [number, number, number];
  skyIrradiance: [number, number, number];
  groundRadiance: [number, number, number];
  sunAngularRadius: number;
}

interface Targets {
  width: number;
  height: number;
  outWidth: number;
  outHeight: number;
  albedo: GPUTexture;
  normal: GPUTexture;
  light: GPUTexture;
  extra: GPUTexture;
  motion: GPUTexture;
  depth: GPUTexture;
  pyramid: GPUTexture;
  aoHalf: GPUTexture;
  ao: GPUTexture;
  reflection: GPUTexture;
  lit: GPUTexture;
  resolved: [GPUTexture, GPUTexture];
  seen: [GPUTexture, GPUTexture];
  velocity: GPUTexture;
  tiles: [GPUTexture, GPUTexture];
  blurred: GPUTexture;
  bloomDown: GPUTexture[];
  bloomUp: GPUTexture[];
  grid: [GPUTexture, GPUTexture];
}

/** Fills the world with meshes. The default loads everything; src/world/stream.ts loads what the view needs. */
export type MeshLoader = (world: World, base: string, file: WorldFile, onProgress?: (done: number, total: number) => void) => Promise<void>;

/** Places to begin at, which light they need at once, and what the remaining light waits for. */
export interface Beginning {
  eyes: Triple[];
  seen?: Parameters<CityLight['load']>[2];
  rest?: Promise<unknown>;
}

export class FlowRenderer {
  readonly gpu: Gpu;
  readonly world: World;
  /** Add three.js meshes here: they get probe light, sun, shadows, reflections and motion vectors. */
  readonly dynamic = new THREE.Scene();
  readonly effects: Effects;
  /** Panes, rotors and beams that belong to moving objects. */
  clear!: ClearPass;
  readonly textures: TextureLoader;
  quality: Quality;
  optics: Optics = { ...ACTION_CAMERA };
  debugView: DebugView = 'none';
  /** Seconds since start as seen by water and wind; set by the game so slow motion slows them too. */
  time = 0;
  scale: number;
  /** What distances were multiplied with in the last frame to choose detail levels: below 1 for a long lens. */
  lodScale = 1;
  sunDirection = new THREE.Vector3();
  /** Millions of dependent multiply-adds added to every frame, to prove that the timings respond. */
  plantedLoad = 0;
  readonly timer: GpuTimer;

  private shadows!: SunShadows;
  private dynamicPass!: DynamicPass;
  private targets: Targets | null = null;
  private readonly frame: GPUBuffer;
  private readonly cameraBuffer: GPUBuffer;
  private readonly meter: GPUBuffer;
  private readonly gridBins: GPUBuffer;
  private readonly context: GPUCanvasContext;
  private readonly canvasFormat: GPUTextureFormat;
  private sky!: SkyFile;
  private assets: Record<string, GPUTexture> = {};
  private materials!: MaterialSet;
  private decals: { buffer: GPUBuffer; count: number } | null = null;
  private cards: { buffer: GPUBuffer; count: number } | null = null;
  private lightScale!: GPUBuffer;
  private light!: CityLight;
  private readonly dof: DepthOfField;
  private skySampler!: GPUSampler;
  private groups: Record<string, Bound> = {};
  private pipes: Record<string, GPUComputePipeline> = {};
  private worldPipes: { opaque: GPURenderPipeline; glass: GPURenderPipeline; dissolve: GPURenderPipeline; glassDissolve: GPURenderPipeline; decals: GPURenderPipeline; cards: GPURenderPipeline } | null = null;
  private presentPipe: GPURenderPipeline | null = null;
  private forward: { glass: GPURenderPipeline; particles: GPURenderPipeline } | null = null;
  private index = 0;
  private cut = true;
  private pyramidValid = false;
  private readonly previous = { viewProj: new THREE.Matrix4(), raster: new THREE.Matrix4(), position: new THREE.Vector3(), lens: [0, 1, 1, 1] };
  private budget = { over: 0, under: 0 };

  private constructor(private readonly app: App, quality: Quality) {
    const backend = app.renderer.backend as unknown as { device: GPUDevice };
    this.gpu = new Gpu(backend.device);
    this.world = new World(this.gpu);
    const { gpu, world } = this;
    this.timer = {
      get onTimings() { return gpu.onTimings; },
      set onTimings(f) { gpu.onTimings = f; },
      drawnTriangles: () => world.drawn.triangles,
      settled: () => gpu.settled(),
    };
    this.effects = new Effects(this.gpu);
    this.textures = new TextureLoader(this.gpu);
    this.quality = quality;
    this.scale = quality.scale;
    this.frame = this.gpu.buffer('frame', FRAME_BYTES, GPUBufferUsage.UNIFORM);
    this.cameraBuffer = this.gpu.buffer('camera', 80, GPUBufferUsage.UNIFORM);
    this.dof = new DepthOfField(this.gpu, this.frame);
    this.meter = this.gpu.buffer('meter', 16, GPUBufferUsage.STORAGE);
    this.gridBins = this.gpu.buffer('tone grid bins', 56 * 32 * 24 * 8, GPUBufferUsage.STORAGE);
    this.canvasFormat = navigator.gpu.getPreferredCanvasFormat();
    const context = app.renderer.domElement.getContext('webgpu') as GPUCanvasContext | null;
    if (!context) throw new Error('The canvas has no WebGPU context');
    this.context = context;
    context.configure({ device: backend.device, format: this.canvasFormat, alphaMode: 'opaque' });
  }

  /** `quick` starts with small textures; call `finishTextures()` when there is time. */
  static async create(app: App, quality: Quality = QUALITY.high, quick = false): Promise<FlowRenderer> {
    const r = new FlowRenderer(app, quality);
    await r.init(quick);
    return r;
  }

  private async init(quick: boolean): Promise<void> {
    const { gpu } = this;
    const { device } = gpu;
    this.sky = (await (await fetchAsset('/assets/sky/sky.json')).json()) as SkyFile;
    const [skyData, airData, materials] = await Promise.all([
      fetchAsset('/assets/sky/sky.bin').then((r) => r.arrayBuffer()),
      fetchAsset('/assets/sky/aerial.bin').then((r) => r.arrayBuffer()),
      this.textures.materials('/assets/textures', this.quality.textureScale, quick),
    ]);
    const usage = GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST;
    const [sw, sh] = this.sky.sky;
    this.assets.sky = device.createTexture({ label: 'sky', size: [sw, sh], format: 'rgb9e5ufloat', usage });
    device.queue.writeTexture({ texture: this.assets.sky }, skyData, { bytesPerRow: sw * 4 }, [sw, sh]);
    const [aw, ah, ad] = this.sky.aerial;
    this.assets.air = device.createTexture({ label: 'aerial', size: [aw, ah, ad], dimension: '3d', format: 'rgba16float', usage });
    device.queue.writeTexture({ texture: this.assets.air }, airData, { bytesPerRow: aw * 8, rowsPerImage: ah }, [aw, ah, ad]);
    this.assets.noise = noiseTexture(gpu);
    this.materials = materials;
    this.sunDirection.set(...this.sky.sunDirection);
    this.shadows = new SunShadows(gpu, this.world, this.sunDirection, this.quality.shadowSize);
    this.dynamicPass = new DynamicPass(this.app.renderer, gpu, this.dynamic, MOVING_SIZE);
    this.clear = new ClearPass(gpu, () => this.dynamicPass.shadowMap);
    this.skySampler = device.createSampler({ magFilter: 'linear', minFilter: 'linear', mipmapFilter: 'linear', addressModeU: 'repeat', addressModeV: 'repeat' });
    this.light = new CityLight(gpu, this.textures, this.world, this.sky.skyIrradiance.map((v) => v / Math.PI) as Triple);
    // Stand-ins until a world is loaded.
    this.setLight(null);
  }

  /**
   * Loads a world folder: world.json, chunk meshes, light. Replaces the current one. With `eyes` it waits only for the light within
   * 250 m of them, and of that only what `seen` accepts; everything else is asked for after `rest`.
   */
  async loadWorld(base: string, onProgress?: (done: number, total: number) => void, copies = 0, meshes: MeshLoader = (world, ...rest) => world.load(...rest), { eyes, seen, rest }: Beginning = { eyes: [] }): Promise<void> {
    const file = (await (await fetchAsset(`${base}/world.json`)).json()) as WorldFile;
    const light = await fetchAsset(`${base}/light.json`).then(async (r) => (await r.json()) as LightFile, (error: unknown) => {
      console.warn(`${error instanceof Error ? error.message : String(error)}. Showing flat placeholder light; see "Bake" in docs/render.md.`);
      return null;
    });
    // Scale test: repeat the largest chunk further east.
    const widest = file.chunks.toSorted((a, b) => b.max[0] - b.min[0] - (a.max[0] - a.min[0]))[0];
    for (let i = 1; i <= copies && widest; i++) file.chunks.push({ ...widest, id: `${widest.id}-${i}`, offset: [i * 1700, 0, 0] });
    const known = light?.version === 2 ? light : null;
    if (light && !known) console.warn('light.json is from an older bake; run pipeline/bake/world.sh');
    const loading = meshes(this.world, base, file, onProgress);
    this.light.open(base, file, known);
    await Promise.all([loading, this.light.load(eyes, eyes.length ? 250 : Infinity, seen, rest)]);
    this.setLight(file);
    this.shadows.invalidate();
    this.cut = true;
  }

  /** Packs placed quads for the shaders: centre or stem, right, up, atlas rect; `extra` fills the spare value. */
  private placeCards(list: PlacedDecal[], kinds: Record<string, DecalKind>, extra: (d: PlacedDecal, kind: DecalKind) => number): Float32Array<ArrayBuffer> {
    const out = new Float32Array(Math.max(1, list.length) * 16);
    const [right, up, normal] = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
    list.forEach((d, i) => {
      const kind = kinds[d.name];
      if (!kind) throw new Error(`world.json places unknown "${d.name}"; is public/assets/textures packed?`);
      normal.set(...d.normal).normalize();
      up.set(...d.up);
      right.crossVectors(up, normal).normalize();
      up.crossVectors(normal, right);
      const size = d.size ?? kind.size;
      const r = kind.rect;
      out.set([...d.pos, size[0], right.x, right.y, right.z, size[1], up.x, up.y, up.z, extra(d, kind), ...(d.flip ? [r[0] + r[2], r[1], -r[2], r[3]] : r)], i * 16);
    });
    return out;
  }

  private setLight(file: WorldFile | null): void {
    const scale = new Float32Array(16);
    scale.set(this.sky.skyIrradiance.map((v) => v / Math.PI), 4);
    scale.set(this.sky.groundRadiance, 8);
    this.lightScale = this.gpu.upload('light scale', scale, GPUBufferUsage.STORAGE);
    const decals = [...(file?.decals ?? []), ...(file?.signs ?? [])];
    this.decals = { buffer: this.gpu.upload('decals', this.placeCards(decals, this.materials.decalKinds, (d, kind) => Math.min(d.opacity ?? 1, 1) + 2 * kind.page), GPUBufferUsage.STORAGE), count: decals.length };
    const cards = [...(file?.cards ?? [])];
    for (const it of file?.instances ?? []) {
      const local = file!.props?.[it.prop]?.cards;
      if (!local) continue;
      const m = instanceMatrix(it);
      const turn = new THREE.Matrix3().setFromMatrix4(m);
      const s = it.scale ?? 1;
      for (const c of local) {
        const at = (v: PlacedDecal['pos'], f: (x: THREE.Vector3) => THREE.Vector3): PlacedDecal['pos'] => f(new THREE.Vector3(...v)).toArray();
        const size = c.size ?? this.materials.leafKinds[c.name]?.size ?? [0.3, 0.4];
        cards.push({ ...c, pos: at(c.pos, (v) => v.applyMatrix4(m)), normal: at(c.normal, (v) => v.applyMatrix3(turn)), up: at(c.up, (v) => v.applyMatrix3(turn)), size: [size[0] * s, size[1] * s] });
      }
    }
    let random = 0.37;
    this.cards = { buffer: this.gpu.upload('leaf cards', this.placeCards(cards, this.materials.leafKinds, (_, kind) => (kind.anchor === 'panel' ? -1 : (random = (random + 0.61803399) % 1))), GPUBufferUsage.STORAGE), count: cards.length };
    this.shadows?.setCards(this.cards.buffer, cards.length, this.materials.leaves[2]);
    this.groups = {};
    this.worldPipes = null;
    this.targets = null;
  }

  private build(width: number, height: number, outWidth: number, outHeight: number): Targets {
    const { gpu } = this;
    // Dynamic resolution changes only the internal size. Everything at output size, history above all, lives on.
    const old = this.targets;
    const keep = old !== null && old.outWidth === outWidth && old.outHeight === outHeight;
    if (old) for (const [name, t] of Object.entries(old)) if (typeof t === 'object' && !(keep && OUTPUT_SIZED.has(name))) for (const x of [t].flat()) x.destroy();
    const half = (n: number, k = 1): number => Math.max(1, Math.ceil(n / 2 ** k));
    const hdr: GPUTextureFormat = 'rgba16float';
    const mips = Math.max(1, Math.floor(Math.log2(Math.max(half(width), half(height)))) + 1);
    const albedo = gpu.target('albedo', width, height, 'rgba8unorm', { attach: true });
    const normal = gpu.target('normal', width, height, 'rgb10a2unorm', { attach: true });
    const light = gpu.target('light', width, height, 'rg11b10ufloat', { attach: true });
    const extra = gpu.target('extra', width, height, 'rgba8unorm', { attach: true });
    const motion = gpu.target('motion', width, height, 'rg16float', { attach: true });
    const depth = gpu.target('depth', width, height, 'depth32float', { attach: true });
    const pyramid = gpu.target('pyramid', half(width), half(height), 'r32float', { storage: true, mipLevelCount: mips });
    const aoHalf = gpu.target('ao half', half(width), half(height), hdr, { storage: true });
    const ao = gpu.target('ao', width, height, hdr, { storage: true });
    const reflection = gpu.target('reflection', width, height, hdr, { storage: true });
    const lit = gpu.target('lit', width, height, hdr, { storage: true, attach: true });
    const t: Targets = {
      outWidth, outHeight,
      ...(keep ? old : {
      resolved: [gpu.target('resolved a', outWidth, outHeight, hdr, { storage: true }), gpu.target('resolved b', outWidth, outHeight, hdr, { storage: true })],
      seen: [gpu.target('seen a', outWidth, outHeight, hdr, { storage: true }), gpu.target('seen b', outWidth, outHeight, hdr, { storage: true })],
      velocity: gpu.target('velocity', outWidth, outHeight, hdr, { storage: true }),
      tiles: [gpu.target('tiles', Math.ceil(outWidth / 16), Math.ceil(outHeight / 16), hdr, { storage: true }), gpu.target('tiles spread', Math.ceil(outWidth / 16), Math.ceil(outHeight / 16), hdr, { storage: true })],
      blurred: gpu.target('blurred', outWidth, outHeight, hdr, { storage: true }),
      bloomDown: Array.from({ length: 6 }, (_, i) => gpu.target(`glare ${i}`, half(outWidth, i + 1), half(outHeight, i + 1), hdr, { storage: true })),
      bloomUp: Array.from({ length: 5 }, (_, i) => gpu.target(`glare up ${i}`, half(outWidth, i + 1), half(outHeight, i + 1), hdr, { storage: true })),
      grid: [0, 1].map(() => gpu.device.createTexture({ label: 'tone grid', size: [56, 32, 24], dimension: '3d', format: hdr, usage: GPUTextureUsage.STORAGE_BINDING | GPUTextureUsage.TEXTURE_BINDING })) as [GPUTexture, GPUTexture],
      }),
      width, height, albedo, normal, light, extra, motion, depth, pyramid, aoHalf, ao, reflection, lit,
    };
    this.targets = t;
    this.pyramidValid = false;
    if (!keep) this.cut = true;
    this.bindTargets(t);
    this.dynamicPass.attach([t.albedo, t.normal, t.light, t.extra, t.motion], t.depth, width, height);
    return t;
  }

  private bindTargets(t: Targets): void {
    const { gpu, assets: a, light: l } = this;
    const g = this.groups;
    const compute = GPUShaderStage.COMPUTE;
    const v = (x: GPUTexture, d?: GPUTextureViewDescriptor): GPUTextureView => x.createView(d);
    const [ca, na, sa, cb, nb, sb] = this.materials.arrays.map((x) => v(x, { dimension: '2d-array' })) as [GPUTextureView, GPUTextureView, GPUTextureView, GPUTextureView, GPUTextureView, GPUTextureView];
    const arr = { dim: '2d-array' as const };
    const dep = { type: 'depth' as const };
    const cells = { type: 'uint' as const, dim: '3d' as const };
    g.world = gpu.bind('world', [
      { uniform: this.frame }, { sampler: gpu.repeat }, { sampler: gpu.linear }, { read: this.materials.table, at: GPUShaderStage.FRAGMENT },
      { tex: ca, ...arr }, { tex: na, ...arr }, { tex: sa, ...arr }, { tex: cb, ...arr }, { tex: nb, ...arr }, { tex: sb, ...arr },
      { tex: v(a.noise!) }, { tex: v(l.lightmaps, { dimension: '2d-array' }), ...arr }, { tex: v(l.directions, { dimension: '2d-array' }), ...arr },
      { read: this.lightScale, at: GPUShaderStage.FRAGMENT }, { uniform: l.zones }, { tex: v(l.probes), dim: '3d' },
      ...[...this.materials.details, this.materials.reliefs, ...this.materials.decals].map((x) => ({ tex: v(x, { dimension: '2d-array' }), ...arr })),
      { read: this.decals!.buffer }, { read: this.materials.tints, at: GPUShaderStage.FRAGMENT }, { tex: v(l.peaks, { dimension: '2d-array' }), ...arr },
      ...this.materials.leaves.map((x) => ({ tex: v(x, { dimension: '2d-array' }), ...arr })), { read: this.cards!.buffer }, { tex: v(l.zoneCells), ...cells },
    ], GPUShaderStage.VERTEX | GPUShaderStage.FRAGMENT);
    g.lightCommon = gpu.bind('light common', [
      { uniform: this.frame }, { sampler: gpu.linear }, { sampler: this.skySampler }, { tex: v(a.sky!) }, { tex: v(a.air!), dim: '3d' }, { tex: v(a.noise!) },
      { uniform: l.zones }, { tex: v(l.probes), dim: '3d' }, { read: this.lightScale }, { tex: v(l.zoneCells), ...cells },
    ], compute);
    g.light = gpu.bind('light', [
      { tex: v(t.albedo) }, { tex: v(t.normal) }, { tex: v(t.light) }, { tex: v(t.extra) }, { tex: v(t.depth), ...dep }, { tex: v(t.ao) }, { tex: v(t.reflection) },
      { tex: v(this.shadows.staticMap, { dimension: '2d-array' }), ...arr, ...dep }, { tex: v(this.dynamicPass.shadowMap, { dimension: '2d-array' }), ...arr, ...dep },
      { sampler: gpu.compare, type: 'comparison' }, { uniform: this.shadows.uniform }, { store: v(t.lit), format: 'rgba16float' },
    ], compute);
    g.reflectCommon = gpu.bind('reflect common', [
      { uniform: this.frame }, { sampler: gpu.linear }, { sampler: this.skySampler }, { tex: v(a.sky!) }, { uniform: l.probeList }, { tex: v(l.reflections, { dimension: '2d-array' }), ...arr }, { tex: v(l.reflectionCells), ...cells },
    ], compute);
    g.ao = gpu.bind('ao', [{ uniform: this.frame }, { tex: v(t.depth), ...dep }, { tex: v(t.normal) }, { tex: v(t.reflection) }, { store: v(t.aoHalf), format: 'rgba16float' }, { store: v(t.lit), format: 'rgba16float' }], compute);
    g.aoUp = gpu.bind('ao up', [{ uniform: this.frame }, { tex: v(t.depth), ...dep }, { tex: v(t.normal) }, { tex: v(t.aoHalf) }, { store: v(t.lit), format: 'rgba16float' }, { store: v(t.ao), format: 'rgba16float' }], compute);
    g.forward = gpu.bind('forward', [
      { uniform: this.frame }, { sampler: this.skySampler }, { sampler: gpu.compare, type: 'comparison' }, { uniform: l.probeList }, { tex: v(l.reflections, { dimension: '2d-array' }), ...arr },
      { uniform: l.zones }, { tex: v(l.probes), dim: '3d' }, { uniform: this.shadows.uniform }, { tex: v(this.shadows.staticMap, { dimension: '2d-array' }), ...arr, ...dep },
      { tex: v(a.noise!) }, { read: this.lightScale }, { tex: v(t.depth), ...dep }, { tex: v(a.air!), dim: '3d' }, { read: this.effects.buffer }, { tex: v(l.zoneCells), ...cells }, { tex: v(l.reflectionCells), ...cells },
    ], GPUShaderStage.VERTEX | GPUShaderStage.FRAGMENT);
    delete g.blurDof;
    delete g.presentDof;
    g.camera = gpu.bind('camera', [{ uniform: this.frame }, { uniform: this.cameraBuffer }, { sampler: gpu.linear }], compute | GPUShaderStage.FRAGMENT);
    for (const i of [0, 1] as const) {
      const now = t.resolved[i];
      const before = t.resolved[1 - i]!;
      g[`reflect${i}`] = gpu.bind('reflect', [{ tex: v(t.normal) }, { tex: v(t.depth), ...dep }, { tex: v(before) }, { store: v(t.reflection), format: 'rgba16float' }], compute);
      g[`temporal${i}`] = gpu.bind('temporal', [
        { uniform: this.frame }, { sampler: gpu.linear }, { tex: v(t.lit) }, { tex: v(t.depth), ...dep }, { tex: v(t.motion) }, { tex: v(before) },
        { store: v(now), format: 'rgba16float' }, { store: v(t.velocity), format: 'rgba16float' },
        { tex: v(t.seen[1 - i]!) }, { store: v(t.seen[i]), format: 'rgba16float' }, { read: this.meter },
      ], compute);
      const cam = (image: GPUTexture, second: GPUTexture, out: GPUTexture): Bound => gpu.bind('camera pass', [{ tex: v(image) }, { tex: v(second) }, { write: this.meter }, { store: v(out), format: 'rgba16float' }], compute);
      g[`expose${i}`] = cam(now, t.velocity, t.blurred);
      g[`tiles${i}`] = cam(now, t.velocity, t.tiles[0]);
      g[`spread${i}`] = cam(now, t.tiles[0], t.tiles[1]);
      g[`blur${i}`] = cam(now, t.tiles[1], t.blurred);
      g[`glare${i}`] = cam(now, t.velocity, t.bloomDown[0]!);
      const present = (image: GPUTexture): Bound => gpu.bind('present', [{ tex: v(image) }, { tex: v(t.bloomUp[0]!) }], GPUShaderStage.FRAGMENT);
      g[`present${i}`] = present(now);
      g[`presentBlur${i}`] = present(t.blurred);
    }
    for (let i = 1; i < 6; i++) g[`down${i}`] = gpu.bind('camera pass', [{ tex: v(t.bloomDown[i - 1]!) }, { tex: v(t.velocity) }, { write: this.meter }, { store: v(t.bloomDown[i]!), format: 'rgba16float' }], compute);
    for (let i = 4; i >= 0; i--) g[`up${i}`] = gpu.bind('camera pass', [{ tex: v(t.bloomDown[i]!) }, { tex: v(i === 4 ? t.bloomDown[5]! : t.bloomUp[i + 1]!) }, { write: this.meter }, { store: v(t.bloomUp[i]!), format: 'rgba16float' }], compute);
    g.velocity = gpu.bind('velocity', [{ tex: v(t.velocity) }], compute);
    g.metered = gpu.bind('metered', [{ read: this.meter }, { tex: v(t.grid[1]), dim: '3d' }], GPUShaderStage.FRAGMENT);
    for (const i of [0, 1] as const) {
      g[`grid${i}`] = gpu.bind('tone grid', [{ write: this.gridBins }, { store: v(t.grid[i]), format: 'rgba16float', dim: '3d' }, { tex: v(t.grid[1 - i]!), dim: '3d' }], compute);
    }
    for (let m = 0; m < t.pyramid.mipLevelCount; m++) {
      const src: GPUTextureView = m === 0 ? v(t.depth) : v(t.pyramid, { baseMipLevel: m - 1, mipLevelCount: 1 });
      g[`pyramid${m}`] = gpu.bind('pyramid', [{ tex: src, type: m === 0 ? 'depth' : 'unfilterable-float' }, { store: v(t.pyramid, { baseMipLevel: m, mipLevelCount: 1 }), format: 'r32float' }], compute);
    }

    if (this.worldPipes) return; // layouts do not depend on the targets
    const cameraModule = gpu.shader('camera', cameraCode);
    const aoModule = gpu.shader('ao', aoCode);
    const pyramidModule = gpu.shader('pyramid', pyramidCode);
    const camPipe = (entry: string): GPUComputePipeline => gpu.compute(entry, cameraModule, entry, [g.camera!, g.expose0!, ...(entry === 'blur' ? [g.velocity!] : [])]);
    this.pipes = {
      light: gpu.compute('light', `${shadowCode}\n${fleshCode}\n${lightingCode}`, 'main', [g.lightCommon, g.light]),
      reflect: gpu.compute('reflect', `${probeCode}\n${reflectCode}`, 'main', [g.reflectCommon, g.reflect0!]),
      aoTrace: gpu.compute('ao trace', aoModule, 'trace', [g.ao]),
      aoUp: gpu.compute('ao upsample', aoModule, 'upsample', [g.aoUp]),
      temporal: gpu.compute('temporal', temporalCode, 'main', [g.temporal0!]),
      pyramidFirst: gpu.compute('pyramid first', pyramidModule, 'first', [g.pyramid0!]),
      pyramid: gpu.compute('pyramid', pyramidModule, 'reduce', [g.pyramid1!]),
      ...Object.fromEntries(['expose', 'tiles', 'spread', 'blur', 'shrink', 'grow'].map((e) => [e, camPipe(e)])),
      ...Object.fromEntries(['splat', 'gather', 'soften'].map((e) => [e, gpu.compute(e, cameraModule, e, [g.camera!, g.down1!, g.grid0!])])),
    };
    const worldModule = gpu.shader('world', `${geometryCode}\n${worldCode}`);
    const layout = gpu.device.createPipelineLayout({ bindGroupLayouts: [g.world.layout, this.world.geometryLayout] });
    const pipe = (label: string, entryPoint: string): GPURenderPipeline => gpu.device.createRenderPipeline({
      label, layout,
      vertex: { module: worldModule, entryPoint: 'vs' },
      fragment: { module: worldModule, entryPoint, targets: [{ format: 'rgba8unorm' }, { format: 'rgb10a2unorm' }, { format: 'rg11b10ufloat' }, { format: 'rgba8unorm' }] },
      primitive: { cullMode: 'back' },
      depthStencil: { format: 'depth32float', depthCompare: 'greater', depthWriteEnabled: true },
    });
    const over: GPUBlendState = { color: { srcFactor: 'src-alpha', dstFactor: 'one-minus-src-alpha' }, alpha: { srcFactor: 'zero', dstFactor: 'one' } };
    const decals = gpu.device.createRenderPipeline({
      label: 'decals', layout,
      vertex: { module: worldModule, entryPoint: 'vsDecal' },
      fragment: { module: worldModule, entryPoint: 'fsDecal', targets: [
        { format: 'rgba8unorm', blend: over, writeMask: GPUColorWrite.RED | GPUColorWrite.GREEN | GPUColorWrite.BLUE },
        { format: 'rgb10a2unorm', blend: over, writeMask: GPUColorWrite.BLUE }, // roughness only
        { format: 'rg11b10ufloat', writeMask: 0 }, { format: 'rgba8unorm', writeMask: 0 },
      ] },
      primitive: { topology: 'triangle-strip', cullMode: 'back' },
      depthStencil: { format: 'depth32float', depthCompare: 'greater', depthWriteEnabled: false },
    });
    this.worldPipes = { opaque: pipe('world', 'fs'), glass: pipe('glass', 'fsGlass'), dissolve: pipe('dissolve', 'fsDissolve'), glassDissolve: pipe('glass dissolve', 'fsGlassDissolve'), decals, cards: gpu.device.createRenderPipeline({
      label: 'leaf cards', layout,
      vertex: { module: worldModule, entryPoint: 'vsCard' },
      fragment: { module: worldModule, entryPoint: 'fsCard', targets: [{ format: 'rgba8unorm' }, { format: 'rgb10a2unorm' }, { format: 'rg11b10ufloat' }, { format: 'rgba8unorm' }] },
      primitive: { topology: 'triangle-strip', cullMode: 'none' },
      depthStencil: { format: 'depth32float', depthCompare: 'greater', depthWriteEnabled: true },
    }) };
    const forwardModule = gpu.shader('forward', FORWARD);
    const seeThrough = (label: string, vs: string, fs: string, topology: GPUPrimitiveTopology, ...more: GPUBindGroupLayout[]): GPURenderPipeline => gpu.device.createRenderPipeline({
      label, layout: gpu.device.createPipelineLayout({ bindGroupLayouts: [g.forward!.layout, ...more] }),
      vertex: { module: forwardModule, entryPoint: vs },
      fragment: { module: forwardModule, entryPoint: fs, targets: [{ format: 'rgba16float', blend: { color: { srcFactor: 'one', dstFactor: 'one-minus-src-alpha' }, alpha: { srcFactor: 'zero', dstFactor: 'one' } } }] },
      primitive: { topology, cullMode: 'none' },
      depthStencil: { format: 'depth32float', depthCompare: 'greater', depthWriteEnabled: false },
    });
    this.forward = {
      glass: seeThrough('clear glass', 'vsGlass', 'fsGlass', 'triangle-list', this.world.geometryLayout),
      particles: seeThrough('particles', 'vsParticle', 'fsParticle', 'triangle-strip'),
    };
    this.presentPipe = gpu.device.createRenderPipeline({
      label: 'present',
      layout: gpu.device.createPipelineLayout({ bindGroupLayouts: [g.camera.layout, g.present0!.layout, g.metered.layout] }),
      vertex: { module: cameraModule, entryPoint: 'screen' },
      fragment: { module: cameraModule, entryPoint: 'present', targets: [{ format: this.canvasFormat }] },
    });
  }

  /** Call after a teleport or a hard cut so no history leaks into the new view. */
  resetHistory(): void {
    this.cut = true;
  }

  /** Call when streamed geometry has arrived. */
  refreshShadows(): void {
    this.shadows.refresh();
  }

  /** Loads the full textures without holding up a frame, then shows them all at once. */
  async finishTextures(): Promise<void> {
    const old = this.materials;
    this.materials = await this.textures.materials('/assets/textures', this.quality.textureScale, false, true);
    if (this.cards) this.shadows.setCards(this.cards.buffer, this.cards.count, this.materials.leaves[2]);
    if (this.targets) this.bindTargets(this.targets);
    await this.gpu.device.queue.onSubmittedWorkDone();
    for (const t of [...old.arrays, ...old.details, old.reliefs, ...old.decals, ...old.leaves]) t.destroy();
    old.table.destroy();
    old.tints.destroy();
  }

  /** Changes the quality while running. Only `textureScale` waits for the next start. */
  setQuality(quality: Quality): void {
    const old = this.quality;
    this.quality = { ...quality, textureScale: old.textureScale };
    if (quality.scale !== old.scale || quality.minScale !== old.minScale) this.scale = quality.scale;
    this.budget = { over: 0, under: 0 };
    if (quality.shadowSize !== old.shadowSize) {
      this.shadows.staticMap.destroy();
      this.shadows = new SunShadows(this.gpu, this.world, this.sunDirection, quality.shadowSize);
      if (this.cards) this.shadows.setCards(this.cards.buffer, this.cards.count, this.materials.leaves[2]);
      if (this.targets) this.bindTargets(this.targets);
    }
  }

  /** Draws one frame. The camera's `fov` is the vertical field of view through the centre of the lens. */
  render(camera: THREE.PerspectiveCamera, dt: number): void {
    const { gpu, app } = this;
    const { device } = gpu;
    const outWidth = Math.max(8, Math.round(app.width * app.pixelRatio));
    const outHeight = Math.max(8, Math.round(app.height * app.pixelRatio));
    const width = Math.max(8, Math.round(outWidth * this.scale));
    const height = Math.max(8, Math.round(outHeight * this.scale));
    let t = this.targets;
    if (!t || t.width !== width || t.height !== height || t.outWidth !== outWidth || t.outHeight !== outHeight) t = this.build(width, height, outWidth, outHeight);

    // --- Camera -------------------------------------------------------------------------------
    const o = this.optics;
    const aspect = outWidth / outHeight;
    const k = o.distortion;
    const center = Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2) * (1 - k);
    const corner = center / (1 - k * (aspect * aspect + 1));
    const lens = [k, center, aspect, corner];
    const lodScale = this.lodScale = Math.min(1.15, center / Math.tan(THREE.MathUtils.degToRad(PLAY_FOV) / 2)) * this.quality.detail;
    const phase = (this.index % 32) + 1;
    const halton = (i: number, b: number): number => { let f = 1, r = 0; for (let n = i; n > 0; n = Math.floor(n / b)) { f /= b; r += f * (n % b); } return r; };
    const jitter = [(halton(phase, 2) - 0.5) / width, (halton(phase, 3) - 0.5) / height] as const;
    const projection = (jx: number, jy: number): THREE.Matrix4 => new THREE.Matrix4().set(
      1 / (corner * aspect), 0, -jx * 2, 0,
      0, 1 / corner, jy * 2, 0,
      0, 0, 0, NEAR,
      0, 0, -1, 0);
    camera.updateMatrixWorld();
    const view = camera.matrixWorld.clone().invert();
    const viewProj = projection(0, 0).multiply(view);
    const raster = projection(jitter[0], jitter[1]).multiply(view);
    const position = new THREE.Vector3().setFromMatrixPosition(camera.matrixWorld);
    const prev = this.previous;
    if (this.cut) {
      prev.viewProj.copy(viewProj);
      prev.raster.copy(raster);
      prev.position.copy(position);
      prev.lens = lens;
    }
    const f = new Float32Array(FRAME_BYTES / 4);
    f.set(viewProj.elements, 0);
    f.set(raster.elements, 16);
    f.set(raster.clone().invert().elements, 32);
    f.set(prev.viewProj.elements, 48);
    f.set(view.elements, 64);
    const e = this.sky.sunIrradiance;
    f.set([
      position.x, position.y, position.z, this.time,
      prev.position.x, prev.position.y, prev.position.z, this.cut ? 0 : this.index,
      this.sunDirection.x, this.sunDirection.y, this.sunDirection.z, Math.cos(this.sky.sunAngularRadius),
      ...e, 1.1,
      width, height, 1 / width, 1 / height,
      outWidth, outHeight, 1 / outWidth, 1 / outHeight,
      jitter[0], jitter[1], corner * aspect, corner,
      ...lens, ...prev.lens,
      this.quality.ambientOcclusion ? 1 : 0, this.quality.screenReflections && !this.cut ? 1 : 0, lodScale, DEBUG.indexOf(this.debugView),
      1, Math.atan2(this.sunDirection.x, -this.sunDirection.z), Math.max(dt, 1e-4), NEAR,
    ], 80);
    device.queue.writeBuffer(this.frame, 0, f);
    const fixed = o.exposure ?? (o.autoExposure ? null : 0);
    const [darkest, brightest] = fixed === null ? [0.6, 400] : [1.05 * 2 ** fixed, 1.05 * 2 ** fixed];
    device.queue.writeBuffer(this.cameraBuffer, 0, new Float32Array([
      dt > 0 ? Math.min(o.shutter / Math.max(dt, 1e-3), 1) : 0, o.glare, o.noise, o.sharpen,
      0.905, 1, 1.145, fixed === null ? o.exposureBias : 0,
      darkest, brightest, 1.6, 3.4,
      o.vignette, o.fringe, this.cut || fixed !== null ? 1 : 0, this.debugView === 'none' ? 0 : 1,
      o.local, o.fade ?? 0, 0, 0,
    ]));

    // --- Scene --------------------------------------------------------------------------------
    gpu.beginFrame();
    this.light.update();
    const flip = (this.index & 1) as 0 | 1;
    const g = this.groups;
    let encoder = device.createCommandEncoder({ label: 'scene' });
    this.shadows.movingLive = this.dynamicPass.hasCasters();
    this.shadows.update(encoder, position, this.cut, lodScale);
    const movingMatrices = this.shadows.placeMoving(position);
    this.shadows.writeUniform();

    const pixelsPerTangent = height / (2 * corner);
    const planes = frustumPlanes(raster);
    const occlusion = this.quality.occlusionCulling && !this.cut && this.pyramidValid;
    const pyramidInfo = { width: Math.ceil(width / 2), height: Math.ceil(height / 2), mips: t.pyramid.mipLevelCount };
    const pyramidView = t.pyramid.createView();
    const eye = { planes, eye: position, perspective: true, lodEye: position, pixelsPerTangent, lodScale };
    this.world.cull(encoder, 'main', occlusion ? { ...eye, pyramid: { viewProj: prev.raster, ...pyramidInfo } } : eye, occlusion ? pyramidView : undefined);
    const afterStats = this.world.readStats(encoder);
    const attachments = (first: boolean): Omit<GPURenderPassDescriptor, 'timestampWrites'> => ({
      colorAttachments: [t.albedo, t.normal, t.light, t.extra].map((x) => ({ view: x.createView(), loadOp: first ? 'clear' as const : 'load' as const, storeOp: 'store' as const, clearValue: [0, 0, 0, 0] })),
      depthStencilAttachment: { view: t.depth.createView(), depthClearValue: 0, depthLoadOp: first ? 'clear' as const : 'load' as const, depthStoreOp: 'store' as const },
    });
    const drawWorld = (pass: GPURenderPassEncoder): void => {
      if (this.world.empty) return;
      pass.setBindGroup(0, g.world!.group);
      pass.setPipeline(this.worldPipes!.opaque);
      this.world.draw(pass, 0);
      pass.setPipeline(this.worldPipes!.glass);
      this.world.draw(pass, 1);
      pass.setPipeline(this.worldPipes!.dissolve);
      this.world.draw(pass, 3);
      pass.setPipeline(this.worldPipes!.glassDissolve);
      this.world.draw(pass, 4);
    };
    const drawDecals = (pass: GPURenderPassEncoder): void => {
      if (!this.decals?.count) return;
      pass.setBindGroup(0, g.world!.group);
      pass.setPipeline(this.worldPipes!.decals);
      pass.draw(4, this.decals.count);
    };
    gpu.renderPass(encoder, 'world', attachments(true), (pass) => {
      drawWorld(pass);
      if (this.cards?.count) {
        pass.setBindGroup(0, g.world!.group);
        pass.setPipeline(this.worldPipes!.cards);
        pass.draw(4, this.cards.count);
      }
      if (!occlusion) drawDecals(pass);
    });
    this.buildPyramid(encoder, t);
    this.pyramidValid = true;
    if (occlusion) {
      this.world.cull(encoder, 'main late', { ...eye, pyramid: { viewProj: raster, ...pyramidInfo } }, pyramidView, true);
      gpu.renderPass(encoder, 'world late', attachments(false), (pass) => { drawWorld(pass); drawDecals(pass); });
    }
    // Static surfaces reproject through depth; the sentinel says "no object moved here".
    encoder.beginRenderPass({ label: 'clear motion', colorAttachments: [{ view: t.motion.createView(), loadOp: 'clear', storeOp: 'store', clearValue: [CLEAR_MOTION, 0, 0, 0] }] }).end();
    device.queue.submit([encoder.finish()]);
    afterStats();

    this.dynamicPass.render(camera, raster, viewProj, movingMatrices);

    // --- Light and image ----------------------------------------------------------------------
    encoder = device.createCommandEncoder({ label: 'light' });
    const over = (n: number, k2 = 8): number => Math.ceil(n / k2);
    const run = (name: string, pipe: string, groups: string[], w: number, h: number): void => gpu.computePass(encoder, name, (pass) => {
      pass.setPipeline(this.pipes[pipe]!);
      groups.forEach((x, i) => pass.setBindGroup(i, g[x]!.group));
      pass.dispatchWorkgroups(w, h);
    });
    run('ao trace', 'aoTrace', ['ao'], over(width, 16), over(height, 16));
    run('ao upsample', 'aoUp', ['aoUp'], over(width), over(height));
    run('reflections', 'reflect', ['reflectCommon', `reflect${flip}`], over(width), over(height));
    run('lighting', 'light', ['lightCommon', 'light'], over(width), over(height));
    this.effects.update(dt, position);
    gpu.renderPass(encoder, 'forward', {
      colorAttachments: [{ view: t.lit.createView(), loadOp: 'load', storeOp: 'store' }],
      depthStencilAttachment: { view: t.depth.createView(), depthReadOnly: true },
    }, (pass) => {
      pass.setBindGroup(0, g.forward!.group);
      if (this.world.hasClearGlass) {
        pass.setPipeline(this.forward!.glass);
        this.world.draw(pass, 2);
      }
      this.clear.draw(pass, g.forward!, FORWARD, position);
      pass.setBindGroup(0, g.forward!.group);
      if (this.effects.count) {
        pass.setPipeline(this.forward!.particles);
        pass.draw(4, this.effects.count);
      }
    });
    run('temporal', 'temporal', [`temporal${flip}`], over(outWidth), over(outHeight));
    run('exposure', 'expose', ['camera', `expose${flip}`], 1, 1);
    const focused = o.focus && o.aperture ? this.dof.render(encoder, t.resolved, flip, t.velocity, center * aspect, o.focus, o.aperture) : null;
    if (focused) {
      g.blurDof ??= gpu.bind('camera pass', [{ tex: focused.createView() }, { tex: t.tiles[1].createView() }, { write: this.meter }, { store: t.blurred.createView(), format: 'rgba16float' }]);
      g.presentDof ??= gpu.bind('present', [{ tex: focused.createView() }, { tex: t.bloomUp[0]!.createView() }], GPUShaderStage.FRAGMENT);
    }
    const blur = this.quality.motionBlur && o.shutter > 0 && !this.cut && dt > 0;
    if (blur) {
      run('blur tiles', 'tiles', ['camera', `tiles${flip}`], over(outWidth, 128), over(outHeight, 128));
      run('blur spread', 'spread', ['camera', `spread${flip}`], over(outWidth, 128), over(outHeight, 128));
      run('motion blur', 'blur', ['camera', focused ? 'blurDof' : `blur${flip}`, 'velocity'], over(outWidth), over(outHeight));
    }
    if (o.glare > 0 || o.local > 0) {
      gpu.computePass(encoder, 'glare', (pass) => {
        pass.setBindGroup(0, g.camera!.group);
        pass.setPipeline(this.pipes.shrink!);
        t.bloomDown.forEach((d, i) => { pass.setBindGroup(1, g[i === 0 ? `glare${flip}` : `down${i}`]!.group); pass.dispatchWorkgroups(over(d.width), over(d.height)); });
        pass.setPipeline(this.pipes.grow!);
        for (let i = 4; i >= 0; i--) { pass.setBindGroup(1, g[`up${i}`]!.group); pass.dispatchWorkgroups(over(t.bloomUp[i]!.width), over(t.bloomUp[i]!.height)); }
      });
    }
    if (o.local > 0) {
      gpu.computePass(encoder, 'local tone', (pass) => {
        pass.setBindGroup(0, g.camera!.group);
        pass.setBindGroup(1, g.down1!.group); // reads the half-size glare level
        pass.setBindGroup(2, g.grid0!.group);
        pass.setPipeline(this.pipes.splat!);
        pass.dispatchWorkgroups(over(t.bloomDown[0]!.width), over(t.bloomDown[0]!.height));
        pass.setPipeline(this.pipes.gather!);
        pass.dispatchWorkgroups(14, 8, 6);
        pass.setBindGroup(2, g.grid1!.group);
        pass.setPipeline(this.pipes.soften!);
        pass.dispatchWorkgroups(14, 8, 6);
      });
    }
    gpu.renderPass(encoder, 'present', { colorAttachments: [{ view: this.context.getCurrentTexture().createView(), loadOp: 'clear', storeOp: 'store' }] }, (pass) => {
      pass.setPipeline(this.presentPipe!);
      pass.setBindGroup(0, g.camera!.group);
      pass.setBindGroup(1, g[blur ? `presentBlur${flip}` : focused ? 'presentDof' : `present${flip}`]!.group);
      pass.setBindGroup(2, g.metered!.group);
      pass.draw(3);
    });
    if (this.plantedLoad > 0) this.plant(encoder);
    const afterFrame = gpu.endFrame(encoder);
    device.queue.submit([encoder.finish()]);
    afterFrame();

    prev.viewProj.copy(viewProj);
    prev.raster.copy(raster);
    prev.position.copy(position);
    prev.lens = lens;
    this.index++;
    this.cut = false;
    this.adapt();
  }

  private planted: { pipeline: GPUComputePipeline; group: Bound; params: GPUBuffer } | null = null;
  private plant(encoder: GPUCommandEncoder): void {
    if (!this.planted) {
      const params = this.gpu.buffer('planted', 16, GPUBufferUsage.UNIFORM);
      const group = this.gpu.bind('planted', [{ uniform: params }, { write: this.gpu.buffer('planted out', 4096, GPUBufferUsage.STORAGE) }]);
      const code = `@group(0) @binding(0) var<uniform> n: vec4u; @group(0) @binding(1) var<storage, read_write> o: array<f32>;
        @compute @workgroup_size(64) fn main(@builtin(global_invocation_id) id: vec3u) {
          var x = f32(id.x) * .001; for (var i = 0u; i < n.x; i++) { x = x * 1.0000001 + .5; if (x > 1e6) { x -= 1e6; } } o[id.x % 1024u] = x; }`;
      this.planted = { pipeline: this.gpu.compute('planted', code, 'main', [group]), group, params };
    }
    const { pipeline, group, params } = this.planted;
    this.gpu.device.queue.writeBuffer(params, 0, new Uint32Array([Math.round((this.plantedLoad * 1e6) / 65536), 0, 0, 0]));
    this.gpu.computePass(encoder, 'planted load', (pass) => {
      pass.setPipeline(pipeline);
      pass.setBindGroup(0, group.group);
      pass.dispatchWorkgroups(1024);
    });
  }

  private buildPyramid(encoder: GPUCommandEncoder, t: Targets): void {
    this.gpu.computePass(encoder, 'depth pyramid', (pass) => {
      for (let m = 0; m < t.pyramid.mipLevelCount; m++) {
        pass.setPipeline(m === 0 ? this.pipes.pyramidFirst! : this.pipes.pyramid!);
        pass.setBindGroup(0, this.groups[`pyramid${m}`]!.group);
        pass.dispatchWorkgroups(Math.ceil(Math.max(1, t.pyramid.width >> m) / 8), Math.ceil(Math.max(1, t.pyramid.height >> m) / 8));
      }
    });
  }

  /** Dynamic resolution: steps down quickly when frames run long, back up slowly. */
  private adapt(): void {
    const q = this.quality;
    if (q.minScale >= q.scale || !this.gpu.canTime || this.gpu.gpuFrameMs === 0) return;
    const ms = this.gpu.gpuFrameMs;
    // Leaky counters: one odd frame neither triggers a step nor cancels one.
    this.budget.over = Math.max(0, this.budget.over + (ms > 14.8 ? 1 : -1));
    this.budget.under = Math.max(0, this.budget.under + (ms < 12.8 ? 1 : -6));
    if (this.budget.over > 20 && this.scale > q.minScale) {
      this.scale = Math.max(q.minScale, this.scale - 0.06);
      this.budget = { over: 0, under: 0 };
    } else if (this.budget.under > 240 && this.scale < q.scale) {
      this.scale = Math.min(q.scale, this.scale + 0.06);
      this.budget.under = 0;
    }
  }
}
