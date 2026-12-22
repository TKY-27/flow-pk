import * as THREE from 'three/webgpu';
import { AudioEngine, type AudioSettings, type Aircraft, type Cue, type MixName } from '../audio';
import type { AcousticWorld } from '../audio';
import type { AppScene } from '../core/app';
import type { Contact, Mode, PlayerSnapshot, SimEvent, Verb } from '../sim/contract';
import { CollisionWorld } from '../sim/collision';
import { buildGym } from '../sim/gym';
import { Player } from '../sim/player';
import { CuePlayer } from '../sim/replay';
import { RunnerBot, SKILLS } from '../sim/pursuit/bot';
import type { Difficulty } from '../sim/pursuit/contract';
import { loadWorld } from '../sim/load';
import { loadNav } from '../sim/nav/file';
import type { Course } from '../game/course';
import { Dialogue, type Script } from '../game/dialogue';
import { Run } from '../game/run';
import { Senses } from '../game/senses';
import type { FlowRenderer } from '../render/renderer';
import { districtOf, layoutOf, soundSources, streetLevel } from '../world/places';
import { SURFACE_CLASSES } from '../sim/surfaces';
import type { V3 } from '../sim/vec';

/**
 * Test bed for the audio engine: `?scene=audio`. A scripted runner moves through boxes that stand for each kind of space.
 * Every take can be played live or rendered offline to WAV by pipeline/audio/render_bed.mjs, through the same graph.
 */

// --- A world of boxes --------------------------------------------------------------------------------------------

interface Box {
  lo: V3;
  hi: V3;
  surface: number;
}
const id = (name: (typeof SURFACE_CLASSES)[number]): number => SURFACE_CLASSES.indexOf(name);
const box = (x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, surface: number): Box => ({ lo: { x: x0, y: y0, z: z0 }, hi: { x: x1, y: y1, z: z1 }, surface });

class Boxes implements AcousticWorld {
  constructor(readonly list: Box[]) {}
  raycast(o: V3, d: V3, max: number): { dist: number; point: V3; normal: V3; surface: number } | null {
    let best: { dist: number; point: V3; normal: V3; surface: number } | null = null;
    for (const b of this.list) {
      let near = 0;
      let far = best?.dist ?? max;
      let axis: 'x' | 'y' | 'z' = 'x';
      for (const k of ['x', 'y', 'z'] as const) {
        const inv = 1 / (d[k] || 1e-12);
        const a = (b.lo[k] - o[k]) * inv;
        const c = (b.hi[k] - o[k]) * inv;
        if (Math.min(a, c) > near) {
          near = Math.min(a, c);
          axis = k;
        }
        far = Math.min(far, Math.max(a, c));
      }
      if (near <= 0 || near >= far) continue;
      const normal = { x: 0, y: 0, z: 0 };
      normal[axis] = -Math.sign(d[axis]);
      best = { dist: near, point: { x: o.x + d.x * near, y: o.y + d.y * near, z: o.z + d.z * near }, normal, surface: b.surface };
    }
    return best;
  }
}

