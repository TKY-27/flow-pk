/**
 * Where limbs want to be when nothing holds them: gait curves and the shapes a body takes in the air, over obstacles
 * and on walls. Angles in degrees. Contacts, reach and momentum are added by motion.ts.
 */
import type { PlayerSnapshot } from '../sim/contract';
import { clamp, clamp01, curve, drift, mix, ramp, smooth } from './math';

/** Thigh forward from straight down, knee bend, thigh outward, toes up from square to the shin, toes outward. */
export interface LegPose { thigh: number; knee: number; out: number; ankle: number; toe: number }
/**
 * Upper arm forward from hanging, outward, turned inward about itself; elbow bend; forearm turned palm down from the
 * handshake position; wrist towards the palm; wrist towards the thumb.
 */
export interface ArmPose { lift: number; out: number; turn: number; elbow: number; palm: number; wrist: number; thumb: number }

export const newLeg = (): LegPose => ({ thigh: 0, knee: 0, out: 0, ankle: 0, toe: 0 });
export const newArm = (): ArmPose => ({ lift: 0, out: 0, turn: 0, elbow: 0, palm: 0, wrist: 0, thumb: 0 });

export const leg = (out: LegPose, thigh: number, knee: number, spread = 3, ankle = 0, toe = 0): LegPose => Object.assign(out, { thigh, knee, out: spread, ankle, toe });
export const arm = (out: ArmPose, lift: number, spread: number, turn: number, elbow: number, palm = 0, wrist = 0, thumb = 0): ArmPose =>
  Object.assign(out, { lift, out: spread, turn, elbow, palm, wrist, thumb });
export function mixPose<T extends LegPose | ArmPose>(out: T, a: T, b: T, t: number): T {
  for (const k in out) (out as unknown as Record<string, number>)[k] = mix((a as unknown as Record<string, number>)[k]!, (b as unknown as Record<string, number>)[k]!, t);
  return out;
}

/** How one person differs from the next. 1 is average for the gains. */
export interface Style {
  armSwing: number;
  armOut: number;
  elbow: number;
  hipSway: number;
  toeOut: number;
  /** Extra forward lean, degrees. */
  lean: number;
  stepWidth: number;
  /** Seconds by which arms trail the legs, as a share of the stride. */
  lag: number;
  /** −1 slack .. 1 upright. */
  bearing: number;
  seed: number;
}
export const PLAIN: Style = { armSwing: 1, armOut: 0, elbow: 0, hipSway: 1, toeOut: 0, lean: 0, stepWidth: 1, lag: 0.02, bearing: 0, seed: 1 };

/** A repeatable individual. */
export function person(seed: number): Style {
  let h = Math.imul(seed + 11, 0x9e3779b1) >>> 0;
  const next = (lo: number, hi: number): number => {
    h = (Math.imul(h ^ (h >>> 15), 0x2c1b3c6d) + 0x9e3779b9) >>> 0;
    return lo + ((h >>> 8) / 0xffffff) * (hi - lo);
  };
  return {
    armSwing: next(0.75, 1.25), armOut: next(-3, 7), elbow: next(-9, 9), hipSway: next(0.7, 1.35), toeOut: next(-2, 9), lean: next(-1.5, 2.5),
    stepWidth: next(0.8, 1.35), lag: next(0.005, 0.045), bearing: next(-0.8, 0.8), seed: seed + 0.37,
  };
}

// Legs in a stride ------------------------------------------------------------------------------------------------

type Keys = readonly (readonly [number, number])[];
/** Thigh and knee through the swing, 0 toe-off .. 1 touchdown, by speed. After published joint angles of walking, running and sprinting. */
const SWING: readonly { v: number; thigh: Keys; knee: Keys; ankle: Keys }[] = [
  { v: 0.8, thigh: [[0, 2], [0.25, 14], [0.5, 22], [0.75, 23], [1, 17]], knee: [[0, 34], [0.25, 56], [0.5, 40], [0.75, 14], [1, 4]], ankle: [[0, -16], [0.35, -2], [0.7, 2], [1, 2]] },
  { v: 1.6, thigh: [[0, -3], [0.25, 14], [0.5, 26], [0.75, 29], [1, 24]], knee: [[0, 38], [0.25, 63], [0.5, 47], [0.75, 14], [1, 4]], ankle: [[0, -18], [0.35, -2], [0.7, 3], [1, 2]] },
  { v: 3.5, thigh: [[0, -20], [0.22, -8], [0.45, 17], [0.7, 36], [0.86, 36], [1, 27]], knee: [[0, 24], [0.22, 68], [0.45, 98], [0.7, 73], [0.86, 34], [1, 15]], ankle: [[0, -24], [0.3, -12], [0.7, 4], [1, 4]] },
  { v: 5.2, thigh: [[0, -25], [0.22, -10], [0.45, 26], [0.7, 52], [0.86, 48], [1, 30]], knee: [[0, 24], [0.22, 82], [0.45, 114], [0.7, 86], [0.86, 38], [1, 15]], ankle: [[0, -28], [0.3, -14], [0.7, 5], [1, 2]] },
  { v: 8, thigh: [[0, -28], [0.2, -12], [0.45, 38], [0.68, 68], [0.86, 58], [1, 31]], knee: [[0, 24], [0.2, 90], [0.42, 126], [0.68, 102], [0.86, 44], [1, 15]], ankle: [[0, -30], [0.3, -14], [0.7, 6], [1, -2]] },
];

