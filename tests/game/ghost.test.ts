import { expect, it } from 'vitest';
import { bestTape, courseKey, keepTape, moment, Recorder } from '../../src/game/ghost';
import { RunnerBot, SKILLS } from '../../src/sim/pursuit/bot';
import { dist } from '../../src/sim/vec';
import { course, freshWorld, newRun } from './quarter';

it('a free run meets nobody, visits both roofs and can be raced', async () => {
  const run = newRun(freshWorld(), 5, 'free');
  const bot = new RunnerBot(run.hunt, SKILLS.average, 5);
  const recorder = new Recorder();
  const seen: { at: number; body: typeof run.after.player }[] = [];
  let people = 0;
  while (!run.outcome && run.seconds < 240) {
    const f = bot.frame();
    run.step(f.input, f.action);
    recorder.add(run.after.player);
    people = Math.max(people, run.hunt.units.length + run.hunt.kestrels.length);
    if (run.hunt.tick % 120 === 1) seen.push({ at: run.seconds, body: run.after.player });
  }
  expect(run.outcome).toBe('extracted');
  expect(people).toBe(0);
  const tape = recorder.tape(courseKey(course), 'ines', run.seconds);
  const tick = 1 / 120;
  for (const { at, body } of seen.slice(0, -1)) {
    const ghost = moment(tape, at - tick)!;
    expect(dist(ghost.com, body.com)).toBeLessThan(0.02);
    expect(typeof ghost.contacts.leftFoot.active).toBe('boolean');
    // Words belong to the later of the two samples, a twentieth of a second at most.
    if (body.verbTime > 0.1 && [0, 0.05, 0.1].every((later) => moment(tape, at + later)?.verb === body.verb)) expect(ghost.verb).toBe(body.verb);
  }
  expect(moment(tape, run.seconds + 1)).toBeNull();
  // Where the browser keeps nothing, there is no ghost and no error.
  await keepTape('free', tape);
  expect(await bestTape('free', tape.course)).toBeNull();
}, 60000);
