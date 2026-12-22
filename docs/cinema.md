# Cinematics

Owner: cinema lead. Code: `src/cinema/`, `src/scenes/cinema.ts`, `tests/cinema/`, `tools/cinema.mjs`, `tools/cinema-play.mjs`, and the contract in `src/game/stage.ts`. The writer's shot list is `docs/story/script.md`.

## What there is

| Film | File | Length | How it runs |
|------|------|--------|-------------|
| Introduction, shots 1 to 10 | `intro.ts`, `wall.ts`, `street.ts`, `records.ts`, `annex.ts` | about 70 s | cut to `lines.json`; every time is taken from the `Clock`, never typed in |
| Turn | `turn.ts` (red dot), `src/game/helicopter.ts` (flight) | 14 s | overlay over live play, `Stage.over('turn')` |
| Extraction | `extraction.ts`, `flight.ts` | 41 s | one take in first person; the picture leads and calls the lines one by one (`TIMES`) |
| Failure ending | `failure.ts` | 20 s | first failed run of a session |

## How it works

- `film.ts`: a film is shots, acts (what moves) and moments (what happens once). Every act is a function of the time in the shot, so `seek` gives the same picture as playing. An act listed in two neighbouring shots goes on through the cut, but its time starts again: keep one take in one shot.
- `operator.ts`: a shot says where to stand, what to keep where in the picture, and the lens. The operator reacts late, ignores small errors, breathes and sways. Worked out before the film, seeded. With reduced motion a shoulder becomes a tripod.
- `people.ts`: walks are recorded on the game's own controller before the film. Hands are keys: place, fingers, palm, shape. `held` and `hang` put things into hands.
- Loading: `Stage.prepare` loads during play; `rehearse` draws everything once, too small to see, because a mesh is missing from the first pictures while its shader builds.
- Places come from `places` and `doors` in world.json. The numbers in `places.ts` are only stand-ins.

**Hand-over.** The runner climbs the Annex stair on a `Player` of its own. At the roof door the run's player takes over that body (`Player.become`), and from there the run is live and driven until the word "Go". Measured in the game at 60 fps, in the frame of the change: head 0.2 to 0.3 cm, pan 0.02 degrees, roll 0.01 degrees, lens 0. Watched and skipped versions end on the same point.

**Skip** lands on shot 9 with lines 11 and 12. A second skip ends the film.

**The last cut** follows the clock of the sound card: black when the second click leaves the loudspeaker. Without sound it follows the film clock.

**No third person in the helicopter.** 4,112 names, the pilot and the runner make 4,114.

## Check

```sh
npx vitest run tests/cinema
node tools/cinema.mjs --seq intro --shot 5,8 --n 6 --out build/cinema/frames     # frames at exact times; --help
node tools/cinema-play.mjs [--skip 20]                                         # the intro in the real game, hand-over measured
node tools/shot.mjs --scene cinema --param seq=extraction --video 41 --sheet 16
```

## Verdict, from stills only

| Shot | State |
|------|-------|
| 1 wall and shirt | Good. The shirt is a plain T-shape without collar or buttons. |
| 2 cafe | Good from above. The phone is readable as lit, not as text. |
| 3 house door | Ringing reads. The door on its chain opens only 17 cm and is easy to miss. |
| 4 coaches | Strong. The orange is small in the picture. |
| 5 film can | Strong: label, wired glass, flue. Smoke was never seen in a still, because stills do not advance particles. |
| 6 to 8 stair and door | Lift card, radio and speaker read. Much bare wall on the stair. |
| 9 and 10 roof | Good. |
| Extraction | The strongest. The pilot's face is mostly turned away. No glove, as his model has none. |
| Turn | Flight checked in numbers, the dot never seen in a render. |
| Failure | Reads. The officer's clothes were being rebuilt when it was shot. |

## Not done

- No film has been watched as a moving picture, and nobody has heard it. Judged from frames, tests and logs.
- The last cut has not been measured against real sound output. The extraction and the failure ending have not been played inside the game, only in the cutting room.
- Lighting of the Annex and the streets was flat or stale; exposure needs another look after the bake.
- Portrait and ultrawide windows, and all runners but Inês, were not checked.
