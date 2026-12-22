/** A leaf of the city that moves. The city leaves the opening empty and says where the hinge is. */
import * as THREE from 'three/webgpu';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { assetUrl, fetchAsset } from '../core/fetch';
import type { V3 } from '../sim/vec';

export interface Doorway {
  kind: string;
  /** Middle of the threshold. */
  pos: [number, number, number];
  /** The way it faces, outward. */
  yaw: number;
  hinge?: [number, number, number];
  prop?: string;
}

/** Roughness and metalness of the few materials leaves are made of. */
const LOOK: Readonly<Record<string, [number, number]>> = { galvanised: [0.5, 0.75], timber_oak: [0.55, 0], aluminium_brushed: [0.35, 0.9] };

export class Door {
  readonly object = new THREE.Group();
  private readonly closed: number;
  /** +1 opens anticlockwise from above. */
  private readonly way: 1 | -1;

  private constructor(leaf: THREE.Object3D, at: V3, yaw: number, readonly left: boolean) {
    this.object.position.set(at.x, at.y, at.z);
    this.object.add(leaf);
    this.closed = yaw;
    this.way = left ? 1 : -1;
    this.open(0);
  }

  /** Radians from shut. Positive swings out of the building. */
  open(angle: number): void {
    this.object.rotation.y = this.closed + this.way * angle;
  }

  /** A point on the leaf: metres from the hinge along it, up from the threshold, and out of its outer face. */
  point(along: number, up: number, out: number): THREE.Vector3 {
    this.object.updateMatrixWorld();
    return this.object.localToWorld(new THREE.Vector3(this.left ? along : -along, up, -out));
  }

  static async load(d: Doorway, base = '/assets/world'): Promise<Door> {
    if (!d.prop || !d.hinge) throw new Error(`The door at ${d.pos.join(', ')} does not move`);
    const [file, table] = await Promise.all([
      fetchAsset(`${base}/props/${d.prop}.lod0.glb`).then((r) => r.arrayBuffer()).then((b) => new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(b, '')),
      fetchAsset('/assets/textures/materials.json').then((r) => r.json() as Promise<{ materials: Surface[] }>),
    ]);
    // Seen from outside, is the hinge on the left? The prop has it there: its leaf runs along +X with −Z outside.
    const across = (d.pos[0] - d.hinge[0]) * Math.cos(d.yaw) - (d.pos[2] - d.hinge[2]) * Math.sin(d.yaw);
    const left = across > 0;
    const leaf = new THREE.Group();
    const jobs: Promise<void>[] = [];
    file.scene.updateMatrixWorld(true);
    file.scene.traverse((o) => {
      if (o instanceof THREE.Mesh) jobs.push(...split(o, table.materials, left, leaf));
    });
    await Promise.all(jobs);
    return new Door(leaf, { x: d.hinge[0], y: d.hinge[1], z: d.hinge[2] }, d.yaw, left);
  }
}

interface Surface {
  id: number;
  name: string;
  /** Metres of one repeat. */
  tile: number;
}

/** One mesh per material, mirrored when the hinge is on the other side. */
function split(mesh: THREE.Mesh, names: readonly Surface[], left: boolean, into: THREE.Group): Promise<void>[] {
  const g = mesh.geometry as THREE.BufferGeometry;
  const index = g.index!;
  const ids = (g.getAttribute('_mat') ?? g.getAttribute('_MAT')) as THREE.BufferAttribute;
  const p = g.getAttribute('position');
  const n = g.getAttribute('normal');
  const uv = g.getAttribute('uv');
  const by = new Map<number, number[]>();
  for (let i = 0; i < index.count; i += 3) {
    const id = Math.round(ids.getX(index.getX(i)));
    const list = by.get(id) ?? [];
    by.set(id, list);
    const order = left ? [0, 1, 2] : [0, 2, 1];
    for (const k of order) list.push(index.getX(i + k));
  }
  const side = left ? 1 : -1;
  const at = new THREE.Vector3();
  const position = new Float32Array(p.count * 3);
  const normal = new Float32Array(p.count * 3);
  const plane = new Float32Array(p.count * 2);
  for (let i = 0; i < p.count; i++) {
    at.fromBufferAttribute(p, i).applyMatrix4(mesh.matrixWorld);
    position.set([at.x * side, at.y, at.z], i * 3);
    at.fromBufferAttribute(n, i).transformDirection(mesh.matrixWorld);
    normal.set([at.x * side, at.y, at.z], i * 3);
    plane.set([uv.getX(i), uv.getY(i)], i * 2);
  }
  return [...by].map(async ([id, list]) => {
    const { name, tile } = names.find((m) => m.id === id) ?? { name: 'steel_painted_dark', tile: 1 };
    const [roughness, metalness] = LOOK[name] ?? [0.55, 0];
    const map = await new THREE.TextureLoader().loadAsync(assetUrl(`/assets/textures/${name}.color.avif`));
    map.wrapS = map.wrapT = THREE.RepeatWrapping;
    map.colorSpace = THREE.SRGBColorSpace;
    map.anisotropy = 8;
    map.repeat.setScalar(1 / tile);
    const part = new THREE.BufferGeometry();
    part.setAttribute('position', new THREE.BufferAttribute(position, 3));
    part.setAttribute('normal', new THREE.BufferAttribute(normal, 3));
    part.setAttribute('uv', new THREE.BufferAttribute(plane, 2));
    part.setIndex(list);
    const m = new THREE.Mesh(part, new THREE.MeshStandardNodeMaterial({ map, roughness, metalness }));
    m.castShadow = m.receiveShadow = true;
    into.add(m);
  });
}
