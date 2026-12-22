import type { PlayerSnapshot, SimEvent } from '../sim/contract';
import type { V3 } from '../sim/vec';
import { fetchAsset } from '../core/fetch';
import { Rng } from '../core/rng';
import { airCutoff, SPACES, SPEED_OF_SOUND, Surroundings, trace, type AcousticWorld } from './acoustics';
import { Bank } from './bank';
import { City, type CitySources } from './city';
import { DEFAULT_SETTINGS, Mixer, perBlock, type AudioSettings, type MixName } from './mixer';
import { Runner } from './runner';
import { Score, type ScoreDrive } from './score';
import { Voices, type Voice } from './voices';
import workletUrl from './worklet.ts?worker&url';

export type { AcousticWorld } from './acoustics';
export type { Aircraft, CitySources, Prop } from './city';
export type { AudioSettings, MixName } from './mixer';
export { DEFAULT_SETTINGS } from './mixer';
export type { Act, Cue } from './score';

/** Seconds by which the two-tone chime holds back the line after it. */
export const CHIME = 1.45;

export interface AudioOptions {
  /** An OfflineAudioContext renders the same graph faster than real time. Default: a live context. */
  context?: BaseAudioContext;
  base?: string;
  settings?: Partial<AudioSettings>;
  /** Files that only play needs are fetched after this, so that they do not hold up a first picture. */
  after?: Promise<unknown>;
  /** The same for the score, the city and the weapons. */
  last?: Promise<unknown>;
}

/** Everything audio needs once per displayed frame. */
export interface AudioFrame {
  /** Real seconds since the last frame, not scaled by slow motion. */
  dt: number;
  player: PlayerSnapshot;
  /** Simulation time scale, 1 is real time. */
  timeScale: number;
  /** The camera, when it is not at the player's eyes (cinematics). */
  camera?: { position: V3; yaw: number; pitch: number };
}

export type Treatment = 'earpiece' | 'radio' | 'world' | 'loudspeaker' | 'none';
export interface LineOptions {
  treatment: Treatment;
  /** Mouth position for `world`, the handset for a `radio` in the world, or every horn that carries a `loudspeaker` line. */
  at?: V3 | V3[];
  /** Opens the line with the Directorate's two-tone chime. */
  chime?: boolean;
  db?: number;
  /** Cuts the line short. */
  signal?: AbortSignal;
}

const clamp = (x: number): number => Math.max(0, Math.min(1, x));

/**
 * The audio engine. Create it once, call `resume()` from the first user gesture, `event()` for every simulation event and
 * `update()` every frame. See docs/audio.md for how each specialist uses it.
 */
export class AudioEngine {
  readonly mixer: Mixer;
  readonly voices: Voices;
  readonly city: City;
  readonly score: Score;
  readonly around = new Surroundings();
  /** Wind over the roofs in m/s, world space. South-westerly, as the sun and the sea ask for. */
  wind: V3 = { x: 4.2, y: 0, z: -3.0 };
  /** Overrides the automatic choice between `play` and `exposed`; null gives it back. */
  private forced: MixName | null = 'silent';
  private readonly runner: Runner;
  private world: AcousticWorld | null = null;
  private ear: V3 = { x: 0, y: 0, z: 0 };
  private momentum = 0;
  private exposure = 0;
  private speaking = 0;
  private channel: Voice | null = null;
  private settings: AudioSettings;
  /** Main-thread cost of `update`, milliseconds, smoothed. */
  cost = 0;

  private constructor(
    readonly context: BaseAudioContext,
    private readonly bank: Bank,
    private readonly base: string,
    settings: AudioSettings,
  ) {
    this.settings = settings;
    this.mixer = new Mixer(context, settings);
    this.voices = new Voices(this.mixer, bank);
    this.city = new City(this.mixer, this.voices);
    this.runner = new Runner(this.mixer, this.voices);
    this.score = new Score(this.mixer, bank);
    const { listener: l } = context;
    if (l.positionX) perBlock(l.positionX, l.positionY, l.positionZ, l.forwardX, l.forwardY, l.forwardZ, l.upX, l.upY, l.upZ);
  }

