import * as M from '../core/exact';
/** Small immutable vector helpers for the simulation. Y is up. */
export interface V3 {
  x: number;
  y: number;
  z: number;
}

export const v3 = (x = 0, y = 0, z = 0): V3 => ({ x, y, z });
export const UP: Readonly<V3> = Object.freeze({ x: 0, y: 1, z: 0 });
export const add = (a: V3, b: V3): V3 => ({ x: a.x + b.x, y: a.y + b.y, z: a.z + b.z });
export const sub = (a: V3, b: V3): V3 => ({ x: a.x - b.x, y: a.y - b.y, z: a.z - b.z });
export const mul = (a: V3, s: number): V3 => ({ x: a.x * s, y: a.y * s, z: a.z * s });
/** a + b * s */
export const mad = (a: V3, b: V3, s: number): V3 => ({ x: a.x + b.x * s, y: a.y + b.y * s, z: a.z + b.z * s });
export const dot = (a: V3, b: V3): number => a.x * b.x + a.y * b.y + a.z * b.z;
export const cross = (a: V3, b: V3): V3 => ({
  x: a.y * b.z - a.z * b.y,
  y: a.z * b.x - a.x * b.z,
  z: a.x * b.y - a.y * b.x,
});
export const len = (a: V3): number => Math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z);
export const lenH = (a: V3): number => Math.sqrt(a.x * a.x + a.z * a.z);
export const dist = (a: V3, b: V3): number => len(sub(a, b));
export const distH = (a: V3, b: V3): number => Math.sqrt((a.x - b.x) ** 2 + (a.z - b.z) ** 2);
export const flat = (a: V3): V3 => ({ x: a.x, y: 0, z: a.z });
export const lerpV = (a: V3, b: V3, t: number): V3 => ({
  x: a.x + (b.x - a.x) * t,
  y: a.y + (b.y - a.y) * t,
  z: a.z + (b.z - a.z) * t,
});
/** Unit vector, or `fallback` when `a` is too short to have a direction. */
export function norm(a: V3, fallback: V3 = { x: 0, y: 0, z: 0 }): V3 {
  const l = len(a);
  return l > 1e-9 ? { x: a.x / l, y: a.y / l, z: a.z / l } : { ...fallback };
}
/** The part of `a` perpendicular to unit vector `n`. */
export const reject = (a: V3, n: V3): V3 => mad(a, n, -dot(a, n));
export const clampLen = (a: V3, max: number): V3 => {
  const l = len(a);
  return l > max ? mul(a, max / l) : { ...a };
};
export const clamp = (x: number, lo: number, hi: number): number => (x < lo ? lo : x > hi ? hi : x);
export const clamp01 = (x: number): number => clamp(x, 0, 1);
export const lerp = (a: number, b: number, t: number): number => a + (b - a) * t;
export const smooth = (x: number): number => {
  const t = clamp01(x);
  return t * t * (3 - 2 * t);
};
/** Yaw 0 looks along −Z and positive yaw turns left, as in `View`. */
export const yawDir = (yaw: number): V3 => ({ x: -M.sin(yaw), y: 0, z: -M.cos(yaw) });
export const yawRight = (yaw: number): V3 => ({ x: M.cos(yaw), y: 0, z: -M.sin(yaw) });
export const yawOf = (d: V3): number => M.atan2(-d.x, -d.z);
export const wrapAngle = (a: number): number => a - 2 * Math.PI * Math.round(a / (2 * Math.PI));
/** Rotates a horizontal vector about Y; positive turns left. */
export const turn = (d: V3, angle: number): V3 => {
  const c = M.cos(angle);
  const s = M.sin(angle);
  return { x: d.x * c + d.z * s, y: d.y, z: d.z * c - d.x * s };
};
export const finite = (a: V3): boolean => Number.isFinite(a.x) && Number.isFinite(a.y) && Number.isFinite(a.z);
