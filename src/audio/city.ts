import { Rng } from '../core/rng';
import { surfaceProps, type SurfaceClass } from '../sim/surfaces';
import type { V3 } from '../sim/vec';
import { airCutoff, echoes, SPACES, SPEED_OF_SOUND, trace, type AcousticWorld, type Space, type Surroundings } from './acoustics';
import type { MachineKind } from './dsp/kernels';
import { dbToGain, perBlock, type Mixer } from './mixer';
import type { Voice, Voices } from './voices';

interface Machine {
  kind: Exclude<MachineKind, 'helicopter' | 'drone'>;
  at: V3;
  /** 0.7..1.3 varies the unit. */
  speed?: number;
}
interface ThinThing {
  at: V3;
  /** Metres. */
  diameter: number;
  length: number;
  count: number;
}

/** Fixed sound sources, all of them objects that exist in the city. The world lead supplies the list. */
export interface CitySources {
  /** Plant that runs: rooftop condensers, extract fans, transformers. */
  machines?: Machine[];
  /** Cables, rails and scaffolds that sing in the wind. */
  thin?: ThinThing[];
  /** Tops of flagpoles with a flag and halyard. */
  poles?: V3[];
  /** Points on the quay where water meets stone. */
  water?: V3[];
  /** Coaches standing with their engines running. The nearest three are live, the rest are one mass. */
  coaches?: V3[];
  /** Places on Linha 2 from which a bell may be heard. */
  tram?: V3[];
}

export type Prop = 'can.film' | 'can.lid' | 'can.turn' | 'zip' | 'drawer' | 'pushbar' | 'door.wind' | 'door.heli';

const away = (a: V3, b: V3): number => Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z);

/** Bullet impacts were made for ten materials; the rest borrow the closest. */
const HIT: Record<SurfaceClass, string> = {
  plaster: 'plaster', concrete: 'concrete', gravel: 'gravel', membrane: 'wood', bitumen: 'concrete', asphalt: 'concrete', stone: 'concrete', tile: 'tile',
  sheet_metal: 'sheet_metal', steel: 'steel', wood: 'wood', carpet: 'soil', rubber: 'soil', glass: 'glass', fabric: 'soil', plastic: 'wood', soil: 'soil', brick: 'brick', foliage: 'soil',
};

/** A live kernel placed in the world. */
class Emitter {
  /** Speed ratio from relative motion. */
  doppler = 1;
  private readonly tone: BiquadFilterNode;
  private readonly gain: GainNode;
  private readonly panner: PannerNode;
  private readonly wet: GainNode;
  private last = -1;

  constructor(
    private readonly mixer: Mixer,
    private readonly node: AudioWorkletNode,
    public at: V3,
    private readonly db: number,
    private readonly reference: number,
    /** Exponent of the distance law. 1 is free field; aircraft carry further, because their lows bend with the ground and the story needs them. */
    rolloff = 1,
  ) {
    const { context } = mixer;
    this.tone = new BiquadFilterNode(context, { type: 'lowpass', frequency: 300, Q: 0.4 });
    this.gain = new GainNode(context, { gain: 0 });
    this.panner = new PannerNode(context, {
      panningModel: mixer.output === 'headphones' ? 'HRTF' : 'equalpower', distanceModel: 'exponential', refDistance: reference, rolloffFactor: rolloff, maxDistance: 10000,
      positionX: at.x, positionY: at.y, positionZ: at.z,
    });
    perBlock(this.tone.frequency, this.panner.positionX, this.panner.positionY, this.panner.positionZ);
    this.wet = new GainNode(context, { gain: 0 });
    node.connect(this.tone).connect(this.gain).connect(this.panner).connect(mixer.inputs.world);
    this.gain.connect(this.wet).connect(mixer.reverb);
  }

