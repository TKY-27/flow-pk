/** Where each hero prop stands in `?scene=hero`, from where it is judged, and what moves. */
import * as THREE from 'three/webgpu';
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

type Setup = (prop: HeroProp, flow: FlowRenderer, params: URLSearchParams) => Omit<Staged, 'prop'>;
const setups: Partial<Record<string, Setup>> = {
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
