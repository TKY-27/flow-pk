import type { V3 } from './vec';

/** Indexed triangles with one surface id each. Winding and connectivity do not matter: every query is two-sided. */
export interface TriMesh {
  positions: ArrayLike<number>;
  indices: ArrayLike<number>;
  surfaces: ArrayLike<number>;
}

/** A thin round member: bar, rail, rung, pipe or cable. */
export interface Rod {
  a: V3;
  b: V3;
  radius: number;
  surface: number;
}

export interface Hit {
  /** Distance travelled before contact, metres. 0 when already touching. */
  dist: number;
  point: V3;
  /** Unit, facing the query. For a sweep, the direction from the contact to the capsule axis. */
  normal: V3;
  /** Unit plane normal of the triangle, facing the query. */
  face: V3;
  surface: number;
}

export interface Overlap {
  /** How far to move along `normal` to separate. */
  depth: number;
  point: V3;
  normal: V3;
  face: V3;
  surface: number;
}

const LEAF = 4;
const SKIN = 1e-4;

/** A tree of boxes over the triangles of one mesh. Plain arrays, so that a worker can build it. */
export interface Chunk {
  /** 9 floats per triangle, in BVH order. */
  tri: Float32Array;
  surface: Uint16Array;
  /** 6 floats per node: min xyz, max xyz. */
  bounds: Float32Array;
  /** Leaf: first triangle. Inner: index of the right child (the left child follows its parent). */
  link: Uint32Array;
  /** Triangle count for a leaf, 0 for an inner node. */
  count: Uint8Array;
}

