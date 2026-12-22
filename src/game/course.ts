import type { WorldIndex } from '../sim/load';
import type { NavMap } from '../sim/nav/graph';
import { RUNNER } from '../sim/nav/links';
import * as M from '../core/exact';
import { mad, type V3, yawOf } from '../sim/vec';
import type { SiteId } from '../ui/contract';

/** Where a run starts and where the helicopter can put down, in story order. Written to `course.json` by tools/play/course.mjs. */
export interface Course {
  spawn: V3;
  yaw: number;
  /** Where a run without the intro begins, if that is another place. */
  restart?: { at: V3; yaw: number };
  sites: readonly { id: SiteId; at: V3 }[];
  /** False while the exported city lacks collision between the planned places, so that stand-ins are used. */
  planned: boolean;
  /** Seconds a good runner needs for each leg, by the navigation map. */
  legs: readonly number[];
}

export type CourseIndex = Pick<WorldIndex, 'spawn'> & { landingSites?: { id: string; pos: [number, number, number] }[]; places?: Record<string, { pos: [number, number, number]; yaw: number }> };

const SITE: Readonly<Record<string, SiteId>> = { hospital: 'hospital', pilot_tower: 'pilots' };
const at = (p: readonly [number, number, number]): V3 => ({ x: p[0], y: p[1], z: p[2] });
/** Metres of the planned legs. Stand-ins need not be longer. */
const LEG = [750, 650] as const;

/**
 * The course of world.json when a body can walk it on the navigation map. Otherwise the two longest legs between real
 * roofs that the runner can do now, so that the game can be played while the district is being built.
 */
export function planCourse(index: CourseIndex, map: NavMap, street: (p: V3) => number): Course {
  const { grid, centre, size, rep } = map;
  const sites = (index.landingSites ?? []).map((s) => ({ id: SITE[s.id], at: at(s.pos) })).filter((s): s is { id: SiteId; at: V3 } => s.id !== undefined);
  const legs: number[] = [];
  let from = grid.near(at(index.spawn.pos), 2, 2, 3);
  for (const s of sites) {
    const cell = from >= 0 ? grid.near(s.at, 3, 2, 2) : -1;
    const time = cell >= 0 ? map.flood(from, RUNNER, Infinity).time[map.of[cell]!]! : Infinity;
    if (Number.isFinite(time)) legs.push(time);
    from = cell;
  }
  if (legs.length === 2) {
    // Without the film a run begins where the film hands over: three strides out of the roof door of the Annex.
    const door = index.places?.['annex_roof_door'];
    const restart = door && { at: mad(at(door.pos), { x: -M.sin(door.yaw), y: 0, z: -M.cos(door.yaw) }, 3), yaw: door.yaw };
    return { spawn: at(index.spawn.pos), yaw: (index.spawn.yaw * Math.PI) / 180, ...(restart && { restart }), sites, planned: true, legs };
  }

  const roofs = Array.from({ length: map.count }, (_, k) => k).filter((k) => size[k]! > 80 && grid.sky[rep[k]!] && centre[k]!.y > street(centre[k]!) + 6);
  const times = roofs.map((k) => map.flood(rep[k]!, RUNNER, Infinity).time);
  const far = (a: number, b: number, cap: number): number => Math.min(cap, Math.hypot(centre[a]!.x - centre[b]!.x, centre[a]!.z - centre[b]!.z));
  const onward = roofs.map((a, i) => roofs.reduce((best, b) => (Number.isFinite(times[i]![b]!) && far(a, b, LEG[1]) > best.d ? { d: far(a, b, LEG[1]), b } : best), { d: 0, b: -1 }));
  let best = { d: 0, a: -1, i: -1 };
  roofs.forEach((a, k) => roofs.forEach((b, i) => {
    if (!Number.isFinite(times[k]![b]!) || onward[i]!.b < 0) return;
    // A long leg does not make up for a short one.
    const legsOf = [far(a, b, LEG[0]), onward[i]!.d];
    const d = legsOf[0]! + legsOf[1]! + Math.min(...legsOf) * 2;
    if (d > best.d) best = { d, a, i };
  }));
  if (best.a < 0) throw new Error('The navigation map has no roof from which a runner gets anywhere');
  const stops = [best.a, roofs[best.i]!, onward[best.i]!.b].map((k) => grid.at(rep[k]!)) as [V3, V3, V3];
  return {
    spawn: stops[0], yaw: yawOf({ x: stops[1].x - stops[0].x, y: 0, z: stops[1].z - stops[0].z }),
    sites: [{ id: 'hospital', at: stops[1] }, { id: 'pilots', at: stops[2] }], planned: false,
    legs: [times[roofs.indexOf(best.a)]![roofs[best.i]!]!, times[best.i]![onward[best.i]!.b]!],
  };
}