export function swingLeg(out: LegPose, u: number, speed: number): LegPose {
  let i = 1;
  while (i < SWING.length - 1 && SWING[i]!.v < speed) i++;
  const a = SWING[i - 1]!;
  const b = SWING[i]!;
  const t = clamp01((speed - a.v) / (b.v - a.v));
  return leg(out, mix(curve(a.thigh, u), curve(b.thigh, u), t), mix(curve(a.knee, u), curve(b.knee, u), t), mix(2.5, 0.5, clamp01(speed / 6)), mix(curve(a.ankle, u), curve(b.ankle, u), t));
}

/**
 * Pitch of the sole on the ground through the stance, 0 touchdown .. 1 toe-off. Positive: toes up, resting on the heel.
 * Negative: heel up.
 */
export function solePitch(x: number, speed: number): number {
  const run = ramp(speed, 1.9, 2.8);
  const fast = ramp(speed, 4.5, 7);
  const land = mix(17, mix(7, -7, fast), run) * (1 - ramp(x, 0, mix(0.16, 0.22, run)));
  const flat = -6 * fast * run;
  const leave = -mix(44, 60, run) * ramp(x, mix(0.6, 0.46, run), 1) ** 1.2;
  return land + flat * ramp(x, 0, 0.2) + leave;
}

// Arms in a stride ------------------------------------------------------------------------------------------------

/** `phase` counts from the middle of the stance of the leg on the same side; the arm is furthest forward just after that leg leaves. */
export function swingArm(out: ArmPose, phase: number, speed: number, style: Style): ArmPose {
  const w = 2 * Math.PI * (phase - 0.0 - style.lag);
  const s = Math.sin(w);
  const c = Math.cos(w);
  const run = ramp(speed, 1.8, 3);
  const fast = ramp(speed, 4, 7.6);
  const size = mix(mix(4, 17, clamp01(speed / 1.6)), mix(39, 49.5, fast), run) * style.armSwing;
  const middle = mix(1, mix(-16, -25, fast), run);
  // Quick through the front, longer behind: the hand is in sight for a short part of the swing only.
  const lift = middle + size * (s + 0.5 * run * (s * s - 0.5));
  // The forearm closes in front and opens as the hand passes the hip.
  const elbow = mix(14 + 9 * Math.max(0, s), mix(88, 80, fast) + mix(24, 28, fast) * s - mix(7, 14, fast) * c, run) + style.elbow;
  return arm(out, lift, mix(7, mix(13, 10, fast), run) + style.armOut - 4 * run * s, mix(8, 20 + 13 * s, run), elbow, mix(24, 12, run), mix(6, 2, run) - 5 * c * run, 0);
}

/**
 * Through the eyes, arms that swing as low as they really do are out of the picture three quarters of the time. This carries them
 * higher and further forward, as games do, each hand on its own side: it sinks to the lower edge behind and comes up again with every stride.
 * `much` 0..1; `run` 0 standing, 1 running.
 */
export function carryArm(out: ArmPose, much: number, run: number): ArmPose {
  const { lift, elbow, turn } = out;
  out.lift = mix(lift, mix(42 + 0.35 * lift, 40 + 0.24 * lift, run), much);
  out.elbow = mix(elbow, mix(76 + 0.2 * elbow, 52 + 0.34 * elbow, run), much);
  out.turn = mix(turn, mix(8, 6 + 0.25 * turn, run), much);
  out.palm = mix(out.palm, mix(58, 46, run), much);
  return out;
}

/** The same in the air: arms that balance wide are beside the picture, so they come in and up. */
export function carryAirArm(out: ArmPose, much: number): ArmPose {
  out.lift = mix(out.lift, 31 + 0.5 * out.lift, much);
  out.out = mix(out.out, 6 + 0.45 * out.out, much);
  out.elbow = mix(out.elbow, 34 + 0.45 * out.elbow, much);
  return out;
}

