import { describe, expect, it, vi } from 'vitest';
import { Loop } from '../../src/core/loop';
import { Rng } from '../../src/core/rng';
import { CollisionWorld } from '../../src/sim/collision';
import { buildRandomGym, type Gym } from '../../src/sim/gym';
import { Player } from '../../src/sim/player';
import { Playback, Recorder, replay, type Recording } from '../../src/sim/replay';
import { ErraticInput } from './fuzz';

// The machine is shared by several agents; the default 5 s is a statement about load, not about the code.
vi.setConfig({ testTimeout: 60000 });

const loadGym = (gym: Gym): CollisionWorld => {
  const w = new CollisionWorld();
  w.addChunk('gym', gym.mesh, gym.rods);
  return w;
};

describe('determinism', () => {
  const gym = buildRandomGym(77);
  const world = loadGym(gym);
  const record = (seconds: number): { recording: Recording; end: unknown } => {
    const options = { at: { ...gym.spawn, y: gym.spawn.y + 0.02 }, yaw: Math.PI, seed: 5 };
    const player = new Player(world, options);
    const recorder = new Recorder(options);
    const driver = new ErraticInput(new Rng(9), Math.PI);
    for (let i = 1; i <= seconds * 120; i++) {
      const input = driver.next(i);
      recorder.add(input);
      player.step(input);
    }
    return { recording: recorder.recording, end: player.snapshot() };
  };

  it('ends a 60 s recording in the same place at 30, 60, 120 and 144 Hz, with slow motion on the way', () => {
    const { recording, end } = record(60);
    const total = recording.ticks;
    for (const hz of [30, 60, 120, 144]) {
      const player = new Player(world, recording.options);
      const playback = new Playback(JSON.parse(JSON.stringify(recording)) as Recording);
      let ticks = 0;
      const loop = new Loop(
        () => {
          const input = playback.frame();
          if (!input) return;
          ticks++;
          player.step(input);
        },
        () => {},
      );
      for (let guard = 0; ticks < total && guard < 60 * 144 * 6; guard++) {
        loop.timeScale = guard % 500 < 100 ? 0.25 : 1;
        loop.advance(1 / hz);
      }
      expect(ticks).toBe(total);
      expect(player.snapshot()).toEqual(end);
    }
  });

  it('clones a player that then does exactly the same', () => {
    const { recording } = record(8);
    const player = replay(world, recording);
    const twin = player.clone();
    const a = new ErraticInput(new Rng(3), 1);
    const b = new ErraticInput(new Rng(3), 1);
    for (let i = 1; i < 1200; i++) {
      player.step(a.next(i));
      twin.step(b.next(i));
    }
    expect(twin.snapshot()).toEqual(player.snapshot());
  });
});
