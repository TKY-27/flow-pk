# Quality gates

A gate passes on evidence a stranger can re-run. The author saying it looks good is not evidence. Verdicts are PASS, FAIL or INCONCLUSIVE, and INCONCLUSIVE is not a pass.

**Changed by the user on 2026-12-23.** The bar is "on par with existing parkour games and parkour videos", realistic and fun. A gate closes when no severity 1 defect is left and the small items have had one sweep. There are no further rounds of independent critics; round 1 of G1 and G2 supplied the lists. `docs/FUN.md` adds the checks for play.

## Standing rules

1. Judge from the running game in Chrome, not from Blender previews.
2. Every visual review includes viewpoints chosen at random (`tools/shot.mjs --random N --seed S`), never only the author's favourites.
3. Compare side by side with photographs in `reference/media/` and name the specific cue that breaks the illusion.
4. Report the number, the command, the resolution and the machine state. Performance numbers are taken under the GPU lock.
5. Never edit a threshold to pass. Propose the change in `docs/DECISIONS.md`.
6. Open defects live in `docs/DEFECTS.md` with an id, a severity (S1 breaks play or illusion, S2 noticeable, S3 polish), a repro command and an owner.

## G1 Environment slice

- 20 random viewpoints. A fresh critic with reference photos finds no S1 and at most three S2.
- White planes hold tone. Clipped sunlit wall covers under 2% of the frame, and shade keeps readable detail.
- No visible texture repeat within 30 m on any surface. No Z-fighting, light leaks, LOD pops or shimmer from a moving camera.
- 60 fps at 1920x1080 output on the M5, High preset, p95 frame under 16.6 ms.

## G2 Movement slice

- Every verb works on arbitrary geometry, proven on a randomised gym the controller has never seen.
- Position never jumps. Per-tick displacement stays within speed x dt plus 1 cm over 10,000 fuzzed seconds. No tunnelling, no stuck state over 1 s.
- The same input at 30, 60, 120 and 144 Hz display rates ends within 5 cm after a 60 s recording.
- Planted feet slide under 2 cm. Hands on contacts stay within 2 cm.
- Head motion spectrum and take-off and landing timing sit inside the ranges measured from real POV footage in `docs/reference/`.

## G3 City

- Every rooftop region is reachable. At least three distinct rooftop-dominant routes lead from the start to each landing site with no forced street travel, proven by an automated traversal graph and driven by bots.
- Every building has a stated purpose in the city plan and a way in, up or past.
- Collision matches the visible surface within 3 cm on anything a hand or foot can touch.

## G4 Complete game

- Full runs completed by bots and by agents playing from screenshots, on all difficulties, across 20 seeds. Median successful run 10-15 min.
- Four languages complete, no overflow, no missing glyphs. Keyboard, controller, reduced motion and subtitles verified.
- No console errors over a full run. JS heap and GPU memory stable over three restarts.
- First playable frame under 15 s on 100 Mbit/s with a cold cache.

## G5 Release

- Two independent critics with no prior context, asked to find reasons to reject, find no S1 and no unlisted S2.
