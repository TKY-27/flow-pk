/**
 * Motion test bed: a real character on the simulation.
 *   sit=NAME | seed=N&bot=1 | place=slice[&bot=1][&at=x,y,z,yaw] | take=PATH   where the motion comes from
 *   place=slice draws the city under its even stand-in light; world=/assets/world once that is baked
 *   place=block   the lit test block of the renderer, collision taken from its mesh
 *   who=noor     cam=fp|side|chase|front   dist=METRES   pitch=RADIANS (fixed gaze)   from=SECONDS (skips ahead)
 *   gun=carry|aim|fire|reload   grabbed=1   health=0..1   strike=shove|disarm|slide|wall-kick (every 1.5 s)
 *   head=comfortable|authentic|motion_safe   fov=DEGREES (vertical; 64.4 is what the game's lens shows)   slow=0.25   nobody=1 (no character)   hud=1
 * The slice is drawn by the FlowPK renderer, the gym by plain three.js.
 */
import * as THREE from 'three/webgpu';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { Actor } from '../character/actor';
import { CastLoader } from '../character/assets/cast';
import type { App, AppScene } from '../core/app';
import { InputDevices } from '../core/input';
import { Loop } from '../core/loop';
import { FlowRenderer, QUALITY } from '../render/renderer';
import { Bot } from '../sim/bot';
import { CollisionWorld, type TriMesh } from '../sim/collision';
import { ASSIST, HEAD, type InputFrame, NO_INPUT, type PlayerSnapshot } from '../sim/contract';
import { buildGym, buildRandomGym } from '../sim/gym';
import { loadWorld } from '../sim/load';
import { Player } from '../sim/player';
import { CuePlayer } from '../sim/replay';
import type { RunnerSnapshot, StrikeKind } from '../sim/pursuit/contract';
import { v3, type V3 } from '../sim/vec';
import { greybox } from './gym';

const SLICE = { x: [380, 550] as [number, number], z: [-345, -190] as [number, number] };

/** Triangles of the test block, in world space. */
async function blockMesh(): Promise<TriMesh> {
  const file = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).loadAsync('/assets/block/block.glb');
  file.scene.updateMatrixWorld(true);
  const positions: number[] = [];
  const indices: number[] = [];
  const v = new THREE.Vector3();
  file.scene.traverse((o) => {
    if (!(o instanceof THREE.Mesh)) return;
    const g = o.geometry as THREE.BufferGeometry;
    const p = g.getAttribute('position');
    const base = positions.length / 3;
    for (let i = 0; i < p.count; i++) positions.push(...v.fromBufferAttribute(p, i).applyMatrix4(o.matrixWorld).toArray());
    const index = g.index;
    for (let i = 0; i < (index ? index.count : p.count); i++) indices.push(base + (index ? index.getX(i) : i));
  });
  return { positions, indices, surfaces: new Uint8Array(indices.length / 3) };
}

class AnimScene implements AppScene {
  private app!: App;
  private flow: FlowRenderer | null = null;
  private world = new CollisionWorld();
  private player: Player | null = null;
  private take: PlayerSnapshot[] = [];
  private index = 0;
  private before!: PlayerSnapshot;
  private after!: PlayerSnapshot;
  private actor!: Actor;
  private drive: (p: Player) => InputFrame = () => this.scripted;
  private scripted: InputFrame = { ...NO_INPUT };
  private devices: InputDevices | null = null;
  private cam = 'fp';
  private readonly follow = new THREE.Vector3();
  private readonly sun = new THREE.DirectionalLight(0xfff0dc, 4.2);
  private dt = 0;
  private waiting = false;
  private hud: HTMLElement | null = null;

