/**
 * The game around a run: loading, title, start, pause, death, extraction, score, restart. It owns every system, feeds
 * them from the run and answers the interface. The run itself (run.ts) knows nothing of any of this.
 */
import * as THREE from 'three/webgpu';
import { AudioEngine, CHIME } from '../audio';
import { Actor } from '../character/actor';
import { CastLoader } from '../character/assets/cast';
import type { App, View } from '../core/app';
import { fetchAsset } from '../core/fetch';
import { FlowRenderer } from '../render/renderer';
import { DT, type InputFrame, NO_INPUT } from '../sim/contract';
import { loadNav } from '../sim/nav/file';
import type { NavMap } from '../sim/nav/graph';
import type { CollisionWorld } from '../sim/collision';
import type { WorldIndex } from '../sim/load';
import { Player } from '../sim/player';
import { type ActionFrame, NO_ACTION } from '../sim/pursuit/contract';
import { grasped } from '../sim/pursuit/grasp';
import { RULES } from '../sim/pursuit/rules';
import { dist, distH, dot, lenH, norm, sub, v3, type V3, yawOf } from '../sim/vec';
import { DIFFICULTIES, type Difficulty, type DifficultyFacts, type LoadStage, type Projected, type PursuerView, type RunnerInfo, type UiCommand, type UiFrame, type UiHost } from '../ui/contract';
import { explain } from '../ui/boot';
import { MARKER } from '../ui/hud';
import { FlowUi } from '../ui/index';
import { prefersReducedMotion, RANGES, type Settings } from '../ui/settings';
import { loadCollision } from '../world/collision';
import { districtOf, layoutOf, soundSources, streetLevel } from '../world/places';
import { inView, Streamer } from '../world/stream';
import { Controls } from './controls';
import type { Course } from './course';
import { Chase } from './view/chase';
import { Guide } from './view/guide';
import { bestTape, courseKey, keepTape, Recorder } from './ghost';
import { Dialogue, type Memory, type Script, type Spoken } from './dialogue';
import { audioOf, headOf, type Level, opticsOf, pickQuality, qualityOf, shakeOf, verticalFov } from './options';
import './plain';
import { Run } from './run';
import { Senses } from './senses';
import { HANDOVER, type SceneName, type Set as StageSet, Stage } from './stage';
import { Tutorial } from './tutorial';
import { People } from './view/people';
import { Ghost } from './view/ghost';
import { Props } from './view/props';

// The cinema track registers its sequences here as soon as it exists, over the plain ones.
import.meta.glob('../cinema/index.ts', { eager: true });

type State = 'loading' | 'title' | 'run' | 'paused' | 'over';

const RUNNERS: readonly RunnerInfo[] = [
  { id: 'ines', name: 'Inês', body: 'woman' }, { id: 'noor', name: 'Noor', body: 'woman' }, { id: 'tomas', name: 'Tomás', body: 'man' }, { id: 'kenji', name: 'Kenji', body: 'man' },
];
/** Read from the rules, so the screen cannot promise something else. */
const facts = (d: Difficulty): DifficultyFacts => {
  const r = RULES[d];
  return { pursuers: r.strength[2], sight: r.laser, hits: Math.ceil(1 / r.round) - 1, hold: r.fuel };
};
/** Seconds for which a pursuer stays on the map after the runner last saw or heard them. */
const REMEMBERED = 4;
/** Degrees by which the picture from behind is narrower: the camera already stands further back. */
const NARROWER = 16;
const MEMORY = 'flowpk.memory';
const DATA = '/assets/world';
/** Notices of the Directorate that open with its two tones. */
const CHIMED: readonly string[] = ['intro.01', 'failure.01'];

/** Plays the run instead of a person. `src/sim/pursuit/bot.ts` fits. */
export interface Pilot {
  frame(): { input: InputFrame; action: ActionFrame };
}

export interface GameOptions {
  /** Folder with world.json, meshes and light. Collision, navigation and course always come from `DATA`. */
  world: string;
  /** Seeds the next runs instead of chance. */
  seed: number | null;
  /** Bots and captures: no pointer lock, no pause when the window loses focus. */
  automatic: boolean;
  pilot: ((run: Run) => Pilot) | null;
}

export class Game implements UiHost {
  readonly runners = RUNNERS;
  readonly difficulties = Object.fromEntries(DIFFICULTIES.map((d) => [d, facts(d)])) as Record<Difficulty, DifficultyFacts>;
  readonly ui: FlowUi;
  flow!: FlowRenderer;
  audio: AudioEngine | null = null;
  run: Run | null = null;
  people!: People;
  state: State = 'loading';
  /** Milliseconds from the command to the first frame that takes input, for the last start or restart. */
  restarted = 0;
  /** Milliseconds since navigation, by stage. */
  readonly timing: Record<string, number> = {};

