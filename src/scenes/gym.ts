import * as THREE from 'three/webgpu';
import { abs, float, floor, fract, max, mix, normalWorldGeometry, positionWorld, smoothstep, vec3, vertexColor } from 'three/tsl';
import type { App, AppScene, View } from '../core/app';
import { InputDevices } from '../core/input';
import { Loop } from '../core/loop';
import { Rng } from '../core/rng';
import { Bot } from '../sim/bot';
import { CollisionWorld, type TriMesh } from '../sim/collision';
import { ASSIST, HEAD, NO_INPUT, type InputFrame, type PlayerSnapshot, type SimEvent } from '../sim/contract';
import { buildGym, buildRandomGym, type Situation } from '../sim/gym';
import { interpolate, Player } from '../sim/player';
import { CuePlayer } from '../sim/replay';
import { v3, type V3 } from '../sim/vec';
import { DebugFigure } from './gym-figure';

/**
 * Movement test bed. Query parameters:
 *   sit=NAME   play one hand-built situation with its scripted inputs
 *   seed=N     a random yard instead of the hand-built lanes; bot=1 lets the bot run it
 *   cam=fp|side|chase   pitch=RADIANS (fixed gaze)   hud=1   assist=off|light|full   head=authentic|comfortable|motion_safe   health=0..1
 * Without sit and bot the devices drive: click to capture the mouse.
 */
const PALETTE = [0xd9d7d0, 0xd6d2c6, 0xcfd1d2, 0xb9bbba, 0xaeb0ad, 0xa8a196, 0xdadcda, 0x6d6f70, 0xc4c2ba, 0x5e6063, 0xc9c0ac, 0xb8b4ab, 0xe0e2e0, 0xd8dadb, 0xa9afb3, 0xe2e3e2, 0x4d5459, 0xb6babd, 0x8b5a3c, 0x7fa393, 0xb08a5e, 0x9b8062];

/** Where a run takes place. */
export interface Place {
  meshes: TriMesh[];
  world: CollisionWorld;
  spawn: V3;
  yaw: number;
  situations: Situation[];
}

export class GymScene implements AppScene {
  private app!: App;
  protected world!: CollisionWorld;
  private player!: Player;
  private before!: PlayerSnapshot;
  private after!: PlayerSnapshot;
  private figure!: DebugFigure;
  private devices: InputDevices | null = null;
  private driver: ((p: Player) => InputFrame) | null = null;
  private scripted: InputFrame = { ...NO_INPUT };
  private spawn: V3 = v3();
  private spawnYaw = 0;
  private situations: Situation[] = [];
  private hud: HTMLElement | null = null;
  private readonly log: SimEvent[] = [];
  private cam = 'fp';
  private pitch: number | null = null;
  private side = new THREE.Vector3();

  protected async place(params: URLSearchParams): Promise<Place> {
    const seed = Number(params.get('seed') ?? 0);
    const random = seed ? buildRandomGym(seed) : null;
    const { mesh, rods, situations } = random ? { ...random, situations: [] } : buildGym();
    const world = new CollisionWorld();
    world.addChunk('gym', mesh, rods);
    const situation = situations.find((s) => s.name === params.get('sit'));
    if (params.has('sit') && !situation) throw new Error(`Unknown situation. Available: ${situations.map((s) => s.name).join(', ')}`);
    return { meshes: [mesh], world, situations, spawn: random?.spawn ?? situation?.spawn ?? v3(), yaw: random ? Math.PI : (situation?.yaw ?? 0) };
  }

