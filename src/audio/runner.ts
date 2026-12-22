import { Rng } from '../core/rng';
import type { PlayerSnapshot, SimEvent } from '../sim/contract';
import { surfaceProps, type SurfaceClass } from '../sim/surfaces';
import type { V3 } from '../sim/vec';
import type { AcousticWorld, Surroundings } from './acoustics';
import { dbToGain, type Mixer } from './mixer';
import type { Voices } from './voices';

const clamp = (x: number, lo = 0, hi = 1): number => Math.max(lo, Math.min(hi, x));
const lerp = (a: number, b: number, t: number): number => a + (b - a) * clamp(t);

/** How each surface sounds when cloth, sole or skin drags over it. Units as in the Friction kernel. */
const DRAG: Record<SurfaceClass, { grain: number; width: number; grit: number; rub: number; centre: number; ringHz: number; ring: number; squeal: number }> = {
  plaster: { grain: 320, width: 0.4, grit: 0.8, rub: 0.7, centre: 1500, ringHz: 200, ring: 0, squeal: 0 },
  concrete: { grain: 260, width: 0.45, grit: 1.1, rub: 0.55, centre: 1100, ringHz: 200, ring: 0, squeal: 0.08 },
  gravel: { grain: 420, width: 0.6, grit: 2.4, rub: 0.3, centre: 700, ringHz: 200, ring: 0, squeal: 0 },
  membrane: { grain: 90, width: 0.7, grit: 0.4, rub: 0.9, centre: 750, ringHz: 95, ring: 0.05, squeal: 0.25 },
  bitumen: { grain: 520, width: 0.35, grit: 1.4, rub: 0.7, centre: 1500, ringHz: 200, ring: 0, squeal: 0 },
  asphalt: { grain: 420, width: 0.4, grit: 1.4, rub: 0.6, centre: 1250, ringHz: 200, ring: 0, squeal: 0 },
  stone: { grain: 160, width: 0.35, grit: 0.7, rub: 0.6, centre: 1300, ringHz: 200, ring: 0, squeal: 0.1 },
  tile: { grain: 70, width: 0.25, grit: 0.4, rub: 0.7, centre: 1800, ringHz: 1450, ring: 0.04, squeal: 0.4 },
  sheet_metal: { grain: 130, width: 0.35, grit: 0.6, rub: 0.5, centre: 1200, ringHz: 170, ring: 0.5, squeal: 0.15 },
  steel: { grain: 110, width: 0.3, grit: 0.5, rub: 0.5, centre: 1500, ringHz: 420, ring: 0.3, squeal: 0.15 },
  wood: { grain: 150, width: 0.55, grit: 0.7, rub: 0.7, centre: 900, ringHz: 180, ring: 0.12, squeal: 0.1 },
  carpet: { grain: 60, width: 1.0, grit: 0.2, rub: 1.1, centre: 650, ringHz: 200, ring: 0, squeal: 0 },
  rubber: { grain: 60, width: 0.8, grit: 0.3, rub: 0.9, centre: 800, ringHz: 200, ring: 0, squeal: 0.6 },
  glass: { grain: 40, width: 0.25, grit: 0.25, rub: 0.7, centre: 1700, ringHz: 240, ring: 0.1, squeal: 0.6 },
  fabric: { grain: 40, width: 1.0, grit: 0.15, rub: 1.2, centre: 900, ringHz: 200, ring: 0, squeal: 0 },
  plastic: { grain: 120, width: 0.4, grit: 0.5, rub: 0.7, centre: 1100, ringHz: 260, ring: 0.15, squeal: 0.2 },
  soil: { grain: 380, width: 0.9, grit: 1.6, rub: 0.5, centre: 600, ringHz: 200, ring: 0, squeal: 0 },
  foliage: { grain: 300, width: 0.5, grit: 1.0, rub: 1.3, centre: 2400, ringHz: 200, ring: 0, squeal: 0 },
  brick: { grain: 360, width: 0.4, grit: 1.2, rub: 0.7, centre: 1400, ringHz: 200, ring: 0, squeal: 0 },
};

type Effort = 'jump' | 'land' | 'strain' | 'pain' | 'recover';
/** Variations of each, ordered from restrained to hard, and the seconds before the same kind may be heard again. */
const COUNT: Record<Effort, number> = { jump: 8, land: 8, strain: 5, pain: 6, recover: 4 };
const REST: Record<Effort, number> = { jump: 1.6, land: 0.9, strain: 4.5, pain: 0.7, recover: 12 };

