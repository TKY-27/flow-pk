import type { PlayerSnapshot, SimEvent } from '../contract';
import type { V3 } from '../vec';

/**
 * What the hunt shows to animation, audio, effects, interface and story. Consumers read the snapshot and the
 * event stream and never write to either. See docs/pursuit.md. Player-only events stay in `../contract.ts`.
 */

// Input ----------------------------------------------------------------------------------------------------------

/** What the hands are asked to do during one tick. Movement stays in `InputFrame`. */
export interface ActionFrame {
  fire: boolean;
  /** Bring the gun to the eye. Steadier, and slows a sprint. */
  aim: boolean;
  /** Hit, kick, shove, disarm, tear loose. What it becomes depends on what the body is doing. */
  strike: boolean;
  /** Take the item at your feet. Also happens by itself when a slide or a roll passes over a gun. */
  use: boolean;
  reload: boolean;
  /** Get rid of the gun: at somebody in front, or just away. */
  drop: boolean;
}
export const NO_ACTION: Readonly<ActionFrame> = Object.freeze({ fire: false, aim: false, strike: false, use: false, reload: false, drop: false });

export type Difficulty = 'easy' | 'normal' | 'hard';

// Who ------------------------------------------------------------------------------------------------------------

export type HumanKind = 'warden' | 'interceptor' | 'marksman';
export type UnitKind = HumanKind | 'kestrel';
/** Speakers of docs/story/lines/04-units.txt. A unit keeps its voice for the whole run. */
export type Voice = 'w1' | 'w2' | 'w3' | 'i1' | 'i2' | 'mk' | 'kp' | 'net';

/** What a unit is trying to do. Truthful, and slow to change: it is a plan, not a pose. */
export type Intent =
  | 'post' // at its ordinary work, unaware
  | 'look' // something was heard or half seen
  | 'chase' // straight after a runner it can see or has just seen
  | 'cut' // to a point the runner is expected to reach
  | 'cover' // holding a stair, a door or a crossing
  | 'search'
  | 'shoot' // standing to fire
  | 'help' // with a colleague who is down
  | 'back' // giving up, walking back
  | 'rest' // out of breath
  | 'grapple' // hands on the runner
  | 'out'; // no longer part of this

/** What the hands and trunk are doing on top of `body.verb`. */
export type Gesture =
  | 'none' | 'radio' | 'listen' | 'point' | 'aim' | 'fire' | 'reload' | 'foam'
  | 'reach' | 'hold' | 'swing' | 'tackle' | 'stagger' | 'duck' | 'winded' | 'kneel' | 'refuse' | 'surrender' | 'limp';

export type BodyPart = 'head' | 'chest' | 'belly' | 'leftArm' | 'rightArm' | 'leftLeg' | 'rightLeg';

/** Particles of the physical ragdoll, in this order. Positions are joint centres. */
export const RAGDOLL_POINTS = [
  'pelvis', 'chest', 'head', 'leftShoulder', 'rightShoulder', 'leftElbow', 'rightElbow', 'leftHand', 'rightHand',
  'leftHip', 'rightHip', 'leftKnee', 'rightKnee', 'leftFoot', 'rightFoot',
] as const;

export interface Ragdoll {
  /** xyz per entry of `RAGDOLL_POINTS`. */
  points: Float32Array;
  /**
   * 1: physics owns the pose. Falling values: blend from these points to `body` while getting up. 0: animation
   * owns the pose.
   */
  weight: number;
  /** Muscle tone, 1 protects head and joints, 0 limp. For cloth, hands and face. */
  tone: number;
  /** Lying on the face or on the back when at rest, which picks the get-up. */
  prone: boolean;
}

