# G1 critique, round 1

**Overall: REJECT.** Three S1 and eight S2 defects. G1 allows none and three. The rooftops are close; ground, vehicles and interior are not.

Subject: commit `58e8722`, served from a frozen copy because the shared checkout changed during capture. Judged before reading the leads' notes: 44 random views (41 opened at full size), 14 touch views, streets, the office, two bot runs and four camera moves, against `reference/media/visual`.

## Verdict per line

| G1 line | Verdict | Evidence |
|---|---|---|
| No S1, at most three S2 | **REJECT** | Below |
| Whites hold tone, clipping under 2 % | PASS | Worst reachable random view 1.1 % of pixels at 250 or more |
| Shade keeps detail | **REJECT** | Good on two outdoor walls (lit to shade 3.2 and 4.3). A white office wall sits at L* 38 |
| No texture repeat within 30 m | PASS by eye | Membrane, gravel, screed from above. My autocorrelation test was inconclusive |
| No Z-fighting, leaks, pops, shimmer | **REJECT** | Shimmer: G1-6. Holes: G1-1. No pop or Z-fighting seen, in short moves only |
| p95 under 16.6 ms, High, 1080p | INCONCLUSIVE | `--prove` passes on `render-block`. GPU p95 over 16 fixed views is 7.2-15.9 ms; one 18.7 did not repeat. Live run: GPU 15.9, CPU 6.9, but frame interval p95 24.7, with other jobs running (load 13-17) |

## Blind test

Two of 20 frames gave nothing away at first glance: 902-04 (gravel) and 77-03 (tiled parapet). First tell in the others: striped tower (4711-02, 05, 77-09), blue floor under a slab (4711-00, 07), duct, roof and hut sharing one mottle (4711-01, 902-08), laundry in stiff strips (4711-04, 902-06), pipes ending on the roof (4711-10), chute (4711-12), leaves (4711-14), planks printed across posts (4711-18), flat netting (4711-20), holes in a stair (902-01), spotless plant (4711-09), dead window (77-01), faceted tank lid (77-04).

## Defects, by damage to belief

`SHOT` is `node tools/shot.mjs --scene city --size 1600x900`.

**G1-1, S1. The sea shows through the ground.** [Image](g1-1-holes.jpg). Two slits run along Travessa do Tanoeiro, one along Beco da Roupa, and the half-open workshop shutter opens onto waves.
`SHOT --cam 470.5,7.6,-214,0,-0.4` and `SHOT --cam 425.7,8.8,-290,3.1,0`
Collision is closed, so nobody falls. A real channel has a bed, a grate and silt; a real workshop has a floor.

**G1-2, S1. Vehicles are placeholders.** [Image](g1-1-props.jpg). Car glass is assigned `solar_glass`, the photovoltaic panel (`infra.py:199`). The rear is an open hole with body-coloured blocks for lamps. Scooters are four boxes on wheels.
`SHOT --cam 381.9,7.2,-206.2,0.1,-0.2,60` and `SHOT --cam 453.76,9.05,-328.2,-1.509,-0.18`
Real glass shows sky, seats and a dashboard.

**G1-3, S1. The office is weathered like an outside wall and nearly black.** [Image](g1-1-interior.jpg).
`SHOT --settle 400 --cam 494,25.02,-300,-1.2,-0.05`
Rain cannot streak a partition or a column indoors. Real wear there is scuffs at chair height, hand marks at switches and pale patches where furniture stood. White walls should be the brightest thing after the windows. I saw no switches, sockets or exit signs. The plan sends the runner through here.

**G1-4, S2. Stains have no cause.** [Image](g1-1-dirt-services.jpg). On the long facade west of the slice, streaks begin beside and between the sills, at one height per storey. Windows sit almost flush.
`SHOT --cam 380.99,16.93,-229.69,1.606,-0.014`
Water leaves dirt where it drips: under sill ends, slab edges and fixings, as in `white-city/001`. A masonry wall has 0.10-0.25 m reveals.