  private world!: CollisionWorld;
  private map!: NavMap;
  private index!: WorldIndex;
  private course!: Course;
  private script!: Script;
  private district!: (p: V3) => string | null;
  private street!: (p: V3) => number;
  private readonly controls: Controls;
  private props!: Props;
  private senses!: Senses;
  private streamer!: Streamer;
  private cast!: CastLoader;
  private dialogue: Dialogue | null = null;
  private tutorial!: Tutorial;
  private readonly memory: Memory & { learned: string[]; seen: Record<string, number>; intro: boolean };
  private pilot: Pilot | null = null;
  private readonly stage: Stage;
  private driven: (() => InputFrame) | null = null;
  private released = Infinity;
  private lead: { yaw: number; time: number } | null = null;
  /** The last input a sequence gave, for the blend into the player's. */
  private handed: InputFrame = NO_INPUT;
  private last: InputFrame = { ...NO_INPUT };
  private scripted: Partial<InputFrame> & Partial<ActionFrame> | null = null;
  private failed = false;
  private readonly known = new Map<number, number>();
  private readonly frameData: UiFrame = { dt: 0, runTime: null, player: { pos: v3(), yaw: 0, condition: 1 }, objective: null, pursuers: [], rounds: null };
  private recorder: Recorder | null = null;
  private ghost: Ghost | null = null;
  private guide: Guide | null = null;
  private readonly chase = new Chase();
  private clock = 0;
  private wall = 0;
  private dt = 0;
  private pose: { actor: Actor; player: Player; id: string } | null = null;
  private wanted: string | null = null;
  private shake = { yaw: 0, pitch: 0, vy: 0, vp: 0 };
  private auto: Level = 'high';
  private readonly off = new AbortController();
  private began = 0;

  constructor(readonly app: App, readonly options: GameOptions) {
    this.memory = { heard: {}, learned: [], seen: {}, intro: false, ...readMemory() };
    // The interface listens first: the input layer marks every key it takes as handled, pause and restart included.
    this.ui = new FlowUi(this, document.body);
    this.controls = new Controls(app.renderer.domElement);
    this.stage = new Stage(() => this.dress());
    const { signal } = this.off;
    if (!options.automatic) {
      addEventListener('blur', () => this.interrupted(), { signal });
      document.addEventListener('visibilitychange', () => document.hidden && this.interrupted(), { signal });
      document.addEventListener('pointerlockchange', () => !this.controls.devices.locked && this.locked && this.interrupted(), { signal });
      document.addEventListener('pointerlockchange', () => (this.locked = this.controls.devices.locked), { signal });
    }
    // Sound may start with the first touch of anything.
    for (const type of ['pointerdown', 'keydown'] as const) addEventListener(type, () => void this.audio?.resume(), { signal });
  }
  private locked = false;

  // Loading ------------------------------------------------------------------------------------------------------------

  async load(): Promise<void> {
    const { app, options, ui } = this;
    const mark = (name: string): void => void (this.timing[name] = Math.round(performance.now()));
    const progress = (stage: LoadStage) => (done: number, total: number): void => ui.event({ type: 'loading', stage, done: done / total });
    const device = (app.renderer.backend as unknown as { device: GPUDevice }).device;
    void device.lost.then((why) => why.reason !== 'destroyed' && ui.event({ type: 'failed', reason: 'device-lost', detail: why.message }));
    this.auto = pickQuality(device.adapterInfo, app.width * app.height * app.pixelRatio ** 2);

    const get = async (path: string): Promise<ArrayBuffer> => (await fetchAsset(`${DATA}/${path}`)).arrayBuffer();
    const json = async <T>(path: string): Promise<T> => JSON.parse(new TextDecoder().decode(await get(path))) as T;
    const scripts = import.meta.glob<{ default: Script }>(['./story/lines.json', './lines-draft.json']);
    let playable = (): void => {};
    const later = new Promise<void>((r) => (playable = r));
    const sound = AudioEngine.create({ after: later }).catch((error: unknown) => {
      console.warn('No sound', error);
      return null;
    });

    this.flow = await FlowRenderer.create(app, qualityOf(ui.settings, this.auto), true);
    mark('renderer');
    this.course = await json<Course>('course.json');
    // Four megabytes and seconds of work for other threads, while this one waits for the picture.
    const ground = loadCollision(DATA);
    ground.catch(() => {}); // told below, where it is waited for
    this.streamer = new Streamer((message) => console.warn(message));
    const { spawn } = this.course;
    // Light further off than 250 m, or behind the first view, arrives when the run can begin.
    await this.flow.loadWorld(options.world, progress('city'), 0, this.streamer.first([spawn], this.titleView()), {
      eyes: [[spawn.x, spawn.y, spawn.z], this.titleView().pos], seen: (box) => inView(box, this.titleView()), rest: later,
    });
    ui.event({ type: 'loading', stage: 'light', done: 1 });
    mark('city');
    this.audio = await sound;
    this.senses = new Senses(this.audio, this.flow);
    this.apply(ui.settings);
    ui.event({ type: 'loading', stage: 'people', done: 1 });
    ui.event({ type: 'loading', stage: 'sound', done: 1 });
    mark('title');
    this.toTitle();
    ui.event({ type: 'ready' });

    const failed = (error: unknown): void => {
      console.error(error);
      ui.event({ type: 'failed', reason: explain(error) });
    };
    // The title stands. Whoever presses Run now waits for this behind the wall.
    this.ready = (async () => {
      this.cast = new CastLoader(app.renderer);
      // The runner's files come while the ground is built; `wear` finds them in the cache of the browser.
      this.cast.load(this.memoryRunner()).catch(() => {});
      const [loaded, nav, script] = await Promise.all([ground, get('nav.bin'), (scripts['./story/lines.json'] ?? scripts['./lines-draft.json'])!()]);
      this.world = loaded.world;
      this.index = loaded.index;
      this.map = loadNav(nav).map;
      this.script = script.default;
      // The chime belongs to the line for everybody who counts its seconds: subtitles, lips, the films.
      for (const line of this.script.lines) {
        if (!CHIMED.includes(line.id)) continue;
        line.duration += CHIME;
        for (const c of line.cues) for (const k of [0, 1] as const) c[k] += CHIME;
      }
      this.district = districtOf(this.index);
      this.street = streetLevel(this.map);
      this.audio?.setWorld(this.world, soundSources(this.index));
      this.standing = new Player(this.world, { at: this.course.spawn }).snapshot();
      mark('collision');
      this.people = new People(this.cast, this.world);
      await this.people.wear(this.memoryRunner());
      this.props = new Props();
      await this.streamer.coarse;
      playable();
      this.streamer.go();
      // Pursuers need a while to arrive on foot; a person at the keys does not wait for their files.
      const others = this.people.load().then(() => mark('people'));
      const things = this.props.load(this.flow).then(() => mark('props'));
      if (options.automatic) await Promise.all([others, things]);
      this.people.group.visible = this.props.group.visible = false;
      this.flow.dynamic.add(this.people.group, this.props.group);
      mark('ready');
      if (!options.automatic) this.stage.prepare('intro');
      // One after the other, in the order in which a run needs them.
      Promise.all([things, others]).catch(failed)
        .then(() => this.flow.finishTextures()).then(() => mark('textures'), (error: unknown) => console.warn('The small textures stay.', error));
    })();
    this.ready.catch(failed);
  }
  private ready!: Promise<void>;

