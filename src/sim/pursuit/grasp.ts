import * as M from '../../core/exact';
import { DT } from '../contract';
import { clamp, distH, sub, wrapAngle, yawOf } from '../vec';
import type { Hunt } from './hunt';

export interface Look {
  yaw: number;
  pitch: number;
}

/** Seconds during which hands pull the runner round, and seconds in which the shoulders spring back afterwards. */
const ROUND = 0.7;
const BACK = 0.45;

/**
 * Hands that take hold of a runner pull shoulders and head round, face to face. So one sees who it is, stepping back
 * pulls away and a blow lands where one looks. When they let go, the runner comes back to the old direction.
 * Returns the view for the next tick, or null when nobody pulls. `most` is the fastest turn in radians per second.
 */
export function grasped(h: Hunt, view: Look, most = 7): Look | null {
  const hold = h.holds.find((x) => x.kind === 'grab');
  const toward = (yaw: number, pitch: number, pull: number): Look => {
    const step = (d: number): number => clamp(d * pull * DT, -most * DT, most * DT);
    return { yaw: view.yaw + step(wrapAngle(yaw - view.yaw)), pitch: view.pitch + step(pitch - view.pitch) };
  };
  if (!hold) {
    const free = h.freed;
    if (!free || h.tick - free.tick > BACK * 120) return null;
    return toward(free.yaw, Math.min(view.pitch, 0), 9);
  }
  const u = h.units.find((x) => x.id === hold.by);
  if (!u) return null;
  const eye = h.player.eye;
  const to = sub(u.eye, eye);
  // Not into the eyes: at the collar, where the hands are in the picture too.
  const pitch = clamp(M.atan2(to.y - 0.22, Math.max(0.4, distH(u.eye, eye))), -0.7, 0.6);
  return toward(yawOf(to), pitch, hold.time < ROUND ? 11 : 3);
}
