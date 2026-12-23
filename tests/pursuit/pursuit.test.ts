import { describe, expect, it } from 'vitest';
import { Rng } from '../../src/core/rng';
import { shoot, silhouette } from '../../src/sim/combat/ballistics';
import { RagdollBody } from '../../src/sim/combat/ragdoll';
import { CollisionWorld } from '../../src/sim/collision';
import { NO_INPUT } from '../../src/sim/contract';
import { GymBuilder, MAT } from '../../src/sim/gym';
import { INTERCEPTOR, WARDEN } from '../../src/sim/nav/links';
import { type GameEvent, NO_ACTION } from '../../src/sim/pursuit/contract';
import type { Hunt } from '../../src/sim/pursuit/hunt';
import { hearing, noticing, EYES, type Subject } from '../../src/sim/pursuit/senses';
import { Speech } from '../../src/sim/pursuit/speech';
import type { Unit } from '../../src/sim/pursuit/unit';
import { dist, v3, yawDir, type V3 } from '../../src/sim/vec';
import { cellAt, smallHunt } from './small';

const EAST = -Math.PI / 2;
const WEST = Math.PI / 2;

function run(h: Hunt, seconds: number, input: Partial<typeof NO_INPUT> = {}, each?: (e: GameEvent[]) => void): GameEvent[] {
  const all: GameEvent[] = [];
  for (let i = 0; i < seconds * 120; i++) {
    h.step({ ...NO_INPUT, ...input });
    const e = h.drain();
    each?.(e);
    all.push(...e);
  }
  return all;
}
const of = <T extends GameEvent['type']>(events: GameEvent[], type: T): Extract<GameEvent, { type: T }>[] => events.filter((e): e is Extract<GameEvent, { type: T }> => e.type === type);
function join(h: Hunt, kind: 'warden' | 'interceptor', at: V3, yaw: number): Unit {
  const u = h.join(kind, cellAt(h, at), 'post', 0);
  u.driver.face(yaw);
  // Already looking that way and half suspicious; nobody notices much with his back turned.
  u.gaze = yawDir(yaw);
  u.alert = 0.9;
  return u;
}

describe('ways', () => {
  const h = smallHunt(v3(3, 9, 4));
  const west = cellAt(h, v3(4, 9, 9));
  const east = cellAt(h, v3(48, 9, 9));

  it('lets a trained runner jump the lane and sends a warden round by the stairs', () => {
    const kinds = (m: typeof INTERCEPTOR | typeof WARDEN): string[] => (h.map.route(west, east, m) ?? []).filter((x) => x.link >= 0).map((x) => h.map.links[x.link]!.kind);
    expect(kinds(INTERCEPTOR)).toContain('jump');
    expect(kinds(WARDEN)).not.toContain('jump');
    expect(h.map.route(west, cellAt(h, v3(20, 0, 22)), WARDEN)?.some((x) => x.link >= 0 && h.map.links[x.link]!.kind === 'stair')).toBe(true);
  });

  it('closes cells for things that appear and opens them again', () => {
    const { grid } = h.map;
    const a = cellAt(h, v3(14, 9, 6));
    const b = cellAt(h, v3(14, 9, 12));
    expect(grid.straight(a, b)).toBe(true);
    const shut = grid.close(v3(10, 9, 9), v3(18, 9, 9), 0.4);
    expect(grid.straight(a, b)).toBe(false);
    grid.open(shut);
    expect(grid.straight(a, b)).toBe(true);
  });
});

