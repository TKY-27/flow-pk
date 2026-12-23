import type { V3 } from '../../src/sim/vec';
import type { CollisionWorld } from '../../src/sim/collision';
import type { NavMap } from '../../src/sim/nav/graph';
import { RunnerBot, SKILLS } from '../../src/sim/pursuit/bot';
import type { Difficulty, GameEvent } from '../../src/sim/pursuit/contract';
import { DT } from '../../src/sim/contract';
import type { WorldIndex } from '../../src/sim/load';
import type { Course } from '../../src/game/course';
import { Dialogue, type Script, type Spoken } from '../../src/game/dialogue';
import { Run } from '../../src/game/run';
import { Tutorial } from '../../src/game/tutorial';
import { districtOf, layoutOf, streetLevel } from '../../src/world/places';

export interface City {
  world: CollisionWorld;
  map: NavMap;
  index: WorldIndex;
  course: Course;
}

export interface Report {
  seed: number;
  difficulty: Difficulty;
  skill: string;
  outcome: string;
  /** Where it ended, for runs that failed. */
  at: [number, number, number];
  seconds: number;
  act: number;
  /** Metres to the goal of the act when it ended. */
  left: number;
  verb: string;
  distance: number;
  health: number;
  topSpeed: number;
  meanSpeed: number;
  seen: number;
  /** Shares of the run with a pursuer in the picture within 60 m, and within 15 m. */
  inView: number;
  close: number;
  /** Shares of the run in the street and on the railway deck. The rest is roofs, stairs and bridges. */
  street: number;
  deck: number;
  /** Share of the run in which nobody knows, and longest stretch without anybody aware after the first contact, seconds. */
  quiet: number;
  breather: number;
  /** Share of the run at more than 0.9 of the director's stress. */
  peak: number;
  shots: number;
  hits: number;
  /** Health lost over the whole run, 1 being a full life. */
  damage: number;
  helicopterTop: number;
  /** Largest distance the helicopter moved in one tick, metres. */
  helicopterStep: number;
  lines: string[];
  /** Share of the run during which the radio talks. */
  speech: number;
  scenes: string[];
  prompts: string[];
  events: Record<string, number>;
  msPerTick: number;
  worstMs: number;
  hash: number;
  inputHash: number;
}

/** The railway viaduct runs along z = -340 (LINHA in pipeline/city/plan.py), 16.6 m high. */
const onDeck = (c: V3): boolean => Math.abs(c.z + 340) < 6 && c.y > 14.5 && c.y < 18.5;