export function buildChunk(mesh: TriMesh): Chunk | null {
  const { positions: p, indices } = mesh;
  const total = Math.floor(indices.length / 3);
  const src = new Float32Array(total * 9);
  const lo = new Float32Array(total * 3);
  const hi = new Float32Array(total * 3);
  const kept: number[] = [];
  for (let t = 0; t < total; t++) {
    let ok = true;
    for (let k = 0; k < 3; k++) {
      const v = (indices[t * 3 + k] as number) * 3;
      for (let c = 0; c < 3; c++) {
        const value = p[v + c] as number;
        if (!Number.isFinite(value)) ok = false;
        src[t * 9 + k * 3 + c] = value;
      }
    }
    if (!ok) continue;
    // Drop slivers without area: they have no plane, and their neighbours or edges cover them.
    const o = t * 9;
    const ux = src[o + 3]! - src[o]!, uy = src[o + 4]! - src[o + 1]!, uz = src[o + 5]! - src[o + 2]!;
    const wx = src[o + 6]! - src[o]!, wy = src[o + 7]! - src[o + 1]!, wz = src[o + 8]! - src[o + 2]!;
    const nx = uy * wz - uz * wy, ny = uz * wx - ux * wz, nz = ux * wy - uy * wx;
    if (nx * nx + ny * ny + nz * nz < 1e-14) continue;
    for (let c = 0; c < 3; c++) {
      lo[t * 3 + c] = Math.min(src[o + c]!, src[o + 3 + c]!, src[o + 6 + c]!);
      hi[t * 3 + c] = Math.max(src[o + c]!, src[o + 3 + c]!, src[o + 6 + c]!);
    }
    kept.push(t);
  }
  if (kept.length === 0) return null;

  const order = Uint32Array.from(kept);
  const bounds: number[] = [];
  const link: number[] = [];
  const count: number[] = [];
  const build = (start: number, end: number): void => {
    const node = link.length;
    let ax = Infinity, ay = Infinity, az = Infinity, bx = -Infinity, by = -Infinity, bz = -Infinity;
    for (let i = start; i < end; i++) {
      const t = order[i]! * 3;
      if (lo[t]! < ax) ax = lo[t]!;
      if (lo[t + 1]! < ay) ay = lo[t + 1]!;
      if (lo[t + 2]! < az) az = lo[t + 2]!;
      if (hi[t]! > bx) bx = hi[t]!;
      if (hi[t + 1]! > by) by = hi[t + 1]!;
      if (hi[t + 2]! > bz) bz = hi[t + 2]!;
    }
    bounds.push(ax, ay, az, bx, by, bz);
    link.push(start);
    count.push(0);
    if (end - start <= LEAF) {
      count[node] = end - start;
      return;
    }
    const mid = split(start, end);
    build(start, mid);
    link[node] = link.length;
    build(mid, end);
  };
  /** Binned surface-area split over the widest centroid axis, with a median fallback. */
  const BINS = 12;
  const split = (start: number, end: number): number => {
    let axis = 0;
    let extent = -1;
    let base = 0;
    for (let c = 0; c < 3; c++) {
      let mn = Infinity;
      let mx = -Infinity;
      for (let i = start; i < end; i++) {
        const m = lo[order[i]! * 3 + c]! + hi[order[i]! * 3 + c]!;
        if (m < mn) mn = m;
        if (m > mx) mx = m;
      }
      if (mx - mn > extent) {
        extent = mx - mn;
        axis = c;
        base = mn;
      }
    }
    const centre = (t: number): number => lo[t * 3 + axis]! + hi[t * 3 + axis]!;
    if (extent > 1e-6) {
      const bin = (t: number): number => Math.min(BINS - 1, Math.floor(((centre(t) - base) / extent) * BINS));
      const n = new Array<number>(BINS).fill(0);
      const box = Array.from({ length: BINS }, () => [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity]);
      for (let i = start; i < end; i++) {
        const t = order[i]!;
        const b = bin(t);
        n[b]!++;
        grow(box[b]!, lo, hi, t);
      }
      const rightCost = new Array<number>(BINS).fill(0);
      let acc = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
      let sum = 0;
      for (let b = BINS - 1; b > 0; b--) {
        merge(acc, box[b]!);
        sum += n[b]!;
        rightCost[b] = sum * area(acc);
      }
      acc = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
      sum = 0;
      let best = Infinity;
      let cut = -1;
      for (let b = 0; b < BINS - 1; b++) {
        merge(acc, box[b]!);
        sum += n[b]!;
        if (sum === 0 || sum === end - start) continue;
        const cost = sum * area(acc) + rightCost[b + 1]!;
        if (cost < best) {
          best = cost;
          cut = b;
        }
      }
      if (cut >= 0) {
        let i = start;
        let j = end - 1;
        while (i <= j) {
          if (bin(order[i]!) <= cut) i++;
          else {
            const swap = order[i]!;
            order[i] = order[j]!;
            order[j--] = swap;
          }
        }
        if (i > start && i < end) return i;
      }
    }
    return (start + end) >> 1;
  };
  build(0, order.length);

  const tri = new Float32Array(order.length * 9);
  const surface = new Uint16Array(order.length);
  for (let i = 0; i < order.length; i++) {
    const t = order[i]!;
    tri.set(src.subarray(t * 9, t * 9 + 9), i * 9);
    surface[i] = mesh.surfaces[t] ?? 0;
  }
  return { tri, surface, bounds: Float32Array.from(bounds), link: Uint32Array.from(link), count: Uint8Array.from(count) };
}

function grow(box: number[], lo: Float32Array, hi: Float32Array, t: number): void {
  for (let c = 0; c < 3; c++) {
    box[c] = Math.min(box[c]!, lo[t * 3 + c]!);
    box[c + 3] = Math.max(box[c + 3]!, hi[t * 3 + c]!);
  }
}
function merge(a: number[], b: number[]): void {
  for (let c = 0; c < 3; c++) {
    a[c] = Math.min(a[c]!, b[c]!);
    a[c + 3] = Math.max(a[c + 3]!, b[c + 3]!);
  }
}
function area(b: number[]): number {
  const x = b[3]! - b[0]!, y = b[4]! - b[1]!, z = b[5]! - b[2]!;
  return x < 0 ? 0 : x * y + y * z + z * x;
}

