/**
 * Things of the hunt as meshes: drones, foam, pots, washing, birds, glass, dropped guns, rounds in flight, the helicopter.
 * `kestrel` and `helicopter` are plain stand-ins until docs/props.md has the real models. A replacement keeps the same
 * origin and axes: the nose along −Z, the origin at the bottom, and children called `rotor`, `main` and `tail`.
 */
import * as THREE from 'three/webgpu';
import { prop } from '../../character/props';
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

/** A medium rescue twin, 10 m long, sized for a roof that was tested for four tonnes. */
export function helicopter(): THREE.Group {
  const g = new THREE.Group();
  const white = paint(0xd6d9da, 0.35);
  const blue = paint(0x1f3f66, 0.35);
  const dark = paint(0x0c1014, 0.08);
  const steel = paint(0x8a9096, 0.4, 0.8);
  const loft = (stations: readonly (readonly [number, number, number, number])[], from: number, to: number, material: THREE.Material): THREE.Mesh => {
    // Superellipse sections: z, middle height, half width, half height.
    const ring = 28;
    const position: number[] = [];
    const index: number[] = [];
    for (const [z, y, w, h] of stations) for (let i = 0; i <= ring; i++) {
      const a = from + ((to - from) * i) / ring;
      const c = Math.cos(a);
      const s = Math.sin(a);
      position.push(w * Math.sign(c) * Math.abs(c) ** 0.72, y + h * Math.sign(s) * Math.abs(s) ** 0.72, z);
    }
    for (let k = 0; k + 1 < stations.length; k++) for (let i = 0; i < ring; i++) {
      const a = k * (ring + 1) + i;
      index.push(a, a + 1, a + ring + 1, a + 1, a + ring + 2, a + ring + 1);
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(position, 3));
    geometry.setAttribute('uv', new THREE.Float32BufferAttribute(new Float32Array((position.length / 3) * 2), 2));
    geometry.setIndex(index);
    geometry.computeVertexNormals();
    return part(geometry, material);
  };
  const cabin = [[-3.05, 1.18, 0.12, 0.12], [-2.8, 1.2, 0.46, 0.36], [-2.3, 1.3, 0.72, 0.62], [-1.5, 1.45, 0.88, 0.86], [-0.4, 1.5, 0.92, 0.92], [1, 1.52, 0.9, 0.9], [1.9, 1.65, 0.62, 0.68], [2.7, 1.85, 0.32, 0.36], [6.1, 2.1, 0.13, 0.16]] as const;
  g.add(loft(cabin, 0, 2 * Math.PI, white));
  // Glass stands a finger's width proud of the shell, over the upper half of the nose and along the doors.
  const proud = cabin.map(([z, y, w, h]) => [z, y, w + 0.012, h + 0.012] as const);
  g.add(loft(proud.slice(1, 4), 0.18, Math.PI - 0.18, dark));
  for (const [a, b] of [[0.1, 0.72], [Math.PI - 0.72, Math.PI - 0.1]] as const) g.add(loft([[-1.32, 1.46, 0.9, 0.88], [-0.5, 1.5, 0.932, 0.93]], a, b, dark), loft([[-0.32, 1.5, 0.932, 0.932], [0.82, 1.52, 0.915, 0.915]], a, b, dark));
  g.add(loft(proud.slice(4), -0.35, -0.12, blue), loft(proud.slice(4), Math.PI + 0.12, Math.PI + 0.35, blue));
  g.add(part(box(0.9, 0.42, 2.1), white, 0, 2.52, 0.5), part(new THREE.CylinderGeometry(0.09, 0.12, 0.5, 12), steel, 0, 2.95, 0.1));
  for (const x of [-0.42, 0.42]) g.add(part(new THREE.CylinderGeometry(0.12, 0.14, 0.4, 14).rotateX(Math.PI / 2), paint(0x3a3432, 0.6, 0.5), x, 2.55, 1.65));
  g.add(part(box(0.07, 1.5, 0.7), blue, 0, 2.75, 6), part(box(2.1, 0.05, 0.42), white, 0, 2.15, 5));
  for (const x of [-1.05, 1.05]) {
    g.add(part(new THREE.CylinderGeometry(0.045, 0.045, 3.9, 10).rotateX(Math.PI / 2), steel, x, 0.045, -0.2));
    for (const z of [-1.2, 0.9]) {
      const leg = part(new THREE.CylinderGeometry(0.035, 0.035, 0.85, 8), steel, x * 0.78, 0.36, z);
      leg.rotation.z = -Math.sign(x) * 0.72;
      g.add(leg);
    }
  }
  const main = new THREE.Group();
  main.name = 'main';
  main.position.set(0, 3.2, 0.1);
  for (let i = 0; i < 4; i++) {
    const blade = part(box(5.2, 0.03, 0.28), paint(0x2b2e31, 0.7), 2.75, 0, 0);
    const arm = new THREE.Group();
    arm.rotation.y = (i * Math.PI) / 2;
    arm.add(blade);
    main.add(arm);
  }
  const tail = new THREE.Group();
  tail.name = 'tail';
  tail.position.set(0.14, 2.75, 6.1);
  for (let i = 0; i < 2; i++) {
    const blade = part(box(0.02, 1.7, 0.12), paint(0x2b2e31, 0.7));
    blade.rotation.x = (i * Math.PI) / 2;
    tail.add(blade);
  }
  g.add(main, tail, part(new THREE.SphereGeometry(0.06, 10, 8), paint(0xe4002b, 0.3, 0, 1.5), 0, 0.55, 0.2));
  return g;
}

