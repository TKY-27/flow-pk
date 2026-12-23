/**
 * The interface without the game: every screen over the real renderer, driven by invented data.
 *   ?screen=title|difficulty|runner|settings|controls|runs|credits|pause|score|memory|hud|dead|skip|loading|failed
 *   &lang=en|ja|zh-Hans|zh-Hant  &page=picture|motion|...  &pad=xbox|playstation|nintendo  &focus=<line>
 *   &set=marker:blue,subtitleSize:huge   any settings
 *   &bg=block (renderer test world, default) | still (a frame of it, for fast reviews)   &t=<seconds into the run>
 */
import * as THREE from 'three/webgpu';
import type { App, AppScene } from '../core/app';
import { FlowRenderer, QUALITY } from '../render/renderer';
import type { Lang, Projected, PursuerView, RouteMark, RunResult, UiCommand, UiFrame, UiHost } from '../ui/contract';
import { FlowUi } from '../ui/index';
import runData from '../ui/mock/run.json';
import { SAMPLE, type Page, type ScreenName } from '../ui/screens';
import type { Device } from '../ui/glyphs';

const points = runData.points as unknown as [number, number, number, number, string?][];
const END = (points[points.length - 1] as (typeof points)[number])[3];
const TURN = (points[runData.turn] as (typeof points)[number])[3];

function at(t: number): { x: number; y: number; z: number; yaw: number } {
  let i = 0;
  while (i < points.length - 2 && (points[i + 1] as (typeof points)[number])[3] <= t) i++;
  const a = points[i] as (typeof points)[number], b = points[i + 1] as (typeof points)[number];
  const k = Math.min(1, Math.max(0, (t - a[3]) / Math.max(0.01, b[3] - a[3])));
  const hop = b[4] && b[4] !== 'step' ? 1.1 * Math.sin(Math.PI * k) : 0;
  return { x: a[0] + (b[0] - a[0]) * k, y: a[1] + (b[1] - a[1]) * k + hop, z: a[2] + (b[2] - a[2]) * k, yaw: Math.atan2(a[0] - b[0], a[2] - b[2]) };
}

const marks: RouteMark[] = [
  { kind: 'seen', t: 96 }, { kind: 'fall', t: 214, value: 5.6 }, { kind: 'lost', t: 303 }, { kind: 'turn', t: TURN }, { kind: 'hit', t: TURN + 86 }, { kind: 'gap', t: TURN + 214, value: 4.8 }, { kind: 'end', t: END },
];
const result = (outcome: RunResult['outcome'], scale = 1): RunResult => ({
  outcome, difficulty: 'normal', runner: 'ines', assistance: 'light', time: (outcome === 'extracted' ? END : 284.6) * scale, flow: 82, style: 7140, evasion: 64, damage: 31,
  route: points.map(([x, y, z, t]) => ({ pos: { x, y, z }, t: t * scale })), marks: marks.map((m) => ({ ...m, t: m.t * scale })),
});

let app: App, ui: FlowUi, flow: FlowRenderer | null = null;
let clock = 0, lastDt = 0, running = false, start = 0;
const log: UiCommand[] = [];
const frame: UiFrame = { dt: 0, runTime: null, player: { pos: { x: 0, y: 0, z: 0 }, yaw: 0, condition: 1 }, objective: null, pursuers: [], rounds: null };
const vector = new THREE.Vector3();