export interface UnitSnapshot {
  id: number;
  kind: HumanKind;
  voice: Voice;
  intent: Intent;
  gesture: Gesture;
  /** Progress of the gesture, 0..1. */
  gestureTime: number;
  /** The same contract as the player: verb, phase, contacts, eye. Animate it with the same code. */
  body: PlayerSnapshot;
  /** The point in the world at which the eyes look. */
  gaze: V3;
  /** Where the weapon or the reaching hand is pointed. Null when the hands are free. */
  target: V3 | null;
  weapon: 'none' | 'handgun' | 'baton' | 'foam' | 'rifle';
  /** 0 unaware .. 1 certain of what it sees. Rises before the unit reacts, so it can be shown and read. */
  alert: number;
  sees: boolean;
  /** 0 exhausted .. 1 fresh. */
  breath: number;
  /** Speed of the body from outside, decaying: lean, flail and step to keep balance. m/s, world space. */
  impulse: V3;
  /** Last place hit, for posture. */
  wound: BodyPart | null;
  ragdoll: Ragdoll | null;
  /** Marksmen: scope reflection as seen by the player, 0..1, and the visible laser. */
  glint: number;
  laser: { from: V3; to: V3; lock: number } | null;
}

export interface KestrelSnapshot {
  id: number;
  intent: 'arrive' | 'search' | 'track' | 'close' | 'recover' | 'fall' | 'wreck' | 'leave';
  position: V3;
  velocity: V3;
  yaw: number;
  pitch: number;
  roll: number;
  /** 0..1 rotor effort, for pitch of the sound. */
  throttle: number;
  gaze: V3;
  sees: boolean;
  /** Cable from the drone to the hook. Attached when `held`. `charge` 0..1 leads each shock. */
  tether: { end: V3; held: boolean; strain: number; charge: number } | null;
}

/** Where the runner is held by hands or by cable, for arms and camera. */
export interface HoldSnapshot {
  by: number;
  kind: 'grab' | 'tether';
  /** Point on the runner's body, world space. */
  at: V3;
  /** 1 firm .. 0 torn loose. */
  grip: number;
  /** 0..1. The run ends at 1. */
  secured: number;
}

// Things ---------------------------------------------------------------------------------------------------------

export interface FoamSnapshot {
  id: number;
  phase: 'flight' | 'swell' | 'set' | 'crumble';
  position: V3;
  radius: number;
  /** Radius when fully swollen, so effects can prepare. */
  full: number;
  /** Progress of the phase, 0..1. */
  time: number;
}

export interface ItemSnapshot {
  id: number;
  kind: 'handgun';
  rounds: number;
  position: V3;
  yaw: number;
}

export interface LooseSnapshot {
  id: number;
  kind: 'can' | 'pot' | 'bucket' | 'crate' | 'chair';
  position: V3;
  velocity: V3;
  spin: number;
  awake: boolean;
}

export interface SheetSnapshot {
  id: number;
  /** Top corners of a hung cloth and its drop. */
  a: V3;
  b: V3;
  drop: number;
  /** Displacement of the lower edge along the horizontal normal, metres, from wind and bodies. */
  swing: number;
}

export interface BirdsSnapshot {
  id: number;
  position: V3;
  count: number;
  flown: boolean;
}

export interface PaneSnapshot {
  id: number;
  centre: V3;
  normal: V3;
  half: [number, number];
  state: 'whole' | 'cracked' | 'gone';
}

// The run --------------------------------------------------------------------------------------------------------

export type Act = 1 | 2 | 3;
export type Alarm =
  | 'quiet' // nobody knows
  | 'contact' // somebody sees the runner
  | 'pursuit' // nobody sees the runner, everybody knows roughly where
  | 'search' // the trail is cold
  | 'widen';

export interface Helicopter {
  site: string;
  /** The turn moves it from the first site to the second. */
  state: 'inbound' | 'waved-off' | 'holding' | 'landing' | 'waiting' | 'gone';
  /** Seconds left on the roof while `waiting`, otherwise until the pilot must leave. */
  remaining: number;
}

