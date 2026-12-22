/**
 * Loads cast members built by pipeline/characters. Every character shares the skeleton in skeleton.json, so one
 * animation system drives them all. See docs/characters.md for joint names, axes and rest pose.
 */
import * as THREE from 'three/webgpu';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/examples/jsm/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import transcoderScript from 'three/examples/jsm/libs/basis/basis_transcoder.js?url';
import transcoderWasm from 'three/examples/jsm/libs/basis/basis_transcoder.wasm?url';
import skeleton from './skeleton.json';
import { characterMaterial, type Look, type TextureSource } from './materials';

const files = import.meta.glob<string>('./*.{glb,ktx2}', { query: '?url', import: 'default', eager: true });

/** URL of a shipped character file by bare name, such as `skin-olive.ktx2`. */
function fileUrl(name: string): string {
  const url = files[`./${name}`];
  if (!url) throw new Error(`Character file "${name}" is missing from src/character/assets`);
  return url;
}

export interface JointAxes {
  /** Unit vector along the bone at rest, model space. */
  bone: THREE.Vector3;
  /** A positive turn about this curls a finger, bends an elbow or knee, or lifts the toes. */
  flex: THREE.Vector3;
}

const axes = new Map<string, JointAxes>(
  Object.entries(skeleton.axes).map(([name, a]) => [name, { bone: new THREE.Vector3().fromArray(a.bone), flex: new THREE.Vector3().fromArray(a.flex) }]),
);

const twist = new THREE.Quaternion();
const identity = new THREE.Quaternion();
const total = new THREE.Quaternion();
const direction = new THREE.Vector3();
const roll = new THREE.Euler();

interface Roll {
  joint: THREE.Object3D;
  driver: THREE.Object3D;
  axis: THREE.Vector3;
  share: number;
}

export class Character {
  readonly group: THREE.Group;
  readonly joints = new Map<string, THREE.Object3D>();
  readonly height: number;
  private readonly lods: THREE.Object3D[] = [];
  private readonly rolls: Roll[] = [];

  constructor(readonly id: string, root: THREE.Group, height: number) {
    this.group = root;
    this.height = height;
    for (const name of skeleton.joints) {
      const joint = root.getObjectByName(name);
      if (!joint) throw new Error(`Character "${id}" lacks joint "${name}"`);
      this.joints.set(name, joint);
    }
    for (let i = 0; ; i++) {
      const lod = root.getObjectByName(`lod${i}`);
      if (!lod) break;
      this.lods.push(lod);
    }
    for (const [name, [driver, share]] of Object.entries(skeleton.rolls) as [string, [string, number]][]) {
      // Hands and feet twist about the bone that ends in them, arms and thighs about their own.
      const about = driver.replace('Hand', 'Forearm').replace('Foot', 'Calf');
      this.rolls.push({ joint: this.joint(name), driver: this.joint(driver), axis: this.axes(about).bone, share });
    }
    this.setLod(0);
  }

  joint(name: string): THREE.Object3D {
    const j = this.joints.get(name);
    if (!j) throw new Error(`No joint "${name}"`);
    return j;
  }

  axes(name: string): JointAxes {
    const a = axes.get(name);
    if (!a) throw new Error(`Joint "${name}" has no named axes`);
    return a;
  }

  get lodCount(): number {
    return this.lods.length;
  }

  /** 0 first person, 1 near, 2 middle, 3 far. */
  setLod(level: number): void {
    this.lods.forEach((lod, i) => (lod.visible = i === Math.min(level, this.lods.length - 1)));
  }

  /** Meshes by name on one level, for example to hide `head` in first person. */
  mesh(name: string, level = 0): THREE.Object3D | undefined {
    return this.lods[level]?.children.find((c) => c.name.startsWith(name));
  }

  /** Sets face shapes by name, 0..1, for example `{ blinkLeft: 1, jawOpen: 0.4 }`. Names not given return to rest. */
  setFace(weights: Record<string, number>): void {
    for (let level = 0; level < 2; level++) {
      const head = this.mesh('head', level) as THREE.SkinnedMesh | undefined;
      if (!head?.morphTargetDictionary || !head.morphTargetInfluences) continue;
      for (const [name, i] of Object.entries(head.morphTargetDictionary)) head.morphTargetInfluences[i] = weights[name] ?? 0;
    }
  }

