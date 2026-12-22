/**
 * The sequencer. A film is a list of shots, what moves in them, and moments. Everything is a function of the time since
 * the shot began, so a film can be stopped, scrubbed and played again with the same picture.
 */
import * as THREE from 'three/webgpu';
import type { Actor } from '../character/actor';
import type { Sequence, Set, Shown } from '../game/stage';
import type { FlowRenderer, Optics } from '../render/renderer';
import type { V3 } from '../sim/vec';
import { loadSettings, prefersReducedMotion } from '../ui/settings';
import { type Brief, fieldOf, type Frame, Take } from './operator';

/** Something that moves during a shot: a person, a door, a line of washing. */
export interface Act {
  /** Puts it to the first moment of the shot, already in motion if the shot says so. */
  reset(): void;
  /** `t` is the time in the shot. `eye` is the camera, brought closer by the length of the lens, for levels of detail. */
  update(t: number, dt: number, eye: V3): void;
  /** Shown only while one of its shots is on. */
  readonly object?: THREE.Object3D | undefined;
  /** What has to be ready to draw, if that is more or other than `object`. */
  readonly things?: readonly THREE.Object3D[];
}

/**
 * The first picture of a mesh is empty, because its shader is built while the picture is drawn. So everything is drawn
 * once before the film begins, smaller than a pixel in front of the camera.
 */
async function rehearse(set: Set, things: readonly THREE.Object3D[]): Promise<void> {
  const tiny = new THREE.Group();
  const homes = things.map((o) => ({ o, parent: o.parent, visible: o.visible, at: o.position.clone() }));
  const culled: THREE.Object3D[] = [];
  for (const { o } of homes) {
    o.visible = true;
    o.position.set(0, 0, 0);
    tiny.add(o);
    o.traverse((m) => {
      if (m.frustumCulled) culled.push(m);
      m.frustumCulled = false;
    });
  }
  tiny.scale.setScalar(1e-5);
  set.flow.dynamic.add(tiny);
  for (let i = 0; i < 14; i++) {
    tiny.position.set(0, 0, -1.5).applyQuaternion(set.camera.quaternion).add(set.camera.position);
    await new Promise((r) => requestAnimationFrame(r));
  }
  tiny.removeFromParent();
  for (const { o, parent, visible, at } of homes) {
    o.visible = visible;
    o.position.copy(at);
    o.removeFromParent();
    parent?.add(o);
  }
  for (const m of culled) m.frustumCulled = true;
}

export interface Shot {
  name: string;
  /** Seconds from the start of the film. A shot ends where the next one begins. */
  at: number;
  /** A camera of its own. Left out: the runner's eyes. */
  take?: Omit<Brief, 'seconds'>;
  acts?: readonly Act[];
  optics?: Partial<Optics>;
  /** The simulation of the run goes on underneath. */
  live?: boolean;
  /** Seconds of black at the start. */
  black?: number;
  /** The runner's body plays a part in this shot, so the game leaves it alone. */
  own?: boolean;
}

/** Something that happens once when its time comes, and not at all when the film is scrubbed past it. */
export interface Moment {
  at: number;
  run(): void;
}

/** A film camera in good light: a real lens, 1/100 s, grain that belongs to it. Exposure is pulled by hand on top. */
export const FILM_CAMERA: Partial<Optics> = { distortion: 0.008, shutter: 1 / 100, glare: 0.035, noise: 0.34, sharpen: 0.3, vignette: 0.1, fringe: 0.35 };

export interface Script {
  shots: readonly Shot[];
  moments?: readonly Moment[];
  /** Where a skip lands, and what it has to say there. Skipping again after that ends the film. */
  skip?: { to: number; run(): void };
  /** Whose body plays the runner. Somebody else may be chosen after the film was prepared. */
  me?: Actor;
  /** Called when the picture ends or is skipped; leaves the world as the next part needs it. */
  finish?(skipped: boolean): void;
  /** Called for `! events` of the dialogue scene. */
  cue?(name: string): void;
}

/** An f-number, or everything sharp. */
const flowStop = (flow: FlowRenderer, stop: number | undefined): void => void (flow.optics.aperture = stop ?? null);
const STEP = 1 / 60;
const PLAY_LENS = Math.tan((37 * Math.PI) / 180);

export class Film implements Sequence {
  readonly seconds = null;
  live = false;
  private script: Script | null = null;
  private takes: (Take | null)[] = [];
  private current = -1;
  private done = -1;
  private optics: Optics | null = null;
  private set: Set | null = null;
  private readonly eye = new THREE.Vector3();

  /** `make` loads what the film needs. The film begins when everything is there. */
  constructor(readonly name: string, private readonly make: (set: Set) => Promise<Script>, private readonly black = false) {}

  get shots(): readonly Shot[] {
    return this.script?.shots ?? [];
  }
  /** The shot on the screen. */
  get shot(): Shot | null {
    return this.script?.shots[this.current] ?? null;
  }

  private ready: Promise<void> | null = null;

  prepare(set: Set): Promise<void> {
    return (this.ready ??= this.load(set));
  }

