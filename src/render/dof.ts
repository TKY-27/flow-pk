/** Depth of field for cinematics, see wgsl/dof.wgsl. Takes neither memory nor time until a shot asks for it. */
import type { Bound, Gpu } from './gpu';
import dofCode from './wgsl/dof.wgsl?raw';

/** Half the width of the negative that apertures refer to, metres: full frame, as in src/cinema. */
const HALF_WIDTH = 0.018;
/** Largest radius of a disc, as a share of the picture's height. */
const LIMIT = 0.05;

/** Radius of the disc a point at infinity makes in the picture, in pixels. `slope`: tangent of half the horizontal field of view. */
export function blurRadius(slope: number, aperture: number, focus: number, width: number): number {
  const f = HALF_WIDTH / slope;
  return (((f * f) / (2 * aperture)) / Math.max(focus - f, 1e-3) / (2 * HALF_WIDTH)) * width;
}

interface Made {
  out: GPUTexture;
  textures: GPUTexture[];
  steps: { pipeline: GPUComputePipeline; groups: GPUBindGroup[]; width: number; height: number }[][];
}

export class DepthOfField {
  private readonly lens: GPUBuffer;
  private made: Made | null = null;
  private source: readonly GPUTexture[] = [];

  constructor(private readonly gpu: Gpu, private readonly frame: GPUBuffer) {
    this.lens = gpu.buffer('depth of field', 16, GPUBufferUsage.UNIFORM);
  }

  /** The picture with depth of field. `images` are the two pictures frames alternate between, `which` the one of this frame. */
  render(encoder: GPUCommandEncoder, images: readonly [GPUTexture, GPUTexture], which: 0 | 1, velocity: GPUTexture, slope: number, focus: number, aperture: number): GPUTexture {
    if (!this.made || images[0] !== this.source[0] || velocity !== this.source[2]) {
      this.release();
      this.made = this.make(images, velocity);
      this.source = [...images, velocity];
    }
    const { width, height } = velocity;
    this.gpu.device.queue.writeBuffer(this.lens, 0, new Float32Array([blurRadius(slope, aperture, focus, width), focus, height * LIMIT, 0]));
    this.gpu.computePass(encoder, 'depth of field', (pass) => {
      for (const step of this.made!.steps[which]!) {
        pass.setPipeline(step.pipeline);
        step.groups.forEach((g, i) => pass.setBindGroup(i, g));
        pass.dispatchWorkgroups(Math.ceil(step.width / 8), Math.ceil(step.height / 8));
      }
    });
    return this.made.out;
  }

  release(): void {
    this.made?.textures.forEach((t) => t.destroy());
    this.made = null;
  }

  private make(images: readonly [GPUTexture, GPUTexture], velocity: GPUTexture): Made {
    const { gpu } = this;
    const target = (label: string, w: number, h: number): GPUTexture => gpu.target(label, w, h, 'rgba16float', { storage: true });
    const { width, height } = velocity;
    const [w, h] = [Math.ceil(width / 2), Math.ceil(height / 2)];
    const half = target('halved picture', w, h);
    const reach = target('reach of discs', Math.ceil(w / 16), Math.ceil(h / 16));
    const soft = target('blurred by the lens', w, h);
    const out = target('picture with depth of field', width, height);
    const bind = (a: GPUTexture, b: GPUTexture, to: GPUTexture): Bound => gpu.bind('depth of field', [
      { uniform: this.frame }, { uniform: this.lens }, { sampler: gpu.linear }, { tex: a.createView() }, { tex: b.createView() }, { store: to.createView(), format: 'rgba16float' }]);
    const far = gpu.bind('depth of field distance', [{ tex: velocity.createView() }]);
    const module = gpu.shader('dof', dofCode);
    const step = (entry: string, to: GPUTexture, ...groups: Bound[]) => ({ entry, groups, to });
    const plan = images.map((image) => [step('setup', half, bind(image, velocity, half)), step('reach', reach, bind(half, velocity, reach)), step('gather', soft, bind(half, reach, soft)), step('join', out, bind(image, soft, out), far)]);
    const pipelines = new Map(plan[0]!.map((s) => [s.entry, gpu.compute(`depth of field: ${s.entry}`, module, s.entry, s.groups)]));
    return {
      out, textures: [half, reach, soft, out],
      steps: plan.map((list) => list.map((s) => ({ pipeline: pipelines.get(s.entry)!, groups: s.groups.map((g) => g.group), width: s.to.width, height: s.to.height }))),
    };
  }
}
