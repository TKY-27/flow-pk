/** Shots 2 to 4 of the introduction: a cafe without a line, wardens at a house door, and the coaches. */
import * as THREE from 'three/webgpu';
import { FIST, LOOSE, mixShape, newShape, OPEN, type Shape } from '../character/hand';
import type { Set } from '../game/stage';
import type { HeroLoader } from '../props/hero';
import type { PlayerSnapshot } from '../sim/contract';
import { type V3, yawDir } from '../sim/vec';
import type { Door } from './door';
import type { Act, Shot } from './film';
import { along } from './operator';
import { type HandKey, held, type Hold, hang, Person, seated, standing } from './people';
import { from, type Place, type Places } from './places';

/** Index finger straight, the others closed. */
const POINT: Shape = FIST.slice();
POINT.set([4, 6, 4], 3);
const CURVED = mixShape(newShape(), OPEN, FIST, 0.32);

const body = (at: Hold['at'], fingers: Hold['fingers'], palm: Hold['palm'], shape: Shape = LOOSE, elbow?: Hold['elbow'], touch: Hold['touch'] = 'palm'): Hold => ({ at, fingers, palm, shape, touch, ...(elbow && { elbow }) });
const EAST = -Math.PI / 2;

/** Shows and hides things with a shot. */
const thing = (object: THREE.Object3D, update: Act['update'] = () => {}): Act => ({ object, reset: () => {}, update });

