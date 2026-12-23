import * as M from '../core/exact';
import { Rng } from '../core/rng';
import type { GameEvent } from '../sim/pursuit/contract';
import { dist, distH, lenH, type V3 } from '../sim/vec';
import type { Channel, Lang, Speaker } from '../ui/contract';
import type { Run } from './run';

// Data -------------------------------------------------------------------------------------------------------------

export interface Line {
  id: string;
  speaker: string;
  context: string;
  priority: number;
  cooldown: number;
  treatment: string;
  /** Null until the voices are built. */
  audio: string | null;
  duration: number;
  cues: [number, number][];
  text: Record<Lang, string[]>;
  /** Word timings, for the lips. */
  words?: readonly (readonly [string, number, number])[];
  once?: boolean;
  acts?: number[];
  needs?: string[];
}
type Step = { line: string } | { wait: number } | { event: string };
export interface Script {
  contexts: Record<string, { trigger: string; seq?: string; pair?: string; sets?: string }>;
  scenes: Record<string, Step[]>;
  lines: Line[];
}

/** A line on its way to the ears: the game plays it and can cut it. */
export interface Spoken {
  line: Line;
  speaker: Speaker;
  channel: Channel;
  /** Mouth or horn, for voices in the world. */
  at: V3 | null;
  /** The person speaking, whose mouth moves along. */
  unit: number | null;
}
export interface Stage {
  /** Returns how to cut the line short. */
  speak(s: Spoken): () => void;
  /** Events written into scenes: `clicks.runner`, `marksman.lases_helicopter`, `cut_to_black` ... */
  cue(name: string): void;
}

const WHO: Readonly<Record<string, Speaker>> = {
  handler: 'handler', pilot: 'pilot', controller: 'controller', net: 'dispatcher', w1: 'warden', w2: 'warden', w3: 'warden', i1: 'interceptor', i2: 'interceptor', mk: 'marksman', kp: 'kestrel',
};
/** Voices that reach the runner's ear through the one radio channel. Everybody else shares the air. */
const ON_CHANNEL = new Set(['link', 'air', 'intrude', 'net', 'cabin', 'guard']);
/** Chatter from the radio on a warden's shoulder is heard where the warden stands. */
const onChannel = (l: Line): boolean => ON_CHANNEL.has(l.treatment) && l.context !== 'doors_ambient';
/** Rules 1 and 2 of docs/story/script.md. */
const INTERRUPT = 20;
const PATIENCE = 2;
const SILENCE = 4;
/** From here a line is about staying alive: it ignores the silence and the budget. */
const LOUD = 80;
/** Seconds of speech the channel may carry in any minute: a fifth, and less for chatter below priority 60. */
const BUDGET = 12;
const CHATTER = 8;
/** Seconds of peace the channel keeps between two scenes. Close to the end there is no time for all of it. */
const REST = 20;
const REST_NEAR = 8;

interface Waiting {
  /** Set for lines the hunt asked for, so that `speech-void` can recall them. */
  id: number;
  line: Line;
  until: number;
  at: V3 | null;
  unit: number | null;
}

/** How often each line has been heard on this machine, so that runs differ. */
export interface Memory {
  heard: Record<string, number>;
}

/**
 * Who speaks when. Pools of lines wait for their trigger; a line plays only if everything it says is true, and only if
 * the channel is free or the line matters more than what is on it. See docs/story/script.md, Rules for the runtime.
 * It reads the run and never changes it. It is stepped with the simulation, so a replay talks the same way.
 */
export class Dialogue {
  private readonly pools = new Map<string, Line[]>();
  private readonly byId = new Map<string, Line>();
  private rng: Rng;
  private time = 0;
  private current: { line: Line; ends: number; stop: () => void } | null = null;
  /** Voices off the channel that may still be sounding. */
  private others: { ends: number; stop: () => void }[] = [];
  private quietUntil = 0;
  private lastSpoke = 0;
  private waiting: Waiting | null = null;
  private readonly rested = new Map<string, number>();
  private readonly used = new Set<string>();
  private readonly last = new Map<string, string>();
  private readonly flags = new Set<string>();
  private scene: { name: string; steps: Step[]; index: number; until: number; playing: Line | null } | null = null;
  private readonly after: string[] = [];
  private readonly watch = {
    street: 0, lost: 0, handlerIdle: 0, inside: false, pursued: false, checked: 0, place: { x: 0, y: 0, z: 0 } as V3, placeAt: 0,
    shotAt: -1e9, tail: [] as number[], speeds: [] as number[], waitingSaid: 0,
  };
  /** Seconds of speech on the channel, for the rule that it stays under a fifth of a run. */
  spoken = 0;
  /** What the channel carried lately, for the budget. */
  private air: { at: number; seconds: number }[] = [];
  private sceneOver = -1e9;

