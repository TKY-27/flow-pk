# Interface

Owner: interface lead. Code: `src/ui/`, `src/scenes/ui.ts`, `tools/ui/`, `tests/ui/`, `public/assets/ui/`, `public/assets/fonts/`.
The loading picture and the wordmark live in `index.html`, so they are painted before any script.

## The idea: levels

The handler is a retired building inspector. The interface speaks her drawing language, because this game is about height.

- **The level mark**, a triangle standing on a line, is how an architect writes the height of a floor. It marks the landing
  roof in the world, the chosen line on a sheet, how far loading has got, the handle of every slider and the moments of a run.
- **The plan is cut at the runner's height.** White is a roof you can run onto. Hatched is a wall. Grey falls away below.
- **A finished run is a long section**: the real city, cut along the route, lanes included, with a level at every moment worth naming.
- **A chosen line is a floor.** It runs past the edge of the sheet and out over the city, with the mark on its end.
- The wordmark is a jump: FLOW stands on one roof, PK has landed on a lower one.

Sheets are enamel white (#e8eaec) with ink (#12181c). They are as bright as the city, so coming back to the run does not blind.
**Red (#e4002b) means the place you are going to and the way there, and nothing else**: marker, arrows on the roofs, chosen line, progress. The route is drawn in ink.
Type is Archivo with Noto Sans JP, SC and TC, sentence case, two weights.

### Directions tried

Boards over a frame of our own renderer: `docs/evidence/interface/direction-{a,b,c}.jpg`.

| Direction | Verdict |
|---|---|
| A. Levels: survey and section notation | **Chosen.** The notation carries information in every place it appears, and it belongs to a character |
| B. Standing letters: type planted on the architecture, after *Panic Room* and *North by Northwest* | Best single still. Breaks when camera, language or building changes; needs drop shadows; the HUD shouts. The cinema track could use it for a title |
| C. Reader: the census microfilm, negative image, numbered frames | Competent and interchangeable with other archive interfaces. Turns the daylight off and invents numbers for decoration |

Studied from images in `reference/media/ui/` (not committed): British Rail, Aicher's Munich signs, Lisbon street plates, Taipei metro
signs, microfilm and census cards, the two title sequences above, and 131 store screenshots of 16 games. *Cairn*'s attempt lines on the wall
are the precedent for the run drawing. *Mirror's Edge* was studied to stay away from: no blue-white gradient panels, no red route in the menus (in the world there is one now, decision 68).

## Contract

`src/ui/contract.ts` is the whole boundary. The game builds `new FlowUi(host, document.body)`, calls `frame()` once per displayed frame
and `event()` when something happens, and receives `UiCommand`s through `host.send`. While `ui.modal` is true the game must not steer.

What the interface does by itself: pause key, hold to skip, hold to restart, restart after death, settings and best runs in
`localStorage` (`flowpk.settings`, `flowpk.runs`, each with a version), device detection for key glyphs, reading time of subtitles.

What `src/game` must do:

| Command | Expected |
|---|---|
| `start`, `restart` | Sent when the wall covers the picture. Reset the run, then send `run-started`. The wall lifts on that event. Keep it under 0.4 s |
| `pause` | Stop the clock, release pointer lock, then send `paused`. Also send `paused` when pointer lock or window focus is lost |
| `skip` | End the cinematic, then send `cinematic: false`, or `run-started` |
| `settings` | Apply at once. `assistance` selects `ASSIST`; `motionBlur` 50 is shutter 1/160 and 100 is 1/80; `cameraShake`, volumes are 0..100; `exposure` is stops of `exposureBias`; `headMotion` `safe` is `motion_safe` |
| `show-runner` | Frame the runner in the part of the screen right of the sheet (from 600 design units), null returns to the city |

`host.project` must include the lens distortion, or the marker drifts off its roof near the edges. `stickResponse` in `screens.ts` is the
curve drawn in the settings; the input code must use the same function. `RunResult.route` at one sample per second is enough.
`frame.pursuers` should hold only those the runner could know about; the map does not hide anything.
Numbers in the difficulty screen come from `host.difficulties`, never from the text.

## Files

| File | Holds |
|---|---|
| `index.ts` | phases, screen stack, choice, holds, wall |
| `screens.ts` | every sheet |
| `rows.ts` | the three kinds of line: action, choice, range |
| `hud.ts` | marker, map, subtitles, prompts, condition, rounds |
| `map.ts`, `drawing.ts` | roofs, levels, section; run drawings |
| `boot.ts` | loading and failure screen |
| `nav.ts`, `glyphs.ts`, `bindings.ts` | keys and pads, their pictures, their assignment |
| `settings.ts`, `runs.ts` | defaults, limits, validation, storage |
| `i18n/` | one table per language, keys typed by English |
| `credits.ts` | third-party work; every track adds its own line |

## Working on it

```
pnpm dev --port 5178
http://127.0.0.1:5178/?scene=ui&screen=score&lang=ja&bg=still     # all options: top of src/scenes/ui.ts
node tools/ui/review.mjs --port 5178 --screens score --langs ja   # pictures, overflow, overlaps, small text and targets
node tools/ui/play.mjs --port 5178                                # real keys, reload, pretended gamepad
node tools/ui/motion.mjs --port 5178 --keys ArrowDown             # one movement at exact times
tools/gpu-lock.sh node tools/ui/cost.mjs --port 5178              # what the HUD costs
uv run --project pipeline python tools/ui/map.py                  # after a change to the city plan; prints the skyline for index.html
uv run --project pipeline --with brotli python tools/ui/fonts.py  # after any change to text, dialogue or papers
```

Vite 8.4 allows one dev server per dependency cache. If another agent has one, use a config that sets its own `cacheDir`
(and `server.hmr: false`, or other agents' edits reload the page in the middle of a picture). For the same reason
`tools/shot.mjs` and `tools/perf.mjs` without `--port` fail while any dev server is running.

`pnpm test` fails if a language lacks a slot or a shipped font lacks a character of the interface, the dialogue or the papers.

## Rules

- `--u` is one pixel at 1920x1080. Everything is sized in it. It never falls below 0.8, so 1280x720 is laid out as 1600x900.
- Only `transform`, `opacity` and `clip-path` move. In within 0.15 s, settled within 0.6 s. Reduced motion turns all of it off.
- HUD items stay inside a 2:1 frame on wide screens, near where the eyes are.
- White text in the world has a tight dark edge, not a wide blur. The city is white. Prompts and the distance stand on a plate (`--plate`), because an edge alone is lost on a sunlit roof.
- Colour never carries meaning alone: pursuers are ▲ above, ▼ below, ● level, solid while they see you.
- Two short strokes before a name mean radio: the runner's two clicks.
- The handler has no name in the subtitles (decision 9).
- Ten actions, four of them directions: Space up, Shift down, left button hands, V for the other view, R and Escape. Before adding another, read decision 66. Not on Ctrl: Ctrl+W closes the tab in every browser.

## Left out on purpose

A momentum meter: speed is already in the picture, the breath and the wind, and a gauge would pull the eyes off the next edge.
The crosshair is one dot, there only while there is a gun (`.aim`). An option to hide the HUD: nobody asked for it.

## Measured

M5, headless Chrome, 2026-12-22, machine shared with other agents (load average 15 to 35), so times are upper bounds.

| What | Result | Command |
|---|---|---|
| Screens | 27 screen states x 4 languages x 3 sizes, 324 pictures, no overflow, overlap, text under 12.5 px or target under 24 px | `review.mjs` |
| Death to control, wall past the middle of the picture | 249 to 728 ms, with an invented reset of 40 ms | `play.mjs` |
| First paint, dev server | 196 to 1300 ms, always before the interface module had arrived | `play.mjs` |
| Fonts | 34 KB Latin, plus 188 (ja), 213 (zh-Hans) or 240 KB (zh-Hant) | `fonts.py` |
| Roof map | 46 KB, 10 KB gzipped | `map.py` |
| Frame time over the real renderer, 1920x1080, High, under the GPU lock, two turns each | without the interface p50 7.4 and 7.6 ms, p95 11.9 and 12.4; with it p50 7.6 and 7.6, p95 12.4 and 11.7: no difference beyond the noise | `cost.mjs --seconds 5` |
| HUD update alone, 3000 calls | p95 0.1 ms, p99 0.2 ms (the browser's clock has steps of 0.1); style and layout under 0.01 ms a frame | `cost.mjs` |

The lock kept other GPU jobs away, but the load average was still about 21. The absolute frame times belong to the renderer's test block, not to the city.

## Open

- **No native speaker has read the Japanese or Chinese.** Checked by the author for register and by OpenCC for mixed scripts.
- No person has tested whether the map reads at a glance at a sprint.
- Runner names are placeholders. The live view of the runner waits for the character track.
- Real pads were not tried; the check uses a pretended one. Only Chrome was run. Safari and Edge were not.
- A failed run shows its time but not its drawing, and only runs that got out are kept.
- The long section exaggerates height about six times and does not say so.
- Two rows of an unusually long subtitle in Extra large can reach the prompt above it at 1280x720.
- The credits need the lines of the other tracks and the names of the people.

## HUD sizes (2026-12-23, asked for by the user)

Subtitles are 22 units by default (18, 28 and 36 to choose), without a box unless the player wants one. The map is 156 units. The prompt stands 236 units from the bottom, above the tallest subtitle, and the held key is at the top right. In play the unit shrinks to 0.62 px on small windows; menus stop at 0.8 px.
