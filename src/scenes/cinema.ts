/**
 * Cutting room: plays one film of src/cinema over the real city, without the game around it.
 *   seq=intro|extraction|failure   from=SECONDS   quality=high   runner=ines
 *   cam=x,y,z,yaw,pitch,lens       stands still there instead, for scouting
 * `__flow.input({ seek: 12.5 })` stops at a moment, `{ play: true }` goes on, `{ view: [x, y, z, yaw, pitch, lens] }` scouts.
 */
import type { App, AppScene } from '../core/app';
import * as THREE from 'three/webgpu';
import { AudioEngine, CHIME } from '../audio';
import { Actor } from '../character/actor';
import { CastLoader } from '../character/assets/cast';
import '../cinema';
import { Film } from '../cinema/film';
import { fieldOf } from '../cinema/operator';
import type { Course } from '../game/course';
import { Dialogue, type Script } from '../game/dialogue';
import { opticsOf, verticalFov } from '../game/options';
import { Run } from '../game/run';
import { type SceneName, SEQUENCES, type Set, Stage } from '../game/stage';
import { Props } from '../game/view/props';
import { FlowRenderer, QUALITY } from '../render/renderer';
import { DT, type InputFrame, NO_INPUT } from '../sim/contract';
import { loadWorld } from '../sim/load';
import { v3 } from '../sim/vec';
import { loadNav } from '../sim/nav/file';
import { Player } from '../sim/player';
import { DEFAULTS } from '../ui/settings';

interface Command {
  seek?: number;
  play?: boolean;
  view?: number[] | null;
}

let app: App;
let flow: FlowRenderer;
let run: Run;
let me: Actor;
let stage: Stage;
let film: Film;
let dialogue: Dialogue;
let props: Props;
let audio: AudioEngine | null = null;
let driven: (() => InputFrame) | null = null;
let held: number | null = null;
let view: number[] | null = null;
let clock = 0;
let last = 0;
let time = 0;

const read = async (path: string): Promise<ArrayBuffer> => {
  const r = await fetch(`/assets/world/${path}`);
  if (!r.ok) throw new Error(`fetch ${path}: ${r.status}`);
  return r.arrayBuffer();
};