describe('knowledge', () => {
  it('is never better than eyes and ears: a runner who is out of sight can be anywhere', () => {
    // The same evening twice. The runner breaks sight behind the wall; then one stands still and the other is gone.
    const positions = [false, true].map((vanish) => {
      const h = smallHunt(v3(34, 9, 9), WEST, 5);
      const a = join(h, 'interceptor', v3(16, 9, 9), EAST);
      const b = join(h, 'warden', v3(12, 9, 5), EAST);
      run(h, 1.5);
      expect(a.sees).toBe(true);
      h.player.position.x = 41;
      run(h, 0.3);
      expect(a.sees || b.sees).toBe(false);
      if (vanish) Object.assign(h.player.position, { x: 45, y: 0.98, z: -5 });
      const trail: number[] = [];
      run(h, 1.2, {}, () => trail.push(a.com.x, a.com.z, b.com.x, b.com.z));
      expect(a.sees || b.sees).toBe(false);
      return trail;
    });
    expect(positions[1]).toEqual(positions[0]);
  });

  it('comes slowly from the corner of the eye, not at all from behind, and hardly against the sun', () => {
    const s: Subject = { com: v3(0, 10, -20), velocity: v3(3, 0, 0), stature: 1, lit: true };
    const at = (gaze: V3): number => noticing(EYES.person, v3(0, 10, 0), gaze, s, 1);
    expect(at(v3(0, 0, -1))).toBeGreaterThan(4 * at(v3(-0.97, 0, -0.24)));
    expect(at(v3(0, 0, 1))).toBe(0);
  });

  it('loses half of a sound behind a wall', () => {
    const g = new GymBuilder();
    g.block(-5, 5, 0, 4, -5.2, -5, MAT.brick);
    const world = new CollisionWorld();
    world.addChunk('w', g.build().mesh);
    const noise = { at: v3(0, 1, -10), range: 16, tick: 0, plain: false };
    expect(hearing(world, v3(0, 1, 0), noise)).toBeNull();
    expect(hearing(world, v3(12, 1, -10), noise)?.level).toBeGreaterThan(0.2);
  });
});

describe('fire', () => {
  it('is called out about a second before, and starts wide', () => {
    const h = smallHunt(v3(30, 9, 9), WEST, 3);
    join(h, 'warden', v3(15, 9, 9), EAST);
    const hurtAfter: number[] = [];
    let shots = 0;
    const events = run(h, 12, {}, (es) => {
      for (const e of es) {
        if (e.type === 'shot') shots++;
        if (e.type === 'hurt' && e.cause === 'round') hurtAfter.push(shots);
      }
    });
    const call = of(events, 'speech').find((e) => e.pool === 'fire_warning');
    const first = of(events, 'shot')[0];
    expect(call && first).toBeTruthy();
    const delay = (first!.tick - call!.tick) / 120;
    expect(delay).toBeGreaterThanOrEqual(0.79);
    expect(delay).toBeLessThan(2);
    expect(Math.min(...hurtAfter, Infinity)).toBeGreaterThan(h.rules.warnings);
  });

  it('goes through glass, stops in concrete and glances off steel', () => {
    const wall = (surface: number, thickness: number): CollisionWorld => {
      const g = new GymBuilder();
      g.block(-20, 20, -20, 20, -5 - thickness, -5, surface);
      const w = new CollisionWorld();
      w.addChunk('w', g.build().mesh);
      return w;
    };
    const straight = (w: CollisionWorld): string[] => shoot(w, [], v3(0, 0, 0), v3(0, 0, -1), new Rng(1)).marks.map((m) => m.kind);
    expect(straight(wall(MAT.glass, 0.02))).toContain('exit');
    expect(straight(wall(MAT.concrete, 0.2))).toEqual(['stop']);
    const graze = shoot(wall(MAT.steel, 0.2), [], v3(-15, 0, 0), v3(0.97, 0, -0.24), new Rng(1));
    expect(graze.marks[0]?.kind).toBe('ricochet');
    expect(graze.path.length).toBeGreaterThan(2);
  });

  it('knows a leg from a chest', () => {
    const target = { id: 7, capsules: silhouette(v3(0, 1, -10), 0, 1, false) };
    const part = (y: number): string | undefined => shoot(new CollisionWorld(), [target], v3(0.12, y, 0), v3(0, 0, -1), new Rng(1)).strikes[0]?.part;
    expect(part(0.4)).toBe('rightLeg');
    expect(part(1.35)).toBe('chest');
    expect(part(1.7)).not.toBe('chest');
  });
});

