/**
 * Keyboard, mouse and gamepad turned into one control frame per tick. Everything is remappable.
 * The simulation's `InputFrame` has the same shape as `ControlFrame`, so frames can be passed on directly.
 */
export type Action =
  | 'forward' | 'back' | 'left' | 'right'
  | 'jump' | 'crouch' | 'sprint' | 'walk'
  | 'attack' | 'strike' | 'interact' | 'focus' | 'lookBack' | 'drop' | 'restart' | 'pause';

export interface ControlFrame {
  moveX: number;
  moveY: number;
  yaw: number;
  pitch: number;
  jump: boolean;
  crouch: boolean;
  sprint: boolean;
  /** Look over the shoulder, radians to the left of `yaw`. */
  glance: number;
}

/** Inputs are `KeyboardEvent.code`, `Mouse0`..`Mouse4`, or `Pad0`..`Pad16` in the standard gamepad layout. */
export type Bindings = Record<Action, string[]>;

export const DEFAULT_BINDINGS: Bindings = {
  forward: ['KeyW', 'ArrowUp'],
  back: ['KeyS', 'ArrowDown'],
  left: ['KeyA', 'ArrowLeft'],
  right: ['KeyD', 'ArrowRight'],
  jump: ['Space', 'Pad0'],
  crouch: ['KeyC', 'ControlLeft', 'Pad1', 'Pad5'],
  sprint: ['ShiftLeft', 'ShiftRight', 'Pad10', 'Pad7'],
  walk: ['AltLeft'],
  attack: ['Mouse0', 'Pad2'],
  strike: ['KeyF'],
  interact: ['KeyE', 'Pad3'],
  focus: ['KeyQ', 'Mouse2', 'Pad4'],
  lookBack: ['KeyV', 'Mouse1', 'Pad11'],
  drop: ['KeyG', 'Pad13'],
  restart: ['KeyR', 'Pad8'],
  pause: ['Escape', 'Pad9'],
};

export interface StickCurve {
  /** Deflection below which the stick is at rest. */
  inner: number;
  /** Deflection that already counts as full. */
  outer: number;
  /** 1 is linear, 2 gives fine control near the centre. */
  power: number;
  /** Response of the travel between `inner` and `outer`, 0..1, instead of `power`. */
  shape?: (travel: number) => number;
}

export interface InputSettings {
  /** Radians of turn per pixel of mouse travel. */
  mouse: number;
  /** Radians per second at full stick deflection. */
  padYaw: number;
  padPitch: number;
  /** Mouse, and the look stick, each on its own. */
  invertY: boolean;
  invertPad: boolean;
  move: StickCurve;
  look: StickCurve;
  toggleCrouch: boolean;
  toggleSprint: boolean;
}

export const DEFAULT_SETTINGS: InputSettings = {
  mouse: 0.0022,
  padYaw: 3.6,
  padPitch: 2.3,
  invertY: false,
  invertPad: false,
  move: { inner: 0.14, outer: 0.92, power: 1.15 },
  look: { inner: 0.1, outer: 0.95, power: 1.9 },
  toggleCrouch: false,
  toggleSprint: false,
};

/**
 * Applies a radial dead zone and response curve. Working on the length keeps every direction equal, where
 * separate dead zones per axis would pull the stick towards the four main directions.
 */
export function shapeStick(x: number, y: number, curve: StickCurve): { x: number; y: number } {
  const length = Math.hypot(x, y);
  if (!(length > curve.inner)) return { x: 0, y: 0 };
  const t = Math.min(1, (length - curve.inner) / (curve.outer - curve.inner));
  const scale = (curve.shape?.(t) ?? t ** curve.power) / length;
  return { x: x * scale, y: y * scale };
}

const MAX_PITCH = 1.53;

/** How far round a look back goes before the mouse adjusts it. */
const BACK = 2.45;

/** Combines the state of all devices. Pure, so bindings and curves can be tested without a browser. */
export class ControlState {
  bindings: Bindings = structuredClone(DEFAULT_BINDINGS);
  settings: InputSettings = structuredClone(DEFAULT_SETTINGS);
  yaw = 0;
  /** The look back while it is held, and the shoulder it goes over: the side of the last turn. */
  private glance = BACK;
  private side: -1 | 1 = 1;
  pitch = 0;
  private readonly down = new Set<string>();
  /** Pressed since the last frame was taken, so a tap shorter than a tick still counts. */
  private readonly tapped = new Set<string>();
  private readonly toggled = new Map<Action, boolean>();
  private padMove = { x: 0, y: 0 };
  private padLook = { x: 0, y: 0 };
  /** Which kind of device was used last, for button prompts. */
  device: 'keyboard' | 'gamepad' = 'keyboard';

  press(code: string): void {
    if (this.down.has(code)) return;
    this.down.add(code);
    this.tapped.add(code);
    this.device = code.startsWith('Pad') ? 'gamepad' : 'keyboard';
    for (const action of ['crouch', 'sprint'] as const) {
      if (this.bindings[action].includes(code)) this.toggled.set(action, !this.toggled.get(action));
    }
  }
  release(code: string): void {
    this.down.delete(code);
  }
  /** Focus was lost: nothing is held any more. */
  releaseAll(): void {
    this.down.clear();
    this.tapped.clear();
    this.toggled.clear();
    this.padMove = { x: 0, y: 0 };
    this.padLook = { x: 0, y: 0 };
  }