export async function street(set: Set, loader: HeroLoader, places: Places, house: Door, at: { cafe: number; door: number; coaches: number }): Promise<Shot[]> {
  const { world } = set;
  const [cafe, phone, terminal, orange, coach, far, waiter, guest, officer, second, inside, driver] = await Promise.all([
    loader.load('cafe'), loader.load('phone'), loader.load('terminal'), loader.load('orange'), loader.load('coach'), loader.load('coach_far'),
    set.actor('civilian_b'), set.actor('civilian_a'), set.actor('warden_b'), set.actor('warden_c'), set.actor('civilian_a'), set.actor(set.me.character.id === 'tomas' ? 'kenji' : 'tomas'),
  ]);
  const ground = (p: V3, above = 3): V3 => world.raycast({ ...p, y: p.y + above }, { x: 0, y: -1, z: 0 }, above + 25)?.point ?? p;

  // 2. The cafe ----------------------------------------------------------------------------------------------------------
  const front = places.cisterna_table;
  const spot: Place = { pos: ground(from(front, 0.5, 0, 2.0)), yaw: front.yaw };
  cafe.group.position.set(spot.pos.x, spot.pos.y, spot.pos.z);
  cafe.group.rotation.y = front.yaw + 0.5;
  const table: Place = { pos: spot.pos, yaw: front.yaw + 0.5 };
  const lying = from(table, -0.13, 0.728, -0.1);
  phone.group.position.set(lying.x, lying.y + 0.003, lying.z);
  phone.group.rotation.y = table.yaw + Math.PI - 0.25;
  phone.lamp('screen', 0.9);
  terminal.lamp('screen', 0.7);
  terminal.lamp('ready', 0);
  // The guest on the chair, the waiter at the corner of the table with the card reader.
  const seat = from(table, 0, 0, 0.6);
  const sitting = new Person(guest, {
    body: seated(standing(world, seat, table.yaw + Math.PI), 0.44, 0.46),
    gaze: (t) => (t < 0.9 ? from(table, 0.75, 1.0, -0.2) : from(table, 0.95, 1.6, -0.2)),
    lean: [[0, 9], [1.2, 9], [1.9, -2]],
    left: [{ t: -1, to: body([-0.2, 0.78, 0.36], [0.4, 0, 0.9], [0, -1, 0], LOOSE) }],
    right: [{ t: -1, to: body([0.17, 0.8, 0.38], [-0.25, -0.1, 0.95], [0, -1, 0], LOOSE) }, { t: 2.1, take: 0.6, to: body([0.32, 0.94, 0.34], [0.35, 0.15, 0.92], [-0.35, 0.93, 0], OPEN) }],
  });
  const stood = from(table, 0.92, 0, -0.12);
  const reader = body([-0.07, 1.13, 0.33], [0.42, 0.12, 0.9], [0.05, 0.98, -0.18], CURVED, [-0.6, -0.8, -0.3]);
  const tap = (h: number): Hold => body([0.0, 1.185 + h, 0.42], [-0.35, -0.72, 0.6], [-0.3, -0.62, -0.72], POINT, [0.8, -0.6, -0.2], 1);
  const waiting = new Person(waiter, {
    body: standing(world, stood, table.yaw + Math.PI / 2 + 0.25),
    gaze: (t) => (t < 1.25 ? from(table, 0.55, 1.12, -0.15) : from(table, 0, 1.2, 0.6)),
    lean: [[0, 5], [1.2, 5], [1.8, 0]],
    left: [{ t: -1, to: reader }, { t: 1.75, take: 0.6, to: body([-0.22, 0.96, 0.24], [0.2, -0.45, 0.87], [0.4, 0.8, 0.4], CURVED, [-0.6, -0.8, -0.3]) }],
    right: [
      { t: -1, to: tap(0.03) }, { t: 0.15, take: 0.16, to: tap(0) }, { t: 0.34, take: 0.17, to: tap(0.035) }, { t: 0.55, take: 0.16, to: tap(0) }, { t: 0.76, take: 0.2, to: tap(0.04) }, { t: 1.0, take: 0.2, to: tap(0) },
      // Leave it. Go on.
      { t: 1.65, take: 0.5, to: body([0.24, 1.3, 0.42], [0.1, 0.65, 0.75], [-0.1, -0.75, 0.65], OPEN, [0.8, -0.6, 0]) },
      { t: 2.05, take: 0.36, to: body([0.38, 1.22, 0.5], [0.5, 0.2, 0.85], [-0.1, -0.98, 0.1], OPEN, [0.8, -0.6, 0]) },
      { t: 2.4, take: 0.34, to: body([0.27, 1.27, 0.45], [0.2, 0.55, 0.8], [-0.1, -0.8, 0.6], OPEN, [0.8, -0.6, 0]) },
      { t: 2.8, take: 0.38, to: body([0.38, 1.2, 0.48], [0.5, 0.2, 0.85], [-0.1, -0.98, 0.1], OPEN, [0.8, -0.6, 0]) },
    ],
  });
  const palm = waiter.motion.rig.arms.left;
  const lay = held(palm, '-thumb', 'palm');
  hang(waiter, 'left', terminal.group, new THREE.Vector3().copy(palm.palmPoint).addScaledVector(palm.palm, 0.012).addScaledVector(palm.fingers, 0.035), lay);

  // 3. The house door ----------------------------------------------------------------------------------------------------
  const door = places.amoras_door;
  const mat = ground(from(door, 0.24, 0, 0.42));
  const bell = from(door, -0.84, 1.36, 0.03);
  const still = standing(world, { ...mat, y: mat.y }, door.yaw + Math.PI);
  const wiping = (t: number): PlayerSnapshot => {
    // Three strokes of one shoe, two of the other. He was brought up properly.
    const side = t < 1.05 ? 'rightFoot' : 'leftFoot';
    const own = t < 1.05 ? t : t - 1.05;
    const on = t < 0 || t > 1.85 ? 0 : 1;
    const c = still.contacts[side];
    const stroke = on * 0.085 * Math.sin(2 * Math.PI * 2.9 * own) * Math.min(1, own * 8);
    const d = yawDir(still.yaw);
    return { ...still, contacts: { ...still.contacts, [side]: { ...c, sliding: on > 0, point: { ...c.point, x: c.point.x + d.x * stroke, z: c.point.z + d.z * stroke } } } };
  };
  const first = new Person(officer, {
    body: wiping, gaze: (t) => (t < 1.5 ? from(door, 0, 0, 0.5) : t < 2.7 ? bell : from(door, 0.2, 1.55, -0.4)), lean: [[0, 8], [1.7, 8], [2.2, 1]],
    left: [{ t: 3.6, take: 0.7, to: body([-0.16, 1.32, 0.2], [0.75, 0.3, 0.3], [0, 0.2, -1], LOOSE) }],
    right: [{ t: 2.35, take: 0.6, to: { at: [bell.x, bell.y, bell.z], fingers: [Math.sin(door.yaw), 0.05, Math.cos(door.yaw)], palm: [0, -1, 0.05], shape: POINT, from: 'world', touch: 1, elbow: [0, -1, 0] } }, { t: 2.95, take: 0.4, to: null }],
  });
  const other = new Person(second, { body: standing(world, ground(from(door, -1.6, 0, 1.45)), door.yaw + Math.PI - 0.5), gaze: (t) => (t < 2.2 ? from(door, 1, 4.5, 0) : from(door, 0, 1.5, 0)), left: [{ t: -1, to: body([-0.1, 1.05, 0.24], [0.8, 0.15, 0.4], [0, -0.3, -1], FIST) }], right: [{ t: -1, to: body([0.08, 1.02, 0.25], [-0.8, 0.1, 0.4], [0, -0.3, -1], FIST) }] });
  const resident = new Person(inside, { body: standing(world, from(door, 0.05, 0.02, -0.75), door.yaw + 0.15), gaze: () => from(door, 0, 1.65, 0.5) });
  const chain = new THREE.Group();
  const link = new THREE.TorusGeometry(0.011, 0.0025, 6, 10).scale(1, 1.5, 1);
  const brass = new THREE.MeshStandardNodeMaterial({ color: 0xa88a4a, roughness: 0.35, metalness: 0.9 });
  for (let i = 0; i < 11; i++) {
    const m = new THREE.Mesh(link, brass);
    m.rotation.set(0, (i % 2) * (Math.PI / 2), Math.PI / 2);
    chain.add(m);
  }
  /** Radians. The chain allows no more. */
  const AJAR = 0.17;
  const leaf: Act = {
    object: chain, reset: () => house.open(0),
    update: (t) => {
      const angle = AJAR * along([[0, 0], [3.05, 0], [3.4, 1.05], [3.55, 0.96], [3.7, 1]], t);
      house.open(-angle);
      const a = house.point(0.9, 1.28, -0.03);
      const b = from(door, -0.44, 1.33, -0.27);
      chain.visible = t > 3.1;
      chain.children.forEach((m, i) => {
        const s = i / (chain.children.length - 1);
        m.position.set(a.x + (b.x - a.x) * s, a.y + (b.y - a.y) * s - 0.05 * 4 * s * (1 - s), a.z + (b.z - a.z) * s);
      });
    },
  };

  // 4. The coaches ---------------------------------------------------------------------------------------------------------
  const line = places.coaches;
  const parked = new THREE.Group();
  const [mesh] = far.group.getObjectsByProperty('isMesh', true) as THREE.Mesh[];
  if (!mesh) throw new Error('coach_far has no mesh');
  const count = 24;
  const queue = new THREE.InstancedMesh(mesh.geometry, mesh.material, count);
  queue.frustumCulled = false;
  queue.castShadow = queue.receiveShadow = true;
  const place = (i: number): { at: V3; slope: number } => {
    const z = line.pos.z - i * 13.3;
    const low = ground({ x: line.pos.x, y: line.pos.y + 14, z: z + 5 }, 6).y;
    const high = ground({ x: line.pos.x, y: line.pos.y + 14, z: z - 5 }, 6).y;
    return { at: { x: line.pos.x, y: (low + high) / 2, z }, slope: Math.atan2(high - low, 10) };
  };
  const dummy = new THREE.Object3D();
  dummy.rotation.order = 'YXZ';
  const set_ = (o: THREE.Object3D, i: number): void => {
    const { at: p, slope } = place(i);
    o.position.set(p.x + ((i * 7) % 5) * 0.035, p.y, p.z);
    o.rotation.set(-slope, Math.PI, 0, 'YXZ');
  };
  for (let i = 0; i < count; i++) {
    set_(dummy, i + 1);
    dummy.updateMatrix();
    queue.setMatrixAt(i, dummy.matrix);
  }
  set_(coach.group, 0);
  coach.group.updateMatrixWorld();
  for (const d of ['door_front', 'door_middle']) coach.slide(d, 1);
  coach.lamp('cabin', 0.25);
  parked.add(queue, coach.group);
  const step = coach.group.localToWorld(coach.point('door_front').add(new THREE.Vector3(1.05, -0.4, -0.55)));
  const eats = ground({ x: step.x, y: step.y, z: step.z });
  const fruit = body([-0.07, 1.2, 0.27], [0.72, 0.35, 0.55], [0.15, 0.75, -0.6], CURVED, [-0.6, -0.9, -0.2]);
  const picks = body([0.0, 1.245, 0.3], [-0.6, -0.2, 0.7], [-0.45, -0.75, -0.4], CURVED, [0.7, -0.8, -0.1]);
  const bite = body([-0.03, 1.455, 0.235], [0.62, 0.62, 0.35], [0.3, 0.45, -0.84], CURVED, [-0.7, -0.75, 0]);
  const eating = new Person(driver, {
    body: standing(world, eats, EAST - 2.45),
    gaze: (t) => (t < 1.5 ? from({ pos: eats, yaw: EAST - 2.45 }, -0.05, 1.15, 0.4) : from({ pos: eats, yaw: EAST - 2.45 }, 5, 0.6, 9)),
    lean: [[0, 4], [1.6, 4], [2.4, -1], [3.4, 3]],
    // He bites into it, with the peel in the other hand.
    left: [{ t: -1, to: fruit }, { t: 4.05, take: 0.75, to: bite }, { t: 4.6, take: 0.3, to: bite }, { t: 5.3, take: 0.6, to: fruit }],
    right: [{ t: -1, to: picks }, { t: 0.9, take: 0.3, to: body([0.06, 1.27, 0.3], [-0.6, -0.1, 0.7], [-0.45, -0.75, -0.4], CURVED, [0.7, -0.8, -0.1]) }, { t: 1.9, take: 0.7, to: null }],
    with: (t, p) => {
      // Chews with his mouth shut.
      const c = t > 4.4 ? 0.09 + 0.09 * Math.sin((t - 4.4) * 9.4) : t > 3.75 ? 0.4 : 0;
      p.actor.character.setFace({ jawOpen: c, lipsClose: t > 4.4 ? c * 0.9 : 0 });
    },
  });
  const nest = driver.motion.rig.arms.left;
  hang(driver, 'left', orange.group, new THREE.Vector3().copy(nest.palmPoint).addScaledVector(nest.palm, 0.037).addScaledVector(nest.fingers, 0.02), held(nest, '-thumb', 'palm'));

  const deck = places.coaches_view;
  return [
    {
      name: '2', at: at.cafe,
      acts: [thing(cafe.group), thing(phone.group, () => { phone.update(set.camera); cafe.update(set.camera); terminal.update(set.camera); }), sitting, waiting, { reset: () => {}, update: () => {}, things: [terminal.group] }],
      // From the balcony over the awnings.
      take: { rig: 'shoulder', lens: 40, seed: 22, stop: 5.6, place: from(front, -0.75, 4.75, -1.25), subject: from(table, 0.2, 0.75, 0.05), frame: { x: -0.05, y: -0.05 }, tilt: 1.2 },
    },
    {
      name: '3', at: at.door, acts: [first, other, resident, leaf, thing(house.object)],
      take: { rig: 'shoulder', lens: 58, seed: 33, stop: 4, place: from(door, 2.7, 1.42, 7.6), subject: (t) => (t < 1.6 ? from(door, -0.4, 0.95, 0.5) : from(door, -0.35, 1.28, 0.3)), frame: { x: 0.02, y: -0.04 }, tilt: -0.8 },
    },
    {
      name: '4', at: at.coaches, acts: [thing(parked, () => coach.update(set.camera)), eating, { reset: () => {}, update: () => {}, things: [orange.group] }],
      take: {
        rig: 'sticks', lens: [[0, 120], [1.9, 120], [3.5, 185]], seed: 44, stop: 5.6, place: from(deck, 0, 1.5, 0),
        // The line first. Then the operator finds the man.
        subject: (t) => { const k = Math.min(1, Math.max(0, (t - 1.7) / 1.5)); const s = k * k * (3 - 2 * k); return { x: line.pos.x - 1.6 + (eats.x + 0.55 - line.pos.x + 1.6) * s, y: eats.y + 3.1 - 1.75 * s, z: line.pos.z - 30 + (eats.z - line.pos.z + 30) * s }; },
        focus: [[0, 85], [1.7, 85], [2.9, 31]],
      },
    },
  ];
}