  async init(app: App): Promise<void> {
    this.app = app;
    const { params } = app;
    this.cam = params.get('cam') ?? 'fp';
    const seed = Number(params.get('seed') ?? 0);
    let spawn: V3 = v3();
    let yaw = 0;
    const slice = params.get('place') === 'slice' || params.get('place') === 'collision';
    let meshes: TriMesh[] = [];
    if (slice) {
      const loaded = await loadWorld(async (path) => (await fetch(`/assets/world/${path}`)).arrayBuffer(), SLICE);
      this.world = loaded.world;
      meshes = loaded.meshes;
      spawn = { x: loaded.index.sliceSpawn.pos[0], y: loaded.index.sliceSpawn.pos[1], z: loaded.index.sliceSpawn.pos[2] };
      yaw = (loaded.index.sliceSpawn.yaw * Math.PI) / 180;
      if (params.has('at')) {
        const [x, y, z, w] = params.get('at')!.split(',').map(Number);
        spawn = { x: x!, y: y!, z: z! };
        yaw = w ?? 0;
      }
    } else if (params.get('place') !== 'block') {
      const random = seed ? buildRandomGym(seed) : null;
      const gym = random ?? buildGym();
      this.world.addChunk('gym', gym.mesh, gym.rods);
      meshes = [gym.mesh];
      if (random) {
        spawn = random.spawn;
        yaw = Math.PI;
      }
    }
    const situation = params.has('sit') ? buildGym().situations.find((s) => s.name === params.get('sit')) : undefined;
    if (params.has('sit') && !situation) throw new Error(`Unknown situation. Available: ${buildGym().situations.map((s) => s.name).join(', ')}`);
    if (situation) {
      spawn = situation.spawn;
      yaw = situation.yaw ?? 0;
    }

    if (params.get('place') === 'block') {
      meshes = [await blockMesh()];
      this.world = new CollisionWorld();
      this.world.addChunk('block', meshes[0]!);
      const [x, y, z, w] = (params.get('at') ?? '404,18.02,-268,-1.6').split(',').map(Number);
      spawn = { x: x!, y: y!, z: z! };
      yaw = w!;
    }
    if (params.get('place') === 'slice' || params.get('place') === 'block') {
      const quality = { ...(QUALITY[(params.get('quality') ?? 'high') as keyof typeof QUALITY] ?? QUALITY.high) };
      if (params.has('auto')) quality.minScale = quality.scale;
      this.flow = await FlowRenderer.create(app, quality);
      await this.flow.loadWorld(params.get('place') === 'block' ? '/assets/block' : (params.get('world') ?? '/assets/world-stub'));
    } else this.plain(meshes);

    if (params.has('take')) {
      this.take = (await (await fetch(params.get('take')!)).json()) as PlayerSnapshot[];
      this.before = this.after = this.take[0]!;
    } else {
      this.player = new Player(this.world, {
        at: spawn, yaw, seed: seed || 1, assist: ASSIST[(params.get('assist') ?? 'light') as keyof typeof ASSIST], head: HEAD[(params.get('head') ?? 'comfortable') as keyof typeof HEAD],
      });
      this.before = this.after = this.player.snapshot();
      if (situation) {
        const cues = new CuePlayer(situation);
        this.drive = (p) => cues.frame(p.position);
      } else if (params.has('go')) {
        // ?go=1 runs straight ahead, ?look=-0.8 looks down while doing so.
        this.drive = () => ({ ...NO_INPUT, yaw, pitch: Number(params.get('look') ?? 0), moveY: Number(params.get('go')) });
      } else if (params.has('bot')) {
        const bot = new Bot(this.world, seed || 1);
        this.drive = (p) => bot.frame(p);
      } else if (!params.has('auto')) {
        this.devices = new InputDevices(app.renderer.domElement);
        this.devices.state.yaw = yaw;
        this.drive = () => this.devices!.state.frame(Loop.STEP);
      }
    }

    const cast = new CastLoader(app.renderer);
    this.actor = await Actor.create(cast, params.get('who') ?? 'noor', this.world, { firstPerson: this.cam === 'fp', seed: params.has('gait') ? Number(params.get('gait')) : undefined });
    if (!params.has('nobody')) (this.flow?.dynamic ?? app.scene).add(this.actor.group);
    app.camera.fov = Number(params.get('fov') ?? (this.cam === 'fp' ? 64.4 : 32));
    app.camera.near = 0.04;
    app.camera.updateProjectionMatrix();
    for (let i = 0; i < Number(params.get('from') ?? 0) * 120; i++) this.tick();
    this.waiting = params.has('auto');
    if (params.has('hud')) {
      this.hud = document.createElement('div');
      this.hud.style.cssText = 'position:fixed;left:16px;top:14px;font:500 22px/1.45 ui-monospace,Menlo,monospace;color:#fff;text-shadow:0 0 4px #000c;white-space:pre';
      app.root.append(this.hud);
    }
  }

