import * as THREE from 'three/webgpu';
import type { App, AppScene, View } from '../core/app';
import { InputDevices } from '../core/input';
import { Loop } from '../core/loop';
import { Rng } from '../core/rng';
import { silhouette } from '../sim/combat/ballistics';
import { CollisionWorld, type TriMesh } from '../sim/collision';
import type { PlayerSnapshot } from '../sim/contract';
import { loadWorld } from '../sim/load';
import { loadNav } from '../sim/nav/file';
import type { NavMap } from '../sim/nav/graph';
import { interpolate, Player } from '../sim/player';
import { RunnerBot, SKILLS } from '../sim/pursuit/bot';
import { type ActionFrame, type Difficulty, type HuntEvent, type HuntSnapshot, NO_ACTION, RAGDOLL_POINTS } from '../sim/pursuit/contract';
import { Hunt } from '../sim/pursuit/hunt';
import { SUN } from '../sim/pursuit/senses';
import { buildQuarter } from '../sim/pursuit/yard';
import { v3, type V3 } from '../sim/vec';
import { DebugFigure } from './gym-figure';

/**
 * Hunt test bed with plain figures. Query parameters:
 *   world=yard|city   slice=1   yard=N   seed=N   difficulty=easy|normal|hard
 *   bot=novice|average|expert   lets a bot run; without it the devices drive (click to capture the mouse)
 *   cam=fp|chase|top   skip=SECONDS (simulate before the first frame)   hud=0
 * The yard needs `node src/sim/nav/bake.mjs --yard N` once, the city `node src/sim/nav/bake.mjs --city [--slice]`.
 */
const COLOUR = { warden: 0x2c4a78, interceptor: 0xb4571e, marksman: 0x5f3a86 } as const;
const BONES: readonly (readonly [string, string, number])[] = [
  ['pelvis', 'chest', 0.15], ['leftShoulder', 'leftElbow', 0.05], ['rightShoulder', 'rightElbow', 0.05], ['leftElbow', 'leftHand', 0.04], ['rightElbow', 'rightHand', 0.04],
  ['leftHip', 'leftKnee', 0.075], ['rightHip', 'rightKnee', 0.075], ['leftKnee', 'leftFoot', 0.055], ['rightKnee', 'rightFoot', 0.055], ['leftShoulder', 'rightShoulder', 0.08],
];

interface Person {
  group: THREE.Group;
  parts: THREE.Mesh[];
  head: THREE.Mesh;
  cap: THREE.Mesh;
}

class PursuitScene implements AppScene {
  private app!: App;
  private hunt!: Hunt;
  private player!: Player;
  private bot: RunnerBot | null = null;
  private devices: InputDevices | null = null;
  private before!: PlayerSnapshot;
  private after!: PlayerSnapshot;
  private shown!: HuntSnapshot;
  private first: unknown = null;
  private figure!: DebugFigure;
  private readonly people = new Map<number, Person>();
  private readonly things = new THREE.Group();
  private readonly pool = new Map<string, THREE.Mesh>();
  private used = new Set<string>();
  private readonly streaks: { line: THREE.Line; until: number }[] = [];
  private hud: HTMLElement | null = null;
  private readonly said: { t: number; text: string }[] = [];
  private cam = 'chase';
  private sun!: THREE.DirectionalLight;
  private eye = new THREE.Vector3();
  private world!: CollisionWorld;
  private map!: NavMap;
  private readonly materials = new Map<number, THREE.Material>();

