/** The introduction: ten shots, cut to the voices. docs/story/script.md says what each has to tell, docs/cinema.md how. */
import type { Set } from '../game/stage';
import { Clock } from './clock';
import { Film, type Script, type Shot } from './film';
import { from, loadPlaces } from './places';
import { loadLines } from './lines';
import { Shirt } from './shirt';

async function make(set: Set): Promise<Script> {
  const [places, lines] = await Promise.all([loadPlaces(), loadLines()]);
  const clock = new Clock(lines, 'intro');
  const notice = clock.at('intro.01');

  // 1. The wall. The sun rakes over it from the right; a gust comes round the house once.
  const { wall } = places;
  const line = from(wall, 0, 0, 0.36);
  const shirt = new Shirt(line, { x: 0, y: 0, z: -1 }, { x: -1, y: 0, z: 0 }, 0.36, { x: 0.35, y: 0, z: -0.94 }, [[0, 1], [1.3, 1.2], [1.9, 6.5], [2.5, 7], [3.2, 2.2], [4, 1.4]]);

  const shots: Shot[] = [
    {
      name: '1', at: 0, acts: [shirt],
      take: {
        rig: 'jib', lens: 35, seed: 11, stop: 8,
        place: [[0, from(wall, 0.9, -0.5, 3.1)], [1.6, from(wall, 0.9, -0.48, 3.1)], [6.4, from(wall, 0.2, 4.4, 3.6)]],
        // First the shirt, then over the parapet towards the harbour.
        subject: (t) => {
          const k = Math.min(1, Math.max(0, (t - 1.7) / 3.6));
          const s = k * k * (3 - 2 * k);
          const a = from(wall, 0.25, -0.3, 0.2);
          const b = { x: wall.pos.x + 60, y: wall.pos.y - 1.5, z: wall.pos.z + 48 };
          return { x: a.x + (b.x - a.x) * s ** 3, y: a.y + (b.y - a.y) * s ** 3, z: a.z + (b.z - a.z) * s ** 3 };
        },
        exposure: [[0, -16], [0.98, -16], [1, 0]],
      },
    },
    {
      name: '2', at: notice + 4.0,
      take: { rig: 'shoulder', lens: 50, seed: 22, place: places.cisterna_high.pos, subject: from(places.cisterna_table, 0, 0.75, 0), frame: { x: 0.1, y: -0.12 } },
    },
    {
      name: '3', at: notice + 7.05,
      take: { rig: 'shoulder', lens: 50, seed: 33, place: from(places.amoras_door, -4.2, 1.55, 8.5), subject: from(places.amoras_door, 0, 1.35, 0.6), frame: { x: 0.15, y: -0.05 } },
    },
    {
      name: '4', at: clock.at('intro.02') - 0.35,
      take: { rig: 'sticks', lens: 135, seed: 44, place: from(places.coaches_view, 0, 1.55, 0), subject: from(places.coaches, 0, 1.4, 60), frame: { x: 0.1, y: -0.1 } },
    },
  ];
  return {
    shots,
    moments: [{ at: 0, run: () => set.dialogue('intro') }],
    cue: (name) => {
      if (name === 'control') set.end();
    },
  };
}

export const intro = (): Film => new Film('intro', make);
