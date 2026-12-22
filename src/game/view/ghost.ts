import * as THREE from 'three/webgpu';
import { float, fract, positionView, screenCoordinate, uniform, vec2, vec4 } from 'three/tsl';
import { Actor } from '../../character/actor';
import type { CastLoader } from '../../character/assets/cast';
import type { CollisionWorld } from '../../sim/collision';
import type { V3 } from '../../sim/vec';
import { moment, type Tape } from '../ghost';

/** Metres in which it dissolves before the runner runs through it. */
const NEAR = [1.2, 3.2] as const;

const frame = uniform(0);
const PALE = new THREE.Color(0x9db3c1);
const noise = fract(float(52.9829189).mul(fract(screenCoordinate.xy.add(frame.mul(5.588238)).dot(vec2(0.06711056, 0.00583715)))));
const made = new Map<THREE.Material, THREE.Material>();

/** The same surface in one pale colour: clothes get their cut from their material, so it stays. Seen through, it would smear in the temporal filter. */
function pale(from: THREE.Material): THREE.Material {
  let m = made.get(from) as THREE.MeshStandardNodeMaterial | undefined;
  if (!m) {
    made.set(from, (m = from.clone() as THREE.MeshStandardNodeMaterial));
    m.colorNode = vec4(uniform(PALE), 1);
    m.emissiveNode = null;
    m.maskNode = noise.lessThan(positionView.z.negate().smoothstep(NEAR[0], NEAR[1]));
  }
  return m;
}

/** The best run so far, running along. It touches nothing and nobody sees it but the player. */
export class Ghost {
  private count = 0;
  private constructor(readonly tape: Tape, private readonly actor: Actor) {}

  static async create(tape: Tape, cast: CastLoader, world: CollisionWorld): Promise<Ghost> {
    const actor = await Actor.create(cast, tape.runner, world, { seed: 3 });
    actor.group.traverse((o) => {
      if (!(o instanceof THREE.Mesh)) return;
      o.material = pale(o.material as THREE.Material);
      o.castShadow = o.receiveShadow = false;
    });
    return new Ghost(tape, actor);
  }

  get group(): THREE.Object3D {
    return this.actor.group;
  }

  update(seconds: number, eye: V3, dt: number): void {
    const s = moment(this.tape, seconds);
    this.group.visible = s !== null;
    if (!s) return;
    frame.value = this.count = (this.count + 1) % 64;
    this.actor.bystander(s, dt, eye);
  }

  dispose(): void {
    this.group.removeFromParent();
  }
}
