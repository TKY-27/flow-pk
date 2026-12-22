/** The introduction: ten shots, cut to the voices. docs/story/script.md says what each has to tell, docs/cinema.md how. */
import type { Set } from '../game/stage';
import { HeroLoader } from '../props/hero';
import { beatsOf } from './annex';
import { Clock } from './clock';
import { Door } from './door';
import { Film, type Script, type Shot } from './film';
import { loadLines, loadPlaces } from './files';
import { records } from './records';
import { street } from './street';
import { washing } from './wall';

let leaf: Promise<Door> | null = null;

async function make(set: Set): Promise<Script> {
  const [{ places, doors }, lines] = await Promise.all([loadPlaces(), loadLines()]);
  const clock = new Clock(lines, 'intro');
  const notice = clock.at('intro.01');
  // The two thoughts of the notice end where the pictures change.
  const [first, second] = lines.lines.find((l) => l.id === 'intro.01')!.cues as [[number, number], [number, number]];

  // 1. The wall. A gust comes round the house once.
  const wall = await washing(places.wall, [[0, 1], [1.4, 1.2], [2.1, 3.6], [2.7, 3.9], [3.6, 1.6], [4.6, 1.2]]);
  const shots: Shot[] = [{ ...wall.shot, name: '1', at: 0, black: 0.7 }];

  // 2 to 4. The city goes along with it.
  const [roof, home] = ['roof', 'street'].map((kind) => doors.find((d) => d.kind === kind));
  if (!roof || !home) throw new Error('The city has no doors for this film');
  const loader = new HeroLoader(set.flow);
  const house = await Door.load(home);
  shots.push(...(await street(set, loader, places, house, { cafe: notice + first[1] - 0.05, door: notice + second[1], coaches: clock.at('intro.02') - 0.45 })));

  // 5 to 10. The runner.
  const beats = beatsOf(clock);
  // The leaf stays where the runner leaves it, for every run that follows.
  const door = await (leaf ??= Door.load(roof));
  set.flow.dynamic.add(door.object);
  const last = await records(set, loader, places, beats, door, {
    begin: clock.at('intro.03') - 0.9, boiler: clock.word('intro.03', 'boiler', 0.3), names: clock.at('intro.04'), dry: clock.word('intro.04', 'keep', 0.72),
  });
  shots.push(...last.shots);

  return {
    me: set.me,
    shots,
    moments: [{ at: 0, run: () => set.dialogue('intro') }, ...last.moments, { at: beats.go, run: () => set.end() }],
    skip: { to: clock.at('intro.11'), run: () => {
      last.comeOut(clock.at('intro.11'));
      set.dialogue('intro', 'intro.11');
    } },
    finish: () => {
      last.takeOverOnce();
      last.release();
    },
  };
}

export const intro = (): Film => new Film('intro', make, true);
