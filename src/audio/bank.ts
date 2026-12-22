import type { Rng } from '../core/rng';

interface FileEntry {
  seconds: number;
  channels: number;
  /** Multiply decoded samples by this to restore the authored level. */
  gain: number;
  opus: string;
  aac: string;
}
interface ClipEntry {
  file: string;
  /** Start and length in seconds, one per variation. */
  at: [number, number][];
  loop?: boolean;
}
interface Manifest {
  mark: number;
  files: Record<string, FileEntry>;
  clips: Record<string, ClipEntry>;
}

export interface Slice {
  buffer: AudioBuffer;
  start: number;
  duration: number;
  loop: boolean;
}

/** Decoded sprite files. Variations are drawn so that none repeats until most of the others have played. */
export class Bank {
  private readonly buffers = new Map<string, { buffer: AudioBuffer; delay: number }>();
  private readonly recent = new Map<string, number[]>();
  private readonly loading = new Map<string, Promise<void>>();

  private constructor(
    private readonly context: BaseAudioContext,
    private readonly base: string,
    private readonly manifest: Manifest,
    private readonly codec: 'opus' | 'aac',
  ) {}

  static async open(context: BaseAudioContext, base: string, codec?: 'opus' | 'aac'): Promise<Bank> {
    const response = await fetch(`${base}manifest.json`);
    if (!response.ok) throw new Error(`Audio manifest: HTTP ${response.status}`);
    // Every browser with WebGPU decodes Opus in Ogg except Safari before 18.4, which gets AAC.
    const opus = typeof Audio === 'undefined' || new Audio().canPlayType('audio/ogg; codecs=opus') !== '';
    return new Bank(context, base, (await response.json()) as Manifest, codec ?? (opus ? 'opus' : 'aac'));
  }

  load(file: string): Promise<void> {
    let pending = this.loading.get(file);
    if (!pending) {
      pending = this.fetch(file);
      this.loading.set(file, pending);
    }
    return pending;
  }

  private async fetch(file: string): Promise<void> {
    const entry = this.manifest.files[file];
    if (!entry) throw new Error(`Unknown audio file "${file}"`);
    const response = await fetch(this.base + entry[this.codec]);
    if (!response.ok) throw new Error(`Audio file ${file}: HTTP ${response.status}`);
    // Beds and score hold nothing above 15 kHz worth keeping, and a decoded second costs 4 bytes per sample.
    const decoder = file === 'beds' || file === 'score' ? new OfflineAudioContext(1, 1, 32000) : this.context;
    const buffer = await decoder.decodeAudioData(await response.arrayBuffer());
    // The marker click tells how much silence this decoder put in front.
    const head = buffer.getChannelData(0).subarray(0, Math.floor(buffer.sampleRate * 0.2));
    let peak = 0;
    for (let i = 1; i < head.length; i++) if (Math.abs(head[i]!) > Math.abs(head[peak]!)) peak = i;
    this.buffers.set(file, { buffer, delay: peak / buffer.sampleRate - this.manifest.mark });
  }

  ready(file: string): boolean {
    return this.buffers.has(file);
  }

  has(clip: string): boolean {
    return clip in this.manifest.clips;
  }

  /** Null until its file is loaded; a missing clip name is a programming error and throws. */
  slice(clip: string, rng: Rng, variation?: number): Slice | null {
    const entry = this.manifest.clips[clip];
    if (!entry) throw new Error(`Unknown audio clip "${clip}"`);
    const file = this.buffers.get(entry.file);
    if (!file) return null;
    let i = variation ?? 0;
    if (variation === undefined && entry.at.length > 1) {
      const used = this.recent.get(clip) ?? [];
      const free = entry.at.map((_, k) => k).filter((k) => !used.includes(k));
      i = rng.pick(free);
      used.push(i);
      if (used.length > Math.floor(entry.at.length * 0.6)) used.shift();
      this.recent.set(clip, used);
    }
    const [start, duration] = entry.at[i % entry.at.length]!;
    return { buffer: file.buffer, start: start + file.delay, duration, loop: entry.loop ?? false };
  }

  /** Copies one clip into its own buffer, with its authored level restored. For convolvers. */
  extract(clip: string): AudioBuffer {
    const entry = this.manifest.clips[clip];
    const file = entry && this.buffers.get(entry.file);
    if (!entry || !file) throw new Error(`Audio clip "${clip}" is not loaded`);
    const { sampleRate, numberOfChannels } = file.buffer;
    const [start, duration] = entry.at[0]!;
    const from = Math.round((start + file.delay) * sampleRate);
    const out = this.context.createBuffer(numberOfChannels, Math.round(duration * sampleRate), sampleRate);
    const gain = this.manifest.files[entry.file]!.gain;
    for (let c = 0; c < numberOfChannels; c++) {
      const target = out.getChannelData(c);
      target.set(file.buffer.getChannelData(c).subarray(from, from + target.length));
      for (let i = 0; i < target.length; i++) target[i]! *= gain;
    }
    return out;
  }
}
