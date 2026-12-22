import type { CollisionWorld } from './collision';
import { DT, NO_INPUT, type InputFrame } from './contract';
import type { Cue, Situation } from './gym';
import { Player, type PlayerOptions } from './player';
import { distH, type V3 } from './vec';

/** A run as inputs: the ticks at which the input changed. Replaying it on the same world gives the same run. */
export interface Recording {
  options: PlayerOptions;
  ticks: number;
  frames: { tick: number; input: InputFrame }[];
}

const same = (a: InputFrame, b: InputFrame): boolean =>
  a.moveX === b.moveX && a.moveY === b.moveY && a.yaw === b.yaw && a.pitch === b.pitch && a.jump === b.jump && a.crouch === b.crouch && a.sprint === b.sprint && a.glance === b.glance;

export class Recorder {
  readonly recording: Recording;
  constructor(options: PlayerOptions) {
    this.recording = { options, ticks: 0, frames: [] };
  }
  /** Call once per tick, before stepping the player with the same input. */
  add(input: InputFrame): void {
    const { recording } = this;
    recording.ticks++;
    const last = recording.frames[recording.frames.length - 1];
    if (!last || !same(last.input, input)) recording.frames.push({ tick: recording.ticks, input: { ...input } });
  }
}

/** Feeds a recording back, one input per tick. Null once it is over. */
export class Playback {
  private tick = 0;
  private next = 0;
  private input: InputFrame = NO_INPUT;
  constructor(private readonly recording: Recording) {}
  frame(): InputFrame | null {
    this.tick++;
    if (this.tick > this.recording.ticks) return null;
    while (this.next < this.recording.frames.length && this.recording.frames[this.next]!.tick <= this.tick) {
      this.input = this.recording.frames[this.next++]!.input;
    }
    return this.input;
  }
}

export function replay(world: CollisionWorld, recording: Recording, each?: (p: Player) => void): Player {
  const player = new Player(world, recording.options);
  const playback = new Playback(recording);
  for (let input = playback.frame(); input; input = playback.frame()) {
    player.step(input);
    each?.(player);
  }
  return player;
}

/** Plays the cues of a gym situation: changes of input tied to distance covered or time. */
export class CuePlayer {
  private input: InputFrame;
  private t = 0;
  private readonly rest: Cue[];
  constructor(private readonly situation: Situation) {
    this.input = { ...NO_INPUT, yaw: situation.yaw ?? 0 };
    this.rest = [...situation.cues];
  }
  frame(position: V3): InputFrame {
    this.t += DT;
    const gone = distH(position, this.situation.spawn);
    while (this.rest[0] && gone >= (this.rest[0].at ?? 0) && this.t >= (this.rest[0].t ?? 0)) {
      this.input = { ...this.input, ...(this.rest.shift() as Cue).input };
    }
    return this.input;
  }
}