describe('the gun in the runner\'s hand', () => {
  const still = { ...NO_INPUT, yaw: WEST };

  it('kicks, runs dry, wounds, and makes people take cover', () => {
    const h = smallHunt(v3(20, 9, 9), WEST, 6);
    const near = join(h, 'warden', v3(13, 9, 9), EAST);
    const far = join(h, 'warden', v3(5, 9, 6), EAST);
    h.takeGun(3);
    const events: GameEvent[] = [];
    let highest = 0;
    for (let i = 0; i < 360; i++) {
      const to = near.com;
      const from = h.player.eye;
      const yaw = Math.atan2(-(to.x - from.x), -(to.z - from.z));
      const pitch = Math.atan2(to.y + 0.2 - from.y, Math.hypot(to.x - from.x, to.z - from.z));
      const off = h.gun.aimOffset;
      highest = Math.max(highest, off.pitch);
      // Somebody who aims takes the sway out as well as a hand can.
      h.step({ ...still, yaw: yaw - off.yaw, pitch: pitch - off.pitch }, { attack: i > 60 && i % 40 < 4 });
      events.push(...h.drain());
    }
    const mine = of(events, 'shot').filter((e) => e.by === 'runner');
    expect(mine).toHaveLength(3);
    expect(h.gun.held).toBe(false);
    expect(highest).toBeGreaterThan(0.015);
    expect(of(events, 'wounded').some((e) => e.unit === near.id)).toBe(true);
    expect(near.state === 'limp' || near.out || near.weapon === 'none').toBe(true);
    expect(of(events, 'notice').some((e) => e.unit === far.id) || far.sees || far.own !== null).toBe(true);
  });

  it('is dropped by whoever goes down under two blows, and taken by running over it', () => {
    const h = smallHunt(v3(14.9, 9, 5), WEST, 8);
    const u = join(h, 'warden', v3(13.6, 9, 5), EAST);
    const events: GameEvent[] = [];
    const hit = (seconds: number, walk = 0): void => {
      for (let i = 0; i < seconds * 120; i++) {
        h.step({ ...still, moveY: walk }, { attack: walk === 0 && i < 4 });
        events.push(...h.drain());
      }
    };
    hit(0.5);
    expect(u.state).toBe('up');
    hit(0.5);
    expect(of(events, 'strike').filter((e) => e.by === 'runner').map((e) => e.kind)).toEqual(['punch', 'punch']);
    expect(u.out && u.weapon === 'none').toBe(true);
    hit(2.5, 1);
    expect(h.gun.held && h.gun.rounds > 0).toBe(true);
  });

  it('comes up before it goes off, and everybody hears it', () => {
    const h = smallHunt(v3(18, 9, 9), WEST, 6);
    join(h, 'warden', v3(13, 9, 9), EAST);
    h.takeGun(2);
    const shots: number[] = [];
    for (let i = 0; i < 120; i++) {
      h.step(still, { attack: i < 6 });
      if (of(h.drain(), 'shot').some((e) => e.by === 'runner')) shots.push(i);
    }
    expect(shots).toHaveLength(1);
    expect(shots[0]).toBeGreaterThan(5);
    // Loud: the whole quarter knows, whoever has seen something or not.
    run(h, 3, { yaw: WEST });
    expect(h.net.alarm).not.toBe('quiet');
  });
});

describe('a fall', () => {
  it('costs health and a few steps, and only the third one ends the run', () => {
    const h = smallHunt(v3(18, 9, 9), WEST, 6);
    run(h, 0.5, {});
    const stood = { ...h.player.position };
    for (const left of [0.66, 0.32]) {
      h.player.shove(v3(0, -20, 0));
      h.step({ ...NO_INPUT, yaw: WEST });
      expect(of(h.drain(), 'setback')).toHaveLength(1);
      expect(Math.hypot(h.player.position.x - stood.x, h.player.position.z - stood.z)).toBeLessThan(1);
      expect(h.runnerHealth.value).toBeCloseTo(left, 1);
      expect(h.outcome).toBeNull();
    }
    h.player.position.y += 30;
    run(h, 5, {});
    expect(h.outcome).toBe('fell');
  });
});

