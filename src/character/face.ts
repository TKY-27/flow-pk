/**
 * Faces: blinking, the small jumps of the eyes, breath through an open mouth, and lips that follow a spoken line.
 * The shapes are the ten morphs of the cast (docs/characters.md).
 */
import { clamp, clamp01, Follow1, mix, smooth, Vector3, wrap } from './math';

export type Word = readonly [word: string, start: number, end: number];

/** Opening of the jaw, lips pushed forward, lips pressed together, corners pulled wide. */
type Mouth = readonly [jaw: number, round: number, shut: number, wide: number];
const REST: Mouth = [0, 0, 0, 0];

/** Longest spelling first. English letters are a rough guide to sound, and rough is what lips at two metres show. */
const SOUNDS: readonly (readonly [string, Mouth])[] = [
  ['ough', [0.4, 0.5, 0, 0]], ['igh', [0.6, 0, 0, 0.3]], ['tch', [0.12, 0.5, 0, 0]], ['oo', [0.18, 0.95, 0, 0]], ['ou', [0.5, 0.6, 0, 0]], ['ow', [0.5, 0.65, 0, 0]],
  ['ee', [0.15, 0, 0, 0.7]], ['ea', [0.22, 0, 0, 0.6]], ['ai', [0.38, 0, 0, 0.45]], ['ay', [0.38, 0, 0, 0.5]], ['sh', [0.1, 0.65, 0, 0]], ['ch', [0.12, 0.55, 0, 0]], ['th', [0.16, 0, 0, 0.1]],
  ['wh', [0.12, 0.8, 0, 0]], ['qu', [0.12, 0.8, 0, 0]], ['ph', [0.06, 0, 0.45, 0.1]], ['ng', [0.18, 0, 0, 0]],
  ['a', [0.66, 0, 0, 0.25]], ['e', [0.36, 0, 0, 0.35]], ['i', [0.28, 0, 0, 0.45]], ['o', [0.52, 0.6, 0, 0]], ['u', [0.36, 0.35, 0, 0]], ['y', [0.2, 0, 0, 0.45]],
  ['m', [0, 0, 1, 0]], ['b', [0, 0.05, 1, 0]], ['p', [0, 0.05, 1, 0]], ['f', [0.05, 0, 0.5, 0.15]], ['v', [0.05, 0, 0.5, 0.15]], ['w', [0.12, 0.85, 0, 0]], ['r', [0.16, 0.4, 0, 0]],
  ['l', [0.24, 0, 0, 0.1]], ['j', [0.12, 0.5, 0, 0]], ['s', [0.07, 0, 0, 0.35]], ['z', [0.07, 0, 0, 0.35]], ['t', [0.12, 0, 0, 0.2]], ['d', [0.14, 0, 0, 0.2]], ['n', [0.14, 0, 0, 0.1]],
  ['k', [0.2, 0, 0, 0.1]], ['c', [0.2, 0, 0, 0.1]], ['g', [0.2, 0, 0, 0.05]], ['x', [0.14, 0, 0, 0.25]],
];

interface Beat { at: number; mouth: Mouth }

/** Mouth shapes over time for one line, from its word timings. */
export function mouths(words: readonly Word[]): Beat[] {
  const out: Beat[] = [];
  let last = -1;
  for (const [word, start, end] of words) {
    const text = word.toLowerCase().replace(/[^a-z]/g, '').replace(/([^aeiou])e$/, '$1');
    const list: Mouth[] = [];
    for (let i = 0; i < text.length; ) {
      const hit = SOUNDS.find(([s]) => text.startsWith(s, i));
      if (hit) list.push(hit[1]);
      i += hit ? hit[0].length : 1;
    }
    if (last >= 0 && start - last > 0.12) out.push({ at: last + 0.05, mouth: REST }, { at: start - 0.05, mouth: REST });
    // Vowels last about twice as long as consonants.
    const size = list.map((m) => (m[0] > 0.25 ? 2 : 1));
    const total = size.reduce((a, b) => a + b, 0) || 1;
    let t = start;
    list.forEach((mouth, i) => {
      const share = ((end - start) * size[i]!) / total;
      out.push({ at: t + share / 2, mouth });
      t += share;
    });
    last = end;
  }
  if (last >= 0) out.push({ at: last + 0.12, mouth: REST });
  return out;
}

const to = new Vector3();

