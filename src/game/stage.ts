import type * as THREE from 'three/webgpu';
import type { Actor } from '../character/actor';
import type { InputFrame } from '../sim/contract';
import type { Run } from './run';

/** What a sequence can reach while it plays. */
export interface Set {
  /** The run under the picture. Null over the title. */
  readonly run: Run | null;
  readonly camera: THREE.PerspectiveCamera;
  /** Vertical angle of view that play uses, so that a sequence can end on it. */
  readonly playFov: number;
  /** Adds a person to the scene for this sequence. Ids are the files of src/character/assets. */
  actor(id: string): Promise<Actor>;
  /** Any three.js object for this sequence. Taken away when it ends. */
  add(object: THREE.Object3D): void;
  /** Plays a scene of docs/story/lines/00-scenes.txt; its `! events` arrive at `Sequence.cue`. */
  dialogue(scene: string, from?: string): void;
  /** Gives the body to a recorded or invented input. Null gives it back to the player. */
  drive(input: (() => InputFrame) | null): void;
  /** Hides HUD, marker and prompts are the game's business; this ends the sequence where it stands. */
  end(): void;
}

/**
 * One piece of cinema. `frame` is called once per displayed frame with the seconds since the start and moves whatever it
 * likes. A sequence that leaves `camera` out keeps the runner's eyes, which is how the intro ends and play begins
 * without a cut.
 */
export interface Sequence {
  /** Length in seconds, or null if the sequence ends itself. */
  seconds: number | null;
  /** The simulation keeps running under it. */
  live: boolean;
  start?(set: Set): void | Promise<void>;
  /** Return true to use the camera this has set; false keeps the runner's eyes for this frame. */
  frame?(t: number, dt: number, set: Set): boolean;
  /** An event from the dialogue scene, such as `clicks.runner` or `control`. */
  cue?(name: string, set: Set): void;
  /** Always called, also after a skip: leaves the world as the next part needs it. */
  finish?(set: Set, skipped: boolean): void;
}

export type SceneName = 'intro' | 'turn' | 'extraction' | 'failure';

/**
 * The entry point for the cinema track: put sequences here by name. `src/cinema` registers its own at start and replaces
 * the plain ones of src/game/plain.ts.
 */
export const SEQUENCES: Partial<Record<SceneName, () => Sequence>> = {};

/** Seconds over which a hand-over blends from the driven input to the player's. */
export const HANDOVER = 0.4;

/** Runs one sequence at a time. The game owns the camera whenever this returns false from `frame`. */
export class Stage {
  private playing: { sequence: Sequence; time: number; done: (skipped: boolean) => void; ready: boolean } | null = null;
  private set: Set | null = null;

  constructor(private readonly make: () => { set: Set; clear: () => void }) {}
  private clear: () => void = () => {};

  get active(): boolean {
    return this.playing !== null;
  }
  /** False while a sequence holds the simulation still. */
  get live(): boolean {
    return this.playing?.sequence.live ?? true;
  }

  /** Resolves with true when it was skipped. */
  play(sequence: Sequence): Promise<boolean> {
    this.stop(true);
    const { set, clear } = this.make();
    this.set = set;
    this.clear = clear;
    return new Promise((done) => {
      const playing = { sequence, time: 0, done, ready: false };
      this.playing = playing;
      void Promise.resolve(sequence.start?.(set)).then(() => (playing.ready = true));
    });
  }

  cue(name: string): void {
    if (this.playing && this.set) this.playing.sequence.cue?.(name, this.set);
  }

  /** Returns whether the sequence has set the camera for this frame. */
  frame(dt: number): boolean {
    const p = this.playing;
    if (!p || !this.set || !p.ready) return false;
    p.time += dt;
    if (p.sequence.seconds !== null && p.time >= p.sequence.seconds) {
      this.stop(false);
      return false;
    }
    return p.sequence.frame?.(p.time, dt, this.set) ?? false;
  }

  /** Ends what is playing. */
  stop(skipped: boolean): void {
    const { playing, set } = this;
    if (!playing || !set) return;
    this.playing = null;
    playing.sequence.finish?.(set, skipped);
    this.set = null;
    this.clear();
    playing.done(skipped);
  }
}