describe('bodies', () => {
  it('a slide takes the legs away, and the fall is physical', () => {
    const h = smallHunt(v3(4, 9, 6), EAST, 2);
    const u = join(h, 'warden', v3(16, 9, 6), WEST);
    const events: GameEvent[] = [];
    for (let i = 0; i < 360; i++) {
      const near = u.com.x - h.player.position.x < 3.4;
      h.step({ ...NO_INPUT, yaw: EAST, moveY: 1, sprint: true, crouch: near });
      events.push(...h.drain());
    }
    expect(of(events, 'strike').map((e) => e.kind)).toContain('slide');
    expect(of(events, 'reaction').some((e) => e.unit === u.id && e.kind === 'fall')).toBe(true);
    expect(h.player.mode).not.toBe('down');
  });

  it('a ragdoll keeps its bones, stays out of the floor and comes to rest', () => {
    const g = new GymBuilder();
    g.block(-10, 10, -1, 0, -10, 10, MAT.concrete);
    const world = new CollisionWorld();
    world.addChunk('w', g.build().mesh);
    const doll = new RagdollBody(v3(0, 1.4, 0), v3(3, 1, 0), 0.4, 0, 1, 0.8);
    doll.push('chest', v3(120, 20, 40));
    let low = Infinity;
    for (let i = 0; i < 120 * 8 && !doll.asleep; i++) {
      doll.step(world);
      for (let k = 0; k < 15; k++) low = Math.min(low, doll.point(k).y);
    }
    expect(doll.asleep).toBe(true);
    expect(low).toBeGreaterThan(0.02);
    expect(dist(doll.point(0), doll.point(1))).toBeCloseTo(0.42, 1);
    expect(dist(doll.point(9), doll.point(11))).toBeCloseTo(0.43, 1);
  });

  it('two people never share one place, and a camera never sees the inside of a chest', () => {
    for (const from of [v3(16, 9, 5), v3(14, 9, 7)]) {
      const h = smallHunt(from, WEST, 4);
      const u = join(h, 'interceptor', v3(14, 9, 5), EAST);
      let least = 9;
      for (let i = 0; i < 120 * 5 && !h.outcome; i++) {
        const to = u.com;
        const p = h.player.position;
        h.step({ ...NO_INPUT, yaw: Math.atan2(-(to.x - p.x), -(to.z - p.z)), moveY: 1 });
        h.drain();
        if (u.state === 'up' && u.diving <= 0 && h.player.mode === 'ground') least = Math.min(least, Math.hypot(u.com.x - p.x, u.com.z - p.z));
      }
      expect(least).toBeGreaterThan(0.6);
    }
  });

  it('a hold takes long enough to be understood, and never ends in a fall from the roof', () => {
    const h = smallHunt(v3(15, 9, 5), WEST, 4);
    const u = join(h, 'interceptor', v3(14, 9, 5), EAST);
    u.alert = 1;
    let start = 0;
    let end = 0;
    let lowest = 99;
    for (let i = 0; i < 120 * 8 && !end; i++) {
      const held = h.holds.length > 0;
      // Everything a player can do at once, straight for the edge.
      h.step({ ...NO_INPUT, yaw: (held ? EAST : WEST) + Math.sin(i * 0.4), moveY: held ? 1 : 0, sprint: held, jump: held && i % 20 < 4 }, { attack: held && i % 20 < 4 });
      for (const e of h.drain()) if (e.type === 'hold') e.phase === 'start' ? (start = i) : (end = i);
      if (start) lowest = Math.min(lowest, h.player.position.y);
    }
    expect(end - start).toBeGreaterThan(0.75 * 120);
    expect(end - start).toBeLessThan(2.5 * 120);
    expect(lowest).toBeGreaterThan(9.3);
  });

  it('eyes that see the runner are drawn looking at the runner', () => {
    const h = smallHunt(v3(20, 9, 9), WEST, 6);
    const u = join(h, 'warden', v3(13, 9, 9), EAST);
    run(h, 1.5, { yaw: WEST });
    const s = u.snapshot();
    const to = (p: V3): number => Math.atan2(p.x - s.body.eye.x, p.z - s.body.eye.z);
    expect(u.sees).toBe(true);
    expect(Math.abs(to(s.gaze) - to(h.player.eye))).toBeLessThan(0.25);
  });

  it('somebody who hears running steps behind turns round in time', () => {
    const h = smallHunt(v3(4, 9, 5), EAST, 4);
    const u = join(h, 'warden', v3(14, 9, 7), EAST);
    u.alert = 0;
    let turned = 0;
    let nearest = 99;
    for (let i = 0; i < 120 * 3; i++) {
      h.step({ ...NO_INPUT, yaw: EAST, moveY: 1, sprint: true });
      h.drain();
      const p = h.player.position;
      const d = Math.hypot(u.com.x - p.x, u.com.z - p.z);
      const facing = ((p.x - u.com.x) * u.gaze.x + (p.z - u.com.z) * u.gaze.z) / d;
      if (!turned && facing > 0.6) turned = d;
      nearest = Math.min(nearest, d);
    }
    expect(turned).toBeGreaterThan(nearest + 0.5);
  });

  it('hands hold a runner who stands still, and let go of one who fights', () => {
    const outcome = (fight: boolean): { caught: boolean; broke: boolean } => {
      const h = smallHunt(v3(15, 9, 5), WEST, 4);
      const u = join(h, 'interceptor', v3(14, 9, 5), EAST);
      u.alert = 1;
      let broke = false;
      for (let i = 0; i < 120 * 6 && !h.outcome && !broke; i++) {
        const held = h.holds.length > 0;
        const wild = held && fight;
        h.step({ ...NO_INPUT, yaw: wild ? EAST + Math.sin(i * 0.3) : WEST, moveY: wild ? 1 : 0, sprint: wild }, { attack: wild && i % 30 < 4 });
        broke ||= h.drain().some((e) => e.type === 'hold' && e.phase === 'break');
      }
      return { caught: h.outcome === 'caught', broke };
    };
    expect(outcome(false)).toEqual({ caught: true, broke: false });
    expect(outcome(true).broke).toBe(true);
  });
});

