import { clamp, clamp01, lerp } from './vec';

/**
 * Human limits of the runner: 1.78 m, 72 kg, a fit and skilled traceur, not a record holder.
 * Numbers follow docs/reference/motion-standard.md; docs/movement.md lists the choices it leaves open. Lengths in metres, speeds in m/s, accelerations in m/s².
 */
export const G = 9.81;

export const BODY = {
  mass: 72,
  /** Centre of mass over the soles, standing. */
  stand: 0.98,
  /** Lowest the centre of mass goes over a planted foot when absorbing. */
  fold: 0.5,
  /** Longest leg, centre of mass to ball of the foot, on the toes. */
  leg: 1.14,
  /** Torso collision capsule relative to the centre of mass, upright. The legs below it are springs, not hull. */
  radius: 0.23,
  hullLow: -0.26,
  hullHigh: 0.54,
  /** Eyes over the centre of mass, standing. */
  eye: 0.68,
  /** Centre of mass to the palms with straight arms overhead. */
  reach: 1.2,
  /** Centre of mass under the hands in a relaxed hang. */
  hang: 0.97,
  shoulder: 0.2,
  /** Shoulder joint to palm: 0.66 m of arm, the rest from the shoulder blade and a stretched torso. */
  arm: 0.76,
  /** The same for a hand that sets down: nobody lands on a wall with the shoulder pulled out to the last centimetre. */
  touch: 0.73,
} as const;

export const RUN = {
  walk: 1.5,
  run: 4.2,
  sprint: 7.9,
  crouch: 1.6,
  back: 2.4,
  strafe: 3.6,
  /** Initial acceleration averaged over a step. It falls off linearly towards the speed being asked for. */
  accel: 7.4,
  /** Hardest braking and cornering averaged over a step; friction may allow less. */
  brake: 7.2,
  corner: 6.8,
} as const;

export const JUMP = {
  /** Vertical take-off speed. 3.35 m/s raises the body 0.57 m; traceurs average 0.59 m with arms. */
  standing: 4.2,
  running: 3.4,
  hop: 1.9,
  /** Off a parapet over a wide gap, up and along. More than a body has: a roof next door that looks near has to be near. */
  leap: 4.4,
  surge: 7.6,
  /** Time from the decision to toe-off with both feet down. */
  gather: 0.22,
  /** Contact time of a running take-off. */
  plant: 0.14,
  /** Horizontal speed a standing broad jump can add. */
  broad: 6,
} as const;

/** Limits on contact acceleration, i.e. force per mass including the part that carries the body weight. */
export const FORCE = {
  leg: 90,
  legs: 110,
  arms: 26,
  /** Hands on an edge while the legs brace against the wall below it. */
  brace: 60,
  /** Sum of both, during a vault with a foot and hands on. */
  mixed: 40,
} as const;

export const FALL = {
  /** Impact speeds into the surface: below `soft` a running step swallows it. */
  soft: 3.4,
  /** Legs alone absorb up to here (about 2.4 m). The laboratory saw 2.3 m on two feet. */
  legs: 6.9,
  /** Above this (about 2 m) both hands go down to help, which is a normal way to land hard. */
  hands: 6.2,
  /** Legs and hands together keep the runner going up to here (about 4.3 m). It hurts, but only above it does anybody lie down. */
  knock: 9.2,
  /** A clean roll saves up to here (about 5.6 m). */
  roll: 10.5,
  /** Nobody walks away above this (about 9 m). */
  fatal: 13.3,
} as const;

export interface GaitTiming {
  contact: number;
  flight: number;
}

/** Contact and flight time of one running or walking step at speed v, from published treadmill data. */
export function gait(v: number): GaitTiming {
  const table = GAIT;
  let i = 1;
  while (i < table.length - 1 && (table[i] as Row)[0] < v) i++;
  const a = table[i - 1] as Row;
  const b = table[i] as Row;
  const t = clamp01((v - a[0]) / (b[0] - a[0]));
  return { contact: lerp(a[1], b[1], t), flight: lerp(a[2], b[2], t) };
}
type Row = readonly [speed: number, contact: number, flight: number];
const GAIT: readonly Row[] = [
  [0.4, 0.62, 0],
  [1.4, 0.52, 0],
  [2.2, 0.39, 0],
  [2.8, 0.285, 0.08],
  [3.49, 0.243, 0.132],
  [5.17, 0.188, 0.143],
  [6.96, 0.145, 0.142],
  [8.99, 0.118, 0.11],
];

/** Everything that scales with health: 1 healthy, 0 barely moving. */
export interface Ability {
  speed: number;
  power: number;
  grip: number;
  steady: number;
}
export function ability(condition: number): Ability {
  const c = clamp(condition, 0, 1);
  return {
    speed: lerp(0.62, 1, c),
    power: lerp(0.72, 1, c),
    grip: lerp(0.4, 1, c),
    steady: lerp(0.25, 1, c),
  };
}
