# Development state

Updated by the executive producer at every milestone. Read this first after a context loss.

## Phase plan

1. **Foundations** (current): references and measured standards, renderer, movement, geometry kernel and city slice, materials, characters, audio.
2. **Vertical slice gate** (G1 and G2): one block of Alvar with real movement, judged by fresh critics with authority to reject.
3. **Production**: full city, pursuit and combat, narrative and cinematics, interface and localisation, tutorials, score.
4. **Integration and critique loops** (G3, G4), optimisation.
5. **Release gate** (G5), Cloudflare packaging, final audit.

## Slice

Region x 380-540, y 180-340 in pipeline space: residential superblock roofs and lanes, an office building with an enterable stair core and floor, a piece of the Linha 2 viaduct, and the edge of Obra 17. Beyond it, backdrop massing to the horizon.

## Port assignments

| Role | Port |
|------|------|
| producer | 5170 |
| render | 5171 |
| movement | 5172 |
| city | 5173 |
| materials | 5174 |
| characters | 5175 |
| audio | 5176 |
| hero props | 5177 (pursuit is idle) |
| interface | 5178 |
| animation | 5178 (interface is idle) |
| integration | 5187 |
| cinema | 5179 |
| narrative and voice | 5186 |
| critics | 5180-5185 |

## Latest (2026-12-24): hands, a second view, words that can be read

Decisions 71 to 73. Hands come into the picture at a run; V changes to a camera behind the shoulder (`src/game/view/chase.ts`); prompts and distances stand on plates. High at 1080p over 8 s of a bot's run, one measurement each: GPU p95 12.8 ms in first person, 15.1 ms from behind. Pictures: `docs/evidence/game/views.jpg`. Not done: nobody has played it, a real gamepad was not tried, VW-1. Not published.

## Now (2026-12-23, evening): reworked after the first person played it

What that person said, and what was done (decisions 66 to 70, defects U-1 to U-6):

| Said | Done |
|---|---|
| Cannot jump to the house next door; no idea where to go | Leaps off parapets fit the gap (`tests/sim/gaps.mjs`); red arrows along the way (`src/game/view/guide.ts`); a run starts looking along them |
| Too many controls; stealing guns is not wanted | Move, look, Space, Shift, left button. Disarming, aiming, reloading, dropping, sprint key and look behind are gone |
| Blurred far away, z-fighting | At most 3 M output pixels, High instead of Medium on a laptop, finer levels twice as far; one fixed order for surfaces in one plane |
| People wobble like liquid, move strangely | Calm cloth, joints held to a person's speed |
| The sea shows through | The camera stays on the body's side of walls and floors, higher limits in the north and east, falls end at the water |

A deadly fall now sets the runner back for a third of the health; the failure film can be left with one press of R; the intro plays once.

Not done: nobody has played this version; the balance of the hunt was not measured again with the new jumps, punches and set-backs (it will be easier); `nav.bin` keeps the ways proved with the old jumps (94 % of a sample of 1,200 hold at one try with the new ones) plus new leaps round the start. `node src/sim/nav/bake.mjs --city --more` adds the rest of the city, best on an idle machine, then `node tools/play/course.mjs`.

Published on 2026-12-23 at <https://flow-pk.pages.dev>. Every push to `main` publishes it (`docs/release.md`).

If work goes on, in this order: what players say about this version; the balance; the leaps of the whole city; the sound of whole runs (AU-5); AN-5 (knees and shoes in view); HP-1 (rotor shadow).

Not in the folder any more, rebuilt when needed: `public/assets/block`, the test world of the scenes hero, ui and anim (`pipeline/bake/run.sh`). `build/` keeps only what makes rebuilding quick; it can be deleted.

## Status