  private plain(meshes: TriMesh[]): void {
    const { renderer, scene } = this.app;
    renderer.shadowMap.enabled = true;
    renderer.toneMapping = THREE.AgXToneMapping;
    renderer.toneMappingExposure = 1.1;
    scene.background = new THREE.Color(0x6f9fd8);
    scene.add(new THREE.HemisphereLight(0xcfe2ff, 0xa39c8c, 2.2));
    const { sun } = this;
    sun.castShadow = true;
    sun.shadow.mapSize.set(4096, 4096);
    Object.assign(sun.shadow.camera, { left: -7, right: 7, top: 7, bottom: -7, near: 1, far: 90 });
    sun.shadow.bias = -0.0004;
    sun.shadow.normalBias = 0.01;
    scene.add(sun, sun.target);
    for (const mesh of meshes) scene.add(greybox(mesh));
  }

  private tick(): void {
    this.before = this.after;
    if (this.take.length > 0) {
      // Takes hold every second tick.
      this.after = this.take[Math.min(this.take.length - 1, this.index++ >> 1)]!;
      return;
    }
    const p = this.player!;
    const raw = this.drive(p);
    const pitch = this.app.params.get('pitch');
    p.step(pitch === null ? raw : { ...raw, pitch: Number(pitch) });
    p.drain();
    this.after = p.snapshot();
  }

  private slow = 0;
  fixed(): void {
    if (this.waiting && this.app.loop.running) return;
    this.waiting = false;
    this.slow += Number(this.app.params.get('slow') ?? 1);
    if (this.slow < 1) return;
    this.slow -= 1;
    this.tick();
  }

  frame(dt: number, alpha: number): void {
    this.dt = dt;
    this.devices?.poll();
    const slow = Number(this.app.params.get('slow') ?? 1);
    this.act(dt * slow);
    this.actor.update(this.before, this.after, slow < 1 ? Math.min(1, this.slow + alpha * slow) : alpha, dt * slow);
    const s = this.actor.shown!;
    const { camera, params } = this.app;
    if (params.has('wear')) this.actor.character.wear.marks.fromArray(params.get('wear')!.split(',').map(Number)); // sweat,dust,chalk,scrapes
    if (params.has('lod')) this.actor.character.setLod(Number(params.get('lod')));
    if (this.cam === 'fp') this.actor.camera(camera);
    else {
      const at = new THREE.Vector3(s.com.x, s.com.y, s.com.z);
      if (this.follow.lengthSq() === 0) this.follow.copy(at);
      this.follow.lerp(at, 0.6);
      // ?aim=leftCalf keeps a joint in the middle, for clothes and skin at arm's length.
      if (params.has('aim')) this.actor.character.joint(params.get('aim')!).getWorldPosition(this.follow);
      const f = new THREE.Vector3(-Math.sin(s.yaw), 0, -Math.cos(s.yaw));
      const d = Number(params.get('dist') ?? 4.6);
      const turn = this.cam === 'side' ? Math.PI / 2 : this.cam === 'chase' ? Math.PI : this.cam === 'front' ? 0 : Number(this.cam);
      if (!this.heading) this.heading = f.clone();
      this.heading.lerp(f, 0.03).normalize();
      const away = this.heading.clone().applyAxisAngle(new THREE.Vector3(0, 1, 0), turn);
      camera.position.copy(this.follow).addScaledVector(away, d).add(new THREE.Vector3(0, Number(params.get('up') ?? 0.25), 0));
      camera.lookAt(this.follow.x, this.follow.y, this.follow.z);
    }
    camera.updateMatrixWorld();
    this.sun.position.set(s.com.x - 12, s.com.y + 22, s.com.z + 17);
    this.sun.target.position.set(s.com.x, s.com.y, s.com.z);
    if (this.flow) this.flow.time += dt;
    if (this.hud) this.hud.textContent = `${(s.tick / 120).toFixed(2)} s  ${s.mode}/${s.verb}  ${Math.hypot(s.velocity.x, s.velocity.z).toFixed(1)} m/s  phase ${s.phase.toFixed(2)}`;
  }
  private heading: THREE.Vector3 | null = null;

