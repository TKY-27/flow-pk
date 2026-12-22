/**
 * The failure ending, once per session: where the runner stopped, the can rolls away and somebody picks it up; then the
 * wall of the first shot, and every telephone in the city.
 */
import * as THREE from 'three/webgpu';
import { CAN, LOOSE, mixShape, newShape, OPEN } from '../character/hand';
import type { Set } from '../game/stage';
import { HeroLoader } from '../props/hero';
import { v3, type V3, yawOf } from '../sim/vec';
import { type Act, Film, type Script } from './film';
import { loadPlaces } from './files';
import { follow, inPalm, hang, type HandKey, held, Person, record, standing } from './people';
import { washing } from './wall';

/** Seconds: the notice starts, the glove closes on the can, the wall, the first telephone, black in the middle of a ring. */
export const TIMES = { notice: 1.5, picked: 4.3, wall: 8.1, phones: 12.3, black: 19.3 } as const;

const RIM = mixShape(newShape(), CAN, LOOSE, 0.3);

/**
 * The runner's last view. The body lies as the simulation left it; the eyes find the can, which rolls on its rim in a
 * tightening curve, falls over and rings itself quiet, as a coin does.
 */
class Fallen implements Act {
  readonly things: readonly THREE.Object3D[];
  private eye: V3 = v3();
  private readonly from = new THREE.Quaternion();
  private readonly start = new THREE.Vector3();
  private rest: V3 = v3();
  private heading = 0;
  private person: Person | null = null;
  private readonly q = new THREE.Quaternion();
  private readonly e = new THREE.Euler(0, 0, 0, 'YXZ');

  constructor(private readonly set: Set, private readonly can: THREE.Group, private readonly officer: Awaited<ReturnType<Set['actor']>>) {
    this.things = [can, officer.group];
  }

  get object(): THREE.Object3D {
    return this.can;
  }

  private ground(p: V3): V3 {
    return this.set.world.raycast({ ...p, y: p.y + 1.2 }, v3(0, -1, 0), 14)?.point ?? { ...p, y: this.eye.y - 0.25 };
  }