// Closest points between a segment and a triangle, written to module scratch to keep the hot path allocation free.
let cSx = 0, cSy = 0, cSz = 0; // on the segment
let cTx = 0, cTy = 0, cTz = 0; // on the triangle

/** Squared distance from a point to triangle `o`; the closest point goes to cT. Ericson, Real-Time Collision Detection 5.1.5. */
function pointTri(t: Float32Array, o: number, px: number, py: number, pz: number): number {
  const ax = t[o]!, ay = t[o + 1]!, az = t[o + 2]!;
  const abx = t[o + 3]! - ax, aby = t[o + 4]! - ay, abz = t[o + 5]! - az;
  const acx = t[o + 6]! - ax, acy = t[o + 7]! - ay, acz = t[o + 8]! - az;
  const apx = px - ax, apy = py - ay, apz = pz - az;
  const d1 = abx * apx + aby * apy + abz * apz;
  const d2 = acx * apx + acy * apy + acz * apz;
  let v = 0;
  let w = 0;
  if (!(d1 <= 0 && d2 <= 0)) {
    const bpx = apx - abx, bpy = apy - aby, bpz = apz - abz;
    const d3 = abx * bpx + aby * bpy + abz * bpz;
    const d4 = acx * bpx + acy * bpy + acz * bpz;
    if (d3 >= 0 && d4 <= d3) v = 1;
    else {
      const vc = d1 * d4 - d3 * d2;
      if (vc <= 0 && d1 >= 0 && d3 <= 0) v = d1 / (d1 - d3);
      else {
        const cpx = apx - acx, cpy = apy - acy, cpz = apz - acz;
        const d5 = abx * cpx + aby * cpy + abz * cpz;
        const d6 = acx * cpx + acy * cpy + acz * cpz;
        if (d6 >= 0 && d5 <= d6) w = 1;
        else {
          const vb = d5 * d2 - d1 * d6;
          if (vb <= 0 && d2 >= 0 && d6 <= 0) w = d2 / (d2 - d6);
          else {
            const va = d3 * d6 - d5 * d4;
            if (va <= 0 && d4 - d3 >= 0 && d5 - d6 >= 0) {
              w = (d4 - d3) / (d4 - d3 + (d5 - d6));
              v = 1 - w;
            } else {
              const denom = 1 / (va + vb + vc);
              v = vb * denom;
              w = vc * denom;
            }
          }
        }
      }
    }
  }
  cTx = ax + abx * v + acx * w;
  cTy = ay + aby * v + acy * w;
  cTz = az + abz * v + acz * w;
  const dx = px - cTx, dy = py - cTy, dz = pz - cTz;
  return dx * dx + dy * dy + dz * dz;
}

