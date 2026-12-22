/**
 * The built world from pipeline/city, for review. Viewpoints at random come from `reviewArea` in world.json.
 * ?quality=low|medium|high|ultra  ?optics=plain  ?view=normal|irradiance|...
 * ?focus=3&aperture=2   depth of field
 * ?world=/build/stress   another world folder, for example the one pipeline/bake/stress.py writes
 */
import type { App, AppScene, View } from '../core/app';
import { Rng } from '../core/rng';
import { FlowRenderer, PLAIN_CAMERA, QUALITY, type DebugView } from '../render/renderer';

let app: App;
let flow: FlowRenderer;
let clock = 0;
let lastDt = 0;

const EYE = 1.62;
/** Pipeline metres and a compass heading in degrees to a runtime view. */
const view = (name: string, x: number, y: number, z: number, heading: number, pitch = -0.06): View => ({
  name, pos: [x, z + EYE, -y], yaw: (-heading * Math.PI) / 180, pitch, fov: 74,
});

const views: View[] = [
  view('terrace', 394, 320.6, 28.3, 105),
  view('chimneys', 404, 322, 28.3, 150),
  view('sawtooth', 401.6, 284, 17.8, 95),
  view('cafe', 463, 323, 19.4, 20),
  view('drying', 412, 250, 19.4, 80),
  view('old-houses', 400, 226, 15.8, 320),
  view('cooperative', 414, 230, 22.1, 200),
  view('office-terrace', 480, 318, 23.4, 165),
  view('office-floor', 510, 303, 23.4, 60),
  view('site', 482, 250, 37.8, 120),
  view('lane', 425.7, 252, 7.0, 0, 0.12),
  view('avenue', 476, 327.8, 8.3, 285, 0.04),
  view('deck', 392, 336.2, 16.6, 95),
];

const scene: AppScene = {
  async init(a) {
    app = a;
    const p = app.params;
    const quality = { ...(QUALITY[(p.get('quality') ?? 'high') as keyof typeof QUALITY] ?? QUALITY.high) };
    if (p.has('auto')) quality.minScale = quality.scale;
    flow = await FlowRenderer.create(app, quality);
    if (p.get('optics') === 'plain') flow.optics = { ...PLAIN_CAMERA };
    if (p.has('focus')) flow.optics.focus = Number(p.get('focus'));
    if (p.has('aperture')) flow.optics.aperture = Number(p.get('aperture'));
    flow.debugView = (p.get('view') ?? 'none') as DebugView;
    await flow.loadWorld(p.get('world') ?? '/assets/world');
    const first = views[0]!;
    app.camera.position.set(...first.pos);
    app.camera.rotation.set(first.pitch, first.yaw, 0, 'YXZ');
    app.camera.fov = 74;
  },
  frame(dt) {
    clock += dt;
    flow.time = clock;
    lastDt = dt;
  },
  gpuTimer: () => flow.timer,
  render() {
    flow.render(app.camera, lastDt);
  },
  views: () => views,
  randomViews: (count, seed) => {
    const rng = new Rng(seed);
    const areas = flow.world.file?.reviewArea ?? [];
    if (areas.length === 0) throw new Error('world.json has no reviewArea');
    return Array.from({ length: count }, () => {
      const a = rng.pick(areas);
      return {
        pos: [rng.range(a.min[0], a.max[0]), a.min[1] + EYE, rng.range(a.min[2], a.max[2])] as [number, number, number],
        yaw: rng.range(-Math.PI, Math.PI),
        pitch: rng.range(-0.35, 0.15),
        fov: 74,
      };
    });
  },
  state: () => ({ worldTriangles: flow.world.triangles, drawnTriangles: flow.world.drawn.triangles, poolMB: Math.round(flow.world.bytes / 1048576) }),
};

export default scene;
