import { readFileSync } from 'node:fs';
import { beforeAll, expect, test } from 'vitest';
import { Bot } from '../../src/sim/bot';
import { CollisionWorld } from '../../src/sim/collision';
import { buildGym, buildRandomGym } from '../../src/sim/gym';
import { Player } from '../../src/sim/player';
import { CuePlayer } from '../../src/sim/replay';
import { play, type Report, rigOf } from './probe';

const rig = rigOf(readFileSync('src/character/assets/noor.glb'));
const share = (list: number[], q: number): number => list.toSorted((a, b) => a - b)[Math.floor(q * (list.length - 1))] ?? 0;
const reports: Record<string, Report> = {};

beforeAll(() => {
  const gym = buildGym();
  const world = new CollisionWorld();
  world.addChunk('gym', gym.mesh, gym.rods);
  for (const name of ['steady-run', 'sprint', 'kong', 'speed-vault', 'cat-leap', 'ladder', 'drop-roll']) {
    const s = gym.situations.find((x) => x.name === name)!;
    const player = new Player(world, { at: s.spawn, yaw: s.yaw ?? 0 });
    const cues = new CuePlayer(s);
    reports[name] = play(world, rig, player, (p) => cues.frame(p.position), s.seconds);
  }
  const yard = buildRandomGym(400);
  const rough = new CollisionWorld();
  rough.addChunk('yard', yard.mesh, yard.rods);
  const player = new Player(rough, { at: yard.spawn, yaw: Math.PI, seed: 400 });
  const bot = new Bot(rough, 400);
  reports.yard = play(rough, rig, player, (p) => bot.frame(p), 20);
}, 60000); // seconds of work, but the machine is shared

test('planted feet stay where they came down', () => {
  for (const name of ['steady-run', 'sprint', 'yard']) {
    const slides = reports[name]!.steps.map((s) => s.slide);
    expect(slides.length, name).toBeGreaterThan(8);
    expect(share(slides, 0.9), name).toBeLessThan(0.02);
  }
});

test('hands are on their hold whenever an arm is long enough', () => {
  const holds = ['kong', 'speed-vault', 'cat-leap', 'ladder'].flatMap((n) => reports[n]!.holds);
  expect(holds.length).toBeGreaterThan(8);
  expect(share(holds.map((h) => h.error), 0.95)).toBeLessThan(0.02);
});

test('knees and elbows never flip over from one frame to the next', () => {
  for (const [name, r] of Object.entries(reports)) {
    for (const [joint, rate] of Object.entries(r.rates)) if (/^(knee|elbow|shoulder)/.test(joint)) expect(rate, `${name}: ${joint}`).toBeLessThan(9000);
  }
});

test('at a run the hands come into the picture in turn', () => {
  // Decision 71: more often than in footage, where it is one frame of five. The gaze of the scripted run is level.
  for (const name of ['sprint', 'steady-run']) {
    const frames = reports[name]!.sights.filter((s) => s.verb === 'sprint' || s.verb === 'run');
    const share = (test: (inside: boolean[]) => boolean): number => frames.filter((s) => test(s.hands.map((h) => h.inside))).length / frames.length;
    expect(share(([l, r]) => l! || r!), name).toBeGreaterThan(0.5);
    expect(share(([l]) => l!), `${name}, left`).toBeGreaterThan(0.2);
    expect(share(([, r]) => r!), `${name}, right`).toBeGreaterThan(0.2);
    expect(share(([l, r]) => l! && r!), `${name}, both`).toBeLessThan(0.15);
    // Never over what the player has to see.
    for (const s of frames) for (const h of s.hands) if (h.inside) expect(h.y, `${name} at ${s.at.toFixed(2)} s`).toBeLessThan(-0.15);
  }
});

test('out of a roll the arms come down once and do not start over', () => {
  const { sights } = reports['drop-roll']!;
  const end = sights.findIndex((s, i) => s.verb === 'roll' && s.mode === 'path' && sights[i + 1]?.mode !== 'path');
  expect(end).toBeGreaterThan(0);
  // Heights in the picture: 1 is its upper edge. The hands were below the lower one by then.
  for (const s of sights.slice(end - 3, end + 12)) for (const h of s.hands) expect(h.y, `at ${s.at.toFixed(2)} s`).toBeLessThan(0);
});
