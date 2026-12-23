import * as THREE from 'three/webgpu';
import { createDevice } from './device';
import { Loop } from './loop';

/** A camera pose in runtime space. Yaw 0 looks north (−Z), positive yaw turns left; pitch up is positive. */
export interface View {
  name?: string;
  pos: [number, number, number];
  yaw: number;
  pitch: number;
  roll?: number;
  fov?: number;
}

/**
 * A runnable composition of systems: the full game, or a specialist's isolated test bed.
 * Files in `src/scenes/` export one as default and are selected with `?scene=<file name>`.
 */
export interface AppScene {
  init(app: App): Promise<void>;
  /** One simulation tick of exactly `Loop.STEP` seconds. */
  fixed?(): void;
  /** One displayed frame. `alpha` interpolates between the last two ticks. */
  frame?(dt: number, alpha: number): void;
  /** Draws the frame. Defaults to a plain forward render. */
  render?(): void;
  resize?(width: number, height: number, pixelRatio: number): void;
  /** Named viewpoints for reviews. */
  views?(): View[];
  /** Valid, unselected viewpoints a player could occupy, for unbiased review. */
  randomViews?(count: number, seed: number): View[];
  /** Serialisable state for bots and tests. */
  state?(): unknown;
  /** Accepts scripted input from the automation API. */
  input?(frame: unknown): void;
  /** GPU timestamps, for scenes that draw through the FlowPK renderer. */
  gpuTimer?(): GpuTimer;
  dispose?(): void;
}

export interface GpuTimer {
  /** Called once per resolved frame with every pass in order and the time from first begin to last end. */
  onTimings: ((passes: { name: string; ms: number }[], frameMs: number) => void) | null;
  drawnTriangles(): number;
  /** Resolves when all but the newest submitted frame have left the GPU. */
  settled(): Promise<void>;
}

/**
 * Pixels of the picture at most. What every one of them costs at the end of a frame is taken from what is rendered before it: with all
 * five million of a laptop screen the city was drawn at half their number across, and looked blurred. Text is not part of the picture.
 */
const MOST_PIXELS = 3e6;

export class App {
  readonly renderer: THREE.WebGPURenderer;
  readonly scene = new THREE.Scene();
  readonly camera = new THREE.PerspectiveCamera(80, 1, 0.04, 9000);
  readonly loop: Loop;
  readonly params = new URLSearchParams(location.search);
  /** Set by automation to detach the camera from gameplay. */
  viewOverride: View | null = null;
  width = 1;
  height = 1;
  pixelRatio = 1;

  private constructor(
    renderer: THREE.WebGPURenderer,
    readonly root: HTMLElement,
    readonly active: AppScene,
  ) {
    this.renderer = renderer;
    this.loop = new Loop(
      () => active.fixed?.(),
      (dt, alpha) => this.draw(dt, alpha),
    );
  }

  static async create(root: HTMLElement, active: AppScene): Promise<App> {
    const renderer = new THREE.WebGPURenderer({ antialias: false, device: await createDevice(), reversedDepthBuffer: true });
    await renderer.init();
    root.append(renderer.domElement);
    const app = new App(renderer, root, active);
    app.resize();
    addEventListener('resize', () => app.resize());
    await active.init(app);
    app.resize();
    return app;
  }

  private resize(): void {
    this.width = innerWidth;
    this.height = innerHeight;
    this.pixelRatio = Number(this.params.get('dpr')) || Math.max(1, Math.min(devicePixelRatio, 2, Math.sqrt(MOST_PIXELS / (this.width * this.height))));
    this.renderer.setPixelRatio(this.pixelRatio);
    this.renderer.setSize(this.width, this.height);
    this.camera.aspect = this.width / this.height;
    this.camera.updateProjectionMatrix();
    this.active.resize?.(this.width, this.height, this.pixelRatio);
  }

  private draw(dt: number, alpha: number): void {
    this.active.frame?.(dt, alpha);
    const v = this.viewOverride;
    if (v) {
      this.camera.position.set(...v.pos);
      this.camera.rotation.set(v.pitch, v.yaw, v.roll ?? 0, 'YXZ');
      if (v.fov && v.fov !== this.camera.fov) {
        this.camera.fov = v.fov;
        this.camera.updateProjectionMatrix();
      }
      this.camera.updateMatrixWorld();
    }
    if (this.active.render) this.active.render();
    else this.renderer.render(this.scene, this.camera);
  }
}
