/**
 * People seen from outside, without a hunt.
 *   show=gestures   one person per gesture, looping   only=aim,radio   kind=warden|interceptor|marksman   turn=RADIANS
 *   show=walk       eight individuals at paces from a stroll to a sprint, on a ring   speed=1.4
 *   show=fall       people shot in different places, falling, lying and getting up
 *   show=talk       faces close up, speaking and looking about
 *   show=crowd      count=14 people on the move, for cost
 *   lod=0..3 forces one mesh level
 */
import * as THREE from 'three/webgpu';
import { Actor } from '../character/actor';
import { CastLoader } from '../character/assets/cast';
import type { Word } from '../character/face';
import type { App, AppScene } from '../core/app';
import { RagdollBody } from '../sim/combat/ragdoll';
import { CollisionWorld, type TriMesh } from '../sim/collision';
import { type InputFrame, NO_INPUT, type PlayerSnapshot } from '../sim/contract';
import { Player } from '../sim/player';
import type { BodyPart, Gesture, HumanKind, UnitSnapshot } from '../sim/pursuit/contract';
import { v3, type V3 } from '../sim/vec';

const FLOOR: TriMesh = { positions: [-80, 0, -80, 80, 0, -80, 80, 0, 80, -80, 0, 80], indices: [0, 2, 1, 0, 3, 2], surfaces: [0, 0] };
const ACTS: readonly { gesture: Gesture; weapon: UnitSnapshot['weapon']; seconds: number; aim?: V3 }[] = [
  { gesture: 'none', weapon: 'none', seconds: 2 },
  { gesture: 'aim', weapon: 'handgun', seconds: 2, aim: v3(0, 1.5, 14) },
  { gesture: 'reload', weapon: 'handgun', seconds: 2 },
  { gesture: 'radio', weapon: 'none', seconds: 2.4 },
  { gesture: 'listen', weapon: 'none', seconds: 2.4 },
  { gesture: 'point', weapon: 'none', seconds: 1.8, aim: v3(6, 2.6, 14) },
  { gesture: 'swing', weapon: 'baton', seconds: 0.9 },
  { gesture: 'reach', weapon: 'none', seconds: 1, aim: v3(0, 1.25, 0.62) },
  { gesture: 'surrender', weapon: 'none', seconds: 3 },
  { gesture: 'refuse', weapon: 'none', seconds: 2 },
  { gesture: 'winded', weapon: 'none', seconds: 3 },
  { gesture: 'duck', weapon: 'none', seconds: 1.4 },
  { gesture: 'stagger', weapon: 'none', seconds: 1 },
  { gesture: 'kneel', weapon: 'none', seconds: 3 },
  { gesture: 'aim', weapon: 'rifle', seconds: 3, aim: v3(0, 1.3, 14) },
  { gesture: 'foam', weapon: 'foam', seconds: 2 },
];
const PARTS: readonly BodyPart[] = ['chest', 'leftLeg', 'head', 'rightArm', 'belly', 'rightLeg'];
const CAST = ['warden', 'interceptor', 'marksman', 'civilian_a', 'civilian_b', 'crew', 'pilot', 'kenji'];
const LINE: readonly Word[] = [['Stop', 0.1, 0.42], ['right', 0.46, 0.66], ['there', 0.68, 0.98], ['Put', 1.3, 1.45], ['your', 1.45, 1.58], ['hands', 1.58, 1.95], ['where', 1.98, 2.16], ['I', 2.16, 2.26], ['can', 2.26, 2.42], ['see', 2.42, 2.66], ['them', 2.66, 2.95]];

interface Person {
  actor: Actor;
  player: Player;
  before: UnitSnapshot;
  after: UnitSnapshot;
  input: (p: Player, t: number) => InputFrame;
  script: (u: UnitSnapshot, t: number) => void;
  doll: { body: RagdollBody; part: BodyPart; rise: number } | null;
}

class PeopleScene implements AppScene {
  private app!: App;
  private readonly world = new CollisionWorld();
  private readonly people: Person[] = [];
  private readonly sun = new THREE.DirectionalLight(0xfff0dc, 4.4);
  private time = 0;
  private show = 'gestures';
  private waiting = false;
  private cost: number[] = [];

  async init(app: App): Promise<void> {
    this.app = app;
    const { params, scene, renderer, camera } = app;
    this.world.addChunk('floor', FLOOR);
    this.show = params.get('show') ?? 'gestures';
    this.waiting = params.has('auto');
    renderer.shadowMap.enabled = true;
    renderer.toneMapping = THREE.AgXToneMapping;
    renderer.toneMappingExposure = 1.1;
    scene.background = new THREE.Color(0x7fa9da);
    scene.add(new THREE.HemisphereLight(0xcfe2ff, 0xa39c8c, 2.2));
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(4096, 4096);
    Object.assign(this.sun.shadow.camera, { left: -14, right: 14, top: 14, bottom: -14, near: 1, far: 90 });
    this.sun.shadow.bias = -0.0004;
    this.sun.shadow.normalBias = 0.012;
    this.sun.position.set(-14, 24, 20);
    scene.add(this.sun);
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(160, 160), new THREE.MeshStandardNodeMaterial({ color: 0xc9c5bb, roughness: 0.95 }));
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    const grid = new THREE.GridHelper(160, 160, 0x8f8b82, 0xaaa69c);
    grid.position.y = 0.002;
    scene.add(floor, grid);