  private memoryRunner(): string {
    const stored = this.ui.memory.runner;
    return RUNNERS.some((r) => r.id === stored) ? stored : RUNNERS[0]!.id;
  }

  // The interface ------------------------------------------------------------------------------------------------------

  send(c: UiCommand): void {
    switch (c.type) {
      case 'start':
        void this.start(c.difficulty, c.runner);
        break;
      case 'restart': {
        const o = this.run?.options;
        void this.start(o?.difficulty ?? 'normal', o?.runner ?? this.memoryRunner(), true);
        break;
      }
      case 'pause':
        this.pause();
        break;
      case 'resume':
        this.resume();
        break;
      case 'quit-to-title':
        this.toTitle();
        break;
      case 'skip':
        this.stage.skip();
        break;
      case 'settings':
        this.apply(c.settings);
        break;
      case 'show-runner':
        void this.showRunner(c.runner);
        break;
      case 'sound':
        this.audio?.voices.play('ptt', { bus: 'ui', db: c.cue === 'move' ? -22 : -15, floor: 700, cutoff: c.cue === 'back' ? 2600 : 7000, send: 0 });
        break;
    }
  }

  private apply(s: Settings): void {
    const { flow, audio } = this;
    this.controls.apply(s);
    if (!flow) return;
    flow.setQuality(qualityOf(s, this.auto));
    flow.optics = opticsOf(s);
    this.app.camera.fov = verticalFov(s.fov, flow.optics.distortion);
    audio?.configure(audioOf(s));
    if (this.run) this.run.player.headProfile = headOf(s);
    if (this.tutorial) this.tutorial.enabled = s.prompts;
    if (s.view !== this.view && this.run) {
      // Whoever finds the key needs no word about it.
      this.tutorial.known.add('view');
      this.ui.event({ type: 'prompt-done', id: 'view', success: true });
    }
    this.view = s.view;
  }

  private view: Settings['view'] = 'first';

  project(p: V3, out: Projected): void {
    const { camera, width, height } = this.app;
    local.set(p.x, p.y, p.z).applyMatrix4(camera.matrixWorldInverse);
    out.behind = local.z > -0.05;
    if (out.behind) return;
    // The lens of src/render/wgsl/temporal.wgsl, inverted: tan = q c / (1 − k |q|²).
    const k = this.flow.optics.distortion;
    const centre = Math.tan((camera.fov * Math.PI) / 360) * (1 - k);
    const x = local.x / -local.z / centre;
    const y = local.y / -local.z / centre;
    const r = Math.hypot(x, y);
    const s = k > 0 && r > 1e-6 ? (Math.sqrt(1 + 4 * k * r * r) - 1) / (2 * k * r * r) : 1;
    out.x = width / 2 + (x * s * height) / 2;
    out.y = height / 2 - (y * s * height) / 2;
  }

  // States -------------------------------------------------------------------------------------------------------------

  private toTitle(): void {
    this.end();
    this.state = 'title';
    this.controls.active = false;
    this.release();
    if (this.props) this.people.group.visible = this.props.group.visible = false;
    this.app.loop.timeScale = 1;
    this.flow.resetHistory();
    this.audio?.setMix('menu');
    void this.audio?.complete.then(() => {
      if (this.state === 'title') void this.audio?.score.play('menu');
    });
  }