/** Squared distance between segment p..p+d and triangle `o`; closest points go to cS and cT. */
function segTri(t: Float32Array, o: number, px: number, py: number, pz: number, dx: number, dy: number, dz: number): number {
  let best = pointTri(t, o, px, py, pz);
  let bx = cTx, by = cTy, bz = cTz;
  cSx = px; cSy = py; cSz = pz;
  const a = dx * dx + dy * dy + dz * dz;
  if (a < 1e-12) return best;
  const e = pointTri(t, o, px + dx, py + dy, pz + dz);
  if (e < best) {
    best = e;
    bx = cTx; by = cTy; bz = cTz;
    cSx = px + dx; cSy = py + dy; cSz = pz + dz;
  }
  // The segment may pierce the face.
  const ax = t[o]!, ay = t[o + 1]!, az = t[o + 2]!;
  const e1x = t[o + 3]! - ax, e1y = t[o + 4]! - ay, e1z = t[o + 5]! - az;
  const e2x = t[o + 6]! - ax, e2y = t[o + 7]! - ay, e2z = t[o + 8]! - az;
  const hx = dy * e2z - dz * e2y, hy = dz * e2x - dx * e2z, hz = dx * e2y - dy * e2x;
  const det = e1x * hx + e1y * hy + e1z * hz;
  if (det > 1e-12 || det < -1e-12) {
    const f = 1 / det;
    const sx = px - ax, sy = py - ay, sz = pz - az;
    const u = f * (sx * hx + sy * hy + sz * hz);
    if (u >= 0 && u <= 1) {
      const qx = sy * e1z - sz * e1y, qy = sz * e1x - sx * e1z, qz = sx * e1y - sy * e1x;
      const v = f * (dx * qx + dy * qy + dz * qz);
      const s = f * (e2x * qx + e2y * qy + e2z * qz);
      if (v >= 0 && u + v <= 1 && s >= 0 && s <= 1) {
        cSx = cTx = px + dx * s;
        cSy = cTy = py + dy * s;
        cSz = cTz = pz + dz * s;
        return 0;
      }
    }
  }
  for (let k = 0; k < 3; k++) {
    const i = o + k * 3;
    const j = o + (k === 2 ? 0 : k + 1) * 3;
    const qx = t[i]!, qy = t[i + 1]!, qz = t[i + 2]!;
    const ex = t[j]! - qx, ey = t[j + 1]! - qy, ez = t[j + 2]! - qz;
    const rx = px - qx, ry = py - qy, rz = pz - qz;
    const ee = ex * ex + ey * ey + ez * ez;
    const f = ex * rx + ey * ry + ez * rz;
    const c = dx * rx + dy * ry + dz * rz;
    const b = dx * ex + dy * ey + dz * ez;
    const denom = a * ee - b * b;
    let s = denom > 1e-12 ? (b * f - c * ee) / denom : 0;
    s = s < 0 ? 0 : s > 1 ? 1 : s;
    let u = (b * s + f) / ee;
    if (u < 0) {
      u = 0;
      s = -c / a;
      s = s < 0 ? 0 : s > 1 ? 1 : s;
    } else if (u > 1) {
      u = 1;
      s = (b - c) / a;
      s = s < 0 ? 0 : s > 1 ? 1 : s;
    }
    const x1 = px + dx * s, y1 = py + dy * s, z1 = pz + dz * s;
    const x2 = qx + ex * u, y2 = qy + ey * u, z2 = qz + ez * u;
    const d2 = (x1 - x2) ** 2 + (y1 - y2) ** 2 + (z1 - z2) ** 2;
    if (d2 < best) {
      best = d2;
      cSx = x1; cSy = y1; cSz = z1;
      bx = x2; by = y2; bz = z2;
    }
  }
  cTx = bx; cTy = by; cTz = bz;
  return best;
}

const stack = new Uint32Array(128);

/**
 * Static collision over arbitrary triangle meshes, streamed in chunks.
 * Pure arithmetic with no hidden state, so the same calls give the same results in Node and in the browser.
 */
export class CollisionWorld {
  private readonly chunks = new Map<string, Chunk>();
  private list: Chunk[] = [];
  private readonly rodChunks = new Map<string, readonly Rod[]>();
  private rodGrid = new Map<number, Rod[]>();

  addChunk(id: string, mesh: TriMesh, rods: readonly Rod[] = []): void {
    this.addBuilt([{ id, chunk: buildChunk(mesh), rods }]);
  }

  /** Many chunks at once, built elsewhere: the index over all rods is made only once. */
  addBuilt(list: readonly { id: string; chunk: Chunk | null; rods?: readonly Rod[] }[]): void {
    let changed = false;
    for (const { id, chunk, rods = [] } of list) {
      this.chunks.delete(id);
      if (chunk) this.chunks.set(id, chunk);
      changed ||= (this.rodChunks.get(id)?.length ?? 0) + rods.length > 0;
      this.rodChunks.set(id, rods);
    }
    this.refresh(changed);
  }