  constructor(private readonly script: Script, private readonly stage: Stage, private readonly memory: Memory, seed: number) {
    this.rng = new Rng(seed * 613 + 29);
    for (const l of script.lines) {
      this.byId.set(l.id, l);
      const pool = this.pools.get(l.context);
      if (pool) pool.push(l);
      else this.pools.set(l.context, [l]);
    }
  }

  get inScene(): string | null {
    return this.scene?.name ?? null;
  }
  raise(flag: string): void {
    this.flags.add(flag);
  }

  // Playing ------------------------------------------------------------------------------------------------------------

  /** Plays a scene of the script from the start, or from one line of it. */
  play(name: string, from?: string): void {
    const steps = this.script.scenes[name];
    if (!steps) throw new Error(`No scene "${name}" in the script`);
    this.clear();
    const index = from ? steps.findIndex((s) => 'line' in s && s.line === from) : 0;
    this.scene = { name, steps, index: Math.max(0, index), until: this.time, playing: null };
  }

  /** Cuts every voice, in the world too, and forgets what was to come. For a restart or a skipped scene. */
  stop(): void {
    this.clear();
    for (const o of this.others) if (this.time < o.ends) o.stop();
    this.others = [];
  }
  /** Frees the channel. People and loudspeakers in the world finish their sentence. */
  private clear(): void {
    this.current?.stop();
    this.current = null;
    this.scene = null;
    this.waiting = null;
    this.after.length = 0;
  }

  /** One line by its id, at once. For the cinema. */
  say(id: string): number {
    const line = this.byId.get(id);
    if (!line) throw new Error(`No line "${id}" in the script`);
    this.start(line, null, null);
    return line.duration;
  }

  private start(line: Line, at: V3 | null, unit: number | null): void {
    const radio = onChannel(line);
    const channel: Channel = radio ? 'radio' : line.treatment === 'pa' || line.treatment === 'tannoy' ? 'loudspeaker' : 'near';
    if (radio) {
      this.current?.stop();
      this.current = null;
    }
    const stop = this.stage.speak({ line, speaker: channel === 'loudspeaker' ? 'loudspeaker' : (WHO[line.speaker] ?? 'dispatcher'), channel, at, unit });
    if (radio) {
      this.current = { line, ends: this.time + line.duration, stop };
      this.spoken += line.duration;
      this.air.push({ at: this.time, seconds: line.duration });
    } else this.others = [...this.others.filter((o) => this.time < o.ends), { ends: this.time + line.duration, stop }];
    this.used.add(line.id);
    this.last.set(line.context, line.id);
    this.rested.set(line.context, this.time);
    this.lastSpoke = this.time + line.duration;
    if (line.speaker === 'handler') this.watch.handlerIdle = 0;
    this.memory.heard[line.id] = (this.memory.heard[line.id] ?? 0) + 1;
    const sets = this.script.contexts[line.context]?.sets;
    if (sets && !this.scene) this.flags.add(sets);
  }