  reset(): void {
    const { set, officer } = this;
    const { camera } = set;
    if (!this.person) {
      const { world } = set;
      this.start.copy(camera.position);
      this.from.copy(camera.quaternion);
      const s = set.run!.after.player;
      this.eye = { x: s.com.x, y: s.com.y, z: s.com.z };
      const low = this.ground(this.eye);
      this.eye = { x: low.x, y: low.y + 0.24, z: low.z };
      // Where there is room for the can to roll: the freest of twelve ways, near the way the eyes already point.
      let best = -1;
      for (let i = 0; i < 12; i++) {
        const a = s.viewYaw + (i % 2 ? 1 : -1) * Math.ceil(i / 2) * (Math.PI / 6);
        const d = v3(-Math.sin(a), 0, -Math.cos(a));
        const free = Math.min(3, world.raycast({ ...this.eye, y: low.y + 0.15 }, d, 3)?.dist ?? 3);
        const flat = Math.abs(this.ground({ x: low.x + d.x * 1.2, y: low.y, z: low.z + d.z * 1.2 }).y - low.y) < 0.12 ? 1 : 0;
        const score = flat * 2 + free / 3 - i * 0.03;
        if (score > best) [best, this.heading] = [score, a];
      }
      const f = v3(-Math.sin(this.heading), 0, -Math.cos(this.heading));
      this.rest = this.ground({ x: low.x + f.x * 1.05, y: low.y, z: low.z + f.z * 1.05 });
      const r = v3(Math.cos(this.heading), 0, -Math.sin(this.heading));
      const feet = this.ground({ x: this.rest.x + f.x * 0.5 + r.x * 0.16, y: low.y, z: this.rest.z + f.z * 0.5 + r.z * 0.16 });
      const back = this.heading + Math.PI;
      const hand = (up: number, out: number): HandKey['to'] => ({ at: [this.rest.x + f.x * out, this.rest.y + up, this.rest.z + f.z * out], fingers: [-f.x * 0.5 + r.x * 0.2, -0.86, -f.z * 0.5 + r.z * 0.2], palm: [-f.x * 0.7, -0.6, -f.z * 0.7], shape: RIM, from: 'world', elbow: [r.x * 0.6, 0.7, r.z * 0.6] });
      const far = [0.6, -0.6, 1.5, -1.5].map((a) => v3(-Math.sin(this.heading + a), 0, -Math.cos(this.heading + a))).find((d) => (world.raycast({ ...feet, y: feet.y + 0.9 }, d, 4.2)?.dist ?? 9) > 4 && Math.abs(this.ground({ x: feet.x + d.x * 3.6, y: feet.y, z: feet.z + d.z * 3.6 }).y - feet.y) < 0.2);
      const come = far && record(world, { at: this.ground({ x: feet.x + far.x * 3.6, y: feet.y, z: feet.z + far.z * 3.6 }), yaw: yawOf(v3(-far.x, 0, -far.z)) }, TIMES.wall, follow({ points: [feet], pace: [[0, 0.5]], end: { ...this.rest, y: this.rest.y + 0.3 } }));
      // His feet stay where they stopped, and he turns to what lies there.
      const arrives = come ?? standing(world, feet, back);
      this.person = new Person(officer, {
        // He comes up while the can is still rolling.
        body: arrives, gaze: () => (this.clock < TIMES.picked + 0.8 ? this.rest : this.eye),
        lean: [[0, 0], [2.6, 0], [3.7, 62], [TIMES.picked + 0.3, 62], [TIMES.picked + 1.5, 10]], sink: [[0, 0], [2.6, 0], [3.7, 0.46], [TIMES.picked + 0.3, 0.46], [TIMES.picked + 1.6, 0.02]],
        right: [{ t: 3.6, take: 0.9, to: hand(0.1, 0.02) }, { t: TIMES.picked, take: 0.4, to: hand(0.04, 0.01) }, { t: TIMES.picked + 1.4, take: 1.1, to: { at: [0.02, 1.16, 0.3], fingers: [-0.9, 0.1, 0.3], palm: [-0.1, 0.55, -0.8], shape: CAN } }],
        // Wipes it with the other glove. It is evidence now.
        left: [{ t: TIMES.picked + 1.6, take: 0.8, to: { at: [-0.05, 1.21, 0.27], fingers: [0.9, 0.15, 0.1], palm: [0, -0.5, 0.85], shape: OPEN } }, { t: TIMES.picked + 2.0, take: 0.35, to: { at: [0.05, 1.2, 0.27], fingers: [0.9, 0.15, 0.1], palm: [0, -0.5, 0.85], shape: OPEN } }, { t: TIMES.picked + 2.4, take: 0.35, to: { at: [-0.04, 1.21, 0.27], fingers: [0.9, 0.15, 0.1], palm: [0, -0.5, 0.85], shape: OPEN } }],
      });
      set.me.group.visible = true;
    }
    this.lay();
    this.person.reset();
    officer.group.visible = true;
    this.taken = false;
  }
  private clock = 0;
  private taken = false;

  private lay(): void {
    this.set.add(this.can);
    this.can.scale.setScalar(1);
  }