/** Surfaces thin enough that the whole object answers a blow. */
const RESONANT = new Set<SurfaceClass>(['sheet_metal', 'steel']);

/**
 * The player's own body: contacts, breath, heart, clothing and the wind at the ears.
 * Everything follows the simulation's contacts and speeds; nothing here has its own idea of what the body does.
 */
export class Runner {
  /** Whose throat it is. Null keeps breath and drops every effort sound. */
  body: 'woman' | 'man' | null = 'woman';
  private readonly rng = new Rng(7);
  private readonly uttered = new Map<Effort, number>();
  private hanging = 0;
  private recoverAt = Infinity;
  private readonly wind: AudioWorkletNode;
  private readonly cloth: AudioWorkletNode;
  private readonly friction: AudioWorkletNode;
  private readonly planted = { leftFoot: false, rightFoot: false };
  private readonly breath = { next: 1, out: false, armed: false, held: 0, until: 0 };
  /** Seconds of simulated time, so slow motion slows the lungs too. */
  private clock = 0;
  private beat = 1;
  private exertion = 0;
  private drag = 0;
  private dragLeft = 0;
  private gust = 0;
  private gustSide = 0;
  private lastGasp = -10;
  private surface = 2;

  constructor(
    private readonly mixer: Mixer,
    private readonly voices: Voices,
  ) {
    const { context } = mixer;
    const kernel = (name: string, gain: number, seed: number): [AudioWorkletNode, GainNode] => {
      const node = new AudioWorkletNode(context, name, { numberOfInputs: 0, numberOfOutputs: 1, outputChannelCount: [2], processorOptions: { seed } });
      const level = new GainNode(context, { gain });
      node.connect(level).connect(mixer.inputs.body);
      return [node, level];
    };
    [this.wind] = kernel('flow-wind', 1.5, 1);
    [this.cloth] = kernel('flow-cloth', 0.5, 2);
    const [friction, level] = kernel('flow-friction', 0.42, 3);
    this.friction = friction;
    level.connect(mixer.reverb);
    level.connect(mixer.early);
  }

