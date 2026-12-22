/**
 * Moving objects. Any three.js mesh with a standard or physical material (skinned, instanced, morphed) is drawn by
 * three.js into the renderer's own G-buffer and shadow maps. Lights in the scene are ignored: lighting is deferred.
 */
import * as THREE from 'three/webgpu';
import { diffuseColor, emissive, metalness, mrt, normalWorld, property, roughness, vec2, vec4, velocity } from 'three/tsl';
import type { Gpu } from './gpu';

// three.js keeps last frame's bones and morphs only for an output called exactly 'velocity'.
const NAMES = ['albedo', 'normal', 'light', 'extra', 'velocity'] as const;
const CLASS_DYNAMIC = 2;

type BackendData = Record<string, unknown>;

export class DynamicPass {
  readonly shadowMap: GPUTexture;
  private readonly target: THREE.RenderTarget;
  /** One target per layer: three.js caches the attachment views of a target, so a target cannot change layers. */
  private readonly shadowTargets: THREE.RenderTarget[];
  private readonly camera = new THREE.PerspectiveCamera();
  private readonly shadowCameras: THREE.Camera[];
  private readonly depthOnly = new THREE.MeshBasicNodeMaterial({ colorWrite: false, side: THREE.DoubleSide, blending: THREE.NoBlending });
  private readonly steadyProjection = new THREE.Matrix4();
  private readonly outputs;

  constructor(private readonly renderer: THREE.WebGPURenderer, gpu: Gpu, private readonly scene: THREE.Scene, shadowSize: number) {
    const n = normalWorld;
    const sum = n.x.abs().add(n.y.abs()).add(n.z.abs());
    const p = n.xy.div(sum);
    const wrapped = p.yx.abs().oneMinus().mul(vec2(p.x.greaterThanEqual(0).select(1, -1), p.y.greaterThanEqual(0).select(1, -1)));
    const oct = n.z.lessThan(0).select(wrapped, p);
    this.outputs = mrt({
      albedo: vec4(diffuseColor.rgb.saturate().sqrt(), metalness),
      // `flowLayered` 1 marks skin, hair and the like: class 3. The lighting pass still lights it like class 2; see there.
      normal: vec4(oct.mul(0.5).add(0.5), roughness, property('float', 'flowLayered').add(CLASS_DYNAMIC).div(3)),
      light: vec4(emissive, 1),
      // A material may write how shut in a point is, 0 open to 1 closed. Unwritten, it stays 0.
      // `flowThin`: share of light that passes through a thin sheet, 0 to 1. `flowKind`: free for class 3, 0 to 1.
      extra: vec4(property('float', 'flowKind'), property('float', 'flowShut').oneMinus(), 1, property('float', 'flowThin')),
      velocity: vec4((velocity as unknown as ReturnType<typeof vec2>).mul(vec2(0.5, -0.5)), 0, 0),
    });
    this.target = new THREE.RenderTarget(1, 1, { count: NAMES.length, depthBuffer: true, generateMipmaps: false });
    this.target.textures.forEach((t, i) => (t.name = NAMES[i]!));
    this.target.depthTexture = new THREE.DepthTexture(1, 1, THREE.FloatType);
    this.shadowMap = gpu.device.createTexture({ label: 'moving shadow', size: [shadowSize, shadowSize, 2], format: 'depth32float', usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.TEXTURE_BINDING });
    this.shadowTargets = [0, 1].map((layer) => {
      const t = new THREE.RenderTarget(shadowSize, shadowSize, { depthBuffer: true, format: THREE.RedFormat, generateMipmaps: false });
      t.depthTexture = new THREE.DepthTexture(shadowSize, shadowSize, THREE.FloatType);
      this.adoptDepth(t.depthTexture, this.shadowMap, layer);
      return t;
    });
    this.shadowCameras = [0, 1].map(() => this.prepare(new THREE.Camera()));
    this.prepare(this.camera);
    scene.background = null;
    // Compute work that an object starts in `onBeforeRender` can time itself with this.
    scene.userData.gpu = gpu;
    // Three renders per frame would each walk every bone of everybody; `render` does it once.
    scene.matrixWorldAutoUpdate = false;
  }

  /** Stops three.js from recomputing matrices we set ourselves. */
  private prepare<T extends THREE.Camera>(c: T): T {
    c.matrixAutoUpdate = false;
    c.matrixWorldAutoUpdate = false;
    c.coordinateSystem = THREE.WebGPUCoordinateSystem;
    (c as unknown as { _reversedDepth: boolean })._reversedDepth = true;
    return c;
  }

  private data(object: object): BackendData {
    return (this.renderer.backend as unknown as { get(o: object): BackendData }).get(object);
  }

  private adopt(texture: THREE.Texture, gpuTexture: GPUTexture): void {
    Object.assign(this.data(texture), { texture: gpuTexture, format: gpuTexture.format, externalTexture: true, initialized: true });
  }

  private adoptDepth(texture: THREE.DepthTexture, gpuTexture: GPUTexture, layer: number): void {
    Object.assign(this.data(texture), {
      texture: gpuTexture, xrDepthTexture: gpuTexture, xrViewDescriptors: [{ dimension: '2d', baseArrayLayer: layer, arrayLayerCount: 1 }],
      format: gpuTexture.format, externalTexture: true, initialized: true,
    });
  }

  attach(colors: GPUTexture[], depth: GPUTexture, width: number, height: number): void {
    this.target.setSize(width, height);
    colors.forEach((c, i) => this.adopt(this.target.textures[i]!, c));
    this.adoptDepth(this.target.depthTexture!, depth, 0);
  }

  hasCasters(): boolean {
    return this.scene.children.length > 0;
  }

  render(camera: THREE.PerspectiveCamera, raster: THREE.Matrix4, viewProj: THREE.Matrix4, shadowMatrices: THREE.Matrix4[]): void {
    if (!this.hasCasters()) return;
    const { renderer, scene } = this;
    scene.updateMatrixWorld();
    const before = { target: renderer.getRenderTarget(), auto: renderer.autoClear, mrt: renderer.getMRT() };
    scene.overrideMaterial = this.depthOnly;
    renderer.autoClear = true;
    renderer.setMRT(null);
    shadowMatrices.forEach((m, i) => {
      const c = this.shadowCameras[i]!;
      c.projectionMatrix.copy(m);
      c.projectionMatrixInverse.copy(m).invert();
      renderer.setRenderTarget(this.shadowTargets[i]!);
      renderer.render(scene, c);
    });
    scene.overrideMaterial = null;

    const c = this.camera;
    c.matrixWorld.copy(camera.matrixWorld);
    c.matrixWorldInverse.copy(camera.matrixWorld).invert();
    c.position.setFromMatrixPosition(camera.matrixWorld);
    c.projectionMatrix.multiplyMatrices(raster, c.matrixWorld);
    c.projectionMatrixInverse.copy(c.projectionMatrix).invert();
    this.steadyProjection.multiplyMatrices(viewProj, c.matrixWorld);
    velocity.setProjectionMatrix(this.steadyProjection);
    renderer.autoClear = false;
    renderer.setMRT(this.outputs);
    renderer.setRenderTarget(this.target);
    renderer.render(scene, c);

    renderer.setMRT(before.mrt);
    renderer.setRenderTarget(before.target);
    renderer.autoClear = before.auto;
  }
}
