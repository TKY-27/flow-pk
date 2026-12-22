/**
 * Sun shadow maps. The sun never moves, so the static world is drawn into five cascades that stay valid until the
 * camera leaves their inner region; at most one is redrawn per frame. Moving objects get their own two small maps.
 */
import { Matrix4, Vector3 } from 'three/webgpu';
import type { Gpu } from './gpu';
import geometryCode from './wgsl/geometry.wgsl?raw';
import { frustumPlanes, type World } from './world';

const DEPTH_CODE = /* wgsl */ `${geometryCode}
@group(0) @binding(0) var<uniform> M: mat4x4f;
@vertex fn vs(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f { return M * vec4f(corner(i).pos, 1.); }`;

/** Leaf cards in the sun maps: the coverage decides which texels cast. */
const CARD_CODE = /* wgsl */ `
struct Card { pos: vec4f, right: vec4f, up: vec4f, rect: vec4f }
@group(0) @binding(0) var<uniform> M: mat4x4f;
@group(1) @binding(0) var<storage, read> cards: array<Card>;
@group(1) @binding(1) var surface: texture_2d_array<f32>;
@group(1) @binding(2) var smp: sampler;
struct Out { @builtin(position) clip: vec4f, @location(0) uv: vec2f }
@vertex fn vs(@builtin(vertex_index) i: u32, @builtin(instance_index) k: u32) -> Out {
  let d = cards[k];
  let c = vec2f(f32(i & 1u), f32((i >> 1u) & 1u));
  return Out(M * vec4f(d.pos.xyz + d.right.xyz * (c.x - .5) * d.pos.w + d.up.xyz * c.y * d.right.w, 1.), d.rect.xy + c * d.rect.zw);
}
// Dithered, so that nets and thin crowns whose texels average out cast part of a shadow once it is filtered.
@fragment fn fs(v: Out) { if (textureSample(surface, smp, v.uv, 0u).y < .15 + .7 * ign(v.clip.xy, 0.)) { discard; } }`;
/** Cascades wider than this skip leaves: their texels are larger than a card. */
const CARD_CASCADES = 3;

const HALF = [5, 18, 70, 280, 950];
/** The distance each cascade chooses its levels by, wherever the camera is. A shadow then never changes shape while one walks towards it. */
const LEVEL = [0, 0, 0, 46, 1e6];
const MARGIN = 0.25;
export const MOVING_HALF = [6, 42];
export const MOVING_SIZE = 2048;
/** Depth kept in front of and behind the cascade centre along the sun. Casters nearer the sun are clamped onto the map. */
const BEHIND = 60;
const AHEAD = 190;

interface Cascade {
  center: Vector3 | null;
  matrix: Matrix4;
  zMin: number;
  zRange: number;
  half: number;
  /** Drawn before the last geometry arrived: still usable, redrawn when its turn comes. */
  old: boolean;
}

export class SunShadows {
  readonly right = new Vector3();
  readonly up = new Vector3();
  readonly staticMap: GPUTexture;
  readonly uniform: GPUBuffer;
  readonly cascades: Cascade[];
  readonly moving: Cascade[];
  movingLive = false;
  private cards: { pipeline: GPURenderPipeline; group: GPUBindGroup; count: number } | null = null;
  private readonly pipeline: GPURenderPipeline;
  private readonly matrixLayout: GPUBindGroupLayout;
  private readonly matrices: { buffer: GPUBuffer; group: GPUBindGroup }[] = [];

  constructor(private readonly gpu: Gpu, private readonly world: World, readonly sun: Vector3, readonly size: number) {
    this.right.set(0, 1, 0).cross(sun).normalize();
    this.up.crossVectors(sun, this.right).normalize();
    this.staticMap = gpu.device.createTexture({ label: 'static shadow', size: [size, size, HALF.length], format: 'depth32float', usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING });
    this.uniform = gpu.buffer('shadows', 32 + 7 * 32, GPUBufferUsage.UNIFORM);
    const blank = (half: number): Cascade => ({ center: null, matrix: new Matrix4(), zMin: 0, zRange: 1, half, old: false });
    this.cascades = HALF.map(blank);
    this.moving = MOVING_HALF.map(blank);
    const layout = this.matrixLayout = gpu.device.createBindGroupLayout({ entries: [{ binding: 0, visibility: GPUShaderStage.VERTEX, buffer: {} }] });
    const module = gpu.shader('shadow depth', DEPTH_CODE);
    this.pipeline = gpu.device.createRenderPipeline({
      label: 'static shadow',
      layout: gpu.device.createPipelineLayout({ bindGroupLayouts: [layout, world.geometryLayout] }),
      vertex: { module },
      primitive: { cullMode: 'back', unclippedDepth: gpu.device.features.has('depth-clip-control') },
      depthStencil: { format: 'depth32float', depthCompare: 'greater', depthWriteEnabled: true },
    });
    for (let i = 0; i < HALF.length; i++) {
      const buffer = gpu.buffer('shadow matrix', 64, GPUBufferUsage.UNIFORM);
      this.matrices.push({ buffer, group: gpu.device.createBindGroup({ layout, entries: [{ binding: 0, resource: { buffer } }] }) });
    }
  }

