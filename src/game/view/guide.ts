import * as THREE from 'three/webgpu';
import { uniform } from 'three/tsl';
import type { CollisionWorld } from '../../sim/collision';
import type { NavMap } from '../../sim/nav/graph';
import { RUNNER } from '../../sim/nav/links';
import { dist, distH, dot, lenH, lerp, mad, norm, sub, v3, type V3 } from '../../sim/vec';
import type { Run } from '../run';

/** Metres of way that are drawn ahead, and the metres left at which more of it is worked out. */
const AHEAD = 70;
const MORE = 45;
/** Metres beside the line at which somebody has chosen another way, and gets a new line. */
const ASTRAY = 2.5;
const STEP = 1.3;
const MOST = 128;
/** Seconds between two looks at the way. */
const LOOK = 0.4;
/** Metres over the street below which a place counts as one, and how much longer it feels: the roofs are the way. */
const LOW = 4;
const STREET = 6;

interface Mark {
  at: V3;
  dir: V3;
  /** Metres along the way. */
  s: number;
  /** A bar across the way where the feet leave the roof. */
  bar: boolean;
}

/** The way a runner could take from here, as points to run through and arcs to jump. */
export function wayAhead(map: NavMap, from: V3, to: V3, streetY: (p: V3) => number, crossed: V3 | null = null): { at: V3; leap: V3 | null }[] {
  const out: { at: V3; leap: V3 | null }[] = [];
  const goal = map.grid.near(to, 3, 2, 2);
  let cell = map.locate(from, crossed);
  let last = from;
  let far = 0;
  const shun = (tile: number): number => (map.centre[tile]!.y < streetY(map.centre[tile]!) + LOW ? STREET : 1);
  // The map plans a few dozen metres at a time.
  for (let i = 0; i < 6 && far < AHEAD && cell >= 0 && cell !== goal; i++) {
    const way = map.way(cell, goal, RUNNER, undefined, shun, AHEAD);
    if (!way || way.stages.length === 0) break;
    for (const s of way.stages) {
      out.push({ at: s.at, leap: s.cross ? s.cross.off : null });
      far += distH(last, s.at);
      last = s.at;
    }
    cell = map.grid.near(last, 0.6);
  }
  return out;
}

/** Arrows on the ground along the way to the helicopter, and through the air where there is something to jump. */
export class Guide {
  readonly mesh: THREE.InstancedMesh;
  private readonly paint = uniform(new THREE.Color());
  private marks: Mark[] = [];
  private line: V3[] = [];
  private goal: V3 | null = null;
  private wait = 0;

  constructor(private readonly world: CollisionWorld) {
    // A chevron that points along −Z, one unit wide.
    const shape = new THREE.Shape([[0, 0.42], [0.5, -0.08], [0.5, -0.34], [0, 0.16], [-0.5, -0.34], [-0.5, -0.08]].map(([x, y]) => new THREE.Vector2(x, y)));
    const flat = new THREE.ShapeGeometry(shape).rotateX(-Math.PI / 2);
    const material = new THREE.MeshStandardNodeMaterial({ side: THREE.DoubleSide, roughness: 0.9 });
    material.colorNode = this.paint;
    // Paint in the shade of a wall has to be found as easily as paint in the sun.
    material.emissiveNode = this.paint.mul(0.35);
    this.mesh = new THREE.InstancedMesh(flat, material, MOST);
    this.mesh.castShadow = false;
    this.mesh.frustumCulled = false;
    this.mesh.count = 0;
  }

  /** Which way the line leaves the runner, or null while there is none. */
  get heading(): V3 | null {
    const [a, ...rest] = this.line;
    const b = rest.find((p) => distH(a!, p) > 5) ?? rest.at(-1);
    return a && b && distH(a, b) > 0.5 ? norm(sub({ ...b, y: 0 }, { ...a, y: 0 })) : null;
  }