/** Zones lie 400 m apart in z. The runner always runs along +x at floor height `y`. */
const ZONES: Record<string, { z: number; y: number; boxes: Box[] }> = {};
function zone(name: string, y: number, build: (z: number) => Box[]): void {
  const z = Object.keys(ZONES).length * 400;
  ZONES[name] = { z, y, boxes: build(z) };
}
const [plaster, concrete, gravel, stone, asphalt] = [id('plaster'), id('concrete'), id('gravel'), id('stone'), id('asphalt')];
zone('roof', 20, (z) => [box(-60, 0, z - 14, 300, 20, z + 14, gravel), box(40, 0, z + 24, 70, 31, z + 40, plaster), box(150, 0, z - 60, 190, 27, z - 34, plaster), box(30, 20, z - 9, 32, 21.6, z - 7, id('sheet_metal'))]);
zone('street', 0, (z) => [box(-90, -1, z - 9, 200, 0, z + 9, asphalt), box(-90, 0, z - 25, 200, 24, z - 9, plaster), box(-90, 0, z + 9, 200, 27, z + 25, plaster)]);
zone('lane', 0, (z) => [box(-60, -1, z - 1.9, 120, 0, z + 1.9, stone), box(-60, 0, z - 12, 120, 15, z - 1.9, plaster), box(-60, 0, z + 1.9, 120, 14, z + 12, plaster)]);
zone('stair', 0, (z) => [box(-3, -1, z - 1.5, 3, 0, z + 1.5, concrete), box(-3, 5, z - 1.5, 3, 5.4, z + 1.5, concrete), box(-3, 0, z - 3, 3, 5, z - 1.5, plaster), box(-3, 0, z + 1.5, 3, 5, z + 3, plaster), box(-4, 0, z - 3, -3, 5, z + 3, plaster), box(3, 0, z - 3, 4, 5, z + 3, plaster)]);
zone('corridor', 0, (z) => [box(-20, -1, z - 1.05, 40, 0, z + 1.05, id('carpet')), box(-20, 2.6, z - 2, 40, 3, z + 2, plaster), box(-20, 0, z - 2, 40, 2.6, z - 1.05, plaster), box(-20, 0, z + 1.05, 40, 2.6, z + 2, plaster), box(-21, 0, z - 2, -20, 3, z + 2, plaster), box(40, 0, z - 2, 41, 3, z + 2, plaster)]);
zone('hall', 0, (z) => [box(-10, -1, z - 14, 38, 0, z + 14, stone), box(-10, 13, z - 14, 38, 13.4, z + 14, id('sheet_metal')), box(-10, 0, z - 15, 38, 13, z - 14, plaster), box(-10, 0, z + 14, 38, 13, z + 15, plaster), box(-11, 0, z - 15, -10, 13, z + 15, plaster), box(38, 0, z - 15, 39, 13, z + 15, plaster)]);
zone('carpark', 0, (z) => [box(-10, -1, z - 17, 52, 0, z + 17, concrete), box(-10, 2.7, z - 17, 52, 3, z + 17, concrete), box(-10, 0, z - 18, 52, 1.1, z - 17, concrete), box(-10, 0, z + 17, 52, 2.7, z + 18, concrete), box(-11, 0, z - 18, -10, 1.1, z + 18, concrete), box(52, 0, z - 18, 53, 2.7, z + 18, concrete), box(10, 0, z + 3, 10.6, 2.7, z + 3.6, concrete), box(25, 0, z - 4, 25.6, 2.7, z - 3.4, concrete)]);
zone('ledge', 34, (z) => [box(-60, 0, z - 0.15, 200, 34, z + 0.15, id('steel')), box(-60, -1, z - 60, 200, 0, z + 60, asphalt)]);
const WORLD = new Boxes(Object.values(ZONES).flatMap((z) => z.boxes));

// --- A scripted runner -------------------------------------------------------------------------------------------

interface Step {
  seconds: number;
  zone?: string;
  surface?: number;
  speed?: number;
  mode?: Mode;
  verb?: Verb;
  exertion?: number;
  timeScale?: number;
  mix?: MixName | null;
  /** View angle sweep relative to running direction, radians over the step. */
  look?: [number, number];
  /** Runs once when the step begins. */
  enter?: (s: Stage) => void;
  /** Runs every frame. `t` is seconds into the step. */
  during?: (s: Stage, t: number) => void;
}

const DISTANCE_START = 2;

class Stage {
  t = 0;
  x = DISTANCE_START;
  zone = 'roof';
  surface = gravel;
  readonly aircraft: Record<string, Aircraft> = {};
  readonly log: unknown[] = [];
  private index = -1;
  private since = 0;
  private phase = 0;
  private lastFoot = -1;
  private height = 0;
  private vy = 0;
  private landing = 0;
  private exertion = 0;
  private speed = 0;
  private yaw = 0;
  private lastLog = -1;

  constructor(
    readonly engine: AudioEngine,
    private readonly steps: Step[],
  ) {
    engine.setWorld(WORLD, {
      machines: [{ kind: 'condenser', at: { x: 31, y: 21, z: -8 } }, { kind: 'extract', at: { x: 60, y: 21, z: 8 }, speed: 0.95 }, { kind: 'transformer', at: { x: 20, y: 1.5, z: ZONES['carpark']!.z + 16 } }],
      thin: [{ at: { x: 45, y: 23, z: 10 }, diameter: 0.048, length: 2.4, count: 5 }, { at: { x: 40, y: 36, z: ZONES['ledge']!.z + 2 }, diameter: 0.012, length: 1.5, count: 3 }],
      poles: [{ x: 75, y: 28, z: -6 }],
      water: [{ x: 60, y: 0, z: 120 }],
      tram: [{ x: 500, y: 6, z: -200 }],
    });
  }

  get ear(): V3 {
    return { x: this.x, y: ZONES[this.zone]!.y + this.height + 1.62, z: ZONES[this.zone]!.z };
  }

  jump(vy = 3.3): void {
    this.vy = vy;
    this.height = 0.01;
    this.emit({ type: 'takeoff', tick: 0, verb: 'jump', point: this.foot(), surface: this.surface, velocity: { x: this.speed, y: vy, z: 0 }, quality: 0.9 });
  }

  emit(e: SimEvent): void {
    this.engine.event(e);
  }

