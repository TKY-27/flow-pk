/**
 * A shirt on a line in the wind. Real cloth in the small: points held together by threads, pegged at the shoulders,
 * heavy at the hem because it is not quite dry. The gust is the only thing that is directed.
 */
import * as THREE from 'three/webgpu';
import type { V3 } from '../sim/vec';
import type { Act } from './film';
import { along, type Keys } from './operator';

const DT = 1 / 120;
const PASSES = 14;
/** Half of the outline of a shirt hung upside up by its shoulders, metres: x out from the middle, y down from the line. */
const COLS = 21;
const ROWS = 25;
const WIDTH = 0.53;
const LENGTH = 0.71;
const SLEEVE = { cols: 7, rows: 10, width: 0.17, length: 0.24 };

interface Sheet {
  cols: number;
  rows: number;
  first: number;
}

export class Shirt implements Act {
  readonly object = new THREE.Group();
  private readonly at: Float32Array;
  private readonly was: Float32Array;
  private readonly rest: Float32Array;
  private readonly calm: Float32Array;
  private readonly threads: number[] = [];
  private readonly lengths: number[] = [];
  private readonly pinned = new globalThis.Set<number>();
  private readonly geometry = new THREE.BufferGeometry();
  private time = 0;
  private owed = 0;
  private readonly triangles: number[] = [];