  /** Asks for a line of a pool. `allowed` narrows it to variants the caller knows to be true. */
  private ask(context: string, run: Run, options: { allowed?: readonly string[]; at?: V3 | null; unit?: number | null; id?: number } = {}): boolean {
    const { allowed, at = null, unit = null, id = 0 } = options;
    const pool = this.pools.get(context);
    if (!pool || this.scene) return false;
    const said = this.rested.get(context);
    const first = pool[0]!;
    if (said !== undefined && (first.once || this.time - said < first.cooldown)) return false;
    const act = run.hunt.act;
    const paired = this.script.contexts[context]?.pair !== undefined;
    const named = (l: Line): boolean => allowed !== undefined && allowed.includes(paired ? l.id.slice(context.length + 1).replace(/1$/, '') : l.id.slice(context.length + 1));
    const list = pool.filter((l) => (!allowed || allowed.includes('any') || named(l)) && (!l.acts || l.acts.includes(act))
      && !(l.speaker === 'handler' && this.flags.has('handler_off')) && (l.needs ?? []).every((n) => (n.includes(':') && named(l)) || this.holds(n, run, unit)));
    if (list.length === 0) return false;
    // Never the last one again; among the rest, those heard least on this machine.
    const fresh = list.length > 1 ? list.filter((l) => l.id !== this.last.get(context)) : list;
    const least = Math.min(...fresh.map((l) => (this.used.has(l.id) ? 1000 : 0) + (this.memory.heard[l.id] ?? 0)));
    const line = this.rng.pick(fresh.filter((l) => (this.used.has(l.id) ? 1000 : 0) + (this.memory.heard[l.id] ?? 0) === least));
    if (!onChannel(line)) {
      this.start(line, at, unit);
      if (this.script.contexts[context]?.pair) this.answer = { id: line.id.replace(/1$/, '2'), due: this.time + line.duration + 0.5, at };
      return true;
    }
    const busy = this.current !== null;
    const loud = line.priority >= LOUD;
    this.air = this.air.filter((a) => this.time - a.at < 60);
    const lately = this.air.reduce((sum, a) => sum + a.seconds, line.duration);
    if (!loud && lately > (line.priority < 60 ? CHATTER : BUDGET)) return false;
    if ((!busy && (this.time >= this.quietUntil || loud)) || (busy && line.priority >= this.current!.line.priority + INTERRUPT)) {
      this.start(line, at, unit);
      return true;
    }
    if (!this.waiting || this.waiting.line.priority < line.priority) this.waiting = { id, line, until: this.time + PATIENCE, at, unit };
    return false;
  }

  // Truth --------------------------------------------------------------------------------------------------------------

  /** The `needs` keys of docs/story/voice.md. What cannot be evaluated is false. */
  private holds(need: string, run: Run, unit: number | null): boolean {
    const { hunt } = run;
    const p = hunt.player.position;
    const t = hunt.helicopter;
    const off = this.flags.has('handler_off');
    const speaker = unit === null ? undefined : hunt.units.find((u) => u.id === unit);
    switch (need) {
      case 'handler_on': return !off;
      case 'handler_off': return off;
      case 'on_channel': return this.flags.has('on_channel');
      case 'unseen': return !hunt.units.some((u) => u.sees) && !hunt.kestrels.some((k) => k.sees);
      case 'net_lag>40m': return hunt.net.track !== null && dist(hunt.net.track.at, p) > 40;
      case 'under_fire': return this.time - this.watch.shotAt < 6;
      case 'act>1': return hunt.act > 1;
      // These lines name the time, so they are only said while it is true.
      case 'time<240': return hunt.act === 3 && t.remaining < 240 && t.remaining > 200;
      case 'time<120': return hunt.act === 3 && t.remaining < 120 && t.remaining > 90;
      case 'time_known': return hunt.act < 3;
      case 'visible': return hunt.world.clear(run.helicopter.position, p);
      case 'dist<6': return speaker !== undefined && dist(speaker.com, p) < 6;
      case 'fall>6': return this.fallen > 6;
      case 'north_of_viaduct': return p.z < -340;
      case 'halfway_east': return hunt.act < 3 && distH(p, hunt.goal.position) < hunt.legLength * 0.5;
      default: return false;
    }
  }
  private fallen = 0;
  /** The second half of an overheard exchange. */
  private answer: { id: string; due: number; at: V3 | null } | null = null;

  // Reasons to speak -----------------------------------------------------------------------------------------------------

