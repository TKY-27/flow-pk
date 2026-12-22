import { BufferAttribute, BufferGeometry, Matrix4, Vector3 } from 'three/webgpu';
import { describe, expect, it } from 'vitest';
import { Rng } from '../core/rng';
import { FreeList } from './free-list';
import { CLUSTER_WORDS, VERTEX_WORDS } from './pack';
import { frustumPlanes, instanceMatrix, pack, type Packed, ranges, type Triple } from './world';

/** Random small triangles, each facing its own way, spread along x so runs of the index buffer stay local. */
function soup(triangles: number, seed: number, glassFrom = Infinity): BufferGeometry {
  const rng = new Rng(seed);
  const n = triangles * 3;
  const [p, nrm, mat] = [new Float32Array(n * 3), new Float32Array(n * 3), new Uint8Array(n)];
  for (let t = 0; t < triangles; t++) {
    const c = [t * 0.05, rng.range(0, 3), rng.range(-2, 2)];
    const v = [0, 1, 2].map(() => new Vector3(c[0]! + rng.range(-0.3, 0.3), c[1]! + rng.range(-0.3, 0.3), c[2]! + rng.range(-0.3, 0.3)));
    const normal = v[1]!.clone().sub(v[0]!).cross(v[2]!.clone().sub(v[0]!)).normalize();
    v.forEach((q, i) => {
      q.toArray(p, (t * 3 + i) * 3);
      normal.toArray(nrm, (t * 3 + i) * 3);
      mat[t * 3 + i] = t >= glassFrom ? 28 : 3;
    });
  }
  const g = new BufferGeometry();
  g.setAttribute('position', new BufferAttribute(p, 3));
  g.setAttribute('normal', new BufferAttribute(nrm, 3));
  g.setAttribute('uv', new BufferAttribute(new Float32Array(n * 2), 2));
  g.setAttribute('uv1', new BufferAttribute(new Float32Array(n * 2), 2));
  g.setAttribute('_mat', new BufferAttribute(mat, 1));
  g.setAttribute('color', new BufferAttribute(new Uint8Array(n * 4), 4, true));
  g.setIndex(new BufferAttribute(Uint32Array.from({ length: n }, (_, i) => i), 1));
  return g;
}

const point = (p: Packed, v: number): Vector3 => {
  const [a, b] = [p.vertices[v * VERTEX_WORDS]!, p.vertices[v * VERTEX_WORDS + 1]!];
  const q = [a & 0x1fffff, (a >>> 21) | ((b & 0x3ff) << 11), (b >>> 10) & 0x1fffff];
  return new Vector3(...(q.map((n, k) => p.origin[k]! + n * p.step) as Triple));
};
const octahedral = (word: number): Vector3 => {
  const [u, v] = [((word << 16) >> 16) / 32767, (word >> 16) / 32767];
  const z = 1 - Math.abs(u) - Math.abs(v);
  const t = Math.max(-z, 0);
  return new Vector3(u + (u >= 0 ? -t : t), v + (v >= 0 ? -t : t), z).normalize();
};

