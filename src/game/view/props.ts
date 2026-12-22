/**
 * Things of the hunt as meshes: drones, foam, pots, washing, birds, glass, dropped guns, rounds in flight, the helicopter.
 * `kestrel` is a plain stand-in until docs/props.md has the real model: nose along −Z, children called `rotor` turn.
 */
import * as THREE from 'three/webgpu';
import { prop } from '../../character/props';
import { Gaivota } from '../../props/gaivota';
import { HeroLoader } from '../../props/hero';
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


function kestrel(): THREE.Group {
  const g = new THREE.Group();
  const shell = paint(0x2a2d30, 0.5);
  g.add(part(new THREE.CapsuleGeometry(0.1, 0.24, 6, 16).rotateX(Math.PI / 2), shell), part(new THREE.SphereGeometry(0.05, 16, 12), paint(0x0a0b0c, 0.1), 0, -0.07, -0.16));
  for (const [x, z] of [[-1, -1], [1, -1], [-1, 1], [1, 1]] as const) {
    const arm = part(new THREE.CylinderGeometry(0.012, 0.012, 0.42, 8).rotateZ(Math.PI / 2).rotateY(-Math.atan2(z, x)), shell, x * 0.17, 0.02, z * 0.14);
    const rotor = part(box(0.36, 0.004, 0.024), paint(0x111214, 0.6), x * 0.33, 0.065, z * 0.27);
    rotor.name = 'rotor';
    g.add(arm, rotor);
  }
  return g;
}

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

  /** The helicopter is far off when a run begins, so nobody waits for it. */
  async load(flow: FlowRenderer): Promise<void> {
    this.craft = await Gaivota.load(new HeroLoader(flow), flow);
    this.group.add(this.craft.group);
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
  event(e: GameEvent, muzzle: (by: number | 'runner') => THREE.Vector3 | null): void {
    if (e.type !== 'shot' || e.path.length < 2) return;
    const seen = muzzle(e.by);
    const path = seen ? [{ x: seen.x, y: seen.y, z: seen.z }, ...e.path.slice(1)] : e.path;
    const mesh = part(new THREE.CylinderGeometry(0.006, 0.006, 1, 5), paint(0xffd9a0, 1, 0, 3));
    mesh.castShadow = false;
    this.group.add(mesh);
    const length = path.slice(1).reduce((s, p, i) => s + vec(p).distanceTo(vec(path[i]!)), 0);
    this.rounds.push({ mesh, path, along: 0, length, speed: e.weapon === 'rifle' ? 700 : 340 });
  }

  /** Without `heli` somebody else flies the helicopter. */
  update(h: HuntSnapshot, heli: HelicopterSnapshot | null, dt: number, camera: THREE.PerspectiveCamera): void {
    const eye = camera.position;
    this.clock += dt;
    this.used = new Set();
    for (const u of h.units) {
      if (u.laser) this.line('laser', u.id, u.laser.from, u.laser.to, u.laser.lock >= 1 ? 0.008 : 0.004, paint(0xff1a28, 1, 0, 4));
      if (u.glint > 0.25) {
        const { eye: at } = u.body;
        const flash = this.take('glint', u.id, () => part(new THREE.SphereGeometry(1, 10, 8), paint(0xfff6e0, 1, 0, 30)));
        flash.position.set(at.x, at.y, at.z);
        flash.scale.setScalar(0.03 + u.glint * 0.0014 * eye.distanceTo(flash.position));
      }
    }
    for (const f of h.foam) {
      const m = this.take('foam', f.id, () => part(lump(3), paint(0xcfc7ae, 0.9)));
      m.position.set(f.position.x, f.position.y, f.position.z);
      m.scale.setScalar(Math.max(0.01, f.phase === 'crumble' ? f.radius * (1 - f.time * 0.6) : f.radius));
    }
    for (const k of h.kestrels) {
      const m = this.take('kestrel', k.id, kestrel);
      m.position.set(k.position.x, k.position.y, k.position.z);
      m.rotation.set(k.pitch, k.yaw, -k.roll, 'YXZ');
      m.children.forEach((c, i) => c.name === 'rotor' && (c.rotation.y = this.clock * (90 + i) * (0.2 + k.throttle)));
      if (k.tether) this.line('tether', k.id, k.position, k.tether.end, 0.008, paint(0x101418, 0.6));
    }
    for (const i of h.items) {
      const m = this.take('item', i.id, () => {
        const lying = new THREE.Group();
        const gun = prop('handgun');
        gun.position.set(0, 0.016, 0);
        gun.rotation.z = Math.PI / 2;
        lying.add(gun);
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
    for (const name of this.pool.keys()) if (!this.used.has(name)) this.giveBack(name);

    if (heli) this.aircraft(heli, dt, camera);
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

function lump(seed: number): THREE.BufferGeometry {
  const g = new THREE.IcosahedronGeometry(1, 5);
  const p = g.getAttribute('position');
  for (let i = 0; i < p.count; i++) {
    a.fromBufferAttribute(p, i);
    const n = Math.sin(a.x * 4.1 + seed) * Math.sin(a.y * 3.7 + seed * 2) * Math.sin(a.z * 4.4) + 0.5 * Math.sin(a.x * 9 + a.y * 7 + seed) * Math.sin(a.z * 8);
    a.multiplyScalar(1 + 0.13 * n);
    p.setXYZ(i, a.x, a.y, a.z);
  }
  g.computeVertexNormals();
  return g;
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
