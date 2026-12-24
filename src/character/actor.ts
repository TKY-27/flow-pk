/**
 * One person in the scene: loads a character, drives it from snapshots, and gives the camera for the player's own body.
 *
 *   const cast = new CastLoader(app.renderer);
 *   const me = await Actor.create(cast, 'noor', world, { firstPerson: true });
 *   flow.dynamic.add(me.group);
 *   // every displayed frame, after the simulation has stepped
 *   me.runner(hunt.runner, dt);                   // gun, holds and wounds; optional
 *   me.update(before, after, alpha, dt);
 *   me.camera(app.camera);
 *
 *   const warden = await Actor.create(cast, 'warden', world, { seed: unit.id });
 *   warden.unit(unitBefore, unitAfter, alpha, dt, app.camera.position);
 *
 * docs/animation.md has the rest: strikes, hits, speech, props and what a body costs.
 */
import * as THREE from 'three/webgpu';
import type { CollisionWorld } from '../sim/collision';
import type { PlayerSnapshot } from '../sim/contract';
import { interpolate } from '../sim/player';
import type { BodyPart, RunnerSnapshot, StrikeKind, UnitSnapshot } from '../sim/pursuit/contract';
import type { V3 } from '../sim/vec';
import { Acting } from './acting';
import type { CastLoader, Character } from './assets/cast';
import { Face, type Word } from './face';
import { Limp } from './limp';
import { clamp, clamp01, frame, mix, Quaternion, Vector3, wrap, X, Y } from './math';
import { Motion, RUNNER_EYE, TRUNK } from './motion';
import { person, PLAIN, type Style } from './poses';
import { prop, type PropKind } from './props';
import { JOINTS, Rig } from './rig';

/** How far the eyes can look back over a shoulder while the chest stays, radians. */
const TURN = 1.75;
/** Eyes from the joint at the top of the neck. */
const EYES = new Vector3(0, 0.1, -0.1);
const v1 = new Vector3();
const v2 = new Vector3();
const turned = new Quaternion();
const tipped = new Quaternion();
/** For the player's own head: nothing in the picture, while shadow passes bring their own material and still see it. */
const UNSEEN = new THREE.MeshBasicNodeMaterial({ colorWrite: false, depthWrite: false });
/** Beyond these distances a person gets the next coarser mesh, and beyond the last one is posed every second frame. */
const NEAR = [4.5, 20, 55] as const;

export interface ActorOptions {
  /** The body belongs to the camera: its head only casts a shadow. */
  firstPerson?: boolean;
  /** Picks the gait and the face habits of this person. Leave it out for an even, average one. */
  seed?: number;
  style?: Style;
}

export class Actor {
  readonly group: THREE.Group;
  readonly motion: Motion;
  readonly acting: Acting;
  readonly face: Face;
  /** The state shown in the last update. Set it to null when a body is reused for somebody else. */
  shown: PlayerSnapshot | null = null;
  /** Where the camera looks after the limits of the body. Feed it back into the input, so the mouse does not run ahead. */
  lookYaw = 0;
  private readonly limp: Limp;
  private held: { kind: PropKind; mesh: THREE.Group } | null = null;
  private readonly order: THREE.Object3D[];
  private skipped = 0;
  private holding = 0;
  private frames: number;
  private readonly pain = { value: 0 };
  private readonly ownHead: THREE.Mesh[] = [];

  static async create(cast: CastLoader, id: string, world: CollisionWorld, options: ActorOptions = {}): Promise<Actor> {
    return new Actor(await cast.load(id), world, options);
  }

