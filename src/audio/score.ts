import { Rng } from '../core/rng';
import type { Bank } from './bank';
import { dbToGain, type Mixer } from './mixer';

/** Time and length in eighths, clip, velocity 0..1. */
type Note = [time: number, clip: string, length: number, velocity: number];
interface Section {
  bars: number;
  bpm: number;
  layers: Partial<Record<Layer, Note[]>>;
}
interface ScoreData {
  forms: Record<Act, string[]>;
  sections: Record<string, Section>;
}

export type Act = 'act1' | 'act2' | 'act3';
export type Cue = 'intro' | 'turn' | 'extraction' | 'menu';
const LAYERS = ['sub', 'keys', 'fill', 'skin', 'drive', 'rush', 'theme', 'reed', 'metal'] as const;
type Layer = (typeof LAYERS)[number];

/** What the music listens to. All 0..1. It never hears about combat: that is the bible's rule. */
export interface ScoreDrive {
  /** Speed kept over time, not speed now. */
  momentum: number;
  /** How bad a fall from here would be, and how little there is to stand on. */
  exposure: number;
  height: number;
}

const BAR = 8;
const AHEAD = 0.28;
const SLICE = 0.5;

/** Seat of each player: pan, and how much of the dry room and the long stairwell they get. */
const SEATS: Record<string, { pan: number; room: number; stair: number; release: number }> = {
  piano: { pan: -0.12, room: 0.35, stair: 0.1, release: 0.16 },
  bolt: { pan: -0.3, room: 0.4, stair: 0.05, release: 0.1 },
  rubber: { pan: -0.24, room: 0.45, stair: 0, release: 0.05 },
  reed: { pan: 0.28, room: 0.3, stair: 0.16, release: 0.18 },
  bowed: { pan: 0.5, room: 0.1, stair: 0.3, release: 0.5 },
  sub: { pan: 0, room: 0, stair: 0, release: 0.08 },
  chest: { pan: 0.05, room: 0.3, stair: 0, release: 0.1 },
  stomp: { pan: 0.02, room: 0.4, stair: 0.03, release: 0.1 },
  thigh: { pan: 0.22, room: 0.4, stair: 0, release: 0.1 },
  clap: { pan: 0.12, room: 0.5, stair: 0.06, release: 0.1 },
  finger: { pan: 0.36, room: 0.4, stair: 0, release: 0.05 },
  hah: { pan: 0.1, room: 0.3, stair: 0, release: 0.1 },
};

/**
 * Performs the score note by note, so that density, tempo and form can follow the runner without crossfading loops.
 * Entries, exits and cues land on bars; levels move freely. It is allowed to stop playing, and does.
 */
export class Score {
  private data: ScoreData | null = null;
  private readonly rng = new Rng(4112);
  private readonly layerGain: Record<Layer, GainNode>;
  private readonly room: GainNode;
  private readonly stair: GainNode;
  private readonly out: GainNode;
  private readonly on = new Set<Layer>();
  private act: Act | null = null;
  private place = 0;
  private section: Section | null = null;
  private name = '';
  private isCue = false;
  /** Position in eighths of the next slice to schedule, and the context time at which it falls. */
  private at = 0;
  private time = 0;
  private pending: { name: string; cue: boolean; quantum: number } | null = null;
  private drive: ScoreDrive = { momentum: 0, exposure: 0, height: 0 };
  private hushed = 0;
  private hushBars = 0;
  private restUntil = 0;
  private played = 0;
  private half = false;
  private afterCue: (() => void) | null = null;

  constructor(
    private readonly mixer: Mixer,
    private readonly bank: Bank,
  ) {
    const { context } = mixer;
    this.out = new GainNode(context, { gain: dbToGain(-1) });
    this.out.connect(mixer.inputs.music);
    this.room = new GainNode(context);
    this.stair = new GainNode(context);
    this.layerGain = Object.fromEntries(LAYERS.map((l) => [l, new GainNode(context, { gain: 1 })])) as Record<Layer, GainNode>;
    for (const l of LAYERS) this.layerGain[l].connect(this.out);
  }