  async init(app: App): Promise<void> {
    this.app = app;
    const { params, scene, renderer, camera } = app;
    const seed = Number(params.get('seed') ?? 1);
    const city = params.get('world') === 'city';
    const get = async (url: string): Promise<ArrayBuffer> => {
      const r = await fetch(url);
      if (!r.ok) throw new Error(`${url}: ${r.status}`);
      return r.arrayBuffer();
    };
    let spawn: V3;
    let sites: { id: string; at: V3 }[];
    let layout = {};
    const meshes: TriMesh[] = [];
    if (city) {
      const slice = params.has('slice');
      const loaded = await loadWorld((p) => get(`/assets/world/${p}`), slice ? { x: [360, 565], z: [-365, -170] } : undefined);
      this.world = loaded.world;
      this.map = loadNav(await get(slice ? '/build/slice.nav.bin' : '/assets/world/nav.bin')).map;
      const s = (slice ? loaded.index.sliceSpawn : loaded.index.spawn).pos;
      spawn = v3(s[0], s[1], s[2]);
      sites = this.far(spawn);
      meshes.push(...loaded.meshes);
    } else {
      const n = Number(params.get('yard') ?? 1);
      const q = buildQuarter(n);
      this.world = new CollisionWorld();
      this.world.addChunk('quarter', q.mesh, q.rods);
      this.map = loadNav(await get(`/build/yard-${n}.nav.bin`)).map;
      spawn = q.spawn;
      sites = this.far(spawn, q.sites);
      layout = { lines: q.lines, panes: q.panes };
      meshes.push(q.mesh);
    }

    renderer.shadowMap.enabled = true;
    renderer.toneMapping = THREE.AgXToneMapping;
    renderer.toneMappingExposure = 1.05;
    scene.background = new THREE.Color(0x6f9fd8);
    scene.fog = new THREE.Fog(0x9fbfe2, 60, 420);
    scene.add(new THREE.HemisphereLight(0xcfe2ff, 0xa39c8c, 2.1));
    const sun = new THREE.DirectionalLight(0xfff0dc, 4.2);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    Object.assign(sun.shadow.camera, { left: -34, right: 34, top: 34, bottom: -34, near: 1, far: 160 });
    sun.shadow.normalBias = 0.05;
    this.sun = sun;
    scene.add(sun, sun.target, this.things);
    for (const m of meshes) scene.add(plain(m, city));
    for (const s of sites) {
      const mark = new THREE.Mesh(new THREE.TorusGeometry(3, 0.12, 8, 48), new THREE.MeshBasicNodeMaterial({ color: 0xe4002b }));
      mark.rotation.x = Math.PI / 2;
      mark.position.set(s.at.x, s.at.y + 0.15, s.at.z);
      scene.add(mark);
    }

    this.cam = params.get('cam') ?? 'chase';
    camera.fov = this.cam === 'fp' ? 78 : this.cam === 'top' ? 40 : 55;
    camera.updateProjectionMatrix();
    this.figure = new DebugFigure(this.cam === 'fp');
    scene.add(this.figure.group);

    this.player = new Player(this.world, { at: spawn, seed, yaw: -Math.PI / 2 });
    this.hunt = new Hunt({ world: this.world, player: this.player, map: this.map, seed, difficulty: (params.get('difficulty') ?? 'normal') as Difficulty, sites, layout });
    if (params.has('bot') || params.has('auto')) this.bot = new RunnerBot(this.hunt, SKILLS[(params.get('bot') ?? 'average') as keyof typeof SKILLS], seed);
    else {
      this.devices = new InputDevices(renderer.domElement);
      this.devices.state.yaw = -Math.PI / 2;
    }
    if (params.get('hud') !== '0') {
      this.hud = document.createElement('div');
      this.hud.style.cssText = 'position:fixed;left:16px;top:12px;font:500 13px/1.45 ui-monospace,Menlo,monospace;color:#fff;text-shadow:0 0 4px #000c;white-space:pre';
      app.root.append(this.hud);
    }
    this.before = this.after = this.player.snapshot();
    this.shown = this.hunt.snapshot();
    for (let i = Number(params.get('skip') ?? 0) * 120; i > 0 && !this.hunt.outcome; i--) this.fixed();
    this.first = { snapshot: this.hunt.snapshot(), sites };
  }

  /** Landing sites that this ground can offer: planned ones, or the far ends of what a runner can reach. */
  private far(spawn: V3, planned?: { id: string; at: V3 }[]): { id: string; at: V3 }[] {
    const { map } = this;
    let from = map.grid.near(spawn, 3, 2, 3);
    return ['hospital', 'pilot_tower'].map((id, i) => {
      const { time, order } = map.flood(from, 0, Infinity);
      const want = planned?.[i]?.at;
      const roofs = order.filter((k) => map.size[k]! > 60 && map.centre[k]!.y > map.grid.bounds.min.y + 7);
      const cost = (k: number): number => (want ? Math.hypot(map.centre[k]!.x - want.x, map.centre[k]!.z - want.z) : -time[k]!);
      const best = roofs.sort((a, b) => cost(a) - cost(b)).find((k) => map.flood(map.rep[k]!, 0, 40).order.length > 60) ?? roofs[0] ?? order[order.length - 1]!;
      from = map.rep[best]!;
      return { id, at: map.grid.at(from) };
    });
  }

