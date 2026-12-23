/** What the run sounds like and throws up: the event stream turned into audio calls and particles. Nothing here is read back. */
import type { Aircraft, AudioEngine } from '../audio';
import type { FlowRenderer } from '../render/renderer';
import type { SimEvent } from '../sim/contract';
import type { GameEvent } from '../sim/pursuit/contract';
import { surfaceProps } from '../sim/surfaces';
import { dist, type V3 } from '../sim/vec';
import type { Run, RunSnapshot } from './run';

type Triple = [number, number, number];
const t = (p: V3): Triple => [p.x, p.y, p.z];

/** Linear colour of the dust of a surface class. */
const DUST: Partial<Record<ReturnType<typeof surfaceProps>['class'], Triple>> = {
  gravel: [0.42, 0.4, 0.36], brick: [0.42, 0.2, 0.13], soil: [0.2, 0.15, 0.1], wood: [0.45, 0.33, 0.2], bitumen: [0.15, 0.15, 0.15], asphalt: [0.18, 0.18, 0.18], tile: [0.6, 0.55, 0.5],
};
const DUSTY = new Set(['gravel', 'soil', 'concrete', 'plaster', 'bitumen', 'brick', 'asphalt']);
const HARD = new Set(['sheet_metal', 'steel']);

export class Senses {
  private heli: Aircraft | null = null;
  private readonly drones = new Map<number, Aircraft>();
  private combat = 0;
  /** Seconds of ringing ears after a hit or a fall. */
  private stunned = 0;

  constructor(private readonly audio: AudioEngine | null, private readonly flow: FlowRenderer) {}

  private dust(at: V3, normal: V3, surface: number, strength: number, drift?: V3): void {
    const { class: kind } = surfaceProps(surface);
    if (!DUSTY.has(kind)) return;
    const color = DUST[kind];
    this.flow.effects.spawn({ kind: 'dust', pos: t(at), normal: t(normal), strength: kind === 'gravel' || kind === 'soil' ? strength : strength * 0.45, ...(color && { color }), ...(drift && { drift: t(drift) }) });
  }

  private body(e: SimEvent, own: boolean): void {
    if (e.type === 'footfall' && e.force > (own ? 1.9 : 1.6)) this.dust(e.point, e.normal, e.surface, Math.min(1.6, e.force / 3));
    else if (e.type === 'landing' && e.impact > 3) this.dust(e.point, { x: 0, y: 1, z: 0 }, e.surface, Math.min(3, e.impact / 3));
    else if (e.type === 'scrape' && e.speed > 1.5) this.dust(e.point, { x: 0, y: 1, z: 0 }, e.surface, 0.35);
    else if (e.type === 'hand' && e.kind === 'slap') this.dust(e.point, e.normal, e.surface, 0.4);
  }

  event(e: GameEvent, run: Run): void {
    const { audio, flow } = this;
    const ear = audio?.voices.ear ?? run.player.eye;
    const city = audio?.city;
    switch (e.type) {
      case 'unit-body': {
        const b = e.event;
        this.body(b, false);
        if (b.type === 'footfall' && dist(b.point, ear) < 45) city?.footstep(b.point, b.surface, Math.min(1, b.force / 3.2));
        else if (b.type === 'landing' && b.impact > 2.5) b.result === 'hard' || b.result === 'fatal' ? city?.bodyFall(b.point) : city?.footstep(b.point, b.surface, 1);
        break;
      }
      case 'shot': {
        const muzzle = e.path[0]!;
        const next = e.path[1] ?? muzzle;
        this.combat = 5;
        if (e.by === 'runner') audio?.city.shotOwn(ear, audio.around);
        else audio?.city.shot(muzzle, ear, audio.around, e.weapon);
        this.weapon = e.weapon;
        const l = Math.max(0.01, dist(muzzle, next));
        flow.effects.spawn({ kind: 'smoke', pos: t(muzzle), normal: [(next.x - muzzle.x) / l, (next.y - muzzle.y) / l, (next.z - muzzle.z) / l], strength: 0.5 });
        flow.effects.spawn({ kind: 'sparks', pos: t(muzzle), normal: [(next.x - muzzle.x) / l, (next.y - muzzle.y) / l, (next.z - muzzle.z) / l], strength: 0.7 });
        this.muzzle = muzzle;
        break;
      }
      case 'impact': {
        city?.impact(e.at, e.surface, dist(this.muzzle, e.at), e.kind === 'ricochet');
        const { class: kind } = surfaceProps(e.surface);
        const color = DUST[kind];
        flow.effects.spawn({ kind: HARD.has(kind) || e.kind === 'ricochet' ? 'sparks' : 'chips', pos: t(e.at), normal: t(e.normal), strength: 1, ...(color && !HARD.has(kind) && { color }) });
        break;
      }
      case 'whiz':
        city?.bulletPass(e.at, ear, this.weapon);
        break;
      case 'dry-fire':
        if (e.by === 'runner') city?.pistol('dry');
        break;
      case 'reload':
        if (e.by === 'runner') city?.pistol(e.phase === 'start' ? 'out' : 'in');
        break;
      case 'glass':
        city?.glass(e.at, e.phase === 'break');
        flow.effects.spawn({ kind: 'chips', pos: t(e.at), normal: [0, 1, 0], strength: e.phase === 'break' ? 3 : 1, color: [0.6, 0.72, 0.74] });
        break;
      case 'foam':
        if (e.phase !== 'gone' && e.phase !== 'flight') city?.foam(e.at, e.phase);
        if (e.phase === 'swell' || e.phase === 'crumble') flow.effects.spawn({ kind: 'foam', pos: t(e.at), normal: [0, 1, 0], strength: 2 });
        break;
      case 'strike':
        if (e.on !== null) city?.baton(e.at, true);
        break;
      case 'reaction':
        if (e.kind === 'fall' || e.kind === 'down') city?.bodyFall(e.at);
        break;
      case 'arrive':
        break;
      case 'door':
        city?.door(e.at, true);
        break;
      case 'hurt':
        if (e.amount > 0.04) audio?.hurt(e.amount);
        if (e.amount > 0.15) this.stunned = 0.5 + 2 * e.amount;
        break;
      case 'kestrel':
        if (e.what === 'tether') city?.tether(e.at);
        else if (e.what === 'bump' || e.what === 'down') city?.crash(e.at);
        break;
      case 'loose':
        if (e.speed > 1) city?.footstep(e.at, e.surface, Math.min(1, e.speed / 6));
        break;
      default:
        if (isBody(e)) {
          audio?.event(e);
          this.body(e, true);
          if (e.type === 'landing' && e.result === 'hard') this.stunned = 1.4;
        }
    }
  }
  private muzzle: V3 = { x: 0, y: 0, z: 0 };
  /** Of the last shot, since `whiz` does not say. */
  private weapon: 'handgun' | 'rifle' = 'handgun';

