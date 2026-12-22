/**
 * Things of the hunt as meshes: drones, foam, pots, washing, birds, glass, dropped guns, rounds in flight, the helicopter.
 */
import * as THREE from 'three/webgpu';
import type { Actor } from '../../character/actor';
import { Armoury } from '../../props/armoury';
import { Foam } from '../../props/foam';
import { Gaivota } from '../../props/gaivota';
import { HeroLoader, type HeroProp } from '../../props/hero';
import { Kestrel } from '../../props/kestrel';
import type { FlowRenderer } from '../../render/renderer';
import type { GameEvent, HuntSnapshot } from '../../sim/pursuit/contract';
import type { V3 } from '../../sim/vec';
import type { HelicopterSnapshot } from '../helicopter';

const materials = new Map<string, THREE.MeshStandardMaterial>();
function paint(color: number, roughness = 0.8, metalness = 0, emissive = 0): THREE.MeshStandardMaterial {
  const key = `${color}/${roughness}/${metalness}/${emissive}`;
  let m = materials.get(key);
  if (!m) {
    m = new THREE.MeshStandardMaterial({ color, roughness, metalness, side: THREE.DoubleSide });
    if (emissive) {
      m.emissive.set(color);
      m.emissiveIntensity = emissive;
    }
    materials.set(key, m);
  }
  return m;
}
const part = (geometry: THREE.BufferGeometry, material: THREE.Material, x = 0, y = 0, z = 0): THREE.Mesh => {
  const m = new THREE.Mesh(geometry, material);
  m.position.set(x, y, z);
  m.castShadow = true;
  return m;
};
const box = (x: number, y: number, z: number): THREE.BoxGeometry => new THREE.BoxGeometry(x, y, z);

/** When the key goes down for "yes", as the two clicks sound. */
const CLICKS = [0, 0.27];

const up = new THREE.Vector3(0, 1, 0);
const a = new THREE.Vector3();
const b = new THREE.Vector3();
const vec = (p: V3): THREE.Vector3 => new THREE.Vector3(p.x, p.y, p.z);

export class Props {
  readonly group = new THREE.Group();
  craft: Gaivota | null = null;
  /** Who shows what now, and meshes of each kind that nobody uses. Nothing is thrown away between runs. */
  private readonly pool = new Map<string, { kind: string; mesh: THREE.Object3D }>();
  private readonly free = new Map<string, THREE.Object3D[]>();
  private used = new Set<string>();
  private readonly rounds: { mesh: THREE.Mesh; path: V3[]; along: number; length: number; speed: number }[] = [];
  private clock = 0;

  /** Things made in src/props, and those of each kind that nobody uses. */
  private loader: HeroLoader | null = null;
  private arms: Armoury | null = null;
  private readonly drones = new Map<number, Kestrel>();
  private readonly lumps = new Map<number, Foam>();
  private readonly spare = { drones: [] as Kestrel[], lumps: [] as Foam[] };

  /** What opponents carry comes first. The helicopter is far off when a run begins, so nobody waits for it. */
  async load(flow: FlowRenderer): Promise<void> {
    const loader = (this.loader = new HeroLoader(flow));
    this.flow = flow;
    this.arms = await Armoury.load(loader);
    this.radio = await loader.load('radio');
    await loader.fetch('kestrel');
    this.spare.drones.push(this.drone(), this.drone());
    await loader.fetch('foam');
    this.spare.lumps.push(this.lump(), this.lump());
    this.craft = await Gaivota.load(loader, flow);
    this.group.add(this.craft.group);
  }
  private flow!: FlowRenderer;
  private drone(): Kestrel {
    const k = new Kestrel(this.loader!.make('kestrel'), this.flow);
    k.group.visible = false;
    this.group.add(k.group);
    return k;
  }
  private lump(): Foam {
    const f = new Foam(this.loader!.make('foam'), this.spare.lumps.length + this.lumps.size);
    f.group.visible = false;
    this.group.add(f.group);
    return f;
  }

  /** Shows `list` through objects of one kind: the same one for the same id, spare ones for new ids, a new one when none is left. */
  private each<S extends { id: number }, T extends { group: THREE.Object3D; prop: HeroProp }>(list: readonly S[], used: Map<number, T>, spare: T[], make: () => T, show: (thing: T, s: S) => void, camera: THREE.PerspectiveCamera): void {
    for (const s of list) {
      let t = used.get(s.id);
      if (!t) used.set(s.id, (t = spare.pop() ?? make()));
      t.group.visible = true;
      show(t, s);
      t.prop.update(camera);
    }
    for (const [id, t] of used) {
      if (list.some((s) => s.id === id)) continue;
      t.group.visible = false;
      if (t instanceof Kestrel) t.hide();
      used.delete(id);
      spare.push(t);
    }
  }

