/**
 * Loads the objects built by pipeline/props. Names, pivots and contact points are in hero.json and docs/props.md.
 *
 *   const props = new HeroLoader(flow);
 *   const can = await props.load('can');
 *   flow.dynamic.add(can.group);
 *   can.node('lid').rotation.y = 0.4;
 *   can.update(camera);            // detail level by distance
 */
import * as THREE from 'three/webgpu';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { fetchAsset } from '../core/fetch';
import type { ClearItem } from '../render/clear';
import type { FlowRenderer } from '../render/renderer';
import index from './hero.json';
import { heroMaterial, type Lamp, type Maps } from './material';

export type HeroId = keyof typeof index;
const BASE = '/assets/hero';

type Vec = [number, number, number];
interface Entry {
  atlases: string[];
  triangles: number[];
  bounds: [Vec, Vec];
  nodes: Record<string, { parent: string; pivot: Vec; axis?: Vec; range?: [number, number]; slide?: Vec; travel?: number }>;
  points?: Record<string, Vec>;
  /** Distances in metres at which the next detail level takes over, for a 60 degree lens at 1080p. */
  lod?: number[];
  [key: string]: unknown;
}

/** Colours of panes by material name. Row a of `fsPane`: tint, thickness; row b: scratches, dust, grease, tile in metres; c: mirror. */
const PANES: Record<string, number[]> = {
  glass: [0.94, 0.96, 0.955, 0.3, 0.45, 0.05, 0.3, 0.7, 1],
  glass_tinted: [0.42, 0.50, 0.50, 0.5, 0.45, 0.08, 0.32, 0.7, 1],
  glass_coated: [0.9, 0.9, 0.92, 0.3, 0.04, 0.02, 0.06, 0.2, 0.25],
  glass_privacy: [0.20, 0.23, 0.23, 0.55, 0.2, 0.16, 0.2, 1.1, 1],
  glass_dark: [0.10, 0.11, 0.12, 0.6, 0.25, 0.35, 0.3, 1.1, 1],
};

export class HeroProp {
  readonly group: THREE.Group;
  readonly lamps = new Map<string, Lamp>();
  /** Panes and other see-through parts by material name. */
  readonly panes: ClearItem[] = [];
  private readonly rest = new Map<string, THREE.Vector3>();
  private readonly meshes: { geometry: THREE.BufferGeometry; lods: [number, number][] }[] = [];
  private level = -1;

  constructor(readonly id: HeroId, readonly info: Entry, root: THREE.Object3D, private readonly flow: FlowRenderer) {
    this.group = new THREE.Group();
    this.group.name = id;
    this.group.add(root);
    root.traverse((o) => {
      this.rest.set(o.name, o.position.clone());
      if (!(o instanceof THREE.Mesh)) return;
      const lods = (o.geometry.userData as { lods?: [number, number][] }).lods;
      if (lods) this.meshes.push({ geometry: o.geometry, lods });
    });
    this.setLod(0);
  }

  node(name: string): THREE.Object3D {
    const n = this.group.getObjectByName(name);
    if (!n) throw new Error(`Prop "${this.id}" has no node "${name}"`);
    return n;
  }

  /** Turns a part about its own axis, radians from rest. */
  turn(name: string, angle: number): void {
    const axis = this.info.nodes[name]?.axis;
    if (!axis) throw new Error(`"${this.id}.${name}" has no axis`);
    this.node(name).quaternion.setFromAxisAngle(new THREE.Vector3(...axis), angle);
  }

  /** Moves a sliding part by 0..1 of its travel. */
  slide(name: string, share: number): void {
    const n = this.info.nodes[name];
    if (!n?.slide) throw new Error(`"${this.id}.${name}" does not slide`);
    this.node(name).position.copy(this.rest.get(name)!).addScaledVector(new THREE.Vector3(...n.slide), share * (n.travel ?? 0));
  }

  /** A named point of the object in its own space. */
  point(name: string): THREE.Vector3 {
    const p = this.info.points?.[name];
    if (!p) throw new Error(`Prop "${this.id}" has no point "${name}"`);
    return new THREE.Vector3(...p);
  }

  lamp(name: string, strength: number, color?: THREE.ColorRepresentation): void {
    const l = this.lamps.get(name);
    if (!l) throw new Error(`Prop "${this.id}" has no lamp "${name}"`);
    l.strength.value = strength;
    if (color !== undefined) l.color.set(color);
  }

  setLod(level: number): void {
    if (level === this.level) return;
    this.level = level;
    for (const { geometry, lods } of this.meshes) {
      const [start, count] = lods[Math.min(level, lods.length - 1)]!;
      geometry.setDrawRange(start, count);
    }
  }