const up = new THREE.Vector3(0, 1, 0);
const a = new THREE.Vector3();
const b = new THREE.Vector3();
const vec = (p: V3): THREE.Vector3 => new THREE.Vector3(p.x, p.y, p.z);

export class Props {
  readonly group = new THREE.Group();
  readonly craft = helicopter();
  private readonly pool = new Map<string, THREE.Object3D>();
  private used = new Set<string>();
  private readonly rounds: { mesh: THREE.Mesh; path: V3[]; along: number; length: number; speed: number }[] = [];
  private clock = 0;

  constructor() {
    this.group.add(this.craft);
  }

  private take(name: string, make: () => THREE.Object3D): THREE.Object3D {
    let m = this.pool.get(name);
    if (!m) {
      m = make();
      this.pool.set(name, m);
      this.group.add(m);
    }
    this.used.add(name);
    m.visible = true;
    return m;
  }

  /** A thin rod between two points. */
  private line(name: string, from: V3, to: V3, radius: number, material: THREE.Material): void {
    const m = this.take(name, () => part(new THREE.CylinderGeometry(1, 1, 1, 6), material));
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

  update(h: HuntSnapshot, heli: HelicopterSnapshot, dt: number, eye: THREE.Vector3): void {
    this.clock += dt;
    this.used = new Set();
    for (const u of h.units) {
      if (u.laser) this.line(`laser${u.id}`, u.laser.from, u.laser.to, u.laser.lock >= 1 ? 0.008 : 0.004, paint(0xff1a28, 1, 0, 4));
      if (u.glint > 0.25) {
        const { eye: at } = u.body;
        const flash = this.take(`glint${u.id}`, () => part(new THREE.SphereGeometry(1, 10, 8), paint(0xfff6e0, 1, 0, 30)));
        flash.position.set(at.x, at.y, at.z);
        flash.scale.setScalar(0.03 + u.glint * 0.0014 * eye.distanceTo(flash.position));
      }
    }
    for (const f of h.foam) {
      const m = this.take(`foam${f.id}`, () => part(lump(f.id), paint(0xcfc7ae, 0.9)));
      m.position.set(f.position.x, f.position.y, f.position.z);
      m.scale.setScalar(Math.max(0.01, f.phase === 'crumble' ? f.radius * (1 - f.time * 0.6) : f.radius));
    }
    for (const k of h.kestrels) {
      const m = this.take(`kestrel${k.id}`, kestrel);
      m.position.set(k.position.x, k.position.y, k.position.z);
      m.rotation.set(k.pitch, k.yaw, -k.roll, 'YXZ');
      m.children.forEach((c, i) => c.name === 'rotor' && (c.rotation.y = this.clock * (90 + i) * (0.2 + k.throttle)));
      if (k.tether) this.line(`tether${k.id}`, k.position, k.tether.end, 0.008, paint(0x101418, 0.6));
    }
    for (const i of h.items) {
      const m = this.take(`item${i.id}`, () => {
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
      const m = this.take(`loose${l.id}`, () => thing(l.kind));
      m.position.set(l.position.x, l.position.y, l.position.z);
      m.rotation.set(l.awake ? l.spin : 0, l.id * 1.7, 0);
    }
    for (const f of h.birds) {
      if (f.flown || Math.hypot(f.position.x - eye.x, f.position.z - eye.z) > 80) continue;
      for (let i = 0; i < f.count; i++) {
        const m = this.take(`bird${f.id}-${i}`, pigeon);
        m.position.set(f.position.x + Math.sin(i * 2.4) * 0.5, f.position.y, f.position.z + Math.cos(i * 2.4) * 0.5);
        m.rotation.y = i * 1.9;
      }
    }
    for (const c of h.sheets) {
      const m = this.take(`sheet${c.id}`, () => part(new THREE.PlaneGeometry(Math.hypot(c.b.x - c.a.x, c.b.z - c.a.z), c.drop).translate(0, -c.drop / 2, 0), paint(0xc9cdd0, 0.95)));
      m.position.set((c.a.x + c.b.x) / 2, c.a.y, (c.a.z + c.b.z) / 2);
      m.rotation.set(Math.atan2(c.swing, c.drop), Math.atan2(-(c.b.z - c.a.z), c.b.x - c.a.x), 0, 'YXZ');
    }
    this.fly(dt);
    for (const [name, m] of this.pool) if (!this.used.has(name)) m.visible = false;

    this.craft.position.set(heli.position.x, heli.position.y, heli.position.z);
    this.craft.rotation.set(heli.pitch, heli.yaw, -heli.roll, 'YXZ');
    this.craft.getObjectByName('main')!.rotation.y = heli.rotor;
    this.craft.getObjectByName('tail')!.rotation.x = heli.rotor * 5.7;
  }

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

  /** Before the next run: numbers start again, so nothing of the last one may be reused under the same name. */
  reset(): void {
    for (const [name, m] of this.pool) {
      this.group.remove(m);
      if (!name.startsWith('item')) m.traverse((o) => o instanceof THREE.Mesh && o.geometry.dispose()); // guns share theirs
    }
    this.pool.clear();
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