**G1-5, S2. The white city is beige.** Bright surfaces have median b* 7.1 over the random views and 12-13 in the warm-render streets. Eight comparison photographs run from -2.6 to 7.3, median about 1.
`SHOT --cam 425.7,8.8,-290,3.1,0`
Limewash is neutral and greys with age. One yellow tint on wall, stain and shade reads as sandstone.

**G1-6, S2. Condenser grilles crawl.** [Image](g1-1-shimmer.jpg), consecutive frames. Thin black wires on white break into dots that change every frame at about 7 m.
Move `--cam` from `446.7,27.97,-309,0,-0.08` to z -314 over 45 frames.
A camera blurs a guard finer than a pixel into even grey.

**G1-7, S2. Services end nowhere.** Four chilled-water pipes turn down and stop on the membrane.
`SHOT --cam 510.156,35.612,-299.059,-0.242,-0.899`
Real pipes enter a riser through a collared curb, lagged and labelled.

**G1-8, S2. The landmark tower is a bar code.** It stands in many northward views: random vertical dashes, with no readable floors, corners or crown.
`SHOT --random 10 --seed 77` (view 09)
Curtain wall reads as floors first, then panes that bend the reflection.

**G1-9, S2. Foliage is flat diamonds.** Each leaf is one hard-edged facet, floating off the twig.
`SHOT --cam 448.79,20.83,-287.8,0.539,-1.108`
Leaves curl, overlap, vary in size and let light through.

**G1-10, S2. Open shade is too dark and too blue.** The white roof falls 8.0 times from sun to shade, with b* from 4 to -11. The standard says 3.3-6.5 and at most -12 of shift. Under the site slabs the floor glows blue (b* -16) while the soffit stays neutral.
`SHOT --random 24 --seed 4711` (views 10 and 00)
Sunlit white walls nearby should warm and lift that shade. Under a slab most sky is hidden.

**G1-11, S2. The site has no work in it.** Chute sections do not nest, each showing an open rim. Debris netting hangs as a few flat opaque sheets. The decks are almost bare.
`SHOT --cam 492.66,22.57,-194.03,0.878,0.07`
Real sections are tapered buckets on chains; netting is translucent, laced and torn.

**G1-12, S3.** Plank texture runs across posts and bench slats (4711-18; `--cam 505,9.9,-329,1.8,0.08`). Laundry hangs as rigid strips (4711-04). Three of 44 random viewpoints stand above the office ceiling (902-02, 77-05, 77-06), so the sampler needs a reachability test.

## Four readings

- **Cinematographer:** exposure, sky and horizon are right. Yellow walls against navy shade look graded.
- **Lisbon architect:** the plan, party walls and calçada convince. Flush windows and beige render do not.
- **Art director:** surfaces are at studio level; props are two generations behind them.
- **Player after Unrecord:** believes the roof run until a condenser flickers, and stops believing at the first car.

## Excellent, do not damage

- Gravel, calçada, concrete coping, streaked parapet, weathered boards and cast tank hold up at 0.3-1 m.
- Highlight control: no blown whites, no bloom.
- Sky gradient, cirrus, sea glare and the way far white blocks fade.
- Roof upstands, membrane laps, patches and walkway slabs.
- Skyline and roof levels, which offer believable ways on.

## Three changes with the greatest effect

1. **Close the world, and prove it.** Fail the build if any view from a reachable cell inside the block meets sea or void below street level.
2. **Derive colour and dirt from cause.** Grow stains from actual sills, copings, joints and fixings. Give interiors their own wear. Move whites to a neutral base, varied by owner.
3. **Hold props to the standard of the surfaces.** Rebuild vehicles, foliage, chute and netting. End every pipe in something. Filter thin grilles by distance.

## Not checked

Frame times on an idle machine, long runs for pops, stairwells, other presets.

## Already in DEFECTS.md

Found independently: G1-4 and G1-5 are CV-1, G1-8 is G-17, G1-9 is CV-4, the darkness in G1-3 is R-6 and G-3.
