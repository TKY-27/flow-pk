import * as M from '../core/exact';
import type { HuntSnapshot } from '../sim/pursuit/contract';
import type { Hunt } from '../sim/pursuit/hunt';
import { DT } from '../sim/contract';
import { clamp, clamp01, dist, distH, len, lenH, lerp, mad, norm, v3, wrapAngle, yawOf, type V3 } from '../sim/vec';
import type { Course } from './course';

export interface HelicopterSnapshot {
  /** Between the skids, at their soles. */
  position: V3;
  velocity: V3;
  yaw: number;
  pitch: number;
  roll: number;
  /** Angle of the main rotor, radians. */
  rotor: number;
  /** 0..1, how hard the rotor works. For the sound and the wash. */
  load: number;
  /** 0..1, a closed cabin around the ear. Only the extraction sets it. */
  cabin?: number;
  phase: Phase;
}
type Phase = HuntSnapshot['helicopter']['state'] | 'lifting';

const G = 9.81;
/** Seconds the director allows between "landing" and "waiting". */
const DESCENT = 8;
/** Seconds from the start of the turn until the pilot says "Breaking off". Until then he believes in his roof. */
export const BREAK_OFF = 6.5;

/**
 * Gaivota. The hunt decides what the pilot does; this flies it: a point mass with limits of acceleration, whose
 * attitude follows from the force the rotor has to give. Part of the fixed step, so replays have it in the same place.
 */
export class Helicopter {
  readonly position: V3;
  readonly velocity: V3 = v3();
  private yaw: number;
  private pitch = 0;
  private roll = 0;
  private rotor = 0;
  private load = 0.5;
  private phase: Phase = 'inbound';
  private clock = 0;
  private from: { p: V3; v: V3; yaw: number; turn: number } = { p: v3(), v: v3(), yaw: 0, turn: 0 };

  constructor(private readonly hunt: Hunt, private readonly course: Course) {
    // It comes from its base over the sea, south-east of the city.
    const { at } = course.sites[0]!;
    this.position = v3(at.x + 520, at.y + 120, at.z + 900);
    this.yaw = yawOf(v3(-520, 0, -900));
  }

  step(): void {
    const { hunt, course } = this;
    const first = course.sites[0]!.at;
    const last = course.sites[course.sites.length - 1]!.at;
    const state: Phase = hunt.outcome === 'extracted' ? 'lifting' : hunt.helicopter.state;
    if (state !== this.phase) {
      this.phase = state;
      this.clock = 0;
      // The pilot sits on the right and pulls the runner in by that door, so the right side comes round to them.
      const { x, z } = hunt.player.position;
      const beside = yawOf(v3(x - last.x, 0, z - last.z)) + Math.PI / 2;
      this.from = { p: { ...this.position }, v: { ...this.velocity }, yaw: this.yaw, turn: wrapAngle(beside - this.yaw) };
    }
    this.clock += DT;
    this.rotor = (this.rotor + 40.1 * DT) % (2 * Math.PI);
    const runner = hunt.player.position;
    switch (state) {
      case 'inbound':
        this.approach(first, runner);
        break;
      case 'waved-off':
        // He comes in over his roof until the laser is on him, where the runner cannot miss him. Then hard left, away from
        // the rifle, belly to the roof he wanted.
        if (this.clock < BREAK_OFF) this.seek(v3(first.x + 5, first.y + 13, first.z + 3), 16, 4.5, first);
        else if (this.clock < BREAK_OFF + 5) this.seek(v3(first.x + 220, first.y + 55, first.z + 290), 58, 9, null);
        else this.seek(v3(last.x + 220, last.y + 90, last.z - 60), 58, 9, null);
        break;
      case 'holding': {
        const near = distH(runner, last) < 170;
        const a = this.clock * (near ? 0.22 : 0.14);
        const r = near ? 58 : 130;
        this.seek(v3(last.x + M.cos(a) * r, last.y + (near ? 26 : 52), last.z + M.sin(a) * r), near ? 20 : 28, 5, near ? last : null);
        break;
      }
      case 'landing':
        this.descend(last);
        break;
      case 'waiting':
        Object.assign(this.position, last);
        Object.assign(this.velocity, v3());
        this.attitude(v3(), null, 0);
        this.load += (0.35 - this.load) * DT * 0.8;
        break;
      case 'gone':
      case 'lifting': {
        // Straight up first, then away over the water.
        const t = this.clock;
        const run = Math.max(0, t - 2.5);
        this.seek(v3(last.x + 9 * run * run, last.y + Math.min(70, 2 + 6 * t), last.z + 7 * run * run), 45, 4, null);
        break;
      }
    }
  }

  /** Over the rail yard from the east. He times it by the runner, and waits off the roof until there is somebody to take. */
  private approach(pad: V3, runner: V3): void {
    const away = clamp((distH(runner, pad) - 60) * 2.6, 70, 1000);
    const from = norm(v3(0.86, 0, 0.5));
    this.seek(v3(pad.x + from.x * away, pad.y + lerp(24, 110, clamp01(away / 600)), pad.z + from.z * away), 46, 4, pad);
  }