  /** Resolves when the body and the room can sound, with `after` when only the room can. The rest follows in `body` and `complete`. */
  static async create(options: AudioOptions = {}): Promise<AudioEngine> {
    const context = options.context ?? new AudioContext({ latencyHint: 0.012, sampleRate: 48000 });
    const base = options.base ?? `${import.meta.env.BASE_URL}assets/audio/`;
    await context.audioWorklet.addModule(workletUrl);
    const bank = await Bank.open(context, base);
    const engine = new AudioEngine(context, bank, base, { ...DEFAULT_SETTINGS, ...options.settings });
    engine.body = Promise.resolve(options.after).then(() => bank.load('foley'));
    await Promise.all([bank.load('ir'), options.after ? null : engine.body]);
    engine.mixer.addSpaces(bank);
    engine.complete = Promise.all([engine.body, options.last]).then(() => Promise.all([bank.load('world'), bank.load('beds'), bank.load('score').then(() => engine.score.load(base))])).then(() => undefined);
    return engine;
  }

  /** Resolves when the runner can be heard. */
  body: Promise<void> = Promise.resolve();
  /** Resolves when every file is in memory. */
  complete: Promise<void> = Promise.resolve();

  /** Browsers start audio only after a gesture. Safe to call often. */
  async resume(): Promise<void> {
    if (this.context instanceof AudioContext && this.context.state !== 'running') await this.context.resume();
  }

  setWorld(world: AcousticWorld | null, sources: CitySources = {}): void {
    this.world = world;
    this.voices.world = world;
    this.city.world = world;
    this.city.setSources(sources);
  }

  configure(settings: Partial<AudioSettings>): void {
    this.settings = { ...this.settings, ...settings };
    this.mixer.apply(this.settings);
  }

  /** `null` lets the engine choose between `play` and `exposed`. */
  setMix(name: MixName | null): void {
    this.forced = name;
    if (name) this.mixer.setState(name);
  }

  /** Who runs. Null keeps breath and drops effort sounds. */
  set runnerBody(body: 'woman' | 'man' | null) {
    this.runner.body = body;
  }

  /** The runner lost `amount` of a life. */
  hurt(amount: number): void {
    this.runner.hurt(amount);
  }

  event(e: SimEvent): void {
    this.runner.event(e, this.world);
  }

  update({ dt, player: p, timeScale, camera }: AudioFrame): void {
    const t0 = performance.now();
    const eye = camera ?? { position: p.eye, yaw: p.viewYaw + p.head.yaw, pitch: p.viewPitch + p.head.pitch };
    const jumped = Math.hypot(eye.position.x - this.ear.x, eye.position.y - this.ear.y, eye.position.z - this.ear.z) > 8;
    this.ear = eye.position;
    this.voices.ear = this.ear;
    this.listen(eye.position, eye.yaw, eye.pitch);
    // After a cut or a respawn, look around completely and switch at once.
    if (this.world) this.around.sense(this.world, this.ear, dt, jumped ? 64 : 12, jumped ? 0 : 0.22);
    this.mixer.setSurroundings(this.around, eye.yaw);
    this.mixer.setTimeScale(timeScale);
    this.voices.setTimeScale(timeScale);

    const drive = this.read(p, dt * timeScale);
    if (!this.forced) this.mixer.setState(this.exposure > 0.62 ? 'exposed' : 'play');
    this.runner.update(p, dt, timeScale, this.wind, this.around);
    this.city.update(this.ear, dt, this.wind, this.around);
    this.voices.update();
    this.score.update(dt, timeScale, drive);
    this.speaking = Math.max(0, this.speaking - dt);
    this.mixer.duck(dt, this.speaking > 0 ? 1 : 0);
    this.cost += 0.05 * (performance.now() - t0 - this.cost);
  }

