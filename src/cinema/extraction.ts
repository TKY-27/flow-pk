/**
 * The extraction, one take through the runner's eyes: the pilot's arm, the floor, the mole falling away, the city, the
 * radio that stays dark, the number, two clicks. Everything in the cabin happens in the space of the helicopter
 * (right, up, back from between the skids), so bodies sit still in it while it flies.
 */
import * as THREE from 'three/webgpu';
import { Actor } from '../character/actor';
import { CAN, FIST, KEY, LOOSE, OPEN } from '../character/hand';
import type { HelicopterSnapshot } from '../game/helicopter';
import type { Set } from '../game/stage';
import type { Gaivota } from '../props/gaivota';
import { HeroLoader } from '../props/hero';
import { CollisionWorld } from '../sim/collision';
import type { PlayerSnapshot } from '../sim/contract';
import type { V3 } from '../sim/vec';
import { type Act, Film, type Moment, type Script } from './film';
import { loadLines } from './files';
import { Flight } from './flight';
import { along, alongPath, type Path } from './operator';
import { hang, type HandKey, held, type Hold, inPalm, Person, seated, standing, tip } from './people';

const v = (x: number, y: number, z: number): V3 => ({ x, y, z });
const FLOOR = 0.665;

/** Seconds of everything that is said or done. The picture leads here, so the lines are called one by one. */
export const TIMES = {
  got_you: 0.8, off: 2.3, door: 5.1, shut: 5.72, friend: 8.4, yes: 12.1, dark: 12.9, sea: 15, alvar: 17.5, turns: 25.7, answer: 29, number: 32.3, can: 36.4, handler: 40.4,
} as const;
/** From one press of the key to the next, as `AudioEngine.clicks` plays them, and how long a press sounds. */
const CLICK = 0.27;
const TAIL = 0.07;

/** A floor to stand on, at the height of the cabin's. */
function floor(): CollisionWorld {
  const world = new CollisionWorld();
  world.addChunk('cabin', { positions: new Float32Array([-3, FLOOR, -3, -3, FLOOR, 3, 3, FLOOR, 3, 3, FLOOR, -3]), indices: new Uint32Array([0, 1, 2, 0, 2, 3]), surfaces: new Uint8Array(2) });
  return world;
}

/** Where the runner's head is and what it is turned to. */
interface Look {
  t: number;
  /** In the cabin, or in the world outside. */
  at: V3 | ((t: number) => V3);
  outside?: boolean;
  /** Seconds the head takes. */
  take?: number;
}

const least = (x: number): number => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * x * (10 - 15 * x + 6 * x * x));

/** What depends on where the machine stands when the runner boards. */
interface Plan {
  flight: Flight;
  looks: readonly Look[];
}

class Cabin implements Act {
  private readonly q = new THREE.Quaternion();
  private readonly view = new THREE.Quaternion();
  private readonly local = new THREE.Quaternion();
  private readonly spot = new THREE.Vector3();
  private readonly base = seated(standing(floor(), v(-0.4, FLOOR, 0.5), 0), 0.46, 0.5);
  private from: { eye: V3; q: THREE.Quaternion } | null = null;
  private plan!: Plan;
  private clock = 0;
  readonly things: readonly THREE.Object3D[];

  constructor(private readonly set: Set, readonly craft: Gaivota, private readonly eye: Path, private readonly planned: (h: HelicopterSnapshot) => Plan, private readonly people: Person[], things: readonly THREE.Object3D[], private readonly each: (t: number) => void) {
    this.things = [...people.map((p) => p.object), ...things];
  }

  /** The runner's head in the cabin. The first second goes from wherever play left it to the door. */
  private head(t: number): V3 {
    const p = alongPath(this.eye, t);
    const w = least(t / 1.05);
    const { eye } = this.from!;
    return v(eye.x + (p.x - eye.x) * w, eye.y + (p.y - eye.y) * w, eye.z + (p.z - eye.z) * w);
  }

