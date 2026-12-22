import type { GameEvent } from '../../src/sim/pursuit/contract';
import type { Hunt } from '../../src/sim/pursuit/hunt';
import type { Unit } from '../../src/sim/pursuit/unit';
import { dist, distH, dot, lenH, norm, sub, v3 } from '../../src/sim/vec';

/**
 * What the hunt is like from the runner's eyes: who can be seen and heard, how near they come, how often hands almost
 * close, when it is quiet, and whether danger announces itself. Watches a run from outside and changes nothing.
 */

const DT = 0.1;
/** Cosine of half the width of the picture. */
const FRAME = 0.62;
/** Metres at which running steps can be told from the city, and at which a person's voice carries. */
const STEPS = 18;
const VOICE = 45;

interface Seen {
  /** Seconds in the picture and within earshot since the last time this one was far away. */
  shown: number;
  heard: number;
  since: number;
  dangerous: boolean;
}

export interface PresenceReport {
  /** Shares of the run. `view` within 60 m, `read` within 35 (at least 37 of 1080 lines tall: one can tell what they do), `near` within 15, `face` within 7, `far` within 150, `sky` against the sky. */
  view: number;
  read: number;
  near: number;
  face: number;
  far: number;
  sky: number;
  /** Somebody running in the picture, 5 to 45 m away, and running the way the runner runs. */
  runs: number;
  beside: number;
  /** In the picture or within earshot. */
  felt: number;
  /** Why nobody was in the picture within 60 m: nobody there, there but behind walls, in the open but behind the back. */
  nobody: number;
  hidden: number;
  behind: number;
  /** Somebody came within three metres or laid hands on the runner, and the runner got away. */
  escapes: number;
  grabs: number;
  perMinute: number;
  /** Stretches of at least eight seconds in which nothing threatens, seconds each. */
  quiet: number[];
  /** Share of dangers (within 5 m, a hand, a round) that were seen or heard at least 0.8 s before. */
  warned: number;
  dangers: number;
  unwarned: string[];
  /** First time anybody was in the picture and first time within 15 m, seconds. */
  first: number;
  firstNear: number;
  /** Seconds of the director's rests by what kept them from being quiet. */
  rests: Record<string, number>;
  /** Nearest pursuer, once per second, metres; −1 for nobody within 99. */
  line: number[];
}

export class Presence {
  private t = 0;
  private readonly sum = { view: 0, read: 0, near: 0, face: 0, far: 0, sky: 0, runs: 0, beside: 0, felt: 0, nobody: 0, hidden: 0, behind: 0 };
  private readonly known = new Map<number, Seen>();
  private inside = false;
  private away = 0;
  private escapes = 0;
  private grabs = 0;
  private calm = 0;
  private started = false;
  private readonly quiet: number[] = [];
  private dangers = 0;
  private warned = 0;
  private readonly unwarned: string[] = [];
  private first = -1;
  private firstNear = -1;
  private readonly line: number[] = [];
  private shot = false;
  private readonly rests: Record<string, number> = {};
  private touched = false;

  events(h: Hunt, events: readonly GameEvent[]): void {
    for (const e of events) {
      if (e.type === 'speech' && e.unit !== null && e.at && dist(e.at, h.player.position) < VOICE) this.one(e.unit).heard += 1;
      else if (e.type === 'shot' && e.by !== 'runner') {
        this.shot = true;
        this.danger(h, e.by, 'round');
      } else if (e.type === 'hold' && e.phase === 'start' && e.kind === 'grab') {
        this.grabs++;
        this.touched = true;
        this.danger(h, e.by, 'hands');
      } else if (e.type === 'strike' && e.on === 'runner' && e.by !== 'runner') {
        this.touched = true;
        this.danger(h, e.by, e.kind);
      }
    }
  }

  private one(id: number): Seen {
    let s = this.known.get(id);
    if (!s) this.known.set(id, (s = { shown: 0, heard: 0, since: 0, dangerous: false }));
    return s;
  }

  private danger(h: Hunt, id: number, what: string): void {
    const s = this.one(id);
    if (s.dangerous) return;
    s.dangerous = true;
    this.dangers++;
    if (s.since >= 0.8) this.warned++;
    else this.unwarned.push(`${what} by ${id} at ${h.seconds.toFixed(1)}`);
  }

