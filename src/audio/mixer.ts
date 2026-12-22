import type { Bank } from './bank';
import { SPACES, SPEED_OF_SOUND, type Reflector, type Surroundings } from './acoustics';

/**
 * Marks parameters as changing once per block. Filters, panners and the listener otherwise recompute coefficients and
 * head geometry for every sample while any automation is pending, and here some always is.
 */
export function perBlock(...params: AudioParam[]): void {
  for (const p of params) p.automationRate = 'k-rate';
}

export const dbToGain = (db: number): number => Math.pow(10, db / 20);

/** Everything a player can set. Levels are 0..1 and perceptually even. */
export interface AudioSettings {
  master: number;
  music: number;
  effects: number;
  ambience: number;
  voice: number;
  ui: number;
  /** `headphones` uses head-related transfer functions, `speakers` plain panning. */
  output: 'headphones' | 'speakers';
  /** Narrow the dynamic range for late hours. */
  night: boolean;
  /** Laptop or phone speakers: bass is moved into the range they can play. */
  smallSpeaker: boolean;
}

export const DEFAULT_SETTINGS: AudioSettings = {
  master: 0.8, music: 0.8, effects: 0.8, ambience: 0.8, voice: 0.8, ui: 0.8, output: 'headphones', night: false, smallSpeaker: false,
};

export type Bus = 'body' | 'world' | 'bed' | 'music' | 'voice' | 'ui';
const BUSES: readonly Bus[] = ['body', 'world', 'bed', 'music', 'voice', 'ui'];

/** Level offsets in dB per bus, a low-pass on everything but music, voice and interface, and the time to get there. */
interface MixState {
  levels: Record<Bus, number>;
  cutoff: number;
  seconds: number;
}

const mix = (levels: Partial<Record<Bus, number>>, cutoff = 20000, seconds = 0.6): MixState => ({
  levels: { body: 0, world: 0, bed: 0, music: 0, voice: 0, ui: 0, ...levels }, cutoff, seconds,
});

export const MIX_STATES = {
  /** Loading or before the first gesture. */
  silent: mix({ body: -80, world: -80, bed: -80, music: -80 }, 20000, 0.05),
  /** The menu lives over the real city, so the city stays. */
  menu: mix({ body: -80, world: -10, bed: -4, music: 1 }, 20000, 1.5),
  play: mix({}),
  /** High and exposed: the city drops away, the body comes forward. The score falls silent by itself. */
  exposed: mix({ body: 3, world: -3, bed: -5 }, 20000, 1.6),
  combat: mix({ bed: -5, music: -2.5 }, 20000, 0.25),
  /** After a bad fall: ears ringing, everything far away except the body. */
  down: mix({ body: 2, world: -12, bed: -14, music: -9, voice: -3 }, 900, 0.12),
  cinematic: mix({ body: -4, bed: -2, music: 1 }, 20000, 1.2),
  paused: mix({ body: -80, world: -24, bed: -10, music: -8 }, 700, 0.25),
} satisfies Record<string, MixState>;
export type MixName = keyof typeof MIX_STATES;

const TAPS = 6;

/**
 * The signal graph.
 *
 *   body, world, bed ─ mix level ─┐
 *   convolvers, early taps ───────┴─ tone (slow motion, mix state) ─ duck ─┐
 *   music ─ mix level ─ duck ──────────────────────────────────────────────┼─ volume ─ master worklet ─ out
 *   voice, ui ─────────────────────────────────────────────────────────────┘
 */
export class Mixer {
  readonly inputs: Record<Bus, GainNode>;
  /** Sends into the shared space, at the source's level at 1 m. */
  readonly reverb: GainNode;
  /** Sounds made at the listener, for reflections off the nearest walls. */
  readonly early: GainNode;
  state: MixName = 'silent';
  private readonly mixGain: Record<Bus, GainNode>;
  private readonly volume: Record<Bus, GainNode>;
  private readonly tone: BiquadFilterNode;
  private readonly duckEffects: GainNode;
  private readonly duckMusic: GainNode;
  private readonly masterVolume: GainNode;
  private readonly master: AudioWorkletNode;
  private readonly meter: AnalyserNode;
  private readonly meterData = new Float32Array(1024);
  private readonly spaces: { send: GainNode; connected: boolean; quiet: number }[] = [];
  private readonly wet: GainNode;
  private readonly taps: { delay: DelayNode; filter: BiquadFilterNode; gain: GainNode; pan: StereoPannerNode }[];
  private speech = 0;
  private timeScale = 1;