  /** `shut` 0..1 puts a cabin wall between the machine and the ear. */
  update(world: AcousticWorld | null, ear: V3, dt: number, shut = 0): number {
    const { mixer } = this;
    const path = trace(world, this.at, ear);
    if (this.last >= 0 && dt > 0) {
      const closing = Math.max(-80, Math.min(80, (this.last - path.distance) / dt));
      this.doppler += (SPEED_OF_SOUND / (SPEED_OF_SOUND - closing) - this.doppler) * Math.min(1, dt * 12);
    }
    this.last = path.distance;
    mixer.to(this.tone.frequency, Math.min(path.cutoff, airCutoff(path.distance)) * Math.pow(0.016, shut), 0.04);
    mixer.to(this.gain.gain, dbToGain(this.db + path.gainDb - 11 * shut), 0.04);
    mixer.to(this.wet.gain, ((1 - shut) * Math.sqrt(this.reference)) / Math.max(1, path.distance / 6), 0.06);
    mixer.to(this.panner.positionX, path.from.x, 0.04);
    mixer.to(this.panner.positionY, path.from.y, 0.04);
    mixer.to(this.panner.positionZ, path.from.z, 0.04);
    return path.distance;
  }

  set(name: string, value: number, tau = 0.05): void {
    this.mixer.to(this.node.parameters.get(name)!, value, tau);
  }

  dispose(): void {
    this.mixer.to(this.gain.gain, 0, 0.05);
    this.node.parameters.get('alive')!.setValueAtTime(0, this.mixer.context.currentTime + 0.4);
  }
}

/** A flying machine. Move it every frame; sound follows from distance, motion and load. */
export interface Aircraft {
  at: V3;
  /** 0..1.2 rotor speed. */
  spin: number;
  /** 0..1: climbing, braking or hovering in ground effect. */
  load: number;
  /** 0 in the open air, 1 inside with the door shut. Ramp it over the closing of the door. */
  cabin: number;
  remove(): void;
}

/** Everything outside the player's body: the standing sound of Alvar, its machines, and what pursuit adds to it. */
export class City {
  world: AcousticWorld | null = null;
  private sources: CitySources = {};
  private diesels: Machine[] = [];
  private readonly rng = new Rng(1755);
  private readonly plant = new Map<Machine | ThinThing, { emitter: Emitter; speed: number | null }>();
  private readonly aircraft = new Map<Aircraft, Emitter>();
  private readonly beds = new Map<string, Voice>();
  private readonly flags = new Map<V3, Voice>();
  private clock = 0;
  private nextGull = 2;
  private nextHalyard = 1;
  private nextTram = 25;
  private seeds = 10;
  private listing = 0;
  private mass: Voice | null = null;

  constructor(
    private readonly mixer: Mixer,
    private readonly voices: Voices,
  ) {}

  setSources(sources: CitySources): void {
    for (const p of this.plant.values()) p.emitter.dispose();
    this.plant.clear();
    this.sources = sources;
    this.mass?.stop(0.3);
    this.mass = null;
    // Idle speed differs a little from coach to coach, always the same for the same coach.
    this.diesels = (sources.coaches ?? []).map((at, i) => ({ kind: 'diesel', at, speed: 0.94 + 0.12 * ((i * 0.618) % 1) }));
  }

  update(ear: V3, dt: number, air: V3, around: Surroundings): void {
    this.clock += dt;
    const wind = Math.hypot(air.x, air.z);
    const inside = around.indoors;
    this.bed('traffic', -18 + 5 * Math.min(1, ear.y / 30) - 24 * inside + 4 * (around.sky - 0.6));
    const shore = (this.sources.water ?? []).reduce((best, w) => Math.min(best, away(w, ear)), 400);
    this.bed('sea', Math.max(-36, -8 - 16 * Math.log10(Math.max(1, shore / 18))) - 18 * inside);
    const share = (...spaces: Space[]): number => 20 * Math.log10(Math.max(0.01, spaces.reduce((sum, s) => sum + around.weights[SPACES.indexOf(s)]!, 0)));
    this.bed('tone.office', -14 + share('room'));
    this.bed('tone.corridor', -12 + share('corridor'));
    this.bed('tone.stair', -13 + share('stair'));
    this.bed('tone.carpark', -12 + share('carpark', 'hall'));

    this.runMachines(ear, dt, wind);
    let cabin = 0;
    for (const [craft, emitter] of this.aircraft) {
      emitter.at = craft.at;
      const d = emitter.update(craft.cabin > 0.5 ? null : this.world, ear, dt, craft.cabin);
      cabin = Math.max(cabin, craft.cabin * craft.spin);
      emitter.set('speed', craft.spin * emitter.doppler);
      emitter.set('load', craft.load);
      emitter.set('near', Math.max(0, 1 - d / 90) ** 1.5);
    }
    this.bed('tone.cabin', cabin > 0.02 ? -3 + 20 * Math.log10(cabin) : -80, 0.12);
    this.line(ear);
    if (inside < 0.5) this.gulls(ear);
    this.flagpoles(ear, wind);
    const tram = this.sources.tram ?? [];
    if (tram.length && this.clock > this.nextTram) {
      this.nextTram = this.clock + this.rng.range(70, 200);
      // It is a stopped tram somewhere: the bell is always far away.
      const far = tram.filter((t) => away(t, ear) > 120);
      if (far.length) this.voices.play('tram', { at: this.rng.pick(far), db: 6, reference: 6, bus: 'bed', priority: 0 });
    }
  }