  /** Call once per tick, after the hunt. `yaw` is where the runner looks. */
  step(h: Hunt, yaw: number): void {
    if (h.tick % 12 !== 0) return;
    this.t += DT;
    const eye = h.player.eye;
    const f = v3(-Math.sin(yaw), 0, -Math.cos(yaw));
    const v = h.player.velocity;
    const flag = { view: false, read: false, near: false, face: false, far: false, sky: false, runs: false, beside: false, felt: false };
    let some = false;
    let open = false;
    let near_ = false;
    let nearest = 99;
    let threat = 99;
    for (const u of h.units) {
      if (!u.present || u.out) continue;
      const s = this.one(u.id);
      const to = sub(u.com, eye);
      const d = Math.hypot(to.x, to.y, to.z);
      if (u.able) nearest = Math.min(nearest, d);
      if (d > 45) Object.assign(s, { shown: 0, heard: 0, since: 0, dangerous: false });
      if (d > 150) continue;
      const clear = h.world.clear(eye, { ...u.com, y: u.com.y + 0.5 }) || h.world.clear(eye, u.com);
      const ahead = (to.x * f.x + to.z * f.z) / Math.max(0.1, Math.hypot(to.x, to.z)) > FRAME;
      const shown = clear && ahead;
      const steps = d < STEPS && lenH(u.velocity) > 2;
      if (d < 60) some = true;
      if (d < 60 && clear) open = true;
      if (shown) {
        s.shown += DT;
        flag.far = true;
        if (d < 60) flag.view = true;
        if (d < 35) flag.read = true;
        if (d < 15) flag.near = true;
        if (d < 7) flag.face = true;
        if (this.against(h, eye, u)) flag.sky = true;
        const w = u.velocity;
        if (d > 5 && d < 45 && lenH(w) > 3) {
          flag.runs = true;
          if (lenH(v) > 3 && dot(norm(v3(v.x, 0, v.z)), norm(v3(w.x, 0, w.z))) > 0.6) flag.beside = true;
        }
      }
      if (steps) {
        s.heard += DT;
        near_ = true;
      }
      if (s.shown > 0.2 || s.heard > 0.3) s.since += DT;
      if (shown && d < 60 || steps) flag.felt = true;
      if (u.able && u.intent !== 'post' && u.intent !== 'back') threat = Math.min(threat, d);
      if (d < 5 && u.able && u.intent !== 'post') this.danger(h, u.id, 'near');
    }
    for (const k of Object.keys(flag) as (keyof typeof flag)[]) if (flag[k]) this.sum[k] += DT;
    if (!flag.view) this.sum[!some ? 'nobody' : !open ? 'hidden' : 'behind'] += DT;
    if (flag.view && this.first < 0) this.first = this.t;
    if (flag.near && this.firstNear < 0) this.firstNear = this.t;
    if (h.tick % 120 === 0) this.line.push(nearest >= 99 ? -1 : Math.round(nearest));

    // Almost caught: somebody was at arm's length, and then is not.
    if (threat < 3 || h.holds.some((x) => x.kind === 'grab') || this.touched) {
      this.inside = true;
      this.away = 0;
    } else if (this.inside) {
      this.away = threat > 7 ? this.away + DT : 0;
      if (this.away > 0.8) {
        this.inside = false;
        this.escapes++;
      }
    }
    this.touched = false;

    const watched = h.units.some((u) => u.laser !== null) || h.kestrels.some((k) => k.sees);
    if (h.units.some((u) => u.sees)) this.started = true;
    // What a runner can tell: nobody to read in the picture, no steps, no rounds, no laser, no drone overhead.
    const peace = !watched && !flag.read && !near_ && threat > 6 && !this.shot;
    if (h.director.phase === 'rest' && this.started) {
      const why = peace ? 'calm' : this.shot ? 'shot' : flag.read ? 'picture' : near_ ? 'steps' : watched ? 'eyes' : 'near';
      this.rests[why] = (this.rests[why] ?? 0) + DT;
    }
    this.shot = false;
    if (peace && this.started) this.calm += DT;
    else this.rest();
  }

  private rest(): void {
    if (this.calm >= 8) this.quiet.push(Math.round(this.calm));
    this.calm = 0;
  }

  /** Nothing but sky behind head and shoulders. */
  private against(h: Hunt, eye: { x: number; y: number; z: number }, u: Unit): boolean {
    const head = { ...u.com, y: u.com.y + 0.6 };
    const dir = norm(sub(head, eye));
    return distH(eye, head) > 4 && h.world.raycast({ x: head.x + dir.x * 0.6, y: head.y + dir.y * 0.6, z: head.z + dir.z * 0.6 }, dir, 250) === null;
  }

  report(): PresenceReport {
    this.rest();
    const t = Math.max(1, this.t);
    const share = Object.fromEntries(Object.entries(this.sum).map(([k, x]) => [k, x / t])) as Record<keyof typeof this.sum, number>;
    return { ...share, escapes: this.escapes, grabs: this.grabs, perMinute: (this.escapes * 60) / t, quiet: this.quiet, warned: this.dangers ? this.warned / this.dangers : 1, dangers: this.dangers, unwarned: this.unwarned, first: this.first, firstNear: this.firstNear, rests: this.rests, line: this.line };
  }
}