  event(e: GameEvent, run: Run): void {
    const { watch } = this;
    switch (e.type) {
      case 'speech':
        this.ask(e.pool, run, { allowed: e.pool === 'to_units' ? e.lines.map((l) => TO_UNITS[l] ?? l) : e.lines, at: e.at, unit: e.unit, id: e.id });
        break;
      case 'speech-void':
        if (this.waiting?.id === e.id) this.waiting = null;
        break;
      case 'landing':
        if (e.result === 'fatal') break;
        this.fallen = e.drop;
        if (e.drop >= 5) this.ask('hard_landing', run);
        else if (this.leapt && distH(this.leapt.from, e.point) >= 3 && this.leapt.deep) this.ask('first_jump', run);
        this.leapt = null;
        break;
      case 'takeoff':
        this.leapt = { from: e.point, deep: run.hunt.world.clear({ ...e.point, y: e.point.y + 0.5 }, { x: e.point.x + e.velocity.x * 0.28, y: e.point.y - 2.5, z: e.point.z + e.velocity.z * 0.28 }) };
        break;
      case 'shot':
        if (e.by !== 'runner') watch.shotAt = this.time;
        break;
      case 'story':
        if (e.beat === 'turn') this.play('turn');
        if (e.beat === 'mole') this.ask('last_word', run);
        break;
      case 'outcome':
        if (e.outcome === 'caught' || e.outcome === 'shot') this.finish('caught', run);
        else if (e.outcome === 'fell') this.finish('fell', run);
        else if (e.outcome === 'too_late') this.finish('too_late', run);
        break;
      default:
    }
  }
  private leapt: { from: V3; deep: boolean } | null = null;

  /** The last line of a failed run. Everything else has become unimportant. */
  private finish(pool: string, run: Run): void {
    this.clear();
    this.ask(pool, run);
  }

  /** Once per tick. */
  step(dt: number, run: Run): void {
    this.time += dt;
    this.advance();
    if (this.current && this.time >= this.current.ends) {
      if (this.current.line.priority < LOUD) this.quietUntil = this.time + SILENCE;
      const { line } = this.current;
      this.current = null;
      if (line.context === 'on_channel') {
        this.flags.add('on_channel');
        this.after.push('he_found_us');
      }
    }
    const next = !this.current && !this.scene ? this.after.shift() : undefined;
    if (next) this.ask(next, run);
    if (this.waiting) {
      const w = this.waiting;
      if (this.time > w.until) this.waiting = null;
      else if (!this.current && this.time >= this.quietUntil) {
        this.waiting = null;
        this.start(w.line, w.at, w.unit);
      }
    }
    if (this.answer && this.time >= this.answer.due) {
      const line = this.byId.get(this.answer.id);
      if (line) this.start(line, this.answer.at, null);
      this.answer = null;
    }
    if (run.outcome) return;
    if (this.time - this.watch.checked >= 0.5) {
      this.look(run, this.time - this.watch.checked);
      this.watch.checked = this.time;
    }
  }

  private advance(): void {
    const s = this.scene;
    while (s && this.scene === s && this.time >= s.until) {
      if (s.playing) s.playing = null;
      const step = s.steps[s.index++];
      if (!step) {
        const sets = this.script.contexts[s.name]?.sets;
        if (sets) this.flags.add(sets);
        this.scene = null;
        this.sceneOver = this.time;
        this.quietUntil = this.time + SILENCE;
        return;
      }
      if ('wait' in step) s.until += step.wait;
      else if ('event' in step) this.stage.cue(step.event);
      else {
        const line = this.byId.get(step.line)!;
        s.playing = line;
        this.start(line, null, null);
        s.until = this.time + line.duration;
      }
    }
  }