  /** A helicopter or drone. Keep the handle, write `at`, `spin` and `load` every frame, call `remove()` when it is gone. */
  addAircraft(kind: 'helicopter' | 'drone', at: V3): Aircraft {
    const heli = kind === 'helicopter';
    const emitter = new Emitter(this.mixer, this.kernel('flow-rotor', { kind, seed: this.seeds++ }), at, heli ? -2 : -4, heli ? 16 : 2.5, heli ? 0.68 : 0.85);
    const craft: Aircraft = {
      at,
      spin: 1,
      load: 0.4,
      cabin: 0,
      remove: () => {
        emitter.dispose();
        this.aircraft.delete(craft);
      },
    };
    this.aircraft.set(craft, emitter);
    return craft;
  }

  // --- Weapons and events. Positions are world space. ---------------------------------------------------------------

  /** The pistol in the player's own hands: the loudest thing in the game, and the street says it again. */
  shotOwn(ear: V3, around: Surroundings): void {
    this.voices.play('gun.own', { db: 15, pan: 0.06, priority: 20 });
    if (this.world) for (const e of echoes(this.world, ear, ear, around)) this.voices.play('gun.near', { at: e.from, db: 7 + 20 * Math.log10(e.strength), reference: 9, delay: e.delay, cutoff: 3600, send: 0.5, direct: true, priority: 6 });
    this.voices.play('casing', { db: -9, pan: 0.45, delay: this.rng.range(0.32, 0.5), send: 0.6 });
  }

  /** Somebody else's shot: late by its distance, edgeless when far, answered by the facades. */
  shot(at: V3, ear: V3, around: Surroundings, weapon: 'handgun' | 'rifle' = 'handgun'): void {
    if (weapon === 'rifle') {
      this.voices.play('gun.rifle', { at, db: 6, reference: 8, delay: away(at, ear) / SPEED_OF_SOUND, priority: 18 });
      return;
    }
    const d = away(at, ear);
    const travel = d / SPEED_OF_SOUND;
    const far = Math.max(0, Math.min(1, (d - 60) / 160));
    if (far < 1) this.voices.play('gun.near', { at, db: 13 + 20 * Math.log10(1 - 0.7 * far), reference: 9, delay: travel, priority: 20 });
    if (far > 0) this.voices.play('gun.far', { at, db: 12 + 20 * Math.log10(far), reference: 12, delay: travel, priority: 19 });
    if (!this.world) return;
    for (const e of echoes(this.world, at, ear, around)) {
      this.voices.play('gun.near', { at: e.from, db: 10 + 20 * Math.log10(Math.max(0.05, e.gain)), reference: 9, delay: travel + e.delay, cutoff: 3200, send: 0.5, direct: true, priority: 6 });
    }
  }

  /** A round passing. `nearest` is the closest point of its line to the head. */
  bulletPass(nearest: V3, ear: V3, weapon: 'handgun' | 'rifle' = 'handgun'): void {
    if (weapon === 'rifle') {
      this.voices.play('crack', { at: nearest, db: 14, reference: 3, direct: true, priority: 19 });
      return;
    }
    this.voices.play('bullet.pass', { at: nearest, db: 6 - 4 * Math.min(4, away(nearest, ear)), reference: 1.5, direct: true, priority: 15 });
  }

  /** `range` is the distance from muzzle to impact, for the bullet's own delay. */
  impact(at: V3, surface: number, range: number, grazing = false): void {
    const s = surfaceProps(surface).class;
    const delay = range / 350;
    this.voices.play(`hit.${HIT[s]}`, { at, db: 4, reference: 2, delay, priority: 8 });
    if (grazing && HIT[s] !== 'soil') this.voices.play('ricochet', { at, db: 0, reference: 2, delay: delay + 0.01, priority: 7 });
  }

