/** Where each hero prop stands in `?scene=hero`, from where it is judged, and what moves. */
import * as THREE from 'three/webgpu';
import { Gaivota } from '../props/gaivota';
import type { HeroId, HeroProp } from '../props/hero';
import { Foam } from '../props/foam';
import { Kestrel } from '../props/kestrel';
import type { FlowRenderer } from '../render/renderer';

export interface StageView {
  name: string;
  /** In the object's own space. */
  eye: THREE.Vector3;
  at: THREE.Vector3;
  fov: number;
}
export interface Staged {
  prop: HeroProp;
  views: StageView[];
  /** Closest distance from which the game shows it. */
  near: number;
  move?(time: number, dt: number): void;
}

const v = (x: number, y: number, z: number): THREE.Vector3 => new THREE.Vector3(x, y, z);
const ROOF = 18;
/** Top of the block that small things lie on. */
const TABLE = ROOF + 1.0;
let slot = 0;

function table(flow: FlowRenderer, x: number, z: number): void {
  const m = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.06, 0.6), new THREE.MeshStandardNodeMaterial({ color: 0xa8a59e, roughness: 0.92 }));
  m.position.set(x, TABLE - 0.03, z);
  const leg = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.94, 0.2), m.material);
  leg.position.set(x, TABLE - 0.53, z);
  flow.dynamic.add(m, leg);
}

/** Lays a small object on its own table in a row across the roof. Returns the middle of the table top. */
function lay(flow: FlowRenderer, prop: HeroProp, y: number, turn = 0): void {
  const x = 405 + slot * 1.6;
  slot++;
  table(flow, x, -262);
  prop.group.position.set(x, TABLE + y, -262);
  prop.group.rotation.y = turn;
}

/** Views of a small thing: in the hand, at arm's length, across a room, from the side away from the sun. */
function handViews(size: number, near: number): StageView[] {
  const o = v(0, 0, 0);
  return [
    { name: 'near', eye: v(-0.35, 0.75, 0.6).normalize().multiplyScalar(near), at: o, fov: 40 },
    { name: 'arm', eye: v(0.5, 0.6, 0.75).normalize().multiplyScalar(near * 2), at: o, fov: 40 },
    { name: 'shade', eye: v(0.6, 0.45, -0.7).normalize().multiplyScalar(near * 1.3), at: o, fov: 40 },
    { name: 'low', eye: v(-0.8, 0.12, 0.6).normalize().multiplyScalar(near * 1.2 + size * 0.3), at: o, fov: 40 },
    { name: 'far', eye: v(-0.4, 0.5, 0.8).normalize().multiplyScalar(3), at: o, fov: 30 },
  ];
}

/** The game's eye heights around a helicopter that stands on the roof, and the seats inside it. */
function helicopterViews(): StageView[] {
  const w = (name: string, eye: THREE.Vector3, at: THREE.Vector3, fov: number): StageView => ({ name, eye, at, fov });
  return [
    w('quarter', v(6.2, 1.5, -6.5), v(0.2, 1.75, -0.4), 60),
    w('port', v(-8.5, 1.5, 0.6), v(0, 1.75, 1.6), 74),
    w('rear', v(5.5, 1.2, 8.5), v(0, 1.9, 1.5), 60),
    w('nose', v(-1.4, 1.35, -5.4), v(0, 1.45, 0), 55),
    w('jump', v(-3.2, 2.3, -0.5), v(-0.4, 1.0, -0.3), 90),
    w('skid', v(-1.75, 1.0, -0.9), v(-0.9, 0.15, -0.1), 80),
    w('sill', v(-1.15, 1.35, -0.35), v(0.35, 0.75, -0.25), 90),
    w('seat', v(-0.405, 1.715, 0.51), v(0.2, 1.25, -1.6), 90),
    w('door', v(-0.36, 1.7, 0.46), v(-1.9, 1.15, -0.35), 90),
    w('across', v(-0.405, 1.7, 0.5), v(1.0, 1.2, -0.15), 90),
    w('lap', v(-0.4, 1.7, 0.48), v(-0.25, 0.75, -0.25), 90),
    w('pilot', v(0.365, 1.7, -1.27), v(0.28, 1.25, -2.05), 80),
    w('panel', v(0.3, 1.42, -1.52), v(0.3, 1.19, -2.05), 50),
    w('hub', v(1.7, 3.3, -1.6), v(0, 3.0, 0), 55),
    w('tail', v(-2.6, 2.6, 5.4), v(0, 2.3, 6.1), 60),
    w('far', v(48, 14, -60), v(0, 1.6, 0), 25),
    w('under', v(-4.5, -5.5, -7), v(0, 2.2, 0.5), 62),
    w('five', v(-240, 95, -430), v(0, 1.6, 0), 12),
    w('disc', v(-7, 3.6, -10), v(0, 2.8, 0), 40),
    w('sunward', v(9, 1.0, -7), v(-1, 1.8, 0), 60),
  ];
}