  /** Call after the `ir` and `score` files are loaded. */
  async load(base: string): Promise<void> {
    const response = await fetch(`${base}score.json`);
    if (!response.ok) throw new Error(`Score: HTTP ${response.status}`);
    this.data = (await response.json()) as ScoreData;
    const { context } = this.mixer;
    for (const [send, space] of [[this.room, 'room'], [this.stair, 'stair']] as const) {
      send.connect(new ConvolverNode(context, { buffer: this.bank.extract(space), disableNormalization: true })).connect(this.out);
    }
  }

  /** Where the music is, for tests and for picture cut to music. */
  get position(): { section: string; bar: number; silent: boolean; layers: string[] } {
    return { section: this.name, bar: Math.floor(this.at / BAR), silent: this.section === null || this.on.size === 0, layers: [...this.on] };
  }

  /** Starts or changes act. A running section finishes its four-bar phrase first; during a cue it waits for the cue. */
  setAct(act: Act | null): void {
    if (act === this.act) return;
    this.act = act;
    this.place = 0;
    this.restUntil = 0;
    if (!act) {
      this.stop(2.5);
      return;
    }
    if (this.isCue) return;
    this.pending = { name: this.form(act)[0]!, cue: false, quantum: this.section ? 4 * BAR : SLICE };
  }

  /** Plays a cue. `now` cuts in at once, for the turn; otherwise it waits for the next bar. Resolves when it has ended. */
  play(cue: Cue, now = false): Promise<void> {
    this.pending = { name: cue, cue: true, quantum: now || !this.section ? SLICE : BAR };
    return new Promise((resolve) => {
      this.afterCue = resolve;
    });
  }

  /** Length of a cue in seconds, for cutting picture. */
  length(cue: Cue): number {
    const s = this.need(cue);
    return (s.bars * BAR * 30) / s.bpm;
  }

  stop(fade = 1.5): void {
    this.section = null;
    this.pending = null;
    this.isCue = false;
    this.name = '';
    for (const l of LAYERS) this.mixer.to(this.layerGain[l].gain, 0, fade / 3);
    this.on.clear();
    this.afterCue?.();
    this.afterCue = null;
  }

  /** Call once per frame. `dt` is real time, `scale` the simulation's time scale. */
  update(dt: number, scale: number, drive: ScoreDrive): void {
    if (!this.data) return;
    this.drive = drive;
    this.half = scale < 0.7;
    this.hushed = drive.exposure > (this.hushed > 0 ? 0.5 : 0.72) ? this.hushed + dt : 0;
    const now = this.mixer.context.currentTime;
    if (!this.section && this.act && !this.pending && this.restUntil > 0 && (now > this.restUntil || drive.momentum > 0.9)) {
      this.restUntil = 0;
      this.pending = { name: this.form(this.act)[this.place]!, cue: false, quantum: SLICE };
    }
    if (!this.section && this.pending) {
      this.time = now + 0.06;
      this.at = 0;
    }
    if (this.time < now - 0.5) this.time = now; // the tab slept
    while ((this.section || this.pending) && this.time < now + AHEAD) this.step();
  }

  private form(act: Act): string[] {
    const form = this.data?.forms[act];
    if (!form) throw new Error(`Score has no form for ${act}`);
    return form;
  }

  private need(name: string): Section {
    const s = this.data?.sections[name];
    if (!s) throw new Error(`Score has no section "${name}"`);
    return s;
  }

  private begin(name: string, cue: boolean): void {
    if (this.isCue && !cue) this.finishCue();
    this.section = this.need(name);
    this.name = name;
    this.isCue = cue;
    this.at = 0;
    if (!cue) this.played = this.played || this.time;
  }

  private finishCue(): void {
    this.isCue = false;
    this.afterCue?.();
    this.afterCue = null;
  }

  private step(): void {
    if (this.pending && this.at % this.pending.quantum === 0) {
      const { name, cue } = this.pending;
      this.pending = null;
      this.begin(name, cue);
    }
    const s = this.section;
    if (!s) return;
    if (this.at >= s.bars * BAR) {
      this.advance();
      return;
    }
    if (this.at % BAR === 0) this.seat(s);
    const bpm = s.bpm * (this.isCue ? 1 : 0.97 + 0.06 * this.drive.momentum) * (this.half ? 0.5 : 1);
    const eighth = 30 / bpm;
    for (const layer of LAYERS) {
      if (!this.on.has(layer)) continue;
      for (const n of s.layers[layer] ?? []) {
        if (n[0] >= this.at && n[0] < this.at + SLICE) this.sound(layer, n, this.time + (n[0] - this.at) * eighth, eighth);
      }
    }
    this.at += SLICE;
    this.time += SLICE * eighth;
  }