  async start(set: Set): Promise<void> {
    this.optics = { ...set.flow.optics };
    if (this.black) set.flow.optics.fade = 1;
    await this.prepare(set);
    if (this.script?.me && this.script.me !== set.me) {
      this.ready = null;
      await this.prepare(set);
    }
  }

  /** The time at which the film goes on after a skip, or null when it has to end. */
  skip(): number | null {
    const to = this.script?.skip;
    if (!to || this.done >= to.to) return null;
    this.seek(to.to);
    to.run();
    return to.to;
  }

  private async load(set: Set): Promise<void> {
    this.set = set;
    const script = await this.make(set);
    const calm = prefersReducedMotion(loadSettings());
    script.shots.forEach((s, i) => {
      if (i > 0 && s.at <= script.shots[i - 1]!.at) throw new Error(`${this.name}: shot ${s.name} does not come after ${script.shots[i - 1]!.name}`);
      for (const { object } of s.acts ?? []) {
        if (!object) continue;
        set.add(object);
        object.visible = false;
      }
    });
    this.takes = script.shots.map((s, i) => {
      const end = script.shots[i + 1]?.at ?? s.at + 30;
      // Who asked for less motion gets a tripod.
      const rig = calm && s.take?.rig === 'shoulder' ? 'sticks' : s.take?.rig;
      return s.take && rig ? new Take({ ...s.take, rig, seconds: end - s.at }) : null;
    });
    await rehearse(set, [...new globalThis.Set(script.shots.flatMap((s) => s.acts ?? []).flatMap((a) => a.things ?? (a.object ? [a.object] : [])))]);
    this.script = script;
  }

  frame(t: number, dt: number): Shown {
    const { script, set } = this;
    if (!script || !set) return false;
    let index = this.current;
    while (index + 1 < script.shots.length && script.shots[index + 1]!.at <= t) index++;
    if (index !== this.current) this.cut(index);
    for (const m of script.moments ?? []) if (m.at > this.done && m.at <= t) m.run();
    // A moment may have ended the film. What play has back by then is no longer ours to change.
    if (!this.script) return false;
    this.done = Math.max(this.done, t);
    return this.show(t, dt);
  }

  cue(name: string): void {
    this.script?.cue?.(name);
  }

  finish(_set: Set, skipped: boolean): void {
    if (this.set && this.optics) this.set.flow.optics = this.optics;
    const { script } = this;
    this.script = null;
    script?.finish?.(skipped);
    this.set?.flow.resetHistory();
  }

  /** Puts the film to any time without sound, exactly as playing it would have. `fresh` false keeps what is going on. */
  seek(t: number, fresh = true): void {
    const { script } = this;
    if (!script) return;
    const index = script.shots.findLastIndex((s) => s.at <= t);
    if (fresh) this.current = -1;
    this.done = t;
    this.cut(Math.max(0, index));
    const { at } = script.shots[this.current]!;
    for (let s = at; s < t; s += STEP) this.show(Math.min(t, s + STEP), Math.min(STEP, t - s));
  }

  private cut(index: number): void {
    const { script, set } = this;
    const before = new globalThis.Set(script!.shots[this.current]?.acts ?? []);
    const shot = script!.shots[index]!;
    this.current = index;
    for (const a of before) if (a.object && !shot.acts?.includes(a)) a.object.visible = false;
    for (const a of shot.acts ?? []) {
      if (a.object) a.object.visible = true;
      // What was already moving in the last shot goes on.
      if (!before.has(a)) a.reset();
    }
    this.live = shot.live ?? false;
    if (set) {
      set.flow.optics = { ...this.optics!, ...(shot.take ? FILM_CAMERA : {}), ...shot.optics, ...(this.optics!.shutter === 0 && { shutter: 0 }) };
      flowStop(set.flow, shot.take?.stop);
      // The runner's eyes are those of play from their first picture on.
      if (!shot.take) set.camera.fov = set.playFov;
      const last = script!.shots[index - 1];
      // From eyes to the same eyes there is no cut.
      if (shot.take || !last || last.take) set.flow.resetHistory();
    }
  }

  private show(t: number, dt: number): Shown {
    const { set } = this;
    const shot = this.shot!;
    const own = t - shot.at;
    const take = this.takes[this.current];
    if (shot.black !== undefined) set!.flow.optics.fade = own < shot.black ? 1 : 0;
    const camera = set!.camera;
    if (take) this.look(take.at(own), camera, set!.flow);
    const near = take ? Math.tan((camera.fov * Math.PI) / 360) / PLAY_LENS : 1;
    for (const a of shot.acts ?? []) {
      this.eye.copy(camera.position);
      const o = a.object;
      if (o && near !== 1) this.eye.lerp(o.position, 1 - near);
      a.update(own, dt, this.eye);
    }
    return shot.own ? 'own' : take !== null;
  }

  private look(f: Frame, camera: THREE.PerspectiveCamera, flow: FlowRenderer): void {
    camera.position.set(f.position.x, f.position.y, f.position.z);
    camera.rotation.set(f.pitch, f.yaw, f.roll, 'YXZ');
    camera.fov = fieldOf(f.lens, camera.aspect);
    camera.updateMatrixWorld();
    flow.optics.exposureBias = f.exposure;
    flow.optics.focus = f.focus;
  }
}
