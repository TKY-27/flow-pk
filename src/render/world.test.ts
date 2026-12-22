import { BufferAttribute, BufferGeometry, Matrix4, Vector3 } from 'three/webgpu';
import { describe, expect, it } from 'vitest';
import { Rng } from '../core/rng';
import { frustumPlanes, pack, place } from './world';

const WORDS = 9; // vertex floats
const CLUSTER = 16;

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

/** Checks every cluster against the vertices it draws: bounds hold them, and its cone never hides a triangle that faces the eye. */
function checkClusters(part: ReturnType<typeof pack>, vertexBase: number, indexBase: number): void {
  const v = new Float32Array(part.vertices);
  const f = new Float32Array(part.clusters);
  const u = new Uint32Array(part.clusters);
  const rng = new Rng(9);
  const at = (i: number): Vector3 => new Vector3().fromArray(v, ((part.indices[i] as number) - vertexBase) * WORDS);
  let covered = 0;
  for (let c = 0; c < f.length; c += CLUSTER) {
    const center = new Vector3().fromArray(f, c);
    const radius = f[c + 3]!;
    const axis = new Vector3().fromArray(f, c + 4);
    const first = u[c + 12]! - indexBase;
    const count = u[c + 13]!;
    covered += count;
    expect(count).toBeLessThanOrEqual(384);
    for (let i = first; i < first + count; i++) expect(at(i).distanceTo(center)).toBeLessThan(radius + 1e-3);
    for (let k = 0; k < 20; k++) {
      const eye = center.clone().add(new Vector3(rng.range(-1, 1), rng.range(-1, 1), rng.range(-1, 1)).normalize().multiplyScalar(radius + rng.range(0.5, 30)));
      const d = center.clone().sub(eye);
      if (d.dot(axis) < f[c + 7]! * d.length() + radius) continue; // the cone test keeps it
      for (let i = first; i < first + count; i += 3) {
        const [a, b, e] = [at(i), at(i + 1), at(i + 2)];
        const facing = b.clone().sub(a).cross(e.clone().sub(a)).dot(eye.clone().sub(a));
        expect(facing).toBeLessThanOrEqual(1e-6);
      }
    }
  }
  expect(covered).toBe(part.indices.length);
}

describe('static world packing', () => {
  it('bounds every cluster, keeps coated glass in its own bin and never culls a visible triangle', () => {
    const part = pack(soup(1000, 1, 700), new Matrix4(), 2, 50, 600, new Vector3(1, 2, 3), 0, 65535);
    checkClusters(part, 50, 600);
    const u = new Uint32Array(part.clusters);
    let glass = 0;
    for (let c = 0; c < u.length; c += CLUSTER) if (u[c + 14] === 1) glass += u[c + 13]! / 3;
    expect(glass).toBe(300);
  });

  it('places a prop: points, normals and culling bounds move together', () => {
    const local = pack(soup(400, 2), new Matrix4(), 0, 0, 0, new Vector3(), 0, 65535);
    const m = new Matrix4().makeRotationY(1.1).multiply(new Matrix4().makeRotationX(0.4)).multiply(new Matrix4().makeScale(1.7, 1.7, 1.7)).setPosition(12, -3, 40);
    const moved = place(local, m, 0.5, 90, 333);
    checkClusters(moved, 90, 333);
    const before = new Vector3().fromArray(new Float32Array(local.vertices), WORDS * 7).applyMatrix4(m);
    const after = new Vector3().fromArray(new Float32Array(moved.vertices), WORDS * 7);
    expect(after.distanceTo(before)).toBeLessThan(1e-4);
    expect(new Uint8Array(moved.vertices)[30]).toBe(128);
  });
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