  /** The body hangs from the head. On the seat it sits bent forward, elbows near the knees. */
  body(t: number): PlayerSnapshot {
    const { base } = this;
    if (!this.from) return base;
    const eye = this.head(t);
    const seat = least((t - 6) / 1);
    // In through the right door, round to look back out of it, then onto the seat.
    const yaw = along([[0, Math.PI / 2], [1.9, Math.PI / 2], [2.8, -Math.PI / 2 - 0.35], [5.3, -Math.PI / 2 - 0.1], [6.3, 0]], t);
    const behind = v(eye.x + Math.sin(yaw) * 0.55, t < 1.5 ? 0 : FLOOR, eye.z + Math.cos(yaw) * 0.55);
    const foot = (c: PlayerSnapshot['contacts']['leftFoot'], side: number): PlayerSnapshot['contacts']['leftFoot'] => {
      const { point } = c;
      const back = v(behind.x + Math.cos(yaw) * side, behind.y, behind.z - Math.sin(yaw) * side);
      return { ...c, active: true, point: seat > 0.5 ? point : back };
    };
    const { leftFoot, rightFoot } = base.contacts;
    this.aim(t, eye);
    const e = euler.setFromQuaternion(this.view, 'YXZ');
    const com = v(eye.x + (base.com.x - eye.x) * seat, eye.y - 0.5, eye.z + (base.com.z - eye.z) * seat);
    return {
      ...base, com, eye, head: { position: eye, yaw: 0, pitch: 0, roll: 0 }, yaw, viewYaw: e.y, viewPitch: e.x,
      torsoPitch: along([[0, 0.15], [1.2, 0.5], [2.1, 0.9], [2.9, 0.2], [5.6, 0.2], [7, 0.35], [11, 0.55]], t), contacts: { ...base.contacts, leftFoot: foot(leftFoot, -0.12), rightFoot: foot(rightFoot, 0.12) },
    };
  }

  /** Eyes go from one thing to the next: the head turns with least jerk and is never quite still between. */
  private aim(t: number, eye: V3): void {
    const { craft, view, local } = this;
    view.copy(this.from!.q);
    for (const look of this.plan.looks) {
      if (t < look.t) break;
      const at = typeof look.at === 'function' ? look.at(t) : look.at;
      this.spot.set(at.x, at.y, at.z);
      if (look.outside) craft.group.worldToLocal(this.spot);
      const dx = this.spot.x - eye.x;
      const dy = this.spot.y - eye.y;
      const dz = this.spot.z - eye.z;
      local.setFromEuler(euler.set(Math.atan2(dy, Math.hypot(dx, dz)), Math.atan2(-dx, -dz), 0, 'YXZ'));
      view.slerp(local, least((t - look.t) / (look.take ?? 0.75)));
    }
  }

  reset(): void {
    this.clock = 0;
    if (!this.from) {
      // The picture goes on from where play left it.
      const { craft, set } = this;
      const h = set.run!.after.helicopter;
      this.plan = this.planned(h);
      craft.pose(h);
      craft.group.updateMatrixWorld();
      this.q.copy(craft.group.quaternion).invert();
      const at = craft.group.worldToLocal(new THREE.Vector3().copy(set.camera.position));
      this.from = { eye: { x: at.x, y: at.y, z: at.z }, q: this.q.clone().multiply(set.camera.quaternion) };
      craft.group.add(...this.people.map((p) => p.object));
    }
    this.place(0);
    for (const p of this.people) p.reset();
  }

  private place(t: number): void {
    const { craft, set } = this;
    const f = this.plan.flight.at(t);
    craft.pose(f);
    // What play hears of the machine follows the film.
    set.run!.after.helicopter = { ...set.run!.after.helicopter, position: f.position, velocity: f.velocity, yaw: f.yaw, pitch: f.pitch, roll: f.roll, load: f.load, cabin: along([[TIMES.shut - 0.2, 0], [TIMES.shut + 0.2, 1]], t) };
    set.run!.before.helicopter = set.run!.after.helicopter;
    craft.group.updateMatrixWorld();
  }

