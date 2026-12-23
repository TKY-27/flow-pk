import type { Difficulty } from './contract';

/**
 * What the Directorate is like today. The three settings differ in what people know, dare and are allowed to do.
 * Numbers follow from that; no setting changes the physics of the runner or of anybody else.
 */
export interface Rules {
  /** Nobody hunts, and the pilot has all day. */
  alone?: true;
  /** People in the field per act, everybody included. */
  strength: readonly [number, number, number];
  interceptors: readonly [number, number, number];
  marksmen: readonly [number, number, number];
  kestrels: readonly [number, number, number];
  foam: readonly [boolean, boolean, boolean];

  /** Seconds between seeing something and acting on it. */
  reaction: number;
  /** Seconds a report needs from one pair of eyes to the other ears. */
  radio: number;
  /** The dispatcher works out where the runner will be, instead of where the runner was. */
  predicts: boolean;
  /** Units that may leave the direct line to get ahead. */
  cutters: number;
  /** Units that run along with the runner on the next roofs, in full view, before anybody closes in. */
  flankers: number;
  /** One goes in while the others wait at the ways out. */
  flushes: boolean;
  /** Units do not shout while they are unseen. */
  quiet: boolean;
  /** Seconds a cold trail is worked before people go back to their doors. */
  patience: number;

  /** People who may fire at the same time, and only from a stand. */
  guns: number;
  /** Angular error of a settled warden, radians. */
  aim: number;
  /** Rounds that go wide on purpose before one is meant to hit. */
  warnings: number;
  /** Wardens fire at a runner who moves faster than this only when it is close, m/s. */
  shootsRunner: number;
  /** Health taken by a round in the body. */
  round: number;
  /** Seconds the marksman's laser rests before it locks. */
  laser: number;

  /** Rounds found in a dropped handgun, least and most. */
  found: readonly [number, number];
  /** Seconds after the last harm before health returns, and health per second. */
  regenDelay: number;
  regenRate: number;
  /**
   * Round-up day: everybody has been told to stay at home. Seconds in an open street until somebody at a window or in a
   * coach has called the runner in, and people who then close in from the corners around.
   */
  callout: number;
  street: number;
  /** People near the runner at one time up on the roofs. Fewer than below, and the better ones. */
  roof: number;
  /** Marksmen who have the railway deck in view, and seconds that one of them needs between two rounds. */
  deck: number;
  bolt: number;
  /** Seconds that the pilot can wait after the turn. */
  fuel: number;
  /** Seconds two hands need to end the run. */
  secure: number;
  /** Seconds after tearing loose in which nobody reaches again: the head start that a won struggle is worth. */
  grace: number;
  /** Pull that a healthy runner can break per second of struggling. */
  struggle: number;

  /** What the director may do. */
  director: {
    /** Seconds of quiet after a peak, least and most. */
    rest: readonly [number, number];
    /** Seconds pressure may last before it has to let go. */
    peak: number;
    /** Seconds between two decisions to send somebody, least and most. */
    cadence: readonly [number, number];
    /** Put people ahead of the runner, and not only behind. */
    ahead: boolean;
    /** Bring somebody new while the runner is badly hurt. */
    merciless: boolean;
    /** Use two kinds of equipment at once. */
    combine: boolean;
  };
}

const HUNTED: Readonly<Record<Exclude<Difficulty, 'free'>, Rules>> = {
  /** They want this over quietly. They chase what they see, shout a lot, and mostly lose you. */
  easy: {
    strength: [5, 7, 8],
    interceptors: [1, 2, 3],
    marksmen: [0, 0, 1],
    kestrels: [0, 1, 1],
    foam: [false, false, false],
    reaction: 0.65,
    radio: 3.2,
    predicts: false,
    cutters: 0,
    flankers: 1,
    flushes: false,
    quiet: false,
    patience: 22,
    guns: 1,
    aim: 0.05,
    warnings: 3,
    shootsRunner: 3,
    round: 0.22,
    laser: 2.6,
    found: [4, 7],
    regenDelay: 3.5,
    regenRate: 0.16,
    callout: 8,
    street: 4,
    roof: 3,
    deck: 1,
    bolt: 6,
    fuel: 900,
    secure: 3.6,
    grace: 3,
    struggle: 1.5,
    director: { rest: [24, 40], peak: 24, cadence: [8, 15], ahead: false, merciless: false, combine: false },
  },
  /** A competent service on an ordinary bad day. They talk to each other and get in front of you. */
  normal: {
    strength: [7, 10, 12],
    interceptors: [2, 4, 5],
    marksmen: [0, 1, 2],
    kestrels: [0, 1, 1],
    foam: [false, true, true],
    reaction: 0.4,
    radio: 1.8,
    predicts: true,
    cutters: 1,
    flankers: 2,
    flushes: true,
    quiet: false,
    patience: 38,
    guns: 2,
    aim: 0.034,
    warnings: 2,
    shootsRunner: 5.5,
    round: 0.32,
    laser: 2,
    found: [2, 5],
    regenDelay: 5,
    regenRate: 0.11,
    callout: 4.5,
    street: 8,
    roof: 4,
    deck: 2,
    bolt: 3.8,
    fuel: 780,
    secure: 1.7,
    grace: 1.6,
    struggle: 1.02,
    director: { rest: [22, 34], peak: 32, cadence: [5, 10], ahead: true, merciless: false, combine: true },
  },
  /** People who have done this before. Quiet until they have you, patient when they do not. */
  hard: {
    strength: [8, 12, 14],
    interceptors: [3, 5, 7],
    marksmen: [1, 2, 2],
    kestrels: [1, 1, 2],
    foam: [true, true, true],
    reaction: 0.26,
    radio: 1.1,
    predicts: true,
    cutters: 2,
    flankers: 2,
    flushes: true,
    quiet: true,
    patience: 60,
    guns: 3,
    aim: 0.026,
    warnings: 1,
    shootsRunner: 8,
    round: 0.4,
    laser: 2,
    found: [1, 3],
    regenDelay: 7,
    regenRate: 0.075,
    callout: 3,
    street: 9,
    roof: 4,
    deck: 2,
    bolt: 2.8,
    fuel: 690,
    secure: 1.65,
    grace: 1.55,
    struggle: 0.95,
    director: { rest: [20, 29], peak: 33, cadence: [4, 8], ahead: true, merciless: true, combine: true },
  },
};

const none = [0, 0, 0] as const;
export const RULES: Readonly<Record<Difficulty, Rules>> = { ...HUNTED, free: { ...HUNTED.easy, alone: true, strength: none, interceptors: none, marksmen: none, kestrels: none } };