  event(e: SimEvent, world: AcousticWorld | null): void {
    const { voices, rng } = this;
    switch (e.type) {
      case 'footfall': {
        const s = surfaceProps(e.surface).class;
        const force = clamp((e.force - 0.8) / 2.4);
        const pan = e.foot === 'left' ? -0.17 : 0.17;
        const rate = rng.range(0.955, 1.045);
        if (e.kind === 'rung') {
          voices.play('strike.steel.soft', { db: -14 + 6 * force, pan, rate });
          voices.play('ring.ladder', { db: -17 + 6 * force, pan, rate });
          return;
        }
        const clip = e.kind === 'land' ? `land.${s}` : `strike.${s}.${force > 0.42 ? 'hard' : 'soft'}`;
        voices.play(clip, { db: lerp(-13, 1, force) + rng.range(-1.2, 1.2), pan, rate, cutoff: lerp(6000, 20000, force), priority: 5 });
        if (e.kind === 'wall') voices.play(`push.${s}`, { db: -13, pan, rate: 1.05, delay: 0.03 });
        this.conduct(force);
        this.ring(world, e.point, e.normal, s, lerp(-22, -9, force), pan);
        if (this.breath.armed) this.breath.next = this.clock;
        return;
      }
      case 'hand': {
        const s = surfaceProps(e.surface).class;
        const force = clamp(e.force / 1.6);
        const pan = e.hand === 'left' ? -0.32 : 0.32;
        if (e.kind === 'release') {
          voices.play(`push.${s}`, { db: -26, pan, rate: 1.25 });
          return;
        }
        voices.play(e.kind === 'grab' ? `grab.${s}` : `slap.${s}`, { db: lerp(-15, -5, force), pan, rate: rng.range(0.94, 1.06), priority: 5 });
        this.ring(world, e.point, e.normal, s, lerp(-20, -8, force), pan);
        return;
      }
      case 'landing': {
        const s = surfaceProps(e.surface).class;
        const hit = clamp((e.impact - 2) / 9);
        voices.play(`land.${s}`, { db: lerp(-10, 2, hit), rate: lerp(1.04, 0.9, hit), priority: 8 });
        this.conduct(0.6 + hit);
        this.ring(world, e.point, { x: 0, y: 1, z: 0 }, s, lerp(-14, -3, hit), 0);
        if (e.result === 'rolled') {
          voices.play('fall', { db: -9, delay: 0.09, rate: 1.1 });
          this.startDrag(s, 2.2, 0.35);
        } else if (e.result === 'hard' || e.result === 'fatal') voices.play('fall', { db: 1, delay: 0.02, rate: 0.92, priority: 9 });
        if (hit > 0.18) this.utter(hit > 0.42 ? 'land' : 'jump', hit, lerp(-17, -7, hit));
        if (e.result === 'hard') this.recoverAt = this.clock + 0.9;
        return;
      }
      case 'scrape':
        this.startDrag(surfaceProps(e.surface).class, e.speed * (e.part === 'hand' ? 0.6 : 1), 0.09);
        return;
      case 'near-miss':
        this.gust = clamp((e.speed / 9) * (1.3 - e.distance));
        this.gustSide = e.side;
        if (this.gust > 0.55 && this.clock - this.lastGasp > 6) {
          this.lastGasp = this.clock;
          voices.play('gasp', { db: -14, send: 0.4 });
          this.breath.out = true;
          this.breath.next = this.clock + 0.45;
        }
        return;
      case 'stumble':
        voices.play(`push.${surfaceProps(this.surface).class}`, { db: -8, rate: 0.9 });
        this.utter(e.severity > 0.6 ? 'land' : 'jump', e.severity * 0.7, lerp(-18, -11, e.severity));
        return;
      case 'bump':
        voices.play('fall', { db: lerp(-14, 0, e.speed / 7), rate: 1.05 });
        voices.play(`slap.${surfaceProps(e.surface).class}`, { db: lerp(-18, -6, e.speed / 7) });
        if (e.speed > 3) this.utter('land', clamp(e.speed / 9), -11);
        return;
      case 'takeoff':
        voices.play(`push.${surfaceProps(e.surface).class}`, { db: -9, rate: 0.95 });
        // Most jumps are silent. A big one, or any one late in a hard run, costs some air.
        if (e.velocity.y > 4.2 || (this.exertion > 0.45 && rng.next() < 0.4)) this.utter('jump', clamp(0.2 + this.exertion * 0.7), -19);
        return;
      case 'verb':
        return;
    }
  }

  /** `air` is the wind in m/s, world space. `scale` is the time scale the simulation runs at. */
  update(p: PlayerSnapshot, dt: number, scale: number, air: V3, around: Surroundings): void {
    this.surface = p.surface;
    this.clock += dt * scale;
    const speed = Math.hypot(p.velocity.x, p.velocity.z);

    // Toe-off: a foot that carried weight has just left the ground.
    for (const foot of ['leftFoot', 'rightFoot'] as const) {
      const { active, surface } = p.contacts[foot];
      if (this.planted[foot] && !active && p.mode === 'ground' && speed > 1) {
        this.voices.play(`push.${surfaceProps(surface).class}`, { db: lerp(-23, -9, speed / 8.5), pan: foot === 'leftFoot' ? -0.15 : 0.15, rate: this.rng.range(0.94, 1.08), send: 0.6 });
      }
      this.planted[foot] = active;
    }

    // Wind relative to the head. A wall upwind shelters; height and open sky make it stronger and rougher.
    const lift = clamp(p.altitude / 25);
    const blow = Math.hypot(air.x, air.z);
    const upwind = blow > 0.1 ? around.clearance(-air.x / blow, -air.z / blow) : 90;
    const shelter = (1 - 0.92 * around.indoors) * lerp(0.18, 1, upwind / 22) * lerp(0.75, 1.25, lift);
    const rx = p.velocity.x - air.x * shelter;
    const rz = p.velocity.z - air.z * shelter;
    const relative = Math.hypot(rx, p.velocity.y, rz) * (0.35 + 0.65 * Math.min(1, scale));
    const angle = Math.atan2(rx * Math.cos(p.viewYaw) - rz * Math.sin(p.viewYaw), -rx * Math.sin(p.viewYaw) - rz * Math.cos(p.viewYaw));
    this.gust *= Math.exp((-dt * scale) / 0.11);
    this.set(this.wind, 'speed', relative * (1 + 0.5 * this.gust), 0.04);
    this.set(this.wind, 'angle', this.gust > 0.15 ? angle * (1 - this.gust) + this.gustSide * 1.2 * this.gust : angle);
    this.set(this.wind, 'gust', lerp(0.35, 0.95, lift * around.sky));
    this.set(this.wind, 'edge', this.gust, 0.008);

    // Clothing: arms and legs swing against each other twice per stride.
    const grounded = p.mode === 'ground';
    const swing = grounded ? speed * 0.6 : p.mode === 'air' ? 1.6 : 1.2 + speed * 0.35;
    const cycle = grounded ? Math.abs(Math.sin(2 * Math.PI * p.phase)) : 0.6;
    this.set(this.cloth, 'left', swing * cycle * scale);
    this.set(this.cloth, 'right', swing * (grounded ? Math.sqrt(1 - cycle * cycle) : 0.6) * scale);
    this.set(this.cloth, 'torso', (p.mode === 'path' ? 3.4 : 0.3 + speed * 0.06) * scale);
    this.set(this.cloth, 'flap', relative, 0.1);

    // Dragging lasts as long as the simulation says so.
    this.dragLeft -= dt * scale;
    const sliding = this.dragLeft > 0;
    this.set(this.friction, 'speed', sliding ? this.drag : 0.05, 0.02);
    this.set(this.friction, 'load', sliding ? 1 : 0, sliding ? 0.008 : 0.05);

    this.breathe(p, speed, dt * scale);
  }