  fixed(): void {
    let action: ActionFrame = NO_ACTION;
    let input;
    if (this.bot) ({ input, action } = this.bot.frame());
    else {
      const d = (this.devices as InputDevices).state;
      input = d.frame(Loop.STEP);
      const armed = this.hunt.gun.held && d.held('focus');
      action = { ...NO_ACTION, fire: armed && d.held('attack'), aim: d.held('focus'), strike: !armed && d.held('attack'), use: d.held('interact'), reload: d.held('interact'), drop: d.held('drop') };
    }
    this.hunt.step(input, action);
    this.before = this.after;
    this.after = this.player.snapshot();
    for (const e of this.hunt.drain()) this.hear(e as HuntEvent);
    this.app.loop.timeScale = this.hunt.timeScale;
    if (this.devices?.state.held('restart')) location.reload();
  }

  private hear(e: HuntEvent): void {
    const say = (text: string): void => {
      this.said.push({ t: this.hunt.seconds, text });
      if (this.said.length > 9) this.said.shift();
    };
    if (e.type === 'speech') say(`${e.voice}: ${e.pool} ${e.lines.join('/')}`);
    else if (e.type === 'story') say(`— ${e.beat} (act ${e.act})`);
    else if (e.type === 'outcome') say(`=== ${e.outcome}`);
    else if (e.type === 'strike') say(`${e.by} ${e.kind} on ${e.on}`);
    else if (e.type === 'moment') say(`slow: ${e.kind}`);
    else if (e.type === 'shot') {
      const g = new THREE.BufferGeometry().setFromPoints(e.path.map((p) => new THREE.Vector3(p.x, p.y, p.z)));
      const line = new THREE.Line(g, new THREE.LineBasicNodeMaterial({ color: e.by === 'runner' ? 0xffffff : 0xffd9a0 }));
      this.app.scene.add(line);
      this.streaks.push({ line, until: this.hunt.seconds + 0.07 });
    }
  }

  // Drawing ----------------------------------------------------------------------------------------------------------

  private cloth(colour: number): THREE.Material {
    let m = this.materials.get(colour);
    if (!m) this.materials.set(colour, (m = new THREE.MeshStandardNodeMaterial({ color: colour, roughness: 0.9 })));
    return m;
  }