  constructor(readonly character: Character, private readonly world: CollisionWorld, private readonly options: ActorOptions = {}) {
    this.group = character.group;
    this.order = JOINTS.map((name) => character.joint(name));
    const offsets = this.order.flatMap((j) => j.position.toArray());
    // The player's body is brought to the build of the simulated runner, so that eyes, reach and stride agree with the
    // physics to the centimetre. Everybody else keeps their own height.
    const scale = options.firstPerson ? RUNNER_EYE / new Rig(offsets).eyeHeight : 1;
    const seed = options.seed ?? 1;
    this.motion = new Motion(new Rig(offsets, scale), world, options.style ?? (options.seed === undefined ? PLAIN : person(seed)), options.firstPerson);
    this.acting = new Acting(this.motion);
    this.limp = new Limp(this.motion);
    this.face = new Face(seed * 97 + 5);
    this.frames = seed;
    character.wash(options.firstPerson ? 0 : options.seed);
    this.group.scale.setScalar(scale);
    if (options.firstPerson) {
      this.group.traverse((o) => {
        if (/^(head|hair)/.test(o.name) && 'isMesh' in o) this.ownHead.push(o as THREE.Mesh);
      });
      for (const m of this.ownHead) if (m.material !== UNSEEN) m.userData.skin = m.material;
      this.headless = true;
    }
  }

  /** Leaves the player's own head out of the picture. Films may put another `Actor` on the same body, so nothing is remembered here. */
  set headless(on: boolean) {
    for (const m of this.ownHead) m.material = on ? UNSEEN : (m.userData.skin as THREE.Material);
  }

  // The player ---------------------------------------------------------------------------------------------------

  /** Gun, holds and wounds of the player. Call before `update`. */
  runner(s: RunnerSnapshot, dt: number): void {
    this.acting.runner(s, this.shown?.viewYaw ?? 0, this.shown?.viewPitch ?? 0, dt);
    this.hold(s.gun ? 'handgun' : null);
  }

  /** Shows the moment `alpha` between two consecutive snapshots. `dt` is the displayed time since the last call. */
  update(before: PlayerSnapshot, after: PlayerSnapshot, alpha: number, dt: number): void {
    this.show(between(before, after, alpha), dt);
  }

  show(s: PlayerSnapshot, dt: number): void {
    // Holds that begin in this frame leave lime on the palms; a body on the ground takes its dust along.
    const holding = +s.contacts.leftHand.active + +s.contacts.rightHand.active;
    this.character.toil(dt, s.exertion, Math.max(0, holding - this.holding), Math.abs(s.torsoPitch) > 1.2 ? dt : 0);
    this.holding = holding;
    this.pose(s, dt);
    this.write(dt);
  }

  /**
   * Puts the camera where this body looks from. The eyes ride on the neck: looking down moves them forward, looking
   * back moves them round, so a chest or a shoulder never ends up in the lens.
   */
  camera(camera: THREE.PerspectiveCamera): void {
    const s = this.shown;
    if (!s) return;
    const { head } = s;
    // A chest that cannot turn, because the hands hold on, limits how far back the eyes can look.
    this.lookYaw = s.mode === 'ground' || s.mode === 'air' ? s.viewYaw : s.yaw + clamp(wrap(s.viewYaw - s.yaw), -TURN, TURN);
    camera.position.set(head.position.x, head.position.y - this.motion.sink.x, head.position.z);
    v1.copy(EYES).applyQuaternion(turned.setFromAxisAngle(Y, this.lookYaw).multiply(tipped.setFromAxisAngle(X, s.viewPitch)));
    v2.copy(EYES).applyQuaternion(turned.setFromAxisAngle(Y, s.yaw));
    const over = Math.abs(s.torsoPitch) > 1.2 ? 0 : 1; // in a roll the whole body turns, not the neck
    camera.position.add(v1.sub(v2).multiplyScalar(0.8 * over));
    // Houses are hollow, and from inside a wall or a floor the sea behind the whole town shows. The eyes never leave the side the body is on.
    v2.copy(camera.position).sub(v1.set(s.com.x, s.com.y, s.com.z));
    const far = v2.length();
    const wall = far > 0.01 ? this.world.raycast(s.com, v2.divideScalar(far), far + 0.08) : null;
    if (wall) camera.position.copy(v1).addScaledVector(v2, Math.max(0, wall.dist - 0.08));
    const near = this.world.closest(camera.position, 0.1);
    if (near) camera.position.addScaledVector(v1.set(near.normal.x, near.normal.y, near.normal.z), 0.1 - near.dist);
    camera.rotation.set(s.viewPitch + head.pitch, this.lookYaw + head.yaw, -head.roll, 'YXZ');
  }

  // Others -------------------------------------------------------------------------------------------------------

