import type { V3 } from './vec';

/**
 * The boundary between the simulation and everything that presents or drives it.
 * Consumers read snapshots and events and never write to the simulation. See docs/movement.md.
 */

/** Seconds per tick. `Loop.STEP` holds the same value. */
export const DT = 1 / 120;

/** What the player asks for during one tick. Bots, replays and devices all produce this and nothing else. */
export interface InputFrame {
  /** Stick, −1..1: x right, y forward, relative to `yaw`. Length above 1 is clamped. */
  moveX: number;
  moveY: number;
  /** Absolute view angles in radians, as in `View`: yaw 0 looks along −Z and turns left, pitch up is positive. */
  yaw: number;
  pitch: number;
  /** Up intent: jump, vault, climb, wall run, kick off, release a bar. The press matters, and holding keeps the intent. */
  jump: boolean;
  /** Down intent: slide, crouch, roll, drop off a ledge. */
  crouch: boolean;
  sprint: boolean;
  /** Head turned away from `yaw`, radians, left positive: a look over the shoulder. Movement keeps following `yaw`. */
  glance?: number;
}

export const NO_INPUT: Readonly<InputFrame> = Object.freeze({
  moveX: 0,
  moveY: 0,
  yaw: 0,
  pitch: 0,
  jump: false,
  crouch: false,
  sprint: false,
});

/** The physical situation of the body. Exactly one is true at a time. */
export type Mode =
  | 'ground' // supported by feet, including the short flight inside a running stride
  | 'air' // ballistic, no support expected soon
  | 'path' // executing a planned manoeuvre with known contacts: vault, mantle, climb-up, roll
  | 'wall' // feet on a wall: wall run or wall climb
  | 'hang' // hands on a ledge or bar, not swinging
  | 'swing' // rotating about a bar
  | 'cable' // hanging from a cable or pipe and travelling along it
  | 'ladder' // on rungs or a vertical pipe
  | 'slide'
  | 'down'; // knocked down after a hard landing or a trip

/** What a spectator would call the current action. Animation picks its style from this. */
export type Verb =
  | 'stand' | 'walk' | 'run' | 'sprint' | 'crouch' | 'balance'
  | 'jump' | 'standing-jump' | 'precision' | 'stride' | 'drop' | 'fall'
  | 'step-vault' | 'speed-vault' | 'kong' | 'dash-vault' | 'lazy-vault' | 'mount'
  | 'wall-run' | 'wall-kick' | 'wall-climb'
  | 'cat-leap' | 'mantle' | 'climb-up' | 'hang' | 'shimmy' | 'corner'
  | 'slide' | 'roll' | 'swing' | 'zipline' | 'ladder'
  | 'land' | 'hard-landing' | 'stumble' | 'catch'
  | 'lower' // turning round at an edge and letting the body down into a hang
  | 'underbar' // feet first through a gap, hands on the bar above it
  | 'pipe' // up or down a single vertical pipe, hands on it and feet against the wall
  | 'hand-over-hand' // along a level pipe or cable, one hand at a time
  | 'back-fall'; // a hard landing without way on, or backwards: down on the seat and up over one side

export type Limb = 'leftHand' | 'rightHand' | 'leftFoot' | 'rightFoot';
export const LIMBS: readonly Limb[] = ['leftHand', 'rightHand', 'leftFoot', 'rightFoot'];

export interface Contact {
  /** Touching now. While true and `sliding` is false, `point` does not move. */
  active: boolean;
  /** World position of the palm or the ball of the foot: current contact, or the planned one while `eta` > 0. */
  point: V3;
  /** Surface normal at the point, away from the surface. */
  normal: V3;
  /** Share of the total contact force carried here, 0..1. */
  weight: number;
  surface: number;
  /** The contact travels with the body, as in a slide or on a cable. */
  sliding: boolean;
  /** Seconds the current state has lasted. */
  time: number;
  /** Seconds until this planned contact begins, so a hand or foot can reach in time. −1 when nothing is planned. */
  eta: number;
}