describe('speech', () => {
  it('needs a true reason and is recalled when the reason ends', () => {
    const events: GameEvent[] = [];
    const s = new Speech(() => events as never);
    let sees = false;
    const say = (tick: number): boolean => s.say(tick, 'spot', { id: 1, voice: 'w2', com: v3() }, ['w2b'], () => sees);
    expect(say(12)).toBe(false);
    sees = true;
    expect(say(24)).toBe(true);
    sees = false;
    s.step(36);
    expect(events.map((e) => e.type)).toEqual(['speech', 'speech-void']);
  });
});

describe('the hunt', () => {
  const trace = (seed: number): string => {
    const h = smallHunt(v3(30, 9, 9), WEST, seed);
    join(h, 'interceptor', v3(12, 9, 9), EAST);
    join(h, 'warden', v3(8, 9, 5), EAST);
    const out: number[] = [];
    for (let i = 0; i < 120 * 8; i++) {
      h.step({ ...NO_INPUT, yaw: Math.sin(i / 90), moveY: 1, sprint: i % 240 < 120, jump: i % 200 < 20 });
      if (i % 20 === 0) for (const u of h.units) out.push(u.com.x, u.com.y, u.com.z);
      h.drain();
    }
    return JSON.stringify(out);
  };
  it('replays exactly from its seed', () => {
    expect(trace(9)).toBe(trace(9));
    expect(trace(9)).not.toBe(trace(10));
  });
});

describe('round-up day', () => {
  const stay = (at: V3, seconds: number): Hunt => {
    const h = smallHunt(at, EAST, 3);
    h.runnerHealth.hurt(0.4);
    run(h, seconds);
    return h;
  };

  it('has eyes in the open street and none on a roof', () => {
    const street = stay(v3(20, 0, 23), 12);
    const roof = stay(v3(12, 9, 5), 12);
    // Nobody of the hunt is there: it can only have been somebody at a window.
    expect(street.units).toHaveLength(0);
    expect([street.ground, street.net.alarm !== 'quiet', street.net.track !== null]).toEqual(['street', true, true]);
    expect([roof.ground, roof.net.alarm, roof.net.track]).toEqual(['roof', 'quiet', null]);
  });

  it('heals behind something, not in full view', () => {
    expect(stay(v3(20, 0, 23), 14).runnerHealth.value).toBeCloseTo(0.6, 1);
    expect(stay(v3(12, 9, 5), 14).runnerHealth.value).toBeGreaterThan(0.9);
  });

  it('keeps guns silent along the mole', () => {
    const h = smallHunt(v3(12, 9, 5), EAST, 3);
    expect(h.director.allows('gun')).toBe(true);
    h.ground = 'mole';
    expect(h.director.allows('gun')).toBe(false);
  });
});
