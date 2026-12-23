import { type Bindings as KeyMap, InputDevices } from '../core/input';
import type { InputFrame } from '../sim/contract';
import type { ActionFrame } from '../sim/pursuit/contract';
import type { Bindings } from '../ui/bindings';
import { stickResponse } from '../ui/screens';
import type { Settings } from '../ui/settings';

const MOUSE = 0.0022;
const STICK = { yaw: 3.6, pitch: 2.3 };

/** The choices of the controls screen in the words of the input layer. */
export function keyMap({ desk, pad }: Bindings): KeyMap {
  const on = (a: keyof Bindings['desk']): string[] => [desk[a], pad[a] === null ? null : `Pad${pad[a]}`].filter((k): k is string => k !== null);
  return {
    forward: on('forward'), back: on('back'), left: on('left'), right: on('right'), jump: on('up'), crouch: on('down'),
    attack: on('attack'), restart: on('restart'), pause: on('pause'),
  };
}

/** The player's devices as the frames the simulation takes. */
export class Controls {
  readonly devices: InputDevices;
  /** Share of the look speed left near a target, for sticks only. */
  private drag = 1;

  constructor(target: HTMLElement) {
    this.devices = new InputDevices(target);
    this.devices.active = false;
  }

  apply(s: Settings): void {
    const { state } = this.devices;
    state.bindings = keyMap(s.bindings);
    const shape = (t: number): number => stickResponse(t, s.curve);
    Object.assign(state.settings, {
      mouse: MOUSE * s.mouseSensitivity, padYaw: STICK.yaw * s.stickSensitivity, padPitch: STICK.pitch * s.stickSensitivity,
      invertY: s.invertMouse, invertPad: s.invertStick, toggleCrouch: s.crouch === 'toggle',
      look: { ...state.settings.look, shape },
    });
    this.sticks = { yaw: state.settings.padYaw, pitch: state.settings.padPitch };
  }
  private sticks: { yaw: number; pitch: number } = STICK;

  set active(on: boolean) {
    this.devices.active = on;
    if (!on) this.devices.state.releaseAll();
  }
  get active(): boolean {
    return this.devices.active;
  }

  face(yaw: number, pitch = 0): void {
    this.devices.state.yaw = yaw;
    this.devices.state.pitch = pitch;
  }

  /** `near` 0..1 says how close the view is to a target while the gun is up. */
  assist(near: number, strength: Settings['aimAssist']): void {
    this.drag = 1 - near * { off: 0, light: 0.45, full: 0.7 }[strength];
    Object.assign(this.devices.state.settings, { padYaw: this.sticks.yaw * this.drag, padPitch: this.sticks.pitch * this.drag });
  }

  /** The frames for the next tick. */
  frame(dt: number): { input: InputFrame; action: ActionFrame } {
    const { state } = this.devices;
    const attack = state.held('attack');
    return { input: state.frame(dt), action: { attack } };
  }

  dispose(): void {
    this.devices.dispose();
  }
}