describe('static world packing', () => {
  it('bounds every cluster, never culls a visible triangle, and shares corners inside a cluster', () => {
    const geometry = soup(1000, 1, 700);
    // Corners that several triangles use, as in a real mesh.
    const index = geometry.getIndex()!;
    for (let i = 30; i < 2000; i += 7) index.setX(i, index.getX(i - 5));
    const source = Uint32Array.from(index.array);
    const p = pack(geometry, new Matrix4(), [1, 2, 3]);
    const [f, u] = [new Float32Array(p.clusters), new Uint32Array(p.clusters)];
    const rng = new Rng(9);
    let covered = 0;
    let glass = 0;
    for (let c = 0; c < f.length; c += CLUSTER_WORDS) {
      const [first, triangles, bin] = [u[c + 6]!, u[c + 7]! & 0xff, (u[c + 7]! >> 8) & 3];
      expect(first).toBe(covered * 3);
      covered += triangles;
      if (bin === 1) glass += triangles;
      const center = new Vector3().fromArray(f, c);
      const at = (i: number): Vector3 => point(p, p.indices[first + i]! & 0x7fffff);
      for (let i = 0; i < triangles * 3; i++) {
        const own = p.indices[first + (p.indices[first + i]! >>> 23)]!;
        expect(own & 0x7fffff).toBe(source[first + i]); // the corner it points at is the same vertex
        expect(at(i).distanceTo(center)).toBeLessThanOrEqual(f[c + 3]!);
      }
      const axis = octahedral(u[c + 4]!);
      for (let k = 0; k < 20; k++) {
        const eye = center.clone().add(new Vector3(rng.range(-1, 1), rng.range(-1, 1), rng.range(-1, 1)).normalize().multiplyScalar(f[c + 3]! + rng.range(0.5, 30)));
        const d = center.clone().sub(eye);
        if (d.dot(axis) < f[c + 5]! * d.length() + f[c + 3]!) continue; // the cone test keeps it
        for (let i = 0; i < triangles * 3; i += 3) {
          const facing = at(i + 1).sub(at(i)).cross(at(i + 2).sub(at(i))).dot(eye.clone().sub(at(i)));
          expect(facing).toBeLessThanOrEqual(1e-4);
        }
      }
    }
    expect([covered, glass]).toEqual([1000, 300]);
  });

  it('keeps coordinates on the exporter\'s grid exact, so neighbouring chunks still meet', () => {
    const g = soup(300, 4);
    const position = g.getAttribute('position');
    for (let i = 0; i < position.count; i++) position.setXYZ(i, ...([780, 20, -350].map((o, k) => Math.round((o + position.getComponent(i, k) * 30) * 2048) / 2048) as Triple));
    const p = pack(g, new Matrix4(), [780, 20, -350]);
    for (let i = 0; i < position.count; i++) expect(point(p, i).toArray()).toEqual([position.getX(i), position.getY(i), position.getZ(i)]);
  });

  it('turns a prop as the export format says', () => {
    const it_ = { pos: [12, -3, 40] as Triple, yaw: 1.1, tilt: [0.4, -0.2] as [number, number], scale: 1.7 };
    const contract = new Matrix4().makeTranslation(...it_.pos).multiply(new Matrix4().makeRotationY(1.1)).multiply(new Matrix4().makeRotationZ(0.2)).multiply(new Matrix4().makeRotationX(0.4)).multiply(new Matrix4().makeScale(1.7, 1.7, 1.7));
    const v = new Vector3(0.3, 0.8, -0.5);
    expect(v.clone().applyMatrix4(instanceMatrix(it_)).distanceTo(v.clone().applyMatrix4(contract))).toBeLessThan(1e-9);
  });
});

it('draws every distance exactly once, whichever levels are loaded', () => {
  const levels = [0, 45, 140].map((distance) => ({ distance }));
  for (let mask = 1; mask < 8; mask++) {
    const r = ranges(levels, levels.map((_, i) => mask & (1 << i)), 1e9);
    for (const d of [0, 10, 44, 46, 139, 141, 900]) expect(r.filter((x) => x && d >= x[0] && d < x[1])).toHaveLength(1);
  }
  expect(ranges(levels, [1, 1, 1], 300)).toEqual([[0, 45], [45, 140], [140, 300]]);
});

it('never hands out memory twice', () => {
  const rng = new Rng(3);
  const list = new FreeList();
  const held: [number, number][] = [];
  for (let n = 0; n < 2000; n++) {
    if (held.length > 0 && rng.range(0, 1) < 0.48) list.give(...held.splice(Math.floor(rng.range(0, held.length)), 1)[0]!);
    else {
      const size = 1 + Math.floor(rng.range(0, 90));
      const at = list.take(size);
      expect(held.every(([a, s]) => at + size <= a || a + s <= at)).toBe(true);
      held.push([at, size]);
    }
  }
  expect(list.used).toBe(held.reduce((n, [, s]) => n + s, 0));
  for (const h of held) list.give(...h);
  expect([list.end, list.used]).toEqual([0, 0]);
});

describe('frustumPlanes', () => {
  it('accepts what a reversed infinite projection shows and rejects what lies outside', () => {
    const near = 0.04;
    const proj = new Matrix4().set(1 / 1.5, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, near, 0, 0, -1, 0);
    const planes = frustumPlanes(proj);
    const inside = (x: number, y: number, z: number): boolean => [0, 1, 2, 3, 4, 5].every((i) => planes[i * 4]! * x + planes[i * 4 + 1]! * y + planes[i * 4 + 2]! * z + planes[i * 4 + 3]! >= -1e-6);
    expect(inside(0, 0, -5)).toBe(true);
    expect(inside(1.4 * 5, 0.95 * 5, -5)).toBe(true);
    expect(inside(0, 0, -50000)).toBe(true);
    expect(inside(1.6 * 5, 0, -5)).toBe(false);
    expect(inside(0, 1.1 * 5, -5)).toBe(false);
    expect(inside(0, 0, 5)).toBe(false);
  });
});