  glass(at: V3, large: boolean): void {
    this.voices.play(large ? 'glass.large' : 'glass.small', { at, db: large ? 8 : 3, reference: 2.5, priority: 12 });
  }

  /** Shards underfoot, layered on a footfall by whoever knows where glass has fallen. */
  shards(): void {
    this.voices.play('shards', { db: -12 });
  }

  tether(at: V3): void {
    this.voices.play('arc', { at, db: 6, reference: 1.5, priority: 14 });
  }

  foam(at: V3, stage: 'splat' | 'swell' | 'set' | 'crumble'): void {
    this.voices.play(`foam.${stage}`, { at, db: { splat: 5, swell: -2, set: -2, crumble: 3 }[stage], reference: 1.8, priority: 9 });
  }

  baton(at: V3, hit: boolean): void {
    this.voices.play(hit ? 'baton.hit' : 'baton.swing', { at, db: hit ? 2 : -3, reference: 1.2, priority: 10 });
  }

  door(at: V3, open: boolean): void {
    this.voices.play(open ? 'door.open' : 'door.close', { at, db: 1, reference: 1.8 });
  }

  radio(at: V3): void {
    this.voices.play('radio', { at, db: -6, reference: 1.2 });
  }

  /**
   * Things handled in the cinematics. Without a position they are in the runner's own hands, close and dry.
   * The helicopter door meets its seal 0.62 s after the call: ramp `Aircraft.cabin` to 1 over the 0.4 s around that.
   */
  prop(name: Prop, at?: V3): Voice | null {
    return this.voices.play(name, at ? { at, db: 2, reference: 1.5, priority: 12 } : { db: -5, send: 0.12, early: false, pan: 0.08, priority: 12 });
  }

  /** Every phone in the city, unanswered. Seven seconds that end inside a ring; follow it with `AudioEngine.cut(7)`. */
  phones(): Voice | null {
    return this.voices.play('phones', { bus: 'world', db: 0, send: 0, early: false, priority: 30 });
  }

  /** The player's own pistol: hammer on nothing, magazine out, magazine in and slide forward. */
  pistol(what: 'dry' | 'out' | 'in'): void {
    this.voices.play(`pistol.${what}`, { db: -8, pan: 0.1, send: 0.3, priority: 10 });
  }

  /** A Kestrel hitting something and staying down. */
  crash(at: V3): void {
    this.voices.play('hit.sheet_metal', { at, db: 5, reference: 1.8, priority: 9 });
    this.voices.play('foam.crumble', { at, db: 3, reference: 1.5, delay: 0.04, rate: 1.3, priority: 8 });
  }

  /** Somebody else's feet, `force` 0..1. An interceptor on your roof should be heard before he is seen. */
  footstep(at: V3, surface: number, force: number): void {
    this.voices.play(`strike.${surfaceProps(surface).class}.${force > 0.5 ? 'hard' : 'soft'}`, { at, db: -6 + 7 * force, reference: 1.4, priority: 2, rate: this.rng.range(0.86, 0.98) });
  }

  bodyFall(at: V3): void {
    this.voices.play('fall', { at, db: 2, reference: 1.5, priority: 6, rate: 0.9 });
  }

  // ------------------------------------------------------------------------------------------------------------------

  private kernel(name: string, options: Record<string, unknown>): AudioWorkletNode {
    return new AudioWorkletNode(this.mixer.context, name, { numberOfInputs: 0, numberOfOutputs: 1, outputChannelCount: [1], processorOptions: options });
  }

  /** The mass of idling coaches sits at the middle of the line, weighted towards the listener. */
  private line(ear: V3): void {
    const coaches = this.sources.coaches ?? [];
    if (!coaches.length) return;
    let sum = 0;
    const at = { x: 0, y: 0, z: 0 };
    for (const c of coaches) {
      const w = 1 / Math.max(4, away(c, ear)) ** 2;
      sum += w;
      at.x += c.x * w;
      at.y += c.y * w;
      at.z += c.z * w;
    }
    const middle = { x: at.x / sum, y: at.y / sum, z: at.z / sum };
    if (this.mass && !this.mass.ended) this.mass.move(middle);
    else this.mass = this.voices.play('coaches', { at: middle, db: 4, reference: 9, attack: 1, bus: 'world', priority: 2 });
  }

