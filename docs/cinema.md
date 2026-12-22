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

**The last cut** follows the clock of the sound card: black when the second click leaves the loudspeaker. Without sound it follows the film clock. Measured in the game three times: black is set between 17 ms before and 10 ms after the click; a frame then needs about 17 ms to reach the screen.

**No third person in the helicopter.** 4,112 names, the pilot and the runner make 4,114.

## Check

```sh
npx vitest run tests/cinema
node tools/cinema.mjs --seq intro --shot 5,8 --n 6 --out build/cinema/frames     # frames at exact times; --help
node tools/cinema-play.mjs [--skip 20]                                         # the intro in the real game, hand-over measured
node tools/cinema-check.mjs [--calm]                                           # every film in the real game: skips, restart, last cut, failure once
node tools/shot.mjs --scene cinema --param seq=extraction --video 41 --sheet 16
```

## Verdict

From videos looked at as frame sheets, 2026-12-23, on the exported city. One sheet per film: `docs/evidence/cinema/`.

| Shot | State |
|------|-------|
| 1 wall and shirt | Good. The shirt is a plain shape without collar or buttons. |
| 2 cafe | Good from above. The phone is readable as lit, not as text. |
| 3 house door | Ringing reads. The door on its chain opens only 17 cm and is easy to miss. |
| 4 coaches | Strong. The orange is a few pixels, seen when he bites. |
| 5 film can | Strong: label, wired glass, smoke on "boiler". Half a second without hands before the cut, under the zip. |
| 6 to 8 stair and door | Lift card, radio and speaker read. The first flights are mostly bare wall. |
| 9 and 10 roof | Good, but the picture rests for eight seconds under the handler's words. |
| Extraction | The strongest. The pilot reads the can in one picture with it. No glove, as his model has none. Hands look a little lilac in the cabin. |
| Turn | The belly shows over the hospital. The machine is small at the play angle, and the dot is a spark. |
| Failure | Reads. |

## Not done

- Nobody has heard any of it, or watched it on a screen in real time.
- Light: the bake was still running. Look again at the Annex stair, the house door and the cabin afterwards.
- `course.json` still names a stand-in start and landing site, and a restart drops the runner there without a roof. The turn was staged by hand at the real hospital, and the extraction at the real tower only in the cutting room.
- Portrait and ultrawide windows, and runners other than Inês, were not checked.