  update(t: number, dt: number): void {
    const { set, can, rest, heading, officer } = this;
    this.clock = t;
    const { camera } = set;
    if (t < TIMES.picked) {
      if (this.taken) this.lay();
      this.taken = false;
      // Rolls out of the coat, slower and slower, leans into its curve, and falls on its lid.
      const u = Math.min(1, t / 1.5);
      const left = (1 - u) ** 2;
      const bend = heading + 1.1 * left;
      const f = v3(-Math.sin(heading), 0, -Math.cos(heading));
      const r = v3(Math.cos(heading), 0, -Math.sin(heading));
      const x = -1.0 * left;
      const y = 0.32 * left * (1 - left * 0.4);
      const fall = Math.min(1, Math.max(0, (t - 1.05) / 0.75));
      const lean = (Math.PI / 2) * (fall * fall) - (t > 1.5 ? 0.16 * Math.exp(-(t - 1.5) * 4) * Math.abs(Math.sin((t - 1.5) * 15)) : 0);
      const height = 0.048 * Math.cos(lean) + 0.0127 * Math.sin(lean) + 0.001;
      can.position.set(rest.x + f.x * x + r.x * y, rest.y + height, rest.z + f.z * x + r.z * y);
      // On its rim the axis lies flat, across the way; it tips up as the can falls.
      const spin = (1.35 * (1 - left)) / 0.048;
      can.quaternion.setFromAxisAngle(new THREE.Vector3(0, 1, 0), bend + Math.PI / 2).multiply(this.q.setFromAxisAngle(new THREE.Vector3(1, 0, 0), Math.PI / 2 - lean)).multiply(this.q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), spin));
    } else if (!this.taken) {
      this.taken = true;
      const { right } = officer.motion.rig.arms;
      hang(officer, 'right', can, inPalm(right, v3(0.066, -0.102, -0.069), 0.012), held(right, 'fingers', 'palm'));
    }
    this.person!.update(t, dt, camera.position);

    // The eyes lie where the head came to rest. They follow the can, then the hand, and go no further than the knees.
    const w = Math.min(1, t / 0.9);
    const s = w * w * (3 - 2 * w);
    const up = t < TIMES.picked ? 0.05 : 0.05 + 0.75 * Math.min(1, (t - TIMES.picked) / 1.7);
    const at = can.getWorldPosition(new THREE.Vector3());
    if (t > TIMES.picked) at.set(rest.x, rest.y + up, rest.z);
    const d = at.sub(new THREE.Vector3(this.eye.x, this.eye.y, this.eye.z));
    this.e.set(Math.atan2(d.y, Math.hypot(d.x, d.z)) + 0.05, Math.atan2(-d.x, -d.z), 0.5 * s + 0.012 * Math.sin(t * 1.7), 'YXZ');
    camera.quaternion.copy(this.from).slerp(this.q.setFromEuler(this.e), s);
    camera.position.copy(this.start).lerp(new THREE.Vector3(this.eye.x, this.eye.y + 0.006 * Math.sin(t * 2.6), this.eye.z), s);
    camera.fov = set.playFov * (1 - 0.18 * s);
    camera.updateMatrixWorld();
  }
}

async function make(set: Set): Promise<Script> {
  if (!set.run) throw new Error('Nothing has failed');
  const loader = new HeroLoader(set.flow);
  const [{ places }, can, officer] = await Promise.all([loadPlaces(), loader.load('can'), set.actor('interceptor_b')]);
  const fallen = new Fallen(set, can.group, officer);
  const wall = await washing(places.wall, [[0, 1], [3, 1.1], [4, 2.6], [4.8, 1.4], [8, 1]]);
  return {
    shots: [
      { name: 'fallen', at: 0, own: true, acts: [fallen] },
      { ...wall.shot, name: 'wall', at: TIMES.wall },
    ],
    moments: [
      { at: 0.1, run: () => void set.audio?.city.prop('can.turn') },
      { at: TIMES.notice, run: () => void set.say('failure.01') },
      { at: TIMES.phones, run: () => {
        set.audio?.city.phones();
        set.audio?.cut(TIMES.black - TIMES.phones);
      } },
      { at: TIMES.black, run: () => void (set.flow.optics.fade = 1) },
      { at: TIMES.black + 1, run: () => set.end() },
    ],
    finish: () => {
      set.audio?.uncut();
      can.dispose();
    },
  };
}

export const failure = (): Film => new Film('failure', make);