  private take(kind: string, id: string | number, make: () => THREE.Object3D): THREE.Object3D {
    const name = `${kind}/${id}`;
    this.used.add(name);
    const known = this.pool.get(name);
    if (known) return known.mesh;
    let mesh = this.free.get(kind)?.pop();
    if (!mesh) this.group.add((mesh = make()));
    mesh.visible = true;
    this.pool.set(name, { kind, mesh });
    return mesh;
  }
  private giveBack(name: string): void {
    const { kind, mesh } = this.pool.get(name)!;
    mesh.visible = false;
    this.pool.delete(name);
    const list = this.free.get(kind);
    if (list) list.push(mesh);
    else this.free.set(kind, [mesh]);
  }

  /** A thin rod between two points. */
  private line(kind: string, id: number, from: V3, to: V3, radius: number, material: THREE.Material): void {
    const m = this.take(kind, id, () => part(new THREE.CylinderGeometry(1, 1, 1, 6), material));
    a.set(from.x, from.y, from.z);
    b.set(to.x, to.y, to.z).sub(a);
    const length = b.length();
    m.position.copy(a).addScaledVector(b, 0.5);
    m.quaternion.setFromUnitVectors(up, b.divideScalar(Math.max(1e-6, length)));
    m.scale.set(radius, length, radius);
  }

  /** `muzzle` says where the gun is seen, which is not exactly where the simulation fires from. */
  event(e: GameEvent, muzzle: (by: number | 'runner') => THREE.Vector3 | null, me: THREE.Object3D): void {
    if (e.type !== 'shot' || e.path.length < 2) return;
    if (e.by === 'runner') this.arms?.fire(me, this.group);
    const seen = muzzle(e.by);
    const path = seen ? [{ x: seen.x, y: seen.y, z: seen.z }, ...e.path.slice(1)] : e.path;
    const mesh = part(new THREE.CylinderGeometry(0.006, 0.006, 1, 5), paint(0xffd9a0, 1, 0, 3));
    mesh.castShadow = false;
    this.group.add(mesh);
    const length = path.slice(1).reduce((s, p, i) => s + vec(p).distanceTo(vec(path[i]!)), 0);
    this.rounds.push({ mesh, path, along: 0, length, speed: e.weapon === 'rifle' ? 700 : 340 });
  }