  setCards(buffer: GPUBuffer, count: number, surface: GPUTexture): void {
    this.cards = null;
    if (!count) return;
    const { gpu } = this;
    const bound = gpu.bind('shadow cards', [{ read: buffer }, { tex: surface.createView({ dimension: '2d-array' }), dim: '2d-array' }, { sampler: gpu.repeat }], GPUShaderStage.VERTEX | GPUShaderStage.FRAGMENT);
    const module = gpu.shader('shadow cards', CARD_CODE);
    const pipeline = gpu.device.createRenderPipeline({
      label: 'shadow cards',
      layout: gpu.device.createPipelineLayout({ bindGroupLayouts: [this.matrixLayout, bound.layout] }),
      vertex: { module, entryPoint: 'vs' },
      fragment: { module, entryPoint: 'fs', targets: [] },
      primitive: { topology: 'triangle-strip', cullMode: 'none', unclippedDepth: gpu.device.features.has('depth-clip-control') },
      depthStencil: { format: 'depth32float', depthCompare: 'greater', depthWriteEnabled: true },
    });
    this.cards = { pipeline, group: bound.group, count };
    this.invalidate();
  }

  /** Centres a cascade on a point, snapped to whole texels so edges do not crawl. */
  private place(c: Cascade, at: Vector3, size: number): void {
    const texel = (2 * c.half) / size;
    const x = Math.round(at.dot(this.right) / texel) * texel;
    const y = Math.round(at.dot(this.up) / texel) * texel;
    const z = at.dot(this.sun);
    c.center = at.clone();
    c.zMin = z - BEHIND - c.half * 0.9;
    c.zRange = BEHIND + AHEAD + c.half * 1.8;
    const { right: r, up: u, sun: s } = this;
    const h = 1 / c.half;
    const d = 1 / c.zRange;
    c.matrix.set(r.x * h, r.y * h, r.z * h, -x * h, u.x * h, u.y * h, u.z * h, -y * h, s.x * d, s.y * d, s.z * d, -c.zMin * d, 0, 0, 0, 1);
  }

  invalidate(): void {
    for (const c of this.cascades) c.center = null;
  }

  /** New geometry has arrived: draws every cascade again, one per frame. */
  refresh(): void {
    for (const c of this.cascades) c.old = true;
  }

  update(encoder: GPUCommandEncoder, camera: Vector3, all: boolean, lodScale: number): void {
    const { world } = this;
    if (world.empty) return;
    const stale = this.cascades
      .map((c, i) => ({ c, i, drift: c.center ? Math.max(Math.abs(camera.clone().sub(c.center).dot(this.right)), Math.abs(camera.clone().sub(c.center).dot(this.up))) / (c.half * MARGIN) : Infinity }))
      .map((e) => (e.c.old ? { ...e, drift: Math.max(1.2, e.drift) } : e))
      .filter((e) => e.drift > 1 || !Number.isFinite(e.drift))
      .sort((a, b) => b.drift - a.drift);
    // The first frame and teleports need everything at once; normal running never does.
    const urgent = stale.filter((e) => e.drift > 1.6);
    for (const { c, i } of all || urgent.length > 1 ? stale : stale.slice(0, 1)) {
      this.place(c, camera, this.size);
      c.old = false;
      const m = this.matrices[i]!;
      this.gpu.device.queue.writeBuffer(m.buffer, 0, new Float32Array(c.matrix.elements));
      const planes = frustumPlanes(c.matrix);
      planes.set([0, 0, 0, 1], 16); // no plane towards the sun: anything there can cast
      world.cull(encoder, `sun ${i}`, { planes, eye: this.sun, perspective: false, lodEye: camera, pixelsPerTangent: 1000, lodScale, lodDistance: LEVEL[i], minRadius: c.half / this.size });
      this.gpu.renderPass(encoder, `shadow ${i}`, {
        colorAttachments: [],
        depthStencilAttachment: { view: this.staticMap.createView({ dimension: '2d', baseArrayLayer: i, arrayLayerCount: 1 }), depthClearValue: 0, depthLoadOp: 'clear', depthStoreOp: 'store' },
      }, (pass) => {
        pass.setPipeline(this.pipeline);
        pass.setBindGroup(0, m.group);
        world.draw(pass, 0);
        world.draw(pass, 1);
        if (this.cards && i < CARD_CASCADES) {
          pass.setPipeline(this.cards.pipeline);
          pass.setBindGroup(1, this.cards.group);
          pass.draw(4, this.cards.count);
        }
      });
    }
  }

  /** Places the maps for moving objects around the camera and returns their matrices for drawing. */
  placeMoving(camera: Vector3): Matrix4[] {
    for (const c of this.moving) this.place(c, camera, MOVING_SIZE);
    return this.moving.map((c) => c.matrix);
  }

  writeUniform(): void {
    const d = new Float32Array(8 + 7 * 8);
    d.set([this.right.x, this.right.y, this.right.z, 0, this.up.x, this.up.y, this.up.z, 0]);
    [...this.cascades, ...this.moving].forEach((c, i) => {
      if (!c.center) return;
      const e = c.matrix.elements;
      const live = i < HALF.length || this.movingLive ? 1 : 0;
      d.set([-(e[12] as number) * c.half, -(e[13] as number) * c.half, c.half, c.zMin, c.zRange, (2 * c.half) / (i < HALF.length ? this.size : MOVING_SIZE), live, 0], 8 + i * 8);
    });
    this.gpu.device.queue.writeBuffer(this.uniform, 0, d);
  }
}
