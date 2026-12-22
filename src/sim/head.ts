import { type Body, Spring } from './body';
import { DT, type HeadProfile, type Mode, type PlayerSnapshot } from './contract';
import { clamp, clamp01, lerp, mad, yawRight } from './vec';

const DEG = Math.PI / 180;

/** Pitch after a landing in degrees at full size, over milliseconds. Kick first, then the dip of a deep one. */
const KICK = [[0, 0], [70, 4], [130, 6], [230, 0], [10000, 0]] as const;
const DIP = [[0, 0], [130, 0], [320, -12], [550, 0], [10000, 0]] as const;

const curve = (table: readonly (readonly [number, number])[], x: number): number => {
  for (let i = 1; i < table.length; i++) {
    const [x1, y1] = table[i]!;
    const [x0, y0] = table[i - 1]!;
    if (x <= x1) {
      const t = (x - x0) / (x1 - x0);
      return lerp(y0, y1, t * t * (3 - 2 * t));
    }
  }
  return 0;
};

/**
 * Natural head motion on top of the true eye position, with the curves of docs/reference/motion-standard.md.
 * The head nods against its own bob so that whatever is looked at holds still.
 */
export class Head {
  /** Slow average of the eye height, so that only the bob is scaled and not the way uphill. */
  private readonly level: Spring;
  private readonly lift = new Spring(0, 14);
  private pitch = 0;
  private yaw = 0;
  private roll = 0;
  private kick = 0;

  constructor(
    public profile: HeadProfile,
    eyeY: number,
  ) {
    this.level = new Spring(eyeY, 4);
  }

  step(b: Body, mode: Mode): void {
    const { profile } = this;
    const eyeY = b.eye.y;
    const ms = (b.tick - b.landed.tick) * DT * 1000;
    const striding = mode === 'ground' && b.speed > 0.6;
    // Off the ground there is no bob to scale: the eye goes exactly where the body goes.
    if (mode !== 'ground' || Math.abs(eyeY - this.level.value) > 0.5) this.level.set(eyeY);
    const bob = eyeY - this.level.to(eyeY);
    let keep = ms < 900 ? lerp(profile.landing, profile.height, clamp01((ms - 500) / 400)) : profile.height;
    // Without any shake a landing still shows, as a small eased dip.
    if (keep === 0 && ms < 900) keep = Math.min(1, 0.06 / Math.max(0.06, Math.abs(bob)));
    this.lift.to(-bob * (1 - keep), 40);

    const size = striding ? clamp01((b.speed - 0.6) / 2.2) : 0;
    const stride = 2 * Math.PI * b.phase;
    const nod = 1.35 * Math.cos(2 * stride) + 0.16 * Math.cos(4 * stride) + 0.95 * Math.cos(stride);
    // No two steps nod alike, and strikes rattle the head a little. Sizes make the angular rates of a jog match
    // raw footage. Nothing here moves at 0.2 to 0.4 Hz, the band that makes people sick.
    const t = b.tick * DT;
    const wave = (hz: number, degrees: number, phase: number): number => degrees * Math.sin(2 * Math.PI * hz * t + phase);
    const vary = 1 + wave(1.13, 0.2, 1);
    const shakePitch = wave(1.37, 0.45, 0) + wave(5.1, 0.34, 2) + wave(7.3, 0.27, 4);
    const shakeYaw = wave(1.9, 0.6, 3) + wave(3.1, 0.35, 2) + wave(5.7, 0.72, 5);
    const shakeRoll = wave(2.3, 0.55, 1) + wave(4.9, 0.8, 4) + wave(7.7, 0.55, 2);
    // The standard gives no measured phase for pan and roll. Roll leans over the stance foot.
    const ease = Math.min(1, DT * 60);
    this.pitch += ((nod * vary + shakePitch) * size * DEG - this.pitch) * ease;
    this.yaw += ((1.75 * Math.sin(stride) + shakeYaw) * size * DEG - this.yaw) * ease;
    this.roll += ((shakeRoll - 1.1 * Math.cos(stride)) * size * DEG - this.roll) * ease;

    const { impact } = b.landed;
    const deep = b.input.pitch > -0.25 ? 0 : clamp01((impact - 5) / 2);
    this.kick = (curve(KICK, ms) * clamp01((impact - 2) / 4) + curve(DIP, ms) * deep) * DEG;
  }

  pose(b: Body): PlayerSnapshot['head'] {
    const { profile } = this;
    const position = b.eye;
    position.y += this.lift.value;
    const swayed = mad(position, yawRight(b.yaw), -b.sideways.value * (1 - Math.max(profile.height, 0)));
    // The neck takes most of the torso's lean out again.
    const posture = profile.level ? 0 : -(b.pitch.value - 0.1) * 0.12 * profile.landing;
    return {
      position: swayed,
      yaw: this.yaw * profile.pan,
      pitch: (profile.level ? 0 : -b.spin) + clamp(posture, -0.12, 0.12) + this.pitch * profile.pitch + this.kick * profile.landing,
      roll: this.roll * profile.roll - b.roll.value * 0.3 * profile.roll,
    };
  }
}