const scene: AppScene = {
  async init(a) {
    app = a;
    const { params } = app;
    const name = (params.get('seq') ?? 'intro') as SceneName;
    const settings = DEFAULTS;
    const quality = QUALITY[(params.get('quality') ?? 'high') as keyof typeof QUALITY];
    flow = await FlowRenderer.create(app, { ...quality, minScale: quality.scale });
    flow.optics = opticsOf(settings);
    const lit = (await fetch('/assets/world/light.json', { method: 'HEAD' })).headers.get('content-type')?.includes('json');
    const drawing = flow.loadWorld(params.get('world') ?? (lit ? '/assets/world' : '/assets/world-stub'));
    const [{ world }, nav, course] = await Promise.all([loadWorld(read), read('nav.bin'), read('course.json').then((b) => JSON.parse(new TextDecoder().decode(b)) as Course), drawing]);
    const scripts = import.meta.glob<{ default: Script }>(['../game/story/lines.json', '../game/lines-draft.json']);
    const script = (await (scripts['../game/story/lines.json'] ?? scripts['../game/lines-draft.json'])!()).default;
    // As the game does it: the chime is part of the line.
    for (const l of script.lines) if (['intro.01', 'failure.01'].includes(l.id)) {
      l.duration += CHIME;
      l.cues = l.cues.map(([a, b]) => [a + CHIME, b + CHIME]);
    }
    run = new Run({ world, map: loadNav(nav).map, course, seed: 1, difficulty: 'normal' });
    if (params.has('sound')) audio = await AudioEngine.create();
    dialogue = new Dialogue(script, { speak: ({ line }) => {
      if (line.audio) void audio?.say(line.audio, { treatment: 'none' });
      return () => {};
    }, cue: (event) => stage.cue(event) }, { heard: {} }, 1);
    const cast = new CastLoader(app.renderer);
    me = await Actor.create(cast, params.get('runner') ?? 'ines', world, { firstPerson: true });
    props = new Props();
    if (name === 'extraction') await props.load(flow);
    flow.dynamic.add(me.group, props.group);
    const extras = new THREE.Group();
    flow.dynamic.add(extras);
    const set: Set = {
      run, world, camera: app.camera, playFov: verticalFov(settings.fov, flow.optics.distortion), me, flow, audio,
      get heli() { return props.craft; },
      actor: async (id) => {
        const actor = await Actor.create(cast, id, world);
        extras.add(actor.group);
        return actor;
      },
      add: (o) => void extras.add(o),
      dialogue: (s, from) => held === null && dialogue.play(s, from),
      say: (id) => dialogue.say(id),
      drive: (input) => void (driven = input),
      end: () => stage.stop(false),
    };
    app.camera.fov = set.playFov;
    Object.assign(window, { __cinema: flow });
    if (name === 'extraction') {
      // As play leaves it: the machine on its pad, the runner boarding two metres from the right door, eyes on it.
      const at = v3(640, 24, 231); // the tower on the mole
      const yaw = Number(params.get('yaw') ?? Math.PI);
      run.after.helicopter = { ...run.after.helicopter, position: { ...at }, velocity: { x: 0, y: 0, z: 0 }, yaw, pitch: 0, roll: 0, load: 0.35, phase: 'waiting' };
      run.before.helicopter = run.after.helicopter;
      const right = 2.7;
      app.camera.position.set(at.x + Math.cos(yaw) * right, at.y + 1.64, at.z - Math.sin(yaw) * right);
      app.camera.rotation.set(-0.08, yaw + Math.PI / 2 - 0.2, 0, 'YXZ');
    }
    if (name === 'failure') {
      // As play leaves it: the runner on the roof of the annex, looking east.
      run.player.become(new Player(world, { at: v3(93.6, 34.5, -411.3), yaw: -Math.PI / 2 }));
      for (let i = 0; i < 60; i++) run.player.step({ ...NO_INPUT, yaw: -Math.PI / 2, pitch: -0.2 });
      run.after = { ...run.after, player: run.player.snapshot() };
      run.before = run.after;
      app.camera.position.set(93.6, 36.1, -411.3);
      app.camera.rotation.set(-0.2, -Math.PI / 2, 0, 'YXZ');
    }
    stage = new Stage(() => ({ set, clear: () => {} }));
    const make = SEQUENCES[name];
    const made = make?.();
    if (!(made instanceof Film)) throw new Error(`src/cinema has no film "${name}"`);
    film = made;
    void stage.play(film);
    while (film.shots.length === 0) {
      await new Promise((r) => setTimeout(r, 20));
      if (!stage.active) throw new Error(`The film "${name}" did not start`);
    }
    const from = Number(params.get('from') ?? 0);
    if (from > 0) {
      time = from;
      film.seek(from);
    }
    const cam = params.get('cam');
    if (cam) view = cam.split(',').map(Number);
  },
  fixed() {
    if (held !== null) return;
    dialogue.step(DT, run);
    if (stage.live) run.step(driven?.() ?? { ...NO_INPUT, yaw: run.options.course.yaw });
  },
  frame(dt, alpha) {
    const step = held === null ? dt : 0;
    clock += step;
    time += step;
    last = step;
    flow.time = clock;
    // The film is asked directly, so that `from` and `seek` may start anywhere.
    const shown = stage.active ? film.frame(held ?? time, step) : false;
    if (shown !== 'own' && step > 0) me.update(run.before.player, run.after.player, alpha, step);
    if (!shown) me.camera(app.camera);
    const { hunt, helicopter } = run.snapshot();
    props.update(hunt, shown === 'own' ? null : helicopter, step, app.camera, me.group);
    if (view) {
      const [x, y, z, yaw, pitch, lens] = view as [number, number, number, number, number, number?];
      app.camera.position.set(x, y, z);
      app.camera.rotation.set(pitch, yaw, 0, 'YXZ');
      app.camera.fov = fieldOf(lens ?? 35, app.camera.aspect);
    }
    app.camera.updateMatrixWorld();
  },
  render: () => flow.render(app.camera, last),
  state: () => ({ time: held ?? time, shot: film.shot?.name, shots: film.shots.map(({ name, at }) => ({ name, at })), camera: [...app.camera.position.toArray(), app.camera.rotation.y, app.camera.rotation.x, app.camera.fov], player: run.player.position }),
  input(frame) {
    const c = frame as Command;
    if (c.seek !== undefined) {
      held = c.seek;
      film.seek(c.seek);
      // Play goes on under the last shots, so it has to be brought along.
      const live = film.shots.find((s) => s.live)?.at ?? Infinity;
      if (c.seek > live) {
        film.seek(live);
        for (let t = live; t < c.seek; t += DT) run.step(driven?.() ?? NO_INPUT);
        film.seek(c.seek, false);
        for (let i = 0; i < 90; i++) me.update(run.before.player, run.after.player, 1, DT);
      }
      flow.resetHistory();
    }
    if (c.play) {
      time = held ?? time;
      held = null;
    }
    if (c.view !== undefined) {
      view = c.view;
      flow.resetHistory();
    }
  },
  gpuTimer: () => flow.timer,
};

export default scene;