  update(t: number, dt: number): void {
    const { craft, set, view } = this;
    const { camera } = set;
    this.clock += dt;
    this.place(t);
    const f = this.plan.flight.at(t);
    const flight = { speed: 1, load: f.load, weight: Math.max(0, Math.min(1, (TIMES.off + 0.5 - t) / 0.8)) };
    craft.update(dt, flight);
    craft.instruments({ airspeed: Math.hypot(f.velocity.x, f.velocity.z) * 1.944, altitude: f.position.y * 3.281, climb: f.velocity.y * 196.9, heading: -f.yaw, pitch: f.pitch, roll: f.roll, torque: 40 + f.load * 45, fuel: 38 }, flight);
    craft.lights(this.clock);
    this.each(t);
    const eye = this.head(t);
    this.aim(t, eye);
    // The blades go through the seat and the neck four times a turn.
    this.spot.set(eye.x, eye.y + 0.0004 * Math.sin(this.clock * 80.2) + 0.0003 * Math.sin(this.clock * 53), eye.z);
    camera.position.copy(craft.group.localToWorld(this.spot));
    camera.quaternion.copy(craft.group.quaternion).multiply(view);
    // Attention narrows. Slowly enough that it is felt and not seen.
    camera.fov = set.playFov * along([[12.6, 1], [17, 0.86], [TIMES.turns, 0.72], [TIMES.answer, 0.72], [TIMES.number + 2, 0.84], [TIMES.can, 0.8], [TIMES.handler, 0.62]], t);
    camera.updateMatrixWorld();
    craft.prop.update(camera);
    for (const p of this.people) p.update(t, dt, eye);
  }
}
const euler = new THREE.Euler(0, 0, 0, 'YXZ');
const spin = new THREE.Quaternion();
const UP = new THREE.Vector3(0, 1, 0);

const PILOT = v(0.34, 1.7, -1.24);
const RADIO = v(-0.17, 1.26, -0.33);
const LAP = v(-0.16, 1.12, -0.3);
/** Where the can is held out for the pilot to read, and where the runner turns it afterwards. */
const TIN = v(-0.12, 1.34, -0.52);
const KEPT = v(-0.42, 1.16, -0.3);

/** In space of the cabin. */
const grasp = (at: V3, fingers: Hold['fingers'], palm: Hold['palm'], shape: Hold['shape'], elbow: Hold['elbow'], touch: Hold['touch'] = 'palm'): Hold => ({ at: [at.x, at.y, at.z], fingers, palm, shape, from: 'world', ...(elbow && { elbow }), touch });

const STICK = grasp(v(0.4, 1.02, -1.62), [-0.5, 0.35, -0.8], [-0.8, 0, 0.5], FIST, [0.7, -0.7, 0.4]);
const LEVER = grasp(v(0.1, 0.98, -1.42), [0, -0.1, -1], [0.3, -1, 0], FIST, [-0.7, -0.6, 0.5]);
/** Wrist to wrist: his palm from above, the runner's from below, each closed over the other's wrist. */
const HAUL = { fingers: [0.553, -0.352, 0.754], palm: [-0.25, -0.93, -0.25] } as const;
const clasp = (at: V3): { his: Hold; hers: Hold } => {
  const { fingers: f, palm: p } = HAUL;
  return {
    his: grasp(at, f, p, FIST, [0.9, 0.2, -0.3]),
    hers: grasp(v(at.x - f[0] * 0.09 + p[0] * 0.03, at.y - f[1] * 0.09 + p[1] * 0.03, at.z - f[2] * 0.09 + p[2] * 0.03), [-f[0], -f[1], -f[2]], [-p[0], -p[1], -p[2]], FIST, [0.3, -0.95, 0.2]),
  };
};
const MEET = clasp(v(0.7, 1.24, -0.78));
const HAULED = clasp(v(0.4, 1.1, -0.82));