  /** Puts everything back to the first tick of a new run. */
  private async start(difficulty: Difficulty, runner: string, again = false): Promise<void> {
    await this.ready;
    this.began = performance.now();
    const { ui } = this;
    this.end();
    if (this.pose) this.unpose();
    if (this.audio) this.audio.runnerBody = RUNNERS.find((r) => r.id === runner)?.body ?? 'woman';
    if (runner !== this.people.me.character.id) await this.people.wear(runner);
    // The film is for whoever has not seen it.
    const intro = !again && !this.memory.intro && !this.options.automatic && difficulty !== 'free' ? this.stage.sequence('intro') : undefined;
    const { restart } = this.course;
    const course = intro || !restart ? this.course : { ...this.course, spawn: restart.at, yaw: restart.yaw };
    const seed = this.options.seed ?? Math.floor(Math.random() * 2 ** 31);
    const { settings } = ui;
    this.run = new Run({
      world: this.world, map: this.map, course, seed, difficulty, runner, assistance: settings.assistance, head: headOf(settings), district: this.district, streetY: this.street, layout: layoutOf(this.index),
    });
    this.guide = new Guide(this.world);
    this.flow.dynamic.add(this.guide.mesh);
    this.guide.update(this.run, 1, MARKER[settings.marker]);
    // Whoever starts on the roof starts with the way in front of them.
    const ahead = intro ? null : this.guide.heading;
    const yaw = ahead ? yawOf(ahead) : course.yaw;
    this.recorder = this.options.automatic ? null : new Recorder();
    void this.haunt(this.run);
    // The story is about being hunted. Without the hunt the city is quiet.
    this.dialogue = difficulty === 'free' ? null : new Dialogue(this.script, { speak: (s) => this.speak(s), cue: (name) => this.cue(name) }, this.memory, seed);
    this.tutorial = new Tutorial(new Set(this.memory.learned as never[]), settings.prompts, this.memory.seen);
    this.pilot = this.options.pilot?.(this.run) ?? null;
    this.controls.face(yaw);
    this.last = { ...NO_INPUT, yaw };
    this.people.group.visible = this.props.group.visible = true;
    this.shake = { yaw: 0, pitch: 0, vy: 0, vp: 0 };
    this.flow.resetHistory();
    this.state = 'run';
    this.app.loop.timeScale = 1;
    this.audio?.setMix(null);
    if (!again && !this.options.automatic) void this.capture();
    this.controls.active = !this.options.automatic;
    if (intro) {
      ui.event({ type: 'cinematic', playing: true });
      const skipped = await this.stage.play(intro);
      ui.event({ type: 'cinematic', playing: false });
      if (skipped) this.dialogue?.stop();
      this.memory.intro = true;
      const way = this.guide?.heading;
      if (way) this.lead = { yaw: yawOf(way), time: 1.2 };
    }
    if (this.run) ui.event({ type: 'run-started' });
  }

  /** Brings the best run on this course along, if the player wants to race it. */
  private async haunt(run: Run): Promise<void> {
    if (!this.ui.settings.ghost) return;
    const tape = await bestTape(run.options.difficulty, courseKey(this.course));
    if (!tape || this.run !== run) return;
    const ghost = await Ghost.create(tape, this.cast, this.world);
    if (this.run !== run) return;
    this.ghost = ghost;
    this.flow.dynamic.add(ghost.group);
  }

  /** Takes the last run apart. */
  private end(): void {
    this.stage.stop(true);
    this.dialogue?.stop();
    this.dialogue = null;
    this.captions = [];
    if (!this.run) return;
    this.stage.forget();
    this.ghost?.dispose();
    this.ghost = null;
    this.guide?.dispose();
    this.guide = null;
    this.recorder = null;
    this.run.dispose();
    this.run = null;
    this.pilot = null;
    this.driven = null;
    this.lead = null;
    this.known.clear();
    this.people.reset();
    this.props.reset();
    this.senses.reset();
    this.remember();
  }

  private pause(): void {
    if (this.state !== 'run') return;
    this.state = 'paused';
    this.app.loop.timeScale = 0;
    this.controls.active = false;
    this.release();
    this.audio?.setMix('paused');
    this.ui.event({ type: 'paused' });
  }

  private resume(): void {
    if (this.state !== 'paused') return;
    this.state = 'run';
    this.controls.active = !this.options.automatic;
    this.audio?.setMix(null);
    if (!this.options.automatic) void this.capture();
  }

  /** The window or the pointer went away. Nobody can play without them. */
  private interrupted(): void {
    if (this.state === 'run' && !this.run?.outcome) this.pause();
  }

  /** Browsers refuse the pointer for a second after Escape has given it back, so ask until it is given. */
  private async capture(): Promise<void> {
    for (let i = 0; i < 8 && this.state === 'run' && !this.controls.devices.locked && this.ui && !navigatorHasPad(); i++) {
      try {
        await this.controls.devices.capture();
      } catch {
        await new Promise((r) => setTimeout(r, 250));
      }
    }
  }
  private release(): void {
    this.locked = false;
    if (document.pointerLockElement) document.exitPointerLock();
  }

