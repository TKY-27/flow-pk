/**
 * One lump of setfoam through its life: it swells wet and shiny, sets, cracks along lines that were there all the time,
 * and comes down in pieces that leave crumbs.
 *
 *   const f = await Foam.load(loader, flow);  flow.dynamic.add(f.group);
 *   f.update(snapshot);                        // once per frame with its FoamSnapshot
 */
import * as THREE from 'three/webgpu';
import { Rng } from '../core/rng';
import type { FoamSnapshot } from '../sim/pursuit/contract';
import type { HeroLoader, HeroProp } from './hero';

/** Share of the crumbling during which the lump only opens its cracks. */
const CRACKING = 0.35;
const CRUMBS = 26;

interface Chunk {
  node: THREE.Object3D;
  rest: THREE.Vector3;
  away: THREE.Vector3;
  spin: THREE.Vector3;
  delay: number;
}

export class Foam {
  readonly group: THREE.Group;
  private readonly chunks: Chunk[];
  private readonly soft: THREE.Object3D;
  private readonly hard: THREE.Object3D;
  private readonly crumbs: { mesh: THREE.Object3D; at: THREE.Vector3; when: number }[] = [];

  constructor(readonly prop: HeroProp, id = 0) {
    this.group = prop.group;
    const rng = new Rng(4112 + id);
    // No two lumps look alike from the same side.
    prop.group.rotation.y = rng.range(0, 2 * Math.PI);
    this.soft = prop.node('soft');
    this.hard = prop.node('hard');
    this.chunks = Array.from({ length: prop.info['chunks'] as number }, (_, i) => {
      const node = prop.node(`chunk_${i}`);
      const rest = node.position.clone();
      return { node, rest, away: new THREE.Vector3(...prop.info.nodes[`chunk_${i}`]!.slide!), spin: new THREE.Vector3(rng.range(-1, 1), rng.range(-1, 1), rng.range(-1, 1)), delay: rng.range(0, 0.5) * (rest.y > 0.2 ? 0.6 : 1) };
    });
    const kinds = Array.from({ length: prop.info['crumbs'] as number }, (_, i) => prop.node(`crumb_${i}`));
    for (const k of kinds) k.visible = false;
    for (let i = 0; i < CRUMBS; i++) {
      const mesh = rng.pick(kinds).clone();
      const [a, r] = [rng.range(0, 2 * Math.PI), Math.sqrt(rng.next()) * 1.15];
      mesh.rotation.set(rng.range(0, 6), rng.range(0, 6), rng.range(0, 6));
      prop.group.add(mesh);
      this.crumbs.push({ mesh, at: new THREE.Vector3(Math.cos(a) * r, 0, Math.sin(a) * r), when: rng.range(CRACKING, 0.95) });
    }
  }

  static async load(loader: HeroLoader, id = 0): Promise<Foam> {
    return new Foam(await loader.load('foam'), id);
  }

  update(s: Pick<FoamSnapshot, 'phase' | 'position' | 'radius' | 'full' | 'time'>): void {
    const { group } = this;
    group.position.set(s.position.x, s.position.y, s.position.z);
    group.scale.setScalar(s.radius);
    const whole = s.phase === 'flight' || s.phase === 'swell';
    this.soft.visible = whole;
    this.hard.visible = s.phase === 'set';
    const t = s.phase === 'crumble' ? s.time : 0;
    const open = Math.min(1, t / CRACKING);
    // Where the lump stands: it rests a little deeper than its middle, because it flowed.
    const floor = -0.82;
    for (const c of this.chunks) {
      const fall = Math.max(0, (t - CRACKING) / (1 - CRACKING) - c.delay) / (1 - c.delay);
      c.node.visible = s.phase === 'crumble' && fall < 0.98;
      if (!c.node.visible) continue;
      const drop = 4.5 * fall * fall;
      c.node.position.copy(c.rest).addScaledVector(c.away, 0.035 * open + 0.5 * fall);
      c.node.position.y = Math.max(floor + 0.1, c.node.position.y - drop);
      c.node.rotation.set(c.spin.x * fall * 1.8, c.spin.y * fall * 1.8, c.spin.z * fall * 1.8);
      // A piece that lies breaks down into crumbs.
      c.node.scale.setScalar(1 - 0.75 * Math.max(0, (fall - 0.55) / 0.45));
    }
    for (const c of this.crumbs) {
      c.mesh.visible = t > c.when;
      c.mesh.position.copy(c.at).setY(floor + 0.03);
      c.mesh.scale.setScalar(1 / Math.max(s.full, 0.1));
    }
  }

  dispose(): void {
    this.prop.dispose();
  }
}