  private set(node: AudioWorkletNode, name: string, value: number, tau = 0.015): void {
    this.mixer.to(node.parameters.get(name)!, value, tau);
  }

  private startDrag(s: SurfaceClass, speed: number, seconds: number): void {
    this.drag = speed;
    this.dragLeft = seconds;
    for (const [k, v] of Object.entries(DRAG[s])) this.set(this.friction, k, v, 0.01);
  }

  /** Weight arriving through the skeleton: inaudible to anyone else, and most of what makes a step feel heavy. */
  private conduct(force: number): void {
    const { context } = this.mixer;
    const now = context.currentTime;
    const osc = new OscillatorNode(context, { frequency: 78 });
    const env = new GainNode(context, { gain: 0 });
    osc.frequency.setTargetAtTime(44, now, 0.028);
    env.gain.setValueAtTime(0, now);
    env.gain.linearRampToValueAtTime(dbToGain(-37 + 18 * Math.min(1.4, force)), now + 0.007);
    env.gain.setTargetAtTime(0, now + 0.012, 0.024);
    osc.connect(env).connect(this.mixer.inputs.body);
    osc.start(now);
    osc.stop(now + 0.2);
  }

  /** The object behind the surface answers according to its size, which is probed in the collision world. */
  private ring(world: AcousticWorld | null, at: V3, normal: V3, surface: SurfaceClass, db: number, pan: number): void {
    if (!world || !RESONANT.has(surface)) return;
    const [long, short] = extent(world, at, normal);
    const clip =
      surface === 'sheet_metal' ? (long > 1.1 ? 'ring.duct_large' : 'ring.duct_small')
      : short > 0.45 ? 'ring.grating'
      : long > 3 ? 'ring.pipe_long'
      : long > 1.5 ? 'ring.rail_large'
      : 'ring.rail_small';
    this.voices.play(clip, { db, pan, rate: lerp(1.12, 0.92, long / 4), cutoff: 9000 });
  }

  /** `amount` is the share of a life that was lost. */
  hurt(amount: number): void {
    this.utter('pain', clamp(0.15 + amount * 1.6), lerp(-13, -7, amount * 2));
    this.recoverAt = this.clock + 1.4;
  }

  /** One effort sound, if the last of its kind is long enough ago. It replaces the breath it is made of. */
  private utter(kind: Effort, hard: number, db: number): void {
    if (!this.body || this.clock - (this.uttered.get(kind) ?? -99) < REST[kind]) return;
    this.uttered.set(kind, this.clock);
    const count = COUNT[kind];
    const variation = Math.max(0, Math.min(count - 1, Math.round(clamp(hard) * (count - 1) + this.rng.range(-1.4, 1.4))));
    this.voices.play(`voice.${this.body === 'woman' ? 'f' : 'm'}.${kind}`, { db, send: 0.45, rate: this.rng.range(0.97, 1.03), variation, priority: 6 });
    const long = kind === 'recover' ? 1.9 : kind === 'strain' ? 0.9 : 0.32;
    this.breath.out = false;
    this.breath.next = this.breath.until = this.clock + long;
  }

