/**
 * See-through parts of moving objects, drawn over the lit image: acrylic panes, turning rotors, laser beams.
 * The meshes stay ordinary three.js objects, so they follow their parents. Shading is in wgsl/clear.wgsl.
 */
import * as THREE from 'three/webgpu';
import type { Bound, Gpu } from './gpu';
import clearCode from './wgsl/clear.wgsl?raw';

export type ClearKind = 'pane' | 'rotor' | 'beam';
const ENTRY: Record<ClearKind, string> = { pane: 'fsPane', rotor: 'fsRotor', beam: 'fsBeam' };

export interface ClearItem {
  readonly mesh: THREE.Mesh;
  readonly kind: ClearKind;
  /** Four rows of four numbers, meaning per kind in clear.wgsl. Written to the GPU every frame. */
  readonly params: Float32Array;
}

interface Slot extends ClearItem {
  uniform: GPUBuffer;
  group: GPUBindGroup | null;
  vertices: GPUBuffer;
  indices: GPUBuffer;
}

export class ClearPass {
  private readonly slots: Slot[] = [];
  private pipes: Record<ClearKind, GPURenderPipeline> | null = null;
  private layout: GPUBindGroupLayout | null = null;
  private marks: GPUTexture;
  private readonly data = new Float32Array(32);

  constructor(private readonly gpu: Gpu, private readonly movingShadow: () => GPUTexture) {
    this.marks = gpu.device.createTexture({ label: 'no marks', size: [1, 1], format: 'rgba8unorm', usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST });
  }

  /** Scratches, their direction, dust and grease for all panes. Tiles. */
  setMarks(texture: GPUTexture): void {
    this.marks = texture;
    for (const s of this.slots) s.group = null;
  }

  /** The mesh needs position, normal and uv. Its place comes from `matrixWorld`; hide it with `visible`. */
  add(mesh: THREE.Mesh, kind: ClearKind, params: ArrayLike<number>): ClearItem {
    const g = mesh.geometry;
    const [p, n, t] = ['position', 'normal', 'uv'].map((k) => g.getAttribute(k)) as [THREE.BufferAttribute, THREE.BufferAttribute, THREE.BufferAttribute];
    const v = new Float32Array(p.count * 8);
    for (let i = 0; i < p.count; i++) v.set([p.getX(i), p.getY(i), p.getZ(i), n.getX(i), n.getY(i), n.getZ(i), t.getX(i), t.getY(i)], i * 8);
    const index = g.index ? Uint32Array.from(g.index.array) : Uint32Array.from({ length: p.count }, (_, i) => i);
    const all = new Float32Array(16);
    all.set(Array.from(params).slice(0, 16));
    const slot: Slot = {
      mesh, kind, params: all, group: null,
      uniform: this.gpu.buffer('clear part', 128, GPUBufferUsage.UNIFORM),
      vertices: this.gpu.upload('clear vertices', v, GPUBufferUsage.VERTEX),
      indices: this.gpu.upload('clear indices', index, GPUBufferUsage.INDEX),
    };
    this.slots.push(slot);
    return slot;
  }

  remove(item: ClearItem): void {
    const i = this.slots.indexOf(item as Slot);
    if (i < 0) return;
    const [s] = this.slots.splice(i, 1) as [Slot];
    s.uniform.destroy();
    s.vertices.destroy();
    s.indices.destroy();
  }

  private build(forward: Bound, prelude: string): void {
    const { device } = this.gpu;
    const both = GPUShaderStage.VERTEX | GPUShaderStage.FRAGMENT;
    this.layout = device.createBindGroupLayout({
      label: 'clear', entries: [
        { binding: 0, visibility: both, buffer: { type: 'uniform' } },
        { binding: 1, visibility: GPUShaderStage.FRAGMENT, texture: {} },
        { binding: 2, visibility: GPUShaderStage.FRAGMENT, texture: { sampleType: 'depth', viewDimension: '2d-array' } },
      ],
    });
    const module = this.gpu.shader('clear', `${prelude}\n${clearCode}`);
    const layout = device.createPipelineLayout({ bindGroupLayouts: [forward.layout, this.layout] });
    this.pipes = Object.fromEntries(Object.entries(ENTRY).map(([kind, entryPoint]) => [kind, device.createRenderPipeline({
      label: `clear ${kind}`, layout,
      vertex: {
        module, entryPoint: 'vsClear', buffers: [{
          arrayStride: 32,
          attributes: [{ shaderLocation: 0, offset: 0, format: 'float32x3' }, { shaderLocation: 1, offset: 12, format: 'float32x3' }, { shaderLocation: 2, offset: 24, format: 'float32x2' }],
        }],
      },
      fragment: { module, entryPoint, targets: [{ format: 'rgba16float', blend: { color: { srcFactor: 'one', dstFactor: 'one-minus-src-alpha' }, alpha: { srcFactor: 'zero', dstFactor: 'one' } } }] },
      primitive: { topology: 'triangle-list', cullMode: 'none' },
      depthStencil: { format: 'depth32float', depthCompare: 'greater', depthWriteEnabled: false },
    })])) as Record<ClearKind, GPURenderPipeline>;
  }

  /** `prelude` is the forward shader whose bindings group 0 holds. */
  draw(pass: GPURenderPassEncoder, forward: Bound, prelude: string, eye: THREE.Vector3): void {
    const shown = this.slots.filter((s) => {
      for (let o: THREE.Object3D | null = s.mesh; o; o = o.parent) if (!o.visible) return false;
      return true;
    });
    if (!shown.length) return;
    if (!this.pipes) this.build(forward, prelude);
    const centre = new THREE.Vector3();
    const far = new Map(shown.map((s) => {
      if (!s.mesh.geometry.boundingSphere) s.mesh.geometry.computeBoundingSphere();
      return [s, centre.copy(s.mesh.geometry.boundingSphere!.center).applyMatrix4(s.mesh.matrixWorld).distanceToSquared(eye)] as const;
    }));
    shown.sort((a, b) => far.get(b)! - far.get(a)!);
    pass.setBindGroup(0, forward.group);
    for (const s of shown) {
      this.data.set(s.mesh.matrixWorld.elements);
      this.data.set(s.params, 16);
      this.gpu.device.queue.writeBuffer(s.uniform, 0, this.data);
      s.group ??= this.gpu.device.createBindGroup({
        label: 'clear part', layout: this.layout!, entries: [
          { binding: 0, resource: { buffer: s.uniform } },
          { binding: 1, resource: this.marks.createView() },
          { binding: 2, resource: this.movingShadow().createView({ dimension: '2d-array' }) },
        ],
      });
      pass.setPipeline(this.pipes![s.kind]);
      pass.setBindGroup(1, s.group);
      pass.setVertexBuffer(0, s.vertices);
      pass.setIndexBuffer(s.indices, 'uint32');
      const { start, count } = s.mesh.geometry.drawRange;
      const total = s.indices.size / 4;
      pass.drawIndexed(Math.min(count, total - start), 1, start);
    }
  }
}
