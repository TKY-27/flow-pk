/** The introduction hands a moving body to play. Nothing about that body may jump, whether the film is watched or skipped. */
import { readFile } from 'node:fs/promises';
import { beforeAll, describe, expect, it } from 'vitest';
import { type Beats, beatsOf, type Climb, climb } from '../../src/cinema/annex';
import { Clock } from '../../src/cinema/clock';
import { along, Take } from '../../src/cinema/operator';
import { type Place, PLACES, type Places } from '../../src/cinema/places';
import type { Script } from '../../src/game/dialogue';
import type { CollisionWorld } from '../../src/sim/collision';
import { DT, HEAD, type PlayerSnapshot } from '../../src/sim/contract';
import { loadWorld } from '../../src/sim/load';
import { Player } from '../../src/sim/player';
import { dist, wrapAngle } from '../../src/sim/vec';

const root = new URL('../../', import.meta.url);
const read = async (path: string): Promise<ArrayBuffer> => {
  const b = await readFile(new URL(path, root));
  return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength) as ArrayBuffer;
};

let world: CollisionWorld;
let places: Places;
let beats: Beats;
let filmed: Climb;
let clock: Clock;

beforeAll(async () => {
  const loaded = await loadWorld((path) => read(`public/assets/world/${path}`), { x: [70, 110], z: [-430, -390] });
  world = loaded.world;
  const file = JSON.parse(new TextDecoder().decode(await read('public/assets/world/world.json'))) as { places?: Record<string, { pos: [number, number, number]; yaw: number }> };
  const out: Record<string, Place> = { ...PLACES };
  for (const [name, p] of Object.entries(file.places ?? {})) out[name] = { pos: { x: p.pos[0], y: p.pos[1], z: p.pos[2] }, yaw: p.yaw };
  places = out as Places;
  clock = new Clock(JSON.parse(new TextDecoder().decode(await read('src/game/story/lines.json'))) as Script, 'intro');
  beats = beatsOf(clock);
  filmed = climb(world, places, beats, HEAD.comfortable, 1);
}, 60000);

/** The run's own player somewhere else, taking over the filmed body, then driven by the film until the word "Go". */
function play(): { shown: PlayerSnapshot[]; player: Player } {
  const player = new Player(world, { at: { x: 95, y: 34.5, z: -420 }, yaw: 0, seed: 9 });
  player.become(filmed.walk.last);
  const shown = filmed.walk.frames.slice(-60);
  for (let t = beats.push + DT; t < beats.go; t += DT) {
    player.step(filmed.outside(t));
    shown.push(player.snapshot());
  }
  return { shown, player };
}

describe('the hand-over of the introduction', () => {
  it('climbs from the archive to the roof door in time', () => {
    const at = (t: number): PlayerSnapshot => filmed.walk.frames[Math.round((t - filmed.from) / DT)]!;
    const door = places.annex_roof_door.pos;
    expect(dist(at(beats.stairs).position, places.annex_stair_foot.pos)).toBeLessThan(1.5);
    // In front of the door while the loudspeaker talks, an arm's length from the bar, and still.
    const end = filmed.walk.frames.at(-1)!;
    expect(end.position.y).toBeGreaterThan(door.y - 0.25);
    expect(door.x - end.position.x).toBeGreaterThan(0.6);
    expect(door.x - end.position.x).toBeLessThan(1.15);
    expect(Math.hypot(end.velocity.x, end.velocity.z)).toBeLessThan(0.15);
    expect(filmed.walk.frames.every((f) => f.mode === 'ground')).toBe(true);
  });

  it('keeps position, speed, gaze and head continuous through the change of owner', () => {
    const { shown } = play();
    let head = 0;
    let gaze = 0;
    let push = 0;
    for (let i = 1; i < shown.length; i++) {
      const [a, b] = [shown[i - 1]!, shown[i]!];
      head = Math.max(head, dist(a.head.position, b.head.position));
      gaze = Math.max(gaze, Math.abs(wrapAngle(b.viewYaw - a.viewYaw)), Math.abs(b.viewPitch - a.viewPitch));
      push = Math.max(push, dist(a.velocity, b.velocity));
    }
    // Per tick of 1/120 s: a head at a walk moves 1.5 cm at most, and a glance turns less than 700 degrees a second.
    expect(head).toBeLessThan(0.016);
    expect(gaze).toBeLessThan(0.1);
    expect(push).toBeLessThan(0.12);
    const [a, b] = [shown[59]!, shown[60]!];
    expect(dist(a.head.position, b.head.position)).toBeLessThan(0.002);
    expect(Math.abs(b.exertion - a.exertion)).toBeLessThan(0.001);
    expect(b.verb).toBe(a.verb);
  });

  it('gives control outside, on the feet, facing the hospital', () => {
    const { shown, player } = play();
    const end = shown.at(-1)!;
    const door = places.annex_roof_door.pos;
    expect(end.position.x - door.x).toBeGreaterThan(0.8);
    expect(player.mode).toBe('ground');
    expect(Math.abs(wrapAngle(end.viewYaw - places.annex_roof_door.yaw))).toBeLessThan(0.25);
    expect(beats.go).toBeGreaterThan(clock.at('intro.12'));
    expect(beats.go).toBeLessThan(clock.end('intro.12'));
  });
});

describe('the operator', () => {
  const brief = { rig: 'shoulder', seconds: 4, place: { x: 0, y: 1.6, z: 0 }, subject: { x: 0, y: 1.6, z: -8 }, lens: 35, seed: 5 } as const;
  it('gives the same take every time and is never quite still', () => {
    const [a, b] = [new Take(brief), new Take(brief)];
    expect(a.at(2.345)).toEqual(b.at(2.345));
    const yaws = Array.from({ length: 40 }, (_, i) => a.at(i / 10).yaw);
    const spread = Math.max(...yaws) - Math.min(...yaws);
    expect(spread).toBeGreaterThan(0.0005);
    expect(spread).toBeLessThan(0.03);
  });
  it('follows late, and passes keys without stopping or overshooting', () => {
    const moving = new Take({ ...brief, subject: (t) => ({ x: t < 1 ? 0 : 3, y: 1.6, z: -8 }) });
    expect(Math.abs(moving.at(1.1).yaw)).toBeLessThan(0.02);
    expect(moving.at(3.5).yaw).toBeCloseTo(-Math.atan2(3, 8), 1);
    const keys = [[0, 0], [1, 1], [2, 1.5]] as const;
    expect(along(keys, 1)).toBeCloseTo(1);
    for (let t = 0; t < 2; t += 0.05) expect(along(keys, t + 0.05)).toBeGreaterThanOrEqual(along(keys, t));
  });
});