/** Outcome of the last skill-timed action. */
export interface Technique {
  verb: Verb;
  /** 0 clumsy, 1 clean. Costs speed when low; never changes what is allowed. */
  quality: number;
  /** Signed error of the take-off against the ideal, metres. Positive means too close to the obstacle or edge. */
  error: number;
  tick: number;
}

/** What pressing `jump` would do now. For tutorials and accessibility cues; null when it is just a plain hop. */
export interface Offer {
  verb: Verb;
  /** Where the first new contact would be. */
  point: V3;
}

export interface PlayerSnapshot {
  tick: number;
  mode: Mode;
  verb: Verb;
  /**
   * Progress through the current verb, 0..1. On the feet it is the stride phase of docs/reference/motion-standard.md:
   * 0 is the middle of the left stance, 0.5 the middle of the right one.
   */
  phase: number;
  /** Steps per second while walking or running, 0 otherwise. */
  cadence: number;
  verbTime: number;

  /** Centre of mass. This is what physics moves. */
  com: V3;
  /** Where the soles would be if the legs hung straight down. Use it for shadows, minimap and AI, not for foot placement. */
  position: V3;
  velocity: V3;
  /** Felt acceleration (contact force per mass), m/s². Zero in free flight and +9.81 up at rest. */
  force: V3;

  /** Direction the chest faces, radians. Follows the view with the inertia of a body. */
  yaw: number;
  /** Where the eyes point: the view asked for plus the present turn of the neck in a glance. */
  viewYaw: number;
  viewPitch: number;
  /** Torso attitude relative to upright, radians: pitch forward (a roll passes through 2π) and roll to the right. */
  torsoPitch: number;
  torsoRoll: number;
  /** Height of the centre of mass over the support, 1 standing .. 0.35 folded. */
  stature: number;

  contacts: Record<Limb, Contact>;
  /** Where the eyes really are. Hands, body and shadow belong to this point. */
  eye: V3;
  /**
   * Neutral camera pose: `eye` with bob, nod, sway and landing scaled by the chosen `HeadProfile`.
   * The angles are offsets to add to the view, radians: yaw left, pitch up and roll right are positive. Yaw is large
   * when the body has turned away from the view, as in a hang: a neck only turns so far. Pitch includes the glance at the
   * next hold, up to 29 degrees in the default profile, from about 0.6 s before a hand touches until just after it.
   */
  head: { position: V3; yaw: number; pitch: number; roll: number };

  /** Ground under the player, or the last one. */
  surface: number;
  /** Unit normal of the supporting surface. */
  normal: V3;
  /** Height above the ground below, metres, capped at 60. */
  altitude: number;
  /** Width of the support across the direction of travel, capped at 1.2 m. Under 0.35 is a balance situation. */
  supportWidth: number;
  /**
   * How far the arms are held out for balance, 0 relaxed .. 1 wide open at both edges of the view: on narrow things,
   * in flight, and over the steps that catch a landing gone slightly wrong. A hand with a contact ignores it.
   */
  armSpread: number;
  /** Sideways lean while balancing, −1 falls left, +1 falls right. */
  sway: number;

  /** 0..1 health as used by movement. */
  condition: number;
  /** 0..1 physical effort over the last seconds, for breathing. It never limits movement. */
  exertion: number;
  technique: Technique | null;
  offer: Offer | null;
  /** Set once the player has suffered a fall nobody survives. */
  dead: boolean;
}

/** Gains on natural head motion, from the camera profiles in docs/reference/motion-standard.md. */
export interface HeadProfile {
  pitch: number;
  pan: number;
  roll: number;
  /** Share of the up-and-down bob that is kept. */
  height: number;
  landing: number;
  /** Share of the glance that people cast at what their hands or feet are about to meet. */
  gaze: number;
  /** Keep the horizon level through rolls instead of tumbling. */
  level: boolean;
}

