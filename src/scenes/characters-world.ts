/**
 * The cast in the real renderer, on the baked block's roof: lightmaps, probes, deferred sun, camera optics.
 * ?cast=a,b,c  ?pose=stand|sprint|hang|aim|roll  ?who=a (first-person hands)  ?optics=plain
 */
import * as THREE from 'three/webgpu';
import type { App, AppScene, View } from '../core/app';
import { Rng } from '../core/rng';
import { FlowRenderer, PLAIN_CAMERA, QUALITY } from '../render/renderer';
import { CastLoader, type Character } from '../character/assets/cast';
import { BODY_POSES, HANDS, handRotation, reach, shapeHand } from './characters-poses';

/** Runtime position from pipeline metres (x east, y north, z up). */
const at = (x: number, y: number, z: number): THREE.Vector3 => new THREE.Vector3(x, z, -y);
const ROOF = 18;
const DISTANCES = [2, 5, 15, 40];
let app: App;
let flow: FlowRenderer;
let lastDt = 0;
const views: View[] = [];
const cast: Character[] = [];
const everybody: Character[] = [];

/** Arms as in a run, seen from the character's own eyes. */
function firstPerson(who: Character): void {
  BODY_POSES.sprint!(who);
  who.settleShoulders();
  who.group.updateMatrixWorld(true);
  const eye = who.group.worldToLocal(who.joint('rightEye').getWorldPosition(new THREE.Vector3())).setX(0);
  const raised = handRotation(who, 'right', new THREE.Vector3(-0.35, 0.55, -0.8), new THREE.Vector3(-0.9, -0.25, 0.1));
  reach(who, ['rightUpperArm', 'rightForearm', 'rightHand'], new THREE.Vector3(0.17, -0.2, -0.38).add(eye), new THREE.Vector3(0.7, -1, 0.3), raised);
  shapeHand(who, 'right', HANDS.rest);
}

const scene: AppScene = {
  async init(a: App) {
    app = a;
    const p = app.params;
    flow = await FlowRenderer.create(app, { ...QUALITY.high, minScale: QUALITY.high.scale });
    if (p.get('optics') === 'plain') flow.optics = { ...PLAIN_CAMERA };
    await flow.loadWorld('/assets/block');
    const loader = new CastLoader(app.renderer);
    const ids = (p.get('cast') ?? 'ines,noor,tomas,kenji,warden,interceptor,marksman').split(',');
    const pose = p.get('pose') ?? 'stand';

    // A loose group facing the afternoon sun, south-west.
    const middle = at(411.5, 259.5, ROOF);
    const facing = THREE.MathUtils.degToRad(180 - 215);
    const toward = new THREE.Vector3(-Math.sin(facing), 0, -Math.cos(facing));
    const across = new THREE.Vector3(-toward.z, 0, toward.x);
    for (const [i, id] of ids.entries()) {
      const c = await loader.load(id);
      c.group.position.copy(middle).addScaledVector(across, (i - (ids.length - 1) / 2) * 0.95).addScaledVector(toward, (i % 2) * 0.5);
      c.group.rotation.y = facing;
      flow.dynamic.add(c.group);
      cast.push(c);
      everybody.push(c);
      BODY_POSES[pose]?.(c);
      c.settleShoulders();
      c.update();
      const eye = c.group.position.clone().addScaledVector(toward, 0.85).add(new THREE.Vector3(0, c.height - 0.12, 0));
      views.push({ name: `${id}-face`, pos: eye.toArray() as [number, number, number], yaw: facing + Math.PI, pitch: 0, fov: 36 });
    }
    for (const d of DISTANCES) {
      const eye = middle.clone().addScaledVector(toward, d + 0.5).add(new THREE.Vector3(0, 1.62, 0));
      views.push({ name: `cast-${d}m`, pos: eye.toArray() as [number, number, number], yaw: facing + Math.PI, pitch: -0.05, fov: d < 4 ? 60 : 50 });
    }

    const own = await loader.load(p.get('who') ?? ids[0]!);
    own.group.position.copy(at(403.5, 258, ROOF));
    own.group.rotation.y = THREE.MathUtils.degToRad(-100);
    for (const part of ['head', 'hair']) {
      const m = own.mesh(part);
      if (m) m.visible = false;
    }
    flow.dynamic.add(own.group);
    everybody.push(own);
    firstPerson(own);
    own.update();
    own.group.updateMatrixWorld(true);
    // Between the eyes of the posed head.
    const eye = own.joint('leftEye').getWorldPosition(new THREE.Vector3()).add(own.joint('rightEye').getWorldPosition(new THREE.Vector3())).multiplyScalar(0.5);
    for (const [name, pitch] of [['fp-run', -0.38], ['fp-down', -1.15]] as const) {
      views.push({ name, pos: eye.toArray() as [number, number, number], yaw: own.group.rotation.y, pitch, fov: 80 });
    }
    // The bare roof, to tell what people cost.
    if (p.has('hide')) for (const c of everybody) c.group.visible = false;
    const first = views[0]!;
    app.camera.position.set(...first.pos);
    app.camera.rotation.set(first.pitch, first.yaw, 0, 'YXZ');
  },
  frame(dt) {
    lastDt = dt;
    flow.time += dt;
    const eye = app.viewOverride ? new THREE.Vector3(...app.viewOverride.pos) : app.camera.position;
    for (const c of everybody) {
      // The game's own levels of detail, unless ?lod= fixes one.
      const far = c.group.position.distanceTo(eye);
      c.setLod(Number(app.params.get('lod') ?? (far < 4.5 ? 0 : far < 20 ? 1 : far < 55 ? 2 : 3)));
      c.update(dt); // clothes keep moving in the wind
    }
  },
  render() {
    flow.render(app.camera, lastDt);
  },
  gpuTimer: () => flow.timer,
  views: () => views,
  /** Standing eye heights 1.2 to 9 m from a cast member, looking roughly at them. */
  randomViews: (count, seed) => {
    const rng = new Rng(seed);
    return Array.from({ length: count }, () => {
      const target = rng.pick(cast).group.position;
      const angle = rng.range(-Math.PI, Math.PI);
      const distance = rng.range(1.2, 9);
      return {
        pos: [target.x + Math.sin(angle) * distance, target.y + rng.range(1.2, 1.8), target.z + Math.cos(angle) * distance] as [number, number, number],
        yaw: angle + rng.range(-0.25, 0.25),
        pitch: rng.range(-0.25, 0.05),
        fov: rng.range(45, 80),
      };
    });
  },
};

export default scene;
