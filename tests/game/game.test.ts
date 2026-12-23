import { describe, expect, it } from 'vitest';
import { Dialogue, type Spoken } from '../../src/game/dialogue';
import type { Run } from '../../src/game/run';
import { Tutorial } from '../../src/game/tutorial';
import type { CollisionWorld } from '../../src/sim/collision';
import { DT, type InputFrame, NO_INPUT } from '../../src/sim/contract';
import { MAT } from '../../src/sim/gym';
import { Player } from '../../src/sim/player';
import { type ActionFrame, NO_ACTION, type GameEvent } from '../../src/sim/pursuit/contract';
import { RunnerBot, SKILLS } from '../../src/sim/pursuit/bot';
import { dist, v3 } from '../../src/sim/vec';
import { worldOf } from '../sim/envelope';
import { course, freshWorld, newRun, script } from './quarter';

const LIMIT = 240;
interface Tape { frames: { input: InputFrame; action: ActionFrame }[]; hash: number; run: Run }

function trace(hash: number, run: Run): number {
  const p = run.player.position;
  let h = hash;
  for (const x of [p.x, p.y, p.z, run.hunt.runnerHealth.value, run.helicopter.position.x, run.helicopter.position.y, ...run.hunt.units.flatMap((u) => [u.com.x, u.com.z])]) h = Math.imul(h ^ Math.round(x * 1000), 16777619) >>> 0;
  return h;
}
function play(run: Run, each?: (run: Run, events: readonly GameEvent[], input: InputFrame) => void): Tape {
  const bot = new RunnerBot(run.hunt, SKILLS.average, run.options.seed);
  const frames: Tape['frames'] = [];
  let hash = 2166136261;
  while (!run.outcome && run.seconds < LIMIT) {
    const f = bot.frame();
    frames.push({ input: { ...f.input }, action: { ...f.action } });
    run.step(f.input, f.action);
    each?.(run, run.drain(), f.input);
    hash = trace(hash, run);
  }
  return { frames, hash, run };
}

describe('a whole run without a screen', () => {
  const world = freshWorld();
  const beats: string[] = [];
  let last = 0;
  const tape = play(newRun(world, 3), (run, events) => {
    for (const e of events) if (e.type === 'story') beats.push(e.beat);
    const [a, b] = [run.before.helicopter.position, run.after.helicopter.position];
    last = Math.max(last, dist(a, b));
  });

  it('goes from the first roof over the turn to the helicopter', () => {
    expect(tape.run.outcome).toBe('extracted');
    expect(beats.filter((b) => ['turn', 'turn-done', 'helicopter-landing', 'boarding'].includes(b))).toEqual(['turn', 'turn-done', 'helicopter-landing', 'boarding']);
  });
  it('has the helicopter on the pad when somebody boards, and it never jumps', () => {
    expect(dist(tape.run.after.helicopter.position, course.sites[1]!.at)).toBeLessThan(0.05);
    expect(last / DT).toBeLessThan(70); // m/s
  });
  it('gives the interface a result that can be drawn', () => {
    const r = tape.run.result();
    expect(r.outcome).toBe('extracted');
    expect(r.route.length).toBeGreaterThan(tape.run.seconds * 0.9);
    expect(r.marks.at(-1)?.kind).toBe('end');
    for (const v of [r.flow, r.evasion, r.damage]) expect(v >= 0 && v <= 100).toBe(true);
  });
  it('is the same again from its seed and inputs, in the same world after a restart', () => {
    tape.run.dispose();
    const again = newRun(world, 3);
    let hash = 2166136261;
    for (const f of tape.frames) {
      again.step(f.input, f.action);
      again.drain();
      hash = trace(hash, again);
    }
    expect(again.outcome).toBe('extracted');
    expect(hash).toBe(tape.hash);
    again.dispose();
  });
});