export interface GunSnapshot {
  rounds: number;
  capacity: number;
  spare: number;
  /** 0 idle, otherwise progress of the reload. */
  reload: number;
  raised: number;
}

export interface RunnerSnapshot {
  health: number;
  /** Seconds until regeneration starts, 0 while it runs. */
  regenDelay: number;
  /** 0..1 from rounds passing close. */
  suppression: number;
  gun: GunSnapshot | null;
  /** Difference between view and barrel, radians: sway from breath, wounds and speed, plus recoil. Show it on the gun. */
  aimOffset: { yaw: number; pitch: number };
  /** Kick to add to the camera, radians, already decaying. */
  kick: { yaw: number; pitch: number };
  holds: HoldSnapshot[];
  /** How exposed the runner is to eyes that are looking, 0..1. For the interface only when a setting asks for it. */
  exposure: number;
}

export interface Score {
  seconds: number;
  distance: number;
  /** Each 0..1000. */
  time: number;
  flow: number;
  style: number;
  evasion: number;
  damage: number;
  total: number;
}

export interface RunStats {
  topSpeed: number;
  meanSpeed: number;
  highestAltitude: number;
  longestDrop: number;
  longestGap: number;
  secondsStill: number;
  secondsSeen: number;
  timesSeen: number;
  timesLost: number;
  shotsAtRunner: number;
  hitsOnRunner: number;
  shotsFired: number;
  takedowns: number;
  escapes: number;
  damageTaken: number;
  verbs: Record<string, number>;
}

export type Outcome = 'caught' | 'shot' | 'fell' | 'too_late' | 'extracted';

export interface HuntSnapshot {
  tick: number;
  seconds: number;
  /** Multiply the accumulated display time by this. Never the step. */
  timeScale: number;
  act: Act;
  alarm: Alarm;
  goal: { site: string; position: V3 };
  helicopter: Helicopter;
  runner: RunnerSnapshot;
  units: UnitSnapshot[];
  kestrels: KestrelSnapshot[];
  foam: FoamSnapshot[];
  items: ItemSnapshot[];
  loose: LooseSnapshot[];
  sheets: SheetSnapshot[];
  birds: BirdsSnapshot[];
  panes: PaneSnapshot[];
  score: Score;
  stats: RunStats;
  outcome: Outcome | null;
}

// Events ---------------------------------------------------------------------------------------------------------

/** Keys of docs/story/lines/04-units.txt and the pools of 01 to 03 that depend on the hunt. */
export type Pool =
  | 'last_seen' | 'heading' | 'net_state' | 'doors_ambient' | 'patrol' | 'spot' | 'chase' | 'stairs' | 'gap' | 'flank'
  | 'ahead' | 'fire_warning' | 'reload' | 'hold_fire' | 'lost' | 'search' | 'give_up' | 'colleague_down' | 'self_down'
  | 'foam_out' | 'marksman_radio' | 'kestrel_radio'
  // Handler, pilot and controller
  | 'first_sighting' | 'shot_at' | 'lost_them' | 'marksman' | 'drone' | 'foam' | 'weapon' | 'to_units' | 'regret_shots'
  | 'lost_sight' | 'standing_still' | 'marksman_near' | 'caught' | 'fell' | 'too_late';

export type StrikeKind = 'slide' | 'wall-kick' | 'vault-kick' | 'stomp' | 'shoulder' | 'shove' | 'disarm' | 'baton' | 'tackle';