  turn(dx: number, dy: number): void {
    if (this.held('lookBack')) this.glance = Math.max(-2.7, Math.min(2.7, this.glance - dx));
    else {
      this.yaw -= dx;
      if (Math.abs(dx) > 0.002) this.side = dx > 0 ? -1 : 1;
      this.glance = this.side * BACK;
    }
    this.pitch = Math.max(-MAX_PITCH, Math.min(MAX_PITCH, this.pitch - dy));
  }
  mouse(dx: number, dy: number): void {
    const { mouse, invertY } = this.settings;
    this.turn(dx * mouse, dy * (invertY ? -mouse : mouse));
  }

  /** Raw stick axes in the standard layout: x right, y down. */
  sticks(lx: number, ly: number, rx: number, ry: number): void {
    this.padMove = shapeStick(lx, -ly, this.settings.move);
    this.padLook = shapeStick(rx, ry, this.settings.look);
    if (this.padMove.x || this.padMove.y || this.padLook.x || this.padLook.y) this.device = 'gamepad';
  }

  held(action: Action): boolean {
    return this.bindings[action].some((code) => this.down.has(code) || this.tapped.has(code));
  }

  /** The control frame for the next `dt` seconds. */
  frame(dt: number): ControlFrame {
    const { settings } = this;
    this.turn(this.padLook.x * settings.padYaw * dt, this.padLook.y * settings.padPitch * (settings.invertPad ? -dt : dt));
    const on = (a: Action): number => (this.held(a) ? 1 : 0);
    let x = on('right') - on('left') + this.padMove.x;
    let y = on('forward') - on('back') + this.padMove.y;
    const length = Math.hypot(x, y);
    const top = this.held('walk') ? 0.5 : 1;
    if (length > top) {
      x *= top / length;
      y *= top / length;
    }
    const button = (action: 'crouch' | 'sprint', toggle: boolean): boolean => (toggle ? this.toggled.get(action) === true : this.held(action));
    const out = {
      moveX: x,
      moveY: y,
      yaw: this.yaw,
      pitch: this.pitch,
      jump: this.held('jump'),
      crouch: button('crouch', settings.toggleCrouch),
      sprint: button('sprint', settings.toggleSprint),
      glance: this.held('lookBack') ? this.glance : 0,
    };
    this.tapped.clear();
    return out;
  }
}

/** Connects a `ControlState` to the browser's devices. */
export class InputDevices {
  readonly state = new ControlState();
  /** False while something else has the keys and the pointer, such as a menu. */
  active = true;
  private readonly abort = new AbortController();

  constructor(private readonly target: HTMLElement) {
    const { signal } = this.abort;
    const bound = (code: string): boolean => Object.values(this.state.bindings).some((list) => list.includes(code));
    addEventListener('keydown', (e) => {
      if (!this.active || e.repeat || !bound(e.code)) return;
      // Browser shortcuts stay with the browser, except for keys the game uses while it has the pointer.
      if (this.locked) e.preventDefault();
      this.state.press(e.code);
    }, { signal });
    addEventListener('keyup', (e) => this.state.release(e.code), { signal });
    addEventListener('mousedown', (e) => this.locked && this.state.press(`Mouse${e.button}`), { signal });
    addEventListener('mouseup', (e) => this.state.release(`Mouse${e.button}`), { signal });
    addEventListener('mousemove', (e) => this.locked && this.state.mouse(e.movementX, e.movementY), { signal });
    addEventListener('contextmenu', (e) => this.locked && e.preventDefault(), { signal });
    addEventListener('blur', () => this.state.releaseAll(), { signal });
    document.addEventListener('pointerlockchange', () => !this.locked && this.state.releaseAll(), { signal });
    target.addEventListener('click', () => this.active && void this.capture(), { signal });
  }

  get locked(): boolean {
    return document.pointerLockElement === this.target;
  }

  /** Takes the pointer. Raw movement is asked for first, because system acceleration ruins aim. */
  async capture(): Promise<void> {
    try {
      await this.target.requestPointerLock({ unadjustedMovement: true });
    } catch {
      await this.target.requestPointerLock();
    }
  }

  /** Call once per displayed frame, before the ticks of that frame. */
  poll(): void {
    if (!this.active) return;
    const pad = navigator.getGamepads().find((p) => p?.connected && p.mapping === 'standard');
    if (!pad) return;
    this.state.sticks(pad.axes[0] ?? 0, pad.axes[1] ?? 0, pad.axes[2] ?? 0, pad.axes[3] ?? 0);
    pad.buttons.forEach((button, i) => {
      // Triggers report travel; a third of the way down counts as pressed.
      if (button.pressed || button.value > 0.35) this.state.press(`Pad${i}`);
      else this.state.release(`Pad${i}`);
    });
  }

  dispose(): void {
    this.abort.abort();
  }
}