  private over(): void {
    const { run, ui } = this;
    if (!run || this.state !== 'run') return;
    this.state = 'over';
    const result = run.result();
    this.remember();
    if (result.outcome === 'extracted' && this.recorder) void keepTape(result.difficulty, this.recorder.tape(courseKey(this.course), result.runner, result.time));
    const show = (): void => {
      if (this.run !== run) return;
      this.controls.active = false;
      this.release();
      ui.event({ type: 'run-ended', result });
      if (result.outcome === 'extracted') this.audio?.setMix('menu');
    };
    const name: SceneName | null = result.outcome === 'extracted' ? 'extraction' : this.failed ? null : 'failure';
    const scene = name && !this.options.automatic && this.dialogue ? this.stage.sequence(name) : undefined;
    if (result.outcome !== 'extracted') this.failed = true;
    if (!scene) return show();
    ui.event({ type: 'cinematic', playing: true, failed: result.outcome !== 'extracted' });
    void this.stage.play(scene).then(() => {
      ui.event({ type: 'cinematic', playing: false });
      show();
    });
  }

  private remember(): void {
    this.memory.learned = this.tutorial ? [...this.tutorial.known] : this.memory.learned;
    if (this.options.automatic) return;
    try {
      localStorage.setItem(MEMORY, JSON.stringify(this.memory));
    } catch {
      // Private windows forget. The game does not need it.
    }
  }

  // Cinema -------------------------------------------------------------------------------------------------------------

  private dress(): { set: StageSet; clear: () => void } {
    this.handed = NO_INPUT;
    const extras = new THREE.Group();
    this.flow.dynamic.add(extras);
    const { app } = this;
    // A film may be prepared before there is a run, and before the runner is chosen.
    const game = this;
    const set: StageSet = {
      get run() { return game.run; },
      get me() { return game.people.me; },
      get heli() { return game.props.craft; },
      world: this.world,
      camera: app.camera,
      playFov: verticalFov(this.ui.settings.fov, this.flow.optics.distortion),
      flow: this.flow,
      audio: this.audio,
      say: (id) => this.dialogue?.say(id) ?? 0,
      actor: async (id) => {
        const actor = await Actor.create(this.cast, id, this.world);
        extras.add(actor.group);
        return actor;
      },
      add: (o) => void extras.add(o),
      dialogue: (scene, from) => this.dialogue?.play(scene, from),
      drive: (input) => {
        this.driven = input;
        if (!input) this.released = 0;
      },
      end: () => this.stage.stop(false),
    };
    return {
      set,
      clear: () => {
        extras.removeFromParent();
        app.camera.fov = set.playFov;
        this.flow.optics = opticsOf(this.ui.settings);
      },
    };
  }

  /** Plays one spoken line and its subtitles. */
  private speak({ line, speaker, channel, at, unit }: Spoken): () => void {
    const { ui, audio } = this;
    const caption = { time: 0, next: 0, line, speaker, channel };
    this.captions.push(caption);
    if (unit !== null) this.people.speak(unit, line);
    if (channel === 'radio') this.props.receive(line.duration);
    const cut = new AbortController();
    if (line.audio && audio) {
      // Radio is recorded with its radio. Loudspeakers and people are recorded dry and get their place here.
      const from = at ?? (channel === 'loudspeaker' ? audio.horns() : null);
      void audio.say(line.audio, { treatment: channel === 'loudspeaker' ? 'loudspeaker' : from ? 'world' : 'none', chime: CHIMED.includes(line.id), signal: cut.signal, ...(from && { at: from }) });
    }
    return () => {
      cut.abort();
      this.captions = this.captions.filter((c) => c !== caption);
      if (unit !== null) this.people.hush(unit);
      ui.event({ type: 'subtitle-stop' });
    };
  }

  private captions: { time: number; next: number; line: Spoken['line']; speaker: Spoken['speaker']; channel: Spoken['channel'] }[] = [];
  /** Subtitles follow the voice's own timing on the clock of the picture. */
  private caption(dt: number): void {
    for (const c of this.captions) {
      c.time += dt;
      for (let cue = c.line.cues[c.next]; cue && c.time >= cue[0]; cue = c.line.cues[++c.next]) {
        const text = Object.fromEntries(Object.entries(c.line.text).map(([lang, cues]) => [lang, cues[c.next]])) as never;
        this.ui.event({ type: 'subtitle', speaker: c.speaker, channel: c.channel, text, seconds: cue[1] - cue[0] });
      }
    }
    this.captions = this.captions.filter((c) => c.next < c.line.cues.length);
  }

  private cue(name: string): void {
    if (name === 'clicks.runner') {
      this.audio?.clicks('runner');
      this.props.transmit();
    }
    else if (name === 'clicks.handler') this.audio?.clicks('handler');
    else if (name === 'handler.carrier_drops') this.audio?.carrier(false);
    else if (name === 'door.stairwell' && this.run) this.audio?.city.door({ ...this.run.player.position, y: this.run.player.position.y - 5 }, true);
    this.stage.cue(name);
  }

  private async showRunner(id: string | null): Promise<void> {
    this.wanted = id;
    await this.ready;
    if (this.wanted !== id) return;
    if (!id) return this.unpose();
    if (this.pose?.id === id) return;
    const actor = await Actor.create(this.cast, id, this.world, { seed: 5 });
    if (this.wanted !== id) return; // chosen another one meanwhile
    this.unpose();
    this.wanted = id;
    const { spawn, yaw } = this.course;
    this.pose = { id, actor, player: new Player(this.world, { at: spawn, yaw: yaw + 2.5 }) };
    this.flow.dynamic.add(actor.group);
    this.flow.resetHistory();
  }
  private unpose(): void {
    this.pose?.actor.group.removeFromParent();
    this.pose = null;
    this.flow.resetHistory();
  }

