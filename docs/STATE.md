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

## Now (2026-12-23)

Direction changed by the user: fewer agents, brisk work without cut corners, realistic and fun, no review loops (`CLAUDE.md`, `docs/FUN.md`, `docs/QUALITY.md`).

1. Movement is final (1d09062) and closed. Light of the whole city is in (95eaa64).
2. **CV-17, S1**: 1649 m of party walls are missing outside the first block (one rule in `house.py`). City lead: fix, `tools/play/holes.mjs` at 0, a real border, `reviewArea` over the whole district (until now all random views came from the first block only, so nobody saw the rest), 40 views at full size, export to `build/world-next`, light. Body engineer: short map rebuild after it. Copying `build/world-next` over `public/assets/world` needs the user's approval, was refused by auto mode, and is on hold until this is done.
3. First bots on the real course: Easy 8 of 9, Normal 6 of 9, Hard 1 of 7 finish, about 8 min. Street and railway deck are quicker than roofs, which is wrong for this game: the pursuit engineer makes them costly through the hunt (round-up day), lengthens the time after the turn and tunes the mole. Body engineer: full map with the final controller (8bb3511).
   Then: swap after approval, frame times with the full city, load (about 10 MB to win back), production build.
4. The usage limit resets every five hours; loose work must be committed often.

## Status

| Track | State | Evidence |
|-------|-------|----------|
| Wave 1 delegates (Opus 5.6, launched 2026-12-22) | running: visual reference, motion standard, render, movement, materials, city, characters, narrative and voice, audio. Next wave after these report: animation and first-person body, pursuit and combat, interface, cinema, slice critics. | `python3 -I tools/agents.py` |
| Motion standard | done, accepted by producer. Default head motion is the `comfortable` profile; `authentic` and `motion_safe` are options. | `docs/reference/motion-standard.md` |
| Visual standard | done, accepted by producer. Metrics catch gross errors only; the 25 ranked cues decide. Red in `compare.py` means look, not fail. | `docs/reference/visual-standard.md`, `tools/reference/compare.py` |
| Movement and body | closed. Wall climbs answered 95-97 % (was 37), hangs that lead somewhere 97-99 % (was 18), skilled bot above 4 m/s 70 % (was 62). Left: MV-6, AN-5. | `docs/movement.md`, `docs/animation.md` |
| Pursuit and combat | second pass done: a pursuer is readable in the picture 19/37/41 % of a run (was 1/4/4), holds are visible and dangerous on Normal and Hard. Open: quiet on Hard, skill on Normal, parallel runners rare. Pacing at 10-15 min waits for the district. | `docs/pursuit.md`, `docs/evidence/pursuit/people/` |
| Materials | library complete: 40 surfaces, detail layers, decals, signs. Weak: copper, leaf cards, pine bark. 13 surfaces judged only in a previewer. | `docs/materials.md` |
| Gate G1, environment | **REJECTED** in round 1 (three S1, eight S2). District production is on hold until the rules are fixed on the slice; then one export, one bake, a second fresh critic. | `docs/evidence/critique/g1-round1.md` |
| Renderer | second pass done: 60,000 prop copies, 303 MB static memory, neutral whites (b* 3.9), rooms, depth of field, R-10 closed. 1080p High GPU p95: game 13.1-13.7 ms, city views up to 15.7 ms. No late frames at 60 Hz after the first 5 s. Open: R-7 true blacks, office lamps, plain far houses. | `docs/evidence/render/perf-second-pass.txt` |
| Characters | eleven on one 67-joint skeleton, licences recorded. Weak: faces within 1.5 m (CH-1), hair, shoulders. Player options that need the user: Digital Reality Lab consent, MetaHuman account, Sketchfab sign-in. | `docs/characters.md`, `docs/evidence/characters/` |
| Cinema | assigned (port 5179) | `docs/cinema.md` when it appears |
| Story and voice | complete: 234 lines in the game, four subtitle languages, 3.4 MB. Never heard by a person; Portuguese names, Japanese and Chinese unchecked by natives. G-12 to re-measure on the full course. | `docs/story/voice.md`, `docs/evidence/voice/` |
| City props | rebuilt: 124 props, 20 MB. Vehicles, plants, roof machines, laundry, site. Placement of chute, netting, pipe curbs is with the city lead. | `docs/city/props.md`, `docs/evidence/city-props/` |
| Hero props | done: 24 models, 24.8 MB. Film can, cabin and handgun hold close-ups. Not yet in play. Open: HP-1 rotor shadow, HP-2 cabin lining, HP-3 pane sorting. | `docs/props.md`, `docs/evidence/props/` |
| Release | builds and runs under `wrangler dev`; 271 MB in total, title after 7.6 s, ready after 12.8 s at 100 Mbit/s. Chrome and WebKit play. Not deployed. Needs from the user: production address, Cloudflare login. | `docs/release.md` |
| Balance | Hard is too hard: no bot escaped, few quiet spells. Tune on the real course. | `docs/pursuit.md` |
| Integration | first playable complete: title to score on a 360 m stand-in course, 40 of 63 bot runs finish. Ranked list of twenty in `docs/DEFECTS.md` steers the next wave. Budget overruns: 81 of 60 MB first load, 229 of 220 MB total. | `docs/game.md`, `docs/evidence/game/` |
| People | closed. Seventeen characters with moving clothes, new skin, eyes and hair. Cost of skin and hair unmeasured; measure in the final run. | `docs/characters.md` |
| Interface | built over a mock, direction "Levels" approved. Not connected to a game. Open: title over the real city, native review of Japanese and Chinese. | `docs/interface.md`, `docs/evidence/interface/` |
| Scaffold and harness | working; `tools/perf.mjs` reads GPU timestamps; captures use private Vite caches | smoke test, 2026-12-22 |

## Known constraints

- The GitHub repository `TKY-27/flow-pk` is public and unrelated to this checkout. Do not push there.
- No paid services. No accounts beyond what is already signed in.