  foot(side = 0): V3 {
    return { x: this.x, y: ZONES[this.zone]!.y + this.height, z: ZONES[this.zone]!.z + side * 0.1 };
  }

  /** Advances the script by `dt` real seconds and feeds the engine. False when the take is over. */
  frame(dt: number): boolean {
    let step = this.steps[this.index];
    this.since += dt;
    this.t += dt;
    while (!step || this.since >= step.seconds) {
      if (step) this.since -= step.seconds;
      step = this.steps[++this.index];
      if (!step) return false;
      if (step.zone && step.zone !== this.zone) {
        this.zone = step.zone;
        this.x = DISTANCE_START;
        this.height = 0;
      }
      if (step.surface !== undefined) this.surface = step.surface;
      if (step.mix !== undefined) this.engine.setMix(step.mix);
      step.enter?.(this);
    }
    const scale = step.timeScale ?? 1;
    const sim = dt * scale;
    this.speed += ((step.speed ?? 0) - this.speed) * Math.min(1, sim * 5);
    // Small zones are walked in a loop.
    this.x += this.speed * sim;
    if (this.zone === 'stair' && this.x > 2.6) this.x = -2.6;
    if (['corridor', 'hall', 'carpark'].includes(this.zone) && this.x > 34) this.x = DISTANCE_START;
    this.exertion += ((step.exertion ?? Math.min(1, this.speed / 8)) - this.exertion) * Math.min(1, sim / 4);
    const [from, to] = step.look ?? [0, 0];
    this.yaw = -Math.PI / 2 + from + ((to - from) * this.since) / step.seconds;

    let mode: Mode = step.mode ?? 'ground';
    if (this.height > 0) {
      mode = 'air';
      this.vy -= 9.81 * sim;
      this.height += this.vy * sim;
      if (this.height <= 0) {
        this.height = 0;
        const impact = -this.vy;
        this.emit({ type: 'landing', tick: 0, result: impact > 7 ? 'rolled' : impact > 4 ? 'absorbed' : 'soft', point: this.foot(), surface: this.surface, impact, drop: impact ** 2 / 19.6, speed: this.speed });
        this.landing = 0.25;
      }
    }
    this.landing -= sim;
    const cadence = this.speed < 0.2 ? 0 : 1.75 + 0.17 * this.speed; // steps per second
    if (mode === 'ground') this.phase += (cadence / 2) * sim;
    const half = Math.floor(this.phase * 2);
    if (mode === 'ground' && half !== this.lastFoot && this.landing <= 0 && cadence > 0) {
      const foot = half % 2 === 0 ? 'left' : 'right';
      this.emit({ type: 'footfall', tick: 0, foot, kind: 'step', point: this.foot(half % 2 ? 1 : -1), normal: { x: 0, y: 1, z: 0 }, surface: this.surface, force: 1.1 + 0.24 * this.speed, speed: this.speed });
    }
    this.lastFoot = half;
    step.during?.(this, this.since);
    this.engine.update({ dt, player: this.snapshot(mode, step.verb ?? 'run'), timeScale: scale });
    if (Math.floor(this.t * 2) !== this.lastLog) {
      this.lastLog = Math.floor(this.t * 2);
      this.log.push({ t: Math.round(this.t * 100) / 100, zone: this.zone, ...this.engine.state() });
    }
    return true;
  }

  private snapshot(mode: Mode, verb: Verb): PlayerSnapshot {
    const { zone, height } = this;
    const base = { x: this.x, y: ZONES[zone]!.y + height, z: ZONES[zone]!.z };
    const within = (this.phase * 2) % 1;
    const duty = 0.62 - 0.035 * this.speed;
    const contact = (active: boolean): Contact => ({ active, point: base, normal: { x: 0, y: 1, z: 0 }, weight: active ? 1 : 0, surface: this.surface, sliding: mode === 'slide', time: 0, eta: -1 });
    const left = Math.floor(this.phase * 2) % 2 === 0;
    const planted = mode === 'ground' && (this.speed < 0.2 || within < duty);
    return {
      tick: 0, mode, verb, phase: this.phase % 1, cadence: this.speed < 0.2 ? 0 : 1.75 + 0.17 * this.speed, verbTime: 0, com: { ...base, y: base.y + 0.95 }, position: base, velocity: { x: this.speed, y: height > 0 ? this.vy : 0, z: 0 },
      force: { x: 0, y: 9.81, z: 0 }, yaw: -Math.PI / 2, viewYaw: this.yaw, viewPitch: 0, torsoPitch: 0, torsoRoll: 0, stature: 1,
      contacts: { leftHand: contact(false), rightHand: contact(false), leftFoot: contact(planted && left), rightFoot: contact(planted && !left) },
      eye: this.ear, head: { position: this.ear, yaw: 0, pitch: 0, roll: 0 }, surface: this.surface, normal: { x: 0, y: 1, z: 0 }, altitude: zone === 'ledge' ? 34 : height,
      supportWidth: zone === 'ledge' ? 0.3 : 1.2, armSpread: 0, sway: 0, condition: 1, exertion: this.exertion, technique: null, offer: null, dead: false,
    };
  }
}