  // Time ---------------------------------------------------------------------------------------------------------------

  /** Input of tests and of agents that play from pictures. Fields that are left out keep their value. */
  script_(input: Partial<InputFrame> & Partial<ActionFrame>): void {
    this.scripted = { ...this.scripted, ...input };
  }

  private read(): { input: InputFrame; action: ActionFrame } {
    const { run } = this;
    if (this.pilot && !this.driven) return this.pilot.frame();
    if (this.scripted) {
      const { attack = false, ...input } = this.scripted;
      const wish = { ...this.last, ...input };
      // Hands on the runner pull the view of a scripted player round as they do with anybody's.
      return { input: { ...wish, ...(run && grasped(run.hunt, run.hunt.view)) }, action: { attack } };
    }
    const own = this.controls.frame(DT);
    if (this.driven) {
      const given = (this.handed = this.driven());
      // Whoever moves early has control at once.
      if (Math.hypot(own.input.moveX, own.input.moveY) < 0.3 && !own.input.jump) {
        this.controls.face(given.yaw, given.pitch);
        return { input: given, action: NO_ACTION };
      }
      this.stage.stop(false);
    }
    const pulled = grasped(run!.hunt, own.input, prefersReducedMotion(this.ui.settings) ? 3 : 7);
    if (pulled) {
      this.controls.face(pulled.yaw, pulled.pitch);
      Object.assign(own.input, pulled);
    }
    // The film ends with a look over the city. The way may lead elsewhere, so the head turns to it once.
    if (this.lead) {
      const left = Math.atan2(Math.sin(this.lead.yaw - own.input.yaw), Math.cos(this.lead.yaw - own.input.yaw));
      own.input.yaw += left * Math.min(1, DT * 5);
      this.controls.face(own.input.yaw, own.input.pitch);
      this.lead.time -= DT;
      if (this.lead.time < 0 || Math.abs(left) < 0.05) this.lead = null;
    }
    if (this.released < HANDOVER) {
      this.released += DT;
      const w = Math.min(1, this.released / HANDOVER);
      own.input.moveX = this.handed.moveX * (1 - w) + own.input.moveX * w;
      own.input.moveY = this.handed.moveY * (1 - w) + own.input.moveY * w;
      own.input.sprint ||= this.handed.sprint;
    }
    return own;
  }

  fixed(): void {
    const { run, dialogue } = this;
    if (this.pose && this.state === 'title') this.pose.player.step({ ...NO_INPUT, yaw: this.course.yaw + 2.5 });
    if (!run || (this.state !== 'run' && this.state !== 'over')) return;
    if (!this.stage.live) return void dialogue?.step(DT, run);
    if (this.began) {
      this.restarted = performance.now() - this.began;
      this.began = 0;
    }
    const { input, action } = this.read();
    this.last = input;
    run.step(input, action);
    const events = run.drain();
    if (this.state === 'run') this.recorder?.add(run.after.player);
    for (const e of events) {
      this.senses.event(e, run);
      this.people.event(e);
      this.props.event(e, (id) => this.people.muzzle(id), this.people.me.group);
      dialogue?.event(e, run);
      if (e.type === 'setback') {
        this.last = { ...NO_INPUT, yaw: e.yaw };
        this.controls.face(e.yaw);
        this.flow.resetHistory();
        this.ui.event({ type: 'setback' });
      }
      if (e.type === 'hurt') this.ui.event({ type: 'hurt', from: e.cause === 'fall' ? null : e.from, amount: e.amount });
      if (e.type === 'hurt' || (e.type === 'landing' && e.impact > 5)) this.jolt(e.type === 'hurt' ? 0.4 + e.amount * 2 : e.impact / 14);
      if (e.type === 'story' && e.beat === 'turn' && dialogue) {
        void this.audio?.score.play('turn', true);
        if (!this.options.automatic) this.stage.over('turn');
      }
    }
    dialogue?.step(DT, run);
    if (!this.options.automatic && dialogue) {
      // Films need a few seconds to load.
      if (run.hunt.helicopter.state === 'landing') this.stage.prepare('extraction');
      if (!this.failed && run.seconds > 15) this.stage.prepare('failure');
    }
    if (this.state === 'run' && !this.stage.active) for (const p of this.tutorial.step(run, input, events)) this.ui.event(p);
    if (run.outcome) this.over();
  }

  private jolt(strength: number): void {
    const s = strength * shakeOf(this.ui.settings);
    this.shake.vp -= 0.55 * s;
    this.shake.vy += (Math.random() - 0.5) * 0.7 * s;
  }

