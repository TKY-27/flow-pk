import { describe, expect, it } from 'vitest';
import { Rng } from '../../src/core/rng';
import { CollisionWorld, type TriMesh } from '../../src/sim/collision';
import { add, dot, len, mul, norm, v3, type V3 } from '../../src/sim/vec';

/** Overlapping boxes at every angle with random winding, slivers, duplicates and non-finite vertices. */
function dirtyMesh(seed: number, boxes: number, side: number): TriMesh {
  const rng = new Rng(seed);
  const positions: number[] = [];
  const indices: number[] = [];
  const surfaces: number[] = [];
  const faces = [0, 2, 1, 1, 2, 3, 4, 5, 6, 5, 7, 6, 0, 1, 4, 1, 5, 4, 2, 6, 3, 3, 6, 7, 0, 4, 2, 2, 4, 6, 1, 3, 5, 3, 7, 5];
  for (let n = 0; n < boxes; n++) {
    const base = positions.length / 3;
    const c = v3(rng.range(-side, side), rng.range(-2, 6), rng.range(-side, side));
    const h = v3(rng.range(0.02, 2), rng.range(0.02, 2), rng.range(0.02, 2));
    const yaw = rng.range(0, 6.3);
    for (let i = 0; i < 8; i++) {
      const x = i & 1 ? h.x : -h.x;
      const z = i & 4 ? h.z : -h.z;
      positions.push(c.x + x * Math.cos(yaw) + z * Math.sin(yaw), c.y + (i & 2 ? h.y : -h.y), c.z - x * Math.sin(yaw) + z * Math.cos(yaw));
    }
    for (let i = 0; i < faces.length; i += 3) {
      const flip = rng.next() < 0.5;
      indices.push(base + faces[i]!, base + faces[i + (flip ? 2 : 1)]!, base + faces[i + (flip ? 1 : 2)]!);
      surfaces.push(n % 200);
    }
  }
  const bad = positions.length / 3;
  positions.push(NaN, 0, 0, 1, 1, 1, 1, 1, 1);
  indices.push(bad, 0, 1, bad + 1, bad + 2, 0);
  surfaces.push(9, 9);
  return { positions, indices, surfaces };
}

/** A closed room far from the origin, its walls cut into cells of half a metre: on round numbers, or with every inner corner moved. */
function room(rng: Rng, round: boolean): { meshes: TriMesh[]; corners: V3[]; edges: [V3, V3][]; at: V3; half: V3 } {
  const at = v3(864, 9, -374);
  const half = v3(3, 2, 2.5);
  const known = new Map<string, number>();
  const corners: V3[] = [];
  const corner = (x: number, y: number, z: number): number => {
    const key = `${x} ${y} ${z}`;
    if (!known.has(key)) {
      known.set(key, corners.length);
      const move = (): number => (round ? 0 : rng.range(-0.15, 0.15));
      corners.push(v3(Math.fround(at.x + x + move()), Math.fround(at.y + y + move()), Math.fround(at.z + z + move())));
    }
    return known.get(key)!;
  };
  const triangles: number[][] = [];
  const h = [half.x, half.y, half.z];
  for (let axis = 0; axis < 3; axis++) {
    const [p, q] = [(axis + 1) % 3, (axis + 2) % 3];
    for (const side of [-1, 1]) {
      for (let i = -h[p]!; i < h[p]!; i += 0.5) {
        for (let j = -h[q]!; j < h[q]!; j += 0.5) {
          const [a, b, c, d] = [[i, j], [i + 0.5, j], [i + 0.5, j + 0.5], [i, j + 0.5]].map(([u, w]) => {
            const x = [0, 0, 0];
            [x[axis], x[p], x[q]] = [side * h[axis]!, u!, w!];
            return corner(x[0]!, x[1]!, x[2]!);
          });
          triangles.push(...(rng.next() < 0.5 ? [[a!, b!, c!], [a!, c!, d!]] : [[d!, b!, a!], [b!, d!, c!]]));
        }
      }
    }
  }
  // Two chunks that share edges, as streets and houses do.
  const positions = corners.flatMap((c) => [c.x, c.y, c.z]);
  const meshes = [0, 1].map((k) => {
    const mine = triangles.filter((_, i) => (i >> 2) % 2 === k);
    return { positions, indices: mine.flat(), surfaces: mine.map(() => 1) };
  });
  return { meshes, corners, edges: triangles.flatMap((t) => [0, 1, 2].map((k): [V3, V3] => [corners[t[k]!]!, corners[t[(k + 1) % 3]!]!])), at, half };
}