  /** Once per displayed frame. `dt` is real time. */
  update(run: Run, now: RunSnapshot, dt: number, timeScale: number, camera?: { position: V3; yaw: number; pitch: number }): void {
    const { audio } = this;
    const h = now.helicopter;
    // The wash of the rotor picks up what lies on the roof.
    const height = h.position.y - run.options.course.sites.at(-1)!.at.y;
    if ((h.phase === 'landing' || h.phase === 'waiting' || h.phase === 'lifting') && height < 14 && dt > 0 && Math.random() < dt * 22 * h.load) {
      const a = Math.random() * 6.28;
      const r = 2 + Math.random() * 5;
      const out: Triple = [Math.cos(a), 0.12, Math.sin(a)];
      const pad = run.options.course.sites.at(-1)!.at;
      this.flow.effects.spawn({ kind: 'dust', pos: [pad.x + out[0] * r, pad.y + 0.1, pad.z + out[2] * r], normal: out, strength: 1.6, drift: [out[0] * 9, 0.6, out[2] * 9] });
    }
    if (!audio) return;
    this.combat = Math.max(0, this.combat - dt);
    this.stunned = Math.max(0, this.stunned - dt);
    this.heli ??= audio.city.addAircraft('helicopter', h.position);
    this.heli.at = { x: h.position.x, y: h.position.y + 2.5, z: h.position.z };
    this.heli.load = h.load;
    this.heli.cabin = h.cabin ?? 0;
    const flying = new Set<number>();
    for (const k of now.hunt.kestrels) {
      if (k.intent === 'wreck') continue;
      flying.add(k.id);
      let craft = this.drones.get(k.id);
      if (!craft) this.drones.set(k.id, (craft = audio.city.addAircraft('drone', k.position)));
      craft.at = k.position;
      craft.spin = 0.55 + 0.55 * k.throttle; // as src/props/kestrel.ts turns the propellers
      craft.load = k.throttle;
    }
    for (const [id, craft] of this.drones) {
      if (flying.has(id)) continue;
      craft.remove();
      this.drones.delete(id);
    }
    const wash = run.helicopter.wash(now.player.eye);
    audio.wind = { x: 4.2 + wash.x, y: 0, z: -3 + wash.z };
    audio.setMix(camera ? 'cinematic' : run.outcome || this.stunned > 0 ? 'down' : this.combat > 0 ? 'combat' : null);
    audio.score.setAct(run.outcome ? null : (`act${now.hunt.act}` as 'act1'));
    audio.update({ dt, player: now.player, timeScale, ...(camera && { camera }) });
  }

  reset(): void {
    for (const c of this.drones.values()) c.remove();
    this.drones.clear();
    this.combat = this.stunned = 0;
  }
}

const BODY = new Set(['footfall', 'hand', 'takeoff', 'landing', 'scrape', 'near-miss', 'verb', 'stumble', 'bump']);
const isBody = (e: GameEvent): e is SimEvent => BODY.has(e.type);
