/**
 * The climb from the archive to the roof door, and the first steps outside. The body is the one that play goes on with:
 * it walks these stairs on the controller of the game before the film starts, and the run takes it over as it stands.
 * Runs without a screen, so the hand-over is measured in tests/cinema.
 */
import type { CollisionWorld } from '../sim/collision';
import type { HeadProfile, InputFrame } from '../sim/contract';
import { mad, type V3, wrapAngle, yawDir } from '../sim/vec';
import type { Clock } from './clock';
import type { Places } from './places';
import { follow, type Look, type Recording, record } from './people';

/** Times of the climb in seconds of the film. */
export interface Beats {
  /** Out of the archive door. The picture is the runner's from here on. */
  stairs: number;
  /** The key goes down. */
  yes: number;
  /** In front of the roof door. */
  door: number;
  /** The bar goes down. */
  push: number;
  /** Something slams two floors below. */
  slam: number;
  /** The word "Go". Control passes. */
  go: number;
}

export function beatsOf(clock: Clock): Beats {
  return {
    stairs: clock.end('intro.04') + 0.95, yes: clock.at('clicks.runner'), door: clock.at('intro.10') - 0.7, push: clock.at('intro.11') - 0.45,
    slam: clock.at('door.stairwell'), go: clock.word('intro.12', 'go', 0.68),
  };
}

/** Stick of somebody who has climbed these stairs for eleven years. */
const PACE = 0.455;
const up = (p: V3, y: number): V3 => ({ ...p, y: p.y + y });

/** Corners of the way, from the plan of the stair: up the west side, back along the east side, up the west side again. */
export function way(places: Places): V3[] {
  const { pos: foot } = places.annex_stair_foot;
  const { pos: mid } = places.annex_landing;
  const { pos: door } = places.annex_roof_door;
  const west = mid.x - 1.95;
  const east = mid.x + 1.95;
  const south = mid.z;
  const north = door.z;
  const rise = door.y - foot.y;
  const at = (x: number, share: number, z: number): V3 => ({ x, y: foot.y + rise * share, z });
  return [at(west, 0, foot.z - 0.35), at(west, 0.355, north - 0.05), at(east, 0.355, north - 0.05), at(east, 0.665, south), at(west, 0.665, south), at(west, 0.98, north), at(door.x - 0.98, 0.98, north)];
}

export interface Climb {
  walk: Recording;
  /** Film time at which the recording begins. */
  from: number;
  /** Input of the run from the moment the bar goes down until the player has it. */
  outside(t: number): InputFrame;
}

export function climb(world: CollisionWorld, places: Places, beats: Beats, head: HeadProfile, seed: number): Climb {
  const points = way(places);
  const { pos: foot } = places.annex_stair_foot;
  const { pos: mid } = places.annex_landing;
  const { pos: door, yaw: out } = places.annex_roof_door;
  const lead = 1.2; // the walk is under way when the picture arrives
  const from = beats.stairs - lead;
  const at = (t: number): number => t - from;
  // Down at the radio in the hand, up again; the card on the dead lift; the speaker beside the door; the bar.
  const radio = (eye: V3, yaw: number): V3 => mad(up(eye, -0.36), yawDir(yaw), 0.45);
  const looks: Look[] = [
    { t: at(beats.yes) - 1.3, for: 1.75, at: radio },
    { t: at(beats.yes) + 5.7, for: 1.4, at: { x: mid.x - 0.27, y: mid.y + 1.5, z: mid.z - 0.85 } },
    { t: at(beats.door) + 0.9, for: beats.push - beats.door - 3.0, at: { x: door.x - 0.2, y: door.y + 1.48, z: door.z + 0.82 } },
    { t: at(beats.push) - 1.9, for: 5, at: { x: door.x - 0.15, y: door.y + 1.06, z: door.z + 0.02 } },
  ];
  const walk = record(world, { at: { ...foot, z: foot.z + 0.2 }, yaw: 0, seed, head }, beats.push - from, follow({
    points, looks, gaze: 0.8, end: up(door, 1.25),
    pace: [[0, PACE], [at(beats.yes) - 1.6, PACE], [at(beats.yes) - 0.6, 0.2], [at(beats.yes) + 0.4, 0.2], [at(beats.yes) + 1.2, PACE], [at(beats.door), PACE]],
  }));

  let yaw = walk.frames.at(-1)!.viewYaw;
  let pitch = walk.frames.at(-1)!.viewPitch;
  let last = beats.push;
  const outside = (t: number): InputFrame => {
    const dt = Math.max(0, Math.min(0.05, t - last));
    last = t;
    // Along the horizon to the hospital, over the shoulder when the door slams, and back to where the way goes.
    const since = t - beats.slam;
    const glance = since > 0.18 && since < 0.95 ? 1.45 : 0;
    const wantYaw = out + (t < beats.push + 2.8 ? 0.1 : -0.138);
    const wantPitch = t < beats.push + 1.4 ? -0.1 : -0.035;
    const ease = 1 - Math.exp(-dt / 0.32);
    yaw += wrapAngle(wantYaw - yaw) * ease;
    pitch += (wantPitch - pitch) * ease;
    // Out through the door, three steps, and stand: the weight arrives before the speed.
    const s = t - beats.push;
    const go = s < 0.35 ? 0 : s < 2.5 ? 0.27 : 0;
    return { moveX: 0, moveY: go, yaw, pitch, jump: false, crouch: false, sprint: false, glance };
  };
  return { walk, from, outside };
}