const unit = (rng: Rng): V3 => norm(v3(rng.range(-1, 1), rng.range(-1, 1), rng.range(-1, 1)), v3(0, 1, 0));

describe('collision world', () => {
  const world = new CollisionWorld();
  world.addChunk('dirty', dirtyMesh(3, 500, 15));

  it('stops a swept capsule at the first surface and never past one', () => {
    const rng = new Rng(11);
    const r = 0.25;
    let hits = 0;
    let starts = 0;
    for (let i = 0; i < 3000; i++) {
      const a = v3(rng.range(-14, 14), rng.range(-1, 8), rng.range(-14, 14));
      const b = add(a, mul(unit(rng), rng.range(0, 1.2)));
      if (world.blocked(a, b, r + 0.002)) continue;
      starts++;
      const dir = unit(rng);
      const hit = world.sweep(a, b, r, mul(dir, 3));
      const travel = hit ? hit.dist : 3;
      for (let t = 0; t < travel - 0.002; t += 0.02) {
        const o = mul(dir, t);
        expect(world.blocked(add(a, o), add(b, o), r - 0.001)).toBe(false);
      }
      if (hit) {
        hits++;
        const o = mul(dir, hit.dist + 0.001);
        expect(world.blocked(add(a, o), add(b, o), r + 0.002)).toBe(true);
        expect(dot(hit.normal, dir)).toBeLessThan(0);
        expect(len(hit.normal)).toBeCloseTo(1, 5);
      }
    }
    expect(starts).toBeGreaterThan(300);
    expect(hits).toBeGreaterThan(100);
  });

  it('finds the nearest surface along a ray whatever the winding', () => {
    const rng = new Rng(5);
    let hits = 0;
    for (let i = 0; i < 4000; i++) {
      const o = v3(rng.range(-14, 14), rng.range(-1, 8), rng.range(-14, 14));
      const dir = unit(rng);
      const hit = world.raycast(o, dir, 12);
      const thin = world.sweep(o, o, 0.002, mul(dir, 12));
      if (!hit) continue;
      hits++;
      // A hair-thin sphere can only be stopped earlier than the ray, by an edge it grazes.
      expect(thin).not.toBeNull();
      expect((thin as { dist: number }).dist).toBeLessThanOrEqual(hit.dist + 1e-3);
      expect(dot(hit.normal, dir)).toBeLessThanOrEqual(0);
      expect(world.closest(hit.point, 0.01)).not.toBeNull();
    }
    expect(hits).toBeGreaterThan(1000);
  });

  it.each([['round numbers', true], ['random numbers', false]])('lets nothing out of a closed room built on %s: neither through an edge nor a corner nor along a plane of its tree', (_, round) => {
    const rng = new Rng(17);
    const { meshes, corners, edges, at, half } = room(rng, round);
    const w = new CollisionWorld();
    meshes.forEach((m, i) => w.addChunk(`part ${i}`, m));
    const pick = <T>(list: readonly T[]): T => list[Math.floor(rng.next() * list.length)] as T;
    const spot = (reach: number): number => (round ? Math.round(rng.range(-reach, reach) * 4) / 4 : rng.range(-reach, reach));
    const way = [v3(1, 0, 0), v3(-1, 0, 0), v3(0, 1, 0), v3(0, -1, 0), v3(0, 0, 1), v3(0, 0, -1), v3(-0, -1, -0)];
    const lost: string[] = [];
    for (let i = 0; i < 30000; i++) {
      const o = v3(at.x + spot(half.x - 0.5), at.y + spot(half.y - 0.5), at.z + spot(half.z - 0.5));
      const [a, b] = pick(edges);
      const t = pick([0.5, 0.25, rng.next()]);
      const aim = [() => pick(corners), () => add(a, mul(add(b, mul(a, -1)), t)), () => add(o, unit(rng)), () => add(o, pick(way))][i % 4]!();
      const dir = i % 4 === 3 ? pick(way) : norm(add(aim, mul(o, -1)));
      const hit = w.raycast(o, dir, 20);
      const far = i % 4 < 2 ? len(add(aim, mul(o, -1))) : 8;
      // Ball first: it can only stop earlier than the ray.
      const ball = w.sweep(o, o, 0.035, mul(dir, 20));
      if (!hit || hit.dist > far + 1e-3 || !ball || ball.dist > hit.dist + 1e-3) lost.push(`${JSON.stringify(o)} ${JSON.stringify(dir)} ray ${hit?.dist} of ${far}, ball ${ball?.dist}`);
    }
    expect(lost).toEqual([]);
  });

  it('lets a capsule that touches a wall leave it, and slide along it', () => {
    const w = new CollisionWorld();
    w.addChunk('wall', { positions: [0, -5, -5, 0, 5, -5, 0, 5, 5, 0, -5, 5], indices: [0, 1, 2, 0, 2, 3], surfaces: [4, 4] });
    const a = v3(0.25, 0, 0);
    const b = v3(0.25, 1, 0);
    expect(w.sweep(a, b, 0.25, v3(1, 0, 0))).toBeNull();
    expect(w.sweep(a, b, 0.25, v3(0, 0, 1))).toBeNull();
    expect(w.sweep(a, b, 0.25, v3(-1, 0, 0))).toMatchObject({ dist: 0, surface: 4 });
  });

  it('gives the same answers whatever order chunks arrive in, and forgets removed ones', () => {
    const one = new CollisionWorld();
    const two = new CollisionWorld();
    const parts = [dirtyMesh(1, 60, 8), dirtyMesh(2, 60, 8), dirtyMesh(3, 60, 8)];
    parts.forEach((m, i) => one.addChunk(`c${i}`, m));
    [2, 0, 1].forEach((i) => two.addChunk(`c${i}`, parts[i]!));
    two.addChunk('gone', dirtyMesh(4, 60, 8));
    two.removeChunk('gone');
    const rng = new Rng(8);
    for (let i = 0; i < 500; i++) {
      const o = v3(rng.range(-8, 8), rng.range(0, 8), rng.range(-8, 8));
      const move = mul(unit(rng), 4);
      expect(two.sweep(o, add(o, v3(0, 1, 0)), 0.25, move)).toEqual(one.sweep(o, add(o, v3(0, 1, 0)), 0.25, move));
    }
  });

  it('answers queries fast enough for many agents on a city-sized mesh', () => {
    const big = new CollisionWorld();
    const side = 110;
    const start = performance.now();
    big.addChunk('big', dirtyMesh(6, 8400, side));
    const build = performance.now() - start;
    const rng = new Rng(2);
    const n = 20000;
    const from = Array.from({ length: n }, () => v3(rng.range(-side, side), rng.range(0, 8), rng.range(-side, side)));
    const dir = from.map(() => unit(rng));
    const time = (fn: (i: number) => unknown): number => {
      for (let i = 0; i < n; i++) fn(i);
      const t = performance.now();
      for (let i = 0; i < n; i++) fn(i);
      return ((performance.now() - t) / n) * 1000;
    };
    const top = from.map((p) => add(p, v3(0, 1.2, 0)));
    const report = {
      triangles: big.triangleCount,
      buildMs: Math.round(build),
      rayDown3us: time((i) => big.raycast(from[i]!, v3(0, -1, 0), 3)),
      ray12us: time((i) => big.raycast(from[i]!, dir[i]!, 12)),
      sweepTickUs: time((i) => big.sweep(from[i]!, top[i]!, 0.25, mul(dir[i]!, 0.07))),
      sweep3us: time((i) => big.sweep(from[i]!, top[i]!, 0.25, mul(dir[i]!, 3))),
      blockedUs: time((i) => big.blocked(from[i]!, top[i]!, 0.25)),
      closestUs: time((i) => big.closest(from[i]!, 0.6)),
    };
    console.log(JSON.stringify(report));
    // Loose on purpose: this machine is shared. The point is microseconds, not tens of them.
    expect(report.sweepTickUs).toBeLessThan(40);
    expect(report.rayDown3us).toBeLessThan(20);
  }, 30000);
});