  removeChunk(id: string): void {
    this.chunks.delete(id);
    const rods = this.rodChunks.get(id)?.length ?? 0;
    this.rodChunks.delete(id);
    this.refresh(rods > 0);
  }

  private refresh(rodsChanged: boolean): void {
    // Sorted by id so that streaming order cannot change which of two equal hits wins.
    this.list = [...this.chunks.keys()].sort().map((k) => this.chunks.get(k) as Chunk);
    // Foam and glass come and go during play and carry no rods.
    if (!rodsChanged) return;
    this.rodGrid = new Map();
    for (const id of [...this.rodChunks.keys()].sort()) {
      for (const rod of this.rodChunks.get(id) as readonly Rod[]) {
        const steps = Math.ceil(Math.hypot(rod.b.x - rod.a.x, rod.b.z - rod.a.z) / (ROD_CELL / 2)) + 1;
        const seen = new Set<number>();
        for (let i = 0; i <= steps; i++) {
          const t = i / steps;
          const key = rodKey(rod.a.x + (rod.b.x - rod.a.x) * t, rod.a.z + (rod.b.z - rod.a.z) * t);
          if (seen.has(key)) continue;
          seen.add(key);
          const cell = this.rodGrid.get(key);
          if (cell) cell.push(rod);
          else this.rodGrid.set(key, [rod]);
        }
      }
    }
  }

  get triangleCount(): number {
    return this.list.reduce((n, c) => n + c.surface.length, 0);
  }

  /** Rods whose cells lie within `radius` of a point, each once. A superset: test the distance yourself. */
  rodsNear(p: V3, radius: number): Rod[] {
    const out: Rod[] = [];
    if (this.rodGrid.size === 0) return out;
    const r = radius + ROD_CELL / 4;
    for (let x = Math.floor((p.x - r) / ROD_CELL); x <= Math.floor((p.x + r) / ROD_CELL); x++) {
      for (let z = Math.floor((p.z - r) / ROD_CELL); z <= Math.floor((p.z + r) / ROD_CELL); z++) {
        for (const rod of this.rodGrid.get(cellKey(x, z)) ?? []) if (!out.includes(rod)) out.push(rod);
      }
    }
    return out;
  }