/** His right arm comes back past his seat, closes on a wrist, and hauls. */
const PILOT_RIGHT: HandKey[] = [
  { t: -1, to: { ...MEET.his, at: [0.74, 1.22, -0.74], shape: OPEN } },
  { t: 1.2, take: 0.25, to: MEET.his },
  { t: 1.95, take: 0.75, to: HAULED.his },
  { t: 2.25, take: 0.3, to: grasp(v(0.52, 1.2, -0.85), [0, 0.2, 1], [-1, -0.2, 0], LOOSE, [0.8, 0.2, 0]) },
  { t: 2.95, take: 0.65, to: STICK },
];
/** The runner: the pilot's wrist, the floor, the door, the radio. */
const RIGHT: HandKey[] = [
  { t: 1.15, take: 0.85, to: MEET.hers },
  { t: 1.95, take: 0.75, to: HAULED.hers },
  { t: 2.45, take: 0.35, to: grasp(v(0.42, FLOOR + 0.012, -0.42), [-0.4, 0, -0.9], [0, -1, 0], OPEN, [0.9, 0.5, 0.2]) },
  { t: 4.7, take: 0.6, to: grasp(v(0.74, 1.3, 0.36), [0.9, 0.1, 0.35], [0.3, 0, -0.95], FIST, [0.2, -0.95, 0.1]) },
  { t: TIMES.shut, take: TIMES.shut - TIMES.door, to: grasp(v(0.68, 1.28, -0.52), [0.9, 0.1, -0.35], [0.3, 0, -0.95], FIST, [0.2, -0.95, 0.3]) },
  { t: 6.3, take: 0.4, to: null },
  { t: 11.4, take: 0.9, to: grasp(RADIO, [-0.85, 0.2, -0.45], [-0.25, 0.45, 0.86], KEY, [0.6, -0.8, 0.2]) },
  { t: 16.2, take: 1.2, to: grasp(LAP, [-0.85, 0.15, -0.5], [-0.2, 0.7, 0.68], KEY, [0.6, -0.8, 0.2]) },
];
const LEFT: HandKey[] = [
  { t: 2.2, take: 0.5, to: grasp(v(0.0, FLOOR + 0.012, -0.55), [0.1, 0, -1], [0, -1, 0], OPEN, [-0.9, 0.5, 0.2]) },
  // The yellow handle beside the door, while there is nothing under the other side of it.
  { t: 3.1, take: 0.6, to: grasp(v(0.6, 1.42, -1.07), [0.85, 0.15, -0.5], [-0.45, 0, -0.9], FIST, [-0.2, -0.9, 0.3]) },
  { t: 5.9, take: 0.5, to: null },
  { t: TIMES.sea + 1.9, take: 1.1, to: grasp(KEPT, [0.85, 0.1, -0.5], [0.1, 0.92, 0.35], CAN, [-0.7, -0.7, 0.2]) },
  { t: TIMES.turns + 0.3, take: 1.1, to: grasp(TIN, [0.75, 0.35, -0.5], [0.5, 0.35, -0.78], CAN, [-0.7, -0.7, 0.2]) },
  { t: TIMES.answer + 1.8, take: 1.2, to: grasp(KEPT, [0.85, 0.2, -0.45], [0.12, 0.72, 0.68], CAN, [-0.7, -0.7, 0.2]) },
];

/** A point beside the machine while it stands. */
function beside(h: HelicopterSnapshot, right: number, up: number, ahead: number): V3 {
  const { x, y, z } = h.position;
  return v(x + Math.cos(h.yaw) * right - Math.sin(h.yaw) * ahead, y + up, z - Math.sin(h.yaw) * right - Math.cos(h.yaw) * ahead);
}