  /** Without `heli` somebody else flies the helicopter. */
  update(h: HuntSnapshot, heli: HelicopterSnapshot | null, dt: number, camera: THREE.PerspectiveCamera, me: Actor): void {
    const eye = camera.position;
    this.arms?.update(camera, dt, me.group, h.runner.gun?.rounds ?? null);
    this.clock += dt;
    this.used = new Set();
    for (const u of h.units) {
      const rifle = u.laser || u.glint > 0.25 ? this.arms?.rifleAt(u.body.eye) : undefined;
      if (u.laser) {
        rifle?.lamp('laser', 6, 0xff2010);
        this.line('laser', u.id, rifle ? rifle.group.localToWorld(rifle.point('laser')) : u.laser.from, u.laser.to, u.laser.lock >= 1 ? 0.008 : 0.004, paint(0xff1a28, 1, 0, 4));
      }
      if (u.glint > 0.25) {
        const { eye: at } = u.body;
        const flash = this.take('glint', u.id, () => part(new THREE.SphereGeometry(1, 10, 8), paint(0xfff6e0, 1, 0, 30)));
        if (rifle) flash.position.copy(rifle.group.localToWorld(rifle.point('scope_front')));
        else flash.position.set(at.x, at.y, at.z);
        flash.scale.setScalar(0.03 + u.glint * 0.0014 * eye.distanceTo(flash.position));
      }
    }
    if (this.loader && this.craft) {
      this.each(h.kestrels, this.drones, this.spare.drones, () => this.drone(), (k, x) => k.update(x, dt), camera);
      this.each(h.foam, this.lumps, this.spare.lumps, () => this.lump(), (f, x) => f.update(x), camera);
    }
    for (const i of h.items) {
      const m = this.take('item', i.id, () => {
        const lying = new THREE.Group();
        const gun = this.arms?.take('pistol').group;
        if (gun) {
          // On its left side, on the flat of slide and grip.
          gun.position.set(0, 0.017, 0);
          gun.quaternion.setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.PI / 2);
          gun.scale.setScalar(1);
          lying.add(gun);
        }
        return lying;
      });
      m.position.set(i.position.x, i.position.y, i.position.z);
      m.rotation.y = i.yaw;
    }
    for (const l of h.loose) {
      if (Math.hypot(l.position.x - eye.x, l.position.z - eye.z) > 70) continue;
      const m = this.take(l.kind, l.id, () => thing(l.kind));
      m.position.set(l.position.x, l.position.y, l.position.z);
      m.rotation.set(l.awake ? l.spin : 0, l.id * 1.7, 0);
    }
    for (const f of h.birds) {
      if (f.flown || Math.hypot(f.position.x - eye.x, f.position.z - eye.z) > 80) continue;
      for (let i = 0; i < f.count; i++) {
        const m = this.take('bird', `${f.id}-${i}`, pigeon);
        m.position.set(f.position.x + Math.sin(i * 2.4) * 0.5, f.position.y, f.position.z + Math.cos(i * 2.4) * 0.5);
        m.rotation.y = i * 1.9;
      }
    }
    for (const c of h.sheets) {
      const m = this.take('sheet', c.id, () => part(new THREE.PlaneGeometry(1, 1).translate(0, -0.5, 0), paint(0xc9cdd0, 0.95)));
      m.scale.set(Math.hypot(c.b.x - c.a.x, c.b.z - c.a.z), c.drop, 1);
      m.position.set((c.a.x + c.b.x) / 2, c.a.y, (c.a.z + c.b.z) / 2);
      m.rotation.set(Math.atan2(c.swing, c.drop), Math.atan2(-(c.b.z - c.a.z), c.b.x - c.a.x), 0, 'YXZ');
    }
    this.fly(dt);
    this.carry(me, dt, camera);
    for (const name of this.pool.keys()) if (!this.used.has(name)) this.giveBack(name);

    if (heli) this.aircraft(heli, dt, camera);
  }

  /** The runner's radio, clipped to the belt over the left hip. */
  private radio: HeroProp | null = null;
  private keyed = Infinity;
  private speech = 0;
  /** A film has the radio in a hand, so the belt is empty. */
  radioInHand = false;
  /** The runner answers: two presses of the key. */
  transmit(): void {
    this.keyed = 0;
  }
  /** The light is on while somebody speaks. */
  receive(seconds: number): void {
    this.speech = seconds;
  }
  private carry(me: Actor, dt: number, camera: THREE.PerspectiveCamera): void {
    const { radio } = this;
    if (!radio) return;
    const hips = me.character.joint('hips');
    if (radio.group.parent !== hips) {
      // Joints of the resting body are parallel to it: left is −X, forward −Z.
      hips.add(radio.group);
      radio.group.position.set(-0.178, 0.01, -0.035);
      radio.group.rotation.set(0, Math.PI / 2 - 0.25, 0.06, 'YXZ');
    }
    radio.group.visible = !this.radioInHand;
    this.keyed += dt;
    this.speech = Math.max(0, this.speech - dt);
    const pressed = CLICKS.some((t) => this.keyed >= t && this.keyed < t + 0.11);
    radio.slide('key', pressed ? 1 : 0);
    radio.lamp('light', pressed ? 2.5 : this.speech > 0 ? 1.4 : 0, pressed ? 0xff2010 : 0x30ff50);
    radio.update(camera);
  }

  private aircraft(h: HelicopterSnapshot, dt: number, camera: THREE.PerspectiveCamera): void {
    const { craft } = this;
    if (!craft) return;
    craft.group.position.set(h.position.x, h.position.y, h.position.z);
    craft.group.rotation.set(h.pitch, h.yaw, -h.roll, 'YXZ');
    craft.update(dt, { speed: 1, load: h.load, weight: h.phase === 'waiting' ? 1 : 0 });
    // The door is slid back on the approach, by somebody who has done it a hundred times.
    const open = h.phase === 'landing' || h.phase === 'waiting' || h.phase === 'lifting' ? 1 : 0;
    this.door += Math.max(-dt * 0.7, Math.min(dt * 0.7, open - this.door));
    craft.door('l', this.door);
    craft.door('r', this.door);
    craft.prop.update(camera);
    craft.lights(this.clock);
  }
  private door = 0;

  /** Rounds are too fast to follow and just slow enough to leave a line. */
  private fly(dt: number): void {
    for (let i = this.rounds.length - 1; i >= 0; i--) {
      const r = this.rounds[i]!;
      const head = Math.min(r.length, r.along + r.speed * Math.max(dt, 1 / 240));
      const from = pointOn(r.path, r.along);
      const to = pointOn(r.path, head);
      b.copy(to).sub(from);
      const length = b.length();
      r.mesh.visible = length > 0.01;
      r.mesh.position.copy(from).addScaledVector(b, 0.5);
      if (length > 0) r.mesh.quaternion.setFromUnitVectors(up, b.divideScalar(length));
      r.mesh.scale.set(1, Math.max(0.01, length), 1);
      if (r.along >= r.length) {
        this.group.remove(r.mesh);
        r.mesh.geometry.dispose();
        this.rounds.splice(i, 1);
      } else r.along = head;
    }
  }

  /** Before the next run: numbers start again, so nothing of the last one may be taken for something new. */
  reset(): void {
    for (const name of this.pool.keys()) this.giveBack(name);
    for (const r of this.rounds) {
      this.group.remove(r.mesh);
      r.mesh.geometry.dispose();
    }
    this.rounds.length = 0;
  }
}

