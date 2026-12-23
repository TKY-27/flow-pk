import * as M from '../../core/exact';
import type { Rng } from '../../core/rng';
import { DT } from '../contract';
import type { Player } from '../player';
import type { ActionFrame, GunSnapshot, HoldSnapshot, HuntEvent } from '../pursuit/contract';
import type { Rules } from '../pursuit/rules';
import { clamp, clamp01, lenH, lerp, v3, type V3 } from '../vec';

/**
 * Health of the runner. Movement knows only one number, `Player.condition`; this file is the only one that sets it.
 * Strength goes before life does: at half health the body already runs at three quarters of what it lost.
 */
export class Health {
  value = 1;
  private wait = 0;
  taken = 0;

  constructor(private readonly rules: Rules) {}

  get regenDelay(): number {
    return this.wait;
  }
  get dead(): boolean {
    return this.value <= 0;
  }
  hurt(amount: number): void {
    this.taken += Math.min(amount, this.value);
    this.value = Math.max(0, this.value - amount);
    this.wait = this.rules.regenDelay;
  }
  /** `calm` 0..1: a body that sprints for its life heals later than one that stands still. */
  step(player: Player, calm: number, open = false): void {
    if (this.dead) return;
    // Nobody recovers in full view. That needs a wall.
    if (open) this.wait = Math.max(this.wait, 0.5);
    else if (this.wait > 0) this.wait = Math.max(0, this.wait - DT * lerp(0.7, 1.25, calm));
    else this.value = Math.min(1, this.value + this.rules.regenRate * lerp(0.75, 1.2, calm) * DT);
    // The last sliver of health still runs: despair is not a wheelchair.
    const target = clamp01(0.12 + 0.88 * this.value ** 0.8);
    if (Math.abs(target - player.condition) > 0.002) player.condition = target;
  }
}

const CAPACITY = 8;
const CYCLE = 0.17;
const RELOAD = 1.9;

export interface Shot {
  muzzle: V3;
  yaw: number;
  pitch: number;
}

/** The handgun in the runner's hand. Small, loud, soon empty. */
export class RunnerGun {
  rounds = 0;
  spare = 0;
  held = false;
  raised = 0;
  private cooldown = 0;
  private reloading = 0;
  private trigger = false;
  /** Seconds for which a pulled trigger still waits for the gun to come up. */
  private pending = 0;
  /** Seconds for which the arms stay up after a shot. */
  private steady = 0;
  private readonly recoil = { yaw: 0, pitch: 0, vy: 0, vp: 0 };
  private readonly sway = { yaw: 0, pitch: 0 };
  private t: number;
  /** View kick, decays faster than the barrel settles. */
  readonly kick = { yaw: 0, pitch: 0 };

  constructor(private readonly rng: Rng) {
    this.t = rng.range(0, 100);
  }

  take(rounds: number): void {
    if (!this.held) {
      this.held = true;
      this.rounds = Math.min(CAPACITY, rounds);
      this.spare += Math.max(0, rounds - CAPACITY);
    } else this.spare += rounds;
  }

  /** Lets go of it. Returns the rounds that go with it. */
  release(): number {
    const n = this.rounds + this.spare;
    this.held = false;
    this.rounds = this.spare = this.raised = this.reloading = this.pending = 0;
    return n;
  }

  get aimOffset(): { yaw: number; pitch: number } {
    return { yaw: this.sway.yaw + this.recoil.yaw, pitch: this.sway.pitch + this.recoil.pitch };
  }

  snapshot(): GunSnapshot | null {
    return this.held ? { rounds: this.rounds, capacity: CAPACITY, spare: this.spare, reload: this.reloading > 0 ? 1 - this.reloading / RELOAD : 0, raised: this.raised } : null;
  }

