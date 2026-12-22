/** The wall, the shirt and the roofs: the first picture of the game, and the last one of a run that failed. */
import type { Shot } from './film';
import type { Keys } from './operator';
import { from, type Place } from './places';
import { Shirt } from './shirt';

/** `gust` is the wind in m/s over the time of the shot. */
export async function washing(wall: Place, gust: Keys): Promise<{ shot: Omit<Shot, 'name' | 'at'> }> {
  const line = from(wall, 0, 0, 0.36);
  const shirt = new Shirt(line, { x: 0, y: 0, z: -1 }, { x: -1, y: 0, z: 0 }, 0.36, { x: 0.35, y: 0, z: -0.94 }, gust);
  await shirt.settle();
  const near = from(wall, 0.25, -0.3, 0.2);
  // Over the parapet towards the harbour.
  const far = { x: wall.pos.x + 36, y: wall.pos.y - 0.5, z: wall.pos.z + 72 };
  return {
    shot: {
      acts: [shirt],
      take: {
        rig: 'jib', lens: 35, seed: 11, stop: 8,
        place: [[0, from(wall, 0.9, -0.5, 3.1)], [1.3, from(wall, 0.9, -0.48, 3.1)], [5.4, from(wall, 0.2, 6.4, 3.6)], [6.4, from(wall, 0.2, 6.9, 3.6)]],
        subject: (t) => {
          const k = Math.min(1, Math.max(0, (t - 1.3) / 3.5));
          const s = (k * k * (3 - 2 * k)) ** 3;
          return { x: near.x + (far.x - near.x) * s, y: near.y + (far.y - near.y) * s, z: near.z + (far.z - near.z) * s };
        },
      },
    },
  };
}
