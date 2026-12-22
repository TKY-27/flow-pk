import { Rng } from '../core/rng';
import type { V3 } from '../sim/vec';
import { airCutoff, trace, type AcousticWorld } from './acoustics';
import type { Bank } from './bank';
import { dbToGain, perBlock, type Bus, type Mixer } from './mixer';

export interface PlayOptions {
  bus?: Bus;
  /** dB relative to the asset, whose loudest 50 ms sit at −20 dBFS RMS. For placed sounds, the level at 1 m. */
  db?: number;
  /** World position. Omit for sounds on the body. */
  at?: V3;
  /** −1..1, for sounds on the body only. */
  pan?: number;
  /** Playback rate; slow motion multiplies it. */
  rate?: number;
  /** Extra low-pass, Hz. */
  cutoff?: number;
  /** Extra high-pass, Hz. */
  floor?: number;
  /** Seconds from now. */
  delay?: number;
  /** Seconds of fade-in. */
  attack?: number;
  /** Share sent to the reverberant space, 0..1, before the `indoor` scaling of the space itself. */
  send?: number;
  /** Also feed the early reflections off nearby walls. Default for body sounds. */
  early?: boolean;
  /** Metres at which a placed sound has its authored level. Loud things are authored further out. */
  reference?: number;
  /** Higher survives when voices run out. */
  priority?: number;
  /** Skip the occlusion query, for echoes whose path is already known. */
  direct?: boolean;
  variation?: number;
  /** Stop after this long, seconds. */
  length?: number;
}

export interface Voice {
  setRate(rate: number): void;
  /** New level in dB, reached smoothly. */
  setLevel(db: number, tau?: number): void;
  move(at: V3): void;
  stop(fade?: number): void;
  readonly ended: boolean;
}

interface Active extends Voice {
  priority: number;
  born: number;
  /** Context time by which a one-shot is certainly over; offline renders deliver `ended` late. */
  over: number;
  hrtf: boolean;
  /** Follows occlusion while it plays. Null for sounds that are over before it could change. */
  refresh: (() => void) | null;
  rescale(): void;
}

const LIMIT = 40;
const HRTF_LIMIT = 10;

/** Plays clips, on the body or placed in the world, within a fixed budget. */
export class Voices {
  world: AcousticWorld | null = null;
  ear: V3 = { x: 0, y: 0, z: 0 };
  private readonly active: Active[] = [];
  private readonly rng = new Rng(41);
  private pitch = 1;
  private turn = 0;

  constructor(
    private readonly mixer: Mixer,
    private readonly bank: Bank,
  ) {}

  get count(): number {
    return this.active.length;
  }

  /** Slow motion lowers pitch by less than the time stretch, so weapons and steps stay recognisable. */
  setTimeScale(scale: number): void {
    const pitch = Math.max(0.35, Math.sqrt(scale));
    if (Math.abs(pitch - this.pitch) < 0.004) return;
    // What is still to play now takes longer or shorter.
    const now = this.mixer.context.currentTime;
    for (const v of this.active) v.over = now + ((v.over - now) * this.pitch) / pitch;
    this.pitch = pitch;
    for (const v of this.active) v.rescale();
  }

  /** Refreshes the paths of a few placed voices per frame. */
  update(): void {
    for (let n = 0; n < Math.min(3, this.active.length); n++) this.active[this.turn++ % this.active.length]!.refresh?.();
  }

