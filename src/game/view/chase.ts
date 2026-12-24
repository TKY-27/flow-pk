/** The picture from behind the runner's shoulder. It follows the body and the look of the player and changes nothing in the run. */
import * as THREE from 'three/webgpu';
import type { CollisionWorld } from '../../sim/collision';
import type { PlayerSnapshot } from '../../sim/contract';
import { mad, v3, type V3 } from '../../sim/vec';

/** Metres from the neck, which the camera turns about: behind, to the right, above. */
const ARM = { back: 4.5, right: 0.6, up: 0.1 } as const;
/** The neck over the middle of the body. */
const NECK = 0.55;
/** Room the lens keeps to walls. */
const RADIUS = 0.18;
/** Where else it may go when something stands behind the shoulder: right 1 to left −1, and radians higher. The first with room enough is taken. */
const WAYS = [[1, 0], [1, 0.25], [1, 0.5], [0, 0.25], [-1, 0], [-1, 0.25], [0, 0.8], [0, 1.15]] as const;
const ENOUGH = 0.9;
/** The room asked for when choosing, so that it moves before something is in the way. */
const WIDE = 0.4;
/** Radians by which it looks further down than the player, so that the feet and where they land are in the picture. */
const TIP = 0.16;
/** Seconds between the eyes and the end of the arm. */
const GO = 0.55;
/** Metres behind the neck: nearer than the first the picture is that of the eyes, because a head would fill it. */
const CLOSE = [0.3, 1.3] as const;

const smooth = (x: number): number => {
  const t = Math.min(1, Math.max(0, x));
  return t * t * (3 - 2 * t);
};

export class Chase {
  /** 0 in the runner's eyes, 1 at the end of the arm, between the two while the view changes. */
  out = 0;
  /** Share of the arm that walls leave, the shoulder it goes over, and how much higher it stands. */
  private room = 1;
  private side = 1;
  private lift = 0;
  /** Height of the neck, calmer than the body's. */
  private height: number | null = null;
  private readonly at = new THREE.Vector3();
  private readonly turn = new THREE.Quaternion();

  /**
   * `camera` stands in the runner's eyes and is taken from there. `cut` changes the view at once.
   * Returns whether the runner's own head belongs in the picture.
   */
  update(camera: THREE.PerspectiveCamera, s: PlayerSnapshot, world: CollisionWorld, dt: number, on: boolean, cut: boolean): boolean {
    this.out = cut ? +on : Math.min(1, Math.max(0, this.out + (on ? dt : -dt) / GO));
    if (this.out === 0) {
      this.height = null;
      this.room = this.side = 1;
      this.lift = 0;
      return false;
    }
    const { com, viewYaw: yaw } = s;
    const pitch = s.viewPitch - TIP;
    // Steps and landings move the body, not the camera. In a long fall it keeps up.
    const neck = com.y + NECK;
    const last = this.height === null || Math.abs(this.height - neck) > 3 ? neck : this.height;
    this.height = Math.min(neck + 0.45, Math.max(neck - 0.45, last + (neck - last) * (1 - Math.exp(-11 * dt))));

    // Every leg of the way out starts from the middle of the body, which is never inside a wall.
    const pivot = mad(com, UP, reach(world, com, UP, this.height - com.y));
    const right = v3(Math.cos(yaw), 0, -Math.sin(yaw));
    const left = v3(-right.x, 0, -right.z);
    const beside = (side: number): number => side && Math.sign(side) * Math.min(Math.abs(side), reach(world, pivot, side > 0 ? right : left, ARM.right) / ARM.right);
    let most = -1;
    let way: readonly [number, number] = WAYS[0];
    for (const w of WAYS) {
      const { dir, length } = arm(yaw, pitch - w[1]);
      const from = mad(pivot, right, ARM.right * beside(w[0]));
      const far = reach(world, from, dir, length, WIDE);
      // Over an edge a parapet hides the body, however much room there is above it.
      const room = (far / length) * (world.clear(com, mad(from, dir, far)) ? 1 : 0.3);
      if (room > most + 0.1) [most, way] = [room, w];
      if (room > ENOUGH) break;
    }
    this.lift += (way[1] - this.lift) * (1 - Math.exp(-(way[1] > this.lift ? 9 : 3) * dt));
    this.side = beside(this.side + (way[0] - this.side) * (1 - Math.exp(-5 * dt)));
    const go = smooth(this.out);
    const shoulder = mad(pivot, right, ARM.right * this.side * go);
    const { dir, length } = arm(yaw, pitch - this.lift);
    this.room = give(this.room, reach(world, shoulder, dir, length) / length, dt);

    const end = mad(shoulder, dir, length * this.room * go);
    this.at.set(end.x, end.y, end.z);
    const far = smooth((length * this.room * go - CLOSE[0]) / (CLOSE[1] - CLOSE[0]));
    camera.position.lerp(this.at, far);
    camera.quaternion.slerp(this.turn.setFromEuler(euler.set(Math.max(-1.5, pitch - this.lift * 0.7), yaw, 0, 'YXZ')), Math.min(go, far));
    return far > 0.98;
  }
}

/** In at once, because a wall must never stand between; out again without haste. */
const give = (now: number, room: number, dt: number): number => (room < now ? room : now + (room - now) * (1 - Math.exp(-5 * dt)));

/** The way from the shoulder to the camera of somebody who looks along `yaw` and `pitch`. */
function arm(yaw: number, pitch: number): { dir: V3; length: number } {
  const p = Math.max(-1.45, pitch);
  const back = v3(Math.sin(yaw) * Math.cos(p) * ARM.back, ARM.up - Math.sin(p) * ARM.back, Math.cos(yaw) * Math.cos(p) * ARM.back);
  const length = Math.hypot(back.x, back.y, back.z);
  return { dir: v3(back.x / length, back.y / length, back.z / length), length };
}

/** Metres the lens gets from `from` along `dir`. */
function reach(world: CollisionWorld, from: V3, dir: V3, length: number, radius = RADIUS): number {
  if (length < 1e-3) return 0;
  return world.sweep(from, from, radius, { x: dir.x * length, y: dir.y * length, z: dir.z * length })?.dist ?? length;
}

const UP = v3(0, 1, 0);
const euler = new THREE.Euler();
