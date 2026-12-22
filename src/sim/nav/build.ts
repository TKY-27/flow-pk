import type { CollisionWorld } from '../collision';
import { distH, type V3 } from '../vec';
import { type Bounds, NavGrid } from './grid';
import { type Candidate, candidates, clusters, type Link } from './links';
import { verify } from './verify';

/** A stair core inside a building: one point on the street side, one on the roof. Doors that people come out of. */
export interface StairCore {
  id: string;
  street: V3;
  roof: V3;
  storeys: number;
}

/** Everything geometric, before anybody has tried it. The same for every worker. */
export function survey(world: CollisionWorld, bounds: Bounds): { grid: NavGrid; found: Candidate[] } {
  const grid = NavGrid.sample(world, bounds);
  return { grid, found: candidates(world, grid, clusters(grid).of) };
}

/** Two crossings of one kind between the same two floors are the same crossing when both ends lie this close, metres. */
const SAME = 6;
/** Work is dealt out in squares of this size, so that one worker sees all crossings that could stand in for each other. */
const SQUARE = 48;

/**
 * Tries the candidates of this share, easiest first. A trial costs 0.2 s, so one is skipped when its twin a few steps along
 * the edge has worked. Only then: more than half of all trials fail, and the twin of a failure may be the only way across.
 */
export function verifyShare(world: CollisionWorld, grid: NavGrid, found: readonly Candidate[], share: number, shares: number, skip: (index: number) => boolean = () => false, known: readonly Link[] = []): { index: number; link: Link }[] {
  const floor = clusters(grid, grid.nx + grid.count).of;
  const groups = new Map<string, V3[][]>();
  const groupOf = (x: { kind: string; from: number; to: number }): { list: V3[][]; ends: V3[] } => {
    const ends = [grid.at(x.from), grid.at(x.to)];
    const key = `${x.kind} ${floor[x.from]} ${floor[x.to]} ${Math.floor(ends[0]!.x / SQUARE)} ${Math.floor(ends[0]!.z / SQUARE)}`;
    if (!groups.has(key)) groups.set(key, []);
    return { list: groups.get(key)!, ends };
  };
  // One way that works between two tiles is enough, whatever its kind.
  const tile = clusters(grid).of;
  const pair = (x: { from: number; to: number }): number => tile[x.from]! * 1048576 + tile[x.to]!;
  const joined = new Set<number>(known.map(pair));
  const near = (p: V3, q: V3): boolean => distH(p, q) < SAME && Math.abs(p.y - q.y) < 0.6;
  for (const l of known) {
    const { list, ends } = groupOf(l);
    list.push(ends);
  }
  const out: { index: number; link: Link }[] = [];
  found.forEach((x, index) => {
    const p = grid.at(x.from);
    if (Math.abs(Math.floor(p.x / SQUARE) * 31 + Math.floor(p.z / SQUARE) * 17) % shares !== share || joined.has(pair(x)) || skip(index)) return;
    const { list, ends } = groupOf(x);
    if (list.some((e) => near(e[0]!, ends[0]!) && near(e[1]!, ends[1]!))) return;
    const link = verify(world, grid, x);
    if (!link) return;
    list.push(ends);
    joined.add(pair(x));
    out.push({ index, link });
  });
  return out;
}

/** Stairs inside buildings, both ways. Only the Directorate has the keys. */
export function stairLinks(grid: NavGrid, cores: readonly StairCore[]): Link[] {
  const out: Link[] = [];
  for (const core of cores) {
    const roof = grid.near(core.roof, 5, 1.2, 1.2, true);
    const street = grid.near(core.street, 5, 2, 2, true);
    if (roof < 0 || street < 0) continue;
    const rise = grid.y[roof]! - grid.y[street]!;
    if (rise < 2.5) continue;
    // Seventeen steps a storey: a fit person climbs about 0.45 m/s in height, a warden 0.32.
    const up: Link['time'] = [Infinity, rise / 0.62, rise / 0.42];
    const down: Link['time'] = [Infinity, rise / 1.1, rise / 0.8];
    const gap = distH(grid.at(roof), grid.at(street));
    out.push({ kind: 'stair', from: street, to: roof, gap, rise, run: 0, time: up, risk: [1, 0, 0] });
    out.push({ kind: 'stair', from: roof, to: street, gap, rise: -rise, run: 0, time: down, risk: [1, 0, 0] });
  }
  return out;
}

/** The whole job in one process, for small worlds. */
export function buildNav(world: CollisionWorld, bounds: Bounds, cores: readonly StairCore[] = []): { grid: NavGrid; links: Link[] } {
  const { grid, found } = survey(world, bounds);
  return { grid, links: [...verifyShare(world, grid, found, 0, 1).map((x) => x.link), ...stairLinks(grid, cores)] };
}