  frame(dt: number, alpha: number): void {
    const now = performance.now();
    const scale = this.app.loop.timeScale;
    // Real time: the interface and the sound do not slow down with the world.
    const real = scale > 0 ? dt / scale : Math.min(0.1, (now - this.wall) / 1000);
    this.wall = now;
    this.dt = dt;
    this.clock += dt;
    if (!this.flow || this.state === 'loading') return;
    this.flow.time = this.clock;
    this.controls.devices.poll();
    const { camera } = this.app;
    const { run } = this;
    if (!run) {
      this.title(dt);
      this.finish(real, null);
      return;
    }
    const snapshot = run.snapshot();
    const staged = this.state === 'paused' ? false : this.stage.frame(real);
    this.people.update(run, snapshot, alpha, dt, camera.position, staged === 'own');
    if (!staged) this.eyes(run, real);
    if (this.state !== 'paused') this.caption(real);
    this.ghost?.update(run.seconds, camera.position, dt);
    if (this.guide) {
      this.guide.mesh.visible = !this.stage.active && this.state === 'run';
      this.guide.update(run, dt, MARKER[this.ui.settings.marker]);
    }
    this.props.radioInHand = this.stage.active;
    this.props.update(snapshot.hunt, staged === 'own' ? null : snapshot.helicopter, dt, camera, this.people.me);
    camera.updateMatrixWorld();
    this.app.loop.timeScale = this.state === 'paused' ? 0 : snapshot.hunt.timeScale * (this.state === 'run' ? this.tutorial.timeScale : 1);
    this.tutorial.real(real);
    if (this.state !== 'paused') this.senses.update(run, snapshot, real, Math.max(0.05, this.app.loop.timeScale), staged ? { position: camera.position, yaw: camera.rotation.y, pitch: camera.rotation.x } : undefined);
    this.finish(real, run);
  }

  /** The runner's eyes, or the camera behind them, with the shocks of the body on top. */
  private eyes(run: Run, dt: number): void {
    const { camera } = this.app;
    const { people: { me }, ui: { settings }, chase, stage } = this;
    me.camera(camera);
    const behind = settings.view === 'third' && !stage.active;
    const cut = stage.active || prefersReducedMotion(settings);
    if (cut && chase.out !== +behind) this.flow.resetHistory();
    if (me.shown) me.headless = !chase.update(camera, me.shown, this.world, dt, behind, cut);
    me.motion.carried = behind || stage.active ? 0 : 1;
    const { distortion } = this.flow.optics;
    camera.fov = verticalFov(settings.fov + (Math.max(RANGES.fov.min, settings.fov - NARROWER) - settings.fov) * chase.out, distortion);
    const s = this.shake;
    for (const [pos, vel] of [['yaw', 'vy'], ['pitch', 'vp']] as const) {
      s[vel] += (-s[pos] * 260 - s[vel] * 22) * Math.min(dt, 0.033);
      s[pos] += s[vel] * Math.min(dt, 0.033);
    }
    const { kick } = run.hunt.gun;
    const much = shakeOf(this.ui.settings);
    camera.rotation.y += s.yaw + kick.yaw * much;
    camera.rotation.x += s.pitch + kick.pitch * much;
    // The neck has an end. The mouse does not run ahead of it.
    if (!this.options.automatic && !this.stage.active && !behind) {
      const ahead = this.controls.devices.state.yaw - (this.people.me.lookYaw || 0);
      const back = ahead - 2 * Math.PI * Math.round(ahead / (2 * Math.PI));
      if (Math.abs(back) > 0.05 && run.after.player.mode !== 'ground' && run.after.player.mode !== 'air' && !this.last.glance) this.controls.devices.state.yaw -= back * 0.2;
    }
  }

  /** The city by itself: a long slow look from a roof, or the runner who is being chosen. */
  private title(dt: number): void {
    const { camera } = this.app;
    if (this.pose) {
      const { actor, player } = this.pose;
      const s = player.snapshot();
      actor.bystander(s, dt, camera.position);
      // Three quarters from the front, standing in the right half of the picture.
      const a = s.yaw - 0.5;
      const right = v3(Math.cos(a + Math.PI), 0, -Math.sin(a + Math.PI));
      const f = v3(-Math.sin(a), 0, -Math.cos(a));
      camera.position.set(s.com.x + f.x * 2.9 - right.x * 0.95, s.com.y + 0.3, s.com.z + f.z * 2.9 - right.z * 0.95);
      camera.rotation.set(-0.06, a + Math.PI, 0, 'YXZ');
    } else {
      const { pos, yaw: look, pitch } = this.titleView();
      camera.position.set(...pos);
      camera.rotation.set(pitch, look, 0, 'YXZ');
    }
    camera.updateMatrixWorld();
    if (this.standing) this.audio?.update({ dt, player: this.standing, timeScale: 1, camera: { position: camera.position, yaw: camera.rotation.y, pitch: camera.rotation.x } });
  }
  private standing: ReturnType<Player['snapshot']> | null = null;
  private titleView(): View {
    const { spawn, yaw } = this.course;
    const drift = Math.sin(this.clock * 0.02);
    return { pos: [spawn.x - 6 + drift * 1.5, spawn.y + 5.2, spawn.z + 7 + drift], yaw: yaw + 0.28 + drift * 0.05, pitch: -0.1 };
  }