  private bed(clip: string, db: number, tau = 0.3): void {
    const v = this.beds.get(clip);
    if (db < -50) {
      v?.stop(0.6);
      this.beds.delete(clip);
    } else if (v && !v.ended) v.setLevel(db, tau);
    else {
      const next = this.voices.play(clip, { bus: 'bed', db, attack: tau * 4, send: 0, priority: 1 });
      if (next) this.beds.set(clip, next);
    }
  }

  private gulls(ear: V3): void {
    if (this.clock < this.nextGull) return;
    this.nextGull = this.clock + this.rng.range(5, 26);
    const a = this.rng.range(0, 2 * Math.PI);
    const r = this.rng.range(25, 140);
    const at = { x: ear.x + r * Math.cos(a), y: ear.y + this.rng.range(8, 35), z: ear.z + r * Math.sin(a) };
    this.voices.play(`gull.${this.rng.int(0, 2)}`, { at, db: -5, reference: 6, bus: 'bed', rate: this.rng.range(0.92, 1.1), priority: 0 });
  }

  private flagpoles(ear: V3, wind: number): void {
    for (const pole of this.sources.poles ?? []) {
      const d = away(pole, ear);
      const flag = this.flags.get(pole);
      if (d > 50) {
        flag?.stop(0.5);
        this.flags.delete(pole);
      } else if (flag && !flag.ended) flag.setLevel(-13 + 1.6 * Math.min(8, wind - 4), 0.4);
      else {
        const v = this.voices.play('flag', { at: pole, db: -13, attack: 0.5, reference: 2, bus: 'bed', priority: 0 });
        if (v) this.flags.set(pole, v);
      }
      if (d < 70 && this.clock > this.nextHalyard) {
        this.nextHalyard = this.clock + (this.rng.range(0.8, 5) * 6) / Math.max(2, wind);
        this.voices.play('halyard', { at: pole, db: -11, reference: 2, bus: 'bed', rate: this.rng.range(0.97, 1.03), priority: 0 });
      }
    }
  }

  /** Runs kernels only for the nearest few installations; hysteresis stops them flickering at the edge. */
  private runMachines(ear: V3, dt: number, wind: number): void {
    this.listing -= dt;
    if (this.listing <= 0) {
      this.listing = 0.4;
      const nearest = <T extends Machine | ThinThing>(list: T[], limit: number): T[] =>
        list
          .map((m) => ({ m, d: away(m.at, ear) }))
          .filter((x) => x.d < (this.plant.has(x.m) ? 48 : 40))
          .sort((a, b) => a.d - b.d)
          .slice(0, limit)
          .map((x) => x.m);
      const machines = [...nearest(this.sources.machines ?? [], 4), ...nearest(this.diesels, 3)];
      const thin = nearest(this.sources.thin ?? [], 2);
      const keep = new Set<Machine | ThinThing>([...machines, ...thin]);
      for (const [m, p] of this.plant) {
        if (keep.has(m)) continue;
        p.emitter.dispose();
        this.plant.delete(m);
      }
      for (const m of machines) {
        if (this.plant.has(m)) continue;
        const emitter = new Emitter(this.mixer, this.kernel('flow-rotor', { kind: m.kind, seed: this.seeds++ }), m.at, -18, 1.8);
        this.plant.set(m, { emitter, speed: m.speed ?? 1 });
      }
      for (const m of thin) {
        if (this.plant.has(m)) continue;
        const emitter = new Emitter(this.mixer, this.kernel('flow-aeolian', { seed: this.seeds++ }), m.at, 0, 2.5);
        for (const k of ['diameter', 'length', 'count'] as const) emitter.set(k, m[k], 0.001);
        this.plant.set(m, { emitter, speed: null });
      }
    }
    for (const { emitter, speed } of this.plant.values()) {
      const d = emitter.update(this.world, ear, dt);
      if (speed === null) emitter.set('speed', wind * 1.25, 0.2);
      else {
        emitter.set('speed', speed * emitter.doppler);
        emitter.set('near', Math.max(0, 1 - d / 14));
      }
    }
  }
}