  /** Gun, holds and blows as the hunt would report them. */
  private act(dt: number): void {
    const { params } = this.app;
    const s = this.after;
    const gun = params.get('gun');
    const health = Number(params.get('health') ?? 1);
    const strike = params.get('strike') as StrikeKind | null;
    this.clock += dt;
    const ahead = (far: number, up: number, side = 0): V3 => ({
      x: s.eye.x - Math.sin(s.viewYaw) * far + Math.cos(s.viewYaw) * side, y: s.eye.y + up, z: s.eye.z - Math.cos(s.viewYaw) * far - Math.sin(s.viewYaw) * side,
    });
    if (strike && Math.floor((this.clock + 1.3) / 1.5) !== Math.floor((this.clock + 1.3 - dt) / 1.5)) this.actor.strike(strike, strike === 'shove' || strike === 'disarm' ? ahead(0.62, -0.3) : ahead(0.85, -0.75, 0.1));
    if (gun === 'fire' && this.clock > 0.5 && this.clock % 0.6 < dt) this.actor.fire();
    if (!gun && health === 1 && !params.has('grabbed')) return;
    const runner: RunnerSnapshot = {
      health, regenDelay: 0, suppression: 0, aimOffset: { yaw: 0, pitch: 0 }, kick: { yaw: 0, pitch: 0 }, exposure: 0,
      gun: gun ? { rounds: 5, capacity: 8, spare: 1, reload: gun === 'reload' ? (this.clock / 1.9) % 1 : 0, raised: gun === 'aim' || gun === 'fire' ? Math.min(1, this.clock * 4) : 0 } : null,
      holds: params.has('grabbed') ? [{ by: 1, kind: 'grab', at: ahead(0.24, -0.42, 0.12), grip: 1, secured: (this.clock / 3) % 1 }] : [],
    };
    this.actor.runner(runner, dt);
  }
  private clock = 0;

  render(): void {
    if (this.flow) this.flow.render(this.app.camera, this.dt);
    else this.app.renderer.render(this.app.scene, this.app.camera);
  }
  state(): unknown {
    return { snapshot: this.after, camera: this.app.camera.position.toArray() };
  }
  input(frame: unknown): void {
    // { params: { cam, aim, dist, up } } moves the camera while the run goes on, see tools/closeup.mjs.
    const { params } = frame as { params?: Record<string, string> };
    if (params) {
      for (const [k, value] of Object.entries(params)) this.app.params.set(k, value);
      this.cam = this.app.params.get('cam') ?? this.cam;
      this.app.camera.fov = Number(this.app.params.get('fov') ?? 32);
      this.follow.set(0, 0, 0);
      return;
    }
    this.scripted = { ...this.scripted, ...(frame as Partial<InputFrame>) };
  }
  gpuTimer(): NonNullable<ReturnType<NonNullable<AppScene['gpuTimer']>>> {
    return this.flow!.timer;
  }
  dispose(): void {
    this.devices?.dispose();
    this.hud?.remove();
  }
}

export default new AnimScene();