  private finish(real: number, run: Run | null): void {
    const f = this.frameData;
    f.dt = real;
    f.runTime = run && !this.stage.active ? run.seconds : null;
    if (run) {
      const { hunt } = run;
      const p = run.after.player;
      f.player = { pos: p.position, yaw: p.viewYaw, condition: hunt.runnerHealth.value };
      f.objective = { id: hunt.goal.site as 'hospital', pos: hunt.goal.position };
      f.rounds = hunt.gun.held ? hunt.gun.rounds : null;
      f.pursuers = this.noticed(run);
      if (hunt.gun.held) this.controls.assist(this.nearTarget(run), this.ui.settings.aimAssist);
      else this.controls.assist(0, 'off');
    }
    this.ui.frame(f);
  }

  /** Only people the runner has seen, heard or felt lately. */
  private noticed(run: Run): PursuerView[] {
    const { hunt } = run;
    const eye = hunt.player.eye;
    const f = v3(-Math.sin(this.last.yaw), 0, -Math.cos(this.last.yaw));
    const list = [...hunt.units.filter((u) => u.present && !u.out).map((u) => ({ id: u.id, kind: u.kind as PursuerView['kind'], at: u.com, feet: 0.98, sees: u.sees })), ...hunt.kestrels.filter((k) => k.flying).map((k) => ({ id: k.id, kind: 'kestrel' as const, at: k.position, feet: 0, sees: k.sees }))];
    // Six looks a second are enough for a map.
    if (hunt.tick - this.looked > 20) {
      this.looked = hunt.tick;
      for (const u of list) {
        const d = dist(u.at, eye);
        const inView = d < 120 && dot(norm(sub(u.at, eye)), f) > 0.35 && hunt.world.clear(eye, u.at);
        if (inView || d < (u.kind === 'kestrel' ? 45 : 11)) this.known.set(u.id, hunt.seconds);
      }
    }
    return list.filter((u) => hunt.seconds - (this.known.get(u.id) ?? -1e9) < REMEMBERED).map((u) => ({ id: u.id, kind: u.kind, pos: { x: u.at.x, y: u.at.y - u.feet, z: u.at.z }, sees: u.sees }));
  }
  private looked = 0;

  /** 0..1: how near the middle of the view is to somebody who could be shot. */
  private nearTarget(run: Run): number {
    const { hunt } = run;
    const { yaw, pitch } = this.last;
    const f = v3(-Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch));
    let near = 0;
    for (const u of hunt.units) if (u.able && distH(u.com, hunt.player.eye) < 45) near = Math.max(near, 1 - Math.acos(Math.min(1, dot(norm(sub(u.com, hunt.player.eye)), f))) / 0.09);
    return Math.max(0, near);
  }

  render(): void {
    if (!this.flow || this.state === 'loading') return;
    if (this.streamer.update(this.app.camera.position, 1 / 60, this.flow.lodScale)) this.flow.refreshShadows();
    this.flow.render(this.app.camera, this.dt);
  }

  /** What tests, bots and overlays want to know. */
  report(): Record<string, unknown> {
    const { run } = this;
    return {
      state: this.state, timing: this.timing, restarted: this.restarted, screen: document.querySelector<HTMLElement>('.ui')?.dataset.screen ?? null, auto: this.auto, scale: this.flow?.scale, course: this.course,
      ...(run && {
        seconds: run.seconds, tick: run.hunt.tick, outcome: run.outcome, seed: run.options.seed, difficulty: run.options.difficulty, act: run.hunt.act, alarm: run.hunt.net.alarm, health: run.hunt.runnerHealth.value,
        position: run.player.position, yaw: this.last.yaw, speed: lenH(run.player.velocity), verb: run.after.player.verb, mode: run.after.player.mode, offer: run.after.player.offer, altitude: run.after.player.altitude,
        goal: run.hunt.goal, toGoal: distH(run.player.position, run.hunt.goal.position), helicopter: { ...run.hunt.helicopter, at: run.helicopter.position }, gun: run.hunt.gun.snapshot(),
        units: run.hunt.units.filter((u) => u.present).map((u) => ({ id: u.id, kind: u.kind, intent: u.intent, sees: u.sees, distance: Math.round(dist(u.com, run.player.position)) })),
        dialogue: this.dialogue?.state(), result: run.outcome ? run.result() : null,
      }),
      audio: this.audio?.state(),
      stream: this.streamer?.state(),
    };
  }

  dispose(): void {
    this.end();
    this.off.abort();
    this.controls.dispose();
    this.streamer.dispose();
    this.ui.dispose();
  }
}

const local = new THREE.Vector3();
const navigatorHasPad = (): boolean => navigator.getGamepads().some((p) => p?.connected && p.buttons.some((b) => b.pressed));

function readMemory(): Partial<Memory & { learned: string[]; seen: Record<string, number>; intro: boolean }> {
  try {
    const v: unknown = JSON.parse(localStorage.getItem(MEMORY) ?? '{}');
    const { heard, learned, seen, intro } = (typeof v === 'object' && v !== null ? v : {}) as Record<string, unknown>;
    return {
      heard: typeof heard === 'object' && heard !== null ? (heard as Record<string, number>) : {},
      learned: Array.isArray(learned) ? learned.filter((x) => typeof x === 'string') : [],
      seen: typeof seen === 'object' && seen !== null ? Object.fromEntries(Object.entries(seen).filter(([, n]) => Number.isInteger(n))) : {},
      intro: intro === true,
    };
  } catch {
    return {};
  }
}
