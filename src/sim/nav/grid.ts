import type { CollisionWorld } from '../collision';
import { clamp, v3, type V3 } from '../vec';

/** Eight directions, counter-clockwise from +X. Odd ones are diagonal. */
export const DIRS: readonly (readonly [number, number])[] = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]];

/** Steepest ground that counts as walkable, and the highest step a foot takes without a traversal. */
const FLAT = 0.72;
export const STEP_UP = 0.42;
const BODY_R = 0.24;

export interface Bounds {
  min: V3;
  max: V3;
}

/**
 * Every place a person can stand, sampled on a square grid with any number of storeys per column. Cells are
 * plain numbers; everything about them is in typed arrays so a whole district stays small.
 */
export class NavGrid {
  readonly nx: number;
  readonly nz: number;
  count = 0;
  /** First cell of each column; the cells of a column follow each other from high to low. */
  readonly start: Uint32Array;
  y: Float32Array = new Float32Array(0);
  column: Uint32Array = new Uint32Array(0);
  surface: Uint8Array = new Uint8Array(0);
  /** One bit per direction that can be walked. */
  walk: Uint8Array = new Uint8Array(0);
  /** Cells to the nearest place that cannot be walked, capped at 7. 0 stands on the rim. */
  room: Uint8Array = new Uint8Array(0);
  /** 1 when nothing is above the cell. */
  sky: Uint8Array = new Uint8Array(0);
  /** How many things stand on the cell just now: glass, foam. Closed cells cannot be entered. */
  shut: Uint8Array = new Uint8Array(0);

  constructor(
    readonly bounds: Bounds,
    readonly size = 0.5,
  ) {
    this.nx = Math.ceil((bounds.max.x - bounds.min.x) / size);
    this.nz = Math.ceil((bounds.max.z - bounds.min.z) / size);
    this.start = new Uint32Array(this.nx * this.nz + 1);
  }

  /** Drops rays through every column and keeps the surfaces with room for a standing body. */
  static sample(world: CollisionWorld, bounds: Bounds, size = 0.5): NavGrid {
    const g = new NavGrid(bounds, size);
    const ys: number[] = [];
    const cols: number[] = [];
    const surfaces: number[] = [];
    const sky: number[] = [];
    const down = v3(0, -1, 0);
    for (let c = 0; c < g.nx * g.nz; c++) {
      g.start[c] = ys.length;
      const x = bounds.min.x + ((c % g.nx) + 0.5) * size;
      const z = bounds.min.z + (Math.floor(c / g.nx) + 0.5) * size;
      let top = bounds.max.y + 1;
      let open = 1;
      for (let layer = 0; layer < 24; layer++) {
        const hit = world.raycast({ x, y: top, z }, down, top - bounds.min.y + 1);
        if (!hit) break;
        const y = hit.point.y;
        top = y - 0.05;
        const above = ys.length > (g.start[c] as number) ? (ys[ys.length - 1] as number) : Infinity;
        if (hit.face.y > FLAT && above - y > 0.3 && !world.blocked({ x, y: y + BODY_R + 0.22, z }, { x, y: y + 1.5, z }, BODY_R)) {
          ys.push(y);
          cols.push(c);
          surfaces.push(hit.surface);
          sky.push(open);
        }
        open = 0;
      }
    }
    g.start[g.nx * g.nz] = ys.length;
    g.adopt(ys, cols, surfaces, sky);
    g.connect(world);
    g.prune(world);
    g.measureRoom();
    return g;
  }

  /** Whether a step off the rim of a roofed place leads out under the sky, as it does from a balcony or a parking deck. */
  private leadsOut(world: CollisionWorld, c: number): boolean {
    const p = this.at(c);
    const from = { x: p.x, y: p.y + 1.1, z: p.z };
    return [0, 2, 4, 6].some((d) => {
      if (this.walk[c]! & (1 << d)) return false;
      const [dx, dz] = DIRS[d] as readonly [number, number];
      const out = { x: p.x + dx * 1.3, y: p.y + 1.1, z: p.z + dz * 1.3 };
      return world.clear(from, out) && !world.raycast(out, v3(0, 1, 0), 120);
    });
  }