  /** Picks the detail level for a camera. Call once per frame for objects that move or are walked past. */
  update(camera: THREE.PerspectiveCamera): void {
    const d = camera.getWorldPosition(new THREE.Vector3()).distanceTo(this.group.getWorldPosition(new THREE.Vector3())) * (Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2) / 0.577);
    const steps = this.info.lod ?? [];
    let level = 0;
    // A little hysteresis, or an object that hovers at the limit flickers between two levels.
    while (level < steps.length && d > steps[level]! * (level < this.level ? 0.92 : 1)) level++;
    this.setLod(level);
  }

  /** Buffers stay: other instances draw from them. */
  dispose(): void {
    this.group.removeFromParent();
    for (const p of this.panes) this.flow.clear.remove(p);
  }
}

export class HeroLoader {
  private readonly gltf = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  private readonly maps = new Map<string, Promise<Maps>>();
  private marks: Promise<void> | null = null;

  constructor(private readonly flow: FlowRenderer) {}

  private images(atlas: string): Promise<Maps> {
    let m = this.maps.get(atlas);
    if (!m) this.maps.set(atlas, (m = this.flow.textures.object(`${BASE}/${atlas}`)));
    return m;
  }

  /** Files that have arrived: the tree with its geometry, and the images of every material but glass. */
  private readonly bases = new Map<HeroId, { root: THREE.Object3D; maps: Map<string, Maps>; plain: Map<string, THREE.Material> }>();
  private readonly coming = new Map<HeroId, Promise<void>>();

  /** Brings the files of an object, so that `make` can be called at any moment after it. */
  fetch(id: HeroId): Promise<void> {
    let p = this.coming.get(id);
    if (!p) {
      this.coming.set(id, (p = this.open(id)));
      p.catch(() => this.coming.delete(id)); // the next one tries again
    }
    return p;
  }

  private async open(id: HeroId): Promise<void> {
    const file = await this.gltf.parseAsync(await (await fetchAsset(`${BASE}/${id}.glb`)).arrayBuffer(), '');
    const root = file.scene.children[0];
    if (!root) throw new Error(`${id}.glb is empty`);
    const maps = new Map<string, Maps>();
    const jobs: Promise<unknown>[] = [];
    root.traverse((o) => {
      if (!(o instanceof THREE.Mesh)) return;
      const { name } = o.material as THREE.Material;
      const geometry = o.geometry as THREE.BufferGeometry;
      for (const [key, a] of Object.entries(geometry.attributes)) {
        // WebGPU has no three-component short attribute, so normals become floats.
        if (a.array instanceof Float32Array && !('isInterleavedBufferAttribute' in a)) continue;
        const f = new Float32Array(a.count * a.itemSize);
        for (let i = 0; i < a.count; i++) for (let k = 0; k < a.itemSize; k++) f[i * a.itemSize + k] = a.getComponent(i, k);
        geometry.setAttribute(key, new THREE.BufferAttribute(f, a.itemSize));
      }
      if (name.startsWith('glass')) this.marks ??= this.flow.textures.plain(`${BASE}/marks.avif`).then((t) => this.flow.clear.setMarks(t));
      else jobs.push(this.images(name.split('#')[0]!).then((m) => maps.set(name, m)));
    });
    await Promise.all([...jobs, this.marks]);
    this.bases.set(id, { root, maps, plain: new Map() });
  }

  /** A new instance of something fetched. Buffers and images are shared; detail level, lamps and moving parts are its own. */
  make(id: HeroId): HeroProp {
    const base = this.bases.get(id);
    if (!base) throw new Error(`"${id}" has not been fetched`);
    const root = base.root.clone(true);
    const lamps = new Map<string, Lamp>();
    const lit = new Map<string, THREE.Material>();
    const see: [THREE.Mesh, string][] = [];
    root.traverse((o) => {
      if (!(o instanceof THREE.Mesh)) return;
      const { name } = o.material as THREE.Material;
      const whole = o.geometry as THREE.BufferGeometry;
      const geometry = (o.geometry = new THREE.BufferGeometry());
      for (const [key, a] of Object.entries(whole.attributes)) geometry.setAttribute(key, a);
      geometry.setIndex(whole.index);
      geometry.userData = whole.userData;
      geometry.boundingBox = whole.boundingBox;
      geometry.boundingSphere = whole.boundingSphere;
      if (name.startsWith('glass')) return void see.push([o, name]);
      const lampName = name.split('#')[1];
      const known = lampName ? lit : base.plain;
      let material = known.get(name);
      if (!material) {
        let lamp: Lamp | undefined;
        if (lampName) lamps.set(lampName, (lamp = { color: new THREE.Color(1, 1, 1), strength: { value: 0 } }));
        known.set(name, (material = heroMaterial(base.maps.get(name)!, lamp)));
      }
      o.material = material;
    });
    const prop = new HeroProp(id, index[id] as unknown as Entry, root, this.flow);
    lamps.forEach((l, k) => prop.lamps.set(k, l));
    for (const [mesh, name] of see) {
      prop.panes.push(this.flow.clear.add(mesh, 'pane', PANES[name] ?? PANES.glass!));
      // The mesh stays in the tree for its matrix; the renderer must not draw it as a solid.
      mesh.layers.disableAll();
    }
    return prop;
  }

  async load(id: HeroId): Promise<HeroProp> {
    await this.fetch(id);
    return this.make(id);
  }
}