/** The whole game without a screen: run, dialogue and tutorial, played by a bot. */
export function playRun(city: City, script: Script, seed: number, difficulty: Difficulty, skill: keyof typeof SKILLS, limit = 1200, each?: (run: Run, events: readonly GameEvent[]) => void, roofs = false): Report {
  const run = new Run({ world: city.world, map: city.map, course: city.course, seed, difficulty, district: districtOf(city.index), streetY: streetLevel(city.map), layout: layoutOf(city.index) });
  const bot = new RunnerBot(run.hunt, SKILLS[skill], seed);
  const inStreet = (c: V3): boolean => c.y < run.hunt.streetY(c) + 4;
  if (roofs) bot.shun = (c) => (inStreet(c) || onDeck(c) ? 30 : 1);
  const spoken: Spoken[] = [];
  const scenes: string[] = [];
  const prompts: string[] = [];
  const dialogue = new Dialogue(script, { speak: (s) => (spoken.push(s), () => {}), cue: (name) => scenes.push(name) }, { heard: {} }, seed);
  const tutorial = new Tutorial(new Set());
  const events: Record<string, number> = {};
  let hash = 2166136261;
  let inputHash = 2166136261;
  let spent = 0;
  let helicopterTop = 0;
  let [inView, close, quiet, peak, calm, breather, known] = [0, 0, 0, 0, 0, 0, false];
  let [street, deck] = [0, 0];
  let helicopterStep = 0;
  const cost: number[] = [];
  while (!run.outcome && run.seconds < limit) {
    const { input, action } = bot.frame();
    const began = performance.now();
    run.step(input, action);
    const happened = run.drain();
    for (const e of happened) {
      events[e.type] = (events[e.type] ?? 0) + 1;
      dialogue.event(e, run);
    }
    dialogue.step(DT, run);
    for (const p of tutorial.step(run, input, happened)) if (p.type === 'prompt') prompts.push(p.id);
    const ms = performance.now() - began;
    spent += ms;
    if (run.hunt.tick > 240) cost.push(ms);
    each?.(run, happened);
    const [a, b] = [run.before.helicopter, run.after.helicopter];
    helicopterTop = Math.max(helicopterTop, Math.hypot(b.velocity.x, b.velocity.y, b.velocity.z));
    helicopterStep = Math.max(helicopterStep, Math.hypot(b.position.x - a.position.x, b.position.y - a.position.y, b.position.z - a.position.z));
    const p = run.player.position;
    if (run.hunt.tick % 12 === 0) {
      const { hunt } = run;
      const eye = hunt.player.eye;
      const f = { x: -Math.sin(input.yaw), z: -Math.cos(input.yaw) };
      const shown = hunt.units.filter((u) => u.present && !u.out).map((u) => ({ d: Math.hypot(u.com.x - eye.x, u.com.y - eye.y, u.com.z - eye.z), u })).filter(({ d, u }) => d < 60 && ((u.com.x - eye.x) * f.x + (u.com.z - eye.z) * f.z) / Math.max(0.1, d) > 0.62 && hunt.world.clear(eye, u.com));
      const feet = { ...p, y: p.y - 0.98 };
      if (onDeck(feet)) deck += 0.1;
      else if (inStreet(feet)) street += 0.1;
      if (shown.length > 0) inView += 0.1;
      if (shown.some((x) => x.d < 15)) close += 0.1;
      if (hunt.net.alarm === 'quiet') quiet += 0.1;
      else known = true;
      if (hunt.director.stress > 0.9) peak += 0.1;
      const aware = hunt.units.some((u) => u.sees) || hunt.kestrels.some((k) => k.sees);
      calm = aware ? 0 : calm + 0.1;
      if (known) breather = Math.max(breather, calm);
    }
    if (run.hunt.tick % 30 === 0) for (const x of [p.x, p.y, p.z, run.hunt.runnerHealth.value, ...run.hunt.units.flatMap((u) => [u.com.x, u.com.z]), b.position.x, b.position.y]) hash = Math.imul(hash ^ Math.round(x * 1000), 16777619) >>> 0;
    for (const x of [input.moveX, input.moveY, input.yaw, Number(input.jump), Number(input.crouch)]) inputHash = Math.imul(inputHash ^ Math.round(x * 1000), 16777619) >>> 0;
  }
  cost.sort((a, b) => a - b);
  const h = run.hunt.snapshot();
  const p = run.after.player.position;
  const out: Report = {
    seed, difficulty, skill, outcome: run.outcome ?? 'time', at: [p.x, p.y, p.z], seconds: run.seconds, act: run.hunt.act, left: Math.hypot(p.x - h.goal.position.x, p.z - h.goal.position.z), verb: run.after.player.verb,
    distance: h.score.distance, health: h.runner.health, topSpeed: h.stats.topSpeed, meanSpeed: h.stats.meanSpeed, seen: h.stats.secondsSeen / Math.max(1, run.seconds),
    street: street / Math.max(1, run.seconds), deck: deck / Math.max(1, run.seconds), inView: inView / Math.max(1, run.seconds), close: close / Math.max(1, run.seconds), quiet: quiet / Math.max(1, run.seconds), breather, peak: peak / Math.max(1, run.seconds), shots: h.stats.shotsAtRunner, hits: h.stats.hitsOnRunner, damage: h.stats.damageTaken,
    helicopterTop, helicopterStep, lines: spoken.map((s) => s.line.id), speech: dialogue.state().share, scenes, prompts, events, msPerTick: spent / Math.max(1, run.hunt.tick), worstMs: cost[Math.floor(cost.length * 0.999)] ?? 0, hash, inputHash,
  };
  run.dispose();
  return out;
}
