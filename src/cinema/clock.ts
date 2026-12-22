/** When everything in a dialogue scene happens. Pictures are cut to the voices, so every cut is written against these times. */
import type { Script } from '../game/dialogue';

export class Clock {
  private readonly starts = new Map<string, number>();
  private readonly ends = new Map<string, number>();
  private readonly words = new Map<string, readonly (readonly [string, number, number])[]>();
  readonly length: number;

  /** `from` skips to one line, as `Dialogue.play` does. */
  constructor(script: Script, readonly scene: string, from?: string) {
    const steps = script.scenes[scene];
    if (!steps) throw new Error(`No scene "${scene}" in the script`);
    const first = from ? steps.findIndex((s) => 'line' in s && s.line === from) : 0;
    if (first < 0) throw new Error(`Scene "${scene}" has no line "${from}"`);
    let t = 0;
    for (const step of steps.slice(first)) {
      if ('wait' in step) t += step.wait;
      else if ('event' in step) this.starts.set(step.event, t);
      else {
        const line = script.lines.find((l) => l.id === step.line);
        if (!line) throw new Error(`Scene "${scene}" names the line "${step.line}", which does not exist`);
        this.starts.set(line.id, t);
        this.words.set(line.id, line.words ?? []);
        t += line.duration;
        this.ends.set(line.id, t);
      }
    }
    this.length = t;
  }

  /** Start of a line, or the moment of an event. */
  at(id: string): number {
    const t = this.starts.get(id);
    if (t === undefined) throw new Error(`Scene "${this.scene}" has no line or event "${id}"`);
    return t;
  }

  end(id: string): number {
    const t = this.ends.get(id);
    if (t === undefined) throw new Error(`Scene "${this.scene}" has no line "${id}"`);
    return t;
  }

  /** Start of a word inside a line. Without word timings, `share` of the line's length stands in. */
  word(id: string, word: string, share: number): number {
    const said = this.words.get(id)?.find(([w]) => w.toLowerCase().replace(/[^a-z']/g, '') === word.toLowerCase());
    return this.at(id) + (said ? said[1] : (this.end(id) - this.at(id)) * share);
  }
}