  private advance(): void {
    const cue = this.isCue;
    if (cue && this.name === 'menu') {
      this.at = 0;
      return;
    }
    if (cue) this.finishCue();
    if (!this.act) {
      this.section = null;
      this.name = '';
      return;
    }
    const form = this.form(this.act);
    if (!cue) this.place = (this.place + 1) % form.length;
    // Music that never stops is wallpaper: after about two minutes it leaves the city to itself for a while.
    if (!cue && this.time - this.played > 115 && this.drive.momentum < 0.85) {
      this.section = null;
      this.name = '';
      this.played = 0;
      this.restUntil = this.time + this.rng.range(16, 34);
      return;
    }
    this.begin(form[this.place]!, false);
  }

  /** Decides, at a bar line, who plays the next bar and how loud. */
  private seat(s: Section): void {
    const { momentum: m, exposure: x, height: h } = this.drive;
    const want = new Map<Layer, number>();
    if (this.isCue) for (const l of LAYERS) want.set(l, 0);
    else {
      this.hushBars = this.hushed > 0.7 ? this.hushBars + 1 : 0;
      if (this.hushBars > 0) {
        // Exposed at height: one bowed note is left, then nothing at all.
        if (this.hushBars <= 2) want.set('metal', -2);
      } else {
        const rule = (l: Layer, threshold: number, db: number): void => {
          // Hysteresis: a layer that is playing stays a little longer than it would take to enter.
          if (m > threshold - (this.on.has(l) ? 0.09 : 0)) want.set(l, db);
        };
        rule('keys', 0.12, -4 + 4 * m);
        rule('sub', 0.25, -11 + 6 * m);
        rule('skin', 0.32, -5 + 4 * m);
        rule('fill', 0.45, -5 + 5 * m);
        rule('drive', 0.58, -5 + 5 * m);
        rule('rush', 0.82, -3);
        rule('reed', 0.18, -2 - 3 * m + 3 * h);
        // A melody is not started half way.
        if (this.on.has('theme') || this.at === 0 || !this.on.size) rule('theme', 0.3, -1 + 2 * m);
        if (x > 0.3 || h > 0.55 || m < 0.35) want.set('metal', -4 + 4 * x);
      }
    }
    for (const l of LAYERS) {
      const db = want.get(l);
      if (db !== undefined && s.layers[l]) {
        this.mixer.to(this.layerGain[l].gain, dbToGain(db), this.on.has(l) ? 0.25 : 0.01);
        this.on.add(l);
      } else if (this.on.delete(l)) this.mixer.to(this.layerGain[l].gain, 0, this.hushBars > 0 ? 0.16 : 0.5);
    }
  }

  private sound(layer: Layer, [, clip, length, velocity]: Note, when: number, eighth: number): void {
    const slice = this.bank.slice(clip, this.rng);
    if (!slice) return;
    const { context } = this.mixer;
    const instrument = clip.split('.')[1]!;
    const seat = SEATS[instrument];
    if (!seat) throw new Error(`No seat for instrument "${instrument}"`);
    // Hands are not a grid. Low notes and the pulse stay tight.
    const start = Math.max(context.currentTime, when + this.rng.range(-0.004, instrument === 'sub' ? 0 : 0.009));
    const v = velocity * this.rng.range(0.92, 1.05);
    const source = new AudioBufferSourceNode(context, { buffer: slice.buffer });
    const tone = new BiquadFilterNode(context, { type: 'lowpass', Q: 0.3, frequency: Math.min(18000, 1500 + 13000 * v ** 1.6) });
    const level = new GainNode(context, { gain: v ** 1.4 });
    const pan = new StereoPannerNode(context, { pan: seat.pan });
    source.connect(tone).connect(level).connect(pan).connect(this.layerGain[layer]);
    if (seat.room) level.connect(new GainNode(context, { gain: seat.room })).connect(this.room);
    if (seat.stair) level.connect(new GainNode(context, { gain: seat.stair })).connect(this.stair);
    const end = start + Math.max(0.12, length * eighth);
    level.gain.setTargetAtTime(0, end, seat.release);
    source.start(start, slice.start, slice.duration);
    source.stop(Math.min(start + slice.duration, end + seat.release * 7));
  }
}
