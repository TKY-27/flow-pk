import type { CollisionWorld } from '../collision';
import { distH, type V3 } from '../vec';
import { FITNESS } from './driver';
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

/** Tries every candidate whose index falls into this share. */
export function verifyShare(world: CollisionWorld, grid: NavGrid, found: readonly Candidate[], share: number, shares: number): { index: number; link: Link }[] {
  const out: { index: number; link: Link }[] = [];
  for (let i = share; i < found.length; i += shares) {
    const link = verify(world, grid, found[i]!);
    if (link) out.push({ index: i, link });
  }
  return out;
}

/** Stairs inside buildings, both ways. Only the Directorate has the keys. */
export function stairLinks(grid: NavGrid, cores: readonly StairCore[]): Link[] {
  const out: Link[] = [];
  for (const core of cores) {
    const roof = grid.near(core.roof, 4, 3, 5);
    const street = grid.near(core.street, 5, 2, 2);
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

export const PACE_NOTE = FITNESS;
