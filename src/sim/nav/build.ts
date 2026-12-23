import type { CollisionWorld } from '../collision';
import { distH, type V3 } from '../vec';
import { type Bounds, NavGrid } from './grid';
import { type Candidate, candidates, clusters, type Link, RUNNER } from './links';
import { verify } from './verify';

/** A stair core inside a building: one point on the street side, one on the roof. Doors that people come out of. */
export interface StairCore {
  id: string;
  street: V3;
  roof: V3;
  storeys: number;
}

/** Everything geometric, before anybody has tried it. `fresh` limits the search to ways that start on those cells. */
export function survey(world: CollisionWorld, bounds: Bounds, fresh?: (grid: NavGrid) => (cell: number) => boolean): { grid: NavGrid; found: Candidate[] } {
  const grid = NavGrid.sample(world, bounds);
  return { grid, found: candidates(world, grid, clusters(grid).of, fresh?.(grid)) };
}

/** Two crossings of one kind between the same two floors are the same crossing when both ends lie this close, metres. */
const SAME = 6;
/** Work is dealt out in squares of this size, so that one worker sees all crossings that could stand in for each other. */
const SQUARE = 48;

/** The candidates of each square, the fullest square first. The order inside a square stays. */
export function squares<T extends { from: number }>(grid: NavGrid, found: readonly T[]): Map<string, T[]> {
  const all = Map.groupBy(found, (x) => {
    const p = grid.at(x.from);
    return `${Math.floor(p.x / SQUARE)} ${Math.floor(p.z / SQUARE)}`;
  });
  return new Map([...all].sort((a, b) => b[1].length - a[1].length || (a[0] < b[0] ? -1 : 1)));
}

/**
 * Makes the function that tries the candidates of one square, easiest first. A trial costs 0.2 s, so one is skipped when its
 * twin a few steps along the edge has worked. Only then: more than half of all trials fail, and the twin of a failure may be
 * the only way across. `known` are the ways that were proved before.
 */
export function verifier(world: CollisionWorld, grid: NavGrid): (found: readonly Candidate[], known?: readonly Link[]) => Link[] {
  const floor = clusters(grid, grid.nx + grid.count, Infinity).of;
  const tile = clusters(grid).of;
  const near = (p: V3, q: V3): boolean => distH(p, q) < SAME && Math.abs(p.y - q.y) < 0.6;
  return (found, known = []) => {
    const groups = new Map<string, V3[][]>();
    const joined = new Set<number>();
    const groupOf = (x: Candidate | Link): V3[][] => {
      const key = `${x.kind} ${floor[x.from]} ${floor[x.to]}`;
      if (!groups.has(key)) groups.set(key, []);
      return groups.get(key)!;
    };
    // One way that works for the runner between two tiles is enough, whatever its kind.
    const pair = (x: Candidate | Link): number => tile[x.from]! * 1048576 + tile[x.to]!;
    const note = (l: Link): void => {
      if (l.time[RUNNER] === Infinity) return;
      groupOf(l).push([grid.at(l.from), grid.at(l.to)]);
      joined.add(pair(l));
    };
    known.forEach(note);
    const out: Link[] = [];
    for (const x of found) {
      if (joined.has(pair(x)) || groupOf(x).some((e) => near(e[0]!, grid.at(x.from)) && near(e[1]!, grid.at(x.to)))) continue;
      const link = verify(world, grid, x);
      if (!link) continue;
      note(link);
      out.push(link);
    }
    return out;
  };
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
  const attempt = verifier(world, grid);
  return { grid, links: [...[...squares(grid, found).values()].flatMap((part) => attempt(part)), ...stairLinks(grid, cores)] };
}