export class Face {
  /** Morph weights by name, ready for `Character.setFace`. */
  readonly weights: Record<string, number> = {};
  /** Turn of the eyeballs within the head, radians: left and up are positive. */
  readonly eyes = { yaw: 0, pitch: 0 };
  private time: number;
  private blink = 1;
  private nextBlink: number;
  private nextJump = 0;
  private readonly jump = { yaw: 0, pitch: 0 };
  private readonly yaw = new Follow1();
  private readonly pitch = new Follow1();
  private readonly mouth = [new Follow1(), new Follow1(), new Follow1(), new Follow1()];
  private beats: Beat[] = [];
  private spoken = Infinity;

  constructor(private seed: number) {
    this.time = seed * 7.3;
    this.nextBlink = this.time + 1 + this.random() * 3;
  }

  private random(): number {
    this.seed = (this.seed * 16807 + 11) % 2147483647;
    return this.seed / 2147483647;
  }

  /** Starts a line `elapsed` seconds in. */
  speak(words: readonly Word[], elapsed = 0): void {
    this.beats = mouths(words);
    this.spoken = elapsed;
  }
  hush(): void {
    this.beats = [];
    this.spoken = Infinity;
  }

  /**
   * `gaze` is what the eyes are on, relative to the head and in its axes (−Z ahead), or null for a wandering look.
   * `effort` 0..1 opens the mouth for breath, `alarm` 0..1 widens the eyes, `pain` 0..1 screws them up.
   */
  update(dt: number, gaze: Vector3 | null, effort: number, alarm: number, pain: number): void {
    this.time += dt;
    const { time } = this;
    // Eyes rest on something and then jump, a few times a second at most; each large jump likes to bring a blink.
    if (time > this.nextJump) {
      const calm = gaze ? 0.035 : 0.22;
      this.jump.yaw = (this.random() - 0.5) * 2 * calm;
      this.jump.pitch = (this.random() - 0.6) * calm;
      this.nextJump = time + 0.35 + this.random() * (gaze ? 1.6 : 2.4);
      if (!gaze && this.random() < 0.25) this.nextBlink = Math.min(this.nextBlink, time);
    }
    if (time > this.nextBlink) {
      this.blink = 0;
      this.nextBlink = time + mix(2.2, 5.5, this.random()) * mix(1, 0.6, effort);
    }
    if (this.blink < 1) this.blink = Math.min(1, this.blink + dt / 0.17);
    // Closes in a third of the time that it takes to open.
    const lid = this.blink < 0.32 ? smooth(this.blink / 0.32) : 1 - smooth((this.blink - 0.32) / 0.68);
    to.copy(gaze ?? to.set(0, -0.05, -1));
    const yaw = clamp(wrap(Math.atan2(-to.x, -to.z)) + this.jump.yaw, -0.55, 0.55);
    const pitch = clamp(Math.atan2(to.y, Math.hypot(to.x, to.z)) + this.jump.pitch, -0.45, 0.35);
    this.eyes.yaw = this.yaw.to(yaw, 60, dt);
    this.eyes.pitch = this.pitch.to(pitch, 60, dt);

    let want: Mouth = REST;
    if (this.beats.length) {
      this.spoken += dt;
      // Lips are ahead of the sound.
      const t = this.spoken + 0.05;
      let i = 0;
      while (i < this.beats.length && this.beats[i]!.at <= t) i++;
      const a = this.beats[i - 1];
      const b = this.beats[i];
      if (a && b) {
        const k = clamp01((t - a.at) / Math.max(0.01, b.at - a.at));
        want = [0, 1, 2, 3].map((n) => mix(a.mouth[n]!, b.mouth[n]!, k)) as unknown as Mouth;
      } else if (b && b.at - t < 0.15) want = b.mouth;
      if (i >= this.beats.length) this.hush();
    }
    const [jaw, round, shut, wide] = this.mouth.map((f, n) => f.to(want[n]!, 34, dt)) as [number, number, number, number];
    const breath = effort * (0.24 + 0.14 * Math.sin(time * 2 * Math.PI * mix(0.3, 0.75, effort)));
    const w = this.weights;
    w.blinkLeft = w.blinkRight = clamp01(Math.max(lid, 0.55 * pain));
    w.eyesWide = 0.7 * alarm * (1 - lid);
    w.squint = Math.max(0.12, 0.8 * pain); // white walls at two in the afternoon
    w.browUp = clamp01(0.4 * alarm + 0.18 * jaw);
    w.browDown = clamp01(0.7 * pain + 0.3 * effort);
    w.jawOpen = clamp01(Math.max(jaw * 0.62, breath * (1 - shut)));
    w.lipsForward = round * 0.85;
    w.lipsClose = shut;
    w.smile = wide * 0.35;
  }
}
