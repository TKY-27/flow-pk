/**
 * Character review: line-up and first-person hands on named viewpoints.
 * ?pose=stand|sprint|hang|aim|roll  poses the line-up   ?face=jawOpen,smile  sets face shapes
 * ?cast=a,b,c  who stands in the line (default: everyone)   ?who=a  whose hands are shown   ?lod=0..3
 */
import * as THREE from 'three/webgpu';
import { color, mix, positionWorldDirection } from 'three/tsl';
import type { App, AppScene, View } from '../core/app';
import worldToml from '../../pipeline/world.toml?raw';
import { CastLoader, type Character } from '../character/assets/cast';
import { BODY_POSES, HANDS, handRotation, reach, resetPose, shapeHand, type HandShape, type Side } from './characters-poses';

const number = (key: string): number => Number(new RegExp(`^${key}\\s*=\\s*([-\\d.]+)`, 'm').exec(worldToml)?.[1]);
const azimuth = THREE.MathUtils.degToRad(number('azimuth_deg'));
const elevation = THREE.MathUtils.degToRad(number('elevation_deg'));
/** Runtime space: +X east, −Z north. */
const toSun = new THREE.Vector3(Math.sin(azimuth) * Math.cos(elevation), Math.sin(elevation), -Math.cos(azimuth) * Math.cos(elevation));

const v = (x: number, y: number, z: number): THREE.Vector3 => new THREE.Vector3(x, y, z);

/** A pair of hands posed in front of the eyes, as the player sees them. The eye sits at (0, eye height, 0) looking along −Z. */
interface HandStation {
  name: string;
  hand: HandShape;
  /** Wrist from the eye for the right hand; the left one mirrors x. */
  wrist: [number, number, number];
  fingers: [number, number, number];
  palm: [number, number, number];
  pitch: number;
  prop?: 'ledge' | 'wall' | 'bar';
}

const stations: HandStation[] = [
  { name: 'fp-rest', hand: HANDS.rest, wrist: [0.17, -0.27, -0.34], fingers: [-0.25, 0.25, -1], palm: [-0.8, -0.6, 0], pitch: -0.45 },
  { name: 'fp-ledge', hand: HANDS.ledge, wrist: [0.19, -0.2, -0.3], fingers: [-0.05, 0.5, -0.85], palm: [0, -0.85, -0.5], pitch: -0.3, prop: 'ledge' },
  { name: 'fp-wall', hand: HANDS.flat, wrist: [0.18, -0.1, -0.45], fingers: [-0.15, 1, -0.25], palm: [0, 0.2, -1], pitch: -0.05, prop: 'wall' },
  { name: 'fp-bar', hand: HANDS.bar, wrist: [0.2, 0.3, -0.24], fingers: [0, 0.95, -0.35], palm: [0, 0.2, -1], pitch: 0.75, prop: 'bar' },
  { name: 'fp-fist', hand: HANDS.fist, wrist: [0.15, -0.18, -0.36], fingers: [-0.3, 0.45, -1], palm: [-0.9, -0.3, 0.1], pitch: -0.3 },
  { name: 'fp-palms', hand: HANDS.rest, wrist: [0.13, -0.2, -0.3], fingers: [-0.1, 0.8, -0.7], palm: [0, 0.6, 0.8], pitch: -0.35 },
];
const SPACING = 3;
/** The line-up stands apart from the hand stations. */
const LINE_Z = 40;
const EYE = 0.09; // eye below the crown
let app: App;
const views: View[] = [];

function mirror(p: [number, number, number], side: Side): THREE.Vector3 {
  return v(side === 'right' ? p[0] : -p[0], p[1], p[2]);
}

function poseStation(who: Character, s: HandStation): void {
  resetPose(who);
  const eye = v(0, who.height - EYE, 0);
  for (const side of ['left', 'right'] as const) {
    const rotation = handRotation(who, side, mirror(s.fingers, side), mirror(s.palm, side));
    const elbow = mirror([0.75, -0.8, 0.35], side);
    reach(who, [`${side}UpperArm`, `${side}Forearm`, `${side}Hand`], mirror(s.wrist, side).add(eye), elbow, rotation);
    shapeHand(who, side, s.hand);
  }
  who.update();
}

function addProp(s: HandStation, eyeHeight: number, x: number): void {
  if (!s.prop) return;
  const paint = new THREE.MeshStandardNodeMaterial({ color: 0xcfcac0, roughness: 0.85 });
  const steel = new THREE.MeshStandardNodeMaterial({ color: 0x8d9296, roughness: 0.45, metalness: 1 });
  let mesh: THREE.Mesh;
  if (s.prop === 'ledge') {
    mesh = new THREE.Mesh(new THREE.BoxGeometry(2.4, 0.5, 0.4), paint);
    mesh.position.set(x, eyeHeight - 0.16 - 0.25, -0.415 - 0.2);
  } else if (s.prop === 'wall') {
    mesh = new THREE.Mesh(new THREE.BoxGeometry(2.4, 2.2, 0.1), paint);
    mesh.position.set(x, eyeHeight, -0.52);
  } else {
    mesh = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 2.4, 40), steel);
    mesh.rotation.z = Math.PI / 2;
    mesh.position.set(x, eyeHeight + 0.385, -0.31);
  }
  mesh.castShadow = mesh.receiveShadow = true;
  app.scene.add(mesh);
}

