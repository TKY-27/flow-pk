/**
 * One person in the scene: loads a character, drives it from snapshots, and gives the camera for the player's own body.
 *
 *   const cast = new CastLoader(app.renderer);
 *   const me = await Actor.create(cast, 'noor', world, { firstPerson: true });
 *   flow.dynamic.add(me.group);
 *   me.update(before, after, alpha, dt);     // every displayed frame, after the simulation has stepped
 *   me.camera(app.camera);
 */
import type * as THREE from 'three/webgpu';
import type { CollisionWorld } from '../sim/collision';
import type { PlayerSnapshot } from '../sim/contract';
import { interpolate } from '../sim/player';
import type { CastLoader, Character } from './assets/cast';
import { mix } from './math';
import { Motion } from './motion';
import { person, PLAIN, type Style } from './poses';
import { JOINTS, Rig } from './rig';

/** Eye height of the runner in the simulation, standing. */
const EYE = 1.66;
/** Meshes on this layer are drawn into shadow maps only: the player's own head. */
export const SHADOW_ONLY = 1;

export interface ActorOptions {
  /** The body belongs to the camera: its head only casts a shadow. */
  firstPerson?: boolean;
  /** Picks the gait of this person. Leave it out for an even, average one. */
  seed?: number;
  style?: Style;
}

export class Actor {
  readonly group: THREE.Group;
  readonly motion: Motion;
  /** The state shown in the last update. */
  shown: PlayerSnapshot | null = null;

  static async create(cast: CastLoader, id: string, world: CollisionWorld, options: ActorOptions = {}): Promise<Actor> {
    return new Actor(await cast.load(id), world, options);
  }

  constructor(readonly character: Character, world: CollisionWorld, private readonly options: ActorOptions = {}) {
    this.group = character.group;
    const offsets = JOINTS.flatMap((name) => character.joint(name).position.toArray());
    // Every body is brought to the build of the simulated runner, so that eyes, reach and stride agree with the physics.
    const scale = EYE / new Rig(offsets).eyeHeight;
    this.motion = new Motion(new Rig(offsets, scale), world, options.style ?? (options.seed === undefined ? PLAIN : person(options.seed)));
    this.group.scale.setScalar(scale);
    if (options.firstPerson) {
      this.group.traverse((o) => {
        if (/^(head|hair)/.test(o.name) && 'isMesh' in o) o.layers.set(SHADOW_ONLY);
      });
    }
  }

  /** Shows the moment `alpha` between two consecutive snapshots. `dt` is the displayed time since the last call. */
  update(before: PlayerSnapshot, after: PlayerSnapshot, alpha: number, dt: number): void {
    const s = interpolate(before, after, alpha);
    // The stride phase wraps; everything else that is not a position belongs to the newer tick.
    const step = after.phase - before.phase;
    if (before.verb === after.verb && Math.abs(step) < 0.1) s.phase = mix(before.phase, after.phase, alpha);
    this.show(s, dt);
  }

  show(s: PlayerSnapshot, dt: number): void {
    this.shown = s;
    const { motion, character } = this;
    motion.update(s, dt);
    motion.localise();
    const { local, p } = motion.pose;
    this.group.position.copy(p[0]!);
    for (let j = 1; j < JOINTS.length; j++) character.joint(JOINTS[j]!).quaternion.copy(local[j]!);
    character.update();
  }

  /** Puts the camera where this body looks from. */
  camera(camera: THREE.PerspectiveCamera): void {
    const s = this.shown;
    if (!s) return;
    const { head } = s;
    camera.position.set(head.position.x, head.position.y - this.motion.sink.x, head.position.z);
    camera.rotation.set(s.viewPitch + head.pitch, s.viewYaw + head.yaw, -head.roll, 'YXZ');
  }
}
