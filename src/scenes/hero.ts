/**
 * Hero props in the running renderer, on the baked roof under the game's sun.
 * ?only=can,pistol loads a few  ?rotor=0..1 share of flight speed  ?fly=1 lifts the helicopter off  ?door=0..1
 * ?optics=plain  ?debug=normal|albedo|occlusion|roughness
 */
import * as THREE from 'three/webgpu';
import type { App, AppScene, View } from '../core/app';
import { Rng } from '../core/rng';
import { HeroLoader, type HeroId, type HeroProp } from '../props/hero';
import index from '../props/hero.json';
import { FlowRenderer, PLAIN_CAMERA, QUALITY, type DebugView } from '../render/renderer';
import { stage, type Staged } from './hero-stage';

let app: App;
let flow: FlowRenderer;
let lastDt = 0;
let clock = 0;
const views: View[] = [];
const staged: Staged[] = [];

/** A pose that looks from `eye` at `target`. */
export function look(name: string, eye: THREE.Vector3, target: THREE.Vector3, fov: number): View {
  const d = target.clone().sub(eye).normalize();
  return { name, pos: eye.toArray() as [number, number, number], yaw: Math.atan2(-d.x, -d.z), pitch: Math.asin(d.y), fov };
}

const scene: AppScene = {
  async init(a) {
    app = a;
    const p = app.params;
    flow = await FlowRenderer.create(app, { ...QUALITY.high, minScale: QUALITY.high.scale });
    if (p.get('optics') === 'plain') flow.optics = { ...PLAIN_CAMERA };
    flow.debugView = (p.get('debug') ?? 'none') as DebugView;
    await flow.loadWorld('/assets/block');
    const loader = new HeroLoader(flow);
    const wanted = (p.get('only')?.split(',') ?? Object.keys(index)) as HeroId[];
    for (const id of wanted) {
      const prop: HeroProp = await loader.load(id);
      flow.dynamic.add(prop.group);
      const s = stage(id, prop, flow, p);
      prop.group.updateMatrixWorld(true);
      staged.push(s);
      for (const v of s.views) {
        const toWorld = (q: THREE.Vector3): THREE.Vector3 => prop.group.localToWorld(q.clone());
        views.push(look(`${id}-${v.name}`, toWorld(v.eye), toWorld(v.at), v.fov));
      }
    }
    const first = views[0];
    if (first) {
      app.camera.position.set(...first.pos);
      app.camera.rotation.set(first.pitch, first.yaw, 0, 'YXZ');
    }
  },
  frame(dt) {
    lastDt = dt;
    clock += dt;
    flow.time += dt;
    for (const s of staged) {
      s.move?.(clock, dt);
      s.prop.update(app.camera);
    }
  },
  render() {
    flow.render(app.camera, lastDt);
  },
  views: () => views,
  /** Around a randomly picked object, from as near as it is ever seen to eight times that. */
  randomViews: (count, seed) => {
    const rng = new Rng(seed);
    return Array.from({ length: count }, (_, i) => {
      const s = rng.pick(staged);
      const [lo, hi] = s.prop.info.bounds.map((b) => new THREE.Vector3(...b)) as [THREE.Vector3, THREE.Vector3];
      const centre = lo.clone().add(hi).multiplyScalar(0.5);
      const size = Math.max(hi.clone().sub(lo).length() / 2, 0.08);
      const d = s.near * 8 ** rng.next();
      const turn = rng.range(-Math.PI, Math.PI);
      const lift = rng.range(-0.15, 0.9);
      const eye = centre.clone().add(new THREE.Vector3(Math.sin(turn) * Math.cos(lift), Math.sin(lift), Math.cos(turn) * Math.cos(lift)).multiplyScalar(size + d));
      const w = (q: THREE.Vector3): THREE.Vector3 => s.prop.group.localToWorld(q);
      const v = look(`random-${i}`, w(eye), w(centre), rng.range(35, 65));
      v.pos[1] = Math.max(v.pos[1], 18.25);
      return v;
    });
  },
};

export default scene;
