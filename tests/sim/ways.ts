import type { CollisionWorld } from '../../src/sim/collision';
import { DIRS, type Bounds, NavGrid } from '../../src/sim/nav/grid';
import { clusters, type Link } from '../../src/sim/nav/links';
import type { V3 } from '../../src/sim/vec';

/**
 * Crossings that a trained person would expect to make, judged from heights and distances alone. The controller
 * is not asked, so the same demanding ways can be run before and after a change to it. `src/sim/nav` is the
 * opposite: it holds only what the controller has been seen to do.
 */
export function ways(world: CollisionWorld, bounds: Bounds): { grid: NavGrid; links: Link[] } {
  const g = NavGrid.sample(world, bounds);
  const { of } = clusters(g);
  const down: V3 = { x: 0, y: -1, z: 0 };
  const found: { link: Link; effort: number; dir: number }[] = [];
  const STEP = 0.25;
  for (let c = 0; c < g.count; c++) {
    if (g.room[c]! > 0) continue;
    const a = g.at(c);
    for (let d = 0; d < 8; d += 2) {
      if (g.walk[c]! & (1 << d)) continue;
      const [dx, dz] = DIRS[d] as readonly [number, number];
      const top = (m: number): number => {
        const hit = world.raycast({ x: a.x + dx * m, y: a.y + 3.4, z: a.z + dz * m }, down, 40);
        return hit ? hit.point.y - a.y : -40;
      };
      // Where the body would leave from: the rim itself, or the top of a parapet on it.
      let lift = 0;
      let off = 0;
      let m = STEP;
      for (; m <= 1.6; m += STEP) {
        const y = top(m);
        if (y < lift - 0.42) break;
        if (y > 2.4) break;
        lift = Math.max(lift, y);
        off = m;
      }
      let peak = -Infinity;
      for (; m <= off + 5; m += STEP) {
        const y = top(m);
        const gap = m - off - STEP;
        if (y > -6 && Math.round(m / STEP) % 2 === 0) {
          const col = g.step(g.column[c]!, dx * Math.round(m / g.size), dz * Math.round(m / g.size));
          if (col < 0) break;
          for (let n = g.start[col]!; n < g.start[col + 1]!; n++) {
            const rise = g.y[n]! - a.y;
            if (Math.abs(rise - y) > 0.3 || g.narrow(n) || of[n] === of[c]) continue;
            const up = Math.max(peak, rise) - lift;
            const run = lift < 0.42;
            const fall = Math.max(lift, peak) - rise;
            const climb = gap < 0.6 && up <= (run ? 3 : 1.2);
            const level = up <= 0.2 && gap <= (run ? 4.4 : 2.5);
            const arms = up <= 1.5 && gap <= (run ? 3.2 : 1.7);
            if ((climb || level || arms) && fall <= 4.6) {
              const time = 1 + gap * 0.25 + Math.abs(rise) * 0.35 + lift * 0.8 + Math.max(0, up);
              found.push({ link: { kind: gap < 0.6 ? (rise > 0.42 ? 'climb' : 'drop') : 'jump', from: c, to: n, gap, rise, run: 5, time: [time, time, time], risk: [0, 0, 0] }, effort: time, dir: d });
            }
          }
        }
        // A wall higher than anybody climbs ends the look ahead.
        if (y - lift > 3) break;
        peak = Math.max(peak, y);
      }
    }
  }
  // The easiest two between any pair of tiles, some way apart.
  const kept = new Map<number, V3[]>();
  const links: Link[] = [];
  for (const { link } of found.sort((p, q) => p.effort - q.effort || p.link.from - q.link.from)) {
    const key = of[link.from]! * 1048576 + of[link.to]!;
    const list = kept.get(key) ?? [];
    const p = g.at(link.from);
    if (list.length >= 2 || list.some((q) => Math.hypot(p.x - q.x, p.z - q.z) < 4)) continue;
    list.push(p);
    kept.set(key, list);
    links.push(link);
  }
  return { grid: g, links };
}