  /** Breath follows exertion, locks to the stride when running, stops in flight and in balance, and resumes on landing. */
  private breathe(p: PlayerSnapshot, speed: number, dt: number): void {
    this.exertion += (p.exertion - this.exertion) * (1 - Math.exp(-dt / (p.exertion > this.exertion ? 1.5 : 9)));
    const e = clamp(this.exertion);
    const b = this.breath;
    const balancing = p.supportWidth < 0.35 && speed < 2.5;
    b.held = p.mode === 'air' || balancing ? b.held + dt : 0;
    const holding = b.held > 0 && b.held < 2.2;
    if (this.clock >= b.next && this.clock >= b.until && !holding) {
      const effort = Math.min(3, Math.round(e * 3.2));
      this.voices.play(`breath.${b.out ? 'out' : 'in'}.${effort}`, { db: lerp(-30, -8, e) - (b.out ? 0 : 2.5), send: 0.35, rate: this.rng.range(0.96, 1.05) * (this.body === 'man' ? 0.96 : 1.05), priority: 4 });
      // Lengths of the synthesised breaths at this effort; see body.breath in the pipeline.
      b.until = this.clock + 0.9 * (b.out ? lerp(1.63, 0.57, effort / 3) : lerp(1.26, 0.42, effort / 3));
      // Runners breathe in whole steps: wait for the next footfall, but not for long.
      b.armed = e > 0.35 && speed > 3 && p.mode === 'ground';
      b.next = b.until + (b.out ? lerp(1.1, 0.03, e) : lerp(0.12, 0.02, e)) + (b.armed ? 0.3 : 0);
      b.out = !b.out;
    }
    // Arms carry a body for about two seconds before the throat closes on it.
    this.hanging = p.mode === 'hang' || p.verb === 'climb-up' || p.verb === 'mantle' ? this.hanging + dt : 0;
    if (this.hanging > 2.2 - 1.6 * e || (p.verb === 'climb-up' && this.hanging > 0.25 && e > 0.35)) this.utter('strain', clamp(e * 0.7 + this.hanging * 0.06), -17);
    if (this.clock > this.recoverAt && p.mode !== 'air') {
      this.recoverAt = Infinity;
      this.utter('recover', e, -15);
    }
    // The heart is heard when effort meets stillness or height.
    this.beat -= (dt * (75 + 105 * e)) / 60;
    if (this.beat <= 0) {
      this.beat += 1;
      const nerve = clamp((p.altitude - 5) / 20) * (balancing || p.mode === 'hang' ? 1 : 0.25);
      const heard = clamp((e - 0.45) * 1.4) * lerp(1, 0.35, speed / 6) + 0.7 * nerve;
      if (heard > 0.12) this.voices.play('heart', { db: lerp(-30, -11, heard), send: 0, rate: lerp(0.95, 1.12, e), priority: 3 });
    }
  }
}

/** Size of the struck object along two tangents, metres, by stepping outwards until the surface ends. Longer first. */
function extent(world: AcousticWorld, at: V3, n: V3): [number, number] {
  const a = Math.abs(n.y) > 0.7 ? { x: 1, y: 0, z: 0 } : { x: -n.z, y: 0, z: n.x };
  const b = { x: n.y * a.z - n.z * a.y, y: n.z * a.x - n.x * a.z, z: n.x * a.y - n.y * a.x };
  const into = { x: -n.x, y: -n.y, z: -n.z };
  const reach = (t: V3): number => {
    let total = 0;
    for (const sign of [1, -1]) {
      let far = 0;
      for (const s of [0.1, 0.25, 0.5, 1, 1.8, 3]) {
        const o = { x: at.x + n.x * 0.1 + t.x * s * sign, y: at.y + n.y * 0.1 + t.y * s * sign, z: at.z + n.z * 0.1 + t.z * s * sign };
        if (!world.raycast(o, into, 0.2)) break;
        far = s;
      }
      total += far;
    }
    return total;
  };
  const p = reach(a);
  const q = reach(b);
  return p > q ? [p, q] : [q, p];
}