  /** Twice a second: situations that last. Order is importance. */
  private look(run: Run, dt: number): void {
    const { watch: w } = this;
    const { hunt } = run;
    const p = hunt.player;
    const at = p.position;
    const speed = lenH(p.velocity);
    const alarm = hunt.net.alarm;
    const seen = hunt.units.some((u) => u.sees) || hunt.kestrels.some((k) => k.sees);
    const contact = alarm === 'contact';
    w.pursued ||= contact;
    w.street = p.mode === 'ground' && at.y - 0.98 < hunt.streetY(at) + 1.2 ? w.street + dt : 0;
    w.lost = w.pursued && (alarm === 'search' || alarm === 'widen') ? w.lost + dt : 0;
    w.handlerIdle += dt;
    w.speeds.push(speed);
    if (w.speeds.length > 40) w.speeds.shift();
    const toGoal = distH(at, hunt.goal.position);
    const idle = this.time - this.lastSpoke;
    const channel = this.flags.has('on_channel');
    const t = hunt.seconds;

    if (hunt.runnerHealth.value < 0.3) this.ask('low_health', run);
    if (hunt.helicopter.state === 'waiting') {
      const due = [90, 75, 60, 30, 10].findIndex((s, i) => i >= w.waitingSaid && hunt.helicopter.remaining <= s && hunt.helicopter.remaining > s - 6);
      if (due >= 0) {
        w.waitingSaid = due + 1;
        this.rested.delete('waiting');
        this.ask('waiting', run, { allowed: ['abcde'[due]!] });
      }
      if (dist(at, run.helicopter.position) < 12) this.ask('last_step', run, { at: { ...run.helicopter.position, y: run.helicopter.position.y + 1.6 } });
    }
    // Her last scene waits for a quiet moment after the turn. Near the tower it can wait no longer, or it would be missed.
    const near = toGoal < 150;
    if (!this.scene && hunt.act === 3 && !this.flags.has('handler_off') && toGoal < 350 && toGoal > 40 && !this.current && this.time - this.sceneOver > (near ? REST_NEAR : REST) && (near || (!seen && this.time - w.shotAt > 6))) {
      this.play('silence');
      return;
    }
    if ((this.holds('time<240', run, null) || this.holds('time<120', run, null)) && toGoal > 150) this.ask(this.flags.has('handler_off') ? 'fuel' : 'time_low', run);
    if (this.flags.has('handler_off') && toGoal < 260) this.ask('final_run', run);
    if (alarm === 'search' || alarm === 'widen') if (w.lost > 8) this.ask('pa_runner', run, { at: this.horn(at) });
    if (w.street > 4) this.ask('street', run);
    if (t - w.placeAt > 35) {
      if (!contact && w.placeAt > 0 && distH(w.place, at) < 12) this.ask('stuck', run);
      w.place = { ...at };
      w.placeAt = t;
    }
    // A mean over 20 s that belongs to the best this runner has done today.
    if (w.speeds.length === 40) {
      const mean = w.speeds.reduce((a, b) => a + b, 0) / 40;
      w.tail.push(mean);
      const top = w.tail.toSorted((a, b) => a - b)[Math.floor(w.tail.length * 0.8)]!;
      if (w.tail.length > 80 && mean > Math.max(4.5, top)) this.ask('fast', run);
    }
    const inside = !hunt.world.clear(at, { ...at, y: at.y + 9 });
    if (inside && !w.inside && this.indoors > 1.5) {
      w.inside = true;
      this.ask('inside', run);
    } else if (!inside) w.inside = false;
    this.indoors = inside ? this.indoors + dt : 0;
    if (at.y - hunt.streetY(at) > 40 && speed < 2) this.ask('height', run);

    // Quiet beats: nobody aware, nothing said for a while. The story is told here, one piece at a time and in order.
    const calm = !seen && !contact && idle > 20 && !this.current;
    if (calm && t > 25) {
      const told = ['story_window', 'story_coat', 'story_name'].find((s) => !this.rested.has(s));
      if (told && (hunt.act < 3) && this.ask(told, run)) return;
      if (hunt.act === 2 && !this.rested.has('story_favour') && this.ask('story_favour', run)) return;
      if (channel && this.ask('talk', run)) return;
    }
    if (!channel && t > 150 && t < 320 && hunt.act < 3 && idle > 8 && !seen) this.ask('on_channel', run);
    if (idle > 40 && !contact) this.ask(hunt.act === 3 ? 'heading_south' : 'heading_east', run);
    if (hunt.act < 3 && w.handlerIdle > 30 && idle > 12 && t > 40) this.ask('inbound', run);
    if (hunt.act === 3 && w.handlerIdle > 25 && idle > 12 && hunt.helicopter.state === 'holding') this.ask('holding', run);
    if (idle > 12 && t > 15) this.ask('pa_city', run, { at: this.horn(at) });
  }
  private indoors = 0;

  /** Loudspeakers hang in the streets. This one is some way off and low, never beside the runner. */
  private horn(p: V3): V3 {
    const a = this.rng.range(0, 2 * Math.PI);
    return { x: p.x + 70 * M.cos(a), y: Math.max(8, p.y - 10), z: p.z + 70 * M.sin(a) };
  }

  /** What is on the channel, for tests and overlays. */
  state(): { line: string | null; scene: string | null; flags: string[]; share: number } {
    return { line: this.current?.line.id ?? null, scene: this.scene?.name ?? null, flags: [...this.flags], share: this.spoken / Math.max(1, this.time) };
  }
}

/** The director names the equipment, the script names the line. */
const TO_UNITS: Readonly<Record<string, string>> = { interceptors: 'a', marksman: 'b', foam: 'c', kestrel: 'd' };