  constructor(
    readonly context: BaseAudioContext,
    private settings: AudioSettings,
  ) {
    const gain = (value = 1): GainNode => new GainNode(context, { gain: value });
    const each = (make: (b: Bus) => GainNode): Record<Bus, GainNode> => Object.fromEntries(BUSES.map((b) => [b, make(b)])) as Record<Bus, GainNode>;
    this.inputs = each(() => gain());
    this.mixGain = each((b) => gain(dbToGain(MIX_STATES.silent.levels[b])));
    this.volume = each(() => gain());
    this.tone = new BiquadFilterNode(context, { type: 'lowpass', frequency: 20000, Q: 0.5 });
    this.duckEffects = gain();
    this.duckMusic = gain();
    this.masterVolume = gain();
    this.master = new AudioWorkletNode(context, 'flow-master', { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [2] });
    this.meter = new AnalyserNode(context, { fftSize: 1024, smoothingTimeConstant: 0 });
    this.wet = gain();
    this.reverb = gain();
    this.early = gain();

    for (const b of BUSES) this.inputs[b].connect(this.mixGain[b]).connect(this.volume[b]);
    for (const b of ['body', 'world', 'bed'] as const) this.volume[b].connect(this.tone);
    this.wet.connect(this.tone);
    this.tone.connect(this.duckEffects).connect(this.masterVolume);
    this.volume.music.connect(this.duckMusic).connect(this.masterVolume);
    this.volume.voice.connect(this.masterVolume);
    this.volume.voice.connect(this.meter);
    this.volume.ui.connect(this.masterVolume);
    this.masterVolume.connect(this.master).connect(context.destination);

    this.taps = Array.from({ length: TAPS }, () => {
      const tap = {
        delay: new DelayNode(context, { maxDelayTime: 0.3 }),
        filter: new BiquadFilterNode(context, { type: 'lowpass', frequency: 7000, Q: 0.5 }),
        gain: gain(0),
        pan: new StereoPannerNode(context),
      };
      this.early.connect(tap.delay).connect(tap.filter).connect(tap.gain).connect(tap.pan).connect(this.wet);
      return tap;
    });
    perBlock(this.tone.frequency, ...this.taps.flatMap((t) => [t.filter.frequency, t.pan.pan]));
    this.apply(settings);
  }

  /** Adds the convolution spaces once their responses are decoded. */
  addSpaces(bank: Bank): void {
    for (const space of SPACES) {
      const send = new GainNode(this.context, { gain: 0 });
      const convolver = new ConvolverNode(this.context, { buffer: bank.extract(space), disableNormalization: true });
      send.connect(convolver).connect(this.wet);
      this.spaces.push({ send, connected: false, quiet: 0 });
    }
  }

  apply(settings: AudioSettings): void {
    this.settings = settings;
    // A squared fader is close to even steps in loudness; 0.8 is unity.
    const fader = (v: number): number => (v / 0.8) ** 2;
    const user: Record<Bus, number> = {
      body: settings.effects, world: settings.effects, bed: settings.ambience, music: settings.music, voice: settings.voice, ui: settings.ui,
    };
    for (const b of BUSES) this.to(this.volume[b].gain, fader(user[b]), 0.05);
    this.to(this.wet.gain, fader(settings.effects), 0.05);
    this.to(this.masterVolume.gain, fader(settings.master), 0.05);
    this.param('night').value = settings.night ? 1 : 0;
    this.param('small').value = settings.smallSpeaker ? 1 : 0;
  }

  get output(): AudioSettings['output'] {
    return this.settings.output;
  }

  setState(name: MixName): void {
    if (name === this.state) return;
    this.state = name;
    const s: MixState = MIX_STATES[name];
    for (const b of BUSES) this.to(this.mixGain[b].gain, dbToGain(s.levels[b]), s.seconds / 3);
    this.setTone(s.seconds / 3);
  }