const host: UiHost = {
  // Placeholders until the character and combat tracks supply theirs.
  runners: [
    { id: 'ines', name: 'Inês', body: 'woman' }, { id: 'noor', name: 'Noor', body: 'woman' }, { id: 'amara', name: 'Amara', body: 'woman' },
    { id: 'tomas', name: 'Tomás', body: 'man' }, { id: 'ren', name: 'Ren', body: 'man' }, { id: 'davi', name: 'Davi', body: 'man' },
  ],
  difficulties: { easy: { pursuers: 8, sight: 2.6, hits: 4, hold: 900 }, normal: { pursuers: 12, sight: 2, hits: 3, hold: 780 }, hard: { pursuers: 14, sight: 2, hits: 2, hold: 690 }, free: { pursuers: 0, sight: 0, hits: 6, hold: 0 } },
  project(p, out: Projected) {
    // Relative to the invented runner, seen through the real camera's angle of view.
    const { pos, yaw } = frame.player;
    vector.set(p.x - pos.x, p.y - pos.y - 1.62, p.z - pos.z).applyAxisAngle(THREE.Object3D.DEFAULT_UP, -yaw);
    const f = innerHeight / 2 / Math.tan(((app.camera.fov / 2) * Math.PI) / 180);
    out.behind = vector.z > -0.1;
    out.x = innerWidth / 2 + (vector.x / -vector.z) * f;
    out.y = innerHeight / 2 - (vector.y / -vector.z) * f;
  },
  send(command) {
    log.push(command);
    if (command.type === 'start' || command.type === 'restart') setTimeout(() => begin(0), 40);
    else if (command.type === 'pause') running = false, ui.event({ type: 'paused' });
    else if (command.type === 'resume') running = true;
    else if (command.type === 'quit-to-title') running = false;
    else if (command.type === 'skip') ui.event({ type: 'cinematic', playing: false }), begin(0);
  },
};

function begin(t: number): void {
  running = true;
  clock = t;
  start = t;
  ui.event({ type: 'run-started' });
}

/** Stays up for as long as a review may take. */
const say = (): void => ui.event({ type: 'subtitle', speaker: 'handler', channel: 'radio', text: SAMPLE, seconds: 90 });

/** Puts the interface into the state named in the address. */
async function pose(name: string, p: URLSearchParams): Promise<void> {
  if (name === 'loading') {
    ui.event({ type: 'loading', stage: 'city', done: 1 });
    ui.event({ type: 'loading', stage: 'light', done: Number(p.get('done') ?? 0.4) });
    return;
  }
  if (name === 'failed') return ui.event({ type: 'failed', reason: (p.get('reason') ?? 'webgpu') as 'webgpu' });
  if (p.has('boot')) await new Promise((r) => setTimeout(r, 300));
  else document.getElementById('boot')?.setAttribute('hidden', '');
  ui.event({ type: 'ready' });
  while (!document.querySelector('.ui[data-screen]')) await new Promise((r) => setTimeout(r, 10));
  if (name === 'hud') {
    begin(Number(p.get('t') ?? 150));
    say();
    ui.event({ type: 'prompt', id: 'slide' });
    if (p.has('hurt')) ui.event({ type: 'hurt', from: { x: frame.player.pos.x + 20, y: 20, z: frame.player.pos.z - 30 }, amount: 0.3 });
  } else if (name === 'skip') {
    ui.event({ type: 'cinematic', playing: true });
    say();
    // Any key brings up the offer to skip.
    const touch = (): void => void dispatchEvent(new KeyboardEvent('keydown', { code: 'KeyZ' }));
    touch();
    setInterval(touch, 500);
  } else if (name === 'dead') {
    begin(284);
    ui.event({ type: 'run-ended', result: result((p.get('outcome') ?? 'caught') as 'caught') });
  } else if (name === 'score') {
    if (p.has('best')) ui.memory.result = null;
    begin(0);
    ui.event({ type: 'run-ended', result: result('extracted', p.has('slow') ? 1.08 : 1) });
  } else if (name === 'pause') {
    begin(151);
    start = 0;
    ui.frame({ ...frame, runTime: 151.3 });
    host.send({ type: 'pause' });
  } else {
    if (name === 'settings') ui.memory.page = (p.get('page') ?? 'motion') as Page;
    if (name === 'runs' && ui.runs.normal.length === 0 && !p.has('empty'))
      for (const [k, scale] of [1, 1.06, 1.13, 1.21].entries()) ui.runs.normal.push({ ...result('extracted', scale), flow: 82 - k * 9, when: Date.UTC(2026, 11, 22 - k * 3) });
    if (name !== 'title') ui.open(name as ScreenName);
  }
  if (p.has('focus'))
    // As the mouse would: a page in the background gets no focus events.
    document.querySelector(`[data-id="${CSS.escape(p.get('focus') as string)}"]`)?.dispatchEvent(new PointerEvent('pointerover', { bubbles: true }));
}