  private person(id: number, colour: number): Person {
    const old = this.people.get(id);
    if (old) return old;
    const group = new THREE.Group();
    const parts = Array.from({ length: BONES.length + 1 }, (_, i) => {
      const m = new THREE.Mesh(new THREE.CapsuleGeometry(1, 1, 4, 10), this.cloth(i > 4 && i < 9 ? 0x23262b : colour));
      m.castShadow = true;
      group.add(m);
      return m;
    });
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.115, 16, 12), this.cloth(0xc98f6b));
    const cap = new THREE.Mesh(new THREE.SphereGeometry(0.125, 16, 8, 0, 7, 0, 1.4), this.cloth(colour));
    head.castShadow = cap.castShadow = true;
    group.add(head, cap);
    this.app.scene.add(group);
    const p = { group, parts, head, cap };
    this.people.set(id, p);
    return p;
  }

  private limb(m: THREE.Mesh, a: THREE.Vector3, b: THREE.Vector3, r: number): void {
    const d = b.clone().sub(a);
    const l = Math.max(0.01, d.length());
    m.visible = true;
    m.position.copy(a).addScaledVector(d, 0.5);
    m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.multiplyScalar(1 / l));
    m.scale.set(r, l / (1 + 2 * r) + 0.001, r);
  }

  private draw(name: string, make: () => THREE.Mesh): THREE.Mesh {
    let m = this.pool.get(name);
    if (!m) {
      m = make();
      this.pool.set(name, m);
      this.things.add(m);
    }
    this.used.add(name);
    m.visible = true;
    return m;
  }

  frame(_dt: number, alpha: number): void {
    this.devices?.poll();
    const { camera } = this.app;
    const s = interpolate(this.before, this.after, alpha);
    const h = (this.shown = this.hunt.snapshot());
    this.figure.pose(s, this.world);
    const present = new Set<number>();
    for (const u of h.units) {
      present.add(u.id);
      const p = this.person(u.id, COLOUR[u.kind]);
      p.group.visible = true;
      const { body } = u;
      if (u.ragdoll && u.ragdoll.weight > 0.5) {
        const at = (n: string): THREE.Vector3 => new THREE.Vector3().fromArray(u.ragdoll!.points, RAGDOLL_POINTS.indexOf(n as (typeof RAGDOLL_POINTS)[number]) * 3);
        BONES.forEach(([a, b, r], i) => this.limb(p.parts[i]!, at(a), at(b), r));
        p.parts[BONES.length]!.visible = false;
        p.head.position.copy(at('head'));
      } else {
        const feet: [V3, V3] = [body.contacts.leftFoot, body.contacts.rightFoot].map((c, i) => (c.active ? c.point : { x: body.com.x + (i ? 0.12 : -0.12), y: body.position.y + 0.12, z: body.com.z })) as [V3, V3];
        const caps = silhouette(body.com, body.yaw, body.stature, body.mode === 'slide' || body.mode === 'down', feet);
        caps.slice(1).forEach((c, i) => this.limb(p.parts[i]!, new THREE.Vector3(c.a.x, c.a.y, c.a.z), new THREE.Vector3(c.b.x, c.b.y, c.b.z), c.r * 0.92));
        for (let i = caps.length - 1; i < p.parts.length; i++) p.parts[i]!.visible = false;
        // Arms go where the hands are busy.
        if (u.target && u.weapon !== 'none') {
          const from = new THREE.Vector3(body.com.x, body.com.y + 0.42, body.com.z);
          const to = new THREE.Vector3(u.target.x, u.target.y, u.target.z).sub(from).setLength(0.62).add(from);
          this.limb(p.parts[2]!, from, to, 0.05);
          this.limb(p.parts[3]!, from, to, 0.05);
          const gun = this.draw(`gun${u.id}`, () => new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.12, u.weapon === 'rifle' ? 0.9 : 0.2), this.cloth(0x111111)));
          gun.position.copy(to);
          gun.lookAt(u.target.x, u.target.y, u.target.z);
        }
        p.head.position.set(caps[0]!.a.x, caps[0]!.a.y, caps[0]!.a.z);
      }
      p.cap.position.copy(p.head.position).y += 0.02;
      if (u.glint > 0.3) {
        const g = this.draw(`glint${u.id}`, () => new THREE.Mesh(new THREE.SphereGeometry(1, 12, 8), new THREE.MeshBasicNodeMaterial({ color: 0xffffff })));
        g.position.copy(p.head.position);
        g.scale.setScalar(0.12 + u.glint * 0.0025 * camera.position.distanceTo(p.head.position));
      }
      if (u.laser) {
        const beam = this.draw(`laser${u.id}`, () => new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 1, 6), new THREE.MeshBasicNodeMaterial({ color: 0xff2030, transparent: true, opacity: 0.55 })));
        const a = new THREE.Vector3(u.laser.from.x, u.laser.from.y, u.laser.from.z);
        const b = new THREE.Vector3(u.laser.to.x, u.laser.to.y, u.laser.to.z);
        const d = b.clone().sub(a);
        beam.position.copy(a).addScaledVector(d, 0.5);
        beam.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.clone().normalize());
        const r = u.laser.lock >= 1 ? 0.03 : 0.012;
        beam.scale.set(r, d.length(), r);
      }
    }
    for (const [id, p] of this.people) if (!present.has(id)) p.group.visible = false;
    this.world_(h);
    for (const [name, m] of this.pool) if (!this.used.has(name)) m.visible = false;
    this.used = new Set();
    for (let i = this.streaks.length - 1; i >= 0; i--) {
      const streak = this.streaks[i]!;
      if (streak.until > this.hunt.seconds) continue;
      this.app.scene.remove(streak.line);
      streak.line.geometry.dispose();
      this.streaks.splice(i, 1);
    }
    this.look(s);
    if (this.hud) this.write(h, s);
  }

  private world_(h: HuntSnapshot): void {
    for (const f of h.foam) {
      const m = this.draw(`foam${f.id}`, () => new THREE.Mesh(new THREE.IcosahedronGeometry(1, 3), this.cloth(0xe9e2c8)));
      m.position.set(f.position.x, f.position.y, f.position.z);
      m.scale.setScalar(f.phase === 'crumble' ? f.radius * (1 - f.time * 0.6) : f.radius);
    }
    for (const k of h.kestrels) {
      const m = this.draw(`kestrel${k.id}`, () => {
        const body = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.12, 0.34), this.cloth(0x2a2d30));
        for (const [x, z] of [[-0.35, -0.3], [0.35, -0.3], [-0.35, 0.3], [0.35, 0.3]] as const) {
          const rotor = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.02, 18), this.cloth(0x6b7278));
          rotor.position.set(x, 0.08, z);
          body.add(rotor);
        }
        body.castShadow = true;
        return body;
      });
      m.position.set(k.position.x, k.position.y, k.position.z);
      m.rotation.set(k.pitch, k.yaw, -k.roll, 'YXZ');
      if (k.tether) {
        const c = this.draw(`tether${k.id}`, () => new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 1, 5), new THREE.MeshBasicNodeMaterial({ color: 0x101820 })));
        const a = m.position;
        const d = new THREE.Vector3(k.tether.end.x, k.tether.end.y, k.tether.end.z).sub(a);
        c.position.copy(a).addScaledVector(d, 0.5);
        c.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.clone().normalize());
        c.scale.set(1, d.length(), 1);
      }
    }
    for (const i of h.items) this.draw(`item${i.id}`, () => new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.03, 0.2), this.cloth(0x111111))).position.set(i.position.x, i.position.y + 0.02, i.position.z);
    for (const l of h.loose) {
      const m = this.draw(`loose${l.id}`, () => {
        const size = { can: 0.06, pot: 0.15, bucket: 0.15, crate: 0.25, chair: 0.25 }[l.kind];
        const g = l.kind === 'crate' || l.kind === 'chair' ? new THREE.BoxGeometry(size * 1.7, size * 1.7, size * 1.7) : new THREE.CylinderGeometry(size, size * 0.8, size * 2, 14);
        const mesh = new THREE.Mesh(g, this.cloth({ can: 0x8a9096, pot: 0xa9623c, bucket: 0x4a6b8a, crate: 0xa8875a, chair: 0xd8d5cc }[l.kind]));
        mesh.castShadow = true;
        return mesh;
      });
      m.position.set(l.position.x, l.position.y, l.position.z);
    }
    for (const b of h.birds) {
      if (b.flown) continue;
      for (let i = 0; i < b.count; i++) {
        this.draw(`bird${b.id}-${i}`, () => new THREE.Mesh(new THREE.SphereGeometry(0.08, 8, 6), this.cloth(0x5b6068))).position.set(b.position.x + Math.sin(i * 2.4) * 0.5, b.position.y + 0.08, b.position.z + Math.cos(i * 2.4) * 0.5);
      }
    }
    for (const c of h.sheets) {
      const m = this.draw(`sheet${c.id}`, () => {
        const w = Math.hypot(c.b.x - c.a.x, c.b.z - c.a.z);
        const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, c.drop).translate(0, -c.drop / 2, 0), new THREE.MeshStandardNodeMaterial({ color: 0xdfe3e6, side: THREE.DoubleSide }));
        mesh.castShadow = true;
        return mesh;
      });
      m.position.set((c.a.x + c.b.x) / 2, c.a.y, (c.a.z + c.b.z) / 2);
      m.rotation.set(Math.atan2(c.swing, c.drop), Math.atan2(-(c.b.z - c.a.z), c.b.x - c.a.x), 0, 'YXZ');
    }
    for (const p of h.panes) {
      if (p.state === 'gone') continue;
      const m = this.draw(`pane${p.id}`, () => new THREE.Mesh(new THREE.PlaneGeometry(p.half[0] * 2, p.half[1] * 2), new THREE.MeshStandardNodeMaterial({ color: 0x8fb7c4, transparent: true, opacity: 0.35, roughness: 0.05, side: THREE.DoubleSide })));
      m.position.set(p.centre.x, p.centre.y, p.centre.z);
      m.lookAt(p.centre.x + p.normal.x, p.centre.y, p.centre.z + p.normal.z);
    }
  }

  private look(s: PlayerSnapshot): void {
    const { camera } = this.app;
    const at = new THREE.Vector3(s.com.x, s.com.y, s.com.z);
    if (this.cam === 'fp') {
      const { kick } = this.shown.runner;
      camera.position.set(s.head.position.x, s.head.position.y, s.head.position.z);
      camera.rotation.set(s.viewPitch + s.head.pitch + kick.pitch, s.viewYaw + s.head.yaw + kick.yaw, -s.head.roll, 'YXZ');
    } else if (this.cam === 'top') {
      this.eye.lerp(at, this.eye.lengthSq() ? 0.06 : 1);
      camera.position.copy(this.eye).add(new THREE.Vector3(0, 78, 30));
      camera.lookAt(this.eye);
    } else {
      this.eye.lerp(at, this.eye.lengthSq() ? 0.12 : 1);
      const v = new THREE.Vector3(-Math.sin(s.yaw), 0, -Math.cos(s.yaw));
      this.back.lerp(v, 0.03).normalize();
      const want = this.eye.clone().addScaledVector(this.back, -9).add(new THREE.Vector3(0, 4.6, 0));
      camera.position.copy(want);
      camera.lookAt(this.eye.clone().addScaledVector(this.back, 3));
    }
    this.sun.position.set(at.x + SUN.x * 70, at.y + SUN.y * 70, at.z + SUN.z * 70);
    this.sun.target.position.copy(at);
  }
  private readonly back = new THREE.Vector3(1, 0, 0);

  private write(h: HuntSnapshot, s: PlayerSnapshot): void {
    const count = (k: string): number => h.units.filter((u) => u.kind === k && u.intent !== 'out').length;
    const gun = h.runner.gun;
    const lines = [
      `${h.seconds.toFixed(0)} s  act ${h.act}  ${h.alarm}  ${this.hunt.director.phase} ${this.hunt.director.stress.toFixed(2)}  → ${h.goal.site} ${Math.hypot(h.goal.position.x - s.com.x, h.goal.position.z - s.com.z).toFixed(0)} m  heli ${h.helicopter.state} ${h.helicopter.remaining.toFixed(0)}`,
      `health ${(h.runner.health * 100).toFixed(0)}  ${s.verb}  ${Math.hypot(s.velocity.x, s.velocity.z).toFixed(1)} m/s${gun ? `  gun ${gun.rounds}+${gun.spare}` : ''}${h.runner.holds.map((x) => `  ${x.kind} ${x.grip.toFixed(2)}/${x.secured.toFixed(2)}`).join('')}`,
      `wardens ${count('warden')}  interceptors ${count('interceptor')}  marksmen ${count('marksman')}  drones ${h.kestrels.length}`,
      ...this.said.map((x) => `${x.t.toFixed(0).padStart(4)}  ${x.text}`),
    ];
    (this.hud as HTMLElement).textContent = lines.join('\n');
  }

  views(): View[] {
    const p = this.after.com;
    return [
      { name: 'above', pos: [p.x - 6, p.y + 26, p.z + 26], yaw: -0.2, pitch: -0.75, fov: 60 },
      { name: 'behind', pos: [p.x - 10, p.y + 4, p.z + 2], yaw: -1.5, pitch: -0.25, fov: 60 },
    ];
  }
  randomViews(count: number, seed: number): View[] {
    const rng = new Rng(seed);
    const { grid } = this.map;
    return Array.from({ length: count }, () => {
      const p = grid.at(rng.int(0, grid.count - 1));
      return { pos: [p.x, p.y + 1.7, p.z] as [number, number, number], yaw: rng.range(-3.1, 3.1), pitch: -0.1, fov: 75 };
    });
  }
  state(): unknown {
    // `first` is the state after `skip`, before the live loop could add ticks: what other engines are compared with.
    return { ...this.shown, first: this.first };
  }
  dispose(): void {
    this.devices?.dispose();
    this.hud?.remove();
    this.hunt.dispose();
  }
}