  /** Silences everything, tails included, on one sample `delay` seconds from now. */
  cut(delay = 0): void {
    const g = this.masterVolume.gain;
    const at = this.context.currentTime + delay;
    g.cancelScheduledValues(at);
    g.setValueAtTime(0, at);
  }

  /** Undoes `cut`. The mix state is untouched. */
  uncut(): void {
    const g = this.masterVolume.gain;
    g.cancelScheduledValues(this.context.currentTime);
    g.setValueAtTime(0, this.context.currentTime);
    this.apply(this.settings);
  }

  /** 1 is real time. Slow motion closes the top end; pitch is handled by the voices. */
  setTimeScale(scale: number): void {
    if (Math.abs(scale - this.timeScale) < 0.005) return;
    this.timeScale = scale;
    this.setTone(0.06);
  }

  private setTone(seconds: number): void {
    const slow = scaleCutoff(this.timeScale);
    this.to(this.tone.frequency, Math.min(MIX_STATES[this.state].cutoff, slow), seconds);
  }

  /** Crossfades the convolution spaces and moves the early taps to the walls around the listener. */
  setSurroundings(around: Surroundings, yaw: number): void {
    if (this.spaces.length) {
      // Two spaces at most: convolution is what this engine spends most of its time on.
      const second = Array.from(around.weights).sort((a, b) => b - a)[1]!;
      const live = dbToGain(around.liveness * around.indoors);
      around.weights.forEach((w, i) => {
        const space = this.spaces[i]!;
        const heard = w >= second && w > 0.06;
        this.to(space.send.gain, heard ? Math.sqrt(w) * live : 0, 0.05);
        // A convolver only sleeps when nothing at all arrives. A gain fading towards zero never gets there, so unplug it.
        space.quiet = heard ? 0 : space.quiet + 1;
        if (heard && !space.connected) this.reverb.connect(space.send);
        else if (space.connected && space.quiet > 30) this.reverb.disconnect(space.send);
        else return;
        space.connected = heard;
      });
    }
    const right = { x: Math.cos(yaw), z: -Math.sin(yaw) };
    this.taps.forEach((tap, i) => {
      const m: Reflector | undefined = around.reflectors[i];
      if (!m) {
        this.to(tap.gain.gain, 0, 0.05);
        return;
      }
      const path = 2 * m.distance;
      this.to(tap.delay.delayTime, Math.min(0.29, path / SPEED_OF_SOUND), 0.06);
      this.to(tap.gain.gain, Math.min(0.6, m.strength / Math.max(1.2, path)), 0.06);
      this.to(tap.pan.pan, Math.max(-1, Math.min(1, m.direction.x * right.x + m.direction.z * right.z)) * 0.9, 0.06);
    });
  }

  /** Follows the voice bus and makes room under it: fast down, slow back. Call once per frame. */
  duck(dt: number, announced: number): void {
    this.meter.getFloatTimeDomainData(this.meterData);
    let peak = 0;
    for (let i = 0; i < this.meterData.length; i += 4) peak = Math.max(peak, Math.abs(this.meterData[i]!));
    const talking = Math.max(announced, peak > 0.006 ? 1 : 0);
    const seconds = talking > this.speech ? 0.05 : 0.55;
    this.speech += (talking - this.speech) * (1 - Math.exp(-dt / seconds));
    this.to(this.duckMusic.gain, dbToGain(-7.5 * this.speech), 0.03);
    this.to(this.duckEffects.gain, dbToGain(-4 * this.speech), 0.03);
  }

  private param(name: string): AudioParam {
    const p = this.master.parameters.get(name);
    if (!p) throw new Error(`Master has no parameter ${name}`);
    return p;
  }

  /** Smooth approach to a value with time constant `tau`, from wherever the parameter is now. */
  to(param: AudioParam, value: number, tau: number): void {
    param.setTargetAtTime(value, this.context.currentTime, Math.max(0.001, tau));
  }
}

const scaleCutoff = (scale: number): number => (scale >= 0.99 ? 20000 : 1100 + 9000 * Math.max(0, scale) ** 1.2);