/** The same person somewhere else. */
function moved(s: PlayerSnapshot, to: V3): PlayerSnapshot {
  const d = v(to.x - s.position.x, to.y - s.position.y, to.z - s.position.z);
  const move = (p: V3): V3 => v(p.x + d.x, p.y + d.y, p.z + d.z);
  const contacts = Object.fromEntries(Object.entries(s.contacts).map(([k, c]) => [k, { ...c, point: move(c.point) }])) as PlayerSnapshot['contacts'];
  return { ...s, com: move(s.com), position: move(s.position), eye: move(s.eye), head: { ...s.head, position: move(s.head.position) }, contacts };
}

/** Where the machine goes: straight up off the roof, a turn that lays the city into the left window, then out over the sea. */
function plan(h: HelicopterSnapshot, city: V3, roof: V3): Plan {
  const { x, y, z } = h.position;
  const out = (yaw: number, right: number, up: number, ahead: number): V3 => v(x + Math.cos(yaw) * right - Math.sin(yaw) * ahead, y + up, z - Math.sin(yaw) * right - Math.cos(yaw) * ahead);
  const turned = Math.atan2(-(city.x - x), -(city.z - z)) - Math.PI / 2;
  const along_ = h.yaw + Math.atan2(Math.sin(turned - h.yaw), Math.cos(turned - h.yaw));
  const flight = new Flight(
    [[0, h.position], [TIMES.off, h.position], [TIMES.off + 1.6, out(h.yaw, 0, 4, 0)], [6, out(h.yaw, 0, 24, 1)], [10, out(along_, 0, 52, 30)], [16, out(along_, 0, 68, 170)], [24, out(along_, 10, 74, 420)], [34, out(along_, 60, 74, 780)], [44, out(along_, 160, 74, 1150)]],
    [[0, h.yaw], [4.4, h.yaw], [7.9, along_], [22, along_], [34, along_ - 0.32], [44, along_ - 0.5]], 46, TIMES.off,
  );
  return {
    flight,
    looks: [
      { t: 0.05, at: v(0.55, 1.2, -0.85), take: 0.9 },
      { t: 1.5, at: v(0.05, FLOOR, -0.55), take: 0.6 },
      { t: 2.25, at: v(0.95, 1.15, -1), take: 0.5 },
      { t: 2.65, at: roof, outside: true, take: 0.8 },
      { t: 4.95, at: v(0.75, 1.2, -0.1), take: 0.55 },
      // Past the back of the pilot to the left window, a little ahead of the shoulder.
      { t: 5.75, at: v(0.1, 1.3, -2), take: 0.6 },
      { t: 6.3, at: v(-12, -0.4, -4.5), take: 1.1 },
      { t: 10.8, at: v(RADIO.x, RADIO.y + 0.03, RADIO.z), take: 0.6 },
      { t: TIMES.dark + 0.4, at: PILOT, take: 0.6 },
      { t: TIMES.sea + 0.9, at: v(0.03, 1.5, -6), take: 0.9 },
      { t: TIMES.alvar + 0.5, at: v(PILOT.x - 0.08, PILOT.y - 0.05, PILOT.z), take: 0.7 },
      // The city he speaks for, and back to the man who has to answer.
      { t: TIMES.alvar + 3.1, at: v(-12, -0.6, -5), take: 0.9 },
      { t: TIMES.alvar + 6, at: v(PILOT.x - 0.08, PILOT.y - 0.05, PILOT.z), take: 0.8 },
      { t: TIMES.turns + 0.5, at: TIN, take: 0.6 },
      // His face and the can in one picture.
      { t: TIMES.turns + 1.4, at: v(PILOT.x - 0.12, PILOT.y - 0.33, PILOT.z), take: 0.6 },
      { t: TIMES.answer + 2.1, at: v(0.05, 1.55, -7), take: 1.3 },
      { t: TIMES.can, at: KEPT, take: 1 },
      { t: TIMES.handler + 0.02, at: v(-0.3, 1.14, -0.3), take: 0.3 },
    ],
  };
}