export type HuntEvent =
  /**
   * Somebody has a true reason to speak. `lines` are the variants that are true now; choose among them. `speech-void` with the
   * same id follows if the reason ends, so a line that has not started must be dropped.
   */
  | { type: 'speech'; tick: number; id: number; pool: Pool; voice: Voice | 'handler' | 'pilot' | 'controller'; lines: string[]; unit: number | null; at: V3 | null }
  | { type: 'speech-void'; tick: number; id: number }
  | { type: 'alarm'; tick: number; alarm: Alarm; from: Alarm }
  /** Movement event of a pursuer, in the same shape as the player's. Drives their steps, landings and hands. */
  | { type: 'unit-body'; tick: number; unit: number; event: SimEvent }
  /** People come from somewhere. `from` is a stair door, a vehicle or a post, never thin air. */
  | { type: 'arrive'; tick: number; unit: number; kind: UnitKind; how: 'stair' | 'van' | 'post' | 'launch'; at: V3 }
  /** A door that somebody has just come through, heard before anybody is seen. */
  | { type: 'door'; tick: number; at: V3 }
  | { type: 'leave'; tick: number; unit: number; at: V3 }
  | { type: 'notice'; tick: number; unit: number; how: 'sight' | 'sound' | 'radio' | 'birds'; at: V3 }
  | { type: 'reaction'; tick: number; unit: number; kind: 'stagger' | 'fall' | 'edge' | 'down' | 'rise' | 'surrender' | 'collide' | 'refuse' | 'winded' | 'flinch'; at: V3; impulse: V3; part: BodyPart | null }
  | { type: 'strike'; tick: number; kind: StrikeKind; by: number | 'runner'; on: number | 'runner'; at: V3; impulse: V3 }
  | { type: 'hold'; tick: number; kind: HoldSnapshot['kind']; by: number; phase: 'start' | 'slip' | 'break' | 'secured'; at: V3 }
  /** `path` holds the muzzle, each ricochet or exit point, and the end. */
  | { type: 'shot'; tick: number; by: number | 'runner'; weapon: 'handgun' | 'rifle'; path: V3[] }
  | { type: 'dry-fire'; tick: number; by: number | 'runner' }
  | { type: 'impact'; tick: number; kind: 'stop' | 'ricochet' | 'enter' | 'exit'; at: V3; normal: V3; surface: number; energy: number }
  /** A round passes the runner's head. */
  | { type: 'whiz'; tick: number; at: V3; distance: number }
  | { type: 'hurt'; tick: number; amount: number; cause: 'round' | 'baton' | 'shock' | 'fall' | 'tackle'; part: BodyPart | null; from: V3 }
  | { type: 'wounded'; tick: number; unit: number; part: BodyPart; at: V3; impulse: V3 }
  | { type: 'item'; tick: number; item: number; phase: 'drop' | 'take' | 'empty'; at: V3 }
  | { type: 'reload'; tick: number; by: number | 'runner'; phase: 'start' | 'end' }
  | { type: 'foam'; tick: number; foam: number; phase: FoamSnapshot['phase'] | 'gone'; at: V3 }
  | { type: 'glass'; tick: number; pane: number; phase: 'crack' | 'break'; at: V3; impulse: V3 }
  | { type: 'birds'; tick: number; flock: number; at: V3 }
  | { type: 'sheet'; tick: number; sheet: number; at: V3 }
  | { type: 'loose'; tick: number; loose: number; at: V3; speed: number; surface: number }
  | { type: 'kestrel'; tick: number; kestrel: number; what: 'launch' | 'gust' | 'glass' | 'bump' | 'tether' | 'snag' | 'down'; at: V3 }
  | { type: 'pickup'; tick: number; what: 'handgun' | 'rounds'; count: number }
  /** Rare, short, decided here. `scale` is already in the snapshot's `timeScale`. */
  | { type: 'moment'; tick: number; kind: 'disarm' | 'catch' | 'final-jump'; scale: number; seconds: number }
  /** Story beats the hunt decides. The cinema and narrative owners play them. */
  | { type: 'story'; tick: number; beat: 'turn' | 'turn-done' | 'act' | 'mole' | 'helicopter-landing' | 'helicopter-gone' | 'boarding'; act: Act }
  | { type: 'outcome'; tick: number; outcome: Outcome };

/** One ordered stream for all presentation. */
export type GameEvent = SimEvent | HuntEvent;