const sun = new THREE.DirectionalLight(0xfff0dc, 5.2);

function lights(): void {
  const { scene, renderer } = app;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.AgXToneMapping;
  sun.castShadow = true;
  sun.shadow.mapSize.set(4096, 4096);
  const s = sun.shadow.camera;
  s.left = s.bottom = -4;
  s.right = s.top = 4;
  s.near = 1;
  s.far = 60;
  sun.shadow.bias = -0.0002;
  sun.shadow.normalBias = 0.003;
  sun.shadow.radius = 2;
  scene.add(sun, sun.target);
  scene.add(new THREE.HemisphereLight(0x8fb6e8, 0x9a948a, 1.7));
  scene.backgroundNode = mix(color(0xb9cfe2), color(0x2f64a8), positionWorldDirection.y.max(0).pow(0.5));
}

const scene: AppScene = {
  async init(a) {
    app = a;
    const params = app.params;
    const ids = (params.get('cast') ?? 'ines').split(',');
    const who = params.get('who') ?? ids[0]!;
    const lod = Number(params.get('lod') ?? 0);
    const loader = new CastLoader(app.renderer);
    const pose = params.get('pose');
    const face = params.get('face')?.split(',') ?? [];

    const ground = new THREE.Mesh(new THREE.PlaneGeometry(400, 400), new THREE.MeshStandardNodeMaterial({ color: 0xa8a39a, roughness: 0.95 }));
    ground.rotation.x = -Math.PI / 2;
    ground.receiveShadow = true;
    app.scene.add(ground);

    // First-person stations stand in a row; each has its own copy so every view is always ready.
    for (const [i, s] of stations.entries()) {
      const c = await loader.load(who);
      c.setLod(lod);
      const x = i * SPACING;
      c.group.position.x = x;
      app.scene.add(c.group);
      poseStation(c, s);
      for (const part of ['head', 'hair']) {
        const m = c.mesh(part, lod);
        if (m) m.visible = false;
      }
      const eye = c.height - EYE;
      addProp(s, eye, x);
      views.push({ name: s.name, pos: [x, eye, 0], yaw: 0, pitch: s.pitch, fov: 74 });
      const hand = c.joint('rightMiddle1').getWorldPosition(v(0, 0, 0));
      const from = v(x + 0.02, eye + (s.pitch > 0 ? -0.05 : 0.02), 0.02).sub(hand).normalize().multiplyScalar(0.24).add(hand);
      const dir = hand.clone().sub(from).normalize();
      views.push({ name: `${s.name}-close`, pos: from.toArray() as [number, number, number], yaw: Math.atan2(-dir.x, -dir.z), pitch: Math.asin(dir.y), fov: 50 });
    }
    for (const [i, id] of ids.entries()) {
      const c = await loader.load(id);
      c.setLod(lod);
      const x = i * 1.1;
      c.group.position.set(x, 0, LINE_Z);
      c.group.rotation.y = Math.PI; // towards the camera, which stands south of the line in the sun
      app.scene.add(c.group);
      if (pose) {
        BODY_POSES[pose]?.(c);
        c.settleShoulders();
      }
      c.update();
      c.setFace(Object.fromEntries(face.map((f) => [f, 1])));
      const h = c.height;
      const add = (name: string, pos: [number, number, number], yaw: number, pitch: number, fov: number): void => void views.push({ name: `${id}-${name}`, pos, yaw, pitch, fov });
      add('front', [x, h * 0.55, LINE_Z + 3.4], 0, 0, 36);
      add('back', [x, h * 0.55, LINE_Z - 3.4], Math.PI, 0, 36);
      add('side', [x - 3.4, h * 0.55, LINE_Z], -Math.PI / 2, 0, 36);
      add('face', [x - 0.12, h - 0.1, LINE_Z + 0.75], -0.16, -0.04, 32);
      add('feet', [x - 0.35, 0.55, LINE_Z + 0.75], -0.42, -0.58, 40);
      add('torso', [x - 0.3, h * 0.74, LINE_Z + 1.0], -0.29, -0.05, 40);
    }
    views.push({ name: 'line', pos: [((ids.length - 1) * 1.1) / 2, 1.5, LINE_Z + 2.2 + ids.length * 0.9], yaw: 0, pitch: -0.12, fov: 50 });
    lights();
    const first = views[0]!;
    app.camera.position.set(...first.pos);
    app.camera.rotation.set(first.pitch, first.yaw, 0, 'YXZ');
    app.camera.near = 0.02;
  },
  frame() {
    // The shadow map covers 8 m around whatever is in front of the camera.
    const c = app.viewOverride ? v(...app.viewOverride.pos) : app.camera.position;
    const yaw = app.viewOverride?.yaw ?? app.camera.rotation.y;
    sun.target.position.set(c.x - Math.sin(yaw) * 2, 1, c.z - Math.cos(yaw) * 2);
    sun.position.copy(sun.target.position).addScaledVector(toSun, 30);
  },
  views: () => views,
};

export default scene;