/** The real thing: the movement simulation running the hand-built gym, one situation after another. */
class SimStage {
  readonly log: unknown[] = [];
  readonly events: Record<string, number> = {};
  private readonly gym = buildGym();
  private readonly world = new CollisionWorld();
  private index = -1;
  private t = 0;
  private total = 0;
  private player: Player | null = null;
  private cues: CuePlayer | null = null;

  constructor(readonly engine: AudioEngine) {
    this.world.addChunk('gym', this.gym.mesh, this.gym.rods);
    engine.setWorld(this.world);
    engine.setMix(null);
  }
  /** Longest time spent on one situation, seconds. */
  private static readonly EACH = 2.6;
  static get seconds(): number {
    return buildGym().situations.reduce((sum, s) => sum + Math.min(s.seconds, SimStage.EACH), 0);
  }
  get zone(): string {
    return this.gym.situations[this.index]?.name ?? '';
  }

  frame(dt: number): boolean {
    let s = this.gym.situations[this.index];
    this.t += dt;
    this.total += dt;
    if (!s || !this.player || !this.cues || this.t > Math.min(s.seconds, SimStage.EACH)) {
      s = this.gym.situations[++this.index];
      if (!s) return false;
      this.t = 0;
      this.player = new Player(this.world, { at: s.spawn, ...(s.yaw !== undefined && { yaw: s.yaw }) });
      this.cues = new CuePlayer(s);
    }
    for (let i = 0; i < Math.round(dt * 120); i++) this.player.step(this.cues.frame(this.player.position));
    for (const e of this.player.drain()) {
      this.events[e.type] = (this.events[e.type] ?? 0) + 1;
      this.engine.event(e);
    }
    this.engine.update({ dt, player: this.player.snapshot(), timeScale: 1 });
    // Four entries a second: passing thousands of objects out of the page takes longer than the render.
    if (this.total * 4 >= this.log.length) this.log.push({ t: Math.round(this.total * 100) / 100, zone: s.name, ...this.engine.state() });
    return true;
  }
}

/** What a whole run needs, fetched once per page. */
const loadGame = async () => {
  const read = async (path: string): Promise<ArrayBuffer> => (await fetch(`${import.meta.env.BASE_URL}assets/world/${path}`)).arrayBuffer();
  const [{ world, index }, nav, course, script] = await Promise.all([loadWorld(read), read('nav.bin'), read('course.json'), import('../game/story/lines.json')]);
  const { map } = loadNav(nav);
  return { world, index, map, course: JSON.parse(new TextDecoder().decode(course)) as Course, script: script.default as unknown as Script };
};
let game: ReturnType<typeof loadGame> | null = null;
type Game = Awaited<ReturnType<typeof loadGame>>;

/**
 * A complete run of the game played by a bot, with the game's own simulation, dialogue and event wiring and no picture.
 * Takes are named `bot:seed:difficulty:skill:runner`, for example `bot:3:normal:expert:tomas`.
 */
class RunStage {
  readonly log: unknown[] = [];
  readonly events: Record<string, number> = {};
  /** Runs that have not ended by then are cut, seconds. */
  private static readonly LONGEST = 240;
  readonly zone = 'run';
  private readonly run: Run;
  private readonly bot: RunnerBot;
  private readonly senses: Senses;
  private readonly dialogue: Dialogue;
  private speaking: string | null = null;
  private played: [string, number][] = [];
  private total = 0;

  private static open(g: Game, seed: number, difficulty: Difficulty, skill: keyof typeof SKILLS): { run: Run; bot: RunnerBot } {
    const run = new Run({ world: g.world, map: g.map, course: g.course, seed, difficulty, district: districtOf(g.index), streetY: streetLevel(g.map), layout: layoutOf(g.index) });
    return { run, bot: new RunnerBot(run.hunt, SKILLS[skill], seed) };
  }
  static parse(take: string): [number, Difficulty, keyof typeof SKILLS, boolean] {
    const [, seed = '1', difficulty = 'normal', skill = 'average', runner = 'ines'] = take.split(':');
    return [Number(seed), difficulty as Difficulty, skill as keyof typeof SKILLS, runner === 'tomas' || runner === 'kenji'];
  }
  /** The same seed always plays the same run, so its length can be found by playing it dry first. */
  static seconds(g: Game, take: string): number {
    const [seed, difficulty, skill] = RunStage.parse(take);
    const { run, bot } = RunStage.open(g, seed, difficulty, skill);
    while (!run.outcome && run.seconds < RunStage.LONGEST) {
      const { input, action } = bot.frame();
      run.step(input, action);
      run.drain();
    }
    run.dispose();
    return run.seconds + 5;
  }