const pursuers = (me: { x: number; y: number; z: number }): PursuerView[] => [
  { id: 1, kind: 'warden', pos: { x: me.x - 26, y: me.y - 9, z: me.z + 21 }, sees: false },
  { id: 2, kind: 'interceptor', pos: { x: me.x - 19, y: me.y, z: me.z - 8 }, sees: true },
  { id: 3, kind: 'marksman', pos: { x: me.x + 41, y: me.y + 14, z: me.z - 34 }, sees: true },
];

const scene: AppScene = {
  async init(a) {
    app = a;
    const p = app.params;
    if (p.has('lang')) {
      const set = (p.get('set') ?? '').split(',').filter(Boolean).map((kv) => kv.split(':') as [string, string]).map(([k, v]) => [k, v === 'true' ? true : v === 'false' ? false : Number.isNaN(Number(v)) ? v : Number(v)]);
      localStorage.setItem('flowpk.settings', JSON.stringify({ version: 1, values: { ...Object.fromEntries(set), lang: p.get('lang') as Lang } }));
    }
    ui = new FlowUi(host, document.body);
    if (p.has('pad')) (ui as unknown as { nav: { device: Device } }).nav.device = p.get('pad') as Device;
    app.camera.fov = 74;
    app.camera.position.set(402.5, 19.62, -268);
    app.camera.rotation.set(-0.06, -1.62, 0, 'YXZ');
    if (p.get('bg') === 'still') {
      app.root.style.background = 'url(/src/ui/mock/still.jpg) center / cover';
      app.renderer.domElement.hidden = true;
    } else {
      flow = await FlowRenderer.create(app, { ...QUALITY.high });
      await flow.loadWorld('/assets/block');
    }
    await document.fonts.ready;
    // The scene is reviewed as `ready`, so nothing here may wait for the player.
    Object.assign(window, { __ui: { ui, log, begin, host } });
    void pose(p.get('screen') ?? 'title', p).then(() => { document.documentElement.dataset.posed = 'true'; });
  },
  frame(dt) {
    lastDt = dt;
    if (running) clock += dt;
    if (flow) flow.time += dt;
    const me = at(clock);
    frame.dt = dt;
    frame.runTime = running || clock > 0 ? clock - start : null;
    Object.assign(frame.player.pos, me);
    // Corners are turned over about a third of a second, as a head would.
    const turn = Math.atan2(Math.sin(me.yaw - frame.player.yaw), Math.cos(me.yaw - frame.player.yaw));
    frame.player.yaw += dt > 0 ? turn * Math.min(1, dt * 7) : turn;
    frame.player.condition = Number(app.params.get('condition') ?? 1);
    frame.rounds = app.params.has('rounds') ? Number(app.params.get('rounds')) : null;
    frame.objective = clock < TURN ? { id: 'hospital', pos: { x: 860, y: 44, z: -518 } } : { id: 'pilots', pos: { x: 640, y: 24, z: 232 } };
    frame.pursuers = pursuers(me);
    ui.frame(frame);
  },
  render() {
    flow?.render(app.camera, lastDt);
  },
  views: () => [{ name: 'as-is', pos: [402.5, 19.62, -268], yaw: -1.62, pitch: -0.06, fov: 74 }],
  state: () => ({ screen: document.querySelector<HTMLElement>('.ui')?.dataset.screen ?? null, commands: log, settings: ui.settings }),
  dispose: () => ui.dispose(),
};

export default scene;
