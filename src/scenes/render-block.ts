/**
 * Renderer test bed: the block from pipeline/bake/block.py.
 * ?quality=low|medium|high|ultra  ?optics=plain  ?view=normal|irradiance|...  ?off=ao,ssr,blur,occlusion  ?props=1
 * ?world=/assets/world loads another folder  ?copies=2 adds copies of the backdrop to the east for a 10 M triangle scale test  ?cull=chunk culls 64 m chunks instead of clusters
 * ?adapt=1 keeps dynamic resolution on under automation; __flow.input({ load: 2000 }) plants GPU work
 * ?fx=1 fires one effect of each kind every half second
 * ?run=1 runs a loop over the roof at 7 m/s with head motion and quick turns, for temporal tests
 */
import * as THREE from 'three/webgpu';
import type { App, AppScene, View } from '../core/app';
import { Rng } from '../core/rng';
import { FlowRenderer, PLAIN_CAMERA, QUALITY, type DebugView } from '../render/renderer';

let app: App;
let flow: FlowRenderer;
let clock = 0;
const spinner = new THREE.Group();
const bones: THREE.Bone[] = [];

/** Runtime position from pipeline metres (x east, y north, z up). */
const at = (x: number, y: number, z: number): [number, number, number] => [x, z, -y];
/** Compass heading in degrees, clockwise from north, to yaw. */
const heading = (deg: number): number => (-deg * Math.PI) / 180;

const EYE = 1.62;
const views: View[] = [
  { name: 'roof-east', pos: at(402.5, 268, 18 + EYE), yaw: heading(100), pitch: -0.12, fov: 74 },
  { name: 'roof-west', pos: at(422, 256, 18 + EYE), yaw: heading(290), pitch: -0.05, fov: 74 },
  { name: 'roof-sun', pos: at(416, 273, 18 + EYE), yaw: heading(208), pitch: -0.02, fov: 74 },
  { name: 'roof-north', pos: at(410, 262, 18 + EYE), yaw: heading(10), pitch: -0.1, fov: 74 },
  { name: 'ducts', pos: at(414.5, 262.4, 18 + EYE), yaw: heading(165), pitch: -0.35, fov: 74 },
  { name: 'laundry', pos: at(403.4, 265.6, 18 + EYE), yaw: heading(62), pitch: -0.1, fov: 74 },
  { name: 'edge', pos: at(405, 275.2, 18 + EYE + 0.6), yaw: heading(60), pitch: -0.6, fov: 74 },
  { name: 'glass', pos: at(400.9, 259, 18 + EYE), yaw: heading(262), pitch: 0.02, fov: 74 },
  { name: 'lane', pos: at(399, 278, 0.12 + EYE), yaw: heading(88), pitch: 0.05, fov: 74 },
  { name: 'street', pos: at(394, 243, EYE), yaw: heading(350), pitch: 0.12, fov: 74 },
  { name: 'wall', pos: at(416.4, 268.2, 18 + EYE), yaw: heading(100), pitch: -0.1, fov: 74 },
];

