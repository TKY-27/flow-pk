import { padKind, type Device } from './glyphs';

export type NavKey = 'up' | 'down' | 'left' | 'right' | 'choose' | 'back' | 'previous' | 'next' | 'reset';

const KEYS: Record<string, NavKey> = {
  ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', KeyW: 'up', KeyS: 'down', KeyA: 'left', KeyD: 'right',
  Enter: 'choose', Space: 'choose', Escape: 'back', Backspace: 'back', KeyQ: 'previous', KeyE: 'next', KeyR: 'reset',
};
const PAD: Partial<Record<number, NavKey>> = { 0: 'choose', 1: 'back', 3: 'reset', 4: 'previous', 5: 'next', 9: 'back', 12: 'up', 13: 'down', 14: 'left', 15: 'right' };
const REPEATS: ReadonlySet<NavKey> = new Set(['up', 'down', 'left', 'right']);

/**
 * Turns keyboard and pad input into steps through a menu, and notices which device the player is holding.
 * The pad is polled from the frame loop; the browser has no events for it.
 */
export class Nav {
  device: Device = 'desk';
  /** The pad as last read, for rebinding. */
  pressed: readonly number[] = [];
  private repeat: { key: NavKey; at: number } | null = null;
  private wasPressed: ReadonlySet<number> = new Set();
  private readonly off = new AbortController();

  constructor(
    private readonly active: () => boolean,
    private readonly step: (key: NavKey) => void,
    private readonly deviceChanged: () => void,
  ) {
    const signal = this.off.signal;
    addEventListener('keydown', (e) => this.keydown(e), { signal });
    for (const type of ['pointermove', 'pointerdown'] as const)
      addEventListener(type, (e) => { if (e.pointerType === 'mouse' && (e.movementX || e.movementY || type === 'pointerdown')) this.use('desk'); }, { signal });
  }

  private use(device: Device): void {
    if (device === this.device) return;
    this.device = device;
    this.deviceChanged();
  }

  private keydown(e: KeyboardEvent): void {
    this.use('desk');
    if (!this.active() || e.ctrlKey || e.metaKey || e.altKey) return;
    const key = KEYS[e.code];
    if (!key || (e.repeat && !REPEATS.has(key))) return;
    e.preventDefault();
    this.step(key);
  }

  /** Buttons that went down since the last call. */
  poll(now: number): number[] {
    const pad = navigator.getGamepads().find((p) => p?.connected && p.mapping === 'standard');
    if (!pad) {
      this.wasPressed = new Set();
      this.pressed = [];
      return [];
    }
    const down = pad.buttons.flatMap((b, i) => (b.pressed || b.value > 0.5 ? [i] : []));
    const fresh = down.filter((i) => !this.wasPressed.has(i));
    this.wasPressed = new Set(down);
    this.pressed = down;
    const [x = 0, y = 0] = pad.axes;
    if (fresh.length || Math.hypot(x, y) > 0.5) this.use(padKind(pad.id));
    if (!this.active()) return fresh;

    for (const i of fresh) {
      const key = PAD[i];
      if (key && !REPEATS.has(key)) this.step(key);
    }
    const held: NavKey | null =
      down.includes(12) || y < -0.55 ? 'up' : down.includes(13) || y > 0.55 ? 'down' : down.includes(14) || x < -0.55 ? 'left' : down.includes(15) || x > 0.55 ? 'right' : null;
    if (!held) this.repeat = null;
    else if (this.repeat?.key !== held) {
      this.repeat = { key: held, at: now + 380 };
      this.step(held);
    } else if (now >= this.repeat.at) {
      this.repeat.at = now + 90;
      this.step(held);
    }
    return fresh;
  }

  dispose(): void {
    this.off.abort();
  }
}