export const HEAD: Record<'authentic' | 'comfortable' | 'motion_safe', HeadProfile> = {
  authentic: { pitch: 1, pan: 0.7, roll: 0.8, height: 1, landing: 1, gaze: 1, level: false },
  comfortable: { pitch: 0.3, pan: 0.2, roll: 0.35, height: 0.6, landing: 0.5, gaze: 0.8, level: false },
  motion_safe: { pitch: 0, pan: 0, roll: 0, height: 0, landing: 0, gaze: 0, level: true },
};

export type LandingClass = 'soft' | 'absorbed' | 'rolled' | 'hard' | 'fatal';

export type SimEvent =
  /** `force` is the peak in body weights, `speed` the horizontal speed. */
  | { type: 'footfall'; tick: number; foot: 'left' | 'right'; kind: 'step' | 'plant' | 'land' | 'wall' | 'rung'; point: V3; normal: V3; surface: number; force: number; speed: number }
  | { type: 'hand'; tick: number; hand: 'left' | 'right'; kind: 'push' | 'grab' | 'slap' | 'release'; point: V3; normal: V3; surface: number; force: number }
  | { type: 'takeoff'; tick: number; verb: Verb; point: V3; surface: number; velocity: V3; quality: number }
  /** `impact` is the speed into the surface, m/s; `drop` the height fallen from the apex. */
  | { type: 'landing'; tick: number; result: LandingClass; point: V3; surface: number; impact: number; drop: number; speed: number }
  /** Cloth, sole or shoulder dragging along a surface. Sent repeatedly while it lasts. */
  | { type: 'scrape'; tick: number; part: 'body' | 'foot' | 'hand'; point: V3; surface: number; speed: number }
  /** Geometry passed the head or shoulders closely at speed. `side` −1 left, 0 above, 1 right. */
  | { type: 'near-miss'; tick: number; point: V3; distance: number; speed: number; side: -1 | 0 | 1; surface: number }
  | { type: 'verb'; tick: number; verb: Verb; from: Verb }
  | { type: 'stumble'; tick: number; cause: 'clip' | 'landing' | 'balance' | 'surface'; severity: number }
  /** The body hit something it did not mean to. */
  | { type: 'bump'; tick: number; point: V3; normal: V3; surface: number; speed: number };

/** How much the game helps. Every field is an explicit quantity, never a hidden magnet. */
export interface Assist {
  /** A press up to this long before it can act still counts, seconds. */
  buffer: number;
  /** A jump still works this long after the foot left the edge, seconds. */
  coyote: number;
  /** Largest change of take-off heading made to reach a landing or hold, radians. */
  aim: number;
  /** Largest change of take-off speed made to reach a landing or hold, share of the current speed. */
  stride: number;
  /** Sideways acceleration available in flight, m/s². A real body has almost none. */
  air: number;
  /** Holding `jump` keeps asking, so the best take-off is chosen for you. */
  hold: boolean;
  /** Sprinting into something passable traverses it without a press. */
  auto: boolean;
  /** Without sprint, the player stops at drops instead of walking off. */
  edges: boolean;
  /** Share of balance sway removed. */
  balance: number;
  /** A fall within arm's reach of a ledge is caught without a press. */
  catch: boolean;
}

export const ASSIST: Record<'off' | 'light' | 'full', Assist> = {
  off: { buffer: 0.1, coyote: 0.05, aim: 0.035, stride: 0.04, air: 0.3, hold: false, auto: false, edges: false, balance: 0, catch: false },
  light: { buffer: 0.15, coyote: 0.1, aim: 0.14, stride: 0.1, air: 0.8, hold: true, auto: false, edges: true, balance: 0.4, catch: true },
  full: { buffer: 0.25, coyote: 0.14, aim: 0.3, stride: 0.18, air: 1.6, hold: true, auto: true, edges: true, balance: 0.85, catch: true },
};