async function make(set: Set): Promise<Script> {
  const craft = set.heli;
  if (!craft || !set.run) throw new Error('No helicopter to board');
  const loader = new HeroLoader(set.flow);
  const [can, radio, lines, him, ...officers] = await Promise.all([loader.load('can'), loader.load('radio'), loadLines(), set.actor('pilot'), set.actor('warden'), set.actor('warden_d')]);
  const site = set.run.options.course.sites[0]!.at;
  const pilot = new Person(new Actor(him.character, floor(), { seed: 7 }), {
    body: seated(standing(floor(), v(0.365, FLOOR, -1.21), 0), 0.58, 0.62), left: [{ t: -1, to: LEVER }], right: PILOT_RIGHT,
    twist: [[0, -42], [1.9, -34], [2.6, 0], [TIMES.dark, 0], [TIMES.dark + 0.7, 16], [TIMES.sea, 14], [TIMES.sea + 0.7, 0], [TIMES.turns, 0], [TIMES.turns + 0.8, 40], [TIMES.answer - 0.5, 40], [TIMES.answer + 0.3, 0]],
    side: [[TIMES.turns, 0], [TIMES.turns + 0.8, -9], [TIMES.answer - 0.5, -9], [TIMES.answer + 0.4, 0]],
    gaze: (t) => (t < 2.1 ? v(0.9, 1.3, -0.3) : t < TIMES.dark ? v(0.5, 1.4, -6) : t < TIMES.sea ? RADIO : t < TIMES.turns ? (t % 5 < 0.9 ? v(0.1, 1.15, -2) : v(0.7, 1.6, -9)) : t < TIMES.answer - 0.4 ? TIN : v(0.3, 1.7, -9)),
    says: { t: TIMES.number, words: lines.lines.find((l) => l.id === 'extraction.05')?.words ?? [] },
  });
  // Two of them reach the roof when it is too late. One shades his eyes to see better.
  const late = officers.map((actor, i) => {
    const l = { snapshot: standing(floor(), v(0, FLOOR, 0), 0), person: null as unknown as Person };
    const brow: HandKey[] = [{ t: 3.4, take: 0.7, to: { at: [0.1, 0.05, 0.14], fingers: [-0.9, 0.2, 0.1], palm: [0.1, -0.9, -0.3], shape: OPEN, from: 'eyes', elbow: [1, -0.4, 0.2] } }];
    l.person = new Person(actor, { body: () => l.snapshot, gaze: () => set.camera.position, ...(i === 0 && { right: brow }) });
    return l;
  });
  let cabin: Cabin | null = null;
  // The last cut. The second click is on the clock of the sound card, so the picture waits for that clock: until the click
  // leaves the loudspeaker, less the frame that a picture needs to reach the screen.
  const context = set.audio?.context as AudioContext | undefined;
  let clicked: number | null = null;
  const over = (t: number): boolean => {
    if (clicked !== null && context?.state === 'running') return context.currentTime + 1 / 60 >= clicked + CLICK + (context.outputLatency || context.baseLatency || 0);
    return t >= TIMES.handler + CLICK;
  };
  const own = new Actor(set.me.character, floor(), { firstPerson: true });
  const me = new Person(own, { body: (t) => cabin!.body(t), left: LEFT, right: RIGHT, show: true });
  const { left, right } = own.motion.rig.arms;
  hang(own, 'left', can.group, inPalm(left, v(-0.066, -0.102, -0.069)), held(left, 'fingers', 'palm'));
  const label = can.group.quaternion.clone();
  // The key under the thumb, the back of the case in the palm.
  const turn = held(right, 'fingers', 'thumb');
  const thumb = tip(right, 0, KEY, new THREE.Vector3());
  hang(own, 'right', radio.group, thumb.sub(radio.point('key').applyQuaternion(turn)), turn);

  cabin = new Cabin(set, craft,
    [[0, v(1.2, 1.5, -0.4)], [1.0, v(1.06, 1.42, -0.48)], [1.6, v(0.7, 1.22, -0.44)], [2.25, v(0.22, 1.02, -0.22)], [3.1, v(0.6, 1.24, -0.36)], [4.7, v(0.62, 1.26, -0.36)], [5.6, v(0.34, 1.3, -0.1)], [6.3, v(-0.12, 1.45, 0.2)], [7.3, v(-0.5, 1.55, 0.2)], [10.4, v(-0.5, 1.54, 0.18)], [11.6, v(-0.42, 1.52, 0.0)], [44, v(-0.42, 1.52, 0.0)]],
    (h) => {
      late.forEach((l, i) => (l.snapshot = moved(l.snapshot, beside(h, 4.7 - i * 1.1, 0, -2.9 - i * 1.5))));
      return plan(h, site, beside(h, 4.2, 0.6, -3.2));
    }, [me, pilot], [can.group, radio.group],
    (t) => {
      craft.door('r', along([[0, 1], [TIMES.door, 1], [TIMES.shut, 0]], t));
      craft.door('l', 0);
      if (t > TIMES.handler) set.flow.optics.fade = over(t) ? 1 : 0;
      radio.slide('key', pressed(t, TIMES.yes));
      radio.lamp('light', lit(t, TIMES.handler) * 2.5, 0xff5a28);
      radio.group.visible = t > 10.4;
      can.group.visible = t > TIMES.sea + 0.7;
      // Turned in the fingers, so that he can read it, and back.
      can.group.quaternion.copy(label).multiply(spin.setFromAxisAngle(UP, along([[TIMES.turns - 0.5, 0], [TIMES.turns + 0.9, Math.PI + 0.35], [TIMES.answer + 1, Math.PI + 0.35], [TIMES.answer + 2.8, -0.25]], t)));
      for (const l of late) l.person.object.visible = t < TIMES.shut + 0.5;
      // The eye opens for the room and closes again for the city.
      set.flow.optics.exposureBias = along([[0, 0], [5.8, 0], [7.2, -0.75], [10.6, -0.75], [12, -0.3], [TIMES.alvar + 3.2, -0.3], [TIMES.alvar + 4, -0.8], [TIMES.alvar + 5.9, -0.8], [TIMES.alvar + 6.8, -0.3], [TIMES.can, -0.3], [TIMES.can + 1, -0.75]], t);
    });
  const home = set.me.group.parent;

  const line = (at: number, id: string): Moment => ({ at, run: () => void set.say(id) });
  return {
    shots: [{ name: 'cabin', at: 0, own: true, acts: [cabin, ...late.map((l) => l.person)] }],
    moments: [
      line(TIMES.got_you, 'extraction.01'), line(TIMES.friend, 'extraction.02'), line(TIMES.alvar, 'extraction.03'), line(TIMES.answer, 'extraction.04'), line(TIMES.number, 'extraction.05'),
      { at: TIMES.door, run: () => void set.audio?.city.prop('door.heli') },
      { at: TIMES.yes, run: () => set.audio?.clicks('runner') },
      // The line to Alvar stays open while nobody there has an answer.
      { at: TIMES.alvar - 0.25, run: () => set.audio?.carrier(true) },
      { at: TIMES.can + 0.5, run: () => set.audio?.carrier(false) },
      { at: TIMES.handler, run: () => {
        clicked = context?.currentTime ?? null;
        set.audio?.clicks('handler');
        set.audio?.cut(CLICK + TAIL);
      } },
      { at: TIMES.handler + CLICK + 1.05, run: () => set.end() },
    ],
    finish: () => {
      set.audio?.carrier(false);
      set.audio?.uncut();
      home?.add(set.me.group);
      set.me.shown = null;
      him.group.removeFromParent();
      can.dispose();
      radio.dispose();
    },
  };
}

/** The key goes down twice. */
const pressed = (t: number, at: number): number => ([0, CLICK].some((d) => t >= at + d - 0.03 && t < at + d + 0.09) ? 1 : 0);
/** The lamp of the receiver is on while a carrier is there. */
const lit = (t: number, at: number): number => ([0, CLICK].some((d) => t >= at + d && t < at + d + 0.11) ? 1 : 0);

export const extraction = (): Film => new Film('extraction', make);
