import * as M from '../../core/exact';
import type { CollisionWorld } from '../collision';
import type { SimEvent } from '../contract';
import { surfaceProps, type SurfaceClass } from '../surfaces';
import { clamp, clamp01, dist, dot, len, mul, norm, sub, type V3 } from '../vec';

/**
 * The only door between where the runner is and what pursuers know. Everything a pursuer decides is built on the
 * `Track`s made here; no other file of the hunt may hand a unit the runner's position.
 */

/** Unit vector towards the sun: azimuth 215° clockwise from north, elevation 41°. pipeline/world.toml. */
export const SUN: Readonly<V3> = (() => {
  const az = (215 * Math.PI) / 180;
  const el = (41 * Math.PI) / 180;
  return Object.freeze({ x: M.sin(az) * M.cos(el), y: M.sin(el), z: -M.cos(az) * M.cos(el) });
})();

/** What there is to see and hear of the runner right now. Built once per tick by the hunt. */
export interface Subject {
  com: V3;
  velocity: V3;
  /** 1 upright .. 0.35 folded. */
  stature: number;
  /** In direct sun, refreshed a few times per second. */
  lit: boolean;
  /** Seconds on one line at one pace. */
  steady?: number;
}

/** Things that hide without being solid: cloth on a line. */
export type Veil = (from: V3, to: V3) => boolean;

/** Somebody's idea of where the runner is. */
export interface Track {
  at: V3;
  velocity: V3;
  /** When this was true, not when it was heard. */
  tick: number;
  /** Radius within which the runner was, metres. */
  error: number;
  source: 'sight' | 'sound' | 'sign';
  /** Seconds for which the runner had kept to one line at one pace: what a marksman needs to lead somebody. */
  steady?: number;
  /** A shot. Nobody needs to see anything to know what that was. */
  shot?: boolean;
}

const ray = (world: CollisionWorld, veil: Veil, a: V3, b: V3): boolean => world.clear(a, b) && !veil(a, b);

/** Share of the runner's body that can be seen from a point, 0..1. */
export function visible(world: CollisionWorld, veil: Veil, from: V3, s: Subject): number {
  const { com } = s;
  let seen = 0;
  if (ray(world, veil, from, { x: com.x, y: com.y + 0.62 * s.stature, z: com.z })) seen += 0.35;
  if (ray(world, veil, from, { x: com.x, y: com.y + 0.2 * s.stature, z: com.z })) seen += 0.4;
  if (ray(world, veil, from, { x: com.x, y: com.y - 0.5 * s.stature, z: com.z })) seen += 0.25;
  return seen;
}

export interface Eyes {
  /** Half angle of the attentive part of the view and of the whole view, radians. */
  focus: number;
  field: number;
  /** Distance at which a standing person takes about a second to notice, metres. */
  range: number;
}
export const EYES: Readonly<Record<'person' | 'scope' | 'drone', Eyes>> = {
  person: { focus: 0.5, field: 1.75, range: 42 },
  scope: { focus: 0.35, field: 0.9, range: 170 },
  drone: { focus: 0.7, field: 1.1, range: 55 },
};

/** How fast somebody becomes sure of seeing the runner, per second. 0 when there is nothing to see. */
export function noticing(eyes: Eyes, from: V3, gaze: V3, s: Subject, share: number): number {
  if (share <= 0) return 0;
  const to = sub(s.com, from);
  const d = len(to);
  const dir = mul(to, 1 / Math.max(0.01, d));
  const angle = M.acos(clamp(dot(dir, gaze), -1, 1));
  if (angle > eyes.field && d > 1.6) return 0;
  const near = clamp((eyes.range / Math.max(2, d)) ** 1.6, 0, 9);
  if (d > eyes.range * 3.2) return 0;
  const moving = clamp01(len(s.velocity) / 5);
  // The edge of the eye sees movement and little else.
  const edge = angle < eyes.focus ? 1 : (1 - clamp01((angle - eyes.focus) / (eyes.field - eyes.focus))) * (0.12 + 0.5 * moving);
  // White city: a figure in the sun stands out, one in the shade less so, and one in front of the sun hardly at all.
  const glare = dot(dir, SUN) > 0.9 ? 0.25 : 1;
  const light = (s.lit ? 1 : 0.6) * glare;
  return share * near * edge * light * (0.6 + 0.4 * moving);
}

/** What a look at the runner tells, with the error of an eye that judges distance. `wobble` is −1..1 noise. */
export function sighting(tick: number, from: V3, s: Subject, wobble: number): Track {
  const d = dist(from, s.com);
  const dir = norm(sub(s.com, from));
  const at = { x: s.com.x + dir.x * wobble * d * 0.015, y: s.com.y, z: s.com.z + dir.z * wobble * d * 0.015 };
  return { at, velocity: { ...s.velocity }, steady: s.steady ?? 0, tick, error: 0.3 + d * 0.015, source: 'sight' };
}

// Hearing --------------------------------------------------------------------------------------------------------

/** Something loud enough to matter: `range` metres in the open. */
export interface Noise {
  at: V3;
  range: number;
  tick: number;
  /** Anybody can tell what this was. Steps could be a neighbour. */
  plain: boolean;
}

const LOUD: Partial<Record<SurfaceClass, number>> = { gravel: 1.6, sheet_metal: 2, steel: 1.5, glass: 1.4, wood: 1.25, plastic: 1.2, membrane: 0.7, soil: 0.6, carpet: 0.35, fabric: 0.4, rubber: 0.5 };
const loud = (surface: number): number => LOUD[surfaceProps(surface).class] ?? 1;

/** The sound of the runner's own body, from the same events that the player hears. */
export function noiseOf(e: SimEvent): Noise | null {
  switch (e.type) {
    case 'footfall': {
      // The network is down and the streets are empty: running feet carry over a roof.
      const range = 5.5 * loud(e.surface) * clamp(e.force - 0.6, 0.2, 3) * (0.35 + e.speed / 9);
      return range > 2 ? { at: e.point, range, tick: e.tick, plain: false } : null;
    }
    case 'landing':
      return { at: e.point, range: 3 * loud(e.surface) * clamp(e.impact - 1, 0.4, 9), tick: e.tick, plain: e.impact > 6 };
    case 'hand':
      return e.kind === 'slap' ? { at: e.point, range: 6 * loud(e.surface), tick: e.tick, plain: false } : null;
    case 'scrape':
      return e.part === 'body' ? { at: e.point, range: 5 * loud(e.surface), tick: e.tick, plain: false } : null;
    case 'bump':
      return { at: e.point, range: 2.4 * loud(e.surface) * e.speed, tick: e.tick, plain: false };
    default:
      return null;
  }
}

/** Loudness of a noise at an ear, 0..1, and how well it can be placed. Walls take half and blur the direction. */
export function hearing(world: CollisionWorld, ear: V3, n: Noise): { level: number; error: number } | null {
  const d = dist(ear, n.at);
  if (d > n.range) return null;
  const open = world.clear(ear, { ...n.at, y: n.at.y + 0.3 });
  const range = open ? n.range : n.range * 0.5;
  if (d > range) return null;
  return { level: clamp01(1.2 * (1 - d / range)), error: 0.8 + d * (open ? 0.12 : 0.3) };
}