  /**
   * `peg` is the middle of the line. The line runs along `across`, `out` points away from the wall, both horizontal and of
   * length 1. `gust` is the speed of the wind in m/s over the time of the shot, blowing along `wind`.
   */
  constructor(private readonly peg: V3, private readonly across: V3, private readonly out: V3, private readonly wall: number, private readonly wind: V3, private readonly gust: Keys, color = 0xc9d3d8) {
    const points: number[] = [];
    const uv: number[] = [];
    const sheet = (cols: number, rows: number, place: (u: number, v: number) => [number, number, number]): Sheet => {
      const first = points.length / 3;
      for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
        const [x, y, z] = place(c / (cols - 1), r / (rows - 1));
        points.push(peg.x + across.x * x + out.x * z, peg.y - y, peg.z + across.z * x + out.z * z);
        uv.push(x * 4, y * 4);
      }
      for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
        const i = first + r * cols + c;
        if (c + 1 < cols) this.tie(i, i + 1, points);
        if (r + 1 < rows) this.tie(i, i + cols, points);
        if (c + 1 < cols && r + 1 < rows) {
          this.tie(i, i + cols + 1, points);
          this.tie(i + 1, i + cols, points);
          this.triangles.push(i, i + cols, i + 1, i + 1, i + cols, i + cols + 1);
        }
        // Every second thread along: what little stiffness wet cotton has.
        if (c + 2 < cols) this.tie(i, i + 2, points);
        if (r + 2 < rows) this.tie(i, i + 2 * cols, points);
      }
      return { cols, rows, first };
    };
    // Shoulders fall towards the sleeves, the neck is a shallow bow, the hem is a little longer at the back.
    const slope = (u: number): number => 0.055 * Math.abs(2 * u - 1) ** 1.5 + 0.075 * Math.max(0, 1 - (Math.abs(2 * u - 1) / 0.36) ** 2);
    const body = (front: boolean) => (u: number, v: number): [number, number, number] => [(u - 0.5) * WIDTH, slope(u) * (1 - v) * (front ? 1 : 0.55) + v * (LENGTH + (front ? 0 : 0.03)), front ? 0.012 : -0.012];
    const sheets = [sheet(COLS, ROWS, body(true)), sheet(COLS, ROWS, body(false))];
    for (const side of [-1, 1] as const) for (const front of [true, false]) {
      const s = sheet(SLEEVE.cols, SLEEVE.rows, (u, v) => {
        // From the seam outward and down: a short sleeve hangs almost straight.
        const x = side * (WIDTH / 2 + 0.004 + v * SLEEVE.length * 0.42 + u * 0.0);
        return [x - side * u * 0.02 * (1 - v), 0.055 + u * SLEEVE.width + v * SLEEVE.length * 0.86, front ? 0.012 : -0.012];
      });
      const trunk = sheets[front ? 0 : 1]!;
      for (let c = 0; c < s.cols; c++) {
        const row = Math.round((c / (s.cols - 1)) * (SLEEVE.width / LENGTH) * (ROWS - 1));
        this.join(s.first + c, trunk.first + row * COLS + (side < 0 ? 0 : COLS - 1));
      }
      if (front) sheets.push(s);
      else {
        const other = sheets.at(-1)!;
        for (let r = 0; r < s.rows; r++) for (const c of [0, s.cols - 1]) this.join(other.first + r * s.cols + c, s.first + r * s.cols + c);
      }
    }
    // Side seams and shoulders close the body. Hem and cuffs stay open.
    const [front, back] = sheets as [Sheet, Sheet];
    for (let r = 0; r < ROWS; r++) for (const c of [0, COLS - 1]) this.join(front.first + r * COLS + c, back.first + r * COLS + c);
    for (let c = 0; c < COLS; c++) if (Math.abs((2 * c) / (COLS - 1) - 1) > 0.36) this.join(front.first + c, back.first + c);
    for (const s of [front, back]) for (const c of [2, 3, COLS - 4, COLS - 3]) this.pinned.add(s.first + c);

    this.rest = new Float32Array(points);
    this.at = new Float32Array(points);
    this.was = new Float32Array(points);
    this.geometry.setAttribute('position', new THREE.BufferAttribute(this.at, 3).setUsage(THREE.DynamicDrawUsage));
    this.geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
    this.geometry.setIndex(this.triangles);
    const cloth = new THREE.MeshStandardNodeMaterial({ color, roughness: 0.92, side: THREE.DoubleSide });
    const mesh = new THREE.Mesh(this.geometry, cloth);
    mesh.castShadow = mesh.receiveShadow = true;
    mesh.frustumCulled = false;
    this.object.add(mesh, ...this.hardware());

    this.calm = this.at.slice();
  }

  /** Lets the cloth hang before anybody looks. Four milliseconds a frame, so that whatever is on the screen goes on. */
  async settle(): Promise<void> {
    this.time = -100;
    for (let i = 0; i < 170; ) {
      const until = performance.now() + 4;
      while (i < 170 && performance.now() < until) {
        this.step(5, 0.975);
        i++;
      }
      await new Promise((r) => requestAnimationFrame(r));
    }
    this.calm.set(this.at);
    this.reset();
  }

  /** The line between two brackets, and four wooden pegs. */
  private hardware(): THREE.Object3D[] {
    const { peg, across, out, wall } = this;
    const steel = new THREE.MeshStandardNodeMaterial({ color: 0x8b9094, roughness: 0.55, metalness: 0.7 });
    const wood = new THREE.MeshStandardNodeMaterial({ color: 0xb08a5c, roughness: 0.8 });
    const bar = (a: V3, b: V3, radius: number, material: THREE.Material): THREE.Mesh => {
      const from = new THREE.Vector3(a.x, a.y, a.z);
      const to = new THREE.Vector3(b.x, b.y, b.z);
      const m = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, from.distanceTo(to), 8), material);
      m.position.copy(from).lerp(to, 0.5);
      m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), to.sub(from).normalize());
      m.castShadow = true;
      return m;
    };
    const point = (x: number, y: number, z: number): V3 => ({ x: peg.x + across.x * x + out.x * z, y: peg.y + y, z: peg.z + across.z * x + out.z * z });
    const list = [bar(point(-0.95, 0.012, 0), point(0.95, 0.012, 0), 0.0016, steel)];
    for (const x of [-0.95, 0.95]) list.push(bar(point(x, 0.012, 0.02), point(x, 0.012, -wall), 0.006, steel), bar(point(x, 0.012, 0), point(x, -0.2, -wall), 0.005, steel));
    for (const x of [-0.2, 0.2]) {
      const m = new THREE.Mesh(new THREE.BoxGeometry(0.011, 0.066, 0.012), wood);
      const p = point(x, 0.002, 0);
      m.position.set(p.x, p.y, p.z);
      m.rotation.y = Math.atan2(across.x, across.z) + Math.PI / 2;
      m.castShadow = true;
      list.push(m);
    }
    return list;
  }

  private tie(a: number, b: number, points: readonly number[]): void {
    this.threads.push(a, b);
    this.lengths.push(Math.hypot(points[a * 3]! - points[b * 3]!, points[a * 3 + 1]! - points[b * 3 + 1]!, points[a * 3 + 2]! - points[b * 3 + 2]!));
  }
  private join(a: number, b: number): void {
    this.threads.push(a, b);
    this.lengths.push(0.003);
  }

  reset(): void {
    this.at.set(this.calm);
    this.was.set(this.calm);
    this.time = this.owed = 0;
    this.show();
  }

  update(_t: number, dt: number): void {
    this.owed += dt;
    while (this.owed >= DT) {
      this.owed -= DT;
      this.time += DT;
      this.step();
    }
    this.show();
  }

  private show(): void {
    this.geometry.computeVertexNormals();
    this.geometry.attributes.position!.needsUpdate = true;
  }

  private step(passes = PASSES, keep = 0.994): void {
    const { at, was, rest, pinned, threads, lengths, triangles, time, peg, out, wall } = this;
    const speed = time < 0 ? 0.4 : along(this.gust, time);
    const n = at.length / 3;
    const push = new Float32Array(at.length);
    // Wind pushes on what stands across it. It comes round the edge of the roof in lumps of about a metre.
    for (let i = 0; i < triangles.length; i += 3) {
      const [a, b, c] = [triangles[i]! * 3, triangles[i + 1]! * 3, triangles[i + 2]! * 3];
      const ux = at[b]! - at[a]!;
      const uy = at[b + 1]! - at[a + 1]!;
      const uz = at[b + 2]! - at[a + 2]!;
      const vx = at[c]! - at[a]!;
      const vy = at[c + 1]! - at[a + 1]!;
      const vz = at[c + 2]! - at[a + 2]!;
      const nx = uy * vz - uz * vy;
      const ny = uz * vx - ux * vz;
      const nz = ux * vy - uy * vx;
      const size = Math.hypot(nx, ny, nz) || 1;
      const lump = 1 + 0.55 * Math.sin(time * 5.3 + at[a + 1]! * 4.1 + at[a + 2]! * 3) + 0.35 * Math.sin(time * 9.7 + at[a]! * 7 - at[a + 1]! * 5);
      const w = speed * lump;
      const v = 1 / DT;
      const rx = this.wind.x * w - (at[a]! - was[a]!) * v;
      const ry = this.wind.y * w + 0.12 * w - (at[a + 1]! - was[a + 1]!) * v;
      const rz = this.wind.z * w - (at[a + 2]! - was[a + 2]!) * v;
      const across = (rx * nx + ry * ny + rz * nz) / size;
      // 0.6 rho area v² over the mass of the cloth: 160 g/m², half as much again in water.
      const f = (0.6 * across * Math.abs(across)) / 0.24 / 3 / 2;
      for (const k of [a, b, c]) {
        push[k]! += (f * nx) / size;
        push[k + 1]! += (f * ny) / size;
        push[k + 2]! += (f * nz) / size;
      }
    }
    for (let i = 0; i < n; i++) {
      if (pinned.has(i)) continue;
      for (let k = 0; k < 3; k++) {
        const j = i * 3 + k;
        const now = at[j]!;
        at[j] = now + (now - was[j]!) * keep + (push[j]! + (k === 1 ? -9.81 : 0)) * DT * DT;
        was[j] = now;
      }
    }
    for (let pass = 0; pass < passes; pass++) for (let i = 0, k = 0; i < threads.length; i += 2, k++) {
      const a = threads[i]! * 3;
      const b = threads[i + 1]! * 3;
      const dx = at[b]! - at[a]!;
      const dy = at[b + 1]! - at[a + 1]!;
      const dz = at[b + 2]! - at[a + 2]!;
      const d = Math.hypot(dx, dy, dz) || 1e-6;
      const s = (0.5 * (d - lengths[k]!)) / d;
      const pa = pinned.has(a / 3) ? 0 : pinned.has(b / 3) ? 2 : 1;
      const pb = pinned.has(b / 3) ? 0 : pinned.has(a / 3) ? 2 : 1;
      at[a]! += dx * s * pa;
      at[a + 1]! += dy * s * pa;
      at[a + 2]! += dz * s * pa;
      at[b]! -= dx * s * pb;
      at[b + 1]! -= dy * s * pb;
      at[b + 2]! -= dz * s * pb;
    }
    for (const i of pinned) for (let k = 0; k < 3; k++) at[i * 3 + k] = rest[i * 3 + k]!;
    // The wall is there.
    for (let i = 0; i < n; i++) {
      const j = i * 3;
      const depth = (at[j]! - peg.x) * out.x + (at[j + 2]! - peg.z) * out.z + wall - 0.006;
      if (depth < 0) {
        at[j]! -= out.x * depth;
        at[j + 2]! -= out.z * depth;
      }
    }
  }
}