type Setup = (prop: HeroProp, flow: FlowRenderer, params: URLSearchParams) => Omit<Staged, 'prop'>;
/** These stand in the street below the block. */
const STREET = new Set<string>(['coach', 'coach_far', 'van', 'column']);

/** Anything without a place of its own: small things on a table, large ones on the roof. */
const plain: Setup = (prop, flow, params) => {
  const [lo, hi] = prop.info.bounds.map((b) => v(...b)) as [THREE.Vector3, THREE.Vector3];
  const size = hi.clone().sub(lo).length();
  const middle = lo.clone().add(hi).multiplyScalar(0.5);
  for (const [name, share] of (params.get('slide') ?? '').split(',').filter(Boolean).map((x) => x.split(':') as [string, string])) prop.slide(name, Number(share));
  for (const [name, angle] of (params.get('turn') ?? '').split(',').filter(Boolean).map((x) => x.split(':') as [string, string])) prop.turn(name, Number(angle));
  if (size < 0.7) lay(flow, prop, -lo.y, 0.5);
  else prop.group.position.set(...((STREET.has(prop.id) && !params.has('roof') ? [383.5, 0.02 - lo.y, -262] : [411, ROOF + 0.02 - lo.y, -262]) as V));
  if (params.has('yaw')) prop.group.rotation.y = THREE.MathUtils.degToRad(Number(params.get('yaw')));
  if (params.has('up')) prop.group.position.y += Number(params.get('up'));
  for (const name of prop.lamps.keys()) prop.lamp(name, Number(params.get('lamps') ?? 1.2), /red|warn/.test(name) ? 0xff2010 : 0xffffff);
  const around = (name: string, d: V, k: number, fov = 40): StageView => ({ name, eye: middle.clone().add(v(...d).normalize().multiplyScalar(size * k)), at: middle, fov });
  return {
    near: size * 0.8,
    views: [around('front', [-0.35, 0.35, -1], 1.5), around('quarter', [-1, 0.5, -0.7], 1.5), around('side', [1, 0.15, -0.15], 1.5), around('back', [0.4, 0.4, 1], 1.5), around('top', [0.1, 1, -0.3], 1.5), around('close', [-0.5, 0.6, -0.9], 0.8), around('mid', [-0.8, 0.3, -1], 5)],
  };
};
type V = [number, number, number];