  async init(app: App): Promise<void> {
    this.app = app;
    const { params, scene, renderer, camera } = app;
    const seed = Number(params.get('seed') ?? 0);
    const place = await this.place(params);
    this.situations = place.situations;
    this.world = place.world;
    this.spawn = place.spawn;
    this.spawnYaw = place.yaw;

    renderer.shadowMap.enabled = true;
    renderer.toneMapping = THREE.AgXToneMapping;
    renderer.toneMappingExposure = 1.1;
    scene.background = new THREE.Color(0x6f9fd8);
    scene.fog = new THREE.Fog(0x9fbfe2, 40, 220);
    scene.add(new THREE.HemisphereLight(0xcfe2ff, 0xa39c8c, 2.2));
    const sun = new THREE.DirectionalLight(0xfff0dc, 4.2);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    Object.assign(sun.shadow.camera, { left: -16, right: 16, top: 16, bottom: -16, near: 1, far: 90 });
    sun.shadow.bias = -0.0006;
    sun.shadow.normalBias = 0.03;
    scene.add(sun, sun.target);
    this.sun = sun;
    for (const mesh of place.meshes) scene.add(greybox(mesh));

    this.cam = params.get('cam') ?? 'fp';
    if (params.has('pitch')) this.pitch = Number(params.get('pitch'));
    this.figure = new DebugFigure(this.cam === 'fp');
    scene.add(this.figure.group);

    const situation = this.situations.find((s) => s.name === params.get('sit'));
    const start = (): void => {
      this.player = new Player(this.world, {
        at: this.spawn,
        yaw: this.spawnYaw,
        seed: seed || 1,
        assist: ASSIST[(params.get('assist') ?? 'light') as keyof typeof ASSIST],
        head: HEAD[(params.get('head') ?? 'comfortable') as keyof typeof HEAD],
      });
      this.player.condition = Number(params.get('health') ?? 1);
      this.before = this.after = this.player.snapshot();
      if (situation) {
        const cues = new CuePlayer(situation);
        this.driver = (p) => cues.frame(p.position);
      } else if (params.has('bot')) {
        const bot = new Bot(this.world, seed || 1);
        this.driver = (p) => bot.frame(p);
      }
    };
    start();
    this.restart = start;
    this.waiting = params.has('auto');
    if (!this.driver && !params.has('auto')) {
      this.devices = new InputDevices(renderer.domElement);
      this.devices.state.yaw = this.spawnYaw;
    }
    camera.fov = Number(params.get('fov') ?? (this.cam === 'fp' ? 72 : 32));
    camera.near = 0.05;
    camera.updateProjectionMatrix();
    if (params.has('hud') || this.devices) {
      this.hud = document.createElement('div');
      this.hud.style.cssText = 'position:fixed;left:16px;bottom:14px;font:500 15px/1.45 ui-monospace,Menlo,monospace;color:#fff;text-shadow:0 0 4px #000c;white-space:pre';
      app.root.append(this.hud);
    }
  }
  private sun!: THREE.DirectionalLight;
  private restart: () => void = () => {};
  private waiting = false;

  /** The snapshot to show for this tick, when a recorded take is played instead of a simulation. */
  protected taken(): PlayerSnapshot | null {
    return null;
  }

  fixed(): void {
    // Under automation the live loop runs until the first recorded frame. Scripts start with that frame instead,
    // so the same command always records the same run.
    if (this.waiting && this.app.loop.running) return;
    this.waiting = false;
    const take = this.taken();
    if (take) {
      this.before = this.after;
      this.after = take;
      return;
    }
    const raw = this.driver ? this.driver(this.player) : this.devices ? this.devices.state.frame(Loop.STEP) : this.scripted;
    const input = this.pitch === null ? raw : { ...raw, pitch: this.pitch };
    this.player.step(input);
    this.before = this.after;
    this.after = this.player.snapshot();
    for (const e of this.player.drain()) {
      this.log.push(e);
      if (this.log.length > 400) this.log.shift();
    }
    if (this.devices?.state.held('restart') || this.after.com.y < -40) this.restart();
  }