  play(clip: string, o: PlayOptions = {}): Voice | null {
    const slice = this.bank.slice(clip, this.rng, o.variation);
    if (!slice) return null;
    const { context } = this.mixer;
    const now = context.currentTime;
    const when = now + (o.delay ?? 0);
    const priority = o.priority ?? 1;
    const db = o.db ?? 0;
    let distance = 0;
    if (o.at) {
      distance = Math.hypot(o.at.x - this.ear.x, o.at.y - this.ear.y, o.at.z - this.ear.z);
      // Below the noise of a quiet roof: do not spend a voice on it.
      if (!slice.loop && db - 20 - 20 * Math.log10(Math.max(1, distance / (o.reference ?? 1))) < -78) return null;
    }
    for (let i = this.active.length - 1; i >= 0; i--) if (this.active[i]!.over < now) this.active.splice(i, 1);
    if (!this.makeRoom(priority)) return null;

    const nodes: AudioNode[] = [];
    const source = new AudioBufferSourceNode(context, { buffer: slice.buffer, playbackRate: (o.rate ?? 1) * this.pitch });
    let head: AudioNode = source;
    const chain = (node: AudioNode): void => {
      head.connect(node);
      head = node;
      nodes.push(node);
    };
    const tone = new BiquadFilterNode(context, { type: 'lowpass', frequency: 20000, Q: 0.5 });
    perBlock(tone.frequency);
    const level = new GainNode(context, { gain: 0 });
    if (o.floor) chain(new BiquadFilterNode(context, { type: 'highpass', frequency: o.floor, Q: 0.5 }));
    if (o.at || o.cutoff) chain(tone);
    chain(level);

    const bus = this.mixer.inputs[o.bus ?? (o.at ? 'world' : 'body')];
    const send = o.send ?? 1;
    let panner: PannerNode | null = null;
    let current = db;
    let position = o.at;
    const place = (tau: number): void => {
      let gainDb = current;
      if (position && panner) {
        const path = o.direct ? { gainDb: 0, cutoff: 20000, from: position, distance } : trace(this.world, position, this.ear);
        gainDb += path.gainDb;
        const cutoff = Math.min(path.cutoff, airCutoff(path.distance), o.cutoff ?? 20000);
        if (tau === 0) tone.frequency.setValueAtTime(cutoff, now);
        else this.mixer.to(tone.frequency, cutoff, tau);
        for (const [param, value] of [[panner.positionX, path.from.x], [panner.positionY, path.from.y], [panner.positionZ, path.from.z]] as const) {
          if (tau === 0) param.setValueAtTime(value, now);
          else this.mixer.to(param, value, tau);
        }
      }
      const target = dbToGain(gainDb);
      if (tau === 0) {
        level.gain.setValueAtTime(o.attack ? 0 : target, when);
        if (o.attack) level.gain.setTargetAtTime(target, when, o.attack / 3);
      } else this.mixer.to(level.gain, target, tau);
    };
    let hrtf = false;
    if (o.at) {
      hrtf = this.mixer.output === 'headphones' && this.active.filter((v) => v.hrtf).length < HRTF_LIMIT;
      panner = new PannerNode(context, { panningModel: hrtf ? 'HRTF' : 'equalpower', distanceModel: 'inverse', refDistance: o.reference ?? 1, rolloffFactor: 1, maxDistance: 10000 });
      perBlock(panner.positionX, panner.positionY, panner.positionZ);
      head.connect(panner).connect(bus);
      nodes.push(panner);
      if (send > 0) {
        // The room is filled by the source's power, not by what reaches us directly, but far sources fill other rooms.
        const wet = new GainNode(context, { gain: (send * Math.sqrt(o.reference ?? 1)) / Math.max(1, distance / 6) });
        head.connect(wet).connect(this.mixer.reverb);
        nodes.push(wet);
      }
    } else {
      const pan = new StereoPannerNode(context, { pan: o.pan ?? 0 });
      head.connect(pan).connect(bus);
      nodes.push(pan);
      if (send > 0) {
        const wet = new GainNode(context, { gain: send });
        head.connect(wet).connect(this.mixer.reverb);
        nodes.push(wet);
        if (o.early !== false) wet.connect(this.mixer.early);
      }
    }
    if (!o.at && o.cutoff) tone.frequency.value = o.cutoff;
    place(0);

    if (slice.loop) {
      source.loop = true;
      source.loopStart = slice.start;
      source.loopEnd = slice.start + slice.duration;
      source.start(when, slice.start + this.rng.next() * slice.duration);
      if (o.length) source.stop(when + o.length);
    } else source.start(when, slice.start, Math.min(slice.duration, o.length ?? Infinity));

    const born = now;
    let rate = o.rate ?? 1;
    let ended = false;
    const voice: Active = {
      priority: slice.loop ? priority + 10 : priority,
      born,
      over: slice.loop && !o.length ? Infinity : when + Math.min(slice.duration, o.length ?? Infinity) / ((o.rate ?? 1) * this.pitch) + 0.05,
      hrtf,
      refresh: o.at && !o.direct && (slice.loop || slice.duration > 0.6) ? () => place(0.09) : null,
      rescale: () => this.mixer.to(source.playbackRate, rate * this.pitch, 0.05),
      setRate: (r) => {
        rate = r;
        this.mixer.to(source.playbackRate, r * this.pitch, 0.05);
      },
      setLevel: (value, tau = 0.08) => {
        current = value;
        place(tau);
      },
      move: (at) => {
        position = at;
      },
      stop: (fade = 0.03) => {
        this.mixer.to(level.gain, 0, fade / 4);
        source.stop(context.currentTime + fade * 1.5);
      },
      get ended() {
        return ended;
      },
    };
    source.onended = () => {
      ended = true;
      source.disconnect();
      for (const n of nodes) n.disconnect();
      const i = this.active.indexOf(voice);
      if (i >= 0) this.active.splice(i, 1);
    };
    this.active.push(voice);
    return voice;
  }

  private makeRoom(priority: number): boolean {
    if (this.active.length < LIMIT) return true;
    const weakest = this.active.reduce((a, b) => (b.priority < a.priority || (b.priority === a.priority && b.born < a.born) ? b : a));
    if (weakest.priority > priority) return false;
    weakest.stop(0.02);
    this.active.splice(this.active.indexOf(weakest), 1);
    return true;
  }
}