const scene: AppScene = {
  async init(a) {
    app = a;
    const p = app.params;
    const quality = { ...(QUALITY[(p.get('quality') ?? 'high') as keyof typeof QUALITY] ?? QUALITY.high) };
    const off = (p.get('off') ?? '').split(',');
    if (off.includes('ao')) quality.ambientOcclusion = false;
    if (off.includes('ssr')) quality.screenReflections = false;
    if (off.includes('blur')) quality.motionBlur = false;
    if (off.includes('occlusion')) quality.occlusionCulling = false;
    if (p.has('scale')) quality.scale = quality.minScale = Number(p.get('scale'));
    if (p.has('auto') && !p.has('adapt')) quality.minScale = quality.scale; // reviews and measurements use a fixed resolution
    flow = await FlowRenderer.create(app, quality);
    if (p.get('optics') === 'plain') flow.optics = { ...PLAIN_CAMERA };
    flow.debugView = (p.get('view') ?? 'none') as DebugView;
    flow.world.chunkCulling = p.get('cull') === 'chunk';
    await flow.loadWorld(p.get('world') ?? '/assets/block', undefined, Number(p.get('copies') ?? 0));
    flow.plantedLoad = Number(p.get('load') ?? 0);
    if (p.has('props')) {
      const mesh = (g: THREE.BufferGeometry, color: number, rough: number, metal: number, x: number, y: number, z: number): THREE.Mesh => {
        const m = new THREE.Mesh(g, new THREE.MeshStandardNodeMaterial({ color, roughness: rough, metalness: metal }));
        m.position.set(...at(x, y, z));
        flow.dynamic.add(m);
        return m;
      };
      mesh(new THREE.CapsuleGeometry(0.25, 1.3, 8, 24), 0x7a4a34, 0.7, 0, 408, 266, 18.9);
      mesh(new THREE.SphereGeometry(0.3, 48, 32), 0xffffff, 0.05, 1, 409.4, 265.2, 18.35);
      spinner.add(new THREE.Mesh(new THREE.BoxGeometry(1.6, 0.08, 0.2), new THREE.MeshStandardNodeMaterial({ color: 0x3a4a5a, roughness: 0.4 })));
      spinner.position.set(...at(410.5, 267, 19.4));
      flow.dynamic.add(spinner);
      // A skinned column that sways: proves skinning, its motion vectors and its shadow.
      const column = new THREE.CylinderGeometry(0.12, 0.16, 2, 16, 24).translate(0, 1, 0);
      const count = column.getAttribute('position').count;
      const [index, weight] = [new Uint16Array(count * 4), new Float32Array(count * 4)];
      for (let i = 0; i < count; i++) {
        const h = (column.getAttribute('position').getY(i) / 2) * 3;
        const b = Math.min(2, Math.floor(h));
        index.set([b, b + 1, 0, 0], i * 4);
        weight.set([1 - (h - b), h - b, 0, 0], i * 4);
      }
      column.setAttribute('skinIndex', new THREE.BufferAttribute(index, 4)).setAttribute('skinWeight', new THREE.BufferAttribute(weight, 4));
      for (let i = 0; i < 4; i++) {
        const bone = new THREE.Bone();
        bone.position.y = i === 0 ? 0 : 2 / 3;
        bones[i - 1]?.add(bone);
        bones.push(bone);
      }
      const body = new THREE.SkinnedMesh(column, new THREE.MeshStandardNodeMaterial({ color: 0x2f5a48, roughness: 0.6 }));
      body.add(bones[0]!);
      body.bind(new THREE.Skeleton(bones));
      body.position.set(...at(406.6, 267.6, 18.02));
      body.frustumCulled = false;
      flow.dynamic.add(body);
    }
    app.camera.position.set(...views[0]!.pos);
    app.camera.rotation.set(views[0]!.pitch, views[0]!.yaw, 0, 'YXZ');
    app.camera.fov = 74;
  },
  frame(dt) {
    clock += dt;
    flow.time = clock;
    spinner.rotation.y = clock * 6;
    bones.forEach((b, i) => (b.rotation.z = i === 0 ? 0 : 0.55 * Math.sin(clock * 5 + i * 0.6)));
    if (app.params.has('fx') && Math.floor(clock * 2) !== Math.floor((clock - dt) * 2)) {
      (['dust', 'chips', 'sparks', 'foam', 'smoke'] as const).forEach((kind, i) => flow.effects.spawn({ kind, pos: at(407 + i * 0.9, 266.2, 18.06), normal: [0, 1, 0], strength: 1.5 }));
    }
    if (app.params.has('run') && !app.viewOverride) {
      const a = (clock * 7) / 7.5; // 7.5 m radius
      const step = clock * Math.PI * 2 * 1.45;
      app.camera.position.set(...at(409.3 + Math.cos(a) * 7.5, 263 + Math.sin(a) * 7.5, 18 + EYE + 0.045 * Math.sin(step * 2)));
      const glance = 0.9 * Math.sin(clock * 1.9) ** 3;
      app.camera.rotation.set(-0.1 + 0.012 * Math.cos(step * 2), a + glance, 0.012 * Math.sin(step), 'YXZ');
    }
    lastDt = dt;
  },
  render() {
    flow.render(app.camera, lastDt);
  },
  views: () => views,
  randomViews: (count, seed) => {
    const rng = new Rng(seed);
    const areas = flow.world.file?.reviewArea ?? [];
    return Array.from({ length: count }, () => {
      const a = rng.pick(areas);
      return {
        pos: [rng.range(a.min[0], a.max[0]), a.min[1] + EYE + rng.range(-0.5, 0.5), rng.range(a.min[2], a.max[2])] as [number, number, number],
        yaw: rng.range(-Math.PI, Math.PI),
        pitch: rng.range(-0.45, 0.2),
        fov: 74,
      };
    });
  },
  input: (frame) => {
    // For tests: change the planted load while running.
    if (typeof frame === 'object' && frame && 'load' in frame) flow.plantedLoad = Number(frame.load);
  },
  gpuTimer: () => flow.timer,
  state: () => ({ timings: Object.fromEntries(flow.gpu.timings), gpuFrameMs: flow.gpu.gpuFrameMs, pendingTimings: flow.gpu.pendingTimings, hooked: flow.gpu.onTimings !== null, scale: flow.scale, worldTriangles: flow.world.triangles, drawnTriangles: flow.world.drawn.triangles, clusters: flow.world.clusterCount }),
};
let lastDt = 0;

export default scene;
