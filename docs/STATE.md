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

## Resume order (2026-12-22, 21:35)

All agents stopped on the account's five-hour usage limit at about 20:00. Nine at full effort used it up in three and a half hours, so at most five run at once. Loose work is in the `wip(...)` commits 005cc29 to 982d136.

1. Running: city (seven rule fixes from G1), city props lead (vehicles, plants, laundry, site), render engineer 2 (interiors, shade, shimmer), body, hero props, voice, pursuit engineer 2.
2. Next as slots free up, at most seven at once: materials pass 2 (neutral white base, interior finishes, copper, rust), people (cloth, skin, variation, G-10), G1 critic round 2, cinema, audio report, integration pass 2 on the full district.
3. Then the G1 and G2 critics with fresh contexts, a pursuit pacing pass on the full city (P-1 to P-4), and a second materials pass.

## Status

| Track | State | Evidence |
|-------|-------|----------|
| Wave 1 delegates (Opus 5.6, launched 2026-12-22) | running: visual reference, motion standard, render, movement, materials, city, characters, narrative and voice, audio. Next wave after these report: animation and first-person body, pursuit and combat, interface, cinema, slice critics. | `python3 -I tools/agents.py` |
| Motion standard | done, accepted by producer. Default head motion is the `comfortable` profile; `authentic` and `motion_safe` are options. | `docs/reference/motion-standard.md` |
| Visual standard | done, accepted by producer. Metrics catch gross errors only; the 25 ranked cues decide. Red in `compare.py` means look, not fail. | `docs/reference/visual-standard.md`, `tools/reference/compare.py` |
| Movement | second pass done, 93 tests re-run by producer. Open: MV-4, MV-5 (S3). Not proven: 10,000 fuzzed seconds on the final controller (1,000 done), bot speed on the slice unchanged, no human has played it. | `docs/movement.md` |
| Pursuit and combat | done for a first game: five opponent kinds, squads, director, ragdolls, scoring, all in simulation. Open P-1 to P-4. Needs the full-city navigation file, compressed, and a pacing pass at 10-15 min. | `docs/pursuit.md`, `docs/evidence/pursuit/` |
| Materials | library complete: 40 surfaces, detail layers, decals, signs. Weak: copper, leaf cards, pine bark. 13 surfaces judged only in a previewer. | `docs/materials.md` |
| Gate G1, environment | **REJECTED** in round 1 (three S1, eight S2). District production is on hold until the rules are fixed on the slice; then one export, one bake, a second fresh critic. | `docs/evidence/critique/g1-round1.md` |
| Frame rate | proven tool (`--prove` passes). 1080p High: city views p95 6.4-14.0 ms, bot run p95 12.5 ms. | `docs/evidence/render/perf-city-and-game.txt` |
| Characters | eleven on one 67-joint skeleton, licences recorded. Weak: faces within 1.5 m (CH-1), hair, shoulders. Player options that need the user: Digital Reality Lab consent, MetaHuman account, Sketchfab sign-in. | `docs/characters.md`, `docs/evidence/characters/` |
| Cinema | assigned (port 5179) | `docs/cinema.md` when it appears |
| Hero props | assigned: helicopter, handgun, drone, radio, film can, coaches | `docs/props.md` when it appears |
| Integration | first playable complete: title to score on a 360 m stand-in course, 40 of 63 bot runs finish. Ranked list of twenty in `docs/DEFECTS.md` steers the next wave. Budget overruns: 81 of 60 MB first load, 229 of 220 MB total. | `docs/game.md`, `docs/evidence/game/` |
| Animation | first full pass done; sprint cycle strong, first-person vaults too empty. Merged with movement under one body engineer (port 5172). | `docs/animation.md`, `docs/evidence/animation/` |
| Cloth, skin, eyes, hair | assigned (port 5175) | `docs/characters.md` |
| Waiting for the user | One-line change to `Body.plan` in `src/sim/body.ts` (keep a limb's earliest announced contact). Auto mode refused it to the animation lead. Do not make it by another route. | animation report, 2026-12-22 |
| Interface | built over a mock, direction "Levels" approved. Not connected to a game. Open: title over the real city, native review of Japanese and Chinese. | `docs/interface.md`, `docs/evidence/interface/` |
| Scaffold and harness | working; `tools/perf.mjs` reads GPU timestamps; captures use private Vite caches | smoke test, 2026-12-22 |

## Known constraints

- The GitHub repository `TKY-27/flow-pk` is public and unrelated to this checkout. Do not push there.
- No paid services. No accounts beyond what is already signed in.