    const cast = new CastLoader(renderer);
    camera.fov = Number(params.get('fov') ?? 34);
    camera.updateProjectionMatrix();
    if (this.show === 'gestures') await this.gestures(cast);
    else if (this.show === 'fall') await this.falls(cast);
    else if (this.show === 'talk') await this.talk(cast);
    else await this.walkers(cast);
    for (const p of this.people) scene.add(p.actor.group);
    const cam = params.get('eye')?.split(',').map(Number);
    if (cam) {
      camera.position.set(cam[0]!, cam[1]!, cam[2]!);
      camera.lookAt(cam[3]!, cam[4]!, cam[5]!);
    }
  }

  private async add(cast: CastLoader, id: string, at: V3, yaw: number, seed: number, input: Person['input'], script: Person['script']): Promise<Person> {
    const player = new Player(this.world, { at, yaw, seed });
    const actor = await Actor.create(cast, id, this.world, { seed });
    const kind: HumanKind = id === 'interceptor' || id === 'marksman' ? id : 'warden';
    const unit = (): UnitSnapshot => ({
      id: seed, kind, voice: 'w1', intent: 'post', gesture: 'none', gestureTime: 0, body: player.snapshot(), gaze: v3(), target: null, weapon: 'none',
      alert: 0, sees: false, breath: 1, impulse: v3(), wound: null, ragdoll: null, glint: 0, laser: null,
    });
    const p: Person = { actor, player, before: unit(), after: unit(), input, script, doll: null };
    this.people.push(p);
    return p;
  }

  /** A row along x, everybody facing the camera (+z). */
  private async gestures(cast: CastLoader): Promise<void> {
    const { params, camera } = this.app;
    const only = params.get('only')?.split(',');
    const acts = ACTS.filter((a) => !only || only.includes(a.gesture));
    const turn = Number(params.get('turn') ?? 0);
    const spread = Number(params.get('spread') ?? 1.5);
    const columns = Number(params.get('columns') ?? 8);
    for (const [i, a] of acts.entries()) {
      const at = v3(((i % columns) - (Math.min(columns, acts.length) - 1) / 2) * spread, 0, -Math.floor(i / columns) * 2.6);
      const yaw = Math.PI + turn;
      const face = (p: V3): V3 => ({ x: at.x + p.x * Math.cos(turn) + p.z * Math.sin(turn), y: p.y, z: at.z + p.z * Math.cos(turn) - p.x * Math.sin(turn) });
      await this.add(cast, params.get('kind') ?? (a.weapon === 'rifle' ? 'marksman' : a.weapon === 'baton' ? 'interceptor' : 'warden'), at, yaw, i + 1, () => ({ ...NO_INPUT, yaw }), (u, t) => {
        // Half a second of rest between two rounds.
        const k = (t % (a.seconds + 0.5)) / a.seconds;
        u.gesture = k < 1 ? a.gesture : 'none';
        u.gestureTime = Math.min(1, k);
        u.weapon = a.weapon;
        u.target = a.aim ? face(a.aim) : null;
        u.gaze = face(a.aim ?? v3(0.6 * Math.sin(t * 0.7 + i), 1.6, 5));
        if (a.gesture === 'stagger' && k < 0.4) u.impulse = v3(0, 0, -3.2 * (1 - k / 0.4));
        u.breath = a.gesture === 'winded' ? 0.1 : 1;
      });
    }
    const rows = Math.ceil(acts.length / columns);
    camera.position.set(0, 1.5 + rows * 0.45, 4.2 + Math.min(columns, acts.length) * spread * 0.92);
    camera.lookAt(0, 0.95, -(rows - 1) * 1.1);
  }

  private async walkers(cast: CastLoader): Promise<void> {
    const { params, camera } = this.app;
    const count = Number(params.get('count') ?? 8);
    const fixed = params.has('speed') ? Number(params.get('speed')) : null;
    for (let i = 0; i < count; i++) {
      const radius = 5 + (i % 4) * 1.5;
      const start = (i / count) * 2 * Math.PI;
      const at = v3(Math.cos(start) * radius, 0, Math.sin(start) * radius);
      const speed = fixed ?? [0.9, 1.3, 1.5, 2.6, 3.8, 5.2, 7, 7.8][i % 8]!;
      await this.add(cast, CAST[i % CAST.length]!, at, 0, i + 1, (p) => {
        const a = Math.atan2(p.position.z, p.position.x);
        const off = Math.hypot(p.position.x, p.position.z) - radius;
        // Round the ring clockwise, pulled gently back onto it.
        const yaw = Math.atan2(-(-Math.sin(a) - Math.cos(a) * off * 0.6), -(Math.cos(a) - Math.sin(a) * off * 0.6));
        return { ...NO_INPUT, yaw, moveY: speed <= 1.5 ? (speed / 1.5) * 0.5 : speed <= 4.2 ? 0.5 + (0.5 * (speed - 1.5)) / 2.7 : 1, sprint: speed > 4.2 };
      }, (u, t) => {
        const f = u.body.yaw;
        u.gaze = v3(u.body.eye.x - Math.sin(f + 0.5 * Math.sin(t * 0.5 + i)) * 6, u.body.eye.y - 0.4, u.body.eye.z - Math.cos(f + 0.5 * Math.sin(t * 0.5 + i)) * 6);
      });
    }
    camera.position.set(0, 2.1, 19);
    camera.lookAt(0, 0.8, 0);
  }

  private async falls(cast: CastLoader): Promise<void> {
    const { camera } = this.app;
    for (const [i, part] of PARTS.entries()) {
      const at = v3((i - 2.5) * 2.2, 0, 0);
      const run = i % 2 === 1;
      const yaw = Math.PI;
      const p = await this.add(cast, i % 3 === 1 ? 'interceptor' : 'warden', run ? v3(at.x, 0, -6) : at, yaw, i + 3, (_, t) => ({ ...NO_INPUT, yaw, moveY: run && t < 1.4 ? 1 : 0 }), (u, t) => {
        u.gaze = v3(at.x, 1.5, 8);
        const hitAt = 1.3;
        if (t >= hitAt && !p.doll) {
          const b = u.body;
          const doll = new RagdollBody(b.com, b.velocity, b.yaw, 0.1, b.stature, part === 'head' ? 0 : 0.65);
          doll.push(part, v3(0.5 * (i % 2 ? 40 : -40), 10, -150));
          p.doll = { body: doll, part, rise: 0 };
        }
        if (p.doll) {
          const { body: doll } = p.doll;
          if (t < hitAt + 2.6) doll.step(this.world);
          else p.doll.rise += 1 / 120;
          const weight = 1 - Math.min(1, p.doll.rise / 0.95);
          u.wound = part;
          if (weight > 0 || part === 'head') u.ragdoll = { points: doll.shown.slice(), weight: part === 'head' ? 1 : weight, tone: doll.tone, prone: doll.prone };
          if (weight === 0) u.gesture = 'limp';
        }
      });
    }
    camera.position.set(1.5, 2.2, 11);
    camera.lookAt(0, 0.6, -1);
  }

  private async talk(cast: CastLoader): Promise<void> {
    const { params, camera } = this.app;
    const ids = (params.get('cast') ?? 'warden,pilot,civilian_a,crew').split(',');
    for (const [i, id] of ids.entries()) {
      const at = v3((i - (ids.length - 1) / 2) * 0.62, 0, 0);
      const p = await this.add(cast, id, at, Math.PI, i + 2, () => ({ ...NO_INPUT, yaw: Math.PI }), (u, t) => {
        u.gaze = v3(0.3 * Math.sin(t * 0.8), 1.62, 2.4);
        u.alert = 0.3;
        u.sees = true;
        u.breath = i === 3 ? 0.2 : 1;
        if (Math.abs((t % 4) - 0.2) < 1 / 240 && i !== 3) p.actor.speak(LINE);
      });
    }
    camera.fov = 24;
    camera.updateProjectionMatrix();
    camera.position.set(0, 1.62, 2.5);
    camera.lookAt(0, 1.6, 0);
  }

  fixed(): void {
    if (this.waiting && this.app.loop.running) return;
    this.waiting = false;
    this.time += 1 / 120;
    for (const p of this.people) {
      p.player.step(p.input(p.player, this.time));
      p.player.drain();
      p.before = p.after;
      p.after = { ...p.before, body: p.player.snapshot(), gesture: 'none', gestureTime: 0, target: null, impulse: v3(), ragdoll: null };
      p.script(p.after, this.time);
    }
  }

  frame(dt: number, alpha: number): void {
    const t0 = performance.now();
    const eye = this.app.camera.position;
    for (const p of this.people) p.actor.unit(p.before, p.after, alpha, dt, eye);
    const lod = this.app.params.get('lod');
    if (lod) for (const p of this.people) p.actor.character.setLod(Number(lod));
    this.cost.push(performance.now() - t0);
    if (this.cost.length > 600) this.cost.shift();
  }

  state(): unknown {
    const c = this.cost.slice(20).sort((a, b) => a - b);
    return { people: this.people.length, updateMs: { median: c[c.length >> 1], p95: c[Math.floor(c.length * 0.95)] }, bodies: this.people.map((p) => ({ verb: p.after.body.verb, y: p.after.body.com.y }) satisfies { verb: PlayerSnapshot['verb']; y: number }) };
  }
}

export default new PeopleScene();