  constructor(readonly engine: AudioEngine, g: Game, take: string, voices: ReadonlyMap<string, AudioBuffer>) {
    const [seed, difficulty, skill, man] = RunStage.parse(take);
    ({ run: this.run, bot: this.bot } = RunStage.open(g, seed, difficulty, skill));
    engine.setWorld(g.world, soundSources(g.index));
    engine.runnerBody = man ? 'man' : 'woman';
    this.senses = new Senses(engine, { effects: { spawn: () => undefined } } as unknown as FlowRenderer);
    const play = engine.voices.play.bind(engine.voices);
    engine.voices.play = (clip, o) => {
      if (this.total > 0) this.played.push([clip, Math.round((o?.db ?? 0) * 10) / 10]);
      return play(clip, o);
    };
    this.dialogue = new Dialogue(g.script, {
      speak: ({ line, channel, at }) => {
        const buffer = line.audio ? voices.get(line.audio) : undefined;
        const cut = new AbortController();
        const from = at ?? (channel === 'loudspeaker' ? engine.horns() : null);
        if (buffer) void engine.say(buffer, { treatment: channel === 'loudspeaker' ? 'loudspeaker' : from ? 'world' : 'none', signal: cut.signal, ...(from && { at: from }) });
        this.speaking = `${line.id} ${channel}`;
        this.log.push({ t: this.total, say: line.id, channel, seconds: line.duration });
        return () => cut.abort();
      },
      cue: () => undefined,
    }, { heard: {} }, seed);
  }

  frame(dt: number): boolean {
    this.total += dt;
    for (let i = 0; i < Math.round(dt * 120) && !this.run.outcome; i++) {
      const { input, action } = this.bot.frame();
      this.run.step(input, action);
      for (const e of this.run.drain()) {
        this.events[e.type] = (this.events[e.type] ?? 0) + 1;
        this.senses.event(e, this.run);
        this.dialogue.event(e, this.run);
      }
      this.dialogue.step(1 / 120, this.run);
    }
    const now = { ...this.run.after, hunt: this.run.hunt.snapshot() };
    this.senses.update(this.run, now, dt, 1);
    if (this.total * 4 >= this.log.length) {
      const { player } = now;
      this.log.push({
        t: Math.round(this.total * 100) / 100, zone: player.verb, ...this.engine.state(), line: this.dialogue.state().line, act: now.hunt.act, stress: Math.round(this.run.hunt.director.stress * 100) / 100,
        speed: Math.round(Math.hypot(player.velocity.x, player.velocity.z) * 10) / 10, height: Math.round(player.eye.y), over: Math.round(player.altitude), played: this.played, outcome: this.run.outcome,
      });
      this.played = [];
    }
    return true;
  }
}

// --- Takes -------------------------------------------------------------------------------------------------------

const act = (name: 'act1' | 'act2' | 'act3') => (s: Stage) => s.engine.score.setAct(name);
const cue = (name: Cue): Step[] => [{ seconds: { intro: 63, turn: 31, extraction: 84, menu: 128 }[name], mix: name === 'menu' ? 'menu' : null, enter: (s) => void s.engine.score.play(name) }];
const solo = (s: Stage): void => s.engine.configure({ effects: 0, ambience: 0 });
const quiet = (s: Stage): void => s.engine.configure({ music: 0 });
const every = (period: number, f: (s: Stage) => void) => {
  let last = -1;
  return (s: Stage, t: number): void => {
    const k = Math.floor(t / period);
    if (k !== last) f(s);
    last = k;
  };
};
const hand = (s: Stage, surface: number, kind: 'grab' | 'slap' | 'push', side: 'left' | 'right' = 'left', point = s.foot()): void =>
  s.emit({ type: 'hand', tick: 0, hand: side, kind, point: { ...point, y: point.y + 1 }, normal: { x: -1, y: 0, z: 0 }, surface, force: 1.1 });
const scrape = (surface: number, speed: number) => (s: Stage): void => s.emit({ type: 'scrape', tick: 0, part: 'body', point: s.foot(), surface, speed });

