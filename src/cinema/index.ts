/** The films of the game. `src/game/game.ts` loads this file and plays what is registered here. */
import { SEQUENCES } from '../game/stage';
import { extraction } from './extraction';
import { failure } from './failure';
import { intro } from './intro';

SEQUENCES.intro = intro;
SEQUENCES.extraction = extraction;
SEQUENCES.failure = failure;