  /**
   * Lets the collarbones follow the arms, as they do in life: about a fifth of the arm's travel from the A-pose, sinking
   * when it hangs and rising overhead. Call it after posing the arms, before `update()`, unless the animation moves the
   * shoulder joints itself. The arm keeps its direction.
   */
  settleShoulders(share = 0.22): void {
    for (const side of ['left', 'right'] as const) {
      const arm = this.joint(`${side}UpperArm`);
      const shoulder = this.joint(`${side}Shoulder`);
      total.multiplyQuaternions(shoulder.quaternion, arm.quaternion);
      const { bone } = this.axes(`${side}UpperArm`);
      direction.copy(bone).applyQuaternion(total);
      // Elevation of the upper arm now against its elevation at rest, in the chest's frontal plane.
      const lift = Math.asin(THREE.MathUtils.clamp(direction.y, -1, 1)) - Math.asin(THREE.MathUtils.clamp(bone.y, -1, 1));
      const reach = THREE.MathUtils.clamp(-direction.z, 0, 1) * 0.35;
      const out = side === 'right' ? 1 : -1;
      shoulder.quaternion.setFromEuler(roll.set(0, out * reach * 0.5, out * lift * share));
      arm.quaternion.copy(shoulder.quaternion).invert().multiply(total);
    }
  }

  /** Call after posing the primary joints and before rendering: spreads skin twist over the roll joints. */
  update(): void {
    for (const r of this.rolls) {
      const q = r.driver.quaternion;
      const along = q.x * r.axis.x + q.y * r.axis.y + q.z * r.axis.z;
      twist.set(r.axis.x * along, r.axis.y * along, r.axis.z * along, q.w);
      if (twist.lengthSq() < 1e-8) twist.identity();
      twist.normalize();
      if (r.share < 0) r.joint.quaternion.copy(twist).invert();
      else r.joint.quaternion.slerpQuaternions(identity, twist, r.share);
    }
  }
}

export class CastLoader {
  private readonly gltf: GLTFLoader;
  private readonly ktx2: KTX2Loader;
  private readonly textures = new Map<string, Promise<THREE.Texture>>();

  constructor(renderer: THREE.WebGPURenderer) {
    const manager = new THREE.LoadingManager();
    manager.setURLModifier((url) => (url.endsWith('basis_transcoder.js') ? transcoderScript : url.endsWith('basis_transcoder.wasm') ? transcoderWasm : url));
    this.ktx2 = new KTX2Loader(manager).detectSupport(renderer);
    this.gltf = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  }

  private readonly texture: TextureSource = (name) => {
    let t = this.textures.get(name);
    if (!t) {
      t = this.ktx2.loadAsync(fileUrl(name)).then((texture) => {
        texture.anisotropy = 8;
        return texture as THREE.Texture;
      });
      this.textures.set(name, t);
    }
    return t;
  };

  async load(id: string): Promise<Character> {
    const file = await this.gltf.loadAsync(fileUrl(`${id}.glb`));
    const extras = (file.parser.json as { extras: Look & { height: number } }).extras;
    const made = new Map<string, Promise<THREE.Material>>();
    const jobs: Promise<void>[] = [];
    file.scene.traverse((o) => {
      if (!(o instanceof THREE.SkinnedMesh)) return;
      const name = (o.material as THREE.Material).name;
      let material = made.get(name);
      if (!material) made.set(name, (material = characterMaterial(name, extras, this.texture)));
      o.castShadow = o.receiveShadow = true;
      o.frustumCulled = false; // the rest-pose bounds say nothing about a posed body
      jobs.push(material.then((m) => void (o.material = m)));
    });
    await Promise.all(jobs);
    return new Character(id, file.scene, extras.height);
  }

  dispose(): void {
    this.ktx2.dispose();
  }
}
