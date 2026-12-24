import * as THREE from 'three/webgpu';
import { describe, expect, it } from 'vitest';
import { Chase } from '../../src/game/view/chase';
import { CollisionWorld } from '../../src/sim/collision';
import { Player } from '../../src/sim/player';
import { v3 } from '../../src/sim/vec';

/** A floor at 0 and, if asked for, a wall across the way `behind` metres behind a runner who looks along −Z. */
function place(behind?: number, height = 8): CollisionWorld {
  const quads = [[-20, 0, -20, -20, 0, 20, 20, 0, 20, 20, 0, -20]];
  if (behind !== undefined) quads.push([-20, 0, behind, -20, height, behind, 20, height, behind, 20, 0, behind]);
  const world = new CollisionWorld();
  world.addChunk('place', {
    positions: new Float32Array(quads.flat()), indices: new Uint32Array(quads.flatMap((_, i) => [0, 1, 2, 0, 2, 3].map((k) => i * 4 + k))), surfaces: new Uint8Array(quads.length * 2),
  });
  return world;
}

const EYE = new THREE.Vector3(0, 1.66, -0.1);
function follow(world: CollisionWorld, seconds: number, { pitch = 0, chase = new Chase(), on = true, cut = false } = {}) {
  const s = { ...new Player(world, { at: v3(0, 0, 0), yaw: 0 }).snapshot(), viewYaw: 0, viewPitch: pitch };
  const camera = new THREE.PerspectiveCamera();
  let head = false;
  let step = 0;
  const last = new THREE.Vector3();
  for (let i = 0; i < Math.max(1, Math.round(seconds * 60)); i++) {
    camera.position.copy(EYE);
    camera.rotation.set(pitch, 0, 0, 'YXZ');
    head = chase.update(camera, s, world, 1 / 60, on, cut);
    if (i > 0) step = Math.max(step, last.distanceTo(camera.position));
    last.copy(camera.position);
  }
  return { at: camera.position, camera, head, step, chase };
}

describe('the camera behind the runner', () => {
  it('ends behind the shoulder with the whole body in the picture', () => {
    const { at, camera, head } = follow(place(), 2);
    expect(at.z).toBeGreaterThan(3);
    expect(at.x).toBeGreaterThan(0.3);
    expect(head).toBe(true);
    camera.fov = 48.4; // what 88 degrees across leave from top to bottom, lens included
    camera.aspect = 16 / 9;
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();
    for (const y of [0, 1.8]) expect(Math.abs(new THREE.Vector3(0, y, 0).project(camera).y), `height ${y}`).toBeLessThan(0.97);
  });

  it('gets there without a jump, and goes back into the eyes', () => {
    const { step, chase } = follow(place(), 1);
    expect(step).toBeLessThan(0.45);
    const back = follow(place(), 1, { chase, on: false });
    expect(back.step).toBeLessThan(0.45);
    expect(back.at.distanceTo(EYE)).toBe(0);
    expect(back.head).toBe(false);
  });

  it('never stands behind a wall or under the floor', () => {
    for (const behind of [0.4, 0.8, 1.5, 3]) for (const pitch of [-1.2, 0, 1.2]) expect(follow(place(behind), 1, { pitch }).at.z, `${behind} m, ${pitch}`).toBeLessThan(behind - 0.1);
    expect(follow(place(), 1, { pitch: 1.4 }).at.y).toBeGreaterThan(0.1);
  });

  it('rises to look over a parapet instead of coming close', () => {
    const { at, head } = follow(place(0.9, 1.9), 2);
    expect(at.y).toBeGreaterThan(2);
    expect(at.z).toBeGreaterThan(2.5);
    expect(head).toBe(true);
  });

  it('looks down over the edge at somebody who hangs below it', () => {
    const { at } = follow(place(0.45, 1.3), 2);
    const { com } = new Player(place(), { at: v3(0, 0, 0), yaw: 0 }).snapshot();
    expect(place(0.45, 1.3).clear(com, at)).toBe(true);
  });

  it('looks through the eyes where a wall leaves no room for the body', () => {
    const { at, head } = follow(place(0.4), 1);
    expect(at.distanceTo(EYE)).toBeLessThan(0.1);
    expect(head).toBe(false);
  });

  it('changes at once when asked for a cut', () => {
    expect(follow(place(), 0, { cut: true }).at.z).toBeGreaterThan(3);
  });
});