  /**
   * Plays a spoken line. Music and effects make room for it by themselves. Resolves when it has ended.
   * Lines should arrive dry, mono, at −20 LUFS; the treatment is applied here so that it can follow the situation.
   */
  async say(source: AudioBuffer | string, { treatment, at, db = 0, chime = false, signal }: LineOptions): Promise<void> {
    const { context, mixer } = this;
    const buffer = typeof source === 'string' ? await context.decodeAudioData(await (await fetchAsset(source)).arrayBuffer()) : source;
    if (signal?.aborted) return;
    const node = new AudioBufferSourceNode(context, { buffer });
    // Line and chime share one entry, so that both come out of the same horn.
    const entry = new GainNode(context);
    node.connect(entry);
    let head: AudioNode = entry;
    const chain = (n: AudioNode): void => {
      head.connect(n);
      head = n;
    };
    if (treatment !== 'world' && treatment !== 'none') {
      const [lo, hi, drive] = { earpiece: [260, 4200, 1.6], radio: [480, 2900, 4], loudspeaker: [330, 3800, 2.4] }[treatment] as [number, number, number];
      chain(new BiquadFilterNode(context, { type: 'highpass', frequency: lo, Q: 0.8 }));
      chain(new BiquadFilterNode(context, { type: 'peaking', frequency: 1900, Q: 0.9, gain: 5 }));
      chain(new WaveShaperNode(context, { curve: Float32Array.from({ length: 257 }, (_, i) => Math.tanh((drive * (i - 128)) / 128) / Math.tanh(drive)), oversample: '2x' }));
      chain(new BiquadFilterNode(context, { type: 'lowpass', frequency: hi, Q: 0.9 }));
    }
    chain(new GainNode(context, { gain: Math.pow(10, db / 20) }));
    let late = 0;
    const lead = chime ? CHIME : 0;
    if (chime) {
      const tone = this.bank.slice('chime', new Rng(1));
      if (tone) {
        const bell = new AudioBufferSourceNode(context, { buffer: tone.buffer });
        bell.connect(new GainNode(context, { gain: 0.7 })).connect(entry);
        bell.start(0, tone.start, tone.duration);
      }
    }
    if (at) {
      const horn = treatment === 'loudspeaker';
      for (const p of Array.isArray(at) ? at : [at]) {
        // Each horn is late by its own distance, and that smear is what makes a public address sound like a city.
        const path = trace(this.world, p, this.ear);
        const delay = horn ? path.distance / SPEED_OF_SOUND : 0;
        late = Math.max(late, delay);
        const air = new BiquadFilterNode(context, { type: 'lowpass', frequency: Math.min(airCutoff(path.distance), path.cutoff), Q: 0.5 });
        const level = new GainNode(context, { gain: Math.pow(10, path.gainDb / 20) });
        const pan = new PannerNode(context, { panningModel: this.settings.output === 'headphones' ? 'HRTF' : 'equalpower', distanceModel: 'inverse', refDistance: horn ? 38 : 2.5, positionX: path.from.x, positionY: path.from.y, positionZ: path.from.z });
        head.connect(new DelayNode(context, { delayTime: delay, maxDelayTime: Math.max(0.01, delay + 0.01) })).connect(air).connect(level).connect(pan).connect(mixer.inputs.voice);
        level.connect(new GainNode(context, { gain: horn ? 0.25 : 0.5 })).connect(mixer.reverb);
      }
    } else if (treatment === 'earpiece') chain(new StereoPannerNode(context, { pan: -0.35 })); // the bud sits in the left ear
    if (!at) head.connect(mixer.inputs.voice);
    this.speaking = Math.max(this.speaking, lead + buffer.duration + late);
    node.start(context.currentTime + lead);
    signal?.addEventListener('abort', () => {
      entry.gain.setTargetAtTime(0, context.currentTime, 0.008);
      node.stop(context.currentTime + 0.05);
      this.speaking = 0;
    });
    await new Promise((resolve) => {
      node.onended = resolve;
    });
  }

  /** Three loudspeakers on corners around the listener, for lines that belong to the city and not to one horn. */
  horns(): V3[] {
    const { x, z } = this.ear;
    return ([[48, -30], [-85, 40], [20, 130]] as const).map(([dx, dz]) => ({ x: x + dx, y: 9, z: z + dz }));
  }