const TAKES: Record<string, Step[]> = {
  /** Every surface at a sprint, two seconds each, on an open roof, with a slide at the end of each. */
  surfaces: [
    { seconds: 0.5, zone: 'roof', mix: null, speed: 6, enter: quiet },
    ...[...new Set(SURFACE_CLASSES)].flatMap((c): Step[] => [
      { seconds: 2.0, surface: id(c), speed: 7 },
      { seconds: 0.6, surface: id(c), speed: 5, mode: 'slide', during: scrape(id(c), 5) },
    ]),
  ],
  /** The same shoes on the same concrete through eight spaces. Only the acoustics change. */
  spaces: [
    { seconds: 0.3, mix: null, enter: quiet },
    ...['roof', 'street', 'lane', 'stair', 'corridor', 'hall', 'carpark'].map((z): Step => ({ seconds: 5, zone: z, surface: concrete, speed: 5.5, during: every(2.4, (s) => hand(s, plaster, 'slap')) })),
  ],
  /** A minute of ordinary running with everything on. Loudness is measured here. */
  run: [
    { seconds: 6, zone: 'roof', surface: gravel, speed: 7, mix: null, enter: act('act1') },
    { seconds: 1.2, speed: 7.5, surface: gravel, enter: (s) => s.jump() },
    { seconds: 8, speed: 7.5, surface: id('membrane') },
    { seconds: 1, speed: 6, surface: id('sheet_metal'), enter: (s) => hand(s, id('sheet_metal'), 'slap', 'left', { x: 31, y: 20.6, z: -7 }) },
    { seconds: 6, speed: 8, surface: id('bitumen') },
    { seconds: 1.8, speed: 8, enter: (s) => s.jump(5.4) },
    { seconds: 8, speed: 7.5, surface: concrete, during: every(3, (s) => s.emit({ type: 'near-miss', tick: 0, point: s.ear, distance: 0.3, speed: 8, side: 1, surface: concrete })) },
    { seconds: 10, zone: 'lane', surface: stone, speed: 7 },
    { seconds: 1, speed: 6, mode: 'slide', during: scrape(stone, 5.5) },
    { seconds: 6, zone: 'corridor', surface: id('carpet'), speed: 6.5 },
    { seconds: 6, zone: 'stair', surface: concrete, speed: 3.5 },
    { seconds: 10, zone: 'roof', surface: gravel, speed: 8 },
  ],
  /** Momentum, then a steel beam 34 m up: the music leaves, breath and heart come forward, then it returns on the bar. */
  exposure: [
    { seconds: 22, zone: 'roof', surface: gravel, speed: 8, mix: null, enter: act('act2') },
    { seconds: 13, zone: 'ledge', surface: id('steel'), speed: 1.1, exertion: 0.8, look: [0, 0.5] },
    { seconds: 14, zone: 'roof', surface: gravel, speed: 8 },
  ],
  combat: [
    { seconds: 2, zone: 'street', surface: asphalt, speed: 6, mix: 'combat', enter: quiet },
    { seconds: 3, speed: 6, during: every(0.9, (s) => { s.engine.city.shot({ x: s.x - 35, y: 1.5, z: s.ear.z + 4 }, s.ear, s.engine.around); s.engine.city.bulletPass({ x: s.x + 1, y: s.ear.y + 0.3, z: s.ear.z + 0.7 }, s.ear); s.engine.city.impact({ x: s.x + 14, y: 2, z: s.ear.z + 8.9 }, plaster, 50, true); }) },
    { seconds: 2, speed: 5, during: every(0.6, (s) => { s.engine.city.shotOwn(s.ear, s.engine.around); s.engine.city.impact({ x: s.x + 9, y: 1.4, z: s.ear.z - 8.9 }, id('steel'), 9); }) },
    { seconds: 3.5, speed: 6, enter: (s) => s.engine.city.glass({ x: s.x + 4, y: 2, z: s.ear.z - 6 }, true) },
    { seconds: 2, enter: (s) => s.engine.city.shot({ x: s.x + 260, y: 20, z: s.ear.z }, s.ear, s.engine.around) },
    { seconds: 2, enter: (s) => s.engine.city.tether({ x: s.x + 2, y: 2.5, z: s.ear.z - 1 }) },
    ...(['splat', 'swell', 'set', 'crumble'] as const).map((k): Step => ({ seconds: 2.2, enter: (s) => s.engine.city.foam({ x: s.x + 3, y: 1, z: s.ear.z + 1 }, k) })),
    { seconds: 2, enter: (s) => { s.engine.city.door({ x: s.x + 2, y: 1, z: s.ear.z + 3 }, false); s.engine.city.radio({ x: s.x - 3, y: 1.4, z: s.ear.z }); s.engine.city.baton({ x: s.x - 1, y: 1.5, z: s.ear.z }, true); } },
  ],
  /** From a thump on the horizon to overhead and away, then a drone circling. */
  aircraft: [
    {
      seconds: 34, zone: 'roof', surface: gravel, mix: null,
      enter: (s) => { quiet(s); s.aircraft['h'] = s.engine.city.addAircraft('helicopter', { x: 1200, y: 90, z: 0 }); },
      during: (s, t) => { const h = s.aircraft['h']!; h.at = { x: s.x + 1200 - 44 * Math.min(t, 27) - 6 * Math.max(0, t - 27), y: 34 + 56 * Math.max(0, 1 - t / 27), z: 6 }; h.load = 0.35 + 0.6 * Math.max(0, Math.min(1, (t - 20) / 6)); },
    },
    { seconds: 4, enter: (s) => s.aircraft['h']!.remove() },
    {
      seconds: 12,
      enter: (s) => { s.aircraft['d'] = s.engine.city.addAircraft('drone', { x: 30, y: 26, z: 0 }); },
      during: (s, t) => { const d = s.aircraft['d']!; const r = 22 - 1.5 * t; d.at = { x: s.x + r * Math.cos(t * 0.9), y: s.ear.y + 5 - 0.3 * t, z: r * Math.sin(t * 0.9) }; d.load = 0.4 + 0.4 * Math.abs(Math.sin(t)); d.spin = 1 + 0.1 * Math.sin(1.7 * t); },
    },
    { seconds: 1, enter: (s) => s.aircraft['d']!.remove() },
  ],
  /** Standing in the wind at two heights, turning the head right round. No steps, no music: is the city alive? */
  wind: [
    { seconds: 9, zone: 'street', surface: asphalt, mix: null, look: [0, 2 * Math.PI], enter: quiet },
    { seconds: 14, zone: 'roof', surface: gravel, look: [0, 2 * Math.PI] },
    { seconds: 14, zone: 'ledge', surface: id('steel'), look: [0, 2 * Math.PI] },
  ],
  slowmo: [
    { seconds: 12, zone: 'roof', surface: gravel, speed: 8, mix: null, enter: act('act2') },
    { seconds: 4, speed: 8, timeScale: 0.3, enter: (s) => s.jump(4) },
    { seconds: 5, speed: 8 },
  ],
  /** Every mix state in turn, with a stand-in for speech at the end to show the ducking. */
  mixes: [
    { seconds: 10, zone: 'roof', surface: gravel, speed: 7, mix: 'play', enter: act('act2') },
    ...(['combat', 'down', 'cinematic', 'paused', 'menu'] as const).map((m): Step => ({ seconds: 4, speed: 7, mix: m })),
    {
      seconds: 7, speed: 7, mix: 'play',
      enter: (s) => {
        const { context } = s.engine;
        const talk = context.createBuffer(1, 3 * context.sampleRate, context.sampleRate);
        const out = talk.getChannelData(0);
        for (let i = 0; i < out.length; i++) {
          const t = i / context.sampleRate;
          out[i] = 0.25 * Math.max(0, Math.sin(2 * Math.PI * 2.1 * t)) * [1, 2, 3, 4, 5, 6, 8, 10].reduce((sum, k) => sum + Math.sin(2 * Math.PI * 118 * k * t) / k, 0);
        }
        void s.engine.say(talk, { treatment: 'earpiece' });
      },
    },
  ],
  intro: [{ ...cue('intro')[0]!, enter: (s) => { solo(s); void s.engine.score.play('intro'); } }],
  turn: [{ ...cue('turn')[0]!, enter: (s) => { solo(s); void s.engine.score.play('turn'); } }],
  extraction: [{ ...cue('extraction')[0]!, enter: (s) => { solo(s); void s.engine.score.play('extraction'); } }],
  menu: [{ ...cue('menu')[0]!, enter: (s) => { solo(s); void s.engine.score.play('menu'); } }],
  act1: [{ seconds: 95, zone: 'roof', speed: 6.8, mix: null, enter: (s) => { solo(s); act('act1')(s); } }],
  act2: [{ seconds: 90, zone: 'roof', speed: 8, mix: null, enter: (s) => { solo(s); act('act2')(s); } }],
  act3: [{ seconds: 82, zone: 'roof', speed: 8.5, mix: null, enter: (s) => { solo(s); act('act3')(s); } }],
};

