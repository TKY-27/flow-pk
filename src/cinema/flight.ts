/** A flight worked out before it is filmed: a machine of two tonnes on a marked way, leaning as the force on it demands. */
import type { V3 } from '../sim/vec';
import { along, alongPath, type Keys, type Path } from './operator';

export interface Attitude {
  position: V3;
  velocity: V3;
  yaw: number;
  /** Nose up and right side down are positive, as in `HelicopterSnapshot`. */
  pitch: number;
  roll: number;
  load: number;
}

const DT = 1 / 60;
const G = 9.81;

export class Flight {
  private readonly frames: Attitude[] = [];

  /** `standing` seconds of the start are spent on the skids. */
  constructor(way: Path, heading: Keys, seconds: number, standing = 0) {
    let p = alongPath(way, 0);
    let v: V3 = { x: 0, y: 0, z: 0 };
    let yaw = along(heading, 0);
    let turn = 0;
    let pitch = 0;
    let roll = 0;
    let load = 0.4;
    for (let i = 0; i <= Math.ceil(seconds / DT) + 1; i++) {
      const t = i * DT;
      this.frames.push({ position: p, velocity: v, yaw, pitch, roll, load });
      // Two hands and two feet chase the mark with about a second and a half of delay.
      const mark = alongPath(way, t);
      const pull = 3.2;
      const drag = 2 * Math.sqrt(pull) * 0.95;
      const a = { x: (mark.x - p.x) * pull - v.x * drag, y: (mark.y - p.y) * pull - v.y * drag, z: (mark.z - p.z) * pull - v.z * drag };
      v = { x: v.x + a.x * DT, y: v.y + a.y * DT, z: v.z + a.z * DT };
      p = { x: p.x + v.x * DT, y: p.y + v.y * DT, z: p.z + v.z * DT };
      turn += ((along(heading, t) - yaw) * 4 - turn * 3.8) * DT;
      yaw += turn * DT;
      const free = Math.min(1, Math.max(0, (t - standing) / 1.2));
      // Thrust has to carry the weight, the change of speed and the drag of the air.
      const fx = a.x + v.x * 0.075;
      const fz = a.z + v.z * 0.075;
      const s = Math.sin(yaw);
      const c = Math.cos(yaw);
      const ease = 1 - Math.exp(-DT * 2.6);
      pitch += (Math.max(-0.35, Math.min(0.35, -Math.atan2(-s * fx - c * fz, G + a.y))) * free - pitch) * ease;
      roll += (Math.max(-0.6, Math.min(0.6, Math.atan2(c * fx - s * fz, G + a.y))) * free - roll) * ease;
      load += (Math.min(1, 0.35 + 0.35 * free + (Math.hypot(a.x, a.y + G, a.z) / G - 1) * 0.9) - load) * ease;
    }
  }

  at(t: number): Attitude {
    const x = Math.min(Math.max(0, t / DT), this.frames.length - 1.001);
    const a = this.frames[Math.floor(x)]!;
    const b = this.frames[Math.floor(x) + 1]!;
    const s = x % 1;
    const m = (p: number, q: number): number => p + (q - p) * s;
    const mv = (p: V3, q: V3): V3 => ({ x: m(p.x, q.x), y: m(p.y, q.y), z: m(p.z, q.z) });
    return { position: mv(a.position, b.position), velocity: mv(a.velocity, b.velocity), yaw: m(a.yaw, b.yaw), pitch: m(a.pitch, b.pitch), roll: m(a.roll, b.roll), load: m(a.load, b.load) };
  }
}