  /** Shows a pursuer. `eye` is the camera; people further away get coarser meshes and are posed less often. */
  unit(before: UnitSnapshot, after: UnitSnapshot, alpha: number, dt: number, eye: V3): void {
    const { com } = after.body;
    const far = Math.hypot(com.x - eye.x, com.y - eye.y, com.z - eye.z);
    const wait = this.distance(far);
    this.skipped += dt;
    if (this.frames++ % wait !== 0 && this.shown) return;
    const step = this.skipped;
    this.skipped = 0;

    const s = between(before.body, after.body, alpha);
    // People turn their heads to what they look at, not to where a stick points.
    const gaze = v1.set(after.gaze.x - s.eye.x, after.gaze.y - s.eye.y, after.gaze.z - s.eye.z);
    if (gaze.lengthSq() > 0.04) {
      s.viewYaw = Math.atan2(-gaze.x, -gaze.z);
      s.viewPitch = Math.atan2(gaze.y, Math.hypot(gaze.x, gaze.z));
    }
    this.acting.unit(after, step);
    this.hold(after.weapon === 'none' || after.weapon === 'baton' && after.intent === 'post' ? null : after.weapon);
    this.pose(s, step);
    if (after.ragdoll && after.ragdoll.weight > 0) this.limp.apply(mixDolls(before.ragdoll, after.ragdoll, alpha));
    if (after.wound) this.pain.value = Math.max(this.pain.value, 0.35);
    if (far < NEAR[1]) this.features(step, gaze, 1 - after.breath, after.alert * (after.sees ? 0.6 : 0.25));
    this.write(step);
  }

  /**
   * Somebody without a simulation: a bystander or the helicopter crew. `s` describes where they stand or walk, for
   * example from `src/sim/player` with a script for its input, or a constant snapshot. `gaze` is a point in the world.
   */
  bystander(s: PlayerSnapshot, dt: number, eye: V3, gaze: V3 | null = null): void {
    const far = Math.hypot(s.com.x - eye.x, s.com.y - eye.y, s.com.z - eye.z);
    this.distance(far);
    let look: Vector3 | null = null;
    const shown = { ...s };
    if (gaze) {
      look = v1.set(gaze.x - s.eye.x, gaze.y - s.eye.y, gaze.z - s.eye.z);
      shown.viewYaw = s.yaw + clamp(wrap(Math.atan2(-look.x, -look.z) - s.yaw), -1.1, 1.1);
      shown.viewPitch = Math.atan2(look.y, Math.hypot(look.x, look.z));
    }
    this.pose(shown, dt);
    if (far < NEAR[1]) this.features(dt, look, s.exertion, 0);
    this.write(dt);
  }

  // Things that happen --------------------------------------------------------------------------------------------

  /** A round or a blow meets this body. `impulse` in m/s, world space. */
  hit(part: BodyPart | null, impulse: V3): void {
    this.acting.jolt(part, impulse);
    this.pain.value = 1;
    this.character.toil(0, 0, 0, 0.6, Math.min(1, Math.hypot(impulse.x, impulse.y, impulse.z) / 6));
  }
  /** Shots of the player; those of units come with their gesture. */
  fire(): void {
    this.acting.fire();
  }
  /** A blow of this body at a point in the world, from the `strike` event. */
  strike(kind: StrikeKind, at: V3): void {
    this.acting.strike(kind, at);
  }
  /** Moves the lips along a line of `lines.json`, `elapsed` seconds into it. */
  speak(words: readonly Word[], elapsed = 0): void {
    this.face.speak(words, elapsed);
  }
  hush(): void {
    this.face.hush();
  }

  /** What the right hand holds. */
  hold(kind: PropKind | null): void {
    if ((this.held?.kind ?? null) === kind) return;
    if (this.held) this.held.mesh.removeFromParent();
    this.held = null;
    if (!kind) return;
    const { hand, fingers, palm, thumbward, knuckle } = this.motion.rig.arms.right;
    const mesh = prop(kind);
    // −Z along the fingers, +Y towards the thumb.
    frame(mesh.quaternion, v1.copy(fingers).negate(), thumbward).multiply(PROP_REST);
    const k = this.motion.rig.scale;
    mesh.position.copy(knuckle).multiplyScalar(0.8 / k).addScaledVector(palm, 0.031).addScaledVector(thumbward, 0.004);
    mesh.scale.setScalar(1 / k);
    this.order[hand]!.add(mesh);
    this.held = { kind, mesh };
  }