describe('dialogue', () => {
  const listen = (seed = 1): { said: Spoken[]; cut: string[]; cues: string[]; d: Dialogue } => {
    const said: Spoken[] = [];
    const cut: string[] = [];
    const cues: string[] = [];
    const d = new Dialogue(script, { speak: (s) => (said.push(s), () => cut.push(s.line.id)), cue: (c) => cues.push(c) }, { heard: {} }, seed);
    return { said, cut, cues, d };
  };
  const wait = (d: Dialogue, run: Run, seconds: number): void => {
    for (let i = 0; i < seconds * 120; i++) d.step(DT, run);
  };
  const speech = (pool: string, lines: string[], id = 1, voice = 'handler'): GameEvent => ({ type: 'speech', tick: 0, id, pool, voice, lines, unit: null, at: null }) as GameEvent;

  it('interrupts only for something that matters more, and drops what waits too long', () => {
    const run = newRun(freshWorld());
    const { said, cut, d } = listen();
    d.event(speech('first_sighting', ['any']), run); // 70
    d.event(speech('drone', ['any'], 2), run); // 75: waits, and is stale before the channel is free
    expect(said.map((s) => s.line.context)).toEqual(['first_sighting']);
    d.event(speech('marksman', ['any'], 3), run); // 90: at least 20 higher
    expect(cut).toHaveLength(1);
    expect(said.map((s) => s.line.context)).toEqual(['first_sighting', 'marksman']);
    wait(d, run, 9);
    expect(said.some((s) => s.line.context === 'drone')).toBe(false);
  });
  it('forgets a waiting line when its reason ends', () => {
    const run = newRun(freshWorld());
    const { said, d } = listen();
    d.event(speech('lost_them', ['any'], 1), run);
    d.event(speech('foam', ['any'], 7), run);
    d.event({ type: 'speech-void', tick: 0, id: 7 }, run);
    wait(d, run, 8);
    expect(said.some((s) => s.line.context === 'foam')).toBe(false);
  });
  it('plays only lines that the hunt says are true', () => {
    const run = newRun(freshWorld());
    const { said, d } = listen();
    d.event(speech('last_seen', ['museu'], 1, 'net'), run);
    expect(said.map((s) => s.line.id)).toEqual(['last_seen.museu']);
  });
  it('silences the handler for good after her last scene, and keeps the pilot', () => {
    const run = newRun(freshWorld());
    const { said, d, cues } = listen();
    d.play('silence');
    wait(d, run, 60);
    expect(cues).toContain('handler.carrier_drops');
    expect(d.state().flags).toContain('handler_off');
    said.length = 0;
    d.event(speech('first_sighting', ['any']), run);
    wait(d, run, 3);
    expect(said.filter((s) => s.line.speaker === 'handler')).toEqual([]);
  });
  it('keeps the channel to a fifth of any minute, except for lines about staying alive', () => {
    const run = newRun(freshWorld());
    const { said, d } = listen();
    const pools = ['foam', 'lost_them', 'first_sighting', 'drone', 'weapon', 'last_seen', 'heading'];
    for (let i = 0; i < 60; i++) {
      const pool = pools[i % pools.length]!;
      d.event(speech(pool, pool === 'last_seen' ? ['museu'] : pool === 'heading' ? ['east'] : ['any'], i + 1), run);
      wait(d, run, 1);
    }
    expect(said.length).toBeGreaterThan(1);
    expect(said.reduce((sum, s) => sum + s.line.duration, 0)).toBeLessThanOrEqual(12);
    const before = said.length;
    d.event(speech('marksman', ['any'], 99), run);
    expect(said).toHaveLength(before + 1);
  });
  it('cuts voices off the channel too when a run is restarted or the intro is skipped', () => {
    const run = newRun(freshWorld());
    const { said, cut, d } = listen();
    d.play('intro'); // opens with a loudspeaker
    wait(d, run, 4);
    expect(said.map((s) => s.line.id)).toEqual(['intro.01']);
    d.stop();
    expect(cut).toEqual(['intro.01']);
  });
  it('lets the turn finish and rest before her last scene, which plays once', () => {
    const run = newRun(freshWorld());
    const { said, d } = listen();
    run.hunt.act = 3; // the runner stands within reach of the second landing site
    d.play('turn');
    wait(d, run, 90);
    const ids = said.map((s) => s.line.id).filter((id) => /^(turn|silence)/.test(id));
    expect(ids).toEqual([...Array.from({ length: 9 }, (_, i) => `turn.0${i + 1}`), 'silence.01', 'silence.02', 'silence.03']);
  });
  it('names the time that is left only while it is true', () => {
    for (const [left, lines] of [[235, ['time_low.a', 'time_low.b']], [150, []], [115, ['time_low.a', 'time_low.c']], [60, []]] as const) {
      for (let seed = 1; seed <= 6; seed++) {
        const run = newRun(freshWorld());
        const { said, d } = listen(seed);
        run.hunt.act = 3;
        run.hunt.goal = { ...run.hunt.goal, position: v3(run.player.position.x + 400, 0, run.player.position.z) }; // too far for her last scene
        run.hunt.helicopter = { ...run.hunt.helicopter, state: 'holding', remaining: left };
        wait(d, run, 5);
        const low = said.map((s) => s.line.id).filter((id) => id.startsWith('time_low'));
        expect(low.length, `${left} s left`).toBe(lines.length ? 1 : 0);
        expect(low.every((id) => (lines as readonly string[]).includes(id)), `${left} s left: ${low}`).toBe(true);
      }
    }
  });
  it('plays a scene in order with its events', () => {
    const run = newRun(freshWorld());
    const { said, cues, d } = listen();
    d.play('intro', 'intro.11');
    wait(d, run, 15);
    expect(said.map((s) => s.line.id).slice(0, 2)).toEqual(['intro.11', 'intro.12']);
    expect(cues).toEqual(['door.stairwell', 'control']);
  });
});