  /** Flies towards a point. `face` keeps the nose on something while hovering. */
  private seek(to: V3, top: number, limit: number, face: V3 | null): void {
    const p = this.position;
    const v = this.velocity;
    const d = v3(to.x - p.x, to.y - p.y, to.z - p.z);
    // Speed from which it can still stop at the point.
    const want = Math.min(top, Math.sqrt(1.1 * limit * lenH(d)));
    const dir = norm(v3(d.x, 0, d.z));
    const ax = (dir.x * want - v.x) * 1.1;
    const az = (dir.z * want - v.z) * 1.1;
    const k = Math.min(1, limit / Math.max(1e-6, Math.hypot(ax, az)));
    const vy = clamp(d.y * 0.5, -5.5, 7);
    const a = v3(ax * k, clamp((vy - v.y) * 1.2, -3, 3.5), az * k);
    Object.assign(v, mad(v, a, DT));
    Object.assign(p, mad(p, v, DT));
    this.attitude(a, face, 1);
    const pull = Math.hypot(a.x, a.y + G, a.z) / G;
    this.load += (clamp01((pull - 0.75) * 1.1 + 0.25) - this.load) * DT * 2.5;
  }

  /** The last 8 seconds onto a roof: starts as it flies, ends without speed. */
  private descend(pad: V3): void {
    const t = Math.min(1, this.clock / DESCENT);
    const { p, v } = this.from;
    // Cubic Hermite with no speed at the end. The way is covered before the height, so that it comes in over the parapet.
    const along = (s: number, k: 'x' | 'y' | 'z', T: number): number => pad[k] + (p[k] - pad[k]) * (2 * s ** 3 - 3 * s ** 2 + 1) + v[k] * T * (s ** 3 - 2 * s ** 2 + s);
    const s = Math.min(1, t * 1.18);
    const next = v3(along(s, 'x', DESCENT / 1.18), Math.max(pad.y, along(t, 'y', DESCENT)), along(s, 'z', DESCENT / 1.18));
    const speed = v3((next.x - this.position.x) / DT, (next.y - this.position.y) / DT, (next.z - this.position.z) / DT);
    const a = v3(clamp((speed.x - this.velocity.x) / DT, -6, 6), clamp((speed.y - this.velocity.y) / DT, -4, 4), clamp((speed.z - this.velocity.z) / DT, -6, 6));
    Object.assign(this.position, next);
    Object.assign(this.velocity, speed);
    this.attitude(a, null, 1 - t);
    const w = Math.min(1, t / 0.9);
    this.yaw = this.from.yaw + this.from.turn * w * w * (3 - 2 * w);
    this.load += (0.85 - this.load) * DT * 1.5;
  }

  /** Thrust points where the force has to go: nose down to speed up, roll into a turn. */
  private attitude(a: V3, face: V3 | null, level: number): void {
    const v = this.velocity;
    const speed = lenH(v);
    const wanted = face && speed < 16 ? yawOf(v3(face.x - this.position.x, 0, face.z - this.position.z)) : speed > 4 ? yawOf(v) : this.yaw;
    this.yaw += clamp(wrapAngle(wanted - this.yaw), -0.7, 0.7) * DT * 1.6;
    const fx = a.x + v.x * 0.085;
    const fz = a.z + v.z * 0.085;
    const s = M.sin(this.yaw);
    const c = M.cos(this.yaw);
    const ease = 1 - M.exp(-DT * 3.2);
    this.pitch += (clamp(-M.atan2(-s * fx - c * fz, G + a.y), -0.42, 0.42) * level - this.pitch) * ease;
    this.roll += (clamp(M.atan2(c * fx - s * fz, G + a.y), -1.05, 1.05) * level - this.roll) * ease;
  }

  /** Wind of the rotor at a point, m/s: down underneath, outwards along the roof. */
  wash(p: V3): V3 {
    const at = this.position;
    const d = v3(p.x - at.x, 0, p.z - at.z);
    const r = len(d);
    const height = Math.max(0, at.y - p.y);
    const force = this.load * 17 * M.exp(-height / 16) * M.exp(-((r / 17) ** 2));
    return force < 0.05 ? v3() : mad(v3(0, -force * 0.4 * clamp01(height / 3), 0), norm(d, v3(1, 0, 0)), force * clamp01(r / 4));
  }

  /** Metres to a point, for the sound and the pilot's eyes. */
  distance(p: V3): number {
    return dist(this.position, p);
  }

  snapshot(): HelicopterSnapshot {
    return { position: { ...this.position }, velocity: { ...this.velocity }, yaw: this.yaw, pitch: this.pitch, roll: this.roll, rotor: this.rotor, load: this.load, phase: this.phase };
  }
}
