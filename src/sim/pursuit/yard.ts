import * as M from '../../core/exact';
import { Rng } from '../../core/rng';
import { type Gym, GymBuilder, MAT } from '../gym';
import type { StairCore } from '../nav/build';
import type { Bounds } from '../nav/grid';
import { v3, type V3 } from '../vec';

/** A place to run a whole hunt: ground, crossings, doors and the two landing sites. */
export interface Quarter extends Gym {
  bounds: Bounds;
  cores: StairCore[];
  spawn: V3;
  sites: { id: string; at: V3 }[];
  /** Cloth lines and glass that react. */
  lines: { a: V3; b: V3 }[];
  panes: { centre: V3; normal: V3; half: [number, number] }[];
}

const STREET = 0;

/**
 * Greybox district for bots and tests: rows of houses with lanes to jump, wide streets with bridges, real outside
 * stairs, stair houses, parapets, plant, pipes and walls. About 560 m east, then 300 m south. One seed, one place.
 */
export function buildQuarter(seed = 1): Quarter {
  const rng = new Rng(seed * 101 + 7);
  const g = new GymBuilder();
  const W = 560;
  const D = 330;
  const cores: StairCore[] = [];
  const lines: Quarter['lines'] = [];
  const panes: Quarter['panes'] = [];
  g.block(-15, W + 15, -1, STREET, -15, D + 15, MAT.asphalt);

  interface House {
    x0: number;
    x1: number;
    z0: number;
    z1: number;
    y: number;
  }
  const rows: House[][] = [];
  const depth = 26;
  const street = 9;
  for (let r = 0; (r + 1) * (depth + street) < D; r++) {
    const row: House[] = [];
    const z0 = r * (depth + street);
    let x = 0;
    let y = 19 - r * 1.1;
    while (x < W - 12) {
      const width = rng.range(14, 27);
      const x1 = Math.min(W, x + width);
      row.push({ x0: x, x1, z0: z0 + rng.range(0, 1.5), z1: z0 + depth - rng.range(0, 1.5), y });
      x = x1 + rng.pick([0, 1.8, 2.4, 3, 3.6, 4.2]);
      y = Math.max(9, Math.min(24 - r * 0.9, y + rng.pick([0, 0, 0.6, -0.8, 1.6, -1.8, 2.6, -2.8])));
    }
    rows.push(row);
  }
  for (const [r, row] of rows.entries()) {
    for (const [i, h] of row.entries()) {
      const mat = rng.pick([MAT.render, MAT.precast, MAT.tile, MAT.brick]);
      g.block(h.x0, h.x1, STREET - 0.5, h.y, h.z0, h.z1, mat);
      // Parapets on some sides only: a roof is a room with doors for those who look.
      for (const side of [0, 1]) {
        if (rng.next() < 0.45) continue;
        const z = side ? h.z1 - 0.3 : h.z0;
        const height = rng.pick([0.35, 0.6, 1.05]);
        const from = h.x0 + rng.range(0, 3);
        g.block(from, h.x1 - rng.range(0, 5), h.y, h.y + height, z, z + 0.3, mat);
      }
      const next = row[i + 1];
      if (next && next.x0 - h.x1 > 0.1 && rng.next() < 0.25) g.block(h.x1 - 0.3, h.x1, h.y, h.y + 0.6, h.z0 + 3, h.z0 + 11, mat);

      const cx = (h.x0 + h.x1) / 2 + rng.range(-2, 2);
      const north = rng.next() < 0.5;
      const cz = north ? h.z0 + 5.5 : h.z1 - 5.5;
      g.block(cx - 1.6, cx + 1.6, h.y, h.y + 2.6, cz - 2, cz + 2, MAT.render);
      cores.push({
        id: `R${r}H${i}`,
        storeys: Math.round(h.y / 3.2),
        roof: v3(cx, h.y, cz + (north ? 3 : -3)),
        street: v3(cx, STREET, north ? h.z0 - 1.2 : h.z1 + 1.2),
      });
      // Plant, tanks, low walls and pipes.
      for (let k = rng.int(2, 5); k > 0; k--) {
        const px = rng.range(h.x0 + 2, h.x1 - 2);
        const pz = rng.range(h.z0 + 2, h.z1 - 2);
        if (Math.abs(px - cx) < 4 && Math.abs(pz - cz) < 4) continue;
        const kind = rng.int(0, 5);
        if (kind === 0) g.block(px - 0.7, px + 0.7, h.y, h.y + 1.15, pz - 0.5, pz + 0.5, MAT.galvanised);
        else if (kind === 1) g.block(px - 1.1, px + 1.1, h.y, h.y + 2.3, pz - 1.1, pz + 1.1, MAT.concrete);
        else if (kind === 2) g.block(px - 0.15, px + 0.15, h.y, h.y + 0.95, Math.max(h.z0, pz - 4), Math.min(h.z1, pz + 4), MAT.brick);
        else if (kind === 3) g.pipe(v3(px, h.y + 0.95, Math.max(h.z0 + 1, pz - 3)), v3(px, h.y + 0.95, Math.min(h.z1 - 1, pz + 3)), 0.03);
        else if (kind === 4) {
          const a = v3(px - 2.6, h.y + 2, pz);
          const b = v3(px + 2.6, h.y + 2, pz);
          for (const p of [a, b]) g.pipe({ ...p, y: h.y }, p, 0.03, MAT.steel, 6);
          lines.push({ a, b });
        } else g.block(px - 1.4, px + 1.4, h.y, h.y + 0.45, pz - 0.9, pz + 0.9, MAT.glass);
      }
      // Glass screens on a few terraces.
      if (rng.next() < 0.22) {
        const px = rng.range(h.x0 + 3, h.x1 - 3);
        const pz = north ? h.z1 - 7 : h.z0 + 7;
        panes.push({ centre: v3(px, h.y + 1.1, pz), normal: v3(0, 0, 1), half: [1.4, 1.1] });
      }
    }
  }
  // Bridges and outside stairs over the wide streets.
  for (let r = 0; r < rows.length - 1; r++) {
    for (const h of rows[r] as House[]) {
      const south = (rows[r + 1] as House[]).find((o) => Math.min(o.x1, h.x1) - Math.max(o.x0, h.x0) > 5);
      if (!south) continue;
      const x = (Math.max(south.x0, h.x0) + Math.min(south.x1, h.x1)) / 2;
      const roll = rng.next();
      if (roll < 0.42) {
        // A plank bridge with a slope a person can walk.
        const dz = south.z0 - h.z1;
        const rise = south.y - h.y;
        if (Math.abs(rise) / dz < 0.5) {
          const l = Math.hypot(dz + 0.6, rise) / 2;
          g.box(v3(x, (h.y + south.y) / 2 - 0.08, (h.z1 + south.z0) / 2), v3(1, 0.08, l), MAT.steel, 0, -M.atan2(rise, dz + 0.6));
          for (const s of [-1, 1]) g.pipe(v3(x + s, h.y + 1, h.z1), v3(x + s, south.y + 1, south.z0), 0.025, MAT.steel, 6);
        }
      } else if (roll < 0.6 && h.x1 - h.x0 > 15) {
        // An outside stair along the street wall.
        const count = Math.round(h.y / 0.18);
        const flights = Math.ceil(count / 22);
        const run = 0.29;
        let y = STREET;
        let left = count;
        for (let f = 0; f < flights; f++) {
          const n = Math.min(22, left);
          left -= n;
          const dir = f % 2 ? -1 : 1;
          const xs = dir > 0 ? h.x0 + 2 : h.x0 + 2 + 22 * run;
          for (let s = 0; s < n; s++) {
            const px = xs + dir * run * (s + 0.5);
            const top = y + (h.y / count) * (s + 1);
            g.block(px - run / 2, px + run / 2, top - 0.2, top, h.z1 + 0.02 + (f % 2) * 1.3, h.z1 + 1.3 + (f % 2) * 1.3, MAT.galvanised);
          }
          // The rail is what makes it a stair and not a stunt.
          const outer = h.z1 + 1.3 + (f % 2) * 1.3;
          const rise = (h.y / count) * n;
          for (const lift of [0.5, 1]) g.pipe(v3(xs, y + lift, outer), v3(xs + dir * run * n, y + rise + lift, outer), 0.025, MAT.steel, 6);
          if (f % 2) for (const lift of [0.5, 1]) g.pipe(v3(xs, y + lift, outer - 1.3), v3(xs + dir * run * n, y + rise + lift, outer - 1.3), 0.025, MAT.steel, 6);
          y += (h.y / count) * n;
          const lx = xs + dir * run * n;
          g.block(lx - (dir > 0 ? 0 : 1.4), lx + (dir > 0 ? 1.4 : 0), y - 0.2, y, h.z1 + 0.02, h.z1 + 2.62, MAT.galvanised);
          const end = lx + dir * 1.4;
          for (const lift of [0.5, 1]) {
            g.pipe(v3(end, y + lift, h.z1 + 0.05), v3(end, y + lift, h.z1 + 2.6), 0.025, MAT.steel, 6);
            g.pipe(v3(lx, y + lift, h.z1 + 2.6), v3(end, y + lift, h.z1 + 2.6), 0.025, MAT.steel, 6);
          }
        }
        const lx = flights % 2 ? h.x0 + 2 + run * 22 : h.x0 + 2;
        g.block(Math.min(lx, h.x0 + 1), lx + 1.4, h.y - 0.2, h.y, h.z1 - 0.4, h.z1 + 2.6, MAT.galvanised);
      }
    }
  }
  const middle = (h: House): V3 => v3((h.x0 + h.x1) / 2, h.y, (h.z0 + h.z1) / 2);
  const first = rows[1]![0]!;
  const hospital = rows[1]![rows[1]!.length - 1]!;
  const tower = rows[rows.length - 1]!.find((h) => h.x0 > 330)!;
  return {
    ...g.build(),
    bounds: { min: v3(-14, STREET - 0.5, -14), max: v3(W + 14, 32, D + 14) },
    cores,
    spawn: { ...middle(first), z: first.z1 - 8 },
    sites: [
      { id: 'hospital', at: middle(hospital) },
      { id: 'pilot_tower', at: middle(tower) },
    ],
    lines,
    panes,
  };
}