  /**
   * Nearest hit of a ray. `dir` must be unit length. Nothing slips through an edge or a corner that triangles share: both sides
   * work it out from the same two projected corners, with opposite signs (Woop, Benthin, Wald 2013).
   */
  raycast(o: V3, dir: V3, max: number): Hit | null {
    const ox = o.x, oy = o.y, oz = o.z;
    const dx = dir.x, dy = dir.y, dz = dir.z;
    // Along a side of a box 0 / 0 would be NaN, and that loses the box.
    const ix = 1 / (dx || 1e-30), iy = 1 / (dy || 1e-30), iz = 1 / (dz || 1e-30);
    // The ray looks along its longest axis `kz`; the corners are sheared so that it becomes a point.
    const wide = Math.abs(dx), tall = Math.abs(dy), deep = Math.abs(dz);
    const kz = wide >= tall && wide >= deep ? 0 : tall >= deep ? 1 : 2;
    const kx = kz === 2 ? 0 : kz + 1, ky = kz === 0 ? 2 : kz - 1;
    const okx = kx === 0 ? ox : kx === 1 ? oy : oz, oky = ky === 0 ? ox : ky === 1 ? oy : oz, okz = kz === 0 ? ox : kz === 1 ? oy : oz;
    const shz = kz === 0 ? ix : kz === 1 ? iy : iz;
    const shx = (kx === 0 ? dx : kx === 1 ? dy : dz) * shz, shy = (ky === 0 ? dx : ky === 1 ? dy : dz) * shz;
    let best = max;
    let hitChunk: Chunk | null = null;
    let hitTri = 0;
    for (const chunk of this.list) {
      const { bounds, link, count, tri } = chunk;
      let sp = 0;
      stack[sp++] = 0;
      while (sp > 0) {
        const n = stack[--sp]!;
        const b = n * 6;
        const x1 = (bounds[b]! - ox) * ix, x2 = (bounds[b + 3]! - ox) * ix;
        const y1 = (bounds[b + 1]! - oy) * iy, y2 = (bounds[b + 4]! - oy) * iy;
        const z1 = (bounds[b + 2]! - oz) * iz, z2 = (bounds[b + 5]! - oz) * iz;
        let near = x1 < x2 ? x1 : x2, far = x1 < x2 ? x2 : x1;
        const yn = y1 < y2 ? y1 : y2, yf = y1 < y2 ? y2 : y1;
        const zn = z1 < z2 ? z1 : z2, zf = z1 < z2 ? z2 : z1;
        if (yn > near) near = yn;
        if (zn > near) near = zn;
        if (yf < far) far = yf;
        if (zf < far) far = zf;
        if (near > far + 1e-6 || near > best || far < 0) continue;
        const c = count[n]!;
        if (c === 0) {
          stack[sp++] = link[n]!;
          stack[sp++] = n + 1;
          continue;
        }
        for (let i = link[n]!, e = i + c; i < e; i++) {
          const t = i * 9;
          const az = tri[t + kz]! - okz, bz = tri[t + 3 + kz]! - okz, cz = tri[t + 6 + kz]! - okz;
          const ax = tri[t + kx]! - okx - shx * az, ay = tri[t + ky]! - oky - shy * az;
          const bx = tri[t + 3 + kx]! - okx - shx * bz, by = tri[t + 3 + ky]! - oky - shy * bz;
          const cx = tri[t + 6 + kx]! - okx - shx * cz, cy = tri[t + 6 + ky]! - oky - shy * cz;
          const u = cx * by - cy * bx, v = ax * cy - ay * cx, w = bx * ay - by * ax;
          const det = u + v + w;
          if (det < 1e-12 && det > -1e-12) continue;
          // A hair of tolerance closes cracks where a corner lies on the edge of its neighbour.
          const f = 1 / det;
          if (u * f < -1e-6 || v * f < -1e-6 || w * f < -1e-6) continue;
          const s = (u * az + v * bz + w * cz) * f * shz;
          if (s >= 0 && s < best) {
            best = s;
            hitChunk = chunk;
            hitTri = i;
          }
        }
      }
    }
    if (!hitChunk) return null;
    const face = faceNormal(hitChunk.tri, hitTri * 9, dx, dy, dz);
    return {
      dist: best,
      point: { x: ox + dx * best, y: oy + dy * best, z: oz + dz * best },
      normal: face,
      face: { ...face },
      surface: hitChunk.surface[hitTri]!,
    };
  }

  /** True when nothing blocks the straight line between two points. */
  clear(a: V3, b: V3): boolean {
    const d = { x: b.x - a.x, y: b.y - a.y, z: b.z - a.z };
    const l = Math.sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
    if (l < 1e-6) return true;
    return !this.raycast(a, { x: d.x / l, y: d.y / l, z: d.z / l }, l);
  }

