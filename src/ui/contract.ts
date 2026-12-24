import type { V3 } from '../sim/vec';
import type { Settings } from './settings';

/**
 * The boundary between the game and its interface. The interface reads one `UiFrame` per displayed frame and a stream of
 * `UiEvent`s, and answers only with `UiCommand`s. It never touches the simulation, the renderer or the mixer.
 * `src/game` implements `UiHost`; `src/scenes/ui.ts` implements it with invented data.
 */

export const LANGS = ['en', 'ja', 'zh-Hans', 'zh-Hant'] as const;
export type Lang = (typeof LANGS)[number];

/** `free` is the city without anybody after you. */
export const DIFFICULTIES = ['easy', 'normal', 'hard', 'free'] as const;
export type Difficulty = (typeof DIFFICULTIES)[number];

export type SiteId = 'hospital' | 'pilots';
export type PursuerKind = 'warden' | 'interceptor' | 'marksman' | 'kestrel';
export type Speaker = 'handler' | 'pilot' | 'controller' | 'dispatcher' | 'warden' | 'interceptor' | 'marksman' | 'kestrel' | 'loudspeaker';
/** How the voice reaches the runner. Radio lines carry a mark in the subtitles; spatial ones do not. */
export type Channel = 'radio' | 'near' | 'loudspeaker';

export interface PursuerView {
  /** Stable while the pursuer exists. */
  id: number;
  kind: PursuerKind;
  /** Feet, or the hull of a drone. */
  pos: V3;
  /** Has the runner in sight now. */
  sees: boolean;
}

/** State that is true for one displayed frame. The game may reuse the object. */
export interface UiFrame {
  /** Seconds since the previous frame, unscaled by slow motion. */
  dt: number;
  /** Seconds of the current run, or null before control is handed over. */
  runTime: number | null;
  player: {
    /** Level of the soles, interpolated: `PlayerSnapshot.position`. */
    pos: V3;
    /** View direction, radians, as in `View`. */
    yaw: number;
    /** 0..1, `PlayerSnapshot.condition`. */
    condition: number;
  };
  /** Where the helicopter will touch down. Null hides the marker. */
  objective: { id: SiteId; pos: V3 } | null;
  /** Only those the runner has a fair way of knowing about: seen, heard, or called out. */
  pursuers: readonly PursuerView[];
  /** Null when unarmed. */
  rounds: number | null;
}

export interface Projected {
  /** CSS pixels from the top left. Meaningless when `behind`. */
  x: number;
  y: number;
  behind: boolean;
}

export type LoadStage = 'city' | 'light' | 'people' | 'sound';
export const LOAD_STAGES: readonly LoadStage[] = ['city', 'light', 'people', 'sound'];

/** Every tutorial prompt. Text and keys come from the string tables, so the game names the situation and nothing else. */
export type PromptId =
  | 'move' | 'look' | 'jump' | 'vault' | 'climb' | 'wallRun' | 'slide' | 'roll' | 'drop' | 'swing' | 'overRail' | 'swingIn'
  | 'strike' | 'fire' | 'follow' | 'view' | 'lightBreak';

export interface RouteSample {
  pos: V3;
  /** Seconds of the run. */
  t: number;
}

/** Something worth a mark on the drawing of a run. */
export interface RouteMark {
  kind: 'fall' | 'gap' | 'seen' | 'lost' | 'hit' | 'turn' | 'end';
  t: number;
  /** Metres dropped or jumped, for `fall` and `gap`. */
  value?: number;
}

export type Outcome = 'extracted' | 'caught' | 'fell' | 'late';

export interface RunResult {
  outcome: Outcome;
  difficulty: Difficulty;
  runner: string;
  /** Seconds. */
  time: number;
  /** 0..100: share of the run spent above running pace without a break. */
  flow: number;
  /** Points for variety and technique. */
  style: number;
  /** 0..100: share of the run nobody had the runner in sight. Says nothing in a free run and is not shown there. */
  evasion: number;
  /** 0..100: condition lost in total. */
  damage: number;
  /** About one sample per second is plenty. */
  route: RouteSample[];
  marks: RouteMark[];
  /** Movement assistance used, because it belongs next to a time. */
  assistance: Settings['assistance'];
}

export type UiEvent =
  | { type: 'loading'; stage: LoadStage; /** 0..1 within the stage. */ done: number }
  /** The world can be shown. The boot screen gives way to the title. */
  | { type: 'ready' }
  | { type: 'failed'; reason: 'webgpu' | 'device-lost' | 'network' | 'unknown'; detail?: string }
  /** Control is with the player: from the first frame of play, and again after a restart. */
  | { type: 'run-started' }
  | { type: 'run-ended'; result: RunResult }
  /** A cinematic began or ended. While one runs, holding the skip control sends `skip`. */
  | { type: 'cinematic'; playing: boolean; /** The film of a failed run: one press starts the next. */ failed?: boolean }
  /** One subtitle. `seconds` is how long the voice needs; the interface may hold it longer to be read. */
  | { type: 'subtitle'; speaker: Speaker; channel: Channel; text: Record<Lang, string>; seconds: number }
  /** Cuts the subtitle of an interrupted line. */
  | { type: 'subtitle-stop' }
  | { type: 'prompt'; id: PromptId }
  /** The player did it, or the moment has passed. */
  | { type: 'prompt-done'; id: PromptId; success: boolean }
  /** The runner was hurt. `from` is the direction the harm came from, for the edge mark. */
  /** Back on the last safe roof after a fall: the wall wipes across the cut. */
  | { type: 'setback' }
  | { type: 'hurt'; from: V3 | null; amount: number }
  | { type: 'paused' };

export type UiCommand =
  | { type: 'start'; difficulty: Difficulty; runner: string }
  /** Instant: the city is loaded, so this only resets the run. Expected to answer with `run-started` within 0.4 s. */
  | { type: 'restart' }
  | { type: 'pause' }
  | { type: 'resume' }
  | { type: 'quit-to-title' }
  | { type: 'skip' }
  | { type: 'settings'; settings: Settings }
  /** Frame this runner for the live view on the right of the sheet; null returns the camera to the city. */
  | { type: 'show-runner'; runner: string | null }
  /** For the interface bus of the mixer. */
  | { type: 'sound'; cue: 'move' | 'choose' | 'back' | 'change' };

export interface RunnerInfo {
  id: string;
  /** A name is the same in every language. */
  name: string;
  body: 'woman' | 'man';
}

/** What a difficulty really changes. The interface prints these numbers, so its explanation cannot drift from the game. */
export interface DifficultyFacts {
  /** Most pursuers after the runner at once. */
  pursuers: number;
  /** Seconds in a marksman's sight before a shot. */
  sight: number;
  /** Pistol rounds in the body that a rested runner survives. */
  hits: number;
  /** Seconds the helicopter holds out over the water, from the turn on. */
  hold: number;
}

export interface UiHost {
  send(command: UiCommand): void;
  /** Through the real lens, distortion included, so the marker sits on the roof it names. */
  project(point: V3, out: Projected): void;
  readonly runners: readonly RunnerInfo[];
  readonly difficulties: Readonly<Record<Difficulty, DifficultyFacts>>;
}

export interface Ui {
  frame(frame: UiFrame): void;
  event(event: UiEvent): void;
  /** The interface has the pointer and the keys. The game must not steer while this is true. */
  readonly modal: boolean;
  readonly settings: Settings;
  dispose(): void;
}
