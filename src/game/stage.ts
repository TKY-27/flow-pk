import type * as THREE from 'three/webgpu';
import type { AudioEngine } from '../audio';
import type { Actor } from '../character/actor';
import type { Gaivota } from '../props/gaivota';
import type { FlowRenderer } from '../render/renderer';
import type { CollisionWorld } from '../sim/collision';
import type { InputFrame } from '../sim/contract';
import type { Run } from './run';

/** What a sequence can reach while it plays. */
export interface Set {
  /** The run under the picture. Null over the title. */
  readonly run: Run | null;
  /** The city as bodies feel it. There before a run is. */
  readonly world: CollisionWorld;
  readonly camera: THREE.PerspectiveCamera;
  /** Vertical angle of view that play uses, so that a sequence can end on it. */
  readonly playFov: number;
  /** The runner's own body as the camera wears it: its head only casts a shadow. */
  readonly me: Actor;
  /** Exposure through `optics`, `resetHistory()` at a cut, effects. `optics` goes back to the player's settings at the end. */
  readonly flow: FlowRenderer;
  /** The helicopter of the run. The game leaves it alone while `frame` returns 'own'. Null only if its file could not be fetched. */
  readonly heli: Gaivota | null;
  /** Null where the browser gives no sound. */
  readonly audio: AudioEngine | null;
  /** Adds a person to the scene for this sequence. Ids are the files of src/character/assets. */
  actor(id: string): Promise<Actor>;
  /** Any three.js object for this sequence. Taken away when it ends. */
  add(object: THREE.Object3D): void;
  /** Plays a scene of docs/story/lines/00-scenes.txt; its `! events` arrive at `Sequence.cue`. */
  dialogue(scene: string, from?: string): void;
  /** One line by its id, at once, with its subtitles. Returns its length in seconds. */
  say(id: string): number;
  /** Gives the body to a recorded or invented input. Null gives it back to the player. */
  drive(input: (() => InputFrame) | null): void;
  /** Ends the sequence where it stands. */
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
  /** Loads what it needs while the game goes on, so that `start` can begin at once. */
  prepare?(set: Set): Promise<void>;
  /** The simulation runs under it. Read every tick, so it may change on the way. The dialogue runs either way. */
  live: boolean;
  start?(set: Set): void | Promise<void>;
  /**
   * `dt` is the clamped time of the loop. Returns whose picture this is: `false` the runner's eyes, `true` the camera this has
   * set, `'own'` the camera and the runner's body `me` as well, which the game then leaves alone.
   */
  frame?(t: number, dt: number, set: Set): Shown;
  /**
   * The player holds the skip control. Returns the time of the sequence at which it goes on, or null to end it. A sequence
   * without this ends.
   */
  skip?(set: Set): number | null;
  /** An event from the dialogue scene, such as `clicks.runner` or `control`. */
  cue?(name: string, set: Set): void;
  /** Always called, also after a skip: leaves the world as the next part needs it. */
  finish?(set: Set, skipped: boolean): void;
}

export type Shown = boolean | 'own';
export type SceneName = 'intro' | 'turn' | 'extraction' | 'failure';

/**
 * The entry point for the cinema track: put sequences here by name. `src/cinema` registers its own at start and replaces
 * the plain ones of src/game/plain.ts.
 */
export const SEQUENCES: Partial<Record<SceneName, () => Sequence>> = {};

/**
 * A scene over live play. It shows things in the world and never touches the camera, the clock or the controls, and the
 * interface stays as it is. Begun with `Stage.over`.
 */
export interface Overlay {
  seconds: number;
  frame(t: number, dt: number, set: Set): void;
  cue?(name: string, set: Set): void;
  finish(): void;
}
export const OVERLAYS: Partial<Record<SceneName, () => Overlay>> = {};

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

  private readonly ahead = new Map<SceneName, { sequence: Sequence; set: Set; clear: () => void }>();

  /** Loads a sequence that is going to be needed: the extraction when the helicopter comes in to land. */
  prepare(name: SceneName): void {
    const sequence = this.ahead.has(name) ? null : SEQUENCES[name]?.();
    if (!sequence?.prepare) return;
    const made = this.make();
    this.ahead.set(name, { sequence, ...made });
    // A failure shows when it is played: `start` waits for the same promise.
    sequence.prepare(made.set).catch(() => {});
  }

  /** The prepared sequence, or a new one. */
  sequence(name: SceneName): Sequence | undefined {
    return this.ahead.get(name)?.sequence ?? SEQUENCES[name]?.();
  }

  /** Forgets what was prepared for a run that is over. */
  forget(): void {
    this.endOverlay();
    for (const { clear } of this.ahead.values()) clear();
    this.ahead.clear();
  }

  /** Resolves with true when it was skipped. */
  play(sequence: Sequence): Promise<boolean> {
    this.stop(true);
    const [name, early] = [...this.ahead].find(([, a]) => a.sequence === sequence) ?? [];
    if (name) this.ahead.delete(name);
    const { set, clear } = early ?? this.make();
    this.set = set;
    this.clear = clear;
    return new Promise((done) => {
      const playing = { sequence, time: 0, done, ready: false };
      this.playing = playing;
      Promise.resolve(sequence.start?.(set)).then(
        () => (playing.ready = true),
        (error: unknown) => {
          // A scene that cannot be loaded must not keep the game waiting.
          console.error('Sequence failed to start', error);
          if (this.playing === playing) this.stop(true);
        },
      );
    });
  }

  private overlay: { it: Overlay; time: number; set: Set; clear: () => void } | null = null;

  /** Begins a scene over live play, if there is one of that name. */
  over(name: SceneName): void {
    this.endOverlay();
    const it = OVERLAYS[name]?.();
    if (it) this.overlay = { it, time: 0, ...this.make() };
  }

  private endOverlay(): void {
    this.overlay?.it.finish();
    this.overlay?.clear();
    this.overlay = null;
  }

  cue(name: string): void {
    this.overlay?.it.cue?.(name, this.overlay.set);
    if (this.playing && this.set) this.playing.sequence.cue?.(name, this.set);
  }

  /** See `Sequence.frame`. */
  frame(dt: number): Shown {
    const { overlay: o } = this;
    if (o) {
      o.time += dt;
      if (o.time > o.it.seconds) this.endOverlay();
      else o.it.frame(o.time, dt, o.set);
    }
    const p = this.playing;
    if (!p || !this.set || !p.ready) return false;
    p.time += dt;
    if (p.sequence.seconds !== null && p.time >= p.sequence.seconds) {
      this.stop(false);
      return false;
    }
    return p.sequence.frame?.(p.time, dt, this.set) ?? false;
  }

  /** The player does not want to see this. */
  skip(): void {
    const { playing, set } = this;
    const to = playing?.ready && set ? (playing.sequence.skip?.(set) ?? null) : null;
    if (playing && to !== null) playing.time = to;
    else this.stop(true);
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
