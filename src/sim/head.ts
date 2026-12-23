import * as M from '../core/exact';
import { type Body, Spring } from './body';
import { DT, type HeadProfile, LIMBS, type Mode, type PlayerSnapshot, type Verb } from './contract';
import { add, clamp, clamp01, clampLen, dist, len, lerp, mad, mul, reject, sub, v3, wrapAngle, yawRight, type V3 } from './vec';

const DEG = Math.PI / 180;
/** Free space kept round the eyes: the near plane of a camera and the depth of a brow. */
const FACE = 0.11;
/** The same where there is no room for that. */
const BROW = 0.06;
/** Fastest the eyes move against the body, m/s, and how hard they get there, m/s². A neck does no more, and more reads as a cut. */
const NECK = 4.2;
const JERK = 260;
/** Neck, back and eyes together turn this far from the chest. Beyond it the view would look through the runner's own body. */
const TURN = 2;
/** Looking over the shoulder in a hang, the head leans back out from between the raised arms by this much, metres. */
const LEAN = 0.3;

/** Pitch after a landing in degrees at full size, over milliseconds. Kick first, then the dip of a deep one. */
const KICK = [[0, 0], [70, 4], [130, 6], [230, 0], [10000, 0]] as const;
const DIP = [[0, 0], [130, 0], [320, -12], [550, 0], [10000, 0]] as const;

