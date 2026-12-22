/** The films of the game. `src/game/game.ts` loads this file and plays what is registered here. */
import { OVERLAYS, SEQUENCES } from '../game/stage';
import { extraction } from './extraction';
import { failure } from './failure';
import { intro } from './intro';
import { turn } from './turn';

SEQUENCES.intro = intro;
SEQUENCES.extraction = extraction;
OVERLAYS.turn = turn;
SEQUENCES.failure = failure;