  /** Returns a shot when the trigger breaks. `busy` hands cannot aim: they are holding a wall, a bar or a person. */
  step(player: Player, view: { yaw: number; pitch: number }, act: ActionFrame, suppression: number, busy: boolean, tick: number, events: HuntEvent[]): Shot | null {
    this.t += DT;
    const { recoil, sway, kick } = this;
    // Recoil is a push on a spring that the arms pull back.
    for (const [pos, vel] of [['yaw', 'vy'], ['pitch', 'vp']] as const) {
      const steady = lerp(0.6, 1, player.condition);
      recoil[vel] += (-recoil[pos] * 170 * steady - recoil[vel] * 19) * DT;
      recoil[pos] += recoil[vel] * DT;
      kick[pos] *= 1 - 7 * DT;
    }
    if (!this.held) return null;
    this.raised = clamp01(this.raised + ((act.aim || this.pending > 0 || this.steady > 0) && !busy && this.reloading <= 0 ? 4 : -6) * DT);

    // Breath moves the barrel slowly, a running body moves it fast, wounds and fear add tremor.
    const breath = 0.25 + 1.3 * player.exertion;
    const speed = lenH(player.velocity);
    const move = clamp(speed / 7, 0, 1.2);
    const tremor = (1 - player.condition) * 1.1 + suppression * 0.9;
    const hold = lerp(1, 0.38, this.raised);
    const rate = lerp(1.4, 3, player.exertion);
    sway.pitch = hold * (0.011 * breath * M.sin(this.t * rate) + 0.02 * move * M.sin(this.t * 9.3) + 0.006 * tremor * M.sin(this.t * 31.7));
    sway.yaw = hold * (0.007 * breath * M.sin(this.t * rate * 0.53 + 1) + 0.022 * move * M.sin(this.t * 4.65 + 0.6) + 0.006 * tremor * M.sin(this.t * 27.1 + 2));

    this.cooldown = Math.max(0, this.cooldown - DT);
    this.steady = Math.max(0, this.steady - DT);
    if (this.reloading > 0) {
      // Hands that are needed elsewhere keep the magazine where it was.
      if (!busy) this.reloading -= DT * lerp(0.7, 1, player.condition);
      if (this.reloading <= 0) {
        const n = Math.min(CAPACITY - this.rounds, this.spare);
        this.rounds += n;
        this.spare -= n;
        this.reloading = 0;
        events.push({ type: 'reload', tick, by: 'runner', phase: 'end' });
      }
      this.trigger = act.fire;
      return null;
    }
    if (act.reload && this.spare > 0 && this.rounds < CAPACITY) {
      this.reloading = RELOAD;
      events.push({ type: 'reload', tick, by: 'runner', phase: 'start' });
      return null;
    }
    if (act.fire && !this.trigger) this.pending = 0.6;
    this.trigger = act.fire;
    this.pending = busy ? 0 : Math.max(0, this.pending - DT);
    // It does not go off at the hip: it comes up, and then it is loud.
    if (this.pending <= 0 || this.raised < 0.55 || this.cooldown > 0) return null;
    this.pending = 0;
    this.steady = 0.5;
    if (this.rounds === 0) {
      events.push({ type: 'dry-fire', tick, by: 'runner' });
      return null;
    }
    this.rounds--;
    this.cooldown = CYCLE;
    const off = this.aimOffset;
    const e = player.eye;
    const yaw = view.yaw + off.yaw;
    const pitch = view.pitch + off.pitch;
    const f = v3(-M.sin(yaw) * M.cos(pitch), M.sin(pitch), -M.cos(yaw) * M.cos(pitch));
    const strong = lerp(1.25, 0.85, this.raised) * lerp(1.3, 1, player.condition);
    recoil.vp += this.rng.range(1.15, 1.5) * strong;
    recoil.vy += this.rng.range(-0.45, 0.55) * strong;
    kick.pitch += 0.016 * strong;
    kick.yaw += this.rng.range(-0.006, 0.006) * strong;
    return { muzzle: v3(e.x + f.x * 0.45, e.y + f.y * 0.45 - 0.1, e.z + f.z * 0.45), yaw, pitch };
  }
}

/** Seconds that the best struggle takes to break a fresh grip: long enough to be felt and read. */
const TEAR = 0.8;

/** Somebody's hands or a cable on the runner. Broken by the body, not by a meter that fills from button presses alone. */
export class Hold {
  grip = 1;
  secured = 0;
  /** Seconds since the hands closed. */
  time = 0;
  private lastYaw = 0;
  private lastSpeed = 0;
  /** Grip that blows have knocked loose and that is still slipping. */
  private owed = 0;

  constructor(
    readonly by: number,
    readonly kind: HoldSnapshot['kind'],
    public at: V3,
    private readonly strength: number,
    /** Where the runner was looking then. */
    readonly before = 0,
  ) {}

  /** An elbow, a shove. The fingers slip over the next moments, not at once. */
  blow(amount: number): void {
    this.owed += amount;
  }

  /**
   * One tick of struggling. `pull` is the runner's effort away from the holder, −1..1; turns, jumps and strikes jerk
   * the hold loose. Returns 'break' when it slips off, 'secured' when it is over.
   */
  step(rules: Rules, player: Player, pull: number, jerk: number, viewYaw: number, helpers: number): 'break' | 'secured' | null {
    this.time += DT;
    // Turning helps, shaking the mouse does not help more.
    const twist = Math.min(0.05, Math.abs(M.atan2(M.sin(viewYaw - this.lastYaw), M.cos(viewYaw - this.lastYaw))));
    const speed = lenH(player.velocity);
    const surge = Math.max(0, speed - this.lastSpeed);
    this.lastYaw = viewYaw;
    this.lastSpeed = speed;
    const power = rules.struggle * lerp(0.45, 1, player.condition);
    this.owed += ((Math.max(0, pull) * 0.4 + surge * 5) * DT + twist * 0.045 + jerk * 0.85) * (power / (this.strength * (1 + helpers * 0.45)));
    const slip = Math.min(this.owed, DT / TEAR);
    this.owed = Math.min(this.owed - slip, 0.35);
    this.grip -= slip;
    // Fresh hands find a better hold when nobody fights them.
    this.grip = Math.min(1, this.grip + 0.12 * DT);
    if (this.grip <= 0) return 'break';
    const down = player.mode === 'down' ? 1.8 : 1;
    this.secured += (DT / rules.secure) * (1 + helpers * 0.6) * down * lerp(0.4, 1, this.grip);
    return this.secured >= 1 ? 'secured' : null;
  }

  snapshot(): HoldSnapshot {
    return { by: this.by, kind: this.kind, at: { ...this.at }, grip: clamp01(this.grip), secured: clamp01(this.secured) };
  }
}