/** Furthest the eyes leave the player's aim for a hold or a landing: down, up, radians. */
const GLANCE = { down: 0.64, up: 0.5 } as const;
/** Share of it for a landing that is run out of, which is seen from further away. */
const FEET = 0.6;
/** The same for palms slapping down out of a drop: the ground is all there is to see. */
const SLAP = 1.65;
/** Centre of mass above the landing at its highest, from which the hands will be needed there. */
const DEEP = 3;
/** Verbs that end with the eyes on the place where the feet come down. */
const DOWNWARD: ReadonlySet<Verb> = new Set<Verb>(['precision', 'standing-jump', 'kong', 'dash-vault', 'speed-vault', 'lazy-vault', 'mount']);
/** Verbs that end with the hands pressing on a top. */
const OVER: ReadonlySet<Verb> = new Set<Verb>(['climb-up', 'mantle', 'wall-climb', 'mount']);
/** Chin on the chest in the middle of a roll: the eyes get ahead of the back and see the runner's own knees. */
const TUCK = 0.8;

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
  private lift = 0;
  private pitch = 0;
  private yaw = 0;
  private roll = 0;
  private kick = 0;
  /** Where the eyes would be, moved out of anything the lean of the body or the bob would push them into. */
  private free: V3 | null = null;
  /** The camera as seen from the centre of mass, and how fast it moves there. */
  private place: V3 | null = null;
  private drift: V3 = v3();
  private brush: V3 = v3();
  private camera: V3 | null = null;
  /** View against chest, unwrapped, and how much of it the neck gives back. */
  private apart = 0;
  private readonly held = new Spring(0, 16);
  private readonly glance = new Spring(0, 14);
  private readonly lean = new Spring(0, 7);

  constructor(
    public profile: HeadProfile,
    eyeY: number,
  ) {
    this.level = new Spring(eyeY, 4);
  }

  /** The nearest clear place to `want` on the way from the middle of the chest, which is never inside anything. */
  private clear(b: Body, want: V3): V3 {
    const roomy = this.past(b, want, FACE);
    // Rather close to the brick than back in the runner's own collar.
    return dist(roomy, want) < 0.08 ? roomy : this.past(b, want, BROW);
  }

  private past(b: Body, want: V3, size: number): V3 {
    const from = { ...b.p, y: Math.min(want.y, b.p.y + 0.3) };
    const way = sub(want, from);
    const hit = b.world.sweep(from, from, size, way);
    if (!hit) return want;
    // A face turns aside: along the wall it goes on, into it it does not.
    const at = mad(from, way, Math.max(0, hit.dist - 0.01) / Math.max(1e-6, len(way)));
    const rest = reject(sub(want, at), hit.normal);
    const again = b.world.sweep(at, at, size, rest);
    return again ? mad(at, rest, Math.max(0, again.dist - 0.01) / Math.max(1e-6, len(rest))) : add(at, rest);
  }

  /** Exactly to where the head belongs as long as a neck keeps up, and in one smooth movement where it does not. */
  private follow(aim: V3): void {
    if (!this.place) this.place = aim;
    const left = sub(aim, this.place);
    const far = len(left);
    const pace = Math.min(far / DT, NECK, Math.sqrt(1.4 * JERK * far));
    const want = far > 1e-9 ? mul(left, pace / far) : left;
    this.drift = add(this.drift, clampLen(sub(want, this.drift), JERK * DT));
    this.place = mad(this.place, this.drift, DT);
  }

  /** The place the eyes are on: the next hold until the palm lies on it, or the ground at the end of a deep fall. */
  private target(b: Body, mode: Mode): { at: V3; share: number } | null {
    let at: V3 | null = null;
    let share = 1;
    // A runner in full flow glances at a hold. Only a climber studies it.
    const swift = mode === 'path' && b.speed > 4.5;
    let soonest = swift ? 0.4 : 0.6;
    for (const limb of LIMBS) {
      const c = b.contacts[limb];
      const foot = limb === 'leftFoot' || limb === 'rightFoot';
      // Over a gap the eyes stay on the way ahead; down a drop they are on the ground.
      if (foot && (at || mode !== 'air' || (b.apex - c.point.y < 2.3 && !DOWNWARD.has(b.verb)))) continue;
      const low = b.stature.value < 0.87 && (mode === 'ground' || mode === 'down');
      const due = c.active ? (!foot && (low ? c.time < 0.3 : !c.sliding && c.time < 0.07) ? 0 : -1) : c.eta;
      if (due < 0 || due >= soonest) continue;
      at = c.point;
      soonest = due;
      share = swift ? 0.7 : foot && b.verb !== 'precision' && b.verb !== 'standing-jump' ? (b.apex - c.point.y > DEEP && due < 0.3 ? SLAP : FEET) : low ? SLAP : 1;
    }
    // Over the edge of a climb, all there is to see is the top in front of the hands.
    const { leftHand, rightHand } = b.contacts;
    if (!at && mode === 'path' && OVER.has(b.verb) && (leftHand.active || rightHand.active)) {
      const { point } = leftHand.active ? leftHand : rightHand;
      if (b.eye.y > point.y + 0.12) return { at: mad(point, b.facing, 0.8), share: 0.9 };
    }
    return at && { at, share };
  }

  step(b: Body, mode: Mode): void {
    const { profile } = this;
    const target = this.target(b, mode);
    if (target) {
      const { eye, facing } = b;
      const { at, share } = target;
      const away = Math.max(0.05, (at.x - eye.x) * facing.x + (at.z - eye.z) * facing.z);
      this.glance.to(clamp(M.atan2(at.y - eye.y, away) - b.input.pitch, -GLANCE.down * share, GLANCE.up));
    } else this.glance.to(0, b.speed > 4 ? 11 : 7);
    const eyeY = b.eye.y;
    const ms = (b.tick - b.landed.tick) * DT * 1000;
    const striding = mode === 'ground' && b.speed > 0.6;
    // Off the ground there is no bob to scale: the eye goes exactly where the body goes.
    if (mode !== 'ground' || Math.abs(eyeY - this.level.value) > 0.5) this.level.set(eyeY);
    const bob = eyeY - this.level.to(eyeY);
    let keep = ms < 900 ? lerp(profile.landing, profile.height, clamp01((ms - 500) / 400)) : profile.height;
    // Without any shake a landing still shows, as a small eased dip.
    if (keep === 0 && ms < 900) keep = Math.min(1, 0.06 / Math.max(0.06, Math.abs(bob)));
    // Taken out in the same tick. A follower would come half a step late and shake the view instead of calming it.
    this.lift = -bob * (1 - keep);

    const size = striding ? clamp01((b.speed - 0.6) / 2.2) : 0;
    const stride = 2 * Math.PI * b.phase;
    const nod = 1.35 * M.cos(2 * stride) + 0.16 * M.cos(4 * stride) + 0.95 * M.cos(stride);
    // No two steps nod alike, and strikes rattle the head a little. Sizes make the angular rates of a jog match
    // raw footage. Nothing here moves at 0.2 to 0.4 Hz, the band that makes people sick.
    const t = b.tick * DT;
    const wave = (hz: number, degrees: number, phase: number): number => degrees * M.sin(2 * Math.PI * hz * t + phase);
    const vary = 1 + wave(1.13, 0.2, 1);
    const shakePitch = wave(1.37, 0.45, 0) + wave(5.1, 0.34, 2) + wave(7.3, 0.27, 4);
    const shakeYaw = wave(1.9, 0.6, 3) + wave(3.1, 0.35, 2) + wave(5.7, 0.72, 5);
    const shakeRoll = wave(2.3, 0.55, 1) + wave(4.9, 0.8, 4) + wave(7.7, 0.55, 2);
    // The standard gives no measured phase for pan and roll. Roll leans over the stance foot.
    const ease = Math.min(1, DT * 60);
    this.pitch += ((nod * vary + shakePitch) * size * DEG - this.pitch) * ease;
    this.yaw += ((1.75 * M.sin(stride) + shakeYaw) * size * DEG - this.yaw) * ease;
    this.roll += ((shakeRoll - 1.1 * M.cos(stride)) * size * DEG - this.roll) * ease;

    this.apart += wrapAngle(b.input.yaw + b.neck.value - b.yaw - this.apart);
    // Looking all the way round goes over the other shoulder in the end.
    if (Math.abs(this.apart) > 3.7) this.apart = wrapAngle(this.apart);
    this.held.to(clamp(this.apart, -TURN, TURN) - this.apart);

    const want = b.eye;
    // The camera has its own share of the bob and sway.
    const own = mul(yawRight(b.yaw), -b.sideways.value * (1 - Math.max(profile.height, 0)));
    own.y += this.lift;
    const back = this.lean.to(mode === 'hang' ? LEAN * clamp01((Math.abs(this.apart) - 0.7) / 0.6) : 0);
    own.x -= b.facing.x * back;
    own.z -= b.facing.z * back;
    const aim = sub(this.clear(b, add(want, own)), b.p);
    this.follow(aim);
    const at = add(b.p, this.place as V3);
    // On the way there it may brush something. It is let out of it by the shortest way, and not in one go.
    const near = b.world.closest(at, BROW);
    this.brush = add(this.brush, clampLen(sub(near ? mul(near.normal, BROW - near.dist) : v3(), this.brush), 0.012));
    this.camera = add(at, this.brush);
    this.free = sub(this.camera, own);

    const { impact } = b.landed;
    const deep = b.input.pitch > -0.25 ? 0 : clamp01((impact - 5) / 2);
    this.kick = (curve(KICK, ms) * clamp01((impact - 2) / 4) + curve(DIP, ms) * deep) * DEG;
  }

  /** The eyes in the body, clear of walls and ceilings. */
  get eye(): V3 | null {
    return this.free;
  }

  pose(b: Body): PlayerSnapshot['head'] {
    const { profile } = this;
    // The neck takes most of the torso's lean out again.
    const posture = profile.level ? 0 : -(b.pitch.value - 0.1) * 0.12 * profile.landing;
    return {
      position: { ...(this.camera ?? b.eye) },
      yaw: this.yaw * profile.pan + this.held.value,
      pitch: (profile.level ? 0 : -b.spin - TUCK * M.sin(b.spin / 2) ** 2) + clamp(posture, -0.12, 0.12) + this.pitch * profile.pitch + this.kick * profile.landing + this.glance.value * profile.gaze,
      // In a roll the head goes the way of the shoulder, and the horizon with it.
      roll: this.roll * profile.roll - b.roll.value * 0.5 * profile.roll + (profile.level ? 0 : b.roll.value * 1.2 * M.sin(b.spin / 2)),
    };
  }
}
