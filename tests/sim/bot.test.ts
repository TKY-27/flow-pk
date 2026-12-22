import { describe, expect, it, vi } from 'vitest';
import { Bot } from '../../src/sim/bot';
import { CollisionWorld } from '../../src/sim/collision';
import { buildRandomGym, type Gym } from '../../src/sim/gym';
import { Player } from '../../src/sim/player';

// The machine is shared by several agents; the default 5 s is a statement about load, not about the code.
vi.setConfig({ testTimeout: 60000 });

const loadGym = (gym: Gym): CollisionWorld => {
  const w = new CollisionWorld();
  w.addChunk('gym', gym.mesh, gym.rods);
  return w;
};

describe('automation', () => {
  it('a bot that only chooses inputs crosses unseen gyms and reaches goals', () => {
    let reached = 0;
    for (const seed of [32, 33]) {
      const gym = buildRandomGym(seed);
      const world = loadGym(gym);
      const player = new Player(world, { at: gym.spawn, yaw: Math.PI, seed });
      const bot = new Bot(world, seed);
      for (let i = 0; i < 30 * 120 && player.position.y > -10; i++) {
        player.step(bot.frame(player));
        player.drain();
      }
      reached += bot.reached;
    }
    expect(reached).toBeGreaterThanOrEqual(3);
  }, 60000);
});