  update(run: Run, dt: number, color: string): void {
    this.paint.value.set(color);
    this.wait -= dt;
    if (this.wait > 0) return;
    this.wait = LOOK;
    const { player: p, hunt } = run;
    const goal = hunt.goal.position;
    if (!this.goal || dist(goal, this.goal) > 1) this.line = [];
    this.goal = { ...goal };
    const feet = { ...p.position, y: p.position.y - 0.98 };
    const { along, beside, total } = this.place(feet);
    if (p.mode === 'ground' && (beside > ASTRAY || (total - along < MORE && distH(this.line.at(-1) ?? feet, goal) > 3))) this.plan(run, feet);
    this.show(this.place(feet).along);
  }

  /** Where the runner is along the line, how far beside it, and how long it is. */
  private place(p: V3): { along: number; beside: number; total: number } {
    let [along, beside, total] = [0, Infinity, 0];
    for (let i = 1; i < this.line.length; i++) {
      const a = this.line[i - 1]!;
      const d = sub(this.line[i]!, a);
      const l = Math.hypot(d.x, d.y, d.z);
      if (l < 1e-3) continue;
      const t = Math.min(1, Math.max(0, dot(sub(p, a), d) / (l * l)));
      const off = dist(p, mad(a, d, t));
      if (off < beside) [along, beside] = [total + t * l, off];
      total += l;
    }
    return { along, beside, total };
  }

  private plan(run: Run, feet: V3): void {
    const { map, streetY } = run.hunt;
    const way = wayAhead(map, run.player.position, this.goal!, streetY);
    if (way.length === 0) return;
    this.line = [feet];
    this.marks = [];
    let s = 0;
    let next = STEP;
    const put = (a: V3, b: V3, arc: number): void => {
      const d = sub(b, a);
      const l = Math.hypot(d.x, d.y, d.z);
      for (; next <= s + l; next += STEP) {
        const t = (next - s) / l;
        const at = mad(a, d, t);
        const ground = arc > 0 ? null : this.world.raycast({ ...at, y: at.y + 0.9 }, v3(0, -1, 0), 2.2);
        this.marks.push({ at: ground ? { ...at, y: ground.point.y + 0.04 } : { ...at, y: at.y + 0.04 + arc * 4 * t * (1 - t) }, dir: arc > 0 ? { ...d, y: d.y + arc * 4 * (1 - 2 * t) } : d, s: next, bar: false });
      }
      s += l;
      this.line.push(b);
    };
    for (const { at, leap } of way) {
      const from = this.line.at(-1)!;
      if (!leap) {
        put(from, at, 0);
        continue;
      }
      put(from, leap, 0);
      const wide = distH(leap, at);
      if (wide > 1.6) this.marks.push({ at: { ...leap, y: leap.y + 0.05 }, dir: { ...sub(at, leap), y: 0 }, s, bar: true });
      put(leap, at, Math.max(0.5, Math.min(1.3, wide * 0.22)) + Math.max(0, at.y - leap.y) * 0.5);
    }
  }

  private show(along: number): void {
    let n = 0;
    for (const m of this.marks) {
      // Nothing under the feet, and an end that thins out instead of breaking off.
      const far = m.s - along;
      if (far < 1.6 || far > AHEAD || n >= MOST) continue;
      const size = lerp(0.62, 0.25, Math.max(0, (far - AHEAD * 0.6) / (AHEAD * 0.4)));
      const flat = lenH(m.dir) || 1;
      e.set(Math.atan2(m.dir.y, flat), Math.atan2(-m.dir.x, -m.dir.z), 0, 'YXZ');
      q.setFromEuler(e);
      scale.set(m.bar ? 1.9 : size, 1, m.bar ? 0.5 : size);
      this.mesh.setMatrixAt(n++, matrix.compose(position.set(m.at.x, m.at.y, m.at.z), q, scale));
    }
    this.mesh.count = n;
    this.mesh.instanceMatrix.needsUpdate = true;
  }

  dispose(): void {
    this.mesh.removeFromParent();
    this.mesh.geometry.dispose();
    (this.mesh.material as THREE.Material).dispose();
  }
}

const e = new THREE.Euler();
const q = new THREE.Quaternion();
const matrix = new THREE.Matrix4();
const position = new THREE.Vector3();
const scale = new THREE.Vector3();