  /** The other side of the radio opens (true) or lets go (false). Heard in the earpiece. */
  carrier(open: boolean): void {
    if (open) {
      this.channel ??= this.voices.play('carrier', { bus: 'voice', db: -17, pan: -0.35, cutoff: 3400, send: 0, early: false, priority: 20 });
      return;
    }
    this.channel?.stop(0.004);
    this.channel = null;
    this.voices.play('carrier.drop', { bus: 'voice', db: -12, pan: -0.35, cutoff: 3400, send: 0, early: false, priority: 20 });
  }

  /** Hard cut: every sound, tail and echo stops on one sample, `delay` seconds from now. `uncut()` opens it again. */
  cut(delay = 0): void {
    this.mixer.cut(delay);
  }
  uncut(): void {
    this.mixer.uncut();
  }

  /** Two clicks of the transmit key: how the runner says yes, and the last sound of the game when the handler sends them. */
  clicks(who: 'runner' | 'handler' = 'runner'): void {
    const own = who === 'runner';
    for (const delay of [0, 0.27]) this.voices.play('ptt', { bus: 'voice', db: own ? -4 : -7, pan: own ? 0.1 : -0.35, floor: own ? 0 : 500, cutoff: own ? 9000 : 3400, delay, send: 0, priority: 20 });
  }

  /** Short state for bots, tests and the debug overlay. */
  state(): Record<string, unknown> {
    return {
      mix: this.mixer.state, voices: this.voices.count, music: this.score.position, momentum: round(this.momentum), exposure: round(this.exposure), sky: round(this.around.sky),
      spaces: Object.fromEntries(SPACES.map((s, i) => [s, round(this.around.weights[i]!)]).filter(([, w]) => (w as number) > 0.05)), updateMs: round(this.cost),
    };
  }

  /** Momentum is speed that has been kept; exposure is a long way down with little underfoot. */
  private read(p: PlayerSnapshot, dt: number): ScoreDrive {
    const speed = Math.hypot(p.velocity.x, p.velocity.z);
    const flow = clamp(speed / 7.5) * (p.mode === 'down' ? 0 : 1);
    this.momentum += (flow - this.momentum) * (1 - Math.exp(-dt / (flow > this.momentum ? 3.2 : 2.2)));
    // While running over a wide roof the drop beside it is scenery; on a beam or in the air above it, it is not.
    const drop = clamp((p.altitude - 6) / 22);
    const thin = p.mode === 'hang' || p.mode === 'swing' || p.mode === 'cable' ? 1 : p.mode === 'air' ? 0.8 : clamp((0.7 - p.supportWidth) / 0.4);
    const exposed = drop * thin;
    this.exposure += (exposed - this.exposure) * (1 - Math.exp(-dt / (exposed > this.exposure ? 0.45 : 0.7)));
    return { momentum: this.momentum, exposure: this.exposure, height: clamp(p.eye.y / 34) };
  }

  private listen(at: V3, yaw: number, pitch: number): void {
    const { listener } = this.context;
    const c = Math.cos(pitch);
    const s = Math.sin(pitch);
    const f = { x: -Math.sin(yaw) * c, y: s, z: -Math.cos(yaw) * c };
    const u = { x: Math.sin(yaw) * s, y: c, z: Math.cos(yaw) * s };
    // Firefox only has the older setters.
    if (!listener.positionX) {
      listener.setPosition(at.x, at.y, at.z);
      listener.setOrientation(f.x, f.y, f.z, u.x, u.y, u.z);
      return;
    }
    for (const [param, value] of [
      [listener.positionX, at.x], [listener.positionY, at.y], [listener.positionZ, at.z], [listener.forwardX, f.x], [listener.forwardY, f.y], [listener.forwardZ, f.z],
      [listener.upX, u.x], [listener.upY, u.y], [listener.upZ, u.z],
    ] as const) this.mixer.to(param, value, 0.008);
  }
}

const round = (x: number): number => Math.round(x * 100) / 100;