/** Renders a take faster than real time. Returns interleaved 16-bit PCM and the engine's own log. */
async function render(take: string, settings: Partial<AudioSettings> = {}): Promise<{ pcm: Int16Array; log: unknown[]; loadMs: number; renderMs: number; seconds: number }> {
  const steps = TAKES[take];
  const bot = take.startsWith('bot:');
  if (!steps && !bot && take !== 'sim') throw new Error(`Unknown take "${take}". Available: ${Object.keys(TAKES).join(', ')}`);
  const rate = 48000;
  const world = bot ? await (game ??= loadGame()) : null;
  const seconds = (steps ? steps.reduce((sum, s) => sum + s.seconds, 0) : world ? RunStage.seconds(world, take) : SimStage.seconds) + 0.5;
  const context = new OfflineAudioContext(2, Math.ceil(seconds * rate), rate);
  const t0 = performance.now();
  const engine = await AudioEngine.create({ context, settings });
  await engine.complete;
  const voices = new Map<string, AudioBuffer>();
  if (world) {
    // Decoding while the render stands still would make lines late by however long the machine took.
    const paths = [...new Set(world.script.lines.flatMap((l) => (l.audio ? [l.audio] : [])))];
    await Promise.all(paths.map(async (path) => voices.set(path, await context.decodeAudioData(await (await fetch(path)).arrayBuffer()))));
  }
  const stage = steps ? new Stage(engine, steps) : world ? new RunStage(engine, world, take, voices) : new SimStage(engine);
  const frame = 1 / 60;
  // An exception in a suspended frame would leave the render waiting for ever, so it has to win the race.
  let fail: (error: unknown) => void = () => undefined;
  const broken = new Promise<never>((_, reject) => {
    fail = reject;
  });
  const next = (k: number): void => {
    if (k * frame >= seconds - 0.05) return;
    context
      .suspend(k * frame)
      .then(() => {
        if (stage.frame(frame)) next(k + 1);
        return context.resume();
      })
      .catch(fail);
  };
  next(1);
  const t1 = performance.now();
  const buffer = await Promise.race([context.startRendering(), broken]);
  const [l, r] = [buffer.getChannelData(0), buffer.getChannelData(1)];
  const pcm = new Int16Array(l.length * 2);
  for (let i = 0; i < l.length; i++) {
    pcm[2 * i] = Math.max(-1, Math.min(1, l[i]!)) * 32767;
    pcm[2 * i + 1] = Math.max(-1, Math.min(1, r[i]!)) * 32767;
  }
  if (!(stage instanceof Stage)) console.info('simulation events', JSON.stringify(stage.events));
  return { pcm, log: stage.log, loadMs: t1 - t0, renderMs: performance.now() - t1, seconds };
}