/** Greybox shaded by facing, with floors a little darker than walls so that edges read. */
function plain(mesh: TriMesh, city: boolean): THREE.Mesh {
  const n = mesh.indices.length;
  const position = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) for (let k = 0; k < 3; k++) position[i * 3 + k] = mesh.positions[(mesh.indices[i] as number) * 3 + k] as number;
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(position, 3));
  g.computeVertexNormals();
  const normal = g.getAttribute('normal');
  const colour = new Float32Array(n * 3);
  const c = new THREE.Color();
  for (let i = 0; i < n; i++) {
    const up = Math.abs(normal.getY(i));
    const id = mesh.surfaces[Math.floor(i / 3)] ?? 0;
    c.set(up > 0.7 ? (position[i * 3 + 1]! < (city ? 9 : 1) ? 0x8f8f8b : 0xb9b5a8) : 0xd9d6cc).multiplyScalar(0.92 + ((id * 37) % 17) * 0.009);
    c.toArray(colour, i * 3);
  }
  g.setAttribute('color', new THREE.BufferAttribute(colour, 3));
  const out = new THREE.Mesh(g, new THREE.MeshStandardNodeMaterial({ vertexColors: true, roughness: 0.92, side: THREE.DoubleSide }));
  out.castShadow = out.receiveShadow = true;
  return out;
}

export default new PursuitScene();