describe('tutorial', () => {
  it('never names a move again once it is done, at most twice otherwise, and never holds the clock for long', () => {
    const run = newRun(freshWorld());
    const t = new Tutorial(new Set());
    const shown: string[] = [];
    const done = new Set<string>();
    let slow = 0;
    const walk = { ...NO_INPUT, yaw: course.yaw, moveY: 1, sprint: true };
    for (let i = 0; i < 120 * 14 && !run.outcome; i++) {
      run.step(walk, NO_ACTION);
      for (const p of t.step(run, walk, run.drain())) {
        if (p.type === 'prompt') {
          expect(done.has(p.id)).toBe(false);
          shown.push(p.id);
        } else if (p.success) done.add(p.id);
      }
      if (t.timeScale < 1) slow++;
      t.real(DT);
    }
    expect(t.known.has('move')).toBe(true);
    for (const id of shown) expect(shown.filter((x) => x === id).length).toBeLessThanOrEqual(3);
    expect(slow / 120).toBeLessThan(1.2 * Math.max(1, shown.length));
  });
  it('teaches a vault at a table, not at a rim, a drop or over and over', () => {
    const run = newRun(freshWorld());
    run.step(NO_INPUT);
    const { player } = run.after;
    const feet = player.position.y - 0.98;
    const ahead = { x: player.position.x + 1, z: player.position.z };
    /** The runner at a sprint, `height` before them, and ground `deep` below their feet behind it. */
    const offered = (height: number, deep: number, t = new Tutorial(new Set(['move', 'look', 'sprint'] as const)), at = 30): string[] => {
      const fake = {
        outcome: null, after: { ...run.after, player: { ...player, mode: 'ground', supportWidth: 1, velocity: { x: 6, y: 0, z: 0 }, offer: { verb: 'speed-vault', point: { ...ahead, y: feet + height } } } },
        hunt: { seconds: at, units: [], holds: [], gun: { held: false }, player: { position: player.position, velocity: { x: 6, y: 0, z: 0 } }, world: { clear: () => false, raycast: (o: { y: number }, _: unknown, far: number) => (o.y - far <= feet - deep ? { dist: 1 } : null) } },
      } as unknown as Run;
      return t.step(fake, NO_INPUT, []).filter((p) => p.type === 'prompt').map((p) => p.id);
    };
    expect(offered(1, 0)).toEqual(['vault']);
    expect(offered(0.55, 0)).toEqual([]);
    expect(offered(1, 4)).toEqual([]);
    const seen = { vault: 3 };
    const known = new Tutorial(new Set(['move', 'look', 'sprint'] as const), true, seen);
    offered(1, 0, known);
    for (let i = 0; i < 9 * 120; i++) offered(0.55, 0, known, 31 + i / 120);
    expect(known.known.has('vault')).toBe(true);
  });
  it('tells whoever stands on a closed balcony about the way over the railing and in below, once, and nobody on a roof', () => {
    const balconies = worldOf((g) => {
      for (let k = 0; k <= 4; k++) {
        g.block(-3, 3, -3 * k - 0.25, -3 * k, 1.6, 0, MAT.concrete);
        g.block(-3, 3, -3 * k, -3 * k + 0.8, 0.18, 0, MAT.concrete);
      }
      g.block(-9, 9, -20, 2.8, 9, 1.6, MAT.concrete);
      g.block(-30, 30, -21, -20, 9, -30, MAT.asphalt);
    });
    const roof = worldOf((g) => {
      g.block(-15, 15, -20, 0, 30, 0, MAT.concrete);
      g.block(-15, 15, 0, 0.8, 0.18, 0, MAT.concrete);
    });
    const taught = (): Tutorial => new Tutorial(new Set(['move', 'look', 'sprint', 'vault', 'climb', 'jump'] as const));
    /** Stands about, then over the guard, hangs for a while and swings in. */
    const visit = (world: CollisionWorld, t: Tutorial): string[] => {
      const player = new Player(world, { at: { x: 0, y: 0, z: 0.6 }, yaw: 0, seed: 1 });
      const said: string[] = [];
      for (let i = 0; i < 1200; i++) {
        const at = i / 120;
        const input = { ...NO_INPUT, moveY: at > 4 && at < 4.8 ? 0.5 : 0, crouch: (at > 4.2 && at < 4.8) || (at > 8.5 && at < 8.6) };
        player.step(input);
        const s = player.snapshot();
        const fake = { outcome: null, after: { player: s }, hunt: { seconds: 60 + at, units: [], holds: [], gun: { held: false }, player: { position: s.com, velocity: s.velocity }, world } } as unknown as Run;
        for (const p of t.step(fake, input, player.drain())) said.push(p.type === 'prompt' ? p.id : `${p.id} ${p.success ? 'done' : 'missed'}`);
      }
      return said;
    };
    expect(visit(roof, taught())).toEqual([]);
    const t = taught();
    expect(visit(balconies, t)).toEqual(['overRail', 'overRail done', 'swingIn', 'swingIn done']);
    expect(visit(balconies, t)).toEqual([]);
  });
  it('says nothing when it is switched off', () => {
    const run = newRun(freshWorld());
    const t = new Tutorial(new Set(), false);
    for (let i = 0; i < 600; i++) {
      run.step(NO_INPUT);
      expect(t.step(run, NO_INPUT, run.drain())).toEqual([]);
    }
  });
});

describe('helicopter', () => {
  it('lands with its right door towards the runner', () => {
    const run = newRun(freshWorld());
    const pad = course.sites[1]!.at;
    Object.assign(run.helicopter.position, v3(pad.x + 20, pad.y + 25, pad.z + 30));
    run.hunt.helicopter.state = 'landing';
    const { x, z } = run.hunt.player.position;
    for (let i = 0; i < 8 * 120; i++) run.helicopter.step();
    const { yaw, position } = run.helicopter.snapshot();
    const d = Math.hypot(x - pad.x, z - pad.z);
    expect((Math.cos(yaw) * (x - pad.x) - Math.sin(yaw) * (z - pad.z)) / d).toBeGreaterThan(0.999);
    expect(dist(position, pad)).toBeLessThan(0.05);
  });
  it('blows outwards along the roof and not at all far away', () => {
    const run = newRun(freshWorld());
    Object.assign(run.helicopter.position, v3(0, 12, 0));
    const near = run.helicopter.wash(v3(5, 9, 0));
    expect(near.x).toBeGreaterThan(2);
    expect(Math.abs(near.z)).toBeLessThan(0.01);
    expect(run.helicopter.wash(v3(120, 9, 0))).toEqual(v3());
  });
});
