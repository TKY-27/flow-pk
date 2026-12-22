/** Where each hero prop stands in `?scene=hero`, from where it is judged, and what moves. */
import * as THREE from 'three/webgpu';
import { Gaivota } from '../props/gaivota';
import type { HeroId, HeroProp } from '../props/hero';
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
  ];
}

type Setup = (prop: HeroProp, flow: FlowRenderer, params: URLSearchParams) => Omit<Staged, 'prop'>;
const setups: Partial<Record<string, Setup>> = {
  gaivota(prop, flow, params) {
    const heli = new Gaivota(prop, flow);
    const speed = Number(params.get('rotor') ?? 0);
    const up = Number(params.get('up') ?? 0);
    const flight = { speed, load: up > 0 ? 0.7 : 0.2, weight: up > 0 ? 0 : 1 };
    prop.group.position.set(414.2, ROOF + 0.02 + up, -260.5);
    prop.group.rotation.set(up > 0 ? -0.06 : 0, THREE.MathUtils.degToRad(Number(params.get('yaw') ?? 62)), up > 0 ? 0.05 : 0);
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
  can(prop, flow) {
    lay(flow, prop, 0.012);
    prop.turn('lid', 0.5);
    return { near: 0.25, views: handViews(0.1, 0.28) };
  },
};

export function stage(id: HeroId, prop: HeroProp, flow: FlowRenderer, params: URLSearchParams): Staged {
  const setup = setups[id];
  if (!setup) throw new Error(`hero-stage.ts has no place for "${id}"`);
  return { prop, ...setup(prop, flow, params) };
}