export function standArm(out: ArmPose, time: number, style: Style, side: -1 | 1): ArmPose {
  const slow = drift(time * 0.09, style.seed + side);
  return arm(out, 1 + slow * 1.2, 7 + style.armOut * 0.6 + slow, 10, 15 + style.elbow * 0.4 + 2 * slow, 28, 8, -4);
}

// In the air ------------------------------------------------------------------------------------------------------

export interface Air {
  /** Seconds since the last support, and until the next one; −1 when nothing is in sight. */
  since: number;
  left: number;
  fall: number;
  /** +1 when this is the limb of the leading (landing) leg's side. */
  lead: boolean;
  time: number;
  side: -1 | 1;
  /** Both feet land together. */
  both: boolean;
  speed: number;
}

export function airLeg(out: LegPose, verb: PlayerSnapshot['verb'], air: Air): LegPose {
  const { since, left, lead } = air;
  const near = left < 0 ? 0 : 1 - smooth(left / 0.34);
  if (verb === 'precision' || verb === 'standing-jump' || air.both) {
    // Knees come up, then the feet are put down in front.
    const tuck = smooth(since / 0.2);
    const l = leg(out, mix(-8, 84, tuck), mix(16, 78, tuck), 6, mix(-28, 4, tuck));
    return mixInto(l, 58, 30, 6, 6, near);
  }
  if (verb === 'drop' || verb === 'fall') {
    const pedal = Math.sin(2 * Math.PI * (air.time * 1.1) + (air.side > 0 ? Math.PI : 0)) * ramp(since, 0.5, 1);
    const l = leg(out, (lead ? 34 : 14) + 16 * pedal, (lead ? 48 : 38) + 14 * pedal, 7, -14);
    return mixInto(l, 27, 26, 7, 5, near);
  }
  // A running jump is one long stride: the free knee drives up and stays, the push-off leg trails and then follows.
  const go = smooth(since / 0.16);
  const settle = ramp(since, 0.18, 0.6);
  if (lead) {
    const l = leg(out, mix(44, 72, go) - 14 * settle, mix(78, 76, go) - 18 * settle, 4, 2);
    return mixInto(l, 38, 19, 3, 8, near);
  }
  const l = leg(out, mix(-26, -20, go) + 40 * settle, mix(20, 58, go) + 14 * settle, 5, mix(-32, -18, go));
  return mixInto(l, 14, 62, 4, -4, near * 0.8);
}

const mixInto = (l: LegPose, thigh: number, knee: number, spread: number, ankle: number, t: number): LegPose =>
  leg(l, mix(l.thigh, thigh, t), mix(l.knee, knee, t), mix(l.out, spread, t), mix(l.ankle, ankle, t));

export function airArm(out: ArmPose, verb: PlayerSnapshot['verb'], air: Air): ArmPose {
  const { since, left, lead, side, time } = air;
  const near = left < 0 ? 0 : 1 - smooth(left / 0.3);
  const wander = drift(time * 0.8, side * 3);
  if (verb === 'precision' || verb === 'standing-jump' || (air.both && verb !== 'drop' && verb !== 'fall')) {
    // Swung up at the take-off, wide for balance on the way down, forward and low at the touch.
    const throwUp = curve([[0, 78], [0.12, 122], [0.3, 92], [0.6, 52]], since);
    const wide = ramp(since, 0.1, 0.45);
    arm(out, throwUp, mix(12, 44, wide), 14, mix(24, 36, wide), 58, 8);
    return mixArm(out, 50, 34, 22, 38, 68, 2, near * 0.85);
  }
  if (verb === 'drop' || verb === 'fall') {
    // The longer the fall, the more the arms work for balance.
    const work = ramp(since, 0.25, 1);
    const turn = 2 * Math.PI * time * 1.35 + (side > 0 ? 2.2 : 0);
    arm(out, 26 + 34 * work * Math.sin(turn), 38 + 26 * work + 16 * work * Math.cos(turn), 6, 42 + 10 * wander, 58, 8);
    return mixArm(out, 46, 34, 18, 42, 72, 0, near * 0.8);
  }
  const go = smooth(since / 0.2);
  const settle = ramp(since, 0.2, 0.65);
  // Opposite arm forward, like a stride, then both open out to the sides.
  if (lead) arm(out, mix(-30, -14, go) + 30 * settle, mix(16, 52, go) - 6 * settle, 8, mix(84, 50, go), 48, 8);
  else arm(out, mix(40, 66, go) - 24 * settle, mix(14, 30, go) + 16 * settle, 18, mix(94, 40, go) - 4 * settle, mix(36, 54, go), 10);
  out.lift += 4 * wander;
  return mixArm(out, 42, 34, 18, 44, 62, 6, near * 0.7);
}

