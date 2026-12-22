import type { V3 } from '../vec';
import type { HuntEvent, Pool, Voice } from './contract';

/**
 * Nobody says anything that is not true. A caller passes the lines that fit the situation and a test of the reason
 * behind them; while the line may still be waiting to be played the test is repeated, and a failure recalls it.
 */

/** Seconds before a pool may speak again, from the `cd` keys of docs/story/lines. */
const REST: Partial<Record<Pool, number>> = {
  last_seen: 12, heading: 25, net_state: 20, doors_ambient: 90, patrol: 60, spot: 8, chase: 9, stairs: 10, gap: 12, flank: 14, ahead: 20,
  fire_warning: 0, reload: 10, hold_fire: 20, lost: 10, search: 14, give_up: 20, colleague_down: 15, self_down: 15, foam_out: 15,
  marksman_radio: 15, kestrel_radio: 15, shot_at: 25, lost_them: 45, marksman: 30, drone: 45, foam: 60, to_units: 45, regret_shots: 120,
  lost_sight: 100, standing_still: 100, marksman_near: 120,
};
const ONCE: ReadonlySet<Pool> = new Set(['first_sighting', 'weapon', 'caught', 'fell', 'too_late']);
/** Seconds during which a line may still be waiting for a free channel. */
const PENDING = 2;

interface Speaker {
  id: number;
  voice: Voice;
  com: V3;
}

export class Speech {
  private readonly last = new Map<Pool, number>();
  private readonly pending: { id: number; until: number; holds: () => boolean }[] = [];
  private next = 1;
  private lastBy = new Map<number, number>();

  constructor(private readonly events: () => HuntEvent[]) {}

  /** Whether the pool is rested. Lets callers skip work. */
  ready(pool: Pool, tick: number): boolean {
    const at = this.last.get(pool);
    return at === undefined || (!ONCE.has(pool) && tick - at >= (REST[pool] ?? 10) * 120);
  }

  say(tick: number, pool: Pool, by: Speaker | 'net' | 'handler' | 'pilot' | 'controller' | 'mk' | 'kp', lines: string[], holds: () => boolean): boolean {
    if (lines.length === 0 || !this.ready(pool, tick) || !holds()) return false;
    const unit = typeof by === 'string' ? null : by;
    // One mouth, one thing at a time.
    if (unit && tick - (this.lastBy.get(unit.id) ?? -1e9) < 2.5 * 120 && pool !== 'fire_warning') return false;
    if (unit) this.lastBy.set(unit.id, tick);
    this.last.set(pool, tick);
    const id = this.next++;
    const voice = typeof by === 'string' ? by : by.voice;
    this.events().push({ type: 'speech', tick, id, pool, voice, lines, unit: unit ? unit.id : null, at: unit ? { ...unit.com } : null });
    this.pending.push({ id, until: tick + PENDING * 120, holds });
    return true;
  }

  step(tick: number): void {
    if (tick % 12 !== 0) return;
    for (let i = this.pending.length - 1; i >= 0; i--) {
      const p = this.pending[i]!;
      if (p.holds() && tick < p.until) continue;
      if (tick < p.until) this.events().push({ type: 'speech-void', tick, id: p.id });
      this.pending.splice(i, 1);
    }
  }
}