  /**
   * First contact of a capsule (axis a..b, radius r) moved by `move`. Pass a === b for a sphere.
   * Contacts the capsule is already leaving are ignored, so a body that touches a wall can move away from it.
   */
  sweep(a: V3, b: V3, r: number, move: V3): Hit | null {
    const length = Math.sqrt(move.x * move.x + move.y * move.y + move.z * move.z);
    if (length < 1e-9) return null;
    const ux = move.x / length, uy = move.y / length, uz = move.z / length;
    const sx = b.x - a.x, sy = b.y - a.y, sz = b.z - a.z;
    let best = length;
    let found = false;
    let px = 0, py = 0, pz = 0, nx = 0, ny = 0, nz = 0;
    let hitChunk: Chunk | null = null;
    let hitTri = 0;
    const pad = r + SKIN;
    const lx = Math.min(a.x, b.x) - pad, ly = Math.min(a.y, b.y) - pad, lz = Math.min(a.z, b.z) - pad;
    const hx = Math.max(a.x, b.x) + pad, hy = Math.max(a.y, b.y) + pad, hz = Math.max(a.z, b.z) + pad;
    for (const chunk of this.list) {
      const { bounds, link, count, tri } = chunk;
      let sp = 0;
      stack[sp++] = 0;
      while (sp > 0) {
        const n = stack[--sp]!;
        const o = n * 6;
        // The box of the swept capsule shrinks as closer hits are found.
        const mx = ux * best, my = uy * best, mz = uz * best;
        if (
          bounds[o]! > hx + (mx > 0 ? mx : 0) || bounds[o + 3]! < lx + (mx < 0 ? mx : 0) ||
          bounds[o + 1]! > hy + (my > 0 ? my : 0) || bounds[o + 4]! < ly + (my < 0 ? my : 0) ||
          bounds[o + 2]! > hz + (mz > 0 ? mz : 0) || bounds[o + 5]! < lz + (mz < 0 ? mz : 0)
        ) continue;
        const c = count[n]!;
        if (c === 0) {
          stack[sp++] = link[n]!;
          stack[sp++] = n + 1;
          continue;
        }
        for (let i = link[n]!, e = i + c; i < e; i++) {
          // Conservative advancement along the separating direction.
          let t = 0;
          for (let iter = 0; iter < 32; iter++) {
            const d2 = segTri(tri, i * 9, a.x + ux * t, a.y + uy * t, a.z + uz * t, sx, sy, sz);
            const d = Math.sqrt(d2);
            const gap = d - r;
            if (gap <= SKIN) {
              let qx = cSx - cTx, qy = cSy - cTy, qz = cSz - cTz;
              if (d > 1e-6) {
                qx /= d; qy /= d; qz /= d;
              } else {
                const f = faceNormal(tri, i * 9, ux, uy, uz);
                qx = f.x; qy = f.y; qz = f.z;
              }
              if (qx * ux + qy * uy + qz * uz < -1e-4) {
                if (t < best || !found) {
                  best = t;
                  found = true;
                  px = cTx; py = cTy; pz = cTz;
                  nx = qx; ny = qy; nz = qz;
                  hitChunk = chunk;
                  hitTri = i;
                }
                break;
              }
              // Both shapes are convex, so a pair that is not closing now never will.
              break;
            }
            // The separating plane bounds how soon the pair can meet.
            const closing = -((cSx - cTx) * ux + (cSy - cTy) * uy + (cSz - cTz) * uz) / d;
            if (closing < 1e-7) break;
            t += gap / closing;
            if (t >= best) break;
          }
        }
      }
    }
    if (!found || !hitChunk) return null;
    return {
      dist: best,
      point: { x: px, y: py, z: pz },
      normal: { x: nx, y: ny, z: nz },
      face: faceNormal(hitChunk.tri, hitTri * 9, ux, uy, uz),
      surface: hitChunk.surface[hitTri]!,
    };
  }

  /** Every triangle within `r` of the capsule axis, deepest first. */
  overlaps(a: V3, b: V3, r: number): Overlap[] {
    const out: Overlap[] = [];
    this.visit(a, b, r, (chunk, i, d) => {
      let nx = cSx - cTx, ny = cSy - cTy, nz = cSz - cTz;
      if (d > 1e-6) {
        nx /= d; ny /= d; nz /= d;
      } else {
        // The axis pierces the triangle: push towards the side that holds more of the capsule.
        const o = i * 9;
        const f = faceNormal(chunk.tri, o, 0, 0, 0);
        const mx = (a.x + b.x) / 2 - chunk.tri[o]!, my = (a.y + b.y) / 2 - chunk.tri[o + 1]!, mz = (a.z + b.z) / 2 - chunk.tri[o + 2]!;
        const side = f.x * mx + f.y * my + f.z * mz < 0 ? -1 : 1;
        nx = f.x * side; ny = f.y * side; nz = f.z * side;
      }
      out.push({
        depth: r - d,
        point: { x: cTx, y: cTy, z: cTz },
        normal: { x: nx, y: ny, z: nz },
        face: faceNormal(chunk.tri, i * 9, -nx, -ny, -nz),
        surface: chunk.surface[i]!,
      });
      return false;
    });
    return out.sort((p, q) => q.depth - p.depth);
  }