| Track | State | Evidence |
|-------|-------|----------|
| Wave 1 delegates (Opus 5.6, launched 2026-12-22) | running: visual reference, motion standard, render, movement, materials, city, characters, narrative and voice, audio. Next wave after these report: animation and first-person body, pursuit and combat, interface, cinema, slice critics. | `python3 -I tools/agents.py` |
| Motion standard | done, accepted by producer. Default head motion is the `comfortable` profile; `authentic` and `motion_safe` are options. | `docs/reference/motion-standard.md` |
| Visual standard | done, accepted by producer. Metrics catch gross errors only; the 25 ranked cues decide. Red in `compare.py` means look, not fail. | `docs/reference/visual-standard.md`, `tools/reference/compare.py` |
| Movement and body | closed. Wall climbs answered 95-97 % (was 37), hangs that lead somewhere 97-99 % (was 18), skilled bot above 4 m/s 70 % (was 62). Left: MV-6, AN-5. | `docs/movement.md`, `docs/animation.md` |
| Pursuit and combat | closed. Balanced on the finished city: good bots finish 83-92 % on Easy, 58-67 % on Normal, 42-50 % on Hard (target a third). Open street, railway, roofs and mole each have their own rules. Left: nobody has played it, novices never finish Normal. | `docs/pursuit.md`, `docs/evidence/pursuit/people/` |
| Materials | library complete: 40 surfaces, detail layers, decals, signs. Weak: copper, leaf cards, pine bark. 13 surfaces judged only in a previewer. | `docs/materials.md` |
| Gate G1, environment | **REJECTED** in round 1 (three S1, eight S2). District production is on hold until the rules are fixed on the slice; then one export, one bake, a second fresh critic. | `docs/evidence/critique/g1-round1.md` |
| Renderer | second pass done: 60,000 prop copies, 303 MB static memory, neutral whites (b* 3.9), rooms, depth of field, R-10 closed. 1080p High GPU p95: game 13.1-13.7 ms, city views up to 15.7 ms. No late frames at 60 Hz after the first 5 s. Open: R-7 true blacks, office lamps, plain far houses. | `docs/evidence/render/perf-second-pass.txt` |
| Characters | eleven on one 67-joint skeleton, licences recorded. Weak: faces within 1.5 m (CH-1), hair, shoulders. Player options that need the user: Digital Reality Lab consent, MetaHuman account, Sketchfab sign-in. | `docs/characters.md`, `docs/evidence/characters/` |
| Cinema | assigned (port 5179) | `docs/cinema.md` when it appears |
| Story and voice | complete: 234 lines in the game, four subtitle languages, 3.4 MB. Never heard by a person; Portuguese names, Japanese and Chinese unchecked by natives. G-12 to re-measure on the full course. | `docs/story/voice.md`, `docs/evidence/voice/` |
| City props | rebuilt: 124 props, 20 MB. Vehicles, plants, roof machines, laundry, site. Placement of chute, netting, pipe curbs is with the city lead. | `docs/city/props.md`, `docs/evidence/city-props/` |
| Hero props | done: 24 models, 24.8 MB. Film can, cabin and handgun hold close-ups. Not yet in play. Open: HP-1 rotor shadow, HP-2 cabin lining, HP-3 pane sorting. | `docs/props.md`, `docs/evidence/props/` |
| Release | builds and plays under `wrangler dev`, 282 MB, 61 MB and 8.9 s before play. To be rebuilt after the last balance commit. Deployed to Cloudflare Pages, <https://flow-pk.pages.dev>. | `docs/release.md` |
| Balance | Hard is too hard: no bot escaped, few quiet spells. Tune on the real course. | `docs/pursuit.md` |
| Integration | first playable complete: title to score on a 360 m stand-in course, 40 of 63 bot runs finish. Ranked list of twenty in `docs/DEFECTS.md` steers the next wave. Budget overruns: 81 of 60 MB first load, 229 of 220 MB total. | `docs/game.md`, `docs/evidence/game/` |
| People | closed. Seventeen characters with moving clothes, new skin, eyes and hair. Cost of skin and hair unmeasured; measure in the final run. | `docs/characters.md` |
| Interface | built over a mock, direction "Levels" approved. Not connected to a game. Open: title over the real city, native review of Japanese and Chinese. | `docs/interface.md`, `docs/evidence/interface/` |
| Scaffold and harness | working; `tools/perf.mjs` reads GPU timestamps; captures use private Vite caches | smoke test, 2026-12-22 |

## Known constraints

- Public GitHub repository: `TKY-27/flow-pk`, under MITNC-1.0 (`LICENSE`, `THIRD_PARTY_NOTICES.md`). Its history begins with one commit made from this checkout, whose own history stays local: never push local `main` directly. Push only when the user asks.
- No paid services. No accounts beyond what is already signed in.