function pointOn(path: readonly V3[], along: number): THREE.Vector3 {
  let left = along;
  for (let i = 1; i < path.length; i++) {
    const from = vec(path[i - 1]!);
    const to = vec(path[i]!);
    const d = from.distanceTo(to);
    if (left <= d) return from.lerp(to, d > 0 ? left / d : 0);
    left -= d;
  }
  return vec(path[path.length - 1]!);
}

function thing(kind: HuntSnapshot['loose'][number]['kind']): THREE.Object3D {
  const g = new THREE.Group();
  const pot = (r: number, height: number, color: number): THREE.Mesh =>
    part(new THREE.LatheGeometry([[0, 0], [r * 0.7, 0], [r, height], [r * 1.08, height], [r * 1.08, height * 0.9], [r * 0.88, height * 0.88], [r * 0.62, 0.02]].map(([x, y]) => new THREE.Vector2(x, y)), 20), paint(color, 0.85), 0, -r, 0);
  if (kind === 'can') g.add(part(new THREE.CylinderGeometry(0.033, 0.033, 0.12, 16), paint(0x9aa0a5, 0.35, 0.8)));
  else if (kind === 'pot') g.add(pot(0.15, 0.27, 0x9a5a38));
  else if (kind === 'bucket') g.add(pot(0.15, 0.28, 0x486a86));
  else if (kind === 'crate') {
    for (let y = -0.2; y < 0.25; y += 0.13) g.add(part(box(0.46, 0.09, 0.02), paint(0x9c7b50, 0.85), 0, y, 0.2), part(box(0.46, 0.09, 0.02), paint(0x9c7b50, 0.85), 0, y, -0.2), part(box(0.02, 0.09, 0.4), paint(0x8d6d45, 0.85), 0.22, y, 0), part(box(0.02, 0.09, 0.4), paint(0x8d6d45, 0.85), -0.22, y, 0));
    g.add(part(box(0.44, 0.02, 0.4), paint(0x8d6d45, 0.85), 0, -0.24, 0));
  } else {
    const plastic = paint(0xd2cfc6, 0.55);
    g.add(part(box(0.42, 0.03, 0.42), plastic, 0, 0.18, 0), part(box(0.42, 0.42, 0.03), plastic, 0, 0.42, 0.2));
    for (const x of [-0.18, 0.18]) for (const z of [-0.18, 0.18]) g.add(part(new THREE.CylinderGeometry(0.016, 0.014, 0.43, 8), plastic, x, -0.04, z));
  }
  return g;
}

function pigeon(): THREE.Object3D {
  const g = new THREE.Group();
  const grey = paint(0x5d646d, 0.8);
  g.add(part(new THREE.SphereGeometry(0.07, 12, 8).scale(0.85, 0.85, 1.7), grey, 0, 0.12, 0), part(new THREE.SphereGeometry(0.033, 10, 8), paint(0x39424c, 0.6), 0, 0.22, -0.09), part(box(0.06, 0.012, 0.12), paint(0x3c4249, 0.8), 0, 0.11, 0.15));
  return g;
}