declare global {
  interface Window {
    __audio?: { takes: string[]; render: typeof render };
    __audioContext?: BaseAudioContext;
  }
}

let stage: Stage | null = null;
let live: AudioEngine | null = null;

const scene: AppScene = {
  async init(app) {
    app.scene.background = new THREE.Color(0x5b8fc7);
    app.scene.add(new THREE.HemisphereLight(0xcfe2ff, 0x8a8578, 3));
    const material = new THREE.MeshStandardNodeMaterial({ color: 0xc8c8c4, roughness: 0.9 });
    for (const b of WORLD.list) {
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(b.hi.x - b.lo.x, b.hi.y - b.lo.y, b.hi.z - b.lo.z), material);
      mesh.position.set((b.lo.x + b.hi.x) / 2, (b.lo.y + b.hi.y) / 2, (b.lo.z + b.hi.z) / 2);
      app.scene.add(mesh);
    }
    app.camera.position.set(2, 21.6, 0);
    window.__audio = { takes: Object.keys(TAKES), render };

    const panel = document.createElement('div');
    panel.style.cssText = 'position:fixed;left:16px;top:16px;font:13px/1.5 system-ui;color:#fff;max-width:420px;text-shadow:0 1px 2px #000';
    for (const name of Object.keys(TAKES)) {
      const button = document.createElement('button');
      button.textContent = name;
      button.style.margin = '0 4px 4px 0';
      button.onclick = async () => {
        stage = null;
        if (live?.context instanceof AudioContext) await live.context.close();
        live = await AudioEngine.create();
        window.__audioContext = live.context;
        await live.resume();
        await live.complete;
        stage = new Stage(live, TAKES[name]!);
      };
      panel.append(button);
    }
    const readout = document.createElement('pre');
    readout.id = 'audio-state';
    panel.append(readout);
    app.root.append(panel);
  },
  frame(dt) {
    if (stage && dt > 0 && !stage.frame(Math.min(dt, 0.05))) stage = null;
    const text = document.getElementById('audio-state');
    if (text) text.textContent = stage ? JSON.stringify({ zone: stage.zone, ...stage.engine.state() }, null, 1) : 'Pick a take.';
  },
  views: () => [{ name: 'roof', pos: [2, 21.6, 0], yaw: -Math.PI / 2, pitch: 0 }],
  state: () => (live && stage ? live.state() : { takes: Object.keys(TAKES) }),
};

export default scene;