  /** World position of the muzzle, for flashes and tracers. Null with empty hands. */
  muzzle(out = new THREE.Vector3()): THREE.Vector3 | null {
    if (!this.held) return null;
    const [f, u] = { handgun: [0.128, 0.048], rifle: [0.834, 0.05], foam: [0.45, 0.052], baton: [0.45, 0] }[this.held.kind] as [number, number];
    this.held.mesh.updateWorldMatrix(true, false);
    return this.held.mesh.localToWorld(out.set(0, u, -f));
  }

  dispose(): void {
    this.character.dispose();
    this.group.removeFromParent();
  }

  // Inside -------------------------------------------------------------------------------------------------------

  /** Sets mesh and pose detail for a distance and returns how many frames one pose lasts. */
  private distance(far: number): number {
    const level = far < NEAR[0] ? 0 : far < NEAR[1] ? 1 : far < NEAR[2] ? 2 : 3;
    this.character.setLod(level);
    this.motion.detail = level < 2 ? 1 : 0;
    return level < 3 ? 1 : 2;
  }

  private pose(s: PlayerSnapshot, dt: number): void {
    // A body that was put away starts afresh, without blending from where it was last seen.
    if (!this.shown) this.motion.reset();
    this.shown = s;
    this.acting.step(dt);
    this.motion.update(s, dt);
  }

  private features(dt: number, gaze: Vector3 | null, effort: number, alarm: number): void {
    const { face, character, motion } = this;
    this.pain.value *= Math.exp(-dt / 1.2);
    const local = gaze ? v2.copy(gaze).applyQuaternion(turned.copy(motion.pose.q[TRUNK.head]!).invert()) : null;
    face.update(dt, local, clamp01(effort), alarm, this.pain.value);
    // Lids ride on the bulge of the cornea: they follow the eyes down and open when these look up.
    const lower = clamp(-face.eyes.pitch * 1.1, 0, 0.45);
    const w = face.weights;
    character.setFace({
      ...w, blinkLeft: 1 - (1 - (w.blinkLeft ?? 0)) * (1 - lower), blinkRight: 1 - (1 - (w.blinkRight ?? 0)) * (1 - lower),
      eyesWide: Math.max(w.eyesWide ?? 0, clamp(face.eyes.pitch * 1.2, 0, 0.4)),
    });
    const eyes = turned.setFromAxisAngle(Y, face.eyes.yaw).multiply(tipped.setFromAxisAngle(X, face.eyes.pitch));
    for (const j of TRUNK.eyes) this.order[j]!.quaternion.copy(eyes);
  }

  private write(dt: number): void {
    const { motion, character, order } = this;
    motion.localise(dt);
    const { local, p } = motion.pose;
    this.group.position.copy(p[0]!);
    for (let j = 1; j < order.length; j++) if (j !== TRUNK.eyes[0] && j !== TRUNK.eyes[1]) order[j]!.quaternion.copy(local[j]!);
    character.update(dt);
  }
}

/** Drawn with −Z ahead and +Y up, so its x axis for `frame` is +Z. */
const PROP_REST = frame(new Quaternion(), new Vector3(0, 0, 1), Y).invert();

function between(before: PlayerSnapshot, after: PlayerSnapshot, alpha: number): PlayerSnapshot {
  const s = interpolate(before, after, alpha);
  // The stride phase wraps; everything else that is not a position belongs to the newer tick.
  const step = after.phase - before.phase;
  if (before.verb === after.verb && Math.abs(step) < 0.1) s.phase = mix(before.phase, after.phase, alpha);
  return s;
}

const points = new Float32Array(45);
function mixDolls(a: UnitSnapshot['ragdoll'], b: NonNullable<UnitSnapshot['ragdoll']>, t: number): NonNullable<UnitSnapshot['ragdoll']> {
  if (!a) return b;
  for (let i = 0; i < points.length; i++) points[i] = mix(a.points[i]!, b.points[i]!, t);
  return { ...b, points, weight: mix(a.weight, b.weight, t) };
}