  frame(_dt: number, alpha: number): void {
    this.devices?.poll();
    const s = interpolate(this.before, this.after, alpha);
    this.figure.pose(s, this.world);
    const { camera } = this.app;
    const { head } = s;
    const at = new THREE.Vector3(s.com.x, s.com.y, s.com.z);
    if (this.cam === 'fp') {
      camera.position.set(head.position.x, head.position.y, head.position.z);
      camera.rotation.set(s.viewPitch + head.pitch, s.viewYaw + head.yaw, -head.roll, 'YXZ');
    } else {
      const f = new THREE.Vector3(-Math.sin(this.spawnYaw), 0, -Math.cos(this.spawnYaw));
      if (this.side.lengthSq() === 0) this.side.copy(at);
      this.side.lerp(at, 0.5);
      if (this.cam === 'side') camera.position.copy(this.side).add(new THREE.Vector3(f.z * 5.2, 0.7, -f.x * 5.2));
      else camera.position.copy(this.side).addScaledVector(f, -4).add(new THREE.Vector3(0, 1.4, 0));
      camera.lookAt(this.side.x, this.side.y + 0.1, this.side.z);
    }
    this.sun.position.set(at.x - 12, at.y + 22, at.z + 17);
    this.sun.target.position.copy(at);
    if (this.hud) {
      const v = Math.hypot(s.velocity.x, s.velocity.z);
      const { technique: q } = s;
      this.hud.textContent = `${(s.tick / 120).toFixed(2)} s   ${s.mode} / ${s.verb}   ${v.toFixed(1)} m/s   ${(s.force.y / 9.81).toFixed(1)} BW${q ? `\nlast ${q.verb}  clean ${(q.quality * 100).toFixed(0)} %` : ''}${s.offer ? `\njump: ${s.offer.verb}` : ''}`;
    }
  }

  views(): View[] {
    return this.situations.map((s) => ({ name: s.name, pos: [s.spawn.x + 5, s.spawn.y + 3.4, s.spawn.z + 3], yaw: 0.5, pitch: -0.3, fov: 65 }));
  }
  randomViews(count: number, seed: number): View[] {
    const rng = new Rng(seed);
    const out: View[] = [];
    while (out.length < count) {
      const p = v3(rng.range(-28, 28), 12, rng.range(-28, 28));
      const hit = this.world.raycast(p, v3(0, -1, 0), 24);
      if (hit && hit.face.y > 0.7) out.push({ pos: [p.x, hit.point.y + 1.66, p.z], yaw: rng.range(-3.1, 3.1), pitch: rng.range(-0.5, 0.1), fov: 72 });
    }
    return out;
  }
  state(): unknown {
    return { snapshot: this.after, events: this.log };
  }
  input(frame: unknown): void {
    this.scripted = { ...this.scripted, ...(frame as Partial<InputFrame>) };
  }
  dispose(): void {
    this.devices?.dispose();
    this.hud?.remove();
  }
}

/** Flat-shaded greybox with half-metre tiles, which give the eye speed and scale. */
export function greybox(mesh: TriMesh): THREE.Mesh {
  const n = mesh.indices.length;
  const position = new Float32Array(n * 3);
  const colour = new Float32Array(n * 3);
  const c = new THREE.Color();
  for (let i = 0; i < n; i++) {
    const v = mesh.indices[i] as number;
    for (let k = 0; k < 3; k++) position[i * 3 + k] = mesh.positions[v * 3 + k] as number;
    c.set(PALETTE[(mesh.surfaces[Math.floor(i / 3)] ?? 0) % PALETTE.length] as number);
    c.toArray(colour, i * 3);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(position, 3));
  g.setAttribute('color', new THREE.BufferAttribute(colour, 3));
  g.computeVertexNormals();
  const material = new THREE.MeshStandardNodeMaterial({ roughness: 0.9, side: THREE.DoubleSide });
  // Sample just inside the surface, so tiles do not flicker on planes that lie on a tile boundary.
  const p = positionWorld.sub(normalWorldGeometry.mul(0.013)).mul(2);
  const cell = floor(p);
  const checker = fract(cell.x.add(cell.y).add(cell.z).mul(0.5)).mul(2);
  const edge = abs(fract(p).sub(0.5)).mul(2);
  const facing = vec3(1).sub(abs(normalWorldGeometry));
  const line = smoothstep(0.955, 0.985, max(max(edge.x.mul(smoothstep(0.1, 0.4, facing.x)), edge.y.mul(smoothstep(0.1, 0.4, facing.y))), edge.z.mul(smoothstep(0.1, 0.4, facing.z))));
  material.colorNode = vertexColor().rgb.mul(mix(float(0.86), float(1), checker)).mul(mix(float(1), float(0.62), line));
  const out = new THREE.Mesh(g, material);
  out.castShadow = true;
  out.receiveShadow = true;
  return out;
}

export default new GymScene();