  /** Forgets what no body can get into: hollow walls, sealed volumes, tops smaller than `least` cells. */
  private prune(world: CollisionWorld, least = 10): void {
    const keep = new Uint8Array(this.count);
    const seen = new Uint8Array(this.count);
    for (let s = 0; s < this.count; s++) {
      if (seen[s]) continue;
      const part = [s];
      seen[s] = 1;
      let open = false;
      for (let i = 0; i < part.length; i++) {
        const c = part[i] as number;
        open ||= this.sky[c] === 1;
        for (let d = 0; d < 8; d += 2) {
          const n = this.next(c, d);
          if (n < 0 || seen[n]) continue;
          seen[n] = 1;
          part.push(n);
        }
      }
      if (part.length >= least && (open || part.some((c) => this.leadsOut(world, c)))) for (const c of part) keep[c] = 1;
    }
    const old = { y: this.y, column: this.column, surface: this.surface, sky: this.sky, walk: this.walk };
    const left = Array.from({ length: this.count }, (_, c) => c).filter((c) => keep[c]);
    const pick = (a: ArrayLike<number>): number[] => left.map((c) => a[c] as number);
    this.adopt(pick(old.y), pick(old.column), pick(old.surface), pick(old.sky));
    this.walk.set(pick(old.walk));
    let c = 0;
    for (let col = 0; col < this.nx * this.nz; col++) {
      this.start[col] = c;
      while (c < this.count && this.column[c] === col) c++;
    }
    this.start[this.nx * this.nz] = c;
  }

  adopt(y: ArrayLike<number>, column: ArrayLike<number>, surface: ArrayLike<number>, sky: ArrayLike<number>): void {
    this.count = y.length;
    this.y = Float32Array.from(y);
    this.column = Uint32Array.from(column);
    this.surface = Uint8Array.from(surface);
    this.sky = Uint8Array.from(sky);
    this.walk = new Uint8Array(this.count);
    this.room = new Uint8Array(this.count);
    this.shut = new Uint8Array(this.count);
  }

  /** Closes the cells within `r` of a segment on the ground. Hand the result to `open` when the thing is gone. */
  close(a: V3, b: V3, r: number): number[] {
    const cells = new Set<number>();
    const n = Math.ceil(Math.hypot(b.x - a.x, b.z - a.z) / (this.size / 2)) + 1;
    for (let i = 0; i <= n; i++) {
      const p = { x: a.x + ((b.x - a.x) * i) / n, y: a.y, z: a.z + ((b.z - a.z) * i) / n };
      const k = Math.ceil(r / this.size);
      for (let dx = -k; dx <= k; dx++) {
        for (let dz = -k; dz <= k; dz++) {
          const c = this.inColumn(this.columnAt(p.x + dx * this.size, p.z + dz * this.size), p.y, 1.3);
          if (c < 0) continue;
          const q = this.at(c);
          if (Math.hypot(q.x - p.x, q.z - p.z) <= r) cells.add(c);
        }
      }
    }
    for (const c of cells) this.shut[c]!++;
    return [...cells];
  }
  open(cells: readonly number[]): void {
    for (const c of cells) if (this.shut[c]! > 0) this.shut[c]!--;
  }

  private connect(world: CollisionWorld): void {
    for (let c = 0; c < this.count; c++) {
      for (let d = 0; d < 4; d++) {
        const n = this.beside(c, d, STEP_UP);
        if (n < 0) continue;
        const a = this.at(c);
        const b = this.at(n);
        const y = Math.max(a.y, b.y);
        const m = { x: (a.x + b.x) / 2, y: y + BODY_R + 0.2, z: (a.z + b.z) / 2 };
        if (world.blocked(m, { ...m, y: y + 1.5 }, BODY_R - 0.04)) continue;
        this.walk[c]! |= 1 << d;
        this.walk[n]! |= 1 << (d + 4);
      }
    }
    // A diagonal needs both of its straight neighbours, or a body would cut the corner of a wall or an edge.
    for (let c = 0; c < this.count; c++) {
      for (let d = 1; d < 8; d += 2) {
        if (this.walk[c]! & (1 << d) && !(this.walk[c]! & (1 << (d - 1)) && this.walk[c]! & (1 << ((d + 1) & 7)))) this.walk[c]! &= ~(1 << d);
      }
    }
    for (let c = 0; c < this.count; c++) {
      for (let d = 1; d < 8; d += 2) {
        if (!(this.walk[c]! & (1 << d))) continue;
        const n = this.beside(c, d, STEP_UP);
        if (n < 0 || !(this.walk[n]! & (1 << ((d + 4) & 7)))) this.walk[c]! &= ~(1 << d);
      }
    }
  }

  private measureRoom(): void {
    const queue: number[] = [];
    this.room.fill(255);
    for (let c = 0; c < this.count; c++) {
      if ((this.walk[c]! & 0b01010101) !== 0b01010101) {
        this.room[c] = 0;
        queue.push(c);
      }
    }
    for (let i = 0; i < queue.length; i++) {
      const c = queue[i] as number;
      const r = this.room[c]!;
      if (r >= 7) continue;
      for (let d = 0; d < 8; d += 2) {
        const n = this.next(c, d);
        if (n >= 0 && this.room[n]! > r + 1) {
          this.room[n] = r + 1;
          queue.push(n);
        }
      }
    }
    for (let c = 0; c < this.count; c++) if (this.room[c]! > 7) this.room[c] = 7;
  }