const mixArm = (a: ArmPose, lift: number, spread: number, turn: number, elbow: number, palm: number, wrist: number, t: number): ArmPose =>
  arm(a, mix(a.lift, lift, t), mix(a.out, spread, t), mix(a.turn, turn, t), mix(a.elbow, elbow, t), mix(a.palm, palm, t), mix(a.wrist, wrist, t), a.thumb);

// Over an obstacle ------------------------------------------------------------------------------------------------

export interface Crossing {
  /** Metres of the centre of mass past the place where the hands press (negative: still before it), and the pace. */
  past: number;
  speed: number;
  /** Side of the hand that carries, 0 for both. */
  support: -1 | 0 | 1;
  side: -1 | 1;
  /** Seconds to the landing, −1 unknown. */
  left: number;
  /** Seconds since the feet left the ground. */
  since: number;
}

export function vaultLeg(out: LegPose, verb: PlayerSnapshot['verb'], c: Crossing): LegPose {
  const near = c.left < 0 ? 0 : 1 - smooth(c.left / 0.22);
  const { past } = c;
  if (verb === 'kong') {
    // Dive with the legs trailing, then both knees come through between the arms.
    const tuck = ramp(past, -0.35, 0.15);
    const open = ramp(past, 0.35, 0.95);
    leg(out, mix(mix(-14, 112, tuck), 72, open), mix(mix(36, 134, tuck), 54, open), mix(5, 9, tuck), mix(-30, 6, tuck));
  } else if (verb === 'dash-vault') {
    const go = ramp(past, -0.75, -0.2);
    leg(out, mix(40, 92, go), mix(60, 13, go), 5, mix(0, 12, go));
  } else if (verb === 'lazy-vault') {
    // The leg next to the wall goes first, the other follows.
    const near1 = c.support === c.side;
    const go = near1 ? ramp(past, -0.75, -0.25) : ramp(past, -0.45, 0.05);
    leg(out, mix(near1 ? 20 : -16, near1 ? 92 : 84, go), mix(40, near1 ? 22 : 38, go), mix(4, near1 ? -10 : 16, go), 2);
  } else if (verb === 'step-vault') {
    const go = ramp(past, -0.4, 0.1);
    leg(out, mix(-14, 66, go), mix(52, 92, go), 6, 4);
  } else {
    // Speed vault: both legs swing out to the free side, one after the other, and run on.
    const outer = c.support !== c.side;
    const go = outer ? ramp(past, -0.8, -0.25) : ramp(past, -0.62, -0.05);
    const on = ramp(past, 0.7, 1.5);
    const away = outer ? 34 : -26;
    leg(out, mix(mix(outer ? 20 : -14, outer ? 84 : 92, go), outer ? 50 : 24, on), mix(mix(44, outer ? 34 : 62, go), outer ? 34 : 70, on), mix(mix(3, away, go), 4, on), mix(0, 6, go));
  }
  return mixInto(out, 34, 24, 5, 6, near * 0.8);
}

/** The arm that does not carry. */
export function vaultArm(out: ArmPose, verb: PlayerSnapshot['verb'], c: Crossing): ArmPose {
  const on = ramp(c.past, 0.3, 1);
  // Both hands go out together, palms down.
  if (verb === 'kong') return arm(out, mix(62, 30, on), mix(12, 36, on), 14, mix(46, 60, on), mix(90, 76, on), mix(-26, -10, on));
  if (verb === 'dash-vault') return arm(out, mix(-34, 22, on), mix(20, 38, on), 6, mix(24, 56, on), 74, -14);
  if (verb === 'step-vault') return arm(out, 50, 28, 16, 62, 70, -10);
  // Up and out for balance, away from the leaning side.
  return arm(out, mix(52, 34, on), mix(34, 34, on), 14, mix(40, 50, on), 54, 8);
}

export const isVault = (verb: PlayerSnapshot['verb']): boolean => verb === 'kong' || verb === 'dash-vault' || verb === 'lazy-vault' || verb === 'speed-vault' || verb === 'step-vault';

/** Arms that keep the balance on something narrow. `sway` −1..1 is the lean to the right. */
export function balanceArm(out: ArmPose, sway: number, phase: number, side: -1 | 1, time: number): ArmPose {
  const lean = clamp(sway, -1.2, 1.2) * side;
  const step = Math.sin(2 * Math.PI * phase + (side > 0 ? Math.PI : 0));
  // The arm on the falling side drops, the other goes up: the body turns against its lean.
  return arm(out, 62 + 14 * step + 3 * drift(time * 0.7, side), 34 - 26 * lean, 2, 36 + 14 * lean + 4 * drift(time, side + 7), 64, 0);
}