  /** True when any triangle is closer than `r` to the capsule axis. */
  blocked(a: V3, b: V3, r: number): boolean {
    return this.visit(a, b, r, () => true);
  }

  /** Nearest surface point within `max`. */
  closest(p: V3, max: number): Hit | null {
    let best = max;
    let out: Hit | null = null;
    this.visit(p, p, max, (chunk, i, d) => {
      if (d < best) {
        best = d;
        const nx = p.x - cTx, ny = p.y - cTy, nz = p.z - cTz;
        const face = faceNormal(chunk.tri, i * 9, -nx, -ny, -nz);
        out = {
          dist: d,
          point: { x: cTx, y: cTy, z: cTz },
          normal: d > 1e-6 ? { x: nx / d, y: ny / d, z: nz / d } : { ...face },
          face,
          surface: chunk.surface[i]!,
        };
      }
      return false;
    });
    return out;
  }

  private visit(a: V3, b: V3, r: number, each: (chunk: Chunk, tri: number, distance: number) => boolean): boolean {
    const sx = b.x - a.x, sy = b.y - a.y, sz = b.z - a.z;
    const lx = Math.min(a.x, b.x) - r, ly = Math.min(a.y, b.y) - r, lz = Math.min(a.z, b.z) - r;
    const hx = Math.max(a.x, b.x) + r, hy = Math.max(a.y, b.y) + r, hz = Math.max(a.z, b.z) + r;
    for (const chunk of this.list) {
      const { bounds, link, count, tri } = chunk;
      let sp = 0;
      stack[sp++] = 0;
      while (sp > 0) {
        const n = stack[--sp]!;
        const o = n * 6;
        if (
          bounds[o]! > hx || bounds[o + 3]! < lx || bounds[o + 1]! > hy ||
          bounds[o + 4]! < ly || bounds[o + 2]! > hz || bounds[o + 5]! < lz
        ) continue;
        const c = count[n]!;
        if (c === 0) {
          stack[sp++] = link[n]!;
          stack[sp++] = n + 1;
          continue;
        }
        for (let i = link[n]!, e = i + c; i < e; i++) {
          const d2 = segTri(tri, i * 9, a.x, a.y, a.z, sx, sy, sz);
          if (d2 < r * r && each(chunk, i, Math.sqrt(d2))) return true;
        }
      }
    }
    return false;
  }
}

const ROD_CELL = 4;
const cellKey = (x: number, z: number): number => (x + 32768) * 65536 + (z + 32768);
const rodKey = (x: number, z: number): number => cellKey(Math.floor(x / ROD_CELL), Math.floor(z / ROD_CELL));

/** Unit normal of triangle `o`, turned to face against direction (dx, dy, dz). */
function faceNormal(t: Float32Array, o: number, dx: number, dy: number, dz: number): V3 {
  const e1x = t[o + 3]! - t[o]!, e1y = t[o + 4]! - t[o + 1]!, e1z = t[o + 5]! - t[o + 2]!;
  const e2x = t[o + 6]! - t[o]!, e2y = t[o + 7]! - t[o + 1]!, e2z = t[o + 8]! - t[o + 2]!;
  let x = e1y * e2z - e1z * e2y, y = e1z * e2x - e1x * e2z, z = e1x * e2y - e1y * e2x;
  const l = Math.sqrt(x * x + y * y + z * z) || 1;
  const s = x * dx + y * dy + z * dz > 0 ? -1 / l : 1 / l;
  x *= s; y *= s; z *= s;
  return { x, y, z };
}
