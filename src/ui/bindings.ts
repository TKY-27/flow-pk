/** What a player can put on a key. The order is the order of the controls screen. */
export const ACTIONS = [
  'forward', 'back', 'left', 'right', 'up', 'down', 'attack', 'view', 'restart', 'pause',
] as const;
export type Action = (typeof ACTIONS)[number];

/** Moving and looking with a pad always use the sticks; only these have a button. */
export const PAD_ACTIONS: readonly Action[] = ACTIONS.filter((a) => !['forward', 'back', 'left', 'right'].includes(a));

/**
 * `desk` holds `KeyboardEvent.code` or `Mouse0`..`Mouse4`; `pad` holds the index of a button in the standard gamepad mapping.
 * Null means unbound.
 */
export interface Bindings {
  desk: Record<Action, string | null>;
  pad: Record<Action, number | null>;
}

export const DEFAULT_BINDINGS: Readonly<Bindings> = {
  desk: {
    forward: 'KeyW', back: 'KeyS', left: 'KeyA', right: 'KeyD', up: 'Space', down: 'ShiftLeft',
    attack: 'Mouse0', view: 'KeyV', restart: 'KeyR', pause: 'Escape',
  },
  pad: {
    forward: null, back: null, left: null, right: null, up: 0, down: 1,
    attack: 7, view: 3, restart: 8, pause: 9,
  },
};

const isDesk = (v: unknown): v is string | null => v === null || (typeof v === 'string' && /^[A-Za-z0-9]{1,24}$/.test(v));
const isPad = (v: unknown): v is number | null => v === null || (Number.isInteger(v) && (v as number) >= 0 && (v as number) <= 16);

export function readBindings(stored: unknown): Bindings {
  const out = structuredClone(DEFAULT_BINDINGS) as Bindings;
  const from = (typeof stored === 'object' && stored !== null ? stored : {}) as { desk?: Record<string, unknown>; pad?: Record<string, unknown> };
  for (const a of ACTIONS) {
    const d = from.desk?.[a], p = from.pad?.[a];
    if (isDesk(d)) out.desk[a] = d;
    if (isPad(p) && PAD_ACTIONS.includes(a)) out.pad[a] = p;
  }
  // Kept from before there were two views: a key the player has given to something else stays with it.
  if (from.desk?.view === undefined && ACTIONS.some((a) => a !== 'view' && out.desk[a] === out.desk.view)) out.desk.view = null;
  if (from.pad?.view === undefined && ACTIONS.some((a) => a !== 'view' && out.pad[a] === out.pad.view)) out.pad.view = null;
  // Without a way to pause there is no way back to this screen.
  out.desk.pause ??= DEFAULT_BINDINGS.desk.pause;
  out.pad.pause ??= DEFAULT_BINDINGS.pad.pause;
  return out;
}

/** Binds an action and returns the one that lost its key to it, if any. */
export function bind<D extends 'desk' | 'pad'>(b: Bindings, device: D, action: Action, input: NonNullable<Bindings[D][Action]>): Action | null {
  const table = b[device] as Record<Action, string | number | null>;
  const loser = ACTIONS.find((a) => a !== action && table[a] === input) ?? null;
  // Swapping keeps every action reachable, which matters most for `pause`.
  if (loser) table[loser] = table[action];
  table[action] = input;
  return loser;
}