const setups: Partial<Record<string, Setup>> = {
  gaivota(prop, flow, params) {
    const heli = new Gaivota(prop, flow);
    const speed = Number(params.get('rotor') ?? 0);
    const up = Number(params.get('up') ?? 0);
    const flight = { speed, load: up > 0 ? 0.7 : 0.2, weight: up > 0 ? 0 : 1 };
    prop.group.position.set(408.6, ROOF + 0.02 + up, -262.5);
    prop.group.rotation.set(up > 0 ? -0.06 : 0, THREE.MathUtils.degToRad(Number(params.get('yaw') ?? 200)), up > 0 ? 0.05 : 0);
    heli.door('l', Number(params.get('door') ?? 1));
    heli.door('r', Number(params.get('door_r') ?? 0));
    if (params.has('crew')) heli.crewDoor('r', Number(params.get('crew')));
    return {
      near: 0.7, views: helicopterViews(),
      move(time, dt) {
        heli.update(dt, flight);
        heli.lights(time, speed > 0);
        heli.instruments({ airspeed: speed * 38 + 1.5 * Math.sin(time), altitude: 214, climb: -120, heading: 184, pitch: 2, roll: up > 0 ? 3 : 0, torque: 20 + 48 * flight.load, fuel: 168 }, flight);
      },
    };
  },
  foam(prop, _flow, params) {
    const f = new Foam(prop, 3);
    const phase = (params.get('phase') ?? 'set') as 'swell' | 'set' | 'crumble';
    const p = v(411, ROOF + 0.95, -262);
    prop.group.position.copy(p);
    prop.group.rotation.y = 0;
    const w = (name: string, eye: THREE.Vector3, fov: number): StageView => ({ name, eye, at: v(0, -0.1, 0), fov });
    return {
      near: 0.8, views: [w('near', v(-1.3, 0.7, 1.6), 60), w('room', v(-2.4, 0.9, 3.4), 55), w('shade', v(2.6, 0.8, -2.0), 55), w('hand', v(-0.7, 0.35, 1.25), 45)],
      move: () => f.update({ phase, position: p, radius: Number(params.get('radius') ?? 1.2), full: 1.35, time: Number(params.get('time') ?? 0.5) }),
    };
  },
  coach(prop, flow, params) {
    for (const door of ['front', 'middle']) {
      const open = Number(params.get('door') ?? 1);
      prop.slide(`door_${door}`, open);
      if (open > 0) prop.node(`door_${door}`).position.x += (prop.info.nodes[`door_${door}`] as unknown as { out: V }).out[0];
    }
    const base = plain(prop, flow, params);
    const w = (name: string, eye: THREE.Vector3, at: THREE.Vector3, fov: number): StageView => ({ name, eye, at, fov });
    return { ...base, near: 3, views: [w('kerb', v(5.2, 1.65, -8.2), v(0.4, 1.7, -2.5), 60), w('door', v(3.4, 1.65, -5.2), v(-0.5, 1.7, -4.6), 60), w('driver', v(-3.0, 2.1, -6.6), v(-0.7, 1.8, -4.8), 50), w('along', v(3.0, 1.65, 9), v(1.2, 1.8, -4), 50), w('aisle', v(0.05, 2.55, -4.3), v(0, 1.9, 2), 80), w('left', v(-6.5, 1.7, -3.5), v(0, 1.7, 0), 74)] };
  },
  kestrel(prop, flow, params) {
    const k = new Kestrel(prop, flow);
    const p = v(411, ROOF + Number(params.get('up') ?? 5), -262);
    const throttle = Number(params.get('throttle') ?? 0.5);
    const tether = params.has('tether') ? { end: p.clone().add(v(-1.2, -3.6, -2.2)), held: true, strain: Number(params.get('tether')), charge: 0.5 } : null;
    prop.group.position.copy(p);
    const w = (name: string, eye: THREE.Vector3, at: THREE.Vector3, fov: number): StageView => ({ name, eye, at, fov });
    return {
      near: 0.8,
      views: [
        w('sky', v(-2.4, -3.0, -4.6), v(0, 0, 0), 40), w('close', v(-0.75, -0.25, -0.95), v(0, -0.02, 0), 50), w('above', v(0.8, 0.8, 0.7), v(0, 0, 0), 48),
        w('belly', v(0.35, -0.75, -0.35), v(0, -0.02, 0), 55), w('ball', v(0.18, -0.12, -0.42), v(0, -0.05, -0.1), 38), w('twenty', v(-9, -5, -17), v(0, 0, 0), 30), w('sixty', v(-20, -6, -56), v(0, 0, 0), 20),
      ],
      move(time, dt) {
        k.update({ position: { x: p.x, y: p.y + 0.04 * Math.sin(time * 1.3), z: p.z }, yaw: Number(params.get('yaw') ?? 0) * Math.PI / 180, pitch: -0.10, roll: 0.05, throttle, gaze: { x: p.x - 3, y: ROOF + 1, z: p.z - 7 }, intent: throttle > 0 ? 'track' : 'wreck', sees: true, tether }, dt);
      },
    };
  },
  pistol(prop, flow, params) {
    lay(flow, prop, 0.0175, 0.6);
    // On its left side on the table; the same views again with the gun held in front of the eye.
    prop.group.rotation.set(0, 0.6, Math.PI / 2);
    const held = params.has('held');
    if (held) {
      prop.group.position.y = ROOF + 1.5;
      prop.group.rotation.set(0, THREE.MathUtils.degToRad(Number(params.get('yaw') ?? 60)), 0);
    }
    if (params.has('open')) prop.slide('slide', Number(params.get('open')));
    if (params.has('cocked')) prop.turn('hammer', Number(params.get('cocked')) * prop.info.nodes['hammer']!.range![1]);
    if (params.has('mag')) prop.slide('magazine', Number(params.get('mag')));
    const m = v(0, 0.01, -0.03);
    return {
      near: 0.28, views: [
        ...handViews(0.2, 0.34).map((x) => ({ ...x, at: m })),
        { name: 'aim', eye: v(0, 0.0632, 0.36), at: v(0, 0.0606, -0.3), fov: 74 },
        { name: 'hip', eye: v(-0.17, 0.19, 0.30), at: v(-0.02, 0.0, -0.25), fov: 80 },
        { name: 'left', eye: v(-0.33, 0.09, 0.0), at: m, fov: 36 },
        { name: 'right', eye: v(0.33, 0.09, 0.03), at: m, fov: 36 },
        { name: 'marks', eye: v(-0.17, 0.09, -0.05), at: v(0, 0.035, -0.05), fov: 32 },
        { name: 'back', eye: v(-0.09, 0.12, 0.17), at: v(0, 0.035, 0.02), fov: 34 },
        { name: 'sights', eye: v(0, 0.0632, 0.36), at: v(0, 0.0606, -0.3), fov: 14 },
        { name: 'muzzle', eye: v(0.12, 0.10, -0.33), at: m, fov: 36 },
      ],
    };
  },
  can(prop, flow) {
    lay(flow, prop, 0.012);
    prop.turn('lid', 0.5);
    return { near: 0.2, views: [...handViews(0.1, 0.28), { name: 'label', eye: v(0.02, 0.17, 0.10), at: v(0, 0.01, 0), fov: 44 }, { name: 'rim', eye: v(-0.13, 0.05, 0.09), at: v(0, 0, 0), fov: 40 }] };
  },
};

export function stage(id: HeroId, prop: HeroProp, flow: FlowRenderer, params: URLSearchParams): Staged {
  return { prop, ...(setups[id] ?? plain)(prop, flow, params) };
}