  /** Centre of a cell on its surface. */
  at(c: number): V3 {
    const col = this.column[c]!;
    return { x: this.bounds.min.x + ((col % this.nx) + 0.5) * this.size, y: this.y[c]!, z: this.bounds.min.z + (Math.floor(col / this.nx) + 0.5) * this.size };
  }

  columnAt(x: number, z: number): number {
    const i = Math.floor((x - this.bounds.min.x) / this.size);
    const j = Math.floor((z - this.bounds.min.z) / this.size);
    return i < 0 || j < 0 || i >= this.nx || j >= this.nz ? -1 : j * this.nx + i;
  }

  /** The cell in a column whose height is closest to `y`, within `reach`. */
  inColumn(col: number, y: number, reach: number): number {
    if (col < 0) return -1;
    let best = -1;
    let gap = reach;
    for (let c = this.start[col]!; c < this.start[col + 1]!; c++) {
      const d = Math.abs(this.y[c]! - y);
      if (d <= gap) {
        gap = d;
        best = c;
      }
    }
    return best;
  }

  /** Column next to `col`, or −1 outside the map. */
  step(col: number, dx: number, dz: number): number {
    const i = (col % this.nx) + dx;
    const j = Math.floor(col / this.nx) + dz;
    return i < 0 || j < 0 || i >= this.nx || j >= this.nz ? -1 : j * this.nx + i;
  }

  /** The cell beside `c` at about the same height, whether or not the way is open. */
  beside(c: number, d: number, reach: number): number {
    const [dx, dz] = DIRS[d] as readonly [number, number];
    return this.inColumn(this.step(this.column[c]!, dx, dz), this.y[c]!, reach);
  }

  /** Neighbour that can be walked to, or −1. */
  next(c: number, d: number): number {
    if (!(this.walk[c]! & (1 << d))) return -1;
    const n = this.beside(c, d, STEP_UP);
    return n >= 0 && this.shut[n] === 0 ? n : -1;
  }

  /** A wall top, a beam or a corner: nothing to step on along one of the axes. */
  narrow(c: number): boolean {
    const w = this.walk[c]!;
    return (w & 0b00010001) === 0 || (w & 0b01000100) === 0;
  }

  /** The walkable cell nearest to a point, searching outwards. `up` and `down` bound the height difference to the feet; `open` wants sky and elbow room. */
  near(p: V3, radius = 1.5, up = 0.7, down = 1.6, open = false): number {
    const reach = Math.ceil(radius / this.size);
    const i = Math.floor((p.x - this.bounds.min.x) / this.size);
    const j = Math.floor((p.z - this.bounds.min.z) / this.size);
    let best = -1;
    let score = Infinity;
    for (let dj = -reach; dj <= reach; dj++) {
      for (let di = -reach; di <= reach; di++) {
        const a = i + di;
        const b = j + dj;
        if (a < 0 || b < 0 || a >= this.nx || b >= this.nz) continue;
        const col = b * this.nx + a;
        for (let c = this.start[col]!; c < this.start[col + 1]!; c++) {
          const dy = this.y[c]! - p.y;
          if (dy > up || dy < -down || (open && (!this.sky[c] || this.room[c]! < 1))) continue;
          const q = this.at(c);
          const s = (q.x - p.x) ** 2 + (q.z - p.z) ** 2 + (dy * 2) ** 2;
          if (s < score) {
            score = s;
            best = c;
          }
        }
      }
    }
    return best;
  }

  /** True when a body can go straight from one cell to another without leaving walkable cells. */
  straight(from: number, to: number, room = 0): boolean {
    const a = this.at(from);
    const b = this.at(to);
    const n = Math.ceil(Math.hypot(b.x - a.x, b.z - a.z) / (this.size * 0.5));
    let c = from;
    for (let i = 1; i <= n; i++) {
      const col = this.columnAt(a.x + ((b.x - a.x) * i) / n, a.z + ((b.z - a.z) * i) / n);
      const now = this.column[c]!;
      if (col === now) continue;
      const dx = (col % this.nx) - (now % this.nx);
      const dz = Math.floor(col / this.nx) - Math.floor(now / this.nx);
      const d = DIRS.findIndex((q) => q[0] === clamp(dx, -1, 1) && q[1] === clamp(dz, -1, 1));
      c = this.next(c, d);
      if (c < 0 || (this.room[c]! < room && i < n)) return false;
    }
    return c === to;
  }
}
