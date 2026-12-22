/**
 * Loads cast members built by pipeline/characters. Every character shares the skeleton in skeleton.json, so one
 * animation system drives them all. See docs/characters.md for joint names, axes and rest pose.
 */
import * as THREE from 'three/webgpu';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/examples/jsm/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { assetUrl } from '../../core/fetch';
import transcoderScript from 'three/examples/jsm/libs/basis/basis_transcoder.js?url';
import transcoderWasm from 'three/examples/jsm/libs/basis/basis_transcoder.wasm?url';
import { Cloth, type ClothModel, ClothSolver } from './cloth';
import skeleton from './skeleton.json';
import { CLOTH, type Wear, characterMaterial, type Look, type TextureSource } from './materials';

const files = import.meta.glob<string>(['./*.{glb,ktx2,avif}'], { query: '?url', import: 'default', eager: true });

const BASIS = '/assets/basis.worker.js';

/** URL of a shipped character file by bare name, such as `skin-olive.ktx2`. */
function fileUrl(name: string): string {
  const url = files[`./${name}`];
  if (!url) throw new Error(`Character file "${name}" is missing from src/character/assets`);
  return url;
}

/** A picture whose numbers are data. It ships as AVIF, a quarter of the size of KTX2, and stays uncompressed on the GPU. */
async function image(url: string): Promise<THREE.Texture> {
  const file = await fetch(url);
  if (!file.ok) throw new Error(`${url}: ${file.status}`);
  const texture = new THREE.Texture(await createImageBitmap(await file.blob(), { colorSpaceConversion: 'none', premultiplyAlpha: 'none' }));
  texture.flipY = false;
  texture.minFilter = THREE.LinearMipmapLinearFilter;
  texture.needsUpdate = true;
  return texture;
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

/** The body model has its eyes wide open; a person at rest covers the top of the iris. */
const rested = (blink = 0): number => 0.13 + 0.87 * blink;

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
  /** Moving clothes by level of detail. The far levels have none. */
  private readonly clothes: Cloth[][] = [];
  private level = -1;
  /** Sweat, dust, chalk, scrapes. Grows by `toil`, starts anew with `wash`. */
  readonly wear: Wear = { marks: new THREE.Vector4(), shade: 1 };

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
      // A copied body brings meshes that show the clothes of the one it was copied from.
      for (const old of lod.children.filter((c) => c.name.endsWith(' loose'))) old.removeFromParent();
      this.clothes[i] = [];
      for (const mesh of lod.children as THREE.SkinnedMesh[]) {
        const wear = mesh.geometry.userData.tailor as Tailor | undefined;
        const model = mesh.geometry.userData.cloth as ClothModel | undefined;
        if (!wear || !model) continue;
        this.clothes[i]!.push(new Cloth(wear.solver, model, mesh, wear.material));
        mesh.visible = mesh.geometry.index!.count > 0;
      }
      for (const c of this.clothes[i]!) lod.add(c.mesh);
    }
    for (const [name, [driver, share]] of Object.entries(skeleton.rolls) as [string, [string, number]][]) {
      // Hands and feet twist about the bone that ends in them, arms and thighs about their own.
      const about = driver.replace('Hand', 'Forearm').replace('Foot', 'Calf');
      this.rolls.push({ joint: this.joint(name), driver: this.joint(driver), axis: this.axes(about).bone, share });
    }
    root.traverse((o) => void (o.userData.wear = this.wear));
    this.setFace({});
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
    const next = Math.min(level, this.lods.length - 1);
    if (next === this.level) return;
    this.level = next;
    this.lods.forEach((lod, i) => (lod.visible = i === next));
    for (const c of this.clothes[next]!) c.fresh = true;
  }

  /**
   * What `dt` seconds of effort (0..1) leave behind. `hands`: how many hands have just taken hold of something; `rolled`: seconds
   * of body on the ground; `scraped`: how hard skin met stone, 0..1.
   */
  toil(dt: number, effort: number, hands = 0, rolled = 0, scraped = 0): void {
    const m = this.wear.marks;
    m.x = THREE.MathUtils.clamp(m.x + dt * (effort * effort * 0.011 - 0.0025), 0, 1);
    m.y = Math.min(1, m.y + rolled * 0.22);
    m.z = Math.min(1, m.z + hands * 0.055 * (1 - m.z));
    m.w = Math.min(1, m.w + scraped * 0.4 + hands * 0.006);
  }

  /** Clean again, or as worn as `seed` says: people who have been on duty since the morning are not spotless. */
  wash(seed = 0): void {
    const roll = (k: number): number => Math.abs(Math.sin(seed * 127.1 + k * 311.7) * 43758.5453) % 1;
    this.wear.marks.set(seed ? 0.15 * roll(1) : 0, seed ? 0.45 * roll(2) ** 2 : 0, seed ? 0.2 * roll(3) : 0, 0);
    this.wear.shade = seed ? 0.8 + 0.45 * roll(4) : 1;
  }

  /** Meshes by name on one level, for example to hide `head` in first person. */
  mesh(name: string, level = 0): THREE.Object3D | undefined {
    return this.lods[level]?.children.find((c) => c.name.startsWith(name));
  }

  /** Sets face shapes by name, 0..1, for example `{ blinkLeft: 1, jawOpen: 0.4 }`. Names not given return to rest. */
  setFace(weights: Readonly<Record<string, number>>): void {
    for (let level = 0; level < 2; level++) {
      for (const part of ['head', 'headparts']) {
        const mesh = this.mesh(part, level) as THREE.SkinnedMesh | undefined;
        if (!mesh?.morphTargetDictionary || !mesh.morphTargetInfluences) continue;
        for (const [name, i] of Object.entries(mesh.morphTargetDictionary)) mesh.morphTargetInfluences[i] = name.startsWith('blink') ? rested(weights[name]) : (weights[name] ?? 0);
        mesh.userData.blink = rested(weights.blinkLeft);
      }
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

  /** Call after posing the primary joints and before rendering: spreads skin twist over the roll joints and lets clothes move for `dt` seconds. */
  update(dt = 1 / 60): void {
    for (const r of this.rolls) {
      const q = r.driver.quaternion;
      const along = q.x * r.axis.x + q.y * r.axis.y + q.z * r.axis.z;
      twist.set(r.axis.x * along, r.axis.y * along, r.axis.z * along, q.w);
      if (twist.lengthSq() < 1e-8) twist.identity();
      twist.normalize();
      if (r.share < 0) r.joint.quaternion.copy(twist).invert();
      else r.joint.quaternion.slerpQuaternions(identity, twist, r.share);
    }
    for (const c of this.clothes[this.level]!) c.step(dt);
    // Drawing need not walk through all the bones, unless a hand holds something.
    this.joint('root').visible = HANDS.some((h) => this.joint(h).children.some((c) => !(c instanceof THREE.Bone)));
  }

  /** Frees what this body alone holds on the GPU. */
  dispose(): void {
    this.clothes.flat().forEach((c) => c.dispose());
  }
}

/** What the geometry of clothes carries for every body that wears them. */
interface Tailor {
  solver: ClothSolver;
  material: THREE.Material;
}
const HANDS = ['leftHand', 'rightHand'] as const;
/** Levels of detail on which clothes move. */
const MOVING_LEVELS = /^lod[01]$/;

export class CastLoader {
  private readonly solver: ClothSolver;
  private readonly gltf: GLTFLoader;
  private readonly ktx2: KTX2Loader;
  private readonly decoder: Promise<void>;
  private readonly textures = new Map<string, Promise<THREE.Texture>>();

  constructor(renderer: THREE.WebGPURenderer) {
    const manager = new THREE.LoadingManager();
    manager.setURLModifier((url) => (url.endsWith('basis_transcoder.js') ? transcoderScript : url.endsWith('basis_transcoder.wasm') ? transcoderWasm : url));
    this.ktx2 = new KTX2Loader(manager).detectSupport(renderer);
    // three.js starts its decoder from a blob, which inherits the policy of the page, and the decoder needs `eval`. A release has it as a
    // file with a policy of its own (tools/release/assets.mjs), so that the page can go without.
    const own = assetUrl(BASIS);
    this.decoder = (this.ktx2 as unknown as { init(): Promise<void> }).init().then(() => {
      if (own !== BASIS) (this.ktx2 as unknown as { workerSourceURL: string }).workerSourceURL = own;
    });
    this.solver = new ClothSolver(renderer);
    this.gltf = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  }

  private readonly texture: TextureSource = (name) => {
    let t = this.textures.get(name);
    if (!t) {
      t = (name.endsWith('.avif') ? image(fileUrl(name)) : this.decoder.then(() => this.ktx2.loadAsync(fileUrl(name)))).then((texture) => {
        texture.anisotropy = 8;
        if (name.startsWith('cloth')) texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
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
      if ((name === 'cloth' || name === 'hair') && MOVING_LEVELS.test(o.parent?.name ?? '')) {
        const hair = name === 'hair';
        jobs.push(characterMaterial(hair ? 'loose hair' : 'loose', extras, this.texture).then((m) => void (o.geometry.userData.tailor = { solver: this.solver, material: m } satisfies Tailor)));
        jobs.push(this.solver.prepare(o.geometry, extras.cloths.map((c) => CLOTH[c.kind].ease), hair));
      }
    });
    await Promise.all(jobs);
    return new Character(id, file.scene, extras.height);
  }

  dispose(): void {
    this.ktx2.dispose();
  }
}
